"""SQLite FTS5 BM25 RAG retriever with exact file/line citations."""
from __future__ import annotations

import re
from typing import Any

from src.indexing.db import IndexDB
from src.security.redaction import redact_secrets

DEFAULT_LIMIT = 6
DEFAULT_CONTEXT_CHARS = 8192


def _build_fts_query(raw_query: str) -> str:
    """Convert free-text query into a safe FTS5 OR query (no syntax injection)."""
    tokens = re.findall(r"[A-Za-z0-9_]{2,}", raw_query)
    if not tokens:
        return ""
    unique: list[str] = []
    for tok in tokens:
        if tok.lower() not in {t.lower() for t in unique}:
            unique.append(tok)
    return " OR ".join(f'"{tok}"' for tok in unique[:12])


class RepositoryRetriever:
    """Retrieves relevant code chunks and symbols with exact citations."""

    def __init__(self, db: IndexDB | None = None):
        self.db = db or IndexDB()

    def search(
        self,
        workspace_id: int,
        query: str,
        limit: int = DEFAULT_LIMIT,
    ) -> list[dict[str, Any]]:
        fts_query = _build_fts_query(query)
        if not fts_query:
            return []

        safe_limit = max(1, min(int(limit), 25))
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT rel_path, start_line, end_line, content, bm25(chunks_fts) AS score
                FROM chunks_fts
                WHERE workspace_id = ? AND chunks_fts MATCH ?
                ORDER BY score
                LIMIT ?
                """,
                (str(workspace_id), fts_query, safe_limit),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for r in rows:
            rel = r["rel_path"]
            start = int(r["start_line"])
            end = int(r["end_line"])
            results.append(
                {
                    "rel_path": rel,
                    "start_line": start,
                    "end_line": end,
                    "citation": f"{rel}:{start}-{end}",
                    "score": round(float(r["score"]), 4),
                    "snippet": redact_secrets(r["content"]),
                }
            )
        return results

    def build_context(
        self,
        workspace_id: int,
        query: str,
        *,
        limit: int = DEFAULT_LIMIT,
        max_chars: int = DEFAULT_CONTEXT_CHARS,
    ) -> dict[str, Any]:
        hits = self.search(workspace_id, query, limit=limit)
        blocks: list[str] = []
        citations: list[str] = []
        used = 0

        for hit in hits:
            header = f"--- {hit['citation']} ---\n"
            body = hit["snippet"]
            block = header + body
            if used + len(block) > max_chars:
                remaining = max_chars - used - len(header)
                if remaining > 80:
                    blocks.append(header + body[:remaining])
                    citations.append(hit["citation"])
                break
            blocks.append(block)
            citations.append(hit["citation"])
            used += len(block) + 2

        return {
            "query": query,
            "citations": citations,
            "context_chars": len("\n\n".join(blocks)),
            "context": "\n\n".join(blocks),
        }
