"""Phase 1 critical security hardening regression tests (SEC-01 to SEC-11)."""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from apps.api import main as api_main
from src.agent.executor import AgentExecutor
from src.agent.patcher import MAX_PATCH_CONTENT_BYTES, apply_content_safely
from src.indexing.db import IndexDB
from src.models.router import ModelRouter
from src.runtime.java_runner import run_java_code
from src.runtime.python_runner import run_python_code
from src.security.auth import is_loopback_host, verify_bearer_token
from src.security.redaction import redact_secrets
from src.workspace.manager import WorkspaceManager
from src.workspace.path_guard import PathSecurityError, resolve_safe_path


def _make_app_client(tmp_path: Path, *, testing: bool = True, rate_limit: bool = False):
    db = IndexDB(tmp_path / "phase1.db")
    api_main.app.config["TESTING"] = testing
    api_main.app.config["RATE_LIMIT_ENABLED"] = rate_limit
    api_main.app.config["INDEX_DB"] = db
    api_main.app.config["MODEL_ROUTER"] = ModelRouter()
    return api_main.app.test_client(), db


# ---------------------------------------------------------------------------
# SEC-01: Authentication, token expiry, and workspace authorization
# ---------------------------------------------------------------------------
def test_api_auth_required_when_token_set(tmp_path, monkeypatch):
    client, _ = _make_app_client(tmp_path)
    monkeypatch.setenv("ASSISTANT_API_TOKEN", "top-secret-token")
    monkeypatch.delenv("ASSISTANT_API_TOKEN_EXPIRES_AT", raising=False)
    monkeypatch.delenv("ASSISTANT_ALLOWED_WORKSPACES", raising=False)

    # Health remains public
    assert client.get("/health").status_code == 200

    # Protected routes fail closed without/with wrong token
    assert client.get("/api/workspaces").status_code == 401
    assert client.get("/api/workspaces", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.post("/api/models/complete", json={"prompt": "hi"}).status_code == 401

    # Valid token succeeds
    ok = client.get("/api/workspaces", headers={"Authorization": "Bearer top-secret-token"})
    assert ok.status_code == 200


def test_expired_token_rejected(monkeypatch):
    monkeypatch.setenv("ASSISTANT_API_TOKEN", "valid-secret")
    monkeypatch.setenv("ASSISTANT_API_TOKEN_EXPIRES_AT", str(time.time() - 10))
    assert verify_bearer_token("Bearer valid-secret") is False

    monkeypatch.setenv("ASSISTANT_API_TOKEN_EXPIRES_AT", str(time.time() + 300))
    assert verify_bearer_token("Bearer valid-secret") is True

    monkeypatch.setenv("ASSISTANT_API_TOKEN_EXPIRES_AT", "not-a-timestamp")
    assert verify_bearer_token("Bearer valid-secret") is False


def test_workspace_authorization_enforced(tmp_path, monkeypatch):
    client, db = _make_app_client(tmp_path)
    ws_dir = tmp_path / "proj"
    ws_dir.mkdir()
    ws = WorkspaceManager(db).register_workspace(str(ws_dir))

    monkeypatch.setenv("ASSISTANT_API_TOKEN", "ws-token")
    monkeypatch.setenv("ASSISTANT_ALLOWED_WORKSPACES", "999")
    headers = {"Authorization": "Bearer ws-token"}

    resp = client.get(f"/api/workspaces/{ws['id']}/tree", headers=headers)
    assert resp.status_code == 403

    monkeypatch.setenv("ASSISTANT_ALLOWED_WORKSPACES", str(ws["id"]))
    resp_ok = client.get(f"/api/workspaces/{ws['id']}/tree", headers=headers)
    assert resp_ok.status_code == 200


def test_loopback_detection():
    assert is_loopback_host("127.0.0.1") is True
    assert is_loopback_host("::1") is True
    assert is_loopback_host("localhost") is True
    assert is_loopback_host("10.0.0.5") is False
    assert is_loopback_host("8.8.8.8") is False


# ---------------------------------------------------------------------------
# SEC-02: Stale patch detection, duplicate approval, and multi-patch status
# ---------------------------------------------------------------------------
def test_stale_patch_rejected(tmp_path):
    ws_dir = tmp_path / "repo"
    ws_dir.mkdir()
    target = ws_dir / "app.py"
    target.write_text("x = 1\n", encoding="utf-8")

    db = IndexDB(tmp_path / "agent.db")
    ws = WorkspaceManager(db).register_workspace(str(ws_dir))
    executor = AgentExecutor(db=db, router=ModelRouter())

    task = executor.create_task(
        ws["id"],
        "update x",
        mode="offline",
        proposed_edits=[{"rel_path": "app.py", "proposed_content": "x = 2\n"}],
    )
    patch_id = task["patches"][0]["id"]

    # Simulate concurrent/manual modification after proposal
    target.write_text("x = 999\n", encoding="utf-8")

    with pytest.raises(ValueError, match="stale"):
        executor.approve_patch(patch_id)

    # Original newer content must NOT be overwritten
    assert target.read_text(encoding="utf-8") == "x = 999\n"
    assert executor.store.get_patch(patch_id)["status"] == "stale"


def test_duplicate_patch_approval_rejected(tmp_path):
    ws_dir = tmp_path / "repo2"
    ws_dir.mkdir()
    (ws_dir / "a.py").write_text("a = 1\n", encoding="utf-8")

    db = IndexDB(tmp_path / "agent2.db")
    ws = WorkspaceManager(db).register_workspace(str(ws_dir))
    executor = AgentExecutor(db=db, router=ModelRouter())

    task = executor.create_task(
        ws["id"],
        "update a",
        mode="offline",
        proposed_edits=[{"rel_path": "a.py", "proposed_content": "a = 2\n"}],
    )
    patch_id = task["patches"][0]["id"]

    res = executor.approve_patch(patch_id)
    assert res["status"] == "applied"
    assert "post_sha256" in res

    with pytest.raises(ValueError, match="not pending_approval"):
        executor.approve_patch(patch_id)


def test_multi_patch_task_status_partial(tmp_path):
    ws_dir = tmp_path / "repo_multi"
    ws_dir.mkdir()
    (ws_dir / "a.py").write_text("a = 1\n", encoding="utf-8")
    (ws_dir / "b.py").write_text("b = 1\n", encoding="utf-8")

    db = IndexDB(tmp_path / "agent_multi.db")
    ws = WorkspaceManager(db).register_workspace(str(ws_dir))
    executor = AgentExecutor(db=db, router=ModelRouter())

    task = executor.create_task(
        ws["id"],
        "update both",
        mode="offline",
        proposed_edits=[
            {"rel_path": "a.py", "proposed_content": "a = 2\n"},
            {"rel_path": "b.py", "proposed_content": "b = 2\n"},
        ],
    )
    p1, p2 = task["patches"][0]["id"], task["patches"][1]["id"]
    executor.approve_patch(p1)
    assert executor.get_task(task["id"])["status"] == "partially_applied"

    executor.approve_patch(p2)
    assert executor.get_task(task["id"])["status"] == "applied"


# ---------------------------------------------------------------------------
# SEC-03: Rollback conflict detection
# ---------------------------------------------------------------------------
def test_rollback_conflict_rejected(tmp_path):
    ws_dir = tmp_path / "repo_rb"
    ws_dir.mkdir()
    target = ws_dir / "f.py"
    target.write_text("v = 1\n", encoding="utf-8")

    db = IndexDB(tmp_path / "rb.db")
    ws = WorkspaceManager(db).register_workspace(str(ws_dir))
    executor = AgentExecutor(db=db, router=ModelRouter())

    task = executor.create_task(
        ws["id"],
        "change v",
        mode="offline",
        proposed_edits=[{"rel_path": "f.py", "proposed_content": "v = 2\n"}],
    )
    applied = executor.approve_patch(task["patches"][0]["id"])

    # Manual edit after apply
    target.write_text("v = 42\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Rollback conflict"):
        executor.rollback(applied["checkpoint_id"])

    # Manual edit must be preserved
    assert target.read_text(encoding="utf-8") == "v = 42\n"


# ---------------------------------------------------------------------------
# SEC-04 & SEC-11: Isolation fail-closed & honest /health
# ---------------------------------------------------------------------------
def test_strict_sandbox_fails_closed(monkeypatch):
    monkeypatch.setenv("REQUIRE_STRICT_SANDBOX", "true")

    py_res = run_python_code("print('should not run')")
    assert py_res["success"] is False
    assert py_res["infrastructure_error"] is True
    assert "REQUIRE_STRICT_SANDBOX" in py_res["stderr"]

    java_res = run_java_code("public class Main { public static void main(String[] a){} }")
    assert java_res["success"] is False
    assert java_res["infrastructure_error"] is True
    assert "REQUIRE_STRICT_SANDBOX" in java_res["stderr"]


def test_health_reports_honest_sandbox_status(tmp_path):
    client, _ = _make_app_client(tmp_path)
    data = client.get("/health").get_json()
    assert data["execution_runtime"]["sandboxed"] is False
    assert data["docker_sandbox"]["sandboxed"] is False
    assert data["docker_sandbox"]["available"] is False


# ---------------------------------------------------------------------------
# SEC-05 & SEC-06: Workspace allowlist, system dir block, .git & reserved names
# ---------------------------------------------------------------------------
def test_path_guard_blocks_git_and_windows_reserved(tmp_path):
    with pytest.raises(PathSecurityError):
        resolve_safe_path(tmp_path, ".git/config")
    with pytest.raises(PathSecurityError):
        resolve_safe_path(tmp_path, ".git/hooks/pre-commit")
    with pytest.raises(PathSecurityError):
        resolve_safe_path(tmp_path, "CON")
    with pytest.raises(PathSecurityError):
        resolve_safe_path(tmp_path, "subdir/NUL.txt")


def test_workspace_allowlist_and_root_rejection(tmp_path, monkeypatch):
    db = IndexDB(tmp_path / "ws.db")
    mgr = WorkspaceManager(db)

    allowed_parent = tmp_path / "allowed"
    allowed_parent.mkdir()
    ok_ws = allowed_parent / "project"
    ok_ws.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    monkeypatch.setenv("ALLOWED_WORKSPACE_ROOTS", str(allowed_parent))
    assert mgr.register_workspace(str(ok_ws))["root_path"] == str(ok_ws.resolve())

    with pytest.raises(PathSecurityError):
        mgr.register_workspace(str(outside))

    # Reject filesystem root
    fs_root = Path(tmp_path.anchor)
    with pytest.raises(PathSecurityError):
        mgr.register_workspace(str(fs_root))


# ---------------------------------------------------------------------------
# SEC-07, SEC-08, SEC-09, SEC-10: Rate limit, redaction, atomic size limit, git workspace_id
# ---------------------------------------------------------------------------
def test_api_rate_limiting_applies_to_blueprints(tmp_path, monkeypatch):
    monkeypatch.delenv("ASSISTANT_API_TOKEN", raising=False)
    monkeypatch.delenv("REQUIRE_AUTH", raising=False)
    api_main._rate_limit_store.clear()

    client, _ = _make_app_client(tmp_path, testing=False, rate_limit=True)
    api_main.app.config["AI_RATE_LIMIT_PER_MINUTE"] = 1

    try:
        r1 = client.post("/api/models/complete", json={"prompt": "hi", "mode": "offline"})
        assert r1.status_code in (200, 502)
        r2 = client.post("/api/models/complete", json={"prompt": "hi", "mode": "offline"})
        assert r2.status_code == 429
    finally:
        api_main.app.config["TESTING"] = True
        api_main.app.config["RATE_LIMIT_ENABLED"] = False
        api_main._rate_limit_store.clear()


def test_secret_redaction_covers_ghp_and_sk():
    sample = "err ghp_" + "A" * 24 + " sk-" + "B" * 24 + " AIzaSy" + "C" * 24
    cleaned = redact_secrets(sample)
    assert "ghp_" not in cleaned
    assert "sk-" not in cleaned
    assert "AIzaSy" not in cleaned
    assert cleaned.count("[REDACTED]") == 3


def test_patch_size_limit_enforced(tmp_path):
    oversized = "a" * (MAX_PATCH_CONTENT_BYTES + 1)
    with pytest.raises(ValueError, match="maximum allowed size"):
        apply_content_safely(tmp_path, "big.py", oversized)


def test_git_endpoints_require_workspace_id(tmp_path):
    client, _ = _make_app_client(tmp_path)
    assert client.get("/api/toolkit/git/status").status_code == 400
    assert client.get("/api/toolkit/git/diff").status_code == 400
