/* Module 8: Learning Progress Analytics & Settings */
window.Pages = window.Pages || {};

window.Pages.progress = async function (container) {
  const data = await API.get("/api/analytics");
  const t = data.totals || {};

  container.innerHTML = `
    <section class="grid grid-4 mb-3">
      <div class="card stat-card"><div class="stat-icon">📚</div><div><div class="stat-value">${t.subjects || 0}</div><div class="stat-label">Subjects Uploaded</div></div></div>
      <div class="card stat-card"><div class="stat-icon" style="background:#DBEAFE;color:#2563EB;">🎯</div><div><div class="stat-value">${t.average_quiz_score || 0}%</div><div class="stat-label">Avg Quiz Score</div></div></div>
      <div class="card stat-card"><div class="stat-icon" style="background:#D1FAE5;color:#059669;">🃏</div><div><div class="stat-value">${t.flashcards_mastered || 0} / ${t.flashcards_total || 0}</div><div class="stat-label">Flashcards Mastered</div></div></div>
      <div class="card stat-card"><div class="stat-icon" style="background:#FEF3C7;color:#D97706;">⏱️</div><div><div class="stat-value">${t.completed_sessions || 0}</div><div class="stat-label">Learning Sessions</div></div></div>
    </section>

    <section class="grid grid-2 mb-3">
      <div class="card">
        <div class="card-header"><h3 class="card-title">Subject-Wise Topic Progress</h3></div>
        ${(data.subject_progress || []).length
          ? `<div style="height:260px;"><canvas id="progSubjChart"></canvas></div>`
          : `<div class="empty-state"><p>Upload materials to see real subject progress.</p></div>`}
      </div>
      <div class="card">
        <div class="card-header"><h3 class="card-title">Quiz Performance Trend</h3></div>
        ${(data.quiz_trend || []).length
          ? `<div style="height:260px;"><canvas id="progQuizChart"></canvas></div>`
          : `<div class="empty-state"><p>Complete a practice quiz in Revision Room to track score trends.</p></div>`}
      </div>
    </section>

    <section class="grid grid-2">
      <div class="card">
        <div class="card-header"><h3 class="card-title">Activity Breakdown</h3></div>
        ${Object.keys(data.activity_counts || {}).length
          ? `<div style="height:240px;"><canvas id="progActChart"></canvas></div>`
          : `<div class="empty-state"><p>No study activities recorded yet.</p></div>`}
      </div>
      <div class="card">
        <div class="card-header"><h3 class="card-title">Frequently Revisited Topics</h3></div>
        ${(data.frequently_revisited || []).length
          ? `<div class="item-list">${data.frequently_revisited.map((ft) => `
              <div class="item-row">
                <div class="item-row-main">
                  <div class="item-row-title">${UI.esc(ft.title)}</div>
                  <div class="progress-bar mt-1"><div class="progress-fill" style="width:${Math.min(100, ft.mastery_score)}%"></div></div>
                </div>
                <span class="badge badge-purple">${ft.study_count} visit(s) • ${ft.mastery_score}% mastery</span>
              </div>`).join("")}</div>`
          : `<div class="empty-state"><p>Topics you study repeatedly will appear here with mastery bars.</p></div>`}
      </div>
    </section>
  `;

  Charts.renderSubjectProgressBar("progSubjChart", data.subject_progress || []);
  Charts.renderQuizTrendLine("progQuizChart", data.quiz_trend || []);
  Charts.renderActivityDoughnut("progActChart", data.activity_counts || {});
};

window.Pages.settings = async function (container) {
  const settings = await API.get("/api/settings");
  const caps = settings.capabilities || {};
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";

  const tools = caps.tools || [];
  const badgeFor = (status) => {
    if (status === "ready") return `<span class="badge badge-success">✓ Ready</span>`;
    if (status === "installed") return `<span class="badge badge-warning">Installed (Setup Needed)</span>`;
    if (status === "error") return `<span class="badge badge-danger">Error</span>`;
    return `<span class="badge badge-muted">Not Installed</span>`;
  };

  container.innerHTML = `
    <div class="grid grid-2 mb-3">
      <div class="card">
        <h3 class="card-title mb-2">Appearance & Study Preferences</h3>
        <div class="form-group">
          <label class="form-label">Student Display Name</label>
          <input type="text" id="setName" class="input" value="${UI.esc(settings.name || "Student")}" />
        </div>
        <div class="form-group">
          <label class="form-label">Default Explanation Mode</label>
          <select id="setPrefMode" class="select">
            <option value="simple" ${settings.preferred_mode === "simple" ? "selected" : ""}>Simple (Beginner-Friendly)</option>
            <option value="detailed" ${settings.preferred_mode === "detailed" ? "selected" : ""}>Detailed (Technical)</option>
            <option value="exam" ${settings.preferred_mode === "exam" ? "selected" : ""}>Exam-Oriented</option>
            <option value="quick" ${settings.preferred_mode === "quick" ? "selected" : ""}>Quick Revision</option>
          </select>
        </div>
        <div class="item-row mb-2">
          <div>
            <div class="item-row-title">Dark Mode Theme</div>
            <div class="item-row-sub">Switch between Light Lavender and Deep Navy Dark Mode</div>
          </div>
          <button class="btn btn-secondary btn-sm" id="setDarkToggle">${isDark ? "☀️ Switch to Light" : "🌙 Switch to Dark"}</button>
        </div>
        <button class="btn btn-primary" id="saveSettingsBtn">Save Preferences</button>
      </div>

      <div class="card">
        <h3 class="card-title mb-2">Local AI & Processing Engine Diagnostics</h3>
        <p class="text-muted mb-2">Live runtime checks distinguishing <strong>Ready</strong>, <strong>Installed</strong>, <strong>Not Installed</strong>, and <strong>Error</strong>.</p>
        <div class="item-list">
          ${tools.map((tl) => `
            <div class="item-row" style="align-items:flex-start;">
              <div class="item-row-main">
                <div class="item-row-title">${UI.esc(tl.name)}${tl.version ? ` <span class="text-muted" style="font-weight:500;font-size:0.78rem;">(${UI.esc(tl.version)})</span>` : ""}</div>
                <div class="item-row-sub">${UI.esc(tl.detail || "")}</div>
                ${tl.setup_cmd ? `<div class="mt-1"><code style="font-size:0.74rem;padding:2px 6px;border-radius:6px;background:var(--surface-muted);color:var(--primary);">${UI.esc(tl.setup_cmd)}</code></div>` : ""}
              </div>
              ${badgeFor(tl.status)}
            </div>
          `).join("")}
        </div>
      </div>
    </div>
  `;

  document.getElementById("setDarkToggle").addEventListener("click", () => {
    App.toggleTheme();
    window.Pages.settings(container);
  });

  document.getElementById("saveSettingsBtn").addEventListener("click", async () => {
    await API.put("/api/settings", {
      name: document.getElementById("setName").value.trim(),
      preferred_mode: document.getElementById("setPrefMode").value,
      dark_mode: document.documentElement.getAttribute("data-theme") === "dark",
    });
    UI.toast("Preferences saved!", "success");
  });
};
