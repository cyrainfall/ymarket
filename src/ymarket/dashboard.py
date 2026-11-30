"""自包含 HTML 仪表盘：不引用任何外部资源，双击即可离线打开。"""
from __future__ import annotations

import datetime as dt
import html
import math
from typing import Dict, List, Optional

from .core import (asof_by_market, band_of, contagion, latest_on, liquidity_light,
                   opportunity, pct_rank, sync_ratio, valuation_keys, window_span)

CSS = """
:root{
  --bg:#0b1020; --panel:#121a2e; --panel2:#0f1728; --line:#22304d;
  --tx:#e6ecf7; --tx2:#9aa8bf; --tx3:#64748b;
  --ok:#2e9e6b; --warn:#e07b39; --bad:#d64545;
}
*{box-sizing:border-box;margin:0;padding:0}
body{
  background:var(--bg); color:var(--tx);
  font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",
       "Hiragino Sans GB","Microsoft YaHei",sans-serif;
  padding:28px 32px 48px; max-width:1360px; margin:0 auto;
  -webkit-font-smoothing:antialiased;
}
h1,h2{font-weight:650;letter-spacing:.01em}
a{color:#7aa2f7;text-decoration:none}

header{border-bottom:1px solid var(--line);padding-bottom:18px;margin-bottom:24px}
.htop{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap}
h1{font-size:22px}
.date{color:var(--tx2);font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px}
.pill{
  display:inline-block;padding:3px 11px;border-radius:999px;font-size:12px;
  font-weight:600;border:1px solid currentColor;
}
.hmeta{margin-top:12px;display:flex;gap:22px;flex-wrap:wrap;color:var(--tx2);font-size:12.5px}
.hmeta b{color:var(--tx);font-weight:600}

section{margin-top:30px}
h2{font-size:15px;color:var(--tx);margin-bottom:12px;display:flex;align-items:center;gap:8px}
h2 small{color:var(--tx3);font-weight:400;font-size:12px}

.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(232px,1fr));gap:14px}
.card{
  background:linear-gradient(180deg,var(--panel) 0%,var(--panel2) 100%);
  border:1px solid var(--line);border-radius:14px;padding:16px 16px 12px;
  position:relative;overflow:hidden;
}
.card::before{
  content:"";position:absolute;inset:0 0 auto 0;height:3px;
  background:var(--c);opacity:.85;
}
.ch{display:flex;justify-content:space-between;align-items:center;margin-bottom:2px}
.mname{font-size:14.5px;font-weight:600}
.band{font-size:11.5px;font-weight:600;color:var(--c)}
.gauge{display:block;width:132px;margin:2px auto 0}
.gnum{font:700 27px/1 ui-monospace,SFMono-Regular,Menlo,monospace;fill:var(--tx)}
.gsub{font-size:10px;fill:var(--tx3)}
.spark{display:block;width:100%;height:40px;margin-top:6px}
.dims{margin-top:10px;border-top:1px solid var(--line);padding-top:9px;display:grid;gap:5px}
.dim{display:flex;align-items:center;gap:7px;font-size:11.5px;color:var(--tx2)}
.dim .n{flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dim .bar{width:54px;height:5px;border-radius:3px;background:#1c2740;overflow:hidden;flex:none}
.dim .bar i{display:block;height:100%;border-radius:3px}
.dim .v{width:24px;text-align:right;font-family:ui-monospace,Menlo,monospace;color:var(--tx);flex:none}
.nodata{color:var(--tx3);font-size:12px;text-align:center;padding:26px 0}

table{width:100%;border-collapse:collapse;font-size:12.8px}
th,td{padding:7px 10px;text-align:left;border-bottom:1px solid var(--line)}
th{color:var(--tx3);font-weight:500;font-size:11.5px;text-transform:uppercase;letter-spacing:.04em}
td.num,th.num{text-align:right;font-family:ui-monospace,Menlo,monospace}
tbody tr:hover{background:#16203a}
.cell{
  display:flex;align-items:center;justify-content:center;height:34px;
  font-family:ui-monospace,Menlo,monospace;font-size:11.5px;font-weight:600;
}
.cell.na{color:var(--tx3);font-weight:400}
.tag{
  display:inline-block;padding:1px 7px;border-radius:5px;font-size:11px;
  background:#1a2440;color:var(--tx2);font-family:ui-monospace,Menlo,monospace;
}
.two{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:22px;align-items:start}
@media(max-width:900px){.two{grid-template-columns:1fr}}
.note{
  background:var(--panel2);border:1px solid var(--line);border-left:3px solid var(--warn);
  border-radius:0 10px 10px 0;padding:12px 14px;color:var(--tx2);font-size:12.5px;
}
.note ul{margin:6px 0 0 16px}
.note li{margin:3px 0}
footer{margin-top:36px;padding-top:16px;border-top:1px solid var(--line);color:var(--tx3);font-size:11.5px}
.legend{display:flex;gap:16px;align-items:center;flex-wrap:wrap;margin-top:12px;color:var(--tx3);font-size:11.5px}
.legend i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px;vertical-align:middle}
.dotplot{display:block;width:100%;height:auto;margin-top:2px}
.quad{display:block;width:100%;height:auto;margin-top:2px}
.cap{margin-top:10px;color:var(--tx3);font-size:11.5px;line-height:1.7}
.obar{display:inline-block;width:50px;height:6px;border-radius:3px;background:#1c2740;
  overflow:hidden;vertical-align:middle;margin-right:7px}
.obar i{display:block;height:100%;border-radius:3px}
.opphead{border:1px solid var(--line);border-left-width:3px;border-radius:0 10px 10px 0;
  background:var(--panel2);padding:11px 14px;margin:0 0 14px;font-size:12.8px;
  line-height:1.7;color:var(--tx2)}
.opphead b{color:var(--tx)}
.opphead.opp{border-left-color:var(--ok)}
.opphead.trap{border-left-color:var(--bad)}
.opphead.wait{border-left-color:#3fbf8f}
.opphead.avoid{border-left-color:#c9a227}
.mini{color:var(--tx3);font-size:10.5px;margin-left:4px;
  font-family:ui-monospace,Menlo,monospace}
tr.r-opp td:first-child{border-left:3px solid var(--ok)}
tr.r-trap td:first-child{border-left:3px solid var(--bad)}
tr.r-wait td:first-child{border-left:3px solid #3fbf8f}
tr.r-avoid td:first-child{border-left:3px solid #c9a227}
.zone{font-weight:600;white-space:nowrap}
tr.lgrp td{background:#141d33;border-top:1px solid var(--line);border-bottom:1px solid var(--line);
  padding:9px 10px;font-size:12.5px;color:var(--tx2)}
tr.lgrp b{color:var(--tx);font-size:13px;margin-right:8px}
tr.lgrp:first-child td{border-top:none}
"""


