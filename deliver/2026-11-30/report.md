# 市场恐慌监控 · 2026-11-30

> **局部恐慌** — 各市场恐慌分均值 85，最高 96；5 个市场有分，2 个 ≥85 分位。
> 近 20 日各市场恐慌分变化同向率 **100%**（共振明显）。
> 数据截至：美股 11-27 · A股 11-30 · 港股 11-30 · 日股 11-30 · 加密 11-30

## 一、分市场

| 市场 | 恐慌分 | 状态 | 覆盖权重 | 主导维度 |
|---|---:|---|---:|---|
| 美股 | 82 | 🟠 紧张 | 100% | VIX 92 · VIX/VIX3M 92 |
| A股 | 87 | 🔴 恐慌 | 40% ⚠️ | 上证20日波动率 87 · 上证回撤60日 87 |
| 港股 | 80 | 🟠 紧张 | 100% | 恒指回撤60日 81 · 恒指20日波动率 79 |
| 日股 | 96 | 🟥 极度恐慌 | 100% | 日经回撤60日 97 · 日经20日波动率 94 |
| 加密 | 79 | 🟠 紧张 | 100% | 恐慌贪婪(反向) 83 · BTC20日波动率 73 |

## 二、维度分位（0–100，越高越恐慌）

| 市场 | 维度分位 |
|---|---|
| 美股 | VIX **92** · VVIX 81 · SKEW 51 · VIX/VIX3M **92** · 10Y已实现波动率 59 · 标普回撤60日 **93** · 标普20日波动率 **97** |
| A股 | 上证20日波动率 **87** · 上证回撤60日 **87** |
| 港股 | 恒指20日波动率 79 · 恒指回撤60日 81 |
| 日股 | 日经20日波动率 **94** · 日经回撤60日 **97** |
| 加密 | 恐慌贪婪(反向) 83 · BTC20日波动率 73 |

## 三、跨市场

- **≥85 分位**：A股、日股
- **≥60 分位**：美股、A股、港股、日股、加密

## 四、估值 × 恐慌

| 市场 | 恐慌分 | PE(TTM) | 估值分位 | 风险溢价 | 所在象限 |
|---|---:|---:|---:|---:|---|
| A股 | 87 | 13.73 | **73** | — | 恐慌 · 偏贵（最差） |
| 港股 | 80 | 10.08 | **50** | +5.07%（23） | 恐慌 · 偏贵（最差） |
| 美股 | 82 | 23.33 | **30** | -0.56%（36） | 恐慌 · 偏便宜（机会） |

> 同样是「恐慌」，估值分位却横跨 30–73。恐慌分只说明市场情绪，不说明价格合不合适——这两个轴要分开看。

> 分位基于该市场自 2019 起的月度 PE 历史（约 95 个点）。估值与恐慌正交，**不进恐慌分**；它回答「贵不贵」，不回答「会不会跌」。风险溢价 = 盈利收益率(100/PE) − 本币无风险利率（A股 用中债，港股/美股 用美债），括号内是它的历史分位——越高越便宜。

### 机会窗

> 流动性整体**偏紧**（5/7 项在紧侧）：折价可能继续扩大，兑现要等。

| 市场 | 恐慌分 | 估值分位 | ERP（分位） | 盈利同比 | 机会窗 | 判定 | 逐市场条件 |
|---|---:|---:|---:|---:|---:|---|---|
| 美股 | 82 | 30 | -0.56%（36） | — | 76 | 机会区 | ERP -0.56%（36 分位）：相对债券的补偿偏薄 |
| 港股 | 80 | 50 | +5.07%（23） | — | 65 | 陷阱区 | ERP +5.07%（23 分位）：相对债券的补偿偏薄 |
| A股 | 87 | 73 | — | -1.2% | 57 | 陷阱区 | 盈利同比 -1.2%（50 分位，中位附近）：不构成方向证据 |

> **机会区 1 个：美股**

> 机会窗 = 0.5×恐慌分 + 0.5×(100−估值分位)，**只用来排序**，没有回测过，也不是收益预测。它刻意不含流动性与盈利——那两项决定「能不能兑现」，所以单列成兑现条件（流动性：偏紧）。判定用「恐慌 ≥60 / 估值分位 <50」切四区：机会（恐慌且便宜）、陷阱（恐慌但贵）、等待（便宜但没人怕）、回避（又贵又不慌）。

> 「美股」在什么条件下会失效：估值分位回到 50 上方（价格修复完成）；ERP 分位掉到 25 以下（相对债券失去补偿）。

## 五、流动性

看的是「恐慌能持续多久」，不是「有多怕」。方向已统一成**越宽松越靠右**。

