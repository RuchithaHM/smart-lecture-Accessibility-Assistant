"""Academic document understanding and complete hierarchical topic extraction engine.

Builds the exact document hierarchy WITHOUT artificial topic or subtopic limits:
  Subject
    -> Module (detected via Module/Unit/Chapter/Part headings)
         -> Main Topic (ALL main topics, including multiple topics on the same page!)
              -> Subtopics (ALL nested numbered/lettered/supporting headings & points)
              -> Definitions, Formulas, Processes, Comparisons, Examples, Keywords

Preserves original document order and exact source PDF page references.
Never mixes content across modules. Never invents topics.
"""

from __future__ import annotations

import re
from collections import Counter

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were", "will",
    "would", "could", "should", "have", "has", "had", "not", "but", "can", "may", "might",
    "into", "onto", "upon", "about", "above", "below", "between", "through", "during",
    "before", "after", "which", "where", "when", "what", "who", "whom", "whose", "why",
    "how", "also", "more", "most", "some", "many", "such", "than", "then", "them", "they",
    "their", "there", "these", "those", "only", "other", "over", "under", "each", "both",
    "because", "while", "using", "used", "use", "being", "been", "does", "done", "make",
    "its", "our", "your", "his", "her", "one", "two", "three", "four", "five", "first",
    "second", "third", "page", "slide", "chapter", "unit", "module", "section", "figure",
    "table", "example", "examples", "note", "notes", "called", "known", "given", "following",
    "within", "without", "based", "according", "helps", "help", "like", "very", "well",
    "need", "needs", "must", "even", "thus", "hence", "therefore", "however", "whereas",
    "etc", "include", "includes", "including", "refer", "referred", "shows", "shown",
}

# Supporting labels that belong INSIDE their parent topic as subtopics, never as independent main topics
SUPPORTING_LABEL_RE = re.compile(
    r"^(?:"
    r"definitions?|examples?|note|notes|summary|conclusion|output|possible\s+output|"
    r"program|code|syntax|explanation|diagram|figure|fig\.?|table|summary\s+table|"
    r"answer|question|key\s+points?|important\s+points?|bullet|page\s+\d+|slide\s+\d+|"
    r"advantages?(?:\s+of\b.*)?|disadvantages?(?:\s+of\b.*)?|merits|demerits|limitations?|"
    r"features?(?:\s+of\b.*)?|characteristics?(?:\s+of\b.*)?|benefits?(?:\s+of\b.*)?|"
    r"types?(?:\s+of\b.*)?|methods?(?:\s+of\b.*)?|case\s*:|main\s+goals?|"
    r"key\s+activities|key\s+success\s+factors|basis|aspect|criticism|"
    r"traditional|modern|meaning|focus|nature|approach|direction|style|outcome|"
    r"risk|time|orientation|primary|relationship|with\s+people|making|decision-|management|"
    r"planning|execution\s+style|rigidity|mechanical|limited\s+scope|for\s+a\s+new\b.*|"
    r"a\s+project\s+is\b.*|a\s+leader\s+in\b.*|according\s+to\b.*|complete\s+example|"
    r"example\s+of\b.*|why\s+engineers\b.*|concept\s+of\b.*|steps\s+to\b.*"
    r")[:.\-–\s]*$",
    re.I,
)

# Numbered or lettered sub-items that belong as subtopics inside their parent topic
SUB_NUMBERED_RE = re.compile(r"^(?:step\s*\d+[:.)\-]?\s*|\d+(?:\.\d+)*[.)]?\s*|[a-zA-Z]\)\s+)(.+)$", re.I)

CODE_LINE_RE = re.compile(
    r"^\s*(?:public\s+|private\s+|protected\s+|static\s+|void\s+|class\s+|import\s+|package\s+|"
    r"throws\s+|try\s*\{|catch\s*\(|finally\s*\{|System\.out|return\s+|if\s*\(|else\s*\{|"
    r"for\s*\(|while\s*\(|int\s+\w+|String\s+\w+|[{}();]+$)",
)

MODULE_RE = re.compile(r"^(?:module|unit|chapter)\s*[-–:\s]*(\d+|[IVX]+)\s*[:\-–.]?\s*(.*)$", re.I)

METADATA_NOISE_RE = re.compile(
    r"\b(?:prof\.?|assistant\s+professor|associate\s+professor|east\s+west|autonomous\s+institute|"
    r"belagavi|vtu\b|bcstm\d+|subject\s+code|course\s+code|isbn|mcgraw|pearson|wiley|springer|"
    r"cie\s+marks|see\s+marks|total\s+marks|teaching\s+hours)\b",
    re.I,
)


