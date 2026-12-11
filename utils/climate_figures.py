"""Maps and charts of the Climate Risk tab (Plotly, dark PIM-PAM theme).

Map trace order, kept fixed so callbacks can update a map with a small Patch:
  0  communes outside the register (context, no hover)
  1  commune values    (one colour class per commune, shared scale for all years / scenarios of a parameter)
  2  prefecture outlines
  3  national outline
  4  selected commune: dark halo
  5  selected commune: white outline
"""

from __future__ import annotations

import html as _html
import json
import math
from functools import lru_cache

import plotly.graph_objects as go
from dash import Patch

from utils import climate as K
from utils import constants as C
from utils.i18n import get_dictionary, tpl

MAP_STYLE = {"version": 8, "sources": {}, "layers": [{"id": "bg", "type": "background", "paint": {"background-color": C.COLOR_BG}}]}
NATIONAL_VIEW = {"center": {"lon": -11.1, "lat": 10.25}, "zoom": 5.35}
MAP_PX = (560, 430)  # typical size of a card map, used to fit a region in view
# Douglas-Peucker tolerance in degrees: ~350 m for the filled communes, ~500 m for the outline-only layers.
# Invisible at the scale of a card and about a quarter of the original geometry weight.
SIMPLIFY_FILL = 0.0035
SIMPLIFY_LINES = 0.005

SCENARIO_COLORS = {"ssp126": "#64cbd6", "ssp245": "#f5b041", "ssp585": "#e5484d", "existing": "#8a93a8", "ssp1_lower": "#64cbd6", "ssp5_upper": "#e5484d"}
FONT = {"family": "Inter, system-ui, sans-serif", "color": C.COLOR_TEXT, "size": 12}
HOVERLABEL = {"bgcolor": C.COLOR_SURFACE_2, "bordercolor": "rgba(255,255,255,0.1)", "font": {"color": C.COLOR_TEXT, "size": 13, "family": FONT["family"]}, "align": "left"}
GRID = "rgba(255,255,255,0.08)"


# ------------------------------------------------------------------------------------------------- geometry


def _rdp(points: list, eps: float) -> list:
    """Douglas-Peucker simplification of one ring."""
    if len(points) < 3:
        return points
    (x1, y1), (x2, y2) = points[0], points[-1]
    dx, dy = x2 - x1, y2 - y1
    norm = math.hypot(dx, dy)
    dmax, idx = 0.0, 0
    for i in range(1, len(points) - 1):
        x, y = points[i]
        d = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / norm if norm else math.hypot(x - x1, y - y1)
        if d > dmax:
            dmax, idx = d, i
    if dmax > eps:
        return _rdp(points[: idx + 1], eps)[:-1] + _rdp(points[idx:], eps)
    return [points[0], points[-1]]


def _ring(ring: list, eps: float) -> list | None:
    for e in (eps, eps / 4, 0):  # small communes keep their shape
        out = []
        for x, y in _rdp(ring, e) if e else ring:
            p = [round(x, 3), round(y, 3)]
            if not out or p != out[-1]:
                out.append(p)
        if len(out) >= 4:
            return out
    return None


def _simplify(geometry: dict, eps: float) -> dict:
    polys = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    out = []
    for poly in polys:
        rings = [_ring(r, eps) for r in poly]
        if rings and rings[0]:
            out.append([r for r in rings if r])
    return {"type": "MultiPolygon", "coordinates": out}


@lru_cache(maxsize=None)
def _layer(path: str, id_prop: str, eps: float) -> dict:
    with open(path, encoding="utf-8") as fh:
        g = json.load(fh)
    feats = []
    for i, f in enumerate(g["features"]):
        props = {id_prop: f["properties"].get(id_prop) or f"_{i}", "gaz_code": f["properties"].get("gaz_code")}
        feats.append({"type": "Feature", "id": props[id_prop], "properties": props, "geometry": _simplify(f["geometry"], eps)})
    return {"type": "FeatureCollection", "features": feats}


