# Guinea Climate Coverage — Python Dash (Posit Connect)

Dash version of the Next.js app `pimai-guinea-app` (v1.9.0): coverage of Guinea's prefectures and communes for the
participatory climate risk assessments (nine tools), local investments (FNDL 2019–2023, PAI 2024) and population.
Same pages, map indicators, filters, Excel export, JSON API, English/French interface and PIM-PAM dark design.
Supabase is removed: tables come from **Databricks Unity Catalog** (`prd_mega.sgpbpi163`) and the assessment
documents from a **Unity Catalog volume**, both read with the service principal's credentials only.

Python **3.11.9**.

## Pages (query-parameter routing)

| URL | Page | Next.js route |
|---|---|---|
| `/?page=home&lang=en` | Hero, summary tiles, coverage map | `/[locale]` |
| `/?page=communes` (+ `prefecture`, `status`, `polygon`, `field`, `invest`) | Commune list, filters, sort, Excel download | `/[locale]/communes` |
| `/?page=commune&code=GN-BOK-BOF-07` | One commune: files, tools, hazards, evidence, investments | `/[locale]/communes/[code]` |
| `/?page=prefectures` | Prefecture coverage table | `/[locale]/prefectures` |
| `/?page=prefecture&pcode=GN001001` | One prefecture | `/[locale]/prefectures/[pcode]` |
| `/?page=assessments` | Assessment corpus and evidence summary | `/[locale]/assessments` |
| `/?page=climate` (+ `tab`, `code`) | Climate Risk: LDT climate tables per commune (maps, charts, CSV) | new in 2.1.0 |
| `/?page=data` | Data & method, data dictionary, downloads | `/[locale]/data` |
| `/?page=release-notes` | Release notes | `/[locale]/release-notes` |

`lang` is `en` or `fr`. Opening `/` redirects to `/?page=home&lang=…` using the browser's `Accept-Language`
(English by default), like the original `proxy.ts`. The globe menu switches language and keeps the page.

Server routes: `/api/coverage`, `/api/evidence`, `/downloads/<file>` (GeoJSON, Excel) and
`/documents/<assessment id>/view|download` (assessment documents from the UC volume).

## Folder structure

```
app.py                     Dash app, router (?page=…), page shell; `server` is the WSGI object
pages/                     one file per page: home, communes, commune, prefectures, prefecture,
                           assessments, data_method, release_notes, not_found
utils/
  constants.py             Databricks/UC settings (catalog, schema, table names, volume), design tokens, page names
  components.py            header, language menu, footer, tiles, chips, rows
  map_figure.py            coverage map (Plotly MapLibre choropleth), colours, class breaks, legend
  data_access.py           Unity Catalog loader (service principal, hourly cache) with bundled-JSON fallback
  coverage.py              derived tables: commune/prefecture coverage, summary, commune detail
  documents.py             streams documents from the UC volume (no public links)
  routes.py                /api/*, /downloads/*
  excel_export.py          Excel workbook of the filtered communes (openpyxl)
  i18n.py, content.py, sorting.py
assets/style.css           the whole design (PIM-PAM tokens, layout, tables, map, dropdowns)
assets/app.js              closes the language menu on outside click
assets/fonts/              Inter (bundled, no Google Fonts call)
data/i18n/                 en.json, fr.json (all interface text)
data/content/              release notes, data dictionary
data/local/                JSON export of the tables (fallback when UC is not configured)
data/downloads/            the two Excel files offered on the Data page
communes.geojson           commune (adm3) boundaries with gazetteer attributes  ← used by the map
prefectures.geojson        prefecture (adm2) boundaries                          ← used by the map
guinea_boundary.geojson    national outline dissolved from the 34 prefectures
migration/                 UC DDL, load and view SQL, schema, package builder
manifest.json, requirements.txt, .env.sample
```

## Run locally

```bash
python3.11 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.sample .env        # fill in the Databricks values, or set DATA_SOURCE=local
python app.py              # http://localhost:8050/?page=home
```

Without Databricks values the app runs on the bundled JSON and shows documents as "Not available online".

