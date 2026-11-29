# src/ —— 源层

**谁写**：人（或经人确认的改动）。

**这里有什么**：

| 文件 | 作用 |
|---|---|
| `metrics.yaml` | 口径：市场、指标、权重、分位窗口、覆盖率基线。**改它要跑 `make caliber-approve`** |
| `backfill/valuation.json` | 估值历史快照（mx-ds-mcp 取回，2019 起月度 PE）。脚本抓不到 MCP，所以由 `tools/ingest_valuation.py` 灌库 |
| `daily.py` | 每日入口，唯一会写 `deliver/` 的脚本 |
| `ymarket/sources.py` | 采集层：一个函数拿一个序列，失败降级到磁盘缓存 |
| `ymarket/core.py` | 存储 + 变换 + 滚动分位 + 评分 + 跨市场判定 |
| `ymarket/report.py` | Markdown 日报 + 聊天摘要 |
| `ymarket/dashboard.py` | 自包含 HTML 仪表盘 |

**手改了会怎样**：这是源，随便改。但改完必须 `make rebuild` 让交付物跟上，
否则 `G7` 会报「上游变了没重跑」。

**这里禁止的**：路径字面量。`open("deliver/x.md")` 这类写法会被 `G1-L3` 拦下——
路径只能从 `tools/paths.py` 取。

**重建**：不需要重建，它就是本体。
