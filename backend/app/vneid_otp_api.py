"""FastAPI router cho VNeID SMS OTP Webhook (iPhone Shortcuts -> Arm/Wait & Orphan Alarm)."""
from __future__ import annotations

import asyncio
import json
import secrets
from typing import Any, Optional
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import audit, settings_store, vneid_otp
from .auth import CurrentUser, require_admin
from .config import Settings, get_settings
from .db import get_session

router = APIRouter(prefix="/api/vneid-otp", tags=["vneid-otp"])

_MAX_WEBHOOK_BODY_BYTES = 4096


def _client_ip(request: Request) -> str:
    xff = (request.headers.get("x-forwarded-for") or "").strip()
    if xff:
        return xff.split(",")[0].strip()
    xri = (request.headers.get("x-real-ip") or "").strip()
    if xri:
        return xri
    return request.client.host if request.client else ""


def _extract_webhook_key(request: Request) -> str:
    for header in ("x-otp-key", "x-webhook-key"):
        val = (request.headers.get(header) or "").strip()
        if val:
            return val
    auth_header = (request.headers.get("authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return ""


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        return val.strip().lower() in ("1", "true", "yes", "on")
    return False


def _parse_webhook_payload(raw_bytes: bytes, request: Request) -> dict[str, Any]:
    if len(raw_bytes) > _MAX_WEBHOOK_BODY_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Noi dung webhook vuot qua 4KB")

    text_body = raw_bytes.decode("utf-8", errors="replace").strip()
    ctype = (request.headers.get("content-type") or "").lower()

    data: dict[str, Any] = {}
    if "application/json" in ctype or (text_body.startswith("{") and text_body.endswith("}")):
        if text_body:
            try:
                parsed = json.loads(text_body)
            except ValueError as exc:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "JSON webhook khong hop le") from exc
            if not isinstance(parsed, dict):
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Payload JSON phai la object")
            data = parsed
    elif "application/x-www-form-urlencoded" in ctype:
        qs = parse_qs(text_body, keep_blank_values=True)
        data = {k: (v[0] if v else "") for k, v in qs.items()}
    else:
        data = {"message": text_body}

    sender = str(
        data.get("sender")
        or data.get("from")
        or request.headers.get("x-otp-sender")
        or "VNeID"
    ).strip()
    message = str(
        data.get("message")
        or data.get("body")
        or data.get("text")
        or data.get("content")
        or data.get("sms")
        or ""
    ).strip()
    device = str(
        data.get("device")
        or request.headers.get("x-device-name")
        or "iPhone Shortcuts"
    ).strip()
    is_test = _parse_bool(data.get("test")) or _parse_bool(request.headers.get("x-otp-test"))
    simulate_orphan = _parse_bool(data.get("simulate_orphan")) or _parse_bool(
        request.headers.get("x-otp-simulate-orphan")
    )
    return {
        "sender": sender,
        "message": message,
        "device": device,
        "is_test": is_test,
        "simulate_orphan": simulate_orphan,
    }


class ArmSessionIn(BaseModel):
    purpose: str = Field(default="Đăng nhập VNeID", max_length=160)
    ttl_seconds: Optional[int] = Field(default=None, ge=30, le=300)
    force: bool = False


class DisarmSessionIn(BaseModel):
    session_id: Optional[str] = None
    reason: str = Field(default="manual", max_length=80)


@router.post("/webhook", summary="Nhan SMS OTP VNeID tu iPhone Shortcuts")
async def vneid_otp_webhook(
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    ip = _client_ip(request)
    supplied_key = _extract_webhook_key(request)
    vneid_otp.verify_webhook_key(supplied_key, settings.vneid_otp_webhook_key, ip)

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > _MAX_WEBHOOK_BODY_BYTES:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Noi dung webhook vuot qua 4KB")
        chunks.append(chunk)
    raw_bytes = b"".join(chunks)

    parsed = _parse_webhook_payload(raw_bytes, request)
    return vneid_otp.ingest_webhook_sms(
        sender=parsed["sender"],
        message=parsed["message"],
        device=parsed["device"],
        source_ip=ip,
        is_test=parsed["is_test"],
        simulate_orphan=parsed["simulate_orphan"],
        settings=settings,
        db=db,
    )


@router.post("/arm", summary="Mo cong lang nghe OTP VNeID (Admin/Agent)")
def arm_vneid_otp(
    payload: ArmSessionIn,
    request: Request,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    ttl = payload.ttl_seconds if payload.ttl_seconds is not None else settings.vneid_otp_default_ttl_seconds
    res = vneid_otp.arm_session(
        purpose=payload.purpose,
        requested_by=user.username,
        ttl_seconds=ttl,
        force=payload.force,
    )
    audit.record(
        db,
        user.username,
        user.role,
        _client_ip(request),
        "vneid_otp_arm",
        res["session_id"],
        f"ttl={ttl}s purpose={res['purpose'][:100]}",
    )
    return res


@router.post("/disarm", summary="Dong cong lang nghe OTP VNeID")
def disarm_vneid_otp(
    request: Request,
    payload: Optional[DisarmSessionIn] = None,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    body = payload or DisarmSessionIn()
    res = vneid_otp.disarm_session(session_id=body.session_id, reason=body.reason)
    audit.record(
        db,
        user.username,
        user.role,
        _client_ip(request),
        "vneid_otp_disarm",
        res.get("session_id") or "",
        body.reason,
    )
    return res


@router.get("/wait", summary="Cho va tieu thu duy nhat 1 lan ma OTP VNeID")
async def wait_vneid_otp(
    request: Request,
    session_id: str = Query(..., min_length=4, max_length=64),
    timeout: int = Query(default=90, ge=1, le=180),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    res = await asyncio.to_thread(vneid_otp.wait_and_consume, session_id, float(timeout))
    if res.get("status") == "consumed":
        audit.record(
            db,
            user.username,
            user.role,
            _client_ip(request),
            "vneid_otp_consumed",
            session_id,
            "consumed_and_wiped",
        )
    return res


@router.get("/status", summary="Xem trang thai cong lang nghe OTP (da che ma)")
def vneid_otp_status(
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    return vneid_otp.get_status(settings)


@router.post("/rotate-key", summary="Tao moi khoa bi mat webhook VNeID OTP")
def rotate_vneid_otp_key(
    request: Request,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    new_key = secrets.token_urlsafe(32)
    settings_store.set_overrides({"vneid_otp_webhook_key": new_key})
    settings_store.reload_settings()
    settings = get_settings()
    audit.record(
        db,
        user.username,
        user.role,
        _client_ip(request),
        "vneid_otp_rotate_key",
        "vneid_otp_webhook_key",
        "rotated_encrypted_key",
    )
    return {
        "ok": True,
        "webhook_key": new_key,
        "webhook_url": f"{settings.public_base_url.rstrip('/')}/api/vneid-otp/webhook",
    }
