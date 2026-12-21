-- Ops-Reporting · повна схема для Supabase (schema: ops_reporting)
-- Застосовуйте в SQL Editor після створення проєкту Supabase.

CREATE SCHEMA IF NOT EXISTS ops_reporting;

-- Підприємства
CREATE TABLE IF NOT EXISTS ops_reporting.enterprises (
  id SERIAL PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  short_name TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT 'port_authority',
  access_passcode_hash TEXT,
  description TEXT,
  form_schema JSONB,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Оперативні звіти
CREATE TABLE IF NOT EXISTS ops_reporting.operational_reports (
  id SERIAL PRIMARY KEY,
  enterprise_id INTEGER NOT NULL REFERENCES ops_reporting.enterprises(id) ON DELETE CASCADE,
  report_type TEXT NOT NULL,
  report_date DATE NOT NULL,
  report_time TEXT NOT NULL,
  period_start TEXT,
  period_end TEXT,
  title TEXT NOT NULL,
  dispatcher_name TEXT,
  source_filename TEXT,
  status TEXT NOT NULL DEFAULT 'approved',
  units_on_duty INTEGER,
  units_total INTEGER,
  summary_notes TEXT,
  raw_payload JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_op_reports_ent_date
  ON ops_reporting.operational_reports (enterprise_id, report_type, report_date, report_time);

-- Показники КП «МПРС»
CREATE TABLE IF NOT EXISTS ops_reporting.mprs_indicators (
  id SERIAL PRIMARY KEY,
  report_id INTEGER NOT NULL REFERENCES ops_reporting.operational_reports(id) ON DELETE CASCADE,
  indicator_order INTEGER NOT NULL,
  indicator_code TEXT NOT NULL,
  indicator_name TEXT NOT NULL,
  daily_count INTEGER NOT NULL DEFAULT 0,
  ytd_count INTEGER NOT NULL DEFAULT 0,
  has_appendix BOOLEAN NOT NULL DEFAULT FALSE
);

-- Статуси портів (АМПУ)
CREATE TABLE IF NOT EXISTS ops_reporting.port_statuses (
  id SERIAL PRIMARY KEY,
  report_id INTEGER NOT NULL REFERENCES ops_reporting.operational_reports(id) ON DELETE CASCADE,
  port_name TEXT NOT NULL,
  power_status TEXT NOT NULL DEFAULT 'normal',
  power_details TEXT,
  incidents_summary TEXT,
  has_incident BOOLEAN NOT NULL DEFAULT FALSE,
  operational_mode TEXT NOT NULL DEFAULT 'Штатний режим'
);

-- Статуси каналів
CREATE TABLE IF NOT EXISTS ops_reporting.canal_statuses (
  id SERIAL PRIMARY KEY,
  report_id INTEGER NOT NULL REFERENCES ops_reporting.operational_reports(id) ON DELETE CASCADE,
  canal_name TEXT NOT NULL,
  is_open BOOLEAN NOT NULL,
  status_text TEXT NOT NULL,
  reason TEXT
);

-- Безпекові інциденти / НС
CREATE TABLE IF NOT EXISTS ops_reporting.security_incidents (
  id SERIAL PRIMARY KEY,
  report_id INTEGER NOT NULL REFERENCES ops_reporting.operational_reports(id) ON DELETE CASCADE,
  enterprise_id INTEGER NOT NULL REFERENCES ops_reporting.enterprises(id) ON DELETE CASCADE,
  port_or_area TEXT NOT NULL,
  incident_time TEXT,
  category TEXT NOT NULL,
  severity TEXT NOT NULL DEFAULT 'medium',
  description TEXT NOT NULL,
  resolution TEXT,
  casualties INTEGER NOT NULL DEFAULT 0
);

-- Джерела автоімпорту з пошти
CREATE TABLE IF NOT EXISTS ops_reporting.mail_ingest_sources (
  id SERIAL PRIMARY KEY,
  email_address TEXT NOT NULL UNIQUE,
  label TEXT,
  enterprise_hint TEXT NOT NULL DEFAULT 'auto',
  sync_from_date DATE NOT NULL DEFAULT CURRENT_DATE,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Журнал обробки листів
CREATE TABLE IF NOT EXISTS ops_reporting.mail_ingest_logs (
  id SERIAL PRIMARY KEY,
  mailbox TEXT,
  message_id TEXT,
  sender_email TEXT,
  subject TEXT,
  received_at TIMESTAMPTZ,
  filename TEXT,
  file_sha256 TEXT,
  status TEXT NOT NULL DEFAULT 'processed',
  error_message TEXT,
  report_id INTEGER REFERENCES ops_reporting.operational_reports(id) ON DELETE SET NULL,
  processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_mail_logs_msg_file
  ON ops_reporting.mail_ingest_logs (message_id, filename);
CREATE INDEX IF NOT EXISTS idx_mail_logs_sha
  ON ops_reporting.mail_ingest_logs (file_sha256);

-- Проєкти / пропозиції / аудит (розширення V2)
CREATE TABLE IF NOT EXISTS ops_reporting.projects (
  id SERIAL PRIMARY KEY,
  title TEXT NOT NULL,
  description TEXT,
  status TEXT NOT NULL DEFAULT 'active',
  owner_label TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS ops_reporting.project_milestones (
  id SERIAL PRIMARY KEY,
  project_id INTEGER NOT NULL REFERENCES ops_reporting.projects(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  due_date DATE,
  is_done BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE IF NOT EXISTS ops_reporting.project_tasks (
  id SERIAL PRIMARY KEY,
  project_id INTEGER NOT NULL REFERENCES ops_reporting.projects(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  is_done BOOLEAN NOT NULL DEFAULT FALSE,
  assignee TEXT
);
CREATE TABLE IF NOT EXISTS ops_reporting.project_documents (
  id SERIAL PRIMARY KEY,
  project_id INTEGER NOT NULL REFERENCES ops_reporting.projects(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  url TEXT
);
CREATE TABLE IF NOT EXISTS ops_reporting.project_comments (
  id SERIAL PRIMARY KEY,
  project_id INTEGER NOT NULL REFERENCES ops_reporting.projects(id) ON DELETE CASCADE,
  author TEXT,
  body TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS ops_reporting.proposals (
  id SERIAL PRIMARY KEY,
  title TEXT NOT NULL,
  body TEXT,
  status TEXT NOT NULL DEFAULT 'new',
  author_label TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS ops_reporting.proposal_comments (
  id SERIAL PRIMARY KEY,
  proposal_id INTEGER NOT NULL REFERENCES ops_reporting.proposals(id) ON DELETE CASCADE,
  author TEXT,
  body TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS ops_reporting.proposal_status_history (
  id SERIAL PRIMARY KEY,
  proposal_id INTEGER NOT NULL REFERENCES ops_reporting.proposals(id) ON DELETE CASCADE,
  old_status TEXT,
  new_status TEXT,
  changed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS ops_reporting.reporting_schedule (
  id SERIAL PRIMARY KEY,
  enterprise_id INTEGER REFERENCES ops_reporting.enterprises(id) ON DELETE CASCADE,
  report_type TEXT,
  cadence TEXT,
  next_due DATE,
  is_active BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS ops_reporting.audit_events (
  id SERIAL PRIMARY KEY,
  entity_table TEXT,
  entity_id TEXT,
  action TEXT,
  details JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- RPC збереження звіту (використовується UI та Outlook-синком)
CREATE OR REPLACE FUNCTION ops_reporting.save_operational_report(
  p_report jsonb,
  p_is_update boolean DEFAULT false,
  p_children jsonb DEFAULT '{}'::jsonb
) RETURNS jsonb
LANGUAGE plpgsql
AS $$
DECLARE
  v_report_id integer;
  v_enterprise_id integer;
  v_raw_payload jsonb;
BEGIN
  v_enterprise_id := (p_report->>'enterprise_id')::integer;
  v_raw_payload := COALESCE(p_report->'raw_payload', '{}'::jsonb);

  IF p_is_update AND (p_report ? 'id') THEN
    v_report_id := (p_report->>'id')::integer;
    UPDATE ops_reporting.operational_reports SET
      enterprise_id   = v_enterprise_id,
      report_type      = p_report->>'report_type',
      report_date      = (p_report->>'report_date')::date,
      report_time      = p_report->>'report_time',
      period_start     = NULLIF(p_report->>'period_start', ''),
      period_end       = NULLIF(p_report->>'period_end', ''),
      title            = p_report->>'title',
      dispatcher_name  = NULLIF(p_report->>'dispatcher_name', ''),
      source_filename  = NULLIF(p_report->>'source_filename', ''),
      status           = COALESCE(NULLIF(p_report->>'status', ''), status),
      units_on_duty    = NULLIF(p_report->>'units_on_duty', '')::integer,
      units_total      = NULLIF(p_report->>'units_total', '')::integer,
      summary_notes    = NULLIF(p_report->>'summary_notes', ''),
      raw_payload      = v_raw_payload,
      updated_at       = NOW()
    WHERE id = v_report_id;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'Звіт із ID % не знайдено', v_report_id;
    END IF;
    DELETE FROM ops_reporting.mprs_indicators WHERE report_id = v_report_id;
    DELETE FROM ops_reporting.port_statuses WHERE report_id = v_report_id;
    DELETE FROM ops_reporting.canal_statuses WHERE report_id = v_report_id;
    DELETE FROM ops_reporting.security_incidents WHERE report_id = v_report_id;
  ELSE
    INSERT INTO ops_reporting.operational_reports (
      enterprise_id, report_type, report_date, report_time,
      period_start, period_end, title, dispatcher_name,
      source_filename, status, units_on_duty, units_total,
      summary_notes, raw_payload
    ) VALUES (
      v_enterprise_id,
      p_report->>'report_type',
      (p_report->>'report_date')::date,
      p_report->>'report_time',
      NULLIF(p_report->>'period_start', ''),
      NULLIF(p_report->>'period_end', ''),
      p_report->>'title',
      NULLIF(p_report->>'dispatcher_name', ''),
      NULLIF(p_report->>'source_filename', ''),
      COALESCE(NULLIF(p_report->>'status', ''), 'submitted'),
      NULLIF(p_report->>'units_on_duty', '')::integer,
      NULLIF(p_report->>'units_total', '')::integer,
      NULLIF(p_report->>'summary_notes', ''),
      v_raw_payload
    ) RETURNING id INTO v_report_id;
  END IF;

  INSERT INTO ops_reporting.mprs_indicators (
    report_id, indicator_order, indicator_code, indicator_name,
    daily_count, ytd_count, has_appendix
  )
  SELECT v_report_id,
    (x->>'indicator_order')::integer, x->>'indicator_code', x->>'indicator_name',
    COALESCE((x->>'daily_count')::integer, 0), COALESCE((x->>'ytd_count')::integer, 0),
    COALESCE((x->>'has_appendix')::boolean, false)
  FROM jsonb_array_elements(COALESCE(p_children->'mprs_indicators', '[]'::jsonb)) AS x;

  INSERT INTO ops_reporting.port_statuses (
    report_id, port_name, power_status, power_details,
    incidents_summary, has_incident, operational_mode
  )
  SELECT v_report_id, x->>'port_name', x->>'power_status', x->>'power_details',
    x->>'incidents_summary', COALESCE((x->>'has_incident')::boolean, false), x->>'operational_mode'
  FROM jsonb_array_elements(COALESCE(p_children->'port_statuses', '[]'::jsonb)) AS x;

  INSERT INTO ops_reporting.canal_statuses (
    report_id, canal_name, is_open, status_text, reason
  )
  SELECT v_report_id, x->>'canal_name', COALESCE((x->>'is_open')::boolean, false),
    x->>'status_text', x->>'reason'
  FROM jsonb_array_elements(COALESCE(p_children->'canal_statuses', '[]'::jsonb)) AS x;

  INSERT INTO ops_reporting.security_incidents (
    report_id, enterprise_id, port_or_area, incident_time,
    category, severity, description, resolution, casualties
  )
  SELECT v_report_id, v_enterprise_id, x->>'port_or_area', x->>'incident_time',
    x->>'category', x->>'severity', x->>'description', x->>'resolution',
    COALESCE((x->>'casualties')::integer, 0)
  FROM jsonb_array_elements(COALESCE(p_children->'security_incidents', '[]'::jsonb)) AS x;

  INSERT INTO ops_reporting.audit_events (entity_table, entity_id, action, details)
  VALUES (
    'operational_reports', v_report_id::text,
    CASE WHEN p_is_update THEN 'update' ELSE 'insert' END,
    jsonb_build_object('report_type', p_report->>'report_type', 'report_date', p_report->>'report_date')
  );

  RETURN jsonb_build_object('id', v_report_id);
END;
$$;

-- Сід підприємств
INSERT INTO ops_reporting.enterprises (code, name, short_name, category, description, is_active)
VALUES
  ('MPRS', 'Казенне підприємство «Морська пошуково-рятувальна служба»', 'КП «МПРС»', 'sar',
   'ДМРКЦ та Береговий радіоцентр ГМЗЛБ Морських районів А1, А2.', TRUE),
  ('AMPU', 'Державне підприємство «Адміністрація морських портів України»', 'ДП «АМПУ»', 'port_authority',
   'Моніторинг портів, каналів, енергозабезпечення та НС.', TRUE)
ON CONFLICT (code) DO NOTHING;

-- Білий список пошти: o.akimov@mtu.gov.ua
INSERT INTO ops_reporting.mail_ingest_sources (email_address, label, enterprise_hint, sync_from_date, is_active)
VALUES ('o.akimov@mtu.gov.ua', 'О. Акімов · МТУ', 'auto', '2025-01-01', TRUE)
ON CONFLICT (email_address) DO UPDATE SET is_active = TRUE, updated_at = NOW();

-- Права API
GRANT USAGE ON SCHEMA ops_reporting TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA ops_reporting TO anon, authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ops_reporting TO anon, authenticated;
GRANT EXECUTE ON FUNCTION ops_reporting.save_operational_report(jsonb, boolean, jsonb) TO anon, authenticated;

ALTER DEFAULT PRIVILEGES IN SCHEMA ops_reporting
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA ops_reporting
  GRANT USAGE, SELECT ON SEQUENCES TO anon, authenticated;

-- RLS (дозвіл для anon/authenticated — застосунок використовує publishable key)
DO $$
DECLARE tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY[
    'enterprises','operational_reports','mprs_indicators','port_statuses','canal_statuses',
    'security_incidents','mail_ingest_sources','mail_ingest_logs',
    'projects','project_milestones','project_tasks','project_documents','project_comments',
    'proposals','proposal_comments','proposal_status_history','reporting_schedule','audit_events'
  ]
  LOOP
    EXECUTE format('ALTER TABLE ops_reporting.%I ENABLE ROW LEVEL SECURITY', tbl);
    EXECUTE format('DROP POLICY IF EXISTS allow_all_ops ON ops_reporting.%I', tbl);
    EXECUTE format(
      'CREATE POLICY allow_all_ops ON ops_reporting.%I FOR ALL TO anon, authenticated USING (true) WITH CHECK (true)',
      tbl
    );
  END LOOP;
END $$;

NOTIFY pgrst, 'reload schema';
