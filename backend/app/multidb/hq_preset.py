"""Stage 6a: Idempotent HQ multidimensional preset (Projects, Tasks, Supplements, Knowledge).

Instantiates all four canonical Notion-HQ-equivalent data sources, dual relations,
rollups, Formula 2.0 schedule badge, SOP automations, templates, and saved views.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..edition import get_edition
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

CANONICAL_PROJECT_DOMAINS: tuple[str, ...] = ("科研", "学业", "造物", "辅导员", "恋爱", "生活")
PROJECT_DOMAIN_ALIASES: dict[str, str] = {
    "课程": "学业",
    "学习": "学业",
    "项目": "造物",
    "开发": "造物",
    "工程": "造物",
    "兼职辅导员": "辅导员",
    "杂项": "生活",
    "日常": "生活",
}
CANONICAL_PROJECT_STATUSES: tuple[str, ...] = ("推进中", "持续领域", "暂缓", "已结项")
PROJECT_STATUS_ALIASES: dict[str, str] = {
    "已完成": "已结项",
    "已归档": "已结项",
    "归档": "已结项",
}


def normalize_project_domain(raw: Any, default: str = "生活") -> str:
    ed = get_edition()
    domains = ed.cockpit_domains
    aliases = ed.cockpit_domain_aliases
    fallback = default if default in domains else domains[-1]
    s = str(raw or "").strip()
    if not s:
        return fallback
    mapped = aliases.get(s, s)
    return mapped if mapped in domains else fallback


def normalize_project_status(raw: Any, default: str = "推进中") -> str:
    s = str(raw or "").strip()
    if not s:
        return default
    mapped = PROJECT_STATUS_ALIASES.get(s, s)
    return mapped if mapped in CANONICAL_PROJECT_STATUSES else default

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

    ed = get_edition()
    domain_opts = [
        {"name": name, "color": ed.cockpit_domain_colors.get(name, "stone")}
        for name in ed.cockpit_domains
    ]
    domain_desc = f"六大互斥主战场（开启严格锁，禁止自造新分类：{'/'.join(ed.cockpit_domains)}）"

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
                    "description": domain_desc,
                    "config": {
                        "options": domain_opts,
                        "strict_options": True,
                    },
                },
                {"key": "north_star", "name": "一句话目标", "type": "text"},
                {
                    "key": "status", "name": "状态", "type": "status",
                    "description": "生命周期（推进中=战役项目 / 持续领域=长期抽屉 / 暂缓 / 已结项=收工退居历史档案）",
                    "config": {
                        "options": [
                            {"name": "推进中", "color": "blue"},
                            {"name": "持续领域", "color": "emerald"},
                            {"name": "暂缓", "color": "amber"},
                            {"name": "已结项", "color": "slate"},
                        ],
                        "groups": {
                            "to_do": [],
                            "in_progress": ["推进中", "持续领域", "暂缓"],
                            "complete": ["已结项"],
                        },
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
        ensure_project_taxonomy(conn, proj_ds["id"])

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

    # 5. Reimbursements ledger (报销台账, edition-gated)
    ds_list = ["projects", "tasks", "supplements", "knowledge"]
    if ed.enable_reimbursements:
        if ensure_reimbursements_preset(conn, actor=actor):
            created.append("reimbursements")
        ds_list = ["projects", "tasks", "supplements", "reimbursements", "knowledge"]

    ensure_bridge_columns(conn, actor=actor)

    return {
        "created": created,
        "data_sources": ds_list,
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


def ensure_project_taxonomy(conn: sqlite3.Connection, proj_ds_id: str) -> None:
    """Idempotently migrate existing `projects` domain & status option names in-place (preserving opt_ids)."""
    import uuid

    rows = conn.execute(
        "SELECT id, key, config_json FROM properties WHERE data_source_id = ? AND key IN ('domain', 'status')",
        (proj_ds_id,),
    ).fetchall()
    ed = get_edition()
    canonical_domains = ed.cockpit_domains
    domain_aliases = ed.cockpit_domain_aliases
    color_by_domain = ed.cockpit_domain_colors
    color_by_status = {"推进中": "blue", "持续领域": "emerald", "暂缓": "amber", "已结项": "slate"}
    for row in rows:
        cfg = json.loads(row["config_json"] or "{}")
        opts = list(cfg.get("options") or [])
        changed = False
        if row["key"] == "domain":
            seen: set[str] = set()
            new_opts: list[dict[str, Any]] = []
            for o in opts:
                name = domain_aliases.get(o.get("name", ""), o.get("name", ""))
                if name in canonical_domains and name not in seen:
                    c = color_by_domain.get(name, "stone")
                    if name != o.get("name") or o.get("color") != c:
                        changed = True
                    new_opts.append({**o, "name": name, "color": c})
                    seen.add(name)
                else:
                    changed = True
            for cname in canonical_domains:
                if cname not in seen:
                    new_opts.append({"id": f"opt_{uuid.uuid4().hex[:8]}", "name": cname, "color": color_by_domain.get(cname, "stone")})
                    changed = True
            # Keep canonical order
            order = {n: i for i, n in enumerate(canonical_domains)}
            new_opts.sort(key=lambda x: order.get(x["name"], 99))
            if cfg.get("strict_options") is not True:
                changed = True
            if changed:
                cfg["options"] = new_opts
                cfg["strict_options"] = True
                conn.execute(
                    "UPDATE properties SET config_json = ?, description = ? WHERE id = ?",
                    (
                        json.dumps(cfg, ensure_ascii=False),
                        f"六大互斥主战场（开启严格锁，禁止自造新分类：{'/'.join(canonical_domains)}）",
                        row["id"],
                    ),
                )
        elif row["key"] == "status":
            seen_s: set[str] = set()
            new_s: list[dict[str, Any]] = []
            for o in opts:
                name = PROJECT_STATUS_ALIASES.get(o.get("name", ""), o.get("name", ""))
                if name in CANONICAL_PROJECT_STATUSES and name not in seen_s:
                    if name != o.get("name"):
                        changed = True
                    new_s.append({**o, "name": name, "color": color_by_status[name]})
                    seen_s.add(name)
                else:
                    changed = True
            for sname in CANONICAL_PROJECT_STATUSES:
                if sname not in seen_s:
                    new_s.append({"id": f"opt_{uuid.uuid4().hex[:8]}", "name": sname, "color": color_by_status[sname]})
                    changed = True
            id_by_name = {x["name"]: x["id"] for x in new_s}
            desired_groups = {
                "to_do": [],
                "in_progress": [id_by_name["推进中"], id_by_name["持续领域"], id_by_name["暂缓"]],
                "complete": [id_by_name["已结项"]],
            }
            if cfg.get("groups") != desired_groups or cfg.get("default") != id_by_name["推进中"]:
                changed = True
            if changed:
                cfg["options"] = new_s
                cfg["groups"] = desired_groups
                cfg["default"] = id_by_name["推进中"]
                conn.execute(
                    "UPDATE properties SET config_json = ? WHERE id = ?",
                    (json.dumps(cfg, ensure_ascii=False), row["id"]),
                )
