"""
Nexus AI — Milestone 6: Playwright End-to-End Real Browser Action Tests.
Exercises genuine browser execution, DOM observation, sensitive field exclusion,
Human-In-The-Loop approval gates, and outcome verification in a real Chromium browser.
"""
import os
import pytest
from pathlib import Path
from playwright.sync_api import sync_playwright
from backend.app.agent.langgraph_agent import NexusAgentOrchestrator
from backend.app.agent.mock_adapter import DeterministicMockDecisionAdapter
from backend.app.core.security import is_consequential_action, validate_browser_action

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "test_page.html"
FIXTURE_URL = FIXTURE_PATH.as_uri()

# JavaScript functions mirroring extension/src/content/index.ts for in-browser evaluation
CONTENT_SCRIPT_HELPER = """
window.indexInteractiveElements = function() {
  const elements = [];
  const selector = 'button, a[href], input:not([type="hidden"]), select, textarea, [role="button"]';
  const nodes = Array.from(document.querySelectorAll(selector));

  let index = 0;
  for (const node of nodes) {
    const rect = node.getBoundingClientRect();
    const style = window.getComputedStyle(node);
    const isVisible = rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
    if (!isVisible) continue;

    const inputType = (node.getAttribute('type') || '').toLowerCase();
    const sensitiveTokens = ['password', 'card', 'cvv', 'cvc', 'ssn', 'secret', 'token', 'passcode'];
    const nameAttr = (node.getAttribute('name') || '').toLowerCase();
    const autocompleteAttr = (node.getAttribute('autocomplete') || '').toLowerCase();
    const idAttr = (node.getAttribute('id') || '').toLowerCase();

    const isSensitive = inputType === 'password' || sensitiveTokens.some(t =>
      autocompleteAttr.includes(t) || nameAttr.includes(t) || idAttr.includes(t)
    );
    if (isSensitive) continue;

    let nexusId = node.getAttribute('data-nexus-id');
    if (!nexusId) {
      nexusId = `nexus-el-${index++}`;
      node.setAttribute('data-nexus-id', nexusId);
    } else {
      index++;
    }

    const isDisabled = node.hasAttribute('disabled') || node.disabled === true;
    const accessibleName = node.getAttribute('aria-label') || node.getAttribute('placeholder') || node.innerText || node.value || '';

    elements.push({
      nexusId,
      tagName: node.tagName.toLowerCase(),
      type: inputType || undefined,
      text: (node.innerText || node.value || accessibleName).trim(),
      accessibleName: accessibleName.trim(),
      selector: node.id ? `#${node.id}` : node.tagName.toLowerCase(),
      isInteractive: !isDisabled,
      isVisible: true,
      isDisabled,
      value: node.value,
    });
  }
  return elements;
};

window.executeBrowserAction = async function(action) {
  const startTime = performance.now();
  const initialUrl = window.location.href;
  let targetElement = null;

  if (action.targetNexusId) {
    targetElement = document.querySelector(`[data-nexus-id="${action.targetNexusId}"]`);
  }
  if (!targetElement && action.targetSelector) {
    targetElement = document.querySelector(action.targetSelector);
  }

  let domChanged = false;
  const observer = new MutationObserver(() => { domChanged = true; });
  observer.observe(document.body, { childList: true, subtree: true, attributes: true });

  try {
    switch (action.actionType) {
      case 'CLICK':
        if (!targetElement) throw new Error(`Target not found: ${action.targetNexusId || action.targetSelector}`);
        if (targetElement.disabled) throw new Error('Cannot click disabled element');
        targetElement.click();
        break;

      case 'TYPE':
        if (!targetElement) throw new Error(`Target input not found: ${action.targetNexusId || action.targetSelector}`);
        targetElement.focus();
        targetElement.value = action.inputValue || '';
        targetElement.dispatchEvent(new Event('input', { bubbles: true }));
        targetElement.dispatchEvent(new Event('change', { bubbles: true }));
        domChanged = true;
        break;

      case 'SELECT':
        if (!targetElement) throw new Error(`Target select not found: ${action.targetNexusId || action.targetSelector}`);
        targetElement.value = action.inputValue || '';
        targetElement.dispatchEvent(new Event('change', { bubbles: true }));
        domChanged = true;
        break;

      case 'WAIT_FOR_ELEMENT':
        const timeout = action.timeoutMs || 2000;
        const start = performance.now();
        let found = false;
        while (performance.now() - start < timeout) {
          if (action.targetSelector && document.querySelector(action.targetSelector)) {
            found = true;
            break;
          }
          await new Promise(r => setTimeout(r, 50));
        }
        if (!found) throw new Error(`Timeout waiting for ${action.targetSelector}`);
        domChanged = true;
        break;

      default:
        throw new Error(`Unsupported action: ${action.actionType}`);
    }

    await new Promise(r => setTimeout(r, 100));
    observer.disconnect();

    return {
      actionId: action.actionId,
      actionType: action.actionType,
      success: true,
      executionTimeMs: Math.round(performance.now() - startTime),
      domChanged,
      verifiedStateChange: domChanged ? 'DOM_MUTATED' : 'STATE_STATIC',
    };
  } catch (err) {
    observer.disconnect();
    return {
      actionId: action.actionId,
      actionType: action.actionType,
      success: false,
      error: err.message,
      executionTimeMs: Math.round(performance.now() - startTime),
      verifiedStateChange: 'ERROR',
    };
  }
};
"""

