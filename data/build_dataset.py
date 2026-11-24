"""
Builds data/persona_data.json (training) and data/eval_prompts.json (held-out).

Run from the project root:
    python data/build_dataset.py

Add your own examples by:
  - appending tuples to any file in data/dataset_src/batch_*.py, or
  - dropping extra JSON files (list of {"messages": [...]}) into data/raw/
Then re-run this script.
"""
import glob
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "dataset_src"))
sys.path.insert(0, os.path.join(HERE, "..", "backend"))

from persona_prompt import SYSTEM_PROMPT          # noqa: E402
import batch_cs, batch_general, batch_self, batch_multi, batch_rag, batch_rag2  # noqa: E402
from eval_prompts import PROMPTS as EVAL_PROMPTS  # noqa: E402

BATCHES = {
    "cs": batch_cs.DATA,
    "general": batch_general.DATA,
    "self/serious/refusals": batch_self.DATA,
    "multi-turn": batch_multi.DATA,
    "rag (notes)": batch_rag.DATA,
    "rag (outlines/follow-ups)": batch_rag2.DATA,
}


def to_example(conv):
    """conv = (user, assistant) or [(user, assistant), ...]"""
    if isinstance(conv, tuple):
        conv = [conv]
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
    for user, bot in conv:
        assert user.strip() and bot.strip(), f"empty turn in: {conv}"
        msgs.append({"role": "user", "content": user.strip()})
        msgs.append({"role": "assistant", "content": bot.strip()})
    return {"messages": msgs}


def first_user(ex):
    return next(m["content"] for m in ex["messages"] if m["role"] == "user").strip().lower()


def main():
    eval_keys = {p.strip().lower() for p in EVAL_PROMPTS}
    seen, out, counts = set(), [], {}

    for name, items in BATCHES.items():
        counts[name] = 0
        for conv in items:
            ex = to_example(conv)
            key = first_user(ex)
            if key in eval_keys:
                raise SystemExit(f"Eval prompt leaked into training: {key!r}")
            if key in seen:
                print(f"  skipped duplicate: {key[:60]!r}")
                continue
            seen.add(key)
            out.append(ex)
            counts[name] += 1

    # optional extra files you generated yourself (data/raw/*.json)
    extra = 0
    for path in sorted(glob.glob(os.path.join(HERE, "raw", "*.json"))):
        try:
            data = json.load(open(path, encoding="utf-8"))
        except Exception as e:  # broken JSON from a chat paste, etc.
            print(f"  WARNING: could not read {os.path.basename(path)}: {e}")
            continue
        for ex in data:
            msgs = ex.get("messages") if isinstance(ex, dict) else None
            if not msgs or msgs[0]["role"] not in ("user", "system"):
                continue
            if msgs[0]["role"] != "system":
                msgs = [{"role": "system", "content": SYSTEM_PROMPT}] + msgs
            ex = {"messages": msgs}
            key = first_user(ex)
            if key in seen or key in eval_keys:
                continue
            seen.add(key)
            out.append(ex)
            extra += 1
    if extra:
        counts["raw/*.json"] = extra

    # validate structure
    for ex in out:
        roles = [m["role"] for m in ex["messages"]]
        assert roles[0] == "system" and roles[-1] == "assistant", roles
        body = roles[1:]
        assert body == ["user", "assistant"] * (len(body) // 2), roles

    random.Random(42).shuffle(out)

    with open(os.path.join(HERE, "persona_data.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    with open(os.path.join(HERE, "eval_prompts.json"), "w", encoding="utf-8") as f:
        json.dump(EVAL_PROMPTS, f, indent=1, ensure_ascii=False)

    print("\nExamples per batch:")
    for k, v in counts.items():
        print(f"  {k:<24}{v}")
    print(f"\nTOTAL training examples: {len(out)}")
    print(f"Held-out eval prompts:   {len(EVAL_PROMPTS)}")
    lens = [len(m["content"]) for ex in out for m in ex["messages"] if m["role"] == "assistant"]
    print(f"Avg assistant reply:     {sum(lens)//len(lens)} chars (max {max(lens)})")


if __name__ == "__main__":
    main()
