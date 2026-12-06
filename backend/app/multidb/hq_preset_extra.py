"""Stage 6a-extra: Reimbursements ledger (报销台账) preset for Donut MultiDB HQ."""
from __future__ import annotations

import sqlite3
from typing import Any

from .query_service import create_view
from .schema_service import add_property, create_data_source, get_data_source

SPEND_MONTH_FORMULA = 'if(empty(prop("spend_date")), "", formatDate(prop("spend_date"), "YYYY-MM"))'
ARCHIVE_MONTH_FORMULA = (
    'lets('
    'st, prop("status"), '
    'cd, prop("closed_date"), '
    'ifs('
    'st != "已完成" && st != "取消报销", "", '
    'empty(cd), "闭环日期待补", '
    'formatDate(cd, "YYYY-MM")'
    '))'
)


def ensure_reimbursements_preset(conn: sqlite3.Connection, *, actor: str = "system") -> bool:
    """Idempotently initialize the 5th HQ data source: 报销台账 (reimbursements)."""
    if conn.execute("SELECT 1 FROM data_sources WHERE slug = 'reimbursements'").fetchone():
        ensure_reimbursements_schema_v2(conn, actor=actor)
        return False

    ds = create_data_source(
        conn,
        name="报销台账",
        slug="reimbursements",
        description="一笔消费一条记录。按实际闭环时间归档，按消费时间查账；发票原件可直存私密 Vault。",
        icon="receipt",
        properties=[
            {"key": "title", "name": "商品", "type": "title", "is_system": True},
            {"key": "amount", "name": "消费金额", "type": "number", "config": {"format": "cny", "precision": 2}},
            {
                "key": "status",
                "name": "报单状态",
                "type": "status",
                "config": {
                    "options": [
                        {"name": "未整理", "color": "slate"},
                        {"name": "已整理-未报销", "color": "blue"},
                        {"name": "已报销-未结款", "color": "amber"},
                        {"name": "被打回", "color": "rose"},
                        {"name": "已完成", "color": "emerald"},
                        {"name": "取消报销", "color": "slate"},
                    ],
                    "groups": {
                        "to_do": ["未整理", "已整理-未报销"],
                        "in_progress": ["已报销-未结款", "被打回"],
                        "complete": ["已完成", "取消报销"],
                    },
                    "default": "未整理",
                },
            },
            {
                "key": "platform",
                "name": "平台",
                "type": "select",
                "config": {
                    "options": [
                        {"name": "pdd", "color": "orange"},
                        {"name": "智谱", "color": "purple"},
                        {"name": "京东", "color": "rose"},
                        {"name": "嘉立创", "color": "blue"},
                        {"name": "淘宝", "color": "orange"},
                        {"name": "如约", "color": "emerald"},
                    ],
                    "strict_options": False,
                },
            },
            {
                "key": "tags",
                "name": "标签",
                "type": "multi_select",
                "config": {
                    "options": [
                        {"name": "材料已备齐", "color": "emerald"},
                        {"name": "已交经办人", "color": "blue"},
                        {"name": "提交节点待确认", "color": "orange"},
                    ],
                    "strict_options": False,
                },
            },
            {"key": "spend_date", "name": "消费日期", "type": "date"},
            {"key": "handover_date", "name": "交接日期", "type": "date"},
            {"key": "submit_date", "name": "正式提交日期", "type": "date"},
            {"key": "closed_date", "name": "闭环日期", "type": "date"},
            {"key": "source", "name": "来源", "type": "text"},
            {"key": "local_receipt_path", "name": "本地原件位置", "type": "text"},
            {"key": "receipt_files", "name": "发票原件", "type": "files"},
            {"key": "note", "name": "备注", "type": "text"},
            {"key": "raw_row_num", "name": "原表行号", "type": "number"},
            {"key": "raw_date_text", "name": "原日期文本", "type": "text"},
            {"key": "raw_text", "name": "原文本", "type": "text"},
        ],
        actor=actor,
    )
    add_property(
        conn, ds["id"], name="消费月份", key="spend_month", prop_type="formula",
        config={"expression": SPEND_MONTH_FORMULA}, actor=actor,
    )
    add_property(
        conn, ds["id"], name="归档月份", key="archive_month", prop_type="formula",
        config={"expression": ARCHIVE_MONTH_FORMULA}, actor=actor,
    )
    _seed_reimbursement_views(conn, ds["id"])
    ensure_reimbursements_schema_v2(conn, actor=actor)
    return True


