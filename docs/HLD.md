# High-Level Design (HLD)
## AI Coding Assistant & Code Review Agent

**Document Version:** 1.0.0  
**Status:** Approved / Verified  
**Date:** October 2026  
**Target Audience:** Software Architects, Academic Reviewers, Systems Engineers  

---

## 1. System Overview & Architecture Goals

The **AI Coding Assistant & Code Review Agent** provides automated code execution, static diagnostics, multi-tier AI code review, pedagogical tutoring, and verified automated repair. The system is architected around four core design principles:

1. **Defense-in-Depth Execution Sandboxing:** Untrusted student code is isolated inside ephemeral Docker containers with zero network connectivity, read-only root filesystems, non-root user permissions, and strict resource quotas.
2. **Tri-Mode Hybrid AI Orchestration:** Flexible review execution supporting **Online** (cloud LLM), **Offline** (local quantized LLM), and **Auto** (automatic hierarchical fallback), guaranteeing operation in air-gapped environments.
3. **Deterministic Verification Before Presentation:** Generated code fixes are never presented as verified based on heuristic syntax parsing alone; every patch is re-executed inside the isolated sandbox to prove semantic resolution.
4. **Pedagogical Integrity:** Error feedback separates conceptual explanation from direct answers, giving students Socratic hints and next steps rather than trivial answer dumping.

---

## 2. High-Level Architectural Diagram

The system comprises three primary tiers: **Presentation**, **Service Gateway**, and **Execution & Inference**:

```mermaid
flowchart TD
    subgraph Presentation Tier [Presentation Tier - Port 5001]
        UI["Web Dashboard (index.html / app.js)<br/>• CodeMirror Editor<br/>• Mode Switcher (Auto/Online/Offline)<br/>• Language Switcher (Python/Java)<br/>• Execution Telemetry & Tabs"]
    end

    subgraph Service Tier [Service Gateway Tier - Port 5000]
        API["Flask REST API Gateway (apps/api/main.py / wsgi.py)<br/>• In-Memory IP Rate Limiter (60 req/min)<br/>• 64 KB Code Size Enforcement<br/>• Restricted CORS (127.0.0.1:5001)<br/>• Request Routing & Error Handling"]
        EB["Evidence Pipeline (EvidenceBuilder / JavaEvidenceBuilder)<br/>• Python AST Parser & Flake8 Linting<br/>• Java Syntax Validation & javac -Xlint<br/>• Unified CodeEvidence Dataclass"]
        RS["Review Orchestrator (ReviewService)<br/>• AI Mode Hierarchy Resolution<br/>• Provenance Badge Tracking"]
        FIX["Automated Repair Engine (LocalFixer / JavaFixer)<br/>• Targeted Defensive Code Patching"]
        VER["Verification Engine (Verifier / JavaVerifier)<br/>• Independent Sandbox Re-Execution"]
        TUT["Pedagogical Tutor (LocalTutor)<br/>• Socratic Guidance & Concepts"]
    end

    subgraph Sandbox Tier [Isolated Execution Sandbox Tier]
        PR["Python Runner (src/runtime/python_runner.py)<br/>Container: python:3.11-alpine<br/>Flags: --network none, --read-only, -u 1000"]
        JR["Java Runner (src/runtime/java_runner.py)<br/>Container: eclipse-temurin:17-jdk<br/>Flags: --network none, --read-only, -u 1000"]
    end

    subgraph Inference Tier [AI Inference Tier]
        Gemini["Google Gemini 2.5 Flash<br/>Cloud API (google-genai SDK)"]
        Ollama["Local Ollama Service (Port 11434)<br/>Model: qwen2.5:3b (REST /api/generate)"]
        Rules["Deterministic Rule Engine<br/>Local AST / Compiler Rules"]
    end

    UI -->|"HTTP 5001"| DashboardServer["Flask Dashboard Server"]
    UI -->|"REST /run, /analyze"| API
    API --> EB
    EB --> PR
    EB --> JR
    API --> RS
    RS -->|"Mode: Online / Auto Tier 1"| Gemini
    RS -->|"Mode: Offline / Auto Tier 2"| Ollama
    RS -->|"Mode: Fallback Tier 3"| Rules
    API --> TUT
    API --> FIX
    FIX --> VER
    VER --> PR
    VER --> JR
```

---

## 3. Subsystem Breakdown & Component Responsibilities