# ------------------------------------------------------------------ 维度族
# 颜色编码「维度族」，位置编码「分位」——两件事各用一条视觉通道，不互相干扰。
# 这是把稀疏网格换成点阵图的理由：网格里颜色只能编码分位，行列又不同构，
# 结果就是 80% 的格子是空的；点阵图没有空格，且维度族一眼可分。
FAMILY_COLORS = {
    "波动率": "#4e8ef7",
    "尾部": "#b06bf2",
    "期限": "#f2a33c",
    "回撤": "#e05c5c",
    "广度": "#3fbf8f",
    "情绪": "#e0c341",
    "利率": "#5fb4c9",
    "其他": "#8a94a6",
}


# ------------------------------------------------------------------ 绘图零件
def _pcolor(p: Optional[float]):
    if p is None:
        return "#1a2338", "#5b6478"
    hue = 200 - 2.0 * p          # 200(冷) -> 0(红)
    light = 74 - p * 0.40        # 74 -> 34
    bg = f"hsl({hue:.0f},62%,{light:.0f}%)"
    fg = "#08101f" if p <= 58 else "#ffffff"
    return bg, fg


def _gauge(score: Optional[float], color: str) -> str:
    r = 42.0
    circ = math.pi * r
    frac = 0.0 if score is None else max(0.0, min(1.0, score / 100.0))
    dash = frac * circ
    val = "—" if score is None else f"{score:.0f}"
    return f"""<svg class="gauge" viewBox="0 0 120 70" aria-label="score {val}">
  <path d="M18,60 A42,42 0 0 1 102,60" fill="none" stroke="#1c2740" stroke-width="9"
        stroke-linecap="round"/>
  <path d="M18,60 A42,42 0 0 1 102,60" fill="none" stroke="{color}" stroke-width="9"
        stroke-linecap="round" stroke-dasharray="{dash:.1f} {circ:.1f}"
        style="transition:stroke-dasharray .3s"/>
  <text x="60" y="54" text-anchor="middle" class="gnum">{val}</text>
  <text x="60" y="66" text-anchor="middle" class="gsub">恐慌分</text>
</svg>"""


def _spark(points: List[tuple], color: str) -> str:
    pts = [(d, s) for d, s in points if s is not None]
    if len(pts) < 2:
        return '<svg class="spark" viewBox="0 0 180 40"></svg>'
    vals = [s for _, s in pts]
    mn, mx = min(vals), max(vals)
    if mx - mn < 1e-9:
        mx = mn + 1.0
    w, h, pad = 180.0, 40.0, 3.0
    n = len(pts)
    coords = []
    for i, (_, s) in enumerate(pts):
        x = pad + (w - 2 * pad) * i / (n - 1)
        y = h - pad - (h - 2 * pad) * (s - mn) / (mx - mn)
        coords.append((x, y))
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    area = f"{pad:.1f},{h-pad:.1f} " + line + f" {w-pad:.1f},{h-pad:.1f}"
    lx, ly = coords[-1]
    return f"""<svg class="spark" viewBox="0 0 180 40" preserveAspectRatio="none">
  <polygon points="{area}" fill="{color}" opacity=".13"/>
  <polyline points="{line}" fill="none" stroke="{color}" stroke-width="1.6"
            stroke-linejoin="round" stroke-linecap="round"/>
  <circle cx="{lx:.1f}" cy="{ly:.1f}" r="2.4" fill="{color}"/>
</svg>"""


def _dims_block(dims: List[dict]) -> str:
    rows = [d for d in dims if d["w"] > 0]
    if not rows:
        return '<div class="nodata">无可用维度</div>'
    out = []
    for d in rows:
        p = d["pctile"]
        bg, _ = _pcolor(p)
        width = 0 if p is None else max(2.0, p)
        val = "—" if p is None else f"{p:.0f}"
        out.append(
            f'<div class="dim"><span class="n">{html.escape(d["label"])}</span>'
            f'<span class="bar"><i style="width:{width:.0f}%;background:{bg}"></i></span>'
            f'<span class="v">{val}</span></div>'
        )
    return '<div class="dims">' + "".join(out) + "</div>"


