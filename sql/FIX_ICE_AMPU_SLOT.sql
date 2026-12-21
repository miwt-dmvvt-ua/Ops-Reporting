-- ============================================================================
-- МЕТА: льодовий Л-1 і звичайний бюлетень АМПУ можуть мати ОДНАКОВІ
--       report_date + report_time (наприклад обидва 06:00) без зміни часу на 06:01.
--
-- Виконати один раз: Supabase → SQL Editor → Run
-- ============================================================================

DROP INDEX IF EXISTS ops_reporting.uq_ops_rep_slot;

-- Звичайні звіти (без льодового блоку в raw_payload)
DROP INDEX IF EXISTS ops_reporting.uq_ops_rep_slot_std;
CREATE UNIQUE INDEX uq_ops_rep_slot_std
  ON ops_reporting.operational_reports (enterprise_id, report_type, report_date, report_time)
  WHERE (raw_payload IS NULL OR raw_payload->'iceBulletin' IS NULL);

-- Льодові Л-1 (є raw_payload.iceBulletin)
DROP INDEX IF EXISTS ops_reporting.uq_ops_rep_slot_ice;
CREATE UNIQUE INDEX uq_ops_rep_slot_ice
  ON ops_reporting.operational_reports (enterprise_id, report_type, report_date, report_time)
  WHERE (raw_payload IS NOT NULL AND raw_payload->'iceBulletin' IS NOT NULL);

-- Має бути 2 індекси: uq_ops_rep_slot_std і uq_ops_rep_slot_ice (без старого uq_ops_rep_slot)
SELECT indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'ops_reporting'
  AND tablename = 'operational_reports'
  AND indexname LIKE 'uq_ops%'
ORDER BY indexname;
