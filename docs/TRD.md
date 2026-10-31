# Technical Requirements Document (TRD)
## AI Coding Assistant & Code Review Agent (Python MVP)

---

## 1. Project Overview & Scope

### 1.1 Purpose
The **AI Coding Assistant & Code Review Agent** is an educational, developer-assistance platform engineered to provide beginner Python students with deterministic code diagnostics, secure sandboxed execution, AI-powered contextual review, pedagogical explanations, and verified automated fixes.

### 1.2 Target Audience
- **Beginner Python Students & Bootcamp Learners**: Users requiring clear, non-intimidating error explanations and line-level guidance without complex jargon.
- **Computer Science Educators & Teaching Assistants**: Instructors seeking automated initial feedback pipelines for student exercises.
- **Automated Grading & Review Pipelines**: Systems requiring structured, deterministic evaluation of Python code before LLM inference.

### 1.3 Scope Boundaries
- **In Scope (Current Multi-Language Release)**:
  - Multi-language analysis and sandboxed execution: Python 3.11 and Java 17 (OpenJDK).
  - Abstract Syntax Tree (AST) parsing for Python and compiler-backed syntax validation for Java.
  - Static style and lint analysis via Flake8 (Python) and compiler warnings `-Xlint:all` (Java).
  - Isolated execution in locked-down, transient Docker containers (`python:3.11-slim` and `eclipse-temurin:17-jdk`).
  - Unified deterministic `CodeEvidence` collection with language discrimination.
  - Hybrid code review: Google Gemini (`gemini-3.6-flash`) with automatic, local rule-based fallback.
  - Beginner-friendly pedagogical tutoring with conceptual labels and progressive hints for Python (`ZeroDivisionError`) and Java (`ArithmeticException`).
  - Targeted automated code fixing for `ZeroDivisionError` (Python) and `ArithmeticException` (Java).
  - Independent semantic, compilation, and runtime fix verification.
  - Multi-language Flask REST API (`POST /run`, `POST /analyze`) with language dispatch, input validation, request size limits, restricted CORS, and IP rate limiting.
  - Production WSGI entrypoint (`apps/api/wsgi.py`), Gunicorn configuration (`gunicorn.conf.py`), and Waitress support.
  - Production containerization via `Dockerfile.api`, `Dockerfile.dashboard`, and `docker-compose.yml`.
  - Modern IDE web dashboard with language selector, code editor, live console, review tabs, and fix verification.
- **Out of Scope (Deferred to Future Milestones)**:
  - Multi-file projects, package hierarchies, and repository-wide analysis.
  - Additional languages (e.g., C++, Go, Rust).
  - Persistent user accounts, authentication, and database storage.
  - Arbitrary runtime code generation without safety guardrails.

---

## 2. System Architecture & Component Responsibilities

The system is organized into modular layers that enforce a strict separation of concerns between parsing, static analysis, containerized execution, AI reasoning, and automated repair.

