"""FastAPI router cho tính năng Máy scan từ xa (AArch64 SANE HTTP Gateway -> PDF -> KSP Vault).

Lưu ý kiến trúc: mọi endpoint gọi sync httpx / OpenCV / img2pdf / OCR đều khai báo
bằng `def` (chạy trên threadpool của Starlette), TUYỆT ĐỐI không dùng `async def`
để không bao giờ khóa vòng lặp sự kiện đơn tiến trình của uvicorn.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import audit, scanner, settings_store
from .auth import CurrentUser, authenticate_loopback_bearer, require_user
from .config import Settings, get_settings
from .db import get_session
from .security_utils import error_detail

router = APIRouter(prefix="/api/scanner", tags=["scanner"])


def require_scanner_access(
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
) -> CurrentUser:
    """Chỉ cho phép Admin JWT hoặc loopback Bearer token hợp lệ."""
    svc_user = authenticate_loopback_bearer(request, db)
    if svc_user is not None:
        return svc_user
    user = require_user(request=request, settings=settings, db=db)
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ admin được phép sử dụng máy scan từ xa",
        )
    return user


def _serialize_config(settings: Settings) -> dict:
    return {
        "scanner_enabled": bool(settings.scanner_enabled),
        "scanner_base_url": str(settings.scanner_base_url or "").strip(),
        "scanner_allowed_hosts": str(settings.scanner_allowed_hosts or "").strip(),
        "scanner_api_token_set": bool((settings.scanner_api_token or "").strip()),
        "scanner_default_dpi": int(settings.scanner_default_dpi or 300),
        "scanner_default_source": str(settings.scanner_default_source or "adf_duplex"),
        "scanner_default_color_mode": str(settings.scanner_default_color_mode or "color"),
        "scanner_blank_threshold": float(settings.scanner_blank_threshold or 0.003),
        "scanner_agy_bin": str(settings.scanner_agy_bin or scanner.DEFAULT_SCANNER_AGY_BIN).strip(),
        "scanner_agy_account": str(settings.scanner_agy_account or scanner.DEFAULT_SCANNER_AGY_ACCOUNT).strip(),
        "scanner_vision_model": scanner.normalize_vision_model(settings.scanner_vision_model),
        "scanner_ocr_use_ai": bool(settings.scanner_ocr_use_ai),
        "scanner_auto_deskew": bool(settings.scanner_auto_deskew),
    }


class ScannerConfigUpdate(BaseModel):
    scanner_enabled: bool | None = None
    scanner_base_url: str | None = None
    scanner_allowed_hosts: str | None = None
    scanner_api_token: str | None = None
    scanner_default_dpi: int | None = Field(default=None, ge=100, le=600)
    scanner_default_source: Literal["adf_duplex", "adf_simplex", "flatbed"] | None = None
    scanner_default_color_mode: Literal["color", "gray", "lineart"] | None = None
    scanner_blank_threshold: float | None = Field(default=None, ge=0.0001, le=0.2)
    scanner_agy_bin: str | None = None
    scanner_agy_account: str | None = None
    scanner_vision_model: str | None = None
    scanner_ocr_use_ai: bool | None = None
    scanner_auto_deskew: bool | None = None


class StartScanJobRequest(BaseModel):
    source: Literal["adf_duplex", "adf_simplex", "flatbed"] = "adf_duplex"
    dpi: int = Field(default=300, ge=100, le=600)
    color_mode: Literal["color", "gray", "lineart"] = "color"
    page_size: Literal["a4", "letter", "legal", "auto"] = "a4"
    double_feed_detect: bool = True
    auto_drop_blank: bool = True
    auto_deskew: bool = True
    auto_ocr_title: bool = True
    auto_save: bool = False
    session_id: str | None = None
    customer_id: int | None = None
    order_id: int | None = None
    folder_id: int | None = None
    doc_type: str | None = None
    note: str | None = None
    title_override: str | None = None
    notify_telegram: bool = False


class PagePatchItem(BaseModel):
    page_id: str
    rotation: Literal[0, 90, 180, 270] | None = None
    excluded: bool | None = None


class PatchSessionPagesRequest(BaseModel):
    pages: list[PagePatchItem] | None = None
    rotate_all_delta: Literal[90, 180, 270] | None = None


class SaveSessionRequest(BaseModel):
    title: str = ""
    doc_type: str | None = None
    customer_id: int | None = None
    order_id: int | None = None
    folder_id: int | None = None
    note: str | None = None
    notify_telegram: bool = False


@router.get("/status")
def scanner_status(
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
):
    """Kiểm tra trạng thái AArch64 Scanner Gateway, thiết bị SANE, khóa bận và OCR/Vision."""
    return scanner.get_scanner_status(settings)


@router.get("/config")
def get_scanner_config(
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
):
    """Đọc cấu hình máy scan hiện tại (che scanner_api_token, chỉ báo đã đặt hay chưa)."""
    return _serialize_config(settings)


@router.put("/config")
def update_scanner_config(
    body: ScannerConfigUpdate,
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Cập nhật cấu hình động cho máy scan vào app_settings (Fernet cho token) và reload ngay."""
    raw = body.model_dump(exclude_unset=True)

    # Kiểm tra trước allowlist + URL trước khi lưu để chặn SSRF
    eff_hosts_str = (
        str(raw["scanner_allowed_hosts"])
        if "scanner_allowed_hosts" in raw and raw["scanner_allowed_hosts"] is not None
        else settings.scanner_allowed_hosts
    )
    eff_hosts = scanner.parse_allowed_hosts(eff_hosts_str) or {"77.88.207.29", "127.0.0.1", "localhost"}
    eff_url = (
        str(raw["scanner_base_url"])
        if "scanner_base_url" in raw and raw["scanner_base_url"] is not None
        else settings.scanner_base_url
    )
    try:
        validated_url = scanner.validate_scanner_base_url(eff_url, eff_hosts)
    except scanner.ScannerConfigError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    to_save: dict = {}
    for k, v in raw.items():
        if k == "scanner_api_token":
            if v is not None and str(v).strip():
                to_save[k] = str(v).strip()
            continue
        if k == "scanner_base_url":
            to_save[k] = validated_url
            continue
        if k == "scanner_agy_bin":
            if v is not None:
                cleaned_bin = str(v).strip()
                try:
                    to_save[k] = scanner.validate_agy_bin_path(cleaned_bin) if cleaned_bin else scanner.DEFAULT_SCANNER_AGY_BIN
                except scanner.ScannerConfigError as exc:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
            continue
        if k == "scanner_agy_account":
            if v is not None:
                cleaned_acc = str(v).strip()
                try:
                    to_save[k] = scanner.validate_agy_account(cleaned_acc) if cleaned_acc else scanner.DEFAULT_SCANNER_AGY_ACCOUNT
                except scanner.ScannerConfigError as exc:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
            continue
        if k == "scanner_vision_model":
            if v is not None:
                try:
                    to_save[k] = scanner.validate_vision_model(str(v))
                except scanner.ScannerConfigError as exc:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
            continue
        if v is not None:
            to_save[k] = v

    if to_save:
        settings_store.set_overrides(to_save)
        settings_store.reload_settings()
        audit.record(
            db,
            user.username,
            user.role,
            user.ip,
            "scanner_config_update",
            "scanner",
            ", ".join(sorted(k for k in to_save if k != "scanner_api_token"))[:180],
        )

    fresh = get_settings()
    return _serialize_config(fresh)


