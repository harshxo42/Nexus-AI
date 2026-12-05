import {
  NexusMessage,
  PageContext,
  JobContext,
  InteractiveElement,
  BrowserActionIntent,
  ActionVerificationResult,
} from '../types/messages';

console.log('[Nexus AI] Content Script injected into:', window.location.href);

// DOM Sanitization & Context Extractor
const NOISE_SELECTORS = [
  'script',
  'style',
  'noscript',
  'iframe',
  'svg',
  'nav',
  'footer',
  'header',
  'aside',
  '[role="navigation"]',
  '[role="banner"]',
  '[role="complementary"]',
  '[role="contentinfo"]',
  '[aria-hidden="true"]',
  '[hidden]',
  '.mw-jump-link',
  '.vector-header-container',
  '.vector-column-start',
  '.vector-column-end',
  '.vector-page-toolbar',
  '.mw-editsection',
  '.navbox',
  '.vertical-navbox',
  '.sistersitebox',
  '.advertisement',
  '[class*="cookie-banner"]',
].join(', ');

function findMainContentRoot(): HTMLElement {
  const candidates = [
    '#mw-content-text .mw-parser-output',
    'article',
    'main',
    '[role="main"]',
    '#main-content',
    '.main-content',
    '.article-body',
  ];

  for (const selector of candidates) {
    const el = document.querySelector(selector) as HTMLElement | null;
    if (el && (el.innerText || el.textContent || '').trim().length >= 180) {
      return el;
    }
  }
  return document.body;
}

function isAuthOrSensitivePage(url: string): boolean {
  const lower = url.toLowerCase();
  return (
    lower.includes('accounts.google.com') ||
    lower.includes('.chromiumapp.org') ||
    lower.includes('/oauth') ||
    lower.includes('/auth/callback')
  );
}

function extractPageContext(): PageContext {
  const url = window.location.href;
  const domain = window.location.hostname;
  const title = document.title || 'Untitled Page';
  const timestamp = Date.now();

  if (isAuthOrSensitivePage(url)) {
    return {
      title: 'Authentication Page (Protected)',
      url,
      domain,
      timestamp,
      wordCount: 0,
      hasSelection: false,
      cleanedText: '',
      headings: [],
      interactiveElementsCount: 0,
    };
  }

  // Extract selected text if user highlighted anything
  const selection = window.getSelection();
  const selectedText = selection ? selection.toString().trim() : '';

  // Prioritize main content root (article / main / Wikipedia parser output)
  const contentRoot = findMainContentRoot();
  const clone = contentRoot.cloneNode(true) as HTMLElement;

  // Strip navigation, headers, footers, ads, scripts, and hidden nodes
  clone.querySelectorAll(NOISE_SELECTORS).forEach((node) => node.remove());
  // Also strip password/hidden inputs so sensitive values never leak
  clone.querySelectorAll('input[type="password"], input[type="hidden"]').forEach((node) => node.remove());

  // Extract headings from the cleaned main content first
  const headings: Array<{ level: number; text: string }> = [];
  const headingElements = clone.querySelectorAll('h1, h2, h3, h4');
  headingElements.forEach((el) => {
    const text = el.textContent?.replace(/\s+/g, ' ').trim();
    if (text && text.length > 1) {
      const level = parseInt(el.tagName.replace('H', ''), 10) || 1;
      headings.push({ level, text: text.slice(0, 120) });
    }
  });

  // Fallback to page h1 if main content root didn't contain it (e.g. Wikipedia h1#firstHeading sits above #mw-content-text)
  const pageH1 = document.querySelector('h1#firstHeading, main h1, article h1, h1');
  if (pageH1?.textContent?.trim()) {
    const h1Text = pageH1.textContent.replace(/\s+/g, ' ').trim().slice(0, 120);
    if (!headings.some((h) => h.text === h1Text)) {
      headings.unshift({ level: 1, text: h1Text });
    }
  }

  // Extract clean text preserving paragraph boundaries
  const rawText = clone.innerText || clone.textContent || '';
  const normalizedParagraphs = rawText
    .split(/\n+/)
    .map((line) => line.replace(/[ \t]+/g, ' ').trim())
    .filter((line) => line.length > 0)
    .join('\n\n');

  const maxChars = 25000;
  let cleanedText = normalizedParagraphs;
  if (cleanedText.length > maxChars) {
    const slice = cleanedText.slice(0, maxChars);
    const lastSpace = slice.lastIndexOf(' ');
    cleanedText = (lastSpace > maxChars - 500 ? slice.slice(0, lastSpace) : slice).trim();
  }

  const words = cleanedText ? cleanedText.split(/\s+/).length : 0;

  // Count actionable interactive elements
  const interactiveCount = document.querySelectorAll(
    'a[href], button, input:not([type="hidden"]), select, textarea, [role="button"]'
  ).length;

  return {
    title,
    url,
    domain,
    timestamp,
    wordCount: words,
    hasSelection: selectedText.length > 0,
    selectedText: selectedText || undefined,
    cleanedText,
    headings: headings.slice(0, 20),
    interactiveElementsCount: interactiveCount,
  };
}

