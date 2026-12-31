/* =========================================================
   AI CODING ASSISTANT & CODE REVIEW AGENT
   Multi-Language IDE Controller (Python & Java)
========================================================== */

const API_HOST = (typeof window !== "undefined" && window.location && window.location.hostname) ? window.location.hostname : "127.0.0.1";
const API_BASE = (typeof window !== "undefined" && window.location && window.location.protocol ? window.location.protocol : "http:") + "//" + API_HOST + ":5000";
const API_URL = `${API_BASE}/analyze`;
const RUN_API_URL = `${API_BASE}/run`;

// Curated Preset Code Snippets
const SAMPLES = {
  clean_py: `def calculate_average(numbers):\n    if not numbers:\n        return 0\n    return sum(numbers) / len(numbers)\n\ndata = [10, 20, 30, 40, 50]\nprint(f"Average: {calculate_average(data)}")`,
  error_py: `x = 10\ny = 0\nprint(x / y)`,
  syntax_py: `def calculate():\n    print("Missing closing parenthesis"`,
  clean_java: `public class Main {\n    public static void main(String[] args) {\n        int a = 15;\n        int b = 3;\n        System.out.println("Result: " + (a / b));\n    }\n}`,
  error_java: `public class Main {\n    public static void main(String[] args) {\n        int a = 10;\n        int b = 0;\n        System.out.println(a / b);\n    }\n}`,
  comp_java: `public class Main {\n    public static void main(String[] args) {\n        int x = 42\n        System.out.println(x);\n    }\n}`
};

// DOM Elements: Header & Controls
const languageSelect = document.getElementById("languageSelect");
const sampleSelect = document.getElementById("sampleSelect");
const aiModeSelect = document.getElementById("aiModeSelect");
const aiModeDot = document.getElementById("aiModeDot");
const aiModeDisplay = document.getElementById("aiModeDisplay");
const aiModeStatusPill = document.getElementById("aiModeStatusPill");
const fileIcon = document.getElementById("fileIcon");
const fileName = document.getElementById("fileName");
const langPill = document.getElementById("langPill");
const staleBadge = document.getElementById("staleBadge");
const staleNotice = document.getElementById("staleNotice");
const sandboxStatusPill = document.getElementById("sandboxStatusPill");
const sandboxDot = document.getElementById("sandboxDot");
const sandboxStatusText = document.getElementById("sandboxStatusText");

// DOM Elements: Editor
const codeInput = document.getElementById("codeInput");
const lineNumbers = document.getElementById("lineNumbers");
const lineCount = document.getElementById("lineCount");
const runButton = document.getElementById("runButton");
const analyzeButton = document.getElementById("analyzeButton");
const loading = document.getElementById("loading");
const loadingMessage = document.getElementById("loadingMessage");

// DOM Elements: Tabs
const tabConsoleBtn = document.getElementById("tabConsoleBtn");
const tabReviewBtn = document.getElementById("tabReviewBtn");
const tabTutorBtn = document.getElementById("tabTutorBtn");
const tabFixBtn = document.getElementById("tabFixBtn");

const consoleBadge = document.getElementById("consoleBadge");
const issuesCountBadge = document.getElementById("issuesCountBadge");
const fixStatusBadge = document.getElementById("fixStatusBadge");

// DOM Elements: Panels
const panelConsole = document.getElementById("panelConsole");
const panelReview = document.getElementById("panelReview");
const panelTutor = document.getElementById("panelTutor");
const panelFix = document.getElementById("panelFix");

// DOM Elements: Terminal Console
const telemetryLang = document.getElementById("telemetryLang");
const telemetryStatus = document.getElementById("telemetryStatus");
const telemetryCode = document.getElementById("telemetryCode");
const consoleOutput = document.getElementById("consoleOutput");

// DOM Elements: Review Panel
const reviewSourceBadge = document.getElementById("reviewSourceBadge");
const summaryText = document.getElementById("summaryText");
const issuesList = document.getElementById("issuesList");
const positiveList = document.getElementById("positiveList");

// DOM Elements: Tutor Panel
const conceptBadge = document.getElementById("conceptBadge");
const explanationText = document.getElementById("explanationText");
const hintsAccordion = document.getElementById("hintsAccordion");
const nextStepText = document.getElementById("nextStepText");

// DOM Elements: Fix Panel
const fixExplanationText = document.getElementById("fixExplanationText");
const fixCodeContainer = document.getElementById("fixCodeContainer");
const fixedCodeView = document.getElementById("fixedCodeView");
const verificationContent = document.getElementById("verificationContent");

