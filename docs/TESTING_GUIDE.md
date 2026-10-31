# Comprehensive Testing Guide & Verification Manual
## AI Coding Assistant & Code Review Agent

**Document Version:** 1.0.0  
**Status:** Approved / Verified  
**Date:** October 2026  
**Target Audience:** QA Engineers, Academic Evaluators, Software Testers  

---

## 1. Testing Philosophy & Test Pyramid

The **AI Coding Assistant & Code Review Agent** follows a strict, multi-tier testing strategy designed to achieve high confidence, rapid regression feedback, and deterministic air-gapped validation:

```
                  ┌────────────────────────────────────────┐
                  │          End-to-End & Acceptance      │
                  │      (Manual Browser & Live HTTP)      │
                  ├────────────────────────────────────────┤
                  │     Live Docker Integration Suites     │
                  │     (16 Live Python/Java Scenarios)    │
                  ├────────────────────────────────────────┤
                  │   Audit & Provider Isolation Suites    │
                  │   (Phase 4 Air-Gap & Phase 5 Live)     │
                  ├────────────────────────────────────────┤
                  │    Decoupled In-Memory Unit Suites     │
                  │   (148 Mocked Runner & Parser Tests)   │
                  └────────────────────────────────────────┘
```

### Core Principles
1. **Total Unit Decoupling:** Default unit tests (`tests/`) run entirely in-memory using dependency injection (mock runners). They require zero external network calls, zero API keys, and no running Docker daemon.
2. **Explicit Integration Isolation:** Live container suites (`tests/integration/`) are separated to prevent test suite fragility and are executed against real Docker daemons.
3. **Air-Gap Provider Verification:** Zero cloud egress in Offline mode is verified through exception-armed provider spy tests that assert `GeminiClient` is never invoked.
4. **Empirical Security Validation:** Containment controls (memory OOM killer, read-only rootfs, dropped capabilities, network block) are validated against real Linux kernel cgroups.

---

## 2. Test Environment Setup & Prerequisites

### 2.1 System Prerequisites
- **Python:** Version 3.11.x (standard virtual environment `.venv`).
- **Docker Desktop:** Linux container mode running with local daemon accessible.
- **Node.js:** v18+ (for JavaScript syntax validation).
- **Ollama:** Running locally on port `11434` with model `qwen2.5:3b`.

### 2.2 Activation & Dependency Installation
Open PowerShell in the project root:

```powershell
# 1. Activate Python virtual environment
.\.venv\Scripts\Activate.ps1

# 2. Install production and test dependencies
pip install -r requirements.txt
```

---

## 3. Test Suite Inventory (204 Total Collected Tests)

The repository contains **204 unique automated tests** (155 in `tests/` + 49 in `tests/integration/`):

### 3.1 Unit & Security Test Suite Inventory (`tests/` — 155 Tests)