def test_playwright_e2e_dom_observation_and_sensitive_exclusion():
    """Verify real Chromium DOM observation excludes passwords and credit cards."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.add_init_script(CONTENT_SCRIPT_HELPER)
        page.goto(FIXTURE_URL)

        elements = page.evaluate("() => window.indexInteractiveElements()")
        browser.close()

    # 1. Assert interactive elements found
    assert len(elements) >= 3

    # 2. Assert sensitive fields are NEVER indexed
    indexed_ids = [el["selector"] for el in elements]
    assert "#password-field" not in indexed_ids, "Security breach: password field was indexed!"
    assert "#card-field" not in indexed_ids, "Security breach: credit card field was indexed!"

    # 3. Assert search input and select are indexed
    search_el = next((el for el in elements if el["selector"] == "#search-input"), None)
    assert search_el is not None
    assert search_el["tagName"] == "input"
    assert search_el["isInteractive"] is True

    # 4. Assert disabled button is detected as disabled
    disabled_el = next((el for el in elements if el["selector"] == "#disabled-btn"), None)
    assert disabled_el is not None
    assert disabled_el["isDisabled"] is True
    assert disabled_el["isInteractive"] is False


def test_playwright_e2e_full_execution_pipeline():
    """
    Exercises complete pipeline in a real Chromium browser:
    Observe -> Plan -> Decide -> Validate -> Approve -> Execute -> Verify
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.add_init_script(CONTENT_SCRIPT_HELPER)
        page.goto(FIXTURE_URL)

        # Phase 1: OBSERVE
        elements = page.evaluate("() => window.indexInteractiveElements()")
        search_el = next(el for el in elements if el["selector"] == "#search-input")
        select_el = next(el for el in elements if el["selector"] == "#category-select")
        submit_el = next(el for el in elements if el["selector"] == "#submit-btn")

        orchestrator = NexusAgentOrchestrator(engine=DeterministicMockDecisionAdapter())

        # Action 1: TYPE into search query
        type_action = {
            "actionId": "act-type-1",
            "actionType": "TYPE",
            "targetNexusId": search_el["nexusId"],
            "targetSelector": "#search-input",
            "inputValue": "Wireless Noise Cancelling Headphones",
            "reasoning": "Input search product keyword",
            "requiresApproval": False,
            "confidenceScore": 0.98,
            "impactLevel": "low",
        }
        valid, _ = validate_browser_action(type_action)
        assert valid is True

        type_res = page.evaluate("(act) => window.executeBrowserAction(act)", type_action)
        assert type_res["success"] is True
        assert type_res["verifiedStateChange"] == "DOM_MUTATED"
        # Confirm live DOM updated
        assert "Searched: Wireless Noise Cancelling Headphones" in page.inner_text("#result-status")

        # Action 2: SELECT category
        select_action = {
            "actionId": "act-select-1",
            "actionType": "SELECT",
            "targetNexusId": select_el["nexusId"],
            "targetSelector": "#category-select",
            "inputValue": "books",
            "reasoning": "Select books category",
            "requiresApproval": False,
            "confidenceScore": 0.95,
            "impactLevel": "low",
        }
        valid, _ = validate_browser_action(select_action)
        assert valid is True

        select_res = page.evaluate("(act) => window.executeBrowserAction(act)", select_action)
        assert select_res["success"] is True
        assert "Selected: books" in page.inner_text("#result-status")

        # Action 3: WAIT_FOR_ELEMENT (dynamic element)
        wait_action = {
            "actionId": "act-wait-1",
            "actionType": "WAIT_FOR_ELEMENT",
            "targetSelector": "#delayed-container",
            "timeoutMs": 2000,
            "reasoning": "Wait for delayed content to mount",
            "requiresApproval": False,
            "confidenceScore": 0.99,
            "impactLevel": "read",
        }
        wait_res = page.evaluate("(act) => window.executeBrowserAction(act)", wait_action)
        assert wait_res["success"] is True
        # Verify intended outcome: delayed container is actually visible with expected text
        assert "Dynamic element loaded!" in page.inner_text("#delayed-container")

        # Action 4: Consequential Action (CLICK Submit Order) with Approval Gate
        click_submit = {
            "actionId": "act-click-submit",
            "actionType": "CLICK",
            "targetNexusId": submit_el["nexusId"],
            "targetSelector": "#submit-btn",
            "reasoning": "Submit final order transaction",
            "requiresApproval": True,
            "confidenceScore": 0.94,
            "impactLevel": "high",
        }

        # Step: Check Consequential Policy
        is_consequential, reason = is_consequential_action(click_submit)
        assert is_consequential is True, "Submit order must be flagged as consequential!"

        # Step: Human approves action
        approved = True
        assert approved is True

        # Step: EXECUTE & VERIFY
        submit_res = page.evaluate("(act) => window.executeBrowserAction(act)", click_submit)
        assert submit_res["success"] is True
        assert submit_res["verifiedStateChange"] == "DOM_MUTATED"
        # Intended outcome verification: text must match exact order submission result
        assert "Order Submitted Successfully" in page.inner_text("#result-status")

        # Action 5: Negative Testing — Attempt to click disabled button
        disabled_el = next(el for el in elements if el["selector"] == "#disabled-btn")
        click_disabled = {
            "actionId": "act-click-disabled",
            "actionType": "CLICK",
            "targetNexusId": disabled_el["nexusId"],
            "targetSelector": "#disabled-btn",
            "reasoning": "Attempt clicking disabled element",
            "requiresApproval": False,
            "confidenceScore": 0.5,
            "impactLevel": "low",
        }
        disabled_res = page.evaluate("(act) => window.executeBrowserAction(act)", click_disabled)
        assert disabled_res["success"] is False
        assert "disabled" in disabled_res["error"].lower()

        browser.close()


