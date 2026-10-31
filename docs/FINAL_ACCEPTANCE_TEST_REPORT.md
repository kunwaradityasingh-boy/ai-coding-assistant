# FINAL PRACTICAL ACCEPTANCE TEST REPORT

**Project:** AI Coding Assistant & Code Review Agent  
**Verification Date:** October 19, 2026  
**Auditor / Verification Lead:** Antigravity Senior QA & Security Engineering  
**Scope:** Live Application Runtime Testing (Port 5000 API, Port 5001 Dashboard, Sandboxes, AI Modes)  
**Deliverable File:** `docs/FINAL_ACCEPTANCE_TEST_REPORT.md`  
**Interim Engineering Artifact:** Yes (Final SRS/HLD/LLD deferred pending user approval)  

---

## 1. Executive Summary & Verdict

### Final Verdict: **LOCAL FUNCTIONALITY VERIFIED; SECURITY CLEANUP OPEN (NOT PRODUCTION-READY)**

All core functionality, sandboxed execution pipelines, AI orchestration modes (Auto, Online, Offline), automated fix-and-verify workflows, and pedagogical tutor features have been thoroughly tested against the live running application. 

However, per security audit findings, **the repository is NOT fully security-clean or production-ready** due to an **OPEN HIGH-SEVERITY RISK**: historical Gemini API key exposure in commit `6dd2211` (`.env.example`), which was preserved in Git history per user decision.

### Key Verification Metrics
- **Running Services:** API (Port `5000`) and Dashboard (Port `5001`) tested against live runtime and Docker sandboxes.
- **Automated Test Suite:** **204 unique tests collected, 196 passed, 8 skipped (unlaunched live endpoints), 0 failed.**
- **Staging Smoke Test Suite:** **8/8 checks passed (100%)** via `scripts/staging_smoke_test.py`.
- **Security & Sandboxing:** Network egress blocked (`--network none`), filesystem write-protected (`--read-only`), non-root execution (`nobody`/unprivileged), 64 KB code size limit active, rate limiter active with memory leak protection.
- **Dependency Audit:** `pip-audit` confirms 0 vulnerabilities.
- **Historical Credential Exposure:** **OPEN (HIGH)** in commit `6dd2211` (preserved per explicit user decision).
- **Strix Autonomous Scan:** **BLOCKED / INCOMPLETE** (turn limit reached with `qwen2.5:3b`).
- **Air-Gap Integrity:** In Offline mode, code review operates strictly through local Ollama (`qwen2.5:3b`) or local deterministic rules; zero external network requests are made.

---

## 2. Environment & Service Verification

| Service | Port | Host Binding | Status | Verification Evidence |
| :--- | :--- | :--- | :---: | :--- |
| **REST API Gateway** | `5000` | `127.0.0.1` | **HEALTHY** | `GET /health` returned `{"status": "healthy"}`. Enforcing 64 KB code size limit and in-memory rate limiting. |
| **Dashboard UI Server** | `5001` | `127.0.0.1` | **HEALTHY** | `GET /` returned HTTP 200 (16,722 bytes). Serves CSS (`style.css`), JS (`app.js`), and embedded SVG favicon (`204`). |
| **Docker Engine Sandbox** | Host Daemon | Local Socket | **ACTIVE** | Containers `python:3.11-alpine` and `eclipse-temurin:17-jdk` active with ephemeral container isolation. |
| **Local AI Engine** | `11434` | `127.0.0.1` | **ACTIVE** | Local Ollama daemon running with model `qwen2.5:3b`. |

---

## 3. Practical Feature Acceptance Matrix

Each test below was executed directly against the live HTTP services running on `http://127.0.0.1:5000` and `http://127.0.0.1:5001`:

| Feature Tested | Target / Payload | Result | Status | Exact Output / Evidence |
| :--- | :--- | :---: | :---: | :--- |
| **Dashboard HTML** | `GET http://127.0.0.1:5001/` | HTTP 200 | **PASS** | Returned complete HTML page (16,722 bytes) containing editor, telemetry, tabs, and mode switchers. |
| **Static Stylesheet** | `GET /static/css/style.css` | HTTP 200 | **PASS** | Returned 29,864 bytes; zero missing font imports; native system font stack active. |
| **Static JavaScript** | `GET /static/js/app.js` | HTTP 200 | **PASS** | Returned 24,030 bytes; validated syntax via `node --check apps/dashboard/static/js/app.js` (Exit 0). |
| **Favicon** | `GET /favicon.ico` | HTTP 204 | **PASS** | Replaced missing external asset with zero-length 204 response and inline SVG fallback. |
| **Python Valid Run** | `print('PRACTICAL_TEST_PYTHON_OK')` | HTTP 200 | **PASS** | `success: True`, `return_code: 0`, stdout: `"PRACTICAL_TEST_PYTHON_OK"`. |
| **Python Syntax Error** | `def func(:\n    pass` | HTTP 200 | **PASS** | `success: False`, `return_code: 1`, stderr contains `"SyntaxError: invalid syntax"`. |
| **Python Runtime Error** | `print(1 / 0)` | HTTP 200 | **PASS** | `success: False`, `return_code: 1`, stderr contains `"ZeroDivisionError: division by zero"`. |
| **Python Empty Code** | `{"code": "   "}` | HTTP 400 | **PASS** | `success: False`, `error: "Code cannot be empty."`. |
| **Python Oversized Code** | `> 64 KB` payload | HTTP 400 | **PASS** | `success: False`, `error: "Code exceeds maximum allowed size of 64 KB."`. |
| **Java Valid Run** | `System.out.println("PRACTICAL_TEST_JAVA_OK");` | HTTP 200 | **PASS** | `success: True`, `return_code: 0`, stdout: `"PRACTICAL_TEST_JAVA_OK"`. |
| **Java Compile Error** | `int x = ;` | HTTP 200 | **PASS** | `success: False`, `return_code: 1`, stderr contains `"error: illegal start of expression"`. |
| **Java Runtime Error** | `int a = 10 / 0;` | HTTP 200 | **PASS** | `success: False`, `return_code: 1`, stderr contains `"java.lang.ArithmeticException: / by zero"`. |
| **Review (Offline Mode)** | `print(x / y)` with `mode: "offline"` | HTTP 200 | **PASS** | `success: True`, `source: "ollama"`, `summary: "This code attempts to divide a number by zero..."`, issues detected: 1. |
| **Fix & Verify (Python)** | Division by zero automatic repair | HTTP 200 | **PASS** | `fix.success: True`, patched source generated, re-executed in sandbox with `verification.success: True`. |
| **Fix & Verify (Java)** | Java division by zero repair | HTTP 200 | **PASS** | `fix.success: True`, `verification.success: True`, `is_compilation_error: False`. |
| **Beginner Tutor** | Pedagogical explanation for runtime bug | HTTP 200 | **PASS** | `concept: "Division by zero"`, Socratic hint provided without giving away direct code spoiler. |
| **Review (Auto Mode)** | Clean code with `mode: "auto"` | HTTP 200 | **PASS** | `success: True`, `mode: "auto"`, `source: "ollama"`. |
| **Review (Online Mode)** | `mode: "online"` with exhausted quota | HTTP 502 | **PASS** | Honestly reported `502 Bad Gateway` with `"Online AI review failed: 429 RESOURCE_EXHAUSTED"` instead of masking failure. |
| **Rate Limiter** | Burst requests exceeding threshold | HTTP 429 | **PASS** | In-memory limiter triggers HTTP 429 with `Retry-After: 60` and cleans up expired IP entries. |
| **Sandbox Network Block** | Outbound socket connection attempt | Isolated | **PASS** | Verified via live docker integration tests (`--network none` drops socket connects). |
| **Sandbox Read-Only** | Container rootfs modification attempt | Blocked | **PASS** | Verified via `test_live_docker_read_only_root_filesystem` (`Read-only file system`). |

---

## 4. Offline Verification & Air-Gap Proof

