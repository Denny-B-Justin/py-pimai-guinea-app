"""Derived tables: commune details, commune and prefecture coverage, summary (port of src/lib/data.ts)."""

from __future__ import annotations

from collections import defaultdict

from utils.data_access import snapshot


def _group(rows, key):
    out = defaultdict(list)
    for r in rows:
        k = r.get(key)
        if k is not None:
            out[k].append(r)
    return out


def _details() -> dict[str, dict]:
    snap = snapshot()
    if "details" in snap.derived:
        return snap.derived["details"]
    t = snap.tables
    ev_by_code = {e["commune_code"]: e for e in t["assessment_evidence"]}
    events_by_code = _group(t["hazard_events"], "commune_code")
    questions_by_code = _group(t["second_round_questions"], "commune_code")
    pref_by_code = {p["pcode"]: p for p in t["prefectures"]}
    files = _group(t["assessments"], "commune_code")
    hz_by_assessment = _group(t["assessment_hazards"], "assessment_id")
    inv = _group(t["investments"], "commune_code")
    details = {}
    for c in t["communes"]:
        f = files.get(c["code"], [])
        details[c["code"]] = {
            "commune": c,
            "files": f,
            "hazards": [h for a in f for h in hz_by_assessment.get(a["id"], [])],
            "investments": inv.get(c["code"], []),
            "prefecture": pref_by_code.get(c["prefecture_pcode"]) if c.get("prefecture_pcode") else None,
            "evidence": ev_by_code.get(c["code"]),
            "events": sorted(events_by_code.get(c["code"], []), key=lambda e: (e["year"], e["id"])),
            "questions": sorted(questions_by_code.get(c["code"], []), key=lambda q: q["rank"]),
        }
    snap.derived["details"] = details
    return details


def commune_detail(code: str) -> dict | None:
    return _details().get(code)


def commune_coverage() -> list[dict]:
    snap = snapshot()
    if "coverage" in snap.derived:
        return snap.derived["coverage"]
    out = []
    for d in _details().values():
        c, files, investments, prefecture, evidence = d["commune"], d["files"], d["investments"], d["prefecture"], d["evidence"]
        a = next((f for f in files if f.get("is_primary")), None)
        fndl = [i for i in investments if i["source"] == "FNDL"]
        out.append(
            {
                "code": c["code"],
                "code_2025": c.get("code_2025"),
                "code_2025_duplicate": bool(c.get("code_2025_duplicate")),
                "code_2025_prev": c.get("code_2025_prev"),
                "code_2025_corrected": bool(c.get("code_2025_corrected")),
                "prefecture_code_2025": c.get("prefecture_code_2025"),
                "region_code_2025": c.get("region_code_2025"),
                "name": c["name"],
                "type": c["type"],
                "prefecture": c["prefecture"],
                "prefecture_pcode": c.get("prefecture_pcode"),
                "adm3_pcode": c.get("adm3_pcode"),
                "status": "report" if c.get("has_report") else "pdl_only" if c.get("has_pdl") else "none",
                "assessment_available": bool(c.get("has_report") or c.get("has_pdl")),
                "investment_available": len(investments) > 0,
                "n_tools": a.get("n_tools") if a else None,
                "provider": a.get("provider") if a else None,
                "n_fndl": len(fndl),
                "n_fndl_2019": sum(1 for i in fndl if i.get("year_pai") == "2019"),
                "n_fndl_2021": sum(1 for i in fndl if i.get("year_pai") == "2021"),
                "n_fndl_2023": sum(1 for i in fndl if i.get("year_pai") == "2023"),
                "n_bp2024": len(investments) - len(fndl),
                "prefecture_population_2024": prefecture.get("population_2024") if prefecture else None,
                "area_km2": c.get("area_km2"),
                "documentation_index": evidence.get("documentation_index") if evidence else None,
                "n_events": evidence.get("n_events") if evidence else None,
                "n_questions": len(d["questions"]),
            }
        )
    snap.derived["coverage"] = out
    return out


def prefecture_coverage() -> list[dict]:
    snap = snapshot()
    if "pref_coverage" in snap.derived:
        return snap.derived["pref_coverage"]
    coverage = commune_coverage()
    by_pref = _group(coverage, "prefecture_pcode")
    out = []
    for p in snap.tables["prefectures"]:
        cs = by_pref.get(p["pcode"], [])
        out.append(
            {
                "pcode": p["pcode"],
                "name": p["name"],
                "admin_region": p["admin_region"],
                "natural_region": p.get("natural_region"),
                "in_project": bool(p.get("in_project")),
                "expected_communes": p.get("expected_communes"),
                "n_communes": len(cs),
                "n_with_report": sum(1 for c in cs if c["status"] == "report"),
                "n_pdl_only": sum(1 for c in cs if c["status"] == "pdl_only"),
                "n_without_assessment": sum(1 for c in cs if c["status"] == "none"),
                "n_without_polygon": sum(1 for c in cs if not c["adm3_pcode"]),
                "n_fndl": sum(c["n_fndl"] for c in cs),
                "n_bp2024": sum(c["n_bp2024"] for c in cs),
                "population_2024": p.get("population_2024"),
                "area_km2": p.get("area_km2"),
            }
        )
    snap.derived["pref_coverage"] = out
    return out


def summary() -> dict:
    coverage = commune_coverage()
    t = snapshot().tables
    in_project = [p for p in t["prefectures"] if p.get("in_project")]
    return {
        "n_communes": len(coverage),
        "n_with_report": sum(1 for c in coverage if c["status"] == "report"),
        "n_pdl_only": sum(1 for c in coverage if c["status"] == "pdl_only"),
        "n_none": sum(1 for c in coverage if c["status"] == "none"),
        "n_without_polygon": sum(1 for c in coverage if not c["adm3_pcode"]),
        "n_prefectures": len(in_project),
        "n_reports": sum(1 for a in t["assessments"] if a["document_type"] == "climate_report"),
        "n_fndl": sum(c["n_fndl"] for c in coverage),
        "n_bp2024": sum(c["n_bp2024"] for c in coverage),
        "population_2024": sum(p.get("population_2024") or 0 for p in in_project),
        "all_nine_tools": sum(1 for c in coverage if c["n_tools"] == 9),
    }


def median_low(values: list[float]) -> float:
    """The JS helper `med`: element at floor(n / 2) of the sorted list, 0 when empty."""
    if not values:
        return 0
    v = sorted(values)
    return v[len(v) // 2]
