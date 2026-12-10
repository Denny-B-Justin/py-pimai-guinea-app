"""Excel workbook of the filtered commune rows (port of src/lib/excel.ts, built with openpyxl on the server)."""

from __future__ import annotations

import io
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from utils.i18n import get_dictionary, tpl

MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def _long_date(d: date, locale: str) -> str:
    if locale == "fr":
        return f"{d.day} {MONTHS_FR[d.month - 1]} {d.year}"
    return d.strftime("%B ") + f"{d.day}, {d.year}"


def natural_region(admin_region: str) -> str:
    k = admin_region.lower()
    if k.startswith("bok") or k.startswith("kind"):
        return "Basse-Guinée"
    if k.startswith("lab") or k.startswith("mam"):
        return "Moyenne-Guinée"
    if k.startswith("far") or k.startswith("kan"):
        return "Haute-Guinée"
    if "z" in k:
        return "Guinée Forestière"
    return ""


def communes_workbook(rows: list[dict], locale: str, regions: dict[str, str]) -> tuple[bytes, str]:
    d = get_dictionary(locale)
    t, status_short = d["communes"], d["statusShort"]
    x = t["excel"]
    yn = lambda b: t["yes"] if b else t["no"]  # noqa: E731

    columns = [
        (t["cols"]["code2025"], "code_2025", 12),
        (x["cols"]["code_2025_corrected"], "code_2025_corrected_label", 12),
        (x["cols"]["code_2025_prev"], "code_2025_prev", 14),
        (x["cols"]["prefecture_code_2025"], "prefecture_code_2025", 12),
        (x["cols"]["region_code_2025"], "region_code_2025", 10),
        (t["cols"]["code"], "code", 16),
        (t["cols"]["commune"], "name", 24),
        (t["cols"]["type"], "type", 6),
        (t["cols"]["prefecture"], "prefecture", 14),
        (x["cols"]["admin_region"], "admin_region", 14),
        (x["cols"]["natural_region"], "natural_region", 18),
        (x["cols"]["prefecture_pcode"], "prefecture_pcode", 12),
        (x["cols"]["adm3_pcode"], "adm3_pcode", 14),
        (t["cols"]["fieldAssessment"], "assessment_available_label", 16),
        (t["cols"]["investmentData"], "investment_available_label", 18),
        (x["cols"]["status"], "status_label", 16),
        (t["cols"]["tools"], "n_tools", 8),
        (x["cols"]["documentation_index"], "documentation_index", 14),
        (x["cols"]["n_events"], "n_events", 10),
        (x["cols"]["n_questions"], "n_questions", 10),
        (t["cols"]["provider"], "provider", 20),
        (x["cols"]["n_fndl_2019"], "n_fndl_2019", 10),
        (x["cols"]["n_fndl_2021"], "n_fndl_2021", 10),
        (x["cols"]["n_fndl_2023"], "n_fndl_2023", 10),
        (x["cols"]["n_fndl"], "n_fndl", 10),
        (t["cols"]["bp"], "n_bp2024", 10),
        (t["cols"]["pop"], "prefecture_population_2024", 16),
        (x["cols"]["area"], "area_km2", 14),
    ]

    wb = Workbook()
    ws = wb.active
    ws.title = x["sheet"]
    ws.freeze_panes = "A2"
    ws.append([c[0] for c in columns])
    for r in rows:
        admin = regions.get(r["prefecture"], "")
        rec = {
            **r,
            "code_2025_corrected_label": t["yes"] if r["code_2025_corrected"] else "",
            "admin_region": admin,
            "natural_region": natural_region(admin),
            "assessment_available_label": yn(r["assessment_available"]),
            "investment_available_label": yn(r["investment_available"]),
            "status_label": status_short[r["status"]],
            "n_tools": r["n_tools"] if r["status"] == "report" else None,
            "area_km2": round(r["area_km2"]) if r["area_km2"] else None,
            "documentation_index": round(r["documentation_index"]) if r["documentation_index"] is not None else None,
            "n_questions": r["n_questions"] if r["documentation_index"] is not None else None,
        }
        ws.append([rec.get(c[1]) for c in columns])

    header_font = Font(bold=True, color="FFFFFFFF")
    header_fill = PatternFill("solid", fgColor="FF1F4E78")
    for i, (_, key, width) in enumerate(columns, 1):
        letter = get_column_letter(i)
        ws.column_dimensions[letter].width = width
        cell = ws.cell(row=1, column=i)
        cell.font, cell.fill = header_font, header_fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        if key in ("prefecture_population_2024", "area_km2"):
            for row in range(2, len(rows) + 2):
                ws.cell(row=row, column=i).number_format = "#,##0"
    ws.row_dimensions[1].height = 30
    ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}1"

    notes = wb.create_sheet(x["notesSheet"])
    notes.column_dimensions["A"].width = 120
    lines = [
        x["title"],
        tpl(x["generated"], {"date": _long_date(date.today(), locale), "n": len(rows)}),
        "",
        x["fieldDef"],
        x["investDef"],
        x["codeDef"],
        x["evidenceDef"],
        "",
        x["sources"],
    ]
    for i, line in enumerate(lines, 1):
        cell = notes.cell(row=i, column=1, value=line)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    notes.cell(row=1, column=1).font = Font(bold=True, size=13)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), f"guinea-communes-{locale}-{date.today().isoformat()}.xlsx"
