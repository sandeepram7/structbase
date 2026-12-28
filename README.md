# StructBase

Questions and answers from the Indian Railways civil engineering books. An engineer types a question and gets an answer written only from three Indian Railways civil engineering books (about 2,500 scanned pages). Every sentence cites its source, every number in the answer is checked against that source, and the scanned book page opens with the source marked, down to the single table row when the answer is one value. Tables can also be looked up directly, by a person or by other software, without the LLM.

The answer is written by a small open source LLM (qwen3 4B) that runs fully offline on an ordinary CPU, with no access to the internet. Every answer is saved with the full trail of how it was produced.

---

## Try it

**Live site:** https://217-18-55-214.sslip.io

The server is an 8 core CPU machine with no graphics card. Search results appear in about a second. A typical answer takes 15 to 30 seconds; questions that pull in very large tables take 3 to 4 minutes, because the model must read the whole table.

Questions to try:

| Question                                                                        | What it shows                                                                                                 |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| What is the weight per metre of a 72 x 72 x 4.8 mm square hollow steel section? | A value read from one row deep inside a large steel table (9.66 kg/m), with that row marked on the scan             |
| How many pounds are there in one kilogram?                                      | A unit conversion table, found even though the book writes "lb" and "kg"                                      |
| How many pascals is one newton per square millimetre?                           | The answer checker at work: the number must appear in the cited passage                                       |
| What sleeper density is used on Indian Railways main lines?                     | A question that sounds in scope but is not answered by these books, so the system says so instead of guessing |

---

## What you see

**Ask a question.** The conversation is on the left and the book page on the right. The best matching page opens as soon as the search finishes, so an engineer can start reading while the answer is written. When the answer is one value, a line joins it to the marked row on the page. The page can be turned, zoomed and opened in its own tab. The answer shows, in this order:

1. **The value**, large, when the answer is a single value (9.66 kg/m) or the result of a calculation. Otherwise the full answer.
2. **What the check found**, for example "Number found in the source".
3. **The source**: book, clause or appendix, printed page and title.
4. **What the book says**: for a table value, a cut-out of the scan with the column headings and the answer's row; for text, the sentence it rests on.
5. **The standard** (IS code) the source names, and the other places in the books that mention the same one.
6. **Copy with source, a link to the answer, and its full audit.**

| Check result                  | Meaning                                                                                                                                         |
| ----------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Number found in the source    | Every number in the answer appears in the passage its sentence cites, or was in the question                                                    |
| Calculated from the source    | The answer shows a calculation, such as 12 × 8.22 = 98.64. Its inputs are in the source or the question, and code worked it out again          |
| Source corrected              | A number appears in a different passage than the one cited; that source is added                                                               |
| Read the value off the scan   | The text of this table row may mix two printed rows (see Known limitations), so the value is not certified                                      |
| May be from the wrong row     | The question names one row of a table, but the answer's value stands in another. The row asked about is marked, so it can be read there          |
| Compare the formula with the book | The answer contains a formula. Its numbers are checked, but not whether it is put together as in the book                                  |
| No number to check here       | The answer contains no number of its own, so nothing was checked. Read the source                                                              |
| Do not use this answer        | A number appears in none of the passages. The model gets one retry with the failing numbers named; if it still fails, the answer is hidden      |
| No answer found               | The 5 best passages do not answer the question. "Look further" reads the 10 ranked after them                                                  |

**Ask follow-ups.** Decisions take more than one question, so each answer can be followed by "and for 4.0 mm?" or "which of the two is lighter?". The model first writes the follow-up out as a full question, which is shown as "Understood as: ..." and can be changed. "That clause" is replaced by the clause the last answer came from. That question is then answered from the books and checked like any other: earlier answers help to understand the question, but are never a source. One link opens the whole conversation, and all its answers can be copied with their sources. Any question can be copied, or edited and asked again; editing an earlier one starts a new chat from that point and keeps the old chat in the sidebar. Stop ends an answer that is no longer wanted, which also frees the model for the next question.

**Come back to earlier chats.** The sidebar lists them by day, with search. Each one can be renamed, linked to or deleted, and a delete can be undone for a few seconds. The list is kept in the visitor's own browser, so deleting a chat clears it there; the audit record on the server stays.

