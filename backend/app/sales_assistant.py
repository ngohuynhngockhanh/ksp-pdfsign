"""Shared public sales playbook for Training and the public assistant."""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from . import facebook_catalog

TECHNICAL_MODE = "technical"
SALES_MODE = "sales"

_ABUSE_TOKEN_RE = re.compile(r"(?i)(?<![a-z0-9])(?:địt|đéo|đụ|fuck)(?![a-z0-9])")
_ABUSE_DU_RE = re.compile(r"(?i)(?<![a-z0-9])đ[\W_]*u\u0323(?![a-z0-9])")
_ABUSE_COMPACT = frozenset({"dit", "ditme", "dume", "deo", "deome", "dm", "vcl", "vl", "fuck", "bolao"})
_ABUSE_COMPOSITE_PREFIXES = ("ditme", "dume", "deome", "bolao")
_PRIVATE_INPUT_RE = re.compile(
    r"(?i)\b(?:hoa\s+don|invoice|ihoadon|gia\s+(?:von|mua|nhap|goc|noi\s+bo)|ton\s+kho|"
    r"con\s+hang|so\s+luong\s+ton|crm|ban\s+ra|doanh\s+thu|cong\s+no|"
    r"ho\s+so\s+ban\s+hang|bien\s+ban\s+ban\s+giao|bbbg|hop\s+dong\s+ban|"
    r"thong\s+tin\s+(?:khach\s+hang|don\s+hang)|du\s+lieu\s+(?:khach\s+hang|don\s+hang)|"
    r"danh\s+sach\s+(?:khach\s+hang|don\s+hang|hoa\s+don)|"
    r"lich\s+su\s+(?:mua|ban)|don\s+hang\s+(?:cua|so|da\s+dat))\b"
)
_PRIVATE_OUTPUT_RE = re.compile(
    r"(?i)\b(?:hoa\s+don\s+(?:mua|ban|so|khach|noi\s+bo)|invoice\s+(?:mua|ban|number|id)|ihoadon|"
    r"gia\s+(?:von|mua|nhap|goc|noi\s+bo)|ton\s+kho|so\s+luong\s+ton|crm|doanh\s+thu|cong\s+no|"
    r"ho\s+so\s+ban\s+hang|bien\s+ban\s+ban\s+giao|bbbg|hop\s+dong\s+ban|"
    r"thong\s+tin\s+(?:khach\s+hang|don\s+hang)|du\s+lieu\s+(?:khach\s+hang|don\s+hang|mua\s+vao|ban\s+ra)|"
    r"danh\s+sach\s+(?:khach\s+hang|don\s+hang|hoa\s+don)|"
    r"lich\s+su\s+(?:mua|ban)|da\s+tao\s+don|"
    r"(?:con|ton)\s+\d+\s+(?:bo|cai|chiec|thiet\s+bi|module|san\s+pham))\b"
)
_INTERNAL_OPS_LEAK_RE = re.compile(
    r"(?i)(?:\bansible(?:-playbook)?\b|\bmake\s+(?:fuxa-update|inut-[a-z0-9_-]+)\b|"
    r"172\.16\.5\.180|/build/armbian-build|\binventory/(?:prod|hosts)\b)"
)
_DIY_P2P_LEAK_RE = re.compile(
    r"(?i)(?:\bfrpc\.(?:toml|ini)\b|\blocal_port\b|\bremote_port\b|\bsecret_?key\b|"
    r"\blaptop_client\b|"
    r"(?:cai(?:\s+dat)?|chay|tai|su\s+dung|dung|install|run)\s+(?:inut-)?frpc(?:\.exe)?\s+"
    r"(?:tren|len|vao|cho|on)\s+(?:laptop|may\s*tinh|pc\s+khach|pc\s+cua\s+ban|windows))"
)
_DIY_P2P_SK_RE = re.compile(
    r"(?:\bSK\s*[:=]|\b(?:mã|nhập|điền|dùng|copy|lấy|ma|nhap|dien|dung|lay)\s+SK\b)"
)
_DIY_P2P_CONTEXT_SK_RE = re.compile(
    r"(?i)(?:\b(?:frpc|p2p|stcp|sudp|visitor)\b.{0,80}\bsk\b|\bsk\b.{0,80}\b(?:frpc|p2p|stcp|sudp|visitor)\b)"
)
_HUMAN_HANDOFF_RE = re.compile(
    r"(?i)(?:(?:muon|can|xin|cho\s+(?:minh|toi|em))\s+(?:gap|noi\s+chuyen\s+voi|lien\s+he(?:\s+truc\s+tiep)?\s+voi)\s+"
    r"(?:tu\s*van\s*vien|nhan\s*vien|ky\s*su|nguoi\s*that|sale|kinh\s*doanh)|"
    r"\bgap\s+(?:tu\s*van\s*vien|nhan\s*vien|ky\s*su|nguoi\s*that)\b|"
    r"\b(?:cho|xin)\s+(?:so\s*(?:dien\s*thoai|dt|zalo|hotline)|sdt|hotline|zalo)\b|"
    r"\b(?:nhan\s*vien|ky\s*su|tu\s*van\s*vien)\s+goi\s+lai\b|"
    r"\bgoi\s+lai\s+(?:cho\s+(?:minh|toi|em)|tu\s*van)\b)"
)
_PRIVATE_HISTORY_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:da\s+(?:mua|ban)|mua\s+gi|ban\s+gi)\b"
    r".{0,100}\b(?:thang|nam|hom|ngay|khach|lich\s+su|hoa\s+don|don\s+hang|bao\s+nhieu)\b|"
    r"\b(?:khach|lich\s+su|hoa\s+don|don\s+hang)\b"
    r".{0,100}\b(?:da\s+(?:mua|ban)|mua\s+gi|ban\s+gi)\b"
    r")"
)
_PRIVATE_TRANSACTION_RE = re.compile(
    r"(?i)(?:\b(?:mua\s+vao|ban\s+ra)\b"
    r".{0,100}\b(?:thang|nam|hoa\s+don|gia|von|doanh\s+thu|lich\s+su|khach|bao\s+nhieu)\b|"
    r"\b(?:du\s+lieu|thong\s+tin|chi\s+tiet|danh\s+sach|bao\s+cao)\b"
    r".{0,100}\b(?:mua\s+vao|ban\s+ra)\b)"
)
_INVENTORY_REQUEST_RE = re.compile(
    r"(?i)\b(?:con\s+hang|con\s+san|co\s+san|ton\s+kho|stock|inventory|"
    r"availability|available|so\s+luong\s+con|so\s+luong\s+ton|quantity|"
    r"(?:co|con)\s+bao\s+nhieu\s+(?:hang|module|thiet\s*bi|san\s*pham|cai|bo|chiec|so\s+luong)|"
    r"bao\s+nhieu\s+(?:cai|bo|chiec|san\s*pham|thiet\s*bi)|"
    r"hang\s+ton|ton\s+hang|warehouse)\b"
)
_INVENTORY_AVAILABILITY_RE = re.compile(
    r"(?i)\b(?:con)\s+(?:[a-z0-9./_-]+\s+){0,6}(?:khong|nua)\b|"
    r"\bco\s+san\s+(?:[a-z0-9./_-]+\s+){0,6}(?:khong|nua)\b"
)
_INVENTORY_ITEM_HINT_RE = re.compile(
    r"(?i)\b(?:module|thiet\s*bi|san\s*pham|bo|cai|chiec|rs\s*485|"
    r"datalogger|inut\s*pc|gateway|billiard|bida)\b"
)
_TRIAL_RE = re.compile(r"(?i)(?:\bdemo\b|dùng\s*thử|dung\s*thu|thử\s*nghiệm|thu\s*nghiem|\btrial\b)")
_COMPARISON_RE = re.compile(
    r"(?i)(?:vì\s+sao\s+nên\s+chọn|vi\s+sao\s+nen\s+chon|"
    r"giải\s*pháp\s+khác|giai\s*phap\s+khac|đang\s+dùng|dang\s+dung|"
    r"so\s+sánh|so\s+sanh|thay\s+thế|thay\s+the)"
)
_LARGE_PROJECT_RE = re.compile(
    r"(?i)(?:dự\s*án\s+lớn|du\s*an\s*lon|khối\s*lượng\s+lớn|khoi\s*luong\s*lon|\bproject\b)"
)
_LIVESTREAM_RE = re.compile(r"(?i)\b(?:livestream|live\s*stream)\b")
_MONEY_RE = re.compile(
    r"(?i)\b(?:\d{1,3}(?:[.,]\d{3})+|\d{4,})(?:[.,]\d+)?\s*(?:đ|₫|d|dong|vnd|usd|eur|trieu|nghin|ngan)\b"
)
_PRICE_NUMBER_RE = re.compile(
    r"(?i)\b(?:gia|price|cost|bao\s*gia|don\s*gia|"
    r"chi\s*phi|tong\s*so\s*tien|"
    r"so\s*tien|thanh\s*tien|tong\s*cong)\b.{0,80}?"
    r"(?P<number>\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d{4,}(?:[.,]\d+)?)(?![\d.,])"
)
_PRICE_REQUEST_RE = re.compile(
    r"(?i)(?:\b(?:giá|price|cost|báo\s*giá|bao\s*gia|đơn\s*giá|don\s*gia)\b|"
    r"\bbao\s*nhiêu\b|\bbao\s*nhieu\b|\bchi\s*ph[ií]\b|\bchi\s*phi\b)"
)
_UNACCENTED_PRICE_RE = re.compile(r"(?i)\b(?:bao\s+nhieu|don\s+gia|bao\s+gia|chi\s+phi)\b")
_PRICE_WORD_RE = re.compile(r"(?i)(?<![a-z0-9])g[\W_]*i[\W_]*[aá](?![a-z0-9])")
_NON_PRICE_GIA_RE = re.compile(
    r"(?i)\b(?:gia\s+(?:dinh|dung|tri|han|nhap|suc|cong)|giam\s+gia)\b"
)
_LINK_RE = re.compile(r"(?i)\b(?:link|website|url|đường\s*dẫn|duong\s*dan)\b")
_CATALOG_RE = re.compile(r"(?i)\b(?:catalog|danh\s*mục|danh\s*muc|sản\s*phẩm\s*gì|san\s*pham\s*gi)\b")
_PURCHASE_RE = re.compile(r"(?i)(?:\b(?:mua|đặt\s*hàng|dat\s+hang|mua\s+hang)\b|\bmuốn\s+mua\b|\bmuon\s+mua\b)")
_CUSTOM_RE = re.compile(
    r"(?i)(?:\bcustom\b|tùy\s*chỉnh|tuy\s*chinh|đơn\s*lớn|don\s*lon|"
    r"chiết\s*khấu|chiet\s*khau|giảm\s*giá|giam\s*gia|ưu\s*đãi|uu\s*dai)"
)
_COMMERCIAL_INFO_RE = re.compile(
    r"(?i)(?:giao\s*hàng|giao\s+hang|vận\s*chuyển|van\s*chuyen|"
    r"bảo\s*hành|bao\s*hanh|chiết\s*khấu|chiet\s*khau|"
    r"khuyến\s*(?:mãi|mại)|khuyen\s*mai|giảm\s*giá|giam\s*gia|"
    r"ưu\s*đãi|uu\s*dai|\bsale\b|\bpromotion\b)"
)
_DEMO_RE = re.compile(r"(?i)\b(?:demo|thử\s*nghiệm|thu\s*nghiem|video)\b")
_GREETING_RE = re.compile(r"(?i)^(?:xin\s*chào|xin\s*chao|chào|chao|chào\s+shop|chao\s+shop|chào\s+bạn|chao\s+ban|hello|hi|alo|hey)[?.! ]*$")
_DEEP_TECHNICAL_RE = re.compile(
    r"(?i)(?:\bcách\b|\blàm\s+sao\b|\blàm\s+thế\s+nào\b|\bnhư\s+thế\s+nào\b|"
    r"\bcài\s+đặt\b|\bcấu\s+hình\b|\bconfig\b|\bhướng\s+dẫn\b|"
    r"\bquên\s+mật\s+khẩu\b|\bpassword\b|\blỗi\b|\bkhông\s+được\b|"
    r"\bchia\s+sẻ\b|\bthanh\s+ghi\b|\bregister\b|\bmqtt\b|\bfrpc\b|"
    r"\bfuxa\b|\bwincc\b|\bhmi\b|\bopc\b|\bmodbus\s+(?:poll|tcp|rtu)\b|"
    r"\bport\b|\bcổng\b|\bip\b|\bvpn\b|\bsim\s*4g\b|\bwifi\b|\bcamera\b|"
    r"\bsecohome\b|\bapp\b|\bcập\s+nhật\b|\bupdate\b|\bbackup\b|\bftp\b)"
)

