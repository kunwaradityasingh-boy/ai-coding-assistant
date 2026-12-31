"""Regression tests for Phase 2.5 (Security Depth), Phase 3 (Impact), and Phase 4 (Router 2.0)."""
from __future__ import annotations

from pathlib import Path

from apps.api import main as api_main
from src.agent.executor import AgentExecutor
from src.agent.impact import analyze_change_impact
from src.indexing.db import IndexDB
from src.models.base import ModelResponse, ProviderHealth
from src.models.router import ModelRouter
from src.runtime.isolation import check_execution_allowed, get_execution_policy_mode
from src.security.auth import clear_revoked_tokens, revoke_token, verify_bearer_token
from src.security.permissions import AutonomyLevel, evaluate_permission
from src.workspace.manager import WorkspaceManager


def _client(tmp_path: Path):
    db = IndexDB(tmp_path / "master.db")
    api_main.app.config["TESTING"] = True
    api_main.app.config["RATE_LIMIT_ENABLED"] = False
    api_main.app.config["INDEX_DB"] = db
    api_main.app.config["MODEL_ROUTER"] = ModelRouter()
    return api_main.app.test_client(), db


# ---------------------------------------------------------------------------
# Option A: Security headers, X-Request-ID, token revocation, permissions, policy
# ---------------------------------------------------------------------------
def test_api_security_headers_and_correlation_id(tmp_path):
    client, _ = _client(tmp_path)
    resp = client.get("/health", headers={"X-Request-ID": "req-abc-123"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "req-abc-123"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "no-referrer"
    assert "default-src 'none'" in resp.headers["Content-Security-Policy"]


def test_token_revocation(monkeypatch):
    clear_revoked_tokens()
    monkeypatch.setenv("ASSISTANT_API_TOKEN", "revokable-token")
    monkeypatch.delenv("ASSISTANT_API_TOKEN_EXPIRES_AT", raising=False)
    monkeypatch.delenv("ASSISTANT_REVOKED_TOKENS", raising=False)

    assert verify_bearer_token("Bearer revokable-token") is True
    revoke_token("revokable-token")
    assert verify_bearer_token("Bearer revokable-token") is False
    clear_revoked_tokens()

    monkeypatch.setenv("ASSISTANT_REVOKED_TOKENS", "revokable-token")
    assert verify_bearer_token("Bearer revokable-token") is False


def test_permission_engine_levels():
    d_read = evaluate_permission("workspace.read", max_auto_level=AutonomyLevel.READ_ONLY)
    assert d_read.allowed is True

    d_apply = evaluate_permission("patch.approve", max_auto_level=AutonomyLevel.PROPOSAL)
    assert d_apply.allowed is False
    assert d_apply.requires_confirmation is True

    d_apply_ok = evaluate_permission(
        "patch.approve",
        max_auto_level=AutonomyLevel.PROPOSAL,
        explicitly_approved=True,
    )
    assert d_apply_ok.allowed is True

    d_push = evaluate_permission("git.push", max_auto_level=AutonomyLevel.APPROVED_EXECUTE)
    assert d_push.allowed is False
    assert d_push.requires_confirmation is True

    d_push_ok = evaluate_permission("git.push", explicitly_approved=True)
    assert d_push_ok.allowed is True


def test_execution_policy_modes(monkeypatch):
    monkeypatch.setenv("EXECUTION_POLICY", "analysis_only")
    assert get_execution_policy_mode() == "analysis_only"
    allowed, reason = check_execution_allowed()
    assert allowed is False
    assert "analysis_only" in (reason or "")

    monkeypatch.setenv("EXECUTION_POLICY", "bogus_mode")
    assert get_execution_policy_mode() == "analysis_only"

    monkeypatch.setenv("EXECUTION_POLICY", "restricted")
    monkeypatch.delenv("REQUIRE_STRICT_SANDBOX", raising=False)
    allowed, _ = check_execution_allowed()
    assert allowed is True


# ---------------------------------------------------------------------------
# Option B: Agent 2.0 Change Impact Analysis & API endpoint
# ---------------------------------------------------------------------------
def test_change_impact_risk_classification():
    low = analyze_change_impact(["README.md"])
    assert low["risk"] == "LOW"

    med = analyze_change_impact(["src/agent/planner.py"])
    assert med["risk"] == "MEDIUM"
    assert "agent_workflow" in med["impact_areas"]

    high = analyze_change_impact(
        ["src/security/auth.py", "apps/api/main.py"],
        dependency_edges=[{"src_file": "apps/api/agent_routes.py", "target": "auth.py"}],
    )
    assert high["risk"] == "HIGH"
    assert "apps/api/agent_routes.py" in high["reverse_dependents"]
    assert "tests/test_security_phase1.py" in high["tests_required"]


def test_agent_task_impact_endpoint(tmp_path):
    client, db = _client(tmp_path)
    ws_dir = tmp_path / "proj"
    ws_dir.mkdir()
    (ws_dir / "src" / "security").mkdir(parents=True)
    (ws_dir / "src" / "security" / "auth.py").write_text("# auth\n", encoding="utf-8")

    ws = WorkspaceManager(db).register_workspace(str(ws_dir))
    task = AgentExecutor(db=db, router=ModelRouter()).create_task(
        ws["id"],
        "harden auth",
        mode="offline",
        proposed_edits=[{"rel_path": "src/security/auth.py", "proposed_content": "# auth v2\n"}],
    )

    resp = client.get(f"/api/agent/tasks/{task['id']}/impact")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True
    assert body["impact"]["risk"] in ("MEDIUM", "HIGH")
    assert "src/security/auth.py" in body["impact"]["affected_files"]


# ---------------------------------------------------------------------------
# Option C: Model Router 2.0 retries & circuit breaker
# ---------------------------------------------------------------------------
def test_model_router_circuit_breaker_opens_and_falls_back():
    calls = {"ollama": 0}

    class FailingOllama:
        name = "ollama"

        def health(self):
            return ProviderHealth(provider="ollama", available=True, model="local")

        def complete(self, prompt, **kwargs):
            calls["ollama"] += 1
            raise RuntimeError("down")

        def complete_json(self, prompt, **kwargs):
            return self.complete(prompt, **kwargs)

    class OkRules:
        name = "rules"

        def health(self):
            return ProviderHealth(provider="rules", available=True, model="deterministic")

        def complete(self, prompt, **kwargs):
            return ModelResponse(provider="rules", model="deterministic", text="ok")

        def complete_json(self, prompt, **kwargs):
            return self.complete(prompt, **kwargs)

    router = ModelRouter(
        ollama=FailingOllama(),
        rules=OkRules(),
        max_retries=1,
        circuit_threshold=2,
        circuit_cooldown_seconds=60.0,
    )

    r1 = router.complete("hello", mode="offline")
    assert r1.provider == "rules"
    assert r1.used_fallback is True
    assert calls["ollama"] == 2  # initial + 1 retry -> opens breaker
    assert router.breaker.state("ollama") == "open"

    r2 = router.complete("hello again", mode="offline")
    assert r2.provider == "rules"
    assert calls["ollama"] == 2  # skipped while open
