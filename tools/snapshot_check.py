#!/usr/bin/env python3
"""snapshot_check.py — 当日快照的缺口闸门（G12）。

为什么需要它：2026-11-30 晚起东财 push2 行情接口断连，A股 的涨跌停家数 /
下跌家数占比 / 两市成交额三项直接 FAIL。它们只有实时接口、没有历史，漏一天
就是永久少一天——而那一刻整条流水线是绿的：

  · G3 只问「不太旧」：A股 最新 11-30，距今 2 天 < 5 天容差 → 静默
  · G4 只问「不比自己差」：cn 的 expect_coverage 本来就只有 0.40 → 静默
  · 分数照算（40% 权重），日报照发

两条闸门都是**相对**判据（不比昨天差、不比基线差），而 state/ 这种不可重建的
累积资产需要的判据是**绝对**的：「该采到的，必须采到」。这条闸门就判这个。

判据：
  G12-a  快照指标缺的交易日，必须逐条在 src/gaps.yaml 里认下
  G12-b  登记的缺口必须真缺（库里其实有的 → 表过时了），且 key 必须是配置里的指标
  G12-b2 每条登记必须有 why / by：说不清来历的登记等于绕过闸门
  G12-c  配置里声明 snapshot 的 em: 键必须都在 sources.EM_SNAPSHOT 里——
         否则「配置说它不可回溯」而「代码仍走缓存」，缓存会把旧值当当前值入库
         （sources.py 里 EM_SNAPSHOT 的注释就是为这个坑写的，两处真相必须对齐）

它判不了：价格序列自己一起冻住时的空洞。那种情况库里没有新交易日可比，
G12-a 看不见——由 G3 兜底，但 G3 的容差是 12 天。这条限制写在这里，别假装没有。

用法：
    python3 tools/snapshot_check.py [--strict]
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

import yaml  # noqa: E402


def _load_gaps() -> List[dict]:
    if not paths.GAPS.is_file():
        return []
    cfg = yaml.safe_load(paths.GAPS.read_text(encoding="utf-8")) or {}
    return cfg.get("gaps") or []


def _expand(entries: List[dict]) -> Dict[Tuple[str, str], dict]:
    """把 {keys:[..], dates:[..]} 展开成 (指标, 日期) → 条目，便于逐日核对。"""
    out: Dict[Tuple[str, str], dict] = {}
    for e in entries:
        keys = e.get("keys") or ([e["key"]] if e.get("key") else [])
        dates = e.get("dates") or ([e["date"]] if e.get("date") else [])
        for k in keys:
            for d in dates:
                out[(str(k), str(d))] = e
    return out


def _dates(conn: sqlite3.Connection, keys: List[str]) -> set:
    if not keys:
        return set()
    marks = ",".join("?" * len(keys))
    return {
        r[0]
        for r in conn.execute(
            f"SELECT DISTINCT date FROM obs WHERE metric IN ({marks})", keys
        )
    }


def _obs_has(conn: sqlite3.Connection, key: str, date: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM obs WHERE metric=? AND date=? LIMIT 1", (key, date)
        ).fetchone()
        is not None
    )


def _code_snapshot_keys() -> set | None:
    """读采集层真实的 EM_SNAPSHOT；读不到就返回 None（夹具/移植环境跳过 G12-c）。"""
    sys.path.insert(0, str(paths.SRC))
    try:
        import warnings  # noqa: PLC0415

        with warnings.catch_warnings():
            # urllib3 在系统 LibreSSL 上会喷 NotOpenSSLWarning，闸门输出里不该有它
            warnings.simplefilter("ignore")
            from ymarket import sources  # noqa: PLC0415

        return set(sources.EM_SNAPSHOT)
    except Exception:  # noqa: BLE001
        return None


def check() -> List[str]:
    cfg = yaml.safe_load(paths.METRICS.read_text(encoding="utf-8")) or {}
    if not paths.DB.is_file():
        return [f"✗ G12 数据库不存在：{paths.DB} —— 跑 make build 重建"]

    markets = cfg.get("markets") or {}
    all_keys = {
        str(x.get("key"))
        for m in markets.values()
        for x in (m.get("metrics") or [])
        if x.get("key")
    }

    acked = _expand(_load_gaps())
    errs: List[str] = []
    declared_em: set = set()

    conn = sqlite3.connect(f"file:{paths.DB}?mode=ro", uri=True)
    try:
        for (key, date), entry in acked.items():
            if key not in all_keys:
                errs.append(
                    f"✗ G12-b {paths.GAPS.name} 里登记了 {key}，但配置里没有这个指标 —— "
                    f"名字写错了，缺口没人盯"
                )
            if _obs_has(conn, key, date):
                errs.append(
                    f"✗ G12-b {key} @ {date} 登记成「永久缺失」，但库里其实有这一天的观测 —— "
                    f"表过时了：删掉这条，否则以后真缺也看不出来"
                )
            if not str(entry.get("why") or "").strip() or not str(entry.get("by") or "").strip():
                errs.append(
                    f"✗ G12-b2 {key} @ {date} 的登记没写清 why/by —— "
                    f"说不清来历的缺口等于绕闸门：怎么丢的、谁认的，必须落在表里"
                )

        for mkey, m in markets.items():
            name = m.get("name", mkey)
            metrics = m.get("metrics") or []
            snaps = [x for x in metrics if x.get("snapshot")]
            if not snaps:
                continue
            price_keys = [
                x["key"] for x in metrics if not x.get("snapshot") and x.get("key")
            ]
            price_dates = _dates(conn, price_keys)

            for x in snaps:
                key = str(x.get("key"))
                label = x.get("label", key)
                rw = str(x.get("raw") or "")
                if rw.startswith("em:"):
                    declared_em.add(rw.split(":", 1)[1])
                obs_dates = _dates(conn, [key])
                if not obs_dates:
                    errs.append(
                        f"✗ G12-a {mkey}（{name}）{label}：库里一条数据都没有 —— "
                        f"快照不可回溯，今天没采到就永久少了；先修源（看 state/raw/ 当天的 status）"
                    )
                    continue
                start = min(obs_dates)
                missing = sorted(d for d in price_dates if d >= start and d not in obs_dates)
                unacked = [d for d in missing if (key, d) not in acked]
                if unacked:
                    shown = "、".join(unacked[-6:])
                    more = f" 等 {len(unacked)} 天" if len(unacked) > 6 else ""
                    errs.append(
                        f"✗ G12-a {mkey}（{name}）{label}：价格序列走到 "
                        f"{max(price_dates)}，它却缺 {shown}{more} —— "
                        f"当日快照漏一天就永久少一天：要么当天补采，"
                        f"要么在 {paths.GAPS.name} 里认下（写清 why/by）"
                    )
    finally:
        conn.close()

    if declared_em:
        code_set = _code_snapshot_keys()
        if code_set is None:
            print("! G12(warn) 读不到 sources.EM_SNAPSHOT，跳过 G12-c（夹具或移植环境）")
        else:
            drift = sorted(declared_em - code_set)
            if drift:
                errs.append(
                    f"✗ G12-c 配置把 {', '.join('em:' + d for d in drift)} 声明成 snapshot，"
                    f"但采集层 EM_SNAPSHOT 里没有它 —— 两边不一致时代码会走缓存，"
                    f"把旧日期的值当成当前值入库：把 {drift[0]} 加进 sources.py 的 EM_SNAPSHOT"
                )
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    errs = check()
    if errs:
        print("\n".join(errs))
        return 1 if args.strict else 0
    print("✓ G12 当日快照无未认下的缺口（缺的都已写清 why/by）")
    return 0


if __name__ == "__main__":
    sys.exit(main())