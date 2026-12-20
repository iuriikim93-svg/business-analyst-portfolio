-- Учебный протокол SQLite. NULL представляет неизвестное условие или наблюдение.
-- Известный отрицательный результат записывается явно, например 'no'.
WITH trace AS (
    SELECT item, CASE
        WHEN desired IS NULL OR observed IS NULL THEN 'open'
        WHEN desired = observed THEN 'pass'
        ELSE 'fail' END AS outcome
    FROM checks
), totals AS (
    SELECT COUNT(*) AS planned,
           COUNT(CASE WHEN outcome <> 'open' THEN 1 END) AS tested,
           COUNT(CASE WHEN outcome = 'open' THEN 1 END) AS unverified,
           COUNT(CASE WHEN outcome = 'pass' THEN 1 END) AS passed,
           COUNT(CASE WHEN outcome = 'fail' THEN 1 END) AS failed
    FROM trace
)
SELECT *, CASE
    WHEN failed > 0 THEN 'fail'
    WHEN unverified > 0 OR planned = 0 THEN 'open'
    ELSE 'pass' END AS status
FROM totals;
