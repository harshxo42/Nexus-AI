import React, { useState, useEffect } from 'react';
import {
  Bookmark,
  Search,
  Database,
  Check,
  Trash2,
  ExternalLink,
  Sparkles,
  AlertCircle,
  RefreshCw,
  Layers,
} from 'lucide-react';
import { useNexusStore } from '../store/useNexusStore';

const BACKEND_URL = 'http://localhost:8000';

interface SavedDocument {
  id: number;
  title: string;
  url: string;
  domain: string;
  created_at: string | null;
  chunks_count: number;
}

interface SearchResult {
  chunk_id: number;
  document_id: number;
  title: string;
  url: string;
  domain: string;
  content: string;
  similarity: number;
  metadata?: Record<string, any>;
}

interface RAGSource {
  source_index: number;
  chunk_id: number;
  document_id: number;
  title: string;
  url: string;
  domain: string;
  similarity: number;
  snippet: string;
}

interface RAGAnswer {
  question: string;
  answer: string;
  sources: RAGSource[];
  chunks_used: number;
  provider: string;
  is_mock: boolean;
  sufficient_evidence: boolean;
}

export const RagMemoryTab: React.FC = () => {
  const { pageContext, accessToken } = useNexusStore();

  const getHeaders = (extra: Record<string, string> = {}) => {
    const headers: Record<string, string> = { ...extra };
    if (accessToken) {
      headers['Authorization'] = `Bearer ${accessToken}`;
    }
    return headers;
  };

  // Documents list
  const [documents, setDocuments] = useState<SavedDocument[]>([]);
  const [isLoadingDocs, setIsLoadingDocs] = useState(false);
  const [docsError, setDocsError] = useState<string | null>(null);

  // Ingestion state
  const [isSaving, setIsSaving] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  // Mode: 'browse' | 'search' | 'ask'
  const [viewMode, setViewMode] = useState<'browse' | 'search' | 'ask'>('browse');

  // Semantic Search state
  const [searchQuery, setSearchQuery] = useState('');
  const [isSearching, setIsSearching] = useState(false);
  const [searchResults, setSearchResults] = useState<SearchResult[]>([]);
  const [searchError, setSearchError] = useState<string | null>(null);

  // Ask RAG state
  const [askQuestion, setAskQuestion] = useState('');
  const [isAsking, setIsAsking] = useState(false);
  const [ragAnswer, setRagAnswer] = useState<RAGAnswer | null>(null);
  const [askError, setAskError] = useState<string | null>(null);

  // Fetch documents on mount or auth change
  useEffect(() => {
    fetchDocuments();
  }, [accessToken]);

  const fetchDocuments = async () => {
    setIsLoadingDocs(true);
    setDocsError(null);
    try {
      const res = await fetch(`${BACKEND_URL}/api/v1/rag/documents?limit=50`, {
        headers: getHeaders(),
      });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}: ${res.statusText}`);
      }
      const data = await res.json();
      setDocuments(data.documents || []);
    } catch (err: any) {
      setDocsError('Unable to connect to backend memory. Ensure FastAPI is running on port 8000.');
    } finally {
      setIsLoadingDocs(false);
    }
  };

  const handleSaveCurrentPage = async () => {
    if (!pageContext) return;
    setIsSaving(true);
    setSaveError(null);
    setSaveSuccess(false);

    try {
      const res = await fetch(`${BACKEND_URL}/api/v1/rag/index`, {
        method: 'POST',
        headers: getHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          title: pageContext.title,
          url: pageContext.url,
          domain: pageContext.domain,
          cleanedText: pageContext.cleanedText || pageContext.title,
          chunk_size: 400,
          chunk_overlap: 50,
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `HTTP ${res.status}`);
      }

      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 3000);
      fetchDocuments();
    } catch (err: any) {
      setSaveError(err.message || 'Failed to index page.');
    } finally {
      setIsSaving(false);
    }
  };

  const handleDeleteDocument = async (id: number) => {
    try {
      const res = await fetch(`${BACKEND_URL}/api/v1/rag/documents/${id}`, {
        method: 'DELETE',
        headers: getHeaders(),
      });
      if (res.ok) {
        setDocuments(documents.filter((d) => d.id !== id));
      }
    } catch (err) {
      console.error('Delete error:', err);
    }
  };

  const handleSemanticSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;

    setIsSearching(true);
    setSearchError(null);
    try {
      const res = await fetch(`${BACKEND_URL}/api/v1/rag/search`, {
        method: 'POST',
        headers: getHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          query: searchQuery.trim(),
          limit: 5,
        }),
      });

      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }

      const data = await res.json();
      setSearchResults(data.results || []);
    } catch (err: any) {
      setSearchError('Search failed. Check backend connection.');
    } finally {
      setIsSearching(false);
    }
  };

  const handleAskRAG = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!askQuestion.trim()) return;

    setIsAsking(true);
    setAskError(null);
    setRagAnswer(null);

    try {
      const res = await fetch(`${BACKEND_URL}/api/v1/rag/ask`, {
        method: 'POST',
        headers: getHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          question: askQuestion.trim(),
          top_k: 4,
          min_similarity: 0.35,
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `HTTP ${res.status}`);
      }

      const data: RAGAnswer = await res.json();
      setRagAnswer(data);
    } catch (err: any) {
      setAskError(err.message || 'RAG query failed.');
    } finally {
      setIsAsking(false);
    }
  };

  return (
    <div className="flex flex-col h-[calc(100vh-140px)] overflow-y-auto px-4 py-3 space-y-4">
      {/* 1. Ingest Current Webpage Card */}
      <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-gray-900 dark:text-white flex items-center space-x-1.5">
            <Database size={14} className="text-blue-500" />
            <span>RAG Knowledge Memory</span>
          </span>
          <span className="text-[10px] px-2 py-0.5 rounded-full bg-blue-50 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400 font-medium">
            pgvector (768-dim)
          </span>
        </div>

        <p className="text-[11px] text-gray-600 dark:text-gray-400">
          Save the permitted webpage into your persistent PostgreSQL/pgvector store for source-grounded answers.
        </p>

        {saveError && (
          <div className="p-2 rounded-lg bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900/50 flex items-center space-x-1.5 text-xs text-red-600 dark:text-red-400">
            <AlertCircle size={13} className="shrink-0" />
            <span>{saveError}</span>
          </div>
        )}

        <button
          onClick={handleSaveCurrentPage}
          disabled={!pageContext || isSaving || saveSuccess}
          className={`w-full py-2 px-3 text-xs font-semibold rounded-lg flex items-center justify-center space-x-1.5 transition-all ${
            saveSuccess
              ? 'bg-emerald-600 text-white shadow-xs'
              : 'bg-blue-600 hover:bg-blue-700 text-white shadow-xs'
          } disabled:opacity-50`}
        >
          {saveSuccess ? (
            <>
              <Check size={14} />
              <span>Page Chunked & Vector Indexed!</span>
            </>
          ) : (
            <>
              <Bookmark size={14} />
              <span>{isSaving ? 'Extracting & Embedding...' : 'Index Current Webpage'}</span>
            </>
          )}
        </button>
      </div>

      {/* 2. Mode Navigation (Browse Saved | Semantic Search | Ask Q&A) */}
      <div className="flex rounded-lg bg-gray-100 dark:bg-gray-800/80 p-0.5 border border-gray-200 dark:border-gray-700 text-xs font-medium">
        <button
          onClick={() => setViewMode('browse')}
          className={`flex-1 py-1 px-2 rounded-md transition-colors flex items-center justify-center space-x-1 ${
            viewMode === 'browse'
              ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-xs'
              : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
          }`}
        >
          <Layers size={12} />
          <span>Saved ({documents.length})</span>
        </button>
        <button
          onClick={() => setViewMode('search')}
          className={`flex-1 py-1 px-2 rounded-md transition-colors flex items-center justify-center space-x-1 ${
            viewMode === 'search'
              ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-xs'
              : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
          }`}
        >
          <Search size={12} />
          <span>Search</span>
        </button>
        <button
          onClick={() => setViewMode('ask')}
          className={`flex-1 py-1 px-2 rounded-md transition-colors flex items-center justify-center space-x-1 ${
            viewMode === 'ask'
              ? 'bg-white dark:bg-gray-700 text-blue-600 dark:text-blue-400 shadow-xs'
              : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
          }`}
        >
          <Sparkles size={12} />
          <span>Ask RAG</span>
        </button>
      </div>

      {/* 3. Browse Saved Documents View */}
      {viewMode === 'browse' && (
        <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-3">
          <div className="flex items-center justify-between text-xs font-semibold text-gray-900 dark:text-white">
            <span>Saved Knowledge Documents</span>
            <button
              onClick={fetchDocuments}
              className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 p-1"
              title="Refresh documents"
            >
              <RefreshCw size={12} className={isLoadingDocs ? 'animate-spin' : ''} />
            </button>
          </div>

          {docsError && (
            <div className="p-2 rounded-lg bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900/50 text-xs text-red-600 dark:text-red-400">
              {docsError}
            </div>
          )}

          {isLoadingDocs ? (
            <div className="py-6 text-center text-xs text-gray-400 animate-pulse">
              Loading saved documents...
            </div>
          ) : documents.length === 0 ? (
            <div className="py-6 text-center text-xs text-gray-400 space-y-1">
              <Database size={24} className="mx-auto text-gray-300 dark:text-gray-600" />
              <p>No documents saved yet.</p>
              <p className="text-[10px]">Open a webpage and click "Index Current Webpage" above.</p>
            </div>
          ) : (
            <div className="space-y-2 max-h-[300px] overflow-y-auto">
              {documents.map((doc) => (
                <div
                  key={doc.id}
                  className="p-2.5 rounded-lg border border-gray-100 dark:border-gray-800 bg-gray-50/50 dark:bg-gray-900/40 hover:border-gray-200 dark:hover:border-gray-700 space-y-1 transition-colors"
                >
                  <div className="flex items-start justify-between">
                    <h4 className="text-xs font-medium text-gray-900 dark:text-gray-100 line-clamp-1 pr-2">
                      {doc.title}
                    </h4>
                    <button
                      onClick={() => handleDeleteDocument(doc.id)}
                      className="text-gray-400 hover:text-red-500 p-0.5 transition-colors"
                      title="Delete document"
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                  <div className="flex items-center justify-between text-[10px] text-gray-500 dark:text-gray-400">
                    <span className="truncate max-w-[140px] text-blue-500 hover:underline">
                      <a href={doc.url} target="_blank" rel="noopener noreferrer">
                        {doc.domain}
                      </a>
                    </span>
                    <span>{doc.chunks_count} chunks embedded</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* 4. Semantic Vector Search View */}
      {viewMode === 'search' && (
        <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-3">
          <form onSubmit={handleSemanticSearch} className="space-y-2">
            <div className="flex items-center space-x-2 bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg px-2.5 py-1.5">
              <Search size={13} className="text-gray-400" />
              <input
                type="text"
                placeholder="Search concepts across saved pages..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="flex-1 bg-transparent border-none outline-none text-xs text-gray-900 dark:text-white placeholder-gray-400"
              />
              <button
                type="submit"
                disabled={isSearching || !searchQuery.trim()}
                className="px-2 py-0.5 bg-blue-600 hover:bg-blue-700 text-white text-[11px] font-medium rounded-md disabled:opacity-50"
              >
                {isSearching ? '...' : 'Search'}
              </button>
            </div>
          </form>

          {searchError && (
            <div className="p-2 rounded-lg bg-red-50 dark:bg-red-950/40 border border-red-200 text-xs text-red-600">
              {searchError}
            </div>
          )}

          {searchResults.length > 0 && (
            <div className="space-y-2 max-h-[300px] overflow-y-auto">
              <span className="text-[11px] font-semibold text-gray-700 dark:text-gray-300">
                Top {searchResults.length} Semantic Matches:
              </span>
              {searchResults.map((r) => (
                <div
                  key={r.chunk_id}
                  className="p-2.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50/50 dark:bg-gray-900/40 space-y-1.5"
                >
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-semibold text-gray-800 dark:text-gray-200 truncate max-w-[180px]">
                      {r.title}
                    </span>
                    <span className="px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-blue-100 dark:bg-blue-900/50 text-blue-700 dark:text-blue-300">
                      {Math.round(r.similarity * 100)}% Match
                    </span>
                  </div>
                  <p className="text-[11px] text-gray-600 dark:text-gray-300 line-clamp-3">
                    {r.content}
                  </p>
                  <div className="text-[10px] text-gray-400 truncate">
                    {r.url}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* 5. Ask Knowledge Base (Source-Grounded RAG) View */}
      {viewMode === 'ask' && (
        <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-3">
          <div className="flex items-center space-x-1.5 text-xs font-semibold text-gray-900 dark:text-white">
            <Sparkles size={13} className="text-blue-500" />
            <span>Ask Saved Knowledge</span>
          </div>

          <form onSubmit={handleAskRAG} className="space-y-2">
            <div className="space-y-1">
              <textarea
                placeholder="Ask a question grounded in your saved pages..."
                value={askQuestion}
                onChange={(e) => setAskQuestion(e.target.value)}
                rows={2}
                className="w-full p-2 bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg text-xs text-gray-900 dark:text-white placeholder-gray-400 outline-none resize-none focus:border-blue-500"
              />
            </div>
            <button
              type="submit"
              disabled={isAsking || !askQuestion.trim()}
              className="w-full py-1.5 px-3 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg flex items-center justify-center space-x-1.5 transition-colors disabled:opacity-50"
            >
              {isAsking ? (
                <>
                  <RefreshCw size={12} className="animate-spin" />
                  <span>Synthesizing from sources...</span>
                </>
              ) : (
                <>
                  <Sparkles size={12} />
                  <span>Ask Knowledge Base</span>
                </>
              )}
            </button>
          </form>

          {askError && (
            <div className="p-2 rounded-lg bg-red-50 dark:bg-red-950/40 border border-red-200 text-xs text-red-600">
              {askError}
            </div>
          )}

          {ragAnswer && (
            <div className="p-3 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50/50 dark:bg-gray-900/40 space-y-3">
              <div className="space-y-1">
                <span className="text-[10px] uppercase font-bold text-gray-400 tracking-wider">
                  Grounded Answer
                </span>
                <p className="text-xs text-gray-900 dark:text-gray-100 whitespace-pre-wrap leading-relaxed">
                  {ragAnswer.answer}
                </p>
              </div>

              {ragAnswer.sources.length > 0 && (
                <div className="space-y-1.5 pt-2 border-t border-gray-200 dark:border-gray-700">
                  <span className="text-[10px] uppercase font-bold text-gray-400 tracking-wider">
                    Cited Sources ({ragAnswer.sources.length})
                  </span>
                  <div className="space-y-1.5">
                    {ragAnswer.sources.map((s) => (
                      <div
                        key={s.chunk_id}
                        className="p-2 rounded bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 text-[11px] space-y-1"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-blue-600 dark:text-blue-400 truncate max-w-[170px]">
                            [Source {s.source_index}] {s.title}
                          </span>
                          <span className="text-[10px] text-gray-400 font-mono">
                            {Math.round(s.similarity * 100)}% sim
                          </span>
                        </div>
                        <p className="text-[10px] text-gray-500 dark:text-gray-400 line-clamp-2">
                          "{s.snippet}"
                        </p>
                        <a
                          href={s.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center space-x-1 text-[10px] text-blue-500 hover:underline"
                        >
                          <span className="truncate max-w-[190px]">{s.domain}</span>
                          <ExternalLink size={9} />
                        </a>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