```
┌─────────────────────────────────────────────────────────────┐
│                      Client Layer                           │
│     Flask Dashboard (Port 5001) / External API Consumers    │
└──────────────────────────────┬──────────────────────────────┘
                               │ HTTP / JSON
┌──────────────────────────────▼──────────────────────────────┐
│                   Application API Layer                     │
│                  apps/api/main.py (Flask)                   │
│         - Input validation & 1 MB payload protection        │
│         - In-memory rate limiting (60 req/min per IP)       │
│         - Restricted CORS (localhost:5001, 127.0.0.1:5001)  │
│         - Runner injection & endpoint routing               │
│         - WSGI Entrypoint: apps/api/wsgi.py                 │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│                    Evidence Pipeline                        │
│             src/analysis/evidence_builder.py                │
│  ┌───────────────────────┐       ┌───────────────────────┐  │
│  │  src/parser/ast_parser│       │src/analysis/flake8_...│  │
│  │  AST Syntax Validation│       │ Static Style Linting  │  │
│  └───────────┬───────────┘       └───────────┬───────────┘  │
│              │                               │              │
│              └───────────────┬───────────────┘              │
│                              │                              │
│              ┌───────────────▼───────────────┐              │
│              │   src/runtime/python_runner   │              │
│              │   Docker Isolated Execution   │              │
│              └───────────────┬───────────────┘              │
│                              ▼                              │
│                     CodeEvidence Schema                     │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│                    Downstream Services                      │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ src/review/review_service.py                          │  │
│  │   GeminiReviewer (AI) ──(fail/unset)──> LocalReviewer │  │
│  ├───────────────────────────────────────────────────────┤  │
│  │ src/tutor/local_tutor.py                              │  │
│  │   Beginner-friendly hints & conceptual explanations   │  │
│  ├───────────────────────────────────────────────────────┤  │
│  │ src/fixer/local_fixer.py                              │  │
│  │   AST-based targeted ZeroDivisionError repair         │  │
│  ├───────────────────────────────────────────────────────┤  │
│  │ src/verification/verifier.py                          │  │
│  │   Syntax + Semantic AST + Runtime verification        │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### 2.1 Component Catalog

| Component | Path | Responsibility |
| :--- | :--- | :--- |
| **API Server** | `apps/api/main.py` | Exposes `/health`, `/run`, and `/analyze`. Validates payloads, handles errors, enforces rate limits, orchestrates language dispatch. |
| **WSGI Entrypoint** | `apps/api/wsgi.py` | Standard WSGI application object (`application = app`) for Gunicorn and Waitress. |
| **Gunicorn Config** | `gunicorn.conf.py` | Production process model configuration (workers, threads, timeouts, access logging). |
| **Dashboard** | `apps/dashboard/app.py` | Lightweight Flask application serving the web interface on port 5001. |
| **AST Parser (Python)** | `src/parser/ast_parser.py` | Uses Python's native `ast` module to validate syntax, extracting line/column coordinates upon error. |
| **Java Parser** | `src/parser/java_parser.py` | Compiler-backed Java syntax and warning extractor using `javac -Xlint:all`. |
| **Static Analyzer (Python)**| `src/analysis/flake8_analyzer.py` | Runs Flake8 programmatically against in-memory source strings to detect style and lint issues. |
| **Docker Runner (Python)** | `src/runtime/python_runner.py` | Executes Python code inside a locked-down, transient Docker container with resource constraints. |
| **Docker Runner (Java)** | `src/runtime/java_runner.py` | Compiles and executes Java code inside isolated `eclipse-temurin:17-jdk` container with classname detection. |
| **Error Parser (Python)** | `src/runtime/error_parser.py` | Parses Python tracebacks to extract exception type, message, and execution line number. |
| **Error Parser (Java)** | `src/runtime/java_error_parser.py` | Parses `javac` compiler diagnostic errors and Java runtime stack traces (e.g. `ArithmeticException`). |
| **Evidence Builder (Python)**| `src/analysis/evidence_builder.py` | Coordinates Python parsing, linting, and execution into an immutable `CodeEvidence` object. |
| **Evidence Builder (Java)** | `src/analysis/java_evidence_builder.py`| Coordinates Java parsing, warning extraction, compilation, and execution into `CodeEvidence`. |
| **Review Service** | `src/review/review_service.py` | Dispatches review requests to `GeminiReviewer` if configured, falling back safely to `LocalReviewer`. |
| **Gemini Client** | `src/review/gemini_client.py` | Wraps Google GenAI SDK (`google-genai`), issuing structured JSON prompts to `gemini-3.6-flash`. |
| **Local Reviewer** | `src/review/local_reviewer.py` | Deterministic, rule-based reviewer evaluating syntax, static issues, runtime errors, and infrastructure failures. |
| **Local Tutor** | `src/tutor/local_tutor.py` | Pedagogical engine generating progressive hints and explanations for Python and Java runtime exceptions. |
| **Local Fixer (Python)** | `src/fixer/local_fixer.py` | AST-guided code rewriter that injects safe conditionals for `ZeroDivisionError`. |
| **Local Fixer (Java)** | `src/fixer/java_fixer.py` | Targeted code rewriter injecting defensive guards for Java division-by-zero defects. |
| **Verifier (Python)** | `src/verification/verifier.py` | Multi-stage verification engine checking Python syntax validity, semantic structure, and runtime success. |
| **Verifier (Java)** | `src/verification/java_verifier.py` | Multi-stage verification engine recompiling and executing proposed Java fixes in the sandbox. |

---

## 3. API Specifications & Contracts

### 3.1 Global Endpoint Controls
- **Payload Size Limit**: `MAX_CONTENT_LENGTH = 1 * 1024 * 1024` (1 MB). Requests exceeding this limit receive HTTP 413.
- **Rate Limiting**: In-memory sliding window limiter restricting requests to 60 per minute per IP on `/run` and `/analyze`. Exceeding this limit returns HTTP 429 `"Too many requests. Please slow down."` with `Retry-After: 60`. Bypassed in tests via `TESTING=true` or `RATE_LIMIT_ENABLED=false`.
- **CORS Allowed Origins**: `http://127.0.0.1:5001`, `http://localhost:5001`.
- **Content Type**: `application/json; charset=utf-8`.

