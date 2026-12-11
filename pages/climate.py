"""/?page=climate: Climate Risk tab (the LDT climate tables, display only).

Optional parameters: tab (overview, observed, projections, screening, methods) and code (commune code).

Every indicator card has the same parts: title and question, indicator / year / scenario controls, "How to read
this", the selected commune's value, Save PNG / Download CSV, a commune map with its legend, and one chart.
Cards are described in data/content/climate_catalog.json and driven by pattern-matching callbacks (MATCH on the
card id), so a new card only needs a catalog entry. The commune chosen in the list or on any map drives every card.
"""

from __future__ import annotations

import csv
import io

from dash import ALL, MATCH, Input, Output, State, callback, clientside_callback, ctx, dcc, html, no_update

from utils import climate as K
from utils import climate_figures as F
from utils import constants as C
from utils.components import DOWNLOAD_ICON, chip, stat_tile
from utils.i18n import get_dictionary, number, page_href, tpl

TABS = ["overview", "observed", "projections", "screening", "methods"]
MAP_CONFIG = {"displaylogo": False, "scrollZoom": True, "displayModeBar": True, "modeBarButtonsToRemove": ["toImage", "select2d", "lasso2d"]}
CHART_CONFIG = {"displaylogo": False, "displayModeBar": False}
INFO_ICON = html.Img(
    src="data:image/svg+xml;utf8,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%2364cbd6' stroke-width='2'%3E"
    "%3Ccircle cx='12' cy='12' r='9'/%3E%3Cpath d='M12 11v5M12 8h.01'/%3E%3C/svg%3E",
    alt="",
    className="icon-14",
)


def title(locale: str, params: dict) -> str:
    return get_dictionary(locale)["climate"]["title"]


def _t(locale: str) -> dict:
    return get_dictionary(locale)["climate"]


def _cards() -> dict[str, dict]:
    return {card["id"]: card for tab in K.catalog()["tabs"] for s in tab.get("sections", []) for card in s["cards"]}


def _region_codes(region: str | None) -> list[str] | None:
    if not region:
        return None
    return [c["code"] for c in K.state()["by_code"].values() if c["admin_region"] == region]


# ------------------------------------------------------------------------------------------------- page


def layout(locale: str, params: dict):
    t = _t(locale)
    st = K.state()
    tab = params.get("tab") if params.get("tab") in TABS else "overview"
    code = params.get("code") if params.get("code") in st["by_code"] else None
    regions = sorted({c["admin_region"] for c in st["by_code"].values()})
    return html.Div(
        [
            dcc.Store(id="clim-locale", data=locale),
            dcc.Store(id="clim-tab", data=tab),
            dcc.Store(id="clim-jump-sink"),
            html.Div(
                [
                    html.Div(
                        [
                            html.H1(t["title"], className="page-title"),
                            html.P(t["lead"], className="page-lead clim-lead"),
                        ]
                    ),
                    html.Div(_has_data_chip(code, locale), id="clim-commune-chip", className="clim-head-chip"),
                ],
                className="clim-head",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Label(t["region"], className="clim-label"),
                            dcc.Dropdown(
                                id="clim-region",
                                options=[{"label": t["allRegions"], "value": ""}] + [{"label": r, "value": r} for r in regions],
                                value="",
                                clearable=False,
                                searchable=False,
                                className="filter-select",
                            ),
                        ],
                        className="clim-field w-region",
                    ),
                    html.Div(
                        [
                            html.Label(t["commune"], className="clim-label"),
                            dcc.Dropdown(
                                id="clim-commune",
                                options=_commune_options(None),
                                value=code,
                                placeholder=t["communePlaceholder"],
                                clearable=True,
                                searchable=True,
                                className="filter-select",
                            ),
                        ],
                        className="clim-field w-commune",
                    ),
                    html.Div(
                        [
                            html.Label(t["jumpTo"], className="clim-label"),
                            dcc.Dropdown(
                                id="clim-jump",
                                options=_jump_options(locale),
                                value=None,
                                placeholder=t["jumpPlaceholder"],
                                clearable=True,
                                searchable=True,
                                className="filter-select",
                            ),
                        ],
                        className="clim-field w-jump",
                    ),
                ],
                className="clim-controls card",
            ),
            html.Div(
                [html.Button(t["tabs"][x], id={"type": "clim-tab-btn", "tab": x}, n_clicks=0, className=_tab_class(x == tab)) for x in TABS],
                className="clim-tabs",
                role="tablist",
            ),
            dcc.Loading(html.Div(render_tab(tab, locale, code, None), id="clim-body"), type="dot", color=C.COLOR_ACCENT3, delay_show=300),
        ],
        className="container page-pad",
    )


def _tab_class(active: bool) -> str:
    return "clim-tab is-active" if active else "clim-tab"


