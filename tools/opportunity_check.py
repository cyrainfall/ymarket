#!/usr/bin/env python3
"""opportunity_check.py — 机会窗交付闸门（G9）。

判据：库里某个市场已经有足够的估值点（≥min_obs）且当期有恐慌分，
      交付物里就必须真的出现这个机会窗落点：
        G9-a 仪表盘必须有 #opp 区块
        G9-b #opp 里必须有该市场的行（data-market）
        G9-c 日报必须有「机会窗」小节
        G9-d 有数据时不许写「机会窗暂缺」

为什么需要它：估值（val_*）、盈利（val_cn_eps_yoy）、流动性（liq_*）都不是
build_metrics 的产物，它们是 ingest 和 watchlist 直接写进库的序列。
2026-11-29 的构建路径上，渲染只拿到了 build_metrics 的输出，于是
「恐慌 × 估值」象限和机会窗在 `make build` 里整节为空，而 `make rebuild`
（--no-fetch，series=obs）又是好的。两种路径一条能跑一条不能，屏幕上看
只差一节内容——没有闸门，这种错只能靠人肉发现。

它判不了：机会窗的排序键是否合理。那只保证「有数据就必须落到交付物上」。

用法：
    python3 tools/opportunity_check.py [--strict]
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

import yaml  # noqa: E402

NODATA_MARK = "机会窗暂缺"


def _latest_deliver() -> Path | None:
    """最新一期交付目录：优先 latest 软链，退化成按目录名排序。"""
    link = paths.DELIVER / "latest"
    if link.exists():
        return link
    dirs = [d for d in paths.DELIVER.glob("*") if d.is_dir()]
    return max(dirs, key=lambda d: d.name) if dirs else None


def check() -> list[str]:
    cfg = yaml.safe_load(paths.METRICS.read_text(encoding="utf-8")) or {}
    st = cfg.get("settings") or {}
    min_obs = int(st.get("min_obs", 60))

    if not paths.DB.is_file():
        return [f"✗ G9 数据库不存在：{paths.DB} —— 跑 make build"]

    conn = sqlite3.connect(f"file:{paths.DB}?mode=ro", uri=True)
    try:
        row = conn.execute("SELECT MAX(date) FROM scores").fetchone()
        if not row or not row[0]:
            return ["✗ G9 scores 表是空的 —— 还没算过分：跑 make build"]
        date = row[0]
        scored = {
            market: score
            for market, score in conn.execute(
                "SELECT market, score FROM scores WHERE date=?", (date,)
            )
        }
        # 哪些市场「有资格」出现在机会窗里
        expected: list[tuple[str, str]] = []
        for mkey, m in (cfg.get("markets") or {}).items():
            vkey = m.get("valuation")
            if not vkey or scored.get(mkey) is None:
                continue
            n = conn.execute(
                "SELECT COUNT(*) FROM obs WHERE metric=? AND date<=?", (vkey, date)
            ).fetchone()[0]
            if n < min_obs:
                continue
            expected.append((mkey, m.get("name", mkey)))
    finally:
        conn.close()

    errs: list[str] = []
    here = _latest_deliver()
    if here is None:
        return [f"✗ G9 deliver/ 下没有任何一期交付物 —— 跑 make build"]

    dash = here / "dashboard.html"
    rep = here / "report.md"
    html = dash.read_text(encoding="utf-8") if dash.is_file() else ""
    md = rep.read_text(encoding="utf-8") if rep.is_file() else ""

    if not expected:
        # 没有够格的估值序列时不要求有内容；但若交付物里说了「暂缺」，也要说得对
        return []

    if 'id="opp"' not in html:
        errs.append(
            f"✗ G9-a {here.name} 的仪表盘没有机会窗区块（#opp）—— "
            f"库里 {len(expected)} 个市场已有估值点，机会窗却是空的"
        )
    missing = [name for mkey, name in expected if f'data-market="{mkey}"' not in html]
    if missing:
        errs.append(
            "✗ G9-b 机会窗里缺这些市场（库里有估值点，页面上没有）："
            + "、".join(missing)
            + " —— 检查渲染时拿到的是不是全部已落库序列（obs），而不只是本轮重算的指标"
        )
    if NODATA_MARK in html:
        errs.append(
            f"✗ G9-d 机会窗写着「{NODATA_MARK}」，但库里已有估值点 —— "
            "这是数据没传到渲染层，不是真的没数据"
        )
    if "机会窗" not in md:
        errs.append(
            f"✗ G9-c {here.name} 的日报没有「机会窗」小节 —— "
            "看板上给了结论，日报里也得有同一套判据"
        )

    if not errs:
        names = "、".join(name for _k, name in expected)
        print(f"✓ G9 机会窗落点齐全（{len(expected)} 个市场：{names}）")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="有问题返回 1")
    args = ap.parse_args()
    errs = check()
    if errs:
        for e in errs:
            print(e)
        return 1 if args.strict else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())