### 美元 — 偏紧（0 宽松 / 2 偏紧 / 共 3 项）

| 指标 | 最新 | 较上期 | 宽松分位 | 状态 | 窗口 | 数据日 |
|---|---:|---:|---:|---|---|---|
| 芝加哥金融条件NFCI | -0.44 | +0.01 | 48 | 中性 | 1年 | 2026-11-20 |
| 隔夜逆回购RRP（十亿美元） | 0.35 | +0.05 | 7 | 偏紧 | 3年 | 2026-11-27 |
| 美联储准备金（百万美元） | 2,963,667 | -15,989.00 | 10 | 偏紧 | 1年 | 2026-11-25 |

### 中国 — 偏紧（0 宽松 / 3 偏紧 / 共 4 项）

| 指标 | 最新 | 较上期 | 宽松分位 | 状态 | 窗口 | 数据日 |
|---|---:|---:|---:|---|---|---|
| 中国M2同比 | 7.10 | -0.10 | 4 | 偏紧 | 226点 | 2026-10 |
| 中国M1同比 | 4.40 | +1.20 | 29 | 偏紧 | 226点 | 2026-10 |
| 中国M2-M1剪刀差 | 2.70 | -1.30 | 66 | 中性 | 226点 | 2026-10 |
| 中国制造业PMI | 49.40 | +0.10 | 20 | 偏紧 | 227点 | 2026-11 |

> 这一节的分位都已统一成「**宽松分位**」：越高越有利于风险资产，与上面几节的读法正好相反（那边是越高越危险）。NFCI 低位=宽松、剪刀差收窄=钱在活化，这两项做了翻转；RRP 见底与准备金下降本身就是收紧，按原值算。「窗口」短于 1 年的项，分位只在很短的样本里比较，只能看方向不能看绝对高低。

> **两组不能加总。** 美元侧是融资条件与美联储资产负债表（周度、全球风险资产的分母），中国侧是货币信用与景气（月度、约滞后一个月）。两边的「偏紧」不是同一件事：一个说全球美元融资的边际，一个说人民币信用能不能变成盈利。「共 N 项」只是计数，不是打分。

## 六、板块机会（候选池，不进恐慌分）

> 共 42 个板块，低估 17 个（盈利谷底型 12、盈利高位型 5）。窗口 10年/6年/8年（周频原始序列，分位由我们自己算，没用上游算好的）。

| 板块 | 市场 | 类型 | 主看 | 分位 | 档 | ROE | 股息率 | 背离 | 数据日 |
|---|---|---|---|---:|---|---:|---:|---|---|
| 中国互联 | 中概 | 成长 | PE 14.35 | 0 | 低估 | 11.7% | 1.37% | 口径一致 | 2026-11-27 |
| 中概互联50 | 中概 | 成长 | PE 13.04 | 0 | 低估 | 12.8% | 1.29% | 口径一致 | 2026-11-30 |
| 新经济 | 港股 | 成长 | PE 17.66 | 1 | 低估 | 12.0% | 1.28% | 口径一致 | 2026-11-27 |
| 基本面60 | A股 | 红利 | PB 1.74 | 2 | 低估 | 9.2% | 3.09% | 盈利谷底型（+33） | 2026-11-30 |
| 恒生科技 | 港股 | 成长 | PE 17.01 | 2 | 低估 | 11.0% | 1.25% | 口径一致 | 2026-11-30 |
| 证券公司 | A股 | 金融 | PB 1.14 | 3 | 低估 | 9.4% | 2.38% | 口径一致 | 2026-11-30 |
| 消费红利 | A股 | 消费 | PB 3.70 | 6 | 低估 | 16.7% | 4.11% | 口径一致 | 2026-11-30 |
| 国证地产 | A股 | 周期 | PB 0.71 | 8 | 低估 | — | 1.33% | — | 2026-11-30 |
| 科技龙头 | A股 | 成长 | PE 30.66 | 9 | 低估 | 17.3% | 0.77% | 盈利高位型（-40） | 2026-11-30 |
| TMT50 | A股 | 成长 | PE 26.59 | 9 | 低估 | 15.6% | 1.02% | 盈利高位型（-47） | 2026-11-30 |
| 基本面120 | A股 | 红利 | PB 1.84 | 12 | 低估 | 9.0% | 2.64% | 盈利谷底型（+32） | 2026-11-30 |
| 全指信息 | A股 | 成长 | PE 40.41 | 16 | 低估 | 12.3% | 0.74% | 盈利高位型（-69） | 2026-11-30 |
| 5G通讯 | A股 | 成长 | PE 26.89 | 17 | 低估 | 16.2% | 0.92% | 盈利高位型（-46） | 2026-11-30 |
| 中证电子 | A股 | 成长 | PE 38.15 | 27 | 合理偏低 | 13.2% | 0.75% | 盈利高位型（-54） | 2026-11-30 |
| 中证环保 | A股 | 周期 | PE 25.61 | 38 | 合理偏低 | 8.1% | 2.19% | 盈利谷底型（+30） | 2026-11-30 |
| 主要消费 | A股 | 消费 | PE 27.37 | 39 | 合理偏低 | 13.1% | 3.64% | 盈利谷底型（+34） | 2026-11-30 |
| 央视50 | A股 | 红利 | PB 1.08 | 44 | 合理偏低 | 9.7% | 3.97% | 盈利谷底型（+49） | 2026-11-30 |
| 中证传媒 | A股 | 成长 | PE 34.45 | 48 | 合理偏低 | 6.2% | 1.91% | 盈利谷底型（+28） | 2026-11-30 |
| 基本面50 | A股 | 红利 | PB 1.02 | 48 | 合理偏低 | 9.9% | 4.06% | 盈利谷底型（+38） | 2026-11-30 |
| 300价值 | A股 | 红利 | PB 0.95 | 59 | 合理偏高 | 9.6% | 4.16% | 盈利谷底型（+31） | 2026-11-30 |
| 中证红利 | A股 | 红利 | PB 0.90 | 62 | 合理偏高 | 9.7% | 4.44% | 盈利谷底型（+25） | 2026-11-30 |
| 中证银行 | A股 | 金融 | PB 0.75 | 64 | 合理偏高 | 9.5% | 4.50% | 盈利谷底型（+35） | 2026-11-30 |
| 300红利LV | A股 | 红利 | PB 0.94 | 66 | 合理偏高 | 9.4% | 4.18% | 盈利谷底型（+30） | 2026-11-30 |
| 上证红利 | A股 | 红利 | PB 0.92 | 71 | 合理偏高 | 9.8% | 4.36% | 盈利谷底型（+28） | 2026-11-30 |

