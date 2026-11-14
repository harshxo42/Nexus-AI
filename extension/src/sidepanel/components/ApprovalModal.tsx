import React from 'react';
import { Check, X, ShieldAlert, Zap } from 'lucide-react';
import { BrowserActionIntent } from '../../types/messages';

interface ApprovalModalProps {
  action: BrowserActionIntent;
  onApprove: (action: BrowserActionIntent) => void;
  onReject: () => void;
}

export const ApprovalModal: React.FC<ApprovalModalProps> = ({ action, onApprove, onReject }) => {
  const isHighImpact = action.impactLevel === 'high';

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-2xl max-w-sm w-full p-4 shadow-2xl space-y-3.5 animate-in fade-in zoom-in-95 duration-150">
        <div className="flex items-center space-x-2.5">
          <div
            className={`w-9 h-9 rounded-xl flex items-center justify-center text-white ${
              isHighImpact ? 'bg-amber-600' : 'bg-blue-600'
            }`}
          >
            {isHighImpact ? <ShieldAlert size={20} /> : <Zap size={20} />}
          </div>
          <div>
            <h3 className="text-sm font-bold text-gray-900 dark:text-white">Action Approval Required</h3>
            <p className="text-[11px] text-gray-500 dark:text-gray-400">
              Nexus AI is requesting permission to interact with the page.
            </p>
          </div>
        </div>

        <div className="bg-gray-50 dark:bg-gray-800/80 rounded-xl p-3 border border-gray-200 dark:border-gray-700 space-y-2 text-xs">
          <div className="flex justify-between items-center text-[11px]">
            <span className="text-gray-500 dark:text-gray-400">Action Type:</span>
            <span className="font-mono font-bold px-1.5 py-0.5 rounded bg-blue-100 text-blue-700 dark:bg-blue-900/60 dark:text-blue-300">
              {action.actionType}
            </span>
          </div>

          {action.targetNexusId && (
            <div className="flex justify-between items-center text-[11px]">
              <span className="text-gray-500 dark:text-gray-400">Target Element:</span>
              <span className="font-mono text-gray-700 dark:text-gray-300 truncate max-w-[180px]">
                {action.targetNexusId} ({action.targetSelector || 'element'})
              </span>
            </div>
          )}

          {action.inputValue && (
            <div className="flex justify-between items-center text-[11px]">
              <span className="text-gray-500 dark:text-gray-400">Input Value:</span>
              <span className="font-semibold text-gray-800 dark:text-gray-200 truncate max-w-[180px]">
                "{action.inputValue}"
              </span>
            </div>
          )}

          <div className="pt-1.5 border-t border-gray-200 dark:border-gray-700 text-[11px]">
            <span className="text-gray-500 dark:text-gray-400 block mb-0.5">Agent Reasoning:</span>
            <p className="text-gray-700 dark:text-gray-300 italic">{action.reasoning}</p>
          </div>

          <div className="flex justify-between items-center text-[10px] text-gray-500 dark:text-gray-400 pt-1">
            <span>Confidence Score: {Math.round(action.confidenceScore * 100)}%</span>
            <span
              className={`px-1.5 py-0.5 rounded font-medium ${
                isHighImpact
                  ? 'bg-red-100 text-red-700 dark:bg-red-950/60 dark:text-red-300'
                  : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
              }`}
            >
              {action.impactLevel.toUpperCase()} IMPACT
            </span>
          </div>
        </div>

        <div className="flex items-center space-x-2 pt-1">
          <button
            onClick={onReject}
            className="flex-1 py-2 px-3 border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 text-gray-700 dark:text-gray-300 text-xs font-semibold rounded-xl flex items-center justify-center space-x-1.5 transition-colors"
          >
            <X size={14} />
            <span>Reject</span>
          </button>

          <button
            onClick={() => onApprove(action)}
            className="flex-1 py-2 px-3 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-xl flex items-center justify-center space-x-1.5 shadow-md shadow-blue-600/20 transition-all hover:scale-[1.02]"
          >
            <Check size={14} />
            <span>Approve & Execute</span>
          </button>
        </div>
      </div>
    </div>
  );
};
