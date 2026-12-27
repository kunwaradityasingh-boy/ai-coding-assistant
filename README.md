# AI Coding Assistant & Code Review Agent

![CI](https://github.com/kunwaradityasingh-boy/ai-coding-assistant/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![Java](https://img.shields.io/badge/Java-JDK_17+-ED8B00?style=flat-square&logo=openjdk&logoColor=white)
![Runtime](https://img.shields.io/badge/Runtime-Local_Subprocess_(No_Docker)-35D6F2?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-35D6F2?style=flat-square)

A professional multi-language AI coding assistant and code review agent combining deterministic syntax parsing, compiler/runtime diagnostics, **Docker-free local subprocess execution** (Python `-I` isolated mode + Java `javac`/`java`), **Dual-Mode AI review (Cloud Gemini & Local Ollama)**, beginner-friendly tutoring, targeted automated fixing, and re-verification for **Python 3.11+** and **Java (JDK 17+)**.

---

## Operational Modes

The assistant supports three operational modes, configurable via `.env` (`AI_MODE`) or through the UI dropdown:

1. **Auto Mode (Default)**: Multi-tier fallback hierarchy:
   $$\text{Gemini Cloud} \xrightarrow{\text{if unavailable}} \text{Local Ollama} \xrightarrow{\text{if unavailable}} \text{Deterministic Local Rules}$$
2. **Offline Mode**: Air-gapped execution with **strictly zero cloud egress**. All review operations run locally via Ollama (`qwen2.5:3b`) with deterministic rule fallback. Ideal for air-gapped environments and private codebases.
3. **Online Mode**: Uses Google Gemini (`gemini-3-flash-preview`, configurable via `GEMINI_MODEL`) directly. If cloud services or API keys fail, errors are reported honestly without silent degradation.

---

## Supported Languages & Environments

- **Python 3.11+**: AST syntax parsing, Flake8 static linting, isolated local execution (`python -I` with minimal env, timeout & output cap), targeted `ZeroDivisionError` repair and verification.
- **Java (JDK 17+)**: Compiler-backed validation (`javac -Xlint:all`), local execution (`java -Xmx128m` with timeout & output cap), diagnostic column parsing, targeted `ArithmeticException` repair and verification.

> **No Docker required:** This project runs directly using your local Python and Java JDK installations. Local subprocess execution is intended for **trusted / educational / local development** environments.

---

## Documentation

Comprehensive project documentation is available in the [`docs/`](docs/) directory:

- [Software Requirements Specification (SRS)](docs/SRS.md): Formal IEEE 830-style specification of functional, non-functional, security, and interface requirements.
- [High-Level Design (HLD)](docs/HLD.md): System architecture, tier decomposition, container security boundary, and threat modeling.
- [Low-Level Design (LLD)](docs/LLD.md): Class diagrams, interface signatures, sequence diagrams, and exhaustive REST API schemas.
- [App Flow Document](docs/AppFlow.md): Detailed end-to-end data flow diagrams and UX transitions.
- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md): Completed milestone inventory (Milestones 1–8) and technical roadmap.
- [Testing Guide & Verification Manual](docs/TESTING_GUIDE.md): Test pyramid, 204-test inventory, execution commands, and test suites.
- [Security Audit Report](docs/SECURITY_AUDIT_REPORT.md): Deep-dive defensive security, attack vectors, and container sandbox verification.
- [Resilience Audit Report](docs/RESILIENCE_AUDIT_REPORT.md): Real-world failure simulation (Docker offline, timeouts, OOM, API rate limits).
- [Configuration & Feature-Flag Safety Audit](docs/CONFIGURATION_AUDIT_REPORT.md): Safe defaults, feature flags, and dependency audit.
- [15-Point Security Checklist](docs/FIFTEEN_POINT_SECURITY_CHECKLIST.md): Mandatory production & sandbox controls checklist.
- [Deployment Guide](docs/DEPLOYMENT_GUIDE.md): Local staging, Docker Compose orchestration, and Windows setup.
- [Environment Configuration Guide](docs/ENVIRONMENT_CONFIGURATION_GUIDE.md): Complete environment variable specification and defaults.
- [REST API Documentation](docs/API_DOCUMENTATION.md): Endpoint specifications, request/response JSON schemas, and error codes.
- [User Guide](docs/USER_GUIDE.md): Step-by-step developer walkthrough for editor, sandbox, review, fix, and tutor.
- [Known Limitations](docs/KNOWN_LIMITATIONS.md): Operational boundaries, single-file scope, and architectural constraints.
- [Final Acceptance Test Report](docs/FINAL_ACCEPTANCE_TEST_REPORT.md): Practical live runtime test results and acceptance verdict.
- [Project Handover & Operational Manual](docs/HANDOVER_GUIDE.md): Prerequisites, installation, `.env` setup, startup commands, and viva checklist.
- [Production Readiness Assessment](docs/PRODUCTION_READINESS_ASSESSMENT.md): Formal release verdict and clearance matrix.
- [Offline Mode & Air-Gap Guide](docs/OfflineMode.md): Zero-egress offline operation, Ollama setup, and air-gap verification.
- [Full Forensic Audit Report](docs/FULL_PROJECT_AUDIT_REPORT.md): Architectural forensic audit findings and improvement roadmap.

---

## Core Workflow

```text
User / IDE Dashboard (Port 5001)
       │
       ▼ (POST /run or POST /analyze with language & mode)
Flask API Layer (Port 5000)
       │
       ├── language == "python" ──> AST Parser + Flake8 + Python Docker Sandbox
       └── language == "java"   ──> Java Parser + javac Warnings + Java Docker Sandbox
       │
       ▼
Unified CodeEvidence
       │
       ▼
Dual-Mode AI Review Service
       ├── Mode: Online   ──> Google Gemini Cloud AI
       ├── Mode: Offline  ──> Local Ollama AI (Zero Cloud Egress) ──> Local Rule Engine
       └── Mode: Auto     ──> Gemini Cloud ──> Local Ollama ──> Local Rule Engine
       │
       ▼
Beginner Tutor (Socratic Hints, Concepts & Next Steps)
       │
       ▼
Targeted Fixer (Python ZeroDivision / Java ArithmeticException)
       │
       ▼
Sandbox Re-Verification (Recompile & Execute in Isolated Container)
       │
       ▼
Final Diagnostic, Review & Verification Feedback
```

---

## Quick Start Guide

### 1. Installation

Clone the repository and install Python dependencies:
```bash
git clone https://github.com/kunwaradityasingh-boy/ai-coding-assistant.git
cd ai-coding-assistant
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure Environment (`.env`)

Copy the example environment file:
```bash
cp .env.example .env
```
Edit `.env` to configure your preferred mode and keys:
```dotenv
AI_MODE=auto                     # auto, offline, or online
GEMINI_API_KEY=your_key_here     # required for online mode
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_TIMEOUT=15
```

### 3. One-Time Setup for Offline / Local Execution

1. **Docker Sandbox Images**:
   ```bash
   docker pull python:3.11-alpine
   docker pull eclipse-temurin:17-jdk
   ```
2. **Local AI Model (Ollama)**:
   Install Ollama from [ollama.com](https://ollama.com), then pull the coding model:
   ```bash
   ollama pull qwen2.5:3b
   ```

### 4. Running the Application

Start the backend API and frontend dashboard:

```bash
# Terminal 1: Start API Layer (Port 5000)
python apps/api/main.py

# Terminal 2: Start IDE Dashboard (Port 5001)
python apps/dashboard/app.py
```

Open your browser to:
```text
http://127.0.0.1:5001/
```

Use the topbar **Review Mode** selector to switch between **Auto**, **Online**, and **Offline** on the fly.

---

## Running the Test Suite

The project includes **204 automated tests** (unit tests in `tests/`, security resilience tests, and live integration scenarios in `tests/integration/`):

```powershell
# 1. Run the entire test suite (204 tests):
.venv\Scripts\pytest -o "addopts=" -v

# 2. Run flake8 linter (0 errors):
.venv\Scripts\flake8 src apps tests scripts --max-line-length 120 --ignore E203,W503

# 3. Run secret scanner (clean working tree & stage):
.venv\Scripts\python scripts/check_secrets.py

# 4. Run dependency security audit (0 vulnerabilities):
.venv\Scripts\pip-audit

# 5. Run live staging smoke tests (requires API on 5000 and Dashboard on 5001):
.venv\Scripts\python scripts/staging_smoke_test.py
```

---

## Project Structure

```text
ai-coding-assistant/
├── apps/
│   ├── api/
│   │   ├── main.py                    # REST API routes (/run, /analyze, /health, rate limiting)
│   │   └── wsgi.py                    # Production WSGI entrypoint
│   └── dashboard/
│       ├── static/
│       │   ├── css/style.css          # Dark IDE theme (native system typography, zero CDNs)
│       │   └── js/app.js              # Mode selector, editor, terminal, tabs
│       ├── templates/index.html       # Offline-ready IDE dashboard
│       └── app.py                     # Dashboard server (Port 5001)
├── docs/
│   ├── SRS.md                         # Software Requirements Specification (IEEE 830)
│   ├── HLD.md                         # High-Level Design & System Architecture
│   ├── LLD.md                         # Low-Level Design, Interface Signatures & REST API
│   ├── TESTING_GUIDE.md               # Comprehensive Testing Guide & 188-Test Inventory
│   ├── IMPLEMENTATION_PLAN.md         # Completed Milestones 1–8 & Roadmap
│   ├── HANDOVER_GUIDE.md              # Installation, Deployment & Viva Checklist
│   ├── OfflineMode.md                 # Offline operation & Ollama setup guide
│   ├── FINAL_ACCEPTANCE_TEST_REPORT.md# Live runtime acceptance report
│   └── FULL_PROJECT_AUDIT_REPORT.md   # Full forensic security & architecture audit
├── src/
│   ├── analysis/                      # AST & compiler evidence builders
│   ├── fixer/                         # Deterministic automated patchers (Python & Java)
│   ├── parser/                        # Python AST & javac diagnostic parsers
│   ├── review/
│   │   ├── ai_config.py               # AI mode & Ollama/Gemini configuration
│   │   ├── gemini_reviewer.py         # Google Gemini Cloud reviewer (gemini-3.6-flash)
│   │   ├── local_reviewer.py          # Deterministic offline rule engine
│   │   ├── ollama_client.py           # Zero-dependency local Ollama HTTP client
│   │   ├── ollama_reviewer.py         # Local Ollama structured JSON reviewer (qwen2.5:3b)
│   │   └── review_service.py          # Tri-mode orchestration (Auto/Online/Offline)
│   ├── runtime/                       # Docker sandboxed execution runners & error parsers
│   ├── schemas/                       # CodeEvidence & domain schemas
│   ├── tutor/                         # Socratic educational tutor
│   └── verification/                  # Containerized fix re-verification
├── tests/
│   ├── test_api.py                    # API route contracts, rate limiting & 64KB limit
│   ├── test_api_java.py               # Java API endpoints & compilation tests
│   ├── test_dashboard_ui.py           # UI components, offline typography & mode tests
│   ├── test_ollama.py                 # Ollama client & reviewer unit tests
│   ├── test_review_service_modes.py   # Offline zero-egress & multi-tier fallback tests
│   ├── integration/                   # Live Docker sandboxes & acceptance suites
│   └── ...                            # 188 total passing tests
├── .env.example                       # Example configuration template (no secrets)
├── docker-compose.yml                 # Multi-container deployment (localhost bound)
├── Dockerfile.api                     # Hardened container for API
├── Dockerfile.dashboard               # Lightweight dashboard container
└── requirements.txt                   # Production Python dependencies
```

---

## Security & Containment Guarantees

All user code executed through the assistant is strictly contained:
- `--network none`: Container network access is fully severed; zero external communication.
- `--read-only`: Root filesystem is mounted read-only (`/tmp` in-memory tmpfs with `nosuid,size=64m`).
- Non-root user: Containers run under UID `1000:1000`.
- Dropped capabilities: `--cap-drop ALL` prevents privilege escalation.
- Hard resource limits: 128 MB RAM (Python), 256 MB RAM (Java), 1.0 CPU core, 3s timeout (Python) / 6s timeout (Java).
- In-memory rate limiting: 60 requests/minute per client IP (HTTP 429) with sliding window memory leak protection.
- Payload guardrails: 1 MB maximum request body size (HTTP 413) and 64 KB maximum code size ceiling (HTTP 400).
- In Offline mode, source code and diagnostics are **never transmitted outside the host machine**.
- *Note on verification boundaries:* Air-gap zero-cloud isolation is verified via automated provider-spy tests. Physical Wi-Fi disconnection is a user-directed manual procedure (see [Handover Guide](docs/HANDOVER_GUIDE.md)). Playwright automated browser driver downloads are blocked by network constraints; UI integrity is verified via static DOM tests and Node.js syntax checks.
