"""
Compare the BASE model vs the FINE-TUNED adapter on the held-out eval prompts.

Run from the project root (venv active):
    python benchmarks/compare_models.py

Writes benchmarks/results/compare.md  (use it in your defense deck).
"""
import json
import os
import sys

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

sys.path.insert(0, "backend")
from persona_prompt import SYSTEM_PROMPT  # noqa: E402

MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"
ADAPTER = "models/lora/persona-lora"
PROMPTS = "data/eval_prompts.json"
OUT = "benchmarks/results/compare.md"


def reply(model, tok, user):
    msgs = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
    ids = tok.apply_chat_template(
        msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True
    ).to("cuda")
    out = model.generate(
        **ids,
        max_new_tokens=120,
        do_sample=True,
        temperature=0.7,
        top_p=0.9,
        pad_token_id=tok.eos_token_id,
    )
    return tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()


def main():
    torch.manual_seed(0)
    bnb = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    tok = AutoTokenizer.from_pretrained(MODEL_ID)
    base = AutoModelForCausalLM.from_pretrained(MODEL_ID, quantization_config=bnb, device_map="auto")
    model = PeftModel.from_pretrained(base, ADAPTER)
    model.eval()

    prompts = json.load(open(PROMPTS, encoding="utf-8"))
    rows = []
    for i, p in enumerate(prompts, 1):
        with model.disable_adapter():          # same weights, adapter switched OFF
            b = reply(model, tok, p)
        t = reply(model, tok, p)               # adapter ON
        rows.append((p, b, t))
        print(f"\n[{i}/{len(prompts)}] USER: {p}\n  BASE : {b}\n  TUNED: {t}")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("# Base vs fine-tuned (same system prompt, same sampling)\n\n")
        for p, b, t in rows:
            f.write(f"**User:** {p}\n\n- **Base:** {b}\n- **Fine-tuned:** {t}\n\n---\n\n")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()