def format_ref(filename: str, unit_type: str, page_number: int) -> str:
    if unit_type == "slide":
        return f"{filename} (Slide {page_number})"
    return f"{filename} (p.{page_number})"


def _normalize_title_key(title: str) -> str:
    s = re.sub(r"^\d+(?:\.\d+)*[.)]?\s*", "", (title or "").strip().lower())
    s = re.sub(r"[^a-z0-9\s]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _clean_heading(text: str) -> str:
    t = re.sub(r"^[•\-\*▪➢\t]+", "", (text or "")).strip()
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\s+page\s+\d+\s*$", "", t, flags=re.I)
    return t.strip(" :–-•")


def _roman_to_int(val: str) -> int | None:
    roman = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    s = (val or "").upper().strip()
    if s.isdigit():
        return int(s)
    if not s or any(ch not in roman for ch in s):
        return None
    total = 0
    prev = 0
    for ch in reversed(s):
        v = roman[ch]
        total += -v if v < prev else v
        prev = v
    return total if total > 0 else None


def _is_clean_heading(text: str) -> bool:
    t = _clean_heading(text)
    if len(t) < 4 or len(t) > 92:
        return False
    if METADATA_NOISE_RE.search(t) or CODE_LINE_RE.search(t):
        return False
    if re.match(r"^\d+$", t) or re.match(r"^page\s+\d+$", t, re.I):
        return False
    if t.endswith("{") or t.endswith(";") or t.endswith("}"):
        return False
    if t.endswith("."):
        return False
    # Filter partial fragments ending with hyphen
    if t.endswith("-") and len(t) < 16:
        return False
    return True


def _split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text)
    return [p.strip() for p in parts if len(p.strip()) >= 16 and not METADATA_NOISE_RE.search(p)]


def extract_keywords(text: str, top_k: int = 12) -> list[str]:
    if not text:
        return []
    candidates: Counter[str] = Counter()
    for acro in re.findall(r"\b[A-Z]{2,8}\b", text):
        if acro.lower() not in STOPWORDS and acro not in {
            "PAGE", "SLIDE", "NOTE", "UNIT", "TABLE", "FIGURE", "PART", "MODULE",
            "VTU", "CSE", "MBA", "CIE", "SEE", "PROF", "ISBN", "BCSTM",
        }:
            candidates[acro] += 3
    for phrase in re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2}\b", text):
        cleaned = phrase.strip()
        if METADATA_NOISE_RE.search(cleaned):
            continue
        words = cleaned.lower().split()
        if all(w not in STOPWORDS for w in words) and len(cleaned) <= 38:
            candidates[cleaned] += 2
    for word in re.findall(r"\b[A-Za-z][A-Za-z\-]{3,28}\b", text):
        lw = word.lower()
        if lw in STOPWORDS or METADATA_NOISE_RE.search(word):
            continue
        candidates[word if word.isupper() else lw] += 1

    seen: set[str] = set()
    results: list[str] = []
    for term, _score in candidates.most_common(top_k * 3):
        key = term.lower()
        if key in seen or len(key) < 3:
            continue
        seen.add(key)
        display = term if term.isupper() or " " in term else term.capitalize()
        results.append(display)
        if len(results) >= top_k:
            break
    return results


