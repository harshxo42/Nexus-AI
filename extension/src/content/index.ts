import {
  NexusMessage,
  PageContext,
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
    'button, a[href], input:not([type="hidden"]), select, textarea, [role="button"], [role="link"], [role="combobox"], [role="menuitem"], [role="checkbox"], [role="radio"]';
  const nodes = Array.from(document.querySelectorAll(selector)) as HTMLElement[];

  let index = 0;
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
    if (!nexusId) {
      nexusId = `nexus-el-${index++}`;
      node.setAttribute('data-nexus-id', nexusId);
    } else {
      index++;
    }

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
    targetElement = document.querySelector(`[data-nexus-id="${action.targetNexusId}"]`) as HTMLElement;
  }
  if (!targetElement && action.targetSelector) {
    targetElement = document.querySelector(action.targetSelector) as HTMLElement;
  }

  let domChanged = false;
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

        // Highlight briefly for user visibility
        highlightElement(targetElement, true);
        await new Promise((r) => setTimeout(r, 150));

        // Dispatch synthetic events mimicking real user click
        targetElement.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true }));
        targetElement.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, cancelable: true }));
        targetElement.click();

        await new Promise((r) => setTimeout(r, 250));
        highlightElement(targetElement, false);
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
        domChanged = true;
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
        if (!matched && targetElement.options.length > 0) {
          targetElement.value = valueToSelect;
        }

        targetElement.dispatchEvent(new Event('input', { bubbles: true }));
        targetElement.dispatchEvent(new Event('change', { bubbles: true }));
        domChanged = true;
        break;
      }

      case 'SCROLL': {
        const direction = (action.inputValue || 'down').toLowerCase();
        const distance = 400;
        if (targetElement) {
          targetElement.scrollIntoView({ behavior: 'smooth', block: 'center' });
        } else if (direction === 'top') {
          window.scrollTo({ top: 0, behavior: 'smooth' });
        } else if (direction === 'bottom') {
          window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });
        } else if (direction === 'up') {
          window.scrollBy({ top: -distance, behavior: 'smooth' });
        } else {
          window.scrollBy({ top: distance, behavior: 'smooth' });
        }
        await new Promise((r) => setTimeout(r, 250));
        domChanged = true;
        break;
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
        domChanged = true;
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
      window.location.href !== initialUrl
        ? 'URL_CHANGED'
        : domChanged
        ? 'DOM_MUTATED'
        : 'STATE_STATIC';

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
      payload: { elements, url: window.location.href, title: document.title },
    });
    return true;
  }

  if (message.type === 'EXECUTE_BROWSER_ACTION') {
    executeAction(message.payload).then((result) => {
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

function extractJobPostingFromDom(): { title: string; company: string; location?: string; text: string; url: string } {
  // 1. Check for Schema.org JobPosting JSON-LD
  const jsonLdScripts = document.querySelectorAll('script[type="application/ld+json"]');
  for (const script of Array.from(jsonLdScripts)) {
    try {
      const data = JSON.parse(script.textContent || '{}');
      const item = data['@type'] === 'JobPosting' ? data : (Array.isArray(data['@graph']) ? data['@graph'].find((g: any) => g['@type'] === 'JobPosting') : null);
      if (item) {
        const title = item.title || document.title;
        const company = typeof item.hiringOrganization === 'string' ? item.hiringOrganization : (item.hiringOrganization?.name || window.location.hostname);
        const descDiv = document.createElement('div');
        descDiv.innerHTML = item.description || '';
        const descText = descDiv.textContent || descDiv.innerText || '';
        return {
          title,
          company,
          location: item.jobLocation?.address?.addressLocality || undefined,
          text: descText.trim() || extractPageContext().cleanedText,
          url: window.location.href,
        };
      }
    } catch (_) {}
  }

  // 2. DOM Selectors for major platforms
  const titleSelectors = [
    '.job-details-jobs-unified-top-card__job-title',
    '.jobsearch-JobInfoHeader-title',
    '.app-title',
    '.posting-headline h2',
    'h1',
  ];
  let title = '';
  for (const sel of titleSelectors) {
    const el = document.querySelector(sel);
    if (el?.textContent?.trim()) {
      title = el.textContent.trim();
      break;
    }
  }

  const companySelectors = [
    '.job-details-jobs-unified-top-card__company-name',
    '[data-company-name="true"]',
    '.company-name',
    '.posting-headline .sort-by-time',
  ];
  let company = '';
  for (const sel of companySelectors) {
    const el = document.querySelector(sel);
    if (el?.textContent?.trim()) {
      company = el.textContent.trim();
      break;
    }
  }

  const ctx = extractPageContext();
  return {
    title: title || ctx.title,
    company: company || ctx.domain,
    text: ctx.cleanedText,
    url: window.location.href,
  };
}
