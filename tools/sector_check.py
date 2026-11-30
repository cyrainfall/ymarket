#!/usr/bin/env python3
"""sector_check.py — 板块机会的交付闸门（G11）。

判据：
  G11-b 库里有足够板块序列时，仪表盘必须有 #sectors，且每个板块都有一行
        （data-sector）；日报必须有「板块机会」一节
  G11-d PE 分位与 PB 分位差到阈值的行，必须带 data-divergence 标记
        ——背离是这个表唯一的下结论义务，静默吞掉它就只剩一张分位表
  G11-e 板块序列的最新日期不许落后报告日太多
        ——源静默停更时，页面会继续渲染旧分位，看起来完全正常

为什么需要它：板块层有 42 行，少一行、少一个背离标记，页面看起来完全正常。
「漏了一行」和「这个板块真的没数据」在屏幕上是一个样子；「背离没标」和
「背离不存在」也是一个样子。这两件事都只能靠把库里的数重算一遍来判。

它判不了：分位阈值选得对不对、PB 是不是该当某个板块的主看指标。
那两条写在 src/sectors.yaml 里，是人能读能改的配置，不是闸门能判的事。

用法：
    python3 tools/sector_check.py [--strict]
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

import yaml  # noqa: E402

DIV_LABEL = {"low_e": "盈利谷底型", "hi_e": "盈利高位型"}
ROW_TAG = re.compile(r"<tr\b[^>]*>")
ATTR = re.compile(r'data-(sector|divergence)="([^"]*)"')


def _latest_deliver() -> Path | None:
    link = paths.DELIVER / "latest"
    if link.exists():
        return link
    dirs = [d for d in paths.DELIVER.glob("*") if d.is_dir()]
    return max(dirs, key=lambda d: d.name) if dirs else None


def _rows(html: str) -> dict[str, str]:
    """{板块 code: data-divergence 值（缺失为 '__none__'）}"""
    out: dict[str, str] = {}
    for tag in ROW_TAG.findall(html):
        attrs = {k: v for k, v in ATTR.findall(tag)}
        if "sector" in attrs:
            out[attrs["sector"]] = attrs.get("divergence", "__none__")
    return out


def check() -> list[str]:
    if not paths.SECTORS.is_file():
        return []          # G11-a 在 config_check 里已经报过，这里不重复喊

    sec_cfg = yaml.safe_load(paths.SECTORS.read_text(encoding="utf-8")) or {}
    cfg = yaml.safe_load(paths.METRICS.read_text(encoding="utf-8")) or {}
    st = cfg.get("settings") or {}
    window = int(st.get("pct_window", 60))
    base = int(st.get("min_obs", 20))
    settings = sec_cfg.get("settings") or {}
    div_hi = float(settings.get("div_hi", 25))
    div_lo = float(settings.get("div_lo", -25))
    # 与 src/ymarket/sectors.py 的同名常量必须一致，阈值从同一份配置里取
    stale_days = int(settings.get("stale_days", 21))

    stale_warn = int(st.get("stale_warn_days", 5))

    if not paths.DB.is_file():
        return [f"✗ G11-b 数据库不存在：{paths.DB} —— 跑 make build"]

    conn = sqlite3.connect(f"file:{paths.DB}?mode=ro", uri=True)
    try:
        row = conn.execute("SELECT MAX(date) FROM obs").fetchone()
        if not row or not row[0]:
            return ["✗ G11-b obs 表是空的 —— 跑 make build"]
        date = row[0]
        # G11-e 先判「板块这条线还活着吗」。它必须排在「没序列就跳过」之前：
        # 源停更时序列仍在库里，只是不再增长，后面每条判据都会用旧数据算出一个
        # 自洽的结论——那是最难发现的一种错。
        errs_stale: list[str] = []
        # 只统计「这一层真正用到」的序列。借市场层的那三对（reuse）本来就没有
        # sec_ 行；用 sec_ 全前缀去判停更，会把它们的缺失误报成源停了。
        used = []
        for sec in sec_cfg.get("sectors") or []:
            low = str(sec.get("code") or "").strip().lower()
            if not low:
                continue
            for kind, f in (("pe", "reuse"), ("pb", "reuse_pb")):
                if not sec.get(f):
                    used.append(f"sec_{low}_{kind}")
        sec_max = None
        if used:
            marks = ",".join("?" * len(used))
            srow = conn.execute(
                f"SELECT MAX(date) FROM obs WHERE metric IN ({marks})", used
            ).fetchone()
            sec_max = srow[0] if srow else None
        sdate = conn.execute("SELECT MAX(date) FROM scores").fetchone()
        report_date = (sdate[0] if sdate else None) or date
        if sec_max:
            try:
                lag = (dt.date.fromisoformat(report_date[:10])
                       - dt.date.fromisoformat(sec_max[:10])).days
            except ValueError:
                lag = 0
            if lag > stale_warn:
                errs_stale.append(
                    f"✗ G11-e 板块序列最新只到 {sec_max}，比报告日 {report_date} 落后 "
                    f"{lag} 天 —— 源可能改了结构或下架了指数；"
                    f"页面会继续渲染旧分位，看着一切正常"
                )

        def pct(key: str):
            rows = conn.execute(
                "SELECT date, value FROM obs WHERE metric=? AND date<=? ORDER BY date",
                (key, date),
            ).fetchall()
            if len(rows) < base:
                return None
            # 过期序列不算当前值——与渲染层同一条规则，否则闸门会把渲染层
            # 已经正确排除的数再算成一个背离，报出一个不存在的问题。
            try:
                if (dt.date.fromisoformat(date[:10])
                        - dt.date.fromisoformat(rows[-1][0][:10])).days > stale_days:
                    return None
            except ValueError:
                pass
            hist = [v for _d, v in rows]
            h = hist[-window:]
            if len(h) < base:
                return None
            return 100.0 * sum(1 for x in h if x <= hist[-1]) / len(h)

        # 重算每个板块的主看分位与背离——判据不能只信交付物自己说的话
        expected: dict[str, dict] = {}
        for sec in sec_cfg.get("sectors") or []:
            code = str(sec.get("code") or "").strip()
            if not code:
                continue
            low = code.lower()
            pe, pb = pct(f"sec_{low}_pe"), pct(f"sec_{low}_pb")
            main = pe if str(sec.get("by") or "PE").upper() == "PE" else pb
            if main is None:
                continue
            spread = (pe - pb) if (pe is not None and pb is not None) else None
            expected[code] = {"name": sec.get("name") or code, "spread": spread}
    finally:
        conn.close()

    if not expected:
        return errs_stale   # 序列还没攒够时不要求内容，但停更仍要说

    errs: list[str] = list(errs_stale)
    here = _latest_deliver()
    if here is None:
        return [f"✗ G11-b deliver/ 下没有任何一期交付物 —— 跑 make build"]

    dash = here / "dashboard.html"
    rep = here / "report.md"
    html = dash.read_text(encoding="utf-8") if dash.is_file() else ""
    md = rep.read_text(encoding="utf-8") if rep.is_file() else ""

    if 'id="sectors"' not in html:
        errs.append(
            f"✗ G11-b {here.name} 的仪表盘没有板块机会区块（#sectors）—— "
            f"库里 {len(expected)} 个板块已有序列，这一节却是空的"
        )
    else:
        rendered = _rows(html)
        missing = [v["name"] for k, v in expected.items() if k not in rendered]
        if missing:
            errs.append(
                "✗ G11-b 板块机会缺这些板块（库里有序列，页面上没有）："
                + "、".join(missing[:8]) + ("…" if len(missing) > 8 else "")
                + " —— 检查渲染时拿到的是不是全部已落库序列"
            )
        # G11-d 背离必须显式标出来
        unmarked = []
        for code, exp in expected.items():
            sp = exp["spread"]
            if sp is None or not (sp >= div_hi or sp <= div_lo):
                continue
            want = "low_e" if sp >= div_hi else "hi_e"
            got = rendered.get(code)
            if got != want:
                unmarked.append(f'{exp["name"]}（PE−PB {sp:+.0f}，应为'
                                f'「{DIV_LABEL[want]}」，实际 {got or "无标记"}）')
        if unmarked:
            errs.append(
                "✗ G11-d 这些板块的 PE/PB 分位已经背离，但交付物没标出来："
                + "；".join(unmarked[:6]) + ("…" if len(unmarked) > 6 else "")
                + f" —— 背离阈值 {div_hi:.0f}/{-div_lo:.0f}，它是这张表唯一的下结论义务"
            )

    if not md:
        errs.append(f"✗ G11-b {here.name} 的日报不存在 —— 看板上给了板块，日报里也得有")
    elif "板块机会" not in md:
        errs.append(
            f"✗ G11-b {here.name} 的日报没有「板块机会」小节 —— "
            "看板上给了候选池，日报里也得有同一套判据"
        )

    if not errs:
        print(f"✓ G11 板块机会落点齐全（{len(expected)} 个指数，"
              f"背离阈值 {div_hi:.0f}/{-div_lo:.0f}）")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="有问题返回 1")
    args = ap.parse_args()
    errs = check()
    if errs:
        print("\n".join(errs))
        return 1 if args.strict else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())