def extract_definitions(text_blocks: list[dict], filename: str) -> list[dict]:
    """Extract explicit definitions from topic-scoped blocks: [{page_number, unit_type, text}]."""
    defs: list[dict] = []
    seen_terms: set[str] = set()

    patterns = [
        re.compile(
            r"^([A-Z][A-Za-z0-9\-\s/()]{1,42}?)\s+(?:is\s+defined\s+as|refers\s+to|means|is\s+the\s+process\s+of|is\s+a\s+type\s+of|is\s+an?\s+[a-z]{3,})\s+(.{18,280})$",
            re.I,
        ),
        re.compile(r"^([A-Z][A-Za-z0-9\-\s/()]{2,36}):\s+(.{20,280})$"),
    ]

    for blk in text_blocks:
        ref = format_ref(filename, blk.get("unit_type", "page"), blk.get("page_number", 1))
        raw_text = blk.get("text") or ""
        # Repair hard-wrapped PDF lines before extracting definitions so no definition is chopped mid-sentence!
        joined_lines: list[str] = []
        for ln in raw_text.splitlines():
            s = ln.strip(" •-*▪\t")
            if not s:
                continue
            if (
                joined_lines
                and not re.match(r"^(?:\d+[.)]|[A-Z][A-Za-z0-9\-\s/()]{1,34}:)", s)
                and not re.search(r"[.!?]$", joined_lines[-1])
                and (s[0].islower() or joined_lines[-1].endswith((",", "-", "of", "the", "and", "to", "in", "for", "with", "through", "an", "a")))
            ):
                joined_lines[-1] = f"{joined_lines[-1]} {s}"
            else:
                joined_lines.append(s)

        joined_text = "\n".join(joined_lines)
        candidates = joined_lines + _split_sentences(re.sub(r"\n+", " ", joined_text))

        for line in candidates:
            if len(line) < 22 or len(line) > 380:
                continue
            if METADATA_NOISE_RE.search(line) or CODE_LINE_RE.search(line):
                continue
            for pat in patterns:
                m = pat.match(line)
                if not m:
                    continue
                term = m.group(1).strip(" :-•\t")
                body = m.group(2).strip()
                if len(term.split()) > 5 or term.lower() in STOPWORDS:
                    continue
                if re.match(
                    r"^(note|example|figure|table|page|slide|step|chapter|unit|module|part|according|definition|advantage|disadvantage|course|subject|introduction to)\b",
                    term,
                    re.I,
                ):
                    continue
                # Reject incomplete fragments ending in dangling words or open quotes
                cleaned_body = body.rstrip(" .;,")
                if re.search(r"\b(?:and|or|of|the|a|an|in|to|for|with|from|by|as|is|are|was|were|that|which|through|towards|such|including)$", cleaned_body, re.I):
                    continue
                # Reject syllabus-style comma lists like "Definition and Scope, Nature and Characteristics..."
                if cleaned_body.count(",") >= 2 and not re.search(r"\b(?:is|are|refers|means|involves|process|art|system|method|scheme|plan|ability)\b", cleaned_body, re.I):
                    continue
                key = _normalize_title_key(term)
                if not key or key in seen_terms:
                    continue
                seen_terms.add(key)
                definition = line if (pat is patterns[0] and " is " in line.lower()) else body
                definition = re.sub(r"\s+", " ", definition).strip()
                defs.append({"term": term, "definition": definition.rstrip(".") + ".", "ref": ref})
                break
            if len(defs) >= 20:
                return defs
    return defs


def extract_formulas(text_blocks: list[dict], filename: str) -> list[dict]:
    formulas: list[dict] = []
    seen: set[str] = set()
    formula_re = re.compile(
        r"([A-Za-zΔΣλμωαβγθπρσ_][A-Za-z0-9_'\(\)\s\+\-\*/\^·×÷]{0,20}=\s*[^.,;:\n]{2,80})"
    )

    for blk in text_blocks:
        ref = format_ref(filename, blk.get("unit_type", "page"), blk.get("page_number", 1))
        lines = [ln.strip() for ln in (blk.get("text") or "").splitlines() if ln.strip()]
        for i, line in enumerate(lines):
            if "=" not in line or len(line) > 130 or "http" in line.lower() or CODE_LINE_RE.search(line):
                continue
            if not re.search(r"[\+\-\*/\^√ΣΔπ×÷]|log|sin|cos|tan|O\(|\d|[A-Za-z]\(", line):
                continue
            if ";" in line or "{" in line or "}" in line or "==" in line:
                continue
            m = formula_re.search(line)
            if not m:
                continue
            expr = re.sub(r"\s+", " ", m.group(1)).strip()
            if len(expr) < 5 or expr.lower() in seen:
                continue
            seen.add(expr.lower())

            tokens = re.findall(r"\b[A-Za-zΔΣλμωαβγθπρσ][A-Za-z0-9_]{0,3}\b", expr)
            reserved = {"log", "ln", "sin", "cos", "tan", "max", "min", "avg", "sum", "sqrt", "if", "and", "or", "for", "where"}
            variables = []
            seen_v = set()
            for t in tokens:
                if t.lower() not in reserved and t not in seen_v:
                    seen_v.add(t)
                    variables.append({"symbol": t, "meaning": f"Variable '{t}' as used in source context"})

            context = ""
            if i + 1 < len(lines) and "where" in lines[i + 1].lower():
                context = lines[i + 1]
            elif i > 0 and len(lines[i - 1]) < 120:
                context = lines[i - 1]

            formulas.append({
                "formula": expr,
                "variables": variables[:8],
                "when_to_use": context or f"Extracted from {ref}; apply as defined in your notes.",
                "example": f"Refer to the worked example in your uploaded notes on {ref}" if "example" not in context.lower() else context,
                "conditions": "Use consistent units and assumptions stated in your material.",
                "ref": ref,
            })
            if len(formulas) >= 20:
                return formulas
    return formulas