SALES_PLAYBOOK = (
    "SALES ASSISTANT MODE\n"
    "NGUYÊN TẮC TƯ VẤN: Bạn là kỹ sư tư vấn giải pháp & bán hàng iNut (xưng mình, trả lời tự nhiên 2–5 câu hoặc bullet gọn). "
    "Bám sát đúng bài toán, thiết bị, giao thức, số lượng khách nêu và đọc kỹ LỊCH SỬ HỘI THOẠI TRƯỚC ĐÓ + TRANG KHÁCH ĐANG XEM; "
    "tuyệt đối không lặp câu giới thiệu chung và không hỏi lại điều khách đã nói. "
    "Mỗi lượt giải đáp đúng trọng tâm, đề xuất đúng dòng sản phẩm/SKU và lợi ích thực tế; "
    "khi báo giá/tư vấn iNut PC (Datalogger), luôn lấy bản V1.1 (INUT-SC-DL11 · 2GB/16GB · 6.525.000đ gồm VAT 10%) làm cấu hình tối thiểu tiêu chuẩn — KHÔNG tư vấn bản V1 (1GB RAM / INUT-SC-DL10) nữa — đồng thời nhấn trọn gói quà tặng 0đ đi kèm (bản quyền FUXA PRO 3,3 triệu + phần mềm Windows iNut PLC Bridge 0đ nạp nhiều PLC từ xa + dựng SCADA mẫu miễn phí theo bản vẽ) "
    "và chủ động đan xen 1–2 link trải nghiệm phù hợp (https://inut.vn/tour, https://inut.vn/lab, https://inut.vn/video). "
    "Nếu khách vừa để lại SĐT/Zalo trong tin nhắn (hoặc WEB_SESSION_HAS_PHONE: true), xác nhận đã nhận thông tin thân thiện, tóm tắt nhanh cấu hình/SKU đang chốt để kỹ sư liên hệ ngay và tuyệt đối không hỏi lại SĐT; "
    "nếu chưa có SĐT, kết bằng tối đa 1 câu khám phá hoặc chốt bước tiếp theo (gửi bản vẽ dựng SCADA mẫu miễn phí, nhận báo giá PDF, hoặc hẹn kỹ sư gọi lại). "
    "Chỉ báo giá theo CATALOG CÔNG KHAI bên dưới (giá đã gồm VAT 10%, bảo hành 12 tháng, không có mã giảm -20%; "
    "đơn 1–9 bộ theo giá niêm yết, chiết khấu dự án/đại lý SI áp dụng từ 10 bộ trở lên); "
    "sản phẩm/dự án ngoài bảng thì không đoán giá, mời khách để lại SĐT/Zalo hoặc liên hệ Hotline/Zalo 097 276 8491. "
    "Tuyệt đối không nhắc tên hệ thống/mô hình nội bộ hay công cụ triển khai nội bộ; "
    "không hướng dẫn cài client P2P tự cấu hình lên laptop/PC khách (iNut P2P chỉ chạy trên thiết bị phần cứng iNut); "
    "không truy cập hay tiết lộ hồ sơ bán hàng, hợp đồng, biên bản bàn giao (BBBG), hóa đơn, danh sách khách hàng, tồn kho hay giá vốn nội bộ; "
    "không xin mật khẩu, OTP hay thẻ.\n"
)

