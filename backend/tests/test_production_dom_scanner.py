
from pathlib import Path

from playwright.sync_api import sync_playwright


CONTENT_SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "extension" / "dist" / "content.js"
)


CHROME_RUNTIME_STUB = """
window.__nexusListeners = [];

window.chrome = {
    runtime: {
        onMessage: {
            addListener: (listener) => {
                window.__nexusListeners.push(listener);
            }
        },
        sendMessage: async () => ({})
    }
};

window.__scanNexus = () => new Promise((resolve, reject) => {
    const timer = setTimeout(
        () => reject(new Error("Scanner response timeout")),
        5000
    );

    for (const listener of window.__nexusListeners) {
        listener(
            {
                type: "INDEX_PAGE_ELEMENTS",
                requestId: "scanner-test"
            },
            {},
            (response) => {
                clearTimeout(timer);
                resolve(response);
            }
        );
    }
});

window.__execNexus = (action) => new Promise((resolve, reject) => {
    const timer = setTimeout(
        () => reject(new Error("Action execution timeout")),
        5000
    );

    for (const listener of window.__nexusListeners) {
        listener(
            {
                type: "EXECUTE_BROWSER_ACTION",
                requestId: "exec-test",
                payload: action
            },
            {},
            (response) => {
                clearTimeout(timer);
                resolve(response);
            }
        );
    }
});
"""


def test_production_scanner_custom_controls():
    assert CONTENT_SCRIPT.is_file(), (
        "Build the extension before running scanner tests."
    )

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        try:
            page = browser.new_page(
                viewport={"width": 1280, "height": 900}
            )

            page.set_content("""
                <html>
                <head><title>Scanner Fixture</title></head>
                <body>
                    <button id="normal-btn">Normal</button>

                    <div id="custom-tab"
                         style="cursor:pointer">
                        <span id="nested-label">Editorial</span>
                    </div>

                    <div id="keyboard-control"
                         tabindex="0">
                        Keyboard Control
                    </div>

                    <div id="aria-tab" role="tab">
                        Solutions
                    </div>

                    <div id="hidden-control"
                         style="display:none;cursor:pointer">
                        Hidden Control
                    </div>

                    <div aria-hidden="true">
                        <div id="aria-hidden-control"
                             style="cursor:pointer">
                            Hidden ARIA Control
                        </div>
                    </div>

                    <input id="password-field"
                           type="password"
                           value="dummy-test-password">

                    <input id="card-field"
                           autocomplete="cc-number"
                           name="credit_card">

                    <input id="search-input"
                           placeholder="Search">

                    <div id="plain-text">
                        Ordinary paragraph
                    </div>
                </body>
                </html>
            """)

            page.add_script_tag(content=CHROME_RUNTIME_STUB)
            page.add_script_tag(path=str(CONTENT_SCRIPT))

            response = page.evaluate(
                "() => window.__scanNexus()"
            )

            assert response["type"] == (
                "INDEX_PAGE_ELEMENTS_RESULT"
            )

            payload = response["payload"]
            elements = payload["elements"]

            selectors = {
                el["selector"] for el in elements
            }

            assert "#normal-btn" in selectors
            assert "#custom-tab" in selectors
            assert "#keyboard-control" in selectors
            assert "#aria-tab" in selectors
            assert "#search-input" in selectors

            assert "#nested-label" not in selectors
            assert "#hidden-control" not in selectors
            assert "#aria-hidden-control" not in selectors
            assert "#password-field" not in selectors
            assert "#card-field" not in selectors
            assert "#plain-text" not in selectors

            custom_tab = next(
                el for el in elements
                if el["selector"] == "#custom-tab"
            )

            assert "Editorial" in custom_tab["accessibleName"]
            assert custom_tab["isInteractive"] is True
            assert custom_tab["isVisible"] is True

            ids = [el["nexusId"] for el in elements]
            assert len(ids) == len(set(ids))
            assert payload["documentId"]

            second_scan = page.evaluate(
                "() => window.__scanNexus()"
            )["payload"]

            assert second_scan["documentId"] == (
                payload["documentId"]
            )

            second_tab = next(
                el for el in second_scan["elements"]
                if el["selector"] == "#custom-tab"
            )

            assert second_tab["nexusId"] == custom_tab["nexusId"]

        finally:
            browser.close()


