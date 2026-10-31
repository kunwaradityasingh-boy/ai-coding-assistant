import pytest

from apps.api.main import app
from src.review.review_service import ReviewService
from src.review.review_result import ReviewResult
from src.schemas.evidence import CodeEvidence


class SpyAIReviewer:
    """Spy reviewer that records calls to prove whether it was invoked."""

    def __init__(self, source="gemini", summary="Spy Gemini Review"):
        self.called = False
        self.call_count = 0
        self.source = source
        self.summary = summary

    def review(self, code, evidence):
        self.called = True
        self.call_count += 1
        return ReviewResult(
            summary=self.summary,
            issues=[],
            positive_points=["Spy review completed."],
            source=self.source,
        )


class FailingAIReviewer:
    """AI Reviewer that simulates network drop or provider failure."""

    def __init__(self, error_message="Network connection failed"):
        self.called = False
        self.error_message = error_message

    def review(self, code, evidence):
        self.called = True
        raise RuntimeError(self.error_message)


class FakeLocalReviewer:
    """Deterministic local reviewer stub."""

    def review(self, evidence):
        return ReviewResult(
            summary="Deterministic local review",
            issues=[],
            positive_points=["Local check passed."],
            source="local",
        )


@pytest.fixture
def dummy_evidence():
    return CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result=None,
        runtime_error=None,
    )


# =========================================================================
# 1. OFFLINE MODE TESTS (AIR-GAP & ZERO CLOUD EGRESS VERIFICATION)
# =========================================================================

def test_offline_mode_never_calls_gemini_even_if_configured(dummy_evidence):
    """Prove that Offline mode strictly never calls Gemini or external AI."""
    gemini_spy = SpyAIReviewer(source="gemini", summary="Gemini Cloud")
    ollama_fake = SpyAIReviewer(source="ollama", summary="Ollama Local")

    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=gemini_spy,
        ollama_reviewer=ollama_fake,
        mode="offline",
    )

    result = service.review("x = 10", dummy_evidence)

    assert result.source == "ollama"
    assert result.summary == "Ollama Local"
    assert ollama_fake.called is True
    # CRITICAL: Gemini must never be touched in offline mode
    assert gemini_spy.called is False
    assert gemini_spy.call_count == 0


def test_offline_mode_falls_back_to_local_when_ollama_fails(dummy_evidence):
    """Offline mode falls back to local deterministic reviewer if Ollama fails."""
    gemini_spy = SpyAIReviewer(source="gemini")
    ollama_failing = FailingAIReviewer("Ollama connection refused")

    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=gemini_spy,
        ollama_reviewer=ollama_failing,
        mode="offline",
    )

    result = service.review("x = 10", dummy_evidence)

    assert result.source == "local-fallback"
    assert result.summary == "Deterministic local review"
    assert ollama_failing.called is True
    # Gemini must still never be touched
    assert gemini_spy.called is False


def test_offline_mode_without_ollama_reviewer_uses_local(dummy_evidence):
    """Offline mode without an Ollama instance directly uses local reviewer."""
    gemini_spy = SpyAIReviewer(source="gemini")

    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=gemini_spy,
        ollama_reviewer=None,
        mode="offline",
    )

    result = service.review("x = 10", dummy_evidence)

    assert result.source == "local"
    assert result.summary == "Deterministic local review"
    assert gemini_spy.called is False


# =========================================================================
# 2. ONLINE MODE TESTS (HONEST FAILURE REPORTING)
# =========================================================================

def test_online_mode_uses_gemini_when_available(dummy_evidence):
    gemini_fake = SpyAIReviewer(source="gemini", summary="Gemini Review")
    ollama_spy = SpyAIReviewer(source="ollama")

    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=gemini_fake,
        ollama_reviewer=ollama_spy,
        mode="online",
    )

    result = service.review("x = 10", dummy_evidence)

    assert result.source == "gemini"
    assert result.summary == "Gemini Review"
    assert gemini_fake.called is True
    assert ollama_spy.called is False


def test_online_mode_reports_failure_honestly_when_gemini_fails(dummy_evidence):
    failing_gemini = FailingAIReviewer("Gemini 503 Service Unavailable")

    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=failing_gemini,
        mode="online",
    )

    with pytest.raises(RuntimeError, match="Online AI review failed.*Gemini 503"):
        service.review("x = 10", dummy_evidence)