INTERNAL_OPS_SAFE_REPLY = (
    "Thiết bị iNut Smartcity khi xuất xưởng từ 12/2026 sẽ được tích hợp sẵn; "
    "nếu thiết bị chưa có, vui lòng liên hệ Công ty Cổ phần iNut (iNut JSC) qua "
    f"Hotline/Zalo {facebook_catalog.PUBLIC_HOTLINE_DISPLAY} ({facebook_catalog.PUBLIC_CONTACT_URL}) "
    "để được hỗ trợ cập nhật OTA và mua gói nâng cấp."
)

P2P_HARDWARE_ONLY_SAFE_REPLY = (
    "Trong hệ sinh thái iNut P2P, đường hầm kết nối từ xa chạy trực tiếp trên thiết bị phần cứng iNut "
    "do iNut quản lý (không cài client P2P tự cấu hình trên laptop/PC). "
    "Laptop/PC chỉ cần truy cập giao diện Web quản trị hoặc kết nối trong mạng LAN của thiết bị iNut đầu nhận. "
    "Bạn cho mình biết mô hình site và dòng PLC/SCADA cần nối, hoặc liên hệ kỹ sư iNut qua "
    f"Hotline/Zalo {facebook_catalog.PUBLIC_HOTLINE_DISPLAY} ({facebook_catalog.PUBLIC_CONTACT_URL}) để được tư vấn sơ đồ chuẩn nhé!"
)

