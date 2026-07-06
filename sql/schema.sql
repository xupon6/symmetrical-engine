-- sql/schema.sql: (可手动执行或由后端自动创建)
CREATE TABLE IF NOT EXISTS ticks_raw (
  id BIGSERIAL PRIMARY KEY,
  symbol TEXT NOT NULL,
  ts TIMESTAMPTZ NOT NULL,
  price NUMERIC NOT NULL,
  volume NUMERIC DEFAULT 0,
  raw JSONB DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_ticks_raw_symbol_ts ON ticks_raw(symbol, ts DESC);

-- 示例：物化视图（可按需创建并定期刷新)
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_minute_ohlc AS
SELECT date_trunc('minute', ts) AS minute,
       symbol,
       (ARRAY_AGG(price ORDER BY ts))[1] AS open,
       MAX(price) AS high,
       MIN(price) AS low,
       (ARRAY_AGG(price ORDER BY ts DESC))[1] AS close,
       SUM(volume) AS volume
FROM ticks_raw
GROUP BY date_trunc('minute', ts), symbol;
