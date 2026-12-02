---
name: project-cockpit
description: 「项目驾驶舱」官方插件副驾驶协议。当用户提到分项目追踪进度、更新某项目现状/卡点/决策、设定外部硬截止、确认完成某项任务、睡前停放事项、或查看全项目状态与今日已解决条目时使用。
---

# 项目驾驶舱（Project Cockpit）官方插件协议

「项目驾驶舱」是 Donut 的官方内置插件，界面为纯只读高信噪比驾驶舱（无手工表单），**所有项目、阶段、任务、硬截止与思路快照均由你作为副驾驶通过 `tools/cockpit_tool.py` 维护**。底层数据已统一存入当前用户的 **Donut MultiDB（`projects` & `tasks` 表）**，与 `tools/multidb_tool.py` 共享同一份单一事实源（改一次两边即时同步，无需双写）。

## 一、核心原则与永久分类层级（严禁跑偏）

1. **六大互斥主战场（`--domain` 硬锁，严禁自造新分类或使用「项目」「杂项」等含糊词）**：
   - `科研`：课题组实验、大创、课题组相关创赛（如柔性超声、大创结题、赢在中大、课题组事务）
   - `学业`：课程作业、实验报告、毕业设计
   - `造物`：软件/网页/硬件/游戏等独立工程与产品开发（如训练营平台、Iland、Will、Donut）
   - `辅导员`：兼职辅导员班务、竞赛组织、月度考核、迎新参观（常驻抽屉为 `兼职辅导员事务`；阶段性活动如职规赛、迎新参观可单独开专项并办完结项）
   - `恋爱`：两人生活、纪念与约定（不含 Iland 游戏开发，Iland 归 `造物`）
   - `生活`：个人技能、驾照、报销杂事与日常事务（原「杂项」已统一更名为 `日常事务`）
2. **生命周期分层（`--status` 硬锁）**：
   - `推进中`：有明确交付或冲刺目标的战役项目；
   - `持续领域`：没有终点的长期抽屉（如 `课题组事务`、`兼职辅导员事务`、`恋爱生活`、`日常事务`）；
   - `暂缓`：主动搁置的项目；
   - `已结项`：打完收工的项目（调用 `upsert-project --status 已结项` 后会自动退居驾驶舱底部折叠档案，保留全部战绩而不干扰主屏）。
3. **进展 ≠ 完成**：仅当用户明确确认某事项完成时，才调用 `complete-task`（系统自动记 UTC+8 `completed_at` 并写入「今日已解决」）。
4. **硬截止与个人计划隔离**：只有外部明确要求的死线才设为 `已确认硬截止`；不编造虚假百分比进度条。
5. **停放不删不伪装完成**：用户说某事先放下时，调用 `park-task --parked true`，保留原状态与进展。
6. **现状快照与历史解耦**：`facts`（已确认）/ `blockers`（卡点）/ `decisions`（决策）永远只存当下有效结论；旧节点用 `--append-history` 记入折叠历史，不再把正文写成冗长流水账。

## 二、常用 CLI 命令（`tools/cockpit_tool.py`）

```bash
# 1) 读取全盘概览（今日已解决 + 活跃项目 + 待办 + 最近截止）
python3 tools/cockpit_tool.py overview

# 2) 读取单个项目完整上下文（分组任务 + 思路快照 + 阶段航迹）
python3 tools/cockpit_tool.py project --id ultrasound

# 3) 新建或更新项目元数据（domain 六选一，status: 推进中|持续领域|暂缓|已结项；打完收工直接 --status 已结项）
python3 tools/cockpit_tool.py upsert-project \
  --id ultrasound \
  --name "可穿戴柔性超声" \
  --domain "科研" \
  --status "推进中" \
  --north-star "定位收发链路衰减根因，推进含 ADC 新板联调" \
  --next-date "12-01" \
  --next-label "实测前端拖尾对探头激励的影响" \
  --phases-json '[{"name":"供电与增益","state":"done"},{"name":"信号排查","state":"active"},{"name":"新板联调","state":"next"}]'

# 4) 新建或更新项目内事项（status: 待办|进行中|等待中|已完成；deadline-nature: 已确认硬截止|个人计划|待确认）
python3 tools/cockpit_tool.py upsert-task \
  --project ultrasound \
  --id u1 \
  --group "信号链路排查" \
  --title "测试接收前端拖尾对探头激励的影响" \
  --status "进行中" \
  --note "实测拖尾是否影响探头激励波形"

# 5) 确认完成事项（自动按 UTC+8 记完成日并落入「今日已解决」，可顺手推进下一节点）
python3 tools/cockpit_tool.py complete-task \
  --project ultrasound \
  --task u1 \
  --note "实测确认拖尾不影响探头激励" \
  --next-date "12-03" \
  --next-label "排查 MD0101 与 C701 的 MHz 衰减"

# 6) 睡前安心停放 / 恢复事项
python3 tools/cockpit_tool.py park-task --project ultrasound --task u4 --parked true --note "明天有空再开票"

# 7) 刷新项目现状思路板与阶段（facts / blockers / decisions 覆盖为最新结论）
python3 tools/cockpit_tool.py update-snapshot \
  --project ultrasound \
  --facts-json '["电池供电底噪下降","前端拖尾不影响探头激励"]' \
  --blockers-json '["MD0101 与 C701 两级小信号衰减"]' \
  --decisions-json '["新板加 ADC、0Ω 隔离电阻与 BNC 转接头"]' \
  --append-history "确认前端拖尾不影响探头激励"

# 8) 整库批量同步（如批量重构/导入项目快照，支持文件或 --file - 读 stdin）
python3 tools/cockpit_tool.py sync-json --file /tmp/cockpit_projects.json
```

