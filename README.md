# StructBase

StructBase answers questions from three Indian Railways civil engineering books, 2,542 scanned pages in all. Every answer names its clause and page, and the scanned page opens beside it with the source marked. Code checks that every number in the answer is in that source. When the books do not hold the answer, it says so.

It runs on one machine, without a graphics card or internet access. Two small open source models do the work: qwen3 4B writes the answers, and qwen3-embedding 0.6B searches by meaning.

## How it works

| Step | Code |
| --- | --- |
| 1. OCR turns the scanned pages into text, with the place of every line and table cell | `prepare/ocr_all.py` |
| 2. The text is cut into clauses, tables and captions: 11,396 passages | `prepare/parse.py` |
| 3. The passages are made searchable by number, by word and by meaning | `prepare/build_index.py` |
| 4. A follow-up such as "and for 4.0 mm?" is written out as a full question | `answering/follow_up.py` |
| 5. Three searches are joined, and the best 5 passages are kept | `answering/search.py` |
| 6. The model writes an answer from those 5 passages only | `answering/answer_writer.py` |
| 7. Every number is looked up in the passage it cites | `answering/checker.py` |
| 8. The source is marked on the page, down to one table row | `display/evidence.py` |

Steps 1 to 3 run once. The rest runs for every question, in the order shown in `pipeline.py`. That is the best file to start reading.

## Run it

You need Python 3.11, [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com) and the three book PDFs in this folder, named `Indian railway cilivil engg part 1.pdf` to `part 3.pdf`. The books are not in this repository. Only the OCR step needs an NVIDIA graphics card.

```bash
ollama pull qwen3-embedding:0.6b
ollama pull qwen3:4b-instruct
uv venv envs/docling --python 3.11 && uv pip install -p envs/docling docling
uv venv envs/app --python 3.11 && uv pip install -p envs/app -r deploy/requirements.txt

# once
envs/docling/Scripts/python -m prepare.ocr_all       # about 40 minutes
envs/docling/Scripts/python -m prepare.parse
envs/app/Scripts/python -m prepare.build_index       # about 12 minutes
envs/app/Scripts/python -m prepare.table_positions

envs/app/Scripts/python -m uvicorn app:app --port 8000
```

Then open http://localhost:8000. The API is described at http://localhost:8000/docs. On Linux and macOS, use `bin` instead of `Scripts`.

To put it on an Ubuntu server with Docker: `sh deploy/push_to_vm.sh ubuntu@SERVER_IP`. The app and the models then run on a private network with no route to the internet.

Questions, answers and page use are saved in `logs/`.

## Test it

```bash
envs/app/Scripts/python -m tests.test_checker        # one file per part
envs/app/Scripts/python -m evals.eval_retrieval      # the 45 test questions
```

| Test | Result |
| --- | --- |
| The right passage is among the 5 the model reads | [45 of 45](evals/retrieval_report.md) |
| The answer states the fact in the book | [42 of 42](evals/correctness_report.md), 3 questions have no single fact |
| Questions the books do not answer are refused | [10 of 10](evals/answer_report.md), and [12 of 12](evals/wrong_facts_report.md) more |
| Questions that contain a wrong fact | [Of 16, 6 corrected and 10 refused](evals/wrong_facts_report.md) |
| Rewordings answered with the right fact | [28 of 30](evals/paraphrase_report.md) |
| Follow-ups answered correctly | [19 of 19](evals/follow_up_report.md) |

The test questions were written for this project and used while building it, so new questions will do somewhat worse.

## Where things are

| Path | What it holds |
| --- | --- |
| `prepare/` | From the PDFs to the search index |
| `answering/` | From a question to a checked answer |
| `display/` | The marked source, tables and page images |
| `shared/` | Settings, file places and the connection to the models |
| `static/` | The web page |
| `config.json` | Every setting, with a note on each |
| `deploy/` | Docker and server setup |
| `tests/`, `evals/` | Pass or fail tests, and measurements with their reports |
| `experiments/` | Comparisons behind the main choices: OCR tools, LangChain and Chroma, server size |

## Known limits

- The check proves that a number is in the cited passage, not that it is the right number for the question. It does not check words, units or formulas.
- OCR makes mistakes. 139 table rows may mix two printed rows, and these carry a warning. Some lists still have a misread letter.
- Drawings are not read, only their captions.
- One question is answered at a time.
