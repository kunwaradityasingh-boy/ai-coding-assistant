"""Centralized Level 0-4 Autonomy & Permission Manager."""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Any


class AutonomyLevel(IntEnum):
    READ_ONLY = 0          # Read, search, analyze, explain
    PROPOSAL = 1           # Propose diffs, commands, plans
    APPROVED_MODIFY = 2    # Apply approved patches/files
    APPROVED_EXECUTE = 3   # Execute code, run tests/builds
    EXTERNAL_DESTRUCTIVE = 4  # Install deps, git commit/push, delete data


ACTION_LEVELS: dict[str, AutonomyLevel] = {
    "workspace.read": AutonomyLevel.READ_ONLY,
    "project.read": AutonomyLevel.READ_ONLY,
    "code.analyze": AutonomyLevel.READ_ONLY,
    "model.use": AutonomyLevel.READ_ONLY,
    "patch.propose": AutonomyLevel.PROPOSAL,
    "plan.create": AutonomyLevel.PROPOSAL,
    "patch.approve": AutonomyLevel.APPROVED_MODIFY,
    "workspace.write": AutonomyLevel.APPROVED_MODIFY,
    "project.write": AutonomyLevel.APPROVED_MODIFY,
    "code.execute": AutonomyLevel.APPROVED_EXECUTE,
    "tests.execute": AutonomyLevel.APPROVED_EXECUTE,
    "git.commit": AutonomyLevel.EXTERNAL_DESTRUCTIVE,
    "git.push": AutonomyLevel.EXTERNAL_DESTRUCTIVE,
    "deps.install": AutonomyLevel.EXTERNAL_DESTRUCTIVE,
    "external_action.execute": AutonomyLevel.EXTERNAL_DESTRUCTIVE,
    "settings.manage": AutonomyLevel.EXTERNAL_DESTRUCTIVE,
}


@dataclass(frozen=True)
class PermissionDecision:
    action: str
    required_level: AutonomyLevel
    allowed: bool
    requires_confirmation: bool
    reason: str


def evaluate_permission(
    action: str,
    *,
    max_auto_level: AutonomyLevel = AutonomyLevel.PROPOSAL,
    explicitly_approved: bool = False,
) -> PermissionDecision:
    """Evaluate whether `action` may proceed under the current autonomy ceiling.

    LLMs may never self-approve actions above `max_auto_level`.
    Level 4 actions always require explicit per-action confirmation.
    """
    required = ACTION_LEVELS.get(action, AutonomyLevel.EXTERNAL_DESTRUCTIVE)

    if required == AutonomyLevel.EXTERNAL_DESTRUCTIVE:
        if explicitly_approved:
            return PermissionDecision(
                action=action,
                required_level=required,
                allowed=True,
                requires_confirmation=False,
                reason="Explicit per-action confirmation granted for Level 4 action.",
            )
        return PermissionDecision(
            action=action,
            required_level=required,
            allowed=False,
            requires_confirmation=True,
            reason=f"Action '{action}' is Level 4 and requires explicit confirmation.",
        )

    if required <= max_auto_level or explicitly_approved:
        return PermissionDecision(
            action=action,
            required_level=required,
            allowed=True,
            requires_confirmation=False,
            reason=f"Action '{action}' permitted at level {int(required)}.",
        )

    return PermissionDecision(
        action=action,
        required_level=required,
        allowed=False,
        requires_confirmation=True,
        reason=(
            f"Action '{action}' requires level {int(required)}, "
            f"exceeding auto-approval ceiling {int(max_auto_level)}."
        ),
    )


def describe_permission_model() -> list[dict[str, Any]]:
    return [
        {"action": act, "level": int(lvl), "tier": lvl.name}
        for act, lvl in sorted(ACTION_LEVELS.items(), key=lambda kv: (int(kv[1]), kv[0]))
    ]
