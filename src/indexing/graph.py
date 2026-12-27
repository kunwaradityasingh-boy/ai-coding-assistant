"""Dependency graph builder with fan-in/fan-out and cycle summary."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from src.indexing.db import IndexDB


def build_dependency_graph(db: IndexDB, workspace_id: int) -> dict[str, Any]:
    rows = db.list_dependencies(workspace_id)

    edges: list[dict[str, str]] = []
    adjacency: dict[str, list[str]] = defaultdict(list)
    fan_out: dict[str, int] = defaultdict(int)
    fan_in: dict[str, int] = defaultdict(int)
    nodes_set: set[str] = set()

    for row in rows:
        src = row["src_file"]
        target = row["target"]
        kind = row["kind"]
        nodes_set.add(src)
        nodes_set.add(target)
        edges.append({"source": src, "target": target, "kind": kind})
        adjacency[src].append(target)
        fan_out[src] += 1
        fan_in[target] += 1

    # Detect simple direct/short cycles (bounded DFS)
    cycles: list[list[str]] = []
    visited: set[str] = set()
    in_stack: set[str] = set()
    stack: list[str] = []

    def dfs(node: str) -> None:
        if len(cycles) >= 20:
            return
        visited.add(node)
        in_stack.add(node)
        stack.append(node)
        for nxt in adjacency.get(node, ()):
            if nxt in in_stack:
                idx = stack.index(nxt)
                cycles.append(stack[idx:] + [nxt])
            elif nxt not in visited:
                dfs(nxt)
        stack.pop()
        in_stack.remove(node)

    for n in sorted(nodes_set):
        if n not in visited:
            dfs(n)

    top_depended = sorted(
        [{"target": k, "fan_in": v} for k, v in fan_in.items()],
        key=lambda x: (-x["fan_in"], x["target"]),
    )[:10]

    return {
        "workspace_id": workspace_id,
        "node_count": len(nodes_set),
        "edge_count": len(edges),
        "edges": edges,
        "top_depended": top_depended,
        "cycles": cycles,
    }
