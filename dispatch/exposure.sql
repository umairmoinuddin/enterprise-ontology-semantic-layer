-- The input is one row per physical proof path. One priced line may have
-- multiple proofs. Equal-priced lines must still count separately.
WITH lines AS (
  SELECT DISTINCT line, shipment, state, usd FROM proofs
)
SELECT shipment, state, SUM(usd), COUNT(*)
FROM lines GROUP BY shipment, state ORDER BY shipment
