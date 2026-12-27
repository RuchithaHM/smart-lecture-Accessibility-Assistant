"""Application configuration, directory management, and runtime capability checks."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("SLAA_DATA_DIR", BASE_DIR / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
DOCS_DIR = UPLOAD_DIR / "documents"
AUDIO_DIR = UPLOAD_DIR / "audio"
VIDEO_DIR = UPLOAD_DIR / "video"
EXPORT_DIR = DATA_DIR / "exports"
INDEX_DIR = DATA_DIR / "vector_index"
AVATAR_DIR = UPLOAD_DIR / "avatars"
DB_PATH = Path(os.getenv("SLAA_DB_PATH", DATA_DIR / "smart_lecture.db"))
FRONTEND_DIR = BASE_DIR / "frontend"

# Ensure required runtime directories exist
for directory in (DATA_DIR, UPLOAD_DIR, DOCS_DIR, AUDIO_DIR, VIDEO_DIR, EXPORT_DIR, INDEX_DIR, AVATAR_DIR):
    directory.mkdir(parents=True, exist_ok=True)

# Database URL (SQLite by default, persistent across restarts)
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DB_PATH.as_posix()}")

# File upload validation limits
MAX_DOCUMENT_SIZE_MB = int(os.getenv("MAX_DOCUMENT_SIZE_MB", "50"))
MAX_MEDIA_SIZE_MB = int(os.getenv("MAX_MEDIA_SIZE_MB", "250"))

ALLOWED_DOCUMENT_EXTENSIONS = {".pdf", ".ppt", ".pptx"}
ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".wma"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov", ".webm"}
ALLOWED_EXTENSIONS = ALLOWED_DOCUMENT_EXTENSIONS | ALLOWED_AUDIO_EXTENSIONS | ALLOWED_VIDEO_EXTENSIONS

# Optional local LLM settings (Ollama)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")

# Lightweight CPU-friendly model defaults
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "all-MiniLM-L6-v2")
WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "base")

# Security / Auth defaults
SECRET_KEY = os.getenv("SLAA_SECRET_KEY", "local-dev-secret-change-in-production")


def detect_ffmpeg() -> dict:
    """Check if FFmpeg binary is available on PATH."""
    path = shutil.which("ffmpeg")
    return {
        "available": bool(path),
        "path": path,
        "fallback": "PyAV (av)" if _can_import("av") else None,
    }


def detect_tesseract() -> dict:
    """Check if Tesseract OCR binary is installed."""
    path = shutil.which("tesseract")
    common_paths = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    if not path:
        for candidate in common_paths:
            if Path(candidate).exists():
                path = candidate
                break
    return {
        "available": bool(path),
        "path": path,
    }


def _can_import(module_name: str) -> bool:
    try:
        __import__(module_name)
        return True
    except Exception:
        return False


def get_system_capabilities() -> dict:
    """Return honest live status of all optional AI and media dependencies."""
    ffmpeg = detect_ffmpeg()
    tesseract = detect_tesseract()
    return {
        "pymupdf": _can_import("fitz"),
        "python_pptx": _can_import("pptx"),
        "pytesseract": _can_import("pytesseract"),
        "tesseract_binary": tesseract,
        "ffmpeg_binary": ffmpeg,
        "faster_whisper": _can_import("faster_whisper"),
        "sentence_transformers": _can_import("sentence_transformers"),
        "faiss": _can_import("faiss"),
        "scikit_learn": _can_import("sklearn"),
        "pyav": _can_import("av"),
        "ollama_url": OLLAMA_BASE_URL,
        "ollama_model": OLLAMA_MODEL,
        "whisper_model_size": WHISPER_MODEL_SIZE,
        "embedding_model": EMBEDDING_MODEL_NAME,
    }
