# Software Requirements Specification (SRS)
## AI Coding Assistant & Code Review Agent

**Document Version:** 1.0.0  
**Status:** Approved / Verified  
**Date:** October 2026  
**Target Audience:** Academic Evaluators, Engineering Teams, Computer Science Students  

---

## 1. Introduction

### 1.1 Purpose
This Software Requirements Specification (SRS) formally defines the functional, non-functional, interface, and operational requirements for the **AI Coding Assistant & Code Review Agent**. The system is an educational coding assistant designed for beginner programming students, providing deterministic code execution in locked-down Docker sandboxes, dual-mode AI code review (Google Gemini and local Ollama), automated code repair with sandbox re-verification, and Socratic pedagogical tutoring for **Python 3.11** and **Java 17 (OpenJDK)**.

### 1.2 Scope
The scope encompasses:
- Single-file code execution and static analysis for Python 3.11 and Java 17.
- Defense-in-depth container sandboxing with zero network egress, read-only root filesystems, resource quotas, and non-root execution.
- Multi-tier AI code review orchestration across three operational modes: **Auto**, **Online**, and **Offline**.
- Offline, zero-cloud air-gap code review utilizing locally hosted Ollama (`qwen2.5:3b`) with deterministic rule-based fallback.
- Targeted automated bug repair (Python `ZeroDivisionError` and Java `ArithmeticException`) followed by independent semantic and execution re-verification.
- Conceptual, spoiler-free pedagogical guidance via a beginner tutor.
- Web-based IDE dashboard operating with zero external CDN dependencies.

**Out of Scope for Current Release:**
- Multi-file projects, package hierarchies, and workspace-level refactoring.
- Arbitrary code synthesis without syntax and safety guardrails.
- Persistent user accounts, cloud database persistence, or multi-tenant user authentication.

### 1.3 Definitions, Acronyms, and Abbreviations
| Term | Definition |
| :--- | :--- |
| **AST** | Abstract Syntax Tree — structural representation of source code parsed by Python's `ast` module. |
| **Air-Gap** | Operational state where no network packets cross physical or virtual network boundaries to external cloud services. |
| **CodeEvidence** | Unified dataclass aggregating AST analysis, static linting, compiler diagnostics, and sandbox runtime results. |
| **Container Sandbox** | Ephemeral, resource-constrained Docker container executing student code under restricted privileges. |
| **Deterministic Fallback** | Local rule-based analyzer producing consistent, offline code reviews without requiring LLM inference. |
| **Ollama** | Local large language model runtime executing quantized neural networks (e.g. `qwen2.5:3b`) on host hardware. |
| **Provenance Badge** | UI indicator identifying the exact model or rule engine that produced the active code review. |

### 1.4 References
- IEEE Std 830-1998: *IEEE Recommended Practice for Software Requirements Specifications*.
- Python 3.11 Documentation (`ast`, `subprocess`, `tempfile`).
- OpenJDK 17 Language & Compiler Specification (`javac -Xlint:all`).
- Docker Engine Security Documentation (AppArmor, seccomp, capabilities, cgroups).
- Google Gemini API Reference (`google-genai` SDK).
- Project Architecture & Audit: [`docs/FULL_PROJECT_AUDIT_REPORT.md`](FULL_PROJECT_AUDIT_REPORT.md).

---

## 2. Overall Description

### 2.1 Product Perspective
The AI Coding Assistant functions as a self-contained, dual-tier application:
1. **Presentation Tier (Port 5001):** Lightweight Flask dashboard serving an interactive code editor, execution console, review tabs, and telemetry.
2. **API & Service Tier (Port 5000):** Flask REST API orchestrating static analyzers, the Docker execution engine, and the AI review pipeline.

```
┌────────────────────────────────────────────────────────┐
│                   Web Browser Client                   │
│         Dashboard UI: http://127.0.0.1:5001/           │
└───────────────────────────┬────────────────────────────┘
                            │ HTTP
┌───────────────────────────▼────────────────────────────┐
│                  Flask REST API (5000)                 │
│              apps/api/main.py / wsgi.py                │
└─────┬─────────────────────┬──────────────────────┬─────┘
      │                     │                      │
┌─────▼──────────┐   ┌──────▼──────────┐   ┌───────▼─────────────┐
│ Docker Sandbox │   │ AI Orchestrator │   │ Local Rule Engines  │
│ Python / Java  │   │ Gemini / Ollama │   │ AST / Flake8 / javac│
└────────────────┘   └─────────────────┘   └─────────────────────┘
```

### 2.2 User Characteristics
- **Novice Programming Students:** Need clear, non-cryptic error explanations and actionable hints without direct answer spoilers.
- **Instructors / Evaluators:** Require consistent, reproducible automated feedback and isolated sandboxes that prevent host compromise.
- **Air-Gapped / Privacy-Conscious Users:** Require full analysis and review capabilities without transmitting proprietary code to external APIs.

