"""Build the folder to upload to the Unity Catalog volume, and the SQL that creates and loads the tables.

    python migration/build_uc_package.py --out ../pimai_guinea_files

Writes
  <out>/uc_table_exports/parquet/pimai_gn_<table>.parquet   typed files loaded by 02_load_tables_from_volume.sql
  <out>/uc_table_exports/csv/pimai_gn_<table>.csv           the same rows, for reading in Excel
  <out>/reference_data/geojson/*.geojson                     boundary layers
  <out>/reference_data/excel/*.xlsx                          data dictionary and evidence workbook
  <out>/manifests/table_manifest.csv                         row counts per table
  <out>/manifests/document_manifest.csv                      every assessment document expected under assessment_documents/
  <out>/assessment_documents/                                filled by download_assessment_documents.py
  migration/00_setup_volume_and_grants.sql, 01_create_tables.sql, 02_load_tables_from_volume.sql, 03_create_views.sql

Needs pyarrow (pip install pyarrow); it is not a runtime dependency of the app.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(HERE))
from uc_schema import CATALOG, PREFIX, SCHEMA, TABLES, fqn  # noqa: E402

VOLUME = "pimai_guinea_files"
VOLUME_ROOT = f"/Volumes/{CATALOG}/{SCHEMA}/{VOLUME}"
ARROW = {"STRING": pa.string(), "BIGINT": pa.int64(), "DOUBLE": pa.float64(), "BOOLEAN": pa.bool_()}


def sql_str(s: str) -> str:
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def load(table: str) -> list[dict]:
    with open(APP / "data" / "local" / f"{table}.json", encoding="utf-8") as fh:
        return json.load(fh)


def cast(value, typ: str):
    if value is None:
        return None
    if typ == "DOUBLE":
        return float(value)
    if typ == "BIGINT":
        return int(value)
    if typ == "BOOLEAN":
        return bool(value)
    return str(value)


def export_tables(out: Path) -> list[tuple[str, int]]:
    pq_dir, csv_dir = out / "uc_table_exports" / "parquet", out / "uc_table_exports" / "csv"
    pq_dir.mkdir(parents=True, exist_ok=True)
    csv_dir.mkdir(parents=True, exist_ok=True)
    counts = []
    for table, (_, _, cols) in TABLES.items():
        rows = load(table)
        extra = {k for r in rows for k in r} - {c[0] for c in cols}
        if extra:
            raise SystemExit(f"{table}: columns not in uc_schema.py: {sorted(extra)}")
        data = {}
        for name, typ, nullable, _ in cols:
            values = [cast(r.get(name), typ) for r in rows]
            if not nullable and any(v is None for v in values):
                raise SystemExit(f"{table}.{name} is declared NOT NULL but has nulls")
            data[name] = values
        schema = pa.schema([pa.field(n, ARROW[t], nullable=nl) for n, t, nl, _ in cols])
        pq.write_table(pa.table(data, schema=schema), pq_dir / f"{PREFIX}{table}.parquet", compression="snappy")
        with open(csv_dir / f"{PREFIX}{table}.csv", "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow([c[0] for c in cols])
            for i in range(len(rows)):
                w.writerow(["" if data[c[0]][i] is None else str(data[c[0]][i]).lower() if c[1] == "BOOLEAN" else data[c[0]][i] for c in cols])
        counts.append((f"{PREFIX}{table}", len(rows)))
    with open(out / "manifests" / "table_manifest.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["uc_table", "rows", "parquet_file", "csv_file"])
        for name, n in counts:
            w.writerow([f"{CATALOG}.{SCHEMA}.{name}", n, f"uc_table_exports/parquet/{name}.parquet", f"uc_table_exports/csv/{name}.csv"])
    return counts


def document_manifest(out: Path) -> tuple[int, int]:
    """One line per object expected under assessment_documents/ (originals and PDF copies)."""
    assessments = load("assessments")
    communes = {c["code"]: c for c in load("communes")}
    lines, seen = [], set()
    for a in sorted(assessments, key=lambda x: x["id"]):
        c = communes.get(a.get("commune_code") or "", {})
        for kind, key in (("original", a.get("storage_path")), ("pdf_copy", a.get("storage_pdf_path"))):
            if not key:
                continue
            if key in seen:  # a PDF original is also its own viewing copy
                lines[-1]["role"] = "original+pdf_copy"
                continue
            seen.add(key)
            lines.append(
                {
                    "assessment_id": a["id"],
                    "commune_code": a.get("commune_code") or "",
                    "commune": c.get("name", ""),
                    "prefecture": c.get("prefecture", ""),
                    "admin_region": c.get("admin_region", ""),
                    "natural_region": c.get("natural_region", ""),
                    "document_type": a["document_type"],
                    "format": a["format"] if kind == "original" else "pdf",
                    "role": kind,
                    "original_file_name": a["file_name"],
                    "storage_key": key,
                    "local_path": f"assessment_documents/{key}",
                    "volume_path": f"{VOLUME_ROOT}/assessment_documents/{key}",
                    "expected_bytes": a.get("size_bytes") if kind == "original" else "",
                }
            )
    with open(out / "manifests" / "document_manifest.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(lines[0]))
        w.writeheader()
        w.writerows(lines)
    return len(lines), sum(1 for a in assessments if a.get("storage_path") or a.get("storage_pdf_path"))


def copy_reference(out: Path) -> None:
    geo, xl = out / "reference_data" / "geojson", out / "reference_data" / "excel"
    geo.mkdir(parents=True, exist_ok=True)
    xl.mkdir(parents=True, exist_ok=True)
    for name in ("communes.geojson", "prefectures.geojson", "guinea_boundary.geojson"):
        shutil.copy2(APP / name, geo / name)
    for f in (APP / "data" / "downloads").glob("*.xlsx"):
        shutil.copy2(f, xl / f.name)


def write_sql() -> None:
    setup = f"""-- 00 Volume and permissions for the Guinea Climate Coverage app.
