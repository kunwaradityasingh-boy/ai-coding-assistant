# Application Flow (AppFlow)
## AI Coding Assistant & Code Review Agent (Python & Java Dual-Engine)

This document provides visual flowcharts and state diagrams for every critical path in the system, reflecting the exact implementation logic in `apps/` and `src/`.

---

## 1. End-to-End Multi-Language Analysis Workflow (`POST /analyze`)

The core workflow executed when a client submits code to the `/analyze` endpoint:

```mermaid
flowchart TD
    Start(["Client submits POST /analyze { code, language }"]) --> ValidateInput{"Validate Input (JSON, non-empty string, <= 1MB)"}
    
    ValidateInput -- "Invalid" --> Return400["Return HTTP 400 Bad Request"]
    
    ValidateInput -- "Valid" --> CheckLang{"Language Dispatch"}
    
    CheckLang -- "Unsupported" --> Return400Lang["Return HTTP 400 Unsupported Language"]
    CheckLang -- "python (default)" --> BuildPyEvidence["build_code_evidence(code, runner)"]
    CheckLang -- "java" --> BuildJavaEvidence["build_java_code_evidence(code, java_runner)"]
    
    subgraph PyPipeline ["Python Pipeline (src/analysis/evidence_builder.py)"]
        BuildPyEvidence --> ParseAST["parse_python_code(code)"]
        ParseAST --> ASTValid{"AST Valid?"}
        ASTValid -- "No" --> PySyntaxEvidence["CodeEvidence: syntax_valid=False"]
        ASTValid -- "Yes" --> Flake8["analyze_with_flake8(code)"]
        Flake8 --> RunPySandbox["run_python_code in Docker (python:3.11-slim)"]
        RunPySandbox --> PyFullEvidence["CodeEvidence: syntax, static, runtime"]
    end
    
    subgraph JavaPipeline ["Java Pipeline (src/analysis/java_evidence_builder.py)"]
        BuildJavaEvidence --> ParseJava["parse_java_code(code) via javac"]
        ParseJava --> JavaSyntaxValid{"Syntax Valid?"}
        JavaSyntaxValid -- "No" --> JavaSyntaxEvidence["CodeEvidence: syntax_valid=False"]
        JavaSyntaxValid -- "Yes" --> JavaWarnings["Extract Compiler Warnings"]
        JavaWarnings --> RunJavaSandbox["run_java_code in Docker (eclipse-temurin:17-jdk)"]
        RunJavaSandbox --> JavaFullEvidence["CodeEvidence: syntax, warnings, runtime"]
    end
    
    PySyntaxEvidence --> Downstream
    PyFullEvidence --> Downstream
    JavaSyntaxEvidence --> Downstream
    JavaFullEvidence --> Downstream
    
    subgraph Downstream ["Review, Tutoring, Fixing & Verification"]
        Downstream --> AIReview["ReviewService: Gemini Review with Local Fallback"]
        AIReview --> Tutor["LocalTutor: Generate Hints & Concepts (Py/Java)"]
        Tutor --> Fixer{"Select Fixer by Language"}
        Fixer -- "python" --> PyFixer["LocalFixer: AST-based ZeroDivisionError fix"]
        Fixer -- "java" --> JavaFixer["JavaFixer: Targeted ArithmeticException fix"]
        
        PyFixer --> FixSuccess{"Fix Generated?"}
        JavaFixer --> FixSuccess
        
        FixSuccess -- "No" --> NoVerification["Set verification = None"]
        FixSuccess -- "Yes" --> Verifier["Verifier / JavaVerifier: Recompile & Execute in Sandbox"]
        Verifier --> VerificationDone["Attach VerificationResult"]
    end
    
    NoVerification --> AssembleResponse["Assemble final JSON payload with language"]
    VerificationDone --> AssembleResponse
    
    AssembleResponse --> Return200(["Return HTTP 200 OK"])
```

---

## 2. API Request and Response Lifecycle

Detailed request lifecycle from network ingress to error handling and serialization:

```mermaid
sequenceDiagram
    autonumber
    actor Client as User / Dashboard
    participant API as Flask API (apps/api/main.py)
    participant Pipe as Pipeline Orchestrator
    participant Exec as Execution Runner
    participant Gemini as Google Gemini API

    Client->>API: POST /analyze { "code": "..." }
    
    alt Content-Length > 100 KB
        API-->>Client: 413 Request Entity Too Large
    else Invalid JSON or Empty Code
        API-->>Client: 400 Bad Request
    else Valid Payload
        API->>Pipe: build_code_evidence(code, runner)
        
        opt Syntax is Valid
            Pipe->>Exec: runner(code)
            Exec-->>Pipe: { success, stdout, stderr, timed_out, infrastructure_error }
        end
        Pipe-->>API: CodeEvidence object
        
        API->>Pipe: ReviewService.review(code, evidence)
        alt Gemini Key Present & Online
            Pipe->>Gemini: generate_content(prompt, schema)
            Gemini-->>Pipe: Structured Review JSON
        else Key Missing or Gemini Error
            Pipe->>Pipe: LocalReviewer.review(evidence)
        end
        
        API->>Pipe: LocalTutor.teach(code, evidence)
        API->>Pipe: LocalFixer.fix(code, evidence)
        
        opt Fix Produced
            API->>Pipe: Verifier.verify(original_code, fixed_code)
            Pipe->>Exec: runner(fixed_code)
            Exec-->>Pipe: Execution verification
        end
        
        API-->>Client: 200 OK { success: true, review, tutor, fix, verification }
    end
```

