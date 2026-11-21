# Starts the model on CPU only (no GPU layers). Keep this window open.
.\tools\llama-bin\llama-server.exe -m models\gguf\persona-q4_k_m.gguf -ngl 0 -t 6 -c 4096 --host 127.0.0.1 --port 8080
