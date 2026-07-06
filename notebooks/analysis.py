# notebooks/analysis.py
# 可在 JupyterLab/Notebook 中把以下代码分成多个 cell 运行，用于拉取聚合数据并可视化
import pandas as pd
from sqlalchemy import create_engine
import plotly.express as px
import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:example@localhost:5432/realtime")
engine = create_engine(DATABASE_URL)

# 1) 读取最近 120 分钟的按分钟 OHLC（如果你启用了 mv_minute_ohlc）
sql = """
SELECT minute, open, high, low, close, volume
FROM mv_minute_ohlc
WHERE symbol = 'BTCUSDT' AND minute >= now() - interval '120 minutes'
ORDER BY minute;
"""
try:
    df = pd.read_sql(sql, engine, parse_dates=['minute'])
except Exception:
    # 如果没有物化视图，调用后端 API 获取
    import requests
    r = requests.get("http://localhost:8000/api/ohlc?minutes=120")
    data = r.json()
    df = pd.DataFrame(data)
    df['minute'] = pd.to_datetime(df['minute'])

print(df.head())

# 2) 绘制收盘价与 5/15 分钟均线
df['ma5'] = df['close'].rolling(5).mean()
df['ma15'] = df['close'].rolling(15).mean()
fig = px.line(df, x='minute', y=['close','ma5','ma15'], labels={'value':'price','minute':'time'}, title='收盘价与均线')
fig.show()

# 3) 计算 VWAP 最近 15 分钟（直接用 SQL)
sql_vwap = """
SELECT SUM(price*volume) / NULLIF(SUM(volume),0) AS vwap, SUM(volume) AS volume
FROM ticks_raw
WHERE symbol='BTCUSDT' AND ts >= now() - interval '15 minutes';
"""
v = pd.read_sql(sql_vwap, engine)
print("VWAP 15min:", v.to_dict(orient='records'))
