import pytest
from apps.api.main import app
from src.review.local_reviewer import LocalReviewer
from src.review.review_service import ReviewService


@pytest.fixture(autouse=True)
def isolate_api_tests(monkeypatch):
    """Isolate API unit tests from live Gemini network calls.

    Ensures unit tests run deterministically offline using LocalReviewer,
    preventing non-deterministic failures or external API calls regardless
    of whether a live GEMINI_API_KEY exists in .env.
    """
    offline_service = ReviewService(local_reviewer=LocalReviewer())
    offline_service.ai_reviewer = None
    offline_service.ollama_reviewer = None
    monkeypatch.setitem(app.config, "REVIEW_SERVICE", offline_service)
    yield
    app.config.pop("RUNNER", None)
    app.config.pop("REVIEW_SERVICE", None)


def test_api_defaults_to_run_python_code(monkeypatch):
    called_with = []

    def mock_run_python_code(code):
        called_with.append(code)
        return {
            "success": True,
            "return_code": 0,
            "stdout": "default runner output\n",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }

    monkeypatch.delitem(app.config, "RUNNER", raising=False)
    monkeypatch.setattr("apps.api.main.run_python_code", mock_run_python_code)

    assert app.config.get("RUNNER") is None
    client = app.test_client()

    run_response = client.post(
        "/run",
        json={"code": "print('hello from default runner')"},
    )
    assert run_response.status_code == 200
    run_data = run_response.get_json()
    assert run_data["success"] is True
    assert run_data["stdout"] == "default runner output\n"
    assert len(called_with) == 1

    analyze_response = client.post(
        "/analyze",
        json={"code": "x = 10\nprint(x)\n"},
    )
    assert analyze_response.status_code == 200
    analyze_data = analyze_response.get_json()
    assert analyze_data["success"] is True
    assert len(called_with) >= 2


