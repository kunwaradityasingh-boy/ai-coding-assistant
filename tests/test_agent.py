from pathlib import Path

from apps.api.main import app as api_app
from src.agent.executor import AgentExecutor
from src.agent.planner import MAX_STEPS
from src.indexing.db import IndexDB
from src.indexing.indexer import RepositoryIndexer
from src.models.router import ModelRouter
from src.models.rules_provider import RulesProvider
from src.workspace.manager import WorkspaceManager


def _make_offline_router() -> ModelRouter:
    rules = RulesProvider()
    return ModelRouter(ollama=rules, gemini=rules, rules=rules)


def test_agent_proposes_diff_without_modifying_disk_then_approves_and_rolls_back(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    target = repo / "math_util.py"
    original = "def add(a, b):\n    return a + b\n"
    target.write_text(original, encoding="utf-8")

    db = IndexDB(tmp_path / "agent.db")
    ws = WorkspaceManager(db).register_workspace(str(repo))
    RepositoryIndexer(db).index_workspace(ws["id"])

    executor = AgentExecutor(db=db, router=_make_offline_router())
    proposed = "def add(a, b):\n    \"\"\"Add two numbers.\"\"\"\n    return a + b\n"

    task = executor.create_task(
        ws["id"],
        "Add docstring to add()",
        mode="offline",
        proposed_edits=[
            {"rel_path": "math_util.py", "proposed_content": proposed, "rationale": "Document function"}
        ],
    )
    assert task["status"] == "pending_approval"
    assert len(task["plan"]) <= MAX_STEPS
    assert len(task["patches"]) == 1
    assert "-def add(a, b):" not in task["patches"][0]["unified_diff"] or "+" in task["patches"][0]["unified_diff"]
    # File MUST remain unchanged before approval
    assert target.read_text(encoding="utf-8") == original

    # Approve -> creates checkpoint & applies
    patch_id = task["patches"][0]["id"]
    applied = executor.approve_patch(patch_id)
    assert applied["status"] == "applied"
    assert target.read_text(encoding="utf-8") == proposed

    # Rollback -> restores exact original bytes
    rolled = executor.rollback(applied["checkpoint_id"])
    assert rolled["status"] == "rolled_back"
    assert target.read_text(encoding="utf-8") == original


def test_agent_rejects_traversal_and_secret_paths(tmp_path: Path, monkeypatch):
    repo = tmp_path / "repo2"
    repo.mkdir()
    (repo / "ok.py").write_text("x = 1\n", encoding="utf-8")

    db = IndexDB(tmp_path / "agent_api.db")
    ws = WorkspaceManager(db).register_workspace(str(repo))

    monkeypatch.setitem(api_app.config, "INDEX_DB", db)
    monkeypatch.setitem(api_app.config, "MODEL_ROUTER", _make_offline_router())
    client = api_app.test_client()

    r_trav = client.post(
        "/api/agent/tasks",
        json={
            "workspace_id": ws["id"],
            "request": "evil edit",
            "mode": "offline",
            "proposed_edits": [{"rel_path": "../outside.py", "proposed_content": "bad"}],
        },
    )
    assert r_trav.status_code == 403

    r_env = client.post(
        "/api/agent/tasks",
        json={
            "workspace_id": ws["id"],
            "request": "read env",
            "mode": "offline",
            "proposed_edits": [{"rel_path": ".env", "proposed_content": "LEAK=1"}],
        },
    )
    assert r_env.status_code == 403


def test_agent_reject_patch_leaves_file_untouched(tmp_path: Path):
    repo = tmp_path / "repo3"
    repo.mkdir()
    f = repo / "app.py"
    f.write_text("v = 1\n", encoding="utf-8")

    db = IndexDB(tmp_path / "rej.db")
    ws = WorkspaceManager(db).register_workspace(str(repo))
    executor = AgentExecutor(db=db, router=_make_offline_router())

    task = executor.create_task(
        ws["id"],
        "bump v",
        mode="offline",
        proposed_edits=[{"rel_path": "app.py", "proposed_content": "v = 2\n"}],
    )
    res = executor.reject_patch(task["patches"][0]["id"])
    assert res["status"] == "rejected"
    assert f.read_text(encoding="utf-8") == "v = 1\n"