-- Run once in a Databricks SQL editor or notebook as a user who owns schema {CATALOG}.{SCHEMA}.
-- Replace <app-service-principal> with the application (client) ID of the service principal the app uses.

CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.{VOLUME}
  COMMENT 'Guinea Climate Coverage: assessment documents, table exports and reference data';

GRANT USE CATALOG ON CATALOG {CATALOG} TO `<app-service-principal>`;
GRANT USE SCHEMA ON SCHEMA {CATALOG}.{SCHEMA} TO `<app-service-principal>`;
GRANT READ VOLUME ON VOLUME {CATALOG}.{SCHEMA}.{VOLUME} TO `<app-service-principal>`;
-- After 01_create_tables.sql (SELECT on each table, or on the whole schema):
-- GRANT SELECT ON SCHEMA {CATALOG}.{SCHEMA} TO `<app-service-principal>`;
-- The service principal also needs CAN USE on the SQL warehouse set in DATABRICKS_HTTP_PATH.
"""
    ddl = [f"-- 01 Tables of the Guinea Climate Coverage app in {CATALOG}.{SCHEMA} (Delta). Generated by build_uc_package.py.\n"]
    load_sql = [
        f"-- 02 Load (or reload) every table from the Parquet files uploaded to {VOLUME_ROOT}/uc_table_exports/parquet/.",
        "-- INSERT OVERWRITE replaces the rows, so the script can be run again after a new export.\n",
    ]
    for table, (comment, pk, cols) in TABLES.items():
        lines = [f"  {n} {t}{'' if nl else ' NOT NULL'} COMMENT {sql_str(c)}" for n, t, nl, c in cols]
        if pk:
            lines.append(f"  CONSTRAINT {PREFIX}{table}_pk PRIMARY KEY ({', '.join(pk)})")
        ddl.append(f"CREATE TABLE IF NOT EXISTS {fqn(table)} (\n" + ",\n".join(lines) + f"\n)\nUSING DELTA\nCOMMENT {sql_str(comment)};\n")
        col_list = ", ".join(c[0] for c in cols)
        load_sql.append(
            f"INSERT OVERWRITE TABLE {fqn(table)}\nSELECT {col_list}\nFROM read_files('{VOLUME_ROOT}/uc_table_exports/parquet/{PREFIX}{table}.parquet', format => 'parquet');\n"
        )
    load_sql.append("-- Check the row counts against manifests/table_manifest.csv:")
    load_sql.append("\nUNION ALL\n".join(f"SELECT '{PREFIX}{t}' AS uc_table, COUNT(*) AS n FROM {fqn(t)}" for t in TABLES) + ";\n")

    v = lambda t: fqn(t)  # noqa: E731
    views = f"""-- 03 Coverage views (same logic as utils/coverage.py in the app).

