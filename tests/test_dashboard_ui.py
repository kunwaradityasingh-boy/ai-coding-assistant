import re
import pytest
from apps.dashboard.app import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


def test_dashboard_index_route(client):
    """Test that the dashboard index page loads successfully with all essential elements."""
    response = client.get("/")
    assert response.status_code == 200
    html = response.data.decode("utf-8")

    # 1. Asset links with cache busters
    assert 'href="/static/css/style.css?v=' in html
    assert 'src="/static/js/app.js?v=' in html

    # 2. Header and language selection
    assert 'id="languageSelect"' in html
    assert 'id="sampleSelect"' in html
    assert "Python 3.11" in html
    assert "Java 17" in html
    assert "Docker Sandbox" in html

    # 3. Code Editor components
    assert 'id="activeFileTab"' in html
    assert 'id="fileName"' in html
    assert 'id="lineNumbers"' in html
    assert 'id="codeInput"' in html
    assert 'id="runButton"' in html
    assert 'id="analyzeButton"' in html
    assert 'id="loading"' in html
    assert 'id="loadingMessage"' in html

    # 4. Result Tab Bar
    assert 'id="tabConsoleBtn"' in html
    assert 'id="tabReviewBtn"' in html
    assert 'id="tabTutorBtn"' in html
    assert 'id="tabFixBtn"' in html

    # 5. Result Viewport Panels
    assert 'id="panelConsole"' in html
    assert 'id="panelReview"' in html
    assert 'id="panelTutor"' in html
    assert 'id="panelFix"' in html

    # 6. Console telemetry
    assert 'id="telemetryLang"' in html
    assert 'id="telemetryStatus"' in html
    assert 'id="telemetryCode"' in html
    assert 'id="consoleOutput"' in html

    # 7. Code Review components
    assert 'id="reviewSourceBadge"' in html
    assert 'id="summaryText"' in html
    assert 'id="issuesList"' in html
    assert 'id="positiveList"' in html

    # 8. Beginner Tutor components
    assert 'id="conceptBadge"' in html
    assert 'id="explanationText"' in html
    assert 'id="hintsAccordion"' in html
    assert 'id="nextStepText"' in html

    # 9. Fix & Verify components
    assert 'id="fixExplanationText"' in html
    assert 'id="fixCodeContainer"' in html
    assert 'id="fixedCodeView"' in html
    assert 'id="verificationBox"' in html
    assert 'id="verificationContent"' in html

    # 10. Cache control headers
    assert "no-cache" in response.headers.get("Cache-Control", "")


def test_dashboard_static_css_serving(client):
    """Test that style.css is served with correct headers and valid CSS content."""
    response = client.get("/static/css/style.css")
    assert response.status_code == 200
    assert "text/css" in response.content_type
    css = response.data.decode("utf-8")
    assert len(css) > 5000
    assert ":root" in css
    assert ".ide-workspace" in css
    assert ".editor-surface" in css
    assert ".results-tabbar" in css
    assert ".diagnostic-card" in css


def test_dashboard_static_js_serving(client):
    """Test that app.js is served with correct headers and required script functions."""
    response = client.get("/static/js/app.js")
    assert response.status_code == 200
    js = response.data.decode("utf-8")
    assert len(js) > 5000
    assert "function handleLanguageChange()" in js
    assert "async function runCode()" in js
    assert "async function analyzeCode()" in js
    assert "function switchTab(" in js
    assert "function applyFixedCode()" in js


def test_dashboard_html_and_css_selectors_consistency(client):
    """Regression test ensuring every HTML class has corresponding CSS definitions."""
    response = client.get("/")
    html = response.data.decode("utf-8")

    css_response = client.get("/static/css/style.css")
    css = css_response.data.decode("utf-8")

    # Extract all classes used in HTML
    html_classes = set()
    for match in re.findall(r'class=["\']([^"\']+)["\']', html):
        for c in match.split():
            html_classes.add(c)

    # Extract all class selectors in CSS
    css_classes = set(re.findall(r"\.([a-zA-Z0-9_-]+)", css))

    missing = html_classes - css_classes
    assert not missing, f"HTML classes missing from style.css: {missing}"


