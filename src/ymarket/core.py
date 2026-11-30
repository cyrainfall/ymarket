"""存储 + 分位 + 评分。所有持久化都是"长格式原始值"，分数每次重算。"""
from __future__ import annotations

import datetime as dt
import math
import sqlite3
import bisect
import statistics
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

Series = List[Tuple[str, float]]

# ------------------------------------------------------------------ 配置
def load_config(path: str = "metrics.yaml") -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


# ------------------------------------------------------------------ 存储
SCHEMA = """
CREATE TABLE IF NOT EXISTS obs (
    date   TEXT NOT NULL,
    metric TEXT NOT NULL,
    value  REAL NOT NULL,
    PRIMARY KEY (date, metric)
);
CREATE INDEX IF NOT EXISTS idx_obs_metric ON obs(metric, date);

CREATE TABLE IF NOT EXISTS scores (
    date     TEXT NOT NULL,
    market   TEXT NOT NULL,
    score    REAL,
    coverage REAL,
    dims     TEXT,
    PRIMARY KEY (date, market)
);
"""


def connect(db_path: str) -> sqlite3.Connection:
    """db 路径由 tools/paths.py 给出，本模块不猜布局。"""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    return conn


def upsert_series(conn: sqlite3.Connection, metric: str, series: Series) -> int:
    rows = [(d, metric, v) for d, v in series if v is not None and math.isfinite(v)]
    if not rows:
        return 0
    conn.executemany(
        "INSERT INTO obs(date,metric,value) VALUES(?,?,?) "
        "ON CONFLICT(date,metric) DO UPDATE SET value=excluded.value",
        rows,
    )
    return len(rows)


def load_obs(conn: sqlite3.Connection) -> Dict[str, Series]:
    out: Dict[str, Series] = {}
    for metric, date, value in conn.execute(
        "SELECT metric, date, value FROM obs ORDER BY metric, date"
    ):
        out.setdefault(metric, []).append((date, float(value)))
    return out


# ------------------------------------------------------------------ 变换
def realized_vol(series: Series, n: int = 20) -> Series:
    dates = [d for d, _ in series]
    closes = [v for _, v in series]
    rets: List[float] = []
    for i in range(1, len(closes)):
        rets.append(math.log(closes[i] / closes[i - 1]) if closes[i - 1] > 0 and closes[i] > 0 else 0.0)
    out: Series = []
    for i in range(n - 1, len(rets)):
        w = rets[i - n + 1 : i + 1]
        out.append((dates[i + 1], statistics.pstdev(w) * math.sqrt(252) * 100.0))
    return out


def drawdown(series: Series, n: int = 60) -> Series:
    out: Series = []
    closes = [v for _, v in series]
    for i, (d, c) in enumerate(series):
        window = closes[max(0, i - n + 1) : i + 1]
        peak = max(window)
        out.append((d, -(c / peak - 1.0) * 100.0 if peak > 0 else 0.0))
    return out


def _as_dict(series: Series) -> Dict[str, float]:
    return {d: v for d, v in series}


_PROTOCOLS = ("cboe:", "em:", "yahoo:", "kraken:", "crypto:", "fred:", "mx:", "edb:",
              "mxapi:", "dj:")


def _stripped(key: str) -> str:
    """raw 键去掉协议前缀后的名字——这就是 ingest 写库时用的 metric 名。"""
    for proto in _PROTOCOLS:
        if key.startswith(proto):
            return key[len(proto):]
    return key


def _resolve(raw: Dict[str, Series], obs: Dict[str, Series], key: str,
             alt: str = "") -> Series:
    """拿一个 raw key 的序列：先看本次采集，再回落到库里。

    为什么要有回落：`--no-fetch` 重渲染时 raw 是空的，所有派生指标（ERP、VIX/VIX3M、
    已实现波动率）都得从 state 重建，否则一改样式重渲染，分数就全变成 0。
    以前只对 `mx:` 做了回落，`fred:` 这类同样会被拿去算 ERP 的源却漏了——
    结果 --no-fetch 下美股/港股风险溢价直接消失。

    库里的 metric 名是「去掉协议前缀」的形式（`fred:DGS10` → obs 里的 `DGS10`）。
    """
    if not key:
        return []
    if raw.get(key):
        return raw[key]
    # 注意：库里存的是「变换后」的值，与 raw 序列不是一回事。
    # 这里只在 raw 键去前缀后能找到时复用（ingest 写的 mx 原始序列属于这种），
    # 不去拿 metric 自己的 key 当替代——那会把派生值当原始值，二次变换。
    for proto in _PROTOCOLS:
        if key.startswith(proto):
            got = obs.get(key[len(proto):])
            if got:
                return got
            break
    return obs.get(key, [])