@lru_cache(maxsize=None)
def geometry() -> dict:
    """Simplified layers and per-commune bounding boxes (for fitting a region in view)."""
    communes = _layer(str(C.COMMUNES_GEOJSON), "adm3_pcode", SIMPLIFY_FILL)
    inside = [f for f in communes["features"] if f["properties"]["gaz_code"]]
    outside = [f for f in communes["features"] if not f["properties"]["gaz_code"]]
    bbox = {}
    for f in inside:
        xs = [p[0] for poly in f["geometry"]["coordinates"] for p in poly[0]]
        ys = [p[1] for poly in f["geometry"]["coordinates"] for p in poly[0]]
        bbox[f["properties"]["gaz_code"]] = (min(xs), min(ys), max(xs), max(ys))
    return {
        "communes": {"type": "FeatureCollection", "features": inside},
        "outside": {"type": "FeatureCollection", "features": outside},
        "prefectures": _layer(str(C.PREFECTURES_GEOJSON), "adm2_pcode", SIMPLIFY_LINES),
        "country": _layer(str(C.BOUNDARY_GEOJSON), "adm0_pcode", SIMPLIFY_LINES),
        "codes": [f["properties"]["gaz_code"] for f in inside],
        "ids": [f["id"] for f in inside],
        "bbox": bbox,
    }


def view_for(codes: list[str] | None) -> dict:
    """Map centre and zoom that fit the given communes in a card map (the whole country without codes)."""
    boxes = [geometry()["bbox"][c] for c in (codes or []) if c in geometry()["bbox"]]
    if not boxes:
        return NATIONAL_VIEW
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    w, h = MAP_PX
    zoom_x = math.log2(w * 360 / (256 * max(x1 - x0, 0.05)))
    lat_span = max(y1 - y0, 0.05) / math.cos(math.radians((y0 + y1) / 2))
    zoom_y = math.log2(h * 360 / (256 * lat_span))
    return {"center": {"lon": (x0 + x1) / 2, "lat": (y0 + y1) / 2}, "zoom": round(min(zoom_x, zoom_y) - 0.35, 2)}


# ------------------------------------------------------------------------------------------------- map


def _esc(s) -> str:
    return _html.escape(str(s if s is not None else ""))


def _muted(s: str) -> str:
    return f"<span style='color:{C.COLOR_MUTED}'>{s}</span>"


def _discrete(colors: list[str]) -> dict:
    """z values and a stepped colour scale that reproduce one exact colour per feature."""
    palette = list(dict.fromkeys(colors)) or [C.CLIMATE_NO_DATA]
    k = len(palette)
    scale = []
    for i, col in enumerate(palette):
        scale += [[i / k, col], [(i + 1) / k, col]]
    return {"z": [palette.index(c) for c in colors], "colorscale": scale, "zmin": -0.5, "zmax": k - 0.5}


def class_label_of(key: str, v, locale: str) -> str | None:
    i = K.class_index(key, v)
    return None if i is None else K.class_labels(key, locale)[i]


def _hover(key: str, col: str, locale: str) -> list[str]:
    st, t = K.state(), get_dictionary(locale)["climate"]
    p = K.param(key)
    unit = K.text(p, "unit", locale)
    name = K.short_name(key, locale)
    period = K.column_label(col, locale)
    categorical = (K.scale(key) or {}).get("type") in ("classes", "levels")
    out = []
    for code in geometry()["codes"]:
        c = st["by_code"].get(code)
        if not c:
            out.append("")
            continue
        v = K.value(key, code, col)
        if v is None:
            val = _muted(_esc(t["noData"]))
        elif categorical:
            val = f"<b>{_esc(K.fmt_value(key, v, locale))}</b> {_muted(_esc(class_label_of(key, v, locale)))}"
        else:
            val = f"<b>{_esc(K.fmt_value(key, v, locale))}</b> {_esc(unit)}"
        out.append(
            f"<b>{_esc(c['name'])}</b> {_muted('(' + _esc(c['type']) + ')')}<br>"
            f"{_muted(_esc(c['prefecture'] + ' · ' + c['admin_region']))}<br>"
            f"{_esc(name)}: {val}<br>{_muted(_esc(period))}"
        )
    return out


