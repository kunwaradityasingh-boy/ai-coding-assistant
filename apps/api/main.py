import os
import re
import shutil
import sys
import time
import uuid
from collections import defaultdict
from pathlib import Path

# Ensure repository root is on sys.path for direct script execution
_REPO_ROOT = str(Path(__file__).resolve().parent.parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from flask import Flask, jsonify, request  # noqa: E402
from flask_cors import CORS  # noqa: E402

from src.analysis.evidence_builder import build_code_evidence  # noqa: E402
from src.analysis.java_evidence_builder import build_java_evidence  # noqa: E402
from src.fixer.java_fixer import JavaFixer  # noqa: E402
from src.fixer.local_fixer import LocalFixer  # noqa: E402
from src.review.review_service import ReviewService  # noqa: E402
from src.runtime.isolation import get_isolation_policy  # noqa: E402
from src.runtime.java_runner import run_java_code  # noqa: E402
from src.runtime.python_runner import run_python_code  # noqa: E402
from src.security.auth import (  # noqa: E402
    is_auth_required,
    is_workspace_authorized,
    verify_bearer_token,
)
from src.security.permissions import AutonomyLevel, evaluate_permission  # noqa: E402
from src.security.redaction import redact_secrets  # noqa: E402
from src.tutor.local_tutor import LocalTutor  # noqa: E402
from src.verification.java_verifier import JavaVerifier  # noqa: E402
from src.verification.verifier import Verifier  # noqa: E402


app = Flask(__name__)

app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024

_rate_limit_store = defaultdict(list)
_rate_limit_last_cleanup = 0.0
_ollama_health_cache: dict[str, float | bool] = {"ts": 0.0, "available": False}
_OLLAMA_HEALTH_TTL_SECONDS = 15.0


def _is_local_java_available() -> bool:
    return bool(shutil.which("javac") and shutil.which("java"))


def _is_local_python_available() -> bool:
    return bool(sys.executable and Path(sys.executable).exists())


def _is_ollama_available(use_cache: bool = True) -> bool:
    now = time.time()
    if use_cache and (now - float(_ollama_health_cache["ts"])) < _OLLAMA_HEALTH_TTL_SECONDS:
        return bool(_ollama_health_cache["available"])
    try:
        from src.review.ollama_client import OllamaClient
        available = OllamaClient().is_available(timeout=1.0)
    except Exception:
        available = False
    _ollama_health_cache["ts"] = now
    _ollama_health_cache["available"] = available
    return available


def _sanitize_error_message(message: str) -> str:
    if not message:
        return "An unexpected error occurred."
    return redact_secrets(str(message))


def _prune_rate_limit_store(window_start: float, now: float) -> None:
    """Periodically evict stale IP buckets to prevent unbounded memory growth."""
    global _rate_limit_last_cleanup
    if now - _rate_limit_last_cleanup < 60.0:
        return
    _rate_limit_last_cleanup = now
    stale_ips = [
        ip for ip, ts_list in _rate_limit_store.items()
        if not ts_list or ts_list[-1] <= window_start
    ]
    for ip in stale_ips:
        _rate_limit_store.pop(ip, None)


def _check_rate_limit(bucket: str = "global", limit_override: int | None = None):
    """Lightweight in-memory IP rate limiter with per-bucket limits.

    Bypassed when app.config["TESTING"] is True or
    app.config["RATE_LIMIT_ENABLED"] is False.
    Note: for multi-worker production deployments, replace with a shared
    store (e.g. Redis).
    """
    if app.config.get("TESTING", False) or not app.config.get(
        "RATE_LIMIT_ENABLED", True
    ):
        return None

    limit = limit_override if limit_override is not None else app.config.get("RATE_LIMIT_PER_MINUTE", 60)
    client_ip = request.remote_addr or "127.0.0.1"
    key = f"{bucket}:{client_ip}"
    now = time.time()
    window_start = now - 60.0

    _prune_rate_limit_store(window_start, now)

    timestamps = [t for t in _rate_limit_store[key] if t > window_start]
    if timestamps:
        _rate_limit_store[key] = timestamps
    else:
        _rate_limit_store.pop(key, None)

    if len(timestamps) >= limit:
        response = jsonify(
            {
                "success": False,
                "error": "Too many requests. Please slow down.",
            }
        )
        response.status_code = 429
        response.headers["Retry-After"] = "60"
        return response

    _rate_limit_store[key].append(now)
    return None


@app.before_request
def _enforce_security_middleware():
    """Enforce authentication, workspace authorization, and rate limiting globally."""
    if request.method == "OPTIONS":
        return None

    path = request.path or "/"
    if path in ("/", "/health"):
        return None

    # Authentication (fail closed if token configured, REQUIRE_AUTH=true, or non-loopback)
    if is_auth_required(request.remote_addr):
        auth_header = request.headers.get("Authorization")
        if not verify_bearer_token(auth_header):
            return jsonify(
                {
                    "success": False,
                    "error": "Unauthorized. Provide a valid Bearer token.",
                }
            ), 401

    # Workspace-scoped authorization check when workspace_id is present
    ws_id: int | None = None
    if request.view_args and isinstance(request.view_args.get("workspace_id"), int):
        ws_id = request.view_args["workspace_id"]
    elif request.args.get("workspace_id", "").isdigit():
        ws_id = int(request.args["workspace_id"])
    elif request.is_json:
        body = request.get_json(silent=True) or {}
        if isinstance(body, dict) and isinstance(body.get("workspace_id"), int):
            ws_id = body["workspace_id"]
    if ws_id is not None and not is_workspace_authorized(ws_id):
        return jsonify(
            {
                "success": False,
                "error": "Forbidden. Token is not authorized for this workspace.",
            }
        ), 403

    # Route-specific rate limiting for expensive endpoints
    if path.startswith("/api/models/complete") or path.startswith("/api/agent/tasks"):
        rl_err = _check_rate_limit(
            bucket="ai_heavy",
            limit_override=app.config.get("AI_RATE_LIMIT_PER_MINUTE", 20),
        )
        if rl_err is not None:
            return rl_err
    elif path.startswith("/api/"):
        rl_err = _check_rate_limit(bucket="api")
        if rl_err is not None:
            return rl_err

    # Centralized Level 0-4 permission gate for execution/modification routes
    raw_max_level = os.getenv("ASSISTANT_MAX_AUTO_LEVEL", "3").strip()
    try:
        max_auto_level = AutonomyLevel(max(0, min(int(raw_max_level), 4)))
    except ValueError:
        max_auto_level = AutonomyLevel.PROPOSAL
    explicit_confirm = request.headers.get("X-Confirm-Action", "").strip().lower() in ("1", "true", "yes")

    action_name: str | None = None
    if path == "/run" and request.method == "POST":
        action_name = "code.execute"
    elif path.endswith("/approve") and path.startswith("/api/agent/patches/"):
        action_name = "patch.approve"
    elif path.endswith("/rollback") and path.startswith("/api/agent/checkpoints/"):
        action_name = "patch.approve"

    if action_name is not None:
        decision = evaluate_permission(
            action_name,
            max_auto_level=max_auto_level,
            explicitly_approved=explicit_confirm,
        )
        if not decision.allowed:
            return jsonify(
                {
                    "success": False,
                    "error": decision.reason,
                    "required_level": int(decision.required_level),
                }
            ), 403

    return None


@app.after_request
def _apply_security_headers(response):
    """Attach defensive HTTP security headers and request correlation ID."""
    req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    response.headers.setdefault("X-Request-ID", req_id[:64])
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'none'; frame-ancestors 'none'",
    )
    return response


