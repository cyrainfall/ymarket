"""Markdown 日报 + 聊天摘要。"""
from __future__ import annotations

import datetime as dt
from typing import Dict, List, Optional

from .core import (BANDS, DIV_HI, DIV_LO, asof_by_market, band_of, contagion, latest_on,
                   liquidity_light, opportunity, pct_rank, sync_ratio, valuation_keys,
                   window_span)
from .sectors import report_rows

BAND_ICON = {
    "平静": "🟢",
    "中性": "⚪",
    "偏谨慎": "🟡",
    "紧张": "🟠",
    "恐慌": "🔴",
    "极度恐慌": "🟥",
    "无数据": "·",
}

DIM_ICON = ("▁", "▂", "▃", "▄", "▅", "▆", "▇", "█")


def _spark(pcts: List[Optional[float]]) -> str:
    """把一串分位整成 mini 条形（0-100）。"""
    out = []
    for p in pcts:
        if p is None:
            out.append("·")
        else:
            idx = min(len(DIM_ICON) - 1, int(p / 100 * len(DIM_ICON)))
            out.append(DIM_ICON[idx])
    return "".join(out)


def _fmt(v: Optional[float], nd: int = 2) -> str:
    if v is None:
        return "—"
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    return f"{v:.{nd}f}"


def _pct_str(p: Optional[float]) -> str:
    return "—" if p is None else f"{p:.0f}"


def _top_dims(dims: List[dict], n: int = 2) -> str:
    scored = [d for d in dims if d["pctile"] is not None]
    if not scored:
        return "—"
    scored.sort(key=lambda d: d["pctile"] * d["w"], reverse=True)
    return " · ".join(f"{d['label']} {d['pctile']:.0f}" for d in scored[:n])