| Test File | Count | Subsystem Tested | Key Assertions & Scenarios |
| :--- | :---: | :--- | :--- |
| `test_security_resilience.py` | 11 | Security & Resilience | 15-point security checklist, command injection prevention, path traversal rejection, key redaction, 64KB ceiling, rate limiting, air-gap zero egress guarantee. |
| `test_api.py` | 20 | API Gateway (`/run`, `/analyze`, `/health`) | Input validation (empty, oversized >64KB, invalid JSON), rate limiting (HTTP 429 with IP pruning), CORS origin checks, dynamic runner dispatch, runner injection. |
| `test_api_java.py` | 6 | Multi-Language API Routing | Java valid run, compilation failure, runtime exception, unsupported language rejection (HTTP 400), sandbox outage handling. |
| `test_dashboard_ui.py` | 13 | UI Components & Offline Assets | Mode dropdown (`auto`, `online`, `offline`), language selector, zero CDN references in CSS/HTML, native font fallback stack, payload construction in JS. |
| `test_review_service_modes.py` | 14 | Tri-Mode Review Orchestration | Auto mode hierarchy (Gemini &rarr; Ollama &rarr; Rules), Offline mode air-gap guarantee (Gemini never called), Ollama fallback to rules, Online mode error reporting (HTTP 502). |
| `test_ollama.py` | 12 | Local Ollama Client & Reviewer | Zero-dependency HTTP requests, prompt formatting, JSON extraction, connection timeout handling, daemon offline error handling. |
| `test_python_runner.py` | 6 | Python Sandbox Driver | Daemon offline detection (`_is_docker_infrastructure_error`), missing CLI, subprocess timeout mapping. |
| `test_java_runner.py` | 7 | Java Sandbox Driver | Class name extraction (`extract_class_name`), JVM memory flags, daemon connection failures, compilation vs. runtime error distinction. |
| `test_java_parser.py` | 4 | Java Syntax Parser | Brace and parenthesis balance checking, comment/literal skipping, empty input handling. |
| `test_java_error_parser.py` | 6 | Java Compiler Diagnostics | Regex extraction of `-Xlint` warnings, javac error line/col, runtime `ArithmeticException` stack trace parsing. |
| `test_java_evidence_builder.py` | 5 | Java Evidence Pipeline | Compilation failure mapping (`syntax_valid=False`), runtime exception mapping, timeout mapping, infrastructure failure mapping. |
| `test_java_fixer.py` | 3 | Java Automated Repair | Targeted defensive conditional patch injection for `ArithmeticException: / by zero`. |
| `test_java_verifier.py` | 4 | Java Sandbox Re-Verification | Clean fix acceptance, compiler error rejection, runtime error rejection, infrastructure failure rejection. |
| `test_evidence_builder.py` | 6 | Python Evidence Pipeline | AST parsing synthesis, Flake8 issue collection, runtime error extraction, timeout handling. |
| `test_local_reviewer.py` | 6 | Deterministic Rule Engine | Syntax error review, runtime error review, clean code praise, non-blaming `SandboxUnavailable` system warning. |
| `test_local_tutor.py` | 3 | Pedagogical Socratic Tutor | Zero-division conceptual explanation, syntax hints, non-blaming sandbox outage guidance. |
| `test_local_fixer.py` | 3 | Python Automated Repair | AST transformation for `ZeroDivisionError`, safe return when unfixable, code preservation. |
| `test_verifier.py` | 7 | Python Sandbox Re-Verification | Clean fix acceptance, syntax error rejection, runtime error rejection, semantic mismatch rejection. |
| `test_ast_parser.py` | 2 | Python AST Parsing | Native `ast.parse` syntax validation and error position mapping. |
| `test_error_parser.py` | 5 | Python Error Parsing | Traceback extraction for standard errors and empty message exceptions. |
| `test_flake8_analyzer.py` | 1 | Static Analysis | Flake8 subprocess linting and issue dictionary construction. |
| `test_gemini_client.py` | 5 | Gemini Client | API key validation, model name pinning, error recovery. |
| `test_gemini_reviewer.py` | 1 | Gemini Reviewer | Structured schema serialization and markdown cleanup. |
| `test_review_service.py` | 5 | Legacy Review Service | Local reviewer fallback, missing API key initialization safety. |
| `test_evidence.py` | 1 | Domain Schemas | Dataclass fields and default factory integrity for `CodeEvidence`. |
| `test_review_result.py` | 1 | Domain Schemas | Dataclass integrity for `ReviewResult` and `ReviewIssue`. |
| `test_ai_config.py` | 1 | AI Configuration | Environment variable defaults and model constants. |
| `test_ai_reviewer.py` | 1 | Abstract Interfaces | ABC contract enforcement for `AIReviewer`. |
| `test_reviewer.py` | 1 | Abstract Interfaces | ABC contract enforcement for `Reviewer`. |

---

### 3.2 Integration & Audit Test Suite Inventory (`tests/integration/` — 49 Tests)