// Index actionable elements with data-nexus-id
function indexInteractiveElements(): InteractiveElement[] {
  const elements: InteractiveElement[] = [];
  const selector =
    'button, a[href], input:not([type="hidden"]), select, textarea, [role="button"], [role="link"], [role="combobox"], [role="menuitem"], [role="checkbox"], [role="radio"], [role="tab"]';
  const standardNodes = Array.from(
    document.querySelectorAll<HTMLElement>(selector)
  );
  const standardSet = new Set(standardNodes);

  const customNodes = Array.from(
    document.querySelectorAll<HTMLElement>(
      'div, span, li, summary, [tabindex], [onclick], [contenteditable="true"]'
    )
  ).filter((node) => {
    if (standardSet.has(node)) return false;
    if (node.closest(selector)) return false;
    if (node.querySelector(selector)) return false;

    if (node.closest(
      '[hidden], [inert], [aria-hidden="true"], [aria-disabled="true"]'
    )) return false;

    if (node.querySelector(
      'input, textarea, select, [contenteditable="true"]'
    )) return false;

    const rect = node.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return false;

    const style = window.getComputedStyle(node);
    if (style.display === 'none' || style.visibility === 'hidden') {
      return false;
    }

    const label = (
      node.getAttribute('aria-label') ||
      node.getAttribute('title') ||
      node.innerText ||
      ''
    ).replace(/\s+/g, ' ').trim();

    if (!label || label.length > 100) return false;

    const explicitInteraction =
      node.hasAttribute('onclick') ||
      node.tabIndex >= 0 ||
      node.tagName === 'SUMMARY' ||
      node.isContentEditable;

    const pointerInteraction =
      style.cursor === 'pointer' &&
      (!node.parentElement ||
        window.getComputedStyle(node.parentElement).cursor !== 'pointer');

    return explicitInteraction || pointerInteraction;
  });

  const nodes = [...standardNodes, ...customNodes];

  // Prefer visible, named controls before applying the catalog limit.
  const score = (node: HTMLElement): number => {
    const rect = node.getBoundingClientRect();
    const inViewport =
      rect.bottom > 0 && rect.right > 0 &&
      rect.top < window.innerHeight &&
      rect.left < window.innerWidth;

    const label = (
      node.getAttribute('aria-label') ||
      node.getAttribute('title') ||
      node.innerText ||
      node.getAttribute('placeholder') ||
      ''
    ).trim();

    let priority = inViewport ? 40 : 0;
    if (label) priority += 20;
    if (label.length > 0 && label.length <= 40) priority += 10;
    if (!standardSet.has(node)) priority += 15;
    if (node.getAttribute('role') === 'tab') priority += 15;
    if (node.matches('input, textarea, select')) priority += 10;

    return priority;
  };

  const priorities = new Map(
    nodes.map(node => [node, score(node)])
  );

  nodes.sort((a, b) =>
    (priorities.get(b) || 0) - (priorities.get(a) || 0)
  );

  const usedIds = new Set<string>();
  for (const node of nodes) {
    // Skip invisible elements
    const rect = node.getBoundingClientRect();
    const style = window.getComputedStyle(node);
    const isVisible =
      rect.width > 0 &&
      rect.height > 0 &&
      style.visibility !== 'hidden' &&
      style.display !== 'none' &&
      parseFloat(style.opacity || '1') > 0.05;

    if (!isVisible) continue;

    // Security Gatekeeper: Never index or touch sensitive inputs (passwords, credit cards, SSNs, secrets, OTPs)
    const inputType = (node.getAttribute('type') || '').toLowerCase();
    const sensitiveTokens = [
      'password',
      'card',
      'cvv',
      'cvc',
      'cvn',
      'ssn',
      'secret',
      'token',
      'passcode',
      'otp',
      'pin',
      'credit_card',
      'account_number',
      'auth',
      'security_code',
    ];
    const nameAttr = (node.getAttribute('name') || '').toLowerCase();
    const autocompleteAttr = (node.getAttribute('autocomplete') || '').toLowerCase();
    const idAttr = (node.getAttribute('id') || '').toLowerCase();
    const ariaLabel = (node.getAttribute('aria-label') || '').toLowerCase();
    const placeholder = (node.getAttribute('placeholder') || '').toLowerCase();

    const isSensitive =
      inputType === 'password' ||
      sensitiveTokens.some(
        (t) =>
          autocompleteAttr.includes(t) ||
          nameAttr.includes(t) ||
          idAttr.includes(t) ||
          ariaLabel.includes(t) ||
          placeholder.includes(t)
      );

    if (isSensitive) {
      continue;
    }

    // Reuse existing data-nexus-id if present to keep identity stable across re-scans
    let nexusId = node.getAttribute('data-nexus-id');
    if (!nexusId || usedIds.has(nexusId)) {
      nexusId = `nexus-el-${generateSecureId()}`;
      node.setAttribute('data-nexus-id', nexusId);
    }
    usedIds.add(nexusId);

    const tagName = node.tagName.toLowerCase();
    const role = node.getAttribute('role') || undefined;
    const accessibleName = (
      node.getAttribute('aria-label') ||
      node.getAttribute('title') ||
      node.getAttribute('placeholder') ||
      node.innerText ||
      node.getAttribute('value') ||
      ''
    )
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, 100);

    const text = (node.innerText || node.getAttribute('value') || accessibleName)
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, 80);

    const isDisabled =
      node.hasAttribute('disabled') ||
      (node as any).disabled === true ||
      node.getAttribute('aria-disabled') === 'true';

    let currentValue: string | undefined = undefined;
    if (node instanceof HTMLInputElement || node instanceof HTMLTextAreaElement || node instanceof HTMLSelectElement) {
      currentValue = node.value;
    }

    const attributes: Record<string, string> = {};
    if (node.id) attributes['id'] = node.id;
    if (node.getAttribute('name')) attributes['name'] = node.getAttribute('name')!;
    if (node.getAttribute('type')) attributes['type'] = node.getAttribute('type')!;
    if (node.getAttribute('href')) attributes['href'] = node.getAttribute('href')!;

    // Compute unique CSS selector path
    const pathSelector = computeSelector(node);

    elements.push({
      nexusId,
      tagName,
      type: inputType || undefined,
      role,
      text,
      accessibleName,
      selector: pathSelector,
      isInteractive: !isDisabled,
      isVisible: true,
      isDisabled,
      value: currentValue,
      attributes,
      boundingBox: {
        top: Math.round(rect.top + window.scrollY),
        left: Math.round(rect.left + window.scrollX),
        width: Math.round(rect.width),
        height: Math.round(rect.height),
      },
    });

    if (elements.length >= 75) break; // Limit elements for performance and token economy
  }

  return elements;
}

