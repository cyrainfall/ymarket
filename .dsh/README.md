# 妙想 Skills（mx-*）本机安装记录

安装日期：2026-11-29 · 安装位置：`.dsh/skills/`（项目级技能，仅本项目可见）

DSH 的技能发现路径见 `dsh-skill-filesystem`：项目 `.dsh/skills` > 自定义 > 用户 `~/.dsh/skills`
> 用户 `~/.agents/skills`。因此这里装的 5 个技能**只在本仓库生效**，不影响其它项目。

## 来源

安装按官方文档 <https://marketing.dfcfw.com/res/download/A620260514CRUATV.md> 执行，
压缩包来自东方财富妙想（解压后保持 `mx-xxx/SKILL.md` + `mx-xxx/mx_xxx.py` 结构）：

| 技能 | 用途 | 版本 | 包 |
|---|---|---|---|
| `mx-data` | 行情/财务/关联关系数据查询（出 Excel 多 sheet） | 1.0.5 | A620260331IHX67H |
| `mx-search` | 金融资讯、公告、研报检索 | 1.0.5 | A620260331K5WDTK |
| `mx-xuangu` | 自然语言条件选股（出 CSV） | 1.0.4 | A620260331NXBVEY |
| `mx-zixuan` | 自选股查询/增删 | 1.0.0 | A6202603314TMGR1 |
| `mx-moni` | 模拟组合（资金/持仓/委托/买卖/撤单） | 1.0.4 | A620260514F818FC |

## 相对官方包的本机适配（4 处，重装时要重打）

官方包按 OpenClaw + Linux 写死，直接原样解压在本机会坏，所以做了最小改动：

1. **输出目录**：`/root/.openclaw/workspace/mx_data/output` → `~/mx-skills/output`
   （脚本里用 `Path.home()` / `os.path.expanduser`，macOS 上 `/root` 不可写）。SKILL.md 文案同步。
2. **解释器**：示例命令 `python xxx.py` → `python3 xxx.py`（本机没有 `python`）。
3. **mx-moni 缺 frontmatter**：该包 SKILL.md 只有正文，DSH 要求 frontmatter 含 `name`/`description`
   才会注册，已补齐（版本、homepage、credentials 一并补上）。
4. **`MX_APIKEY` 兜底**：DSH 从 `~/.dsh/.env` 注入该变量，但注入只发生在 `dsh web` 启动时；
   脚本里加了一段兜底——环境变量缺失时读 `~/.dsh/.env` 的 `MX_APIKEY=` 行，已有环境变量优先。

依赖：`/usr/bin/python3`（3.9.6）已装 `pandas 2.3.3` + `openpyxl 3.1.5`，`requests` 系统自带。

## API Key 永久配置（三处，值一致）

- `~/.dsh/.env` —— DSH 用户级 env 层，**启动时注入 `process.env`**，改完要重启 `dsh web`。
- `~/.zprofile` —— 登录 shell（`launchctl submit ... /bin/zsh -lc` 走的就是登录 shell）。
- `~/.zshrc` —— 交互式终端（原先就有）。

## 验证

```bash
cd .dsh/skills/mx-data && python3 ./mx_data.py "沪深300指数最新点位 涨跌幅"
```

2026-11-29 实测：**5 个技能全部可用**，产物落在 `~/mx-skills/output/`。

- `mx-data` / `mx-search` / `mx-xuangu`：装完即通。
- `mx-zixuan`：需先在东方财富 APP → 搜「妙想 skills」→ 登录通行证，刷新该 key 的自选股认证；
  未刷新时返回 `code=119`「认证已过期」。刷新后 `query` 正常列出 3 只自选股。
- `mx-moni`：需先在 <https://dl.dfcfs.com/m/itc4> 创建模拟账户并绑定模拟组合；
  未绑定时返回 `code=404`「请先绑定账户~」。绑定后 `我的资金` / `我的持仓` / `我的委托` 均正常。

这两个是**账号侧前提**（换机器、换 key 都要重做一次），不是安装问题；接口没有创建/绑定的脚本入口。