def _dotplot(cfg: dict, today: dict, order: List[str], fam_of: dict) -> str:
    """每市场一行，横轴是历史分位，一个点一个维度。

    为什么不是网格：各市场指标不同构，强行对齐成表会有 80% 空单元格
    （5 个市场共 19 个维度，并集 16 列、只填满 14 格）。点阵图没有空格，
    且能把「这个市场的恐慌集中在哪一维度」直接看出来。
    """
    row_h, top = 46.0, 40.0
    x0, x1 = 72.0, 700.0
    w = 900.0
    h = top + row_h * len(order) + 8
    span = x1 - x0

    def X(p: float) -> float:
        return x0 + span * max(0.0, min(100.0, p)) / 100.0

    out: List[str] = [
        f'<svg class="dotplot" viewBox="0 0 {w:.0f} {h:.0f}" role="img" '
        f'aria-label="各市场维度分位分布">'
    ]
    # 区间背景：左边空不代表没画，代表"没有市场处在平静区"
    out.append(
        f'<rect x="{X(0):.1f}" y="28" width="{X(40) - X(0):.1f}" height="{h - 32:.1f}" '
        f'fill="#2e9e6b" opacity=".055"/>'
    )
    out.append(
        f'<rect x="{X(85):.1f}" y="28" width="{X(100) - X(85):.1f}" height="{h - 32:.1f}" '
        f'fill="#d64545" opacity=".085"/>'
    )
    out.append(
        f'<text x="{(X(85) + X(100)) / 2:.1f}" y="18" text-anchor="middle" '
        f'style="font:9.5px -apple-system,PingFang SC,sans-serif;fill:#b06060">恐慌区</text>'
    )
    out.append(
        f'<text x="{(X(0) + X(40)) / 2:.1f}" y="18" text-anchor="middle" '
        f'style="font:9.5px -apple-system,PingFang SC,sans-serif;fill:#4a7d65">平静区</text>'
    )

    # 轴与参考线
    for t in (0, 25, 50, 75, 100):
        x = X(t)
        out.append(
            f'<text x="{x:.1f}" y="24" text-anchor="middle" '
            f'style="font:10px ui-monospace,Menlo,monospace;fill:#64748b">{t}</text>'
        )
        stroke = "#2a3a5c" if t in (0, 50, 100) else "#1c2740"
        dash = "" if t in (0, 100) else ' stroke-dasharray="3 4"'
        out.append(
            f'<line x1="{x:.1f}" y1="30" x2="{x:.1f}" y2="{h - 4:.1f}" '
            f'stroke="{stroke}" stroke-width="1"{dash}/>'
        )

    for i, mkey in enumerate(order):
        v = today.get(mkey) or {}
        y = top + i * row_h
        yc = y + row_h / 2
        if i % 2 == 0:
            out.append(
                f'<rect x="0" y="{y:.1f}" width="{w:.0f}" height="{row_h:.1f}" '
                f'fill="#101828" opacity=".55"/>'
            )
        name = cfg["markets"][mkey]["name"]
        out.append(
            f'<text x="4" y="{yc - 2:.1f}" style="font:12.5px -apple-system,'
            f'PingFang SC,sans-serif;fill:#e6ecf7;font-weight:600">{html.escape(name)}</text>'
        )

        dims = [d for d in (v.get("dims") or []) if d["w"] > 0]
        scored = [d for d in dims if d["pctile"] is not None]
        pending = [d for d in dims if d["pctile"] is None]
        if pending:
            out.append(
                f'<text x="4" y="{yc + 13:.1f}" style="font:9px -apple-system,'
                f'PingFang SC,sans-serif;fill:#64748b">缺 {len(pending)} 维</text>'
            )

        # 同位置的点要错开，否则 us_vix 和 us_vts 都是 92 会完全重叠
        offsets = (0.0, -12.0, 12.0, -23.0, 23.0, -32.0, 32.0)
        placed: List[tuple[float, float]] = []
        for d in sorted(scored, key=lambda x: x["pctile"]):
            x = X(d["pctile"])
            yy = yc
            for off in offsets:
                cand = yc + off
                if all(abs(x - px) > 11 or abs(cand - py) > 9 for px, py in placed):
                    yy = cand
                    break
            placed.append((x, yy))
            fam = fam_of.get(d["key"], "其他")
            color = FAMILY_COLORS.get(fam, FAMILY_COLORS["其他"])
            tip = f'{d["label"]}：分位 {d["pctile"]:.0f}（{fam}）'
            if d["pctile"] >= 85:
                out.append(
                    f'<circle cx="{x:.1f}" cy="{yy:.1f}" r="10" fill="none" '
                    f'stroke="{color}" stroke-width="1" stroke-opacity=".28"/>'
                )
            out.append(
                f'<circle cx="{x:.1f}" cy="{yy:.1f}" r="6" fill="{color}" '
                f'stroke="#0b1020" stroke-width="1.2"><title>{html.escape(tip)}</title></circle>'
            )

        if scored:
            # 主导维度的名字放到右侧留白里，不再贴着点画。
            # 贴在点上方时，点会被错开 ±32px，文字正好落在别的点上——
            # 「标普20日波动率 97」压在 92/93 两个点上，图能出但读不了。
            top_d = max(scored, key=lambda x: x["pctile"])
            out.append(
                f'<text x="{x1 + 10:.1f}" y="{yc + 3.5:.1f}" '
                f'style="font:9.5px -apple-system,PingFang SC,sans-serif;fill:#8fa0bb">'
                f'{html.escape(top_d["label"])} {top_d["pctile"]:.0f}</text>'
            )

        score = v.get("score")
        band, color = band_of(score)
        if score is not None:
            out.append(
                f'<text x="{w - 6:.0f}" y="{yc + 6:.1f}" text-anchor="end" '
                f'style="font:700 18px ui-monospace,Menlo,monospace;fill:{color}">'
                f'{score:.0f}</text>'
            )
        out.append(
            f'<text x="{w - 44:.0f}" y="{yc + 5:.1f}" text-anchor="end" '
            f'style="font:10px -apple-system,PingFang SC,sans-serif;fill:#64748b">'
            f'{band}</text>'
        )

    out.append("</svg>")
    return "\n".join(out)


