# SECURITY AUDIT REPORT: AI CODING ASSISTANT & CODE REVIEW AGENT

**Date:** October 31, 2026  
**Auditor:** Antigravity AppSec & DevSecOps Engineering  
**Classification:** Internal Audit / Release Readiness  
**Target Branch:** `main` (synchronized with `security/cleanup-strix-artifacts`)  
**Commit SHA:** `09322f53356800ad8e86e00627bfd29d8e9292b7`  
**Overall Security Verdict:** **PASS WITH RESTRICTIONS (LOCAL DEFENSE VERIFIED; REMOTE COMMITS PURGED; SINGLE-TENANT ONLY)**

---

## 1. Executive Summary

A comprehensive, multi-layer security evaluation was performed across the entire repository (`apps/`, `src/`, `scripts/`, `tests/`, and container orchestration configurations). 

The security architecture enforces a strict zero-trust boundary between the untrusted student code submitted for analysis and the host operating environment:
- **Sandbox Isolation:** Python and Java code execution occurs inside ephemeral Docker sibling containers with `--network none`, `--read-only` root filesystems, dropped capabilities, unprivileged user execution (UID 1000:1000), memory limits (128 MB / 256 MB), CPU quota (1.0 core), execution timeouts (3s Python / 5s Java), and strict `tmpfs` mounts.
- **Container Lifecycle:** Explicit unique container naming (`--name sandbox_py_<uuid>`, `--name sandbox_java_<uuid>`) with forced cleanup (`docker rm -f`) on process timeouts. Verified with `docker ps -a`: **0 orphaned sandbox containers exist**.
- **Secret Scanning & Working Tree State:** `scripts/check_secrets.py` verified that 121 Git-tracked files and all staged changes are 100% clean of raw credentials.
- **Vulnerability Audit:** `pip-audit -s osv` verified that all installed Python virtualenv dependencies contain **0 known vulnerabilities**.
- **Historical Git Credential Exposure:** Commit `6dd2211a` containing the historical Gemini API key was completely purged from local Git history via `git-filter-repo` and purged from remote branch history via atomic `--force-with-lease` push. Gitleaks scan of full Git history confirmed **0 leaks found**.
- **GitHub Commit Web Cache:** The historical commit URL returns HTTP 200 due to GitHub's server-side object caching; a support ticket has been prepared to trigger `git gc --prune=now`.

---

## 2. Threat Modeling & Attack Surface Analysis

```mermaid
flowchart TD
    Client["Untrusted Client Request"] -->|"HTTP /run, /analyze"| Ingress["Flask API Gateway (:5000)"]
    Ingress -->|"Input Validation (64KB, Rate Limit, Schema)"| Validated["Validated Payload"]
    Validated -->|"Spawns Ephemeral Container"| DockerDaemon["Host Docker Daemon (/var/run/docker.sock)"]
    DockerDaemon -->|"Isolated Container"| Sandbox["Execution Sandbox (--network none, --read-only, non-root)"]
    Validated -->|"Offline Review"| Ollama["Local Ollama (:11434)"]
    Validated -->|"Online Review (When Configured)"| Gemini["Google Gemini API (Cloud)"]
```

### Attack Vectors Evaluated & Mitigations

