"""Flask Blueprint for Phase 4 Developer Toolkit endpoints."""
from __future__ import annotations

from pathlib import Path

from flask import Blueprint, current_app, jsonify, request

from src.indexing.db import IndexDB
from src.models.router import ModelRouter
from src.security.redaction import redact_secrets
from src.toolkit.actions import run_toolkit_action
from src.toolkit.capabilities import detect_language_capabilities
from src.toolkit.git_info import get_git_diff, get_git_status
from src.toolkit.quality import analyze_quality
from src.toolkit.security_scan import scan_security

toolkit_bp = Blueprint("toolkit", __name__, url_prefix="/api/toolkit")


@toolkit_bp.get("/capabilities")
def capabilities():
    return jsonify({"success": True, "languages": detect_language_capabilities()})


@toolkit_bp.post("/security")
def toolkit_security():
    data = request.get_json(silent=True) or {}
    code = data.get("code")
    if not isinstance(code, str) or not code.strip():
        return jsonify({"success": False, "error": "Non-empty 'code' is required."}), 400
    language = str(data.get("language", "python")).lower()
    return jsonify({"success": True, **scan_security(code, language=language)})


@toolkit_bp.post("/quality")
def toolkit_quality():
    data = request.get_json(silent=True) or {}
    code = data.get("code")
    if not isinstance(code, str) or not code.strip():
        return jsonify({"success": False, "error": "Non-empty 'code' is required."}), 400
    language = str(data.get("language", "python")).lower()
    return jsonify({"success": True, **analyze_quality(code, language=language)})


@toolkit_bp.post("/<action>")
def toolkit_ai_action(action: str):
    if action not in ("explain", "refactor", "docs", "tests"):
        return jsonify({"success": False, "error": f"Unknown action: '{action}'."}), 404
    data = request.get_json(silent=True) or {}
    code = data.get("code")
    if not isinstance(code, str) or not code.strip():
        return jsonify({"success": False, "error": "Non-empty 'code' is required."}), 400
    language = str(data.get("language", "python")).lower()
    mode = str(data.get("mode", "auto")).lower()
    router = current_app.config.get("MODEL_ROUTER") or ModelRouter()
    try:
        res = run_toolkit_action(action, code, language=language, mode=mode, router=router)
        return jsonify({"success": True, **res})
    except ValueError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 400
    except RuntimeError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 502


@toolkit_bp.get("/git/status")
def toolkit_git_status():
    ws_id = request.args.get("workspace_id", type=int)
    if ws_id is None:
        return jsonify({"success": False, "error": "Integer query param 'workspace_id' is required."}), 400
    db = current_app.config.get("INDEX_DB") or IndexDB()
    ws = db.get_workspace(ws_id)
    if ws is None:
        return jsonify({"success": False, "error": "Workspace not found."}), 404
    root = Path(ws["root_path"]).resolve()
    return jsonify({"success": True, **get_git_status(root)})


@toolkit_bp.get("/git/diff")
def toolkit_git_diff():
    ws_id = request.args.get("workspace_id", type=int)
    if ws_id is None:
        return jsonify({"success": False, "error": "Integer query param 'workspace_id' is required."}), 400
    db = current_app.config.get("INDEX_DB") or IndexDB()
    ws = db.get_workspace(ws_id)
    if ws is None:
        return jsonify({"success": False, "error": "Workspace not found."}), 404
    root = Path(ws["root_path"]).resolve()
    return jsonify({"success": True, **get_git_diff(root)})
