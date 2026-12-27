"""AI Audio & Video Learning Studio.

Transforms any selected topic into:
1. A clean, student-friendly narrated teaching script (not raw PDF dump).
2. A real narrated WAV Audio Lesson using offline pyttsx3 (Windows SAPI5 / espeak).
3. A real synchronized H.264/AAC MP4 Video Lesson combining high-resolution
   Pillow-rendered educational slides + narrated audio track via PyAV (zero FFmpeg
   binary required on PATH!).

Honesty guarantee: If pyttsx3 or PyAV/Pillow is missing, reports the exact
missing dependency and setup command instead of generating a fake file.
"""

from __future__ import annotations

import logging
import re
import textwrap
from pathlib import Path

from backend.config import AUDIO_DIR, VIDEO_DIR

logger = logging.getLogger(__name__)

LESSONS_AUDIO_DIR = AUDIO_DIR / "lessons"
LESSONS_VIDEO_DIR = VIDEO_DIR / "lessons"
LESSONS_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
LESSONS_VIDEO_DIR.mkdir(parents=True, exist_ok=True)


def _clean(text: str) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip(" •-*▪➢\t")
    s = re.sub(r"\s+page\s+\d+\s*$", "", s, flags=re.I)
    return s.strip()


def build_teaching_script(topic_data: dict) -> dict:
    """Create a structured, student-friendly slide-by-slide teaching script."""
    title = _clean(topic_data.get("title") or "Topic")
    module_name = _clean(topic_data.get("module_name") or "")
    summary = _clean(topic_data.get("summary") or "")
    subtopics = topic_data.get("subtopics") or []
    defs = topic_data.get("definitions") or []
    formulas = topic_data.get("formulas") or []
    examples = topic_data.get("examples") or []
    keywords = topic_data.get("keywords") or []

    slides: list[dict] = []

    # Slide 1: Title & Overview
    intro_narration = f"Welcome to this lesson on {title}."
    if module_name:
        intro_narration += f" This topic is part of {module_name}."
    if summary:
        intro_narration += f" Here is the big picture: {summary}"
    slides.append({
        "kind": "title",
        "heading": title,
        "subtitle": module_name or "Smart Lecture Accessibility Assistant",
        "bullets": [summary] if summary else [f"Structured visual lesson covering {title}."],
        "narration": intro_narration,
    })

    # Slide 2: Definitions (if present)
    if defs:
        d_bullets = [f"{_clean(d['term'])}: {_clean(d['definition'])}" for d in defs[:4] if d.get("term")]
        if d_bullets:
            slides.append({
                "kind": "definitions",
                "heading": "Key Definitions",
                "subtitle": title,
                "bullets": d_bullets,
                "narration": "Let us understand the important definitions first. " + " ".join(d_bullets),
            })

    # Slides 3..N: Subtopics (one clear visual slide per group of concepts)
    for idx, sub in enumerate(subtopics[:6], 1):
        s_title = _clean(sub.get("title", f"Concept {idx}"))
        pts = [_clean(p) for p in (sub.get("points") or []) if len(_clean(p)) >= 12][:4]
        narration = f"Next, let us look at {s_title}. " + (" ".join(pts) if pts else f"This is a key component of {title}.")
        slides.append({
            "kind": "concept",
            "heading": s_title,
            "subtitle": f"Part {idx} of {min(len(subtopics), 6)} • {title}",
            "bullets": pts or [f"Key concept covered under {title}."],
            "narration": narration,
        })

    # Optional Formulas slide
    if formulas:
        f_bullets = [f"{_clean(f.get('formula', ''))}" for f in formulas[:4]]
        slides.append({
            "kind": "formula",
            "heading": "Important Formula(s)",
            "subtitle": title,
            "bullets": f_bullets,
            "narration": "Here are the formulas noted in your study material. " + ". ".join(f_bullets),
        })

    # Optional Examples slide
    if examples:
        ex_bullets = [_clean(ex.get("text", "")) for ex in examples[:3]]
        slides.append({
            "kind": "example",
            "heading": "Examples from Your Notes",
            "subtitle": title,
            "bullets": ex_bullets,
            "narration": "To make this concrete, here are examples from your notes. " + " ".join(ex_bullets),
        })

    # Closing Summary Slide
    summary_bullets = []
    if keywords:
        summary_bullets.append("Key terms: " + ", ".join(keywords[:8]))
    summary_bullets.append(f"Total subtopics covered: {len(subtopics)}")
    if topic_data.get("source_refs"):
        summary_bullets.append("Source: " + ", ".join(topic_data["source_refs"][:3]))
    slides.append({
        "kind": "summary",
        "heading": "Quick Recap & Next Steps",
        "subtitle": title,
        "bullets": summary_bullets,
        "narration": f"That wraps up our lesson on {title}. Review the mind map and try a quick quiz in the Revision Room to lock this concept into memory.",
    })

    full_script = "\n\n".join(f"[{s['heading']}]\n{s['narration']}" for s in slides)
    return {"title": title, "module_name": module_name, "slides": slides, "script_text": full_script}


