import asyncio
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import urllib.request
import websockets

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
DASHBOARD_URL = "http://127.0.0.1:5001/"
SCREENSHOTS_DIR = Path(__file__).resolve().parent / "screenshots"
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)


class CDPBrowser:
    def __init__(self, port=9222):
        self.port = port
        self.proc = None
        self.temp_dir = None
        self.ws = None
        self.msg_id = 0
        self.responses = {}
        self.console_logs = []
        self.load_event = asyncio.Event()

    async def start(self):
        self.temp_dir = tempfile.mkdtemp(prefix="chrome_e2e_")
        cmd = [
            CHROME_PATH,
            f"--remote-debugging-port={self.port}",
            f"--user-data-dir={self.temp_dir}",
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--window-size=1280,800",
            "--disable-extensions",
            "about:blank",
        ]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # Wait for debugging port
        ws_url = None
        for _ in range(30):
            await asyncio.sleep(0.3)
            try:
                req = urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=1)
                data = json.loads(req.read().decode())
                page = next((p for p in data if p.get("type") == "page" and "webSocketDebuggerUrl" in p), None)
                if page:
                    ws_url = page["webSocketDebuggerUrl"]
                    break
            except Exception:
                pass

        if not ws_url:
            raise RuntimeError(f"Could not connect to Chrome debugging port {self.port}")

        self.ws = await websockets.connect(ws_url, max_size=50 * 1024 * 1024)
        asyncio.create_task(self._listen())

        # Enable domains
        await self.send("Page.enable")
        await self.send("Runtime.enable")
        await self.send("DOM.enable")
        await self.send("Log.enable")
        await self.send("Page.addScriptToEvaluateOnNewDocument", {
            "source": "window.alert = function(msg) { console.log('[ALERT]', msg); }; window.confirm = function() { return true; };"
        })

    async def _listen(self):
        try:
            async for message in self.ws:
                data = json.loads(message)
                if "id" in data:
                    self.responses[data["id"]] = data
                if "method" in data:
                    if data["method"] == "Page.loadEventFired":
                        self.load_event.set()
                    elif data["method"] == "Page.javascriptDialogOpening":
                        asyncio.create_task(self.send("Page.handleJavaScriptDialog", {"accept": True}))
                    elif data["method"] == "Runtime.consoleAPICalled":
                        args = [a.get("value", a.get("description", "")) for a in data["params"].get("args", [])]
                        log_type = data["params"].get("type", "log")
                        self.console_logs.append({"type": log_type, "text": " ".join(str(x) for x in args)})
                    elif data["method"] == "Log.entryAdded":
                        entry = data["params"].get("entry", {})
                        if entry.get("level") in ("error", "warning"):
                            self.console_logs.append({"type": entry.get("level"), "text": entry.get("text", "")})
        except Exception:
            pass

    async def send(self, method, params=None):
        self.msg_id += 1
        req_id = self.msg_id
        payload = {"id": req_id, "method": method, "params": params or {}}
        await self.ws.send(json.dumps(payload))

        for _ in range(300):
            if req_id in self.responses:
                res = self.responses.pop(req_id)
                if "error" in res:
                    raise RuntimeError(f"CDP error {method}: {res['error']}")
                return res.get("result", {})
            await asyncio.sleep(0.1)
        raise TimeoutError(f"CDP call {method} timed out")

    async def eval_js(self, expression):
        res = await self.send("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": True,
        })
        val = res.get("result", {}).get("value")
        return val

    async def navigate(self, url):
        self.load_event.clear()
        await self.send("Page.navigate", {"url": url})
        try:
            await asyncio.wait_for(self.load_event.wait(), timeout=10.0)
        except asyncio.TimeoutError:
            pass
        for _ in range(30):
            state = await self.eval_js("document.readyState")
            if state == "complete":
                break
            await asyncio.sleep(0.2)

    async def wait_for_run(self, timeout=30.0):
        # Wait until runButton is no longer disabled
        await asyncio.sleep(0.4)
        for _ in range(int(timeout * 2)):
            disabled = await self.eval_js("document.getElementById('runButton')?.disabled")
            if not disabled:
                return
            await asyncio.sleep(0.5)
        raise TimeoutError("runCode did not finish within timeout")

    async def wait_for_analyze(self, timeout=60.0):
        # Wait until analyzeButton is no longer disabled
        await asyncio.sleep(0.4)
        for _ in range(int(timeout * 2)):
            disabled = await self.eval_js("document.getElementById('analyzeButton')?.disabled")
            if not disabled:
                return
            await asyncio.sleep(0.5)
        raise TimeoutError("analyzeCode did not finish within timeout")

    async def capture_screenshot(self, name):
        res = await self.send("Page.captureScreenshot", {"format": "png"})
        data = base64.b64decode(res["data"])
        out_path = SCREENSHOTS_DIR / name
        out_path.write_bytes(data)
        return out_path

    async def close(self):
        if self.ws:
            await self.ws.close()
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except Exception:
                self.proc.kill()
        if self.temp_dir and os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir, ignore_errors=True)


