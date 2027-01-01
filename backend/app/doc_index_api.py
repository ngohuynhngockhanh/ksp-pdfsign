"""FastAPI router for Full-Text Document Index (FTS5), Document Links, Audit Flags & Coverage."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import audit, doc_index
from .auth import CurrentUser, authenticate_loopback_bearer, require_user
from .config import Settings, get_settings
from .db import Document, get_session
from .doc_taxonomy import CANONICAL_DOC_TYPES, DOC_TYPE_LABELS

router = APIRouter(prefix="/api/doc-index", tags=["doc-index"])


def require_doc_index_access(
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
) -> CurrentUser:
    svc_user = authenticate_loopback_bearer(request, db)
    if svc_user is not None:
        return svc_user
    user = require_user(request=request, settings=settings, db=db)
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ admin được phép truy cập chỉ mục tài liệu",
        )
    return user


class LinkCreateRequest(BaseModel):
    target_kind: str = Field(..., min_length=2, max_length=40)
    target_id: int = Field(..., ge=1)
    link_role: str = Field(default="supports", max_length=32)
    match_score: float = Field(default=1.0, ge=0.0, le=1.0)
    note: str = Field(default="", max_length=500)


class FlagCreateRequest(BaseModel):
    rule_code: str = Field(..., min_length=2, max_length=64)
    severity: str = Field(default="warn", max_length=16)
    message: str = Field(..., min_length=2, max_length=1000)
    status: str = Field(default="open", max_length=16)
    waived_reason: str = Field(default="", max_length=500)


class FlagUpdateRequest(BaseModel):
    status: str = Field(..., max_length=16)
    waived_reason: str | None = Field(default=None, max_length=500)


class ReindexAllRequest(BaseModel):
    extract_pdf_text: bool = True
    limit: int | None = Field(default=None, ge=1, le=5000)


@router.get("/taxonomy")
def get_taxonomy(user: CurrentUser = Depends(require_doc_index_access)):
    """Trả về danh sách chuẩn doc_type và nhãn tiếng Việt."""
    return {
        "items": [{"key": k, "label": DOC_TYPE_LABELS[k]} for k in CANONICAL_DOC_TYPES],
    }


@router.get("/search")
def search_doc_index(
    q: str = Query(default="", max_length=300),
    doc_type: str | None = Query(default=None, max_length=40),
    customer_id: int | None = Query(default=None, ge=1),
    flag_status: str | None = Query(default=None, max_length=16),
    has_ocr: bool | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: CurrentUser = Depends(require_doc_index_access),
    db: Session = Depends(get_session),
):
    """Tìm kiếm toàn văn tiếng Việt (hỗ trợ có/không dấu) trên toàn bộ Vault & OCR."""
    return doc_index.search_documents(
        db,
        query=q,
        doc_type=doc_type,
        customer_id=customer_id,
        flag_status=flag_status,
        has_ocr=has_ocr,
        limit=limit,
        offset=offset,
    )


@router.get("/documents/{doc_pk}")
def get_doc_bundle(
    doc_pk: int,
    user: CurrentUser = Depends(require_doc_index_access),
    db: Session = Depends(get_session),
):
    """Xem trọn bộ 1 tài liệu: metadata + OCR từng trang + liên kết HĐ/TKHQ + cờ kiểm định."""
    bundle = doc_index.get_document_bundle(db, doc_pk)
    if bundle is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài liệu")
    return bundle


@router.post("/documents/{doc_pk}/reindex")
def reindex_doc(
    doc_pk: int,
    user: CurrentUser = Depends(require_doc_index_access),
    db: Session = Depends(get_session),
):
    """Trích lại text nhúng PDF (nếu có) và làm mới chỉ mục FTS5 cho 1 tài liệu."""
    doc = db.get(Document, doc_pk)
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài liệu")
    return doc_index.index_document(db, doc, extract_pdf_if_empty=True)


@router.post("/documents/{doc_pk}/links")
def create_doc_link(
    doc_pk: int,
    body: LinkCreateRequest,
    user: CurrentUser = Depends(require_doc_index_access),
    db: Session = Depends(get_session),
):
    """Gắn liên kết giữa tài liệu Vault và HĐ mua / HĐ bán / TKHQ / khách hàng / đơn hàng / tài liệu khác."""
    try:
        out = doc_index.add_link(
            db,
            document_id=doc_pk,
            target_kind=body.target_kind,
            target_id=body.target_id,
            link_role=body.link_role,
            match_score=body.match_score,
            matched_by="manual",
            note=body.note,
        )
        audit.record(db, user.username, user.role, user.ip, "doc_link_add", str(doc_pk), f"{body.target_kind}:{body.target_id}")
        return out
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


@router.delete("/links/{link_id}")
def delete_doc_link(
    link_id: int,
    user: CurrentUser = Depends(require_doc_index_access),
    db: Session = Depends(get_session),
):
    ok = doc_index.remove_link(db, link_id)
    if not ok:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy liên kết")
    audit.record(db, user.username, user.role, user.ip, "doc_link_delete", str(link_id), "")
    return {"deleted": True, "id": link_id}


@router.get("/flags")
def list_doc_flags(
    status_filter: str | None = Query(default=None, alias="status", max_length=16),
    severity: str | None = Query(default=None, max_length=16),
    rule_code: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=500),
    user: CurrentUser = Depends(require_doc_index_access),
    db: Session = Depends(get_session),
):
    return doc_index.list_audit_flags(db, status=status_filter, severity=severity, rule_code=rule_code, limit=limit)


@router.post("/documents/{doc_pk}/flags")
def create_doc_flag(
    doc_pk: int,
    body: FlagCreateRequest,
    user: CurrentUser = Depends(require_doc_index_access),
    db: Session = Depends(get_session),
):
    try:
        out = doc_index.add_audit_flag(
            db,
            document_id=doc_pk,
            rule_code=body.rule_code,
            severity=body.severity,
            message=body.message,
            status=body.status,
            waived_reason=body.waived_reason,
        )
        return out
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


@router.patch("/flags/{flag_id}")
def patch_doc_flag(
    flag_id: int,
    body: FlagUpdateRequest,
    user: CurrentUser = Depends(require_doc_index_access),
    db: Session = Depends(get_session),
):
    try:
        out = doc_index.update_audit_flag(db, flag_id, status=body.status, waived_reason=body.waived_reason)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    if out is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy cờ kiểm định")
    audit.record(db, user.username, user.role, user.ip, "doc_flag_update", str(flag_id), body.status)
    return out


@router.get("/coverage")
def get_coverage(
    year: int | None = Query(default=None, ge=2020, le=2100),
    user: CurrentUser = Depends(require_doc_index_access),
    db: Session = Depends(get_session),
):
    """Báo cáo độ phủ số hoá: số hồ sơ đã đánh chỉ mục FTS5, tỷ lệ HĐ mua/TKHQ có hồ sơ kèm & cờ mở."""
    return doc_index.compute_coverage_report(db, year=year)


@router.post("/reindex-all")
def reindex_all(
    body: ReindexAllRequest,
    user: CurrentUser = Depends(require_doc_index_access),
    db: Session = Depends(get_session),
):
    """Đánh chỉ mục lại toàn bộ kho hồ sơ Vault (metadata + pdftotext nếu PDF chưa có OCR)."""
    res = doc_index.reindex_all_documents(db, extract_pdf_text=body.extract_pdf_text, limit=body.limit)
    audit.record(db, user.username, user.role, user.ip, "doc_index_reindex_all", "vault", f"indexed={res['indexed']}")
    return res
