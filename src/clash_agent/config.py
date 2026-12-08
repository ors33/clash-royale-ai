from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def load_settings() -> dict[str, Any]:
    path = Path(os.getenv("CLASH_CONFIG", ROOT / "config" / "settings.yaml"))
    if not path.is_absolute():
        path = ROOT / path
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


SETTINGS = load_settings()
BRIDGE_TOKEN = os.getenv("BRIDGE_TOKEN", "change-me-to-a-long-random-secret")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_ENABLED = os.getenv("GEMINI_DECISION_ENABLED", "false").lower() in {"1", "true", "yes"}
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-decision-1")
TEMPLATES_DIR = ROOT / "templates"
DATA_DIR = ROOT / "data"
