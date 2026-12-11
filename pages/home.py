"""/?page=home: hero, summary tiles and the coverage map (src/app/[locale]/page.tsx + CoverageMap.tsx)."""

from __future__ import annotations

from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from utils import constants as C
from utils.components import kv_row, stat_tile
from utils.coverage import summary
from utils.i18n import get_dictionary, number, page_href, tpl
from utils.map_figure import build_figure, legend_items, map_state, patch_metric, patch_selected

GRAPH_CONFIG = {
    "displaylogo": False,
    "scrollZoom": True,
    "modeBarButtonsToRemove": ["toImage", "select2d", "lasso2d"],
    "displayModeBar": True,
}


def title(locale: str, params: dict) -> str:
    return get_dictionary(locale)["meta"]["title"]


def layout(locale: str, params: dict):
    d = get_dictionary(locale)
    t = d["home"]
    s = summary()
    pct = round(100 * s["n_with_report"] / s["n_communes"]) if s["n_communes"] else 0
    n = lambda x: number(x, locale)  # noqa: E731
    return html.Div(
        [
            html.Section(
                [
                    html.Div(className="grid-overlay", **{"aria-hidden": "true"}),
                    html.Div(
                        [
                            html.H1(t["title"], className="hero-title"),
                            html.P(t["lead"], className="hero-lead"),
                            html.Div(
                                [
                                    dcc.Link(t["browse"], href=page_href(locale, C.PAGE_COMMUNES), className="btn btn-primary"),
                                    dcc.Link(t["climate"], href=page_href(locale, C.PAGE_CLIMATE), className="btn btn-ghost"),
                                ],
                                className="hero-actions",
                            ),
                        ],
                        className="container hero-inner",
                    ),
                ],
                className="hero-gradient hero",
            ),
            html.Section(
                [
                    html.Div(
                        [
                            stat_tile(t["tiles"]["communes"], n(s["n_communes"]), tpl(t["tiles"]["prefectures"], {"n": s["n_prefectures"]})),
                            stat_tile(t["tiles"]["withReport"], n(s["n_with_report"]), tpl(t["tiles"]["pctCommunes"], {"n": pct}), C.COLOR_ACCENT2),
                            stat_tile(t["tiles"]["allNine"], n(s["all_nine_tools"]), tpl(t["tiles"]["pdlOnly"], {"n": s["n_pdl_only"]}), C.COLOR_ACCENT3),
                            stat_tile(t["tiles"]["none"], n(s["n_none"]), tpl(t["tiles"]["noPolygon"], {"n": s["n_without_polygon"]}), C.COLOR_ACCENT4),
                            stat_tile(t["tiles"]["fndl"], n(s["n_fndl"]), tpl(t["tiles"]["bp"], {"n": n(s["n_bp2024"])})),
                            stat_tile(t["tiles"]["population"], n(s["population_2024"]), t["tiles"]["populationSub"]),
                        ],
                        className="tiles-6",
                    ),
                    html.Div(coverage_map(locale), className="mt-6"),
                ],
                className="container section-pad",
            ),
        ]
    )


# ------------------------------------------------------------------------------------------------- map block


def _level_class(active: bool) -> str:
    return "seg-btn is-active" if active else "seg-btn"


def _metric_class(active: bool) -> str:
    return "metric-btn is-active" if active else "metric-btn"


def _legend(level: str, metric: str, locale: str):
    t = get_dictionary(locale)["map"]
    head = t["metrics"][metric] + (f" {t['pctWithReport']}" if level == "prefectures" and metric in ("assessments", "tools") else "")
    rows = [html.Div([html.Span(className="swatch", style={"background": color}), f" {label}"], className="legend-row") for color, label in legend_items(level, metric, locale)]
    if level == "communes":
        rows.append(html.Div([html.Span(className="swatch", style={"background": C.NO_POLY}), f" {t['notInGazetteer']}"], className="legend-row mt-1"))
    return [html.Div(head, className="legend-title")] + rows