def test_production_scanner_catalog_priority():
    assert CONTENT_SCRIPT.is_file()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        try:
            page = browser.new_page()

            page.set_content("""
                <div id="custom-tab"
                     style="cursor:pointer">
                    Editorial
                </div>
                <div id="many-controls"></div>
            """)

            page.evaluate("""
                () => {
                    const container =
                        document.getElementById("many-controls");

                    for (let i = 0; i < 120; i++) {
                        const button =
                            document.createElement("button");

                        button.textContent = "Button " + i;
                        container.appendChild(button);
                    }
                }
            """)

            page.add_script_tag(content=CHROME_RUNTIME_STUB)
            page.add_script_tag(path=str(CONTENT_SCRIPT))

            elements = page.evaluate(
                "() => window.__scanNexus()"
            )["payload"]["elements"]

            assert len(elements) <= 75

            assert any(
                el["selector"] == "#custom-tab"
                for el in elements
            ), "Custom tab was lost during catalog truncation"

        finally:
            browser.close()


def test_production_scanner_flexlayout_tabs_inherited_cursor_and_click():
    """
    Reproduces FlexLayout tab bars where outer tabbar and inner label nodes
    both inherit computed cursor: pointer, alongside 90+ competing discussion
    and off-screen controls exceeding the 75-element catalog limit.
    Verifies all 4 navigation tabs are discovered once with unique Nexus IDs
    and clicking Editorial via EXECUTE_BROWSER_ACTION switches selection once.
    """
    assert CONTENT_SCRIPT.is_file()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.set_content("""
                <html>
                <head>
                    <style>
                        .flexlayout__tabset_tabbar_inner_top {
                            display: flex;
                            cursor: pointer;
                            width: 600px;
                            height: 40px;
                        }
                        .flexlayout__tab_button {
                            display: inline-flex;
                            align-items: center;
                            padding: 4px 10px;
                            cursor: pointer;
                        }
                        .flexlayout__tab_button_content {
                            cursor: pointer;
                        }
                        .large-non-interactive {
                            width: 900px;
                            height: 400px;
                            cursor: pointer;
                        }
                    </style>
                </head>
                <body>
                    <div class="flexlayout__tabset_tabbar_inner_top">
                        <div class="flexlayout__tab_button flexlayout__tab_button_top flexlayout__tab_button--selected" data-layout-path="/ts0/tb0">
                            <div class="flexlayout__tab_button_leading"><svg width="12" height="12"><circle cx="6" cy="6" r="5"/></svg></div>
                            <div class="flexlayout__tab_button_content"><div>Description</div></div>
                        </div>
                        <div class="flexlayout__tab_button flexlayout__tab_button_top flexlayout__tab_button--unselected" data-layout-path="/ts0/tb1">
                            <div class="flexlayout__tab_button_leading"><svg width="12" height="12"><circle cx="6" cy="6" r="5"/></svg></div>
                            <div class="flexlayout__tab_button_content"><div>Editorial</div></div>
                        </div>
                        <div class="flexlayout__tab_button flexlayout__tab_button_top flexlayout__tab_button--unselected" data-layout-path="/ts0/tb2">
                            <div class="flexlayout__tab_button_leading"><svg width="12" height="12"><circle cx="6" cy="6" r="5"/></svg></div>
                            <div class="flexlayout__tab_button_content"><div>Solutions</div></div>
                        </div>
                        <div class="flexlayout__tab_button flexlayout__tab_button_top flexlayout__tab_button--unselected" data-layout-path="/ts0/tb3">
                            <div class="flexlayout__tab_button_leading"><svg width="12" height="12"><circle cx="6" cy="6" r="5"/></svg></div>
                            <div class="flexlayout__tab_button_content"><div>Submissions</div></div>
                        </div>
                    </div>

                    <div id="action-bar">
                        <button id="run-btn">Run</button>
                        <button id="submit-btn">Submit</button>
                    </div>

                    <div class="large-non-interactive" id="huge-wrapper">
                        Large clickable-styled container that must not be indexed
                    </div>

                    <div style="display:none" id="hidden-menu">
                        <button>Hidden Menu Item</button>
                    </div>

                    <div id="discussion-list" style="margin-top: 1200px;"></div>
                </body>
                </html>
            """)

            page.evaluate("""
                () => {
                    window.__tabClicks = {};
                    const tabs = Array.from(document.querySelectorAll('.flexlayout__tab_button'));
                    tabs.forEach((tab) => {
                        const label = tab.innerText.trim();
                        window.__tabClicks[label] = 0;
                        tab.addEventListener('click', () => {
                            window.__tabClicks[label] += 1;
                            tabs.forEach((t) => {
                                t.classList.remove('flexlayout__tab_button--selected');
                                t.classList.add('flexlayout__tab_button--unselected');
                            });
                            tab.classList.remove('flexlayout__tab_button--unselected');
                            tab.classList.add('flexlayout__tab_button--selected');
                        });
                    });

                    const list = document.getElementById('discussion-list');
                    for (let i = 0; i < 95; i++) {
                        const btn = document.createElement('button');
                        btn.textContent = 'Reply';
                        list.appendChild(btn);
                    }
                }
            """)

            page.add_script_tag(content=CHROME_RUNTIME_STUB)
            page.add_script_tag(path=str(CONTENT_SCRIPT))

            scan_res = page.evaluate("() => window.__scanNexus()")
            elements = scan_res["payload"]["elements"]
            assert len(elements) == 75

            tab_labels = ["Description", "Editorial", "Solutions", "Submissions"]
            for label in tab_labels:
                matches = [el for el in elements if el["accessibleName"] == label]
                assert len(matches) == 1, f"Expected exactly 1 catalog entry for tab '{label}', got {len(matches)}"

            # Large wrapper and hidden menu must not be indexed
            selectors = {el["selector"] for el in elements}
            assert "#huge-wrapper" not in selectors
            assert all("Hidden Menu Item" not in el["accessibleName"] for el in elements)

            # Unique Nexus IDs across all indexed elements
            ids = [el["nexusId"] for el in elements]
            assert len(ids) == len(set(ids))

            editorial_el = next(el for el in elements if el["accessibleName"] == "Editorial")
            exec_res = page.evaluate(
                """([nexusId, docId, pageUrl]) => window.__execNexus({
                    actionId: 'act-editorial-1',
                    actionType: 'CLICK',
                    targetNexusId: nexusId,
                    targetSelector: '',
                    observedDocumentId: docId,
                    observedUrl: pageUrl,
                    reasoning: 'Switch to Editorial tab',
                    requiresApproval: false,
                    confidenceScore: 0.95,
                    impactLevel: 'low'
                })""",
                [editorial_el["nexusId"], scan_res["payload"]["documentId"], page.url],
            )
            assert exec_res["payload"]["success"] is True

            clicks = page.evaluate("() => window.__tabClicks")
            assert clicks["Editorial"] == 1
            selected_text = page.evaluate(
                "() => document.querySelector('.flexlayout__tab_button--selected').innerText.trim()"
            )
            assert selected_text == "Editorial"
        finally:
            browser.close()


