"""Shared layout pieces: header, language switcher, footer, tiles, chips and key/value rows."""

from __future__ import annotations

from urllib.parse import urlencode

import dash
from dash import dcc, html

from utils import constants as C
from utils.content import current_version
from utils.i18n import get_dictionary, page_href

GLOBE = html.Img(
    src="data:image/svg+xml;utf8,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%238a93a8' stroke-width='1.8'%3E"
    "%3Ccircle cx='12' cy='12' r='9'/%3E%3Cpath d='M3 12h18M12 3c2.5 3 2.5 15 0 18M12 3c-2.5 3-2.5 15 0 18'/%3E%3C/svg%3E",
    alt="",
    className="icon-16",
)
CHEVRON = html.Img(
    src="data:image/svg+xml;utf8,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%238a93a8' stroke-width='2'%3E"
    "%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E",
    alt="",
    className="icon-12",
)
DOWNLOAD_ICON = html.Img(
    src="data:image/svg+xml;utf8,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='2'%3E"
    "%3Cpath d='M12 3v12m0 0l-4-4m4 4l4-4M4 17v2a2 2 0 002 2h12a2 2 0 002-2v-2'/%3E%3C/svg%3E",
    alt="",
    className="icon-14",
)


def asset(name: str) -> str:
    return dash.get_asset_url(name)


def server_path(path: str) -> str:
    """URL of a Flask route (downloads, API, documents) under the Posit Connect content path."""
    return dash.get_relative_path(path)


# ------------------------------------------------------------------------------------------------- header


def language_switcher(locale: str, query: dict) -> html.Details:
    label = get_dictionary(locale)["header"]["language"]
    items = []
    for code in C.LOCALES:
        q = {**query, "lang": code}
        items.append(
            html.Li(
                dcc.Link(
                    [html.Span(C.LOCALE_NAMES[code]), html.Span(code, className="lang-code")],
                    href="?" + urlencode(q),
                    className="lang-option" + (" is-current" if code == locale else ""),
                ),
                role="option",
                **{"aria-selected": "true" if code == locale else "false"},
            )
        )
    return html.Details(
        [
            html.Summary([GLOBE, html.Span(locale, className="uppercase"), CHEVRON], className="lang-button", title=label, **{"aria-label": label}),
            html.Ul(items, className="lang-menu", role="listbox"),
        ],
        className="lang-switcher",
    )


def header(locale: str, query: dict) -> html.Header:
    d = get_dictionary(locale)
    nav = [
        (C.PAGE_HOME, d["nav"]["home"]),
        (C.PAGE_COMMUNES, d["nav"]["communes"]),
        (C.PAGE_PREFECTURES, d["nav"]["prefectures"]),
        (C.PAGE_ASSESSMENTS, d["nav"]["assessments"]),
        (C.PAGE_CLIMATE, d["nav"]["climate"]),
        (C.PAGE_DATA, d["nav"]["data"]),
        (C.PAGE_RELEASES, d["nav"]["releases"]),
    ]
    return html.Header(
        html.Div(
            [
                html.Div(
                    [
                        html.A(html.Img(src=asset(C.LOGO_FILE), alt="PIM-PAM", className="header-logo"), href=C.PIM_PAM_URL, title="PIM-PAM", className="header-logo-link"),
                        dcc.Link(
                            [html.Div(d["header"]["appName"], className="header-app-name"), html.Div(d["header"]["appSub"], className="header-app-sub")],
                            href=page_href(locale, C.PAGE_HOME),
                            className="header-app",
                        ),
                    ],
                    className="header-left",
                ),
                html.Div(
                    [
                        html.Nav([dcc.Link(label, href=page_href(locale, page), className="nav-link") for page, label in nav], className="header-nav"),
                        language_switcher(locale, query),
                    ],
                    className="header-right",
                ),
            ],
            className="header-inner",
        ),
        className="site-header",
    )


# ------------------------------------------------------------------------------------------------- footer