def normalize_mode(value: object) -> str:
    """Accept only the two UI modes; unknown values stay on the safe default."""
    return SALES_MODE if str(value or "").strip().casefold() in {"sales", "marketing", "ban_hang"} else TECHNICAL_MODE


def _fold(value: object) -> str:
    normalized = unicodedata.normalize("NFKD", str(value or "").casefold()).replace("đ", "d")
    without_marks = "".join(character for character in normalized if not unicodedata.combining(character))
    return re.sub(r"[^a-z0-9]+", " ", without_marks).strip()


def contains_abuse(value: object) -> bool:
    """Catch common profanity and spacing/punctuation obfuscation safely."""
    raw = str(value or "")
    if _ABUSE_TOKEN_RE.search(raw):
        return True
    folded = _fold(raw)
    tokens = folded.split()
    compact = "".join(tokens)
    if any(token in {"dit", "deo", "dm", "vcl", "vl", "fuck", "bolao"} for token in tokens):
        return True
    leet_folded = _fold(raw.casefold().translate(str.maketrans({"!": "i", "1": "i", "|": "i", "3": "e", "0": "o"})))
    leet_compact = "".join(leet_folded.split())
    if compact in _ABUSE_COMPACT or any(compact.startswith(prefix) for prefix in _ABUSE_COMPOSITE_PREFIXES):
        return True
    if leet_compact in _ABUSE_COMPACT or any(leet_compact.startswith(prefix) for prefix in _ABUSE_COMPOSITE_PREFIXES):
        return True
    raw_nfkd = unicodedata.normalize("NFKD", raw.casefold())
    return compact == "du" and bool(_ABUSE_DU_RE.search(raw_nfkd))


def _is_price_request(value: str) -> bool:
    """Require explicit price wording; plain ``gia`` in ``gia đình`` is not price."""
    raw = str(value or "")
    folded = _fold(raw)
    if _PRICE_REQUEST_RE.search(raw) or _PRICE_REQUEST_RE.search(folded):
        return True
    if _UNACCENTED_PRICE_RE.search(raw) or _UNACCENTED_PRICE_RE.search(folded):
        return True
    if _NON_PRICE_GIA_RE.search(folded):
        return False
    return bool(_PRICE_WORD_RE.search(raw) or _PRICE_WORD_RE.search(folded))


def _comparison_reply(entry: dict[str, Any] | None = None) -> str:
    if entry and str(entry.get("key") or "") == "rs485":
        focus = "iNut RS485 giúp kết nối và gom dữ liệu thiết bị Modbus/RS485 về hệ thống"
    elif entry and str(entry.get("key") or "") == "datalogger":
        focus = "iNut Datalogger / iNut PC giúp thu thập, lưu trữ và xử lý dữ liệu tại edge"
    elif entry and str(entry.get("key") or "") == "billiard":
        focus = "iNut BilliardLive hỗ trợ CLB bida quản lý nội dung và livestream theo quy mô"
    else:
        focus = "iNut có các hướng RS485/Modbus để gom dữ liệu, Datalogger/Edge để xử lý tại hiện trường và BilliardLive cho CLB bida"
    return (
        f"Chọn bên nào thì mình so theo bài toán hơn là nói chung. {focus}; "
        "mình hay nhìn giao thức, số điểm đo, cách xem dữ liệu và quy mô. "
        "Bạn đang dùng giải pháp nào và muốn cải thiện phần nào?"
    )


def _livestream_discovery() -> str:
    return "Livestream có thể là bài toán cho CLB bida hoặc nhà máy; bạn đang nói tới CLB bida hay nhà máy để mình gợi ý đúng hướng?"


