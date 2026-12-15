"""
Retrieval benchmark: does search find the slide that answers the question?

Compares, on the same knowledge base and the same questions (benchmarks/retrieval_questions.jsonl, made by
make_questions.py):

  - BM25 keyword search      the simple baseline (Okapi BM25 over slide title + text)
  - dense only               bge-small-en-v1.5 embeddings, nearest neighbours, nothing else
  - Ilm hybrid search        what the app uses: rag.search() = embeddings + keyword boost + filler/
                             duplicate filtering + distance cut-off

Metrics (a hit = the exact expected slide, or an identical copy of it in another file):
  Hit@1, Hit@3, Hit@5, MRR@5, and File@5 (the right lecture file is in the top 5).

    .venv\\Scripts\\python benchmarks\\evaluate_retrieval.py   # writes benchmarks/results/retrieval.json + .md
"""
import json
import math
import re
import sys
import time
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import rag  # noqa: E402

# Optional argument: another question file, e.g. retrieval_questions_paraphrased.jsonl
DATASET = ROOT / "benchmarks" / (sys.argv[1] if len(sys.argv) > 1 else "retrieval_questions.jsonl")
TAG = DATASET.stem.replace("retrieval_questions", "").strip("_")
OUT_JSON = ROOT / "benchmarks" / "results" / f"retrieval{'_' + TAG if TAG else ''}.json"
OUT_MD = ROOT / "benchmarks" / "results" / f"retrieval{'_' + TAG if TAG else ''}.md"
K = 5
TOKEN = re.compile(r"[a-z0-9]+")


def tokens(text):
    return [w for w in TOKEN.findall(text.lower()) if w not in rag._STOP and (len(w) > 2 or w.isdigit())]


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.docs = [Counter(tokens(d)) for d in docs]
        self.len = [sum(d.values()) for d in self.docs]
        self.avg = mean(self.len)
        df = Counter(w for d in self.docs for w in d)
        n = len(docs)
        self.idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}
        self.k1, self.b = k1, b

    def top(self, query, k):
        q = tokens(query)
        scores = []
        for i, d in enumerate(self.docs):
            s = 0.0
            for w in q:
                f = d.get(w)
                if f:
                    s += self.idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
            scores.append(s)
        return sorted(range(len(scores)), key=lambda i: -scores[i])[: k * 4]


def ranked_hits(results, item):
    """1-based rank of the expected slide in results [(text, source, path)], or None; plus file hit."""
    rank, file_hit = None, False
    for i, (text, source, path) in enumerate(results[:K], 1):
        if rank is None and (text == item["expected_text"] or source == item["expected_source"]):
            rank = i
        if Path(path).name == item["file"] or text == item["expected_text"]:
            file_hit = True
    return rank, file_hit


def dedup(rows):
    out, seen = [], set()
    for row in rows:
        if row[0] not in seen:
            seen.add(row[0])
            out.append(row)
    return out


def main():
    items = [json.loads(line) for line in DATASET.open(encoding="utf-8") if line.strip()]
    col = rag._collection()
    data = col.get(include=["documents", "metadatas"])
    docs, metas = data["documents"], data["metadatas"]
    bm25 = BM25([(m.get("title", "") + " ") * 2 + d for d, m in zip(docs, metas)])
    emb = rag._embedder()

    def run_bm25(q):
        return dedup([(docs[i], metas[i]["source"], metas[i]["path"]) for i in bm25.top(q, K)])

    def run_dense(q):
        vec = emb.encode([rag.QUERY_PREFIX + q], normalize_embeddings=True, show_progress_bar=False).tolist()
        r = col.query(query_embeddings=vec, n_results=K * 4)
        return dedup([(d, m["source"], m["path"]) for d, m in zip(r["documents"][0], r["metadatas"][0])])

    def run_ilm(q):
        return [(h["text"], h["source"], h["path"]) for h in rag.search(q, k=K)]

    systems = {"BM25 keyword search (baseline)": run_bm25, "Dense embeddings only": run_dense,
               "Ilm hybrid search": run_ilm}
    report = {"questions": len(items), "k": K, "chunks": len(docs), "systems": {}}
    for name, fn in systems.items():
        rows, t0 = [], time.perf_counter()
        for item in items:
            rank, file_hit = ranked_hits(fn(item["query"]), item)
            rows.append({"query": item["query"], "rank": rank, "file_hit": file_hit})
        ms = (time.perf_counter() - t0) / len(items) * 1000
        summary = {
            "hit@1": mean(r["rank"] == 1 for r in rows),
            "hit@3": mean(r["rank"] is not None and r["rank"] <= 3 for r in rows),
            "hit@5": mean(r["rank"] is not None for r in rows),
            "mrr@5": mean(1 / r["rank"] if r["rank"] else 0 for r in rows),
            "file@5": mean(r["file_hit"] for r in rows),
            "ms_per_query": round(ms, 1),
        }
        report["systems"][name] = {"summary": summary, "per_question": rows}
        print(f"{name:32s} " + "  ".join(f"{k} {v:.3f}" if k != "ms_per_query" else f"{v:.0f} ms"
                                          for k, v in summary.items()))

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [f"# Retrieval ({DATASET.name}): {len(items)} questions, {len(docs)} chunks from the test library, k={K}", "",
             "| System | Hit@1 | Hit@3 | Hit@5 | MRR@5 | Right file in top 5 | ms / query |", "|---|---|---|---|---|---|---|"]
    for name, r in report["systems"].items():
        s = r["summary"]
        lines.append(f"| {name} | {s['hit@1']:.0%} | {s['hit@3']:.0%} | {s['hit@5']:.0%} | {s['mrr@5']:.3f} | "
                     f"{s['file@5']:.0%} | {s['ms_per_query']:.0f} |")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"saved {OUT_JSON} and {OUT_MD}")


if __name__ == "__main__":
    main()