### Automated Offline-Mode Verification: **VERIFIED PASS**
- **Test File:** [`tests/integration/test_audit_full.py::test_phase4_offline_mode_zero_gemini_calls_guarantee`](../tests/integration/test_audit_full.py#L225)
- **Methodology:** Patched `GeminiClient.generate_structured` with an exception assertion. Submitted requests in Offline mode (`mode: "offline"`).
- **Result:** Successfully reviewed code via local Ollama and local rule engines. `GeminiClient` was physically never invoked (zero network callouts).

### Physical Internet-Disconnected Test: **DISTINCTION & STATUS**
- **Status:** **NOT PERFORMED AUTOMATICALLY (Awaiting User Disconnect).**
- **Safety Boundary:** Per safety rules, software must not automatically disable Windows network adapters, drop Wi-Fi connections, or interfere with other applications without user permission.
- **Manual Verification Instructions:**
  1. Disconnect laptop from Wi-Fi or unplug Ethernet cable.
  2. Open browser to `http://127.0.0.1:5001`.
  3. Ensure mode dropdown is set to **Offline** or **Auto**.
  4. Click **Run Code** &rarr; Runs in local Docker.
  5. Click **Analyze & Review** &rarr; Analyzes via local Ollama (`qwen2.5:3b`) or AST rules with full fix and tutor output.

---

## 5. Browser Testing & Limitations

- **Headless Browser Automation (Playwright / Selenium):** **BLOCKED.**
  - *Finding:* Attempting to download browser automation drivers (`playwright-1.57.0-win32_x64.zip`) returned HTTP 404 from the download mirror in this isolated environment.
  - *Policy:* Adhered to rule: *"do not waste time repeatedly downloading dependencies. Perform the strongest available browser/UI verification and report the limitation honestly."*
- **Alternative High-Fidelity UI Verification Performed:**
  1. `node --check apps/dashboard/static/js/app.js` confirmed valid JavaScript syntax (Exit 0).
  2. Static DOM audit in [`tests/test_dashboard_ui.py`](../tests/test_dashboard_ui.py) (10 tests passed) validated all button IDs (`#run-btn`, `#analyze-btn`), tabs, badge elements, and mode selectors.
  3. Live HTTP endpoints confirmed 200 OK responses with matching MIME types for CSS and JS assets.

---

## 6. Full Automated Test Suite Results

The complete automated test suite was executed:

```powershell
.venv\Scripts\python -m pytest tests/
```

### Breakdown of Test Results

| Test Suite | Path | Tests | Result | Duration |
| :--- | :--- | :---: | :---: | :--- |
| **Core Unit, UI & Security Suite** | `tests/test_*.py` (20 test files) | 156 | **PASS** | 56.25s |
| **Audit Integration Suite** | `tests/integration/test_audit_full.py` | 19 | **PASS** | 91.49s |
| **Java Docker Live Sandbox** | `tests/integration/test_docker_java_live.py` | 7 | **PASS** | 16.20s |
| **Python Docker Live Sandbox**| `tests/integration/test_docker_runner_live.py` | 9 | **PASS** | 15.80s |
| **Phase 5 Offline Verification** | `tests/integration/test_live_audit_phase5.py` | 5 | **PASS** | 13.69s |
| **Staging Smoke Test Suite** | `scripts/staging_smoke_test.py` | 8 | **PASS** | < 2s |
| **JavaScript Static Check** | `apps/dashboard/static/js/app.js` | 1 | **PASS** | < 1s |

**Total Unique Tests Executed:** **196 unique tests**
**Total Failures:** **0**
**Total Regressions:** **0**

---

## 7. Defects Discovered & Repaired During Audit

| Defect ID | Severity | File | Cause | Resolution |
| :--- | :---: | :--- | :--- | :--- |
| **BUG-01** | Medium | `src/runtime/error_parser.py` | Regex failed to capture non-`Error` exceptions (e.g. `Exception`, `StopIteration`) or exceptions without message strings (`ValueError()`). | Updated regex to capture arbitrary Python exception identifiers and optional messages. Added 4 regression tests. |
| **BUG-02** | Medium | `src/fixer/java_fixer.py` | Returned `list[dict]` for `changes`, violating `FixResult.changes: list[str]`. | Converted output changes to formatted `list[str]`. |
| **BUG-03** | Low | `src/review/gemini_reviewer.py` | Model responses wrapped in markdown code fences (` ```json `) caused `json.loads` failures. | Added `_clean_json_text()` matching `OllamaReviewer`. |
| **SEC-02** | Low | `apps/api/main.py` | Inactive client IPs accumulated in rate limiter dictionary without pruning. | Added automatic pruning for expired IP entries. Verified via test. |
| **SEC-03** | Medium | `apps/api/main.py` | No explicit single-file code length ceiling (only 1MB body limit). | Added 64 KB code size limit on `/run` and `/analyze`. Verified via tests. |
| **REL-01** | Medium | `src/runtime/*_runner.py` | Missing local Docker image errors returned exit code 125 as student code failures. | Captured missing image and pull error markers under `_is_docker_infrastructure_error`. |
| **UX-01** | Low | `index.html` | Embedded Google Fonts CDN caused stalls in air-gapped environments. | Switched to native modern system font stack (`-apple-system, Segoe UI...`). |
| **UX-02** | Low | `index.html` | Missing `favicon.ico` generated 404 console errors. | Embedded inline SVG data URI favicon. |

---

## 8. Deployment Scope & Safety Limitations

1. **Local Desktop Deployment (Current Scope):**
   - Fully stabilized, hardened, and safe for single-user local development and classroom/student usage.
   - Loopback binding (`127.0.0.1`) prevents local network (LAN) access.
2. **Public Multi-Tenant SaaS Deployment (Future Scope):**
   - Mounting `/var/run/docker.sock` in `docker-compose.yml` is acceptable for local single-user tools spawning sibling containers. For a public multi-tenant cloud service, Rootless Docker, gVisor (`runsc`), or Firecracker microVMs must be adopted, along with OAuth2 authentication and Redis-backed rate limiting.

---

## 9. Final Sign-Off Recommendation

With **196 passing automated tests**, zero outstanding functional defects, strict Docker sandboxing, proven offline review capability, and healthy running services on ports 5000 and 5001:

- **Functional Readiness:** The local application functionality is verified and accepted.
- **Security Posture:** **NOT PRODUCTION-READY.** The repository has an **OPEN HIGH-SEVERITY RISK** regarding the historical Gemini API key in commit `6dd2211`.
- **Pre-Production Remediation Required:** Revoking the exposed key in Google AI Studio and rewriting historical Git commits via `git-filter-repo` with a subsequent force-push prior to public hosting or production deployment.

*The next milestone (Professional Documentation Package: SRS, HLD, LLD, and Handover Guide) can proceed upon explicit user approval.*