def build_report(
    cfg: dict,
    meta: Dict[str, dict],
    series: Dict[str, list],
    scored: Dict[str, dict],
    date: str,
    status: Dict[str, str],
    notes: List[str],
    score_history: Dict[str, list],
    sectors: Optional[dict] = None,
) -> str:
    st = cfg["settings"]
    today = scored.get(date) or {}
    con = contagion(today, cfg)
    sync = sync_ratio(score_history)

    order = list(cfg["markets"].keys())
    L: List[str] = []
    L.append(f"# 市场恐慌监控 · {date}")
    L.append("")
    L.append(
        f"> **{con['level']}** — 各市场恐慌分均值 {_fmt(con['avg'], 0)}，最高 "
        f"{_fmt(con['max'], 0)}；{con['n']} 个市场有分，"
        f"{len(con['hot'])} 个 ≥{st['alert_score']:.0f} 分位。"
    )
    if sync is not None:
        L.append(f"> 近 20 日各市场恐慌分变化同向率 **{sync:.0f}%**"
                 f"{'（共振明显）' if sync >= 75 else '（分化）' if sync <= 60 else ''}。")
    asofs = asof_by_market(today)
    if asofs:
        L.append("> 数据截至：" + " · ".join(
            f"{cfg['markets'][k]['name']} {asofs[k][5:]}" for k in order if k in asofs))
    L.append("")

    # ---------------------------------------------------------------- 一
    L.append("## 一、分市场")
    L.append("")
    L.append("| 市场 | 恐慌分 | 状态 | 覆盖权重 | 主导维度 |")
    L.append("|---|---:|---|---:|---|")
    for mkey in order:
        v = today.get(mkey) or {}
        score = v.get("score")
        icon = BAND_ICON.get(band_of(score)[0], "·")
        cov = v.get("coverage") or 0
        cov_str = f"{cov*100:.0f}%" + (" ⚠️" if cov < 0.6 else "")
        L.append(
            f"| {cfg['markets'][mkey]['name']} | {_fmt(score, 0)} | "
            f"{icon} {band_of(score)[0]} | {cov_str} | {_top_dims(v.get('dims') or [])} |"
        )
    L.append("")

    # ---------------------------------------------------------------- 二
    L.append("## 二、维度分位（0–100，越高越恐慌）")
    L.append("")
    L.append("| 市场 | 维度分位 |")
    L.append("|---|---|")
    for mkey in order:
        v = today.get(mkey) or {}
        dims = [d for d in (v.get("dims") or []) if d["w"] > 0]
        if not dims:
            L.append(f"| {cfg['markets'][mkey]['name']} | — |")
            continue
        cells = []
        for d in dims:
            p = d["pctile"]
            mark = "**" if p is not None and p >= 85 else ""
            cells.append(f"{d['label']} {mark}{_pct_str(p)}{mark}")
        L.append(f"| {cfg['markets'][mkey]['name']} | {' · '.join(cells)} |")
    L.append("")

    # ---------------------------------------------------------------- 三
    L.append("## 三、跨市场")
    L.append("")
    if con["hot"]:
        names = "、".join(cfg["markets"][k]["name"] for k in con["hot"])
        L.append(f"- **≥{st['alert_score']:.0f} 分位**：{names}")
    else:
        L.append(f"- **≥{st['alert_score']:.0f} 分位**：暂无")
    if con["elevated"]:
        names = "、".join(cfg["markets"][k]["name"] for k in con["elevated"])
        L.append(f"- **≥60 分位**：{names}")
    if con["n"] and len(con["hot"]) >= int(st["systemic_count"]):
        L.append("- ⚠️ 多市场同时进入恐慌区，属于**系统性**而非局部事件，优先看信用与流动性维度。")
    L.append("")

    # ---------------------------------------------------------------- 四
    # ---- 估值（与恐慌分正交的第二轴）
    val_rows = []
    for mkey in order:
        m = cfg["markets"][mkey]
        vkey = m.get("valuation")
        s_v = series.get(vkey) if vkey else None
        if not s_v:
            continue
        hit = latest_on(s_v, date)
        if not hit:
            continue
        asof, pe = hit
        hist = [v for d, v in s_v if d <= asof]
        p = pct_rank(hist, pe, st["pct_window"], st["min_obs"])
        if p is None:
            continue
        erp_txt = "—"
        ekey = m.get("erp")
        s_e = series.get(ekey) if ekey else None
        if s_e:
            hit_e = latest_on(s_e, date)
            if hit_e:
                e_asof, e_val = hit_e
                e_hist = [v for d, v in s_e if d <= e_asof]
                ep = pct_rank(e_hist, e_val, st["pct_window"], st["min_obs"])
                erp_txt = f"{e_val:+.2f}%"
                if ep is not None:
                    erp_txt += f"（{ep:.0f}）"
        pb = pb_p = None
        pkey = m.get("valuation_pb")
        if pkey and series.get(pkey):
            hit_b = latest_on(series[pkey], date)
            if hit_b:
                b_asof, pb = hit_b
                b_hist = [v for d, v in series[pkey] if d <= b_asof]
                pb_p = pct_rank(b_hist, pb, st["pct_window"], st["min_obs"])
        spread = (p - pb_p) if pb_p is not None else None
        div = ""
        if spread is not None and spread >= DIV_HI:
            div = "盈利谷底型"
        elif spread is not None and spread <= DIV_LO:
            div = "盈利高位型"
        val_rows.append(
            (mkey, m["name"], (today.get(mkey) or {}).get("score"), pe, p, asof, erp_txt,
             pb, pb_p, spread, div)
        )

    if val_rows:
        L.append("## 四、估值 × 恐慌")
        L.append("")
        L.append("| 市场 | 恐慌分 | PE | PB | 估值分位 | 背离 | 风险溢价 | 所在象限 |")
        L.append("|---|---:|---:|---:|---|---|---:|---|")
        for _k, name, score, pe, p, _a, erp_txt, pb, pb_p, spread, div in sorted(
                val_rows, key=lambda r: -r[4]):
            hot = score is not None and score >= 60
            zone = ("恐慌 · 偏贵（最差）" if hot and p >= 50 else
                    "恐慌 · 偏便宜（机会）" if hot else
                    "平静 · 偏贵" if p >= 50 else "平静 · 偏便宜")
            sc = "—" if score is None else f"{score:.0f}"
            pb_txt = "—" if pb is None else f"{pb:.2f}"
            vp_txt = f"**{p:.0f}**" + (" —" if pb_p is None else f" / {pb_p:.0f}")
            div_txt = "—" if not div else f"{div}（{spread:+.0f}）"
            L.append(f"| {name} | {sc} | {pe:.2f} | {pb_txt} | {vp_txt} | {div_txt} | "
                     f"{erp_txt} | {zone} |")
        lo = min(r[4] for r in val_rows)
        hi = max(r[4] for r in val_rows)
        L.append("")
        if hi - lo >= 20:
            L.append(
                f"> 同样是「恐慌」，估值分位却横跨 {lo:.0f}–{hi:.0f}。"
                f"恐慌分只说明市场情绪，不说明价格合不合适——这两个轴要分开看。"
            )
        else:
            L.append(f"> 各市场估值分位集中在 {lo:.0f}–{hi:.0f}，情绪与价格判断方向一致。")
        L.append("")
        L.append(
            f"> PE 与 PB 同源同窗（周频，约 10 年），所以「估值分位」写成 **PE / PB** 两个数；"
            f"两者不同源时相减毫无意义，G10-a 会拦。"
            f"估值与恐慌正交，**不进恐慌分**；它回答「贵不贵」，不回答「会不会跌」。"
            f"风险溢价 = 盈利收益率(100/PE) − 本币无风险利率（港股/美股 用美债），"
            f"括号内是它的历史分位——越高越便宜。"
        )
        L.append("")
        lo_e = [r for r in val_rows if r[10] == "盈利谷底型"]
        hi_e = [r for r in val_rows if r[10] == "盈利高位型"]
        if lo_e or hi_e:
            L.append(
                f"> **背离 = PE 分位 − PB 分位，它读的是盈利相对净资产的位置**"
                f"（PE = PB / ROE）。差值为正说明 ROE 在历史低位：价格没怎么跌，"
                f"是分母掉下去了——所以「贵」可能是盈利在谷底，不是价格在高处。"
                f"差值为负则相反：便宜可能来自盈利在顶部。"
                f"{'谷底型：' + '、'.join(f'{r[1]}（{r[9]:+.0f}）' for r in lo_e) + '。' if lo_e else ''}"
                f"{'高位型：' + '、'.join(f'{r[1]}（{r[9]:+.0f}）' for r in hi_e) + '。' if hi_e else ''}"
                f"背离阈值 ±{DIV_HI:.0f}，超过就必须写出来（G10-b 判）。"
            )
            L.append("")

    # ---- 机会窗：把「恐慌 × 估值」翻译成排序与条件
    opp = opportunity(cfg, series, today, date)
    if opp["rows"]:
        L.append("### 机会窗")
        L.append("")
        # 流动性是全局条件，逐行重复一遍只会淹掉真正逐市场不同的那几条。
        liq_tone = opp["liq"]["tone"]
        if liq_tone == "偏紧":
            L.append(f"> 流动性整体**偏紧**（{opp['liq']['tight']}/{opp['liq']['n']} 项在紧侧）："
                     f"折价可能继续扩大，兑现要等。")
        elif liq_tone == "宽松":
            L.append(f"> 流动性整体**宽松**（{opp['liq']['loose']}/{opp['liq']['n']} 项在松侧）："
                     f"折价有修复的钱。")
        L.append("")
        L.append("| 市场 | 恐慌分 | 估值分位（PE / PB） | 背离 | ERP（分位） | 盈利同比 | 机会窗 | 判定 | 逐市场条件 |")
        L.append("|---|---:|---|---|---:|---:|---:|---|---|")
        for r in opp["rows"]:
            erp_txt = "—"
            if r["erp"] is not None:
                erp_txt = f'{r["erp"]:+.2f}%'
                if r["erp_pct"] is not None:
                    erp_txt += f'（{r["erp_pct"]:.0f}）'
            earn_txt = "—" if r["earn"] is None else f'{r["earn"]:+.1f}%'
            own = [c for c in r["conds"] if not c.startswith("流动性")]
            conds = "；".join(own[:2]) or "—"
            pb_cell = (f'{r["val_pct"]:.0f}' if r["pb_pct"] is None
                       else f'{r["val_pct"]:.0f} / {r["pb_pct"]:.0f}')
            div_cell = "—" if not r["div"] else f'{r["div_label"]}（{r["spread"]:+.0f}）'
            L.append(
                f'| {r["name"]} | {_fmt(r["score"], 0)} | {pb_cell} | {div_cell} | {erp_txt} | '
                f'{earn_txt} | {_fmt(r["opp"], 0)} | {r["zone_text"]} | {conds} |'
            )
        L.append("")
        L.append(f"> **{opp['summary']}**")
        L.append("")
        L.append(
            f"> 机会窗 = 0.5×恐慌分 + 0.5×(100−估值分位)，**只用来排序**，没有回测过，"
            f"也不是收益预测。它刻意不含流动性与盈利——"
            f"那两项决定「能不能兑现」，所以单列成兑现条件（流动性：{opp['liq']['tone'] or '数据不足'}）。"
            f"判定用「恐慌 ≥60 / 估值分位 <50」切四区：机会（恐慌且便宜）、陷阱（恐慌但贵）、"
            f"等待（便宜但没人怕）、回避（又贵又不慌）。"
        )
        L.append("")
        if opp["top"]:
            L.append(f"> 「{opp['top']['name']}」在什么条件下会失效："
                     + "；".join(opp["top"]["breaks"]) + "。")
            L.append("")

    watch = []
    skip = valuation_keys(cfg)      # 估值/ERP/盈利已有专节，跨资产里不再重复
    for metric in cfg.get("watchlist", []):
        if metric["key"] in skip or metric.get("retired"):
            continue
        s = series.get(metric["key"])
        if not s:
            continue
        hit = latest_on(s, date)
        if not hit:
            continue
        asof, value = hit
        hist = [v for d, v in s if d <= asof]
        mo = int(metric.get("min_obs") or st["min_obs"])
        p = pct_rank(hist, value, st["pct_window"], mo)
        prev = [v for d, v in s if d < asof]
        chg = (value - prev[-1]) if prev else None
        watch.append((
            metric["label"], value, p, asof, chg,
            window_span(s, st["pct_window"]),
            metric.get("family", ""), bool(metric.get("invert")),
        ))
    liq = [w for w in watch if w[6] == "流动性"]
    watch = [w for w in watch if w[6] != "流动性"]
    liq_light = liquidity_light(cfg, series, date)

    liq_rows = {x[0]: x for x in liq}
    units = {m["key"]: m.get("unit") for m in (cfg.get("watchlist") or [])}
    if liq:
        L.append("## 五、流动性")
        L.append("")
        L.append("看的是「恐慌能持续多久」，不是「有多怕」。方向已统一成**越宽松越靠右**。")
        L.append("")
        # 美元 / 中国 分开成小表：两组量纲、频率、传导链条都不同，
        # 并列进一张表会被读成「同一个流动性」的两个侧面。
        for g in liq_light["groups"]:
            gtone = g["tone"] or "数据不足"
            L.append(f"### {g['key']} — {gtone}"
                     f"（{g['loose']} 宽松 / {g['tight']} 偏紧 / 共 {g['n']} 项）")
            L.append("")
            L.append("| 指标 | 最新 | 较上期 | 宽松分位 | 状态 | 窗口 | 数据日 |")
            L.append("|---|---:|---:|---:|---|---|---|")
            for row in g["rows"]:
                meta = liq_rows.get(row["label"])
                shown = row["loose"]
                tone = ("宽松" if shown >= 70 else "偏紧" if shown <= 30 else "中性")
                chg = meta[4] if meta else None
                unit = units.get(row["key"]) or ""
                name = f"{row['label']}（{unit}）" if unit else row["label"]
                L.append(
                    f"| {name} | {_fmt(row['value'])} | "
                    f"{'—' if chg is None else f'{chg:+,.2f}'} | {_pct_str(shown)} | "
                    f"{tone} | {row['window']} | {row['asof']} |"
                )
            L.append("")
        L.append(
            "> 这一节的分位都已统一成「**宽松分位**」：越高越有利于风险资产，"
            "与上面几节的读法正好相反（那边是越高越危险）。"
            "NFCI 低位=宽松、剪刀差收窄=钱在活化，这两项做了翻转；"
            "RRP 见底与准备金下降本身就是收紧，按原值算。"
            "「窗口」短于 1 年的项，分位只在很短的样本里比较，只能看方向不能看绝对高低。"
        )
        L.append("")
        L.append(
            "> **两组不能加总。** 美元侧是融资条件与美联储资产负债表（周度、"
            "全球风险资产的分母），中国侧是货币信用与景气（月度、约滞后一个月）。"
            "两边的「偏紧」不是同一件事：一个说全球美元融资的边际，"
            "一个说人民币信用能不能变成盈利。「共 N 项」只是计数，不是打分。"
        )
        L.append("")

    # ---- 板块机会：市场层之外的第二个尺度
    if sectors and sectors.get("rows"):
        sr = report_rows(sectors)
        L.append("## 六、板块机会（候选池，不进恐慌分）")
        L.append("")
        L.append(f"> {sectors['summary']}。窗口 {sectors['window_label']}（周频原始序列，"
                 f"分位由我们自己算，没用上游算好的）。")
        L.append("")
        L.append("| 指数 | 市场 | 类型 | 主看 | 分位 | 档 | ROE | 股息率 | 背离 | 数据日 |")
        L.append("|---|---|---|---|---:|---|---:|---:|---|---|")
        for r in sr:
            roe = "—" if r["roe"] is None else f'{r["roe"]*100:.1f}%'
            dy = "—" if r["dy"] is None else f'{r["dy"]*100:.2f}%'
            div = r["div_label"]
            if r["div_key"]:
                div += f'（{r["spread"]:+.0f}）'
            L.append(
                f'| {r["name"]} | {r["market"]} | {r["type"]} | {r["by"]} {r["value"]:,.2f} | '
                f'{r["pct"]:.0f} | {r["tier"]} | {roe} | {dy} | {div} | {r["asof"]} |'
            )
        L.append("")
        L.append(
            "> 表里 63 个指数分三类：**宽基 21**（问「大中小盘、成长价值、哪个市场这个尺度上便宜」）、"
            "**行业 24**（问「这条产业便宜了没」）、**策略/红利 18**。宽基那一行的分位不是"
            "「某个行业见底」，是整条指数相对自己历史的位置——**两类不能混着读**。"
            "沪深300 / 恒生 / 标普500 直接借用第四节的市场级序列（不另存一份），"
            "所以两处的数由构造保证相等。"
        )
        L.append("")
        L.append(
            "> **每个指数前面写着 PE 或 PB，是因为一把尺子量不了全部。**"
            "同一个指数，PE 分位与 PB 分位能差 60 个点：中证煤炭两者一致（都贵），"
            "基本面60 是 PE 36 / PB 1.6（背离）。PE 无意义的（如国证地产 pe=0）"
            "和红利/价值类一律看 PB——后者的定价核心本来就是「净资产折价 + 现金回报」。"
        )
        L.append("")
        L.append(
            f"> **「背离」= PE 分位 − PB 分位，它等于盈利相对净资产的位置**"
            f"（PE = PB / ROE）。差值为正说明 ROE 在历史低位：价格没怎么跌，"
            f"是分母掉下去了。这一条**不带方向**——周期行业在底部就是这样（该看），"
            f"成长行业这样是价值陷阱的形状（该防），所以每行必须写清「类型」。"
            f"差值绝对值 ≥{sectors['div_hi']:.0f} 才标出来。"
        )
        L.append("")
        L.append(
            "> **这是候选池，不是结论。** 分位只说明价格相对它自己的历史，"
            "不说明盈利会不会回来。板块分位**不进**恐慌分，也**不进**上节的机会窗排序键："
            f"那是市场层（5 个）的尺度，这里是横截面（{len(sectors['rows'])} 个），"
            f"混起来等于用一个 {len(sectors['rows'])} 选 1 的数字去改 5 选 1 的结论。"
            f"表里只列了最便宜的 {sectors['report_limit']} 行 + 全部背离行，"
            "完整清单在仪表盘的「板块机会」一节。"
        )
        L.append("")

    if watch:
        L.append("## 七、跨资产观察（不并入恐慌分）")
        L.append("")
        L.append("| 指标 | 最新 | 较上期 | 分位 | 窗口 | 数据日 |")
        L.append("|---|---:|---:|---:|---|---|")
        for label, value, p, asof, chg, wl, _f, _i in watch:
            L.append(
                f"| {label} | {_fmt(value)} | "
                f"{'—' if chg is None else f'{chg:+.2f}'} | {_pct_str(p)} | {wl} | {asof} |"
            )
        L.append("")
        L.append(
            "> 「窗口」是这条分位实际拿到的样本跨度：日频指标约 3 年（756 个交易日），"
            "月度指标（估值、中债）是自 2019 起的全量，跨度和日频不是一回事，"
            "不同窗口的分位不能直接横向比大小。"
        )
        L.append("")

    # ---------------------------------------------------------------- 五
    L.append("## 八、指标明细")
    L.append("")
    for mkey in order:
        v = today.get(mkey) or {}
        dims = v.get("dims") or []
        if not dims:
            continue
        L.append(f"### {cfg['markets'][mkey]['name']}")
        L.append("")
        L.append("| 指标 | 当前值 | 3年分位 | 权重 | 数据日 |")
        L.append("|---|---:|---:|---:|---|")
        for d in dims:
            w = d["w"]
            wn = f"{w*100:.0f}%" if w > 0 else "存史"
            L.append(
                f"| {d['label']} | {_fmt(d['value'])} | {_pct_str(d['pctile'])} | "
                f"{wn} | {d['asof']} |"
            )
        L.append("")

    # ---------------------------------------------------------------- 六
    L.append("## 九、数据源状态")
    L.append("")
    L.append("| 源 | 状态 |")
    L.append("|---|---|")
    for k in sorted(status):
        L.append(f"| `{k}` | {status[k]} |")
    L.append("")
    if notes:
        L.append("**缺口与提示**")
        L.append("")
        for n in notes:
            L.append(f"- {n}")
        L.append("")

    L.append("---")
    L.append("")
    L.append(
        f"分位窗口 {st['pct_window']} 交易日（约 3 年），最少样本 {st['min_obs']}；"
        "分数 = 各维度分位按权重加权，覆盖权重 <60% 标 ⚠️。"
    )
    L.append("")
    L.append(
        "> 恐慌分高只说明市场悲观，**不等于见底**。本报告是风险状态仪表，不是买卖信号。"
    )
    L.append("")
    L.append(f"_生成于 {dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · ymarket_")
    L.append("")
    return "\n".join(L)


