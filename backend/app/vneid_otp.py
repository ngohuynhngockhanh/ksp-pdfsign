"""VNeID SMS OTP Webhook — Armed Single-Use Listener & Orphan Intrusion Alarm.

Thiet ke bao mat mac dinh "Dong" (Unarmed-by-default):
- Chi khi admin/agent goi POST /api/vneid-otp/arm truoc trong TTL (mac dinh 180s),
  SMS OTP den moi duoc giu tam trong RAM cho duy nhat 1 lan doc (/wait) roi xoa sach.
- Neu webhook nhan SMS khi KHONG co phien dang lang nghe (hoac da het han / da tieu thu),
  SMS bi danh dau "orphan" (tin nhan mo coi), ma OTP bi huy ngay lap tuc va he thong
  ban canh bao khan cap qua Telegram (KHONG ghi chuoi OTP tho ra disk, audit hay Telegram).
"""
from __future__ import annotations

import hmac
import html
import logging
import re
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from . import audit, telegram
from .config import Settings

logger = logging.getLogger(__name__)

_VN_TZ = timezone(timedelta(hours=7))
_MAX_SESSIONS = 20
_MAX_RECENT_EVENTS = 50
_BAD_AUTH_WINDOW_SECONDS = 300.0
_BAD_AUTH_LIMIT = 10

_OTP_CONTEXT_RE = re.compile(
    r"(?:mã\s*xác\s*nhận|mã\s*xác\s*thực|ma\s*xac\s*nhan|ma\s*xac\s*thuc|"
    r"mã\s*otp|ma\s*otp|otp|vneid|là|la)\D{0,25}(?<!\d)(\d{6})(?!\d)",
    re.IGNORECASE,
)
_OTP_FALLBACK_RE = re.compile(r"(?<!\d)(\d{6})(?!\d)")
_MASK_DIGITS_RE = re.compile(r"(?<!\d)\d{4,8}(?!\d)")


@dataclass
class ArmedSession:
    session_id: str
    purpose: str
    requested_by: str
    armed_at: datetime
    expires_at: datetime
    status: str = "armed"  # armed | received | consumed | disarmed | expired
    otp_code: Optional[str] = None
    sender: str = ""
    received_at: Optional[datetime] = None
    masked_preview: str = ""


_state_lock = threading.Lock()
_state_cond = threading.Condition(_state_lock)
_active_session: Optional[ArmedSession] = None
_sessions: dict[str, ArmedSession] = {}
_recent_events: deque[dict[str, Any]] = deque(maxlen=_MAX_RECENT_EVENTS)
_orphan_count: int = 0
_last_expired_at: Optional[datetime] = None
_bad_auth_attempts: dict[str, deque[float]] = {}


def reset_state_for_tests() -> None:
    """Dat lai trang thai RAM cho bo kiem thu tu dong."""
    global _active_session, _orphan_count, _last_expired_at
    with _state_cond:
        _active_session = None
        _sessions.clear()
        _recent_events.clear()
        _orphan_count = 0
        _last_expired_at = None
        _bad_auth_attempts.clear()
        _state_cond.notify_all()


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _format_vn(dt: Optional[datetime]) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_VN_TZ).strftime("%H:%M:%S %d/%m/%Y")


def extract_vneid_otp(message: str) -> Optional[str]:
    """Trich xuat ma OTP 6 chu so tu noi dung SMS VNeID."""
    text = str(message or "")
    if not text:
        return None
    m = _OTP_CONTEXT_RE.search(text)
    if m:
        return m.group(1)
    m2 = _OTP_FALLBACK_RE.search(text)
    return m2.group(1) if m2 else None


def mask_otp_text(text: str) -> str:
    """Che toan bo cum 4-8 chu so trong noi dung SMS truoc khi log hoac canh bao."""
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if not cleaned:
        return ""
    return _MASK_DIGITS_RE.sub("******", cleaned)