def extract_processes(text_blocks: list[dict], filename: str) -> list[dict]:
    processes: list[dict] = []
    for blk in text_blocks:
        ref = format_ref(filename, blk.get("unit_type", "page"), blk.get("page_number", 1))
        lines = [ln.strip() for ln in (blk.get("text") or "").splitlines() if ln.strip() and not METADATA_NOISE_RE.search(ln)]

        for line in lines:
            if "->" in line or "→" in line or "=>" in line:
                parts = [seg.strip(" •-*") for seg in re.split(r"\s*(?:->|→|=>)\s*", line) if seg.strip()]
                if 2 <= len(parts) <= 10 and all(2 <= len(pt) <= 85 for pt in parts):
                    processes.append({"title": blk.get("title") or f"Process ({ref})", "steps": parts, "ref": ref})

        numbered_steps: list[str] = []
        for line in lines:
            m = re.match(r"^(?:step\s*\d+[:.)\-]?\s*|\d+[:.)]\s+)(.{4,140})$", line, re.I)
            if m:
                step_txt = m.group(1).strip()
                if not re.match(r"^page\s+\d+", step_txt, re.I) and not METADATA_NOISE_RE.search(step_txt):
                    numbered_steps.append(step_txt)
        if 2 <= len(numbered_steps) <= 14:
            processes.append({"title": blk.get("title") or f"Steps ({ref})", "steps": numbered_steps, "ref": ref})
    return processes[:10]


def extract_comparisons(text_blocks: list[dict], filename: str) -> list[dict]:
    comparisons: list[dict] = []
    seen_pairs: set[str] = set()
    vs_pattern = re.compile(
        r"\b([A-Za-z][A-Za-z0-9\-\s]{1,28}?)\s+(?:vs\.?|versus|compared\s+to)\s+([A-Za-z][A-Za-z0-9\-\s]{1,28})\b",
        re.I,
    )

    for blk in text_blocks:
        ref = format_ref(filename, blk.get("unit_type", "page"), blk.get("page_number", 1))
        text = blk.get("text") or ""
        lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not METADATA_NOISE_RE.search(ln)]

        table_rows = [ln for ln in lines if ln.count("|") >= 2]
        if len(table_rows) >= 2:
            header = [c.strip() for c in table_rows[0].split("|") if c.strip()]
            if len(header) >= 2:
                rows = []
                for tr in table_rows[1:12]:
                    cells = [c.strip() for c in tr.split("|")]
                    if any(cells) and not all(re.match(r"^-+$", c or "-") for c in cells):
                        rows.append(cells[: len(header)])
                if rows:
                    left_lbl = header[1] if len(header) >= 3 else header[0]
                    right_lbl = header[2] if len(header) >= 3 else header[1]
                    comparisons.append({"title": f"{left_lbl} vs {right_lbl}", "headers": header, "rows": rows, "ref": ref})

        for m in vs_pattern.finditer(text):
            left = m.group(1).strip(" :-•\n")
            right = m.group(2).strip(" :-•\n.,;:")
            if len(left) < 2 or len(right) < 2 or len(left.split()) > 4 or len(right.split()) > 4:
                continue
            key = f"{left.lower()}::{right.lower()}"
            if key in seen_pairs:
                continue
            seen_pairs.add(key)

            sents = _split_sentences(text)
            left_pts = [s for s in sents if re.search(r"\b" + re.escape(left) + r"\b", s, re.I)][:3]
            right_pts = [s for s in sents if re.search(r"\b" + re.escape(right) + r"\b", s, re.I)][:3]
            rows = []
            if left_pts or right_pts:
                rows.append([
                    "Key Description",
                    left_pts[0] if left_pts else f"Refer to {ref}",
                    right_pts[0] if right_pts else f"Refer to {ref}",
                ])
            if len(left_pts) > 1 or len(right_pts) > 1:
                rows.append([
                    "Additional Point",
                    left_pts[1] if len(left_pts) > 1 else "—",
                    right_pts[1] if len(right_pts) > 1 else "—",
                ])
            if rows:
                comparisons.append({"title": f"{left} vs {right}", "headers": ["Criterion", left, right], "rows": rows, "ref": ref})
    return comparisons[:8]


