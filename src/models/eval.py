"""Repeatable lightweight evaluation harness for ModelRouter providers."""
from __future__ import annotations

import time
from typing import Any

from src.models.router import ModelRouter

DEFAULT_BENCHMARK_PROMPTS: tuple[dict[str, str], ...] = (
    {"id": "explain_div_zero", "prompt": "Explain why 1/0 raises ZeroDivisionError in Python."},
    {"id": "java_null", "prompt": "What causes NullPointerException in Java?"},
    {"id": "refactor_hint", "prompt": "Suggest one safe refactoring for a 120-line function."},
)


def evaluate_router(
    router: ModelRouter | None = None,
    *,
    mode: str = "offline",
    prompts: tuple[dict[str, str], ...] = DEFAULT_BENCHMARK_PROMPTS,
) -> dict[str, Any]:
    """Run a deterministic benchmark suite and measure latency/fallback metrics."""
    active_router = router or ModelRouter()
    results: list[dict[str, Any]] = []
    passed = 0
    fallbacks = 0
    total_ms = 0.0

    for item in prompts:
        t0 = time.perf_counter()
        try:
            res = active_router.complete(item["prompt"], mode=mode)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            total_ms += elapsed_ms
            ok = bool(res.text and res.text.strip())
            if ok:
                passed += 1
            if res.used_fallback:
                fallbacks += 1
            results.append(
                {
                    "id": item["id"],
                    "ok": ok,
                    "provider": res.provider,
                    "model": res.model,
                    "used_fallback": res.used_fallback,
                    "latency_ms": round(elapsed_ms, 2),
                }
            )
        except Exception as err:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            total_ms += elapsed_ms
            results.append(
                {
                    "id": item["id"],
                    "ok": False,
                    "error": str(err)[:160],
                    "latency_ms": round(elapsed_ms, 2),
                }
            )

    total = len(prompts)
    return {
        "mode": mode,
        "total": total,
        "passed": passed,
        "pass_rate": round(passed / total, 3) if total else 0.0,
        "fallback_count": fallbacks,
        "avg_latency_ms": round(total_ms / total, 2) if total else 0.0,
        "results": results,
    }
