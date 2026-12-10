"""Static content: release notes and the commune register data dictionary (ported from src/data/*.ts)."""

from __future__ import annotations

import json
from functools import lru_cache

from utils.constants import CONTENT_DIR


@lru_cache(maxsize=None)
def releases() -> list[dict]:
    """Newest first."""
    with open(CONTENT_DIR / "releases.json", encoding="utf-8") as fh:
        return json.load(fh)


def current_version() -> str:
    return releases()[0]["version"]


@lru_cache(maxsize=None)
def data_dictionary() -> dict:
    """{"registerFields": [...], "viewFields": [...]} with name, type, source, description, detail, example."""
    with open(CONTENT_DIR / "data_dictionary.json", encoding="utf-8") as fh:
        return json.load(fh)