def apply_transform(metric: dict, raw: Dict[str, Series], obs: Dict[str, Series]) -> Series:
    t = metric.get("transform") or {}
    op = t.get("op", "identity")

    if op == "identity":
        return _resolve(raw, obs, metric.get("raw", ""), metric.get("key", ""))

    if op == "ratio":
        a = _as_dict(_resolve(raw, obs, t["num"], _stripped(t["num"])))
        b = _as_dict(_resolve(raw, obs, t["den"], _stripped(t["den"])))
        mult = float(t.get("mult", 1.0))
        return sorted((d, a[d] / b[d] * mult) for d in a if d in b and b[d])

    if op == "vol20":
        return realized_vol(_resolve(raw, obs, metric.get("raw", ""), metric.get("key", "")))

    if op == "dd60":
        return drawdown(_resolve(raw, obs, metric.get("raw", ""), metric.get("key", "")))

    if op == "sub":
        # 两个序列同一日期相减（M2 同比 − M1 同比 = 剪刀差）。
        a = _as_dict(_resolve(raw, obs, t["num"], _stripped(t["num"])))
        b = _as_dict(_resolve(raw, obs, t["den"], _stripped(t["den"])))
        mult = float(t.get("mult", 1.0))
        return sorted((d, (a[d] - b[d]) * mult) for d in a if d in b)

    if op == "erp":
        # 股权风险溢价 = 盈利收益率(100/PE) − 无风险利率（百分点）。
        # PE 是月度、利率是日频，按「利率取不晚于该日的最近值」前向对齐。
        pe = sorted(_as_dict(_resolve(raw, obs, t["num"], _stripped(t["num"]))).items())
        rf = sorted(_as_dict(_resolve(raw, obs, t["den"], _stripped(t["den"]))).items())
        if not pe or not rf:
            return []
        out: Series = []
        j = 0
        for d, pv in pe:
            while j + 1 < len(rf) and rf[j + 1][0] <= d:
                j += 1
            if rf[j][0] > d or not pv:
                continue
            out.append((d, 100.0 / pv - rf[j][1]))
        return out

    if op == "yoy":
        # 同比变化率：找 365 天前最近的一个点，算百分比变化。
        # 用于盈利趋势——EPS(TTM) 是季度更新的，yoy 比逐期环比稳。
        s_in = _resolve(raw, obs, metric.get("raw", ""), metric.get("key", ""))
        if not s_in:
            return []
        dates = [d for d, _ in s_in]
        vals = [v for _, v in s_in]
        out: Series = []
        for d, v in s_in:
            target = (dt.date.fromisoformat(d) - dt.timedelta(days=365)).isoformat()
            i = bisect.bisect_right(dates, target) - 1
            if i < 0 or vals[i] == 0:
                continue
            out.append((d, (v / vals[i] - 1.0) * 100.0))
        return out

    if op == "inv100":
        return [(d, 100.0 - v)
                for d, v in _resolve(raw, obs, metric.get("raw", ""), metric.get("key", ""))]

    if op == "breadth":
        return raw.get("em:breadth", [])

    if op == "amount_amp":
        today = raw.get("em:amount", [])
        if not today:
            return []
        hist = obs.get("em_amount", [])
        d0, v0 = today[-1]
        prev = [v for d, v in hist if d < d0][-60:]
        if len(prev) < 20:
            return []  # 历史不足，先攒样本
        base = statistics.mean(prev)
        return [(d0, v0 / base)] if base else []

    raise ValueError(f"unknown transform op: {op}")