---

### 3.2 Endpoint: `GET /health`
Returns the operational health of the API service (used by container healthcheck probes).

- **Request**: No body required.
- **Response (HTTP 200)**:
```json
{
  "status": "healthy"
}
```

---

### 3.3 Endpoint: `POST /run`
Executes raw code in the language-appropriate sandbox (Python 3.11 or Java 17) without triggering static analysis or AI review.

- **Request Schema**:
```json
{
  "code": "print(10 + 5)",
  "language": "python"
}
```
- **Validation Rules**:
  - Request body must be valid JSON (HTTP 400: `"Invalid JSON request."`).
  - `"code"` key is required (HTTP 400: `"Code is required."`).
  - `"code"` must be a string (HTTP 400: `"Code must be a string."`).
  - `"code"` must not be empty or whitespace (HTTP 400: `"Code cannot be empty."`).
  - `"language"` (optional): `"python"` or `"java"`. Defaults to `"python"` if omitted.
  - Unsupported languages receive HTTP 400: `{"success": false, "error": "Unsupported language: '<lang>'. Supported: ['python', 'java']"}`.

- **Success Response (HTTP 200)**:
```json
{
  "success": true,
  "stdout": "15\n",
  "stderr": "",
  "return_code": 0,
  "timed_out": false,
  "language": "python"
}
```

- **Runtime Error Response (HTTP 200)**:
```json
{
  "success": false,
  "stdout": "",
  "stderr": "Traceback (most recent call last):\n  File \"code.py\", line 1, in <module>\n    print(1 / 0)\nZeroDivisionError: division by zero\n",
  "return_code": 1,
  "timed_out": false,
  "language": "python"
}
```

- **Execution Timeout Response (HTTP 200)**:
```json
{
  "success": false,
  "stdout": "",
  "stderr": "Execution timed out.",
  "return_code": null,
  "timed_out": true,
  "language": "python"
}
```

- **Infrastructure Failure Response (HTTP 200)**:
```json
{
  "success": false,
  "stdout": "",
  "stderr": "Code execution sandbox is currently unavailable.",
  "return_code": null,
  "timed_out": false,
  "language": "python"
}
```

---

### 3.4 Endpoint: `POST /analyze`
Executes the full pipeline: syntax check, static analysis/warnings, sandbox execution, AI/local review, tutoring, automated fix, and fix verification for the selected language.