def _fill(key: str | None, col: str | None, locale: str) -> dict:
    codes = geometry()["codes"]
    if key and col and K.available(key):
        colors = [K.color(key, K.value(key, code, col)) for code in codes]
        text = _hover(key, col, locale)
    else:
        colors, text = [C.CLIMATE_NO_DATA] * len(codes), [""] * len(codes)
    return {**_discrete(colors), "text": text}


def _selected(code: str | None) -> tuple[dict, list[str]]:
    feats = [f for f in geometry()["communes"]["features"] if code and f["properties"]["gaz_code"] == code]
    return {"type": "FeatureCollection", "features": feats}, [f["id"] for f in feats]


def _outline(geo: dict, ids: list[str], color: str, width: float, name: str) -> go.Choroplethmap:
    return go.Choroplethmap(
        geojson=geo,
        locations=ids,
        z=[0] * len(ids),
        colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]],
        marker={"line": {"color": color, "width": width}},
        showscale=False,
        hoverinfo="skip",
        name=name,
    )


def map_figure(key: str | None, col: str | None, locale: str, code: str | None = None, region_codes: list[str] | None = None, region: str | None = None) -> go.Figure:
    g = geometry()
    fill = _fill(key, col, locale)
    sel_geo, sel_ids = _selected(code)
    view = view_for(region_codes)
    fig = go.Figure()
    fig.add_trace(
        go.Choroplethmap(
            geojson=g["outside"],
            locations=[f["id"] for f in g["outside"]["features"]],
            z=[0] * len(g["outside"]["features"]),
            colorscale=[[0, C.NO_POLY], [1, C.NO_POLY]],
            marker={"line": {"color": C.COLOR_BG, "width": 0.4}},
            showscale=False,
            hoverinfo="skip",
            name="outside",
        )
    )
    fig.add_trace(
        go.Choroplethmap(
            geojson=g["communes"],
            locations=g["ids"],
            customdata=g["codes"],
            text=fill["text"],
            z=fill["z"],
            colorscale=fill["colorscale"],
            zmin=fill["zmin"],
            zmax=fill["zmax"],
            hovertemplate="%{text}<extra></extra>",
            marker={"opacity": 0.95, "line": {"color": "rgba(10,14,26,0.55)", "width": 0.35}},
            showscale=False,
            hoverlabel=HOVERLABEL,
            name="communes",
        )
    )
    pref = g["prefectures"]
    fig.add_trace(_outline(pref, [f["id"] for f in pref["features"]], "rgba(230,234,242,0.45)", 0.8, "prefectures"))
    country = g["country"]
    fig.add_trace(_outline(country, [f["id"] for f in country["features"]], "rgba(230,234,242,0.9)", 1.4, "country"))
    fig.add_trace(_outline(sel_geo, sel_ids, "rgba(10,14,26,0.95)", 5, "selected-halo"))
    fig.add_trace(_outline(sel_geo, sel_ids, C.CLIMATE_SELECTED, 2.2, "selected"))
    fig.update_layout(
        map={"style": MAP_STYLE, **view},
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        paper_bgcolor=C.COLOR_BG,
        plot_bgcolor=C.COLOR_BG,
        showlegend=False,
        uirevision=f"region:{region or ''}",
        hoverdistance=1,
        dragmode="pan",
    )
    return fig


def patch_map(key: str | None, col: str | None, locale: str, code: str | None, region_codes: list[str] | None, region: str | None) -> Patch:
    """New values, selected commune and (when the region changes) view, without resending the geometry."""
    p = Patch()
    fill = _fill(key, col, locale)
    for k in ("z", "colorscale", "zmin", "zmax", "text"):
        p["data"][1][k] = fill[k]
    sel_geo, sel_ids = _selected(code)
    for i in (4, 5):
        p["data"][i]["geojson"] = sel_geo
        p["data"][i]["locations"] = sel_ids
        p["data"][i]["z"] = [0] * len(sel_ids)
    view = view_for(region_codes)
    p["layout"]["map"]["center"] = view["center"]
    p["layout"]["map"]["zoom"] = view["zoom"]
    p["layout"]["uirevision"] = f"region:{region or ''}"
    return p


def legend_counts(key: str, col: str) -> tuple[list[int], int]:
    """Communes per colour class and communes drawn without a value."""
    return _class_counts(key, col, None)