def _quadrant(cfg: dict, today: dict, series: dict, date: str, st: dict) -> str:
    """恐慌 × 估值 四象限。

    为什么要有这张图：恐慌分只回答"大家有多怕"，不回答"值不值得买"。
    把估值作为正交的第二轴，才能区分"恐慌且便宜"（机会）和"恐慌且仍贵"（陷阱）。
    两个轴都是 0-100 分位，所以可以直接叠在一个平面上。
    """
    from .core import latest_on, pct_rank  # noqa: PLC0415  （局部导入避免循环）

    pts = []
    for mkey, m in cfg["markets"].items():
        vkey = m.get("valuation")
        if not vkey:
            continue
        score = (today.get(mkey) or {}).get("score")
        s = series.get(vkey)
        if score is None or not s:
            continue
        hit = latest_on(s, date)
        if not hit:
            continue
        asof, pe = hit
        hist = [x for d, x in s if d <= asof]
        p = pct_rank(hist, pe, st["pct_window"], st["min_obs"])
        if p is None:
            continue
        erp = None
        ekey = m.get("erp")
        s_e = series.get(ekey) if ekey else None
        if s_e:
            hit_e = latest_on(s_e, date)
            if hit_e:
                erp = hit_e[1]
        pts.append((m["name"], float(score), float(p), pe, asof, erp))

    if not pts:
        return ('<div class="nodata">还没有可用的估值数据 —— '
                '跑 <code>python3 tools/ingest_valuation.py</code> 灌入</div>')

    W, H = 900.0, 420.0
    L, R, T, B = 62.0, 24.0, 36.0, 48.0
    pw, ph = W - L - R, H - T - B
    x0, x1 = L, L + pw

    def X(v: float) -> float:   # 恐慌分
        return L + pw * max(0.0, min(100.0, v)) / 100.0

    def Y(v: float) -> float:   # 估值分位（越高越贵 → 越靠上）
        return T + ph * (1.0 - max(0.0, min(100.0, v)) / 100.0)

    out = [f'<svg class="quad" viewBox="0 0 {W:.0f} {H:.0f}" role="img" '
           f'aria-label="恐慌与估值四象限">']

    # 象限底色：右上最危险，右下是机会
    zones = (
        (x0, Y(100), L + pw / 2, Y(50), "#8e1b1b", ".07"),   # 左上半区
        (L + pw / 2, Y(100), x1, Y(50), "#d64545", ".10"),   # 右上：贵且恐慌
        (x0, Y(50), L + pw / 2, Y(0), "#2e9e6b", ".06"),     # 左下：便宜且平静
        (L + pw / 2, Y(50), x1, Y(0), "#3fbf8f", ".09"),     # 右下：便宜且恐慌
    )
    for zx0, zy0, zx1, zy1, color, op in zones:
        out.append(f'<rect x="{zx0:.1f}" y="{zy0:.1f}" width="{zx1 - zx0:.1f}" '
                   f'height="{zy1 - zy0:.1f}" fill="{color}" opacity="{op}"/>')

    # 十字中线
    out.append(f'<line x1="{L + pw / 2:.1f}" y1="{T:.1f}" x2="{L + pw / 2:.1f}" '
               f'y2="{T + ph:.1f}" stroke="#2a3a5c" stroke-dasharray="4 4"/>')
    out.append(f'<line x1="{x0:.1f}" y1="{Y(50):.1f}" x2="{x1:.1f}" y2="{Y(50):.1f}" '
               f'stroke="#2a3a5c" stroke-dasharray="4 4"/>')

    # 象限判语
    def tag(cx, cy, text, color):
        return (f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" '
                f'style="font:9.5px -apple-system,PingFang SC,sans-serif;'
                f'fill:{color};opacity:.85">{text}</text>')

    out.append(tag((x0 + L + pw / 2) / 2, T + 16, "平静 · 偏贵", "#b06b6b"))
    out.append(tag((L + pw / 2 + x1) / 2, T + 16, "恐慌 · 偏贵（最差）", "#e08888"))
    out.append(tag((x0 + L + pw / 2) / 2, T + ph - 10, "平静 · 偏便宜", "#6fa88e"))
    out.append(tag((L + pw / 2 + x1) / 2, T + ph - 10, "恐慌 · 偏便宜（机会）", "#66c69c"))

    # 轴
    out.append(f'<line x1="{x0:.1f}" y1="{T + ph:.1f}" x2="{x1:.1f}" y2="{T + ph:.1f}" '
               f'stroke="#3a4a6a"/>')
    out.append(f'<line x1="{x0:.1f}" y1="{T:.1f}" x2="{x0:.1f}" y2="{T + ph:.1f}" '
               f'stroke="#3a4a6a"/>')
    for v in (0, 50, 100):
        out.append(f'<text x="{X(v):.1f}" y="{T + ph + 16:.1f}" text-anchor="middle" '
                   f'style="font:10px ui-monospace,Menlo,monospace;fill:#64748b">{v}</text>')
        out.append(f'<text x="{x0 - 8:.1f}" y="{Y(v) + 3.5:.1f}" text-anchor="end" '
                   f'style="font:10px ui-monospace,Menlo,monospace;fill:#64748b">{v}</text>')
    out.append(f'<text x="{L + pw / 2:.1f}" y="{H - 10:.1f}" text-anchor="middle" '
               f'style="font:11px -apple-system,PingFang SC,sans-serif;fill:#9aa8bf">'
               f'恐慌分 →（越右越恐慌）</text>')
    out.append(f'<text x="14" y="{T + ph / 2:.1f}" text-anchor="middle" '
               f'transform="rotate(-90 14 {T + ph / 2:.1f})" '
               f'style="font:11px -apple-system,PingFang SC,sans-serif;fill:#9aa8bf">'
               f'估值分位 →（越上越贵）</text>')

    for name, score, p, pe, _asof, erp in pts:
        cx, cy = X(score), Y(p)
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="7.5" fill="#e6ecf7" '
                   f'stroke="#0b1020" stroke-width="1.5"/>')
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3" fill="#0b1020"/>')
        # 横向：右边放不下就翻到左边；纵向：贴底就翻到点上方
        anchor, dx = ("end", -16) if cx > x1 - 110 else ("start", 16)
        dy1, dy2, dy3 = (4.0, 16.0, 28.0)
        if cy > T + ph - 44:
            dy1, dy2, dy3 = (-26.0, -14.0, -2.0)
        out.append(f'<text x="{cx + dx:.1f}" y="{cy + dy1:.1f}" text-anchor="{anchor}" '
                   f'style="font:12px -apple-system,PingFang SC,sans-serif;'
                   f'fill:#e6ecf7;font-weight:600">{html.escape(name)}</text>')
        out.append(f'<text x="{cx + dx:.1f}" y="{cy + dy2:.1f}" text-anchor="{anchor}" '
                   f'style="font:10px ui-monospace,Menlo,monospace;fill:#8fa0bb">'
                   f'PE {pe:.1f} · 分位 {p:.0f}</text>')
        if erp is not None:
            out.append(f'<text x="{cx + dx:.1f}" y="{cy + dy3:.1f}" text-anchor="{anchor}" '
                       f'style="font:9.5px ui-monospace,Menlo,monospace;fill:#7f8ea8">'
                       f'ERP {erp:+.1f}%</text>')

    out.append("</svg>")
    return "\n".join(out)


# ------------------------------------------------------------------ 主函数
def _n(v, nd: int = 0) -> str:
    return "—" if v is None else f"{v:.{nd}f}"