**Ask for pages.** "Where is hollow steel mentioned?" or "give me the pages that talk about hollow steel", then "what about stainless steel?", then "now pages that talk about both". The model works out which topics are meant, their other names, and whether they must be on the same page. Code then searches every piece of the three books, so the list is complete for those words, not limited to the 5 passages a normal answer reads. The words searched for are shown and can be changed. Pages with the topic in a heading come first, and passages that seem to be about it in other words are listed separately.

The page has a light and a dark mode. It follows the device until the button in the sidebar is used. On a phone, the sidebar slides in and the book page opens over the conversation.

**Find a table.** Search the 625 tables by a few words, a clause or an IS code. Filter a table's rows, click a row to see it marked on the scan, copy it with its source, or download the table as CSV. No LLM is involved, so it answers at once.

---

## How it works

```
3 scanned PDFs
   |  OCR (Docling)                       ocr_all.py
   v
text fragments with page positions
   |  cut into clauses, tables, captions  parse.py
   v
11,396 pieces, each with book, clause, PDF page, printed page and highlight box
   |  build the search index              search.py build
   v
keyword index (SQLite FTS5) + meaning vectors (qwen3-embedding 0.6B)

question (a follow-up is first written out in full)               follow_up.py
   |  exact lookup + keyword search + meaning search, merged    search.py
   v
top 5 passages
   |  LLM writes the answer with citations                       answer_writer.py
   v
answer
   |  every number checked against the cited passage             checker.py
   v
checked answer + proof on the scan + audit record              evidence.py, app.py, audit_log.py
```

`pipeline.py` runs the question steps in order: search, write, check, and one retry if the check fails. When a question states something ("Confirm that ...") and the model finds no answer, it is asked once more whether the sources say something different, so a wrong statement is corrected instead of only refused. A request for a list of pages goes to `page_finder.py` instead, where the model only reads the request and code finds the pages. "Find all pages" under an answer lists every page on its topic.

The steps are plain Python with no RAG framework such as LangChain. The flow is short and fixed, the web app needs only five packages, and every step can be read, tested and logged on its own.

**Reading the books.** The PDFs contain only page images, so every page goes through OCR. Docling reads the text, rebuilds tables row by row, writes standalone formulas as LaTeX and labels drawings, which are skipped.

**Cutting into pieces.** The books are organised by numbered clauses (1.4.5.1, 1.4.5.2), so each clause is one piece, and a formula stays with the sentence that explains it. Each table is one piece with its rows stored as data. Figure captions are kept so a question about a figure still finds its page. Every piece records its book, chapter, clause, PDF page, the page number printed in the book (which engineers quote), and its position on the page as fractions of the page size.

**Search.** Engineers ask in three ways, and each needs a different method:

- naming a number ("Explain clause 3.9.7", "Table 1.10"): **exact lookup**
- using the book's words ("thermocole roof insulation"): **keyword search** (BM25)
- using other words ("slipping" when the book says "sliding"): **meaning search** (embeddings)

The three ranked lists are merged with reciprocal rank fusion, which combines ranks rather than scores, because the methods score on different scales. A named clause or table gets a head start so it is never pushed down. Each method also keeps its own first choice in the final 5 (the "seat rule"), so one confident method is never outvoted by two lukewarm ones.

**Off-topic questions.** When even the closest passage is far from the question, the model does not read and the page says so at once, with a button to have the passages read anyway. When no answer is found and a word is misspelt, the page suggests the corrected question.

**Writing the answer.** The LLM receives the 5 numbered passages and five rules: use only the passages, cite after every sentence, copy numbers exactly, reply "NOT FOUND" when the passages do not answer, and answer first then explain. Temperature is 0, so the same question gives the same answer.

**Checking the answer.** Ordinary code, not an LLM, finds every number in every sentence and looks for it in the passages that sentence cites. Numbers from the question and from the passage labels (clause, table and page numbers) are always allowed. A calculation written out in the answer is worked out again: it passes only if its inputs are known and the result is right.

