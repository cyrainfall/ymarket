"""板块层：同一批指数里，哪一块便宜、便宜是不是真的。

它和「市场层」的分工：
  市场层（us/cn/hk/jp/crypto）回答「这个市场整体贵不贵」——一个尺度；
  板块层回答「这个市场内部哪一块便宜」——行业 + 宽基的横截面。
  两者不是同一把尺子，所以板块分位**不进**恐慌分、也不进机会窗排序键
  （G11-c 看守）。混进去等于用一个 N 选 1 的数字去改 5 选 1 的结论。

它判不了什么：
  分位只说「价格相对它自己的历史」，不说明盈利会不会回来。
  所以每行除了档位，还必须带一个「背离」标签：PE 分位与 PB 分位差得远，
  说明分子的盈利正在异常位置——那个便宜可能是周期底，也可能是价值陷阱，
  靠 type 区分（周期的好看，成长的该防）。这是这张表唯一的下结论义务。
"""
from __future__ import annotations

import datetime as dt
from typing import Dict, List, Optional

from .core import latest_on, pct_rank

# 四档的配色。阈值在 sectors.yaml 的 settings.tiers 里，不写死在这里——
# 「20 分位算低估」是判断，不是实现细节，改它不该改代码。
TIER_STYLE = {
    "低估": ("#e3f3ea", "#1b6b45"),
    "合理偏低": ("#eef6ee", "#2f6b3a"),
    "合理偏高": ("#fbf3e3", "#8a6a1d"),
    "高估": ("#fbe9e9", "#a13030"),
}
DEFAULT_STYLE = ("#eef1f5", "#4a5568")

# 一条序列的最后一个点比报告日早这么多天，就不算「当前值」。
# 为什么需要它：国证地产的 PE 常年为 0（源里 pe=0），我们的 `> 0` 过滤会把它
# 全部丢掉，于是 latest_on 只能拿到 2024-09 的最后一个正 PE——用它算分位，
# 再和 2026 的 PB 分位相减，得到「PE−PB = +86」的假背离，还写着「周期底部特征」。
# 一个两年前的数和一个今天的数相减，不是背离，是两个时间点。
# 阈值在 sectors.yaml 的 settings.stale_days——tools/sector_check.py 用的是同一个数，
# 两边判据必须一致，否则闸门会把「渲染层已经正确排除的过期值」再算成一个背离。
STALE_DAYS = 21


def _fresh(asof: str, date: str, tol: int = STALE_DAYS) -> bool:
    try:
        a = dt.date.fromisoformat(str(asof)[:10])
        b = dt.date.fromisoformat(str(date)[:10])
    except ValueError:
        return True
    return (b - a).days <= tol


def _tier(p: float, tiers: List[tuple]) -> str:
    for edge, name in tiers:
        if p < float(edge):
            return name
    return tiers[-1][1]


def _span_label(hist: List[tuple]) -> str:
    """窗口必须说成「多少年」，不能复用 core.window_label。

    core.window_label 是按**日频**校准的（≥500 点叫「3年」）。板块序列是周频，
    516 点是 10 年；套用那个函数会把 10 年说成 3 年——同一张表里两个窗口
    被印成同一个名字，正是 MAP #16 那个坑的另一种形状。
    """
    if not hist:
        return "—"
    try:
        a = dt.date.fromisoformat(hist[0][0])
        b = dt.date.fromisoformat(hist[-1][0])
    except ValueError:
        return f"{len(hist)}点"
    years = (b - a).days / 365.25
    if years >= 1.2:
        return f"{years:.0f}年"
    weeks = len(hist)
    return f"{weeks}周" if weeks < 60 else f"{years:.1f}年"


def _divergence(spread: Optional[float], stype: str, hints: Dict[str, str],
                div_hi: float, div_lo: float) -> dict:
    """PE 分位 − PB 分位 = 盈利(E)相对净资产(B)的位置。

    PE = PB / ROE。所以 PE 分位显著高于 PB 分位，等价于 ROE 处在历史低位：
    价格没怎么跌，是分母（盈利）掉下去了。这个事实本身不带方向——
    周期行业在底部就是这样（该看），成长行业这样是价值陷阱（该防）。
    """
    if spread is None:
        return {"key": "", "label": "—", "note": ""}
    if spread >= div_hi:
        return {"key": "low_e", "label": "盈利谷底型",
                "note": hints.get(stype) or "盈利在谷底，PE 被下调的盈利抬高"}
    if spread <= div_lo:
        return {"key": "hi_e", "label": "盈利高位型",
                "note": "盈利在顶部，PE 被抬高的盈利压低——便宜可能来自分母，不是价格"}
    return {"key": "", "label": "口径一致", "note": ""}


