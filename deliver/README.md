# deliver/ —— 交付层

**谁写**：`src/daily.py`。**人是读者，不是作者。**

**这里的结构**：

```
deliver/<YYYY-MM-DD>/report.md       Markdown 日报
deliver/<YYYY-MM-DD>/dashboard.html  自包含 HTML 仪表盘（离线可开）
deliver/<YYYY-MM-DD>/digest.txt      推到聊天的那段摘要（定时任务直接 cat 它）
deliver/latest -> <YYYY-MM-DD>       最新一期软链
deliver/.manifest.json               交付物指纹
```

**手改了会怎样**：`G7-b` 立刻红——指纹对不上。改了不会让日报变好，只会让下次
`make build` 把它覆盖回去，而你改动的那一版没人知道存在过。

**要改内容**：改 `src/ymarket/report.py`（文案/结构）或 `src/ymarket/dashboard.py`
（样式），然后 `make rebuild`。

**重建**：`make rebuild`（不联网，秒级）或 `make build`（重新采集）。

**这里禁止的**：手工 `cp` 文件进来、手工删掉某一期。要下架某一期，就把那期的
`report.md` 和 `dashboard.html` 一起从指纹里去掉并说明原因——不要偷偷删。
