---
name: briefings-editor
description: 「时光简报」官方插件编排与出刊技能。当用户要求「配置日报内容」「开启周报/月报/季报/年报/专题报」「修改简报推送时间」「立即出一期简报」或执行时光简报定时出刊任务时使用。
---

# 时光简报（Briefings）官方插件协议

「时光简报」是 Donut 的官方工作台插件，配置与所有往期 Markdown 档案均隔离保存在当前用户的 `vault/workbench/briefings/` 目录下，支持：
- 默认开启的 **每日简报**，以及随时新增的 **周报 / 月报 / 年报 / 任意自定义专题报**；
- 0 Token 站内数据聚合（今日焦点、随手记账、番茄专注、长期记忆、往期简报递归汇总）+ 外部天气/话题；
- 出刊后自动归档到工作台档案馆，并按刊物配置在主对话生成轻量折叠卡片 + 右上角 macOS 侧向提醒气泡。

## 一、查看或增改刊物（对话内直接响应用户需求）

使用专属工具 `tools/briefing_tool.py`（自动隔离当前用户 `vault/` 并自动同步底层 OpenClaw Cron，强制 `Asia/Shanghai` 与 `isolated` 会话）：

```bash
# 查看当前所有刊物与板块配置
python3 tools/briefing_tool.py list-streams

# 新增或更新刊物（例如开启周报、年报、或修改日报板块与时间）
python3 tools/briefing_tool.py upsert-stream \
  --id weekly \
  --name "每周复盘" \
  --cadence weekly \
  --time "21:00" \
  --weekday 0 \
  --sections "prev_briefings,focus,ledger,pomodoro" \
  --tone editorial \
  --length detailed \
  --enabled true
```

可用板块 ID（`--sections` 逗号分隔）：
- `focus`（今日焦点）、`ledger`（随手记账）、`pomodoro`（番茄专注）、`calendar_cron`（日程提醒）、`memory`（记忆沉淀）、`prev_briefings`（往期汇总：周报汇总日报、月报汇总周报、年报汇总月报）、`weather`（天气出行）、`news_topics`（关注话题）。

## 二、执行出刊（定时任务或手动触发）

1. 先执行 0 Token 站内数据聚合：
```bash
python3 tools/briefing_tool.py collect --stream daily
```
2. 严格依据返回的真实数据撰写干净的中文 Markdown 正文（若启用了 `weather` 或 `news_topics`，再按需联网检索），写入临时 Markdown 文件后发布：
```bash
python3 tools/briefing_tool.py publish \
  --stream daily \
  --title "11月28日 · 每日简报" \
  --summary "2~3句精华摘要" \
  --content-file /tmp/briefing_daily.md
```
3. **如果是定时任务触发的出刊**：调用 `publish` 成功后请直接输出 `NO_REPLY`，避免定时任务桥接重复发送纯文本。
