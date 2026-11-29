# generated/ —— 生成层

**谁写**：脚本。第一个人手改它的时候，这层就废了。

**这里有什么**：

| 文件 | 谁写 | 作用 |
|---|---|---|
| `archive/YYYY-MM-DD.csv` | `src/daily.py` | 每日归档：当天所有指标值 + 各市场分数 + 覆盖率。进 git，可 diff 可审计 |
| `baseline.json` | `make verify-all` | 状态单调性基线（`G6` 的对照物）。**只在全部闸门通过后刷新** |

**手改了会怎样**：`archive/` 不进指纹（它是数据不是交付物），手改不会立刻红，
但下一期会覆盖它，且 git 历史会留下你改过的痕迹。`baseline.json` 被手改等于
把 `G6` 的眼睛蒙上——降低基线就能掩盖一次数据丢失。

**重建**：`archive/` 由 `make build` 重出当天那一份；历史归档只能靠 git。
`baseline.json` 由 `make verify-all` 刷新。

**为什么归档进 git**：`state/ymarket.db` 是二进制、不便 diff、体积大。每日 CSV
是有损的（只存当天值），但它让"昨天某个指标到底是多少"可以 `git log -p` 查，
而且 30 行/天，一年不到 1MB。