### 3.1 Presentation Subsystem (`apps/dashboard/`)
- **Port:** `5001` (HTTP).
- **Core Technology:** Flask template renderer, Vanilla JavaScript, Custom CSS.
- **Components:**
  - `CodeMirror Editor`: Live syntax highlighting and indentation for Python and Java.
  - `Action Controllers`: Debounced click handlers for **Run Code** (`/run`) and **Analyze & Review** (`/analyze`).
  - `Review View`: Summary cards, issue lists with severity tags, code suggestions, and review provenance badges (`gemini-2.5-flash`, `ollama:qwen2.5:3b`, `local-rules`).
  - `Fix & Verify View`: Side-by-side diff view, explanation, and an "Apply Fix to Editor" action.
  - `Beginner Tutor View`: Concept card, beginner explanation, progressive hints, and guided exploration questions.
  - `Telemetry Status Bar`: Real-time display of container runtime, language, and exit code.
  - `XSS Sanitization`: All user and LLM text passed through `escapeHtml()` prior to DOM insertion.
  - `Zero CDN Assets`: Standard system font stack (`-apple-system, Segoe UI...`) and inline SVG favicon ensuring full offline rendering.

### 3.2 API Gateway Subsystem (`apps/api/`)
- **Port:** `5000` (HTTP).
- **Entrypoints:** `apps/api/main.py` (Development / Test) and `apps/api/wsgi.py` (Production Gunicorn).
- **Responsibilities:**
  - **Rate Limiting:** In-memory sliding window limiter (default 60 req/min per IP) with automatic dictionary key pruning for expired IPs.
  - **Payload Ceilings:** Strict 64 KB code size check and 1 MB total HTTP request body ceiling (`MAX_CONTENT_LENGTH`).
  - **CORS Protection:** Restricts cross-origin requests exclusively to `http://127.0.0.1:5001` and `http://localhost:5001`.
  - **Routing:** Dispatches `/run` directly to runtime runners and `/analyze` to the evidence-review-tutor-fix pipeline.
  - **Dependency Injection Hooks:** Supports `app.config["RUNNER"]` and `app.config["REVIEW_SERVICE"]` for test isolation.

### 3.3 Static Analysis & Evidence Aggregation Subsystem (`src/analysis/`)
- **Modules:** `evidence_builder.py`, `java_evidence_builder.py`, `flake8_analyzer.py`, `ast_parser.py`, `java_parser.py`.
- **Responsibilities:**
  - Python: Parses syntax tree via `ast.parse()`, extracts function definitions and complexity, runs Flake8 lint rules.
  - Java: Extracts class and package names, parses `javac -Xlint:all` compiler warnings, identifies compilation error lines.
  - Bundles static metrics with runtime stdout/stderr into a immutable `CodeEvidence` object.

### 3.4 Execution Sandbox Subsystem (`src/runtime/`)
- **Modules:** `python_runner.py`, `java_runner.py`, `error_parser.py`, `java_error_parser.py`.
- **Responsibilities:**
  - Writes code to isolated temporary host directories (`tempfile.TemporaryDirectory()`).
  - Launches ephemeral containers with strict isolation:
    ```bash
    docker run --rm \
      --user 1000:1000 \
      --cap-drop ALL \
      --security-opt no-new-privileges:true \
      --network none \
      --read-only \
      --tmpfs /tmp:rw,exec,nosuid,size=64m \
      --cpus 1.0 \
      --memory 256m \
      --pids-limit 64 \
      -v <temp_file>:<container_path>:ro \
      <image> <command>
    ```
  - Parses tracebacks (Python `ZeroDivisionError`, `SyntaxError`, `NameError`, etc.; Java `ArithmeticException`, compiler diagnostic headers).
  - Categorizes Docker daemon outages or missing local images as `infrastructure_error: True` instead of false student code failures.

### 3.5 AI Review & Orchestration Subsystem (`src/review/`)
- **Modules:** `review_service.py`, `gemini_reviewer.py`, `ollama_reviewer.py`, `local_reviewer.py`, `ai_config.py`.
- **Orchestration Matrix:**
  | Mode | Primary Provider | Fallback 1 | Fallback 2 | Cloud Egress Allowed? |
  | :--- | :--- | :--- | :--- | :---: |
  | **Auto** | Gemini Cloud (`gemini-2.5-flash`) | Local Ollama (`qwen2.5:3b`) | Local Rule Engine | Yes (if configured) |
  | **Offline** | Local Ollama (`qwen2.5:3b`) | Local Rule Engine | — | **STRICTLY NO** |
  | **Online** | Gemini Cloud (`gemini-2.5-flash`) | Returns Honest HTTP 502 | — | Yes |
