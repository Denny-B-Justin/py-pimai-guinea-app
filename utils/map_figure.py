"""Coverage map (port of src/components/CoverageMap.tsx) drawn with Plotly's MapLibre choropleth.

Trace order in the figure, kept fixed so callbacks can update it with a small Patch:
  0  communes fill        (visible at commune level)
  1  prefectures fill     (visible at prefecture level)
  2  prefecture outlines  (always shown, white, no hover)
  3  selected unit        (white outline of the clicked commune or prefecture)
"""

from __future__ import annotations

import html as _html
import json
from functools import lru_cache

import plotly.graph_objects as go
from dash import Patch

from utils import constants as C
from utils.coverage import commune_coverage, prefecture_coverage
from utils.data_access import snapshot
from utils.i18n import get_dictionary, number, tpl

MAP_STYLE = {"version": 8, "sources": {}, "layers": [{"id": "bg", "type": "background", "paint": {"background-color": C.COLOR_BG}}]}
MAP_CENTER = {"lon": -11.35, "lat": 9.95}
MAP_ZOOM = 6.05


# ------------------------------------------------------------------------------------------------- geometry


def _round(coords):
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], 4), round(coords[1], 4)]
    out = [_round(c) for c in coords]
    if out and isinstance(out[0][0], (int, float)):  # a ring: drop consecutive duplicates created by rounding
        ring = [out[0]] + [p for i, p in enumerate(out[1:], 1) if p != out[i - 1]]
        if len(ring) >= 4:
            return ring
    return out


