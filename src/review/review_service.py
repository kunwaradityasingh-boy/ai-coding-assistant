import logging
from typing import Optional

from src.review.ai_config import AI_MODE, VALID_AI_MODES
from src.review.gemini_reviewer import GeminiReviewer
from src.review.local_reviewer import LocalReviewer
from src.review.ollama_reviewer import OllamaReviewer
from src.review.review_result import ReviewResult
from src.schemas.evidence import CodeEvidence

logger = logging.getLogger(__name__)


_SENTINEL = object()


class ReviewService:

    def __init__(
        self,
        local_reviewer=None,
        ai_reviewer=_SENTINEL,
        ollama_reviewer=_SENTINEL,
        mode: Optional[str] = None,
    ):
        self.local_reviewer = local_reviewer or LocalReviewer()
        self.mode = (mode or AI_MODE or "auto").lower()

        if ai_reviewer is not _SENTINEL:
            self.ai_reviewer = ai_reviewer
        else:
            try:
                self.ai_reviewer = GeminiReviewer()
            except ValueError:
                self.ai_reviewer = None

        if ollama_reviewer is not _SENTINEL:
            self.ollama_reviewer = ollama_reviewer
        elif ai_reviewer is not _SENTINEL and not mode:
            # If caller explicitly supplied custom ai_reviewer and no mode was set,
            # do not auto-wire default Ollama to preserve legacy mock/fake test injection.
            self.ollama_reviewer = None
        else:
            try:
                self.ollama_reviewer = OllamaReviewer()
            except Exception:
                self.ollama_reviewer = None

    def review(
        self,
        code: str,
        evidence: CodeEvidence,
        mode: Optional[str] = None,
    ) -> ReviewResult:
        effective_mode = (mode or self.mode or "auto").lower()
        if effective_mode not in VALID_AI_MODES:
            effective_mode = "auto"

        # ---------------------------------------------------------
        # 1. OFFLINE MODE:
        # Strictly NEVER calls Gemini / external cloud services.
        # Uses local Ollama; if unavailable, falls back to LocalReviewer.
        # ---------------------------------------------------------
        if effective_mode == "offline":
            if self.ollama_reviewer is not None:
                try:
                    return self.ollama_reviewer.review(code, evidence)
                except Exception as err:
                    logger.warning(
                        "Ollama offline review failed, falling back to local rules: %s",
                        err,
                    )
                    local_result = self.local_reviewer.review(evidence)
                    local_result.source = "local-fallback"
                    return local_result

            local_result = self.local_reviewer.review(evidence)
            local_result.source = "local"
            return local_result

        # ---------------------------------------------------------
        # 2. ONLINE MODE:
        # Strictly uses configured Gemini cloud provider.
        # Reports failures honestly without silent fallback.
        # ---------------------------------------------------------
        if effective_mode == "online":
            if self.ai_reviewer is None:
                raise RuntimeError(
                    "Online mode requires a configured Gemini AI provider "
                    "(GEMINI_API_KEY is missing or invalid)."
                )

            try:
                return self.ai_reviewer.review(code, evidence)
            except Exception as err:
                raise RuntimeError(f"Online AI review failed: {err}") from err

        # ---------------------------------------------------------
        # 3. AUTO MODE (Default):
        # Graceful fallback hierarchy:
        # Step 1: Cloud Gemini -> Step 2: Local Ollama -> Step 3: LocalReviewer
        # ---------------------------------------------------------
        # Step 1: Try Gemini
        if self.ai_reviewer is not None:
            try:
                return self.ai_reviewer.review(code, evidence)
            except Exception as err:
                logger.info(
                    "Cloud AI review failed in auto mode, falling back to local AI: %s",
                    err,
                )

        # Step 2: Try Local Ollama
        if self.ollama_reviewer is not None:
            try:
                return self.ollama_reviewer.review(code, evidence)
            except Exception as err:
                logger.info(
                    "Local Ollama review failed in auto mode, falling back to deterministic rules: %s",
                    err,
                )

        # Step 3: Local Deterministic Rule Engine
        local_result = self.local_reviewer.review(evidence)
        local_result.source = "local-fallback"
        return local_result
