"""Optional audio/video transcription using FFmpeg/PyAV and faster-whisper (lazy CPU loading)."""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path

from backend.config import WHISPER_MODEL_SIZE, detect_ffmpeg

logger = logging.getLogger(__name__)

# Lazy-loaded singleton to avoid repeated model loading
_WHISPER_MODEL = None
_WHISPER_MODEL_NAME = None


def _get_whisper_model(model_size: str | None = None):
    global _WHISPER_MODEL, _WHISPER_MODEL_NAME
    size = model_size or WHISPER_MODEL_SIZE
    if _WHISPER_MODEL is not None and _WHISPER_MODEL_NAME == size:
        return _WHISPER_MODEL

    from faster_whisper import WhisperModel

    logger.info("Loading faster-whisper model '%s' on CPU (int8)...", size)
    _WHISPER_MODEL = WhisperModel(size, device="cpu", compute_type="int8")
    _WHISPER_MODEL_NAME = size
    return _WHISPER_MODEL


def extract_audio_to_wav(media_path: str) -> tuple[str, bool]:
    """Extract mono 16kHz WAV from video/audio using FFmpeg if installed.

    Returns (audio_path, is_temp_file). If FFmpeg is not installed, returns the
    original path so faster-whisper's bundled PyAV decoder handles it directly.
    """
    src = Path(media_path)
    if src.suffix.lower() == ".wav":
        return str(src), False

    ffmpeg = detect_ffmpeg()
    if ffmpeg["available"]:
        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp_path = tmp.name
        tmp.close()
        cmd = [
            ffmpeg["path"],
            "-y",
            "-i",
            str(src),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "16000",
            "-ac",
            "1",
            tmp_path,
        ]
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return tmp_path, True
        except Exception as exc:
            logger.warning("FFmpeg extraction failed (%s); falling back to direct PyAV decode.", exc)
            Path(tmp_path).unlink(missing_ok=True)

    return str(src), False


def transcribe_media(media_path: str, model_size: str | None = None) -> dict:
    """Transcribe an audio or video file into timestamped segments using faster-whisper."""
    path = Path(media_path)
    if not path.exists():
        raise FileNotFoundError(f"Media file not found: {media_path}")

    audio_path, is_temp = extract_audio_to_wav(str(path))
    try:
        model = _get_whisper_model(model_size)
        segments_iter, info = model.transcribe(
            audio_path,
            beam_size=1,
            vad_filter=True,
            word_timestamps=False,
        )
        segments: list[dict] = []
        for idx, seg in enumerate(segments_iter):
            txt = (seg.text or "").strip()
            if not txt:
                continue
            segments.append(
                {
                    "segment_index": idx,
                    "start_time": round(float(seg.start), 2),
                    "end_time": round(float(seg.end), 2),
                    "text": txt,
                }
            )
        return {
            "language": getattr(info, "language", "en"),
            "duration_seconds": round(float(getattr(info, "duration", 0.0) or 0.0), 2),
            "segments": segments,
        }
    finally:
        if is_temp:
            Path(audio_path).unlink(missing_ok=True)


def format_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"
