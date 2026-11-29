#!/usr/bin/env python3
"""backup_state.py — 给累积状态留一份仓库外的快照。

为什么需要它：state/ymarket.db 是唯一不可重建的东西（A股 的跌停家数、下跌家数
占比、成交额放大只能一天一天往前攒）。它被 .gitignore 排除在版本控制之外——
仓库备份不了它。丢了就是丢了，而程序不会报错。

刻意不放进 `make build`：写仓库外的目录是个有副作用的动作，应该由人显式触发，
而不是每次跑日报顺手在 ~/Backups 里堆文件。

做法：用 sqlite3 的在线备份 API 拷一份（源库正在被读也没关系，拿到的是一致的
快照，不是半截文件），然后只保留最近 N 份。

用法：
    python3 tools/backup_state.py                 # 备份，保留 14 份
    python3 tools/backup_state.py --keep 30
    python3 tools/backup_state.py --dir /Volumes/X/ymarket
    YMARKET_BACKUP_DIR=... make backup            # 也可以走环境变量
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

DEFAULT_DIR = Path.home() / "Backups" / "ymarket"


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f}{unit}"
        n /= 1024.0
    return f"{n:.0f}TB"


def snapshot(dest: Path) -> tuple[int, int, str]:
    """拷一份一致的库；返回 (字节数, obs 行数, 库里最新数据日期)。"""
    src_uri = f"file:{paths.DB}?mode=ro"
    src = sqlite3.connect(src_uri, uri=True)
    dst = sqlite3.connect(str(dest))
    try:
        src.backup(dst)
        rows = dst.execute("SELECT COUNT(*) FROM obs").fetchone()[0]
        latest = dst.execute("SELECT MAX(date) FROM obs").fetchone()[0] or "?"
    finally:
        dst.close()
        src.close()
    return dest.stat().st_size, rows, latest


def prune(target: Path, keep: int) -> list[Path]:
    snaps = sorted(target.glob("ymarket-*.db"))
    dropped = snaps[:-keep] if keep > 0 and len(snaps) > keep else []
    for p in dropped:
        p.unlink(missing_ok=True)
    return dropped


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.environ.get("YMARKET_BACKUP_DIR") or str(DEFAULT_DIR))
    ap.add_argument("--keep", type=int, default=14, help="保留最近几份（0 = 不清理）")
    args = ap.parse_args()

    if not paths.DB.is_file():
        print(f"✗ 没有可备份的库：{paths.DB} —— 这不是「重跑一下就好」的东西，"
              f"先确认它是不是被误删了")
        return 1

    target = Path(args.dir).expanduser()
    target.mkdir(parents=True, exist_ok=True)

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = target / f"ymarket-{stamp}.db"
    if dest.exists():
        print(f"✗ 同名快照已存在：{dest} —— 稍等一秒再跑，别覆盖")
        return 1

    size, rows, latest = snapshot(dest)
    print(f"✓ 已备份 {dest}")
    print(f"   {human(size)}，obs {rows:,} 行，库里最新数据 {latest}")

    dropped = prune(target, args.keep)
    if dropped:
        print(f"   清理旧快照 {len(dropped)} 份（保留最近 {args.keep} 份）")

    print(f"\n提示：这个目录在仓库之外，git 备份不到它。要让它每天自动跑，"
          f"把 `make backup` 加进定时任务；只想偶尔手动跑就保持现状。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