- **Request Schema**:
```json
{
  "code": "public class Main { public static void main(String[] args) { int a = 10; int b = 0; System.out.println(a / b); } }",
  "language": "java"
}
```
- **Language Dispatch**:
  - `"language": "python"` (or omitted): Routes to Python AST parser, Flake8 analyzer, and Python Docker sandbox.
  - `"language": "java"`: Routes to Java compiler parser, `javac -Xlint` warning extractor, and Java OpenJDK Docker sandbox.
  - Unsupported languages return HTTP 400.

- **Response Schema (HTTP 200)**:
```json
{
  "success": true,
  "review": {
    "summary": "The review found 1 issue(s).",
    "source": "local",
    "issues": [
      {
        "severity": "error",
        "category": "runtime",
        "message": "ZeroDivisionError: division by zero",
        "line": 3,
        "suggestion": "Check the reported line and understand why the operation caused the runtime error."
      }
    ],
    "positive_points": [
      "The Python code has valid syntax."
    ]
  },
  "tutor": {
    "concept": "Division by zero",
    "explanation": "Line 3 tries to divide a number by zero. Python does not allow division by zero.",
    "hints": [
      "Look at the value of the divisor.",
      "What happens when the divisor is 0?",
      "Can you check the divisor before performing division?"
    ],
    "next_step": "Try adding a condition that prevents division when the divisor is zero."
  },
  "fix": {
    "success": true,
    "fixed_code": "x = 10\ny = 0\nif y != 0:\n    print(x / y)\n",
    "explanation": "Added a check to ensure the divisor is not zero before division.",
    "changes": [
      "Wrap division with condition checking if divisor is non-zero"
    ]
  },
  "verification": {
    "success": true,
    "syntax_valid": true,
    "runtime_success": true,
    "errors": [],
    "details": {
      "ast_verified": true,
      "runtime_verified": true
    }
  }
}
```

---

## 4. Data Models & Schemas

The system relies on typed dataclasses located in `src/`:

### 4.1 `CodeEvidence` (`src/schemas/evidence.py`)
```python
@dataclass
class CodeEvidence:
    syntax_valid: bool
    ast_tree: ast.AST | None = None
    syntax_error: dict | None = None
    static_issues: list[dict] = field(default_factory=list)
    runtime_result: dict | None = None
    runtime_error: dict | None = None
```

### 4.2 `ReviewResult` & `ReviewIssue` (`src/review/review_result.py`)
```python
@dataclass
class ReviewIssue:
    severity: str        # "error" | "warning" | "info"
    category: str        # "syntax" | "static-analysis" | "runtime" | "system"
    message: str
    line: int | None = None
    suggestion: str | None = None

@dataclass
class ReviewResult:
    summary: str
    issues: list[ReviewIssue] = field(default_factory=list)
    positive_points: list[str] = field(default_factory=list)
    source: str = "local" # "gemini" | "local"
```

### 4.3 `TutorResult` (`src/tutor/tutor_result.py`)
```python
@dataclass
class TutorResult:
    explanation: str
    hints: list[str] = field(default_factory=list)
    concept: str | None = None
    next_step: str | None = None
```

### 4.4 `FixResult` (`src/fixer/fix_result.py`)
```python
@dataclass
class FixResult:
    success: bool
    fixed_code: str | None = None
    explanation: str | None = None
    changes: list[str] = field(default_factory=list)
```

### 4.5 `VerificationResult` (`src/verification/verification_result.py`)
```python
@dataclass
class VerificationResult:
    success: bool
    syntax_valid: bool
    runtime_success: bool
    errors: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)
```

---

## 5. Security & Isolation Architecture

### 5.1 Docker Sandbox Containment
Untrusted student code is executed exclusively inside containerized sandboxes with multi-layered containment flags.

#### 5.1.1 Python Sandbox (`python:3.11-slim`)
```bash
docker run --rm \
  --user 1000:1000 \
  --cap-drop ALL \
  --security-opt no-new-privileges:true \
  --network none \
  --read-only \
  --tmpfs /tmp \
  --cpus 1 \
  --memory 128m \
  --pids-limit 64 \
  -v <host_temp_file>:/tmp/code.py:ro \
  python@sha256:cd04730b8511def3fbf14204d66a0c1536f290b8e896ed5a94cd64cb15ac1356 \
  python /tmp/code.py
```