> **每个板块前面写着 PE 或 PB，是因为一把尺子量不了全部。**同一个指数，PE 分位与 PB 分位能差 60 个点：中证煤炭两者一致（都贵），基本面60 是 PE 36 / PB 1.6（背离）。PE 无意义的（如国证地产 pe=0）和红利/价值类一律看 PB——后者的定价核心本来就是「净资产折价 + 现金回报」。

> **「背离」= PE 分位 − PB 分位，它等于盈利相对净资产的位置**（PE = PB / ROE）。差值为正说明 ROE 在历史低位：价格没怎么跌，是分母掉下去了。这一条**不带方向**——周期行业在底部就是这样（该看），成长行业这样是价值陷阱的形状（该防），所以每行必须写清「类型」。差值绝对值 ≥25 才标出来。

> **这是候选池，不是结论。** 分位只说明价格相对它自己的历史，不说明盈利会不会回来。板块分位**不进**恐慌分，也**不进**上节的机会窗排序键：那是市场层（5 个）的尺度，这里是横截面（42 个），混起来等于用一个 42 选 1 的数字去改 5 选 1 的结论。表里只列了最便宜的 10 行 + 全部背离行，完整清单在仪表盘的「板块机会」一节。

## 七、跨资产观察（不并入恐慌分）

| 指标 | 最新 | 较上期 | 分位 | 窗口 | 数据日 |
|---|---:|---:|---:|---|---|
| 10Y美债收益率 | 4.85 | -0.06 | 93 | 3年 | 2026-11-25 |
| 黄金 | 3,672 | -9.00 | 59 | 3年 | 2026-11-30 |
| 美元指数 | 104.33 | +0.29 | 79 | 3年 | 2026-11-30 |
| 美元日元 | 159.50 | -0.08 | 89 | 3年 | 2026-11-30 |
| 新兴市场波指 | 37.27 | -2.48 | 94 | 3年 | 2026-11-27 |
| 高收益债利差 | 3.77 | +0.00 | 98 | 3年 | 2026-11-26 |

> 「窗口」是这条分位实际拿到的样本跨度：日频指标约 3 年（756 个交易日），月度指标（估值、中债）是自 2019 起的全量，跨度和日频不是一回事，不同窗口的分位不能直接横向比大小。

## 八、指标明细

### 美股