---

## 3. AST Parsing & Static Analysis Pipeline

How the system checks code structure prior to execution:

```mermaid
flowchart TD
    InputCode["Source Code String"] --> ASTParser["ast.parse(code)"]
    
    ASTParser -- "SyntaxError Caught" --> ExtractSyntaxErr["Extract line, column, error message"]
    ExtractSyntaxErr --> BuildSyntaxEvidence["CodeEvidence: syntax_valid = False"]
    BuildSyntaxEvidence --> HaltExecution["HALT: Do NOT invoke Docker Sandbox runner"]
    
    ASTParser -- "AST Tree Generated" --> ASTSuccess["CodeEvidence: syntax_valid = True"]
    ASTSuccess --> Flake8Analyzer["analyze_with_flake8(code)"]
    
    subgraph Flake8Process ["In-Memory Flake8 Execution"]
        Flake8Analyzer --> RunFlake8["Flake8 Application run via StringIO/temporary capture"]
        RunFlake8 --> ParseIssues["Extract rule code, line number, issue message"]
        ParseIssues --> StaticList["static_issues list populated"]
    end
    
    StaticList --> ProceedToRunner["Proceed to Docker sandbox execution"]
```

---

## 4. Sandboxed Execution & Infrastructure Outage Flow

Execution of student code in Docker and how infrastructure failures are isolated:

```mermaid
flowchart TD
    ExecCall["runner(code) invoked"] --> WriteTemp["Write code to temporary host file"]
    WriteTemp --> SpawnDocker["docker run --rm --network none --memory 128m --cpus 0.5 --pids-limit 32 --read-only --user nobody ..."]
    
    SpawnDocker --> TimeoutWatchdog{"Subprocess Completes within 5.0s?"}
    
    TimeoutWatchdog -- "No" --> KillProc["Terminate Docker container"]
    KillProc --> TimeoutResult["Result: timed_out = True, stderr = 'Execution timed out.'"]
    
    TimeoutWatchdog -- "Yes" --> CheckStderr{"Analyze exit code and stderr"}
    
    CheckStderr -- "Exit 0" --> SuccessResult["Result: success = True, stdout captured"]
    
    CheckStderr -- "Exit != 0" --> CheckDaemonMarker{"Does stderr contain Docker daemon offline markers?"}
    
    CheckDaemonMarker -- "Yes (Daemon offline / connection refused)" --> InfraFailure["Result: infrastructure_error = True, success = False"]
    InfraFailure --> InfraEvidence["evidence.runtime_error = {'type': 'SandboxUnavailable'}"]
    InfraEvidence --> SystemReview["LocalReviewer: category='system', line=None, no code blame"]
    InfraEvidence --> SystemTutor["LocalTutor: concept='Sandbox environment', advice to retry"]
    
    CheckDaemonMarker -- "No (Genuine Python Exception)" --> RuntimeFailure["Result: success = False, stderr contains traceback"]
    RuntimeFailure --> ParseTraceback["parse_runtime_error(stderr)"]
    ParseTraceback --> StudentErrorEvidence["evidence.runtime_error = {'type': error_type, 'line': line}"]
    StudentErrorEvidence --> StudentReview["LocalReviewer: category='runtime', line=line"]
    StudentErrorEvidence --> StudentTutor["LocalTutor: pedagogical hints on student code"]
```

---

## 5. AI Review & Local Fallback Decision Tree

How the review service decides between Gemini AI and the local deterministic reviewer:

```mermaid
flowchart TD
    StartReview["ReviewService.review(code, evidence)"] --> CheckKey{"Is GEMINI_API_KEY configured and non-empty?"}
    
    CheckKey -- "No" --> FallbackLocal1["Use LocalReviewer directly"]
    FallbackLocal1 --> LocalOutput1["ReviewResult: source = 'local'"]
    
    CheckKey -- "Yes" --> AttemptGemini["Call GeminiReviewer with gemini-3.6-flash"]
    
    AttemptGemini --> CallSuccess{"API Call Succeeded without Exception?"}
    
    CallSuccess -- "Yes" --> ParseGemini["Parse Structured Review JSON"]
    ParseGemini --> ValidSchema{"Schema Validated?"}
    ValidSchema -- "Yes" --> GeminiOutput["ReviewResult: source = 'gemini'"]
    ValidSchema -- "No" --> FallbackLocal2["Log warning & Fallback to LocalReviewer"]
    
    CallSuccess -- "No (Quota / Network / 5xx)" --> LogException["Log exception details safely"]
    LogException --> FallbackLocal2
    FallbackLocal2 --> LocalOutput2["ReviewResult: source = 'local'"]
```

