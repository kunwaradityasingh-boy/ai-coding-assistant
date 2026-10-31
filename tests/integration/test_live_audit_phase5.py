"""Phase 5 End-to-End Live Verification and Audit Suite.

Tests live API endpoints, live Docker execution, live Ollama offline reviews,
security sandbox isolation, and zero-CDN dashboard serving.
"""

import json
import subprocess
import urllib.error
import urllib.request
import pytest

from src.review.review_service import ReviewService
from src.schemas.evidence import CodeEvidence
from tests.test_review_service_modes import FakeLocalReviewer, SpyAIReviewer


def is_docker_available() -> bool:
    try:
        proc = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            timeout=2,
        )
        return proc.returncode == 0
    except Exception:
        return False


def _post_json(url: str, payload: dict) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return res.status, json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))
    except (urllib.error.URLError, ConnectionError, OSError) as err:
        pytest.skip(f"Live server at {url} is not running: {err}")


# =========================================================================
# 1. LIVE DOCKER SANDBOX EXECUTION (PYTHON & JAVA)
# =========================================================================

def test_live_docker_python_execution():
    """Verify live Python execution in Docker container on port 5000."""
    status, data = _post_json(
        "http://127.0.0.1:5000/run",
        {"code": "print('Python Docker Live Test: OK')", "language": "python"},
    )
    assert status == 200
    if not is_docker_available():
        assert data["success"] is False
        assert "Code execution sandbox is currently unavailable." in data["stderr"]
        assert data["infrastructure_error"] is True
        return

    assert data["success"] is True
    assert "Python Docker Live Test: OK" in data["stdout"]
    assert data["return_code"] == 0
    assert data["timed_out"] is False


def test_live_docker_java_execution():
    """Verify live Java compilation and execution in Docker container."""
    java_code = (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        "        System.out.println(\"Java Docker Live Test: OK\");\n"
        "    }\n"
        "}\n"
    )
    status, data = _post_json(
        "http://127.0.0.1:5000/run",
        {"code": java_code, "language": "java"},
    )
    assert status == 200
    if not is_docker_available():
        assert data["success"] is False
        assert "Code execution sandbox is currently unavailable." in data["stderr"]
        assert data["infrastructure_error"] is True
        return

    assert data["success"] is True
    assert "Java Docker Live Test: OK" in data["stdout"]
    assert data["return_code"] == 0
    assert data["timed_out"] is False


# =========================================================================
# 2. DOCKER SECURITY CONTAINMENT CONTROLS
# =========================================================================

def test_live_docker_network_isolation():
    """Verify that network access inside Docker is blocked (--network none)."""
    network_probe_code = (
        "import socket\n"
        "try:\n"
        "    s = socket.create_connection(('8.8.8.8', 53), timeout=2)\n"
        "    print('UNEXPECTED: Network is accessible!')\n"
        "except Exception as e:\n"
        "    print(f'EXPECTED: Network is blocked: {type(e).__name__}')\n"
    )
    status, data = _post_json(
        "http://127.0.0.1:5000/run",
        {"code": network_probe_code, "language": "python"},
    )
    assert status == 200
    if not is_docker_available():
        assert data["success"] is False
        assert "Code execution sandbox is currently unavailable." in data["stderr"]
        assert data["infrastructure_error"] is True
        return

    assert "EXPECTED: Network is blocked" in data["stdout"]
    assert "UNEXPECTED" not in data["stdout"]


def test_live_docker_readonly_rootfs():
    """Verify that container filesystem is read-only (--read-only)."""
    readonly_probe_code = (
        "try:\n"
        "    with open('/root_test.txt', 'w') as f:\n"
        "        f.write('fail')\n"
        "    print('UNEXPECTED: Write succeeded!')\n"
        "except OSError as e:\n"
        "    print(f'EXPECTED: Read-only filesystem: {type(e).__name__}')\n"
    )
    status, data = _post_json(
        "http://127.0.0.1:5000/run",
        {"code": readonly_probe_code, "language": "python"},
    )
    assert status == 200
    if not is_docker_available():
        assert data["success"] is False
        assert "Code execution sandbox is currently unavailable." in data["stderr"]
        assert data["infrastructure_error"] is True
        return

    assert "EXPECTED: Read-only filesystem" in data["stdout"]
    assert "UNEXPECTED" not in data["stdout"]


# =========================================================================
# 3. LIVE OFFLINE CODE REVIEW WITH LOCAL OLLAMA
# =========================================================================

