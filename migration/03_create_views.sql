-- 03 Coverage views (same logic as utils/coverage.py in the app).

CREATE OR REPLACE VIEW prd_mega.sgpbpi163.pimai_gn_v_commune_coverage
COMMENT 'One row per commune: assessment status, investments, prefecture population and evidence measures'
AS
WITH primary_file AS (
  SELECT commune_code, n_tools, provider
  FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY commune_code ORDER BY id) AS rn FROM prd_mega.sgpbpi163.pimai_gn_assessments WHERE is_primary AND commune_code IS NOT NULL)
  WHERE rn = 1
),
inv AS (
  SELECT commune_code,
         COUNT(*) AS n_investments,
         COUNT_IF(source = 'FNDL') AS n_fndl,
         COUNT_IF(source = 'FNDL' AND year_pai = '2019') AS n_fndl_2019,
         COUNT_IF(source = 'FNDL' AND year_pai = '2021') AS n_fndl_2021,
         COUNT_IF(source = 'FNDL' AND year_pai = '2023') AS n_fndl_2023
  FROM prd_mega.sgpbpi163.pimai_gn_investments WHERE commune_code IS NOT NULL GROUP BY commune_code
),
q AS (SELECT commune_code, COUNT(*) AS n_questions FROM prd_mega.sgpbpi163.pimai_gn_second_round_questions GROUP BY commune_code)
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
FROM prd_mega.sgpbpi163.pimai_gn_communes c
LEFT JOIN primary_file pf ON pf.commune_code = c.code
LEFT JOIN inv ON inv.commune_code = c.code
LEFT JOIN prd_mega.sgpbpi163.pimai_gn_prefectures p ON p.pcode = c.prefecture_pcode
LEFT JOIN prd_mega.sgpbpi163.pimai_gn_assessment_evidence e ON e.commune_code = c.code
LEFT JOIN q ON q.commune_code = c.code;

CREATE OR REPLACE VIEW prd_mega.sgpbpi163.pimai_gn_v_prefecture_coverage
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
FROM prd_mega.sgpbpi163.pimai_gn_prefectures p
LEFT JOIN prd_mega.sgpbpi163.pimai_gn_v_commune_coverage cc ON cc.prefecture_pcode = p.pcode
GROUP BY p.pcode, p.name, p.admin_region, p.natural_region, p.in_project, p.expected_communes, p.population_2024, p.area_km2;