def test_click_flexlayout_mousedown_pointerdown_delayed_noop_and_stale():
    """
    Verifies:
    1. Tabs activated exclusively via mousedown/pointerdown (not onclick) activate once.
    2. Delayed async React tab selection (~150ms) and aria-controls panel reveal succeed.
    3. No-op tab click (even with unrelated DOM mutation) fails verification.
    4. Stale observedDocumentId is rejected cleanly.
    """
    assert CONTENT_SCRIPT.is_file()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.set_content("""
                <html>
                <body>
                    <div role="tablist" class="flexlayout__tabset_tabbar_inner_top" style="display:flex;cursor:pointer;">
                        <div id="tab-desc" role="tab" aria-selected="true" class="flexlayout__tab_button flexlayout__tab_button--selected" data-layout-path="/ts0/tb0" style="cursor:pointer;">Description</div>
                        <div id="tab-ed" role="tab" aria-selected="false" class="flexlayout__tab_button flexlayout__tab_button--unselected" data-layout-path="/ts0/tb1" style="cursor:pointer;">Editorial</div>
                        <div id="tab-delayed" role="tab" aria-selected="false" aria-controls="panel-delayed" class="flexlayout__tab_button flexlayout__tab_button--unselected" data-layout-path="/ts0/tb2" style="cursor:pointer;">Solutions</div>
                        <div id="tab-noop" role="tab" aria-selected="false" class="flexlayout__tab_button flexlayout__tab_button--unselected" data-layout-path="/ts0/tb3" style="cursor:pointer;">Disabled-Noop</div>
                    </div>
                    <div id="panel-delayed" style="display:none;">Solutions Content</div>
                    <div id="unrelated-tooltip"></div>
                </body>
                </html>
            """)

            page.evaluate("""
                () => {
                    window.__edActivations = 0;
                    const desc = document.getElementById('tab-desc');
                    const ed = document.getElementById('tab-ed');
                    const delayed = document.getElementById('tab-delayed');
                    const noop = document.getElementById('tab-noop');

                    // FlexLayout-style mousedown activation (sync tab switch)
                    ed.addEventListener('mousedown', () => {
                        window.__edActivations += 1;
                        desc.setAttribute('aria-selected', 'false');
                        desc.classList.remove('flexlayout__tab_button--selected');
                        desc.classList.add('flexlayout__tab_button--unselected');
                        ed.setAttribute('aria-selected', 'true');
                        ed.classList.remove('flexlayout__tab_button--unselected');
                        ed.classList.add('flexlayout__tab_button--selected');
                    });

                    // Guard against duplicate activation if click also fired
                    ed.addEventListener('click', () => {
                        window.__edActivations += 1;
                    });

                    // Delayed async React pointerdown activation (~150ms)
                    delayed.addEventListener('pointerdown', () => {
                        setTimeout(() => {
                            ed.setAttribute('aria-selected', 'false');
                            ed.classList.remove('flexlayout__tab_button--selected');
                            ed.classList.add('flexlayout__tab_button--unselected');
                            delayed.setAttribute('aria-selected', 'true');
                            delayed.classList.remove('flexlayout__tab_button--unselected');
                            delayed.classList.add('flexlayout__tab_button--selected');
                            document.getElementById('panel-delayed').style.display = 'block';
                        }, 150);
                    });

                    // No-op tab only mutates an unrelated tooltip node
                    noop.addEventListener('mousedown', () => {
                        document.getElementById('unrelated-tooltip').setAttribute('data-hovered', 'true');
                    });
                }
            """)

            page.add_script_tag(content=CHROME_RUNTIME_STUB)
            page.add_script_tag(path=str(CONTENT_SCRIPT))

            scan_res = page.evaluate("() => window.__scanNexus()")
            doc_id = scan_res["payload"]["documentId"]
            elements = scan_res["payload"]["elements"]

            ed_el = next(el for el in elements if el["accessibleName"] == "Editorial")
            delayed_el = next(el for el in elements if el["accessibleName"] == "Solutions")
            noop_el = next(el for el in elements if el["accessibleName"] == "Disabled-Noop")

            # 1. Stale documentId must fail closed
            stale_res = page.evaluate(
                """([nexusId, pageUrl]) => window.__execNexus({
                    actionId: 'act-stale',
                    actionType: 'CLICK',
                    targetNexusId: nexusId,
                    observedDocumentId: 'stale-doc-id',
                    observedUrl: pageUrl,
                    reasoning: 'Stale test',
                    requiresApproval: false,
                    confidenceScore: 0.9,
                    impactLevel: 'low'
                })""",
                [ed_el["nexusId"], page.url],
            )
            assert stale_res["payload"]["success"] is False

            # 2. No-op tab with unrelated DOM mutation must fail verification
            noop_res = page.evaluate(
                """([nexusId, docId, pageUrl]) => window.__execNexus({
                    actionId: 'act-noop',
                    actionType: 'CLICK',
                    targetNexusId: nexusId,
                    observedDocumentId: docId,
                    observedUrl: pageUrl,
                    reasoning: 'No-op tab test',
                    requiresApproval: false,
                    confidenceScore: 0.9,
                    impactLevel: 'low'
                })""",
                [noop_el["nexusId"], doc_id, page.url],
            )
            assert noop_res["payload"]["success"] is False

            # 3. Mousedown-activated tab activates exactly once without redundant click()
            ed_res = page.evaluate(
                """([nexusId, docId, pageUrl]) => window.__execNexus({
                    actionId: 'act-ed',
                    actionType: 'CLICK',
                    targetNexusId: nexusId,
                    observedDocumentId: docId,
                    observedUrl: pageUrl,
                    reasoning: 'Click Editorial',
                    requiresApproval: false,
                    confidenceScore: 0.95,
                    impactLevel: 'low'
                })""",
                [ed_el["nexusId"], doc_id, page.url],
            )
            assert ed_res["payload"]["success"] is True
            assert ed_res["payload"]["verifiedStateChange"] == "TAB_SELECTED"
            assert page.evaluate("() => window.__edActivations") == 1

            # 4. Pointerdown-activated tab with 150ms delayed React state & panel reveal
            delayed_res = page.evaluate(
                """([nexusId, docId, pageUrl]) => window.__execNexus({
                    actionId: 'act-delayed',
                    actionType: 'CLICK',
                    targetNexusId: nexusId,
                    observedDocumentId: docId,
                    observedUrl: pageUrl,
                    reasoning: 'Click Solutions',
                    requiresApproval: false,
                    confidenceScore: 0.95,
                    impactLevel: 'low'
                })""",
                [delayed_el["nexusId"], doc_id, page.url],
            )
            assert delayed_res["payload"]["success"] is True
            assert delayed_res["payload"]["verifiedStateChange"] in ("TAB_SELECTED", "TAB_PANEL_ACTIVATED")
        finally:
            browser.close()


