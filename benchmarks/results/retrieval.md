# Retrieval: 60 questions, 968 chunks from the test library, k=5

| System | Hit@1 | Hit@3 | Hit@5 | MRR@5 | Right file in top 5 | ms / query |
|---|---|---|---|---|---|---|
| BM25 keyword search (baseline) | 65% | 82% | 88% | 0.740 | 93% | 1 |
| Dense embeddings only | 65% | 77% | 87% | 0.724 | 92% | 52 |
| Ilm hybrid search | 65% | 80% | 87% | 0.733 | 90% | 36 |
