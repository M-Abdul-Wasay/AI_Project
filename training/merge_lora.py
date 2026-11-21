"""
Merge the LoRA adapter into the full-precision base model.
(You can't merge into the 4-bit model, so this loads the base in bf16 on CPU.)

Run from the project root (venv active):
    python training/merge_lora.py

Output: models/merged/persona-merged  (input for the GGUF conversion)
"""
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"
ADAPTER = "models/lora/persona-lora"
OUT = "models/merged/persona-merged"


def main():
    tok = AutoTokenizer.from_pretrained(MODEL_ID)
    base = AutoModelForCausalLM.from_pretrained(MODEL_ID, dtype=torch.bfloat16, device_map="cpu")
    model = PeftModel.from_pretrained(base, ADAPTER)
    model = model.merge_and_unload()
    model.save_pretrained(OUT, safe_serialization=True)
    tok.save_pretrained(OUT)
    print(f"Merged model saved to {OUT}")


if __name__ == "__main__":
    main()