function computeSelector(el: HTMLElement): string {
  if (el.id) return `#${CSS.escape(el.id)}`;
  const tagName = el.tagName.toLowerCase();
  const classes = Array.from(el.classList)
    .slice(0, 2)
    .map((c) => `.${CSS.escape(c)}`)
    .join('');
  return `${tagName}${classes}`;
}

// Action execution engine
async function executeAction(action: BrowserActionIntent): Promise<ActionVerificationResult> {
  const startTime = performance.now();
  const initialUrl = window.location.href;
  let targetElement: HTMLElement | null = null;

  if (action.targetNexusId) {
    const matches = document.querySelectorAll<HTMLElement>(
      `[data-nexus-id="${CSS.escape(action.targetNexusId)}"]`
    );
    targetElement = matches.length === 1 ? matches[0] : null;
  }
  if (!action.targetNexusId && action.targetSelector) {
    targetElement = document.querySelector(action.targetSelector) as HTMLElement;
  }

  let domChanged = false;
  let outcomeEvidence: string | undefined;
  const observer = new MutationObserver(() => {
    domChanged = true;
  });
  observer.observe(document.body, { childList: true, subtree: true, attributes: true });

  try {
    switch (action.actionType) {
      case 'CLICK': {
        if (!targetElement) {
          throw new Error(`Target element not found: ${action.targetNexusId || action.targetSelector}`);
        }
        if (targetElement.hasAttribute('disabled') || (targetElement as any).disabled) {
          throw new Error(`Cannot click disabled element: ${action.targetNexusId || action.targetSelector}`);
        }

        targetElement.scrollIntoView({ behavior: 'smooth', block: 'center' });
        await new Promise((r) => setTimeout(r, 150));

        if (
          !targetElement.isConnected ||
          targetElement.hasAttribute('disabled') ||
          targetElement.getAttribute('aria-disabled') === 'true' ||
          window.location.href !== initialUrl
        ) {
          throw new Error('Click target became stale or disabled.');
        }

        // Ignore mutations caused by scrolling before the click.
        observer.takeRecords();
        domChanged = false;

        targetElement.click();
        await new Promise((r) => setTimeout(r, 250));
        break;
      }

      case 'TYPE': {
        if (!targetElement) {
          throw new Error(`Target input not found: ${action.targetNexusId || action.targetSelector}`);
        }
        if (!(targetElement instanceof HTMLInputElement || targetElement instanceof HTMLTextAreaElement)) {
          throw new Error(`Target element is not an input or textarea: ${targetElement.tagName}`);
        }
        const typeAttr = (targetElement.getAttribute('type') || '').toLowerCase();
        if (typeAttr === 'password') {
          throw new Error('Security Violation: Automated typing into password fields is strictly forbidden.');
        }

        targetElement.scrollIntoView({ behavior: 'smooth', block: 'center' });
        targetElement.focus();

        const valueToType = action.inputValue || '';
        targetElement.value = valueToType;
        targetElement.dispatchEvent(new Event('input', { bubbles: true }));
        targetElement.dispatchEvent(new Event('change', { bubbles: true }));
        targetElement.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true }));

        await new Promise((r) => setTimeout(r, 250));

        if (!targetElement.isConnected || targetElement.value !== valueToType) {
          throw new Error('Typed value could not be verified.');
        }

        outcomeEvidence = 'INPUT_VALUE_CONFIRMED';
        break;
      }

      case 'SELECT': {
        if (!targetElement) {
          throw new Error(`Target select dropdown not found: ${action.targetNexusId || action.targetSelector}`);
        }
        if (!(targetElement instanceof HTMLSelectElement)) {
          throw new Error(`Target element is not a <select> element: ${targetElement.tagName}`);
        }

        const valueToSelect = action.inputValue || '';
        let matched = false;
        for (let i = 0; i < targetElement.options.length; i++) {
          const opt = targetElement.options[i];
          if (opt.value === valueToSelect || opt.text.toLowerCase().includes(valueToSelect.toLowerCase())) {
            targetElement.selectedIndex = i;
            matched = true;
            break;
          }
        }
        if (!matched) {
          throw new Error('Requested dropdown option was not found.');
        }

        const expectedValue = targetElement.value;

        targetElement.dispatchEvent(new Event('input', { bubbles: true }));
        targetElement.dispatchEvent(new Event('change', { bubbles: true }));

        await new Promise((r) => setTimeout(r, 250));

        if (!targetElement.isConnected || targetElement.value !== expectedValue) {
          throw new Error('Dropdown selection could not be verified.');
        }

        outcomeEvidence = 'SELECT_VALUE_CONFIRMED';
        break;
      }

      case 'SCROLL': {
        const direction = (action.inputValue || 'down').toLowerCase();
        if (!['up', 'down', 'top', 'bottom'].includes(direction)) {
          throw new Error('Unsupported scroll direction.');
        }

        const root = document.scrollingElement as HTMLElement | null;
        const upwards = direction === 'up' || direction === 'top';

        const canScroll = (el: HTMLElement) =>
          el.clientHeight > 0 &&
          el.scrollHeight > el.clientHeight + 2 &&
          (upwards
            ? el.scrollTop > 1
            : el.scrollTop < el.scrollHeight - el.clientHeight - 1);

        const candidates = Array.from(
          document.querySelectorAll<HTMLElement>('body *')
        ).filter((el) => {
          const style = getComputedStyle(el);
          const rect = el.getBoundingClientRect();
          return /^(auto|scroll|overlay)$/.test(style.overflowY) &&
            rect.width > 0 && rect.height > 0 &&
            rect.bottom > 0 && rect.top < window.innerHeight &&
            rect.right > 0 && rect.left < window.innerWidth &&
            canScroll(el);
        });

        candidates.sort((a, b) =>
          b.clientWidth * b.clientHeight -
          a.clientWidth * a.clientHeight
        );

        let scroller: HTMLElement | null = null;
        let ancestor = targetElement;

        while (ancestor) {
          if (canScroll(ancestor) &&
              /^(auto|scroll|overlay)$/.test(getComputedStyle(ancestor).overflowY)) {
            scroller = ancestor;
            break;
          }
          ancestor = ancestor.parentElement;
        }

        scroller = scroller ||
          (root && canScroll(root) ? root : candidates[0]) ||
          null;

        if (!scroller) {
          throw new Error('No scrollable area can move in the requested direction.');
        }

        const before = scroller.scrollTop;
        const distance = 400;
        const nextTop = direction === 'top' ? 0 :
          direction === 'bottom' ? scroller.scrollHeight :
          before + (upwards ? -distance : distance);

        scroller.scrollTo({ top: nextTop, behavior: 'instant' });
        await new Promise((r) => setTimeout(r, 250));

        if (Math.abs(scroller.scrollTop - before) < 1) {
          throw new Error('Scroll position did not change.');
        }

        observer.disconnect();

        return {
          actionId: action.actionId,
          actionType: action.actionType,
          success: true,
          executionTimeMs: Math.round(performance.now() - startTime),
          domChanged: false,
          postActionUrl: window.location.href,
          verifiedStateChange: 'SCROLL_POSITION_CHANGED',
        };
      }

      case 'WAIT_FOR_ELEMENT': {
        const timeout = action.timeoutMs || 4000;
        const selectorToWait = action.targetSelector || (action.targetNexusId ? `[data-nexus-id="${action.targetNexusId}"]` : '');
        if (!selectorToWait && !action.inputValue) {
          throw new Error('WAIT_FOR_ELEMENT requires targetSelector, targetNexusId, or text in inputValue.');
        }

        const waitStart = performance.now();
        let found = false;

        while (performance.now() - waitStart < timeout) {
          if (selectorToWait && document.querySelector(selectorToWait)) {
            found = true;
            break;
          }
          if (action.inputValue && document.body.innerText.includes(action.inputValue)) {
            found = true;
            break;
          }
          await new Promise((r) => setTimeout(r, 100));
        }

        if (!found) {
          throw new Error(`Timeout after ${timeout}ms waiting for element: ${selectorToWait || action.inputValue}`);
        }
        outcomeEvidence = 'ELEMENT_FOUND';
        break;
      }

      case 'NAVIGATE': {
        if (!action.inputValue) throw new Error('Missing URL for NAVIGATE action');
        const urlLower = action.inputValue.trim().toLowerCase();
        if (['javascript:', 'data:', 'file:', 'vbscript:'].some((scheme) => urlLower.startsWith(scheme))) {
          throw new Error(`Security Policy Violation: Blocked navigation to disallowed URI scheme: ${action.inputValue}`);
        }
        window.location.href = action.inputValue;
        break;
      }

      case 'COMPLETE':
      case 'EXTRACT': {
        // No-op observation/completion
        break;
      }

      default:
        throw new Error(`Unsupported action type: ${action.actionType}`);
    }

    // Allow settling time for mutations
    await new Promise((r) => setTimeout(r, 250));
    observer.disconnect();

    const executionTimeMs = Math.round(performance.now() - startTime);
    const verifiedStateChange =
      outcomeEvidence ||
      (window.location.href !== initialUrl
        ? 'URL_CHANGED'
        : domChanged
        ? 'DOM_MUTATED'
        : 'STATE_STATIC');

    if (verifiedStateChange === 'STATE_STATIC') {
      throw new Error('No observable action outcome was confirmed.');
    }

    return {
      actionId: action.actionId,
      actionType: action.actionType,
      success: true,
      executionTimeMs,
      domChanged,
      postActionUrl: window.location.href,
      verifiedStateChange,
    };
  } catch (err: unknown) {
    observer.disconnect();
    const executionTimeMs = Math.round(performance.now() - startTime);
    const errorMessage = err instanceof Error ? err.message : String(err);
    return {
      actionId: action.actionId,
      actionType: action.actionType,
      success: false,
      executionTimeMs,
      error: errorMessage,
      domChanged,
      postActionUrl: window.location.href,
      verifiedStateChange: 'ERROR',
    };
  }
}