def _jump_targets(locale: str) -> list[tuple[str, str, str]]:
    """(tab, target id, title) of every block a user can jump to; the target is the card element clim-card-<id>."""
    t = _t(locale)
    o = t["overview"]
    out = [("overview", "profile", o["profileTitle"]), ("overview", "matrix", o["matrixTitle"]), ("overview", "availability", o["statusTitle"])]
    for tab in K.catalog()["tabs"]:
        for section in tab.get("sections", []):
            out += [(tab["id"], card["id"], K.text(card, "title", locale)) for card in section["cards"]]
    out.append(("methods", "about", t["methods"]["title"]))
    return out


def _jump_options(locale: str) -> list[dict]:
    """Topics grouped under their tab name (the tab rows are headers, not choices)."""
    t = _t(locale)
    options, current = [], None
    for tab, target, label in _jump_targets(locale):
        if tab != current:
            options.append({"label": html.Span(t["tabs"][tab], className="clim-jump-group"), "value": f"_tab_{tab}", "disabled": True, "search": ""})
            current = tab
        options.append({"label": html.Span(label, className="clim-jump-item"), "value": target, "search": f"{label} {t['tabs'][tab]}"})
    return options


def _jump_tab(target: str, locale: str) -> str | None:
    return next((tab for tab, tid, _ in _jump_targets(locale) if tid == target), None)


def _commune_options(region: str | None) -> list[dict]:
    st = K.state()
    rows = [c for c in st["by_code"].values() if not region or c["admin_region"] == region]
    rows.sort(key=lambda c: (c["name"].lower(), c["prefecture"]))
    return [{"label": f"{c['name']} ({c['prefecture']})", "value": c["code"], "search": f"{c['name']} {c['prefecture']} {c['code']} {c['code_2025']}"} for c in rows]


def _has_data_chip(code: str | None, locale: str):
    t = _t(locale)
    avail = [k for k in K.all_params() if K.available(k)]
    if not code:
        return html.Span(tpl(t["layersAvailable"], {"n": len(avail), "m": len(K.all_params())}), className="chip chip-neutral")
    n = sum(1 for k in avail if any(K.value(k, code, c) is not None for c in K.columns(k)))
    name = K.state()["by_code"][code]["name"]
    return html.Span([html.Span(className="dot dot-selected"), f" {name} · ", tpl(t["hasData"], {"n": n, "m": len(avail)})], className="chip chip-accent3")


def render_tab(tab: str, locale: str, code: str | None, region: str | None):
    if tab == "overview":
        return overview(locale, code, region)
    if tab == "methods":
        return methods(locale)
    t = _t(locale)
    spec = next(x for x in K.catalog()["tabs"] if x["id"] == tab)
    out = [html.P(t["tabLeads"][tab], className="muted clim-tab-lead")]
    for section in spec["sections"]:
        out.append(html.H2(K.text(section, "title", locale), className="clim-section-title"))
        out.append(html.Div([indicator_card(card, locale, code, region) for card in section["cards"]], className="clim-grid"))
    return html.Div(out)


# ------------------------------------------------------------------------------------------------- indicator card


def _controls(key: str, locale: str) -> list[dict | None]:
    """Two control slots per card: [slot a, slot b], each {label, options, value} or None."""
    t = _t(locale)
    v = t["variants"]
    kind = K.param(key)["kind"]
    cols = K.columns(key)
    default = K.default_column(key)
    if kind in ("years", "years_with_normal"):
        years = [c for c in reversed(K.YEARS) if c in cols]
        extra = [c for c in ("mean_2020_2025", "normal_1991_2020") if c in cols]
        return [{"label": t["year"], "options": [{"label": K.column_label(c, locale), "value": c} for c in years + extra], "value": default}, None]
    if kind == "cckp":
        scen, period = default.split("_", 1)
        return [
            {"label": t["scenario"], "options": [{"label": v[s], "value": s} for s in K.CCKP_SCENARIOS], "value": scen},
            {"label": t["period"], "options": [{"label": p.replace("_", "-"), "value": p} for p in K.CCKP_PERIODS], "value": period},
        ]
    if kind == "aqueduct_future":
        scen, period = default.split("_", 1) if default != "baseline" else ("bau", "baseline")
        return [
            {"label": t["scenario"], "options": [{"label": v[s], "value": s} for s in K.AQ_SCENARIOS], "value": scen},
            {"label": t["period"], "options": [{"label": v["baseline"] if p == "baseline" else p, "value": p} for p in K.AQ_PERIODS], "value": period},
        ]
    if kind == "cdri":
        return [{"label": t["scenario"], "options": [{"label": K.column_label(c, locale), "value": c} for c in cols], "value": default}, None]
    return [None, None]


def column_for(key: str, a, b) -> str | None:
    cols = K.columns(key)
    kind = K.param(key)["kind"]
    if kind == "cckp":
        col = f"{a}_{b}"
    elif kind == "aqueduct_future":
        col = "baseline" if b == "baseline" else f"{a}_{b}"
    elif kind in ("years", "years_with_normal", "cdri"):
        col = a
    else:
        col = cols[0] if cols else None
    return col if col in cols else K.default_column(key)