ZONE_COLOR = {"opp": "#2e9e6b", "trap": "#d64545",
              "wait": "#3fbf8f", "avoid": "#c9a227"}


def _opp_section(cfg: dict, opp: dict) -> str:
    """机会窗：把「恐慌 × 估值」压成排序列，并把兑现条件单列。

    为什么单独成节：四象限只给出平面上的位置，读者还得自己下结论。
    这一节直接回答「谁排第一、为什么、什么条件下会失效」。
    排序键只含恐慌与估值两项；流动性和盈利只作为条件出现，不进排序——
    把它们塞进一个总分，等于用黑箱替代判断。
    """
    rows = opp["rows"]
    if not rows:
        return ('<section id="opp"><h2>机会窗 <small>恐慌 × 估值 → 一个排序键</small></h2>'
                f'<div class="nodata">{html.escape(opp["summary"])}</div></section>')

    top = opp["top"]
    liq = opp["liq"]
    top_name = html.escape(top["name"]) if top else ""
    liq_brief = " · ".join(
        f'{g["key"]}{g["tone"] or "数据不足"}' for g in liq["groups"]) or "数据不足"
    head = ""
    if top:
        head = (
            f'<div class="opphead {top["zone"]}">'
            f'<b>{html.escape(opp["summary"])}</b><br>'
            f'排第一的是 <b>{top_name}</b>：{html.escape(top["verdict"])}'
            f'（恐慌 {_n(top["score"])} · 估值 {top["val_pct"]:.0f} 分位 · '
            f'机会窗 {_n(top["opp"])}）。'
            f'流动性 <b>{html.escape(liq_brief)}</b>。</div>'
        )

    body = []
    for r in rows:
        bg, fg = _pcolor(r["val_pct"])
        erp_txt = "—"
        if r["erp"] is not None:
            erp_txt = f'{r["erp"]:+.2f}%'
            if r["erp_pct"] is not None:
                erp_txt += f'<span class="mini">{r["erp_pct"]:.0f}</span>'
        earn_txt = "—"
        if r["earn"] is not None:
            earn_txt = f'{r["earn"]:+.1f}%'
            if r["earn_pct"] is not None:
                earn_txt += f'<span class="mini">{r["earn_pct"]:.0f}</span>'
        bar = "—"
        if r["opp"] is not None:
            zc = ZONE_COLOR[r["zone"]]
            bar = (f'<span class="obar"><i style="width:{r["opp"]:.0f}%;'
                   f'background:{zc}"></i></span>{r["opp"]:.0f}')
        # PB 分位与背离都先落成变量：Python 3.9 的 f-string 里不能再嵌同引号的 f-string
        pb_mini = "—" if r["pb_pct"] is None else f'{r["pb_pct"]:.0f}'
        div_cell = "—" if not r["div"] else (
            f'<span style="color:var(--warn);font-weight:600">'
            f'{html.escape(r["div_label"])}</span>'
            f'<span class="mini">{r["spread"]:+.0f}</span>')
        body.append(
            f'<tr class="opprow r-{r["zone"]}" data-market="{r["market"]}"'
            f' data-divergence="{html.escape(r["div"])}">'
            f'<td>{html.escape(r["name"])}</td>'
            f'<td class="num" style="color:{r["color"]};font-weight:600">'
            f'{_n(r["score"])}<span class="mini">{html.escape(r["band"])}</span></td>'
            f'<td class="num">{r["pe"]:.2f}</td>'
            f'<td class="num"><span class="tag" style="background:{bg};color:{fg};'
            f'font-weight:600">{r["val_pct"]:.0f}</span>'
            f'<span class="mini">PB {pb_mini}</span>'
            f'<span class="mini">{r["val_window"]}</span></td>'
            f'<td class="num">{div_cell}</td>'
            f'<td class="num">{erp_txt}</td>'
            f'<td class="num">{earn_txt}</td>'
            f'<td class="num">{bar}</td>'
            f'<td class="zone" style="color:{ZONE_COLOR[r["zone"]]}">'
            f'{html.escape(r["zone_text"])}</td></tr>'
        )

    conds = ""
    breaks = ""
    if top:
        conds = "".join(f"<li>{html.escape(c)}</li>" for c in top["conds"])
        breaks = "".join(f"<li>{html.escape(b)}</li>" for b in top["breaks"])

    return f"""<section id="opp"><h2>机会窗 <small>恐慌 × 估值 → 一个排序键；不是收益预测</small></h2>
{head}
<table><thead><tr><th>市场</th><th class="num">恐慌分</th><th class="num">PE</th>
<th class="num">估值分位 PE/PB</th><th class="num">背离</th><th class="num">ERP（分位）</th>
<th class="num">盈利同比（分位）</th><th class="num">机会窗</th><th>判定</th></tr></thead>
<tbody>{''.join(body)}</tbody></table>
<div class="two" style="margin-top:14px">
<div class="note"><b>兑现条件 · {top_name}</b><ul>{conds}</ul></div>
<div class="note" style="border-left-color:var(--bad)"><b>什么会让它失效</b><ul>{breaks}</ul></div>
</div>
<div class="cap">机会窗 = 0.5×恐慌分 + 0.5×(100−估值分位)：<b>只用来排序</b>，没有回测过，
也不是收益预测。它刻意<b>不含</b>流动性与盈利——那两项决定「能不能兑现」，
写在左边的条件里。判定用「恐慌 ≥60 / 估值分位 &lt;50」切四个区：
机会（恐慌且便宜）、陷阱（恐慌但贵）、等待（便宜但没人怕）、回避（又贵又不慌）。<br>
<b>估值分位写成 PE / PB 两个数，两者同源同窗</b>（周频，约 10 年），所以能相减：
<b>背离 = PE 分位 − PB 分位</b>，读的是盈利相对净资产的位置（PE = PB / ROE）。
差值为正说明 ROE 在历史低位——这时「贵」可能是盈利在谷底，不是价格在高处；
差值为负则相反，便宜可能来自盈利在顶部。超过 ±25 就必须标出来（G10-b 判）。
它<b>不进</b>机会窗排序键：那两项决定「该不该看」，背离决定「看到的是不是真的」。</div></section>"""


