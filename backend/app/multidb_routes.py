"""Stage 6b: Authenticated user & loopback OpenClaw Agent FastAPI routers for Donut MultiDB."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from . import config
from .auth import get_current_user
from .multidb.hq_preset import ensure_hq_preset
from .multidb.query_service import QueryError, create_view, query_data_source, query_view
from .multidb.records_service import (
    RecordError,
    RevisionConflictError,
    create_record,
    get_backlinks,
    get_record,
    restore_record_revision,
    run_batch_ops,
    update_record,
)
from .multidb.schema_service import (
    SchemaError,
    add_property,
    create_data_source,
    get_data_source,
    get_workspace_digest,
    update_property,
)
from .multidb.sql_and_export import export_snapshot_bundle, run_readonly_sql
from .multidb.storage import COUPLE_SCOPE, PRIVATE_SCOPE, repo_session
from .multidb.task_sync import emit_task_transition, snapshot_task_state
from .multidb.types import today_cn_str
from .notify_routes import _resolve_notify_caller_uid
from .plugin_bus import merge_bus_results

user_router = APIRouter(prefix="/portal-api/multidb", tags=["multidb"])
agent_router = APIRouter(prefix="/portal-api/agent/multidb", tags=["multidb-agent"])


class DataSourceCreatePayload(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    slug: Optional[str] = None
    description: str = ""
    icon: str = ""
    subitems_enabled: bool = False
    deps_enabled: bool = False
    properties: list[dict[str, Any]] = Field(default_factory=list)


class PropertyAddPayload(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    type: str = Field(min_length=1, max_length=32)
    key: Optional[str] = None
    description: str = ""
    config: dict[str, Any] = Field(default_factory=dict)
    is_required: bool = False
    is_unique: bool = False


class PropertyPatchPayload(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    config: Optional[dict[str, Any]] = None
    is_required: Optional[bool] = None
    is_unique: Optional[bool] = None
    archived: Optional[bool] = None


class RecordCreatePayload(BaseModel):
    title: Optional[str] = None
    props: dict[str, Any] = Field(default_factory=dict)
    body_md: Optional[str] = None
    template_id: Optional[str] = None
    parent_record_id: Optional[str] = None
    icon: str = ""
    source_ref: str = ""


class RecordPatchPayload(BaseModel):
    title: Optional[str] = None
    props: Optional[dict[str, Any]] = None
    body_md: Optional[str] = None
    lifecycle: Optional[str] = None
    archive_batch: Optional[str] = None
    expected_revision: Optional[int] = None
    reason: str = ""


class QueryPayload(BaseModel):
    filter: Optional[dict[str, Any]] = None
    sorts: list[dict[str, Any]] = Field(default_factory=list)
    group_by: Optional[str] = None
    sub_group_by: Optional[str] = None
    aggregations: list[dict[str, Any]] = Field(default_factory=list)
    lifecycle: str = "active"
    search: Optional[str] = None
    context_record_id: Optional[str] = None
    ref_today: Optional[str] = None
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class ViewQueryPayload(BaseModel):
    data_source: Optional[str] = None
    override_filter: Optional[dict[str, Any]] = None
    context_record_id: Optional[str] = None
    ref_today: Optional[str] = None
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class BatchPayload(BaseModel):
    ops: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    dry_run: bool = False


class SqlPayload(BaseModel):
    sql: str = Field(min_length=1, max_length=8000)
    params: list[Any] = Field(default_factory=list)
    max_rows: int = Field(default=500, ge=1, le=2000)


class RestorePayload(BaseModel):
    revision: int = Field(ge=1)


def _check_scope(scope: str) -> str:
    s = (scope or PRIVATE_SCOPE).strip().lower()
    if s not in (PRIVATE_SCOPE, COUPLE_SCOPE):
        raise HTTPException(status_code=400, detail=f"Invalid scope: {scope!r}")
    return s


def _handle_err(exc: Exception) -> HTTPException:
    if isinstance(exc, RevisionConflictError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, (SchemaError, RecordError, QueryError, ValueError)):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail=str(exc))


def _user_caller(user: dict = Depends(get_current_user)) -> tuple[str, str]:
    return user["id"], user["id"]


def _agent_caller(request: Request) -> tuple[str, str]:
    uid = _resolve_notify_caller_uid(request)
    agent_id = (request.headers.get("x-openclaw-agent-id") or "main").strip()
    return uid, f"agent:{agent_id}"


def _register_routes(router: APIRouter, *, is_agent: bool) -> None:
    caller_dep = _agent_caller if is_agent else _user_caller

    @router.get("/digest")
    def api_digest(scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, _ = caller
        with repo_session(uid, scope=_check_scope(scope)) as conn:
            return get_workspace_digest(conn)

    @router.post("/preset/hq")
    def api_init_hq(scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, actor = caller
        with repo_session(uid, scope=_check_scope(scope)) as conn:
            return ensure_hq_preset(conn, actor=actor)

    @router.post("/data-sources")
    def api_create_ds(body: DataSourceCreatePayload, scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, actor = caller
        try:
            with repo_session(uid, scope=_check_scope(scope)) as conn:
                return create_data_source(conn, **body.model_dump(), actor=actor)
        except Exception as exc:
            raise _handle_err(exc) from exc

    @router.get("/data-sources/{ds_ref}")
    def api_get_ds(ds_ref: str, scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, _ = caller
        try:
            with repo_session(uid, scope=_check_scope(scope)) as conn:
                return get_data_source(conn, ds_ref)
        except Exception as exc:
            raise _handle_err(exc) from exc

    @router.post("/data-sources/{ds_ref}/properties")
    def api_add_prop(ds_ref: str, body: PropertyAddPayload, scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, actor = caller
        try:
            with repo_session(uid, scope=_check_scope(scope)) as conn:
                ds = get_data_source(conn, ds_ref)
                return add_property(
                    conn, ds["id"], name=body.name, prop_type=body.type, key=body.key,
                    description=body.description, config=body.config,
                    is_required=body.is_required, is_unique=body.is_unique, actor=actor,
                )
        except Exception as exc:
            raise _handle_err(exc) from exc

    @router.patch("/properties/{prop_id}")
    def api_patch_prop(prop_id: str, body: PropertyPatchPayload, scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, actor = caller
        try:
            with repo_session(uid, scope=_check_scope(scope)) as conn:
                return update_property(conn, prop_id, **body.model_dump(exclude_unset=True), actor=actor)
        except Exception as exc:
            raise _handle_err(exc) from exc

    @router.post("/data-sources/{ds_ref}/records")
    def api_create_record(ds_ref: str, body: RecordCreatePayload, scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, actor = caller
        try:
            with repo_session(uid, scope=_check_scope(scope)) as conn:
                return create_record(conn, ds_ref, **body.model_dump(), actor=actor)
        except Exception as exc:
            raise _handle_err(exc) from exc

    @router.get("/records/{record_id}")
    def api_get_record(record_id: str, scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, _ = caller
        try:
            with repo_session(uid, scope=_check_scope(scope)) as conn:
                rec = get_record(conn, record_id)
                rec["backlinks"] = get_backlinks(conn, "record", record_id)
                return rec
        except Exception as exc:
            raise _handle_err(exc) from exc

    @router.patch("/records/{record_id}")
    def api_patch_record(record_id: str, body: RecordPatchPayload, scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, actor = caller
        s = _check_scope(scope)
        old_snap: dict[str, Any] | None = None
        new_snap: dict[str, Any] | None = None
        try:
            with repo_session(uid, scope=s) as conn:
                old_rec = get_record(conn, record_id)
                ds = get_data_source(conn, old_rec["data_source_id"])
                if s == PRIVATE_SCOPE and ds.get("slug") == "tasks":
                    old_snap = snapshot_task_state(conn, old_rec, ds)
                updated = update_record(conn, record_id, **body.model_dump(exclude_unset=True), actor=actor)
                if s == PRIVATE_SCOPE and ds.get("slug") == "tasks":
                    new_snap = snapshot_task_state(conn, updated, ds)
        except Exception as exc:
            raise _handle_err(exc) from exc
        if new_snap is not None:
            updated["linked_context"] = emit_task_transition(
                uid, old_snap, new_snap, actor=actor, scope=s
            )
        return updated

    @router.post("/records/{record_id}/restore")
    def api_restore_record(record_id: str, body: RestorePayload, scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, actor = caller
        s = _check_scope(scope)
        old_snap: dict[str, Any] | None = None
        new_snap: dict[str, Any] | None = None
        try:
            with repo_session(uid, scope=s) as conn:
                old_rec = get_record(conn, record_id)
                ds = get_data_source(conn, old_rec["data_source_id"])
                if s == PRIVATE_SCOPE and ds.get("slug") == "tasks":
                    old_snap = snapshot_task_state(conn, old_rec, ds)
                restored = restore_record_revision(conn, record_id, body.revision, actor=actor)
                if s == PRIVATE_SCOPE and ds.get("slug") == "tasks":
                    new_snap = snapshot_task_state(conn, restored, ds)
        except Exception as exc:
            raise _handle_err(exc) from exc
        if new_snap is not None:
            restored["linked_context"] = emit_task_transition(
                uid, old_snap, new_snap, actor=actor, scope=s
            )
        return restored

    @router.post("/batch")
    def api_batch(body: BatchPayload, scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, actor = caller
        s = _check_scope(scope)
        transitions: list[tuple[dict[str, Any] | None, dict[str, Any]]] = []
        try:
            with repo_session(uid, scope=s) as conn:
                pre_snaps: dict[str, dict[str, Any]] = {}
                if s == PRIVATE_SCOPE and not body.dry_run:
                    for item in body.ops:
                        if str(item.get("op") or "") == "update" and item.get("record_id"):
                            rid = str(item["record_id"])
                            if rid not in pre_snaps:
                                try:
                                    rec0 = get_record(conn, rid)
                                    ds0 = get_data_source(conn, rec0["data_source_id"])
                                    if ds0.get("slug") == "tasks":
                                        pre_snaps[rid] = snapshot_task_state(conn, rec0, ds0)
                                except Exception:
                                    pass
                res = run_batch_ops(conn, body.ops, actor=actor, dry_run=body.dry_run)
                if pre_snaps:
                    for rid, old_snap in pre_snaps.items():
                        try:
                            rec1 = get_record(conn, rid)
                            ds1 = get_data_source(conn, rec1["data_source_id"])
                            transitions.append((old_snap, snapshot_task_state(conn, rec1, ds1)))
                        except Exception:
                            pass
        except Exception as exc:
            raise _handle_err(exc) from exc
        if transitions:
            ctx_list = [
                emit_task_transition(uid, old_s, new_s, actor=actor, scope=s)
                for old_s, new_s in transitions
            ]
            res["linked_context"] = merge_bus_results(ctx_list)
        return res

    @router.post("/data-sources/{ds_ref}/query")
    def api_query_ds(ds_ref: str, body: QueryPayload, scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, _ = caller
        try:
            with repo_session(uid, scope=_check_scope(scope)) as conn:
                return query_data_source(
                    conn, ds_ref, filter_ast=body.filter, sorts=body.sorts,
                    group_by=body.group_by, sub_group_by=body.sub_group_by,
                    aggregations=body.aggregations, lifecycle=body.lifecycle,
                    search=body.search, context_record_id=body.context_record_id,
                    ref_today=body.ref_today, limit=body.limit, offset=body.offset,
                )
        except Exception as exc:
            raise _handle_err(exc) from exc

    @router.post("/views/{view_ref}/query")
    def api_query_view(view_ref: str, body: ViewQueryPayload, scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, _ = caller
        try:
            with repo_session(uid, scope=_check_scope(scope)) as conn:
                return query_view(
                    conn, view_ref, body.data_source, override_filter=body.override_filter,
                    context_record_id=body.context_record_id, ref_today=body.ref_today,
                    limit=body.limit, offset=body.offset,
                )
        except Exception as exc:
            raise _handle_err(exc) from exc

    @router.post("/sql")
    def api_sql(body: SqlPayload, scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, _ = caller
        try:
            return run_readonly_sql(uid, body.sql, params=body.params, scope=_check_scope(scope), max_rows=body.max_rows)
        except Exception as exc:
            raise _handle_err(exc) from exc

    @router.post("/export")
    def api_export(scope: str = PRIVATE_SCOPE, caller: tuple[str, str] = Depends(caller_dep)) -> dict:
        uid, _ = caller
        s = _check_scope(scope)
        base = (config.DATA_DIR / "shared_multidb" / "snapshots") if s == COUPLE_SCOPE else (config.VAULT_DIR / uid / "multidb" / "snapshots")
        out_dir = base / f"snapshot-{today_cn_str()}"
        with repo_session(uid, scope=s) as conn:
            return export_snapshot_bundle(conn, out_dir)


_register_routes(user_router, is_agent=False)
_register_routes(agent_router, is_agent=True)