---

## 6. Fixer & Independent Verification Workflow

How `LocalFixer` targets bugs and `Verifier` ensures fixes are safe and valid:

```mermaid
flowchart TD
    StartFix["LocalFixer.fix(code, evidence)"] --> CheckBug{"runtime_error.type == 'ZeroDivisionError'?"}
    
    CheckBug -- "No" --> NoFix["Return FixResult: success = False (No fix generated)"]
    NoFix --> SkipVerification["verifier skipped, verification = None"]
    
    CheckBug -- "Yes" --> InspectAST["Walk AST looking for ast.BinOp with ast.Div"]
    InspectAST --> CheckGuard{"Is division already protected by an if check?"}
    
    CheckGuard -- "Yes" --> CannotFix["Return FixResult: success = False"]
    CheckGuard -- "No" --> GenerateFix["Rewrite code adding non-zero divisor guard"]
    GenerateFix --> ReturnFix["Return FixResult: success = True, fixed_code"]
    
    ReturnFix --> StartVerify["Verifier.verify(original_code, fixed_code)"]
    
    subgraph MultiStageVerifier ["3-Stage Independent Verification"]
        StartVerify --> Stage1["Stage 1: ast.parse(fixed_code)"]
        Stage1 -- "Fails" --> RejectSyntax["Verification Failed: Syntax invalid"]
        
        Stage1 -- "Passes" --> Stage2["Stage 2: AST Semantic Comparison"]
        Stage2 --> CompareAST{"Are critical original AST nodes preserved?"}
        CompareAST -- "No (e.g. Code was erased)" --> RejectSemantic["Verification Failed: Semantic mismatch"]
        
        CompareAST -- "Yes" --> Stage3["Stage 3: Execute fixed_code via runner"]
        Stage3 --> ExecResult{"Fixed code executes with return_code == 0?"}
        ExecResult -- "No (Still throws runtime error)" --> RejectRuntime["Verification Failed: Runtime failure"]
        
        ExecResult -- "Yes" --> VerificationSuccess["Verification Succeeded: success = True"]
    end
    
    RejectSyntax --> AttachVerification["Attach VerificationResult to API response"]
    RejectSemantic --> AttachVerification
    RejectRuntime --> AttachVerification
    VerificationSuccess --> AttachVerification
```

---

## 7. Error State & Feedback Mapping

Comprehensive state matrix mapping internal diagnostic flags to final client-facing responses:

```mermaid
stateDiagram-v2
    [*] --> Ingress
    
    Ingress --> SyntaxInvalid: AST syntax error detected
    Ingress --> CleanCode: AST valid, no lint issues, exit 0
    Ingress --> StaticIssues: AST valid, Flake8 style violations
    Ingress --> RuntimeFault: Exit != 0, Python Traceback parsed
    Ingress --> SandboxTimeout: Subprocess exceeded 5.0s
    Ingress --> InfrastructureOutage: Docker daemon offline / missing

    state SyntaxInvalid {
        [*] --> SyntaxFeedback: category = "syntax", severity = "error"
        SyntaxFeedback --> TutorSyntax: concept = "Python syntax"
        TutorSyntax --> NoFixGenerated: fix.success = false
    }

    state CleanCode {
        [*] --> PositiveFeedback: positive_points = ["Valid syntax", "Executed successfully"]
        PositiveFeedback --> TutorReasoning: concept = "Code reasoning"
        TutorReasoning --> NoFixNeeded: fix.success = false, verification = null
    }

    state StaticIssues {
        [*] --> LintFeedback: category = "static-analysis", severity = "warning"
    }

    state RuntimeFault {
        [*] --> RuntimeReview: category = "runtime", severity = "error", line = N
        RuntimeReview --> TutorConcept: concept = "Division by zero" or error_type
        TutorConcept --> AttemptFix: invoke LocalFixer
    }

    state SandboxTimeout {
        [*] --> TimeoutReview: category = "runtime", message = "Exceeded execution time"
        TimeoutReview --> TutorLoop: concept = "Loop termination"
    }

    state InfrastructureOutage {
        [*] --> SystemReview: category = "system", severity = "warning", line = null
        SystemReview --> TutorEnv: concept = "Sandbox environment"
        TutorEnv --> NonBlamingAdvice: "Not a problem with your code. Retry when sandbox is online."
    }
```
