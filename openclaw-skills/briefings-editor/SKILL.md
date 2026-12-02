---
name: briefings-editor
description: 「时光简报」官方插件编排与出刊技能。当用户要求「配置日报内容」「自定义简报卡片胶囊」「开启周报/月报/季报/年报/专题报」「修改简报推送时间」「立即出一期简报」或执行时光简报定时出刊任务时使用。
---

# 时光简报（Briefings）官方插件协议

「时光简报」是 Donut 的官方工作台插件，刊物排期配置保存在 `vault/workbench/briefings/`，**所有往期简报正文与全文检索索引已统一归档在当前用户的 Donut MultiDB（`knowledge` 表）**，支持：
- 默认开启的 **每日简报**，以及随时新增的 **周报 / 月报 / 年报 / 任意自定义专题报**；
- 0 Token 站内数据聚合（MultiDB HQ 待办/报销/保健品总览、今日焦点、随手记账、番茄专注、长期记忆、往期简报递归汇总）+ 外部天气/话题；**出刊一律读取本地 MultiDB，无需再查询 Notion**；
- **可自由配置的卡片速览胶囊（每份刊物严格上限 4 颗）**：支持「站内直出」与「AI 提炼」两种来源，保持主对话卡片克制清爽；
- 出刊后自动归档到工作台档案馆，并按刊物配置在主对话生成轻量折叠卡片 + 右上角 macOS 侧向提醒气泡。

## 一、查看或增改刊物（对话内直接响应用户需求）

使用专属 CLI `tools/briefing_tool.py`（自动通过本机 Portal `/portal-api/agent/briefings/*` 校验并同步底层 OpenClaw Cron，强制 `Asia/Shanghai` 与 `isolated` 会话）：

```bash
# 1) 查看当前所有刊物、板块与胶囊配置
python3 tools/briefing_tool.py list-streams

# 2) 修改全局默认设置（如默认天气城市）
python3 tools/briefing_tool.py set-settings --default-city "上海"

# 3) 新增或局部修改刊物（含自定义速览胶囊，严格最多 4 颗！）
python3 tools/briefing_tool.py upsert-stream \
  --id daily \
  --sections "focus,ledger,pomodoro,weather" \
  --capsules "focus:今日焦点,ledger:昨日消费,pomodoro:番茄专注,ai:上海天气:简短天气与温度如晴11~18°C"

# 4) 开启周报 / 年报 / 任意专题报
python3 tools/briefing_tool.py upsert-stream \
  --id weekly \
  --name "每周复盘" \
  --cadence weekly \
  --time "21:00" \
  --weekday 0 \
  --sections "prev_briefings,focus,ledger,pomodoro" \
  --capsules-json '[{"source":"ledger","label":"本周消费"},{"source":"pomodoro","label":"本周专注"},{"source":"prev_briefings","label":"汇总日报"},{"source":"ai","label":"本周关键词","hint":"2~6字核心主题"}]' \
  --tone editorial \
  --length detailed \
  --enabled true

# 5) 删除刊物（历史归档保留）
python3 tools/briefing_tool.py delete-stream --id ai-news
```

### 板块 ID（`--sections` 逗号分隔）
- `hq_multidb`（HQ 多维数据总览：0 Token 直出 MultiDB 今日待办、逾期硬截止、未闭环报销总额、近期保健品打卡）、`focus`（今日焦点）、`ledger`（随手记账）、`pomodoro`（番茄专注）、`calendar_cron`（日程提醒）、`memory`（记忆沉淀）、`prev_briefings`（往期汇总：周报汇总日报、月报汇总周报、年报汇总月报）、`weather`（天气出行）、`news_topics`（关注话题）、`sources`（外部信源：挂载底层 `arXiv` / `RSS` 真实未读条目，自动去重）。
- **追踪学术论文 / RSS 博客动态**：请联动 `source-watcher` 技能，先用 `tools/source_fetch.py upsert` 建源并试抓验证，再通过 `--sections "sources"` + `--source-ids "id1,id2"`（最多 6 个）挂载到简报；纯信源刊物建议加 `--skip-if-empty true` 实现无新内容 0 Token 静默跳过。

### 卡片速览胶囊规范（严格上限 4 颗）
- 每份刊物最多配置 **4 颗** 胶囊（超出将被接口拒绝），保持卡片一屏清爽；
- 可选来源 `source`：
  - 站内 0 Token 直出：`hq_multidb`、`focus`、`ledger`、`pomodoro`、`prev_briefings`、`sources`（可自定义 `label` 显示名）；
  - AI 提炼：`ai`（可配 `label` 与 `hint` 提炼要求，例如天气温度、AI 热点条数、本周/年度关键词）。

## 二、执行出刊（定时任务或手动触发）

1. 先执行 0 Token 站内数据聚合（返回 `local_markdown`、`metrics` 与需要 AI 补齐的 `ai_metric_slots`）：
```bash
python3 tools/briefing_tool.py collect --stream daily
```
2. 严格依据返回的真实数据撰写干净的中文 Markdown 正文；若有 `ai_metric_slots`，可在正文末尾加一行 `<!-- briefing-metrics: [{"label":"上海天气","value":"晴 11~18°C"}] -->`（发布时会自动解析合并并从正文中剥离），或直接传入 `--metrics-json`：
```bash
python3 tools/briefing_tool.py publish \
  --stream daily \
  --title "11月28日 · 每日简报" \
  --summary "2~3句精华摘要" \
  --content-file /tmp/briefing_daily.md
```
3. **如果是定时任务触发的出刊**：调用 `publish` 成功后请直接输出 `NO_REPLY`，避免定时任务桥接重复发送纯文本。

<!-- USER-RULES-START -->
<!-- 在此区块内补充个人细化规则、习惯口径或偏好；官方技能升级会自动保留本区块，也可将长篇规则写入同目录 LOCAL.md。 -->
<!-- USER-RULES-END -->