def metadata(cfg: dict) -> Dict[str, dict]:
    """把 cfg 摊平成 key -> metric 描述。不依赖任何数据。"""
    meta: Dict[str, dict] = {}
    for mkey, m in cfg["markets"].items():
        for metric in m["metrics"]:
            metric = dict(metric)
            metric["market"] = mkey
            metric["market_name"] = m["name"]
            meta[metric["key"]] = metric
    for metric in cfg.get("watchlist", []):
        metric = dict(metric)
        metric["market"] = "_watch"
        metric["market_name"] = "跨资产"
        meta[metric["key"]] = metric
    return meta


def build_metrics(cfg: dict, raw: Dict[str, Series], obs: Dict[str, Series]):
    """返回 (metric_series, meta, notes)。metric_series: key -> Series"""
    meta = metadata(cfg)
    series: Dict[str, Series] = {}
    notes: List[str] = []
    for key, metric in meta.items():
        try:
            s = apply_transform(metric, raw, obs)
        except Exception as e:  # noqa: BLE001
            notes.append(f"{key} transform 失败: {e}")
            s = []
        if s:
            series[key] = s
        else:
            notes.append(f"{metric['label']}（{key}）无数据")
    return series, meta, notes


# ------------------------------------------------------------------ 分位
def window_span(series: Series, window: int) -> str:
    """分位实际用了多长的窗口——按**日期跨度**说，不按点数说。

    点数不能跨频率比较：756 个交易日 ≈ 3 年，516 个周频点 = 10 年，
    96 个月度点 = 8 年。旧版按点数分档（≥500 就叫「3年」），
    于是 516 个周频点被印成「3年」——把 10 年写成 3 年，
    读者会拿它跟日频的 3 年窗口横向比大小。
    """
    if not series:
        return "—"
    used = series[-min(len(series), window):]
    try:
        a = dt.date.fromisoformat(str(used[0][0])[:10])
        b = dt.date.fromisoformat(str(used[-1][0])[:10])
    except ValueError:
        return f"{len(used)}点"
    years = (b - a).days / 365.25
    if years >= 1.0:
        return f"{years:.0f}年"
    return f"{len(used)}点"


def pct_rank(hist: List[float], value: float, window: int, min_obs: int) -> Optional[float]:
    h = hist[-window:]
    if len(h) < min_obs:
        return None
    return 100.0 * sum(1 for x in h if x <= value) / len(h)


def latest_on(series: Series, date: str) -> Optional[Tuple[str, float]]:
    found = None
    for d, v in series:
        if d <= date:
            found = (d, v)
        else:
            break
    return found


# ------------------------------------------------------------------ 评分
BANDS = [
    (0, 40, "平静", "#2e9e6b"),
    (40, 60, "中性", "#6b7a8f"),
    (60, 75, "偏谨慎", "#c9a227"),
    (75, 85, "紧张", "#e07b39"),
    (85, 93, "恐慌", "#d64545"),
    (93, 101, "极度恐慌", "#8e1b1b"),
]


def band_of(score: Optional[float]) -> Tuple[str, str]:
    if score is None:
        return "无数据", "#9aa4b2"
    for lo, hi, name, color in BANDS:
        if lo <= score < hi:
            return name, color
    return "极度恐慌", "#8e1b1b"


