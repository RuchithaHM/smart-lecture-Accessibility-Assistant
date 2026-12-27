"""Semantic synchronization between optional lecture transcripts and PDF/PPT slides/pages."""

from __future__ import annotations

import logging

import numpy as np

logger = logging.getLogger(__name__)


def _classify_confidence(score: float) -> str:
    if score >= 0.38:
        return "strong"
    if score >= 0.20:
        return "moderate"
    return "estimated"


def match_transcript_to_document(db, media_material_id: int, document_material_id: int) -> list[dict]:
    """Compute semantic similarity between transcript segments and document pages/slides.

    Honesty guarantee: uncertain low-similarity matches are explicitly labeled 'estimated'.
    """
    from backend import models

    segments = (
        db.query(models.LectureTranscript)
        .filter(models.LectureTranscript.material_id == media_material_id)
        .order_by(models.LectureTranscript.segment_index.asc())
        .all()
    )
    pages = (
        db.query(models.DocumentContent)
        .filter(models.DocumentContent.material_id == document_material_id)
        .order_by(models.DocumentContent.page_number.asc())
        .all()
    )

    if not segments or not pages:
        return []

    page_texts = [p.text or "" for p in pages]
    seg_texts = [s.text or "" for s in segments]

    from sklearn.feature_extraction.text import TfidfVectorizer

    vectorizer = TfidfVectorizer(ngram_range=(1, 2), max_features=3000, stop_words="english")
    try:
        page_mat = vectorizer.fit_transform(page_texts)
        seg_mat = vectorizer.transform(seg_texts)
        sim_matrix = (seg_mat @ page_mat.T).toarray()
    except ValueError:
        sim_matrix = np.zeros((len(segments), len(pages)))

    # Clear old mappings for this pair
    db.query(models.SlideMapping).filter(
        models.SlideMapping.media_material_id == media_material_id,
        models.SlideMapping.document_material_id == document_material_id,
    ).delete()

    results = []
    for i, seg in enumerate(segments):
        row = sim_matrix[i]
        best_idx = int(np.argmax(row)) if len(row) else 0
        best_score = float(row[best_idx]) if len(row) else 0.0
        matched_page = pages[best_idx]
        label = _classify_confidence(best_score)

        mapping = models.SlideMapping(
            media_material_id=media_material_id,
            document_material_id=document_material_id,
            segment_id=seg.id,
            page_number=matched_page.page_number,
            unit_type=matched_page.unit_type,
            similarity_score=round(best_score, 4),
            confidence_label=label,
            matched_snippet=(matched_page.text or "")[:180],
        )
        db.add(mapping)
        results.append(
            {
                "segment_id": seg.id,
                "start_time": seg.start_time,
                "end_time": seg.end_time,
                "transcript_text": seg.text,
                "page_number": matched_page.page_number,
                "unit_type": matched_page.unit_type,
                "similarity_score": round(best_score, 4),
                "confidence_label": label,
            }
        )

    db.commit()
    return results
