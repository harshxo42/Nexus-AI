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
  Copy,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { useNexusStore } from '../store/useNexusStore';
import { BACKEND_URL } from '../../config';
import { authFetch } from '../utils/authFetch';
import { MarkdownRenderer } from './MarkdownRenderer';
import { copyTextToClipboard } from '../utils/clipboard';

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
  const [hasSearched, setHasSearched] = useState(false);
  const [searchResults, setSearchResults] = useState<SearchResult[]>([]);
  const [searchError, setSearchError] = useState<string | null>(null);

  // Ask RAG state
  const [askQuestion, setAskQuestion] = useState('');
  const [isAsking, setIsAsking] = useState(false);
  const [ragAnswer, setRagAnswer] = useState<RAGAnswer | null>(null);
  const [askError, setAskError] = useState<string | null>(null);
  const [copiedAnswer, setCopiedAnswer] = useState(false);
  const [expandedSources, setExpandedSources] = useState<Record<number, boolean>>({});

  // Fetch documents on mount or auth change
  useEffect(() => {
    fetchDocuments();
  }, [accessToken]);

  const fetchDocuments = async () => {
    setIsLoadingDocs(true);
    setDocsError(null);
    try {
      const res = await authFetch(`${BACKEND_URL}/api/v1/rag/documents?limit=50`, {
        headers: getHeaders(),
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(errBody.detail || `HTTP ${res.status}: ${res.statusText}`);
      }
      const data = await res.json();
      setDocuments(data.documents || []);
    } catch (err: any) {
      setDocsError(err?.message || 'Unable to connect to backend memory.');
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
      const res = await authFetch(`${BACKEND_URL}/api/v1/rag/index`, {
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
      const res = await authFetch(`${BACKEND_URL}/api/v1/rag/documents/${id}`, {
        method: 'DELETE',
        headers: getHeaders(),
      });
      if (res.ok) {
        setDocuments((prev) => prev.filter((d) => d.id !== id));
        setSearchResults((prev) => prev.filter((r) => r.document_id !== id));
      }
    } catch (err) {
      console.error('Delete error:', err);
    }
  };

  const handleSemanticSearch = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!searchQuery.trim()) return;

    setIsSearching(true);
    setHasSearched(true);
    setSearchError(null);
    try {
      const res = await authFetch(`${BACKEND_URL}/api/v1/rag/search`, {
        method: 'POST',
        headers: getHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          query: searchQuery.trim(),
          limit: 5,
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `HTTP ${res.status}`);
      }

      const data = await res.json();
      setSearchResults(data.results || []);
    } catch (err: any) {
      setSearchError(err?.message || 'Search failed. Check backend connection.');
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
    setCopiedAnswer(false);

    try {
      const res = await authFetch(`${BACKEND_URL}/api/v1/rag/ask`, {
        method: 'POST',
        headers: getHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          question: askQuestion.trim(),
          top_k: 4,
          min_similarity: 0.45,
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
    <div className="flex flex-col h-full min-h-0 overflow-y-auto overflow-x-hidden px-3 py-3 space-y-4 select-text">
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
            <div className="p-2 rounded-lg bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900 flex items-center justify-between text-xs text-red-600 dark:text-red-400">
              <span>{searchError}</span>
              <button
                type="button"
                onClick={() => handleSemanticSearch()}
                className="px-2 py-0.5 rounded bg-red-100 dark:bg-red-900/50 font-medium text-[11px]"
              >
                Retry
              </button>
            </div>
          )}

          {!isSearching && hasSearched && !searchError && searchResults.length === 0 && (
            <div className="p-3 rounded-lg border border-dashed border-gray-200 dark:border-gray-700 text-center text-xs text-gray-500 dark:text-gray-400">
              {documents.length === 0
                ? 'No saved documents available. Index a webpage first to search your knowledge memory.'
                : `No relevant results found for "${searchQuery}".`}
            </div>
          )}

          {searchResults.length > 0 && (
            <div className="space-y-2 max-h-[300px] overflow-y-auto">
              <span className="text-[11px] font-semibold text-gray-700 dark:text-gray-300">
                Found {searchResults.length} Semantic Match{searchResults.length === 1 ? '' : 'es'}:
              </span>
              {searchResults.map((r) => (
                <div
                  key={r.chunk_id}
                  className="p-2.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50/50 dark:bg-gray-900/40 space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="font-semibold text-gray-800 dark:text-gray-200 truncate">
                      {r.title}
                    </span>
                    <span className="px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-blue-100 dark:bg-blue-900/50 text-blue-700 dark:text-blue-300 shrink-0">
                      Similarity: {Math.round(r.similarity * 100)}%
                    </span>
                  </div>
                  <p className="text-[11px] text-gray-600 dark:text-gray-300 line-clamp-3">
                    {r.content}
                  </p>
                  <a
                    href={r.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center space-x-1 text-[10px] text-blue-500 hover:underline break-all"
                  >
                    <span className="truncate max-w-[230px]">{r.url}</span>
                    <ExternalLink size={9} />
                  </a>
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
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] uppercase font-bold text-gray-400 tracking-wider">
                    Grounded Answer
                  </span>
                  <button
                    type="button"
                    onClick={async () => {
                      const res = await copyTextToClipboard(ragAnswer.answer);
                      if (res.ok) {
                        setCopiedAnswer(true);
                        setTimeout(() => setCopiedAnswer(false), 2000);
                      }
                    }}
                    className="inline-flex items-center space-x-1 px-1.5 py-0.5 rounded hover:bg-gray-200 dark:hover:bg-gray-800 text-[10px] text-gray-500 dark:text-gray-400"
                  >
                    {copiedAnswer ? <Check size={10} className="text-emerald-500" /> : <Copy size={10} />}
                    <span>{copiedAnswer ? 'Copied' : 'Copy Answer'}</span>
                  </button>
                </div>
                <div className="text-xs text-gray-900 dark:text-gray-100 leading-relaxed">
                  <MarkdownRenderer content={ragAnswer.answer} />
                </div>
              </div>

              {!ragAnswer.sufficient_evidence && ragAnswer.sources.length === 0 && (
                <div className="p-2 rounded bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/50 text-[11px] text-amber-800 dark:text-amber-300">
                  Insufficient evidence in saved documents to support citations for this query.
                </div>
              )}

              {ragAnswer.sources.length > 0 && (
                <div className="space-y-1.5 pt-2 border-t border-gray-200 dark:border-gray-700">
                  <span className="text-[10px] uppercase font-bold text-gray-400 tracking-wider">
                    Cited Sources ({ragAnswer.sources.length})
                  </span>
                  <div className="space-y-1.5">
                    {ragAnswer.sources.map((s) => {
                      const isExpanded = Boolean(expandedSources[s.chunk_id]);
                      return (
                      <div
                        key={s.chunk_id}
                        className="p-2 rounded bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 text-[11px] space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-blue-600 dark:text-blue-400 truncate">
                            [Source {s.source_index}] {s.title}
                          </span>
                          <span className="text-[10px] text-gray-400 font-mono shrink-0" title="Cosine vector similarity (not factual confidence)">
                            {Math.round(s.similarity * 100)}% sim
                          </span>
                        </div>
                        <p className={`text-[10px] text-gray-500 dark:text-gray-400 ${isExpanded ? '' : 'line-clamp-2'}`}>
                          "{s.snippet}"
                        </p>
                        <div className="flex items-center justify-between gap-2">
                          <a
                            href={s.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center space-x-1 text-[10px] text-blue-500 hover:underline truncate"
                          >
                            <span className="truncate max-w-[190px]">{s.domain}</span>
                            <ExternalLink size={9} className="shrink-0" />
                          </a>
                          <button
                            type="button"
                            onClick={() => setExpandedSources((prev) => ({ ...prev, [s.chunk_id]: !prev[s.chunk_id] }))}
                            className="inline-flex items-center space-x-0.5 text-[10px] text-gray-400 hover:text-gray-600 dark:hover:text-gray-200"
                          >
                            {isExpanded ? <ChevronUp size={10} /> : <ChevronDown size={10} />}
                            <span>{isExpanded ? 'Less' : 'Preview'}</span>
                          </button>
                        </div>
                      </div>
                      );
                    })}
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
