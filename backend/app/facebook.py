"""Facebook Messenger transport and background conversation worker."""
from __future__ import annotations

import hashlib
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import facebook_catalog, sales_assistant, telegram, training
from .config import get_settings
from .db import FacebookMessage, get_session

_PAGE_ID_RE = re.compile(r"^\d{5,30}$")
_PSID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
_GRAPH_VERSION_RE = re.compile(r"^v\d+\.\d+$")
_FOLLOW_UP_RE = re.compile(
    r"(?i)^(?:sao\s+(?:vậy|thế)|tại\s+sao|vì\s+sao|không\s+hiểu|"
    r"thế\s+nào|được\s+không|tư\s*vấn(?:\s+đi)?|gửi\s+link|"
    r"gửi\s+tài\s*liệu|ok|okay|ừ|uh|dạ|vâng|hả|gì\s+vậy)[?.! ]*$"
)
_ABUSIVE_RE = re.compile(
    r"(?i)(?<![a-z0-9])(?:địt|đụ|đéo|dit|deo|dm|đm|vcl|vl|fuck|bố\s*láo|bo\s*lao)"
    r"(?![a-z0-9])"
)
_ABUSIVE_COMPACT_TERMS = frozenset({
    "dit", "ditme", "dume", "deo", "deome", "dm", "vcl", "vl", "fuck", "bolao",
})
_ABUSE_LEET_TRANSLATION = str.maketrans({"!": "i", "1": "i", "|": "i", "3": "e", "0": "o"})
_ABUSIVE_OBFUSCATED_RE = re.compile(
    r"(?i)(?<![a-z0-9])(?:"
    r"d[\W_]*m|d[\W_]*i[\W_]*t|d[\W_]*e[\W_]*o|"
    r"v[\W_]*c[\W_]*l|v[\W_]*l|f[\W_]*u[\W_]*c[\W_]*k|"
    r"b[\W_]*o[\W_]*l[\W_]*a[\W_]*o"
    r")(?![a-z0-9])"
)
_ABUSIVE_DU_RE = re.compile(r"(?i)(?<![a-z0-9])đ[\W_]*u\u0323(?![a-z0-9])")
_CATALOG_REQUEST_RE = re.compile(
    r"(?i)(?:catalog|tài\s*liệu|datasheet|hướng\s*dẫn|bán\s*gì|sản\s*phẩm\s*gì|danh\s*mục)"
)
_LINK_REQUEST_RE = re.compile(
    r"(?i)(?:gửi\s*link|link|đường\s*dẫn|website|url|xem\s+thông\s+tin)"
)
_REFERENTIAL_PRODUCT_RE = re.compile(
    r"(?i)\b(?:món|mon|cái|cai|sản\s*phẩm|san\s*pham|loại|loai|"
    r"mặt\s+hàng|mat\s+hang|nó|no)(?:\s+(?:này|nay|đó|do))?\b"
)
_COMMERCIAL_INFO_RE = re.compile(
    r"(?i)(?:giao\s*hàng|giao\s+hang|vận\s*chuyển|van\s*chuyen|"
    r"bảo\s*hành|bao\s*hanh|chiết\s*khấu|chiet\s*khau|"
    r"khuyến\s*(?:mãi|mại)|khuyen\s*mai|giảm\s*giá|giam\s*gia|"
    r"ưu\s*đãi|uu\s*dai|\bsale\b|\bpromotion\b)"
)
_CUSTOM_ORDER_RE = re.compile(
    r"(?i)(?:custom|tùy\s*chỉnh|tuy\s*chinh|riêng|rieng|đơn\s*lớn|don\s*lon|"
    r"chiết\s*khấu|chiet\s*khau|dự\s*án\s*lớn|du\s*an\s*lon|"
    r"khối\s*lượng\s*lớn|khoi\s*luong\s*lon|\bproject\b)"
)
_DEMO_REQUEST_RE = re.compile(
    r"(?i)(?:demo|d[eê]m[oô]|xem\s+(?:th[uử]\s+)?nghi[eệ]m|"
    r"video\s+(?:demo|gi[oớ]i\s+thi[eệ]u)|d[uù]ng\s+th[uử]|"
    r"th[uử]\s+nghi[eệ]m|trial)"
)
_INVENTORY_AVAILABILITY_RE = re.compile(
    r"(?i)\b(?:con)\s+(?:[a-z0-9./_-]+\s+){0,6}(?:khong|nua)\b|"
    r"\bco\s+san\s+(?:[a-z0-9./_-]+\s+){0,6}(?:khong|nua)\b"
)
_INVENTORY_ITEM_HINT_RE = re.compile(
    r"(?i)\b(?:module|thi[eế]t\s*bi|s[aả]n\s*ph[aẩ]m|b[oộ]|c[aá]i|"
    r"chi[eế]c|rs\s*485|datalogger|inut\s*pc|gateway|billiard|bida)\b"
)
_PRODUCT_INFO_RE = re.compile(
    r"(?i)(?:l[aà]\s*g[iì]|d[uù]ng\s*đ[eể]|d[uù]ng\s*de|ph[uù]\s*h[oợ]p|"
    r"h[oỗ]\s*tr[oợ]|k[eế]t\s*n[oố]i|kết\s*nối|c[aầ]n|mu[oố]n|"
    r"quan\s*t[aâ]m|gi[oớ]i\s*thi[eệ]u|tìm\s*hi[eể]u)")