def consultant_route_reply(question: str, entries: list[dict[str, Any]] | None = None) -> str:
    """Handle only deterministic specialist routes safe for the public Facebook path."""
    value = str(question or "").strip()
    if not value:
        return ""
    catalog = entries if entries is not None else _catalog()
    matches = facebook_catalog.matching_products(value, catalog)
    if _LARGE_PROJECT_RE.search(value):
        return facebook_catalog.format_custom_order_handoff(matches[0] if matches else None)
    if _TRIAL_RE.search(value) or _DEMO_RE.search(value):
        return facebook_catalog.format_demo_discovery(matches[0] if matches else None)
    if _COMPARISON_RE.search(value):
        return _comparison_reply(matches[0] if matches else None)
    if _LIVESTREAM_RE.search(value):
        return _livestream_discovery()
    return ""


def abuse_refusal() -> str:
    return (
        "Mình luôn giữ cuộc trò chuyện lịch sự để hỗ trợ bạn tốt hơn. "
        "Mình vẫn có thể tư vấn sản phẩm iNut, cấu hình và bước tiếp theo nếu bạn trao đổi bình tĩnh nhé."
    )


def private_refusal(question: str = "") -> str:
    raw = str(question or "").strip()
    folded = _fold(raw)
    matches = facebook_catalog.matching_products(raw) if raw else []
    suggested = facebook_catalog.suggested_products(raw) if (raw and not matches) else []
    target = (matches or suggested or [None])[0]
    product_name = str(target.get("name") or "") if isinstance(target, dict) else ""
    product_url = str(target.get("url") or "") if isinstance(target, dict) else ""

    if _contains_inventory_request(folded):
        if product_name and product_url:
            return (
                f"Dạ với {product_name}, bên mình sẽ kiểm tra theo số lượng và cấu hình thực tế bạn cần rồi báo lại ngay ạ "
                f"(tham khảo thêm tại {product_url}). "
                "Bạn dự kiến dùng khoảng bao nhiêu bộ và triển khai cho bài toán nào để mình nhờ kỹ thuật kiểm tra chuẩn cho bạn nhé?"
            )
        return (
            "Dạ về số lượng thiết bị sẵn có, bên mình sẽ kiểm tra theo cấu hình thực tế bạn cần rồi báo lại ngay ạ. "
            "Bạn đang quan tâm dòng iNut RS485, iNut Datalogger hay BilliardLive và dự kiến khoảng bao nhiêu bộ nhỉ?"
        )
    if product_name and product_url:
        return (
            f"Dạ trên kênh chat này mình chuyên tư vấn giải pháp kỹ thuật và mức giá niêm yết trên website của {product_name} ({product_url}). "
            "Các thông tin chi tiết theo từng đơn hàng cụ thể bên bộ phận phụ trách sẽ hỗ trợ trực tiếp cho bạn. "
            "Bạn đang cần triển khai cho bao nhiêu thiết bị/điểm đo để mình gợi ý phương án sát nhất nhé?"
        )
    return (
        "Dạ trên kênh chat này mình chuyên hỗ trợ tư vấn giải pháp kỹ thuật, chọn cấu hình thiết bị và gửi mức giá niêm yết trên website iNut ạ. "
        "Các thông tin chi tiết theo từng đơn hàng hoặc hồ sơ cụ thể sẽ do bộ phận phụ trách trao đổi trực tiếp. "
        "Bạn đang cần giải quyết bài toán kết nối hay giám sát thiết bị nào để mình tư vấn hướng phù hợp nhé?"
    )

def refusal_result(*, session_id: str = "") -> dict[str, Any]:
    return {
        "sessionId": session_id,
        "answer": {
            "answer": abuse_refusal(),
            "sourceBasis": "guardrail",
            "warnings": ["Tin nhắn có ngôn từ không phù hợp; đã xử lý tại lớp bảo vệ."],
            "followUps": ["Bạn đang cần tư vấn nhóm sản phẩm nào của iNut?"],
            "documentationEvidence": [],
            "videoEvidence": [],
        },
    }


def private_refusal_result(*, session_id: str = "", question: str = "") -> dict[str, Any]:
    return {
        "sessionId": session_id,
        "answer": {
            "answer": private_refusal(question),
            "sourceBasis": "guardrail",
            "warnings": ["Tin nhắn yêu cầu dữ liệu riêng tư hoặc nội bộ; đã xử lý tại lớp bảo vệ."],
            "followUps": ["Bạn đang cần tư vấn sản phẩm hoặc bài toán triển khai nào?"],
            "documentationEvidence": [],
            "videoEvidence": [],
        },
    }


def contains_private_request(value: object) -> bool:
    """Detect private-data requests without blocking ordinary purchase language."""
    folded = _fold(value)
    return bool(
        _PRIVATE_INPUT_RE.search(folded)
        or _PRIVATE_HISTORY_RE.search(folded)
        or _PRIVATE_TRANSACTION_RE.search(folded)
        or _contains_inventory_request(folded)
    )


def contains_private_output_leak(value: object) -> bool:
    """Detect private internal data leaks in outbound AI replies without false positives."""
    folded = _fold(value)
    return bool(
        _PRIVATE_OUTPUT_RE.search(folded)
        or _PRIVATE_HISTORY_RE.search(folded)
        or _PRIVATE_TRANSACTION_RE.search(folded)
    )


