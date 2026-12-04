import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import rehypeHighlight from 'rehype-highlight';
import { Copy, Check, AlertCircle } from 'lucide-react';
import { copyTextToClipboard } from '../utils/clipboard';
import 'katex/dist/katex.min.css';
import 'highlight.js/styles/github-dark.css';

interface MarkdownRendererProps {
  content: string;
  className?: string;
}

const SAFE_URL_REGEX = /^https?:\/\//i;

function extractNodeText(node: React.ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') {
    return String(node);
  }
  if (Array.isArray(node)) {
    return node.map(extractNodeText).join('');
  }
  if (React.isValidElement<{ children?: React.ReactNode }>(node)) {
    return extractNodeText(node.props.children);
  }
  return '';
}

const CodeBlock: React.FC<{
  language?: string;
  rawCode: string;
  children: React.ReactNode;
}> = ({ language, rawCode, children }) => {
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'error'>('idle');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleCopy = async () => {
    const result = await copyTextToClipboard(rawCode);
    if (result.ok) {
      setCopyState('copied');
      setErrorMsg(null);
      setTimeout(() => setCopyState('idle'), 2000);
    } else {
      setCopyState('error');
      setErrorMsg(result.error || 'Copy failed');
      setTimeout(() => setCopyState('idle'), 3000);
    }
  };

  return (
    <div className="my-2 rounded-lg overflow-hidden border border-gray-700/80 bg-[#0d1117] text-gray-100 select-text">
      <div className="flex items-center justify-between px-3 py-1 bg-gray-800/90 border-b border-gray-700/70 text-[10px] text-gray-300">
        <span className="font-mono uppercase tracking-wider">{language || 'code'}</span>
        <button
          type="button"
          onClick={handleCopy}
          aria-label={copyState === 'copied' ? 'Copied code' : 'Copy code'}
          className="flex items-center space-x-1 px-1.5 py-0.5 rounded hover:bg-gray-700 text-gray-200 transition-colors"
        >
          {copyState === 'copied' ? (
            <>
              <Check size={11} className="text-emerald-400" />
              <span className="text-emerald-300">Copied</span>
            </>
          ) : copyState === 'error' ? (
            <>
              <AlertCircle size={11} className="text-rose-400" />
              <span className="text-rose-300">{errorMsg}</span>
            </>
          ) : (
            <>
              <Copy size={11} />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <pre className="p-2.5 overflow-x-auto text-[11px] leading-relaxed font-mono select-text m-0">
        {children}
      </pre>
    </div>
  );
};

export const MarkdownRenderer: React.FC<MarkdownRendererProps> = ({ content, className = '' }) => {
  return (
    <div className={`nexus-markdown space-y-1.5 break-words select-text ${className}`}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[
          rehypeKatex,
          [rehypeHighlight, { detect: true, ignoreMissing: true }],
        ]}
        components={{
          h1: ({ children }) => <h1 className="text-sm font-bold mt-2 mb-1 text-gray-900 dark:text-white">{children}</h1>,
          h2: ({ children }) => <h2 className="text-[13px] font-bold mt-2 mb-1 text-gray-900 dark:text-white">{children}</h2>,
          h3: ({ children }) => <h3 className="text-xs font-bold mt-1.5 mb-0.5 text-gray-900 dark:text-white">{children}</h3>,
          p: ({ children }) => <p className="leading-relaxed">{children}</p>,
          ul: ({ children }) => <ul className="list-disc pl-4 space-y-1">{children}</ul>,
          ol: ({ children }) => <ol className="list-decimal pl-4 space-y-1">{children}</ol>,
          li: ({ children }) => <li className="leading-relaxed">{children}</li>,
          hr: () => <hr className="my-2 border-gray-200 dark:border-gray-700" />,
          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-blue-500 pl-2.5 italic text-gray-600 dark:text-gray-300 my-1.5">
              {children}
            </blockquote>
          ),
          pre: ({ children }) => {
            const childArr = React.Children.toArray(children);
            const codeEl = childArr[0] as React.ReactElement<{ className?: string; children?: React.ReactNode }> | undefined;
            const cls = codeEl?.props?.className || '';
            const langMatch = cls.match(/language-([a-zA-Z0-9_+-]+)/);
            const rawCode = extractNodeText(children).replace(/\n$/, '');
            return (
              <CodeBlock language={langMatch?.[1]} rawCode={rawCode}>
                {children}
              </CodeBlock>
            );
          },
          code: ({ className: cls, children, ...props }) => {
            const isHighlightedBlock = Boolean(cls && (cls.includes('language-') || cls.includes('hljs')));
            if (isHighlightedBlock) {
              return (
                <code className={`${cls || ''} font-mono select-text`} {...props}>
                  {children}
                </code>
              );
            }
            return (
              <code
                className="px-1 py-0.5 rounded bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-gray-100 text-[11px] font-mono break-all select-text"
                {...props}
              >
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
        {content}
      </ReactMarkdown>
    </div>
  );
};
