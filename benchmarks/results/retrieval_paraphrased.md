# Retrieval (retrieval_questions_paraphrased.jsonl): 60 questions, 968 chunks from the test library, k=5

| System | Hit@1 | Hit@3 | Hit@5 | MRR@5 | Right file in top 5 | ms / query |
|---|---|---|---|---|---|---|
| BM25 keyword search (baseline) | 40% | 60% | 72% | 0.506 | 88% | 1 |
| Dense embeddings only | 53% | 73% | 78% | 0.636 | 87% | 36 |
| Ilm hybrid search | 47% | 72% | 78% | 0.596 | 88% | 36 |