async def run_browser_e2e_tests():
    print("=" * 70)
    print("STARTING BROWSER E2E TEST SUITE VIA CHROME DEVTOOLS PROTOCOL")
    print("=" * 70)

    browser = CDPBrowser()
    await browser.start()

    results = {}

    try:
        # TEST 1: Dashboard loads
        print("\n[TEST 1] Loading Dashboard at", DASHBOARD_URL)
        await browser.navigate(DASHBOARD_URL)
        await asyncio.sleep(1.0)

        title = await browser.eval_js("document.title")
        brand = await browser.eval_js("document.querySelector('.brand-title')?.textContent")
        active_tab = await browser.eval_js("document.getElementById('fileName')?.textContent")

        print(f"  Title: '{title}'")
        print(f"  Brand: '{brand}'")
        print(f"  Active File: '{active_tab}'")

        assert "AI Coding Assistant" in title, f"Unexpected title: {title}"
        assert brand == "AI Coding Assistant", f"Unexpected brand: {brand}"
        assert active_tab == "main.py", f"Unexpected file: {active_tab}"

        # Wait for sandbox check to resolve
        for _ in range(20):
            sandbox_status = await browser.eval_js("document.getElementById('sandboxStatusText')?.textContent")
            if sandbox_status != "Checking...":
                break
            await asyncio.sleep(0.5)
        print(f"  Docker Sandbox Pill State: '{sandbox_status}'")
        assert sandbox_status in ("Active", "Ready"), f"Sandbox not active: {sandbox_status}"

        snap1 = await browser.capture_screenshot("01_dashboard_loaded.png")
        print(f"  Captured screenshot: {snap1.name}")
        results["test_1_dashboard_loads"] = "PASS"

        # TEST 2: Python Code Execution
        print("\n[TEST 2] Testing Python Execution in Container Sandbox")
        await browser.eval_js("document.getElementById('runButton').click()")
        await browser.wait_for_run(timeout=15.0)

        output = await browser.eval_js("document.getElementById('consoleOutput')?.textContent")
        exit_code = await browser.eval_js("document.getElementById('telemetryCode')?.textContent")
        status = await browser.eval_js("document.getElementById('telemetryStatus')?.textContent")
        print(f"  Console Exit Code: {exit_code}")
        print(f"  Telemetry Status: {status}")
        print(f"  Console Output:\n{output.strip()}")

        assert "5.0" in output, f"Expected '5.0' in output, got: {output}"
        assert "0" in exit_code, f"Expected exit 0, got: {exit_code}"
        assert "Success" in status, f"Expected Success in status, got: {status}"

        snap2 = await browser.capture_screenshot("02_python_executed.png")
        print(f"  Captured screenshot: {snap2.name}")
        results["test_2_python_execution"] = "PASS"

        # TEST 3: Python Review Workflow
        print("\n[TEST 3] Testing Python Review & Analysis Workflow")
        await browser.eval_js("document.getElementById('analyzeButton').click()")
        await browser.wait_for_analyze(timeout=60.0)

        await browser.eval_js("document.getElementById('tabReviewBtn').click()")
        await asyncio.sleep(0.5)

        summary = await browser.eval_js("document.getElementById('summaryText')?.textContent")
        source = await browser.eval_js("document.getElementById('reviewSourceBadge')?.textContent")
        print(f"  Review Summary ({source}): {summary[:100]}...")
        assert len(summary) > 10, "Summary is empty"

        snap3 = await browser.capture_screenshot("03_python_review.png")
        print(f"  Captured screenshot: {snap3.name}")
        results["test_3_python_review"] = "PASS"

        # TEST 4: Java Workflow
        print("\n[TEST 4] Testing Java Workflow (Switch Language, Compile & Run)")
        await browser.eval_js("document.getElementById('languageSelect').value = 'java'; handleLanguageChange();")
        await asyncio.sleep(0.5)

        lang_tab = await browser.eval_js("document.getElementById('fileName')?.textContent")
        print(f"  Active file tab after switch: '{lang_tab}'")
        assert lang_tab == "Main.java", f"Expected Main.java, got: {lang_tab}"

        code_input = await browser.eval_js("document.getElementById('codeInput')?.value")
        assert "public class Main" in code_input, "Failed to load Java sample snippet"

        # Run Java Code
        await browser.eval_js("document.getElementById('runButton').click()")
        await browser.wait_for_run(timeout=20.0)

        java_out = await browser.eval_js("document.getElementById('consoleOutput')?.textContent")
        java_exit = await browser.eval_js("document.getElementById('telemetryCode')?.textContent")
        print(f"  Java Exit Code: {java_exit}")
        print(f"  Java Output: {java_out.strip()}")
        assert "0" in java_exit, f"Java run failed with exit: {java_exit}"

        snap4 = await browser.capture_screenshot("04_java_executed.png")
        print(f"  Captured screenshot: {snap4.name}")
        results["test_4_java_execution"] = "PASS"

        # Analyze Java Code
        print("  Testing Java Code Analysis...")
        await browser.eval_js("document.getElementById('analyzeButton').click()")
        await browser.wait_for_analyze(timeout=60.0)
        await browser.eval_js("document.getElementById('tabReviewBtn').click()")
        await asyncio.sleep(0.5)
        java_summary = await browser.eval_js("document.getElementById('summaryText')?.textContent")
        print(f"  Java Review Summary: {java_summary[:80]}...")
        assert len(java_summary) > 10, "Java summary is empty"

        # TEST 5: AI Mode Selection
        print("\n[TEST 5] Testing AI Mode Selection (Auto, Online, Offline)")
        for mode in ("online", "offline", "auto"):
            await browser.eval_js(f"document.getElementById('aiModeSelect').value = '{mode}'; handleModeChange();")
            await asyncio.sleep(0.3)
            displayed_mode = await browser.eval_js("document.getElementById('aiModeDisplay')?.textContent")
            print(f"  Selected '{mode}' -> Display: '{displayed_mode}'")
            assert displayed_mode.lower() == mode.lower(), f"Mode mismatch: expected {mode}, got {displayed_mode}"

        snap5 = await browser.capture_screenshot("05_ai_mode_selection.png")
        print(f"  Captured screenshot: {snap5.name}")
        results["test_5_ai_mode_selection"] = "PASS"

        # TEST 6: Error Detection & Findings Display
        print("\n[TEST 6] Testing Findings Display on Error Snippet")
        await browser.eval_js("document.getElementById('languageSelect').value = 'python'; handleLanguageChange();")
        await asyncio.sleep(0.5)
        await browser.eval_js("document.getElementById('sampleSelect').value = 'error_py'; loadSampleSnippet();")
        await asyncio.sleep(0.5)

        await browser.eval_js("document.getElementById('analyzeButton').click()")
        await browser.wait_for_analyze(timeout=60.0)

        await browser.eval_js("document.getElementById('tabReviewBtn').click()")
        await asyncio.sleep(0.5)

        issues_count = await browser.eval_js("document.querySelectorAll('#issuesList .diagnostic-card').length")
        print(f"  Diagnostic Cards Rendered: {issues_count}")
        assert issues_count >= 1, f"Expected at least 1 diagnostic card, got: {issues_count}"

        issue_title = await browser.eval_js("document.querySelector('#issuesList .diagnostic-card .finding-type')?.textContent")
        print(f"  First Finding Type: {issue_title}")

        snap6 = await browser.capture_screenshot("06_findings_display.png")
        print(f"  Captured screenshot: {snap6.name}")
        results["test_6_findings_display"] = "PASS"

        # TEST 7: Beginner Tutor Workflow
        print("\n[TEST 7] Testing Beginner Tutor Workflow")
        await browser.eval_js("document.getElementById('tabTutorBtn').click()")
        await asyncio.sleep(0.5)

        concept = await browser.eval_js("document.getElementById('conceptBadge')?.textContent")
        explanation = await browser.eval_js("document.getElementById('explanationText')?.textContent")
        next_step = await browser.eval_js("document.getElementById('nextStepText')?.textContent")
        hints_count = await browser.eval_js("document.querySelectorAll('#hintsAccordion .hint-item').length")

        print(f"  Concept: {concept}")
        print(f"  Explanation: {explanation[:80]}...")
        print(f"  Hints Count: {hints_count}")
        print(f"  Next Step: {next_step[:80]}...")

        assert concept and len(concept) > 2, "Concept badge empty"
        assert explanation and len(explanation) > 10, "Explanation empty"
        assert hints_count >= 1, "No hints found"

        snap7 = await browser.capture_screenshot("07_tutor_workflow.png")
        print(f"  Captured screenshot: {snap7.name}")
        results["test_7_tutor_workflow"] = "PASS"

        # TEST 8: Fix & Verify Workflow
        print("\n[TEST 8] Testing Fix & Verify Automated Repair Proposal")
        await browser.eval_js("document.getElementById('tabFixBtn').click()")
        await asyncio.sleep(0.5)

        fixed_code = await browser.eval_js("document.getElementById('fixedCodeView')?.textContent")
        verification_text = await browser.eval_js("document.getElementById('verificationBox')?.textContent")

        print(f"  Proposed Fix Present: {bool(fixed_code and len(fixed_code) > 5)}")
        print(f"  Verification Box Status: {verification_text.strip()[:100]}...")
        assert fixed_code and len(fixed_code) > 5, "Proposed fix code is missing"

        # Test Apply to Editor
        print("  Clicking 'Apply to Editor'...")
        await browser.eval_js("document.querySelector('.apply-fix-btn').click()")
        await asyncio.sleep(0.5)

        editor_val = await browser.eval_js("document.getElementById('codeInput')?.value")
        print(f"  Editor content after fix applied:\n{editor_val.strip()}")
        assert editor_val == fixed_code, "Editor content does not match proposed fixed code"

        # Re-run the applied fixed code in Docker sandbox
        print("  Re-running fixed code in sandbox...")
        await browser.eval_js("document.getElementById('runButton').click()")
        await browser.wait_for_run(timeout=15.0)

        rerun_exit = await browser.eval_js("document.getElementById('telemetryCode')?.textContent")
        rerun_out = await browser.eval_js("document.getElementById('consoleOutput')?.textContent")
        print(f"  Fixed code exit code: {rerun_exit}")
        print(f"  Fixed code stdout: {rerun_out.strip()}")
        assert "0" in rerun_exit, f"Fixed code failed to run clean: exit={rerun_exit}"

        snap8 = await browser.capture_screenshot("08_fix_and_verify.png")
        print(f"  Captured screenshot: {snap8.name}")
        results["test_8_fix_and_verify"] = "PASS"

        # TEST 9: Error & Loading States
        print("\n[TEST 9] Testing Syntax Error Handling and UI Diagnostics")
        await browser.eval_js("document.getElementById('sampleSelect').value = 'syntax_py'; loadSampleSnippet();")
        await asyncio.sleep(0.5)

        await browser.eval_js("document.getElementById('runButton').click()")
        await browser.wait_for_run(timeout=15.0)

        syntax_exit = await browser.eval_js("document.getElementById('telemetryCode')?.textContent")
        syntax_out = await browser.eval_js("document.getElementById('consoleOutput')?.textContent")
        print(f"  Syntax error run exit: {syntax_exit}")
        assert "SyntaxError" in syntax_out or "Error" in syntax_exit or "1" in syntax_exit, "Syntax error not reflected"

        snap9 = await browser.capture_screenshot("09_syntax_error_state.png")
        print(f"  Captured screenshot: {snap9.name}")
        results["test_9_error_loading_states"] = "PASS"

        # TEST 10: Responsive Layout & Console Error Audit
        print("\n[TEST 10] Testing Responsive Layout and Console Error Audit")
        # Emulate Mobile
        await browser.send("Emulation.setDeviceMetricsOverride", {
            "width": 375,
            "height": 667,
            "deviceScaleFactor": 2,
            "mobile": True
        })
        await asyncio.sleep(0.8)
        snap10_mob = await browser.capture_screenshot("10_mobile_responsive.png")
        print(f"  Captured mobile screenshot: {snap10_mob.name}")

        # Reset to Desktop
        await browser.send("Emulation.clearDeviceMetricsOverride")
        await asyncio.sleep(0.5)

        # Check browser console logs for unhandled errors
        console_errors = [log for log in browser.console_logs if log["type"] in ("error",)]
        print(f"  Total console logs recorded: {len(browser.console_logs)}")
        print(f"  Console errors recorded: {len(console_errors)}")
        for err in console_errors:
            print(f"    [CONSOLE ERROR] {err['text']}")

        # Assert no severe JS application crashes
        assert len(console_errors) == 0, f"Encountered unexpected console errors: {console_errors}"
        results["test_10_responsive_and_console"] = "PASS"

    finally:
        await browser.close()

    print("\n" + "=" * 70)
    print("BROWSER E2E TEST SUMMARY")
    print("=" * 70)
    all_passed = True
    for test_name, status in results.items():
        print(f"  {test_name.ljust(35)}: {status}")
        if status != "PASS":
            all_passed = False

    assert all_passed, "One or more browser E2E tests failed!"
    print("\nALL 10 BROWSER E2E TESTS COMPLETED AND VERIFIED SUCCESSFULLY!")


if __name__ == "__main__":
    asyncio.run(run_browser_e2e_tests())
