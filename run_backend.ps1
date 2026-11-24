# Starts the FastAPI backend. Keep this window open (second terminal).
# 127.0.0.1 = only this laptop can talk to it (safe default, fine for the Flutter desktop app).
# For a demo from your tablet on trusted Wi-Fi only, change 127.0.0.1 to 0.0.0.0.
cd backend
uvicorn main:app --host 127.0.0.1 --port 8000
