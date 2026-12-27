from apps.api.main import app as api_app
from src.security.auth import verify_bearer_token
from src.security.redaction import redact_secrets
from src.toolkit.capabilities import detect_language_capabilities
from src.toolkit.quality import analyze_quality
from src.toolkit.security_scan import scan_security


def test_detect_language_capabilities_shape():
    caps = detect_language_capabilities()
    assert {"python", "java", "c", "cpp", "javascript", "typescript"} <= set(caps.keys())
    assert caps["python"]["installed"] is True
    for lang, info in caps.items():
        assert isinstance(info["installed"], bool)
        assert isinstance(info["notes"], str)


def test_scan_security_detects_risky_patterns():
    code = (
        "import subprocess\n"
        "eval('1+1')\n"
        "subprocess.run(['ls'], shell=True)\n"
        "# eval('comment ignored')\n"
    )
    res = scan_security(code, "python")
    categories = {f["category"] for f in res["findings"]}
    assert "code_execution" in categories
    assert "command_injection" in categories
    # Commented line should not trigger a finding
    assert not any(f["line"] == 4 for f in res["findings"])


def test_analyze_quality_detects_bare_except_and_todo():
    code = "try:\n    x = 1\nexcept:\n    pass  # TODO fix\n"
    res = analyze_quality(code, "python")
    cats = {h["category"] for h in res["hints"]}
    assert "reliability" in cats
    assert "todo" in cats


def test_toolkit_api_endpoints():
    client = api_app.test_client()

    r_caps = client.get("/api/toolkit/capabilities")
    assert r_caps.status_code == 200
    assert "python" in r_caps.get_json()["languages"]

    r_sec = client.post("/api/toolkit/security", json={"code": "eval('x')", "language": "python"})
    assert r_sec.status_code == 200
    assert r_sec.get_json()["count"] >= 1

    r_qual = client.post("/api/toolkit/quality", json={"code": "except:\n pass\n", "language": "python"})
    assert r_qual.status_code == 200

    r_exp = client.post("/api/toolkit/explain", json={"code": "x = 1", "mode": "offline"})
    assert r_exp.status_code == 200
    assert r_exp.get_json()["provider"] in ("ollama", "rules")


def test_security_redaction_and_optional_auth(monkeypatch):
    assert "[REDACTED]" in redact_secrets("key=AIzaSyMockSecretKey1234567890abcdef12345")
    assert redact_secrets("normal_error_message") == "normal_error_message"

    monkeypatch.delenv("ASSISTANT_API_TOKEN", raising=False)
    assert verify_bearer_token(None) is True

    monkeypatch.setenv("ASSISTANT_API_TOKEN", "s3cr3t-token")
    assert verify_bearer_token("Bearer s3cr3t-token") is True
    assert verify_bearer_token("Bearer wrong") is False
    assert verify_bearer_token(None) is False
