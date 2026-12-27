"""Automated verification tests for Module 10: Profile, Daily Streaks, XP, Titles & Achievements."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP_DIR = Path(tempfile.mkdtemp(prefix="slaa_gamif_test_"))
os.environ["SLAA_DATA_DIR"] = str(TMP_DIR)
os.environ["SLAA_DB_PATH"] = str(TMP_DIR / "gamif_test.db")

from fastapi.testclient import TestClient  # noqa: E402
from backend import models  # noqa: E402
from backend.database import SessionLocal  # noqa: E402
from backend.main import create_app  # noqa: E402
from backend.services.gamification_service import record_meaningful_activity  # noqa: E402


def run_gamification_tests() -> None:
    app = create_app()
    client = TestClient(app)

    print("[1/7] Checking unauthenticated login does NOT grant streak or XP...")
    reg = client.post("/api/auth/register", json={
        "name": "Maya Learner", "email": "maya@uni.edu", "password": "Password1", "confirm_password": "Password1"
    })
    assert reg.status_code == 200
    prof = client.get("/api/profile").json()
    assert prof["streak"]["current_streak"] == 0, "Login must NOT increase streak"
    assert prof["profile"]["total_xp"] == 0, "Login must NOT award XP"
    assert len(prof["titles"]) == 7, "Expected 7 seeded learning title milestones"
    assert len(prof["achievements"]) == 10, "Expected 10 seeded achievement badges"
    assert len(prof["calendar"]) == 84, "Expected 84-day (12-week) calendar"

    print("[2/7] Checking locked title & locked cosmetic theme are rejected (403)...")
    locked_title = prof["titles"][0]  # Curious Explorer (3 days)
    assert client.put("/api/profile", json={"selected_title_id": locked_title["id"]}).status_code == 403
    assert client.put("/api/profile", json={"selected_theme": "emerald"}).status_code == 403

    print("[3/7] Checking same-day activities do NOT double-count streak or duplicate XP...")
    db = SessionLocal()
    user = db.query(models.User).filter(models.User.email == "maya@uni.edu").first()

    r1 = record_meaningful_activity(db, user.id, "topic_studied", reference_id="t1", detail="Studied Topic 1", explicit_date="2026-12-20")
    assert r1["current_streak"] == 1
    xp_after_first = r1["total_xp"]
    assert xp_after_first > 0

    # Repeat same topic on same day -> streak stays 1 AND XP is NOT duplicated
    r_dup = record_meaningful_activity(db, user.id, "topic_studied", reference_id="t1", detail="Studied Topic 1", explicit_date="2026-12-20")
    assert r_dup["current_streak"] == 1
    assert r_dup["total_xp"] == xp_after_first, "Duplicate XP reward must be prevented!"

    # Different activity same day -> streak STILL stays 1, XP increases
    r_mm = record_meaningful_activity(db, user.id, "mindmap_explored", reference_id="t1", detail="Explored Mind Map", explicit_date="2026-12-20")
    assert r_mm["current_streak"] == 1, "Multiple activities same day must not double-count streak"
    assert r_mm["total_xp"] > xp_after_first

    print("[4/7] Checking 3-day consecutive streak unlocks 'Curious Explorer' & badge...")
    record_meaningful_activity(db, user.id, "quiz_completed", reference_id="q1", detail="Perfect Quiz", explicit_date="2026-12-21", score_percent=100.0)
    r3 = record_meaningful_activity(db, user.id, "active_recall", reference_id="ar1", detail="Active Recall", explicit_date="2026-12-22")
    assert r3["current_streak"] == 3
    assert r3["longest_streak"] == 3

    prof_after = client.get("/api/profile").json()
    earned_codes = {a["code"] for a in prof_after["achievements"] if a["earned"]}
    assert {"first_topic", "first_mindmap", "first_quiz", "perfect_quiz", "streak_3"}.issubset(earned_codes), earned_codes

    explorer = next(t for t in prof_after["titles"] if t["code"] == "curious_explorer")
    assert explorer["unlocked"] is True, "Curious Explorer should unlock at 3-day streak"

    print("[5/7] Checking unlocked title & unlocked cosmetic theme can now be equipped...")
    upd = client.put("/api/profile", json={
        "selected_title_id": explorer["id"],
        "selected_theme": "ocean",
        "bio": "Visual learning enthusiast!",
        "avatar_emoji": "🦉",
    })
    assert upd.status_code == 200, upd.text
    assert upd.json()["profile"]["selected_theme"] == "ocean"
    assert upd.json()["profile"]["active_title"]["code"] == "curious_explorer"

    print("[6/7] Checking gentle missed-day reset preserves longest streak...")
    r_miss = record_meaningful_activity(db, user.id, "topic_studied", reference_id="t2", detail="Back after break", explicit_date="2026-12-26")
    assert r_miss["current_streak"] == 1
    assert r_miss["longest_streak"] == 3, "Longest streak must always be preserved!"

    print("[7/7] Checking gentle missed-day message is non-shaming...")
    st = db.query(models.DailyStreak).filter(models.DailyStreak.user_id == user.id).first()
    st.last_active_date = "2026-12-20"
    db.commit()
    db.close()

    prof_miss = client.get("/api/profile").json()
    assert prof_miss["streak"]["missed_day_message"] is not None
    assert "No pressure" in prof_miss["streak"]["missed_day_message"]

    print("\nALL 7 GAMIFICATION, STREAK, XP & PROFILE TESTS PASSED!")


if __name__ == "__main__":
    run_gamification_tests()
