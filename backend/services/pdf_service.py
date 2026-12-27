"""PDF text extraction using PyMuPDF with layout-aware column sorting,
automatic repeated header/footer removal, boilerplate page detection,
heading candidate extraction, and OCR fallback for scanned pages.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from pathlib import Path

from backend.services.ocr_service import is_ocr_available, ocr_image_bytes

logger = logging.getLogger(__name__)

# Common bullet characters from Word/PowerPoint/PDF exports
BULLET_RE = re.compile(r"^[\s\u2022\u2023\u25e6\u2043\u2219\u25aa\u25ab\u25b8\u25ba\uf0b7\uf0a7\uf0d8\uf0fc\uf076\-–—\*]+\s*")
PAGE_NUM_ONLY_RE = re.compile(r"^\s*(?:page\s*\d+(?:\s*(?:of|/)\s*\d+)?|\d+\s*/\s*\d+|\d{1,4})\s*$", re.I)

BOILERPLATE_LINE_RE = re.compile(
    r"(?:"
    r"\b(?:prof\.?|professor|assistant\s+professor|associate\s+professor|head\s+of\s+department|hod)\b|"
    r"\b(?:autonomous\s+institute|affiliated\s+to|university|belagavi|vtu\b|institute\s+of\s+technology|department\s+of\s+)\b|"
    r"\b(?:course\s+code|subject\s+code|cie\s+marks|see\s+marks|total\s+marks|exam\s+hours|credits\s*:?|teaching\s+hours|total\s+hours\s+of\s+pedagogy)\b|"
    r"\b(?:course\s+objectives?|course\s+outcomes?|text\s*books?|reference\s+books?|web\s+links?|e-?resources?|isbn)\b|"
    r"\b(?:third|fourth|fifth|sixth|seventh|eighth|first|second)\s+semester\s+b\.?\s*e\b|"
    r"\b(?:scheme|syllabus)\b.*(?:\d{4}|\bb\.?\s*e\b)|"
    r"https?://\S+|www\.\S+|[\w.\-]+@[\w.\-]+\.\w+"
    r")",
    re.I,
)

SEPARATOR_RE = re.compile(r"^[\-=_\.\*~\s]{4,}$")


def _normalize_for_recurrence(line: str) -> str:
    """Normalize digits and whitespace to detect recurring headers/footers across pages."""
    s = re.sub(r"\d+", "#", (line or "").strip().lower())
    s = re.sub(r"\s+", " ", s)
    return s


def _normalize_bullets_and_spaces(text: str) -> str:
    text = (text or "").replace("\xa0", " ").replace("\u200b", "")
    # Normalize weird PDF bullet glyphs
    text = re.sub(r"[\uf0b7\uf0a7\uf0d8\uf0fc\uf076\u25aa\u25ab\u2023\u25e6]", "•", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def _extract_page_lines_with_layout(page) -> list[dict]:
    """Extract ordered text lines with font size, boldness, and bounding box.

    Handles simple multi-column PDFs by detecting clear horizontal gutters.
    """
    raw = page.get_text("dict")
    page_w = float(page.rect.width or 600)
    page_h = float(page.rect.height or 800)

    blocks_out: list[dict] = []
    for block in raw.get("blocks", []):
        if block.get("type") != 0:
            continue
        x0, y0, x1, y1 = block.get("bbox", (0, 0, 0, 0))
        block_lines = []
        for line in block.get("lines", []):
            spans = [sp for sp in line.get("spans", []) if (sp.get("text") or "").strip()]
            if not spans:
                continue
            text = "".join(sp.get("text", "") for sp in spans)
            text = _normalize_bullets_and_spaces(text)
            if not text:
                continue

            total_chars = sum(len(sp.get("text", "").strip()) for sp in spans) or 1
            bold_chars = sum(
                len(sp.get("text", "").strip())
                for sp in spans
                if (int(sp.get("flags", 0)) & 16) or "bold" in (sp.get("font") or "").lower()
            )
            max_size = max(float(sp.get("size", 11.0)) for sp in spans)
            avg_size = sum(float(sp.get("size", 11.0)) * len(sp.get("text", "").strip()) for sp in spans) / total_chars
            lx0, ly0, lx1, ly1 = line.get("bbox", (x0, y0, x1, y1))

            block_lines.append(
                {
                    "text": text,
                    "x0": round(lx0, 1),
                    "y0": round(ly0, 1),
                    "x1": round(lx1, 1),
                    "y1": round(ly1, 1),
                    "font_size": round(avg_size, 1),
                    "max_font_size": round(max_size, 1),
                    "is_bold": (bold_chars / total_chars) >= 0.55,
                    "in_margin": (ly0 < page_h * 0.11) or (ly1 > page_h * 0.90),
                    "page_h": round(page_h, 1),
                }
            )
        if block_lines:
            blocks_out.append({"x0": x0, "y0": y0, "x1": x1, "y1": y1, "lines": block_lines})

    if not blocks_out:
        return []

    # Detect two-column layout: significant number of narrow blocks cleanly left vs right of page center
    mid_x = page_w * 0.5
    left_blocks = [b for b in blocks_out if b["x1"] <= mid_x + 12 and (b["x1"] - b["x0"]) < page_w * 0.52]
    right_blocks = [b for b in blocks_out if b["x0"] >= mid_x - 12 and (b["x1"] - b["x0"]) < page_w * 0.52]
    is_two_col = len(left_blocks) >= 2 and len(right_blocks) >= 2

    if is_two_col:
        top_span = sorted([b for b in blocks_out if b not in left_blocks and b not in right_blocks and b["y0"] < page_h * 0.2], key=lambda b: b["y0"])
        left_sorted = sorted(left_blocks, key=lambda b: b["y0"])
        right_sorted = sorted(right_blocks, key=lambda b: b["y0"])
        bottom_span = sorted([b for b in blocks_out if b not in left_blocks and b not in right_blocks and b["y0"] >= page_h * 0.2], key=lambda b: b["y0"])
        ordered_blocks = top_span + left_sorted + right_sorted + bottom_span
    else:
        ordered_blocks = sorted(blocks_out, key=lambda b: (round(b["y0"], 0), round(b["x0"], 0)))

    lines_out: list[dict] = []
    for b in ordered_blocks:
        lines_out.extend(b["lines"])
    return lines_out


def _detect_recurring_lines(all_page_lines: list[list[dict]], page_count: int) -> set[str]:
    """Identify recurring headers/footers appearing across multiple pages."""
    if page_count < 3:
        return set()

    doc_freq: Counter[str] = Counter()
    for p_lines in all_page_lines:
        seen_on_page: set[str] = set()
        for ln in p_lines:
            norm = _normalize_for_recurrence(ln["text"])
            if not norm or len(norm) < 4:
                continue
            # Check margin lines heavily, or any exact line recurring across many pages
            if ln.get("in_margin") or len(norm) <= 120:
                seen_on_page.add(norm)
        for norm in seen_on_page:
            doc_freq[norm] += 1

    threshold = max(3, int(page_count * 0.22))
    recurring = {norm for norm, count in doc_freq.items() if count >= threshold}
    return recurring


def _is_boilerplate_line(text: str, recurring: set[str]) -> bool:
    s = (text or "").strip()
    if not s:
        return True
    if SEPARATOR_RE.match(s):
        return True
    if PAGE_NUM_ONLY_RE.match(s):
        return True
    norm = _normalize_for_recurrence(s)
    if norm in recurring:
        return True
    # Catch inline trailing "Page 12" combined with professor/college metadata
    if re.search(r"\bpage\s+\d+\s*$", s, re.I) and len(s) < 140 and BOILERPLATE_LINE_RE.search(s):
        return True
    # Short single-line metadata lines (professor names, institute name, course codes)
    if len(s) < 130 and re.search(
        r"\b(?:prof\.?\s+[A-Z]|assistant\s+professor|associate\s+professor|east\s+west|autonomous\s+institute|subject\s+code\s*:|course\s+code\s*:|isbn\b|belagavi|vtu\b)\b",
        s,
        re.I,
    ):
        return True
    return False


def _is_boilerplate_page(raw_lines: list[dict], cleaned_text: str, page_number: int, page_count: int) -> bool:
    """Detect cover pages, syllabus tables, and pure bibliography/reference pages."""
    if not cleaned_text or len(cleaned_text.strip()) < 25:
        return True

    joined_raw = "\n".join(ln["text"] for ln in raw_lines)
    low = joined_raw.lower()

    # Very early pages (cover / syllabus / TOC)
    if page_number <= min(4, max(1, page_count // 6)):
        meta_hits = len(
            re.findall(
                r"\b(?:syllabus|cie\s+marks|see\s+marks|total\s+marks|course\s+title|course\s+code|subject\s+code|teaching\s+hours|exam\s+hours|credits|course\s+objectives?|course\s+outcomes?|autonomous\s+institute|research\s+centre|scheme|department\s+of|text\s*books?|reference\s+books?)\b",
                low,
            )
        )
        if meta_hits >= 2:
            return True
        # Cover page with very little non-metadata prose
        if len(cleaned_text.split()) < 35 and re.search(r"\b(department|institute|prof\.?|subject\s+code|semester|university)\b", low):
            return True

    # Detect bibliography / syllabus reference pages
    if re.search(r"\b(?:text\s*books?|reference\s+books?|suggested\s+reading)\b", low) and re.search(
        r"\b(?:edition|mcgraw|pearson|wiley|springer|oxford|isbn|publisher)\b", low
    ):
        return True

    return False


def _join_broken_lines(lines: list[dict]) -> list[str]:
    """Repair PDF hard-wrapped sentences and hyphenated words while keeping headings & bullets separate."""
    merged: list[str] = []
    for ln in lines:
        txt = ln["text"].strip()
        if not txt:
            continue
        is_bullet = bool(re.match(r"^(?:•|\d+[.)]|[a-zA-Z][.)])\s+", txt))
        is_heading_like = bool(ln.get("is_bold")) and len(txt) <= 105 and not txt.endswith(".")
        is_module = bool(re.match(r"^(?:module|unit|chapter|part)\s*[-–:\s]*\d+", txt, re.I))

        if merged and not is_bullet and not is_heading_like and not is_module:
            prev = merged[-1]
            # Repair hyphenated word wrap: "manage-" + "ment" -> "management"
            if prev.endswith("-") and txt[0].islower():
                merged[-1] = prev[:-1] + txt
                continue
            # Join wrapped prose sentence if previous didn't end cleanly
            if (
                not re.search(r"[.!?:;]$", prev)
                and len(prev) > 35
                and not re.match(r"^(?:module|unit|chapter|part)\s*[-–:\s]*\d+", prev, re.I)
                and not prev.startswith("•")
                and (txt[0].islower() or prev.endswith(","))
            ):
                merged[-1] = f"{prev} {txt}"
                continue

        merged.append(txt)
    return merged


def _infer_page_title(cleaned_lines: list[str], headings: list[dict], page_number: int) -> str:
    """Pick the most meaningful academic heading on a page instead of metadata."""
    for h in headings:
        t = h["text"].strip(" :•-*")
        if 3 <= len(t) <= 95 and not PAGE_NUM_ONLY_RE.match(t) and not BOILERPLATE_LINE_RE.search(t):
            if not re.match(r"^(?:definition|example|note|table|figure|output|code)\b[:\-]?$", t, re.I):
                return t
    for ln in cleaned_lines[:5]:
        t = ln.strip(" :•-*")
        if 4 <= len(t) <= 95 and not PAGE_NUM_ONLY_RE.match(t) and not BOILERPLATE_LINE_RE.search(t):
            return t
    return f"Page {page_number}"


def extract_pdf(file_path: str, min_text_chars_for_native: int = 35) -> dict:
    """Extract clean, layout-aware academic content per page from a PDF file.

    Features:
    - Multi-column reading order detection
    - Automatic recurring header/footer/page-number removal
    - Cover, syllabus, and bibliography boilerplate tagging
    - Font/boldness heading candidate extraction for topic hierarchy
    - OCR fallback on scanned/image-only pages when Tesseract is available
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {file_path}")

    import pymupdf as fitz  # PyMuPDF

    ocr_ready = is_ocr_available()
    ocr_used_any = False
    warnings: list[str] = []

    raw_page_lines: list[list[dict]] = []
    ocr_flags: list[bool] = []
    image_counts: list[int] = []

    with fitz.open(str(path)) as doc:
        page_count = len(doc)
        for idx, page in enumerate(doc):
            imgs = len(page.get_images(full=True))
            image_counts.append(imgs)
            lines = _extract_page_lines_with_layout(page)
            raw_char_len = sum(len(ln["text"]) for ln in lines)
            used_ocr = False

            if raw_char_len < min_text_chars_for_native and (imgs > 0 or raw_char_len == 0):
                if ocr_ready:
                    pix = page.get_pixmap(dpi=200)
                    ocr_text, warn = ocr_image_bytes(pix.tobytes("png"))
                    if warn and warn not in warnings:
                        warnings.append(warn)
                    if len(ocr_text.strip()) > raw_char_len:
                        lines = [
                            {
                                "text": _normalize_bullets_and_spaces(ln),
                                "x0": 0.0,
                                "y0": float(i * 14),
                                "x1": 500.0,
                                "y1": float(i * 14 + 12),
                                "font_size": 11.0,
                                "max_font_size": 11.0,
                                "is_bold": False,
                                "in_margin": False,
                            }
                            for i, ln in enumerate(ocr_text.splitlines())
                            if ln.strip()
                        ]
                        used_ocr = True
                        ocr_used_any = True
                elif raw_char_len == 0 and "Tesseract OCR" not in " ".join(warnings):
                    warnings.append(
                        "Some pages appear scanned/image-only. Install Tesseract OCR to extract text from scanned pages."
                    )

            raw_page_lines.append(lines)
            ocr_flags.append(used_ocr)

    # Detect repeated headers/footers across the entire PDF
    recurring = _detect_recurring_lines(raw_page_lines, page_count)

    # Compute document median body font size so headings stand out reliably
    all_sizes = [ln["font_size"] for pl in raw_page_lines for ln in pl if len(ln["text"]) > 20]
    body_font_size = sorted(all_sizes)[len(all_sizes) // 2] if all_sizes else 11.0

    pages: list[dict] = []
    skipped_boilerplate_pages = 0

    for idx, p_lines in enumerate(raw_page_lines):
        page_number = idx + 1
        filtered_lines = [ln for ln in p_lines if not _is_boilerplate_line(ln["text"], recurring)]

        # Extract genuine heading candidates from typography
        heading_candidates: list[dict] = []
        for ln in filtered_lines:
            txt = ln["text"].strip()
            if len(txt) < 3 or len(txt) > 110:
                continue
            if txt.startswith("•") or re.match(r"^[•\-\*]\s", txt):
                continue
            if SEPARATOR_RE.match(txt) or PAGE_NUM_ONLY_RE.match(txt):
                continue
            # Clean trailing inline "Page X"
            txt = re.sub(r"\s+page\s+\d+\s*$", "", txt, flags=re.I).strip()
            if not txt:
                continue

            is_larger = ln["max_font_size"] >= body_font_size + 0.8
            is_bold = bool(ln["is_bold"])
            is_module = bool(re.match(r"^(?:module|unit|chapter|part)\s*[-–:\s]*\d+", txt, re.I))
            is_numbered_heading = bool(re.match(r"^\d+(?:\.\d+)*[.)]?\s+[A-Z][A-Za-z0-9\s,&/\-–()]{2,80}$", txt)) and not txt.endswith(".")

            if is_module or (is_bold and not txt.endswith(".")) or is_larger or is_numbered_heading:
                heading_candidates.append(
                    {
                        "text": txt,
                        "is_bold": is_bold,
                        "font_size": ln["max_font_size"],
                        "is_module": is_module,
                        "is_larger": is_larger,
                        "y0": ln["y0"],
                    }
                )

        merged_lines = _join_broken_lines(filtered_lines)
        cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(merged_lines)).strip()
        is_bp = _is_boilerplate_page(p_lines, cleaned, page_number, page_count)
        if is_bp:
            skipped_boilerplate_pages += 1

        title = _infer_page_title(merged_lines, heading_candidates, page_number)
        word_count = len(cleaned.split()) if cleaned else 0

        pages.append(
            {
                "page_number": page_number,
                "unit_type": "page",
                "title": title,
                "text": cleaned,
                "used_ocr": ocr_flags[idx],
                "word_count": word_count,
                "metadata": {
                    "images_count": image_counts[idx],
                    "char_count": len(cleaned),
                    "is_boilerplate": is_bp,
                    "heading_candidates": heading_candidates,
                    "lines": [
                        {
                            "text": ln["text"],
                            "is_bold": ln["is_bold"],
                            "font_size": ln["max_font_size"],
                            "y0": ln["y0"],
                        }
                        for ln in filtered_lines
                    ],
                },
            }
        )

    return {
        "page_count": page_count,
        "pages": pages,
        "ocr_used": ocr_used_any,
        "warnings": warnings,
        "body_font_size": body_font_size,
        "skipped_boilerplate_pages": skipped_boilerplate_pages,
        "removed_recurring_headers": len(recurring),
    }