// State Management
let isBusy = false;
let activeIssueLine = null;
let currentProposedFix = null;
let lastAnalyzedCode = null;

/* =========================================================
   SANITIZATION & FORMATTING
========================================================== */
function escapeHtml(text) {
  if (text === null || text === undefined) return "";
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

/* =========================================================
   LANGUAGE & PRESET SWITCHING
========================================================== */
function handleLanguageChange() {
  const lang = languageSelect.value;
  if (lang === "java") {
    fileIcon.textContent = "☕";
    fileName.textContent = "Main.java";
    langPill.textContent = "Java 17";
    codeInput.placeholder = "Write or paste Java code here...";
    if (sampleSelect.value.endsWith("_py")) {
      sampleSelect.value = "clean_java";
      loadSampleSnippet();
    }
  } else {
    fileIcon.textContent = "🐍";
    fileName.textContent = "main.py";
    langPill.textContent = "Python 3.11";
    codeInput.placeholder = "Write or paste Python code here...";
    if (sampleSelect.value.endsWith("_java")) {
      sampleSelect.value = "clean_py";
      loadSampleSnippet();
    }
  }
  markClean();
  updateLineNumbers();
  updateLineCount();
}

function loadSampleSnippet() {
  const selectedKey = sampleSelect.value;
  if (SAMPLES[selectedKey]) {
    codeInput.value = SAMPLES[selectedKey];
    if (selectedKey.endsWith("_java") && languageSelect.value !== "java") {
      languageSelect.value = "java";
      handleLanguageChange();
    } else if (selectedKey.endsWith("_py") && languageSelect.value !== "python") {
      languageSelect.value = "python";
      handleLanguageChange();
    }
    activeIssueLine = null;
    markClean();
    updateLineNumbers();
    updateLineCount();
  }
}

function handleModeChange() {
  const mode = aiModeSelect ? aiModeSelect.value : "auto";
  if (aiModeDisplay) {
    aiModeDisplay.textContent = mode.charAt(0).toUpperCase() + mode.slice(1);
  }
  if (aiModeDot && aiModeStatusPill) {
    aiModeDot.className = `status-dot mode-${mode}`;
    aiModeStatusPill.className = `sandbox-pill mode-${mode}`;
  }
}

function clearCode() {
  codeInput.value = "";
  activeIssueLine = null;
  markClean();
  updateLineNumbers();
  updateLineCount();
  codeInput.focus();
}

function copyCode() {
  const code = codeInput.value;
  if (!code) return;
  navigator.clipboard.writeText(code).then(() => {
    alert("Code copied to clipboard!");
  }).catch(() => {
    // Fallback if clipboard API fails
    codeInput.select();
    document.execCommand("copy");
    alert("Code copied to clipboard!");
  });
}

/* =========================================================
   STALE STATE DETECTION
========================================================== */
function checkStaleState() {
  if (lastAnalyzedCode !== null && codeInput.value !== lastAnalyzedCode) {
    staleBadge.classList.remove("hidden");
    staleNotice.classList.remove("hidden");
  } else {
    staleBadge.classList.add("hidden");
    staleNotice.classList.add("hidden");
  }
}

function markClean() {
  lastAnalyzedCode = null;
  staleBadge.classList.add("hidden");
  staleNotice.classList.add("hidden");
}

/* =========================================================
   TAB SWITCHING
========================================================== */
function switchTab(tabKey) {
  const tabs = [
    { key: "console", btn: tabConsoleBtn, panel: panelConsole },
    { key: "review", btn: tabReviewBtn, panel: panelReview },
    { key: "tutor", btn: tabTutorBtn, panel: panelTutor },
    { key: "fix", btn: tabFixBtn, panel: panelFix }
  ];

  tabs.forEach(tab => {
    if (tab.key === tabKey) {
      tab.btn.classList.add("active");
      tab.btn.setAttribute("aria-selected", "true");
      tab.panel.classList.add("active");
    } else {
      tab.btn.classList.remove("active");
      tab.btn.setAttribute("aria-selected", "false");
      tab.panel.classList.remove("active");
    }
  });
}

/* =========================================================
   EDITOR GUTTER & LINE SYNC
========================================================== */
function updateLineCount() {
  const code = codeInput.value;
  const count = code.length === 0 ? 0 : code.split("\n").length;
  lineCount.textContent = `Lines: ${count}`;
}

function updateLineNumbers() {
  const lines = codeInput.value.split("\n").length;
  let html = "";
  for (let i = 1; i <= lines; i++) {
    const isActive = i === activeIssueLine;
    html += `<div class="${isActive ? "active-issue-line" : ""}">${i}</div>`;
  }
  lineNumbers.innerHTML = html;
  lineNumbers.scrollTop = codeInput.scrollTop;
}

function focusEditorLine(targetLine) {
  const lineNum = Number(targetLine);
  if (!Number.isInteger(lineNum) || lineNum < 1) return;

  const lines = codeInput.value.split("\n");
  if (lineNum > lines.length) return;

  const start = lines.slice(0, lineNum - 1).reduce((acc, curr) => acc + curr.length + 1, 0);
  const end = start + lines[lineNum - 1].length;

  codeInput.focus();
  codeInput.setSelectionRange(start, end);

  const lineHeight = 22;
  codeInput.scrollTop = Math.max(0, (lineNum - 1) * lineHeight - 50);

  activeIssueLine = lineNum;
  updateLineNumbers();
}

/* =========================================================
   CODE EXECUTION (/run)
========================================================== */
async function runCode() {
  if (isBusy) return;

  const code = codeInput.value;
  const language = languageSelect.value;

  if (!code.trim()) {
    alert("Please enter code before running.");
    return;
  }

  isBusy = true;
  switchTab("console");

  runButton.disabled = true;
  analyzeButton.disabled = true;
  runButton.innerHTML = `<span>Running...</span>`;

  telemetryLang.textContent = language === "java" ? "JAVA 17" : "PYTHON 3.11";
  telemetryStatus.textContent = "Status: Executing";
  telemetryStatus.className = "meta-pill";
  telemetryCode.textContent = "Exit: ...";
  consoleBadge.textContent = "Running";

  consoleOutput.innerHTML = `<span class="terminal-muted">Executing in ${escapeHtml(language.toUpperCase())} local subprocess runtime (not OS-sandboxed)...</span>\n`;

  function buildAuthHeaders(extra = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, extra);
    try {
      const token = (typeof localStorage !== "undefined" && localStorage.getItem("assistant_api_token")) || "";
      if (token && !headers.Authorization) {
        headers.Authorization = `Bearer ${token}`;
      }
    } catch (_err) {
      // Ignore storage access errors in restricted contexts
    }
    return headers;
  }

  try {
    const response = await fetch(RUN_API_URL, {
      method: "POST",
      headers: buildAuthHeaders(),
      body: JSON.stringify({ code, language })
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Sandbox execution failed.");
    }

    const runResult = data.run || data;
    const isSuccess = data.success === true;
    const exitCode = runResult.return_code !== undefined ? runResult.return_code : (runResult.exit_code !== undefined ? runResult.exit_code : (isSuccess ? 0 : 1));

    telemetryCode.textContent = `Exit: ${exitCode}`;
    telemetryStatus.textContent = isSuccess ? "Status: Success" : "Status: Non-Zero Exit";
    telemetryStatus.className = `meta-pill ${isSuccess ? "success" : "error"}`;
    consoleBadge.textContent = isSuccess ? "Exit 0" : "Exit " + exitCode;

    let outputHtml = `<div class="terminal-header">Container: ${escapeHtml(language).toUpperCase()} Sandbox [${isSuccess ? "SUCCESS" : "ERROR"}]</div>`;

    if (runResult.stdout) {
      outputHtml += `<div class="terminal-stdout">${escapeHtml(runResult.stdout)}</div>`;
    }

    if (runResult.stderr) {
      outputHtml += `<div class="terminal-stderr">${escapeHtml(runResult.stderr)}</div>`;
    }

    if (!runResult.stdout && !runResult.stderr) {
      outputHtml += `<span class="terminal-muted">(Process exited with no console output)</span>`;
    }

    consoleOutput.innerHTML = outputHtml;
  } catch (err) {
    telemetryStatus.textContent = "Status: Error";
    telemetryStatus.className = "meta-pill error";
    telemetryCode.textContent = "Exit: -";
    consoleBadge.textContent = "Error";
    consoleOutput.innerHTML = `<div class="terminal-stderr">Execution Error: ${escapeHtml(err.message)}</div>`;
  } finally {
    isBusy = false;
    runButton.disabled = false;
    analyzeButton.disabled = false;
    runButton.innerHTML = `
      <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
        <polygon points="5 3 19 12 5 21 5 3"></polygon>
      </svg>
      <span>Run Code</span>
    `;
  }
}

/* =========================================================
   CODE ANALYSIS (/analyze)
========================================================== */
async function analyzeCode() {
  if (isBusy) return;

  const code = codeInput.value;
  const language = languageSelect.value;
  const mode = aiModeSelect ? aiModeSelect.value : "auto";

  if (!code.trim()) {
    alert("Please enter code before analyzing.");
    return;
  }

  isBusy = true;
  runButton.disabled = true;
  analyzeButton.disabled = true;
  analyzeButton.innerHTML = `<span>Analyzing...</span>`;

  loadingMessage.textContent = language === "java"
    ? "Compiling Java & inspecting compiler diagnostics..."
    : "Parsing AST & checking Python diagnostics...";
  loading.classList.add("loading");

  try {
    let token = "";
    try {
      token = (typeof localStorage !== "undefined" && localStorage.getItem("assistant_api_token")) || "";
    } catch (_err) {
      token = "";
    }
    const headers = { "Content-Type": "application/json" };
    if (token) headers.Authorization = `Bearer ${token}`;
    const response = await fetch(API_URL, {
      method: "POST",
      headers,
      body: JSON.stringify({ code, language, mode })
    });

    const data = await response.json();

    if (!response.ok || !data.success) {
      throw new Error(data.error || "Analysis failed.");
    }

    // 1. Render Review
    renderReview(data.review, language, data.mode || mode);

    // 2. Render Tutor
    renderTutor(data.tutor);

    // 3. Render Fix & Verification
    renderFixAndVerification(data.fix, data.verification);

    // 4. Update Console stream
    if (data.evidence && data.evidence.runtime) {
      const rt = data.evidence.runtime;
      const isOk = rt.success === true;
      telemetryLang.textContent = language === "java" ? "JAVA 17" : "PYTHON 3.11";
      telemetryCode.textContent = `Exit: ${rt.exit_code ?? (isOk ? 0 : 1)}`;
      telemetryStatus.textContent = isOk ? "Status: Success" : "Status: Failed";
      telemetryStatus.className = `meta-pill ${isOk ? "success" : "error"}`;
      consoleBadge.textContent = isOk ? "Exit 0" : "Exit " + (rt.exit_code ?? 1);

      let conHtml = `<div class="terminal-header">Sandbox Telemetry [${escapeHtml(language).toUpperCase()}]:</div>`;
      if (rt.stdout) conHtml += `<div class="terminal-stdout">${escapeHtml(rt.stdout)}</div>`;
      if (rt.stderr) conHtml += `<div class="terminal-stderr">${escapeHtml(rt.stderr)}</div>`;
      if (!rt.stdout && !rt.stderr) conHtml += `<span class="terminal-muted">(No output)</span>`;
      consoleOutput.innerHTML = conHtml;
    }

    // Set last analyzed code and mark as clean
    lastAnalyzedCode = code;
    staleBadge.classList.add("hidden");
    staleNotice.classList.add("hidden");

    // Switch to Code Review tab
    switchTab("review");

  } catch (err) {
    alert(err.message || "Could not connect to analysis service.");
  } finally {
    isBusy = false;
    runButton.disabled = false;
    analyzeButton.disabled = false;
    analyzeButton.innerHTML = `
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="11" cy="11" r="8"></circle>
        <line x1="21" y1="21" x2="16.65" y2="16.65"></line>
      </svg>
      <span>Analyze &amp; Review</span>
    `;
    loading.classList.remove("loading");
  }
}

/* =========================================================
   RENDERERS: REVIEW, TUTOR, FIX
========================================================== */
function renderReview(review, language, mode) {
  if (!review) return;

  let sourceLabel = "Local Deterministic Engine";
  if (review.source === "gemini") {
    sourceLabel = "Gemini AI (Cloud)";
  } else if (review.source === "ollama") {
    sourceLabel = "Ollama AI (Local)";
  } else if (review.source === "local-fallback") {
    sourceLabel = "Local Rules (Fallback)";
  } else if (review.source === "local") {
    sourceLabel = "Local Rules Engine";
  }
  reviewSourceBadge.textContent = sourceLabel;
  summaryText.textContent = review.summary || "No review summary available.";

  const issues = review.issues || [];
  issuesCountBadge.textContent = issues.length;
  if (issues.length > 0) {
    issuesCountBadge.classList.remove("hidden");
  } else {
    issuesCountBadge.classList.add("hidden");
  }

  if (issues.length === 0) {
    issuesList.innerHTML = `<div class="empty-placeholder">No issues detected by the active checks.</div>`;
  } else {
    issuesList.innerHTML = issues.map(issue => {
      const severity = (issue.severity || "warning").toLowerCase();
      const line = issue.line;
      const isClickable = Number.isInteger(Number(line)) && Number(line) > 0;
      const icon = severity === "error" ? "❌" : (severity === "warning" ? "⚠️" : (severity === "system" ? "⚙️" : "ℹ️"));

      return `
        <div class="diagnostic-card ${severity}">
          <div class="diagnostic-card-header">
            <div class="diagnostic-badge-group">
              <span class="category-tag">${escapeHtml(issue.category || "Issue")}</span>
              <span class="severity-tag ${severity}">${icon} ${escapeHtml(severity.toUpperCase())}</span>
            </div>
            ${isClickable ? `<button class="diagnostic-line-link" type="button" onclick="focusEditorLine(${line})">📍 Line ${line}</button>` : ""}
          </div>
          <div class="diagnostic-message">${escapeHtml(issue.message || "Review observation")}</div>
          ${issue.suggestion ? `<div class="diagnostic-footer"><span>💡 Suggestion: ${escapeHtml(issue.suggestion)}</span></div>` : ""}
        </div>
      `;
    }).join("");
  }

  const positives = review.positive_points || [];
  if (positives.length === 0) {
    positiveList.innerHTML = `<div class="empty-placeholder">No positive observations logged.</div>`;
  } else {
    positiveList.innerHTML = positives.map(pt => `
      <div class="positive-card">
        <span>✓</span>
        <span>${escapeHtml(pt)}</span>
      </div>
    `).join("");
  }
}

function renderTutor(tutor) {
  if (!tutor) return;

  conceptBadge.textContent = tutor.concept || "Code Reasoning";
  explanationText.textContent = tutor.explanation || "No explanation available.";
  nextStepText.textContent = tutor.next_step || "Continue testing and refining your code.";

  const hints = tutor.hints || [];
  if (hints.length === 0) {
    hintsAccordion.innerHTML = `<div class="empty-placeholder">No hints required for this snippet.</div>`;
  } else {
    hintsAccordion.innerHTML = hints.map((hint, idx) => `
      <div class="hint-item">
        <div class="hint-step-label">Hint ${idx + 1}</div>
        <div class="hint-body">${escapeHtml(hint)}</div>
      </div>
    `).join("");
  }
}

function renderFixAndVerification(fix, verification) {
  const proposedCode = fix ? (fix.fixed_code || fix.proposed_code) : null;

  if (!fix || !proposedCode) {
    fixExplanationText.textContent = "No automated fix is available for this snippet. Consult the Beginner Tutor hints for guided manual correction.";
    fixCodeContainer.classList.add("hidden");
    fixStatusBadge.classList.add("hidden");
    currentProposedFix = null;
  } else {
    currentProposedFix = proposedCode;
    fixExplanationText.textContent = fix.explanation || "Automated safe repair proposal:";
    fixedCodeView.textContent = proposedCode;
    fixCodeContainer.classList.remove("hidden");
    fixStatusBadge.classList.remove("hidden");
    fixStatusBadge.textContent = "Fix Available";
  }

  if (!verification) {
    verificationContent.innerHTML = `<div class="empty-placeholder">No automated fix was generated, so fix re-verification was not required.</div>`;
  } else {
    const isPassed = verification.success === true;
    fixStatusBadge.textContent = isPassed ? "Verified" : "Fix Failed";
    fixStatusBadge.className = `tab-pill ${isPassed ? "success" : "alert"}`;

    let vHtml = `
      <div class="verification-status-banner ${isPassed ? "success" : "failed"}">
        ${isPassed ? "✅ Verified — Proposed fix compiled and executed cleanly in sandbox (Exit 0)" : "❌ Re-verification Failed in Sandbox"}
      </div>
    `;

    if (verification.details && verification.details.length > 0) {
      vHtml += `<div class="verification-checklist">`;
      verification.details.forEach(d => {
        vHtml += `<div>• ${escapeHtml(d)}</div>`;
      });
      vHtml += `</div>`;
    }

    if (verification.errors && verification.errors.length > 0) {
      vHtml += `<div class="verification-checklist error">`;
      verification.errors.forEach(e => {
        vHtml += `<div>⚠️ ${escapeHtml(e)}</div>`;
      });
      vHtml += `</div>`;
    }

    verificationContent.innerHTML = vHtml;
  }
}

function applyFixedCode() {
  if (currentProposedFix) {
    codeInput.value = currentProposedFix;
    markClean();
    updateLineNumbers();
    updateLineCount();
    alert("Proposed fix applied to editor!");
  }
}

/* =========================================================
   EDITOR EVENTS & SMART INDENTATION
========================================================== */
codeInput.addEventListener("input", () => {
  updateLineCount();
  updateLineNumbers();
  checkStaleState();
});

codeInput.addEventListener("scroll", () => {
  lineNumbers.scrollTop = codeInput.scrollTop;
});

// Smart Tab and Enter Indentation
codeInput.addEventListener("keydown", function(e) {
  // Global Shortcut: Ctrl+Enter or Cmd+Enter to Run Code
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    runCode();
    return;
  }

  // Tab Key Indentation
  if (e.key === "Tab") {
    e.preventDefault();
    const start = this.selectionStart;
    const end = this.selectionEnd;

    if (e.shiftKey) {
      // Unindent 4 spaces
      const val = this.value;
      const lineStart = val.lastIndexOf("\n", start - 1) + 1;
      const lineText = val.slice(lineStart, start);
      if (lineText.startsWith("    ")) {
        this.value = val.slice(0, lineStart) + val.slice(lineStart + 4);
        this.selectionStart = Math.max(start - 4, lineStart);
        this.selectionEnd = Math.max(end - 4, lineStart);
      }
    } else {
      // Indent 4 spaces
      this.value = this.value.slice(0, start) + "    " + this.value.slice(end);
      this.selectionStart = start + 4;
      this.selectionEnd = start + 4;
    }
    updateLineCount();
    updateLineNumbers();
    checkStaleState();
    return;
  }

  // Enter Key Smart Indentation
  if (e.key === "Enter") {
    const start = this.selectionStart;
    const beforeCursor = this.value.slice(0, start);
    const currentLine = beforeCursor.split("\n").pop();
    const match = currentLine.match(/^\s*/);
    let indent = match ? match[0] : "";

    const trimmed = currentLine.trimEnd();
    // Python colon or Java open-brace triggers extra indentation
    if (trimmed.endsWith(":") || trimmed.endsWith("{")) {
      indent += "    ";
    }

    e.preventDefault();
    const insertion = "\n" + indent;
    this.value = this.value.slice(0, start) + insertion + this.value.slice(this.selectionEnd);
    this.selectionStart = start + insertion.length;
    this.selectionEnd = start + insertion.length;

    updateLineCount();
    updateLineNumbers();
    checkStaleState();
  }
});

