"""End-to-end verification tests for Smart Lecture Accessibility Assistant."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Use an isolated temporary SQLite database for clean testing
TMP_DIR = Path(tempfile.mkdtemp(prefix="slaa_test_"))
os.environ["SLAA_DATA_DIR"] = str(TMP_DIR)
os.environ["SLAA_DB_PATH"] = str(TMP_DIR / "test.db")

import pymupdf as fitz  # noqa: E402
from pptx import Presentation  # noqa: E402

from backend import models  # noqa: E402
from backend.database import SessionLocal, init_db  # noqa: E402
from backend.services.auth_service import hash_password  # noqa: E402
from backend.services.chatbot_service import answer_student_question  # noqa: E402
from backend.services.file_service import save_upload_bytes  # noqa: E402
from backend.services.llm_service import synthesize_grounded_answer  # noqa: E402
from backend.services.pipeline_service import process_material_sync  # noqa: E402
from backend.services.quiz_service import (  # noqa: E402
    generate_flashcards_from_topics,
    generate_quiz_questions_from_topics,
    grade_answer,
)
from backend.services.sync_service import match_transcript_to_document  # noqa: E402
from backend.services.visual_service import generate_visual  # noqa: E402


def _create_sample_pdf(path: Path) -> None:
    doc = fitz.open()
    # Page 1: Definitions & RAM vs ROM comparison
    p1 = doc.new_page()
    p1.insert_text(
        (50, 60),
        "Memory Hierarchy and Storage Systems\n\n"
        "RAM is defined as volatile primary memory that stores active programs and data temporarily.\n"
        "ROM is defined as non-volatile memory that retains firmware instructions even without power.\n"
        "Cache Memory is a high-speed buffer located between the CPU and main memory.\n\n"
        "RAM vs ROM Comparison:\n"
        "RAM is fast, volatile, and read-write. ROM is slower, non-volatile, and usually read-only.\n"
        "Feature | RAM | ROM\n"
        "Volatility | Volatile | Non-volatile\n"
        "Access | Read and Write | Read Only\n"
        "Usage | Active OS & Apps | BIOS / Firmware\n",
        fontsize=11,
    )
    # Page 2: Formula & Process steps
    p2 = doc.new_page()
    p2.insert_text(
        (50, 60),
        "Effective Access Time and Paging Process\n\n"
        "Paging is defined as a memory management scheme that eliminates the need for contiguous allocation.\n"
        "EAT = h * (c + m) + (1 - h) * (c + 2 * m)\n"
        "where h is TLB hit ratio, c is TLB lookup time, and m is main memory access time.\n\n"
        "Address Translation Steps:\n"
        "1. CPU generates a logical address containing page number and offset.\n"
        "2. Check TLB for the page number.\n"
        "3. If TLB hit, read frame number directly.\n"
        "4. If TLB miss, consult page table in main memory.\n"
        "5. Combine frame number with offset to form physical address.\n",
        fontsize=11,
    )
    doc.save(str(path))
    doc.close()


def _create_sample_pptx(path: Path) -> None:
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Virtual Memory Overview"
    body = slide.placeholders[1].text_frame
    body.text = "Virtual Memory allows execution of processes not completely in RAM."
    p = body.add_paragraph()
    p.text = "Page Fault: occurs when a referenced page is not loaded in main memory."
    prs.save(str(path))


def run_all_tests() -> None:
    print("[1/10] Initializing database...")
    init_db()
    db = SessionLocal()
    user = models.User(
        name="Test Student",
        email="tester@university.edu",
        password_hash=hash_password("TestPass123"),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    assert user is not None, "Test user should exist"

    # Create subject
    subj = models.Subject(user_id=user.id, name="Operating Systems", module_name="Unit 2 - Memory")
    db.add(subj)
    db.commit()
    db.refresh(subj)

    # Create and process sample PDF
    print("[2/10] Generating & processing real PDF...")
    pdf_path = TMP_DIR / "os_memory.pdf"
    _create_sample_pdf(pdf_path)
    saved_pdf = save_upload_bytes("os_memory.pdf", pdf_path.read_bytes())
    mat_pdf = models.Material(
        subject_id=subj.id,
        title="OS Memory Notes",
        original_filename=saved_pdf["original_filename"],
        stored_path=saved_pdf["stored_path"],
        file_type=saved_pdf["file_type"],
        input_mode="notes_only",
        file_size_bytes=saved_pdf["file_size_bytes"],
    )
    db.add(mat_pdf)
    db.commit()
    db.refresh(mat_pdf)
    process_material_sync(mat_pdf.id)

    db.refresh(mat_pdf)
    assert mat_pdf.status == "completed", f"PDF failed: {mat_pdf.status_message}"
    assert mat_pdf.page_count == 2
    assert len(mat_pdf.contents) == 2

    # Create and process sample PPTX
    print("[3/10] Generating & processing real PPTX...")
    pptx_path = TMP_DIR / "virtual_mem.pptx"
    _create_sample_pptx(pptx_path)
    saved_pptx = save_upload_bytes("virtual_mem.pptx", pptx_path.read_bytes())
    mat_pptx = models.Material(
        subject_id=subj.id,
        title="Virtual Memory Slides",
        original_filename=saved_pptx["original_filename"],
        stored_path=saved_pptx["stored_path"],
        file_type=saved_pptx["file_type"],
        input_mode="notes_only",
        file_size_bytes=saved_pptx["file_size_bytes"],
    )
    db.add(mat_pptx)
    db.commit()
    db.refresh(mat_pptx)
    process_material_sync(mat_pptx.id)
    db.refresh(mat_pptx)
    assert mat_pptx.status == "completed", f"PPTX failed: {mat_pptx.status_message}"
    assert mat_pptx.page_count == 1

    # Verify topics, definitions, formulas, processes, comparisons
    print("[4/10] Verifying extracted topics, definitions, formulas & processes...")
    topics = db.query(models.Topic).filter(models.Topic.subject_id == subj.id).all()
    assert len(topics) >= 2, f"Expected >=2 topics, got {len(topics)}"
    all_defs = [d for t in topics for d in (t.definitions or [])]
    all_forms = [f for t in topics for f in (t.formulas or [])]
    all_procs = [p for t in topics for p in (t.processes or [])]
    all_comps = [c for t in topics for c in (t.comparisons or [])]
    assert len(all_defs) >= 2, f"Expected definitions, got {all_defs}"
    assert len(all_forms) >= 1, f"Expected EAT formula, got {all_forms}"
    assert len(all_procs) >= 1, f"Expected paging steps, got {all_procs}"
    assert len(all_comps) >= 1, f"Expected RAM vs ROM comparison, got {all_comps}"

    # Verify all 7 visual generators
    print("[5/10] Testing all 7 visual generators...")
    t0 = next((t for t in topics if t.formulas), topics[0])
    t_dict = {
        "title": t0.title,
        "summary": t0.summary,
        "keywords": t0.keywords,
        "definitions": t0.definitions,
        "formulas": t0.formulas,
        "subtopics": t0.subtopics,
        "processes": t0.processes,
        "comparisons": t0.comparisons,
        "source_refs": t0.source_refs,
    }
    for vtype in ("mindmap", "flowchart", "concept_diagram", "comparison", "formula_sheet", "memory_aids", "revision_sheet"):
        vis = generate_visual(vtype, t_dict)
        assert isinstance(vis, dict) and len(vis) > 0, f"Empty visual for {vtype}"
    assert "flowchart TD" in generate_visual("flowchart", t_dict)["mermaid"]
    assert generate_visual("formula_sheet", t_dict)["has_formulas"] is True

    # Test RAG chatbot + source citations + visual integration
    print("[6/10] Testing RAG chatbot & visual integration...")
    reply = answer_student_question(db, "Explain RAM vs ROM and give me a mind map", user_id=user.id, subject_id=subj.id, response_mode="simple")
    assert len(reply["sources"]) > 0, "Chatbot must return real source citations"
    assert reply["visual_payload"] is not None, "Chatbot must return embedded visual when requested"
    assert reply["visual_payload"]["visual_type"] == "mindmap"

    # Test honest refusal on unrelated topic
    unrelated = answer_student_question(db, "Explain photosynthesis in plants", user_id=user.id, subject_id=subj.id, response_mode="simple")
    assert len(unrelated["sources"]) == 0, "Should not fabricate citations for unrelated query"

    # Test Understanding Modes & Exam-oriented answers
    print("[7/10] Testing Understanding Modes (Simple, Detailed, Exam)...")
    exam_ans = synthesize_grounded_answer(
        "Explain paging",
        sources=[{"filename": "os_memory.pdf", "page": 2, "unit_type": "page", "text": mat_pdf.contents[1].text}],
        mode="exam",
        answer_length="long",
        topic_meta=t_dict,
    )
    assert "Introduction" in exam_ans and "Definition" in exam_ans and "Conclusion" in exam_ans

    # Test Flashcards & Quiz generation + scoring
    print("[8/10] Testing Flashcards & Quiz grading...")
    cards = generate_flashcards_from_topics(topics, count=5)
    assert len(cards) >= 2
    quiz_qs = generate_quiz_questions_from_topics(topics, count=4)
    assert len(quiz_qs) >= 2
    q_mcq = next((q for q in quiz_qs if q["question_type"] == "mcq"), None)
    if q_mcq:
        obj = models.QuizQuestion(**{**q_mcq, "subject_id": subj.id})
        ok, _ = grade_answer(obj, q_mcq["correct_answer"])
        bad, _ = grade_answer(obj, "WRONG_OPTION")
        assert ok is True and bad is False

    # Test semantic lecture-to-slide sync with synthetic transcript segments
    print("[9/10] Testing semantic transcript-to-slide matching...")
    mat_audio = models.Material(
        subject_id=subj.id,
        title="OS Lecture Audio",
        original_filename="lecture1.mp3",
        stored_path=str(TMP_DIR / "lecture1.mp3"),
        file_type="audio",
        input_mode="audio",
        status="completed",
    )
    db.add(mat_audio)
    db.commit()
    db.refresh(mat_audio)
    db.add_all([
        models.LectureTranscript(material_id=mat_audio.id, segment_index=0, start_time=0.0, end_time=12.0, text="Today we compare RAM volatile memory versus ROM non-volatile firmware."),
        models.LectureTranscript(material_id=mat_audio.id, segment_index=1, start_time=12.0, end_time=28.0, text="Now let us calculate effective access time EAT using TLB hit ratio and paging."),
    ])
    db.commit()
    mappings = match_transcript_to_document(db, mat_audio.id, mat_pdf.id)
    assert len(mappings) == 2
    assert mappings[0]["page_number"] == 1, f"Expected seg 0 -> page 1, got {mappings[0]}"
    assert mappings[1]["page_number"] == 2, f"Expected seg 1 -> page 2, got {mappings[1]}"

    # Verify DB persistence across fresh session
    print("[10/10] Verifying database persistence across fresh session...")
    db.close()
    db2 = SessionLocal()
    assert db2.query(models.Subject).filter(models.Subject.name == "Operating Systems").count() == 1
    assert db2.query(models.GeneratedVisual).count() >= 2
    db2.close()

    print("\nALL 10 END-TO-END TESTS PASSED!")


if __name__ == "__main__":
    run_all_tests()