function highlightElement(el: HTMLElement, highlight: boolean) {
  if (highlight) {
    el.setAttribute('data-nexus-original-outline', el.style.outline || '');
    el.style.outline = '3px solid #0066ff';
    el.style.outlineOffset = '2px';
  } else {
    const original = el.getAttribute('data-nexus-original-outline') || '';
    el.style.outline = original;
    el.removeAttribute('data-nexus-original-outline');
  }
}

// SPA URL change detection so sidepanel invalidates stale context & Action Space
let lastObservedHref = window.location.href;
function notifyIfUrlChanged() {
  if (window.location.href !== lastObservedHref) {
    lastObservedHref = window.location.href;
    try {
      chrome.runtime.sendMessage({
        type: 'SPA_URL_CHANGED',
        payload: { url: lastObservedHref, title: document.title },
      }).catch(() => {});
    } catch {
      // Ignore if sidepanel/background is inactive
    }
  }
}
window.addEventListener('popstate', notifyIfUrlChanged);
window.addEventListener('hashchange', notifyIfUrlChanged);
setInterval(notifyIfUrlChanged, 1200);


function generateSecureId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, byte =>
    byte.toString(16).padStart(2, '0')
  ).join('');
}

const nexusDocumentId = generateSecureId();

// Listen for messages from Background Service Worker or Side Panel
chrome.runtime.onMessage.addListener((message: NexusMessage, _sender, sendResponse) => {
  if (message.type === 'PING') {
    sendResponse({ type: 'PONG', timestamp: Date.now() });
    return true;
  }

  if (message.type === 'GET_PAGE_CONTEXT') {
    try {
      const context = extractPageContext();
      sendResponse({
        type: 'PAGE_CONTEXT_RESULT',
        requestId: message.requestId,
        payload: context,
      });
    } catch (err: unknown) {
      console.error('[Nexus AI] Error extracting page context:', err);
    }
    return true;
  }

  if (message.type === 'GET_SELECTED_TEXT') {
    const sel = window.getSelection()?.toString().trim() || '';
    sendResponse({
      type: 'SELECTED_TEXT_RESULT',
      requestId: message.requestId,
      payload: { selectedText: sel, pageUrl: window.location.href },
    });
    return true;
  }

  if (message.type === 'INDEX_PAGE_ELEMENTS') {
    const elements = indexInteractiveElements();
    sendResponse({
      type: 'INDEX_PAGE_ELEMENTS_RESULT',
      requestId: message.requestId,
      payload: {
        elements,
        url: window.location.href,
        title: document.title,
        documentId: nexusDocumentId,
      },
    });
    return true;
  }

  if (message.type === 'EXECUTE_BROWSER_ACTION') {
    const action = message.payload;

    if (
      action.observedDocumentId !== nexusDocumentId ||
      action.observedUrl !== window.location.href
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
          postActionUrl: window.location.href,
          verifiedStateChange: 'STALE_DOCUMENT',
          error: 'Page changed after observation. Action blocked.',
        },
      });
      return true;
    }

    executeAction(action).then((result) => {
      sendResponse({
        type: 'BROWSER_ACTION_RESULT',
        requestId: message.requestId,
        payload: result,
      });
    });
    return true; // Keep channel open for async response
  }

  if (message.type === 'HIGHLIGHT_ELEMENT') {
    const el = document.querySelector(`[data-nexus-id="${message.payload.nexusId}"]`) as HTMLElement;
    if (el) highlightElement(el, message.payload.highlight);
    return true;
  }

  if (message.type === 'EXTRACT_JOB_DETAILS') {
    try {
      const details = extractJobPostingFromDom();
      sendResponse({
        type: 'EXTRACT_JOB_DETAILS_RESULT',
        requestId: message.requestId,
        payload: details,
      });
    } catch (err: unknown) {
      const pageCtx = extractPageContext();
      sendResponse({
        type: 'EXTRACT_JOB_DETAILS_RESULT',
        requestId: message.requestId,
        payload: {
          title: pageCtx.title,
          company: pageCtx.domain,
          text: pageCtx.cleanedText,
          url: pageCtx.url,
        },
      });
    }
    return true;
  }

  return false;
});

