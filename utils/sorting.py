"""Sorting helpers that reproduce the browser behaviour of the original tables."""

from __future__ import annotations

import unicodedata
from functools import cmp_to_key


def collate_key(s: str | None) -> tuple:
    """Approximation of String.prototype.localeCompare: accents and case are secondary differences."""
    s = s or ""
    base = "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch)).casefold()
    return (base, s.casefold(), s)


def locale_compare(a: str | None, b: str | None) -> int:
    ka, kb = collate_key(a), collate_key(b)
    return (ka > kb) - (ka < kb)


def sort_rows(rows: list[dict], key: str, direction: int) -> list[dict]:
    """CommuneTable sort: missing values last in both directions, ties broken by commune name."""

    def cmp(a: dict, b: dict) -> int:
        x, y = a.get(key), b.get(key)
        if x == y:
            return locale_compare(a["name"], b["name"])
        if x is None:
            return 1
        if y is None:
            return -1
        return (-1 if x < y else 1) * direction

    return sorted(rows, key=cmp_to_key(cmp))
