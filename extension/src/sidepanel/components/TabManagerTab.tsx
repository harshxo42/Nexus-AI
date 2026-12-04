import React, { useState, useEffect } from 'react';
import { Layers, FolderPlus, Search, X, Check } from 'lucide-react';
import { TabInfo } from '../../types/messages';

export const TabManagerTab: React.FC = () => {
  const [tabs, setTabs] = useState<TabInfo[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [isGrouping, setIsGrouping] = useState(false);
  const [groupSuccess, setGroupSuccess] = useState<string | null>(null);

  const fetchTabs = () => {
    if (typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.sendMessage) {
      chrome.runtime.sendMessage(
        { type: 'GET_TABS', requestId: `req-${Date.now()}` },
        (res) => {
          if (res && res.payload && res.payload.tabs) {
            setTabs(res.payload.tabs);
          }
        }
      );
    } else {
      // Mock tabs for local browser preview
      setTabs([
        { id: 1, title: 'GitHub - nexus-ai-agent', url: 'https://github.com/singh/nexus-ai', active: true },
        { id: 2, title: 'LangGraph Python Reference Docs', url: 'https://langchain-ai.github.io/langgraph/', active: false },
        { id: 3, title: 'FastAPI High Performance Web API', url: 'https://fastapi.tiangolo.com/', active: false },
        { id: 4, title: 'Google Gemini API Overview', url: 'https://ai.google.dev/', active: false },
      ]);
    }
  };

  useEffect(() => {
    fetchTabs();
    if (typeof chrome !== 'undefined' && chrome.tabs) {
      const onRefresh = () => fetchTabs();
      chrome.tabs.onCreated?.addListener(onRefresh);
      chrome.tabs.onRemoved?.addListener(onRefresh);
      chrome.tabs.onActivated?.addListener(onRefresh);
      chrome.tabs.onUpdated?.addListener(onRefresh);
      return () => {
        chrome.tabs.onCreated?.removeListener(onRefresh);
        chrome.tabs.onRemoved?.removeListener(onRefresh);
        chrome.tabs.onActivated?.removeListener(onRefresh);
        chrome.tabs.onUpdated?.removeListener(onRefresh);
      };
    }
  }, []);

  const handleSmartGroup = () => {
    setIsGrouping(true);
    if (typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.sendMessage) {
      chrome.runtime.sendMessage(
        { type: 'SMART_GROUP_TABS', requestId: `req-${Date.now()}`, payload: { groupBy: 'domain' } },
        (res) => {
          setIsGrouping(false);
          if (res && res.payload && res.payload.success) {
            setGroupSuccess(`Created ${res.payload.groupsCreated} tab groups by domain!`);
            fetchTabs();
            setTimeout(() => setGroupSuccess(null), 3000);
          }
        }
      );
    } else {
      setTimeout(() => {
        setIsGrouping(false);
        setGroupSuccess('Smart grouped tabs by domain!');
        setTimeout(() => setGroupSuccess(null), 3000);
      }, 500);
    }
  };

  const handleSwitchTab = (tabId?: number) => {
    if (!tabId || typeof chrome === 'undefined' || !chrome.tabs) return;
    chrome.tabs.update(tabId, { active: true });
  };

  const handleCloseTab = (tabId?: number, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    if (!tabId || typeof chrome === 'undefined' || !chrome.tabs) return;
    chrome.tabs.remove(tabId).then(() => {
      setTabs(tabs.filter((t) => t.id !== tabId));
    });
  };

  const filtered = tabs.filter(
    (t) =>
      (t.title && t.title.toLowerCase().includes(searchQuery.toLowerCase())) ||
      (t.url && t.url.toLowerCase().includes(searchQuery.toLowerCase()))
  );

  return (
    <div className="flex flex-col h-full min-h-0 overflow-y-auto overflow-x-hidden px-3 py-3 space-y-4 select-text">
      {/* Smart Grouping Card */}
      <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2.5">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-gray-900 dark:text-white flex items-center space-x-1.5">
            <Layers size={14} className="text-blue-500" />
            <span>Tab Manager & Domain Groups</span>
          </span>
          <span className="text-[10px] text-gray-400">{tabs.length} Tabs Open</span>
        </div>

        <p className="text-[11px] text-gray-600 dark:text-gray-400">
          Organize open browser tabs into color-coded Chrome tab groups by domain without closing or moving windows.
        </p>

        <button
          onClick={handleSmartGroup}
          disabled={isGrouping}
          className="w-full py-2 px-3 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg flex items-center justify-center space-x-1.5 transition-colors disabled:opacity-50"
        >
          <FolderPlus size={14} />
          <span>{isGrouping ? 'Organizing Tabs...' : 'Smart Group Tabs by Domain'}</span>
        </button>

        {groupSuccess && (
          <div className="flex items-center space-x-1.5 text-xs text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/40 p-2 rounded-lg border border-emerald-200 dark:border-emerald-900/50">
            <Check size={13} />
            <span>{groupSuccess}</span>
          </div>
        )}
      </div>

      {/* Tab Search & List */}
      <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-3">
        <div className="flex items-center space-x-2 bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg px-2.5 py-1.5">
          <Search size={13} className="text-gray-400" />
          <input
            type="text"
            placeholder="Search open tabs..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="flex-1 bg-transparent border-none outline-none text-xs text-gray-900 dark:text-white placeholder-gray-400"
          />
        </div>

        <div className="space-y-1.5 max-h-64 overflow-y-auto">
          {filtered.map((t) => (
            <div
              key={t.id}
              onClick={() => handleSwitchTab(t.id)}
              className={`flex items-center justify-between p-2 rounded-lg cursor-pointer text-xs group transition-colors ${
                t.active
                  ? 'bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-900/50 font-medium'
                  : 'hover:bg-gray-50 dark:hover:bg-gray-800/80 border border-transparent'
              }`}
            >
              <div className="min-w-0 flex-1 pr-2">
                <div className="flex items-center space-x-1.5">
                  {t.favIconUrl ? (
                    <img src={t.favIconUrl} alt="" className="w-3.5 h-3.5 shrink-0" />
                  ) : (
                    <div className="w-3.5 h-3.5 rounded-full bg-gray-200 dark:bg-gray-700 shrink-0" />
                  )}
                  <span className="truncate text-gray-800 dark:text-gray-200 text-[11px]">
                    {t.title || 'Untitled Tab'}
                  </span>
                </div>
              </div>

              <button
                onClick={(e) => handleCloseTab(t.id, e)}
                className="opacity-0 group-hover:opacity-100 text-gray-400 hover:text-red-500 p-1 transition-opacity"
                title="Close Tab"
              >
                <X size={12} />
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