def verify_webhook_key(supplied: str, expected: str, ip: str) -> None:
    """Xac thuc khoa webhook theo thoi gian hang so (fail-closed + chong do khoa)."""
    expected_clean = (expected or "").strip()
    if not expected_clean:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Webhook VNeID OTP chưa được cấu hình khóa bảo mật",
        )

    ip_key = (ip or "unknown").strip() or "unknown"
    now_mono = time.monotonic()

    with _state_lock:
        bucket = _bad_auth_attempts.get(ip_key)
        if bucket is not None:
            cutoff = now_mono - _BAD_AUTH_WINDOW_SECONDS
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if not bucket:
                _bad_auth_attempts.pop(ip_key, None)
            elif len(bucket) >= _BAD_AUTH_LIMIT:
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    "Quá nhiều lần sai khóa webhook, vui lòng thử lại sau 5 phút",
                )

    supplied_clean = (supplied or "").strip()
    if not supplied_clean or not hmac.compare_digest(supplied_clean, expected_clean):
        with _state_lock:
            bucket = _bad_auth_attempts.setdefault(ip_key, deque())
            cutoff = now_mono - _BAD_AUTH_WINDOW_SECONDS
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            bucket.append(now_mono)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Khóa xác thực webhook không hợp lệ",
        )


def _prune_sessions_locked() -> None:
    while len(_sessions) > _MAX_SESSIONS:
        oldest_id = next(iter(_sessions))
        if _active_session is not None and _active_session.session_id == oldest_id:
            # Giu phien active, tim key cu nhat khac
            other = next((k for k in _sessions if k != oldest_id), None)
            if other is None:
                break
            oldest_id = other
        old = _sessions.pop(oldest_id)
        old.otp_code = None


def _expire_active_locked(now: datetime) -> bool:
    """Chuyen phien active qua han sang expired va xoa OTP (phai goi trong lock)."""
    global _active_session, _last_expired_at
    if _active_session is not None and _active_session.status == "armed" and now > _active_session.expires_at:
        _active_session.status = "expired"
        _active_session.otp_code = None
        _last_expired_at = _active_session.expires_at
        _active_session = None
        _state_cond.notify_all()
        return True
    return False


def _session_public_dict(s: ArmedSession, now: Optional[datetime] = None) -> dict[str, Any]:
    ref = now or _now_utc()
    rem = max(0, int((s.expires_at - ref).total_seconds()))
    return {
        "session_id": s.session_id,
        "purpose": s.purpose,
        "requested_by": s.requested_by,
        "status": s.status,
        "armed_at": s.armed_at.isoformat(),
        "expires_at": s.expires_at.isoformat(),
        "remaining_seconds": rem if s.status == "armed" else 0,
        "has_otp": bool(s.otp_code),
        "sender": s.sender,
        "received_at": s.received_at.isoformat() if s.received_at else None,
        "masked_preview": s.masked_preview,
    }


def _record_event_locked(
    *,
    kind: str,
    sender: str,
    device: str,
    masked_message: str,
    reason: str = "",
    session_id: str = "",
    now: datetime,
) -> None:
    _recent_events.appendleft(
        {
            "at": now.isoformat(),
            "at_vn": _format_vn(now),
            "kind": kind,
            "sender": (sender or "")[:80],
            "device": (device or "")[:80],
            "masked_message": (masked_message or "")[:240],
            "reason": reason,
            "session_id": session_id,
        }
    )


def _send_admin_telegram(settings: Settings, db: Session, text: str) -> int:
    """Gui thong bao Telegram toi cac Admin dang ket noi (luon tat loa TTS)."""
    if not telegram.is_configured(settings):
        return 0
    chats = telegram.admin_chat_ids(db)
    if not chats:
        return 0
    client = telegram.TelegramClient(settings)
    delivered = 0
    try:
        for chat_id in chats:
            try:
                client.send_message(chat_id, text, speak_tts=False, parse_mode="HTML")
                delivered += 1
            except Exception as exc:
                logger.warning("Gui Telegram canh bao VNeID OTP toi %s that bai: %s", chat_id, exc)
    finally:
        client.close()
    return delivered


