"""Gamification engine: profiles, real daily streaks, XP ledger, titles, and achievements."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from backend import models

# Canonical Streak Learning Titles (unlocked automatically at milestones)
TITLE_SEEDS = [
    {"code": "curious_explorer", "name": "Curious Explorer", "min_streak_days": 3, "icon": "🧭", "color": "#0D9488", "description": "Maintained a 3-day learning streak."},
    {"code": "knowledge_seeker", "name": "Knowledge Seeker", "min_streak_days": 7, "icon": "🔭", "color": "#2563EB", "description": "Learned consistently for 7 days in a row."},
    {"code": "mind_master", "name": "Mind Master", "min_streak_days": 15, "icon": "🧠", "color": "#7C3AED", "description": "Built a 15-day visual learning streak."},
    {"code": "knowledge_champion", "name": "Knowledge Champion", "min_streak_days": 30, "icon": "🏆", "color": "#D97706", "description": "Reached a 30-day daily study streak."},
    {"code": "learning_legend", "name": "Learning Legend", "min_streak_days": 50, "icon": "⚡", "color": "#DB2777", "description": "Sustained 50 consecutive days of learning."},
    {"code": "legendary_scholar", "name": "Legendary Scholar", "min_streak_days": 100, "icon": "👑", "color": "#4F46E5", "description": "Achieved an extraordinary 100-day streak."},
    {"code": "eternal_learner", "name": "Eternal Learner", "min_streak_days": 365, "icon": "🌌", "color": "#1E1B4B", "description": "A full year of consistent daily learning."},
]

# Canonical Achievement Definitions
ACHIEVEMENT_SEEDS = [
    {"code": "first_topic", "name": "First Topic Completed", "description": "Completed studying your first topic from uploaded notes.", "icon": "📖", "color": "#6D28D9", "xp_reward": 40, "category": "milestone"},
    {"code": "first_mindmap", "name": "First Mind Map Explored", "description": "Generated and explored your first interactive mind map.", "icon": "🗺️", "color": "#2563EB", "xp_reward": 45, "category": "milestone"},
    {"code": "first_quiz", "name": "First Quiz Completed", "description": "Submitted your first practice quiz.", "icon": "📝", "color": "#0D9488", "xp_reward": 50, "category": "quiz"},
    {"code": "perfect_quiz", "name": "Perfect Score!", "description": "Achieved a 100% score on a practice quiz.", "icon": "💯", "color": "#D97706", "xp_reward": 100, "category": "quiz"},
    {"code": "five_topics", "name": "Five Topics Understood", "description": "Studied 5 distinct topics across your materials.", "icon": "🎯", "color": "#7C3AED", "xp_reward": 80, "category": "milestone"},
    {"code": "consistent_revision", "name": "Consistent Reviser", "description": "Completed 5 revision activities (flashcards or active recall).", "icon": "🔁", "color": "#DB2777", "xp_reward": 60, "category": "revision"},
    {"code": "streak_3", "name": "3-Day Streak Spark", "description": "Reached a 3-day learning streak.", "icon": "🔥", "color": "#EA580C", "xp_reward": 50, "category": "streak"},
    {"code": "streak_7", "name": "7-Day Habit Builder", "description": "Reached a 7-day learning streak.", "icon": "🌟", "color": "#D97706", "xp_reward": 90, "category": "streak"},
    {"code": "streak_15", "name": "15-Day Momentum", "description": "Reached a 15-day learning streak.", "icon": "🚀", "color": "#7C3AED", "xp_reward": 150, "category": "streak"},
    {"code": "streak_30", "name": "30-Day Mastery", "description": "Reached a 30-day learning streak.", "icon": "🏆", "color": "#4F46E5", "xp_reward": 250, "category": "streak"},
]

# Balanced XP rewards per meaningful activity
XP_REWARDS = {
    "topic_studied": 20,
    "mindmap_explored": 25,
    "visual_study": 15,
    "quiz_completed": 35,
    "active_recall": 15,
    "flashcard_review": 10,
    "learning_session": 20,
}

# Unlockable Cosmetic Themes
THEME_CATALOG = [
    {"id": "lavender", "name": "Classic Lavender", "preview": "linear-gradient(135deg, #6D28D9, #9333EA)", "unlock_hint": "Unlocked by default", "min_level": 1, "min_streak": 0},
    {"id": "midnight", "name": "Midnight Nebula", "preview": "linear-gradient(135deg, #0F172A, #4F46E5)", "unlock_hint": "Unlocked by default", "min_level": 1, "min_streak": 0},
    {"id": "ocean", "name": "Oceanic Focus", "preview": "linear-gradient(135deg, #0284C7, #0D9488)", "unlock_hint": "Reach Level 2 or 3-day streak", "min_level": 2, "min_streak": 3},
    {"id": "sunset", "name": "Violet Sunset", "preview": "linear-gradient(135deg, #9333EA, #EC4899)", "unlock_hint": "Reach Level 3 or 7-day streak", "min_level": 3, "min_streak": 7},
    {"id": "emerald", "name": "Emerald Scholar", "preview": "linear-gradient(135deg, #059669, #0D9488)", "unlock_hint": "Reach Level 4 or 15-day streak", "min_level": 4, "min_streak": 15},
]

AVATAR_EMOJIS = ["🎓", "🚀", "🧠", "⚡", "🦉", "🌟", "📚", "🎨", "🔮", "🦋", "🐼", "🦊"]
AVATAR_BGS = [
    "linear-gradient(135deg, #6D28D9, #EC4899)",
    "linear-gradient(135deg, #4F46E5, #06B6D4)",
    "linear-gradient(135deg, #7C3AED, #2563EB)",
    "linear-gradient(135deg, #0D9488, #059669)",
    "linear-gradient(135deg, #D97706, #EC4899)",
    "linear-gradient(135deg, #1E1B4B, #6D28D9)",
]


def seed_gamification_catalog(db: Session) -> None:
    """Idempotently seed LearningTitle milestones and AchievementDefinition badges."""
    for t in TITLE_SEEDS:
        existing = db.query(models.LearningTitle).filter(models.LearningTitle.code == t["code"]).first()
        if not existing:
            db.add(models.LearningTitle(**t))
    for a in ACHIEVEMENT_SEEDS:
        existing = db.query(models.AchievementDefinition).filter(models.AchievementDefinition.code == a["code"]).first()
        if not existing:
            db.add(models.AchievementDefinition(**a))
    db.commit()


def ensure_profile_and_streak(db: Session, user_id: int) -> tuple[models.StudentProfile, models.DailyStreak]:
    profile = db.query(models.StudentProfile).filter(models.StudentProfile.user_id == user_id).first()
    if not profile:
        profile = models.StudentProfile(user_id=user_id, current_level=1, total_xp=0)
        db.add(profile)
        db.flush()

    streak = db.query(models.DailyStreak).filter(models.DailyStreak.user_id == user_id).first()
    if not streak:
        streak = models.DailyStreak(user_id=user_id, current_streak=0, longest_streak=0, total_active_days=0)
        db.add(streak)
        db.flush()

    db.commit()
    return profile, streak


def resolve_local_date(tz_name: str | None = None, explicit_date: str | None = None) -> str:
    """Return YYYY-MM-DD in the student's local timezone safely."""
    if explicit_date and len(explicit_date) == 10:
        try:
            date.fromisoformat(explicit_date)
            return explicit_date
        except ValueError:
            pass
    try:
        tz = ZoneInfo(tz_name or "UTC")
        return datetime.now(tz).date().isoformat()
    except Exception:
        return datetime.now(timezone.utc).date().isoformat()