const LINKEDIN_JOB_NOISE_LINE_PATTERNS: RegExp[] = [
  /^(apply|easy apply|save|saved|share|show more|show less|follow|following|report this job|learn more|reactivate premium|try premium.*)$/i,
  /^(see who .+ has hired for this role|people you can reach out to|meet the hiring team|how you match|hiring insights|about the company)$/i,
  /^over \d+\s+applicants?$/i,
  /^\d+\s+applicants?$/i,
  /^[\d,.]+\s+followers?$/i,
  /^promoted by hirer/i,
  /^responses managed off linkedin/i,
  /^chart$/i,
  /^loading\.\.\.$/i,
];

function canonicalizeJobUrl(rawUrl: string): { url: string; jobId?: string } {
  try {
    const parsed = new URL(rawUrl);
    if (parsed.hostname.toLowerCase().includes('linkedin.com')) {
      const viewMatch = parsed.pathname.match(/\/jobs\/view\/(\d+)/);
      const currentJobId = parsed.searchParams.get('currentJobId');
      const jobId = viewMatch?.[1] || currentJobId || undefined;
      if (jobId) {
        return { url: `https://www.linkedin.com/jobs/view/${jobId}/`, jobId };
      }
    }
    ['refId', 'trackingId', 'trk', 'eBP', 'recommendedFlavor', 'utm_source', 'utm_medium', 'utm_campaign'].forEach(
      (param) => parsed.searchParams.delete(param)
    );
    return { url: parsed.toString() };
  } catch {
    return { url: rawUrl };
  }
}

