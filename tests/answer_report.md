# Answer test results

Each model answered from the same top 5 passages. strict = cited the exact passage in the answer key. fair = cited a passage that contains the answer. Times are per answer; CPU runs use every 8th question.

| Model | Device | Questions | Cites right (strict) | Cites right (fair) | Wrongly said not found | Refused out-of-book | Median time | Slowest | Median answer length (tokens) |
|---|---|---|---|---|---|---|---|---|---|
| qwen3:4b-instruct | gpu | 45 | 42/45 | 45/45 | 0/45 | 10/10 | 5.2s | 13.7s | 54 |

## Real misses (GPU runs, fair scoring)

| Model | Question | What it did |
|---|---|---|