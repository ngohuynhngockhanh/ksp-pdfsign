"""Zalo Web automation bridge via Chrome AppleScript on MacBook Pro (SSH).

Uses the user's already-logged-in Chrome tab (`https://chat.zalo.me`) through
macOS `osascript` (`Allow JavaScript from Apple Events` must be enabled).
Zero cookie/token extraction, zero Chrome restarts, zero CAPTCHA/QR bypass.

Safety invariants:
  - Allowlisted SSH host and user only (`zalo_allowed_hosts`).
  - Explicit `thread_id` (or `self` for My Documents) + mandatory `#header` check
    before typing, attaching, or clicking Send (prevents duplicate-name mis-sends).
  - Optional `zalo_allowed_thread_ids` restriction, DB-backed `idempotency_key`,
    min-interval & per-minute anti-spam rate limiting, and `ZaloSendLog` audit.
  - Attachments staged via chunked base64 -> `DataTransfer` -> `ClipboardEvent('paste')`
    onto `#richInput` (verified on both PNG and PDF without native OS dialogs).
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import mimetypes
import os
import re
import subprocess
import tempfile
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import storage
from .config import Settings, get_settings
from .db import Customer, Document, ZaloSendLog, ZaloThread
from .security_utils import validate_allowed_host, validate_safe_token_str

logger = logging.getLogger("ksp_pdfsign.zalo")

DEFAULT_MAC_HOST = "192.168.30.77"
DEFAULT_MAC_USER = "macbookpro"
DEFAULT_SSH_KEY_PATH = "/home/ksp/.ssh/id_rsa_inut"
DEFAULT_SSH_CONFIG_PATH = "/home/ksp/.ssh/config"
MAX_TEXT_CHARS = 4000
MAX_FILENAME_CHARS = 120
UPLOAD_CHUNK_CHARS = 700_000
MAX_FILE_BYTES_CAP = 25 * 1024 * 1024

ALLOWED_EXTENSIONS = frozenset({
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".xlsx",
    ".xls",
    ".csv",
    ".docx",
    ".doc",
    ".txt",
    ".zip",
})

_GROUP_ID_RE = re.compile(r"^g(\d{5,30})$")
_FRIEND_ID_RE = re.compile(r"^(\d{5,30})$")
_GROUP_DOM_RE = re.compile(r"^group-item-(g\d{5,30})$")
_FRIEND_DOM_RE = re.compile(r"^friend-item-(\d{5,30})$")
_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,128}$")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_SELF_ALIASES = frozenset({"self", "me", "my_documents", "my-documents", "cloud", "filexfer"})
_SELF_HEADER_RE = re.compile(r"^(?:My Documents|Cloud của tôi)\b", re.IGNORECASE)

_send_lock = threading.Lock()
_last_send_monotonic = 0.0


class ZaloError(RuntimeError):
    """Operational error talking to Chrome Zalo Web on MacBook Pro."""


def _now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").replace("\u00a0", " ")).strip()


def allowed_mac_hosts(settings: Settings | None = None) -> set[str]:
    cfg = settings or get_settings()
    hosts = {"192.168.30.77", "macbookpro", "macbook"}
    default_host = str(getattr(cfg, "zalo_mac_host", "") or "").strip().lower()
    if default_host:
        hosts.add(default_host)
    for raw_list in (
        getattr(cfg, "zalo_allowed_hosts", "") or "",
        getattr(cfg, "allowed_ssh_hosts", "") or "",
    ):
        for item in raw_list.split(","):
            val = item.strip().lower()
            if val:
                hosts.add(val)
    return hosts


def validate_mac_target(settings: Settings | None = None, host: str | None = None) -> tuple[str, str]:
    cfg = settings or get_settings()
    raw_host = str(host or getattr(cfg, "zalo_mac_host", DEFAULT_MAC_HOST) or DEFAULT_MAC_HOST).strip()
    clean_host = validate_allowed_host(raw_host, allowed_mac_hosts(cfg))
    raw_user = str(getattr(cfg, "zalo_mac_user", DEFAULT_MAC_USER) or DEFAULT_MAC_USER).strip()
    clean_user = validate_safe_token_str(raw_user, pattern=r"^[A-Za-z0-9._-]{1,64}$", field="zalo_mac_user")
    return clean_user, clean_host


def normalize_thread_id(raw: str) -> dict[str, str]:
    """Normalize a caller thread identifier into canonical (thread_id, dom_id, kind)."""
    val = str(raw or "").strip()
    if not val:
        raise ValueError("thread_id không được để trống")
    if val.lower() in _SELF_ALIASES:
        return {"thread_id": "self", "dom_id": "self", "kind": "self"}
    m = _GROUP_DOM_RE.match(val)
    if m:
        tid = m.group(1)
        return {"thread_id": tid, "dom_id": f"group-item-{tid}", "kind": "group"}
    m = _FRIEND_DOM_RE.match(val)
    if m:
        tid = m.group(1)
        return {"thread_id": tid, "dom_id": f"friend-item-{tid}", "kind": "friend"}
    m = _GROUP_ID_RE.match(val)
    if m:
        return {"thread_id": val, "dom_id": f"group-item-{val}", "kind": "group"}
    m = _FRIEND_ID_RE.match(val)
    if m:
        return {"thread_id": val, "dom_id": f"friend-item-{val}", "kind": "friend"}
    raise ValueError(
        "thread_id không hợp lệ (chấp nhận 'self', 'g<số>' cho nhóm, '<số>' cho cá nhân, "
        "hoặc 'group-item-g<số>' / 'friend-item-<số>')."
    )


def parse_allowed_thread_ids(settings: Settings | None = None) -> set[str]:
    cfg = settings or get_settings()
    raw = str(getattr(cfg, "zalo_allowed_thread_ids", "") or "").strip()
    if not raw:
        return set()
    out: set[str] = set()
    for item in raw.split(","):
        tok = item.strip()
        if not tok:
            continue
        out.add(normalize_thread_id(tok)["thread_id"])
    return out


def ensure_thread_allowed(thread_id: str, settings: Settings | None = None) -> None:
    allow = parse_allowed_thread_ids(settings)
    if allow and thread_id not in allow:
        raise ValueError(f"thread_id '{thread_id}' không nằm trong danh sách zalo_allowed_thread_ids")


def validate_idempotency_key(raw: str | None) -> str | None:
    if raw is None:
        return None
    val = str(raw).strip()
    if not val:
        return None
    if not _IDEMPOTENCY_RE.match(val):
        raise ValueError("idempotency_key không hợp lệ (chỉ chấp nhận A-Za-z0-9._:/-, tối đa 128 ký tự)")
    return val


def sanitize_text(text: str, *, allow_empty: bool = False) -> str:
    cleaned = _CONTROL_RE.sub("", str(text or "")).replace("\r\n", "\n").replace("\r", "\n").strip()
    if not cleaned and not allow_empty:
        raise ValueError("Nội dung tin nhắn không được để trống")
    if len(cleaned) > MAX_TEXT_CHARS:
        raise ValueError(f"Nội dung tin nhắn vượt quá {MAX_TEXT_CHARS} ký tự")
    return cleaned


def sanitize_filename(name: str, fallback_ext: str = ".pdf") -> str:
    base = Path(str(name or "").replace("\\", "/")).name
    base = _CONTROL_RE.sub("", base).strip(" .")
    base = re.sub(r'[<>:"/\\|?*]+', "_", base)
    if not base:
        base = f"ksp-file{fallback_ext}"
    if len(base) > MAX_FILENAME_CHARS:
        stem = Path(base).stem[: MAX_FILENAME_CHARS - len(Path(base).suffix) - 1]
        base = f"{stem}{Path(base).suffix}"
    return base


def validate_attachment(
    data: bytes,
    filename: str,
    mime_type: str | None = None,
    *,
    max_bytes: int | None = None,
    settings: Settings | None = None,
) -> tuple[str, str]:
    cfg = settings or get_settings()
    limit = min(
        int(max_bytes or getattr(cfg, "zalo_max_file_bytes", 15 * 1024 * 1024) or 15 * 1024 * 1024),
        MAX_FILE_BYTES_CAP,
    )
    if not data:
        raise ValueError("Tệp đính kèm rỗng")
    if len(data) > limit:
        raise ValueError(f"Tệp đính kèm ({len(data)} B) vượt quá giới hạn {limit} B")
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Đuôi tệp '{ext or '(không có)'}' không nằm trong danh sách cho phép: "
            + ", ".join(sorted(ALLOWED_EXTENSIONS))
        )
    resolved_mime = str(mime_type or "").split(";", 1)[0].strip().lower()
    if not resolved_mime or resolved_mime == "application/octet-stream":
        guessed, _ = mimetypes.guess_type(safe_name)
        resolved_mime = guessed or "application/octet-stream"
    return safe_name, resolved_mime


def header_matches_expected(header_text: str, expected_name: str, kind: str) -> bool:
    norm_hdr = _normalize_ws(header_text)
    if not norm_hdr:
        return False
    if kind == "self":
        return bool(_SELF_HEADER_RE.match(norm_hdr))
    norm_exp = _normalize_ws(expected_name)
    if not norm_exp:
        return False
    hdr_low = norm_hdr.lower()
    exp_low = norm_exp.lower()
    if hdr_low == exp_low:
        return True
    if hdr_low.startswith(exp_low + " "):
        # Avoid "PYMID - INUT" matching "PYMID - INUT 2": allow member count or status suffix only
        rest = norm_hdr[len(norm_exp):].strip()
        if re.match(
            r"^(?:\d+\s+(?:thành\s+viên|giây|phút|giờ|ngày|tuần)|Vừa|Truy\s+cập|Đang|Hoạt\s+động|Online|Offline|Lưu\s+và\s+đồng\s+bộ|Tài\s+khoản|Doanh\s+nghiệp|Người\s+lạ|Chưa\s+kết\s+bạn)\b",
            rest,
            re.IGNORECASE,
        ):
            return True
    return False


def _ensure_enabled(settings: Settings) -> None:
    if not bool(getattr(cfg := settings, "zalo_enabled", True)):
        raise ValueError("Tính năng Zalo Web bridge đang tắt (zalo_enabled=false)")
    _ = cfg


def _ssh_base_args(settings: Settings, host: str) -> list[str]:
    user, clean_host = validate_mac_target(settings, host=host)
    args = [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=5",
        "-o",
        "StrictHostKeyChecking=accept-new",
    ]
    if os.path.exists(DEFAULT_SSH_CONFIG_PATH):
        args.extend(["-F", DEFAULT_SSH_CONFIG_PATH])
    key_path = str(getattr(settings, "zalo_ssh_key_path", DEFAULT_SSH_KEY_PATH) or "").strip()
    if key_path and os.path.exists(key_path):
        args.extend(["-i", key_path])
    args.extend([f"{user}@{clean_host}"])
    return args


def _scp_base_args(settings: Settings) -> list[str]:
    args = [
        "scp",
        "-q",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=5",
        "-o",
        "StrictHostKeyChecking=accept-new",
    ]
    if os.path.exists(DEFAULT_SSH_CONFIG_PATH):
        args.extend(["-F", DEFAULT_SSH_CONFIG_PATH])
    key_path = str(getattr(settings, "zalo_ssh_key_path", DEFAULT_SSH_KEY_PATH) or "").strip()
    if key_path and os.path.exists(key_path):
        args.extend(["-i", key_path])
    return args


def _run_remote_python(script: str, settings: Settings, *, host: str | None = None, timeout: int | None = None) -> str:
    clean_timeout = max(5, int(timeout or getattr(settings, "zalo_ssh_timeout", 30) or 30))
    cmd = [*_ssh_base_args(settings, host=host or settings.zalo_mac_host), "python3 -"]
    try:
        proc = subprocess.run(
            cmd,
            input=script,
            text=True,
            capture_output=True,
            timeout=clean_timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ZaloError(f"SSH tới MacBook Pro quá thời gian ({clean_timeout}s)") from exc
    except OSError as exc:
        raise ZaloError(f"Không chạy được lệnh ssh: {exc}") from exc
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()[:400]
        raise ZaloError(f"Lỗi thực thi trên MacBook Pro (rc={proc.returncode}): {err}")
    return proc.stdout.strip()


# Remote Python helper injected over stdin — ZERO cookie/token reads.
_REMOTE_JS_HELPER = r"""
import base64, json, subprocess, time

