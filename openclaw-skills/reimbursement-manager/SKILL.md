---
name: reimbursement-manager
description: 报销台账官方技能。当用户要「登记报销」「查看待报销流水/总金额」「更新三单核对状态或报单进度」「关联发票附件路径」时使用。以 Donut 本地报销台账（reimbursement_cli + MultiDB reimbursements）为唯一事实源，不再双写 Notion。
---

# 报销台账操作规范（Official Reimbursement Plugin）

## 0. 核心分流与单一事实源原则
- **两本账严格分开**：可报销的垫付只走报销台账 + `vault/archive/报销/`，**绝不记入个人随手记账本**；回款是退还垫付而非收入，严禁记「报销收入」。
- **彻底停用 Notion 报销台账**：所有报销登记、状态推进与统计均在 Donut 本地闭环完成，不再默认查/写 Notion。
- **本地工具配合**：
  1. 工作台「报销台账」页面、三单核对与一键打包 ZIP 统一通过 `tools/reimbursement_cli.py` 写入 `vault/archive/报销/ledger.csv`（自动保证 UTF-8-BOM、原子写入与 11 列规范，**禁止手写覆写 CSV**）；
  2. 全量历史台账（含按消费月份/归档月份 Formula 汇总与未闭环视图 `reimb_active`）同步保存在 **MultiDB `reimbursements`**，新增或闭环报销时一并调用 `tools/multidb_tool.py` 保持结构化台账同步，查总金额/历史明细优先用 `multidb_tool.py sql` 极省 Token。

## 1. 标准字段枚举
- 三单核对（`--invoice` / `--order` / `--payment`）：`有` | `无` | `金额不符` | `待开`
- 材料状态（`--material`）：`齐全` | `缺材料` | `待补` | `核对中`
- 工作台报单状态（`--status`）：`待整理` | `已整理-未报销` | `已报销-未结款` | `已结款` | `取消报销`
- MultiDB `reimbursements` 状态：`未整理` | `已整理-未报销` | `已报销-未结款` | `已完成` | `取消报销` | `已核销`

## 2. 常用命令

```bash
# 查看工作台报销台账与汇总金额（支持 --month YYYY-MM 和 --status 过滤）
/home/donut/.openclaw/tools-venv/bin/python tools/reimbursement_cli.py list
/home/donut/.openclaw/tools-venv/bin/python tools/reimbursement_cli.py list --month 2026-12 --status 待整理

# 新增一条报销流水（附件路径填相对 vault/archive/ 的路径，如 报销/2026-12/12306-59.5）
/home/donut/.openclaw/tools-venv/bin/python tools/reimbursement_cli.py add \
  --date 2026-12-01 --title "出差深圳-广州高铁票" --platform "12306" --amount 59.50 \
  --invoice 待开 --order 有 --payment 有 --material 待补 --status 待整理 \
  --attachment "报销/2026-12/12306-59.5"

# 同步写入 MultiDB 全量报销台账，或用只读 SQL 极速统计未回款总额
python3 tools/multidb_tool.py create-record --ds reimbursements --title "出差深圳-广州高铁票" \
  --props-json '{"amount":59.5,"source":"12306","spend_date":{"start":"2026-12-01"},"status":"未整理","note":"电子发票待开"}'
python3 tools/multidb_tool.py query-view --view reimb_active --ds reimbursements
python3 tools/multidb_tool.py sql "SELECT status, COUNT(*) AS n, ROUND(SUM(amount),2) AS total FROM v_reimbursements GROUP BY status"

# 更新工作台已有行（先 list 获取 row_index）
/home/donut/.openclaw/tools-venv/bin/python tools/reimbursement_cli.py update \
  --row 3 --invoice 有 --material 齐全 --status 已报销-未结款

# 删除错误行
/home/donut/.openclaw/tools-venv/bin/python tools/reimbursement_cli.py delete --row 3
```

## 3. 归档约定
- 用户在对话上传的发票/订单/支付截图位于 `vault/inbox/`，整理时请归档至 `vault/archive/报销/YYYY-MM/`，并把相对路径写入 `--attachment`（及 MultiDB `local_path`），这样工作台「报销台账」即可一键预览和打包 ZIP。

<!-- USER-RULES-START -->
<!-- 在此区块内补充个人细化规则、习惯口径或偏好；官方技能升级会自动保留本区块，也可将长篇规则写入同目录 LOCAL.md。 -->
<!-- USER-RULES-END -->
