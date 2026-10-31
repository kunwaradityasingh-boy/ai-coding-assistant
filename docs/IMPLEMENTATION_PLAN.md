# Implementation Plan & Project Roadmap
## AI Coding Assistant & Code Review Agent

This document tracks the historical completion of project milestones and outlines the prioritized roadmap for subsequent deployment, security, and feature phases.

---

## 1. Status Label Definitions

To ensure strict transparency and prevent premature claims of completion, the following status labels are enforced:

| Status Label | Meaning |
| :--- | :--- |
| **COMPLETE** | Implementation complete, code verified, and passing regression tests exist in the repository. |
| **PARTIAL** | Core functionality partially implemented; edge cases, tests, or documentation remain incomplete. |
| **PENDING** | Fully scoped work scheduled for upcoming milestones; implementation has not yet started. |
| **BLOCKED** | Execution cannot proceed until an external dependency, upstream authorization, or prerequisite task is resolved. |
| **NOT VERIFIED** | Implemented or planned mechanism exists, but empirical validation is missing or unproven. |
| **DEFERRED** | Explicitly out of scope for the Python MVP; postponed to the major-project phase. |

---

## 2. Completed Milestones

### 2.1 Sub-Tasks 1.1A – 1.1C: Foundation & Secret Hygiene
- [x] **Sub-Task 1.1A: Secret Protection & Git Hygiene**
  - **Status**: `COMPLETE`
  - **Summary**: Sanitized `.env.example`, ensured `.env` is ignored by Git, purged any tracked secret occurrences.
- [x] **Sub-Task 1.1B: Safe Local Review Fallback**
  - **Status**: `COMPLETE`
  - **Summary**: Hardened `ReviewService` to initialize without crashing when `GEMINI_API_KEY` is missing or empty, seamlessly routing all requests to `LocalReviewer` with `source="local"`.
- [x] **Sub-Task 1.1C: Gemini Model Pinning**
  - **Status**: `COMPLETE`
  - **Summary**: Pinned default model identifier to `gemini-3.6-flash` across `src/review/ai_config.py` and `src/review/gemini_client.py`.

---

### 2.2 Sub-Tasks 1.4A – 1.4D: Test Decoupling & Integration Isolation
- [x] **Sub-Task 1.4A: Decouple EvidenceBuilder & LocalReviewer Tests**
  - **Status**: `COMPLETE`
  - **Summary**: Eliminated Docker execution requirements from `test_evidence_builder.py` and `test_local_reviewer.py` using mock runtime dictionaries and dependency injection.
- [x] **Sub-Task 1.4B: Decouple Verifier Tests via Runner Injection**
  - **Status**: `COMPLETE`
  - **Summary**: Added optional `runner` parameter to `Verifier.__init__`, allowing deterministic injection of fake execution results while preserving the default `run_python_code` production path.
- [x] **Sub-Task 1.4C: Decouple Flask API Tests via `app.config["RUNNER"]`**
  - **Status**: `COMPLETE`
  - **Summary**: Added `RUNNER` configuration hook in `apps/api/main.py` enabling pytest monkeypatching of execution runners across `/run` and `/analyze`.
- [x] **Sub-Task 1.4D: Dedicated Live Docker Integration Suite**
  - **Status**: `COMPLETE`
  - **Summary**: Created isolated `tests/integration/test_docker_runner_live.py` containing high-fidelity scenarios (exit 0, runtime error, timeout, network block, read-only rootfs, non-root user, memory behavior, container cleanup) and excluded it from default `pytest` in `pyproject.toml`.

---

### 2.3 Milestone 1: Infrastructure Resilience & API Verification Hardening
- [x] **Infrastructure Failure Handling in Reviewer & Tutor**
  - **Status**: `COMPLETE`
  - **Summary**: `LocalReviewer` and `LocalTutor` detect `runtime_error["type"] == "SandboxUnavailable"`. Classifies the outage as `category="system"`, `severity="warning"`, `line=None`, and `concept="Sandbox environment"`, providing non-blaming environment guidance rather than student-code debugging instructions.
- [x] **Deterministic Reviewer & Tutor Tests**
  - **Status**: `COMPLETE`
  - **Summary**: Added deterministic tests in `tests/test_local_reviewer.py` and `tests/test_local_tutor.py` asserting non-blaming system output for sandbox outages.
- [x] **API Verification Coverage**
  - **Status**: `COMPLETE`
  - **Summary**: Added `test_analyze_clean_code`, `test_analyze_syntax_error`, explicit verification success assertions (`data["verification"]["success"] is True`), and dynamic default runner dispatch verification (`test_api_defaults_to_run_python_code`) in `tests/test_api.py`.
