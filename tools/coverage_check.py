#!/usr/bin/env python3
"""coverage_check.py — 分数覆盖率闸门（G4）。

判据：最新一期的分数，实际 coverage 比该市场声明的 expect_coverage 低太多 → 红。

为什么需要它：一个市场 7 个维度掉到 1 个，分数照样能算出来（分母只剩 0.10），
报告上还是个漂亮的两位数——但那个数字只反映了一个维度。
2026-11-29 首跑时 A股 就是 25% 覆盖，报告没说谎，但没人会注意到。

三档：
  error  actual < expect - coverage_fail_gap   （真的掉维度了）
  warn   actual < expect - coverage_warn_gap   （掉了一点点，值得看一眼）
  （A股 在累积期把 expect_coverage 写低到 0.40，就是明说「我知道它现在薄」）

它判不了：coverage 里的权重分配合不合理——那是 calibrate 的事，不是 check 的事。

用法：
    python3 tools/coverage_check.py [--strict]
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

import yaml  # noqa: E402


def check() -> list[str]:
    cfg = yaml.safe_load(paths.METRICS.read_text(encoding="utf-8")) or {}
    st = cfg.get("settings") or {}
    fail_gap = float(st.get("coverage_fail_gap", 0.15))
    warn_gap = float(st.get("coverage_warn_gap", 0.005))

    if not paths.DB.is_file():
        return [f"✗ G4 数据库不存在：{paths.DB} —— 跑 make build"]

    conn = sqlite3.connect(f"file:{paths.DB}?mode=ro", uri=True)
    errs: list[str] = []
    try:
        row = conn.execute("SELECT MAX(date) FROM scores").fetchone()
        if not row or not row[0]:
            return ["✗ G4 scores 表是空的 —— 还没算过分：跑 make build"]
        date = row[0]
        got = {
            market: (score, cov)
            for market, score, cov in conn.execute(
                "SELECT market, score, coverage FROM scores WHERE date=?", (date,)
            )
        }
        for mkey, m in (cfg.get("markets") or {}).items():
            name = m.get("name", mkey)
            expect = float(m.get("expect_coverage", 1.0))
            if mkey not in got:
                errs.append(
                    f"✗ G4 {mkey}（{name}）在 {date} 这一期完全没有分数 —— "
                    f"这个市场的源全断了，看 make build 的采集日志"
                )
                continue
            score, cov = got[mkey]
            cov = float(cov or 0.0)
            if score is None or cov <= 0:
                errs.append(
                    f"✗ G4 {mkey}（{name}）分数为空（coverage={cov:.2f}）—— "
                    f"没有任何维度出得了分位，别把这一期推出去"
                )
            elif cov < expect - fail_gap:
                errs.append(
                    f"✗ G4 {mkey}（{name}）coverage={cov:.2f}，比基线 {expect:.2f} "
                    f"低出 {expect - cov:.2f} —— 维度掉了：看 state/raw/ 里当天的 status，"
                    f"确认是哪个源 FAIL/STALE 了；若这个市场从此就该更薄，"
                    f"改 metrics.yaml 的 expect_coverage 并跑 make caliber-approve"
                )
            elif cov < expect - warn_gap:
                print(
                    f"! G4(warn) {mkey}（{name}）coverage={cov:.2f} < 基线 {expect:.2f}"
                    f" —— 掉了一点点维度，分数还可用但先看一眼采集日志"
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
    print("✓ G4 覆盖率成立（每个市场的维度和基线相当）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