# ------------------------------------------------------------------------------------------------- charts


def _layout(fig: go.Figure, height: int = 320, **kw) -> go.Figure:
    fig.update_layout(
        height=height,
        margin={"l": 8, "r": 12, "t": 36, "b": 8},
        paper_bgcolor=C.COLOR_SURFACE,
        plot_bgcolor=C.COLOR_SURFACE,
        font=FONT,
        hoverlabel=HOVERLABEL,
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0, "font": {"size": 11, "color": C.COLOR_MUTED}, "bgcolor": "rgba(0,0,0,0)"},
        xaxis={"gridcolor": GRID, "zerolinecolor": GRID, "linecolor": GRID, "tickfont": {"color": C.COLOR_MUTED}, "automargin": True},
        yaxis={"gridcolor": GRID, "zerolinecolor": "rgba(255,255,255,0.25)", "linecolor": GRID, "tickfont": {"color": C.COLOR_MUTED}, "automargin": True, "title": {"font": {"size": 11, "color": C.COLOR_MUTED}}},
        **kw,
    )
    return fig


def _yfmt(key: str) -> str:
    return "%{y:." + str(int(K.param(key).get("decimals", 2))) + "f}"


def empty_chart(message: str) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=message, showarrow=False, font={"color": C.COLOR_MUTED, "size": 13}, xref="paper", yref="paper", x=0.5, y=0.5)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _layout(fig, height=260)


def _region_codes(region: str | None) -> set[str] | None:
    if not region:
        return None
    return {c["code"] for c in K.state()["by_code"].values() if c["admin_region"] == region}


def trend_chart(key: str, code: str | None, region: str | None, locale: str) -> go.Figure:
    """Yearly layers: national median with the 10th-90th percentile band, region average, selected commune."""
    t = get_dictionary(locale)["climate"]["chart"]
    p = K.param(key)
    years = [c for c in K.columns(key) if c in K.YEARS]
    yf = _yfmt(key)
    x = [c[1:] for c in years]
    stats = [K.summary_stats(list(K.column_values(key, c).values())) for c in years]
    fig = go.Figure()
    band_x = [xi for xi, s in zip(x, stats) if s]
    fig.add_trace(go.Scatter(x=band_x + band_x[::-1], y=[s["p90"] for s in stats if s] + [s["p10"] for s in stats if s][::-1], mode="lines", fill="toself", fillcolor="rgba(138,147,168,0.18)", line={"width": 0}, hoverinfo="skip", name=t["band"]))
    fig.add_trace(go.Scatter(x=x, y=[s["median"] if s else None for s in stats], mode="lines+markers", line={"color": C.COLOR_MUTED, "width": 2}, marker={"size": 5}, name=t["nationalMedian"], hovertemplate=yf + "<extra>" + t["nationalMedian"] + "</extra>"))
    st = K.state()
    reg = st["by_code"][code]["admin_region"] if code and code in st["by_code"] else region
    if reg:
        codes = _region_codes(reg)
        means = [K.summary_stats(list(K.column_values(key, c, codes).values())) for c in years]
        label = tpl(t["regionAverage"], {"region": reg})
        fig.add_trace(go.Scatter(x=x, y=[m["mean"] if m else None for m in means], mode="lines+markers", line={"color": C.COLOR_ACCENT3, "width": 2}, marker={"size": 5}, name=label, hovertemplate=yf + "<extra>" + label + "</extra>"))
    if code and code in st["by_code"]:
        name = st["by_code"][code]["name"]
        fig.add_trace(go.Scatter(x=x, y=[K.value(key, code, c) for c in years], mode="lines+markers", line={"color": "#ffffff", "width": 2.5}, marker={"size": 7}, name=name, hovertemplate=yf + "<extra>" + name + "</extra>"))
    if "normal_1991_2020" in K.columns(key):
        normal = K.value(key, code, "normal_1991_2020") if code else None
        if normal is None:
            s = K.summary_stats(list(K.column_values(key, "normal_1991_2020").values()))
            normal = s["median"] if s else None
        if normal is not None:
            fig.add_hline(y=normal, line={"color": C.COLOR_ACCENT4, "dash": "dash", "width": 1.5}, annotation_text=t["normal"], annotation_position="top left", annotation_font={"color": C.COLOR_ACCENT4, "size": 11})
    if p["scale"]["type"] == "diverging":
        fig.add_hline(y=0, line={"color": "rgba(255,255,255,0.35)", "width": 1})
    _layout(fig)
    fig.update_yaxes(title_text=K.text(p, "unit", locale))
    fig.update_xaxes(type="category")
    return fig


