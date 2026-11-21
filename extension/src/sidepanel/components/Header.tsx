import React from 'react';
import { Bot, RefreshCw, Sun, Moon, LogIn, LogOut } from 'lucide-react';
import { useNexusStore } from '../store/useNexusStore';

interface HeaderProps {
  onRefreshContext: () => void;
}

export const Header: React.FC<HeaderProps> = ({ onRefreshContext }) => {
  const {
    theme,
    setTheme,
    backendConnected,
    isLoadingContext,
    user,
    isAuthenticated,
    setIsLoginModalOpen,
    logout,
  } = useNexusStore();

  const toggleTheme = () => {
    setTheme(theme === 'dark' ? 'light' : 'dark');
  };

  return (
    <header className="px-3 py-2.5 border-b border-gray-200 dark:border-nexus-darkBorder bg-white dark:bg-nexus-darkCard flex items-center justify-between sticky top-0 z-20">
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
        {/* User Auth Chip or Sign In Button */}
        {isAuthenticated && user ? (
          <div className="flex items-center space-x-1 pl-1.5 pr-1 py-1 rounded-full bg-blue-50 dark:bg-blue-950/60 border border-blue-200 dark:border-blue-900/40 text-blue-700 dark:text-blue-300 text-xs">
            <span className="font-medium text-[11px] max-w-[80px] truncate" title={`${user.name} (${user.id})`}>
              {user.name.split(' ')[0]}
            </span>
            <button
              onClick={logout}
              title={`Sign out (${user.email})`}
              className="p-1 hover:bg-blue-200/50 dark:hover:bg-blue-900/50 rounded-full text-blue-600 dark:text-blue-300 transition-colors"
            >
              <LogOut size={12} />
            </button>
          </div>
        ) : (
          <button
            onClick={() => setIsLoginModalOpen(true)}
            title="Sign in with PKCE"
            className="flex items-center space-x-1 px-2 py-1 text-xs font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-lg shadow-xs transition-colors"
          >
            <LogIn size={12} />
            <span>Sign In</span>
          </button>
        )}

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