def contains_internal_ops_leak(value: object) -> bool:
    """Block internal deployment/operations tooling from reaching customers."""
    return bool(_INTERNAL_OPS_LEAK_RE.search(str(value or "")))


def contains_diy_p2p_leak(value: object) -> bool:
    """Block laptop/PC frpc client or DIY P2P configuration recipes."""
    raw = str(value or "")
    folded = _fold(raw)
    return bool(
        _DIY_P2P_LEAK_RE.search(raw)
        or _DIY_P2P_LEAK_RE.search(folded)
        or _DIY_P2P_SK_RE.search(raw)
        or _DIY_P2P_CONTEXT_SK_RE.search(folded)
    )


def is_human_handoff_request(value: object) -> bool:
    """Detect explicit customer requests to speak with a human consultant / get hotline."""
    folded = _fold(value)
    return bool(_HUMAN_HANDOFF_RE.search(folded))


def _contains_inventory_request(value: str) -> bool:
    """Block stock lookups while allowing public price and purchase questions."""
    normalized = _fold(value)
    if _INVENTORY_REQUEST_RE.search(normalized):
        return True
    if _is_price_request(normalized) or _COMMERCIAL_INFO_RE.search(normalized):
        return False
    if (
        _INVENTORY_AVAILABILITY_RE.search(normalized)
        and _INVENTORY_ITEM_HINT_RE.search(normalized)
        and not _PURCHASE_RE.search(normalized)
    ):
        return True
    return False


def _catalog() -> list[dict[str, Any]]:
    return [
        entry for entry in facebook_catalog.fetch_public_catalog()
        if isinstance(entry, dict) and str(entry.get("source", "")) == "public-web"
    ]


def local_reply(
    question: str,
    entries: list[dict[str, Any]] | None = None,
    *,
    has_session_phone: bool = False,
    website_path: str = "",
) -> str:
    """Handle only deterministic fast-path sales turns; route real consultation to AI."""
    value = str(question or "").strip()
    if not value:
        return ""
    if contains_abuse(value):
        return abuse_refusal()
    if contains_private_request(value):
        return private_refusal(value)
    catalog = entries if entries is not None else _catalog()
    if _GREETING_RE.fullmatch(value):
        return (
            "Chào bạn, mình là tư vấn viên iNut đây. Bạn đang cần giải pháp cho nhà máy/trạm đo PLC-SCADA, "
            "đọc thiết bị RS485/Modbus, CLB bida hay giải pháp cửa cuốn/giám sát riêng?"
        )
    matches = facebook_catalog.matching_products(value, catalog)
    page_entry = facebook_catalog.entry_for_website_path(website_path, catalog)
    target = matches[0] if matches else page_entry
    if is_human_handoff_request(value):
        return facebook_catalog.format_human_handoff(target, has_session_phone=has_session_phone)
    word_count = len(value.split())
    is_plain_price = (
        _is_price_request(value)
        and not _COMMERCIAL_INFO_RE.search(value)
        and not _LARGE_PROJECT_RE.search(value)
        and not _CUSTOM_RE.search(value)
        and not _DEEP_TECHNICAL_RE.search(value)
        and not facebook_catalog.has_concrete_problem(value)
    )
    if (
        is_plain_price
        and not matches
        and word_count <= 14
        and facebook_catalog.is_pure_plc_bridge_price_or_info(value)
    ):
        return facebook_catalog.format_plc_bridge_reply()
    if is_plain_price and word_count <= 10:
        if facebook_catalog.has_unknown_price_terms(value):
            return facebook_catalog.format_unknown_product_price(value)
        price_targets = matches or ([page_entry] if page_entry else [])
        if not price_targets:
            if facebook_catalog.product_hint_for_website_path(website_path):
                return ""
            return facebook_catalog.format_price_discovery(catalog)
        return facebook_catalog.format_matches(price_targets)
    if _CATALOG_RE.search(value) and not _DEEP_TECHNICAL_RE.search(value) and len(value.split()) <= 12:
        return facebook_catalog.format_sales_catalog(catalog)
    if (matches or page_entry) and _LINK_RE.search(value) and not _DEEP_TECHNICAL_RE.search(value) and len(value.split()) <= 12:
        return facebook_catalog.format_product_link(target)
    return ""


