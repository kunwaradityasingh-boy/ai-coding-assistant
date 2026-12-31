"""Phase 2 reliability & database hardening tests."""
from __future__ import annotations

import logging
import time
from pathlib import Path

from apps.api import main as api_main
from src.agent.planner import build_bounded_plan
from src.indexing.db import SCHEMA_VERSION, IndexDB
from src.workspace.manager import WorkspaceManager


def test_db_schema_version_integrity_and_backup(tmp_path: Path):
    db_path = tmp_path / "main.db"
    db = IndexDB(db_path)

    assert db.get_schema_version() == SCHEMA_VERSION

    ok, detail = db.integrity_check()
    assert ok is True
    assert detail.lower() == "ok"

    ws_dir = tmp_path / "repo"
    ws_dir.mkdir()
    WorkspaceManager(db).register_workspace(str(ws_dir), name="demo")

    backup_path = tmp_path / "backups" / "main_backup.db"
    db.backup_to(backup_path)
    assert backup_path.exists()

    restored = IndexDB(backup_path)
    ok_b, _ = restored.integrity_check()
    assert ok_b is True
    assert len(restored.list_workspaces()) == 1
    assert restored.list_workspaces()[0]["name"] == "demo"


def test_planner_logs_redacted_warning_on_failure(caplog):
    class FailingRouter:
        def complete(self, *args, **kwargs):
            raise RuntimeError("API error with token ghp_" + "X" * 24)

    with caplog.at_level(logging.WARNING):
        plan = build_bounded_plan(
            "fix bug",
            "def f(): pass",
            ["f.py:1"],
            router=FailingRouter(),
            mode="auto",
        )

    assert len(plan) >= 1
    assert any("falling back to deterministic plan" in rec.message for rec in caplog.records)
    assert all("ghp_" not in rec.message for rec in caplog.records)


def test_ollama_health_cache_avoids_repeat_probe(monkeypatch):
    calls = {"count": 0}

    class FakeOllama:
        def is_available(self, timeout=1.0):
            calls["count"] += 1
            return False

    monkeypatch.setattr("src.review.ollama_client.OllamaClient", FakeOllama)
    api_main._ollama_health_cache["ts"] = 0.0
    api_main._ollama_health_cache["available"] = False

    assert api_main._is_ollama_available(use_cache=True) is False
    assert api_main._is_ollama_available(use_cache=True) is False
    assert calls["count"] == 1

    # Simulate cache expiry
    api_main._ollama_health_cache["ts"] = time.time() - 60.0
    assert api_main._is_ollama_available(use_cache=True) is False
    assert calls["count"] == 2
