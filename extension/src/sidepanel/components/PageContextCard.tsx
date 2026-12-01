import React from 'react';
import { Globe, FileText, MousePointer, Sparkles, CheckCircle2 } from 'lucide-react';
import { useNexusStore } from '../store/useNexusStore';

interface PageContextCardProps {
  onSummarize: () => void;
  onExplainSelection: () => void;
  onScanActions: () => void;
}

export const PageContextCard: React.FC<PageContextCardProps> = ({
  onSummarize,
  onExplainSelection,
  onScanActions,
}) => {
  const { pageContext, isLoadingContext, interactiveElements } = useNexusStore();

  if (isLoadingContext) {
    return (
      <div className="p-3 bg-blue-50/50 dark:bg-blue-950/20 border border-blue-200 dark:border-blue-900/50 rounded-xl animate-pulse">
        <div className="h-4 bg-blue-200 dark:bg-blue-800 rounded w-3/4 mb-2"></div>
        <div className="h-3 bg-blue-100 dark:bg-blue-900/40 rounded w-1/2"></div>
      </div>
    );
  }

  if (!pageContext) {
    return (
      <div className="p-4 bg-gray-50 dark:bg-gray-850 border border-dashed border-gray-300 dark:border-gray-700 rounded-xl text-center">
        <p className="text-xs text-gray-500 dark:text-gray-400">
          No webpage context available. Open a webpage and click refresh.
        </p>
      </div>
    );
  }

  return (
    <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2.5">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex items-center space-x-1.5 text-[11px] text-gray-500 dark:text-gray-400 mb-0.5">
            <Globe size={12} className="text-blue-500 shrink-0" />
            <span className="font-medium truncate">{pageContext.domain}</span>
            <span>•</span>
            <span>{pageContext.wordCount} words</span>
          </div>
          <h2 className="text-xs font-semibold text-gray-900 dark:text-gray-100 truncate" title={pageContext.title}>
            {pageContext.title}
          </h2>
        </div>
        <div className="flex items-center space-x-1 px-1.5 py-0.5 rounded text-[10px] font-medium bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
          <CheckCircle2 size={11} />
          <span>Synced</span>
        </div>
      </div>

      {pageContext.hasSelection && (
        <div className="p-2 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/50 rounded-lg text-[11px] text-amber-900 dark:text-amber-200">
          <span className="font-semibold">Selection detected: </span>
          <span className="italic line-clamp-1">"{pageContext.selectedText}"</span>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-gray-100 dark:border-gray-800/80">
        <button
          onClick={onSummarize}
          className="flex-1 min-w-[92px] py-1.5 px-2 bg-blue-50 hover:bg-blue-100 dark:bg-blue-950/40 dark:hover:bg-blue-900/50 text-blue-700 dark:text-blue-300 text-[11px] font-medium rounded-lg flex items-center justify-center space-x-1 transition-colors whitespace-nowrap"
        >
          <Sparkles size={12} className="shrink-0" />
          <span>Summarize</span>
        </button>

        {pageContext.hasSelection && (
          <button
            onClick={onExplainSelection}
            className="flex-1 min-w-[82px] py-1.5 px-2 bg-amber-50 hover:bg-amber-100 dark:bg-amber-950/40 dark:hover:bg-amber-900/50 text-amber-700 dark:text-amber-300 text-[11px] font-medium rounded-lg flex items-center justify-center space-x-1 transition-colors whitespace-nowrap"
          >
            <FileText size={12} className="shrink-0" />
            <span>Explain</span>
          </button>
        )}

        <button
          onClick={onScanActions}
          className="flex-1 min-w-[116px] py-1.5 px-2 bg-gray-100 hover:bg-gray-200 dark:bg-gray-800 dark:hover:bg-gray-700 text-gray-700 dark:text-gray-300 text-[11px] font-medium rounded-lg flex items-center justify-center space-x-1 transition-colors whitespace-nowrap"
        >
          <MousePointer size={12} className="shrink-0" />
          <span>Scan ({interactiveElements.length})</span>
        </button>
      </div>
    </div>
  );
};