def ensure_reimbursements_schema_v2(conn: sqlite3.Connection, *, actor: str = "system") -> list[str]:
    """Idempotently add 3-doc checks, material_status, and dual Relations to projects & tasks."""
    if not conn.execute("SELECT 1 FROM data_sources WHERE slug = 'reimbursements'").fetchone():
        return []
    ds = get_data_source(conn, "reimbursements")
    existing = {p["key"] for p in ds.get("properties") or []}
    added: list[str] = []

    doc_opts = [
        {"name": "有", "color": "emerald"},
        {"name": "无", "color": "rose"},
        {"name": "金额不符", "color": "amber"},
        {"name": "待开", "color": "blue"},
    ]
    mat_opts = [
        {"name": "齐全", "color": "emerald"},
        {"name": "缺材料", "color": "rose"},
        {"name": "待补", "color": "amber"},
        {"name": "核对中", "color": "blue"},
    ]
    select_specs = (
        ("invoice_check", "发票", doc_opts),
        ("order_check", "订单", doc_opts),
        ("payment_check", "支付记录", doc_opts),
        ("material_status", "材料状态", mat_opts),
    )
    for key, name, opts in select_specs:
        if key not in existing:
            add_property(
                conn, ds["id"], name=name, key=key, prop_type="select",
                config={"options": opts, "strict_options": False}, actor=actor,
            )
            added.append(key)

    if "project" not in existing and conn.execute("SELECT 1 FROM data_sources WHERE slug = 'projects'").fetchone():
        proj_ds = get_data_source(conn, "projects")
        add_property(
            conn, ds["id"], name="关联项目", key="project", prop_type="relation",
            config={
                "target_data_source_id": proj_ds["id"],
                "sync_type": "dual",
                "synced_property_key": "reimbursements",
                "synced_property_name": "关联报销",
            },
            actor=actor,
        )
        added.append("project")

    if "related_tasks" not in existing and conn.execute("SELECT 1 FROM data_sources WHERE slug = 'tasks'").fetchone():
        task_ds = get_data_source(conn, "tasks")
        add_property(
            conn, ds["id"], name="关联任务", key="related_tasks", prop_type="relation",
            config={
                "target_data_source_id": task_ds["id"],
                "sync_type": "dual",
                "synced_property_key": "reimbursements",
                "synced_property_name": "关联报销",
            },
            actor=actor,
        )
        added.append("related_tasks")

    return added


def _seed_reimbursement_views(conn: sqlite3.Connection, ds_id: str) -> None:
    create_view(
        conn, ds_id, name="待推进", slug="reimb_active", view_type="table",
        filter_ast={"property": "status", "op": "status_group_is_not", "value": "complete"},
        sorts=[{"property": "spend_date", "direction": "desc"}],
        is_default=True,
    )
    create_view(
        conn, ds_id, name="流程看板", slug="reimb_board", view_type="board",
        group_cfg={"group_by": "status"},
        sorts=[{"property": "spend_date", "direction": "desc"}],
    )
    create_view(
        conn, ds_id, name="闭环归档", slug="reimb_closed", view_type="table",
        filter_ast={"property": "status", "op": "status_group_is", "value": "complete"},
        sorts=[{"property": "closed_date", "direction": "desc"}],
    )
    create_view(
        conn, ds_id, name="按消费月份查账", slug="reimb_by_spend_month", view_type="table",
        group_cfg={"group_by": "spend_month"},
        sorts=[{"property": "spend_date", "direction": "desc"}],
    )
    create_view(
        conn, ds_id, name="归档｜闭环日期待补", slug="reimb_missing_closed_date", view_type="table",
        filter_ast={
            "operator": "and",
            "filters": [
                {"property": "status", "op": "status_group_is", "value": "complete"},
                {"property": "closed_date", "op": "is_empty"},
            ],
        },
    )
