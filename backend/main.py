"""
Ilm backend (FastAPI). Normally you do NOT start this directly: run  `py ilm.py`  from the project
folder and it starts the models, this backend and the chat widget together.

Direct start (models already running):   cd backend && uvicorn main:app --host 127.0.0.1 --port 8000

Env vars:
  AUTO_INDEX=0      turn the background folder scanner off
  CHAT_MODEL=main   keep normal chat on the fine-tuned persona model instead of the stronger one
  LLAMA_URL / SOLVER_URL   where the model servers are (defaults 8080 / 8081)

Layout of this file:
  1. app setup          2. helpers (SSE, memory replies)
  3. retrieval          4. long jobs (explain a file, solve its questions, make a file)
  5. routes
"""
import asyncio
import hashlib
import json
import logging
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
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import chat_logic
import memory
import persona_prompt as pp
import slide_images
import tools
import user_memory
from llm import llm_alive, solver_alive, stream_reply
from memory import get_context, reset, save_turn

try:
    import importlib.util

    _missing = [p for p in ("chromadb", "sentence_transformers") if importlib.util.find_spec(p) is None]
    if _missing:
        raise ImportError("missing packages: " + ", ".join(_missing) + " (run: py ilm.py --setup)")
    import rag
    import indexer
except Exception as e:  # missing packages -> chat still works, just without slides
    rag = None
    indexer = None
    print(f"[warn] slide search disabled: {e}")

BASE = os.path.dirname(os.path.abspath(__file__))
UPLOADS = os.path.join(BASE, "uploads")
FRONTEND = os.path.join(os.path.dirname(BASE), "frontend")
os.makedirs(UPLOADS, exist_ok=True)

FOCUS = {}               # session_id -> the file you are currently talking about
LAST_REPLY = {}          # session_id -> full text of the last answer (so "save this" works)
QUIZ_SESSIONS = {}       # session_id -> notes and previous reply for the active quiz
CHAT_MODEL = os.environ.get("CHAT_MODEL", "strong")   # "strong" = use the 3B model for normal chat when it runs

MAX_DIST_ALL = 0.35      # whole-library results need a strong semantic match
MAX_DIST_FOLDER = 0.45   # a selected folder can use a slightly wider match
NOTES_WORD_BUDGET = 1300  # how much slide text goes into one prompt (keeps us inside the 4k-8k context)

ERR_NO_MODEL = "The AI model is not running. Start everything with `py ilm.py`."
logger = logging.getLogger(__name__)


# ================================================================ 1. app setup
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
    if rag is not None:                    # load the slide-search model now, not on the first question
        asyncio.get_running_loop().run_in_executor(None, rag.warm_up)
    if indexer is not None and os.environ.get("AUTO_INDEX", "1") != "0":
        indexer.start_worker()
        task = asyncio.create_task(_auto_scan_loop())
    yield
    if indexer is not None:
        indexer.STOP.set()
    if task:
        task.cancel()


app = FastAPI(title="Ilm", lifespan=lifespan)

