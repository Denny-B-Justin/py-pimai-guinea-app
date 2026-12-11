"""Climate Risk tab: the Local Development Tool climate tables, joined to the commune register.

Each parameter has one table `ldt_clim_<key>_guinea` with one row per commune (NAM_1 + NAM_2) and one column per
year, scenario or period. `ldt_boundaries_admin2_guinea_lookup` gives each NAM_1 + NAM_2 its 2025 commune code,
which is `code_2025` in the register, so every climate row lands on a commune of this app (and on its polygon).

The values are display only: they are shown as they come from the source and never combined into a score.
NULL stays "no data" (never 0). A table that does not exist yet is "pending"; one whose values are all NULL is
"no data for Guinea". Both appear automatically once the pipeline writes the table.
"""

from __future__ import annotations

import bisect
import copy
import json
import logging
import math
import threading
import time
from dataclasses import dataclass, field
from functools import lru_cache

from utils import constants as C
from utils.data_access import _clean, _credentials_provider, table
from utils.i18n import get_dictionary, number

log = logging.getLogger(__name__)

YEARS = [f"y{y}" for y in range(2020, 2026)]
VARIANTS = {
    "years": YEARS + ["mean_2020_2025"],
    "years_with_normal": YEARS + ["mean_2020_2025", "normal_1991_2020"],
    "cdri": ["existing", "ssp1_lower", "ssp5_upper"],
    "aqueduct_baseline": ["baseline"],
    "aqueduct_future": ["baseline"] + [f"{s}_{y}" for y in (2030, 2050, 2080) for s in ("opt", "bau", "pes")],
    "cckp": [f"{s}_{p}" for p in ("2040_2059", "2080_2099") for s in ("ssp126", "ssp245", "ssp585")],
}
CCKP_SCENARIOS = ["ssp126", "ssp245", "ssp585"]
CCKP_PERIODS = ["2040_2059", "2080_2099"]
AQ_SCENARIOS = ["opt", "bau", "pes"]
AQ_PERIODS = ["baseline", "2030", "2050", "2080"]
KEY_COLUMNS = ("NAM_1", "NAM_2")


# ------------------------------------------------------------------------------------------------- catalog


@lru_cache(maxsize=None)
def catalog() -> dict:
    """data/content/climate_catalog.json with every parameter's template merged in."""
    with open(C.CONTENT_DIR / "climate_catalog.json", encoding="utf-8") as fh:
        cat = json.load(fh)
    resolved = {}
    for key, p in cat["parameters"].items():
        merged = copy.deepcopy(cat["templates"].get(p.get("template"), {}))
        merged.update(p)
        merged["key"] = key
        # Template texts may refer to the parameter's own name, e.g. ThinkHazard! questions and captions.
        for k in ("question", "read", "caption", "caveat"):
            if isinstance(merged.get(k), dict):
                merged[k] = {lg: s.replace("{name}", merged["name"][lg].lower() if lg == "fr" else merged["name"][lg]) for lg, s in merged[k].items()}
        resolved[key] = merged
    cat["resolved"] = resolved
    return cat


def param(key: str) -> dict:
    return catalog()["resolved"][key]


def all_params() -> list[str]:
    return list(catalog()["resolved"])


def text(p: dict, field_name: str, locale: str) -> str:
    v = p.get(field_name)
    if isinstance(v, dict):
        return v.get(locale) or v.get("en") or ""
    return v or ""


def short_name(key: str, locale: str) -> str:
    p = param(key)
    return text(p, "short", locale) or text(p, "name", locale)


def table_name(key: str) -> str:
    return C.UC_CLIMATE_TABLE.format(key=key)


# ------------------------------------------------------------------------------------------------- loading


@dataclass
class ClimateSnapshot:
    tables: dict[str, list[dict]]          # only the tables that exist
    lookup: list[dict]
    source: str
    loaded_at: float = field(default_factory=time.time)
    derived: dict = field(default_factory=dict)


_lock = threading.Lock()
_snapshot: ClimateSnapshot | None = None


def _row(cols, values) -> dict:
    out = {}
    for k, v in zip(cols, values):
        v = _clean(v)
        out[k] = None if isinstance(v, float) and math.isnan(v) else v
    return out


