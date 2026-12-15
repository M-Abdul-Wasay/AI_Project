"""
Second, harder question set: the same questions reworded the way a confused student might ask, avoiding the
slide's own technical words (so plain keyword matching can't just look them up).

    .venv\\Scripts\\python benchmarks\\paraphrase_questions.py   # writes benchmarks/retrieval_questions_paraphrased.jsonl
"""
import json
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "benchmarks" / "retrieval_questions.jsonl"
OUT = ROOT / "benchmarks" / "retrieval_questions_paraphrased.jsonl"
LLM = "http://127.0.0.1:8081/v1/chat/completions"

PROMPT = (
    "Rewrite this study question the way a student who half-remembers the topic would ask it in casual words. "
    "Keep the same meaning, but avoid repeating its key technical terms where you can (describe them instead). "
    "Max 25 words. Reply with the new question only.\n\nQuestion: {q}"
)


def main():
    items = [json.loads(line) for line in SRC.open(encoding="utf-8") if line.strip()]
    with OUT.open("w", encoding="utf-8") as f, httpx.Client(timeout=180) as http:
        for i, item in enumerate(items, 1):
            r = http.post(LLM, json={"messages": [{"role": "user", "content": PROMPT.format(q=item["query"])}],
                                     "temperature": 0, "max_tokens": 60})
            q = r.json()["choices"][0]["message"]["content"].strip().strip('"').splitlines()[0]
            f.write(json.dumps({**item, "original": item["query"], "query": q}, ensure_ascii=False) + "\n")
            print(f"[{i}/{len(items)}] {q}")
    print(f"saved {OUT}")


if __name__ == "__main__":
    main()
