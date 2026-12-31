"""Would LangChain and a vector database have found the answers better than our own search?

  envs/langchain/Scripts/python experiments/langchain_comparison/compare.py build   (once, after make_pages.py)
  envs/langchain/Scripts/python experiments/langchain_comparison/compare.py test    (writes report.md)

Both sides use the same OCR text, the same embedding model with the same question instruction, and the
same questions. Three things are separated:
  how the text is cut    LangChain's standard splitter (1,000 and 2,000 characters), the same with headings
                         kept, or our clauses and tables
  where vectors live     Chroma, a vector database, or one numpy array
  how results are mixed  vectors alone, LangChain's hybrid search, a reranker on top, or our search

The standard side gets some help its tutorials do not give: table padding is squeezed out so that more
real text fits in a chunk, and its keyword search ignores capitals and punctuation, as ours does."""

import html
import json
import re
import sys
import time
from pathlib import Path

import chromadb
import numpy as np
from langchain_chroma import Chroma
from langchain_classic.retrievers import ContextualCompressionRetriever, EnsembleRetriever
from langchain_community.document_compressors import FlashrankRerank
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document
from flashrank import Ranker
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

PROJECT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_DIR))
from answering.search import CONFIG, HybridSearch  # noqa: E402
from evals.eval_retrieval import is_correct  # noqa: E402
from pipeline import build_pipeline  # noqa: E402
from prepare.build_index import make_search_text  # noqa: E402

WORK_DIR = PROJECT_DIR / "cache/langchain"
OVERLAP = 200
CANDIDATES = CONFIG["candidates_per_search_method"]
BATCH = 64
RERANKED = 30  # results the reranker reads for each question
RERANKER = "ms-marco-MiniLM-L-12-v2"


class QuestionEmbeddings(OllamaEmbeddings):
    """Adds the instruction qwen3-embedding expects before a question, exactly as shared/embedder.py does."""

    def embed_query(self, text: str) -> list[float]:
        return super().embed_query(CONFIG["query_instruction"] + text)


def read_pages() -> list[Document]:
    pages = []
    with open(WORK_DIR / "pages.jsonl", encoding="utf-8") as file:
        for page in map(json.loads, file):
            text = re.sub(r"-{4,}", "---", re.sub(r" {2,}", " ", html.unescape(page["text"])))
            if text.strip():
                pages.append(Document(text, metadata={"book": page["book"], "page": page["page"]}))
    return pages


def split_pages(size: int) -> list[Document]:
    return RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=OVERLAP).split_documents(read_pages())


def split_with_headings() -> list[Document]:
    """1,000 character chunks that each start with the heading they sit under and the first line of their
    page, so a table row keeps its title. A heading stays in force on the next pages until a new one comes."""
    splitter = MarkdownHeaderTextSplitter([("#", "heading"), ("##", "heading")], strip_headers=False)
    chunks, book, heading = [], None, ""
    for page in read_pages():
        if page.metadata["book"] != book:
            book, heading = page.metadata["book"], ""
        first_line = page.page_content.strip().split("\n")[0][:200]
        sections = splitter.split_text(page.page_content)
        for section in sections:
            heading = section.metadata.get("heading", heading)
            section.metadata = {**page.metadata, "context": "\n".join(dict.fromkeys([heading, first_line]))}
        chunks += RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=OVERLAP).split_documents(sections)
    for chunk in chunks:
        chunk.page_content = f"{chunk.metadata.pop('context')}\n{chunk.page_content}"
    return chunks


CUTS = {
    "1,000 character chunks": ("chunks_1000", lambda: split_pages(1000)),
    "2,000 character chunks": ("chunks_2000", lambda: split_pages(2000)),
    "1,000 character chunks with headings": ("chunks_headed", split_with_headings),
}


def open_store(name: str) -> Chroma:
    return Chroma(
        client=chromadb.PersistentClient(str(WORK_DIR / "chroma")),
        collection_name=name,
        collection_metadata={"hnsw:space": "cosine"},
        embedding_function=QuestionEmbeddings(model=CONFIG["embedding_model"], base_url=CONFIG["ollama_url"]),
    )


