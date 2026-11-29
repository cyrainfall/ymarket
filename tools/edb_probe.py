#!/usr/bin/env python3
"""edb_probe.py — 探东财宏观 EDB 直连接口能拿到哪些序列。

为什么值得单独探：mx-ds-mcp 的宏观数据要消耗积分，而且只回最近 10 个点；
东财 EDB 是**无 key、无额度、一次 226 个月**的直连接口。同样的 M2 同比，
从 10 个点变成 226 个点，分位才有意义。

用法：
    python3 tools/edb_probe.py                 # 列出试探结果
    python3 tools/edb_probe.py --dump 序列名   # 打印某序列的解析结果
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import requests

URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"

# 已验证可用的报表名 -> (中文名, 同比字段, 水平字段)
KNOWN = {
    "RPT_ECONOMY_CURRENCY_SUPPLY": ("货币供应量", "BASIC_CURRENCY_SAME", "BASIC_CURRENCY"),
    "RPT_ECONOMY_PMI": ("制造业PMI", None, "MAKE_INDEX"),
    "RPT_ECONOMY_CPI": ("CPI", "NATIONAL_SAME", "NATIONAL_BASE"),
}

CANDIDATES = [
    "RPT_ECONOMY_CURRENCY_SUPPLY",
    "RPT_ECONOMY_PMI",
    "RPT_ECONOMY_CPI",
    "RPT_ECONOMY_PPI",
    "RPT_ECONOMY_GDP",
    "RPT_ECONOMY_TOTAL_SOCIAL_FINANCING",
    "RPT_ECONOMY_SOCIAL_FINANCING",
    "RPT_ECONOMY_LOAN",
    "RPT_ECONOMY_FOREX",
]


def fetch(report: str, page_size: int = 500) -> dict:
    r = requests.get(
        URL,
        params={
            "reportName": report,
            "columns": "ALL",
            "pageSize": page_size,
            "pageNumber": 1,
            "sortColumns": "REPORT_DATE",
            "sortTypes": "-1",
        },
        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://data.eastmoney.com/"},
        timeout=25,
    )
    r.raise_for_status()
    return r.json()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", default=None)
    args = ap.parse_args()

    for report in CANDIDATES:
        try:
            obj = fetch(report, page_size=1)
        except Exception as e:  # noqa: BLE001
            print(f"✗ {report:42} 请求失败 {e}")
            continue
        res = obj.get("result")
        if not res:
            print(f"· {report:42} 不存在")
            continue
        fields = [k for k in (res["data"][0] if res.get("data") else {}) if not k.endswith("_SEQ")]
        print(f"✓ {report:42} count={res.get('count')}  字段示例 {fields[:6]}")

    if args.dump:
        obj = fetch(args.dump)
        res = obj.get("result") or {}
        rows = res.get("data") or []
        print(f"\n{args.dump}: {len(rows)} 行")
        for row in rows[:5]:
            print({k: v for k, v in row.items() if v is not None})
    return 0


if __name__ == "__main__":
    sys.exit(main())