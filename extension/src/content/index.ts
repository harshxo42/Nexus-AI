import {
  NexusMessage,
  PageContext,
  JobContext,
  JobMetadataConflict,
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

  const getControlLabel = (el: HTMLElement): string =>
    (
      el.getAttribute('aria-label') ||
      el.getAttribute('title') ||
      el.getAttribute('placeholder') ||
      el.innerText ||
      el.getAttribute('value') ||
      ''
    )
      .replace(/\s+/g, ' ')
      .trim();

  const hasNavigationTabSemantics = (el: HTMLElement): boolean => {
    const cls = typeof el.className === 'string' ? el.className : '';
    return (
      el.getAttribute('role') === 'tab' ||
      el.hasAttribute('aria-selected') ||
      el.hasAttribute('aria-controls') ||
      el.hasAttribute('data-layout-path') ||
      /(?:^|[\s_-])tab(?:[\s_-]|$)|tab_button/i.test(cls)
    );
  };

  const isCustomCandidate = (node: HTMLElement): boolean => {
    if (standardSet.has(node)) return false;
    if (node.closest(selector)) return false;

    if (node.closest(
      '[hidden], [inert], [aria-hidden="true"], [aria-disabled="true"]'
    )) return false;

    if (node.querySelector(
      'input, textarea, select, [contenteditable="true"]'
    )) return false;

    // Exclude containers wrapping multiple standard interactive controls
    if (node.querySelectorAll(selector).length >= 2) return false;

    const rect = node.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return false;

    const style = window.getComputedStyle(node);
    if (
      style.display === 'none' ||
      style.visibility === 'hidden' ||
      parseFloat(style.opacity || '1') <= 0.05
    ) {
      return false;
    }

    const explicitInteraction =
      node.hasAttribute('onclick') ||
      node.tabIndex >= 0 ||
      node.tagName === 'SUMMARY' ||
      node.isContentEditable;

    const pointerInteraction = style.cursor === 'pointer';
    if (!explicitInteraction && !pointerInteraction) return false;

    // Reject large layout wrappers so arbitrary containers are never indexed,
    // while allowing single-line block clickable controls (height <= 90)
    if (rect.height > 180 || (rect.width > 700 && rect.height > 90)) {
      if (node.tagName !== 'SUMMARY' && !node.isContentEditable) return false;
    }

    const label = getControlLabel(node);
    if (!label || label.length > 100) return false;

    // Reject bar/list containers that wrap 2+ distinct clickable descendant controls
    const childControls = Array.from(
      node.querySelectorAll<HTMLElement>(
        '[onclick], [tabindex], [data-layout-path], [role="tab"], [style*="cursor"], div, span, li'
      )
    ).filter((child) => {
      if (child === node) return false;
      const cRect = child.getBoundingClientRect();
      if (cRect.width <= 0 || cRect.height <= 0 || cRect.width > 450 || cRect.height > 140) {
        return false;
      }
      const cStyle = window.getComputedStyle(child);
      const cInteractive =
        child.hasAttribute('onclick') ||
        child.tabIndex >= 0 ||
        hasNavigationTabSemantics(child) ||
        cStyle.cursor === 'pointer';
      if (!cInteractive) return false;
      const cLabel = getControlLabel(child);
      return Boolean(cLabel && cLabel.length <= 80 && cLabel !== label);
    });

    if (childControls.length >= 2) return false;

    // If an unstyled wrapper wraps a single semantic child with the same label, prefer the semantic child
    if (
      !explicitInteraction &&
      !hasNavigationTabSemantics(node) &&
      node.children.length === 1
    ) {
      const onlyChild = node.children[0] as HTMLElement;
      if (hasNavigationTabSemantics(onlyChild) || onlyChild.hasAttribute('onclick') || onlyChild.tabIndex >= 0) {
        return false;
      }
    }

    return true;
  };

  const rawCustomNodes = Array.from(
    document.querySelectorAll<HTMLElement>(
      'div, span, li, summary, [tabindex], [onclick], [contenteditable="true"], [data-layout-path]'
    )
  ).filter(isCustomCandidate);

  // Top-down deduplication: keep outermost accepted custom control and skip its descendants
  const customNodes: HTMLElement[] = [];
  const acceptedCustomSet = new Set<HTMLElement>();
  for (const node of rawCustomNodes) {
    let hasAcceptedAncestor = false;
    let parent = node.parentElement;
    while (parent) {
      if (acceptedCustomSet.has(parent) || standardSet.has(parent)) {
        hasAcceptedAncestor = true;
        break;
      }
      parent = parent.parentElement;
    }
    if (hasAcceptedAncestor) continue;
    acceptedCustomSet.add(node);
    customNodes.push(node);
  }

  const nodes = [...standardNodes, ...customNodes];

  // Track repetitive labels (e.g., many discussion Reply/Upvote buttons) so they don't crowd out primary nav
  const labelOccurrences = new Map<string, number>();

  // Prefer visible, named navigation & primary controls before applying the 75-element catalog limit.
  const score = (node: HTMLElement): number => {
    const rect = node.getBoundingClientRect();
    const inViewport =
      rect.bottom > 0 && rect.right > 0 &&
      rect.top < window.innerHeight &&
      rect.left < window.innerWidth;

    const label = getControlLabel(node);
    const normLabel = label.toLowerCase();
    const seenCount = (labelOccurrences.get(normLabel) || 0) + 1;
    if (normLabel) labelOccurrences.set(normLabel, seenCount);

    let priority = inViewport ? 40 : 0;
    if (label) priority += 20;
    if (label.length > 0 && label.length <= 40) priority += 10;
    if (!standardSet.has(node)) priority += 10;
    if (hasNavigationTabSemantics(node)) priority += 35;
    if (node.closest('nav, header, [role="tablist"], [role="navigation"], [role="toolbar"]')) {
      priority += 15;
    }
    if (node.matches('input, textarea, select')) priority += 10;
    if (normLabel && seenCount > 2) priority -= 30;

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

function isNavigationTabElement(el: HTMLElement): boolean {
  const cls = typeof el.className === 'string' ? el.className : '';
  return (
    el.getAttribute('role') === 'tab' ||
    el.hasAttribute('aria-selected') ||
    el.hasAttribute('aria-controls') ||
    el.hasAttribute('data-layout-path') ||
    /(?:^|[\s_-])tab(?:[\s_-]|$)|tab_button/i.test(cls)
  );
}

function isTabSelected(el: HTMLElement): boolean {
  if (el.getAttribute('aria-selected') === 'true') return true;
  const cls = typeof el.className === 'string' ? el.className : '';
  if (/(?:^|[\s_-])(?:selected|active)(?:[\s_-]|$)|--selected/i.test(cls) && !/--unselected/i.test(cls)) {
    return true;
  }
  return false;
}

function dispatchSinglePointerClick(el: HTMLElement, isNativeControl: boolean, checkStateChanged: () => boolean): void {
  const rect = el.getBoundingClientRect();
  const clientX = Math.round(rect.left + rect.width / 2);
  const clientY = Math.round(rect.top + rect.height / 2);

  const pointerSupported = typeof PointerEvent !== 'undefined';
  const baseMouseInit: MouseEventInit = {
    bubbles: true,
    cancelable: true,
    composed: true,
    view: window,
    clientX,
    clientY,
    button: 0,
  };

  if (pointerSupported) {
    el.dispatchEvent(
      new PointerEvent('pointerdown', {
        ...baseMouseInit,
        buttons: 1,
        pointerId: 1,
        pointerType: 'mouse',
        isPrimary: true,
      })
    );
  }
  el.dispatchEvent(new MouseEvent('mousedown', { ...baseMouseInit, buttons: 1 }));

  if (pointerSupported) {
    el.dispatchEvent(
      new PointerEvent('pointerup', {
        ...baseMouseInit,
        buttons: 0,
        pointerId: 1,
        pointerType: 'mouse',
        isPrimary: true,
      })
    );
  }
  el.dispatchEvent(new MouseEvent('mouseup', { ...baseMouseInit, buttons: 0 }));

  // Native controls (<button>, <a href>, <input>, <summary>) require .click() for default browser behavior.
  // Custom non-native controls skip .click() if mousedown/pointerdown already produced a state change,
  // preventing duplicate logical activation.
  if (isNativeControl || !checkStateChanged()) {
    el.click();
  }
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

        const isPanelHidden = (el: HTMLElement): boolean => {
          const panelStyle = window.getComputedStyle(el);
          return (
            el.hasAttribute('hidden') ||
            el.getAttribute('aria-hidden') === 'true' ||
            panelStyle.display === 'none' ||
            panelStyle.visibility === 'hidden'
          );
        };

        const isTabTarget = isNavigationTabElement(targetElement);
        const wasSelected = isTabTarget ? isTabSelected(targetElement) : false;
        const controlsId = isTabTarget ? targetElement.getAttribute('aria-controls') : null;
        const initialPanelEl = controlsId ? document.getElementById(controlsId) : null;
        const wasPanelHidden = initialPanelEl ? isPanelHidden(initialPanelEl) : false;

        const isNativeControl = targetElement.matches(
          'button, a[href], input, select, textarea, summary, label'
        );

        const isTargetSelectedTransition = (): boolean =>
          !wasSelected && Boolean(targetElement && targetElement.isConnected && isTabSelected(targetElement));

        const isAssociatedPanelActivated = (): boolean => {
          if (!controlsId || !wasPanelHidden) return false;
          const currentPanel = document.getElementById(controlsId);
          return Boolean(currentPanel && currentPanel.isConnected && !isPanelHidden(currentPanel));
        };

        const hasTabOutcome = (): boolean =>
          window.location.href !== initialUrl || isTargetSelectedTransition() || isAssociatedPanelActivated();

        dispatchSinglePointerClick(
          targetElement,
          isNativeControl,
          () => window.location.href !== initialUrl || (isTabTarget && (isTargetSelectedTransition() || isAssociatedPanelActivated()))
        );

        if (isTabTarget) {
          // Poll boundedly (up to 800ms) for delayed React/FlexLayout state updates
          const waitEnd = performance.now() + 800;
          while (performance.now() < waitEnd) {
            if (hasTabOutcome()) break;
            await new Promise((r) => setTimeout(r, 50));
          }

          if (window.location.href !== initialUrl) {
            outcomeEvidence = 'URL_CHANGED';
          } else if (isTargetSelectedTransition()) {
            outcomeEvidence = 'TAB_SELECTED';
          } else if (isAssociatedPanelActivated()) {
            outcomeEvidence = 'TAB_PANEL_ACTIVATED';
          } else {
            throw new Error('No observable tab navigation outcome was confirmed.');
          }
        } else {
          await new Promise((r) => setTimeout(r, 250));
        }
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
      }).catch(() => { });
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
      const { url: canonicalUrl, jobId } = canonicalizeJobUrl(window.location.href);
      sendResponse({
        type: 'EXTRACT_JOB_DETAILS_RESULT',
        requestId: message.requestId,
        payload: buildJobContext({
          title: '',
          company: '',
          url: canonicalUrl,
          jobId,
          text: '',
          source: window.location.hostname.toLowerCase().includes('linkedin.com') ? 'linkedin-dom' : 'generic-page',
          forceIncomplete: true,
          extractionWarnings: [
            err instanceof Error ? `Extraction error: ${err.message}` : 'Structured job extraction failed.',
          ],
        }),
      });
    }
    return true;
  }

  return false;
});

