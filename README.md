# ymarket — 每日市场恐慌监控

每天跑一次，把 5 个市场的恐慌程度压成 **0–100 的历史分位分**，产出：

- `deliver/<日期>/report.md` — Markdown 日报
- `deliver/<日期>/dashboard.html` — 自包含 HTML 仪表盘（离线可开，不引 CDN）
- `deliver/<日期>/digest.txt` — 推到聊天的那段摘要
- `deliver/latest` — 最新一期的软链

核心原则：**只存原始值，分数是派生物**。任何一天的分都能用库里的历史重算，
不会因为改了权重而丢失可回溯性。

> 工程结构见 [AGENTS.md](AGENTS.md)；工作区地图与结构债见 [doc/MAP.md](doc/MAP.md)。

## 快速开始

```bash
make help          # 全部命令
make build         # 重新采集 + 生成交付物（联网，1-2 分钟）
make rebuild       # 不联网重渲染（改样式/文案后用，秒级）
make verify        # 推送前必须过
make verify-all    # 全绿 + 刷新状态基线
make ingest-valuation  # 灌入 MCP 取回的估值数据（agent 会话里用）
```

估值数据来自 mx-ds-mcp，脚本抓不到：agent 取后存成 `src/backfill/valuation.json`
或临时文件，再 `make ingest-valuation`。

依赖：`requests`、`PyYAML`。Python 3.9+。

**密钥**：把 `FRED_API_KEY=...` 和 `MX_APIKEY=...` 写进仓库根的 `.env`
（已 gitignore，`chmod 600`）。`src/daily.py` 启动时读它，环境变量优先。
缺 key 时对应指标会跳过并标 `SKIP`。

**不需要 mx-ds-mcp**：宏观走东财 EDB 直连（无 key 无额度），
指数 PE/EPS 走妙想 Skills API（MX_APIKEY，按每日调用次数计，与 MCP 积分池分开）。

## 目录

```
AGENTS.md           结构与入口（规则不写在这里，只登记规则挂在哪条闸门）
Makefile            闸门挂载点
src/                源：人写
  metrics.yaml        口径（市场/指标/权重/阈值）—— 改它要 make caliber-approve
  daily.py            入口，唯一会写 deliver/ 的脚本
  ymarket/            {sources,core,report,dashboard}.py
state/              累积状态：不可重建
  ymarket.db          obs(原始值) + scores(每日分)
  cache/ raw/         可重建的缓存与当天快照
generated/          生成：脚本写
  archive/<日期>.csv  每日归档，进 git，可 diff 可审计
  baseline.json       状态单调性基线
deliver/            交付：指纹看守
doc/                corrections.md（纠正账本）/ MAP.md（结构债）/ caliber.lock（口径锁）
tools/              paths.py + 8 条闸门 + selftest
```

## 分数怎么算

```
score = Σ(wᵢ × pctᵢ) / Σ(wᵢ)      # 只用当天有数据的维度，分母就是 coverage
pctᵢ  = 当前值在【过去 756 个交易日】里的百分位（0–100）
```

- `coverage` = 参与计算的权重和。低于该市场 `expect_coverage` 基线 → `make verify` 红。
- `min_obs = 60`：样本不足 60 个观测的指标不出分位（A股 跌停家数等需要先攒）。
- 不插值、不前视：分位窗口只用到当天为止的数据。

状态带：`<40 平静 · 40–60 中性 · 60–75 偏谨慎 · 75–85 紧张 · 85–93 恐慌 · ≥93 极度恐慌`

**跨市场**：`≥3 个市场同时 ≥85 分位` 记为「系统性恐慌」，否则「局部恐慌」或「无共振」；
另有「20 日同向率」看分化还是共振。

## 当前指标与权重

| 市场 | 指标 | 权重 | 源 |
|---|---|---:|---|
| **美股** | VIX | 22% | CBOE |
| | VVIX | 13% | CBOE |
| | SKEW | 13% | CBOE |
| | VIX/VIX3M（期限结构，>1 为倒挂=急性恐慌） | 17% | CBOE |
| | 10Y 已实现波动率 | 12% | FRED（DGS10 计算） |
| | 标普回撤 60 日 | 13% | 东方财富 |
| | 标普 20 日已实现波动率 | 10% | 东方财富 |
| **A股** | 跌停及近跌停家数 | 25% | 东方财富快照 |
| | 下跌家数占比 | 25% | 东方财富快照 |
| | 上证 20 日已实现波动率 | 20% | 东方财富 |
| | 上证回撤 60 日 | 20% | 东方财富 |
| | 成交额放大倍数 | 10% | 东方财富快照 |
| **港股** | 恒指 20 日波动率 / 回撤 60 日 | 50% / 50% | 东方财富 |
| **日股** | 日经 20 日波动率 / 回撤 60 日 | 50% / 50% | 东方财富 |
| **加密** | 恐慌贪婪指数（反向） / BTC 20 日波动率 | 60% / 40% | alternative.me / Kraken |

