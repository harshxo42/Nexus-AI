import { NexusMessage, TabInfo } from '../types/messages';
import { BACKEND_URL } from '../config';

console.log('[Nexus AI] Background Service Worker initialized.');

// Configure Chrome Side Panel to open upon clicking the action icon
chrome.runtime.onInstalled.addListener(async () => {
  console.log('[Nexus AI] Extension installed/updated.');
  try {
    // Open side panel on action click (supported in Chrome 116+)
    if (chrome.sidePanel && chrome.sidePanel.setPanelBehavior) {
      await chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });
    }
  } catch (err) {
    console.error('[Nexus AI] Failed to set side panel behavior:', err);
  }

  // Initialize storage defaults
  chrome.storage.local.get(['settings', 'workspaces'], (res) => {
    if (!res.settings) {
      chrome.storage.local.set({
        settings: {
          theme: 'dark',
          autoExtractContext: true,
          securitySensitivity: 'high',
          backendUrl: BACKEND_URL,
        },
        workspaces: [],
      });
    }
  });
});

function isExcludedOrAuthUrl(url?: string): boolean {
  if (!url) return true;
  const lower = url.toLowerCase();
  return (
    lower.startsWith('chrome://') ||
    lower.startsWith('chrome-extension://') ||
    lower.startsWith('edge://') ||
    lower.startsWith('about:') ||
    lower.includes('accounts.google.com') ||
    lower.includes('.chromiumapp.org') ||
    lower.includes('/auth/callback') ||
    lower.includes('/oauth2/')
  );
}

async function isNormalBrowserWindow(windowId?: number): Promise<boolean> {
  if (windowId === undefined) return true;
  try {
    const win = await chrome.windows.get(windowId);
    return win.type === 'normal';
  } catch {
    return true;
  }
}

// Broadcast active tab updates to Side Panel (excluding OAuth popups and system pages)
chrome.tabs.onActivated.addListener(async (activeInfo) => {
  try {
    if (!(await isNormalBrowserWindow(activeInfo.windowId))) return;
    const tab = await chrome.tabs.get(activeInfo.tabId);
    if (tab && !isExcludedOrAuthUrl(tab.url)) {
      chrome.runtime.sendMessage({
        type: 'ACTIVE_TAB_CHANGED',
        payload: { tabId: tab.id, url: tab.url, title: tab.title },
      }).catch(() => {
        // Suppress error if side panel is closed
      });
    }
  } catch (err) {
    console.warn('[Nexus AI] onActivated error:', err);
  }
});

// Broadcast completed page loads for active normal-window tabs
chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  if (changeInfo.status === 'complete' && tab.active && !isExcludedOrAuthUrl(tab.url)) {
    if (!(await isNormalBrowserWindow(tab.windowId))) return;
    chrome.runtime.sendMessage({
      type: 'ACTIVE_TAB_UPDATED',
      payload: { tabId, url: tab.url, title: tab.title },
    }).catch(() => {
      // Suppress error if side panel is closed
    });
  }
});

// Helper: Ensure content script is injected if not already running
async function ensureContentScriptInjected(tabId: number): Promise<boolean> {
  try {
    // Attempt ping to see if content script answers
    const response = await chrome.tabs.sendMessage(tabId, { type: 'PING', timestamp: Date.now() });
    if (response && response.type === 'PONG') {
      return true;
    }
  } catch {
    // Content script not present, attempt injection
  }

  try {
    await chrome.scripting.executeScript({
      target: { tabId },
      files: ['content.js'],
    });
    // Wait brief moment for script to initialize
    await new Promise((r) => setTimeout(r, 100));
    return true;
  } catch (err) {
    console.error('[Nexus AI] Failed to inject content script into tab:', tabId, err);
    return false;
  }
}