def run_js(js):
    b64 = base64.b64encode(js.encode("utf-8")).decode("ascii")
    wrapper = (
        '(() => { try { return String(eval(new TextDecoder().decode('
        'Uint8Array.from(atob("' + b64 + '"), c => c.charCodeAt(0))))); }'
        ' catch (e) { return JSON.stringify({__zaloJsError: String(e)}); } })()'
    )
    script = (
        'tell application "Google Chrome"\n'
        '  if not running then return "__CHROME_NOT_RUNNING__"\n'
        '  repeat with w from 1 to count of windows\n'
        '    repeat with t from 1 to count of tabs of window w\n'
        '      if URL of tab t of window w starts with "https://chat.zalo.me" then\n'
        '        return execute tab t of window w javascript ' + json.dumps(wrapper) + '\n'
        '      end if\n'
        '    end repeat\n'
        '  end repeat\n'
        '  return "__NO_ZALO_TAB__"\n'
        'end tell\n'
    )
    res = subprocess.run(["osascript", "-"], input=script, text=True, capture_output=True)
    if res.returncode != 0:
        raise RuntimeError("osascript_error: " + (res.stderr or "").strip()[:300])
    out = res.stdout.strip()
    if out in ("__CHROME_NOT_RUNNING__", "__NO_ZALO_TAB__"):
        return out
    try:
        parsed = json.loads(out)
        if isinstance(parsed, dict) and "__zaloJsError" in parsed:
            raise RuntimeError("js_error: " + str(parsed["__zaloJsError"])[:300])
        return parsed
    except json.JSONDecodeError:
        return out

def norm_ws(s):
    return " ".join(str(s or "").replace("\u00a0", " ").split()).strip()

def get_header():
    return run_js(r'''(document.querySelector("#header")?.innerText || "").replace(/\s+/g, " ").trim()''')

def header_matches(hdr, expected, kind):
    nh = norm_ws(hdr)
    if not nh:
        return False
    if kind == "self":
        import re
        return bool(re.match(r"^(?:My Documents|Cloud của tôi)\b", nh, re.IGNORECASE))
    ne = norm_ws(expected)
    if not ne:
        return False
    if nh.lower() == ne.lower():
        return True
    if nh.lower().startswith(ne.lower() + " "):
        import re
        rest = nh[len(ne):].strip()
        return bool(re.match(
            r"^(?:\d+\s+(?:thành\s+viên|giây|phút|giờ|ngày|tuần)|Vừa|Truy\s+cập|Đang|Hoạt\s+động|Online|Offline|Lưu\s+và\s+đồng\s+bộ|Tài\s+khoản|Doanh\s+nghiệp|Người\s+lạ|Chưa\s+kết\s+bạn)\b",
            rest, re.IGNORECASE
        ))
    return False

def clear_search():
    run_js(r'''(() => {
      const inp = document.querySelector("#contact-search-input, [data-id=\"txt_Main_Search\"]");
      if (!inp) return "ok";
      const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
      if (inp.value) {
        setter.call(inp, "");
        inp.dispatchEvent(new Event("input", { bubbles: true }));
        inp.dispatchEvent(new Event("change", { bubbles: true }));
      }
      inp.blur();
      return "ok";
    })()''')