@lru_cache(maxsize=None)
def _geojson(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        g = json.load(fh)
    for f in g["features"]:
        f["geometry"]["coordinates"] = _round(f["geometry"]["coordinates"])
    return {"type": "FeatureCollection", "features": g["features"]}


def communes_geo() -> dict:
    return _geojson(str(C.COMMUNES_GEOJSON))


def prefectures_geo() -> dict:
    return _geojson(str(C.PREFECTURES_GEOJSON))


# ------------------------------------------------------------------------------------------------- values and colours


def bins(values: list[float], n: int = 5) -> list[float]:
    """Quantile breaks of the positive values (same as the JS helper)."""
    v = sorted(x for x in values if x > 0)
    if not v:
        return [1, 2, 3, 4, 5]
    out = []
    for i in range(1, n + 1):
        idx = min(len(v) - 1, (len(v) * i) // n - (0 if i == n else 1))
        out.append(v[max(idx, 0)])
    return list(dict.fromkeys(out))


def ramp_color(value, breaks: list[float]) -> str:
    if value is None:
        return C.NO_POLY
    if value <= 0:
        return C.RAMP[0]
    for i, b in enumerate(breaks):
        if value <= b:
            return C.RAMP[min(i + 1, len(C.RAMP) - 1)]
    return C.RAMP[-1]


def _state() -> dict:
    """Lookups and class breaks, memoised per data snapshot."""
    snap = snapshot()
    if "map_state" in snap.derived:
        return snap.derived["map_state"]
    communes, prefectures = commune_coverage(), prefecture_coverage()
    agg: dict[str, dict] = {}
    for c in communes:
        if not c["prefecture_pcode"]:
            continue
        a = agg.setdefault(c["prefecture_pcode"], {"idx": [], "events": 0})
        if c["documentation_index"] is not None:
            a["idx"].append(c["documentation_index"])
        a["events"] += c["n_events"] or 0
    pref_agg = {
        k: {"index": round(sorted(a["idx"])[len(a["idx"]) // 2]) if a["idx"] else None, "events": a["events"]} for k, a in agg.items()
    }
    breaks = {
        "communes": {
            "tools": [5, 6, 7, 8, 9],
            "evidence": C.INDEX_BREAKS,
            "events": bins([c["n_events"] or 0 for c in communes]),
            "fndl": bins([c["n_fndl"] for c in communes]),
            "bp2024": bins([c["n_bp2024"] for c in communes]),
            "population": bins([c["prefecture_population_2024"] or 0 for c in communes]),
        },
        "prefectures": {
            "assessments": [20, 40, 60, 80, 100],
            "evidence": C.INDEX_BREAKS,
            "events": bins([a["events"] for a in pref_agg.values()]),
            "fndl": bins([p["n_fndl"] for p in prefectures]),
            "bp2024": bins([p["n_bp2024"] for p in prefectures]),
            "population": bins([p["population_2024"] or 0 for p in prefectures]),
        },
    }
    state = {
        "by_code": {c["code"]: c for c in communes},
        "by_pcode": {p["pcode"]: p for p in prefectures},
        "pref_agg": pref_agg,
        "breaks": breaks,
        "no_polygon": [c for c in communes if not c["adm3_pcode"]],
    }
    snap.derived["map_state"] = state
    return state


def commune_value(c: dict | None, m: str):
    if not c:
        return None
    if m == "tools":
        return c["n_tools"] if c["status"] == "report" else 0
    if m == "evidence":
        return 0 if c["documentation_index"] is None else max(1, round(c["documentation_index"]))
    if m == "events":
        return c["n_events"] or 0
    if m == "fndl":
        return c["n_fndl"]
    if m == "bp2024":
        return c["n_bp2024"]
    if m == "population":
        return c["prefecture_population_2024"]
    return None


def pref_value(p: dict | None, m: str, pref_agg: dict):
    if not p:
        return None
    if m in ("assessments", "tools"):
        return round(100 * p["n_with_report"] / p["n_communes"]) if p["n_communes"] else 0
    if m == "evidence":
        return (pref_agg.get(p["pcode"]) or {}).get("index") or 0
    if m == "events":
        return (pref_agg.get(p["pcode"]) or {}).get("events", 0)
    if m == "fndl":
        return p["n_fndl"]
    if m == "bp2024":
        return p["n_bp2024"]
    return p["population_2024"]


def _colors(level: str, metric: str) -> list[str]:
    s = _state()
    if level == "communes":
        out = []
        for f in communes_geo()["features"]:
            c = s["by_code"].get(str(f["properties"].get("gaz_code") or ""))
            if not c:
                out.append(C.NO_POLY)
            elif metric == "assessments":
                out.append(C.STATUS_COLOR[c["status"]])
            else:
                out.append(ramp_color(commune_value(c, metric), s["breaks"]["communes"].get(metric, [1, 2, 3, 4, 5])))
        return out
    key = "assessments" if metric == "tools" else metric
    out = []
    for f in prefectures_geo()["features"]:
        p = s["by_pcode"].get(str(f["properties"].get("adm2_pcode") or ""))
        out.append(C.NO_POLY if not p or not p["in_project"] else ramp_color(pref_value(p, metric, s["pref_agg"]), s["breaks"]["prefectures"][key]))
    return out


def _discrete(colors: list[str]) -> dict:
    """z values and a stepped colour scale that reproduce one exact colour per feature."""
    palette = list(dict.fromkeys(colors))
    k = len(palette)
    scale = []
    for i, col in enumerate(palette):
        scale += [[i / k, col], [(i + 1) / k, col]]
    return {"z": [palette.index(c) for c in colors], "colorscale": scale, "zmin": -0.5, "zmax": k - 0.5}


# ------------------------------------------------------------------------------------------------- hover


def _esc(s) -> str:
    return _html.escape(str(s or ""))


def _muted(s: str) -> str:
    return f"<span style='color:{C.COLOR_MUTED}'>{s}</span>"


def _commune_hover(locale: str) -> list[str]:
    s, d = _state(), get_dictionary(locale)
    t, status = d["map"], d["status"]
    out = []
    for f in communes_geo()["features"]:
        props = f["properties"]
        c = s["by_code"].get(props.get("gaz_code") or "")
        if c:
            tools = f" · {c['n_tools']}/9 {_esc(t['tools'])}" if c["status"] == "report" and c["n_tools"] is not None else ""
            out.append(
                f"<b>{_esc(c['name'])}</b> {_muted('(' + c['type'] + ')')}<br>{_muted(_esc(c['prefecture']))}<br>"
                f"{_esc(status[c['status']])}{tools}<br>"
                f"{_esc(t['fndlProjects'])}: {c['n_fndl']} · {_esc(t['bpProjects'])}: {c['n_bp2024']}<br>"
                f"{_esc(t['prefPop'])}: {number(c['prefecture_population_2024'], locale)}"
            )
        else:
            out.append(f"<b>{_esc(props.get('adm3_name'))}</b><br>{_muted(_esc(t['notInProject']))}")
    return out


def _pref_hover(locale: str) -> list[str]:
    s, t = _state(), get_dictionary(locale)["map"]
    out = []
    for f in prefectures_geo()["features"]:
        props = f["properties"]
        p = s["by_pcode"].get(props.get("adm2_pcode") or "")
        if p:
            region = f"{t['region']} {p['admin_region']}" if locale == "fr" else f"{p['admin_region']} {t['region']}"
            out.append(
                f"<b>{_esc(p['name'])}</b><br>{_muted(_esc(region))}<br>"
                f"{_esc(tpl(t['communesWithReport'], {'a': p['n_with_report'], 'b': p['n_communes']}))}<br>"
                f"{_esc(t['fndlProjects'])}: {p['n_fndl']} · {_esc(t['bpProjects'])}: {p['n_bp2024']}<br>"
                f"{_esc(t['population'])}: {number(p['population_2024'], locale)}"
            )
        else:
            out.append(f"<b>{_esc(props.get('adm2_name'))}</b>")
    return out


# ------------------------------------------------------------------------------------------------- figure


def _selected_geo(selected: dict | None) -> tuple[dict, list[str], str]:
    if not selected:
        return {"type": "FeatureCollection", "features": []}, [], "properties.adm3_pcode"
    if selected["level"] == "communes":
        feats = [f for f in communes_geo()["features"] if f["properties"].get("gaz_code") == selected["id"]]
        return {"type": "FeatureCollection", "features": feats}, [f["properties"]["adm3_pcode"] for f in feats], "properties.adm3_pcode"
    feats = [f for f in prefectures_geo()["features"] if f["properties"].get("adm2_pcode") == selected["id"]]
    return {"type": "FeatureCollection", "features": feats}, [f["properties"]["adm2_pcode"] for f in feats], "properties.adm2_pcode"


def build_figure(locale: str, level: str = "communes", metric: str = "assessments", selected: dict | None = None) -> go.Figure:
    cg, pg = communes_geo(), prefectures_geo()
    c_ids = [f["properties"]["adm3_pcode"] for f in cg["features"]]
    p_ids = [f["properties"]["adm2_pcode"] for f in pg["features"]]
    c_colors = _discrete(_colors("communes", metric))
    p_colors = _discrete(_colors("prefectures", metric))
    sel_geo, sel_ids, sel_key = _selected_geo(selected)
    hoverlabel = {"bgcolor": C.COLOR_SURFACE_2, "bordercolor": "rgba(255,255,255,0.1)", "font": {"color": C.COLOR_TEXT, "size": 13, "family": "Inter, system-ui, sans-serif"}, "align": "left"}

    fig = go.Figure()
    fig.add_trace(
        go.Choroplethmap(
            geojson=cg,
            locations=c_ids,
            featureidkey="properties.adm3_pcode",
            customdata=[f["properties"].get("gaz_code") or "" for f in cg["features"]],
            text=_commune_hover(locale),
            hovertemplate="%{text}<extra></extra>",
            marker={"opacity": 0.85, "line": {"color": C.COLOR_BG, "width": 0.5}},
            showscale=False,
            visible=level == "communes",
            hoverlabel=hoverlabel,
            name="communes",
            **c_colors,
        )
    )
    fig.add_trace(
        go.Choroplethmap(
            geojson=pg,
            locations=p_ids,
            featureidkey="properties.adm2_pcode",
            customdata=p_ids,
            text=_pref_hover(locale),
            hovertemplate="%{text}<extra></extra>",
            marker={"opacity": 0.85, "line": {"color": "rgba(0,0,0,0)", "width": 0}},
            showscale=False,
            visible=level == "prefectures",
            hoverlabel=hoverlabel,
            name="prefectures",
            **p_colors,
        )
    )
    fig.add_trace(
        go.Choroplethmap(
            geojson=pg,
            locations=p_ids,
            featureidkey="properties.adm2_pcode",
            z=[0] * len(p_ids),
            colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]],
            marker={"line": {"color": "rgba(230,234,242,0.7)", "width": 1.6 if level == "communes" else 1.2}},
            showscale=False,
            hoverinfo="skip",
            name="prefecture-lines",
        )
    )
    fig.add_trace(
        go.Choroplethmap(
            geojson=sel_geo,
            locations=sel_ids,
            featureidkey=sel_key,
            z=[0] * len(sel_ids),
            colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]],
            marker={"line": {"color": "#ffffff", "width": 2.5}},
            showscale=False,
            hoverinfo="skip",
            name="selected",
        )
    )
    fig.update_layout(
        map={"style": MAP_STYLE, "center": MAP_CENTER, "zoom": MAP_ZOOM},
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        paper_bgcolor=C.COLOR_BG,
        plot_bgcolor=C.COLOR_BG,
        showlegend=False,
        uirevision="coverage-map",  # keeps the user's zoom and pan when the indicator changes
        hoverdistance=1,
        dragmode="pan",
    )
    return fig


def patch_metric(level: str, metric: str) -> Patch:
    """Small update for a new level or indicator: colours, visibility and outline width only."""
    p = Patch()
    for i, lvl in ((0, "communes"), (1, "prefectures")):
        enc = _discrete(_colors(lvl, metric))
        p["data"][i]["z"] = enc["z"]
        p["data"][i]["colorscale"] = enc["colorscale"]
        p["data"][i]["zmin"] = enc["zmin"]
        p["data"][i]["zmax"] = enc["zmax"]
        p["data"][i]["visible"] = level == lvl
    p["data"][2]["marker"]["line"]["width"] = 1.6 if level == "communes" else 1.2
    return p


def patch_selected(selected: dict | None, p: Patch | None = None) -> Patch:
    p = p or Patch()
    geo, ids, key = _selected_geo(selected)
    p["data"][3]["geojson"] = geo
    p["data"][3]["locations"] = ids
    p["data"][3]["featureidkey"] = key
    p["data"][3]["z"] = [0] * len(ids)
    return p


# ------------------------------------------------------------------------------------------------- legend


def legend_items(level: str, metric: str, locale: str) -> list[tuple[str, str]]:
    d = get_dictionary(locale)
    if level == "communes" and metric == "assessments":
        return [(C.STATUS_COLOR[k], d["status"][k]) for k in ("report", "pdl_only", "none")]
    s = _state()
    if level == "communes":
        b = s["breaks"]["communes"].get("tools" if metric == "assessments" else metric, [])
    else:
        b = s["breaks"]["prefectures"].get("assessments" if metric == "tools" else metric, [])
    unit = "%" if level == "prefectures" and metric in ("assessments", "tools") else ""
    items = [(C.RAMP[0], "0")]
    prev = 0
    for i, x in enumerate(b):
        label = f"{number(x, locale)}{unit}" if prev + 1 == x else f"{number(prev + 1, locale)}–{number(x, locale)}{unit}"
        items.append((C.RAMP[min(i + 1, len(C.RAMP) - 1)], label))
        prev = x
    return items


def map_state():
    """Public accessor for the side panel (lookups by code)."""
    return _state()
