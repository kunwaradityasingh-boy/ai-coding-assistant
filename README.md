# AI Coding Assistant & Code Review Agent

A professional multi-language AI coding assistant and code review agent combining deterministic syntax parsing, compiler/runtime diagnostics, isolated Docker sandboxed execution, **Dual-Mode AI review (Cloud Gemini & Local Ollama)**, beginner-friendly tutoring, targeted automated fixing, and sandbox re-verification for **Python 3.11** and **Java 17 (OpenJDK)**.

---

## Operational Modes

The assistant supports three operational modes, configurable via `.env` (`AI_MODE`) or through the UI dropdown:

1. **Auto Mode (Default)**: Multi-tier fallback hierarchy:
   $$\text{Gemini Cloud} \xrightarrow{\text{if unavailable}} \text{Local Ollama} \xrightarrow{\text{if unavailable}} \text{Deterministic Local Rules}$$
2. **Offline Mode**: Air-gapped execution with **strictly zero cloud egress**. All review operations run locally via Ollama (`qwen2.5:3b`) with deterministic rule fallback. Ideal for air-gapped environments and private codebases.
3. **Online Mode**: Uses Google Gemini (`gemini-3.6-flash`) directly. If cloud services or API keys fail, errors are reported honestly without silent degradation.

---

## Supported Languages & Environments

- **Python 3.11**: AST syntax parsing, Flake8 static linting, locked-down Docker execution (`python:3.11-alpine`), targeted `ZeroDivisionError` repair and verification.
- **Java 17 (OpenJDK)**: Compiler-backed validation (`javac -Xlint`), isolated Docker execution (`eclipse-temurin:17-jdk`), diagnostic column parsing, targeted `ArithmeticException` repair and verification.

---

## Documentation

Comprehensive project documentation appropriate for academic evaluation and production operations is available in the [`docs/`](docs/) directory:

- [Software Requirements Specification (SRS)](docs/SRS.md): Formal IEEE 830-style specification of functional, non-functional, security, and interface requirements.
- [High-Level Design (HLD)](docs/HLD.md): System architecture, tier decomposition, container security boundary, and threat modeling.
- [Low-Level Design (LLD)](docs/LLD.md): Class diagrams, interface signatures, sequence diagrams, and exhaustive REST API schemas.
- [Testing Guide & Verification Manual](docs/TESTING_GUIDE.md): Test pyramid, 188-test inventory, execution commands, and documented environmental constraints.
- [Project Handover & Operational Manual](docs/HANDOVER_GUIDE.md): Prerequisites, installation, `.env` setup, startup commands, and viva demonstration checklist.
- [Implementation Plan & Roadmap](docs/IMPLEMENTATION_PLAN.md): Completed milestone inventory (Milestones 1–8) and future major-project roadmap.
- [Offline Mode & Air-Gap Guide](docs/OfflineMode.md): Zero-egress offline operation, Ollama setup, and air-gap verification.
- [Final Acceptance Test Report](docs/FINAL_ACCEPTANCE_TEST_REPORT.md): Practical live runtime test results and acceptance verdict.
- [Full Forensic Audit Report](docs/FULL_PROJECT_AUDIT_REPORT.md): Deep-dive security, vulnerability, quality, and architecture audit findings.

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

The project includes **188 automated tests** (148 unit tests in `tests/` + 40 live integration and acceptance scenarios in `tests/integration/`):

```bash
# Run the decoupled unit test suite (148 tests):
pytest -v

# Run mode orchestration tests (including air-gap zero cloud egress tests):
pytest tests/test_review_service_modes.py tests/test_ollama.py -v

# Run dashboard UI integration tests:
pytest tests/test_dashboard_ui.py -v

# Run live Docker integration tests (requires Docker daemon):
pytest tests/integration/test_docker_runner_live.py tests/integration/test_docker_java_live.py -v

# Run entire test suite (all 188 tests):
pytest -o "addopts=" -v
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