const LINKEDIN_JOB_NOISE_LINE_PATTERNS: RegExp[] = [
  /^(apply|easy apply|save|saved|share|show more|show less|follow|following|report this job|learn more|reactivate premium|try premium.*|unlock .*premium.*)$/i,
  /^(see who .+ has hired for this role|people you can reach out to|meet the hiring team|how you match|hiring insights|about the company|more jobs for you|people also viewed|similar jobs)$/i,
  /^over \d+\s+applicants?$/i,
  /^\d+\s+(?:applicants?|people clicked apply)$/i,
  /^[\d,.]+\s+followers?$/i,
  /^promoted by hirer/i,
  /^responses managed off linkedin/i,
  /^chart$/i,
  /^loading\.\.\.$/i,
  /^matches your job preferences/i,
];

const BLOCK_TAGS = new Set([
  'ADDRESS', 'ARTICLE', 'ASIDE', 'BLOCKQUOTE', 'DD', 'DIV', 'DL', 'DT',
  'FIELDSET', 'FIGCAPTION', 'FIGURE', 'FOOTER', 'FORM', 'H1', 'H2', 'H3',
  'H4', 'H5', 'H6', 'HEADER', 'HR', 'LI', 'MAIN', 'NAV', 'OL', 'P', 'PRE',
  'SECTION', 'TABLE', 'TBODY', 'TD', 'TFOOT', 'TH', 'THEAD', 'TR', 'UL',
]);

