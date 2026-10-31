# Testing Guide
## AI Coding Assistant & Code Review Agent (Python MVP)

This document provides complete instructions for executing, troubleshooting, and extending the test suites of the project.

---

## 1. Test Architecture & Strategy

The project employs a strict **two-tier testing architecture**:
1. **Offline Unit Test Suite (`tests/`)**: Fully decoupled, deterministic, fast tests executing in memory. They require zero external network calls, zero API keys, and no running Docker daemon.
2. **Integration Test Suite (`tests/integration/`)**: Separated, high-fidelity integration tests executing against real external systems (live Docker sandbox daemon and live Google Gemini API).

Pytest is configured in `pyproject.toml` to automatically ignore `tests/integration/` during default test invocations:
```toml
[tool.pytest.ini_options]
pythonpath = ["."]
testpaths = ["tests"]
addopts = "--ignore=tests/integration"
```

---

## 2. Environment Setup

### 2.1 Prerequisites
- Python 3.11.x (tested on Python 3.11.9)
- Virtual environment (`venv`) active

### 2.2 Installation
From the project root:
```powershell
# Activate your virtual environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# Install project and testing dependencies
pip install -r requirements.txt
```

---

## 3. Tier 1: Default Offline Unit Suite

The default unit test suite covers all parsers, analyzers, local reviewers, local tutors, targeted fixers, verifiers, rate limiting, and the Flask API using mock runner injection.

### 3.1 Command
```powershell
pytest -v
```

### 3.2 Test Inventory (99 Tests Across 25 Test Files)

| Test Module | Test Functions | Focus Area |
| :--- | :---: | :--- |
| `tests/test_ai_config.py` | 1 | Configuration variable presence and default model naming (`gemini-3.6-flash`). |
| `tests/test_ai_reviewer.py` | 1 | Abstract base class contract verification for `AIReviewer`. |
| `tests/test_ast_parser.py` | 2 | AST parsing for syntactically valid and invalid Python snippets. |
| `tests/test_error_parser.py` | 1 | Traceback extraction for `ZeroDivisionError` line numbers and error types. |
| `tests/test_evidence.py` | 1 | Schema integrity of `CodeEvidence` dataclass. |
| `tests/test_evidence_builder.py` | 6 | Evidence synthesis: valid code, syntax failure, runtime error, timeout, and `SandboxUnavailable` mapping. |
| `tests/test_flake8_analyzer.py` | 1 | Flake8 static analysis detecting unused imports and style violations. |
| `tests/test_gemini_client.py` | 4 | Gemini client API key validation, model name pinning, structured method presence, and error recovery. |
| `tests/test_gemini_reviewer.py` | 1 | Gemini structured review serialization and contract validation. |
| `tests/test_local_fixer.py` | 3 | AST-based zero-division fix injection, safety when no fix exists, and preservation of unaffected code. |
| `tests/test_local_reviewer.py` | 6 | Runtime error detection, clean code acceptance, `SandboxUnavailable` system-issue categorization without code blame, Python syntax positive point, Java compilation success positive point, and Java compilation error classification. |
| `tests/test_local_tutor.py` | 3 | Explanations for division by zero, syntax errors, and `SandboxUnavailable` environment guidance. |
| `tests/test_python_runner.py` | 5 | Unit tests for runner error-classification heuristics, Docker daemon offline detection, missing CLI, and subprocess timeouts. |
| `tests/test_review_result.py` | 1 | Schema integrity of `ReviewResult` and `ReviewIssue` dataclasses. |
| `tests/test_review_service.py` | 5 | AI review orchestration, graceful fallback to local review, missing key handling, and unexpected error logging. |
| `tests/test_reviewer.py` | 1 | Abstract base class contract verification for `Reviewer`. |
| `tests/test_verifier.py` | 7 | Verifier default runner assignment, clean code acceptance, syntax rejection, runtime rejection, timeout rejection, semantic mismatch rejection, and zero-division fix acceptance. |
| `tests/test_api.py` | 16 | Endpoints `/health`, `/run`, and `/analyze`: clean code, syntax errors, zero-division fix verification assertions, runner bypass, empty payload rejection, timeout handling, infrastructure outage handling, dynamic default runner dispatch, healthcheck probe, rate-limit enforcement (HTTP 429), deterministic offline LLM isolation, and CORS origin validation (`127.0.0.1:5001`, `localhost:5001`). |
| `tests/test_java_runner.py` | 6 | Java runner unit tests: class name extraction, missing Docker CLI, daemon offline detection, non-zero compiler exit, timeout handling. |
| `tests/test_java_parser.py` | 4 | Java parser unit tests: syntax valid, compilation error extraction, compiler warning extraction, empty/missing code. |
| `tests/test_java_error_parser.py` | 6 | Diagnostic parser unit tests: compiler error line/col, multi-error parsing, compiler warnings, runtime ArithmeticException, generic exception, missing error text. |
| `tests/test_java_evidence_builder.py`| 5 | Java evidence builder unit tests: clean Java program, compilation error, runtime exception, runner timeout, infrastructure failure. |
| `tests/test_java_fixer.py` | 3 | Java fixer unit tests: targeted ArithmeticException fix injection, unsupported error pass-through, syntax error pass-through. |
| `tests/test_java_verifier.py` | 4 | Java verifier unit tests: clean fix verification, compilation failure rejection, runtime failure rejection, infrastructure failure rejection. |
| `tests/test_api_java.py` | 6 | API Java multi-language dispatch: `/run` Java success, unsupported language rejection (HTTP 400), `/analyze` clean Java, compiler error, runtime exception with fix verification, sandbox unavailable. |

