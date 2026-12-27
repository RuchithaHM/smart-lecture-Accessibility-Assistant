"""RAG-based AI Learning Assistant integrated directly with Visual Learning Studio."""

from __future__ import annotations

import re

from backend.services.audio_service import format_timestamp
from backend.services.llm_service import synthesize_grounded_answer
from backend.services.rag_service import search_similar
from backend.services.visual_service import generate_visual


def detect_visual_intent(question: str, response_mode: str = "simple") -> str | None:
    """Detect whether the student is requesting a real interactive visual."""
    q = (question or "").lower()
    if re.search(r"\b(mind\s*map|mindmap|branch\s*map)\b", q):
        return "mindmap"
    if re.search(r"\b(flow\s*chart|flowchart|process\s*flow|step\s*diagram)\b", q):
        return "flowchart"
    if re.search(r"\b(concept\s*diagram|architecture\s*diagram|relationship\s*diagram|block\s*diagram|diagram)\b", q):
        return "concept_diagram"
    if re.search(r"\b(comparison\s*table|compare|difference\s*between|\bvs\.?\b|contrast)\b", q):
        return "comparison"
    if re.search(r"\b(formula\s*sheet|all\s*formulas|equations?)\b", q):
        return "formula_sheet"
    if re.search(r"\b(mnemonic|memory\s*trick|memory\s*aid|how\s*to\s*remember)\b", q):
        return "memory_aids"
    if re.search(r"\b(revision\s*sheet|cheat\s*sheet|visual\s*summary)\b", q):
        return "revision_sheet"
    if response_mode == "visual":
        return "mindmap"
    return None


def _build_topic_meta_from_sources(topic_rows: list, sources: list[dict]) -> dict:
    """Assemble topic metadata from matched DB topics and retrieved chunks."""
    if topic_rows:
        t = topic_rows[0]
        return {
            "title": t.title,
            "summary": t.summary or "",
            "keywords": list(t.keywords or []),
            "definitions": list(t.definitions or []),
            "formulas": list(t.formulas or []),
            "subtopics": list(t.subtopics or []),
            "processes": list(t.processes or []),
            "comparisons": list(t.comparisons or []),
            "source_refs": list(t.source_refs or []),
        }

    # Build lightweight structure from retrieved chunks
    text = " ".join(s.get("text", "") for s in sources)
    from backend.services.topic_service import extract_keywords

    kws = extract_keywords(text, top_k=8)
    refs = []
    for s in sources:
        unit = "Slide" if s.get("unit_type") == "slide" else ("Transcript" if s.get("unit_type") == "transcript" else "p.")
        if unit == "p.":
            refs.append(f"{s.get('filename')} (p.{s.get('page')})")
        elif unit == "Transcript" and s.get("start_time") is not None:
            refs.append(f"{s.get('filename')} ({format_timestamp(s['start_time'])})")
        else:
            refs.append(f"{s.get('filename')} ({unit} {s.get('page')})")

    return {
        "title": kws[0] if kws else "Study Topic",
        "summary": (sources[0]["text"][:300] if sources else ""),
        "keywords": kws,
        "definitions": [],
        "formulas": [],
        "subtopics": [
            {"title": f"Excerpt {i+1}", "points": [s["text"][:160]], "ref": refs[i] if i < len(refs) else ""}
            for i, s in enumerate(sources[:4])
        ],
        "processes": [],
        "comparisons": [],
        "source_refs": refs,
    }


def _detect_effective_mode(question: str, selected_mode: str) -> str:
    q = (question or "").lower()
    if re.search(r"\b(exam|university|marks|10 mark|5 mark)\b", q) and selected_mode == "simple":
        return "exam"
    if re.search(r"\b(step by step|steps)\b", q) and selected_mode == "simple":
        return "step_by_step"
    if re.search(r"\b(example|real[- ]life|analogy)\b", q) and selected_mode == "simple":
        return "example"
    if re.search(r"\b(quick revision|bullet|short summary|tl;dr)\b", q) and selected_mode == "simple":
        return "quick"
    return selected_mode or "simple"


