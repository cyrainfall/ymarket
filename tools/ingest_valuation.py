#!/usr/bin/env python3
"""ingest_valuation.py — 把估值数据灌进累积状态。

为什么需要单独一个入口：估值来自 mx-ds-mcp，而 MCP 只能由 agent 在会话里调用，
`src/daily.py` 是纯脚本、拿不到。所以把「取数」和「用数」分开：

    agent 用 MCP 取 → 存成 JSON → 本脚本写 state/ymarket.db → daily.py 读库算分位

JSON 契约（src/backfill/valuation.json 是范本）：

    {
      "columns": ["2026-11-27", ...],          # 日期，降序或升序都行
      "series": {
        "val_hs300_pe": ["13.66", "-", ...],   # 与 columns 等长；"-" 表示缺口
        ...
      },
      "anchors": {"val_hs300_pe": {"2019-01-31": 10.92}}   # 可选：抽样校验
    }

数值保留 MCP 原始字符串（"13.66倍" 也认），由脚本解析——手抄数值最容易错位，
所以宁可在这一步多写几行解析，也不让日期和数值靠人眼对齐。

锚点校验是防「整体错位一位」的：长度相等但错位，只有抽样对照才抓得出来。

用法：
    python3 tools/ingest_valuation.py                        # 灌 backfill 范本
    python3 tools/ingest_valuation.py --input /tmp/new.json  # 灌新取的快照
    YMARKET_INGEST_INPUT=/tmp/new.json make ingest-valuation   # 走 make 也行
    python3 tools/ingest_valuation.py --dry-run              # 只校验不写库
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

DEFAULT_INPUT = paths.SRC / "backfill" / "valuation.json"
NUM = re.compile(r"-?\d+(?:\.\d+)?")


def parse_value(raw) -> float | None:
    """'13.66倍' -> 13.66；'-' / '' / None -> None。"""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw).strip()
    if text in ("", "-", "--", "—"):
        return None
    m = NUM.search(text)
    return float(m.group()) if m else None


def load_payload(path: Path) -> tuple[list[str], dict[str, list[float | None]]]:
    obj = json.loads(path.read_text(encoding="utf-8"))
    columns = obj.get("columns") or []
    series = obj.get("series") or {}
    if not columns:
        raise SystemExit(f"✗ {path} 里没有 columns —— 空文件？")
    if not series:
        raise SystemExit(f"✗ {path} 里没有 series —— 空文件？")

    parsed: dict[str, list[float | None]] = {}
    for key, values in series.items():
        if len(values) != len(columns):
            raise SystemExit(
                f"✗ {key} 长度不符：{len(values)} 个值 vs {len(columns)} 个日期 —— "
                f"多半是转录错位，先对齐再灌；不要靠猜"
            )
        parsed[key] = [parse_value(v) for v in values]
    return columns, parsed


def check_anchors(obj: dict, columns: list[str], parsed: dict) -> list[str]:
    errs: list[str] = []
    idx = {d: i for i, d in enumerate(columns)}
    for key, anchors in (obj.get("anchors") or {}).items():
        if key not in parsed:
            errs.append(f"✗ 锚点校验：{key} 不在 series 里")
            continue
        for date, expect in anchors.items():
            if date not in idx:
                continue          # 增量快照不可能带全部日期，跳过
            got = parsed[key][idx[date]]
            if got is None or abs(got - float(expect)) > 1e-6:
                errs.append(
                    f"✗ 锚点校验：{key} 在 {date} 应为 {expect}，实际 {got} —— "
                    f"数值与日期很可能整体错位了，别写库"
                )
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input",
                    default=os.environ.get("YMARKET_INGEST_INPUT") or str(DEFAULT_INPUT))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    path = Path(args.input)
    if not path.is_file():
        print(f"✗ 找不到输入文件：{path}")
        return 1

    obj = json.loads(path.read_text(encoding="utf-8"))
    columns, parsed = load_payload(path)

    errs = check_anchors(obj, columns, parsed)
    if errs:
        print("\n".join(errs))
        return 1

    if args.dry_run:
        for key, vals in sorted(parsed.items()):
            got = [v for v in vals if v is not None]
            print(f"· {key}: {len(got)} 个有效值（共 {len(vals)} 列），"
                  f"范围 {min(got):.2f}–{max(got):.2f}")
        print("✓ 校验通过（--dry-run 未写库）")
        return 0

    if not paths.DB.is_file():
        print(f"✗ 数据库不存在：{paths.DB} —— 先跑一次 make build 建库再灌")
        return 1

    conn = sqlite3.connect(str(paths.DB))
    total = 0
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS obs("
            "date TEXT NOT NULL, metric TEXT NOT NULL, value REAL NOT NULL,"
            "PRIMARY KEY(date, metric));"
        )
        for key, vals in sorted(parsed.items()):
            rows = [(d, key, v) for d, v in zip(columns, vals) if v is not None]
            conn.executemany(
                "INSERT INTO obs(date,metric,value) VALUES(?,?,?) "
                "ON CONFLICT(date,metric) DO UPDATE SET value=excluded.value",
                rows,
            )
            total += len(rows)
            if rows:
                first, last = min(r[0] for r in rows), max(r[0] for r in rows)
                print(f"  {key:16} {len(rows):3} 点  {first} → {last}")
        conn.commit()
    finally:
        conn.close()

    print(f"\n✓ 已灌入 {total} 个观测（{path.name}，{dt.date.today().isoformat()}）")
    print("  下一步：make rebuild 让日报和仪表盘用上新数据；分位要 ≥min_obs 个样本才出。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
