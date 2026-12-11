"""Application constants: paths, Databricks Unity Catalog settings, design tokens and page registry.

Secrets are never written in this file. They are read from environment variables, which on Posit Connect
are set in the content's "Vars" panel (stored encrypted) and locally in a `.env` file (see `.env.sample`).
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# --------------------------------------------------------------------------------------------------
# Application
# --------------------------------------------------------------------------------------------------
APP_NAME = "Guinea Climate Coverage"
LOCALES = ("en", "fr")
DEFAULT_LOCALE = "en"
LOCALE_NAMES = {"en": "English", "fr": "Français"}
INTL_LOCALE = {"en": "en-US", "fr": "fr-FR"}

DATA_DIR = BASE_DIR / "data"
LOCAL_DATA_DIR = DATA_DIR / "local"          # bundled JSON export, used when Unity Catalog is not configured
I18N_DIR = DATA_DIR / "i18n"
CONTENT_DIR = DATA_DIR / "content"
DOWNLOADS_DIR = DATA_DIR / "downloads"

# Boundary layers (OCHA COD-AB, CC BY-IGO) kept in the root folder of the app.
COMMUNES_GEOJSON = BASE_DIR / "communes.geojson"
PREFECTURES_GEOJSON = BASE_DIR / "prefectures.geojson"
BOUNDARY_GEOJSON = BASE_DIR / "guinea_boundary.geojson"

# Files the app serves at /downloads/<name>; nothing else is reachable through that route.
DOWNLOADABLE_FILES = {
    "communes.geojson": COMMUNES_GEOJSON,
    "prefectures.geojson": PREFECTURES_GEOJSON,
    "guinea_boundary.geojson": BOUNDARY_GEOJSON,
    "commune-register-data-dictionary.xlsx": DOWNLOADS_DIR / "commune-register-data-dictionary.xlsx",
    "evidence-measures-and-questions.xlsx": DOWNLOADS_DIR / "evidence-measures-and-questions.xlsx",
}

# --------------------------------------------------------------------------------------------------
# Databricks / Unity Catalog
# --------------------------------------------------------------------------------------------------
# Workspace host without https://, e.g. adb-1234567890123456.7.azuredatabricks.net
DATABRICKS_SERVER_HOSTNAME = os.getenv("DATABRICKS_SERVER_HOSTNAME", "").replace("https://", "").strip("/")
# SQL warehouse HTTP path, e.g. /sql/1.0/warehouses/abcdef1234567890
DATABRICKS_HTTP_PATH = os.getenv("DATABRICKS_HTTP_PATH", "")
# Service principal (OAuth machine-to-machine). Values come from the environment only.
DATABRICKS_CLIENT_ID = os.getenv("DATABRICKS_CLIENT_ID", "")
DATABRICKS_CLIENT_SECRET = os.getenv("DATABRICKS_CLIENT_SECRET", "")

UC_CATALOG = os.getenv("UC_CATALOG", "prd_mega")
UC_SCHEMA = os.getenv("UC_SCHEMA", "sgpbpi163")
UC_SCHEMA_FQN = f"{UC_CATALOG}.{UC_SCHEMA}"

# All tables of this app share one prefix so they are easy to find in the shared schema.
UC_TABLE_PREFIX = "pimai_gn_"

# logical name -> (Unity Catalog table, ORDER BY column or None)
UC_TABLES: dict[str, tuple[str, str | None]] = {
    "regions": (f"{UC_SCHEMA_FQN}.{UC_TABLE_PREFIX}regions", "pcode"),
    "prefectures": (f"{UC_SCHEMA_FQN}.{UC_TABLE_PREFIX}prefectures", "pcode"),
    "communes": (f"{UC_SCHEMA_FQN}.{UC_TABLE_PREFIX}communes", "code"),
    "tools": (f"{UC_SCHEMA_FQN}.{UC_TABLE_PREFIX}tools", "id"),
    "assessments": (f"{UC_SCHEMA_FQN}.{UC_TABLE_PREFIX}assessments", "id"),
    "assessment_hazards": (f"{UC_SCHEMA_FQN}.{UC_TABLE_PREFIX}assessment_hazards", None),
    "investments": (f"{UC_SCHEMA_FQN}.{UC_TABLE_PREFIX}investments", "id"),
    "indicators": (f"{UC_SCHEMA_FQN}.{UC_TABLE_PREFIX}indicators", None),
    "assessment_evidence": (f"{UC_SCHEMA_FQN}.{UC_TABLE_PREFIX}assessment_evidence", "commune_code"),
    "hazard_events": (f"{UC_SCHEMA_FQN}.{UC_TABLE_PREFIX}hazard_events", "id"),
    "second_round_questions": (f"{UC_SCHEMA_FQN}.{UC_TABLE_PREFIX}second_round_questions", "id"),
}

# Unity Catalog volume that holds the folder uploaded from `pimai_guinea_files/`.
UC_VOLUME = os.getenv("UC_VOLUME", "pimpam_policy/LDT_Local Development Plans/Guinea/participatory-climate-risk-assesments")
UC_VOLUME_ROOT = f"/Volumes/{UC_CATALOG}/{UC_SCHEMA}/{UC_VOLUME}"
# Assessment documents: <UC_DOCUMENTS_ROOT>/<commune code>/<assessment id>/<file name>
UC_DOCUMENTS_ROOT = f"{UC_VOLUME_ROOT}/assessment_documents"

# Climate layer of the Local Development Tool (display only, never used in a score): one table per parameter,
# ldt_clim_<key>_guinea, keyed by NAM_1 + NAM_2. The lookup table links those keys to the 2025 commune code.
UC_CLIMATE_TABLE = f"{UC_SCHEMA_FQN}.ldt_clim_{{key}}_guinea"
UC_CLIMATE_LOOKUP = f"{UC_SCHEMA_FQN}.ldt_boundaries_admin2_guinea_lookup"
LOCAL_CLIMATE_DIR = LOCAL_DATA_DIR / "climate"   # bundled export: <key>.json and lookup.json

# auto: Unity Catalog when the four Databricks variables are set, bundled JSON otherwise
# uc:   Unity Catalog only (the app fails loudly if it cannot connect)
# local: bundled JSON only
DATA_SOURCE = os.getenv("DATA_SOURCE", "auto").lower()
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "3600"))  # tables are re-read hourly, like the original app


def databricks_configured() -> bool:
    """True when the host, warehouse path and service principal are all available."""
    return all([DATABRICKS_SERVER_HOSTNAME, DATABRICKS_HTTP_PATH, DATABRICKS_CLIENT_ID, DATABRICKS_CLIENT_SECRET])


def databricks_files_configured() -> bool:
    """Documents only need the host and the service principal (no SQL warehouse)."""
    return all([DATABRICKS_SERVER_HOSTNAME, DATABRICKS_CLIENT_ID, DATABRICKS_CLIENT_SECRET])


# --------------------------------------------------------------------------------------------------
# Design tokens
# --------------------------------------------------------------------------------------------------
COLOR_BG = "#0a0e1a"
COLOR_SURFACE = "#121829"
COLOR_SURFACE_2 = "#1a2237"
COLOR_TEXT = "#e6eaf2"
COLOR_MUTED = "#8a93a8"
COLOR_ACCENT1 = "#4345aa"
COLOR_ACCENT2 = "#37b37f"
COLOR_ACCENT3 = "#64cbd6"
COLOR_ACCENT4 = "#f26b23"

STATUS_COLOR = {"report": COLOR_ACCENT2, "pdl_only": COLOR_ACCENT3, "none": COLOR_ACCENT4}
# zero + 5 steps, one hue on the dark surface
RAMP = ["#1a2237", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95"]
NO_POLY = "#2c2c2a"
INDEX_BREAKS = [25, 40, 50, 65, 100]
MAP_METRICS = ["assessments", "tools", "evidence", "events", "fndl", "bp2024", "population"]
MAP_LEVELS = ["communes", "prefectures"]
CLIMATE_NO_DATA = "#4a5163"       # commune drawn but without a value in the climate table
CLIMATE_SELECTED = "#ffffff"      # outline of the selected commune (over a dark halo, visible on every palette)

# --------------------------------------------------------------------------------------------------
# Pages: /?page=<name>
# --------------------------------------------------------------------------------------------------
PAGE_HOME = "home"
PAGE_COMMUNES = "communes"
PAGE_COMMUNE = "commune"          # &code=<commune code>
PAGE_PREFECTURES = "prefectures"
PAGE_PREFECTURE = "prefecture"    # &pcode=<prefecture P-code>
PAGE_ASSESSMENTS = "assessments"
PAGE_CLIMATE = "climate"          # &tab=<overview|observed|projections|screening|methods>&code=<commune code>
PAGE_DATA = "data"
PAGE_RELEASES = "release-notes"
PAGES = [PAGE_HOME, PAGE_COMMUNES, PAGE_COMMUNE, PAGE_PREFECTURES, PAGE_PREFECTURE, PAGE_ASSESSMENTS, PAGE_CLIMATE, PAGE_DATA, PAGE_RELEASES]

LOGO_FILE = "PIM-PAM-Logo.png"
PIM_PAM_URL = "https://datanalytics.worldbank.org/pim-pam/"
HDX_COD_AB_URL = "https://data.humdata.org/dataset/cod-ab-gin"
HDX_COD_PS_URL = "https://data.humdata.org/dataset/cod-ps-gin"
