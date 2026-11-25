"""
FastAPI backend. Run from the backend folder:
    uvicorn main:app --host 127.0.0.1 --port 8000

Needs llama-server.exe running first (see run_llm.ps1).
Set AUTO_INDEX=0 to turn the background folder scanner off.
"""
import asyncio
import json
import os
import re
import shutil
import time
from contextlib import asynccontextmanager
from typing import Optional

import httpx
import psutil
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import chat_logic
from llm import llm_alive, solver_alive, stream_reply
from memory import get_context, reset, save_turn
from persona_prompt import SOLVER_PROMPT, SYSTEM_PROMPT, TUTOR_PROMPT

try:
    import rag
    import indexer
except Exception as e:  # missing packages -> chat still works, just without notes
    rag = None
    indexer = None
    print(f"[warn] RAG / indexer disabled: {e}")

BASE = os.path.dirname(os.path.abspath(__file__))
UPLOADS = os.path.join(BASE, "uploads")
os.makedirs(UPLOADS, exist_ok=True)

FOCUS = {}               # session_id -> the file you are currently talking about

MAX_DIST_ALL = 0.50      # searching the whole library: be strict
MAX_DIST_FOLDER = 0.60   # you picked a lecture folder: be more forgiving


async def _auto_scan_loop():
    """Every few minutes, re-check all folders for new / changed / deleted files."""
    while not indexer.STOP.is_set():
        await asyncio.sleep(max(60, indexer.load_cfg()["interval_seconds"]))
        try:
            indexer.enqueue_all()
        except Exception as e:
            print(f"[indexer] auto-scan failed: {e}")


@asynccontextmanager
async def lifespan(app):
    task = None
    if indexer is not None and os.environ.get("AUTO_INDEX", "1") != "0":
        indexer.start_worker()
        task = asyncio.create_task(_auto_scan_loop())
    yield
    if indexer is not None:
        indexer.STOP.set()
    if task:
        task.cancel()