function cleanJobDescriptionLines(rawText: string): string {
  const seenBlank = new Set<string>();
  const lines = rawText
    .split(/\n+/)
    .map((line) => line.replace(/[ \t]+/g, ' ').trim())
    .filter((line) => {
      if (!line) return false;
      if (LINKEDIN_JOB_NOISE_LINE_PATTERNS.some((re) => re.test(line))) {
        return false;
      }
      return true;
    });
  // Deduplicate immediate repeated consecutive lines
  const deduped: string[] = [];
  for (const line of lines) {
    if (deduped[deduped.length - 1] !== line) {
      deduped.push(line);
    }
  }
  void seenBlank;
  return deduped.join('\n\n').trim();
}

function buildJobContext(partial: {
  title: string;
  company: string;
  location?: string;
  employmentType?: string;
  workplaceType?: string;
  url: string;
  jobId?: string;
  text: string;
  source: JobContext['source'];
}): JobContext {
  const cleanTitle = partial.title
    .replace(/\s*\|\s*LinkedIn.*$/i, '')
    .replace(/\s*with verification$/i, '')
    .replace(/\s+/g, ' ')
    .trim();
  const cleanCompany = partial.company.replace(/\s+/g, ' ').trim();
  const cleanText = partial.text.trim();

  const missingFields: string[] = [];
  if (!cleanTitle) missingFields.push('title');
  if (!cleanCompany) missingFields.push('company');
  if (cleanText.length < 100) missingFields.push('text');

  const presentCore = 3 - missingFields.length;
  const confidence: JobContext['confidence'] =
    presentCore === 3 && cleanText.length >= 180
      ? 'high'
      : presentCore >= 2
      ? 'medium'
      : 'low';

  return {
    title: cleanTitle,
    company: cleanCompany,
    location: partial.location?.trim() || undefined,
    employmentType: partial.employmentType?.trim() || undefined,
    workplaceType: partial.workplaceType?.trim() || undefined,
    url: partial.url,
    jobId: partial.jobId,
    text: cleanText,
    source: partial.source,
    confidence,
    missingFields,
    extractedAt: Date.now(),
    isComplete: missingFields.length === 0,
  };
}

