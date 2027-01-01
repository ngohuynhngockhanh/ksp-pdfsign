"""Remote Scanner service (AArch64 SANE HTTP Gateway -> OpenCV post-processing -> Page-1 Vision/OCR -> Lossless PDF -> KSP Vault).

Thiet ke tuan thu cac guardrail van hanh:
- Chi cho phep ket noi gateway trong allowlist (`scanner_allowed_hosts`) voi `follow_redirects=False` (chan SSRF).
- Xac thuc Bearer token luu ma hoa Fernet trong `app_settings` (`scanner_api_token`).
- Moi tac vu quet chay o background daemon thread, keo tung trang JPEG/PNG theo thoi gian thuc va ACK `DELETE`
  tren gateway sau khi luu an toan vao `data/scan_tmp/{session_id}/` (bao ve tmpfs tren thiet bi ARM).
- Loc trang trang nhan biet mau sac (bao toan con dau do & chu ky muc xanh), tu nan thang co dieu kien,
  chay song song AGY-BU Vision CLI (`nguyenhuuthoksp@gmail.com` / `gemini-4-hydrogen-low`) voi fallback Tesseract-vie
  co tu nhan dien huong xoay 0°/180°/OSD de trich tieu de trang 1.
- Dong goi PDF lossless bang `img2pdf` (giu nguyen JPEG `/DCTDecode`, nen Lineart 1-bit sang CCITT Group4).
"""
from __future__ import annotations

import io
import json
import logging
import math
import os
import pwd
import re
import shutil
import subprocess
import threading
import time
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit

import cv2
import httpx
import img2pdf
import numpy as np
from PIL import Image
from sqlalchemy.orm import Session

from . import ai, audit, classify, doc_index, drive, nas, security_utils, storage, telegram
from .config import Settings, get_settings, normalize_scanner_vision_model
from .db import Customer, Document, Folder, JobRun, Order, get_session
from .doc_taxonomy import CANONICAL_DOC_TYPES, CANONICAL_DOC_TYPE_SET, normalize_doc_type as _taxonomy_normalize_doc_type

logger = logging.getLogger("ksp.scanner")

ALLOWED_SOURCES = frozenset({"adf_duplex", "adf_simplex", "flatbed"})
ALLOWED_COLOR_MODES = frozenset({"color", "gray", "lineart"})
ALLOWED_PAGE_SIZES = frozenset({"a4", "letter", "legal", "auto"})
ALLOWED_ROTATIONS = frozenset({0, 90, 180, 270})

SESSION_TTL_SECONDS = 2 * 3600  # 2 gio cho phien quet tam
SWEEP_INTERVAL_SECONDS = 900  # 15 phut don rac 1 lan
SIZE_WARN_REUPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB (gioi han upload-signed / verify)
SIZE_WARN_BROTHER_BYTES = 50 * 1024 * 1024  # 50 MB (gioi han in Brother A4)
MAX_PDF_SAVE_BYTES = 150 * 1024 * 1024

_HEX_ID_RE = re.compile(r"^[0-9a-f]{16,64}$")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]+")
_ILLEGAL_FILENAME_RE = re.compile(r'[\\/:*?"<>|]+')
_MULTI_SPACE_RE = re.compile(r"\s+")
_MULTI_DASH_RE = re.compile(r"\s*-\s*-+\s*")
_AGY_ACCOUNT_RE = re.compile(r"^[A-Za-z0-9._@+-]{2,120}$")
_AGY_MODEL_RE = re.compile(r"^[A-Za-z0-9._:/-]{2,120}$")
_UNSAFE_BIN_CHAR_RE = re.compile(r"[\x00-\x1f\x7f;|&`$<>\"'\s]")

DEFAULT_SCANNER_AGY_BIN = "/home/ksp/.local/bin/agy-bu"
DEFAULT_SCANNER_AGY_ACCOUNT = "nguyenhuuthoksp@gmail.com"
DEFAULT_SCANNER_VISION_MODEL = "gemini-4-hydrogen-low"
OCR_JOIN_TIMEOUT_SECONDS = 45.0
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)

_STATE_LOCK = threading.RLock()
_JOBS: dict[str, dict[str, Any]] = {}  # job_id -> runtime record
_SESSION_TO_JOB: dict[str, str] = {}  # session_id -> latest job_id
_SWEEPER_LOCK = threading.Lock()
_SWEEPER_STARTED = False

_TESS_CACHE_LOCK = threading.Lock()
_TESS_CACHE: tuple[float, bool] | None = None
_TESS_CACHE_TTL = 60.0

_TERMINAL_GATEWAY_STATUSES = frozenset({"completed", "empty", "partial", "cancelled", "error"})

_AGY_VISION_PROMPT_TEMPLATE = (
    "Hãy dùng công cụ read_file để mở và đọc ảnh trang tài liệu tại đường dẫn tuyệt đối: {img_path}\n"
    "Lưu ý quan trọng: ảnh scan có thể bị xoay 90°, 180° (ngược đầu) hoặc 270°. "
    "Hãy đọc chính xác nội dung chữ tiếng Việt dù ảnh đang bị xoay, và xác định góc rotation_deg "
    "(số nguyên 0, 90, 180, hoặc 270 — là góc cần XOAY THEO CHIỀU KIM ĐỒNG HỒ để trang chữ đứng thẳng đọc được; "
    "0 nếu đã đứng thẳng, 180 nếu đang lộn ngược đầu).\n\n"
    "Sau khi đọc ảnh, CHỈ trả về ĐÚNG 1 đối tượng JSON thuần (không markdown, không giải thích, không văn bản thừa) với các khóa sau:\n"
    "{{\n"
    '  "title": "Tiêu đề ngắn gọn, chuẩn tiếng Việt có dấu (<= 100 ký tự). BỎ quốc hiệu CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM, tiêu ngữ Độc lập - Tự do - Hạnh phúc, bỏ số điện thoại/địa chỉ đầu trang. Giữ tên văn bản chính và (nếu ngắn gọn) số hiệu/tên đối tác hoặc trích yếu V/v.",\n'
    '  "doc_type": "CHỈ chọn 1 giá trị trong: xuat_xuong | bbbg | bbnt | de_nghi_tt | hop_dong | bao_gia | hoa_don | khac",\n'
    '  "doc_number": "Số hiệu văn bản / số hợp đồng / số hóa đơn nếu có, ngược lại chuỗi rỗng",\n'
    '  "doc_date": "Ngày tài liệu dạng YYYY-MM-DD nếu đọc được, ngược lại chuỗi rỗng",\n'
    '  "counterparty": "Tên ngắn công ty/đối tác liên quan nếu có, ngược lại chuỗi rỗng",\n'
    '  "rotation_deg": 0,\n'
    '  "excerpt": "2 đến 4 dòng chữ đầu trang quan trọng nhất (tối đa 350 ký tự)"\n'
    "}}"
)

_VN_BOILERPLATE_PATTERNS = (
    re.compile(r"C[OÔỌỔỒ]NG\s*H[OÒỌ]A\s*X[AÃẠ]\s*H[OỘỌ]I", re.I),
    re.compile(r"Đ[OỘỌ]C\s*L[AẬẠ]P\s*[-–—]?\s*T[UỰƯ]\s*DO", re.I),
    re.compile(r"SOCIALIST\s+REPUBLIC\s+OF\s+VIETNAM", re.I),
    re.compile(r"INDEPENDENCE\s*[-–—]?\s*FREEDOM", re.I),
    re.compile(r"^\s*(?:S[oố]|No\.?)\s*[:/]", re.I),
    re.compile(r"^\s*(?:Ngày|TP\.?\s*HCM|Hà\s*Nội|Đắk\s*Lắk|Tuy\s*Hòa|Phú\s*Yên).*\b(?:ngày|tháng|năm|20\d\d)\b", re.I),
    re.compile(r"^\s*(?:Kính\s*gửi|Địa\s*chỉ|MST|Mã\s*số\s*thuế|Điện\s*thoại|Tel|Fax|Email|Website|Hotline)\s*[:.]", re.I),
    re.compile(r"^\s*(?:Trang|Page)\s*\d+\s*(?:/\s*\d+)?\s*$", re.I),
    re.compile(r"^[\W\d_]+$"),
)

_VN_TITLE_HINT_RE = re.compile(
    r"(?:HỢP\s*ĐỒNG|BIÊN\s*BẢN|BÁO\s*GIÁ|BẢNG\s*GIÁ|HÓA\s*ĐƠN|ĐỀ\s*NGHỊ|"
    r"CÔNG\s*VĂN|QUYẾT\s*ĐỊNH|THÔNG\s*BÁO|GIẤY\s*CHỨNG\s*NHẬN|GIẤY\s*XÁC\s*NHẬN|"
    r"GIẤY\s*ỦY\s*QUYỀN|TỜ\s*KHAI|PHIẾU\s*(?:XUẤT|NHẬP|GIAO|THU|CHI)|BẢNG\s*KÊ|"
    r"CHỨNG\s*TỪ|ĐƠN\s*ĐẶT\s*HÀNG|PHỤ\s*LỤC|BÁO\s*CÁO|PROFORMA\s*INVOICE|COMMERCIAL\s*INVOICE|PACKING\s*LIST)",
    re.I,
)


class ScannerError(RuntimeError):
    """Loi chung cua tinh nang scan tu xa."""


class ScannerConfigError(ValueError):
    """Loi cau hinh / allowlist / tham so khong hop le."""


class ScannerGatewayError(ScannerError):
    """Loi ket noi hoac phan hoi tu gateway scan AArch64."""


class ScannerNotFoundError(ScannerError):
    """Khong tim thay phien/job/trang scan."""


