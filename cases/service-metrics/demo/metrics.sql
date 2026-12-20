-- Учебный SQLite. Все моменты UTC в едином ISO-формате с точностью до секунды.
-- Правые границы создания исключаются. Момент снимка включён.
-- Сначала сворачиваем события до одной строки на заявку. Иначе размножатся оценки.
WITH journal AS (
    SELECT ticket_id,
           MAX(CASE WHEN kind='first' THEN 1 ELSE 0 END) AS first_bad,
           MAX(CASE WHEN kind='follow' THEN 1 ELSE 0 END) AS follow_bad,
           SUM(CASE WHEN kind='follow' THEN 1 ELSE 0 END) AS repeats
      FROM events
     WHERE happened_at <= :snapshot
     GROUP BY ticket_id
),
cohort AS (
    SELECT t.*,
           CASE WHEN :historic THEN archive_team ELSE current_team END AS team,
           CASE WHEN created_at < :sla_end THEN 1 ELSE 0 END AS in_sla,
           CASE WHEN created_at < :csat_end AND rating IS NOT NULL
                      AND rated_at <= :snapshot AND (:manual=0 OR in_manual=1)
                THEN rating END AS score,
           CASE WHEN substr(created_at,1,10)=:exclude_day THEN 1 ELSE 0 END AS excluded,
           COALESCE(j.first_bad,0) AS f,
           COALESCE(j.follow_bad,0) AS p,
           COALESCE(j.repeats,0) AS repeats
    FROM tickets AS t LEFT JOIN journal AS j USING(ticket_id)
    WHERE created_at >= :start AND created_at < MAX(:sla_end,:csat_end)
      AND created_at <= :snapshot
),
per_ticket AS (
    SELECT *, in_sla * (1-excluded) AS counted,
           CASE WHEN excluded=0 THEN score END AS visible_score
    FROM cohort
    WHERE :team='all' OR team=:team
)
SELECT COUNT(CASE WHEN counted=1 THEN 1 END) AS n,
       COUNT(CASE WHEN counted=1 AND audit_complete=0 THEN 1 END) AS missing,
       COUNT(CASE WHEN counted=1 AND audit_complete=1 AND f=0 THEN 1 END) AS first_ok,
       COUNT(CASE WHEN counted=1 AND audit_complete=1 AND p=0 THEN 1 END) AS follow_ok,
       COUNT(CASE WHEN counted=1 AND audit_complete=1 AND f+p=0 THEN 1 END) AS clean,
       COALESCE(SUM(counted*repeats),0) AS follow_events,
       COUNT(visible_score) AS ratings,
       COUNT(CASE WHEN visible_score IN (4,5) THEN 1 END) AS positive,
       COUNT(CASE WHEN visible_score=5 THEN 1 END) AS fives,
       COUNT(CASE WHEN excluded=1 AND in_sla=1 THEN 1 END) AS excluded_tickets,
       COUNT(CASE WHEN excluded=1 THEN score END) AS excluded_ratings
FROM per_ticket;
