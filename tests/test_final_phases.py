"""Tests for final phases: Windows Job Object, task rollback, router eval, and AST security scan."""
from __future__ import annotations

import os
from pathlib import Path

from apps.api import main as api_main
from src.agent.executor import AgentExecutor
from src.indexing.db import IndexDB
from src.models.eval import evaluate_router
from src.models.router import ModelRouter
from src.runtime.isolation import get_isolation_policy
from src.runtime.windows_job import (
    close_job_object,
    create_limited_job_object,
    is_windows_job_object_available,
)
from src.toolkit.security_scan import scan_security
from src.workspace.manager import WorkspaceManager


def test_windows_job_object_lifecycle():
    policy = get_isolation_policy()
    assert policy.os_sandbox_enforced is False
    assert policy.job_object_available == is_windows_job_object_available()

    if os.name == "nt":
        handle = create_limited_job_object(max_memory_mb=128, max_processes=2)
        assert handle is not None
        close_job_object(handle)


def test_grouped_task_rollback_and_conflict(tmp_path: Path):
    ws_dir = tmp_path / "grp"
    ws_dir.mkdir()
    f1 = ws_dir / "a.py"
    f2 = ws_dir / "b.py"
    f1.write_text("a = 1\n", encoding="utf-8")
    f2.write_text("b = 1\n", encoding="utf-8")

    db = IndexDB(tmp_path / "grp.db")
    ws = WorkspaceManager(db).register_workspace(str(ws_dir))
    ex = AgentExecutor(db=db, router=ModelRouter())

    task = ex.create_task(
        ws["id"],
        "update both",
        mode="offline",
        proposed_edits=[
            {"rel_path": "a.py", "proposed_content": "a = 2\n"},
            {"rel_path": "b.py", "proposed_content": "b = 2\n"},
        ],
    )
    for p in task["patches"]:
        ex.approve_patch(p["id"])

    api_main.app.config["TESTING"] = True
    api_main.app.config["RATE_LIMIT_ENABLED"] = False
    api_main.app.config["INDEX_DB"] = db
    client = api_main.app.test_client()

    resp = client.post(f"/api/agent/tasks/{task['id']}/rollback")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["status"] == "rolled_back"
    assert len(body["rolled_back"]) == 2
    assert f1.read_text(encoding="utf-8") == "a = 1\n"
    assert f2.read_text(encoding="utf-8") == "b = 1\n"


def test_model_router_eval_harness():
    report = evaluate_router(
        ModelRouter(),
        mode="offline",
        prompts=({"id": "p1", "prompt": "Explain division by zero."},),
    )
    assert report["total"] == 1
    assert report["passed"] == 1
    assert report["pass_rate"] == 1.0
    assert report["avg_latency_ms"] >= 0.0


def test_ast_security_scanner_multiline_and_safe_yaml():
    code = (
        "import subprocess, pickle, yaml\n"
        "subprocess.run(\n"
        "    'echo hi',\n"
        "    shell=True,\n"
        ")\n"
        "data = yaml.load('a: 1', Loader=yaml.SafeLoader)\n"
        "bad = yaml.load('a: 1')\n"
        "obj = pickle.loads(b'')\n"
    )
    res = scan_security(code, language="python")
    categories = [f["category"] for f in res["findings"]]
    assert "command_injection" in categories
    assert "unsafe_deserialization" in categories
    assert categories.count("unsafe_yaml") == 1  # SafeLoader NOT flagged
