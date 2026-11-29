# 工作区地图

## 一句话

每天抓 5 个市场的行情/情绪指标 → 算历史分位 → 合成 0–100 恐慌分 → 出 Markdown
日报 + HTML 仪表盘 + 聊天摘要。数据源分散在 CBOE、东方财富、Kraken、Yahoo、
alternative.me、FRED（可选）。

## 数据流

```
sources.collect()          state/cache/  (每个序列一份，源挂了降级到这里)
      │                    state/raw/    (当天快照 + 每个源的 status，排查用)
      ▼
core.build_metrics()       变换：ratio / vol20 / dd60 / breadth / amount_amp / inv100
      ▼
state/ymarket.db obs       长格式 (date, metric, value)
      ▼
core.score_all()           滚动 756 日分位 → 加权 → 每市场一个分
      ▼
state/ymarket.db scores    (date, market, score, coverage)
      ▼
report / dashboard         deliver/<date>/{report.md, dashboard.html, digest.txt}
                           generated/archive/<date>.csv（进 git）
```

## 每个文件为什么在这儿

| 位置 | 归层 | 理由 |
|---|---|---|
| `src/metrics.yaml` | 源 | 口径是人定的判断，不是生成物 |
| `src/ymarket/*.py` | 源 | 逻辑 |
| `state/ymarket.db` | 累积状态 | 只能往前攒，删了补不回来 |
| `generated/archive/` | 生成 | 脚本写，可 diff，用来审计"昨天那个数是多少" |
| `generated/baseline.json` | 生成 | G6 的对照物，只在 verify-all 末尾刷新 |
| `deliver/<date>/` | 交付 | 推出去的那一份，指纹看守 |
| `doc/caliber.lock` | 文档（承诺） | 谁在哪天认下了哪一版口径 |

## 结构债（明写，别装作没有）

1. **`state/` 是模板之外的第四层。** 模板只认 src/generated/deliver。这里多一层
   是因为 `ymarket.db` 既不是源（不是人写的）也不是生成（不能重建）。代价是：
   每个新人都要理解第四层的语义，而 `layout_check` 只检查它存在、有契据。
   缓解：`state/README.md` 写清了它为什么不可重建；`G6` 专门看守。

2. **A股 的三个维度现在没有分位。** 跌停家数、下跌家数占比、成交额放大倍数
   没有历史接口，只能每天攒；`expect_coverage: 0.40` 就是把这件事写成常量。
   等累计满 60 个交易日（约 2026-03 中），要把 `expect_coverage` 改到 `0.85`
   并跑 `make caliber-approve`。**这是个会过期的基线**，不主动维护就会永远低估。

3. **MOVE 和 10Y 依赖 Yahoo，本机被限流。** 每次跑都在 429，靠磁盘缓存降级，
   美股 coverage 从 1.00 掉到 0.88。`coverage_warn_gap` 只有 0.005，所以
   `make chain` 会给一条 warn 而不是 error。真正的解是换源（ICE 数据要授权），
   暂时接受。

4. **`generated/archive/` 不进指纹。** 只有 `deliver/` 被 G7 看守。理由是归档是
   数据流不是交付物，每天覆盖；代价是归档被手改不会立刻红，只能靠 git diff 发现。

5. **`G7` 的上游不含 `state/ymarket.db`。** 库每次运行都变，纳进指纹会天天误报。
   代价：库变了但没重跑交付物，`G7` 看不出来。这是有意的取舍，写在这里是为了
   下一个人知道"这半边没被覆盖"，而不是以为它被覆盖了。

6. **口径锁只锁 `metrics.yaml` 的结构。** 改了 `report.py` 的评分公式（比如把
   加权平均改成几何平均），`G5` 不会红。字面意义上的"口径"比 yaml 大。
   缓解：评分公式改动属于代码变更，会触发 `G7` 的"上游变了"并要求重跑。

7. **信用利差只进观察区，没进美股分数。** 它是区分「股市调整」和「系统性危机」最有效的
   一维，但当前权重表里没有它——加维度会改口径，需要人签字（`make caliber-approve`）。
   2026-11-29 的 HY OAS 已在 98 分位，美股分数里完全看不到这件事，这是当前最大的分析缺口。

8. **仪表盘不再画「市场 × 指标」的网格。** 各市场指标不同构（5 个市场共 19 个维度，
   并集 16 列却只填满 14 格），网格必然 80% 空单元格，读起来像渲染坏了。现在换成
   点阵图：一行一个市场、横轴是历史分位、颜色是维度族。**别再改回矩阵**——
   稀疏不是布局问题，是数据形状问题。

9. **估值数据只能由 agent 经 MCP 取，脚本抓不到。** `mx-ds-mcp` 是会话级工具，
   `src/daily.py` 是纯脚本。所以形成两段式：agent 取数 → `tools/ingest_valuation.py`
   写 `state/` → `daily.py` 读库算分位。代价是**日报的估值部分不会自己更新**，
   靠 G3 的 mx 分支提醒（45 天 warn / 90 天 error）。若哪天有了 HTTP 直连源，
   这一段可以收回到 `sources.py`。

10. **估值的分位窗口是「自 2019 起的月度 PE」而不是 756 个交易日。** 估值是月度数据，
    756 日窗口只取到约 36 个月度点，太短；实际取的是全量历史（95 个点）。
    这意味着随着时间推移，早期样本的权重会慢慢稀释，分位会轻微漂移。
    这是有意的取舍：宁可窗口自然增长，也不要一个恒定的 4 年短窗口
    （4 年窗口会把「刚从泡沫回落」误判成「历史低位」——标普 23.3 在 4 年窗口是 6 分位，
    在 7 年窗口是 29 分位）。

11. **ERP（股权风险溢价）还没做。** 它需要中国 10Y 的历史序列，而 FRED 的
    `IRLTLT01CNM156N` 返回 400（已下架/改名）。目前四象限纵轴用的是 PE 分位，
    能回答「贵不贵」，回答不了「相对债券值不值」。要做的话，走 MCP 取中国 10Y
    月度序列，和估值一样灌进来。

## 已知不做的事

- 不做 backfill：`sources.py` 只取源能给的，不猜历史。
- 不做盘中实时：这是一份收盘后的日报，不是 ticker。
- 不做通知分级：只有"发"和"不发"，没有 P0/P1。