# Only Ilm's own frontends may call the API from a browser. With allow_origins=["*"], any website
# open in the browser could read the user's files through this local server.
#   - the widget served from this server and the React dev server (any localhost port)
#   - the Tauri desktop app (tauri://localhost on macOS/Linux, http(s)://tauri.localhost on Windows)
# Extra origins (e.g. a page that embeds the widget): ILM_ALLOWED_ORIGINS="https://a.com,https://b.com"
LOCAL_ORIGINS = r"^(https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?|tauri://localhost|https?://tauri\.localhost)$"
EXTRA_ORIGINS = [o.strip().rstrip("/") for o in os.environ.get("ILM_ALLOWED_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=EXTRA_ORIGINS, allow_origin_regex=LOCAL_ORIGINS,
                   allow_methods=["*"], allow_headers=["*"])


def _host_ok(host: str) -> bool:
    """Accept localhost names and raw IPs (LAN use with --host 0.0.0.0). Rejects other domain names,
    which blocks DNS-rebinding: a website pointing its own domain at 127.0.0.1 to get around CORS."""
    if host.startswith("["):                      # [::1]:8000
        return True
    name = host.rsplit(":", 1)[0].lower() if host.count(":") == 1 else host.lower()
    if name in ("localhost", "testserver") or name.endswith(".localhost"):   # testserver: FastAPI TestClient
        return True
    return bool(re.fullmatch(r"[\d.]+", name) or ":" in name)   # IPv4 or bare IPv6


@app.middleware("http")
async def check_host(request, call_next):
    if not _host_ok(request.headers.get("host", "")):
        return JSONResponse({"detail": "Host not allowed"}, status_code=400)
    return await call_next(request)
if os.path.isdir(FRONTEND):
    app.mount("/ui", StaticFiles(directory=FRONTEND, html=True), name="ui")


class Msg(BaseModel):
    session_id: str
    text: str
    folder_id: Optional[str] = None      # limit answers to one lecture folder
    folder_path: Optional[str] = None    # optionally limit the folder to one nested directory
    file_id: Optional[str] = None        # explicitly selected file from the lecture list
    debug: bool = False                  # also return the exact prompt the model received
    user_id: str = "me"                  # whose long-term memory to use
    model: Optional[str] = None          # "strong" | "main" (default: CHAT_MODEL)
    # The visible conversation the app is on, oldest first: [{"role": "user"|"assistant", "content": ...}].
    # The app sends it because chats can be edited and branched, so the server's own log may be another branch.
    history: Optional[list[dict]] = None


class Note(BaseModel):
    text: str


class NameBody(BaseModel):
    name: str


class NewFolder(BaseModel):
    path: str
    name: Optional[str] = None


# ================================================================ 2. helpers
def llm_ram_mb() -> int:
    """RAM used by the model servers (this is the number for your 'runs in X GB' claim)."""
    total = 0
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            if (p.info["name"] or "").lower().startswith("llama-server"):
                total += p.info["memory_info"].rss
        except Exception:
            pass
    return round(total / 1e6)


def sse(obj) -> str:
    return f"data: {json.dumps(obj)}\n\n"


def stream(gen):
    return StreamingResponse(gen, media_type="text/event-stream")


def _error_stream(message):
    async def gen():
        yield sse({
            "error": message,
            "done": True,
            "mode": "error",
            "sources": [],
            "grounded": False,
        })

    return stream(gen())


def _need_indexer():
    if indexer is None:
        raise HTTPException(503, "RAG packages not installed")


def _empty_stats():
    return {"ttft": 0, "tps": 0, "tokens": 0, "ram_mb": llm_ram_mb()}


def _instant(m, text, mode, files=None):
    """A reply produced by code, not by the model (memory commands): instant and predictable."""
    save_turn(m.session_id, m.text, text)
    LAST_REPLY[m.session_id] = text

    async def gen():
        yield sse({"token": text})
        done = {"done": True, "stats": _empty_stats(), "sources": [], "matches": [], "mode": mode, "focus": None}
        if files is not None:
            done["files"] = files
        yield sse(done)
    return stream(gen())


def _forget(uid, fragment):
    n = memory.delete_facts(uid, fragment)
    if n:
        return n
    sig = {w for w in re.findall(r"[a-z]+", fragment.lower()) if len(w) > 3}
    if not sig:
        return 0
    need = 1 if len(sig) <= 2 else 2
    gone = 0
    for f in memory.list_facts(uid):
        if len(sig & set(re.findall(r"[a-z]+", f["text"].lower()))) >= need:
            gone += memory.delete_fact_id(uid, f["id"])
    return gone


def _memory_reply(event, uid):
    kind, val = event
    facts = memory.list_facts(uid)
    if kind == "name_q":
        name = next((f["text"].split(":", 1)[1].strip() for f in facts if f["text"].startswith("Name:")), None)
        return f"Your name is {name}." if name else "You haven't told me your name yet. Say \"my name is ...\" and I'll remember it."
    if kind == "recall":
        if not facts:
            return "I don't know anything about you yet. Tell me your name, or say \"remember that ...\"."
        return "Here's what I remember about you:\n" + "\n".join(f"- {f['text']}" for f in facts)
    if kind == "forget_all":
        return f"Done, I've forgotten everything about you ({memory.clear_facts(uid)} things)."
    if kind == "forget":
        n = _forget(uid, val)
        return f"Okay, I forgot {n} thing{'s' if n != 1 else ''} about \"{val}\"." if n else f"I don't have anything stored about \"{val}\"."
    if kind == "remember":
        memory.add_fact(uid, val)
        return f"Got it, I'll remember: {val}"
    if kind == "rename":
        try:
            return f"Done. From now on I'm {pp.set_name(val)}."
        except ValueError as e:
            return str(e)
    if kind == "refuse":
        return "I won't store passwords, ID numbers or card details. Anything else, just say \"remember that ...\"."
    return None


def _facts(uid):
    return [f["text"] for f in memory.list_facts(uid)]


def _slide_ref(source):
    """'Lecture 5.pptx, slide 7' -> 'Slide 7 of Lecture 5.pptx'"""
    name, _, loc = source.rpartition(", ")
    return f"{loc.capitalize()} of {name}" if name else source


def _numbers(hits):
    """Number each distinct source in the order it appears: these are the [1], [2] the model cites inline."""
    order = {}
    for h in hits:
        order.setdefault(h["source"], len(order) + 1)
    return order


def _notes_block(hits, budget=NOTES_WORD_BUDGET):
    """Slides as clearly separated, numbered blocks the model can cite as [n]. Stops at the word budget."""
    out, used, num = [], 0, _numbers(hits)
    for h in hits:
        words = h["text"].split()
        if used and used + len(words) > budget:
            break
        words = words[: max(60, budget - used)]
        used += len(words)
        title = f" - {h['title']}" if h.get("title") else ""
        out.append(f"### [{num[h['source']]}] {_slide_ref(h['source'])}{title}\n{' '.join(words)}")
    return "\n\n".join(out)


def _citations(hits):
    """The reference list under a reply: number, source label, and what the app needs to open the slide."""
    out = []
    for source, n in _numbers(hits).items():
        path = next((h.get("path") for h in hits if h["source"] == source and h.get("path")), None)
        mm = re.search(r"^(.*), (?:slide|page) (\d+)$", source)
        out.append({"n": n, "source": source, "file": mm.group(1) if mm else source,
                    "num": int(mm.group(2)) if mm else None,
                    "fid": rag.file_id(path) if (rag is not None and path) else None})
    return out


def _slide_refs(hits, focus):
    """What the widget needs to open cited slides: which file + slide number each source is."""
    if rag is None:
        return {}
    slides, seen = [], set()
    for h in hits:
        mm = re.search(r"^(.*), (?:slide|page) (\d+)$", h["source"])
        if mm and h.get("path") and h["source"] not in seen:
            seen.add(h["source"])
            slides.append({"source": h["source"], "file": mm.group(1), "num": int(mm.group(2)),
                           "fid": rag.file_id(h["path"])})
    refs = {"slides": slides}
    if focus:
        refs["focus_file"] = {"name": focus["name"], "fid": rag.file_id(focus["path"])}
    return refs


def _turns(m, n_turns=6):
    """The conversation so far: the branch the app is showing when it sent one, else the server's log."""
    if m.history is not None:
        turns = [{"role": t.get("role"), "content": str(t.get("content") or "")} for t in m.history
                 if t.get("role") in ("user", "assistant") and t.get("content")]
        return turns[-n_turns * 2:]
    return get_context(m.session_id, n_turns=n_turns)


def _history(m, with_notes):
    """Recent turns. When slides are attached, keep history short so the slides get the context space."""
    turns = _turns(m, n_turns=3 if with_notes else 6)
    cap = 600 if with_notes else 1500
    return [{"role": t["role"], "content": t["content"][:cap]} for t in turns]


def _quiz_question(reply):
    """Extract the pending question from a quiz turn, if it has a result plus a next question."""
    match = re.search(r"\*\*Next question:\*\*\s*(.+)\s*$", reply, re.I | re.S)
    return match.group(1).strip() if match else reply.strip()


# ================================================================ 3. retrieval
def _focus_for(m, files):
    """Which file is this conversation about? (named in this message, or remembered from before)"""
    focus = FOCUS.get(m.session_id)
    mentioned = chat_logic.match_files(m.text, files) if files else []
    if not mentioned and files and chat_logic.wants_latest(m.text):   # "my latest slides" -> newest file
        newest = chat_logic.latest_file(m.text, files)
        if newest:
            mentioned = [newest]
    if mentioned:
        focus = {"path": mentioned[0], "name": os.path.basename(mentioned[0])}
        FOCUS[m.session_id] = focus
    return focus, mentioned


def _file_listing_reply(text, files):
    """Answer file inventory questions from the selected scope, not from slide content."""
    file_terms = r"(?:files?|ppts?|pptx?|pdfs?|powerpoints?|presentations?|documents?|lectures?)"
    if not re.search(rf"\b{file_terms}\b", text, re.I):
        return None

    asks_by_name = re.search(
        rf"\b(?:file names?|filenames?|names?\s+(?:of|for)\s+(?:(?:all|the|my)\s+)?{file_terms})\b",
        text,
        re.I,
    )
    asks_to_list = re.search(
        rf"\b(?:list|show|enumerate)\s+(?:(?:me|all|the|my|every|these|those)\s+)*\b{file_terms}\b",
        text,
        re.I,
    )
    asks_what_is_present = re.search(
        rf"\b(?:what|which)\s+(?:(?:are|is)\s+)?(?:(?:the|all|any|my)\s+)?\b{file_terms}\b"
        r".*\b(?:in|inside|within|under|here|there|folder|directory|available)\b",
        text,
        re.I,
    )
    asks_all = re.search(rf"\b(?:all|every)\s+(?:of\s+)?(?:the\s+)?\b{file_terms}\b", text, re.I)
    if not (asks_by_name or asks_to_list or asks_what_is_present or asks_all):
        return None

    lecture_request = bool(re.search(r"\blectures?\b", text, re.I))
    wants_powerpoint = bool(re.search(r"\b(?:ppts?|pptx?|powerpoints?|presentations?)\b", text, re.I))
    wants_pdf = bool(re.search(r"\bpdfs?\b", text, re.I))
    extensions = {".ppt", ".pptx", ".pdf"} if lecture_request else None
    if wants_powerpoint or wants_pdf:
        extensions = set()
        if wants_powerpoint:
            extensions.update((".ppt", ".pptx"))
        if wants_pdf:
            extensions.add(".pdf")

    selected = sorted(
        [
            (path, name)
            for path, name in files
            if extensions is None or os.path.splitext(path)[1].lower() in extensions
        ],
        key=lambda item: (item[1].casefold(), item[0].casefold()),
    )
    if not selected:
        kind = "lecture files" if lecture_request else "requested files" if extensions else "files"
        return f"No {kind} are indexed in this folder yet.", []

    if lecture_request:
        heading = "Lecture files"
    elif extensions == {".pdf"}:
        heading = "PDF files"
    elif extensions == {".ppt", ".pptx"}:
        heading = "PowerPoint files"
    else:
        heading = "Files"
    reply = f"{heading} in this folder:\n" + "\n".join(f"- {name}" for _, name in selected)
    entries = []
    if lecture_request or wants_powerpoint or wants_pdf:
        entries = [
            {"name": name, "fid": rag.file_id(path), "kind": os.path.splitext(name)[1][1:].upper()}
            for path, name in selected
            if rag is not None and os.path.splitext(path)[1].lower() in (".ppt", ".pptx", ".pdf")
        ]
    return reply, entries


async def _retrieve(m, focus, mentioned, scope_paths=None):
    """Decide which slides to show the model. Returns (hits, mode, focus)."""
    if rag is None or (chat_logic.is_smalltalk(m.text) and not mentioned):
        return [], "none", focus

    if focus:
        nums = chat_logic.slide_numbers(m.text)
        if nums:
            hits = await asyncio.to_thread(rag.slides, focus["path"], nums, 0)
            return (hits, "slides", focus) if hits else ([], "missing_slide", focus)
        walk, solve = chat_logic.is_walkthrough(m.text), chat_logic.is_solve(m.text)
        if walk or solve:
            return [], ("walk+solve" if walk and solve else "solve" if solve else "walkthrough"), focus
        if chat_logic.is_overview(m.text):                   # "what is in this file?" -> outline of the file
            outline = await asyncio.to_thread(rag.file_outline, focus["path"])
            if outline:
                return [{**o, "dist": 0.0} for o in outline], "outline", focus

    followup = chat_logic.is_followup(m.text)
    query, path, mode = m.text, None, "search"
    if focus and (mentioned or followup):                    # stay inside the file you are discussing
        path, mode = focus["path"], "focused"
    if followup:                                             # "explain that again": add the previous question
        prev = [x["content"] for x in _turns(m) if x["role"] == "user"]
        if prev:
            query = prev[-1] + " " + m.text
    max_dist = MAX_DIST_FOLDER if (m.folder_id or path) else MAX_DIST_ALL
    hits = await asyncio.to_thread(
        rag.search, query, 4, max_dist, m.folder_id, path, scope_paths
    )
    if hits and (path or m.folder_id):                       # examples usually continue on the next slide
        hits = await asyncio.to_thread(rag.with_neighbours, hits, 6)
    if hits and not focus:                                   # remember the file, so "explain slide 3" works next
        FOCUS[m.session_id] = focus = {"path": hits[0]["path"], "name": os.path.basename(hits[0]["path"])}
    return hits, mode, focus


# ================================================================ 4. long jobs
def _group(chunks, per_group=3, word_cap=380, max_groups=24):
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
    label = f"{kind} {a}" if a == b else f"{kind}s {a}-{b}"
    titles = [c.get("title") for c in group if c.get("title")]
    return f"{label}: {titles[0]}" if titles else label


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


STYLES = {   # style -> (system prompt, task, max tokens, temperature)
    "explain": (pp.TUTOR_PROMPT, "Explain these slides.", 520, 0.3),
    "notes": (pp.NOTES_PROMPT, "Write study notes for these slides.", 520, 0.3),
    "cheatsheet": (pp.NOTES_PROMPT, "Write a very short cheat sheet for these slides: only key definitions and formulas, as bullets.", 260, 0.2),
    "quiz": (pp.NOTES_PROMPT, "Write 3 quiz questions with short answers based only on these slides. Format each as '**Q:** question' on one line and '**A:** answer' on the next.", 420, 0.4),
}


def _group_parts(chunks, style):
    system, task, max_tokens, temp = STYLES[style]
    parts = []
    for grp in _group(chunks):
        notes = _notes_block([{**c, "dist": 0} for c in grp], budget=10_000)
        parts.append({"label": _label(grp), "max": max_tokens, "temp": temp, "msgs": [
            {"role": "system", "content": system},
            {"role": "user", "content": f"Slides:\n{notes}\n\nTask: {task}"}]})
    return parts


async def _solve_parts(chunks, focus):
    questions = _question_chunks(chunks)
    if not questions:
        return [{"label": None, "static": "I couldn't find any practice questions in that file. "
                                           "(If they are pictures, I can't read them.)", "msgs": None}]
    parts = []
    for n, (c, sol) in enumerate(questions, 1):
        theory = await asyncio.to_thread(rag.search, c["text"][:300], 4, 0.95, None, focus["path"])
        theory = [h for h in theory if h["text"] != c["text"] and h["source"] != c["source"]][:2]
        notes = _notes_block(theory, budget=500) or "(no other slides found)"
        user = f"Theory from the same lecture:\n{notes}\n\nQuestion [{_slide_ref(c['source'])}]:\n{c['text']}\n"
        if sol:
            user += f"\nThe next slide [{_slide_ref(sol['source'])}] shows:\n{' '.join(sol['text'].split()[:150])}\n"
        user += "\nSolve it step by step."
        where = c["source"].split(", ", 1)[-1]
        parts.append({"label": f"Question {n} ({where})", "max": 600, "temp": 0.2, "msgs": [
            {"role": "system", "content": pp.SOLVER_PROMPT}, {"role": "user", "content": user}]})
    return parts


async def _run_parts(parts, acc, start):
    """Run the parts one after another with the stronger model, streaming Markdown as we go."""
    for i, part in enumerate(parts, 1):
        sep = "" if i == 1 else "\n\n"
        if part.get("label"):
            head = f"{sep}## {part['label']}\n\n"
        elif part.get("static"):
            head = sep + part["static"] + "\n"
        else:
            head = ""
        acc["text"] += head
        yield sse({"token": head, "progress": {"part": i, "of": len(parts)}})
        if not part.get("msgs"):
            continue
        async for tok, _t, _n, _e in stream_reply(part["msgs"], max_tokens=part["max"],
                                                  temperature=part["temp"], solver=True):
            if acc["first"] is None:
                acc["first"] = time.perf_counter() - start
            acc["ntok"] += 1
            acc["text"] += tok
            yield sse({"token": tok})
        acc["text"] += "\n"


def _new_acc():
    return {"text": "", "ntok": 0, "first": None}, time.perf_counter()


def _stats(acc, start):
    elapsed = time.perf_counter() - start
    gen = max(elapsed - (acc["first"] or 0), 1e-6)
    return {"ttft": round(acc["first"] or 0, 2), "tps": round(acc["ntok"] / gen, 1),
            "tokens": acc["ntok"], "ram_mb": llm_ram_mb()}


async def _guard(gen):
    """Turn model-server failures into a friendly error event instead of a broken stream."""
    try:
        async for ev in gen:
            yield ev
    except (httpx.ConnectError, httpx.ConnectTimeout):
        yield sse({"error": ERR_NO_MODEL, "done": True})
    except Exception:
        logger.exception("Chat response stream failed")
        yield sse({
            "error": "Ilm couldn't finish that response. Please try again.",
            "done": True,
        })


async def _file_session(m, focus, walk, solve):
    """Work through a whole file: explain every few slides and/or solve its practice questions."""
    chunks = await asyncio.to_thread(rag.file_chunks, focus["path"])
    mode = "walk+solve" if (walk and solve) else "solve" if solve else "walkthrough"
    done = {"done": True, "sources": [focus["name"]], "matches": [], "mode": mode,
            "focus": focus["name"], "solver": await solver_alive(), **_slide_refs([], focus)}
    if not chunks:
        yield sse({"token": "I couldn't find any readable text in that file. It may be made of pictures."})
        yield sse({**done, "stats": _empty_stats(), "parts": 0})
        return

    parts = _group_parts(chunks, "explain") if walk else []
    if solve:
        if walk:
            parts.append({"label": "Practice questions", "msgs": None})
        parts += await _solve_parts(chunks, focus)

    acc, start = _new_acc()
    async for ev in _run_parts(parts, acc, start):
        yield ev
    save_turn(m.session_id, m.text, acc["text"][:600])
    LAST_REPLY[m.session_id] = acc["text"]
    yield sse({**done, "parts": len(parts), "stats": _stats(acc, start)})


KIND_TITLES = {"notes": "Study notes", "solutions": "Solutions", "quiz": "Quiz", "cheatsheet": "Cheat sheet"}


async def _doc_session(m, focus, req, scope_paths=None):
    """Make a file: the model writes the content, tools.write_file saves it into the outputs folder."""
    fmt, kind = req["fmt"], req["kind"]
    done = {"done": True, "sources": [], "matches": [], "mode": "file", "focus": focus["name"] if focus else None,
            **_slide_refs([], focus)}
    acc, start = _new_acc()

    use_last = req["wants_last"] or (focus is None and chat_logic.refers_to_last_reply(m.text))
    if use_last:                                              # "save this as notes.md"
        body = LAST_REPLY.get(m.session_id)
        if not body:
            yield sse({"token": "There's nothing to save yet. Ask me something first, then say \"save this as notes.md\"."})
            yield sse({**done, "stats": _stats(acc, start)})
            return
        title = req["name"] or "Saved reply"
    elif focus and rag is not None:                           # notes / quiz / solutions from a lecture file
        chunks = await asyncio.to_thread(rag.file_chunks, focus["path"])
        if not chunks:
            yield sse({"token": "I couldn't find any readable text in that file. It may be made of pictures."})
            yield sse({**done, "stats": _stats(acc, start)})
            return
        parts = (await _solve_parts(chunks, focus)) if kind == "solutions" else _group_parts(chunks, kind if kind in STYLES else "notes")
        yield sse({"token": f"_Writing your {fmt} file ({len(parts)} parts)..._\n\n"})
        async for ev in _run_parts(parts, acc, start):
            yield ev
        body = acc["text"]
        title = f"{KIND_TITLES[kind]} - {os.path.splitext(focus['name'])[0]}"
    else:                                                      # a document or code file from a request
        is_code = fmt in tools.CODE_EXT
        instruction = re.sub(r"^\s*(please\s+)?(can you\s+)?", "", m.text, flags=re.I)
        user = instruction
        if rag is not None and not is_code:
            hits = await asyncio.to_thread(
                rag.search, m.text, 3, MAX_DIST_ALL, m.folder_id, None, scope_paths
            )
            if hits:
                user = f"Slides (use them if relevant):\n{_notes_block(hits)}\n\nRequest: {instruction}"
        msgs = [{"role": "system", "content": pp.CODER_PROMPT if is_code else pp.WRITER_PROMPT},
                {"role": "user", "content": user}]
        yield sse({"token": f"_Writing your {fmt} file..._\n\n"})
        async for ev in _run_parts([{"label": None, "msgs": msgs, "max": 900, "temp": 0.3}], acc, start):
            yield ev
        body = acc["text"]
        title = req["name"] or re.sub(r"[^\w ]+", "", instruction)[:50].strip() or "Document"
        h1 = re.match(r"\s*#\s+(.+)", body)                  # use the document's own title when it has one
        if h1 and not req["name"] and not is_code:
            title, body = h1.group(1).strip(), body[h1.end():]

    try:
        path = await asyncio.to_thread(tools.write_file, fmt, title, body, req["name"])
    except Exception as e:
        yield sse({"error": f"Could not make the file: {e}", "done": True})
        return
    note = " (PDF isn't supported yet, so this is a Word file. Open it and use Save As > PDF.)" if req["pdf"] else ""
    save_turn(m.session_id, m.text, f"[created file {os.path.basename(path)}]")
    yield sse({"token": f"\n\n**Saved:** `{os.path.basename(path)}`{note}\n"})
    yield sse({**done, "file": path, "filename": os.path.basename(path), "stats": _stats(acc, start)})


async def _answer(m, uid, hits, mode, focus, quiz_state=None):
    """A normal reply, grounded in the slides when we found any."""
    strong = (m.model or CHAT_MODEL) == "strong" and await solver_alive()
    if quiz_state is not None:
        notes = quiz_state["notes"] or _notes_block(hits)
        if quiz_state["awaiting_topic"]:
            system = pp.with_facts(pp.QUIZ_PROMPT, _facts(uid))
            user_msg = m.text
        elif quiz_state["previous_reply"]:
            question = _quiz_question(quiz_state["previous_reply"])
            material = f"Lecture material:\n\n{notes}\n\n---\n" if notes else ""
            if chat_logic.is_quiz_skip(m.text):
                system = pp.with_facts(pp.QUIZ_REVEAL_PROMPT, _facts(uid))
                user_msg = (
                    f"Quiz topic: {quiz_state['topic']}\n{material}"
                    f"Current quiz question: {question}\n"
                    f"The learner's reply is: {m.text}\n"
                    "Give the actual answer to the current question, then one different next question."
                )
            else:
                system = pp.with_facts(pp.QUIZ_PROMPT, _facts(uid))
                user_msg = (
                    f"Quiz topic: {quiz_state['topic']}\n{material}"
                    f"Current quiz question: {question}\n"
                    f"The learner's answer is: {m.text}\n"
                    "Work the answer out step by step from the lecture material before you grade it. "
                    "Address them directly: say whether this answer is correct and why, then ask one new question "
                    "about a different idea from the material; never repeat the current question. "
                    "Do not describe the learner in third person."
                )
        else:
            system = pp.with_facts(pp.QUIZ_PROMPT, _facts(uid))
            user_msg = (
                f"Lecture material:\n\n{notes}\n\n---\nStudent's message: {m.text}\n"
                "This is the start of the quiz. Nothing has been answered yet, so do not grade anything. "
                "Ask exactly one clear question that can be answered from the lecture material above, "
                "and cite the material it comes from, like [1]."
                if notes else m.text
            )
        use_solver, max_tokens, temp = bool(notes) or strong, 500, 0.4
    elif hits:
        system = pp.with_facts(pp.TUTOR_PROMPT if mode == "outline" else pp.STUDY_PROMPT, _facts(uid))
        task = ("List what this file covers as a short outline, one bullet per topic, then offer to explain any of them."
                if mode == "outline" else m.text)
        user_msg = (f"Lecture slides:\n\n{_notes_block(hits)}\n\n---\nStudent's question: {task}\n\n"
                    "Cite the numbered slides inline, like a research paper: end each sentence that uses a slide "
                    "with its number in square brackets, e.g. [1] or [2][3].")
        use_solver, max_tokens, temp = True, 900, 0.3
    else:
        system = pp.with_facts(pp.CHAT_PROMPT_STRONG if strong else pp.SYSTEM_PROMPT, _facts(uid))
        user_msg, use_solver, max_tokens, temp = m.text, strong, 600, 0.5
    messages = [{"role": "system", "content": system}] + _history(m, bool(hits) or bool(quiz_state and quiz_state.get("notes"))) + \
               [{"role": "user", "content": user_msg}]

    reply, ttft, n, elapsed = "", 0.0, 0, 0.0
    async for tok, ttft, n, elapsed in stream_reply(messages, max_tokens=max_tokens, temperature=temp, solver=use_solver):
        reply += tok
        yield sse({"token": tok})

    cited_hits = quiz_state["hits"] if (quiz_state is not None and quiz_state.get("hits")) else hits
    marked = _cite_inline(reply, cited_hits)
    marked_changed = marked != reply
    reply = marked
    if quiz_state is not None:
        quiz_state["previous_reply"] = reply
    cited = quiz_state["hits"] if (quiz_state is not None and quiz_state.get("hits")) else hits
    sources = (
        quiz_state.get("sources", [])
        if quiz_state is not None and quiz_state.get("notes")
        else list(dict.fromkeys(h["source"] for h in hits))
    )
    gen_time = max(elapsed - ttft, 1e-6)
    save_turn(m.session_id, m.text, reply)  # save the plain question, not the pasted slides
    LAST_REPLY[m.session_id] = reply
    yield sse({
        "done": True,
        "stats": {"ttft": round(ttft, 2), "tps": round((n - 1) / gen_time, 1) if n > 1 else 0.0,
                  "tokens": n, "ram_mb": llm_ram_mb()},
        "sources": sources,
        "grounded": (
            None
            if chat_logic.is_smalltalk(m.text)
            and not (quiz_state and quiz_state.get("notes"))
            else bool(hits) or bool(quiz_state and quiz_state.get("notes"))
        ),
        "matches": [{"source": h["source"], "dist": h.get("dist", 0)} for h in hits],
        "mode": mode,
        "focus": focus["name"] if focus else None,
        "solver": use_solver,
        **_slide_refs(cited, focus),
        "citations": _citations(cited),
        **({"text": reply} if marked_changed else {}),
        **({"prompt": system + "\n\n--------\n" + user_msg} if m.debug else {}),
    })


_WORD = re.compile(r"[a-z][a-z0-9]{3,}")
_STOP = set("this that with from have will what when which their there these those then than into your more "
            "also such each been were they them only some most other about would could should using used".split())


def _cite_inline(reply, hits):
    """If the model cited nothing, add [n] after each paragraph to the slide it overlaps most (like a paper)."""
    if not hits or re.search(r"\[\d+\]", reply):
        return reply
    nums = _numbers(hits)
    words = {}
    for h in hits:
        words.setdefault(h["source"], set()).update(w for w in _WORD.findall(h["text"].lower()) if w not in _STOP)
    out, fence = [], False
    for para in reply.split("\n\n"):
        if para.lstrip().startswith(("```", "$$", "\\[")) or para.count("```") % 2:
            fence ^= para.count("```") % 2 == 1
            out.append(para)
            continue
        mine = {w for w in _WORD.findall(para.lower()) if w not in _STOP}
        best, score = None, 0
        for source, ws in words.items():
            common = len(mine & ws)
            if common > score:
                best, score = source, common
        if not fence and best and score >= 3 and len(mine) >= 5 and not para.rstrip().endswith(":"):
            para = para.rstrip() + f" [{nums[best]}]"
        out.append(para)
    return "\n\n".join(out)


QUIZ_ASK_TOPIC = "Sure! What should I quiz you on?"


def _plain(text):
    return re.sub(r"\s+", " ", re.sub(r"\[\d+\]", "", text or "")).strip()


def _follow_branch(m):
    """Chats can be edited and branched, so per-chat server state must match the branch the app sent."""
    if m.history is None:
        return
    sid = m.session_id
    if not m.history:                                       # a fresh start (or an edit of the first message)
        for state in (QUIZ_SESSIONS, FOCUS, LAST_REPLY):
            state.pop(sid, None)
        return
    quiz = QUIZ_SESSIONS.get(sid)
    if quiz is None:
        return
    users = [t.get("content", "") for t in m.history if t.get("role") == "user"]
    if not any(chat_logic.is_quiz_request(u) for u in users):
        QUIZ_SESSIONS.pop(sid, None)                        # this branch never started a quiz
        return
    last_bot = next((t.get("content", "") for t in reversed(m.history) if t.get("role") == "assistant"), "")
    quiz["awaiting_topic"] = _plain(last_bot).startswith(QUIZ_ASK_TOPIC)
    quiz["previous_reply"] = "" if quiz["awaiting_topic"] else last_bot


def _quiz_sample(chunks, focus, budget=900):
    """Slides spread evenly over a whole file (skipping near-empty ones), so a quiz covers the lecture."""
    chunks = [c for c in chunks if len(c["text"].split()) >= 12] or chunks
    if not chunks:
        return []
    step = max(1, len(chunks) // 8)
    picked = chunks[::step][:8]
    per = max(60, budget // max(1, len(picked)))
    return [{**c, "text": " ".join(c["text"].split()[:per]), "path": focus["path"], "dist": 0.0} for c in picked]


# ================================================================ 5. routes: chat
@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/ui/") if os.path.isdir(FRONTEND) else {"ilm": "backend running", "docs": "/docs"}


@app.get("/health")
async def health():
    return {
        "backend": True,
        "llm": await llm_alive(),
        "solver": await solver_alive(),
        "rag": rag is not None,
        "indexing": bool(indexer and any(f["state"] in ("queued", "indexing") for f in indexer.list_folders())),
    }


@app.post("/chat")
async def chat(m: Msg):
    uid = m.user_id or "me"
    scope_path = None
    if m.folder_path:
        if not m.folder_id or indexer is None:
            raise HTTPException(400, "A source folder is required for subfolder scope.")
        try:
            scope_path = indexer.validate_scope(m.folder_id, m.folder_path)
        except ValueError as e:
            raise HTTPException(400, str(e))

    _follow_branch(m)

    # 1) memory commands: handled by code, not by the model
    events = user_memory.extract(m.text)
    if events and events[0][0] != "fact":
        reply = _memory_reply(events[0], uid)
        if reply:
            return _instant(m, reply, "memory")
    for kind, val in events:                                # quietly learn facts like your name
        if kind == "fact":
            memory.add_fact(uid, val)

    # 2) which file are we talking about?  3) is this a "make me a file" request?
    files = indexer.list_files(m.folder_id, scope_path) if indexer else []
    scoped_paths = [path for path, _ in files] if scope_path else None
    previous_focus = FOCUS.get(m.session_id)
    if previous_focus and previous_focus["path"] not in {path for path, _ in files}:
        FOCUS.pop(m.session_id, None)
    focus, mentioned = _focus_for(m, files)
    if m.file_id:
        selected = next(
            ((path, name) for path, name in files if rag and rag.file_id(path) == m.file_id),
            None,
        )
        if selected is None:
            raise HTTPException(400, "That lecture is not available in the selected folder.")
        focus = {"path": selected[0], "name": selected[1]}
        FOCUS[m.session_id] = focus
        mentioned = [selected[0]]
    listing = _file_listing_reply(m.text, files)
    if listing is not None:
        reply, listed_files = listing
        return _instant(m, reply, "file_list", files=listed_files)
    if m.session_id in QUIZ_SESSIONS and chat_logic.is_quiz_stop(m.text):
        QUIZ_SESSIONS.pop(m.session_id, None)
        return _instant(m, "Quiz ended. Start another any time by asking me to quiz you.", "quiz")
    req = tools.parse_request(m.text, [n for _, n in files])
    if req:
        return stream(_guard(_doc_session(m, focus, req, scoped_paths)))

    if chat_logic.is_quiz_request(m.text):
        topic = chat_logic.quiz_topic(m.text)
        QUIZ_SESSIONS[m.session_id] = {
            "notes": "",
            "sources": [],
            "hits": [],
            "previous_reply": "",
            "topic": topic,
            "awaiting_topic": not bool(topic),
        }
    quiz_state = QUIZ_SESSIONS.get(m.session_id)

    if (
        chat_logic.HAS_EXT.search(m.text)
        and not mentioned
        and chat_logic.needs_course_context(m.text)
    ):
        return _instant(
            m,
            "I couldn't find that file in your indexed library. Check the filename or select it from Files.",
            "no_sources",
        )

    # 4) explain / solve a whole file, or a normal answer
    requested_slides = chat_logic.slide_numbers(m.text)
    requires_course_context = bool(
        mentioned
        or m.folder_id
        or m.file_id
        or chat_logic.needs_course_context(m.text)
        or (focus and chat_logic.is_followup(m.text))
    )
    quiz_start = chat_logic.is_quiz_request(m.text)
    if quiz_start and quiz_state is not None and quiz_state["awaiting_topic"] and not mentioned:
        return _instant(m, QUIZ_ASK_TOPIC + " Name a lecture or a topic, or say "
                           "**my latest slides**.", "quiz")
    try:
        if quiz_start and mentioned and focus and rag is not None:   # "quiz me on my latest slides"
            hits, mode = _quiz_sample(await asyncio.to_thread(rag.file_chunks, focus["path"]), focus), "quiz"
        elif quiz_start and not (quiz_state and quiz_state["topic"]):  # bare "quiz me": ask for a topic first
            hits, mode = [], "none"
        else:
            hits, mode, focus = await _retrieve(m, focus, mentioned, scoped_paths)
    except Exception:
        logger.exception("Course retrieval failed")
        if requires_course_context:
            return _error_stream(
                "I couldn't search your course files just now. Check the library and try again."
            )
        hits, mode = [], "none"

    if quiz_state is not None and not quiz_state["notes"] and hits:
        quiz_state["notes"] = _notes_block(hits)
        quiz_state["sources"] = list(dict.fromkeys(h["source"] for h in hits))
        quiz_state["hits"] = hits
    if quiz_state is not None and quiz_state["awaiting_topic"]:
        if not chat_logic.is_quiz_request(m.text):
            quiz_state["topic"] = m.text
        if hits or not chat_logic.is_quiz_request(m.text):
            quiz_state["awaiting_topic"] = False
            quiz_state["previous_reply"] = ""

    if mode in ("walkthrough", "solve", "walk+solve"):
        return stream(_guard(_file_session(m, focus, walk=mode != "solve", solve=mode != "walkthrough")))
    if mode == "missing_slide":
        requested = ", ".join(map(str, requested_slides))
        label = "slide" if len(requested_slides) == 1 else "slides"
        return _instant(m, f"I couldn't find {label} {requested} in {focus['name']}.", "missing_slide")
    if not hits and requires_course_context and quiz_state is None:
        return _instant(
            m,
            "I couldn't find matching course material in the indexed files. Check that the right folder "
            "is selected and indexing is complete, or ask me to answer from general knowledge.",
            "no_sources",
        )
    return stream(_guard(_answer(m, uid, hits, mode, focus, quiz_state)))


@app.post("/reset/{session_id}")
def reset_chat(session_id: str):
    reset(session_id)
    FOCUS.pop(session_id, None)
    LAST_REPLY.pop(session_id, None)
    QUIZ_SESSIONS.pop(session_id, None)
    return {"ok": True}


# ---------------------------------------------------------------- slide previews
def _file_for(fid):
    _need_indexer()
    path = rag.path_for_id(fid)
    if not path or not os.path.isfile(path):
        raise HTTPException(404, "That file is not in your library any more.")
    return path


@app.get("/slide/{fid}/{num}/info")
async def slide_info(fid: str, num: int):
    """Text + title of one slide/page, how many there are, and whether a picture can be shown."""
    path = await asyncio.to_thread(_file_for, fid)
    chunks = await asyncio.to_thread(rag.file_chunks, path)
    nums = sorted({c["num"] for c in chunks if c.get("num")})
    here = [c for c in chunks if c.get("num") == num]
    kind = "page" if path.lower().endswith(".pdf") else "slide"
    return {
        "file": os.path.basename(path), "fid": fid, "num": num, "kind": kind,
        "count": max(nums) if nums else 0,
        "title": here[0]["title"] if here else "",
        "text": "\n\n".join(c["text"] for c in here),
        "image": path.lower().endswith((".pdf", ".pptx")),
        # False = a .pptx drawn by Ilm itself (no PowerPoint/LibreOffice): close to the slide, not exact
        "exact": path.lower().endswith(".pdf") or slide_images.exact_render(),
    }


@app.get("/slide/{fid}/{num}.png")
async def slide_png(fid: str, num: int):
    """Picture of one slide/page (rendered once, then cached). First open of a big deck takes a few seconds."""
    path = await asyncio.to_thread(_file_for, fid)
    png = await asyncio.to_thread(slide_images.render, path, num)
    if not png:
        raise HTTPException(404, "This slide can't be shown as a picture on this PC.")
    return FileResponse(png, media_type="image/png", headers={"Cache-Control": "max-age=86400"})


# ---------------------------------------------------------------- assistant name
@app.get("/settings/name")
def get_name():
    return {"name": pp.NAME}


@app.post("/settings/name")
def set_name(b: NameBody):
    try:
        return {"name": pp.set_name(b.name)}
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---------------------------------------------------------------- long-term memory
@app.get("/memory")
def get_memory(user_id: str = "me"):
    return {"facts": memory.list_facts(user_id)}


@app.post("/memory")
def add_memory(n: Note, user_id: str = "me"):
    if user_memory.SENSITIVE.search(n.text):
        raise HTTPException(400, "I won't store passwords, ID numbers or card details.")
    return {"added": memory.add_fact(user_id, n.text)}


@app.delete("/memory/{fact_id}")
def delete_memory(fact_id: int, user_id: str = "me"):
    if not memory.delete_fact_id(user_id, fact_id):
        raise HTTPException(404, "No such memory")
    return {"ok": True}


@app.delete("/memory")
def clear_memory(user_id: str = "me"):
    return {"cleared": memory.clear_facts(user_id)}


# ---------------------------------------------------------------- files the assistant made
@app.get("/outputs")
def outputs():
    return {"folder": tools.OUTPUT_DIR, "files": tools.list_outputs()}


@app.get("/outputs/{name}")
def get_output(name: str):
    safe = os.path.basename(name)
    path = os.path.join(tools.OUTPUT_DIR, safe)
    if safe != name or not os.path.isfile(path):
        raise HTTPException(404, "No such file")
    return FileResponse(path, filename=safe)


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


@app.get("/library")
def library():
    """Alias kept for convenience."""
    return folders()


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


@app.post("/scan")
def scan_all(force: bool = False):
    """force=true re-reads every file again, even ones that have not changed."""
    _need_indexer()
    return {"queued": indexer.force_rescan() if force else indexer.enqueue_all()}


@app.get("/files")
def files(folder_id: Optional[str] = None):
    """Every learned file with its chunk count (0 chunks = nothing readable in it)."""
    _need_indexer()
    return {"files": indexer.file_status(folder_id)}


@app.get("/peek")
def peek(name: str):
    """Show how a learned file looks to the assistant, slide by slide, and which slides count as questions."""
    _need_indexer()
    known = indexer.list_files()
    hit = chat_logic.match_files(name + " file", known) or [p for p, n in known if name.lower() in n.lower()]
    if not hit:
        raise HTTPException(404, "No learned file matches that name (try /files).")
    return {
        "file": os.path.basename(hit[0]),
        "slides": [{"source": c["source"], "title": c.get("title", ""),
                    "question": chat_logic.looks_like_question(c["text"]),
                    "text": " ".join(c["text"].split()[:60])} for c in rag.file_chunks(hit[0])],
    }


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
    digest = hashlib.sha256(n.text.encode("utf-8")).hexdigest()
    path = os.path.join(UPLOADS, f"note_{digest}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(n.text)
    return {"chunks": rag.ingest(path, "your note")}
