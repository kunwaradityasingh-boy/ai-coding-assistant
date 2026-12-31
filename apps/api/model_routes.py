"""Flask Blueprint for Phase 2 Model Intelligence endpoints."""
from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from src.models.router import ModelRouter
from src.security.redaction import redact_secrets

models_bp = Blueprint("models", __name__, url_prefix="/api/models")


def _get_router() -> ModelRouter:
    router = current_app.config.get("MODEL_ROUTER")
    if router is None:
        router = ModelRouter()
        current_app.config["MODEL_ROUTER"] = router
    return router


@models_bp.get("/status")
def models_status():
    router = _get_router()
    return jsonify({"success": True, "providers": router.status()})


@models_bp.get("/list")
def models_list():
    router = _get_router()
    providers = router.status()
    available = [
        {"provider": p["provider"], "model": p["model"], "available": p["available"]}
        for p in providers
    ]
    return jsonify({"success": True, "models": available})


@models_bp.post("/complete")
def models_complete():
    data = request.get_json(silent=True)
    if not data or not isinstance(data.get("prompt"), str) or not data["prompt"].strip():
        return jsonify({"success": False, "error": "Non-empty 'prompt' is required."}), 400

    mode = str(data.get("mode", "auto")).lower()
    if mode not in ("auto", "online", "offline", "local"):
        return jsonify({"success": False, "error": f"Unsupported mode: '{mode}'."}), 400

    try:
        res = _get_router().complete(
            data["prompt"],
            mode=mode,
            provider=data.get("provider"),
            model=data.get("model"),
            system_prompt=data.get("system_prompt"),
            expect_json=bool(data.get("expect_json", False)),
        )
        return jsonify(
            {
                "success": True,
                "provider": res.provider,
                "model": res.model,
                "text": res.text,
                "data": res.data,
                "used_fallback": res.used_fallback,
                "context_truncated": res.context_truncated,
            }
        )
    except ValueError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 400
    except RuntimeError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 502
