/**
 * Nexus AI — Type-Safe Inter-Process Communication (IPC) Protocol
 * Strict typing across Side Panel, Content Scripts, and Background Service Worker.
 */

export type ActionType = 'CLICK' | 'TYPE' | 'SCROLL' | 'EXTRACT' | 'NAVIGATE';

export interface InteractiveElement {
  nexusId: string;
  tagName: string;
  type?: string;
  role?: string;
  text: string;
  selector: string;
  isInteractive: boolean;
  isVisible: boolean;
  attributes: Record<string, string>;
  boundingBox?: {
    top: number;
    left: number;
    width: number;
    height: number;
  };
}

export interface PageMetadata {
  title: string;
  url: string;
  domain: string;
  timestamp: number;
  wordCount: number;
  hasSelection: boolean;
  selectedText?: string;
  favicon?: string;
}

export interface PageContext extends PageMetadata {
  cleanedText: string;
  headings: Array<{ level: number; text: string }>;
  interactiveElementsCount: number;
}

export interface BrowserActionIntent {
  actionId: string;
  actionType: ActionType;
  targetNexusId?: string;
  targetSelector?: string;
  inputValue?: string;
  reasoning: string;
  requiresApproval: boolean;
  confidenceScore: number;
  impactLevel: 'read' | 'low' | 'medium' | 'high';
}

export interface ActionVerificationResult {
  actionId: string;
  actionType: ActionType;
  success: boolean;
  executionTimeMs: number;
  error?: string;
  domChanged: boolean;
  postActionUrl: string;
  verifiedStateChange?: string;
}

export interface TabInfo {
  id?: number;
  title?: string;
  url?: string;
  favIconUrl?: string;
  groupId?: number;
  active: boolean;
}

export interface TabGroupSummary {
  id: number;
  title?: string;
  color: chrome.tabGroups.ColorEnum;
  tabCount: number;
}

// Discriminated union for all extension messages
export type NexusMessage =
  | { type: 'PING'; timestamp: number }
  | { type: 'PONG'; timestamp: number }
  | { type: 'GET_PAGE_CONTEXT'; requestId: string }
  | { type: 'PAGE_CONTEXT_RESULT'; requestId: string; payload: PageContext }
  | { type: 'GET_SELECTED_TEXT'; requestId: string }
  | { type: 'SELECTED_TEXT_RESULT'; requestId: string; payload: { selectedText: string; pageUrl: string } }
  | { type: 'INDEX_PAGE_ELEMENTS'; requestId: string }
  | { type: 'INDEX_PAGE_ELEMENTS_RESULT'; requestId: string; payload: { elements: InteractiveElement[] } }
  | { type: 'EXECUTE_BROWSER_ACTION'; requestId: string; payload: BrowserActionIntent }
  | { type: 'BROWSER_ACTION_RESULT'; requestId: string; payload: ActionVerificationResult }
  | { type: 'HIGHLIGHT_ELEMENT'; payload: { nexusId: string; highlight: boolean } }
  | { type: 'GET_TABS'; requestId: string }
  | { type: 'GET_TABS_RESULT'; requestId: string; payload: { tabs: TabInfo[] } }
  | { type: 'SMART_GROUP_TABS'; requestId: string; payload: { groupBy: 'domain' | 'topic' } }
  | { type: 'SMART_GROUP_TABS_RESULT'; requestId: string; payload: { success: boolean; groupsCreated: number } };
