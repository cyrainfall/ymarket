#!/usr/bin/env python3
"""ymarket 每日入口。

  python3 src/daily.py              # 采集 + 算分 + 出交付物
  python3 src/daily.py --no-fetch   # 不联网，用库里已有数据重渲染（改样式时用）
  python3 src/daily.py --date 2026-11-27

产物（路径全部来自 tools/paths.py，本文件不写任何路径字面量）：
  deliver/<date>/report.md       Markdown 日报
  deliver/<date>/dashboard.html  自包含 HTML 仪表盘
  deliver/<date>/digest.txt      推送到聊天的那段摘要
  deliver/latest -> <date>       最新一期的软链
  generated/archive/<date>.csv   每日归档（进 git，可 diff 可审计）

每次成功渲染都会给交付物盖指纹（tools/gen_manifest.py），手改即红。
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 交付物的"上游"：改了这些就必须重跑，否则 deliver 与源不一致。
# 刻意不含 state/ymarket.db —— 它每次运行都会变，纳入指纹只会制造噪音；
# 数据库的完整性由 G3（新鲜度）和 G6（状态单调性）两条闸门盯着。
MANIFEST_INPUTS = [
    "src/metrics.yaml",
    "src/sectors.yaml",
    "src/daily.py",
    "src/ymarket/core.py",
    "src/ymarket/report.py",
    "src/ymarket/dashboard.py",
    "src/ymarket/sources.py",
    "src/ymarket/sectors.py",
]


def load_dotenv(path: Path) -> None:
    """读项目根的 .env（不进 git）。已经存在的环境变量优先，不覆盖。"""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def bootstrap():
    """把 cwd 钉在项目根，再 import 布局与业务代码。"""
    os.chdir(ROOT)
    load_dotenv(ROOT / ".env")
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "tools"))
    import paths  # noqa: PLC0415

    return paths


def write_archive(paths, conn, date: str) -> Path:
    """把当天所有指标值与分数落成一张可 diff 的 CSV。"""
    p = paths.archive_path(date)
    rows = []
    for metric, value in conn.execute(
        "SELECT metric, value FROM obs WHERE date=? ORDER BY metric", (date,)
    ):
        rows.append((date, "metric", metric, f"{value:.6g}"))
    for market, score, cov in conn.execute(
        "SELECT market, score, coverage FROM scores WHERE date=? ORDER BY market", (date,)
    ):
        if score is not None:
            rows.append((date, "score", market, f"{score:.2f}"))
            rows.append((date, "coverage", market, f"{cov:.2f}"))
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "kind", "key", "value"])
        w.writerows(rows)
    return p


def link_latest(paths, date: str) -> None:
    link = paths.DELIVER / "latest"
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(date, target_is_directory=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="每日市场恐慌监控")
    ap.add_argument("--no-fetch", action="store_true", help="不联网，用本地库重渲染")
    ap.add_argument("--date", default=None, help="报告日期（默认取最新数据日）")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    paths = bootstrap()
    from ymarket import core, dashboard, report, sectors, sources  # noqa: PLC0415

    log = (lambda *a: None) if args.quiet else print

    paths.ensure_runtime_dirs()
    cfg = core.load_config(str(paths.METRICS))
    # 板块层是独立配置：它不进恐慌分、不进机会窗排序键，所以不该和口径锁
    # 绑在同一个文件里（加一个候选板块不该需要人签字）。
    sec_cfg = (core.load_config(str(paths.SECTORS))
               if paths.SECTORS.is_file() else {})
    conn = core.connect(str(paths.DB))
    obs = core.load_obs(conn)

    raw, status, notes = {}, {}, []

    if args.no_fetch:
        # 库里存的是「变换后」的指标值，不是原始序列。
        # 所以 no-fetch 只能直接用它——重跑 apply_transform 会把波动率再算一遍波动率。
        # 代价：metrics.yaml 新加的派生指标要跑一次 make build 才会出现在库里。
        # 这里显式列出缺哪些，避免「配置改了但库没跟上」被静默忽略。
        series, meta = dict(obs), core.metadata(cfg)
        missing = [k for k in meta if k not in obs]
        if missing:
            notes.append(
                f"--no-fetch 下缺 {len(missing)} 个指标（{', '.join(sorted(missing)[:5])}"
                f"{'…' if len(missing) > 5 else ''}）—— 它们还没落库；跑 make build 补齐"
            )
        # --no-fetch 不下网，但当天采集时的 status 已经落在 state/raw/<date>.json。
        # 不读它，重建出来的交付物就会把「哪个源 FAIL 了」整块抹掉——看着比 build
        # 出来的更干净，其实信息更少。诊断信息不该因为重渲染而消失。
        status = {"cache": f"ok 本地库 {len(obs)} 个序列（--no-fetch）"}
        snap_file = paths.RAW / f"{dt.date.today().isoformat()}.json"
        if snap_file.is_file():
            try:
                saved = (json.loads(snap_file.read_text(encoding="utf-8")) or {}).get("status") or {}
                if saved:
                    status.update(saved)
                    notes.append(f"--no-fetch 复用 {snap_file.name} 里当天采集的源状态")
            except Exception:  # noqa: BLE001
                pass

    else:
        log("→ 采集")
        raw, status = sources.collect(
            sources.needed_raw_keys(cfg), log=log, cache_dir=str(paths.CACHE)
        )

        # 两遍：第一遍把当日快照指标（成交额）落库，第二遍才能算依赖历史的放大倍数
        series, meta, notes = core.build_metrics(cfg, raw, obs)
        for key, s in series.items():
            core.upsert_series(conn, key, s)
        conn.commit()

        obs = core.load_obs(conn)
        series, meta, notes = core.build_metrics(cfg, raw, obs)
        for key, s in series.items():
            core.upsert_series(conn, key, s)
        conn.commit()
        obs = core.load_obs(conn)

        # 板块层：一次列表调用拿到当日 pe/pb/roe/股息率，缺 10 年历史的才逐指数回灌。
        # 单独一遍是因为它不在 metrics.yaml 的 watchlist 里——不进 needed_raw_keys，
        # 也就不会被 collect() 顺带抓。
        log("→ 板块")
        sec_series, sec_status, sec_notes = sources.collect_sectors(
            sec_cfg, obs, log=log, cache_dir=str(paths.CACHE))
        for key, s in sec_series.items():
            core.upsert_series(conn, key, s)
        conn.commit()
        status.update(sec_status)
        notes.extend(sec_notes)
        obs = core.load_obs(conn)

        try:
            snapshot = paths.RAW / f"{dt.date.today().isoformat()}.json"
            snapshot.write_text(
                json.dumps({"status": status,
                            "series": {k: v[-120:] for k, v in raw.items()}},
                           ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception as e:  # noqa: BLE001
            log(f"  (原始快照未写入: {e})")

    dates = sorted({d for s in series.values() for d, _ in s})
    date = args.date or (dates[-1] if dates else dt.date.today().isoformat())

    log("→ 算分")
    scored = core.score_all(cfg, series, meta)
    core.save_scores(conn, scored)
    conn.commit()
    history = core.load_score_history(conn)

    # 交付物要看**全部已落库的序列**，不只是这一轮重算出的指标。
    # build_metrics 只产出 metrics 里声明的维度；估值（val_*）、盈利（val_cn_eps_yoy）
    # 和流动性（liq_*）是由 ingest / watchlist 写进库的，不在它的输出里。
    # 只把 series 递下去，build 路径上的「估值 × 恐慌」象限和机会窗就会整节变空，
    # 而 --no-fetch 路径（series=obs）看起来又是好的 —— 这种「一条路径能跑、另一条不能」
    # 的错，靠手测最容易漏。obs 已经 upsert 过今年的新值，合并不会让旧值盖掉新值。
    render_series = {**series, **obs}

    built_sectors = (sectors.build_sectors(sec_cfg, cfg["settings"], render_series, date)
                     if sec_cfg else None)
    if built_sectors and built_sectors["missing"]:
        notes.append("板块层缺序列：" + "、".join(built_sectors["missing"][:6]))

    log("→ 渲染")
    md = report.build_report(cfg, meta, render_series, scored, date, status, notes, history,
                            sectors=built_sectors)
    digest = report.build_digest(cfg, render_series, scored, date, status, history,
                                 sectors=built_sectors)
    page = dashboard.build_dashboard(
        cfg, render_series, scored, date, status, notes, history, sectors=built_sectors)

    out = paths.deliver_dir(date)
    out.mkdir(parents=True, exist_ok=True)
    paths.report_path(date).write_text(md, encoding="utf-8")
    paths.dashboard_path(date).write_text(page, encoding="utf-8")
    paths.digest_path(date).write_text(digest + "\n", encoding="utf-8")
    link_latest(paths, date)
    archive = write_archive(paths, conn, date)

    log("→ 盖指纹")
    import gen_manifest  # noqa: PLC0415
    for rel in (f"deliver/{date}/report.md",
                f"deliver/{date}/dashboard.html",
                f"deliver/{date}/digest.txt"):
        gen_manifest.stamp(rel, by="src/daily.py", inputs=MANIFEST_INPUTS, root=ROOT)

    if not args.quiet:
        print()
    print(digest)
    if not args.quiet:
        print()
        print(f"日报    {paths.report_path(date)}")
        print(f"仪表盘  {paths.dashboard_path(date)}")
        print(f"归档    {archive}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
