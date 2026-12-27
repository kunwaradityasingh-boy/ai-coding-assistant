# DEPLOYMENT GUIDE: AI CODING ASSISTANT & CODE REVIEW AGENT

**Architecture:** 100% Docker-Free Local Subprocess Execution  
**Target Environments:** Windows 10/11 (PowerShell) and Linux / macOS  
**Python Runtime:** Python 3.11+  
**Java Runtime:** JDK 17+ (`javac` and `java` on `PATH`; verified on OpenJDK 25)  

---

## 1. Architecture Overview

The application runs directly on the host machine with **no Docker requirement**:

- **API Service (`http://127.0.0.1:5000`):** Flask REST backend (served via Flask dev server for local runs or `waitress` on Windows / `gunicorn` on Linux).
- **Dashboard Service (`http://127.0.0.1:5001`):** Web IDE frontend using native system fonts (zero external CDN dependency).
- **Local Execution Engine (`src/runtime/`):**
  - `python_runner.py` runs `sys.executable -I` in a temporary directory.
  - `java_runner.py` runs `javac -Xlint:all` and `java -Xmx128m` in a temporary directory.
  - `process_utils.py` manages `Popen`, process-tree termination on timeout (`taskkill /PID /T /F` on Windows; `os.killpg` on POSIX), and concurrent bounded output capture (64 KB per stream).

---

## 2. Prerequisites

1. **Python 3.11+** on `PATH`.
2. **Java JDK 17+** (`javac` and `java`) on `PATH`.
3. *(Optional)* **Ollama** with `qwen2.5:3b` for offline LLM reviews (`ollama pull qwen2.5:3b`).
4. *(Optional)* **Google Gemini API key** for `online` mode or `auto` Tier-1 reviews.

---

## 3. Setup (Windows PowerShell)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies (use requirements-dev.txt for pytest & flake8)
pip install -r requirements-dev.txt

# 3. Create .env from template
Copy-Item .env.example .env
```

---

## 4. Setup (Linux / macOS)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

*(On Windows, `gunicorn` is automatically skipped via `sys_platform != "win32"` in `requirements.txt`, and `waitress` is used instead.)*

---

## 5. Starting the Services

**Terminal 1 — API Server (Port 5000):**
```powershell
.\.venv\Scripts\python.exe apps/api/main.py
```

**Terminal 2 — Dashboard UI (Port 5001):**
```powershell
.\.venv\Scripts\python.exe apps/dashboard/app.py
```

Open `http://127.0.0.1:5001/` in your browser.

---

## 6. Health Verification

```powershell
curl http://127.0.0.1:5000/health
```
Expected key fields:
```json
{
  "status": "healthy",
  "execution_runtime": {
    "engine": "local-subprocess",
    "python_available": true,
    "java_available": true
  },
  "supported_languages": ["python", "java"],
  "supported_modes": ["auto", "online", "offline"]
}
```

---

## 7. Security Deployment Restrictions

> [!CAUTION]
> **LOCAL / TRUSTED USE ONLY:**
> Local subprocess execution is **NOT** a secure OS-level sandbox. Arbitrary code may access user files, open network sockets, or consume unboxed memory (Python has no hard OS memory cap; Java `-Xmx128m` caps only the JVM heap). Process-tree termination on timeout is a reliability safeguard, not a complete security boundary. Do **not** deploy this service to the public internet for untrusted multi-user execution.
