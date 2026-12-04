import React, { useEffect, useState } from 'react';
import { Play, RotateCcw, Eye, ShieldCheck, CheckCircle2, Clock, AlertCircle, StopCircle, Cpu, Copy, Check } from 'lucide-react';
import { useNexusStore } from '../store/useNexusStore';
import { BrowserActionIntent } from '../../types/messages';
import { API_BASE } from '../../config';
import { copyTextToClipboard } from '../utils/clipboard';

interface EngineOption {
  id: 'gemini' | 'jev-mock' | 'jev';
  name: string;
  status: 'live' | 'configured' | 'simulated' | 'not_configured' | 'disabled';
  badge: string;
  selectable: boolean;
}

interface EngineStatusResponse {
  engine: string;
  is_simulated: boolean;
  is_live: boolean;
  connectivity_verified?: boolean;
  status: 'live' | 'configured' | 'simulated' | 'not_configured';
  gemini_configured: boolean;
  jev_configured: boolean;
  mock_allowed: boolean;
  label: string;
  available_engines: EngineOption[];
}

interface AgentTabProps {
  onStartAgentWorkflow: (goal: string) => void;
  onCancelAgentWorkflow?: () => void;
  onExecuteManualAction: (action: BrowserActionIntent) => void;
  onHighlightElement: (nexusId: string, highlight: boolean) => void;
}

