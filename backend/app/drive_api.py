"""FastAPI router for Google Drive-style Folder & Share APIs (Admin + Public).

- Admin endpoints (`/api/drive/...`): require_admin
- Public endpoints (`/api/public/drive/{token}...`): no admin login required
- Redirect alias: `GET /share/folder/{token}` -> 302 `/d/{token}`
"""
from __future__ import annotations

import hmac
import html
import logging
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from . import (
    audit,
    docx_preview,
    drive,
    markdown_preview,
    security_utils,
    service_keys,
    storage_drive,
    verify,
    xlsx_preview,
)
from .auth import CurrentUser, authenticate_loopback_bearer, require_admin, require_user
from .config import Settings, get_settings
from .db import (
    Customer,
    Document,
    Folder,
    FolderAccessLog,
    FolderItem,
    FolderShare,
    ServiceApiKey,
    get_session,
)
from .security import verify_password

logger = logging.getLogger("ksp.drive.api")

router = APIRouter(tags=["drive"])


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------
class FolderCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    parent_id: int | None = None
    customer_id: int | None = None
    order_id: int | None = None
    customer_name: str = ""
    project_code: str = ""
    description: str = ""
    cover_meta: dict[str, Any] | None = None
    sort_order: int = 0
    preset: str = ""  # "" | "solar_handover"


class FolderPatchIn(BaseModel):
    name: str | None = None
    parent_id: int | None = None
    move_to_root: bool = False
    customer_id: int | None = None
    clear_customer: bool = False
    order_id: int | None = None
    customer_name: str | None = None
    project_code: str | None = None
    description: str | None = None
    cover_meta: dict[str, Any] | None = None
    sort_order: int | None = None
    is_archived: bool | None = None


class AttachDocumentsIn(BaseModel):
    document_ids: list[int] = Field(default_factory=list)
    section_tag: str = ""


class ChunkedUploadInitIn(BaseModel):
    folder_id: int
    filename: str = Field(..., min_length=1, max_length=255)
    file_size: int = Field(..., gt=0)
    mime_type: str = ""
    chunk_size: int | None = None
    total_chunks: int | None = None
    section_tag: str = ""
    note: str = ""
    display_name: str = ""


class ChunkedUploadCompleteIn(BaseModel):
    sha256: str = ""
    display_name: str | None = None
    section_tag: str | None = None
    note: str | None = None


class ItemPatchIn(BaseModel):
    display_name: str | None = None
    folder_id: int | None = None
    section_tag: str | None = None
    note: str | None = None
    sort_order: int | None = None
    is_pinned: bool | None = None
    media_meta: dict[str, Any] | None = None


class FolderReorderIn(BaseModel):
    item_ids: list[int] | None = None
    subfolder_ids: list[int] | None = None


class ShareCreateIn(BaseModel):
    label: str = ""
    passcode: str = ""
    permission: str = "view_download"  # view_only | view_download
    allow_zip_download: bool = True
    allow_neac_verify: bool = True
    include_subfolders: bool = True
    notify_telegram: bool = True
    expires_days: int | None = None
    expires_at: str | None = None
    max_views: int | None = None


class SharePatchIn(BaseModel):
    label: str | None = None
    passcode: str | None = None
    clear_passcode: bool = False
    permission: str | None = None
    allow_zip_download: bool | None = None
    allow_neac_verify: bool | None = None
    include_subfolders: bool | None = None
    notify_telegram: bool | None = None
    expires_days: int | None = None
    expires_at: str | None = None
    clear_expiry: bool = False
    max_views: int | None = None
    clear_max_views: bool = False
    revoked: bool | None = None


class PublicUnlockIn(BaseModel):
    passcode: str = Field(..., min_length=1, max_length=64)


class PublicTelemetryIn(BaseModel):
    nonce: str = ""
    action: str = "folder_open"
    item_id: int | None = None
    ip: str = ""
    city: str = ""
    region: str = ""
    isp: str = ""
    country_code: str = ""
    device_type: str = ""
    fingerprint: str = ""


# ---------------------------------------------------------------------------
# Shared Helpers
# ---------------------------------------------------------------------------
def _audit(db: Session, user: CurrentUser, action: str, target: str = "", detail: str = "") -> None:
    audit.record(db, user.username, user.role, user.ip, action, target, detail)


def _inject_viewer_nonce(html_out: str, csp_nonce: str) -> str:
    if not csp_nonce or not html_out:
        return html_out
    idx = html_out.rfind("<script>")
    if idx == -1:
        return html_out
    safe_nonce = html.escape(csp_nonce, quote=True)
    return html_out[:idx] + f'<script nonce="{safe_nonce}">' + html_out[idx + len("<script>"):]


@dataclass(frozen=True)
class DriveReadPrincipal:
    """Authenticated principal for read-only Drive endpoints.

    `allowed_folder_ids` is None for admin / loopback / unrestricted `drive:read` keys,
    or a frozenset of permitted root folder IDs (fail-closed subtree isolation).
    """

    user: CurrentUser
    allowed_folder_ids: frozenset[int] | None = None
    is_service_key: bool = False


def require_drive_read_access(
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
) -> DriveReadPrincipal:
    """Allow scoped `drive:read` Service API Key, loopback admin token, or Admin user."""
    ip = request.client.host if request.client else ""
    svc = service_keys.authenticate_service_key(request, db, "drive:read")
    if svc is not None:
        parsed_allowed = service_keys.parse_allowed_folder_ids(svc.allowed_folder_ids)
        allowed_set = frozenset(parsed_allowed) if parsed_allowed is not None else None
        return DriveReadPrincipal(
            user=CurrentUser(
                id=0,
                username=f"svc:{svc.name}#{svc.id}",
                role="service",
                customer_id=None,
                training_access=False,
                ip=ip,
            ),
            allowed_folder_ids=allowed_set,
            is_service_key=True,
        )

    raw_svc = service_keys.extract_service_key(request)
    if raw_svc:
        digest = service_keys.hash_service_key(raw_svc)
        existing_row = db.scalar(
            select(ServiceApiKey).where(
                ServiceApiKey.key_hash == digest,
                ServiceApiKey.is_active.is_(True),
                ServiceApiKey.revoked_at.is_(None),
            )
        )
        if existing_row is not None and hmac.compare_digest(existing_row.key_hash, digest):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Service key không có quyền drive:read",
            )
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Service key không hợp lệ hoặc đã bị thu hồi",
        )

    lb_user = authenticate_loopback_bearer(request, db)
    if lb_user is not None:
        return DriveReadPrincipal(user=lb_user, allowed_folder_ids=None, is_service_key=False)

    user = require_user(request=request, settings=settings, db=db)
    if not user.is_admin:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Chỉ admin mới có quyền truy cập thư mục KSP Drive",
        )
    return DriveReadPrincipal(user=user, allowed_folder_ids=None, is_service_key=False)


def _compute_allowed_subtree_ids(db: Session, allowed_roots: frozenset[int]) -> set[int]:
    """Compute allowed root folder IDs + all recursive descendants via parent_id."""
    if not allowed_roots:
        return set()
    rows = db.execute(select(Folder.id, Folder.parent_id)).all()
    existing_ids: set[int] = set()
    children_map: dict[int, list[int]] = {}
    for fid, pid in rows:
        existing_ids.add(fid)
        if pid is not None:
            children_map.setdefault(pid, []).append(fid)

    allowed: set[int] = set()
    queue: deque[int] = deque()
    for root_id in allowed_roots:
        if root_id in existing_ids and root_id not in allowed:
            allowed.add(root_id)
            queue.append(root_id)

    while queue:
        cur = queue.popleft()
        for child_id in children_map.get(cur, ()):
            if child_id not in allowed:
                allowed.add(child_id)
                queue.append(child_id)
    return allowed


def _assert_folder_read_allowed(
    db: Session,
    folder_id: int,
    principal: DriveReadPrincipal,
) -> set[int] | None:
    """Fail-closed subtree gate: returns None if unrestricted, or allowed_ids set.

    Raises 403 BEFORE querying folder existence when folder_id is outside the key's
    allowed subtree (preventing folder ID enumeration across private folders).
    """
    if principal.allowed_folder_ids is None:
        return None
    allowed_ids = _compute_allowed_subtree_ids(db, principal.allowed_folder_ids)
    if folder_id not in allowed_ids:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Service key không có quyền truy cập thư mục này",
        )
    return allowed_ids


def _find_breadcrumb_stop_id(
    db: Session,
    folder: Folder,
    allowed_roots: frozenset[int] | None,
) -> int | None:
    """Find the highest allowed root ancestor for `folder` so breadcrumbs never leak parents outside scope."""
    if allowed_roots is None:
        return None
    cur: Folder | None = folder
    matched_root: int | None = None
    seen: set[int] = set()
    while cur is not None and cur.id not in seen:
        seen.add(cur.id)
        if cur.id in allowed_roots:
            matched_root = cur.id
        if cur.parent_id is None:
            break
        cur = db.get(Folder, cur.parent_id)
    return matched_root if matched_root is not None else folder.id


