"""Grounded quiz, active recall, and flashcard generator + real scoring."""

from __future__ import annotations

import random
import re


def generate_flashcards_from_topics(topics: list, count: int = 8) -> list[dict]:
    """Generate flashcards strictly grounded in topic definitions, formulas, and subtopics."""
    cards: list[dict] = []
    seen_q: set[str] = set()

    for t in topics:
        t_ref = (t.source_refs[0] if t.source_refs else "")
        for d in (t.definitions or []):
            q = f"What is {d['term']}?"
            if q.lower() not in seen_q:
                seen_q.add(q.lower())
                cards.append(
                    {
                        "topic_id": t.id,
                        "question": q,
                        "answer": d["definition"],
                        "source_ref": d.get("ref") or t_ref,
                    }
                )
        for f in (t.formulas or []):
            q = f"Write the formula related to: {f.get('when_to_use', t.title)[:90]}"
            if q.lower() not in seen_q:
                seen_q.add(q.lower())
                cards.append(
                    {
                        "topic_id": t.id,
                        "question": q,
                        "answer": f"Formula: {f['formula']}",
                        "source_ref": f.get("ref") or t_ref,
                    }
                )
        for sub in (t.subtopics or [])[:2]:
            pts = sub.get("points") or []
            if pts:
                q = f"Summarize key points of: {sub.get('title', t.title)}"
                if q.lower() not in seen_q:
                    seen_q.add(q.lower())
                    cards.append(
                        {
                            "topic_id": t.id,
                            "question": q,
                            "answer": " • ".join(pts[:3]),
                            "source_ref": sub.get("ref") or t_ref,
                        }
                    )
        if t.summary and len(cards) < count:
            q = f"Briefly explain: {t.title}"
            if q.lower() not in seen_q:
                seen_q.add(q.lower())
                cards.append(
                    {
                        "topic_id": t.id,
                        "question": q,
                        "answer": t.summary[:300],
                        "source_ref": t_ref,
                    }
                )

    return cards[:count]


def generate_quiz_questions_from_topics(
    topics: list,
    count: int = 5,
    question_types: list[str] | None = None,
) -> list[dict]:
    """Generate MCQ, short-answer, concept, and application questions grounded in uploaded notes."""
    allowed = set(question_types or ["mcq", "short", "concept", "application"])
    all_defs = []
    all_terms = []
    for t in topics:
        for d in (t.definitions or []):
            all_defs.append((t, d))
            all_terms.append(d["term"])
        all_terms.extend(t.keywords or [])

    # Unique distractor pool
    unique_terms = list(dict.fromkeys([x for x in all_terms if x and len(x) <= 42]))
    questions: list[dict] = []
    rng = random.Random()

    # 1. MCQs from real definitions
    if "mcq" in allowed:
        for t, d in all_defs:
            if len(questions) >= count:
                break
            term = d["term"]
            desc = re.sub(re.escape(term), "_____", d["definition"], flags=re.I)
            distractors = [x for x in unique_terms if x.lower() != term.lower()]
            rng.shuffle(distractors)
            options = [term] + distractors[:3]
            while len(options) < 4:
                options.append(f"None of the above ({len(options)})")
            rng.shuffle(options)
            questions.append(
                {
                    "topic_id": t.id,
                    "question_type": "mcq",
                    "question_text": f"Which concept matches this description from your notes?\n\"{desc[:220]}\"",
                    "options": options,
                    "correct_answer": term,
                    "explanation": f"{term}: {d['definition']}",
                    "source_ref": d.get("ref") or (t.source_refs[0] if t.source_refs else ""),
                }
            )

    # 2. Concept / Short / Application questions from real topics
    for t in topics:
        if len(questions) >= count:
            break
        ref = t.source_refs[0] if t.source_refs else ""
        if "short" in allowed and t.summary and len(questions) < count:
            kws = ", ".join((t.keywords or [])[:3])
            questions.append(
                {
                    "topic_id": t.id,
                    "question_type": "short",
                    "question_text": f"In your own words, briefly explain '{t.title}' (mention key ideas from your notes).",
                    "options": [],
                    "correct_answer": t.summary[:280],
                    "explanation": f"Key terms to include: {kws}" if kws else t.summary[:240],
                    "source_ref": ref,
                }
            )
        if "concept" in allowed and t.definitions and len(questions) < count:
            d = t.definitions[0]
            questions.append(
                {
                    "topic_id": t.id,
                    "question_type": "concept",
                    "question_text": f"Explain the core concept of '{d['term']}' and why it matters in {t.title}.",
                    "options": [],
                    "correct_answer": d["definition"],
                    "explanation": d["definition"],
                    "source_ref": d.get("ref") or ref,
                }
            )
        if "application" in allowed and t.processes and len(questions) < count:
            proc = t.processes[0]
            steps = " -> ".join(proc.get("steps") or [])
            questions.append(
                {
                    "topic_id": t.id,
                    "question_type": "application",
                    "question_text": f"List the logical sequence of steps involved in '{proc.get('title', t.title)}'.",
                    "options": [],
                    "correct_answer": steps,
                    "explanation": f"Correct sequence: {steps}",
                    "source_ref": proc.get("ref") or ref,
                }
            )

    return questions[:count]


def grade_answer(question, student_answer: str) -> tuple[bool, str]:
    """Grade MCQ strictly and short/concept/application answers via key-term overlap."""
    ans = (student_answer or "").strip()
    correct = (question.correct_answer or "").strip()

    if not ans:
        return False, "No answer provided."

    if question.question_type == "mcq":
        is_ok = ans.lower() == correct.lower()
        return is_ok, "Correct!" if is_ok else f"Expected: {correct}"

    # For open-ended questions, check overlap of significant words from the grounded reference answer
    ref_words = {w.lower() for w in re.findall(r"[A-Za-z0-9]{4,}", correct)}
    stu_words = {w.lower() for w in re.findall(r"[A-Za-z0-9]{4,}", ans)}
    if not ref_words:
        is_ok = len(ans) >= 8
        return is_ok, "Answer recorded." if is_ok else "Please write a bit more detail."

    overlap = len(ref_words & stu_words) / min(len(ref_words), 8)
    is_ok = overlap >= 0.30
    pct = min(100, int(round(overlap * 100)))
    feedback = (
        f"Good understanding (~{pct}% key-term match with your notes)."
        if is_ok
        else f"Needs revision (~{pct}% key-term match). Compare with reference answer."
    )
    return is_ok, feedback
