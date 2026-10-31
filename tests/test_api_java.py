import pytest
from apps.api.main import app
from src.review.local_reviewer import LocalReviewer
from src.review.review_service import ReviewService


@pytest.fixture(autouse=True)
def isolate_api_tests(monkeypatch):
    offline_service = ReviewService(local_reviewer=LocalReviewer())
    offline_service.ai_reviewer = None
    offline_service.ollama_reviewer = None
    monkeypatch.setitem(app.config, "REVIEW_SERVICE", offline_service)
    yield
    app.config.pop("RUNNER", None)
    app.config.pop("JAVA_RUNNER", None)
    app.config.pop("REVIEW_SERVICE", None)


def test_run_java_success(monkeypatch):
    def fake_java_runner(code):
        return {
            "success": True,
            "return_code": 0,
            "stdout": "Hello Java\n",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }
    monkeypatch.setitem(app.config, "JAVA_RUNNER", fake_java_runner)
    client = app.test_client()

    response = client.post(
        "/run",
        json={
            "code": (
                "public class Main { public static void main(String[] args) "
                "{ System.out.println(\"Hello Java\"); } }"
            ),
            "language": "java",
        },
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["stdout"] == "Hello Java\n"
    assert data["language"] == "java"


def test_run_unsupported_language():
    client = app.test_client()
    response = client.post(
        "/run",
        json={
            "code": "fn main() { println!(\"Hi\"); }",
            "language": "rust",
        },
    )
    assert response.status_code == 400
    data = response.get_json()
    assert data["success"] is False
    assert "Unsupported language: 'rust'" in data["error"]


def test_analyze_java_clean_code(monkeypatch):
    def fake_java_runner(code):
        return {
            "success": True,
            "return_code": 0,
            "stdout": "Clean Java\n",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }
    monkeypatch.setitem(app.config, "JAVA_RUNNER", fake_java_runner)
    client = app.test_client()

    response = client.post(
        "/analyze",
        json={
            "code": "public class Main { public static void main(String[] args) { System.out.println(1); } }",
            "language": "java",
        },
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["language"] == "java"
    assert data["review"]["issues"] == []
    assert "The Java code compiled successfully." in data["review"]["positive_points"]
    assert not any("Python" in p for p in data["review"]["positive_points"])
    assert data["fix"]["success"] is False


def test_analyze_java_compilation_error(monkeypatch):
    def fake_java_runner(code):
        return {
            "success": False,
            "return_code": 1,
            "stdout": "",
            "stderr": "Main.java:3: error: ';' expected\n    int x = 5\n             ^\n",
            "timed_out": False,
            "infrastructure_error": False,
            "is_compilation_error": True,
        }
    monkeypatch.setitem(app.config, "JAVA_RUNNER", fake_java_runner)
    client = app.test_client()

    response = client.post(
        "/analyze",
        json={
            "code": "public class Main { int x = 5 }",
            "language": "java",
        },
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["language"] == "java"
    assert len(data["review"]["issues"]) >= 1
    assert data["review"]["issues"][0]["category"] == "syntax"
    assert "Java syntax" in data["tutor"]["concept"]


def test_analyze_java_division_by_zero_and_fix(monkeypatch):
    def fake_java_runner(code):
        if "y != 0" in code:
            return {
                "success": True,
                "return_code": 0,
                "stdout": "Cannot divide by zero.\n",
                "stderr": "",
                "timed_out": False,
                "infrastructure_error": False,
            }
        return {
            "success": False,
            "return_code": 1,
            "stdout": "",
            "stderr": (
                'Exception in thread "main" java.lang.ArithmeticException: / by zero\n'
                '\tat Main.main(Main.java:5)\n'
            ),
            "timed_out": False,
            "infrastructure_error": False,
            "is_compilation_error": False,
        }

    monkeypatch.setitem(app.config, "JAVA_RUNNER", fake_java_runner)
    client = app.test_client()

    code = """public class Main {
    public static void main(String[] args) {
        int x = 10;
        int y = 0;
        System.out.println(x / y);
    }
}"""

    response = client.post(
        "/analyze",
        json={
            "code": code,
            "language": "java",
        },
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["language"] == "java"
    assert data["review"]["issues"][0]["category"] == "runtime"
    assert "ArithmeticException" in data["review"]["issues"][0]["message"]
    assert "Division by zero" in data["tutor"]["concept"]
    assert "Java does not allow division by zero" in data["tutor"]["explanation"]

    # Verify fix and verification
    assert data["fix"]["success"] is True
    assert "if (y != 0)" in data["fix"]["fixed_code"]
    assert data["verification"]["success"] is True
    assert data["verification"]["syntax_valid"] is True
    assert data["verification"]["runtime_success"] is True


def test_analyze_unsupported_language():
    client = app.test_client()
    response = client.post(
        "/analyze",
        json={
            "code": "int main() { return 0; }",
            "language": "c",
        },
    )
    assert response.status_code == 400
    data = response.get_json()
    assert data["success"] is False
    assert "Unsupported language: 'c'" in data["error"]