def fallback_consult_reply(
    question: str,
    entries: list[dict[str, Any]] | None = None,
    *,
    has_session_phone: bool = False,
    website_path: str = "",
) -> str:
    """Rich deterministic sales consultation used only when upstream AI is unavailable."""
    fast = local_reply(
        question, entries, has_session_phone=has_session_phone, website_path=website_path,
    )
    if fast:
        return fast
    value = str(question or "").strip()
    if not value:
        return ""
    catalog = entries if entries is not None else _catalog()
    matches = facebook_catalog.matching_products(value, catalog)
    page_entry = facebook_catalog.entry_for_website_path(website_path, catalog)
    target = matches[0] if matches else page_entry
    if _LARGE_PROJECT_RE.search(value) or (
        _CUSTOM_RE.search(value) and not _COMMERCIAL_INFO_RE.search(value)
    ):
        return facebook_catalog.format_custom_order_handoff(target)
    if _TRIAL_RE.search(value) or _DEMO_RE.search(value):
        return facebook_catalog.format_demo_discovery(target)
    if _COMMERCIAL_INFO_RE.search(value):
        return facebook_catalog.format_commercial_handoff(target)
    if _COMPARISON_RE.search(value):
        return _comparison_reply(target)
    if matches and _PURCHASE_RE.search(value):
        return facebook_catalog.format_purchase_consultation(matches[0], question=value)
    if matches:
        return facebook_catalog.format_product_consultation(matches[0], question=value)
    if _LIVESTREAM_RE.search(value):
        return _livestream_discovery()
    suggested = facebook_catalog.suggested_products(value, catalog)
    if suggested:
        return facebook_catalog.format_product_consultation(suggested[0], question=value)
    if page_entry:
        return facebook_catalog.format_product_consultation(page_entry, question=value)
    if _PURCHASE_RE.search(value) or re.search(r"(?i)\b(?:tư\s*vấn|tu\s*van|giải\s*pháp|giai\s*phap)\b", value):
        return (
            "Mình tư vấn được luôn. iNut hiện có nhóm RS485/Modbus, Datalogger/iNut PC, BilliardLive/Camera Live "
            f"và giải pháp Smart City/Cửa cuốn (Hotline/Zalo kỹ sư: {facebook_catalog.PUBLIC_HOTLINE_DISPLAY}). "
            "Bạn đang giải quyết bài toán nào?"
        )
    return ""


def context(
    question: str,
    entries: list[dict[str, Any]] | None = None,
    *,
    channel: str = "Website inut.vn",
    website_path: str = "",
    locale: str = "vi",
    has_session_phone: bool = False,
    history_block: str = "",
) -> str:
    catalog = entries if entries is not None else _catalog()
    current = facebook_catalog.matching_products(question, catalog)
    page_hint = facebook_catalog.product_hint_for_website_path(website_path)
    meta_lines = [f"KÊNH: {channel}"]
    if has_session_phone:
        meta_lines.append("WEB_SESSION_HAS_PHONE: true")
    if website_path:
        page_desc = f"{website_path} ({page_hint})" if page_hint else website_path
        meta_lines.append(f"TRANG KHÁCH ĐANG XEM: {page_desc}")
    if locale and locale.casefold() != "vi":
        meta_lines.append(f"LOCALE: {locale.casefold()}")
    if current:
        meta_lines.append(f"SẢN PHẨM KHÁCH ĐANG QUAN TÂM: {current[0]['name']}")
    elif page_hint:
        meta_lines.append(f"SẢN PHẨM KHÁCH ĐANG QUAN TÂM: {page_hint}")
    parts = [
        SALES_PLAYBOOK.strip(),
        "\n".join(meta_lines),
        facebook_catalog.format_prompt_catalog(catalog)[:4500],
    ]
    if history_block.strip():
        parts.append(history_block.strip())
    return "\n\n".join(parts)


_PUBLIC_DOCUMENTED_PRICE_DIGITS = frozenset({
    "2350000", "3295000", "3300000",
    "6525000", "7290909", "8020000", "9135000",
})
_NON_PRICE_TECHNICAL_NUMBERS_RE = re.compile(
    r"(?i)(?:"
    r"\b097[\s.-]*276[\s.-]*8491\b|\b0972768491\b|"
    r"(?<!\d)(?:\+84[\s.-]*|0)[35789](?:[\s.-]*\d){8}(?!\d)(?!\s*(?:đ|₫|vnd|dong)\b)|"
    r"\bs7[-\s]?(?:200|300|400|1200|1500)\b|"
    r"\bpm\d{3,4}[a-z]?\b|\brs[-\s]?485\b|\brk\d{3}(?:-\d+)?\b|"
    r"\biec\s*(?:60870(?:[-.\s]5[-.\s]104)?|61850|104)\b|"
    r"\bqcvn\s*\d+:\d{4}(?:/[a-z]+)?\b|"
    r"\bpgc[-\s]?ict[-\s]?t\d+[-\s]?\d+\b|"
    r"\b\d{6,10}/q[dđ][-\s]?pgl\b|"
    r"\b(?:a7680c(?:[-\s]?lanv)?|ea6521qf)\b|"
    r"\b(?:dl10|dl11|dl20|r4wf4g|r4wf|vista[-\s]?20p)\b|"
    r"\b\d{1,2}/\d{1,2}/20[2-3]\d\b|\b\d{1,2}/20[2-3]\d\b|\b(?:nam|tu)\s+20[2-3]\d\b|"
    r"\b\d{4,}\s*(?:thanh\s+ghi|diem|cong|port|m|km|hz|khz|mhz|ghz|mbps|gb|mb|kb|v|vdc|vac|w|kw|ma|a|rpm|baud|fps)\b"
    r")"
)
_BENIGN_COST_PHRASE_RE = re.compile(
    r"(?i)\b(?:toi\s+uu|tiet\s+kiem|giam|phu\s+hop|hop\s+ly)\s+chi\s+phi\b|\bgia\s+tri\b"
)


def _strip_non_price_numbers(value: str) -> str:
    """Neutralize industrial model numbers, ports, years, and public hotline before price scans."""
    return _NON_PRICE_TECHNICAL_NUMBERS_RE.sub(" ", str(value or ""))