def load_unity_catalog() -> tuple[dict[str, list[dict]], list[dict]]:
    """Every catalog table that exists in the schema, plus the NAM_1/NAM_2 -> commune code lookup."""
    from databricks import sql

    tables: dict[str, list[dict]] = {}
    with sql.connect(
        server_hostname=C.DATABRICKS_SERVER_HOSTNAME,
        http_path=C.DATABRICKS_HTTP_PATH,
        credentials_provider=_credentials_provider,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute(f"SHOW TABLES IN {C.UC_SCHEMA_FQN} LIKE 'ldt_clim_*'")
            existing = {r[1] for r in cur.fetchall()}
            for key in all_params():
                name = table_name(key)
                if name.rsplit(".", 1)[1] not in existing:
                    continue
                cur.execute(f"SELECT * FROM {name}")
                cols = [d[0] for d in cur.description]
                tables[key] = [_row(cols, r) for r in cur.fetchall()]
            cur.execute(f"SELECT NAM_1, NAM_2, commune_code FROM {C.UC_CLIMATE_LOOKUP}")
            lookup = [_row(["NAM_1", "NAM_2", "commune_code"], r) for r in cur.fetchall()]
    log.info("Loaded %d climate tables from Unity Catalog %s", len(tables), C.UC_SCHEMA_FQN)
    return tables, lookup


def _load_local() -> tuple[dict[str, list[dict]], list[dict]]:
    tables = {}
    for key in all_params():
        path = C.LOCAL_CLIMATE_DIR / f"{key}.json"
        if path.exists():
            with open(path, encoding="utf-8") as fh:
                tables[key] = json.load(fh)
    path = C.LOCAL_CLIMATE_DIR / "lookup.json"
    lookup = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    return tables, lookup


def _load() -> ClimateSnapshot:
    mode = C.DATA_SOURCE
    if mode == "uc" or (mode == "auto" and C.databricks_configured()):
        try:
            return ClimateSnapshot(*load_unity_catalog(), f"Databricks Unity Catalog ({C.UC_SCHEMA_FQN})")
        except Exception:  # noqa: BLE001 - fall back to the bundled export in auto mode only
            if mode == "uc":
                raise
            log.exception("Climate tables unavailable in Unity Catalog, using the bundled JSON export")
    return ClimateSnapshot(*_load_local(), "bundled JSON")


def snapshot() -> ClimateSnapshot:
    """Climate tables, re-read when older than CACHE_TTL_SECONDS (same rule as the other tables)."""
    global _snapshot
    snap = _snapshot
    if snap is not None and time.time() - snap.loaded_at < C.CACHE_TTL_SECONDS:
        return snap
    with _lock:
        if _snapshot is None or time.time() - _snapshot.loaded_at >= C.CACHE_TTL_SECONDS:
            try:
                _snapshot = _load()
            except Exception:
                if _snapshot is None:
                    raise
                log.exception("Climate refresh failed, keeping the previous snapshot")
                _snapshot.loaded_at = time.time()
        return _snapshot


# ------------------------------------------------------------------------------------------------- joined values


def _quantile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * q
    lo = math.floor(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def state() -> dict:
    """Values by parameter and commune code, status, columns and colour scales; memoised per snapshot."""
    snap = snapshot()
    if "state" in snap.derived:
        return snap.derived["state"]
    communes = table("communes")
    by_code = {c["code"]: c for c in communes}
    by_2025 = {c["code_2025"]: c["code"] for c in communes if c.get("code_2025")}
    key_to_code = {(r["NAM_1"], r["NAM_2"]): by_2025.get(r["commune_code"]) for r in snap.lookup}

    values: dict[str, dict[str, dict]] = {}
    columns: dict[str, list[str]] = {}
    status: dict[str, str] = {}
    unmatched: dict[str, int] = {}
    for key in all_params():
        rows = snap.tables.get(key)
        if rows is None:
            status[key] = "pending"
            continue
        kind_cols = VARIANTS.get(param(key)["kind"])
        present = [c for c in (rows[0].keys() if rows else []) if c not in KEY_COLUMNS]
        cols = [c for c in kind_cols if c in present] if kind_cols else present
        vals, missed = {}, 0
        for r in rows:
            code = key_to_code.get((r.get("NAM_1"), r.get("NAM_2")))
            if code is None:
                missed += 1
                continue
            vals[code] = {c: (float(r[c]) if r.get(c) is not None else None) for c in cols}
        values[key], columns[key], unmatched[key] = vals, cols, missed
        has_value = any(v is not None for row in vals.values() for v in row.values())
        status[key] = "available" if has_value else "no_data"

    st = {
        "by_code": by_code,
        "values": values,
        "columns": columns,
        "status": status,
        "unmatched": unmatched,
        "scales": {k: _scale(k, values[k], columns[k]) for k in values if status[k] == "available"},
    }
    snap.derived["state"] = st
    return st


def status(key: str) -> str:
    return state()["status"][key]


def available(key: str) -> bool:
    return status(key) == "available"


def columns(key: str) -> list[str]:
    return state()["columns"].get(key, [])


def column_values(key: str, col: str, codes: set[str] | None = None) -> dict[str, float]:
    """Non-null values of one column, by commune code (optionally restricted to some communes)."""
    out = {}
    for code, row in state()["values"].get(key, {}).items():
        v = row.get(col)
        if v is not None and (codes is None or code in codes):
            out[code] = v
    return out


def value(key: str, code: str | None, col: str):
    if not code:
        return None
    return (state()["values"].get(key, {}).get(code) or {}).get(col)


def summary_stats(vals: list[float]) -> dict | None:
    if not vals:
        return None
    s = sorted(vals)
    return {"n": len(s), "min": s[0], "max": s[-1], "median": _quantile(s, 0.5), "p10": _quantile(s, 0.1), "p90": _quantile(s, 0.9), "mean": sum(s) / len(s)}


def rank(key: str, col: str, code: str) -> tuple[int, int] | None:
    """Rank of the commune, 1 = highest value, ties share the best rank."""
    vals = column_values(key, col)
    if code not in vals:
        return None
    v = vals[code]
    return 1 + sum(1 for x in vals.values() if x > v), len(vals)


def default_column(key: str) -> str | None:
    """Column shown first: latest year with data, the middle CMIP6 scenario, BAU 2050, the present climate."""
    cols = columns(key)
    if not cols:
        return None
    kind = param(key)["kind"]
    if kind in ("years", "years_with_normal"):
        for c in reversed([c for c in cols if c in YEARS]):
            if column_values(key, c):
                return c
    preferred = {"cckp": "ssp245_2040_2059", "aqueduct_future": "bau_2050", "cdri": "existing"}.get(kind)
    return preferred if preferred in cols else cols[0]


def profile_column(key: str) -> str | None:
    """Column used in the commune profile: like default_column, but the observed baseline for Aqueduct."""
    if param(key)["kind"] == "aqueduct_future" and "baseline" in columns(key):
        return "baseline"
    return default_column(key)


# ------------------------------------------------------------------------------------------------- labels


def column_label(col: str, locale: str, short: bool = False) -> str:
    v = get_dictionary(locale)["climate"]["variants"]
    if col.startswith("y") and col[1:].isdigit():
        return col[1:]
    if col in v:
        return v[col]
    if col.startswith(("obs_", "freq_")):
        a, b = col.split("_")[1:3]
        return f"{a}-{b}"
    for s in CCKP_SCENARIOS:
        if col.startswith(s + "_"):
            period = col[len(s) + 1:].replace("_", "-")
            return f"{period} · {v[s + '_short'] if short else v[s]}"
    for s in AQ_SCENARIOS:
        if col.startswith(s + "_"):
            return f"{col[len(s) + 1:]} · {v[s + '_short'] if short else v[s]}"
    return col


def fixed(n, decimals: int, locale: str) -> str:
    """Number with a fixed count of decimals in the locale's format ("26.4" / "26,4")."""
    if n is None:
        return "–"
    s = f"{abs(n):,.{decimals}f}"
    if locale == "fr":
        s = s.replace(",", " ").replace(".", ",")
    return ("-" if n < 0 and round(n, decimals) != 0 else "") + s


def fmt_value(key: str, n, locale: str) -> str:
    return fixed(n, int(param(key).get("decimals", 2)), locale)


# ------------------------------------------------------------------------------------------------- colour scales


def _nice_breaks(lo: float, hi: float, nbins: int) -> list[float]:
    """Round class breaks covering [lo, hi] (like matplotlib's MaxNLocator with steps 1, 2, 2.5, 5, 10)."""
    if hi <= lo:
        hi = lo + (abs(lo) * 0.1 or 1)
    raw = (hi - lo) / nbins
    mag = 10 ** math.floor(math.log10(raw))
    for s in (1, 2, 2.5, 5, 10, 20):
        step = s * mag
        start = math.floor(lo / step + 1e-9) * step
        end = math.ceil(hi / step - 1e-9) * step
        if (end - start) / step <= nbins + 1e-9:
            break
    n = max(1, round((end - start) / step))
    return [round(start + i * step, 10) for i in range(n + 1)]


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _interp(palette: list[str], t: float) -> str:
    t = min(1.0, max(0.0, t))
    pos = t * (len(palette) - 1)
    i = min(int(pos), len(palette) - 2)
    a, b = _hex_to_rgb(palette[i]), _hex_to_rgb(palette[i + 1])
    f = pos - i
    return "#%02x%02x%02x" % tuple(round(a[k] + (b[k] - a[k]) * f) for k in range(3))


def _scale(key: str, vals: dict[str, dict], cols: list[str]) -> dict:
    """One colour scale per parameter, shared by every year, scenario and period so they stay comparable."""
    p, cat = param(key), catalog()
    spec = p["scale"]
    if spec["type"] in ("classes", "levels"):
        cls = cat["classes"][spec["classes"]]
        return {"type": spec["type"], "colors": cls["colors"], "breaks": cls.get("breaks"), "values": cls.get("values"), "labels": cls["labels"]}
    allv = sorted(v for row in vals.values() for v in row.values() if v is not None)
    palette = cat["palettes"][spec["palette"]]
    if spec["type"] == "fixed":
        breaks = list(spec["breaks"])
        if spec.get("extend_high"):
            breaks.append(max(allv[-1], breaks[-1]) if allv else breaks[-1])
    elif spec["type"] == "diverging":
        reach = _quantile(sorted(abs(v) for v in allv), 0.98) or 1
        half = _nice_breaks(0, reach, 4)
        breaks = sorted({-b for b in half} | set(half))
    else:
        lo = 0 if spec.get("zero") else _quantile(allv, 0.02)
        breaks = _nice_breaks(lo, _quantile(allv, 0.98), 7)
    n = len(breaks) - 1
    if spec["type"] == "diverging":
        end = breaks[-1] or 1
        colors = [_interp(palette, 0.5 + 0.5 * ((breaks[i] + breaks[i + 1]) / 2) / end) for i in range(n)]
    else:
        colors = [_interp(palette, i / max(n - 1, 1)) for i in range(n)]
    return {
        "type": spec["type"],
        "breaks": breaks,
        "colors": colors,
        "extend_low": bool(allv) and allv[0] < breaks[0],
        "extend_high": bool(allv) and (allv[-1] > breaks[-1] or bool(spec.get("extend_high"))),
    }


def scale(key: str) -> dict | None:
    return state()["scales"].get(key)


def class_index(key: str, v) -> int | None:
    sc = scale(key)
    if v is None or sc is None:
        return None
    if sc["type"] == "levels":
        iv = int(round(v))
        return sc["values"].index(iv) if iv in sc["values"] else None
    if sc["type"] == "classes":  # Aqueduct: [lower, upper), 5 belongs to the last class; negative = no score
        return None if v < 0 else min(int(v), len(sc["colors"]) - 1)
    b = sc["breaks"]
    return min(max(bisect.bisect_right(b, v) - 1, 0), len(b) - 2)


def color(key: str, v) -> str:
    i = class_index(key, v)
    return C.CLIMATE_NO_DATA if i is None else scale(key)["colors"][i]


def class_labels(key: str, locale: str) -> list[str]:
    sc = scale(key)
    if sc is None:
        return []
    if sc["type"] in ("classes", "levels"):
        return sc["labels"].get(locale) or sc["labels"]["en"]
    b, n = sc["breaks"], len(sc["breaks"]) - 1
    f = lambda x: number(x, locale)  # noqa: E731
    out = []
    for i in range(n):
        if i == 0 and sc["extend_low"]:
            out.append(f"< {f(b[1])}")
        elif i == n - 1 and sc["extend_high"]:
            out.append(f"≥ {f(b[i])}")
        else:
            out.append(f"{f(b[i])} – {f(b[i + 1])}")
    return out


# ------------------------------------------------------------------------------------------------- export


def csv_rows(key: str, locale: str) -> tuple[list[str], list[list]]:
    """Header and rows of one parameter for the CSV download (register names plus the source keys)."""
    st, p = state(), param(key)
    t = get_dictionary(locale)["climate"]["csv"]
    unit = text(p, "unit", locale)
    cols = columns(key)
    header = [t["code"], t["code2025"], t["commune"], t["prefecture"], t["region"]] + [f"{column_label(c, locale)} ({unit})" for c in cols]
    rows = []
    for code, vals in sorted(st["values"].get(key, {}).items(), key=lambda kv: (st["by_code"][kv[0]]["admin_region"], st["by_code"][kv[0]]["prefecture"], st["by_code"][kv[0]]["name"])):
        c = st["by_code"][code]
        rows.append([code, c["code_2025"], c["name"], c["prefecture"], c["admin_region"]] + [vals.get(col) for col in cols])
    return header, rows