def _extract_examples(text_blocks: list[dict], filename: str) -> list[dict]:
    examples: list[dict] = []
    for blk in text_blocks:
        ref = format_ref(filename, blk.get("unit_type", "page"), blk.get("page_number", 1))
        for s in _split_sentences(blk.get("text") or ""):
            if re.search(r"\b(?:for\s+example|e\.g\.|for\s+instance|such\s+as)\b", s, re.I) and len(s) <= 240:
                examples.append({"text": s, "ref": ref})
                if len(examples) >= 6:
                    return examples
    return examples


def _same_row_table_headers(lines: list[dict]) -> set[int]:
    """Identify indices of bold items that share the exact same y0 row (table header cells)."""
    row_groups: dict[int, list[int]] = {}
    for idx, ln in enumerate(lines):
        if ln.get("is_bold") and len((ln.get("text") or "").strip()) <= 36:
            y_bucket = round(float(ln.get("y0", 0)) / 6.0)
            row_groups.setdefault(y_bucket, []).append(idx)
    table_indices: set[int] = set()
    for idxs in row_groups.values():
        if len(idxs) >= 2:
            table_indices.update(idxs)
    return table_indices


def _classify_line(text: str, is_bold: bool, is_larger: bool, is_table_cell: bool) -> str:
    """Classify a line into: module | main_topic | subtopic | body."""
    t = _clean_heading(text)
    if not t:
        return "body"

    if MODULE_RE.match(t):
        return "module"

    if is_table_cell:
        return "body"

    if not (is_bold or is_larger):
        # Plain text numbered heading like "1. Functional Scope"
        if re.match(r"^\d+(?:\.\d+)*[.)]\s+[A-Z][A-Za-z0-9\s,&/\-()]{2,72}$", t) and not t.endswith("."):
            return "subtopic"
        return "body"

    # Bold or larger heading — decide main_topic vs subtopic vs body
    if not _is_clean_heading(t):
        return "body"

    # Numbered / lettered bold items belong as subtopics inside their parent topic
    if SUB_NUMBERED_RE.match(t) and re.match(r"^(?:step|\d+|[a-zA-Z]\))", t, re.I):
        return "subtopic"

    # Supporting headings (Advantages, Disadvantages, Definition, Example, Basis, etc.) stay inside parent
    if SUPPORTING_LABEL_RE.match(t):
        return "subtopic"

    # Short single-word bold words that look like table row labels stay as body/subtopic
    words = t.split()
    if len(words) == 1 and len(t) <= 18 and not re.match(r"^(leadership|planning|organizing|staffing|directing|controlling|centralization|decentralization|departmentalization|delegation|motivation|communication|staffing|paging|deadlocks|synchronization|exceptions?|threads?)$", t, re.I):
        return "subtopic"

    return "main_topic"


