# USER GUIDE: AI CODING ASSISTANT & CODE REVIEW AGENT

Welcome to the **AI Coding Assistant & Code Review Agent**! This guide explains how to use the dashboard, run your code safely, get intelligent reviews, automatically fix errors, and learn programming concepts with the built-in tutor.

---

## 1. Quick Start

### Starting the Web Dashboard
1. Ensure the API server and Dashboard server are running (see [Deployment Guide](DEPLOYMENT_GUIDE.md)).
2. Open your web browser and navigate to:
   ```
   http://127.0.0.1:5001
   ```
3. You will see the AI Coding Assistant workspace.

---

## 2. Main Interface Features

```
+-------------------------------------------------------------------+
|  [Logo] AI Coding Assistant    [Language: Python v]  [Mode: Auto v] |
+-------------------------------------------------------------------+
|  CODE EDITOR                                                      |
|  1 | x = 10                                                      |
|  2 | y = 0                                                       |
|  3 | print(x / y)                                                |
|                                                                   |
|  [ > Run Code ]   [ * Analyze & Review ]                          |
+-------------------------------------------------------------------+
|  TABS: [ Review Findings ]  [ Code Fix ]  [ Tutor ]  [ Telemetry ]|
|                                                                   |
|  Runtime Error Detected: ZeroDivisionError                        |
|  Line 3: Cannot divide 10 by 0                                    |
+-------------------------------------------------------------------+
```

### 1. Language Selector
- **Python:** Full AST analysis, Flake8 style checking, syntax error diagnostics, runtime sandboxing (`python:3.11-alpine`).
- **Java:** Compiler verification, javac diagnostics, runtime sandboxing (`eclipse-temurin:17-jdk`).

### 2. Review Modes
- **Auto (Recommended):** Uses Google Gemini if configured; automatically falls back to local Ollama (`qwen2.5:3b`) or deterministic rules.
- **Offline (Air-Gapped):** Guarantees zero cloud requests. All analysis and reviews run strictly through local Ollama or built-in AST rules.
- **Online (Cloud):** Direct high-accuracy analysis using Google Gemini. If the cloud service is unreachable, returns an explicit error.

---

## 3. Step-by-Step Workflows

### Running Code in the Sandbox
1. Type or paste your code into the editor.
2. Click the green **Run Code** button.
3. The code is sent to an ephemeral, network-isolated Docker container.
4. Output (stdout/stderr) appears immediately in the telemetry tab with exact exit codes and execution times.

### Analyzing Code & Reviewing Issues
1. Click the blue **Analyze & Review** button.
2. The agent executes static checks, runs the code, extracts failure evidence, and queries the review engine.
3. Review results appear categorized by severity:
   - **Error (Red):** Critical syntax or runtime crashes.
   - **Warning (Yellow):** Potential bugs or unhandled edge cases.
   - **Info (Blue):** Code style or best-practice suggestions.

### Applying Verified Fixes
1. Switch to the **Code Fix** tab.
2. If the bug has an automatic repair available (e.g. Division by Zero), the agent displays the proposed fixed code.
3. The agent automatically executes the fix in the sandbox to **verify** that the bug is resolved before recommending it to you.
4. Click **Apply Fix** to insert the corrected code into your editor.

### Learning with the Beginner Tutor
1. Switch to the **Tutor** tab.
2. Read the beginner-friendly conceptual explanation of why the error happened.
3. Review the Socratic hints and practical tips to prevent the error in the future.