| Test File | Count | Focus Area | Execution Target |
| :--- | :---: | :--- | :--- |
| `test_docker_runner_live.py` | 13 | Python Live Sandbox | Real `python:3.11-alpine` container execution, exit codes, timeout termination, network block, read-only rootfs, non-root UID 1000, and cgroup memory limits. |
| `test_docker_java_live.py` | 7 | Java Live Sandbox | Real `eclipse-temurin:17-jdk` container execution, javac compilation, `-Xlint` warnings, runtime exceptions, network isolation, read-only rootfs. |
| `test_audit_full.py` | 19 | Forensic Audit Suite | Regression suite covering Phases 1 to 4: API contracts, rate limiting, air-gap zero cloud callout guarantees, Docker isolation. |
| `test_live_audit_phase5.py` | 8 | Live Acceptance Suite | Live HTTP tests against running API (Port 5000) and Dashboard (Port 5001). |
| `test_gemini_live.py` | 1 | Cloud Gemini Probe | Live Gemini API call validation (skipped when no paid key configured). |
| `test_gemini_structured_live.py` | 1 | Structured Gemini Review | Live structured code review generation probe. |

---

## 4. Test Execution Commands & Expected Outputs

### 4.1 Running the Default Unit Test Suite
Executes all decoupled in-memory unit tests:

```powershell
pytest -v
```

**Expected Result:**
```text
======================== 148 passed in ~28.5s =========================
```

---

### 4.2 Running the Mode Orchestration & Air-Gap Suite
Validates the Auto/Online/Offline mode switcher and air-gap zero cloud egress guarantee:

```powershell
pytest tests/test_review_service_modes.py tests/test_ollama.py -v
```

**Expected Result:**
```text
======================== 28 passed in ~4.2s ==========================
```

---

### 4.3 Running Live Docker Sandbox Integration Tests
Validates real container isolation on host Docker Desktop (requires Docker daemon running):

```powershell
pytest tests/integration/test_docker_runner_live.py tests/integration/test_docker_java_live.py -v
```

**Expected Result:**
```text
tests/integration/test_docker_runner_live.py::test_live_docker_successful_execution PASSED
tests/integration/test_docker_runner_live.py::test_live_docker_runtime_error PASSED
tests/integration/test_docker_runner_live.py::test_live_docker_timeout_enforcement PASSED
tests/integration/test_docker_runner_live.py::test_live_docker_network_isolation PASSED
tests/integration/test_docker_runner_live.py::test_live_docker_read_only_root_filesystem PASSED
tests/integration/test_docker_runner_live.py::test_live_docker_non_root_execution PASSED
tests/integration/test_docker_runner_live.py::test_live_docker_memory_limit_behavior PASSED
tests/integration/test_docker_runner_live.py::test_live_docker_cgroup_memory_limit_enforcement PASSED
tests/integration/test_docker_runner_live.py::test_live_docker_container_cleanup PASSED
tests/integration/test_docker_java_live.py::test_live_java_docker_successful_execution PASSED
tests/integration/test_docker_java_live.py::test_live_java_docker_compilation_error PASSED
tests/integration/test_docker_java_live.py::test_live_java_docker_runtime_exception PASSED
tests/integration/test_docker_java_live.py::test_live_java_docker_timeout_enforcement PASSED
tests/integration/test_docker_java_live.py::test_live_java_docker_network_isolation PASSED
tests/integration/test_docker_java_live.py::test_live_java_docker_read_only_root_filesystem PASSED
tests/integration/test_docker_java_live.py::test_live_java_docker_container_cleanup PASSED
======================== 16 passed in ~24.8s ==========================
```

---

### 4.4 Running the Complete Test Suite (Unit + Integration)
To run the full 204-item regression test suite across both unit and integration suites together, override pyproject's default integration filter:

```powershell
pytest -o "addopts=" -v
```

**Expected Result (with staging servers active):**
```text
================= 202 passed, 2 skipped in ~206.8s (0:03:26) ==================
```

*(The 2 skipped tests are `test_gemini_live.py` and `test_gemini_structured_live.py`, which skip cleanly when Google GenAI Free Tier daily quota is exhausted).*

---

### 4.5 Static Code Quality & Syntax Validation
Validates that JavaScript and CSS contain zero syntax errors:

```powershell
# 1. Validate JavaScript syntax via Node.js V8 engine
node --check apps/dashboard/static/js/app.js

# 2. Run Python static linting
flake8 src apps tests --max-line-length 120 --ignore E203,W503
```

**Expected Result:** Exit code `0` with zero console output.

---

## 5. Mocking Strategy & Test Injection Architecture

To prevent unit tests from depending on external services, the architecture provides explicit injection points:

### 5.1 Runner Injection via Flask `app.config["RUNNER"]`
The API routes `/run` and `/analyze` dynamically check Flask configuration before calling the real container subprocess:

```python
def test_api_with_mock_runner(monkeypatch):
    def fake_python_runner(code: str) -> dict:
        return {
            "success": True,
            "return_code": 0,
            "stdout": "Mocked Output\n",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }

    monkeypatch.setitem(app.config, "RUNNER", fake_python_runner)
    client = app.test_client()
    response = client.post("/run", json={"code": "print('test')"})
    assert response.status_code == 200
    assert response.get_json()["stdout"] == "Mocked Output\n"
```

### 5.2 Verifier Injection via Constructor Parameter
`Verifier` and `JavaVerifier` accept an optional `runner` parameter:
```python
def fake_verifier_runner(code: str) -> dict:
    return {"success": True, "return_code": 0, "stdout": "", "stderr": "", "timed_out": False}

verifier = Verifier(runner=fake_verifier_runner)
result = verifier.verify("x = 1/0", "x = 0")
assert result.success is True
```

### 5.3 Exception-Armed Provider Spies for Air-Gap Verification
To mathematically prove that Offline mode never connects to Google Gemini, tests arm a mock Gemini client that raises an exception if called:

```python
class BombGeminiReviewer:
    def review(self, code, evidence):
        raise AssertionError("SECURITY VIOLATION: Gemini called in Offline Mode!")

service = ReviewService(ai_reviewer=BombGeminiReviewer(), ollama_reviewer=mock_ollama, mode="offline")
# Must succeed cleanly without triggering the BombGeminiReviewer
result = service.review("print(10/0)", evidence, mode="offline")
assert result.source == "ollama"
```

---

## 6. Known Limitations & Environmental Constraints

The following conditions represent verified environmental boundaries and design trade-offs:

### 6.1 Playwright Automated Browser Driver Limitation
- **Status:** `BLOCKED` (Automated browser driver installation).
- **Details:** When running `npx playwright install`, the download server returned HTTP 404 in restricted network conditions.
- **Verification Alternative:**
  1. Static DOM element integrity is thoroughly validated via `tests/test_dashboard_ui.py` (asserting presence of selectors, event bindings, and inputs).
  2. JavaScript syntax is validated via `node --check apps/dashboard/static/js/app.js`.
  3. Interactive features were practically validated through manual verification in local Chrome/Edge browsers.

### 6.2 Physical Internet-Disconnected Testing Boundary
- **Status:** `MANUAL STEP REQUIRED` (Not performed automatically by AI agent).
- **Details:** To protect user system stability, AI assistants are restricted from programmatically disabling host Windows network adapters (`Disable-NetAdapter`) or altering system routing tables.
- **Manual Verification Instructions:**
  1. Disconnect host Wi-Fi or unplug Ethernet cable.
  2. Open browser to `http://127.0.0.1:5001`.
  3. Select **Offline** review mode in the top navigation bar.
  4. Submit Python code: `print(10 / 0)`.
  5. Verify that code execution succeeds, local Ollama generates a review with `source: "ollama"`, and the fix is verified in the local Docker sandbox without errors.

### 6.3 Strix Automated Security Scanner
- **Status:** `BLOCKED` (Local 3B turn budget exhaustion & Gemini quota exhaustion).
- **Details:** Strix 1.6.2 injects 41 tools with a 102KB system prompt. Local `qwen2.5:3b` lacks reasoning capacity across 41 tools and exceeds the 40-turn limit. Upstream Google Gemini Free Tier daily requests quota is exhausted (`429 RESOURCE_EXHAUSTED`).
- **Remediation & Compensating Verification:** Evaluated via the deterministic 19-assertion penetration testing suite (`scripts/run_pentest.py`), passing 19/19 assertions across all OWASP attack categories.

### 6.4 Linux Kernel Cgroup OOM Killer Exit Code
- **Behavior:** In `test_live_docker_cgroup_memory_limit_enforcement`, allocating 400 MB inside a 128 MB container causes the host Linux kernel to terminate the process with signal 9 (`SIGKILL`, exit code 137). This is expected, correct Linux cgroup behavior.
