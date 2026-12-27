import os
from pathlib import Path

import pytest

from src.indexing.db import IndexDB
from src.workspace.manager import WorkspaceManager
from src.workspace.path_guard import (
    MAX_INDEX_FILE_BYTES,
    PathSecurityError,
    is_allowed_index_file,
    resolve_safe_path,
)


def test_resolve_safe_path_blocks_traversal(tmp_path: Path):
    ws = tmp_path / "repo"
    ws.mkdir()
    (ws / "app.py").write_text("print(1)\n", encoding="utf-8")

    ok = resolve_safe_path(ws, "app.py")
    assert ok == (ws / "app.py").resolve()

    with pytest.raises(PathSecurityError):
        resolve_safe_path(ws, "../outside.txt")

    with pytest.raises(PathSecurityError):
        resolve_safe_path(ws, "/etc/passwd")

    with pytest.raises(PathSecurityError):
        resolve_safe_path(ws, "C:\\Windows\\System32\\cmd.exe")


def test_resolve_safe_path_blocks_secret_files(tmp_path: Path):
    ws = tmp_path / "repo"
    ws.mkdir()
    for name in (".env", ".env.local", "private.pem", "server.key", "id_rsa"):
        (ws / name).write_text("secret", encoding="utf-8")
        with pytest.raises(PathSecurityError):
            resolve_safe_path(ws, name)

    # .env.example is explicitly allowed documentation
    (ws / ".env.example").write_text("KEY=placeholder\n", encoding="utf-8")
    assert resolve_safe_path(ws, ".env.example").name == ".env.example"


def test_symlink_escape_blocked_when_supported(tmp_path: Path):
    ws = tmp_path / "repo"
    ws.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("top-secret", encoding="utf-8")
    link = ws / "escape.py"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("OS policy does not allow creating symlinks without elevation.")

    with pytest.raises(PathSecurityError):
        resolve_safe_path(ws, "escape.py")

    allowed, reason = is_allowed_index_file(ws, link)
    assert allowed is False
    assert reason == "symlink_escape"


def test_is_allowed_index_file_filters_binary_and_oversized(tmp_path: Path):
    ws = tmp_path / "repo"
    ws.mkdir()

    binary = ws / "blob.py"
    binary.write_bytes(b"print(1)\x00\x01\x02")
    assert is_allowed_index_file(ws, binary) == (False, "binary_file")

    big = ws / "big.py"
    big.write_text("a = 1\n" * ((MAX_INDEX_FILE_BYTES // 6) + 20), encoding="utf-8")
    assert is_allowed_index_file(ws, big) == (False, "oversized")


def test_workspace_manager_crud_tree_and_read(tmp_path: Path):
    repo = tmp_path / "sample_repo"
    (repo / "src").mkdir(parents=True)
    (repo / ".git").mkdir()
    (repo / ".git" / "config").write_text("ignored", encoding="utf-8")
    (repo / ".env").write_text("GEMINI_API_KEY=nope", encoding="utf-8")
    (repo / "src" / "main.py").write_text("def hello():\n    return 'hi'\n", encoding="utf-8")

    db = IndexDB(tmp_path / "assistant.db")
    mgr = WorkspaceManager(db)

    ws = mgr.register_workspace(str(repo), name="sample")
    assert ws["name"] == "sample"
    assert len(mgr.list_workspaces()) == 1

    tree = mgr.list_tree(ws["id"])
    paths = [f["path"] for f in tree["files"]]
    assert "src/main.py" in paths
    assert ".env" not in paths
    assert ".git/config" not in paths

    file_data = mgr.read_file(ws["id"], "src/main.py")
    assert "def hello()" in file_data["content"]

    assert mgr.delete_workspace(ws["id"]) is True
    assert mgr.list_workspaces() == []