#### 5.1.2 Java Sandbox (`eclipse-temurin:17-jdk`)
The Java compiler (`javac`) and JVM runtime require adjusted memory and filesystem parameters:
- **JVM Metaspace & Heap**: The OpenJDK 17 runtime requires `--memory 256m` and JVM flag `-XX:MaxRAMPercentage=70.0 -Xmx128m`. Allocating only 128 MB causes immediate JVM OOM exit.
- **Compiled Bytecode Loading**: Compiling `.java` files generates `.class` bytecode in `/tmp`. The sandbox rootfs remains `--read-only`, while `/tmp` is mounted with `--tmpfs /tmp:rw,exec,nosuid,size=64m` so the JVM classloader can load compiled class files.
- **Execution Timeout**: 10.0 seconds to allow for both `javac` compilation and `java` execution.

```bash
docker run --rm \
  --user 1000:1000 \
  --cap-drop ALL \
  --security-opt no-new-privileges:true \
  --network none \
  --read-only \
  --tmpfs /tmp:rw,exec,nosuid,size=64m \
  --cpus 1 \
  --memory 256m \
  --pids-limit 64 \
  -v <host_temp_file>:/tmp/<ClassName>.java:ro \
  eclipse-temurin:17-jdk \
  sh -c "javac -d /tmp /tmp/<ClassName>.java && java -cp /tmp <ClassName>"
```

| Security Flag | Python Sandbox | Java Sandbox | Security Enforcement |
| :--- | :---: | :---: | :--- |
| `--network none` | Enabled | Enabled | Disables all ingress and egress network access. Prevents data exfiltration. |
| `--memory` | 128 MB | 256 MB | Caps RAM allocation. Exceeding limits triggers kernel OOM killer (exit 137). |
| `--cpus` | 1 core | 1 core | Caps container execution quota, preventing CPU exhaustion. |
| `--pids-limit` | 64 | 64 | Restricts spawned processes, preventing fork bombs. |
| `--read-only` | Rootfs | Rootfs | Mounts container root filesystem as strictly read-only. |
| `--user 1000:1000` | Enabled | Enabled | Runs containerized processes as an unprivileged user (non-root). |
| `--cap-drop ALL` | Dropped | Dropped | Drops all Linux capabilities from the container. |
| `no-new-privileges` | Enabled | Enabled | Prevents sub-processes from acquiring additional privileges. |
| `--tmpfs /tmp` | `noexec` | `exec,size=64m` | In-memory scratch space (Java requires `exec` for bytecode loading). |
| Source Mount | `:ro` | `:ro` | Mounts student source file as strictly read-only. |
| Execution Timeout | 3.0s | 10.0s | Hard timeout preventing infinite loops. |

### 5.2 Secret Hygiene
- API keys (`GEMINI_API_KEY`) are loaded via environment variables or a local `.env` file.
- `.env` is ignored by Git in `.gitignore`.
- `.env.example` contains only empty placeholder values.
- Secrets are never reflected in API error payloads or logged to stdout.

### 5.3 Production Container Architecture & Docker Socket Boundary
The production deployment uses `docker-compose.yml` to orchestrate the trusted API service and web Dashboard:

```
┌─────────────────────────────────────────────────────────────┐
│                      Host Docker Daemon                     │
└──────────────────────────────┬──────────────────────────────┘
                               │ /var/run/docker.sock
┌──────────────────────────────▼──────────────────────────────┐
│       Trusted Management Container (ai_coding_assistant_api)│
│  - Runs Gunicorn WSGI on port 5000                          │
│  - Holds Docker CLI client & socket mount                   │
│  - Untrusted code is NEVER executed inside this container   │
└──────────────────────────────┬──────────────────────────────┘
                               │ docker run (ephemeral sibling)
┌──────────────────────────────▼──────────────────────────────┐
│     Untrusted Sibling Sandbox Container (Transient)         │
│  - --network none, --read-only, --user 1000:1000, --memory  │
│  - Destroyed immediately upon process completion (--rm)     │
└─────────────────────────────────────────────────────────────┘
```

