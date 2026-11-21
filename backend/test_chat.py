"""Terminal chat client for the backend (no Flutter needed). Run: python test_chat.py"""
import json
import uuid

import httpx

BASE = "http://127.0.0.1:8000"
sid = str(uuid.uuid4())

print(httpx.get(f"{BASE}/health").json())
print("Type a message. Ctrl+C to quit.")

while True:
    text = input("\nYou: ").strip()
    if not text:
        continue
    with httpx.stream("POST", f"{BASE}/chat", json={"session_id": sid, "text": text}, timeout=None) as r:
        print("Bot: ", end="", flush=True)
        for line in r.iter_lines():
            if not line.startswith("data: "):
                continue
            d = json.loads(line[6:])
            if "token" in d:
                print(d["token"], end="", flush=True)
            if d.get("error"):
                print("\n[error]", d["error"])
            if d.get("done") and "stats" in d:
                print(f"\n   {d['stats']}  sources={d.get('sources', [])}")
