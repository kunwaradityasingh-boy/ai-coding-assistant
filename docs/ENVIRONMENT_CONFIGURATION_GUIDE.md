# ENVIRONMENT CONFIGURATION GUIDE

**Project:** AI Coding Assistant & Code Review Agent  
**Purpose:** Specification of environment variables, defaults, validation rules, and configuration lifecycles.

---

## 1. Overview

The AI Coding Assistant uses standard Twelve-Factor environment configuration. Environment variables are loaded at startup from the host operating system environment or from a local `.env` file via `python-dotenv` / container orchestrators.

---

## 2. Configuration Parameters Reference

### API & Network Settings

| Variable Name | Type | Default | Production Recommendation | Description |
| :--- | :---: | :---: | :---: | :--- |
| `PORT` | Integer | `5000` (API) / `5001` (UI) | `5000` / `5001` | TCP port for the HTTP server to bind to. |
| `FLASK_DEBUG` | Boolean | `false` | `false` | Enables Flask hot reloading and interactive debug pages. **Must always be `false` in production.** |
| `CORS_ALLOWED_ORIGINS` | CSV String | `http://localhost:5001,http://127.0.0.1:5001` | Explicit production domain(s) | Comma-separated list of browser origins permitted to query the API. Wildcard `*` is explicitly rejected. |
| `MAX_CONTENT_LENGTH` | Integer (Bytes) | `1048576` (1 MB) | `1048576` | Hard HTTP request payload ceiling enforced by Flask. |

### AI Provider & Mode Settings

| Variable Name | Type | Default | Description |
| :--- | :---: | :---: | :--- |
| `DEFAULT_REVIEW_MODE` | String (`auto`, `online`, `offline`) | `auto` | Fallback review mode if request does not specify one. In `auto`, Gemini is prioritized if configured; otherwise gracefully falls back to Ollama or local rules. |
| `GEMINI_API_KEY` | String | `""` | Google Gemini API key. Required only for `online` mode or `auto` cloud analysis. |
| `GEMINI_MODEL` | String | `gemini-2.5-flash` | Cloud model identifier for Google Gemini API inference. |
| `OLLAMA_BASE_URL` | URL | `http://127.0.0.1:11434` | Base HTTP endpoint for the local Ollama daemon. In Docker, use `http://host.docker.internal:11434`. |
| `OLLAMA_MODEL` | String | `qwen2.5:3b` | Local model name installed in Ollama. Must be pulled via `ollama pull <name>`. |

### Security & Rate Limiting

| Variable Name | Type | Default | Description |
| :--- | :---: | :---: | :--- |
| `RATE_LIMIT_ENABLED` | Boolean | `true` | Activates in-memory sliding window rate limiter on `/run` and `/analyze`. |
| `RATE_LIMIT_PER_MINUTE` | Integer | `60` | Maximum allowed API calls per client IP within a 60-second window before HTTP 429 is returned. |

### Execution Sandbox Constraints

| Parameter | Python Default | Java Default | Enforcement Level |
| :--- | :---: | :---: | :--- |
| **Execution Timeout** | 5 seconds | 10 seconds | Subprocess `timeout=` kill |
| **Memory Ceiling** | 128 MB | 512 MB | Docker `--memory` flag |
| **CPU Quota** | 0.5 cores | 0.5 cores | Docker `--cpus` flag |
| **PID Ceiling** | 32 processes | 32 processes | Docker `--pids-limit` flag |
| **Network Egress** | None | None | Docker `--network none` flag |
| **Filesystem State** | Read-Only | Read-Only | Docker `--read-only` flag |
| **User ID** | `nobody` (65534) | Unprivileged (1000) | Docker `--user` flag |

---

## 3. Sample `.env` Configuration

```env
# Server
PORT=5000
FLASK_DEBUG=false

# AI Mode & Keys
DEFAULT_REVIEW_MODE=auto
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash

# Local AI (Ollama)
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b

# Security & CORS
RATE_LIMIT_ENABLED=true
RATE_LIMIT_PER_MINUTE=60
CORS_ALLOWED_ORIGINS=http://localhost:5001,http://127.0.0.1:5001
```
