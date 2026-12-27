/* Module 10: Personalized Profile, Daily Streaks, Learning Titles, Badges & Cosmetic Themes */
window.Pages = window.Pages || {};

window.Gamification = {
  celebrate(reward) {
    if (!reward) return;
    const unlocked = reward.newly_unlocked_achievements || [];
    const newTitle = reward.new_title_unlocked;
    if (!unlocked.length && !newTitle && !(reward.xp_earned > 0)) return;

    const pieces = [];
    if (reward.xp_earned > 0) pieces.push(`+${reward.xp_earned} XP`);
    if (unlocked.length) pieces.push(`🏅 ${unlocked[0].name}`);
    if (newTitle) pieces.push(`${newTitle.icon} New Title: ${newTitle.name}`);

    const el = document.createElement("div");
    el.className = "celebration-overlay";
    el.innerHTML = `<span style="font-size:1.7rem;">🎉</span><div><div style="font-weight:800;font-size:0.98rem;">${UI.esc(pieces.join(" • "))}</div><div style="font-size:0.78rem;opacity:0.9;">Streak: ${reward.current_streak || 0} day(s) • Level ${reward.level || 1}</div></div>`;
    document.body.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 300); }, 4000);
  },
};

window.Pages.profile = async function (container) {
  const data = await API.get("/api/profile");
  const u = data.user || {};
  const p = data.profile || {};
  const lvl = p.level || { level: 1, xp_in_level: 0, xp_needed_for_next: 100, progress_percent: 0 };
  const st = data.streak || {};
  const stats = data.stats || {};
  const activeTitle = p.active_title;
  const titles = data.titles || [];
  const achs = data.achievements || [];
  const themes = data.themes || [];
  const cal = data.calendar || [];
  const txs = data.recent_xp || [];

  // Group 84 days into 12 weekly columns
  const weeks = [];
  for (let i = 0; i < cal.length; i += 7) weeks.push(cal.slice(i, i + 7));

  const avatarInner = p.avatar_url
    ? `<img src="${UI.esc(p.avatar_url)}" alt="${UI.esc(u.name)}" />`
    : UI.esc(p.avatar_emoji || "🎓");

  container.innerHTML = `
    <section class="profile-hero">
      <div class="profile-avatar-lg" style="background:${UI.esc(p.avatar_bg)};">${avatarInner}</div>
      <div class="profile-hero-main">
        <div class="profile-title-pill">
          ${activeTitle ? `${UI.esc(activeTitle.icon)} ${UI.esc(activeTitle.name)}` : `🌱 Rising Learner • Reach 3-day streak for your first title`}
        </div>
        <h2 class="profile-name">${UI.esc(u.name)}</h2>
        <div style="font-size:0.86rem;opacity:0.9;">${UI.esc(u.email)} ${p.bio ? `• ${UI.esc(p.bio)}` : ""}</div>
        <div style="margin-top:12px;font-size:0.82rem;font-weight:700;">
          Level ${lvl.level} • ${p.total_xp} Total XP (${lvl.xp_in_level} / ${lvl.xp_needed_for_next} XP to Level ${lvl.level + 1})
        </div>
        <div class="profile-xp-bar"><div class="profile-xp-fill" style="width:${lvl.progress_percent}%"></div></div>
      </div>
      <div class="streak-badge-group">
        <div class="streak-stat-box">
          <div class="num">🔥 ${st.current_streak || 0}</div>
          <div class="lbl">Current Streak</div>
        </div>
        <div class="streak-stat-box">
          <div class="num">🏆 ${st.longest_streak || 0}</div>
          <div class="lbl">Longest Streak</div>
        </div>
      </div>
    </section>

    ${st.missed_day_message ? `
      <div class="gentle-banner">
        <span style="font-size:1.6rem;">💜</span>
        <div style="flex:1;">
          <strong>Gentle Reminder</strong>
          <p style="margin:3px 0 0;font-size:0.88rem;color:var(--text-body);">${UI.esc(st.missed_day_message)}</p>
        </div>
        <button class="btn btn-primary btn-sm" onclick="App.navigate('studio')">Start a Quick Topic</button>
      </div>
    ` : ""}

    <section class="grid grid-4 mb-3">
      <div class="card stat-card"><div class="stat-icon">📖</div><div><div class="stat-value">${stats.topics_studied || 0}</div><div class="stat-label">Topics Studied</div></div></div>
      <div class="card stat-card"><div class="stat-icon" style="background:#DBEAFE;color:#2563EB;">📝</div><div><div class="stat-value">${stats.quizzes_completed || 0}</div><div class="stat-label">Quizzes Completed</div></div></div>
      <div class="card stat-card"><div class="stat-icon" style="background:#FEF3C7;color:#D97706;">💯</div><div><div class="stat-value">${stats.best_quiz_score || 0}%</div><div class="stat-label">Best Quiz Score</div></div></div>
      <div class="card stat-card"><div class="stat-icon" style="background:#D1FAE5;color:#059669;">🏅</div><div><div class="stat-value">${stats.badges_earned || 0} / ${stats.badges_total || 0}</div><div class="stat-label">Earned Badges</div></div></div>
    </section>

    <section class="grid grid-home mb-3">
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Learning Activity Calendar (Last 12 Weeks)</h3>
            <p class="text-muted" style="margin:2px 0 0;">${st.total_active_days || 0} active learning day(s) • Timezone: ${UI.esc(p.timezone)}</p>
          </div>
          <span class="badge ${st.active_today ? "badge-success" : "badge-muted"}">${st.active_today ? "✓ Active Today" : "No activity yet today"}</span>
        </div>
        <div class="activity-calendar">
          ${weeks.map((wk) => `<div class="cal-col">${wk.map((day) => `<div class="cal-cell lvl-${day.level}" title="${day.date}: ${day.count} learning activity(ies)"></div>`).join("")}</div>`).join("")}
        </div>
        <div class="flex mt-2" style="justify-content:flex-end;font-size:0.75rem;color:var(--text-muted);">
          <span>Less</span>
          <span class="cal-cell" style="width:14px;height:14px;"></span>
          <span class="cal-cell lvl-1" style="width:14px;height:14px;"></span>
          <span class="cal-cell lvl-2" style="width:14px;height:14px;"></span>
          <span class="cal-cell lvl-3" style="width:14px;height:14px;"></span>
          <span>More</span>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Next Streak Milestone</h3></div>
        ${st.next_milestone ? `
          <div style="text-align:center;padding:10px 0;">
            <div style="font-size:2.8rem;margin-bottom:6px;">${UI.esc(st.next_milestone.icon)}</div>
            <h3 style="margin-bottom:4px;">${UI.esc(st.next_milestone.name)}</h3>
            <p class="text-muted">Unlock at a ${st.next_milestone.target_days}-day streak (${st.next_milestone.remaining_days} day(s) to go)</p>
            <div class="progress-bar mt-2"><div class="progress-fill" style="width:${st.next_milestone.progress_percent}%"></div></div>
            <div class="text-muted mt-1" style="font-size:0.8rem;">${st.next_milestone.current_days} / ${st.next_milestone.target_days} days</div>
          </div>
        ` : `<div class="empty-state"><div class="empty-icon">🌌</div><h4>Eternal Learner Unlocked!</h4><p>You have achieved every single learning title milestone.</p></div>`}
      </div>
    </section>

    <section class="card mb-3">
      <div class="card-header">
        <div>
          <h3 class="card-title">Unique Learning Titles</h3>
          <p class="text-muted" style="margin:2px 0 0;">Click any unlocked title to display it proudly on your profile.</p>
        </div>
      </div>
      <div class="title-grid">
        ${titles.map((t) => `
          <div class="title-card ${t.unlocked ? "unlocked" : "locked"} ${t.selected ? "selected" : ""}" data-title-id="${t.id}" data-unlocked="${t.unlocked ? "1" : "0"}">
            <div class="title-icon-badge" style="background:${UI.esc(t.color)};">${UI.esc(t.icon)}</div>
            <div style="font-weight:800;font-size:0.95rem;color:var(--text-main);">${UI.esc(t.name)}</div>
            <div class="text-muted" style="font-size:0.76rem;margin-top:3px;">${t.min_streak_days}-day streak</div>
            <div class="mt-1">
              ${t.selected ? `<span class="badge badge-purple">Displayed</span>` : t.unlocked ? `<span class="badge badge-success">Unlocked</span>` : `<span class="badge badge-muted">Locked</span>`}
            </div>
          </div>
        `).join("")}
      </div>
    </section>

    <section class="card mb-3">
      <div class="card-header">
        <h3 class="card-title">Achievements & Badges</h3>
        <span class="badge badge-purple">${stats.badges_earned || 0} / ${stats.badges_total || 0} Earned</span>
      </div>
      <div class="ach-grid">
        ${achs.map((a) => `
          <div class="ach-card ${a.earned ? "earned" : "locked"}">
            <div class="ach-icon" style="color:${UI.esc(a.color)};">${UI.esc(a.icon)}</div>
            <div style="min-width:0;flex:1;">
              <div style="font-weight:700;font-size:0.88rem;color:var(--text-main);">${UI.esc(a.name)}</div>
              <div class="text-muted" style="font-size:0.76rem;margin-top:2px;">${UI.esc(a.description)}</div>
              <div class="mt-1"><span class="badge ${a.earned ? "badge-success" : "badge-muted"}">${a.earned ? "✓ Earned" : `+${a.xp_reward} XP`}</span></div>
            </div>
          </div>
        `).join("")}
      </div>
    </section>

    <section class="grid grid-2 mb-3">
      <div class="card">
        <h3 class="card-title mb-2">Customize Profile & Avatar</h3>
        <div class="form-group">
          <label class="form-label">Display Name</label>
          <input type="text" id="profName" class="input" value="${UI.esc(u.name)}" />
        </div>
        <div class="form-group">
          <label class="form-label">Short Bio / Study Goal</label>
          <input type="text" id="profBio" class="input" maxlength="300" placeholder="e.g., Preparing for CS Semester Exams" value="${UI.esc(p.bio)}" />
        </div>
        <div class="form-group">
          <label class="form-label">Local Timezone (for Daily Streak)</label>
          <input type="text" id="profTz" class="input" value="${UI.esc(p.timezone || Intl.DateTimeFormat().resolvedOptions().timeZone)}" />
        </div>
        <div class="form-group">
          <label class="form-label">Choose Avatar Emoji</label>
          <div class="emoji-picker" id="profEmojiPicker">
            ${(data.avatar_emojis || []).map((em) => `<button type="button" class="emoji-opt ${em === p.avatar_emoji ? "active" : ""}" data-em="${UI.esc(em)}">${UI.esc(em)}</button>`).join("")}
          </div>
        </div>
        <div class="form-group">
          <label class="form-label">Avatar Background</label>
          <div class="bg-swatch-row" id="profBgPicker">
            ${(data.avatar_bgs || []).map((bg) => `<button type="button" class="bg-swatch ${bg === p.avatar_bg ? "active" : ""}" data-bg="${UI.esc(bg)}" style="background:${UI.esc(bg)};"></button>`).join("")}
          </div>
        </div>
        <div class="form-group">
          <label class="form-label">Or Upload Custom Profile Photo (PNG/JPG/WEBP, max 3 MB)</label>
          <div class="flex flex-wrap">
            <input type="file" id="profPhotoInput" accept=".png,.jpg,.jpeg,.webp" class="input" style="flex:1;" />
            <button type="button" class="btn btn-outline btn-sm" id="uploadPhotoBtn">Upload Photo</button>
          </div>
        </div>
        <button class="btn btn-primary" id="saveProfileBtn">Save Profile Changes</button>
      </div>

      <div class="card">
        <h3 class="card-title mb-2">Unlockable Cosmetic Themes</h3>
        <div class="theme-grid mb-3">
          ${themes.map((th) => `
            <div class="theme-card ${th.selected ? "selected" : ""} ${th.unlocked ? "" : "locked"}" data-theme-id="${UI.esc(th.id)}" data-unlocked="${th.unlocked ? "1" : "0"}">
              <div class="theme-swatch-top" style="background:${UI.esc(th.preview)};"></div>
              <div class="theme-card-body">
                <div style="font-weight:700;color:var(--text-main);">${UI.esc(th.name)}</div>
                <div class="text-muted" style="font-size:0.74rem;">${th.selected ? "Active" : th.unlocked ? "Click to apply" : UI.esc(th.unlock_hint)}</div>
              </div>
            </div>
          `).join("")}
        </div>

        <h3 class="card-title mb-2">Recent XP Transactions</h3>
        ${txs.length ? `<div class="item-list">${txs.map((tx) => `
          <div class="item-row">
            <div class="item-row-main">
              <div class="item-row-title">${UI.esc(tx.reason || tx.activity_type)}</div>
              <div class="item-row-sub">${UI.esc(tx.activity_type.replace(/_/g, " "))}</div>
            </div>
            <span class="badge badge-success">+${tx.xp_amount} XP</span>
          </div>`).join("")}</div>` : `<p class="text-muted">Complete any topic, mind map, flashcard, or quiz to earn your first XP!</p>`}
      </div>
    </section>
  `;

  let selectedEmoji = p.avatar_emoji || "🎓";
  let selectedBg = p.avatar_bg || (data.avatar_bgs || [])[0];

  container.querySelectorAll("#profEmojiPicker [data-em]").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectedEmoji = btn.dataset.em;
      container.querySelectorAll("#profEmojiPicker [data-em]").forEach((b) => b.classList.toggle("active", b === btn));
    });
  });

  container.querySelectorAll("#profBgPicker [data-bg]").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectedBg = btn.dataset.bg;
      container.querySelectorAll("#profBgPicker [data-bg]").forEach((b) => b.classList.toggle("active", b === btn));
    });
  });

  container.querySelector("#saveProfileBtn").addEventListener("click", async () => {
    try {
      const updated = await API.put("/api/profile", {
        name: document.getElementById("profName").value.trim(),
        bio: document.getElementById("profBio").value.trim(),
        timezone: document.getElementById("profTz").value.trim(),
        avatar_emoji: selectedEmoji,
        avatar_bg: selectedBg,
        clear_avatar_photo: false,
      });
      if (updated.user) {
        document.getElementById("sidebarUserName").textContent = updated.user.name;
      }
      UI.toast("Profile updated!", "success");
      window.Pages.profile(container);
    } catch (err) {
      UI.toast(err.message, "error");
    }
  });

  container.querySelector("#uploadPhotoBtn").addEventListener("click", async () => {
    const fileInput = document.getElementById("profPhotoInput");
    if (!fileInput.files || !fileInput.files[0]) {
      UI.toast("Select an image first.", "error");
      return;
    }
    const fd = new FormData();
    fd.append("file", fileInput.files[0]);
    try {
      await API.upload("/api/profile/avatar", fd);
      UI.toast("Profile photo updated!", "success");
      window.Pages.profile(container);
    } catch (err) {
      UI.toast(err.message, "error");
    }
  });

  container.querySelectorAll("[data-title-id]").forEach((card) => {
    card.addEventListener("click", async () => {
      if (card.dataset.unlocked !== "1") return;
      try {
        await API.put("/api/profile", { selected_title_id: Number(card.dataset.titleId) });
        UI.toast("Learning title updated!", "success");
        window.Pages.profile(container);
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });
  });

  container.querySelectorAll("[data-theme-id]").forEach((card) => {
    card.addEventListener("click", async () => {
      if (card.dataset.unlocked !== "1") {
        UI.toast("Keep learning to unlock this cosmetic theme!", "info");
        return;
      }
      try {
        const themeId = card.dataset.themeId;
        await API.put("/api/profile", { selected_theme: themeId });
        App.applyAccentTheme(themeId);
        UI.toast("Cosmetic theme applied!", "success");
        window.Pages.profile(container);
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });
  });
};
