import io
import json
import socket
import urllib.error
import pytest

from src.review.ollama_client import OllamaClient
from src.review.ollama_reviewer import OllamaReviewer
from src.schemas.evidence import CodeEvidence


class MockHttpResponse:
    def __init__(self, data: dict, status: int = 200):
        self.status = status
        self._payload = json.dumps(data).encode("utf-8")

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


def test_ollama_client_is_available_true(monkeypatch):
    mock_resp = MockHttpResponse({"models": [{"name": "qwen2.5:3b"}]})
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=2.0: mock_resp,
    )

    client = OllamaClient(base_url="http://127.0.0.1:11434")
    assert client.is_available() is True


def test_ollama_client_is_available_false(monkeypatch):
    def mock_urlopen(req, timeout=2.0):
        raise urllib.error.URLError("Connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", mock_urlopen)

    client = OllamaClient(base_url="http://127.0.0.1:11434")
    assert client.is_available() is False


def test_ollama_client_list_models(monkeypatch):
    mock_resp = MockHttpResponse(
        {"models": [{"name": "qwen2.5:3b"}, {"name": "codellama"}]}
    )
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=3.0: mock_resp,
    )

    client = OllamaClient()
    models = client.list_models()
    assert models == ["qwen2.5:3b", "codellama"]
    assert client.has_model("qwen2.5:3b") is True
    assert client.has_model("codellama") is True
    assert client.has_model("deepseek") is False


def test_ollama_client_generate_structured_success(monkeypatch):
    expected_content = '{"summary": "Clean code", "issues": [], "positive_points": ["Valid syntax"]}'
    mock_resp = MockHttpResponse(
        {
            "model": "qwen2.5:3b",
            "message": {"role": "assistant", "content": expected_content},
            "done": True,
        }
    )

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=15: mock_resp,
    )

    client = OllamaClient()
    content = client.generate_structured("Review this code")
    assert content == expected_content


def test_ollama_client_generate_structured_timeout(monkeypatch):
    def mock_urlopen(req, timeout=15):
        raise socket.timeout("timed out")

    monkeypatch.setattr(urllib.request, "urlopen", mock_urlopen)

    client = OllamaClient(timeout=5)
    with pytest.raises(TimeoutError, match="timed out"):
        client.generate_structured("Review this code")


def test_ollama_client_generate_structured_unavailable(monkeypatch):
    def mock_urlopen(req, timeout=15):
        raise urllib.error.URLError("Connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", mock_urlopen)

    client = OllamaClient()
    with pytest.raises(ConnectionError, match="Could not connect to Ollama"):
        client.generate_structured("Review this code")


def test_ollama_client_generate_structured_http_error(monkeypatch):
    def mock_urlopen(req, timeout=15):
        raise urllib.error.HTTPError(
            url="http://127.0.0.1:11434/api/chat",
            code=500,
            msg="Internal Error",
            hdrs={},
            fp=io.BytesIO(b"model failed"),
        )

    monkeypatch.setattr(urllib.request, "urlopen", mock_urlopen)

    client = OllamaClient()
    with pytest.raises(RuntimeError, match="Ollama HTTP 500"):
        client.generate_structured("Review this code")


def test_ollama_client_generate_structured_empty_response(monkeypatch):
    mock_resp = MockHttpResponse(
        {"message": {"content": ""}}
    )
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=15: mock_resp,
    )

    client = OllamaClient()
    with pytest.raises(ValueError, match="empty response"):
        client.generate_structured("Review this code")


def test_ollama_reviewer_review_success():
    class FakeOllamaClient:
        def generate_structured(self, prompt, system_prompt=None):
            return json.dumps({
                "summary": "Code looks good with minor notice.",
                "issues": [
                    {
                        "severity": "warning",
                        "category": "style",
                        "message": "Variable name could be more descriptive.",
                        "line": 1,
                        "suggestion": "Rename x to count.",
                    }
                ],
                "positive_points": ["No syntax errors found."],
            })

    reviewer = OllamaReviewer(client=FakeOllamaClient())
    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result=None,
        runtime_error=None,
    )

    result = reviewer.review("x = 10", evidence)

    assert result.source == "ollama"
    assert result.summary == "Code looks good with minor notice."
    assert len(result.issues) == 1
    assert result.issues[0].severity == "warning"
    assert result.issues[0].line == 1
    assert result.issues[0].suggestion == "Rename x to count."
    assert result.positive_points == ["No syntax errors found."]


def test_ollama_reviewer_handles_markdown_codeblocks():
    class FakeOllamaClient:
        def generate_structured(self, prompt, system_prompt=None):
            raw = json.dumps({
                "summary": "Review summary",
                "issues": [],
                "positive_points": ["Valid structure."],
            })
            return f"```json\n{raw}\n```"

    reviewer = OllamaReviewer(client=FakeOllamaClient())
    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result=None,
        runtime_error=None,
    )

    result = reviewer.review("def foo(): pass", evidence)
    assert result.source == "ollama"
    assert result.summary == "Review summary"
    assert result.positive_points == ["Valid structure."]


def test_ollama_reviewer_invalid_json_raises_value_error():
    class FakeOllamaClient:
        def generate_structured(self, prompt, system_prompt=None):
            return "This is not valid json at all."

    reviewer = OllamaReviewer(client=FakeOllamaClient())
    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result=None,
        runtime_error=None,
    )

    with pytest.raises(ValueError, match="Failed to parse response"):
        reviewer.review("x = 1", evidence)


def test_ollama_reviewer_missing_summary_raises_value_error():
    class FakeOllamaClient:
        def generate_structured(self, prompt, system_prompt=None):
            return json.dumps({"issues": [], "positive_points": []})

    reviewer = OllamaReviewer(client=FakeOllamaClient())
    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result=None,
        runtime_error=None,
    )

    with pytest.raises(ValueError, match="missing 'summary'"):
        reviewer.review("x = 1", evidence)
