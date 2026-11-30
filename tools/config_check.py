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
  G10-a 每个市场的 valuation 必须配 valuation_pb，且两者**同源**（前缀相同）
  G10-c retired 项冻结为史：不许被任何市场引用、必须有 raw（留住出处）
  G11-a 板块项必须声明 type / by / market（漏了就静默掉出表，页面上看不出来）
  G11-c 板块层不许被市场层引用（两个尺度混用，等于改口径而没人签字）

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
RAW_PREFIXES = {"cboe", "em", "yahoo", "kraken", "crypto", "fred", "mx", "edb", "mxapi", "dj"}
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

    errs.extend(_check_valuation(cfg, {m.get("key"): m for m in watchlist}))
    errs.extend(_check_sectors(cfg))
    return errs


def _prefix(raw) -> str:
    return str(raw or "").split(":", 1)[0] if raw else ""


def _check_valuation(cfg: dict, watch: dict[str, dict]) -> list[str]:
    """G10-a / G10-c：PE 与 PB 必须成对且同源；retired 项必须真的退场。

    G10-a 为什么是硬判据：背离 = PE 分位 − PB 分位。两个分位的源或窗口不同，
    减出来的是「两个口径的差」，不是盈利的位置——而页面上它长得跟真结论一样。
    """
    errs: list[str] = []

    for mkey, m in (cfg.get("markets") or {}).items():
        name = m.get("name") or mkey
        vkey, pkey = m.get("valuation"), m.get("valuation_pb")
        if not vkey:
            continue
        if not pkey:
            errs.append(
                f"✗ G10-a {mkey}（{name}）有 valuation 但没写 valuation_pb —— "
                f"只有 PE 一个轴时，「贵」可能只是盈利在谷底；补上 PB 才能判背离"
            )
            continue
        prefix_a = _prefix((watch.get(vkey) or {}).get("raw"))
        prefix_b = _prefix((watch.get(pkey) or {}).get("raw"))
        if prefix_a != prefix_b:
            errs.append(
                f"✗ G10-a {mkey}（{name}）的 PE 源 {prefix_a or '?'} 与 PB 源 "
                f"{prefix_b or '?'} 不同 —— 背离必须是同一把尺子下的两个分位，"
                f"不同源相减等于用两个口径的差冒充盈利位置"
            )

    referenced = set()
    for m in (cfg.get("markets") or {}).values():
        for field in ("valuation", "valuation_pb", "erp", "earnings"):
            if m.get(field):
                referenced.add(m[field])

    for key, metric in watch.items():
        if not metric.get("retired"):
            continue
        if key in referenced:
            errs.append(
                f"✗ G10-c {key} 标了 retired（冻结为史），却仍被某个市场引用 —— "
                f"冻结的序列不再抓取，指过去就是一个永远不动的旧值"
            )
        if not metric.get("raw"):
            errs.append(
                f"✗ G10-c {key} 标了 retired 但没有 raw —— 出处丢了，"
                f"以后没人说得清这条冻结序列当初从哪个源来"
            )
    return errs


def _check_sectors(cfg: dict) -> list[str]:
    """G11-a / G11-c：板块层是独立的展示配置，不是口径。

    它和 metrics.yaml 的 markets 段落必须**互相不引用**：
    板块分位一旦被某个市场当作 valuation/erp/earnings，那就是把 42 选 1 的
    横截面结论灌进 5 选 1 的市场判定——口径变了，但没人跑 caliber-approve。
    """
    if not paths.SECTORS.is_file():
        return [f"✗ G11-a 板块配置缺失：{paths.SECTORS} 不存在 —— "
                f"从 git 恢复；没有它仪表盘的「板块机会」整节会静默消失"]

    sec = yaml.safe_load(paths.SECTORS.read_text(encoding="utf-8")) or {}
    settings = sec.get("settings") or {}
    hints = settings.get("type_hints") or {}
    rows = sec.get("sectors") or []
    errs: list[str] = []
    if not rows:
        return ["✗ G11-a sectors.yaml 的 sectors 是空的 —— 板块层没有可展示的东西"]

    # tiers 是三档之外的第四档来源：写坏了会让整列档位静默错位
    tiers = settings.get("tiers") or []
    edges = [float(t[0]) for t in tiers if isinstance(t, (list, tuple)) and len(t) >= 2]
    if len(edges) != len(tiers) or not edges or edges != sorted(edges) or edges[-1] <= 100:
        errs.append("✗ G11-a settings.tiers 必须是递增的 [阈值, 档名] 列表且最后一档 > 100 —— "
                    "否则每一行的档位都会静默错位一档")

    seen: dict[str, str] = {}
    for row in rows:
        code = str(row.get("code") or "").strip()
        name = str(row.get("name") or "").strip() or code
        if not code:
            errs.append("✗ G11-a sectors.yaml 有板块没写 code")
            continue
        if code in seen:
            errs.append(f"✗ G11-a 板块 code 重复：{code} 同时是 {seen[code]} 和 {name} —— "
                        f"两条序列会互相覆盖，后一个静默赢")
        else:
            seen[code] = name

        t = str(row.get("type") or "").strip()
        if not t:
            errs.append(f"✗ G11-a 板块 {name}（{code}）没写 type —— "
                        f"type 决定「PE−PB 背离」怎么读：周期是底部特征，成长是价值陷阱。"
                        f"少了它，那一列就没人有义务解释")
        elif t not in hints:
            errs.append(f"✗ G11-a 板块 {name}（{code}）的 type={t!r} 不在 "
                        f"settings.type_hints 里（{', '.join(sorted(hints)) or '空'}）—— "
                        f"背离提示会静默退化成一句泛泛的话")

        by = str(row.get("by") or "").strip().upper()
        if by not in ("PE", "PB"):
            errs.append(f"✗ G11-a 板块 {name}（{code}）的 by={row.get('by')!r} 必须是 PE 或 PB —— "
                        f"它就是「这块用哪把尺子量」的唯一声明")

        if not str(row.get("market") or "").strip():
            errs.append(f"✗ G11-a 板块 {name}（{code}）没写 market —— 表里会空一列")

        # reuse：借用某个市场层的估值序列。它必须是市场真的在用的那一对键，
        # 否则就成了「随便指一条序列冒充这个指数的估值」的后门。
        refs = set()
        for m in (cfg.get("markets") or {}).values():
            for f in ("valuation", "valuation_pb"):
                if m.get(f):
                    refs.add(m[f])
        for field in ("reuse", "reuse_pb"):
            target = row.get(field)
            if not target:
                continue
            if target not in refs:
                errs.append(
                    f"✗ G11-a 板块 {name}（{code}）的 {field}={target} 没被任何市场引用 —— "
                    f"reuse 只能借市场层真正在用的估值序列，否则等于换个名字塞一条别的数据"
                )

    # G11-c 板块层被市场层引用
    bad = []
    for mkey, m in (cfg.get("markets") or {}).items():
        for field in ("valuation", "erp", "earnings"):
            v = str(m.get(field) or "")
            if v.startswith("sec_"):
                bad.append(f"{mkey}.{field}={v}")
        for mt in m.get("metrics") or []:
            if str(mt.get("key") or "").startswith("sec_"):
                bad.append(f"{mkey}.metrics/{mt.get('key')}")
    if bad:
        errs.append(
            "✗ G11-c 板块层的键被市场层引用了：" + "、".join(bad)
            + " —— 板块是横截面（42 选 1），市场是单尺度（5 选 1），"
              "混用等于用一个横截面结论改口径，而 caliber-approve 不会因此触发"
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
