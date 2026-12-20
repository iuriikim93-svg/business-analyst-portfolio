-- Учебный SQLite. Карточка входит в утверждённый набор ровно один раз.
-- Сверка в обе стороны нужна, даже если объём и средний балл совпали.
WITH stats AS (
    SELECT (SELECT COUNT(*) FROM approved) AS a_n,
           (SELECT SUM(score) FROM approved) AS a_sum,
           (SELECT COUNT(*) FROM summary) AS s_n,
           (SELECT SUM(score) FROM summary) AS s_sum,
           (SELECT COUNT(*) FROM approved a
               WHERE NOT EXISTS (SELECT 1 FROM summary s WHERE s.id=a.id)) AS missing,
           (SELECT COUNT(*) FROM summary s
               WHERE NOT EXISTS (SELECT 1 FROM approved a WHERE a.id=s.id)) AS extra,
           (SELECT COUNT(*)-COUNT(DISTINCT id) FROM summary) AS duplicates,
           (SELECT COUNT(*) FROM summary s JOIN approved a ON s.id=a.id
               WHERE s.score<>a.score) AS changed
)
SELECT *, CASE WHEN a_n>0 AND missing+extra+duplicates+changed=0
                       AND a_n=s_n AND a_sum=s_sum THEN 1 ELSE 0 END AS can_send
FROM stats;