def build() -> None:
    for cut, (name, split) in CUTS.items():
        store, chunks, started = open_store(name), split(), time.time()
        for start in range(store._collection.count(), len(chunks), BATCH):  # carries on after a stop
            store.add_documents(chunks[start : start + BATCH], ids=[str(i) for i in range(start, min(start + BATCH, len(chunks)))])
            if start % (BATCH * 20) == 0:
                print(f"{cut}: {start} of {len(chunks)}, {time.time() - started:.0f} s", flush=True)
        print(f"{cut}: {store._collection.count()} chunks stored", flush=True)

    # Our own pieces, with the vectors build_index.py already made: only the place they are kept changes
    index, collection = build_pipeline().search, open_store("our_pieces")._collection
    units = index.store.get_all()
    for start in range(0, len(units), 1000):
        part = units[start : start + 1000]
        collection.upsert(
            ids=[str(i) for i in range(start, start + len(part))],
            embeddings=index.vectors[start : start + len(part)],
            documents=[make_search_text(unit) for unit in part],
            metadatas=[{"unit": start + i} for i in range(len(part))],
        )
    print(f"our pieces: {collection.count()} stored", flush=True)


def read_questions() -> dict[str, list[tuple[str, dict]]]:
    """Two sets: the 45 our search was developed on, and 30 rewrites written after it was finished."""
    tests = json.loads((PROJECT_DIR / "evals/questions.json").read_text(encoding="utf-8"))["questions"]
    rewrites = json.loads((PROJECT_DIR / "evals/paraphrases.json").read_text(encoding="utf-8"))["rewrites"]
    by_question = {test["q"]: test for test in tests}
    return {
        "45 test questions": [(test["q"], test) for test in tests],
        "30 rewrites": [(new, by_question[old]) for old, news in rewrites.items() for new in news],
    }


def as_result(document: Document) -> dict:
    return {
        "book": document.metadata["book"],
        "pdf_pages": [document.metadata["page"]],
        "text": document.page_content,
    }


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def make_setups(index: HybridSearch) -> dict:
    """Name -> a function giving the ten best results for a question."""
    setups = {}
    for cut, (name, split) in CUTS.items():
        vectors = open_store(name).as_retriever(search_kwargs={"k": CANDIDATES})
        keyword = BM25Retriever.from_documents(split(), preprocess_func=words, k=CANDIDATES)
        hybrid = EnsembleRetriever(retrievers=[keyword, vectors], weights=[0.5, 0.5])
        retrievers = {"Chroma": vectors, "Chroma + BM25": hybrid}
        if name == "chunks_headed":
            ranker = Ranker(model_name=RERANKER, cache_dir=str(WORK_DIR), max_length=512)
            retrievers["Chroma + BM25 + reranker"] = ContextualCompressionRetriever(
                base_compressor=FlashrankRerank(client=ranker, top_n=10),
                base_retriever=hybrid | (lambda documents: documents[:RERANKED]),
            )
        for mix, retriever in retrievers.items():
            setups[f"LangChain, {cut}, {mix}"] = lambda question, retriever=retriever: [
                as_result(document) for document in retriever.invoke(question)[:10]
            ]
    # Small chunks are found, but the LLM would read the whole page each one is on
    page_texts = {(page.metadata["book"], page.metadata["page"]): page for page in read_pages()}
    small = open_store("chunks_1000")
    setups["LangChain, finds 1,000 character chunks, reads whole pages"] = lambda question: [
        as_result(page_texts[place])
        for place in dict.fromkeys(
            (document.metadata["book"], document.metadata["page"])
            for document in small.similarity_search(question, k=CANDIDATES)
        )
    ][:10]
    ours_in_chroma = open_store("our_pieces")
    setups["Our pieces, in Chroma"] = lambda question: [
        index.store.get_by_row(document.metadata["unit"]) for document in ours_in_chroma.similarity_search(question, k=10)
    ]
    setups["Our pieces, in numpy (vectors only)"] = lambda question: index.search(
        question, top_k=10, methods=("meaning",), use_seat_rule=False
    )
    setups["StructBase search, as it runs"] = lambda question: index.search(question)
    return setups


