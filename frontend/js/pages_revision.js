/* Module 7: Revision Room (Active Recall, Quick Revision, Flashcards, Practice Quizzes & Recommendations) */
window.Pages = window.Pages || {};

window.Pages.revision = async function (container) {
  const subjects = await API.get("/api/subjects");
  if (!subjects.length) {
    container.innerHTML = `<div class="card"><div class="empty-state"><div class="empty-icon">⚡</div><h4>Revision Room is ready!</h4><p>Upload study notes in <strong>My Learning</strong> to unlock active recall prompts, flashcards, and auto-graded practice quizzes.</p><button class="btn btn-primary" onclick="App.navigate('learning')">Upload Notes</button></div></div>`;
    return;
  }

  let activeSubjectId = App.state.subjectId || subjects[0].id;
  let activeTab = "flashcards";

  container.innerHTML = `
    <div class="card mb-3">
      <div class="flex-between">
        <div class="tabs" id="revTabs">
          <button class="tab-btn active" data-rt="flashcards">🃏 Flashcards</button>
          <button class="tab-btn" data-rt="quiz">📝 Practice Quiz</button>
          <button class="tab-btn" data-rt="recall">🧠 Active Recall</button>
          <button class="tab-btn" data-rt="quick">⚡ Quick Revision</button>
          <button class="tab-btn" data-rt="recs">🎯 Recommendations</button>
        </div>
        <select id="revSubjectSel" class="select" style="width:auto;min-width:200px;">
          ${subjects.map((s) => `<option value="${s.id}" ${s.id === activeSubjectId ? "selected" : ""}>${UI.esc(s.name)}</option>`).join("")}
        </select>
      </div>
    </div>
    <div id="revBody"></div>
  `;

  const renderFlashcards = async (body) => {
    let cards = await API.get(`/api/revision/flashcards?subject_id=${activeSubjectId}`);
    let idx = 0;

    const draw = () => {
      if (!cards.length) {
        body.innerHTML = `<div class="card"><div class="empty-state"><div class="empty-icon">🃏</div><h4>No flashcards yet for this subject</h4><p>Generate flip flashcards directly from extracted definitions, formulas, and key points.</p><button class="btn btn-primary" id="genCardsBtn">✨ Generate Flashcards</button></div></div>`;
        document.getElementById("genCardsBtn").addEventListener("click", async () => {
          const res = await API.post("/api/revision/flashcards/generate", { subject_id: activeSubjectId, count: 10 });
          UI.toast(`Generated ${res.generated} flashcard(s)!`, "success");
          cards = res.flashcards;
          idx = 0;
          draw();
        });
        return;
      }

      const card = cards[idx % cards.length];
      body.innerHTML = `
        <div class="card">
          <div class="flex-between mb-2">
            <div>
              <strong>Card ${(idx % cards.length) + 1} of ${cards.length}</strong>
              <span class="badge ${card.status === "know" ? "badge-success" : card.status === "review" ? "badge-warning" : "badge-muted"} ml-1">${UI.esc(card.status)}</span>
            </div>
            <button class="btn btn-secondary btn-sm" id="genMoreCardsBtn">+ Generate More</button>
          </div>
          <div class="flashcard-stage mb-2">
            <div class="flashcard-inner" id="fcInner">
              <div class="flashcard-face flashcard-front">
                <span class="badge badge-purple mb-2">QUESTION (Click to flip)</span>
                <h3 style="font-size:1.25rem;line-height:1.4;">${UI.esc(card.question)}</h3>
                ${card.source_ref ? `<span class="text-muted mt-2" style="font-size:0.78rem;">📄 ${UI.esc(card.source_ref)}</span>` : ""}
              </div>
              <div class="flashcard-face flashcard-back">
                <span class="badge" style="background:rgba(255,255,255,0.2);color:#fff;margin-bottom:12px;">ANSWER</span>
                <p style="font-size:1.02rem;line-height:1.55;margin:0;">${UI.esc(card.answer)}</p>
              </div>
            </div>
          </div>
          <div class="flex" style="justify-content:center;gap:14px;flex-wrap:wrap;margin-top:20px;">
            <button class="btn btn-outline" id="fcPrevBtn">← Prev</button>
            <button class="btn btn-danger" id="fcReviewBtn">🔁 Need Revision</button>
            <button class="btn btn-success" id="fcKnowBtn">✅ Know This</button>
            <button class="btn btn-outline" id="fcNextBtn">Next →</button>
          </div>
        </div>
      `;

      document.getElementById("fcInner").addEventListener("click", (e) => e.currentTarget.classList.toggle("flipped"));
      document.getElementById("fcPrevBtn").addEventListener("click", () => { idx = (idx - 1 + cards.length) % cards.length; draw(); });
      document.getElementById("fcNextBtn").addEventListener("click", () => { idx = (idx + 1) % cards.length; draw(); });
      document.getElementById("fcKnowBtn").addEventListener("click", async () => {
        await API.post(`/api/revision/flashcards/${card.id}/review`, { status: "know" });
        card.status = "know";
        UI.toast("Marked as Known!", "success");
        idx = (idx + 1) % cards.length;
        draw();
      });
      document.getElementById("fcReviewBtn").addEventListener("click", async () => {
        await API.post(`/api/revision/flashcards/${card.id}/review`, { status: "review" });
        card.status = "review";
        UI.toast("Added to revision queue.", "info");
        idx = (idx + 1) % cards.length;
        draw();
      });
      document.getElementById("genMoreCardsBtn").addEventListener("click", async () => {
        const res = await API.post("/api/revision/flashcards/generate", { subject_id: activeSubjectId, count: 6 });
        UI.toast(`Added ${res.generated} new flashcard(s).`, "success");
        cards = await API.get(`/api/revision/flashcards?subject_id=${activeSubjectId}`);
        draw();
      });
    };
    draw();
  };

  const renderQuiz = async (body) => {
    body.innerHTML = `
      <div class="card mb-2">
        <div class="flex-between">
          <div>
            <h3 class="card-title">Practice Quiz (Source-Grounded)</h3>
            <p class="text-muted" style="margin:3px 0 0;">MCQ, short-answer, concept & application questions generated from your notes.</p>
          </div>
          <div class="flex">
            <select id="quizCountSel" class="select" style="width:auto;">
              <option value="5">5 Questions</option>
              <option value="8">8 Questions</option>
              <option value="10">10 Questions</option>
            </select>
            <button class="btn btn-primary" id="genQuizBtn">✨ Generate Quiz</button>
          </div>
        </div>
      </div>
      <div id="quizArea"></div>
    `;

    const displayQuiz = (questions) => {
      const qa = document.getElementById("quizArea");
      if (!questions.length) {
        qa.innerHTML = `<div class="card"><div class="empty-state"><p>Click <strong>Generate Quiz</strong> to create practice questions from your uploaded notes.</p></div></div>`;
        return;
      }
      const selected = {};
      qa.innerHTML = `
        <div class="item-list">
          ${questions.map((q, i) => `
            <div class="card" data-qid="${q.id}">
              <div class="flex-between mb-1">
                <span class="badge badge-purple">Q${i + 1} • ${UI.esc(q.question_type.toUpperCase())}</span>
                ${q.source_ref ? `<span class="text-muted" style="font-size:0.78rem;">📄 ${UI.esc(q.source_ref)}</span>` : ""}
              </div>
              <p style="font-weight:600;margin:8px 0 12px;white-space:pre-line;">${UI.esc(q.question_text)}</p>
              ${q.question_type === "mcq" && q.options.length
                ? q.options.map((opt) => `<div class="quiz-option" data-opt="${UI.esc(opt)}"><span>○</span><span>${UI.esc(opt)}</span></div>`).join("")
                : `<textarea class="textarea" rows="3" placeholder="Type your answer here..." data-text-ans="${q.id}"></textarea>`}
            </div>
          `).join("")}
        </div>
        <div class="mt-2 flex" style="justify-content:flex-end;">
          <button class="btn btn-primary" id="submitQuizBtn">✅ Submit Quiz & Calculate Score</button>
        </div>
      `;

      qa.querySelectorAll(".card[data-qid]").forEach((cardEl) => {
        const qid = Number(cardEl.dataset.qid);
        cardEl.querySelectorAll(".quiz-option").forEach((optEl) => {
          optEl.addEventListener("click", () => {
            cardEl.querySelectorAll(".quiz-option").forEach((o) => { o.classList.remove("selected"); o.firstChild.textContent = "○"; });
            optEl.classList.add("selected");
            optEl.firstChild.textContent = "●";
            selected[qid] = optEl.dataset.opt;
          });
        });
        const ta = cardEl.querySelector("textarea");
        if (ta) ta.addEventListener("input", () => { selected[qid] = ta.value; });
      });

      document.getElementById("submitQuizBtn").addEventListener("click", async () => {
        const answers = questions.map((q) => ({ question_id: q.id, answer: selected[q.id] || "" }));
        const res = await API.post("/api/revision/quiz/submit", { subject_id: activeSubjectId, answers });
        if (res.reward && window.Gamification) Gamification.celebrate(res.reward);
        qa.innerHTML = `
          <div class="card mb-2" style="background:linear-gradient(135deg,#4C1D95,#7C3AED);color:#fff;">
            <h2>Your Score: ${res.score_percent}% (${res.correct_count} / ${res.total_questions})</h2>
            <p style="margin:6px 0 0;opacity:0.9;">Topic mastery & progress analytics have been updated in real time.</p>
          </div>
          <div class="item-list">
            ${res.results.map((r, i) => `
              <div class="card">
                <div class="flex-between mb-1">
                  <strong>Q${i + 1}: ${UI.esc(r.question_text.slice(0, 120))}</strong>
                  <span class="badge ${r.is_correct ? "badge-success" : "badge-danger"}">${r.is_correct ? "Correct" : "Needs Review"}</span>
                </div>
                <p style="margin:4px 0;font-size:0.87rem;"><strong>Your answer:</strong> ${UI.esc(r.student_answer || "(blank)")}</p>
                <p style="margin:4px 0;font-size:0.87rem;"><strong>Reference answer:</strong> ${UI.esc(r.correct_answer)}</p>
                <p class="text-muted" style="margin:4px 0 0;font-size:0.83rem;">${UI.esc(r.feedback)}</p>
              </div>
            `).join("")}
          </div>
        `;
        UI.toast(`Quiz scored: ${res.score_percent}%!`, "success");
      });
    };

    const existing = await API.get(`/api/revision/quiz/questions?subject_id=${activeSubjectId}`);
    displayQuiz(existing.slice(0, 5));

    document.getElementById("genQuizBtn").addEventListener("click", async () => {
      const count = Number(document.getElementById("quizCountSel").value);
      const res = await API.post("/api/revision/quiz/generate", { subject_id: activeSubjectId, count });
      UI.toast(`Generated ${res.generated} practice question(s)!`, "success");
      displayQuiz(res.questions);
    });
  };

  const renderRecall = async (body) => {
    const prompts = await API.get(`/api/revision/active-recall?subject_id=${activeSubjectId}`);
    if (!prompts.length) {
      body.innerHTML = `<div class="card"><div class="empty-state"><p>No active recall prompts found yet.</p></div></div>`;
      return;
    }
    body.innerHTML = `<div class="grid grid-2">${prompts.map((p, i) => `
      <div class="card">
        <span class="badge badge-purple mb-1">${UI.esc(p.topic_title)}</span>
        <h4 class="mb-2">${UI.esc(p.prompt)}</h4>
        <div class="card-soft hidden" id="recAns_${i}">
          <p style="margin:0;font-size:0.9rem;">${UI.esc(p.answer)}</p>
          ${p.source_ref ? `<span class="badge badge-muted mt-1">📄 ${UI.esc(p.source_ref)}</span>` : ""}
        </div>
        <button class="btn btn-secondary btn-sm mt-1" data-reveal="${i}">👁️ Reveal Answer</button>
      </div>
    `).join("")}</div>`;
    body.querySelectorAll("[data-reveal]").forEach((btn) => btn.addEventListener("click", async () => {
      const idx = Number(btn.dataset.reveal);
      const ans = document.getElementById(`recAns_${idx}`);
      const shown = !ans.classList.contains("hidden");
      ans.classList.toggle("hidden");
      btn.textContent = shown ? "👁️ Reveal Answer" : "Hide Answer";
      if (!shown && !btn.dataset.recorded) {
        btn.dataset.recorded = "1";
        const p = prompts[idx];
        if (p && p.topic_id) {
          try {
            const res = await API.post("/api/revision/active-recall/complete", {
              topic_id: p.topic_id,
              prompt: p.prompt || "",
            });
            if (res.reward && window.Gamification) Gamification.celebrate(res.reward);
          } catch (_e) {}
        }
      }
    }));
  };

  const renderQuick = async (body) => {
    const topics = await API.get(`/api/topics?subject_id=${activeSubjectId}`);
    body.innerHTML = topics.length ? `<div class="grid grid-2">${topics.map((t) => `
      <div class="card">
        <h4 class="mb-1">${UI.esc(t.title)}</h4>
        <p class="text-muted mb-2">${UI.esc((t.summary || "").slice(0, 220))}</p>
        ${(t.keywords || []).length ? `<div class="keyword-cloud mb-2">${t.keywords.slice(0, 8).map((k) => `<span class="keyword-pill">${UI.esc(k)}</span>`).join("")}</div>` : ""}
        ${(t.formulas || []).length ? `<div class="mb-1">${t.formulas.slice(0, 2).map((f) => `<div class="formula-expr" style="font-size:0.86rem;display:block;">${UI.esc(f.formula)}</div>`).join("")}</div>` : ""}
        <button class="btn btn-outline btn-sm" onclick="App.navigate('studio')">Open Full Visual Sheet →</button>
      </div>
    `).join("")}</div>` : `<div class="card"><div class="empty-state"><p>No topics extracted yet.</p></div></div>`;
  };

  const renderRecs = async (body) => {
    const stats = await API.get("/api/dashboard");
    const recs = stats.recommendations || [];
    body.innerHTML = recs.length
      ? `<div class="card"><h3 class="card-title mb-2">Personalized Revision Recommendations</h3><div class="item-list">${recs.map((r) => `
          <div class="item-row">
            <div class="item-row-main">
              <div class="item-row-title">${UI.esc(r.title)}</div>
              <div class="item-row-sub">${UI.esc(r.reason)}</div>
            </div>
            <span class="badge ${r.priority === "high" ? "badge-danger" : "badge-warning"}">${UI.esc(r.priority)} priority</span>
          </div>`).join("")}</div></div>`
      : `<div class="card"><div class="empty-state"><div class="empty-icon">🌟</div><h4>You're all caught up!</h4><p>Recommendations appear automatically from your actual quiz scores, flashcards marked for review, and unstudied topics.</p></div></div>`;
  };

  const loadTab = () => {
    const body = document.getElementById("revBody");
    if (activeTab === "flashcards") return renderFlashcards(body);
    if (activeTab === "quiz") return renderQuiz(body);
    if (activeTab === "recall") return renderRecall(body);
    if (activeTab === "quick") return renderQuick(body);
    if (activeTab === "recs") return renderRecs(body);
  };

  document.getElementById("revTabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-rt]");
    if (!btn) return;
    activeTab = btn.dataset.rt;
    document.querySelectorAll("#revTabs .tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
    loadTab();
  });
  document.getElementById("revSubjectSel").addEventListener("change", (e) => {
    activeSubjectId = Number(e.target.value);
    loadTab();
  });

  await loadTab();
};
