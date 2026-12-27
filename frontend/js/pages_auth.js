/* Module 0: Login, Registration, Forgot Password & Reset Password UI */
window.AuthUI = {
  view: "login", // login | register | forgot | reset
  prefillToken: "",

  _logoSvg() {
    return `
      <svg viewBox="0 0 36 36" fill="none">
        <rect width="36" height="36" rx="11" fill="url(#authLogoGrad)"/>
        <path d="M18 8L27 13L18 18L9 13L18 8Z" fill="#fff"/>
        <path d="M12 16.5V22.5C12 24.5 14.7 26.5 18 26.5C21.3 26.5 24 24.5 24 22.5V16.5L18 19.8L12 16.5Z" fill="#E9D5FF"/>
        <circle cx="27" cy="21" r="2.2" fill="#FDE047"/>
        <defs>
          <linearGradient id="authLogoGrad" x1="0" y1="0" x2="36" y2="36">
            <stop stop-color="#7C3AED"/>
            <stop offset="1" stop-color="#4F46E5"/>
          </linearGradient>
        </defs>
      </svg>
    `;
  },

  _shell(formHtml) {
    return `
      <div class="auth-container">
        <div class="auth-brand-panel">
          <div>
            <div class="auth-logo-row">
              ${this._logoSvg()}
              <div>
                <div class="auth-logo-name">SmartLecture</div>
                <div class="auth-logo-tag">Accessibility Assistant</div>
              </div>
            </div>
            <div class="auth-hero-copy">
              <h2>Understand faster with AI-powered visual learning.</h2>
              <p>Upload your PDF notes or slides and transform them into interactive mind maps, flowcharts, comparison tables, flashcards, and source-grounded explanations.</p>
            </div>
          </div>
          <div class="auth-feature-list">
            <div class="auth-feature-item">🧠 Interactive Mind Maps & Flowcharts</div>
            <div class="auth-feature-item">🤖 Source-Grounded AI Learning Assistant</div>
            <div class="auth-feature-item">🔒 Private, User-Specific Study Workspace</div>
          </div>
        </div>
        <div class="auth-form-panel">
          ${formHtml}
        </div>
      </div>
    `;
  },

  _wirePasswordToggles(root) {
    root.querySelectorAll("[data-toggle-pw]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const input = root.querySelector(`#${btn.dataset.togglePw}`);
        if (!input) return;
        const isHidden = input.type === "password";
        input.type = isHidden ? "text" : "password";
        btn.textContent = isHidden ? "🙈" : "👁️";
        btn.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
      });
    });
  },

  show(view = "login", alert = null) {
    this.view = view;
    const screen = document.getElementById("authScreen");
    const appShell = document.getElementById("appShell");
    if (appShell) appShell.classList.add("hidden");
    if (screen) screen.classList.remove("hidden");

    const alertHtml = alert
      ? `<div class="auth-alert ${UI.esc(alert.type)}">${UI.esc(alert.message)}${alert.token ? `<div class="token-box">Reset Token: ${UI.esc(alert.token)}</div>` : ""}</div>`
      : "";

    if (view === "login") {
      screen.innerHTML = this._shell(`
        <h2 class="auth-form-title">Welcome back!</h2>
        <p class="auth-form-sub">Sign in to access your private visual study workspace.</p>
        ${alertHtml}
        <form id="loginForm" novalidate>
          <div class="form-group">
            <label class="form-label" for="loginEmail">Email Address</label>
            <input type="email" id="loginEmail" class="input" placeholder="you@university.edu" required autocomplete="email" />
          </div>
          <div class="form-group">
            <label class="form-label" for="loginPassword">Password</label>
            <div class="password-wrap">
              <input type="password" id="loginPassword" class="input" placeholder="Enter your password" required autocomplete="current-password" />
              <button type="button" class="pw-toggle-btn" data-toggle-pw="loginPassword" aria-label="Show password">👁️</button>
            </div>
          </div>
          <div class="auth-links-row">
            <span class="text-muted">Secure session active</span>
            <button type="button" class="auth-link" id="goForgotBtn">Forgot password?</button>
          </div>
          <button type="submit" class="btn btn-primary" style="width:100%;" id="loginSubmitBtn">Log In</button>
        </form>
        <div class="auth-switch">
          Don't have an account? <button type="button" class="auth-link" id="goRegisterBtn">Create account</button>
        </div>
      `);
      this._wirePasswordToggles(screen);
      screen.querySelector("#goRegisterBtn").addEventListener("click", () => this.show("register"));
      screen.querySelector("#goForgotBtn").addEventListener("click", () => this.show("forgot"));
      screen.querySelector("#loginForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const email = screen.querySelector("#loginEmail").value.trim();
        const password = screen.querySelector("#loginPassword").value;
        if (!email || !password) {
          this.show("login", { type: "error", message: "Please enter both your email and password." });
          return;
        }
        const btn = screen.querySelector("#loginSubmitBtn");
        btn.disabled = true;
        btn.innerHTML = `<span class="spinner"></span> Signing in...`;
        try {
          const res = await API.post("/api/auth/login", { email, password });
          API.setToken(res.token);
          UI.toast(`Welcome back, ${res.user.name}!`, "success");
          await App.onAuthenticated(res.user);
        } catch (err) {
          this.show("login", { type: "error", message: err.message });
        }
      });
      return;
    }

    if (view === "register") {
      screen.innerHTML = this._shell(`
        <h2 class="auth-form-title">Create your account</h2>
        <p class="auth-form-sub">Start turning boring notes into interactive visual learning.</p>
        ${alertHtml}
        <form id="registerForm" novalidate>
          <div class="form-group">
            <label class="form-label" for="regName">Full Name</label>
            <input type="text" id="regName" class="input" placeholder="e.g., Priya Sharma" required autocomplete="name" />
          </div>
          <div class="form-group">
            <label class="form-label" for="regEmail">Email Address</label>
            <input type="email" id="regEmail" class="input" placeholder="you@university.edu" required autocomplete="email" />
          </div>
          <div class="form-group">
            <label class="form-label" for="regPassword">Password</label>
            <div class="password-wrap">
              <input type="password" id="regPassword" class="input" placeholder="Min 8 characters, letters & numbers" required autocomplete="new-password" />
              <button type="button" class="pw-toggle-btn" data-toggle-pw="regPassword" aria-label="Show password">👁️</button>
            </div>
          </div>
          <div class="form-group">
            <label class="form-label" for="regConfirm">Confirm Password</label>
            <div class="password-wrap">
              <input type="password" id="regConfirm" class="input" placeholder="Re-enter your password" required autocomplete="new-password" />
              <button type="button" class="pw-toggle-btn" data-toggle-pw="regConfirm" aria-label="Show password">👁️</button>
            </div>
          </div>
          <button type="submit" class="btn btn-primary" style="width:100%;margin-top:6px;" id="regSubmitBtn">Create Account</button>
        </form>
        <div class="auth-switch">
          Already have an account? <button type="button" class="auth-link" id="goLoginBtn">Log in</button>
        </div>
      `);
      this._wirePasswordToggles(screen);
      screen.querySelector("#goLoginBtn").addEventListener("click", () => this.show("login"));
      screen.querySelector("#registerForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const name = screen.querySelector("#regName").value.trim();
        const email = screen.querySelector("#regEmail").value.trim();
        const password = screen.querySelector("#regPassword").value;
        const confirm_password = screen.querySelector("#regConfirm").value;

        if (name.length < 2) return this.show("register", { type: "error", message: "Please enter your full name." });
        if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return this.show("register", { type: "error", message: "Please enter a valid email address." });
        if (password.length < 8) return this.show("register", { type: "error", message: "Password must be at least 8 characters long." });
        if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) return this.show("register", { type: "error", message: "Password must include at least one letter and one number." });
        if (password !== confirm_password) return this.show("register", { type: "error", message: "Passwords do not match." });

        const btn = screen.querySelector("#regSubmitBtn");
        btn.disabled = true;
        btn.innerHTML = `<span class="spinner"></span> Creating account...`;
        try {
          const res = await API.post("/api/auth/register", { name, email, password, confirm_password });
          API.setToken(res.token);
          UI.toast("Account created! Welcome to SmartLecture!", "success");
          await App.onAuthenticated(res.user);
        } catch (err) {
          this.show("register", { type: "error", message: err.message });
        }
      });
      return;
    }

    if (view === "forgot") {
      screen.innerHTML = this._shell(`
        <h2 class="auth-form-title">Forgot password?</h2>
        <p class="auth-form-sub">Enter your registered email to generate a secure password reset token.</p>
        ${alertHtml}
        <form id="forgotForm" novalidate>
          <div class="form-group">
            <label class="form-label" for="forgotEmail">Registered Email</label>
            <input type="email" id="forgotEmail" class="input" placeholder="you@university.edu" required />
          </div>
          <button type="submit" class="btn btn-primary" style="width:100%;" id="forgotSubmitBtn">Generate Reset Token</button>
        </form>
        <div class="auth-switch">
          Have a token? <button type="button" class="auth-link" id="goResetBtn">Reset password</button> •
          <button type="button" class="auth-link" id="backLoginBtn">Back to login</button>
        </div>
      `);
      screen.querySelector("#backLoginBtn").addEventListener("click", () => this.show("login"));
      screen.querySelector("#goResetBtn").addEventListener("click", () => this.show("reset"));
      screen.querySelector("#forgotForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const email = screen.querySelector("#forgotEmail").value.trim();
        if (!email) return this.show("forgot", { type: "error", message: "Please enter your email address." });
        try {
          const res = await API.post("/api/auth/forgot-password", { email });
          this.prefillToken = res.reset_token || "";
          if (res.reset_token) {
            this.show("reset", { type: "info", message: res.message, token: res.reset_token });
          } else {
            this.show("forgot", { type: "info", message: res.message });
          }
        } catch (err) {
          this.show("forgot", { type: "error", message: err.message });
        }
      });
      return;
    }

    // Reset password view
    screen.innerHTML = this._shell(`
      <h2 class="auth-form-title">Reset your password</h2>
      <p class="auth-form-sub">Paste your reset token and choose a strong new password.</p>
      ${alertHtml}
      <form id="resetForm" novalidate>
        <div class="form-group">
          <label class="form-label" for="resetToken">Reset Token</label>
          <input type="text" id="resetToken" class="input" placeholder="Paste your reset token" value="${UI.esc(this.prefillToken)}" required />
        </div>
        <div class="form-group">
          <label class="form-label" for="resetNewPw">New Password</label>
          <div class="password-wrap">
            <input type="password" id="resetNewPw" class="input" placeholder="Min 8 characters, letters & numbers" required />
            <button type="button" class="pw-toggle-btn" data-toggle-pw="resetNewPw" aria-label="Show password">👁️</button>
          </div>
        </div>
        <div class="form-group">
          <label class="form-label" for="resetConfirmPw">Confirm New Password</label>
          <div class="password-wrap">
            <input type="password" id="resetConfirmPw" class="input" placeholder="Re-enter new password" required />
            <button type="button" class="pw-toggle-btn" data-toggle-pw="resetConfirmPw" aria-label="Show password">👁️</button>
          </div>
        </div>
        <button type="submit" class="btn btn-primary" style="width:100%;" id="resetSubmitBtn">Reset Password</button>
      </form>
      <div class="auth-switch">
        <button type="button" class="auth-link" id="backToLoginBtn">← Back to login</button>
      </div>
    `);
    this._wirePasswordToggles(screen);
    screen.querySelector("#backToLoginBtn").addEventListener("click", () => this.show("login"));
    screen.querySelector("#resetForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const token = screen.querySelector("#resetToken").value.trim();
      const new_password = screen.querySelector("#resetNewPw").value;
      const confirm_password = screen.querySelector("#resetConfirmPw").value;
      if (!token) return this.show("reset", { type: "error", message: "Please paste your reset token." });
      if (new_password !== confirm_password) return this.show("reset", { type: "error", message: "Passwords do not match." });
      try {
        const res = await API.post("/api/auth/reset-password", { token, new_password, confirm_password });
        this.prefillToken = "";
        this.show("login", { type: "success", message: res.message });
      } catch (err) {
        this.show("reset", { type: "error", message: err.message });
      }
    });
  },
};
