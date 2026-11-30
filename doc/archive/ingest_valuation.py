#!/usr/bin/env python3
"""ingest_valuation.py —— 注意：这是**旧源的归档入口**，不是当前取数路径。

2026-11-30 起估值改走 `dj:`（蛋卷 index_eva），本脚本写入的 `val_*_pe`、
`val_cn10y` 等键都已标 `retired: true`，不再被任何市场引用，**不进任何结论**。
它现在住在 doc/archive/，和它要灌的那份 JSON 在一起，是**纯归档**：
Makefile 里已经没有入口了，仓库里也没有任何地方会调用它。
不要用它「补」当前估值——补进去的是冻结键，页面上不会有任何变化；
当前估值走 `dj:`，`make build` 自动取。

ingest_valuation.py — 把 MCP 取回的估值 / 利率数据灌进累积状态。

为什么需要单独一个入口：这些数据来自 mx-ds-mcp，而 MCP 只能由 agent 在会话里
调用，`src/daily.py` 是纯脚本、拿不到。所以把「取数」和「用数」分开：

    agent 用 MCP 取 → 存成 JSON → 本脚本写 state/ymarket.db → daily.py 读库算分位

JSON 契约（同目录 valuation-mxapi-2026-11.json 是范本）：

    {
      "columns": ["2026-11-27", ...],          # 日期，升序降序都行
      "series": {
        "val_hs300_pe": ["13.66", "-", ...],   # 写法一：与 columns 等长；"-" 表缺口
        "val_cn10y": [["2026-11-27", 1.597]]   # 写法二：每个点自带日期，长度可不同
      },
      "anchors": {"val_hs300_pe": {"2019-01-31": 10.92}}   # 可选：抽样校验
    }

数值保留 MCP 原始字符串（"13.66倍" 也认）——手抄数值最容易整体错位一位，
而长度相等恰恰抓不出来，所以宁可在这一步多写几行解析、再加锚点抽样对照。

用法：
    python3 doc/archive/ingest_valuation.py                  # 灌同目录那份归档 JSON
    python3 doc/archive/ingest_valuation.py --input /tmp/new.json
    python3 doc/archive/ingest_valuation.py --dry-run        # 只校验不写库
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

# 归档脚本不在 tools/ 下，bootstrap 要自己找回去（doc/archive → 仓库根 → tools）
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import paths  # noqa: E402

DEFAULT_INPUT = Path(__file__).resolve().parent / "valuation-mxapi-2026-11.json"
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


def load_payload(path: Path) -> tuple[list[str], dict[str, list[tuple[str, float]]]]:
    """解析成 {metric: [(date, value), ...]}，缺口已剔除。两种写法都认。"""
    obj = json.loads(path.read_text(encoding="utf-8"))
    columns = obj.get("columns") or []
    series = obj.get("series") or {}
    if not series:
        raise SystemExit(f"✗ {path} 里没有 series —— 空文件？")
    col_form = any(not (v and isinstance(v[0], (list, tuple))) for v in series.values())
    if col_form and not columns:
        raise SystemExit(
            f"✗ {path} 里有序列用「与 columns 等长」的写法，却没给 columns"
        )

    out: dict[str, list[tuple[str, float]]] = {}
    for key, values in series.items():
        if values and isinstance(values[0], (list, tuple)):
            pairs = [(str(d), parse_value(v)) for d, v in values]
        else:
            if len(values) != len(columns):
                raise SystemExit(
                    f"✗ {key} 长度不符：{len(values)} 个值 vs {len(columns)} 个日期 —— "
                    f"多半是转录错位，先对齐再灌；不要靠猜"
                )
            pairs = list(zip(columns, values))
            pairs = [(d, parse_value(v)) for d, v in pairs]
        rows = [(d, v) for d, v in pairs if v is not None]
        if not rows:
            raise SystemExit(f"✗ {key} 解析后一个有效值都没有 —— 检查数值列")
        out[key] = rows
    return columns, out


def check_anchors(obj: dict, parsed: dict[str, list[tuple[str, float]]]) -> list[str]:
    """抽样对照，抓「整体错位一位」——长度相等时只有这种检查有效。"""
    errs: list[str] = []
    for key, anchors in (obj.get("anchors") or {}).items():
        if key not in parsed:
            errs.append(f"✗ 锚点校验：{key} 不在 series 里")
            continue
        table = dict(parsed[key])
        for date, expect in anchors.items():
            if date not in table:
                continue          # 增量快照不会带全部日期，跳过
            if abs(table[date] - float(expect)) > 1e-6:
                errs.append(
                    f"✗ 锚点校验：{key} 在 {date} 应为 {expect}，实际 {table[date]} —— "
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
    _columns, parsed = load_payload(path)

    errs = check_anchors(obj, parsed)
    if errs:
        print("\n".join(errs))
        return 1

    for key, rows in sorted(parsed.items()):
        vals = [v for _d, v in rows]
        first, last = min(r[0] for r in rows), max(r[0] for r in rows)
        print(f"  {key:16} {len(rows):3} 点  {first} → {last}  "
              f"范围 {min(vals):.3f}–{max(vals):.3f}")

    if args.dry_run:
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
        for key, rows in sorted(parsed.items()):
            conn.executemany(
                "INSERT INTO obs(date,metric,value) VALUES(?,?,?) "
                "ON CONFLICT(date,metric) DO UPDATE SET value=excluded.value",
                [(d, key, v) for d, v in rows],
            )
            total += len(rows)
        conn.commit()
    finally:
        conn.close()

    print(f"\n✓ 已灌入 {total} 个观测（{path.name}，{dt.date.today().isoformat()}）")
    print("  下一步：make rebuild 让日报和仪表盘用上新数据；分位要 ≥min_obs 个样本才出。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
