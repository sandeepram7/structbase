"""A small client for a local Ollama server, using only the standard library.

Nothing in here is specific to this project, so it can be copied into any other project that
talks to Ollama."""

import json
import urllib.request


class OllamaClient:
    def __init__(self, base_url: str, timeout_seconds: float = 900):
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def _post(self, path: str, body: dict) -> dict:
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
            return json.load(response)

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        """One embedding vector per input text."""
        return self._post("/api/embed", {"model": model, "input": texts})["embeddings"]

    def chat(self, model: str, messages: list[dict], options: dict, think: bool | None = None) -> dict:
        """The full Ollama response: the reply is in ["message"]["content"], timings sit alongside it.

        think=False switches off the hidden reasoning of models that support it (qwen3). It is left
        out of the request when None, because models without a thinking mode reject the field."""
        body = {"model": model, "messages": messages, "stream": False, "options": options}
        if think is not None:
            body["think"] = think
        return self._post("/api/chat", body)