def arm_session(
    *,
    purpose: str = "Đăng nhập VNeID",
    requested_by: str = "admin",
    ttl_seconds: int = 180,
    force: bool = False,
) -> dict[str, Any]:
    """Mo cong lang nghe OTP VNeID cho 1 phien duy nhat trong TTL 30..300s."""
    global _active_session
    ttl = max(30, min(300, int(ttl_seconds or 180)))
    clean_purpose = (purpose or "Đăng nhập VNeID").strip()[:160] or "Đăng nhập VNeID"
    clean_requester = (requested_by or "admin").strip()[:80] or "admin"
    now = _now_utc()

    with _state_cond:
        _expire_active_locked(now)
        if _active_session is not None and _active_session.status == "armed":
            if not force:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    f"Đang có phiên lắng nghe OTP khác ({_active_session.session_id}). "
                    "Hãy hoàn tất hoặc tắt phiên cũ trước.",
                )
            _active_session.status = "disarmed"
            _active_session.otp_code = None

        sid = f"vneid_{secrets.token_hex(8)}"
        sess = ArmedSession(
            session_id=sid,
            purpose=clean_purpose,
            requested_by=clean_requester,
            armed_at=now,
            expires_at=now + timedelta(seconds=ttl),
        )
        _active_session = sess
        _sessions[sid] = sess
        _prune_sessions_locked()
        _state_cond.notify_all()
        return {"ok": True, **_session_public_dict(sess, now)}


def disarm_session(session_id: Optional[str] = None, reason: str = "manual") -> dict[str, Any]:
    """Dong cong lang nghe va xoa sach ma OTP con trong RAM (neu co)."""
    global _active_session
    now = _now_utc()
    target_id = (session_id or "").strip()

    with _state_cond:
        _expire_active_locked(now)
        target: Optional[ArmedSession] = None
        if target_id:
            target = _sessions.get(target_id)
        else:
            target = _active_session

        if target is None:
            return {"ok": True, "disarmed": False, "reason": "no_active_session"}

        previous_status = target.status
        target.otp_code = None
        if target.status in ("armed", "received"):
            target.status = "disarmed"
        if _active_session is target:
            _active_session = None
        _state_cond.notify_all()
        return {
            "ok": True,
            "disarmed": True,
            "session_id": target.session_id,
            "previous_status": previous_status,
            "reason": reason,
        }


def wait_and_consume(session_id: str, timeout_seconds: float = 90.0) -> dict[str, Any]:
    """Cho den khi nhan duoc OTP cho phien armed; doc xong xoa sach ngay (single-use)."""
    global _active_session
    sid = (session_id or "").strip()
    if not sid:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Thieu session_id")

    timeout = max(1.0, min(180.0, float(timeout_seconds or 90.0)))
    deadline_mono = time.monotonic() + timeout

    with _state_cond:
        sess = _sessions.get(sid)
        if sess is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Khong tim thay phien lang nghe OTP")

        while True:
            now = _now_utc()
            if sess.status == "received" and sess.otp_code:
                code = sess.otp_code
                sess.otp_code = None
                sess.status = "consumed"
                if _active_session is sess:
                    _active_session = None
                return {
                    "ok": True,
                    "status": "consumed",
                    "session_id": sess.session_id,
                    "otp": code,
                    "sender": sess.sender,
                    "received_at": sess.received_at.isoformat() if sess.received_at else None,
                }

            if sess.status == "consumed":
                raise HTTPException(
                    status.HTTP_410_GONE,
                    "Mã OTP của phiên này đã được sử dụng và đã xóa khỏi bộ nhớ.",
                )

            if sess.status == "disarmed":
                return {"ok": False, "status": "disarmed", "session_id": sess.session_id}

            if sess.status == "expired" or now > sess.expires_at:
                _expire_active_locked(now)
                sess.status = "expired"
                sess.otp_code = None
                return {"ok": False, "status": "expired", "session_id": sess.session_id}

            rem_mono = deadline_mono - time.monotonic()
            rem_exp = max(0.0, (sess.expires_at - now).total_seconds())
            wait_for = min(rem_mono, rem_exp)
            if wait_for <= 0:
                if rem_exp <= 0:
                    _expire_active_locked(_now_utc())
                    sess.status = "expired"
                    sess.otp_code = None
                    return {"ok": False, "status": "expired", "session_id": sess.session_id}
                return {"ok": False, "status": "timeout", "session_id": sess.session_id, "armed": True}

            _state_cond.wait(timeout=wait_for)


