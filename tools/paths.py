#!/usr/bin/env python3
"""paths.py — 这个项目「东西放在哪」的唯一答案。

为什么单独立一个文件：路径散在 N 个脚本里就是 N 份会各自漂移的真相——
改一次布局要 grep 全仓，漏一处就是「脚本写去新位置、闸门读旧位置，
两边都说自己是对的」。所有脚本（src/ 和 tools/ 都算）从这里拿路径；
改布局只改这里。

约束：本模块以 **当前工作目录** 为项目根（make / 定时任务都在根目录跑）。
selftest 正是靠这一点，在临时夹具目录里复现全部判据。

它判不了：目录里该有什么内容——那是 layout_check 和各条领域闸门的事。
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path.cwd()
if not (ROOT / "AGENTS.md").is_file():
    raise SystemExit(f"✗ 请在项目根目录跑（{ROOT} 下没有 AGENTS.md）")

# ── 三层 + 一份累积状态 ──────────────────────────────────
SRC = ROOT / "src"            # 源：人写
GEN = ROOT / "generated"      # 生成：脚本写，禁止手改
DELIVER = ROOT / "deliver"    # 交付：推送出去的那一份
STATE = ROOT / "state"        # 累积状态：不可重建，删了就没了

TOOLS = ROOT / "tools"

# ── 文档 ──────────────────────────────────────────────
DOC = ROOT / "doc"
LEDGER = DOC / "corrections.md"
MAP = DOC / "MAP.md"
CALIBER_LOCK = DOC / "caliber.lock"   # 口径锁：人跑 make caliber-approve 才更新

# ── 具体文件 ──────────────────────────────────────────
METRICS = SRC / "metrics.yaml"
SECTORS = SRC / "sectors.yaml"   # 板块候选池：只展示，不进任何分数
GAPS = SRC / "gaps.yaml"         # 已认下的永久缺口（不可回溯的当日快照）
DAILY = SRC / "daily.py"
PKG = SRC / "ymarket"

DB = STATE / "ymarket.db"
CACHE = STATE / "cache"
RAW = STATE / "raw"

ARCHIVE = GEN / "archive"             # 每日 CSV 归档（进 git，可 diff 可审计）
BASELINE = GEN / "baseline.json"      # 状态单调性基线（verify-all 末尾刷新）
MANIFEST = DELIVER / ".manifest.json" # 交付物指纹


def deliver_dir(date: str) -> Path:
    return DELIVER / date


def report_path(date: str) -> Path:
    return deliver_dir(date) / "report.md"


def dashboard_path(date: str) -> Path:
    return deliver_dir(date) / "dashboard.html"


def digest_path(date: str) -> Path:
    return deliver_dir(date) / "digest.txt"


def archive_path(date: str) -> Path:
    return ARCHIVE / f"{date}.csv"


def ensure_runtime_dirs() -> None:
    """daily.py 会调用；闸门只读，不造目录。"""
    for d in (STATE, CACHE, RAW, ARCHIVE, DELIVER):
        d.mkdir(parents=True, exist_ok=True)