export const AgentTab: React.FC<AgentTabProps> = ({
  onStartAgentWorkflow,
  onCancelAgentWorkflow,
  onExecuteManualAction,
  onHighlightElement,
}) => {
  const {
    agentGoal,
    setAgentGoal,
    isAgentRunning,
    executionSteps,
    interactiveElements,
    clearAgentState,
  } = useNexusStore();

  const [filterQuery, setFilterQuery] = useState('');
  const [engineStatus, setEngineStatus] = useState<EngineStatusResponse | null>(null);
  const [engineError, setEngineError] = useState<string | null>(null);
  const [isSwitchingEngine, setIsSwitchingEngine] = useState(false);
  const [copiedTrace, setCopiedTrace] = useState(false);

  const handleCopyExecutionLog = async () => {
    const logLines = [
      `Objective: ${agentGoal || 'N/A'}`,
      ...executionSteps.map((s) => `[Step ${s.stepNumber}] (${s.phase} - ${s.status}) ${s.description}`),
    ].join('\n');
    const res = await copyTextToClipboard(logLines);
    if (res.ok) {
      setCopiedTrace(true);
      setTimeout(() => setCopiedTrace(false), 2000);
    }
  };

  const fetchEngineStatus = async () => {
    try {
      const token = useNexusStore.getState().accessToken;
      const headers: Record<string, string> = {};
      if (token) headers['Authorization'] = `Bearer ${token}`;
      const res = await fetch(`${API_BASE}/agent/engine-status`, { headers });
      if (res.ok) {
        const data: EngineStatusResponse = await res.json();
        setEngineStatus(data);
        setEngineError(null);
      }
    } catch {
      setEngineError('Backend unreachable');
    }
  };

  useEffect(() => {
    fetchEngineStatus();
  }, []);

  const handleSelectEngine = async (engineId: EngineOption['id']) => {
    if (isAgentRunning || isSwitchingEngine) return;
    setIsSwitchingEngine(true);
    setEngineError(null);
    try {
      const token = useNexusStore.getState().accessToken;
      const headers: Record<string, string> = { 'Content-Type': 'application/json' };
      if (token) headers['Authorization'] = `Bearer ${token}`;
      const res = await fetch(`${API_BASE}/agent/engine`, {
        method: 'POST',
        headers,
        body: JSON.stringify({ engine: engineId }),
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        setEngineError(errBody.detail || `Failed to switch engine (${res.status})`);
      } else {
        const data: EngineStatusResponse = await res.json();
        setEngineStatus(data);
      }
    } catch {
      setEngineError('Unable to reach backend to switch engine');
    } finally {
      setIsSwitchingEngine(false);
    }
  };

  const filteredElements = interactiveElements.filter(
    (el) =>
      el.text.toLowerCase().includes(filterQuery.toLowerCase()) ||
      (el.accessibleName || '').toLowerCase().includes(filterQuery.toLowerCase()) ||
      el.tagName.toLowerCase().includes(filterQuery.toLowerCase()) ||
      el.nexusId.toLowerCase().includes(filterQuery.toLowerCase())
  );

  const handleStart = (e: React.FormEvent) => {
    e.preventDefault();
    if (!agentGoal.trim() || isAgentRunning) return;
    onStartAgentWorkflow(agentGoal.trim());
  };

  return (
    <div className="flex flex-col h-full min-h-0 overflow-y-auto overflow-x-hidden px-3 py-3 space-y-4">
      {/* Decision Engine Selector */}
      <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-gray-900 dark:text-white flex items-center space-x-1.5">
            <Cpu size={14} className="text-purple-500" />
            <span>Decision Engine</span>
          </span>
          {engineStatus ? (
            <span
              className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                engineStatus.is_live
                  ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                  : engineStatus.is_simulated
                  ? 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300'
                  : 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400'
              }`}
            >
              {engineStatus.label}
            </span>
          ) : (
            <span className="text-[10px] text-gray-400">Loading...</span>
          )}
        </div>

        {engineStatus && (
          <div className="grid grid-cols-3 gap-1.5">
            {engineStatus.available_engines.map((opt) => {
              const isActive =
                (opt.id === 'gemini' && engineStatus.engine === 'gemini') ||
                (opt.id === 'jev-mock' && engineStatus.engine === 'jev-mock') ||
                (opt.id === 'jev' && engineStatus.engine === 'jev');
              return (
                <button
                  key={opt.id}
                  type="button"
                  disabled={!opt.selectable || isAgentRunning || isSwitchingEngine}
                  onClick={() => handleSelectEngine(opt.id)}
                  className={`p-1.5 rounded-lg border text-left transition-colors ${
                    isActive
                      ? 'border-blue-500 bg-blue-50/70 dark:bg-blue-950/40'
                      : 'border-gray-200 dark:border-gray-700 hover:bg-gray-50 dark:hover:bg-gray-800/60'
                  } disabled:opacity-45 disabled:cursor-not-allowed`}
                >
                  <div className="text-[11px] font-semibold text-gray-900 dark:text-gray-100 truncate">
                    {opt.name}
                  </div>
                  <div
                    className={`text-[9px] font-medium truncate ${
                      opt.status === 'live' || opt.status === 'configured'
                        ? 'text-emerald-600 dark:text-emerald-400'
                        : opt.status === 'simulated'
                        ? 'text-amber-600 dark:text-amber-400'
                        : 'text-gray-400'
                    }`}
                  >
                    {opt.badge}
                  </div>
                </button>
              );
            })}
          </div>
        )}

        {engineStatus?.engine === 'jev-mock' && (
          <p className="text-[10px] text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/50 rounded-md px-2 py-1">
            Demo / Simulated mode active: responses are deterministic and not real TypeSafe Jev API calls.
          </p>
        )}

        {engineError && (
          <p className="text-[10px] text-red-600 dark:text-red-400">{engineError}</p>
        )}
      </div>

      {/* Agent Task Input */}
      <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-1.5">
          <span className="text-xs font-bold text-gray-900 dark:text-white flex items-center space-x-1.5">
            <ShieldCheck size={14} className="text-blue-500 shrink-0" />
            <span>Agentic Browser Workflow</span>
          </span>
          <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300 max-w-full truncate">
            Observe → Plan → Decide → Validate → Approve → Execute → Verify
          </span>
        </div>

        <form onSubmit={handleStart} className="space-y-2">
          <textarea
            value={agentGoal}
            onChange={(e) => setAgentGoal(e.target.value)}
            disabled={isAgentRunning}
            placeholder="E.g., Find the 'Docs' link, click it, wait for the page to load, and search for 'Authentication'..."
            rows={3}
            className="w-full bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg p-2 text-xs text-gray-900 dark:text-white placeholder-gray-400 outline-none focus:border-blue-500 resize-none"
          />

          <div className="flex items-center space-x-2">
            {!isAgentRunning ? (
              <button
                type="submit"
                disabled={!agentGoal.trim()}
                className="flex-1 py-1.5 px-3 bg-blue-600 hover:bg-blue-700 disabled:opacity-40 text-white text-xs font-semibold rounded-lg flex items-center justify-center space-x-1.5 transition-colors shadow-sm"
              >
                <Play size={12} />
                <span>Execute Agent Plan</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={onCancelAgentWorkflow}
                className="flex-1 py-1.5 px-3 bg-red-600 hover:bg-red-700 text-white text-xs font-semibold rounded-lg flex items-center justify-center space-x-1.5 transition-colors shadow-sm animate-pulse"
              >
                <StopCircle size={13} />
                <span>Cancel Workflow</span>
              </button>
            )}

            {executionSteps.length > 0 && !isAgentRunning && (
              <button
                type="button"
                onClick={clearAgentState}
                className="p-1.5 border border-gray-200 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 text-gray-600 dark:text-gray-300 rounded-lg transition-colors"
                title="Reset workflow"
              >
                <RotateCcw size={14} />
              </button>
            )}
          </div>
        </form>
      </div>

      {/* Execution Trace Stepper */}
      {executionSteps.length > 0 && (
        <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-xs font-semibold text-gray-900 dark:text-white flex items-center space-x-1.5">
              <span>Execution Trace</span>
              <span className="text-[10px] text-gray-400 font-normal">({executionSteps.length} steps)</span>
            </h3>
            <div className="flex items-center space-x-2">
              {isAgentRunning && (
                <span className="flex items-center space-x-1 text-[10px] text-blue-500 font-medium">
                  <Clock size={11} className="animate-spin" />
                  <span>Executing...</span>
                </span>
              )}
              <button
                type="button"
                onClick={handleCopyExecutionLog}
                className="inline-flex items-center space-x-1 px-1.5 py-0.5 rounded border border-gray-200 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 text-[10px] text-gray-600 dark:text-gray-300"
                title="Copy plan and execution log"
              >
                {copiedTrace ? <Check size={10} className="text-emerald-500" /> : <Copy size={10} />}
                <span>{copiedTrace ? 'Copied' : 'Copy Log'}</span>
              </button>
            </div>
          </div>

          <div className="space-y-2 max-h-72 overflow-y-auto">
            {executionSteps.map((step) => (
              <div
                key={step.stepNumber}
                className="flex items-start space-x-2 text-xs p-2 rounded-lg bg-gray-50 dark:bg-gray-900/60 border border-gray-100 dark:border-gray-800"
              >
                <div className="mt-0.5">
                  {step.status === 'completed' && <CheckCircle2 size={13} className="text-emerald-500" />}
                  {step.status === 'running' && <Clock size={13} className="text-blue-500 animate-spin" />}
                  {step.status === 'waiting_approval' && <AlertCircle size={13} className="text-amber-500 animate-pulse" />}
                  {step.status === 'failed' && <AlertCircle size={13} className="text-red-500" />}
                  {step.status === 'pending' && <div className="w-3 h-3 rounded-full border border-gray-300 dark:border-gray-600" />}
                </div>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center space-x-1.5">
                    <span
                      className={`font-mono text-[9px] px-1 py-0.2 rounded font-semibold uppercase ${
                        step.phase === 'OBSERVE'
                          ? 'bg-purple-100 text-purple-700 dark:bg-purple-950/60 dark:text-purple-300'
                          : step.phase === 'PLAN'
                          ? 'bg-blue-100 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300'
                          : step.phase === 'DECIDE'
                          ? 'bg-cyan-100 text-cyan-700 dark:bg-cyan-950/60 dark:text-cyan-300'
                          : step.phase === 'VALIDATE'
                          ? 'bg-indigo-100 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300'
                          : step.phase === 'APPROVE'
                          ? 'bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300'
                          : step.phase === 'EXECUTE'
                          ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                          : 'bg-emerald-200 text-emerald-800 dark:bg-emerald-900/80 dark:text-emerald-200'
                      }`}
                    >
                      {step.phase}
                    </span>
                    <span className="font-medium text-gray-900 dark:text-gray-100 text-[11px] truncate">
                      Step {step.stepNumber}
                    </span>
                  </div>
                  <p className="text-[11px] text-gray-600 dark:text-gray-400 mt-0.5 leading-relaxed">{step.description}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Indexed Interactive Elements */}
      <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-semibold text-gray-900 dark:text-white">
            Action Space ({interactiveElements.length} elements)
          </h3>
          <input
            type="text"
            placeholder="Filter elements..."
            value={filterQuery}
            onChange={(e) => setFilterQuery(e.target.value)}
            className="text-[11px] bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded px-2 py-0.5 outline-none w-32"
          />
        </div>

        {interactiveElements.length === 0 ? (
          <p className="text-[11px] text-gray-400 italic">No elements indexed yet. Start an agent plan to scan elements.</p>
        ) : (
          <div className="max-h-56 overflow-y-auto space-y-1.5">
            {filteredElements.slice(0, 30).map((el) => (
              <div
                key={el.nexusId}
                className="flex items-center justify-between p-1.5 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-800/80 border border-transparent hover:border-gray-200 dark:hover:border-gray-700 text-[11px] group transition-colors"
              >
                <div className="min-w-0 flex-1 pr-2">
                  <div className="flex items-center space-x-1.5">
                    <span className="font-mono text-[10px] text-blue-600 dark:text-blue-400 font-semibold">
                      {el.nexusId}
                    </span>
                    <span className="text-[9px] uppercase px-1 py-0.2 bg-gray-100 dark:bg-gray-800 text-gray-500 rounded">
                      {el.tagName}
                    </span>
                    {el.isDisabled && (
                      <span className="text-[9px] uppercase px-1 py-0.2 bg-red-100 dark:bg-red-950/60 text-red-600 dark:text-red-400 rounded">
                        Disabled
                      </span>
                    )}
                  </div>
                  <p className="text-gray-700 dark:text-gray-300 truncate font-medium">
                    {el.accessibleName || el.text || el.selector}
                  </p>
                </div>

                <div className="flex items-center space-x-1 opacity-80 group-hover:opacity-100">
                  <button
                    onClick={() => onHighlightElement(el.nexusId, true)}
                    className="p-1 hover:bg-gray-200 dark:hover:bg-gray-700 rounded text-gray-500 dark:text-gray-400 hover:text-blue-500 transition-colors"
                    title="Highlight on page"
                  >
                    <Eye size={12} />
                  </button>

                  <button
                    disabled={el.isDisabled || isAgentRunning}
                    onClick={() =>
                      onExecuteManualAction({
                        actionId: `manual-${Date.now()}`,
                        actionType: el.tagName === 'select' ? 'SELECT' : el.tagName === 'input' ? 'TYPE' : 'CLICK',
                        targetNexusId: el.nexusId,
                        targetSelector: el.selector,
                        inputValue: el.tagName === 'input' ? 'test query' : undefined,
                        reasoning: `Manual action on element ${el.nexusId} ("${el.text || el.accessibleName}")`,
                        requiresApproval: true,
                        confidenceScore: 1.0,
                        impactLevel: el.tagName === 'button' ? 'medium' : 'low',
                      })
                    }
                    className="px-1.5 py-0.5 bg-blue-50 dark:bg-blue-950/40 hover:bg-blue-100 dark:hover:bg-blue-900/50 disabled:opacity-30 text-blue-600 dark:text-blue-300 font-semibold rounded text-[10px] transition-colors"
                  >
                    Act
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