### 2.3 Operating Environment
- **Operating Systems:** Windows 10/11, Ubuntu 22.04+ LTS, macOS 13+.
- **Runtimes:** Python 3.11+, Docker Desktop / Docker Engine 24+, OpenJDK 17.
- **Optional Local AI:** Ollama running `qwen2.5:3b`.
- **Optional Cloud AI:** Internet connection with valid `GEMINI_API_KEY`.

### 2.4 Design & Implementation Constraints
1. **Network Egress Block:** Containerized execution must prohibit all outbound network connections (`--network none`).
2. **Immutable Filesystem:** The sandbox root filesystem must be strictly read-only (`--read-only`).
3. **Execution Timeout:** Untrusted code execution must terminate forcefully after 5.0 seconds.
4. **Input Size Ceiling:** Submitted source code must not exceed 64 KB (65,536 characters) per request.
5. **Zero External CDN Dependencies:** The web dashboard must load and function completely when offline; external fonts and CDNs are prohibited.
6. **Backward Compatibility:** All existing endpoints (`/run`, `/analyze`, `/health`) must maintain strict JSON schema contracts.

---

## 3. Specific Requirements

### 3.1 Functional Requirements

#### FR-1: Multi-Language Code Submission
- **FR-1.1:** The system shall accept code submissions in **Python** (3.11) and **Java** (17).
- **FR-1.2:** The API shall validate that the `code` field is a non-empty string. Empty or whitespace-only code shall return HTTP 400 Bad Request with an explicit error message.
- **FR-1.3:** The API shall reject code submissions exceeding 64 KB with HTTP 400 Bad Request (`Code exceeds maximum allowed size of 64 KB.`).
- **FR-1.4:** The API shall validate the `language` parameter against supported identifiers (`python`, `java`). Unsupported languages shall return HTTP 400 Bad Request.

#### FR-2: Sandboxed Code Execution (`POST /run`)
- **FR-2.1:** The system shall execute submitted Python code inside transient Docker containers running `python:3.11-alpine`.
- **FR-2.2:** The system shall compile and execute submitted Java code inside transient Docker containers running `eclipse-temurin:17-jdk`.
- **FR-2.3:** The execution sandbox shall enforce:
  - `--network none` (complete network isolation).
  - `--read-only` (read-only root filesystem).
  - `--tmpfs /tmp:rw,exec,nosuid,size=64m` (temporary execution scratch space).
  - `--user 1000:1000` (non-root unprivileged UID/GID).
  - `--cap-drop ALL` and `--security-opt no-new-privileges:true`.
  - Memory ceiling of 128 MB (Python) or 256 MB (Java).
  - CPU quota of 1.0 cores and PID ceiling of 64 processes.
  - Hard wall-clock timeout of 5.0 seconds.
- **FR-2.4:** On completion, the system shall capture and return `stdout`, `stderr`, `return_code`, and `timed_out`.
- **FR-2.5:** If Docker daemon is unavailable or the required image is not cached locally, the runner shall return `infrastructure_error: True` with an actionable message.

#### FR-3: Static Code Analysis & Evidence Aggregation
- **FR-3.1:** For Python submissions, the system shall generate an AST via `ast.parse()`, detect syntax errors, evaluate structural complexity, and run Flake8 style analysis.
- **FR-3.2:** For Java submissions, the system shall extract class names, detect syntax structure, and capture `javac -Xlint:all` compiler warnings.
- **FR-3.3:** The system shall merge static diagnostics and runtime sandbox output into a structured `CodeEvidence` object prior to review.

#### FR-4: Tri-Mode Code Review Orchestration (`POST /analyze`)
- **FR-4.1:** The system shall support three explicit AI review modes:
  - **Auto (Default):** Attempts Google Gemini first; if unavailable, quota exhausted, or offline, falls back to local Ollama; if Ollama is unavailable, falls back to deterministic local rules.
  - **Offline:** Bypasses all cloud AI calls; directs review strictly to local Ollama (`qwen2.5:3b`); if Ollama is down, falls back to deterministic local rules.
  - **Online:** Directs review to Google Gemini (`gemini-2.5-flash`); if cloud inference fails, surfaces HTTP 502 with truthful error details without silent degradation.
- **FR-4.2:** In Offline mode, the system shall guarantee zero outbound network requests to external AI endpoints.
- **FR-4.3:** Every review response shall include a provenance source indicator (`gemini-2.5-flash`, `ollama:qwen2.5:3b`, or `local-rules`).

#### FR-5: Automated Code Repair & Sandbox Re-Verification
- **FR-5.1:** The system shall detect specific runtime faults: Python `ZeroDivisionError` and Java `ArithmeticException`.
- **FR-5.2:** For supported faults, the system shall synthesize an AST-safe source code patch inserting defensive validation (e.g. `if y != 0:`).
- **FR-5.3:** The system shall independently re-execute the patched source code inside the Docker sandbox.
- **FR-5.4:** The fix shall be marked `verified: true` only if the patched code executes with exit code 0 and syntax validation passes.

