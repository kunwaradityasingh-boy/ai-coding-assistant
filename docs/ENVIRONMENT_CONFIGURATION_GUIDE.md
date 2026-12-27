# ENVIRONMENT CONFIGURATION GUIDE

**Project:** AI Coding Assistant & Code Review Agent  
**Architecture:** 100% Docker-Free Local Subprocess Execution  
**Purpose:** Environment variables, defaults, and local runtime constraints.

---

## 1. Overview

Configuration is loaded from the host OS environment or a local `.env` file via `python-dotenv` (`src/review/ai_config.py`).

---

## 2. Environment Variables Reference

### Server & Network Settings

| Variable | Type | Default | Description |
| :--- | :---: | :---: | :--- |
| `HOST` | String | `127.0.0.1` | Bind address for API and Dashboard dev/waitress servers. Keep `127.0.0.1` for local use. |
| `PORT` | Integer | `5000` (API) / `5001` (UI) | TCP port for each service. |
| `FLASK_DEBUG` | Boolean | `false` | Enables Flask debug reloader. Keep `false` outside active debugging. |
| `CORS_ORIGINS` | CSV String | `http://127.0.0.1:5001,http://localhost:5001` | Additional allowed browser origins (must match `http(s)://host[:port]`; `*` is rejected). |

### AI Provider & Mode Settings

| Variable | Type | Default | Description |
| :--- | :---: | :---: | :--- |
| `AI_MODE` | String (`auto`, `online`, `offline`) | `auto` | Default review mode when not overridden per request. |
| `GEMINI_API_KEY` | String | `None` | Required only for `online` mode or `auto` Tier-1 Gemini reviews. |
| `GEMINI_MODEL` | String | `gemini-3-flash-preview` | Default Gemini model identifier (`src/review/gemini_client.py`). |
| `OLLAMA_BASE_URL` | URL | `http://127.0.0.1:11434` | Local Ollama HTTP endpoint. |
| `OLLAMA_MODEL` | String | `qwen2.5:3b` | Local Ollama model name. |
| `OLLAMA_TIMEOUT` | Integer (s) | `15` | HTTP timeout for local Ollama requests. |

### Rate Limiting & Payload Caps (API defaults in `apps/api/main.py`)

| Setting | Default | Description |
| :--- | :---: | :--- |
| `MAX_CONTENT_LENGTH` | `1048576` (1 MB) | Flask max HTTP request body size (`HTTP 413`). |
| `MAX_CODE_SIZE` | `65536` (64 KB) | Maximum source code string length (`HTTP 400`). |
| `RATE_LIMIT_ENABLED` | `true` | In-memory per-IP sliding-window limiter with stale-IP pruning. |
| `RATE_LIMIT_PER_MINUTE` | `60` | Requests/min per client IP before `HTTP 429`. |

---

## 3. Local Runtime Execution Constraints (Docker-Free)

| Constraint | Python Runner | Java Runner | Enforcement |
| :--- | :---: | :---: | :--- |
| **Execution Timeout** | `3` seconds | `10` seconds | `Popen.wait(timeout=...)` + process-tree termination |
| **Process-Tree Kill** | Yes | Yes | `taskkill /PID /T /F` (Windows) / `os.killpg(..., SIGKILL)` (POSIX) |
| **Output Limit** | `64 KB` / stream | `64 KB` / stream | Bounded concurrent pipe reader threads |
| **Memory Limit** | **Not enforced** | `-Xmx128m` (JVM heap only) | JVM flag only — native/off-heap memory is uncapped |
| **Interpreter Isolation** | `-I`, `PYTHONNOUSERSITE=1` | N/A | Minimal allowlisted environment variables |
| **Filesystem / Network** | **Not OS-isolated** | **Not OS-isolated** | Local subprocess runs under the current OS user |

---

## 4. Sample `.env`

```dotenv
HOST=127.0.0.1
FLASK_DEBUG=false

AI_MODE=auto
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3-flash-preview

OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_TIMEOUT=15
```
