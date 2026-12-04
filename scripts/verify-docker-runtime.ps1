<#
.SYNOPSIS
    Isolated Docker Runtime Smoke Test for Nexus AI (nexus-ai-verify:local).
    Rebuilds from the current working tree, launches temporary Postgres+pgvector,
    Redis, and backend containers on 127.0.0.1:8001 in an isolated network,
    verifies Alembic migrations, all 11 application tables, uq_job_app_user_url,
    pgvector, functional PostgresSaver durable checkpointing + restart recovery +
    user isolation + fail-closed guard, /health, /ready, auth enforcement,
    graceful SIGTERM shutdown, and zero credential leaks in logs, then cleans up.
#>
param(
    [switch]$SkipBuild,
    [int]$StartupTimeoutSeconds = 60
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

function New-CryptoSecret {
    param([int]$ByteLength = 32)
    $bytes = New-Object byte[] $ByteLength
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return ([System.BitConverter]::ToString($bytes) -replace "-", "").ToLowerInvariant()
}

function Assert-DockerOk {
    param([string]$Step)
    if ($LASTEXITCODE -ne 0) {
        throw "Docker command failed at step: $Step (exit code $LASTEXITCODE)"
    }
}

function Invoke-NativeCapture {
    param(
        [scriptblock]$Command
    )
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $output = & $Command 2>&1 | ForEach-Object {
            if ($_ -is [System.Management.Automation.ErrorRecord]) {
                $_.Exception.Message
            } else {
                "$_"
            }
        }
        return ($output -join [Environment]::NewLine)
    }
    finally {
        $ErrorActionPreference = $prevPref
    }
}

function Remove-SensitiveValues {
    param(
        [string]$Text,
        [string[]]$Secrets
    )
    $clean = $Text
    foreach ($s in $Secrets) {
        if ($s) {
            $clean = $clean.Replace($s, "[REDACTED]")
        }
    }
    return $clean
}

function Invoke-HttpGetDetailed {
    param(
        [string]$Url,
        [int]$TimeoutSec = 3
    )
    $result = [ordered]@{
        StatusCode = 0
        Body       = ""
        Error      = ""
    }
    try {
        $resp = Invoke-WebRequest -Uri $Url -TimeoutSec $TimeoutSec -UseBasicParsing
        $result.StatusCode = [int]$resp.StatusCode
        $result.Body = [string]$resp.Content
    }
    catch [System.Net.WebException] {
        $webResp = $_.Exception.Response
        if ($webResp) {
            $result.StatusCode = [int]$webResp.StatusCode
            try {
                $reader = New-Object System.IO.StreamReader($webResp.GetResponseStream())
                $result.Body = $reader.ReadToEnd()
                $reader.Dispose()
            } catch {}
        }
        $result.Error = $_.Exception.Message
    }
    catch {
        $result.Error = $_.Exception.Message
    }
    return $result
}

function Wait-BackendReady {
    param(
        [string]$ContainerName,
        [int]$TimeoutSeconds,
        [ref]$OutHealth,
        [ref]$OutReady,
        [ref]$OutError
    )
    for ($i = 0; $i -lt $TimeoutSeconds; $i++) {
        $isRunning = (Invoke-NativeCapture { docker inspect -f "{{.State.Running}}" $ContainerName }).Trim()
        if ($LASTEXITCODE -eq 0 -and $isRunning -eq "false") {
            $exitNow = (Invoke-NativeCapture { docker inspect -f "{{.State.ExitCode}}" $ContainerName }).Trim()
            $OutError.Value = "Container $ContainerName exited prematurely with ExitCode=$exitNow."
            return $false
        }

        $h = Invoke-HttpGetDetailed -Url "http://127.0.0.1:8001/health" -TimeoutSec 3
        $r = Invoke-HttpGetDetailed -Url "http://127.0.0.1:8001/ready" -TimeoutSec 3
        $OutHealth.Value = $h
        $OutReady.Value  = $r

        if ($h.Error) { $OutError.Value = "/health: $($h.Error)" }
        elseif ($r.Error) { $OutError.Value = "/ready: $($r.Error)" }

        if ($h.StatusCode -eq 200 -and $r.StatusCode -eq 200) {
            try {
                $hObj = $h.Body | ConvertFrom-Json
                $rObj = $r.Body | ConvertFrom-Json
                if (
                    $hObj.status -eq "online" -and
                    $hObj.environment -eq "production" -and
                    $rObj.status -eq "ready" -and
                    $rObj.database -eq "healthy" -and
                    $rObj.redis -eq "healthy"
                ) {
                    return $true
                } else {
                    $OutError.Value = "Unexpected /health or /ready payload."
                }
            }
            catch {
                $OutError.Value = "JSON parse error: $($_.Exception.Message)"
            }
        }
        Start-Sleep -Seconds 1
    }
    return $false
}

