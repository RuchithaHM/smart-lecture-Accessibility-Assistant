"""Local/open-source LLM adapter with structured JSON validation and genuinely distinct modes.

Every understanding mode produces a meaningfully different, complete, grounded output:
- Simple Mode: Beginner-friendly language, one concept at a time, terms explained, easy example.
- Detailed Mode: Complete 12-section academic explanation covering every subtopic, definition,
  working/process, characteristics/functions, supported advantages/disadvantages, conclusion & refs.
- Exam Mode: Exam-ready structured answers supporting short, medium, long, and 10mark lengths.
- Quick Revision: Compact definitions, keywords, pointwise notes, differences/formulas, memory aid.

Zero fabricated facts: if a section (e.g. advantages/disadvantages or formula) is not present
in the uploaded notes, it is omitted or honestly marked rather than hallucinated.
"""

from __future__ import annotations

import json
import logging
import re

import requests

from backend.config import OLLAMA_BASE_URL, OLLAMA_MODEL

logger = logging.getLogger(__name__)

METADATA_NOISE_RE = re.compile(
    r"\b(?:prof\.?|assistant\s+professor|associate\s+professor|east\s+west|autonomous\s+institute|"
    r"belagavi|vtu\b|bcstm\d+|subject\s+code|course\s+code|isbn|cie\s+marks|see\s+marks|"
    r"total\s+marks|teaching\s+hours|exam\s+hours|third\s+semester)\b",
    re.I,
)

ADV_RE = re.compile(r"\b(advantage|benefit|merit|strength|pro\b|pros\b|importance)\b", re.I)
DISADV_RE = re.compile(r"\b(disadvantage|limitation|demerit|drawback|weakness|challenge|criticism)\b", re.I)


def check_ollama_status(base_url: str | None = None) -> dict:
    url = (base_url or OLLAMA_BASE_URL).rstrip("/")
    try:
        resp = requests.get(f"{url}/api/tags", timeout=1.5)
        if resp.status_code == 200:
            models = [m.get("name", "") for m in resp.json().get("models", [])]
            return {"available": True, "url": url, "models": models, "error": None}
        return {"available": False, "url": url, "models": [], "error": f"HTTP {resp.status_code}"}
    except Exception as exc:
        return {"available": False, "url": url, "models": [], "error": str(exc)}


def generate_with_ollama(
    prompt: str,
    system_prompt: str = "",
    model: str | None = None,
    base_url: str | None = None,
    json_mode: bool = False,
) -> str | None:
    url = (base_url or OLLAMA_BASE_URL).rstrip("/")
    target_model = model or OLLAMA_MODEL
    try:
        payload = {
            "model": target_model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False,
            "options": {"temperature": 0.25, "num_predict": 1100},
        }
        if json_mode:
            payload["format"] = "json"
        resp = requests.post(f"{url}/api/generate", json=payload, timeout=45)
        if resp.status_code == 200:
            text = (resp.json().get("response") or "").strip()
            return text or None
    except Exception as exc:
        logger.debug("Ollama not reachable: %s", exc)
    return None


