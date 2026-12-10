"""/?page=communes: filterable, sortable commune list with Excel download (CommuneTable.tsx)."""

from __future__ import annotations

from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from utils import constants as C
from utils.components import DOWNLOAD_ICON, status_chip, yes_no
from utils.coverage import commune_coverage
from utils.data_access import table
from utils.excel_export import communes_workbook
from utils.i18n import get_dictionary, number, page_href, tpl
from utils.sorting import sort_rows

COLUMNS = [
    ("code_2025", "code2025", False),
    ("name", "commune", False),
    ("type", "type", False),
    ("prefecture", "prefecture", False),
    ("status", "assessment", False),
    ("assessment_available", "fieldAssessment", False),
    ("investment_available", "investmentData", False),
    ("n_tools", "tools", True),
    ("documentation_index", "docIndex", True),
    ("provider", "provider", False),
    ("n_fndl", "fndl", True),
    ("n_bp2024", "bp", True),
    ("prefecture_population_2024", "pop", True),
    ("adm3_pcode", "polygon", False),
]
FILTERS = ["region", "prefecture", "status", "polygon", "field", "invest"]


def title(locale: str, params: dict) -> str:
    return get_dictionary(locale)["communes"]["title"]


def _regions() -> dict[str, str]:
    """prefecture name -> admin region"""
    return {p["name"]: p["admin_region"] for p in table("prefectures")}


def _dropdown(fid: str, value: str, options: list[tuple[str, str]], width: str | None = None):
    return dcc.Dropdown(
        id={"type": "commune-filter", "name": fid},
        options=[{"label": label, "value": val} for val, label in options],
        value=value,
        clearable=False,
        searchable=False,
        className="filter-select",
        style={"minWidth": width} if width else None,
    )


def layout(locale: str, params: dict):
    d = get_dictionary(locale)
    t, ss = d["communes"], d["statusShort"]
    rows = commune_coverage()
    regions = _regions()
    prefs = sorted({r["prefecture"] for r in rows})
    regs = sorted(set(regions.values()))
    get = lambda k: params.get(k, "") or ""  # noqa: E731
    return html.Div(
        [
            dcc.Store(id="communes-locale", data=locale),
            dcc.Store(id="communes-sort", data={"k": "prefecture", "d": 1}),
            dcc.Download(id="communes-download"),
            html.H1(t["title"], className="page-title"),
            html.P(t["lead"], className="page-lead"),
            html.Div(
                [
                    dcc.Input(id="communes-search", type="text", value="", placeholder=t["search"], debounce=0.25, className="text-input w-72"),
                    _dropdown("region", "", [("", t["allRegions"])] + [(r, r) for r in regs], "9.5rem"),
                    _dropdown("prefecture", get("prefecture"), [("", t["allPrefectures"])] + [(p, p) for p in prefs], "10rem"),
                    _dropdown("status", get("status"), [("", t["anyStatus"]), ("report", ss["report"]), ("pdl_only", ss["pdl_only"]), ("none", ss["none"])], "12rem"),
                    _dropdown("polygon", get("polygon"), [("", t["polygonAny"]), ("yes", t["polygonYes"]), ("no", t["polygonNo"])], "12.75rem"),
                    _dropdown("field", get("field"), [("", t["fieldAny"]), ("yes", t["fieldYes"]), ("no", t["fieldNo"])], "15rem"),
                    _dropdown("invest", get("invest"), [("", t["investAny"]), ("yes", t["investYes"]), ("no", t["investNo"])], "14rem"),
                    html.Span(id="communes-count", className="muted ml-auto"),
                    html.Button([DOWNLOAD_ICON, t["download"]], id="communes-download-btn", n_clicks=0, className="btn btn-primary btn-compact"),
                ],
                className="filter-bar",
            ),
            html.Div(html.Table(id="communes-table", className="data"), className="card table-scroll"),
        ],
        className="container page-pad",
    )


# ------------------------------------------------------------------------------------------------- filtering


def filter_rows(q: str, filters: dict[str, str], sort: dict) -> list[dict]:
    rows = commune_coverage()
    regions = _regions()
    ql = (q or "").strip().lower()
    region, pref, status, polygon, field, invest = (filters.get(k) or "" for k in FILTERS)

    def keep(r: dict) -> bool:
        if ql and not (
            ql in r["name"].lower()
            or ql in r["code"].lower()
            or ql in (r["code_2025"] or "").lower()
            or ql in (r["code_2025_prev"] or "").lower()
            or ql in r["prefecture"].lower()
        ):
            return False
        if region and regions.get(r["prefecture"]) != region:
            return False
        if pref and r["prefecture"] != pref:
            return False
        if status and r["status"] != status:
            return False
        if polygon and (polygon == "no") == bool(r["adm3_pcode"]):
            return False
        if field and (field == "yes") != r["assessment_available"]:
            return False
        if invest and (invest == "yes") != r["investment_available"]:
            return False
        return True

    return sort_rows([r for r in rows if keep(r)], sort["k"], sort["d"])


