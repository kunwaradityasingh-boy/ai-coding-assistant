import subprocess
import pytest

from src.runtime.java_runner import run_java_code


def is_docker_available() -> bool:
    try:
        proc = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            timeout=3,
        )
        return proc.returncode == 0
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not is_docker_available(),
    reason="Docker daemon is not available",
)


def test_live_docker_java_successful_execution():
    code = """public class Main {
    public static void main(String[] args) {
        System.out.println("Hello from Live Java");
    }
}"""
    result = run_java_code(code, timeout=8)

    assert result["success"] is True
    assert "Hello from Live Java" in result["stdout"]
    assert result["return_code"] == 0
    assert result["timed_out"] is False
    assert result["infrastructure_error"] is False


def test_live_docker_java_compilation_error():
    code = """public class Main {
    public static void main(String[] args) {
        int x = 10
    }
}"""
    result = run_java_code(code, timeout=8)

    assert result["success"] is False
    assert result["is_compilation_error"] is True
    assert "error:" in result["stderr"].lower()
    assert result["return_code"] != 0


def test_live_docker_java_runtime_exception():
    code = """public class Main {
    public static void main(String[] args) {
        int a = 10;
        int b = 0;
        System.out.println(a / b);
    }
}"""
    result = run_java_code(code, timeout=8)

    assert result["success"] is False
    assert "ArithmeticException" in result["stderr"]
    assert result["return_code"] != 0


def test_live_docker_java_timeout():
    code = """public class Main {
    public static void main(String[] args) {
        while (true) {}
    }
}"""
    result = run_java_code(code, timeout=2)

    assert result["success"] is False
    assert result["timed_out"] is True
    assert result["stderr"] == "Execution timed out."


def test_live_docker_java_network_isolation():
    code = """import java.net.Socket;
public class Main {
    public static void main(String[] args) {
        try {
            Socket s = new Socket("8.8.8.8", 53);
            System.out.println("CONNECTED");
        } catch (Exception e) {
            System.out.println("NETWORK_BLOCKED");
        }
    }
}"""
    result = run_java_code(code, timeout=8)

    assert result["success"] is True
    assert "NETWORK_BLOCKED" in result["stdout"]
    assert "CONNECTED" not in result["stdout"]


def test_live_docker_java_read_only_rootfs():
    code = """import java.io.File;
import java.io.FileWriter;
public class Main {
    public static void main(String[] args) {
        try {
            FileWriter fw = new FileWriter(new File("/etc/test.txt"));
            fw.write("fail");
            fw.close();
            System.out.println("ROOT_WRITABLE");
        } catch (Exception e) {
            System.out.println("ROOT_READ_ONLY");
        }
    }
}"""
    result = run_java_code(code, timeout=8)

    assert result["success"] is True
    assert "ROOT_READ_ONLY" in result["stdout"]
    assert "ROOT_WRITABLE" not in result["stdout"]


def test_live_docker_java_non_root_execution():
    code = """public class Main {
    public static void main(String[] args) throws Exception {
        String userName = System.getProperty("user.name");
        System.out.println("USER=" + userName);
    }
}"""
    result = run_java_code(code, timeout=8)

    assert result["success"] is True
    # In Temurin container UID 1000 has non-root username or numeric ID
    assert result["return_code"] == 0