**Showing the proof.** Also ordinary code. For a table, it finds the one row that holds the most of the question's and the answer's numbers, and marks it at the position OCR recorded for its cells, corrected for the tilt of the scan. For text, it finds the closest sentence. When two rows fit equally well, or no sentence holds at least half of the answer, it does not pick one: the whole table or passage is marked instead.

---

## Lookup tables

Every table in the books is stored as columns and rows that software can read directly, with no LLM involved. For example, Table 1.10 (Part 1, clause 1.4.4, printed page 26):

```
columns: Building Component | Hot Dry And Hot Humid Zones.U Max. W/(m²K) | ...TPI Max. | ...
rows:    Roof               | 2.33                                       | 100         | ...
         Exposed wall       | 2.56                                       | 125         | ...
```

So "maximum U value for a roof in a hot dry zone" is the value 2.33 from a known table, clause and page. Other software can use the same lookup over HTTP:

| Request                                 | Returns                                                                                       |
| --------------------------------------- | --------------------------------------------------------------------------------------------- |
| `GET /api/tables?q=square hollow`     | Matching tables: id, title, source, columns, number of rows                                   |
| `GET /api/tables/part1-t06533`        | One table: columns, rows, source, rows to check against the scan, position of each row        |
| `GET /api/tables/part1-t06533/csv`    | The same table as CSV, with the source and any warning on every row                           |

Page lists work the same way: `POST /api/pages` with `{"topics": [{"name": "bamboo", "names": ["bamboo"]}, {"name": "termites", "names": ["termite"]}], "together": true}` returns every page that mentions both.

All 625 tables are also in `parsed/units.jsonl` (built by `parse.py`).

---

## Results

Measured on a test set of 45 questions with answer keys (book, page, a phrase the correct passage must contain, and the fact a correct answer must state, all taken from the book), plus 10 questions the books do not answer. The target passages were chosen at random from every chapter, and the questions cover four styles: naming a clause or table, using the book's words, using other words, and asking for a table value.

**Search** (full report: [evals/retrieval_report.md](evals/retrieval_report.md))

| Setup                                                          | Correct passage first | Correct passage in top 5  |
| -------------------------------------------------------------- | --------------------- | ------------------------- |
| Keyword search only                                            | 62%                   | 89%                       |
| Meaning search only                                            | 82%                   | 96%                       |
| **Final: exact + keyword + meaning, with the seat rule** | **80%**         | **100%** (45 of 45) |

The LLM reads the top 5, so "in top 5" is the number that matters.

**Answers** (full reports: [evals/correctness_report.md](evals/correctness_report.md), [evals/answer_report.md](evals/answer_report.md), [evals/checker_report.md](evals/checker_report.md))

| Check                                       | Result                                                        |
| ------------------------------------------- | ------------------------------------------------------------- |
| States the fact the book gives              | 42 of 42 (3 questions have no single fact to check)           |
| Cites a passage that contains the answer    | 45 of 45                                                      |
| Cites exactly the passage in the answer key | 42 of 45 (the books repeat some facts in more than one place) |
| Wrongly says "not found"                    | 0 of 45                                                       |
| Refuses questions the books do not answer   | 10 of 10, including 6 that use the books' own words           |
| Checker verdict                             | 44 verified, 1 corrected (a citation moved to the right passage), 10 not found |

**New phrasings** (full report: [evals/paraphrase_report.md](evals/paraphrase_report.md)). 15 of the test questions were each rewritten 2 more ways (shorter, with abbreviations, or in other words) and run through the whole system.

| Check                          | Result   |
| ------------------------------ | -------- |
| Correct passage in top 5       | 29 of 30 |
| States the fact the book gives | 28 of 30 |
| Wrongly says "No answer found" | 2 of 30  |

The 2 misses: "seas" instead of the book's "oceans" put the correct passage at rank 11, and "SHS" for square hollow section found the right table, but the model did not connect the abbreviation to it.

"Look further" on those 2 questions answers the first correctly and still says "No answer found" for the second. On the 10 questions the books do not answer, it refuses all 10.

**Follow-ups** (full report: [evals/follow_up_report.md](evals/follow_up_report.md)). 19 messages sent after an earlier question: 14 that depend on it and 5 new topics. All 19 were understood, and all 19 answers were right. They were also used while building this feature, so new conversations will do somewhat worse.

