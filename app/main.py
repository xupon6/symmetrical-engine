# app/main.py
import os
import asyncio
import json
import datetime
from typing import Set

import asyncpg
import websockets
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:example@localhost:5432/realtime")
BINANCE_WS = os.getenv("BINANCE_WS", "wss://stream.binance.com:9443/ws/btcusdt@trade")
SYMBOL = os.getenv("BINANCE_SYMBOL", "BTCUSDT")

app = FastAPI()
app.mount("/static", StaticFiles(directory="templates"), name="static")

db_pool: asyncpg.pool.Pool | None = None
clients: Set[WebSocket] = set()

async def broadcast(msg: str):
    dead = []
    for ws in set(clients):
        try:
            await ws.send_text(msg)
        except Exception:
            dead.append(ws)
    for ws in dead:
        clients.discard(ws)

async def write_tick(conn: asyncpg.Connection, symbol: str, ts: datetime.datetime, price: float, volume: float, raw: dict):
    await conn.execute(
        "INSERT INTO ticks_raw(symbol, ts, price, volume, raw) VALUES($1, $2, $3, $4, $5)",
        symbol, ts, price, volume, json.dumps(raw)
    )

async def binance_consumer():
    global db_pool
    while True:
        try:
            async with websockets.connect(BINANCE_WS, ping_interval=20) as ws_conn:
                async for raw in ws_conn:
                    try:
                        d = json.loads(raw)
                        ts = datetime.datetime.utcfromtimestamp(d.get("T", 0) / 1000.0).replace(tzinfo=datetime.timezone.utc)
                        price = float(d.get("p", 0))
                        vol = float(d.get("q", 0))
                        # write into db
                        async with db_pool.acquire() as conn:
                            await write_tick(conn, SYMBOL, ts, price, vol, d)
                        payload = json.dumps({"symbol": SYMBOL, "ts": ts.isoformat(), "price": price, "volume": vol})
                        await broadcast(payload)
                    except Exception:
                        continue
        except Exception:
            await asyncio.sleep(2)
            continue

async def init_db():
    async with db_pool.acquire() as conn:
        # create table ticks_raw if not exists
        await conn.execute("""
        CREATE TABLE IF NOT EXISTS ticks_raw (
            id BIGSERIAL PRIMARY KEY,
            symbol TEXT NOT NULL,
            ts TIMESTAMPTZ NOT NULL,
            price NUMERIC NOT NULL,
            volume NUMERIC DEFAULT 0,
            raw JSONB DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_ticks_raw_symbol_ts ON ticks_raw(symbol, ts DESC);
        """)
        # optional: create materialized view placeholder if needed (refresh manually)

@app.on_event("startup")
async def startup():
    global db_pool
    db_pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=10)
    await init_db()
    asyncio.create_task(binance_consumer())

@app.on_event("shutdown")
async def shutdown():
    global db_pool
    if db_pool:
        await db_pool.close()

@app.get("/", response_class=HTMLResponse)
async def index():
    with open("templates/index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    try:
        while True:
            await asyncio.sleep(3600)
    except WebSocketDisconnect:
        clients.discard(ws)
    finally:
        clients.discard(ws)

@app.get("/api/ohlc")
async def ohlc(symbol: str = Query(SYMBOL), minutes: int = Query(30)):
    q = """
    WITH minutes AS (
      SELECT generate_series(
        date_trunc('minute', now() - ($2 || ' minutes')::interval),
        date_trunc('minute', now()),
        '1 minute'
      ) AS minute
    )
    SELECT m.minute,
      t_open.price AS open,
      t_highlow.high AS high,
      t_highlow.low AS low,
      t_close.price AS close,
      COALESCE(agg.volume, 0) AS volume
    FROM minutes m
    LEFT JOIN LATERAL (
      SELECT price FROM ticks_raw t2
      WHERE t2.symbol = $1 AND date_trunc('minute', t2.ts) = m.minute
      ORDER BY t2.ts ASC LIMIT 1
    ) t_open ON true
    LEFT JOIN LATERAL (
      SELECT price FROM ticks_raw t2
      WHERE t2.symbol = $1 AND date_trunc('minute', t2.ts) = m.minute
      ORDER BY t2.ts DESC LIMIT 1
    ) t_close ON true
    LEFT JOIN LATERAL (
      SELECT MAX(price) AS high, MIN(price) AS low FROM ticks_raw t2
      WHERE t2.symbol = $1 AND date_trunc('minute', t2.ts) = m.minute
    ) t_highlow ON true
    LEFT JOIN LATERAL (
      SELECT SUM(volume) AS volume FROM ticks_raw t2
      WHERE t2.symbol = $1 AND date_trunc('minute', t2.ts) = m.minute
    ) agg ON true
    ORDER BY m.minute;
    """
    async with db_pool.acquire() as conn:
        rows = await conn.fetch(q, symbol, minutes)
        out = []
        for r in rows:
            out.append({
                "minute": r["minute"].isoformat() if r["minute"] else None,
                "open": float(r["open"]) if r["open"] is not None else None,
                "high": float(r["high"]) if r["high"] is not None else None,
                "low": float(r["low"]) if r["low"] is not None else None,
                "close": float(r["close"]) if r["close"] is not None else None,
                "volume": float(r["volume"]) if r["volume"] is not None else 0.0
            })
        return out
