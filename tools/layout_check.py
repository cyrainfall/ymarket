#!/usr/bin/env python3
"""layout_check.py — 三层边界闸门（G1）。第一条闸门的范本。

判三件事：
  L1  四个层目录各就各位（src / generated / deliver / state）
  L2  每层有一份 README.md 层契据（谁写、手改了会怎样、怎么重建）
  L3  src/ 里的代码不许写路径字面量（必须走 tools/paths.py）
  L4  仓库根的 .env（密钥）不许被 git 跟踪，且必须在 .gitignore 里
  L5  doc/archive/ 的每个条目必须在同目录 README.md 里说明来历

为什么 L3 重要：路径字面量是布局漂移的唯一入口。允许 `open("out/x.md")`
就等于允许下一个人把交付物写到只有他记得的地方，闸门还在读旧位置。

它判不了：目录里内容对不对、文件属于哪一层是否合理——那要人看。
它只判「东西在不在它声明的层里、层有没有契据」。

用法：
    python3 tools/layout_check.py            # 报告模式
    python3 tools/layout_check.py --strict   # 失败返回 1（接进 make readonly）
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

# 密钥文件名。这个仓库是 public，误提交一次就等于永久泄露（历史里擦不掉）。
SECRET_FILE = ".env"

LAYERS = (
    ("源", paths.SRC),
    ("生成", paths.GEN),
    ("交付", paths.DELIVER),
    ("累积状态", paths.STATE),
)

# 只在「真的做 IO」的调用里查字面量，避免误伤用户可见文案。
IO_CALL = re.compile(r"""\b(open|Path|connect|makedirs?|read_text|write_text)\(\s*[fr]?["']([^"']+)["']""")
LEAK = re.compile(r"(^|/)(src|state|deliver|generated|out|data)/")


def check() -> list[str]:
    errs: list[str] = []

    # L1 目录边界
    for label, d in LAYERS:
        if not d.is_dir():
            errs.append(
                f"✗ L1 目录边界：{label}层 {d.name}/ 不存在 —— "
                f"要么 mkdir 补上，要么改 tools/paths.py；别在别的脚本里写路径字面量绕过"
            )

    # L2 层契据
    for label, d in LAYERS:
        if d.is_dir() and not (d / "README.md").is_file():
            errs.append(
                f"✗ L2 层契据：{d.name}/README.md 缺失 —— 补一份，写清这层谁写、"
                f"手改了会怎样、怎么重建；没有契据的层，下个 agent 就把手改当合法操作"
            )

    # L3 路径字面量
    if paths.SRC.is_dir():
        for py in sorted(paths.SRC.rglob("*.py")):
            try:
                text = py.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                for m in IO_CALL.finditer(line):
                    literal = m.group(2)
                    if LEAK.search(literal):
                        rel = py.relative_to(paths.ROOT)
                        errs.append(
                            f"✗ L3 路径字面量：{rel}:{lineno} 里出现 {literal!r} —— "
                            f"从 tools/paths.py 取路径（例如 paths.DELIVER / paths.DB）；"
                            f"布局只能有一个答案"
                        )
    # L4 密钥不入库
    errs.extend(_check_secret())
    # L5 归档目录不是垃圾抽屉
    errs.extend(_check_archive())

    return errs


ARCHIVE = paths.DOC / "archive"


def _check_archive() -> list[str]:
    """归档目录的每个条目都必须在同目录 README 里被点名。

    为什么这条要机械判：`doc/archive/` 没有闸门守着（它不在四层里），
    于是它会自然长成垃圾抽屉——「先扔这儿，以后再说」。三个月后没人知道
    某个 JSON 是谁、哪次、为什么留的，而它又不会被删（因为「说不定有用」）。
    规则只有一条：**留着就得说清为什么留着**。说不清的就该删。
    """
    if not ARCHIVE.is_dir():
        return []                      # 没有归档目录就没有这个风险面
    readme = ARCHIVE / "README.md"
    if not readme.is_file():
        return [
            "✗ L5 归档目录缺 README：doc/archive/ 存在但没有 README.md —— "
            "归档必须自己交代「谁、哪次、为什么留着」；不写就没人敢删，最后烂在仓库里"
        ]
    text = readme.read_text(encoding="utf-8")
    orphans = [p.name for p in sorted(ARCHIVE.iterdir())
               if p.name != "README.md" and p.name not in text]
    if orphans:
        return [
            "✗ L5 这些归档条目没在 doc/archive/README.md 里说明来历："
            + "、".join(orphans)
            + " —— 归档不是垃圾抽屉：写清「谁、哪次、为什么留着」，"
              "说不清的就删掉，别留着等下一个人猜"
        ]
    return []


def _check_secret() -> list[str]:
    env = paths.ROOT / SECRET_FILE
    if not env.is_file():
        return []          # 没这个文件就没有泄露面
    ign = paths.ROOT / ".gitignore"
    if not ign.is_file():
        return [
            f"✗ L4 密钥：{SECRET_FILE} 存在但仓库没有 .gitignore —— "
            f"加一行 {SECRET_FILE}；这是 public 仓库，提交一次就擦不掉"
        ]
    lines = {ln.strip() for ln in ign.read_text(encoding="utf-8").splitlines()}
    if SECRET_FILE not in lines:
        return [
            f"✗ L4 密钥：{SECRET_FILE} 里的 key 可能被提交 —— "
            f"在 .gitignore 加一行 {SECRET_FILE}，跑 git status 确认它不再出现"
        ]
    # 已经是 git 仓库的话，再确认它真的没被跟踪
    if (paths.ROOT / ".git").is_dir():
        import subprocess  # noqa: PLC0415

        r = subprocess.run(["git", "ls-files", "--error-unmatch", SECRET_FILE],
                           cwd=paths.ROOT, capture_output=True, text=True)
        if r.returncode == 0:
            return [
                f"✗ L4 密钥：{SECRET_FILE} 已被 git 跟踪 —— "
                f"跑 git rm --cached {SECRET_FILE}，然后轮换这个 key（历史里已经泄露了）"
            ]
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="有失败即返回 1")
    args = ap.parse_args()
    errs = check()
    if errs:
        print("\n".join(errs))
        return 1 if args.strict else 0
    print("✓ G1 三层边界成立（目录各就各位、契据齐全、src/ 无路径字面量、密钥未入库、归档有交代）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