- **Security:** In Offline mode, the Gemini client is physically not initialized and no network requests leave the host.
- **Output Validation:** Strips accidental markdown code fences (` ```json `) and validates response schema via `AIResponse`.

### 3.6 Automated Repair & Verification Subsystem (`src/fixer/`, `src/verification/`)
- **Modules:** `local_fixer.py`, `java_fixer.py`, `verifier.py`, `java_verifier.py`.
- **Workflow:**
  1. Inspects `CodeEvidence` for actionable runtime errors (e.g. `ZeroDivisionError` on division lines).
  2. Synthesizes a defensive source patch (e.g. inserting zero-check guard clauses).
  3. Re-executes the patched source code in the Docker sandbox runner.
  4. Returns `verified: true` only if compilation passes and the runtime error is eliminated with exit code 0.

### 3.7 Pedagogical Tutor Subsystem (`src/tutor/`)
- **Modules:** `local_tutor.py`, `tutor.py`, `tutor_result.py`.
- **Responsibilities:**
  - Maps detected exceptions to curriculum concept tags (e.g., "Division by zero", "Syntax fundamentals").
  - Produces beginner-friendly conceptual explanations.
  - Generates progressive hints designed to provoke critical thinking without giving away direct code solutions.

---

## 4. Security Architecture & Threat Model

### 4.1 Threat Boundaries

```
[Untrusted Student Code]
          │
          ▼ (HTTP Request)
[API Gateway: Port 5000]  <─── Trust Boundary 1: Rate limiting, 64KB size limit, CORS
          │
          ▼ (Docker CLI / Socket)
[Host Docker Daemon]      <─── Trust Boundary 2: Sibling Container Isolation
          │
          ▼ (docker run)
[Execution Container]     <─── Trust Boundary 3: --network none, --read-only, non-root, limits
```

### 4.2 Security Defenses & Mitigations

| Threat | Risk Level | Applied Mitigation in System |
| :--- | :---: | :--- |
| **Malicious Code Execution (Host Compromise)** | Critical | Untrusted code executes solely inside isolated containers with dropped capabilities (`--cap-drop ALL`), read-only root filesystems, and non-root execution (`-u 1000:1000`). |
| **Network Exfiltration / Reverse Shells** | Critical | Containers run with `--network none`. Network sockets cannot be opened to LAN or Internet. |
| **Fork Bombs & Resource Starvation** | High | Capped at `--pids-limit 64`, `--memory 256m`, and `--cpus 1.0`. Hard execution timeout of 5.0 seconds. |
| **Denial of Service via Huge Payloads** | Medium | Requests strictly capped at 64 KB code size and 1 MB total HTTP body. In-memory IP rate limiter restricts clients to 60 req/min. |
| **LAN Egress / Unauthenticated Access** | Medium | `docker-compose.yml` binds ports exclusively to loopback interface (`127.0.0.1:5000:5000` and `127.0.0.1:5001:5001`). |
| **Data Leakage in Offline Mode** | High | In Offline mode, cloud API SDK is completely bypassed; requests route strictly to localhost Ollama or local AST rule engine. |
| **Stored Secrets Exposure** | High | `.env` is gitignored; `.env.example` contains only template placeholders; zero credentials committed in repository history. |

### 4.3 Multi-Tenant Cloud vs. Local Desktop Scope
- **Current Scope (Local Single-User Desktop Tool):** Mounting `/var/run/docker.sock` to the API container in `docker-compose.yml` is standard for developer tools spinning up sibling containers. The student code runs inside isolated child containers.
- **Future Multi-Tenant SaaS Requirement:** For public multi-user hosting, replace Docker socket mounting with an unprivileged runtime (Rootless Docker, gVisor `runsc`, or Firecracker microVMs), add user authentication (OAuth2/JWT), and use distributed rate limiting (Redis).

---

## 5. Deployment & Physical Architecture

### 5.1 Host Requirements
- **Host OS:** Windows 10/11 (with WSL2), Linux (x86_64 or aarch64), macOS.
- **Host Memory:** Minimum 4 GB RAM (8 GB recommended when running Ollama `qwen2.5:3b`).
- **Disk Space:** ~5 GB for Docker images (`python:3.11-alpine`, `eclipse-temurin:17-jdk`) and Ollama weights.

### 5.2 Containerized Topology (`docker-compose.yml`)

```yaml
services:
  api:
    build:
      context: .
      dockerfile: Dockerfile.api
    ports:
      - "127.0.0.1:5000:5000"
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
    environment:
      - RATE_LIMIT_ENABLED=true
      - RATE_LIMIT_PER_MINUTE=60

  dashboard:
    build:
      context: .
      dockerfile: Dockerfile.dashboard
    ports:
      - "127.0.0.1:5001:5001"
    depends_on:
      api:
        condition: service_healthy
```
