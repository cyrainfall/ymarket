#!/usr/bin/env python3
"""caliber_lock.py — 口径锁（G5）：改权重必须由人认下。

「口径」= 市场组成、每个维度的权重、分位窗口、告警阈值。
它是这份日报的**判断本身**：VIX 从 0.22 调到 0.40，同一天的恐慌分会从 85 变 70。
agent 随手调权重去"让数字好看"是本项目最难发现的一类错——
程序不会报错，报告长得一模一样。

机制：metrics.yaml 的口径算一个指纹，落在 doc/caliber.lock（进 git）。
      不一致 → 红，提示「跑 make caliber-approve」。
      approve 由人跑，它会把这次改了什么逐条打印出来，人是在看清楚的前提下认下的。

它判不了：新口径是否更合理。它只保证「谁在哪天认下了哪一版」。

用法：
    python3 tools/caliber_lock.py            # 报告模式
    python3 tools/caliber_lock.py --strict   # 不一致返回 1（接进 make readonly）
    python3 tools/caliber_lock.py --diff     # 只看这次改了什么
    python3 tools/caliber_lock.py --approve  # 人确认：写锁（agent 不许代跑）
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

import yaml  # noqa: E402

CALIBER_SETTINGS = ("pct_window", "min_obs", "alert_score", "systemic_count")


def canonical() -> dict:
    cfg = yaml.safe_load(paths.METRICS.read_text(encoding="utf-8")) or {}
    st = cfg.get("settings") or {}
    out: dict = {
        "settings": {k: st.get(k) for k in CALIBER_SETTINGS},
        "markets": {},
        "watchlist": [],
    }
    for mkey, m in (cfg.get("markets") or {}).items():
        out["markets"][mkey] = {
            "name": m.get("name", mkey),
            "expect_coverage": m.get("expect_coverage"),
            "metrics": [
                {
                    "key": x.get("key"),
                    "label": x.get("label"),
                    "w": x.get("w", 0),
                    "op": (x.get("transform") or {}).get("op", "identity"),
                    "raw": x.get("raw"),
                    "num": (x.get("transform") or {}).get("num"),
                    "den": (x.get("transform") or {}).get("den"),
                }
                for x in (m.get("metrics") or [])
            ],
        }
    for x in cfg.get("watchlist") or []:
        out["watchlist"].append({"key": x.get("key"), "label": x.get("label"), "raw": x.get("raw")})
    return out


def fingerprint(obj: dict) -> str:
    body = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def load_lock() -> dict | None:
    if not paths.CALIBER_LOCK.is_file():
        return None
    try:
        return json.loads(paths.CALIBER_LOCK.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def diff(old: dict, new: dict) -> list[str]:
    """把两版口径的差异说成人话。"""
    lines: list[str] = []
    a, b = old.get("settings", {}), new.get("settings", {})
    for k in sorted(set(a) | set(b)):
        if a.get(k) != b.get(k):
            lines.append(f"  settings.{k}: {a.get(k)} → {b.get(k)}")

    am, bm = old.get("markets", {}), new.get("markets", {})
    for mk in sorted(set(bm) - set(am)):
        lines.append(f"  + 新增市场 {mk}（{bm[mk].get('name')}）")
    for mk in sorted(set(am) - set(bm)):
        lines.append(f"  - 删除市场 {mk}（{am[mk].get('name')}）")
    for mk in sorted(set(am) & set(bm)):
        if am[mk].get("expect_coverage") != bm[mk].get("expect_coverage"):
            lines.append(
                f"  {mk}.expect_coverage: {am[mk].get('expect_coverage')} "
                f"→ {bm[mk].get('expect_coverage')}"
            )
        if am[mk].get("name") != bm[mk].get("name"):
            lines.append(f"  {mk}.name: {am[mk].get('name')} → {bm[mk].get('name')}")
        oldm = {x["key"]: x for x in am[mk].get("metrics", [])}
        newm = {x["key"]: x for x in bm[mk].get("metrics", [])}
        for k in sorted(set(newm) - set(oldm)):
            lines.append(f"  + {mk} 新增维度 {k}（{newm[k].get('label')}，w={newm[k].get('w')}）")
        for k in sorted(set(oldm) - set(newm)):
            lines.append(f"  - {mk} 删除维度 {k}（{oldm[k].get('label')}）")
        for k in sorted(set(oldm) & set(newm)):
            o, n = oldm[k], newm[k]
            for f in ("w", "op", "raw", "label"):
                if o.get(f) != n.get(f):
                    lines.append(f"  {mk}/{k}.{f}: {o.get(f)} → {n.get(f)}")

    aw = {x["key"]: x for x in old.get("watchlist", [])}
    bw = {x["key"]: x for x in new.get("watchlist", [])}
    for k in sorted(set(bw) - set(aw)):
        lines.append(f"  + watchlist 新增 {k}（{bw[k].get('label')}）")
    for k in sorted(set(aw) - set(bw)):
        lines.append(f"  - watchlist 删除 {k}（{aw[k].get('label')}）")
    # 已有的观察项改了源或名字也要说清楚——之前只比 key 集合，
    # 「把 10Y 从 Yahoo 换成 FRED」这种改动会被 diff 漏掉，而 hash 又对不上，
    # 结果就是 G5 红了但 approve 时看不到改了什么。
    for k in sorted(set(aw) & set(bw)):
        for f in ("label", "raw"):
            if aw[k].get(f) != bw[k].get(f):
                lines.append(f"  watchlist/{k}.{f}: {aw[k].get(f)} → {bw[k].get(f)}")
    return lines


def check() -> list[str]:
    new = canonical()
    new_hash = fingerprint(new)
    lock = load_lock()
    if lock is None:
        return [
            f"✗ G5 口径锁缺失：{paths.CALIBER_LOCK.relative_to(paths.ROOT)} 不存在或读不动 —— "
            f"跑 make caliber-approve 由人认下当前这一版口径（agent 不许代跑）"
        ]
    if lock.get("hash") != new_hash:
        changed = diff(lock.get("caliber") or {}, new)
        body = "\n".join(changed) if changed else "  （指纹变了但结构没变，可能是手改过锁文件）"
        return [
            "✗ G5 口径变了，但没人认下 —— 当前 metrics.yaml 与 doc/caliber.lock 不一致：",
            body,
            "      —— 看清楚上面的差异，确认无误后由人跑 make caliber-approve；"
            "改权重会让同一天的历史分数变样，所以这一步必须有人签字",
        ]
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--diff", action="store_true")
    ap.add_argument("--approve", action="store_true")
    args = ap.parse_args()

    new = canonical()
    new_hash = fingerprint(new)
    lock = load_lock()

    if args.diff:
        changed = diff((lock or {}).get("caliber") or {}, new)
        print("\n".join(changed) if changed else "· 口径与锁一致，没有差异")
        return 0

    if args.approve:
        changed = diff((lock or {}).get("caliber") or {}, new)
        print("这次要认下的口径变更：")
        print("\n".join(changed) if changed else "  （与上一版完全一致，刷新确认时间）")
        payload = {
            "hash": new_hash,
            "approved_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "approved_by": getpass.getuser(),
            "note": "由 make caliber-approve 写入；改 metrics.yaml 后必须重新确认",
            "caliber": new,
        }
        paths.CALIBER_LOCK.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"\n✓ 已写入 {paths.CALIBER_LOCK.relative_to(paths.ROOT)}（hash {new_hash[:12]}…）")
        return 0

    errs = check()
    if errs:
        print("\n".join(errs))
        return 1 if args.strict else 0
    print("✓ G5 口径锁成立（当前口径就是 doc/caliber.lock 里被认下的那一版）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
