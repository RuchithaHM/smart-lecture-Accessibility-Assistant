"""Pydantic schemas for request/response validation."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class SubjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    module_name: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=2000)
    color: str = Field(default="#6D28D9", max_length=32)


class SubjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    module_name: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = None
    color: Optional[str] = None


class VisualGenerateRequest(BaseModel):
    subject_id: int
    topic_id: Optional[int] = None
    visual_type: str = Field(..., description="mindmap | flowchart | concept_diagram | comparison | formula_sheet | memory_aids | revision_sheet")
    regenerate: bool = False


class VisualSaveRequest(BaseModel):
    subject_id: int
    topic_id: Optional[int] = None
    visual_type: str
    title: str
    payload: dict[str, Any]
    source_refs: list[str] = Field(default_factory=list)


class UnderstandingModeRequest(BaseModel):
    topic_id: int
    mode: str = Field(default="simple", description="simple | detailed | exam | quick")
    answer_length: str = Field(default="medium", description="short | medium | long")


class ChatCreateRequest(BaseModel):
    subject_id: Optional[int] = None
    title: str = Field(default="New Study Chat", max_length=255)
    response_mode: str = Field(default="simple")


class ChatSendRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    response_mode: str = Field(default="simple")
    subject_id: Optional[int] = None


class FlashcardCreateRequest(BaseModel):
    subject_id: int
    topic_id: Optional[int] = None
    count: int = Field(default=8, ge=1, le=30)


class FlashcardReviewRequest(BaseModel):
    status: str = Field(..., description="know | review")


class QuizGenerateRequest(BaseModel):
    subject_id: int
    topic_id: Optional[int] = None
    count: int = Field(default=5, ge=1, le=20)
    question_types: list[str] = Field(default_factory=lambda: ["mcq", "short", "concept", "application"])


class QuizSubmitRequest(BaseModel):
    subject_id: Optional[int] = None
    topic_id: Optional[int] = None
    answers: list[dict[str, Any]]  # [{question_id, answer}]


class SettingsUpdateRequest(BaseModel):
    name: Optional[str] = None
    preferred_mode: Optional[str] = None
    dark_mode: Optional[bool] = None
    ollama_url: Optional[str] = None
    ollama_model: Optional[str] = None


class SyncLectureRequest(BaseModel):
    media_material_id: int
    document_material_id: int


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=200)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=200)
    password: str = Field(..., min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=200)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    bio: Optional[str] = Field(default=None, max_length=300)
    avatar_emoji: Optional[str] = Field(default=None, max_length=16)
    avatar_bg: Optional[str] = Field(default=None, max_length=120)
    selected_title_id: Optional[int] = None
    selected_theme: Optional[str] = Field(default=None, max_length=48)
    timezone: Optional[str] = Field(default=None, max_length=64)
    clear_avatar_photo: Optional[bool] = False


class ActiveRecallCompleteRequest(BaseModel):
    topic_id: int
    prompt: str = Field(default="", max_length=300)