// Router for Extension Messages
chrome.runtime.onMessage.addListener((message: NexusMessage, _sender, sendResponse) => {
  // Handle PING from anywhere
  if (message.type === 'PING') {
    sendResponse({ type: 'PONG', timestamp: Date.now() });
    return true;
  }

  // Handle Tab Listing
  if (message.type === 'GET_TABS') {
    chrome.tabs.query({ currentWindow: true }).then((tabs) => {
      const tabInfos: TabInfo[] = tabs.map((t) => ({
        id: t.id,
        title: t.title,
        url: t.url,
        favIconUrl: t.favIconUrl,
        groupId: t.groupId,
        active: t.active,
      }));
      sendResponse({
        type: 'GET_TABS_RESULT',
        requestId: message.requestId,
        payload: { tabs: tabInfos },
      });
    });
    return true;
  }

  // Handle Smart Tab Grouping
  if (message.type === 'SMART_GROUP_TABS') {
    groupTabsByDomain().then((count) => {
      sendResponse({
        type: 'SMART_GROUP_TABS_RESULT',
        requestId: message.requestId,
        payload: { success: true, groupsCreated: count },
      });
    });
    return true;
  }

  // Forward Page Context, Job Extraction, and Action requests to the active tab in a normal browser window
  if (
    message.type === 'GET_PAGE_CONTEXT' ||
    message.type === 'GET_SELECTED_TEXT' ||
    message.type === 'INDEX_PAGE_ELEMENTS' ||
    message.type === 'EXECUTE_BROWSER_ACTION' ||
    message.type === 'HIGHLIGHT_ELEMENT' ||
    message.type === 'EXTRACT_JOB_DETAILS'
  ) {
    chrome.tabs.query({ active: true, windowType: 'normal' }).then(async (tabs) => {
      const activeTab = tabs.find((t) => t.id && !isExcludedOrAuthUrl(t.url)) || tabs[0];
      if (!activeTab || !activeTab.id || isExcludedOrAuthUrl(activeTab.url)) {
        sendResponse({
          type: 'PAGE_CONTEXT_RESULT',
          requestId: (message as any).requestId || '',
          skippedAuthOrRestricted: true,
          payload: {
            title: 'System / Restricted Page',
            url: activeTab?.url || '',
            domain: 'internal',
            timestamp: Date.now(),
            wordCount: 0,
            hasSelection: false,
            cleanedText: 'Cannot access internal browser pages or authentication popups due to security restrictions.',
            headings: [],
            interactiveElementsCount: 0,
          },
        });
        return;
      }

      if (message.type === 'EXECUTE_BROWSER_ACTION') {
        const action = message.payload;

        if (
          action.observedTabId !== activeTab.id ||
          action.observedUrl !== activeTab.url
        ) {
          sendResponse({
            type: 'BROWSER_ACTION_RESULT',
            requestId: message.requestId,
            payload: {
              actionId: action.actionId,
              actionType: action.actionType,
              success: false,
              executionTimeMs: 0,
              domChanged: false,
              postActionUrl: activeTab.url || '',
              verifiedStateChange: 'STALE_TAB',
              error: 'Active tab changed after observation. Action blocked.',
            },
          });
          return;
        }
      }

      await ensureContentScriptInjected(activeTab.id);

      try {
        const response = await chrome.tabs.sendMessage(
          activeTab.id, message, { frameId: 0 }
        );

        if (
          message.type === 'INDEX_PAGE_ELEMENTS' &&
          response?.payload
        ) {
          response.payload.tabId = activeTab.id;
        }

        sendResponse(response);
      } catch (err) {
        console.error('[Nexus AI] Error communicating with content script:', err);
        sendResponse({ error: 'Failed to communicate with webpage content script.' });
      }
    });
    return true;
  }

  return false;
});

// Domain-based tab grouping logic
async function groupTabsByDomain(): Promise<number> {
  if (!chrome.tabs.group) return 0;

  const tabs = await chrome.tabs.query({ currentWindow: true });
  const domainGroups = new Map<string, number[]>();

  for (const tab of tabs) {
    if (!tab.id || !tab.url || tab.url.startsWith('chrome://')) continue;
    try {
      const url = new URL(tab.url);
      const host = url.hostname.replace('www.', '');
      if (!domainGroups.has(host)) {
        domainGroups.set(host, []);
      }
      domainGroups.get(host)!.push(tab.id);
    } catch {
      // Invalid URL, ignore
    }
  }

  let groupsCreated = 0;
  for (const [domain, tabIds] of domainGroups.entries()) {
    if (tabIds.length >= 2) {
      try {
        const groupId = await chrome.tabs.group({ tabIds });
        const colors: chrome.tabGroups.ColorEnum[] = ['blue', 'cyan', 'green', 'yellow', 'orange', 'red', 'purple', 'pink'];
        const randomColor = colors[Math.floor(Math.random() * colors.length)];
        await chrome.tabGroups.update(groupId, {
          title: domain.charAt(0).toUpperCase() + domain.slice(1),
          color: randomColor,
          collapsed: false,
        });
        groupsCreated++;
      } catch (err) {
        console.warn('[Nexus AI] Grouping error for domain:', domain, err);
      }
    }
  }

  return groupsCreated;
}
