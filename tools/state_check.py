#!/usr/bin/env python3
"""state_check.py — 累积状态单调性闸门（G6）。

state/ymarket.db 是本项目唯一**不可重建**的东西：CBOE 的历史随时能重下，
但 A股 的跌停家数、下跌家数占比、成交额放大只能一天一天往前攒。
一次 `mv` 或 `rm` 就能让六个月的白白攒掉，而且程序不会报错——
第二天它会用 1 个样本重新开始，分数看起来照常。

判据（对着 generated/baseline.json 比）：
  G6-a 库文件存在
  G6-b obs 的最大日期不许回退
  G6-c 每个已有 metric 的行数不许减少
  G6-d 总行数不许减少

基线由 `make verify-all` 在所有闸门通过后刷新（`--update`），
daily.py 不碰它——所以「今天跑挂了」不会顺手把基线降低，把证据吃掉。

它判不了：数据内容对不对。它只判「没有东西被删掉 / 没有时光倒流」。

用法：
    python3 tools/state_check.py [--strict]
    python3 tools/state_check.py --update     # 由 make verify-all 调用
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


def snapshot() -> dict:
    conn = sqlite3.connect(f"file:{paths.DB}?mode=ro", uri=True)
    try:
        max_date = conn.execute("SELECT MAX(date) FROM obs").fetchone()[0]
        rows = {
            metric: n
            for metric, n in conn.execute(
                "SELECT metric, COUNT(*) FROM obs GROUP BY metric ORDER BY metric"
            )
        }
        total = sum(rows.values())
    finally:
        conn.close()
    return {"max_date": max_date, "total": total, "rows": rows}


def check() -> list[str]:
    if not paths.DB.is_file():
        return [
            f"✗ G6-a 数据库不存在：{paths.DB} —— 这是累积资产，不是缓存；"
            f"从备份恢复，别指望重跑能补回来（A股广度历史补不了）"
        ]

    cur = snapshot()
    if not paths.BASELINE.is_file():
        print("· G6 还没有基线（首次运行）—— make verify-all 结束时会把当前状态记成基线")
        return []

    try:
        base = json.loads(paths.BASELINE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return [
            f"✗ G6 基线文件损坏：{paths.BASELINE.relative_to(paths.ROOT)} —— "
            f"删掉它重跑 make verify-all 重建（前提是你确定库是完整的）"
        ]

    errs: list[str] = []
    b_date, c_date = base.get("max_date"), cur["max_date"]
    if b_date and c_date and c_date < b_date:
        errs.append(
            f"✗ G6-b 日期回退：库里最新数据从 {b_date} 退回到 {c_date} —— "
            f"库被删过或换成了旧副本；从备份恢复，别在这里往下走"
        )
    for metric, want in (base.get("rows") or {}).items():
        got = cur["rows"].get(metric, 0)
        if got < want:
            errs.append(
                f"✗ G6-c 数据丢失：{metric} 从 {want} 行降到 {got} 行 —— "
                f"哪一步删过 obs？累积型指标（cn_dt / cn_breadth / em_amount）删了就补不回来"
            )
    if (base.get("total") or 0) > cur["total"]:
        errs.append(
            f"✗ G6-d 总行数从 {base.get('total')} 降到 {cur['total']} —— 库被重建过"
        )
    return errs


def update() -> int:
    if not paths.DB.is_file():
        print(f"✗ G6 无法写基线：{paths.DB} 不存在")
        return 1
    cur = snapshot()
    # 状态没变就别重写：否则每次 verify-all 都会改时间戳，工作区天天变脏，
    # 真正需要看的那次变化反而被淹没在噪音里。
    if paths.BASELINE.is_file():
        try:
            prev = json.loads(paths.BASELINE.read_text(encoding="utf-8"))
            if (prev.get("max_date"), prev.get("total"), prev.get("rows")) == \
                    (cur["max_date"], cur["total"], cur["rows"]):
                print(f"· G6 基线没变（{cur['max_date']}，{cur['total']} 行），跳过重写")
                return 0
        except json.JSONDecodeError:
            pass

    payload = {
        "updated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "max_date": cur["max_date"],
        "total": cur["total"],
        "rows": cur["rows"],
        "note": "由 make verify-all 在所有闸门通过后刷新；不要在别的脚本里写它",
    }
    paths.BASELINE.parent.mkdir(parents=True, exist_ok=True)
    paths.BASELINE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"✓ G6 基线已刷新（{cur['max_date']}，{cur['total']} 行）")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--update", action="store_true")
    args = ap.parse_args()
    if args.update:
        return update()
    errs = check()
    if errs:
        print("\n".join(errs))
        return 1 if args.strict else 0
    print("✓ G6 累积状态单调（时序没回退、没有 metric 掉行）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
