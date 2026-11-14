import {
  NexusMessage,
  PageContext,
  InteractiveElement,
  BrowserActionIntent,
  ActionVerificationResult,
} from '../types/messages';

console.log('[Nexus AI] Content Script injected into:', window.location.href);

// DOM Sanitization & Context Extractor
function extractPageContext(): PageContext {
  const url = window.location.href;
  const domain = window.location.hostname;
  const title = document.title || 'Untitled Page';
  const timestamp = Date.now();

  // Extract selected text if user highlighted anything
  const selection = window.getSelection();
  const selectedText = selection ? selection.toString().trim() : '';

  // Extract headings for page structure
  const headings: Array<{ level: number; text: string }> = [];
  const headingElements = document.querySelectorAll('h1, h2, h3, h4');
  headingElements.forEach((el) => {
    const text = el.textContent?.trim();
    if (text) {
      const level = parseInt(el.tagName.replace('H', ''), 10) || 1;
      headings.push({ level, text: text.slice(0, 120) });
    }
  });

  // Extract clean text content (ignoring scripts, styles, noscript, etc.)
  const clone = document.body.cloneNode(true) as HTMLElement;
  const removeSelectors = ['script', 'style', 'noscript', 'iframe', 'svg', 'nav', 'footer'];
  removeSelectors.forEach((sel) => {
    clone.querySelectorAll(sel).forEach((node) => node.remove());
  });

  // Sanitize text
  const rawText = clone.innerText || clone.textContent || '';
  const cleanedText = rawText
    .replace(/\s+/g, ' ')
    .replace(/\n\s*\n/g, '\n')
    .trim()
    .slice(0, 25000); // Protect against enormous DOM payload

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
  const selector = 'button, a[href], input:not([type="hidden"]), select, textarea, [role="button"], [role="link"], [role="menuitem"]';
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

    // Security Gatekeeper: Never index or touch sensitive inputs (passwords, credit cards, SSNs, secrets)
    const inputType = (node.getAttribute('type') || '').toLowerCase();
    const sensitiveTokens = ['password', 'card', 'cvv', 'cvc', 'ssn', 'secret', 'token', 'passcode'];
    const nameAttr = (node.getAttribute('name') || '').toLowerCase();
    const autocompleteAttr = (node.getAttribute('autocomplete') || '').toLowerCase();
    const idAttr = (node.getAttribute('id') || '').toLowerCase();
    const ariaLabel = (node.getAttribute('aria-label') || '').toLowerCase();

    const isSensitive =
      inputType === 'password' ||
      sensitiveTokens.some(
        (t) =>
          autocompleteAttr.includes(t) ||
          nameAttr.includes(t) ||
          idAttr.includes(t) ||
          ariaLabel.includes(t)
      );

    if (isSensitive) {
      continue;
    }

    const nexusId = `nexus-el-${index++}`;
    node.setAttribute('data-nexus-id', nexusId);

    const tagName = node.tagName.toLowerCase();
    const role = node.getAttribute('role') || undefined;
    const text = (node.innerText || node.getAttribute('aria-label') || node.getAttribute('placeholder') || node.getAttribute('value') || '')
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, 80);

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
      type: inputType,
      role,
      text,
      selector: pathSelector,
      isInteractive: true,
      isVisible: true,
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
  if (el.id) return `#${el.id}`;
  const tagName = el.tagName.toLowerCase();
  const classes = Array.from(el.classList).slice(0, 2).map((c) => `.${c}`).join('');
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
        targetElement.scrollIntoView({ behavior: 'smooth', block: 'center' });
        await new Promise((r) => setTimeout(r, 200));

        // Highlight briefly for user visibility
        highlightElement(targetElement, true);
        await new Promise((r) => setTimeout(r, 150));

        // Dispatch synthetic events mimicking real user click
        targetElement.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true }));
        targetElement.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, cancelable: true }));
        targetElement.click();

        await new Promise((r) => setTimeout(r, 300));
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

        targetElement.scrollIntoView({ behavior: 'smooth', block: 'center' });
        targetElement.focus();

        const valueToType = action.inputValue || '';
        targetElement.value = valueToType;
        targetElement.dispatchEvent(new Event('input', { bubbles: true }));
        targetElement.dispatchEvent(new Event('change', { bubbles: true }));
        break;
      }

      case 'SCROLL': {
        const direction = (action.inputValue || 'down').toLowerCase();
        const distance = 400;
        if (direction === 'top') {
          window.scrollTo({ top: 0, behavior: 'smooth' });
        } else if (direction === 'bottom') {
          window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });
        } else if (direction === 'up') {
          window.scrollBy({ top: -distance, behavior: 'smooth' });
        } else {
          window.scrollBy({ top: distance, behavior: 'smooth' });
        }
        await new Promise((r) => setTimeout(r, 350));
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

      default:
        throw new Error(`Unsupported action type: ${action.actionType}`);
    }

    // Allow settling time for mutations
    await new Promise((r) => setTimeout(r, 300));
    observer.disconnect();

    const executionTimeMs = Math.round(performance.now() - startTime);
    return {
      actionId: action.actionId,
      actionType: action.actionType,
      success: true,
      executionTimeMs,
      domChanged,
      postActionUrl: window.location.href,
      verifiedStateChange: window.location.href !== initialUrl ? 'URL_CHANGED' : domChanged ? 'DOM_MUTATED' : 'STATE_STATIC',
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
      payload: { elements },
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

  return false;
});