def _render_folder_detail(
    db: Session,
    folder: Folder,
    settings: Settings,
    *,
    breadcrumb_stop_id: int | None = None,
) -> dict[str, Any]:
    stats_map = drive.compute_stats_for_roots(db, {folder.root_id})
    thumbs_map = drive.compute_folder_preview_thumbs(
        db, {folder.root_id}, public_token=None, limit=4
    )
    subfolders = list(
        db.scalars(
            select(Folder)
            .where(Folder.parent_id == folder.id, Folder.is_archived.is_(False))
            .order_by(Folder.sort_order.asc(), Folder.name.asc(), Folder.id.asc())
        ).all()
    )
    items = list(
        db.scalars(
            select(FolderItem)
            .where(FolderItem.folder_id == folder.id)
            .order_by(FolderItem.is_pinned.desc(), FolderItem.sort_order.asc(), FolderItem.id.asc())
        ).all()
    )
    shares = list(
        db.scalars(
            select(FolderShare)
            .where(FolderShare.folder_id == folder.id)
            .order_by(FolderShare.revoked.asc(), FolderShare.created_at.desc(), FolderShare.id.desc())
        ).all()
    )
    return {
        "folder": drive.serialize_folder_summary(
            folder, stats_map.get(folder.id), preview_thumbs=thumbs_map.get(folder.id)
        ),
        "breadcrumbs": drive.build_breadcrumbs(
            db, folder, stop_at_folder_id=breadcrumb_stop_id
        ),
        "subfolders": [
            drive.serialize_folder_summary(
                sf, stats_map.get(sf.id), preview_thumbs=thumbs_map.get(sf.id)
            )
            for sf in subfolders
        ],
        "items": [drive.serialize_item(it) for it in items],
        "shares": [drive.serialize_share(sh, settings) for sh in shares],
    }


def _build_folder_sibling_media(
    db: Session,
    folder_id: int,
    *,
    public_token: str | None = None,
    allow_download: bool = True,
) -> dict[str, dict[str, str]]:
    """Map sibling filenames in a folder to inline view/download URLs for Markdown links."""
    sibs = list(db.scalars(select(FolderItem).where(FolderItem.folder_id == folder_id)).all())
    tok_q = quote(public_token, safe="") if public_token else ""
    mapping: dict[str, dict[str, str]] = {}
    for sib in sibs:
        if public_token:
            view_u = f"/api/public/drive/{tok_q}/items/{sib.id}/view"
            dl_u = f"/api/public/drive/{tok_q}/items/{sib.id}/download" if allow_download else ""
        else:
            view_u = f"/api/drive/items/{sib.id}/file"
            dl_u = f"/api/drive/items/{sib.id}/file?download=1"
        entry = {
            "url": view_u,
            "download_url": dl_u,
            "ext": (sib.file_ext or "").lower(),
            "name": sib.display_name or sib.original_filename or "",
        }
        for raw_key in (sib.original_filename, sib.display_name):
            key = (raw_key or "").strip().lower()
            if key and key not in mapping:
                mapping[key] = entry
    return mapping


def _serve_item_file_or_preview(
    request: Request,
    item: FolderItem,
    *,
    download: bool = False,
    format_param: str = "",
    download_url: str,
    pdf_url: str,
    sibling_media: dict[str, dict[str, str]] | None = None,
    folder_url: str = "",
) -> Response:
    resolved = drive.resolve_item_physical_file(item)
    if not resolved:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tệp vật lý không tồn tại")
    fpath, ext, dl_name = resolved
    fmt = (format_param or "").strip().lower()
    csp_nonce = getattr(request.state, "csp_nonce", "")

    if download:
        return FileResponse(
            fpath,
            media_type=storage_drive.mime_for_ext(ext),
            headers={
                "Content-Disposition": security_utils.safe_content_disposition(
                    dl_name, disposition="attachment"
                ),
                "Accept-Ranges": "bytes",
                "X-Accel-Buffering": "no",
            },
        )

    # Office / Markdown inline preview (or PDF export) — cap in-memory read at 25 MB
    _max_preview_bytes = 25 * 1024 * 1024
    file_size = fpath.stat().st_size if fpath.is_file() else 0
    if ext == ".docx" and file_size <= _max_preview_bytes:
        raw = fpath.read_bytes()
        if docx_preview.is_valid_docx(raw):
            try:
                if fmt == "pdf":
                    pdf_bytes = docx_preview.render_docx_to_pdf_bytes(raw, title=dl_name)
                    pdf_name = Path(dl_name).stem + ".pdf"
                    return Response(
                        content=pdf_bytes,
                        media_type="application/pdf",
                        headers={
                            "Content-Disposition": security_utils.safe_content_disposition(
                                pdf_name, disposition="inline"
                            )
                        },
                    )
                html_out = docx_preview.render_docx_preview_html(
                    raw, title=dl_name, download_url=download_url, pdf_url=pdf_url
                )
                return HTMLResponse(content=_inject_viewer_nonce(html_out, csp_nonce))
            except Exception:
                logger.warning("DOCX preview fallback to file download for item %s", item.id, exc_info=True)

    if ext in {".xlsx", ".xls"} and file_size <= _max_preview_bytes:
        raw = fpath.read_bytes()
        if xlsx_preview.is_valid_xlsx(raw):
            try:
                if fmt == "pdf":
                    pdf_bytes = xlsx_preview.render_xlsx_to_pdf_bytes(raw, title=dl_name)
                    pdf_name = Path(dl_name).stem + ".pdf"
                    return Response(
                        content=pdf_bytes,
                        media_type="application/pdf",
                        headers={
                            "Content-Disposition": security_utils.safe_content_disposition(
                                pdf_name, disposition="inline"
                            )
                        },
                    )
                html_out = xlsx_preview.render_xlsx_preview_html(
                    raw, title=dl_name, download_url=download_url, pdf_url=pdf_url
                )
                return HTMLResponse(content=_inject_viewer_nonce(html_out, csp_nonce))
            except Exception:
                logger.warning("XLSX preview fallback to file download for item %s", item.id, exc_info=True)

    if ext == ".md" and file_size <= _max_preview_bytes:
        raw = fpath.read_bytes()
        if markdown_preview.is_valid_markdown(raw, dl_name):
            try:
                if fmt == "pdf":
                    pdf_bytes = markdown_preview.render_markdown_to_pdf_bytes(raw, title=dl_name)
                    pdf_name = Path(dl_name).stem + ".pdf"
                    return Response(
                        content=pdf_bytes,
                        media_type="application/pdf",
                        headers={
                            "Content-Disposition": security_utils.safe_content_disposition(
                                pdf_name, disposition="inline"
                            )
                        },
                    )
                html_out = markdown_preview.render_markdown_preview_html(
                    raw,
                    title=dl_name,
                    download_url=download_url,
                    pdf_url=pdf_url,
                    csp_nonce=csp_nonce,
                    sibling_media=sibling_media,
                    folder_url=folder_url,
                )
                return HTMLResponse(content=html_out)
            except Exception:
                logger.warning("Markdown preview fallback to file download for item %s", item.id, exc_info=True)

    # Inline media (PDF, images, MP4) via Starlette FileResponse (native HTTP Range 206 support)
    mime = storage_drive.mime_for_ext(ext)
    is_inline_safe = ext in {".pdf", ".mp4"} or ext in storage_drive.IMAGE_EXTS
    disp_mode = "inline" if is_inline_safe else "attachment"
    headers = {
        "Content-Disposition": security_utils.safe_content_disposition(
            dl_name, disposition=disp_mode
        ),
        "Accept-Ranges": "bytes",
        "X-Accel-Buffering": "no",
    }
    if ext in storage_drive.IMAGE_EXTS:
        headers["Cache-Control"] = "private, max-age=3600"
    return FileResponse(fpath, media_type=mime, headers=headers)


def _thumb_response(
    tp: Path,
    *,
    thumb_key: str,
    size: str,
    request: Request | None,
) -> Response:
    etag = f'"{thumb_key}-{size}"'
    has_version = bool(request and request.query_params.get("v"))
    cache_ctrl = "private, max-age=604800, immutable" if has_version else "private, max-age=86400"
    if request is not None:
        raw_inm = (request.headers.get("if-none-match") or "").strip()
        if raw_inm and (
            raw_inm == etag
            or any(tag.strip().removeprefix("W/") == etag for tag in raw_inm.split(","))
        ):
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={"ETag": etag, "Cache-Control": cache_ctrl},
            )
    return FileResponse(
        tp,
        media_type="image/webp",
        headers={"ETag": etag, "Cache-Control": cache_ctrl},
    )


