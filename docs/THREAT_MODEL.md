# Threat Model (STRIDE Summary)

Scope: Local-first AI Coding Assistant (`apps/api/`, `apps/dashboard/`, `src/`).

| Threat (STRIDE) | Asset / Entry Point | Existing Mitigation | Residual Risk / Future Work |
| :--- | :--- | :--- | :--- |
| **Spoofing** | API endpoints (`/api/*`, `/run`, `/analyze`) | Bearer auth (`hmac.compare_digest`), expiry, revocation, fail-closed on non-loopback | In-memory revocation resets on restart; add persistent SQLite/Redis store for multi-worker deployments |
| **Tampering** | Workspace files via patch/rollback | SHA-256 stale patch check (`409`), CAS approval claim, atomic write (`os.replace`), `post_sha256` rollback conflict guard | Multi-file patches are applied sequentially (grouped rollback mitigates partial states) |
| **Repudiation** | Patch apply / rollback / exec | `X-Request-ID` header, SQLite `checkpoints` history, task citations & impact report | Add append-only structured audit log table |
| **Information Disclosure** | Secrets in files, errors, logs, RAG prompts | `SECRET_FILE_PATTERNS`, `.git/` block, `redact_secrets()` on errors/logs/RAG context, `offline`/`local` skips Gemini | Inline secret scanning in indexer can be expanded; NTFS ACLs recommended on Windows DB |
| **Denial of Service** | Infinite loops, output floods, AI endpoint spam | Timeouts, process-tree kill, 64 KB bounded drain threads, bucketed rate limits, `_CircuitBreaker`, 256 KB patch cap | Full OS CPU/memory/PID quotas require attaching Windows Job Objects / Linux cgroups to every runner |
| **Elevation of Privilege** | Arbitrary code exec, `.git/hooks/*` write, workspace escape | `.git/` & reserved name block, `ALLOWED_WORKSPACE_ROOTS`, reparse-point check, Level `0–4` permission gate, `REQUIRE_STRICT_SANDBOX` fail-closed | Local subprocess execution is NOT a full kernel sandbox (use dedicated low-privilege VM/container for untrusted code) |

## Prompt Injection Boundary

All repository snippets passed to `ModelRouter` by `src/agent/planner.py` are enclosed inside `<untrusted_repo_context>...</untrusted_repo_context>` tags with explicit system-instruction precedence. The LLM can **never** self-approve actions above `ASSISTANT_MAX_AUTO_LEVEL`.