def _indicator_options(card: dict, locale: str) -> list[dict]:
    t = _t(locale)
    out = []
    for key in card["params"]:
        name, s = K.short_name(key, locale), K.status(key)
        label = name if s == "available" else tpl(t["optionPending" if s == "pending" else "optionNoData"], {"name": name})
        out.append({"label": label, "value": key, "disabled": s != "available"})
    return out


def _select(id_: dict, label: str, options: list[dict], value, visible: bool = True, width: str = "w-select"):
    return html.Div(
        [html.Label(label, className="clim-label", id={**id_, "part": "label"}), dcc.Dropdown(id=id_, options=options, value=value, clearable=False, searchable=False, className="filter-select")],
        id={**id_, "part": "wrap"},
        className=f"clim-field {width}",
        style=None if visible else {"display": "none"},
    )


def indicator_card(card: dict, locale: str, code: str | None, region: str | None):
    t = _t(locale)
    cid = card["id"]
    keys = [k for k in card["params"] if K.available(k)]
    head = [html.H3(K.text(card, "title", locale), className="clim-card-title"), html.P(K.text(card, "question", locale), className="clim-card-question")]
    if not keys:
        return html.Div(head + [pending_box(card["params"], locale)], id=f"clim-card-{cid}", className="card clim-card")

    key = keys[0]
    a, b = _controls(key, locale)
    col = column_for(key, a and a["value"], b and b["value"])
    content = card_content(card, key, col, code, region, locale)
    slot = lambda name, c: _select({"type": f"clim-ctl-{name}", "card": cid}, c["label"] if c else "", c["options"] if c else [], c["value"] if c else None, bool(c))  # noqa: E731
    return html.Div(
        head
        + [
            html.Div(
                [
                    _select({"type": "clim-indicator", "card": cid}, t["indicator"], _indicator_options(card, locale), key, len(card["params"]) > 1, "w-indicator"),
                    slot("a", a),
                    slot("b", b),
                ],
                className="clim-card-controls",
            ),
            html.Details(
                [html.Summary([INFO_ICON, html.Span(t["howToRead"])], className="clim-howto"), html.Div(content["read"], id={"type": "clim-read", "card": cid}, className="clim-read")],
                className="clim-details",
            ),
            html.Div(content["highlight"], id={"type": "clim-highlight", "card": cid}, className="clim-highlight"),
            html.Div(
                [
                    html.Button(t["savePng"], id={"type": "clim-save", "card": cid, "what": "map"}, n_clicks=0, className="btn btn-ghost btn-sm"),
                    html.Button([DOWNLOAD_ICON, t["downloadCsv"]], id={"type": "clim-csv", "card": cid}, n_clicks=0, className="btn btn-ghost btn-sm"),
                    dcc.Download(id={"type": "clim-download", "card": cid}),
                ],
                className="clim-actions",
            ),
            html.Div(
                [
                    dcc.Graph(id={"type": "clim-map", "card": cid}, figure=content["map"], config=MAP_CONFIG, className="clim-map", responsive=True),
                    html.Div(t["attribution"], className="map-attribution"),
                ],
                className="clim-map-wrap",
            ),
            html.Div(content["legend"], id={"type": "clim-legend", "card": cid}, className="clim-legend"),
            html.P(content["caption"], id={"type": "clim-caption", "card": cid}, className="clim-caption"),
            html.Div(
                [
                    html.H4(content["chart_title"], id={"type": "clim-chart-title", "card": cid}, className="clim-chart-title"),
                    html.Button(t["saveChart"], id={"type": "clim-save", "card": cid, "what": "chart"}, n_clicks=0, className="btn btn-ghost btn-sm"),
                ],
                className="clim-chart-head",
            ),
            dcc.Graph(id={"type": "clim-chart", "card": cid}, figure=content["chart"], config=CHART_CONFIG, className="clim-chart"),
            html.Div(pending_box(card["params"], locale, compact=True) if len(keys) < len(card["params"]) else None, className="mt-3"),
        ],
        id=f"clim-card-{cid}",
        className="card clim-card",
    )


def pending_box(keys: list[str], locale: str, compact: bool = False):
    t = _t(locale)
    rows = []
    for key in keys:
        s = K.status(key)
        if s == "available":
            continue
        rows.append(html.Li([chip(t["status"][s], "chip-neutral" if s == "no_data" else "chip-accent4"), html.Span(K.short_name(key, locale), className="text-color")], className="clim-pending-row"))
    if not rows:
        return None
    head = t["pendingCompact"] if compact else t["pendingTitle"]
    return html.Div(
        [html.Div(head, className="eyebrow"), html.P(t["pendingLead"], className="muted text-sm mt-1") if not compact else None, html.Ul(rows, className="clim-pending-list")],
        className="clim-pending" + (" compact" if compact else ""),
    )


