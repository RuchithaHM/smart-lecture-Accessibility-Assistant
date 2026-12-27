"""Targeted verification against the real TM Notes PDF (if present locally)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.services.llm_service import synthesize_grounded_answer
from backend.services.pdf_service import extract_pdf
from backend.services.topic_service import build_topics_from_pages
from backend.services.visual_service import generate_concept_diagram, generate_mindmap

TM_PDF = ROOT / "data" / "uploads" / "documents" / "377ff67ec2cc4067a5c7f46d94f308a4.pdf"


def run_tm_quality_test() -> None:
    if not TM_PDF.exists():
        print("TM PDF not found locally; skipping.")
        return

    print("[1/5] Extracting TM Notes PDF with layout-aware cleaner...")
    extracted = extract_pdf(str(TM_PDF))
    assert extracted["page_count"] == 83
    assert extracted["removed_recurring_headers"] >= 2, "Should detect repeated header & footer"
    assert extracted["skipped_boilerplate_pages"] >= 3, "Should skip cover/syllabus pages"
    # Verify header/footer text removed from content page 5
    p5_text = extracted["pages"][4]["text"]
    assert "Prof. Varshitha" not in p5_text, "Professor footer must be stripped!"
    assert "BCSTM306" not in p5_text, "Course code header must be stripped!"
    assert "East West Institute" not in p5_text, "College metadata must be stripped!"

    print("[2/5] Verifying hierarchical topic extraction...")
    topics = build_topics_from_pages(extracted["pages"], "TM Notes for CS Stream.pdf")
    assert len(topics) >= 5, f"Expected >= 5 real topics, got {len(topics)}"
    titles = [t["title"] for t in topics]
    print("   Extracted Topic Titles:", titles)
    for bad in ("EAST WEST", "Technical Management for CSE Stream", "Behavior."):
        assert not any(bad.lower() in ttl.lower() for ttl in titles), f"Junk topic title found: {bad}"
    # Verify unique normalized topic titles WITHIN each module (never merge across different modules!)
    mod_title_pairs = [(t["module_name"].lower(), t["title"].lower()) for t in topics]
    assert len(set(mod_title_pairs)) == len(mod_title_pairs), "Duplicate topic titles found within the same module!"
    # Verify source page refs preserved
    for t in topics:
        assert len(t["source_refs"]) >= 1, f"Missing source_refs on {t['title']}"

    print("[3/5] Verifying Simple Explanation quality (no raw metadata / joined walls)...")
    t0 = topics[0]
    exp = synthesize_grounded_answer(
        f"Explain {t0['title']}",
        sources=[{"filename": "TM Notes for CS Stream.pdf", "page": 5, "unit_type": "page", "text": p5_text}],
        mode="simple",
        topic_meta=t0,
    )
    assert "Simple Mode:" in exp or "Simple Explanation:" in exp
    assert "One Concept at a Time" in exp or "Key Terms Explained" in exp
    assert "Prof. Varshitha" not in exp
    assert "BCSTM306" not in exp

    print("[4/5] Verifying hierarchical Mind Map (no duplicate/generic self-branches)...")
    mm = generate_mindmap(t0)
    root = mm["root"]
    assert len(root["children"]) >= 2, f"Expected >= 2 branches, got {len(root['children'])}"
    branch_labels = [b["label"].lower() for b in root["children"]]
    assert root["label"].lower() not in branch_labels, "Mind map must not repeat main topic as its own branch"
    assert len(set(branch_labels)) == len(branch_labels), "Mind map branches must not duplicate"

    print("[5/5] Verifying structured Concept Diagram (nodes + labeled edges)...")
    cd = generate_concept_diagram(t0)
    assert "nodes" in cd and "edges" in cd
    assert len(cd["nodes"]) >= 4, f"Expected >= 4 concept nodes, got {len(cd['nodes'])}"
    assert len(cd["edges"]) >= 3, "Expected labeled relationship edges"
    assert all(e.get("label") for e in cd["edges"]), "All edges must have relationship labels"

    print("\nALL 5 TM NOTES QUALITY TESTS PASSED!")


if __name__ == "__main__":
    run_tm_quality_test()