def calculate_level(total_xp: int) -> dict:
    """Progressive level formula: Level L requires (L-1)*100 XP step (100, 250, 450, 700...)."""
    xp = max(0, int(total_xp or 0))
    level = 1
    threshold = 0
    step = 100
    while xp >= threshold + step:
        threshold += step
        level += 1
        step += 50
    next_level_xp = threshold + step
    progress_pct = round(((xp - threshold) / step) * 100, 1) if step else 100.0
    return {
        "level": level,
        "xp_in_level": xp - threshold,
        "xp_needed_for_next": step,
        "next_level_total_xp": next_level_xp,
        "progress_percent": min(100.0, max(0.0, progress_pct)),
    }


def _award_xp_once(db: Session, user_id: int, activity_type: str, xp_amount: int, dedup_key: str, reason: str) -> int:
    if xp_amount <= 0:
        return 0
    exists = (
        db.query(models.XPTransaction)
        .filter(models.XPTransaction.user_id == user_id, models.XPTransaction.dedup_key == dedup_key)
        .first()
    )
    if exists:
        return 0
    db.add(
        models.XPTransaction(
            user_id=user_id,
            activity_type=activity_type,
            xp_amount=xp_amount,
            dedup_key=dedup_key,
            reason=reason[:300],
        )
    )
    return xp_amount


