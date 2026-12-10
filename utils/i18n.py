"""Dictionaries (English / French), placeholder filling, number formatting and in-app links."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from urllib.parse import urlencode

from utils.constants import DEFAULT_LOCALE, I18N_DIR, LOCALES, PAGE_HOME


@lru_cache(maxsize=None)
def get_dictionary(locale: str) -> dict:
    """All interface strings for a locale (data/i18n/<locale>.json, ported from src/i18n/dictionaries)."""
    if locale not in LOCALES:
        locale = DEFAULT_LOCALE
    with open(I18N_DIR / f"{locale}.json", encoding="utf-8") as fh:
        return json.load(fh)


def has_locale(value: str | None) -> bool:
    return value in LOCALES


def locale_from_accept_language(header: str | None) -> str:
    """First supported language of an Accept-Language header, English by default."""
    for part in (header or "").split(","):
        code = part.strip().split(";")[0].lower()[:2]
        if code in LOCALES:
            return code
    return DEFAULT_LOCALE


_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def tpl(text: str, values: dict) -> str:
    """Replace {name} placeholders: tpl("{a} of {b}", {"a": 1, "b": 2}) -> "1 of 2"."""
    return _PLACEHOLDER.sub(lambda m: str(values[m.group(1)]) if m.group(1) in values else m.group(0), text)


def _group(int_part: str, sep: str) -> str:
    out = []
    while len(int_part) > 3:
        out.insert(0, int_part[-3:])
        int_part = int_part[:-3]
    out.insert(0, int_part)
    return sep.join(out)


def number(n, locale: str = "en") -> str:
    """Same output as JavaScript Number.toLocaleString for en-US / fr-FR (at most 3 decimals)."""
    if n is None:
        return "–"
    neg = n < 0
    n = abs(n)
    if isinstance(n, float) and not n.is_integer():
        s = f"{round(n, 3):.3f}".rstrip("0").rstrip(".")
    else:
        s = str(int(round(n)))
    int_part, _, frac = s.partition(".")
    group_sep, dec_sep = (",", ".") if locale != "fr" else (" ", ",")
    body = _group(int_part, group_sep) + (dec_sep + frac if frac else "")
    return ("-" if neg else "") + body


def fmt(n, locale: str) -> str:
    """Formatted number or an en dash when missing (src/i18n/config.ts fmt)."""
    return "–" if n is None else number(n, locale)


def page_href(locale: str, page: str = PAGE_HOME, **params) -> str:
    """Relative link inside the app: page_href("fr", "commune", code="GN-BOK-BOF-07") -> "?page=commune&lang=fr&code=...".

    Links are relative (they start with "?"), so they keep working under the content path that Posit Connect assigns.
    """
    query = {"page": page, "lang": locale}
    query.update({k: v for k, v in params.items() if v not in (None, "")})
    return "?" + urlencode(query)