$suffix     = (New-CryptoSecret -ByteLength 4)
$net        = "nexus-verify-net-$suffix"
$pg         = "nexus-verify-pg-$suffix"
$rd         = "nexus-verify-redis-$suffix"
$app        = "nexus-verify-backend-$suffix"
$image      = "nexus-ai-verify:local"
$tmpJwt     = New-CryptoSecret -ByteLength 32
$tmpPgPass  = New-CryptoSecret -ByteLength 16
$diagReport = Join-Path (Get-Location) "docker_verify_failure.log"

$lastHealth   = $null
$lastReady    = $null
$lastPollErr  = ""
$pgReadyState = "unknown"
$rdReadyState = "unknown"
$currentStage = "init"

try {
    if (Test-Path $diagReport) {
        Remove-Item $diagReport -Force -ErrorAction SilentlyContinue
    }

    if (-not $SkipBuild) {
        $currentStage = "docker-build"
        Write-Host "[1/9] Rebuilding $image from current working tree..."
        docker build -t $image -f backend/Dockerfile .
        Assert-DockerOk "docker build $image"
    }

    $currentStage = "network-and-deps-start"
    Write-Host "[2/9] Creating isolated network ($net) and temporary Postgres/Redis..."
    docker network create $net | Out-Null
    Assert-DockerOk "docker network create"

    docker run -d --name $pg --network $net `
        -e POSTGRES_USER=nexus_verify `
        -e POSTGRES_PASSWORD=$tmpPgPass `
        -e POSTGRES_DB=nexus_verify_db `
        pgvector/pgvector:pg16 | Out-Null
    Assert-DockerOk "docker run postgres"

    docker run -d --name $rd --network $net redis:7-alpine | Out-Null
    Assert-DockerOk "docker run redis"

    $currentStage = "deps-readiness"
    Write-Host "[3/9] Polling temporary Postgres & Redis readiness..."
    $pgReady = $false
    for ($i = 0; $i -lt 30; $i++) {
        $null = Invoke-NativeCapture { docker exec $pg pg_isready -U nexus_verify -d nexus_verify_db }
        if ($LASTEXITCODE -eq 0) { $pgReady = $true; $pgReadyState = "ready"; break }
        Start-Sleep -Seconds 1
    }
    if (-not $pgReady) {
        $pgReadyState = "not_ready"
        throw "Temporary Postgres did not become ready within 30s."
    }

    $rdReady = $false
    for ($i = 0; $i -lt 15; $i++) {
        $pong = (Invoke-NativeCapture { docker exec $rd redis-cli ping }).Trim()
        if ($LASTEXITCODE -eq 0 -and $pong -eq "PONG") { $rdReady = $true; $rdReadyState = "ready"; break }
        Start-Sleep -Seconds 1
    }
    if (-not $rdReady) {
        $rdReadyState = "not_ready"
        throw "Temporary Redis did not become ready within 15s."
    }

    $currentStage = "backend-start"
    Write-Host "[4/9] Starting $image on 127.0.0.1:8001 (production-mode config, mock AI enabled for offline smoke)..."
    docker run -d --name $app --network $net -p "127.0.0.1:8001:8000" `
        -e NEXUS_ENV=production `
        -e DEBUG=False `
        -e OAUTH_DEV_MODE=False `
        -e AI_PROVIDER=mock `
        -e DECISION_ENGINE=mock `
        -e ALLOW_MOCK_IN_PRODUCTION=True `
        -e JWT_SECRET=$tmpJwt `
        -e POSTGRES_HOST=$pg `
        -e POSTGRES_PORT=5432 `
        -e POSTGRES_USER=nexus_verify `
        -e POSTGRES_PASSWORD=$tmpPgPass `
        -e POSTGRES_DB=nexus_verify_db `
        -e PGCONNECT_TIMEOUT=10 `
        -e REDIS_HOST=$rd `
        -e REDIS_PORT=6379 `
        $image | Out-Null
    Assert-DockerOk "docker run $image"

    $currentStage = "health-and-ready-polling"
    Write-Host "[5/9] Polling /health and /ready schemas (timeout ${StartupTimeoutSeconds}s)..."
    $ok = Wait-BackendReady -ContainerName $app -TimeoutSeconds $StartupTimeoutSeconds -OutHealth ([ref]$lastHealth) -OutReady ([ref]$lastReady) -OutError ([ref]$lastPollErr)
    if (-not $ok) {
        throw "Backend failed /health or /ready verification: $lastPollErr"
    }
    Write-Host "  /health => $($lastHealth.Body)"
    Write-Host "  /ready  => $($lastReady.Body)"

    $currentStage = "auth-and-schema-checks"
    Write-Host "[6/9] Verifying auth enforcement, pgvector, Alembic head, and all 11 tables..."
    $authCheck = Invoke-HttpGetDetailed -Url "http://127.0.0.1:8001/api/v1/jobs/resumes" -TimeoutSec 5
    if ($authCheck.StatusCode -notin @(401, 403)) {
        throw "Protected endpoint auth check failed: Status=$($authCheck.StatusCode) Error=$($authCheck.Error) Body=$($authCheck.Body)"
    }
    Write-Host "  Auth enforcement passed: HTTP $($authCheck.StatusCode)"

    $pgvecOut = (Invoke-NativeCapture { docker exec $pg psql -U nexus_verify -d nexus_verify_db -tAc "SELECT extname FROM pg_extension WHERE extname='vector';" }).Trim()
    Assert-DockerOk "psql pgvector check"
    if ($pgvecOut -ne "vector") {
        throw "pgvector extension not found in temporary database (got '$pgvecOut')."
    }
    Write-Host "  pgvector verified: $pgvecOut"

    $alembicCurrent = (Invoke-NativeCapture { docker exec $app alembic current }).Trim()
    Assert-DockerOk "docker exec alembic current"
    if ($alembicCurrent -notmatch "e831a1f94012") {
        throw "Unexpected Alembic current revision: '$alembicCurrent' (expected head e831a1f94012)."
    }
    Write-Host "  Alembic head verified: e831a1f94012"

    $requiredTables = @(
        "nexus_users", "nexus_refresh_tokens", "nexus_documents", "nexus_chunks",
        "nexus_agent_sessions", "nexus_action_traces", "nexus_job_analyses",
        "nexus_checkpoints", "nexus_checkpoint_writes", "nexus_resumes", "nexus_job_applications",
        "checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations"
    )
    $existingTablesRaw = Invoke-NativeCapture { docker exec $pg psql -U nexus_verify -d nexus_verify_db -tAc "SELECT tablename FROM pg_tables WHERE schemaname='public';" }
    Assert-DockerOk "psql list tables"
    $existingTables = @($existingTablesRaw -split "\r?\n" | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    $missingTables = @($requiredTables | Where-Object { $_ -notin $existingTables })
    if ($missingTables.Count -gt 0) {
        throw "Missing required application/checkpoint tables: $($missingTables -join ', ')"
    }
    Write-Host "  All 11 app tables + 4 LangGraph PostgresSaver tables verified."

    $uqIdx = (Invoke-NativeCapture { docker exec $pg psql -U nexus_verify -d nexus_verify_db -tAc "SELECT indexname FROM pg_indexes WHERE tablename='nexus_job_applications' AND indexname='uq_job_app_user_url';" }).Trim()
    Assert-DockerOk "psql unique index check"
    if ($uqIdx -ne "uq_job_app_user_url") {
        throw "Missing unique index uq_job_app_user_url on nexus_job_applications."
    }
    Write-Host "  Unique index verified: uq_job_app_user_url"

    $currentStage = "durable-checkpoint-write-and-isolation"
    Write-Host "[7/9] Verifying real PostgresSaver checkpointer, fail-closed guard, write, and user isolation..."
    $smokeSid = "smoke-sess-$suffix"
    $pyWriteScript = @"
from backend.app.agent.checkpoint_factory import get_durable_checkpointer, close_durable_checkpointer
from backend.app.agent.langgraph_agent import NexusAgentOrchestrator
from backend.app.agent.mock_adapter import DeterministicMockDecisionAdapter

try:
    get_durable_checkpointer(force_memory=True)
    raise AssertionError('Fail-closed guard failed: force_memory=True did not raise in production!')
except RuntimeError:
    pass

orch = NexusAgentOrchestrator(engine=DeterministicMockDecisionAdapter())
cp_name = type(orch.checkpointer).__name__
assert cp_name == 'PostgresSaver', f'Expected PostgresSaver, got {cp_name}'

step_res = orch.run_step(
    {
        'sessionId': '$smokeSid',
        'goal': 'Click submit button for verification',
        'url': 'https://example.com/form',
        'title': 'Verification Form',
        'elements': [
            {
                'nexusId': 'nx-1',
                'tagName': 'button',
                'text': 'Submit',
                'selector': 'button#submit',
                'isInteractive': True,
                'isVisible': True,
                'attributes': {},
            }
        ],
    },
    user_id='verify-u1',
)
assert step_res is not None
saved = orch.get_checkpoint_state('$smokeSid', user_id='verify-u1')
assert saved is not None, 'Checkpoint was not persisted to PostgreSQL!'
isolated = orch.get_checkpoint_state('$smokeSid', user_id='verify-u2')
assert isolated is None, 'User isolation breach: verify-u2 can read verify-u1 checkpoint!'
close_durable_checkpointer()
print('CHECKPOINT_WRITE_OK:' + cp_name)
"@
    $writeB64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($pyWriteScript))
    $writeOut = Invoke-NativeCapture { docker exec $app python -c "import base64; exec(base64.b64decode('$writeB64').decode())" }
    Assert-DockerOk "PostgresSaver write and isolation check"
    if ($writeOut -notmatch "CHECKPOINT_WRITE_OK:PostgresSaver") {
        throw "PostgresSaver functional write/isolation check failed: $writeOut"
    }
    Write-Host "  PostgresSaver functional write, fail-closed guard, and user isolation verified."

    $currentStage = "container-restart-persistence"
    Write-Host "[8/9] Restarting backend container ($app) and verifying checkpoint survives restart..."
    docker restart -t 10 $app | Out-Null
    Assert-DockerOk "docker restart $app"

    $okAfterRestart = Wait-BackendReady -ContainerName $app -TimeoutSeconds $StartupTimeoutSeconds -OutHealth ([ref]$lastHealth) -OutReady ([ref]$lastReady) -OutError ([ref]$lastPollErr)
    if (-not $okAfterRestart) {
        throw "Backend failed /health or /ready after restart: $lastPollErr"
    }

    $pyReadScript = @"
from backend.app.agent.checkpoint_factory import close_durable_checkpointer
from backend.app.agent.langgraph_agent import NexusAgentOrchestrator
from backend.app.agent.mock_adapter import DeterministicMockDecisionAdapter

orch = NexusAgentOrchestrator(engine=DeterministicMockDecisionAdapter())
assert type(orch.checkpointer).__name__ == 'PostgresSaver'
recovered = orch.get_checkpoint_state('$smokeSid', user_id='verify-u1')
assert recovered is not None, 'Checkpoint did not survive container restart!'
isolated = orch.get_checkpoint_state('$smokeSid', user_id='verify-u2')
assert isolated is None, 'User isolation failed after container restart!'
close_durable_checkpointer()
print('CHECKPOINT_RESTART_OK')
"@
    $readB64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($pyReadScript))
    $readOut = Invoke-NativeCapture { docker exec $app python -c "import base64; exec(base64.b64decode('$readB64').decode())" }
    Assert-DockerOk "PostgresSaver restart persistence check"
    if ($readOut -notmatch "CHECKPOINT_RESTART_OK") {
        throw "PostgresSaver restart recovery check failed: $readOut"
    }
    Write-Host "  Checkpoint persistence across genuine container restart verified."

    $currentStage = "graceful-shutdown-and-log-scan"
    Write-Host "[9/9] Verifying graceful SIGTERM shutdown and zero credential leaks..."
    docker stop -t 10 $app | Out-Null
    Assert-DockerOk "docker stop $app"
    $exitCode = (Invoke-NativeCapture { docker inspect -f "{{.State.ExitCode}}" $app }).Trim()
    Assert-DockerOk "docker inspect exit code"
    if ($exitCode -ne "0") {
        throw "Backend did not shut down gracefully (ExitCode=$exitCode)."
    }
    Write-Host "  Graceful shutdown verified: ExitCode=0"

    $postStopLogs = Invoke-NativeCapture { docker logs $app }
    Assert-DockerOk "docker logs post-stop"
    if ($postStopLogs.Contains($tmpJwt) -or $postStopLogs.Contains($tmpPgPass)) {
        throw "SECURITY FAILURE: Temporary credentials detected in container logs!"
    }
    Write-Host "  Log credential scan passed: 0 secret matches."
    Write-Host "ALL 9 DOCKER RUNTIME SMOKE-TEST STAGES PASSED."
}
catch {
    $origErr = $_.Exception.Message
    try {
        $rawLogs = Invoke-NativeCapture { docker logs $app }
        $sanitizedLogs = Remove-SensitiveValues -Text $rawLogs -Secrets @($tmpJwt, $tmpPgPass)
        $stateInfo = Invoke-NativeCapture { docker inspect -f "Status={{.State.Status}} Running={{.State.Running}} ExitCode={{.State.ExitCode}} Health={{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}" $app }
        $diagContent = @(
            "=== NEXUS AI DOCKER SMOKE TEST FAILURE DIAGNOSTICS ===",
            "Timestamp: $(Get-Date -Format o)",
            "Failed Stage: $currentStage",
            "Failure Reason: $origErr",
            "Container State: $stateInfo",
            "Postgres Readiness: $pgReadyState",
            "Redis Readiness: $rdReadyState",
            "Last /health: Status=$($lastHealth.StatusCode) Body=$($lastHealth.Body) Error=$($lastHealth.Error)",
            "Last /ready:  Status=$($lastReady.StatusCode) Body=$($lastReady.Body) Error=$($lastReady.Error)",
            "Last Poll Exception: $lastPollErr",
            "",
            "=== SANITIZED CONTAINER LOGS (STDOUT + STDERR) ===",
            $sanitizedLogs
        ) -join [Environment]::NewLine
        Set-Content -Path $diagReport -Value $diagContent -Encoding UTF8
        Write-Host "Diagnostics saved to: $diagReport"
        Write-Host $diagContent
    }
    catch {
        Write-Host "Warning: diagnostic collection failed: $($_.Exception.Message)"
    }
    throw
}
finally {
    Write-Host "Cleaning up temporary verification containers, anonymous volumes, and network..."
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    docker rm -f -v $app $pg $rd 2>$null | Out-Null
    docker network rm $net 2>$null | Out-Null
    $ErrorActionPreference = $prevPref
}
