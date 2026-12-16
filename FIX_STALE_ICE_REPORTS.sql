-- Разова чистка льодових бюлетенів Л, розібраних СТАРИМ парсером з хибною датою/часом
-- (напр. «№ Л – –1 · 20:05 2026-05-20»). Виконується у Supabase SQL Editor.
-- Потрібна лише для Outlook-синхронізації: вона не обробляє повторно листи зі статусом processed.
-- Через веб-інтерфейс це не потрібно: повторне завантаження файлу тепер саме оновлює такий запис.

-- 1) Спершу перегляньте, що буде видалено:
SELECT id, report_date, report_time, title, source_filename
FROM ops_reporting.operational_reports
WHERE report_type = 'ampu_bulletin'
  AND raw_payload ? 'iceBulletin'
  AND report_date = DATE '2026-05-20' AND report_time = '20:05';

-- 2) Якщо у вибірці лише хибні записи — приберіть лог обробки, а потім самі звіти:
-- DELETE FROM ops_reporting.mail_ingest_logs
--  WHERE report_id IN (SELECT id FROM ops_reporting.operational_reports
--                      WHERE report_type = 'ampu_bulletin' AND raw_payload ? 'iceBulletin'
--                        AND report_date = DATE '2026-05-20' AND report_time = '20:05');
-- DELETE FROM ops_reporting.operational_reports
--  WHERE report_type = 'ampu_bulletin' AND raw_payload ? 'iceBulletin'
--    AND report_date = DATE '2026-05-20' AND report_time = '20:05';
