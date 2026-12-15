"""
RAG = how Ilm 'learns' from your slides without retraining.
PPTX/PDF/DOCX/TXT/MD -> one chunk per slide/page (long ones split) -> embeddings -> ChromaDB.

What makes slide answers good:
  - every chunk keeps its slide TITLE and file name; both go into the embedding, so a question about
    "Bayes theorem" finds the slide titled "Bayes' Theorem" even if the body is just formulas
  - hybrid search: vector similarity + keyword overlap, so exact terms (BFS, O(n log n), Poisson) count
  - "slide 7" / "page 3" fetches exactly those slides instead of guessing
  - neighbouring slides can be pulled in, because examples usually continue on the next slide

Uploaded files and taught notes have no folder: they are visible from every folder.
Heavy imports are lazy. Thread-safe (the background indexer and chat use it at the same time).
"""
import hashlib
import os
import re
import threading

import slide_images

BASE = os.path.dirname(os.path.abspath(__file__))
KB_PATH = os.path.join(BASE, "kb")
COLLECTION = "lectures"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "  # recommended for bge models

STATS = {}          # abspath -> {"units": slides/pages, "empty": how many had no readable text}
_emb = None
_col = None
_lock = threading.RLock()        # guards ChromaDB calls
_load_lock = threading.Lock()    # guards one-time model/collection loading

_WORD = re.compile(r"[a-z0-9]+")
_STOP = set("""a an the of and or in on to for is are was were be by with as at from this that these those it its
what which how why when who whom does do did can could should would will explain tell me about please give show
slide slides page pages lecture file notes example examples i you we they he she my your our their""".split())


# ---------------------------------------------------------------- loading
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


def warm_up():
    """Load the embedding model + open the index in the background at startup (first answer is then fast)."""
    try:
        _collection()
        _embedder().encode(["warm up"], show_progress_bar=False)
    except Exception as e:
        print(f"[rag] warm-up failed (search will retry on first use): {e}")


# ---------------------------------------------------------------- reading files
def _slide_texts(shapes):
    """Text from text boxes, TABLES, SMARTART and (nested) GROUPS of shapes."""
    for sh in shapes:
        try:
            if sh.shape_type == 6:                       # group of shapes
                yield from _slide_texts(sh.shapes)
                continue
        except Exception:
            pass
        if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
            yield sh.text_frame.text
        diagram = slide_images.smartart_texts(sh)       # SmartArt boxes hold real slide text too
        if diagram:
            yield "\n".join(diagram)
        if getattr(sh, "has_table", False) and sh.has_table:
            for row in sh.table.rows:
                yield " | ".join(c.text.strip() for c in row.cells)


OCR_BELOW_WORDS = 40      # slides with less real text than this get their pictures read
OCR_MAX_PICTURES = 3


def _pictures(shapes):
    """Every picture on a slide (inside groups too), biggest first: [(area, image bytes)]."""
    out = []
    for sh in shapes:
        try:
            if sh.shape_type == 6:
                out += _pictures(sh.shapes)
                continue
            img = getattr(sh, "image", None)          # pictures and picture placeholders
            if img is not None and (sh.width or 0) * (sh.height or 0) > 0:
                out.append(((sh.width or 0) * (sh.height or 0), img.blob))
        except Exception:
            continue                                  # linked / unsupported picture
    return sorted(out, key=lambda x: -x[0])


def _ocr_pictures(slide, slide_area):
    import ocr

    texts = []
    for area, blob in _pictures(slide.shapes)[:OCR_MAX_PICTURES]:
        if slide_area and area < slide_area * 0.04:    # logos / icons: skip
            continue
        t = ocr.image_text(blob)
        if t:
            texts.append(t)
    return texts


def _ocr_pdf_page(path, index):
    """Render one PDF page and read it (scanned PDFs, slides exported as images)."""
    import ocr

    if not ocr.available():
        return ""
    try:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(path)
        try:
            img = pdf[index].render(scale=2).to_pil()
        finally:
            pdf.close()
        return ocr.image_text(img)
    except Exception as e:
        print(f"[ocr] page {index + 1} of {os.path.basename(path)}: {e}")
        return ""


def _first_line_title(text):
    for line in text.splitlines():
        line = line.strip()
        if 2 < len(line) <= 80 and not line.endswith((".", ",", ";")):
            return line
        if line:
            break
    return ""


