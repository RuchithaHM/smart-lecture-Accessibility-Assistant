"""Real database-backed analytics and genuine revision recommendations."""

from __future__ import annotations

from collections import defaultdict


def compute_dashboard_stats(db, user_id: int) -> dict:
    from backend import models

    subjects = db.query(models.Subject).filter(models.Subject.user_id == user_id).all()
    subject_ids = [s.id for s in subjects]

    if subject_ids:
        materials = db.query(models.Material).filter(models.Material.subject_id.in_(subject_ids)).all()
        topics = db.query(models.Topic).filter(models.Topic.subject_id.in_(subject_ids)).all()
        attempts = (
            db.query(models.QuizAttempt)
            .filter(models.QuizAttempt.subject_id.in_(subject_ids))
            .order_by(models.QuizAttempt.created_at.desc())
            .all()
        )
        all_records = (
            db.query(models.RevisionRecord)
            .filter(models.RevisionRecord.subject_id.in_(subject_ids))
            .order_by(models.RevisionRecord.created_at.desc())
            .all()
        )
        visuals = db.query(models.GeneratedVisual).filter(models.GeneratedVisual.subject_id.in_(subject_ids)).all()
        flashcards = db.query(models.Flashcard).filter(models.Flashcard.subject_id.in_(subject_ids)).all()
    else:
        materials, topics, attempts, all_records, visuals, flashcards = [], [], [], [], [], []

    records = all_records[:15]

    topics_studied = sum(1 for t in topics if t.is_studied or (t.study_count or 0) > 0)
    completed_sessions = len(records)
    avg_score = (
        round(sum(a.score_percent for a in attempts) / len(attempts), 1)
        if attempts
        else 0.0
    )

    recent_activities = [
        {
            "id": r.id,
            "activity_type": r.activity_type,
            "result": r.result,
            "detail": r.detail,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in records[:8]
    ]

    recent_materials = [
        {
            "id": m.id,
            "subject_id": m.subject_id,
            "title": m.title,
            "original_filename": m.original_filename,
            "file_type": m.file_type,
            "input_mode": m.input_mode,
            "status": m.status,
            "progress_percent": m.progress_percent,
            "page_count": m.page_count,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in sorted(materials, key=lambda x: x.created_at or 0, reverse=True)[:6]
    ]

    # Subject-wise progress breakdown
    subject_progress = []
    for s in subjects:
        s_topics = [t for t in topics if t.subject_id == s.id]
        s_studied = sum(1 for t in s_topics if t.is_studied or (t.study_count or 0) > 0)
        s_mats = sum(1 for m in materials if m.subject_id == s.id)
        pct = round((s_studied / len(s_topics)) * 100, 1) if s_topics else 0.0
        subject_progress.append(
            {
                "subject_id": s.id,
                "name": s.name,
                "color": s.color,
                "materials_count": s_mats,
                "topics_total": len(s_topics),
                "topics_studied": s_studied,
                "progress_percent": pct,
            }
        )

    # Quiz trend (last 10 attempts oldest -> newest)
    quiz_trend = [
        {
            "id": a.id,
            "score_percent": a.score_percent,
            "correct_count": a.correct_count,
            "total_questions": a.total_questions,
            "date": a.created_at.strftime("%b %d") if a.created_at else "",
        }
        for a in reversed(attempts[:10])
    ]

    # Revision activity counts by type (strictly user-scoped)
    activity_counts: dict[str, int] = defaultdict(int)
    for r in all_records:
        activity_counts[r.activity_type] += 1

    # Genuine revision recommendations based on actual low scores, unstudied topics, or review flashcards
    recommendations = []
    needs_review_cards = sum(1 for c in flashcards if c.status == "review")
    if needs_review_cards > 0:
        recommendations.append(
            {
                "type": "flashcards",
                "title": f"Review {needs_review_cards} marked flashcard(s)",
                "reason": "You marked these flashcards as 'Need revision' during your last session.",
                "priority": "high",
            }
        )

    low_topics = [t for t in topics if t.mastery_score and t.mastery_score < 60]
    for t in low_topics[:3]:
        recommendations.append(
            {
                "type": "topic",
                "topic_id": t.id,
                "subject_id": t.subject_id,
                "title": f"Revisit: {t.title}",
                "reason": f"Current quiz mastery is {round(t.mastery_score, 1)}% — practice once more to strengthen recall.",
                "priority": "high",
            }
        )

    unstudied = [t for t in topics if not t.is_studied and (t.study_count or 0) == 0]
    if unstudied and len(recommendations) < 4:
        recommendations.append(
            {
                "type": "topic",
                "topic_id": unstudied[0].id,
                "subject_id": unstudied[0].subject_id,
                "title": f"Start exploring: {unstudied[0].title}",
                "reason": f"{len(unstudied)} topic(s) from your uploaded materials haven't been studied yet.",
                "priority": "medium",
            }
        )

    return {
        "totals": {
            "subjects": len(subjects),
            "materials": len(materials),
            "topics_total": len(topics),
            "topics_studied": topics_studied,
            "completed_sessions": completed_sessions,
            "visuals_saved": len(visuals),
            "flashcards_total": len(flashcards),
            "flashcards_mastered": sum(1 for c in flashcards if c.status == "know"),
            "quiz_attempts": len(attempts),
            "average_quiz_score": avg_score,
        },
        "subject_progress": subject_progress,
        "quiz_trend": quiz_trend,
        "activity_counts": dict(activity_counts),
        "recent_activities": recent_activities,
        "recent_materials": recent_materials,
        "recommendations": recommendations,
        "frequently_revisited": [
            {
                "topic_id": t.id,
                "title": t.title,
                "study_count": t.study_count or 0,
                "mastery_score": round(t.mastery_score or 0.0, 1),
            }
            for t in sorted(topics, key=lambda x: x.study_count or 0, reverse=True)[:5]
            if (t.study_count or 0) > 0
        ],
    }