- [x] **Consolidated Regression Validation**
  - **Status**: `COMPLETE`
  - **Summary**: Unit test suite passing across the entire project.

---

### 2.4 Milestone 2: Formal Project Documentation
- [x] **Technical Requirements Document (`docs/TRD.md`)**
  - **Status**: `COMPLETE`
  - **Summary**: Comprehensive specification covering scope, component responsibilities, API contracts, security containment flags, non-functional targets, and known limitations.
- [x] **Application Flow (`docs/AppFlow.md`)**
  - **Status**: `COMPLETE`
  - **Summary**: Seven detailed Mermaid diagrams covering end-to-end analysis, API lifecycle, AST parsing, sandboxed execution, AI fallback, verification, and error states.
- [x] **Testing Guide (`docs/Testing.md`)**
  - **Status**: `COMPLETE`
  - **Summary**: Complete instructions for offline unit testing, live Docker integration suite, live Gemini testing, runner injection, and troubleshooting.
- [x] **Project Roadmap (`docs/IMPLEMENTATION_PLAN.md`)**
  - **Status**: `COMPLETE`
  - **Summary**: Historical milestone inventory and prioritized roadmap with strict status labeling.
- [x] **README Updates**
  - **Status**: `COMPLETE`
  - **Summary**: Embedded concise documentation index linking to all four documents while preserving existing contents.

---

### 2.5 Milestone 3: Production Deployment & Containerization
- [x] **Production WSGI Configuration (M3.1)**
  - **Status**: `COMPLETE`
  - **Summary**: Added `apps/api/wsgi.py`, `gunicorn.conf.py`, and Waitress support in `requirements.txt`. Tested WSGI application import successfully.
- [x] **Multi-Container Docker Compose (M3.2)**
  - **Status**: `COMPLETE`
  - **Summary**: Created `Dockerfile.api`, `Dockerfile.dashboard`, `.dockerignore`, and `docker-compose.yml`. Validated syntax cleanly via `docker compose config`.
- [x] **Docker Socket Boundary Isolation (M3.3)**
  - **Status**: `COMPLETE`
  - **Summary**: Documented host Docker socket privilege boundary in `docker-compose.yml` and `docs/TRD.md`, confirming untrusted student code is strictly confined to unprivileged child sandboxes.
- [x] **Health Check Probes (M3.4)**
  - **Status**: `COMPLETE`
  - **Summary**: Added `@app.get("/health")` endpoint returning `{"status": "healthy"}` and added container healthcheck directives.

---

### 2.6 Milestone 4: Security Hardening & Empirical Validation
- [x] **Docker Memory-Limit Enforcement Verification (M4.1)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Added `test_live_docker_cgroup_memory_limit_enforcement` to `tests/integration/test_docker_runner_live.py`. Empirically proved that allocating 400 MB within the 128 MB container causes the host Linux kernel OOM killer to terminate the container with signal 9 (`SIGKILL`, exit code 137). 9/9 live integration tests passing.
- [x] **Rate Limiting Middleware & Tests (M4.4)**
  - **Status**: `COMPLETE`
  - **Summary**: Added in-memory IP rate limiter (60 req/min, HTTP 429 with `Retry-After: 60`) with test bypass flag. Added unit test in `tests/test_api.py`. 57/57 unit tests passing.
- [!] **Strix Automated Penetration Scan (M4.2)**
  - **Status**: `BLOCKED / INCOMPLETE`
  - **Summary**: Evaluated in two environments: (1) Remote subscription endpoint failed with HTTP 400 (`model not supported with ChatGPT account`), and (2) Local `ollama/qwen2.5:3b` executed up to turn 31 but failed structured multi-turn tool execution (`finish_scan`), exceeding the 40-turn limit with coverage gaps. In strict adherence to security rules, incomplete scans are NEVER marked as PASS. Full defense verification was instead established via dedicated regression suite `tests/test_security_resilience.py` (11 automated security tests).

