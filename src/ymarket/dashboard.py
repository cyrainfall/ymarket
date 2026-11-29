"""自包含 HTML 仪表盘：不引用任何外部资源，双击即可离线打开。"""
from __future__ import annotations

import datetime as dt
import html
import math
from typing import Dict, List, Optional

from .core import asof_by_market, band_of, contagion, latest_on, pct_rank, sync_ratio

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
.hm td{padding:0;height:34px}
.hm th{white-space:nowrap}
.hm .mkt{padding:7px 12px;color:var(--tx2);white-space:nowrap}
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
.scrollx{overflow-x:auto;padding-bottom:2px;mask-image:linear-gradient(to right,#000 calc(100% - 26px),transparent)}
.scrollx table{min-width:max-content}
.legend{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:10px;color:var(--tx3);font-size:11px}
.legend i{display:inline-block;width:16px;height:9px;border-radius:2px;margin-right:4px;vertical-align:middle}
"""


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


# ------------------------------------------------------------------ 主函数
def build_dashboard(
    cfg: dict,
    series: Dict[str, list],
    scored: Dict[str, dict],
    date: str,
    status: Dict[str, str],
    notes: List[str],
    score_history: Dict[str, list],
) -> str:
    st = cfg["settings"]
    today = scored.get(date) or {}
    con = contagion(today, cfg)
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

    # ---- heatmap
    all_labels: List[str] = []
    for mkey in order:
        for d in (today.get(mkey) or {}).get("dims") or []:
            if d["w"] > 0 and d["label"] not in all_labels:
                all_labels.append(d["label"])
    head_cells = "".join(f'<th class="num">{html.escape(l)}</th>' for l in all_labels)
    body_rows = []
    for mkey in order:
        v = today.get(mkey) or {}
        by_label = {d["label"]: d for d in (v.get("dims") or [])}
        cells = []
        for l in all_labels:
            d = by_label.get(l)
            if d is None:
                cells.append('<td class="hm"></td>')
                continue
            if d["pctile"] is None:
                cells.append('<td class="hm"><div class="cell na">·</div></td>')
                continue
            bg, fg = _pcolor(d["pctile"])
            cells.append(
                f'<td class="hm"><div class="cell" style="background:{bg};color:{fg}">'
                f'{d["pctile"]:.0f}</div></td>'
            )
        body_rows.append(
            f'<tr><td class="mkt">{html.escape(cfg["markets"][mkey]["name"])}</td>'
            + "".join(cells) + "</tr>"
        )
    legend = ""
    for lv in (0, 20, 40, 60, 80, 95):
        bg, _ = _pcolor(lv)
        legend += f'<span><i style="background:{bg}"></i>{lv}</span>'
    heat = f"""<section><h2>维度分位矩阵 <small>数字即分位，越高越恐慌</small></h2>
<div class="scrollx"><table class="hm"><thead><tr><th>市场</th>{head_cells}</tr></thead>
<tbody>{''.join(body_rows)}</tbody></table></div>
<div class="legend"><span>分位</span>{legend}</div></section>"""

    # ---- watchlist
    wrow = []
    for metric in cfg.get("watchlist", []):
        s = series.get(metric["key"])
        if not s:
            continue
        hit = latest_on(s, date)
        if not hit:
            continue
        asof, value = hit
        hist = [x for d, x in s if d <= asof]
        p = pct_rank(hist, value, st["pct_window"], st["min_obs"])
        prev = [x for d, x in s if d < asof]
        chg = (value - prev[-1]) if prev else None
        bg, fg = _pcolor(p)
        pcell = '<span class="cell na">·</span>' if p is None else (
            f'<span class="tag" style="background:{bg};color:{fg};font-weight:600">{p:.0f}</span>'
        )
        chg_txt = "—" if chg is None else f"{chg:+.2f}"
        wrow.append(
            f'<tr><td>{html.escape(metric["label"])}</td>'
            f'<td class="num">{value:,.2f}</td>'
            f'<td class="num">{chg_txt}</td>'
            f'<td class="num">{pcell}</td>'
            f'<td class="num" style="color:var(--tx3)">{asof}</td></tr>'
        )
    watch = ""
    if wrow:
        watch = f"""<section><h2>跨资产观察 <small>不计分，用于判断恐慌是否外溢</small></h2>
<table><thead><tr><th>指标</th><th class="num">最新</th><th class="num">日变化</th>
<th class="num">3年分位</th><th class="num">数据日</th></tr></thead>
<tbody>{''.join(wrow)}</tbody></table></section>"""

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
{watch}
{status_html}
{foot}
</body></html>"""
