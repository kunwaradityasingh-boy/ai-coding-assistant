# Project Handover, Deployment & Operational Manual
## AI Coding Assistant & Code Review Agent

**Document Version:** 1.0.0  
**Status:** Approved / Verified  
**Date:** October 2026  
**Target Audience:** Academic Evaluators, Computer Science Faculty, System Administrators, Successor Developers  

---

## 1. Project Overview & Handover Objective

The **AI Coding Assistant & Code Review Agent** is a multi-language educational code review and execution assistant designed for beginner programming students. It provides deterministic code execution in locked-down Docker sandboxes, tri-mode AI code review (**Auto**, **Online**, **Offline**), automated code repair with sandbox re-verification, and Socratic tutoring for **Python 3.11** and **Java 17 (OpenJDK)**.

This manual serves as the primary operational and handover reference for project evaluators and successor engineers. It details system prerequisites, one-time offline asset caching, local configuration, daemon startup, testing commands, and a comprehensive troubleshooting guide.

---

## 2. System Prerequisites

The following software must be installed on the host system:

| Software | Minimum Version | Verified Version | Purpose |
| :--- | :---: | :---: | :--- |
| **Operating System** | Windows 10/11, Ubuntu 22.04+, or macOS 13+ | Windows 11 Pro 64-bit | Host runtime. |
| **Python** | 3.11.x | Python 3.11.9 | Core API gateway, static parsers, and test suite. |
| **Docker Desktop / Engine** | 24.0+ | Docker Desktop 4.30+ | Ephemeral, isolated child containers for untrusted student code. |
| **Ollama** | 0.3.0+ | Ollama 0.3.14 | Local LLM inference server for air-gapped Offline mode. |
| **Node.js** | 18.0+ | Node.js v20.x | Static JavaScript syntax validation (`node --check`). |
| **Git** | 2.40+ | Git 2.43+ | Version control. |

---

## 3. Installation & Environment Configuration

### 3.1 Clone the Repository & Initialize Virtual Environment

```powershell
# 1. Clone repository
git clone https://github.com/kunwaradityasingh-boy/ai-coding-assistant.git
cd ai-coding-assistant

# 2. Create Python 3.11 virtual environment
python -m venv .venv

# 3. Activate virtual environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1
# (On Linux / macOS: source .venv/bin/activate)

# 4. Install dependencies
pip install -r requirements.txt
```

---

### 3.2 Configure Environment Variables (`.env`)

Copy the provided `.env.example` template to `.env`:

```powershell
Copy-Item .env.example .env
```

Open `.env` in any text editor. The default configuration is ready for **local and offline use**:

```dotenv
# =================================================================
# AI Operational Mode: auto | offline | online
# =================================================================
AI_MODE=auto

# =================================================================
# Online Cloud Provider: Google Gemini
# Required ONLY when AI_MODE=online or for Tier-1 of AI_MODE=auto
# =================================================================
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.6-flash

# =================================================================
# Offline Local Provider: Ollama Daemon
# Required for zero-cloud air-gapped review
# =================================================================
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_TIMEOUT=15

# =================================================================
# API Security & Rate Limiting
# =================================================================
RATE_LIMIT_PER_MINUTE=60
MAX_CODE_SIZE=65536
```

> [!IMPORTANT]
> **Secret Hygiene Notice:**
> - `GEMINI_API_KEY` is **never required** for Offline mode or local rule evaluation.
> - The application never crashes if `GEMINI_API_KEY` is missing; it will seamlessly fall back to local Ollama or local deterministic rules.
> - `.env` is explicitly registered in `.gitignore`. Never commit API keys to version control.

---

## 4. One-Time Setup for Offline / Local Execution

For complete offline or air-gapped operation, the required Docker sandbox images and Ollama weights must be pre-downloaded onto the machine:

### 4.1 Pre-Pull Docker Sandbox Images
The execution sandboxes require two lightweight container images:

```powershell
# 1. Python 3.11 Alpine container image (~55 MB)
docker pull python:3.11-alpine

# 2. Eclipse Temurin OpenJDK 17 container image (~300 MB)
docker pull eclipse-temurin:17-jdk
```

### 4.2 Install Local Ollama Coding Model
If running offline AI code reviews:

```powershell
# 1. Verify Ollama is running on host
curl http://127.0.0.1:11434

# 2. Pull the optimized Qwen 2.5 3B parameters coding model (~1.9 GB)
ollama pull qwen2.5:3b
```

Once pulled, these assets remain cached on the local drive permanently and require zero ongoing internet access.

---

## 5. Application Startup & Execution

### Option A: Local Development Startup (Recommended)

Start the REST API Gateway and Web Dashboard in two separate terminal windows:

```powershell
# =============================================================
# Terminal 1: Start REST API Gateway (Port 5000)
# =============================================================
.\.venv\Scripts\Activate.ps1
python apps/api/main.py

# Expected Output:
#  * Running on http://127.0.0.1:5000
#  * Application startup complete
```

```powershell
# =============================================================
# Terminal 2: Start IDE Web Dashboard (Port 5001)
# =============================================================
.\.venv\Scripts\Activate.ps1
python apps/dashboard/app.py

# Expected Output:
#  * Running on http://127.0.0.1:5001
```

Open your browser to:
```text
http://127.0.0.1:5001
```

---

### Option B: Containerized Startup via Docker Compose

To run both services in production containers:

```powershell
docker compose up --build
```

- **API:** `http://127.0.0.1:5000`
- **Dashboard:** `http://127.0.0.1:5001`
- **Port Pinning:** Ports are strictly bound to `127.0.0.1` to prevent unwanted LAN exposure.