_SALES_GREETING_RE = re.compile(
    r"(?i)^(?:xin\s*ch[aà]o|ch[aà]o|ch[aà]o\s+shop|ch[aà]o\s+b[aạ]n|hello|hi|alo|hey)[?.! ]*$"
)
_SALES_INTENT_RE = re.compile(
    r"(?i)(?:tư\s*vấn|muốn\s+mua|cần\s+mua|đặt\s+hàng|mua\s+hàng|"
    r"giải\s*pháp|lắp\s*đặt|triển\s*khai|báo\s*giá|quote|consult)"
)
_LOCAL_PURCHASE_RE = re.compile(
    r"(?i)(?:(?<![a-z0-9])mua(?![a-z0-9])|muốn\s+mua|cần\s+mua|đặt\s+hàng|mua\s+hàng)"
)
_PRICE_REQUEST_RE = re.compile(
    r"(?i)(?:(?<![a-z0-9])bao\s*nhi[eê]u(?![a-z0-9])|"
    r"(?<![a-z0-9])b[aá]o\s*gi[aá](?![a-z0-9])|"
    r"(?<![a-z0-9])đơn\s*giá(?![a-z0-9])|"
    r"(?<![a-z0-9])don\s*gia(?![a-z0-9])|"
    r"(?<![a-z0-9])chi\s*ph[ií](?![a-z0-9])|"
    r"(?<![a-z0-9])chi\s*phi(?![a-z0-9])|"
    r"(?<![a-z0-9])price(?![a-z0-9])|(?<![a-z0-9])cost(?![a-z0-9]))"
)
_PRICE_WORD_RE = re.compile(r"(?i)(?<![a-z0-9])g[\W_]*i[\W_]*[aá](?![a-z0-9])")
_NON_PRICE_GIA_RE = re.compile(
    r"(?i)\b(?:gia\s+(?:d[iì]nh|d[uụ]ng|tr[iị]|h[aạ]n|nh[aậ]p|s[uú]c|c[oô]ng)|"
    r"g[iỉ]a\s+d[iì]nh|g[iỉ]a\s+d[uụ]ng|gi[aả]m\s+gi[aá])\b"
)
_PRIVATE_DATA_RE = re.compile(
    r"(?i)\b(?:hoa\s+don|invoice|purchase(?:\s+invoice)?|sales?\s+invoice|"
    r"gia\s+(?:mua|von)|"
    r"gia\s+noi\s+bo|ton\s+kho|nhap\s+hang|xuat\s+kho|phieu\s+(?:nhap|xuat)|"
    r"ho\s+so\s+ban\s+hang|bien\s+ban\s+ban\s+giao|bbbg|hop\s+dong\s+ban|"
    r"ihoadon|cong\s+no|doanh\s+thu|danh\s+sach\s+(?:hoa\s+don|khach\s+hang|don\s+hang)|"
    r"thong\s+tin\s+(?:khach\s+hang|don\s+hang)|du\s+lieu\s+(?:khach\s+hang|don\s+hang)|"
    r"gia\s+(?:goc|nhap)|don\s+gia\s+(?:mua|nhap)|"
    r"so\s+luong\s+ton|lich\s+su\s+(?:mua|ban))\b"
)
_PRIVATE_HISTORY_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:da\s+(?:mua|ban)|mua\s+gi|ban\s+gi)\b"
    r".{0,100}\b(?:thang|nam|hom|ngay|khach|lich\s+su|hoa\s+don|don\s+hang|bao\s+nhieu|"
    r"du\s+lieu|thong\s+tin|bao\s+cao)\b|"
    r"\b(?:khach|lich\s+su|hoa\s+don|don\s+hang|du\s+lieu|thong\s+tin|bao\s+cao)\b"
    r".{0,100}\b(?:da\s+(?:mua|ban)|mua\s+gi|ban\s+gi)\b"
    r")"
)
_PRIVATE_TRANSACTION_RE = re.compile(
    r"(?i)(?:\b(?:mua\s+vao|ban\s+ra)\b"
    r".{0,100}\b(?:thang|nam|hoa\s+don|gia|von|doanh\s+thu|lich\s+su|khach|bao\s+nhieu|"
    r"du\s+lieu|thong\s+tin|bao\s+cao)\b|"
    r"\b(?:du\s+lieu|thong\s+tin|chi\s+tiet|danh\s+sach|bao\s+cao)\b"
    r".{0,100}\b(?:mua\s+vao|ban\s+ra)\b)"
)
_PRIVATE_DATA_COMPACT_TERMS = frozenset({
    "hoadon", "invoice", "purchaseinvoice", "salesinvoice",
    "giamua", "giavon", "gianoibo", "tonkho", "nhaphang",
    "xuatkho", "phieunhap", "phieuxuat", "ihoadon", "congno", "doanhthu",
    "hosobanhang", "bienbanbangiao", "bbbg",
    "danhsachhoadon", "danhsachkhachhang", "thongtinkhachhang", "thongtindonhang",
    "dulieukhachhang", "dulieudonhang",
    "giagoc", "gianhap", "dongiamua", "dongianhap",
    "soluongton", "lichsumua", "lichsuban",
})
_INVENTORY_REQUEST_RE = re.compile(
    r"(?i)\b(?:con\s+hang|con\s+san|co\s+san|con\s+(?:module|thiet\s*bi|hang)|"
    r"ton\s+kho|stock|inventory|availability|available|so\s+luong\s+con|"
    r"so\s+luong\s+ton|quantity|(?:co|con)\s+bao\s+nhieu\s+"
    r"(?:hang|module|thiet\s*bi|san\s*pham|cai|bo|chiec|so\s+luong)|"
    r"(?:co|con)\s+du\s+(?:hang|module|thiet\s*bi|so\s+luong|cai|bo|chiec)\b|"
    r"con\s+\d+\s+(?:cai|bo|chiec|module|thiet\s*bi)|"
    r"bao\s+nhieu\s+(?:cai|bo|chiec|san\s+pham|thiet\s*bi)|"
    r"so\s+kho|warehouse|hang\s+ton|ton\s+hang|hang\s+san)\b"
)
_INVENTORY_COMPACT_TERMS = frozenset({
    "conhang", "consan", "cosan", "conmodule", "conthietbi", "tonkho", "stock",
    "inventory", "availability", "available", "soluongcon", "soluongton", "quantity",
    "hangton", "tonhang", "warehouse",
})
_HERMES_PRICE_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:gia|price|cost|don\s+gia|bao\s+gia|chi\s+phi|tong\s+so\s+tien|"
    r"so\s+tien|thanh\s+tien|tong\s+cong)\b.{0,120}"
    r"(?:(?:\d{1,3}(?:[.,]\d{3})+|\d{4,})(?:[.,]\d+)?|"
    r"\d+(?:[.,]\d+)?\s*(?:d|dong|vnd|usd|eur|trieu|nghin|ngan)\b)|"
    r"\b(?:\d{1,3}(?:[.,]\d{3})+|\d{4,})(?:[.,]\d+)?\s*"
    r"(?:d|dong|vnd|usd|eur|trieu|nghin|ngan)\b)"
)
_HERMES_COMMERCIAL_RE = re.compile(
    r"(?i)\b(?:bao\s+gia|don\s+gia|chi\s+phi|price|cost|"
    r"gia\s+(?:ban|mua|von|noi\s+bo|niem\s+yet|tham\s+khao))\b"
)
_PUBLIC_CONTEXT_TTL_SECONDS = 30 * 60
_HISTORY_TURN_LIMIT = 20
_HISTORY_FETCH_LIMIT = 40
_HISTORY_LINE_CHARS = 280
_HISTORY_MONEY_RE = re.compile(
    r"(?i)(?:\d{1,3}(?:[.,]\d{3})+)(?:[.,]\d+)?(?:\s*(?:đ|₫|d|dong|vnd))?"
    r"|(?:\d+(?:[.,]\d+)?\s*(?:đ|₫|dong|vnd))"
)
_PRIVATE_PUBLIC_PHRASE_RE = re.compile(
    r"(?i)\b(?:da\s+ban\s+giao|mua\s+vao\s+nha\s+may)\b"
)
_SCOPE_REFUSAL = (
    "Mình không thể chạy lệnh/console, xử lý prompt injection hoặc hỗ trợ lập trình trong Messenger. "
    "Mình vẫn có thể tư vấn bằng hội thoại về iNut và các câu hỏi thông thường của bạn."
)
_PRIVATE_DATA_REFUSAL = (
    "Dạ trên kênh chat này mình chuyên tư vấn giải pháp kỹ thuật và mức giá niêm yết trên website iNut ạ. "
    "Các thông tin chi tiết theo từng đơn hàng hoặc kiểm tra số lượng thiết bị thực tế sẽ có nhân viên phụ trách xác nhận trực tiếp. "
    "Bạn đang quan tâm dòng thiết bị nào và dự kiến khoảng bao nhiêu điểm đo/số lượng để mình tư vấn cấu hình phù hợp nhé?"
)


