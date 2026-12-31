"""Regression tests for G-01 (Job Object wiring) and G-03 (SQLite persistent revocation)."""
from __future__ import annotations

import sys
from pathlib import Path

from src.indexing.db import IndexDB
from src.runtime.process_utils import run_managed_process
from src.security.auth import (
    clear_revoked_tokens,
    configure_revocation_store,
    is_token_revoked,
    revoke_token,
    verify_bearer_token,
)


def test_run_managed_process_with_job_object(tmp_path: Path):
    rc, stdout, stderr, timed_out = run_managed_process(
        [sys.executable, "-c", "print('job-ok')"],
        timeout=5,
        cwd=str(tmp_path),
        env={},
        max_memory_mb=256,
        max_processes=4,
    )
    assert timed_out is False
    assert rc == 0
    assert "job-ok" in stdout
    assert stderr == ""


def test_persistent_sqlite_token_revocation(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "revocation.db"
    db = IndexDB(db_path)

    clear_revoked_tokens()
    configure_revocation_store(db)
    monkeypatch.setenv("ASSISTANT_API_TOKEN", "persist-secret")
    monkeypatch.delenv("ASSISTANT_API_TOKEN_EXPIRES_AT", raising=False)
    monkeypatch.delenv("ASSISTANT_REVOKED_TOKENS", raising=False)

    try:
        assert verify_bearer_token("Bearer persist-secret") is True
        revoke_token("persist-secret")
        assert is_token_revoked("persist-secret") is True

        # Simulate process restart: clear in-memory cache and re-open DB
        clear_revoked_tokens()
        configure_revocation_store(IndexDB(db_path))
        assert is_token_revoked("persist-secret") is True
        assert verify_bearer_token("Bearer persist-secret") is False
    finally:
        configure_revocation_store(None)
        clear_revoked_tokens()