function normalizeWorkplaceValue(raw?: string): string | undefined {
  if (!raw) return undefined;
  const lower = raw.toLowerCase();
  if (/\bon[\s-]?site\b/.test(lower)) return 'On-site';
  if (/\bhybrid\b/.test(lower)) return 'Hybrid';
  if (/\bremote\b/.test(lower) || lower === 'telecommute') return 'Remote';
  return raw.trim() || undefined;
}

function extractDescriptionWorkplaceType(text: string): string | undefined {
  if (!text) return undefined;
  const labeled = text.match(
    /(?:workplace(?:\s+type)?|work\s*mode|location\s*type|arrangement)\s*[:\-–]\s*(on[\s-]?site|hybrid|remote)\b/i
  );
  if (labeled?.[1]) return normalizeWorkplaceValue(labeled[1]);

  const remoteMatch = text.match(/\b(remote(?:\s+work|\s+position|\s+role|\s+friendly|\s+option)?|work\s+from\s+home)\b/i);
  const onsiteMatch = text.match(/\b(on[\s-]?site(?:\s+only|\s+role|\s+position)?|in[\s-]?office)\b/i);
  const hybridMatch = text.match(/\b(hybrid(?:\s+work|\s+model|\s+role)?)\b/i);

  if (remoteMatch && !onsiteMatch && !hybridMatch) return 'Remote';
  if (onsiteMatch && !remoteMatch && !hybridMatch) return 'On-site';
  if (hybridMatch && !remoteMatch && !onsiteMatch) return 'Hybrid';
  if (remoteMatch) return 'Remote';
  return undefined;
}

function extractExperienceRequirements(text: string): string | undefined {
  if (!text) return undefined;
  const fresherRange = text.match(
    /(?:\b\d+\s*[-–—to]+\s*\d+\s*years?(?:\s+of)?(?:\s+relevant)?\s+experience(?:\s*\([^)]*fresher[^)]*\))?|\b\d+\+?\s*years?\s*\([^)]*fresher[^)]*\)|\bfreshers?\s+welcome\b)/i
  );
  if (fresherRange?.[0]) return fresherRange[0].replace(/\s+/g, ' ').trim();
  const years = text.match(/\b(\d+\+?\s*years?(?:\s+of)?(?:\s+relevant)?\s+experience)\b/i);
  return years?.[1]?.replace(/\s+/g, ' ').trim();
}

