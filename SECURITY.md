# Security Policy & Implemented Controls

## Intended Deployment Scope

This project is designed for **local, trusted, single-user development environments** (`127.0.0.1`).  
**It is NOT a kernel-level multi-tenant sandbox for executing untrusted public code.**

## Implemented Security Controls (`main`)

- **Authentication & Authorization (`src/security/auth.py`, `apps/api/main.py`):**
  - Global `before_request` Bearer token enforcement when `ASSISTANT_API_TOKEN` is set, `REQUIRE_AUTH=true`, or the client address is non-loopback.
  - Constant-time comparison (`hmac.compare_digest`), optional token expiration (`ASSISTANT_API_TOKEN_EXPIRES_AT`), SHA-256 digest revocation (`revoke_token()`, `ASSISTANT_REVOKED_TOKENS`), and optional workspace allowlist (`ASSISTANT_ALLOWED_WORKSPACES`).
- **Autonomy & Permission Gate (`src/security/permissions.py`, `apps/api/main.py`):**
  - Level `0–4` centralized action model enforced on `/run`, `/api/agent/patches/<id>/approve`, and `/api/agent/checkpoints/<id>/rollback` via `ASSISTANT_MAX_AUTO_LEVEL` and `X-Confirm-Action: true`.
- **Workspace & Path Hardening (`src/workspace/manager.py`, `path_guard.py`):**
  - Rejects filesystem roots, protected system directories, paths outside `ALLOWED_WORKSPACE_ROOTS`, `.git/` internals, null bytes, Windows reserved names (`CON`, `NUL`, etc.), secret filenames (`.env`, `*.pem`, `*.key`, etc.), escaping symlinks, and Windows reparse points (`FILE_ATTRIBUTE_REPARSE_POINT`).
- **Patch & Rollback Integrity (`src/agent/{executor,patcher,history,store}.py`):**
  - Atomic writes (`tempfile` + `fsync` + `os.replace` with Windows lock retry) and 256 KB patch size cap.
  - SHA-256 stale-patch detection (`409`), atomic CAS approval claim, startup recovery for stuck `'applying'` patches, `post_sha256` rollback conflict detection, and grouped task rollback (`/api/agent/tasks/<id>/rollback`).
- **API Hardening & Privacy (`apps/api/main.py`, `src/security/redaction.py`, `src/indexing/retriever.py`):**
  - Bucketed IP rate limiting across all `/api/*` routes (tighter limits on AI endpoints).
  - HTTP security headers (`X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, `Content-Security-Policy`).
  - Centralized `redact_secrets()` applied to API errors, planner fallback logs, and retrieved RAG context snippets.
- **Execution Policy (`src/runtime/isolation.py`, `windows_job.py`):**
  - `EXECUTION_POLICY` (`none`, `analysis_only`, `restricted`, `approved`) and `REQUIRE_STRICT_SANDBOX=true` fail-closed gate.
  - `/health` truthfully reports `sandboxed: false` for the `local-subprocess` backend.
  - Optional pure-stdlib Windows Job Object helper (`src/runtime/windows_job.py`) for process-count, memory, and kill-on-close limits (note: Job Objects alone do NOT block filesystem or network access).

## Known Limitations

- Local subprocess execution runs under the current OS user privileges.
- Rate limiting and in-memory token revocation reset on restart and are not shared across multiple WSGI workers.
- Dashboard `app.js` still uses `innerHTML` in several legacy render paths (gradual migration to `textContent`/DOM builders is tracked).
- On Windows, NTFS ACLs are recommended for `.assistant_data/assistant.db` because `os.chmod(..., 0o600)` is a POSIX control.
