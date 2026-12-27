/* Module 4 & 6: Visual Learning Studio + Understanding Modes */
window.Pages = window.Pages || {};

window.Pages.studio = async function (container) {
  const subjects = await API.get("/api/subjects");
  if (!subjects.length) {
    container.innerHTML = `<div class="card"><div class="empty-state"><div class="empty-icon">🎨</div><h4>Visual Learning Studio is ready!</h4><p>Upload a PDF or PPTX in <strong>My Learning</strong> first, and we'll automatically generate colourful mind maps, flowcharts, comparison tables, formula sheets, and exam-ready explanations.</p><button class="btn btn-primary" onclick="App.navigate('learning')">Upload Study Material</button></div></div>`;
    return;
  }

  let activeSubjectId = App.state.subjectId || subjects[0].id;
  let modules = await API.get(`/api/modules?subject_id=${activeSubjectId}`);
  let activeModuleId = App.state.moduleId && modules.some((m) => m.id === App.state.moduleId)
    ? App.state.moduleId
    : (modules.length ? modules[0].id : null);
  let topics = await API.get(
    activeModuleId
      ? `/api/topics?subject_id=${activeSubjectId}&module_id=${activeModuleId}`
      : `/api/topics?subject_id=${activeSubjectId}`
  );
  let activeTopicId = App.state.topicId && topics.some((t) => t.id === App.state.topicId)
    ? App.state.topicId
    : (topics.length ? topics[0].id : null);
  let activeVisualType = "mindmap";

  const visualTabs = [
    { id: "mindmap", label: "🧠 Mind Map" },
    { id: "flowchart", label: "🔀 Flowchart" },
    { id: "concept_diagram", label: "🕸️ Concept Diagram" },
    { id: "comparison", label: "⚖️ Comparison Table" },
    { id: "formula_sheet", label: "∑ Formula Sheet" },
    { id: "memory_aids", label: "💡 Memory Aids" },
    { id: "revision_sheet", label: "📋 Revision Sheet" },
    { id: "audio_lesson", label: "🎧 Audio Lesson" },
    { id: "video_lesson", label: "🎬 Video Lesson" },
  ];

  container.innerHTML = `
    <div class="card mb-3">
      <div class="grid grid-4" style="align-items:end;gap:12px;">
        <div class="form-group" style="margin:0;">
          <label class="form-label">Subject</label>
          <select id="studioSubjectSel" class="select">
            ${subjects.map((s) => `<option value="${s.id}" ${s.id === activeSubjectId ? "selected" : ""}>${UI.esc(s.name)}</option>`).join("")}
          </select>
        </div>
        <div class="form-group" style="margin:0;">
          <label class="form-label">Module</label>
          <select id="studioModuleSel" class="select">
            <option value="">All Modules</option>
            ${modules.map((m) => `<option value="${m.id}" ${m.id === activeModuleId ? "selected" : ""}>${UI.esc(m.display_name)}</option>`).join("")}
          </select>
        </div>
        <div class="form-group" style="margin:0;">
          <label class="form-label">Topic</label>
          <select id="studioTopicSel" class="select">
            ${topics.map((t) => `<option value="${t.id}" ${t.id === activeTopicId ? "selected" : ""}>${UI.esc(t.title)}</option>`).join("")}
          </select>
        </div>
        <div class="flex" style="justify-content:flex-end;">
          <button class="btn btn-secondary" id="regenVisualBtn">↻ Regenerate</button>
        </div>
      </div>

      <div id="activeModuleBanner" class="card-soft mt-2 flex-between"></div>

      <div class="tabs mt-2" id="studioVisualTabs">
        ${visualTabs.map((vt) => `<button class="tab-btn ${vt.id === activeVisualType ? "active" : ""}" data-vt="${vt.id}">${vt.label}</button>`).join("")}
      </div>
    </div>

    <div class="card mb-3" id="studioVisualCanvas">
      <div class="flex"><span class="spinner"></span> Generating visual...</div>
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">Understanding Modes & Exam-Oriented Answers</h3>
          <p class="text-muted" style="margin:3px 0 0;">Switch how this topic is explained — grounded strictly in your uploaded notes.</p>
        </div>
        <div class="flex flex-wrap">
          <div class="tabs" id="understandingModeTabs">
            <button class="tab-btn active" data-um="simple">Simple</button>
            <button class="tab-btn" data-um="detailed">Detailed</button>
            <button class="tab-btn" data-um="exam">Exam Mode</button>
            <button class="tab-btn" data-um="quick">Quick Revision</button>
          </div>
          <select id="examLengthSel" class="select" style="width:auto;">
            <option value="short">Short (2–3 Marks)</option>
            <option value="medium" selected>Medium (5 Marks)</option>
            <option value="long">Long (8 Marks)</option>
            <option value="10mark">10-Mark Complete</option>
          </select>
        </div>
      </div>
      <div id="understandingOutput" class="markdown-output card-soft">
        <span class="text-muted">Select a mode above to view a structured explanation.</span>
      </div>
    </div>
  `;

  let activeMode = "simple";

  const renderAudioOrVideoTab = async (canvas, kind) => {
    const status = await API.get(`/api/lessons/${activeTopicId}/status`);
    const isVideo = kind === "video_lesson";
    const ready = isVideo ? status.video_ready : status.audio_ready;
    const url = isVideo ? status.video_url : status.audio_url;

    canvas.innerHTML = `
      <div class="flex-between mb-2">
        <div>
          <h3 class="card-title">${isVideo ? "🎬 AI Video Lesson" : "🎧 AI Audio Lesson"}: ${UI.esc(status.title)}</h3>
          <p class="text-muted" style="margin:3px 0 0;">${UI.esc(status.module_name || "")} • ${status.slides_count} structured slide(s) • Offline narration via pyttsx3${isVideo ? " + H.264/AAC MP4 via PyAV" : ""}</p>
        </div>
        <button class="btn btn-primary" id="genLessonMediaBtn">${ready ? "↻ Regenerate Lesson" : (isVideo ? "🎬 Generate Video Lesson" : "🎧 Generate Audio Lesson")}</button>
      </div>
      <div id="lessonPlayerBox" class="card-soft mb-2">
        ${ready
          ? (isVideo
              ? `<video id="lessonMediaEl" controls style="width:100%;max-height:460px;border-radius:14px;background:#0F172A;" src="${url}?t=${Date.now()}"></video>`
              : `<audio id="lessonMediaEl" controls style="width:100%;" src="${url}?t=${Date.now()}"></audio>`)
          : `<div class="empty-state" style="padding:26px;"><div class="empty-icon">${isVideo ? "🎬" : "🎧"}</div><h4>No ${isVideo ? "video" : "audio"} lesson generated yet</h4><p>Click <strong>Generate ${isVideo ? "Video" : "Audio"} Lesson</strong> above to turn this topic into a narrated lesson grounded strictly in your notes.</p></div>`}
        ${ready ? `<div class="flex mt-2 flex-wrap"><span class="text-muted" style="font-size:0.82rem;">Playback speed:</span>${[0.75, 1, 1.25, 1.5, 2].map((sp) => `<button class="btn btn-outline btn-sm" data-spd="${sp}">${sp}x</button>`).join("")}</div>` : ""}
      </div>
      <details class="card-soft">
        <summary style="cursor:pointer;font-weight:700;color:var(--text-main);">View Teaching Script</summary>
        <pre style="white-space:pre-wrap;font-family:inherit;font-size:0.88rem;line-height:1.6;margin:10px 0 0;color:var(--text-body);">${UI.esc(status.script_text || "")}</pre>
      </details>
    `;

    canvas.querySelectorAll("[data-spd]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const el = document.getElementById("lessonMediaEl");
        if (el) el.playbackRate = Number(btn.dataset.spd);
      });
    });

    document.getElementById("genLessonMediaBtn").addEventListener("click", async () => {
      const btn = document.getElementById("genLessonMediaBtn");
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span> ${isVideo ? "Rendering slides & narration..." : "Synthesizing narration..."}`;
      try {
        const endpoint = isVideo ? `/api/lessons/video/${activeTopicId}/generate` : `/api/lessons/audio/${activeTopicId}/generate`;
        const res = await API.post(endpoint);
        UI.toast(`${isVideo ? "Video" : "Audio"} lesson ready (${res.duration_seconds}s)!`, "success");
        await renderAudioOrVideoTab(canvas, kind);
      } catch (err) {
        UI.toast(err.message, "error");
        btn.disabled = false;
        btn.textContent = isVideo ? "🎬 Generate Video Lesson" : "🎧 Generate Audio Lesson";
      }
    });
  };

  const loadVisual = async (regenerate = false) => {
    const canvas = document.getElementById("studioVisualCanvas");
    if (!activeTopicId) {
      canvas.innerHTML = `<div class="empty-state"><h4>No topics extracted yet</h4><p>Wait for your uploaded PDF/PPT to finish processing in My Learning.</p></div>`;
      return;
    }
    if (activeVisualType === "audio_lesson" || activeVisualType === "video_lesson") {
      canvas.innerHTML = `<div class="flex"><span class="spinner"></span> Loading lesson studio...</div>`;
      try {
        await renderAudioOrVideoTab(canvas, activeVisualType);
      } catch (err) {
        canvas.innerHTML = `<p class="text-muted">Could not load lesson studio: ${UI.esc(err.message)}</p>`;
      }
      return;
    }
    const requestedTopicId = activeTopicId;
    const requestedType = activeVisualType;
    canvas.innerHTML = `<div class="flex"><span class="spinner"></span> Building ${UI.esc(requestedType.replace("_", " "))}...</div>`;
    try {
      const res = await API.post("/api/visuals/generate", {
        subject_id: activeSubjectId,
        topic_id: requestedTopicId,
        visual_type: requestedType,
        regenerate,
      });

      // Ignore stale responses if the student switched topic or tab while loading
      if (requestedTopicId !== activeTopicId || requestedType !== activeVisualType) return;

      // Validate API response structure
      if (!res || typeof res !== "object" || !res.payload || typeof res.payload !== "object") {
        throw new Error(`Invalid visual response payload received for '${requestedType}'.`);
      }

      // Validate Visuals renderer module is loaded before calling it
      if (!window.Visuals || typeof window.Visuals.renderInto !== "function") {
        throw new Error("Visual renderer module (visuals.js) did not load. Please refresh the page (Ctrl+Shift+R) and check browser console for JS errors.");
      }

      await window.Visuals.renderInto(canvas, requestedType, res.payload);
      if (res.reward && window.Gamification) Gamification.celebrate(res.reward);
      if (regenerate) UI.toast("Visual regenerated and saved!", "success");
    } catch (err) {
      canvas.innerHTML = `<div class="auth-alert error" style="margin:0;"><strong>Could not generate visual:</strong> ${UI.esc(err.message)}</div>`;
      console.error("[Studio Visual Error]", err);
    }
  };

  const loadExplanation = async () => {
    const out = document.getElementById("understandingOutput");
    if (!activeTopicId) { out.innerHTML = "No topic selected."; return; }
    const requestedTopicId = activeTopicId;
    const requestedMode = activeMode;
    const requestedLength = document.getElementById("examLengthSel").value;
    out.innerHTML = `<div class="flex"><span class="spinner"></span> Generating ${UI.esc(requestedMode)} explanation...</div>`;
    try {
      const res = await API.post("/api/topics/explain", {
        topic_id: requestedTopicId,
        mode: requestedMode,
        answer_length: requestedLength,
      });

      // Ignore stale responses if the student switched topic or mode mid-request
      if (requestedTopicId !== activeTopicId || requestedMode !== activeMode) return;

      if (!res || typeof res.content !== "string" || !res.content.trim()) {
        throw new Error("The server returned an empty explanation for this topic.");
      }

      const refs = (res.source_refs || []).map((r) => `<span class="citation-chip">📄 ${UI.esc(r)}</span>`).join("");
      out.innerHTML = `${UI.renderMarkdown(res.content)}${refs ? `<div class="citation-list">${refs}</div>` : ""}`;
    } catch (err) {
      out.innerHTML = `<div class="auth-alert error" style="margin:0;"><strong>Could not load explanation:</strong> ${UI.esc(err.message)}</div>`;
      console.error("[Studio Explain Error]", err);
    }
  };

  const updateModuleBanner = () => {
    const el = document.getElementById("activeModuleBanner");
    if (!el) return;
    const mod = modules.find((m) => m.id === activeModuleId);
    const tp = topics.find((t) => t.id === activeTopicId);
    if (mod) {
      el.innerHTML = `
        <div class="flex flex-wrap">
          <strong>📘 ${UI.esc(mod.display_name)}</strong>
          ${mod.page_start ? `<span class="badge badge-muted">pp. ${mod.page_start}–${mod.page_end || mod.page_start}</span>` : ""}
          <span class="badge badge-purple">${mod.topics_count} topic(s)</span>
          <span class="badge badge-success">${mod.topics_studied || 0}/${mod.topics_count} studied (${mod.progress_percent || 0}%)</span>
        </div>
        <div class="text-muted" style="font-size:0.82rem;">${tp ? `Active Topic: <strong>${UI.esc(tp.title)}</strong>${tp.page_start ? ` (p.${tp.page_start}${tp.page_end && tp.page_end !== tp.page_start ? "–" + tp.page_end : ""})` : ""}` : "Select a topic"}</div>
      `;
    } else {
      el.innerHTML = `<span class="text-muted">Viewing all modules (${topics.length} topic(s) total)</span>`;
    }
  };

  const refreshTopicsDropdown = async () => {
    const url = activeModuleId
      ? `/api/topics?subject_id=${activeSubjectId}&module_id=${activeModuleId}`
      : `/api/topics?subject_id=${activeSubjectId}`;
    topics = await API.get(url);
    activeTopicId = topics.length ? topics[0].id : null;
    document.getElementById("studioTopicSel").innerHTML = topics.map((t) => `<option value="${t.id}">${UI.esc(t.title)}</option>`).join("");
    updateModuleBanner();
  };

  document.getElementById("studioSubjectSel").addEventListener("change", async (e) => {
    activeSubjectId = Number(e.target.value);
    modules = await API.get(`/api/modules?subject_id=${activeSubjectId}`);
    activeModuleId = modules.length ? modules[0].id : null;
    document.getElementById("studioModuleSel").innerHTML =
      `<option value="">All Modules</option>` +
      modules.map((m) => `<option value="${m.id}" ${m.id === activeModuleId ? "selected" : ""}>${UI.esc(m.display_name)}</option>`).join("");
    await refreshTopicsDropdown();
    await Promise.all([loadVisual(false), loadExplanation()]);
  });

  document.getElementById("studioModuleSel").addEventListener("change", async (e) => {
    activeModuleId = e.target.value ? Number(e.target.value) : null;
    await refreshTopicsDropdown();
    await Promise.all([loadVisual(false), loadExplanation()]);
  });

  document.getElementById("studioTopicSel").addEventListener("change", async (e) => {
    activeTopicId = Number(e.target.value);
    updateModuleBanner();
    await Promise.all([loadVisual(false), loadExplanation()]);
  });

  document.getElementById("studioVisualTabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-vt]");
    if (!btn) return;
    activeVisualType = btn.dataset.vt;
    document.querySelectorAll("#studioVisualTabs .tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
    loadVisual(false);
  });

  document.getElementById("regenVisualBtn").addEventListener("click", () => loadVisual(true));

  document.getElementById("understandingModeTabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-um]");
    if (!btn) return;
    activeMode = btn.dataset.um;
    document.querySelectorAll("#understandingModeTabs .tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
    loadExplanation();
  });
  document.getElementById("examLengthSel").addEventListener("change", loadExplanation);

  updateModuleBanner();
  await Promise.all([loadVisual(false), loadExplanation()]);
};
