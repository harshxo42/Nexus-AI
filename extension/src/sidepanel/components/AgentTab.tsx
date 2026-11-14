import React, { useState } from 'react';
import { Play, RotateCcw, Eye, ShieldCheck, CheckCircle2, Clock, AlertCircle } from 'lucide-react';
import { useNexusStore } from '../store/useNexusStore';
import { BrowserActionIntent } from '../../types/messages';

interface AgentTabProps {
  onStartAgentWorkflow: (goal: string) => void;
  onExecuteManualAction: (action: BrowserActionIntent) => void;
  onHighlightElement: (nexusId: string, highlight: boolean) => void;
}

export const AgentTab: React.FC<AgentTabProps> = ({
  onStartAgentWorkflow,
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

  const filteredElements = interactiveElements.filter(
    (el) =>
      el.text.toLowerCase().includes(filterQuery.toLowerCase()) ||
      el.tagName.toLowerCase().includes(filterQuery.toLowerCase()) ||
      el.nexusId.toLowerCase().includes(filterQuery.toLowerCase())
  );

  const handleStart = (e: React.FormEvent) => {
    e.preventDefault();
    if (!agentGoal.trim() || isAgentRunning) return;
    onStartAgentWorkflow(agentGoal.trim());
  };

  return (
    <div className="flex flex-col h-[calc(100vh-140px)] overflow-y-auto px-4 py-3 space-y-4">
      {/* Agent Task Input */}
      <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2.5">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-gray-900 dark:text-white flex items-center space-x-1.5">
            <ShieldCheck size={14} className="text-blue-500" />
            <span>Agentic Browser Workflow</span>
          </span>
          <span className="text-[10px] text-gray-400">HITL Protected</span>
        </div>

        <form onSubmit={handleStart} className="space-y-2">
          <textarea
            value={agentGoal}
            onChange={(e) => setAgentGoal(e.target.value)}
            disabled={isAgentRunning}
            placeholder="E.g., Click the 'Documentation' button, scroll down, and find the API authentication section..."
            rows={3}
            className="w-full bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg p-2 text-xs text-gray-900 dark:text-white placeholder-gray-400 outline-none focus:border-blue-500 resize-none"
          />

          <div className="flex items-center space-x-2">
            <button
              type="submit"
              disabled={!agentGoal.trim() || isAgentRunning}
              className="flex-1 py-1.5 px-3 bg-blue-600 hover:bg-blue-700 disabled:opacity-40 text-white text-xs font-semibold rounded-lg flex items-center justify-center space-x-1.5 transition-colors"
            >
              <Play size={12} />
              <span>{isAgentRunning ? 'Running Plan...' : 'Execute Agent Plan'}</span>
            </button>

            {executionSteps.length > 0 && (
              <button
                type="button"
                onClick={clearAgentState}
                disabled={isAgentRunning}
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
          <h3 className="text-xs font-semibold text-gray-900 dark:text-white">Execution Trace</h3>
          <div className="space-y-2">
            {executionSteps.map((step) => (
              <div
                key={step.stepNumber}
                className="flex items-start space-x-2 text-xs p-2 rounded-lg bg-gray-50 dark:bg-gray-900/60 border border-gray-100 dark:border-gray-800"
              >
                <div className="mt-0.5">
                  {step.status === 'completed' && <CheckCircle2 size={13} className="text-emerald-500" />}
                  {step.status === 'running' && <Clock size={13} className="text-blue-500 animate-spin" />}
                  {step.status === 'waiting_approval' && <AlertCircle size={13} className="text-amber-500" />}
                  {step.status === 'failed' && <AlertCircle size={13} className="text-red-500" />}
                  {step.status === 'pending' && <div className="w-3 h-3 rounded-full border border-gray-300 dark:border-gray-600" />}
                </div>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center space-x-1.5">
                    <span className="font-mono text-[10px] px-1 bg-gray-200 dark:bg-gray-800 rounded font-semibold text-gray-700 dark:text-gray-300">
                      {step.phase}
                    </span>
                    <span className="font-medium text-gray-900 dark:text-gray-100 text-[11px] truncate">
                      Step {step.stepNumber}
                    </span>
                  </div>
                  <p className="text-[11px] text-gray-600 dark:text-gray-400 mt-0.5">{step.description}</p>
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
          <p className="text-[11px] text-gray-400 italic">No elements indexed yet. Click "Scan Elements" above.</p>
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
                  </div>
                  <p className="text-gray-700 dark:text-gray-300 truncate font-medium">
                    {el.text || el.selector}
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
                    onClick={() =>
                      onExecuteManualAction({
                        actionId: `act-${Date.now()}`,
                        actionType: el.tagName === 'input' ? 'TYPE' : 'CLICK',
                        targetNexusId: el.nexusId,
                        targetSelector: el.selector,
                        inputValue: el.tagName === 'input' ? 'test query' : undefined,
                        reasoning: `Manual trigger for element ${el.nexusId} ("${el.text}")`,
                        requiresApproval: true,
                        confidenceScore: 1.0,
                        impactLevel: el.tagName === 'button' ? 'medium' : 'low',
                      })
                    }
                    className="px-1.5 py-0.5 bg-blue-50 dark:bg-blue-950/40 hover:bg-blue-100 dark:hover:bg-blue-900/50 text-blue-600 dark:text-blue-300 font-semibold rounded text-[10px] transition-colors"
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