def open_thread(dom_id, expected_name, kind):
    if kind == "self":
        res = run_js(r'''(() => {
          const nav = document.querySelector(".leftbar-tab[title=\"My Documents\"], [title=\"My Documents\"]");
          if (nav) { nav.click(); return JSON.stringify({ok: true, via: "nav"}); }
          const pinned = document.querySelector("[data-id=\"div_TabMsg_ThrdChFileXFER\"] .conv-item, [data-id=\"div_TabMsg_ThrdChFileXFER\"]");
          if (pinned) { pinned.click(); return JSON.stringify({ok: true, via: "pinned"}); }
          return JSON.stringify({ok: false, error: "not_found"});
        })()''')
        if not isinstance(res, dict) or not res.get("ok"):
            raise RuntimeError("Không tìm thấy hội thoại My Documents")
        for _ in range(10):
            time.sleep(0.35)
            hdr = get_header()
            if header_matches(hdr, "", "self"):
                return hdr
        raise RuntimeError(f"Không mở được My Documents (header hiện tại: {get_header()})")

    # Check if already on the exact target thread when caller provided expected_name?
    # Better to always open by exact dom_id via search so duplicate names never collide!
    if not expected_name:
        raise RuntimeError("Thiếu expected_name để tìm chính xác dom_id trên Zalo Web")
    # Build progressive search queries: full name first, then shorter prefix tokens
    # (Zalo Web search sometimes returns 0 results for long alias names like "Duy Le iNut PC"
    # while matching "Duy Le" cleanly). Matching ALWAYS checks exact `dom_id` + full `#header`.
    words = norm_ws(expected_name).split()
    search_candidates = []
    for cand in (
        norm_ws(expected_name),
        " ".join(words[:3]) if len(words) > 3 else "",
        " ".join(words[:2]) if len(words) > 2 else "",
        words[0] if len(words) > 1 else "",
    ):
        if cand and cand not in search_candidates:
            search_candidates.append(cand)

    dom_json = json.dumps(dom_id)
    clicked = None
    for q_text in search_candidates:
        q_json = json.dumps(q_text)
        run_js(f'''(() => {{
          const inp = document.querySelector("#contact-search-input, [data-id=\\"txt_Main_Search\\"]");
          if (!inp) throw new Error("no search input");
          inp.focus();
          Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set.call(inp, {q_json});
          inp.dispatchEvent(new Event("input", {{ bubbles: true }}));
          inp.dispatchEvent(new Event("change", {{ bubbles: true }}));
          return "ok";
        }})()''')
        for _ in range(8):
            time.sleep(0.3)
            res = run_js(f'''(() => {{
              const el = document.getElementById({dom_json});
              if (!el) return JSON.stringify({{found: false}});
              const nm = (el.innerText || "").replace(/\\s+/g, " ").trim();
              el.dispatchEvent(new MouseEvent("mousedown", {{ bubbles: true, cancelable: true }}));
              el.dispatchEvent(new MouseEvent("mouseup", {{ bubbles: true, cancelable: true }}));
              el.click();
              return JSON.stringify({{found: true, text: nm}});
            }})()''')
            if isinstance(res, dict) and res.get("found"):
                clicked = res
                break
        if clicked:
            break
    if not clicked:
        clear_search()
        raise RuntimeError(f"Không tìm thấy phần tử '{dom_id}' khi tìm '{expected_name}'")
    hdr = ""
    for _ in range(12):
        time.sleep(0.3)
        hdr = get_header()
        if header_matches(hdr, expected_name, kind):
            clear_search()
            return hdr
    clear_search()
    raise RuntimeError(f"Header không khớp sau khi mở '{dom_id}': kỳ vọng '{expected_name}', thực tế '{hdr}'")
"""


def _build_remote_script(payload: dict[str, Any], body: str) -> str:
    payload_b64 = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode("utf-8")).decode("ascii")
    return (
        _REMOTE_JS_HELPER
        + f'\nPAYLOAD = json.loads(base64.b64decode("{payload_b64}").decode("utf-8"))\n'
        + body
    )


def _check_tab_error(result: Any) -> Any:
    if result == "__CHROME_NOT_RUNNING__":
        raise ZaloError("Google Chrome chưa chạy trên MacBook Pro")
    if result == "__NO_ZALO_TAB__":
        raise ZaloError("Chưa mở tab Zalo Web (https://chat.zalo.me) trên Chrome MacBook Pro")
    return result


def _upsert_thread_cache(
    db: Session | None,
    *,
    thread_id: str,
    dom_id: str,
    kind: str,
    name: str,
    member_count: int | None = None,
) -> None:
    if db is None or not thread_id or not name:
        return
    clean_name = _normalize_ws(name)[:255]
    if not clean_name:
        return
    row = db.scalar(select(ZaloThread).where(ZaloThread.thread_id == thread_id))
    if row is None:
        row = ZaloThread(
            thread_id=thread_id,
            dom_id=dom_id,
            kind=kind,
            name=clean_name,
            member_count=member_count,
            last_seen_at=_now_naive(),
        )
        db.add(row)
    else:
        row.dom_id = dom_id or row.dom_id
        row.kind = kind or row.kind
        row.name = clean_name
        if member_count is not None:
            row.member_count = member_count
        row.last_seen_at = _now_naive()
    db.commit()


def _resolve_expected_name(
    db: Session | None,
    norm: dict[str, str],
    expected_name: str | None = None,
) -> str:
    if norm["kind"] == "self":
        return "My Documents"
    explicit = _normalize_ws(expected_name or "")
    if explicit:
        return explicit
    if db is not None:
        cached = db.scalar(select(ZaloThread).where(ZaloThread.thread_id == norm["thread_id"]))
        if cached and cached.name:
            return cached.name
    raise ValueError(
        f"Chưa biết tên hiển thị cho thread_id '{norm['thread_id']}'. "
        "Hãy gọi /api/zalo/search?q=... trước để lưu cache hoặc truyền expected_name."
    )


def _check_idempotency(db: Session, idem_key: str | None) -> ZaloSendLog | None:
    if not idem_key:
        return None
    return db.scalar(select(ZaloSendLog).where(ZaloSendLog.idempotency_key == idem_key))


def _check_rate_limit(db: Session, settings: Settings) -> None:
    global _last_send_monotonic
    min_interval = max(0.0, float(getattr(settings, "zalo_min_send_interval_seconds", 2.0) or 0.0))
    max_per_min = max(1, int(getattr(settings, "zalo_max_sends_per_minute", 12) or 12))
    now_mono = time.monotonic()
    with _send_lock:
        if min_interval > 0 and _last_send_monotonic > 0:
            elapsed = now_mono - _last_send_monotonic
            if elapsed < min_interval:
                raise ValueError(
                    f"Gửi quá nhanh — vui lòng chờ {min_interval - elapsed:.1f}s (chống spam Zalo)."
                )
        cutoff = _now_naive() - timedelta(seconds=60)
        recent_count = db.scalar(
            select(func.count(ZaloSendLog.id)).where(
                ZaloSendLog.created_at >= cutoff,
                ZaloSendLog.status.in_(("sent", "received", "uploading")),
            )
        ) or 0
        if recent_count >= max_per_min:
            raise ValueError(f"Đã đạt giới hạn {max_per_min} tin/phút để bảo vệ tài khoản Zalo.")
        _last_send_monotonic = now_mono


def _record_log(
    db: Session,
    *,
    idempotency_key: str | None,
    thread_id: str,
    thread_name: str,
    kind: str,
    message_preview: str = "",
    filename: str = "",
    file_doc_pk: int | None = None,
    file_bytes: int | None = None,
    file_sha256: str = "",
    zalo_msg_id: str = "",
    status: str = "sent",
    error: str = "",
    created_by: str = "",
) -> ZaloSendLog:
    row = ZaloSendLog(
        idempotency_key=idempotency_key,
        thread_id=thread_id,
        thread_name=thread_name[:255],
        kind=kind,
        message_preview=_normalize_ws(message_preview)[:500],
        filename=filename[:255],
        file_doc_pk=file_doc_pk,
        file_bytes=file_bytes,
        file_sha256=file_sha256,
        zalo_msg_id=zalo_msg_id[:64],
        status=status[:32],
        error=str(error or "")[:500],
        created_by=str(created_by or "")[:100],
        created_at=_now_naive(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def serialize_send_log(row: ZaloSendLog) -> dict[str, Any]:
    return {
        "id": row.id,
        "idempotency_key": row.idempotency_key,
        "thread_id": row.thread_id,
        "thread_name": row.thread_name,
        "kind": row.kind,
        "message_preview": row.message_preview,
        "filename": row.filename,
        "file_doc_pk": row.file_doc_pk,
        "file_bytes": row.file_bytes,
        "file_sha256": row.file_sha256,
        "zalo_msg_id": row.zalo_msg_id,
        "status": row.status,
        "error": row.error,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def get_status(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    _ensure_enabled(cfg)
    user, host = validate_mac_target(cfg)
    body = r"""
