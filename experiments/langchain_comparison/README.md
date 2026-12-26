# LangChain and a vector database, next to our own search

Would a standard RAG setup have found the right passages just as well? Both sides use the same OCR text, embedding model and questions. Full numbers: [report.md](report.md).

| Search | 45 test questions, in the top 5 | 30 rewrites, in the top 5 |
|---|---|---|
| LangChain's splitter (1,000 characters) + Chroma | 38 | 26 |
| The same, with BM25 keyword search | 40 | 24 |
| Every chunk keeps its heading and table title, with BM25 | 39 | 25 |
| The same, with a reranker on top | 38 | 27 |
| Finds small chunks, reads the whole page | 42 | 30 |
| Our pieces in Chroma, vectors only | 43 | 30 |
| Our pieces in numpy, vectors only | 43 | 30 |
| StructBase search, as it runs | 45 | 29 |

**What it shows**

- **The best LangChain setup comes close.** Finding small chunks and reading the whole page gets 42 and 30. But the model then reads about 17,000 characters instead of 4,800, and on a CPU reading is most of the waiting time.
- **How the text is cut matters most.** The same vectors and database find 43 instead of 38 when the pieces are clauses and whole tables. In equal chunks, the row for a 72 x 72 x 4.8 mm section is separated from the words "hollow section", so it is not found.
- **The database changes nothing at this size.** Chroma and numpy returned the same results. Both take 1 to 3 ms, in an answer that takes about 20 seconds.
- **Exact lookup finds the numbers.** "Explain clause 3.9.7" is missed by every setup without it.

**Limits**

- The 45 questions were written from our own pieces and our search was developed on them, which favours it. The rewrites were written after it was finished.
- Only finding the passage was compared, not the written answers.
- The LangChain side was not tuned further than this. It could be given our pieces and exact lookup too, and would then do as well.

**Run it** (after the OCR and index steps in the main README):

```
uv venv --python 3.11 envs/langchain
uv pip install --python envs/langchain/Scripts/python.exe langchain-classic langchain-community langchain-chroma langchain-ollama langchain-text-splitters rank-bm25 flashrank "tokenizers<0.22" numpy
envs/docling/Scripts/python experiments/langchain_comparison/make_pages.py
envs/langchain/Scripts/python experiments/langchain_comparison/compare.py build
envs/langchain/Scripts/python experiments/langchain_comparison/compare.py test
```
