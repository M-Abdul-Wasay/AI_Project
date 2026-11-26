

import json
import sys
from pathlib import Path
from statistics import mean

# Allow this script to import backend/rag.py.
ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"

sys.path.insert(0, str(BACKEND))

import rag


DATASET = ROOT / "benchmarks" / "retrieval_questions.jsonl"
OUTPUT = ROOT / "benchmarks" / "retrieval_results.json"

K = 5

# These are your existing live-search thresholds.
MAX_DIST_ALL = 0.50
MAX_DIST_FOLDER = 0.60


def source_matches(actual, expected_sources):
    actual = actual.lower()

    return any(
        expected.lower() in actual
        for expected in expected_sources
    )


def evaluate_question(item):
    query = item["query"]
    expected = item["expected_sources"]

    folder_id = item.get("folder_id")
    path = item.get("path")

    # Use a permissive cutoff to inspect ranking quality.
    # This helps us distinguish bad ranking from strict filtering.
    results = rag.search(
        query=query,
        k=K,
        max_dist=1.0,
        folder_id=folder_id,
        path=path
    )

    ranks = []

    for rank, result in enumerate(results, start=1):
        if source_matches(result["source"], expected):
            ranks.append(rank)

    first_rank = min(ranks) if ranks else None

    # Apply the production threshold to the same ranked results.
    threshold = (
        MAX_DIST_FOLDER
        if folder_id or path
        else MAX_DIST_ALL
    )

    accepted = [
        result for result in results
        if result["dist"] < threshold
    ]

    threshold_hit = any(
        source_matches(result["source"], expected)
        for result in accepted
    )

    return {
        "query": query,
        "expected_sources": expected,
        "results": results,
        "first_correct_rank": first_rank,
        "hit_at_1": first_rank == 1,
        "hit_at_3": first_rank is not None and first_rank <= 3,
        "hit_at_5": first_rank is not None and first_rank <= 5,
        "reciprocal_rank": (
            1 / first_rank if first_rank else 0
        ),
        "threshold_hit": threshold_hit
    }


def main():
    if not DATASET.exists():
        print(f"Dataset not found: {DATASET}")
        return

    questions = []

    with DATASET.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()

            if not line or line.startswith("#"):
                continue

            questions.append(json.loads(line))

    if not questions:
        print("No evaluation questions found.")
        return

    print(f"Evaluating {len(questions)} questions...\n")

    results = []

    for index, item in enumerate(questions, start=1):
        result = evaluate_question(item)
        results.append(result)

        rank = result["first_correct_rank"]

        print(
            f"[{index}/{len(questions)}] "
            f"Hit: {'YES' if rank else 'NO'} | "
            f"Rank: {rank or 'Not found'} | "
            f"{item['query']}"
        )

    summary = {
        "total_questions": len(results),
        "hit_at_1": mean(r["hit_at_1"] for r in results),
        "hit_at_3": mean(r["hit_at_3"] for r in results),
        "hit_at_5": mean(r["hit_at_5"] for r in results),
        "mrr": mean(r["reciprocal_rank"] for r in results),
        "threshold_hit_rate": mean(
            r["threshold_hit"] for r in results
        ),
        "questions": results
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT.open("w", encoding="utf-8") as file:
        json.dump(summary, file, indent=4, ensure_ascii=False)

    print("\n========== RESULTS ==========")
    print(f"Questions:          {summary['total_questions']}")
    print(f"Hit@1:              {summary['hit_at_1']:.2%}")
    print(f"Hit@3:              {summary['hit_at_3']:.2%}")
    print(f"Hit@5:              {summary['hit_at_5']:.2%}")
    print(f"MRR:                {summary['mrr']:.4f}")
    print(f"Threshold hit rate: {summary['threshold_hit_rate']:.2%}")

    print(f"\nDetailed report saved to:\n{OUTPUT}")


if __name__ == "__main__":
    main()
