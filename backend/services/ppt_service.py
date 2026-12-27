"""PowerPoint (.pptx / .ppt) text, table, and speaker-notes extraction."""

from __future__ import annotations

import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)


def extract_ppt(file_path: str) -> dict:
    """Extract slide-by-slide content from PPTX files using python-pptx."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Presentation not found: {file_path}")

    if path.suffix.lower() == ".ppt":
        # Legacy binary .ppt requires LibreOffice/PowerPoint conversion; report honestly
        raise ValueError(
            "Legacy .ppt binary format requires conversion to .pptx (e.g., via Microsoft PowerPoint or LibreOffice). "
            "Please save as .pptx or export as PDF and upload again."
        )

    from pptx import Presentation

    prs = Presentation(str(path))
    slides_data: list[dict] = []

    for idx, slide in enumerate(prs.slides):
        slide_num = idx + 1
        title_text = ""
        body_parts: list[str] = []
        table_lines: list[str] = []

        # Attempt to get explicit slide title
        try:
            if slide.shapes.title and slide.shapes.title.text:
                title_text = slide.shapes.title.text.strip()
        except Exception:
            title_text = ""

        for shape in slide.shapes:
            # Skip title shape duplicate
            if slide.shapes.title is not None and shape == slide.shapes.title:
                continue

            if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    txt = (para.text or "").strip()
                    if txt:
                        body_parts.append(txt)

            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    cells = [cell.text.replace("\n", " ").strip() for cell in row.cells]
                    if any(cells):
                        table_lines.append(" | ".join(cells))

        # Speaker notes if present
        notes_text = ""
        try:
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                notes_text = (slide.notes_slide.notes_text_frame.text or "").strip()
        except Exception:
            notes_text = ""

        sections = []
        if title_text:
            sections.append(title_text)
        if body_parts:
            sections.append("\n".join(body_parts))
        if table_lines:
            sections.append("Table:\n" + "\n".join(table_lines))
        if notes_text:
            sections.append("Speaker Notes:\n" + notes_text)

        full_text = re.sub(r"\n{3,}", "\n\n", "\n\n".join(sections)).strip()
        if not title_text:
            first_line = body_parts[0] if body_parts else f"Slide {slide_num}"
            title_text = first_line[:100]

        slides_data.append(
            {
                "page_number": slide_num,
                "unit_type": "slide",
                "title": title_text,
                "text": full_text,
                "used_ocr": False,
                "word_count": len(full_text.split()) if full_text else 0,
                "metadata": {
                    "has_table": bool(table_lines),
                    "has_notes": bool(notes_text),
                    "char_count": len(full_text),
                },
            }
        )

    return {
        "page_count": len(slides_data),
        "pages": slides_data,
        "ocr_used": False,
        "warnings": [],
    }
