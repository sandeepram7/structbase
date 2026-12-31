"""Reads config.json, the one place where every setting lives."""

import json
import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent


def load_config() -> dict:
    config = json.loads((PROJECT_DIR / "config.json").read_text(encoding="utf-8"))

    # Inside Docker the LLM is another container, so its address comes from the environment
    config["ollama_url"] = os.environ.get("OLLAMA_URL", config["ollama_url"])
    return config
