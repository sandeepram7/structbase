"""Turns text into vectors with the embedding model.

Every vector has length 1, so multiplying two of them gives their cosine similarity directly."""

import numpy as np

from shared.config_loader import load_config
from shared.ollama_client import OllamaClient

CONFIG = load_config()


class Embedder:
    def __init__(self, client: OllamaClient):
        self.client = client

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        """One row per text."""
        vectors = np.array(self.client.embed(CONFIG["embedding_model"], texts), dtype=np.float32)
        lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / lengths

    def embed_question(self, question: str) -> np.ndarray:
        """The model expects an instruction before a question, but not before a passage."""
        return self.embed_passages([CONFIG["query_instruction"] + question])[0]