def card_content(card: dict, key: str, col: str, code: str | None, region: str | None, locale: str, figure: bool = True) -> dict:
    """Everything a card shows for one indicator and variant: map (full figure or Patch), legend, texts, chart."""
    region_codes = _region_codes(region)
    return {
        "map": F.map_figure(key, col, locale, code, region_codes, region) if figure else F.patch_map(key, col, locale, code, region_codes, region),
        "legend": legend(key, col, locale),
        "highlight": highlight(key, col, code, locale),
        "read": read_block(key, locale),
        "caption": caption(key, locale),
        "chart_title": chart_title(card, key, col, region, locale),
        "chart": chart(card, key, col, code, region, locale),
    }


def chart(card: dict, key: str, col: str, code: str | None, region: str | None, locale: str):
    kind = card["chart"]
    if kind == "trend":
        return F.trend_chart(key, code, region, locale)
    if kind == "scenarios":
        return F.scenario_chart(key, code, locale)
    if kind == "classes_time":
        return F.classes_time_chart(key, col.split("_")[0] if col != "baseline" else "bau", region, locale)
    if kind == "classes_region":
        return F.classes_region_chart(key, col, locale)
    if kind == "levels":
        return F.levels_chart(card["params"], region, locale)
    return F.ranking_chart(key, col, code, region, locale)


def chart_title(card: dict, key: str, col: str, region: str | None, locale: str) -> str:
    t = _t(locale)["chart"]["titles"]
    kind = card["chart"]
    scope = region or _t(locale)["national"]
    if kind == "classes_time":
        scen = col.split("_")[0] if col != "baseline" else "bau"
        return tpl(t["classes_time"], {"scenario": _t(locale)["variants"][scen], "scope": scope})
    return tpl(t[kind], {"scope": scope, "period": K.column_label(col, locale)})


def legend(key: str, col: str, locale: str):
    t = _t(locale)
    sc = K.scale(key)
    counts, missing = F.legend_counts(key, col)
    items = [
        html.Span([html.Span(className="swatch", style={"background": color}), html.Span(label), html.Span(number(n, locale), className="clim-legend-n")], className="clim-legend-item")
        for color, label, n in zip(sc["colors"], K.class_labels(key, locale), counts)
    ]
    if missing:
        items.append(html.Span([html.Span(className="swatch", style={"background": C.CLIMATE_NO_DATA}), html.Span(t["noData"]), html.Span(number(missing, locale), className="clim-legend-n")], className="clim-legend-item"))
    unit = K.text(K.param(key), "unit", locale)
    return [
        html.Div([html.Span(K.short_name(key, locale), className="white"), html.Span(f" · {K.column_label(col, locale)}", className="muted")], className="clim-legend-title"),
        html.Div(tpl(t["legendUnit"], {"unit": unit}) + " · " + t["legendCounts"], className="muted text-xs"),
        html.Div(items, className="clim-legend-items"),
    ]


def read_block(key: str, locale: str):
    t = _t(locale)
    p = K.param(key)
    rows = [
        (t["whatItIs"], K.text(p, "read", locale)),
        (t["periodLabel"], K.text(p, "period", locale)),
        (t["resolution"], K.text(p, "resolution", locale)),
        (t["caveat"], K.text(p, "caveat", locale)),
    ]
    return [html.Div([html.Span(k, className="eyebrow-strong"), html.P(v, className="text-sm")], className="clim-read-row") for k, v in rows if v]


def caption(key: str, locale: str):
    t = _t(locale)
    p = K.param(key)
    return [
        K.text(p, "caption", locale),
        " ",
        html.Span([f"{t['source']}: {p.get('provider', '')} · ", html.A(p.get("dataset", ""), href=p.get("source_url"), target="_blank", rel="noopener noreferrer", className="link-accent")], className="muted"),
    ]


