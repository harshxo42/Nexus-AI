import React, { useEffect, useRef } from 'react';
import { Header } from './components/Header';
import { PageContextCard } from './components/PageContextCard';
import { ChatTab } from './components/ChatTab';
import { AgentTab } from './components/AgentTab';
import { RagMemoryTab } from './components/RagMemoryTab';
import { JobCopilotTab } from './components/JobCopilotTab';
import { TabManagerTab } from './components/TabManagerTab';
import { ApprovalModal } from './components/ApprovalModal';
import { LoginModal } from './components/LoginModal';
import { useNexusStore } from './store/useNexusStore';
import { MessageSquare, Bot, Database, Briefcase, Layers } from 'lucide-react';
import { BrowserActionIntent, InteractiveElement } from '../types/messages';
import { BACKEND_URL, API_BASE } from '../config';

export const App: React.FC = () => {
  const {
    activeTabNav,
    setActiveTabNav,
    pageContext,
    setPageContext,
    setIsLoadingContext,
    setInteractiveElements,
    pendingApprovalAction,
    setPendingApprovalAction,
    addMessage,
    updateLastMessage,
    replaceLastMessage,
    setIsGenerating,
    addExecutionStep,
    updateExecutionStep,
    setIsAgentRunning,
    setBackendConnected,
    setAuth,
    setTokens,
    setIsLoginModalOpen,
    logout,
  } = useNexusStore();

  const activeRequestAbortRef = useRef<AbortController | null>(null);
  const contextEpochRef = useRef<number>(0);

  // Authenticated fetch wrapper with token injection and automatic refresh
  const authFetch = async (url: string, options: RequestInit = {}): Promise<Response> => {
    const headers = new Headers(options.headers || {});
    const currentToken = useNexusStore.getState().accessToken;
    if (currentToken) {
      headers.set('Authorization', `Bearer ${currentToken}`);
    }
    let res = await fetch(url, { ...options, headers });
    if (res.status === 401 && useNexusStore.getState().refreshToken) {
      try {
        const refreshRes = await fetch(`${API_BASE}/auth/refresh`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            grant_type: 'refresh_token',
            refresh_token: useNexusStore.getState().refreshToken,
            client_id: 'nexus-extension',
          }),
        });
        if (refreshRes.ok) {
          const data = await refreshRes.json();
          setTokens(data.access_token, data.refresh_token);
          headers.set('Authorization', `Bearer ${data.access_token}`);
          res = await fetch(url, { ...options, headers });
        } else {
          logout();
        }
      } catch {
        logout();
      }
    }
    return res;
  };

  // Load Page Context from Content Script
  const fetchPageContext = () => {
    const requestEpoch = ++contextEpochRef.current;
    setIsLoadingContext(true);
    if (typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.sendMessage) {
      chrome.runtime.sendMessage(
        { type: 'GET_PAGE_CONTEXT', requestId: `req-${Date.now()}` },
        (response) => {
          if (requestEpoch !== contextEpochRef.current) return;
          setIsLoadingContext(false);
          if (response?.skippedAuthOrRestricted && useNexusStore.getState().pageContext) {
            // Preserve existing normal-tab webpage context during OAuth popups / restricted tabs
            return;
          }
          if (response && response.type === 'PAGE_CONTEXT_RESULT' && response.payload) {
            setPageContext(response.payload);
          } else {
            console.warn('[Nexus AI] No context returned from active tab.');
          }
        }
      );
    } else {
      // Local dev preview fallback
      setTimeout(() => {
        if (requestEpoch !== contextEpochRef.current) return;
        setIsLoadingContext(false);
        setPageContext({
          title: 'Nexus AI - Autonomous Browser Copilot',
          url: window.location.href,
          domain: window.location.hostname || 'nexus-preview',
          timestamp: Date.now(),
          wordCount: 820,
          hasSelection: true,
          selectedText: 'Observe -> Plan -> Decide -> Validate -> Approve -> Execute -> Verify',
          cleanedText: 'Nexus AI is a transparent, permission-controlled agentic browser copilot.',
          headings: [
            { level: 1, text: 'Nexus AI Architecture' },
            { level: 2, text: 'Safety and Approval Gates' },
          ],
          interactiveElementsCount: 18,
        });
      }, 300);
    }
  };

  // Check Backend Connection Health
  useEffect(() => {
    fetchPageContext();

    // Restore authentication state from persistent storage
    try {
      if (typeof chrome !== 'undefined' && chrome.storage?.local) {
        chrome.storage.local.get(['nexus_auth'], (result) => {
          if (result && result.nexus_auth) {
            const { user, accessToken: storedAccess, refreshToken: storedRefresh } = result.nexus_auth;
            if (user && storedAccess) {
              setAuth(user, storedAccess, storedRefresh);
            }
          }
        });
      } else if (typeof localStorage !== 'undefined') {
        const saved = localStorage.getItem('nexus_auth');
        if (saved) {
          const { user, accessToken: storedAccess, refreshToken: storedRefresh } = JSON.parse(saved);
          if (user && storedAccess) {
            setAuth(user, storedAccess, storedRefresh);
          }
        }
      }
    } catch (e) {
      console.warn('[Nexus AI] Could not restore auth from storage:', e);
    }

    // Check backend health
    fetch(`${BACKEND_URL}/health`)
      .then((res) => {
        if (res.ok) setBackendConnected(true);
      })
      .catch(() => {
        setBackendConnected(false);
      });

    const handleRestoreContext = () => fetchPageContext();
    window.addEventListener('nexus:restore-context', handleRestoreContext);

    // Listen for tab switch and SPA URL change notifications
    if (typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.onMessage) {
      const listener = (msg: any) => {
        if (
          msg.type === 'ACTIVE_TAB_CHANGED' ||
          msg.type === 'ACTIVE_TAB_UPDATED' ||
          msg.type === 'SPA_URL_CHANGED'
        ) {
          if (activeRequestAbortRef.current) {
            activeRequestAbortRef.current.abort();
            activeRequestAbortRef.current = null;
          }
          // Invalidate stale Action Space observations when tab/URL/SPA changes
          setInteractiveElements([]);
          fetchPageContext();
        }
      };
      chrome.runtime.onMessage.addListener(listener);
      return () => {
        window.removeEventListener('nexus:restore-context', handleRestoreContext);
        chrome.runtime.onMessage.removeListener(listener);
      };
    }
    return () => window.removeEventListener('nexus:restore-context', handleRestoreContext);
  }, []);

  // Summarize current page via real backend AI endpoint
  const handleSummarize = async () => {
    if (!pageContext || useNexusStore.getState().isGenerating) return;
    const contextSnapshot = pageContext;
    const epochSnapshot = contextEpochRef.current;

    if (activeRequestAbortRef.current) activeRequestAbortRef.current.abort();
    const controller = new AbortController();
    activeRequestAbortRef.current = controller;

    setIsGenerating(true);
    addMessage({
      role: 'user',
      content: `Summarize this page: "${contextSnapshot.title}" (${contextSnapshot.domain})`,
    });
    addMessage({ role: 'assistant', content: '' });

    try {
      const res = await authFetch(`${API_BASE}/context/summary`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: controller.signal,
        body: JSON.stringify({
          title: contextSnapshot.title,
          url: contextSnapshot.url,
          domain: contextSnapshot.domain,
          cleanedText: contextSnapshot.cleanedText || '',
        }),
      });

      if (epochSnapshot !== contextEpochRef.current) return;

      if (res.status === 401) {
        setIsLoginModalOpen(true);
        replaceLastMessage('**Authentication Required:** Please sign in to summarize pages with Nexus AI.');
        return;
      }

      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        replaceLastMessage(`**Summarization Failed (HTTP ${res.status}):** ${data.detail || 'Unexpected backend error.'}`);
        return;
      }

      if (data.error) {
        replaceLastMessage(`**AI Provider Error (${data.provider || 'gemini'}):** ${data.error}`);
        return;
      }

      const bullets: string[] = Array.isArray(data.summary_bullets) ? data.summary_bullets : [];
      const bulletMd = bullets.length > 0 ? bullets.map((b) => `- ${b}`).join('\n') : '_No summary bullets returned._';
      const noticeLine = data.notice ? `\n\n> _${data.notice}_` : '';
      const formatted = `### Page Summary: ${data.title || contextSnapshot.title}\n\n${bulletMd}${noticeLine}`;
      replaceLastMessage(formatted);
    } catch (err: any) {
      if (err?.name === 'AbortError') {
        replaceLastMessage('_Request cancelled because the active tab changed._');
      } else {
        replaceLastMessage(`**Network Error:** Unable to reach Nexus AI backend (${err?.message || 'connection failed'}).`);
      }
    } finally {
      if (activeRequestAbortRef.current === controller) {
        activeRequestAbortRef.current = null;
      }
      setIsGenerating(false);
    }
  };

  // Explain selected text via real backend AI endpoint
  const handleExplainSelection = async () => {
    if (!pageContext?.selectedText || useNexusStore.getState().isGenerating) return;
    const selectionSnapshot = pageContext.selectedText;
    const titleSnapshot = pageContext.title;
    const urlSnapshot = pageContext.url;
    const epochSnapshot = contextEpochRef.current;

    if (activeRequestAbortRef.current) activeRequestAbortRef.current.abort();
    const controller = new AbortController();
    activeRequestAbortRef.current = controller;

    setIsGenerating(true);
    addMessage({
      role: 'user',
      content: `Explain selection: "${selectionSnapshot}"`,
    });
    addMessage({ role: 'assistant', content: '' });

    try {
      const res = await authFetch(`${API_BASE}/context/explain`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: controller.signal,
        body: JSON.stringify({
          selectedText: selectionSnapshot,
          pageTitle: titleSnapshot,
          pageUrl: urlSnapshot,
        }),
      });

      if (epochSnapshot !== contextEpochRef.current) return;

      if (res.status === 401) {
        setIsLoginModalOpen(true);
        replaceLastMessage('**Authentication Required:** Please sign in to explain selected text.');
        return;
      }

      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        replaceLastMessage(`**Explanation Failed (HTTP ${res.status}):** ${data.detail || 'Unexpected backend error.'}`);
        return;
      }

      if (data.error) {
        replaceLastMessage(`**AI Provider Error (${data.provider || 'gemini'}):** ${data.error}`);
        return;
      }

      const noticeLine = data.notice ? `\n\n> _${data.notice}_` : '';
      replaceLastMessage(`${data.explanation || '_No explanation returned._'}${noticeLine}`);
    } catch (err: any) {
      if (err?.name === 'AbortError') {
        replaceLastMessage('_Request cancelled because the active tab changed._');
      } else {
        replaceLastMessage(`**Network Error:** Unable to reach Nexus AI backend (${err?.message || 'connection failed'}).`);
      }
    } finally {
      if (activeRequestAbortRef.current === controller) {
        activeRequestAbortRef.current = null;
      }
      setIsGenerating(false);
    }
  };

  // Scan interactive elements
  const handleScanActions = () => {
    if (typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.sendMessage) {
      chrome.runtime.sendMessage(
        { type: 'INDEX_PAGE_ELEMENTS', requestId: `req-${Date.now()}` },
        (res) => {
          if (res && res.payload && res.payload.elements) {
            setInteractiveElements(res.payload.elements);
            setActiveTabNav('agent');
          }
        }
      );
    } else {
      // Mock elements for preview
      const mockElements: InteractiveElement[] = [
        {
          nexusId: 'nexus-el-0',
          tagName: 'button',
          text: 'Get Started Free',
          selector: 'button.btn-primary',
          isInteractive: true,
          isVisible: true,
          attributes: {},
        },
        {
          nexusId: 'nexus-el-1',
          tagName: 'input',
          type: 'text',
          text: 'Search documentation...',
          selector: 'input#search-input',
          isInteractive: true,
          isVisible: true,
          attributes: {},
        },
        {
          nexusId: 'nexus-el-2',
          tagName: 'a',
          text: 'API Reference',
          selector: 'a[href="/docs/api"]',
          isInteractive: true,
          isVisible: true,
          attributes: {},
        },
      ];
      setInteractiveElements(mockElements);
      setActiveTabNav('agent');
    }
  };

  // Highlight element on page
  const handleHighlightElement = (nexusId: string, highlight: boolean) => {
    if (typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.sendMessage) {
      chrome.runtime.sendMessage({
        type: 'HIGHLIGHT_ELEMENT',
        payload: { nexusId, highlight },
      });
    }
  };

  const [currentSessionId, setCurrentSessionId] = React.useState<string | null>(null);
  const agentCancelledRef = useRef<boolean>(false);
  const agentEpochRef = useRef<number>(0);
  const approvalInFlightRef = useRef<boolean>(false);
  const activeWorkflowRef = useRef<{ sessionId: string; goal: string; iteration: number; stepOffset: number; isManual: boolean } | null>(null);
  const MAX_AGENT_ITERATIONS = 6;

  // Helper: Refresh live interactive elements from active tab before agent step
  const observeActiveTabElements = async (): Promise<{
    elements: InteractiveElement[];
    url: string;
    title: string;
    cleanedText: string;
    tabId?: number;
    documentId?: string;
  }> => {
    let currentElements = useNexusStore.getState().interactiveElements;
    const ctx = useNexusStore.getState().pageContext;
    let url = ctx?.url || window.location.href;
    let title = ctx?.title || 'Active Webpage';
    let cleanedText = ctx?.cleanedText || '';
    let tabId: number | undefined;
    let documentId: string | undefined;

    if (typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.sendMessage) {
      const scanRes: any = await new Promise((resolve) => {
        chrome.runtime.sendMessage(
          { type: 'INDEX_PAGE_ELEMENTS', requestId: `req-${Date.now()}` },
          (res) => resolve(res?.payload)
        );
      });
      if (!scanRes || !Array.isArray(scanRes.elements)) {
        setInteractiveElements([]);
        throw new Error('Live DOM observation failed. Refresh the page and retry.');
      }
      if (scanRes && Array.isArray(scanRes.elements)) {
        if (
          typeof scanRes.tabId !== 'number' ||
          typeof scanRes.documentId !== 'string' ||
          !scanRes.url
        ) {
          throw new Error('Browser observation identity is missing.');
        }
        tabId = scanRes.tabId;
        documentId = scanRes.documentId;
        currentElements = scanRes.elements;
        setInteractiveElements(scanRes.elements);
        if (scanRes.url) url = scanRes.url;
        if (scanRes.title) title = scanRes.title;
      }
    }
    return {
      elements: currentElements,
      url,
      title,
      cleanedText,
      tabId,
      documentId,
    };
  };

  // Live Agent Execution Pipeline
  const executeAndVerifyAction = async (
    action: BrowserActionIntent,
    sessionId: string,
    stepOffset: number = 5,
    isManual: boolean = false
  ): Promise<boolean> => {
    const executionEpoch = agentEpochRef.current;
    if (agentCancelledRef.current) return false;

    addExecutionStep({
      stepNumber: stepOffset + 1,
      phase: 'EXECUTE',
      description: `Executing ${action.actionType} on ${action.targetNexusId || action.targetSelector || 'page'}...`,
      status: 'running',
    });

    let verificationRes: any = null;

    if (typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.sendMessage) {
      verificationRes = await new Promise((resolve) => {
        chrome.runtime.sendMessage(
          { type: 'EXECUTE_BROWSER_ACTION', requestId: `req-${Date.now()}`, payload: action },
          (res) => resolve(res?.payload)
        );
      });
    } else {
      verificationRes = {
        actionId: action.actionId,
        actionType: action.actionType,
        success: false,
        executionTimeMs: 0,
        domChanged: false,
        postActionUrl: '',
        verifiedStateChange: 'RUNTIME_UNAVAILABLE',
        error: 'Chrome extension runtime is unavailable.',
      };
    }

    if (
      executionEpoch !== agentEpochRef.current ||
      agentCancelledRef.current
    ) return false;

    const execTime = verificationRes?.executionTimeMs ?? 0;
    let isSuccess =
      verificationRes?.success === true &&
      verificationRes?.actionId === action.actionId &&
      verificationRes?.actionType === action.actionType &&
      Boolean(verificationRes?.verifiedStateChange) &&
      !['STATE_STATIC', 'UNCONFIRMED', 'ERROR'].includes(
        verificationRes?.verifiedStateChange
      );

    updateExecutionStep(stepOffset + 1, {
      status: isSuccess ? 'completed' : 'failed',
      description: isSuccess
        ? `Executed ${action.actionType} successfully in ${execTime}ms.`
        : `Execution failed: ${verificationRes?.error || 'Unknown DOM error'}`,
    });

    addExecutionStep({
      stepNumber: stepOffset + 2,
      phase: 'VERIFY',
      description: isSuccess
        ? `Outcome verified: ${verificationRes?.verifiedStateChange || 'UNCONFIRMED'}. Post-action state confirmed.`
        : `Verification error: ${verificationRes?.error || 'DOM state mutation was not confirmed.'}`,
      status: isSuccess ? 'completed' : 'failed',
    });

    // Report verification to backend
    try {
      const backendVerifyRes = await authFetch(`${API_BASE}/agent/verify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sessionId,
          actionId: action.actionId,
          actionType: action.actionType,
          success: isSuccess,
          executionTimeMs: execTime,
          postActionUrl: verificationRes?.postActionUrl || pageContext?.url || '',
          domChanged: verificationRes?.domChanged || false,
          error: verificationRes?.error,
          verifiedStateChange: verificationRes?.verifiedStateChange,
        }),
      });
      const backendResult = await backendVerifyRes.json();

      if (
        !backendVerifyRes.ok ||
        backendResult.status !== 'VERIFIED' ||
        backendResult.success !== true ||
        backendResult.verified !== true ||
        backendResult.actionId !== action.actionId
      ) {
        isSuccess = false;
      }
    } catch (e) {
      isSuccess = false;
      console.warn('[Nexus AI] Could not report verification to backend:', e);
    }

    if (
      executionEpoch !== agentEpochRef.current ||
      agentCancelledRef.current
    ) return false;

    if (!isSuccess) {
      updateExecutionStep(stepOffset + 2, {
        status: 'failed',
        description: 'Action outcome could not be fully verified.',
      });
    }

    if (agentCancelledRef.current) {
      return false;
    }

    // Invalidate stale Action Space after DOM-mutating execution
    if (isSuccess && ['CLICK', 'TYPE', 'SELECT', 'NAVIGATE'].includes(action.actionType)) {
      setInteractiveElements([]);
    }

    addMessage({
      role: 'agent-action',
      content: `**Autonomous Action ${isSuccess ? 'Completed' : 'Failed'}:** ${action.actionType} on \`${action.targetNexusId || action.targetSelector || 'page'}\`.\n*Outcome:* ${verificationRes?.verifiedStateChange || 'State updated'} (${execTime}ms).`,
      actionDetails: action,
      verificationResult: verificationRes,
    });

    if (isManual || !isSuccess || action.actionType === 'COMPLETE' || action.actionType === 'FAIL') {
      setIsAgentRunning(false);
      activeWorkflowRef.current = null;
    }

    return isSuccess;
  };

  // Run next step in bounded multi-step agent loop
  const runAgentIteration = async (
    sessionId: string,
    goal: string,
    iteration: number,
    baseStepOffset: number,
    workflowEpoch: number = agentEpochRef.current
  ) => {
    if (workflowEpoch !== agentEpochRef.current) return;
    if (agentCancelledRef.current) {
      setIsAgentRunning(false);
      return;
    }
    if (iteration > MAX_AGENT_ITERATIONS) {
      addExecutionStep({
        stepNumber: baseStepOffset + 1,
        phase: 'VERIFY',
        description: `Stopped after reaching bounded limit of ${MAX_AGENT_ITERATIONS} steps. Goal completion was not confirmed.`,
        status: 'failed',
      });
      setIsAgentRunning(false);
      activeWorkflowRef.current = null;
      return;
    }

    let obs: Awaited<ReturnType<typeof observeActiveTabElements>>;
    try {
      obs = await observeActiveTabElements();
    } catch (err) {
      if (workflowEpoch !== agentEpochRef.current ||
          agentCancelledRef.current) return;
      addExecutionStep({
        stepNumber: baseStepOffset + 1,
        phase: 'OBSERVE',
        description: String(err),
        status: 'failed',
      });
      setIsAgentRunning(false);
      activeWorkflowRef.current = null;
      return;
    }
    if (workflowEpoch !== agentEpochRef.current) return;
    if (agentCancelledRef.current) {
      setIsAgentRunning(false);
      return;
    }

    addExecutionStep({
      stepNumber: baseStepOffset + 1,
      phase: 'OBSERVE',
      description: `[Cycle ${iteration}] Indexed ${obs.elements.length} visible interactive elements on ${pageContext?.domain || 'active tab'}.`,
      status: 'completed',
    });

    addExecutionStep({
      stepNumber: baseStepOffset + 2,
      phase: 'PLAN',
      description: `[Cycle ${iteration}] Planning next step for goal: "${goal}".`,
      status: 'completed',
    });

    try {
      const stepRes = await authFetch(`${API_BASE}/agent/step`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sessionId,
          goal,
          url: obs.url,
          title: obs.title,
          cleanedText: obs.cleanedText,
          elements: obs.elements,
        }),
      });

      if (workflowEpoch !== agentEpochRef.current) return;
    if (agentCancelledRef.current) {
        setIsAgentRunning(false);
        return;
      }

      if (!stepRes.ok) {
        const errBody = await stepRes.json().catch(() => ({}));
        throw new Error(errBody.detail || `Backend returned HTTP ${stepRes.status}`);
      }

      const stepData = await stepRes.json();
      if (workflowEpoch !== agentEpochRef.current ||
          agentCancelledRef.current) return;

      if (stepData.blocked) {
        addExecutionStep({
          stepNumber: baseStepOffset + 3,
          phase: 'VALIDATE',
          description: `Blocked by Security Policy: ${stepData.reason}`,
          status: 'failed',
        });
        setIsAgentRunning(false);
        activeWorkflowRef.current = null;
        return;
      }

      if (
        stepData.status === 'TASK_FAILED' ||
        stepData.action?.actionType === 'FAIL' ||
        stepData.success !== true
      ) {
        addExecutionStep({
          stepNumber: baseStepOffset + 3,
          phase: 'DECIDE',
          description: stepData.reasoning || stepData.reason ||
            'Agent could not safely complete the task.',
          status: 'failed',
        });
        setPendingApprovalAction(null);
        setIsAgentRunning(false);
        activeWorkflowRef.current = null;
        return;
      }

      if (!stepData.action) {
        throw new Error('Backend returned no browser action.');
      }

      const action: BrowserActionIntent = {
        ...stepData.action,
        observedTabId: obs.tabId,
        observedDocumentId: obs.documentId,
        observedUrl: obs.url,
      };

      addExecutionStep({
        stepNumber: baseStepOffset + 3,
        phase: 'DECIDE',
        description: `Decided: ${action.actionType} on ${action.targetNexusId || action.targetSelector || 'viewport'} (${action.reasoning}).`,
        status: 'completed',
      });

      addExecutionStep({
        stepNumber: baseStepOffset + 4,
        phase: 'VALIDATE',
        description: 'Action validated against selector whitelist and zero-RCE policy.',
        status: 'completed',
      });

      if (stepData.status === 'TASK_COMPLETED' || action.actionType === 'COMPLETE') {
        addExecutionStep({
          stepNumber: baseStepOffset + 5,
          phase: 'VERIFY',
          description: 'Goal determined to be complete. Workflow finished successfully.',
          status: 'completed',
        });
        setIsAgentRunning(false);
        activeWorkflowRef.current = null;
        return;
      }

      if (!['CLICK', 'TYPE', 'SELECT', 'SCROLL', 'NAVIGATE', 'WAIT_FOR_ELEMENT'].includes(action.actionType)) {
        throw new Error(`Unsupported browser action: ${action.actionType}`);
      }

      if (!['APPROVAL_REQUIRED', 'DISPATCH_AUTHORIZED'].includes(stepData.status)) {
        throw new Error(`Unexpected agent status: ${stepData.status}`);
      }

      if (action.requiresApproval && stepData.status !== 'APPROVAL_REQUIRED') {
        throw new Error('Required approval was not provided by backend.');
      }

      const approvalStepNum = baseStepOffset + 5;
      if (stepData.status === 'APPROVAL_REQUIRED') {
        addExecutionStep({
          stepNumber: approvalStepNum,
          phase: 'APPROVE',
          description: `Consequential action requires user authorization (${action.impactLevel.toUpperCase()} impact).`,
          status: 'waiting_approval',
        });
        activeWorkflowRef.current = { sessionId, goal, iteration, stepOffset: approvalStepNum, isManual: false };
        setPendingApprovalAction(action);
        return;
      }

      addExecutionStep({
        stepNumber: approvalStepNum,
        phase: 'APPROVE',
        description: 'Low-impact action auto-authorized by safety policy.',
        status: 'completed',
      });

      const ok = await executeAndVerifyAction(action, sessionId, approvalStepNum, false);
      if (workflowEpoch !== agentEpochRef.current ||
          agentCancelledRef.current) return;
      if (ok && !agentCancelledRef.current && action.actionType !== 'FAIL') {
        // Brief settle delay for DOM/navigation before next observation cycle
        await new Promise((r) => setTimeout(r, 350));
        await runAgentIteration(sessionId, goal, iteration + 1, approvalStepNum + 2, workflowEpoch);
      } else {
        setIsAgentRunning(false);
        activeWorkflowRef.current = null;
      }
    } catch (err: any) {
      if (workflowEpoch !== agentEpochRef.current ||
          agentCancelledRef.current) return;
      addExecutionStep({
        stepNumber: baseStepOffset + 3,
        phase: 'DECIDE',
        description: `Error communicating with agent backend: ${err.message}`,
        status: 'failed',
      });
      setIsAgentRunning(false);
      activeWorkflowRef.current = null;
    }
  };

  // Start Autonomous Agent Workflow
  const handleStartAgentWorkflow = async (goal: string) => {
    if (useNexusStore.getState().isAgentRunning) return;
    useNexusStore.getState().clearAgentState();
    useNexusStore.getState().setAgentGoal(goal);
    activeWorkflowRef.current = null;
    setCurrentSessionId(null);
    const workflowEpoch = ++agentEpochRef.current;
    agentCancelledRef.current = false;
    approvalInFlightRef.current = false;
    setIsAgentRunning(true);
    let sessionId = `sess-${Date.now()}`;

    // 1. Initialize session on backend
    try {
      const sessRes = await authFetch(`${API_BASE}/agent/session`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          goal,
          url: pageContext?.url || window.location.href,
          title: pageContext?.title || 'Active Webpage',
        }),
      });
      if (!sessRes.ok) {
        throw new Error(`Session initialization failed: HTTP ${sessRes.status}`);
      }
      const sessData = await sessRes.json();
      if (typeof sessData.sessionId !== 'string' || !sessData.sessionId) {
        throw new Error('Backend returned an invalid session ID.');
      }
      sessionId = sessData.sessionId;
    } catch (e) {
      if (workflowEpoch !== agentEpochRef.current ||
          agentCancelledRef.current) return;

      addExecutionStep({
        stepNumber: 1,
        phase: 'PLAN',
        description: `Agent session failed: ${String(e)}`,
        status: 'failed',
      });
      setIsAgentRunning(false);
      activeWorkflowRef.current = null;
      return;
    }
    if (
      workflowEpoch !== agentEpochRef.current ||
      agentCancelledRef.current
    ) return;

    setCurrentSessionId(sessionId);
    await runAgentIteration(sessionId, goal, 1, 0, workflowEpoch);
  };

  // Execute Approved Action (with duplicate-click guard + multi-step continuation)
  const handleApproveAction = async (action: BrowserActionIntent) => {
    if (approvalInFlightRef.current || agentCancelledRef.current) return;
    const workflowEpoch = agentEpochRef.current;
    approvalInFlightRef.current = true;
    try {
      setPendingApprovalAction(null);
      const wf = activeWorkflowRef.current;
      const stepOffset = wf?.stepOffset ?? 5;
      const sessionId = wf?.sessionId || currentSessionId || `sess-${Date.now()}`;

      try {
        if (!wf || !sessionId || wf.isManual) {
          throw new Error('No authorized backend workflow exists.');
        }

        const approvalRes = await authFetch(`${API_BASE}/agent/approval`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            sessionId,
            actionId: action.actionId,
            approved: true,
          }),
        });

        const approvalData = await approvalRes.json().catch(() => ({}));

        if (
          !approvalRes.ok ||
          approvalData.approved !== true ||
          approvalData.resumed !== true ||
          approvalData.graphStatus !== 'DISPATCH_AUTHORIZED' ||
          approvalData.actionId !== action.actionId ||
          approvalData.sessionId !== sessionId ||
          agentCancelledRef.current ||
          workflowEpoch !== agentEpochRef.current ||
          activeWorkflowRef.current !== wf
        ) {
          throw new Error('Backend did not authorize this action.');
        }

        updateExecutionStep(stepOffset, {
          status: 'completed',
          description: 'User approval confirmed by backend.',
        });
      } catch (err) {
        if (workflowEpoch !== agentEpochRef.current ||
            agentCancelledRef.current) return;

        updateExecutionStep(stepOffset, {
          status: 'failed',
          description: `Approval blocked: ${String(err)}`,
        });
        setIsAgentRunning(false);
        activeWorkflowRef.current = null;
        return;
      }

      const ok = await executeAndVerifyAction(action, sessionId, stepOffset, wf?.isManual ?? true);
      if (workflowEpoch !== agentEpochRef.current ||
          agentCancelledRef.current) return;
      if (ok && wf && !wf.isManual && !agentCancelledRef.current && action.actionType !== 'COMPLETE' && action.actionType !== 'FAIL') {
        await new Promise((r) => setTimeout(r, 350));
        await runAgentIteration(sessionId, wf.goal, wf.iteration + 1, stepOffset + 2, workflowEpoch);
      } else {
        setIsAgentRunning(false);
        activeWorkflowRef.current = null;
      }
    } finally {
      if (workflowEpoch === agentEpochRef.current) {
        approvalInFlightRef.current = false;
      }
    }
  };

  const handleRejectAction = async () => {
    const action = pendingApprovalAction;
    const wf = activeWorkflowRef.current;
    const stepOffset = wf?.stepOffset ?? 5;
    setPendingApprovalAction(null);
    activeWorkflowRef.current = null;
    updateExecutionStep(stepOffset, { status: 'failed', description: 'User declined action execution at Human Approval Gate.' });
    setIsAgentRunning(false);

    if (currentSessionId && action) {
      try {
        await authFetch(`${API_BASE}/agent/approval`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            sessionId: currentSessionId,
            actionId: action.actionId,
            approved: false,
          }),
        });
      } catch (e) {
        console.warn('[Nexus AI] Could not record rejection on backend:', e);
      }
    }
  };

  const handleCancelAgentWorkflow = async () => {
    const cancellationEpoch = ++agentEpochRef.current;
    agentCancelledRef.current = true;
    activeWorkflowRef.current = null;
    if (currentSessionId) {
      try {
        await authFetch(`${API_BASE}/agent/cancel`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ sessionId: currentSessionId }),
        });
      } catch (e) {
        console.warn('[Nexus AI] Could not cancel session on backend:', e);
      }
    }
    if (cancellationEpoch !== agentEpochRef.current) return;

    setPendingApprovalAction(null);
    setIsAgentRunning(false);
    addExecutionStep({
      stepNumber: 99,
      phase: 'VERIFY',
      description: 'Workflow cancelled by user.',
      status: 'failed',
    });
  };

  const handleSendMessage = async (text: string) => {
    if (!text.trim() || useNexusStore.getState().isGenerating) return;
    const contextSnapshot = pageContext;
    const epochSnapshot = contextEpochRef.current;

    if (activeRequestAbortRef.current) activeRequestAbortRef.current.abort();
    const controller = new AbortController();
    activeRequestAbortRef.current = controller;

    addMessage({ role: 'user', content: text });
    addMessage({ role: 'assistant', content: '' });
    setIsGenerating(true);

    try {
      const res = await authFetch(`${API_BASE}/context/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: controller.signal,
        body: JSON.stringify({
          prompt: text,
          contextText: contextSnapshot?.cleanedText || '',
          pageTitle: contextSnapshot?.title || '',
        }),
      });

      if (epochSnapshot !== contextEpochRef.current) return;

      if (res.status === 401) {
        setIsLoginModalOpen(true);
        replaceLastMessage('**Authentication Required:** Please sign in to ask questions with Nexus AI.');
        return;
      }

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        replaceLastMessage(`**Chat Failed (HTTP ${res.status}):** ${errData.detail || 'Unexpected backend error.'}`);
        return;
      }

      if (!res.body) {
        // Fallback to non-streaming /context/chat if ReadableStream is unavailable
        const fallbackRes = await authFetch(`${API_BASE}/context/chat`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          signal: controller.signal,
          body: JSON.stringify({
            prompt: text,
            contextText: contextSnapshot?.cleanedText || '',
            pageTitle: contextSnapshot?.title || '',
          }),
        });
        const data = await fallbackRes.json().catch(() => ({}));
        if (!fallbackRes.ok || data.error) {
          replaceLastMessage(`**AI Error:** ${data.error || data.detail || `HTTP ${fallbackRes.status}`}`);
          return;
        }
        replaceLastMessage(data.reply || '_No response returned._');
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let receivedAnyContent = false;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        if (epochSnapshot !== contextEpochRef.current) {
          controller.abort();
          return;
        }

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() ?? '';

        for (const rawLine of lines) {
          const line = rawLine.trim();
          if (!line.startsWith('data:')) continue;
          const payloadStr = line.slice(5).trim();
          if (payloadStr === '[DONE]') {
            break;
          }
          try {
            const parsed = JSON.parse(payloadStr);
            if (parsed.error) {
              replaceLastMessage(`**AI Provider Error:** ${parsed.error}`);
              return;
            }
            if (typeof parsed.chunk === 'string' && parsed.chunk.length > 0) {
              receivedAnyContent = true;
              updateLastMessage(parsed.chunk);
            }
          } catch {
            // Ignore malformed SSE keep-alive lines
          }
        }
      }

      if (!receivedAnyContent) {
        replaceLastMessage('_No response content was returned by the AI provider._');
      }
    } catch (err: any) {
      if (err?.name === 'AbortError') {
        replaceLastMessage('_Request cancelled because the active tab changed._');
      } else {
        replaceLastMessage(`**Network Error:** Unable to reach Nexus AI backend (${err?.message || 'connection failed'}).`);
      }
    } finally {
      if (activeRequestAbortRef.current === controller) {
        activeRequestAbortRef.current = null;
      }
      setIsGenerating(false);
    }
  };

  return (
    <div className="flex flex-col h-screen w-full bg-gray-50 dark:bg-nexus-darkBg select-text">
      <Header onRefreshContext={fetchPageContext} />

      <main className="flex-1 min-h-0 overflow-hidden flex flex-col p-2 space-y-2">
        <PageContextCard
          onSummarize={handleSummarize}
          onExplainSelection={handleExplainSelection}
          onScanActions={handleScanActions}
        />

        <div className="flex-1 min-h-0 bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl overflow-hidden shadow-xs">
          {activeTabNav === 'chat' && (
            <ChatTab
              onSendMessage={handleSendMessage}
              onCancelGeneration={() => {
                if (activeRequestAbortRef.current) {
                  activeRequestAbortRef.current.abort();
                  activeRequestAbortRef.current = null;
                }
                setIsGenerating(false);
              }}
            />
          )}
          {activeTabNav === 'agent' && (
            <AgentTab
              onStartAgentWorkflow={handleStartAgentWorkflow}
              onCancelAgentWorkflow={handleCancelAgentWorkflow}
              onExecuteManualAction={() => {
                addMessage({
                  role: 'assistant',
                  content: 'Manual execution is temporarily disabled. Use an authorized agent workflow instead.',
                });
                setActiveTabNav('chat');
              }}
              onHighlightElement={handleHighlightElement}
            />
          )}
          {activeTabNav === 'rag' && <RagMemoryTab />}
          {activeTabNav === 'jobs' && <JobCopilotTab />}
          {activeTabNav === 'tabs' && <TabManagerTab />}
        </div>
      </main>

      {/* Bottom Navigation */}
      <nav className="h-14 border-t border-gray-200 dark:border-nexus-darkBorder bg-white dark:bg-nexus-darkCard flex items-center justify-around px-2 py-1">
        <button
          onClick={() => setActiveTabNav('chat')}
          className={`flex flex-col items-center justify-center flex-1 py-1 rounded-lg transition-colors ${
            activeTabNav === 'chat'
              ? 'text-blue-600 dark:text-blue-400 font-semibold'
              : 'text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white'
          }`}
        >
          <MessageSquare size={16} />
          <span className="text-[10px] mt-0.5">Chat</span>
        </button>

        <button
          onClick={() => setActiveTabNav('agent')}
          className={`flex flex-col items-center justify-center flex-1 py-1 rounded-lg transition-colors ${
            activeTabNav === 'agent'
              ? 'text-blue-600 dark:text-blue-400 font-semibold'
              : 'text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white'
          }`}
        >
          <Bot size={16} />
          <span className="text-[10px] mt-0.5">Agent</span>
        </button>

        <button
          onClick={() => setActiveTabNav('rag')}
          className={`flex flex-col items-center justify-center flex-1 py-1 rounded-lg transition-colors ${
            activeTabNav === 'rag'
              ? 'text-blue-600 dark:text-blue-400 font-semibold'
              : 'text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white'
          }`}
        >
          <Database size={16} />
          <span className="text-[10px] mt-0.5">Memory</span>
        </button>

        <button
          onClick={() => setActiveTabNav('jobs')}
          className={`flex flex-col items-center justify-center flex-1 py-1 rounded-lg transition-colors ${
            activeTabNav === 'jobs'
              ? 'text-blue-600 dark:text-blue-400 font-semibold'
              : 'text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white'
          }`}
        >
          <Briefcase size={16} />
          <span className="text-[10px] mt-0.5">Jobs</span>
        </button>

        <button
          onClick={() => setActiveTabNav('tabs')}
          className={`flex flex-col items-center justify-center flex-1 py-1 rounded-lg transition-colors ${
            activeTabNav === 'tabs'
              ? 'text-blue-600 dark:text-blue-400 font-semibold'
              : 'text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white'
          }`}
        >
          <Layers size={16} />
          <span className="text-[10px] mt-0.5">Tabs</span>
        </button>
      </nav>

      {/* Human Approval Gate Modal */}
      {pendingApprovalAction && (
        <ApprovalModal
          action={pendingApprovalAction}
          onApprove={handleApproveAction}
          onReject={handleRejectAction}
        />
      )}

      {/* OAuth 2.0 PKCE Login Modal */}
      <LoginModal />
    </div>
  );
};

export default App;
