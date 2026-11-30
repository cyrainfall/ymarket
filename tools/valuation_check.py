#!/usr/bin/env python3
"""valuation_check.py — 估值轴的交付闸门（G10-b）。

判据：
  G10-b  PE 分位与 PB 分位差到阈值时，交付物必须把这个背离写出来：
         看板该市场的行要带 data-divergence，日报要出现「背离」判读
  G10-b2 只要 PB 分位算得出来，看板就必须有 PB 列、日报就必须写 PB

为什么需要它：换源之后 PE 与 PB 变成同一把尺子的两个分位，可以相减了。
而「差值」这件事最容易在渲染层被悄悄吞掉——数值照出、标签丢了，
页面看起来完全正常，读者却只看到一个 PE 分位，把「盈利在谷底」读成「价格很高」。
这正是 2026-11-30 那次截图里最有价值的那一列。

它判不了：背离该怎么读。周期还是成长，取决于该市场的产业结构，
那是人的判断，写在报告的正文里。

用法：
    python3 tools/valuation_check.py [--strict]
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

import yaml  # noqa: E402

ROW = re.compile(r"<tr\b[^>]*>")


def _latest_deliver() -> Path | None:
    link = paths.DELIVER / "latest"
    if link.exists():
        return link
    dirs = [d for d in paths.DELIVER.glob("*") if d.is_dir()]
    return max(dirs, key=lambda d: d.name) if dirs else None


def _rows(html: str) -> dict[str, str | None]:
    """{市场: data-divergence 值（缺属性为 None）}"""
    out: dict[str, str | None] = {}
    for tag in ROW.findall(html):
        m = re.search(r'data-market="([^"]+)"', tag)
        if not m:
            continue
        d = re.search(r'data-divergence="([^"]*)"', tag)
        out[m.group(1)] = d.group(1) if d else None
    return out


def check() -> list[str]:
    if not paths.METRICS.is_file() or not paths.DB.is_file():
        return []          # 配置/库缺失由 G2、G9 报，这里不重复喊

    cfg = yaml.safe_load(paths.METRICS.read_text(encoding="utf-8")) or {}
    st = cfg.get("settings") or {}
    window = int(st.get("pct_window", 60))
    base = int(st.get("min_obs", 20))
    div_hi = float(st.get("div_hi", 25))
    div_lo = float(st.get("div_lo", -25))

    conn = sqlite3.connect(f"file:{paths.DB}?mode=ro", uri=True)
    try:
        row = conn.execute("SELECT MAX(date) FROM scores").fetchone()
        if not row or not row[0]:
            return ["✗ G10-b scores 表是空的 —— 跑 make build"]
        date = row[0]

        def pct(key: str):
            rows = conn.execute(
                "SELECT date, value FROM obs WHERE metric=? AND date<=? ORDER BY date",
                (key, date),
            ).fetchall()
            if len(rows) < base:
                return None
            hist = [v for _d, v in rows]
            h = hist[-window:]
            if len(h) < base:
                return None
            return 100.0 * sum(1 for x in h if x <= hist[-1]) / len(h)

        expected: dict[str, dict] = {}
        have_pb = False
        for mkey, m in (cfg.get("markets") or {}).items():
            vkey, pkey = m.get("valuation"), m.get("valuation_pb")
            if not vkey or not pkey:
                continue
            pe, pb = pct(vkey), pct(pkey)
            if pb is not None:
                have_pb = True
            if pe is None or pb is None:
                continue
            expected[mkey] = {
                "name": m.get("name") or mkey,
                "spread": pe - pb,
                "want": ("low_e" if pe - pb >= div_hi else
                         "hi_e" if pe - pb <= div_lo else ""),
            }
    finally:
        conn.close()

    if not have_pb:
        return []          # PB 还没攒够样本，不该在交付物里要求内容

    errs: list[str] = []
    here = _latest_deliver()
    if here is None:
        return [f"✗ G10-b deliver/ 下没有任何一期交付物 —— 跑 make build"]

    dash = here / "dashboard.html"
    rep = here / "report.md"
    html = dash.read_text(encoding="utf-8") if dash.is_file() else ""
    md = rep.read_text(encoding="utf-8") if rep.is_file() else ""

    marked = _rows(html)

    # G10-b2 PB 分位可算 → 交付物必须真的展示它
    if "PE/PB" not in html and "PE / PB" not in md:
        errs.append(
            f"✗ G10-b2 {here.name} 的交付物里看不到 PB 分位 —— "
            f"PB 序列已经有数据，PE 与 PB 同源同窗，只出一个轴等于把背离那一列扔掉"
        )

    # G10-b 背离必须标
    for mkey, exp in expected.items():
        if not exp["want"]:
            continue
        got = marked.get(mkey, "__no_row__")
        if got == "__no_row__":
            errs.append(
                f"✗ G10-b 机会窗里没有 {exp['name']} 的行 —— 库里 PE/PB 都有数据")
        elif got != exp["want"]:
            errs.append(
                f"✗ G10-b {exp['name']} 的 PE 分位与 PB 分位差 {exp['spread']:+.0f}，"
                f"超过 ±{div_hi:.0f}，但看板那行没标出来"
                f"（data-divergence 应为 {exp['want']}，实为 {got or '缺失'}）"
            )

    if any(exp["want"] for exp in expected.values()) and "背离" not in md:
        errs.append(
            f"✗ G10-b {here.name} 的日报没有「背离」判读 —— 有市场已经跨过 ±{div_hi:.0f}，"
            f"只给 PE 一个数会把「盈利在谷底」读成「价格很高」"
        )

    if not errs:
        n_div = sum(1 for e in expected.values() if e["want"])
        print(f"✓ G10 估值轴成立（{len(expected)} 个市场同期 PE/PB，"
              f"背离 {n_div} 个，阈值 ±{div_hi:.0f}）")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    errs = check()
    if errs:
        print("\n".join(errs))
        return 1 if args.strict else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())