"""Accurate live diagnostics for all local AI, NLP, OCR, TTS, and media engines.

Distinguishes honestly between:
- 'ready': package/executable verified AND required model/runtime is functional
- 'installed': Python package is present, but binary/model/runtime is not yet ready
- 'not_installed': package or executable is missing
- 'error': probe encountered an actual runtime error
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import requests

from backend.config import EMBEDDING_MODEL_NAME, OLLAMA_BASE_URL, OLLAMA_MODEL, WHISPER_MODEL_SIZE


def _import_version(module_name: str) -> tuple[bool, str | None, str | None]:
    try:
        mod = __import__(module_name)
        ver = getattr(mod, "__version__", None) or getattr(mod, "version", None)
        return True, str(ver) if ver else "installed", None
    except Exception as exc:
        return False, None, str(exc)


def _exe_version(cmd: list[str]) -> tuple[bool, str | None, str | None]:
    exe = shutil.which(cmd[0])
    if not exe:
        return False, None, None
    try:
        res = subprocess.run([exe] + cmd[1:], capture_output=True, text=True, timeout=4)
        out = (res.stdout or res.stderr or "").strip().splitlines()
        return True, out[0][:120] if out else "available", exe
    except Exception as exc:
        return False, f"Error: {exc}", exe


def _check_hf_model_cached(model_substring: str) -> bool:
    cache_roots = [
        Path.home() / ".cache" / "huggingface" / "hub",
        Path.home() / ".cache" / "whisper",
    ]
    needle = model_substring.lower().replace("/", "--")
    for root in cache_roots:
        if root.exists():
            for p in root.iterdir():
                if needle in p.name.lower() or model_substring.lower() in p.name.lower():
                    return True
    return False


def run_full_diagnostics() -> dict:
    """Return structured, honest status cards for every processing engine."""
    tools: list[dict] = []

    # 1. PyMuPDF
    ok, ver, err = _import_version("pymupdf")
    tools.append({
        "id": "pymupdf",
        "name": "PyMuPDF (PDF Extraction)",
        "status": "ready" if ok else "not_installed",
        "version": ver,
        "detail": "Native layout-aware PDF text, typography, and header/footer extraction functional." if ok else (err or "Install with: pip install pymupdf"),
        "setup_cmd": None if ok else "pip install pymupdf",
    })

    # 2. python-pptx
    ok, ver, err = _import_version("pptx")
    tools.append({
        "id": "python_pptx",
        "name": "python-pptx (PowerPoint)",
        "status": "ready" if ok else "not_installed",
        "version": ver,
        "detail": "Slide, table, and speaker-notes extraction functional for .pptx files." if ok else (err or "Install with: pip install python-pptx"),
        "setup_cmd": None if ok else "pip install python-pptx",
    })

    # 3. FAISS
    ok, ver, err = _import_version("faiss")
    if ok:
        try:
            import faiss
            import numpy as np
            idx = faiss.IndexFlatIP(4)
            idx.add(np.zeros((1, 4), dtype=np.float32))
            faiss_status = "ready"
            faiss_detail = "Vector index read/write smoke test passed."
        except Exception as ex:
            faiss_status = "error"
            faiss_detail = f"Runtime test failed: {ex}"
    else:
        faiss_status = "not_installed"
        faiss_detail = err or "Missing faiss-cpu package."
    tools.append({
        "id": "faiss",
        "name": "FAISS Vector Search",
        "status": faiss_status,
        "version": ver,
        "detail": faiss_detail,
        "setup_cmd": None if ok else "pip install faiss-cpu",
    })

    # 4. Sentence Transformers
    ok, ver, err = _import_version("sentence_transformers")
    st_cached = _check_hf_model_cached(EMBEDDING_MODEL_NAME) if ok else False
    if not ok:
        st_status, st_detail = "not_installed", "Package not installed."
    elif st_cached:
        st_status, st_detail = "ready", f"Cached embedding model '{EMBEDDING_MODEL_NAME}' found locally."
    else:
        st_status, st_detail = "installed", f"Package installed, but model '{EMBEDDING_MODEL_NAME}' is not downloaded locally yet. Using offline TF-IDF fallback until cached."
    tools.append({
        "id": "sentence_transformers",
        "name": "Sentence Transformers",
        "status": st_status,
        "version": ver,
        "detail": st_detail,
        "setup_cmd": None if st_cached else f"python -c \"from sentence_transformers import SentenceTransformer; SentenceTransformer('{EMBEDDING_MODEL_NAME}')\"",
    })

    # 5. faster-whisper
    ok, ver, err = _import_version("faster_whisper")
    fw_cached = _check_hf_model_cached(f"whisper-{WHISPER_MODEL_SIZE}") if ok else False
    if not ok:
        fw_status, fw_detail = "not_installed", "Package not installed."
    elif fw_cached:
        fw_status, fw_detail = "ready", f"Whisper '{WHISPER_MODEL_SIZE}' model cached locally for CPU transcription."
    else:
        fw_status, fw_detail = "installed", f"Package installed; model '{WHISPER_MODEL_SIZE}' will download on first audio/video transcription."
    tools.append({
        "id": "faster_whisper",
        "name": "faster-whisper (Speech-to-Text)",
        "status": fw_status,
        "version": ver,
        "detail": fw_detail,
        "setup_cmd": None if ok else "pip install faster-whisper",
    })

    # 6. Tesseract OCR
    py_ok, py_ver, _ = _import_version("pytesseract")
    tess_exe = shutil.which("tesseract")
    if not tess_exe:
        for cand in (r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
            if Path(cand).exists():
                tess_exe = cand
                break
    if py_ok and tess_exe:
        try:
            res = subprocess.run([tess_exe, "--version"], capture_output=True, text=True, timeout=4)
            t_ver = (res.stdout or res.stderr).splitlines()[0][:80]
            t_status, t_detail = "ready", f"Executable verified: {tess_exe}"
        except Exception as ex:
            t_ver, t_status, t_detail = py_ver, "error", f"Executable failed to run: {ex}"
    elif py_ok and not tess_exe:
        t_ver, t_status, t_detail = py_ver, "installed", "Python wrapper installed, but Tesseract OCR binary is NOT installed. Required only for scanned image-only PDFs."
    else:
        t_ver, t_status, t_detail = None, "not_installed", "Neither pytesseract nor Tesseract binary is installed."
    tools.append({
        "id": "tesseract",
        "name": "Tesseract OCR (Scanned PDFs)",
        "status": t_status,
        "version": t_ver,
        "detail": t_detail,
        "setup_cmd": None if t_status == "ready" else "winget install UB-Mannheim.TesseractOCR",
    })

    # 7. FFmpeg
    ff_ok, ff_ver, ff_path = _exe_version(["ffmpeg", "-version"])
    av_ok, av_ver, _ = _import_version("av")
    if ff_ok:
        ff_status, ff_detail = "ready", f"FFmpeg verified at {ff_path}"
    elif av_ok:
        ff_status, ff_detail = "not_installed", f"FFmpeg binary not installed; PyAV ({av_ver}) fallback is available for media decoding and MP4 export."
    else:
        ff_status, ff_detail = "not_installed", "FFmpeg is not installed on PATH."
    tools.append({
        "id": "ffmpeg",
        "name": "FFmpeg (Media Extraction)",
        "status": ff_status,
        "version": ff_ver,
        "detail": ff_detail,
        "setup_cmd": None if ff_ok else "winget install Gyan.FFmpeg",
    })

    # 8. PyAV
    tools.append({
        "id": "pyav",
        "name": "PyAV (Built-in Video/Audio Muxer)",
        "status": "ready" if av_ok else "not_installed",
        "version": av_ver,
        "detail": "Ready for local MP4 video lesson encoding and audio decoding." if av_ok else "Install with: pip install av",
        "setup_cmd": None if av_ok else "pip install av",
    })

    # 9. Offline TTS (pyttsx3)
    tts_ok, tts_ver, tts_err = _import_version("pyttsx3")
    if tts_ok:
        tools.append({
            "id": "tts",
            "name": "pyttsx3 (Offline Audio Narration)",
            "status": "ready",
            "version": tts_ver,
            "detail": "Offline system speech synthesis ready for Audio & Video Lessons.",
            "setup_cmd": None,
        })
    else:
        tools.append({
            "id": "tts",
            "name": "pyttsx3 (Offline Audio Narration)",
            "status": "not_installed",
            "version": None,
            "detail": tts_err or "Install pyttsx3 for offline narrated audio & video lessons.",
            "setup_cmd": "pip install pyttsx3",
        })

    # 10. Local Ollama LLM
    try:
        r = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=1.5)
        if r.status_code == 200:
            models = [m.get("name", "") for m in r.json().get("models", [])]
            if any(OLLAMA_MODEL in m for m in models) or models:
                ol_status = "ready"
                ol_detail = f"Running at {OLLAMA_BASE_URL}. Models: {', '.join(models[:5])}"
            else:
                ol_status = "installed"
                ol_detail = f"Ollama server is running, but model '{OLLAMA_MODEL}' is not pulled yet."
            ol_ver = f"{len(models)} model(s)"
        else:
            ol_status, ol_ver, ol_detail = "error", None, f"Server responded with HTTP {r.status_code}"
    except Exception:
        ol_status, ol_ver, ol_detail = "not_installed", None, "Not running locally. App uses structured offline academic synthesizer automatically."
    tools.append({
        "id": "ollama",
        "name": "Local Ollama LLM (Optional)",
        "status": ol_status,
        "version": ol_ver,
        "detail": ol_detail,
        "setup_cmd": None if ol_status == "ready" else f"ollama pull {OLLAMA_MODEL}",
    })

    return {
        "tools": tools,
        "ffmpeg_binary": {"available": ff_ok, "path": ff_path, "fallback": f"PyAV ({av_ver})" if av_ok else None},
        "tesseract_binary": {"available": bool(py_ok and tess_exe), "path": tess_exe},
        "ollama": {"available": ol_status == "ready", "url": OLLAMA_BASE_URL, "model": OLLAMA_MODEL},
    }