res = run_js(r'''(() => {
  const hdr = (document.querySelector("#header")?.innerText || "").replace(/\s+/g, " ").trim();
  const ri = document.querySelector("#richInput");
  const clearAll = Array.from(document.querySelectorAll("span, div, button")).some(
    e => e.children.length === 0 && /^Xoá tất cả|Xóa tất cả$/i.test((e.innerText || "").trim())
  );
  const unreadBadges = document.querySelectorAll(".z-conv-message.--unread, .z-noti-badge.--counter").length;
  const knownThreadCount = Object.keys(localStorage).filter(k => k.endsWith("_lastReceiveTs")).length;
  return JSON.stringify({
    ok: true,
    url: location.href,
    title: document.title,
    active_header: hdr,
    has_rich_input: !!ri,
    draft_text_len: ri ? (ri.innerText || "").trim().length : 0,
    has_pending_attachment: clearAll,
    has_send_button: !!document.querySelector(".send-msg-btn"),
    visible_unread_badges: unreadBadges,
    known_thread_count: knownThreadCount,
    visibility_state: document.visibilityState,
    window_focused: document.hasFocus(),
  });
})()''')
print(json.dumps(res if isinstance(res, dict) else {"raw_error": res}, ensure_ascii=False))
"""
    raw = _run_remote_python(_build_remote_script({}, body), cfg, host=host, timeout=15)
    parsed = json.loads(raw)
    if "raw_error" in parsed:
        err = _check_tab_error(parsed["raw_error"])
        raise ZaloError(str(err))
    return {
        **parsed,
        "bridge_host": f"{user}@{host}",
        "allowed_thread_ids": sorted(parse_allowed_thread_ids(cfg)),
        "min_send_interval_seconds": float(getattr(cfg, "zalo_min_send_interval_seconds", 2.0) or 0.0),
        "max_sends_per_minute": int(getattr(cfg, "zalo_max_sends_per_minute", 12) or 12),
        "max_file_bytes": int(getattr(cfg, "zalo_max_file_bytes", 15 * 1024 * 1024) or 15 * 1024 * 1024),
    }


def list_threads(
    *,
    limit: int = 20,
    unread_only: bool = False,
    settings: Settings | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    _ensure_enabled(cfg)
    safe_limit = max(1, min(int(limit or 20), 50))
    body = r"""
res = run_js(r'''(() => {
  const items = Array.from(document.querySelectorAll("#conversationListId .msg-item")).map((it, idx) => {
    const dataId = it.getAttribute("data-id") || "";
    const name = (it.querySelector(".conv-item-title__name")?.innerText || "").replace(/\s+/g, " ").trim();
    const preview = (it.querySelector(".z-conv-message__preview-message")?.innerText || "").replace(/\s+/g, " ").trim().slice(0, 140);
    const time = (it.querySelector(".preview-time")?.innerText || "").trim();
    const isUnread = !!it.querySelector(".z-conv-message.--unread, .z-noti-badge.--counter");
    const isPinned = (it.className || "").includes("pinned");
    const badgeIcon = it.querySelector(".z-noti-badge__content");
    let unreadLabel = null;
    if (badgeIcon) {
      const m = (badgeIcon.className || "").match(/fa-([0-9]+(?:plus)?)_/i);
      unreadLabel = m ? m[1] : "unread";
    }
    return {
      index: idx,
      is_self: dataId === "div_TabMsg_ThrdChFileXFER",
      name,
      preview,
      time,
      is_unread: isUnread,
      unread_label: unreadLabel,
      is_pinned: isPinned,
    };
  });
  return JSON.stringify({ ok: true, threads: items });
})()''')
if not isinstance(res, dict):
    print(json.dumps({"raw_error": res}, ensure_ascii=False))
else:
    threads = res.get("threads", [])
    if PAYLOAD["unread_only"]:
        threads = [t for t in threads if t.get("is_unread")]
    print(json.dumps({"ok": True, "count": len(threads[:PAYLOAD["limit"]]), "threads": threads[:PAYLOAD["limit"]]}, ensure_ascii=False))
"""
    raw = _run_remote_python(
        _build_remote_script({"limit": safe_limit, "unread_only": bool(unread_only)}, body),
        cfg,
        timeout=15,
    )
    parsed = json.loads(raw)
    if "raw_error" in parsed:
        raise ZaloError(str(_check_tab_error(parsed["raw_error"])))
    return parsed


def search_threads(
    query: str,
    *,
    db: Session | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    _ensure_enabled(cfg)
    clean_q = sanitize_text(query)
    if len(clean_q) > 120:
        raise ValueError("Từ khóa tìm kiếm tối đa 120 ký tự")
    body = r"""
q_json = json.dumps(PAYLOAD["query"])
probe = run_js(f'''(() => {{
  const inp = document.querySelector("#contact-search-input, [data-id=\\"txt_Main_Search\\"]");
  if (!inp) return JSON.stringify({{error: "no_search_input"}});
  inp.focus();
  Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set.call(inp, {q_json});
  inp.dispatchEvent(new Event("input", {{ bubbles: true }}));
  inp.dispatchEvent(new Event("change", {{ bubbles: true }}));
  return JSON.stringify({{ok: true}});
}})()''')
if not isinstance(probe, dict):
    print(json.dumps({"raw_error": probe}, ensure_ascii=False))
    raise SystemExit(0)
time.sleep(1.3)
res = run_js(r'''(() => {
  const seen = new Set();
  const out = [];
  const items = Array.from(document.querySelectorAll("#searchResultList .conv-item, [id^=\"group-item-\"], [id^=\"friend-item-\"]"));
  for (const el of items) {
    const id = el.id || "";
    if (!id || seen.has(id)) continue;
    if (!id.startsWith("group-item-g") && !id.startsWith("friend-item-")) continue;
    seen.add(id);
    const kind = id.startsWith("group-item-") ? "group" : "friend";
    const tid = id.replace(/^group-item-/, "").replace(/^friend-item-/, "");
    const titleEl = el.querySelector(".conv-item-title__name, .truncate");
    const name = (titleEl ? titleEl.innerText : el.innerText || "").replace(/\s+/g, " ").trim().slice(0, 180);
    if (!name) continue;
    out.push({ thread_id: tid, dom_id: id, kind, name });
  }
  return JSON.stringify({ ok: true, matches: out });
})()''')
clear_search()
if not isinstance(res, dict):
    print(json.dumps({"raw_error": res}, ensure_ascii=False))
else:
    print(json.dumps({"ok": True, "query": PAYLOAD["query"], "count": len(res.get("matches", [])), "matches": res.get("matches", [])}, ensure_ascii=False))
"""
    raw = _run_remote_python(_build_remote_script({"query": clean_q}, body), cfg, timeout=20)
    parsed = json.loads(raw)
    if "raw_error" in parsed:
        raise ZaloError(str(_check_tab_error(parsed["raw_error"])))
    for item in parsed.get("matches", []):
        _upsert_thread_cache(
            db,
            thread_id=item["thread_id"],
            dom_id=item["dom_id"],
            kind=item["kind"],
            name=item["name"],
        )
    return parsed


def open_and_read_messages(
    thread_id: str,
    *,
    db: Session | None = None,
    expected_name: str | None = None,
    limit: int = 30,
    scroll_up_steps: int = 0,
    settings: Settings | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    _ensure_enabled(cfg)
    norm = normalize_thread_id(thread_id)
    exp_name = _resolve_expected_name(db, norm, expected_name)
    safe_limit = max(1, min(int(limit or 30), 100))
    safe_scrolls = max(0, min(int(scroll_up_steps or 0), 5))
    body = r"""
hdr = open_thread(PAYLOAD["dom_id"], PAYLOAD["expected_name"], PAYLOAD["kind"])
for _ in range(PAYLOAD["scroll_up_steps"]):
    run_js(r'''(() => {
      const sc = document.querySelector("#messageViewScroll, .message-view__scroll > div");
      if (sc) sc.scrollTop = 0;
      return "ok";
    })()''')
    time.sleep(0.9)