def scenario_chart(key: str, code: str | None, locale: str) -> go.Figure:
    """Scenario layers: national median per scenario and period, 10th-90th percentile whiskers, selected commune."""
    t = get_dictionary(locale)["climate"]
    p = K.param(key)
    cols = K.columns(key)
    kind = p["kind"]
    yf = _yfmt(key)
    fig = go.Figure()

    def x_of(col):
        if kind == "cckp":
            scen, period = col.split("_", 1)
            return period.replace("_", "-"), t["variants"][scen + "_short"]
        return K.column_label(col, locale)

    groups = K.CCKP_SCENARIOS if kind == "cckp" else cols
    for g in groups:
        gcols = [c for c in cols if (c.startswith(g + "_") if kind == "cckp" else c == g)]
        xs, ys, up, down = [], [], [], []
        for c in gcols:
            s = K.summary_stats(list(K.column_values(key, c).values()))
            if not s:
                continue
            xs.append(x_of(c))
            ys.append(s["median"])
            up.append(s["p90"] - s["median"])
            down.append(s["median"] - s["p10"])
        if not xs:
            continue
        x = [[a for a, _ in xs], [b for _, b in xs]] if kind == "cckp" else xs
        label = t["variants"][g + "_short"] if kind == "cckp" else K.column_label(g, locale)
        fig.add_trace(go.Bar(x=x, y=ys, name=label, marker={"color": SCENARIO_COLORS.get(g, C.COLOR_ACCENT3)}, opacity=0.85,
                             error_y={"type": "data", "array": up, "arrayminus": down, "color": "rgba(230,234,242,0.6)", "thickness": 1.2, "width": 4},
                             hovertemplate=yf + "<extra>" + t["chart"]["nationalMedian"] + "</extra>"))
    st = K.state()
    if code and code in st["by_code"]:
        pts = [(x_of(c), K.value(key, code, c)) for c in cols if K.value(key, code, c) is not None]
        if pts:
            x = [[a for (a, _), _ in pts], [b for (_, b), _ in pts]] if kind == "cckp" else [a for a, _ in pts]
            name = st["by_code"][code]["name"]
            fig.add_trace(go.Scatter(x=x, y=[v for _, v in pts], mode="markers", name=name, marker={"symbol": "diamond", "size": 11, "color": "#ffffff", "line": {"color": C.COLOR_BG, "width": 1.5}}, hovertemplate=yf + "<extra>" + name + "</extra>"))
    _layout(fig, barmode="overlay" if kind == "cckp" else "group", showlegend=True)
    fig.update_yaxes(title_text=K.text(p, "unit", locale))
    return fig


def _stacked(key: str, categories: list[str], counts: list[list[int]], missing: list[int], locale: str, horizontal: bool = False) -> go.Figure:
    t = get_dictionary(locale)["climate"]
    sc = K.scale(key)
    labels = K.class_labels(key, locale)
    fig = go.Figure()
    for i, (col, lab) in enumerate(zip(sc["colors"], labels)):
        vals = [c[i] for c in counts]
        kw = {"y": categories, "x": vals, "orientation": "h"} if horizontal else {"x": categories, "y": vals}
        fig.add_trace(go.Bar(name=lab, marker={"color": col}, hovertemplate="%{" + ("x" if horizontal else "y") + "} " + t["chart"]["communes"] + "<extra>" + _esc(lab) + "</extra>", **kw))
    if any(missing):
        kw = {"y": categories, "x": missing, "orientation": "h"} if horizontal else {"x": categories, "y": missing}
        fig.add_trace(go.Bar(name=t["noData"], marker={"color": C.CLIMATE_NO_DATA}, hovertemplate="%{" + ("x" if horizontal else "y") + "} " + t["chart"]["communes"] + "<extra>" + t["noData"] + "</extra>", **kw))
    _layout(fig, barmode="stack", height=340 if horizontal else 320)
    axis = fig.update_xaxes if horizontal else fig.update_yaxes
    axis(title_text=t["chart"]["nCommunes"])
    if horizontal:
        fig.update_yaxes(autorange="reversed")
    return fig


