#!/usr/bin/env python3
"""
Staging Smoke Test Suite for AI Coding Assistant
Validates live endpoints for API (port 5000) and Dashboard (port 5001).
Usage:
    python scripts/staging_smoke_test.py [--api-url http://127.0.0.1:5000] [--dash-url http://127.0.0.1:5001]
"""
import argparse
import json
import sys
import urllib.request
import urllib.error


def make_request(url, method="GET", data=None, headers=None):
    if headers is None:
        headers = {}
    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            content = resp.read().decode("utf-8")
            return resp.status, content, resp.headers
    except urllib.error.HTTPError as err:
        content = err.read().decode("utf-8")
        return err.code, content, err.headers
    except Exception as ex:
        return 0, str(ex), {}


def run_smoke_tests(api_url, dash_url):
    print("=" * 65)
    print("  AI CODING ASSISTANT — STAGING SMOKE TEST SUITE")
    print("=" * 65)
    print(f"API Target:       {api_url}")
    print(f"Dashboard Target: {dash_url}")
    print("-" * 65)

    results = []

    # 1. API Health Check
    code, content, _ = make_request(f"{api_url}/health")
    ok = (code == 200 and '"status": "healthy"' in content or '"status":"healthy"' in content)
    results.append(("API Health Probe (/health)", ok, f"HTTP {code}"))
    print(f"[{'PASS' if ok else 'FAIL'}] 1. API Health Probe (/health): HTTP {code}")

    # 2. Dashboard Root HTML Probe
    code, content, _ = make_request(f"{dash_url}/")
    ok = (code == 200 and "AI Coding Assistant" in content)
    results.append(("Dashboard UI Root Probe (/)", ok, f"HTTP {code}"))
    print(f"[{'PASS' if ok else 'FAIL'}] 2. Dashboard UI Root Probe (/): HTTP {code}")

    # 3. Dashboard Static Favicon (204)
    code, _, _ = make_request(f"{dash_url}/favicon.ico")
    ok = (code == 204 or code == 200)
    results.append(("Dashboard Favicon Endpoint", ok, f"HTTP {code}"))
    print(f"[{'PASS' if ok else 'FAIL'}] 3. Dashboard Favicon Probe (/favicon.ico): HTTP {code}")

    # 4. Python Sandbox Run Execution
    code, content, _ = make_request(
        f"{api_url}/run",
        method="POST",
        data={"code": "print('SMOKE_TEST_PYTHON_OK')", "language": "python"},
    )
    ok = (code == 200 and "SMOKE_TEST_PYTHON_OK" in content)
    results.append(("Python Sandbox Execution (/run)", ok, f"HTTP {code}"))
    print(f"[{'PASS' if ok else 'FAIL'}] 4. Python Sandbox Run Execution: HTTP {code}")

    # 5. Java Sandbox Run Execution
    code, content, _ = make_request(
        f"{api_url}/run",
        method="POST",
        data={
            "code": (
                "public class Main {\n"
                "    public static void main(String[] args) {\n"
                "        System.out.println(\"SMOKE_TEST_JAVA_OK\");\n"
                "    }\n"
                "}"
            ),
            "language": "java",
        },
    )
    ok = (code == 200 and "SMOKE_TEST_JAVA_OK" in content)
    results.append(("Java Sandbox Execution (/run)", ok, f"HTTP {code}"))
    print(f"[{'PASS' if ok else 'FAIL'}] 5. Java Sandbox Run Execution: HTTP {code}")

    # 6. Python Analysis & Review (Offline Mode)
    code, content, _ = make_request(
        f"{api_url}/analyze",
        method="POST",
        data={"code": "x = 10\ny = 0\nprint(x / y)", "language": "python", "mode": "offline"},
    )
    ok = (code == 200 and '"review"' in content and '"tutor"' in content)
    results.append(("Python Analysis & Review (/analyze)", ok, f"HTTP {code}"))
    print(f"[{'PASS' if ok else 'FAIL'}] 6. Python Analysis & Review (Offline): HTTP {code}")

    # 7. Java Analysis & Review (Offline Mode)
    code, content, _ = make_request(
        f"{api_url}/analyze",
        method="POST",
        data={
            "code": (
                "public class Main {\n"
                "    public static void main(String[] args) {\n"
                "        int a = 10; int b = 0; System.out.println(a / b);\n"
                "    }\n"
                "}"
            ),
            "language": "java",
            "mode": "offline",
        },
    )
    ok = (code == 200 and '"review"' in content and '"fix"' in content)
    results.append(("Java Analysis & Review (/analyze)", ok, f"HTTP {code}"))
    print(f"[{'PASS' if ok else 'FAIL'}] 7. Java Analysis & Review (Offline): HTTP {code}")

    # 8. Input Validation: Oversized Code Rejection (>64KB)
    oversized = "x = 1\n" * 20000  # ~120KB
    code, content, _ = make_request(
        f"{api_url}/run",
        method="POST",
        data={"code": oversized, "language": "python"},
    )
    ok = (code == 400 and "exceeds maximum allowed size" in content)
    results.append(("Oversized Code Rejection (>64KB)", ok, f"HTTP {code}"))
    print(f"[{'PASS' if ok else 'FAIL'}] 8. Oversized Code Rejection (>64KB): HTTP {code}")

    print("=" * 65)
    passed_count = sum(1 for _, ok, _ in results if ok)
    total_count = len(results)
    print(f"Smoke Test Summary: {passed_count}/{total_count} Passed.")

    if passed_count == total_count:
        print("[SUCCESS] All staging smoke tests verified.")
        return 0
    else:
        print("[WARNING] Some staging smoke tests failed or services were offline.")
        return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Staging smoke test suite")
    parser.add_argument("--api-url", default="http://127.0.0.1:5000", help="API base URL")
    parser.add_argument("--dash-url", default="http://127.0.0.1:5001", help="Dashboard base URL")
    args = parser.parse_args()

    exit_code = run_smoke_tests(args.api_url, args.dash_url)
    sys.exit(exit_code)
