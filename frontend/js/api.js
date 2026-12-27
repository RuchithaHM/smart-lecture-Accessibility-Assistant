/* API Client & UI Utility Helpers */
window.API = {
  tokenKey: "slaa_auth_token",

  getToken() {
    try { return localStorage.getItem(this.tokenKey) || ""; } catch (_e) { return ""; }
  },

  setToken(token) {
    try {
      if (token) localStorage.setItem(this.tokenKey, token);
      else localStorage.removeItem(this.tokenKey);
    } catch (_e) {}
  },

  async request(path, options = {}) {
    const cfg = { credentials: "same-origin", ...options };
    const headers = { ...(cfg.headers || {}) };
    const token = this.getToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;

    if (cfg.body && !(cfg.body instanceof FormData) && typeof cfg.body === "object") {
      headers["Content-Type"] = "application/json";
      cfg.body = JSON.stringify(cfg.body);
    }
    cfg.headers = headers;

    const resp = await fetch(path, cfg);
    let data = null;
    try {
      data = await resp.json();
    } catch (_e) {
      data = null;
    }

    if (resp.status === 401 && !path.startsWith("/api/auth/")) {
      this.setToken("");
      if (window.AuthUI) {
        window.AuthUI.show("login", { type: "error", message: "Your session expired. Please log in again." });
      }
      throw new Error((data && data.detail) || "Authentication required.");
    }

    if (!resp.ok) {
      const msg = (data && (data.detail || data.message)) || `Request failed (${resp.status})`;
      throw new Error(msg);
    }
    return data;
  },
  get(path) { return this.request(path, { method: "GET" }); },
  post(path, body) { return this.request(path, { method: "POST", body }); },
  put(path, body) { return this.request(path, { method: "PUT", body }); },
  del(path) { return this.request(path, { method: "DELETE" }); },
  upload(path, formData) { return this.request(path, { method: "POST", body: formData }); },
};

window.UI = {
  esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  },

  toast(message, type = "info") {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 250); }, 3400);
  },

  openModal(title, htmlContent) {
    document.getElementById("modalTitle").textContent = title;
    document.getElementById("modalBody").innerHTML = htmlContent;
    document.getElementById("modalBackdrop").classList.remove("hidden");
  },

  closeModal() {
    document.getElementById("modalBackdrop").classList.add("hidden");
  },

  formatBytes(bytes) {
    if (!bytes) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${(bytes / Math.pow(k, i)).toFixed(i > 0 ? 1 : 0)} ${sizes[i]}`;
  },

  formatTime(sec) {
    const total = Math.max(0, Math.floor(sec || 0));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  },

  renderMarkdown(md) {
    if (!md) return "";
    let html = this.esc(md);
    // Code spans
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    // Bold & italic
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");
    // Headings
    html = html.replace(/^####\s+(.+)$/gm, "<h4>$1</h4>");
    html = html.replace(/^###\s+(.+)$/gm, "<h3>$1</h3>");
    html = html.replace(/^##\s+(.+)$/gm, "<h3>$1</h3>");
    // Bullet & numbered lists
    const lines = html.split("\n");
    const out = [];
    let inUl = false;
    let inOl = false;
    const closeLists = () => {
      if (inUl) { out.push("</ul>"); inUl = false; }
      if (inOl) { out.push("</ol>"); inOl = false; }
    };
    for (const line of lines) {
      const ul = line.match(/^\s*[-*•]\s+(.+)$/);
      const ol = line.match(/^\s*\d+\.\s+(.+)$/);
      if (ul) {
        if (inOl) { out.push("</ol>"); inOl = false; }
        if (!inUl) { out.push("<ul>"); inUl = true; }
        out.push(`<li>${ul[1]}</li>`);
      } else if (ol) {
        if (inUl) { out.push("</ul>"); inUl = false; }
        if (!inOl) { out.push("<ol>"); inOl = true; }
        out.push(`<li>${ol[1]}</li>`);
      } else {
        closeLists();
        const trimmed = line.trim();
        if (!trimmed) continue;
        if (trimmed.startsWith("<h3>") || trimmed.startsWith("<h4>")) {
          out.push(trimmed);
        } else {
          out.push(`<p>${trimmed}</p>`);
        }
      }
    }
    closeLists();
    return out.join("");
  },
};