def _class_counts(key: str, col: str, codes: set[str] | None) -> tuple[list[int], int]:
    sc = K.scale(key)
    counts, missing = [0] * len(sc["colors"]), 0
    for code in geometry()["codes"]:
        if codes is not None and code not in codes:
            continue
        i = K.class_index(key, K.value(key, code, col))
        if i is None:
            missing += 1
        else:
            counts[i] += 1
    return counts, missing


def classes_time_chart(key: str, scenario: str, region: str | None, locale: str) -> go.Figure:
    """Aqueduct water stress: communes per class from the baseline to 2080 under one scenario."""
    codes = _region_codes(region)
    cols = [("baseline", K.column_label("baseline", locale, short=True))] + [(f"{scenario}_{y}", y) for y in ("2030", "2050", "2080")]
    cols = [(c, lab) for c, lab in cols if c in K.columns(key)]
    data = [_class_counts(key, c, codes) for c, _ in cols]
    return _stacked(key, [lab for _, lab in cols], [d[0] for d in data], [d[1] for d in data], locale)


def classes_region_chart(key: str, col: str, locale: str) -> go.Figure:
    """Aqueduct baseline scores: communes per class in each region."""
    regions = sorted({c["admin_region"] for c in K.state()["by_code"].values()})
    data = [_class_counts(key, col, _region_codes(r)) for r in regions]
    return _stacked(key, regions, [d[0] for d in data], [d[1] for d in data], locale)


def levels_chart(keys: list[str], region: str | None, locale: str) -> go.Figure:
    """ThinkHazard!: communes per level for every hazard that has data."""
    codes = _region_codes(region)
    keys = [k for k in keys if K.available(k)]
    if not keys:
        return empty_chart(get_dictionary(locale)["climate"]["noData"])
    data = [_class_counts(k, "level", codes) for k in keys]
    return _stacked(keys[0], [K.short_name(k, locale) for k in keys], [d[0] for d in data], [d[1] for d in data], locale, horizontal=True)


def ranking_chart(key: str, col: str, code: str | None, region: str | None, locale: str, top: int = 15) -> go.Figure:
    """Highest communes (in the region when one is chosen); the selected commune is added when outside the top."""
    t = get_dictionary(locale)["climate"]
    st = K.state()
    vals = K.column_values(key, col, _region_codes(region))
    if not vals:
        return empty_chart(t["noData"])
    order = sorted(vals, key=lambda c: -vals[c])
    shown = order[:top]
    if code in vals and code not in shown:
        shown.append(code)
    labels, colors, widths = [], [], []
    for c in shown:
        r = order.index(c) + 1
        labels.append(f"{r}. {st['by_code'][c]['name']} <span style='color:{C.COLOR_MUTED}'>({st['by_code'][c]['prefecture']})</span>")
        colors.append(K.color(key, vals[c]))
        widths.append(2 if c == code else 0)
    unit = K.text(K.param(key), "unit", locale)
    fig = go.Figure(
        go.Bar(
            y=labels,
            x=[vals[c] for c in shown],
            orientation="h",
            marker={"color": colors, "line": {"color": "#ffffff", "width": widths}},
            text=[K.fmt_value(key, vals[c], locale) for c in shown],
            textposition="outside",
            textfont={"color": C.COLOR_TEXT, "size": 11},
            cliponaxis=False,
            hovertemplate="%{x:." + str(int(K.param(key).get("decimals", 2))) + "f}" + f" {_esc(unit)}<extra></extra>",
        )
    )
    _layout(fig, height=max(300, 22 * len(shown) + 70), showlegend=False)
    fig.update_yaxes(autorange="reversed", tickfont={"size": 11, "color": C.COLOR_TEXT})
    fig.update_xaxes(title_text=unit, title_font={"size": 11, "color": C.COLOR_MUTED})
    return fig

