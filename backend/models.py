"""Relational SQLAlchemy models for Smart Lecture Accessibility Assistant."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from backend.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False, default="Student")
    email = Column(String(200), unique=True, index=True, nullable=False)
    password_hash = Column(String(256), nullable=False)
    preferred_mode = Column(String(32), default="simple")  # simple | detailed | exam
    dark_mode = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    subjects = relationship("Subject", back_populates="user", cascade="all, delete-orphan")
    conversations = relationship("ChatConversation", back_populates="user", cascade="all, delete-orphan")
    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    reset_tokens = relationship("PasswordResetToken", back_populates="user", cascade="all, delete-orphan")
    profile = relationship("StudentProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    streak = relationship("DailyStreak", back_populates="user", uselist=False, cascade="all, delete-orphan")


class UserSession(Base):
    __tablename__ = "user_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, index=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    expires_at = Column(DateTime(timezone=True), nullable=False)

    user = relationship("User", back_populates="sessions")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, index=True, nullable=False)
    used = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    expires_at = Column(DateTime(timezone=True), nullable=False)

    user = relationship("User", back_populates="reset_tokens")


# ---------------------------------------------------------------------------
# Module 10: Personalized Profile, Daily Streaks & Gamification
# ---------------------------------------------------------------------------

class LearningTitle(Base):
    __tablename__ = "learning_titles"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    min_streak_days = Column(Integer, nullable=False, default=1)
    icon = Column(String(32), default="🌟")
    color = Column(String(32), default="#6D28D9")
    description = Column(String(300), default="")


class AchievementDefinition(Base):
    __tablename__ = "achievement_definitions"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    description = Column(String(300), default="")
    icon = Column(String(32), default="🏅")
    color = Column(String(32), default="#7C3AED")
    xp_reward = Column(Integer, default=50)
    category = Column(String(48), default="milestone")  # milestone | streak | quiz | revision


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    avatar_emoji = Column(String(16), default="🎓")
    avatar_bg = Column(String(64), default="linear-gradient(135deg, #6D28D9, #EC4899)")
    avatar_url = Column(String(500), nullable=True)
    bio = Column(String(300), default="")
    selected_title_id = Column(Integer, ForeignKey("learning_titles.id", ondelete="SET NULL"), nullable=True)
    selected_theme = Column(String(48), default="lavender")  # lavender | midnight | ocean | sunset | emerald
    timezone = Column(String(64), default="UTC")
    current_level = Column(Integer, default=1)
    total_xp = Column(Integer, default=0)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="profile")
    selected_title = relationship("LearningTitle")


class LearningActivityRecord(Base):
    __tablename__ = "learning_activity_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    activity_type = Column(String(48), nullable=False, index=True)
    reference_id = Column(String(120), default="")
    local_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD in student's local timezone
    detail = Column(String(400), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class DailyStreak(Base):
    __tablename__ = "daily_streaks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    current_streak = Column(Integer, default=0)
    longest_streak = Column(Integer, default=0)
    last_active_date = Column(String(10), nullable=True)  # YYYY-MM-DD
    total_active_days = Column(Integer, default=0)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="streak")


class XPTransaction(Base):
    __tablename__ = "xp_transactions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    activity_type = Column(String(48), nullable=False)
    xp_amount = Column(Integer, nullable=False)
    dedup_key = Column(String(180), nullable=False, index=True)
    reason = Column(String(300), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class StudentAchievement(Base):
    __tablename__ = "student_achievements"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    achievement_id = Column(Integer, ForeignKey("achievement_definitions.id", ondelete="CASCADE"), nullable=False, index=True)
    earned_at = Column(DateTime(timezone=True), default=utcnow)

    achievement = relationship("AchievementDefinition")


class Subject(Base):
    __tablename__ = "subjects"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False, index=True)
    module_name = Column(String(200), default="")
    description = Column(Text, default="")
    color = Column(String(32), default="#6D28D9")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="subjects")
    materials = relationship("Material", back_populates="subject", cascade="all, delete-orphan")
    topics = relationship("Topic", back_populates="subject", cascade="all, delete-orphan")
    modules = relationship("CourseModule", back_populates="subject", cascade="all, delete-orphan")
    visuals = relationship("GeneratedVisual", back_populates="subject", cascade="all, delete-orphan")
    flashcards = relationship("Flashcard", back_populates="subject", cascade="all, delete-orphan")
    quiz_questions = relationship("QuizQuestion", back_populates="subject", cascade="all, delete-orphan")


class Material(Base):
    __tablename__ = "materials"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)
    file_type = Column(String(32), nullable=False)  # pdf | ppt | pptx | audio | video
    input_mode = Column(String(32), nullable=False, default="notes_only")  # notes_only | audio | video
    file_size_bytes = Column(Integer, default=0)
    page_count = Column(Integer, default=0)
    duration_seconds = Column(Float, nullable=True)
    status = Column(String(32), default="uploaded")  # uploaded | processing | completed | error
    progress_percent = Column(Integer, default=0)
    status_message = Column(String(500), default="Waiting to process")
    error_message = Column(Text, nullable=True)
    ocr_used = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    processed_at = Column(DateTime(timezone=True), nullable=True)

    subject = relationship("Subject", back_populates="materials")
    contents = relationship("DocumentContent", back_populates="material", cascade="all, delete-orphan")
    transcript_segments = relationship("LectureTranscript", back_populates="material", cascade="all, delete-orphan")
    slide_mappings = relationship("SlideMapping", back_populates="media_material", foreign_keys="SlideMapping.media_material_id", cascade="all, delete-orphan")


class DocumentContent(Base):
    __tablename__ = "document_contents"

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False, default=1)  # Page for PDF, Slide for PPT
    unit_type = Column(String(32), default="page")  # page | slide
    title = Column(String(300), default="")
    text = Column(Text, nullable=False, default="")
    used_ocr = Column(Boolean, default=False)
    word_count = Column(Integer, default=0)
    metadata_json = Column(JSON, default=dict)

    material = relationship("Material", back_populates="contents")


class CourseModule(Base):
    __tablename__ = "course_modules"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=True, index=True)
    module_number = Column(Integer, nullable=False, default=1)
    title = Column(String(300), nullable=False)
    display_name = Column(String(350), nullable=False)
    order_index = Column(Integer, nullable=False, default=0)
    page_start = Column(Integer, nullable=True)
    page_end = Column(Integer, nullable=True)
    confidence = Column(String(24), default="high")  # high | estimated | uncertain
    is_complete = Column(Boolean, default=True)
    warning_message = Column(String(500), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    subject = relationship("Subject", back_populates="modules")
    topics = relationship("Topic", back_populates="course_module", order_by="Topic.order_index")


class Topic(Base):
    __tablename__ = "topics"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="SET NULL"), nullable=True, index=True)
    module_id = Column(Integer, ForeignKey("course_modules.id", ondelete="SET NULL"), nullable=True, index=True)
    order_index = Column(Integer, nullable=False, default=0)
    page_start = Column(Integer, nullable=True)
    page_end = Column(Integer, nullable=True)
    title = Column(String(300), nullable=False)
    summary = Column(Text, default="")
    keywords = Column(JSON, default=list)
    definitions = Column(JSON, default=list)  # [{term, definition, ref}]
    formulas = Column(JSON, default=list)     # [{formula, variables, when_to_use, example, ref}]
    subtopics = Column(JSON, default=list)    # [{title, points, ref}]
    processes = Column(JSON, default=list)    # [{title, steps, ref}]
    comparisons = Column(JSON, default=list)  # [{title, left, right, rows, ref}]
    source_refs = Column(JSON, default=list)  # ["file.pdf p.2", ...]
    study_count = Column(Integer, default=0)
    mastery_score = Column(Float, default=0.0)
    is_studied = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    subject = relationship("Subject", back_populates="topics")
    course_module = relationship("CourseModule", back_populates="topics")
    visuals = relationship("GeneratedVisual", back_populates="topic", cascade="all, delete-orphan")
    notes = relationship("GeneratedNote", back_populates="topic", cascade="all, delete-orphan")
    summaries = relationship("GeneratedSummary", back_populates="topic", cascade="all, delete-orphan")
    flashcards = relationship("Flashcard", back_populates="topic", cascade="all, delete-orphan")
    quiz_questions = relationship("QuizQuestion", back_populates="topic", cascade="all, delete-orphan")


class GeneratedVisual(Base):
    __tablename__ = "generated_visuals"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="CASCADE"), nullable=True, index=True)
    visual_type = Column(String(48), nullable=False)  # mindmap | flowchart | concept_diagram | comparison | formula_sheet | memory_aids | revision_sheet
    title = Column(String(300), nullable=False)
    payload = Column(JSON, default=dict)  # structured JSON / mermaid code / table data
    source_refs = Column(JSON, default=list)
    is_saved = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    subject = relationship("Subject", back_populates="visuals")
    topic = relationship("Topic", back_populates="visuals")


class GeneratedSummary(Base):
    __tablename__ = "generated_summaries"

    id = Column(Integer, primary_key=True, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False, index=True)
    mode = Column(String(32), default="simple")  # simple | detailed | exam | quick
    content = Column(Text, nullable=False)
    source_refs = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    topic = relationship("Topic", back_populates="summaries")


class GeneratedNote(Base):
    __tablename__ = "generated_notes"

    id = Column(Integer, primary_key=True, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False, index=True)
    note_type = Column(String(48), default="revision")  # revision | exam_short | exam_long | mnemonics
    title = Column(String(300), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    topic = relationship("Topic", back_populates="notes")


class ChatConversation(Base):
    __tablename__ = "chat_conversations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(255), default="New Study Chat")
    response_mode = Column(String(48), default="simple")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="conversations")
    messages = relationship("ChatMessage", back_populates="conversation", cascade="all, delete-orphan")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(16), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    response_mode = Column(String(48), default="simple")
    sources = Column(JSON, default=list)       # [{filename, page, unit_type, snippet, score, timestamp}]
    visual_payload = Column(JSON, nullable=True)  # optional embedded visual for Studio integration
    created_at = Column(DateTime(timezone=True), default=utcnow)

    conversation = relationship("ChatConversation", back_populates="messages")


class Flashcard(Base):
    __tablename__ = "flashcards"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    source_ref = Column(String(255), default="")
    status = Column(String(32), default="new")  # new | know | review
    review_count = Column(Integer, default=0)
    last_reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    subject = relationship("Subject", back_populates="flashcards")
    topic = relationship("Topic", back_populates="flashcards")


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    question_type = Column(String(32), default="mcq")  # mcq | short | concept | application
    question_text = Column(Text, nullable=False)
    options = Column(JSON, default=list)  # for MCQ
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text, default="")
    source_ref = Column(String(255), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    subject = relationship("Subject", back_populates="quiz_questions")
    topic = relationship("Topic", back_populates="quiz_questions")


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    total_questions = Column(Integer, default=0)
    correct_count = Column(Integer, default=0)
    score_percent = Column(Float, default=0.0)
    answers_json = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class RevisionRecord(Base):
    __tablename__ = "revision_records"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    activity_type = Column(String(48), nullable=False)  # active_recall | flashcard | quiz | visual_study | chat | upload | mode_view
    result = Column(String(64), default="completed")
    detail = Column(String(500), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class LearningProgress(Base):
    __tablename__ = "learning_progress"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="CASCADE"), nullable=True, index=True)
    sessions_completed = Column(Integer, default=0)
    time_spent_minutes = Column(Float, default=0.0)
    last_score = Column(Float, nullable=True)
    needs_revision = Column(Boolean, default=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class LectureTranscript(Base):
    __tablename__ = "lecture_transcripts"

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True)
    segment_index = Column(Integer, nullable=False, default=0)
    start_time = Column(Float, nullable=False, default=0.0)
    end_time = Column(Float, nullable=False, default=0.0)
    text = Column(Text, nullable=False)

    material = relationship("Material", back_populates="transcript_segments")


class SlideMapping(Base):
    __tablename__ = "slide_mappings"

    id = Column(Integer, primary_key=True, index=True)
    media_material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True)
    document_material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True)
    segment_id = Column(Integer, ForeignKey("lecture_transcripts.id", ondelete="CASCADE"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False)
    unit_type = Column(String(32), default="page")
    similarity_score = Column(Float, default=0.0)
    confidence_label = Column(String(32), default="estimated")  # strong | moderate | estimated
    matched_snippet = Column(Text, default="")

    media_material = relationship("Material", back_populates="slide_mappings", foreign_keys=[media_material_id])