res = run_js(r'''(() => {
  const headerText = (document.querySelector("#header")?.innerText || "").replace(/\s+/g, " ").trim();
  const mMem = headerText.match(/(\d+)\s+thành\s+viên/i);
  const memberCount = mMem ? Number(mMem[1]) : null;
  const msgs = Array.from(document.querySelectorAll(".chat-message")).map(m => {
    const id = m.id || "";
    const tsMatch = id.match(/(\d{13})$/);
    const ts = tsMatch ? Number(tsMatch[1]) : null;
    const isMe = /\bme\b/.test(m.className || "");
    const sender = (m.querySelector(".message-sender-name-wrapper, .sender-name")?.innerText || "").replace(/\s+/g, " ").trim() || null;
    const hasSticker = !!m.querySelector(".sticker, [data-id*=\"Sticker\"]");
    const hasFile = !!m.querySelector(".card--file, [data-id*=\"File\"], .file-message__content-info-preview-file");
    const imgCount = m.querySelectorAll("img.zimg-el, img.img-msg, [data-id*=\"Photo\"] img").length;
    const textEl = m.querySelector(".text, [data-id*=\"Text\"], .card--text");
    const timeEl = (m.querySelector(".card-send-time__sendTime")?.innerText || "").trim() || null;
    const statusEl = (m.querySelector(".status, [class*=\"msg-status\"], .card-send-time__status")?.innerText || "").trim() || null;
    const rawText = (textEl ? textEl.innerText : m.innerText || "").replace(/\s+/g, " ").trim().slice(0, 600);
    return {
      id,
      ts,
      time_str: timeEl,
      is_me: isMe,
      sender,
      kind: hasSticker ? "sticker" : hasFile ? "file" : imgCount > 0 ? "image" : "text",
      img_count: imgCount,
      status: statusEl,
      text: rawText,
    };
  });
  return JSON.stringify({
    ok: true,
    header_text: headerText,
    member_count: memberCount,
    total_loaded: msgs.length,
    messages: msgs,
  });
})()''')
if not isinstance(res, dict):
    print(json.dumps({"raw_error": res}, ensure_ascii=False))
else:
    msgs = res.get("messages", [])[-PAYLOAD["limit"]:]
    print(json.dumps({
        "ok": True,
        "thread_id": PAYLOAD["thread_id"],
        "header_text": res.get("header_text", hdr),
        "member_count": res.get("member_count"),
        "total_loaded": res.get("total_loaded", 0),
        "count": len(msgs),
        "messages": msgs,
    }, ensure_ascii=False))
"""
    raw = _run_remote_python(
        _build_remote_script(
            {
                "thread_id": norm["thread_id"],
                "dom_id": norm["dom_id"],
                "kind": norm["kind"],
                "expected_name": exp_name,
                "limit": safe_limit,
                "scroll_up_steps": safe_scrolls,
            },
            body,
        ),
        cfg,
        timeout=30,
    )
    parsed = json.loads(raw)
    if "raw_error" in parsed:
        raise ZaloError(str(_check_tab_error(parsed["raw_error"])))
    for msg in parsed.get("messages", []):
        ts = msg.get("ts")
        if isinstance(ts, (int, float)) and ts > 1_000_000_000_000:
            msg["iso_time"] = datetime.fromtimestamp(ts / 1000.0, tz=timezone.utc).isoformat()
        else:
            msg["iso_time"] = None
    _upsert_thread_cache(
        db,
        thread_id=norm["thread_id"],
        dom_id=norm["dom_id"],
        kind=norm["kind"],
        name=exp_name,
        member_count=parsed.get("member_count"),
    )
    return parsed


def clear_composer(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    _ensure_enabled(cfg)
    body = r"""
res = run_js(r'''(() => {
  const btns = Array.from(document.querySelectorAll("span, div, button")).filter(
    e => e.children.length === 0 && /^Xoá tất cả|Xóa tất cả$/i.test((e.innerText || "").trim())
  );
  let clearedAttachments = false;
  if (btns.length) { btns[0].click(); clearedAttachments = true; }
  const ri = document.querySelector("#richInput");
  let clearedText = false;
  if (ri && (ri.innerText || "").trim().length > 0) {
    ri.focus();
    const sel = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(ri);
    sel.removeAllRanges();
    sel.addRange(range);
    document.execCommand("delete", false, null);
    ri.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "deleteContentBackward" }));
    clearedText = true;
  }
  return JSON.stringify({ ok: true, cleared_attachments: clearedAttachments, cleared_text: clearedText });
})()''')
print(json.dumps(res if isinstance(res, dict) else {"raw_error": res}, ensure_ascii=False))
"""
    raw = _run_remote_python(_build_remote_script({}, body), cfg, timeout=15)
    parsed = json.loads(raw)
    if "raw_error" in parsed:
        raise ZaloError(str(_check_tab_error(parsed["raw_error"])))
    return parsed


def send_text(
    db: Session,
    *,
    thread_id: str,
    text: str,
    expected_name: str | None = None,
    dry_run: bool = False,
    idempotency_key: str | None = None,
    created_by: str = "",
    settings: Settings | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    _ensure_enabled(cfg)
    norm = normalize_thread_id(thread_id)
    ensure_thread_allowed(norm["thread_id"], cfg)
    clean_text = sanitize_text(text)
    idem = validate_idempotency_key(idempotency_key)
    exp_name = _resolve_expected_name(db, norm, expected_name)

    existing = _check_idempotency(db, idem)
    if existing is not None:
        return {
            "ok": existing.status != "failed",
            "deduplicated": True,
            "log": serialize_send_log(existing),
        }

    if dry_run:
        # Verify thread can be opened & header matches, without typing or sending!
        info = open_and_read_messages(norm["thread_id"], db=db, expected_name=exp_name, limit=3, settings=cfg)
        log = _record_log(
            db,
            idempotency_key=None,  # do not burn caller idempotency_key on dry_run
            thread_id=norm["thread_id"],
            thread_name=exp_name,
            kind="text",
            message_preview=clean_text,
            status="dry_run",
            created_by=created_by,
        )
        return {
            "ok": True,
            "dry_run": True,
            "thread_id": norm["thread_id"],
            "header_text": info.get("header_text"),
            "text_length": len(clean_text),
            "log": serialize_send_log(log),
        }

    _check_rate_limit(db, cfg)
    body = r"""
hdr = open_thread(PAYLOAD["dom_id"], PAYLOAD["expected_name"], PAYLOAD["kind"])
if not header_matches(hdr, PAYLOAD["expected_name"], PAYLOAD["kind"]):
    raise RuntimeError(f"Header mismatch before send: {hdr}")

before = run_js(r'''(() => {
  const msgs = document.querySelectorAll(".chat-message");
  const last = msgs.length ? msgs[msgs.length - 1] : null;
  return JSON.stringify({ last_id: last ? last.id : "" });
})()''')
last_before = before.get("last_id", "") if isinstance(before, dict) else ""

text_json = json.dumps(PAYLOAD["text"], ensure_ascii=True)
typed = run_js(f'''(() => {{
  const hdr = (document.querySelector("#header")?.innerText || "").replace(/\\s+/g, " ").trim();
  const ri = document.querySelector("#richInput");
  if (!ri) throw new Error("no richInput");
  const selectRichInput = () => {{
    ri.focus();
    const sel = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(ri);
    sel.removeAllRanges();
    sel.addRange(range);
  }};
  selectRichInput();
  if ((ri.innerText || "").trim().length > 0) {{
    document.execCommand("delete", false, null);
    selectRichInput();
  }}
  const dt = new DataTransfer();
  dt.setData("text/plain", {text_json});
  const pasteEv = new ClipboardEvent("paste", {{ bubbles: true, cancelable: true, clipboardData: dt }});
  ri.dispatchEvent(pasteEv);
  return JSON.stringify({{ ok: true, hdr, pastePrevented: pasteEv.defaultPrevented, len: (ri.innerText || "").trim().length }});
}})()''')
if not isinstance(typed, dict) or not header_matches(typed.get("hdr", ""), PAYLOAD["expected_name"], PAYLOAD["kind"]):
    raise RuntimeError(f"Header mismatch after typing: {typed}")