class ScannerBusyError(ScannerError):
    """May scan dang ban xu ly job khac (HTTP 409)."""

    def __init__(
        self,
        detail: str,
        *,
        active_job_id: str | None = None,
        active_job_owner: str | None = None,
        pages_scanned: int = 0,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.active_job_id = active_job_id
        self.active_job_owner = active_job_owner
        self.pages_scanned = pages_scanned


# ---------------------------------------------------------------------------
# Helpers: validation, paths, atomic JSON, filename sanitization
# ---------------------------------------------------------------------------
def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _scan_tmp_root(settings: Settings | None = None) -> Path:
    cfg = settings or get_settings()
    d = cfg.data_path / "scan_tmp"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _validate_hex_id(value: str, field: str = "id") -> str:
    if not isinstance(value, str) or not _HEX_ID_RE.fullmatch(value.strip().lower()):
        raise ValueError(f"{field} không hợp lệ")
    return value.strip().lower()


def _session_dir(session_id: str, settings: Settings | None = None) -> Path:
    sid = _validate_hex_id(session_id, "session_id")
    base = _scan_tmp_root(settings).resolve()
    target = (base / sid).resolve()
    target.relative_to(base)
    return target


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    _write_bytes_atomic(path, raw)


def parse_allowed_hosts(raw: str | None) -> set[str]:
    hosts: set[str] = set()
    for part in str(raw or "").split(","):
        cleaned = part.strip().lower()
        if cleaned:
            hosts.add(cleaned)
    return hosts


def allowed_scanner_hosts(settings: Settings | None = None) -> set[str]:
    cfg = settings or get_settings()
    hosts = parse_allowed_hosts(cfg.scanner_allowed_hosts)
    if not hosts:
        hosts = {"77.88.207.29", "127.0.0.1", "localhost"}
    return hosts


def validate_scanner_base_url(url: str, allowed_hosts: Iterable[str]) -> str:
    """Kiem tra URL gateway scan theo danh sach host cho phep (chan SSRF & URL credential)."""
    if not isinstance(url, str):
        raise ScannerConfigError("Địa chỉ Scanner Gateway không hợp lệ")
    cleaned = url.strip().rstrip("/")
    if not cleaned or _CONTROL_CHAR_RE.search(cleaned):
        raise ScannerConfigError("Địa chỉ Scanner Gateway chứa ký tự không hợp lệ")
    parsed = urlsplit(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"}:
        raise ScannerConfigError("Scanner Gateway chỉ hỗ trợ giao thức http hoặc https")
    if parsed.username or parsed.password:
        raise ScannerConfigError("Địa chỉ Scanner Gateway không được chứa thông tin xác thực trong URL")
    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise ScannerConfigError("Thiếu tên miền/IP của Scanner Gateway")
    try:
        security_utils.validate_allowed_host(hostname, allowed_hosts)
    except ValueError as exc:
        raise ScannerConfigError(str(exc)) from exc
    return cleaned


def _truncate_stem(stem: str, *, max_chars: int, max_utf8_bytes: int) -> str:
    s = stem[:max_chars] if len(stem) > max_chars else stem
    raw = s.encode("utf-8")
    if len(raw) > max_utf8_bytes:
        s = raw[:max_utf8_bytes].decode("utf-8", errors="ignore")
    # Cat gon tai ranh gioi tu neu bi cat ngang giua chu (chi khi con du dai >= 20 ky tu)
    if len(s) < len(stem) and " " in s:
        candidate = s.rsplit(" ", 1)[0].strip(" .-_")
        if len(candidate) >= 20:
            s = candidate
    return s.strip(" .-_")


def sanitize_title_display(raw: str | None, *, fallback_dt: datetime | None = None) -> str:
    """Lam sach chuoi tieu de tieng Viet (khong kem .pdf) de hien thi & dat ten file an toan."""
    text = unicodedata.normalize("NFC", str(raw or ""))
    text = _CONTROL_CHAR_RE.sub(" ", text)
    text = _ILLEGAL_FILENAME_RE.sub("-", text)
    text = _MULTI_SPACE_RE.sub(" ", text)
    text = _MULTI_DASH_RE.sub(" - ", text)
    text = text.strip(" .-_")
    while text.lower().endswith(".pdf"):
        text = text[:-4].strip(" .-_")
    if not text:
        dt = fallback_dt or datetime.now()
        return f"Tai lieu scan {dt.strftime('%Y-%m-%d %H-%M')}"
    if text.upper() in _WINDOWS_RESERVED_NAMES:
        text = f"scan-{text}"
    # Du phong 4 byte cho duoi ".pdf" => stem toi da 116 ky tu & 176 byte UTF-8
    text = _truncate_stem(text, max_chars=116, max_utf8_bytes=176)
    if not text:
        dt = fallback_dt or datetime.now()
        return f"Tai lieu scan {dt.strftime('%Y-%m-%d %H-%M')}"
    if text.upper() in _WINDOWS_RESERVED_NAMES:
        text = f"scan-{text}"
    return text


def sanitize_pdf_filename(raw: str | None, *, fallback_dt: datetime | None = None) -> str:
    """Chuan hoa ten file PDF tieng Viet an toan (<=120 ky tu, <=180 byte UTF-8, SMB-safe, 1 duoi .pdf)."""
    stem = sanitize_title_display(raw, fallback_dt=fallback_dt)
    return f"{stem}.pdf"


def normalize_doc_type(raw: str | None) -> str:
    return _taxonomy_normalize_doc_type(raw)


def normalize_vision_model(raw: str | None) -> str:
    """Chuan hoa ten model Vision cho agy-bu (tu dong bo tien to cu `agycli/`)."""
    return normalize_scanner_vision_model(raw)


def validate_agy_account(raw: str | None) -> str:
    val = str(raw or "").strip()
    if not _AGY_ACCOUNT_RE.fullmatch(val):
        raise ScannerConfigError("Tài khoản AGY-BU không hợp lệ")
    return val


def validate_vision_model(raw: str | None) -> str:
    val = normalize_vision_model(raw)
    if not _AGY_MODEL_RE.fullmatch(val):
        raise ScannerConfigError("Tên model Vision không hợp lệ")
    return val


def validate_agy_bin_path(raw: str | None) -> str:
    val = str(raw or "").strip()
    if not val or _UNSAFE_BIN_CHAR_RE.search(val) or not os.path.isabs(val):
        raise ScannerConfigError("Đường dẫn agy-bu phải là đường dẫn tuyệt đối hợp lệ")
    return val


def is_agy_bu_available(settings: Settings | None = None) -> bool:
    cfg = settings or get_settings()
    agy_bin = str(getattr(cfg, "scanner_agy_bin", "") or DEFAULT_SCANNER_AGY_BIN).strip()
    account = str(getattr(cfg, "scanner_agy_account", "") or DEFAULT_SCANNER_AGY_ACCOUNT).strip()
    if not agy_bin or _UNSAFE_BIN_CHAR_RE.search(agy_bin):
        return False
    if not _AGY_ACCOUNT_RE.fullmatch(account):
        return False
    return os.path.isfile(agy_bin) and os.access(agy_bin, os.X_OK)


# ---------------------------------------------------------------------------
# Tesseract detection
# ---------------------------------------------------------------------------
def is_tesseract_vie_available() -> bool:
    global _TESS_CACHE
    now = time.monotonic()
    with _TESS_CACHE_LOCK:
        if _TESS_CACHE is not None and (now - _TESS_CACHE[0]) < _TESS_CACHE_TTL:
            return _TESS_CACHE[1]
    ok = False
    tess_bin = shutil.which("tesseract")
    if tess_bin:
        try:
            proc = subprocess.run(
                [tess_bin, "--list-langs"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            langs = {line.strip().lower() for line in (proc.stdout + "\n" + proc.stderr).splitlines()}
            ok = "vie" in langs
        except Exception:  # noqa: BLE001
            ok = False
    with _TESS_CACHE_LOCK:
        _TESS_CACHE = (now, ok)
    return ok


# ---------------------------------------------------------------------------
# OpenCV post-processing: chroma-aware blank detection, deskew, thumbnails
# ---------------------------------------------------------------------------
def _decode_bgr(image_or_bytes: bytes | np.ndarray | Image.Image) -> tuple[np.ndarray, bool]:
    """Tra ve (bgr_uint8, is_color)."""
    if isinstance(image_or_bytes, np.ndarray):
        arr = image_or_bytes
        if arr.ndim == 2:
            return cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR), False
        if arr.shape[2] == 4:
            return cv2.cvtColor(arr, cv2.COLOR_BGRA2BGR), True
        return arr, True
    if isinstance(image_or_bytes, Image.Image):
        mode = image_or_bytes.mode
        is_color = mode not in ("1", "L")
        rgb = np.array(image_or_bytes.convert("RGB"))
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), is_color
    buf = np.frombuffer(image_or_bytes, dtype=np.uint8)
    raw = cv2.imdecode(buf, cv2.IMREAD_UNCHANGED)
    if raw is None:
        im = Image.open(io.BytesIO(image_or_bytes))
        return _decode_bgr(im)
    if raw.ndim == 2:
        return cv2.cvtColor(raw, cv2.COLOR_GRAY2BGR), False
    if raw.shape[2] == 4:
        return cv2.cvtColor(raw, cv2.COLOR_BGRA2BGR), True
    # Kiem tra xem anh 3 kenh co thuc su co mau khong
    return raw, True


def detect_blank_page(
    image_or_bytes: bytes | np.ndarray | Image.Image,
    *,
    threshold: float = 0.003,
) -> tuple[bool, str | None, dict[str, float]]:
    """Phat hien trang trang co nhan biet mau sac (khong bo nham con dau do / chu ky xanh).

    1) Cat le 6% moi canh de bo bong mep ADF va lo duc giay.
    2) Thu nho 4x (INTER_AREA) de xu ly nhanh (~15-30 ms/trang A4 300 DPI).
    3) Tinh ty le muc den (gray < 190, loc tham giay mong) VA ty le muc mau (con dau do / chu ky xanh).
    """
    bgr, is_color = _decode_bgr(image_or_bytes)
    h, w = bgr.shape[:2]
    if h >= 40 and w >= 40:
        my = max(1, int(round(h * 0.06)))
        mx = max(1, int(round(w * 0.06)))
        roi = bgr[my : h - my, mx : w - mx]
    else:
        roi = bgr

    rh, rw = roi.shape[:2]
    if max(rw, rh) > 900:
        scale = 800.0 / float(max(rw, rh))
        roi = cv2.resize(
            roi,
            (max(100, int(round(rw * scale))), max(100, int(round(rh * scale)))),
            interpolation=cv2.INTER_AREA,
        )

    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    dark_mask = gray < 190
    dark_ratio = float(np.mean(dark_mask))

    if is_color:
        max_ch = np.max(roi, axis=2)
        min_ch = np.min(roi, axis=2)
        chroma_diff = max_ch.astype(np.int16) - min_ch.astype(np.int16)
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        sat = hsv[:, :, 1]
        # Nhan dien con dau do & chu ky muc xanh thuc su, loai nhieu hat giay/tham trang bang morph open 2x2
        raw_chroma = ((chroma_diff > 35) & (min_ch < 225) & (sat > 55)).astype(np.uint8)
        chroma_mask = cv2.morphologyEx(raw_chroma, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)) > 0
        chroma_ratio = float(np.mean(chroma_mask))
        combined_mask = dark_mask | chroma_mask
    else:
        chroma_ratio = 0.0
        combined_mask = dark_mask

    combined_ratio = float(np.mean(combined_mask))
    eff_thresh = max(0.0001, float(threshold))
    chroma_thresh = max(0.0005, min(eff_thresh * 0.25, 0.001))

    is_blank = (combined_ratio < eff_thresh) and (chroma_ratio < chroma_thresh)
    reason = (
        f"Trang trắng ({combined_ratio * 100:.2f}% nội dung < ngưỡng {eff_thresh * 100:.2f}%)"
        if is_blank
        else None
    )
    return is_blank, reason, {
        "dark_ratio": round(dark_ratio, 6),
        "chroma_ratio": round(chroma_ratio, 6),
        "combined_ratio": round(combined_ratio, 6),
    }


def _estimate_skew_angle(bgr: np.ndarray) -> float:
    h, w = bgr.shape[:2]
    if h < 120 or w < 120:
        return 0.0
    my = max(1, int(round(h * 0.06)))
    mx = max(1, int(round(w * 0.06)))
    roi = bgr[my : h - my, mx : w - mx]
    rh, rw = roi.shape[:2]
    scale = 4 if (rw >= 800 and rh >= 800) else 1
    if scale > 1:
        roi = cv2.resize(roi, (rw // scale, rh // scale), interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 3))
    dilated = cv2.dilate(thresh, kernel, iterations=1)
    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    angles: list[float] = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < 400:
            continue
        rect = cv2.minAreaRect(cnt)
        (_, _), (rw_box, rh_box), ang = rect
        if rw_box <= 0 or rh_box <= 0:
            continue
        long_side = max(rw_box, rh_box)
        short_side = min(rw_box, rh_box)
        if long_side / max(short_side, 1.0) < 2.2:
            continue
        if rw_box < rh_box:
            ang = ang - 90.0
        while ang < -45.0:
            ang += 90.0
        while ang > 45.0:
            ang -= 90.0
        if abs(ang) <= 15.0:
            angles.append(float(ang))

    if len(angles) < 3:
        return 0.0
    return float(np.median(angles))


def deskew_image_if_needed(
    raw_bytes: bytes,
    *,
    fmt: str = "jpeg",
    dpi: int = 300,
) -> tuple[bytes, float, bool]:
    """Chi xoay nan trang va nen lai khi 0.4° < |angle| < 12°; nguoc lai giu nguyen byte JPEG goc."""
    if fmt != "jpeg":
        return raw_bytes, 0.0, False
    bgr, is_color = _decode_bgr(raw_bytes)
    angle = _estimate_skew_angle(bgr)
    if not (0.4 < abs(angle) < 12.0):
        return raw_bytes, round(angle, 2), False

    h, w = bgr.shape[:2]
    center = (w / 2.0, h / 2.0)
    rot_mat = cv2.getRotationMatrix2D(center, angle, 1.0)
    warped = cv2.warpAffine(
        bgr,
        rot_mat,
        (w, h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )
    if is_color:
        pil_im = Image.fromarray(cv2.cvtColor(warped, cv2.COLOR_BGR2RGB), mode="RGB")
    else:
        pil_im = Image.fromarray(cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY), mode="L")
    out = io.BytesIO()
    pil_im.save(out, format="JPEG", quality=85, dpi=(dpi, dpi))
    return out.getvalue(), round(angle, 2), True


def generate_thumb_and_preview(
    raw_bytes: bytes,
    *,
    thumb_path: Path,
    preview_path: Path,
) -> tuple[int, int]:
    """Tao WebP thumbnail (<=420px) va JPEG preview (<=1600px), tra ve (width, height) anh goc."""
    with Image.open(io.BytesIO(raw_bytes)) as im:
        width, height = im.size
        rgb = im.convert("RGB")

    thumb = rgb.copy()
    thumb.thumbnail((420, 420), Image.Resampling.LANCZOS)
    tbuf = io.BytesIO()
    thumb.save(tbuf, format="WEBP", quality=80)
    _write_bytes_atomic(thumb_path, tbuf.getvalue())

    preview = rgb.copy()
    preview.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    pbuf = io.BytesIO()
    preview.save(pbuf, format="JPEG", quality=82, optimize=True)
    _write_bytes_atomic(preview_path, pbuf.getvalue())
    return width, height


def _rotate_pil_clockwise(im: Image.Image, rotation_cw: int) -> Image.Image:
    rot = int(rotation_cw or 0) % 360
    if rot == 90:
        return im.transpose(Image.Transpose.ROTATE_270)
    if rot == 180:
        return im.transpose(Image.Transpose.ROTATE_180)
    if rot == 270:
        return im.transpose(Image.Transpose.ROTATE_90)
    return im


# ---------------------------------------------------------------------------
# Page-1 OCR Title Extraction (AGY-BU CLI Vision -> Tesseract-vie -> fallback)
# ---------------------------------------------------------------------------
def _prepare_page1_ocr_jpeg(image_bytes: bytes, *, rotation: int = 0, max_height: int = 1200) -> bytes:
    with Image.open(io.BytesIO(image_bytes)) as im:
        rgb = _rotate_pil_clockwise(im.convert("RGB"), rotation)
        if rgb.height > max_height:
            ratio = max_height / float(rgb.height)
            rgb = rgb.resize((max(1, int(round(rgb.width * ratio))), max_height), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=80, optimize=True)
        return buf.getvalue()


def _parse_vision_json(raw_text: str) -> dict[str, Any]:
    data = ai._json_from_content(raw_text)
    if not isinstance(data, dict):
        raise ValueError("Vision response is not a JSON object")
    title_raw = str(data.get("title") or "").strip()
    excerpt = str(data.get("excerpt") or "").strip()[:500]
    doc_number = str(data.get("doc_number") or "").strip()[:80]
    doc_date = str(data.get("doc_date") or "").strip()[:20]
    counterparty = str(data.get("counterparty") or "").strip()[:120]

    raw_doc_type = str(data.get("doc_type") or "").strip().lower()
    doc_type = normalize_doc_type(raw_doc_type) if raw_doc_type else ""
    if not doc_type or doc_type == "khac":
        heuristic_type = classify.classify_text(f"{title_raw}\n{excerpt}")
        if heuristic_type in CANONICAL_DOC_TYPE_SET and heuristic_type != "khac":
            doc_type = heuristic_type
        elif not doc_type:
            doc_type = "khac"

    try:
        rot_val = int(data.get("rotation_deg") or 0) % 360
    except (TypeError, ValueError):
        rot_val = 0
    if rot_val not in ALLOWED_ROTATIONS:
        rot_val = 0

    clean_title = sanitize_title_display(title_raw) if title_raw else ""
    return {
        "suggested_title": clean_title or None,
        "suggested_doc_type": doc_type,
        "suggested_rotation": rot_val if rot_val != 0 else None,
        "ocr_excerpt": excerpt or None,
        "doc_number": doc_number,
        "doc_date": doc_date,
        "counterparty": counterparty,
    }


def extract_vn_title_from_ocr_text(text: str) -> tuple[str | None, str]:
    """Trich tieu de tai lieu tieng Viet tu OCR text (bo quoc hieu, tieu ngu, ngay thang, so hieu le)."""
    lines = [_MULTI_SPACE_RE.sub(" ", ln).strip() for ln in (text or "").splitlines()]
    lines = [ln for ln in lines if len(ln) >= 3]
    doc_type = classify.classify_text(text) or "khac"
    if doc_type not in CANONICAL_DOC_TYPE_SET:
        doc_type = "khac"

    candidates: list[tuple[int, int, str]] = []
    for idx, ln in enumerate(lines[:35]):
        if any(pat.search(ln) for pat in _VN_BOILERPLATE_PATTERNS):
            continue
        score = 0
        if _VN_TITLE_HINT_RE.search(ln):
            score += 50
        alpha_chars = [c for c in ln if c.isalpha()]
        if alpha_chars:
            upper_ratio = sum(1 for c in alpha_chars if c.isupper()) / len(alpha_chars)
            if upper_ratio >= 0.75 and 8 <= len(ln) <= 100:
                score += 25
        if ln.lower().startswith(("v/v", "về việc")):
            score += 30
        if 10 <= len(ln) <= 95:
            score += 10
        # Bo dong ten cong ty o dau trang (CÔNG TY TNHH / CỔ PHẦN...) neu chua co tu khoa tai lieu
        if re.match(r"^(?:CÔNG\s*TY|TỔNG\s*CÔNG\s*TY|UBND|SỞ\s+|CHI\s*CỤC|CỤC\s+)", ln, re.I) and not _VN_TITLE_HINT_RE.search(ln):
            score -= 20
        candidates.append((score, idx, ln))

    if not candidates:
        return None, doc_type

    candidates.sort(key=lambda x: (-x[0], x[1]))
    best_score, best_idx, best_line = candidates[0]
    if best_score <= 0:
        return None, doc_type

    title = best_line
    # Neu dong tiep theo la phu de / V/v ngan gon thi ghep vao
    if best_idx + 1 < len(lines):
        nxt = lines[best_idx + 1]
        if (
            len(title) < 60
            and 6 <= len(nxt) <= 80
            and not any(pat.search(nxt) for pat in _VN_BOILERPLATE_PATTERNS)
            and (
                nxt.lower().startswith(("v/v", "về việc"))
                or (
                    sum(1 for c in nxt if c.isupper()) / max(1, sum(1 for c in nxt if c.isalpha()))
                    >= 0.7
                    and not re.match(r"^(?:CÔNG\s*TY|SỐ|NGÀY)", nxt, re.I)
                )
            )
        ):
            title = f"{title} - {nxt}"

    return sanitize_title_display(title), doc_type


def _run_agy_bu_vision(
    settings: Settings,
    jpeg_bytes: bytes,
    timeout: float = 35.0,
) -> str:
    """Goi chinh hang `agy-bu` CLI (`nguyenhuuthoksp@gmail.com` + `gemini-4-hydrogen-low`) doc anh trang 1."""
    if not jpeg_bytes:
        raise ScannerError("Dữ liệu ảnh OCR trống")

    agy_bin = validate_agy_bin_path(getattr(settings, "scanner_agy_bin", None) or DEFAULT_SCANNER_AGY_BIN)
    if not os.path.isfile(agy_bin) or not os.access(agy_bin, os.X_OK):
        raise ScannerError(f"Không tìm thấy hoặc không có quyền thực thi agy-bu: {agy_bin}")

    account = validate_agy_account(getattr(settings, "scanner_agy_account", None) or DEFAULT_SCANNER_AGY_ACCOUNT)
    model = validate_vision_model(getattr(settings, "scanner_vision_model", None))

    ocr_tmp_dir = (_scan_tmp_root(settings) / "_ocr_tmp").resolve()
    ocr_tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        ocr_tmp_dir.chmod(0o700)
    except OSError:
        pass

    tmp_img = ocr_tmp_dir / f"ocr_{uuid.uuid4().hex}.jpg"
    try:
        tmp_img.write_bytes(jpeg_bytes)
        try:
            tmp_img.chmod(0o600)
        except OSError:
            pass

        real_home = pwd.getpwuid(os.getuid()).pw_dir
        env = {k: v for k, v in os.environ.items() if not k.startswith("ANTIGRAVITY_")}
        env["HOME"] = real_home
        env["USERPROFILE"] = real_home
        env["NO_COLOR"] = "1"
        path_parts = [p for p in env.get("PATH", "").split(os.pathsep) if p]
        for bdir in ("/home/ksp/.local/bin", os.path.join(real_home, ".local", "bin")):
            if bdir and bdir not in path_parts:
                path_parts.insert(0, bdir)
        env["PATH"] = os.pathsep.join(path_parts)

        prompt = _AGY_VISION_PROMPT_TEMPLATE.format(img_path=str(tmp_img))
        eff_timeout = max(5.0, float(timeout))
        cmd = [
            agy_bin,
            account,
            "--new",
            "--plain",
            "--",
            "--model",
            model,
            "--disable-slash-commands",
            "--add-dir",
            str(tmp_img.parent),
            "--print-timeout",
            f"{int(eff_timeout)}s",
            "--output-format",
            "text",
            "-p",
            prompt,
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=eff_timeout + 5.0,
            env=env,
            shell=False,
            check=False,
        )
        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()
        if not stdout:
            raise ScannerError(f"agy-bu trả về rỗng (rc={proc.returncode}): {stderr[:300]}")
        if proc.returncode != 0 and "{" not in stdout:
            raise ScannerError(f"agy-bu thoát mã {proc.returncode}: {(stderr or stdout)[:300]}")
        return stdout
    finally:
        try:
            tmp_img.unlink(missing_ok=True)
        except OSError:
            pass


def _tesseract_extract_at_rotation(
    pytesseract_mod: Any,
    im: Image.Image,
    rot_cw: int,
) -> tuple[str | None, str, str | None]:
    work = _rotate_pil_clockwise(im, rot_cw) if rot_cw else im
    top_crop = work.crop((0, 0, work.width, max(1, int(work.height * 0.55))))
    ocr_text = pytesseract_mod.image_to_string(top_crop, lang="vie+eng", timeout=12)
    title, doc_type = extract_vn_title_from_ocr_text(ocr_text)
    excerpt = _MULTI_SPACE_RE.sub(" ", ocr_text or "").strip()[:350] or None
    return title, doc_type, excerpt


def extract_page1_metadata(
    settings: Settings,
    image_bytes: bytes,
    *,
    rotation: int = 0,
) -> dict[str, Any]:
    """Trich tieu de va phan loai tu trang 1 theo chuoi fallback (KHONG dung 9router / Ollama):
    1) AGY-BU CLI chinh hang (`scanner_agy_account` + `scanner_vision_model`) khi `scanner_ocr_use_ai=True`
    2) Tesseract `vie+eng` cuc bo + nhan dien huong xoay (OSD / kiem tra 0° & 180°) + heuristic tieu de VN
    3) Ten an toan theo thoi gian (`Tai lieu scan YYYY-MM-DD HH-MM`)
    """
    resized_jpeg = _prepare_page1_ocr_jpeg(image_bytes, rotation=rotation, max_height=1200)

    # 1) AGY-BU Vision CLI chinh hang
    if settings.scanner_ocr_use_ai:
        v_model = normalize_vision_model(settings.scanner_vision_model)
        try:
            raw = _run_agy_bu_vision(settings, resized_jpeg, timeout=35.0)
            parsed = _parse_vision_json(raw)
            if parsed.get("suggested_title"):
                return {
                    "ocr_status": "done",
                    "ocr_engine": f"agy-bu:{v_model}",
                    **parsed,
                }
        except Exception as exc:  # noqa: BLE001
            logger.warning("Scanner AGY-BU Vision (%s) failed, trying Tesseract fallback: %s", v_model, exc)

    # 2) Local Tesseract vie+eng + orientation handling (OSD + 0°/180° fallback)
    if is_tesseract_vie_available():
        try:
            import pytesseract  # type: ignore

            with Image.open(io.BytesIO(resized_jpeg)) as im:
                osd_rot = 0
                try:
                    osd = pytesseract.image_to_osd(im, output_type=pytesseract.Output.DICT, timeout=6)
                    cand = int(osd.get("rotate") or 0) % 360
                    if cand in (90, 180, 270):
                        osd_rot = cand
                except Exception:  # noqa: BLE001
                    osd_rot = 0

                rot_candidates: list[int] = [osd_rot]
                if 0 not in rot_candidates:
                    rot_candidates.append(0)
                if 180 not in rot_candidates:
                    rot_candidates.append(180)

                for cand_rot in rot_candidates:
                    title, doc_type, excerpt = _tesseract_extract_at_rotation(pytesseract, im, cand_rot)
                    if title:
                        return {
                            "ocr_status": "fallback",
                            "ocr_engine": "tesseract-vie",
                            "suggested_title": title,
                            "suggested_doc_type": doc_type,
                            "suggested_rotation": cand_rot if cand_rot in (90, 180, 270) else None,
                            "ocr_excerpt": excerpt,
                            "doc_number": "",
                            "doc_date": "",
                            "counterparty": "",
                        }
        except Exception as exc:  # noqa: BLE001
            logger.warning("Scanner Tesseract fallback failed: %s", exc)

    # 3) Fallback an toan theo thoi gian
    return {
        "ocr_status": "fallback",
        "ocr_engine": "timestamp-fallback",
        "suggested_title": sanitize_title_display(""),
        "suggested_doc_type": "khac",
        "suggested_rotation": None,
        "ocr_excerpt": None,
        "doc_number": "",
        "doc_date": "",
        "counterparty": "",
    }


# ---------------------------------------------------------------------------
# Lossless PDF Assembly (img2pdf: JPEG verbatim, 1-bit Lineart -> CCITT Group4)
# ---------------------------------------------------------------------------
def _prepare_page_blob_for_pdf(
    raw_bytes: bytes,
    *,
    fmt: str,
    rotation: int = 0,
    dpi: int = 300,
) -> bytes:
    rot = int(rotation or 0) % 360
    if fmt == "jpeg" and rot == 0:
        return raw_bytes  # Lossless verbatim embedding (/DCTDecode)

    with Image.open(io.BytesIO(raw_bytes)) as im:
        out_im = _rotate_pil_clockwise(im, rot)
        buf = io.BytesIO()
        if fmt == "png" and out_im.mode in ("1", "L"):
            # 1-bit Lineart -> CCITT Group4 TIFF -> img2pdf /CCITTFaxDecode
            mono = out_im if out_im.mode == "1" else out_im.convert("1")
            mono.save(buf, format="TIFF", compression="group4", dpi=(dpi, dpi))
            return buf.getvalue()
        if fmt == "jpeg":
            out_rgb = out_im.convert("L") if out_im.mode == "L" else out_im.convert("RGB")
            out_rgb.save(buf, format="JPEG", quality=85, dpi=(dpi, dpi))
            return buf.getvalue()
        # Fallback cho PNG mau/xam
        out_rgb = out_im.convert("RGB") if out_im.mode not in ("RGB", "L") else out_im
        out_rgb.save(buf, format="JPEG", quality=85, dpi=(dpi, dpi))
        return buf.getvalue()


def assemble_pdf(
    pages: list[dict[str, Any]],
    *,
    session_dir: Path,
    default_dpi: int = 300,
) -> bytes:
    """Ghep cac trang khong bi an thanh file PDF lossless bang img2pdf."""
    active_pages = [p for p in pages if not p.get("excluded")]
    if not active_pages:
        raise ValueError("Không còn trang nào được chọn để tạo PDF")

    blobs: list[bytes] = []
    for p in active_pages:
        raw_path = session_dir / p["raw_file"]
        if not raw_path.is_file():
            raise FileNotFoundError(f"Thiếu tệp trang scan: {p['page_id']}")
        raw_bytes = raw_path.read_bytes()
        fmt = str(p.get("format") or "jpeg").lower()
        dpi = int(p.get("dpi") or default_dpi or 300)
        rot = int(p.get("rotation") or 0) % 360
        blobs.append(_prepare_page_blob_for_pdf(raw_bytes, fmt=fmt, rotation=rot, dpi=dpi))

    return img2pdf.convert(blobs)


# ---------------------------------------------------------------------------
# Gateway HTTP Client (allowlisted host + follow_redirects=False + Bearer)
# ---------------------------------------------------------------------------
class ScannerGatewayClient:
    """HTTP client goi AArch64 inut-scan-gateway (vd http://77.88.207.29:14129)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.base_url = validate_scanner_base_url(
            self.settings.scanner_base_url,
            allowed_scanner_hosts(self.settings),
        )
        self.token = (self.settings.scanner_api_token or "").strip()
        self.timeout = max(5.0, float(self.settings.scanner_timeout or 20.0))

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _client(self, *, timeout: float | None = None) -> httpx.Client:
        return httpx.Client(
            base_url=self.base_url,
            headers=self._headers(),
            timeout=timeout or self.timeout,
            follow_redirects=False,
        )

    def get_status(self) -> dict[str, Any]:
        try:
            with self._client(timeout=min(10.0, self.timeout)) as client:
                resp = client.get("/api/status")
        except httpx.HTTPError as exc:
            raise ScannerGatewayError(f"Không kết nối được Scanner Gateway ({self.base_url}): {exc}") from exc
        if resp.status_code == 401:
            raise ScannerGatewayError("Scanner Gateway từ chối xác thực (sai hoặc thiếu scanner_api_token)")
        if resp.status_code != 200:
            raise ScannerGatewayError(f"Scanner Gateway lỗi HTTP {resp.status_code}: {resp.text[:250]}")
        return resp.json()

    def start_job(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            with self._client(timeout=min(15.0, self.timeout)) as client:
                resp = client.post("/api/jobs", json=payload)
        except httpx.HTTPError as exc:
            raise ScannerGatewayError(f"Không gửi được lệnh quét tới Gateway: {exc}") from exc
        if resp.status_code == 409:
            detail_msg = "Máy scan đang bận xử lý phiên quét khác"
            body: dict[str, Any] = {}
            try:
                body = resp.json()
                if isinstance(body, dict) and body.get("detail"):
                    detail_msg = str(body["detail"])
            except Exception:  # noqa: BLE001
                pass
            raise ScannerBusyError(
                detail_msg,
                active_job_id=body.get("active_job_id") if isinstance(body, dict) else None,
                active_job_owner=body.get("active_job_owner") if isinstance(body, dict) else None,
                pages_scanned=int(body.get("pages_scanned") or 0) if isinstance(body, dict) else 0,
            )
        if resp.status_code == 401:
            raise ScannerGatewayError("Scanner Gateway từ chối xác thực (401)")
        if resp.status_code not in (200, 201, 202):
            raise ScannerGatewayError(f"Gateway từ chối lệnh quét (HTTP {resp.status_code}): {resp.text[:300]}")
        return resp.json()

    def get_job(self, gw_job_id: str) -> dict[str, Any]:
        try:
            with self._client(timeout=min(15.0, self.timeout)) as client:
                resp = client.get(f"/api/jobs/{gw_job_id}")
        except httpx.HTTPError as exc:
            raise ScannerGatewayError(f"Lỗi đọc trạng thái job quét từ Gateway: {exc}") from exc
        if resp.status_code == 404:
            raise ScannerNotFoundError(f"Gateway không còn job {gw_job_id}")
        if resp.status_code != 200:
            raise ScannerGatewayError(f"Gateway lỗi HTTP {resp.status_code}: {resp.text[:250]}")
        return resp.json()

    def fetch_page(self, gw_job_id: str, page_no: int) -> tuple[bytes, str, int]:
        try:
            with self._client(timeout=max(30.0, self.timeout)) as client:
                resp = client.get(f"/api/jobs/{gw_job_id}/pages/{page_no}")
        except httpx.HTTPError as exc:
            raise ScannerGatewayError(f"Lỗi tải trang {page_no} từ Gateway: {exc}") from exc
        if resp.status_code != 200:
            raise ScannerGatewayError(f"Không tải được trang {page_no} (HTTP {resp.status_code})")
        ctype = (resp.headers.get("content-type") or "").lower()
        hdr_fmt = (resp.headers.get("x-page-format") or "").strip().lower()
        if hdr_fmt in ("jpeg", "jpg"):
            fmt = "jpeg"
        elif hdr_fmt == "png" or "png" in ctype or resp.content.startswith(b"\x89PNG"):
            fmt = "png"
        else:
            fmt = "jpeg"
        try:
            dpi = int(resp.headers.get("x-page-dpi") or 300)
        except ValueError:
            dpi = 300
        return resp.content, fmt, dpi

    def delete_page(self, gw_job_id: str, page_no: int) -> None:
        try:
            with self._client(timeout=10.0) as client:
                client.delete(f"/api/jobs/{gw_job_id}/pages/{page_no}")
        except Exception as exc:  # noqa: BLE001
            logger.debug("Best-effort ACK delete page %s/%s failed: %s", gw_job_id, page_no, exc)

    def cancel_job(self, gw_job_id: str) -> dict[str, Any]:
        try:
            with self._client(timeout=10.0) as client:
                resp = client.post(f"/api/jobs/{gw_job_id}/cancel")
                if resp.status_code == 200:
                    return resp.json()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Cancel gateway job %s failed: %s", gw_job_id, exc)
        return {"ok": False}

    def delete_job(self, gw_job_id: str) -> None:
        try:
            with self._client(timeout=10.0) as client:
                client.delete(f"/api/jobs/{gw_job_id}")
        except Exception as exc:  # noqa: BLE001
            logger.debug("Best-effort delete gateway job %s failed: %s", gw_job_id, exc)


# ---------------------------------------------------------------------------
# Session Persistence & Serialization
# ---------------------------------------------------------------------------
def _manifest_path(session_id: str, settings: Settings | None = None) -> Path:
    return _session_dir(session_id, settings) / "manifest.json"


def _load_manifest(session_id: str, settings: Settings | None = None) -> dict[str, Any]:
    p = _manifest_path(session_id, settings)
    if not p.is_file():
        raise ScannerNotFoundError(f"Không tìm thấy phiên quét {session_id}")
    return json.loads(p.read_text(encoding="utf-8"))


def _save_manifest(manifest: dict[str, Any], settings: Settings | None = None) -> None:
    manifest["updated_at"] = _now_iso()
    _write_json_atomic(_manifest_path(manifest["session_id"], settings), manifest)


def serialize_session_state(manifest: dict[str, Any]) -> dict[str, Any]:
    """Chuyen manifest sang schema JSON chuan tra cho Frontend (GET /jobs/{id} & /sessions/{id})."""
    sid = manifest["session_id"]
    pages_raw = manifest.get("pages") or []
    pages_out: list[dict[str, Any]] = []
    blank_count = 0
    active_bytes = 0
    for idx, p in enumerate(pages_raw):
        pid = p["page_id"]
        is_blank = bool(p.get("is_blank"))
        excluded = bool(p.get("excluded"))
        size_b = int(p.get("size_bytes") or 0)
        if is_blank:
            blank_count += 1
        if not excluded:
            active_bytes += size_b
        pages_out.append(
            {
                "page_id": pid,
                "index": idx,
                "width": int(p.get("width") or 0),
                "height": int(p.get("height") or 0),
                "size_bytes": size_b,
                "rotation": int(p.get("rotation") or 0) % 360,
                "is_blank": is_blank,
                "blank_reason": p.get("blank_reason"),
                "excluded": excluded,
                "thumb_url": f"/api/scanner/sessions/{sid}/pages/{pid}/thumb",
                "preview_url": f"/api/scanner/sessions/{sid}/pages/{pid}/preview",
            }
        )

    est_mb = round(active_bytes / (1024 * 1024), 2) if active_bytes > 0 else 0.0
    return {
        "job_id": manifest.get("job_id") or "",
        "session_id": sid,
        "status": manifest.get("status") or "ready",
        "gateway_status": manifest.get("gateway_status"),
        "pages_scanned": int(manifest.get("pages_scanned") or len(pages_raw)),
        "pages_received": len(pages_raw),
        "blank_count": blank_count,
        "error_code": manifest.get("error_code"),
        "error_message": manifest.get("error_message"),
        "ocr_status": manifest.get("ocr_status") or "pending",
        "ocr_engine": manifest.get("ocr_engine"),
        "suggested_title": manifest.get("suggested_title"),
        "suggested_doc_type": manifest.get("suggested_doc_type"),
        "suggested_rotation": manifest.get("suggested_rotation"),
        "ocr_excerpt": manifest.get("ocr_excerpt"),
        "pages": pages_out,
        "estimated_pdf_mb": est_mb,
        "saved_document": manifest.get("saved_document"),
        "warnings": list(manifest.get("warnings") or []),
    }


def get_scanner_status(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    tess_vie = is_tesseract_vie_available()
    agy_avail = is_agy_bu_available(cfg)
    agy_acc = str(getattr(cfg, "scanner_agy_account", "") or DEFAULT_SCANNER_AGY_ACCOUNT).strip()
    base_url = (cfg.scanner_base_url or "").strip().rstrip("/")
    configured = bool(base_url and (cfg.scanner_api_token or "").strip())
    result: dict[str, Any] = {
        "enabled": bool(cfg.scanner_enabled),
        "configured": configured,
        "gateway_ok": False,
        "gateway_url": base_url,
        "gateway_error": None,
        "devices": [],
        "default_device": None,
        "busy": False,
        "active_job_id": None,
        "active_job_owner": None,
        "vision_model": normalize_vision_model(cfg.scanner_vision_model),
        "agy_account": agy_acc,
        "agy_available": agy_avail,
        "tesseract_vie_available": tess_vie,
    }
    if not cfg.scanner_enabled:
        result["gateway_error"] = "Tính năng máy scan đang tắt trong Cài đặt"
        return result
    try:
        client = ScannerGatewayClient(cfg)
        gw = client.get_status()
        result["gateway_ok"] = bool(gw.get("ok", True))
        result["devices"] = gw.get("devices") or []
        result["default_device"] = gw.get("default_device")
        result["busy"] = bool(gw.get("busy", False))
        result["active_job_id"] = gw.get("active_job_id")
        result["active_job_owner"] = gw.get("active_job_owner")
    except (ScannerConfigError, ScannerGatewayError) as exc:
        result["gateway_error"] = str(exc)
    return result


# ---------------------------------------------------------------------------
# Background Scan Worker + Parallel Page-1 OCR + Auto-Save
# ---------------------------------------------------------------------------
def _trigger_page1_ocr_async(
    settings: Settings,
    session_id: str,
    page_raw_path: Path,
    rotation: int,
    *,
    page_id: str | None = None,
    pages_done_event: threading.Event | None = None,
) -> threading.Thread:
    def _ocr_work() -> None:
        try:
            raw_bytes = page_raw_path.read_bytes()
            meta = extract_page1_metadata(settings, raw_bytes, rotation=rotation)

            # Neu trang dau tien chi tra timestamp-fallback, thu OCR trang khong-bi-loai tiep theo 1 lan (vd trang 2)
            if meta.get("ocr_engine") == "timestamp-fallback":
                if pages_done_event is not None:
                    pages_done_event.wait(timeout=30.0)
                next_candidate: tuple[Path, int] | None = None
                with _STATE_LOCK:
                    try:
                        manifest_chk = _load_manifest(session_id, settings)
                        active_pages = [p for p in (manifest_chk.get("pages") or []) if not p.get("excluded")]
                        sdir = _session_dir(session_id, settings)
                        for p in active_pages:
                            if page_id and p.get("page_id") == page_id:
                                continue
                            cand_path = sdir / p["raw_file"]
                            if cand_path != page_raw_path and cand_path.is_file():
                                next_candidate = (cand_path, int(p.get("rotation") or 0) % 360)
                                break
                    except Exception:  # noqa: BLE001
                        next_candidate = None
                if next_candidate is not None:
                    try:
                        meta2 = extract_page1_metadata(
                            settings,
                            next_candidate[0].read_bytes(),
                            rotation=next_candidate[1],
                        )
                        if meta2.get("ocr_engine") != "timestamp-fallback" and meta2.get("suggested_title"):
                            meta = meta2
                    except Exception as exc2:  # noqa: BLE001
                        logger.debug("Fallback next-page OCR for session %s failed: %s", session_id, exc2)

            with _STATE_LOCK:
                manifest = _load_manifest(session_id, settings)
                manifest["ocr_status"] = meta.get("ocr_status", "done")
                manifest["ocr_engine"] = meta.get("ocr_engine")
                manifest["suggested_title"] = meta.get("suggested_title")
                manifest["suggested_doc_type"] = meta.get("suggested_doc_type")
                manifest["suggested_rotation"] = meta.get("suggested_rotation")
                manifest["ocr_excerpt"] = meta.get("ocr_excerpt")
                _save_manifest(manifest, settings)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Parallel Page-1 OCR for session %s failed: %s", session_id, exc)
            try:
                with _STATE_LOCK:
                    manifest = _load_manifest(session_id, settings)
                    manifest["ocr_status"] = "error"
                    if not manifest.get("suggested_title"):
                        manifest["suggested_title"] = sanitize_title_display("")
                    _save_manifest(manifest, settings)
            except Exception:  # noqa: BLE001
                pass

    t = threading.Thread(target=_ocr_work, name=f"scanner-ocr-{session_id[:8]}", daemon=True)
    t.start()
    return t


def _build_size_warnings(size_bytes: int) -> list[str]:
    warnings: list[str] = []
    mb = size_bytes / (1024 * 1024)
    if size_bytes > SIZE_WARN_BROTHER_BYTES:
        warnings.append(
            f"Tệp PDF nặng {mb:.1f} MB (> 50 MB) — vượt giới hạn in trực tiếp máy Brother A4 (50 MB) và giới hạn tải lên lại bản ký tay (25 MB)."
        )
    elif size_bytes > SIZE_WARN_REUPLOAD_BYTES:
        warnings.append(
            f"Tệp PDF nặng {mb:.1f} MB (> 25 MB) — có thể vượt giới hạn 25 MB nếu tải về ký tay rồi tải lên lại."
        )
    return warnings


def _run_nas_sync_bg(doc_pk: int) -> None:
    cfg = get_settings()
    if not cfg.nas_enabled:
        return
    gen = get_session()
    db = next(gen)
    try:
        doc = db.get(Document, doc_pk)
        if doc:
            nas.sync_document(cfg, db, doc)
    except Exception:  # noqa: BLE001
        logger.debug("Background NAS sync for scanned doc #%s failed", doc_pk)
    finally:
        gen.close()


def _notify_telegram_scan_saved(settings: Settings, db: Session, doc: Document, page_count: int, size_bytes: int) -> None:
    if not telegram.is_configured(settings):
        return
    chat_ids = telegram.admin_chat_ids(db)
    if not chat_ids:
        return
    mb = size_bytes / (1024 * 1024)
    url = f"{settings.public_base_url.rstrip('/')}/ho-so"
    msg = (
        f"📄 Đã lưu tài liệu scan vào KSP PDFSign\n"
        f"• Tệp: {doc.filename}\n"
        f"• Số trang: {page_count} trang ({mb:.2f} MB)\n"
        f"• Mở kho hồ sơ: {url}"
    )
    client = telegram.TelegramClient(settings)
    for cid in chat_ids:
        try:
            client.send_message(cid, msg)
        except Exception:  # noqa: BLE001
            pass


def save_session_to_vault(
    db: Session,
    settings: Settings,
    session_id: str,
    *,
    title: str,
    doc_type: str | None = None,
    customer_id: int | None = None,
    order_id: int | None = None,
    folder_id: int | None = None,
    note: str | None = None,
    notify_telegram: bool = False,
    username: str = "admin",
    user_role: str = "admin",
    user_ip: str = "",
    user_id: int | None = None,
    schedule_nas_bg=None,
) -> dict[str, Any]:
    """Dong goi PDF tu cac trang da chon, luu vao Kho ho so Document + gan Drive/NAS tuy chon."""
    with _STATE_LOCK:
        manifest = _load_manifest(session_id, settings)
        pages_copy = list(manifest.get("pages") or [])
        default_dpi = int(manifest.get("dpi") or settings.scanner_default_dpi or 300)
        suggested_type = manifest.get("suggested_doc_type") or "khac"

    if customer_id is not None and not db.get(Customer, customer_id):
        raise ValueError("Không tìm thấy khách hàng")
    if order_id is not None and not db.get(Order, order_id):
        raise ValueError("Không tìm thấy đơn hàng")
    folder: Folder | None = None
    if folder_id is not None:
        folder = db.get(Folder, folder_id)
        if not folder:
            raise ValueError("Không tìm thấy thư mục KSP Drive")

    sdir = _session_dir(session_id, settings)
    active_count = sum(1 for p in pages_copy if not p.get("excluded"))
    if active_count <= 0:
        raise ValueError("Phiên quét không có trang nào được chọn để lưu")

    pdf_bytes = assemble_pdf(pages_copy, session_dir=sdir, default_dpi=default_dpi)
    if len(pdf_bytes) > MAX_PDF_SAVE_BYTES:
        raise ValueError(f"Tệp PDF vượt quá giới hạn tối đa ({MAX_PDF_SAVE_BYTES // (1024 * 1024)} MB)")

    clean_filename = sanitize_pdf_filename(title)
    eff_doc_type = normalize_doc_type(doc_type or suggested_type)
    clean_note = (note or "").strip()[:1000]

    doc_id = storage.save_upload(pdf_bytes, suffix=".pdf")
    doc = Document(
        doc_id=doc_id,
        filename=clean_filename,
        signer_name=username or "Admin",
        signed=False,
        doc_type=eff_doc_type,
        customer_id=customer_id,
        order_id=order_id,
        note=clean_note,
        source_system="remote_scanner",
        source_external_id=session_id,
        source_synced_at=datetime.now(timezone.utc),
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    drive_item_out: dict[str, Any] | None = None
    if folder is not None:
        attached, _ = drive.attach_documents_to_folder(
            db,
            folder,
            [doc.id],
            section_tag="Scan",
            created_by=user_id,
        )
        folder.updated_at = drive.utc_now()
        db.commit()
        if attached:
            drive_item_out = drive.serialize_item(attached[0])

    audit.record(
        db,
        username or "admin",
        user_role or "admin",
        user_ip or "",
        "scan_save",
        clean_filename,
        f"pages={active_count} bytes={len(pdf_bytes)} type={eff_doc_type} session={session_id[:8]}",
    )

    # Best-effort FTS5 full-text index update for instant searchability
    try:
        excerpt = ""
        with _STATE_LOCK:
            _m = _load_manifest(session_id, settings)
            excerpt = str(_m.get("ocr_excerpt") or "").strip()
        ocr_seed = (
            [{"page_no": 1, "ocr_text": excerpt, "ocr_engine": str(_m.get("ocr_engine") or "scanner_ocr")}]
            if excerpt
            else None
        )
        doc_index.index_document(db, doc, ocr_pages=ocr_seed)
    except Exception:  # noqa: BLE001
        logger.debug("Best-effort FTS5 indexing for scanned doc #%s failed", doc.id)

    # Best-effort JobRun log cho Operations dashboard
    try:
        now = datetime.now(timezone.utc)
        db.add(
            JobRun(
                kind="remote_scan",
                status="ok",
                stats=json.dumps(
                    {
                        "document_id": doc.id,
                        "filename": clean_filename,
                        "pages": active_count,
                        "size_bytes": len(pdf_bytes),
                        "session_id": session_id,
                    },
                    ensure_ascii=False,
                ),
                started_at=now,
                finished_at=now,
            )
        )
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()

    if schedule_nas_bg is not None:
        schedule_nas_bg(_run_nas_sync_bg, doc.id)
    else:
        threading.Thread(target=_run_nas_sync_bg, args=(doc.id,), daemon=True).start()

    if notify_telegram:
        try:
            _notify_telegram_scan_saved(settings, db, doc, active_count, len(pdf_bytes))
        except Exception:  # noqa: BLE001
            pass

    warnings = _build_size_warnings(len(pdf_bytes))
    saved_doc_summary = {
        "id": doc.id,
        "doc_id": doc.doc_id,
        "filename": doc.filename,
        "doc_type": doc.doc_type,
        "customer_id": doc.customer_id,
        "signed": bool(doc.signed),
        "size_bytes": len(pdf_bytes),
        "page_count": active_count,
    }

    with _STATE_LOCK:
        manifest = _load_manifest(session_id, settings)
        manifest["status"] = "saved"
        manifest["saved_document"] = saved_doc_summary
        manifest["warnings"] = warnings
        _save_manifest(manifest, settings)

    return {
        "document": {
            "id": doc.id,
            "doc_id": doc.doc_id,
            "filename": doc.filename,
            "doc_type": doc.doc_type,
            "customer_id": doc.customer_id,
            "signed": bool(doc.signed),
        },
        "drive_item": drive_item_out,
        "size_bytes": len(pdf_bytes),
        "page_count": active_count,
        "warnings": warnings,
    }


def _ingest_gateway_page(
    settings: Settings,
    session_id: str,
    raw_bytes: bytes,
    *,
    fmt: str,
    dpi: int,
    auto_drop_blank: bool,
    auto_deskew: bool,
    auto_ocr_title: bool,
    pages_done_event: threading.Event | None = None,
) -> tuple[dict[str, Any], threading.Thread | None]:
    """Luu anh trang quet xuong dia, chay OpenCV (loc trang trang + nan thang), tao thumb/preview."""
    page_id = uuid.uuid4().hex[:16]
    ext = "png" if fmt == "png" else "jpg"
    sdir = _session_dir(session_id, settings)

    # 1) Phat hien trang trang (truoc khi deskew)
    is_blank, blank_reason, _metrics = detect_blank_page(
        raw_bytes, threshold=float(settings.scanner_blank_threshold or 0.003)
    )

    # 2) Tu nan thang co dieu kien (chi khi trang khong trang va auto_deskew=True)
    processed_bytes = raw_bytes
    deskew_angle = 0.0
    if auto_deskew and not is_blank:
        try:
            processed_bytes, deskew_angle, _warped = deskew_image_if_needed(
                raw_bytes, fmt=fmt, dpi=dpi
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug("Auto-deskew skipped for page %s: %s", page_id, exc)
            processed_bytes = raw_bytes

    raw_name = f"raw_{page_id}.{ext}"
    thumb_name = f"thumb_{page_id}.webp"
    preview_name = f"preview_{page_id}.jpg"
    raw_path = sdir / raw_name
    _write_bytes_atomic(raw_path, processed_bytes)
    width, height = generate_thumb_and_preview(
        processed_bytes,
        thumb_path=sdir / thumb_name,
        preview_path=sdir / preview_name,
    )

    excluded = bool(is_blank and auto_drop_blank)
    page_rec = {
        "page_id": page_id,
        "raw_file": raw_name,
        "thumb_file": thumb_name,
        "preview_file": preview_name,
        "format": fmt,
        "dpi": dpi,
        "width": width,
        "height": height,
        "size_bytes": len(processed_bytes),
        "rotation": 0,
        "deskew_angle": deskew_angle,
        "is_blank": is_blank,
        "blank_reason": blank_reason,
        "excluded": excluded,
    }

    ocr_thread: threading.Thread | None = None
    with _STATE_LOCK:
        manifest = _load_manifest(session_id, settings)
        manifest.setdefault("pages", []).append(page_rec)
        should_launch_ocr = (
            auto_ocr_title
            and not excluded
            and manifest.get("ocr_status") in (None, "pending")
        )
        if should_launch_ocr:
            manifest["ocr_status"] = "running"
        _save_manifest(manifest, settings)

    if should_launch_ocr:
        ocr_thread = _trigger_page1_ocr_async(
            settings,
            session_id,
            raw_path,
            rotation=0,
            page_id=page_id,
            pages_done_event=pages_done_event,
        )

    return page_rec, ocr_thread


def _run_scan_job_worker(
    *,
    job_id: str,
    session_id: str,
    gw_job_id: str,
    settings: Settings,
    options: dict[str, Any],
    user_info: dict[str, Any],
    cancel_event: threading.Event,
) -> None:
    client = ScannerGatewayClient(settings)
    fetched_pages: set[int] = set()
    ocr_thread: threading.Thread | None = None
    pages_done_event = threading.Event()
    last_gw_status = "running"
    gw_error_code: str | None = None
    gw_error_message: str | None = None

    auto_drop_blank = bool(options.get("auto_drop_blank", True))
    auto_deskew = bool(options.get("auto_deskew", True))
    auto_ocr_title = bool(options.get("auto_ocr_title", True))
    auto_save = bool(options.get("auto_save", False))

    try:
        while True:
            if cancel_event.is_set():
                client.cancel_job(gw_job_id)
                with _STATE_LOCK:
                    manifest = _load_manifest(session_id, settings)
                    manifest["status"] = "cancelled"
                    manifest["gateway_status"] = "cancelled"
                    _save_manifest(manifest, settings)
                return

            gw_state = client.get_job(gw_job_id)
            last_gw_status = str(gw_state.get("status") or "running").lower()
            gw_pages_scanned = int(gw_state.get("pages_scanned") or 0)
            gw_error_code = gw_state.get("error_code")
            gw_error_message = gw_state.get("error_message")
            available = sorted(int(n) for n in (gw_state.get("available_pages") or []))

            with _STATE_LOCK:
                manifest = _load_manifest(session_id, settings)
                manifest["gateway_status"] = last_gw_status
                base_before = int(manifest.get("pages_before_append") or 0)
                manifest["pages_scanned"] = max(
                    int(manifest.get("pages_scanned") or 0),
                    base_before + gw_pages_scanned,
                )
                if gw_error_code:
                    manifest["error_code"] = gw_error_code
                if gw_error_message:
                    manifest["error_message"] = gw_error_message
                _save_manifest(manifest, settings)

            for page_no in available:
                if page_no in fetched_pages:
                    continue
                raw_bytes, fmt, dpi = client.fetch_page(gw_job_id, page_no)
                # Ghi an toan xuong dia truoc khi ACK DELETE tren gateway
                _, maybe_ocr = _ingest_gateway_page(
                    settings,
                    session_id,
                    raw_bytes,
                    fmt=fmt,
                    dpi=dpi,
                    auto_drop_blank=auto_drop_blank,
                    auto_deskew=auto_deskew,
                    auto_ocr_title=auto_ocr_title,
                    pages_done_event=pages_done_event,
                )
                fetched_pages.add(page_no)
                if maybe_ocr is not None:
                    ocr_thread = maybe_ocr
                client.delete_page(gw_job_id, page_no)

            if last_gw_status in _TERMINAL_GATEWAY_STATUSES:
                break
            time.sleep(0.5)

        pages_done_event.set()

        # Don dep thu muc job tren gateway (best-effort)
        client.delete_job(gw_job_id)

        # Kiem tra xem da co OCR chua (truong hop tat ca trang deu bi danh dau trang trang)
        with _STATE_LOCK:
            manifest = _load_manifest(session_id, settings)
            pages = manifest.get("pages") or []
            active_pages = [p for p in pages if not p.get("excluded")]
            if not auto_ocr_title and manifest.get("ocr_status") == "pending":
                manifest["ocr_status"] = "skipped"
                _save_manifest(manifest, settings)
            elif auto_ocr_title and pages and manifest.get("ocr_status") == "pending" and ocr_thread is None:
                first_page = active_pages[0] if active_pages else pages[0]
                manifest["ocr_status"] = "running"
                _save_manifest(manifest, settings)
                ocr_thread = _trigger_page1_ocr_async(
                    settings,
                    session_id,
                    _session_dir(session_id, settings) / first_page["raw_file"],
                    rotation=int(first_page.get("rotation") or 0),
                    page_id=first_page.get("page_id"),
                    pages_done_event=pages_done_event,
                )

        # Xac dinh trang thai cuoi
        with _STATE_LOCK:
            manifest = _load_manifest(session_id, settings)
            total_pages = len(manifest.get("pages") or [])
            active_count = sum(1 for p in (manifest.get("pages") or []) if not p.get("excluded"))

        if total_pages == 0 and last_gw_status == "empty":
            with _STATE_LOCK:
                manifest = _load_manifest(session_id, settings)
                manifest["status"] = "empty"
                manifest["error_code"] = gw_error_code or "no_docs"
                manifest["error_message"] = gw_error_message or "Khay ADF không có giấy"
                if manifest.get("ocr_status") == "pending":
                    manifest["ocr_status"] = "skipped"
                _save_manifest(manifest, settings)
            return

        if last_gw_status == "cancelled":
            with _STATE_LOCK:
                manifest = _load_manifest(session_id, settings)
                manifest["status"] = "cancelled" if total_pages == 0 else "partial"
                _save_manifest(manifest, settings)
            return

        if last_gw_status == "error" and total_pages == 0:
            with _STATE_LOCK:
                manifest = _load_manifest(session_id, settings)
                manifest["status"] = "error"
                manifest["error_code"] = gw_error_code or "gateway_error"
                manifest["error_message"] = gw_error_message or "Quét tài liệu thất bại"
                _save_manifest(manifest, settings)
            return

        # Quick Scan & Auto-Save: CHI tu dong luu khi gateway completed (KHONG auto-save khi ket giay/partial!)
        if auto_save and last_gw_status == "completed" and active_count >= 1:
            with _STATE_LOCK:
                manifest = _load_manifest(session_id, settings)
                manifest["status"] = "processing"
                _save_manifest(manifest, settings)
            if ocr_thread is not None:
                ocr_thread.join(timeout=OCR_JOIN_TIMEOUT_SECONDS)
            with _STATE_LOCK:
                manifest = _load_manifest(session_id, settings)
                sug_rot_raw = manifest.get("suggested_rotation")
                try:
                    sug_rot = int(sug_rot_raw) % 360 if sug_rot_raw is not None else 0
                except (TypeError, ValueError):
                    sug_rot = 0
                if sug_rot in (90, 180, 270):
                    rotated_any = False
                    for p in manifest.get("pages") or []:
                        if not p.get("excluded") and int(p.get("rotation") or 0) % 360 == 0:
                            p["rotation"] = sug_rot
                            rotated_any = True
                    if rotated_any:
                        _save_manifest(manifest, settings)
                chosen_title = (
                    (options.get("title_override") or "").strip()
                    or (manifest.get("suggested_title") or "").strip()
                    or sanitize_title_display("")
                )
                chosen_doc_type = options.get("doc_type") or manifest.get("suggested_doc_type") or "khac"
            gen = get_session()
            db = next(gen)
            try:
                save_session_to_vault(
                    db,
                    settings,
                    session_id,
                    title=chosen_title,
                    doc_type=chosen_doc_type,
                    customer_id=options.get("customer_id"),
                    order_id=options.get("order_id"),
                    folder_id=options.get("folder_id"),
                    note=options.get("note"),
                    notify_telegram=bool(options.get("notify_telegram", False)),
                    username=user_info.get("username", "admin"),
                    user_role=user_info.get("role", "admin"),
                    user_ip=user_info.get("ip", ""),
                    user_id=user_info.get("id"),
                )
            finally:
                gen.close()
            return

        # Che do xem truoc hoac partial (ket giay) -> san sang cho nguoi dung review / quet noi them
        final_status = "partial" if last_gw_status in ("partial", "error") else "ready"
        with _STATE_LOCK:
            manifest = _load_manifest(session_id, settings)
            manifest["status"] = final_status
            if auto_save and last_gw_status == "completed" and total_pages > 0 and active_count == 0:
                warnings = list(manifest.get("warnings") or [])
                msg = "Tất cả trang đều được đánh dấu là trang trắng — vui lòng kiểm tra và khôi phục trang cần lưu."
                if msg not in warnings:
                    warnings.append(msg)
                manifest["warnings"] = warnings
            if final_status == "partial" and not manifest.get("error_message"):
                manifest["error_message"] = (
                    "Quét dừng giữa chừng (kẹt giấy hoặc mở nắp) — đã giữ lại các trang quét được, có thể bấm Quét nối thêm."
                )
            _save_manifest(manifest, settings)

    except Exception as exc:  # noqa: BLE001
        logger.exception("Scanner background worker failed for job %s: %s", job_id, exc)
        try:
            with _STATE_LOCK:
                manifest = _load_manifest(session_id, settings)
                has_pages = len(manifest.get("pages") or []) > 0
                manifest["status"] = "partial" if has_pages else "error"
                manifest["error_code"] = manifest.get("error_code") or "worker_error"
                manifest["error_message"] = str(exc)[:300]
                _save_manifest(manifest, settings)
        except Exception:  # noqa: BLE001
            pass
    finally:
        pages_done_event.set()


def start_scan_job(
    db: Session,
    settings: Settings,
    *,
    source: str = "adf_duplex",
    dpi: int = 300,
    color_mode: str = "color",
    page_size: str = "a4",
    double_feed_detect: bool = True,
    auto_drop_blank: bool = True,
    auto_deskew: bool = True,
    auto_ocr_title: bool = True,
    auto_save: bool = False,
    session_id: str | None = None,
    customer_id: int | None = None,
    order_id: int | None = None,
    folder_id: int | None = None,
    doc_type: str | None = None,
    note: str | None = None,
    title_override: str | None = None,
    notify_telegram: bool = False,
    user_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Khoi tao phien/job quet tren gateway va chay worker nen keo tung trang."""
    if not settings.scanner_enabled:
        raise ScannerConfigError("Tính năng máy scan đang tắt trong Cài đặt")
    if source not in ALLOWED_SOURCES:
        raise ValueError(f"source không hợp lệ: {source}")
    if color_mode not in ALLOWED_COLOR_MODES:
        raise ValueError(f"color_mode không hợp lệ: {color_mode}")
    if page_size not in ALLOWED_PAGE_SIZES:
        raise ValueError(f"page_size không hợp lệ: {page_size}")
    if dpi < 100 or dpi > 600:
        raise ValueError("dpi phải nằm trong khoảng 100–600")

    if customer_id is not None and not db.get(Customer, customer_id):
        raise ValueError("Không tìm thấy khách hàng")
    if order_id is not None and not db.get(Order, order_id):
        raise ValueError("Không tìm thấy đơn hàng")
    if folder_id is not None and not db.get(Folder, folder_id):
        raise ValueError("Không tìm thấy thư mục KSP Drive")

    owner = (user_info or {}).get("username") or "admin"
    is_append = bool(session_id)
    if is_append:
        sid = _validate_hex_id(session_id or "", "session_id")
        with _STATE_LOCK:
            existing_manifest = _load_manifest(sid, settings)
            if existing_manifest.get("status") in ("running", "processing"):
                raise ScannerBusyError("Phiên quét này đang chạy, vui lòng đợi hoàn tất")
    else:
        sid = uuid.uuid4().hex

    # Goi gateway truoc de nhan 409/502 ngay neu may scan dang ban hoac mat ket noi
    client = ScannerGatewayClient(settings)
    gw_resp = client.start_job(
        {
            "source": source,
            "dpi": dpi,
            "color_mode": color_mode,
            "page_size": page_size,
            "double_feed_detect": bool(double_feed_detect),
            "owner": owner,
        }
    )
    gw_job_id = str(gw_resp.get("job_id") or "").strip()
    if not gw_job_id:
        raise ScannerGatewayError("Gateway không trả về job_id hợp lệ")

    job_id = uuid.uuid4().hex
    now = _now_iso()
    with _STATE_LOCK:
        if is_append:
            manifest = _load_manifest(sid, settings)
            manifest["job_id"] = job_id
            manifest["gateway_job_id"] = gw_job_id
            manifest["status"] = "running"
            manifest["gateway_status"] = "running"
            manifest["error_code"] = None
            manifest["error_message"] = None
            manifest["pages_before_append"] = len(manifest.get("pages") or [])
            manifest["dpi"] = dpi
            _save_manifest(manifest, settings)
        else:
            sdir = _session_dir(sid, settings)
            sdir.mkdir(parents=True, exist_ok=True)
            manifest = {
                "job_id": job_id,
                "session_id": sid,
                "gateway_job_id": gw_job_id,
                "owner": owner,
                "source": source,
                "dpi": dpi,
                "color_mode": color_mode,
                "page_size": page_size,
                "status": "running",
                "gateway_status": "running",
                "pages_scanned": 0,
                "pages_before_append": 0,
                "error_code": None,
                "error_message": None,
                "ocr_status": "pending" if auto_ocr_title else "skipped",
                "ocr_engine": None,
                "suggested_title": (title_override or "").strip() or None,
                "suggested_doc_type": normalize_doc_type(doc_type) if doc_type else None,
                "suggested_rotation": None,
                "ocr_excerpt": None,
                "pages": [],
                "saved_document": None,
                "warnings": [],
                "created_at": now,
                "updated_at": now,
            }
            _save_manifest(manifest, settings)

        cancel_ev = threading.Event()
        worker = threading.Thread(
            target=_run_scan_job_worker,
            kwargs={
                "job_id": job_id,
                "session_id": sid,
                "gw_job_id": gw_job_id,
                "settings": settings,
                "options": {
                    "auto_drop_blank": auto_drop_blank,
                    "auto_deskew": auto_deskew,
                    "auto_ocr_title": auto_ocr_title,
                    "auto_save": auto_save,
                    "customer_id": customer_id,
                    "order_id": order_id,
                    "folder_id": folder_id,
                    "doc_type": doc_type,
                    "note": note,
                    "title_override": title_override,
                    "notify_telegram": notify_telegram,
                },
                "user_info": user_info or {"username": owner, "role": "admin", "ip": "", "id": None},
                "cancel_event": cancel_ev,
            },
            name=f"scanner-job-{job_id[:8]}",
            daemon=True,
        )
        _JOBS[job_id] = {
            "job_id": job_id,
            "session_id": sid,
            "gateway_job_id": gw_job_id,
            "owner": owner,
            "cancel_event": cancel_ev,
            "thread": worker,
            "created_ts": time.time(),
        }
        _SESSION_TO_JOB[sid] = job_id
        worker.start()

    return {"job_id": job_id, "session_id": sid, "status": "running"}


def get_job_state(job_id: str, settings: Settings | None = None) -> dict[str, Any]:
    jid = _validate_hex_id(job_id, "job_id")
    with _STATE_LOCK:
        rec = _JOBS.get(jid)
        if rec:
            manifest = _load_manifest(rec["session_id"], settings)
            return serialize_session_state(manifest)

    # Fallback: tim tren dia trong truong hop server vua khoi dong lai
    root = _scan_tmp_root(settings)
    for mpath in root.glob("*/manifest.json"):
        try:
            data = json.loads(mpath.read_text(encoding="utf-8"))
            if data.get("job_id") == jid:
                return serialize_session_state(data)
        except Exception:  # noqa: BLE001
            continue
    raise ScannerNotFoundError(f"Không tìm thấy tác vụ quét {job_id}")


def get_session_state(session_id: str, settings: Settings | None = None) -> dict[str, Any]:
    with _STATE_LOCK:
        manifest = _load_manifest(session_id, settings)
        return serialize_session_state(manifest)


def cancel_scan_job(job_id: str, settings: Settings | None = None) -> dict[str, Any]:
    jid = _validate_hex_id(job_id, "job_id")
    cfg = settings or get_settings()
    with _STATE_LOCK:
        rec = _JOBS.get(jid)
        if not rec:
            raise ScannerNotFoundError(f"Không tìm thấy tác vụ quét {job_id}")
        rec["cancel_event"].set()
        gw_job_id = rec["gateway_job_id"]
        sid = rec["session_id"]

    try:
        ScannerGatewayClient(cfg).cancel_job(gw_job_id)
    except Exception:  # noqa: BLE001
        pass

    with _STATE_LOCK:
        try:
            manifest = _load_manifest(sid, cfg)
            if manifest.get("status") in ("running", "processing"):
                manifest["status"] = "cancelled"
                manifest["gateway_status"] = "cancelled"
                _save_manifest(manifest, cfg)
        except ScannerNotFoundError:
            pass
    return {"ok": True, "status": "cancelled"}


def update_session_pages(
    session_id: str,
    *,
    pages: list[dict[str, Any]] | None = None,
    rotate_all_delta: int | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    if rotate_all_delta is not None and int(rotate_all_delta) % 360 not in (90, 180, 270):
        raise ValueError("rotate_all_delta chỉ chấp nhận 90, 180 hoặc 270")

    with _STATE_LOCK:
        manifest = _load_manifest(session_id, cfg)
        existing: list[dict[str, Any]] = list(manifest.get("pages") or [])
        by_id = {p["page_id"]: p for p in existing}

        if pages is not None:
            reordered: list[dict[str, Any]] = []
            seen: set[str] = set()
            for item in pages:
                pid = str(item.get("page_id") or "").strip().lower()
                if pid not in by_id or pid in seen:
                    continue
                rec = by_id[pid]
                if "rotation" in item and item["rotation"] is not None:
                    rot = int(item["rotation"]) % 360
                    if rot not in ALLOWED_ROTATIONS:
                        raise ValueError("Góc xoay phải là 0, 90, 180 hoặc 270")
                    rec["rotation"] = rot
                if "excluded" in item and item["excluded"] is not None:
                    rec["excluded"] = bool(item["excluded"])
                reordered.append(rec)
                seen.add(pid)
            for rec in existing:
                if rec["page_id"] not in seen:
                    reordered.append(rec)
            existing = reordered

        if rotate_all_delta is not None:
            delta = int(rotate_all_delta) % 360
            for rec in existing:
                rec["rotation"] = (int(rec.get("rotation") or 0) + delta) % 360
            manifest["suggested_rotation"] = None

        manifest["pages"] = existing
        _save_manifest(manifest, cfg)
        return serialize_session_state(manifest)


def rerun_session_ocr_title(session_id: str, settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    with _STATE_LOCK:
        manifest = _load_manifest(session_id, cfg)
        pages = list(manifest.get("pages") or [])
        if not pages:
            raise ValueError("Phiên quét chưa có trang nào để OCR")
        active = [p for p in pages if not p.get("excluded")]
        first = active[0] if active else pages[0]
        sdir = _session_dir(session_id, cfg)
        raw_path = sdir / first["raw_file"]
        rotation = int(first.get("rotation") or 0) % 360
        second_candidate: tuple[Path, int] | None = None
        if len(active) > 1:
            sec = active[1]
            sec_path = sdir / sec["raw_file"]
            if sec_path != raw_path and sec_path.is_file():
                second_candidate = (sec_path, int(sec.get("rotation") or 0) % 360)

    if not raw_path.is_file():
        raise ScannerNotFoundError("Không tìm thấy ảnh trang đầu tiên")

    meta = extract_page1_metadata(cfg, raw_path.read_bytes(), rotation=rotation)
    if meta.get("ocr_engine") == "timestamp-fallback" and second_candidate is not None:
        meta2 = extract_page1_metadata(cfg, second_candidate[0].read_bytes(), rotation=second_candidate[1])
        if meta2.get("ocr_engine") != "timestamp-fallback" and meta2.get("suggested_title"):
            meta = meta2
    with _STATE_LOCK:
        manifest = _load_manifest(session_id, cfg)
        manifest["ocr_status"] = meta.get("ocr_status", "done")
        manifest["ocr_engine"] = meta.get("ocr_engine")
        manifest["suggested_title"] = meta.get("suggested_title")
        manifest["suggested_doc_type"] = meta.get("suggested_doc_type")
        manifest["suggested_rotation"] = meta.get("suggested_rotation")
        manifest["ocr_excerpt"] = meta.get("ocr_excerpt")
        _save_manifest(manifest, cfg)
        return serialize_session_state(manifest)


def get_session_page_image(
    session_id: str,
    page_id: str,
    *,
    kind: str = "thumb",
    settings: Settings | None = None,
) -> tuple[bytes, str]:
    pid = _validate_hex_id(page_id, "page_id")
    cfg = settings or get_settings()
    with _STATE_LOCK:
        manifest = _load_manifest(session_id, cfg)
        page = next((p for p in (manifest.get("pages") or []) if p["page_id"] == pid), None)
    if not page:
        raise ScannerNotFoundError(f"Không tìm thấy trang {page_id}")
    sdir = _session_dir(session_id, cfg)
    if kind == "preview":
        fpath = sdir / page["preview_file"]
        mime = "image/jpeg"
    else:
        fpath = sdir / page["thumb_file"]
        mime = "image/webp"
    if not fpath.is_file():
        raise ScannerNotFoundError("Tệp xem trước không còn tồn tại")
    return fpath.read_bytes(), mime


def discard_session(session_id: str, settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    sid = _validate_hex_id(session_id, "session_id")
    with _STATE_LOCK:
        jid = _SESSION_TO_JOB.pop(sid, None)
        if jid and jid in _JOBS:
            _JOBS[jid]["cancel_event"].set()
            _JOBS.pop(jid, None)
    sdir = _session_dir(sid, cfg)
    if sdir.exists():
        shutil.rmtree(sdir, ignore_errors=True)
    return {"ok": True}


# ---------------------------------------------------------------------------
# Background TTL Sweeper (2h cleanup of abandoned scan_tmp sessions)
# ---------------------------------------------------------------------------
def sweep_expired_scan_sessions(
    settings: Settings | None = None,
    *,
    ttl_seconds: int = SESSION_TTL_SECONDS,
) -> int:
    cfg = settings or get_settings()
    root = _scan_tmp_root(cfg)
    cutoff = time.time() - max(60, int(ttl_seconds))
    removed = 0
    with _STATE_LOCK:
        active_sids = {
            rec["session_id"]
            for rec in _JOBS.values()
            if rec.get("thread") is not None and rec["thread"].is_alive()
        }
    for entry in root.iterdir():
        if not entry.is_dir():
            continue
        if entry.name == "_ocr_tmp":
            # Don rac file anh OCR tam bi sot > 10 phut (khong xoa thu muc dang hoat dong)
            ocr_cutoff = time.time() - 600
            for f in entry.iterdir():
                try:
                    if f.is_file() and f.stat().st_mtime < ocr_cutoff:
                        f.unlink(missing_ok=True)
                except OSError:
                    continue
            continue
        if entry.name in active_sids:
            continue
        try:
            mtime = entry.stat().st_mtime
            mfile = entry / "manifest.json"
            if mfile.is_file():
                mtime = max(mtime, mfile.stat().st_mtime)
            if mtime < cutoff:
                shutil.rmtree(entry, ignore_errors=True)
                removed += 1
        except OSError:
            continue
    # Don map _JOBS cu > 4h
    job_cutoff = time.time() - max(ttl_seconds * 2, 14400)
    with _STATE_LOCK:
        for jid in list(_JOBS.keys()):
            rec = _JOBS[jid]
            th = rec.get("thread")
            if (th is None or not th.is_alive()) and rec.get("created_ts", 0) < job_cutoff:
                _JOBS.pop(jid, None)
    return removed


def start_scan_session_sweeper(settings: Settings | None = None) -> None:
    global _SWEEPER_STARTED
    with _SWEEPER_LOCK:
        if _SWEEPER_STARTED:
            return
        _SWEEPER_STARTED = True

    def _loop() -> None:
        while True:
            try:
                sweep_expired_scan_sessions(settings)
            except Exception as exc:  # noqa: BLE001
                logger.debug("Scanner sweeper error: %s", exc)
            time.sleep(SWEEP_INTERVAL_SECONDS)

    threading.Thread(target=_loop, name="scanner-session-sweeper", daemon=True).start()
