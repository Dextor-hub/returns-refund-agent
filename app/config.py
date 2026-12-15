"""Paths, settings and the policy file, loaded once."""
from __future__ import annotations

import os
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = Path(os.getenv("POLICY_PATH", ROOT / "policy.yaml"))
DEFAULT_DB_PATH = Path(os.getenv("DB_PATH", ROOT / "data" / "store.db"))

# LLM settings. With no ANTHROPIC_API_KEY the app runs the offline mock agent.
MODEL = os.getenv("AGENT_MODEL", "claude-opus-5-5")
EFFORT = os.getenv("AGENT_EFFORT", "medium")
USE_FALLBACKS = os.getenv("AGENT_FALLBACKS", "1") == "1"
MAX_AGENT_TURNS = int(os.getenv("AGENT_MAX_TURNS", "8"))


def agent_mode() -> str:
    forced = os.getenv("AGENT_MODE")
    if forced in {"claude", "mock"}:
        return forced
    return "claude" if os.getenv("ANTHROPIC_API_KEY") else "mock"


@lru_cache(maxsize=1)
def load_policy() -> dict:
    with open(POLICY_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def reference_date() -> date:
    return date.fromisoformat(load_policy()["reference_date"])
