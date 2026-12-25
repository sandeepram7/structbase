# Answer correctness on saved answers

42 of 45 book questions have facts to check. An answer is correct when it states every fact the key passage gives. 2 keys were widened after review, where the book gives a second correct answer (see facts_note in questions.json). CPU runs use every 8th question.

| Run | Correct | Share |
|---|---|---|
| qwen3_4b-instruct_gpu | 42 of 42 | 100% |
| v1_padded/qwen2.5_7b_gpu | 36 of 41 | 88% |
| v1_padded/qwen3_1.7b_cpu2 | 5 of 5 | 100% |
| v1_padded/qwen3_1.7b_cpu4 | 5 of 5 | 100% |
| v1_padded/qwen3_1.7b_gpu | 36 of 41 | 88% |
| v1_padded/qwen3_4b-instruct_cpu2 | 5 of 5 | 100% |
| v1_padded/qwen3_4b-instruct_cpu4 | 5 of 5 | 100% |
| v1_padded/qwen3_4b-instruct_gpu | 39 of 41 | 95% |
| v2_capped/qwen2.5_7b_cpu2 | 5 of 5 | 100% |
| v2_capped/qwen2.5_7b_gpu | 38 of 41 | 93% |
| v2_capped/qwen3_4b-instruct_cpu2 | 5 of 5 | 100% |
| v2_capped/qwen3_4b-instruct_cpu4 | 5 of 5 | 100% |
| v2_capped/qwen3_4b-instruct_gpu | 40 of 41 | 98% |
| v3_before_checker/qwen3_4b-instruct_cpu2 | 5 of 5 | 100% |
| v3_before_checker/qwen3_4b-instruct_gpu | 42 of 42 | 100% |

## Answers in qwen3_4b-instruct_gpu missing a fact

| Question | Missing | Answer |
|---|---|---|
| none | | |

## Questions without a fact to check

- Which timber sections are used for door and window frames in houses? The sizes are in Table 13.2, which the key passage only points to.
- What must a quality policy include under ISO 9001 QMS requirements? The key passage lists documentation requirements, not what a quality policy must include.
- What does an EPABX do? The key passage only mentions EPABX in passing; it does not say what it does.
