"""Flask Blueprint for Phase 3 Controlled Coding Agent endpoints."""
from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from src.agent.executor import AgentExecutor
from src.indexing.db import IndexDB
from src.models.router import ModelRouter
from src.security.redaction import redact_secrets
from src.workspace.path_guard import PathSecurityError

agent_bp = Blueprint("agent", __name__, url_prefix="/api/agent")


def _get_executor() -> AgentExecutor:
    db = current_app.config.get("INDEX_DB")
    if db is None:
        db = IndexDB()
        current_app.config["INDEX_DB"] = db
    router = current_app.config.get("MODEL_ROUTER")
    if router is None:
        router = ModelRouter()
        current_app.config["MODEL_ROUTER"] = router
    return AgentExecutor(db=db, router=router)


@agent_bp.post("/tasks")
def create_agent_task():
    data = request.get_json(silent=True) or {}
    workspace_id = data.get("workspace_id")
    request_text = data.get("request", "")
    mode = str(data.get("mode", "auto")).lower()
    proposed_edits = data.get("proposed_edits")
    if not isinstance(workspace_id, int):
        return jsonify({"success": False, "error": "Integer 'workspace_id' is required."}), 400
    try:
        task = _get_executor().create_task(
            workspace_id,
            request_text,
            mode=mode,
            proposed_edits=proposed_edits,
        )
        return jsonify({"success": True, "task": task}), 201
    except KeyError:
        return jsonify({"success": False, "error": "Workspace not found."}), 404
    except PathSecurityError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 403
    except ValueError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 400


@agent_bp.get("/tasks/<int:task_id>")
def get_agent_task(task_id: int):
    task = _get_executor().get_task(task_id)
    if task is None:
        return jsonify({"success": False, "error": "Task not found."}), 404
    return jsonify({"success": True, "task": task})


@agent_bp.get("/tasks/<int:task_id>/impact")
def get_agent_task_impact(task_id: int):
    impact = _get_executor().get_task_impact(task_id)
    if impact is None:
        return jsonify({"success": False, "error": "Task not found."}), 404
    return jsonify({"success": True, "impact": impact})


@agent_bp.post("/tasks/<int:task_id>/verify")
def verify_agent_task(task_id: int):
    try:
        res = _get_executor().verify_task(task_id)
        return jsonify({"success": res["success"], **res})
    except KeyError:
        return jsonify({"success": False, "error": "Task not found."}), 404
    except PathSecurityError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 403


@agent_bp.post("/patches/<int:patch_id>/approve")
def approve_agent_patch(patch_id: int):
    try:
        res = _get_executor().approve_patch(patch_id)
        return jsonify({"success": True, **res})
    except KeyError:
        return jsonify({"success": False, "error": "Patch not found."}), 404
    except PathSecurityError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 403
    except ValueError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 409


@agent_bp.post("/patches/<int:patch_id>/reject")
def reject_agent_patch(patch_id: int):
    try:
        res = _get_executor().reject_patch(patch_id)
        return jsonify({"success": True, **res})
    except KeyError:
        return jsonify({"success": False, "error": "Patch not found."}), 404
    except ValueError as err:
        return jsonify({"success": False, "error": str(err)}), 409


@agent_bp.post("/checkpoints/<int:checkpoint_id>/rollback")
def rollback_agent_checkpoint(checkpoint_id: int):
    try:
        res = _get_executor().rollback(checkpoint_id)
        return jsonify({"success": True, **res})
    except KeyError:
        return jsonify({"success": False, "error": "Checkpoint not found."}), 404
    except PathSecurityError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 403
    except ValueError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 409


@agent_bp.post("/tasks/<int:task_id>/rollback")
def rollback_agent_task(task_id: int):
    try:
        res = _get_executor().rollback_task(task_id)
        code = 200 if not res["conflicts"] else 409
        return jsonify({"success": not res["conflicts"], **res}), code
    except KeyError:
        return jsonify({"success": False, "error": "Task not found."}), 404
    except PathSecurityError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 403


@agent_bp.get("/workspaces/<int:workspace_id>/history")
def get_workspace_history(workspace_id: int):
    try:
        items = _get_executor().list_history(workspace_id)
        return jsonify({"success": True, "history": items, "count": len(items)})
    except KeyError:
        return jsonify({"success": False, "error": "Workspace not found."}), 404
