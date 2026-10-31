import pytest

from src.review.review_service import ReviewService
from src.review.review_result import ReviewResult
from src.schemas.evidence import CodeEvidence


class FakeLocalReviewer:

    def review(self, evidence):
        return ReviewResult(
            summary="Local review",
            issues=[],
            positive_points=["Local check passed."],
        )


class FakeAIReviewer:

    def review(self, code, evidence):
        return ReviewResult(
            summary="AI review",
            issues=[],
            positive_points=["AI review completed."],
        )


class FailingAIReviewer:

    def review(self, code, evidence):
        raise RuntimeError("Gemini unavailable")


def test_review_service_returns_ai_result():

    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=FakeAIReviewer(),
    )

    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result=None,
        runtime_error=None,
    )

    result = service.review(
        "print('hello')",
        evidence,
    )

    assert result.summary == "AI review"
    assert result.positive_points == [
        "AI review completed."
    ]


def test_review_service_falls_back_to_local_review():

    service = ReviewService(
        local_reviewer=FakeLocalReviewer(),
        ai_reviewer=FailingAIReviewer(),
    )

    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result=None,
        runtime_error=None,
    )

    result = service.review(
        "print('hello')",
        evidence,
    )

    assert result.summary == "Local review"
    assert result.positive_points == [
        "Local check passed."
    ]


def test_review_service_initialization_without_api_key(monkeypatch):
    monkeypatch.setattr(
        "src.review.gemini_client.GEMINI_API_KEY",
        None,
    )

    service = ReviewService()

    assert service.ai_reviewer is None
    assert service.local_reviewer is not None


def test_review_service_reviews_without_api_key(monkeypatch):
    monkeypatch.setattr(
        "src.review.gemini_client.GEMINI_API_KEY",
        None,
    )

    service = ReviewService()
    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result=None,
        runtime_error=None,
    )

    result = service.review("x = 1", evidence)

    assert result.source in ("local-fallback", "ollama")
    assert result.summary
    assert len(result.positive_points) > 0


def test_review_service_raises_on_unexpected_initialization_error(monkeypatch):
    def buggy_gemini_reviewer():
        raise TypeError("Unexpected programmer error")

    monkeypatch.setattr(
        "src.review.review_service.GeminiReviewer",
        buggy_gemini_reviewer,
    )

    with pytest.raises(TypeError, match="Unexpected programmer error"):
        ReviewService()
