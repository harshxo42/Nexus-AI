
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
