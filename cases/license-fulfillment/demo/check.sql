-- Одна учебная сделка за вызов. Сопоставляем количества только внутри
-- одного назначения и типа. Тестовые метки L01 и L02 не являются ключами.
WITH actual AS (
  SELECT target, edition, COUNT(*) AS units
    FROM linked GROUP BY target, edition
), pairs AS (
  SELECT target, edition FROM expected UNION SELECT target, edition FROM actual
), delta AS (
  SELECT COALESCE(e.units,0)-COALESCE(a.units,0) AS diff
    FROM pairs p LEFT JOIN expected e USING(target,edition)
                 LEFT JOIN actual a USING(target,edition)
), counts AS (
  SELECT (SELECT COALESCE(SUM(units),0) FROM expected) AS expected,
         (SELECT COUNT(*) FROM linked) AS found,
         (SELECT COUNT(*)-COUNT(DISTINCT id) FROM linked) AS duplicates,
         COALESCE(SUM(MAX(diff,0)),0) AS missing,
         COALESCE(SUM(MAX(-diff,0)),0) AS extra
    FROM delta
)
SELECT *, CASE
  WHEN expected=0 OR missing+extra+duplicates>0 OR :product_ok=0
       OR :code_ok=0 OR :known=0 THEN 'stop'
  WHEN :warn=1 AND :decision='no' THEN 'cancel'
  WHEN :warn=1 AND :decision<>'yes' THEN 'wait'
  ELSE 'ready'
END AS status FROM counts;
