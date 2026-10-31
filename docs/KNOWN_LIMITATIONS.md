# KNOWN LIMITATIONS & ARCHITECTURAL BOUNDARIES

**Project:** AI Coding Assistant & Code Review Agent  
**Date:** October 31, 2026  
**Document Status:** Approved & Audited  

---

## 1. Security & Operational Limitations

### 1. Historical Git Credential Exposure (RESOLVED & REMEDIATED)
- **Status:** **REMEDIATED & VERIFIED (PASS)**
- **Resolution:**
  - Revocation Evidence: The historical Gemini credential was directly tested against Google GenAI API endpoint and rejected with HTTP 400 (`API_KEY_INVALID`), confirming revocation.
  - History Cleansing: Local Git history was rewritten using `git-filter-repo`. All past occurrences across all commits and refs were replaced with documentation placeholder `your_gemini_api_key_here`.
  - Secret Scanner Verification: Gitleaks scanned all reachable commits, refs, tracked files, and staged changes: **0 leaks found**.
  - Replacement: A fresh replacement credential was configured locally in `.env` (gitignored) and verified with live structured reviews.
- **Operational Requirement:** The pre-rewrite backup is preserved locally in `.scratch/backup_pre_filter_repo/` (gitignored). It must NEVER be committed, pushed, or uploaded. Remote `origin/main` was sanitized and synchronized via atomic `--force-with-lease`. GitHub's direct SHA commit URL returns HTTP 200 cached view until backend GC; a support ticket has been prepared.

### 2. Multi-Tenant Docker Socket Privilege Boundary
- **Description:** `apps/api/main.py` requires access to the host Docker daemon (`/var/run/docker.sock`) to spawn ephemeral sandbox containers.
- **Limitation:** Direct Docker daemon access grants root-equivalent control over the host engine. While student code is isolated inside unprivileged child containers, the API container itself is privileged. Therefore, public multi-tenant deployment without an intervening hypervisor boundary (such as AWS Firecracker microVMs or gVisor) is strictly prohibited. Deployment is restricted to single-user local and isolated educational lab environments.

### 3. Autonomous Penetration Scanning Limitations (Strix)
- **Description:** The automated penetration scanner Strix was evaluated using local `qwen2.5:3b` and cloud `gemini-3-flash`.
- **Limitation:** Compact 3B local models lack multi-turn agent reasoning across 41 tools and exceed the 40-turn limit. Upstream Google Gemini Free Tier daily requests quota is exhausted (`429 RESOURCE_EXHAUSTED`). Strix is documented as **BLOCKED**; deterministic 19-point penetration testing is used as the verified compensating control.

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