def score_all(cfg: dict, series: Dict[str, Series], meta: Dict[str, dict]) -> dict:
    """对一个日期集合算分。返回 {date: {market: {...}, ...}, ...}

    每次调用都对 cfg["markets"] 全量算，日期取"任何市场有数据"的最近 N 天。
    """
    st = cfg["settings"]
    window, min_obs = st["pct_window"], st["min_obs"]

    all_dates = sorted({d for key, s in series.items() if key in meta for d, _ in s})
    if not all_dates:
        return {}
    # 只取"稠密序列"（>=252 个观测）的日期，避免加密日更/快照日把周末也算进来
    dense = sorted({d for s in series.values() if len(s) >= 252 for d, _ in s})
    base = dense if dense else all_dates
    target_dates = base[-int(st.get("spark_days", 90)) :]

    result: Dict[str, dict] = {}
    for date in target_dates:
        per_market: Dict[str, dict] = {}
        for mkey, mcfg in cfg["markets"].items():
            num = 0.0
            den = 0.0
            dims = []
            for metric in mcfg["metrics"]:
                w = float(metric.get("w", 0))
                if w <= 0:
                    continue
                s = series.get(metric["key"])
                if not s:
                    continue
                hit = latest_on(s, date)
                if not hit:
                    continue
                asof, value = hit
                hist = [v for d, v in s if d <= asof]
                p = pct_rank(hist, value, window, min_obs)
                if p is None:
                    dims.append(
                        {"key": metric["key"], "label": metric["label"], "value": value,
                         "asof": asof, "pctile": None, "w": w}
                    )
                    continue
                num += w * p
                den += w
                dims.append(
                    {"key": metric["key"], "label": metric["label"], "value": value,
                     "asof": asof, "pctile": p, "w": w}
                )
            score = (num / den) if den > 0 else None
            per_market[mkey] = {
                "score": score,
                "coverage": den,
                "dims": dims,
                "band": band_of(score)[0],
                "color": band_of(score)[1],
            }
        result[date] = per_market
    return result


def save_scores(conn: sqlite3.Connection, scored: dict) -> None:
    rows = []
    for date, per_market in scored.items():
        for mkey, v in per_market.items():
            dims = ",".join(
                f"{d['key']}:{'' if d['pctile'] is None else round(d['pctile'])}"
                for d in v["dims"]
            )
            rows.append((date, mkey, v["score"], v["coverage"], dims))
    conn.executemany(
        "INSERT INTO scores(date,market,score,coverage,dims) VALUES(?,?,?,?,?) "
        "ON CONFLICT(date,market) DO UPDATE SET score=excluded.score,"
        "coverage=excluded.coverage,dims=excluded.dims",
        rows,
    )


def load_score_history(conn: sqlite3.Connection) -> Dict[str, Series]:
    out: Dict[str, Series] = {}
    for market, date, score in conn.execute(
        "SELECT market, date, score FROM scores WHERE score IS NOT NULL ORDER BY market, date"
    ):
        out.setdefault(market, []).append((date, float(score)))
    return out


# ------------------------------------------------------------------ 跨市场
def contagion(today: dict, cfg: dict) -> dict:
    st = cfg["settings"]
    alert = float(st["alert_score"])
    scored = [(k, v["score"]) for k, v in today.items() if v["score"] is not None]
    hot = [k for k, s in scored if s >= alert]
    elevated = [k for k, s in scored if s >= 60]
    n = len(scored)
    if not hot:
        level = "无共振"
    elif len(hot) < int(st["systemic_count"]):
        level = "局部恐慌"
    else:
        level = "系统性恐慌"
    return {
        "hot": hot,
        "elevated": elevated,
        "n": n,
        "level": level,
        "avg": statistics.mean([s for _, s in scored]) if scored else None,
        "max": max((s for _, s in scored), default=None),
    }


def sync_ratio(history: Dict[str, Series], days: int = 20) -> Optional[float]:
    """过去 N 天内，各市场恐慌分变化方向的一致率（0-100）。"""
    changes = []
    for market, s in history.items():
        recent = s[-days:]
        if len(recent) < 3:
            continue
        ch = recent[-1][1] - recent[0][1]
        changes.append(ch)
    if len(changes) < 2:
        return None
    ups = sum(1 for c in changes if c > 0)
    downs = sum(1 for c in changes if c < 0)
    return 100.0 * max(ups, downs) / len(changes)


def asof_by_market(today: dict) -> Dict[str, str]:
    """每个市场当前分数的数据截至日（取其最新维度值）。"""
    out: Dict[str, str] = {}
    for mkey, v in (today or {}).items():
        ds = [d["asof"] for d in (v.get("dims") or []) if d.get("asof")]
        if ds:
            out[mkey] = max(ds)
    return out


