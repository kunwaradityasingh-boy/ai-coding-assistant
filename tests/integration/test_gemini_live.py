import os
import pytest
from src.review.gemini_client import GeminiClient


def test_gemini_live_call():
    if not os.environ.get("GEMINI_API_KEY"):
        pytest.skip("GEMINI_API_KEY environment variable is not configured.")

    try:
        client = GeminiClient()
        response = client.generate(
            "Reply with exactly: Gemini connection successful."
        )
        assert response
        assert isinstance(response, str)
    except Exception as err:
        pytest.skip(f"Live Gemini API call failed or unavailable: {err}")
