"""Stage 6a: Idempotent HQ multidimensional preset (Projects, Tasks, Supplements, Knowledge).

Instantiates all four canonical Notion-HQ-equivalent data sources, dual relations,
rollups, Formula 2.0 schedule badge, SOP automations, templates, and saved views.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .automations_revisions import create_automation
from .hq_preset_extra import ensure_reimbursements_preset
from .query_service import create_view
from .schema_service import (
    add_property,
    create_data_source,
    create_node,
    create_template,
    get_data_source,
)

SCHEDULE_BADGE_FORMULA = (
    'lets('
    'st, prop("status"), '
    'ddl, prop("deadline"), '
    'nat, prop("deadline_nature"), '
    'do, prop("do_date"), '
    'ifs('
    'st == "已完成", "", '
    '!empty(ddl) && nat == "已确认硬截止" && dateBetween(ddl, today()) < 0, "硬截止已逾期", '
    '!empty(do) && inDateWindow(do, today()), "今日计划", '
    '!empty(do) && dateBetween(dateEnd(do), today()) < 0, "旧计划待重排", '
    '""'
    '))'
)


def _ds_exists(conn: sqlite3.Connection, slug: str) -> bool:
    return conn.execute("SELECT 1 FROM data_sources WHERE slug = ?", (slug,)).fetchone() is not None


def ensure_hq_preset(conn: sqlite3.Connection, *, actor: str = "system") -> dict[str, Any]:
    """Idempotently initialize the 4 standard HQ data sources, automations, and saved views."""
    created: list[str] = []

    if not conn.execute("SELECT 1 FROM nodes WHERE slug = 'hq-home'").fetchone():
        create_node(conn, kind="page", title="个人 HQ 仓库", slug="hq-home", icon="layout-grid", actor=actor)

    # 1. Projects & Domains (项目与领域)
    if not _ds_exists(conn, "projects"):
        proj_ds = create_data_source(
            conn,
            name="项目与领域",
            slug="projects",
            description="按六个领域管理课程、项目、科研与生活主题；不是具体待办。",
            properties=[
                {"key": "title", "name": "名称", "type": "title", "is_system": True},
                {
                    "key": "domain", "name": "分类", "type": "select",
                    "description": "六大固定领域（开启严格锁，禁止随手造新领域）",
                    "config": {
                        "options": [
                            {"name": "课程", "color": "blue"},
                            {"name": "项目", "color": "purple"},
                            {"name": "兼职辅导员", "color": "orange"},
                            {"name": "科研", "color": "amber"},
                            {"name": "恋爱", "color": "rose"},
                            {"name": "杂项", "color": "slate"},
                        ],
                        "strict_options": True,
                    },
                },
                {"key": "north_star", "name": "一句话目标", "type": "text"},
                {
                    "key": "status", "name": "状态", "type": "status",
                    "config": {
                        "options": ["推进中", "暂缓", "已完成"],
                        "groups": {"to_do": [], "in_progress": ["推进中", "暂缓"], "complete": ["已完成"]},
                        "default": "推进中",
                    },
                },
                {"key": "ddl_date", "name": "外部硬截止", "type": "date"},
                {"key": "ddl_label", "name": "硬截止说明", "type": "text"},
                {"key": "next_node_date", "name": "下一节点日期", "type": "text"},
                {"key": "next_node_label", "name": "下一节点内容", "type": "text"},
                {"key": "archived_wins", "name": "历史归档完成数", "type": "number"},
                {"key": "files", "name": "关联资料", "type": "files"},
            ],
            actor=actor,
        )
        create_template(
            conn, proj_ds["id"], name="标准项目页",
            body_md_skeleton="## 已确认事实\n\n## 当前卡点\n\n## 关键决策\n",
            set_default=True,
        )
        created.append("projects")
    else:
        proj_ds = get_data_source(conn, "projects")

    # 2. Tasks & Inbox (任务与随手记)
    if not _ds_exists(conn, "tasks"):
        task_ds = create_data_source(
            conn,
            name="任务与随手记",
            slug="tasks",
            description="统一收件箱与行动任务库；所有视图引用同一份数据，零复制。",
            subitems_enabled=True,
            deps_enabled=True,
            properties=[
                {"key": "title", "name": "内容", "type": "title", "is_system": True},
                {"key": "code", "name": "编号", "type": "unique_id", "config": {"prefix": "TSK"}},
                {"key": "group_name", "name": "子分组", "type": "text"},
                {
                    "key": "status", "name": "状态", "type": "status",
                    "description": "随手记默认待整理；进展≠完成，仅用户明确确认才切已完成。",
                    "config": {
                        "options": [
                            {"name": "待整理", "color": "slate"},
                            {"name": "待办", "color": "blue"},
                            {"name": "进行中", "color": "orange"},
                            {"name": "等待中", "color": "amber"},
                            {"name": "已完成", "color": "emerald"},
                        ],
                        "groups": {
                            "to_do": ["待整理", "待办"],
                            "in_progress": ["进行中", "等待中"],
                            "complete": ["已完成"],
                        },
                        "default": "待整理",
                    },
                },
                {"key": "deadline", "name": "截止日期", "type": "date"},
                {
                    "key": "deadline_nature", "name": "截止性质", "type": "select",
                    "description": "只有明确外部要求才填已确认硬截止；留空按待确认处理。",
                    "config": {
                        "options": [
                            {"name": "已确认硬截止", "color": "rose"},
                            {"name": "个人计划", "color": "blue"},
                            {"name": "待确认", "color": "slate"},
                        ],
                        "strict_options": True,
                    },
                },
                {"key": "do_date", "name": "执行日期", "type": "date", "description": "原生支持单日或跨日执行窗口"},
                {"key": "must_do_date", "name": "本人指定必做日", "type": "date"},
                {"key": "parked", "name": "日程停放", "type": "checkbox", "description": "仅按用户点名停放，不删不伪装完成"},
                {"key": "archived", "name": "已归档", "type": "checkbox", "description": "周归档后勾选，日常任务视图默认隐藏"},
                {"key": "completed_at", "name": "完成日期", "type": "date"},
                {"key": "progress_note", "name": "当前进展", "type": "text"},
                {"key": "verification", "name": "核验态", "type": "verification"},
                {"key": "files", "name": "附件", "type": "files"},
            ],
            actor=actor,
        )
        rel = add_property(
            conn, task_ds["id"], name="项目", key="project", prop_type="relation",
            config={
                "target_data_source_id": proj_ds["id"],
                "sync_type": "dual",
                "synced_property_key": "tasks",
                "synced_property_name": "关联任务",
            },
            actor=actor,
        )
        add_property(
            conn, task_ds["id"], name="日程标识", key="schedule_badge", prop_type="formula",
            config={"expression": SCHEDULE_BADGE_FORMULA}, actor=actor,
        )
        # Project rollups powered by dual relation
        rev_pid = rel["config"]["synced_property_id"]
        add_property(
            conn, proj_ds["id"], name="任务总数", key="task_count", prop_type="rollup",
            config={"relation_property_id": rev_pid, "target_property_id": "title", "aggregation": "count"}, actor=actor,
        )
        add_property(
            conn, proj_ds["id"], name="最近任务截止", key="nearest_task_ddl", prop_type="rollup",
            config={"relation_property_id": rev_pid, "target_property_id": "deadline", "aggregation": "earliest_date"}, actor=actor,
        )
        # Native SOP automations
        create_automation(
            conn, task_ds["id"], name="完成自动记 UTC+8 完成日",
            trigger={"on": "status.group_entered", "property": "status", "group": "complete"},
            actions=[{"do": "set_prop", "property": "completed_at", "value": "$today", "only_if_empty": True}],
        )
        create_automation(
            conn, task_ds["id"], name="重新打开自动清空完成日",
            trigger={"on": "status.group_left", "property": "status", "group": "complete"},
            actions=[{"do": "clear_prop", "property": "completed_at"}],
        )
        # Classic saved views
        _seed_task_views(conn, task_ds["id"])
        created.append("tasks")

    # 3. Supplements tracker (该吃的保健品记录)
    if not _ds_exists(conn, "supplements"):
        sup_ds = create_data_source(
            conn,
            name="保健品记录",
            slug="supplements",
            description="只记吃过，不追求吃满；空白=未记录，不等于确定没吃（按 UTC+8）。",
            properties=[
                {"key": "title", "name": "记录标题", "type": "title", "is_system": True},
                {"key": "log_date", "name": "日期", "type": "date", "is_unique": True},
                {"key": "ps_dha_1", "name": "PS+DHA ①", "type": "checkbox"},
                {"key": "ps_dha_2", "name": "PS+DHA ②", "type": "checkbox"},
                {"key": "vit_b", "name": "复合维生素 B", "type": "checkbox"},
                {"key": "liver_care", "name": "护肝片", "type": "checkbox"},
                {"key": "vit_c", "name": "维生素 C", "type": "checkbox"},
                {"key": "note", "name": "备注", "type": "text"},
            ],
            actor=actor,
        )
        create_template(
            conn, sup_ds["id"], name="今日保健品记录",
            title_pattern="{{@today}} 保健品",
            preset_props={"log_date": "$today"},
            set_default=True,
        )
        created.append("supplements")

    # 4. Knowledge & SOPs (个人 SOP / 工作规范 / 经验随手记)
    if not _ds_exists(conn, "knowledge"):
        know_ds = create_data_source(
            conn,
            name="个人 SOP 与知识库",
            slug="knowledge",
            description="个人流程速查、工作规范、经验随手记与项目长笔记（支持 FTS5 全文检索）。",
            properties=[
                {"key": "title", "name": "标题", "type": "title", "is_system": True},
                {
                    "key": "category", "name": "类别", "type": "select",
                    "config": {
                        "options": [
                            "个人 SOP",
                            "工作规范",
                            "使用说明",
                            "日报",
                            "工作周报",
                            "月度总览",
                            "年度回望",
                            "定制简报",
                            "周归档",
                            "近况记录",
                            "项目笔记",
                        ],
                        "strict_options": False,
                    },
                },
                {"key": "doc_date", "name": "日期", "type": "date"},
                {"key": "tags", "name": "标签", "type": "multi_select", "config": {"strict_options": False}},
                {"key": "files", "name": "附件", "type": "files"},
            ],
            actor=actor,
        )
        add_property(
            conn, know_ds["id"], name="关联项目", key="project", prop_type="relation",
            config={"target_data_source_id": proj_ds["id"], "sync_type": "single"}, actor=actor,
        )
        created.append("knowledge")

    # 5. Reimbursements ledger (报销台账)
    if ensure_reimbursements_preset(conn, actor=actor):
        created.append("reimbursements")

    ensure_bridge_columns(conn, actor=actor)

    return {
        "created": created,
        "data_sources": ["projects", "tasks", "supplements", "reimbursements", "knowledge"],
    }


def ensure_bridge_columns(conn: sqlite3.Connection, *, actor: str = "system") -> None:
    """Idempotently ensure metadata columns used by Cockpit & Briefings plugins exist."""
    specs = (
        ("projects", "cockpit_meta", "驾驶舱扩展元数据", "text"),
        ("tasks", "completed_time", "完成时刻", "text"),
        ("knowledge", "briefing_meta", "简报元数据", "text"),
    )
    for ds_slug, key, name, ptype in specs:
        ds = get_data_source(conn, ds_slug)
        if not any(p["key"] == key for p in ds["properties"]):
            add_property(conn, ds["id"], name=name, key=key, prop_type=ptype, actor=actor)


def _seed_task_views(conn: sqlite3.Connection, task_ds_id: str) -> None:
    active_unparked = [
        {"property": "status", "op": "status_group_is_not", "value": "complete"},
        {"property": "parked", "op": "checkbox_is", "value": False},
        {"property": "archived", "op": "checkbox_is", "value": False},
    ]
    create_view(
        conn, task_ds_id, name="今日必须", slug="today_must", view_type="list",
        filter_ast={
            "operator": "and",
            "filters": [
                *active_unparked,
                {
                    "operator": "or",
                    "filters": [
                        {
                            "operator": "and",
                            "filters": [
                                {"property": "deadline", "op": "date_is", "value": "$today"},
                                {"property": "deadline_nature", "op": "enum_is", "value": "已确认硬截止"},
                            ],
                        },
                        {"property": "must_do_date", "op": "date_is", "value": "$today"},
                    ],
                },
            ],
        },
        sorts=[{"property": "deadline", "direction": "asc"}],
    )
    create_view(
        conn, task_ds_id, name="今日计划", slug="today_plan", view_type="list",
        filter_ast={"operator": "and", "filters": [*active_unparked, {"property": "do_date", "op": "date_window_contains", "value": "$today"}]},
    )
    create_view(
        conn, task_ds_id, name="硬截止已逾期", slug="hard_overdue", view_type="list",
        filter_ast={
            "operator": "and",
            "filters": [
                {"property": "status", "op": "status_group_is_not", "value": "complete"},
                {"property": "archived", "op": "checkbox_is", "value": False},
                {"property": "deadline", "op": "date_before", "value": "$today"},
                {"property": "deadline_nature", "op": "enum_is", "value": "已确认硬截止"},
            ],
        },
        sorts=[{"property": "deadline", "direction": "asc"}],
    )
    create_view(
        conn, task_ds_id, name="未分类收件箱", slug="inbox", view_type="list",
        filter_ast={
            "operator": "and",
            "filters": [
                {"property": "status", "op": "status_group_is_not", "value": "complete"},
                {"property": "archived", "op": "checkbox_is", "value": False},
                {"property": "project", "op": "relation_is_empty"},
            ],
        },
    )
    create_view(
        conn, task_ds_id, name="等待与停放", slug="waiting_parked", view_type="list",
        filter_ast={
            "operator": "and",
            "filters": [
                {"property": "archived", "op": "checkbox_is", "value": False},
                {
                    "operator": "or",
                    "filters": [
                        {"property": "parked", "op": "checkbox_is", "value": True},
                        {"property": "status", "op": "enum_is", "value": "等待中"},
                    ],
                },
            ],
        },
    )
    create_view(
        conn, task_ds_id, name="旧计划待重排", slug="stale_plan", view_type="table",
        filter_ast={"operator": "and", "filters": [*active_unparked, {"property": "do_date", "op": "date_before", "value": "$today"}]},
    )
    create_view(
        conn, task_ds_id, name="当前项目任务", slug="project_tasks", view_type="table",
        filter_ast={"property": "project", "op": "relation_contains", "value": "$context_record_id"},
        is_default=True,
    )