def _serve_item_thumb(
    item: FolderItem,
    *,
    request: Request | None = None,
    size: str = "sm",
) -> Response:
    tp: Path | None = None
    if size == "md":
        if item.thumb_doc_id:
            tp = storage_drive.find_preview_path(item.thumb_doc_id)
        if tp is None:
            resolved = drive.resolve_item_physical_file(item)
            if resolved:
                fpath, ext, _ = resolved
                if ext in storage_drive.IMAGE_EXTS:
                    tp = storage_drive.ensure_preview_for_existing_image(
                        fpath, f"{item.id}:{fpath.name}", thumb_doc_id=item.thumb_doc_id
                    )
        if tp is not None:
            return _thumb_response(
                tp, thumb_key=item.thumb_doc_id or tp.stem, size="md", request=request
            )

    if item.thumb_doc_id:
        tp = storage_drive.find_thumb_path(item.thumb_doc_id)
        if tp:
            return _thumb_response(tp, thumb_key=item.thumb_doc_id, size="sm", request=request)
    resolved = drive.resolve_item_physical_file(item)
    if resolved:
        fpath, ext, _ = resolved
        if ext in storage_drive.IMAGE_EXTS:
            tp = storage_drive.ensure_thumbnail_for_existing_image(
                fpath, f"{item.id}:{fpath.name}"
            )
            if tp:
                return _thumb_response(tp, thumb_key=tp.stem, size="sm", request=request)
        elif ext == ".mp4":
            tp = storage_drive.ensure_video_poster_thumbnail(
                fpath, f"{item.id}:{fpath.name}"
            )
            if tp:
                return _thumb_response(tp, thumb_key=tp.stem, size="sm", request=request)
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có ảnh thu nhỏ cho tệp này")


# ---------------------------------------------------------------------------
# Redirect Alias: /share/folder/{token} -> /d/{token}
# ---------------------------------------------------------------------------
@router.get("/share/folder/{token}")
def redirect_legacy_folder_share(token: str):
    return RedirectResponse(url=f"/d/{quote(token, safe='')}", status_code=302)


# ---------------------------------------------------------------------------
# ADMIN ENDPOINTS (/api/drive/...)
# ---------------------------------------------------------------------------
@router.get("/api/drive/folders")
def admin_list_folders(
    parent_id: int | None = Query(default=None),
    customer_id: int | None = Query(default=None),
    search: str = Query(default=""),
    archived: bool = Query(default=False),
    all: bool = Query(default=False),
    principal: DriveReadPrincipal = Depends(require_drive_read_access),
    db: Session = Depends(get_session),
):
    allowed_ids: set[int] | None = None
    allowed_top_roots: set[int] | None = None
    if principal.allowed_folder_ids is not None:
        allowed_ids = _compute_allowed_subtree_ids(db, principal.allowed_folder_ids)
        if parent_id is not None and parent_id not in allowed_ids:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Service key không có quyền truy cập thư mục này",
            )
        if not allowed_ids:
            return {
                "items": [],
                "total": 0,
                "kpi": {
                    "total_folders": 0,
                    "total_items": 0,
                    "signed_pdfs": 0,
                    "images": 0,
                    "videos": 0,
                    "total_bytes": 0,
                    "active_shares": 0,
                    "views_7d": 0,
                },
            }
        allowed_root_rows = list(
            db.scalars(
                select(Folder).where(Folder.id.in_(principal.allowed_folder_ids & allowed_ids))
            ).all()
        )
        allowed_top_roots = {
            f.id for f in allowed_root_rows if f.parent_id is None or f.parent_id not in allowed_ids
        }

    q = select(Folder).where(Folder.is_archived.is_(archived))
    if allowed_ids is not None:
        q = q.where(Folder.id.in_(allowed_ids))
    if customer_id is not None:
        q = q.where(Folder.customer_id == customer_id)

    clean_search = (search or "").strip()
    if clean_search:
        like = f"%{clean_search}%"
        q = q.where(
            Folder.name.ilike(like)
            | Folder.customer_name.ilike(like)
            | Folder.project_code.ilike(like)
            | Folder.description.ilike(like)
        )
    elif parent_id is not None:
        q = q.where(Folder.parent_id == parent_id)
    elif not all:
        if allowed_top_roots is not None:
            q = q.where(Folder.id.in_(allowed_top_roots))
        else:
            q = q.where(Folder.parent_id.is_(None))

    folders = list(
        db.scalars(
            q.order_by(Folder.sort_order.asc(), Folder.updated_at.desc(), Folder.id.desc())
        ).all()
    )

    root_ids = {f.root_id for f in folders if f.root_id}
    # Compute KPI strictly within principal's permitted scope (0 cross-folder KPI leaks)
    if allowed_top_roots is not None:
        kpi_q = select(Folder).where(
            Folder.id.in_(allowed_top_roots), Folder.is_archived.is_(False)
        )
    else:
        kpi_q = select(Folder).where(Folder.parent_id.is_(None), Folder.is_archived.is_(False))
    if customer_id is not None:
        kpi_q = kpi_q.where(Folder.customer_id == customer_id)
    all_active_roots = list(db.scalars(kpi_q).all())
    kpi_root_ids = root_ids | {f.root_id for f in all_active_roots if f.root_id}
    stats_map = drive.compute_stats_for_roots(db, kpi_root_ids)

    kpi = {
        "total_folders": len(all_active_roots),
        "total_items": 0,
        "signed_pdfs": 0,
        "images": 0,
        "videos": 0,
        "total_bytes": 0,
        "active_shares": 0,
        "views_7d": 0,
    }
    for rf in all_active_roots:
        st = stats_map.get(rf.id, drive.empty_stats())
        kpi["total_items"] += st["total_items"]
        kpi["signed_pdfs"] += st["signed_pdfs"]
        kpi["images"] += st["images"]
        kpi["videos"] += st["videos"]
        kpi["total_bytes"] += st["total_bytes"]
        kpi["active_shares"] += st["active_shares"]
        kpi["views_7d"] += st["views_7d"]

    items = [drive.serialize_folder_summary(f, stats_map.get(f.id)) for f in folders]
    return {"items": items, "total": len(items), "kpi": kpi}


@router.get("/api/drive/tree")
def admin_full_tree(
    customer_id: int | None = Query(default=None),
    archived: bool = Query(default=False),
    principal: DriveReadPrincipal = Depends(require_drive_read_access),
    db: Session = Depends(get_session),
):
    if principal.allowed_folder_ids is not None:
        allowed_ids = _compute_allowed_subtree_ids(db, principal.allowed_folder_ids)
        if not allowed_ids:
            return {"items": []}
        cand_roots = list(
            db.scalars(
                select(Folder).where(
                    Folder.id.in_(principal.allowed_folder_ids & allowed_ids),
                    Folder.is_archived.is_(archived),
                )
            ).all()
        )
        top_ids = {
            f.id for f in cand_roots if f.parent_id is None or f.parent_id not in allowed_ids
        }
        if not top_ids:
            return {"items": []}
        q = select(Folder).where(Folder.id.in_(top_ids), Folder.is_archived.is_(archived))
    else:
        q = select(Folder).where(Folder.parent_id.is_(None), Folder.is_archived.is_(archived))
    if customer_id is not None:
        q = q.where(Folder.customer_id == customer_id)
    roots = list(
        db.scalars(q.order_by(Folder.sort_order.asc(), Folder.name.asc(), Folder.id.asc())).all()
    )
    return {
        "items": [drive.build_folder_tree_node(db, rf, include_archived=archived) for rf in roots]
    }


