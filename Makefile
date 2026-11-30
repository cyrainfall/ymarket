# ymarket — 闸门骨架
#
# 位置先于内容：readonly / chain / verify / selftest 这些「挂载点」先立好，
# 哪怕暂时只有一条规则。以后每条新规则都知道自己该挂哪。别删空位。
#
# 分层理由：
#   readonly = 秒级、不联网、不读累积状态 → 改东西时反复跑
#   chain    = 要读库/交付物，判跨文件不变量 → 生成与推送前跑
#   selftest = 闸门自己的红绿回归（被削弱的闸门不会自己报警）

SHELL := /bin/bash
.PHONY: help readonly chain verify selftest check-ledger verify-all build rebuild \
        caliber-approve caliber-diff backup ingest-valuation

help:
	@echo "make readonly        静态闸门：布局 / 口径配置 / 口径锁（秒级）"
	@echo "make chain           链路闸门：新鲜度 / 覆盖率 / 状态单调 / 交付物指纹 / 机会窗与板块落点"
	@echo "make verify          readonly + chain（推送前必须过）"
	@echo "make selftest        闸门回归（闸门自己也要被测）"
	@echo "make check-ledger    纠正账本自检（记了就得说清楚）"
	@echo "make verify-all      以上全部，末尾刷新状态基线"
	@echo ""
	@echo "make build           重新采集 + 生成交付物（联网，1-2 分钟）"
	@echo "make rebuild         不联网重渲染交付物（改 CSS/文案后用，秒级）"
	@echo "make caliber-diff    看这次口径改了什么"
	@echo "make caliber-approve 人确认口径变更（agent 不许代跑）"
	@echo ""
	@echo "make ingest-valuation 灌入 MCP 取回的估值数据（agent 会话里配合 mx-ds-mcp 用）"
	@echo "make backup          备份累积状态库到仓库外（默认 ~/Backups/ymarket）"

## ── 闸门（挂载点） ─────────────────────────────────────
readonly:
	@python3 tools/layout_check.py --strict
	@python3 tools/config_check.py --strict
	@python3 tools/caliber_lock.py --strict

chain:
	@python3 tools/freshness_check.py --strict
	@python3 tools/coverage_check.py --strict
	@python3 tools/state_check.py --strict
	@python3 tools/gen_manifest.py --verify --strict
	@python3 tools/opportunity_check.py --strict
	@python3 tools/sector_check.py --strict
	@python3 tools/valuation_check.py --strict

check-ledger:
	@python3 tools/corrections_ledger.py

## ── 回归 ───────────────────────────────────────────────
selftest:
	@python3 tools/selftest.py

verify: readonly chain
	@echo "✓ 全部闸门通过"

verify-all: verify selftest check-ledger
	@python3 tools/state_check.py --update
	@echo "✓ 闸门 + 回归 + 账本全绿，状态基线已刷新"

## ── 重建链（顺序交给 make 依赖，不靠「记得」） ──────────
build:
	@python3 src/daily.py
	@python3 tools/gen_manifest.py --verify --strict

rebuild:
	@python3 src/daily.py --no-fetch
	@python3 tools/gen_manifest.py --verify --strict

## ── 需要人拍板的一步（lock 入 git，改稿即作废） ─────────
caliber-diff:
	@python3 tools/caliber_lock.py --diff

caliber-approve:
	@python3 tools/caliber_lock.py --approve

## ── MCP 数据入口（脚本抓不到，只能由 agent 取后灌进来）──────────
ingest-valuation:
	@python3 tools/ingest_valuation.py $(ARGS)

## ── 仓库备份不到的那部分（state/ymarket.db）─────────────────
backup:
	@python3 tools/backup_state.py
