import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

if __name__ == "__main__":
    mid = "Qwen/Qwen2.5-1.5B-Instruct"

    bnb = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
    )

    print("Loading tokenizer...")
    tok = AutoTokenizer.from_pretrained(mid)

    print("Loading model in 4-bit (first run downloads ~3 GB)...")
    model = AutoModelForCausalLM.from_pretrained(
        mid, quantization_config=bnb, device_map="auto"
    )

    msgs = [{"role": "user", "content": "Introduce yourself in one line."}]
    ids = tok.apply_chat_template(
        msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True
    ).to("cuda")

    out = model.generate(**ids, max_new_tokens=60)
    print("\nReply:", tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True))
    print(f"VRAM used: {torch.cuda.memory_allocated() / 1e9:.2f} GB")
