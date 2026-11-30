# src/ —— 源层

**谁写**：人（或经人确认的改动）。

**这里有什么**：

| 文件 | 作用 |
|---|---|
| `metrics.yaml` | 口径：市场、指标、权重、分位窗口、覆盖率基线、背离阈值。**改它要跑 `make caliber-approve`** |
| `sectors.yaml` | 横截面（宽基 21 / 行业 24 / 策略红利 18）。**不进口径锁**——它不进恐慌分、不进机会窗排序键 |
| `daily.py` | 每日入口，唯一会写 `deliver/` 的脚本 |
| `ymarket/sources.py` | 采集层：一个函数拿一个序列，失败降级到磁盘缓存 |
| `ymarket/core.py` | 存储 + 变换 + 滚动分位 + 评分 + 跨市场判定 |
| `ymarket/report.py` | Markdown 日报 + 聊天摘要 |
| `ymarket/dashboard.py` | 自包含 HTML 仪表盘 |
| `ymarket/sectors.py` | 板块 / 宽基横截面：主看指标、四档、PE−PB 背离 |

**手改了会怎样**：这是源，随便改。但改完必须 `make rebuild` 让交付物跟上，
否则 `G7` 会报「上游变了没重跑」。

**这里禁止的**：路径字面量。`open("deliver/x.md")` 这类写法会被 `G1-L3` 拦下——
路径只能从 `tools/paths.py` 取。

**重建**：不需要重建，它就是本体。