def _validate_code_request():
    """Validate common JSON body fields for /run and /analyze endpoints.

    Returns (data, code, language, None) on success, or
    (None, None, None, (response, status_code)) on validation error.
    """
    data = request.get_json(silent=True)

    if data is None:
        return None, None, None, (
            jsonify({"success": False, "error": "Invalid JSON request."}),
            400,
        )

    if not data or "code" not in data:
        return None, None, None, (
            jsonify({"success": False, "error": "Code is required."}),
            400,
        )

    code = data["code"]

    if not isinstance(code, str):
        return None, None, None, (
            jsonify({"success": False, "error": "Code must be a string."}),
            400,
        )

    if not code.strip():
        return None, None, None, (
            jsonify({"success": False, "error": "Code cannot be empty."}),
            400,
        )

    max_code_size = app.config.get("MAX_CODE_SIZE", 64 * 1024)
    if len(code) > max_code_size:
        return None, None, None, (
            jsonify(
                {
                    "success": False,
                    "error": f"Code exceeds maximum allowed size of {max_code_size // 1024} KB.",
                }
            ),
            400,
        )

    language = str(data.get("language", "python")).lower()
    if language not in ("python", "java"):
        return None, None, None, (
            jsonify(
                {
                    "success": False,
                    "error": f"Unsupported language: '{language}'. Supported languages: python, java.",
                }
            ),
            400,
        )

    return data, code, language, None


@app.errorhandler(413)
def handle_request_too_large(error):
    return jsonify(
        {
            "success": False,
            "error": "Request body is too large.",
        }
    ), 413


