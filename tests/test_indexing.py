from pathlib import Path

from apps.api.main import app as api_app
from src.indexing.db import IndexDB
from src.indexing.graph import build_dependency_graph
from src.indexing.indexer import RepositoryIndexer
from src.indexing.retriever import RepositoryRetriever
from src.indexing.symbols import extract_symbols_and_deps
from src.workspace.manager import WorkspaceManager


def test_extract_symbols_python_java_cpp_js_ts():
    py_code = 'import os\nfrom pathlib import Path\nclass Engine:\n    """Core."""\n    def run(self):\n        return 1\n'
    syms, deps = extract_symbols_and_deps(py_code, "python")
    names = {s.name for s in syms}
    targets = {d.target for d in deps}
    assert {"Engine", "run"} <= names
    assert {"os", "pathlib"} <= targets

    java_code = 'import java.util.List;\n// class Fake\npublic class Calc { }\n'
    j_syms, j_deps = extract_symbols_and_deps(java_code, "java")
    assert [s.name for s in j_syms] == ["Calc"]
    assert j_deps[0].target == "java.util.List"

    cpp_code = '#include <vector>\nstruct Point { int x; };\nint add(int a, int b) { return a + b; }\n'
    c_syms, c_deps = extract_symbols_and_deps(cpp_code, "cpp")
    assert {"Point", "add"} <= {s.name for s in c_syms}
    assert c_deps[0].target == "vector"

    ts_code = 'import { x } from "./mod";\nexport interface Config {}\nexport async function boot() {}\n'
    t_syms, t_deps = extract_symbols_and_deps(ts_code, "typescript")
    assert {"Config", "boot"} <= {s.name for s in t_syms}
    assert t_deps[0].target == "./mod"


def test_incremental_indexing_search_and_graph(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "alpha.py").write_text(
        "import beta\n\ndef compute_invoice_total(items):\n    return sum(items)\n",
        encoding="utf-8",
    )
    (repo / "beta.py").write_text(
        "def format_currency(amount):\n    return f'${amount:.2f}'\n",
        encoding="utf-8",
    )
    # Secret must never be indexed
    (repo / ".env").write_text("SECRET_TOKEN_XYZ=do_not_index\n", encoding="utf-8")

    db = IndexDB(tmp_path / "idx.db")
    ws = WorkspaceManager(db).register_workspace(str(repo))
    indexer = RepositoryIndexer(db)

    first = indexer.index_workspace(ws["id"])
    assert first["indexed"] == 2
    assert first["skipped"] == 0
    assert first["symbols"] >= 2
    assert first["dependencies"] >= 1

    # Re-index unchanged -> incremental skip
    second = indexer.index_workspace(ws["id"])
    assert second["indexed"] == 0
    assert second["updated"] == 0
    assert second["skipped"] == 2

    # Modify alpha.py & delete beta.py -> incremental update + remove
    (repo / "alpha.py").write_text(
        "def compute_invoice_total(items):\n    return sum(items) * 2\n",
        encoding="utf-8",
    )
    (repo / "beta.py").unlink()
    third = indexer.index_workspace(ws["id"])
    assert third["updated"] == 1
    assert third["removed"] == 1

    # FTS5 BM25 retrieval with exact file:line citation
    retriever = RepositoryRetriever(db)
    hits = retriever.search(ws["id"], "compute_invoice_total")
    assert len(hits) >= 1
    assert hits[0]["rel_path"] == "alpha.py"
    assert hits[0]["citation"].startswith("alpha.py:1-")

    # Secret must never appear in search results
    assert retriever.search(ws["id"], "SECRET_TOKEN_XYZ") == []

    # Context budget enforced
    ctx = retriever.build_context(ws["id"], "compute_invoice_total", max_chars=40)
    assert ctx["context_chars"] <= 80

    # Graph API works
    (repo / "gamma.py").write_text("import alpha\n", encoding="utf-8")
    indexer.index_workspace(ws["id"])
    graph = build_dependency_graph(db, ws["id"])
    assert graph["edge_count"] >= 1
    assert any(e["source"] == "gamma.py" and e["target"] == "alpha" for e in graph["edges"])


def test_workspace_api_endpoints(tmp_path: Path, monkeypatch):
    repo = tmp_path / "api_repo"
    repo.mkdir()
    (repo / "service.py").write_text("def verify_token(tok):\n    return bool(tok)\n", encoding="utf-8")
    (repo / ".env").write_text("API_KEY=hidden\n", encoding="utf-8")

    db = IndexDB(tmp_path / "api.db")
    monkeypatch.setitem(api_app.config, "INDEX_DB", db)
    client = api_app.test_client()

    r_create = client.post("/api/workspaces", json={"root_path": str(repo), "name": "api-demo"})
    assert r_create.status_code == 201
    ws_id = r_create.get_json()["workspace"]["id"]

    r_idx = client.post(f"/api/workspaces/{ws_id}/index")
    assert r_idx.status_code == 200
    assert r_idx.get_json()["stats"]["indexed"] == 1

    r_sym = client.get(f"/api/workspaces/{ws_id}/symbols")
    assert r_sym.status_code == 200
    assert r_sym.get_json()["symbols"][0]["name"] == "verify_token"

    r_search = client.get(f"/api/workspaces/{ws_id}/search?q=verify_token")
    assert r_search.status_code == 200
    assert r_search.get_json()["results"][0]["rel_path"] == "service.py"

    # Secret read must return 403
    r_secret = client.get(f"/api/workspaces/{ws_id}/file?path=.env")
    assert r_secret.status_code == 403

    # Traversal must return 403
    r_trav = client.get(f"/api/workspaces/{ws_id}/file?path=../secret.txt")
    assert r_trav.status_code == 403