/* =========================================================
   BACKEND HEALTH & TELEMETRY PROBING
========================================================== */
async function checkHealth() {
  try {
    const response = await fetch(`${API_BASE}/health`);
    if (!response.ok) throw new Error("Health check returned non-200");
    const data = await response.json();
    const execRt = data.execution_runtime || {};
    const isSandboxAvailable = Boolean(
      execRt.python_available || execRt.java_available || (data.docker_sandbox && data.docker_sandbox.available === true)
    );

    if (sandboxStatusPill && sandboxDot && sandboxStatusText) {
      if (isSandboxAvailable) {
        sandboxStatusPill.className = "sandbox-pill";
        sandboxDot.className = "status-dot online";
        sandboxStatusText.textContent = "Active";
        sandboxStatusPill.title = "Security isolation: --network none, --read-only rootfs, non-root user (Docker Active)";
      } else {
        sandboxStatusPill.className = "sandbox-pill alert";
        sandboxDot.className = "status-dot offline";
        sandboxStatusText.textContent = "Unavailable";
        sandboxStatusPill.title = "Docker daemon is unavailable on host. Execution sandbox is offline.";
      }
    }
  } catch (err) {
    if (sandboxStatusPill && sandboxDot && sandboxStatusText) {
      sandboxStatusPill.className = "sandbox-pill alert";
      sandboxDot.className = "status-dot offline";
      sandboxStatusText.textContent = "Offline";
      sandboxStatusPill.title = "Could not connect to API service on port 5000.";
    }
  }
}

/* =========================================================
   INITIALIZATION
========================================================== */
window.addEventListener("DOMContentLoaded", () => {
  updateLineCount();
  updateLineNumbers();
  checkHealth();
});
