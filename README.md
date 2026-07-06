# 实时可视化与数据分析示例（从 0 开始)

概述
- 单实例示例：Binance trade 流 → FastAPI 写入 Postgres → WebSocket 推送前端 → /api/ohlc 提供按分钟聚合
- 适合把数据“规整后用于分析”：包含原始表、示例聚合 SQL、Notebook 分析脚本

快速启动（步骤)
1. 复制 .env.example 为 .env： `cp .env.example .env`
2. 构建并启动服务：
   `docker compose up --build`
3. 打开浏览器访问： `http://localhost:8000`

分析流程建议
- 原始数据保留在 ticks_raw（不可变），raw 字段保存原始 JSON 消息
- 对于分析常用的按分钟聚合，可使用物化视图 mv_minute_ohlc 或在 Notebook 中调用 /api/ohlc
- 使用 notebooks/analysis.py 中的代码在 Jupyter 中做交互式分析

后续扩展（建议)
- 若数据量增长：启用 TimescaleDB（hypertable + continuous aggregate）或设置分区（按日/月)
- 多实例广播：引入 Redis Pub/Sub 或使用 Postgres LISTEN/NOTIFY
- 数据保留：对原始 ticks_raw 设置分区或定期清理，保留最近 N 天原始并长期保留聚合数据
