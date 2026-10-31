# DEPLOYMENT GUIDE: AI CODING ASSISTANT & CODE REVIEW AGENT

**Target Environment:** Local Staging / Windows / Docker Compose / Linux VM  
**Python Runtime:** Python 3.11.9  
**Docker Engine:** Docker Desktop or Docker CE with compose v2  

---

## 1. Architecture Overview

The system consists of two HTTP services and on-demand container sandboxes:
- **API Service (Port 5000):** Flask backend running via Waitress (Windows) or Gunicorn (Linux/Docker). Mounts `/var/run/docker.sock` to orchestrate isolated sandboxes.
- **Dashboard Service (Port 5001):** Web frontend serving modern HTML/CSS/JS interface with dark/light themes, offline system fonts, and real-time telemetry.
- **Execution Sandboxes:** Ephemeral Docker containers spawned on demand (`python:3.11-alpine` and `eclipse-temurin:17-jdk`).

```mermaid
graph LR
    Browser["Browser Client (:5001)"] -->|"UI Assets"| Dashboard["Dashboard Container"]
    Browser -->|"API Calls (:5000)"| API["API Container"]
    API -->|"Spawn Ephemeral Sandbox"| DockerSock["/var/run/docker.sock"]
    DockerSock -->|"Runs Code"| Sandbox["python:3.11-alpine / temurin:17"]
    API -->|"Offline Reviews (:11434)"| Ollama["Ollama Host Service"]
    API -->|"Online Reviews"| Gemini["Google Gemini API"]
```

---

## 2. Prerequisites & Host Preparation

### Windows 11 / Windows Server
1. **Python 3.11.9**: Installed and added to system PATH.
2. **Docker Desktop**: Running with WSL2 backend or Hyper-V, and Docker CLI available.
3. **Ollama**: Installed with model `qwen2.5:3b` pulled:
   ```powershell
   ollama pull qwen2.5:3b
   ```
4. **Node.js**: Installed (v18+) for asset validation.

### Pull Required Sandbox Images
Before running the services, pre-pull the sandbox base images:
```powershell
docker pull python:3.11-alpine
docker pull eclipse-temurin:17-jdk
```

---

## 3. Local Staging Deployment (Docker Compose)

The recommended multi-container deployment utilizes `docker-compose.yml`.

### Step 1: Environment File Setup
Create your local `.env` file from `.env.example`:
```powershell
Copy-Item .env.example .env
```
Edit `.env` to configure your optional cloud API key and ports:
```env
PORT=5000
FLASK_DEBUG=false
DEFAULT_REVIEW_MODE=auto
GEMINI_API_KEY=your_gemini_api_key_here
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_MODEL=qwen2.5:3b
CORS_ALLOWED_ORIGINS=http://localhost:5001,http://127.0.0.1:5001
```

### Step 2: Validate Configuration
```powershell
docker compose config
```

### Step 3: Build and Launch Services
```powershell
docker compose up --build -d
```

### Step 4: Verify Deployment Health
Check running containers:
```powershell
docker compose ps
```
Probe API health:
```powershell
curl http://127.0.0.1:5000/health
```
Expected output:
```json
{
  "status": "healthy",
  "docker_sandbox": {"available": true, "engine": "docker"},
  "supported_languages": ["python", "java"],
  "supported_modes": ["auto", "online", "offline"]
}
```

---

## 4. Bare-Metal Local Development Setup (Windows PowerShell)

If running directly on the host machine without containerizing the API itself:

### 1. Create and Activate Virtual Environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 3. Run Pre-flight Checks
```powershell
.venv\Scripts\flake8 src apps tests scripts --max-line-length 120 --ignore E203,W503
.venv\Scripts\python scripts/check_secrets.py
.venv\Scripts\pip-audit
```

### 4. Start Services in Separate Terminals

**Terminal 1 — API Gateway:**
```powershell
$env:PORT="5000"
$env:FLASK_DEBUG="false"
.venv\Scripts\python apps/api/main.py
```

**Terminal 2 — Dashboard UI:**
```powershell
$env:PORT="5001"
$env:API_URL="http://127.0.0.1:5000"
.venv\Scripts\python apps/dashboard/app.py
```

---

## 5. Staging Smoke Verification

Execute the automated smoke verification suite to confirm full stack operation:
```powershell
.venv\Scripts\python scripts/staging_smoke_test.py
```
Expected output: **8/8 Passed (100% verified)**.

---

## 6. Production Deployment Restrictions

> [!CAUTION]
> **PUBLIC RELEASE BLOCKER:**
> The repository cannot be deployed to public internet hosting until:
> 1. Git history containing commit `6dd2211` is cleansed using `git-filter-repo`.
> 2. The exposed Gemini API key is rotated on Google Cloud Console.
> 3. An authentication layer (API Key / OAuth / Reverse Proxy) is placed in front of the API.
