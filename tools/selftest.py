#!/usr/bin/env python3
"""selftest.py — 闸门的红绿回归：把闸门自己当被测对象。

为什么需要它：闸门「能拦住」大多只被验证过一次——手工注入故障看见红、
恢复看见绿，然后那条判据就再没人碰过。之后谁改了容差、正则、权重阈值，
闸门可能已经瞎了，而 `make verify` 依然一片绿。
**被削弱的闸门不会自己报警，只会一路绿到交付。**

做法：现场造一个「最小但合法」的工程（临时目录、用完就删），
每个用例只注入一处故障，断言闸门必须红、且红得说出判据编号。

用法（项目根）：
    python3 tools/selftest.py            # 全部
    python3 tools/selftest.py --list
    python3 tools/selftest.py --case G5  # 只跑名字含 G5 的
    python3 tools/selftest.py --keep     # 保留夹具目录，便于手工复现

退出码：0 全绿；1 有用例不对。
"""
from __future__ import annotations

import datetime as dt
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = Path(__file__).resolve().parent
PY = sys.executable

MINI_METRICS = """\
settings:
  pct_window: 60
  min_obs: 20
  alert_score: 85
  systemic_count: 3
  spark_days: 5
  stale_warn_days: 5
  stale_fail_days: 12
  coverage_fail_gap: 0.15
  coverage_warn_gap: 0.005
  div_hi: 25
  div_lo: -25

markets:
  fx:
    name: 夹具市场
    expect_coverage: 1.00
    valuation: fx_val
    valuation_pb: fx_pb
    metrics:
      - {key: fx_vix,     label: VIX,     raw: "cboe:VIX",     w: 0.8}
      # 当日快照（不可回溯）：G12 要按「价格序列走到哪天」逐日核对它
      - {key: fx_breadth, label: 下跌占比, raw: "em:breadth",  w: 0.2, snapshot: true}

# 估值只影响展示；夹具里给 25 个点，刚好越过 min_obs=20，
# 让 G9 有「库里有数据 → 交付物必须落点」的前提。
watchlist:
  - {key: fx_val, label: 夹具估值, raw: "cboe:FXVAL"}
  - {key: fx_pb,  label: 夹具净资产, raw: "cboe:FXPB"}
  # 冻结为史、且不被任何市场引用：G10-c 的绿边
  - {key: fx_old, label: 夹具旧源, raw: "cboe:FXOLD", retired: true}
  # 带 group 的流动性项：G2-g 的判据要有东西可判
  - {key: fx_nfci, label: 夹具金融条件, raw: "fred:NFCI", family: 流动性,
     group: 美元, invert: true}
"""


# 已认下的永久缺口：裸夹具里为空（没有缺口时也不能崩）
MINI_GAPS = """\
gaps: []
"""


MINI_SECTORS = """\
settings:
  tiers: [[20, "低估"], [50, "合理偏低"], [80, "合理偏高"], [101, "高估"]]
  div_hi: 25
  div_lo: -25
  stale_days: 21
  report_limit: 10
  type_hints:
    周期: "夹具：周期底部的正常形状"
    成长: "夹具：价值陷阱的形状"
sectors:
  - {code: SZTEST, name: 夹具板块, market: A股, type: 周期, by: PE}
  # 第二个板块的 PE 序列停在 60 天前：渲染层必须把它排除（否则会算出一个
  # +96 的假背离），闸门也必须同样排除。两边不同步的话，这条用例会红。
  - {code: SZSOLD, name: 夹具过期板块, market: A股, type: 周期, by: PE}
"""


