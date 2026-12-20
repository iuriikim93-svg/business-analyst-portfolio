-- Учебный журнал. Моменты заданы в минутах от начала первого дня.
-- :scope='external' воспроизводит старую ошибку только для сравнения.
WITH grouped AS (
  SELECT entry_id, MAX(finish_min) AS finished,
         MAX(CASE WHEN :scope='all' OR kind='external' THEN answered ELSE 0 END) AS received
    FROM legs GROUP BY entry_id
  HAVING MAX(kind='external')=1
), terminal AS (
  SELECT entry_id, contact, stage,
         ROW_NUMBER() OVER (PARTITION BY entry_id ORDER BY finish_min DESC, leg_id DESC) AS seq
    FROM legs WHERE kind='external'
), calls AS (
  SELECT g.*, t.contact, t.stage,
         (g.received=0 AND g.finished+:window_min<=:cutoff) AS eligible
    FROM grouped g JOIN terminal t ON t.entry_id=g.entry_id AND t.seq=1
), matches AS (
  SELECT c.entry_id, o.out_id, o.answered
    FROM calls c JOIN outgoing o ON o.contact=c.contact AND c.contact<>''
   WHERE c.eligible=1 AND o.start_min>c.finished AND o.start_min<=c.finished+:window_min
), summary AS (
  SELECT COUNT(*) AS incoming, SUM(received) AS received,
         SUM(received=0) AS missed,
         SUM(received=0 AND stage='menu') AS menu,
         SUM(received=0 AND stage='queue') AS queue,
         SUM(received=0 AND stage='ring') AS ring,
         SUM(eligible) AS eligible
    FROM calls
)
SELECT s.*,
       (SELECT COUNT(DISTINCT entry_id) FROM matches) AS matched,
       (SELECT COUNT(DISTINCT entry_id) FROM matches WHERE answered=1) AS matched_answer,
       (SELECT COUNT(DISTINCT out_id) FROM matches) AS out_calls,
       (SELECT COUNT(DISTINCT out_id) FROM matches WHERE answered=1) AS out_answer
FROM summary s;