function extractCleanElementText(el: Element | null): string {
  if (!el) return '';
  const clone = el.cloneNode(true) as HTMLElement;
  clone
    .querySelectorAll(
      [
        'script',
        'style',
        'noscript',
        'button',
        'nav',
        'footer',
        'aside',
        'svg',
        'canvas',
        'figure',
        '[role="navigation"]',
        '.visually-hidden',
        '.artdeco-button',
        '.jobs-save-button',
        '.jobs-apply-button',
        '.jobs-apply-button--top-card',
        '.jobs-premium-upsell',
        '.jobs-ppc-banner',
        '.jobs-company__box',
        '.hirer-card__container',
        '.job-details-how-you-match-card',
        '.jobs-similar-jobs',
        '.jobs-search-results-list',
        '.scaffold-layout__list',
        '.msg-overlay-list-bubble',
        '[data-test-id*="apply"]',
        '[data-test-id*="save"]',
      ].join(', ')
    )
    .forEach((n) => n.remove());
  return cleanJobDescriptionLines(clone.innerText || clone.textContent || '');
}

function extractJobPostingFromDom(): JobContext {
  const host = window.location.hostname.toLowerCase();
  const { url: canonicalUrl, jobId } = canonicalizeJobUrl(window.location.href);

  // 1. Check for Schema.org JobPosting JSON-LD (preferred structured data)
  const jsonLdScripts = document.querySelectorAll('script[type="application/ld+json"]');
  for (const script of Array.from(jsonLdScripts)) {
    try {
      const data = JSON.parse(script.textContent || '{}');
      const item =
        data['@type'] === 'JobPosting'
          ? data
          : Array.isArray(data['@graph'])
          ? data['@graph'].find((g: any) => g['@type'] === 'JobPosting')
          : null;
      if (item && item.description) {
        const title = item.title || '';
        const company =
          typeof item.hiringOrganization === 'string'
            ? item.hiringOrganization
            : item.hiringOrganization?.name || '';
        const descDiv = document.createElement('div');
        descDiv.innerHTML = item.description || '';
        const descText = extractCleanElementText(descDiv);
        if (descText.length >= 30) {
          const addr = item.jobLocation?.address;
          const location = addr
            ? [addr.addressLocality, addr.addressRegion, addr.addressCountry].filter(Boolean).join(', ')
            : undefined;
          return buildJobContext({
            title,
            company,
            location,
            employmentType: Array.isArray(item.employmentType) ? item.employmentType[0] : item.employmentType,
            workplaceType: item.jobLocationType === 'TELECOMMUTE' ? 'Remote' : undefined,
            text: descText,
            url: canonicalUrl,
            jobId,
            source: 'json-ld',
          });
        }
      }
    } catch (_) {}
  }

  // 2. LinkedIn targeted adapter (supports /jobs/view/ and split-pane /jobs/search/ & /jobs/collections/)
  if (host.includes('linkedin.com')) {
    const detailsRoot =
      document.querySelector('.jobs-search__job-details--wrapper') ||
      document.querySelector('.scaffold-layout__detail') ||
      document.querySelector('.job-view-layout') ||
      document.querySelector('main') ||
      document;

    const liTitleSelectors = [
      '.job-details-jobs-unified-top-card__job-title h1',
      '.job-details-jobs-unified-top-card__job-title a',
      '.job-details-jobs-unified-top-card__job-title',
      '.jobs-unified-top-card__job-title',
      '.top-card-layout__title',
      'h1.t-24',
      'h1',
    ];
    let liTitle = '';
    for (const sel of liTitleSelectors) {
      const el = detailsRoot.querySelector(sel) || document.querySelector(sel);
      if (el?.textContent?.trim()) {
        liTitle = el.textContent.replace(/\s+/g, ' ').trim();
        break;
      }
    }

    const liCompanySelectors = [
      '.job-details-jobs-unified-top-card__company-name a',
      '.job-details-jobs-unified-top-card__company-name',
      '.jobs-unified-top-card__company-name a',
      '.jobs-unified-top-card__company-name',
      '.topcard__org-name-link',
    ];
    let liCompany = '';
    for (const sel of liCompanySelectors) {
      const el = detailsRoot.querySelector(sel) || document.querySelector(sel);
      if (el?.textContent?.trim()) {
        liCompany = el.textContent.replace(/\s+/g, ' ').trim();
        break;
      }
    }

    // Extract location, workplace type, and employment type from top card insights
    const topMetaEl =
      detailsRoot.querySelector('.job-details-jobs-unified-top-card__primary-description-container') ||
      detailsRoot.querySelector('.jobs-unified-top-card__bullet') ||
      detailsRoot.querySelector('.topcard__flavor--bullet');
    const rawTopMeta = topMetaEl?.textContent?.replace(/\s+/g, ' ').trim() || '';
    const firstMetaSegment = rawTopMeta.split('·')[0]?.trim() || '';
    const liLocation =
      firstMetaSegment && !/\b(applicant|ago|reposted)\b/i.test(firstMetaSegment)
        ? firstMetaSegment.slice(0, 120)
        : undefined;

    const insightText = Array.from(
      detailsRoot.querySelectorAll(
        '.job-details-jobs-unified-top-card__job-insight, .job-details-fit-level-preferences button, .jobs-unified-top-card__workplace-type'
      )
    )
      .map((n) => n.textContent || '')
      .join(' ')
      .replace(/\s+/g, ' ');

    const workplaceMatch = insightText.match(/\b(On-site|Hybrid|Remote)\b/i);
    const employmentMatch = insightText.match(/\b(Full-time|Part-time|Contract|Internship|Temporary)\b/i);

    const liDescSelectors = [
      '#job-details',
      '.jobs-description__content .jobs-box__html-content',
      '.jobs-description__content',
      '.jobs-description-content__text',
      '.jobs-box__html-content',
      '.show-more-less-html__markup',
    ];
    let liDesc = '';
    for (const sel of liDescSelectors) {
      const el = detailsRoot.querySelector(sel) || document.querySelector(sel);
      const extracted = extractCleanElementText(el);
      if (extracted.length >= 60) {
        liDesc = extracted;
        break;
      }
    }

    return buildJobContext({
      title: liTitle,
      company: liCompany,
      location: liLocation,
      workplaceType: workplaceMatch?.[1],
      employmentType: employmentMatch?.[1],
      text: liDesc,
      url: canonicalUrl,
      jobId,
      source: 'linkedin-dom',
    });
  }

  // 3. Greenhouse, Lever, Ashby & Generic Job Posting Selectors
  const titleSelectors = [
    '.app-title',
    '.posting-headline h2',
    '[data-qa="job-title"]',
    'h1[class*="job"]',
    'main h1',
    'article h1',
    'h1',
  ];
  let title = '';
  for (const sel of titleSelectors) {
    const el = document.querySelector(sel);
    if (el?.textContent?.trim()) {
      title = el.textContent.replace(/\s+/g, ' ').trim();
      break;
    }
  }

  const companySelectors = [
    '.company-name',
    '[data-company-name="true"]',
    '.posting-headline .sort-by-time',
    '[data-qa="company-name"]',
  ];
  let company = '';
  for (const sel of companySelectors) {
    const el = document.querySelector(sel);
    if (el?.textContent?.trim()) {
      company = el.textContent.replace(/\s+/g, ' ').trim();
      break;
    }
  }

  const descSelectors = [
    '#content.job-post',
    '#content',
    '[data-qa="job-description"]',
    '.posting-page .content',
    '[class*="ashby-job-posting-brief-description"]',
    '[class*="job-description"]',
    'article',
    'main',
  ];
  let descText = '';
  for (const sel of descSelectors) {
    const el = document.querySelector(sel);
    const extracted = extractCleanElementText(el);
    if (extracted.length >= 100) {
      descText = extracted;
      break;
    }
  }

  const ctx = extractPageContext();
  const finalText = descText || ctx.cleanedText;
  return buildJobContext({
    title,
    company,
    text: finalText,
    url: canonicalUrl,
    jobId,
    source: descText ? 'ats-dom' : 'generic-page',
  });
}
