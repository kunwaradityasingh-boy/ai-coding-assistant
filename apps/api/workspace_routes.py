"""Flask Blueprint for Phase 1 Repository Intelligence endpoints."""
from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from src.indexing.db import IndexDB
from src.indexing.graph import build_dependency_graph
from src.indexing.indexer import RepositoryIndexer
from src.indexing.retriever import RepositoryRetriever
from src.security.redaction import redact_secrets
from src.workspace.manager import WorkspaceManager
from src.workspace.path_guard import PathSecurityError

workspace_bp = Blueprint("workspace", __name__, url_prefix="/api/workspaces")


def _get_db() -> IndexDB:
    db = current_app.config.get("INDEX_DB")
    if db is None:
        db = IndexDB()
        current_app.config["INDEX_DB"] = db
    return db


@workspace_bp.post("")
def register_workspace():
    data = request.get_json(silent=True) or {}
    root_path = data.get("root_path")
    name = data.get("name")
    try:
        ws = WorkspaceManager(_get_db()).register_workspace(root_path, name=name)
        return jsonify({"success": True, "workspace": ws}), 201
    except PathSecurityError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 403
    except ValueError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 400


@workspace_bp.get("")
def list_workspaces():
    items = WorkspaceManager(_get_db()).list_workspaces()
    return jsonify({"success": True, "workspaces": items})


@workspace_bp.delete("/<int:workspace_id>")
def delete_workspace(workspace_id: int):
    deleted = WorkspaceManager(_get_db()).delete_workspace(workspace_id)
    if not deleted:
        return jsonify({"success": False, "error": "Workspace not found."}), 404
    return jsonify({"success": True, "deleted": True})


@workspace_bp.get("/<int:workspace_id>/tree")
def get_workspace_tree(workspace_id: int):
    try:
        tree = WorkspaceManager(_get_db()).list_tree(workspace_id)
        return jsonify({"success": True, **tree})
    except KeyError:
        return jsonify({"success": False, "error": "Workspace not found."}), 404


@workspace_bp.get("/<int:workspace_id>/file")
def get_workspace_file(workspace_id: int):
    rel_path = request.args.get("path", "")
    try:
        data = WorkspaceManager(_get_db()).read_file(workspace_id, rel_path)
        return jsonify({"success": True, **data})
    except KeyError:
        return jsonify({"success": False, "error": "Workspace not found."}), 404
    except PathSecurityError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 403
    except FileNotFoundError:
        return jsonify({"success": False, "error": "File not found."}), 404


@workspace_bp.post("/<int:workspace_id>/index")
def index_workspace(workspace_id: int):
    try:
        stats = RepositoryIndexer(_get_db()).index_workspace(workspace_id)
        return jsonify({"success": True, "stats": stats})
    except KeyError:
        return jsonify({"success": False, "error": "Workspace not found."}), 404
    except FileNotFoundError as err:
        return jsonify({"success": False, "error": redact_secrets(str(err))}), 404


@workspace_bp.get("/<int:workspace_id>/symbols")
def get_workspace_symbols(workspace_id: int):
    db = _get_db()
    if db.get_workspace(workspace_id) is None:
        return jsonify({"success": False, "error": "Workspace not found."}), 404
    rel_path = request.args.get("path") or None
    symbols = db.list_symbols(workspace_id, rel_path=rel_path)
    return jsonify({"success": True, "symbols": symbols, "count": len(symbols)})


@workspace_bp.get("/<int:workspace_id>/graph")
def get_workspace_graph(workspace_id: int):
    db = _get_db()
    if db.get_workspace(workspace_id) is None:
        return jsonify({"success": False, "error": "Workspace not found."}), 404
    graph = build_dependency_graph(db, workspace_id)
    return jsonify({"success": True, **graph})


@workspace_bp.get("/<int:workspace_id>/search")
def search_workspace(workspace_id: int):
    db = _get_db()
    if db.get_workspace(workspace_id) is None:
        return jsonify({"success": False, "error": "Workspace not found."}), 404
    query = request.args.get("q", "").strip()
    try:
        limit = int(request.args.get("limit", "6"))
    except ValueError:
        limit = 6
    results = RepositoryRetriever(db).search(workspace_id, query, limit=limit)
    return jsonify({"success": True, "query": query, "results": results, "count": len(results)})