def make_fixture(dst: Path) -> Path:
    """一个最小但合法的工程：每条判据都能在它上面跑出结果。"""
    today = dt.date.today().isoformat()
    for d in ("src", "generated", "deliver", "state", "doc", "tools"):
        (dst / d).mkdir(parents=True, exist_ok=True)
    (dst / "AGENTS.md").write_text("# 夹具工程\n", encoding="utf-8")
    for d in ("src", "generated", "deliver", "state"):
        (dst / d / "README.md").write_text(
            f"# {d}/\n\n层契据：谁写、手改了会怎样、怎么重建。\n", encoding="utf-8"
        )

    (dst / "src" / "metrics.yaml").write_text(MINI_METRICS, encoding="utf-8")
    (dst / "src" / "sectors.yaml").write_text(MINI_SECTORS, encoding="utf-8")
    (dst / "src" / "gaps.yaml").write_text(MINI_GAPS, encoding="utf-8")
    # 采集层的真相：G12-c 会拿它跟配置里声明的 snapshot 对账
    (dst / "src" / "ymarket").mkdir(exist_ok=True)
    (dst / "src" / "ymarket" / "__init__.py").write_text("", encoding="utf-8")
    (dst / "src" / "ymarket" / "sources.py").write_text(
        'EM_SNAPSHOT = {"breadth", "amount", "limitdown"}\n', encoding="utf-8")
    (dst / "src" / "daily.py").write_text("# 夹具入口\n", encoding="utf-8")
    (dst / "src" / "clean.py").write_text("VALUE = 1\n", encoding="utf-8")
    (dst / "tools" / "layout_check.py").write_text("# 夹具占位：账本点名要它存在\n",
                                                   encoding="utf-8")

    (dst / "doc" / "corrections.md").write_text(
        "# 纠正账本\n\n| # | 日期 | 内容 | 固化形态 |\n|---|------|------|----------|\n"
        "| 1 | 2026-01-01 | 夹具示例行 | G1（tools/layout_check.py） |\n",
        encoding="utf-8",
    )

    # 累积状态库
    conn = sqlite3.connect(str(dst / "state" / "ymarket.db"))
    conn.executescript(
        "CREATE TABLE obs(date TEXT, metric TEXT, value REAL, PRIMARY KEY(date,metric));"
        "CREATE TABLE scores(date TEXT, market TEXT, score REAL, coverage REAL,"
        " dims TEXT, PRIMARY KEY(date,market));"
    )
    conn.execute("INSERT INTO obs VALUES(?,?,?)", (today, "fx_vix", 20.0))
    conn.execute("INSERT INTO obs VALUES(?,?,?)", (today, "fx_breadth", 42.0))
    day0 = dt.date.fromisoformat(today)
    for i in range(25):
        d = (day0 - dt.timedelta(days=i)).isoformat()
        conn.execute("INSERT OR REPLACE INTO obs VALUES(?,?,?)", (d, "fx_val", 10.0 + i))
        # 反着排：最新的一天是最大值 → PB 分位 100，与 PE 的 4 差 96，必然背离
        conn.execute("INSERT OR REPLACE INTO obs VALUES(?,?,?)", (d, "fx_pb", 34.0 - i))
    for i in range(25):
        d = (day0 - dt.timedelta(days=i)).isoformat()
        conn.execute("INSERT OR REPLACE INTO obs VALUES(?,?,?)", (d, "sec_sztest_pe", 34.0 - i))
        conn.execute("INSERT OR REPLACE INTO obs VALUES(?,?,?)", (d, "sec_sztest_pb", 1.0 + i))
        old = (day0 - dt.timedelta(days=60 + i)).isoformat()
        conn.execute("INSERT OR REPLACE INTO obs VALUES(?,?,?)", (old, "sec_szsold_pe", 34.0 - i))
        conn.execute("INSERT OR REPLACE INTO obs VALUES(?,?,?)", (d, "sec_szsold_pb", 1.0 + i))
    conn.execute("INSERT INTO scores VALUES(?,?,?,?,?)", (today, "fx", 55.0, 1.0, "fx_vix:55"))
    conn.commit()
    conn.close()

    (dst / "generated" / "baseline.json").write_text(
        json.dumps({"updated_at": today, "max_date": today, "total": 1,
                    "rows": {"fx_vix": 1}}, ensure_ascii=False),
        encoding="utf-8",
    )

    # 交付物 + 指纹
    d = dst / "deliver" / today
    d.mkdir(parents=True, exist_ok=True)
    (d / "report.md").write_text(
        "# 夹具日报\n\n### 机会窗\n\n| 市场 | 估值分位（PE / PB） | 背离 | 机会窗 |\n"
        "|---|---|---|---:|\n| 夹具市场 | 4 / 100 | 盈利高位型（-96） | 55 |\n"
        "\n## 六、板块机会（候选池，不进恐慌分）\n\n| 板块 | 主看 | 分位 |\n|---|---|---:|\n"
        "| 夹具板块 | PE 34.00 | 100 |\n",
        encoding="utf-8")
    (d / "dashboard.html").write_text(
        '<!DOCTYPE html><html><body>'
        '<section id="opp"><h2>机会窗</h2><table><thead>'
        '<tr><th class="num">估值分位 PE/PB</th><th>背离</th></tr></thead><tbody>'
        '<tr class="opprow r-opp" data-market="fx" data-divergence="hi_e">'
        '<td>夹具市场</td><td>盈利高位型</td></tr>'
        '</tbody></table></section>'
        '<section id="sectors"><h2>板块机会</h2><table><tbody>'
        '<tr class="secrow" data-sector="SZTEST" data-divergence="low_e">'
        '<td>夹具板块</td><td>盈利谷底型</td></tr>'
        '<tr class="secrow" data-sector="SZSOLD" data-divergence="">'
        '<td>夹具过期板块</td><td>—</td></tr>'
        '</tbody></table></section></body></html>',
        encoding="utf-8")
    sys.path.insert(0, str(TOOLS))
    import gen_manifest  # noqa: PLC0415

    for rel in (f"deliver/{today}/report.md", f"deliver/{today}/dashboard.html"):
        gen_manifest.stamp(rel, by="夹具生成脚本",
                           inputs=["src/metrics.yaml"], root=dst)

    # 口径锁：走真实代码路径生成，避免在夹具里重写一套哈希
    subprocess.run([PY, str(TOOLS / "caliber_lock.py"), "--approve"],
                   cwd=dst, capture_output=True, text=True, check=False)
    return dst


