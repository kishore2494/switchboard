"""Paths, settings and the clock. Everything tunable lives in files under config/, policies/, prompts/."""
from __future__ import annotations

import datetime as dt
import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

CONFIG = ROOT / "config"
CATALOG = ROOT / "catalog"
POLICIES = ROOT / "policies"
PROMPTS = ROOT / "prompts"
DATA = ROOT / "data"
SOURCES = DATA / "sources"
DOCS = DATA / "docs"
FIXTURES = DATA / "fixtures"
VAR = ROOT / "var"            # runtime state: checkpoints, ledger, caches (git-ignored)
VAR.mkdir(exist_ok=True)


@lru_cache
def models() -> dict:
    return yaml.safe_load((CONFIG / "models.yaml").read_text())


@lru_cache
def policy(name: str) -> dict:
    return yaml.safe_load((POLICIES / f"{name}.yaml").read_text())


def prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text()


def today() -> dt.date:
    """The agent's idea of 'today'. SWITCHBOARD_TODAY pins it so tests and evals are reproducible."""
    pinned = os.getenv("SWITCHBOARD_TODAY")
    return dt.date.fromisoformat(pinned) if pinned else dt.date.today()


def paypal_mode() -> str:
    """'mock' (default) or 'sandbox'. Sandbox needs PAYPAL_CLIENT_ID and PAYPAL_CLIENT_SECRET in .env."""
    return os.getenv("PAYPAL_MODE", "mock").lower()