def test_online_mode_reports_failure_honestly_when_unconfigured(dummy_evidence):
    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=None,
        mode="online",
    )

    with pytest.raises(RuntimeError, match="Online mode requires a configured Gemini AI provider"):
        service.review("x = 10", dummy_evidence)


# =========================================================================
# 3. AUTO MODE TESTS (GRACEFUL MULTI-TIER FALLBACK)
# =========================================================================

def test_auto_mode_prefers_gemini_when_available(dummy_evidence):
    gemini_fake = SpyAIReviewer(source="gemini", summary="Gemini Review")
    ollama_spy = SpyAIReviewer(source="ollama", summary="Ollama Review")

    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=gemini_fake,
        ollama_reviewer=ollama_spy,
        mode="auto",
    )

    result = service.review("x = 10", dummy_evidence)

    assert result.source == "gemini"
    assert result.summary == "Gemini Review"
    assert gemini_fake.called is True
    assert ollama_spy.called is False


def test_auto_mode_falls_back_to_ollama_when_gemini_fails(dummy_evidence):
    failing_gemini = FailingAIReviewer("Gemini quota exceeded")
    ollama_fake = SpyAIReviewer(source="ollama", summary="Ollama Review")

    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=failing_gemini,
        ollama_reviewer=ollama_fake,
        mode="auto",
    )

    result = service.review("x = 10", dummy_evidence)

    assert result.source == "ollama"
    assert result.summary == "Ollama Review"
    assert failing_gemini.called is True
    assert ollama_fake.called is True


def test_auto_mode_falls_back_to_local_when_both_ai_fail(dummy_evidence):
    failing_gemini = FailingAIReviewer("Gemini down")
    failing_ollama = FailingAIReviewer("Ollama down")

    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=failing_gemini,
        ollama_reviewer=failing_ollama,
        mode="auto",
    )

    result = service.review("x = 10", dummy_evidence)

    assert result.source == "local-fallback"
    assert result.summary == "Deterministic local review"
    assert failing_gemini.called is True
    assert failing_ollama.called is True


# =========================================================================
# 4. PER-REQUEST DYNAMIC MODE OVERRIDE
# =========================================================================

def test_per_request_mode_override(dummy_evidence):
    gemini_spy = SpyAIReviewer(source="gemini")
    ollama_fake = SpyAIReviewer(source="ollama", summary="Ollama Output")

    # Service configured with default mode="online"
    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=gemini_spy,
        ollama_reviewer=ollama_fake,
        mode="online",
    )

    # Dynamic override to offline per request
    result = service.review("x = 10", dummy_evidence, mode="offline")

    assert result.source == "ollama"
    assert ollama_fake.called is True
    assert gemini_spy.called is False


# =========================================================================
# 5. API ENDPOINT INTEGRATION TESTS WITH MODE PARAMETER
# =========================================================================

def test_api_analyze_with_explicit_mode_offline(monkeypatch):
    gemini_spy = SpyAIReviewer(source="gemini")
    ollama_fake = SpyAIReviewer(source="ollama", summary="Offline Ollama")

    mock_service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=gemini_spy,
        ollama_reviewer=ollama_fake,
        mode="auto",
    )
    monkeypatch.setitem(app.config, "REVIEW_SERVICE", mock_service)
    client = app.test_client()

    response = client.post(
        "/analyze",
        json={"code": "x = 10\n", "mode": "offline"},
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["mode"] == "offline"
    assert data["review"]["source"] == "ollama"
    assert gemini_spy.called is False


def test_api_analyze_with_invalid_mode_returns_400():
    client = app.test_client()
    response = client.post(
        "/analyze",
        json={"code": "x = 10\n", "mode": "quantum"},
    )
    assert response.status_code == 400
    data = response.get_json()
    assert data["success"] is False
    assert "Unsupported mode: 'quantum'" in data["error"]


def test_api_analyze_online_failure_returns_502(monkeypatch):
    failing_gemini = FailingAIReviewer("Cloud API quota exceeded")

    mock_service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=failing_gemini,
        mode="online",
    )
    monkeypatch.setitem(app.config, "REVIEW_SERVICE", mock_service)
    client = app.test_client()

    response = client.post(
        "/analyze",
        json={"code": "x = 10\n", "mode": "online"},
    )

    assert response.status_code == 502
    data = response.get_json()
    assert data["success"] is False
    assert "Online AI review failed" in data["error"]
