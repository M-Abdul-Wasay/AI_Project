"""
Answer benchmark: is the final answer correct for the student's own slides?

Same fine-tuned model (persona-q4_k_m, "main") in both systems, so the difference is retrieval + grounding:

  - Baseline: no retrieval. The model answers the question directly with Ilm's system prompt.
  - Ilm:      the full app pipeline over HTTP (POST /chat): intent routing, slide search, numbered notes,
              inline citations.

A local judge model (Qwen2.5-3B-Instruct on :8081, temperature 0) compares each answer with the slide the
question was written from and says CORRECT / PARTLY / WRONG (scored 1 / 0.5 / 0). For Ilm we also check
whether the expected slide is among the cited references.

Needs Ilm running (py ilm.py). Uses the first N questions of benchmarks/retrieval_questions.jsonl.

    .venv\\Scripts\\python benchmarks\\evaluate_answers.py 30     # writes benchmarks/results/answers.json + .md
"""
import json
import sys
import time
import uuid
from pathlib import Path
from statistics import mean

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import persona_prompt as pp  # noqa: E402

DATASET = ROOT / "benchmarks" / "retrieval_questions.jsonl"
OUT_JSON = ROOT / "benchmarks" / "results" / "answers.json"
OUT_MD = ROOT / "benchmarks" / "results" / "answers.md"
ILM = "http://127.0.0.1:8000/chat"
MAIN = "http://127.0.0.1:8080/v1/chat/completions"
JUDGE = "http://127.0.0.1:8081/v1/chat/completions"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 30

JUDGE_PROMPT = (
    "You are grading a student assistant. The REFERENCE is the lecture slide the question is about; treat it "
    "as the ground truth for this course.\n\nREFERENCE:\n{ref}\n\nQUESTION: {q}\n\nANSWER:\n{a}\n\n"
    "Does the ANSWER correctly answer the QUESTION, consistent with the REFERENCE? Ignore jokes, style and "
    "citation marks. Reply with exactly one word: CORRECT (right and answers the question), PARTLY (partly "
    "right or vague), or WRONG (wrong, contradicts the reference, or does not answer)."
)
SCORE = {"CORRECT": 1.0, "PARTLY": 0.5, "WRONG": 0.0}


def ask_ilm(http, q):
    text, done = "", {}
    with http.stream("POST", ILM, json={"session_id": f"bench-{uuid.uuid4()}", "text": q, "model": "main",
                                        "history": []}) as r:
        for line in r.iter_lines():
            if not line.startswith("data:"):
                continue
            ev = json.loads(line[5:])
            text += ev.get("token", "")
            if ev.get("done"):
                done = ev
    return (done.get("text") or text).strip(), done


def ask_baseline(http, q):
    r = http.post(MAIN, json={"messages": [{"role": "system", "content": pp.SYSTEM_PROMPT},
                                           {"role": "user", "content": q}],
                              "temperature": 0.3, "max_tokens": 450})
    return r.json()["choices"][0]["message"]["content"].strip()


def judge(http, ref, q, a):
    r = http.post(JUDGE, json={"messages": [{"role": "user", "content": JUDGE_PROMPT.format(ref=ref[:1800], q=q, a=a[:2500])}],
                               "temperature": 0, "max_tokens": 4})
    word = r.json()["choices"][0]["message"]["content"].strip().upper()
    return next((k for k in SCORE if word.startswith(k)), "WRONG")


def main():
    items = [json.loads(line) for line in DATASET.open(encoding="utf-8") if line.strip()][:N]
    rows = []
    with httpx.Client(timeout=600) as http:
        for i, item in enumerate(items, 1):
            q, ref = item["query"], item["expected_text"]
            t0 = time.perf_counter()
            base = ask_baseline(http, q)
            t1 = time.perf_counter()
            ilm, done = ask_ilm(http, q)
            t2 = time.perf_counter()
            cited = [c.get("source", "") for c in done.get("citations") or []]
            cites_slide = any(s == item["expected_source"] for s in cited)
            cites_file = any(s.startswith(item["file"]) for s in cited)
            row = {
                "query": q, "expected_source": item["expected_source"],
                "baseline": {"answer": base, "verdict": judge(http, ref, q, base), "seconds": round(t1 - t0, 1)},
                "ilm": {"answer": ilm, "verdict": judge(http, ref, q, ilm), "seconds": round(t2 - t1, 1),
                        "mode": done.get("mode"), "grounded": done.get("grounded"), "cited": cited,
                        "cites_expected_slide": cites_slide, "cites_expected_file": cites_file},
            }
            rows.append(row)
            print(f"[{i}/{len(items)}] base {row['baseline']['verdict']:7s} ilm {row['ilm']['verdict']:7s} "
                  f"cite {'Y' if cites_slide else ('f' if cites_file else '-')}  {q}", flush=True)

    def summary(key):
        part = [r[key] for r in rows]
        out = {
            "score": mean(SCORE[p["verdict"]] for p in part),
            "correct": mean(p["verdict"] == "CORRECT" for p in part),
            "wrong": mean(p["verdict"] == "WRONG" for p in part),
            "seconds": mean(p["seconds"] for p in part),
        }
        if key == "ilm":
            out["cites_expected_slide"] = mean(p["cites_expected_slide"] for p in part)
            out["cites_expected_file"] = mean(p["cites_expected_file"] for p in part)
        return out

    report = {"questions": len(rows), "baseline": summary("baseline"), "ilm": summary("ilm"), "rows": rows}
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    b, s = report["baseline"], report["ilm"]
    OUT_MD.write_text(
        f"# Answers: {len(rows)} questions, judged against the source slide by Qwen2.5-3B\n\n"
        "| System | Score (correct=1, partly=0.5) | Fully correct | Wrong | Right slide among its references | Avg seconds |\n"
        "|---|---|---|---|---|---|\n"
        f"| Fine-tuned model, no retrieval (baseline) | {b['score']:.2f} | {b['correct']:.0%} | {b['wrong']:.0%} | n/a | {b['seconds']:.0f} |\n"
        f"| Ilm (retrieval + citations) | {s['score']:.2f} | {s['correct']:.0%} | {s['wrong']:.0%} | "
        f"{s['cites_expected_slide']:.0%} (right file {s['cites_expected_file']:.0%}) | {s['seconds']:.0f} |\n",
        encoding="utf-8")
    print(OUT_MD.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