def test_dashboard_js_dom_ids_exist_in_html(client):
    """Regression test ensuring every getElementById call in app.js exists in index.html."""
    response = client.get("/")
    html = response.data.decode("utf-8")

    js_response = client.get("/static/js/app.js")
    js = js_response.data.decode("utf-8")

    js_ids = set(re.findall(r"getElementById\(['\"]([a-zA-Z0-9_-]+)['\"]\)", js))
    html_ids = set(re.findall(r'id=["\']([a-zA-Z0-9_-]+)["\']', html))

    missing = js_ids - html_ids
    assert not missing, f"DOM IDs queried by app.js missing from index.html: {missing}"


def test_dashboard_css_brace_balance(client):
    """Verify that CSS file has balanced curly braces (no syntax truncations)."""
    css_response = client.get("/static/css/style.css")
    css = css_response.data.decode("utf-8")
    open_count = css.count("{")
    close_count = css.count("}")
    assert open_count == close_count, f"Unbalanced braces in style.css: {open_count} != {close_count}"


def test_dashboard_mode_selector_elements(client):
    """Verify presence of mode selector and status badge in index.html."""
    response = client.get("/")
    html = response.data.decode("utf-8")

    assert 'id="aiModeSelect"' in html
    assert 'id="aiModeDot"' in html
    assert 'id="aiModeDisplay"' in html
    assert 'id="aiModeStatusPill"' in html
    assert 'value="auto"' in html
    assert 'value="online"' in html
    assert 'value="offline"' in html


def test_dashboard_offline_fonts_zero_external_cdn(client):
    """Verify that Google Fonts CDN links are completely removed for offline capability."""
    response = client.get("/")
    html = response.data.decode("utf-8")

    assert "fonts.googleapis.com" not in html
    assert "fonts.gstatic.com" not in html

    css_response = client.get("/static/css/style.css")
    css = css_response.data.decode("utf-8")
    assert "system-ui" in css
    assert "font-size-adjust: from-font" in css


def test_dashboard_app_js_mode_handling(client):
    """Verify that app.js properly extracts and sends mode in payload."""
    js_response = client.get("/static/js/app.js")
    js = js_response.data.decode("utf-8")

    assert "function handleModeChange()" in js
    assert 'const mode = aiModeSelect ? aiModeSelect.value : "auto";' in js
    assert "body: JSON.stringify({ code, language, mode })" in js
    assert "Gemini AI (Cloud)" in js
    assert "Ollama AI (Local)" in js


def test_dashboard_mode_api_payload_contract(monkeypatch):
    """Verify end-to-end that mode parameter flows cleanly through the API."""
    from apps.api.main import app as api_app
    from src.review.review_service import ReviewService
    from tests.test_review_service_modes import FakeLocalReviewer, SpyAIReviewer

    gemini_spy = SpyAIReviewer(source="gemini")
    ollama_spy = SpyAIReviewer(source="ollama", summary="Ollama Clean")

    mock_service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=gemini_spy,
        ollama_reviewer=ollama_spy,
        mode="auto",
    )
    monkeypatch.setitem(api_app.config, "REVIEW_SERVICE", mock_service)
    api_client = api_app.test_client()

    # 1. Test offline payload
    res = api_client.post(
        "/analyze",
        json={"code": "x = 42\n", "language": "python", "mode": "offline"},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert data["mode"] == "offline"
    assert data["review"]["source"] == "ollama"
    assert gemini_spy.called is False

    # 2. Test online payload
    res = api_client.post(
        "/analyze",
        json={"code": "x = 42\n", "language": "python", "mode": "online"},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert data["mode"] == "online"
    assert data["review"]["source"] == "gemini"
    assert gemini_spy.called is True
