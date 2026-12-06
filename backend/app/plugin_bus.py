"""In-process synchronous domain event bus & linked_context protocol for Donut Official Plugins.

Design goals:
- Zero external broker (Redis/MQ); runs synchronously inside the single-process FastAPI backend.
- `contextvars.ContextVar` re-entrancy guard stops bidirectional loops (e.g. task <-> focus).
- Subscriber exceptions are isolated into `sync_warnings` so primary mutations never fail.
"""
from __future__ import annotations

import logging
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Callable

logger = logging.getLogger("portal.plugin_bus")

SubscriberFn = Callable[["PluginEvent"], list[dict[str, Any]] | dict[str, Any] | None]

_SYNC_CHAIN: ContextVar[tuple[str, ...]] = ContextVar("portal_plugin_sync_chain", default=())
_SUBSCRIBERS: dict[str, list[tuple[str, SubscriberFn]]] = {}
_BUILTINS_LOADED = False


@dataclass(frozen=True)
class PluginEvent:
    name: str
    user_id: str
    payload: dict[str, Any] = field(default_factory=dict)
    origin: str = "direct"
    actor: str = "user"


def current_sync_chain() -> tuple[str, ...]:
    return _SYNC_CHAIN.get()


def is_in_sync_origin(origin: str) -> bool:
    return origin in _SYNC_CHAIN.get()


def register_subscriber(event_name: str, handler_id: str, fn: SubscriberFn) -> None:
    """Idempotently register a subscriber under `(event_name, handler_id)`."""
    bucket = _SUBSCRIBERS.setdefault(event_name, [])
    for idx, (existing_id, _) in enumerate(bucket):
        if existing_id == handler_id:
            bucket[idx] = (handler_id, fn)
            return
    bucket.append((handler_id, fn))


def unregister_subscriber(event_name: str, handler_id: str) -> None:
    bucket = _SUBSCRIBERS.get(event_name)
    if not bucket:
        return
    _SUBSCRIBERS[event_name] = [(hid, fn) for hid, fn in bucket if hid != handler_id]


def ensure_builtin_subscribers() -> None:
    """Lazily import official plugin subscriber modules once to avoid circular imports."""
    global _BUILTINS_LOADED
    if _BUILTINS_LOADED:
        return
    _BUILTINS_LOADED = True
    try:
        from . import workbench_focus  # noqa: F401
    except Exception as exc:
        logger.warning("Failed to load workbench_focus subscribers: %s", exc)
    try:
        from .multidb import task_sync  # noqa: F401
    except Exception as exc:
        logger.warning("Failed to load multidb.task_sync subscribers: %s", exc)


def emit_event(event: PluginEvent) -> dict[str, Any]:
    """Dispatch `event` synchronously to all registered subscribers with loop protection."""
    ensure_builtin_subscribers()
    chain = _SYNC_CHAIN.get()
    if event.origin and event.origin in chain:
        return {"auto_synced": [], "sync_warnings": []}

    handlers = list(_SUBSCRIBERS.get(event.name, ()))
    if not handlers:
        return {"auto_synced": [], "sync_warnings": []}

    auto_synced: list[dict[str, Any]] = []
    sync_warnings: list[dict[str, Any]] = []
    token = _SYNC_CHAIN.set((*chain, event.origin or event.name))
    try:
        for handler_id, fn in handlers:
            try:
                res = fn(event)
                if isinstance(res, dict):
                    auto_synced.append(res)
                elif isinstance(res, list):
                    auto_synced.extend(x for x in res if isinstance(x, dict))
            except Exception as exc:
                logger.warning(
                    "plugin_bus subscriber %s failed on %s (user=%s): %s",
                    handler_id,
                    event.name,
                    event.user_id,
                    exc,
                )
                sync_warnings.append(
                    {
                        "handler": handler_id,
                        "event": event.name,
                        "error": str(exc)[:200],
                    }
                )
    finally:
        _SYNC_CHAIN.reset(token)

    return {"auto_synced": auto_synced, "sync_warnings": sync_warnings}


def build_linked_context(
    *,
    auto_synced: list[dict[str, Any]] | None = None,
    linked_open_tasks: list[dict[str, Any]] | None = None,
    linked_focus_items: list[dict[str, Any]] | None = None,
    linked_projects: list[dict[str, Any]] | None = None,
    sync_warnings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return a clean, standardized `linked_context` dict for official plugin mutation responses."""
    ctx: dict[str, Any] = {
        "auto_synced": list(auto_synced or []),
    }
    if linked_open_tasks is not None:
        ctx["linked_open_tasks"] = list(linked_open_tasks)
    if linked_focus_items is not None:
        ctx["linked_focus_items"] = list(linked_focus_items)
    if linked_projects is not None:
        ctx["linked_projects"] = list(linked_projects)
    if sync_warnings:
        ctx["sync_warnings"] = list(sync_warnings)
    return ctx


def merge_bus_results(results: list[dict[str, Any]]) -> dict[str, Any]:
    auto_synced: list[dict[str, Any]] = []
    sync_warnings: list[dict[str, Any]] = []
    for item in results:
        auto_synced.extend(item.get("auto_synced") or [])
        sync_warnings.extend(item.get("sync_warnings") or [])
    return build_linked_context(
        auto_synced=auto_synced,
        sync_warnings=sync_warnings or None,
    )
