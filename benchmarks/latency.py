"""
Speed on this laptop's CPU: time to first token and generation speed for each local model, and search time.

Needs Ilm running (py ilm.py). Each model gets the same 5 short questions, streamed, one after another.

    .venv\\Scripts\\python benchmarks\\latency.py      # writes benchmarks/results/latency.md
"""
import json
import os
import platform
import sys
import time
from pathlib import Path
from statistics import mean, median

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import rag  # noqa: E402

OUT = ROOT / "benchmarks" / "results" / "latency.md"
MODELS = {"Fine-tuned 1.5B (main, :8080)": "http://127.0.0.1:8080", "Qwen2.5-3B (strong, :8081)": "http://127.0.0.1:8081"}
PROMPTS = [
    "What is a binary heap?",
    "Explain the geometric distribution in two sentences.",
    "What does a constraint satisfaction problem consist of?",
    "Why do we use a min-heap for a priority queue?",
    "What is the Viterbi algorithm used for?",
]


def stream(http, url, prompt):
    t0 = time.perf_counter()
    first, tokens = None, 0
    with http.stream("POST", f"{url}/v1/chat/completions", json={
        "messages": [{"role": "user", "content": prompt}], "max_tokens": 160, "temperature": 0, "stream": True,
    }) as r:
        for line in r.iter_lines():
            if not line.startswith("data:") or line.strip() == "data: [DONE]":
                continue
            delta = json.loads(line[5:])["choices"][0].get("delta", {}).get("content")
            if delta:
                tokens += 1
                if first is None:
                    first = time.perf_counter()
    end = time.perf_counter()
    return first - t0, tokens / max(end - first, 1e-6)


def main():
    lines = [f"# Speed on {platform.processor() or platform.machine()} ({os.cpu_count()} threads), CPU only", "",
             "| Model | Time to first token (median) | Tokens / second (mean) |", "|---|---|---|"]
    with httpx.Client(timeout=300) as http:
        for name, url in MODELS.items():
            stream(http, url, "hi")                                    # warm-up
            runs = [stream(http, url, p) for p in PROMPTS]
            ttft, tps = median(r[0] for r in runs), mean(r[1] for r in runs)
            lines.append(f"| {name} | {ttft:.2f} s | {tps:.1f} |")
            print(name, f"ttft {ttft:.2f}s  {tps:.1f} tok/s")
    rag.search("warm up")
    t0 = time.perf_counter()
    for p in PROMPTS * 4:
        rag.search(p, k=5)
    ms = (time.perf_counter() - t0) / (len(PROMPTS) * 4) * 1000
    lines += ["", f"Slide search (embedding + hybrid ranking over the library): {ms:.0f} ms per query."]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
