"""Data access layer (replaces src/lib/data.ts and src/lib/supabase.ts).

- With the Databricks variables set, every table is read from Unity Catalog (prd_mega.sgpbpi163) through a SQL
  warehouse, authenticated as the service principal (OAuth machine-to-machine). Tables are cached in the process
  and re-read after CACHE_TTL_SECONDS (one hour by default), like the "use cache" loaders of the Next.js app.
- Otherwise the JSON export bundled in data/local is used (same shapes as the tables).
"""

from __future__ import annotations

import decimal
import json
import logging
import threading
import time
from dataclasses import dataclass, field

from utils import constants as C

log = logging.getLogger(__name__)


@dataclass
class Snapshot:
    """All tables at one point in time, plus the label shown on the Data & method page."""

    tables: dict[str, list[dict]]
    source: str
    loaded_at: float = field(default_factory=time.time)
    derived: dict = field(default_factory=dict)  # memoised coverage tables, built once per snapshot


_lock = threading.Lock()
_snapshot: Snapshot | None = None


def _credentials_provider():
    """OAuth M2M credentials for the service principal, for databricks-sql-connector."""
    from databricks.sdk.core import Config, oauth_service_principal

    config = Config(
        host=f"https://{C.DATABRICKS_SERVER_HOSTNAME}",
        client_id=C.DATABRICKS_CLIENT_ID,
        client_secret=C.DATABRICKS_CLIENT_SECRET,
    )
    return oauth_service_principal(config)


def _clean(value):
    if isinstance(value, decimal.Decimal):
        return float(value)
    return value


def _load_unity_catalog() -> dict[str, list[dict]]:
    from databricks import sql

    tables: dict[str, list[dict]] = {}
    with sql.connect(
        server_hostname=C.DATABRICKS_SERVER_HOSTNAME,
        http_path=C.DATABRICKS_HTTP_PATH,
        credentials_provider=_credentials_provider,
    ) as conn:
        with conn.cursor() as cur:
            for name, (fqn, order) in C.UC_TABLES.items():
                cur.execute(f"SELECT * FROM {fqn}" + (f" ORDER BY {order}" if order else ""))
                cols = [d[0] for d in cur.description]
                tables[name] = [{k: _clean(v) for k, v in zip(cols, row)} for row in cur.fetchall()]
    log.info("Loaded %d tables from Unity Catalog %s", len(tables), C.UC_SCHEMA_FQN)
    return tables


def _load_local() -> dict[str, list[dict]]:
    tables = {}
    for name in C.UC_TABLES:
        with open(C.LOCAL_DATA_DIR / f"{name}.json", encoding="utf-8") as fh:
            tables[name] = json.load(fh)
    return tables


def _load() -> Snapshot:
    mode = C.DATA_SOURCE
    if mode == "uc" or (mode == "auto" and C.databricks_configured()):
        try:
            return Snapshot(_load_unity_catalog(), f"Databricks Unity Catalog ({C.UC_SCHEMA_FQN})")
        except Exception:  # noqa: BLE001 - fall back to the bundled export in auto mode only
            if mode == "uc":
                raise
            log.exception("Unity Catalog unavailable, using the bundled JSON export")
    return Snapshot(_load_local(), "bundled JSON")


def snapshot() -> Snapshot:
    """Current tables, re-read when older than CACHE_TTL_SECONDS."""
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
                log.exception("Refresh failed, keeping the previous snapshot")
                _snapshot.loaded_at = time.time()
        return _snapshot


def table(name: str) -> list[dict]:
    return snapshot().tables[name]


def data_source_label() -> str:
    return snapshot().source