time.sleep(0.25)
fallback_chk = run_js(f'''(() => {{
  const ri = document.querySelector("#richInput");
  if (!ri) return JSON.stringify({{ ok: false, len: 0 }});
  if ((ri.innerText || "").trim().length > 0) {{
    return JSON.stringify({{ ok: true, via: "paste", len: (ri.innerText || "").trim().length }});
  }}
  ri.focus();
  const sel = window.getSelection();
  const range = document.createRange();
  range.selectNodeContents(ri);
  sel.removeAllRanges();
  sel.addRange(range);
  document.execCommand("insertText", false, {text_json});
  ri.dispatchEvent(new InputEvent("input", {{ bubbles: true, inputType: "insertText", data: {text_json} }}));
  return JSON.stringify({{ ok: true, via: "insertText", len: (ri.innerText || "").trim().length }});
}})()''')
if not isinstance(fallback_chk, dict) or not fallback_chk.get("len"):
    raise RuntimeError(f"Không nhập được nội dung vào ô chat Zalo: {fallback_chk}")

sent = None
for _ in range(10):
    sent = run_js(r'''(() => {
      const btn = document.querySelector(".send-msg-btn, [title=\"Gửi\"], [title=\"Send\"]");
      if (!btn) return JSON.stringify({ ok: false, error: "no_send_btn" });
      btn.click();
      return JSON.stringify({ ok: true });
    })()''')
    if isinstance(sent, dict) and sent.get("ok"):
        break
    time.sleep(0.15)
if not isinstance(sent, dict) or not sent.get("ok"):
    raise RuntimeError(f"Không bấm được nút Gửi: {sent}")

verified = {"zalo_msg_id": "", "status": "sent"}
for _ in range(16):
    time.sleep(0.35)
    chk = run_js(r'''(() => {
      const msgs = Array.from(document.querySelectorAll(".chat-message")).slice(-4);
      return JSON.stringify(msgs.map(m => ({
        id: m.id || "",
        is_me: /\bme\b/.test(m.className || ""),
        text: (m.innerText || "").replace(/\s+/g, " ").trim().slice(0, 180)
      })));
    })()''')
    if isinstance(chk, list):
        for m in reversed(chk):
            if m["is_me"] and m["id"] and m["id"] != last_before:
                txt = m.get("text", "")
                st = "Đã nhận" if "Đã nhận" in txt else ("Đã xem" if "Đã xem" in txt else ("Đã gửi" if "Đã gửi" in txt else ""))
                verified = {
                    "zalo_msg_id": m["id"],
                    "status": "received" if st in ("Đã nhận", "Đã xem") else "sent",
                    "status_label": st,
                }
                break
        if verified["zalo_msg_id"]:
            break

print(json.dumps({
    "ok": bool(verified["zalo_msg_id"]),
    "thread_id": PAYLOAD["thread_id"],
    "header_text": hdr,
    **verified,
}, ensure_ascii=False))
"""
    try:
        raw = _run_remote_python(
            _build_remote_script(
                {
                    "thread_id": norm["thread_id"],
                    "dom_id": norm["dom_id"],
                    "kind": norm["kind"],
                    "expected_name": exp_name,
                    "text": clean_text,
                },
                body,
            ),
            cfg,
            timeout=35,
        )
        parsed = json.loads(raw)
        if not parsed.get("ok"):
            raise ZaloError("Chưa xác nhận được tin nhắn mới xuất hiện trên Zalo Web sau khi bấm Gửi")
    except Exception as exc:
        _record_log(
            db,
            idempotency_key=idem,
            thread_id=norm["thread_id"],
            thread_name=exp_name,
            kind="text",
            message_preview=clean_text,
            status="failed",
            error=str(exc),
            created_by=created_by,
        )
        raise

    log = _record_log(
        db,
        idempotency_key=idem,
        thread_id=norm["thread_id"],
        thread_name=exp_name,
        kind="text",
        message_preview=clean_text,
        zalo_msg_id=parsed.get("zalo_msg_id", ""),
        status=parsed.get("status", "sent"),
        created_by=created_by,
    )
    _upsert_thread_cache(db, thread_id=norm["thread_id"], dom_id=norm["dom_id"], kind=norm["kind"], name=exp_name)
    return {**parsed, "deduplicated": False, "log": serialize_send_log(log)}


def send_file_bytes(
    db: Session,
    *,
    thread_id: str,
    data: bytes,
    filename: str,
    mime_type: str | None = None,
    caption: str = "",
    expected_name: str | None = None,
    doc_pk: int | None = None,
    dry_run: bool = False,
    idempotency_key: str | None = None,
    created_by: str = "",
    settings: Settings | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    _ensure_enabled(cfg)
    norm = normalize_thread_id(thread_id)
    ensure_thread_allowed(norm["thread_id"], cfg)
    safe_name, safe_mime = validate_attachment(data, filename, mime_type, settings=cfg)
    clean_caption = sanitize_text(caption, allow_empty=True)
    idem = validate_idempotency_key(idempotency_key)
    exp_name = _resolve_expected_name(db, norm, expected_name)
    sha256_hex = hashlib.sha256(data).hexdigest()

    existing = _check_idempotency(db, idem)
    if existing is not None:
        return {
            "ok": existing.status != "failed",
            "deduplicated": True,
            "log": serialize_send_log(existing),
        }

    if dry_run:
        info = open_and_read_messages(norm["thread_id"], db=db, expected_name=exp_name, limit=3, settings=cfg)
        log = _record_log(
            db,
            idempotency_key=None,
            thread_id=norm["thread_id"],
            thread_name=exp_name,
            kind="document" if doc_pk else "file",
            message_preview=clean_caption,
            filename=safe_name,
            file_doc_pk=doc_pk,
            file_bytes=len(data),
            file_sha256=sha256_hex,
            status="dry_run",
            created_by=created_by,
        )
        return {
            "ok": True,
            "dry_run": True,
            "thread_id": norm["thread_id"],
            "header_text": info.get("header_text"),
            "filename": safe_name,
            "mime_type": safe_mime,
            "file_bytes": len(data),
            "file_sha256": sha256_hex,
            "log": serialize_send_log(log),
        }

    _check_rate_limit(db, cfg)
    user, host = validate_mac_target(cfg)
    remote_dir = f"/tmp/ksp-zalo-{uuid.uuid4().hex}"
    remote_file = f"{remote_dir}/payload.bin"

    # Write local temp file securely and SCP to MacBook Pro so large PDFs never hit ARG_MAX
    try:
        with tempfile.TemporaryDirectory(prefix="ksp-zalo-") as tmp_dir:
            local_file = Path(tmp_dir) / "payload.bin"
            local_file.write_bytes(data)
            os.chmod(local_file, 0o600)
            _run_remote_python(
                f"import os; os.makedirs({json.dumps(remote_dir)}, mode=0o700, exist_ok=True); print('ok')",
                cfg,
                host=host,
                timeout=15,
            )
            scp_cmd = [*_scp_base_args(cfg), str(local_file), f"{user}@{host}:{remote_file}"]
            proc = subprocess.run(scp_cmd, text=True, capture_output=True, timeout=60, check=False)
            if proc.returncode != 0:
                raise ZaloError(f"SCP tệp sang MacBook Pro thất bại: {(proc.stderr or '').strip()[:300]}")

        body = r"""
