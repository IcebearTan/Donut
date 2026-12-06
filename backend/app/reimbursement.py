"""Official 报销台账 (Reimbursements) facade backed by Donut MultiDB Single Source of Truth."""
from __future__ import annotations

from typing import Any, Optional

from .multidb.reimbursement_bridge import (
    ATTACHMENT_COL,
    BASE_COLUMNS,
    CANONICAL_CLAIM_STATUSES,
    DOC_CHECK_OPTIONS,
    MATERIAL_STATUS_OPTIONS,
    build_reimbursement_export_zip_from_multidb,
    create_reimbursement_in_multidb,
    delete_reimbursement_in_multidb,
    list_reimbursements_from_multidb,
    migrate_legacy_reimbursement_csv,
    normalize_claim_status,
    parse_amount,
    scan_invoice_files,
    update_reimbursement_in_multidb,
)

CLAIM_STATUS_OPTIONS = CANONICAL_CLAIM_STATUSES


def list_reimbursements(
    user_id: str, *, month: str | None = None, status: str | None = None
) -> dict[str, Any]:
    return list_reimbursements_from_multidb(user_id, month=month, status=status)


def create_reimbursement(
    user_id: str, payload: dict[str, Any], *, actor: str | None = None
) -> dict[str, Any]:
    return create_reimbursement_in_multidb(user_id, payload, actor=actor)


def update_reimbursement(
    user_id: str,
    row_ref: str | int,
    payload: dict[str, Any],
    *,
    actor: str | None = None,
) -> dict[str, Any]:
    return update_reimbursement_in_multidb(user_id, row_ref, payload, actor=actor)


def delete_reimbursement(
    user_id: str,
    row_ref: str | int,
    expected_fingerprint: Optional[str] = None,
    *,
    actor: str | None = None,
) -> dict[str, Any]:
    return delete_reimbursement_in_multidb(
        user_id, row_ref, expected_fingerprint=expected_fingerprint, actor=actor
    )


def build_reimbursement_export_zip(
    user_id: str,
    row_indices: Optional[list[int]] = None,
    record_ids: Optional[list[str]] = None,
) -> bytes:
    return build_reimbursement_export_zip_from_multidb(
        user_id, row_indices=row_indices, record_ids=record_ids
    )


def get_period_summary(user_id: str, start_date: str = "", end_date: str = "") -> dict[str, Any]:
    """Shared official-plugin summary interface consumed by Briefings & Agent tools."""
    data = list_reimbursements_from_multidb(user_id)
    items = data["items"]
    if start_date:
        items = [it for it in items if not it["spend_date"] or it["spend_date"] >= start_date[:10]]
    if end_date:
        items = [it for it in items if not it["spend_date"] or it["spend_date"] <= end_date[:10]]
    open_items = [
        it for it in data["items"]
        if it["claim_status"] not in ("已完成", "取消报销")
    ]
    return {
        "summary": data["summary"],
        "period_count": len(items),
        "period_total": round(sum(float(it["amount"]) for it in items if "取消" not in it["claim_status"]), 2),
        "open_count": len(open_items),
        "open_total": round(sum(float(it["amount"]) for it in open_items), 2),
        "open_items": open_items[:20],
    }


__all__ = [
    "ATTACHMENT_COL",
    "BASE_COLUMNS",
    "CLAIM_STATUS_OPTIONS",
    "DOC_CHECK_OPTIONS",
    "MATERIAL_STATUS_OPTIONS",
    "build_reimbursement_export_zip",
    "create_reimbursement",
    "delete_reimbursement",
    "get_period_summary",
    "list_reimbursements",
    "migrate_legacy_reimbursement_csv",
    "normalize_claim_status",
    "parse_amount",
    "scan_invoice_files",
    "update_reimbursement",
]
