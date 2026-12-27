/* Module 2 & 9: My Learning, Material Upload (3 Input Modes) & Optional Lecture Accessibility */
window.Pages = window.Pages || {};

window.Pages.learning = async function (container) {
  let selectedMode = "notes_only";
  let pendingFiles = [];
  let pollTimer = null;

  const stopPolling = () => {
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
  };

  container.innerHTML = `
    <div class="card mb-3">
      <div class="card-header">
        <div>
          <h3 class="card-title">Upload Academic Materials</h3>
          <p class="text-muted" style="margin:3px 0 0;">Notes-only mode is default — classroom recordings are completely optional.</p>
        </div>
        <div class="tabs" id="inputModeTabs">
          <button class="tab-btn active" data-mode="notes_only">📄 Notes-Only Mode</button>
          <button class="tab-btn" data-mode="audio">🎧 Audio Lecture Mode</button>
          <button class="tab-btn" data-mode="video">🎬 Video Lecture Mode</button>
        </div>
      </div>

      <div class="grid grid-3 mb-2">
        <div class="form-group">
          <label class="form-label">Subject Name *</label>
          <input type="text" id="uploadSubjectName" class="input" placeholder="e.g., Operating Systems, DBMS" list="existingSubjectsList" />
          <datalist id="existingSubjectsList"></datalist>
        </div>
        <div class="form-group">
          <label class="form-label">Module / Unit Name</label>
          <input type="text" id="uploadModuleName" class="input" placeholder="e.g., Unit 2 — Memory Management" />
        </div>
        <div class="form-group">
          <label class="form-label">Topic Title (Optional)</label>
          <input type="text" id="uploadTopicTitle" class="input" placeholder="e.g., Virtual Memory & Paging" />
        </div>
      </div>

      <div class="dropzone" id="uploadDropzone">
        <div class="dropzone-icon" id="dropIcon">📄</div>
        <h4 id="dropTitle">Drag & drop PDF, PPTX, or scanned PDF files here</h4>
        <p class="text-muted" id="dropSub">Or click to browse multiple files • Max 50 MB per document</p>
        <input type="file" id="uploadFileInput" multiple accept=".pdf,.ppt,.pptx" class="hidden" />
      </div>
      <div id="pendingFilesList" class="mt-2"></div>

      <div class="flex-between mt-2">
        <span class="text-muted" id="modeHint">All visual learning, chatbot, and revision features work 100% independently from uploaded notes.</span>
        <button class="btn btn-primary" id="startUploadBtn">⬆️ Upload & Analyze with AI</button>
      </div>
    </div>

    <div class="card mb-3">
      <div class="card-header">
        <h3 class="card-title">My Subjects & Uploaded Materials</h3>
        <button class="btn btn-outline btn-sm" id="refreshMaterialsBtn">↻ Refresh</button>
      </div>
      <div id="subjectsLibrary"><div class="flex"><span class="spinner"></span> Loading your library...</div></div>
    </div>

    <div class="card hidden" id="lectureSyncSection">
      <div class="card-header">
        <div>
          <h3 class="card-title">Optional Lecture Accessibility Workspace</h3>
          <p class="text-muted" style="margin:3px 0 0;">Connect uploaded audio/video recordings with your PDF/PPT notes using semantic similarity.</p>
        </div>
      </div>
      <div id="lectureSyncContent"></div>
    </div>
  `;

  const modeConfig = {
    notes_only: {
      icon: "📄",
      title: "Drag & drop PDF, PPTX, or scanned PDF files here",
      sub: "Or click to browse multiple files • Max 50 MB per document",
      accept: ".pdf,.ppt,.pptx",
      hint: "All visual learning, chatbot, and revision features work 100% independently from uploaded notes.",
    },
    audio: {
      icon: "🎧",
      title: "Drag & drop authorized audio lecture recordings",
      sub: "Supports MP3, WAV, M4A, OGG, FLAC • Transcribed locally with faster-whisper (CPU)",
      accept: ".mp3,.wav,.m4a,.ogg,.flac,.aac,.pdf,.pptx",
      hint: "Optional mode: recordings are transcribed into timestamped segments and matched with your uploaded notes.",
    },
    video: {
      icon: "🎬",
      title: "Drag & drop authorized video lecture recordings",
      sub: "Supports MP4, MKV, AVI, MOV, WEBM • Audio extracted via FFmpeg/PyAV",
      accept: ".mp4,.mkv,.avi,.mov,.webm,.pdf,.pptx",
      hint: "Optional mode: speech is extracted and transcribed locally without blocking notes-only study.",
    },
  };

  const fileInput = document.getElementById("uploadFileInput");
  const dropzone = document.getElementById("uploadDropzone");
  const pendingList = document.getElementById("pendingFilesList");

  const renderPending = () => {
    if (!pendingFiles.length) { pendingList.innerHTML = ""; return; }
    pendingList.innerHTML = `<div class="item-list">${pendingFiles.map((f, i) => `
      <div class="item-row">
        <div class="item-row-main">
          <div class="item-row-title">${UI.esc(f.name)}</div>
          <div class="item-row-sub">${UI.formatBytes(f.size)}</div>
        </div>
        <button class="btn btn-danger btn-sm" data-rm="${i}">Remove</button>
      </div>`).join("")}</div>`;
    pendingList.querySelectorAll("[data-rm]").forEach((btn) => {
      btn.addEventListener("click", () => {
        pendingFiles.splice(Number(btn.dataset.rm), 1);
        renderPending();
      });
    });
  };

  document.getElementById("inputModeTabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-mode]");
    if (!btn) return;
    selectedMode = btn.dataset.mode;
    document.querySelectorAll("#inputModeTabs .tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
    const c = modeConfig[selectedMode];
    document.getElementById("dropIcon").textContent = c.icon;
    document.getElementById("dropTitle").textContent = c.title;
    document.getElementById("dropSub").textContent = c.sub;
    document.getElementById("modeHint").textContent = c.hint;
    fileInput.setAttribute("accept", c.accept);
  });

  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("dragover", (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    pendingFiles.push(...Array.from(e.dataTransfer.files || []));
    renderPending();
  });
  fileInput.addEventListener("change", () => {
    pendingFiles.push(...Array.from(fileInput.files || []));
    fileInput.value = "";
    renderPending();
  });

  document.getElementById("startUploadBtn").addEventListener("click", async () => {
    if (!pendingFiles.length) {
      UI.toast("Please select at least one file to upload.", "error");
      return;
    }
    const fd = new FormData();
    pendingFiles.forEach((f) => fd.append("files", f));
    fd.append("subject_name", document.getElementById("uploadSubjectName").value.trim());
    fd.append("module_name", document.getElementById("uploadModuleName").value.trim());
    fd.append("topic_title", document.getElementById("uploadTopicTitle").value.trim());
    fd.append("input_mode", selectedMode);

    const btn = document.getElementById("startUploadBtn");
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span> Uploading...`;
    try {
      const res = await API.upload("/api/materials/upload", fd);
      UI.toast(`Uploaded ${res.materials.length} file(s)! Processing started.`, "success");
      pendingFiles = [];
      renderPending();
      await App.refreshSubjects();
      await loadLibrary();
    } catch (err) {
      UI.toast(err.message, "error");
    } finally {
      btn.disabled = false;
      btn.innerHTML = `⬆️ Upload & Analyze with AI`;
    }
  });

  const loadLibrary = async () => {
    const [subjects, materials, allModules] = await Promise.all([
      API.get("/api/subjects"),
      API.get("/api/materials"),
      API.get("/api/modules"),
    ]);
    const datalist = document.getElementById("existingSubjectsList");
    if (datalist) datalist.innerHTML = subjects.map((s) => `<option value="${UI.esc(s.name)}">`).join("");

    const lib = document.getElementById("subjectsLibrary");
    if (!lib) return;

    if (!subjects.length) {
      lib.innerHTML = `<div class="empty-state"><div class="empty-icon">📂</div><h4>Your library is empty</h4><p>Upload a PDF or PPTX above to automatically extract topics, build mind maps, and activate your AI Learning Assistant.</p></div>`;
      stopPolling();
      return;
    }

    const anyProcessing = materials.some((m) => m.status === "uploaded" || m.status === "processing");
    if (anyProcessing && !pollTimer) {
      pollTimer = setInterval(loadLibrary, 2500);
    } else if (!anyProcessing) {
      stopPolling();
    }

    lib.innerHTML = subjects.map((s) => {
      const sMats = materials.filter((m) => m.subject_id === s.id);
      const sMods = allModules.filter((mod) => mod.subject_id === s.id);
      return `
        <div class="card-soft mb-2">
          <div class="flex-between mb-1">
            <div class="flex flex-wrap">
              <span style="width:12px;height:12px;border-radius:50%;background:${UI.esc(s.color || "#6D28D9")};display:inline-block;"></span>
              <h4>${UI.esc(s.name)}</h4>
              ${sMods.length ? `<span class="badge badge-success">${sMods.length} module(s)</span>` : ""}
              <span class="badge badge-purple">${s.topics_count} topic(s)</span>
            </div>
            <div class="flex">
              <button class="btn btn-secondary btn-sm" onclick="App.selectSubjectAndGo(${s.id}, 'studio')">Open Studio</button>
              <button class="btn btn-danger btn-sm" data-del-subj="${s.id}">Delete Subject</button>
            </div>
          </div>
          ${sMats.length ? `<div class="item-list mt-1">${sMats.map((m) => `
            <div class="item-row" style="background:var(--surface);">
              <div class="item-row-main">
                <div class="item-row-title">${m.file_type === "audio" ? "🎧" : m.file_type === "video" ? "🎬" : "📄"} ${UI.esc(m.original_filename)}</div>
                <div class="item-row-sub">${UI.esc(m.status_message || "")} • ${UI.formatBytes(m.file_size_bytes)}</div>
                ${m.status === "processing" || m.status === "uploaded" ? `<div class="progress-bar mt-1"><div class="progress-fill" style="width:${m.progress_percent || 15}%"></div></div>` : ""}
              </div>
              <div class="flex">
                <span class="badge ${m.status === "completed" ? "badge-success" : m.status === "error" ? "badge-danger" : "badge-warning"}">${UI.esc(m.status)}</span>
                ${m.status === "completed" ? `<button class="btn btn-outline btn-sm" data-view-mat="${m.id}">View Content</button>` : ""}
                <button class="btn btn-outline btn-sm" data-reproc-mat="${m.id}">↻</button>
                <button class="btn btn-danger btn-sm" data-del-mat="${m.id}">Delete</button>
              </div>
            </div>`).join("")}</div>` : `<p class="text-muted">No files in this subject yet.</p>`}

          ${sMods.length ? `
            <div class="mt-2">
              <div class="text-muted mb-1" style="font-size:0.78rem;font-weight:700;text-transform:uppercase;letter-spacing:0.04em;">Module & Topic Structure</div>
              <div class="item-list">
                ${sMods.map((mod, mi) => `
                  <details class="item-row" style="display:block;background:var(--surface);padding:0;overflow:hidden;" ${mi === 0 ? "open" : ""}>
                    <summary style="cursor:pointer;padding:12px 16px;display:flex;align-items:center;justify-content:space-between;gap:10px;list-style:none;">
                      <div class="flex flex-wrap">
                        <strong>📘 ${UI.esc(mod.display_name)}</strong>
                        ${mod.page_start ? `<span class="badge badge-muted">pp. ${mod.page_start}–${mod.page_end || mod.page_start}</span>` : ""}
                        <span class="badge badge-purple">${mod.topics_count} topic(s)</span>
                        <span class="badge badge-success">${mod.topics_studied || 0}/${mod.topics_count} studied (${mod.progress_percent || 0}%)</span>
                        ${mod.confidence === "uncertain" ? `<span class="badge badge-warning">Review boundaries</span>` : ""}
                      </div>
                      <span class="text-muted" style="font-size:0.8rem;">Toggle ▾</span>
                    </summary>
                    <div style="padding:0 16px 14px;border-top:1px solid var(--border);">
                      <div class="progress-bar mt-1 mb-1"><div class="progress-fill" style="width:${mod.progress_percent || 0}%"></div></div>
                      ${mod.warning_message ? `<p class="text-muted mt-1" style="font-size:0.8rem;">⚠️ ${UI.esc(mod.warning_message)}</p>` : ""}
                      <div class="item-list mt-1">
                        ${(mod.topics || []).map((tp) => {
                          const subs = tp.subtopics || [];
                          return `
                          <details class="item-row" style="display:block;padding:0;background:var(--surface-soft);">
                            <summary style="cursor:pointer;padding:9px 12px;display:flex;align-items:center;justify-content:space-between;gap:10px;list-style:none;">
                              <div class="item-row-main">
                                <div class="item-row-title" style="font-size:0.88rem;">${tp.is_studied ? "✅ " : "→ "}${UI.esc(tp.title)}</div>
                                <div class="item-row-sub">${tp.page_start ? `pp. ${tp.page_start}–${tp.page_end || tp.page_start} • ` : ""}${subs.length} subtopic(s) • ${tp.definitions_count || 0} def(s) • ${tp.formulas_count || 0} formula(s)</div>
                              </div>
                              <div class="flex">
                                <button type="button" class="btn btn-primary btn-sm" onclick="event.preventDefault();event.stopPropagation();App.openTopic(${s.id}, ${mod.id}, ${tp.id})">Open Topic →</button>
                              </div>
                            </summary>
                            ${subs.length ? `<div style="padding:6px 16px 10px 28px;border-top:1px dashed var(--border);font-size:0.82rem;color:var(--text-body);">${subs.map((sb) => `<div style="margin:4px 0;">• ${UI.esc(sb.title)}</div>`).join("")}</div>` : ""}
                          </details>`;
                        }).join("")}
                      </div>
                    </div>
                  </details>
                `).join("")}
              </div>
            </div>
          ` : ""}
        </div>
      `;
    }).join("");

    // Wire events
    lib.querySelectorAll("[data-del-subj]").forEach((b) => b.addEventListener("click", async () => {
      if (!confirm("Delete this subject and all its uploaded materials?")) return;
      await API.del(`/api/subjects/${b.dataset.delSubj}`);
      UI.toast("Subject deleted.", "success");
      await App.refreshSubjects();
      loadLibrary();
    }));
    lib.querySelectorAll("[data-del-mat]").forEach((b) => b.addEventListener("click", async () => {
      if (!confirm("Delete this material?")) return;
      await API.del(`/api/materials/${b.dataset.delMat}`);
      UI.toast("File deleted.", "success");
      await App.refreshSubjects();
      loadLibrary();
    }));
    lib.querySelectorAll("[data-reproc-mat]").forEach((b) => b.addEventListener("click", async () => {
      await API.post(`/api/materials/${b.dataset.reprocMat}/reprocess`);
      UI.toast("Reprocessing started...", "info");
      loadLibrary();
    }));
    lib.querySelectorAll("[data-view-mat]").forEach((b) => b.addEventListener("click", async () => {
      const detail = await API.get(`/api/materials/${b.dataset.viewMat}`);
      const units = detail.contents || [];
      const segs = detail.transcript_segments || [];
      const html = units.length
        ? units.map((u) => `<div class="card-soft mb-1"><strong>${u.unit_type === "slide" ? "Slide" : "Page"} ${u.page_number}: ${UI.esc(u.title)}</strong>${u.used_ocr ? ` <span class="badge badge-warning">OCR</span>` : ""}<p style="margin:6px 0 0;font-size:0.86rem;white-space:pre-wrap;">${UI.esc(u.text)}</p></div>`).join("")
        : (segs.length
          ? `<div class="transcript-list">${segs.map((s) => `<div class="transcript-seg"><span class="ts-badge">${UI.formatTime(s.start_time)}</span><span>${UI.esc(s.text)}</span></div>`).join("")}</div>`
          : `<p class="text-muted">No extracted content available.</p>`);
      UI.openModal(detail.original_filename, html);
    }));

    // Optional Lecture Sync Workspace — only show when real audio/video recordings exist!
    const mediaMats = materials.filter((m) => (m.file_type === "audio" || m.file_type === "video") && m.status === "completed");
    const docMats = materials.filter((m) => ["pdf", "ppt", "pptx"].includes(m.file_type) && m.status === "completed");
    const syncSec = document.getElementById("lectureSyncSection");
    const syncBody = document.getElementById("lectureSyncContent");
    if (mediaMats.length && syncSec && syncBody) {
      syncSec.classList.remove("hidden");
      syncBody.innerHTML = `
        <div class="grid grid-3 mb-2">
          <div class="form-group">
            <label class="form-label">Lecture Recording</label>
            <select id="syncMediaSel" class="select">${mediaMats.map((m) => `<option value="${m.id}" data-type="${m.file_type}">${UI.esc(m.original_filename)}</option>`).join("")}</select>
          </div>
          <div class="form-group">
            <label class="form-label">Notes PDF / PPTX</label>
            <select id="syncDocSel" class="select">${docMats.map((d) => `<option value="${d.id}">${UI.esc(d.original_filename)}</option>`).join("")}</select>
          </div>
          <div class="form-group" style="justify-content:flex-end;">
            <button class="btn btn-primary" id="runSyncBtn" ${docMats.length ? "" : "disabled"}>🔗 Match Transcript to Slides</button>
          </div>
        </div>
        <div id="syncPlayerArea"></div>
        <div id="syncResultsArea"></div>
      `;
      const runSync = document.getElementById("runSyncBtn");
      runSync.addEventListener("click", async () => {
        const mediaId = Number(document.getElementById("syncMediaSel").value);
        const docId = Number(document.getElementById("syncDocSel").value);
        const mediaType = document.getElementById("syncMediaSel").selectedOptions[0].dataset.type;
        try {
          const res = await API.post("/api/lecture/sync", { media_material_id: mediaId, document_material_id: docId });
          document.getElementById("syncPlayerArea").innerHTML = mediaType === "video"
            ? `<video id="syncMediaEl" controls style="width:100%;max-height:280px;border-radius:14px;" src="/api/materials/${mediaId}/file"></video>`
            : `<audio id="syncMediaEl" controls style="width:100%;" src="/api/materials/${mediaId}/file"></audio>`;
          document.getElementById("syncResultsArea").innerHTML = `
            <p class="text-muted mt-2 mb-1">Matched ${res.mappings_count} segment(s). Click any segment to jump the recording to that timestamp.</p>
            <div class="transcript-list">${res.mappings.map((mp) => `
              <div class="transcript-seg" data-seek="${mp.start_time}">
                <span class="ts-badge">${UI.formatTime(mp.start_time)}</span>
                <div style="flex:1;">
                  <div>${UI.esc(mp.transcript_text)}</div>
                  <div class="mt-1 flex flex-wrap">
                    <span class="badge badge-purple">${mp.unit_type === "slide" ? "Slide" : "Page"} ${mp.page_number}</span>
                    <span class="badge ${mp.confidence_label === "strong" ? "badge-success" : mp.confidence_label === "moderate" ? "badge-warning" : "badge-muted"}">${UI.esc(mp.confidence_label)} match (${Math.round((mp.similarity_score || 0) * 100)}%)</span>
                  </div>
                </div>
              </div>`).join("")}</div>
          `;
          document.querySelectorAll("[data-seek]").forEach((el) => el.addEventListener("click", () => {
            const mediaEl = document.getElementById("syncMediaEl");
            if (mediaEl) { mediaEl.currentTime = Number(el.dataset.seek); mediaEl.play(); }
          }));
        } catch (err) {
          UI.toast(err.message, "error");
        }
      });
    } else if (syncSec) {
      syncSec.classList.add("hidden");
    }
  };

  document.getElementById("refreshMaterialsBtn").addEventListener("click", loadLibrary);
  await loadLibrary();
};
