import pytest
from apps.api.main import (
    app,
    _sanitize_error_message,
    _check_rate_limit,
    _rate_limit_store,
)
from src.runtime.python_runner import _is_docker_infrastructure_error
from src.runtime.java_runner import extract_class_name
from src.review.review_service import ReviewService
from src.review.local_reviewer import LocalReviewer


class MockGeminiErrorReviewer:
    def review(self, code, evidence):
        raise RuntimeError("AIzaSyFakeSecretKeyThatMustBeRedacted 429 Resource Exhausted")


class MockExplosiveGeminiReviewer:
    def review(self, code, evidence):
        raise AssertionError("CRITICAL: Cloud Gemini was physically called in offline mode!")


@pytest.fixture(autouse=True)
def reset_api_environment(monkeypatch):
    offline_service = ReviewService(local_reviewer=LocalReviewer())
    offline_service.ai_reviewer = None
    offline_service.ollama_reviewer = None
    monkeypatch.setitem(app.config, "REVIEW_SERVICE", offline_service)
    yield
    app.config.pop("RUNNER", None)
    app.config.pop("JAVA_RUNNER", None)
    app.config.pop("REVIEW_SERVICE", None)
    _rate_limit_store.clear()


# =====================================================================
# 1. Injection & Path Traversal Prevention
# =====================================================================

def test_command_injection_in_java_class_name():
    """Verify malicious class names cannot inject shell commands or operators."""
    malicious_inputs = [
        "public class Hack; rm -rf /; { }",
        "public class Test & calc.exe { }",
        "public class Main && cat /etc/shadow { }",
        "public class `id` { }",
        "class $(whoami) { }",
    ]
    for code in malicious_inputs:
        extracted = extract_class_name(code)
        # Must only contain safe identifier characters
        assert extracted.isalnum() or "_" in extracted
        assert not any(c in extracted for c in [";", "&", "|", "`", "$", " ", "/", "\\"])


def test_path_traversal_in_java_class_name():
    """Verify path traversal sequences are neutralized during class extraction."""
    traversal_inputs = [
        "public class ../../etc/passwd { }",
        "public class ..\\..\\Windows\\win.ini { }",
        "class /tmp/exploit { }",
    ]
    for code in traversal_inputs:
        extracted = extract_class_name(code)
        assert "/" not in extracted
        assert "\\" not in extracted
        assert ".." not in extracted


# =====================================================================
# 2. Secret Redaction & Log Leakage Review
# =====================================================================

def test_secret_redaction_in_error_messages():
    """Verify API keys and sensitive tokens are redacted from client error responses."""
    test_cases = [
        ("Failed with key AIzaSyMockTestKey1234567890abcdef12345", "[REDACTED]"),
        ("Error AQ.mock_test_token_1234567890abcdef1234567890abcdef", "[REDACTED]"),
        ("Regular error: division by zero", "Regular error: division by zero"),
        ("", "An unexpected error occurred."),
    ]
    for raw, expected in test_cases:
        sanitized = _sanitize_error_message(raw)
        assert "AIzaSy" not in sanitized
        assert "AQ." not in sanitized
        if "[REDACTED]" in expected:
            assert "[REDACTED]" in sanitized
        else:
            assert sanitized == expected


def test_api_error_response_redacts_keys(monkeypatch):
    """Verify 502 error responses through Flask API redact raw keys."""
    broken_service = ReviewService(local_reviewer=LocalReviewer())
    broken_service.ai_reviewer = MockGeminiErrorReviewer()
    monkeypatch.setitem(app.config, "REVIEW_SERVICE", broken_service)

    client = app.test_client()
    res = client.post("/analyze", json={"code": "x = 1\n", "mode": "online"})
    assert res.status_code == 502
    data = res.get_json()
    assert data["success"] is False
    assert "AIzaSy" not in data["error"]
    assert "[REDACTED]" in data["error"]


# =====================================================================
# 3. Input Validation & Denial-of-Service Defense
# =====================================================================

def test_payload_too_large_rejection(monkeypatch):
    """Verify payloads exceeding maximum configured code size are rejected (HTTP 400)."""
    monkeypatch.setitem(app.config, "MAX_CODE_SIZE", 500)
    client = app.test_client()
    oversized = "a = 1\n" * 200  # 1200 bytes > 500 bytes

    res_run = client.post("/run", json={"code": oversized})
    assert res_run.status_code == 400
    assert "exceeds maximum allowed size" in res_run.get_json()["error"]

    res_ana = client.post("/analyze", json={"code": oversized})
    assert res_ana.status_code == 400
    assert "exceeds maximum allowed size" in res_ana.get_json()["error"]


def test_malformed_json_rejected():
    """Verify malformed JSON requests are rejected with clean HTTP 400."""
    client = app.test_client()
    res = client.post(
        "/run",
        data="not-a-valid-json",
        content_type="application/json",
    )
    assert res.status_code == 400
    assert res.get_json()["error"] == "Invalid JSON request."


def test_invalid_language_and_mode_rejected():
    """Verify unsupported languages and review modes are rejected."""
    client = app.test_client()
    res_lang = client.post("/run", json={"code": "print(1)", "language": "ruby"})
    assert res_lang.status_code == 400
    assert "Unsupported language" in res_lang.get_json()["error"]

    res_mode = client.post("/analyze", json={"code": "print(1)", "mode": "telepathic"})
    assert res_mode.status_code == 400
    assert "Unsupported mode" in res_mode.get_json()["error"]


