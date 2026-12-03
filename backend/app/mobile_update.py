from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from . import config
from .edition import get_edition

router = APIRouter(prefix="/portal-api/mobile", tags=["mobile"])

_APK_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,115}\.apk$")


def _releases_dir() -> Path:
    return config.MOBILE_RELEASES_DIR


def _safe_apk_path(filename: str) -> Path | None:
    if not filename or not _APK_NAME_RE.match(filename):
        return None
    root = _releases_dir().resolve()
    candidate = (root / filename).resolve()
    if candidate.parent != root or not candidate.is_file():
        return None
    return candidate


def _normalize_notes(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()][:12]
    if isinstance(raw, str) and raw.strip():
        return [line.strip() for line in raw.splitlines() if line.strip()][:12]
    return []


@router.get("/latest")
def get_latest_mobile_release() -> dict[str, Any]:
    """Return latest Android APK metadata for the active edition (zero auth required)."""
    ed = get_edition()
    meta_path = _releases_dir() / "latest.json"
    if not meta_path.is_file():
        return {"available": False, "edition": ed.id}

    try:
        raw = json.loads(meta_path.read_text(encoding="utf-8-sig"))
    except Exception:
        return {"available": False, "edition": ed.id}

    if not isinstance(raw, dict):
        return {"available": False, "edition": ed.id}

    meta_edition = str(raw.get("edition") or "").strip().lower()
    if meta_edition and meta_edition != ed.id:
        return {"available": False, "edition": ed.id}

    filename = str(raw.get("filename") or "").strip()
    apk_path = _safe_apk_path(filename)
    if apk_path is None:
        return {"available": False, "edition": ed.id}

    try:
        version_code = int(raw.get("version_code") or 0)
    except (TypeError, ValueError):
        version_code = 0
    version_name = str(raw.get("version_name") or "").strip()
    if version_code <= 0 or not version_name:
        return {"available": False, "edition": ed.id}

    try:
        min_supported_code = int(raw.get("min_supported_code") or 0)
    except (TypeError, ValueError):
        min_supported_code = 0

    return {
        "available": True,
        "edition": ed.id,
        "version_name": version_name,
        "version_code": version_code,
        "min_supported_code": max(0, min_supported_code),
        "release_notes": _normalize_notes(raw.get("release_notes")),
        "sha256": str(raw.get("sha256") or "").strip().lower(),
        "size_bytes": apk_path.stat().st_size,
        "filename": filename,
        "apk_url": f"/portal-api/mobile/apk/{filename}",
        "published_at": str(raw.get("published_at") or "").strip(),
    }


@router.get("/apk/{filename}")
def download_mobile_apk(filename: str) -> FileResponse:
    """Stream a published signed APK from the server's isolated mobile-releases directory."""
    if not _APK_NAME_RE.match(filename or ""):
        raise HTTPException(status_code=400, detail="Invalid APK filename")
    apk_path = _safe_apk_path(filename)
    if apk_path is None:
        raise HTTPException(status_code=404, detail="APK release not found")

    return FileResponse(
        path=apk_path,
        media_type="application/vnd.android.package-archive",
        filename=filename,
        headers={"Cache-Control": "public, max-age=3600"},
    )
