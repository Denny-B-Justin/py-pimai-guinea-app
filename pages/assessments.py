"""/?page=assessments: corpus of the nine-tool reports (src/app/[locale]/assessments/page.tsx)."""

from __future__ import annotations

from functools import cmp_to_key

from dash import dcc, html

from utils import constants as C
from utils.components import evidence_tile, th
from utils.coverage import median_low as med
from utils.data_access import table
from utils.documents import download_url, view_url
from utils.i18n import fmt, get_dictionary, page_href, tpl
from utils.sorting import locale_compare

TEMPLATES = ["text_tables", "photos", "standard_tables", "narrative", "other"]


def title(locale: str, params: dict) -> str:
    return get_dictionary(locale)["assessments"]["title"]


def layout(locale: str, params: dict):
    d = get_dictionary(locale)
    t, te = d["assessments"], d["assessments"]["evidence"]
    assessments, communes, evidence, events = table("assessments"), table("communes"), table("assessment_evidence"), table("hazard_events")
    by_code = {c["code"]: c for c in communes}
    reports = [a for a in assessments if a["document_type"] == "climate_report"]
    primary = [a for a in reports if a.get("is_primary")]

    by_region: dict[str, dict] = {}
    for a in primary:
        c = by_code.get(a.get("commune_code") or "")
        key = (c or {}).get("natural_region") or "–"
        r = by_region.setdefault(key, {"n": 0, "words": [], "pages": [], "tools": [], "pdf": 0})
        r["n"] += 1
        r["words"].append(a["words"])
        if a.get("pages"):
            r["pages"].append(a["pages"])
        if a.get("n_tools") is not None:
            r["tools"].append(a["n_tools"])
        if a["format"] == "pdf":
            r["pdf"] += 1

    with_flags = sum(1 for a in primary if a.get("tool_1") is not None)
    tool_pct = [(k, round(100 * sum(1 for a in primary if a.get(f"tool_{k}") is True) / with_flags) if with_flags else 0) for k in d["tools"]]

    idx = [e.get("documentation_index") or 0 for e in evidence]
    counts: dict[str, int] = {}
    for e in events:
        counts[e["hazard"]] = counts.get(e["hazard"], 0) + 1
    events_by_hazard = sorted(counts.items(), key=lambda kv: -kv[1])
    max_hazard = events_by_hazard[0][1] if events_by_hazard else 1

    by_template = []
    for k in TEMPLATES:
        g = [e for e in evidence if e.get("template") == k]
        if g:
            by_template.append(
                {
                    "k": k,
                    "n": len(g),
                    "index": med([e.get("documentation_index") or 0 for e in g]),
                    "events": med([e.get("n_events") or 0 for e in g]),
                    "unique": med([e.get("unique_share") or 0 for e in g]),
                }
            )

    prov: dict[str, int] = {}
    for a in primary:
        key = a.get("provider") or t["notDetected"]
        prov[key] = prov.get(key, 0) + 1
    providers = sorted(prov.items(), key=lambda kv: -kv[1])

    def report_cmp(a, b):
        pa = (by_code.get(a.get("commune_code") or "") or {}).get("prefecture") or ""
        pb = (by_code.get(b.get("commune_code") or "") or {}).get("prefecture") or ""
        return locale_compare(pa, pb) or locale_compare(a["file_name"], b["file_name"])

    tc = d["commune"]
    file_rows = []
    for a in sorted(reports, key=cmp_to_key(report_cmp)):
        c = by_code.get(a.get("commune_code") or "")
        v, dl = view_url(a), download_url(a)
        actions = []
        if v:
            actions.append(html.A(tc["view"], href=v, target="_blank", rel="noopener", className="link-accent"))
        if v and dl:
            actions.append(html.Span(" · ", className="muted"))
        if dl:
            actions.append(html.A(tc["download"], href=dl, className="link-accent"))
        if not v and not dl:
            actions.append(html.Span(tc["notOnline"], className="muted"))
        file_rows.append(
            html.Tr(
                [
                    html.Td(dcc.Link(c["name"], href=page_href(locale, C.PAGE_COMMUNE, code=c["code"]), className="row-link") if c else html.Span("–", className="muted")),
                    html.Td((c or {}).get("prefecture") or "–", className="muted"),
                    html.Td([a["file_name"], None if a.get("is_primary") else html.Span(t["secondVersion"], className="ml-1 muted")], className="break-all text-xs"),
                    html.Td(a["format"], className="muted"),
                    html.Td(a.get("pages") if a.get("pages") is not None else "–", className="text-right"),
                    html.Td(fmt(a["words"], locale), className="text-right"),
                    html.Td(f"{a['n_tools']}/9" if a.get("n_tools") is not None else "–", className="text-right"),
                    html.Td(a.get("provider") or "–", className="muted"),
                    html.Td(actions, className="nowrap text-xs"),
                ]
            )
        )

    evidence_section = None
    if evidence:
        evidence_section = html.Section(
            [
                html.H2(te["title"], className="section-title"),
                html.P(tpl(te["lead"], {"n": len(evidence)}), className="text-sm muted mt-1 max-w-4xl"),
                html.Div(
                    [
                        evidence_tile(te["tiles"]["events"], fmt(len(events), locale), tpl(te["tiles"]["eventsSub"], {"n": len({e["commune_code"] for e in events})})),
                        evidence_tile(te["tiles"]["index"], str(round(med(idx))), tpl(te["tiles"]["indexSub"], {"a": sum(1 for v in idx if v < 25), "b": sum(1 for v in idx if v >= 50)})),
                        evidence_tile(te["tiles"]["noQuantity"], str(sum(1 for e in evidence if (e.get("quantities") or 0) == 0)), te["tiles"]["noQuantitySub"]),
                        evidence_tile(
                            te["tiles"]["participants"],
                            str(sum(1 for e in evidence if (e.get("participation_numbers") or 0) > 0)),
                            tpl(te["tiles"]["participantsSub"], {"n": sum(1 for e in evidence if (e.get("quotations") or 0) > 0)}),
                        ),
                    ],
                    className="tiles-4 mt-4",
                ),
                html.Div(
                    [
                        html.Div(
                            [
                                html.Div(te["byHazard"], className="eyebrow"),
                                html.Div(
                                    [
                                        html.Div(
                                            [
                                                html.Div(d["eventHazards"].get(h, h), className="w-44 muted"),
                                                html.Div(html.Div(className="bar-fill", style={"width": f"{100 * n / max_hazard}%"}), className="bar-track flex-1"),
                                                html.Div(fmt(n, locale), className="w-12 text-right muted"),
                                            ],
                                            className="bar-row",
                                        )
                                        for h, n in events_by_hazard
                                    ],
                                    className="stack-15 mt-2",
                                ),
                            ]
                        ),
                        html.Div(
                            [
                                html.Div(te["byTemplate"], className="eyebrow"),
                                html.Table(
                                    [
                                        html.Thead(html.Tr([th(te["tcols"]["template"]), th(te["tcols"]["reports"], True), th(te["tcols"]["index"], True), th(te["tcols"]["events"], True), th(te["tcols"]["unique"], True)])),
                                        html.Tbody(
                                            [
                                                html.Tr(
                                                    [
                                                        html.Td(te["templates"].get(x["k"], x["k"])),
                                                        html.Td(x["n"], className="text-right"),
                                                        html.Td(round(x["index"]), className="text-right"),
                                                        html.Td(x["events"], className="text-right"),
                                                        html.Td(f"{round(100 * x['unique'])}%", className="text-right"),
                                                    ]
                                                )
                                                for x in by_template
                                            ]
                                        ),
                                    ],
                                    className="data mt-2",
                                ),
                            ]
                        ),
                    ],
                    className="grid-2 gap-6 mt-5",
                ),
                html.P(te["note"], className="text-xs muted mt-3"),
            ],
            className="card pad-4 mt-4",
        )

    return html.Div(
        [
            html.H1(t["title"], className="page-title"),
            html.P(
                tpl(
                    t["lead"],
                    {
                        "files": len(reports),
                        "communes": len(primary),
                        "pdl": sum(1 for a in assessments if a["document_type"] == "pdl_dsel"),
                        "att": sum(1 for a in assessments if a["document_type"] == "attendance_list"),
                    },
                ),
                className="page-lead max-w-3xl",
            ),
            html.Div(
                [
                    html.Section(
                        [
                            html.H2(t["byRegion"], className="section-title"),
                            html.Table(
                                [
                                    html.Thead(html.Tr([th(t["cols"]["region"]), th(t["cols"]["reports"], True), th(t["cols"]["words"], True), th(t["cols"]["pages"], True), th(t["cols"]["tools"], True), th(t["cols"]["pdf"], True)])),
                                    html.Tbody(
                                        [
                                            html.Tr(
                                                [
                                                    html.Td(k),
                                                    html.Td(r["n"], className="text-right"),
                                                    html.Td(fmt(med(r["words"]), locale), className="text-right"),
                                                    html.Td(med(r["pages"]), className="text-right"),
                                                    html.Td(f"{med(r['tools'])}/9", className="text-right"),
                                                    html.Td(f"{round(100 * r['pdf'] / r['n'])}%", className="text-right"),
                                                ]
                                            )
                                            for k, r in sorted(by_region.items(), key=lambda kv: kv[0])
                                        ]
                                    ),
                                ],
                                className="data mt-3",
                            ),
                            html.H2(t["toolShare"], className="section-title mt-6"),
                            html.Div(
                                [
                                    html.Div(
                                        [
                                            html.Div(f"{k}. {d['tools'][k]}", className="w-72 truncate muted"),
                                            html.Div(html.Div(className="bar-fill", style={"width": f"{pct}%"}), className="bar-track flex-1"),
                                            html.Div(f"{pct}%", className="w-10 text-right muted"),
                                        ],
                                        className="bar-row gap-3",
                                    )
                                    for k, pct in tool_pct
                                ],
                                className="stack-15 mt-3",
                            ),
                        ],
                        className="card pad-4 col-span-2",
                    ),
                    html.Section(
                        [
                            html.H2(t["providers"], className="section-title"),
                            html.Table(html.Tbody([html.Tr([html.Td(p), html.Td(n, className="text-right")]) for p, n in providers]), className="data mt-3"),
                            html.P(t["providersNote"], className="text-xs muted mt-3"),
                            dcc.Link(t["listWithReport"], href=page_href(locale, C.PAGE_COMMUNES, status="report"), className="btn btn-ghost w-full mt-4"),
                        ],
                        className="card pad-4",
                    ),
                ],
                className="grid-3 gap-4",
            ),
            evidence_section,
            html.Section(
                html.Table(
                    [
                        html.Thead(
                            html.Tr(
                                [
                                    th(t["fileCols"]["commune"]),
                                    th(t["fileCols"]["prefecture"]),
                                    th(t["fileCols"]["file"]),
                                    th(t["fileCols"]["format"]),
                                    th(t["fileCols"]["pages"], True),
                                    th(t["fileCols"]["words"], True),
                                    th(t["fileCols"]["tools"], True),
                                    th(t["fileCols"]["provider"]),
                                    th(tc["actions"]),
                                ]
                            )
                        ),
                        html.Tbody(file_rows),
                    ],
                    className="data",
                ),
                className="card mt-4 table-scroll",
            ),
        ],
        className="container page-pad",
    )
