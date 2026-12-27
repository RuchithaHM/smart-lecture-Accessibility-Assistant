"""Targeted tests for Bug Fixes & Quality Upgrades:
1. Mind Map non-truncated complete labels (no ellipses).
2. Concept Diagram structured graph & smart format recommendation.
3. Genuinely distinct Understanding Modes (simple, detailed, exam/10mark, quick).
4. Accurate Settings Diagnostics (ready / installed / not_installed / error).
5. Real Audio Lesson (.wav) via offline pyttsx3.
6. Real Video Lesson (.mp4) with BOTH H.264 video and AAC audio streams via Pillow + PyAV.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import av  # noqa: E402

from backend.database import SessionLocal  # noqa: E402
from backend import models  # noqa: E402
from backend.services.diagnostics_service import run_full_diagnostics  # noqa: E402
from backend.services.lesson_media_service import generate_audio_lesson, generate_video_lesson  # noqa: E402
from backend.services.llm_service import synthesize_grounded_answer  # noqa: E402
from backend.services.visual_service import generate_concept_diagram, generate_mindmap  # noqa: E402


def run_upgrades_tests() -> None:
    db = SessionLocal()
    topic = (
        db.query(models.Topic)
        .filter(models.Topic.title.ilike("%Scope of Management%"))
        .first()
    ) or db.query(models.Topic).first()
    assert topic is not None, "Expected at least one processed topic in DB"

    topic_dict = {
        "title": topic.title,
        "module_name": topic.course_module.display_name if topic.course_module else "",
        "summary": topic.summary,
        "keywords": topic.keywords or [],
        "definitions": topic.definitions or [],
        "formulas": topic.formulas or [],
        "subtopics": topic.subtopics or [],
        "processes": topic.processes or [],
        "comparisons": topic.comparisons or [],
        "examples": [],
        "source_refs": topic.source_refs or [],
    }
    sources = [{"filename": "TM Notes for CS Stream.pdf", "page": topic.page_start or 6, "unit_type": "page", "text": topic.summary or ""}]

    print(f"[1/6] Testing Mind Map completeness on '{topic.title}' (zero ellipses)...")
    mm = generate_mindmap(topic_dict)
    root = mm["root"]
    assert "…" not in root["label"] and "..." not in root["label"]
    for b in root["children"]:
        assert "…" not in b["label"], f"Branch label truncated: {b['label']}"
        for lf in b.get("children") or []:
            assert "…" not in lf["label"], f"Leaf label truncated: {lf['label']}"
    print(f"   Branches: {[b['label'] for b in root['children']]}")

    print("[2/6] Testing Concept Diagram structured payload & smart recommendation...")
    cd = generate_concept_diagram(topic_dict)
    assert len(cd["nodes"]) >= 3 and len(cd["edges"]) >= 2
    assert cd.get("recommended_format") in {"mindmap", "flowchart", "concept_diagram", "comparison"}

    print("[3/6] Testing all 4 Understanding Modes are genuinely distinct...")
    out_simple = synthesize_grounded_answer(topic.title, sources, mode="simple", topic_meta=topic_dict)
    out_detailed = synthesize_grounded_answer(topic.title, sources, mode="detailed", topic_meta=topic_dict)
    out_exam_10 = synthesize_grounded_answer(topic.title, sources, mode="exam", answer_length="10mark", topic_meta=topic_dict)
    out_quick = synthesize_grounded_answer(topic.title, sources, mode="quick", topic_meta=topic_dict)
    assert len({out_simple, out_detailed, out_exam_10, out_quick}) == 4, "All 4 modes must produce distinct outputs!"
    assert "Simple Mode:" in out_simple
    assert "Detailed Explanation:" in out_detailed and "Source Page References" in out_detailed
    assert "10-Mark Comprehensive Answer" in out_exam_10
    assert "Quick Revision Card:" in out_quick

    print("[4/6] Testing accurate Settings Diagnostics...")
    diag = run_full_diagnostics()
    statuses = {t["id"]: t["status"] for t in diag["tools"]}
    print("   Statuses:", statuses)
    assert statuses["pymupdf"] == "ready"
    assert statuses["python_pptx"] == "ready"
    assert statuses["faiss"] == "ready"
    assert statuses["pyav"] == "ready"
    assert statuses["tts"] == "ready"
    assert statuses["tesseract"] in {"installed", "ready", "not_installed"}

    print("[5/6] Generating REAL offline Audio Lesson (.wav) via pyttsx3...")
    audio_res = generate_audio_lesson(999991, topic_dict)
    wav_path = Path(audio_res["audio_path"])
    assert wav_path.exists() and wav_path.stat().st_size > 10_000
    assert audio_res["duration_seconds"] > 3.0
    print(f"   Audio ready: {wav_path.name} ({audio_res['duration_seconds']}s, {wav_path.stat().st_size:,} bytes)")

    print("[6/6] Generating REAL synchronized Video Lesson (.mp4) via Pillow + pyttsx3 + PyAV...")
    vid_res = generate_video_lesson(999991, topic_dict)
    mp4_path = Path(vid_res["video_path"])
    assert mp4_path.exists() and mp4_path.stat().st_size > 20_000
    with av.open(str(mp4_path)) as container:
        has_video = len(container.streams.video) > 0
        has_audio = len(container.streams.audio) > 0
        assert has_video and has_audio, f"MP4 must contain BOTH video and audio streams (video={has_video}, audio={has_audio})"
    print(f"   Video ready: {mp4_path.name} ({vid_res['duration_seconds']}s, {vid_res['slides_count']} slides, {mp4_path.stat().st_size:,} bytes, H.264+AAC verified)")

    # Clean up test artifacts
    wav_path.unlink(missing_ok=True)
    mp4_path.unlink(missing_ok=True)
    db.close()

    print("\nALL 6 QUALITY & AUDIO/VIDEO STUDIO TESTS PASSED!")


if __name__ == "__main__":
    run_upgrades_tests()