import os, shutil
remote_dir = PAYLOAD["remote_dir"]
remote_file = PAYLOAD["remote_file"]
try:
    hdr = open_thread(PAYLOAD["dom_id"], PAYLOAD["expected_name"], PAYLOAD["kind"])
    if not header_matches(hdr, PAYLOAD["expected_name"], PAYLOAD["kind"]):
        raise RuntimeError(f"Header mismatch before attach: {hdr}")

    # Clear any stale draft in composer first
    run_js(r'''(() => {
      const btns = Array.from(document.querySelectorAll("span, div, button")).filter(
        e => e.children.length === 0 && /^Xoá tất cả|Xóa tất cả$/i.test((e.innerText || "").trim())
      );
      if (btns.length) btns[0].click();
      return "ok";
    })()''')
    time.sleep(0.25)

    before = run_js(r'''(() => {
      const msgs = document.querySelectorAll(".chat-message");
      const last = msgs.length ? msgs[msgs.length - 1] : null;
      return JSON.stringify({ last_id: last ? last.id : "" });
    })()''')
    last_before = before.get("last_id", "") if isinstance(before, dict) else ""

    with open(remote_file, "rb") as f:
        raw_b64 = base64.b64encode(f.read()).decode("ascii")

    chunk_size = PAYLOAD["chunk_size"]
    run_js("window.__kspZaloB64 = []; 'ok'")
    for idx in range(0, len(raw_b64), chunk_size):
        chunk = raw_b64[idx:idx + chunk_size]
        run_js("window.__kspZaloB64.push(" + json.dumps(chunk) + "); 'ok'")

    fname_json = json.dumps(PAYLOAD["filename"], ensure_ascii=False)
    mime_json = json.dumps(PAYLOAD["mime_type"])
    staged = run_js(f'''(() => {{
      try {{
        const fullB64 = (window.__kspZaloB64 || []).join("");
        const bin = atob(fullB64);
        const bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        const file = new File([bytes], {fname_json}, {{ type: {mime_json} }});
        const dt = new DataTransfer();
        dt.items.add(file);
        const ri = document.querySelector("#richInput");
        if (!ri) throw new Error("no richInput");
        ri.focus();
        const ev = new ClipboardEvent("paste", {{ bubbles: true, cancelable: true, clipboardData: dt }});
        ri.dispatchEvent(ev);
        return JSON.stringify({{ ok: true, defaultPrevented: ev.defaultPrevented, bytes: bytes.length }});
      }} finally {{
        delete window.__kspZaloB64;
      }}
    }})()''')
    if not isinstance(staged, dict) or not staged.get("defaultPrevented"):
        raise RuntimeError(f"Zalo Web không nhận tệp qua ClipboardEvent paste: {staged}")

    # Wait for attachment preview + Send button to become ready
    ready = False
    for _ in range(20):
        time.sleep(0.35)
        chk = run_js(r'''(() => {
          const btn = !!document.querySelector(".send-msg-btn");
          const hasPreview = Array.from(document.querySelectorAll("span, div, button")).some(
            e => e.children.length === 0 && /^Xoá tất cả|Xóa tất cả$/i.test((e.innerText || "").trim())
          );
          return JSON.stringify({ btn, hasPreview });
        })()''')
        if isinstance(chk, dict) and chk.get("btn") and chk.get("hasPreview"):
            ready = True
            break
    if not ready:
        raise RuntimeError("Hết thời gian chờ Zalo Web tạo khung xem trước tệp đính kèm")

    caption = PAYLOAD.get("caption") or ""
    if caption:
        cap_json = json.dumps(caption, ensure_ascii=True)
        run_js(f'''(() => {{
          const ri = document.querySelector("#richInput");
          if (!ri) return "no_ri";
          ri.focus();
          const sel = window.getSelection();
          const range = document.createRange();
          range.selectNodeContents(ri);
          sel.removeAllRanges();
          sel.addRange(range);
          const dt = new DataTransfer();
          dt.setData("text/plain", {cap_json});
          const pasteEv = new ClipboardEvent("paste", {{ bubbles: true, cancelable: true, clipboardData: dt }});
          ri.dispatchEvent(pasteEv);
          return "ok";
        }})()''')
        time.sleep(0.25)
        run_js(f'''(() => {{
          const ri = document.querySelector("#richInput");
          if (!ri || (ri.innerText || "").trim().length > 0) return "ok";
          ri.focus();
          const sel = window.getSelection();
          const range = document.createRange();
          range.selectNodeContents(ri);
          sel.removeAllRanges();
          sel.addRange(range);
          document.execCommand("insertText", false, {cap_json});
          ri.dispatchEvent(new InputEvent("input", {{ bubbles: true, inputType: "insertText", data: {cap_json} }}));
          return "fallback";
        }})()''')
        time.sleep(0.15)

    hdr_check = get_header()
    if not header_matches(hdr_check, PAYLOAD["expected_name"], PAYLOAD["kind"]):
        raise RuntimeError(f"Header mismatch before clicking Send: {hdr_check}")

    clicked = run_js(r'''(() => {
      const btn = document.querySelector(".send-msg-btn, [title=\"Gửi\"], [title=\"Send\"]");
      if (!btn) return JSON.stringify({ ok: false });
      btn.click();
      return JSON.stringify({ ok: true });
    })()''')
    if not isinstance(clicked, dict) or not clicked.get("ok"):
        raise RuntimeError("Không bấm được nút Gửi cho tệp đính kèm")

    verified = {"zalo_msg_id": "", "status": "uploading", "status_label": ""}
    for _ in range(30):
        time.sleep(0.45)
        chk = run_js(r'''(() => {
          const msgs = Array.from(document.querySelectorAll(".chat-message")).slice(-4);
          return JSON.stringify(msgs.map(m => ({
            id: m.id || "",
            is_me: /\bme\b/.test(m.className || ""),
            text: (m.innerText || "").replace(/\s+/g, " ").trim().slice(0, 180)
          })));
        })()''')
        if isinstance(chk, list):
            for m in reversed(chk):
                if m["is_me"] and m["id"] and m["id"] != last_before:
                    txt = m.get("text", "")
                    verified["zalo_msg_id"] = m["id"]
                    if "Đã có trên Cloud" in txt or "Đã nhận" in txt:
                        verified["status"] = "received" if "Đã nhận" in txt else "sent"
                        verified["status_label"] = "Đã có trên Cloud" if "Đã có trên Cloud" in txt else "Đã nhận"
                    elif "Đã gửi" in txt:
                        verified["status"] = "sent"
                        verified["status_label"] = "Đã gửi"
                    elif "Đang gửi" in txt:
                        verified["status"] = "uploading"
                        verified["status_label"] = "Đang gửi"
                    break
            if verified["zalo_msg_id"] and verified["status"] != "uploading":
                break

    print(json.dumps({
        "ok": bool(verified["zalo_msg_id"]),
        "thread_id": PAYLOAD["thread_id"],
        "header_text": hdr_check,
        "filename": PAYLOAD["filename"],
        "mime_type": PAYLOAD["mime_type"],
        **verified,
    }, ensure_ascii=False))
finally:
    shutil.rmtree(remote_dir, ignore_errors=True)