def _unlock_achievement(db: Session, user_id: int, code: str) -> dict | None:
    defn = db.query(models.AchievementDefinition).filter(models.AchievementDefinition.code == code).first()
    if not defn:
        return None
    already = (
        db.query(models.StudentAchievement)
        .filter(models.StudentAchievement.user_id == user_id, models.StudentAchievement.achievement_id == defn.id)
        .first()
    )
    if already:
        return None
    db.add(models.StudentAchievement(user_id=user_id, achievement_id=defn.id))
    _award_xp_once(
        db,
        user_id=user_id,
        activity_type="achievement",
        xp_amount=defn.xp_reward,
        dedup_key=f"ach:{code}",
        reason=f"Unlocked achievement: {defn.name}",
    )
    return {
        "code": defn.code,
        "name": defn.name,
        "description": defn.description,
        "icon": defn.icon,
        "xp_reward": defn.xp_reward,
    }


def record_meaningful_activity(
    db: Session,
    user_id: int,
    activity_type: str,
    reference_id: str = "",
    detail: str = "",
    explicit_date: str | None = None,
    score_percent: float | None = None,
) -> dict:
    """Record a meaningful learning activity, update streak (once per day), award XP, and unlock badges/titles.

    IMPORTANT: Never call this on login or simple page load!
    """
    profile, streak = ensure_profile_and_streak(db, user_id)
    local_day = resolve_local_date(profile.timezone, explicit_date=explicit_date)
    today_dt = date.fromisoformat(local_day)

    # 1. Store real activity record
    db.add(
        models.LearningActivityRecord(
            user_id=user_id,
            activity_type=activity_type,
            reference_id=str(reference_id or ""),
            local_date=local_day,
            detail=(detail or activity_type.replace("_", " ").title())[:400],
        )
    )

    # 2. Update Daily Streak (strictly once per local calendar day)
    streak_updated = False
    if streak.last_active_date is None:
        streak.current_streak = 1
        streak.longest_streak = 1
        streak.last_active_date = local_day
        streak.total_active_days = 1
        streak_updated = True
    elif streak.last_active_date == local_day:
        # Already counted today — do NOT double-count!
        streak_updated = False
    else:
        prev_dt = date.fromisoformat(streak.last_active_date)
        delta_days = (today_dt - prev_dt).days
        if delta_days == 1:
            streak.current_streak = (streak.current_streak or 0) + 1
            streak.total_active_days = (streak.total_active_days or 0) + 1
            streak.last_active_date = local_day
            streak_updated = True
        elif delta_days > 1:
            # Gentle reset on missed day(s) — longest streak is always preserved!
            streak.current_streak = 1
            streak.total_active_days = (streak.total_active_days or 0) + 1
            streak.last_active_date = local_day
            streak_updated = True
        # If delta_days < 0 (older backfilled date), leave current streak untouched

    if (streak.current_streak or 0) > (streak.longest_streak or 0):
        streak.longest_streak = streak.current_streak

    # 3. Award balanced XP with deduplication key
    base_xp = XP_REWARDS.get(activity_type, 10)
    dedup_key = f"{activity_type}:{reference_id}:{local_day}" if reference_id else f"{activity_type}:{local_day}"
    xp_earned = _award_xp_once(
        db,
        user_id=user_id,
        activity_type=activity_type,
        xp_amount=base_xp,
        dedup_key=dedup_key,
        reason=detail or activity_type.replace("_", " ").title(),
    )

    # 4. Evaluate real achievements
    db.flush()
    newly_unlocked: list[dict] = []

    if activity_type == "topic_studied":
        ach = _unlock_achievement(db, user_id, "first_topic")
        if ach:
            newly_unlocked.append(ach)

    if activity_type == "mindmap_explored":
        ach = _unlock_achievement(db, user_id, "first_mindmap")
        if ach:
            newly_unlocked.append(ach)

    if activity_type == "quiz_completed":
        ach = _unlock_achievement(db, user_id, "first_quiz")
        if ach:
            newly_unlocked.append(ach)
        if score_percent is not None and score_percent >= 100.0:
            ach2 = _unlock_achievement(db, user_id, "perfect_quiz")
            if ach2:
                newly_unlocked.append(ach2)

    # Count distinct studied topics for this student
    owned_subject_ids = [s.id for s in db.query(models.Subject.id).filter(models.Subject.user_id == user_id).all()]
    if owned_subject_ids:
        studied_topics = (
            db.query(models.Topic)
            .filter(models.Topic.subject_id.in_(owned_subject_ids), models.Topic.is_studied == True)  # noqa: E712
            .count()
        )
        if studied_topics >= 5:
            ach = _unlock_achievement(db, user_id, "five_topics")
            if ach:
                newly_unlocked.append(ach)

    # Consistent revision (5+ flashcard/active_recall activities)
    rev_count = (
        db.query(models.LearningActivityRecord)
        .filter(
            models.LearningActivityRecord.user_id == user_id,
            models.LearningActivityRecord.activity_type.in_(["flashcard_review", "active_recall"]),
        )
        .count()
    )
    if rev_count >= 5:
        ach = _unlock_achievement(db, user_id, "consistent_revision")
        if ach:
            newly_unlocked.append(ach)

    # Streak milestone badges
    best_streak = max(streak.current_streak or 0, streak.longest_streak or 0)
    for req_days, code in [(3, "streak_3"), (7, "streak_7"), (15, "streak_15"), (30, "streak_30")]:
        if best_streak >= req_days:
            ach = _unlock_achievement(db, user_id, code)
            if ach:
                newly_unlocked.append(ach)

    # Recompute exact total XP from immutable XP ledger
    db.flush()
    total_xp = sum(
        row.xp_amount
        for row in db.query(models.XPTransaction.xp_amount).filter(models.XPTransaction.user_id == user_id).all()
    )
    profile.total_xp = total_xp
    lvl_info = calculate_level(total_xp)
    profile.current_level = lvl_info["level"]

    # Auto-equip highest unlocked title if student hasn't picked one yet
    unlocked_titles = (
        db.query(models.LearningTitle)
        .filter(models.LearningTitle.min_streak_days <= best_streak)
        .order_by(models.LearningTitle.min_streak_days.desc())
        .all()
    )
    new_title_unlocked = None
    if unlocked_titles and not profile.selected_title_id:
        profile.selected_title_id = unlocked_titles[0].id
        new_title_unlocked = {"name": unlocked_titles[0].name, "icon": unlocked_titles[0].icon}

    db.commit()

    return {
        "xp_earned": xp_earned + sum(a["xp_reward"] for a in newly_unlocked),
        "total_xp": profile.total_xp,
        "level": profile.current_level,
        "current_streak": streak.current_streak,
        "longest_streak": streak.longest_streak,
        "streak_updated": streak_updated,
        "newly_unlocked_achievements": newly_unlocked,
        "new_title_unlocked": new_title_unlocked,
    }