def _today(d: Path) -> str:
    return dt.date.today().isoformat()


# ── 每个变更只注入一处故障 ────────────────────────────
def l1_break(d: Path) -> None:
    shutil.rmtree(d / "generated")


def l2_break(d: Path) -> None:
    (d / "deliver" / "README.md").unlink()


def l3_break(d: Path) -> None:
    (d / "src" / "bad.py").write_text('open("out/x.md", "w")\n', encoding="utf-8")


def l4_secret(d: Path) -> None:
    """放了 .env 却没把 .env 写进 .gitignore。"""
    (d / ".env").write_text("FRED_API_KEY=假的\n", encoding="utf-8")
    (d / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")


def l5_orphan(d: Path) -> None:
    """往归档里丢个东西却不写来历——三个月后没人知道它是什么，也没人敢删。"""
    a = d / "doc" / "archive"
    a.mkdir(parents=True, exist_ok=True)
    (a / "README.md").write_text("# 归档\n\n这里放着已退场的东西。\n", encoding="utf-8")
    (a / "orphan.json").write_text("{}\n", encoding="utf-8")


def g2_weight(d: Path) -> None:
    p = d / "src" / "metrics.yaml"
    # 夹具市场是 0.8 + 0.2；把最大的一项削到 0.75，和变 0.95
    p.write_text(p.read_text(encoding="utf-8").replace("w: 0.8}", "w: 0.75}"),
                 encoding="utf-8")


def g2_op(d: Path) -> None:
    p = d / "src" / "metrics.yaml"
    p.write_text(
        p.read_text(encoding="utf-8").replace(
            "w: 0.8}",
            "w: 0.8, transform: {op: 不存在的算子}}",
        ),
        encoding="utf-8",
    )


def g2_expect(d: Path) -> None:
    p = d / "src" / "metrics.yaml"
    p.write_text(p.read_text(encoding="utf-8").replace("    expect_coverage: 1.00\n", ""),
                 encoding="utf-8")


def g2_group(d: Path) -> None:
    """流动性项漏写 group：它会静默掉出一栏。"""
    p = d / "src" / "metrics.yaml"
    p.write_text(
        p.read_text(encoding="utf-8").replace("family: 流动性,\n     group: 美元,",
                                              "family: 流动性,"),
        encoding="utf-8")


def g3_stale(d: Path) -> None:
    # 只动「市场维度」那条：估值序列有多行，整体改日期会撞主键 (date, metric)，
    # 那测的就不是新鲜度判据了。
    conn = sqlite3.connect(str(d / "state" / "ymarket.db"))
    conn.execute("UPDATE obs SET date='2026-01-01' WHERE metric IN ('fx_vix','fx_breadth')")
    conn.execute("UPDATE scores SET date='2026-01-01'")
    conn.commit()
    conn.close()


def g3_hidden_fail(d: Path) -> None:
    """当天采集 FAIL 了，交付物里却一个字没提——G3-d 要拦住「重建抹掉诊断」。"""
    today = dt.date.today().isoformat()
    (d / "state" / "raw").mkdir(exist_ok=True)
    (d / "state" / "raw" / f"{today}.json").write_text(
        json.dumps({"status": {"cboe:VIX": "FAIL EMPTY_REPLY 对端空响应"},
                    "series": {}}, ensure_ascii=False),
        encoding="utf-8")


def g3_mx(d: Path) -> None:
    """把已退场的 mx: 源加回配置——G3 要拦住，而不是提示去「补数」。"""
    p = d / "src" / "metrics.yaml"
    p.write_text(p.read_text(encoding="utf-8").rstrip("\n")
                 + '\n  - {key: fx_mx, label: 旧源估值, raw: "mx:WHATEVER"}\n',
                 encoding="utf-8")


def g4_thin(d: Path) -> None:
    conn = sqlite3.connect(str(d / "state" / "ymarket.db"))
    conn.execute("UPDATE scores SET coverage=0.20")
    conn.commit()
    conn.close()


def g5_drift(d: Path) -> None:
    """改维度名：权重和仍是 1（G2 照样绿），但口径变了，必须由人认下。"""
    p = d / "src" / "metrics.yaml"
    p.write_text(
        p.read_text(encoding="utf-8").replace("label: VIX", "label: VIX 改名了"),
        encoding="utf-8",
    )


def g6_rewind(d: Path) -> None:
    p = d / "generated" / "baseline.json"
    b = json.loads(p.read_text(encoding="utf-8"))
    b["max_date"] = "2099-01-01"
    p.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")


def g6_shrink(d: Path) -> None:
    p = d / "generated" / "baseline.json"
    b = json.loads(p.read_text(encoding="utf-8"))
    b["rows"] = {"fx_vix": 5}
    p.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")


def g7_tamper(d: Path) -> None:
    p = d / "deliver" / _today(d) / "report.md"
    p.write_text(p.read_text(encoding="utf-8") + "手改一行\n", encoding="utf-8")


def g7_upstream(d: Path) -> None:
    p = d / "src" / "metrics.yaml"
    p.write_text(p.read_text(encoding="utf-8") + "\n# 上游变了没重跑\n", encoding="utf-8")


def g9_no_section(d: Path) -> None:
    """仪表盘整块没有机会窗——库里明明有估值点。"""
    p = d / "deliver" / _today(d) / "dashboard.html"
    p.write_text("<!DOCTYPE html><html><body>只有恐慌分</body></html>", encoding="utf-8")


def g9_nodata(d: Path) -> None:
    """有数据却渲染成「暂缺」——数据没传到渲染层。"""
    p = d / "deliver" / _today(d) / "dashboard.html"
    p.write_text(
        '<!DOCTYPE html><html><body><section id="opp"><h2>机会窗</h2>'
        '<div class="nodata">估值数据不足，机会窗暂缺</div></section></body></html>',
        encoding="utf-8")


def g9_no_row(d: Path) -> None:
    """区块在，但库里那个市场的行没落上去。"""
    p = d / "deliver" / _today(d) / "dashboard.html"
    p.write_text(
        '<!DOCTYPE html><html><body><section id="opp"><h2>机会窗</h2>'
        '<table><tbody><tr class="opprow" data-market="zz"><td>别的市场</td></tr>'
        '</tbody></table></section></body></html>',
        encoding="utf-8")


def g9_no_report(d: Path) -> None:
    """仪表盘有落点，日报里却没有这一节——两处判据必须同一套。"""
    p = d / "deliver" / _today(d) / "report.md"
    p.write_text("# 夹具日报\n", encoding="utf-8")


def _add_old_issue(d: Path) -> Path:
    """造一个「前一天」的交付物，用一份只有它引用的上游盖章。"""
    today = dt.date.fromisoformat(_today(d))
    old = (today - dt.timedelta(days=1)).isoformat()
    o = d / "deliver" / old
    o.mkdir(parents=True, exist_ok=True)
    (o / "report.md").write_text("# 前一期日报\n", encoding="utf-8")
    (d / "src" / "legacy.yaml").write_text("v: 1\n", encoding="utf-8")
    sys.path.insert(0, str(TOOLS))
    import gen_manifest  # noqa: PLC0415

    gen_manifest.stamp(f"deliver/{old}/report.md", by="夹具生成脚本",
                       inputs=["src/legacy.yaml"], root=d)
    return o


def g7_old_upstream(d: Path) -> None:
    """历史期的上游变了——不该判红，历史不是拿来重跑的。"""
    _add_old_issue(d)
    (d / "src" / "legacy.yaml").write_text("v: 2\n", encoding="utf-8")


def g7_old_tamper(d: Path) -> None:
    """但历史交付物被手改，照样要红。"""
    o = _add_old_issue(d)
    p = o / "report.md"
    p.write_text(p.read_text(encoding="utf-8") + "手改历史\n", encoding="utf-8")


def g10_no_mark(d: Path) -> None:
    """背离存在但没标：读者只看到一个 PE 分位，会把「盈利在顶部」读成「价格很贵」。"""
    p = d / "deliver" / _today(d) / "dashboard.html"
    p.write_text(p.read_text(encoding="utf-8").replace(
        ' data-divergence="hi_e"', ""), encoding="utf-8")


def g10_no_pb(d: Path) -> None:
    """PB 有数据却不出现在交付物里：背离那一列的原料被扔掉了。"""
    p = d / "deliver" / _today(d) / "dashboard.html"
    p.write_text(p.read_text(encoding="utf-8").replace("PE/PB", "估值分位"), encoding="utf-8")
    q = d / "deliver" / _today(d) / "report.md"
    q.write_text(q.read_text(encoding="utf-8").replace("PE / PB", "估值分位"), encoding="utf-8")


def g10_pair(d: Path) -> None:
    """只有 PE 没有 PB：单轴估值，判不出背离。"""
    p = d / "src" / "metrics.yaml"
    p.write_text(p.read_text(encoding="utf-8").replace("    valuation_pb: fx_pb\n", ""),
                 encoding="utf-8")


def g10_src(d: Path) -> None:
    """PE 与 PB 来自不同源：相减出来的是两个口径的差，不是盈利的位置。"""
    p = d / "src" / "metrics.yaml"
    p.write_text(p.read_text(encoding="utf-8").replace('raw: "cboe:FXPB"',
                                                      'raw: "fred:FXPB"'), encoding="utf-8")


def g10_retired(d: Path) -> None:
    """冻结的序列又被指过去：它不再抓取，指向它就是一个永远不动的旧值。"""
    p = d / "src" / "metrics.yaml"
    p.write_text(p.read_text(encoding="utf-8").replace(
        "    valuation_pb: fx_pb", "    valuation_pb: fx_pb\n    earnings: fx_old"),
        encoding="utf-8")


def g11_reuse(d: Path) -> None:
    """reuse 指向一条没被市场引用的序列：等于换个名字塞进别的数据。"""
    p = d / "src" / "sectors.yaml"
    p.write_text(p.read_text(encoding="utf-8").replace(
        "type: 周期, by: PE}", "type: 周期, by: PE, reuse: fx_nope}"), encoding="utf-8")


def g11_no_type(d: Path) -> None:
    """板块漏写 type：背离就没人有义务解释，页面上只是少一列提示。"""
    p = d / "src" / "sectors.yaml"
    p.write_text(p.read_text(encoding="utf-8").replace("type: 周期, ", ""), encoding="utf-8")


def g11_leak(d: Path) -> None:
    """板块键被市场层当估值用：横截面结论灌进单尺度判定。"""
    p = d / "src" / "metrics.yaml"
    p.write_text(p.read_text(encoding="utf-8").replace("valuation: fx_val",
                                                      "valuation: sec_sztest_pe"),
                 encoding="utf-8")


def g11_no_section(d: Path) -> None:
    """仪表盘整块没有板块机会，库里却有序列。"""
    p = d / "deliver" / _today(d) / "dashboard.html"
    p.write_text(
        '<!DOCTYPE html><html><body><section id="opp"><h2>机会窗</h2>'
        '<table><tbody><tr class="opprow" data-market="fx"><td>夹具市场</td></tr>'
        '</tbody></table></section></body></html>', encoding="utf-8")


def g11_no_mark(d: Path) -> None:
    """背离存在但没标：这是这张表唯一的下结论义务，被静默吞掉。"""
    p = d / "deliver" / _today(d) / "dashboard.html"
    p.write_text(p.read_text(encoding="utf-8").replace(
        'data-divergence="low_e"', 'data-divergence=""'), encoding="utf-8")


def g12_missing(d: Path) -> None:
    """价格走到今天，快照却没采到——正是 2026-12-01 的形状。"""
    conn = sqlite3.connect(str(d / "state" / "ymarket.db"))
    conn.execute("DELETE FROM obs WHERE metric='fx_breadth'")
    conn.commit()
    conn.close()


def g12_ack_ghost(d: Path) -> None:
    """登记一个库里其实有的缺口：表过时了，G12-b 必须打回。"""
    today = dt.date.today().isoformat()
    (d / "src" / "gaps.yaml").write_text(
        'gaps:\n  - keys: [fx_breadth]\n    dates: ["%s"]\n'
        '    why: "夹具：这一天其实采到了"\n    by: 夹具\n' % today,
        encoding="utf-8")


def g12_no_why(d: Path) -> None:
    """缺了、也登记了，但说不清来历——G12-b2 必须打回。"""
    conn = sqlite3.connect(str(d / "state" / "ymarket.db"))
    conn.execute("DELETE FROM obs WHERE metric='fx_breadth'")
    conn.commit()
    conn.close()
    today = dt.date.today().isoformat()
    (d / "src" / "gaps.yaml").write_text(
        'gaps:\n  - keys: [fx_breadth]\n    dates: ["%s"]\n'
        '    why: ""\n    by: ""\n' % today,
        encoding="utf-8")


def g12_drift(d: Path) -> None:
    """配置说它不可回溯，采集层却仍给它走缓存——G12-c 必须打回。"""
    (d / "src" / "ymarket" / "sources.py").write_text(
        'EM_SNAPSHOT = {"amount", "limitdown"}\n', encoding="utf-8")


def g8_todo(d: Path) -> None:
    p = d / "doc" / "corrections.md"
    p.write_text(p.read_text(encoding="utf-8").replace(
        "G1（tools/layout_check.py）", "待办"), encoding="utf-8")


CASES: list[dict] = [
    {"name": "G1 裸夹具绿", "tool": ["tools/layout_check.py", "--strict"],
     "mutate": None, "exit": 0, "text": "✓"},
    {"name": "G1 L1 缺生成层", "tool": ["tools/layout_check.py", "--strict"],
     "mutate": l1_break, "exit": 1, "text": "L1"},
    {"name": "G1 L2 缺层契据", "tool": ["tools/layout_check.py", "--strict"],
     "mutate": l2_break, "exit": 1, "text": "L2"},
    {"name": "G1 L3 路径字面量", "tool": ["tools/layout_check.py", "--strict"],
     "mutate": l3_break, "exit": 1, "text": "L3"},

    {"name": "G1 L4 密钥没进 gitignore", "tool": ["tools/layout_check.py", "--strict"],
     "mutate": l4_secret, "exit": 1, "text": "L4"},
    {"name": "G1 L5 归档里有个没交代的条目", "tool": ["tools/layout_check.py", "--strict"],
     "mutate": l5_orphan, "exit": 1, "text": "L5"},

    {"name": "G2 裸夹具绿", "tool": ["tools/config_check.py", "--strict"],
     "mutate": None, "exit": 0, "text": "✓"},
    {"name": "G2 权重和不是 1", "tool": ["tools/config_check.py", "--strict"],
     "mutate": g2_weight, "exit": 1, "text": "G2-a"},
    {"name": "G2 算子不存在", "tool": ["tools/config_check.py", "--strict"],
     "mutate": g2_op, "exit": 1, "text": "G2-c"},
    {"name": "G2 缺覆盖率基线", "tool": ["tools/config_check.py", "--strict"],
     "mutate": g2_expect, "exit": 1, "text": "G2-f"},

    {"name": "G2 流动性漏写分组", "tool": ["tools/config_check.py", "--strict"],
     "mutate": g2_group, "exit": 1, "text": "G2-g"},

    {"name": "G3 裸夹具绿", "tool": ["tools/freshness_check.py", "--strict"],
     "mutate": None, "exit": 0, "text": "✓"},
    {"name": "G3 重建把源失败抹掉了", "tool": ["tools/freshness_check.py", "--strict"],
     "mutate": g3_hidden_fail, "exit": 1, "text": "G3-d"},
    {"name": "G3 数据过期", "tool": ["tools/freshness_check.py", "--strict"],
     "mutate": g3_stale, "exit": 1, "text": "G3"},
    {"name": "G3 把退场源加回配置", "tool": ["tools/freshness_check.py", "--strict"],
     "mutate": g3_mx, "exit": 1, "text": "mx:"},

    {"name": "G4 裸夹具绿", "tool": ["tools/coverage_check.py", "--strict"],
     "mutate": None, "exit": 0, "text": "✓"},
    {"name": "G4 覆盖率塌陷", "tool": ["tools/coverage_check.py", "--strict"],
     "mutate": g4_thin, "exit": 1, "text": "G4"},

    {"name": "G5 裸夹具绿", "tool": ["tools/caliber_lock.py", "--strict"],
     "mutate": None, "exit": 0, "text": "✓"},
    {"name": "G5 口径漂移", "tool": ["tools/caliber_lock.py", "--strict"],
     "mutate": g5_drift, "exit": 1, "text": "G5"},

    {"name": "G6 裸夹具绿", "tool": ["tools/state_check.py", "--strict"],
     "mutate": None, "exit": 0, "text": "✓"},
    {"name": "G6 日期回退", "tool": ["tools/state_check.py", "--strict"],
     "mutate": g6_rewind, "exit": 1, "text": "G6-b"},
    {"name": "G6 掉行", "tool": ["tools/state_check.py", "--strict"],
     "mutate": g6_shrink, "exit": 1, "text": "G6-c"},

    {"name": "G7 裸夹具绿", "tool": ["tools/gen_manifest.py", "--verify", "--strict"],
     "mutate": None, "exit": 0, "text": "✓"},
    {"name": "G7 交付物被手改", "tool": ["tools/gen_manifest.py", "--verify", "--strict"],
     "mutate": g7_tamper, "exit": 1, "text": "G7-b"},
    {"name": "G7 上游变了没重跑", "tool": ["tools/gen_manifest.py", "--verify", "--strict"],
     "mutate": g7_upstream, "exit": 1, "text": "G7-c"},
    {"name": "G7 历史期上游变了不算错", "tool": ["tools/gen_manifest.py", "--verify", "--strict"],
     "mutate": g7_old_upstream, "exit": 0, "text": "✓"},
    {"name": "G7 历史期被手改仍要红", "tool": ["tools/gen_manifest.py", "--verify", "--strict"],
     "mutate": g7_old_tamper, "exit": 1, "text": "G7-b"},

    {"name": "G9 裸夹具绿", "tool": ["tools/opportunity_check.py", "--strict"],
     "mutate": None, "exit": 0, "text": "✓"},
    {"name": "G9 仪表盘缺机会窗", "tool": ["tools/opportunity_check.py", "--strict"],
     "mutate": g9_no_section, "exit": 1, "text": "G9-a"},
    {"name": "G9 有数据却渲染成暂缺", "tool": ["tools/opportunity_check.py", "--strict"],
     "mutate": g9_nodata, "exit": 1, "text": "G9-d"},
    {"name": "G9 有区块但缺该市场的行", "tool": ["tools/opportunity_check.py", "--strict"],
     "mutate": g9_no_row, "exit": 1, "text": "G9-b"},
    {"name": "G9 日报缺机会窗小节", "tool": ["tools/opportunity_check.py", "--strict"],
     "mutate": g9_no_report, "exit": 1, "text": "G9-c"},

    {"name": "G10 裸夹具绿", "tool": ["tools/valuation_check.py", "--strict"],
     "mutate": None, "exit": 0, "text": "✓"},
    {"name": "G10 背离没标出来", "tool": ["tools/valuation_check.py", "--strict"],
     "mutate": g10_no_mark, "exit": 1, "text": "G10-b"},
    {"name": "G10 PB 有数据却没出列", "tool": ["tools/valuation_check.py", "--strict"],
     "mutate": g10_no_pb, "exit": 1, "text": "G10-b2"},
    {"name": "G10 有 PE 没 PB", "tool": ["tools/config_check.py", "--strict"],
     "mutate": g10_pair, "exit": 1, "text": "G10-a"},
    {"name": "G10 PE/PB 不同源", "tool": ["tools/config_check.py", "--strict"],
     "mutate": g10_src, "exit": 1, "text": "G10-a"},
    {"name": "G10 把冻结序列又指回去", "tool": ["tools/config_check.py", "--strict"],
     "mutate": g10_retired, "exit": 1, "text": "G10-c"},

    {"name": "G11 裸夹具绿", "tool": ["tools/sector_check.py", "--strict"],
     "mutate": None, "exit": 0, "text": "✓"},
    {"name": "G11 reuse 指向无人引用的序列", "tool": ["tools/config_check.py", "--strict"],
     "mutate": g11_reuse, "exit": 1, "text": "G11-a"},
    {"name": "G11 板块漏写 type", "tool": ["tools/config_check.py", "--strict"],
     "mutate": g11_no_type, "exit": 1, "text": "G11-a"},
    {"name": "G11 板块键被市场层引用", "tool": ["tools/config_check.py", "--strict"],
     "mutate": g11_leak, "exit": 1, "text": "G11-c"},
    {"name": "G11 仪表盘缺板块节", "tool": ["tools/sector_check.py", "--strict"],
     "mutate": g11_no_section, "exit": 1, "text": "G11-b"},
    {"name": "G11 背离没标出来", "tool": ["tools/sector_check.py", "--strict"],
     "mutate": g11_no_mark, "exit": 1, "text": "G11-d"},

    {"name": "G8 裸夹具绿", "tool": ["tools/corrections_ledger.py"],
     "mutate": None, "exit": 0, "text": "✓"},
    {"name": "G12 裸夹具绿", "tool": ["tools/snapshot_check.py", "--strict"],
     "mutate": None, "exit": 0, "text": "✓"},
    {"name": "G12 快照缺了一个交易日", "tool": ["tools/snapshot_check.py", "--strict"],
     "mutate": g12_missing, "exit": 1, "text": "G12-a"},
    {"name": "G12 登记了其实采到的缺口", "tool": ["tools/snapshot_check.py", "--strict"],
     "mutate": g12_ack_ghost, "exit": 1, "text": "G12-b"},
    {"name": "G12 缺口没写 why/by", "tool": ["tools/snapshot_check.py", "--strict"],
     "mutate": g12_no_why, "exit": 1, "text": "G12-b2"},
    {"name": "G12 配置与采集层不一致", "tool": ["tools/snapshot_check.py", "--strict"],
     "mutate": g12_drift, "exit": 1, "text": "G12-c"},

    {"name": "错误归一化：被 ProxyError 包的断连", "tool": ["tools/error_probe.py", "wrapped"],
     "mutate": None, "exit": 0, "text": "EMPTY_REPLY"},
    {"name": "错误归一化：代理真的拒连", "tool": ["tools/error_probe.py", "refused"],
     "mutate": None, "exit": 0, "text": "PROXY_DOWN"},
    {"name": "G8 账本留待办", "tool": ["tools/corrections_ledger.py"],
     "mutate": g8_todo, "exit": 1, "text": "G8"},
]


def run(cmd: list[str], cwd: Path) -> tuple[int, str]:
    p = subprocess.run([PY, str(REPO / cmd[0]), *cmd[1:]],
                       cwd=cwd, capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main() -> int:
    args = sys.argv[1:]
    if "--list" in args:
        for c in CASES:
            print(f"  {c['name']}")
        return 0
    only = args[args.index("--case") + 1] if "--case" in args else None
    keep = "--keep" in args

    tmp = Path(tempfile.mkdtemp(prefix="selftest-"))
    failures: list[str] = []
    try:
        for i, case in enumerate(CASES):
            if only and only.lower() not in case["name"].lower():
                continue
            work = tmp / f"case{i}"
            work.mkdir()
            make_fixture(work)
            if case["mutate"]:
                case["mutate"](work)
            code, out = run(case["tool"], work)
            ok = code == case["exit"] and case["text"] in out
            print(f"  {'✓' if ok else '✗'} {case['name']}"
                  + ("" if ok else f" —— 期望 exit {case['exit']} 且含「{case['text']}」，"
                                   f"实得 exit {code}"))
            if not ok:
                failures.append(case["name"])
                print("    " + out.strip().replace("\n", "\n    ")[:700])
    finally:
        if keep:
            print(f"夹具保留在 {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        print(f"\n✗ 闸门回归 {len(failures)} 项不通过：{', '.join(failures)}")
        return 1
    print("\n✓ 闸门回归全部通过：每条判据都还在拦，没有一条被悄悄削弱")
    return 0


if __name__ == "__main__":
    sys.exit(main())