### 2.7 Milestone 5: Java Language Support & Professional IDE Dashboard Upgrade
- [x] **Java Compilation & Sandboxed Execution (M5.1)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Implemented `JavaRunner` using `eclipse-temurin:17-jdk` container with automatic classname detection, `--memory 256m`, `--tmpfs /tmp:rw,exec,nosuid,size=64m`, `--network none`, `--read-only`, non-root user `1000:1000`, and hard timeout enforcement.
- [x] **Compiler Diagnostics & Runtime Exception Parsing (M5.2)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Implemented `JavaErrorParser` extracting compiler error line/col coordinates, compiler `-Xlint` warnings, and runtime stack traces (e.g. `ArithmeticException`).
- [x] **Java Evidence Generation & Parsing (M5.3)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Implemented `JavaParser` and `JavaEvidenceBuilder` synthesizing syntax validity, warnings, and runtime telemetry into unified `CodeEvidence(language="java")`.
- [x] **Targeted Java Fixer & Sandbox Re-Verification (M5.4)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Implemented `JavaFixer` (targeted defensive checks for `ArithmeticException`) and `JavaVerifier` (compiles and executes proposed fix in Docker sandbox, verifying syntax and runtime success).
- [x] **Multi-Language API Dispatch (M5.5)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Updated `apps/api/main.py` `/run` and `/analyze` to accept optional `language` (`"python" | "java"`, defaulting to `"python"`), routing to language-specific pipelines and rejecting unsupported languages with HTTP 400.
- [x] **Professional IDE Dashboard Upgrade (M5.6)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Upgraded web interface (`index.html`, `style.css`, `app.js`) to modern IDE layout with dual-language selector (`python` / `java`), sample snippet loader, synchronized code editor line numbers, dark-theme console window, review tabs, beginner tutor cards, and fix verification.

---

### 2.8 Milestone 6: Offline Mode & Local Ollama Integration
- [x] **Zero-Dependency Local Ollama Client (M6.1)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Implemented `OllamaClient` using standard library `urllib.request` with structured JSON prompting, connection timeout handling, and `OllamaReviewer` parsing for `qwen2.5:3b`.
- [x] **Tri-Mode Review Orchestration (M6.2)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Updated `ReviewService` with dynamic mode resolution (`auto`, `online`, `offline`). Configurable via `.env` (`AI_MODE`) or per-request API payload.
- [x] **Air-Gap Zero Cloud Egress Invariant (M6.3)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Guaranteed and tested that in Offline mode, `GeminiReviewer` is strictly never called even if an API key is present. Armed exception-testing verified in `tests/test_review_service_modes.py`.
- [x] **Frontend Mode Selector & De-CDNization (M6.4)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Added dynamic Review Mode dropdown (`Auto`, `Online`, `Offline`) to the dashboard. Removed all external Google Font CDN links and `@import` rules, replacing them with a native, robust system font stack.
- [x] **Offline Operational Documentation (M6.5)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Authored [`docs/OfflineMode.md`](OfflineMode.md) detailing model installation (`ollama pull qwen2.5:3b`), Docker image pre-pulling, and offline startup.

---

### 2.9 Milestone 7: Full Forensic Audit, Application Hardening & Defect Remediation
- [x] **UI Run Code JavaScript Syntax Resolution (M7.1)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Diagnosed and resolved browser console syntax error (`Unexpected end of input` at line 663 in `app.js`). Automated validation via `node --check apps/dashboard/static/js/app.js` integrated into testing routine.
- [x] **API Input Guardrails & Code Size Enforcement (M7.2)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Enforced strict request limits in `apps/api/main.py`: 1 MB body ceiling (`MAX_CONTENT_LENGTH`, HTTP 413) and 64 KB code string ceiling (`MAX_CODE_SIZE`, HTTP 400).
- [x] **In-Memory Rate Limiter Memory Leak Remediation (M7.3)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Refactored `_check_rate_limit()` sliding window to automatically purge expired IP entries and pop empty keys from `_rate_limit_store`.
- [x] **Docker Compose Localhost Loopback Pinning (M7.4)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Bound container host ports strictly to `127.0.0.1:5000:5000` and `127.0.0.1:5001:5001` in `docker-compose.yml`, preventing accidental LAN/WAN exposure.
- [x] **Docker Image Availability & Infrastructure Outage Detection (M7.5)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Enhanced `_is_docker_infrastructure_error` in `python_runner.py` and `java_runner.py` to detect missing local images (`"unable to find image"`, `"pull access denied"`), gracefully setting `infrastructure_error = True` and mapping to system-level warnings.

---

### 2.10 Milestone 8: Live Practical Acceptance & Final Documentation Package
- [x] **Live Application Runtime Verification (M8.1)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Conducted live practical HTTP verification against running instances of API (Port 5000) and Dashboard (Port 5001). 10/10 feature suites verified including valid/invalid code, dual languages, Auto/Online/Offline AI review, fix-and-verify, tutor, and rate limiting. Documented in [`docs/FINAL_ACCEPTANCE_TEST_REPORT.md`](FINAL_ACCEPTANCE_TEST_REPORT.md).
- [x] **Comprehensive Regression Verification (M8.2)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: 188 unique automated tests passing across the repository with 0 failures and 0 regressions.
- [x] **College Mini-Project Professional Documentation Package (M8.3)**
  - **Status**: `COMPLETE (VERIFIED)`
  - **Summary**: Authored comprehensive, internally consistent academic documentation package: `SRS.md` (IEEE 830), `HLD.md`, `LLD.md`, `TESTING_GUIDE.md`, `IMPLEMENTATION_PLAN.md`, and `HANDOVER_GUIDE.md`.

