import React from 'react';
import { Bot, RefreshCw, Sun, Moon } from 'lucide-react';
import { useNexusStore } from '../store/useNexusStore';

interface HeaderProps {
  onRefreshContext: () => void;
}

export const Header: React.FC<HeaderProps> = ({ onRefreshContext }) => {
  const { theme, setTheme, backendConnected, isLoadingContext } = useNexusStore();

  const toggleTheme = () => {
    setTheme(theme === 'dark' ? 'light' : 'dark');
  };

  return (
    <header className="px-4 py-3 border-b border-gray-200 dark:border-nexus-darkBorder bg-white dark:bg-nexus-darkCard flex items-center justify-between sticky top-0 z-20">
      <div className="flex items-center space-x-2.5">
        <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-blue-600 to-indigo-500 flex items-center justify-center text-white shadow-md shadow-blue-500/20">
          <Bot size={18} />
        </div>
        <div>
          <div className="flex items-center space-x-1.5">
            <h1 className="font-bold text-sm tracking-tight text-gray-900 dark:text-white">Nexus AI</h1>
            <span className="text-[10px] px-1.5 py-0.2 bg-blue-100 text-blue-700 dark:bg-blue-900/60 dark:text-blue-300 font-medium rounded-full">
              Copilot
            </span>
          </div>
          <div className="flex items-center space-x-1 text-[11px] text-gray-500 dark:text-gray-400">
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                backendConnected ? 'bg-emerald-500 animate-pulse' : 'bg-amber-400'
              }`}
            />
            <span>{backendConnected ? 'FastAPI Connected' : 'Extension Active (Mock/Direct)'}</span>
          </div>
        </div>
      </div>

      <div className="flex items-center space-x-1.5">
        <button
          onClick={onRefreshContext}
          disabled={isLoadingContext}
          title="Refresh webpage context"
          className="p-1.5 text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white hover:bg-gray-100 dark:hover:bg-gray-800 rounded-md transition-colors disabled:opacity-50"
        >
          <RefreshCw size={15} className={isLoadingContext ? 'animate-spin text-blue-500' : ''} />
        </button>

        <button
          onClick={toggleTheme}
          title={`Switch to ${theme === 'dark' ? 'Light' : 'Dark'} mode`}
          className="p-1.5 text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white hover:bg-gray-100 dark:hover:bg-gray-800 rounded-md transition-colors"
        >
          {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
        </button>
      </div>
    </header>
  );
};
