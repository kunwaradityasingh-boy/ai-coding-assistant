# REST API DOCUMENTATION: AI CODING ASSISTANT

**Base URL:** `http://127.0.0.1:5000`  
**Content-Type:** `application/json`  
**Protocol:** HTTP/1.1  

---

## 1. Endpoints Overview

| Method | Path | Summary | Rate Limited | Auth Required |
| :---: | :--- | :--- | :---: | :---: |
| `GET` | `/health` | Server and engine health telemetry | No | No |
| `POST` | `/run` | Execute code directly inside isolated Docker sandbox | Yes (60/min) | No |
| `POST` | `/analyze` | Multi-tier static, runtime, AI review, fix & tutoring | Yes (60/min) | No |

---

## 2. Endpoint Details

### 1. Health Probe (`GET /health`)

Returns real-time availability of execution sandboxes, AI models, and supported options.

#### Response (HTTP 200 OK):
```json
{
  "status": "healthy",
  "docker_sandbox": {
    "available": true,
    "engine": "docker"
  },
  "ai_providers": {
    "gemini": {
      "configured": true
    },
    "ollama": {
      "available": true,
      "model": "qwen2.5:3b"
    }
  },
  "supported_languages": [
    "python",
    "java"
  ],
  "supported_modes": [
    "auto",
    "online",
    "offline"
  ]
}
```

---

### 2. Code Runner (`POST /run`)

Executes Python or Java code in an isolated Docker sandbox.

#### Request Body:
```json
{
  "code": "print('Hello, world!')",
  "language": "python"
}
```

#### Fields:
- `code` (string, required): Source code to execute. Max size 64 KB.
- `language` (string, optional): `"python"` (default) or `"java"`.

#### Response (HTTP 200 OK):
```json
{
  "success": true,
  "stdout": "Hello, world!\n",
  "stderr": "",
  "return_code": 0,
  "timed_out": false,
  "infrastructure_error": false
}
```

#### Error Responses:
- **HTTP 400 Bad Request:** Missing/empty `code`, unsupported `language`, or payload > 64 KB.
- **HTTP 429 Too Many Requests:** Burst limit exceeded.

---

### 3. Analyze & Review (`POST /analyze`)

Performs deterministic static analysis, sandboxed execution, AI code review, automated fix generation, fix verification, and beginner-friendly tutoring.

#### Request Body:
```json
{
  "code": "x = 10\ny = 0\nprint(x / y)",
  "language": "python",
  "mode": "offline"
}
```

#### Fields:
- `code` (string, required): Source code to inspect. Max size 64 KB.
- `language` (string, optional): `"python"` or `"java"`. Default: `"python"`.
- `mode` (string, optional): `"auto"` (default), `"online"` (Gemini required), or `"offline"` (Ollama / Local rules only).

#### Response (HTTP 200 OK):
```json
{
  "success": true,
  "language": "python",
  "mode": "offline",
  "evidence": {
    "syntax_valid": true,
    "static_issues_count": 0,
    "runtime": {
      "success": false,
      "exit_code": 1,
      "stdout": "",
      "stderr": "ZeroDivisionError: division by zero",
      "timed_out": false,
      "infrastructure_error": false
    }
  },
  "review": {
    "summary": "Division by zero error detected on line 3.",
    "source": "ollama",
    "issues": [
      {
        "severity": "error",
        "category": "runtime",
        "message": "division by zero",
        "line": 3,
        "suggestion": "Check that the divisor is not zero before dividing."
      }
    ]
  },
  "fix": {
    "success": true,
    "fixed_code": "x = 10\ny = 0\nif y != 0:\n    print(x / y)\nelse:\n    print('Cannot divide by zero')",
    "explanation": "Guarded division statement with zero check.",
    "changes": [
      "Added conditional check before division"
    ]
  },
  "verification": {
    "success": true,
    "error_message": "",
    "runtime_verified": true
  },
  "tutor": {
    "explanation": "You cannot divide a number by zero in mathematics or computer programs.",
    "hint": "Try wrapping your division in an if condition.",
    "concept": "Zero Division"
  }
}
```

#### Error Responses:
- **HTTP 400 Bad Request:** Invalid JSON, empty code, payload > 64 KB, or invalid mode.
- **HTTP 502 Bad Gateway:** Upstream AI provider failure (e.g. invalid Gemini key or offline Ollama when in explicit online mode).
- **HTTP 429 Too Many Requests:** Burst rate limit exceeded.