**Page lists.** 12 requests in different wordings, compared with a separate plain reading of every piece. Every expected page was listed: 15 of 15 for hollow steel sections, 54 of 54 for stainless steel, 206 of 206 for aluminium, 13 of 13 for glass with stainless steel, 5 of 5 for termite control, 2 of 2 for bamboo with termites, 17 of 17 for bamboo, 12 of 12 for geotextiles, and 5 of 5 for the exact words "hollow steel". Where a topic has another name ("hollow section" for hollow steel) or its words are close together but not side by side, more pages are listed. All 9 ordinary questions with similar words, such as "Where should weep holes be provided?", were answered normally.

**Row marking.** 8,133 of 8,350 table rows (97%) have a known place on the scan. For the rest, the whole table is marked.

**Speed** on the 8 core server: typical 15 to 30 seconds (median 21), the kilogram question 75 seconds, the pascal question with its retry 67 seconds, the hollow section question 150 to 200 seconds. Almost all the time is spent reading the 5 passages, not writing.

---

## Design choices

| Choice                                  | Reason                                                                                                                                                                                                                              | Evidence                                                                                                                                                                   |
| --------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Docling for OCR                         | Keeps each number in its table row, labels drawings so they can be skipped, MIT licence allows commercial use                                                                                                                       | 30 of 30 rows paired correctly on the hardest test table (a unit conversion table), against 28 of 30 for Marker. [experiments/ocr_comparison/](experiments/ocr_comparison/) |
| Cut by clause, not by length            | Keeps formulas with their explanation and tables whole                                                                                                                                                                              | 9,523 clause pieces, 625 tables, 1,248 captions. [parsed/stats.txt](parsed/stats.txt)                                                                                       |
| Three search methods plus the seat rule | Each method finds questions the others miss                                                                                                                                                                                         | 100% in top 5, against 96% for the best single method                                                                                                                      |
| No reranker and no vector database      | The correct passage is already in the top 5 for every test question; 11,396 vectors fit in one numpy array searched in milliseconds                                                                                                 | Chroma gave the same results; LangChain with standard chunks found fewer. [experiments/langchain_comparison/](experiments/langchain_comparison/) |
| qwen3 4B instruct                       | States the book's fact in 40 of 41 answers, against 38 of 41 for the 7B model and 36 of 41 for the 1.7B model (same prompts); about 1.7 times faster than the 7B on a CPU, half the memory                                          | Answer runs in [evals/answers/](evals/answers/)                                                                                                                             |
| Full tables in the prompt               | A value can sit in any row; shortening long tables hides rows an engineer may ask about                                                                                                                                             | The hollow section question is answered only when the full table is sent                                                                                                   |
| A number checker in plain code          | Checks the citation is honest instead of trusting the model to follow instructions                                                                                                                                                  | A self test built from real failure cases, and a run over 400 saved answers                                                                                                |
| 8 core CPU server                       | Measured at 2, 4 and 8 cores: 47 s, 24 s and 14 s typical. 4 to 8 cores gave 1.7 times the speed for 2 times the price, so 16 would add little. The live server, a different 8 core machine, measures 21 s typical on the same test | [experiments/speedtest/](experiments/speedtest/)                                                                                                                            |

---

## Audit trail

Every answer the site gives is appended as one line to `logs/audit.jsonl`. A record holds:

- the question, the answer shown, the checker's verdict and any citation it added
- each of the 5 passages with how it was found, for example "keyword search rank 15, meaning search rank 3"
- the LLM's raw answer before checking, and the first attempt if there was a retry
- both model names and the timings

"Full audit of this answer" shows the record as a readable page: where each number came from, the passages read and how each was found, and the model's own words before the check. The same record is available as data at `/api/record/<id>`. Record ids are random, so records cannot be listed by guessing.

**Feedback and use:** each answer can be marked useful or not, with a line on what was wrong. That, and each Stop, table search, table opened and audit trail opened, goes to a separate file, `logs/events.jsonl`, so an answer's own record never changes after it is written.

**Privacy:** the logs keep what people type and what they open. The only thing stored about the visitor is the label of the link they used, if it had one (`/?from=friend`). The start page says that this is saved.