| Attack Vector | Threat Scenario | Implemented Mitigation | Verification Status |
| :--- | :--- | :--- | :---: |
| **Command Injection** | Attacker injects shell metacharacters in Java class name or code string | Java runner enforces strict regex `^[A-Za-z_][A-Za-z0-9_]*$` for class names; uses `subprocess.run(list_of_args)` with `shell=False`. | **PASS** (Verified by [`test_command_injection_in_java_class_name`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/test_security_resilience.py#L25-L45)) |
| **Path Traversal** | Attacker specifies `../../` in class name or file operations | Java class name validation rejects slashes, backslashes, dots, and null bytes. Ephemeral temporary directory is scrubbed on exit. | **PASS** (Verified by [`test_path_traversal_in_java_class_name`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/test_security_resilience.py#L48-L68)) |
| **Host Takeover via Docker Socket** | Attacker compromises container and leverages `/var/run/docker.sock` | Untrusted code NEVER runs inside the API container. Untrusted code runs in child containers spawned with `--read-only`, non-root, and no socket mount. Safe for single-tenant / local desktop. | **ACCEPTED RISK** (Documented in [`docker-compose.yml`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/docker-compose.yml#L1-L21)) |
| **Network Exfiltration** | Malicious code attempts outbound socket connections to C2 or internal LAN | Docker sandbox launched with `--network none`. Sockets immediately fail with `Network is unreachable`. | **PASS** (Verified by [`test_live_docker_network_isolation`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/integration/test_docker_java_live.py#L88-L106)) |
| **Filesystem Tampering** | Malicious code attempts to write binaries or modify host files | Sandbox launched with `--read-only`. Any write to root filesystem raises `Read-only file system` error. Only ephemeral 16 MB tmpfs mounted with `noexec,nosuid`. | **PASS** (Verified by [`test_live_docker_java_read_only_rootfs`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/integration/test_docker_java_live.py#L109-L127)) |
| **Privilege Escalation** | Code attempts `setuid` or root escalation inside container | Dropped Linux capabilities (`--cap-drop ALL`), execution under non-root unprivileged user `1000:1000`. | **PASS** (Verified by [`test_live_docker_java_non_root_execution`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/integration/test_docker_java_live.py#L130-L148)) |
| **Denial of Service (CPU/RAM/PIDs)** | Infinite loops, fork bombs, memory exhaustion | Hard memory limit (128 MB Python, 256 MB Java), CPU quota (1 core), PID limit (64), process timeout (3s Python, 5s Java). | **PASS** (Verified by timeout & resource tests) |
| **DoS via Oversized Payload** | Attacker posts 100 MB payload to exhaust server memory | API enforces `MAX_CONTENT_LENGTH = 1 MB` and code string ceiling `len(code) <= 65536` bytes. Returns HTTP 400 Bad Request. | **PASS** (Verified by [`test_payload_too_large_rejection`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/test_security_resilience.py#L107-L124)) |
| **Secret Leakage in Logs/Errors** | Raw API keys returned in stack traces or 502 error responses | Sanitization helper `_sanitize_error_message` redacts `AIzaSy...`, `AQ....`, and sensitive patterns to `[REDACTED]`. | **PASS** (Verified by [`test_secret_redaction_in_error_messages`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/test_security_resilience.py#L75-L92)) |
| **Cross-Origin Abuse (CORS)** | Malicious third-party web pages send cross-origin requests to API | Secure, configurable CORS origins via `CORS_ALLOWED_ORIGINS`. Validates scheme, rejects wildcards `*`, defaults strictly to localhost. | **PASS** (Verified by CORS origin tests in `tests/test_api.py`) |
| **Offline Data Privacy Breach** | User code leaked to cloud LLM while in Offline Mode | Offline mode enforces strict air-gap guarantee: `ReviewService` never instantiates or queries `GeminiClient` when mode is offline. | **PASS** (Verified by [`test_offline_mode_strict_air_gap_guarantee`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/test_security_resilience.py#L170-L195)) |

---

## 3. Secret Scanning & Audit Findings

### Tooling Execution
```powershell
.venv\Scripts\python scripts/check_secrets.py
```

### Results Summary
- **Tracked Files:** 121 files scanned &rarr; **CLEAN (0 leaks detected)**
- **Staged Changes:** **CLEAN (0 leaks detected)**
- **Current Working Diff:** **CLEAN**
- **Git Commit History:** **CLEAN (0 leaks found by Gitleaks)**
- **Remote Synchronization:** Sanitized history pushed to GitHub remote `origin/main` (`09322f5`). Advertised refs are completely clean.

---

## 4. Autonomous Dynamic Scanner (Strix) Assessment

- **Target:** `http://127.0.0.1:5000`
- **Scanner Tool:** Strix 1.6.2 (`C:\Users\kunwa\.local\bin\strix.exe`)
- **Status:** **BLOCKED**
- **Root Cause Analysis:**
  1. *Local Model (`ollama/qwen2.5:3b`):* Strix injects 41 tools with a 102KB system prompt. Compact 3B local models lack multi-turn agent reasoning and fail to complete scans within the 40-turn limit (`MaxTurnsExceeded`).
  2. *Cloud Model (`gemini/gemini-3-flash`):* Upstream Google Gemini Free Tier daily requests quota is exhausted (`429 RESOURCE_EXHAUSTED: Generate content requests per day limit exceeded on Free Tier`).
- **Remediation & Alternative:** The project relies on the deterministic, automated penetration test suite ([`scripts/run_pentest.py`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/scripts/run_pentest.py)).

---

## 5. Automated Dynamic Penetration Test Suite

- **Execution Command:** `.venv\Scripts\python scripts/run_pentest.py`
- **Results:** **19 / 19 PASSED (100% SUCCESS)**
- **Evidence:** [`docs/PENTEST_EVIDENCE.json`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/docs/PENTEST_EVIDENCE.json)
- **Vectors Verified:** HTTP Methods, Endpoint Probing (404), Access Boundaries (127.0.0.1), Command Injection, Subshell Injection, Path Traversal, CORS Security, Input Validation, DoS Defense (>64KB), Info Redaction, Cache Prevention, Sandbox Network Isolation, Read-Only Rootfs, Non-Root UID, Execution Timeout, and Air-Gap Privacy.

---

## 6. Security Verdict & Recommendations

### Final Security Status: **PASS WITH RESTRICTIONS (SINGLE-TENANT ONLY)**
- **Historical Key Exposure:** **PURGED FROM BRANCH HISTORY (PASS)**
  - Revocation: Confirmed revoked by Google (returns HTTP 400).
  - Branch History: Sanitized across all commits and synchronized to `origin/main`.
  - Gitleaks Scan: 0 leaks across complete history.
  - Web UI Cache: Direct SHA URL returns HTTP 200 until server GC; support request prepared.
- **Docker Socket Privilege Boundaries:** **ACCEPTED RISK**
  - Architecture: Spawns ephemeral sibling containers. Safe for single-tenant, developer desktop, and educational lab use.
  - Restriction: Multi-tenant SaaS is strictly prohibited without microVM worker architecture.
