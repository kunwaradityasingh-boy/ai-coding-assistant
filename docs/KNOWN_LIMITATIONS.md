# KNOWN LIMITATIONS & ARCHITECTURAL BOUNDARIES

**Project:** AI Coding Assistant & Code Review Agent  
**Date:** October 31, 2026  
**Document Status:** Approved & Audited  

---

## 1. Security & Operational Limitations

### 1. Historical Git Credential Exposure (OPEN HIGH RISK)
- **Description:** A valid Gemini API key was committed to `.env.example` in commit `6dd2211ac4ea688e156dd14ad96d76a2476b436a`.
- **Constraint:** Per explicit user instructions, Git history rewriting and credential rotation were not performed.
- **Limitation:** The repository cannot be open-sourced or pushed to a public remote repository until Git history is rewritten using `git-filter-repo` and the key is rotated in Google Cloud Console.

### 2. Multi-Tenant Docker Socket Privilege Boundary
- **Description:** `apps/api/main.py` requires access to the host Docker daemon (`/var/run/docker.sock`) to spawn ephemeral sandbox containers.
- **Limitation:** Direct Docker daemon access grants root-equivalent control over the host engine. While student code is isolated inside unprivileged child containers, the API container itself is privileged. Therefore, public multi-tenant deployment without an intervening hypervisor boundary (such as AWS Firecracker microVMs or gVisor) is not recommended.

### 3. Local LLM Autonomous Scanning Limitations (Strix)
- **Description:** The automated penetration scanner Strix was evaluated using the local `qwen2.5:3b` model.
- **Limitation:** Compact 3B local models lack the reasoning and tool-calling reliability necessary to complete complex multi-step vulnerability scans within turn budgets. Strix is documented as **BLOCKED/INCOMPLETE** when running on 3B local models.

---

## 2. Functional & Scope Boundaries

### 1. Single-File Analysis Only
- **Status:** By Design for MVP.
- **Limitation:** The current system analyzes individual Python scripts or Java single-class source files. It does not ingest multi-file software projects, Maven/Gradle build graphs, or virtual package trees.

### 2. Supported Programming Languages
- **Languages Supported:** Python (`3.11`) and Java (`17 Temurin`).
- **Deferred Languages:** C++, Rust, Go, TypeScript are deferred to the post-MVP roadmap.

### 3. Execution Sandboxing Restrictions
- **Network Egress:** Strictly disabled (`--network none`). Programs requiring internet access (e.g. `requests.get('https://...')`) will fail with `Network is unreachable`.
- **Interactive Stdin:** Code that requires interactive console inputs (`input()`, `Scanner.nextLine()`) will receive EOF and terminate, as execution is non-interactive batch mode.
- **Execution Timers:** 5 seconds for Python, 10 seconds for Java. Long-running computational batch jobs will be killed with `timed_out: true`.

### 4. Headless Browser Testing
- **Limitation:** Headless Chromium/Playwright drivers cannot be automatically downloaded in offline or air-gapped network environments. Frontend testing relies on high-fidelity DOM inspection, Node.js syntax verification, and live HTTP endpoint assertions.
