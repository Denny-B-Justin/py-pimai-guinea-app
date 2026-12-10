"""/?page=prefecture&pcode=<P-code>: one prefecture and its communes (src/app/[locale]/prefectures/[pcode]/page.tsx)."""

from __future__ import annotations

from dash import dcc, html

from utils import constants as C
from utils.components import small_tile, status_chip, th
from utils.coverage import commune_coverage, prefecture_coverage
from utils.data_access import table
from utils.i18n import fmt, get_dictionary, page_href, tpl
from utils.sorting import collate_key


def _find(pcode: str):
    p = next((x for x in prefecture_coverage() if x["pcode"] == pcode), None)
    meta = next((x for x in table("prefectures") if x["pcode"] == pcode), None)
    return (p, meta) if p and meta else (None, None)


def title(locale: str, params: dict) -> str | None:
    p, _ = _find(params.get("pcode", ""))
    return p["name"] if p else None


def layout(locale: str, params: dict):
    pcode = params.get("pcode", "")
    p, meta = _find(pcode)
    if not p:
        return None
    d = get_dictionary(locale)
    t, tc = d["prefectures"], d["communes"]
    f = lambda n: fmt(n, locale)  # noqa: E731
    rows = sorted((c for c in commune_coverage() if c["prefecture_pcode"] == pcode), key=lambda c: collate_key(c["name"]))
    pct = round(100 * p["n_with_report"] / p["n_communes"]) if p["n_communes"] else 0
    region = f"{t['region']} {p['admin_region']}" if locale == "fr" else f"{p['admin_region']} {t['region']}"
    sub = [f"{region} · {p['natural_region']}"]
    if meta.get("code_2025"):
        sub += [f" · {t['cols']['code2025']} ", html.Span(meta["code_2025"], className="mono text-color")]
    sub += [" · P-code ", html.Span(p["pcode"], className="mono")]
    return html.Div(
        [
            html.Nav([dcc.Link(t["breadcrumb"], href=page_href(locale, C.PAGE_PREFECTURES), className="crumb-link"), f" / {p['admin_region']}"], className="breadcrumb"),
            html.H1(p["name"], className="detail-title mt-2"),
            html.Div(sub, className="muted"),
            html.Div(
                [
                    small_tile(t["tiles"]["communes"], p["n_communes"], tpl(t["tiles"]["expected"], {"n": f(p["expected_communes"])})),
                    small_tile(t["tiles"]["withReport"], p["n_with_report"], f"{pct}%"),
                    small_tile(t["tiles"]["dselOnly"], p["n_pdl_only"]),
                    small_tile(t["tiles"]["none"], p["n_without_assessment"]),
                    small_tile(t["tiles"]["fndl"], p["n_fndl"]),
                    small_tile(t["tiles"]["bp"], p["n_bp2024"]),
                    small_tile(t["tiles"]["population"], f(p["population_2024"]), tpl(t["tiles"]["women"], {"n": f(meta.get("population_f_2024"))})),
                ],
                className="tiles-7 mt-5",
            ),
            html.Div(
                html.Table(
                    [
                        html.Thead(
                            html.Tr(
                                [
                                    th(tc["cols"]["code"]),
                                    th(tc["cols"]["commune"]),
                                    th(tc["cols"]["type"]),
                                    th(tc["cols"]["assessment"]),
                                    th(tc["cols"]["tools"], True),
                                    th(tc["cols"]["provider"]),
                                    th(tc["cols"]["fndl"], True),
                                    th(tc["cols"]["bp"], True),
                                    th(tc["cols"]["polygon"]),
                                ]
                            )
                        ),
                        html.Tbody(
                            [
                                html.Tr(
                                    [
                                        html.Td(r["code"], className="mono-xs muted"),
                                        html.Td(dcc.Link(r["name"], href=page_href(locale, C.PAGE_COMMUNE, code=r["code"]), className="row-link")),
                                        html.Td(r["type"], className="muted"),
                                        html.Td(status_chip(r["status"], d["statusShort"][r["status"]])),
                                        html.Td(f"{r['n_tools']}/9" if r["status"] == "report" and r["n_tools"] is not None else "–", className="text-right"),
                                        html.Td(r["provider"] or "–", className="muted"),
                                        html.Td(r["n_fndl"], className="text-right"),
                                        html.Td(r["n_bp2024"], className="text-right"),
                                        html.Td(r["adm3_pcode"] or html.Span(tc["none"], className="accent4"), className="muted"),
                                    ]
                                )
                                for r in rows
                            ]
                        ),
                    ],
                    className="data",
                ),
                className="card overflow-auto mt-5",
            ),
        ],
        className="container page-pad",
    )