def _theme_unlocked(theme: dict, level: int, best_streak: int) -> bool:
    return level >= theme["min_level"] or best_streak >= theme["min_streak"]


def get_profile_summary(db: Session, user: models.User) -> dict:
    """Build complete real profile, streak, calendar, titles, badges & XP data."""
    profile, streak = ensure_profile_and_streak(db, user.id)
    today_str = resolve_local_date(profile.timezone)
    today_dt = date.fromisoformat(today_str)

    # Gentle missed-day check (no shaming!)
    missed_day_message = None
    effective_streak = streak.current_streak or 0
    if streak.last_active_date:
        last_dt = date.fromisoformat(streak.last_active_date)
        gap = (today_dt - last_dt).days
        if gap > 1:
            effective_streak = 0
            missed_day_message = "Welcome back! Every fresh start counts — complete one small learning activity today to begin a new streak. No pressure at all."

    best_streak = max(effective_streak, streak.longest_streak or 0)
    lvl_info = calculate_level(profile.total_xp or 0)

    # Titles
    all_titles = db.query(models.LearningTitle).order_by(models.LearningTitle.min_streak_days.asc()).all()
    titles_payload = []
    next_milestone = None
    active_title = None
    for t in all_titles:
        unlocked = best_streak >= t.min_streak_days
        entry = {
            "id": t.id,
            "code": t.code,
            "name": t.name,
            "min_streak_days": t.min_streak_days,
            "icon": t.icon,
            "color": t.color,
            "description": t.description,
            "unlocked": unlocked,
            "selected": profile.selected_title_id == t.id,
        }
        titles_payload.append(entry)
        if profile.selected_title_id == t.id and unlocked:
            active_title = entry
        if not unlocked and next_milestone is None:
            next_milestone = {
                "name": t.name,
                "icon": t.icon,
                "target_days": t.min_streak_days,
                "current_days": effective_streak,
                "remaining_days": max(0, t.min_streak_days - effective_streak),
                "progress_percent": round(min(100.0, (effective_streak / t.min_streak_days) * 100), 1),
            }

    # Achievements
    all_defs = db.query(models.AchievementDefinition).order_by(models.AchievementDefinition.id.asc()).all()
    earned_map = {
        sa.achievement_id: sa.earned_at.isoformat() if sa.earned_at else None
        for sa in db.query(models.StudentAchievement).filter(models.StudentAchievement.user_id == user.id).all()
    }
    achievements_payload = [
        {
            "id": d.id,
            "code": d.code,
            "name": d.name,
            "description": d.description,
            "icon": d.icon,
            "color": d.color,
            "xp_reward": d.xp_reward,
            "category": d.category,
            "earned": d.id in earned_map,
            "earned_at": earned_map.get(d.id),
        }
        for d in all_defs
    ]

    # 84-day (12-week) Learning Activity Calendar
    activities = db.query(models.LearningActivityRecord).filter(models.LearningActivityRecord.user_id == user.id).all()
    day_counts: dict[str, int] = defaultdict(int)
    for act in activities:
        day_counts[act.local_date] += 1

    calendar = []
    for offset in range(83, -1, -1):
        d_str = (today_dt - timedelta(days=offset)).isoformat()
        cnt = day_counts.get(d_str, 0)
        calendar.append({"date": d_str, "count": cnt, "level": 0 if cnt == 0 else (1 if cnt == 1 else (2 if cnt <= 3 else 3))})

    # Real learning stats for this user
    owned_subject_ids = [s.id for s in db.query(models.Subject.id).filter(models.Subject.user_id == user.id).all()]
    if owned_subject_ids:
        topics_studied = (
            db.query(models.Topic)
            .filter(models.Topic.subject_id.in_(owned_subject_ids), models.Topic.is_studied == True)  # noqa: E712
            .count()
        )
        attempts = db.query(models.QuizAttempt).filter(models.QuizAttempt.subject_id.in_(owned_subject_ids)).all()
    else:
        topics_studied = 0
        attempts = []

    best_quiz_score = max((a.score_percent for a in attempts), default=0.0)
    avg_quiz_score = round(sum(a.score_percent for a in attempts) / len(attempts), 1) if attempts else 0.0

    # Recent XP transactions
    txs = (
        db.query(models.XPTransaction)
        .filter(models.XPTransaction.user_id == user.id)
        .order_by(models.XPTransaction.created_at.desc())
        .limit(12)
        .all()
    )

    # Cosmetic themes with live unlock state
    themes_payload = [
        {
            **th,
            "unlocked": _theme_unlocked(th, lvl_info["level"], best_streak),
            "selected": (profile.selected_theme or "lavender") == th["id"],
        }
        for th in THEME_CATALOG
    ]

    return {
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "joined_at": user.created_at.isoformat() if user.created_at else None,
        },
        "profile": {
            "avatar_emoji": profile.avatar_emoji or "🎓",
            "avatar_bg": profile.avatar_bg or AVATAR_BGS[0],
            "avatar_url": profile.avatar_url,
            "bio": profile.bio or "",
            "selected_theme": profile.selected_theme or "lavender",
            "timezone": profile.timezone or "UTC",
            "active_title": active_title,
            "total_xp": profile.total_xp or 0,
            "level": lvl_info,
        },
        "streak": {
            "current_streak": effective_streak,
            "longest_streak": streak.longest_streak or 0,
            "total_active_days": streak.total_active_days or 0,
            "last_active_date": streak.last_active_date,
            "active_today": streak.last_active_date == today_str,
            "missed_day_message": missed_day_message,
            "next_milestone": next_milestone,
        },
        "stats": {
            "topics_studied": topics_studied,
            "quizzes_completed": len(attempts),
            "best_quiz_score": round(best_quiz_score, 1),
            "average_quiz_score": avg_quiz_score,
            "badges_earned": sum(1 for a in achievements_payload if a["earned"]),
            "badges_total": len(achievements_payload),
            "total_activities": len(activities),
        },
        "titles": titles_payload,
        "achievements": achievements_payload,
        "calendar": calendar,
        "themes": themes_payload,
        "avatar_emojis": AVATAR_EMOJIS,
        "avatar_bgs": AVATAR_BGS,
        "recent_xp": [
            {
                "id": tx.id,
                "activity_type": tx.activity_type,
                "xp_amount": tx.xp_amount,
                "reason": tx.reason,
                "created_at": tx.created_at.isoformat() if tx.created_at else None,
            }
            for tx in txs
        ],
    }