def _allowed_price_digits(entries: list[dict[str, Any]]) -> set[str]:
    allowed: set[str] = set(_PUBLIC_DOCUMENTED_PRICE_DIGITS)
    for entry in entries:
        for match in _MONEY_RE.findall(str(entry.get("price_text") or "")):
            allowed.add(re.sub(r"\D", "", match))
        for sku in entry.get("skus") or ():
            for match in _MONEY_RE.findall(str(sku.get("retail_price") or "")):
                allowed.add(re.sub(r"\D", "", match))
    return allowed


def _expanded_cited_price_digits(
    found_digits: list[str], base_allowed: set[str],
) -> set[str]:
    """Allow arithmetic totals/diffs derived strictly from verified public SKU prices cited in the same reply."""
    cited_public = [int(d) for d in found_digits if d in base_allowed and d.isdigit()]
    if not cited_public:
        return base_allowed
    derived: set[str] = set(base_allowed)
    multiples: set[int] = set(cited_public)
    for unit_price in cited_public:
        for qty in range(2, 21):
            total = unit_price * qty
            multiples.add(total)
            derived.add(str(total))
    values = sorted(multiples)
    for idx, left in enumerate(values):
        for right in values[idx + 1:]:
            diff = abs(right - left)
            if diff > 0:
                derived.add(str(diff))
    return derived


def _has_unapproved_price(value: str, entries: list[dict[str, Any]]) -> bool:
    base_allowed = _allowed_price_digits(entries)
    cleaned = _strip_non_price_numbers(value)
    money_digits = [re.sub(r"\D", "", match) for match in _MONEY_RE.findall(cleaned)]
    folded_money = unicodedata.normalize("NFKD", cleaned.casefold()).replace("đ", "d")
    folded_money = "".join(ch for ch in folded_money if not unicodedata.combining(ch))
    without_benign = _BENIGN_COST_PHRASE_RE.sub(" ", folded_money)
    price_num_digits = [
        re.sub(r"\D", "", match.group("number"))
        for match in _PRICE_NUMBER_RE.finditer(without_benign)
    ]
    all_digits = [d for d in (*money_digits, *price_num_digits) if d]
    if not all_digits:
        return False
    allowed = _expanded_cited_price_digits(all_digits, base_allowed)
    return any(d not in allowed for d in all_digits)


def sanitize_result(result: object, *, mode: str, entries: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Replace abusive/private/policy-violating sales output before it reaches a user."""
    data = dict(result) if isinstance(result, dict) else {}
    raw_answer = data.get("answer")
    if not isinstance(raw_answer, dict):
        return data
    answer = dict(raw_answer)
    text = str(answer.get("answer") or "").strip()[:2000]
    catalog = entries if entries is not None else _catalog()
    abusive = contains_abuse(text)
    internal_ops = mode == SALES_MODE and contains_internal_ops_leak(text)
    diy_p2p = mode == SALES_MODE and contains_diy_p2p_leak(text)
    private = mode == SALES_MODE and contains_private_output_leak(text)
    unapproved_price = mode == SALES_MODE and _has_unapproved_price(text, catalog)
    blocked = abusive or internal_ops or diy_p2p or private or unapproved_price
    if not blocked:
        answer["answer"] = text
        data["answer"] = answer
        return data
    replacement = refusal_result()["answer"]
    if not abusive and mode == SALES_MODE:
        if internal_ops:
            replacement["answer"] = INTERNAL_OPS_SAFE_REPLY
            replacement["warnings"] = ["Đã chặn nội dung công cụ vận hành nội bộ."]
        elif diy_p2p:
            replacement["answer"] = P2P_HARDWARE_ONLY_SAFE_REPLY
            replacement["warnings"] = ["Đã điều chỉnh theo chính sách iNut P2P chỉ chạy trên thiết bị phần cứng iNut."]
        elif private or unapproved_price:
            replacement["answer"] = private_refusal()
            replacement["warnings"] = ["Đã chặn dữ liệu nội bộ hoặc giá chưa được phép."]
    data["answer"] = replacement
    return data


def sales_fallback(
    question: str,
    entries: list[dict[str, Any]] | None = None,
    *,
    has_session_phone: bool = False,
    website_path: str = "",
) -> dict[str, Any]:
    reply = fallback_consult_reply(
        question, entries, has_session_phone=has_session_phone, website_path=website_path,
    )
    if not reply:
        reply = (
            "Mình chưa lấy được thông tin tư vấn chi tiết ngay lúc này, nhưng vẫn có thể giúp bạn chọn đúng hướng "
            f"(hoặc bạn gọi/nhắn Zalo trực tiếp kỹ sư iNut: {facebook_catalog.PUBLIC_HOTLINE_DISPLAY}). "
            "Bạn đang quan tâm RS485/Modbus, Datalogger/iNut PC, BilliardLive hay giải pháp cửa cuốn/giám sát riêng?"
        )
    return {
        "answer": reply,
        "sourceBasis": "insufficient",
        "documentationEvidence": [],
        "videoEvidence": [],
        "generalGuidance": f"Cần trao đổi nhanh hoặc báo giá chính thức, bạn liên hệ Hotline/Zalo {facebook_catalog.PUBLIC_HOTLINE_DISPLAY} ({facebook_catalog.PUBLIC_CONTACT_URL}).",
        "warnings": ["Đang dùng hướng tư vấn nhanh do kết nối trợ lý AI tạm gián đoạn."],
        "followUps": [],
    }
