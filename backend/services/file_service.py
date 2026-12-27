"""Safe file upload validation, storage organization, and deletion."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from backend.config import (
    ALLOWED_AUDIO_EXTENSIONS,
    ALLOWED_DOCUMENT_EXTENSIONS,
    ALLOWED_EXTENSIONS,
    ALLOWED_VIDEO_EXTENSIONS,
    AUDIO_DIR,
    DOCS_DIR,
    MAX_DOCUMENT_SIZE_MB,
    MAX_MEDIA_SIZE_MB,
    VIDEO_DIR,
)


class FileValidationError(ValueError):
    """Raised when an uploaded file fails safety or format validation."""


def sanitize_filename(filename: str) -> str:
    """Remove path traversal characters and sanitize display filename."""
    name = Path(filename or "upload").name
    name = re.sub(r"[^A-Za-z0-9._\-\s()]", "_", name).strip()
    return name[:180] or "upload"


def classify_file(filename: str) -> tuple[str, str]:
    """Return (file_type, input_mode) based on validated extension."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise FileValidationError(
            f"Unsupported file type '{ext}'. Allowed: PDF, PPT, PPTX, MP3, WAV, M4A, OGG, FLAC, MP4, MKV, AVI, MOV, WEBM."
        )
    if ext in ALLOWED_DOCUMENT_EXTENSIONS:
        return ext.lstrip("."), "notes_only"
    if ext in ALLOWED_AUDIO_EXTENSIONS:
        return "audio", "audio"
    if ext in ALLOWED_VIDEO_EXTENSIONS:
        return "video", "video"
    raise FileValidationError(f"Unsupported file extension: {ext}")


def target_directory_for(file_type: str) -> Path:
    if file_type in {"pdf", "ppt", "pptx"}:
        return DOCS_DIR
    if file_type == "audio":
        return AUDIO_DIR
    return VIDEO_DIR


def save_upload_bytes(filename: str, content: bytes) -> dict:
    """Validate and safely persist uploaded file bytes to disk."""
    safe_name = sanitize_filename(filename)
    file_type, input_mode = classify_file(safe_name)
    ext = Path(safe_name).suffix.lower()
    size_bytes = len(content)

    max_mb = MAX_DOCUMENT_SIZE_MB if input_mode == "notes_only" else MAX_MEDIA_SIZE_MB
    if size_bytes == 0:
        raise FileValidationError("Uploaded file is empty.")
    if size_bytes > max_mb * 1024 * 1024:
        raise FileValidationError(f"File exceeds maximum allowed size of {max_mb} MB.")

    target_dir = target_directory_for(file_type)
    target_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}{ext}"
    dest_path = (target_dir / unique_name).resolve()

    # Safety check: ensure resolved path remains inside target_dir
    if target_dir.resolve() not in dest_path.parents:
        raise FileValidationError("Invalid storage destination path.")

    dest_path.write_bytes(content)

    return {
        "original_filename": safe_name,
        "stored_path": str(dest_path),
        "file_type": file_type,
        "input_mode": input_mode,
        "file_size_bytes": size_bytes,
    }


def delete_stored_file(stored_path: str | None) -> bool:
    """Safely delete a stored file from disk if it exists inside our upload directories."""
    if not stored_path:
        return False
    try:
        path = Path(stored_path).resolve()
        allowed_roots = [DOCS_DIR.resolve(), AUDIO_DIR.resolve(), VIDEO_DIR.resolve()]
        if not any(root in path.parents for root in allowed_roots):
            return False
        if path.exists() and path.is_file():
            path.unlink()
            return True
    except Exception:
        return False
    return False
