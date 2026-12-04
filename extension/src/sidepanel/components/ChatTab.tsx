import React, { useState, useRef, useEffect } from 'react';
import { Send, Sparkles, User, Bot, CheckCircle2, XCircle, Copy, Check, AlertCircle, RotateCcw, Square } from 'lucide-react';
import { useNexusStore } from '../store/useNexusStore';
import { MarkdownRenderer } from './MarkdownRenderer';
import { copyTextToClipboard } from '../utils/clipboard';

interface ChatTabProps {
  onSendMessage: (text: string) => void;
  onCancelGeneration?: () => void;
}

export const ChatTab: React.FC<ChatTabProps> = ({ onSendMessage, onCancelGeneration }) => {
  const { messages, isGenerating } = useNexusStore();
  const [inputText, setInputText] = useState('');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [copyError, setCopyError] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const handleCopyMessage = async (id: string, content: string) => {
    const res = await copyTextToClipboard(content);
    if (res.ok) {
      setCopiedId(id);
      setCopyError(null);
      setTimeout(() => setCopiedId((cur) => (cur === id ? null : cur)), 2000);
    } else {
      setCopyError(res.error || 'Failed to copy response.');
      setTimeout(() => setCopyError(null), 3000);
    }
  };

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isGenerating]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim() || isGenerating) return;
    onSendMessage(inputText.trim());
    setInputText('');
  };

  const handleChipClick = (prompt: string) => {
    if (isGenerating) return;
    onSendMessage(prompt);
  };

  return (
    <div className="flex flex-col h-full min-h-0 overflow-hidden">
      {/* Messages Scroll Area */}
      <div className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden px-3 py-3 space-y-3">
        {messages.map((msg, idx) => {
          const isLast = idx === messages.length - 1;
          const lastUserMsg = [...messages].reverse().find((m) => m.role === 'user');
          const showRetry =
            isLast &&
            msg.role === 'assistant' &&
            !isGenerating &&
            Boolean(lastUserMsg) &&
            (msg.content.includes('Network Error') ||
              msg.content.includes('AI Provider Error') ||
              msg.content.includes('Failed') ||
              msg.content.includes('[Error') ||
              msg.content.includes('Gemini API'));

          return (
          <div
            key={msg.id}
            className={`flex flex-col min-w-0 ${
              msg.role === 'user' ? 'items-end' : 'items-start'
            }`}
          >
            <div className="flex items-center space-x-2 mb-1 text-[10px] text-gray-400">
              {msg.role === 'user' ? (
                <>
                  <span>You</span>
                  <User size={11} />
                </>
              ) : (
                <>
                  <Bot size={11} className="text-blue-500" />
                  <span>Nexus AI</span>
                  {msg.content && (
                    <button
                      type="button"
                      onClick={() => handleCopyMessage(msg.id, msg.content)}
                      aria-label={copiedId === msg.id ? 'Copied response' : 'Copy response'}
                      title="Copy full response"
                      className="inline-flex items-center space-x-0.5 px-1 py-0.5 rounded hover:bg-gray-100 dark:hover:bg-gray-800 text-gray-500 dark:text-gray-400 transition-colors"
                    >
                      {copiedId === msg.id ? (
                        <>
                          <Check size={10} className="text-emerald-500" />
                          <span className="text-emerald-600 dark:text-emerald-400">Copied</span>
                        </>
                      ) : (
                        <>
                          <Copy size={10} />
                          <span>Copy</span>
                        </>
                      )}
                    </button>
                  )}
                </>
              )}
            </div>

            <div
              className={`max-w-[92%] min-w-0 rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed break-words overflow-hidden select-text ${
                msg.role === 'user'
                  ? 'bg-blue-600 text-white shadow-xs'
                  : msg.role === 'system'
                  ? 'bg-gray-100 dark:bg-gray-800/60 text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-700/60'
                  : 'bg-white dark:bg-nexus-darkCard text-gray-800 dark:text-gray-200 border border-gray-200 dark:border-nexus-darkBorder shadow-xs'
              }`}
            >
              {msg.role === 'user' ? (
                <div className="whitespace-pre-wrap break-words select-text">{msg.content}</div>
              ) : (
                <MarkdownRenderer content={msg.content || (isGenerating ? '...' : '')} />
              )}

              {showRetry && lastUserMsg && (
                <button
                  type="button"
                  onClick={() => onSendMessage(lastUserMsg.content)}
                  className="mt-2 inline-flex items-center space-x-1 px-2 py-1 rounded-md bg-blue-50 dark:bg-blue-950/50 text-blue-600 dark:text-blue-300 border border-blue-200 dark:border-blue-800 text-[11px] font-medium hover:bg-blue-100"
                >
                  <RotateCcw size={11} />
                  <span>Retry</span>
                </button>
              )}

              {msg.verificationResult && (
                <div className="mt-2 pt-2 border-t border-gray-200/50 dark:border-gray-700/50 flex items-center space-x-1.5 text-[10px]">
                  {msg.verificationResult.success ? (
                    <CheckCircle2 size={12} className="text-emerald-500" />
                  ) : (
                    <XCircle size={12} className="text-red-500" />
                  )}
                  <span>
                    Executed {msg.verificationResult.actionType} in {msg.verificationResult.executionTimeMs}ms (State: {msg.verificationResult.verifiedStateChange || 'OK'})
                  </span>
                </div>
              )}
            </div>
          </div>
          );
        })}

        {copyError && (
          <div className="flex items-center space-x-1.5 text-[11px] text-rose-600 dark:text-rose-400 bg-rose-50 dark:bg-rose-950/40 px-2.5 py-1.5 rounded-lg border border-rose-200 dark:border-rose-900">
            <AlertCircle size={12} />
            <span>{copyError}</span>
          </div>
        )}

        {isGenerating && (
          <div className="flex items-center justify-between text-gray-500 dark:text-gray-400 text-xs py-1">
            <div className="flex items-center space-x-2">
              <Sparkles size={14} className="animate-spin text-blue-500" />
              <span>Nexus is thinking & analyzing context...</span>
            </div>
            {onCancelGeneration && (
              <button
                type="button"
                onClick={onCancelGeneration}
                className="inline-flex items-center space-x-1 px-2 py-0.5 rounded bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700 text-[10px] font-medium text-gray-700 dark:text-gray-200"
              >
                <Square size={10} />
                <span>Stop</span>
              </button>
            )}
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Suggested Quick Prompts */}
      {messages.length <= 2 && (
        <div className="px-4 py-1.5 flex flex-wrap gap-1.5 border-t border-gray-100 dark:border-gray-800">
          <button
            onClick={() => handleChipClick('Provide a 3-bullet summary of this page.')}
            className="text-[11px] px-2.5 py-1 rounded-full bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700 text-gray-700 dark:text-gray-300 transition-colors"
          >
            📌 3-bullet summary
          </button>
          <button
            onClick={() => handleChipClick('What are the key technical concepts or requirements here?')}
            className="text-[11px] px-2.5 py-1 rounded-full bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700 text-gray-700 dark:text-gray-300 transition-colors"
          >
            🔍 Key concepts
          </button>
          <button
            onClick={() => handleChipClick('Extract all actionable links and buttons on this page.')}
            className="text-[11px] px-2.5 py-1 rounded-full bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700 text-gray-700 dark:text-gray-300 transition-colors"
          >
            ⚡ Actionable links
          </button>
        </div>
      )}

      {/* Input Box */}
      <form onSubmit={handleSubmit} className="p-3 border-t border-gray-200 dark:border-nexus-darkBorder bg-white dark:bg-nexus-darkCard">
        <div className="flex items-center space-x-2 bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-xl px-3 py-1.5 focus-within:border-blue-500 transition-colors">
          <input
            type="text"
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            placeholder="Ask about this page or assign a task..."
            className="flex-1 bg-transparent border-none outline-none text-xs text-gray-900 dark:text-white placeholder-gray-400"
          />
          <button
            type="submit"
            disabled={!inputText.trim() || isGenerating}
            className="p-1.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-40 text-white rounded-lg transition-colors"
          >
            <Send size={13} />
          </button>
        </div>
      </form>
    </div>
  );
};