**估值（第二轴，不进恐慌分）**：沪深300 / 恒生 / 标普500 的 PE(TTM) 历史分位，
自 2019 起月度；外加各自的**股权风险溢价 ERP**（盈利收益率 − 本币无风险利率）。
仪表盘画成「恐慌 × 估值」四象限——恐慌分只说明情绪，不说明价格。

同样 PE 便宜，ERP 可能仍是负的：标普 500 的 PE 在 29 分位（相对自己便宜），
但 4.29% 的盈利收益率减去 4.85% 的美债利率 = −0.56%（相对债券仍贵）。
"贵不贵"和"相对债券值不值"是两个问题，都给出来。

**盈利趋势**：沪深300 EPS(TTM) 同比增速（妙想 Skills API）。注意这是**滞后**指标（实际值），
不是分析师修正广度——MCP 拿不到一致预期，标普/恒生的 EPS 也取不到。

**流动性（方向与前面相反）**：NFCI、隔夜逆回购、美联储准备金（FRED），
中国 M2/M1 同比、剪刀差、制造业 PMI（东财 EDB，226 个月历史）。
看的是「恐慌能持续多久」。
这一节的分位统一成**宽松分位，越高越有利**，与恐慌分的读法相反。

跨资产观察（不并入恐慌分）：10Y 美债收益率（FRED）、黄金、美元指数、美元日元、
新兴市场波指(VXEEM)、高收益债利差。

## 数据源为什么这么选

踩过的坑，别再换回去：

- **Yahoo 的限流是间歇抖动，不是永久失效**。实测同一 URL 连发 8 次 200 占比约 87%；
  更坑的是**模块级 requests.Session 的复用连接会被单独盯上 429**，而新建 session 同一时刻返回 200。
  所以 `fetch_yahoo` 现在是主机轮询（query1/query2 限流互相独立）+ 短间隔多次重试。
  即便如此，能在 FRED/东财拿到的数据就不要再依赖 Yahoo——MOVE 就是这么换掉的。
- **Stooq 已加 JS 挑战**，curl 拿到的是验证页，不可用。
- **Binance 对本机返回 451**（地区限制），BTC 改用 Kraken OHLC。
- **CNN 恐惧贪婪指数有反爬**（`418 I'm a teapot`），不作为源；它的成分你自己都能拿到。
- **CBOE 官方 CSV 是最稳的波动率源**：日更、无 key、VIX 回到 1990。注意要 `-L` 跟随 307。
- **A股跌停家数没有历史接口**，只能每天攒；判"跌停"时按每只股票自己的涨跌幅限制
  （ST 5% / 主板 10% / 创业板科创板 20% / 北交所 30%）而不是固定 -10%。
- **A股快照必须盖"最近交易日"**而不是"今天"，否则周末跑一次会塞进一个幽灵日期污染分位。

## 加指标 / 加市场

只改 `src/metrics.yaml`，然后 `make caliber-diff` 看差异、`make caliber-approve` 认下：

```yaml
markets:
  kr:
    name: 韩股
    expect_coverage: 1.00
    metrics:
      - {key: kr_vol, label: 韩指20日波动率, raw: "em:100.KS11", w: 0.5, transform: {op: vol20}}
      - {key: kr_dd,  label: 韩指回撤60日,   raw: "em:100.KS11", w: 0.5, transform: {op: dd60}}
```

可用变换：`identity` / `ratio` / `vol20` / `dd60` / `breadth` / `amount_amp` / `inv100`。
`w: 0` 表示只入库存史、不计分（helper 指标）。

## 闸门

八条，挂在 `make readonly` / `chain` / `check-ledger` 上，每条都有红绿回归（`make selftest`）：

| # | 判什么 |
|---|---|
| G1 | 四层各就各位、层契据齐全、`src/` 无路径字面量 |
| G2 | 权重和=1、key 唯一、算子与数据源可解析、覆盖率基线齐全 |
| G3 | 每个市场都有近期观测（源没死成缓存） |
| G4 | 分数覆盖率不低于该市场声明的基线 |
| G5 | 口径变更必须由人认下 |
| G6 | 累积状态不许回退、不许掉行 |
| G7 | 交付物没被手改、上游变了必重跑 |
| G8 | 纠正必须交代固化形态 |

## 每日自动化

已注册一个 DSH 定时任务：**工作日 08:00（Asia/Shanghai）** 在新会话里跑一次并把
`deliver/<日期>/digest.txt` 的内容推过来。08:00 这个时点同时拿到 A股昨天收盘和
美股昨天收盘，是晨报最合适的位置。

改时间/关掉：`schedule_list` 找到任务后 `schedule_edit`。

## 已知限制

- A股 的跌停家数、下跌家数占比、成交额放大倍数 **前 60/20 个交易日没有分位**，
  覆盖率 40%（已写进 `expect_coverage` 而不是假装满配）；跑满两个月后要把它改成 0.85。
- 恐慌分是**风险状态仪表，不是买卖信号**。分位高不等于见底，极端情绪可能持续数月。
- 只覆盖 5 个市场；欧洲、新兴市场未纳入（VSTOXX 也在 CBOE CSV 里，加一行即可）。