#### FR-6: Pedagogical Beginner Tutoring
- **FR-6.1:** For analyzed errors, the system shall generate a structured beginner tutor response containing:
  - Conceptual topic label (e.g., "Division by zero").
  - Gentle explanation of the underlying computational concept.
  - Progressive, Socratic hint that guides the student without revealing the solution.
  - Actionable guided question for the next step.

#### FR-7: Frontend Dashboard Interface
- **FR-7.1:** The dashboard shall provide an interactive CodeMirror editor supporting Python and Java syntax highlighting.
- **FR-7.2:** The dashboard shall display live execution telemetry: container runtime status, language identifier, and process exit code.
- **FR-7.3:** The dashboard shall provide dedicated tab views: Code Review, Fix & Verify, Beginner Tutor, and Terminal Console.
- **FR-7.4:** The dashboard shall include an operational mode switcher (`Auto`, `Online`, `Offline`) that transmits `mode` with every analysis request.
- **FR-7.5:** All user-supplied and model-generated strings rendered into the DOM shall be sanitized against XSS via strict HTML entity escaping (`escapeHtml()`).

---

### 3.2 Non-Functional Requirements

#### NFR-1: Security & Sandboxing
- **NFR-1.1:** Untrusted code shall never execute directly on the host operating system.
- **NFR-1.2:** Sandboxed processes shall have no network access (`--network none`), preventing reverse shells and data exfiltration.
- **NFR-1.3:** The API shall enforce in-memory IP rate limiting (default 60 req/min per IP) and prune expired IP keys to prevent memory leakage.
- **NFR-1.4:** Container port declarations in `docker-compose.yml` shall bind strictly to `127.0.0.1` to prevent unauthenticated access across local networks.
- **NFR-1.5:** No API keys, credentials, or tokens shall be stored in tracked repository files.

#### NFR-2: Reliability & Fault Tolerance
- **NFR-2.1:** Failure of an external AI provider (Gemini outage or quota exhaustion) shall never crash the API process.
- **NFR-2.2:** In Auto and Offline modes, Ollama unavailability shall cleanly drop to deterministic local rule analysis.
- **NFR-2.3:** Infinite loops or blocking calls in student code shall be killed within 5.0 seconds.

#### NFR-3: Performance & Resource Ceilings
- **NFR-3.1:** Static analysis (AST + Flake8) shall complete in under 200 ms for code under 64 KB.
- **NFR-3.2:** Deterministic local rule review shall complete in under 50 ms.
- **NFR-3.3:** Ephemeral Docker containers shall be forcefully removed (`--rm`) immediately upon process exit.

#### NFR-4: Usability & Accessibility
- **NFR-4.1:** The UI shall render using a modern system font stack (`-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto...`) requiring zero internet connectivity.
- **NFR-4.2:** Telemetry status pills shall use high-contrast color coding for success (green), warnings (amber), and errors (red).

---

## 4. Requirements Traceability Matrix

| Requirement ID | Module / Component | Primary Source File | Verifying Test Suite |
| :--- | :--- | :--- | :--- |
| **FR-1.1 - FR-1.4** | Input Validation | `apps/api/main.py` | `tests/test_api.py`, `tests/test_api_java.py` |
| **FR-2.1 - FR-2.5** | Python & Java Runner | `src/runtime/*_runner.py` | `tests/test_python_runner.py`, `tests/test_java_runner.py`, `tests/integration/test_docker_*.py` |
| **FR-3.1 - FR-3.3** | Evidence Pipeline | `src/analysis/*_evidence_builder.py` | `tests/test_evidence_builder.py`, `tests/test_java_evidence_builder.py` |
| **FR-4.1 - FR-4.3** | Review Orchestration | `src/review/review_service.py` | `tests/test_review_service_modes.py`, `tests/test_ollama.py`, `tests/test_gemini_reviewer.py` |
| **FR-5.1 - FR-5.4** | Automated Repair | `src/fixer/*_fixer.py`, `src/verification/*` | `tests/test_local_fixer.py`, `tests/test_java_fixer.py`, `tests/test_verifier.py`, `tests/test_java_verifier.py` |
| **FR-6.1** | Beginner Tutor | `src/tutor/local_tutor.py` | `tests/test_local_tutor.py` |
| **FR-7.1 - FR-7.5** | Dashboard Interface | `apps/dashboard/templates/index.html`, `app.js` | `tests/test_dashboard_ui.py`, `node --check apps/dashboard/static/js/app.js` |
| **NFR-1.1 - NFR-1.5**| Defense Sandbox | `src/runtime/*_runner.py`, `docker-compose.yml` | `tests/integration/test_audit_full.py`, `tests/integration/test_docker_*.py` |
| **NFR-2.1 - NFR-2.3**| Fallback & Quotas | `src/review/review_service.py`, `main.py` | `tests/integration/test_audit_full.py`, `tests/test_api.py` |