def build_sectors(sec_cfg: dict, st: dict, series: Dict[str, list], date: str) -> dict:
    """把板块配置 + 已落库序列压成一张按主看分位排序的表。"""
    window = int(st["pct_window"])
    base = int(st["min_obs"])
    settings = sec_cfg.get("settings") or {}
    tiers = [tuple(x) for x in (settings.get("tiers") or
                                [[20, "低估"], [50, "合理偏低"], [80, "合理偏高"], [101, "高估"]])]
    div_hi = float(settings.get("div_hi", 25))
    div_lo = float(settings.get("div_lo", -25))
    stale_days = int(settings.get("stale_days", STALE_DAYS))
    hints = settings.get("type_hints") or {}

    def measure(code: str, kind: str, reuse: Optional[str] = None) -> Optional[dict]:
        # reuse：这个指数的估值轴已经是某市场层的序列（沪深300 / 恒生 / 标普500）。
        # 不另存一份，直接复用 —— 同一份数据在交付物里出现两次时，两处的数必须
        # 由构造保证相等，而不是「应该相等」。G11-a 核对 reuse 确实被市场引用。
        s = series.get(reuse or f"sec_{code}_{kind}")
        if not s:
            return None
        hit = latest_on(s, date)
        if not hit:
            return None
        asof, value = hit
        if not _fresh(asof, date, stale_days):
            return None
        hist = [(d, v) for d, v in s if d <= asof]
        p = pct_rank([v for _d, v in hist], value, window, base)
        if p is None:
            return None
        return {"value": value, "pct": p, "asof": asof, "n": len(hist),
                "window": _span_label(hist)}

    rows: List[dict] = []
    missing: List[str] = []
    for sec in sec_cfg.get("sectors") or []:
        code = str(sec.get("code") or "").strip()
        if not code:
            continue
        low = code.lower()
        by = str(sec.get("by") or "PE").upper()
        pe = measure(low, "pe", sec.get("reuse"))
        pb = measure(low, "pb", sec.get("reuse_pb"))
        main = pe if by == "PE" else pb
        if main is None:
            missing.append(sec.get("name") or code)
            continue

        spread = (pe["pct"] - pb["pct"]) if (pe and pb) else None
        div = _divergence(spread, str(sec.get("type") or ""), hints, div_hi, div_lo)
        tier = _tier(main["pct"], tiers)
        bg, fg = TIER_STYLE.get(tier, DEFAULT_STYLE)
        roe = latest_on(series.get(f"sec_{low}_roe") or [], date)
        dy = latest_on(series.get(f"sec_{low}_dy") or [], date)
        if roe and not _fresh(roe[0], date, stale_days):
            roe = None
        if dy and not _fresh(dy[0], date, stale_days):
            dy = None

        rows.append({
            "code": code,
            "name": sec.get("name") or code,
            "market": sec.get("market") or "",
            "type": sec.get("type") or "",
            "by": by,
            "value": main["value"],
            "pct": main["pct"],
            "tier": tier,
            "tier_bg": bg,
            "tier_fg": fg,
            "pe": pe["value"] if pe else None,
            "pe_pct": pe["pct"] if pe else None,
            "pb": pb["value"] if pb else None,
            "pb_pct": pb["pct"] if pb else None,
            "spread": spread,
            "div_key": div["key"],
            "div_label": div["label"],
            "div_note": div["note"],
            "roe": roe[1] if roe else None,
            "dy": dy[1] if dy else None,
            "asof": main["asof"],
            "window": main["window"],
            "n": main["n"],
        })

    rows.sort(key=lambda r: (r["pct"], r["name"]))
    cheap = [r for r in rows if r["pct"] <= 20.0]
    low_e = [r for r in rows if r["div_key"] == "low_e"]
    hi_e = [r for r in rows if r["div_key"] == "hi_e"]

    if not rows:
        summary = "板块层没有可用序列（检查 dj 源与 sectors.yaml 的 code）"
    else:
        # 两个计数是独立的：低估看「主看指标低」，背离看「两个指标差得远」。
        # 写成「低估 N 个（其中背离 M）」会让人以为 M 是 N 的子集。
        summary = (f"共 {len(rows)} 个指数 · 低估 {len(cheap)}"
                   f" · 背离 {len(low_e) + len(hi_e)}（谷底 {len(low_e)}、高位 {len(hi_e)}）")

    wins = sorted({r["window"] for r in rows})
    return {
        "rows": rows,
        "cheap": cheap,
        "low_e": low_e,
        "hi_e": hi_e,
        "missing": missing,
        "summary": summary,
        "window_label": "/".join(wins) if wins else "—",
        "report_limit": int(settings.get("report_limit", 10)),
        "div_hi": div_hi,
        "div_lo": div_lo,
    }


def report_rows(built: dict) -> List[dict]:
    """日报里只列「便宜的头部 + 全部背离行」——全表几十行在日报里没人读。"""
    limit = built["report_limit"]
    head = built["rows"][:limit]
    extra = [r for r in built["rows"][limit:] if r["div_key"]]
    return head + extra