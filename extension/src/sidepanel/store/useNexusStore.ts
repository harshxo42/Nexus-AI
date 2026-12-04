import { create } from 'zustand';
import { PageContext, JobContext, InteractiveElement, BrowserActionIntent, ActionVerificationResult } from '../../types/messages';

export interface UserProfile {
  id: string;
  email: string;
  name: string;
  picture?: string;
  provider: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system' | 'agent-action';
  content: string;
  timestamp: number;
  actionDetails?: BrowserActionIntent;
  verificationResult?: ActionVerificationResult;
}

export interface AgentExecutionStep {
  stepNumber: number;
  phase: 'OBSERVE' | 'PLAN' | 'DECIDE' | 'VALIDATE' | 'APPROVE' | 'EXECUTE' | 'VERIFY';
  description: string;
  status: 'pending' | 'running' | 'completed' | 'failed' | 'waiting_approval';
  details?: any;
  timestamp: number;
}

interface NexusState {
  // Theme & Navigation
  theme: 'dark' | 'light';
  activeTabNav: 'chat' | 'agent' | 'rag' | 'jobs' | 'tabs';
  setTheme: (theme: 'dark' | 'light') => void;
  setActiveTabNav: (tab: 'chat' | 'agent' | 'rag' | 'jobs' | 'tabs') => void;

  // Active Webpage Context
  pageContext: PageContext | null;
  selectedJobContext: JobContext | null;
  isLoadingContext: boolean;
  interactiveElements: InteractiveElement[];
  setPageContext: (ctx: PageContext | null) => void;
  setSelectedJobContext: (job: JobContext | null) => void;
  setIsLoadingContext: (loading: boolean) => void;
  setInteractiveElements: (elements: InteractiveElement[]) => void;

  // Chat & AI Synthesis
  messages: ChatMessage[];
  isGenerating: boolean;
  addMessage: (msg: Omit<ChatMessage, 'id' | 'timestamp'>) => void;
  updateLastMessage: (chunk: string) => void;
  replaceLastMessage: (content: string) => void;
  setIsGenerating: (generating: boolean) => void;
  clearMessages: () => void;

  // Agent State & Approval Gate
  agentGoal: string;
  isAgentRunning: boolean;
  pendingApprovalAction: BrowserActionIntent | null;
  executionSteps: AgentExecutionStep[];
  setAgentGoal: (goal: string) => void;
  setIsAgentRunning: (running: boolean) => void;
  setPendingApprovalAction: (action: BrowserActionIntent | null) => void;
  addExecutionStep: (step: Omit<AgentExecutionStep, 'timestamp'>) => void;
  updateExecutionStep: (stepNumber: number, update: Partial<AgentExecutionStep>) => void;
  clearAgentState: () => void;

  // Backend Health
  backendConnected: boolean;
  setBackendConnected: (connected: boolean) => void;

  // Authentication
  user: UserProfile | null;
  accessToken: string | null;
  refreshToken: string | null;
  isAuthenticated: boolean;
  isLoginModalOpen: boolean;
  setAuth: (user: UserProfile, accessToken: string, refreshToken: string) => void;
  setTokens: (accessToken: string, refreshToken: string) => void;
  logout: () => void;
  setIsLoginModalOpen: (isOpen: boolean) => void;
}

