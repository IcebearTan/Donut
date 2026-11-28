---
name: cron-guard
description: 定时任务安全与省额规范。当用户要求「创建/修改/排查定时任务」「每天定时同步或提醒」时使用，避免主对话上下文膨胀与后台空烧额度。
---

# 定时任务安全与降耗规范（Official Cron Plugin）

创建或修改任何 OpenClaw 定时任务时，必须严格遵守以下 4 条底线：

1. **强制隔离会话（禁止污染主对话）**：
   - 定时任务一律默认使用 `sessionTarget: "isolated"` + `lightContext: true`。
   - **严禁**把定时任务挂载到长期主对话（如 `session:agent:main:portal-main-bear`），否则会把高额历史上下文带入每次定时执行，并持续撑爆主对话。
2. **强制明确时区**：
   - 所有 `cron` 表达式必须显式设置 `tz: "Asia/Shanghai"`，避免 UTC 偏移导致半夜误触发。
3. **禁止高频空烧**：
   - 严禁创建间隔小于 1 小时的常驻 LLM 巡检任务；若确需监控变化，必须先由本地 Python 脚本做零 Token 差量判断，无变化直接退出。
4. **脚本优先，输出极简**：
   - 同步数据（如今日焦点、汇总报表）先由 `tools/*.py` 确定性处理并落盘，模型只做 1 屏以内的精炼总结，不复述原始 JSON。
5. **网页端双通道通知回推（Donut Portal）**：
   - Donut Portal 后端会自动监听定时任务完成事件，并根据内容自动路由：
     - **简短提醒**（如单次提醒事项、短提示）→ **右上角 macOS 风格侧向弹出气泡**；
     - **日报 / 周报 / 长文汇总** → **直接回推到主对话产生助手对话气泡**（仅写入 Portal 展示库，不撑爆 OpenClaw LLM 上下文）并附带侧向轻提示。
   - 如需在脚本或任务执行中显式指定通知通道，可直接调用官方 CLI：
     - 侧向弹出气泡：`python3 tools/portal_notify.py banner --title "提醒标题" --body "简短提醒内容"`
     - 回推主对话长文：`python3 tools/portal_notify.py chat --title "每日早报" --content "完整 Markdown 内容"`