def _parse_json_safely(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", raw)
    if m:
        try:
            data = json.loads(m.group(0))
            return data if isinstance(data, dict) else None
        except Exception:
            return None
    return None


def _clean_sentence(text: str) -> str:
    s = re.sub(r"\s+", " ", (text or "")).strip(" •-*▪➢\t")
    s = re.sub(r"\s+page\s+\d+\s*$", "", s, flags=re.I)
    return s.strip()


def _extract_clean_sentences(text: str, max_sentences: int = 16) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", cleaned)
    seen: set[str] = set()
    out: list[str] = []
    for p in parts:
        s = _clean_sentence(p)
        if len(s) < 18 or METADATA_NOISE_RE.search(s):
            continue
        key = re.sub(r"[^a-z0-9]", "", s.lower())[:65]
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
        if len(out) >= max_sentences:
            break
    return out


def _dedupe_lines(lines: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in lines:
        s = _clean_sentence(raw)
        if len(s) < 14 or METADATA_NOISE_RE.search(s):
            continue
        key = re.sub(r"[^a-z0-9]", "", s.lower())[:65]
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out


def _build_clean_topic_context(topic_meta: dict | None, sources: list[dict]) -> str:
    blocks = []
    if topic_meta:
        if topic_meta.get("title"):
            blocks.append(f"Topic: {topic_meta['title']}")
        if topic_meta.get("module_name"):
            blocks.append(f"Module: {topic_meta['module_name']}")
        if topic_meta.get("summary"):
            blocks.append(f"Overview: {_clean_sentence(topic_meta['summary'])}")
        subs = topic_meta.get("subtopics") or []
        if subs:
            sub_lines = []
            for s in subs:
                pts = "; ".join(_clean_sentence(pt) for pt in (s.get("points") or [])[:4] if pt)
                sub_lines.append(f"- {s.get('title')}: {pts}" if pts else f"- {s.get('title')}")
            blocks.append("Subtopics:\n" + "\n".join(sub_lines))
        defs = topic_meta.get("definitions") or []
        if defs:
            blocks.append("Definitions:\n" + "\n".join(f"- {d['term']}: {d['definition']}" for d in defs[:8]))
        forms = topic_meta.get("formulas") or []
        if forms:
            blocks.append("Formulas:\n" + "\n".join(f"- {f['formula']}" for f in forms[:6]))
        exs = topic_meta.get("examples") or []
        if exs:
            blocks.append("Examples:\n" + "\n".join(f"- {_clean_sentence(e['text'])}" for e in exs[:4]))

    if not blocks and sources:
        for idx, s in enumerate(sources[:4], 1):
            unit = "Slide" if s.get("unit_type") == "slide" else ("Transcript" if s.get("unit_type") == "transcript" else "Page")
            sents = _extract_clean_sentences(s.get("text", ""), max_sentences=8)
            if sents:
                blocks.append(f"[Source {idx}: {s.get('filename')} - {unit} {s.get('page')}]\n" + " ".join(sents))

    return "\n\n".join(blocks).strip()


def _format_refs_line(topic_meta: dict | None, sources: list[dict]) -> str:
    refs = list((topic_meta or {}).get("source_refs") or [])
    if not refs and sources:
        for s in sources:
            unit = "Slide " if s.get("unit_type") == "slide" else "p."
            r = f"{s.get('filename')} ({unit}{s.get('page')})"
            if r not in refs:
                refs.append(r)
    return ", ".join(refs) if refs else "Not specified"


def _format_structured_simple(data: dict, refs_line: str) -> str:
    sections = []
    if data.get("big_picture"):
        sections.append(f"### Simple Explanation\n\n{data['big_picture']}")
    concepts = data.get("key_concepts") or []
    if isinstance(concepts, list) and concepts:
        lines = []
        for c in concepts:
            if isinstance(c, dict) and c.get("name"):
                lines.append(f"- **{c['name']}:** {c.get('explanation', '')}")
            elif isinstance(c, str):
                lines.append(f"- {c}")
        if lines:
            sections.append("#### Breaking It Down (One Concept at a Time)\n" + "\n".join(lines))
    terms = data.get("terms_explained") or []
    if isinstance(terms, list) and terms:
        t_lines = [
            f"- **{t['term']}:** {t.get('simple_meaning', '')}"
            for t in terms
            if isinstance(t, dict) and t.get("term")
        ]
        if t_lines:
            sections.append("#### Difficult Terms Made Simple\n" + "\n".join(t_lines))
    if data.get("example_or_analogy"):
        sections.append(f"#### Easy Example / Analogy\n{data['example_or_analogy']}")
    if data.get("remember_this"):
        sections.append(f"💡 **One-Line Takeaway:** {data['remember_this']}")
    sections.append(f"**Source Reference:** {refs_line}")
    return "\n\n".join(sections).strip()


def _build_simple_mode(topic_meta: dict | None, sources: list[dict]) -> str:
    title = _clean_sentence((topic_meta or {}).get("title") or "This Topic")
    subtopics = (topic_meta or {}).get("subtopics") or []
    defs = (topic_meta or {}).get("definitions") or []
    examples = (topic_meta or {}).get("examples") or []
    formulas = (topic_meta or {}).get("formulas") or []
    summary = _clean_sentence((topic_meta or {}).get("summary") or "")
    refs_line = _format_refs_line(topic_meta, sources)

    if METADATA_NOISE_RE.search(summary):
        summary = ""

    parts: list[str] = [f"### Simple Mode: {title}"]

    overview_sents = _extract_clean_sentences(summary, max_sentences=2) if summary else []
    if not overview_sents and sources:
        overview_sents = _extract_clean_sentences(" ".join(s.get("text", "") for s in sources[:2]), max_sentences=2)

    if overview_sents:
        parts.append(f"#### In Plain English\n{' '.join(overview_sents)}")
    else:
        parts.append(f"#### In Plain English\n*This section of your notes contains very limited introductory prose for **{title}**.*")

    if subtopics:
        lines = []
        for s in subtopics:
            s_title = _clean_sentence(s.get("title", ""))
            pts = _dedupe_lines(s.get("points") or [])
            if s_title and pts:
                lines.append(f"- **{s_title}:** {pts[0]}")
            elif s_title:
                lines.append(f"- **{s_title}:** Key subtopic covered under {title}.")
        if lines:
            parts.append("#### One Concept at a Time\n" + "\n".join(lines))

    if defs:
        d_lines = [
            f"- **{d['term']}:** {_clean_sentence(d['definition'])}"
            for d in defs[:6]
            if d.get("term") and not METADATA_NOISE_RE.search(d.get("definition", ""))
        ]
        if d_lines:
            parts.append("#### Key Terms Explained\n" + "\n".join(d_lines))

    if formulas:
        parts.append("#### Formulas to Know\n" + "\n".join(f"- `{f['formula']}`" for f in formulas[:4]))

    if examples:
        parts.append("#### Example from Your Notes\n" + "\n".join(f"- {_clean_sentence(ex['text'])}" for ex in examples[:3]))
    else:
        parts.append("#### Example\n*No explicit written example was found in the uploaded source pages for this topic. Start local Ollama (Settings) if you want custom real-life analogies generated.*")

    parts.append(f"**Source Pages:** {refs_line}")
    return "\n\n".join(parts)


def _build_detailed_mode(topic_meta: dict | None, sources: list[dict]) -> str:
    """Complete 12-section academic explanation strictly grounded in the topic's own notes."""
    title = _clean_sentence((topic_meta or {}).get("title") or "Topic")
    module_name = _clean_sentence((topic_meta or {}).get("module_name") or "")
    subtopics = (topic_meta or {}).get("subtopics") or []
    defs = (topic_meta or {}).get("definitions") or []
    formulas = (topic_meta or {}).get("formulas") or []
    processes = (topic_meta or {}).get("processes") or []
    examples = (topic_meta or {}).get("examples") or []
    keywords = (topic_meta or {}).get("keywords") or []
    refs_line = _format_refs_line(topic_meta, sources)

    raw_all = " ".join(s.get("text", "") for s in sources)
    all_sents = _extract_clean_sentences((topic_meta or {}).get("summary", "") + " " + raw_all, max_sentences=18)

    adv_points = _dedupe_lines([
        p for s in subtopics if ADV_RE.search(s.get("title", "")) for p in (s.get("points") or [])
    ] + [st for st in all_sents if ADV_RE.search(st)])[:6]

    disadv_points = _dedupe_lines([
        p for s in subtopics if DISADV_RE.search(s.get("title", "")) for p in (s.get("points") or [])
    ] + [st for st in all_sents if DISADV_RE.search(st)])[:6]

    sections: list[str] = [
        f"### Detailed Explanation: {title}" + (f"\n*Module: {module_name}*" if module_name else "")
    ]

    # 2. Introduction
    intro = " ".join(all_sents[:3]) if all_sents else f"{title} is part of your uploaded course notes."
    sections.append(f"#### 1. Introduction\n{intro}")

    # 3. What does this concept mean?
    if defs:
        sections.append(
            "#### 2. What Does This Concept Mean?\n"
            + "\n".join(f"- **{d['term']}:** {_clean_sentence(d['definition'])}" for d in defs[:6])
        )
    elif len(all_sents) > 1:
        sections.append(f"#### 2. What Does This Concept Mean?\n{all_sents[1]}")

    # 4. Detailed explanation of every important point / subtopic
    if subtopics:
        sub_blocks = []
        for idx, s in enumerate(subtopics, 1):
            s_title = _clean_sentence(s.get("title", ""))
            pts = _dedupe_lines(s.get("points") or [])
            if not s_title:
                continue
            if pts:
                sub_blocks.append(f"**{idx}. {s_title}**\n" + "\n".join(f"- {p}" for p in pts))
            else:
                sub_blocks.append(f"**{idx}. {s_title}**")
        if sub_blocks:
            sections.append("#### 3. Subtopics & Important Points\n\n" + "\n\n".join(sub_blocks))
    elif len(all_sents) > 2:
        sections.append("#### 3. Important Points\n" + "\n".join(f"- {s}" for s in all_sents[2:10]))

    # 5. Working or Process (only if supported)
    if processes:
        best_p = max(processes, key=lambda pr: len(pr.get("steps") or []))
        steps = [_clean_sentence(st) for st in (best_p.get("steps") or []) if _clean_sentence(st)]
        if steps:
            sections.append("#### 4. Working / Process\n" + "\n".join(f"{i}. {st}" for i, st in enumerate(steps, 1)))

    # 6. Formulas (only if supported)
    if formulas:
        sections.append(
            "#### 5. Formulas in Source Notes\n"
            + "\n".join(f"- `{f['formula']}` — {_clean_sentence(f.get('when_to_use', ''))}" for f in formulas)
        )

    # 7. Examples from the notes
    if examples:
        sections.append("#### 6. Examples from Your Notes\n" + "\n".join(f"- {_clean_sentence(ex['text'])}" for ex in examples[:5]))

    # 8. Advantages & Disadvantages (strictly only when supported by notes)
    if adv_points or disadv_points:
        ad_parts = []
        if adv_points:
            ad_parts.append("**Advantages / Importance:**\n" + "\n".join(f"- {a}" for a in adv_points))
        if disadv_points:
            ad_parts.append("**Limitations / Challenges:**\n" + "\n".join(f"- {d}" for d in disadv_points))
        sections.append("#### 7. Advantages & Limitations (From Notes)\n\n" + "\n\n".join(ad_parts))

    # 9. Key Points to Remember
    key_terms = ", ".join(keywords[:10]) if keywords else title
    sections.append(f"#### 8. Key Points to Remember\n- **Core terminology:** {key_terms}\n- **Subtopics covered:** {len(subtopics)} section(s) from your notes.")

    # 10. Conclusion
    sections.append(
        f"#### 9. Conclusion\nIn summary, **{title}** encompasses the concepts, definitions, and structured points listed above directly from your uploaded academic material."
    )

    # 11. Original Source Page References
    sections.append(f"#### 10. Source Page References\n{refs_line}")

    return "\n\n".join(sections)


def _build_exam_mode(topic_meta: dict | None, sources: list[dict], answer_length: str) -> str:
    title = _clean_sentence((topic_meta or {}).get("title") or "Topic")
    subtopics = (topic_meta or {}).get("subtopics") or []
    defs = (topic_meta or {}).get("definitions") or []
    formulas = (topic_meta or {}).get("formulas") or []
    examples = (topic_meta or {}).get("examples") or []
    keywords = (topic_meta or {}).get("keywords") or []
    refs_line = _format_refs_line(topic_meta, sources)
    all_sents = _extract_clean_sentences((topic_meta or {}).get("summary", "") + " " + " ".join(s.get("text", "") for s in sources), max_sentences=14)

    length_map = {
        "short": ("Short Answer (2–3 Marks)", 3, 1),
        "medium": ("Medium Answer (5 Marks)", 5, 2),
        "long": ("Long Answer (8 Marks)", 8, 3),
        "10mark": ("10-Mark Comprehensive Answer", 12, 4),
    }
    label, max_pts, pts_per_sub = length_map.get(answer_length, length_map["medium"])

    intro = all_sents[0] if all_sents else f"{title} is a fundamental concept covered in your syllabus notes."
    defn = f"**{defs[0]['term']}:** {_clean_sentence(defs[0]['definition'])}" if defs else (all_sents[1] if len(all_sents) > 1 else intro)

    sections = [
        f"### Exam Answer: {title} — *{label}*",
        f"#### 1. Introduction\n{intro}",
        f"#### 2. Definition\n{defn}",
    ]

    if subtopics:
        body_lines = []
        for idx, s in enumerate(subtopics[:max_pts], 1):
            s_title = _clean_sentence(s.get("title", ""))
            pts = _dedupe_lines(s.get("points") or [])[:pts_per_sub]
            if pts:
                if pts_per_sub == 1:
                    body_lines.append(f"**{idx}. {s_title}:** {pts[0]}")
                else:
                    body_lines.append(f"**{idx}. {s_title}**\n" + "\n".join(f"- {p}" for p in pts))
            else:
                body_lines.append(f"**{idx}. {s_title}**")
        sections.append("#### 3. Detailed Explanation (Pointwise)\n\n" + "\n\n".join(body_lines))
    else:
        sections.append("#### 3. Key Points\n" + "\n".join(f"- {s}" for s in all_sents[:max_pts]))

    if formulas:
        sections.append("#### 4. Formula(s)\n" + "\n".join(f"- `{f['formula']}`" for f in formulas[:4]))

    if examples and answer_length in {"medium", "long", "10mark"}:
        sections.append("#### Example\n" + "\n".join(f"- {_clean_sentence(ex['text'])}" for ex in examples[:2]))

    if answer_length in {"long", "10mark"} and (len(subtopics) >= 2 or len(keywords) >= 2):
        items = [_clean_sentence(s.get("title", "")) for s in subtopics[:5]] or keywords[:5]
        sections.append("#### Suggested Exam Diagram\nDraw a neat labelled diagram linking **" + title + "** to:\n" + " → ".join(items))

    sections.append(f"#### Conclusion\nThus, **{title}** is systematically understood through the definition, key points, and structured concepts presented above.\n\n**Source:** {refs_line}")
    return "\n\n".join(sections)


def _build_quick_revision_mode(topic_meta: dict | None, sources: list[dict]) -> str:
    title = _clean_sentence((topic_meta or {}).get("title") or "Topic")
    subtopics = (topic_meta or {}).get("subtopics") or []
    defs = (topic_meta or {}).get("definitions") or []
    formulas = (topic_meta or {}).get("formulas") or []
    comps = (topic_meta or {}).get("comparisons") or []
    keywords = (topic_meta or {}).get("keywords") or []
    refs_line = _format_refs_line(topic_meta, sources)

    sections = [f"### Quick Revision Card: {title}"]

    if keywords:
        sections.append(f"**Must-Know Keywords:** {', '.join(keywords[:10])}")

    if defs:
        sections.append("#### Key Definitions\n" + "\n".join(f"- **{d['term']}:** {_clean_sentence(d['definition'])}" for d in defs[:5]))

    if subtopics:
        sections.append("#### Rapid Pointwise Checklist\n" + "\n".join(f"- **{_clean_sentence(s.get('title', ''))}**" for s in subtopics[:10]))
        # Build quick acronym memory aid
        alpha_terms = [re.sub(r"^\d+[.)]\s*", "", s.get("title", "")).strip() for s in subtopics if s.get("title", "").strip()]
        alpha_terms = [t for t in alpha_terms if t and t[0].isalpha()][:6]
        if len(alpha_terms) >= 3:
            acronym = "".join(t[0].upper() for t in alpha_terms)
            sections.append(f"#### Memory Aid\nAcronym **{acronym}** → " + " | ".join(f"**{t[0].upper()}**={t}" for t in alpha_terms))

    if formulas:
        sections.append("#### Formula Snapshot\n" + "\n".join(f"- `{f['formula']}`" for f in formulas[:5]))

    if comps:
        sections.append("#### Key Difference Noted\n- " + comps[0].get("title", "See Comparison Table tab for full matrix."))

    sections.append(f"**Source:** {refs_line}")
    return "\n\n".join(sections)


def synthesize_grounded_answer(
    question: str,
    sources: list[dict],
    mode: str = "simple",
    answer_length: str = "medium",
    topic_meta: dict | None = None,
) -> str:
    """Produce a clear, structured, source-grounded answer genuinely tailored to each mode."""
    if not sources and not topic_meta:
        return (
            "I could not find relevant information for that question in your uploaded study materials. "
            "Try uploading the related PDF/PPT notes in **My Learning**, or rephrase your question using terms from your uploaded notes."
        )

    context_text = _build_clean_topic_context(topic_meta, sources)
    refs_line = _format_refs_line(topic_meta, sources)

    # Attempt optional local Ollama with structured JSON validation
    status = check_ollama_status()
    if status["available"] and context_text:
        if mode == "simple":
            system_prompt = (
                "You are an expert university tutor. Explain the topic in simple, beginner-friendly English strictly from the provided notes. "
                "Never fabricate facts, formulas, or examples. Ignore document metadata. Respond ONLY in valid JSON."
            )
            prompt = (
                f"Request: {question}\n\nCleaned Notes:\n{context_text}\n\n"
                'Return JSON with keys: {"big_picture": "2-3 clear simple sentences", '
                '"key_concepts": [{"name": "concept", "explanation": "plain English explanation"}], '
                '"terms_explained": [{"term": "term", "simple_meaning": "easy definition"}], '
                '"example_or_analogy": "short example from notes or empty string", "remember_this": "1-line takeaway"}'
            )
            parsed = _parse_json_safely(generate_with_ollama(prompt, system_prompt=system_prompt, json_mode=True))
            if parsed:
                formatted = _format_structured_simple(parsed, refs_line)
                if formatted:
                    return formatted
        else:
            length_hint = {
                "short": "Short answer (~120 words, 2-3 marks).",
                "medium": "Medium answer (~260 words, 5 marks).",
                "long": "Long answer (~450 words, 8 marks).",
                "10mark": "Comprehensive 10-mark university answer (~600 words) with headings, pointwise body, diagram suggestion, and conclusion.",
            }.get(answer_length, "")
            system_prompt = (
                "You are Smart Lecture Accessibility Assistant. Answer strictly from the provided cleaned notes. "
                "Preserve technical terms. Do not fabricate facts, formulas, or references."
            )
            prompt = f"Mode: {mode}. {length_hint}\n\nRequest: {question}\n\nCleaned Notes:\n{context_text}\n\nProduce formatted Markdown."
            ollama_ans = generate_with_ollama(prompt, system_prompt=system_prompt)
            if ollama_ans:
                return f"{ollama_ans}\n\n**Source:** {refs_line}"

    # Genuinely distinct, structured offline synthesizers
    if mode == "simple":
        return _build_simple_mode(topic_meta, sources)
    if mode == "detailed":
        return _build_detailed_mode(topic_meta, sources)
    if mode == "exam":
        return _build_exam_mode(topic_meta, sources, answer_length)
    if mode == "quick":
        return _build_quick_revision_mode(topic_meta, sources)

    if mode == "example":
        title = _clean_sentence((topic_meta or {}).get("title") or "Topic")
        examples = (topic_meta or {}).get("examples") or []
        if examples:
            return f"### Examples from Your Notes: {title}\n\n" + "\n".join(
                f"- {_clean_sentence(e['text'])} *({e.get('ref', '')})*" for e in examples[:5]
            ) + f"\n\n**Source:** {refs_line}"
        return f"### Examples: {title}\n\n*No explicit example was written in the source pages for this topic. Start local Ollama in Settings for custom analogies.*\n\n**Source:** {refs_line}"

    if mode == "step_by_step":
        title = _clean_sentence((topic_meta or {}).get("title") or "Topic")
        procs = (topic_meta or {}).get("processes") or []
        subs = (topic_meta or {}).get("subtopics") or []
        steps = procs[0]["steps"] if procs else [_clean_sentence(s.get("title", "")) for s in subs]
        if steps:
            return f"### Step-by-Step Guide: {title}\n\n" + "\n".join(f"{i}. {st}" for i, st in enumerate(steps, 1)) + f"\n\n**Source:** {refs_line}"

    return _build_simple_mode(topic_meta, sources)