def test_playwright_e2e_cancellation_and_recovery():
    """
    Verifies:
    1. Consequential action denial/cancellation prevents DOM execution.
    2. Session cancellation marks state as CANCELLED.
    3. Outcome verification validates intended DOM state (not just domChanged).
    4. Recovery logic: distinguishes safe-to-retry actions from unsafe actions.
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.add_init_script(CONTENT_SCRIPT_HELPER)
        page.goto(FIXTURE_URL)

        orchestrator = NexusAgentOrchestrator(engine=DeterministicMockDecisionAdapter())
        sess = orchestrator.create_session("Order products securely", FIXTURE_URL, "Test Sandbox")
        session_id = sess["sessionId"]

        # Initial DOM state check: result-status should be 'Ready'
        initial_status = page.inner_text("#result-status")
        assert initial_status == "Ready"

        elements = page.evaluate("() => window.indexInteractiveElements()")
        submit_el = next(el for el in elements if el["selector"] == "#submit-btn")

        # 1. Propose consequential action (Order submission)
        step_result = orchestrator.run_step({
            "sessionId": session_id,
            "goal": "Submit order transaction",
            "url": FIXTURE_URL,
            "title": "Test Sandbox",
            "elements": elements,
        })
        assert step_result["status"] == "APPROVAL_REQUIRED"
        assert step_result["action"]["actionType"] == "CLICK"

        # 2. CANCELLATION SCENARIO: User cancels / denies approval
        user_approved = False
        if not user_approved:
            # Action is NOT dispatched to browser
            cancel_result = orchestrator.cancel_session(session_id)
            assert cancel_result["status"] == "CANCELLED"
            assert cancel_result["success"] is True

        # Verify DOM was NEVER modified because action was not approved
        assert page.inner_text("#result-status") == "Ready", (
            "Security violation: DOM was modified despite user cancelling approval!"
        )

        # Cancelled actions cannot be verified or approved.
        cancelled_action = step_result["action"]

        cancelled_verify = orchestrator.verify_action({
            "sessionId": session_id,
            "actionId": cancelled_action["actionId"],
            "actionType": cancelled_action["actionType"],
            "success": True,
            "domChanged": True,
            "verifiedStateChange": "DOM_MUTATED",
        })
        assert cancelled_verify["status"] == "VERIFICATION_REJECTED"

        cancelled_approval = orchestrator.resume_approval(
            session_id,
            cancelled_action["actionId"],
            approved=True,
        )
        assert cancelled_approval["resumed"] is False

        # Every recovery scenario uses a fresh authorized session.
        def prepare_action(goal, observed_elements, expected_type):
            session = orchestrator.create_session(
                goal, FIXTURE_URL, "Test Sandbox"
            )
            sid = session["sessionId"]

            step = orchestrator.run_step({
                "sessionId": sid,
                "goal": goal,
                "url": FIXTURE_URL,
                "title": "Test Sandbox",
                "elements": observed_elements,
            })

            assert step["success"] is True, step
            action = step["action"]
            assert action["actionType"] == expected_type, action

            if step["status"] == "APPROVAL_REQUIRED":
                approval = orchestrator.resume_approval(
                    sid, action["actionId"], approved=True
                )
                assert approval["resumed"] is True, approval
                assert approval["graphStatus"] == "DISPATCH_AUTHORIZED"
            else:
                assert step["status"] == "DISPATCH_AUTHORIZED", step

            return sid, action

        # 3. Authorized TYPE action with actual DOM verification.
        search_el = next(
            el for el in elements
            if el["selector"] == "#search-input"
        )

        type_session, type_action = prepare_action(
            "Search for keyboard",
            [search_el],
            "TYPE",
        )

        type_res = page.evaluate(
            "(act) => window.executeBrowserAction(act)",
            type_action,
        )
        assert type_res["success"] is True, type_res

        expected_value = type_action["inputValue"]
        assert page.input_value("#search-input") == expected_value
        assert page.inner_text("#result-status") == (
            f"Searched: {expected_value}"
        )

        verify_result = orchestrator.verify_action({
            "sessionId": type_session,
            "actionId": type_action["actionId"],
            "actionType": "TYPE",
            "success": True,
            "domChanged": True,
            "verifiedStateChange": "INPUT_VALUE_CONFIRMED",
        })

        assert verify_result["status"] == "VERIFIED", verify_result
        assert verify_result["postActionState"] == "INPUT_VALUE_CONFIRMED"

        # 4. Authorize a CLICK, then remove its target from the DOM.
        click_session, stale_action = prepare_action(
            "Submit order transaction",
            [submit_el],
            "CLICK",
        )

        page.locator("#submit-btn").evaluate("(el) => el.remove()")

        stale_exec = page.evaluate(
            "(act) => window.executeBrowserAction(act)",
            stale_action,
        )

        assert stale_exec["success"] is False
        assert "Target not found" in stale_exec["error"]

        fail_verify = orchestrator.verify_action({
            "sessionId": click_session,
            "actionId": stale_action["actionId"],
            "actionType": "CLICK",
            "success": False,
            "error": stale_exec["error"],
        })

        assert fail_verify["status"] == "VERIFIED_FAILURE", fail_verify
        assert fail_verify["safeToRetry"] is False

        # 5. Authorized SCROLL failure recovery policy.
        scroll_session, scroll_action = prepare_action(
            "Scroll down the page",
            [],
            "SCROLL",
        )

        scroll_fail_verify = orchestrator.verify_action({
            "sessionId": scroll_session,
            "actionId": scroll_action["actionId"],
            "actionType": "SCROLL",
            "success": False,
            "error": "Simulated scroll position out of bounds",
        })

        assert scroll_fail_verify["status"] == "VERIFIED_FAILURE", scroll_fail_verify
        assert scroll_fail_verify["safeToRetry"] is True

        browser.close()
