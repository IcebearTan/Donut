"""DeepSeek API balance checker with TTL caching for Donut companion alerts."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import httpx

BALANCE_TTL_SEC = 300.0
FORCE_REFRESH_MIN_GAP_SEC = 10.0
STALE_FALLBACK_MAX_SEC = 1800.0
BALANCE_FETCH_TIMEOUT_SEC = 3.5
DEFAULT_LOW_BALANCE_CNY = 5.0
DEFAULT_LOW_BALANCE_USD = 1.0
DEEPSEEK_TOPUP_URL = "https://platform.deepseek.com/top_up"

_BALANCE_CACHE: tuple[float, Optional[dict[str, Any]]] | None = None


def clear_balance_cache() -> None:
    """Clear cached DeepSeek balance (primarily for tests)."""
    global _BALANCE_CACHE
    _BALANCE_CACHE = None


def _low_balance_threshold(currency: str) -> float:
    cur = (currency or "CNY").upper()
    if cur == "USD":
        raw = os.environ.get("PORTAL_DEEPSEEK_LOW_BALANCE_USD", "").strip()
        try:
            return max(0.0, float(raw)) if raw else DEFAULT_LOW_BALANCE_USD
        except ValueError:
            return DEFAULT_LOW_BALANCE_USD
    raw = os.environ.get("PORTAL_DEEPSEEK_LOW_BALANCE_CNY", "").strip()
    try:
        return max(0.0, float(raw)) if raw else DEFAULT_LOW_BALANCE_CNY
    except ValueError:
        return DEFAULT_LOW_BALANCE_CNY


def _resolve_secret(raw_val: str, oc_dir: Path, cfg_data: dict[str, Any]) -> str:
    val = (raw_val or "").strip()
    m = re.fullmatch(r"\$\{([A-Za-z0-9_]+)\}", val)
    if not m:
        return val
    var = m.group(1)
    if os.environ.get(var):
        return os.environ[var].strip()
    env_block = cfg_data.get("env")
    if isinstance(env_block, dict) and env_block.get(var):
        return str(env_block[var]).strip()
    dotenv = oc_dir / ".env"
    if dotenv.exists():
        try:
            for line in dotenv.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k.strip() == var:
                    return v.strip().strip('"').strip("'")
        except Exception:
            pass
    return ""


def _load_deepseek_credentials() -> Optional[tuple[str, str]]:
    """Return (balance_endpoint_url, api_key) if DeepSeek official provider is configured."""
    oc_dir = Path(os.environ.get("OPENCLAW_HOME", str(Path.home()))) / ".openclaw"
    oc_cfg = oc_dir / "openclaw.json"
    if not oc_cfg.exists():
        return None
    try:
        data = json.loads(oc_cfg.read_text(encoding="utf-8"))
        providers = data.get("models", {}).get("providers", {})
        if not isinstance(providers, dict):
            return None
        ds = providers.get("deepseek")
        if not isinstance(ds, dict):
            return None
        raw_base = str(ds.get("baseUrl") or "https://api.deepseek.com").strip()
        api_key = _resolve_secret(str(ds.get("apiKey") or ""), oc_dir, data)
        if not api_key:
            return None
        parsed = urlparse(raw_base)
        host = (parsed.hostname or "").lower()
        if host and "deepseek.com" not in host:
            # Skip non-DeepSeek proxy endpoints that do not implement /user/balance
            return None
        origin = f"{parsed.scheme or 'https'}://{parsed.netloc or 'api.deepseek.com'}"
        return f"{origin}/user/balance", api_key
    except Exception:
        return None


def parse_deepseek_balance_payload(
    payload: dict[str, Any], *, checked_at_ms: Optional[int] = None
) -> Optional[dict[str, Any]]:
    """Normalize DeepSeek `/user/balance` JSON into a compact UI-ready status object."""
    if not isinstance(payload, dict):
        return None
    infos = payload.get("balance_infos")
    if not isinstance(infos, list) or not infos:
        return None

    chosen: Optional[dict[str, Any]] = None
    for item in infos:
        if isinstance(item, dict) and str(item.get("currency") or "").upper() == "CNY":
            chosen = item
            break
    if chosen is None:
        first = infos[0]
        if not isinstance(first, dict):
            return None
        chosen = first

    def _to_float(val: Any) -> float:
        try:
            return round(float(val), 2)
        except (TypeError, ValueError):
            return 0.0

    currency = str(chosen.get("currency") or "CNY").upper()
    total = _to_float(chosen.get("total_balance"))
    granted = _to_float(chosen.get("granted_balance"))
    topped_up = _to_float(chosen.get("topped_up_balance"))
    is_available = bool(payload.get("is_available", total > 0))
    threshold = _low_balance_threshold(currency)
    is_low = (not is_available) or (total < threshold)

    return {
        "provider": "deepseek",
        "currency": currency,
        "total_balance": total,
        "granted_balance": granted,
        "topped_up_balance": topped_up,
        "is_available": is_available,
        "threshold": threshold,
        "is_low": is_low,
        "checked_at": checked_at_ms if checked_at_ms is not None else int(time.time() * 1000),
        "topup_url": DEEPSEEK_TOPUP_URL,
    }


async def _fetch_balance_json(url: str, api_key: str) -> Optional[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=BALANCE_FETCH_TIMEOUT_SEC) as client:
        resp = await client.get(
            url,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        return data if isinstance(data, dict) else None


async def get_deepseek_balance(*, force_refresh: bool = False) -> Optional[dict[str, Any]]:
    """Fetch cached DeepSeek API balance. Never raises; returns None if unavailable."""
    global _BALANCE_CACHE
    now = time.monotonic()
    if _BALANCE_CACHE is not None:
        age = now - _BALANCE_CACHE[0]
        if not force_refresh and age < BALANCE_TTL_SEC:
            return _BALANCE_CACHE[1]
        if force_refresh and age < FORCE_REFRESH_MIN_GAP_SEC:
            return _BALANCE_CACHE[1]

    creds = _load_deepseek_credentials()
    if not creds:
        _BALANCE_CACHE = (now, None)
        return None

    url, api_key = creds
    try:
        raw = await _fetch_balance_json(url, api_key)
        parsed = parse_deepseek_balance_payload(raw) if raw else None
        if parsed is not None:
            _BALANCE_CACHE = (now, parsed)
            return parsed
    except Exception:
        pass

    # On transient network failure, serve recent stale balance if still fresh enough
    if _BALANCE_CACHE is not None and _BALANCE_CACHE[1] is not None:
        if (now - _BALANCE_CACHE[0]) < STALE_FALLBACK_MAX_SEC:
            return _BALANCE_CACHE[1]
    return None
