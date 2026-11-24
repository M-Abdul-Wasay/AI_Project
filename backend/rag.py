"""
RAG = how the assistant 'learns' from your slides without retraining.
PPTX/PDF/DOCX/TXT/MD -> chunks -> embeddings (small CPU model) -> ChromaDB -> top matches go in the prompt.

- Every chunk remembers which lecture folder it came from, so chat can be limited to ONE folder.
- Uploaded files and taught notes have no folder: they are visible from every folder.
- Heavy imports are lazy; the embedding model only loads when something is ingested or searched
  against a non-empty library.
- Thread-safe: the background indexer and chat requests can use this at the same time.
"""
import hashlib
import os
import re
import threading

BASE = os.path.dirname(os.path.abspath(__file__))
KB_PATH = os.path.join(BASE, "kb")
COLLECTION = "lectures"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "  # recommended for bge models

STATS = {}          # abspath -> {"units": slides/pages, "empty": how many had no readable text}
_emb = None
_col = None
_lock = threading.RLock()        # guards ChromaDB calls
_load_lock = threading.Lock()    # guards one-time model/collection loading


def _collection():
    global _col
    with _load_lock:
        if _col is None:
            import chromadb

            _col = chromadb.PersistentClient(path=KB_PATH).get_or_create_collection(
                COLLECTION, metadata={"hnsw:space": "cosine"}
            )
        return _col


def _embedder():
    global _emb
    with _load_lock:
        if _emb is None:
            from sentence_transformers import SentenceTransformer

            _emb = SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu")
            try:  # leave most CPU cores to the language model
                import torch

                torch.set_num_threads(int(os.environ.get("EMBED_THREADS", "2")))
            except Exception:
                pass
        return _emb


def _slide_texts(shapes):
    """Text from text boxes, TABLES and (nested) GROUPS of shapes."""
    for sh in shapes:
        try:
            if sh.shape_type == 6:                       # group of shapes
                yield from _slide_texts(sh.shapes)
                continue
        except Exception:
            pass
        if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
            yield sh.text_frame.text
        if getattr(sh, "has_table", False) and sh.has_table:
            for row in sh.table.rows:
                yield " | ".join(c.text.strip() for c in row.cells)


def _extract(path):
    """Yields (location, text)."""
    low = path.lower()
    if low.endswith(".pptx"):
        from pptx import Presentation

        for i, slide in enumerate(Presentation(path).slides, 1):
            parts = list(_slide_texts(slide.shapes))
            try:
                if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
                    parts.append(slide.notes_slide.notes_text_frame.text)
            except Exception:
                pass                                   # odd notes page: the slide text is still good
            yield f"slide {i}", "\n".join(p for p in parts if p and p.strip())
    elif low.endswith(".pdf"):
        from pypdf import PdfReader

        for i, page in enumerate(PdfReader(path).pages, 1):
            yield f"page {i}", page.extract_text() or ""
    elif low.endswith(".docx"):
        from docx import Document

        yield "document", "\n".join(p.text for p in Document(path).paragraphs)
    else:
        yield "text", open(path, encoding="utf-8", errors="ignore").read()


def _chunk(text, size=180, overlap=30):
    words = text.split()
    if not words:
        return []
    step = size - overlap
    return [" ".join(words[i:i + size]) for i in range(0, len(words), step)]


def ingest(path, name, folder_id="", max_chunks=None):
    """(Re)index one file. Old chunks of the same file are replaced. Returns chunk count."""
    abspath = os.path.abspath(path)
    docs, metas, ids = [], [], []
    units = empty = 0
    for loc, text in _extract(path):
        units += 1
        pieces = _chunk(text)
        empty += 0 if pieces else 1
        for c in pieces:
            docs.append(c)
            metas.append({"source": f"{name}, {loc}", "path": abspath, "folder": folder_id or "", "idx": len(docs) - 1})
            ids.append(hashlib.md5(f"{abspath}{loc}{c}".encode()).hexdigest())
    STATS[abspath] = {"units": units, "empty": empty}
    if max_chunks:
        docs, metas, ids = docs[:max_chunks], metas[:max_chunks], ids[:max_chunks]

    vecs = []
    if docs:  # heavy part runs OUTSIDE the lock so chat search is never blocked by it
        vecs = _embedder().encode(
            docs, normalize_embeddings=True, batch_size=16, show_progress_bar=False
        ).tolist()

    with _lock:
        col = _collection()
        col.delete(where={"path": abspath})       # drop stale chunks of an older version
        if docs:
            col.upsert(ids=ids, documents=docs, metadatas=metas, embeddings=vecs)
    return len(docs)


def remove(path):
    """Forget a file (deleted from disk)."""
    with _lock:
        _collection().delete(where={"path": os.path.abspath(path)})


def remove_folder(folder_id):
    """Forget everything learned from one lecture folder."""
    with _lock:
        _collection().delete(where={"folder": folder_id})


def search(query, k=3, max_dist=0.55, folder_id=None, path=None):
    """
    Returns [{"text", "source", "dist"}], best first, duplicates removed.
    path=...       -> only that one file
    folder_id=...  -> only that lecture folder (+ uploaded files and notes)
    neither        -> everything
    Empty library -> returns instantly, no model load.
    """
    with _lock:
        col = _collection()
        if col.count() == 0:
            return []
    vec = _embedder().encode(
        [QUERY_PREFIX + query], normalize_embeddings=True, show_progress_bar=False
    ).tolist()
    where = None
    if path:
        where = {"path": os.path.abspath(path)}
    elif folder_id:
        where = {"$or": [{"folder": folder_id}, {"folder": ""}]}
    with _lock:
        r = col.query(query_embeddings=vec, n_results=k * 2, where=where)
    out, seen = [], set()
    for d, m, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0]):
        if dist >= max_dist or d in seen:      # drop weak matches and identical copies of a file
            continue
        seen.add(d)
        out.append({"text": d, "source": m["source"], "dist": round(dist, 3)})
        if len(out) == k:
            break
    return out


def _position(meta):
    m = re.search(r"(?:slide|page)\s+(\d+)", meta.get("source", ""))
    return (int(m.group(1)) if m else 0, meta.get("idx", 0))


def file_chunks(path):
    """Every chunk of one file, in slide/page order, full text."""
    with _lock:
        r = _collection().get(where={"path": os.path.abspath(path)}, include=["documents", "metadatas"])
    items = sorted(zip(r["documents"], r["metadatas"]), key=lambda x: _position(x[1]))
    return [{"source": m["source"], "text": d} for d, m in items]


def file_outline(path, max_items=12, words=28):
    """
    A short table of contents for one file: the opening words of its slides/pages, in order.
    Used when you ask 'what is in this file?'. Long files are sampled evenly (first and last kept).
    """
    with _lock:
        r = _collection().get(where={"path": os.path.abspath(path)}, include=["documents", "metadatas"])
    items = sorted(zip(r["documents"], r["metadatas"]), key=lambda x: _position(x[1]))
    if len(items) > max_items:
        step = (len(items) - 1) / (max_items - 1)
        items = [items[round(i * step)] for i in range(max_items)]
    return [{"source": m["source"], "text": " ".join(d.split()[:words])} for d, m in items]
