"""/?page=release-notes: version history (src/app/[locale]/release-notes/page.tsx)."""

from __future__ import annotations

from dash import html

from utils import constants as C
from utils.content import releases
from utils.i18n import get_dictionary

TYPE_CLS = {"release": "type-release", "feature": "type-feature", "improvement": "type-improvement"}
MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    "fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"],
}


def title(locale: str, params: dict) -> str:
    return get_dictionary(locale)["releases"]["title"]


def _month(iso: str, locale: str) -> str:
    year, month = iso[:4], int(iso[5:7])
    return f"{MONTHS[locale][month - 1]} {year}"


def layout(locale: str, params: dict):
    t = get_dictionary(locale)["releases"]
    items = []
    for i, r in enumerate(releases()):
        items.append(
            html.Li(
                [
                    html.Span(className="release-dot current" if i == 0 else "release-dot", **{"aria-hidden": "true"}),
                    html.Div(
                        [
                            html.Span(f"v{r['version']}", className="release-version"),
                            html.Span(t["types"][r["type"]], className=f"release-type {TYPE_CLS[r['type']]}"),
                            html.Span(_month(r["date"], locale), className="text-xs muted"),
                            html.Span(t["current"], className="release-current") if i == 0 else None,
                        ],
                        className="release-meta",
                    ),
                    html.H2(r["title"][locale], className="release-title"),
                    html.Ul([html.Li([html.Span(className="release-bullet", **{"aria-hidden": "true"}), html.Span(item)], className="release-item") for item in r["items"][locale]], className="release-items"),
                ],
                className="release",
            )
        )
    return html.Div(
        [
            html.Div(t["title"], className="eyebrow-strong"),
            html.H1(t["heading"], className="detail-title mt-1"),
            html.P([t["intro"], " ", html.A("pim-pam.net", href=C.PIM_PAM_URL, className="link-accent"), "."], className="muted mt-2"),
            html.Ol(items, className="release-list"),
        ],
        className="container-3xl release-page",
    )