def footer(locale: str) -> html.Footer:
    d = get_dictionary(locale)
    t = d["footer"]
    return html.Footer(
        html.Div(
            [
                html.Div([html.Img(src=asset(C.LOGO_FILE), alt="PIM-PAM", className="footer-logo"), html.P(t["about"], className="footer-about")]),
                html.Div(
                    [
                        html.Div(t["sources"], className="footer-title"),
                        html.Ul(
                            [
                                html.Li(t["srcAssessments"]),
                                html.Li(t["srcInvestments"]),
                                html.Li([t["srcBoundaries"], " ", html.A("HDX", href=C.HDX_COD_AB_URL, className="link-accent"), ", CC BY-IGO"]),
                                html.Li([t["srcPopulation"], " ", html.A("HDX COD-PS", href=C.HDX_COD_PS_URL, className="link-accent"), ", CC BY-IGO"]),
                            ],
                            className="footer-list",
                        ),
                    ],
                    className="footer-col",
                ),
                html.Div(
                    [
                        html.Div(t["links"], className="footer-title"),
                        html.Ul(
                            [
                                html.Li(html.A("pim-pam.net", href=C.PIM_PAM_URL, className="footer-link")),
                                html.Li(dcc.Link(d["nav"]["data"], href=page_href(locale, C.PAGE_DATA), className="footer-link")),
                                html.Li(html.A(t["download"], href=server_path("/downloads/communes.geojson"), className="footer-link")),
                                html.Li(dcc.Link(f"{d['nav']['releases']} · v{current_version()}", href=page_href(locale, C.PAGE_RELEASES), className="footer-link")),
                            ],
                            className="footer-list",
                        ),
                        html.P(t["copyright"], className="footer-copy"),
                    ],
                    className="footer-col",
                ),
            ],
            className="footer-inner",
        ),
        className="site-footer",
    )


# ------------------------------------------------------------------------------------------------- small pieces


def stat_tile(label: str, value, sub: str | None = None, accent: str | None = None) -> html.Div:
    """StatTile.tsx: uppercase label, large value, optional sub line."""
    if isinstance(value, (int, float)):
        value = f"{value:,}"
    return html.Div(
        [
            html.Div(label, className="tile-label"),
            html.Div(value, className="tile-value", style={"color": accent} if accent else None),
            html.Div(sub, className="tile-sub") if sub else None,
        ],
        className="card stat-tile",
    )


def small_tile(label: str, value, sub: str | None = None) -> html.Div:
    """Prefecture page tile (smaller label and value)."""
    return html.Div(
        [html.Div(label, className="tile-label-sm"), html.Div(value, className="tile-value-sm"), html.Div(sub, className="tile-sub") if sub else None],
        className="card small-tile",
    )


def evidence_tile(label: str, value, sub: str | None = None) -> html.Div:
    return html.Div(
        [html.Div(label, className="tile-label-sm"), html.Div(value, className="tile-value"), html.Div(sub, className="tile-sub") if sub else None],
        className="evidence-tile",
    )


STATUS_CHIP = {"report": "chip-accent2", "pdl_only": "chip-accent3", "none": "chip-accent4"}


def chip(text: str, cls: str = "", **kwargs) -> html.Span:
    return html.Span(text, className=f"chip {cls}".strip(), **kwargs)


def status_chip(status: str, label: str) -> html.Span:
    return chip(label, STATUS_CHIP[status])


def yes_no(v: bool, yes: str, no: str) -> html.Span:
    return chip(yes if v else no, "chip-accent2" if v else "chip-neutral")


def kv_row(k: str, v, value_class: str = "") -> html.Div:
    """Row of a definition list: muted key on the left, value on the right."""
    return html.Div([html.Dt(k, className="muted"), html.Dd(v, className=f"kv-value {value_class}".strip())], className="kv-row")


def section_title(text: str, cls: str = "") -> html.H2:
    return html.H2(text, className=f"section-title {cls}".strip())


def eyebrow(text: str, cls: str = "") -> html.Div:
    return html.Div(text, className=f"eyebrow {cls}".strip())


def bar(pct: float, cls: str = "bar-fill") -> html.Div:
    return html.Div(html.Div(className=cls, style={"width": f"{pct}%"}), className="bar-track")


def th(label: str, right: bool = False) -> html.Th:
    return html.Th(label, className="text-right" if right else None)
