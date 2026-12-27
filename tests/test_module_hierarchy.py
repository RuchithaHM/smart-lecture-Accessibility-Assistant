"""Tests for automatic Module-wise and Topic-wise PDF organization & persistence."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP_DIR = Path(tempfile.mkdtemp(prefix="slaa_mod_test_"))
os.environ["SLAA_DATA_DIR"] = str(TMP_DIR)
os.environ["SLAA_DB_PATH"] = str(TMP_DIR / "mod_test.db")

from backend import models  # noqa: E402
from backend.database import SessionLocal, init_db  # noqa: E402
from backend.services.auth_service import hash_password  # noqa: E402
from backend.services.file_service import save_upload_bytes  # noqa: E402
from backend.services.pipeline_service import process_material_sync  # noqa: E402
from backend.services.topic_service import build_modules_and_topics  # noqa: E402

TM_PDF = ROOT / "data" / "uploads" / "documents" / "377ff67ec2cc4067a5c7f46d94f308a4.pdf"


def run_module_hierarchy_tests() -> None:
    print("[1/6] Initializing fresh database with CourseModule & Topic migration...")
    init_db()
    db = SessionLocal()
    user = models.User(name="Tester", email="mod@uni.edu", password_hash=hash_password("Pass1234"))
    db.add(user)
    db.commit()
    db.refresh(user)

    subj = models.Subject(user_id=user.id, name="Technical Management", module_name="All Modules")
    db.add(subj)
    db.commit()
    db.refresh(subj)

    assert TM_PDF.exists(), f"Missing real 5-module PDF at {TM_PDF}"
    print("[2/6] Processing real 83-page 5-module TM Notes PDF...")
    saved = save_upload_bytes("TM Notes for CS Stream.pdf", TM_PDF.read_bytes())
    mat = models.Material(
        subject_id=subj.id,
        title="TM Notes",
        original_filename=saved["original_filename"],
        stored_path=saved["stored_path"],
        file_type=saved["file_type"],
        input_mode="notes_only",
        file_size_bytes=saved["file_size_bytes"],
    )
    db.add(mat)
    db.commit()
    db.refresh(mat)
    process_material_sync(mat.id)

    print("[3/6] Verifying all 5 modules detected in exact order...")
    mods = (
        db.query(models.CourseModule)
        .filter(models.CourseModule.subject_id == subj.id)
        .order_by(models.CourseModule.order_index.asc())
        .all()
    )
    assert len(mods) == 5, f"Expected 5 modules, got {len(mods)}: {[m.display_name for m in mods]}"
    assert [m.module_number for m in mods] == [1, 2, 3, 4, 5]
    for m in mods:
        print(f"   Module {m.module_number}: {m.display_name} (pp. {m.page_start}-{m.page_end}, topics={len(m.topics)}, conf={m.confidence})")
        assert len(m.topics) >= 1, f"Module {m.module_number} must have at least 1 topic"
        assert m.page_start is not None and m.page_end is not None
        assert m.page_start <= m.page_end

    print("[4/6] Verifying module page boundaries do NOT overlap/mix content...")
    for i in range(len(mods) - 1):
        assert mods[i].page_end <= mods[i + 1].page_start, (
            f"Modules {mods[i].module_number} and {mods[i + 1].module_number} overlap!"
        )

    print("[5/6] Verifying missing-module & uncertain-boundary warnings...")
    synthetic_pages = [
        {"page_number": 1, "unit_type": "page", "title": "Module 1", "text": "Intro content", "metadata": {"is_boilerplate": False, "heading_candidates": [{"text": "Module 1: Intro", "is_bold": True, "font_size": 14, "is_larger": True, "y0": 50}]}},
        {"page_number": 2, "unit_type": "page", "title": "Module 3", "text": "Later content", "metadata": {"is_boilerplate": False, "heading_candidates": [{"text": "Module 3: Advanced", "is_bold": True, "font_size": 14, "is_larger": True, "y0": 50}]}},
    ]
    check = build_modules_and_topics(synthetic_pages, "gap.pdf")
    assert check["missing_module_numbers"] == [2], f"Expected missing module [2], got {check['missing_module_numbers']}"
    assert len(check["warnings"]) >= 1

    print("[6/6] Verifying hierarchy persists cleanly across fresh DB session...")
    db.close()
    db2 = SessionLocal()
    mods2 = db2.query(models.CourseModule).filter(models.CourseModule.subject_id == subj.id).all()
    topics2 = db2.query(models.Topic).filter(models.Topic.subject_id == subj.id).all()
    assert len(mods2) == 5
    assert all(t.module_id is not None for t in topics2), "Every topic must be linked to its CourseModule"
    db2.close()

    print("\nALL 6 MODULE-TOPIC HIERARCHY TESTS PASSED!")


if __name__ == "__main__":
    run_module_hierarchy_tests()
