# Project Handover & Operational Manual
## AI Coding Assistant & Code Review Agent

**Architecture:** 100% Docker-Free Local Subprocess Execution  
**Status:** Active (updated for Docker-free architecture)  
**Target Audience:** Academic Evaluators, Faculty, and Successor Developers  

---

## 1. Project Overview

The **AI Coding Assistant & Code Review Agent** is a multi-language code review, execution, and tutoring assistant for **Python 3.11+** and **Java (JDK 17+; verified on OpenJDK 25)**. It executes user code directly via **local managed subprocesses** (no Docker required), offers tri-mode AI code review (**Auto**, **Online**, **Offline**), provides Socratic tutoring, and performs targeted automated fixes with local re-verification.

---

## 2. System Prerequisites

| Software | Minimum Version | Verified Local Version | Purpose |
| :--- | :---: | :---: | :--- |
| **Operating System** | Windows 10/11, Ubuntu 22.04+, or macOS 13+ | Windows 11 Home (Build 26300) | Host runtime |
| **Python** | 3.11.x | Python 3.11.9 | API server, analysis, execution & tests |
| **Java JDK** | JDK 17+ (`javac` & `java`) | OpenJDK 25.0.4.1 LTS | Local Java compilation & execution |
| **Ollama** *(optional)* | 0.3.0+ | Optional | Local LLM inference for Offline mode |
| **Git** | 2.40+ | Git 2.56.0 | Version control |

---

## 3. Installation & Configuration

### 3.1 Virtual Environment & Dependencies
```powershell
git clone https://github.com/kunwaradityasingh-boy/ai-coding-assistant.git
cd ai-coding-assistant
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
```

### 3.2 Environment Variables (`.env`)
```powershell
Copy-Item .env.example .env
```
Key defaults:
```dotenv
AI_MODE=auto
GEMINI_API_KEY=your_gemini_api_key_here   # Optional (needed only for online mode)
GEMINI_MODEL=gemini-3-flash-preview
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_TIMEOUT=15
HOST=127.0.0.1
```

---

## 4. Starting the Application

Run in two terminals from the project root:

```powershell
# Terminal 1: API Server (http://127.0.0.1:5000)
.\.venv\Scripts\python.exe apps/api/main.py

# Terminal 2: Web IDE Dashboard (http://127.0.0.1:5001)
.\.venv\Scripts\python.exe apps/dashboard/app.py
```

Open **`http://127.0.0.1:5001/`** in a browser.

---

## 5. Verification Commands

```powershell
# Health check
curl http://127.0.0.1:5000/health

# Unit test suite
.\.venv\Scripts\pytest.exe -v

# Docker-free local runtime integration tests
.\.venv\Scripts\pytest.exe tests/integration/test_local_runner_live.py tests/integration/test_local_java_live.py -v

# Flake8 syntax & undefined names
.\.venv\Scripts\flake8.exe src apps tests --count --select=E9,F63,F7,F82 --show-source --statistics
```

---

## 6. Security Notice for Evaluators

> Local subprocess execution is **NOT** an OS-level security sandbox. Python `-I` mode, minimal environment variables, temporary working directories, output truncation (64 KB per stream), Java `-Xmx128m`, and process-tree termination on timeout are **reliability and hygiene guardrails** for local/educational use — not isolation against malicious code. Arbitrary code can still read/write user files, access the network, and (for Python) allocate unbounded memory.
