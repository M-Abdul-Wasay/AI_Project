"""
QLoRA fine-tune for a 6 GB GPU (RTX 4050) on Windows.

Run from the PROJECT ROOT with the venv active:
    python training/train_qlora.py

Output: models/lora/persona-lora  (the LoRA adapter + tokenizer)
"""
import torch
from datasets import load_dataset
from peft import LoraConfig
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from trl import SFTConfig, SFTTrainer

MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"
DATA_PATH = "data/persona_data.json"
ADAPTER_OUT = "models/lora/persona-lora"


def main():
    assert torch.cuda.is_available(), "CUDA not available - fix torch install first"

    bnb = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True,
    )

    tok = AutoTokenizer.from_pretrained(MODEL_ID)
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID, quantization_config=bnb, device_map="auto"
    )

    ds = load_dataset("json", data_files=DATA_PATH, split="train")
    ds = ds.train_test_split(test_size=0.05, seed=42)
    print(f"train: {len(ds['train'])}  validation: {len(ds['test'])}")

    cfg = SFTConfig(
        output_dir="outputs/persona-lora",
        num_train_epochs=3,
        per_device_train_batch_size=1,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=8,
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        max_length=1024,              # lower to 512 if you hit out-of-memory
        learning_rate=2e-4,
        lr_scheduler_type="cosine",
        warmup_steps=5,
        bf16=True,
        logging_steps=5,
        eval_strategy="epoch",
        save_strategy="no",
        report_to="none",
        dataloader_num_workers=0,     # avoids multiprocessing problems on Windows
    )

    trainer = SFTTrainer(
        model=model,
        processing_class=tok,
        train_dataset=ds["train"],
        eval_dataset=ds["test"],
        peft_config=LoraConfig(
            r=16,
            lora_alpha=32,
            lora_dropout=0.05,
            target_modules="all-linear",
            task_type="CAUSAL_LM",
        ),
        args=cfg,
    )

    trainer.train()
    trainer.save_model(ADAPTER_OUT)
    tok.save_pretrained(ADAPTER_OUT)
    print(f"\nDone. Adapter saved to {ADAPTER_OUT}")


if __name__ == "__main__":
    main()
