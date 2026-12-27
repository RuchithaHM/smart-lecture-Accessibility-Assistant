"""Background document and media processing pipeline with live progress tracking."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from backend import models
from backend.database import SessionLocal
from backend.services.audio_service import transcribe_media
from backend.services.pdf_service import extract_pdf
from backend.services.ppt_service import extract_ppt
from backend.services.rag_service import reindex_subject_from_db
from backend.services.topic_service import build_modules_and_topics
from backend.services.visual_service import generate_visual

logger = logging.getLogger(__name__)


def _update_material(db, material, status: str, progress: int, message: str, error: str | None = None):
    material.status = status
    material.progress_percent = progress
    material.status_message = message
    if error is not None:
        material.error_message = error
    db.commit()


def process_material_sync(material_id: int) -> None:
    """Process an uploaded PDF, PPTX, audio, or video file end-to-end.

    Safe to call inside a FastAPI BackgroundTasks worker or directly in tests.
    """
    db = SessionLocal()
    try:
        material = db.query(models.Material).filter(models.Material.id == material_id).first()
        if not material:
            return

        _update_material(db, material, "processing", 10, "Starting material analysis...")

        if material.file_type in {"pdf", "ppt", "pptx"}:
            # 1. Extract text
            if material.file_type == "pdf":
                _update_material(db, material, "processing", 25, "Extracting text from PDF (OCR check enabled)...")
                extracted = extract_pdf(material.stored_path)
            else:
                _update_material(db, material, "processing", 25, "Extracting slides, tables, and notes from presentation...")
                extracted = extract_ppt(material.stored_path)

            pages = extracted.get("pages") or []
            material.page_count = int(extracted.get("page_count") or len(pages))
            material.ocr_used = bool(extracted.get("ocr_used"))

            # Replace existing DocumentContent rows for idempotency
            db.query(models.DocumentContent).filter(models.DocumentContent.material_id == material.id).delete()
            for p in pages:
                db.add(
                    models.DocumentContent(
                        material_id=material.id,
                        page_number=p["page_number"],
                        unit_type=p["unit_type"],
                        title=p["title"],
                        text=p["text"],
                        used_ocr=p.get("used_ocr", False),
                        word_count=p.get("word_count", 0),
                        metadata_json=p.get("metadata", {}),
                    )
                )
            db.commit()

            # 2. Detect Modules and hierarchical Topics within each module
            _update_material(db, material, "processing", 55, "Detecting modules, topics, definitions, formulas & comparisons...")
            hierarchy = build_modules_and_topics(pages, material.original_filename, fallback_title=material.title)
            modules_data = hierarchy.get("modules") or []

            # Safely replace previous modules & topics belonging ONLY to this material
            db.query(models.Topic).filter(models.Topic.material_id == material.id).delete()
            db.query(models.CourseModule).filter(models.CourseModule.material_id == material.id).delete()
            db.commit()

            created_topics = []
            for mod_d in modules_data:
                cm = models.CourseModule(
                    subject_id=material.subject_id,
                    material_id=material.id,
                    module_number=mod_d["module_number"],
                    title=mod_d["title"],
                    display_name=mod_d["display_name"],
                    order_index=mod_d["order_index"],
                    page_start=mod_d.get("page_start"),
                    page_end=mod_d.get("page_end"),
                    confidence=mod_d.get("confidence", "high"),
                    is_complete=bool(mod_d.get("is_complete", True)),
                    warning_message=mod_d.get("warning_message", ""),
                )
                db.add(cm)
                db.flush()

                for td in mod_d.get("topics") or []:
                    t = models.Topic(
                        subject_id=material.subject_id,
                        material_id=material.id,
                        module_id=cm.id,
                        order_index=td.get("order_index", 0),
                        page_start=td.get("page_start"),
                        page_end=td.get("page_end"),
                        title=td["title"],
                        summary=td["summary"],
                        keywords=td["keywords"],
                        definitions=td["definitions"],
                        formulas=td["formulas"],
                        subtopics=td["subtopics"],
                        processes=td["processes"],
                        comparisons=td["comparisons"],
                        source_refs=td["source_refs"],
                    )
                    db.add(t)
                    db.flush()
                    created_topics.append((t, td))

                    # Auto-generate an initial Mind Map for immediate visual exploration
                    mm_payload = generate_visual("mindmap", td)
                    db.add(
                        models.GeneratedVisual(
                            subject_id=material.subject_id,
                            topic_id=t.id,
                            visual_type="mindmap",
                            title=f"Mind Map: {td['title']}",
                            payload=mm_payload,
                            source_refs=td["source_refs"],
                            is_saved=True,
                        )
                    )
            db.commit()

            # 3. Build vector search index for RAG chatbot
            _update_material(db, material, "processing", 82, "Building semantic search index for AI Assistant...")
            idx_info = reindex_subject_from_db(db, material.subject_id)

            warnings = list(extracted.get("warnings") or []) + list(hierarchy.get("warnings") or [])
            skipped_bp = int(extracted.get("skipped_boilerplate_pages") or 0)
            removed_hdr = int(extracted.get("removed_recurring_headers") or 0)
            msg = f"Ready! Detected {len(modules_data)} module(s), {len(created_topics)} topic(s) across {material.page_count} page(s)."
            if skipped_bp or removed_hdr:
                msg += f" Cleaned {removed_hdr} recurring header/footer(s) and skipped {skipped_bp} cover/syllabus page(s)."
            if warnings:
                msg += f" Note: {warnings[0]}"

            material.processed_at = datetime.now(timezone.utc)
            _update_material(db, material, "completed", 100, msg)

            db.add(
                models.RevisionRecord(
                    subject_id=material.subject_id,
                    activity_type="upload",
                    result="completed",
                    detail=f"Processed {material.original_filename} ({len(created_topics)} topics)",
                )
            )
            db.commit()

        elif material.file_type in {"audio", "video"}:
            _update_material(db, material, "processing", 25, "Transcribing recording with faster-whisper (CPU int8)...")
            result = transcribe_media(material.stored_path)
            segments = result.get("segments") or []
            material.duration_seconds = result.get("duration_seconds")

            db.query(models.LectureTranscript).filter(models.LectureTranscript.material_id == material.id).delete()
            for seg in segments:
                db.add(
                    models.LectureTranscript(
                        material_id=material.id,
                        segment_index=seg["segment_index"],
                        start_time=seg["start_time"],
                        end_time=seg["end_time"],
                        text=seg["text"],
                    )
                )
            db.commit()

            _update_material(db, material, "processing", 85, "Indexing transcript for AI Assistant search...")
            reindex_subject_from_db(db, material.subject_id)

            material.processed_at = datetime.now(timezone.utc)
            _update_material(
                db,
                material,
                "completed",
                100,
                f"Transcribed {len(segments)} timestamped segment(s) ({result.get('language', 'en')}).",
            )
            db.add(
                models.RevisionRecord(
                    subject_id=material.subject_id,
                    activity_type="upload",
                    result="completed",
                    detail=f"Transcribed lecture recording {material.original_filename} ({len(segments)} segments)",
                )
            )
            db.commit()

    except Exception as exc:
        logger.exception("Processing failed for material %s: %s", material_id, exc)
        try:
            material = db.query(models.Material).filter(models.Material.id == material_id).first()
            if material:
                _update_material(db, material, "error", 0, f"Processing failed: {exc}", error=str(exc))
        except Exception:
            pass
    finally:
        db.close()