---

## 6. Operational Health Checks & Verification

After startup, verify service health using PowerShell or curl:

```powershell
# 1. Check API Liveness Probe
curl http://127.0.0.1:5000/health
# Expected Output: {"status":"healthy"}

# 2. Check Dashboard HTML Response
curl -I http://127.0.0.1:5001/
# Expected Output: HTTP/1.1 200 OK

# 3. Check Local Ollama Daemon
curl http://127.0.0.1:11434/api/tags
# Expected Output: JSON array including "qwen2.5:3b"
```

---

## 7. Running Verification & Regression Tests

Run the test suite to verify system integrity:

```powershell
# 1. Run unit & security resilience suite (156 tests, ~55s)
pytest -v

# 2. Run mode switcher & air-gap isolation tests (28 tests, ~4s)
pytest tests/test_review_service_modes.py tests/test_ollama.py -v

# 3. Run live Docker integration tests (16 tests, ~25s)
pytest tests/integration/test_docker_runner_live.py tests/integration/test_docker_java_live.py -v

# 4. Run entire regression suite (all 196 automated tests)
pytest -o "addopts=" -v

# 5. Run live staging smoke test suite (validates live HTTP API & Dashboard)
python scripts/staging_smoke_test.py --api-url http://127.0.0.1:5000 --dash-url http://127.0.0.1:5001
```

All automated tests must pass with exit code `0`.

---

## 8. Troubleshooting Matrix

| Symptom / Error | Root Cause | Remediation Procedure |
| :--- | :--- | :--- |
| **"Code execution sandbox is currently unavailable."** | 1. Docker Desktop daemon is stopped.<br/>2. Sandbox image (`python:3.11-alpine` or `eclipse-temurin:17-jdk`) is not pulled. | 1. Start Docker Desktop and wait until the whale icon is steady.<br/>2. Run `docker pull python:3.11-alpine` and `docker pull eclipse-temurin:17-jdk`. |
| **Review badge displays `local-fallback` instead of `ollama`.** | Ollama daemon is not running on port 11434, or model `qwen2.5:3b` has not been pulled. | 1. Open PowerShell and run `ollama serve`.<br/>2. Run `ollama pull qwen2.5:3b`.<br/>3. Re-run analysis; badge will update to `ollama`. |
| **HTTP 502 Bad Gateway in Online Mode** | `GEMINI_API_KEY` is missing, expired, or exhausted rate quota (`RESOURCE_EXHAUSTED`). | 1. Switch Review Mode dropdown to **Auto** or **Offline** in the UI.<br/>2. Or configure a fresh Gemini API key in `.env`. |
| **Port 5000 or 5001 collision (`Address already in use`)** | A previous instance of the Flask API or Dashboard is still running in the background. | In PowerShell: `Get-Process python \| Stop-Process -Force` (or kill the PID occupying port 5000/5001 via `Get-NetTCPConnection -LocalPort 5000`). |
| **HTTP 429 Too Many Requests** | Client submitted more than 60 requests in a 60-second window. | Wait 60 seconds for the sliding rate-limit window to reset. For automated testing, set `app.config["TESTING"] = True`. |
| **HTTP 400 "Code exceeds maximum allowed size of 64 KB"** | Submitted source code payload exceeds the 65,536-byte guardrail. | Reduce code size or break submission into smaller modules. |
| **Terminal output shows `exit code 137` on memory allocation** | Code attempted to allocate more than container quota (128 MB Python / 256 MB Java). | Linux kernel cgroup OOM killer terminated the process. Optimize memory usage or reduce array allocations. |

---

## 9. Academic Project Demonstration Checklist (Viva / Presentation Walkthrough)

Follow this 5-minute structured sequence to demonstrate all core project capabilities to academic evaluators:

1. **Dashboard Overview:**
   - Open `http://127.0.0.1:5001`.
   - Point out dark IDE layout, code editor with synchronized line numbers, output console, and topbar selectors (**Language** and **Review Mode**).
2. **Language Execution (Python):**
   - Click "Load Sample" &rarr; select Python.
   - Click **Run Code**.
   - Show terminal output executing in `python:3.11-alpine` container under unprivileged UID `1000:1000`.
3. **Language Execution (Java):**
   - Switch language dropdown to **Java**.
   - Click "Load Sample" (computes Fibonacci or arithmetic).
   - Click **Run Code**.
   - Show compilation and execution output running inside `eclipse-temurin:17-jdk`.
4. **AI Code Review & Provenance Badge:**
   - Enter defective code: `print(10 / 0)`.
   - Select **Offline** mode in dropdown.
   - Click **Analyze & Review**.
   - Show provenance badge: `ollama` (or `local-fallback` if Ollama is paused).
   - Show review summary and categorized issues without cloud data transmission.
5. **Socratic Tutor Card:**
   - Switch to **Beginner Tutor** tab.
   - Show that the tutor explains the concept of "Division by zero" and gives hints without spoiling the direct code answer.
6. **Automated Fix & Re-Verification:**
   - Switch to **Automated Fix** tab.
   - Show the generated defensive code patch.
   - Point out the **Verification Badge**: `Verified (Sandbox Passed)`.
   - Explain that the fix was re-compiled and re-executed in an isolated Docker container before being marked as verified.
7. **Security Demonstration:**
   - Enter malicious script:
     ```python
     import urllib.request
     urllib.request.urlopen("https://google.com")
     ```
   - Click **Run Code**.
   - Show that execution immediately fails with network unreachable due to `--network none`.