CREATE OR REPLACE VIEW {CATALOG}.{SCHEMA}.{PREFIX}v_commune_coverage
COMMENT 'One row per commune: assessment status, investments, prefecture population and evidence measures'
AS
WITH primary_file AS (
  SELECT commune_code, n_tools, provider
  FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY commune_code ORDER BY id) AS rn FROM {v('assessments')} WHERE is_primary AND commune_code IS NOT NULL)
  WHERE rn = 1
),
inv AS (
  SELECT commune_code,
         COUNT(*) AS n_investments,
         COUNT_IF(source = 'FNDL') AS n_fndl,
         COUNT_IF(source = 'FNDL' AND year_pai = '2019') AS n_fndl_2019,
         COUNT_IF(source = 'FNDL' AND year_pai = '2021') AS n_fndl_2021,
         COUNT_IF(source = 'FNDL' AND year_pai = '2023') AS n_fndl_2023
  FROM {v('investments')} WHERE commune_code IS NOT NULL GROUP BY commune_code
),
q AS (SELECT commune_code, COUNT(*) AS n_questions FROM {v('second_round_questions')} GROUP BY commune_code)
SELECT
  c.code, c.code_2025, COALESCE(c.code_2025_duplicate, FALSE) AS code_2025_duplicate, c.code_2025_prev,
  COALESCE(c.code_2025_corrected, FALSE) AS code_2025_corrected, c.prefecture_code_2025, c.region_code_2025,
  c.name, c.type, c.prefecture, c.prefecture_pcode, c.adm3_pcode,
  CASE WHEN c.has_report THEN 'report' WHEN c.has_pdl THEN 'pdl_only' ELSE 'none' END AS status,
  (c.has_report OR c.has_pdl) AS assessment_available,
  COALESCE(inv.n_investments, 0) > 0 AS investment_available,
  pf.n_tools, pf.provider,
  COALESCE(inv.n_fndl, 0) AS n_fndl, COALESCE(inv.n_fndl_2019, 0) AS n_fndl_2019,
  COALESCE(inv.n_fndl_2021, 0) AS n_fndl_2021, COALESCE(inv.n_fndl_2023, 0) AS n_fndl_2023,
  COALESCE(inv.n_investments, 0) - COALESCE(inv.n_fndl, 0) AS n_bp2024,
  p.population_2024 AS prefecture_population_2024,
  c.area_km2, e.documentation_index, e.n_events, COALESCE(q.n_questions, 0) AS n_questions
FROM {v('communes')} c
LEFT JOIN primary_file pf ON pf.commune_code = c.code
LEFT JOIN inv ON inv.commune_code = c.code
LEFT JOIN {v('prefectures')} p ON p.pcode = c.prefecture_pcode
LEFT JOIN {v('assessment_evidence')} e ON e.commune_code = c.code
LEFT JOIN q ON q.commune_code = c.code;

CREATE OR REPLACE VIEW {CATALOG}.{SCHEMA}.{PREFIX}v_prefecture_coverage
COMMENT 'One row per prefecture: communes by assessment status and investments'
AS
SELECT
  p.pcode, p.name, p.admin_region, p.natural_region, p.in_project, p.expected_communes,
  COUNT(cc.code) AS n_communes,
  COALESCE(COUNT_IF(cc.status = 'report'), 0) AS n_with_report,
  COALESCE(COUNT_IF(cc.status = 'pdl_only'), 0) AS n_pdl_only,
  COALESCE(COUNT_IF(cc.status = 'none'), 0) AS n_without_assessment,
  COALESCE(COUNT_IF(cc.code IS NOT NULL AND cc.adm3_pcode IS NULL), 0) AS n_without_polygon,
  COALESCE(SUM(cc.n_fndl), 0) AS n_fndl,
  COALESCE(SUM(cc.n_bp2024), 0) AS n_bp2024,
  p.population_2024, p.area_km2
FROM {v('prefectures')} p
LEFT JOIN {CATALOG}.{SCHEMA}.{PREFIX}v_commune_coverage cc ON cc.prefecture_pcode = p.pcode
GROUP BY p.pcode, p.name, p.admin_region, p.natural_region, p.in_project, p.expected_communes, p.population_2024, p.area_km2;
"""
    (HERE / "00_setup_volume_and_grants.sql").write_text(setup, encoding="utf-8")
    (HERE / "01_create_tables.sql").write_text("\n".join(ddl), encoding="utf-8")
    (HERE / "02_load_tables_from_volume.sql").write_text("\n".join(load_sql), encoding="utf-8")
    (HERE / "03_create_views.sql").write_text(views, encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(APP.parent / VOLUME), help="folder to build (default: ../pimai_guinea_files)")
    out = Path(ap.parse_args().out).resolve()
    (out / "manifests").mkdir(parents=True, exist_ok=True)
    (out / "assessment_documents").mkdir(parents=True, exist_ok=True)
    counts = export_tables(out)
    n_docs, n_assess = document_manifest(out)
    copy_reference(out)
    write_sql()
    for name, n in counts:
        print(f"{name:40s} {n:6d} rows")
    print(f"{n_docs} document objects expected for {n_assess} assessment files -> {out / 'manifests' / 'document_manifest.csv'}")


if __name__ == "__main__":
    main()
