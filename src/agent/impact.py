"""Deterministic change impact analysis and risk classification for Agent 2.0."""
from __future__ import annotations

from typing import Any

_HIGH_RISK_PREFIXES = (
    "src/security/",
    "src/runtime/",
    "src/workspace/",
    "apps/api/main.py",
    ".github/workflows/",
)

_DB_PREFIXES = (
    "src/indexing/db.py",
    "src/agent/store.py",
)

_API_PREFIXES = ("apps/api/",)
_UI_PREFIXES = ("apps/dashboard/",)


def analyze_change_impact(
    rel_paths: list[str],
    *,
    dependency_edges: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute affected modules, impact areas, risk level, and recommended tests."""
    normalized = sorted({p.replace("\\", "/").lstrip("/") for p in rel_paths if p})
    areas: list[str] = []
    required_tests: list[str] = []
    risk_score = 0

    for path in normalized:
        low = path.lower()
        if any(low.startswith(pref) for pref in _HIGH_RISK_PREFIXES):
            areas.append("security_or_runtime")
            required_tests.extend(["tests/test_security_phase1.py", "tests/test_security_resilience.py"])
            risk_score += 3
        if any(low.startswith(pref) for pref in _DB_PREFIXES):
            areas.append("database_schema")
            required_tests.extend(["tests/test_indexing.py", "tests/test_reliability_phase2.py"])
            risk_score += 2
        if any(low.startswith(pref) for pref in _API_PREFIXES):
            areas.append("api_surface")
            required_tests.append("tests/test_api.py")
            risk_score += 2
        if any(low.startswith(pref) for pref in _UI_PREFIXES):
            areas.append("dashboard_ui")
            required_tests.append("tests/test_dashboard_ui.py")
            risk_score += 1
        if low.startswith("src/agent/"):
            areas.append("agent_workflow")
            required_tests.append("tests/test_agent.py")
            risk_score += 2

    if len(normalized) > 3:
        risk_score += 1

    # Find reverse dependents from index graph edges if available
    reverse_dependents: set[str] = set()
    if dependency_edges:
        target_set = set(normalized)
        for edge in dependency_edges:
            src = str(edge.get("src_file", "")).replace("\\", "/")
            tgt = str(edge.get("target", "")).replace("\\", "/")
            if any(t.endswith(tgt) or tgt in t for t in target_set) and src not in target_set:
                reverse_dependents.add(src)
        if reverse_dependents:
            risk_score += 1

    if risk_score >= 4:
        risk = "HIGH"
    elif risk_score >= 2:
        risk = "MEDIUM"
    else:
        risk = "LOW"

    return {
        "affected_files": normalized,
        "reverse_dependents": sorted(reverse_dependents),
        "impact_areas": sorted(set(areas)) or ["general_code"],
        "risk": risk,
        "risk_score": risk_score,
        "tests_required": sorted(set(required_tests)) or ["pytest -q"],
    }
