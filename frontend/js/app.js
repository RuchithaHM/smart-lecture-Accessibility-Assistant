/* Main SPA Controller */
window.App = {
  state: {
    page: "home",
    subjectId: null,
    moduleId: null,
    topicId: null,
    subjects: [],
    user: null,
  },

  meta: {
    home: { title: "Home Dashboard", sub: "Your visual AI learning hub" },
    learning: { title: "My Learning", sub: "Upload notes, slides & optional lecture recordings" },
    studio: { title: "Visual Learning Studio", sub: "Interactive mind maps, diagrams, formulas & exam answers" },
    chat: { title: "AI Learning Assistant", sub: "Ask doubts grounded in your uploaded materials" },
    revision: { title: "Revision Room", sub: "Active recall, flashcards & practice quizzes" },
    progress: { title: "Learning Progress", sub: "Real analytics from your study activity" },
    profile: { title: "Profile & Streaks", sub: "Daily streak, XP level, learning titles & earned badges" },
    settings: { title: "Settings", sub: "Theme, preferences & local AI status" },
  },

  async init() {
    const savedTheme = localStorage.getItem("slaa_theme") || "light";
    this.applyTheme(savedTheme);

    document.querySelectorAll(".nav-item[data-page]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.navigate(btn.dataset.page);
        this.closeMobileMenu();
      });
    });

    document.getElementById("mobileMenuBtn").addEventListener("click", () => {
      document.getElementById("sidebar").classList.add("open");
      document.getElementById("sidebarOverlay").classList.add("open");
    });
    document.getElementById("sidebarOverlay").addEventListener("click", () => this.closeMobileMenu());
    document.getElementById("sidebarThemeToggle").addEventListener("click", () => this.toggleTheme());
    document.getElementById("sidebarLogoutBtn").addEventListener("click", () => this.logout());
    document.getElementById("quickUploadBtn").addEventListener("click", () => this.navigate("learning"));

    document.getElementById("globalSubjectSelect").addEventListener("change", (e) => {
      this.state.subjectId = e.target.value ? Number(e.target.value) : null;
      this.navigate(this.state.page);
    });

    document.getElementById("modalClose").addEventListener("click", () => UI.closeModal());
    document.getElementById("modalBackdrop").addEventListener("click", (e) => {
      if (e.target.id === "modalBackdrop") UI.closeModal();
    });

    // Gate main dashboard behind real backend session verification
    try {
      const me = await API.get("/api/auth/me");
      await this.onAuthenticated(me.user);
    } catch (_err) {
      API.setToken("");
      AuthUI.show("login");
    }
  },

  async onAuthenticated(user) {
    this.state.user = user;
    this.state.subjectId = null;
    if (user.dark_mode) this.applyTheme("dark");

    const nameEl = document.getElementById("sidebarUserName");
    const emailEl = document.getElementById("sidebarUserEmail");
    const avatarEl = document.getElementById("userAvatar");
    if (nameEl) nameEl.textContent = user.name || "Student";
    if (emailEl) emailEl.textContent = user.email || "";
    if (avatarEl) avatarEl.textContent = (user.name || "S").charAt(0).toUpperCase();

    document.getElementById("authScreen").classList.add("hidden");
    document.getElementById("appShell").classList.remove("hidden");

    // Load student's chosen cosmetic theme & sync timezone safely
    try {
      const g = await API.get("/api/gamification/summary");
      if (g.profile && g.profile.selected_theme) {
        this.applyAccentTheme(g.profile.selected_theme);
      }
      if (g.profile && g.profile.avatar_emoji && avatarEl && !g.profile.avatar_url) {
        avatarEl.textContent = g.profile.avatar_emoji;
      }
    } catch (_e) {}

    await this.refreshSubjects();
    await this.navigate("home");
  },

  applyAccentTheme(themeId) {
    document.documentElement.setAttribute("data-accent", themeId || "lavender");
    localStorage.setItem("slaa_accent", themeId || "lavender");
  },

  async logout() {
    try {
      await API.post("/api/auth/logout");
    } catch (_e) {}
    API.setToken("");
    this.state.user = null;
    this.state.subjectId = null;
    this.state.subjects = [];
    AuthUI.show("login", { type: "success", message: "You have been logged out securely." });
  },

  closeMobileMenu() {
    document.getElementById("sidebar").classList.remove("open");
    document.getElementById("sidebarOverlay").classList.remove("open");
  },

  applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("slaa_theme", theme);
    const icon = document.getElementById("themeIcon");
    const label = document.getElementById("themeLabel");
    if (icon) icon.textContent = theme === "dark" ? "☀️" : "🌙";
    if (label) label.textContent = theme === "dark" ? "Light Mode" : "Dark Mode";
  },

  toggleTheme() {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    this.applyTheme(next);
    if (this.state.page === "home" || this.state.page === "progress") {
      this.navigate(this.state.page);
    }
  },

  async refreshSubjects() {
    try {
      const subjects = await API.get("/api/subjects");
      this.state.subjects = subjects;
      const sel = document.getElementById("globalSubjectSelect");
      if (sel) {
        const current = this.state.subjectId ? String(this.state.subjectId) : "";
        sel.innerHTML = `<option value="">All Subjects</option>` +
          subjects.map((s) => `<option value="${s.id}" ${String(s.id) === current ? "selected" : ""}>${UI.esc(s.name)}</option>`).join("");
      }
    } catch (_err) {
      // Ignore during initial boot
    }
  },

  selectSubjectAndGo(subjectId, page) {
    this.state.subjectId = subjectId;
    this.state.moduleId = null;
    this.state.topicId = null;
    const sel = document.getElementById("globalSubjectSelect");
    if (sel) sel.value = String(subjectId);
    this.navigate(page);
  },

  openTopic(subjectId, moduleId, topicId) {
    this.state.subjectId = subjectId;
    this.state.moduleId = moduleId || null;
    this.state.topicId = topicId || null;
    const sel = document.getElementById("globalSubjectSelect");
    if (sel) sel.value = String(subjectId);
    this.navigate("studio");
  },

  async navigate(page) {
    if (!window.Pages[page]) page = "home";
    this.state.page = page;

    document.querySelectorAll(".nav-item[data-page]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.page === page);
    });

    const m = this.meta[page] || this.meta.home;
    document.getElementById("topbarTitle").textContent = m.title;
    document.getElementById("topbarSubtitle").textContent = m.sub;

    const container = document.getElementById("pageContainer");
    container.innerHTML = `<div class="card"><div class="flex"><span class="spinner"></span> Loading...</div></div>`;
    try {
      await window.Pages[page](container);
    } catch (err) {
      container.innerHTML = `<div class="card"><h3>Something went wrong</h3><p class="text-muted">${UI.esc(err.message)}</p></div>`;
    }
  },
};

document.addEventListener("DOMContentLoaded", () => window.App.init());
