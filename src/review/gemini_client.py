import os

from google import genai
from google.genai import errors

from src.review.ai_config import GEMINI_API_KEY


GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3-flash-preview")


class GeminiClient:

    def __init__(self, model: str | None = None):
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY is not configured.")

        self.model = model or os.getenv("GEMINI_MODEL", GEMINI_MODEL)
        self.client = genai.Client(api_key=GEMINI_API_KEY)

    def generate(self, prompt: str) -> str:
        try:
            model_name = getattr(self, "model", GEMINI_MODEL)
            response = self.client.models.generate_content(
                model=model_name,
                contents=prompt,
            )
            return response.text
        except errors.ServerError as error:
            raise RuntimeError(
                "Gemini service is temporarily unavailable. "
                "Please try again later."
            ) from error
        except errors.APIError as error:
            raise RuntimeError(
                "Gemini AI provider error: unable to complete generation."
            ) from error
        except Exception as error:
            raise RuntimeError(
                "Unexpected error during AI generation."
            ) from error

    def generate_structured(self, prompt: str, response_schema) -> str:
        try:
            model_name = getattr(self, "model", GEMINI_MODEL)
            response = self.client.models.generate_content(
                model=model_name,
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": response_schema,
                },
            )

            return response.text

        except errors.ServerError as error:
            raise RuntimeError(
                "Gemini service is temporarily unavailable. "
                "Please try again later."
            ) from error
        except errors.APIError as error:
            raise RuntimeError(
                "Gemini AI provider error: unable to complete code review."
            ) from error
        except Exception as error:
            raise RuntimeError(
                "Unexpected AI provider error."
            ) from error
