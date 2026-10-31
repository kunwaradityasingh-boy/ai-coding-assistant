# MANDATORY 15-POINT PRODUCTION & SECURITY CHECKLIST

**Project:** AI Coding Assistant & Code Review Agent  
**Audit Date:** October 31, 2026  
**Auditor:** Antigravity AppSec Engineering  
**Reference Test:** [`tests/test_security_resilience.py::test_mandatory_15_point_security_checklist`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/test_security_resilience.py#L225-L283)  
**Overall Checklist Verdict:** **PASS (15 / 15 Security Controls Verified)**

---

## The 15 Mandatory Security Controls

| # | Control Item | Requirement Description | Verification Evidence | Status |
| :-: | :--- | :--- | :--- | :---: |
| **1** | **Network Isolation** | Untrusted code must have zero outbound/inbound network connectivity during execution. | Docker sandbox executes with `--network none`. Verified in [`test_live_docker_network_isolation`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/integration/test_docker_java_live.py#L88). | **PASS** |
| **2** | **Read-Only Root Filesystem** | Container root filesystem must be mounted immutable to prevent dropping executables. | Docker sandbox executes with `--read-only`. Verified in [`test_live_docker_java_read_only_rootfs`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/integration/test_docker_java_live.py#L109). | **PASS** |
| **3** | **Non-Root Execution** | Code must execute under an unprivileged user ID (UID 1000 or nobody). | Containers run with `--user nobody` (Python) and unprivileged user (Java). Verified in [`test_live_docker_java_non_root_execution`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/integration/test_docker_java_live.py#L130). | **PASS** |
| **4** | **Dropped Linux Capabilities** | Drop all standard Linux kernel capabilities to prevent privilege escalation. | Runner invokes `--cap-drop ALL`. Verified in container invocation arguments. | **PASS** |
| **5** | **Memory Ceilings** | Hard RAM limits to eliminate container memory-exhaustion Denial-of-Service. | Sandbox runs with `--memory 128m` (Python) and `--memory 512m` (Java). | **PASS** |
| **6** | **CPU Quota Limits** | CPU throttling to prevent crypto-mining or thread-locking the host CPU. | Sandbox runs with `--cpus 0.5`. Enforced on all runner invocations. | **PASS** |
| **7** | **Process/PID Limits** | Fork-bomb mitigation by capping the maximum allowable process IDs. | Sandbox configured with `--pids-limit 32`. Prevents recursive process spawning. | **PASS** |
| **8** | **Strict Execution Timeouts** | Maximum wall-clock process execution time before forced termination. | Timeout enforced at 5s (Python) and 10s (Java). Verified in timeout test suites. | **PASS** |
| **9** | **Restricted Temporary Storage** | Ephemeral storage mounted as strictly non-executable and size-capped. | Mounted via `--tmpfs /tmp:rw,noexec,nosuid,size=16m`. Code cannot execute out of `/tmp`. | **PASS** |
| **10** | **Ephemeral File Cleanup** | All host temp files created during compilation or staging deleted on completion. | Cleaned up reliably in `finally:` blocks inside `JavaRunner` and `PythonRunner`. | **PASS** |
| **11** | **Command Injection Defense** | No dynamic shell string formatting (`shell=False`) and strict input regex. | Strict class name regex `^[A-Za-z_][A-Za-z0-9_]*$`. Verified in [`test_command_injection_in_java_class_name`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/test_security_resilience.py#L25). | **PASS** |
| **12** | **Path Traversal Defense** | Path separators and directory escape sequences rejected on input. | Class names rejecting slashes, backslashes, dots, and null bytes. Verified in [`test_path_traversal_in_java_class_name`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/test_security_resilience.py#L48). | **PASS** |
| **13** | **Secret Redaction in Responses** | Error responses and server logs must mask API keys and credentials. | Error sanitization helper `_sanitize_error_message` converts keys to `[REDACTED]`. Verified in [`test_secret_redaction_in_error_messages`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/test_security_resilience.py#L75). | **PASS** |
| **14** | **Configurable, Validated CORS** | Cross-Origin Resource Sharing must validate origins and reject wildcards `*`. | Implemented in `apps/api/main.py`. Rejects wildcards, parses schemes, tested in `tests/test_api.py`. | **PASS** |
| **15** | **Offline Air-Gap Guarantee** | When Offline mode is requested, no external cloud callouts may occur. | Enforced in `ReviewService`. Verified in [`test_offline_mode_strict_air_gap_guarantee`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/test_security_resilience.py#L170). | **PASS** |

---

## Automated Verification

The entire 15-point checklist is continuously tested and verified in automated CI via [`tests/test_security_resilience.py::test_mandatory_15_point_security_checklist`](file:///c:/Users/kunwa/OneDrive/Desktop/ai-coding-assistant/tests/test_security_resilience.py#L225-L283).
