#!/usr/bin/env python3
"""corrections_ledger.py — 纠正账本的元闸门（G8）：用 lint 保证 lint 的产出。

它判什么：账本里每一行都得交代「这条纠正怎么固化」——
  · 固化形态非空、不许是「待办」
  · 必须是三种形态之一：G<n>（tools/…）/ 架构：… / 文档：…
  · 形如 G<n>（tools/xxx.py）点名的脚本必须真的存在（闸门先落地，账本才准记）
  · 日期合法（ISO YYYY-MM-DD）

它判不了：有没有漏记——那半边只有当时在场的人知道。
它判的是「记了就得说清楚」。

两档纪律在这里只留一档：别的闸门有报告模式（人在循环里反复看），
这条没有——它唯一的消费场景就是 verify-all，失败即返回 1，不存在带病通过。

用法：
    python3 tools/corrections_ledger.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

ROW = re.compile(r"^\|\s*(\d+)\s*\|\s*([-\d]+)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|$")
SCRIPT = re.compile(r"tools/([\w./-]+\.py)")
FORMS = (re.compile(r"^G\d+（tools/[\w./-]+\.py）"), re.compile(r"^架构："), re.compile(r"^文档："))


def check() -> list[str]:
    if not paths.LEDGER.is_file():
        return [
            f"✗ 账本不存在：{paths.LEDGER.relative_to(paths.ROOT)} —— "
            f"纠正发生时当场记一行，别攒"
        ]
    errs: list[str] = []
    rows = 0
    for line in paths.LEDGER.read_text(encoding="utf-8").splitlines():
        m = ROW.match(line)
        if not m:
            continue
        rows += 1
        no, date, _body, form = m.groups()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
            errs.append(f"✗ G8 第{no}行 日期 {date!r} 不是 ISO（YYYY-MM-DD）")
        if not form.strip() or form.strip() == "待办":
            errs.append(
                f"✗ G8 第{no}行 固化形态空/待办 —— 能机械判的写 G<n>（tools/哪个脚本）；"
                f"判不了的写「文档：<落在哪，为什么判不了>」"
            )
            continue
        if not any(p.match(form.strip()) for p in FORMS):
            errs.append(
                f"✗ G8 第{no}行 固化形态 {form.strip()!r} 不是三种合法形态之一 —— "
                f"应为「G<n>（tools/xxx.py）」「架构：…」或「文档：…」"
            )
        for rel in SCRIPT.findall(form):
            if not (paths.TOOLS / rel).is_file() and not (paths.ROOT / "tools" / rel).is_file():
                errs.append(f"✗ G8 第{no}行 点名的 tools/{rel} 不存在 —— 闸门先落地，账本才准记")
    if rows == 0:
        print("· 账本还是空的——第一次纠正发生时记第一行")
    return errs


def main() -> int:
    errs = check()
    if errs:
        print("\n".join(errs))
        return 1
    print("✓ G8 账本每一行都交代了固化形态（不空、没待办、点名的脚本都在）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
