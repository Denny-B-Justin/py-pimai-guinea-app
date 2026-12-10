"""/?page=data: sources, method, database, data dictionary and downloads (src/app/[locale]/data/page.tsx)."""

from __future__ import annotations

from dash import html

from utils import constants as C
from utils.components import chip, server_path
from utils.content import data_dictionary
from utils.data_access import data_source_label
from utils.i18n import get_dictionary, tpl

SOURCE_CLS = {"ocha": "chip-accent3", "piu": "chip-accent2", "derived": "chip-accent4", "codps": "chip-neutral"}
ORDER = ["ocha", "piu", "derived", "codps"]
UC_TABLE_LIST = ", ".join(fqn.rsplit(".", 1)[-1] for fqn, _ in C.UC_TABLES.values())


def title(locale: str, params: dict) -> str:
    return get_dictionary(locale)["data"]["title"]


def _h(text: str):
    return html.H2(text, className="data-h2")


def _field_table(fields: list[dict], locale: str, numbered: bool = False):
    t = get_dictionary(locale)["data"]["dictionary"]
    head = ([html.Th("#")] if numbered else []) + [html.Th(t["cols"]["variable"]), html.Th(t["cols"]["type"]), html.Th(t["cols"]["description"]), html.Th(t["cols"]["source"])]
    rows = []
    for i, f in enumerate(fields):
        cells = [html.Td(i + 1, className="align-top muted")] if numbered else []
        cells += [
            html.Td(
                [html.Div(f["name"], className="mono-xs white"), html.Div(f"{t['example']} {f['example']}", className="dict-example") if f.get("example") else None],
                className="align-top wrap",
            ),
            html.Td(t["types"][f["type"]], className="align-top nowrap muted"),
            html.Td([html.Div(f["description"][locale]), html.Div(f["detail"][locale], className="text-xs muted mt-05")], className="dict-desc align-top wrap"),
            html.Td(chip(t["sources"][f["source"]], f"{SOURCE_CLS[f['source']]} nowrap"), className="align-top"),
        ]
        rows.append(html.Tr(cells))
    return html.Div(html.Table([html.Thead(html.Tr(head)), html.Tbody(rows)], className="data"), className="card overflow-auto mt-3")


def _data_dictionary(locale: str):
    t = get_dictionary(locale)["data"]["dictionary"]
    dd = data_dictionary()
    register, view = dd["registerFields"], dd["viewFields"]
    counts = {s: sum(1 for f in register if f["source"] == s) for s in ORDER}
    xlsx = server_path("/downloads/commune-register-data-dictionary.xlsx")
    return html.Div(
        [
            html.P(tpl(t["lead"], {"n": len(register), "ocha": counts["ocha"], "piu": counts["piu"], "derived": counts["derived"]}), className="muted"),
            html.Div([chip(f"{t['sources'][s]} · {counts[s]}", SOURCE_CLS[s]) for s in ORDER if counts[s] > 0], className="chip-row mt-3"),
            _field_table(register, locale, numbered=True),
            html.H3(t["viewTitle"], className="dict-h3"),
            html.P(
                [t["viewLead1"], " ", html.Span("v_commune_coverage", className="mono"), " ", t["viewLead2"], " ", html.Span("/api/coverage", className="mono"), "."],
                className="text-sm muted mt-1",
            ),
            _field_table(view, locale),
            html.Ul(
                [html.Li([chip(t["sources"][s], f"{SOURCE_CLS[s]} shrink-0 mt-05"), html.Span(t["legend"][s])], className="legend-item") for s in ORDER],
                className="legend-list mt-4",
            ),
            html.P(html.A(t["download"], href=xlsx, className="link-accent"), className="mt-3"),
        ],
        className="mt-2",
    )


def layout(locale: str, params: dict):
    t = get_dictionary(locale)["data"]
    link = lambda label, path: html.A(label, href=server_path(path), className="link-accent")  # noqa: E731
    return html.Div(
        [
            html.H1(t["title"], className="page-title"),
            html.P([t["intro"], " ", html.Span(data_source_label(), className="mono text-color"), "."], className="muted mt-2"),
            _h(t["units"]),
            html.P(t["unitsText"], className="muted mt-2"),
            _h(t["assessments"]),
            html.P([t["assessmentsText1"], html.Span(" Consolidation of 9 Tools Datasets / November 2025 2", className="mono"), t["assessmentsText2"]], className="muted mt-2"),
            _h(t["investments"]),
            html.P(t["investmentsText"], className="muted mt-2"),
            _h(t["indicators"]),
            html.P(t["indicatorsText"], className="muted mt-2"),
            _h(t["database"]),
            html.P(
                [
                    t["databaseText1"],
                    " ",
                    html.Span(UC_TABLE_LIST, className="mono"),
                    " ",
                    t["databaseText2"],
                    " ",
                    html.Span(f"{C.UC_TABLE_PREFIX}v_commune_coverage", className="mono"),
                    " ",
                    t["databaseText3"],
                    " ",
                    html.Span(f"{C.UC_TABLE_PREFIX}v_prefecture_coverage", className="mono"),
                    t["databaseText4"],
                    " ",
                    html.Span("migration/", className="mono"),
                    t["databaseText5"],
                    " ",
                    html.Span("assessment_tool_outputs", className="mono"),
                    " ",
                    t["databaseText6"],
                ],
                className="muted mt-2",
            ),
            _h(t["evidenceTitle"]),
            html.P(t["evidenceText1"], className="muted mt-2"),
            html.P([t["evidenceText2"], " ", html.Span("assessment_evidence, hazard_events, second_round_questions", className="mono"), "."], className="muted mt-2"),
            _h(t["dictionary"]["title"]),
            _data_dictionary(locale),
            _h(t["downloads"]),
            html.Ul(
                [
                    html.Li([link("communes.geojson", "/downloads/communes.geojson"), f" — {t['dlCommunes']}"]),
                    html.Li([link("prefectures.geojson", "/downloads/prefectures.geojson"), f" — {t['dlPrefectures']}"]),
                    html.Li([link("commune-register-data-dictionary.xlsx", "/downloads/commune-register-data-dictionary.xlsx"), f" — {t['dlDictionary']}"]),
                    html.Li([link("evidence-measures-and-questions.xlsx", "/downloads/evidence-measures-and-questions.xlsx"), f" — {t['dlEvidence']}"]),
                    html.Li([link("/api/evidence", "/api/evidence"), f" — {t['dlEvidenceApi']}"]),
                    html.Li([link("/api/coverage", "/api/coverage"), f" — {t['dlApi']}"]),
                ],
                className="bullet-list muted mt-2",
            ),
            _h(t["sources"]),
            html.Ul(
                [
                    html.Li(t["src1"]),
                    html.Li([t["src2"], " ", html.A("HDX", href=C.HDX_COD_AB_URL, className="link-accent"), t["ccLicence"]]),
                    html.Li([t["src3"], " ", html.A("HDX", href=C.HDX_COD_PS_URL, className="link-accent"), t["ccLicence"]]),
                ],
                className="bullet-list muted mt-2",
            ),
        ],
        className="container-narrow page-pad",
    )
