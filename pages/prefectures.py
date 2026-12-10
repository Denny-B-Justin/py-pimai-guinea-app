"""/?page=prefectures: coverage table of the 33 project prefectures (src/app/[locale]/prefectures/page.tsx)."""

from __future__ import annotations

from dash import dcc, html

from utils import constants as C
from utils.components import bar, th
from utils.coverage import prefecture_coverage
from utils.data_access import table
from utils.i18n import fmt, get_dictionary, page_href
from utils.sorting import collate_key


def title(locale: str, params: dict) -> str:
    return get_dictionary(locale)["prefectures"]["title"]


def layout(locale: str, params: dict):
    t = get_dictionary(locale)["prefectures"]
    codes = {p["pcode"]: p.get("code_2025") for p in table("prefectures")}
    rows = sorted((p for p in prefecture_coverage() if p["in_project"]), key=lambda p: (collate_key(p["admin_region"]), collate_key(p["name"])))
    body = []
    for p in rows:
        pct = round(100 * p["n_with_report"] / p["n_communes"]) if p["n_communes"] else 0
        body.append(
            html.Tr(
                [
                    html.Td(dcc.Link(p["name"], href=page_href(locale, C.PAGE_PREFECTURE, pcode=p["pcode"]), className="row-link")),
                    html.Td(codes.get(p["pcode"]) or "–", className="mono-xs muted"),
                    html.Td(p["admin_region"], className="muted"),
                    html.Td(p["natural_region"], className="muted"),
                    html.Td(fmt(p["expected_communes"], locale), className="text-right muted"),
                    html.Td(p["n_communes"], className="text-right"),
                    html.Td(p["n_with_report"], className="text-right"),
                    html.Td(html.Span([html.Span(bar(pct, "bar-fill-accent2"), className="coverage-bar"), f"{pct}%"], className="coverage-cell"), className="text-right"),
                    html.Td(p["n_pdl_only"], className="text-right"),
                    html.Td(p["n_without_assessment"], className="text-right"),
                    html.Td(p["n_without_polygon"], className="text-right"),
                    html.Td(p["n_fndl"], className="text-right"),
                    html.Td(p["n_bp2024"], className="text-right"),
                    html.Td(fmt(p["population_2024"], locale), className="text-right"),
                ]
            )
        )
    cols = t["cols"]
    return html.Div(
        [
            html.H1(t["title"], className="page-title"),
            html.P(t["lead"], className="page-lead"),
            html.Div(
                html.Table(
                    [
                        html.Thead(
                            html.Tr(
                                [
                                    th(cols["prefecture"]),
                                    th(cols["code2025"]),
                                    th(cols["region"]),
                                    th(cols["natural"]),
                                    th(cols["expected"], True),
                                    th(cols["inGazetteer"], True),
                                    th(cols["withReport"], True),
                                    th(cols["coverage"], True),
                                    th(cols["dselOnly"], True),
                                    th(cols["none"], True),
                                    th(cols["noPolygon"], True),
                                    th(cols["fndl"], True),
                                    th(cols["bp"], True),
                                    th(cols["population"], True),
                                ]
                            )
                        ),
                        html.Tbody(body),
                    ],
                    className="data",
                ),
                className="card overflow-auto",
            ),
        ],
        className="container page-pad",
    )
