from src.parser.java_parser import parse_java_code


def test_parse_java_code_clean():
    def fake_compiler(code):
        return {
            "success": True,
            "return_code": 0,
            "stdout": "",
            "stderr": "",
            "infrastructure_error": False,
        }
    result = parse_java_code("public class Main { }", compiler_runner=fake_compiler)
    assert result["success"] is True
    assert result["error"] is None
    assert result["warnings"] == []


def test_parse_java_code_syntax_error():
    def fake_compiler(code):
        return {
            "success": False,
            "return_code": 1,
            "stdout": "",
            "stderr": "Main.java:3: error: ';' expected\n    int x = 5\n             ^\n",
            "infrastructure_error": False,
        }
    result = parse_java_code("public class Main { int x = 5 }", compiler_runner=fake_compiler)
    assert result["success"] is False
    assert result["error"]["type"] == "CompilationError"
    assert result["error"]["line"] == 3
    assert "';' expected" in result["error"]["message"]


def test_parse_java_code_empty():
    result = parse_java_code("")
    assert result["success"] is False
    assert result["error"]["message"] == "Code is empty."


def test_parse_java_code_infrastructure_error():
    def fake_compiler(code):
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": "Code execution sandbox is currently unavailable.",
            "infrastructure_error": True,
        }
    result = parse_java_code("public class Main { }", compiler_runner=fake_compiler)
    assert result["success"] is False
    assert result["infrastructure_error"] is True
    assert result["error"]["type"] == "SandboxUnavailable"