---

## Offline and security

**The LLM cannot reach the internet.** The server runs three Docker containers:

| Container | Networks           | Job                                                              |
| --------- | ------------------ | ---------------------------------------------------------------- |
| caddy     | public and private | HTTPS (certificate from Let's Encrypt) and forwarding to the app |
| app       | private only       | search, checking, page images, audit log                         |
| ollama    | private only       | the LLM and the embedding model                                  |

The private network is marked internal in Docker, so it has no route out. This is verified on the server: asked to download a model, the ollama container fails to even look up the download server, and the app container cannot open any website.

**Only the web is exposed.** The cloud firewall opens ports 22, 80 and 443. A scan from outside finds only those three; Ollama (11434) and the app (8000) cannot be reached. SSH accepts keys only. Plain http redirects to https.

**Input handling.** The model's output is shown as plain text, never as HTML. Questions must be 3 to 500 characters. Page images are served only for part1 to part3 and real page numbers.

---

## Run it yourself

### What you need

- Python 3.11 and [uv](https://docs.astral.sh/uv/) (or pip)
- [Ollama](https://ollama.com)
- The three book PDFs in the project folder, named `Indian railway cilivil engg part 1.pdf` (and part 2, part 3). They are not in this repository.
- An NVIDIA graphics card for the OCR step. Everything after OCR runs on a CPU.

### 1. Install

```bash
ollama pull qwen3-embedding:0.6b
ollama pull qwen3:4b-instruct

uv venv envs/docling --python 3.11 && uv pip install -p envs/docling docling     # OCR and parsing
uv venv envs/app --python 3.11 && uv pip install -p envs/app -r deploy/requirements.txt   # everything else
```

Two environments, because Docling needs large libraries the web app never uses. On Linux and macOS, use `envs/app/bin/python` where this guide says `envs/app/Scripts/python`.

### 2. Build the data (once)

```bash
envs/docling/Scripts/python ocr_all.py      # about 40 minutes on a graphics card -> ocr_out/
envs/docling/Scripts/python parse.py        # about 25 seconds -> parsed/units.jsonl, parsed/stats.txt
envs/app/Scripts/python search.py build     # about 12 minutes -> index/units.db, index/emb.npy
envs/app/Scripts/python table_positions.py  # about 30 seconds -> index/table_positions.json
```

`ocr_all.py` saves every 50 pages, and a rerun skips batches already done.

### 3. Run

```bash
envs/app/Scripts/python -m uvicorn app:app --port 8000
```

Open http://localhost:8000. The API is described at http://localhost:8000/docs.

From the command line, without the web page:

```bash
envs/app/Scripts/python pipeline.py "How many pounds are there in one kilogram?"
envs/app/Scripts/python pipeline.py "How many pounds are there in one kilogram?" --cpu 2   # limit to 2 CPU cores
```

### 4. Deploy to a server

On a fresh Ubuntu server with Docker, from your own machine:

```bash
sh deploy/push_to_vm.sh ubuntu@SERVER_IP
```

This copies the committed files, the search index and the PDFs, installs Ollama, downloads the two models, then starts the three containers with HTTPS on `SERVER-IP-WITH-DASHES.sslip.io`. The cloud firewall must allow ports 22, 80 and 443. After the server restarts, run `sh ~/fabrik/deploy/up.sh` on it.

---

## Tests and evaluation

| Command                                            | What it does                                                                                                 | Needs         |
| -------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ | ------------- |
| `python tests/test_correctness.py`               | The fact matching used by the correctness evaluation                                                         | nothing       |
| `python tests/test_labels.py`                    | Passage labels use a table's own appendix number                                                             | nothing       |
| `python tests/test_checker.py`                   | The checker's self test, built from real failure cases                                                       | nothing       |
| `python tests/test_evidence.py`                  | The marked row, quoted sentence and large value; nothing when unsure                                         | nothing       |
| `python tests/test_follow_up.py`                 | When a rewritten follow-up is used, and when the typed words are kept                                        | nothing       |
| `python tests/test_page_finder.py`               | Reading the page request, combining topics, and dropping unsafe names                                        | nothing       |
| `python tests/test_events.py`                    | Feedback is saved apart from the answers                                                                     | nothing       |
| `python tests/test_wrong_statement.py` | A wrong statement is asked about a second time, and stays refused when that fails | nothing |
| `python tests/test_reading_order.py` | A follow-up keeps the passages just read in their order |
| `python tests/test_spelling.py` | Misspelt words get a suggestion; real words are left alone |
| `python tests/test_table_positions.py`           | Row positions are in order and on the right page                                                             | parsed units, index |
| `python tests/test_search.py`                    | Search finds 4 passages confirmed by eye on the real pages                                                   | index, Ollama |
| `python evals/eval_retrieval.py`                 | The 45 question search test, 5 setups compared                                                               | index, Ollama |
| `python evals/eval_answers.py qwen3:4b-instruct` | The full answer test; saves every answer to `evals/answers/`                                               | index, Ollama |
| `python evals/eval_correctness.py`               | Does each saved answer state the fact the book gives; every fact is first confirmed to be in its key passage | parsed units  |
| `python evals/eval_paraphrases.py`               | The 30 new phrasings through search, the LLM and the checker                                                 | index, Ollama |
| `python evals/eval_look_further.py`              | "Look further" on the 2 missed phrasings and the 10 questions the books do not answer                        | index, Ollama |
| `python evals/eval_follow_ups.py`                | 19 follow-ups and new topics through the whole system                                                        | index, Ollama |
| `python evals/eval_page_finder.py`               | Page lists against a separate plain reading of every piece                                                   | index, Ollama |
| `python evals/eval_checker.py`                   | The checker over every saved answer                                                                          | index         |
| `python evals/answer_report.py`                  | Compares saved answer runs                                                                                   | index         |

Run each with `envs/app/Scripts/python`. The questions and answer keys are in [evals/questions.json](evals/questions.json).

---

## Repository layout

| Path                                       | Contents                                                                   |
| ------------------------------------------ | -------------------------------------------------------------------------- |
| `ocr_all.py`, `parse.py`               | Building the data: OCR, then cutting into pieces                           |
| `search.py`                              | Building the index, and the three searches with fusion and the seat rule   |
| `table_positions.py`                     | Finds where each table row is printed on the scan                          |
| `answer_writer.py`                       | The prompt and the LLM call                                                |
| `checker.py`                             | The number checker                                                         |
| `follow_up.py`                           | Writes a follow-up out as a full question                                  |
| `spelling.py` | Suggests a corrected question when no answer was found |
| `page_finder.py`                         | Lists every page that mentions one topic, or several together              |
| `evidence.py`                            | Finds the row or sentence that proves an answer                            |
| `pipeline.py`                            | Runs search, writing and checking in order                                 |
| `app.py`                                 | The web endpoints                                                          |
| `page_renderer.py`                       | Draws book pages as images, cached on disk                                 |
| `audit_log.py`                           | Writes and finds audit records                                             |
| `ollama_client.py`, `config_loader.py` | Talking to Ollama, reading the settings                                    |
| `config.json`                            | Every setting, with a note on each                                         |
| `static/`                                | The web page: `index.html`, `style.css`, `icons.svg` and one script per job in `js/` (asking, sidebar, book page, tables, audit) |
| `deploy/`                                | Docker Compose, Caddy, and the server setup scripts                        |
| `tests/`                                 | Pass or fail tests                                                         |
| `evals/`                                 | The test questions, evaluation scripts, reports and every saved answer run |
| `experiments/`                           | The OCR tool comparison and the server size test                           |
| `parsed/stats.txt`                       | Counts and weak spots from parsing                                         |

---

## Configuration

Every tunable value is in [config.json](config.json), with a note explaining it. The main ones:

| Setting                   | Value                | Meaning                                                                                                         |
| ------------------------- | -------------------- | --------------------------------------------------------------------------------------------------------------- |
| `answer_model`          | qwen3:4b-instruct    | The LLM                                                                                                         |
| `embedding_model`       | qwen3-embedding:0.6b | The model for meaning search                                                                                    |
| `passages_per_answer`   | 5                    | Passages the LLM reads                                                                                          |
| `rrf_k`                 | 60                   | Reciprocal rank fusion constant                                                                                 |
| `context_window_tokens` | 24,576               | Large enough for the 5 largest pieces together; a prompt that would not fit is refused rather than silently cut |
| `max_clause_chars`      | 2,000                | Long clauses are split into parts of about this size                                                            |

`OLLAMA_URL` in the environment overrides `ollama_url`; Docker uses this to point at the ollama container.

---

## Known limitations

- **The checker proves a number is in the cited passage, not that it is the right number.** A value from the neighbouring row of the same table passes. A warning appears when the question names a row and the value stands only in another one, but it needs the row's name written as in the table. The marked row next to the answer is the other defence.
- **Only numbers are checked**, not words or units. Some tables, such as the hollow section table, print no units at all: the model adds them, and the page says so. Small numbers like 2 or 5 prove little, since they appear almost everywhere.
- **Formulas are not checked.** They are shown as in print (with KaTeX, served by the app itself), but the check compares only numbers, so a wrong symbol or a swapped fraction would pass. OCR also misreads some: it read "½" as a letter in clause 3.9.3.1. The page asks the engineer to compare them with the book.
- **OCR is imperfect.** Small spelling slips occur, formulas inside a sentence come out as plain text, and 3 tables lost their row structure (part 1 pages 244 and 902, part 2 page 135). The page image is always shown next to the answer.
- **Drawings are not read.** The brief asks to skip them, so only their captions are searchable. When the answer is printed inside a drawing (Figure 4.6 shows weep holes at 1 m centres behind an abutment), the system says "No answer found" and lists the figure among the closest passages, so the engineer can read it on the page.
- **"No answer found" can hide a partial answer.** The model replies "NOT FOUND" when no passage fully answers the question, even if one of them says something useful about it. The closest passages are listed for this reason.
- **Some table labels name the wrong clause.** Untitled tables take the last clause seen before them. When a table's text starts with its own appendix number (13 passages, such as the hollow section table, Appendix 19.13), that number is used; other untitled tables can still show the clause before them. The page is always correct.
- **251 of 625 tables have no title**, and 161 pieces have a printed page number estimated from the neighbouring pages.
- **139 table rows may mix two printed rows.** On crooked scans, OCR sometimes takes cells of one row from two printed lines. These rows (in 54 tables, a few of them false alarms) are found by comparing cell positions. An answer resting on one is not certified, and the table view and CSV carry a warning. Smaller mixes can go unnoticed.
- **Only simple, written out calculations.** "How much would 12 metres weigh?" works, because the answer shows 12 × 8.22 = 98.64 and code repeats it. The check proves the arithmetic, not that it was the right calculation to do. Structural design is not attempted.
- **Comparisons need both sides in the passages.** "How do hot rolled and cold rolled sheets differ?" is answered. "What is the difference between square and rectangular hollow sections?" gets "No answer found", because the books describe them together and never state the difference.
- **Page lists find words.** A page about the topic that uses none of the words searched for is not in the count. The words can be edited, and a few passages close in meaning are offered separately.
- **One question at a time.** A second visitor waits for the first answer to finish or be stopped.
- **Unusual wording can miss.** A synonym the book does not use, or an abbreviation, can push the right passage out of the top 5 or keep the model from using it (2 of 30 new phrasings; "Look further" recovers one).
- **The test set is small and written by us.** 45 questions means one question is about 2%. The seat rule was designed using these same questions.

---

## Roadmap

1. **Test with real questions from Fabrik's engineers.** The most useful next step: it measures search and the checker on the questions that actually get asked.
2. **Repair the 139 mixed rows** by rebuilding each row from its cell positions, then rebuilding the index and rerunning the tests.
3. **Faster answers for big tables** by sending only the matching rows, once more table questions are in the test set to prove no row is lost.
4. **Fix untitled table labels** by attaching each table to the clause that refers to it.
5. **Compare more model families** (Llama, Gemma, Phi) on the same test set.
6. **Read-only tools for other systems**, for example over MCP: search the books, fetch a clause, look up a table value. The engineer still makes the final decision.
7. **A database for the audit log** once traffic grows; finding a record now reads the file from the top.
