# AI Coding Assistant & Code Review Agent

![CI](https://github.com/kunwaradityasingh-boy/ai-coding-assistant/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![Java](https://img.shields.io/badge/Java-JDK_17+-ED8B00?style=flat-square&logo=openjdk&logoColor=white)
![Runtime](https://img.shields.io/badge/Runtime-Local_Subprocess_(No_Docker)-35D6F2?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-35D6F2?style=flat-square)

A multi-language AI coding assistant and code review agent combining deterministic syntax parsing, compiler/runtime diagnostics, **100% Docker-free local subprocess execution** (Python `-I` isolated mode + Java `javac`/`java`), **Dual-Mode AI review (Cloud Gemini & Local Ollama)**, beginner-friendly tutoring, targeted automated fixing, and re-verification for **Python 3.11+** and **Java (JDK 17+; tested on OpenJDK 25)**.

---

## Operational Modes

The assistant supports three AI review modes, configurable via `.env` (`AI_MODE`) or through the UI dropdown:

1. **Auto Mode (Default)**: Multi-tier fallback hierarchy:
   $$\text{Gemini Cloud} \xrightarrow{\text{if unavailable}} \text{Local Ollama} \xrightarrow{\text{if unavailable}} \text{Deterministic Local Rules}$$
2. **Offline Mode**: Zero cloud egress for AI reviews. Runs locally via Ollama (`qwen2.5:3b`) with deterministic rule fallback.
3. **Online Mode**: Uses Google Gemini (`gemini-3-flash-preview`, configurable via `GEMINI_MODEL`) directly. If cloud services or API keys fail, errors are reported honestly without silent degradation.

---

## Supported Languages & Local Runtime

- **Python 3.11+**: AST syntax parsing, Flake8 static linting, isolated local execution (`python -I` with minimal allowlisted env, wall-clock timeout, process-tree cleanup, and 64 KB bounded output capture per stream), targeted `ZeroDivisionError` repair and re-verification.
- **Java (JDK 17+; verified on OpenJDK 25)**: Compiler-backed validation (`javac -Xlint:all`), local execution (`java -Xmx128m` with minimal env, timeout, process-tree cleanup, and 64 KB bounded output capture per stream), diagnostic column parsing, targeted `ArithmeticException` repair and re-verification.

> **100% Docker-free:** No Docker Desktop, Docker Compose, or container images are required.

---

## Security & Execution Boundaries

> [!WARNING]
> **Local subprocess execution is NOT a secure OS-level sandbox.**
> Intended for **local, trusted, and educational development environments only** — do **not** expose this API to untrusted public multi-user traffic.

What **is** enforced:
- Python isolated mode (`-I`, `PYTHONNOUSERSITE=1`, `PYTHONDONTWRITEBYTECODE=1`) and minimal allowlisted environment variables.
- Temporary working directory per run with locked-file-safe cleanup (`ignore_cleanup_errors=True`).
- Wall-clock timeouts with full process-tree termination (`taskkill /PID <pid> /T /F` on Windows; `os.killpg(..., SIGKILL)` on POSIX).
- Concurrent bounded stdout/stderr capture during execution (64 KB per stream) to prevent pipe deadlocks and unbounded RAM buffering.
- Java heap cap (`-Xmx128m`).
- API defaults bound to `127.0.0.1`, sliding-window rate limiting (`60 req/min/IP` with stale-IP pruning), `1 MB` request limit (`HTTP 413`), `64 KB` code limit (`HTTP 400`), strict CORS origin validation (rejects `*`), and API-key redaction in errors.

What is **not** blocked by local subprocess execution:
- Arbitrary code may access user-readable/writable files outside the temporary directory.
- Outbound network access is not automatically blocked.
- Python memory usage is not hard-limited by the OS.
- Java `-Xmx128m` caps only the JVM heap — not native/off-heap memory or CPU usage.
- Process-tree termination is a reliability safeguard, not a complete security boundary.

---

## Quick Start (Windows & Linux)

### 1. Prerequisites
- **Python 3.11+**
- **Java JDK 17+** (`javac` and `java` on `PATH`; verified with OpenJDK 25)
- *(Optional)* **Ollama** with `qwen2.5:3b` for offline LLM reviews
- *(Optional)* Google **Gemini API key** for online reviews

### 2. Clone & Set Up Virtual Environment
```powershell
git clone https://github.com/kunwaradityasingh-boy/ai-coding-assistant.git
cd ai-coding-assistant

# Create virtual environment
python -m venv .venv

# Activate (Windows PowerShell)
.\.venv\Scripts\Activate.ps1
# Activate (Linux / macOS)
# source .venv/bin/activate

# Install runtime dependencies (or requirements-dev.txt for pytest & flake8)
pip install -r requirements-dev.txt
```

*(Note: `gunicorn==23.0.0` uses `; sys_platform != "win32"` so Windows installs cleanly and uses `waitress==3.0.2`.)*

### 3. Configure Environment (`.env`)
```powershell
Copy-Item .env.example .env
```
Key variables:
```dotenv
AI_MODE=auto
GEMINI_API_KEY=your_key_here      # Optional: required only for online mode
GEMINI_MODEL=gemini-3-flash-preview
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_TIMEOUT=15
HOST=127.0.0.1
```

### 4. Start API & Dashboard
```powershell
# Terminal 1 — API (http://127.0.0.1:5000)
.\.venv\Scripts\python.exe apps/api/main.py

# Terminal 2 — Dashboard (http://127.0.0.1:5001)
.\.venv\Scripts\python.exe apps/dashboard/app.py
```
Open `http://127.0.0.1:5001/` in your browser.

---

## Running Tests & Static Checks

```powershell
# Unit tests (default ignores tests/integration via pyproject.toml)
.\.venv\Scripts\pytest.exe -v

# Docker-free local runtime integration tests
.\.venv\Scripts\pytest.exe tests/integration/test_local_runner_live.py tests/integration/test_local_java_live.py -v

# Flake8 syntax & undefined-name check
.\.venv\Scripts\flake8.exe src apps tests --count --select=E9,F63,F7,F82 --show-source --statistics
```

---

## Documentation

Active operational guides:
- [Security Policy](SECURITY.md) — Implemented controls, auth/permission env vars & known boundaries.
- [Threat Model (STRIDE)](docs/THREAT_MODEL.md) — Formal STRIDE threat matrix & prompt-injection boundary.
- [Deployment Guide](docs/DEPLOYMENT_GUIDE.md) — Local Windows/Linux setup & service startup.
- [Handover Guide](docs/HANDOVER_GUIDE.md) — Prerequisites, setup, health checks & evaluator checklist.
- [Environment Configuration Guide](docs/ENVIRONMENT_CONFIGURATION_GUIDE.md) — Env vars, defaults & runtime limits.
- [Known Limitations](docs/KNOWN_LIMITATIONS.md) — Security boundaries & architectural constraints.
- [REST API Documentation](docs/API_DOCUMENTATION.md) — Endpoint schemas and error codes.
- [User Guide](docs/USER_GUIDE.md) — Walkthrough of editor, run, review, fix, and tutor.

*(Historical milestone reports under `docs/` such as `FULL_PROJECT_AUDIT_REPORT.md`, `SECURITY_AUDIT_REPORT.md`, and `FINAL_PROJECT_COMPLETION_REPORT.md` describe the earlier Oct 2026 architecture snapshot before the Docker-free migration and Phases 1–6.)*

---

## Project Structure

```text
ai-coding-assistant/
├── .github/workflows/ci.yml           # CI: flake8 + pytest on Python 3.11
├── apps/
│   ├── api/                           # Flask REST API (Port 5000, default 127.0.0.1)
│   │   ├── main.py                    # Core routes, auth, rate limit, security headers
│   │   ├── agent_routes.py            # /api/agent/* tasks, impact, approve, rollback
│   │   ├── workspace_routes.py        # /api/workspaces/* CRUD, tree, index, FTS5 search
│   │   ├── model_routes.py            # /api/models/* status, list, complete
│   │   └── toolkit_routes.py          # /api/toolkit/* security, quality, AI actions, git
│   └── dashboard/                     # Web IDE Dashboard (Port 5001, default 127.0.0.1)
├── src/
│   ├── agent/                         # Planner, impact analysis, atomic patcher, rollback, store
│   ├── analysis/                      # Python AST/Flake8 & Java javac evidence builders
│   ├── fixer/                         # Deterministic targeted patchers (Python & Java)
│   ├── indexing/                      # SQLite WAL + FTS5 DB, migrations, symbols, graph, RAG retriever
│   ├── models/                        # Local-first ModelRouter (circuit breaker, retries, eval)
│   ├── parser/                        # Python AST & Java diagnostic parsers
│   ├── review/                        # Legacy dual-mode Gemini/Ollama/Local reviewers
│   ├── runtime/                       # Docker-free runners, isolation policy, Windows Job Object helper
│   ├── schemas/                       # CodeEvidence & shared domain schemas
│   ├── security/                      # Bearer auth, revocation, secret redaction, Level 0-4 permissions
│   ├── toolkit/                       # Python AST + regex security scan, quality, git info, actions
│   ├── tutor/                         # Socratic educational tutor
│   ├── verification/                  # Local re-execution fix verifiers
│   └── workspace/                     # Root allowlist, path/reparse-point/.git guards, gitignore
├── tests/                             # Automated unit & security regression tests
├── run.ps1                            # One-command Windows launcher
├── SECURITY.md                        # Implemented security controls & limits
├── requirements.txt                   # Runtime dependencies (platform-marked gunicorn)
├── requirements-dev.txt               # Dev/test dependencies (pytest, flake8)
├── pyproject.toml
├── LICENSE                            # MIT License
└── README.md
```

---

## License

Released under the [MIT License](LICENSE) © 2026 **Kunwar Aditya Singh**.