def _extract(path):
    """Yields (location, title, text)."""
    low = path.lower()
    if low.endswith(".pptx"):
        from pptx import Presentation

        prs = Presentation(path)
        slide_area = (prs.slide_width or 0) * (prs.slide_height or 0)
        for i, slide in enumerate(prs.slides, 1):
            title = ""
            try:
                if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
                    title = " ".join(slide.shapes.title.text_frame.text.split())
            except Exception:
                pass
            parts = list(_slide_texts(slide.shapes))
            try:
                if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
                    notes = slide.notes_slide.notes_text_frame.text.strip()
                    if notes:
                        parts.append("Speaker notes: " + notes)
            except Exception:
                pass                                   # odd notes page: the slide text is still good
            if sum(len(p.split()) for p in parts) < OCR_BELOW_WORDS:
                parts += [f"(Text read from a picture on the slide) {t}" for t in _ocr_pictures(slide, slide_area)]
            text = "\n".join(p for p in parts if p and p.strip())
            yield f"slide {i}", title or _first_line_title(text), text
    elif low.endswith(".pdf"):
        from pypdf import PdfReader

        for i, page in enumerate(PdfReader(path).pages, 1):
            text = page.extract_text() or ""
            if len(text.split()) < 15:                 # scanned page / slide saved as an image
                seen = _ocr_pdf_page(path, i - 1)
                if len(seen.split()) > len(text.split()):
                    text = seen
            yield f"page {i}", _first_line_title(text), text
    elif low.endswith(".docx"):
        from docx import Document

        # one chunk group per heading section, so "page" numbers are replaced by section titles
        section, title, n = [], "", 0
        for p in Document(path).paragraphs:
            if p.style is not None and p.style.name.lower().startswith("heading") and section:
                n += 1
                yield f"section {n}", title, "\n".join(section)
                section = []
            if p.style is not None and p.style.name.lower().startswith("heading"):
                title = p.text.strip()
            if p.text.strip():
                section.append(p.text)
        if section:
            yield f"section {n + 1}", title, "\n".join(section)
    else:
        text = open(path, encoding="utf-8", errors="ignore").read()
        yield "text", _first_line_title(text), text


def _chunk(text, size=220, overlap=40):
    """A slide normally stays ONE chunk; only very long pages are split (with overlap)."""
    words = text.split()
    if not words:
        return []
    if len(words) <= size + 60:
        return [" ".join(words)]
    step = size - overlap
    return [" ".join(words[i:i + size]) for i in range(0, len(words), step)]


def file_id(path):
    """Short stable id of a file, used in slide-preview URLs instead of the raw path."""
    return hashlib.md5(os.path.normcase(os.path.abspath(path)).encode()).hexdigest()[:12]


def path_for_id(fid):
    with _lock:
        r = _collection().get(where={"fid": fid}, limit=1, include=["metadatas"])
    return r["metadatas"][0]["path"] if r["metadatas"] else None


def _embed_text(name, title, text):
    stem = os.path.splitext(name)[0]
    head = f"{stem} - {title}" if title else stem
    return f"{head}\n{text}"