# ------------------------------------------------------------------ 机会窗
# 「机会」不是一个数字，是三个问题的合取：便宜吗（估值）、别人怕吗（恐慌）、
# 钱和盈利允许它现在兑现吗（流动性 / 盈利趋势）。前两个压成排序键，
# 后两个只作为**条件**单列——把它们塞进一个总分，等于用黑箱替代判断。
#
# 排序键的机会窗分 = 0.5×恐慌分 + 0.5×(100−估值分位)。
# 它的用途只有一个：决定表里谁排第一。它不是收益预测，也没有回测过。
OPP_PANIC_W = 0.5      # 排序键里恐慌占的权重，另一半留给估值
OPP_HOT = 60.0         # 与报告「≥60 算高位」保持一致，别另开一套阈值
OPP_LOOSE = 70.0       # 宽松分位 ≥70 记为「宽松」
OPP_TIGHT = 30.0       # 宽松分位 ≤30 记为「偏紧」

# 市场层背离阈值：PE 分位 − PB 分位 到这个数就必须交代。
# 板块层在 src/sectors.yaml 里另有同名配置（那一层是横截面，类型不同），
# 但两处用的是同一个数——同一个「背离」概念不该有两个阈值。
DIV_HI = 25.0
DIV_LO = -25.0
DIV_LABEL = {
    "low_e": ("盈利谷底型", "盈利在谷底，PE 被下调的盈利抬高——便宜可能来自价格，不是分母"),
    "hi_e": ("盈利高位型", "盈利在顶部，PE 被抬高的盈利压低——便宜可能来自分母，不是价格"),
}

ZONES = {
    "opp": "机会区",
    "trap": "陷阱区",
    "wait": "等待区",
    "avoid": "回避区",
}


def shown_pct(metric: dict, series: Dict[str, Series], date: str,
              window: int, base_min_obs: int):
    """一条 watchlist 指标 → (值, 原始分位, 展示分位, 数据日, 样本数)。

    展示分位按 metric["invert"] 翻转（流动性族要「越高越宽松」）。
    样本不够返回 None，而不是拿半个窗口硬算一个分位。
    """
    s = series.get(metric.get("key"))
    if not s:
        return None
    hit = latest_on(s, date)
    if not hit:
        return None
    asof, value = hit
    hist = [v for d, v in s if d <= asof]
    mo = int(metric.get("min_obs") or base_min_obs)
    p = pct_rank(hist, value, window, mo)
    if p is None:
        return None
    shown = 100.0 - p if metric.get("invert") else p
    return (value, p, shown, asof, len(hist))


def valuation_keys(cfg: dict) -> set:
    """被某个市场当作估值 / ERP / 盈利用的 watchlist 键。

    这些键在「估值 × 恐慌」和「机会窗」两节里已经出现过，再进「跨资产观察」
    就是同一份数据用两种措辞各说一遍——读者会以为是两个指标。
    """
    keys = set()
    for m in (cfg.get("markets") or {}).values():
        for field in ("valuation", "valuation_pb", "erp", "earnings"):
            if m.get(field):
                keys.add(m[field])
    return keys


def _tone(loose: int, tight: int, n: int) -> Optional[str]:
    """多数派定调。不用加权平均：这些指标量纲不同，平均出来的数字没有含义，
    但「3 项里有 2 项在紧侧」是一句站得住的话。"""
    if not n:
        return None
    if loose > tight and loose * 2 >= n:
        return "宽松"
    if tight > loose and tight * 2 >= n:
        return "偏紧"
    return "中性"


