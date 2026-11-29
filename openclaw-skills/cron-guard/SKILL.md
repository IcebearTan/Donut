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
5. **网页端双通道统一回推（Donut Portal）**：
   - 所有非系统定时任务执行完成后，Donut Portal 会**统一双通道送达**：同时**写入主对话产生助手对话气泡**（仅写入 Portal 展示库，不撑爆 OpenClaw LLM 上下文），并在右上角弹出 **macOS 风格侧向提醒气泡**（离线不丢，重新进入或刷新网页时自动弹出）。
   - 如需在脚本或任务执行中主动单独调用网页端通知接口，也可使用官方 CLI：
     - 侧向弹出气泡：`python3 tools/portal_notify.py banner --title "提醒标题" --body "简短提醒内容"`
     - 回推主对话气泡：`python3 tools/portal_notify.py chat --title "每日早报" --content "完整 Markdown 内容"`

<!-- USER-RULES-START -->
<!-- 在此区块内补充个人细化规则、习惯口径或偏好；官方技能升级会自动保留本区块，也可将长篇规则写入同目录 LOCAL.md。 -->
<!-- USER-RULES-END -->