def test_live_offline_code_review_with_ollama():
    """Verify live code review via local Ollama in offline mode."""
    code = (
        "def compute_ratio(a, b):\n"
        "    return a / b\n"
        "\n"
        "print(compute_ratio(10, 0))\n"
    )
    status, data = _post_json(
        "http://127.0.0.1:5000/analyze",
        {"code": code, "language": "python", "mode": "offline"},
    )
    assert status == 200
    assert data["success"] is True
    assert data["mode"] == "offline"
    # When Ollama is active, source is "ollama"; if unavailable, "local-fallback"
    assert data["review"]["source"] in ("ollama", "local-fallback", "local")
    assert len(data["review"]["summary"]) > 0
    # Also verify tutor and fixer work offline
    assert data["tutor"]["concept"] is not None
    assert data["fix"]["success"] is True
    assert data["verification"] is not None
    if not is_docker_available():
        assert data["verification"]["success"] is False
        assert "Execution sandbox unavailable." in data["verification"]["errors"]
    else:
        assert data["verification"]["success"] is True


# =========================================================================
# 4. OFFLINE MODE STRICT ZERO-EGRESS & OLLAMA UNAVAILABILITY FALLBACK
# =========================================================================

def test_offline_mode_ollama_unavailable_falls_back_to_local_rules():
    """Verify deterministic fallback when Ollama is unreachable without touching Gemini."""
    from src.review.ollama_client import OllamaClient
    from src.review.ollama_reviewer import OllamaReviewer

    # Configure OllamaReviewer pointing to unreachable port 11439
    unreachable_client = OllamaClient(
        base_url="http://127.0.0.1:11439",
        model="qwen2.5:3b",
        timeout=1.0,
    )
    unreachable_reviewer = OllamaReviewer(client=unreachable_client)

    gemini_spy = SpyAIReviewer(source="gemini")
    fake_local = FakeLocalReviewer()

    service = ReviewService(
        local_reviewer=fake_local,
        ai_reviewer=gemini_spy,
        ollama_reviewer=unreachable_reviewer,
        mode="offline",
    )

    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result=None,
        runtime_error=None,
    )

    result = service.review("x = 10\n", evidence)

    # Must fall back gracefully to local
    assert result.source == "local-fallback"
    assert result.summary == "Deterministic local review"
    # CRITICAL: Gemini must strictly never be called
    assert gemini_spy.called is False
    assert gemini_spy.call_count == 0


# =========================================================================
# 5. ONLINE MODE HONEST FAILURE HANDLING
# =========================================================================

def test_online_mode_failure_handling_returns_502():
    """Verify online mode failure is reported honestly without silent degradation."""
    from apps.api.main import app as api_app
    from tests.test_review_service_modes import FailingAIReviewer

    failing_gemini = FailingAIReviewer("Simulated Gemini 503 Outage")
    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=failing_gemini,
        mode="online",
    )

    client = api_app.test_client()
    with pytest.MonkeyPatch.context() as mp:
        mp.setitem(api_app.config, "REVIEW_SERVICE", service)
        response = client.post(
            "/analyze",
            json={"code": "x = 10\n", "mode": "online"},
        )
        assert response.status_code == 502
        data = response.get_json()
        assert data["success"] is False
        assert "Simulated Gemini 503 Outage" in data["error"]


# =========================================================================
# 6. DASHBOARD ZERO-CDN SERVING & SYSTEM FONTS
# =========================================================================

def test_dashboard_zero_external_cdn_requests():
    """Verify dashboard HTML and CSS have zero external CDN dependencies."""
    # 1. Fetch live dashboard HTML
    try:
        with urllib.request.urlopen("http://127.0.0.1:5001/", timeout=5) as res:
            assert res.status == 200
            html = res.read().decode("utf-8")
    except (urllib.error.URLError, ConnectionError, OSError) as err:
        pytest.skip(f"Live dashboard server at http://127.0.0.1:5001/ is not running: {err}")

    # Prove no external CDN links exist
    assert "fonts.googleapis.com" not in html
    assert "fonts.gstatic.com" not in html
    assert "cdnjs.cloudflare.com" not in html
    assert "cdn.jsdelivr.net" not in html
    assert "unpkg.com" not in html

    # Prove mode selector and pills exist in live DOM
    assert 'id="aiModeSelect"' in html
    assert 'id="aiModeStatusPill"' in html
    assert 'id="aiModeDot"' in html
    assert 'id="aiModeDisplay"' in html

    # 2. Fetch live CSS
    try:
        with urllib.request.urlopen("http://127.0.0.1:5001/static/css/style.css", timeout=5) as res:
            assert res.status == 200
            css = res.read().decode("utf-8")
    except (urllib.error.URLError, ConnectionError, OSError) as err:
        pytest.skip(f"Live dashboard CSS endpoint is not running: {err}")

    assert "--font-ui: system-ui" in css
    assert "font-size-adjust: from-font" in css
    assert ".mode-auto" in css
    assert ".mode-online" in css
    assert ".mode-offline" in css
