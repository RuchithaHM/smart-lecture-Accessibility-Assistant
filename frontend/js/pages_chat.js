/* Module 5: AI Learning Assistant (RAG Chatbot + Visual Learning Studio Integration) */
window.Pages = window.Pages || {};

window.Pages.chat = async function (container) {
  const subjects = await API.get("/api/subjects");
  let convs = await API.get("/api/chat/conversations");
  let activeConvId = convs.length ? convs[0].id : null;
  let activeSubjectId = App.state.subjectId || "";
  let responseMode = "simple";

  const modes = [
    { id: "simple", label: "Simple Explanation" },
    { id: "detailed", label: "Detailed Explanation" },
    { id: "example", label: "Example-Based" },
    { id: "step_by_step", label: "Step-by-Step" },
    { id: "exam", label: "Exam-Oriented Answer" },
    { id: "visual", label: "Visual Explanation" },
    { id: "quick", label: "Quick Revision" },
  ];

  const suggestions = [
    "Explain this topic in simple English",
    "Give me a mind map",
    "Create a flowchart",
    "Compare the key concepts in a table",
    "Give me an exam-oriented answer",
    "Generate five questions from this topic",
  ];

  container.innerHTML = `
    <div class="chat-layout">
      <aside class="chat-sidebar">
        <button class="btn btn-primary" id="newChatBtn" style="width:100%;">+ New Conversation</button>
        <div class="form-group" style="margin:0;">
          <label class="form-label">Search Scope</label>
          <select id="chatSubjectSel" class="select">
            <option value="">All Uploaded Subjects</option>
            ${subjects.map((s) => `<option value="${s.id}" ${String(s.id) === String(activeSubjectId) ? "selected" : ""}>${UI.esc(s.name)}</option>`).join("")}
          </select>
        </div>
        <div class="chat-history-list" id="chatHistoryList"></div>
      </aside>

      <section class="chat-main">
        <div class="chat-header">
          <div class="flex">
            <div style="width:38px;height:38px;border-radius:12px;background:var(--accent-grad);color:#fff;display:flex;align-items:center;justify-content:center;font-size:1.2rem;">🤖</div>
            <div>
              <div style="font-weight:700;font-size:0.96rem;">SmartLecture AI Assistant</div>
              <div class="text-muted" style="font-size:0.75rem;">Source-grounded RAG • Creates real interactive visuals</div>
            </div>
          </div>
          <div class="flex flex-wrap">
            <select id="chatModeSel" class="select" style="width:auto;">
              ${modes.map((m) => `<option value="${m.id}">${m.label}</option>`).join("")}
            </select>
            <button class="btn btn-outline btn-sm" id="clearChatBtn">Clear</button>
          </div>
        </div>

        <div class="chat-messages" id="chatMessages"></div>

        <div class="chat-suggestions" id="chatSuggestions">
          ${suggestions.map((s) => `<button class="suggestion-pill" data-q="${UI.esc(s)}">${UI.esc(s)}</button>`).join("")}
        </div>

        <form class="chat-input-bar" id="chatForm">
          <input type="text" id="chatInput" class="input" placeholder="Ask any doubt from your notes, or say 'Give me a mind map'..." autocomplete="off" />
          <button type="submit" class="btn btn-primary" id="chatSendBtn">Send</button>
        </form>
      </section>
    </div>
  `;

  const renderHistory = () => {
    const list = document.getElementById("chatHistoryList");
    if (!convs.length) {
      list.innerHTML = `<p class="text-muted" style="font-size:0.8rem;text-align:center;">No saved chats yet.</p>`;
      return;
    }
    list.innerHTML = convs.map((c) => `
      <div class="chat-history-item ${c.id === activeConvId ? "active" : ""}" data-cid="${c.id}">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${UI.esc(c.title)}</span>
        <button class="btn btn-danger btn-sm" style="padding:2px 7px;font-size:0.72rem;" data-del-c="${c.id}">×</button>
      </div>
    `).join("");

    list.querySelectorAll("[data-cid]").forEach((item) => item.addEventListener("click", async (e) => {
      if (e.target.dataset.delC) return;
      activeConvId = Number(item.dataset.cid);
      renderHistory();
      await loadMessages();
    }));
    list.querySelectorAll("[data-del-c]").forEach((btn) => btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      const id = Number(btn.dataset.delC);
      await API.del(`/api/chat/conversations/${id}`);
      convs = await API.get("/api/chat/conversations");
      activeConvId = convs.length ? convs[0].id : null;
      renderHistory();
      await loadMessages();
    }));
  };

  const appendMessage = async (msg) => {
    const box = document.getElementById("chatMessages");
    const div = document.createElement("div");
    div.className = `chat-bubble ${msg.role}`;

    if (msg.role === "user") {
      div.textContent = msg.content;
      box.appendChild(div);
    } else {
      const citations = (msg.sources || []).map((s) => {
        const ref = s.timestamp ? `${s.filename} @ ${s.timestamp}` : `${s.filename} (${s.unit_type === "slide" ? "Slide " : "p."}${s.page})`;
        return `<span class="citation-chip" title="${UI.esc(s.snippet || "")}">📄 ${UI.esc(ref)}</span>`;
      }).join("");
      div.innerHTML = `
        <div class="markdown-output">${UI.renderMarkdown(msg.content)}</div>
        ${msg.visual_payload ? `<div class="mt-2 card" style="padding:14px;" id="chatVis_${msg.id || Date.now()}"><div class="flex-between mb-1"><span class="badge badge-purple">Embedded Visual: ${UI.esc(msg.visual_payload.visual_type)}</span><button class="btn btn-primary btn-sm" data-save-vis="1">💾 Save to Studio</button></div><div class="vis-target"></div></div>` : ""}
        ${citations ? `<div class="citation-list">${citations}</div>` : ""}
      `;
      box.appendChild(div);

      if (msg.visual_payload) {
        const target = div.querySelector(".vis-target");
        await Visuals.renderInto(target, msg.visual_payload.visual_type, msg.visual_payload.payload);
        const saveBtn = div.querySelector("[data-save-vis]");
        saveBtn.addEventListener("click", async () => {
          const subjId = msg.visual_payload.subject_id || (subjects[0] && subjects[0].id);
          if (!subjId) { UI.toast("Create or upload a subject first.", "error"); return; }
          await API.post("/api/visuals/save", {
            subject_id: subjId,
            topic_id: msg.visual_payload.topic_id || null,
            visual_type: msg.visual_payload.visual_type,
            title: msg.visual_payload.title || "Saved Chat Visual",
            payload: msg.visual_payload.payload,
            source_refs: msg.visual_payload.source_refs || [],
          });
          saveBtn.textContent = "✓ Saved!";
          saveBtn.disabled = true;
          UI.toast("Saved visual to Visual Learning Studio!", "success");
        });
      }
    }
    box.scrollTop = box.scrollHeight;
  };

  const loadMessages = async () => {
    const box = document.getElementById("chatMessages");
    box.innerHTML = "";
    if (!activeConvId) {
      box.innerHTML = `<div class="empty-state"><div class="empty-icon">🤖</div><h4>Hi! I'm your AI Learning Assistant.</h4><p>Ask any question from your uploaded notes, or request a <strong>mind map</strong>, <strong>flowchart</strong>, or <strong>comparison table</strong> directly in chat!</p></div>`;
      return;
    }
    const msgs = await API.get(`/api/chat/conversations/${activeConvId}/messages`);
    if (!msgs.length) {
      box.innerHTML = `<div class="empty-state"><div class="empty-icon">💬</div><h4>Start your study conversation</h4><p>Try one of the suggested prompts below.</p></div>`;
      return;
    }
    for (const m of msgs) await appendMessage(m);
  };

  const ensureConv = async () => {
    if (activeConvId) return activeConvId;
    const created = await API.post("/api/chat/conversations", {
      subject_id: activeSubjectId ? Number(activeSubjectId) : null,
      title: "New Study Chat",
      response_mode: responseMode,
    });
    activeConvId = created.id;
    convs = await API.get("/api/chat/conversations");
    renderHistory();
    return activeConvId;
  };

  const sendMessage = async (text) => {
    const clean = (text || "").trim();
    if (!clean) return;
    const input = document.getElementById("chatInput");
    const sendBtn = document.getElementById("chatSendBtn");
    input.value = "";
    sendBtn.disabled = true;

    const cid = await ensureConv();
    const box = document.getElementById("chatMessages");
    if (box.querySelector(".empty-state")) box.innerHTML = "";
    await appendMessage({ role: "user", content: clean });

    const loader = document.createElement("div");
    loader.className = "chat-bubble assistant";
    loader.innerHTML = `<div class="flex"><span class="spinner"></span> Searching your notes & preparing answer...</div>`;
    box.appendChild(loader);
    box.scrollTop = box.scrollHeight;

    try {
      const res = await API.post(`/api/chat/conversations/${cid}/messages`, {
        message: clean,
        response_mode: responseMode,
        subject_id: activeSubjectId ? Number(activeSubjectId) : null,
      });
      loader.remove();
      await appendMessage(res.assistant_message);
      convs = await API.get("/api/chat/conversations");
      renderHistory();
    } catch (err) {
      loader.innerHTML = `Error: ${UI.esc(err.message)}`;
    } finally {
      sendBtn.disabled = false;
      input.focus();
    }
  };

  document.getElementById("chatForm").addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage(document.getElementById("chatInput").value);
  });
  document.getElementById("chatSuggestions").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-q]");
    if (btn) sendMessage(btn.dataset.q);
  });
  document.getElementById("chatModeSel").addEventListener("change", (e) => { responseMode = e.target.value; });
  document.getElementById("chatSubjectSel").addEventListener("change", (e) => { activeSubjectId = e.target.value; });
  document.getElementById("newChatBtn").addEventListener("click", async () => {
    activeConvId = null;
    await ensureConv();
    await loadMessages();
  });
  document.getElementById("clearChatBtn").addEventListener("click", async () => {
    if (!activeConvId) return;
    await API.del(`/api/chat/conversations/${activeConvId}`);
    convs = await API.get("/api/chat/conversations");
    activeConvId = convs.length ? convs[0].id : null;
    renderHistory();
    await loadMessages();
  });

  renderHistory();
  await loadMessages();
};