def liquidity_light(cfg: dict, series: Dict[str, Series], date: str) -> dict:
    """把流动性族压成两盏灯（美元 / 中国）+ 一盏总灯：宽松 / 中性 / 偏紧。

    为什么要分组而不是一张表：美元侧是融资条件与美联储资产负债表（周度、
    全球风险资产的分母），中国侧是货币信用与景气（月度、约滞后一个月）。
    量纲、频率、传导链条都不同，并排放会被读成「同一个流动性」。
    分组由配置里的 `group` 驱动，不写死列表——加一组不用改渲染。
    """
    st = cfg["settings"]
    window, base = int(st["pct_window"]), int(st["min_obs"])
    rows = []
    for metric in cfg.get("watchlist") or []:
        if metric.get("family") != "流动性":
            continue
        r = shown_pct(metric, series, date, window, base)
        if r is None:
            continue
        value, _p, shown, asof, n = r
        rows.append({
            "key": metric["key"],
            "label": metric.get("label", metric["key"]),
            "value": value,
            "loose": shown,
            "asof": asof,
            "window": window_span(series.get(metric["key"]) or [], window),
            # 没写 group 的项不丢：归到「未分组」显式露出，别让它静默消失
            "group": metric.get("group") or "未分组",
        })

    groups: List[dict] = []
    for row in rows:
        g = next((x for x in groups if x["key"] == row["group"]), None)
        if g is None:
            g = {"key": row["group"], "rows": [], "loose": 0, "tight": 0,
                 "n": 0, "tone": None}
            groups.append(g)
        g["rows"].append(row)
    for g in groups:
        g["n"] = len(g["rows"])
        g["loose"] = sum(1 for r in g["rows"] if r["loose"] >= OPP_LOOSE)
        g["tight"] = sum(1 for r in g["rows"] if r["loose"] <= OPP_TIGHT)
        g["tone"] = _tone(g["loose"], g["tight"], g["n"])

    loose = sum(1 for r in rows if r["loose"] >= OPP_LOOSE)
    tight = sum(1 for r in rows if r["loose"] <= OPP_TIGHT)
    return {"tone": _tone(loose, tight, len(rows)), "loose": loose,
            "tight": tight, "n": len(rows), "rows": rows, "groups": groups}


