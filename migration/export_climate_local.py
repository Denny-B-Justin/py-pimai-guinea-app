"""Refresh the bundled copy of the climate tables (data/local/climate) from Unity Catalog.

The Climate Risk tab reads prd_mega.sgpbpi163.ldt_clim_<key>_guinea directly when the Databricks variables are set;
this copy is the fallback for DATA_SOURCE=local and for runs without credentials. Tables that do not exist yet are
skipped, and a stale file of a table that disappeared is removed.

    python migration/export_climate_local.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import constants as C  # noqa: E402
from utils.climate import all_params, load_unity_catalog  # noqa: E402


def main() -> None:
    if not C.databricks_configured():
        sys.exit("Set the DATABRICKS_* variables (see .env.sample) before exporting.")
    tables, lookup = load_unity_catalog()
    out = C.LOCAL_CLIMATE_DIR
    out.mkdir(parents=True, exist_ok=True)
    for key in all_params():
        path = out / f"{key}.json"
        if key in tables:
            path.write_text(json.dumps(tables[key], ensure_ascii=False, indent=0), encoding="utf-8")
        elif path.exists():
            path.unlink()
    (out / "lookup.json").write_text(json.dumps(lookup, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(tables)} climate tables and {len(lookup)} lookup rows written to {out}")
    print("Not produced yet:", ", ".join(k for k in all_params() if k not in tables) or "none")


if __name__ == "__main__":
    main()