| 指标 | 当前值 | 3年分位 | 权重 | 数据日 |
|---|---:|---:|---:|---|
| VIX | 23.81 | 92 | 22% | 2026-11-27 |
| VVIX | 107.84 | 81 | 13% | 2026-11-27 |
| SKEW | 145.90 | 51 | 13% | 2026-11-27 |
| VIX/VIX3M | 1.00 | 92 | 17% | 2026-11-27 |
| 10Y已实现波动率 | 18.39 | 59 | 12% | 2026-11-25 |
| 标普回撤60日 | 6.67 | 93 | 13% | 2026-11-27 |
| 标普20日波动率 | 31.65 | 97 | 10% | 2026-11-27 |

### A股

| 指标 | 当前值 | 3年分位 | 权重 | 数据日 |
|---|---:|---:|---:|---|
| 上证20日波动率 | 19.88 | 87 | 20% | 2026-11-30 |
| 上证回撤60日 | 7.82 | 87 | 20% | 2026-11-30 |

### 港股

| 指标 | 当前值 | 3年分位 | 权重 | 数据日 |
|---|---:|---:|---:|---|
| 恒指20日波动率 | 22.66 | 79 | 50% | 2026-11-30 |
| 恒指回撤60日 | 10.71 | 81 | 50% | 2026-11-30 |

### 日股

| 指标 | 当前值 | 3年分位 | 权重 | 数据日 |
|---|---:|---:|---:|---|
| 日经20日波动率 | 40.35 | 94 | 50% | 2026-11-30 |
| 日经回撤60日 | 15.02 | 97 | 50% | 2026-11-30 |

### 加密

| 指标 | 当前值 | 3年分位 | 权重 | 数据日 |
|---|---:|---:|---:|---|
| 恐慌贪婪(反向) | 81.00 | 83 | 60% | 2026-11-30 |
| BTC20日波动率 | 37.11 | 73 | 40% | 2026-11-30 |

## 九、数据源状态

