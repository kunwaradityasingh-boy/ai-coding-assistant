/* Next-Gen Workspace Intelligence, Model Router & Developer Toolkit Controller */
(function () {
  const host = (typeof window !== "undefined" && window.location && window.location.hostname) || "127.0.0.1";
  const proto = (typeof window !== "undefined" && window.location && window.location.protocol) || "http:";
  const API = `${proto}//${host}:5000`;

  let activeWorkspaceId = null;
  const outEl = document.getElementById("ngOutput");
  if (!outEl) return;

  function show(title, payload) {
    outEl.textContent = `[${title}]\n` + JSON.stringify(payload, null, 2);
  }

  async function req(path, options) {
    const opts = Object.assign({}, options || {});
    const headers = Object.assign({}, opts.headers || {});
    try {
      const token = (typeof localStorage !== "undefined" && localStorage.getItem("assistant_api_token")) || "";
      if (token && !headers.Authorization) {
        headers.Authorization = `Bearer ${token}`;
      }
    } catch (_err) {
      // Ignore storage access errors in restricted contexts
    }
    opts.headers = headers;
    try {
      const resp = await fetch(`${API}${path}`, opts);
      return await resp.json();
    } catch (err) {
      return { success: false, error: String(err) };
    }
  }

  const regBtn = document.getElementById("ngRegisterBtn");
  if (regBtn) {
    regBtn.addEventListener("click", async () => {
      const rootPath = (document.getElementById("ngWorkspacePath")?.value || "").trim();
      if (!rootPath) return show("Error", { error: "Enter a local repository path." });
      const reg = await req("/api/workspaces", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ root_path: rootPath }),
      });
      if (!reg.success) return show("Register Failed", reg);
      activeWorkspaceId = reg.workspace.id;
      const idx = await req(`/api/workspaces/${activeWorkspaceId}/index`, { method: "POST" });
      show(`Indexed Workspace #${activeWorkspaceId}`, idx);
    });
  }

  const searchBtn = document.getElementById("ngSearchBtn");
  if (searchBtn) {
    searchBtn.addEventListener("click", async () => {
      if (!activeWorkspaceId) return show("Error", { error: "Register & index a workspace first." });
      const q = (document.getElementById("ngSearchInput")?.value || "").trim();
      const res = await req(`/api/workspaces/${activeWorkspaceId}/search?q=${encodeURIComponent(q)}&limit=6`);
      show("FTS5 Search Results", res);
    });
  }

  const capsBtn = document.getElementById("ngCapsBtn");
  if (capsBtn) {
    capsBtn.addEventListener("click", async () => show("Language Capabilities", await req("/api/toolkit/capabilities")));
  }

  const modelsBtn = document.getElementById("ngModelsBtn");
  if (modelsBtn) {
    modelsBtn.addEventListener("click", async () => show("Model Providers", await req("/api/models/status")));
  }

  const secBtn = document.getElementById("ngSecScanBtn");
  if (secBtn) {
    secBtn.addEventListener("click", async () => {
      const code = document.getElementById("codeInput")?.value || "";
      const language = document.getElementById("languageSelect")?.value || "python";
      show("Static Security Scan", await req("/api/toolkit/security", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code, language }),
      }));
    });
  }

  const qualBtn = document.getElementById("ngQualScanBtn");
  if (qualBtn) {
    qualBtn.addEventListener("click", async () => {
      const code = document.getElementById("codeInput")?.value || "";
      const language = document.getElementById("languageSelect")?.value || "python";
      show("Quality & Performance Hints", await req("/api/toolkit/quality", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code, language }),
      }));
    });
  }

  const saveTokenBtn = document.getElementById("ngSaveTokenBtn");
  if (saveTokenBtn) {
    saveTokenBtn.addEventListener("click", () => {
      const tokenEl = document.getElementById("ngApiTokenInput");
      const val = (tokenEl?.value || "").trim();
      if (!val) return show("Token", { error: "Enter a Bearer token first." });
      try {
        localStorage.setItem("assistant_api_token", val);
        if (tokenEl) tokenEl.value = "";
        show("Token Saved", { configured: true });
      } catch (err) {
        show("Token Error", { error: String(err) });
      }
    });
  }

  const clearTokenBtn = document.getElementById("ngClearTokenBtn");
  if (clearTokenBtn) {
    clearTokenBtn.addEventListener("click", () => {
      try {
        localStorage.removeItem("assistant_api_token");
        show("Token Cleared", { configured: false });
      } catch (err) {
        show("Token Error", { error: String(err) });
      }
    });
  }
})();
