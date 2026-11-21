"""
Talks to llama-server.exe (llama.cpp), which runs the GGUF model on the CPU.
Using the server avoids compiling llama-cpp-python on Windows.
"""
import json
import time

import httpx

LLAMA_BASE = "http://127.0.0.1:8080"
LLAMA_URL = f"{LLAMA_BASE}/v1/chat/completions"


async def llm_alive() -> bool:
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            r = await c.get(f"{LLAMA_BASE}/health")
            return r.status_code == 200
    except Exception:
        return False


async def stream_reply(messages, max_tokens=256, temperature=0.7):
    """Yields (token_text, ttft_seconds, token_count, elapsed_seconds)."""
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
        async with client.stream("POST", LLAMA_URL, json=payload) as r:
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
