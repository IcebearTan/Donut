---
name: reimbursement-manager
description: 报销台账官方技能。当用户要「登记报销」「查看待报销流水/总金额」「更新三单核对状态或报单进度」「关联发票附件路径」时使用。以 Donut MultiDB `reimbursements`（经由 Portal API / reimbursement_cli.py）为唯一事实源，自动支持项目/任务关联与 linked_context 闭环感知。
---

# 报销台账操作规范（Official Reimbursement Plugin）

## 0. 核心分流与单一事实源原则
- **两本账严格分开**：可报销的垫付只走报销台账 + `vault/archive/报销/`，**绝不记入个人随手记账本**；回款是退还垫付而非收入，严禁记「报销收入」。
- **单一事实源（零双写）**：
  - 工作台「报销台账」页面、一键打包 ZIP 与 **MultiDB `reimbursements`** 共享同一份 SQLite 记录，**不再维护独立 `ledger.csv`，严禁重复写两遍**。
  - 所有增删改统一调用 `tools/reimbursement_cli.py`（直连 Portal `/portal-api/agent/reimbursements/*`）；跨月复杂统计可用 `python3 tools/multidb_tool.py sql` 只读查询 `v_reimbursements`。
- **实体关联与闭环感知**：
  - 登记报销时若明确归属某项目或对应准备材料/提交待办，直接带上 `--project-id <rec_xxx>` 和 `--task-ids <rec_xxx>` 写入原生 Relation。
  - 每次 `add` / `update` 返回结果自带 `linked_context.linked_open_tasks`（含 `in_focus` 标记）。若报销进度推进已实质完成某条关联任务（如材料已集齐或报单已提交），**顺手确认或直接通过 `multidb_tool.py` / `cockpit_tool.py` 闭环该任务**（后端事件总线会自动同步消除今日焦点，无需手改 `focus.json`）。

## 1. 统一字段枚举
- 三单核对（`--invoice` / `--order` / `--payment`）：`有` | `无` | `金额不符` | `待开`
- 材料状态（`--material`）：`齐全` | `缺材料` | `待补` | `核对中`
- 统一报单状态（`--status`）：`未整理` | `已整理-未报销` | `已报销-未结款` | `被打回` | `已完成` | `取消报销`

## 2. 常用命令

```bash
# 查看报销台账与汇总金额（支持 --month YYYY-MM 和 --status 过滤）
/home/donut/.openclaw/tools-venv/bin/python tools/reimbursement_cli.py list
/home/donut/.openclaw/tools-venv/bin/python tools/reimbursement_cli.py list --month 2026-12 --status 未整理

# 新增一条报销流水（可顺手关联项目与准备材料任务）
/home/donut/.openclaw/tools-venv/bin/python tools/reimbursement_cli.py add \
  --date 2026-12-01 --title "出差深圳-广州高铁票" --platform "12306" --amount 59.50 \
  --invoice 待开 --order 有 --payment 有 --material 待补 --status 未整理 \
  --attachment "报销/2026-12/12306-59.5" \
  --project-id rec_proj_xxx --task-ids rec_task_xxx

# 按 record_id 更新报单进度与三单状态（返回值附带 linked_context）
/home/donut/.openclaw/tools-venv/bin/python tools/reimbursement_cli.py update \
  --id rec_xxx --invoice 有 --material 齐全 --status 已报销-未结款

# 软删除错误记录
/home/donut/.openclaw/tools-venv/bin/python tools/reimbursement_cli.py delete --id rec_xxx

# 极速只读 SQL 汇总各状态金额
python3 tools/multidb_tool.py sql "SELECT status, COUNT(*) AS n, ROUND(SUM(amount),2) AS total FROM v_reimbursements GROUP BY status"
```

## 3. 归档约定
- 用户在对话上传的发票/订单/支付截图位于 `vault/inbox/`，整理时归档至 `vault/archive/报销/YYYY-MM/`，并把相对路径写入 `--attachment`，工作台「报销台账」即可预览并动态生成汇总 CSV + 凭证 ZIP。

<!-- USER-RULES-START -->
<!-- 在此区块内补充个人细化规则、习惯口径或偏好；官方技能升级会自动保留本区块，也可将长篇规则写入同目录 LOCAL.md。 -->
<!-- USER-RULES-END -->
