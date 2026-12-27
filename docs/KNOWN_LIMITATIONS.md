# KNOWN LIMITATIONS & ARCHITECTURAL BOUNDARIES

**Project:** AI Coding Assistant & Code Review Agent  
**Architecture:** 100% Docker-Free Local Subprocess Execution  
**Status:** Active (updated for Docker-free architecture)  

---

## 1. Security & Execution Boundaries

### 1. Local Subprocess Execution Is NOT an OS-Level Sandbox
- **Current Runtime:** Python (`sys.executable -I`) and Java (`javac -Xlint:all` / `java -Xmx128m`) execute directly as local host subprocesses without Docker.
- **Actual Guardrails:** Minimal allowlisted environment variables, isolated Python imports (`-I`), temporary working directory cleanup (`ignore_cleanup_errors=True`), wall-clock timeout with process-tree termination (`taskkill /T /F` on Windows / `os.killpg` on POSIX), and concurrent bounded output capture (64 KB per stream).
- **Limitations (What Is NOT Blocked):**
  - Arbitrary user code can read or write files accessible to the current OS user.
  - Network access is **not** automatically blocked.
  - Python memory consumption is **not** hard-limited by the OS.
  - Java `-Xmx128m` caps only the JVM heap, not native/off-heap memory or CPU usage.
  - Process-tree termination is a reliability safeguard, not a complete security boundary.
- **Allowed Scope:** Local, trusted, and educational development environments only. Public multi-user hosting of untrusted code is **not** supported without true OS/VM isolation.

### 2. No Built-In Authentication Layer
- `/run` and `/analyze` have no user authentication or API-key auth.
- Mitigated for local use by binding to `127.0.0.1` by default plus sliding-window rate limiting (`60 req/min/IP`).

### 3. Single-Process Rate Limiter
- `_rate_limit_store` in `apps/api/main.py` is in-memory (with periodic stale-IP pruning). Multi-worker production deployments would need a shared store such as Redis.

---

## 2. Functional & Scope Boundaries

### 1. Single-File Analysis Only
- Analyzes individual Python scripts or single-class Java files. Multi-file project indexing, RAG, and Git diff/rollback are deferred to the future roadmap.

### 2. Supported Programming Languages
- **Supported:** Python `3.11+` and Java `JDK 17+` (verified locally on OpenJDK `25.0.4.1`).
- **Deferred:** C++, Rust, Go, TypeScript.

### 3. Narrow Local Auto-Fixer
- `LocalFixer` (`src/fixer/local_fixer.py`) currently performs targeted deterministic repair only for simple-variable `ZeroDivisionError` cases.

### 4. Historical Reports
- Earlier milestone reports (`FULL_PROJECT_AUDIT_REPORT.md`, `FINAL_PROJECT_COMPLETION_REPORT.md`, `SECURITY_AUDIT_REPORT.md`) document the pre-migration October 2026 Docker architecture for historical traceability and should not be read as the current runtime setup.