### 3.3 Expected Output
```text
============================= 99 passed in ~24s =============================
```

---

## 4. Tier 2: Separated Integration Suites

Integration tests are explicitly isolated from the default test run to prevent test suite fragility, external billing consumption, and dependence on external daemons.

### 4.1 Live Docker Sandbox Suite (16 Live Scenarios Across Python & Java)

Execute both live integration test files:
```powershell
pytest tests/integration/test_docker_runner_live.py tests/integration/test_docker_java_live.py -v
```

#### 4.1.1 Python Docker Integration (`tests/integration/test_docker_runner_live.py` - 9 Scenarios)
1. `test_live_docker_successful_execution`: Code prints output, returns code 0, success is True.
2. `test_live_docker_runtime_error`: Division by zero correctly yields return code 1 and populates stderr with a Python traceback.
3. `test_live_docker_timeout_enforcement`: Infinite loop (`while True: pass`) is terminated within 1-5 seconds with `timed_out = True`.
4. `test_live_docker_network_isolation`: Attempting socket connections (`urllib.request.urlopen`) raises `OSError` due to `--network none`.
5. `test_live_docker_read_only_root_filesystem`: Attempting to write to `/etc/test.txt` raises `OSError: [Errno 30] Read-only file system`.
6. `test_live_docker_non_root_execution`: Validates that `os.getuid()` resolves to `1000:1000` (unprivileged non-root UID).
7. `test_live_docker_memory_limit_behavior`: Validates that 256 MB allocations cannot exceed the 128 MB RAM ceiling without error or containment.
8. `test_live_docker_cgroup_memory_limit_enforcement`: **Empirical cgroup proof**: Allocates 400 MB in active memory, causing the host Linux kernel OOM killer to terminate the container with signal 9 (`SIGKILL`, exit code 137).
9. `test_live_docker_container_cleanup`: Confirms containers run with `--rm` and leave no dangling exited containers after execution.

#### 4.1.2 Java Docker Integration (`tests/integration/test_docker_java_live.py` - 7 Scenarios)
1. `test_live_java_docker_successful_execution`: Compiles and executes valid Java class `Main`, asserting stdout and exit code 0.
2. `test_live_java_docker_compilation_error`: Validates `javac` compiler failure on syntax error (missing semicolon), capturing stderr with line and column.
3. `test_live_java_docker_runtime_exception`: Validates runtime `ArithmeticException: / by zero` in Docker, capturing stderr and return code 1.
4. `test_live_java_docker_timeout_enforcement`: Validates timeout termination on infinite while-loop (`while(true) {}`) within configured timeout.
5. `test_live_java_docker_network_isolation`: Validates that opening `java.net.Socket("google.com", 80)` throws `UnknownHostException` / `SocketException` under `--network none`.
6. `test_live_java_docker_read_only_root_filesystem`: Validates that attempting to write to `/etc/test.txt` throws `IOException: Read-only file system`.
7. `test_live_java_docker_container_cleanup`: Confirms transient container cleanup leaving no dangling containers after execution.

