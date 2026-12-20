-- PostgreSQL. В psql запустите из каталога demo через psql -f audit.sql
-- Для проверки достаточно временной таблицы и временного представления.
\set ON_ERROR_STOP on
BEGIN;
CREATE TEMP TABLE dialogs (
  ticket text PRIMARY KEY, line text NOT NULL CHECK (line IN ('A','B')),
  topic text NOT NULL, route text NOT NULL CHECK (route IN ('reply','rule','request','unknown')),
  assigned_line text CHECK (assigned_line IN ('A','B')),
  assignments int NOT NULL CHECK (assignments IN (0,1,2)),
  notice int NOT NULL CHECK (notice IN (0,1)), accepted int NOT NULL CHECK (accepted IN (0,1)),
  outcome text NOT NULL CHECK (outcome IN ('yes','no','unknown')),
  CHECK ((assignments = 0) = (assigned_line IS NULL)),
  CHECK (assignments > 0 OR (notice=0 AND accepted=0)),
  CHECK (route <> 'reply' OR assignments = 0)
);
\copy dialogs FROM 'dialogs.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
CREATE TEMP VIEW audit AS
SELECT d.*, CASE
  WHEN route = 'reply' THEN 'reply'
  WHEN assignments = 0 THEN 'missing'
  WHEN assigned_line <> line THEN 'wrong'
  WHEN assignments > 1 THEN 'duplicate'
  WHEN notice = 0 THEN 'silent'
  WHEN accepted = 0 THEN 'waiting'
  ELSE 'accepted' END AS status
FROM dialogs d;
SELECT coalesce(line,'AB') AS segment, count(*) AS total,
  count(*) FILTER (WHERE route IN ('reply','rule')) AS reported_closed,
  count(*) FILTER (WHERE route = 'reply') AS no_transfer,
  count(*) FILTER (WHERE route <> 'reply') AS transfer_required,
  count(*) FILTER (WHERE status='accepted') AS passed_handoff,
  count(*) FILTER (WHERE route='reply' AND outcome='yes') AS confirmed
FROM audit GROUP BY GROUPING SETS ((line),()) ORDER BY 1;
SELECT ticket,status,outcome FROM audit WHERE status NOT IN ('reply','accepted') ORDER BY ticket;
ROLLBACK;
