-- 02 Load (or reload) every table from the Parquet files uploaded to /Volumes/prd_mega/sgpbpi163/pimpam_policy/Guinea_tables/uc_table_exports/parquet/.
-- INSERT OVERWRITE replaces the rows, so the script can be run again after a new export.

INSERT OVERWRITE TABLE prd_mega.sgpbpi163.pimai_gn_regions
SELECT pcode, name, natural_region, area_km2, population_2024, population_f_2024, population_m_2024, code_2025
FROM read_files('/Volumes/prd_mega/sgpbpi163/pimpam_policy/Guinea_tables/uc_table_exports/parquet/pimai_gn_regions.parquet', format => 'parquet');

INSERT OVERWRITE TABLE prd_mega.sgpbpi163.pimai_gn_prefectures
SELECT pcode, name, hdx_name, region_pcode, admin_region, natural_region, in_project, expected_communes, area_km2, population_2024, population_f_2024, population_m_2024, center_lat, center_lon, code_2025
FROM read_files('/Volumes/prd_mega/sgpbpi163/pimpam_policy/Guinea_tables/uc_table_exports/parquet/pimai_gn_prefectures.parquet', format => 'parquet');

INSERT OVERWRITE TABLE prd_mega.sgpbpi163.pimai_gn_communes
SELECT code, name, type, natural_region, admin_region, prefecture, prefecture_pcode, adm3_pcode, adm3_name, hdx_match, has_folder, folder_path, has_report, has_pdl, match_quality, notes, area_km2, center_lat, center_lon, n_fndl, n_bp2024, code_2025, name_2025, prefecture_code_2025, region_code_2025, code_2025_duplicate, code_2025_prev, code_2025_corrected
FROM read_files('/Volumes/prd_mega/sgpbpi163/pimpam_policy/Guinea_tables/uc_table_exports/parquet/pimai_gn_communes.parquet', format => 'parquet');

INSERT OVERWRITE TABLE prd_mega.sgpbpi163.pimai_gn_tools
SELECT id, name_fr
FROM read_files('/Volumes/prd_mega/sgpbpi163/pimpam_policy/Guinea_tables/uc_table_exports/parquet/pimai_gn_tools.parquet', format => 'parquet');

INSERT OVERWRITE TABLE prd_mega.sgpbpi163.pimai_gn_assessments
SELECT id, commune_code, file_name, file_path, format, document_type, provider, words, pages, page_source, tables, images, n_tools, gps_coordinates, no_secondary_data, is_primary, tool_1, tool_2, tool_3, tool_4, tool_5, tool_6, tool_7, tool_8, tool_9, storage_path, storage_pdf_path, size_bytes
FROM read_files('/Volumes/prd_mega/sgpbpi163/pimpam_policy/Guinea_tables/uc_table_exports/parquet/pimai_gn_assessments.parquet', format => 'parquet');

INSERT OVERWRITE TABLE prd_mega.sgpbpi163.pimai_gn_assessment_hazards
SELECT assessment_id, hazard, mentions
FROM read_files('/Volumes/prd_mega/sgpbpi163/pimpam_policy/Guinea_tables/uc_table_exports/parquet/pimai_gn_assessment_hazards.parquet', format => 'parquet');

INSERT OVERWRITE TABLE prd_mega.sgpbpi163.pimai_gn_investments
SELECT id, source, source_row, source_sheet, source_n, commune_code, commune_raw, prefecture_raw, region_raw, year_pai, domain, project_type, realisation_type, label, localisation, beneficiaries, funding_source, safeguards_observation, match_method, match_score
FROM read_files('/Volumes/prd_mega/sgpbpi163/pimpam_policy/Guinea_tables/uc_table_exports/parquet/pimai_gn_investments.parquet', format => 'parquet');

INSERT OVERWRITE TABLE prd_mega.sgpbpi163.pimai_gn_indicators
SELECT level, unit_code, indicator, value, year, source
FROM read_files('/Volumes/prd_mega/sgpbpi163/pimpam_policy/Guinea_tables/uc_table_exports/parquet/pimai_gn_indicators.parquet', format => 'parquet');

INSERT OVERWRITE TABLE prd_mega.sgpbpi163.pimai_gn_assessment_evidence
SELECT commune_code, assessment_id, template, documentation_index, c_events, c_places, c_discrimination, c_local_content, c_interpretation, c_actors_options, n_events, hazards_dated, hazards_mentioned, hazards_undated, earliest_event, local_names, has_gps, quantities, n_scores, score_sd, n_institutions, options_from_list_yes, options_from_list_no, participation_numbers, quotations, generic_location_phrases, template_residue, unique_share, shared_share, narrative_words, max_similarity, photo_based
FROM read_files('/Volumes/prd_mega/sgpbpi163/pimpam_policy/Guinea_tables/uc_table_exports/parquet/pimai_gn_assessment_evidence.parquet', format => 'parquet');

INSERT OVERWRITE TABLE prd_mega.sgpbpi163.pimai_gn_hazard_events
SELECT id, commune_code, year, recurrent, hazard, text
FROM read_files('/Volumes/prd_mega/sgpbpi163/pimpam_policy/Guinea_tables/uc_table_exports/parquet/pimai_gn_hazard_events.parquet', format => 'parquet');

INSERT OVERWRITE TABLE prd_mega.sgpbpi163.pimai_gn_second_round_questions
SELECT id, commune_code, rank, probe, probe_name, trigger, question_fr, question_en
FROM read_files('/Volumes/prd_mega/sgpbpi163/pimpam_policy/Guinea_tables/uc_table_exports/parquet/pimai_gn_second_round_questions.parquet', format => 'parquet');

-- Check the row counts against manifests/table_manifest.csv:
SELECT 'pimai_gn_regions' AS uc_table, COUNT(*) AS n FROM prd_mega.sgpbpi163.pimai_gn_regions
UNION ALL
SELECT 'pimai_gn_prefectures' AS uc_table, COUNT(*) AS n FROM prd_mega.sgpbpi163.pimai_gn_prefectures
UNION ALL
SELECT 'pimai_gn_communes' AS uc_table, COUNT(*) AS n FROM prd_mega.sgpbpi163.pimai_gn_communes
UNION ALL
SELECT 'pimai_gn_tools' AS uc_table, COUNT(*) AS n FROM prd_mega.sgpbpi163.pimai_gn_tools
UNION ALL
SELECT 'pimai_gn_assessments' AS uc_table, COUNT(*) AS n FROM prd_mega.sgpbpi163.pimai_gn_assessments
UNION ALL
SELECT 'pimai_gn_assessment_hazards' AS uc_table, COUNT(*) AS n FROM prd_mega.sgpbpi163.pimai_gn_assessment_hazards
UNION ALL
SELECT 'pimai_gn_investments' AS uc_table, COUNT(*) AS n FROM prd_mega.sgpbpi163.pimai_gn_investments
UNION ALL
SELECT 'pimai_gn_indicators' AS uc_table, COUNT(*) AS n FROM prd_mega.sgpbpi163.pimai_gn_indicators
UNION ALL
SELECT 'pimai_gn_assessment_evidence' AS uc_table, COUNT(*) AS n FROM prd_mega.sgpbpi163.pimai_gn_assessment_evidence
UNION ALL
SELECT 'pimai_gn_hazard_events' AS uc_table, COUNT(*) AS n FROM prd_mega.sgpbpi163.pimai_gn_hazard_events
UNION ALL
SELECT 'pimai_gn_second_round_questions' AS uc_table, COUNT(*) AS n FROM prd_mega.sgpbpi163.pimai_gn_second_round_questions;