def _get_allowed_cors_origins(raw_cors: str | None = None) -> list[str]:
    """Resolve and validate allowed CORS origins, enforcing safe defaults.

    Preserves loopback development origins, validates scheme and host formatting,
    strictly rejects wildcards ('*') and malformed entries, and logs warnings.
    """
    default_origins = [
        "http://127.0.0.1:5001",
        "http://localhost:5001",
    ]
    if raw_cors is None:
        raw_cors = os.getenv("CORS_ORIGINS", "")

    raw_cors = raw_cors.strip()
    if not raw_cors:
        return list(default_origins)

    allowed = list(default_origins)
    # Strictly validate origin format: http:// or https:// with valid hostname/IP, optional port, no path
    origin_re = re.compile(r"^https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?$")

    for origin in [o.strip() for o in raw_cors.split(",") if o.strip()]:
        if origin == "*":
            app.logger.warning("Wildcard CORS origin '*' is prohibited for security and will be ignored.")
            continue
        if origin_re.match(origin):
            if origin not in allowed:
                allowed.append(origin)
        else:
            app.logger.warning(
                "Ignoring malformed CORS origin: '%s'. Format must be http(s)://host[:port].",
                origin,
            )

    return allowed


CORS(
    app,
    origins=_get_allowed_cors_origins(),
)


@app.get("/")
def home():
    return "AI Coding Assistant is running!"


@app.get("/health")
def health_check():
    from src.review.ai_config import GEMINI_API_KEY, OLLAMA_MODEL

    python_ok = _is_local_python_available()
    java_ok = _is_local_java_available()
    ollama_ok = _is_ollama_available()
    gemini_configured = bool(GEMINI_API_KEY)
    policy = get_isolation_policy()

    return jsonify(
        {
            "status": "healthy",
            "execution_runtime": {
                "engine": policy.backend_name,
                "sandboxed": policy.os_sandbox_enforced,
                "python_available": python_ok,
                "java_available": java_ok,
                "max_memory_mb": policy.max_memory_mb,
                "max_timeout_seconds": policy.max_timeout_seconds,
            },
            # Deprecated compatibility alias; truthfully reports OS sandbox status
            "docker_sandbox": {
                "available": False,
                "engine": policy.backend_name,
                "sandboxed": False,
            },
            "ai_providers": {
                "gemini": {
                    "configured": gemini_configured,
                },
                "ollama": {
                    "available": ollama_ok,
                    "model": OLLAMA_MODEL,
                },
            },
            "supported_languages": ["python", "java"],
            "supported_modes": ["auto", "online", "offline"],
        }
    )


@app.post("/run")
def run_code():
    rate_limit_error = _check_rate_limit()
    if rate_limit_error is not None:
        return rate_limit_error

    _, code, language, err = _validate_code_request()
    if err is not None:
        return err

    try:
        if language == "java":
            runner = (
                app.config.get("JAVA_RUNNER")
                if app.config.get("JAVA_RUNNER") is not None
                else run_java_code
            )
        else:
            runner = (
                app.config.get("RUNNER")
                if app.config.get("RUNNER") is not None
                else run_python_code
            )

        result = runner(code)

        return jsonify(
            {
                "success": result["success"],
                "stdout": result["stdout"],
                "stderr": result["stderr"],
                "return_code": result["return_code"],
                "timed_out": result["timed_out"],
                "infrastructure_error": result.get("infrastructure_error", False),
                "language": language,
            }
        )

    except Exception:
        app.logger.exception(
            "Unexpected error while running code."
        )

        return jsonify(
            {
                "success": False,
                "error": "Internal server error.",
            }
        ), 500