def opportunity(cfg: dict, series: Dict[str, Series], today: dict, date: str) -> dict:
    """机会窗：把「恐慌 × 估值」压成排序列，并把兑现条件单列出来。"""
    st = cfg["settings"]
    window, base = int(st["pct_window"]), int(st["min_obs"])
    liq = liquidity_light(cfg, series, date)
    watch = {m["key"]: m for m in (cfg.get("watchlist") or [])}

    rows: List[dict] = []
    for mkey, m in cfg["markets"].items():
        vkey = m.get("valuation")
        if not vkey:
            continue
        s_v = series.get(vkey)
        if not s_v:
            continue
        hit = latest_on(s_v, date)
        if not hit:
            continue
        asof, pe = hit
        hist = [v for d, v in s_v if d <= asof]
        p = pct_rank(hist, pe, window, base)
        if p is None:
            continue

        score = (today.get(mkey) or {}).get("score")

        # PB 与 PE 同源同窗（G10-a 保证两者前缀一致）：只有同窗的分位才能相减，
        # 否则「背离」是两个窗口的差，不是盈利的位置。
        pb = pb_pct = pb_asof = None
        pbkey = m.get("valuation_pb")
        if pbkey and series.get(pbkey):
            hit_b = latest_on(series[pbkey], date)
            if hit_b:
                pb_asof, pb = hit_b
                bhist = [v for d, v in series[pbkey] if d <= pb_asof]
                pb_pct = pct_rank(bhist, pb, window, base)
        spread = (p - pb_pct) if pb_pct is not None else None
        div = ""
        if spread is not None and spread >= DIV_HI:
            div = "low_e"
        elif spread is not None and spread <= DIV_LO:
            div = "hi_e"

        erp = erp_p = None
        ekey = m.get("erp")
        if ekey and series.get(ekey):
            hit_e = latest_on(series[ekey], date)
            if hit_e:
                ehist = [v for d, v in series[ekey] if d <= hit_e[0]]
                erp = hit_e[1]
                erp_p = pct_rank(ehist, erp, window, base)

        earn = earn_p = None
        nkey = m.get("earnings")
        if nkey and nkey in watch:
            r = shown_pct(watch[nkey], series, date, window, base)
            if r is not None:
                earn, earn_p = r[0], r[1]

        hot = score is not None and score >= OPP_HOT
        cheap = p < 50.0
        zone = ("opp" if hot and cheap else
                "trap" if hot else
                "wait" if cheap else "avoid")
        opp = None if score is None else round(
            OPP_PANIC_W * score + (1.0 - OPP_PANIC_W) * (100.0 - p), 1)

        # 兑现条件：只写可以从数据里判出来的事实，不写「建议关注」这类话。
        conds: List[str] = []
        # 分组之后只说「偏紧」是含糊的：美元紧和中国紧对折价的含义不同，
        # 所以把每一侧的计数写出来，读者自己判断是哪一侧在卡。
        parts = "、".join(f"{g['key']} {g['tight']}/{g['n']}"
                         for g in liq["groups"] if g["tone"] == "偏紧")
        loose_parts = "、".join(f"{g['key']} {g['loose']}/{g['n']}"
                               for g in liq["groups"] if g["tone"] == "宽松")
        if liq["tone"] == "偏紧":
            conds.append(f"流动性偏紧（{parts or '多数项'}）：折价可能继续扩大，兑现要等")
        elif liq["tone"] == "宽松":
            conds.append(f"流动性宽松（{loose_parts or '多数项'}）：折价有修复的钱")
        if earn_p is not None:
            if earn_p <= 40:
                conds.append("盈利同比 {:.1f}%（{:.0f} 分位，仍在下台阶）：便宜可能有基本面原因"
                             .format(earn, earn_p))
            elif earn_p >= 60:
                conds.append("盈利同比 {:.1f}%（{:.0f} 分位，在改善）：更像杀估值，不是杀盈利"
                             .format(earn, earn_p))
            else:
                conds.append("盈利同比 {:.1f}%（{:.0f} 分位，中位附近）：不构成方向证据"
                             .format(earn, earn_p))
        if div:
            lbl, why = DIV_LABEL[div]
            conds.append(
                "估值背离（PE {:.0f} 分位 vs PB {:.0f} 分位，差 {:+.0f}）：{}{}".format(
                    p, pb_pct, spread, lbl, why))
        if erp_p is not None:
            conds.append("ERP {value:+.2f}%（{p:.0f} 分位）：{txt}".format(
                value=erp, p=erp_p,
                txt="相对债券的补偿仍然充足" if erp_p >= 50 else "相对债券的补偿偏薄"))
        if not conds:
            conds.append("缺盈利与风险溢价数据，只有「恐慌 + 估值」两条，证据不完整")

        # 失效条件：写成可观测的阈值，而不是「注意风险」。
        breaks = ["估值分位回到 50 上方（价格修复完成）"]
        if div == "hi_e":
            breaks.append("盈利能力回归中位（现在的高 ROE 是周期的，不是结构的）")
        if erp_p is not None:
            breaks.append("ERP 分位掉到 25 以下（相对债券失去补偿）")
        if earn_p is not None and earn_p <= 40:
            breaks.append("盈利同比继续下台阶（便宜变成更便宜）")

        verdict = {
            "opp": "恐慌给了折价",
            "trap": "跌了，但还没跌到位",
            "wait": "便宜，但没人怕",
            "avoid": "又贵又不慌",
        }[zone]

        rows.append({
            "market": mkey,
            "name": m["name"],
            "score": score,
            "band": band_of(score)[0],
            "color": band_of(score)[1],
            "pe": pe,
            "val_pct": p,
            "val_asof": asof,
            "val_window": window_span(s_v, window),
            "pb": pb,
            "pb_pct": pb_pct,
            "pb_asof": pb_asof,
            "spread": spread,
            "div": div,
            "div_label": DIV_LABEL[div][0] if div else "",
            "erp": erp,
            "erp_pct": erp_p,
            "earn": earn,
            "earn_pct": earn_p,
            "zone": zone,
            "zone_text": ZONES[zone],
            "opp": opp,
            "verdict": verdict,
            "conds": conds,
            "breaks": breaks,
        })

    rows.sort(key=lambda r: (r["opp"] is None, -(r["opp"] or 0.0)))
    in_opp = [r for r in rows if r["zone"] == "opp"]
    top = rows[0] if rows else None

    if not rows:
        summary = "估值数据不足（每个市场至少要 {} 个月度 PE 点），机会窗暂缺".format(base)
    elif in_opp:
        summary = "机会区 {} 个：{}".format(
            len(in_opp), "、".join(r["name"] for r in in_opp))
    else:
        summary = ("没有市场同时满足「恐慌 ≥{:.0f}」和「估值分位 <50」——"
                   "恐慌没有换来折价，或折价还没换来看跌情绪".format(OPP_HOT))

    return {"rows": rows, "top": top, "in_opp": in_opp, "liq": liq, "summary": summary}