def coverage_map(locale: str):
    t = get_dictionary(locale)["map"]
    level, metric = "communes", "assessments"
    return html.Div(
        [
            dcc.Store(id="map-view", data={"level": level, "metric": metric}),
            dcc.Store(id="map-selected", data=None),
            dcc.Store(id="map-locale", data=locale),
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(
                                [html.Button(t["levels"][lv], id={"type": "map-level", "value": lv}, n_clicks=0, className=_level_class(lv == level)) for lv in C.MAP_LEVELS],
                                className="seg-group",
                            ),
                            html.Div(
                                [
                                    html.Button(t["metrics"][m], id={"type": "map-metric", "value": m}, n_clicks=0, title=t["metricHelp"][m], className=_metric_class(m == metric))
                                    for m in C.MAP_METRICS
                                ],
                                className="metric-group",
                            ),
                        ],
                        className="map-toolbar",
                    ),
                    html.Div(
                        [
                            dcc.Graph(id="coverage-map", figure=build_figure(locale, level, metric), config=GRAPH_CONFIG, className="map-canvas", responsive=True),
                            html.Div(_legend(level, metric, locale), id="map-legend", className="map-legend"),
                            html.Div(t["attribution"], className="map-attribution"),
                        ],
                        className="map-wrap",
                    ),
                ],
                className="card map-card",
            ),
            html.Aside(side_panel(None, locale), id="map-panel", className="card map-panel"),
        ],
        className="map-grid",
    )


def side_panel(selected: dict | None, locale: str):
    d = get_dictionary(locale)
    t, status = d["map"], d["status"]
    s = map_state()
    n = lambda x: number(x, locale)  # noqa: E731
    sel = s["by_code"].get(selected["id"]) if selected and selected["level"] == "communes" else None
    sel_p = s["by_pcode"].get(selected["id"]) if selected and selected["level"] == "prefectures" else None
    if sel:
        return html.Div(
            [
                html.Div(t["commune"], className="eyebrow"),
                html.Div([sel["name"], " ", html.Span(f"({sel['type']})", className="muted")], className="panel-title"),
                html.Div(f"{sel['prefecture']} · {sel['code']}", className="muted"),
                html.Dl(
                    [
                        kv_row(t["assessment"], status[sel["status"]]),
                        kv_row(t["toolsDetected"], f"{sel['n_tools'] if sel['n_tools'] is not None else '–'} / 9" if sel["status"] == "report" else "–"),
                        kv_row(t["docIndex"], f"{round(sel['documentation_index'])} / 100" if sel["documentation_index"] is not None else "–"),
                        kv_row(t["datedEvents"], str(sel["n_events"]) if sel["n_events"] is not None else "–"),
                        kv_row(t["provider"], sel["provider"] or "–"),
                        kv_row(t["fndlProjects"], tpl(t["fndlDetail"], {"n": sel["n_fndl"], "a": sel["n_fndl_2019"], "b": sel["n_fndl_2021"], "c": sel["n_fndl_2023"]})),
                        kv_row(t["bpProjects"], str(sel["n_bp2024"])),
                        kv_row(t["prefPop"], n(sel["prefecture_population_2024"])),
                        kv_row(t["area"], f"{n(round(sel['area_km2']))} km²" if sel["area_km2"] else "–"),
                    ],
                    className="kv-list mt-3",
                ),
                dcc.Link(t["openCommune"], href=page_href(locale, C.PAGE_COMMUNE, code=sel["code"]), className="btn btn-primary w-full mt-4"),
            ]
        )
    if sel_p:
        region = f"{t['region']} {sel_p['admin_region']}" if locale == "fr" else f"{sel_p['admin_region']} {t['region']}"
        return html.Div(
            [
                html.Div(t["prefecture"], className="eyebrow"),
                html.Div(sel_p["name"], className="panel-title"),
                html.Div(f"{region} · {sel_p['pcode']}", className="muted"),
                html.Dl(
                    [
                        kv_row(t["communesInGazetteer"], str(sel_p["n_communes"])),
                        kv_row(t["withNineTool"], str(sel_p["n_with_report"])),
                        kv_row(t["onlyDsel"], str(sel_p["n_pdl_only"])),
                        kv_row(t["noAssessment"], str(sel_p["n_without_assessment"])),
                        kv_row(t["withoutPolygon"], str(sel_p["n_without_polygon"])),
                        kv_row(t["fndlProjects"], str(sel_p["n_fndl"])),
                        kv_row(t["bpProjects"], str(sel_p["n_bp2024"])),
                        kv_row(t["population"], n(sel_p["population_2024"])),
                        kv_row(t["area"], f"{n(round(sel_p['area_km2']))} km²"),
                    ],
                    className="kv-list mt-3",
                ),
                dcc.Link(t["openPrefecture"], href=page_href(locale, C.PAGE_PREFECTURE, pcode=sel_p["pcode"]), className="btn btn-primary w-full mt-4"),
            ]
        )
    return html.Div(
        [
            html.Div(t["selectTitle"], className="panel-subtitle"),
            html.P(t["selectHelp"], className="muted mt-1"),
            html.Div(t["noPolygonTitle"], className="eyebrow mt-4"),
            html.P(
                [
                    tpl(t["noPolygonText"], {"n": len(s["no_polygon"])}),
                    " ",
                    dcc.Link(t["communeList"], href=page_href(locale, C.PAGE_COMMUNES, polygon="no"), className="link-accent"),
                    ".",
                ],
                className="muted mt-1",
            ),
        ]
    )


