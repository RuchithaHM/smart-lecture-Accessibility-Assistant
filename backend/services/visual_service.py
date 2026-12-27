"""Visual Learning Studio generator.

Transforms cleaned, hierarchical topic data into:
- Complete, non-truncated hierarchical Mind Maps (no ellipses or generic filler branches)
- Responsive structured Concept Diagrams (nodes + labeled edges + Mermaid compatibility)
- Process Flowcharts (Mermaid.js flowchart TD)
- Comparison Tables, Formula Sheets, Memory Aids, and Visual Revision Sheets
"""

from __future__ import annotations

import re

BRANCH_COLORS = [
    "#6D28D9",  # Deep purple
    "#2563EB",  # Royal blue
    "#0D9488",  # Teal
    "#D97706",  # Amber
    "#DB2777",  # Magenta
    "#4F46E5",  # Indigo
    "#059669",  # Emerald
]


def _norm_key(text: str) -> str:
    s = re.sub(r"^\d+(?:\.\d+)*[.)]?\s*", "", (text or "").strip().lower())
    s = re.sub(r"[^a-z0-9\s]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _clean_text(text: str) -> str:
    """Normalize whitespace and bullets WITHOUT truncating words or adding ellipses."""
    t = re.sub(r"\s+", " ", str(text or "")).strip(" •-*▪\t:")
    t = re.sub(r"\s+page\s+\d+\s*$", "", t, flags=re.I)
    return t.strip()


def _safe_mermaid_label(text: str) -> str:
    """Escape Mermaid special characters while preserving complete readable labels."""
    cleaned = re.sub(r'["`\[\]{}()<>|;]', " ", str(text or "")).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned or "Concept"


def generate_mindmap(topic_data: dict) -> dict:
    """Create a complete, deduplicated hierarchical tree payload for SVG Mind Map rendering.

    Every branch and leaf preserves complete, understandable labels without ellipses.
    The SVG renderer auto-sizes nodes and wraps text cleanly based on label length.
    """
    raw_title = _clean_text(topic_data.get("title") or "Topic")
    root_key = _norm_key(raw_title)
    used_branch_keys: set[str] = {root_key}
    children: list[dict] = []
    color_idx = 0

    def next_color() -> str:
        nonlocal color_idx
        c = BRANCH_COLORS[color_idx % len(BRANCH_COLORS)]
        color_idx += 1
        return c

    # 1. Real Subtopics as primary branches (ALL genuine subtopics, never repeating the main heading)
    for sub in (topic_data.get("subtopics") or []):
        s_title = _clean_text(sub.get("title") or "")
        s_key = _norm_key(s_title)
        if not s_key or s_key in used_branch_keys:
            continue
        used_branch_keys.add(s_key)
        col = next_color()
        pts = [_clean_text(p) for p in (sub.get("points") or []) if p and len(_clean_text(p)) >= 12]
        seen_leaf: set[str] = {s_key}
        leaf_nodes = []
        for i, p in enumerate(pts[:5]):
            lk = _norm_key(p[:60])
            if not lk or lk in seen_leaf:
                continue
            seen_leaf.add(lk)
            # Keep the complete sentence/point without cutting off words
            leaf_nodes.append({
                "id": f"pt_{color_idx}_{i}",
                "label": p,
                "detail": p,
                "ref": sub.get("ref", ""),
            })
        children.append({
            "id": f"sub_{color_idx}",
            "label": s_title,
            "detail": "\n".join(pts) if pts else s_title,
            "color": col,
            "ref": sub.get("ref", ""),
            "children": leaf_nodes,
        })

    # 2. Key Definitions branch (only if real definitions exist)
    defs = topic_data.get("definitions") or []
    def_leaves = []
    seen_defs: set[str] = set()
    for i, d in enumerate(defs):
        term = _clean_text(d.get("term") or "")
        defn = _clean_text(d.get("definition") or "")
        dk = _norm_key(term)
        if not dk or dk in seen_defs or dk == root_key or not defn:
            continue
        seen_defs.add(dk)
        def_leaves.append({
            "id": f"def_{i}",
            "label": f"{term}: {defn}" if len(defn) <= 85 else term,
            "detail": f"{term} — {defn}",
            "ref": d.get("ref", ""),
        })
        if len(def_leaves) >= 8:
            break
    if def_leaves:
        children.append({
            "id": "defs",
            "label": "Key Definitions",
            "detail": "\n".join(f"• {lf['detail']}" for lf in def_leaves),
            "color": next_color(),
            "children": def_leaves,
        })

    # 3. Process / Steps branch (only if a real process exists)
    processes = topic_data.get("processes") or []
    if processes:
        best_proc = max(processes, key=lambda pr: len(pr.get("steps") or []))
        proc_steps = [_clean_text(st) for st in (best_proc.get("steps") or []) if _clean_text(st)]
        if len(proc_steps) >= 2:
            children.append({
                "id": "process",
                "label": "Process & Working Steps",
                "detail": "\n".join(f"{i + 1}. {st}" for i, st in enumerate(proc_steps)),
                "color": next_color(),
                "ref": best_proc.get("ref", ""),
                "children": [
                    {
                        "id": f"proc_{i}",
                        "label": f"Step {i + 1}: {st}",
                        "detail": st,
                        "ref": best_proc.get("ref", ""),
                    }
                    for i, st in enumerate(proc_steps)
                ],
            })

    # 4. Formulas branch (strictly only when real formulas exist)
    formulas = topic_data.get("formulas") or []
    if formulas:
        children.append({
            "id": "formulas",
            "label": "Formulas",
            "detail": "\n".join(f"• {f.get('formula', '')}" for f in formulas),
            "color": next_color(),
            "children": [
                {
                    "id": f"form_{i}",
                    "label": _clean_text(f.get("formula", "")),
                    "detail": f"{f.get('formula', '')}\nWhen to use: {f.get('when_to_use', '')}",
                    "ref": f.get("ref", ""),
                }
                for i, f in enumerate(formulas)
            ],
        })

    # 5. Examples branch (only if real examples exist in the text)
    examples = topic_data.get("examples") or []
    if examples:
        children.append({
            "id": "examples",
            "label": "Examples from Notes",
            "detail": "\n".join(f"• {_clean_text(ex.get('text', ''))}" for ex in examples[:4]),
            "color": next_color(),
            "children": [
                {
                    "id": f"ex_{i}",
                    "label": _clean_text(ex.get("text", "")),
                    "detail": _clean_text(ex.get("text", "")),
                    "ref": ex.get("ref", ""),
                }
                for i, ex in enumerate(examples[:4])
            ],
        })

    # 6. Key Concepts fallback ONLY if fewer than 2 real branches exist
    if len(children) < 2:
        kws = [_clean_text(k) for k in (topic_data.get("keywords") or []) if _norm_key(k) not in used_branch_keys][:8]
        if kws:
            children.append({
                "id": "keywords",
                "label": "Key Concepts & Terms",
                "detail": ", ".join(kws),
                "color": next_color(),
                "children": [
                    {"id": f"kw_{i}", "label": kw, "detail": f"Important concept referenced in {raw_title}: {kw}"}
                    for i, kw in enumerate(kws)
                ],
            })

    return {
        "root": {
            "id": "root",
            "label": raw_title,
            "detail": _clean_text(topic_data.get("summary") or f"Main topic: {raw_title}"),
            "module_name": topic_data.get("module_name", ""),
            "color": "#1E1B4B",
            "children": children,
        },
        "source_refs": topic_data.get("source_refs") or [],
    }


def generate_flowchart(topic_data: dict) -> dict:
    """Create a valid Mermaid.js flowchart TD from extracted process steps or logical flow."""
    processes = topic_data.get("processes") or []
    steps: list[str] = []
    title = _clean_text(topic_data.get("title", "Process Flowchart"))
    ref = ""

    if processes:
        best = max(processes, key=lambda p: len(p.get("steps") or []))
        steps = [_clean_text(s) for s in (best.get("steps") or []) if _clean_text(s)]
        title = f"Flowchart: {_clean_text(best.get('title', title))}"
        ref = best.get("ref", "")
    else:
        for sub in (topic_data.get("subtopics") or [])[:8]:
            st = _clean_text(sub.get("title", ""))
            if st:
                steps.append(st)
        if len(steps) < 3:
            steps = [_clean_text(d.get("term", "")) for d in (topic_data.get("definitions") or [])[:6] if _clean_text(d.get("term", ""))]
        if len(steps) < 3:
            steps = [_clean_text(k) for k in (topic_data.get("keywords") or ["Concept Overview"])[:6]]

    lines = ["flowchart TD", f'    START(["Start: {_safe_mermaid_label(topic_data.get("title", "Topic"))}"])']
    prev = "START"
    for idx, step in enumerate(steps[:10], 1):
        node_id = f"S{idx}"
        lbl = _safe_mermaid_label(step)
        if "?" in step or re.search(r"\b(if|check|valid|decision|compare)\b", step, re.I):
            lines.append(f'    {node_id}{{"{lbl}"}}')
        else:
            lines.append(f'    {node_id}["{lbl}"]')
        lines.append(f"    {prev} --> {node_id}")
        prev = node_id
    lines.append('    END(["Summary & Mastery"])')
    lines.append(f"    {prev} --> END")
    lines.append("    style START fill:#6D28D9,color:#fff,stroke:#4C1D95,stroke-width:2px")
    lines.append("    style END fill:#0D9488,color:#fff,stroke:#0F766E,stroke-width:2px")

    return {
        "title": title,
        "mermaid": "\n".join(lines),
        "steps": steps[:10],
        "source_refs": [ref] if ref else (topic_data.get("source_refs") or []),
    }


def recommend_diagram_format(topic_data: dict) -> dict:
    """Choose the most suitable visual format for the selected topic's actual content."""
    if topic_data.get("comparisons"):
        return {"format": "comparison", "reason": "Contains side-by-side comparison / difference table."}
    if topic_data.get("processes"):
        return {"format": "flowchart", "reason": "Contains sequential steps or a workflow best shown as a flowchart."}
    if len(topic_data.get("subtopics") or []) >= 4:
        return {"format": "mindmap", "reason": "Contains hierarchical subtopics best shown as a tree/mind map."}
    return {"format": "concept_diagram", "reason": "Shows how core concepts, definitions, and terms relate to each other."}


def generate_concept_diagram(topic_data: dict) -> dict:
    """Create a structured interactive Concept Diagram (nodes + labeled edges) AND valid Mermaid."""
    rec = recommend_diagram_format(topic_data)
    raw_title = _clean_text(topic_data.get("title") or "Core Topic")
    root_key = _norm_key(raw_title)
    seen_keys: set[str] = {root_key}

    nodes: list[dict] = [
        {
            "id": "core",
            "label": raw_title,
            "kind": "core",
            "detail": _clean_text(topic_data.get("summary") or raw_title),
            "color": "#4C1D95",
        }
    ]
    edges: list[dict] = []

    # 1. Subtopics connected from core
    for i, sub in enumerate((topic_data.get("subtopics") or [])[:6], 1):
        st = _clean_text(sub.get("title") or "")
        sk = _norm_key(st)
        if not sk or sk in seen_keys:
            continue
        seen_keys.add(sk)
        nid = f"sub_{i}"
        pts = [_clean_text(p) for p in (sub.get("points") or []) if p]
        nodes.append({
            "id": nid,
            "label": st,
            "kind": "subtopic",
            "detail": "\n".join(pts) if pts else st,
            "ref": sub.get("ref", ""),
            "color": "#6D28D9",
        })
        edges.append({"from": "core", "to": nid, "label": "includes"})

    # 2. Key definitions
    def_count = 0
    for i, d in enumerate(topic_data.get("definitions") or [], 1):
        term = _clean_text(d.get("term") or "")
        defn = _clean_text(d.get("definition") or "")
        dk = _norm_key(term)
        if not dk or dk in seen_keys or not defn:
            continue
        seen_keys.add(dk)
        nid = f"def_{i}"
        nodes.append({
            "id": nid,
            "label": term,
            "kind": "definition",
            "detail": f"{term}: {defn}",
            "ref": d.get("ref", ""),
            "color": "#0D9488",
        })
        edges.append({"from": "core", "to": nid, "label": "defines"})
        def_count += 1
        if def_count >= 4:
            break

    # 3. Formulas
    for i, f in enumerate((topic_data.get("formulas") or [])[:2], 1):
        fid = f"form_{i}"
        nodes.append({
            "id": fid,
            "label": _clean_text(f.get("formula", "")),
            "kind": "formula",
            "detail": f"{f.get('formula', '')}\nWhen to use: {f.get('when_to_use', '')}",
            "ref": f.get("ref", ""),
            "color": "#D97706",
        })
        edges.append({"from": "core", "to": fid, "label": "formula"})

    # 4. Fallback keywords only if graph is too sparse
    if len(nodes) < 4:
        for i, kw in enumerate((topic_data.get("keywords") or [])[:6], 1):
            kk = _norm_key(kw)
            if not kk or kk in seen_keys:
                continue
            seen_keys.add(kk)
            kid = f"kw_{i}"
            nodes.append({
                "id": kid,
                "label": _clean_text(kw),
                "kind": "keyword",
                "detail": f"Key concept in {raw_title}: {kw}",
                "color": "#2563EB",
            })
            edges.append({"from": "core", "to": kid, "label": "relates to"})

    mmd_lines = ["graph TB", f'    core(["{_safe_mermaid_label(raw_title)}"])']
    for n in nodes[1:]:
        mmd_lines.append(f'    {n["id"]}["{_safe_mermaid_label(n["label"])}"]')
    for e in edges:
        mmd_lines.append(f'    {e["from"]} -->|{e["label"]}| {e["to"]}')
    mmd_lines.append("    style core fill:#4C1D95,color:#fff,stroke:#312E81,stroke-width:2px")

    return {
        "title": f"Concept Diagram: {raw_title}",
        "recommended_format": rec["format"],
        "recommended_reason": rec["reason"],
        "nodes": nodes,
        "edges": edges,
        "mermaid": "\n".join(mmd_lines),
        "source_refs": topic_data.get("source_refs") or [],
    }


def generate_comparison_table(topic_data: dict) -> dict:
    """Return structured comparison tables extracted from the topic or built from key definitions."""
    comps = topic_data.get("comparisons") or []
    if comps:
        chosen = comps[0]
        return {
            "title": chosen.get("title", "Comparison Table"),
            "headers": chosen.get("headers", ["Criterion", "Concept A", "Concept B"]),
            "rows": chosen.get("rows", []),
            "similarities": ["Both concepts belong to the same module/unit covered in your notes."],
            "exam_tip": f"Reference {chosen.get('ref', 'your source notes')} and present differences in tabular form for full marks.",
            "source_refs": [chosen.get("ref", "")] if chosen.get("ref") else (topic_data.get("source_refs") or []),
            "all_comparisons": comps,
        }

    defs = topic_data.get("definitions") or []
    if len(defs) >= 2:
        rows = [[d["term"], d["definition"], d.get("ref", "")] for d in defs[:10]]
        return {
            "title": f"Key Concepts Matrix: {topic_data.get('title', '')}",
            "headers": ["Concept", "Definition / Role", "Source Reference"],
            "rows": rows,
            "similarities": [],
            "exam_tip": "No explicit 'X vs Y' pair was detected on this topic, so key concepts are organized side-by-side for quick comparison.",
            "source_refs": topic_data.get("source_refs") or [],
            "all_comparisons": [],
        }

    return {
        "title": f"Comparison Table: {topic_data.get('title', '')}",
        "headers": ["Concept", "Key Point"],
        "rows": [[s.get("title", ""), (s.get("points") or ["Covered in notes"])[0]] for s in (topic_data.get("subtopics") or [])[:8]]
        or [[kw, "Appears in uploaded notes"] for kw in (topic_data.get("keywords") or [])[:6]],
        "similarities": [],
        "exam_tip": "Upload notes containing 'vs' comparisons or tables for automatic side-by-side contrast tables.",
        "source_refs": topic_data.get("source_refs") or [],
        "all_comparisons": [],
    }


def generate_formula_sheet(topic_data: dict) -> dict:
    """Return ONLY real formulas extracted from uploaded notes (never invents formulas)."""
    formulas = topic_data.get("formulas") or []
    return {
        "title": f"Formula Sheet: {topic_data.get('title', 'Topic')}",
        "has_formulas": len(formulas) > 0,
        "formulas": formulas,
        "message": (
            f"Found {len(formulas)} formula(s) directly in your uploaded material."
            if formulas
            else "No mathematical formulas were detected in this topic. Smart Lecture Accessibility Assistant never invents formulas."
        ),
        "source_refs": topic_data.get("source_refs") or [],
    }


def generate_memory_aids(topic_data: dict) -> dict:
    """Build acronym mnemonics, keywords, and quick recall hooks from actual concepts."""
    sub_titles = [re.sub(r"^\d+[.)]\s*", "", s.get("title", "")).strip() for s in (topic_data.get("subtopics") or [])]
    source_terms = [t for t in sub_titles if t and t[0].isalpha()] or [
        k for k in (topic_data.get("keywords") or []) if k and k[0].isalpha()
    ]
    defs = topic_data.get("definitions") or []

    mnemonic_terms = source_terms[:6]
    acronym = "".join(t[0].upper() for t in mnemonic_terms) if len(mnemonic_terms) >= 3 else ""
    breakdown = [{"letter": t[0].upper(), "term": _clean_text(t)} for t in mnemonic_terms]

    recall_hooks = []
    for d in defs[:6]:
        defn = _clean_text(d.get("definition", ""))
        first_part = defn.split(".")[0] if defn else ""
        if first_part:
            recall_hooks.append({"term": d["term"], "hook": f"Remember **{d['term']}** → {first_part}"})

    return {
        "title": f"Memory Aids & Mnemonics: {topic_data.get('title', '')}",
        "acronym": acronym,
        "breakdown": breakdown,
        "keywords": (topic_data.get("keywords") or [])[:12],
        "recall_hooks": recall_hooks,
        "tip": (
            f"Use the acronym **{acronym}** to recall the {len(breakdown)} core concepts in exams."
            if acronym
            else "Focus on linking each bolded keyword to its clear definition below."
        ),
        "source_refs": topic_data.get("source_refs") or [],
    }


def generate_revision_sheet(topic_data: dict) -> dict:
    """Create a compact all-in-one visual revision sheet for fast pre-exam review."""
    return {
        "title": f"Visual Revision Sheet: {topic_data.get('title', '')}",
        "summary": _clean_text(topic_data.get("summary", "")),
        "keywords": (topic_data.get("keywords") or [])[:12],
        "definitions": (topic_data.get("definitions") or [])[:8],
        "formulas": (topic_data.get("formulas") or [])[:8],
        "comparison": generate_comparison_table(topic_data),
        "flowchart_mermaid": generate_flowchart(topic_data)["mermaid"],
        "memory_aids": generate_memory_aids(topic_data),
        "source_refs": topic_data.get("source_refs") or [],
    }


def generate_visual(visual_type: str, topic_data: dict) -> dict:
    generators = {
        "mindmap": generate_mindmap,
        "flowchart": generate_flowchart,
        "concept_diagram": generate_concept_diagram,
        "comparison": generate_comparison_table,
        "formula_sheet": generate_formula_sheet,
        "memory_aids": generate_memory_aids,
        "revision_sheet": generate_revision_sheet,
    }
    fn = generators.get(visual_type, generate_mindmap)
    return fn(topic_data)
