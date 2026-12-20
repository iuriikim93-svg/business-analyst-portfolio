-- SQLite. Снимки и справочник в этом примере полностью вымышлены.
-- Удаление должно быть подтверждено отдельным признаком.
-- Отсутствие во втором файле требует сверки прав, а не исключения из базы.
WITH pairs AS (
    SELECT b.kind, b.id, b.channel, b.owner AS initial_owner, b.ready,
           f.owner AS current_owner, f.record_state, f.accepted,
           u.role, u.active
    FROM baseline AS b
    LEFT JOIN followup AS f ON f.kind = b.kind AND f.id = b.id
    LEFT JOIN users AS u ON u.owner = f.owner
),
classified AS (
    SELECT *,
        CASE
            WHEN record_state = 'deleted' THEN 'deleted'
            WHEN record_state IS NULL OR record_state <> 'visible' THEN 'unverified'
            WHEN role IS NULL THEN 'unverified'
            WHEN initial_owner = current_owner THEN 'same'
            WHEN active = 1 AND role IN ('manager', 'sales_head') THEN 'sales'
            WHEN role = 'service_account' THEN 'service'
            ELSE 'other'
        END AS outcome
    FROM pairs
)
SELECT kind, id, channel, initial_owner, current_owner, role, outcome,
       CASE WHEN outcome IN ('sales','service','other') THEN 1 ELSE 0 END AS moved,
       CASE WHEN outcome = 'sales' AND role = 'manager' THEN 1 ELSE 0 END AS strict_manager,
       CASE WHEN outcome = 'sales' AND ready = 1 AND accepted = 1 THEN 1 ELSE 0 END AS confirmed,
       CASE WHEN active = 0 THEN 1 ELSE 0 END AS inactive
FROM classified
ORDER BY kind, id;
