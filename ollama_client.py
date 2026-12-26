"""A small client for a local Ollama server, using only the standard library.

Nothing in here is specific to this project, so it can be copied into any other project that
talks to Ollama."""

import contextlib
import json
import socket
from contextvars import ContextVar
from http.client import HTTPConnection, HTTPSConnection
from urllib.parse import urlsplit


class StoppedError(Exception):
    """The request was stopped before the reply was complete."""


class StopSignal:
    """Lets another thread end a running request. Ollama stops working when its connection closes."""

    def __init__(self):
        self.is_stopped = False
        self.connection = None

    def stop(self) -> None:
        self.is_stopped = True
        if self.connection and self.connection.sock:
            with contextlib.suppress(OSError):  # already closed
                self.connection.sock.shutdown(socket.SHUT_RDWR)


# Set by whoever may want to stop the requests made from here on
stop_signal: ContextVar[StopSignal] = ContextVar("stop_signal")


class OllamaClient:
    def __init__(self, base_url: str, timeout_seconds: float = 900):
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def _post(self, path: str, body: dict) -> dict:
        url = urlsplit(self.base_url + path)
        connect = HTTPSConnection if url.scheme == "https" else HTTPConnection
        connection = connect(url.hostname, url.port, timeout=self.timeout_seconds)
        signal = stop_signal.get(None) or StopSignal()
        try:
            connection.connect()
            signal.connection = connection
            if signal.is_stopped:
                raise StoppedError
            connection.request("POST", url.path, json.dumps(body), {"Content-Type": "application/json"})
            response = connection.getresponse()
            reply = response.read()
        except OSError:
            if signal.is_stopped:
                raise StoppedError from None
            raise
        finally:
            signal.connection = None
            connection.close()
        if response.status != 200:
            raise OSError(f"Ollama answered {response.status}: {reply.decode(errors='replace')[:200]}")
        return json.loads(reply)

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
