import importlib

import src.review.ai_config as ai_config


def test_gemini_api_key_configuration_exists(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-hermetic-key")
    reloaded = importlib.reload(ai_config)
    assert reloaded.GEMINI_API_KEY == "test-hermetic-key"