def highlight(key: str, col: str, code: str | None, locale: str):
    """Box under the controls: the selected commune's value and rank, or the national picture."""
    t = _t(locale)
    st = K.state()
    p = K.param(key)
    unit = K.text(p, "unit", locale)
    period = K.column_label(col, locale)
    sc = K.scale(key)
    categorical = sc["type"] in ("classes", "levels")
    vals = K.column_values(key, col)
    stats = K.summary_stats(list(vals.values()))
    fmt = lambda x: K.fmt_value(key, x, locale)  # noqa: E731

    if not code or code not in st["by_code"]:
        big = fmt(stats["median"]) if stats else "–"
        if sc["type"] == "levels" and stats:
            big = F.class_label_of(key, stats["median"], locale)
        line = tpl(t["nationalLine"], {"n": stats["n"] if stats else 0, "period": period, "min": fmt(stats["min"]) if stats else "–", "max": fmt(stats["max"]) if stats else "–", "unit": "" if categorical else unit})
        return [
            html.Div([html.Span(className="dot dot-national"), html.Span(t["national"], className="clim-hl-name"), html.Span(big, className="clim-hl-value"), html.Span(t["medianLabel"] if sc["type"] != "levels" else t["medianLevel"], className="muted text-sm")], className="clim-hl-top"),
            html.P(line, className="clim-hl-line"),
        ]

    c = st["by_code"][code]
    v = K.value(key, code, col)
    if v is None:
        return [
            html.Div([html.Span(className="dot", style={"background": C.CLIMATE_NO_DATA}), html.Span(c["name"], className="clim-hl-name"), html.Span(t["noValue"], className="muted")], className="clim-hl-top"),
            html.P(period, className="clim-hl-line"),
        ]
    color = K.color(key, v)
    region_vals = [x for k2, x in vals.items() if st["by_code"][k2]["admin_region"] == c["admin_region"]]
    if sc["type"] == "levels":
        same = sum(1 for x in vals.values() if K.class_index(key, x) == K.class_index(key, v))
        top = [html.Span(F.class_label_of(key, v, locale), className="clim-hl-value"), html.Span(f"({fmt(v)}/4)", className="muted")]
        line = tpl(t["levelLine"], {"period": period, "prefecture": c["prefecture"], "n": same, "total": len(vals)})
    else:
        r, n = K.rank(key, col, code)
        top = [html.Span(fmt(v), className="clim-hl-value"), html.Span(unit, className="muted")]
        if categorical:
            top.append(chip(F.class_label_of(key, v, locale), "chip-neutral"))
        parts = [tpl(t["rankLine"], {"period": period, "rank": r, "n": n})]
        if region_vals:
            parts.append(tpl(t["regionAvg"], {"region": c["admin_region"], "value": fmt(sum(region_vals) / len(region_vals))}))
        if stats:
            parts.append(tpl(t["nationalMedian"], {"value": fmt(stats["median"])}))
        line = " · ".join(parts)
    return [
        html.Div([html.Span(className="dot", style={"background": color}), html.Span(c["name"], className="clim-hl-name"), *top], className="clim-hl-top"),
        html.P(line, className="clim-hl-line"),
    ]


# ------------------------------------------------------------------------------------------------- overview


def overview(locale: str, code: str | None, region: str | None):
    t = _t(locale)
    o = t["overview"]
    st = K.state()
    statuses = st["status"]
    n_avail = sum(1 for s in statuses.values() if s == "available")
    with_values = {code_ for k in statuses if statuses[k] == "available" for code_, row in st["values"][k].items() if any(v is not None for v in row.values())}
    latest = max((int(c[1:]) for k in statuses if statuses[k] == "available" for c in K.columns(k) if c in K.YEARS and K.column_values(k, c)), default=None)
    return html.Div(
        [
            html.Div(
                [
                    stat_tile(o["tiles"]["communes"], number(len(with_values), locale), tpl(o["tiles"]["communesSub"], {"n": len(st["by_code"])})),
                    stat_tile(o["tiles"]["layers"], str(n_avail), tpl(o["tiles"]["layersSub"], {"n": len(statuses)}), C.COLOR_ACCENT2),
                    stat_tile(o["tiles"]["pending"], str(sum(1 for s in statuses.values() if s == "pending")), o["tiles"]["pendingSub"], C.COLOR_ACCENT4),
                    stat_tile(o["tiles"]["latest"], str(latest or "–"), o["tiles"]["latestSub"], C.COLOR_ACCENT3),
                ],
                className="tiles-4",
            ),
            html.Div(
                [
                    html.Div(
                        [html.H3(o["profileTitle"], className="clim-card-title"), html.P(o["profileLead"], className="clim-card-question"), html.Div(profile(code, locale), id={"type": "clim-overview", "part": "profile"})],
                        id="clim-card-profile",
                        className="card clim-card",
                    ),
                    html.Div(
                        [html.H3(o["statusTitle"], className="clim-card-title"), html.P(o["statusLead"], className="clim-card-question"), status_panel(locale)],
                        id="clim-card-availability",
                        className="card clim-card",
                    ),
                ],
                className="clim-grid mt-6",
            ),
            html.Div(
                [html.H3(o["matrixTitle"], className="clim-card-title"), html.P(o["matrixLead"], className="clim-card-question"), html.Div(hazard_matrix(code, region, locale), id={"type": "clim-overview", "part": "matrix"})],
                id="clim-card-matrix",
                className="card clim-card mt-6",
            ),
        ]
    )