# ------------------------------------------------------------------------------------------------- callbacks


@callback(
    Output("map-view", "data"),
    Input({"type": "map-level", "value": ALL}, "n_clicks"),
    Input({"type": "map-metric", "value": ALL}, "n_clicks"),
    State("map-view", "data"),
    prevent_initial_call=True,
)
def choose_view(_levels, _metrics, view):
    trig = ctx.triggered_id
    if not trig or not any(t["value"] for t in ctx.triggered if t.get("value")):
        return no_update
    view = dict(view or {"level": "communes", "metric": "assessments"})
    if trig["type"] == "map-level":
        view["level"] = trig["value"]
    else:
        view["metric"] = trig["value"]
    return view


@callback(
    Output("coverage-map", "figure"),
    Output("map-legend", "children"),
    Output({"type": "map-level", "value": ALL}, "className"),
    Output({"type": "map-metric", "value": ALL}, "className"),
    Input("map-view", "data"),
    State("map-locale", "data"),
    prevent_initial_call=True,
)
def update_view(view, locale):
    level, metric = view["level"], view["metric"]
    return (
        patch_metric(level, metric),
        _legend(level, metric, locale),
        [_level_class(lv == level) for lv in C.MAP_LEVELS],
        [_metric_class(m == metric) for m in C.MAP_METRICS],
    )


@callback(
    Output("map-selected", "data"),
    Output("coverage-map", "figure", allow_duplicate=True),
    Output("map-panel", "children"),
    Input("coverage-map", "clickData"),
    State("map-locale", "data"),
    prevent_initial_call=True,
)
def select_unit(click, locale):
    if not click or not click.get("points"):
        return no_update, no_update, no_update
    point = click["points"][0]
    level = "communes" if point.get("curveNumber") == 0 else "prefectures" if point.get("curveNumber") == 1 else None
    unit = point.get("customdata")
    if isinstance(unit, list):
        unit = unit[0] if unit else None
    if not level or not unit:
        return no_update, no_update, no_update
    selected = {"level": level, "id": unit}
    return selected, patch_selected(selected), side_panel(selected, locale)
