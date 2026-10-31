# Low-Level Design (LLD)
## AI Coding Assistant & Code Review Agent

**Document Version:** 1.0.0  
**Status:** Approved / Verified  
**Date:** October 2026  
**Target Audience:** Software Developers, Systems Implementers, Academic Evaluators  

---

## 1. Introduction & Module Directory Mapping

This Low-Level Design (LLD) document provides an exhaustive, source-grounded technical specification of the internal architecture, classes, functions, interface signatures, data structures, control flows, and REST API schemas for the **AI Coding Assistant & Code Review Agent**.

The project repository (`ai-coding-assistant`) is organized into cohesive modules conforming to clean separation of concerns:

| Subsystem / Layer | Physical Directory | Primary Source Files | Functional Responsibility |
| :--- | :--- | :--- | :--- |
| **Domain Schemas** | `src/schemas/` | [`evidence.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/schemas/evidence.py) | Canonical data transfer objects (CodeEvidence). |
| **AST & Parsers** | `src/parser/` | [`ast_parser.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/parser/ast_parser.py), [`java_parser.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/parser/java_parser.py) | Structural AST validation (Python) and syntax heuristics (Java). |
| **Runtime Sandboxes** | `src/runtime/` | [`python_runner.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/runtime/python_runner.py), [`java_runner.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/runtime/java_runner.py), [`error_parser.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/runtime/error_parser.py), [`java_error_parser.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/runtime/java_error_parser.py) | Ephemeral Docker container lifecycles, resource limits, and stderr parsing. |
| **Evidence Pipeline** | `src/analysis/` | [`evidence_builder.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/analysis/evidence_builder.py), [`java_evidence_builder.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/analysis/java_evidence_builder.py), [`flake8_analyzer.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/analysis/flake8_analyzer.py) | Synthesizing AST, static linter issues, and runtime execution traces. |
| **AI Review Service** | `src/review/` | [`review_service.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/review/review_service.py), [`gemini_reviewer.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/review/gemini_reviewer.py), [`ollama_reviewer.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/review/ollama_reviewer.py), [`local_reviewer.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/review/local_reviewer.py), [`ollama_client.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/review/ollama_client.py), [`gemini_client.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/review/gemini_client.py) | Tri-mode review orchestration (Auto, Online, Offline) and prompt engineering. |
| **Automated Repair** | `src/fixer/` | [`local_fixer.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/fixer/local_fixer.py), [`java_fixer.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/fixer/java_fixer.py) | Targeted deterministic patching for division-by-zero exceptions. |
| **Verification** | `src/verification/` | [`verifier.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/verification/verifier.py), [`java_verifier.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/verification/java_verifier.py) | Independent containerized re-execution and semantic verification. |
| **Pedagogical Tutor**| `src/tutor/` | [`local_tutor.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/tutor/local_tutor.py) | Socratic explanation, concept extraction, and spoiler-free hints. |
| **API Gateway** | `apps/api/` | [`main.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/apps/api/main.py), [`wsgi.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/apps/api/wsgi.py) | REST API endpoints, in-memory IP rate limiting, request validation. |
| **Presentation Tier**| `apps/dashboard/` | [`app.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/apps/dashboard/app.py), `static/js/app.js`, `templates/index.html` | Dark-mode IDE web interface, mode selector, console output, review tabs. |

---

## 2. Data Models & Domain Schemas

### 2.1 CodeEvidence Schema
Defined in [`src/schemas/evidence.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/schemas/evidence.py), `CodeEvidence` is the central immutable factsheet passed between analyzers, reviewers, fixers, and tutors.

```python
@dataclass
class CodeEvidence:
    syntax_valid: bool
    ast_tree: Any | None = None
    syntax_error: dict | None = None
    static_issues: list[dict] = field(default_factory=list)
    runtime_result: dict | None = None
    runtime_error: dict | None = None
    language: str = "python"
```

**Field Invariants:**
- `syntax_valid == False` $\implies$ `syntax_error is not None` and `runtime_result is None`.
- `language` $\in \{\text{"python"}, \text{"java"}\}$.
- `syntax_error` dictionary structure: `{"type": str, "message": str, "line": int | None, "column": int | None}`.
- `runtime_error` dictionary structure: `{"type": str, "message": str, "line": int | None}`.
- `static_issues` element structure: `{"line": int, "column": int, "code": str, "message": str}`.

### 2.2 ReviewResult & ReviewIssue Schemas
Defined in [`src/review/review_result.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/review/review_result.py):