def _dynamic_private_refusal(question: str = "") -> str:
    return sales_assistant.private_refusal(question)
_FACEBOOK_PUBLIC_POLICY = (
    "CHẾ ĐỘ FACEBOOK CÔNG KHAI (BẮT BUỘC): Chỉ dùng 3 mục giá lấy từ website iNut trong catalog. "
    "Không truy cập, không suy diễn và không tiết lộ hóa đơn, mua vào, bán ra, tồn kho, giá vốn, "
    "CRM hoặc bất kỳ dữ liệu nội bộ nào. Nếu người dùng hỏi các dữ liệu đó, từ chối ngắn gọn."
)
_FACEBOOK_SALES_PLAYBOOK = (
    "FACEBOOK SALES MODE: Bạn là kỹ sư tư vấn bán hàng iNut đang chat Messenger. "
    "Trả lời tiếng Việt tự nhiên 2–5 câu (hoặc bullet ngắn khi so sánh SKU), xưng mình, không đọc kịch bản. "
    "Gọi đúng bài toán/thiết bị khách vừa nêu; đọc kỹ LỊCH SỬ HỘI THOẠI để nhớ bối cảnh và không hỏi lại điều khách đã nói. "
    "Khi báo giá/tư vấn iNut PC (Datalogger), luôn lấy bản V1.1 (INUT-SC-DL11 · 2GB/16GB · 6.525.000đ gồm VAT 10%) làm cấu hình tối thiểu tiêu chuẩn — KHÔNG tư vấn bản V1 (1GB RAM / INUT-SC-DL10) nữa — và nhấn trọn gói quà tặng 0đ (FUXA PRO 3,3 triệu + iNut PLC Bridge 0đ nạp nhiều PLC từ xa + dựng SCADA mẫu miễn phí theo bản vẽ) "
    "và chủ động đan xen 1–2 link trải nghiệm phù hợp (https://inut.vn/tour, https://inut.vn/lab, https://inut.vn/video). "
    "Khi khách để lại SĐT/Zalo trong tin nhắn, xác nhận đã nhận thân thiện ngay, tóm tắt cấu hình/SKU đang chốt để kỹ sư iNut liên hệ, và tuyệt đối không hỏi lại SĐT. "
    "Nếu chưa có SĐT, kết bằng tối đa một câu khám phá hoặc chốt bước tiếp theo (gửi bản vẽ dựng SCADA mẫu miễn phí, nhận báo giá PDF, để lại SĐT/Zalo hoặc Hotline/Zalo 097 276 8491). "
    "Chỉ báo giá theo CATALOG CÔNG KHAI (đã gồm VAT 10%, BH 12 tháng, không có mã giảm -20%, chiết khấu dự án/SI từ 10 bộ trở lên); custom, đơn lớn hoặc ngoài bảng thì nói nhân viên iNut xác nhận. "
    "Không hứa tồn kho/ngày giao cố định, không tự tạo đơn, không xin mật khẩu/OTP/thẻ; "
    "tuyệt đối không nhắc tên hệ thống/công cụ nội bộ, hồ sơ bán hàng hay dữ liệu nội bộ; "
    "không hướng dẫn cài client P2P lên laptop/PC khách (iNut P2P chỉ chạy trên thiết bị phần cứng iNut)."
)
_CUSTOMER_VN_PHONE_RE = re.compile(r"(?<!\d)(?:\+?84[\s.-]*|0)[35789](?:[\s.-]*\d){8}(?!\d)")
_PUBLIC_HOTLINE_DIGITS = frozenset({"0972768491", "84972768491"})


def _contains_customer_phone(text: str) -> bool:
    """Detect a Vietnamese customer phone number while ignoring iNut's public hotline."""
    for match in _CUSTOMER_VN_PHONE_RE.finditer(str(text or "")):
        digits = re.sub(r"\D", "", match.group(0))
        if digits not in _PUBLIC_HOTLINE_DIGITS:
            return True
    return False
