"""/?page=commune&code=<code>: one commune (src/app/[locale]/communes/[code]/page.tsx)."""

from __future__ import annotations

from dash import dcc, html

from utils import constants as C
from utils.components import bar, chip, eyebrow, kv_row, section_title, th
from utils.coverage import commune_detail
from utils.documents import download_url, fmt_size, view_url
from utils.i18n import fmt, get_dictionary, page_href, tpl

COMPONENTS = ["events", "places", "discrimination", "local_content", "interpretation", "actors_options"]


def title(locale: str, params: dict) -> str | None:
    d = commune_detail(params.get("code", ""))
    return f"{d['commune']['name']} ({d['commune']['prefecture']})" if d else None


def doc_links(a: dict, t: dict):
    """DocLinks: View (PDF copy) and Download (original), or "Not available online"."""
    view, download = view_url(a), download_url(a)
    if not view and not download:
        return html.Span(t["notOnline"], className="text-xs muted")
    size = fmt_size(a.get("size_bytes"))
    fmt_label = a.get("format", "")
    return html.Span(
        [
            html.A(t["view"], href=view, target="_blank", rel="noopener", className="btn btn-primary btn-xs") if view else None,
            html.A(
                [t["download"], " ", html.Span(f".{fmt_label}", className="muted") if fmt_label != "pdf" else None],
                href=download,
                className="btn btn-ghost btn-xs",
                title=f"{t['download']} ({fmt_label}{', ' + size if size else ''})",
            )
            if download
            else None,
        ],
        className="doc-links",
    )