def ingest_webhook_sms(
    *,
    sender: str,
    message: str,
    device: str,
    source_ip: str,
    is_test: bool,
    simulate_orphan: bool,
    settings: Settings,
    db: Session,
) -> dict[str, Any]:
    """Xu ly SMS VNeID gui tu iPhone Shortcuts: khop phien armed hoac bao dong mo coi."""
    global _active_session, _orphan_count, _last_expired_at
    now = _now_utc()
    clean_sender = (sender or "VNeID").strip()[:80] or "VNeID"
    clean_device = (device or "iPhone Shortcuts").strip()[:80] or "iPhone Shortcuts"
    raw_msg = str(message or "").strip()

    if is_test and not simulate_orphan:
        vn_now = _format_vn(now)
        tg_text = (
            "✅ <b>[TEST KẾT NỐI] Webhook VNeID OTP</b>\n"
            f"• Thời gian: <code>{html.escape(vn_now)}</code>\n"
            f"• Thiết bị: <code>{html.escape(clean_device)}</code>\n"
            "• Trạng thái: Kết nối HTTPS từ iPhone hoạt động bình thường (không ảnh hưởng phiên lắng nghe)."
        )
        delivered = _send_admin_telegram(settings, db, tg_text)
        with _state_cond:
            _record_event_locked(
                kind="test_ok",
                sender=clean_sender,
                device=clean_device,
                masked_message="Test ping",
                reason="connectivity_test",
                now=now,
            )
        audit.record(db, "webhook:iphone", "webhook", source_ip, "vneid_otp_test", clean_device, "test_ok")
        return {
            "ok": True,
            "mode": "test_ok",
            "alarm_sent": False,
            "delivered_count": delivered,
        }

    if not raw_msg:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Noi dung tin nhan SMS dang trong")

    otp = extract_vneid_otp(raw_msg)
    masked_msg = mask_otp_text(raw_msg)[:240]

    matched_session: Optional[ArmedSession] = None
    orphan_reason = ""

    with _state_cond:
        expired_just_now = _expire_active_locked(now)
        if not simulate_orphan and _active_session is not None and _active_session.status == "armed":
            if otp is None:
                _record_event_locked(
                    kind="no_otp",
                    sender=clean_sender,
                    device=clean_device,
                    masked_message=masked_msg,
                    reason="no_6_digit_otp",
                    session_id=_active_session.session_id,
                    now=now,
                )
                return {"ok": True, "mode": "no_otp", "otp_received": False}

            matched_session = _active_session
            matched_session.otp_code = otp
            matched_session.sender = clean_sender
            matched_session.received_at = now
            matched_session.masked_preview = masked_msg
            matched_session.status = "received"
            # Tu dong dong cong ngay sau khi khop 1 ma OTP
            _active_session = None
            _record_event_locked(
                kind="matched",
                sender=clean_sender,
                device=clean_device,
                masked_message=masked_msg,
                reason="armed_match",
                session_id=matched_session.session_id,
                now=now,
            )
            _state_cond.notify_all()
        else:
            if simulate_orphan:
                orphan_reason = "simulated_orphan_test"
            elif expired_just_now or (_last_expired_at is not None and (now - _last_expired_at) <= timedelta(hours=1)):
                orphan_reason = "session_expired"
            else:
                orphan_reason = "no_active_session"

            _orphan_count += 1
            _record_event_locked(
                kind="orphan",
                sender=clean_sender,
                device=clean_device,
                masked_message=masked_msg,
                reason=orphan_reason,
                now=now,
            )

    if matched_session is not None:
        audit.record(
            db,
            "webhook:iphone",
            "webhook",
            source_ip,
            "vneid_otp_received",
            matched_session.session_id,
            f"sender={clean_sender} preview={masked_msg[:180]}",
        )
        tg_info = (
            "✅ <b>[VNeID OTP] Đã tiếp nhận mã xác thực</b>\n"
            f"• Phiên: <b>{html.escape(matched_session.purpose)}</b> (<code>{html.escape(matched_session.session_id)}</code>)\n"
            f"• Thời gian: <code>{html.escape(_format_vn(now))}</code>\n"
            "• Trạng thái: Đã khớp yêu cầu chủ động và <b>tự động đóng cổng lắng nghe</b>."
        )
        _send_admin_telegram(settings, db, tg_info)
        return {
            "ok": True,
            "mode": "matched",
            "session_id": matched_session.session_id,
            "otp_received": True,
        }

    # Tin nhan mo coi (orphan): KHONG luu OTP, chi ghi audit da che & ban canh bao Telegram
    audit.record(
        db,
        "webhook:iphone",
        "webhook",
        source_ip,
        "vneid_otp_orphan",
        orphan_reason,
        f"sender={clean_sender} device={clean_device} preview={masked_msg[:180]}",
    )
    prefix = "🧪 <b>[TEST CẢNH BÁO]</b> " if simulate_orphan else ""
    reason_label = {
        "session_expired": "Phiên lắng nghe trước đó đã hết hạn (TTL)",
        "simulated_orphan_test": "Diễn tập kiểm tra cảnh báo SMS mồ côi từ iPhone",
    }.get(orphan_reason, "Không có phiên nào đang mở lắng nghe từ anh/hệ thống")

    alarm_text = (
        f"{prefix}🚨 <b>CẢNH BÁO BẢO MẬT VNeID — PHÁT HIỆN SMS OTP MỒ CÔI!</b>\n"
        f"• <b>Thời gian:</b> <code>{html.escape(_format_vn(now))}</code> (UTC+7)\n"
        f"• <b>Người gửi:</b> <code>{html.escape(clean_sender)}</code>\n"
        f"• <b>Thiết bị gửi:</b> <code>{html.escape(clean_device)}</code>\n"
        f"• <b>Lý do:</b> {html.escape(reason_label)}\n"
        f"• <b>Nội dung (đã che mã OTP):</b> <code>{html.escape(masked_msg)}</code>\n"
        "• <b>Xử lý:</b> Đã đánh dấu <b>MỒ CÔI</b> và <b>HỦY bỏ mã OTP ngay lập tức</b> (không lưu trữ). "
        "Nếu anh KHÔNG tự thao tác đăng nhập VNeID, hãy kiểm tra thiết bị và đổi mật khẩu ngay!"
    )
    delivered = _send_admin_telegram(settings, db, alarm_text)
    return {
        "ok": True,
        "mode": "orphan",
        "reason": orphan_reason,
        "alarm_sent": delivered > 0,
        "delivered_count": delivered,
        "otp_discarded": True,
    }


def get_status(settings: Settings) -> dict[str, Any]:
    """Tra ve trang thai hien tai (tuyet doi khong tra raw OTP)."""
    now = _now_utc()
    with _state_cond:
        _expire_active_locked(now)
        active = _session_public_dict(_active_session, now) if _active_session is not None else None
        events = list(_recent_events)[:15]
        orphans = _orphan_count

    return {
        "configured": bool((settings.vneid_otp_webhook_key or "").strip()),
        "webhook_url": f"{settings.public_base_url.rstrip('/')}/api/vneid-otp/webhook",
        "default_ttl_seconds": int(settings.vneid_otp_default_ttl_seconds or 180),
        "armed": active is not None and active.get("status") == "armed",
        "active_session": active,
        "orphan_count": orphans,
        "recent_events": events,
    }