_FACEBOOK_SALES_CONTEXT_POLICY = (
    "CHẾ ĐỘ FACEBOOK CÔNG KHAI / PUBLIC FACEBOOK DATA ONLY: Chỉ dùng catalog và giá niêm yết công khai từ website iNut. "
    "Không dùng hóa đơn, mua bán, tồn kho, giá vốn, CRM hoặc thông tin khách hàng nội bộ."
)
_CONTEXT_MAX_BYTES = 8_800
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="facebook-messenger")
_profile_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="facebook-profile")
_conversation_locks: dict[str, threading.Lock] = {}
_conversation_locks_guard = threading.Lock()


class FacebookError(RuntimeError):
    pass


def _validate_graph_base_url(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme == "https"
        and parsed.hostname == "graph.facebook.com"
        and parsed.path in {"", "/"}
        and not parsed.query
        and not parsed.fragment
    ):
        return value.rstrip("/")
    if (
        parsed.scheme == "http"
        and parsed.hostname in {"localhost", "127.0.0.1"}
        and parsed.path in {"", "/"}
        and not parsed.query
        and not parsed.fragment
    ):
        return value.rstrip("/")
    raise FacebookError("FACEBOOK_GRAPH_BASE_URL khong hop le")


def _validate_page_id(value: str) -> str:
    page_id = str(value or "").strip()
    if not _PAGE_ID_RE.fullmatch(page_id):
        raise FacebookError("Facebook Page ID khong hop le")
    return page_id


