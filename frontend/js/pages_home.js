/* Module 1: Home Dashboard */
window.Pages = window.Pages || {};

window.Pages.home = async function (container) {
  let stats;
  try {
    stats = await API.get("/api/dashboard");
  } catch (err) {
    container.innerHTML = `<div class="card"><p>Failed to load dashboard: ${UI.esc(err.message)}</p></div>`;
    return;
  }

  const t = stats.totals || {};
  const mats = stats.recent_materials || [];
  const acts = stats.recent_activities || [];
  const subjProg = stats.subject_progress || [];

  container.innerHTML = `
    <section class="hero-card">
      <div>
        <div class="hero-badge">✨ AI-Powered Visual Learning Platform</div>
        <h2 class="hero-title">Let's make learning easier!</h2>
        <p class="hero-desc">Transform your study materials into interactive visual learning experiences with AI — mind maps, flowcharts, comparison tables, flashcards, and grounded answers in seconds.</p>
        <div class="hero-actions">
          <button class="btn btn-white" id="heroUploadBtn">📤 Upload Notes</button>
          <button class="btn btn-ghost-white" id="heroStartBtn">🎨 Start Learning</button>
        </div>
      </div>
      <div class="hero-illustration" aria-hidden="true">
        <svg viewBox="0 0 240 220" fill="none" xmlns="http://www.w3.org/2000/svg">
          <circle cx="120" cy="112" r="88" fill="rgba(255,255,255,0.12)"/>
          <circle cx="120" cy="112" r="64" fill="rgba(255,255,255,0.12)"/>
          <!-- Floating graduation sparks -->
          <rect x="34" y="42" width="18" height="18" rx="5" transform="rotate(-18 34 42)" fill="#FDE047"/>
          <circle cx="198" cy="54" r="9" fill="#67E8F9"/>
          <rect x="184" y="152" width="22" height="14" rx="4" transform="rotate(14 184 152)" fill="#F9A8D4"/>
          <!-- Antenna -->
          <line x1="120" y1="36" x2="120" y2="56" stroke="#E9D5FF" stroke-width="5" stroke-linecap="round"/>
          <circle cx="120" cy="30" r="8" fill="#FDE047"/>
          <!-- Robot Head -->
          <rect x="66" y="56" width="108" height="78" rx="28" fill="#FFFFFF"/>
          <rect x="78" y="69" width="84" height="50" rx="18" fill="#1E1B4B"/>
          <!-- Glowing Eyes -->
          <circle cx="102" cy="94" r="9" fill="#67E8F9"/>
          <circle cx="138" cy="94" r="9" fill="#67E8F9"/>
          <circle cx="105" cy="91" r="3" fill="#FFFFFF"/>
          <circle cx="141" cy="91" r="3" fill="#FFFFFF"/>
          <!-- Friendly Smile -->
          <path d="M108 108C113 114 127 114 132 108" stroke="#A78BFA" stroke-width="3.5" stroke-linecap="round"/>
          <!-- Ears -->
          <rect x="52" y="82" width="14" height="28" rx="7" fill="#C4B5FD"/>
          <rect x="174" y="82" width="14" height="28" rx="7" fill="#C4B5FD"/>
          <!-- Robot Body & Book -->
          <rect x="78" y="142" width="84" height="52" rx="20" fill="#EDE9FE"/>
          <rect x="96" y="155" width="48" height="28" rx="7" fill="#6D28D9"/>
          <path d="M120 155V183" stroke="#FFFFFF" stroke-width="2.5"/>
          <circle cx="108" cy="166" r="2.5" fill="#FDE047"/>
          <circle cx="132" cy="166" r="2.5" fill="#67E8F9"/>
        </svg>
      </div>
    </section>

    <section class="grid grid-4 mb-3">
      <div class="card card-hover stat-card">
        <div class="stat-icon">📚</div>
        <div>
          <div class="stat-value">${t.subjects || 0}</div>
          <div class="stat-label">Uploaded Subjects</div>
        </div>
      </div>
      <div class="card card-hover stat-card">
        <div class="stat-icon" style="background:#DBEAFE;color:#2563EB;">🧠</div>
        <div>
          <div class="stat-value">${t.topics_studied || 0}<span style="font-size:0.95rem;color:var(--text-muted);"> / ${t.topics_total || 0}</span></div>
          <div class="stat-label">Topics Studied</div>
        </div>
      </div>
      <div class="card card-hover stat-card">
        <div class="stat-icon" style="background:#D1FAE5;color:#059669;">✅</div>
        <div>
          <div class="stat-value">${t.completed_sessions || 0}</div>
          <div class="stat-label">Completed Sessions</div>
        </div>
      </div>
      <div class="card card-hover stat-card">
        <div class="stat-icon" style="background:#FCE7F3;color:#DB2777;">🎨</div>
        <div>
          <div class="stat-value">${t.visuals_saved || 0}</div>
          <div class="stat-label">Visuals Generated</div>
        </div>
      </div>
    </section>

    <section class="grid grid-home mb-3">
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Learning Progress by Subject</h3>
          <button class="btn btn-outline btn-sm" onclick="App.navigate('progress')">View Analytics</button>
        </div>
        ${subjProg.length
          ? `<div style="height:240px;"><canvas id="homeProgressChart"></canvas></div>`
          : `<div class="empty-state"><div class="empty-icon">📈</div><h4>No progress data yet</h4><p>Upload your first PDF or PPT notes in My Learning to track real subject progress.</p><button class="btn btn-primary btn-sm" onclick="App.navigate('learning')">Upload Notes</button></div>`}
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Quick Launch</h3>
        </div>
        <div class="item-list">
          <div class="item-row" style="cursor:pointer;" onclick="App.navigate('studio')">
            <div class="flex"><span style="font-size:1.5rem;">🎨</span><div><div class="item-row-title">Visual Learning Studio</div><div class="item-row-sub">Mind maps, flowcharts, comparison tables & formulas</div></div></div>
            <span class="badge badge-purple">Open →</span>
          </div>
          <div class="item-row" style="cursor:pointer;" onclick="App.navigate('chat')">
            <div class="flex"><span style="font-size:1.5rem;">🤖</span><div><div class="item-row-title">AI Learning Assistant</div><div class="item-row-sub">Ask doubts & generate visuals from your notes</div></div></div>
            <span class="badge badge-purple">Chat →</span>
          </div>
          <div class="item-row" style="cursor:pointer;" onclick="App.navigate('revision')">
            <div class="flex"><span style="font-size:1.5rem;">⚡</span><div><div class="item-row-title">Revision Room</div><div class="item-row-sub">Flashcards, active recall & practice quizzes</div></div></div>
            <span class="badge badge-purple">Revise →</span>
          </div>
        </div>
      </div>
    </section>

    <section class="grid grid-2">
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Recently Uploaded Materials</h3>
          <button class="btn btn-outline btn-sm" onclick="App.navigate('learning')">Manage Files</button>
        </div>
        ${mats.length
          ? `<div class="item-list">${mats.map((m) => `
              <div class="item-row">
                <div class="item-row-main">
                  <div class="item-row-title">${UI.esc(m.original_filename)}</div>
                  <div class="item-row-sub">${UI.esc(m.file_type.toUpperCase())} • ${UI.esc(m.input_mode.replace("_", " "))} • ${m.page_count || 0} page(s)</div>
                </div>
                <span class="badge ${m.status === "completed" ? "badge-success" : m.status === "error" ? "badge-danger" : "badge-warning"}">${UI.esc(m.status)}</span>
              </div>`).join("")}</div>`
          : `<div class="empty-state"><p>No files uploaded yet. Start in <strong>Notes-only mode</strong> with any PDF or PPTX.</p></div>`}
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Recent Learning Activities</h3>
        </div>
        ${acts.length
          ? `<div class="item-list">${acts.map((a) => `
              <div class="item-row">
                <div class="item-row-main">
                  <div class="item-row-title">${UI.esc(a.detail || a.activity_type)}</div>
                  <div class="item-row-sub">${UI.esc(a.activity_type.replace("_", " "))} • ${UI.esc(a.result)}</div>
                </div>
              </div>`).join("")}</div>`
          : `<div class="empty-state"><p>Your real study sessions, quizzes, and visuals will appear here automatically.</p></div>`}
      </div>
    </section>
  `;

  document.getElementById("heroUploadBtn").addEventListener("click", () => App.navigate("learning"));
  document.getElementById("heroStartBtn").addEventListener("click", () => App.navigate("studio"));
  if (subjProg.length) {
    Charts.renderSubjectProgressBar("homeProgressChart", subjProg);
  }
};