---

### 4.2 Live Gemini API Suite (`tests/integration/test_gemini_live.py`)

This suite validates end-to-end communication with Google's Gemini API.

#### Prerequisites:
1. A valid Gemini API key must be defined in your `.env` file:
   ```bash
   GEMINI_API_KEY=your_actual_api_key_here
   ```
2. Internet access to `generativelanguage.googleapis.com`.

#### Command:
```powershell
pytest tests/integration/test_gemini_live.py tests/integration/test_gemini_structured_live.py -v
```

#### Cost & Security Precautions:
> [!CAUTION]
> - Running live Gemini tests consumes API quota and may incur costs depending on your Google Cloud tier.
> - **NEVER** commit `.env` or hardcode your API key into test files.
> - Run live Gemini tests only when modifying prompt schemas or upgrading the `google-genai` SDK version.

---

### 4.3 Strix Automated Security Testing (`strix`)

The repository includes support for automated application penetration testing using the Strix CLI (`strix 1.6.2`).

#### Command:
```powershell
strix --target . -n -m quick --max-turns 10
```

#### Status & Troubleshooting:
- **Prerequisites**: Strix binary on PATH (`strix.exe`), Docker sandbox image (`ghcr.io/usestrix/strix-sandbox:1.3.0`), and an active model subscription or `STRIX_LLM` environment variable.
- **Current Execution Status**: **BLOCKED (Upstream Model Authorization on ChatGPT Subscription)**. When executed against this repository, the ChatGPT subscription returned `Error code: 400 - The model is not supported when using Codex with a ChatGPT account.` To run Strix successfully, provide a direct frontier API key via `STRIX_LLM='openrouter/...'` or `gemini/...`.

---

## 5. Mocking, Rate Limiting & Runner Injection Principles

To ensure fast, deterministic unit tests, all execution-dependent components support optional dependency injection:

### 5.1 Verifier Injection
`Verifier` accepts an optional `runner` callable. If omitted, it falls back to `run_python_code`:
```python
def fake_runner(code: str) -> dict:
    return {
        "success": True,
        "return_code": 0,
        "stdout": "42\n",
        "stderr": "",
        "timed_out": False,
        "infrastructure_error": False,
    }

verifier = Verifier(runner=fake_runner)
result = verifier.verify(original_code, fixed_code)
```

### 5.2 Rate Limiting Test Control
The API rate limiter enforces 60 requests/minute per client IP by default. In tests:
- Bypassed automatically when `app.config["TESTING"] = True` or `app.config["RATE_LIMIT_ENABLED"] = False`.
- In `tests/test_api.py`, `_rate_limit_store.clear()` is called to test rate limiting in total isolation without polluting subsequent tests.

### 5.3 Flask API Runner Injection
The Flask API in `apps/api/main.py` checks `app.config.get("RUNNER")`:
```python
def test_custom_api_flow(monkeypatch):
    monkeypatch.setitem(app.config, "RUNNER", fake_runner)
    client = app.test_client()
    response = client.post("/analyze", json={"code": "x = 1"})
```
Pytest's `monkeypatch` automatically tears down the configuration override after the test concludes, preventing test pollution.

---

## 6. Troubleshooting & Failure Interpretation

### 6.1 Test Fails with `SandboxUnavailable`
- **Cause**: A unit test did not inject a mock runner and attempted to reach a non-running local Docker engine.
- **Fix**: Use `monkeypatch.setitem(app.config, "RUNNER", fake_runner)` or pass `runner=fake_runner` to the verifier or evidence builder.

### 6.2 Flake8 Line Endings on Windows (CRLF vs LF)
- **Cause**: Flake8 AST offset calculations may report different column numbers if line endings are inconsistently converted.
- **Fix**: The repository standardizes on raw strings in tests (`"""..."""`) and strips trailing whitespace.

### 6.3 Import Errors when Running Tests
- **Cause**: Running pytest without setting `PYTHONPATH`.
- **Fix**: Run `pytest` directly from the repository root; `pyproject.toml` automatically sets `pythonpath = ["."]`.