def build_digest(
    cfg: dict,
    series: Dict[str, list],
    scored: Dict[str, dict],
    date: str,
    status: Dict[str, str],
    score_history: Dict[str, list],
    sectors: Optional[dict] = None,
) -> str:
    """聊天里推的紧凑版。控制在 25 行内。"""
    st = cfg["settings"]
    today = scored.get(date) or {}
    con = contagion(today, cfg)
    sync = sync_ratio(score_history)
    order = list(cfg["markets"].keys())

    L = [f"📊 市场恐慌监控 · {date}"]
    con_line = f"综合：{con['level']}（{len(con['hot'])}/{con['n']} 市场 ≥{st['alert_score']:.0f} 分位"
    if con["avg"] is not None:
        con_line += f"，均值 {con['avg']:.0f}"
    con_line += "）"
    if sync is not None:
        con_line += f" · 20日同向率 {sync:.0f}%"
    L.append(con_line)
    L.append("")

    for mkey in order:
        v = today.get(mkey) or {}
        score = v.get("score")
        icon = BAND_ICON.get(band_of(score)[0], "·")
        det = _top_dims(v.get("dims") or [], 2)
        L.append(f"{icon} {cfg['markets'][mkey]['name']:<4} {_fmt(score, 0):>3}  "
                 f"{band_of(score)[0]:<4} {det}")

    wl = []
    val_keys = valuation_keys(cfg)
    for metric in cfg.get("watchlist", []):
        if metric["key"] in val_keys or metric.get("retired"):
            continue          # 估值/ERP/盈利已经有单独一行；retired 冻结为史，不再展示
        s = series.get(metric["key"])
        if not s:
            continue
        hit = latest_on(s, date)
        if not hit:
            continue
        asof, value = hit
        hist = [v for d, v in s if d <= asof]
        p = pct_rank(hist, value, st["pct_window"], st["min_obs"])
        shown = None if p is None else (100 - p if metric.get("invert") else p)
        wl.append((metric["label"], value, p, metric.get("family", ""), shown,
                   metric.get("group") or "", metric.get("short") or metric["label"]))
    vals = []
    for mkey in cfg["markets"]:
        m = cfg["markets"][mkey]
        vkey = m.get("valuation")
        s_v = series.get(vkey) if vkey else None
        if not s_v:
            continue
        hit = latest_on(s_v, date)
        if not hit:
            continue
        asof, pe = hit
        hist = [v for d, v in s_v if d <= asof]
        p = pct_rank(hist, pe, st["pct_window"], st["min_obs"])
        if p is not None:
            item = f"{m['name']} PE {pe:.1f}（{p:.0f}）"
            pkey = m.get("valuation_pb")
            if pkey and series.get(pkey):
                hit_b = latest_on(series[pkey], date)
                if hit_b:
                    b_hist = [v for d, v in series[pkey] if d <= hit_b[0]]
                    bp = pct_rank(b_hist, hit_b[1], st["pct_window"], st["min_obs"])
                    if bp is not None:
                        item += f"/PB（{bp:.0f}）"
            ekey = m.get("erp")
            s_e = series.get(ekey) if ekey else None
            if s_e:
                hit_e = latest_on(s_e, date)
                if hit_e:
                    item += f" ERP {hit_e[1]:+.1f}%"
            vals.append(item)
    if vals:
        L.append("")
        L.append("估值：" + " · ".join(vals) + "  ← 越高越贵")

    # 板块单独一行：它是横截面（42 选 1），与市场层（5 选 1）不是一个尺度，
    # 塞进「估值」那一串会被读成同一把尺子。
    if sectors and sectors.get("rows"):
        sr = sectors["rows"]
        cheap = sectors["cheap"]
        if cheap:
            body = " · ".join(f'{r["name"]} {r["by"]} {r["pct"]:.0f}' for r in cheap[:4])
        else:
            body = f'最低 {sr[0]["name"]} {sr[0]["by"]} {sr[0]["pct"]:.0f}'
        extra = ""
        if sectors["low_e"]:
            extra = "｜背离：" + "、".join(r["name"] for r in sectors["low_e"][:3])
        L.append("")
        L.append(f"板块：低估 {len(cheap)}/{len(sr)}（{body}）{extra}  ← 候选池，非信号")

    opp = opportunity(cfg, series, today, date)
    if opp["rows"]:
        bits = []
        for r in opp["rows"][:3]:
            bits.append(
                f'{r["name"]} {_fmt(r["opp"], 0)}（{r["zone_text"]}·估值{r["val_pct"]:.0f}）')
        L.append("")
        L.append("机会窗：" + " · ".join(bits) + "  ← 排序键，非收益预测")

    # 流动性单独一行：它的分位方向与其它各节相反（越高越宽松），
    # 混进「跨资产」那一串里，7 和 94 会被读成同一把尺子。
    liq = [x for x in wl if x[3] == "流动性"]
    wl = [x for x in wl if x[3] != "流动性"]
    if liq:
        # 按配置里的 group 归并：美元 / 中国 的两组量纲不可加总，
        # 混在一条串里，读者会把「M2 的 4 分位」和「RRP 的 7 分位」当成同一把尺子。
        by_group: Dict[str, list] = {}
        for lbl, _v, _p, _f, shown, grp, short in liq:
            by_group.setdefault(grp or "未分组", []).append((short, shown))
        bits = []
        for grp, items in by_group.items():
            tight = sum(1 for _s, v in items if v is not None and v <= 30)
            loose = sum(1 for _s, v in items if v is not None and v >= 70)
            tone = ("宽松" if loose > tight and loose * 2 >= len(items) else
                    "偏紧" if tight > loose and tight * 2 >= len(items) else "中性")
            body = " · ".join(f"{s} {_pct_str(v)}" for s, v in items)
            bits.append(f"{grp}{tone}（{body}）")
        L.append("")
        L.append("流动性：" + " · ".join(bits) + "  ← 越高越宽松")
    if wl:
        # 按「离中位多远」排序：摘要的价值在最极端的那几个，而不是配置里的前几个。
        # 按顺序截断会把刚补上的信用利差（常年排在列表末尾）永远挡在外面。
        wl.sort(key=lambda x: (x[2] is None, -abs((x[2] if x[2] is not None else 50.0) - 50.0)))
        L.append("")
        L.append("跨资产：" + " · ".join(
            f"{lbl} {_fmt(v)}（{_pct_str(p)}）" for lbl, v, p, _f, _s, _g, _sh in wl[:5]))

    fails = [k for k, v in status.items() if v.startswith("FAIL") or v.startswith("SKIP")]
    if fails:
        # 「待补」只对能补的成立。当日快照（snapshot: true）没有历史接口，
        # 今天没采到就是永久少一天——写成「待补」等于让人以为明天跑一次就有了。
        snap = {
            x.get("raw")
            for m in (cfg.get("markets") or {}).values()
            for x in (m.get("metrics") or [])
            if x.get("snapshot")
        }
        lost = [k for k in fails if k in snap]
        pending = [k for k in fails if k not in snap]
        if pending:
            L.append("")
            L.append("待补：" + " · ".join(f"`{k}`" for k in pending))
        if lost:
            L.append("")
            L.append(
                "已永久缺失：" + " · ".join(f"`{k}`" for k in lost)
                + "（当日快照，源当天没给就补不回来；见 src/gaps.yaml）"
            )

    L.append("")
    L.append("完整日报 → deliver/%s/report.md ｜ 仪表盘 → deliver/latest/dashboard.html" % date)
    return "\n".join(L)
