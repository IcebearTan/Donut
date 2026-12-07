---
name: multidb-manager
description: Donut 原生多维表格仓库（MultiDB）核心副驾驶协议。作为用户日常唯一的本地主数据库（Single Source of Truth），负责零额度读写项目、任务、报销台账、保健品、SOP/知识库及自定义多维表，支持声明式视图、只读 SQL 统计、批量预演事务与版本回滚。
---

# Donut 原生多维表格仓库（MultiDB）总控协议

Donut MultiDB 是运行在本地隔离 SQLite 的 Notion 级多维表格仓库（默认操作当前用户私人库 `--scope private`，双人共同表传 `--scope couple`），**零查询额度限制、毫秒级读写**，支持 21 种属性、双向关联、Rollup、Formula 2.0、内置自动化、全文检索（FTS5）与 30 版本一键回滚。

## 一、单一事实源与省 Token 铁律

1. **MultiDB 是唯一日常主库，默认停止查/写 Notion**：
   - 日常项目、待办、报销、保健品、SOP 笔记、日报周报一律只读写 Donut 本地工具；
   - **禁止再默认调用 Notion MCP 查询或双写同步**（Notion 仅保留为只读历史归档，除非用户显式点名「去 Notion 查…」才调用）。
2. **工具路由分工（绝不重复写两遍）**：
   - **项目与任务（看板/阶段/硬截止/完工打卡）**：优先用 `tools/cockpit_tool.py`（底层已直连 MultiDB `projects` & `tasks`，同一份库即时同步网页「项目驾驶舱」）；需要跨表统计、批量处理或按视图筛选时，直接用 `tools/multidb_tool.py`。
   - **保健品打卡 (`supplements`)、SOP/笔记 (`knowledge`)、自定义表**：直接用 `tools/multidb_tool.py`。
   - **时光简报**：用 `tools/briefing_tool.py`（底层已直连 MultiDB `knowledge`，并支持 `hq_multidb` 0 Token 汇总）。
   - **报销台账**：优先走 `tools/reimbursement_cli.py`（底层已统一以 MultiDB `reimbursements` 为单一事实源，自动挂载发票原件、推进三单核对态并返回关联待办任务 `linked_context`，**严禁再维护独立 `ledger.csv` 或写两遍**）。
   - **个人日常收支**：走 `tools/ledger_entry.py`（独立流水库；报销垫付不进个人账，回款不算收入）。
3. **极省 Token 查询顺序**：
   - 不确定列名/枚举/视图时，先跑一次 `digest`；
   - 查筛选优先用预置视图 `query-view`，查汇总/计数/金额/日期范围优先用只读 `sql`（自动提供可读视图 `v_projects` / `v_tasks` / `v_reimbursements` / `v_supplements` / `v_knowledge`），**避免把整表几十上百条 JSON 全拉进上下文**。

## 二、标准 HQ 五大表与高频视图

- `projects`（项目与领域）：关联任务与知识库，与「项目驾驶舱」共用同一数据；`domain` 严格锁定为六大互斥主战场（`科研` / `学业` / `造物` / `辅导员` / `恋爱` / `生活`），`status` 锁定为四档生命周期（`推进中` / `持续领域` / `暂缓` / `已结项`），禁止自造新分类。
- `tasks`（任务与随手记）：预置视图 `today_must` / `today_plan` / `hard_overdue` / `inbox` / `waiting_parked` / `project_tasks` / `archived_done`。
- `reimbursements`（报销台账）：预置视图 `reimb_active`（未闭环）/ `reimb_board` / `reimb_closed` / `reimb_by_spend_month` / `reimb_missing_closed_date`；内置 Formula `spend_month`、`archive_month`。
- `supplements`（保健品记录）：日期字段 `log_date` + 5 项布尔打卡（`ps_dha_1` / `ps_dha_2` / `vit_b` / `liver_care` / `vit_c`），只记吃过，不追求吃满。
- `knowledge`（SOP 与知识库）：存放工作 SOP、项目笔记、周归档以及「时光简报」全部往期正文。

## 三、常用 CLI 命令（`tools/multidb_tool.py`）

```bash
# 1) 极省 Token 读取全库表结构、枚举口径与预置视图
python3 tools/multidb_tool.py digest

# 2) 初始化/校验标准 HQ 五大库（幂等）
python3 tools/multidb_tool.py init-hq

# 3) 按预置视图查询（任务 / 未闭环报销）
python3 tools/multidb_tool.py query-view --view today_must --ds tasks
python3 tools/multidb_tool.py query-view --view reimb_active --ds reimbursements
python3 tools/multidb_tool.py query-view --view project_tasks --ds tasks --context-id rec_xxx

# 4) 零额度本地只读 SQL 聚合分析（自动暴露 v_<slug> 视图）
python3 tools/multidb_tool.py sql "SELECT status, COUNT(*) AS n, ROUND(SUM(amount),2) AS total FROM v_reimbursements GROUP BY status"
python3 tools/multidb_tool.py sql "SELECT title, status, deadline, progress_note FROM v_tasks WHERE status != '已完成' AND archived = 0 ORDER BY deadline ASC LIMIT 20"

# 5) 新建或更新记录（支持中文列名或英文 key，严格锁自动拦截非法枚举）
python3 tools/multidb_tool.py create-record --ds supplements --title "2026-12-02" --props-json '{"log_date":{"start":"2026-12-02"},"ps_dha_1":true,"vit_b":true}'
python3 tools/multidb_tool.py create-record --ds reimbursements --title "出差高铁票" --props-json '{"amount":59.5,"source":"12306","spend_date":{"start":"2026-12-01"},"status":"未整理"}'
python3 tools/multidb_tool.py update-record --id rec_xxx --props-json '{"status":"已完成"}'

# 6) 批量原子事务（先 --dry-run 预演，确认无误再落盘）
python3 tools/multidb_tool.py batch --file /tmp/ops.json --dry-run
python3 tools/multidb_tool.py batch --file /tmp/ops.json

# 7) 一键回滚单条记录历史版本 & 导出无锁定 Markdown/CSV/JSON 快照
python3 tools/multidb_tool.py restore --id rec_xxx --revision 2
python3 tools/multidb_tool.py export
```

<!-- USER-RULES-START -->
<!-- 在此区块内补充个人多维表格习惯与口径；官方升级会自动保留本区块。 -->
<!-- USER-RULES-END -->
