"""
Talks to llama-server.exe (llama.cpp), which runs the GGUF model on the CPU.
  - MAIN model (port 8080): your fine-tuned persona, used for normal chat.
  - SOLVER model (port 8081, optional): a stronger plain model for explaining files and solving questions.
    If it is not running, everything silently falls back to the main model.
"""
import json
import os
import time

import httpx

LLAMA_BASE = os.environ.get("LLAMA_URL", "http://127.0.0.1:8080")
SOLVER_BASE = os.environ.get("SOLVER_URL", "http://127.0.0.1:8081")
_solver = {"t": 0.0, "up": False}


async def _alive(base: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            return (await c.get(f"{base}/health")).status_code == 200
    except Exception:
        return False


async def llm_alive() -> bool:
    return await _alive(LLAMA_BASE)


async def solver_alive() -> bool:
    if time.time() - _solver["t"] > 15:            # cache so we do not ping on every message
        _solver.update(t=time.time(), up=await _alive(SOLVER_BASE))
    return _solver["up"]


async def stream_reply(messages, max_tokens=256, temperature=0.7, solver=False):
    """Yields (token_text, ttft_seconds, token_count, elapsed_seconds)."""
    base = SOLVER_BASE if (solver and await solver_alive()) else LLAMA_BASE
    start = time.perf_counter()
    first = None
    n = 0
    payload = {
        "messages": messages,
        "stream": True,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": 0.9,
    }
    async with httpx.AsyncClient(timeout=None) as client:
        async with client.stream("POST", f"{base}/v1/chat/completions", json=payload) as r:
            r.raise_for_status()
            async for line in r.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data = line[6:].strip()
                if data == "[DONE]":
                    break
                chunk = json.loads(data)
                if not chunk.get("choices"):
                    continue
                piece = chunk["choices"][0].get("delta", {}).get("content")
                if not piece:
                    continue
                now = time.perf_counter() - start
                if first is None:
                    first = now
                n += 1
                yield piece, first, n, now
