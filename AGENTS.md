# ymarket

每日市场恐慌监控。把 5 个市场的恐慌程度压成 **0–100 的历史分位分**，产出
Markdown 日报 + 自包含 HTML 仪表盘 + 一段推到聊天的摘要。

> 本文件只放结构与入口。**行为规则不写在这里**——每条规则必须落在 `tools/*_check.py`
> （可执行、有红绿回归）；这里只登记「哪条规则在哪条闸门」。
> 散文约束等于没有约束：写十句「记得 X」，漏做不会有任何东西报错。

## 四层（三层 + 一份累积状态）

| 层 | 位置 | 谁写 | 手改 | 重建方式 |
|---|---|---|---|---|
| 源 | `src/` | 人 | ✅ | 就是它本身 |
| 生成 | `generated/` | 脚本 | ❌ | `make build` / `make verify-all` |
| 交付 | `deliver/` | `src/daily.py` | ❌ 指纹会红 | `make rebuild` |
| 累积状态 | `state/` | 数据源 | ❌ **删了就没了** | **不可重建** |

`state/` 不在模板的三层里，这是有意的例外：`ymarket.db` 里的 A股 跌停家数、
下跌家数占比、成交额放大只能一天一天往前攒，CBOE 的历史随时能重下，这些补不回来。
例外被 `G6 状态单调性` 明确看守，不是默认放行。

`doc/archive/` 是**非层**：四层之外唯一被允许的常驻目录，放已经退场、
但删掉就说不清某个数字来历的东西（旧源快照、退场的灌库脚本）。
它不被任何代码调用，判据只有一条：**每个条目必须在 `doc/archive/README.md` 里
说明「谁、哪次、为什么留着」**（`G1-L5`）；说不清的就删，别留着等下一个人猜。

布局的唯一答案在 `tools/paths.py`；`src/` 里禁止路径字面量（`G1-L3` 会红）。

## 命令

```bash
make help          # 全部命令
make build         # 重新采集 + 生成交付物（联网，3-5 分钟）
make rebuild       # 不联网重渲染（改样式/文案后用，秒级）
make verify        # 推送前必须过
make verify-all    # 全绿 + 刷新状态基线
```

改东西的正确循环：改 `src/` → `make rebuild` → `make verify`。
需要人拍板的只有口径变更（`make caliber-approve`），日常推送全自动。

## 规则 → 闸门

| # | 规则 | 闸门 | 挂在 |
|---|---|---|---|
| G1 | 四层各就各位、层契据齐全、`src/` 无路径字面量、归档条目必须有交代 | `tools/layout_check.py` | `make readonly` |
| G2 | 权重和=1、key 唯一、算子与数据源可解析、覆盖率基线齐全、流动性项必须有分组、板块项必须声明 type/by/market | `tools/config_check.py` | `make readonly` |
| G3 | 每个市场都有近期观测（源没死成缓存）、`mx:` 退场源不许回来、当天 FAIL 的源必须在交付物里出现 | `tools/freshness_check.py` | `make chain` |
| G4 | 分数覆盖率不低于该市场声明的基线 | `tools/coverage_check.py` | `make chain` |
| G5 | 口径变更必须由人认下（lock 入 git） | `tools/caliber_lock.py` | `make readonly` |
| G6 | 累积状态不许回退、不许掉行 | `tools/state_check.py` | `make chain` |
| G7 | 交付物没被手改（全期）、上游变了必重跑（只判最新一期） | `tools/gen_manifest.py` | `make chain` |
| G8 | 纠正必须交代固化形态 | `tools/corrections_ledger.py` | `make check-ledger` |
| G9 | 库里有估值点，交付物就必须有机会窗落点 | `tools/opportunity_check.py` | `make chain` |
| G10 | 每个市场 PE 必须配 PB 且同源、冻结序列不许被引用（a/c）、有分位就必须标背离（b） | `tools/config_check.py`（a/c）+ `tools/valuation_check.py`（b） | `make readonly` / `make chain` |
| G11 | 板块项必须声明 type/by/market、不许被市场层引用；有序列就必须有落点、背离必须标、序列不许停更 | `tools/config_check.py`（a/c）+ `tools/sector_check.py`（b/d/e） | `make readonly` / `make chain` |
| G12 | 当日快照（不可回溯）缺的交易日必须已在 `src/gaps.yaml` 认下；认下的必须真缺且写清 why/by；声明 `snapshot` 的键不许仍走缓存 | `tools/snapshot_check.py` | `make chain` |

G12 是唯一一条**绝对**判据：G3 问「不太旧」、G4 问「不比自己差」，都对
`state/` 这种不可重建的资产无效——快照漏一天就是永久少一天，而分数照算、
两条闸门照绿。缺口补不回来就登记，说不清来历的登记会被 G12-b2 打回。

新增规则时：写 checker → 挂进上表某一行 → `tools/selftest.py` 加红绿用例 → 本表加一行。

## 纠正的固化路径

agent（或人）犯错被纠正之后，当场四件事：

1. `doc/corrections.md` 记一行（发生了什么 + 固化形态）。
2. 能机械判 → 写/改 checker；判不了 → 写「文档：<落在哪，为什么判不了>」。
3. 挂闸门位置（readonly / chain / verify）。
4. `tools/selftest.py` 加红绿用例。

「写散文是请求，写检查器是强制。」

## 往深看

- `doc/MAP.md` — 工作区地图与**结构债**（债不明写，下个 agent 就当模式照抄）
- `doc/corrections.md` — 纠正账本
- `doc/caliber.lock` — 当前被认下的口径
- `README.md` — 给看数据的人：指标口径、数据源为什么这么选