def _sector_section(built: dict | None) -> str:
    """板块机会：横截面（行业 + 宽基），按主看指标的分位排序。

    为什么必须每行写「主看 PE 还是 PB」：同一个指数，PE 分位与 PB 分位能差
    60 个点（基本面60 PE 36 / PB 1.6；中证银行 PE 98.6 / PB 61.7）。不声明主看
    哪个，读者只能自己猜，而有猜的那功夫他自己就能查——这一节就没有存在价值。
    """
    if not built or not built.get("rows"):
        return ""

    rows = built["rows"]
    if not rows:
        return ""
    top = rows[0]
    head = (
        f'<div class="opphead wait"><b>{html.escape(built["summary"])}</b><br>'
        f'最便宜的是 <b>{html.escape(top["name"])}</b>：'
        f'{html.escape(top["by"])} 分位 <b>{top["pct"]:.0f}</b>'
        f'（{html.escape(top["tier"])}），ROE '
        + ("—" if top["roe"] is None else f'{top["roe"]*100:.1f}%')
        + f'、股息率 ' + ("—" if top["dy"] is None else f'{top["dy"]*100:.2f}%')
        + f'。窗口 {html.escape(built["window_label"])}。</div>'
    )

    body = []
    for r in rows:
        div_cell = html.escape(r["div_label"])
        if r["div_key"]:
            dcol = "var(--warn)"
            div_cell = (f'<span style="color:{dcol};font-weight:600">'
                        f'{html.escape(r["div_label"])}</span>'
                        f'<span class="mini">{r["spread"]:+.0f}</span>')
        roe_txt = "—" if r["roe"] is None else f'{r["roe"]*100:.1f}%'
        dy_txt = "—" if r["dy"] is None else f'{r["dy"]*100:.2f}%'
        unit = "" if r["by"] == "PB" else "倍"
        body.append(
            f'<tr class="secrow" data-sector="{html.escape(r["code"])}"'
            f' data-divergence="{html.escape(r["div_key"])}">'
            f'<td>{html.escape(r["name"])}</td>'
            f'<td class="mini">{html.escape(r["market"])}</td>'
            f'<td class="mini">{html.escape(r["type"])}</td>'
            f'<td class="num">{html.escape(r["by"])} {r["value"]:,.2f}{unit}</td>'
            f'<td class="num"><span class="tag" style="background:{r["tier_bg"]};'
            f'color:{r["tier_fg"]};font-weight:600">{r["pct"]:.0f}</span></td>'
            f'<td><span class="tag" style="background:{r["tier_bg"]};'
            f'color:{r["tier_fg"]}">{html.escape(r["tier"])}</span></td>'
            f'<td class="num">{roe_txt}</td>'
            f'<td class="num">{dy_txt}</td>'
            f'<td>{div_cell}</td>'
            f'<td class="num mini">{html.escape(r["asof"])}</td></tr>'
        )

    return (
        f'<section id="sectors"><h2>板块机会 <small>'
        f'{len(rows)} 个指数的横截面（行业 + 宽基）；不是选股信号</small></h2>'
        f'{head}'
        f'<table><thead><tr><th>指数</th><th>市场</th><th>类型</th>'
        f'<th class="num">主看</th><th class="num">分位</th><th>档</th>'
        f'<th class="num">ROE</th><th class="num">股息率</th><th>背离</th>'
        f'<th class="num">数据日</th></tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table>'
        f'<div class="cap"><b>为什么每个板块前面写着 PE 或 PB：</b>'
        f'同一个指数，PE 分位和 PB 分位能差 60 个点——中证煤炭两者一致（都贵），'
        f'基本面60 是 PE 36 / PB 1.6（背离）。用一把尺子量全部，煤炭和券商都会判错方向。'
        f'<br><b>「背离」= PE 分位 − PB 分位。它等于盈利相对净资产的位置</b>'
        f'（PE = PB / ROE）：差值为正说明 ROE 在历史低位，价格没怎么跌，是分母掉下去了。'
        f'这一条不带方向——<b>周期</b>行业在底部就是这样（该看），'
        f'<b>成长</b>行业这样是价值陷阱的形状（该防），靠「类型」列区分。'
        f'<br><b>这是候选池，不是结论：</b>分位只说明价格相对它自己的历史，'
        f'不说明盈利会不会回来。<b>板块分位不进恐慌分，也不进上面的机会窗排序键</b>'
        f'——那是市场层（5 个）的尺度，这里是横截面（{len(rows)} 个），混起来等于'
        f'用一个 {len(rows)} 选 1 的数字去改 5 选 1 的结论。窗口 '
        f'{html.escape(built["window_label"])}'
        f'（周频），与上面日频的 756 日窗口不是一回事。</div></section>'
    )


