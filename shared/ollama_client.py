"""A small client for a local Ollama server, using only the standard library.

Nothing in here is specific to this project, so it can be copied into any other project that
talks to Ollama."""

import contextlib
import json
import socket
from contextvars import ContextVar
from http.client import HTTPConnection, HTTPSConnection
from urllib.parse import urlsplit


class OllamaError(Exception):
    """Ollama could not be reached, or it refused the request."""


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


# Whoever may want to stop a request sets this before making it
stop_signal: ContextVar[StopSignal] = ContextVar("stop_signal")


class OllamaClient:
    def __init__(self, base_url: str, timeout_seconds: float):
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        """One vector per text."""
        reply = self._post("/api/embed", {"model": model, "input": texts})
        return reply["embeddings"]

    def chat(self, model: str, messages: list[dict], options: dict, think: bool | None = None) -> dict:
        """The full response: the text is in ["message"]["content"], the timings sit beside it.

        think=False switches off the hidden reasoning of models that have it. None leaves the field
        out, because models without that mode reject it."""
        body = {"model": model, "messages": messages, "stream": False, "options": options}
        if think is not None:
            body["think"] = think
        return self._post("/api/chat", body)

    def _post(self, path: str, body: dict) -> dict:
        signal = stop_signal.get(None) or StopSignal()
        connection = self._make_connection()

        try:
            connection.connect()
            signal.connection = connection
            if signal.is_stopped:
                raise StoppedError

            url_path = urlsplit(self.base_url + path).path
            connection.request("POST", url_path, json.dumps(body), {"Content-Type": "application/json"})
            response = connection.getresponse()
            reply = response.read()
        except OSError as error:
            if signal.is_stopped:
                raise StoppedError from None
            raise OllamaError(str(error)) from error
        finally:
            signal.connection = None
            connection.close()

        if response.status != 200:
            reason = reply.decode(errors="replace")[:200]
            raise OllamaError(f"Ollama answered {response.status}: {reason}")
        return json.loads(reply)

    def _make_connection(self) -> HTTPConnection:
        url = urlsplit(self.base_url)
        connection_class = HTTPSConnection if url.scheme == "https" else HTTPConnection
        return connection_class(url.hostname, url.port, timeout=self.timeout_seconds)