def _header(t: dict, sort: dict):
    cells = []
    for key, label_key, right in COLUMNS:
        arrow = (" ↑" if sort["d"] == 1 else " ↓") if sort["k"] == key else ""
        cells.append(html.Th(html.Button(t["cols"][label_key] + arrow, id={"type": "communes-sort-btn", "key": key}, n_clicks=0, className="th-sort"), className="text-right" if right else None))
    return html.Thead(html.Tr(cells))


def _body(rows: list[dict], locale: str):
    d = get_dictionary(locale)
    t, ss = d["communes"], d["statusShort"]
    out = []
    for r in rows:
        code_title = f"{t['cols']['code']}: {r['code']}" + (f" · {t['prevCode']}: {r['code_2025_prev']}" if r["code_2025_prev"] else "")
        out.append(
            html.Tr(
                [
                    html.Td(
                        [
                            r["code_2025"] or "–",
                            html.Span("!", className="flag", title=t["dupWarning"]) if r["code_2025_duplicate"] else None,
                            html.Span("*", className="flag", title=t["correctedWarning"]) if r["code_2025_corrected"] else None,
                        ],
                        className="mono-xs muted",
                        title=code_title,
                    ),
                    html.Td(dcc.Link(r["name"], href=page_href(locale, C.PAGE_COMMUNE, code=r["code"]), className="row-link")),
                    html.Td(r["type"], className="muted"),
                    html.Td(r["prefecture"]),
                    html.Td(status_chip(r["status"], ss[r["status"]])),
                    html.Td(yes_no(r["assessment_available"], t["yes"], t["no"])),
                    html.Td(yes_no(r["investment_available"], t["yes"], t["no"])),
                    html.Td(f"{r['n_tools']}/9" if r["status"] == "report" and r["n_tools"] is not None else "–", className="text-right"),
                    html.Td(str(round(r["documentation_index"])) if r["documentation_index"] is not None else "–", className="text-right"),
                    html.Td(r["provider"] or "–", className="muted"),
                    html.Td(r["n_fndl"], className="text-right"),
                    html.Td(r["n_bp2024"], className="text-right"),
                    html.Td(number(r["prefecture_population_2024"], locale) if r["prefecture_population_2024"] is not None else "–", className="text-right muted"),
                    html.Td(r["adm3_pcode"] or html.Span(t["none"], className="accent4"), className="muted"),
                ]
            )
        )
    return html.Tbody(out)


# ------------------------------------------------------------------------------------------------- callbacks


@callback(
    Output("communes-sort", "data"),
    Input({"type": "communes-sort-btn", "key": ALL}, "n_clicks"),
    State("communes-sort", "data"),
    prevent_initial_call=True,
)
def change_sort(clicks, sort):
    trig = ctx.triggered_id
    if not trig or not any(c for c in clicks if c):
        return no_update
    k = trig["key"]
    return {"k": k, "d": -sort["d"] if sort["k"] == k else 1}


@callback(
    Output("communes-table", "children"),
    Output("communes-count", "children"),
    Output("communes-download-btn", "title"),
    Output("communes-download-btn", "disabled"),
    Input("communes-search", "value"),
    Input({"type": "commune-filter", "name": ALL}, "value"),
    Input("communes-sort", "data"),
    State({"type": "commune-filter", "name": ALL}, "id"),
    State("communes-locale", "data"),
)
def render_table(q, values, sort, ids, locale):
    t = get_dictionary(locale)["communes"]
    filters = {i["name"]: v for i, v in zip(ids, values)}
    rows = filter_rows(q, filters, sort)
    total = len(commune_coverage())
    count = tpl(t["count"], {"a": len(rows), "b": total})
    return [_header(t, sort), _body(rows, locale)], count, tpl(t["downloadTitle"], {"n": len(rows)}), len(rows) == 0


@callback(
    Output("communes-download", "data"),
    Input("communes-download-btn", "n_clicks"),
    State("communes-search", "value"),
    State({"type": "commune-filter", "name": ALL}, "value"),
    State({"type": "commune-filter", "name": ALL}, "id"),
    State("communes-sort", "data"),
    State("communes-locale", "data"),
    prevent_initial_call=True,
    running=[(Output("communes-download-btn", "disabled"), True, False)],
)
def download_excel(n, q, values, ids, sort, locale):
    if not n:
        return no_update
    rows = filter_rows(q, {i["name"]: v for i, v in zip(ids, values)}, sort)
    content, filename = communes_workbook(rows, locale, _regions())
    return dcc.send_bytes(content, filename)