def layout(locale: str, params: dict):
    d = commune_detail(params.get("code", ""))
    if not d:
        return None
    dic = get_dictionary(locale)
    t, te, tc = dic["commune"], dic["commune"]["evidence"], dic["communes"]
    c, files, hazards, investments = d["commune"], d["files"], d["hazards"], d["investments"]
    prefecture, evidence, events, questions = d["prefecture"], d["evidence"], d["events"], d["questions"]
    f = lambda n: fmt(n, locale)  # noqa: E731
    primary = next((x for x in files if x.get("is_primary")), None) or next((x for x in files if x["document_type"] == "climate_report"), None)

    totals: dict[str, int] = {}
    for h in hazards:
        totals[h["hazard"]] = totals.get(h["hazard"], 0) + h["mentions"]
    hazard_totals = sorted(totals.items(), key=lambda kv: -kv[1])
    max_hz = hazard_totals[0][1] if hazard_totals else 1

    fndl = sorted([i for i in investments if i["source"] == "FNDL"], key=lambda i: i.get("year_pai") or "")
    bp = [i for i in investments if i["source"] == "BP2024"]
    status_key = "report" if c.get("has_report") else "pdl_only" if c.get("has_pdl") else "none"
    status_color = C.STATUS_COLOR[status_key]
    doc_index = evidence.get("documentation_index") if evidence else None
    band = None if doc_index is None else "thin" if doc_index < 25 else "partial" if doc_index < 50 else "well"
    undated = [h for h in (evidence.get("hazards_undated") or "").split(";") if h] if evidence else []

    timeline: dict[str, dict] = {}
    for e in events:
        k = f"{e['year']}|{e['text']}"
        row = timeline.setdefault(k, {"year": e["year"], "text": e["text"], "recurrent": e["recurrent"], "hazards": []})
        if e["hazard"] not in row["hazards"]:
            row["hazards"].append(e["hazard"])

    pref_label = f"{t['prefecture']} {c['prefecture']}" if locale == "fr" else f"{c['prefecture']} {t['prefecture']}"
    region_label = f"{t['region']} {c['admin_region']}" if locale == "fr" else f"{c['admin_region']} {t['region']}"
    meta = [f"{pref_label} · {region_label} · {c['natural_region']}"]
    if c.get("code_2025"):
        meta += [f" · {tc['matdCode']} ", html.Span(c["code_2025"], className="mono text-color")]
        if c.get("code_2025_duplicate"):
            meta.append(html.Span(f"({tc['dupWarning']})", className="ml-1 accent4", title=tc["dupWarning"]))
        if c.get("code_2025_corrected"):
            meta.append(html.Span(f"({tc['correctedShort']})", className="ml-1 accent4", title=tc["correctedWarning"]))
        if c.get("code_2025_prev"):
            meta += [f" · {tc['prevCode']} ", html.Span(c["code_2025_prev"], className="mono")]
    meta += [f" · {tc['internalCode']} ", html.Span(c["code"], className="mono")]
    if c.get("adm3_pcode"):
        meta += [f" · {t['pcode']} ", html.Span(c["adm3_pcode"], className="mono")]

    # --- assessment section
    if not files:
        files_block = html.P(t["noFile"], className="muted mt-2")
    else:
        files_block = html.Table(
            [
                html.Thead(
                    html.Tr(
                        [th(t["cols"]["file"]), th(t["cols"]["type"]), th(t["cols"]["format"]), th(t["cols"]["pages"], True), th(t["cols"]["words"], True), th(t["cols"]["provider"]), th(t["cols"]["tools"], True), th(t["actions"])]
                    )
                ),
                html.Tbody(
                    [
                        html.Tr(
                            [
                                html.Td([x["file_name"], chip(t["counted"], "chip-accent2 ml-2") if x.get("is_primary") else None], className="file-cell"),
                                html.Td(dic["docTypes"][x["document_type"]], className="muted"),
                                html.Td(x["format"], className="muted"),
                                html.Td(f(x.get("pages")), className="text-right"),
                                html.Td(f(x.get("words")), className="text-right"),
                                html.Td(x.get("provider") or "–", className="muted"),
                                html.Td(f"{x['n_tools']}/9" if x.get("n_tools") is not None else "–", className="text-right"),
                                html.Td(doc_links(x, t), className="nowrap"),
                            ]
                        )
                        for x in files
                    ]
                ),
            ],
            className="data",
        )
        files_block = html.Div(files_block, className="table-x mt-3")

    tools_block = None
    if primary:
        tiles = []
        for k, name in dic["tools"].items():
            present = primary.get(f"tool_{k}")
            cls = "tool-chip present" if present else "tool-chip unknown" if present is None else "tool-chip missing"
            dot = "dot dot-accent2" if present else "dot dot-muted" if present is None else "dot dot-accent4"
            tiles.append(html.Div([html.Span(className=dot), html.Span(f"{k}.", className="muted"), f" {name}"], className=cls))
        tools_block = html.Div([eyebrow(t["toolsTitle"]), html.Div(tiles, className="tools-grid mt-2"), html.P(t["toolsNote"], className="text-xs muted mt-2")], className="mt-4")

    hazards_block = None
    if hazard_totals:
        hazards_block = html.Div(
            [
                eyebrow(t["hazardsTitle"]),
                html.Div(
                    [
                        html.Div(
                            [
                                html.Div(dic["hazards"].get(h, h), className="w-44 muted"),
                                html.Div(className="hz-bar", style={"width": f"{max(4, 100 * n / max_hz)}%"}),
                                html.Div(n, className="muted"),
                            ],
                            className="hz-row",
                        )
                        for h, n in hazard_totals
                    ],
                    className="stack-1 mt-2",
                ),
            ],
            className="mt-5",
        )

    assessment = html.Section(
        [
            section_title(t["sectionAssessment"]),
            files_block,
            tools_block,
            hazards_block,
            html.P(f"{t['note']}: {c['notes']}", className="text-xs muted mt-4") if c.get("notes") else None,
            html.P(f"{t['folder']}: {c['folder_path']}", className="text-xs muted mt-2 break-all") if c.get("folder_path") else None,
        ],
        className="card pad-4 col-span-2",
    )

    indicators = html.Section(
        [
            section_title(t["indicators"]),
            html.Dl(
                [
                    kv_row(t["prefPop"], f(prefecture.get("population_2024") if prefecture else None)),
                    kv_row(t["women"], f(prefecture.get("population_f_2024") if prefecture else None)),
                    kv_row(t["communeArea"], f"{f(round(c['area_km2']))} km²" if c.get("area_km2") else t["noPolygon"]),
                    kv_row(t["prefArea"], f"{f(round(prefecture['area_km2']))} km²" if prefecture else "–"),
                    kv_row(t["centre"], f"{c['center_lat']:.3f}, {c['center_lon']:.3f}" if c.get("center_lat") else "–"),
                ],
                className="kv-list kv-gap-2 mt-3",
            ),
            html.P(t["popNote"], className="text-xs muted mt-3"),
            html.H3(t["investments"], className="sub-title mt-5"),
            html.Dl([kv_row(t["fndlCount"], str(len(fndl))), kv_row(t["bpCount"], str(len(bp)))], className="kv-list mt-2"),
            dcc.Link(tpl(t["prefPage"], {"name": prefecture["name"]}), href=page_href(locale, C.PAGE_PREFECTURE, pcode=prefecture["pcode"]), className="btn btn-ghost w-full mt-4")
            if prefecture
            else None,
            dcc.Link(t["climateProfile"], href=page_href(locale, C.PAGE_CLIMATE, code=c["code"]), className="btn btn-ghost w-full mt-2"),
        ],
        className="card pad-4",
    )

    # --- evidence section
    evidence_block = None
    if evidence and band:
        timeline_rows = list(timeline.values())
        evidence_block = html.Section(
            [
                section_title(te["title"]),
                html.P(te["lead"], className="text-sm muted mt-1 max-w-4xl"),
                html.Div(
                    [
                        html.Div(
                            [
                                html.Div([html.Div(round(doc_index or 0), className="big-number"), html.Div(f"/ 100 · {te['bands'][band]}", className="muted pb-1")], className="index-head"),
                                eyebrow(te["index"], "mt-1"),
                                html.Div(
                                    [
                                        html.Div([html.Div(te["components"][k], className="w-52 muted shrink-0"), bar(round(100 * (evidence.get(f"c_{k}") or 0)), "bar-fill-sm")], className="comp-row")
                                        for k in COMPONENTS
                                    ],
                                    className="stack-15 mt-4",
                                ),
                                html.Dl(
                                    [
                                        kv_row(te["facts"]["datedEvents"], str(evidence.get("n_events") or 0)),
                                        kv_row(te["facts"]["undated"], ", ".join(dic["eventHazards"].get(h, h) for h in undated) if undated else te["none"]),
                                        kv_row(te["facts"]["quantities"], str(evidence.get("quantities") or 0)),
                                        kv_row(te["facts"]["participants"], tc["yes"] if (evidence.get("participation_numbers") or 0) > 0 else tc["no"]),
                                        kv_row(te["facts"]["coordinates"], tc["yes"] if evidence.get("has_gps") else tc["no"]),
                                        kv_row(te["facts"]["uniqueText"], f"{round(100 * (evidence.get('unique_share') or 0))}%"),
                                    ],
                                    className="kv-list mt-4",
                                ),
                                html.P(te["sharedFlag"], className="text-xs accent4 mt-3") if (evidence.get("max_similarity") or 0) >= 0.6 else None,
                                html.P(te["photoBased"], className="text-xs accent4 mt-2") if evidence.get("photo_based") else None,
                            ]
                        ),
                        html.Div(
                            [
                                eyebrow(te["eventsTitle"]),
                                html.P(te["eventsNone"], className="text-sm muted mt-2")
                                if not timeline_rows
                                else html.Ul(
                                    [
                                        html.Li(
                                            [
                                                html.Span(e["year"], className="event-year"),
                                                html.Span(
                                                    [chip(dic["eventHazards"].get(h, h), "chip-event") for h in e["hazards"]]
                                                    + ([html.Span(f"({te['recurrent']})", className="text-xs muted")] if e["recurrent"] else [])
                                                    + [html.Span(e["text"], className="event-text")]
                                                ),
                                            ],
                                            className="event-row",
                                        )
                                        for e in timeline_rows
                                    ],
                                    className="event-list mt-2",
                                ),
                            ]
                        ),
                        html.Div(
                            [
                                eyebrow(te["questionsTitle"]),
                                html.P(te["questionsLead"], className="text-xs muted mt-1"),
                                html.Ol(
                                    [
                                        html.Li(
                                            [
                                                html.Div(f"{q['rank']}. {(dic['probes'].get(q['probe']) or {}).get('name') or q['probe_name']}", className="question-probe"),
                                                html.Div(q["question_fr"] if locale == "fr" else q["question_en"], className="question-text"),
                                                html.Div(q["question_fr"], className="question-fr") if locale != "fr" else None,
                                                html.Div(f"{te['why']} {(dic['probes'].get(q['probe']) or {}).get('trigger') or q['trigger']}.", className="text-xs muted mt-1"),
                                            ],
                                            className="question-card",
                                        )
                                        for q in questions
                                    ],
                                    className="question-list mt-2",
                                ),
                            ]
                        ),
                    ],
                    className="grid-3 gap-6 mt-4",
                ),
            ],
            className="card pad-4 mt-4",
        )

    bp_block = html.Section(
        [
            section_title(t["bpTitle"]),
            html.P(t["bpNone"], className="muted mt-2")
            if not bp
            else html.Table(
                [
                    html.Thead(html.Tr([th(t["bpCols"]["project"]), th(t["bpCols"]["domain"]), th(t["bpCols"]["location"]), th(t["bpCols"]["safeguards"])])),
                    html.Tbody(
                        [
                            html.Tr(
                                [
                                    html.Td(i.get("label"), className="max-w-md"),
                                    html.Td(i.get("domain") or "–", className="muted"),
                                    html.Td(i.get("localisation") or "–", className="muted"),
                                    html.Td(i.get("safeguards_observation") or "–", className="max-w-lg pre-line text-xs muted"),
                                ]
                            )
                            for i in bp
                        ]
                    ),
                ],
                className="data mt-3",
            ),
        ],
        className="card pad-4 mt-4",
    )

    fndl_block = html.Section(
        [
            section_title(t["fndlTitle"]),
            html.P(t["bpNone"], className="muted mt-2")
            if not fndl
            else html.Table(
                [
                    html.Thead(
                        html.Tr(
                            [
                                th(t["fndlCols"]["pai"]),
                                th(t["fndlCols"]["project"]),
                                th(t["fndlCols"]["domain"]),
                                th(t["fndlCols"]["type"]),
                                th(t["fndlCols"]["works"]),
                                th(t["fndlCols"]["location"]),
                                th(t["fndlCols"]["beneficiaries"], True),
                            ]
                        )
                    ),
                    html.Tbody(
                        [
                            html.Tr(
                                [
                                    html.Td(i.get("year_pai"), className="muted"),
                                    html.Td(i.get("label"), className="max-w-md"),
                                    html.Td(i.get("domain") or "–", className="muted"),
                                    html.Td(i.get("project_type") or "–", className="muted"),
                                    html.Td(i.get("realisation_type") or "–", className="muted"),
                                    html.Td(i.get("localisation") or "–", className="muted"),
                                    html.Td(f(i.get("beneficiaries")), className="text-right"),
                                ]
                            )
                            for i in fndl
                        ]
                    ),
                ],
                className="data mt-3",
            ),
        ],
        className="card pad-4 mt-4",
    )

    return html.Div(
        [
            html.Nav([dcc.Link(t["breadcrumb"], href=page_href(locale, C.PAGE_COMMUNES), className="crumb-link"), f" / {c['prefecture']}"], className="breadcrumb"),
            html.Div(
                [
                    html.Div(
                        [
                            html.H1([c["name"], " ", html.Span(t["cu"] if c["type"] == "CU" else t["cr"], className="title-suffix")], className="detail-title"),
                            html.Div(meta, className="muted mt-1"),
                        ]
                    ),
                    html.Span(dic["status"][status_key], className="chip chip-lg", style={"background": status_color + "33", "color": status_color}),
                ],
                className="detail-head",
            ),
            html.Div([assessment, indicators], className="grid-3 gap-4 mt-6"),
            evidence_block,
            bp_block,
            fndl_block,
        ],
        className="container page-pad",
    )