## Deploy to Posit Connect

```bash
pip install rsconnect-python
rsconnect add --server https://<connect-server> --name connect --api-key <key>
rsconnect deploy manifest manifest.json -n connect --title "Guinea Climate Coverage"
```

Then, in the content's **Vars** panel, add `DATABRICKS_SERVER_HOSTNAME`, `DATABRICKS_HTTP_PATH`,
`DATABRICKS_CLIENT_ID`, `DATABRICKS_CLIENT_SECRET` (and optionally `UC_VOLUME`, `DATA_SOURCE`). Connect stores them
encrypted; do not deploy a `.env` file. After changing any file, regenerate the manifest:

```bash
rsconnect write-manifest dash . --entrypoint app:app --exclude ".env" --overwrite --override-python-version 3.11.9
```

## Databricks: what to create

Credentials are those of one service principal (OAuth M2M). It needs:

* `USE CATALOG` on `prd_mega`, `USE SCHEMA` and `SELECT` on `prd_mega.sgpbpi163`
* `READ VOLUME` on `prd_mega.sgpbpi163.pimai_guinea_files`
* `CAN USE` on the SQL warehouse of `DATABRICKS_HTTP_PATH`

`migration/00_setup_volume_and_grants.sql` creates the volume and holds the grants (replace `<app-service-principal>`).

### Table names (create exactly these)

| Unity Catalog table | Rows | Was (Supabase) |
|---|---:|---|
| `prd_mega.sgpbpi163.pimai_gn_regions` | 8 | `regions` |
| `prd_mega.sgpbpi163.pimai_gn_prefectures` | 34 | `prefectures` |
| `prd_mega.sgpbpi163.pimai_gn_communes` | 363 | `communes` |
| `prd_mega.sgpbpi163.pimai_gn_tools` | 9 | `tools` |
| `prd_mega.sgpbpi163.pimai_gn_assessments` | 378 | `assessments` |
| `prd_mega.sgpbpi163.pimai_gn_assessment_hazards` | 2,144 | `assessment_hazards` |
| `prd_mega.sgpbpi163.pimai_gn_investments` | 2,448 | `investments` |
| `prd_mega.sgpbpi163.pimai_gn_indicators` | 479 | `indicators` |
| `prd_mega.sgpbpi163.pimai_gn_assessment_evidence` | 331 | `assessment_evidence` |
| `prd_mega.sgpbpi163.pimai_gn_hazard_events` | 2,351 | `hazard_events` |
| `prd_mega.sgpbpi163.pimai_gn_second_round_questions` | 1,579 | `second_round_questions` |
| view `prd_mega.sgpbpi163.pimai_gn_v_commune_coverage` | 363 | `v_commune_coverage` |
| view `prd_mega.sgpbpi163.pimai_gn_v_prefecture_coverage` | 34 | `v_prefecture_coverage` |

The `pimai_gn_` prefix keeps this app's objects together in the shared schema. If you rename them, change
`UC_TABLE_PREFIX` / `UC_TABLES` in `utils/constants.py` and `PREFIX` in `migration/uc_schema.py`.
`assessment_tool_outputs` and `name_variants` existed in the Supabase schema but were empty and unused by the app;
they are not migrated.

### Migration steps

1. **Build the folder** (already built and delivered as `pimai_guinea_files`; rebuild only if `data/local` changes):
   `pip install pyarrow && python migration/build_uc_package.py --out ../pimai_guinea_files`
2. **Download the documents** into it: `python download_assessment_documents.py` (see `START_HERE.md` of the package;
   647 files, about 2 GB, resumable).
3. **Upload** `pimai_guinea_files/` to `/Volumes/prd_mega/sgpbpi163/pimai_guinea_files`
   (`databricks fs cp -r --overwrite ./pimai_guinea_files dbfs:/Volumes/prd_mega/sgpbpi163/pimai_guinea_files`).
4. In a Databricks SQL editor run, in order:
   `00_setup_volume_and_grants.sql` → `01_create_tables.sql` → `02_load_tables_from_volume.sql` → `03_create_views.sql`.
   The last statement of `02` prints row counts; compare with `manifests/table_manifest.csv`.
