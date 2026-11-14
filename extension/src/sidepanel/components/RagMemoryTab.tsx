import React, { useState } from 'react';
import { Bookmark, Search, Database, Check, Trash2 } from 'lucide-react';
import { useNexusStore } from '../store/useNexusStore';

interface SavedMemory {
  id: string;
  title: string;
  url: string;
  domain: string;
  timestamp: number;
  chunksCount: number;
}

export const RagMemoryTab: React.FC = () => {
  const { pageContext } = useNexusStore();
  const [savedMemories, setSavedMemories] = useState<SavedMemory[]>([
    {
      id: 'mem-1',
      title: 'LangGraph Multi-Agent Orchestration Docs',
      url: 'https://langchain-ai.github.io/langgraph/',
      domain: 'github.io',
      timestamp: Date.now() - 3600000 * 2,
      chunksCount: 8,
    },
    {
      id: 'mem-2',
      title: 'Chrome Manifest V3 Migration Guide',
      url: 'https://developer.chrome.com/docs/extensions/mv3/',
      domain: 'developer.chrome.com',
      timestamp: Date.now() - 3600000 * 24,
      chunksCount: 14,
    },
  ]);
  const [searchQuery, setSearchQuery] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [justSaved, setJustSaved] = useState(false);

  const handleSaveCurrentPage = () => {
    if (!pageContext) return;
    setIsSaving(true);
    setTimeout(() => {
      const newMemory: SavedMemory = {
        id: `mem-${Date.now()}`,
        title: pageContext.title,
        url: pageContext.url,
        domain: pageContext.domain,
        timestamp: Date.now(),
        chunksCount: Math.ceil(pageContext.wordCount / 250),
      };
      setSavedMemories([newMemory, ...savedMemories]);
      setIsSaving(false);
      setJustSaved(true);
      setTimeout(() => setJustSaved(false), 2000);
    }, 600);
  };

  const handleDelete = (id: string) => {
    setSavedMemories(savedMemories.filter((m) => m.id !== id));
  };

  const filtered = savedMemories.filter(
    (m) =>
      m.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      m.domain.toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div className="flex flex-col h-[calc(100vh-140px)] overflow-y-auto px-4 py-3 space-y-4">
      {/* Save Current Page Button */}
      <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-gray-900 dark:text-white flex items-center space-x-1.5">
            <Database size={14} className="text-blue-500" />
            <span>RAG Knowledge Memory</span>
          </span>
          <span className="text-[10px] text-gray-400">pgvector Indexed</span>
        </div>

        <p className="text-[11px] text-gray-600 dark:text-gray-400">
          Save the current page into your persistent knowledge vector store for semantic search and grounded answers.
        </p>

        <button
          onClick={handleSaveCurrentPage}
          disabled={!pageContext || isSaving || justSaved}
          className={`w-full py-2 px-3 text-xs font-semibold rounded-lg flex items-center justify-center space-x-1.5 transition-all ${
            justSaved
              ? 'bg-emerald-600 text-white'
              : 'bg-blue-600 hover:bg-blue-700 text-white shadow-xs'
          } disabled:opacity-50`}
        >
          {justSaved ? (
            <>
              <Check size={14} />
              <span>Page Chunked & Indexed!</span>
            </>
          ) : (
            <>
              <Bookmark size={14} />
              <span>{isSaving ? 'Extracting & Embedding...' : 'Index Current Webpage'}</span>
            </>
          )}
        </button>
      </div>

      {/* Semantic Memory Search */}
      <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-3">
        <div className="flex items-center space-x-2 bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg px-2.5 py-1.5">
          <Search size={13} className="text-gray-400" />
          <input
            type="text"
            placeholder="Search saved knowledge with pgvector..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="flex-1 bg-transparent border-none outline-none text-xs text-gray-900 dark:text-white placeholder-gray-400"
          />
        </div>

        <div className="space-y-2">
          {filtered.map((mem) => (
            <div
              key={mem.id}
              className="p-2.5 rounded-lg border border-gray-100 dark:border-gray-800 bg-gray-50/50 dark:bg-gray-900/40 hover:border-gray-200 dark:hover:border-gray-700 space-y-1 transition-colors"
            >
              <div className="flex items-start justify-between">
                <h4 className="text-xs font-medium text-gray-900 dark:text-gray-100 line-clamp-1">
                  {mem.title}
                </h4>
                <button
                  onClick={() => handleDelete(mem.id)}
                  className="text-gray-400 hover:text-red-500 p-0.5 transition-colors"
                >
                  <Trash2 size={12} />
                </button>
              </div>

              <div className="flex items-center justify-between text-[10px] text-gray-500 dark:text-gray-400">
                <span className="truncate max-w-[150px]">{mem.domain}</span>
                <span>{mem.chunksCount} chunks embedded</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
