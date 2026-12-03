"""Custom user & assistant avatar upload / reset / serving endpoints.

Images are EXIF-transposed, center-cropped to a square, resized to 256x256 WebP,
and stored under `DATA_DIR/avatars/` with strict filename validation.
"""

from __future__ import annotations

import io
import re
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, ImageOps

from .auth import get_current_user
from .config import AVATARS_DIR
from .db import db_session

router = APIRouter()

_MAX_AVATAR_BYTES = 5 * 1024 * 1024  # 5 MB
_AVATAR_DIM = 256
_SAFE_AVATAR_RE = re.compile(r"^[A-Za-z0-9_-]{4,80}\.webp$")


def _safe_prefix(uid: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", uid)[:24] or "user"


def _delete_old_avatar(old_url: str) -> None:
    if not old_url or not old_url.startswith("/portal-api/avatars/"):
        return
    fname = old_url.rsplit("/", 1)[-1]
    if not _SAFE_AVATAR_RE.match(fname):
        return
    target = AVATARS_DIR / fname
    try:
        if target.is_file():
            target.unlink()
    except OSError:
        pass


def _process_avatar_bytes(raw: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(raw)) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA")
            w, h = img.size
            side = min(w, h)
            left = (w - side) // 2
            top = (h - side) // 2
            cropped = img.crop((left, top, left + side, top + side))
            resized = cropped.resize((_AVATAR_DIM, _AVATAR_DIM), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            resized.save(out, format="WEBP", quality=88, method=4)
            return out.getvalue()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="无法解析该图片，请上传 PNG/JPG/WebP 格式") from exc


@router.post("/portal-api/auth/avatar")
async def upload_avatar(
    target: Literal["user", "assistant"] = Query(default="user"),
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
) -> dict:
    raw = await file.read(_MAX_AVATAR_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="上传文件为空")
    if len(raw) > _MAX_AVATAR_BYTES:
        raise HTTPException(status_code=413, detail="头像图片不能超过 5MB")

    webp_bytes = _process_avatar_bytes(raw)
    AVATARS_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{_safe_prefix(user['id'])}_{target}_{uuid.uuid4().hex[:12]}.webp"
    dest: Path = AVATARS_DIR / filename
    dest.write_bytes(webp_bytes)

    url = f"/portal-api/avatars/{filename}"
    col = "avatar_url" if target == "user" else "assistant_avatar_url"
    old_url = str(user.get(col) or "")

    with db_session() as conn:
        conn.execute(f"UPDATE users SET {col} = ? WHERE id = ?", (url, user["id"]))

    _delete_old_avatar(old_url)
    return {
        "ok": True,
        "url": url,
        "user": {**user, col: url},
    }


@router.delete("/portal-api/auth/avatar")
def reset_avatar(
    target: Literal["user", "assistant"] = Query(default="user"),
    user: dict = Depends(get_current_user),
) -> dict:
    col = "avatar_url" if target == "user" else "assistant_avatar_url"
    old_url = str(user.get(col) or "")
    with db_session() as conn:
        conn.execute(f"UPDATE users SET {col} = '' WHERE id = ?", (user["id"],))
    _delete_old_avatar(old_url)
    return {
        "ok": True,
        "user": {**user, col: ""},
    }


@router.get("/portal-api/avatars/{filename}")
def serve_avatar(filename: str) -> FileResponse:
    if not _SAFE_AVATAR_RE.match(filename):
        raise HTTPException(status_code=400, detail="Invalid avatar filename")
    path = (AVATARS_DIR / filename).resolve()
    try:
        path.relative_to(AVATARS_DIR.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid path") from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Avatar not found")
    return FileResponse(
        path,
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