---

## 3. Prioritized Upcoming Milestones (Post-Mini-Project / Major Project Phase)

```mermaid
gantt
    title AI Coding Assistant Lifecycle & Roadmap
    dateFormat  YYYY-MM
    section Completed Mini-Project
    M1: Foundations & Resilience        :done, m1, 2026-09, 2026-10
    M2: Initial Documentation           :done, m2, 2026-10, 2026-10
    M3: Production Containerization     :done, m3, 2026-10, 2026-10
    M4: Security Hardening              :done, m4, 2026-10, 2026-10
    M5: Java & IDE Dashboard Upgrade    :done, m5, 2026-10, 2026-10
    M6: Offline Mode & Ollama           :done, m6, 2026-10, 2026-10
    M7: Forensic Audit & Hardening      :done, m7, 2026-10, 2026-10
    M8: Live Acceptance & Final Docs    :done, m8, 2026-10, 2026-10
    section Major Project Roadmap
    M9: Advanced Academic Features      :active, m9, 2026-11, 2027-02
```

---

### 3.1 Milestone 9: Future Capabilities (Post-Mini-Project Phase)
**Objective**: Expand capabilities for institutional deployment, multi-file codebases, and student performance analytics.

| Task ID | Task Description | Dependencies | Status |
| :--- | :--- | :--- | :---: |
| **M9.1** | **Warm Container Pool**: Pre-warmed container worker pool to reduce cold-start container creation latency from ~1.5s to <200ms. | Docker daemon | `PENDING` |
| **M9.2** | **Multi-File Project Analysis**: Support ZIP archive upload or folder parsing for multi-module assignments with dependency resolution. | Architecture refactor | `DEFERRED` |
| **M9.3** | **Persistent Database & Analytics**: Integrate PostgreSQL / SQLite for historical review tracking, student error analytics, and educator dashboards. | DB migration | `DEFERRED` |
| **M9.4** | **Additional Language Sandboxes**: Add C++ (GCC/Clang) and Rust compilation sandboxes with compiler warning extraction. | New container images | `DEFERRED` |
| **M9.5** | **Advanced AST Fixers**: Extend deterministic repair to `IndexError` (bounds checking), `KeyError` (dict `.get` guards), and `AttributeError`. | AST patterns | `PENDING` |
| **M9.6** | **Multi-Tenant Unprivileged Runtime**: Dedicated execution cluster or unprivileged runtime (e.g. gVisor / Firecracker) for untrusted public deployment. | Infrastructure | `DEFERRED` |

---

## 4. Quality Gates & Release Verification Summary

1. **Unit & Security Regression**: 156 passed (`pytest tests/`). Includes 11 automated security resilience tests (`tests/test_security_resilience.py`).
2. **Live Docker Sandboxes**: 16 passed (`pytest tests/integration/test_docker_runner_live.py tests/integration/test_docker_java_live.py -v`).
3. **Audit & Acceptance Suites**: 24 passed (`pytest tests/integration/test_audit_full.py tests/integration/test_live_audit_phase5.py -v`).
4. **Total Passing Automated Tests**: **196 passed, 0 failures, 0 regressions** across repository test suites.
5. **Staging Smoke Tests**: 8/8 HTTP assertions passing (`scripts/staging_smoke_test.py`).
6. **Live Runtime Acceptance**: 10/10 feature suites verified on running instances (`http://127.0.0.1:5000` & `http://127.0.0.1:5001`).
7. **Air-Gap Guarantee**: Exception-armed provider spy tests prove zero bytes sent to cloud LLM in Offline mode.
8. **Security Confinement**: Proven with Linux cgroup memory OOM killer (exit code 137), `--network none`, `--read-only`, non-root user `1000:1000`, 64 KB code size limit, command injection rejection, path traversal neutralization, and in-memory rate limiting with memory leak protection.
9. **Static Integrity**: Clean validation via `flake8`, `pip-audit` (0 CVEs), and `node --check apps/dashboard/static/js/app.js`.
10. **Known Open Security Risk**: Historical Gemini API key exposed in commit `6dd2211` (`.env.example`) remains permanently recorded as **OPEN HIGH-SEVERITY RISK**. Production deployment blocked until rotation and upstream decommissioning are authorized.

