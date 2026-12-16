-- Разова чистка льодових бюлетенів Л, розібраних СТАРИМ парсером з хибною датою/часом.
-- report_date у цій базі має тип text, тому порівнюємо рядком.
-- Потрібна лише для Outlook-синхронізації (вона не обробляє повторно листи зі статусом processed).
-- Через веб-інтерфейс це не потрібно.

-- 1) Перегляд:
SELECT id, report_date, report_time, title, source_filename
FROM ops_reporting.operational_reports
WHERE report_type = 'ampu_bulletin'
  AND (raw_payload::jsonb) ? 'iceBulletin'
  AND report_date::text LIKE '2026-05-20%'
  AND report_time = '20:05';

-- 2) Якщо у вибірці лише хибні записи — зніміть коментарі й виконайте:
-- DELETE FROM ops_reporting.mail_ingest_logs
--  WHERE report_id IN (SELECT id FROM ops_reporting.operational_reports
--                      WHERE report_type = 'ampu_bulletin' AND (raw_payload::jsonb) ? 'iceBulletin'
--                        AND report_date::text LIKE '2026-05-20%' AND report_time = '20:05');
-- DELETE FROM ops_reporting.operational_reports
--  WHERE report_type = 'ampu_bulletin' AND (raw_payload::jsonb) ? 'iceBulletin'
--    AND report_date::text LIKE '2026-05-20%' AND report_time = '20:05';