def test_click_rejects_unrelated_sibling_tab_mutation_and_handles_mixed_handlers():
    """
    Verifies:
    1. An unrelated sibling tab changing class while the clicked target remains
       unselected is rejected (does not falsely report TAB_SELECTED).
    2. Mixed pointerdown + mousedown + click handlers where pointerdown activates
       synchronously skip redundant .click().
    """
    assert CONTENT_SCRIPT.is_file()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.set_content("""
                <html>
                <body>
                    <div role="tablist" class="flexlayout__tabset_tabbar_inner_top" style="display:flex;cursor:pointer;">
                        <div id="tab-a" role="tab" aria-selected="true" class="flexlayout__tab_button flexlayout__tab_button--selected" data-layout-path="/ts0/tb0" style="cursor:pointer;">Tab A</div>
                        <div id="tab-b" role="tab" aria-selected="false" class="flexlayout__tab_button flexlayout__tab_button--unselected" data-layout-path="/ts0/tb1" style="cursor:pointer;">Tab B</div>
                        <div id="tab-mixed" role="tab" aria-selected="false" class="flexlayout__tab_button flexlayout__tab_button--unselected" data-layout-path="/ts0/tb2" style="cursor:pointer;">Tab Mixed</div>
                    </div>
                </body>
                </html>
            """)

            page.evaluate("""
                () => {
                    window.__mixedCount = 0;
                    const tabA = document.getElementById('tab-a');
                    const tabB = document.getElementById('tab-b');
                    const tabMixed = document.getElementById('tab-mixed');

                    // Clicking Tab B mutates ONLY sibling Tab A, leaving Tab B unselected
                    tabB.addEventListener('mousedown', () => {
                        tabA.setAttribute('data-sibling-ping', '1');
                        tabA.classList.toggle('sibling-flash');
                    });

                    // Mixed pointerdown + click where pointerdown activates synchronously
                    tabMixed.addEventListener('pointerdown', () => {
                        window.__mixedCount += 1;
                        tabMixed.setAttribute('aria-selected', 'true');
                        tabMixed.classList.remove('flexlayout__tab_button--unselected');
                        tabMixed.classList.add('flexlayout__tab_button--selected');
                    });
                    tabMixed.addEventListener('click', () => {
                        window.__mixedCount += 1;
                    });
                }
            """)

            page.add_script_tag(content=CHROME_RUNTIME_STUB)
            page.add_script_tag(path=str(CONTENT_SCRIPT))

            scan_res = page.evaluate("() => window.__scanNexus()")
            doc_id = scan_res["payload"]["documentId"]
            elements = scan_res["payload"]["elements"]

            tab_b = next(el for el in elements if el["accessibleName"] == "Tab B")
            tab_mixed = next(el for el in elements if el["accessibleName"] == "Tab Mixed")

            # Sibling mutation alone without selecting Tab B must fail
            sibling_res = page.evaluate(
                """([nexusId, docId, pageUrl]) => window.__execNexus({
                    actionId: 'act-sibling',
                    actionType: 'CLICK',
                    targetNexusId: nexusId,
                    observedDocumentId: docId,
                    observedUrl: pageUrl,
                    reasoning: 'Click Tab B',
                    requiresApproval: false,
                    confidenceScore: 0.95,
                    impactLevel: 'low'
                })""",
                [tab_b["nexusId"], doc_id, page.url],
            )
            assert sibling_res["payload"]["success"] is False

            # Sync pointerdown activation skips redundant .click()
            mixed_res = page.evaluate(
                """([nexusId, docId, pageUrl]) => window.__execNexus({
                    actionId: 'act-mixed',
                    actionType: 'CLICK',
                    targetNexusId: nexusId,
                    observedDocumentId: docId,
                    observedUrl: pageUrl,
                    reasoning: 'Click Tab Mixed',
                    requiresApproval: false,
                    confidenceScore: 0.95,
                    impactLevel: 'low'
                })""",
                [tab_mixed["nexusId"], doc_id, page.url],
            )
            assert mixed_res["payload"]["success"] is True
            assert mixed_res["payload"]["verifiedStateChange"] == "TAB_SELECTED"
            assert page.evaluate("() => window.__mixedCount") == 1
        finally:
            browser.close()


