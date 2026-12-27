import pytest

from apps.api.main import app as api_app
from src.models.base import ModelProvider, ModelResponse, ProviderHealth
from src.models.router import ModelRouter, apply_context_budget


class FakeProvider(ModelProvider):
    def __init__(self, name: str, *, available: bool = True, fail: bool = False):
        self.name = name
        self.available = available
        self.fail = fail
        self.calls = 0

    def health(self) -> ProviderHealth:
        return ProviderHealth(provider=self.name, available=self.available, model=f"{self.name}-m")

    def complete(self, prompt: str, *, system_prompt=None, model=None) -> ModelResponse:
        self.calls += 1
        if self.fail:
            raise RuntimeError(f"{self.name} error")
        return ModelResponse(provider=self.name, model=model or f"{self.name}-m", text=f"from-{self.name}")

    def complete_json(self, prompt: str, *, system_prompt=None, schema=None, model=None) -> ModelResponse:
        self.calls += 1
        if self.fail:
            raise RuntimeError(f"{self.name} json error")
        return ModelResponse(
            provider=self.name,
            model=model or f"{self.name}-m",
            text='{"ok": true}',
            data={"ok": True},
        )


def test_apply_context_budget_truncates():
    short, t1 = apply_context_budget("abc", max_chars=10)
    assert short == "abc" and t1 is False

    long, t2 = apply_context_budget("x" * 50, max_chars=10)
    assert t2 is True
    assert "truncated" in long


def test_offline_mode_never_calls_gemini():
    ollama = FakeProvider("ollama", fail=True)
    gemini = FakeProvider("gemini", fail=False)
    rules = FakeProvider("rules", fail=False)
    router = ModelRouter(ollama=ollama, gemini=gemini, rules=rules)

    res = router.complete("hello", mode="offline")
    assert res.provider == "rules"
    assert res.used_fallback is True
    assert gemini.calls == 0


def test_auto_mode_local_first_fallback_chain(monkeypatch):
    monkeypatch.setenv("MODEL_PRIORITY", "local-first")
    ollama = FakeProvider("ollama", fail=True)
    gemini = FakeProvider("gemini", fail=False)
    rules = FakeProvider("rules", fail=False)
    router = ModelRouter(ollama=ollama, gemini=gemini, rules=rules)

    res = router.complete("hello", mode="auto")
    assert res.provider == "gemini"
    assert res.used_fallback is True
    assert ollama.calls == 1 and gemini.calls == 1


def test_online_mode_raises_honestly_on_failure():
    gemini = FakeProvider("gemini", fail=True)
    router = ModelRouter(ollama=FakeProvider("ollama"), gemini=gemini, rules=FakeProvider("rules"))

    with pytest.raises(RuntimeError, match="No model provider succeeded"):
        router.complete("hello", mode="online")


def test_models_api_endpoints(monkeypatch):
    router = ModelRouter(
        ollama=FakeProvider("ollama", available=False, fail=True),
        gemini=FakeProvider("gemini", available=False, fail=True),
        rules=FakeProvider("rules", available=True, fail=False),
    )
    monkeypatch.setitem(api_app.config, "MODEL_ROUTER", router)
    client = api_app.test_client()

    r_status = client.get("/api/models/status")
    assert r_status.status_code == 200
    assert len(r_status.get_json()["providers"]) == 3

    r_list = client.get("/api/models/list")
    assert r_list.status_code == 200
    assert len(r_list.get_json()["models"]) == 3

    r_comp = client.post("/api/models/complete", json={"prompt": "explain this", "mode": "offline"})
    assert r_comp.status_code == 200
    assert r_comp.get_json()["provider"] == "rules"
    assert r_comp.get_json()["used_fallback"] is True

    r_bad = client.post("/api/models/complete", json={"prompt": ""})
    assert r_bad.status_code == 400
