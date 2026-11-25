# Opens everything: main model, (optional) stronger model, backend, chat.
$root = "C:\Users\wasay\persona-llm"
$strong = "$root\models\gguf\Qwen2.5-3B-Instruct-Q4_K_M.gguf"

Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root'; .\tools\llama-bin\llama-server.exe -m models\gguf\persona-q4_k_m.gguf -ngl 0 -t 6 -c 4096 --host 127.0.0.1 --port 8080"

if (Test-Path $strong) {
    Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root'; .\tools\llama-bin\llama-server.exe -m models\gguf\Qwen2.5-3B-Instruct-Q4_K_M.gguf -ngl 0 -t 6 -c 4096 --host 127.0.0.1 --port 8081"
    Start-Sleep 15
} else {
    Write-Host "Stronger model not found - using the main model only."
    Start-Sleep 10
}

Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root'; .venv\Scripts\Activate.ps1; cd backend; uvicorn main:app --host 127.0.0.1 --port 8000"
Start-Sleep 8
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root'; .venv\Scripts\Activate.ps1; cd backend; python test_chat.py"