> [!WARNING]
> **Docker Socket Privilege Implications**: Mounting `/var/run/docker.sock` grants the trusted API container root-equivalent control over the host Docker daemon. The API container must be strictly maintained as a management plane; untrusted user inputs are executed exclusively in isolated sibling containers with dropped capabilities.

---

## 6. AI Integration & Fault Tolerance

### 6.1 Model Configuration
- **Model Name**: `gemini-3.6-flash`.
- **SDK**: `google-genai` (official Google GenAI SDK).
- **Format**: Structured output enforced via JSON schemas (`ReviewResult`).

### 6.2 Graceful Degradation Strategy
The system follows a zero-failure resilience contract regarding the AI service:
1. **Unset or Empty API Key**:
   - `ReviewService` initializes without raising exceptions.
   - All review requests automatically route to `LocalReviewer`.
   - Result metadata records `source="local"`.
2. **Upstream API Failure (Network / Timeout / Quota Exhaustion / 5xx)**:
   - `ReviewService` catches any exception emitted during `gemini_reviewer.review()`.
   - Logs exception details internally.
   - Instantly falls back to `LocalReviewer` with `source="local"`.
   - The user receives full deterministic review, tutoring, and fixes without 500 errors.

---

## 7. Non-Functional Requirements & Measurable Targets

| Metric | Target | Verification Method |
| :--- | :--- | :--- |
| **API Response Time (Local Pipeline)** | < 3.0s (excluding Docker startup) | Measured via pytest suite runs |
| **Sandbox Execution Timeout** | 3.0-5.0 seconds strict | Enforced via `subprocess.run(timeout=...)` |
| **Sandbox Memory Ceiling** | 128 MB | Enforced via Docker `--memory 128m` (Verified via OOM exit code 137) |
| **Sandbox Process Ceiling** | 64 processes | Enforced via Docker `--pids-limit 64` |
| **Max Payload Size** | 1 MB | Enforced via Flask `MAX_CONTENT_LENGTH` |
| **Rate Limit** | 60 requests/min per IP | Enforced via in-memory sliding window limiter |
| **Unit Test Suite Coverage** | 100% of core components | 57 unit tests passing in ~28s |
| **Offline Test Independence** | 0 external network/Docker calls | Validated via decoupled mock/runner architecture |

---

## 8. Known Limitations, Risks & Assumptions

### 8.1 Known Limitations
- **Fixer Scope**: Current automated fixing only targets `ZeroDivisionError`. Complex algorithmic errors or multi-line syntax defects are not auto-fixable in the MVP.
- **Single File Context**: The engine does not parse multi-module packages or external third-party imports outside the standard library.
- **Docker Host Dependency**: Live execution requires a local Docker engine. When absent, the system operates in degraded mode (`SandboxUnavailable`).

### 8.2 Known Risks
- **Upstream LLM Rate Limits**: High concurrent load without API quota could cause Gemini inference failures, gracefully absorbed by local review.
- **LLM Non-Determinism**: Even with structured outputs, AI models may occasionally provide varying stylistic advice.

### 8.3 Status of Specific Claims
- **Docker Memory-Limit Enforcement**: **VERIFIED (PROVEN)** via empirical integration test (`test_live_docker_cgroup_memory_limit_enforcement`). Allocations exceeding the limit trigger Linux kernel OOM killer (exit code 137).
- **Strix Integration**: **BLOCKED (Upstream Model Authorization on ChatGPT Subscription)**. Strix 1.6.2 executed in non-interactive quick mode; blocked by upstream Codex endpoint error 400 (`The model is not supported when using Codex with a ChatGPT account`).
- **Java Support**: Explicitly **DEFERRED** to the post-MVP major project milestone.
