import React, { useState, useRef, useEffect } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Send, Sparkles, User, Bot, CheckCircle2, XCircle } from 'lucide-react';
import { useNexusStore } from '../store/useNexusStore';

interface ChatTabProps {
  onSendMessage: (text: string) => void;
}

const SAFE_URL_REGEX = /^https?:\/\//i;

export const ChatTab: React.FC<ChatTabProps> = ({ onSendMessage }) => {
  const { messages, isGenerating } = useNexusStore();
  const [inputText, setInputText] = useState('');
  const messagesEndRef = useRef<HTMLDivElement>(null);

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
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex flex-col min-w-0 ${
              msg.role === 'user' ? 'items-end' : 'items-start'
            }`}
          >
            <div className="flex items-center space-x-1.5 mb-1 text-[10px] text-gray-400">
              {msg.role === 'user' ? (
                <>
                  <span>You</span>
                  <User size={11} />
                </>
              ) : (
                <>
                  <Bot size={11} className="text-blue-500" />
                  <span>Nexus AI</span>
                </>
              )}
            </div>

            <div
              className={`max-w-[92%] min-w-0 rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed break-words overflow-hidden ${
                msg.role === 'user'
                  ? 'bg-blue-600 text-white shadow-xs'
                  : msg.role === 'system'
                  ? 'bg-gray-100 dark:bg-gray-800/60 text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-700/60'
                  : 'bg-white dark:bg-nexus-darkCard text-gray-800 dark:text-gray-200 border border-gray-200 dark:border-nexus-darkBorder shadow-xs'
              }`}
            >
              {msg.role === 'user' ? (
                <div className="whitespace-pre-wrap break-words">{msg.content}</div>
              ) : (
                <div className="nexus-markdown space-y-1.5 break-words">
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      h1: ({ children }) => <h1 className="text-sm font-bold mt-1 mb-1 text-gray-900 dark:text-white">{children}</h1>,
                      h2: ({ children }) => <h2 className="text-[13px] font-bold mt-1 mb-1 text-gray-900 dark:text-white">{children}</h2>,
                      h3: ({ children }) => <h3 className="text-xs font-bold mt-1 mb-1 text-gray-900 dark:text-white">{children}</h3>,
                      p: ({ children }) => <p className="leading-relaxed">{children}</p>,
                      ul: ({ children }) => <ul className="list-disc pl-4 space-y-1">{children}</ul>,
                      ol: ({ children }) => <ol className="list-decimal pl-4 space-y-1">{children}</ol>,
                      li: ({ children }) => <li className="leading-relaxed">{children}</li>,
                      blockquote: ({ children }) => (
                        <blockquote className="border-l-2 border-blue-500 pl-2.5 italic text-gray-600 dark:text-gray-300 my-1">
                          {children}
                        </blockquote>
                      ),
                      code: ({ className, children, ...props }) => {
                        const isBlock = Boolean(className?.includes('language-')) || String(children).includes('\n');
                        if (isBlock) {
                          return (
                            <pre className="bg-gray-900 text-gray-100 rounded-lg p-2 my-1.5 overflow-x-auto text-[11px] font-mono">
                              <code className={className} {...props}>{children}</code>
                            </pre>
                          );
                        }
                        return (
                          <code className="px-1 py-0.5 rounded bg-gray-100 dark:bg-gray-800 text-[11px] font-mono break-all" {...props}>
                            {children}
                          </code>
                        );
                      },
                      table: ({ children }) => (
                        <div className="overflow-x-auto my-1.5">
                          <table className="min-w-full border-collapse border border-gray-200 dark:border-gray-700 text-[11px]">
                            {children}
                          </table>
                        </div>
                      ),
                      th: ({ children }) => (
                        <th className="border border-gray-200 dark:border-gray-700 px-2 py-1 bg-gray-50 dark:bg-gray-800 font-semibold text-left">
                          {children}
                        </th>
                      ),
                      td: ({ children }) => (
                        <td className="border border-gray-200 dark:border-gray-700 px-2 py-1">{children}</td>
                      ),
                      a: ({ href, children }) => {
                        const safeHref = href && SAFE_URL_REGEX.test(href) ? href : undefined;
                        if (!safeHref) return <span className="underline">{children}</span>;
                        return (
                          <a
                            href={safeHref}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-blue-600 dark:text-blue-400 underline break-all hover:opacity-80"
                          >
                            {children}
                          </a>
                        );
                      },
                    }}
                  >
                    {msg.content || (isGenerating ? '...' : '')}
                  </ReactMarkdown>
                </div>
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
        ))}

        {isGenerating && (
          <div className="flex items-center space-x-2 text-gray-500 dark:text-gray-400 text-xs py-1">
            <Sparkles size={14} className="animate-spin text-blue-500" />
            <span>Nexus is thinking & analyzing context...</span>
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
