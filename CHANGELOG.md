# Changelog

## 2026-12 — Збірка для miwt-dmvvt-ua/Ops-Reporting

- Об’єднано патчі: покращений парсер АМПУ (`splitPortEntries`, морські аварії, вантаж, постраждалі).
- Повна підтримка **льодових бюлетенів Л-1** (JS `parseIceBulletin` + віджет у дашборді АМПУ).
- Дашборди АМПУ / МПРС **за кліком** на картку підприємства (toggle `activeEntDash`).
- Виправлено `h is not a function` у `App()` (`var h = React.createElement`).
- Схема Supabase: `mail_ingest_*`, RPC `save_operational_report`, сід `o.akimov@mtu.gov.ua`.
- Скрипт Outlook-синхронізації з розпізнаванням льодових бюлетенів і розширеним логом.
