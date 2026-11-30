#!/usr/bin/env python3
"""config_check.py — 口径配置的静态闸门（G2）。

判的都是「agent 改 metrics.yaml 时最容易犯、且一犯就静默出错」的事：

  G2-a 每个市场的权重和必须恰好是 1.0（helper 指标 w=0 不计入）
  G2-b metric key 全局唯一（重复 key 会让后一个静默覆盖前一个）
  G2-c transform.op 必须是已实现的算子（写错名字 → 该维度悄悄变空）
  G2-d 每个 metric 必须能解析到数据：identity 要有 raw，ratio 要有 num/den
  G2-e raw 前缀必须是已接的源（拼错前缀 → 永远 FAIL，却没人看采集日志）
  G2-f 每个市场必须声明 expect_coverage（G4 的判据依赖它）
  G2-g 流动性项必须声明 group（漏了就静默掉出一栏，页面上看不出来）

为什么这些必须机械判：权重和是 0.95 时程序不会报错，分数只是"看起来还行"。

它判不了：权重选得对不对、阈值合不合理。那是人的判断，写在 doc/caliber.lock
的确认流程里（改口径要跑 make caliber-approve）。

用法：
    python3 tools/config_check.py [--strict]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

import yaml  # noqa: E402

OPS = {"identity", "ratio", "vol20", "dd60", "breadth", "amount_amp", "inv100", "erp", "yoy", "sub"}
RAW_PREFIXES = {"cboe", "em", "yahoo", "kraken", "crypto", "fred", "mx", "edb", "mxapi"}
EPS = 1e-6


def check() -> list[str]:
    errs: list[str] = []
    if not paths.METRICS.is_file():
        return [f"✗ G2 口径配置缺失：{paths.METRICS} 不存在 —— 从 git 恢复；"
                f"没有口径就没有可监控的东西"]

    cfg = yaml.safe_load(paths.METRICS.read_text(encoding="utf-8")) or {}
    markets = cfg.get("markets") or {}
    watchlist = cfg.get("watchlist") or []
    if not markets:
        return ["✗ G2-a 没有任何市场 —— metrics.yaml 的 markets 是空的"]

    seen: dict[str, str] = {}

    for mkey, m in markets.items():
        name = m.get("name") or mkey
        metrics = m.get("metrics") or []
        if not metrics:
            errs.append(f"✗ G2-a {mkey}（{name}）没有任何指标 —— 要么补指标，要么删掉这个市场")

        # G2-a 权重和
        total = sum(float(x.get("w", 0)) for x in metrics)
        if metrics and abs(total - 1.0) > EPS:
            errs.append(
                f"✗ G2-a {mkey}（{name}）权重和 = {total:.4f}，必须是 1.0 —— "
                f"改权重时把差额补到某个维度上；留 0.95 程序不会报错，分数只是不准"
            )

        # G2-f 覆盖率基线
        exp = m.get("expect_coverage")
        if exp is None:
            errs.append(
                f"✗ G2-f {mkey}（{name}）缺 expect_coverage —— 写上你认为它应该达到的"
                f"覆盖权重（满配就写 1.00）；G4 靠这个值判断「掉维度」"
            )
        elif not (0 < float(exp) <= 1.0 + EPS):
            errs.append(f"✗ G2-f {mkey} expect_coverage={exp} 不在 (0, 1] —— 它是权重占比")

        for metric in metrics:
            key = metric.get("key")
            label = metric.get("label", key)
            where = f"{mkey}/{key}（{label}）"
            if not key:
                errs.append(f"✗ G2-b {mkey} 里有指标没写 key —— 每个指标都要有稳定 key")
                continue
            # G2-b 唯一
            if key in seen:
                errs.append(
                    f"✗ G2-b metric key 重复：{key} 同时出现在 {seen[key]} 和 {mkey} —— "
                    f"后一个会静默覆盖前一个，换一个 key"
                )
            else:
                seen[key] = mkey

            t = metric.get("transform") or {}
            op = t.get("op", "identity")

            # G2-c 算子
            if op not in OPS:
                errs.append(
                    f"✗ G2-c {where} 的 transform.op = {op!r} 不存在 —— "
                    f"可用：{', '.join(sorted(OPS))}；写错名字这个维度会悄悄变成空"
                )
                continue

            # G2-d 数据来源可解析
            if op in ("identity", "vol20", "dd60", "inv100") and not metric.get("raw"):
                errs.append(f"✗ G2-d {where} 用 op={op} 但没有 raw —— 它从哪取数？")
            if op in ("ratio", "erp", "sub"):
                for f in ("num", "den"):
                    if not t.get(f):
                        errs.append(f"✗ G2-d {where} 用 op={op} 但缺 {f} —— 分子分母都要给")
            if op == "breadth" and not metric.get("raw"):
                errs.append(f"✗ G2-d {where} 用 op=breadth 但没有 raw（应指向 em:breadth）")

            # G2-e 源前缀
            raws = [metric.get("raw")] + [t.get(k) for k in ("num", "den")]
            for r in filter(None, raws):
                prefix = str(r).split(":", 1)[0]
                if prefix not in RAW_PREFIXES:
                    errs.append(
                        f"✗ G2-e {where} 的源 {r!r} 前缀 {prefix!r} 没接 —— "
                        f"已接：{', '.join(sorted(RAW_PREFIXES))}；拼错会永远 FAIL 且无人察觉"
                    )

    # watchlist
    for metric in watchlist:
        key = metric.get("key")
        if not key:
            errs.append("✗ G2-b watchlist 里有指标没写 key")
            continue
        if key in seen:
            errs.append(f"✗ G2-b metric key 重复：{key} 也出现在 watchlist")
        else:
            seen[key] = "_watchlist"
        t = metric.get("transform") or {}
        op = t.get("op", "identity")
        if op not in OPS:
            errs.append(f"✗ G2-c watchlist/{key} 的 transform.op = {op!r} 不存在")
        if op in ("ratio", "erp", "sub"):
            for f in ("num", "den"):
                if not t.get(f):
                    errs.append(
                        f"✗ G2-d watchlist/{key} 用 op={op} 但缺 {f} —— 分子分母都要给"
                    )
        elif not metric.get("raw"):
            errs.append(f"✗ G2-d watchlist/{key} 没有 raw —— 观察项也要有数据来源")

        # G2-g 分组：流动性一节按 group 分栏渲染，没写 group 的项会掉进「未分组」，
        # 页面上只是少一行，没有任何东西会报错——所以在这一层就拦住。
        if metric.get("family") == "流动性":
            g = metric.get("group")
            if not g or not str(g).strip():
                errs.append(
                    f"✗ G2-g watchlist/{key} 属于流动性但没写 group（美元 / 中国）—— "
                    f"漏了它会静默掉出一栏"
                )
            elif str(g) != str(g).strip():
                errs.append(
                    f"✗ G2-g watchlist/{key} 的 group = {g!r} 首尾有空白 —— "
                    f"会生成一个看着一样、其实是新的分组"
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
    print("✓ G2 口径配置成立（权重和=1、key 唯一、算子与数据源可解析、覆盖率基线齐全）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