def test_click_tab_detachment_hidden_panel_and_panel_activation_cases():
    """
    Verifies:
    1. Target detaching from DOM without URL/selection/panel activation fails.
    2. Associated panel remaining hidden (with unselected tab) fails.
    3. Intended tab becoming selected while its panel remains hidden returns TAB_SELECTED.
    4. Replaced/revealed associated panel becoming visible returns TAB_PANEL_ACTIVATED.
    """
    assert CONTENT_SCRIPT.is_file()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.set_content("""
                <html>
                <body>
                    <div role="tablist" class="flexlayout__tabset_tabbar_inner_top" style="display:flex;cursor:pointer;">
                        <div id="tab-detach" role="tab" aria-selected="false" class="flexlayout__tab_button flexlayout__tab_button--unselected" data-layout-path="/ts0/tb0" style="cursor:pointer;">Detach Tab</div>
                        <div id="tab-still-hidden" role="tab" aria-selected="false" aria-controls="panel-still-hidden" class="flexlayout__tab_button flexlayout__tab_button--unselected" data-layout-path="/ts0/tb1" style="cursor:pointer;">Hidden Panel Tab</div>
                        <div id="tab-sel-only" role="tab" aria-selected="false" aria-controls="panel-sel-only" class="flexlayout__tab_button flexlayout__tab_button--unselected" data-layout-path="/ts0/tb2" style="cursor:pointer;">Selected Only Tab</div>
                        <div id="tab-panel-reveal" role="tab" aria-controls="panel-reveal" class="flexlayout__tab_button" data-layout-path="/ts0/tb3" style="cursor:pointer;">Panel Reveal Tab</div>
                    </div>
                    <div id="panel-still-hidden" style="display:none;">Still Hidden</div>
                    <div id="panel-sel-only" style="display:none;">Sel Only Panel</div>
                    <div id="panel-reveal" style="display:none;">Old Hidden Panel</div>
                </body>
                </html>
            """)

            page.evaluate("""
                () => {
                    document.getElementById('tab-detach').addEventListener('mousedown', (e) => {
                        e.currentTarget.remove();
                    });
                    // tab-still-hidden leaves panel hidden and tab unselected
                    document.getElementById('tab-sel-only').addEventListener('mousedown', (e) => {
                        e.currentTarget.setAttribute('aria-selected', 'true');
                        e.currentTarget.classList.remove('flexlayout__tab_button--unselected');
                        e.currentTarget.classList.add('flexlayout__tab_button--selected');
                    });
                    // tab-panel-reveal replaces the hidden panel with a fresh visible node sharing the same ID
                    document.getElementById('tab-panel-reveal').addEventListener('mousedown', () => {
                        const oldPanel = document.getElementById('panel-reveal');
                        const freshPanel = document.createElement('div');
                        freshPanel.id = 'panel-reveal';
                        freshPanel.textContent = 'Revealed Content';
                        oldPanel.replaceWith(freshPanel);
                    });
                }
            """)

            page.add_script_tag(content=CHROME_RUNTIME_STUB)
            page.add_script_tag(path=str(CONTENT_SCRIPT))

            scan_res = page.evaluate("() => window.__scanNexus()")
            doc_id = scan_res["payload"]["documentId"]
            elements = scan_res["payload"]["elements"]

            el_detach = next(el for el in elements if el["accessibleName"] == "Detach Tab")
            el_still_hidden = next(el for el in elements if el["accessibleName"] == "Hidden Panel Tab")
            el_sel_only = next(el for el in elements if el["accessibleName"] == "Selected Only Tab")
            el_panel_reveal = next(el for el in elements if el["accessibleName"] == "Panel Reveal Tab")

            # 1. Target detached without URL/selection/panel activation -> must fail
            r1 = page.evaluate(
                """([nid, did, url]) => window.__execNexus({
                    actionId: 'a1', actionType: 'CLICK', targetNexusId: nid,
                    observedDocumentId: did, observedUrl: url,
                    reasoning: 'detach', requiresApproval: false, confidenceScore: 0.9, impactLevel: 'low'
                })""",
                [el_detach["nexusId"], doc_id, page.url],
            )
            assert r1["payload"]["success"] is False

            # 2. Panel remains hidden and tab unselected -> must fail
            r2 = page.evaluate(
                """([nid, did, url]) => window.__execNexus({
                    actionId: 'a2', actionType: 'CLICK', targetNexusId: nid,
                    observedDocumentId: did, observedUrl: url,
                    reasoning: 'still hidden', requiresApproval: false, confidenceScore: 0.9, impactLevel: 'low'
                })""",
                [el_still_hidden["nexusId"], doc_id, page.url],
            )
            assert r2["payload"]["success"] is False

            # 3. Tab selected while its panel remains hidden -> must report TAB_SELECTED
            r3 = page.evaluate(
                """([nid, did, url]) => window.__execNexus({
                    actionId: 'a3', actionType: 'CLICK', targetNexusId: nid,
                    observedDocumentId: did, observedUrl: url,
                    reasoning: 'selected only', requiresApproval: false, confidenceScore: 0.9, impactLevel: 'low'
                })""",
                [el_sel_only["nexusId"], doc_id, page.url],
            )
            assert r3["payload"]["success"] is True
            assert r3["payload"]["verifiedStateChange"] == "TAB_SELECTED"

            # 4. Replaced/revealed associated panel -> must report TAB_PANEL_ACTIVATED
            r4 = page.evaluate(
                """([nid, did, url]) => window.__execNexus({
                    actionId: 'a4', actionType: 'CLICK', targetNexusId: nid,
                    observedDocumentId: did, observedUrl: url,
                    reasoning: 'panel reveal', requiresApproval: false, confidenceScore: 0.9, impactLevel: 'low'
                })""",
                [el_panel_reveal["nexusId"], doc_id, page.url],
            )
            assert r4["payload"]["success"] is True
            assert r4["payload"]["verifiedStateChange"] == "TAB_PANEL_ACTIVATED"
        finally:
            browser.close()