def synthesize_tts_wav(text: str, out_path: Path, rate: int = 165) -> float:
    """Synthesize speech to a WAV file offline.

    Tries pyttsx3 first (with writable comtypes cache), and falls back to
    built-in Windows System.Speech.Synthesis.SpeechSynthesizer if pyttsx3
    encounters a COM cache permission error. Returns duration in seconds.
    """
    import subprocess
    import tempfile
    import soundfile as sf

    clean_speech = re.sub(r"\s+", " ", text or "").strip()
    if not clean_speech:
        raise RuntimeError("No narration text provided for speech synthesis.")

    # Attempt 1: pyttsx3 (cross-platform offline TTS)
    pyttsx3_err = None
    try:
        import pyttsx3

        engine = pyttsx3.init()
        engine.setProperty("rate", rate)
        engine.setProperty("volume", 1.0)
        engine.save_to_file(clean_speech, str(out_path))
        engine.runAndWait()
        try:
            engine.stop()
        except Exception:
            pass
    except Exception as exc:
        pyttsx3_err = exc
        logger.info("pyttsx3 unavailable (%s); trying Windows System.Speech fallback.", exc)

    # Attempt 2: Built-in Windows System.Speech (requires zero pip/comtypes cache)
    if (not out_path.exists() or out_path.stat().st_size == 0) and pyttsx3_err is not None:
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
            tf.write(clean_speech)
            txt_file = tf.name
        try:
            ps_rate = max(-10, min(10, int(round((rate - 165) / 20))))
            ps_script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"$s.Rate = {ps_rate}; "
                f"$s.SetOutputToWaveFile('{str(out_path).replace(chr(39), chr(39)*2)}'); "
                f"$t = Get-Content -Raw -Encoding UTF8 '{txt_file.replace(chr(39), chr(39)*2)}'; "
                "$s.Speak($t); "
                "$s.Dispose();"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=True, timeout=120)
        except Exception as exc:
            raise RuntimeError(f"Offline TTS failed. pyttsx3: {pyttsx3_err}; System.Speech: {exc}") from exc
        finally:
            Path(txt_file).unlink(missing_ok=True)

    if not out_path.exists() or out_path.stat().st_size == 0:
        raise RuntimeError(f"TTS engine produced an empty audio file. ({pyttsx3_err})")

    info = sf.info(str(out_path))
    return round(float(info.duration), 2)


def generate_audio_lesson(topic_id: int, topic_data: dict) -> dict:
    """Generate and persist a real narrated WAV audio lesson for a topic."""
    script = build_teaching_script(topic_data)
    out_path = LESSONS_AUDIO_DIR / f"topic_{topic_id}.wav"
    duration = synthesize_tts_wav(script["script_text"].replace("\n", " "), out_path)
    return {
        "topic_id": topic_id,
        "title": script["title"],
        "module_name": script["module_name"],
        "script_text": script["script_text"],
        "slides_count": len(script["slides"]),
        "duration_seconds": duration,
        "audio_path": str(out_path),
        "audio_url": f"/api/lessons/audio/{topic_id}/file",
    }