"""
        raw = _run_remote_python(
            _build_remote_script(
                {
                    "thread_id": norm["thread_id"],
                    "dom_id": norm["dom_id"],
                    "kind": norm["kind"],
                    "expected_name": exp_name,
                    "remote_dir": remote_dir,
                    "remote_file": remote_file,
                    "chunk_size": UPLOAD_CHUNK_CHARS,
                    "filename": safe_name,
                    "mime_type": safe_mime,
                    "caption": clean_caption,
                },
                body,
            ),
            cfg,
            host=host,
            timeout=max(60, int(getattr(cfg, "zalo_ssh_timeout", 30) or 30) + 30),
        )
        parsed = json.loads(raw)
        if not parsed.get("ok"):
            raise ZaloError("Chưa xác nhận được tệp mới xuất hiện trên Zalo Web sau khi gửi")
    except Exception as exc:
        # Best-effort remote cleanup if SCP failed before remote script finally ran
        try:
            _run_remote_python(
                f"import shutil; shutil.rmtree({json.dumps(remote_dir)}, ignore_errors=True); print('ok')",
                cfg,
                host=host,
                timeout=10,
            )
        except Exception:
            pass
        _record_log(
            db,
            idempotency_key=idem,
            thread_id=norm["thread_id"],
            thread_name=exp_name,
            kind="document" if doc_pk else "file",
            message_preview=clean_caption,
            filename=safe_name,
            file_doc_pk=doc_pk,
            file_bytes=len(data),
            file_sha256=sha256_hex,
            status="failed",
            error=str(exc),
            created_by=created_by,
        )
        raise

    log = _record_log(
        db,
        idempotency_key=idem,
        thread_id=norm["thread_id"],
        thread_name=exp_name,
        kind="document" if doc_pk else "file",
        message_preview=clean_caption,
        filename=safe_name,
        file_doc_pk=doc_pk,
        file_bytes=len(data),
        file_sha256=sha256_hex,
        zalo_msg_id=parsed.get("zalo_msg_id", ""),
        status=parsed.get("status", "sent"),
        created_by=created_by,
    )
    _upsert_thread_cache(db, thread_id=norm["thread_id"], dom_id=norm["dom_id"], kind=norm["kind"], name=exp_name)
    return {**parsed, "file_bytes": len(data), "file_sha256": sha256_hex, "deduplicated": False, "log": serialize_send_log(log)}


def send_document(
    db: Session,
    *,
    doc_pk: int,
    thread_id: str,
    prefer_signed: bool = True,
    caption: str = "",
    expected_name: str | None = None,
    dry_run: bool = False,
    idempotency_key: str | None = None,
    created_by: str = "",
    settings: Settings | None = None,
) -> dict[str, Any]:
    doc = db.get(Document, int(doc_pk))
    if doc is None:
        raise FileNotFoundError(f"Không tìm thấy hồ sơ id={doc_pk}")
    if prefer_signed and doc.signed_upload_id:
        raw_bytes, suffix = storage.read_doc_any(doc.signed_upload_id)
        filename = doc.signed_upload_name or doc.filename or f"document_{doc_pk}{suffix}"
    else:
        raw_bytes, suffix = storage.read_doc_any(doc.doc_id)
        filename = doc.filename or f"document_{doc_pk}{suffix}"
    if not Path(filename).suffix and suffix:
        filename = f"{filename}{suffix}"
    return send_file_bytes(
        db,
        thread_id=thread_id,
        data=raw_bytes,
        filename=filename,
        caption=caption,
        expected_name=expected_name,
        doc_pk=doc_pk,
        dry_run=dry_run,
        idempotency_key=idempotency_key,
        created_by=created_by,
        settings=settings,
    )


def list_send_logs(
    db: Session,
    *,
    thread_id: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    safe_limit = max(1, min(int(limit or 50), 200))
    stmt = select(ZaloSendLog).order_by(ZaloSendLog.id.desc()).limit(safe_limit)
    if thread_id:
        norm = normalize_thread_id(thread_id)
        stmt = (
            select(ZaloSendLog)
            .where(ZaloSendLog.thread_id == norm["thread_id"])
            .order_by(ZaloSendLog.id.desc())
            .limit(safe_limit)
        )
    return [serialize_send_log(row) for row in db.scalars(stmt).all()]


import unicodedata


def _fold_text(text: str) -> str:
    """Lowercase + strip Vietnamese diacritics for fast accent-insensitive search."""
    decomposed = unicodedata.normalize("NFD", str(text or "").replace("đ", "d").replace("Đ", "D"))
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return _normalize_ws(stripped).lower()


def normalize_tag(raw: str) -> str:
    """Normalize a single CRM Zalo tag into a clean lowercase slug (e.g. 'iNut PC' -> 'inut-pc')."""
    folded = _fold_text(raw)
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return slug[:48]


def normalize_tags(raw: str | list[str] | tuple[str, ...] | None) -> list[str]:
    if raw is None:
        return []
    parts: list[str]
    if isinstance(raw, str):
        parts = [p for p in re.split(r"[,;\n]+", raw) if p.strip()]
    else:
        parts = [str(p) for p in raw if str(p or "").strip()]
    out: list[str] = []
    seen: set[str] = set()
    for p in parts:
        slug = normalize_tag(p)
        if slug and slug not in seen:
            seen.add(slug)
            out.append(slug)
    out.sort()
    return out


def parse_stored_tags(raw: str | None) -> list[str]:
    return normalize_tags(raw or "")


def format_stored_tags(tags: list[str]) -> str:
    return ",".join(tags)


def validate_follow_up_date(raw: str | None) -> str:
    val = str(raw or "").strip()
    if not val:
        return ""
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", val):
        raise ValueError("follow_up_at phải có định dạng YYYY-MM-DD (hoặc chuỗi rỗng để xóa).")
    datetime.strptime(val, "%Y-%m-%d")
    return val


def serialize_zalo_thread(row: ZaloThread, customer: Customer | None = None) -> dict[str, Any]:
    return {
        "thread_id": row.thread_id,
        "dom_id": row.dom_id,
        "kind": row.kind,
        "name": row.name,
        "member_count": row.member_count,
        "customer_id": row.customer_id,
        "customer": (
            {
                "id": customer.id,
                "name": customer.name,
                "tax_code": customer.tax_code,
                "contact": customer.contact,
            }
            if customer is not None
            else None
        ),
        "tags": parse_stored_tags(row.tags),
        "note": row.note or "",
        "follow_up_at": row.follow_up_at or "",
        "last_seen_at": row.last_seen_at.isoformat() if row.last_seen_at else None,
    }


def update_thread_meta(
    db: Session,
    thread_id: str,
    *,
    expected_name: str | None = None,
    customer_id: int | None = None,
    clear_customer: bool = False,
    tags: list[str] | str | None = None,
    add_tags: list[str] | str | None = None,
    remove_tags: list[str] | str | None = None,
    note: str | None = None,
    follow_up_at: str | None = None,
) -> dict[str, Any]:
    norm = normalize_thread_id(thread_id)
    row = db.scalar(select(ZaloThread).where(ZaloThread.thread_id == norm["thread_id"]))
    if row is None:
        if norm["kind"] != "self" and not _normalize_ws(expected_name or ""):
            raise ValueError(
                f"thread_id '{norm['thread_id']}' chưa có trong cache zalo_threads — "
                "hãy gọi /api/zalo/search trước hoặc truyền expected_name."
            )
        row = ZaloThread(
            thread_id=norm["thread_id"],
            dom_id=norm["dom_id"],
            kind=norm["kind"],
            name="My Documents" if norm["kind"] == "self" else _normalize_ws(expected_name or "")[:255],
            last_seen_at=_now_naive(),
        )
        db.add(row)
    elif expected_name and _normalize_ws(expected_name):
        row.name = _normalize_ws(expected_name)[:255]

    if clear_customer:
        row.customer_id = None
    elif customer_id is not None:
        cust = db.get(Customer, int(customer_id))
        if cust is None:
            raise FileNotFoundError(f"Không tìm thấy khách hàng id={customer_id}")
        row.customer_id = cust.id

    current_tags = set(parse_stored_tags(row.tags))
    if tags is not None:
        current_tags = set(normalize_tags(tags))
    if add_tags is not None:
        current_tags.update(normalize_tags(add_tags))
    if remove_tags is not None:
        current_tags.difference_update(normalize_tags(remove_tags))
    row.tags = format_stored_tags(sorted(current_tags))

    if note is not None:
        row.note = _CONTROL_RE.sub("", str(note)).strip()[:1000]
    if follow_up_at is not None:
        row.follow_up_at = validate_follow_up_date(follow_up_at)

    row.last_seen_at = _now_naive()
    db.commit()
    db.refresh(row)
    cust_obj = db.get(Customer, row.customer_id) if row.customer_id else None
    return serialize_zalo_thread(row, cust_obj)


def list_cached_threads(
    db: Session,
    *,
    q: str | None = None,
    tag: str | None = None,
    customer_id: int | None = None,
    due_only: bool = False,
    limit: int = 100,
) -> list[dict[str, Any]]:
    safe_limit = max(1, min(int(limit or 100), 500))
    rows = db.scalars(select(ZaloThread).order_by(ZaloThread.last_seen_at.desc())).all()
    cust_ids = {r.customer_id for r in rows if r.customer_id}
    customers_map: dict[int, Customer] = {}
    if cust_ids:
        for c in db.scalars(select(Customer).where(Customer.id.in_(cust_ids))).all():
            customers_map[c.id] = c

    want_tag = normalize_tag(tag) if tag and str(tag).strip() else ""
    want_q = _fold_text(q) if q and str(q).strip() else ""
    today_iso = _now_naive().strftime("%Y-%m-%d")

    out: list[dict[str, Any]] = []
    for r in rows:
        if customer_id is not None and r.customer_id != int(customer_id):
            continue
        r_tags = parse_stored_tags(r.tags)
        if want_tag and want_tag not in r_tags:
            continue
        if due_only and (not r.follow_up_at or r.follow_up_at > today_iso):
            continue
        cust = customers_map.get(r.customer_id) if r.customer_id else None
        if want_q:
            haystack = _fold_text(" ".join([
                r.thread_id,
                r.name,
                " ".join(r_tags),
                " ".join(t.replace("-", " ") for t in r_tags),
                r.tags or "",
                r.note or "",
                cust.name if cust else "",
                cust.tax_code if cust else "",
                cust.contact if cust else "",
            ]))
            if want_q not in haystack:
                continue
        out.append(serialize_zalo_thread(r, cust))
        if len(out) >= safe_limit:
            break
    return out