def profile(code: str | None, locale: str):
    t = _t(locale)
    o = t["overview"]
    st = K.state()
    if not code or code not in st["by_code"]:
        return html.P(o["profileEmpty"], className="muted clim-empty")
    c = st["by_code"][code]
    sections = []
    for tab in K.catalog()["tabs"]:
        rows = []
        for section in tab.get("sections", []):
            for card in section["cards"]:
                for key in card["params"]:
                    if not K.available(key):
                        continue
                    col = K.profile_column(key)
                    v = K.value(key, code, col)
                    sc = K.scale(key)
                    if v is None:
                        value_cell, bar_cell = html.Span(t["noData"], className="muted"), None
                    elif sc["type"] == "levels":
                        value_cell = html.Span([html.Span(className="swatch", style={"background": K.color(key, v)}), " ", F.class_label_of(key, v, locale)], className="nowrap")
                        bar_cell = None
                    else:
                        r, n = K.rank(key, col, code)
                        pct = round(100 * (n - r) / (n - 1)) if n > 1 else 0
                        value_cell = html.Span([html.Span(className="swatch", style={"background": K.color(key, v)}), " ", html.B(K.fmt_value(key, v, locale)), " ", html.Span(K.text(K.param(key), "unit", locale), className="muted text-xs")])
                        bar_cell = html.Div([html.Div(html.Div(className="bar-fill-sm", style={"width": f"{pct}%"}), className="bar-track"), html.Span(tpl(o["higherThan"], {"p": pct}), className="muted text-xs nowrap")], className="clim-pct")
                    rows.append(html.Tr([html.Td(K.short_name(key, locale)), html.Td(K.column_label(col, locale), className="muted nowrap"), html.Td(value_cell), html.Td(bar_cell)]))
        if rows:
            sections.append(html.Tr(html.Td(t["tabs"][tab["id"]], colSpan=4, className="clim-profile-group")))
            sections.extend(rows)
    return html.Div(
        [
            html.Div([html.Span(className="dot dot-selected"), html.B(c["name"], className="white"), html.Span(f" · {c['prefecture']} · {c['admin_region']}", className="muted")], className="clim-profile-head"),
            html.Div(html.Table([html.Thead(html.Tr([html.Th(o["cols"]["layer"]), html.Th(o["cols"]["period"]), html.Th(o["cols"]["value"]), html.Th(o["cols"]["position"])])), html.Tbody(sections)], className="data"), className="table-x clim-profile-table mt-3"),
            dcc.Link(o["openCommune"], href=page_href(locale, C.PAGE_COMMUNE, code=code), className="link-accent text-sm mt-3 inline-block"),
        ]
    )


def status_panel(locale: str):
    t = _t(locale)
    groups = []
    for s, cls in (("available", "chip-accent2"), ("pending", "chip-accent4"), ("no_data", "chip-neutral")):
        keys = [k for k in K.all_params() if K.status(k) == s]
        if not keys:
            continue
        groups.append(
            html.Div(
                [
                    html.Div([chip(t["status"][s], cls), html.Span(f" {len(keys)}", className="muted text-sm")]),
                    html.Ul([html.Li(K.short_name(k, locale)) for k in keys], className="clim-status-list"),
                ],
                className="clim-status-group",
            )
        )
    return html.Div(groups)


def _thinkhazard_keys() -> list[str]:
    return [k for k in K.all_params() if k.startswith("thinkhazard_") and K.available(k)]


def hazard_matrix(code: str | None, region: str | None, locale: str):
    """Prefectures x ThinkHazard! hazards. Levels are set per prefecture, so the prefecture is the natural row."""
    t = _t(locale)
    o = t["overview"]
    st = K.state()
    keys = _thinkhazard_keys()
    labels = K.class_labels(keys[0], locale) if keys else []
    sel_pref = st["by_code"][code]["prefecture"] if code in st["by_code"] else None
    prefs: dict[tuple[str, str], list[str]] = {}
    for c in st["by_code"].values():
        if not region or c["admin_region"] == region:
            prefs.setdefault((c["admin_region"], c["prefecture"]), []).append(c["code"])
    body = []
    for (reg, pref), codes in sorted(prefs.items()):
        cells, n_high = [], 0
        for k in keys:
            levels = [K.value(k, x, "level") for x in codes if K.value(k, x, "level") is not None]
            lv = max(set(levels), key=levels.count) if levels else None
            if lv is not None and lv >= 3:
                n_high += 1
            label = F.class_label_of(k, lv, locale) if lv is not None else t["noData"]
            cells.append(html.Td(html.Span(int(lv) if lv is not None else "–", className="clim-level", style={"background": K.color(k, lv)}, title=f"{K.short_name(k, locale)}: {label}"), className="text-center"))
        body.append(html.Tr([html.Td(pref, className="white nowrap"), html.Td(reg, className="muted nowrap")] + cells + [html.Td(str(n_high), className="text-center white")], className="is-selected" if pref == sel_pref else None))
    head = html.Tr([html.Th(o["cols"]["prefecture"]), html.Th(t["region"])] + [html.Th(K.param(k).get("abbr", ""), title=K.short_name(k, locale), className="text-center") for k in keys] + [html.Th(o["mediumHigh"], className="text-center")])
    key_row = [html.Span([html.Span(className="swatch", style={"background": col}), f" {i + 1} {lab}"], className="clim-legend-item") for i, (col, lab) in enumerate(zip(K.catalog()["classes"]["thinkhazard"]["colors"], labels))]
    abbrs = [html.Span(f"{K.param(k).get('abbr')} {K.short_name(k, locale)}", className="clim-abbr") for k in keys]
    return html.Div(
        [
            html.Div(key_row + [html.Span([html.Span(className="swatch", style={"background": C.CLIMATE_NO_DATA}), f" {t['noData']}"], className="clim-legend-item")], className="clim-legend-items"),
            html.Div(abbrs, className="clim-abbrs muted text-xs mt-2"),
            html.Div(html.Table([html.Thead(head), html.Tbody(body)], className="data clim-matrix"), className="table-scroll mt-3"),
        ]
    )