function extractEducationRequirements(text: string): string | undefined {
  if (!text) return undefined;
  const match = text.match(
    /\b((?:bachelor'?s?|master'?s?|ph\.?d|b\.?tech|m\.?tech|b\.?s\.?|m\.?s\.?|b\.?e\.?|degree)(?:\s+(?:or\s+(?:equivalent|master'?s?)|in\s+[a-z\s,&/]+))?)\b/i
  );
  return match?.[1]?.replace(/\s+/g, ' ').trim().slice(0, 120);
}

const KNOWN_SKILL_TOKENS = [
  'Python', 'FastAPI', 'Django', 'Flask', 'PostgreSQL', 'MySQL', 'MongoDB', 'Redis',
  'Docker', 'Kubernetes', 'AWS', 'GCP', 'Azure', 'TypeScript', 'JavaScript', 'React',
  'Node.js', 'SQL', 'REST API', 'GraphQL', 'Git', 'Linux', 'CI/CD', 'Celery',
  'Pandas', 'NumPy', 'PyTorch', 'TensorFlow', 'LangChain', 'Machine Learning',
];

function extractJobSkills(text: string): { requiredSkills: string[]; preferredSkills: string[] } {
  if (!text) return { requiredSkills: [], preferredSkills: [] };
  const lines = text.split(/\n+/);
  const reqLines: string[] = [];
  const prefLines: string[] = [];
  let mode: 'req' | 'pref' = 'req';

  for (const line of lines) {
    const low = line.toLowerCase();
    if (/\b(preferred|nice to have|bonus|desired skills|good to have)\b/.test(low)) {
      mode = 'pref';
      continue;
    }
    if (/\b(requirements|qualifications|must have|what you need|skills|responsibilities)\b/.test(low)) {
      mode = 'req';
      continue;
    }
    if (mode === 'pref') prefLines.push(line);
    else reqLines.push(line);
  }

  const findSkills = (chunk: string): string[] => {
    const found: string[] = [];
    for (const skill of KNOWN_SKILL_TOKENS) {
      const escaped = skill.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      const re = new RegExp(`(?:^|[^a-z0-9])${escaped}(?:$|[^a-z0-9])`, 'i');
      if (re.test(chunk)) found.push(skill);
    }
    return found;
  };

  const requiredSkills = findSkills(reqLines.join('\n'));
  const preferredSkills = findSkills(prefLines.join('\n')).filter((s) => !requiredSkills.includes(s));
  return { requiredSkills, preferredSkills };
}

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
  const rawLines = rawText
    .split(/\n+/)
    .map((line) => line.replace(/[ \t]+/g, ' ').trim())
    .filter((line) => {
      if (!line) return false;
      if (LINKEDIN_JOB_NOISE_LINE_PATTERNS.some((re) => re.test(line))) {
        return false;
      }
      return true;
    });

  // Stop before trailing "About the company" / "Similar jobs" / "More jobs for you" sections if present
  const cutoffIdx = rawLines.findIndex((line) =>
    /^(about the company|similar jobs|more jobs for you|people also viewed)$/i.test(line)
  );
  const boundedLines = cutoffIdx > 0 ? rawLines.slice(0, cutoffIdx) : rawLines;

  // Deduplicate immediate repeated consecutive lines and separate concatenated "About the Job" heading
  const expandedLines: string[] = [];
  for (const line of boundedLines) {
    const splitAbout = line.replace(/^(About\s+the\s+job)(?=[A-Z])/i, '$1\n\n');
    for (const part of splitAbout.split(/\n+/)) {
      const p = part.trim();
      if (p) expandedLines.push(p);
    }
  }
  const deduped: string[] = [];
  for (const line of expandedLines) {
    if (deduped[deduped.length - 1] !== line) {
      deduped.push(line);
    }
  }
  return deduped.join('\n\n').trim();
}

function isInvalidJobTitleCandidate(rawTitle: string, knownLocation?: string, knownCompany?: string): boolean {
  const txt = rawTitle.replace(/\s+/g, ' ').trim();
  if (!txt || txt.length < 2 || txt.length > 140) return true;
  if (/^(on[\s-]?site|hybrid|remote)$/i.test(txt)) return true;
  if (/^(full[\s-]?time|part[\s-]?time|contract|internship|temporary|freelance|volunteer)$/i.test(txt)) return true;
  // Reject UI controls, action labels, pagination/expanders, and LinkedIn section headings
  if (
    /^(about\s+the\s+job|about\s+the\s+company|matches\s+your\s+job\s+preferences|people\s+you\s+can\s+reach\s+out\s+to|meet\s+the\s+hiring\s+team|how\s+you\s+match|hiring\s+insights|similar\s+jobs|more\s+jobs\s+for\s+you|people\s+also\s+viewed|apply|easy\s+apply|save|saved|share|show\s+all|show\s+more|show\s+less|show\s+fewer|see\s+all|see\s+more|see\s+less|view\s+all|view\s+more|read\s+more|learn\s+more|back|next|previous|close|dismiss|cancel|submit|sign\s+in|join\s+now|follow|following|connect|message|report|promoted|sponsored|jobs|linkedin|linkedin\s+jobs)$/i.test(
      txt
    )
  ) {
    return true;
  }
  if (/^(?:show|see|view|hide|expand|collapse|load)\s+(?:all|more|less|fewer|details)\b/i.test(txt)) {
    return true;
  }
  if (/\b(\d+\s+applicants?|over\s+\d+\s+applicants?|clicked\s+apply|reposted|actively\s+reviewing|be\s+an\s+early\s+applicant|connections?\s+work\s+here|alumni\s+work\s+here)\b/i.test(txt)) {
    return true;
  }
  if (/^\d+\s+(?:second|minute|hour|day|week|month)s?\s+ago$/i.test(txt)) {
    return true;
  }
  if (knownLocation && txt.toLowerCase() === knownLocation.toLowerCase()) {
    return true;
  }
  if (knownCompany && txt.toLowerCase() === knownCompany.toLowerCase()) {
    return true;
  }
  return false;
}

function isUiControlElement(el: Element): boolean {
  if (el.tagName === 'BUTTON') return true;
  const role = (el.getAttribute('role') || '').toLowerCase();
  if (role === 'button' || role === 'tab' || role === 'menuitem') return true;
  if (el.hasAttribute('aria-expanded')) return true;
  if (el.closest('button, [role="button"], [role="navigation"], [role="tablist"], nav, aside, .artdeco-button')) {
    return true;
  }
  return false;
}

function buildJobContext(partial: {
  title: string;
  company: string;
  location?: string;
  employmentType?: string;
  workplaceType?: string;
  headerWorkplaceType?: string;
  descriptionWorkplaceType?: string;
  url: string;
  jobId?: string;
  text: string;
  source: JobContext['source'];
  extractionWarnings?: string[];
  forceIncomplete?: boolean;
  ambiguousTitle?: boolean;
}): JobContext {
  const rawCleanTitle = partial.title
    .replace(/\s*\|\s*LinkedIn.*$/i, '')
    .replace(/\s*with verification$/i, '')
    .replace(/\s+/g, ' ')
    .trim();
  const titleInvalid = isInvalidJobTitleCandidate(rawCleanTitle, partial.location);
  const cleanTitle = titleInvalid ? '' : rawCleanTitle;
  const cleanCompany = partial.company.replace(/\s+/g, ' ').trim();
  const cleanText = partial.text.trim();

  const headerWp = normalizeWorkplaceValue(partial.headerWorkplaceType || partial.workplaceType);
  const descWp = normalizeWorkplaceValue(
    partial.descriptionWorkplaceType || extractDescriptionWorkplaceType(cleanText)
  );

  const metadataConflicts: JobMetadataConflict[] = [];
  if (headerWp && descWp && headerWp.toLowerCase() !== descWp.toLowerCase()) {
    metadataConflicts.push({
      field: 'workplaceType',
      headerValue: headerWp,
      descriptionValue: descWp,
      message: `Header says ${headerWp}, while job description says ${descWp}.`,
    });
  }

  const effectiveWorkplace =
    metadataConflicts.length > 0
      ? `${headerWp} (Header) / ${descWp} (Description)`
      : headerWp || descWp;

  const missingFields: string[] = [];
  if (!cleanTitle) missingFields.push('title');
  if (!cleanCompany) missingFields.push('company');
  if (cleanText.length < 100) missingFields.push('text');

  const isComplete = !partial.forceIncomplete && missingFields.length === 0 && partial.source !== 'generic-page';

  const presentCore = 3 - missingFields.length;
  const confidence: JobContext['confidence'] =
    partial.source === 'generic-page' || partial.forceIncomplete || titleInvalid
      ? 'low'
      : partial.ambiguousTitle
      ? 'medium'
      : presentCore === 3 && cleanText.length >= 180
        ? 'high'
        : presentCore >= 2
          ? 'medium'
          : 'low';

  const { requiredSkills, preferredSkills } = extractJobSkills(cleanText);
  const warnings = [...(partial.extractionWarnings || [])];
  for (const conflict of metadataConflicts) {
    warnings.push(conflict.message);
  }

  return {
    title: cleanTitle,
    company: cleanCompany,
    location: partial.location?.trim() || undefined,
    employmentType: partial.employmentType?.trim() || undefined,
    workplaceType: effectiveWorkplace,
    headerWorkplaceType: headerWp,
    descriptionWorkplaceType: descWp,
    url: partial.url,
    canonicalUrl: partial.url,
    jobId: partial.jobId,
    text: cleanText,
    experienceRequirements: extractExperienceRequirements(cleanText),
    educationRequirements: extractEducationRequirements(cleanText),
    requiredSkills: requiredSkills.length > 0 ? requiredSkills : undefined,
    preferredSkills: preferredSkills.length > 0 ? preferredSkills : undefined,
    metadataConflicts: metadataConflicts.length > 0 ? metadataConflicts : undefined,
    extractionWarnings: warnings.length > 0 ? warnings : undefined,
    source: partial.source,
    confidence,
    missingFields,
    extractedAt: Date.now(),
    isComplete,
  };
}

function serializeDomWithWhitespace(node: Node, out: string[]): void {
  if (node.nodeType === Node.TEXT_NODE) {
    const raw = (node.textContent || '').replace(/[ \t\r\n]+/g, ' ');
    const trimmed = raw.trim();
    if (!trimmed) return;
    const prev = out[out.length - 1] || '';
    if (prev && !prev.endsWith('\n') && !prev.endsWith(' ') && !/^[.,;:!?)\]]/.test(trimmed)) {
      out.push(' ');
    }
    out.push(trimmed);
    return;
  }

  if (node.nodeType !== Node.ELEMENT_NODE) return;
  const el = node as HTMLElement;
  const tag = el.tagName;
  if (tag === 'BR') {
    out.push('\n');
    return;
  }

  const isBlock = BLOCK_TAGS.has(tag);
  const isHeading = /^H[1-6]$/.test(tag);
  const isListItem = tag === 'LI';

  if (isBlock && out.length > 0 && !out[out.length - 1].endsWith('\n')) {
    out.push(isHeading ? '\n\n' : '\n');
  }
  if (isListItem) {
    out.push('- ');
  }

  for (const child of Array.from(el.childNodes)) {
    serializeDomWithWhitespace(child, out);
  }

  if (isBlock && out.length > 0 && !out[out.length - 1].endsWith('\n')) {
    out.push(isHeading ? '\n\n' : '\n');
  }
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
        'template',
        'button',
        'nav',
        'footer',
        'aside',
        'header',
        'svg',
        'canvas',
        'figure',
        'picture',
        'iframe',
        '[role="navigation"]',
        '[role="banner"]',
        '[role="complementary"]',
        '[role="dialog"]',
        '[aria-hidden="true"]',
        '.visually-hidden',
        '.sr-only',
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
        '[data-view-name*="similar-jobs" i]',
        '[data-view-name*="upsell" i]',
        '[data-view-name*="search-results" i]',
        '[data-view-name*="company-about" i]',
        '[data-view-name*="messaging" i]',
        '[aria-label*="messaging" i]',
        '[aria-label*="premium" i]',
      ].join(', ')
    )
    .forEach((n) => n.remove());

  const parts: string[] = [];
  serializeDomWithWhitespace(clone, parts);
  return cleanJobDescriptionLines(parts.join(''));
}

