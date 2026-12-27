"""Local RAG & semantic vector search using FAISS (with lazy SentenceTransformers + offline TF-IDF fallback)."""

from __future__ import annotations

import json
import logging
import pickle
import re
from pathlib import Path
from typing import Any

import numpy as np

from backend.config import EMBEDDING_MODEL_NAME, INDEX_DIR

logger = logging.getLogger(__name__)

_ST_MODEL = None
_ST_TRIED = False


def _chunk_text(text: str, chunk_size: int = 750, overlap: int = 120) -> list[str]:
    """Split text into overlapping semantic chunks preserving sentence boundaries."""
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        if end < len(cleaned):
            # Prefer breaking on sentence boundary
            boundary = max(cleaned.rfind(". ", start, end), cleaned.rfind("; ", start, end))
            if boundary > start + chunk_size // 2:
                end = boundary + 1
        chunk = cleaned[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(cleaned):
            break
        start = max(start + 1, end - overlap)
    return chunks


def _try_get_sentence_transformer():
    """Load SentenceTransformers lazily only if already cached or downloadable safely."""
    global _ST_MODEL, _ST_TRIED
    if _ST_MODEL is not None:
        return _ST_MODEL
    if _ST_TRIED:
        return None
    _ST_TRIED = True
    try:
        from sentence_transformers import SentenceTransformer

        # Load local cache first to avoid slow/failing downloads on offline laptops
        _ST_MODEL = SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
        logger.info("Loaded cached SentenceTransformer model: %s", EMBEDDING_MODEL_NAME)
        return _ST_MODEL
    except Exception:
        logger.info(
            "Cached SentenceTransformer '%s' not found locally; using fast offline TF-IDF + FAISS retrieval.",
            EMBEDDING_MODEL_NAME,
        )
        return None


def _paths_for_subject(subject_id: int | None) -> tuple[Path, Path, Path]:
    key = f"subject_{subject_id}" if subject_id else "global"
    return (
        INDEX_DIR / f"{key}.faiss",
        INDEX_DIR / f"{key}.meta.json",
        INDEX_DIR / f"{key}.tfidf.pkl",
    )


def build_index_from_documents(documents: list[dict[str, Any]], subject_id: int | None = None) -> dict:
    """Build and persist a vector index (FAISS + embeddings or TF-IDF) for a set of chunks.

    Each item in `documents`: {
        "text": str,
        "filename": str,
        "page": int,
        "unit_type": "page" | "slide" | "transcript",
        "material_id": int,
        "subject_id": int,
        "start_time": float | None,
    }
    """
    chunks: list[dict[str, Any]] = []
    for doc in documents:
        raw_text = doc.get("text") or ""
        for chunk in _chunk_text(raw_text):
            chunks.append(
                {
                    "text": chunk,
                    "filename": doc.get("filename", "Unknown"),
                    "page": int(doc.get("page", 1)),
                    "unit_type": doc.get("unit_type", "page"),
                    "material_id": doc.get("material_id"),
                    "subject_id": doc.get("subject_id"),
                    "start_time": doc.get("start_time"),
                }
            )

    faiss_path, meta_path, tfidf_path = _paths_for_subject(subject_id)
    if not chunks:
        for p in (faiss_path, meta_path, tfidf_path):
            p.unlink(missing_ok=True)
        return {"indexed_chunks": 0, "backend": "none"}

    texts = [c["text"] for c in chunks]
    meta_path.write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")

    st_model = _try_get_sentence_transformer()
    if st_model is not None:
        try:
            import faiss

            embeddings = st_model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            embeddings = np.asarray(embeddings, dtype=np.float32)
            index = faiss.IndexFlatIP(embeddings.shape[1])
            index.add(embeddings)
            faiss.write_index(index, str(faiss_path))
            tfidf_path.unlink(missing_ok=True)
            return {"indexed_chunks": len(chunks), "backend": "sentence-transformers+faiss"}
        except Exception as exc:
            logger.warning("SentenceTransformer+FAISS indexing failed (%s); falling back to TF-IDF.", exc)

    # Reliable CPU-only offline fallback using scikit-learn TF-IDF + FAISS (or cosine matrix)
    from sklearn.feature_extraction.text import TfidfVectorizer

    vectorizer = TfidfVectorizer(ngram_range=(1, 2), max_features=4096, stop_words="english")
    matrix = vectorizer.fit_transform(texts)
    with open(tfidf_path, "wb") as f:
        pickle.dump({"vectorizer": vectorizer, "matrix": matrix}, f)

    try:
        import faiss

        dense = matrix.toarray().astype(np.float32)
        if dense.shape[1] > 0:
            faiss.normalize_L2(dense)
            index = faiss.IndexFlatIP(dense.shape[1])
            index.add(dense)
            faiss.write_index(index, str(faiss_path))
    except Exception:
        pass

    return {"indexed_chunks": len(chunks), "backend": "tfidf+faiss"}


def search_similar(query: str, subject_id: int | None = None, top_k: int = 5) -> list[dict[str, Any]]:
    """Retrieve the top-k most relevant chunks with exact source metadata and scores."""
    if not query or not query.strip():
        return []

    faiss_path, meta_path, tfidf_path = _paths_for_subject(subject_id)
    if not meta_path.exists():
        return []

    try:
        chunks = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not chunks:
        return []

    results: list[dict[str, Any]] = []

    # 1. Try SentenceTransformers + FAISS if present
    if faiss_path.exists() and not tfidf_path.exists():
        st_model = _try_get_sentence_transformer()
        if st_model is not None:
            try:
                import faiss

                index = faiss.read_index(str(faiss_path))
                q_emb = st_model.encode([query], normalize_embeddings=True, show_progress_bar=False)
                q_emb = np.asarray(q_emb, dtype=np.float32)
                scores, idxs = index.search(q_emb, min(top_k, len(chunks)))
                for score, idx in zip(scores[0], idxs[0]):
                    if idx < 0 or idx >= len(chunks):
                        continue
                    item = dict(chunks[idx])
                    item["score"] = round(float(score), 4)
                    results.append(item)
                return results
            except Exception as exc:
                logger.warning("FAISS dense search failed: %s", exc)

    # 2. Offline TF-IDF cosine similarity (fast, accurate for academic terminology)
    if tfidf_path.exists():
        try:
            with open(tfidf_path, "rb") as f:
                data = pickle.load(f)
            vectorizer = data["vectorizer"]
            matrix = data["matrix"]
            q_vec = vectorizer.transform([query])
            scores = (matrix @ q_vec.T).toarray().ravel()
            ranked = np.argsort(scores)[::-1][:top_k]
            for idx in ranked:
                sc = float(scores[idx])
                if sc <= 0.0:
                    continue
                item = dict(chunks[idx])
                item["score"] = round(sc, 4)
                results.append(item)
        except Exception as exc:
            logger.warning("TF-IDF search failed: %s", exc)

    # 3. Keyword overlap fallback if query uses exact terms missed by TF-IDF
    if not results:
        q_terms = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", query)}
        scored = []
        for ch in chunks:
            ch_text = ch["text"].lower()
            hits = sum(1 for t in q_terms if t in ch_text)
            if hits > 0:
                scored.append((hits / max(len(q_terms), 1), ch))
        scored.sort(key=lambda x: x[0], reverse=True)
        for sc, ch in scored[:top_k]:
            item = dict(ch)
            item["score"] = round(float(sc), 4)
            results.append(item)

    return results


def reindex_subject_from_db(db, subject_id: int) -> dict:
    """Rebuild a subject's vector index from all stored DocumentContent and LectureTranscript rows."""
    from backend import models

    materials = db.query(models.Material).filter(models.Material.subject_id == subject_id).all()
    docs: list[dict[str, Any]] = []

    for mat in materials:
        for content in mat.contents:
            if (content.text or "").strip():
                docs.append(
                    {
                        "text": content.text,
                        "filename": mat.original_filename,
                        "page": content.page_number,
                        "unit_type": content.unit_type,
                        "material_id": mat.id,
                        "subject_id": subject_id,
                        "start_time": None,
                    }
                )
        for seg in mat.transcript_segments:
            if (seg.text or "").strip():
                docs.append(
                    {
                        "text": seg.text,
                        "filename": mat.original_filename,
                        "page": seg.segment_index + 1,
                        "unit_type": "transcript",
                        "material_id": mat.id,
                        "subject_id": subject_id,
                        "start_time": seg.start_time,
                    }
                )

    return build_index_from_documents(docs, subject_id=subject_id)