5. Set the Vars on Posit Connect. The Data & method page then shows
   "Current data source: Databricks Unity Catalog (prd_mega.sgpbpi163)".

The `02` script uses `INSERT OVERWRITE … read_files(…parquet)`, so a later refresh is: rebuild, upload the Parquet
files, run `02` again. The app re-reads the tables every hour (`CACHE_TTL_SECONDS`).

## Documents: always through Databricks

The Next.js app linked straight to a public Supabase bucket. Here the browser only sees
`/documents/<id>/view` (PDF copy, inline) and `/documents/<id>/download` (original, with its file name). The server
looks the id up in `pimai_gn_assessments`, builds
`/Volumes/prd_mega/sgpbpi163/pimai_guinea_files/assessment_documents/<storage key>` and streams it with the
Databricks Files API, signed in as the service principal from the Connect Vars. No storage URL or token reaches the
browser, ids are the only input (no path can be injected), and nothing is served when the credentials are absent.

## NoSQL check

The repository does **not** use a NoSQL database. Supabase is PostgreSQL (relational); its tables map one-to-one to
the Delta tables above, with these type changes: `integer/bigint → BIGINT`, `numeric/real → DOUBLE`,
`boolean → BOOLEAN`, `text → STRING`. Supabase **Storage** (object storage for the documents) becomes the UC
**volume**. The bundled `src/data/*.json` files are flat row exports of those tables, not documents with nesting.
One column holds a list: `assessment_evidence.hazards_undated` (`drought;heat;…`); it stays a `STRING` because the
app splits it, or can be exposed as `split(hazards_undated, ';')` (`ARRAY<STRING>`) in a view if needed.

## Climate Risk tab

The tab reads the climate tables of the Local Development Tool, `prd_mega.sgpbpi163.ldt_clim_<key>_guinea` (one row per
commune keyed by `NAM_1` + `NAM_2`, one column per year, scenario or period), and links them to the register through
`ldt_boundaries_admin2_guinea_lookup.commune_code` = `communes.code_2025`. The values are display only: never combined
into a score or fed into an LDT indicator.

* `data/content/climate_catalog.json`: every parameter (names, units, colour scale, captions, caveats, EN/FR) and the
  cards of each sub-tab. A new card or layer is a catalog entry; no code change is needed.
* `utils/climate.py`: loading (Unity Catalog or the bundled copy, re-read hourly), join, ranks, shared colour classes.
* `utils/climate_figures.py`: maps (MapLibre choropleth, simplified commune polygons) and charts. `pages/climate.py`: page.
* Tables that do not exist yet are shown as pending and appear automatically; all-null tables as "no data for Guinea".
* `data/local/climate/` is the bundled copy for `DATA_SOURCE=local`; refresh it with
  `python migration/export_climate_local.py` (needs the Databricks variables). The service principal needs `SELECT` on the
  `ldt_clim_*_guinea` tables and on `ldt_boundaries_admin2_guinea_lookup`.

## Boundary GeoJSON

The root folder holds the boundary layers as plain GeoJSON (WGS84, OCHA COD-AB, CC BY-IGO):
`communes.geojson` (340 sub-prefecture polygons with gazetteer attributes `gaz_code`, `gaz_commune`, …),
`prefectures.geojson` (34 prefectures) and `guinea_boundary.geojson` (national outline, one MultiPolygon with the
coastal islands). The map reads the first two; all three are downloadable at `/downloads/<name>` and are copied
to `reference_data/geojson/` in the volume folder.

## Differences from the Next.js app

* Routing uses `?page=` instead of `/[locale]/…` paths; language is the `lang` parameter.
* The map is a Plotly MapLibre choropleth with the same colours, breaks, legends, hover summaries and side panel;
  hovering shows the summary, clicking outlines the unit in white.
* The Excel export is built on the server (openpyxl) with the same columns, formats and notes sheet.
* Version 2.0.0 is added to the release notes; Supabase wording on the Data page now names Unity Catalog.