function extractTextWithSpaces(el: Element | null): string {
  if (!el) return '';
  const parts: string[] = [];
  serializeDomWithWhitespace(el, parts);
  return parts.join('').replace(/\s+/g, ' ').trim();
}

function parseTitleAndCompanyFromDocumentTitle(docTitle: string): { title: string; company: string } {
  const cleaned = docTitle.replace(/\s*\|\s*LinkedIn.*$/i, '').trim();
  if (!cleaned || /^linkedin$/i.test(cleaned) || /\bjobs\b$/i.test(cleaned)) {
    return { title: '', company: '' };
  }
  const atMatch = cleaned.match(/^(.+?)\s+(?:at|@)\s+(.+)$/i);
  if (atMatch) {
    return { title: atMatch[1].trim(), company: atMatch[2].trim() };
  }
  const dashParts = cleaned.split(/\s+[|\-–—]\s+/).map((p) => p.trim()).filter(Boolean);
  if (dashParts.length >= 2) {
    return { title: dashParts[0], company: dashParts[1] };
  }
  return { title: cleaned, company: '' };
}

function findLinkedInDetailsRoot(): Element | null {
  const explicitSelectors = [
    '.jobs-search__job-details--wrapper',
    '.scaffold-layout__detail',
    '.job-view-layout',
    '[data-view-name="job-detail-page"]',
    '[data-job-details]',
  ];
  for (const sel of explicitSelectors) {
    const el = document.querySelector(sel);
    if (el && !el.querySelector('.jobs-search-results-list')) {
      return el;
    }
  }

  // Structural fallback: locate the job description container and walk up to the detail pane
  // without ever enclosing the left search-results list.
  const descAnchor =
    document.querySelector('#job-details') ||
    document.querySelector('[class*="jobs-description"]') ||
    document.querySelector('[data-testid="expandable-text-box"]');
  if (descAnchor) {
    let curr: Element | null = descAnchor.parentElement;
    let best: Element = descAnchor;
    while (curr && curr !== document.body && curr !== document.documentElement) {
      if (curr.querySelector('.jobs-search-results-list') || curr.querySelector('.scaffold-layout__list')) {
        break;
      }
      best = curr;
      if (curr.tagName === 'MAIN' || curr.getAttribute('role') === 'main') {
        break;
      }
      curr = curr.parentElement;
    }
    return best;
  }

  const mainEl = document.querySelector('main');
  if (mainEl && !mainEl.querySelector('.jobs-search-results-list') && !mainEl.querySelector('.scaffold-layout__list')) {
    return mainEl;
  }
  return null;
}

