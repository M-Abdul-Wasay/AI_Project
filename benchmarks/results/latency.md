# Speed on Intel64 Family 6 Model 170 Stepping 4, GenuineIntel (22 threads), CPU only

| Model | Time to first token (median) | Tokens / second (mean) |
|---|---|---|
| Fine-tuned 1.5B (main, :8080) | 0.14 s | 21.0 |
| Qwen2.5-3B (strong, :8081) | 0.24 s | 15.3 |

Slide search (embedding + hybrid ranking over the library): 24 ms per query.