# ------------------------------------------------------------------------------------------------- data & methods


def methods(locale: str):
    t = _t(locale)
    m = t["methods"]
    rows = []
    order = {"available": 0, "pending": 1, "no_data": 2}
    for key in sorted(K.all_params(), key=lambda k: order[K.status(k)]):
        p = K.param(key)
        s = K.status(key)
        cls = {"available": "chip-accent2", "pending": "chip-accent4", "no_data": "chip-neutral"}[s]
        rows.append(
            html.Tr(
                [
                    html.Td([html.Div(K.text(p, "name", locale), className="white"), html.Div(K.text(p, "caveat", locale), className="muted text-xs mt-05")], className="dict-desc"),
                    html.Td([html.Div(p.get("provider", "")), html.A(p.get("dataset", ""), href=p.get("source_url"), target="_blank", rel="noopener noreferrer", className="link-accent text-xs")]),
                    html.Td(K.text(p, "period", locale), className="text-xs"),
                    html.Td(K.text(p, "resolution", locale), className="text-xs"),
                    html.Td(K.text(p, "unit", locale), className="text-xs"),
                    html.Td(chip(t["status"][s], cls)),
                ]
            )
        )
    return html.Div(
        [
            html.Div(
                [
                    html.H2(m["title"], className="clim-card-title"),
                    html.Ul([html.Li(point) for point in m["points"]], className="bullet-list text-sm mt-3 clim-about"),
                ],
                id="clim-card-about",
                className="card clim-card",
            ),
            html.Div(
                [
                    html.H3(m["catalogTitle"], className="clim-card-title"),
                    html.P(m["catalogLead"], className="clim-card-question"),
                    html.Div(
                        html.Table(
                            [html.Thead(html.Tr([html.Th(m["cols"][k]) for k in ("layer", "source", "period", "resolution", "unit", "status")])), html.Tbody(rows)],
                            className="data",
                        ),
                        className="table-scroll mt-3",
                    ),
                ],
                className="card clim-card mt-6",
            ),
        ]
    )


# ------------------------------------------------------------------------------------------------- callbacks