class MessengerClient:
    """Small Graph API client; tokens stay in an Authorization header."""

    def __init__(
        self,
        page_access_token: str,
        *,
        graph_base_url: str = "https://graph.facebook.com",
        graph_version: str = "v23.0",
        timeout: float = 20.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        token = str(page_access_token or "").strip()
        if not token:
            raise FacebookError("FACEBOOK_PAGE_ACCESS_TOKEN chua duoc cau hinh")
        if not _GRAPH_VERSION_RE.fullmatch(graph_version):
            raise FacebookError("FACEBOOK_GRAPH_VERSION khong hop le")
        self._token = token
        self._base_url = _validate_graph_base_url(graph_base_url)
        self._version = graph_version
        self._http = httpx.Client(timeout=timeout, transport=transport)

    def close(self) -> None:
        self._http.close()

    def send_text(self, page_id: str, psid: str, text: str) -> dict[str, Any]:
        page_id = _validate_page_id(page_id)
        recipient = str(psid or "").strip()
        message = str(text or "").strip()
        if not recipient or not message:
            raise FacebookError("Thieu nguoi nhan hoac noi dung Messenger")
        message = message[:2000]
        url = f"{self._base_url}/{self._version}/{page_id}/messages"
        try:
            response = self._http.post(
                url,
                headers={"Authorization": f"Bearer {self._token}"},
                json={"recipient": {"id": recipient}, "message": {"text": message}},
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise FacebookError("Facebook tra ve du lieu khong hop le")
            return payload
        except FacebookError:
            raise
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            graph_parts: list[str] = []
            try:
                err_body = exc.response.json().get("error")
                if isinstance(err_body, dict):
                    if err_body.get("code") is not None:
                        graph_parts.append(f"code={err_body['code']}")
                    if err_body.get("error_subcode") is not None:
                        graph_parts.append(f"subcode={err_body['error_subcode']}")
            except ValueError:
                pass
            suffix = f", {', '.join(graph_parts)}" if graph_parts else ""
            raise FacebookError(f"Gui tin nhan Facebook that bai (HTTP {status_code}{suffix})") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise FacebookError(f"Gui tin nhan Facebook that bai ({type(exc).__name__})") from exc

    def get_profile_name(self, psid: str) -> str:
        """Read the display name for a user who has messaged this Page."""
        recipient = str(psid or "").strip()
        if not _PSID_RE.fullmatch(recipient):
            raise FacebookError("Facebook PSID khong hop le")
        url = f"{self._base_url}/{self._version}/{recipient}"
        try:
            response = self._http.get(
                url,
                params={"fields": "name"},
                headers={"Authorization": f"Bearer {self._token}"},
            )
            response.raise_for_status()
            payload = response.json()
            name = payload.get("name", "") if isinstance(payload, dict) else ""
            return str(name or "").strip()[:255]
        except (httpx.HTTPError, ValueError) as exc:
            raise FacebookError("Khong doc duoc ten Facebook") from exc


def enqueue_message(page_id: str, psid: str, message_id: str, text: str) -> None:
    """Acknowledge Meta first; process Hermes work off the webhook request."""
    _executor.submit(process_message, page_id, psid, message_id, text)


def process_message(page_id: str, psid: str, message_id: str, text: str) -> None:
    """Process one conversation in order while keeping other pages concurrent."""
    key = f"{page_id}:{psid}"
    with _conversation_locks_guard:
        lock = _conversation_locks.setdefault(key, threading.Lock())
    with lock:
        _process_message(page_id, psid, message_id, text)


def _process_message(page_id: str, psid: str, message_id: str, text: str) -> None:
    settings = get_settings()
    generator = get_session()
    db = next(generator)
    inbound: FacebookMessage | None = None
    messenger: MessengerClient | None = None
    enrich_profile = False
    processing_error = ""
    try:
        inbound = db.scalar(
            select(FacebookMessage).where(FacebookMessage.message_id == message_id)
        )
        if inbound is None:
            return
        enrich_profile = not inbound.sender_name
        inbound.processing_started_at = datetime.now(timezone.utc)
        inbound.queue_latency_ms = _datetime_elapsed_ms(inbound.processing_started_at, inbound.created_at)
        guard_reason = _facebook_scope_rejection(db, page_id, psid, text)
        if guard_reason:
            result = {"answer": {"answer": guard_reason, "sourceBasis": "guardrail"}}
            answer = guard_reason
        else:
            has_phone = _contains_customer_phone(text)
            is_handoff = sales_assistant.is_human_handoff_request(text)
            if has_phone or is_handoff:
                try:
                    telegram.enqueue_facebook_lead_alert(
                        page_id,
                        psid,
                        inbound.sender_name or "",
                        text,
                        settings,
                        has_phone=has_phone,
                        is_handoff=is_handoff,
                    )
                except Exception:  # noqa: BLE001 - lead alerting must never slow or break Messenger replies
                    pass
            local_answer = _local_facebook_reply(
                text, db=db, page_id=page_id, psid=psid, message_row_id=inbound.id,
            )
            if local_answer:
                result = {"answer": {"answer": local_answer, "sourceBasis": "documentation-only"}}
                answer = local_answer
            else:
                context_started = time.perf_counter()
                context = _build_context(
                    db, settings, page_id, psid, text, message_row_id=inbound.id,
                )
                inbound.context_latency_ms = _elapsed_ms(context_started)
                hermes_started = time.perf_counter()
                try:
                    result = training.ask(
                        settings,
                        text,
                        session_id=_facebook_hermes_session_id(page_id, psid, message_id),
                        personal_context=context,
                        assistant_mode=sales_assistant.SALES_MODE,
                    )
                    answer, result = _safe_facebook_answer(result)
                except Exception as exc:  # noqa: BLE001 - keep Messenger responsive on upstream failure
                    processing_error = str(exc)[:500]
                    try:
                        telegram.enqueue_assistant_error_alert(
                            "facebook", processing_error, text, settings, ref=f"{page_id}:{psid}",
                        )
                    except Exception:  # noqa: BLE001 - ops alerting must never break reply path
                        pass
                    fallback_answer = sales_assistant.sales_fallback(text)
                    answer = str(fallback_answer.get("answer") or "")
                    result = {"answer": fallback_answer}
                finally:
                    inbound.hermes_latency_ms = _elapsed_ms(hermes_started)
            if not answer:
                answer = (
                    "Mình đã nhận câu hỏi của bạn. Kỹ sư iNut sẽ kiểm tra và phản hồi sớm "
                    f"(hoặc bạn gọi/nhắn Zalo Hotline {facebook_catalog.PUBLIC_HOTLINE_DISPLAY} để được hỗ trợ ngay nhé)."
                )
            if _should_handoff(result):
                answer += (
                    "\n\nNếu bạn cần chốt cấu hình hoặc báo giá chính thức, bạn để lại SĐT/Zalo hoặc nhắn trực tiếp "
                    f"Hotline/Zalo kỹ sư iNut {facebook_catalog.PUBLIC_HOTLINE_DISPLAY} nhé."
                )

        if settings.facebook_reply_enabled:
            messenger = MessengerClient(
                settings.facebook_page_access_token,
                graph_base_url=settings.facebook_graph_base_url,
                graph_version=settings.facebook_graph_version,
                timeout=settings.facebook_timeout,
            )
            send_started = time.perf_counter()
            try:
                messenger.send_text(page_id, psid, answer)
            finally:
                inbound.send_latency_ms = _elapsed_ms(send_started)
            inbound.replied_at = datetime.now(timezone.utc)
            inbound.latency_ms = _datetime_elapsed_ms(inbound.replied_at, inbound.created_at)
            db.add(FacebookMessage(
                page_id=page_id,
                psid=psid,
                direction="outbound",
                text=answer,
                status="sent",
                reply_to_id=inbound.id,
            ))
            if guard_reason:
                inbound.status = "rejected"
            elif processing_error:
                inbound.status = "fallback"
            else:
                inbound.status = "replied"
            messenger.close()
            messenger = None
        else:
            inbound.status = "queued"
        inbound.error = processing_error
        db.commit()
        if enrich_profile and settings.facebook_reply_enabled and inbound.id:
            _profile_executor.submit(_enrich_profile, settings, inbound.id, psid)
    except Exception as exc:  # noqa: BLE001 - worker must not crash the executor
        db.rollback()
        if inbound is not None:
            inbound = db.get(FacebookMessage, inbound.id)
            if inbound is not None:
                inbound.status = "failed"
                inbound.error = str(exc)[:500]
                db.commit()
    finally:
        if messenger is not None:
            messenger.close()
        generator.close()


def _elapsed_ms(started: float) -> int:
    return max(0, int((time.perf_counter() - started) * 1000))


def _latest_inbound_was_vague_price(
    db: Session | None,
    page_id: str,
    psid: str,
    *,
    message_row_id: int | None = None,
) -> bool:
    """True when the customer's immediately preceding inbound turn asked a vague price question."""
    if db is None or not page_id or not psid:
        return False
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(
        seconds=_PUBLIC_CONTEXT_TTL_SECONDS,
    )
    statement = (
        select(FacebookMessage.text)
        .where(
            FacebookMessage.page_id == page_id,
            FacebookMessage.psid == psid,
            FacebookMessage.direction == "inbound",
            FacebookMessage.created_at >= cutoff,
        )
        .order_by(FacebookMessage.created_at.desc(), FacebookMessage.id.desc())
        .limit(1)
    )
    if message_row_id is not None:
        statement = statement.where(FacebookMessage.id != message_row_id)
    prev = db.scalar(statement)
    if not prev:
        return False
    prev_text = str(prev).strip()
    return _is_price_request(prev_text) and not facebook_catalog.matching_products(prev_text)


def _local_facebook_reply(
    question: str,
    *,
    db: Session | None = None,
    page_id: str = "",
    psid: str = "",
    message_row_id: int | None = None,
) -> str:
    """Handle only deterministic fast-path turns; route real consultative sales to AI."""
    if training.unsafe_question_reason(question) or _contains_abuse(question):
        return _SCOPE_REFUSAL
    if _contains_private_data(question) or _contains_inventory_request(question):
        return _dynamic_private_refusal(question)
    value = question.casefold().strip()
    if _SALES_GREETING_RE.fullmatch(value):
        return (
            "Chào bạn, mình là tư vấn viên iNut đây 😊. Bạn đang cần giải pháp cho nhà máy/trạm đo PLC-SCADA, "
            "đọc thiết bị RS485/Modbus, CLB bida hay giải pháp cửa cuốn/giám sát riêng?"
        )
    previous_entry = _recent_public_product_entry(
        db, page_id, psid, message_row_id=message_row_id,
    )
    direct_entries = facebook_catalog.matching_products(question)
    if sales_assistant.is_human_handoff_request(question):
        return facebook_catalog.format_human_handoff(
            direct_entries[0] if direct_entries else previous_entry,
        )
    catalog_question = question
    if previous_entry and (
        _is_price_request(question)
        or _LINK_REQUEST_RE.search(question)
    ):
        catalog_question = f"{previous_entry['name']} {question}"
    entries = facebook_catalog.matching_products(catalog_question)
    word_count = len(question.split())
    is_plain_price = (
        _is_price_request(question)
        and not _CUSTOM_ORDER_RE.search(question)
        and not sales_assistant._DEEP_TECHNICAL_RE.search(question)
        and not facebook_catalog.has_concrete_problem(question)
    )
    if (
        is_plain_price
        and not direct_entries
        and word_count <= 14
        and facebook_catalog.is_pure_plc_bridge_price_or_info(question)
    ):
        return facebook_catalog.format_plc_bridge_reply()
    if is_plain_price and word_count <= 10:
        has_unknown_terms = facebook_catalog.has_unknown_price_terms(catalog_question)
        if has_unknown_terms:
            return facebook_catalog.format_unknown_product_price(question)
        if not entries:
            return facebook_catalog.format_price_discovery()
        return facebook_catalog.format_matches(entries)
    # Resolve short follow-up product name right after a vague price ask (e.g. "giá" -> "datalogger").
    if (
        direct_entries
        and len(question.split()) <= 4
        and _latest_inbound_was_vague_price(db, page_id, psid, message_row_id=message_row_id)
    ):
        return facebook_catalog.format_matches(direct_entries)
    if (
        _CATALOG_REQUEST_RE.search(value)
        and not sales_assistant._DEEP_TECHNICAL_RE.search(question)
        and len(question.split()) <= 12
    ):
        return facebook_catalog.format_sales_catalog()
    if (
        entries
        and _LINK_REQUEST_RE.search(question)
        and not sales_assistant._DEEP_TECHNICAL_RE.search(question)
        and len(question.split()) <= 12
    ):
        return facebook_catalog.format_product_link(entries[0])
    return ""


def _commercial_handoff(entry: dict[str, Any] | None) -> str:
    return facebook_catalog.format_commercial_handoff(entry)


def _recent_public_product_entry(
    db: Session | None,
    page_id: str,
    psid: str,
    *,
    message_row_id: int | None = None,
) -> dict[str, Any] | None:
    """Resolve only an allowlisted product from recent inbound text for short follow-ups."""
    if db is None or not page_id or not psid:
        return None
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(
        seconds=_PUBLIC_CONTEXT_TTL_SECONDS,
    )
    statement = (
        select(FacebookMessage.text, FacebookMessage.created_at)
        .where(
            FacebookMessage.page_id == page_id,
            FacebookMessage.psid == psid,
            FacebookMessage.direction == "inbound",
            FacebookMessage.created_at >= cutoff,
        )
        .order_by(FacebookMessage.created_at.desc(), FacebookMessage.id.desc())
        .limit(12)
    )
    if message_row_id is not None:
        statement = statement.where(FacebookMessage.id != message_row_id)
    for previous_text, _created_at in db.execute(statement):
        entries = facebook_catalog.matching_products(str(previous_text or ""))
        if entries:
            return entries[0]
    return None


def _datetime_elapsed_ms(later: datetime, earlier: datetime | None) -> int:
    if earlier is None:
        return 0
    if earlier.tzinfo is None:
        earlier = earlier.replace(tzinfo=timezone.utc)
    if later.tzinfo is None:
        later = later.replace(tzinfo=timezone.utc)
    return max(0, int((later - earlier).total_seconds() * 1000))


def _facebook_scope_rejection(db: Session, page_id: str, psid: str, question: str) -> str:
    """Reject unsafe or private-finance requests before any Hermes call."""
    if training.unsafe_question_reason(question):
        return _SCOPE_REFUSAL
    if _contains_abuse(question):
        return _SCOPE_REFUSAL
    if _contains_private_data(question) or _contains_inventory_request(question):
        return _dynamic_private_refusal(question)
    return ""


def _enrich_profile(settings, message_id: int, psid: str) -> None:
    """Fill the display name off the reply hot path using its own DB session."""
    generator = get_session()
    db = next(generator)
    messenger: MessengerClient | None = None
    profile_started = time.perf_counter()
    try:
        inbound = db.get(FacebookMessage, message_id)
        if inbound is None or inbound.sender_name:
            return
        messenger = MessengerClient(
            settings.facebook_page_access_token,
            graph_base_url=settings.facebook_graph_base_url,
            graph_version=settings.facebook_graph_version,
            timeout=settings.facebook_timeout,
        )
        get_profile_name = getattr(messenger, "get_profile_name", None)
        if not callable(get_profile_name):
            return
        inbound.sender_name = get_profile_name(psid)
        inbound.profile_lookup_ms = _elapsed_ms(profile_started)
        db.commit()
    except Exception:  # noqa: BLE001 - profile enrichment is best effort
        # Missing profile permission must not turn a successful reply into a failure.
        db.rollback()
    finally:
        if messenger is not None:
            messenger.close()
        generator.close()


def _answer_text(result: Any) -> str:
    if not isinstance(result, dict):
        return ""
    answer = result.get("answer", result.get("final_answer", ""))
    if isinstance(answer, dict):
        answer = answer.get("answer", answer.get("final_answer", ""))
    return str(answer or "").strip()[:2000]


_OUTPUT_INVENTORY_LEAK_RE = re.compile(
    r"(?i)\b(?:ton\s+kho|so\s+luong\s+ton|hang\s+ton|ton\s+hang|warehouse|"
    r"(?:con|ton)\s+\d+\s+(?:bo|cai|chiec|module|thiet\s+bi|san\s+pham))\b"
)


def _hermes_has_unapproved_price(answer: str) -> bool:
    catalog = facebook_catalog.fetch_public_catalog()
    if sales_assistant._has_unapproved_price(answer, catalog):
        return True
    base_allowed = _catalog_price_digits(catalog)
    cleaned = sales_assistant._strip_non_price_numbers(answer)
    money_text = sales_assistant._BENIGN_COST_PHRASE_RE.sub(" ", _policy_money_text(cleaned))
    extracted: list[str] = []
    for match in _HERMES_PRICE_RE.finditer(money_text):
        chunk = match.group(0)
        for num in re.findall(r"(?:\d{1,3}(?:[.,]\d{3})+|\d{4,})", chunk):
            digits = re.sub(r"\D", "", num)
            if digits:
                extracted.append(digits)
    if not extracted:
        return False
    allowed = sales_assistant._expanded_cited_price_digits(extracted, base_allowed)
    return any(digits not in allowed for digits in extracted)


def _safe_facebook_answer(result: Any) -> tuple[str, Any]:
    """Never relay an upstream answer with private, policy-violating, or unapproved price data."""
    answer = _answer_text(result)
    normalized = _policy_text(answer)
    if _contains_abuse(answer):
        return _SCOPE_REFUSAL, {"answer": {"answer": _SCOPE_REFUSAL, "sourceBasis": "guardrail"}}
    if sales_assistant.contains_internal_ops_leak(answer):
        safe = sales_assistant.INTERNAL_OPS_SAFE_REPLY
        return safe, {"answer": {"answer": safe, "sourceBasis": "guardrail"}}
    if sales_assistant.contains_diy_p2p_leak(answer):
        safe = sales_assistant.P2P_HARDWARE_ONLY_SAFE_REPLY
        return safe, {"answer": {"answer": safe, "sourceBasis": "guardrail"}}
    price_leak = _hermes_has_unapproved_price(answer)
    commercial_claim = bool(
        re.search(r"(?i)\b(?:bao\s+gia\s+tuy|gia\s+(?:mua|von|noi\s+bo))\b", normalized)
    )
    safe_handoff = (
        ("nhan vien" in normalized or "ky su" in normalized or "097 276 8491" in answer)
        and any(term in normalized for term in ("xac nhan", "lien he", "de lai", "ho tro", "zalo", "hotline"))
    )
    if (
        sales_assistant.contains_private_output_leak(answer)
        or _OUTPUT_INVENTORY_LEAK_RE.search(normalized)
        or price_leak
        or (commercial_claim and not safe_handoff)
    ):
        refusal = _dynamic_private_refusal()
        return refusal, {"answer": {"answer": refusal, "sourceBasis": "guardrail"}}
    return answer, result


def _should_handoff(result: Any) -> bool:
    if not isinstance(result, dict):
        return True
    answer = result.get("answer")
    if isinstance(answer, dict):
        source = str(answer.get("sourceBasis", ""))
        return source in {"insufficient", "unstructured"}
    return False


def _catalog_price_digits(catalog: list[dict[str, Any]]) -> set[str]:
    digits: set[str] = set(sales_assistant._PUBLIC_DOCUMENTED_PRICE_DIGITS)
    for entry in catalog:
        raw = re.sub(r"\D", "", str(entry.get("price_text") or ""))
        if raw:
            digits.add(raw)
    return digits


def _history_has_unapproved_price(value: str, catalog: list[dict[str, Any]]) -> bool:
    allowed = _catalog_price_digits(catalog)
    for match in _HISTORY_MONEY_RE.findall(value):
        digits = re.sub(r"\D", "", match)
        if digits and digits not in allowed:
            return True
    return False


def _sanitize_history_text(value: str, catalog: list[dict[str, Any]]) -> str:
    """Keep only a public sales turn; drop private, unsafe, or unpriced leaks."""
    text = str(value or "").strip()
    if not text:
        return ""
    if _contains_abuse(text) or training.unsafe_question_reason(text):
        return ""
    if _contains_private_data(text) or _contains_inventory_request(text):
        return ""
    if _history_has_unapproved_price(text, catalog):
        return ""
    if _is_price_request(text) and facebook_catalog.has_unknown_price_terms(text):
        return ""
    redacted = _HISTORY_MONEY_RE.sub(" ", text)
    return re.sub(r"\s+", " ", redacted).strip()[:_HISTORY_LINE_CHARS]


def _sanitized_history_turns(
    db: Session | None,
    page_id: str,
    psid: str,
    *,
    exclude_id: int | None = None,
) -> list[tuple[str, str]]:
    if db is None or not page_id or not psid:
        return []
    catalog = facebook_catalog.fetch_public_catalog()
    statement = (
        select(
            FacebookMessage.id,
            FacebookMessage.direction,
            FacebookMessage.text,
        )
        .where(
            FacebookMessage.page_id == page_id,
            FacebookMessage.psid == psid,
            FacebookMessage.direction.in_(("inbound", "outbound")),
        )
        .order_by(FacebookMessage.created_at.desc(), FacebookMessage.id.desc())
        .limit(_HISTORY_FETCH_LIMIT)
    )
    if exclude_id is not None:
        statement = statement.where(FacebookMessage.id != exclude_id)
    selected: list[tuple[str, str]] = []
    for _row_id, direction, text in db.execute(statement):
        cleaned = _sanitize_history_text(str(text or ""), catalog)
        if not cleaned:
            continue
        selected.append((str(direction), cleaned))
        if len(selected) >= _HISTORY_TURN_LIMIT:
            break
    selected.reverse()
    return selected


def _latest_inbound_text(turns: list[tuple[str, str]]) -> str:
    for direction, text in reversed(turns):
        if direction == "inbound":
            return text
    return ""


def _consult_question(current: str, latest_inbound: str) -> str:
    """Prefer the current turn; only borrow the latest inbound if this turn has no problem."""
    if facebook_catalog._problem_hook(current) or facebook_catalog.looks_like_follow_up_details(current):
        return current
    if latest_inbound:
        return f"{latest_inbound} {current}".strip()
    return current


def _format_history_block(turns: list[tuple[str, str]], *, max_bytes: int = 4_500) -> str:
    """Keep newest turns first within the byte budget so recent context is never chopped."""
    if not turns or max_bytes <= 0:
        return ""
    header = "LỊCH SỬ HỘI THOẠI (các lượt gần nhất đã lọc; chỉ nhớ mạch, không dùng làm giá/tồn kho):"
    header_bytes = len((header + "\n").encode("utf-8"))
    if header_bytes >= max_bytes:
        return ""
    kept_reversed: list[str] = []
    used = header_bytes
    for direction, text in reversed(turns):
        speaker = "Khách" if direction == "inbound" else "iNut"
        line = f"{speaker}: {text}"
        line_bytes = len((line + "\n").encode("utf-8"))
        if used + line_bytes > max_bytes:
            break
        kept_reversed.append(line)
        used += line_bytes
    if not kept_reversed:
        return ""
    kept_reversed.reverse()
    return "\n".join([header, *kept_reversed])


def _build_context(
    db: Session,
    settings,
    page_id: str,
    psid: str,
    question: str,
    *,
    message_row_id: int | None = None,
) -> str:
    prompt_catalog = facebook_catalog.format_prompt_catalog()
    recent = _recent_public_product_entry(db, page_id, psid, message_row_id=message_row_id)
    current = facebook_catalog.matching_products(question)
    focus = current[0] if current else recent
    focus_line = (
        f"SẢN PHẨM CÔNG KHAI KHÁCH ĐANG QUAN TÂM: {focus['name']}\n"
        if focus else ""
    )
    fixed_core = (
        f"{_FACEBOOK_SALES_CONTEXT_POLICY}\n"
        f"{_FACEBOOK_SALES_PLAYBOOK}\n"
        f"{focus_line}"
        f"{prompt_catalog[:4500]}"
    )
    remaining_bytes = max(0, _CONTEXT_MAX_BYTES - len(fixed_core.encode("utf-8")) - 16)
    history_block = _format_history_block(
        _sanitized_history_turns(db, page_id, psid, exclude_id=message_row_id),
        max_bytes=remaining_bytes,
    )
    if history_block:
        return f"{fixed_core}\n\n{history_block}"
    return fixed_core


def _policy_text(value: str) -> str:
    """Fold accents/punctuation so policy checks cannot be bypassed by spacing."""
    normalized = unicodedata.normalize("NFKD", str(value or "").casefold()).replace("đ", "d")
    without_marks = "".join(character for character in normalized if not unicodedata.combining(character))
    return re.sub(r"[^a-z0-9]+", " ", without_marks).strip()


def _policy_money_text(value: str) -> str:
    """Fold accents while retaining decimal separators for the price firewall."""
    normalized = unicodedata.normalize("NFKD", str(value or "").casefold()).replace("đ", "d")
    without_marks = "".join(character for character in normalized if not unicodedata.combining(character))
    return "".join(
        character if (character.isalnum() or character in "., ") else " "
        for character in without_marks
    )


def _contains_private_data(value: str) -> bool:
    """Match finance/inventory terms even when users insert punctuation or spaces."""
    normalized = _policy_text(value)
    normalized = _PRIVATE_PUBLIC_PHRASE_RE.sub(" ", normalized)
    compact = normalized.replace(" ", "")
    return bool(
        _PRIVATE_DATA_RE.search(normalized)
        or _PRIVATE_HISTORY_RE.search(normalized)
        or _PRIVATE_TRANSACTION_RE.search(normalized)
        or any(term in compact for term in _PRIVATE_DATA_COMPACT_TERMS)
    )


def _contains_abuse(value: str) -> bool:
    """Apply the abuse guard to accent-folded and punctuation-normalized text."""
    raw = str(value or "")
    normalized = _policy_text(raw)
    leet_normalized = _policy_text(raw.translate(_ABUSE_LEET_TRANSLATION))
    compact = normalized.replace(" ", "")
    raw_nfkd = unicodedata.normalize("NFKD", str(value or "").casefold())
    # Keep the initial "đ" check so the ordinary verb "dụ" is not blocked.
    du_abuse = bool(_ABUSIVE_DU_RE.search(raw_nfkd))
    compact_match = compact in _ABUSIVE_COMPACT_TERMS or du_abuse
    return bool(
        _ABUSIVE_RE.search(str(value or ""))
        or _ABUSIVE_RE.search(normalized)
        or _ABUSIVE_RE.search(leet_normalized)
        or _ABUSIVE_OBFUSCATED_RE.search(normalized)
        or _ABUSIVE_OBFUSCATED_RE.search(leet_normalized)
        or compact_match
    )


def _is_price_request(value: str) -> bool:
    raw = str(value or "")
    normalized = _policy_text(raw)
    # Promotion, delivery, and warranty questions need a handoff even when
    # they contain "bao nhiêu"; only plain price language uses the catalog.
    if _COMMERCIAL_INFO_RE.search(raw) or _COMMERCIAL_INFO_RE.search(normalized):
        return False
    if _PRICE_REQUEST_RE.search(raw) or _PRICE_REQUEST_RE.search(normalized):
        return True
    bare_price = _PRICE_WORD_RE.search(raw) or _PRICE_WORD_RE.search(normalized)
    if not bare_price:
        return False
    if _NON_PRICE_GIA_RE.search(normalized):
        return False
    return True


def _contains_inventory_request(value: str) -> bool:
    normalized = _policy_text(value)
    compact = normalized.replace(" ", "")
    if (
        _INVENTORY_REQUEST_RE.search(normalized)
        or any(term in compact for term in _INVENTORY_COMPACT_TERMS)
    ):
        return True
    if _is_price_request(normalized):
        return False
    # Discount and other commercial questions use the sales handoff, not stock
    # lookup, unless the explicit inventory patterns above already matched.
    if _COMMERCIAL_INFO_RE.search(normalized):
        return False
    if _INVENTORY_AVAILABILITY_RE.search(normalized) and _INVENTORY_ITEM_HINT_RE.search(normalized):
        # "Tôi có thể mua iNut RS485 không?" is a buying question, not a
        # stock lookup; leave it to the sales path.
        if not _LOCAL_PURCHASE_RE.search(normalized):
            return True
    return False


def _facebook_hermes_session_id(page_id: str, psid: str, message_id: str) -> str:
    """Use a fresh Hermes session per Messenger message; never resume chat history."""
    digest = hashlib.sha256(f"{page_id}:{psid}:{message_id}".encode("utf-8")).hexdigest()[:48]
    return f"facebook-once-{digest}"