def _load_font(size: int, bold: bool = False):
    from PIL import ImageFont

    candidates = [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _render_slide_image(slide: dict, slide_idx: int, total_slides: int, width: int = 1280, height: int = 720):
    """Render a crisp, modern Navy/Purple/Lavender educational video slide using Pillow."""
    from PIL import Image, ImageDraw

    is_title = slide.get("kind") == "title"
    bg_color = (16, 23, 47) if is_title else (244, 242, 251)
    img = Image.new("RGB", (width, height), bg_color)
    draw = ImageDraw.Draw(img)

    # Top accent bar
    draw.rectangle([0, 0, width, 14], fill=(109, 40, 217))

    # Decorative soft shapes
    if is_title:
        draw.ellipse([900, -120, 1420, 420], fill=(76, 29, 149))
        draw.ellipse([1020, 440, 1380, 820], fill=(49, 46, 129))
    else:
        draw.rectangle([0, 14, width, 128], fill=(30, 27, 75))
        draw.rounded_rectangle([48, 158, width - 48, height - 74], radius=24, fill=(255, 255, 255), outline=(221, 214, 254), width=3)

    f_badge = _load_font(20, bold=True)
    f_title = _load_font(54 if is_title else 36, bold=True)
    f_sub = _load_font(26 if is_title else 20, bold=False)
    f_body = _load_font(28 if is_title else 26, bold=False)
    f_footer = _load_font(18, bold=False)

    if is_title:
        draw.rounded_rectangle([72, 110, 360, 154], radius=22, fill=(124, 58, 237))
        draw.text((96, 119), "AI VISUAL LESSON", font=f_badge, fill=(255, 255, 255))

        y = 190
        for line in textwrap.wrap(slide.get("heading", ""), width=30)[:3]:
            draw.text((72, y), line, font=f_title, fill=(255, 255, 255))
            y += 66
        draw.text((72, y + 14), slide.get("subtitle", ""), font=f_sub, fill=(196, 181, 253))

        by = y + 84
        for b in (slide.get("bullets") or [])[:1]:
            for ln in textwrap.wrap(b, width=62)[:3]:
                draw.text((72, by), ln, font=f_body, fill=(237, 233, 254))
                by += 38
    else:
        heading_lines = textwrap.wrap(slide.get("heading", ""), width=52)[:2]
        hy = 34 if len(heading_lines) == 1 else 26
        for ln in heading_lines:
            draw.text((64, hy), ln, font=f_title, fill=(255, 255, 255))
            hy += 42
        draw.text((64, 92 if len(heading_lines) == 1 else 102), slide.get("subtitle", ""), font=f_sub, fill=(196, 181, 253))

        by = 196
        accent = (109, 40, 217) if slide.get("kind") != "formula" else (217, 119, 6)
        for bullet in (slide.get("bullets") or [])[:4]:
            wrapped = textwrap.wrap(bullet, width=68)[:3]
            draw.ellipse([86, by + 10, 102, by + 26], fill=accent)
            for ln in wrapped:
                draw.text((124, by), ln, font=f_body, fill=(30, 27, 75))
                by += 38
            by += 18
            if by > height - 110:
                break

    # Footer & progress bar
    prog_w = int(width * ((slide_idx + 1) / max(total_slides, 1)))
    draw.rectangle([0, height - 10, width, height], fill=(226, 232, 240))
    draw.rectangle([0, height - 10, prog_w, height], fill=(124, 58, 237))
    footer_col = (196, 181, 253) if is_title else (100, 116, 139)
    draw.text((64, height - 48), "Smart Lecture Accessibility Assistant", font=f_footer, fill=footer_col)
    draw.text((width - 170, height - 48), f"Slide {slide_idx + 1} / {total_slides}", font=f_footer, fill=footer_col)

    return img


def generate_video_lesson(topic_id: int, topic_data: dict) -> dict:
    """Generate a real MP4 video lesson with synchronized Pillow slides and pyttsx3 narration."""
    import av
    import numpy as np
    import soundfile as sf

    script = build_teaching_script(topic_data)
    slides = script["slides"]
    out_mp4 = LESSONS_VIDEO_DIR / f"topic_{topic_id}.mp4"
    tmp_dir = LESSONS_VIDEO_DIR / f"_tmp_{topic_id}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    width, height, fps = 1280, 720, 12
    sample_rate = 22050

    slide_assets: list[tuple[np.ndarray, np.ndarray, float]] = []
    total_duration = 0.0

    try:
        for idx, sl in enumerate(slides):
            # 1. Render crisp visual slide
            pil_img = _render_slide_image(sl, idx, len(slides), width=width, height=height)
            rgb = np.asarray(pil_img, dtype=np.uint8)

            # 2. Synthesize narration specifically for this slide so audio & visuals stay in sync!
            wav_path = tmp_dir / f"slide_{idx}.wav"
            dur = synthesize_tts_wav(sl["narration"], wav_path, rate=165)
            audio_data, sr = sf.read(str(wav_path), dtype="float32")
            if audio_data.ndim > 1:
                audio_data = audio_data.mean(axis=1)
            # Resample simply if sr differs from target sample_rate
            if sr != sample_rate and len(audio_data) > 0:
                new_len = int(round(len(audio_data) * sample_rate / sr))
                audio_data = np.interp(np.linspace(0, len(audio_data) - 1, new_len), np.arange(len(audio_data)), audio_data).astype(np.float32)

            # Add brief 0.35s pause after each slide
            pause = np.zeros(int(sample_rate * 0.35), dtype=np.float32)
            full_audio = np.concatenate([audio_data, pause])
            slide_dur = len(full_audio) / sample_rate
            slide_assets.append((rgb, full_audio, slide_dur))
            total_duration += slide_dur

        # 3. Mux synchronized H.264 video + AAC audio into a real MP4 container via PyAV
        with av.open(str(out_mp4), mode="w") as container:
            v_stream = container.add_stream("libx264", rate=fps)
            v_stream.width = width
            v_stream.height = height
            v_stream.pix_fmt = "yuv420p"

            a_stream = container.add_stream("aac", rate=sample_rate)

            # Encode video frames matched to each slide's exact duration
            for rgb, _aud, s_dur in slide_assets:
                n_frames = max(1, int(round(s_dur * fps)))
                v_frame = av.VideoFrame.from_ndarray(rgb, format="rgb24")
                for _ in range(n_frames):
                    for packet in v_stream.encode(v_frame):
                        container.mux(packet)
            for packet in v_stream.encode():
                container.mux(packet)

            # Encode synchronized mono audio track
            all_audio = np.concatenate([a for _rgb, a, _d in slide_assets]) if slide_assets else np.zeros(sample_rate, dtype=np.float32)
            chunk = 1024
            for pos in range(0, len(all_audio), chunk):
                piece = all_audio[pos : pos + chunk].reshape(1, -1)
                a_frame = av.AudioFrame.from_ndarray(piece, format="fltp", layout="mono")
                a_frame.sample_rate = sample_rate
                for packet in a_stream.encode(a_frame):
                    container.mux(packet)
            for packet in a_stream.encode():
                container.mux(packet)

        return {
            "topic_id": topic_id,
            "title": script["title"],
            "module_name": script["module_name"],
            "slides_count": len(slides),
            "duration_seconds": round(total_duration, 2),
            "script_text": script["script_text"],
            "video_path": str(out_mp4),
            "video_url": f"/api/lessons/video/{topic_id}/file",
            "file_size_bytes": out_mp4.stat().st_size,
        }
    finally:
        for f in tmp_dir.glob("*"):
            f.unlink(missing_ok=True)
        try:
            tmp_dir.rmdir()
        except Exception:
            pass