def ingest(path, name, folder_id="", max_chunks=None):
    """(Re)index one file. Old chunks of the same file are replaced. Returns chunk count."""
    abspath = os.path.abspath(path)
    docs, embed_in, metas, ids = [], [], [], []
    units = empty = 0
    for loc, title, text in _extract(path):
        units += 1
        pieces = _chunk(text)
        empty += 0 if pieces else 1
        for c in pieces:
            docs.append(c)
            embed_in.append(_embed_text(name, title, c))
            metas.append({"source": f"{name}, {loc}", "title": title[:120], "path": abspath, "fid": file_id(abspath),
                          "folder": folder_id or "", "idx": len(docs) - 1})
            ids.append(hashlib.md5(f"{abspath}{loc}{len(docs)}{c}".encode()).hexdigest())
    STATS[abspath] = {"units": units, "empty": empty}
    if max_chunks:
        docs, embed_in, metas, ids = docs[:max_chunks], embed_in[:max_chunks], metas[:max_chunks], ids[:max_chunks]

    vecs = []
    if docs:  # heavy part runs OUTSIDE the lock so chat search is never blocked by it
        vecs = _embedder().encode(
            embed_in, normalize_embeddings=True, batch_size=16, show_progress_bar=False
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


# ---------------------------------------------------------------- searching
def keywords(text):
    out = set()
    for w in _WORD.findall(text.lower()):
        if w in _STOP or (len(w) < 3 and not w.isdigit()):
            continue
        if len(w) > 4 and w.endswith("s"):
            w = w[:-1]
        out.add(w)
    return out


def _keyword_score(qwords, text):
    """Share of the question's keywords that appear in the chunk (0..1)."""
    if not qwords:
        return 0.0
    return len(qwords & keywords(text)) / len(qwords)


FILLER = re.compile(r"^\s*(agenda|outline|contents|table of contents|overview|thank\s*you|thanks|questions\??|q\s*&\s*a|references)\s*[.!?]*\s*$", re.I)


def _is_filler(meta, query):
    """Agenda / thank-you slides match everything but explain nothing - skip them unless asked for."""
    title = meta.get("title", "")
    return bool(FILLER.match(title)) and title.lower().split()[0] not in query.lower()


def _hit(doc, meta, dist=0.0, score=1.0):
    return {"text": doc, "source": meta["source"], "title": meta.get("title", ""), "path": meta.get("path", ""),
            "dist": round(dist, 3), "score": round(score, 3)}


def search(query, k=4, max_dist=0.55, folder_id=None, path=None, paths=None):
    """
    Hybrid search. Returns [{"text","source","title","path","dist","score"}], best first, duplicates removed.
    path=...       -> only that one file
    paths=...      -> only files inside the selected subfolder
    folder_id=...  -> only that lecture folder (+ uploaded files and notes)
    neither        -> everything
    A chunk counts if it is semantically close (dist < max_dist) OR shares most of the question's keywords.
    Empty library -> returns instantly, no model load.
    """
    with _lock:
        col = _collection()
        total = col.count()
        if total == 0:
            return []
    vec = _embedder().encode(
        [QUERY_PREFIX + query], normalize_embeddings=True, show_progress_bar=False
    ).tolist()
    where = None
    if path:
        where = {"path": os.path.abspath(path)}
    elif paths is not None:
        if not paths:
            return []
        where = {"path": {"$in": paths}}
    elif folder_id:
        where = {"$or": [{"folder": folder_id}, {"folder": ""}]}
    with _lock:
        r = col.query(query_embeddings=vec, n_results=min(max(k * 5, 12), total), where=where)

    qwords = keywords(query)
    scored, seen = [], set()
    for d, m, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0]):
        if d in seen or _is_filler(m, query):           # identical copies of a file / agenda slides
            continue
        seen.add(d)
        kw = _keyword_score(qwords, (m.get("title", "") + " ") * 2 + d)
        if dist >= max_dist and kw < 0.6:               # neither close in meaning nor in words
            continue
        score = (1 - dist) + 0.35 * kw
        scored.append(_hit(d, m, dist, score))
    scored.sort(key=lambda h: -h["score"])
    if not scored:
        return []
    best = scored[0]["score"]
    return [h for h in scored if h["score"] >= best - 0.25][:k]   # drop the weak tail


def _position(meta):
    m = re.search(r"(?:slide|page|section)\s+(\d+)", meta.get("source", ""))
    return (int(m.group(1)) if m else 0, meta.get("idx", 0))


def _file_items(path):
    with _lock:
        r = _collection().get(where={"path": os.path.abspath(path)}, include=["documents", "metadatas"])
    return sorted(zip(r["documents"], r["metadatas"]), key=lambda x: _position(x[1]))


def file_chunks(path):
    """Every chunk of one file, in slide/page order, full text."""
    return [{"source": m["source"], "title": m.get("title", ""), "text": d,
             "num": _position(m)[0]} for d, m in _file_items(path)]


def slides(path, numbers, context=0):
    """Exact slides/pages by number (plus `context` slides on each side), in order."""
    want = set()
    for n in numbers:
        want.update(range(n - context, n + context + 1))
    return [_hit(d, m) for d, m in _file_items(path) if _position(m)[0] in want]


def with_neighbours(hits, max_total=6):
    """Add the slide right after each hit (examples / solutions usually continue there)."""
    out, seen = list(hits), {h["source"] for h in hits}
    for h in hits:
        if len(out) >= max_total or not h.get("path"):
            break
        num = _position({"source": h["source"]})[0]
        if not num:
            continue
        for d, m in _file_items(h["path"]):
            if _position(m)[0] == num + 1 and m["source"] not in seen:
                seen.add(m["source"])
                out.append(_hit(d, m, h["dist"], h["score"] - 0.01))
                break
    return out


def file_outline(path, max_items=14, words=28):
    """
    A short table of contents for one file: slide titles (or opening words), in order.
    Used when you ask 'what is in this file?'. Long files are sampled evenly (first and last kept).
    """
    items = _file_items(path)
    if len(items) > max_items:
        step = (len(items) - 1) / (max_items - 1)
        items = [items[round(i * step)] for i in range(max_items)]
    out = []
    for d, m in items:
        title = m.get("title", "")
        if title and d.startswith(title):
            d = d[len(title):]
        body = " ".join(d.split()[:words])
        out.append({"source": m["source"], "title": title, "text": f"{title}: {body}" if title else body})
    return out