export const useNexusStore = create<NexusState>((set) => ({
  theme: 'dark',
  activeTabNav: 'chat',
  setTheme: (theme) => {
    if (theme === 'dark') {
      document.documentElement.classList.add('dark');
    } else {
      document.documentElement.classList.remove('dark');
    }
    set({ theme });
  },
  setActiveTabNav: (activeTabNav) => set({ activeTabNav }),

  pageContext: null,
  selectedJobContext: null,
  isLoadingContext: false,
  interactiveElements: [],
  setPageContext: (pageContext) => set({ pageContext }),
  setSelectedJobContext: (selectedJobContext) => set({ selectedJobContext }),
  setIsLoadingContext: (isLoadingContext) => set({ isLoadingContext }),
  setInteractiveElements: (interactiveElements) => set({ interactiveElements }),

  messages: [
    {
      id: 'welcome',
      role: 'system',
      content: 'Nexus AI Copilot initialized. I have live access to your current webpage. Ask questions, request summaries, or assign browser tasks.',
      timestamp: Date.now(),
    },
  ],
  isGenerating: false,
  addMessage: (msg) =>
    set((state) => ({
      messages: [
        ...state.messages,
        {
          ...msg,
          id: `msg-${Date.now()}-${Math.random().toString(36).substr(2, 5)}`,
          timestamp: Date.now(),
        },
      ],
    })),
  updateLastMessage: (chunk) =>
    set((state) => {
      const msgs = [...state.messages];
      if (msgs.length > 0) {
        const last = msgs[msgs.length - 1];
        if (last.role === 'assistant') {
          msgs[msgs.length - 1] = { ...last, content: last.content + chunk };
        }
      }
      return { messages: msgs };
    }),
  replaceLastMessage: (content) =>
    set((state) => {
      const msgs = [...state.messages];
      if (msgs.length > 0) {
        const last = msgs[msgs.length - 1];
        if (last.role === 'assistant') {
          msgs[msgs.length - 1] = { ...last, content };
        }
      }
      return { messages: msgs };
    }),
  setIsGenerating: (isGenerating) => set({ isGenerating }),
  clearMessages: () =>
    set({
      messages: [
        {
          id: 'welcome',
          role: 'system',
          content: 'Chat cleared. Ask anything about this page or assign an automation goal.',
          timestamp: Date.now(),
        },
      ],
    }),

  agentGoal: '',
  isAgentRunning: false,
  pendingApprovalAction: null,
  executionSteps: [],
  setAgentGoal: (agentGoal) => set({ agentGoal }),
  setIsAgentRunning: (isAgentRunning) => set({ isAgentRunning }),
  setPendingApprovalAction: (pendingApprovalAction) => set({ pendingApprovalAction }),
  addExecutionStep: (step) =>
    set((state) => ({
      executionSteps: [...state.executionSteps, { ...step, timestamp: Date.now() }],
    })),
  updateExecutionStep: (stepNumber, update) =>
    set((state) => ({
      executionSteps: state.executionSteps.map((s) =>
        s.stepNumber === stepNumber ? { ...s, ...update } : s
      ),
    })),
  clearAgentState: () =>
    set({
      agentGoal: '',
      isAgentRunning: false,
      pendingApprovalAction: null,
      executionSteps: [],
    }),

  backendConnected: false,
  setBackendConnected: (backendConnected) => set({ backendConnected }),

  // Authentication initial state
  user: null,
  accessToken: null,
  refreshToken: null,
  isAuthenticated: false,
  isLoginModalOpen: false,

  setAuth: (user, accessToken, refreshToken) => {
    try {
      if (typeof chrome !== 'undefined' && chrome.storage?.local) {
        chrome.storage.local.set({ nexus_auth: { user, accessToken, refreshToken } });
      } else if (typeof localStorage !== 'undefined') {
        localStorage.setItem('nexus_auth', JSON.stringify({ user, accessToken, refreshToken }));
      }
    } catch (e) {
      console.warn('[Nexus AI] Failed to save auth tokens to storage:', e);
    }
    set({ user, accessToken, refreshToken, isAuthenticated: true, isLoginModalOpen: false });
  },

  setTokens: (accessToken, refreshToken) => {
    set((state) => {
      const updated = { ...state, accessToken, refreshToken, isAuthenticated: true };
      try {
        if (typeof chrome !== 'undefined' && chrome.storage?.local) {
          chrome.storage.local.set({ nexus_auth: { user: state.user, accessToken, refreshToken } });
        } else if (typeof localStorage !== 'undefined') {
          localStorage.setItem('nexus_auth', JSON.stringify({ user: state.user, accessToken, refreshToken }));
        }
      } catch (e) {
        console.warn('[Nexus AI] Failed to update auth tokens:', e);
      }
      return updated;
    });
  },

  logout: () => {
    try {
      if (typeof chrome !== 'undefined' && chrome.storage?.local) {
        chrome.storage.local.remove(['nexus_auth']);
      } else if (typeof localStorage !== 'undefined') {
        localStorage.removeItem('nexus_auth');
      }
    } catch (e) {
      console.warn('[Nexus AI] Failed to clear auth from storage:', e);
    }
    set({ user: null, accessToken: null, refreshToken: null, isAuthenticated: false });
  },

  setIsLoginModalOpen: (isLoginModalOpen) => set({ isLoginModalOpen }),
}));
