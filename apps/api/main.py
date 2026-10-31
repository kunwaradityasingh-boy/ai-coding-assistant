import os
import re
import subprocess
import sys
import time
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
from src.runtime.java_runner import run_java_code  # noqa: E402
from src.runtime.python_runner import run_python_code  # noqa: E402
from src.tutor.local_tutor import LocalTutor  # noqa: E402
from src.verification.java_verifier import JavaVerifier  # noqa: E402
from src.verification.verifier import Verifier  # noqa: E402


app = Flask(__name__)

app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024

_rate_limit_store = defaultdict(list)


def _is_docker_available() -> bool:
    try:
        proc = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            timeout=4,
        )
        return proc.returncode == 0
    except Exception:
        return False


def _is_ollama_available() -> bool:
    try:
        from src.review.ollama_client import OllamaClient
        return OllamaClient().is_available(timeout=1.0)
    except Exception:
        return False


def _sanitize_error_message(message: str) -> str:
    if not message:
        return "An unexpected error occurred."
    sanitized = re.sub(
        r"(AIzaSy[A-Za-z0-9_-]{33}|AQ\.[A-Za-z0-9_-]{40,}|[A-Za-z0-9_-]{32,})",
        "[REDACTED]",
        str(message),
    )
    return sanitized


def _check_rate_limit():
    """Lightweight in-memory IP rate limiter.

    Bypassed when app.config["TESTING"] is True or
    app.config["RATE_LIMIT_ENABLED"] is False.
    """
    if app.config.get("TESTING", False) or not app.config.get(
        "RATE_LIMIT_ENABLED", True
    ):
        return None

    limit = app.config.get("RATE_LIMIT_PER_MINUTE", 60)
    client_ip = request.remote_addr or "127.0.0.1"
    now = time.time()
    window_start = now - 60.0

    timestamps = [t for t in _rate_limit_store[client_ip] if t > window_start]
    if timestamps:
        _rate_limit_store[client_ip] = timestamps
    else:
        _rate_limit_store.pop(client_ip, None)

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

    _rate_limit_store[client_ip].append(now)
    return None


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

    docker_ok = _is_docker_available()
    ollama_ok = _is_ollama_available()
    gemini_configured = bool(GEMINI_API_KEY)

    return jsonify(
        {
            "status": "healthy",
            "docker_sandbox": {
                "available": docker_ok,
                "engine": "docker",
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

    data = request.get_json(silent=True)

    if data is None:
        return jsonify(
            {
                "success": False,
                "error": "Invalid JSON request.",
            }
        ), 400

    if not data or "code" not in data:
        return jsonify(
            {
                "success": False,
                "error": "Code is required.",
            }
        ), 400

    code = data["code"]

    if not isinstance(code, str):
        return jsonify(
            {
                "success": False,
                "error": "Code must be a string.",
            }
        ), 400

    if not code.strip():
        return jsonify(
            {
                "success": False,
                "error": "Code cannot be empty.",
            }
        ), 400

    max_code_size = app.config.get("MAX_CODE_SIZE", 64 * 1024)
    if len(code) > max_code_size:
        return jsonify(
            {
                "success": False,
                "error": f"Code exceeds maximum allowed size of {max_code_size // 1024} KB.",
            }
        ), 400

    language = data.get("language", "python").lower()
    if language not in ("python", "java"):
        return jsonify(
            {
                "success": False,
                "error": f"Unsupported language: '{language}'. Supported languages: python, java.",
            }
        ), 400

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

    data = request.get_json(silent=True)

    if data is None:
        return jsonify(
            {
                "success": False,
                "error": "Invalid JSON request.",
            }
        ), 400

    if not data or "code" not in data:
        return jsonify(
            {
                "success": False,
                "error": "Code is required.",
            }
        ), 400

    code = data["code"]

    if not isinstance(code, str):
        return jsonify(
            {
                "success": False,
                "error": "Code must be a string.",
            }
        ), 400

    if not code.strip():
        return jsonify(
            {
                "success": False,
                "error": "Code cannot be empty.",
            }
        ), 400

    max_code_size = app.config.get("MAX_CODE_SIZE", 64 * 1024)
    if len(code) > max_code_size:
        return jsonify(
            {
                "success": False,
                "error": f"Code exceeds maximum allowed size of {max_code_size // 1024} KB.",
            }
        ), 400

    language = data.get("language", "python").lower()
    if language not in ("python", "java"):
        return jsonify(
            {
                "success": False,
                "error": f"Unsupported language: '{language}'. Supported languages: python, java.",
            }
        ), 400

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


if __name__ == "__main__":
    debug_mode = os.getenv(
        "FLASK_DEBUG",
        "false",
    ).lower() == "true"

    port = int(os.getenv("PORT", "5000"))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=debug_mode,
    )