@router.post("/api/drive/folders")
def admin_create_folder(
    body: FolderCreateIn,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    folder = drive.create_folder_with_optional_preset(
        db,
        name=body.name,
        parent_id=body.parent_id,
        customer_id=body.customer_id,
        order_id=body.order_id,
        customer_name=body.customer_name,
        project_code=body.project_code,
        description=body.description,
        cover_meta=body.cover_meta,
        sort_order=body.sort_order,
        preset=body.preset,
        created_by=user.id,
    )
    _audit(db, user, "drive_folder_create", folder.name, f"id={folder.id} preset={body.preset or '-'}")
    return _render_folder_detail(db, folder, settings)


@router.get("/api/drive/folders/{folder_id}")
def admin_get_folder(
    folder_id: int,
    principal: DriveReadPrincipal = Depends(require_drive_read_access),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    _assert_folder_read_allowed(db, folder_id, principal)
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")
    stop_id = _find_breadcrumb_stop_id(db, folder, principal.allowed_folder_ids)
    return _render_folder_detail(db, folder, settings, breadcrumb_stop_id=stop_id)


@router.get("/api/drive/folders/{folder_id}/tree")
def admin_get_folder_tree(
    folder_id: int,
    principal: DriveReadPrincipal = Depends(require_drive_read_access),
    db: Session = Depends(get_session),
):
    _assert_folder_read_allowed(db, folder_id, principal)
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")
    return drive.build_folder_tree_node(db, folder, include_archived=folder.is_archived)


@router.get("/api/drive/folders/{folder_id}/album")
def admin_get_folder_album(
    folder_id: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    folder = db.get(Folder, folder_id)
    if not folder or folder.is_archived:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")
    root = db.get(Folder, folder.root_id) or folder
    payload = drive.collect_album_payload(
        db,
        root_folder=root,
        target_folder=folder,
        include_subfolders=True,
        public_token=None,
        allow_download=True,
        allow_neac_verify=False,
    )
    thumbs_map = payload.pop("preview_thumbs", {})
    return {
        "root_folder": drive.serialize_folder_summary(
            root, payload["root_stats"], preview_thumbs=thumbs_map.get(root.id)
        ),
        "folder": drive.serialize_folder_summary(
            folder, payload["stats"], preview_thumbs=thumbs_map.get(folder.id)
        ),
        **payload,
    }


@router.patch("/api/drive/folders/{folder_id}")
def admin_patch_folder(
    folder_id: int,
    body: FolderPatchIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")

    target_parent_changed = False
    new_parent_id = folder.parent_id
    new_parent: Folder | None = None

    if body.move_to_root:
        if folder.parent_id is not None:
            target_parent_changed = True
            new_parent_id = None
    elif body.parent_id is not None and body.parent_id != folder.parent_id:
        new_parent = drive.validate_folder_move(db, folder, body.parent_id)
        target_parent_changed = True
        new_parent_id = body.parent_id

    if body.name is not None:
        clean_name = body.name.strip()
        if not clean_name:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Tên thư mục không được để trống")
        folder.name = clean_name[:255]

    if target_parent_changed or body.name is not None:
        folder.slug = drive.unique_slug(
            db, folder.name, new_parent_id, exclude_folder_id=folder.id
        )

    if target_parent_changed:
        subtree = drive.get_subtree_folders(db, folder)
        folder.parent_id = new_parent_id
        new_root_id = folder.id if new_parent is None else new_parent.root_id
        for node in subtree:
            node.root_id = new_root_id

    if body.clear_customer:
        folder.customer_id = None
    elif body.customer_id is not None:
        cust = db.get(Customer, body.customer_id)
        if not cust:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy khách hàng")
        folder.customer_id = cust.id
        if body.customer_name is None and not folder.customer_name:
            folder.customer_name = cust.name

    if body.order_id is not None:
        folder.order_id = body.order_id
    if body.customer_name is not None:
        folder.customer_name = body.customer_name.strip()[:255]
    if body.project_code is not None:
        folder.project_code = body.project_code.strip()[:80]
    if body.description is not None:
        folder.description = body.description.strip()
    if body.cover_meta is not None:
        folder.cover_meta = drive.dump_json_dict(body.cover_meta)
    if body.sort_order is not None:
        folder.sort_order = int(body.sort_order)
    if body.is_archived is not None:
        folder.is_archived = bool(body.is_archived)

    folder.updated_at = drive.utc_now()
    db.commit()
    db.refresh(folder)
    _audit(db, user, "drive_folder_update", folder.name, f"id={folder.id}")
    stats_map = drive.compute_stats_for_roots(db, {folder.root_id})
    return drive.serialize_folder_summary(folder, stats_map.get(folder.id))


@router.delete("/api/drive/folders/{folder_id}")
def admin_delete_folder(
    folder_id: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")
    fname = folder.name
    removed_items, gc_assets = drive.delete_folder_cascade(db, folder)
    _audit(
        db,
        user,
        "drive_folder_delete",
        fname,
        f"id={folder_id} items={removed_items} gc={gc_assets}",
    )
    return {
        "ok": True,
        "deleted_folder_id": folder_id,
        "removed_items": removed_items,
        "gc_assets": gc_assets,
    }


@router.post("/api/drive/folders/{folder_id}/attach-documents")
def admin_attach_documents(
    folder_id: int,
    body: AttachDocumentsIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")
    attached, skipped = drive.attach_documents_to_folder(
        db,
        folder,
        body.document_ids,
        section_tag=body.section_tag,
        created_by=user.id,
    )
    folder.updated_at = drive.utc_now()
    db.commit()
    _audit(
        db,
        user,
        "drive_attach_docs",
        folder.name,
        f"attached={len(attached)} skipped={len(skipped)}",
    )
    return {
        "attached": [drive.serialize_item(it) for it in attached],
        "skipped_document_ids": skipped,
        "total_attached": len(attached),
    }


@router.post("/api/drive/folders/{folder_id}/upload")
async def admin_upload_files(
    folder_id: int,
    files: list[UploadFile] | None = File(default=None),
    file: UploadFile | None = File(default=None),
    section_tag: str = Form(default=""),
    note: str = Form(default=""),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")

    uploads: list[UploadFile] = []
    if files:
        uploads.extend(files)
    if file is not None:
        uploads.append(file)
    if not uploads:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chưa chọn tệp tải lên")

    max_sort = (
        db.scalar(select(func.max(FolderItem.sort_order)).where(FolderItem.folder_id == folder.id))
        or 0
    )

    created_items: list[FolderItem] = []
    saved_assets: list[storage_drive.StoredDriveFile] = []
    clean_tag = (section_tag or "").strip()[:64]
    clean_note = (note or "").strip()[:1000]

    try:
        for up in uploads:
            orig_name = Path((up.filename or "file").replace("\\", "/")).name.strip()
            stored = await storage_drive.stream_upload_to_drive(up, filename=orig_name)
            saved_assets.append(stored)
            max_sort += 10
            item = FolderItem(
                folder_id=folder.id,
                item_kind="asset",
                document_id=None,
                storage_doc_id=stored.storage_doc_id,
                thumb_doc_id=stored.thumb_doc_id,
                display_name=orig_name[:255],
                original_filename=orig_name[:255],
                section_tag=clean_tag,
                mime_type=stored.mime_type,
                file_ext=stored.file_ext,
                file_size=stored.file_size,
                sha256=stored.sha256,
                media_meta_json=drive.dump_json_dict(stored.media_meta),
                note=clean_note,
                sort_order=max_sort,
                is_pinned=False,
                created_by=user.id,
            )
            db.add(item)
            created_items.append(item)

        folder.updated_at = drive.utc_now()
        db.commit()
        for it in created_items:
            db.refresh(it)
    except Exception:
        db.rollback()
        for s in saved_assets:
            storage_drive.delete_asset_file(s.storage_doc_id)
            if s.thumb_doc_id:
                storage_drive.delete_thumb_file(s.thumb_doc_id)
        raise

    _audit(db, user, "drive_upload", folder.name, f"files={len(created_items)}")
    return {
        "items": [drive.serialize_item(it) for it in created_items],
        "count": len(created_items),
    }


@router.post("/api/drive/uploads/init")
def admin_chunked_upload_init(
    body: ChunkedUploadInitIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    folder = db.get(Folder, body.folder_id)
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")
    return storage_drive.init_chunked_upload(
        folder_id=folder.id,
        filename=body.filename,
        file_size=body.file_size,
        chunk_size=body.chunk_size,
        mime_type=body.mime_type,
        section_tag=body.section_tag,
        note=body.note,
        display_name=body.display_name,
        created_by=user.id,
    )


@router.put("/api/drive/uploads/{upload_id}/chunk")
async def admin_chunked_upload_chunk(
    upload_id: str,
    request: Request,
    index: int | None = Query(default=None),
    chunk_index: int | None = Query(default=None),
    user: CurrentUser = Depends(require_admin),
):
    idx = index if index is not None else chunk_index
    if idx is None:
        hdr = request.headers.get("x-chunk-index")
        if hdr is not None and hdr.isdigit():
            idx = int(hdr)
    if idx is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Thiếu tham số chỉ số phân mảnh (index)")

    ctype = (request.headers.get("content-type") or "").lower()
    if ctype.startswith("multipart/form-data"):
        form = await request.form()
        up = form.get("file") or form.get("chunk")
        if not isinstance(up, UploadFile) and not hasattr(up, "read"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Thiếu dữ liệu phân mảnh (file)")

        async def _file_iter():
            while True:
                blk = await up.read(storage_drive.CHUNK_READ_SIZE)
                if not blk:
                    break
                yield blk

        return await storage_drive.write_upload_chunk_stream(upload_id, idx, _file_iter())

    return await storage_drive.write_upload_chunk_stream(upload_id, idx, request.stream())


@router.post("/api/drive/uploads/{upload_id}/complete")
def admin_chunked_upload_complete(
    upload_id: str,
    body: ChunkedUploadCompleteIn | None = None,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    req = body or ChunkedUploadCompleteIn()
    stored, meta = storage_drive.complete_chunked_upload(
        upload_id, expected_sha256=req.sha256
    )
    folder = db.get(Folder, int(meta["folder_id"]))
    if not folder:
        storage_drive.delete_asset_file(stored.storage_doc_id)
        if stored.thumb_doc_id:
            storage_drive.delete_thumb_file(stored.thumb_doc_id)
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục đích")

    max_sort = (
        db.scalar(select(func.max(FolderItem.sort_order)).where(FolderItem.folder_id == folder.id))
        or 0
    )
    display_name = (req.display_name or meta.get("display_name") or meta["filename"]).strip()[:255]
    section_tag = (req.section_tag or meta.get("section_tag", "")).strip()[:64]
    note = (req.note or meta.get("note", "")).strip()[:1000]

    item = FolderItem(
        folder_id=folder.id,
        item_kind="asset",
        document_id=None,
        storage_doc_id=stored.storage_doc_id,
        thumb_doc_id=stored.thumb_doc_id,
        display_name=display_name,
        original_filename=meta["filename"][:255],
        section_tag=section_tag,
        mime_type=stored.mime_type,
        file_ext=stored.file_ext,
        file_size=stored.file_size,
        sha256=stored.sha256,
        media_meta_json=drive.dump_json_dict(stored.media_meta),
        note=note,
        sort_order=max_sort + 10,
        is_pinned=False,
        created_by=user.id,
    )
    try:
        db.add(item)
        folder.updated_at = drive.utc_now()
        db.commit()
        db.refresh(item)
    except Exception:
        db.rollback()
        storage_drive.delete_asset_file(stored.storage_doc_id)
        if stored.thumb_doc_id:
            storage_drive.delete_thumb_file(stored.thumb_doc_id)
        raise
    _audit(db, user, "drive_chunked_upload", display_name, f"folder={folder.id} size={stored.file_size}")
    return drive.serialize_item(item)


@router.patch("/api/drive/items/{item_id}")
def admin_patch_item(
    item_id: int,
    body: ItemPatchIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    item = db.get(FolderItem, item_id)
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tệp")

    if body.folder_id is not None and body.folder_id != item.folder_id:
        dest = db.get(Folder, body.folder_id)
        if not dest:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục đích")
        if item.item_kind == "document" and item.document_id is not None:
            dup = db.scalar(
                select(FolderItem.id).where(
                    FolderItem.folder_id == dest.id,
                    FolderItem.item_kind == "document",
                    FolderItem.document_id == item.document_id,
                    FolderItem.id != item.id,
                )
            )
            if dup is not None:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "Tài liệu này đã có trong thư mục đích",
                )
        item.folder_id = dest.id

    if body.display_name is not None:
        clean = body.display_name.strip()
        if not clean:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Tên hiển thị không được để trống")
        item.display_name = clean[:255]
    if body.section_tag is not None:
        item.section_tag = body.section_tag.strip()[:64]
    if body.note is not None:
        item.note = body.note.strip()[:1000]
    if body.sort_order is not None:
        item.sort_order = int(body.sort_order)
    if body.is_pinned is not None:
        item.is_pinned = bool(body.is_pinned)
    if body.media_meta is not None:
        merged = drive.parse_json_dict(item.media_meta_json)
        merged.update(body.media_meta)
        item.media_meta_json = drive.dump_json_dict(merged)

    item.updated_at = drive.utc_now()
    db.commit()
    db.refresh(item)
    return drive.serialize_item(item)


@router.post("/api/drive/folders/{folder_id}/reorder")
def admin_reorder_folder(
    folder_id: int,
    body: FolderReorderIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")

    if body.item_ids is not None:
        for idx, iid in enumerate(body.item_ids):
            it = db.get(FolderItem, int(iid))
            if it and it.folder_id == folder.id:
                it.sort_order = (idx + 1) * 10
    if body.subfolder_ids is not None:
        for idx, sfid in enumerate(body.subfolder_ids):
            sf = db.get(Folder, int(sfid))
            if sf and sf.parent_id == folder.id:
                sf.sort_order = (idx + 1) * 10

    db.commit()
    return {"ok": True}


@router.delete("/api/drive/items/{item_id}")
def admin_delete_item(
    item_id: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    item = db.get(FolderItem, item_id)
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tệp")
    asset_ids = {item.storage_doc_id} if (item.item_kind == "asset" and item.storage_doc_id) else set()
    thumb_ids = {item.thumb_doc_id} if item.thumb_doc_id else set()
    name = item.display_name
    db.delete(item)
    db.commit()
    drive.gc_unreferenced_drive_assets(db, asset_ids, thumb_ids)
    _audit(db, user, "drive_item_delete", name, f"item_id={item_id}")
    return {"ok": True, "deleted_item_id": item_id}


@router.get("/api/drive/items/{item_id}/file")
def admin_get_item_file(
    item_id: int,
    request: Request,
    download: int = Query(default=0),
    format: str = Query(default=""),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    item = db.get(FolderItem, item_id)
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tệp")
    sib_media = (
        _build_folder_sibling_media(db, item.folder_id, public_token=None, allow_download=True)
        if not download and (item.file_ext or "").lower() == ".md"
        else None
    )
    return _serve_item_file_or_preview(
        request,
        item,
        download=bool(download),
        format_param=format,
        download_url=f"/api/drive/items/{item.id}/file?download=1",
        pdf_url=f"/api/drive/items/{item.id}/file?format=pdf",
        sibling_media=sib_media,
    )


@router.get("/api/drive/items/{item_id}/thumb")
def admin_get_item_thumb(
    item_id: int,
    request: Request,
    size: Literal["sm", "md"] = Query(default="sm"),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    item = db.get(FolderItem, item_id)
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tệp")
    return _serve_item_thumb(item, request=request, size=size)


@router.get("/api/drive/folders/{folder_id}/download.zip")
def admin_download_folder_zip(
    folder_id: int,
    include_subfolders: bool = Query(default=True),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")
    entries = drive.collect_folder_zip_entries(db, folder, include_subfolders=include_subfolders)
    tmp_zip, file_count, _total_bytes = storage_drive.build_drive_zip_file(entries)
    zip_name = f"{storage_drive.sanitize_zip_segment(folder.name, 'drive-folder')}.zip"
    _audit(db, user, "drive_zip_download", folder.name, f"files={file_count}")
    return FileResponse(
        tmp_zip,
        media_type="application/zip",
        headers={
            "Content-Disposition": security_utils.safe_content_disposition(
                zip_name, disposition="attachment"
            ),
            "X-Accel-Buffering": "no",
        },
        background=BackgroundTask(storage_drive.cleanup_temp_file, tmp_zip),
    )


# ---------------------------------------------------------------------------
# ADMIN SHARES, QR & ACCESS LOGS
# ---------------------------------------------------------------------------
@router.get("/api/drive/folders/{folder_id}/shares")
def admin_list_shares(
    folder_id: int,
    principal: DriveReadPrincipal = Depends(require_drive_read_access),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    _assert_folder_read_allowed(db, folder_id, principal)
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")
    shares = list(
        db.scalars(
            select(FolderShare)
            .where(FolderShare.folder_id == folder.id)
            .order_by(FolderShare.revoked.asc(), FolderShare.created_at.desc(), FolderShare.id.desc())
        ).all()
    )
    return {"items": [drive.serialize_share(sh, settings) for sh in shares]}


@router.post("/api/drive/folders/{folder_id}/shares")
def admin_create_share(
    folder_id: int,
    body: ShareCreateIn,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")
    if body.permission not in {"view_only", "view_download"}:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Quyền chia sẻ không hợp lệ")
    if body.max_views is not None and body.max_views < 1:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Giới hạn lượt xem phải >= 1")

    passcode_hash = drive.validate_passcode(body.passcode)
    expires_at = drive.parse_share_expiry(
        expires_days=body.expires_days, expires_at=body.expires_at
    )

    share = FolderShare(
        folder_id=folder.id,
        token=drive.generate_share_token(),
        label=(body.label or "").strip()[:150],
        passcode_hash=passcode_hash,
        permission=body.permission,
        allow_zip_download=bool(body.allow_zip_download),
        allow_neac_verify=bool(body.allow_neac_verify),
        include_subfolders=bool(body.include_subfolders),
        notify_telegram=bool(body.notify_telegram),
        expires_at=expires_at,
        max_views=body.max_views,
        view_count=0,
        revoked=False,
        created_by=user.id,
    )
    db.add(share)
    db.commit()
    db.refresh(share)
    _audit(db, user, "drive_share_create", folder.name, f"share_id={share.id} perm={share.permission}")
    return drive.serialize_share(share, settings)


@router.patch("/api/drive/shares/{share_id}")
def admin_patch_share(
    share_id: int,
    body: SharePatchIn,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    share = db.get(FolderShare, share_id)
    if not share:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy liên kết chia sẻ")

    if body.label is not None:
        share.label = body.label.strip()[:150]
    if body.clear_passcode:
        share.passcode_hash = ""
    elif body.passcode is not None and body.passcode.strip() != "":
        share.passcode_hash = drive.validate_passcode(body.passcode)
    if body.permission is not None:
        if body.permission not in {"view_only", "view_download"}:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Quyền chia sẻ không hợp lệ")
        share.permission = body.permission
    if body.allow_zip_download is not None:
        share.allow_zip_download = bool(body.allow_zip_download)
    if body.allow_neac_verify is not None:
        share.allow_neac_verify = bool(body.allow_neac_verify)
    if body.include_subfolders is not None:
        share.include_subfolders = bool(body.include_subfolders)
    if body.notify_telegram is not None:
        share.notify_telegram = bool(body.notify_telegram)
    if body.clear_expiry:
        share.expires_at = None
    elif body.expires_at is not None or body.expires_days is not None:
        share.expires_at = drive.parse_share_expiry(
            expires_days=body.expires_days, expires_at=body.expires_at
        )
    if body.clear_max_views:
        share.max_views = None
    elif body.max_views is not None:
        if body.max_views < 1:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Giới hạn lượt xem phải >= 1")
        share.max_views = int(body.max_views)
    if body.revoked is not None:
        share.revoked = bool(body.revoked)
        share.revoked_at = drive.utc_now().replace(tzinfo=None) if share.revoked else None

    db.commit()
    db.refresh(share)
    _audit(db, user, "drive_share_update", str(share.id), f"revoked={share.revoked}")
    return drive.serialize_share(share, settings)


@router.delete("/api/drive/shares/{share_id}")
def admin_revoke_share(
    share_id: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    share = db.get(FolderShare, share_id)
    if not share:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy liên kết chia sẻ")
    share.revoked = True
    share.revoked_at = drive.utc_now().replace(tzinfo=None)
    db.commit()
    _audit(db, user, "drive_share_revoke", str(share.id), share.label)
    return {"ok": True, "id": share.id, "revoked": True}


@router.get("/api/drive/shares/{share_id}/qr.svg")
def admin_share_qr_svg(
    share_id: int,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    share = db.get(FolderShare, share_id)
    if not share:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy liên kết chia sẻ")
    share_url = f"{settings.public_base_url.rstrip('/')}/d/{share.token}"
    svg_bytes = drive.generate_share_qr_svg(share_url)
    return Response(
        content=svg_bytes,
        media_type="image/svg+xml",
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.get("/api/drive/folders/{folder_id}/access-logs")
def admin_folder_access_logs(
    folder_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    share_id: int | None = Query(default=None),
    action: str = Query(default=""),
    format: str = Query(default="json"),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")

    subtree_ids = [f.id for f in drive.get_subtree_folders(db, folder)]
    q = select(FolderAccessLog).where(FolderAccessLog.folder_id.in_(subtree_ids))
    if share_id is not None:
        q = q.where(FolderAccessLog.share_id == share_id)
    if action.strip():
        q = q.where(FolderAccessLog.action == action.strip())

    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    ordered = q.order_by(FolderAccessLog.created_at.desc(), FolderAccessLog.id.desc())

    if format.strip().lower() == "csv":
        logs = list(db.scalars(ordered.limit(5000)).all())
    else:
        logs = list(db.scalars(ordered.offset((page - 1) * page_size).limit(page_size)).all())

    share_ids = {row.share_id for row in logs if row.share_id is not None}
    share_labels = (
        dict(
            db.execute(
                select(FolderShare.id, FolderShare.label).where(FolderShare.id.in_(share_ids))
            ).all()
        )
        if share_ids
        else {}
    )

    serialized = [
        {
            "id": row.id,
            "folder_id": row.folder_id,
            "share_id": row.share_id,
            "share_label": share_labels.get(row.share_id, "") if row.share_id else "",
            "item_id": row.item_id,
            "action": row.action,
            "item_name": row.item_name,
            "ip": row.ip,
            "city": row.city,
            "region": row.region,
            "isp": row.isp,
            "country_code": row.country_code,
            "device_type": row.device_type,
            "notified": bool(row.notified),
            "created_at": drive.iso_or_none(row.created_at),
        }
        for row in logs
    ]

    if format.strip().lower() == "csv":
        csv_bytes = drive.export_access_logs_csv(serialized)
        csv_name = f"nhat-ky-truy-cap-{storage_drive.sanitize_zip_segment(folder.slug, 'drive')}.csv"
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": security_utils.safe_content_disposition(
                    csv_name, disposition="attachment"
                )
            },
        )

    return {
        "items": serialized,
        "total": int(total),
        "page": page,
        "page_size": page_size,
    }


# ---------------------------------------------------------------------------
# PUBLIC DRIVE ENDPOINTS (/api/public/drive/{token}...)
# ---------------------------------------------------------------------------
def _public_branding(settings: Settings) -> dict[str, str]:
    return {
        "company": settings.bbbg_company,
        "logo_url": "/api/logo",
    }


def _public_share_info(share: FolderShare) -> dict[str, Any]:
    return {
        "label": share.label or "",
        "permission": share.permission or "view_download",
        "allow_zip_download": bool(share.allow_zip_download and share.permission != "view_only"),
        "allow_neac_verify": bool(share.allow_neac_verify),
        "include_subfolders": bool(share.include_subfolders),
        "expires_at": drive.iso_or_none(share.expires_at),
        "max_views": share.max_views,
        "view_count": int(share.view_count or 0),
    }


def _render_public_folder_payload(
    db: Session,
    request: Request,
    share: FolderShare,
    current_folder: Folder,
    settings: Settings,
) -> dict[str, Any]:
    stats_map = drive.compute_stats_for_roots(db, {share.folder.root_id})
    thumbs_map = drive.compute_folder_preview_thumbs(
        db, {share.folder.root_id}, public_token=share.token, limit=4
    )
    subfolders: list[Folder] = []
    if share.include_subfolders:
        subfolders = list(
            db.scalars(
                select(Folder)
                .where(Folder.parent_id == current_folder.id, Folder.is_archived.is_(False))
                .order_by(Folder.sort_order.asc(), Folder.name.asc(), Folder.id.asc())
            ).all()
        )
    items = list(
        db.scalars(
            select(FolderItem)
            .where(FolderItem.folder_id == current_folder.id)
            .order_by(FolderItem.is_pinned.desc(), FolderItem.sort_order.asc(), FolderItem.id.asc())
        ).all()
    )
    allow_dl = share.permission != "view_only"
    cur_stats = stats_map.get(current_folder.id, drive.empty_stats())
    ua = request.headers.get("user-agent", "")
    nonce = drive.generate_telemetry_nonce(
        settings,
        share_token=share.token,
        folder_id=current_folder.id,
        user_agent=ua,
    )
    return {
        "locked": False,
        "has_passcode": bool(share.passcode_hash),
        "share": _public_share_info(share),
        "branding": _public_branding(settings),
        "root_folder": drive.serialize_public_folder_summary(
            share.folder,
            stats_map.get(share.folder.id),
            preview_thumbs=thumbs_map.get(share.folder.id),
        ),
        "folder": drive.serialize_public_folder_summary(
            current_folder,
            cur_stats,
            preview_thumbs=thumbs_map.get(current_folder.id),
        ),
        "breadcrumbs": drive.build_breadcrumbs(
            db, current_folder, stop_at_folder_id=share.folder_id
        ),
        "subfolders": [
            drive.serialize_public_folder_summary(
                sf, stats_map.get(sf.id), preview_thumbs=thumbs_map.get(sf.id)
            )
            for sf in subfolders
        ],
        "items": [
            drive.serialize_item(
                it,
                public_token=share.token,
                allow_download=allow_dl,
                allow_neac_verify=bool(share.allow_neac_verify),
            )
            for it in items
        ],
        "stats": cur_stats,
        "telemetry_nonce": nonce,
    }


def _require_public_unlocked(
    request: Request, share: FolderShare, settings: Settings
) -> None:
    if not drive.is_share_unlocked(request, share, settings):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Thư mục yêu cầu mã truy cập để mở khóa",
        )


@router.get("/api/public/drive/{token}")
def public_get_drive_root(
    token: str,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    share = drive.load_active_share(db, token, strict_max_views=True)
    if not drive.is_share_unlocked(request, share, settings):
        # ZERO leakage of files, subfolders, breadcrumbs or telemetry_nonce while locked!
        folder = share.folder
        return {
            "locked": True,
            "has_passcode": True,
            "folder_name": folder.name,
            "customer_name": folder.customer_name or (folder.customer.name if folder.customer else ""),
            "project_code": folder.project_code,
            "description": folder.description,
            "cover_meta": drive.parse_json_dict(folder.cover_meta),
            "label": share.label or "",
            "expires_at": drive.iso_or_none(share.expires_at),
            "branding": _public_branding(settings),
        }

    share.view_count = int(share.view_count or 0) + 1
    share.last_accessed_at = drive.utc_now().replace(tzinfo=None)
    db.commit()
    return _render_public_folder_payload(db, request, share, share.folder, settings)


@router.get("/api/public/drive/{token}/album")
def public_get_album(
    token: str,
    request: Request,
    subfolder_id: int | None = Query(default=None),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    share = drive.load_active_share(db, token, strict_max_views=False)
    _require_public_unlocked(request, share, settings)
    target = drive.resolve_authorized_folder(db, share, subfolder_id or share.folder_id)
    payload = drive.collect_album_payload(
        db,
        root_folder=share.folder,
        target_folder=target,
        include_subfolders=bool(share.include_subfolders),
        public_token=share.token,
        allow_download=share.permission != "view_only",
        allow_neac_verify=bool(share.allow_neac_verify),
    )
    thumbs_map = payload.pop("preview_thumbs", {})
    root_stats = payload.pop("root_stats", drive.empty_stats())
    return {
        "locked": False,
        "has_passcode": bool(share.passcode_hash),
        "share": _public_share_info(share),
        "branding": _public_branding(settings),
        "root_folder": drive.serialize_public_folder_summary(
            share.folder, root_stats, preview_thumbs=thumbs_map.get(share.folder.id)
        ),
        "folder": drive.serialize_public_folder_summary(
            target, payload["stats"], preview_thumbs=thumbs_map.get(target.id)
        ),
        **payload,
    }


@router.post("/api/public/drive/{token}/unlock")
def public_unlock_drive(
    token: str,
    body: PublicUnlockIn,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    share = drive.load_active_share(db, token, strict_max_views=True)
    client_ip = drive.extract_client_ip(request)
    ua = request.headers.get("user-agent", "")

    if not share.passcode_hash:
        return {"ok": True, "unlocked": True}

    retry_after = drive.check_passcode_lockout(client_ip, token)
    if retry_after is not None:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={
                "detail": "Nhập sai mã truy cập quá nhiều lần. Vui lòng thử lại sau 15 phút.",
                "retry_after_seconds": retry_after,
                "remaining_attempts": 0,
            },
            headers={"Retry-After": str(retry_after)},
        )

    if not verify_password(body.passcode, share.passcode_hash):
        remaining = drive.record_passcode_failure(client_ip, token)
        geo = drive.enrich_geo_from_cache(share.id, client_ip, ua)
        drive.record_access_log(
            db,
            settings,
            folder_id=share.folder_id,
            share=share,
            action="passcode_fail",
            ip=geo["ip"],
            rate_limit_ip=client_ip,
            city=geo["city"],
            region=geo["region"],
            isp=geo["isp"],
            country_code=geo["country_code"],
            device_type=geo["device_type"],
            user_agent=ua,
            fingerprint_hash=geo["fingerprint_hash"],
            allow_notify=True,
        )
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={
                "detail": (
                    f"Mã truy cập không đúng (còn {remaining} lần thử)"
                    if remaining > 0
                    else "Mã truy cập không đúng. Đã tạm khóa 15 phút."
                ),
                "remaining_attempts": remaining,
            },
        )

    drive.clear_passcode_failures(client_ip, token)
    geo = drive.enrich_geo_from_cache(share.id, client_ip, ua)
    drive.record_access_log(
        db,
        settings,
        folder_id=share.folder_id,
        share=share,
        action="passcode_ok",
        ip=geo["ip"],
        rate_limit_ip=client_ip,
        city=geo["city"],
        region=geo["region"],
        isp=geo["isp"],
        country_code=geo["country_code"],
        device_type=geo["device_type"],
        user_agent=ua,
        fingerprint_hash=geo["fingerprint_hash"],
        allow_notify=True,
    )
    jwt_val = drive.mint_unlock_cookie_token(share, settings)
    is_https = (
        request.url.scheme == "https"
        or (request.headers.get("x-forwarded-proto") or "").lower() == "https"
    )
    resp = JSONResponse({"ok": True, "unlocked": True})
    resp.set_cookie(
        key=drive.drive_cookie_name(share.token),
        value=jwt_val,
        httponly=True,
        samesite="lax",
        secure=is_https,
        max_age=drive.UNLOCK_COOKIE_TTL_SECONDS,
        path="/",
    )
    return resp


@router.get("/api/public/drive/{token}/folders/{sub_id}")
def public_get_subfolder(
    token: str,
    sub_id: int,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    share = drive.load_active_share(db, token, strict_max_views=False)
    _require_public_unlocked(request, share, settings)
    target = drive.resolve_authorized_folder(db, share, sub_id)
    share.last_accessed_at = drive.utc_now().replace(tzinfo=None)
    client_ip = drive.extract_client_ip(request)
    ua = request.headers.get("user-agent", "")
    geo = drive.enrich_geo_from_cache(share.id, client_ip, ua)
    drive.record_access_log(
        db,
        settings,
        folder_id=target.id,
        share=share,
        action="subfolder_open",
        item_name=target.name,
        ip=geo["ip"],
        rate_limit_ip=client_ip,
        city=geo["city"],
        region=geo["region"],
        isp=geo["isp"],
        country_code=geo["country_code"],
        device_type=geo["device_type"],
        user_agent=ua,
        fingerprint_hash=geo["fingerprint_hash"],
        allow_notify=True,
    )
    return _render_public_folder_payload(db, request, share, target, settings)


@router.get("/api/public/drive/{token}/items/{item_id}/view")
def public_view_item(
    token: str,
    item_id: int,
    request: Request,
    format: str = Query(default=""),
    preload: bool = Query(default=False),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    share = drive.load_active_share(db, token, strict_max_views=False)
    _require_public_unlocked(request, share, settings)
    item, _folder = drive.resolve_authorized_item(db, share, item_id)

    # Avoid spamming access log on mid-stream video Range seeks or adjacent lightbox preloads
    range_hdr = (request.headers.get("range") or "").strip().lower()
    if not preload and (not range_hdr or range_hdr.startswith("bytes=0-")):
        client_ip = drive.extract_client_ip(request)
        ua = request.headers.get("user-agent", "")
        geo = drive.enrich_geo_from_cache(share.id, client_ip, ua)
        act = "video_play" if item.file_ext.lower() == ".mp4" else "item_view"
        drive.record_access_log(
            db,
            settings,
            folder_id=item.folder_id,
            share=share,
            action=act,
            item_id=item.id,
            item_name=item.display_name,
            ip=geo["ip"],
            rate_limit_ip=client_ip,
            city=geo["city"],
            region=geo["region"],
            isp=geo["isp"],
            country_code=geo["country_code"],
            device_type=geo["device_type"],
            user_agent=ua,
            fingerprint_hash=geo["fingerprint_hash"],
            allow_notify=True,
        )

    tok_q = quote(token, safe="")
    allow_dl = share.permission != "view_only"
    dl_url = f"/api/public/drive/{tok_q}/items/{item.id}/download" if allow_dl else ""
    pdf_url = f"/api/public/drive/{tok_q}/items/{item.id}/view?format=pdf"
    sib_media = (
        _build_folder_sibling_media(db, item.folder_id, public_token=token, allow_download=allow_dl)
        if (item.file_ext or "").lower() == ".md"
        else None
    )
    return _serve_item_file_or_preview(
        request,
        item,
        download=False,
        format_param=format,
        download_url=dl_url,
        pdf_url=pdf_url,
        sibling_media=sib_media,
        folder_url=f"/d/{tok_q}",
    )


@router.get("/d/{token}/report")
def public_report_shortlink(
    token: str,
    request: Request,
    format: str = Query(default=""),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Short link trực tiếp mở file báo cáo Markdown kèm video/ảnh inline cho /d/{token}."""
    share = drive.load_active_share(db, token, strict_max_views=False)
    tok_q = quote(token, safe="")
    if not drive.is_share_unlocked(request, share, settings):
        return RedirectResponse(url=f"/d/{tok_q}", status_code=status.HTTP_302_FOUND)

    report_item = db.scalar(
        select(FolderItem)
        .where(
            FolderItem.folder_id == share.folder_id,
            FolderItem.file_ext == ".md",
        )
        .order_by(FolderItem.is_pinned.desc(), FolderItem.sort_order.asc(), FolderItem.id.asc())
        .limit(1)
    )
    if report_item is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Không tìm thấy tệp báo cáo Markdown trong thư mục này",
        )

    allow_dl = share.permission != "view_only"
    sib_media = _build_folder_sibling_media(
        db,
        share.folder_id,
        public_token=token,
        allow_download=allow_dl,
    )
    dl_url = f"/api/public/drive/{tok_q}/items/{report_item.id}/download" if allow_dl else ""
    pdf_url = f"/api/public/drive/{tok_q}/items/{report_item.id}/view?format=pdf"
    return _serve_item_file_or_preview(
        request,
        report_item,
        download=False,
        format_param=format,
        download_url=dl_url,
        pdf_url=pdf_url,
        sibling_media=sib_media,
        folder_url=f"/d/{tok_q}",
    )


@router.get("/api/public/drive/{token}/items/{item_id}/thumb")
def public_item_thumb(
    token: str,
    item_id: int,
    request: Request,
    size: Literal["sm", "md"] = Query(default="sm"),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    share = drive.load_active_share(db, token, strict_max_views=False)
    _require_public_unlocked(request, share, settings)
    item, _folder = drive.resolve_authorized_item(db, share, item_id)
    return _serve_item_thumb(item, request=request, size=size)


@router.get("/api/public/drive/{token}/items/{item_id}/download")
def public_download_item(
    token: str,
    item_id: int,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    share = drive.load_active_share(db, token, strict_max_views=False)
    _require_public_unlocked(request, share, settings)
    if share.permission == "view_only":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Link chia sẻ chỉ cho phép xem trực tuyến, không cho phép tải xuống",
        )
    item, _folder = drive.resolve_authorized_item(db, share, item_id)
    client_ip = drive.extract_client_ip(request)
    ua = request.headers.get("user-agent", "")
    geo = drive.enrich_geo_from_cache(share.id, client_ip, ua)
    drive.record_access_log(
        db,
        settings,
        folder_id=item.folder_id,
        share=share,
        action="item_download",
        item_id=item.id,
        item_name=item.display_name,
        ip=geo["ip"],
        rate_limit_ip=client_ip,
        city=geo["city"],
        region=geo["region"],
        isp=geo["isp"],
        country_code=geo["country_code"],
        device_type=geo["device_type"],
        user_agent=ua,
        fingerprint_hash=geo["fingerprint_hash"],
        allow_notify=True,
    )
    tok_q = quote(token, safe="")
    return _serve_item_file_or_preview(
        request,
        item,
        download=True,
        download_url=f"/api/public/drive/{tok_q}/items/{item.id}/download",
        pdf_url=f"/api/public/drive/{tok_q}/items/{item.id}/view?format=pdf",
    )


@router.get("/api/public/drive/{token}/items/{item_id}/verify-neac")
def public_verify_item_neac(
    token: str,
    item_id: int,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    client_ip = drive.extract_client_ip(request)
    drive.check_drive_neac_rate_limit(client_ip, token)

    share = drive.load_active_share(db, token, strict_max_views=False)
    _require_public_unlocked(request, share, settings)
    if not share.allow_neac_verify:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Liên kết này không bật tính năng thẩm định chữ ký số NEAC",
        )
    item, _folder = drive.resolve_authorized_item(db, share, item_id)
    resolved = drive.resolve_item_physical_file(item)
    if not resolved:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tệp vật lý không tồn tại")
    fpath, ext, dl_name = resolved
    if ext.lower() != ".pdf":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Chỉ hỗ trợ thẩm định chữ ký số NEAC trên tệp PDF",
        )
    if fpath.stat().st_size > storage_drive.MAX_DIRECT_UPLOAD_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "Tệp PDF vượt quá giới hạn dung lượng thẩm định NEAC (100 MB)",
        )
    pdf_bytes = fpath.read_bytes()
    if not pdf_bytes.lstrip(b"\xef\xbb\xbf").startswith(b"%PDF"):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Chỉ hỗ trợ thẩm định chữ ký số NEAC trên tệp PDF",
        )

    ref_id = item.document.doc_id if item.document else (item.storage_doc_id or f"item-{item.id}")
    internal_check = verify.verify_document(settings, pdf_bytes, ref_id)
    internal_sigs = [sig.model_dump() for sig in internal_check.signatures]

    neac_res = None
    try:
        import httpx

        files = {"file": (dl_name or "document.pdf", pdf_bytes, "application/pdf")}
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            "Referer": "https://neac.gov.vn/vi",
            "X-Requested-With": "XMLHttpRequest",
        }
        with httpx.Client(timeout=45.0) as client:
            r = client.post(
                "https://neac.gov.vn/vi/Home/VerifyFileByNeac",
                files=files,
                headers=headers,
            )
            if r.status_code == 200:
                neac_res = r.json()
    except Exception:
        pass

    ua = request.headers.get("user-agent", "")
    geo = drive.enrich_geo_from_cache(share.id, client_ip, ua)
    drive.record_access_log(
        db,
        settings,
        folder_id=item.folder_id,
        share=share,
        action="item_neac",
        item_id=item.id,
        item_name=item.display_name,
        ip=geo["ip"],
        rate_limit_ip=client_ip,
        city=geo["city"],
        region=geo["region"],
        isp=geo["isp"],
        country_code=geo["country_code"],
        device_type=geo["device_type"],
        user_agent=ua,
        fingerprint_hash=geo["fingerprint_hash"],
        allow_notify=True,
    )

    return {
        "ok": True,
        "item_id": item.id,
        "doc_label": dl_name,
        "internal_verification": {
            "valid": bool(
                internal_sigs
                and all(
                    sig.get("valid") and sig.get("intact") and sig.get("trusted")
                    for sig in internal_sigs
                )
            ),
            "signatures": internal_sigs,
        },
        "neac_result": neac_res,
        "verified_at": datetime.now(timezone(timedelta(hours=7))).strftime("%H:%M:%S %d/%m/%Y"),
        "neac_portal_url": "https://neac.gov.vn/vi",
    }


@router.get("/api/public/drive/{token}/download.zip")
def public_download_zip(
    token: str,
    request: Request,
    subfolder_id: int | None = Query(default=None),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    share = drive.load_active_share(db, token, strict_max_views=False)
    _require_public_unlocked(request, share, settings)
    if share.permission == "view_only" or not share.allow_zip_download:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Liên kết này không cho phép tải xuống tệp nén (.zip)",
        )

    target_folder = (
        drive.resolve_authorized_folder(db, share, subfolder_id)
        if subfolder_id is not None
        else share.folder
    )
    entries = drive.collect_folder_zip_entries(
        db,
        target_folder,
        include_subfolders=bool(share.include_subfolders),
    )
    tmp_zip, file_count, _total_bytes = storage_drive.build_drive_zip_file(entries)
    zip_name = f"{storage_drive.sanitize_zip_segment(target_folder.name, 'bo-ho-so')}.zip"

    client_ip = drive.extract_client_ip(request)
    ua = request.headers.get("user-agent", "")
    geo = drive.enrich_geo_from_cache(share.id, client_ip, ua)
    drive.record_access_log(
        db,
        settings,
        folder_id=target_folder.id,
        share=share,
        action="zip_download",
        item_name=f"{zip_name} ({file_count} tệp)",
        ip=geo["ip"],
        rate_limit_ip=client_ip,
        city=geo["city"],
        region=geo["region"],
        isp=geo["isp"],
        country_code=geo["country_code"],
        device_type=geo["device_type"],
        user_agent=ua,
        fingerprint_hash=geo["fingerprint_hash"],
        allow_notify=True,
    )

    return FileResponse(
        tmp_zip,
        media_type="application/zip",
        headers={
            "Content-Disposition": security_utils.safe_content_disposition(
                zip_name, disposition="attachment"
            ),
            "X-Accel-Buffering": "no",
        },
        background=BackgroundTask(storage_drive.cleanup_temp_file, tmp_zip),
    )


@router.post("/api/public/drive/{token}/telemetry")
def public_drive_telemetry(
    token: str,
    body: PublicTelemetryIn,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    share = drive.load_active_share(db, token, strict_max_views=False)
    _require_public_unlocked(request, share, settings)

    ua = request.headers.get("user-agent", "")
    target_folder_id = share.folder_id
    item_name = ""
    valid_item_id: int | None = None

    if body.item_id is not None:
        item, folder = drive.resolve_authorized_item(db, share, body.item_id)
        target_folder_id = folder.id
        valid_item_id = item.id
        item_name = item.display_name

    # Verify HMAC one-time nonce against either target folder or shared root folder
    nonce_ok = drive.verify_telemetry_nonce(
        settings,
        body.nonce,
        share_token=share.token,
        folder_id=target_folder_id,
        user_agent=ua,
    )
    if not nonce_ok and target_folder_id != share.folder_id:
        nonce_ok = drive.verify_telemetry_nonce(
            settings,
            body.nonce,
            share_token=share.token,
            folder_id=share.folder_id,
            user_agent=ua,
        )
    if not nonce_ok:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Mã xác thực telemetry không hợp lệ hoặc đã được sử dụng",
        )

    allowed_actions = {
        "folder_open",
        "subfolder_open",
        "item_view",
        "item_download",
        "item_neac",
        "zip_download",
        "video_play",
    }
    act = body.action if body.action in allowed_actions else "folder_open"
    server_ip = drive.extract_client_ip(request)
    raw_client_ip = (body.ip or "").strip()[:45]
    clean_city = (body.city or "").strip()[:100]
    clean_region = (body.region or "").strip()[:100]
    clean_isp = (body.isp or "").strip()[:200]
    clean_cc = (body.country_code or "").strip()[:5]
    clean_device = (body.device_type or "").strip()[:20]
    clean_fp = (body.fingerprint or "").strip()[:64]

    drive.cache_visitor_geo(
        share.id,
        server_ip,
        ua,
        ip=raw_client_ip,
        city=clean_city,
        region=clean_region,
        isp=clean_isp,
        country_code=clean_cc,
        device_type=clean_device,
        fingerprint_hash=clean_fp,
    )
    geo = drive.enrich_geo_from_cache(
        share.id,
        server_ip,
        ua,
        ip=raw_client_ip,
        city=clean_city,
        region=clean_region,
        isp=clean_isp,
        country_code=clean_cc,
        device_type=clean_device,
        fingerprint_hash=clean_fp,
    )

    drive.record_access_log(
        db,
        settings,
        folder_id=target_folder_id,
        share=share,
        action=act,
        item_id=valid_item_id,
        item_name=item_name,
        ip=geo["ip"],
        rate_limit_ip=server_ip,
        city=geo["city"],
        region=geo["region"],
        isp=geo["isp"],
        country_code=geo["country_code"],
        device_type=geo["device_type"],
        user_agent=ua,
        fingerprint_hash=geo["fingerprint_hash"],
        allow_notify=True,
    )
    next_nonce = drive.generate_telemetry_nonce(
        settings,
        share_token=share.token,
        folder_id=target_folder_id,
        user_agent=ua,
    )
    return {"ok": True, "next_nonce": next_nonce}