## 三、`sync-json` 完整 JSON Schema（直接按此结构生成，无需翻找 Portal 源码）

`--file` 可传 `{"projects": [...]}` 或直接传项目数组 `[...]`。所有缺失字段由后端自动补齐规范化：

```json
{
  "projects": [
    {
      "id": "ultrasound",
      "name": "可穿戴柔性超声",
      "domain": "科研",
      "north_star": "定位收发链路衰减根因，推进含 ADC 新板联调",
      "ddl": {"label": "中期检查", "date": "2026-12-15"},
      "next_node": {"date": "12-01", "label": "实测前端拖尾对探头激励的影响"},
      "phases": [
        {"name": "供电与增益", "state": "done"},
        {"name": "信号排查", "state": "active"},
        {"name": "新板联调", "state": "next"}
      ],
      "tasks": [
        {
          "id": "u1",
          "group": "信号链路排查",
          "title": "测试接收前端拖尾对探头激励的影响",
          "status": "进行中",
          "deadline": "",
          "deadline_nature": "待确认",
          "parked": false,
          "completed_at": "",
          "note": "实测波形"
        }
      ],
      "snapshot": {
        "facts": ["电池供电底噪下降"],
        "blockers": ["MD0101 与 C701 两级小信号衰减"],
        "decisions": ["新板加 ADC 与 BNC 转接头"]
      },
      "history": [
        {"date": "11-29", "text": "完成供电降噪验证"}
      ],
      "archived_wins": 3
    }
  ]
}
```

- `ddl`：仅当存在外部已确认硬截止时填写 `{"label": "...", "date": "YYYY-MM-DD"}`，否则传 `null`。
- `phases[].state`：`done` | `active` | `next`。
- `tasks[].status`：`待办` | `进行中` | `等待中` | `已完成`；`deadline_nature`：`已确认硬截止` | `个人计划` | `待确认`；`completed_at` 为 UTC+8 `YYYY-MM-DD`（未完成或历史无日期留空 `""`）。
- `archived_wins`：非负整数，代表已归档/历史完成数，后端会自动与未归档已完成任务相加得到项目累计已解决数。

## 四、与 MultiDB 协作及省 Token 规范

1. **单一事实源，停用 Notion 双写**：项目与任务以 Donut MultiDB 为唯一主库；通过 `cockpit_tool.py` 增改项目/任务会自动落入 MultiDB `projects` & `tasks`，**严禁再顺手同步回 Notion**（除非用户显式要求）。
2. **何时用 `cockpit_tool.py` vs `multidb_tool.py`**：
   - 更新驾驶舱阶段轨道、北极星目标、思路快照（`facts`/`blockers`/`decisions`）、单任务状态/停放/完成 → 直接用 `cockpit_tool.py`；
   - 做跨项目筛选、逾期统计、只读 SQL 聚合或查看预置视图（`today_must` / `hard_overdue` / `waiting_parked`）→ 用 `multidb_tool.py sql` 或 `query-view`，省去拉整份 JSON 的 Token 消耗。

<!-- USER-RULES-START -->
<!-- 在此区块内补充个人细化规则、习惯口径或偏好；官方技能升级会自动保留本区块，也可将长篇规则写入同目录 LOCAL.md。 -->
<!-- USER-RULES-END -->