function isJsonLdConsistentWithPage(item: any, canonicalJobId?: string, detailsRoot?: Element | null): boolean {
  if (canonicalJobId) {
    const itemUrl = String(item?.url || item?.identifier?.value || '');
    const idMatch = itemUrl.match(/(\d{6,})/);
    if (idMatch && idMatch[1] !== canonicalJobId) {
      return false;
    }
  }
  if (detailsRoot && item?.title) {
    const visibleHeading = detailsRoot.querySelector('h1, .job-details-jobs-unified-top-card__job-title, .jobs-unified-top-card__job-title');
    const visibleTitle = extractTextWithSpaces(visibleHeading).toLowerCase();
    const jsonTitle = String(item.title).replace(/\s+/g, ' ').trim().toLowerCase();
    if (visibleTitle && jsonTitle && !visibleTitle.includes(jsonTitle) && !jsonTitle.includes(visibleTitle)) {
      return false;
    }
  }
  return true;
}

function extractJobPostingFromDom(): JobContext {
  const host = window.location.hostname.toLowerCase();
  const { url: canonicalUrl, jobId } = canonicalizeJobUrl(window.location.href);
  const liDetailsRoot = host.includes('linkedin.com') ? findLinkedInDetailsRoot() : null;

  // 1. Check for Schema.org JobPosting JSON-LD (preferred structured data when consistent with selected job)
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
      if (item && item.description && isJsonLdConsistentWithPage(item, jobId, liDetailsRoot)) {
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
            headerWorkplaceType: item.jobLocationType === 'TELECOMMUTE' ? 'Remote' : undefined,
            text: descText,
            url: canonicalUrl,
            jobId,
            source: 'json-ld',
          });
        }
      }
    } catch (_) { }
  }

  // 2. LinkedIn targeted adapter (supports /jobs/view/, /jobs/search-results/, /jobs/search/, /jobs/collections/)
  if (host.includes('linkedin.com')) {
    if (!liDetailsRoot) {
      return buildJobContext({
        title: '',
        company: '',
        text: '',
        url: canonicalUrl,
        jobId,
        source: 'linkedin-dom',
        forceIncomplete: true,
        extractionWarnings: ['Selected LinkedIn job details container was not found on this page.'],
      });
    }

    // Locate description container first so header metadata & title extraction stay strictly scoped above it
    const liDescSelectors = [
      '#job-details',
      '.jobs-description__content .jobs-box__html-content',
      '.jobs-description__content',
      '.jobs-description-content__text',
      '.jobs-box__html-content',
      '.show-more-less-html__markup',
      '[data-testid="expandable-text-box"]',
      'article',
    ];
    let liDescEl: Element | null = null;
    let liDesc = '';
    for (const sel of liDescSelectors) {
      const el = liDetailsRoot.querySelector(sel);
      const extracted = extractCleanElementText(el);
      if (extracted.length >= 60) {
        liDescEl = el;
        liDesc = extracted;
        break;
      }
    }

    // Extract location first so title validation can reject location strings
    const topMetaEl =
      liDetailsRoot.querySelector('.job-details-jobs-unified-top-card__primary-description-container') ||
      liDetailsRoot.querySelector('.jobs-unified-top-card__bullet') ||
      liDetailsRoot.querySelector('.topcard__flavor--bullet');
    const rawTopMeta = extractTextWithSpaces(topMetaEl);
    const metaSegments = rawTopMeta.split('·').map((s) => s.trim()).filter(Boolean);
    const liLocation = metaSegments.find(
      (seg) =>
        seg.length >= 2 &&
        !/\b(applicant|ago|reposted|clicked apply)\b/i.test(seg) &&
        !/^(on[\s-]?site|hybrid|remote|full[\s-]?time|part[\s-]?time|contract|internship|temporary)$/i.test(seg)
    )?.slice(0, 120);

    const isInsideExcludedOrDesc = (el: Element): boolean => {
      if (liDescEl && (liDescEl === el || liDescEl.contains(el))) return true;
      return Boolean(
        el.closest(
          '#job-details, [class*="jobs-description"], .jobs-similar-jobs, .jobs-company__box, .jobs-search-results-list, [data-view-name*="similar-jobs" i], [data-view-name*="company-about" i]'
        )
      );
    };

    const liCompanySelectors = [
      '.job-details-jobs-unified-top-card__company-name a',
      '.job-details-jobs-unified-top-card__company-name',
      '.jobs-unified-top-card__company-name a',
      '.jobs-unified-top-card__company-name',
      '.topcard__org-name-link',
      'a[href*="/company/"]',
      'a[href*="/school/"]',
    ];
    let liCompany = '';
    for (const sel of liCompanySelectors) {
      const candidates = Array.from(liDetailsRoot.querySelectorAll(sel));
      for (const el of candidates) {
        if (isInsideExcludedOrDesc(el)) continue;
        const txt = extractTextWithSpaces(el);
        if (txt && !/^(follow|following|show more|see more)$/i.test(txt)) {
          liCompany = txt;
          break;
        }
      }
      if (liCompany) break;
    }

    const liTitleSelectors = [
      '.job-details-jobs-unified-top-card__job-title h1',
      '.job-details-jobs-unified-top-card__job-title a',
      '.job-details-jobs-unified-top-card__job-title',
      '.jobs-unified-top-card__job-title',
      '.top-card-layout__title',
      'h1.t-24',
      'h1',
      jobId ? `h2 a[href*="/jobs/view/${jobId}"], h3 a[href*="/jobs/view/${jobId}"]` : '',
      'h2',
      jobId ? `a[href*="/jobs/view/${jobId}"]` : '',
    ].filter(Boolean);

    const parsedDocTitle = parseTitleAndCompanyFromDocumentTitle(document.title);
    const ogTitle = document.querySelector('meta[property="og:title"]')?.getAttribute('content') || '';
    const parsedOgTitle = parseTitleAndCompanyFromDocumentTitle(ogTitle);
    const corroboratedDocTitle =
      parsedDocTitle.title && !isInvalidJobTitleCandidate(parsedDocTitle.title, liLocation, liCompany)
        ? parsedDocTitle
        : parsedOgTitle.title && !isInvalidJobTitleCandidate(parsedOgTitle.title, liLocation, liCompany)
        ? parsedOgTitle
        : { title: '', company: '' };

    let liTitle = '';
    let titleFromLowPriorityFallback = false;
    for (const sel of liTitleSelectors) {
      const isLinkOnlySel = sel.startsWith('a[href*=');
      const isHeadingFallback = sel === 'h2' || isLinkOnlySel;
      const candidates = Array.from(liDetailsRoot.querySelectorAll(sel));
      for (const el of candidates) {
        if (isInsideExcludedOrDesc(el) || isUiControlElement(el)) continue;
        const txt = extractTextWithSpaces(el);
        if (isInvalidJobTitleCandidate(txt, liLocation, liCompany)) continue;
        // Never accept a bare <a> link unless it is corroborated by document.title / og:title
        if (
          isLinkOnlySel &&
          (!corroboratedDocTitle.title ||
            (txt.toLowerCase() !== corroboratedDocTitle.title.toLowerCase() &&
              !corroboratedDocTitle.title.toLowerCase().includes(txt.toLowerCase())))
        ) {
          continue;
        }
        liTitle = txt;
        titleFromLowPriorityFallback = isHeadingFallback;
        break;
      }
      if (liTitle) break;
    }

    let ambiguousTitle = false;
    const companyCorroboratesDoc = Boolean(
      corroboratedDocTitle.company &&
        liCompany &&
        (corroboratedDocTitle.company.toLowerCase() === liCompany.toLowerCase() ||
          corroboratedDocTitle.company.toLowerCase().includes(liCompany.toLowerCase()) ||
          liCompany.toLowerCase().includes(corroboratedDocTitle.company.toLowerCase()))
    );

    if (!liTitle && corroboratedDocTitle.title) {
      liTitle = corroboratedDocTitle.title;
      if (!companyCorroboratesDoc) {
        ambiguousTitle = true;
      }
    } else if (
      titleFromLowPriorityFallback &&
      corroboratedDocTitle.title &&
      companyCorroboratesDoc &&
      corroboratedDocTitle.title.toLowerCase() !== liTitle.toLowerCase()
    ) {
      liTitle = corroboratedDocTitle.title;
    } else if (titleFromLowPriorityFallback && !companyCorroboratesDoc) {
      ambiguousTitle = true;
    }
    if (!liCompany && corroboratedDocTitle.company) {
      liCompany = corroboratedDocTitle.company;
    }

    // Extract header workplace & employment pills independently from description
    const insightEls = Array.from(
      liDetailsRoot.querySelectorAll(
        '.job-details-jobs-unified-top-card__job-insight, .job-details-fit-level-preferences button, .jobs-unified-top-card__workplace-type, [class*="job-insight"], [class*="fit-level"] button'
      )
    );
    const headerLeafPills = Array.from(liDetailsRoot.querySelectorAll('button, span, li, div')).filter((el) => {
      if (isInsideExcludedOrDesc(el)) return false;
      if (liDescEl && !(el.compareDocumentPosition(liDescEl) & Node.DOCUMENT_POSITION_FOLLOWING)) return false;
      return el.children.length === 0 || el.tagName === 'BUTTON' || el.tagName === 'LI';
    });
    const combinedHeaderMeta = [
      ...insightEls.map((n) => extractTextWithSpaces(n)),
      ...headerLeafPills.map((n) => extractTextWithSpaces(n)),
      topMetaEl?.parentElement ? extractTextWithSpaces(topMetaEl.parentElement) : '',
    ]
      .filter(Boolean)
      .join(' ');

    const workplaceMatch = combinedHeaderMeta.match(/\b(On[\s-]?site|Hybrid|Remote)\b/i);
    const employmentMatch = combinedHeaderMeta.match(/\b(Full-time|Part-time|Contract|Internship|Temporary)\b/i);

    return buildJobContext({
      title: liTitle,
      company: liCompany,
      location: liLocation,
      headerWorkplaceType: workplaceMatch?.[1],
      employmentType: employmentMatch?.[1],
      text: liDesc,
      url: canonicalUrl,
      jobId,
      source: 'linkedin-dom',
      ambiguousTitle,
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
    const txt = extractTextWithSpaces(el);
    if (txt) {
      title = txt;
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
    const txt = extractTextWithSpaces(el);
    if (txt) {
      company = txt;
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
  let matchedAts = false;
  for (const sel of descSelectors) {
    const el = document.querySelector(sel);
    const extracted = extractCleanElementText(el);
    if (extracted.length >= 100) {
      descText = extracted;
      matchedAts = !['article', 'main'].includes(sel);
      break;
    }
  }

  return buildJobContext({
    title,
    company,
    text: descText,
    url: canonicalUrl,
    jobId,
    source: matchedAts ? 'ats-dom' : 'generic-page',
    forceIncomplete: !matchedAts,
    extractionWarnings: matchedAts
      ? undefined
      : ['No structured job posting container detected. Please verify or paste the job description manually.'],
  });
}