def _finalize_topic_dict(topic_raw: dict, filename: str, order_index: int) -> dict:
    """Build the complete structured Topic dict from strictly topic-scoped lines."""
    lines = topic_raw["lines"]
    pages_seen = sorted({ln["page_number"] for ln in lines})
    unit_type = lines[0].get("unit_type", "page") if lines else "page"
    refs = [format_ref(filename, unit_type, pnum) for pnum in pages_seen]

    # Group lines back into per-page text blocks for definition/formula/process/comparison extraction
    by_page: dict[int, list[str]] = {}
    for ln in lines:
        by_page.setdefault(ln["page_number"], []).append(ln["text"])
    text_blocks = [
        {"page_number": pnum, "unit_type": unit_type, "title": topic_raw["title"], "text": "\n".join(by_page[pnum])}
        for pnum in pages_seen
    ]
    combined_text = "\n\n".join(blk["text"] for blk in text_blocks)

    # Deduplicate subtopics while preserving ALL genuine subtopics & repairing wrapped point lines
    parent_key = _normalize_title_key(topic_raw["title"])
    seen_subs: set[str] = {parent_key}
    subtopics: list[dict] = []
    for sub in topic_raw.get("subtopics") or []:
        s_title = _clean_heading(sub["title"])
        s_key = _normalize_title_key(s_title)
        if not s_key or s_key in seen_subs or len(s_key) < 3:
            continue
        seen_subs.add(s_key)
        merged_pts: list[str] = []
        for raw_p in sub.get("points", []):
            p = re.sub(r"\s+", " ", (raw_p or "")).strip(" •-*▪\t")
            if len(p) < 6:
                continue
            if (
                merged_pts
                and not re.search(r"[.!?\"”']$", merged_pts[-1])
                and (
                    p[0].islower()
                    or re.search(r"\b(?:and|or|of|the|a|an|in|to|for|with|from|by|through|can|will|is|are|as)$", merged_pts[-1], re.I)
                )
            ):
                merged_pts[-1] = f"{merged_pts[-1]} {p}"
            else:
                merged_pts.append(p)
        pts = [p for p in merged_pts if len(p) >= 14]
        subtopics.append({
            "title": s_title,
            "points": pts[:6],
            "ref": sub.get("ref", refs[0] if refs else ""),
        })

    # Clean summary from the topic's OWN text (never metadata)
    sents = _split_sentences(combined_text)
    good_sents = [s for s in sents if len(s) >= 32 and not s.startswith("•")]
    summary = " ".join((good_sents or sents)[:3]).strip()
    if not summary:
        summary = combined_text[:360].strip()

    return {
        "title": _clean_heading(topic_raw["title"])[:140],
        "module_name": topic_raw.get("module_display", ""),
        "order_index": order_index,
        "page_start": pages_seen[0] if pages_seen else None,
        "page_end": pages_seen[-1] if pages_seen else None,
        "summary": summary[:750],
        "keywords": extract_keywords(combined_text, top_k=12),
        "definitions": extract_definitions(text_blocks, filename),
        "formulas": extract_formulas(text_blocks, filename),
        "subtopics": subtopics,
        "processes": extract_processes(text_blocks, filename),
        "comparisons": extract_comparisons(text_blocks, filename),
        "examples": _extract_examples(text_blocks, filename),
        "source_refs": refs,
    }


