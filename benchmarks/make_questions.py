"""
Build the retrieval test set: one student-style question per sampled slide, with that slide as the answer.

Slides are sampled evenly across every learned file (skipping title, agenda and near-empty slides). The local
Qwen2.5-3B model (llama-server on :8081) writes a question that the slide answers, in its own words.

    .venv\\Scripts\\python benchmarks\\make_questions.py          # writes benchmarks/retrieval_questions.jsonl

Each line: {"query", "expected_source", "expected_text", "file"}.
"""
import json
import random
import re
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import rag  # noqa: E402

OUT = ROOT / "benchmarks" / "retrieval_questions.jsonl"
LLM = "http://127.0.0.1:8081/v1/chat/completions"
PER_FILE = 2          # at most this many slides from one file
TOTAL = 60
SEED = 7

PROMPT = (
    "Here is the text of one lecture slide.\n\n---\n{text}\n---\n\n"
    "Write ONE short question (max 20 words) that a student revising this course might ask and that this "
    "slide answers. Use your own words: do not copy long phrases from the slide, and do not mention "
    "'the slide' or 'the lecture'. Reply with the question only."
)


def usable(doc, meta):
    words = len(doc.split())
    title = meta.get("title", "")
    return (
        words >= 30
        and meta.get("idx", 0) > 0                      # skip the title slide
        and not rag.FILLER.match(title)
        and "(Text read from a picture" not in doc[:60]  # OCR-only slides make vague questions
    )


def main():
    col = rag._collection()
    data = col.get(include=["documents", "metadatas"])
    by_file = {}
    for doc, meta in zip(data["documents"], data["metadatas"]):
        if usable(doc, meta):
            by_file.setdefault(meta["path"], []).append((doc, meta))

    rng = random.Random(SEED)
    picked, seen_text = [], set()
    files = sorted(by_file)
    rng.shuffle(files)
    for path in files:
        items = by_file[path]
        rng.shuffle(items)
        for doc, meta in items[:PER_FILE]:
            if doc in seen_text:                         # the same slide in two copies of a file
                continue
            seen_text.add(doc)
            picked.append((doc, meta))
    rng.shuffle(picked)
    picked = picked[:TOTAL]
    print(f"{len(by_file)} files with usable slides, {len(picked)} slides picked")

    with OUT.open("w", encoding="utf-8") as f, httpx.Client(timeout=180) as http:
        for i, (doc, meta) in enumerate(picked, 1):
            r = http.post(LLM, json={
                "messages": [{"role": "user", "content": PROMPT.format(text=doc[:1500])}],
                "temperature": 0, "max_tokens": 60,
            })
            q = r.json()["choices"][0]["message"]["content"].strip().strip('"').splitlines()[0]
            q = re.sub(r"^(question:\s*)", "", q, flags=re.I)
            f.write(json.dumps({
                "query": q,
                "expected_source": meta["source"],
                "expected_text": doc,
                "file": Path(meta["path"]).name,
            }, ensure_ascii=False) + "\n")
            print(f"[{i}/{len(picked)}] {meta['source']}: {q}")
    print(f"saved {OUT}")


if __name__ == "__main__":
    main()
