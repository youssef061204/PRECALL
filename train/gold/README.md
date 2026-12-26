# Gold set

600 pairs: 30 owners' questions, each with 20 texts about the same car. Grades: 2 same fault, 1 related, 0 different.

1. `gold_draw.py` drew 30 complaints received from 2025 on. Claude rewrote each as a short question before seeing any search result. The source complaint is left out of the pool.
2. `gold_pool.py` pooled results from keyword search, the untouched encoder and the teacher, plus random texts, and shuffled them.
3. Claude labelled all 600 without knowing which system proposed a text, before any training. A person has not yet checked them.

Question 17 has no matching report for that car, so it is not scored. Systems are compared on how they order the same 20 texts.
All 30 cars are left out of training.