def answer_student_question(
    db,
    question: str,
    user_id: int,
    subject_id: int | None = None,
    response_mode: str = "simple",
    history: list[dict] | None = None,
) -> dict:
    """Run RAG retrieval strictly scoped to the authenticated student's subjects."""
    from backend import models

    # Combine last user turn for better follow-up retrieval
    retrieval_query = question
    if history and len(question.split()) <= 8:
        prev_user = next((m["content"] for m in reversed(history) if m.get("role") == "user"), "")
        if prev_user:
            retrieval_query = f"{prev_user} {question}"

    owned_subject_ids = [
        s.id for s in db.query(models.Subject.id).filter(models.Subject.user_id == user_id).all()
    ]

    # Retrieve from selected owned subject first, or search across ONLY this student's subjects
    sources: list[dict] = []
    if subject_id is not None:
        if subject_id in owned_subject_ids:
            sources = search_similar(retrieval_query, subject_id=subject_id, top_k=5)
    else:
        candidates: list[dict] = []
        for sid in owned_subject_ids:
            candidates.extend(search_similar(retrieval_query, subject_id=sid, top_k=3))
        candidates.sort(key=lambda x: x.get("score", 0.0), reverse=True)
        sources = candidates[:5]

    # Match relevant DB topics strictly owned by this student
    all_topics = []
    if owned_subject_ids:
        topic_query = db.query(models.Topic).filter(models.Topic.subject_id.in_(owned_subject_ids))
        if subject_id is not None and subject_id in owned_subject_ids:
            topic_query = topic_query.filter(models.Topic.subject_id == subject_id)
        all_topics = topic_query.all()

    q_words = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", retrieval_query)}
    matched_topics = []
    for t in all_topics:
        haystack = f"{t.title} {t.summary} {' '.join(t.keywords or [])}".lower()
        score = sum(1 for w in q_words if w in haystack)
        if score > 0:
            matched_topics.append((score, t))
    matched_topics.sort(key=lambda x: x[0], reverse=True)
    top_topics = [t for _, t in matched_topics[:2]]

    # Format citations cleanly for frontend display
    formatted_sources = []
    for s in sources:
        ts_str = format_timestamp(s["start_time"]) if s.get("start_time") is not None else None
        formatted_sources.append(
            {
                "filename": s.get("filename", "Unknown"),
                "page": s.get("page", 1),
                "unit_type": s.get("unit_type", "page"),
                "snippet": (s.get("text") or "")[:220],
                "score": s.get("score", 0.0),
                "timestamp": ts_str,
                "subject_id": s.get("subject_id"),
                "material_id": s.get("material_id"),
            }
        )

    # Check if student asked for quiz questions inside chat
    wants_questions = bool(re.search(r"\b(\d+|five|three|some)?\s*(practice\s*)?questions?\b", question.lower()))
    if wants_questions and (top_topics or sources):
        t_data = _build_topic_meta_from_sources(top_topics, sources)
        kws = t_data.get("keywords") or ["this topic"]
        defs = t_data.get("definitions") or []
        qs = []
        for d in defs[:3]:
            qs.append(f"- **Define {d['term']}** and explain its significance. *({d.get('ref', 'Source notes')})*")
        for kw in kws[: max(0, 5 - len(qs))]:
            qs.append(f"- Explain the role of **{kw}** based on your uploaded notes.")
        reply_text = (
            "### Practice Questions from Your Uploaded Notes\n\n"
            + "\n".join(qs[:5])
            + "\n\n*Want interactive grading? Open the **Revision Room** to take a full scored quiz!*"
        )
        return {
            "content": reply_text,
            "response_mode": response_mode,
            "sources": formatted_sources,
            "visual_payload": None,
        }

    effective_mode = _detect_effective_mode(question, response_mode)
    visual_type = detect_visual_intent(question, response_mode=response_mode)

    if not sources and not top_topics:
        return {
            "content": (
                "I couldn't find matching content in your uploaded materials for that question. "
                "Please upload your PDF or PPT notes in **My Learning** (or select the right subject above), "
                "and I will answer strictly grounded in your sources."
            ),
            "response_mode": effective_mode,
            "sources": [],
            "visual_payload": None,
        }

    topic_meta = _build_topic_meta_from_sources(top_topics, sources)
    answer_text = synthesize_grounded_answer(
        question=question,
        sources=sources,
        mode=effective_mode,
        answer_length="medium",
        topic_meta=topic_meta,
    )

    visual_payload = None
    if visual_type:
        data = generate_visual(visual_type, topic_meta)
        visual_payload = {
            "visual_type": visual_type,
            "title": data.get("title") or f"{visual_type.replace('_', ' ').title()}: {topic_meta.get('title', 'Topic')}",
            "subject_id": subject_id or (top_topics[0].subject_id if top_topics else None),
            "topic_id": top_topics[0].id if top_topics else None,
            "payload": data,
            "source_refs": topic_meta.get("source_refs") or [],
        }
        answer_text += (
            f"\n\n✨ I generated an interactive **{visual_type.replace('_', ' ').title()}** below from your uploaded notes. "
            "You can explore it directly or click **Save to Studio** to keep it in My Learning!"
        )

    return {
        "content": answer_text,
        "response_mode": effective_mode,
        "sources": formatted_sources,
        "visual_payload": visual_payload,
    }