def compare_speed(index: HybridSearch) -> tuple[float, float, float]:
    """Milliseconds per search in numpy and in Chroma, and the share of Chroma's top 5 that is truly the top 5."""
    collection = open_store("our_pieces")._collection
    questions = [question for group in read_questions().values() for question, _ in group]
    vectors = np.array(index.embedder.client.embed(CONFIG["embedding_model"], [CONFIG["query_instruction"] + q for q in questions]))
    vectors = (vectors / np.linalg.norm(vectors, axis=1, keepdims=True)).astype(np.float32)
    collection.query(query_embeddings=vectors[:1], n_results=5)  # the first call loads the index
    started = time.perf_counter()
    exact = [set(np.argsort(-(index.vectors @ vector))[:5].tolist()) for vector in vectors]
    numpy_ms = (time.perf_counter() - started) * 1000 / len(vectors)
    started = time.perf_counter()
    found = [
        {int(name) for name in collection.query(query_embeddings=vector[None], n_results=5, include=[])["ids"][0]}
        for vector in vectors
    ]
    chroma_ms = (time.perf_counter() - started) * 1000 / len(vectors)
    return numpy_ms, chroma_ms, float(np.mean([len(a & b) / 5 for a, b in zip(exact, found, strict=True)]))


def test() -> None:
    index, sets = build_pipeline().search, read_questions()
    report = [
        "# LangChain and a vector database, next to our own search",
        "",
        "Same OCR text, same embedding model, same questions. A result counts when it comes from the right page and "
        "holds the key phrase of the answer. The LLM reads the top 5.",
        "",
        "| Search | Questions | First result right | In the top 5 | In the top 10 | Characters in the top 5 |",
        "|---|---|---|---|---|---|",
    ]
    misses = ["", "## Not in the top 5", ""]
    for name, search in make_setups(index).items():
        for set_name, questions in sets.items():
            ranks, sizes, missed = [], [], []
            for question, answer_key in questions:
                results = search(question)
                rank = next((n for n, result in enumerate(results, 1) if is_correct(result, answer_key)), None)
                ranks.append(rank or 99)
                sizes.append(sum(len(re.sub(r" {2,}", " ", result["text"])) for result in results[:5]))
                if ranks[-1] > 5:
                    missed.append(f"{question} ({'rank ' + str(rank) if rank else 'not in the top 10'})")
            count = [f"{sum(rank <= limit for rank in ranks)} of {len(ranks)}" for limit in (1, 5, 10)]
            if name.startswith("StructBase"):
                count[2] = "gives 5"
            report.append(f"| {name} | {set_name} | {' | '.join(count)} | {np.mean(sizes):,.0f} |")
            print(report[-1], flush=True)
            misses += [f"**{name}, {set_name}**", "", *(f"- {question}" for question in missed or ["none"]), ""]

    report += ["", "## Can the chunks answer at all?", ""]
    for cut, (_, split) in CUTS.items():
        chunks = [as_result(chunk) for chunk in split()]
        broken = [q for q, key in sets["45 test questions"] if not any(is_correct(chunk, key) for chunk in chunks)]
        report.append(f"- {cut}: {len(chunks):,} chunks. Key phrase cut apart or missing: {broken or 'none'}")
    numpy_ms, chroma_ms, overlap = compare_speed(index)
    report += [
        "",
        "## Numpy or Chroma, same vectors",
        "",
        f"- numpy, compares with every vector: {numpy_ms:.1f} ms per question",
        f"- Chroma, default settings: {chroma_ms:.1f} ms per question; {overlap:.1%} of its top 5 are the true top 5",
    ]
    text = "\n".join(report + misses) + "\n"
    (Path(__file__).parent / "report.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    {"build": build, "test": test}[sys.argv[1]]()