| 源 | 状态 |
|---|---|
| `cboe:SKEW` | ok 9279 obs |
| `cboe:VIX` | ok 9326 obs |
| `cboe:VIX3M` | ok 4325 obs |
| `cboe:VVIX` | ok 5156 obs |
| `cboe:VXEEM` | ok 3946 obs |
| `crypto:fng` | ok 3221 obs |
| `dj:hist` | ok 42 个板块有序列 |
| `dj:list` | ok 63 个指数 |
| `edb:RPT_ECONOMY_CURRENCY_SUPPLY.BASIC_CURRENCY_SAME` | ok 226 obs（2008-01→2026-10） |
| `edb:RPT_ECONOMY_CURRENCY_SUPPLY.CURRENCY_SAME` | ok 226 obs（2008-01→2026-10） |
| `edb:RPT_ECONOMY_PMI.MAKE_INDEX` | ok 227 obs（2008-01→2026-11） |
| `em:1.000001` | STALE 缓存 2026-11-30｜ProxyError: HTTPSConnectionPool(host='push2his.eastmoney.com', port=443): Max retries exceeded with url: /api/qt/stock/kline/get?secid=1.000001&klt=101&fqt=0&beg=0&end=20500101&fields1=f1%2Cf2%2Cf3&fields2=f51%2Cf53 (Caused by ProxyError('Unable to connect to proxy', RemoteDisconnected('Remote end closed connection without response'))) |
| `em:100.HSI` | STALE 缓存 2026-11-30｜ProxyError: HTTPSConnectionPool(host='push2his.eastmoney.com', port=443): Max retries exceeded with url: /api/qt/stock/kline/get?secid=100.HSI&klt=101&fqt=0&beg=0&end=20500101&fields1=f1%2Cf2%2Cf3&fields2=f51%2Cf53 (Caused by ProxyError('Unable to connect to proxy', RemoteDisconnected('Remote end closed connection without response'))) |
| `em:100.N225` | STALE 缓存 2026-11-30｜ProxyError: HTTPSConnectionPool(host='push2his.eastmoney.com', port=443): Max retries exceeded with url: /api/qt/stock/kline/get?secid=100.N225&klt=101&fqt=0&beg=0&end=20500101&fields1=f1%2Cf2%2Cf3&fields2=f51%2Cf53 (Caused by ProxyError('Unable to connect to proxy', RemoteDisconnected('Remote end closed connection without response'))) |
| `em:100.SPX` | STALE 缓存 2026-11-30｜ProxyError: HTTPSConnectionPool(host='push2his.eastmoney.com', port=443): Max retries exceeded with url: /api/qt/stock/kline/get?secid=100.SPX&klt=101&fqt=0&beg=0&end=20500101&fields1=f1%2Cf2%2Cf3&fields2=f51%2Cf53 (Caused by ProxyError('Unable to connect to proxy', RemoteDisconnected('Remote end closed connection without response'))) |
| `em:100.UDI` | STALE 缓存 2026-11-30｜ProxyError: HTTPSConnectionPool(host='push2his.eastmoney.com', port=443): Max retries exceeded with url: /api/qt/stock/kline/get?secid=100.UDI&klt=101&fqt=0&beg=0&end=20500101&fields1=f1%2Cf2%2Cf3&fields2=f51%2Cf53 (Caused by ProxyError('Unable to connect to proxy', RemoteDisconnected('Remote end closed connection without response'))) |
| `em:101.GC00Y` | STALE 缓存 2026-11-30｜ProxyError: HTTPSConnectionPool(host='push2his.eastmoney.com', port=443): Max retries exceeded with url: /api/qt/stock/kline/get?secid=101.GC00Y&klt=101&fqt=0&beg=0&end=20500101&fields1=f1%2Cf2%2Cf3&fields2=f51%2Cf53 (Caused by ProxyError('Unable to connect to proxy', RemoteDisconnected('Remote end closed connection without response'))) |
| `em:119.USDJPY` | STALE 缓存 2026-11-30｜ProxyError: HTTPSConnectionPool(host='push2his.eastmoney.com', port=443): Max retries exceeded with url: /api/qt/stock/kline/get?secid=119.USDJPY&klt=101&fqt=0&beg=0&end=20500101&fields1=f1%2Cf2%2Cf3&fields2=f51%2Cf53 (Caused by ProxyError('Unable to connect to proxy', RemoteDisconnected('Remote end closed connection without response'))) |
| `em:amount` | FAIL ProxyError: HTTPSConnectionPool(host='push2.eastmoney.com', port=443): Max retries exceeded with url: /api/qt/ulist.np/get?fltt=2&secids=1.000001%2C0.399001&fields=f2%2Cf3%2Cf6%2Cf104%2Cf105%2Cf106 (Caused by ProxyError('Unable to connect to proxy', RemoteDisconnected('Remote end closed connection without response'))) |
| `em:breadth` | FAIL ProxyError: HTTPSConnectionPool(host='push2.eastmoney.com', port=443): Max retries exceeded with url: /api/qt/ulist.np/get?fltt=2&secids=1.000001%2C0.399001&fields=f2%2Cf3%2Cf6%2Cf104%2Cf105%2Cf106 (Caused by ProxyError('Unable to connect to proxy', RemoteDisconnected('Remote end closed connection without response'))) |
| `em:limitdown` | FAIL ProxyError: HTTPSConnectionPool(host='push2.eastmoney.com', port=443): Max retries exceeded with url: /api/qt/clist/get?pn=1&pz=100&po=0&np=1&fltt=2&invt=2&fid=f3&fs=m%3A0%2Bt%3A6%2Cm%3A0%2Bt%3A80%2Cm%3A1%2Bt%3A2%2Cm%3A1%2Bt%3A23%2Cm%3A0%2Bt%3A81%2Bs%3A2048&fields=f2%2Cf3%2Cf12%2Cf14 (Caused by ProxyError('Unable to connect to proxy', RemoteDisconnected('Remote end closed connection without response'))) |
| `fred:BAMLH0A0HYM2` | ok 786 obs |
| `fred:DGS10` | ok 1497 obs |
| `fred:NFCI` | ok 312 obs |
| `fred:RRPONTSYD` | ok 1495 obs |
| `fred:WRESBAL` | ok 313 obs |
| `kraken:XBTUSD` | ok 721 obs |
| `mxapi:恒生指数近24个月每月末的市盈率PE(TTM)` | ok 25 obs（2024-11-29→2026-11-30） |
| `mxapi:标普500指数近24个月每月末的市盈率PE(TTM)` | ok 25 obs（2024-11-29→2026-11-30） |
| `mxapi:沪深300指数近24个月每月末的市盈率PE(TTM)` | ok 25 obs（2024-11-29→2026-11-30） |
| `mxapi:沪深300指数近24个月每月末的每股收益EPS(TTM)` | ok 25 obs（2024-11-29→2026-11-30） |

**缺口与提示**

- 跌停及近跌停（cn_dt）无数据
- 下跌家数占比（cn_breadth）无数据
- 成交额放大倍数（cn_amp）无数据
- 两市成交额（em_amount）无数据

---

分位窗口 756 交易日（约 3 年），最少样本 60；分数 = 各维度分位按权重加权，覆盖权重 <60% 标 ⚠️。

> 恐慌分高只说明市场悲观，**不等于见底**。本报告是风险状态仪表，不是买卖信号。

_生成于 2026-11-30 22:31:28 · ymarket_
