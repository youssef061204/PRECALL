# Model card: PRECALL encoder

**What it does.** Turns a short description of a car problem, or a complaint, into 256 numbers so that texts about the same fault are close.

| | |
|---|---|
| Base model | `MongoDB/mdbr-leaf-ir` (Apache-2.0), 23 million parameters |
| Teacher | `Qwen/Qwen3-Embedding-0.6B` (Apache-2.0) |
| Training | Learns the teacher's ranking of complaints about the same car, plus a contrast between different texts |
| Browser file | 22.3 MB, 8-bit weights, full-precision arithmetic. Cosine to the original: 0.998 or better |
| Input | English, up to 128 tokens. Questions start with "Represent this sentence for searching relevant passages: " |

**Results.** nDCG@10 on 29 questions with 20 graded texts each: 87.9. BM25 77.5, base model 83.7, teacher 85.8. See [`evidence/encoder.json`](../evidence/encoder.json).

**Known weaknesses.** Very short or terse bulletins match poorly. Symptoms with no matching group on a car can land on a wrong one with a low score, so the site labels low scores as uncertain. Of 100 nonsense questions, 17 passed the lower limit and most of those were shown as uncertain. The test labels were made by an AI model and have not been checked by a person.

**Do not use it** to decide whether a car is safe, or to count defects.