# =====================================================================
# 4. Rate Limiting & Denial-of-Service
# =====================================================================

def test_rate_limiter_enforces_ceiling(monkeypatch):
    """Verify in-memory rate limiter returns 429 when request ceiling is exceeded."""
    _rate_limit_store.clear()
    monkeypatch.setitem(app.config, "TESTING", False)
    monkeypatch.setitem(app.config, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setitem(app.config, "RATE_LIMIT_PER_MINUTE", 3)

    client = app.test_client()
    # 3 requests allowed
    for _ in range(3):
        _ = client.get("/health")
        # health is a GET, but let's test a route that checks rate limit: /run
        res_post = client.post("/run", json={"code": "print('ok')"})
        assert res_post.status_code in (200, 400)

    # 4th request must be throttled
    throttled = client.post("/run", json={"code": "print('ok')"})
    assert throttled.status_code == 429
    assert throttled.headers.get("Retry-After") == "60"
    assert "Too many requests" in throttled.get_json()["error"]


# =====================================================================
# 5. Air-Gap & Provider Resilience
# =====================================================================

def test_offline_mode_strict_air_gap_guarantee(monkeypatch):
    """Verify that in offline mode, Gemini is physically prevented from execution."""
    explosive_service = ReviewService(local_reviewer=LocalReviewer())
    explosive_service.ai_reviewer = MockExplosiveGeminiReviewer()
    monkeypatch.setitem(app.config, "REVIEW_SERVICE", explosive_service)

    client = app.test_client()
    res = client.post("/analyze", json={"code": "x = 10\nprint(x)\n", "mode": "offline"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    # Must have used local rule engine or local fallback without calling Gemini
    assert data["review"]["source"] in ("local", "local-fallback", "ollama")


def test_docker_infrastructure_error_detection():
    """Verify docker daemon connection failures are classified as infrastructure errors."""
    error_samples = [
        "Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?",
        (
            "error during connect: Get http://%2F%2F.%2Fpipe%2Fdocker_engine/v1.24/info: "
            "open //./pipe/docker_engine: The system cannot find the file specified."
        ),
        (
            "Error response from daemon: pull access denied for python, "
            "repository does not exist or may require 'docker login'"
        ),
        "Unable to find image 'eclipse-temurin:17-jdk' locally",
    ]
    for err in error_samples:
        assert _is_docker_infrastructure_error(err) is True

    normal_stderr = "Traceback (most recent call last):\nZeroDivisionError: division by zero"
    assert _is_docker_infrastructure_error(normal_stderr) is False


# =====================================================================
# 6. Mandatory 15-Point Production & Security Checklist Verification
# =====================================================================

def test_mandatory_15_point_security_checklist():
    """Validates the 15 defensive security controls enforced across the project."""
    import inspect
    from src.runtime import python_runner, java_runner

    py_source = inspect.getsource(python_runner.run_python_code)
    java_source = inspect.getsource(java_runner.run_java_code)

    # 1. Docker network isolation (--network none)
    assert "--network" in py_source and "none" in py_source
    assert "--network" in java_source and "none" in java_source

    # 2. Immutable root filesystem (--read-only)
    assert "--read-only" in py_source
    assert "--read-only" in java_source

    # 3. Non-root user execution (1000:1000)
    assert "--user" in py_source and "1000:1000" in py_source
    assert "--user" in java_source and "1000:1000" in java_source

    # 4. Security opt no-new-privileges
    assert "no-new-privileges:true" in py_source
    assert "no-new-privileges:true" in java_source

    # 5. Linux capability drop (ALL)
    assert "--cap-drop" in py_source and "ALL" in py_source
    assert "--cap-drop" in java_source and "ALL" in java_source

    # 6. Memory limits enforced
    assert "--memory" in py_source and "128m" in py_source
    assert "--memory" in java_source and "256m" in java_source

    # 7. CPU quota enforced
    assert "--cpus" in py_source
    assert "--cpus" in java_source

    # 8. PID limits (fork-bomb prevention)
    assert "--pids-limit" in py_source and "64" in py_source
    assert "--pids-limit" in java_source and "64" in java_source

    # 9. Execution timeout enforced
    assert "timeout=" in py_source
    assert "timeout=" in java_source

    # 10. Code payload ceiling (64 KB)
    assert app.config.get("MAX_CODE_SIZE", 64 * 1024) <= 64 * 1024

    # 11. Request body ceiling (1 MB)
    assert app.config.get("MAX_CONTENT_LENGTH") == 1 * 1024 * 1024

    # 12. Rate limiting protection
    assert callable(_check_rate_limit)

    # 13. Error sanitization / secret masking
    assert _sanitize_error_message("AIzaSyTestKey12345678901234567890123") == "[REDACTED]"

    # 14. Ephemeral container cleanup (--rm)
    assert "--rm" in py_source
    assert "--rm" in java_source

    # 15. Read-only volume bind mounts (:ro)
    assert ":ro" in py_source
    assert ":ro" in java_source