app = FastAPI(title="Persona LLM", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class Msg(BaseModel):
    session_id: str
    text: str
    folder_id: Optional[str] = None      # limit answers to one lecture folder
    debug: bool = False                  # also return the exact notes the model received


class Note(BaseModel):
    text: str


class NewFolder(BaseModel):
    path: str
    name: Optional[str] = None


def llm_ram_mb() -> int:
    """RAM used by the model server (this is the number for your 'runs in X GB' claim)."""
    total = 0
    for p in psutil.process_iter(["name", "memory_info"]):
        if (p.info["name"] or "").lower().startswith("llama-server"):
            total += p.info["memory_info"].rss
    return round(total / 1e6)


def sse(obj) -> str:
    return f"data: {json.dumps(obj)}\n\n"


def _need_indexer():
    if indexer is None:
        raise HTTPException(503, "RAG packages not installed")


@app.get("/health")
async def health():
    return {
        "backend": True,
        "llm": await llm_alive(),
        "solver": await solver_alive(),
        "rag": rag is not None,
        "indexing": bool(indexer and any(f["state"] in ("queued", "indexing") for f in indexer.list_folders())),
    }


async def _retrieve(m):
    """Decide what notes to show the model. Returns (hits, mode, focus)."""
    if rag is None:
        return [], "none", None
    focus = FOCUS.get(m.session_id)
    files = indexer.list_files(m.folder_id) if indexer else []
    mentioned = chat_logic.match_files(m.text, files) if files else []
    if mentioned:                                   # you named a file: remember it for follow-ups
        focus = {"path": mentioned[0], "name": os.path.basename(mentioned[0])}
        FOCUS[m.session_id] = focus

    # "explain everything / all the examples" -> go through the whole file, a few slides at a time
    if focus:
        walk, solve = chat_logic.is_walkthrough(m.text), chat_logic.is_solve(m.text)
        if walk or solve:
            return [], ("walk+solve" if walk and solve else "solve" if solve else "walkthrough"), focus

    # "what is in this file?" / "check it out" -> give the model an outline of the whole file
    if focus and chat_logic.is_overview(m.text):
        outline = await asyncio.to_thread(rag.file_outline, focus["path"])
        if outline:
            return [{"text": o["text"], "source": o["source"], "dist": 0.0} for o in outline], "outline", focus

    followup = chat_logic.is_followup(m.text)
    query, path, mode = m.text, None, "search"
    if focus and (mentioned or followup):           # stay inside the file you are discussing
        path, mode = focus["path"], "focused"
    elif followup:                                  # "explain that again": reuse the previous question
        prev = [x["content"] for x in get_context(m.session_id) if x["role"] == "user"]
        if prev:
            query = prev[-1] + " " + m.text
    max_dist = MAX_DIST_FOLDER if (m.folder_id or path) else MAX_DIST_ALL
    hits = await asyncio.to_thread(rag.search, query, 3, max_dist, m.folder_id, path)
    return hits, mode, focus


def _group(chunks, per_group=3, word_cap=350, max_groups=24):
    """Split a file into groups of ~3 slides (fewer if they are long) so each explanation stays focused."""
    if len(chunks) > per_group * max_groups:
        per_group = -(-len(chunks) // max_groups)
    groups, cur, words = [], [], 0
    for c in chunks:
        n = len(c["text"].split())
        if cur and (len(cur) >= per_group or words + n > word_cap):
            groups.append(cur)
            cur, words = [], 0
        cur.append(c)
        words += n
    if cur:
        groups.append(cur)
    return groups


def _label(group):
    nums, kind = [], "Part"
    for c in group:
        mm = re.search(r"(slide|page)\s+(\d+)", c["source"])
        if mm:
            kind = mm.group(1).capitalize()
            nums.append(int(mm.group(2)))
    if not nums:
        return "Notes"
    a, b = min(nums), max(nums)
    return f"{kind} {a}" if a == b else f"{kind}s {a}-{b}"


def _question_chunks(chunks, cap=8):
    """Slides/pages that look like practice questions, each with the next slide if it is the solution."""
    out = []
    for i, c in enumerate(chunks):
        if chat_logic.looks_like_question(c["text"]):
            nxt = chunks[i + 1] if i + 1 < len(chunks) else None
            sol = nxt if nxt and re.match(r"\s*(solution|sol\b|ans(wer)?\b)", nxt["text"], re.I) else None
            out.append((c, sol))
            if len(out) == cap:
                break
    return out


async def _file_session(m, focus, walk, solve):
    """
    Work through a whole file in order, streamed as one answer:
      walk  -> explain every few slides
      solve -> find the practice questions, pull the relevant theory, solve each step by step
    Uses the stronger "solver" model when it is running, otherwise the main model.
    """
    chunks = await asyncio.to_thread(rag.file_chunks, focus["path"])
    use_solver = await solver_alive()
    mode = "walk+solve" if (walk and solve) else "solve" if solve else "walkthrough"
    done = {"done": True, "sources": [focus["name"]], "matches": [], "mode": mode,
            "focus": focus["name"], "solver": use_solver}
    if not chunks:
        yield sse({"token": "I couldn't find any readable text in that file. It may be made of pictures."})
        yield sse({**done, "stats": {"ttft": 0, "tps": 0, "tokens": 0, "ram_mb": llm_ram_mb()}, "parts": 0})
        return

    parts = []          # each: {"head", "msgs" (None = header only), "max", "temp"}
    if walk:
        for grp in _group(chunks):
            notes = "\n\n".join(f"[{c['source']}]\n{c['text']}" for c in grp)
            parts.append({"head": f"== {_label(grp)} ==", "max": 220, "temp": 0.4, "msgs": [
                {"role": "system", "content": TUTOR_PROMPT},
                {"role": "user", "content": f"Notes:\n{notes}\n\nQuestion: Explain these slides clearly. "
                                            "If they contain an example or a worked solution, explain it step by step."}]})
    if solve:
        questions = _question_chunks(chunks)
        if walk:
            parts.append({"head": "== PRACTICE QUESTIONS ==", "msgs": None})
        if not questions:
            parts.append({"head": "I couldn't find any practice questions in that file. "
                                  "(If they are pictures, I can't read them.)", "msgs": None})
        for n, (c, sol) in enumerate(questions, 1):
            theory = await asyncio.to_thread(rag.search, c["text"][:300], 4, 0.95, None, focus["path"])
            theory = [h for h in theory if h["text"] != c["text"] and h["source"] != c["source"]][:2]
            notes = "\n\n".join(f"[{h['source']}]\n{h['text']}" for h in theory) or "(no other notes found)"
            user = f"Notes (theory from the same lecture):\n{notes}\n\nQuestion [{c['source']}]:\n{c['text']}\n"
            if sol:
                user += f"\nThe next slide [{sol['source']}] shows:\n{' '.join(sol['text'].split()[:150])}\n"
            user += "\nSolve it step by step."
            where = c["source"].split(", ", 1)[-1]
            parts.append({"head": f"== Question {n} ({where}) ==", "max": 450, "temp": 0.2, "msgs": [
                {"role": "system", "content": SOLVER_PROMPT}, {"role": "user", "content": user}]})

    start, first, ntok, full = time.perf_counter(), None, 0, ""
    try:
        for i, part in enumerate(parts, 1):
            head = ("" if i == 1 else "\n\n") + part["head"] + "\n"
            full += head
            yield sse({"token": head, "progress": {"part": i, "of": len(parts)}})
            if part["msgs"] is None:
                continue
            async for tok, _t, _n, _e in stream_reply(part["msgs"], max_tokens=part["max"],
                                                      temperature=part["temp"], solver=True):
                if first is None:
                    first = time.perf_counter() - start
                ntok += 1
                full += tok
                yield sse({"token": tok})
    except (httpx.ConnectError, httpx.ConnectTimeout):
        yield sse({"error": "Model server is not running. Start run_llm.ps1 first.", "done": True})
        return
    except Exception as e:
        yield sse({"error": str(e), "done": True})
        return

    elapsed = time.perf_counter() - start
    gen = max(elapsed - (first or 0), 1e-6)
    save_turn(m.session_id, m.text, full[:600])
    yield sse({**done, "parts": len(parts),
               "stats": {"ttft": round(first or 0, 2), "tps": round(ntok / gen, 1), "tokens": ntok, "ram_mb": llm_ram_mb()}})


@app.post("/chat")
async def chat(m: Msg):
    try:
        hits, mode, focus = await _retrieve(m)
    except Exception as e:
        print(f"[warn] retrieval failed: {e}")
        hits, mode, focus = [], "none", None

    if mode in ("walkthrough", "solve", "walk+solve"):
        return StreamingResponse(
            _file_session(m, focus, walk=mode in ("walkthrough", "walk+solve"), solve=mode in ("solve", "walk+solve")),
            media_type="text/event-stream")

    user_msg = m.text
    if hits:
        notes = "\n\n".join(f"[{h['source']}]\n{h['text']}" for h in hits)
        user_msg = f"Notes:\n{notes}\n\nQuestion: {m.text}"

    messages = (
        [{"role": "system", "content": TUTOR_PROMPT if mode == "outline" else SYSTEM_PROMPT}]
        + get_context(m.session_id)
        + [{"role": "user", "content": user_msg}]
    )

    async def gen():
        reply = ""
        ttft, n, elapsed = 0.0, 0, 0.0
        try:
            async for tok, ttft, n, elapsed in stream_reply(messages, solver=(mode == "outline")):
                reply += tok
                yield sse({"token": tok})
        except (httpx.ConnectError, httpx.ConnectTimeout):
            yield sse({"error": "Model server is not running. Start run_llm.ps1 first.", "done": True})
            return
        except Exception as e:
            yield sse({"error": str(e), "done": True})
            return

        gen_time = max(elapsed - ttft, 1e-6)
        stats = {
            "ttft": round(ttft, 2),
            "tps": round((n - 1) / gen_time, 1) if n > 1 else 0.0,
            "tokens": n,
            "ram_mb": llm_ram_mb(),
        }
        save_turn(m.session_id, m.text, reply)  # save the plain question, not the pasted notes
        yield sse({
            "done": True,
            "stats": stats,
            "sources": sorted({h["source"] for h in hits}),
            "matches": [{"source": h["source"], "dist": h["dist"]} for h in hits],
            "mode": mode,
            "focus": focus["name"] if focus else None,
            **({"prompt": user_msg} if m.debug else {}),
        })

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.post("/reset/{session_id}")
def reset_chat(session_id: str):
    reset(session_id)
    FOCUS.pop(session_id, None)
    return {"ok": True}


# ---------------------------------------------------------------- lecture folders
@app.get("/browse")
def browse(path: str = ""):
    """Folder picker for the app: lists sub-folders (inside the allowed locations only)."""
    _need_indexer()
    try:
        return indexer.browse(path)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/folders")
def folders():
    _need_indexer()
    return {"folders": indexer.list_folders()}


@app.post("/folders")
def add_folder(f: NewFolder):
    """Open a lecture folder: it is learned in the background; poll GET /folders for progress."""
    _need_indexer()
    try:
        return indexer.add_folder(f.path, f.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/folders/{folder_id}")
def delete_folder(folder_id: str):
    _need_indexer()
    try:
        indexer.remove_folder(folder_id)
    except KeyError:
        raise HTTPException(404, "No such folder")
    return {"ok": True}


@app.post("/folders/{folder_id}/scan")
def scan_folder(folder_id: str, force: bool = False):
    _need_indexer()
    if not any(f["id"] == folder_id for f in indexer.list_folders()):
        raise HTTPException(404, "No such folder")
    return {"started": bool(indexer.force_rescan(folder_id)) if force else indexer.enqueue(folder_id)}


@app.get("/files")
def files(folder_id: Optional[str] = None):
    """Every learned file with its chunk count (0 chunks = nothing readable in it)."""
    _need_indexer()
    return {"files": indexer.file_status(folder_id)}


@app.get("/peek")
def peek(name: str):
    """Show how a learned file looks to the assistant, slide by slide, and which slides count as questions."""
    _need_indexer()
    files = indexer.list_files()
    hit = chat_logic.match_files(name + " file", files) or [p for p, n in files if name.lower() in n.lower()]
    if not hit:
        raise HTTPException(404, "No learned file matches that name (try /files).")
    chunks = rag.file_chunks(hit[0])
    return {
        "file": os.path.basename(hit[0]),
        "slides": [{"source": c["source"], "question": chat_logic.looks_like_question(c["text"]),
                    "text": " ".join(c["text"].split()[:60])} for c in chunks],
    }


@app.get("/library")
def library():
    """Alias kept for convenience."""
    return folders()


@app.post("/scan")
def scan_all(force: bool = False):
    """force=true re-reads every file again, even ones that have not changed."""
    _need_indexer()
    return {"queued": indexer.force_rescan() if force else indexer.enqueue_all()}


# ---------------------------------------------------------------- single files and notes
@app.post("/upload")
def upload(file: UploadFile = File(...)):
    if rag is None:
        raise HTTPException(503, "RAG packages not installed")
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".pptx", ".pdf", ".docx", ".txt", ".md"):
        raise HTTPException(400, "Only .pptx, .pdf, .docx, .txt and .md files are supported")
    path = os.path.join(UPLOADS, os.path.basename(file.filename))
    with open(path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return {"file": file.filename, "chunks": rag.ingest(path, file.filename)}


@app.post("/teach")
def teach(n: Note):
    """'remember that the DSA quiz is on Friday' (visible from every lecture folder)"""
    if rag is None:
        raise HTTPException(503, "RAG packages not installed")
    path = os.path.join(UPLOADS, f"note_{abs(hash(n.text))}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(n.text)
    return {"chunks": rag.ingest(path, "your note")}
