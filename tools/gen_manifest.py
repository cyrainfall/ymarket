#!/usr/bin/env python3
"""gen_manifest.py — 交付物指纹（G7）：手改必红，上游变了没重跑也必红。

为什么需要它：deliver/ 里的日报和仪表盘是"看起来能直接改"的 markdown 和 html。
一旦有人（或 agent）手改一次，就和生成链永久漂移——下次 make build 会把它悄悄
覆盖回去，或者手改者以为改了就安全了。指纹把「交付物必须由 daily.py 产生」
变成机器判得出的不变量。

判据：
  G7-a 被盖过章的交付物还在
  G7-b 内容指纹与盖章时一致（被手改 → 红）
  G7-c 盖章时记下的上游（src/ 下的代码与口径）没变（变了 → 必须重跑）

G7-c 只对**最新一期**判。历史那一期是「那天用那天的代码算出来的记录」，
今天的 src 变了也不该去重跑它——重跑会用今天的逻辑重写历史，那不是修复是伪造。
但 G7-a/G7-b 对所有期都判：历史交付物不许消失、不许被手改。

刻意不把 state/ymarket.db 算进上游：它每次运行都会变，纳进来只会天天误报。
数据库的完整性由 G3（新鲜度）和 G6（单调性）负责。

它判不了：生成脚本自己算错。指纹只保证"谁生成的、从哪些输入"，不保证内容正确。

用法：
    # 在生成脚本末尾盖章（rel 是相对项目根的路径）
    stamp("deliver/2026-11-29/report.md", by="src/daily.py",
          inputs=["src/metrics.yaml", ...])

    python3 tools/gen_manifest.py --verify --strict    # 接进 make chain
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def stamp(rel: str, by: str, inputs: list[str], root: Path | None = None) -> None:
    """给 <root>/deliver/.manifest.json 里的 rel 盖一个章。rel 相对 root。"""
    root = root or paths.ROOT
    man = root / "deliver" / ".manifest.json"
    man.parent.mkdir(parents=True, exist_ok=True)
    entries: dict = {}
    if man.is_file():
        try:
            entries = json.loads(man.read_text(encoding="utf-8")).get("entries", {})
        except json.JSONDecodeError:
            entries = {}
    body = root / rel
    if not body.is_file():
        raise FileNotFoundError(f"盖章对象不存在：{rel}")
    entries[rel] = {
        "by": by,
        "inputs": list(inputs),
        "body_sha": sha256(body),
        "input_shas": {p: sha256(root / p) for p in inputs if (root / p).is_file()},
        "stamped_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    man.write_text(
        json.dumps({"entries": entries}, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def verify(root: Path | None = None) -> list[str]:
    root = root or paths.ROOT
    man = root / "deliver" / ".manifest.json"
    if not man.is_file():
        return [
            "✗ G7 交付物没有任何指纹（deliver/.manifest.json 不存在）—— "
            "跑 make build 生成一版；不要手工维护 deliver/"
        ]
    try:
        data = json.loads(man.read_text(encoding="utf-8")).get("entries", {})
    except json.JSONDecodeError:
        return ["✗ G7 指纹文件损坏：deliver/.manifest.json —— 删掉它跑 make build 重建"]

    # 最新一期 = deliver/<date>/... 里最大的那个 date
    latest = ""
    for rel in data:
        parts = rel.split("/")
        if len(parts) >= 3 and parts[0] == "deliver":
            latest = max(latest, parts[1])

    errs: list[str] = []
    for rel, e in sorted(data.items()):
        parts = rel.split("/")
        is_latest = len(parts) >= 3 and parts[0] == "deliver" and parts[1] == latest
        f = root / rel
        if not f.is_file():
            errs.append(f"✗ G7-a {rel} 不见了 —— 跑 {e['by']} 重新生成，别手动补文件")
            continue
        if sha256(f) != e["body_sha"]:
            errs.append(
                f"✗ G7-b {rel} 被手改过 —— 交付物是生成物，别改它；"
                f"要改内容就改 src/ 里的模板或 {e['by']}，然后跑 make rebuild"
            )
        if not is_latest:
            continue          # 历史期只查在不在、有没有被手改；上游变了不算错
        for src, want in e["input_shas"].items():
            s = root / src
            if not s.is_file():
                errs.append(f"✗ G7-c 上游 {src} 不见了 —— {rel} 需要它，先恢复")
            elif sha256(s) != want:
                errs.append(
                    f"✗ G7-c 上游 {src} 已变，{rel} 没重跑 —— "
                    f"跑 make rebuild（不联网，秒级）或 make build（重新采集）"
                )
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    if not args.verify:
        print("用法：gen_manifest.py --verify [--strict]；盖章请在生成脚本里调 stamp()")
        return 2
    errs = verify()
    if errs:
        print("\n".join(errs))
        return 1 if args.strict else 0
    print("✓ G7 交付物指纹成立（没有被手改的交付物、没有变了没重跑的上游）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