```python
@dataclass
class ReviewIssue:
    severity: str    # "error" | "warning" | "info"
    category: str    # "syntax" | "runtime" | "style" | "logic" | "system"
    message: str
    line: int | None
    suggestion: str

@dataclass
class ReviewResult:
    summary: str
    issues: list[ReviewIssue]
    positive_points: list[str]
    source: str      # "gemini" | "ollama" | "local" | "local-fallback"
```

### 2.3 TutorResult Schema
Defined in [`src/tutor/tutor_result.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/tutor/tutor_result.py):

```python
@dataclass
class TutorResult:
    explanation: str
    hints: list[str]
    concept: str
    next_step: str
```

### 2.4 FixResult Schema
Defined in [`src/fixer/fix_result.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/fixer/fix_result.py):

```python
@dataclass
class FixResult:
    success: bool
    fixed_code: str | None
    explanation: str
    changes: list[str]
```

### 2.5 VerificationResult Schema
Defined in [`src/verification/verification_result.py`](file:///C:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/src/verification/verification_result.py):

```python
@dataclass
class VerificationResult:
    success: bool
    syntax_valid: bool
    runtime_success: bool
    errors: list[str]
    details: dict | None = None
```

---

## 3. Subsystem Module Breakdown

### 3.1 Parser Subsystem (`src/parser/`)

#### 3.1.1 `ast_parser.py`
- **Function:** `parse_python_code(code: str) -> dict`
- **Description:** Uses Python's native `ast.parse(code)`. If successful, returns `{"success": True, "tree": AST, "error": None}`. If `SyntaxError` is raised, extracts line, column, and cleaned exception message: `{"success": False, "tree": None, "error": {"type": "SyntaxError", "message": str, "line": int, "column": int}}`.

#### 3.1.2 `java_parser.py`
- **Class:** `JavaParser`
- **Method:** `validate_syntax(code: str) -> dict`
- **Description:** Performs structural balance verification on braces `{}` and parentheses `()` while ignoring string literals and single/multi-line comments. If unbalanced, returns exact line number of the offending token.

---

### 3.2 Runtime & Sandbox Subsystem (`src/runtime/`)

#### 3.2.1 `python_runner.py`
- **Function:** `run_python_code(code: str, timeout: int = 3) -> dict`
- **Container Image:** `python:3.11-alpine` (pinned to digest: `cd04730b8511def3fbf14204d66a0c1536f290b8e896ed5a94cd64cb15ac1356`).
- **Security Flags:**
  ```bash
  docker run --rm --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges:true \
             --network none --read-only --tmpfs /tmp --cpus 1 --memory 128m --pids-limit 64 \
             -v <temp_file>:/tmp/code.py:ro python:3.11-alpine python /tmp/code.py
  ```
- **Error Detection:** `_is_docker_infrastructure_error(stderr: str) -> bool` checks for daemon connection failures or missing local images (`"Cannot connect to the Docker daemon"`, `"unable to find image"`, `"pull access denied"`), setting `infrastructure_error = True`.
- **Return Contract:**
  ```python
  {
      "success": bool,
      "return_code": int | None,
      "stdout": str,
      "stderr": str,
      "timed_out": bool,
      "infrastructure_error": bool
  }
  ```

#### 3.2.2 `java_runner.py`
- **Function:** `run_java_code(code: str, timeout: int = 6, compile_only: bool = False) -> dict`
- **Container Image:** `eclipse-temurin:17-jdk`.
- **Class Discovery:** `extract_class_name(code: str) -> str` parses `public class <Name>` or `class <Name>`, defaulting to `"Main"`.
- **Security Flags & JVM Memory:**
  ```bash
  docker run --rm --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges:true \
             --network none --read-only --tmpfs /tmp:rw,exec,nosuid,size=64m --cpus 1 \
             --memory 256m --pids-limit 64 -v <source_file>:/tmp/<Class>.java:ro \
             eclipse-temurin:17-jdk sh -c "javac -Xlint:all /tmp/<Class>.java -d /tmp && java -XX:MaxRAMPercentage=70.0 -Xmx128m -cp /tmp <Class>"
  ```
- **Return Contract:** Includes `class_name: str` and `is_compilation_error: bool`.

#### 3.2.3 `error_parser.py` & `java_error_parser.py`
- **Python:** `parse_runtime_error(stderr: str) -> dict` uses regex `r'(\w+Error):\s*(.+)'` and `r'File ".*", line (\d+)'` to identify the exception type, message, and execution line.
- **Java:**
  - `parse_java_compilation_error(stderr: str) -> dict | None`: Regex `r':(\d+):\s*error:\s*(.+)'` extracts source line and compiler message.
  - `parse_java_compiler_warnings(stderr: str) -> list[dict]`: Regex `r':(\d+):\s*warning:\s*(.+)'` parses `-Xlint` compiler warnings.
  - `parse_java_runtime_error(stderr: str) -> dict | None`: Regex `r'Exception in thread ".*" ([\w\.]+Exception):\s*(.+)'` and `at <Class>.<method>\(<Class>.java:(\d+)\)` extracts thread exceptions.

---

### 3.3 Evidence Building Subsystem (`src/analysis/`)

#### 3.3.1 `evidence_builder.py`
- **Function:** `build_code_evidence(code: str, runner=None) -> CodeEvidence`
- **Sequence:**
  1. `parse_python_code(code)`. If invalid, constructs `CodeEvidence(syntax_valid=False, syntax_error=...)`.
  2. If valid, runs `analyze_with_flake8(code)`.
  3. Executes code via `runner` (defaults to `run_python_code`).
  4. If execution timed out $\implies$ `runtime_error = {"type": "ExecutionTimeout", ...}`.
  5. If infrastructure failure $\implies$ `runtime_error = {"type": "SandboxUnavailable", ...}`.
  6. If return code $\ne 0 \implies$ `parse_runtime_error(stderr)`.
  7. Returns unified `CodeEvidence`.

#### 3.3.2 `java_evidence_builder.py`
- **Function:** `build_java_evidence(code: str, runner=None) -> CodeEvidence`
- **Sequence:** Compiles and executes code in single container invocation via `java_runner`. If compilation fails (`is_compilation_error=True`), returns `CodeEvidence(syntax_valid=False, syntax_error=comp_error, static_issues=warnings)`. If execution succeeds or throws runtime exception, returns `CodeEvidence(syntax_valid=True, ...)`.

---

### 3.4 AI Code Review Subsystem (`src/review/`)

#### 3.4.1 `ReviewService` (`src/review/review_service.py`)
Central orchestrator managing review modes:

```python
class ReviewService:
    def __init__(self, local_reviewer=None, ai_reviewer=_SENTINEL, ollama_reviewer=_SENTINEL, mode=None)
    def review(self, code: str, evidence: CodeEvidence, mode: Optional[str] = None) -> ReviewResult
```

**Mode Dispatch Logic:**
1. **`mode == "offline"`:**
   - Calls `self.ollama_reviewer.review(code, evidence)`.
   - If Ollama fails or raises exception $\implies$ falls back to `self.local_reviewer.review(evidence)` with `source = "local-fallback"`.
   - **Guaranteed invariant:** `GeminiReviewer` is strictly never called.
2. **`mode == "online"`:**
   - If `self.ai_reviewer is None` $\implies$ raises `RuntimeError("Online mode requires a configured Gemini AI provider...")`.
   - Calls `self.ai_reviewer.review(code, evidence)`. If cloud call fails, raises `RuntimeError(f"Online AI review failed: {err}")` (translated to HTTP 502).
3. **`mode == "auto"` (Default):**
   - **Tier 1:** Attempts `self.ai_reviewer.review(code, evidence)`.
   - **Tier 2:** If Gemini fails, attempts `self.ollama_reviewer.review(code, evidence)`.
   - **Tier 3:** If Ollama fails, executes deterministic `self.local_reviewer.review(evidence)` with `source = "local-fallback"`.

#### 3.4.2 `OllamaReviewer` & `OllamaClient` (`src/review/ollama_reviewer.py`, `ollama_client.py`)
- **Transport:** Native Python standard library `urllib.request` (zero third-party dependencies).
- **Target Endpoint:** `POST {base_url}/api/generate` (Default `http://127.0.0.1:11434/api/generate`).
- **Payload:** `{"model": "qwen2.5:3b", "prompt": str, "stream": False, "format": "json"}`.
- **Prompt Isolation:** Structured markdown prompt incorporating `code`, `evidence.syntax_valid`, `evidence.static_issues`, and `evidence.runtime_error`. Demands strict JSON conforming to `ReviewResult` schema.

#### 3.4.3 `GeminiReviewer` & `GeminiClient` (`src/review/gemini_reviewer.py`, `gemini_client.py`)
- **Transport:** Google GenAI Python SDK (`google-genai`).
- **Target Model:** Pinned to `gemini-3.6-flash`.
- **Structured Schema:** Uses Pydantic schema enforcing `summary`, `issues`, and `positive_points`.

#### 3.4.4 `LocalReviewer` (`src/review/local_reviewer.py`)
- Deterministic, offline rule engine analyzing `evidence`.
- Catches syntax errors, runtime exceptions (`ZeroDivisionError`, `ArithmeticException`, `IndexError`, `NullPointerException`), static linter warnings, and healthy code praise.
- When `evidence.runtime_error["type"] == "SandboxUnavailable"`, outputs a helpful system-level warning: `"Code execution sandbox is currently unavailable. Review is based on static analysis only."`

---

### 3.5 Automated Code Repair & Verification (`src/fixer/`, `src/verification/`)

#### 3.5.1 `LocalFixer` (`src/fixer/local_fixer.py`)
- Targeted repair for Python `ZeroDivisionError`.
- Parses AST to locate `ast.BinOp(op=ast.Div())`.
- Injects defensive conditional check:
  ```python
  if divisor != 0:
      result = dividend / divisor
  else:
      result = 0  # Default safe value
  ```
- Returns `FixResult(success=True, fixed_code=..., explanation=..., changes=[...])`.

#### 3.5.2 `JavaFixer` (`src/fixer/java_fixer.py`)
- Targeted repair for Java `ArithmeticException: / by zero`.
- Locates integer division `a / b` on the exception line.
- Replaces with safe ternary or guarded block: `(b != 0 ? a / b : 0)`.
- Returns `FixResult(success=True, fixed_code=...)`.

#### 3.5.3 `Verifier` & `JavaVerifier` (`src/verification/verifier.py`, `java_verifier.py`)
- **Method:** `verify(original_code: str, fixed_code: str) -> VerificationResult`
- **Verification Protocol:**
  1. Checks AST syntax validity of `fixed_code`. If syntax error $\implies$ returns `VerificationResult(success=False, syntax_valid=False)`.
  2. Compiles and executes `fixed_code` inside the Docker sandbox using injected `runner`.
  3. If runtime fails with non-zero exit code or timeout $\implies$ returns `VerificationResult(success=False, runtime_success=False, errors=[stderr])`.
  4. If runtime exit code == 0 $\implies$ returns `VerificationResult(success=True, syntax_valid=True, runtime_success=True)`.

---

### 3.6 Pedagogical Tutor Subsystem (`src/tutor/`)

#### 3.6.1 `LocalTutor` (`src/tutor/local_tutor.py`)
- **Method:** `teach(code: str, evidence: CodeEvidence) -> TutorResult`
- Socratic educational mentor that refuses to give away raw code solutions.
- Maps error types to conceptual explanations:
  - `ZeroDivisionError` / `ArithmeticException` $\implies$ Concept: "Mathematical Indeterminacy & Zero Division", Socratic Hint: "What does division actually represent? If you have 10 cookies and divide them among 0 people, how many does each person get?", Next Step: "Add a check before dividing to ensure the denominator is not zero."
  - `SyntaxError` $\implies$ Concept: "Language Grammar & Punctuation", Hint: "Look closely at the line number indicated. Did you forget a colon or bracket?", Next Step: "Check matching pairs of symbols."
  - `SandboxUnavailable` $\implies$ Concept: "Sandbox Environment", Hint: "The Docker daemon is not responding.", Next Step: "Verify Docker Desktop is running."

---

### 3.7 API Gateway Subsystem (`apps/api/main.py`)

- **Server:** Flask application running on `http://127.0.0.1:5000`.
- **CORS:** Strictly restricted to dashboard origins: `["http://127.0.0.1:5001", "http://localhost:5001"]`.
- **Payload Limit:** `MAX_CONTENT_LENGTH = 1 * 1024 * 1024` (1 MB body limit, HTTP 413).
- **Code Size Enforcement:** `MAX_CODE_SIZE = 64 * 1024` (64 KB code size limit, HTTP 400).
- **Rate Limiting:** `_check_rate_limit()` implements a 60-second sliding window per client IP (60 requests/minute limit). Returns HTTP 429 with `Retry-After: 60`. Automatically removes expired timestamps and cleans up idle IP keys to prevent memory leaks.

---

## 4. Sequence Diagrams

### 4.1 Sandboxed Code Execution (`POST /run`)

```mermaid
sequenceDiagram
    autonumber
    actor User as Student / Browser
    participant Dashboard as Dashboard (Port 5001)
    participant API as API Gateway (Port 5000)
    participant RateLimiter as Rate Limiter (In-Memory)
    participant Runner as Python/Java Runner
    participant Docker as Docker Daemon (CLI / Socket)

    User->>Dashboard: Click "Run Code"
    Dashboard->>API: POST /run {code, language}
    API->>RateLimiter: Check IP window (< 60 req/min)
    alt Rate limit exceeded
        RateLimiter-->>API: 429 Too Many Requests
        API-->>Dashboard: HTTP 429 {error: "Too many requests..."}
    else Request valid
        RateLimiter-->>API: OK
        API->>API: Validate code is string, non-empty, <= 64 KB
        alt Validation failed
            API-->>Dashboard: HTTP 400 {error: "..."}
        else Validation passed
            API->>Runner: run_python_code(code) or run_java_code(code)
            Runner->>Runner: Create temp dir & write code.py / Main.java
            Runner->>Docker: docker run --rm --network none --read-only ...
            Docker-->>Runner: stdout, stderr, exit_code
            Runner->>Runner: Clean up temporary directory
            Runner-->>API: {success, stdout, stderr, return_code, timed_out}
            API-->>Dashboard: HTTP 200 {success, stdout, stderr, ...}
            Dashboard-->>User: Render output in Terminal Console
        end
    end
```

### 4.2 Comprehensive Code Analysis & AI Review (`POST /analyze` in Auto Mode)

```mermaid
sequenceDiagram
    autonumber
    actor User as Student / Browser
    participant API as API Gateway (Port 5000)
    participant Evidence as EvidenceBuilder
    participant Sandbox as Docker Runner
    participant ReviewSvc as ReviewService
    participant Gemini as Gemini Cloud (2.5 Flash)
    participant Ollama as Local Ollama (qwen2.5:3b)
    participant Rules as Local Rule Engine
    participant Tutor as LocalTutor
    participant Fixer as LocalFixer / JavaFixer
    participant Verifier as Verifier

    User->>API: POST /analyze {code, language, mode: "auto"}
    API->>API: Validate size <= 64KB & rate limit
    API->>Evidence: build_code_evidence(code)
    Evidence->>Evidence: Parse AST (syntax check)
    opt Syntax Valid
        Evidence->>Sandbox: Execute code in container
        Sandbox-->>Evidence: Runtime results & stderr
    end
    Evidence-->>API: Unified CodeEvidence factsheet

    API->>ReviewSvc: review(code, evidence, mode="auto")
    alt Tier 1: Try Gemini
        ReviewSvc->>Gemini: generate_structured(prompt)
        Gemini-->>ReviewSvc: ReviewResult (source: "gemini")
    else Gemini Fails -> Tier 2: Try Ollama
        ReviewSvc->>Ollama: POST /api/generate
        Ollama-->>ReviewSvc: ReviewResult (source: "ollama")
    else Ollama Fails -> Tier 3: Local Rules
        ReviewSvc->>Rules: review(evidence)
        Rules-->>ReviewSvc: ReviewResult (source: "local-fallback")
    end
    ReviewSvc-->>API: review_result

    API->>Tutor: teach(code, evidence)
    Tutor-->>API: tutor_result (explanation, hints, concept)

    API->>Fixer: fix(code, evidence)
    Fixer-->>API: fix_result (fixed_code, changes)

    opt fix_result.success == True
        API->>Verifier: verify(original_code, fixed_code)
        Verifier->>Sandbox: Re-execute fixed_code in Docker
        Sandbox-->>Verifier: Re-run exit_code & stderr
        Verifier-->>API: verification_result (success: True/False)
    end

    API-->>User: HTTP 200 {success: True, review, tutor, fix, verification}
```

### 4.3 Air-Gapped Offline Mode Review (`mode: "offline"`)

```mermaid
sequenceDiagram
    autonumber
    participant API as API Gateway
    participant ReviewSvc as ReviewService
    participant Ollama as Local Ollama (11434)
    participant Rules as Local Rule Engine
    participant Cloud as Gemini Cloud API

    Note over API,Cloud: Air-Gap Invariant: Cloud API is NEVER invoked.
    API->>ReviewSvc: review(code, evidence, mode="offline")
    alt Ollama Available
        ReviewSvc->>Ollama: POST /api/generate {model: "qwen2.5:3b", ...}
        Ollama-->>ReviewSvc: JSON Review Response
        ReviewSvc-->>API: ReviewResult (source: "ollama")
    else Ollama Unavailable / Error
        ReviewSvc->>Rules: review(evidence)
        Rules-->>ReviewSvc: ReviewResult (source: "local-fallback")
        ReviewSvc-->>API: ReviewResult
    end
    Note over Cloud: Zero bytes sent to cloud
```

---

## 5. Exhaustive REST API Specification

### 5.1 `POST /run`
Executes submitted source code in the isolated Docker container.

- **URL:** `http://127.0.0.1:5000/run`
- **Method:** `POST`
- **Headers:** `Content-Type: application/json`
- **Request Body Schema:**
  ```json
  {
    "code": "print('Hello, world!')",
    "language": "python"
  }
  ```
  - `code` (string, required): Raw source code string (non-empty, maximum 65,536 bytes).
  - `language` (string, optional): `"python"` or `"java"`. Defaults to `"python"`.
- **Success Response (HTTP 200):**
  ```json
  {
    "success": true,
    "stdout": "Hello, world!\n",
    "stderr": "",
    "return_code": 0,
    "timed_out": false,
    "language": "python"
  }
  ```
- **Error Responses:**
  - `HTTP 400 Bad Request`: `{"success": false, "error": "Code cannot be empty."}` or `{"success": false, "error": "Code exceeds maximum allowed size of 64 KB."}`.
  - `HTTP 413 Payload Too Large`: `{"success": false, "error": "Request body is too large."}` (body > 1 MB).
  - `HTTP 429 Too Many Requests`: `{"success": false, "error": "Too many requests. Please slow down."}` (header `Retry-After: 60`).
  - `HTTP 500 Internal Server Error`: `{"success": false, "error": "Internal server error."}`.

---

### 5.2 `POST /analyze`
Performs end-to-end evidence collection, AI review, Socratic tutoring, automated fixing, and sandbox verification.

- **URL:** `http://127.0.0.1:5000/analyze`
- **Method:** `POST`
- **Headers:** `Content-Type: application/json`
- **Request Body Schema:**
  ```json
  {
    "code": "print(10 / 0)",
    "language": "python",
    "mode": "auto"
  }
  ```
  - `code` (string, required): Raw source code (maximum 64 KB).
  - `language` (string, optional): `"python"` | `"java"`. Defaults to `"python"`.
  - `mode` (string, optional): `"auto"` | `"online"` | `"offline"`. Defaults to configured `AI_MODE` (or `"auto"`).
- **Success Response (HTTP 200):**
  ```json
  {
    "success": true,
    "language": "python",
    "mode": "auto",
    "review": {
      "summary": "This code attempts to divide a number by zero, raising a ZeroDivisionError.",
      "source": "ollama",
      "issues": [
        {
          "severity": "error",
          "category": "runtime",
          "message": "division by zero",
          "line": 1,
          "suggestion": "Add a check to prevent dividing by zero."
        }
      ],
      "positive_points": ["Clean syntax structure."]
    },
    "tutor": {
      "explanation": "In mathematics and programming, division by zero is undefined.",
      "hints": ["Check your denominator value before dividing."],
      "concept": "Division by zero",
      "next_step": "Wrap the operation in a conditional check."
    },
    "fix": {
      "success": true,
      "fixed_code": "divisor = 0\nif divisor != 0:\n    print(10 / divisor)\nelse:\n    print(0)",
      "explanation": "Guarded division with defensive conditional check.",
      "changes": ["Added non-zero condition guard."]
    },
    "verification": {
      "success": true,
      "syntax_valid": true,
      "runtime_success": true,
      "errors": [],
      "details": {
        "return_code": 0,
        "stdout": "0\n",
        "stderr": ""
      }
    }
  }
  ```
- **Special Error Response (HTTP 502 Bad Gateway):**
  Triggered when `mode: "online"` is selected and the Google Gemini API fails (quota exhausted, invalid key, network timeout):
  ```json
  {
    "success": false,
    "error": "Online AI review failed: 429 RESOURCE_EXHAUSTED"
  }
  ```

---

### 5.3 `GET /health`
Liveness and readiness probe for orchestration and monitoring.

- **URL:** `http://127.0.0.1:5000/health`
- **Method:** `GET`
- **Response (HTTP 200):**
  ```json
  {
    "status": "healthy"
  }
  ```

---

### 5.4 `GET /` (Dashboard Server - Port 5001)
Serves the single-page IDE web interface.

- **URL:** `http://127.0.0.1:5001/`
- **Method:** `GET`
- **Response:** `HTTP 200 text/html` with `Cache-Control: no-cache, no-store, must-revalidate`.

---

## 6. Security Confinement Specification

The following parameters govern sandbox security across all runner invocations:

| Security Parameter | Flag / Directive | Security Rationale |
| :--- | :--- | :--- |
| **Network Egress** | `--network none` | Completely severs socket creation; prevents reverse shells, exfiltration, or LAN scanning. |
| **Filesystem State** | `--read-only` | Root filesystem cannot be modified, preventing malware persistence or tool tampering. |
| **Temporary Storage** | `--tmpfs /tmp:rw,exec,nosuid,size=64m` | In-memory ephemeral scratch space for bytecode execution; automatically discarded upon exit. |
| **User Identity** | `--user 1000:1000` | Unprivileged non-root user prevents host file takeover if mounted. |
| **Privilege Escalation**| `--security-opt no-new-privileges:true` | Blocks `setuid` binaries from gaining elevated capabilities. |
| **Linux Capabilities** | `--cap-drop ALL` | Strips all Linux root capabilities (`CAP_SYS_ADMIN`, `CAP_NET_RAW`, etc.). |
| **CPU Quotas** | `--cpus 1.0` | Prevents CPU starvation and infinite loop thread flooding. |
| **Memory Quotas** | `--memory 128m` (Python) / `256m` (Java) | Hard cgroup limit; kernel OOM killer terminates rogue allocators with exit code 137. |
| **Process Limits** | `--pids-limit 64` | Defeats fork bombs (`:(){ :|:& };:`). |
| **Execution Timeout** | Subprocess `timeout=3` (Python) / `6` (Java) | Prevents hanging or deadlocked child processes. |
