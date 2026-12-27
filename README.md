# Smart Lecture Accessibility Assistant

An AI-powered educational web application that transforms traditional academic learning materials (PDFs, PPTX slides, scanned documents, and optional lecture recordings) into interactive **mind maps**, **flowcharts**, **concept diagrams**, **comparison tables**, **formula sheets**, **memory aids**, **exam-oriented answers**, **flashcards**, **quizzes**, and a **source-grounded RAG AI Learning Assistant**.

**Core Principle:** Students spend time *understanding* concepts — not manually preparing and formatting study materials.

---

## Key Features

1. **Home Dashboard** — Real-time stats, subject progress charts, recent uploads, and activity feed.
2. **My Learning & Material Upload** — Drag-and-drop multi-file upload with **3 independent input modes**:
   - **Notes-Only Mode (Default):** PDF, PPTX, scanned PDFs. Zero recordings required.
   - **Audio Lecture Mode (Optional):** MP3, WAV, M4A, OGG, FLAC transcribed locally via `faster-whisper`.
   - **Video Lecture Mode (Optional):** MP4, MKV, AVI, MOV, WEBM with speech extraction via FFmpeg/PyAV.
3. **Visual Learning Studio** — Automatically generates:
   - Interactive **Mind Maps** (SVG with expand/collapse branches, click-to-inspect, zoom, PNG & PDF export)
   - **Flowcharts** & **Concept Diagrams** (Mermaid.js with zoom & export)
   - **Comparison Tables** (side-by-side differences + exam tips)
   - **Formula Sheets** (strictly extracted from your notes — never invents formulas)
   - **Memory Aids & Mnemonics**
   - **Visual Revision Sheets**
4. **Understanding Modes** — Switch any topic between **Simple**, **Detailed**, **Exam Mode** (Short / Medium / Long 10-mark structure), and **Quick Revision**.
5. **AI Learning Assistant (RAG Chatbot)** — 7 response modes, persistent chat history, exact source citations (filename, PDF page, PPT slide, or recording timestamp), and **direct Visual Learning Studio integration** (request a mind map or flowchart in chat and save it to your studio).
6. **Revision Room** — 3D flip **Flashcards** (Know This / Need Revision), **Active Recall** reveal cards, **Quick Revision**, auto-graded **Practice Quizzes**, and real **Revision Recommendations**.
7. **Learning Progress Analytics** — Real database-backed Chart.js dashboards.
8. **Optional Lecture Accessibility Workspace** — Timestamped transcript player + semantic slide/page synchronization with honest confidence labels (`strong`, `moderate`, `estimated`).
9. **Dark Mode & Responsive Design** — Dark navy sidebar, deep purple accents, violet gradients, light lavender workspace, and full dark mode toggle.

---

## Tech Stack

- **Frontend:** HTML5, CSS3, Vanilla JavaScript, Chart.js, Mermaid.js, Custom Interactive SVG
- **Backend:** Python 3.10+, FastAPI, SQLAlchemy, SQLite
- **AI & Document Processing:** PyMuPDF (`pymupdf`), `python-pptx`, `pytesseract`, `faster-whisper`, `sentence-transformers`, `faiss-cpu`, `scikit-learn`, PyAV (`av`)
- **Zero Paid APIs Required:** Works completely offline on CPU. Optional local Ollama auto-detection for enhanced LLM phrasing.

---

## Windows Installation & Startup

### 1. Install Python dependencies
```powershell
python -m pip install -r requirements.txt
```

### 2. Run the application
```powershell
python run.py
```
The launcher opens the app in a new browser tab when the server is ready. If it
does not open automatically, visit:
```
http://127.0.0.1:8000
```

### 3. Optional External Tools (Windows)

- **FFmpeg** (faster audio/video conversion; otherwise PyAV fallback is used automatically):
  ```powershell
  winget install Gyan.FFmpeg
  ```
- **Tesseract OCR** (required only for scanned image-only PDFs):
  ```powershell
  winget install UB-Mannheim.TesseractOCR
  ```
- **Ollama** (optional local LLM for even richer natural phrasing):
  Install from https://ollama.com, then run:
  ```powershell
  ollama pull llama3.2:3b
  ```

---

## Running Automated Tests

```powershell
python tests/test_end_to_end.py
```

This creates an isolated temporary database, generates real PDF and PPTX files, verifies extraction, topic organization, all 7 visual types, RAG chatbot citations, embedded visuals, exam-oriented answers, flashcard & quiz grading, semantic transcript-to-slide matching, and SQLite persistence.

---

## Project Structure

```text
├── run.py                  # Server launcher
├── requirements.txt        # Python dependencies
├── .env.example            # Optional config reference
├── backend/
│   ├── config.py           # Paths & live capability detection
│   ├── database.py         # SQLAlchemy engine & init_db
│   ├── models.py           # Relational ORM models
│   ├── schemas.py          # Pydantic request schemas
│   ├── main.py             # FastAPI app & static serving
│   ├── api/router.py       # REST API endpoints
│   └── services/           # Modular AI, document, RAG, visual, quiz, sync & analytics engines
├── frontend/
│   ├── index.html          # SPA shell
│   ├── css/                # Design system & visual studio styles
│   └── js/                 # Modular page controllers, API client, Chart.js & SVG/Mermaid renderers
└── tests/
    └── test_end_to_end.py  # Automated end-to-end test suite
```
