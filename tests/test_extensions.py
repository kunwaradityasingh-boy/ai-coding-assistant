"""Tests for post-patch test runner, JS/TS security scan rules, and token UI controls."""
from __future__ import annotations

from pathlib import Path

from apps.api import main as api_main
from src.agent.executor import AgentExecutor
from src.agent.test_runner import run_selected_tests
from src.indexing.db import IndexDB
from src.models.router import ModelRouter
from src.toolkit.security_scan import scan_security
from src.workspace.manager import WorkspaceManager


def test_run_selected_tests_safe_and_policy_blocked(tmp_path: Path, monkeypatch):
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_ok.py").write_text("def test_pass():\n    assert 1 + 1 == 2\n", encoding="utf-8")

    # Blocked when policy disables execution
    monkeypatch.setenv("EXECUTION_POLICY", "analysis_only")
    blocked = run_selected_tests(tmp_path, ["tests/test_ok.py"])
    assert blocked["success"] is False
    assert "analysis_only" in blocked["stderr"]

    # Rejects traversal outside workspace
    monkeypatch.setenv("EXECUTION_POLICY", "restricted")
    bad = run_selected_tests(tmp_path, ["../outside.py"])
    assert bad["success"] is False
    assert bad["selected_tests"] == []

    # Runs valid workspace test file
    ok = run_selected_tests(tmp_path, ["tests/test_ok.py"], timeout=20)
    assert ok["success"] is True
    assert ok["selected_tests"] == ["tests/test_ok.py"]


def test_agent_verify_endpoint(tmp_path: Path):
    ws_dir = tmp_path / "proj"
    (ws_dir / "tests").mkdir(parents=True)
    (ws_dir / "tests" / "test_agent.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (ws_dir / "src" / "agent").mkdir(parents=True)
    (ws_dir / "src" / "agent" / "planner.py").write_text("# p\n", encoding="utf-8")

    db = IndexDB(tmp_path / "verify.db")
    ws = WorkspaceManager(db).register_workspace(str(ws_dir))
    task = AgentExecutor(db=db, router=ModelRouter()).create_task(
        ws["id"],
        "tweak planner",
        mode="offline",
        proposed_edits=[{"rel_path": "src/agent/planner.py", "proposed_content": "# p2\n"}],
    )

    api_main.app.config["TESTING"] = True
    api_main.app.config["RATE_LIMIT_ENABLED"] = False
    api_main.app.config["INDEX_DB"] = db
    resp = api_main.app.test_client().post(f"/api/agent/tasks/{task['id']}/verify")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True
    assert "tests/test_agent.py" in body["selected_tests"]


def test_js_ts_security_scan_rules():
    js = (
        "el.innerHTML = userInput;\n"
        "const fn = new Function('return ' + x);\n"
        "document.write(msg);\n"
        "const el2 = <div dangerouslySetInnerHTML={{__html: s}} />;\n"
    )
    res = scan_security(js, language="javascript")
    cats = [f["category"] for f in res["findings"]]
    assert cats.count("xss_sink") >= 3
    assert "code_execution" in cats


def test_dashboard_contains_token_controls():
    html = Path("apps/dashboard/templates/index.html").read_text(encoding="utf-8")
    assert "ngApiTokenInput" in html
    assert "ngSaveTokenBtn" in html
    assert "ngClearTokenBtn" in html