@app.post("/analyze")
def analyze_code():
    rate_limit_error = _check_rate_limit()
    if rate_limit_error is not None:
        return rate_limit_error

    data, code, language, err = _validate_code_request()
    if err is not None:
        return err

    mode = data.get("mode")
    if mode is not None:
        mode = str(mode).lower()
        if mode not in ("auto", "online", "offline"):
            return jsonify(
                {
                    "success": False,
                    "error": f"Unsupported mode: '{mode}'. Supported modes: auto, online, offline.",
                }
            ), 400

    try:
        if language == "java":
            runner = (
                app.config.get("JAVA_RUNNER")
                if app.config.get("JAVA_RUNNER") is not None
                else run_java_code
            )
            evidence = build_java_evidence(code, runner=runner)
            fixer = JavaFixer()

            def verifier_factory(r):
                return JavaVerifier(runner=r)
        else:
            runner = (
                app.config.get("RUNNER")
                if app.config.get("RUNNER") is not None
                else run_python_code
            )
            evidence = build_code_evidence(code, runner=runner)
            fixer = LocalFixer()

            def verifier_factory(r):
                return Verifier(runner=r)

        # -------------------------------------------------
        # 2. Code Review (Dual-Mode: Online / Offline / Auto)
        # -------------------------------------------------
        review_service = (
            app.config.get("REVIEW_SERVICE")
            if app.config.get("REVIEW_SERVICE") is not None
            else ReviewService()
        )

        review_result = review_service.review(
            code,
            evidence,
            mode=mode,
        )

        # -------------------------------------------------
        # 3. Beginner Tutor
        # -------------------------------------------------
        tutor = LocalTutor()

        tutor_result = tutor.teach(
            code,
            evidence,
        )

        # -------------------------------------------------
        # 4. Automatic Fix
        # -------------------------------------------------
        fix_result = fixer.fix(
            code,
            evidence,
        )

        # -------------------------------------------------
        # 5. Verify generated fix
        # -------------------------------------------------
        verification_result = None

        if fix_result.success and fix_result.fixed_code:
            verifier = verifier_factory(runner)

            verification_result = verifier.verify(
                original_code=code,
                fixed_code=fix_result.fixed_code,
            )

        # -------------------------------------------------
        # 6. Final API response
        # -------------------------------------------------
        effective_mode = mode or getattr(review_service, "mode", "auto")
        return jsonify(
            {
                "success": True,
                "language": language,
                "mode": effective_mode,

                "evidence": {
                    "syntax_valid": evidence.syntax_valid,
                    "static_issues_count": len(evidence.static_issues),
                    "runtime": {
                        "success": evidence.runtime_result["success"] if evidence.runtime_result else False,
                        "stdout": evidence.runtime_result.get("stdout", "") if evidence.runtime_result else "",
                        "stderr": evidence.runtime_result.get("stderr", "") if evidence.runtime_result else "",
                        "exit_code": (
                            evidence.runtime_result.get("return_code")
                            if evidence.runtime_result else None
                        ),
                        "timed_out": (
                            evidence.runtime_result.get("timed_out", False)
                            if evidence.runtime_result else False
                        ),
                        "infrastructure_error": (
                            evidence.runtime_result.get("infrastructure_error", False)
                            if evidence.runtime_result else False
                        ),
                    } if evidence.runtime_result else None,
                },

                "review": {
                    "summary": review_result.summary,
                    "source": review_result.source,

                    "issues": [
                        {
                            "severity": issue.severity,
                            "category": issue.category,
                            "message": issue.message,
                            "line": issue.line,
                            "suggestion": issue.suggestion,
                        }
                        for issue in review_result.issues
                    ],

                    "positive_points": review_result.positive_points,
                },

                "tutor": {
                    "explanation": tutor_result.explanation,
                    "hints": tutor_result.hints,
                    "concept": tutor_result.concept,
                    "next_step": tutor_result.next_step,
                },

                "fix": {
                    "success": fix_result.success,
                    "fixed_code": fix_result.fixed_code,
                    "explanation": fix_result.explanation,
                    "changes": fix_result.changes,
                },

                "verification": (
                    {
                        "success": verification_result.success,
                        "status": getattr(
                            verification_result,
                            "status",
                            "VERIFIED" if verification_result.success else "FAILED",
                        ),
                        "syntax_valid": verification_result.syntax_valid,
                        "runtime_success": verification_result.runtime_success,
                        "errors": verification_result.errors,
                        "details": verification_result.details,
                    }
                    if verification_result
                    else None
                ),
            }
        )

    except RuntimeError as err:
        app.logger.warning(
            "Analysis runtime failure: %s", err
        )

        return jsonify(
            {
                "success": False,
                "error": _sanitize_error_message(str(err)),
            }
        ), 502

    except Exception:
        app.logger.exception(
            "Unexpected error while analyzing code."
        )

        return jsonify(
            {
                "success": False,
                "error": "Internal server error.",
            }
        ), 500


from apps.api.agent_routes import agent_bp  # noqa: E402
from apps.api.model_routes import models_bp  # noqa: E402
from apps.api.toolkit_routes import toolkit_bp  # noqa: E402
from apps.api.workspace_routes import workspace_bp  # noqa: E402

app.register_blueprint(agent_bp)
app.register_blueprint(models_bp)
app.register_blueprint(toolkit_bp)
app.register_blueprint(workspace_bp)


if __name__ == "__main__":
    debug_mode = os.getenv(
        "FLASK_DEBUG",
        "false",
    ).lower() == "true"

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5000"))

    app.run(
        host=host,
        port=port,
        debug=debug_mode,
    )