@router.post("/jobs")
def create_scan_job(
    body: StartScanJobRequest,
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Bắt đầu 1 tác vụ quét (hỗ trợ cả Xem trước, Quét nhanh Tự lưu và Quét nối thêm vào session_id)."""
    try:
        return scanner.start_scan_job(
            db,
            settings,
            source=body.source,
            dpi=body.dpi,
            color_mode=body.color_mode,
            page_size=body.page_size,
            double_feed_detect=body.double_feed_detect,
            auto_drop_blank=body.auto_drop_blank,
            auto_deskew=body.auto_deskew,
            auto_ocr_title=body.auto_ocr_title,
            auto_save=body.auto_save,
            session_id=body.session_id,
            customer_id=body.customer_id,
            order_id=body.order_id,
            folder_id=body.folder_id,
            doc_type=body.doc_type,
            note=body.note,
            title_override=body.title_override,
            notify_telegram=body.notify_telegram,
            user_info={
                "id": user.id,
                "username": user.username,
                "role": user.role,
                "ip": user.ip,
            },
        )
    except scanner.ScannerBusyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.detail) from exc
    except scanner.ScannerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (scanner.ScannerConfigError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except scanner.ScannerGatewayError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=error_detail("Không thể khởi tạo phiên quét trên máy scan từ xa", exc, "ksp.scanner"),
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error_detail("Lỗi khởi tạo tác vụ quét tài liệu", exc, "ksp.scanner"),
        ) from exc


@router.get("/jobs/{job_id}")
def poll_scan_job(
    job_id: str,
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
):
    """Theo dõi tiến độ quét, số trang đã nhận, kết quả OCR trang 1 và trạng thái auto-save."""
    try:
        return scanner.get_job_state(job_id, settings)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except scanner.ScannerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/jobs/{job_id}/cancel")
def cancel_scan_job(
    job_id: str,
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
):
    """Hủy tác vụ quét đang chạy trên máy scan từ xa."""
    try:
        return scanner.cancel_scan_job(job_id, settings)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except scanner.ScannerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/sessions/{session_id}")
def get_scan_session(
    session_id: str,
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
):
    """Khôi phục trạng thái phiên quét tạm (hỗ trợ F5 tải lại trang)."""
    try:
        return scanner.get_session_state(session_id, settings)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except scanner.ScannerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/sessions/{session_id}/pages/{page_id}/thumb")
def get_scan_page_thumb(
    session_id: str,
    page_id: str,
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
):
    """Ảnh thu nhỏ WebP same-origin của trang vừa quét (tuân thủ CSP img-src 'self')."""
    try:
        data, mime = scanner.get_session_page_image(session_id, page_id, kind="thumb", settings=settings)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except scanner.ScannerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(
        content=data,
        media_type=mime,
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/sessions/{session_id}/pages/{page_id}/preview")
def get_scan_page_preview(
    session_id: str,
    page_id: str,
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
):
    """Ảnh xem lớn JPEG same-origin của trang vừa quét."""
    try:
        data, mime = scanner.get_session_page_image(session_id, page_id, kind="preview", settings=settings)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except scanner.ScannerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(
        content=data,
        media_type=mime,
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.patch("/sessions/{session_id}/pages")
def patch_scan_session_pages(
    session_id: str,
    body: PatchSessionPagesRequest,
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
):
    """Cập nhật thứ tự trang, góc xoay (0/90/180/270), ẩn/khôi phục trang trắng hoặc xoay hàng loạt."""
    try:
        pages_payload = [p.model_dump() for p in body.pages] if body.pages is not None else None
        return scanner.update_session_pages(
            session_id,
            pages=pages_payload,
            rotate_all_delta=body.rotate_all_delta,
            settings=settings,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except scanner.ScannerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/sessions/{session_id}/ocr-title")
def rerun_scan_session_ocr_title(
    session_id: str,
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
):
    """Chạy lại OCR / Vision trích tiêu đề trên trang đầu tiên đang được chọn (áp dụng góc xoay hiện tại)."""
    try:
        return scanner.rerun_session_ocr_title(session_id, settings)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except scanner.ScannerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error_detail("Lỗi trích xuất tiêu đề OCR trang 1", exc, "ksp.scanner"),
        ) from exc


@router.post("/sessions/{session_id}/save")
def save_scan_session(
    session_id: str,
    body: SaveSessionRequest,
    background: BackgroundTasks,
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Đóng gói PDF lossless và lưu vào Kho hồ sơ KSP (+ tùy chọn gắn KSP Drive, NAS sync, Telegram)."""
    try:
        return scanner.save_session_to_vault(
            db,
            settings,
            session_id,
            title=body.title,
            doc_type=body.doc_type,
            customer_id=body.customer_id,
            order_id=body.order_id,
            folder_id=body.folder_id,
            note=body.note,
            notify_telegram=body.notify_telegram,
            username=user.username,
            user_role=user.role,
            user_ip=user.ip,
            user_id=user.id,
            schedule_nas_bg=background.add_task,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (scanner.ScannerNotFoundError, FileNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error_detail("Lỗi đóng gói và lưu tài liệu scan vào KSP", exc, "ksp.scanner"),
        ) from exc


@router.delete("/sessions/{session_id}")
def delete_scan_session(
    session_id: str,
    user: CurrentUser = Depends(require_scanner_access),
    settings: Settings = Depends(get_settings),
):
    """Hủy và dọn dẹp dữ liệu tạm của phiên quét."""
    try:
        return scanner.discard_session(session_id, settings)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