def test_analyze_runtime_error(monkeypatch):
    def fake_runner(code):
        if "x / y" in code and "if" not in code:
            return {
                "success": False,
                "return_code": 1,
                "stdout": "",
                "stderr": (
                    'Traceback (most recent call last):\n'
                    '  File "code.py", line 3, in <module>\n'
                    '    print(x / y)\n'
                    'ZeroDivisionError: division by zero'
                ),
                "timed_out": False,
                "infrastructure_error": False,
            }
        return {
            "success": True,
            "return_code": 0,
            "stdout": "",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }

    monkeypatch.setitem(app.config, "RUNNER", fake_runner)
    client = app.test_client()

    response = client.post(
        "/analyze",
        json={"code": """x = 10
y = 0
print(x / y)
"""},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is True
    assert isinstance(data["review"]["summary"], str)
    assert data["review"]["summary"].strip()

    runtime_issues = [
        issue
        for issue in data["review"]["issues"]
        if issue["category"] == "runtime"
    ]

    assert len(runtime_issues) == 1
    assert runtime_issues[0]["line"] == 3

    runtime_message = runtime_issues[0]["message"].lower()

    assert "zero" in runtime_message
    assert "division" in runtime_message

    assert data["fix"]["success"] is True
    assert data["fix"]["fixed_code"] is not None
    assert data["verification"] is not None
    assert data["verification"]["success"] is True
    assert data["verification"]["syntax_valid"] is True
    assert data["verification"]["runtime_success"] is True


def test_analyze_clean_code(monkeypatch):
    runner_called = False

    def fake_runner(code):
        nonlocal runner_called
        runner_called = True
        return {
            "success": True,
            "return_code": 0,
            "stdout": "42\n",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }

    monkeypatch.setitem(app.config, "RUNNER", fake_runner)
    client = app.test_client()

    response = client.post(
        "/analyze",
        json={"code": "x = 42\nprint(x)\n"},
    )

    assert response.status_code == 200
    data = response.get_json()

    assert data["success"] is True
    assert runner_called is True
    assert data["review"]["issues"] == []
    assert len(data["review"]["positive_points"]) >= 1
    assert "successfully" in data["review"]["positive_points"][-1]
    assert data["tutor"]["concept"] == "Code reasoning"

    assert data["fix"]["success"] is False
    assert data["fix"]["fixed_code"] is None
    assert data["verification"] is None


def test_analyze_syntax_error(monkeypatch):
    runner_called = False

    def fake_runner(code):
        nonlocal runner_called
        runner_called = True
        return {
            "success": True,
            "return_code": 0,
            "stdout": "",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }

    monkeypatch.setitem(app.config, "RUNNER", fake_runner)
    client = app.test_client()

    response = client.post(
        "/analyze",
        json={"code": "x = 10\nif x\n"},
    )

    assert response.status_code == 200
    data = response.get_json()

    assert data["success"] is True
    assert runner_called is False

    syntax_issues = [
        issue
        for issue in data["review"]["issues"]
        if issue["category"] == "syntax"
    ]
    assert len(syntax_issues) == 1
    assert syntax_issues[0]["severity"] == "error"

    assert data["tutor"]["concept"] == "Python syntax"
    assert data["fix"]["success"] is False
    assert data["fix"]["fixed_code"] is None
    assert data["verification"] is None


def test_run_successful_execution(monkeypatch):
    def fake_runner(_):
        return {
            "success": True,
            "return_code": 0,
            "stdout": "123\n",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }
    monkeypatch.setitem(app.config, "RUNNER", fake_runner)
    client = app.test_client()

    response = client.post(
        "/run",
        json={"code": "print(123)"},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is True
    assert data["stdout"] == "123\n"
    assert data["stderr"] == ""
    assert data["return_code"] == 0
    assert data["timed_out"] is False


def test_run_runtime_error(monkeypatch):
    def fake_runner(_):
        return {
            "success": False,
            "return_code": 1,
            "stdout": "",
            "stderr": "ZeroDivisionError: division by zero",
            "timed_out": False,
            "infrastructure_error": False,
        }
    monkeypatch.setitem(app.config, "RUNNER", fake_runner)
    client = app.test_client()

    response = client.post(
        "/run",
        json={"code": "print(1 / 0)"},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is False
    assert "ZeroDivisionError" in data["stderr"]
    assert "division by zero" in data["stderr"]
    assert data["timed_out"] is False


def test_run_rejects_empty_code(monkeypatch):
    runner_called = False

    def fake_runner(_):
        nonlocal runner_called
        runner_called = True
        return {
            "success": True,
            "return_code": 0,
            "stdout": "",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }

    monkeypatch.setitem(app.config, "RUNNER", fake_runner)
    client = app.test_client()

    response = client.post(
        "/run",
        json={"code": ""},
    )

    assert response.status_code == 400

    data = response.get_json()

    assert data["success"] is False
    assert data["error"] == "Code cannot be empty."
    assert runner_called is False


def test_run_timeout(monkeypatch):
    def fake_runner(_):
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": "Execution timed out.",
            "timed_out": True,
            "infrastructure_error": False,
        }
    monkeypatch.setitem(app.config, "RUNNER", fake_runner)
    client = app.test_client()

    response = client.post(
        "/run",
        json={"code": "while True: pass"},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is False
    assert data["timed_out"] is True
    assert data["stderr"] == "Execution timed out."


def test_run_infrastructure_error(monkeypatch):
    def fake_runner(_):
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": "Code execution sandbox is currently unavailable.",
            "timed_out": False,
            "infrastructure_error": True,
        }
    monkeypatch.setitem(app.config, "RUNNER", fake_runner)
    client = app.test_client()

    response = client.post(
        "/run",
        json={"code": "print(123)"},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is False
    assert "sandbox is currently unavailable" in data["stderr"].lower()
    assert data["timed_out"] is False


def test_health_endpoint():
    client = app.test_client()
    response = client.get("/health")
    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "healthy"


def test_rate_limiting_enforcement(monkeypatch):
    from apps.api.main import _rate_limit_store
    _rate_limit_store.clear()

    monkeypatch.setitem(app.config, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setitem(app.config, "RATE_LIMIT_PER_MINUTE", 3)

    client = app.test_client()

    # First 3 requests pass rate limiter (may return 400 for empty code, but not 429)
    for _ in range(3):
        res = client.post("/run", json={"code": ""})
        assert res.status_code == 400

    # 4th request exceeds limit and must receive 429
    res = client.post("/run", json={"code": ""})
    assert res.status_code == 429
    data = res.get_json()
    assert data["success"] is False
    assert "Too many requests" in data["error"]
    assert res.headers.get("Retry-After") == "60"

    # Reset store cleanly
    _rate_limit_store.clear()


def test_analyze_does_not_call_external_llm(monkeypatch):
    external_called = False

    def fake_generate_structured(*args, **kwargs):
        nonlocal external_called
        external_called = True
        raise RuntimeError("External Gemini API must not be called in unit tests!")

    monkeypatch.setattr(
        "src.review.gemini_client.GeminiClient.generate_structured",
        fake_generate_structured,
    )

    client = app.test_client()
    response = client.post(
        "/analyze",
        json={"code": "x = 10\ny = 0\nprint(x / y)\n"},
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert external_called is False


def test_cors_allowed_origin_127_0_0_1():
    client = app.test_client()
    response = client.get(
        "/health",
        headers={"Origin": "http://127.0.0.1:5001"},
    )
    assert response.status_code == 200
    assert response.headers.get("Access-Control-Allow-Origin") == "http://127.0.0.1:5001"


def test_cors_allowed_origin_localhost():
    client = app.test_client()
    response = client.get(
        "/health",
        headers={"Origin": "http://localhost:5001"},
    )
    assert response.status_code == 200
    assert response.headers.get("Access-Control-Allow-Origin") == "http://localhost:5001"


def test_cors_disallowed_origin_rejected():
    client = app.test_client()
    response = client.get(
        "/health",
        headers={"Origin": "http://evil.example.com"},
    )
    assert response.status_code == 200
    assert "Access-Control-Allow-Origin" not in response.headers


def test_cors_preflight_options_check():
    client = app.test_client()
    allowed_res = client.open(
        "/run",
        method="OPTIONS",
        headers={
            "Origin": "http://localhost:5001",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert allowed_res.status_code == 200
    assert allowed_res.headers.get("Access-Control-Allow-Origin") == "http://localhost:5001"

    disallowed_res = client.open(
        "/run",
        method="OPTIONS",
        headers={
            "Origin": "http://unauthorized.attacker.org",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "Access-Control-Allow-Origin" not in disallowed_res.headers


def test_run_code_exceeds_max_code_size(monkeypatch):
    monkeypatch.setitem(app.config, "MAX_CODE_SIZE", 100)
    client = app.test_client()
    oversized = "x = 1\n" * 50  # > 100 bytes
    response = client.post("/run", json={"code": oversized})
    assert response.status_code == 400
    data = response.get_json()
    assert data["success"] is False
    assert "exceeds maximum allowed size" in data["error"]


def test_analyze_code_exceeds_max_code_size(monkeypatch):
    monkeypatch.setitem(app.config, "MAX_CODE_SIZE", 100)
    client = app.test_client()
    oversized = "x = 1\n" * 50  # > 100 bytes
    response = client.post("/analyze", json={"code": oversized})
    assert response.status_code == 400
    data = response.get_json()
    assert data["success"] is False
    assert "exceeds maximum allowed size" in data["error"]


def test_request_too_large_413_handler():
    with app.test_request_context():
        from apps.api.main import handle_request_too_large
        res, status_code = handle_request_too_large(None)
        assert status_code == 413
        assert res.get_json()["error"] == "Request body is too large."


def test_rate_limiter_prunes_inactive_ips(monkeypatch):
    import time
    from apps.api.main import _check_rate_limit, _rate_limit_store

    _rate_limit_store.clear()
    monkeypatch.setitem(app.config, "TESTING", False)
    monkeypatch.setitem(app.config, "RATE_LIMIT_ENABLED", True)

    # Simulate an expired timestamp (> 60s ago)
    _rate_limit_store["192.168.1.100"] = [time.time() - 100.0]

    with app.test_request_context("/run", environ_base={"REMOTE_ADDR": "192.168.1.100"}):
        res = _check_rate_limit()
        assert res is None
        # Must have pruned old IP and recorded fresh timestamp
        assert "192.168.1.100" in _rate_limit_store
        assert len(_rate_limit_store["192.168.1.100"]) == 1

    _rate_limit_store.clear()


def test_cors_origins_defaults():
    from apps.api.main import _get_allowed_cors_origins
    defaults = _get_allowed_cors_origins("")
    assert "http://127.0.0.1:5001" in defaults
    assert "http://localhost:5001" in defaults
    assert len(defaults) == 2


def test_cors_origins_custom_staging():
    from apps.api.main import _get_allowed_cors_origins
    raw = "http://staging.example.com:5001, https://assistant.internal.edu"
    origins = _get_allowed_cors_origins(raw)
    assert "http://127.0.0.1:5001" in origins
    assert "http://localhost:5001" in origins
    assert "http://staging.example.com:5001" in origins
    assert "https://assistant.internal.edu" in origins
    assert len(origins) == 4


def test_cors_origins_rejects_wildcard_and_malformed():
    from apps.api.main import _get_allowed_cors_origins
    raw = "*, http://valid.example.com:5001, not-a-valid-url, ftp://evil.com, http://bad.com/path"
    origins = _get_allowed_cors_origins(raw)
    assert "*" not in origins
    assert "not-a-valid-url" not in origins
    assert "ftp://evil.com" not in origins
    assert "http://bad.com/path" not in origins
    assert "http://valid.example.com:5001" in origins
    assert "http://127.0.0.1:5001" in origins
    assert "http://localhost:5001" in origins
    assert len(origins) == 3
