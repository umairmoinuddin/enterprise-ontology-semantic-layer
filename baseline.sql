-- Independent recursive SQL baseline over the same trusted facts (SQLite).
WITH RECURSIVE
edges(child, parent) AS (
  SELECT json_extract(value, '$[0]'), json_extract(value, '$[1]') FROM json_each(:edges)
),
walk(order_id, category) AS (
  SELECT CAST(key AS INTEGER), value FROM json_each(:assignments)
  UNION ALL
  SELECT w.order_id, e.parent FROM walk w JOIN edges e ON e.child = w.category
),
matches AS (
  SELECT o.order_id, o.gross_usd - o.refund_usd AS net
  FROM demo_orders o JOIN walk w ON o.order_id = w.order_id
  WHERE o.tenant = :tenant AND w.category = :category
)
SELECT SUM(net), COUNT(*), (SELECT SUM(net) FROM (SELECT DISTINCT order_id, net FROM matches))
FROM matches;