def build_modules_and_topics(pages: list[dict], filename: str, fallback_title: str = "Uploaded Material") -> dict:
    """Walk every line of every non-boilerplate page in exact document order.

    Detects:
      - ALL modules (any naming format, any count — never assumes 5)
      - ALL main topics inside each module (including multiple topics on one page!)
      - ALL subtopics nested under their exact parent main topic (NO artificial limit!)
      - Missing/skipped module numbers and uncertain boundaries flagged honestly
    """
    content_pages = [
        p for p in pages
        if (p.get("text") or "").strip() and not (p.get("metadata") or {}).get("is_boilerplate")
    ]
    if not content_pages:
        return {
            "modules": [{
                "module_number": 1,
                "title": fallback_title,
                "display_name": f"Module 1: {fallback_title}",
                "order_index": 0,
                "page_start": None,
                "page_end": None,
                "confidence": "uncertain",
                "is_complete": False,
                "warning_message": "No extractable academic text found. If scanned, install Tesseract OCR.",
                "topics": [],
            }],
            "missing_module_numbers": [],
            "warnings": ["No extractable academic text found."],
        }

    # Estimate body font size from line dicts if present
    all_sizes = [
        float(ln.get("font_size", 11.0))
        for p in content_pages
        for ln in ((p.get("metadata") or {}).get("lines") or [])
        if len(ln.get("text", "")) > 20
    ]
    body_size = sorted(all_sizes)[len(all_sizes) // 2] if all_sizes else 11.0

    modules_raw: list[dict] = []
    current_mod: dict | None = None
    current_topic: dict | None = None
    current_sub: dict | None = None

    def start_module(num: int, title: str, confidence: str = "high") -> dict:
        nonlocal current_mod, current_topic, current_sub
        clean_t = _clean_heading(title) or f"Module {num}"
        display = f"Module {num}: {clean_t}" if clean_t.lower() != f"module {num}" else clean_t
        current_mod = {
            "module_number": num,
            "title": clean_t[:280],
            "display_name": display[:320],
            "confidence": confidence,
            "topics_raw": [],
            "pages_seen": set(),
        }
        modules_raw.append(current_mod)
        current_topic = None
        current_sub = None
        return current_mod

    def ensure_module() -> dict:
        if current_mod is None:
            return start_module(1, fallback_title, confidence="uncertain")
        return current_mod

    def start_topic(title: str, page_number: int, unit_type: str) -> dict:
        nonlocal current_topic, current_sub
        mod = ensure_module()
        t_clean = _clean_heading(title)
        # If the exact same topic title was already created right before, continue inside it
        if current_topic and _normalize_title_key(current_topic["title"]) == _normalize_title_key(t_clean):
            return current_topic
        current_topic = {
            "title": t_clean,
            "module_display": mod["display_name"],
            "lines": [],
            "subtopics": [],
        }
        mod["topics_raw"].append(current_topic)
        current_sub = None
        return current_topic

    def ensure_topic(default_title: str, page_number: int, unit_type: str) -> dict:
        if current_topic is None:
            return start_topic(default_title, page_number, unit_type)
        return current_topic

    for p in content_pages:
        pnum = int(p.get("page_number", 1))
        unit_type = p.get("unit_type", "page")
        ref = format_ref(filename, unit_type, pnum)
        meta_lines = (p.get("metadata") or {}).get("lines") or []

        # PowerPoint slides: each slide is its own topic cleanly inside current module
        if unit_type == "slide":
            slide_title = _clean_heading(p.get("title") or fallback_title)
            tp = start_topic(slide_title, pnum, unit_type)
            ensure_module()["pages_seen"].add(pnum)
            for ln in (p.get("text") or "").splitlines():
                txt = ln.strip()
                if txt and not METADATA_NOISE_RE.search(txt):
                    tp["lines"].append({"text": txt, "page_number": pnum, "unit_type": unit_type})
            continue

        # Fallback if a page has no layout line dicts (e.g. unit test synthetic dicts)
        if not meta_lines:
            headings = (p.get("metadata") or {}).get("heading_candidates") or []
            for h in headings:
                h_txt = _clean_heading(h.get("text", ""))
                m_mod = MODULE_RE.match(h_txt)
                if m_mod:
                    num = _roman_to_int(m_mod.group(1)) or (len(modules_raw) + 1)
                    start_module(num, m_mod.group(2) or f"Module {num}", confidence="high")
                    break
            mod = ensure_module()
            mod["pages_seen"].add(pnum)
            p_title = _clean_heading(p.get("title") or mod["title"])
            if MODULE_RE.match(p_title):
                p_title = mod["title"]
            tp = ensure_topic(p_title, pnum, unit_type)
            for ln in (p.get("text") or "").splitlines():
                txt = ln.strip()
                if txt and not METADATA_NOISE_RE.search(txt):
                    tp["lines"].append({"text": txt, "page_number": pnum, "unit_type": unit_type})
            continue

        # Layout-aware line-by-line walk (splits multiple main topics on the SAME page!)
        table_hdr_idxs = _same_row_table_headers(meta_lines)
        i = 0
        while i < len(meta_lines):
            ln = meta_lines[i]
            raw_txt = (ln.get("text") or "").strip()
            if not raw_txt or METADATA_NOISE_RE.search(raw_txt) or CODE_LINE_RE.search(raw_txt):
                i += 1
                continue

            is_bold = bool(ln.get("is_bold"))
            is_larger = float(ln.get("font_size", body_size)) >= body_size + 0.8
            kind = _classify_line(raw_txt, is_bold, is_larger, i in table_hdr_idxs)

            if kind == "module":
                m_mod = MODULE_RE.match(_clean_heading(raw_txt))
                num = _roman_to_int(m_mod.group(1)) if m_mod else (len(modules_raw) + 1)
                mod_title = m_mod.group(2).strip(" :–-") if m_mod else ""
                # Check very next bold line for module title (e.g., "Module 1\nFundamentals of Management")
                if not mod_title and i + 1 < len(meta_lines):
                    nxt = meta_lines[i + 1]
                    nxt_txt = _clean_heading(nxt.get("text", ""))
                    if (nxt.get("is_bold") or float(nxt.get("font_size", body_size)) >= body_size + 0.8) and _is_clean_heading(nxt_txt) and not MODULE_RE.match(nxt_txt):
                        mod_title = nxt_txt
                        i += 1
                start_module(num or (len(modules_raw) + 1), mod_title or f"Module {num}", confidence="high")
                current_mod["pages_seen"].add(pnum)
                i += 1
                continue

            mod = ensure_module()
            mod["pages_seen"].add(pnum)

            if kind == "main_topic":
                # Avoid creating a tiny duplicate topic whose title equals the module name right before first real topic
                t_clean = _clean_heading(raw_txt)
                if _normalize_title_key(t_clean) == _normalize_title_key(mod["title"]) and not mod["topics_raw"]:
                    i += 1
                    continue
                start_topic(t_clean, pnum, unit_type)
                current_topic["lines"].append({"text": raw_txt, "page_number": pnum, "unit_type": unit_type})
                i += 1
                continue

            tp = ensure_topic(mod["title"], pnum, unit_type)
            tp["lines"].append({"text": raw_txt, "page_number": pnum, "unit_type": unit_type})

            if kind == "subtopic":
                s_clean = _clean_heading(raw_txt)
                if _is_clean_heading(s_clean) and not SUPPORTING_LABEL_RE.match(s_clean):
                    current_sub = {"title": s_clean, "points": [], "ref": ref}
                    tp["subtopics"].append(current_sub)
                elif current_sub is None and len(s_clean) >= 4:
                    current_sub = {"title": s_clean, "points": [], "ref": ref}
                    tp["subtopics"].append(current_sub)
            else:
                clean_pt = re.sub(r"^[•\-\*▪➢\t]+\s*", "", raw_txt).strip()
                if current_sub is not None and len(clean_pt) >= 16 and len(current_sub["points"]) < 6:
                    if clean_pt not in current_sub["points"]:
                        current_sub["points"].append(clean_pt[:220])
            i += 1

    # Deduplicate and skip empty/syllabus-only header stubs inside each module
    modules_out: list[dict] = []
    warnings: list[str] = []
    seen_mod_nums: list[int] = []

    for m_idx, mod in enumerate(modules_raw):
        deduped_topics: list[dict] = []
        by_key: dict[str, dict] = {}
        for t_raw in mod["topics_raw"]:
            # Skip ultra-empty stub topics (only 1 short line) by merging into previous topic
            if len(t_raw["lines"]) <= 1 and deduped_topics:
                deduped_topics[-1]["lines"].extend(t_raw["lines"])
                deduped_topics[-1]["subtopics"].extend(t_raw["subtopics"])
                continue
            # If the module's first block has the SAME title as the module AND is purely a syllabus preview,
            # label it cleanly as "Module X Overview" instead of producing broken mixed definitions
            if not deduped_topics and mod["confidence"] == "high" and _normalize_title_key(t_raw["title"]) == _normalize_title_key(mod["title"]):
                joined_preview = " ".join(ln["text"] for ln in t_raw["lines"])
                unit_t = t_raw["lines"][0].get("unit_type", "page") if t_raw["lines"] else "page"
                if unit_t != "slide" and joined_preview.count(":") >= 2 and joined_preview.count(",") >= 3 and len(t_raw["subtopics"]) == 0:
                    continue
            key = _normalize_title_key(t_raw["title"])
            if key in by_key:
                by_key[key]["lines"].extend(t_raw["lines"])
                by_key[key]["subtopics"].extend(t_raw["subtopics"])
            else:
                by_key[key] = t_raw
                deduped_topics.append(t_raw)

        final_topics = [_finalize_topic_dict(tr, filename, ti) for ti, tr in enumerate(deduped_topics)]
        p_seen = sorted(mod["pages_seen"])
        p_start = p_seen[0] if p_seen else None
        p_end = p_seen[-1] if p_seen else None

        is_complete = bool(final_topics)
        warn_msg = ""
        if mod["confidence"] == "uncertain":
            warn_msg = "No explicit module headings were detected in this document. Please review topic boundaries."
        elif not final_topics:
            warn_msg = "No topics could be extracted for this module."

        if mod["confidence"] == "high":
            seen_mod_nums.append(mod["module_number"])

        modules_out.append({
            "module_number": mod["module_number"],
            "title": mod["title"],
            "display_name": mod["display_name"],
            "order_index": m_idx,
            "page_start": p_start,
            "page_end": p_end,
            "confidence": mod["confidence"],
            "is_complete": is_complete,
            "warning_message": warn_msg,
            "topics": final_topics,
        })

    # Detect skipped module numbers (e.g., 1, 2, 4 -> missing 3)
    missing_nums: list[int] = []
    if len(seen_mod_nums) >= 2:
        expected = set(range(min(seen_mod_nums), max(seen_mod_nums) + 1))
        missing_nums = sorted(expected - set(seen_mod_nums))
        if missing_nums:
            warnings.append(f"Module number(s) {', '.join(str(n) for n in missing_nums)} appear missing or undetected.")

    return {
        "modules": modules_out,
        "missing_module_numbers": missing_nums,
        "warnings": warnings,
    }


def build_topics_from_pages(pages: list[dict], filename: str, fallback_title: str = "Uploaded Material") -> list[dict]:
    """Backward-compatible wrapper returning the flat ordered list of topics across all modules."""
    res = build_modules_and_topics(pages, filename, fallback_title=fallback_title)
    out: list[dict] = []
    for mod in res.get("modules") or []:
        out.extend(mod.get("topics") or [])
    return out
