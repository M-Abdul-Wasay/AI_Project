"""
RAG = how the assistant 'learns' from your slides without retraining.
PPTX/PDF/TXT -> chunks -> embeddings (small CPU model) -> ChromaDB -> top matches go in the prompt.
Heavy imports are lazy so the backend still starts if these packages are missing.
"""
import hashlib
import os

BASE = os.path.dirname(os.path.abspath(__file__))
KB_PATH = os.path.join(BASE, "kb")

_emb = None
_col = None


def _get():
    global _emb, _col
    if _col is None:
        import chromadb
        from sentence_transformers import SentenceTransformer

        _emb = SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu")
        _col = chromadb.PersistentClient(path=KB_PATH).get_or_create_collection(
            "docs", metadata={"hnsw:space": "cosine"}
        )
    return _emb, _col


def _extract(path):
    """Yields (location, text)."""
    low = path.lower()
    if low.endswith(".pptx"):
        from pptx import Presentation

        for i, slide in enumerate(Presentation(path).slides, 1):
            parts = [s.text_frame.text for s in slide.shapes if s.has_text_frame]
            if slide.has_notes_slide:
                parts.append(slide.notes_slide.notes_text_frame.text)
            yield f"slide {i}", "\n".join(parts)
    elif low.endswith(".pdf"):
        from pypdf import PdfReader

        for i, page in enumerate(PdfReader(path).pages, 1):
            yield f"page {i}", page.extract_text() or ""
    else:
        yield "text", open(path, encoding="utf-8", errors="ignore").read()


def _chunk(text, size=180, overlap=30):
    words = text.split()
    if not words:
        return []
    step = size - overlap
    return [" ".join(words[i:i + size]) for i in range(0, len(words), step)]


def ingest(path, name):
    emb, col = _get()
    docs, metas, ids = [], [], []
    for loc, text in _extract(path):
        for c in _chunk(text):
            docs.append(c)
            metas.append({"source": f"{name}, {loc}"})
            ids.append(hashlib.md5(f"{name}{loc}{c}".encode()).hexdigest())
    if docs:
        col.upsert(
            ids=ids,
            documents=docs,
            metadatas=metas,
            embeddings=emb.encode(docs, normalize_embeddings=True).tolist(),
        )
    return len(docs)


def search(query, k=3, max_dist=0.45):
    """Returns [(text, source)]. max_dist filters out chunks unrelated to the question."""
    emb, col = _get()
    if col.count() == 0:
        return []
    r = col.query(
        query_embeddings=emb.encode([query], normalize_embeddings=True).tolist(),
        n_results=k,
    )
    return [
        (d, m["source"])
        for d, m, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0])
        if dist < max_dist
    ]
