"""
FastAPI backend. Run from the backend folder:
    uvicorn main:app --host 0.0.0.0 --port 8000

Needs llama-server.exe running first (see run_llm.ps1).
"""
import json
import os
import shutil

import httpx
import psutil
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from llm import llm_alive, stream_reply
from memory import get_context, reset, save_turn
from persona_prompt import SYSTEM_PROMPT

try:
    import rag
except Exception as e:  # missing packages -> chat still works, just without notes
    rag = None
    print(f"[warn] RAG disabled: {e}")

BASE = os.path.dirname(os.path.abspath(__file__))
UPLOADS = os.path.join(BASE, "uploads")
os.makedirs(UPLOADS, exist_ok=True)

app = FastAPI(title="Persona LLM")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class Msg(BaseModel):
    session_id: str
    text: str


class Note(BaseModel):
    text: str


def llm_ram_mb() -> int:
    """RAM used by the model server (this is the number for your 'runs in X GB' claim)."""
    total = 0
    for p in psutil.process_iter(["name", "memory_info"]):
        if (p.info["name"] or "").lower().startswith("llama-server"):
            total += p.info["memory_info"].rss
    return round(total / 1e6)


def sse(obj) -> str:
    return f"data: {json.dumps(obj)}\n\n"


@app.get("/health")
async def health():
    return {"backend": True, "llm": await llm_alive(), "rag": rag is not None}


@app.post("/chat")
async def chat(m: Msg):
    hits = []
    if rag is not None:
        try:
            hits = rag.search(m.text)
        except Exception as e:
            print(f"[warn] retrieval failed: {e}")

    user_msg = m.text
    if hits:
        notes = "\n\n".join(f"[{src}]\n{txt}" for txt, src in hits)
        user_msg = f"Notes:\n{notes}\n\nQuestion: {m.text}"

    messages = (
        [{"role": "system", "content": SYSTEM_PROMPT}]
        + get_context(m.session_id)
        + [{"role": "user", "content": user_msg}]
    )

    async def gen():
        reply = ""
        ttft, n, elapsed = 0.0, 0, 0.0
        try:
            async for tok, ttft, n, elapsed in stream_reply(messages):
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
        yield sse({"done": True, "stats": stats, "sources": sorted({s for _, s in hits})})

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.post("/reset/{session_id}")
def reset_chat(session_id: str):
    reset(session_id)
    return {"ok": True}


@app.post("/upload")
def upload(file: UploadFile = File(...)):
    if rag is None:
        raise HTTPException(503, "RAG packages not installed")
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".pptx", ".pdf", ".txt"):
        raise HTTPException(400, "Only .pptx, .pdf and .txt files are supported")
    path = os.path.join(UPLOADS, os.path.basename(file.filename))
    with open(path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return {"file": file.filename, "chunks": rag.ingest(path, file.filename)}


@app.post("/teach")
def teach(n: Note):
    """'remember that the DSA quiz is on Friday'"""
    if rag is None:
        raise HTTPException(503, "RAG packages not installed")
    path = os.path.join(UPLOADS, f"note_{abs(hash(n.text))}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(n.text)
    return {"chunks": rag.ingest(path, "your note")}
