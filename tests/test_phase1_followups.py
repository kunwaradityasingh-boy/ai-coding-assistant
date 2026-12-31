"""Regression tests for Phase 1 follow-up hardening items (810bb5d audit)."""
from __future__ import annotations

import os
from pathlib import Path

from apps.api import main as api_main
from src.agent.executor import AgentExecutor
from src.agent.patcher import apply_content_safely
from src.indexing.db import IndexDB
from src.indexing.indexer import RepositoryIndexer
from src.indexing.retriever import RepositoryRetriever
from src.models.router import ModelRouter
from src.workspace.manager import WorkspaceManager


def _client(tmp_path: Path):
    db = IndexDB(tmp_path / "p1f.db")
    api_main.app.config["TESTING"] = True
    api_main.app.config["RATE_LIMIT_ENABLED"] = False
    api_main.app.config["INDEX_DB"] = db
    api_main.app.config["MODEL_ROUTER"] = ModelRouter()
    return api_main.app.test_client(), db


def test_api_permission_gate_blocks_when_ceiling_low(tmp_path, monkeypatch):
    client, db = _client(tmp_path)
    monkeypatch.delenv("ASSISTANT_API_TOKEN", raising=False)
    monkeypatch.setenv("ASSISTANT_MAX_AUTO_LEVEL", "1")

    r_exec = client.post("/run", json={"code": "print(1)", "language": "python"})
    assert r_exec.status_code == 403
    assert r_exec.get_json()["required_level"] == 3

    ws_dir = tmp_path / "repo"
    ws_dir.mkdir()
    (ws_dir / "a.py").write_text("x = 1\n", encoding="utf-8")
    ws = WorkspaceManager(db).register_workspace(str(ws_dir))
    task = AgentExecutor(db=db, router=ModelRouter()).create_task(
        ws["id"],
        "edit a",
        mode="offline",
        proposed_edits=[{"rel_path": "a.py", "proposed_content": "x = 2\n"}],
    )
    patch_id = task["patches"][0]["id"]

    # Blocked without explicit confirmation header
    r_app = client.post(f"/api/agent/patches/{patch_id}/approve")
    assert r_app.status_code == 403
    assert r_app.get_json()["required_level"] == 2

    # Allowed with explicit confirmation header
    r_ok = client.post(
        f"/api/agent/patches/{patch_id}/approve",
        headers={"X-Confirm-Action": "true"},
    )
    assert r_ok.status_code == 200
    assert r_ok.get_json()["status"] == "applied"


def test_rag_retriever_redacts_inline_secrets(tmp_path):
    ws_dir = tmp_path / "sec_repo"
    ws_dir.mkdir()
    fake_tok = "ghp_" + "A" * 24
    (ws_dir / "config_sample.py").write_text(f"TOKEN = '{fake_tok}'\n", encoding="utf-8")

    db = IndexDB(tmp_path / "rag.db")
    ws = WorkspaceManager(db).register_workspace(str(ws_dir))
    RepositoryIndexer(db).index_workspace(ws["id"])

    ctx = RepositoryRetriever(db).build_context(ws["id"], "TOKEN")
    assert "ghp_" not in ctx["context"]
    assert "[REDACTED]" in ctx["context"]


def test_recover_stuck_applying_patches(tmp_path):
    ws_dir = tmp_path / "rec_repo"
    ws_dir.mkdir()
    (ws_dir / "m.py").write_text("v = 1\n", encoding="utf-8")

    db = IndexDB(tmp_path / "rec.db")
    ws = WorkspaceManager(db).register_workspace(str(ws_dir))
    ex = AgentExecutor(db=db, router=ModelRouter())
    task = ex.create_task(
        ws["id"],
        "update m",
        mode="offline",
        proposed_edits=[{"rel_path": "m.py", "proposed_content": "v = 2\n"}],
    )
    pid = task["patches"][0]["id"]
    assert ex.store.claim_patch_for_approval(pid) is True
    assert ex.store.get_patch(pid)["status"] == "applying"

    # Re-initializing AgentExecutor simulates restart recovery
    ex2 = AgentExecutor(db=db, router=ModelRouter())
    assert ex2.store.get_patch(pid)["status"] == "pending_approval"


def test_patcher_retries_transient_permission_error(tmp_path, monkeypatch):
    calls = {"n": 0}
    real_replace = os.replace

    def flaky_replace(src, dst):
        calls["n"] += 1
        if calls["n"] < 2:
            raise PermissionError("OneDrive temporary lock")
        return real_replace(src, dst)

    monkeypatch.setattr("src.agent.patcher.os.replace", flaky_replace)
    target = apply_content_safely(tmp_path, "locked.py", "ok = True\n")
    assert calls["n"] == 2
    assert target.read_text(encoding="utf-8") == "ok = True\n"