@callback(
    Output("clim-tab", "data"),
    Output("clim-jump", "value"),
    Input({"type": "clim-tab-btn", "tab": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def choose_tab(_clicks):
    trig = ctx.triggered_id
    if not trig or not any(x["value"] for x in ctx.triggered):
        return no_update, no_update
    return trig["tab"], None


@callback(
    Output("clim-tab", "data", allow_duplicate=True),
    Input("clim-jump", "value"),
    State("clim-tab", "data"),
    State("clim-locale", "data"),
    prevent_initial_call=True,
)
def jump_to_topic(target, tab, locale):
    """Open the tab that holds the chosen topic; the clientside callback below scrolls to it."""
    new_tab = _jump_tab(target, locale) if target else None
    return new_tab if new_tab and new_tab != tab else no_update


clientside_callback(
    """
    function(target) {
        if (!target) { return window.dash_clientside.no_update; }
        var tries = 0;
        (function scroll() {
            var el = document.getElementById('clim-card-' + target);
            if (el) {
                el.scrollIntoView({behavior: 'smooth', block: 'start'});
                el.classList.remove('clim-flash');
                void el.offsetWidth;
                el.classList.add('clim-flash');
            } else if (tries++ < 60) {
                setTimeout(scroll, 150);  // the tab is still being drawn
            }
        })();
        return window.dash_clientside.no_update;
    }
    """,
    Output("clim-jump-sink", "data"),
    Input("clim-jump", "value"),
    prevent_initial_call=True,
)


@callback(
    Output("clim-body", "children"),
    Output({"type": "clim-tab-btn", "tab": ALL}, "className"),
    Input("clim-tab", "data"),
    State("clim-commune", "value"),
    State("clim-region", "value"),
    State("clim-locale", "data"),
    prevent_initial_call=True,
)
def show_tab(tab, code, region, locale):
    return render_tab(tab, locale, code, region or None), [_tab_class(x == tab) for x in TABS]


@callback(Output("clim-commune", "options"), Input("clim-region", "value"), State("clim-commune", "value"), prevent_initial_call=True)
def filter_communes(region, code):
    options = _commune_options(region or None)
    if code and all(o["value"] != code for o in options):  # keep the current choice visible
        options = [o for o in _commune_options(None) if o["value"] == code] + options
    return options


@callback(Output("clim-commune", "value"), Input({"type": "clim-map", "card": ALL}, "clickData"), prevent_initial_call=True)
def click_commune(_clicks):
    trig = ctx.triggered[0] if ctx.triggered else None
    point = ((trig or {}).get("value") or {}).get("points", [{}])[0]
    code = point.get("customdata")
    if isinstance(code, list):
        code = code[0] if code else None
    return code or no_update


@callback(Output("clim-commune-chip", "children"), Input("clim-commune", "value"), State("clim-locale", "data"), prevent_initial_call=True)
def commune_chip(code, locale):
    return _has_data_chip(code, locale)


@callback(
    Output({"type": "clim-overview", "part": ALL}, "children"),
    Input("clim-commune", "value"),
    Input("clim-region", "value"),
    State("clim-locale", "data"),
    prevent_initial_call=True,
)
def update_overview(code, region, locale):
    parts = {"profile": lambda: profile(code, locale), "matrix": lambda: hazard_matrix(code, region or None, locale)}
    return [parts[o["id"]["part"]]() for o in ctx.outputs_list]


@callback(
    Output({"type": "clim-ctl-a", "card": MATCH}, "options"),
    Output({"type": "clim-ctl-a", "card": MATCH}, "value"),
    Output({"type": "clim-ctl-a", "card": MATCH, "part": "wrap"}, "style"),
    Output({"type": "clim-ctl-a", "card": MATCH, "part": "label"}, "children"),
    Output({"type": "clim-ctl-b", "card": MATCH}, "options"),
    Output({"type": "clim-ctl-b", "card": MATCH}, "value"),
    Output({"type": "clim-ctl-b", "card": MATCH, "part": "wrap"}, "style"),
    Output({"type": "clim-ctl-b", "card": MATCH, "part": "label"}, "children"),
    Input({"type": "clim-indicator", "card": MATCH}, "value"),
    State({"type": "clim-ctl-a", "card": MATCH}, "value"),
    State({"type": "clim-ctl-b", "card": MATCH}, "value"),
    State("clim-locale", "data"),
    prevent_initial_call=True,
)
def indicator_controls(key, a_value, b_value, locale):
    """New indicator: rebuild the year / scenario / period controls, keeping the current choice when it still applies."""
    out = []
    for slot, current in zip(_controls(key, locale), (a_value, b_value)):
        if slot is None:
            out += [[], None, {"display": "none"}, ""]
            continue
        values = [o["value"] for o in slot["options"]]
        out += [slot["options"], current if current in values else slot["value"], None, slot["label"]]
    return out


@callback(
    Output({"type": "clim-map", "card": MATCH}, "figure"),
    Output({"type": "clim-legend", "card": MATCH}, "children"),
    Output({"type": "clim-highlight", "card": MATCH}, "children"),
    Output({"type": "clim-read", "card": MATCH}, "children"),
    Output({"type": "clim-caption", "card": MATCH}, "children"),
    Output({"type": "clim-chart-title", "card": MATCH}, "children"),
    Output({"type": "clim-chart", "card": MATCH}, "figure"),
    Input({"type": "clim-indicator", "card": MATCH}, "value"),
    Input({"type": "clim-ctl-a", "card": MATCH}, "value"),
    Input({"type": "clim-ctl-b", "card": MATCH}, "value"),
    Input("clim-commune", "value"),
    Input("clim-region", "value"),
    State("clim-locale", "data"),
    prevent_initial_call=True,
)
def update_card(key, a, b, code, region, locale):
    card = _cards()[ctx.outputs_list[0]["id"]["card"]]
    if not key or not K.available(key):
        return (no_update,) * 7
    col = column_for(key, a, b)
    c = card_content(card, key, col, code, region or None, locale, figure=False)
    return c["map"], c["legend"], c["highlight"], c["read"], c["caption"], c["chart_title"], c["chart"]


@callback(
    Output({"type": "clim-download", "card": MATCH}, "data"),
    Input({"type": "clim-csv", "card": MATCH}, "n_clicks"),
    State({"type": "clim-indicator", "card": MATCH}, "value"),
    State("clim-locale", "data"),
    prevent_initial_call=True,
)
def download_csv(n, key, locale):
    if not n or not key or not K.available(key):
        return no_update
    header, rows = K.csv_rows(key, locale)
    p = K.param(key)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    w.writerow([])
    w.writerow([f"{_t(locale)['source']}: {p.get('provider', '')} - {p.get('dataset', '')} ({p.get('source_url', '')})"])
    return dict(content="﻿" + buf.getvalue(), filename=f"guinea_climate_{key}.csv", type="text/csv")


clientside_callback(
    """
    function(n, id) {
        if (!n) { return window.dash_clientside.no_update; }
        var card = document.getElementById('clim-card-' + id.card);
        var graph = card && card.querySelector((id.what === 'map' ? '.clim-map' : '.clim-chart') + ' .js-plotly-plot');
        if (graph && window.Plotly) {
            window.Plotly.downloadImage(graph, {format: 'png', filename: 'guinea_climate_' + id.card + '_' + id.what,
                                                width: graph.offsetWidth, height: graph.offsetHeight, scale: 2});
        }
        return window.dash_clientside.no_update;
    }
    """,
    Output({"type": "clim-save", "card": MATCH, "what": MATCH}, "title"),
    Input({"type": "clim-save", "card": MATCH, "what": MATCH}, "n_clicks"),
    State({"type": "clim-save", "card": MATCH, "what": MATCH}, "id"),
    prevent_initial_call=True,
)
