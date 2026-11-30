---
name: multidb-manager
description: Donut 原生多维表格仓库（MultiDB）副驾驶工具。用于零额度读写本地多维表格、管理项目/任务/保健品/SOP与自定义数据库、跑声明式视图筛选或本地只读 SQL 统计、批量预演提交及历史修订回滚。
---

# Donut 原生多维表格仓库（MultiDB）协议

Donut MultiDB 是运行在本地隔离 SQLite 的 Notion 级多维表格仓库（默认操作当前用户私人库 `--scope private`，双人共同表传 `--scope couple`），**零查询额度限制、毫秒级读写**，支持 21 种属性类型、双向关联、Rollup、Formula 2.0、数据库自动化与 30 版本一键回滚。

## 常用 CLI 命令（`tools/multidb_tool.py`）

```bash
# 1) 极省 Token 读取全库表结构、枚举口径与视图列表
python3 tools/multidb_tool.py digest

# 2) 初始化标准 HQ 四大库（projects / tasks / supplements / knowledge，幂等）
python3 tools/multidb_tool.py init-hq

# 3) 按预置视图查询（如 today_must / today_plan / hard_overdue / inbox / waiting_parked / project_tasks）
python3 tools/multidb_tool.py query-view --view today_must --ds tasks
python3 tools/multidb_tool.py query-view --view project_tasks --ds tasks --context-id rec_xxx

# 4) 零额度本地只读 SQL 聚合分析（自动生成可读视图 v_<slug>，如 v_projects / v_tasks）
python3 tools/multidb_tool.py sql "SELECT domain, COUNT(*) AS n FROM v_projects GROUP BY domain"

# 5) 新建或更新记录（支持直接用中文列名或 key，strict_options 严格锁自动拦截非法枚举）
python3 tools/multidb_tool.py create-record --ds tasks --title "实测前端拖尾" --props-json '{"status":"进行中","do_date":{"start":"2026-11-28","end":"2026-12-02"}}'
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
