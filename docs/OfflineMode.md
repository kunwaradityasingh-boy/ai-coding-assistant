# Offline Mode & Dual-Engine Operational Guide

This document provides a comprehensive operational guide for running the **AI Coding Assistant & Code Review Agent** completely offline without an active internet connection.

---

## 1. Overview & Offline Philosophy

The application is engineered with **Local Sovereignty** as a core architectural principle:
- **Zero Cloud Egress**: In **Offline Mode**, source code, user inputs, compiler diagnostics, and analysis prompts are **never** transmitted to Google Gemini or any external cloud service.
- **Local AI Engine**: Offline AI analysis runs entirely on your host machine via [Ollama](https://ollama.com) (default model: `qwen2.5:3b`).
- **Deterministic Fallback**: If local AI is disabled, uninstalled, or times out, the system gracefully falls back to deterministic rule-based analysis (`LocalReviewer`) rather than failing.
- **Native Typography**: The IDE dashboard uses native system fonts (`system-ui`, `Segoe UI`, `Cascadia Code`, `Consolas`) with zero Google Fonts CDN requests.
- **Network-Isolated Execution**: All code execution occurs in locked-down Docker containers with `--network none` flag enforcement.

---

## 2. Feature Availability Matrix

| Feature | Offline Mode | Online Mode | Auto Mode (Default) | Engine / Mechanism |
| :--- | :---: | :---: | :---: | :--- |
| **IDE Dashboard UI** | ✅ 100% Offline | ✅ Full | ✅ Full | Native HTML5/CSS/JS, system fonts |
| **Python Execution** | ✅ 100% Offline | ✅ Full | ✅ Full | Docker (`python:3.11-alpine`, `--network none`) |
| **Java Execution** | ✅ 100% Offline | ✅ Full | ✅ Full | Docker (`eclipse-temurin:17-jdk`, `--network none`) |
| **Syntax & AST Parsing** | ✅ 100% Offline | ✅ Full | ✅ Full | Python `ast`, Flake8, `javac -Xlint` |
| **Code Review (Ollama)** | ✅ 100% Offline | ❌ Skipped | ✅ Secondary Fallback | Local Ollama daemon (`qwen2.5:3b`) |
| **Code Review (Gemini)** | ❌ Air-Gapped | ✅ Full | ✅ Primary Engine | Google Gemini Cloud (`gemini-3.6-flash`) |
| **Code Review (Deterministic Rules)** | ✅ 100% Offline | ❌ Skipped | ✅ Tertiary Fallback | `LocalReviewer` rule engine |
| **Beginner Tutor** | ✅ 100% Offline | ✅ Full | ✅ Full | `LocalTutor` (Socratic hints & concepts) |
| **Automated Repair (Fixer)** | ✅ 100% Offline | ✅ Full | ✅ Full | `LocalFixer` / `JavaFixer` safe patch rules |
| **Sandbox Re-Verification** | ✅ 100% Offline | ✅ Full | ✅ Full | Isolated container recompilation & run |

---

## 3. First-Time Setup (One-Time Internet Connection Required)

To operate the assistant offline, the following assets must be downloaded **once** while connected to the internet:

### Step 1: Install Python Dependencies
```bash
pip install -r requirements.txt
```

### Step 2: Install Ollama & Pull the Model
1. Download and install Ollama from [ollama.com](https://ollama.com).
2. Pull the default fast coding model:
```bash
ollama pull qwen2.5:3b
```
> **Tip:** You can also use other models such as `codellama:7b` or `deepseek-coder:1.3b` by updating `OLLAMA_MODEL` in your `.env` file.

### Step 3: Pull Docker Sandbox Images
The code runner executes user code in secure, air-gapped containers:
```bash
docker pull python:3.11-alpine
docker pull eclipse-temurin:17-jdk
```

Once these three steps are complete, **no further internet access is needed**. You can disconnect your network connection entirely.

---

## 4. Operational Modes Explained

The application supports three operational modes, configured either globally in `.env` via `AI_MODE` or dynamically per request via the dashboard topbar:

### 1. `offline` (Strict Local Air-Gap)
- **Behavior:** Strictly blocks all cloud API requests. Codes and prompts are guaranteed to never leave the machine.
- **Review Pipeline:**
  1. Calls local Ollama daemon (`http://127.0.0.1:11434`).
  2. If Ollama is unreachable or errors, immediately falls back to the deterministic rule engine.
  3. Badge displayed in review card: **`Ollama AI (Local)`** or **`Local Rules (Fallback)`**.

### 2. `online` (Cloud Dedicated)
- **Behavior:** Exclusively uses Google Gemini Cloud AI (`gemini-3.6-flash`).
- **Review Pipeline:**
  1. Transmits code evidence to Gemini.
  2. If the API key is missing or the network drops, **reports the failure honestly** with an HTTP 502 error rather than silently degrading.
  3. Badge displayed in review card: **`Gemini AI (Cloud)`**.

### 3. `auto` (Default Intelligent Hierarchy)
- **Behavior:** Provides seamless multi-tier resilience without requiring manual reconfiguration.
- **Review Pipeline:**
  $$\text{Gemini Cloud} \xrightarrow{\text{if unavailable}} \text{Local Ollama} \xrightarrow{\text{if unavailable}} \text{Local Deterministic Rules}$$
  - Step 1: Attempts cloud Gemini.
  - Step 2: If cloud fails or API key is absent, switches to local Ollama.
  - Step 3: If Ollama is also unreachable, uses deterministic rules (`source="local-fallback"`).

---

## 5. Offline Startup Procedure

Follow these steps to launch the application completely offline:

### 1. Start Ollama
Ensure the Ollama daemon is active in the background:
```bash
# Verify Ollama is running and model is present:
ollama list
```
*(If Ollama is not already running as a system service, start it with `ollama serve`)*

### 2. Verify Docker Desktop
Ensure Docker Desktop or the Docker daemon is running:
```bash
docker images
# Ensure python:3.11-alpine and eclipse-temurin:17-jdk are present
```

### 3. Configure `.env` (Optional)
In `.env`, set:
```dotenv
AI_MODE=offline
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_TIMEOUT=15
```

### 4. Launch Backend API (Terminal 1)
```bash
# On Windows PowerShell:
.venv\Scripts\python apps/api/main.py
```
*API starts on `http://127.0.0.1:5000`*

### 5. Launch Frontend Dashboard (Terminal 2)
```bash
# On Windows PowerShell:
.venv\Scripts\python apps/dashboard/app.py
```
*Dashboard starts on `http://127.0.0.1:5001`*

### 6. Open the Dashboard
Open your browser and navigate to:
```text
http://127.0.0.1:5001/
```
In the topbar, verify:
- **Review Mode**: Select `Offline (Local Ollama / Rules)`
- **Mode Badge**: Shows `Mode: Offline` (emerald green indicator)
- **Docker Sandbox**: Shows `Docker Sandbox: Active`

---

## 6. How to Verify Zero Cloud Egress

To independently verify that no network traffic leaves your computer during an offline code review:

1. **Disconnect Internet:** Turn off Wi-Fi or unplug your Ethernet cable.
2. **Select Mode:** Choose `Offline` in the dashboard dropdown.
3. **Analyze Code:** Click **Analyze & Review**.
4. **Inspect Source Badge:**
   - The review header will display **`Ollama AI (Local)`** if Ollama is running, or **`Local Rules Engine`** if Ollama is stopped.
5. **Run Verification Test Suite:**
   The test suite includes dedicated isolation tests proving zero Gemini egress:
   ```bash
   .venv\Scripts\pytest tests/test_review_service_modes.py
   ```
   Specifically, `test_offline_mode_never_calls_gemini_even_if_configured` attaches an execution spy to Gemini and asserts `call_count == 0`.

---

## 7. Troubleshooting

| Symptom | Cause | Solution |
| :--- | :--- | :--- |
| **Review shows `Local Rules (Fallback)` instead of `Ollama AI`** | Ollama daemon is not running or port 11434 is blocked. | Run `ollama serve` in a terminal or check if Ollama is active in the system tray. |
| **Review times out after 15 seconds** | Local hardware is under heavy load or model is too large for CPU. | Use a smaller model like `qwen2.5:1.5b` or increase `OLLAMA_TIMEOUT=30` in `.env`. |
| **"Code execution sandbox is currently unavailable"** | Docker Desktop is not running or images are missing. | Start Docker Desktop and verify with `docker ps`. Pull required images if missing. |
| **Online mode returns 502 with "Online mode requires a configured Gemini AI provider"** | `GEMINI_API_KEY` is not defined in `.env` or is empty. | Add a valid key to `.env` or switch the Review Mode dropdown to `Offline` or `Auto`. |
| **Dashboard styling looks broken offline** | Browser cache holding old CDN stylesheet. | Hard refresh the browser (`Ctrl + F5` or `Cmd + Shift + R`). The new stylesheet (`v=3.0`) has zero CDN dependencies. |
