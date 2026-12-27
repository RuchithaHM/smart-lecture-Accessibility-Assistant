"""Complete REST API routes with authentication and strict per-user data isolation."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend import models, schemas
from backend.config import AVATAR_DIR, get_system_capabilities
from backend.database import get_db
from backend.services.analytics_service import compute_dashboard_stats
from backend.services.gamification_service import (
    THEME_CATALOG,
    ensure_profile_and_streak,
    get_profile_summary,
    record_meaningful_activity,
    _theme_unlocked,
)
from backend.services.auth_service import (
    SESSION_COOKIE_NAME,
    SESSION_DURATION_DAYS,
    create_password_reset_token,
    create_session,
    delete_session,
    extract_token_from_request,
    get_current_user,
    hash_password,
    hash_token,
    normalize_email,
    serialize_user,
    validate_email_format,
    validate_password_strength,
    verify_password,
    _as_utc,
)
from backend.services.chatbot_service import answer_student_question
from backend.services.file_service import FileValidationError, delete_stored_file, save_upload_bytes
from backend.services.llm_service import check_ollama_status, synthesize_grounded_answer
from backend.services.pipeline_service import process_material_sync
from backend.services.quiz_service import (
    generate_flashcards_from_topics,
    generate_quiz_questions_from_topics,
    grade_answer,
)
from backend.services.rag_service import reindex_subject_from_db
from backend.services.sync_service import match_transcript_to_document
from backend.services.visual_service import generate_visual
from backend.services.diagnostics_service import run_full_diagnostics
from backend.services.lesson_media_service import (
    LESSONS_AUDIO_DIR,
    LESSONS_VIDEO_DIR,
    build_teaching_script,
    generate_audio_lesson,
    generate_video_lesson,
)

router = APIRouter(prefix="/api")

PALETTE_COLORS = ["#6D28D9", "#2563EB", "#0D9488", "#DB2777", "#D97706", "#4F46E5", "#059669"]


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=SESSION_DURATION_DAYS * 86400,
        path="/",
    )


def _owned_subject_ids(db: Session, user_id: int) -> list[int]:
    return [r.id for r in db.query(models.Subject.id).filter(models.Subject.user_id == user_id).all()]


def _get_owned_subject(db: Session, subject_id: int, user_id: int) -> models.Subject:
    subj = (
        db.query(models.Subject)
        .filter(models.Subject.id == subject_id, models.Subject.user_id == user_id)
        .first()
    )
    if not subj:
        raise HTTPException(status_code=404, detail="Subject not found.")
    return subj


def _get_owned_material(db: Session, material_id: int, user_id: int) -> models.Material:
    mat = (
        db.query(models.Material)
        .join(models.Subject, models.Material.subject_id == models.Subject.id)
        .filter(models.Material.id == material_id, models.Subject.user_id == user_id)
        .first()
    )
    if not mat:
        raise HTTPException(status_code=404, detail="Material not found.")
    return mat


def _get_owned_topic(db: Session, topic_id: int, user_id: int) -> models.Topic:
    topic = (
        db.query(models.Topic)
        .join(models.Subject, models.Topic.subject_id == models.Subject.id)
        .filter(models.Topic.id == topic_id, models.Subject.user_id == user_id)
        .first()
    )
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found.")
    return topic


def _serialize_subject(s: models.Subject) -> dict:
    return {
        "id": s.id,
        "name": s.name,
        "module_name": s.module_name,
        "description": s.description,
        "color": s.color,
        "materials_count": len(s.materials),
        "topics_count": len(s.topics),
        "visuals_count": len(s.visuals),
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


def _serialize_material(m: models.Material) -> dict:
    return {
        "id": m.id,
        "subject_id": m.subject_id,
        "title": m.title,
        "original_filename": m.original_filename,
        "file_type": m.file_type,
        "input_mode": m.input_mode,
        "file_size_bytes": m.file_size_bytes,
        "page_count": m.page_count,
        "duration_seconds": m.duration_seconds,
        "status": m.status,
        "progress_percent": m.progress_percent,
        "status_message": m.status_message,
        "error_message": m.error_message,
        "ocr_used": m.ocr_used,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "processed_at": m.processed_at.isoformat() if m.processed_at else None,
    }


def _serialize_topic(t: models.Topic, include_details: bool = True) -> dict:
    data = {
        "id": t.id,
        "subject_id": t.subject_id,
        "material_id": t.material_id,
        "module_id": t.module_id,
        "module_name": t.course_module.display_name if getattr(t, "course_module", None) else "",
        "order_index": t.order_index or 0,
        "page_start": t.page_start,
        "page_end": t.page_end,
        "title": t.title,
        "summary": t.summary,
        "keywords": t.keywords or [],
        "source_refs": t.source_refs or [],
        "study_count": t.study_count or 0,
        "mastery_score": round(t.mastery_score or 0.0, 1),
        "is_studied": bool(t.is_studied),
        "definitions_count": len(t.definitions or []),
        "formulas_count": len(t.formulas or []),
        "comparisons_count": len(t.comparisons or []),
        "processes_count": len(t.processes or []),
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }
    if include_details:
        data.update(
            {
                "definitions": t.definitions or [],
                "formulas": t.formulas or [],
                "subtopics": t.subtopics or [],
                "processes": t.processes or [],
                "comparisons": t.comparisons or [],
            }
        )
    return data


def _topic_to_dict(t: models.Topic) -> dict:
    return {
        "title": t.title,
        "module_name": t.course_module.display_name if getattr(t, "course_module", None) else "",
        "page_start": t.page_start,
        "page_end": t.page_end,
        "summary": t.summary or "",
        "keywords": t.keywords or [],
        "definitions": t.definitions or [],
        "formulas": t.formulas or [],
        "subtopics": t.subtopics or [],
        "processes": t.processes or [],
        "comparisons": t.comparisons or [],
        "source_refs": t.source_refs or [],
    }


def _serialize_module(cm: models.CourseModule, include_topics: bool = True) -> dict:
    data = {
        "id": cm.id,
        "subject_id": cm.subject_id,
        "material_id": cm.material_id,
        "module_number": cm.module_number,
        "title": cm.title,
        "display_name": cm.display_name,
        "order_index": cm.order_index,
        "page_start": cm.page_start,
        "page_end": cm.page_end,
        "confidence": cm.confidence,
        "is_complete": bool(cm.is_complete),
        "warning_message": cm.warning_message or "",
        "topics_count": len(cm.topics),
    }
    if include_topics:
        ordered_topics = sorted(cm.topics, key=lambda x: (x.order_index or 0, x.id))
        studied_cnt = sum(1 for t in ordered_topics if t.is_studied or (t.study_count or 0) > 0)
        data["topics_studied"] = studied_cnt
        data["progress_percent"] = round((studied_cnt / len(ordered_topics)) * 100, 1) if ordered_topics else 0.0
        data["topics"] = [
            _serialize_topic(t, include_details=True)
            for t in ordered_topics
        ]
    return data


# ---------------------------------------------------------------------------
# Public Health & Capabilities
# ---------------------------------------------------------------------------

@router.get("/health")
def health_check():
    return {"status": "ok", "app": "Smart Lecture Accessibility Assistant"}


# ---------------------------------------------------------------------------
# Module 0: Authentication & User Management
# ---------------------------------------------------------------------------

@router.post("/auth/register")
def register_user(payload: schemas.RegisterRequest, response: Response, db: Session = Depends(get_db)):
    name = payload.name.strip()
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Please enter your full name (at least 2 characters).")

    email = normalize_email(payload.email)
    if not validate_email_format(email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match.")

    pw_err = validate_password_strength(payload.password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    existing = db.query(models.User).filter(models.User.email == email).first()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists. Please log in instead.")

    user = models.User(
        name=name,
        email=email,
        password_hash=hash_password(payload.password),
        preferred_mode="simple",
        dark_mode=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_session(db, user.id)
    _set_session_cookie(response, token)
    return {
        "message": "Account created successfully!",
        "token": token,
        "user": serialize_user(user),
    }


@router.post("/auth/login")
def login_user(payload: schemas.LoginRequest, response: Response, db: Session = Depends(get_db)):
    email = normalize_email(payload.email)
    if not validate_email_format(email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    user = db.query(models.User).filter(models.User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = create_session(db, user.id)
    _set_session_cookie(response, token)
    return {
        "message": "Welcome back!",
        "token": token,
        "user": serialize_user(user),
    }


@router.post("/auth/logout")
def logout_user(request: Request, response: Response, db: Session = Depends(get_db)):
    token = extract_token_from_request(request)
    delete_session(db, token)
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"message": "Logged out successfully."}


@router.get("/auth/me")
def get_me(current_user: models.User = Depends(get_current_user)):
    return {"user": serialize_user(current_user)}


@router.post("/auth/forgot-password")
def forgot_password(payload: schemas.ForgotPasswordRequest, db: Session = Depends(get_db)):
    email = normalize_email(payload.email)
    if not validate_email_format(email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    user = db.query(models.User).filter(models.User.email == email).first()
    if not user:
        return {
            "message": "If an account exists for that email, a password reset token has been generated.",
            "local_dev_note": "No matching account was found on this local server.",
            "reset_token": None,
        }

    raw_token = create_password_reset_token(db, user.id)
    return {
        "message": "Password reset token generated. Enter it below along with your new password (expires in 30 minutes).",
        "local_dev_note": "Local mode: email delivery (SMTP) is not configured, so the reset token is shown here directly.",
        "reset_token": raw_token,
    }


@router.post("/auth/reset-password")
def reset_password(payload: schemas.ResetPasswordRequest, db: Session = Depends(get_db)):
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="New passwords do not match.")

    pw_err = validate_password_strength(payload.new_password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    t_hash = hash_token(payload.token.strip())
    row = db.query(models.PasswordResetToken).filter(models.PasswordResetToken.token_hash == t_hash).first()
    if not row or row.used:
        raise HTTPException(status_code=400, detail="Invalid or already-used reset token.")

    if _as_utc(row.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Reset token has expired. Please request a new one.")

    user = db.query(models.User).filter(models.User.id == row.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Account not found.")

    user.password_hash = hash_password(payload.new_password)
    row.used = True
    # Invalidate all existing sessions for security
    db.query(models.UserSession).filter(models.UserSession.user_id == user.id).delete()
    db.commit()

    return {"message": "Password has been reset successfully. You can now log in with your new password."}


# ---------------------------------------------------------------------------
# Protected System Capabilities & Settings
# ---------------------------------------------------------------------------

@router.get("/system/capabilities")
def system_capabilities(current_user: models.User = Depends(get_current_user)):
    return run_full_diagnostics()


@router.get("/settings")
def get_settings(current_user: models.User = Depends(get_current_user)):
    return {
        **serialize_user(current_user),
        "capabilities": run_full_diagnostics(),
    }


@router.put("/settings")
def update_settings(
    payload: schemas.SettingsUpdateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if payload.name is not None and payload.name.strip():
        current_user.name = payload.name.strip()
    if payload.preferred_mode in {"simple", "detailed", "exam", "quick"}:
        current_user.preferred_mode = payload.preferred_mode
    if payload.dark_mode is not None:
        current_user.dark_mode = payload.dark_mode
    db.commit()
    return serialize_user(current_user)


# ---------------------------------------------------------------------------
# Protected Dashboard & Analytics (Per-User)
# ---------------------------------------------------------------------------

@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return compute_dashboard_stats(db, user_id=current_user.id)


@router.get("/analytics")
def get_analytics(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return compute_dashboard_stats(db, user_id=current_user.id)


# ---------------------------------------------------------------------------
# Protected Subjects (Strict Ownership)
# ---------------------------------------------------------------------------

@router.get("/subjects")
def list_subjects(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    subjects = (
        db.query(models.Subject)
        .filter(models.Subject.user_id == current_user.id)
        .order_by(models.Subject.updated_at.desc())
        .all()
    )
    return [_serialize_subject(s) for s in subjects]


@router.post("/subjects")
def create_subject(
    payload: schemas.SubjectCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    count = db.query(models.Subject).filter(models.Subject.user_id == current_user.id).count()
    subj = models.Subject(
        user_id=current_user.id,
        name=payload.name.strip(),
        module_name=payload.module_name.strip(),
        description=payload.description.strip(),
        color=payload.color or PALETTE_COLORS[count % len(PALETTE_COLORS)],
    )
    db.add(subj)
    db.commit()
    db.refresh(subj)
    return _serialize_subject(subj)


@router.put("/subjects/{subject_id}")
def update_subject(
    subject_id: int,
    payload: schemas.SubjectUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    subj = _get_owned_subject(db, subject_id, current_user.id)
    if payload.name is not None:
        subj.name = payload.name.strip()
    if payload.module_name is not None:
        subj.module_name = payload.module_name.strip()
    if payload.description is not None:
        subj.description = payload.description.strip()
    if payload.color is not None:
        subj.color = payload.color
    db.commit()
    db.refresh(subj)
    return _serialize_subject(subj)


@router.delete("/subjects/{subject_id}")
def delete_subject(
    subject_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    subj = _get_owned_subject(db, subject_id, current_user.id)
    for mat in subj.materials:
        delete_stored_file(mat.stored_path)
    db.delete(subj)
    db.commit()
    reindex_subject_from_db(db, subject_id)
    return {"deleted": True, "subject_id": subject_id}


# ---------------------------------------------------------------------------
# Protected Materials Upload & Management
# ---------------------------------------------------------------------------

@router.get("/materials")
def list_materials(
    subject_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    owned_ids = _owned_subject_ids(db, current_user.id)
    if not owned_ids:
        return []
    q = db.query(models.Material).filter(models.Material.subject_id.in_(owned_ids))
    if subject_id is not None:
        if subject_id not in owned_ids:
            return []
        q = q.filter(models.Material.subject_id == subject_id)
    mats = q.order_by(models.Material.created_at.desc()).all()
    return [_serialize_material(m) for m in mats]


@router.post("/materials/upload")
async def upload_materials(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    subject_id: Optional[int] = Form(default=None),
    subject_name: str = Form(default=""),
    module_name: str = Form(default=""),
    topic_title: str = Form(default=""),
    input_mode: str = Form(default="notes_only"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if not files:
        raise HTTPException(status_code=400, detail="Please select at least one file to upload.")

    subj = None
    if subject_id:
        subj = _get_owned_subject(db, subject_id, current_user.id)
    if not subj:
        name = subject_name.strip() or (Path(files[0].filename or "General").stem.replace("_", " ").replace("-", " "))
        subj = (
            db.query(models.Subject)
            .filter(models.Subject.user_id == current_user.id, models.Subject.name.ilike(name))
            .first()
        )
        if not subj:
            count = db.query(models.Subject).filter(models.Subject.user_id == current_user.id).count()
            subj = models.Subject(
                user_id=current_user.id,
                name=name[:200],
                module_name=module_name.strip()[:200],
                color=PALETTE_COLORS[count % len(PALETTE_COLORS)],
            )
            db.add(subj)
            db.commit()
            db.refresh(subj)

    created_materials = []
    for upload in files:
        content = await upload.read()
        try:
            saved = save_upload_bytes(upload.filename or "upload", content)
        except FileValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        mat_title = topic_title.strip() or Path(saved["original_filename"]).stem.replace("_", " ").replace("-", " ")
        effective_mode = saved["input_mode"] if saved["input_mode"] != "notes_only" else (input_mode or "notes_only")

        mat = models.Material(
            subject_id=subj.id,
            title=mat_title[:255],
            original_filename=saved["original_filename"],
            stored_path=saved["stored_path"],
            file_type=saved["file_type"],
            input_mode=effective_mode,
            file_size_bytes=saved["file_size_bytes"],
            status="uploaded",
            progress_percent=5,
            status_message="Queued for AI processing...",
        )
        db.add(mat)
        db.commit()
        db.refresh(mat)
        background_tasks.add_task(process_material_sync, mat.id)
        created_materials.append(_serialize_material(mat))

    return {
        "subject": _serialize_subject(subj),
        "materials": created_materials,
    }


@router.get("/materials/{material_id}")
def get_material_detail(
    material_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    mat = _get_owned_material(db, material_id, current_user.id)
    data = _serialize_material(mat)
    data["contents"] = [
        {
            "id": c.id,
            "page_number": c.page_number,
            "unit_type": c.unit_type,
            "title": c.title,
            "text": c.text,
            "used_ocr": c.used_ocr,
            "word_count": c.word_count,
        }
        for c in sorted(mat.contents, key=lambda x: x.page_number)
    ]
    data["transcript_segments"] = [
        {
            "id": seg.id,
            "segment_index": seg.segment_index,
            "start_time": seg.start_time,
            "end_time": seg.end_time,
            "text": seg.text,
        }
        for seg in sorted(mat.transcript_segments, key=lambda x: x.segment_index)
    ]
    return data


@router.get("/materials/{material_id}/file")
def stream_material_file(
    material_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    mat = _get_owned_material(db, material_id, current_user.id)
    path = Path(mat.stored_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored file not found on disk.")
    return FileResponse(path, filename=mat.original_filename)


@router.post("/materials/{material_id}/reprocess")
def reprocess_material(
    material_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    mat = _get_owned_material(db, material_id, current_user.id)
    mat.status = "uploaded"
    mat.progress_percent = 5
    mat.status_message = "Re-queued for processing..."
    mat.error_message = None
    db.commit()
    background_tasks.add_task(process_material_sync, mat.id)
    return _serialize_material(mat)


@router.delete("/materials/{material_id}")
def delete_material(
    material_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    mat = _get_owned_material(db, material_id, current_user.id)
    subject_id = mat.subject_id
    delete_stored_file(mat.stored_path)
    db.delete(mat)
    db.commit()
    reindex_subject_from_db(db, subject_id)
    return {"deleted": True, "material_id": material_id}


# ---------------------------------------------------------------------------
# Protected Topics & Understanding Modes
# ---------------------------------------------------------------------------

@router.get("/subjects/{subject_id}/hierarchy")
def get_subject_hierarchy(
    subject_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    subj = _get_owned_subject(db, subject_id, current_user.id)
    modules = (
        db.query(models.CourseModule)
        .filter(models.CourseModule.subject_id == subj.id)
        .order_by(models.CourseModule.material_id.asc(), models.CourseModule.order_index.asc(), models.CourseModule.module_number.asc())
        .all()
    )
    return {
        "subject": _serialize_subject(subj),
        "modules_count": len(modules),
        "modules": [_serialize_module(m, include_topics=True) for m in modules],
    }


@router.get("/modules")
def list_modules(
    subject_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    owned_ids = _owned_subject_ids(db, current_user.id)
    if not owned_ids:
        return []
    q = db.query(models.CourseModule).filter(models.CourseModule.subject_id.in_(owned_ids))
    if subject_id is not None:
        if subject_id not in owned_ids:
            return []
        q = q.filter(models.CourseModule.subject_id == subject_id)
    mods = q.order_by(models.CourseModule.order_index.asc(), models.CourseModule.module_number.asc()).all()
    return [_serialize_module(m, include_topics=True) for m in mods]


@router.get("/topics")
def list_topics(
    subject_id: Optional[int] = Query(default=None),
    module_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    owned_ids = _owned_subject_ids(db, current_user.id)
    if not owned_ids:
        return []
    q = db.query(models.Topic).filter(models.Topic.subject_id.in_(owned_ids))
    if subject_id is not None:
        if subject_id not in owned_ids:
            return []
        q = q.filter(models.Topic.subject_id == subject_id)
    if module_id is not None:
        q = q.filter(models.Topic.module_id == module_id)
    topics = q.order_by(models.Topic.module_id.asc(), models.Topic.order_index.asc(), models.Topic.id.asc()).all()
    return [_serialize_topic(t, include_details=True) for t in topics]


@router.get("/topics/{topic_id}")
def get_topic(
    topic_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    t = _get_owned_topic(db, topic_id, current_user.id)
    return _serialize_topic(t, include_details=True)


@router.post("/topics/{topic_id}/study")
def mark_topic_studied(
    topic_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    t = _get_owned_topic(db, topic_id, current_user.id)
    t.is_studied = True
    t.study_count = (t.study_count or 0) + 1
    db.add(
        models.RevisionRecord(
            subject_id=t.subject_id,
            topic_id=t.id,
            activity_type="visual_study",
            result="completed",
            detail=f"Studied topic: {t.title}",
        )
    )
    db.commit()
    reward = record_meaningful_activity(
        db=db,
        user_id=current_user.id,
        activity_type="topic_studied",
        reference_id=str(t.id),
        detail=f"Studied topic: {t.title}",
    )
    return {"topic_id": t.id, "study_count": t.study_count, "is_studied": True, "reward": reward}


@router.post("/topics/explain")
def explain_topic_mode(
    payload: schemas.UnderstandingModeRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    t = _get_owned_topic(db, payload.topic_id, current_user.id)

    topic_dict = _topic_to_dict(t)
    # Strictly scope source content to ONLY this topic's own page range!
    sources = []
    if t.material_id:
        mat = db.query(models.Material).filter(models.Material.id == t.material_id).first()
        if mat:
            scoped_contents = sorted(mat.contents, key=lambda c: c.page_number)
            if t.page_start is not None and t.page_end is not None:
                scoped_contents = [
                    c for c in scoped_contents
                    if t.page_start <= c.page_number <= t.page_end
                ]
            for c in scoped_contents[:5]:
                sources.append(
                    {
                        "filename": mat.original_filename,
                        "page": c.page_number,
                        "unit_type": c.unit_type,
                        "text": c.text,
                    }
                )
    if not sources:
        sources = [{"filename": "Uploaded Notes", "page": 1, "unit_type": "page", "text": t.summary or ""}]

    content = synthesize_grounded_answer(
        question=f"Explain '{t.title}' in {payload.mode} mode.",
        sources=sources,
        mode=payload.mode,
        answer_length=payload.answer_length,
        topic_meta=topic_dict,
    )

    summary = models.GeneratedSummary(
        topic_id=t.id,
        mode=payload.mode,
        content=content,
        source_refs=t.source_refs or [],
    )
    db.add(summary)
    t.is_studied = True
    t.study_count = (t.study_count or 0) + 1
    db.add(
        models.RevisionRecord(
            subject_id=t.subject_id,
            topic_id=t.id,
            activity_type="mode_view",
            result=payload.mode,
            detail=f"Viewed {payload.mode} mode for {t.title}",
        )
    )
    db.commit()
    reward = record_meaningful_activity(
        db=db,
        user_id=current_user.id,
        activity_type="topic_studied",
        reference_id=f"{t.id}:{payload.mode}",
        detail=f"Explored {payload.mode} explanation for {t.title}",
    )

    return {
        "topic_id": t.id,
        "title": t.title,
        "mode": payload.mode,
        "answer_length": payload.answer_length,
        "content": content,
        "source_refs": t.source_refs or [],
        "reward": reward,
    }


# ---------------------------------------------------------------------------
# Protected Visual Learning Studio
# ---------------------------------------------------------------------------

@router.get("/visuals")
def list_visuals(
    subject_id: Optional[int] = Query(default=None),
    topic_id: Optional[int] = Query(default=None),
    visual_type: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    owned_ids = _owned_subject_ids(db, current_user.id)
    if not owned_ids:
        return []
    q = db.query(models.GeneratedVisual).filter(models.GeneratedVisual.subject_id.in_(owned_ids))
    if subject_id is not None:
        if subject_id not in owned_ids:
            return []
        q = q.filter(models.GeneratedVisual.subject_id == subject_id)
    if topic_id is not None:
        q = q.filter(models.GeneratedVisual.topic_id == topic_id)
    if visual_type:
        q = q.filter(models.GeneratedVisual.visual_type == visual_type)
    items = q.order_by(models.GeneratedVisual.created_at.desc()).all()
    return [
        {
            "id": v.id,
            "subject_id": v.subject_id,
            "topic_id": v.topic_id,
            "visual_type": v.visual_type,
            "title": v.title,
            "payload": v.payload,
            "source_refs": v.source_refs or [],
            "is_saved": bool(v.is_saved),
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in items
    ]


@router.post("/visuals/generate")
def generate_visual_endpoint(
    payload: schemas.VisualGenerateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    valid_types = {
        "mindmap", "flowchart", "concept_diagram", "comparison",
        "formula_sheet", "memory_aids", "revision_sheet",
    }
    if payload.visual_type not in valid_types:
        raise HTTPException(status_code=400, detail=f"Invalid visual_type. Choose from: {', '.join(sorted(valid_types))}")

    subj = _get_owned_subject(db, payload.subject_id, current_user.id)
    topic = None
    if payload.topic_id:
        topic = _get_owned_topic(db, payload.topic_id, current_user.id)
    if not topic:
        topic = db.query(models.Topic).filter(models.Topic.subject_id == subj.id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="No topics found for this subject yet. Upload a PDF/PPT first.")

    if not payload.regenerate:
        existing = (
            db.query(models.GeneratedVisual)
            .filter(
                models.GeneratedVisual.topic_id == topic.id,
                models.GeneratedVisual.visual_type == payload.visual_type,
            )
            .order_by(models.GeneratedVisual.created_at.desc())
            .first()
        )
        if existing:
            return {
                "id": existing.id,
                "subject_id": existing.subject_id,
                "topic_id": existing.topic_id,
                "visual_type": existing.visual_type,
                "title": existing.title,
                "payload": existing.payload,
                "source_refs": existing.source_refs or [],
                "is_saved": True,
                "cached": True,
            }

    vis_data = generate_visual(payload.visual_type, _topic_to_dict(topic))
    title = vis_data.get("title") or f"{payload.visual_type.replace('_', ' ').title()}: {topic.title}"

    vis = models.GeneratedVisual(
        subject_id=topic.subject_id,
        topic_id=topic.id,
        visual_type=payload.visual_type,
        title=title[:300],
        payload=vis_data,
        source_refs=topic.source_refs or [],
        is_saved=True,
    )
    db.add(vis)
    topic.is_studied = True
    topic.study_count = (topic.study_count or 0) + 1
    db.add(
        models.RevisionRecord(
            subject_id=topic.subject_id,
            topic_id=topic.id,
            activity_type="visual_study",
            result=payload.visual_type,
            detail=f"Generated {payload.visual_type} for {topic.title}",
        )
    )
    db.commit()
    db.refresh(vis)
    act_type = "mindmap_explored" if payload.visual_type == "mindmap" else "visual_study"
    reward = record_meaningful_activity(
        db=db,
        user_id=current_user.id,
        activity_type=act_type,
        reference_id=f"{topic.id}:{payload.visual_type}",
        detail=f"Explored {payload.visual_type.replace('_', ' ')} for {topic.title}",
    )
    return {
        "id": vis.id,
        "subject_id": vis.subject_id,
        "topic_id": vis.topic_id,
        "visual_type": vis.visual_type,
        "title": vis.title,
        "payload": vis.payload,
        "source_refs": vis.source_refs or [],
        "is_saved": True,
        "cached": False,
        "reward": reward,
    }


@router.post("/visuals/save")
def save_visual_endpoint(
    payload: schemas.VisualSaveRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    subj = _get_owned_subject(db, payload.subject_id, current_user.id)
    topic_id = None
    if payload.topic_id:
        t = _get_owned_topic(db, payload.topic_id, current_user.id)
        topic_id = t.id
    vis = models.GeneratedVisual(
        subject_id=subj.id,
        topic_id=topic_id,
        visual_type=payload.visual_type,
        title=payload.title[:300],
        payload=payload.payload,
        source_refs=payload.source_refs,
        is_saved=True,
    )
    db.add(vis)
    db.commit()
    db.refresh(vis)
    return {"saved": True, "id": vis.id, "title": vis.title}


@router.delete("/visuals/{visual_id}")
def delete_visual(
    visual_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    vis = (
        db.query(models.GeneratedVisual)
        .join(models.Subject, models.GeneratedVisual.subject_id == models.Subject.id)
        .filter(models.GeneratedVisual.id == visual_id, models.Subject.user_id == current_user.id)
        .first()
    )
    if not vis:
        raise HTTPException(status_code=404, detail="Visual not found.")
    db.delete(vis)
    db.commit()
    return {"deleted": True, "visual_id": visual_id}


# ---------------------------------------------------------------------------
# Protected AI Learning Assistant (Chatbot)
# ---------------------------------------------------------------------------

@router.get("/chat/conversations")
def list_conversations(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    convs = (
        db.query(models.ChatConversation)
        .filter(models.ChatConversation.user_id == current_user.id)
        .order_by(models.ChatConversation.updated_at.desc())
        .all()
    )
    return [
        {
            "id": c.id,
            "subject_id": c.subject_id,
            "title": c.title,
            "response_mode": c.response_mode,
            "messages_count": len(c.messages),
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        }
        for c in convs
    ]


@router.post("/chat/conversations")
def create_conversation(
    payload: schemas.ChatCreateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if payload.subject_id is not None:
        _get_owned_subject(db, payload.subject_id, current_user.id)
    conv = models.ChatConversation(
        user_id=current_user.id,
        subject_id=payload.subject_id,
        title=payload.title.strip() or "New Study Chat",
        response_mode=payload.response_mode or "simple",
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return {
        "id": conv.id,
        "subject_id": conv.subject_id,
        "title": conv.title,
        "response_mode": conv.response_mode,
        "messages": [],
    }


@router.delete("/chat/conversations/{conv_id}")
def delete_conversation(
    conv_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    conv = (
        db.query(models.ChatConversation)
        .filter(models.ChatConversation.id == conv_id, models.ChatConversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"deleted": True, "id": conv_id}


@router.get("/chat/conversations/{conv_id}/messages")
def get_conversation_messages(
    conv_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    conv = (
        db.query(models.ChatConversation)
        .filter(models.ChatConversation.id == conv_id, models.ChatConversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "response_mode": m.response_mode,
            "sources": m.sources or [],
            "visual_payload": m.visual_payload,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in sorted(conv.messages, key=lambda x: x.id)
    ]


@router.post("/chat/conversations/{conv_id}/messages")
def send_chat_message(
    conv_id: int,
    payload: schemas.ChatSendRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    conv = (
        db.query(models.ChatConversation)
        .filter(models.ChatConversation.id == conv_id, models.ChatConversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    if payload.subject_id is not None:
        _get_owned_subject(db, payload.subject_id, current_user.id)

    history = [{"role": m.role, "content": m.content} for m in sorted(conv.messages, key=lambda x: x.id)[-8:]]

    user_msg = models.ChatMessage(
        conversation_id=conv.id,
        role="user",
        content=payload.message.strip(),
        response_mode=payload.response_mode or conv.response_mode,
    )
    db.add(user_msg)
    if conv.title == "New Study Chat":
        conv.title = payload.message.strip()[:60]
    conv.updated_at = datetime.now(timezone.utc)
    if payload.subject_id is not None:
        conv.subject_id = payload.subject_id
    db.commit()

    reply = answer_student_question(
        db=db,
        question=payload.message.strip(),
        user_id=current_user.id,
        subject_id=payload.subject_id if payload.subject_id is not None else conv.subject_id,
        response_mode=payload.response_mode or conv.response_mode,
        history=history,
    )

    ai_msg = models.ChatMessage(
        conversation_id=conv.id,
        role="assistant",
        content=reply["content"],
        response_mode=reply["response_mode"],
        sources=reply["sources"],
        visual_payload=reply["visual_payload"],
    )
    db.add(ai_msg)
    db.add(
        models.RevisionRecord(
            subject_id=conv.subject_id,
            activity_type="chat",
            result=reply["response_mode"],
            detail=f"Asked: {payload.message.strip()[:90]}",
        )
    )
    db.commit()
    db.refresh(ai_msg)

    return {
        "user_message": {
            "id": user_msg.id,
            "role": "user",
            "content": user_msg.content,
            "response_mode": user_msg.response_mode,
        },
        "assistant_message": {
            "id": ai_msg.id,
            "role": "assistant",
            "content": ai_msg.content,
            "response_mode": ai_msg.response_mode,
            "sources": ai_msg.sources or [],
            "visual_payload": ai_msg.visual_payload,
            "created_at": ai_msg.created_at.isoformat() if ai_msg.created_at else None,
        },
    }


# ---------------------------------------------------------------------------
# Protected Revision Room (Flashcards, Active Recall, Quizzes)
# ---------------------------------------------------------------------------

@router.get("/revision/flashcards")
def list_flashcards(
    subject_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    owned_ids = _owned_subject_ids(db, current_user.id)
    if not owned_ids:
        return []
    q = db.query(models.Flashcard).filter(models.Flashcard.subject_id.in_(owned_ids))
    if subject_id is not None:
        if subject_id not in owned_ids:
            return []
        q = q.filter(models.Flashcard.subject_id == subject_id)
    cards = q.order_by(models.Flashcard.id.desc()).all()
    return [
        {
            "id": c.id,
            "subject_id": c.subject_id,
            "topic_id": c.topic_id,
            "question": c.question,
            "answer": c.answer,
            "source_ref": c.source_ref,
            "status": c.status,
            "review_count": c.review_count,
        }
        for c in cards
    ]


@router.post("/revision/flashcards/generate")
def generate_flashcards(
    payload: schemas.FlashcardCreateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    subj = _get_owned_subject(db, payload.subject_id, current_user.id)
    q = db.query(models.Topic).filter(models.Topic.subject_id == subj.id)
    if payload.topic_id:
        q = q.filter(models.Topic.id == payload.topic_id)
    topics = q.all()
    if not topics:
        raise HTTPException(status_code=404, detail="No topics available for this subject. Upload notes first.")

    generated = generate_flashcards_from_topics(topics, count=payload.count)
    saved = []
    for item in generated:
        fc = models.Flashcard(
            subject_id=subj.id,
            topic_id=item["topic_id"],
            question=item["question"],
            answer=item["answer"],
            source_ref=item["source_ref"],
            status="new",
        )
        db.add(fc)
        db.flush()
        saved.append(
            {
                "id": fc.id,
                "subject_id": fc.subject_id,
                "topic_id": fc.topic_id,
                "question": fc.question,
                "answer": fc.answer,
                "source_ref": fc.source_ref,
                "status": fc.status,
                "review_count": 0,
            }
        )
    db.commit()
    return {"generated": len(saved), "flashcards": saved}


@router.post("/revision/flashcards/{card_id}/review")
def review_flashcard(
    card_id: int,
    payload: schemas.FlashcardReviewRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    fc = (
        db.query(models.Flashcard)
        .join(models.Subject, models.Flashcard.subject_id == models.Subject.id)
        .filter(models.Flashcard.id == card_id, models.Subject.user_id == current_user.id)
        .first()
    )
    if not fc:
        raise HTTPException(status_code=404, detail="Flashcard not found.")
    if payload.status not in {"know", "review"}:
        raise HTTPException(status_code=400, detail="Status must be 'know' or 'review'.")
    fc.status = payload.status
    fc.review_count = (fc.review_count or 0) + 1
    fc.last_reviewed_at = datetime.now(timezone.utc)
    db.add(
        models.RevisionRecord(
            subject_id=fc.subject_id,
            topic_id=fc.topic_id,
            activity_type="flashcard",
            result=payload.status,
            detail=f"Reviewed flashcard: {fc.question[:80]}",
        )
    )
    db.commit()
    reward = record_meaningful_activity(
        db=db,
        user_id=current_user.id,
        activity_type="flashcard_review",
        reference_id=f"fc:{fc.id}",
        detail=f"Reviewed flashcard: {fc.question[:60]}",
    )
    return {"id": fc.id, "status": fc.status, "review_count": fc.review_count, "reward": reward}


@router.delete("/revision/flashcards/{card_id}")
def delete_flashcard(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    fc = (
        db.query(models.Flashcard)
        .join(models.Subject, models.Flashcard.subject_id == models.Subject.id)
        .filter(models.Flashcard.id == card_id, models.Subject.user_id == current_user.id)
        .first()
    )
    if not fc:
        raise HTTPException(status_code=404, detail="Flashcard not found.")
    db.delete(fc)
    db.commit()
    return {"deleted": True}


@router.get("/revision/quiz/questions")
def list_quiz_questions(
    subject_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    owned_ids = _owned_subject_ids(db, current_user.id)
    if not owned_ids:
        return []
    q = db.query(models.QuizQuestion).filter(models.QuizQuestion.subject_id.in_(owned_ids))
    if subject_id is not None:
        if subject_id not in owned_ids:
            return []
        q = q.filter(models.QuizQuestion.subject_id == subject_id)
    qs = q.order_by(models.QuizQuestion.id.desc()).limit(25).all()
    return [
        {
            "id": x.id,
            "subject_id": x.subject_id,
            "topic_id": x.topic_id,
            "question_type": x.question_type,
            "question_text": x.question_text,
            "options": x.options or [],
            "source_ref": x.source_ref,
        }
        for x in qs
    ]


@router.post("/revision/quiz/generate")
def generate_quiz(
    payload: schemas.QuizGenerateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    subj = _get_owned_subject(db, payload.subject_id, current_user.id)
    q = db.query(models.Topic).filter(models.Topic.subject_id == subj.id)
    if payload.topic_id:
        q = q.filter(models.Topic.id == payload.topic_id)
    topics = q.all()
    if not topics:
        raise HTTPException(status_code=404, detail="No topics available for this subject. Upload notes first.")

    items = generate_quiz_questions_from_topics(
        topics, count=payload.count, question_types=payload.question_types
    )
    saved = []
    for item in items:
        qq = models.QuizQuestion(
            subject_id=subj.id,
            topic_id=item["topic_id"],
            question_type=item["question_type"],
            question_text=item["question_text"],
            options=item["options"],
            correct_answer=item["correct_answer"],
            explanation=item["explanation"],
            source_ref=item["source_ref"],
        )
        db.add(qq)
        db.flush()
        saved.append(
            {
                "id": qq.id,
                "subject_id": qq.subject_id,
                "topic_id": qq.topic_id,
                "question_type": qq.question_type,
                "question_text": qq.question_text,
                "options": qq.options or [],
                "source_ref": qq.source_ref,
            }
        )
    db.commit()
    return {"generated": len(saved), "questions": saved}


@router.post("/revision/quiz/submit")
def submit_quiz(
    payload: schemas.QuizSubmitRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if not payload.answers:
        raise HTTPException(status_code=400, detail="No answers submitted.")

    owned_ids = _owned_subject_ids(db, current_user.id)
    if payload.subject_id is not None and payload.subject_id not in owned_ids:
        raise HTTPException(status_code=404, detail="Subject not found.")

    graded = []
    correct_count = 0
    topic_scores: dict[int, list[int]] = {}

    for entry in payload.answers:
        qid = entry.get("question_id")
        stu_ans = str(entry.get("answer", ""))
        qq = (
            db.query(models.QuizQuestion)
            .filter(models.QuizQuestion.id == qid, models.QuizQuestion.subject_id.in_(owned_ids))
            .first()
        )
        if not qq:
            continue
        is_ok, feedback = grade_answer(qq, stu_ans)
        if is_ok:
            correct_count += 1
        if qq.topic_id:
            topic_scores.setdefault(qq.topic_id, []).append(1 if is_ok else 0)
        graded.append(
            {
                "question_id": qq.id,
                "question_text": qq.question_text,
                "question_type": qq.question_type,
                "student_answer": stu_ans,
                "correct_answer": qq.correct_answer,
                "is_correct": is_ok,
                "feedback": feedback,
                "explanation": qq.explanation,
                "source_ref": qq.source_ref,
            }
        )

    total = len(graded)
    score_pct = round((correct_count / total) * 100, 1) if total else 0.0

    attempt = models.QuizAttempt(
        subject_id=payload.subject_id,
        topic_id=payload.topic_id,
        total_questions=total,
        correct_count=correct_count,
        score_percent=score_pct,
        answers_json=graded,
    )
    db.add(attempt)

    for tid, results in topic_scores.items():
        topic = db.query(models.Topic).filter(models.Topic.id == tid).first()
        if topic:
            t_pct = (sum(results) / len(results)) * 100.0
            topic.mastery_score = round((topic.mastery_score * 0.4 + t_pct * 0.6) if topic.mastery_score else t_pct, 1)
            topic.is_studied = True
            topic.study_count = (topic.study_count or 0) + 1

    db.add(
        models.RevisionRecord(
            subject_id=payload.subject_id,
            topic_id=payload.topic_id,
            activity_type="quiz",
            result=f"{score_pct}%",
            detail=f"Scored {correct_count}/{total} ({score_pct}%) on practice quiz",
        )
    )
    db.commit()
    db.refresh(attempt)
    reward = record_meaningful_activity(
        db=db,
        user_id=current_user.id,
        activity_type="quiz_completed",
        reference_id=f"quiz:{attempt.id}",
        detail=f"Completed quiz: {correct_count}/{total} ({score_pct}%)",
        score_percent=score_pct,
    )

    return {
        "attempt_id": attempt.id,
        "total_questions": total,
        "correct_count": correct_count,
        "score_percent": score_pct,
        "results": graded,
        "reward": reward,
    }


@router.get("/revision/active-recall")
def get_active_recall_prompts(
    subject_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    owned_ids = _owned_subject_ids(db, current_user.id)
    if not owned_ids:
        return []
    q = db.query(models.Topic).filter(models.Topic.subject_id.in_(owned_ids))
    if subject_id is not None:
        if subject_id not in owned_ids:
            return []
        q = q.filter(models.Topic.subject_id == subject_id)
    topics = q.all()
    prompts = []
    for t in topics:
        ref = t.source_refs[0] if t.source_refs else ""
        for d in (t.definitions or [])[:3]:
            prompts.append(
                {
                    "topic_id": t.id,
                    "topic_title": t.title,
                    "prompt": f"Define and explain: {d['term']}",
                    "answer": d["definition"],
                    "source_ref": d.get("ref") or ref,
                }
            )
        if not t.definitions and t.summary:
            prompts.append(
                {
                    "topic_id": t.id,
                    "topic_title": t.title,
                    "prompt": f"Recall the key ideas of: {t.title}",
                    "answer": t.summary,
                    "source_ref": ref,
                }
            )
    return prompts[:20]


@router.post("/revision/active-recall/complete")
def complete_active_recall(
    payload: schemas.ActiveRecallCompleteRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    topic = _get_owned_topic(db, payload.topic_id, current_user.id)
    db.add(
        models.RevisionRecord(
            subject_id=topic.subject_id,
            topic_id=topic.id,
            activity_type="active_recall",
            result="completed",
            detail=f"Practised active recall: {payload.prompt[:80] or topic.title}",
        )
    )
    db.commit()
    reward = record_meaningful_activity(
        db=db,
        user_id=current_user.id,
        activity_type="active_recall",
        reference_id=f"ar:{topic.id}:{payload.prompt[:24]}",
        detail=f"Practised active recall for {topic.title}",
    )
    return {"recorded": True, "reward": reward}


# ---------------------------------------------------------------------------
# Module 10: Personalized Profile, Daily Streaks & Gamification
# ---------------------------------------------------------------------------

@router.get("/profile")
def get_profile(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return get_profile_summary(db, current_user)


@router.get("/gamification/summary")
def get_gamification_summary(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    data = get_profile_summary(db, current_user)
    return {
        "profile": data["profile"],
        "streak": data["streak"],
        "badges_earned": data["stats"]["badges_earned"],
        "badges_total": data["stats"]["badges_total"],
    }


@router.put("/profile")
def update_profile(
    payload: schemas.ProfileUpdateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    profile, streak = ensure_profile_and_streak(db, current_user.id)
    best_streak = max(streak.current_streak or 0, streak.longest_streak or 0)

    if payload.name is not None and payload.name.strip():
        current_user.name = payload.name.strip()[:120]
    if payload.bio is not None:
        profile.bio = payload.bio.strip()[:300]
    if payload.avatar_emoji is not None:
        profile.avatar_emoji = payload.avatar_emoji.strip()[:16] or "🎓"
    if payload.avatar_bg is not None:
        profile.avatar_bg = payload.avatar_bg.strip()[:120]
    if payload.clear_avatar_photo:
        profile.avatar_url = None
    if payload.timezone is not None and payload.timezone.strip():
        profile.timezone = payload.timezone.strip()[:64]

    if payload.selected_title_id is not None:
        title = db.query(models.LearningTitle).filter(models.LearningTitle.id == payload.selected_title_id).first()
        if not title:
            raise HTTPException(status_code=404, detail="Learning title not found.")
        if best_streak < title.min_streak_days:
            raise HTTPException(
                status_code=403,
                detail=f"Reach a {title.min_streak_days}-day streak to unlock '{title.name}'.",
            )
        profile.selected_title_id = title.id

    if payload.selected_theme is not None:
        th = next((x for x in THEME_CATALOG if x["id"] == payload.selected_theme), None)
        if not th:
            raise HTTPException(status_code=400, detail="Unknown cosmetic theme.")
        if not _theme_unlocked(th, profile.current_level or 1, best_streak):
            raise HTTPException(
                status_code=403,
                detail=f"Theme '{th['name']}' is locked ({th['unlock_hint']}).",
            )
        profile.selected_theme = th["id"]

    db.commit()
    return get_profile_summary(db, current_user)


@router.post("/profile/avatar")
async def upload_profile_avatar(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(status_code=400, detail="Avatar must be PNG, JPG, JPEG, or WEBP.")
    content = await file.read()
    if len(content) == 0 or len(content) > 3 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Avatar image must be between 1 byte and 3 MB.")

    dest = (AVATAR_DIR / f"user_{current_user.id}{ext}").resolve()
    if AVATAR_DIR.resolve() not in dest.parents:
        raise HTTPException(status_code=400, detail="Invalid file path.")
    # Remove any previous avatar file for this user
    for old in AVATAR_DIR.glob(f"user_{current_user.id}.*"):
        old.unlink(missing_ok=True)
    dest.write_bytes(content)

    profile, _ = ensure_profile_and_streak(db, current_user.id)
    profile.avatar_url = f"/api/profile/avatar/{current_user.id}?v={int(datetime.now(timezone.utc).timestamp())}"
    db.commit()
    return {"avatar_url": profile.avatar_url}


@router.get("/profile/avatar/{user_id}")
def serve_profile_avatar(user_id: int):
    matches = list(AVATAR_DIR.glob(f"user_{user_id}.*"))
    if not matches:
        raise HTTPException(status_code=404, detail="Avatar not found.")
    return FileResponse(matches[0])


# ---------------------------------------------------------------------------
# Protected Optional Lecture Accessibility & Slide Synchronization
# ---------------------------------------------------------------------------

@router.post("/lecture/sync")
def sync_lecture_with_document(
    payload: schemas.SyncLectureRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    media = _get_owned_material(db, payload.media_material_id, current_user.id)
    doc = _get_owned_material(db, payload.document_material_id, current_user.id)
    if media.file_type not in {"audio", "video"}:
        raise HTTPException(status_code=400, detail="First material must be an audio or video recording.")
    if doc.file_type not in {"pdf", "ppt", "pptx"}:
        raise HTTPException(status_code=400, detail="Second material must be a PDF or PPTX document.")
    if not media.transcript_segments:
        raise HTTPException(status_code=400, detail="Recording has no transcript yet. Wait for transcription to finish.")

    mappings = match_transcript_to_document(db, media.id, doc.id)
    return {
        "media_material_id": media.id,
        "document_material_id": doc.id,
        "mappings_count": len(mappings),
        "mappings": mappings,
    }


@router.get("/lecture/mappings/{media_id}/{doc_id}")
def get_lecture_mappings(
    media_id: int,
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    _get_owned_material(db, media_id, current_user.id)
    _get_owned_material(db, doc_id, current_user.id)
    rows = (
        db.query(models.SlideMapping)
        .filter(
            models.SlideMapping.media_material_id == media_id,
            models.SlideMapping.document_material_id == doc_id,
        )
        .all()
    )
    segs = {
        s.id: s
        for s in db.query(models.LectureTranscript)
        .filter(models.LectureTranscript.material_id == media_id)
        .all()
    }
    return [
        {
            "segment_id": r.segment_id,
            "start_time": segs[r.segment_id].start_time if r.segment_id in segs else 0.0,
            "end_time": segs[r.segment_id].end_time if r.segment_id in segs else 0.0,
            "transcript_text": segs[r.segment_id].text if r.segment_id in segs else "",
            "page_number": r.page_number,
            "unit_type": r.unit_type,
            "similarity_score": r.similarity_score,
            "confidence_label": r.confidence_label,
            "matched_snippet": r.matched_snippet,
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# AI Audio & Video Learning Studio (Topic-Specific Narrated Lessons)
# ---------------------------------------------------------------------------

@router.get("/lessons/{topic_id}/status")
def get_lesson_status(
    topic_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    t = _get_owned_topic(db, topic_id, current_user.id)
    audio_file = LESSONS_AUDIO_DIR / f"topic_{t.id}.wav"
    video_file = LESSONS_VIDEO_DIR / f"topic_{t.id}.mp4"
    script = build_teaching_script(_topic_to_dict(t))
    return {
        "topic_id": t.id,
        "title": t.title,
        "module_name": t.course_module.display_name if getattr(t, "course_module", None) else "",
        "script_text": script["script_text"],
        "slides_count": len(script["slides"]),
        "audio_ready": audio_file.exists() and audio_file.stat().st_size > 0,
        "audio_url": f"/api/lessons/audio/{t.id}/file" if audio_file.exists() else None,
        "video_ready": video_file.exists() and video_file.stat().st_size > 0,
        "video_url": f"/api/lessons/video/{t.id}/file" if video_file.exists() else None,
    }


@router.post("/lessons/audio/{topic_id}/generate")
def create_audio_lesson(
    topic_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    t = _get_owned_topic(db, topic_id, current_user.id)
    try:
        res = generate_audio_lesson(t.id, _topic_to_dict(t))
    except ImportError as exc:
        raise HTTPException(status_code=503, detail=f"Missing TTS dependency: {exc}. Install with: pip install pyttsx3")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Audio lesson generation failed: {exc}")

    record_meaningful_activity(
        db=db,
        user_id=current_user.id,
        activity_type="learning_session",
        reference_id=f"audio_lesson:{t.id}",
        detail=f"Generated audio lesson for {t.title}",
    )
    return res


@router.get("/lessons/audio/{topic_id}/file")
def stream_audio_lesson(
    topic_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    _get_owned_topic(db, topic_id, current_user.id)
    audio_file = LESSONS_AUDIO_DIR / f"topic_{topic_id}.wav"
    if not audio_file.exists():
        raise HTTPException(status_code=404, detail="Audio lesson not generated yet.")
    return FileResponse(audio_file, media_type="audio/wav", filename=f"lesson_topic_{topic_id}.wav")


@router.post("/lessons/video/{topic_id}/generate")
def create_video_lesson(
    topic_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    t = _get_owned_topic(db, topic_id, current_user.id)
    try:
        res = generate_video_lesson(t.id, _topic_to_dict(t))
    except ImportError as exc:
        raise HTTPException(status_code=503, detail=f"Missing video dependency: {exc}. Install pyttsx3, av, and Pillow.")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Video lesson generation failed: {exc}")

    record_meaningful_activity(
        db=db,
        user_id=current_user.id,
        activity_type="learning_session",
        reference_id=f"video_lesson:{t.id}",
        detail=f"Generated video lesson for {t.title}",
    )
    return res


@router.get("/lessons/video/{topic_id}/file")
def stream_video_lesson(
    topic_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    _get_owned_topic(db, topic_id, current_user.id)
    video_file = LESSONS_VIDEO_DIR / f"topic_{topic_id}.mp4"
    if not video_file.exists():
        raise HTTPException(status_code=404, detail="Video lesson not generated yet.")
    return FileResponse(video_file, media_type="video/mp4", filename=f"lesson_topic_{topic_id}.mp4")
