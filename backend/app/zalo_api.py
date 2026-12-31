"""FastAPI router for Zalo Web bridge via Chrome AppleScript on MacBook Pro.

All endpoints use synchronous `def` handlers so blocking SSH/osascript calls run
in Starlette's threadpool and never block the single-process uvicorn event loop.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import zalo
from .auth import CurrentUser, authenticate_loopback_bearer, require_user
from .config import Settings, get_settings
from .db import get_session
from .security_utils import error_detail
from .storage import read_upload_limited_sync

router = APIRouter(prefix="/api/zalo", tags=["zalo"])


def require_zalo_access(
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
) -> CurrentUser:
    """Chi cho phep Admin JWT hoac loopback Bearer token hop le."""
    svc_user = authenticate_loopback_bearer(request, db)
    if svc_user is not None:
        return svc_user
    user = require_user(request=request, settings=settings, db=db)
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ admin được phép điều khiển Zalo Web bridge",
        )
    return user


class SendTextRequest(BaseModel):
    thread_id: str = Field(..., min_length=1, max_length=100)
    text: str = Field(..., min_length=1, max_length=zalo.MAX_TEXT_CHARS)
    expected_name: str | None = Field(default=None, max_length=255)
    dry_run: bool = Field(default=False)
    idempotency_key: str | None = Field(default=None, max_length=128)


class SendDocumentRequest(BaseModel):
    thread_id: str = Field(..., min_length=1, max_length=100)
    prefer_signed: bool = Field(default=True)
    caption: str = Field(default="", max_length=zalo.MAX_TEXT_CHARS)
    expected_name: str | None = Field(default=None, max_length=255)
    dry_run: bool = Field(default=False)
    idempotency_key: str | None = Field(default=None, max_length=128)


@router.get("/status")
def zalo_status(
    settings: Settings = Depends(get_settings),
    user: CurrentUser = Depends(require_zalo_access),
):
    try:
        return zalo.get_status(settings=settings)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except zalo.ZaloError as e:
        raise HTTPException(status_code=502, detail=error_detail("Lỗi kết nối Zalo Web trên MacBook Pro", e, "ksp.zalo"))


class UpdateThreadMetaRequest(BaseModel):
    expected_name: str | None = Field(default=None, max_length=255)
    customer_id: int | None = Field(default=None, ge=1)
    clear_customer: bool = Field(default=False)
    tags: list[str] | str | None = None
    add_tags: list[str] | str | None = None
    remove_tags: list[str] | str | None = None
    note: str | None = Field(default=None, max_length=1000)
    follow_up_at: str | None = Field(default=None, max_length=10)


@router.get("/threads")
def zalo_list_threads(
    limit: int = Query(default=20, ge=1, le=500),
    unread_only: bool = Query(default=False),
    cached: bool = Query(default=False),
    q: str | None = Query(default=None, max_length=120),
    tag: str | None = Query(default=None, max_length=60),
    customer_id: int | None = Query(default=None, ge=1),
    due_only: bool = Query(default=False),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_zalo_access),
):
    try:
        if cached or q or tag or customer_id is not None or due_only:
            rows = zalo.list_cached_threads(
                db,
                q=q,
                tag=tag,
                customer_id=customer_id,
                due_only=due_only,
                limit=limit,
            )
            return {"ok": True, "count": len(rows), "threads": rows, "source": "cache"}
        return zalo.list_threads(limit=limit, unread_only=unread_only, settings=settings)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except zalo.ZaloError as e:
        raise HTTPException(status_code=502, detail=error_detail("Lỗi đọc danh sách hội thoại Zalo", e, "ksp.zalo"))


@router.patch("/threads/{thread_id}")
def zalo_update_thread_meta(
    thread_id: str,
    payload: UpdateThreadMetaRequest,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_zalo_access),
):
    """Gắn tag CRM, liên kết customer_id, ghi chú và ngày hẹn follow-up cho 1 hội thoại Zalo."""
    try:
        thread = zalo.update_thread_meta(
            db,
            thread_id,
            expected_name=payload.expected_name,
            customer_id=payload.customer_id,
            clear_customer=payload.clear_customer,
            tags=payload.tags,
            add_tags=payload.add_tags,
            remove_tags=payload.remove_tags,
            note=payload.note,
            follow_up_at=payload.follow_up_at,
        )
        return {"ok": True, "thread": thread}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/search")
def zalo_search(
    q: str = Query(..., min_length=1, max_length=120),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_zalo_access),
):
    try:
        return zalo.search_threads(q, db=db, settings=settings)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except zalo.ZaloError as e:
        raise HTTPException(status_code=502, detail=error_detail("Lỗi tìm nhóm/liên hệ trên Zalo Web", e, "ksp.zalo"))


@router.get("/threads/{thread_id}/messages")
def zalo_read_messages(
    thread_id: str,
    limit: int = Query(default=30, ge=1, le=100),
    scroll_up_steps: int = Query(default=0, ge=0, le=5),
    expected_name: str | None = Query(default=None, max_length=255),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_zalo_access),
):
    try:
        return zalo.open_and_read_messages(
            thread_id,
            db=db,
            expected_name=expected_name,
            limit=limit,
            scroll_up_steps=scroll_up_steps,
            settings=settings,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except zalo.ZaloError as e:
        raise HTTPException(status_code=502, detail=error_detail("Lỗi đọc tin nhắn Zalo Web", e, "ksp.zalo"))


@router.get("/logs")
def zalo_logs(
    thread_id: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_zalo_access),
):
    try:
        rows = zalo.list_send_logs(db, thread_id=thread_id, limit=limit)
        return {"ok": True, "count": len(rows), "logs": rows}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/composer/clear")
def zalo_clear_composer(
    settings: Settings = Depends(get_settings),
    user: CurrentUser = Depends(require_zalo_access),
):
    try:
        return zalo.clear_composer(settings=settings)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except zalo.ZaloError as e:
        raise HTTPException(status_code=502, detail=error_detail("Lỗi dọn ô nhập Zalo Web", e, "ksp.zalo"))


@router.post("/send-text")
def zalo_send_text(
    payload: SendTextRequest,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_zalo_access),
):
    try:
        return zalo.send_text(
            db,
            thread_id=payload.thread_id,
            text=payload.text,
            expected_name=payload.expected_name,
            dry_run=payload.dry_run,
            idempotency_key=payload.idempotency_key,
            created_by=user.username,
            settings=settings,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except zalo.ZaloError as e:
        raise HTTPException(status_code=502, detail=error_detail("Lỗi gửi tin nhắn Zalo Web", e, "ksp.zalo"))


@router.post("/send-document/{doc_pk}")
def zalo_send_document(
    doc_pk: int,
    payload: SendDocumentRequest,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_zalo_access),
):
    try:
        return zalo.send_document(
            db,
            doc_pk=doc_pk,
            thread_id=payload.thread_id,
            prefer_signed=payload.prefer_signed,
            caption=payload.caption,
            expected_name=payload.expected_name,
            dry_run=payload.dry_run,
            idempotency_key=payload.idempotency_key,
            created_by=user.username,
            settings=settings,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except zalo.ZaloError as e:
        raise HTTPException(status_code=502, detail=error_detail("Lỗi gửi hồ sơ KSP qua Zalo Web", e, "ksp.zalo"))


@router.post("/send-file")
def zalo_send_file(
    file: UploadFile = File(...),
    thread_id: str = Form(...),
    caption: str = Form(default=""),
    expected_name: str | None = Form(default=None),
    dry_run: bool = Form(default=False),
    idempotency_key: str | None = Form(default=None),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_zalo_access),
):
    try:
        max_bytes = min(int(settings.zalo_max_file_bytes or 15 * 1024 * 1024), zalo.MAX_FILE_BYTES_CAP)
        raw_bytes = read_upload_limited_sync(file, max_bytes=max_bytes)
        return zalo.send_file_bytes(
            db,
            thread_id=thread_id,
            data=raw_bytes,
            filename=file.filename or "upload.pdf",
            mime_type=file.content_type,
            caption=caption,
            expected_name=expected_name,
            dry_run=dry_run,
            idempotency_key=idempotency_key,
            created_by=user.username,
            settings=settings,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except zalo.ZaloError as e:
        raise HTTPException(status_code=502, detail=error_detail("Lỗi gửi tệp qua Zalo Web", e, "ksp.zalo"))
