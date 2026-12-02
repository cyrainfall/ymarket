#!/usr/bin/env python3
"""freshness_check.py — 数据新鲜度闸门（G3）。

为什么它是这个项目最重要的一条：数据源挂了不会让程序崩，只会让它**用旧数据
照常算出分数**。2026-11-29 第一次实跑就撞上：Yahoo 全量 429 降级到缓存，
报告一度只剩 2 个市场有分——而流水线是绿的。

判据：每个市场的最新观测日期距今天超过 stale_warn_days → 提醒；
      超过 stale_fail_days → strict 下报错（说明这个源真的死了）。

阈值放得比较松（5 / 12 天），因为要扛周末和国庆/春节长假；这不是「数据准不准」
的闸门，是「这个源还在不在」的闸门。

它判不了：拿到的数值对不对（源返回一个错的但新鲜的数，它照样绿）。

用法：
    python3 tools/freshness_check.py [--strict]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

import yaml  # noqa: E402


def as_date(text: str) -> dt.date:
    """把库里的日期文本变成 date。

    月度指标（M2 同比等）存的是 `YYYY-MM` 而不是完整 ISO——MCP 只给到月。
    按「该月最后一天」理解：10 月的数据在 11 月底大约是 1 个月旧，
    按月初算会虚增一个月，把一个正常的数据报成「该补了」。
    """
    if len(text) == 7:
        y, m = int(text[:4]), int(text[5:7])
        nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
        return nxt - dt.timedelta(days=1)
    return dt.date.fromisoformat(text)


def market_latest(conn: sqlite3.Connection, keys: list[str]) -> str | None:
    if not keys:
        return None
    marks = ",".join("?" * len(keys))
    row = conn.execute(
        f"SELECT MAX(date) FROM obs WHERE metric IN ({marks})", keys
    ).fetchone()
    return row[0] if row and row[0] else None


def check() -> list[str]:
    errs: list[str] = []
    cfg = yaml.safe_load(paths.METRICS.read_text(encoding="utf-8")) or {}
    st = cfg.get("settings") or {}
    warn_days = int(st.get("stale_warn_days", 5))
    fail_days = int(st.get("stale_fail_days", 12))

    if not paths.DB.is_file():
        return [
            f"✗ G3 数据库不存在：{paths.DB} —— 跑 make build 重建；"
            f"注意 state/ 是累积资产，删掉就没了（A股广度历史补不回来）"
        ]

    conn = sqlite3.connect(f"file:{paths.DB}?mode=ro", uri=True)
    try:
        today = dt.date.today()
        for mkey, m in (cfg.get("markets") or {}).items():
            name = m.get("name", mkey)
            keys = [x["key"] for x in (m.get("metrics") or []) if x.get("key")]
            latest = market_latest(conn, keys)
            if latest is None:
                errs.append(
                    f"✗ G3 {mkey}（{name}）库里一条数据都没有 —— 检查 sources.py "
                    f"里这个市场的源，或跑一次 make build 看采集日志"
                )
                continue
            lag = (today - as_date(latest)).days
            if lag > fail_days:
                errs.append(
                    f"✗ G3 {mkey}（{name}）最新数据停在 {latest}，已 {lag} 天 —— "
                    f"这个源大概是死了：看 state/raw/ 里的 status，或跑 make build 复现"
                )
            elif lag > warn_days:
                print(
                    f"! G3(warn) {mkey}（{name}）最新数据 {latest}，已 {lag} 天 —— "
                    f"若是长假可忽略；否则确认源是否降级到了缓存"
                )
        # mx: 类（估值）不在 markets 里，但一样会静默变旧——单独判一次。
        # 月度数据容忍度放宽：45 天提醒、90 天报错。
        for metric in cfg.get("watchlist") or []:
            key = metric.get("key") or ""
            if not str(metric.get("raw", "")).startswith("mx:"):
                continue
            latest = market_latest(conn, [key])
            # `mx:` 是已经退场的协议前缀：2026-11-30 起估值走 `dj:`（蛋卷），
            # 由 make build 自动取；旧键标了 retired 冻结为史。
            # 这条分支现在的作用不是「提醒去补数」，而是「拦住又把它加回来」——
            # 配置里再出现 mx: 键，说明有人照着旧文档往回改。
            errs.append(
                f"✗ G3 {key}（{metric.get('label')}）用 mx: 前缀 —— 这个协议已停用，"
                f"估值改走 dj:（蛋卷 index_eva，make build 自动取）；"
                f"旧键请标 retired: true 冻结，不要再抓"
            )
        # G3-d：当天采集里 FAIL/SKIP 的源，交付物必须写出来。
        # 由来：`make rebuild`（--no-fetch）曾经只塞一句 {"cache": ...}，
        # 重建出来的日报把整个「哪个源死了」的状态区抹掉——看着比 build 出来的
        # 更干净，其实信息更少。诊断信息不能因为重渲染而消失。
        raws = sorted(paths.RAW.glob("*.json"))
        if raws:
            newest = raws[-1]
            try:
                snap = json.loads(newest.read_text(encoding="utf-8")) or {}
            except Exception:  # noqa: BLE001
                snap = {}
            fails = [k for k, v in (snap.get("status") or {}).items()
                     if str(v).startswith(("FAIL", "SKIP"))]
            rep = paths.report_path(newest.stem)
            if fails and rep.is_file():
                body = rep.read_text(encoding="utf-8")
                hidden = [k for k in fails if k not in body]
                if hidden:
                    errs.append(
                        f"✗ G3-d {newest.stem} 采集时有 {len(fails)} 个源 FAIL/SKIP，"
                        f"但日报里一个字都没提（{', '.join(hidden[:3])}…）—— "
                        f"重渲染不能把诊断信息抹掉：跑 make build，或让 rebuild 读回当天状态"
                    )
    finally:
        conn.close()
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    errs = check()
    if errs:
        print("\n".join(errs))
        return 1 if args.strict else 0
    print("✓ G3 数据新鲜度成立（每个市场都有近期观测）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