def build_dashboard(
    cfg: dict,
    series: Dict[str, list],
    scored: Dict[str, dict],
    date: str,
    status: Dict[str, str],
    notes: List[str],
    score_history: Dict[str, list],
    sectors: dict | None = None,
) -> str:
    st = cfg["settings"]
    today = scored.get(date) or {}
    con = contagion(today, cfg)
    opp = opportunity(cfg, series, today, date)
    # 页眉只放一句：滚动到象限图之前就该看到「机会在哪」。
    opp_meta = ""
    if opp["rows"] and opp["top"]:
        t = opp["top"]
        extra = (f'<span>机会区 <b>{len(opp["in_opp"])}</b> 个</span>'
                 if opp["in_opp"] else '<span>机会区 <b>0</b> 个</span>')
        opp_meta = (
            f'<div class="hmeta" style="margin-top:6px"><span>机会窗首位 '
            f'<b>{html.escape(t["name"])} {_n(t["opp"])}</b>'
            f'（{html.escape(t["zone_text"])}：恐慌 {_n(t["score"])} / 估值 '
            f'{t["val_pct"]:.0f} 分位）</span>{extra}</div>'
        )

    sync = sync_ratio(score_history)
    order = list(cfg["markets"].keys())

    # ---- header
    pill_color = {"无共振": "#2e9e6b", "局部恐慌": "#e07b39", "系统性恐慌": "#d64545"}.get(
        con["level"], "#6b7a8f"
    )
    sync_txt = "—" if sync is None else f"{sync:.0f}%"
    avg_txt = "—" if con["avg"] is None else f"{con['avg']:.0f}"
    max_txt = "—" if con["max"] is None else f"{con['max']:.0f}"
    alert_n = f"{len(con['hot'])}/{con['n']}"
    asofs = asof_by_market(today)
    asof_txt = " · ".join(
        f"{cfg['markets'][k]['name']} {asofs[k][5:]}" for k in order if k in asofs)

    head = f"""
<header>
  <div class="htop">
    <h1>市场恐慌监控</h1>
    <span class="date">{date}</span>
    <span class="pill" style="color:{pill_color}">{html.escape(con['level'])}</span>
  </div>
  <div class="hmeta">
    <span>恐慌分均值 <b>{avg_txt}</b></span>
    <span>最高 <b>{max_txt}</b></span>
    <span>≥{st['alert_score']:.0f} 分位 <b>{alert_n}</b></span>
    <span>20日同向率 <b>{sync_txt}</b></span>
    <span>分位窗口 <b>{st['pct_window']}日</b></span>
  </div>
  <div class="hmeta" style="margin-top:6px"><span>数据截至 <b>{asof_txt}</b></span></div>
  {opp_meta}
</header>"""

    # ---- cards
    cards = []
    for mkey in order:
        v = today.get(mkey) or {}
        score = v.get("score")
        band, color = band_of(score)
        hist = score_history.get(mkey) or []
        cards.append(
            f"""<div class="card" style="--c:{color}">
  <div class="ch"><span class="mname">{html.escape(cfg['markets'][mkey]['name'])}</span>
    <span class="band">{band}</span></div>
  {_gauge(score, color)}
  {_spark(hist[-int(st['spark_days']):], color)}
  {_dims_block(v.get('dims') or [])}
</div>"""
        )
    cards_html = f'<section><h2>各市场恐慌分 <small>0–100，历史分位加权</small></h2>' \
                 f'<div class="grid">{"".join(cards)}</div></section>'

    # ---- 维度分布点阵图
    fam_of = {}
    for m in cfg["markets"].values():
        for mt in m["metrics"]:
            fam_of[mt["key"]] = mt.get("family", "其他")
    dot = _dotplot(cfg, today, order, fam_of)

    fams_used = []
    for mkey in order:
        for d in (today.get(mkey) or {}).get("dims") or []:
            f = fam_of.get(d["key"], "其他")
            if d["w"] > 0 and f not in fams_used:
                fams_used.append(f)
    fam_legend = "".join(
        f'<span><i style="background:{FAMILY_COLORS.get(f, "#8a94a6")}"></i>{html.escape(f)}</span>'
        for f in sorted(fams_used, key=lambda x: list(FAMILY_COLORS).index(x)
                        if x in FAMILY_COLORS else 99)
    )
    heat = f"""<section><h2>维度分布 <small>每一个点是一个维度</small></h2>
{dot}
<div class="legend">{fam_legend}</div>
<div class="cap">横轴 = 该指标的历史分位（0 最平静，100 最恐慌），竖线是 0/50/100 参考线；
颜色 = 维度族。同一市场上位置越靠右、且点越多的族，就是这次恐慌的主因。
标灰的「缺 N 维」表示该维度样本还不够、暂时出不了分位。</div></section>"""

    # ---- 恐慌 × 估值
    quad_svg = _quadrant(cfg, today, series, date, st)
    quad_sec = f"""<section><h2>恐慌 × 估值 <small>两个轴都是 0–100 分位</small></h2>
{quad_svg}
<div class="cap">横轴是情绪（恐慌分），纵轴是价格（该市场估值在自身历史里的分位，越高越贵）。
<b>恐慌且偏便宜</b>（右下）才是机会；<b>恐慌但偏贵</b>（右上）是跌了还没跌到位。
估值只对沪深300 / 恒生 / 标普500 有数据，其余市场不落点。</div></section>"""


    # ---- 机会窗（把象限上的位置翻译成「谁排第一、凭什么、什么时候失效」）
    opp_sec = _opp_section(cfg, opp)

    # ---- 板块机会（横截面；不进上面任何分数）
    sec_sec = _sector_section(sectors)

    # ---- 流动性（方向与恐慌相反，单独成节并统一成「宽松分位」）
    # 美元 / 中国 两组分开列：量纲、频率、传导链条都不同，并排放会被读成
    # 「同一个流动性」。分组由配置里的 group 驱动，渲染不写死组名。
    liq = liquidity_light(cfg, series, date)
    series_units = {m["key"]: m.get("unit") for m in (cfg.get("watchlist") or [])}
    lbody = []
    for g in liq["groups"]:
        gtone = g["tone"] or "数据不足"
        gcol = ("var(--ok)" if gtone == "宽松" else
                "var(--bad)" if gtone == "偏紧" else "var(--tx3)")
        lbody.append(
            f'<tr class="lgrp"><td colspan="7"><b>{html.escape(g["key"])}</b>'
            f'<span style="color:{gcol}">{html.escape(gtone)}</span>'
            f'<span class="mini">{g["loose"]} 宽松 / {g["tight"]} 偏紧 / 共 {g["n"]} 项</span>'
            f'</td></tr>'
        )
        for row in g["rows"]:
            shown = row["loose"]
            bg, fg = _pcolor(shown)
            prev = [v for d, v in (series.get(row["key"]) or []) if d < row["asof"]]
            chg = (row["value"] - prev[-1]) if prev else None
            tone = ("宽松" if shown >= 70 else "偏紧" if shown <= 30 else "中性")
            tcol = ("var(--ok)" if tone == "宽松" else
                    "var(--bad)" if tone == "偏紧" else "var(--tx3)")
            unit = (series_units.get(row["key"]) or "")
            unit_html = (f'<span class="mini">{html.escape(unit)}</span>'
                         if unit else "")
            lbody.append(
                f'<tr><td>{html.escape(row["label"])}{unit_html}</td>'
                f'<td class="num">{row["value"]:,.2f}</td>'
                f'<td class="num">{"—" if chg is None else f"{chg:+,.2f}"}</td>'
                f'<td class="num"><span class="tag" style="background:{bg};color:{fg};'
                f'font-weight:600">{shown:.0f}</span></td>'
                f'<td style="color:{tcol}">{tone}</td>'
                f'<td class="num" style="color:var(--tx3)">{row["window"]}</td>'
                f'<td class="num" style="color:var(--tx3)">{row["asof"]}</td></tr>'
            )
    liq_sec = ""
    if lbody:
        liq_sec = f"""<section><h2>流动性 <small>看「恐慌能持续多久」，不是「有多怕」</small></h2>
<table><thead><tr><th>指标</th><th class="num">最新</th><th class="num">较上期</th>
<th class="num">宽松分位</th><th>状态</th><th class="num">窗口</th>
<th class="num">数据日</th></tr></thead>
<tbody>{''.join(lbody)}</tbody></table>
<div class="cap"><b>这一节的分位方向与上面几节相反</b>：越高越有利于风险资产。
NFCI 低位=宽松、剪刀差收窄=钱在活化，这两项做了翻转；RRP 见底与准备金下降
本身就是收紧，按原值算。窗口短于 1 年的项只能看方向，不能比绝对高低。<br>
<b>为什么分成美元 / 中国两栏：</b>美元侧是融资条件与美联储资产负债表（周度、
全球风险资产的分母），中国侧是货币信用与景气（月度、约滞后一个月）。
两边的量纲和传导链条都不同，<b>不能加总</b>——「共 N 项」只是计数，
两栏的「偏紧」也不是同一件事。</div></section>"""

    # ---- watchlist
    wrow = []
    skip = valuation_keys(cfg)      # 估值/ERP/盈利已有专节，这里不再重复
    for metric in cfg.get("watchlist", []):
        if metric.get("family") == "流动性" or metric["key"] in skip or metric.get("retired"):
            continue
        s = series.get(metric["key"])
        if not s:
            continue
        hit = latest_on(s, date)
        if not hit:
            continue
        asof, value = hit
        hist = [x for d, x in s if d <= asof]
        mo = int(metric.get("min_obs") or st["min_obs"])
        p = pct_rank(hist, value, st["pct_window"], mo)
        prev = [x for d, x in s if d < asof]
        chg = (value - prev[-1]) if prev else None
        bg, fg = _pcolor(p)
        pcell = '<span class="cell na">·</span>' if p is None else (
            f'<span class="tag" style="background:{bg};color:{fg};font-weight:600">{p:.0f}</span>'
        )
        chg_txt = "—" if chg is None else f"{chg:+.2f}"
        wl = window_span(s, st["pct_window"])
        # 月度指标的窗口和日频不是一回事，用不同颜色提示，别让人横向比大小
        wcolor = "var(--tx3)" if wl == "3年" else "var(--warn)"
        wrow.append(
            f'<tr><td>{html.escape(metric["label"])}</td>'
            f'<td class="num">{value:,.2f}</td>'
            f'<td class="num">{chg_txt}</td>'
            f'<td class="num">{pcell}</td>'
            f'<td class="num" style="color:{wcolor}">{wl}</td>'
            f'<td class="num" style="color:var(--tx3)">{asof}</td></tr>'
        )
    watch = ""
    if wrow:
        watch = f"""<section><h2>跨资产观察 <small>不并入各市场恐慌分，单独看是否外溢到别的资产</small></h2>
<table><thead><tr><th>指标</th><th class="num">最新</th><th class="num">较上期</th>
<th class="num">分位</th><th class="num">窗口</th><th class="num">数据日</th></tr></thead>
<tbody>{''.join(wrow)}</tbody></table>
<div class="legend"><span>窗口</span>
<span><i style="background:#64748b"></i>3年（日频，756 交易日）</span>
<span><i style="background:#c9a227"></i>月度（自 2019 起全量，跨度不同）</span></div>
<div class="cap">不同窗口的分位不要横向比大小——「29 分位」在 3 年窗口和 7 年窗口里
不是一个意思。同一个数字换个窗口能差 20 个分位以上。</div></section>"""

    # ---- status
    srow = []
    for k in sorted(status):
        v = status[k]
        if v.startswith("ok"):
            col, txt = "var(--ok)", v
        elif v.startswith("FAIL"):
            col, txt = "var(--bad)", v
        else:
            col, txt = "var(--warn)", v
        srow.append(
            f'<tr><td><span class="tag">{html.escape(k)}</span></td>'
            f'<td style="color:{col}">{html.escape(txt)}</td></tr>'
        )
    notebits = ""
    if notes:
        notebits = '<div class="note" style="margin-top:14px"><b>缺口与提示</b><ul>' + \
            "".join(f"<li>{html.escape(n)}</li>" for n in notes) + "</ul></div>"
    status_html = f"""<section><h2>数据源状态</h2>
<div class="two"><div><table><tbody>{''.join(srow)}</tbody></table></div>
<div class="note"><b>怎么读</b><ul>
<li>分数是<b>历史分位</b>，不是涨跌幅；50 表示处在近 3 年中位。</li>
<li>只看极端区：≥85 才算恐慌，&lt;40 才算平静，中间区间信息量很低。</li>
<li>要求<b>共振</b>：同一市场 2 个以上维度同向极端，或多市场同时 ≥85。</li>
<li>覆盖权重 &lt;60% 时分数不可靠，先补数据再看结论。</li>
<li>恐慌分高 ≠ 见底，它是风险状态仪表，不是买卖信号。</li>
</ul></div></div>{notebits}</section>"""

    foot = (
        f"<footer>生成于 {dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · "
        f"ymarket · 数据源 CBOE / Yahoo Finance / 东方财富 / alternative.me"
        f"{' / FRED' if any(k.startswith('fred:') and status.get(k, '').startswith('ok') for k in status) else ''}"
        f" · 本页不构成投资建议</footer>"
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>市场恐慌监控 · {date}</title>
<style>{CSS}</style></head>
<body>
{head}
{cards_html}
{heat}
{quad_sec}
{opp_sec}
{sec_sec}
{liq_sec}
{watch}
{status_html}
{foot}
</body></html>"""
