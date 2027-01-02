"""Allowlisted public iNut catalog used by the Facebook Hermes boundary.

This module deliberately has no database imports.  Messenger may read only
the three public website pages below; it never falls back to CRM, inventory,
sales invoices, purchase invoices, or internal prices.
"""
from __future__ import annotations

from html import unescape
import re
import threading
import time
import unicodedata
from typing import Any

import httpx


PUBLIC_HOTLINE_DISPLAY = "097 276 8491"
PUBLIC_CONTACT_URL = "https://inut.vn/contact"
PUBLIC_SMARTCITY_URL = "https://inut.vn/smartcity"
PUBLIC_CUACUON_URL = "https://inut.vn/solutions/p/cua-cuon"
PUBLIC_CAMERALIVE_URL = "https://inut.vn/solutions/camera-live"
PUBLIC_QCVN_DATALOGGER_URL = "https://inut.vn/solutions/qcvn-industrial-datalogger"
PUBLIC_VIDEO_URL = "https://inut.vn/video"
PUBLIC_LAB_URL = "https://inut.vn/lab"
PUBLIC_TOUR_URL = "https://inut.vn/tour"

PUBLIC_PRODUCT_SPECS: tuple[dict[str, Any], ...] = (
    {
        "key": "rs485",
        "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("inut rs485", "rs485 gateway", "gateway modbus", "rs485", "rs 485", "r4wf", "r4wf4g"),
        "skus": (
            {
                "code": "INUT-SC-R4WF",
                "label": "WiFi (tủ điện trong xưởng có WiFi ổn định)",
                "retail_price": "2.350.000đ",
            },
            {
                "code": "INUT-SC-R4WF4G",
                "label": "WiFi + 4G Failover (trạm ngoài trời/điểm xa luôn online)",
                "retail_price": "3.295.000đ",
            },
        ),
    },
    {
        "key": "datalogger",
        "name": "iNut Datalogger / iNut PC",
        "url": "https://inut.vn/solutions/p/datalogger-cong-nghiep",
        "aliases": (
            "inut datalogger", "data logger", "datalogger", "datalogger cong nghiep",
            "inut pc", "edge server", "dl10", "dl11", "dl20",
        ),
        "min_consult_price": "6.525.000đ",
        "skus": (
            {
                "code": "INUT-SC-DL11",
                "label": "V1.1 · 2GB/16GB (cấu hình tối thiểu tiêu chuẩn iNut PC, phổ biến nhất — 1–50 PLC + FUXA)",
                "retail_price": "6.525.000đ",
            },
            {
                "code": "INUT-SC-DL20",
                "label": "V2 · 4GB/32GB (nhà máy lớn, thủy điện, 100+ PLC, IEC 104/61850)",
                "retail_price": "9.135.000đ",
            },
        ),
    },
    {
        "key": "billiard",
        "name": "iNut BilliardLive",
        "url": "https://inut.vn/solutions/billiard-live",
        "aliases": (
            "inut billiardlive", "billiardlive", "billiard live", "billiard", "bida",
            "check var",
        ),
        "skus": (),
    },
)
_PUBLIC_PRODUCT_URLS = frozenset(spec["url"] for spec in PUBLIC_PRODUCT_SPECS)

_WEBSITE_PATH_HINTS: tuple[tuple[str, str], ...] = (
    ("rs485-gateway", "iNut RS485 Gateway (https://inut.vn/solutions/p/rs485-gateway)"),
    ("datalogger-cong-nghiep", "iNut Datalogger / iNut PC (https://inut.vn/solutions/p/datalogger-cong-nghiep)"),
    ("qcvn-industrial-datalogger", f"VNMAP ONE AI — Data Logger 4G/Wi-Fi Hợp Quy QCVN ({PUBLIC_QCVN_DATALOGGER_URL})"),
    ("web-scada", "Giải pháp Web SCADA FUXA PRO không giới hạn Tag (https://inut.vn/solutions/web-scada)"),
    ("opc-server", "Phần mềm iNut OPC Server (OPC DA / OPC UA) (https://inut.vn/solutions/opc-server)"),
    ("remote-plc-programming", "Giải pháp nạp code PLC từ xa qua iNut PLC Bridge (https://inut.vn/solutions/remote-plc-programming)"),
    ("billiard-live", "iNut BilliardLive (https://inut.vn/solutions/billiard-live)"),
    ("camera-live", f"iNut Camera Live ({PUBLIC_CAMERALIVE_URL})"),
    ("smartcity", f"iNut Smart City ({PUBLIC_SMARTCITY_URL})"),
    ("cua-cuon", f"iNut Door — Cửa cuốn thông minh ({PUBLIC_CUACUON_URL})"),
    ("resources/videos", f"Chuỗi video thực hành iNut PC ({PUBLIC_VIDEO_URL})"),
    ("/video", f"Chuỗi video thực hành iNut PC ({PUBLIC_VIDEO_URL})"),
    ("/lab", f"Phòng Lab & Catalogue thiết bị 3D iNut ({PUBLIC_LAB_URL})"),
    ("/tour", f"Tham quan Nhà máy 3D cùng iNut PC ({PUBLIC_TOUR_URL})"),
    ("/resources", "Kho tài liệu & Video hướng dẫn kỹ thuật iNut (https://inut.vn/resources)"),
    ("/help", "Tài liệu hướng dẫn kỹ thuật iNut PC (https://inut.vn/help)"),
    ("case-studies", "Bằng chứng triển khai thực tế iNut (https://inut.vn/case-studies)"),
)

# Sales copy is intentionally static and product-level. Prices still come only
# from the live allowlisted pages below.
_SALES_GUIDE: dict[str, dict[str, str]] = {
    "rs485": {
        "benefit": "kết nối và gom dữ liệu thiết bị Modbus/RS485 về hệ thống",
        "fit": "PLC, đồng hồ, cảm biến hoặc thiết bị công nghiệp có RS485",
        "question": "Bạn đang kết nối thiết bị nào và cần khoảng bao nhiêu điểm đo?",
    },
    "datalogger": {
        "benefit": "thu thập, lưu trữ và xử lý dữ liệu tại hiện trường/edge",
        "fit": "nhà máy, trạm đo hoặc dự án cần gateway và dashboard tập trung",
        "question": "Bạn cần thu thập dữ liệu từ giao thức nào và muốn xem ở đâu?",
    },
    "billiard": {
        "benefit": "hỗ trợ CLB bida quản lý nội dung và livestream theo quy mô",
        "fit": "CLB bida cần QR, clip bàn hoặc luồng livestream cho khách",
        "question": "CLB của bạn có khoảng bao nhiêu bàn và đang muốn ưu tiên tính năng nào?",
    },
}

# Strong problem signals used for consultation routing only. These hints must
# never be used to infer a price for a product the customer did not name.
_SOLUTION_HINTS: dict[str, tuple[str, ...]] = {
    "rs485": (
        "rs485", "modbus rtu", "gateway", "cảm biến", "cam bien", "đồng hồ",
        "dong ho", "slave",
    ),
    "datalogger": (
        "plc", "siemens", "omron", "mitsubishi", "scada", "fuxa", "dashboard",
        "edge", "modbus tcp", "điểm đo", "diem do", "trạm đo", "tram do",
        "thu thập dữ liệu", "thu thap du lieu",
    ),
    "billiard": (
        "billiard", "bida", "qr code", "clip bàn",
        "clip ban", "clb bida",
    ),
}

_PRICE_RE = re.compile(
    r"giá\s+(?:niêm\s+yết\s+)?từ\s+([0-9]{1,3}(?:\.[0-9]{3})+)\s*(?:đ|₫|vnd)",
    re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_RE = re.compile(r"<(?:script|style)\b.*?</(?:script|style)>", re.IGNORECASE | re.DOTALL)
_FOLD_RE = re.compile(r"[^a-z0-9]+")
_PRICE_QUERY_STOPWORDS = frozenset({
    "a", "ad", "anh", "bao", "ban", "bao gia", "ben", "bi", "bo", "cai", "can",
    "chi", "chinh", "cho", "co", "con", "cost", "cua", "dang", "do", "duoc", "em",
    "gi", "gia", "giup", "goi", "hang", "hoi", "khong", "la", "loai", "minh",
    "mon", "mua", "nao", "nay", "nghiep", "nha", "nhe", "nhi", "nhieu", "nhom",
    "niem", "o", "oi", "pham", "price", "san", "sao", "shop", "tham", "the", "theo",
    "thiet", "tien", "toi", "tu", "ty", "va", "vay", "voi", "vua", "web",
    "website", "xem", "xin", "yet", "cong",
})
_CACHE_LOCK = threading.Lock()
_CACHE: tuple[dict[str, Any], ...] = ()
_CACHE_EXPIRES_AT = 0.0
_CACHE_TTL_SECONDS = 300.0


def _fold(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", str(value or "").casefold()).replace("đ", "d")
    without_marks = "".join(char for char in normalized if not unicodedata.combining(char))
    return _FOLD_RE.sub(" ", without_marks).strip()


def _visible_text(document: str) -> str:
    without_scripts = _SCRIPT_RE.sub(" ", document)
    without_comments = re.sub(r"<!--.*?-->", " ", without_scripts, flags=re.DOTALL)
    return " ".join(unescape(_TAG_RE.sub(" ", without_comments)).split())


def _parse_price(document: str) -> str:
    match = _PRICE_RE.search(_visible_text(document))
    return f"{match.group(1)}đ" if match else "Liên hệ báo giá theo quy mô"


def _unavailable_entry(spec: dict[str, Any]) -> dict[str, Any]:
    return {
        "key": spec["key"],
        "name": spec["name"],
        "url": spec["url"],
        "aliases": tuple(spec["aliases"]),
        "price_text": "Chưa đọc được giá công khai",
        "skus": (),
        "source": "public-web",
    }


def _is_public_entry(entry: dict[str, Any]) -> bool:
    return (
        str(entry.get("url", "")) in _PUBLIC_PRODUCT_URLS
        and str(entry.get("source", "")) == "public-web"
    )


def _price_digits(text: str) -> int:
    digits = re.sub(r"\D", "", str(text or ""))
    return int(digits) if digits else 0


def _fetch_entry(spec: dict[str, Any], timeout: float) -> dict[str, Any]:
    try:
        response = httpx.get(
            spec["url"],
            headers={"User-Agent": "iNut-Facebook-Public-Catalog/1.0"},
            timeout=timeout,
            follow_redirects=True,
        )
        response.raise_for_status()
        if len(response.content) > 4 * 1024 * 1024:
            return _unavailable_entry(spec)
        final_host = (response.url.host or "").lower()
        if final_host not in {"inut.vn", "www.inut.vn"}:
            return _unavailable_entry(spec)
        price_text = _parse_price(response.text)
        min_consult_price = str(spec.get("min_consult_price") or "").strip()
        if (
            min_consult_price
            and not price_text.casefold().startswith(("chưa đọc", "liên hệ"))
            and 0 < _price_digits(price_text) < _price_digits(min_consult_price)
        ):
            price_text = min_consult_price
        return {
            "key": spec["key"],
            "name": spec["name"],
            "url": spec["url"],
            "aliases": tuple(spec["aliases"]),
            "price_text": price_text,
            "skus": tuple(spec.get("skus") or ()),
            "source": "public-web",
        }
    except (httpx.HTTPError, UnicodeError):
        return _unavailable_entry(spec)


def product_hint_for_website_path(website_path: str) -> str:
    """Resolve a public inut.vn page path to a human-readable product focus hint."""
    cleaned = str(website_path or "").strip().casefold()
    if not cleaned:
        return ""
    for slug, label in _WEBSITE_PATH_HINTS:
        if slug in cleaned:
            return label
    return ""


def entry_for_website_path(
    website_path: str, entries: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    cleaned = str(website_path or "").strip().casefold()
    if not cleaned:
        return None
    catalog = [
        entry for entry in (entries if entries is not None else fetch_public_catalog())
        if _is_public_entry(entry)
    ]
    key_map = {
        "rs485-gateway": "rs485",
        "datalogger-cong-nghiep": "datalogger",
        "billiard-live": "billiard",
    }
    for slug, key in key_map.items():
        if slug in cleaned:
            for entry in catalog:
                if entry.get("key") == key:
                    return entry
    return None


def clear_cache() -> None:
    global _CACHE, _CACHE_EXPIRES_AT
    with _CACHE_LOCK:
        _CACHE = ()
        _CACHE_EXPIRES_AT = 0.0


def fetch_public_catalog(*, force: bool = False, timeout: float = 5.0) -> list[dict[str, Any]]:
    """Fetch exactly the allowlisted public pages, never internal data."""
    global _CACHE, _CACHE_EXPIRES_AT
    now = time.monotonic()
    with _CACHE_LOCK:
        if _CACHE and not force and now < _CACHE_EXPIRES_AT:
            return [dict(entry) for entry in _CACHE]
        entries = tuple(_fetch_entry(spec, max(1.0, min(float(timeout), 15.0))) for spec in PUBLIC_PRODUCT_SPECS)
        _CACHE = entries
        _CACHE_EXPIRES_AT = now + _CACHE_TTL_SECONDS
        return [dict(entry) for entry in entries]


def matching_products(question: str, entries: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    folded_question = _fold(question)
    if not folded_question:
        return []
    padded_question = f" {folded_question} "
    catalog = entries if entries is not None else fetch_public_catalog()
    return [
        entry for entry in catalog
        if _is_public_entry(entry)
        and any(f" {_fold(alias)} " in padded_question for alias in entry.get("aliases", ()))
    ]


def suggested_products(question: str, entries: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Suggest one public product from a concrete problem signal.

    This is intentionally separate from ``matching_products``: a customer who
    says "PLC Siemens" can receive a useful consultation, but must not receive
    a numeric product price unless they name that product explicitly.
    """
    catalog = [
        entry for entry in (entries if entries is not None else fetch_public_catalog())
        if _is_public_entry(entry)
    ]
    folded = _fold(question)
    if not folded:
        return []
    exact = matching_products(question, catalog)
    if exact:
        return exact
    scores: list[tuple[int, dict[str, Any]]] = []
    for entry in catalog:
        hints = _SOLUTION_HINTS.get(str(entry.get("key") or ""), ())
        score = sum(1 for hint in hints if _fold(hint) in folded)
        if score:
            scores.append((score, entry))
    if not scores:
        return []
    best_score = max(score for score, _entry in scores)
    best = [entry for score, entry in scores if score == best_score]
    return best if best_score >= 1 else []


_VERSION_TOKEN_RE = re.compile(r"(?<![a-z0-9])v(?:er(?:sion)?)?\s*\d+(?:\s+\d+)*(?![a-z0-9])")
_PLC_BRIDGE_EXTRA_STOPWORDS = frozenset({
    "inut", "plc", "bridge", "phan", "mem", "windows", "nap", "code", "tu", "xa", "profile",
    "phien", "ban", "ver", "version", "mien", "phi", "tron", "doi",
    "smartcity", "smart", "city", "pc", "data", "logger", "datalogger",
    "lap", "trinh", "debug", "moi", "nhat",
})
_PRODUCT_EDITION_STOPWORDS = frozenset({
    "inut", "smartcity", "smart", "city", "phien", "ban", "ver", "version", "wifi", "4g", "pro",
})


def is_pure_plc_bridge_price_or_info(question: str) -> bool:
    """True when the customer asks purely about iNut PLC Bridge without mixing unknown items."""
    folded = _fold(question)
    if not folded:
        return False
    padded = f" {folded} "
    if " plc bridge " not in padded and " inut bridge " not in padded:
        return False
    remaining = re.sub(r"(?<![a-z0-9])(?:inut\s+plc\s+bridge|plc\s+bridge|inut\s+bridge)(?![a-z0-9])", " ", folded)
    aliases = sorted(
        {_fold(alias) for spec in PUBLIC_PRODUCT_SPECS for alias in spec["aliases"]},
        key=len,
        reverse=True,
    )
    for alias in aliases:
        remaining = re.sub(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", " ", remaining)
    remaining = _VERSION_TOKEN_RE.sub(" ", remaining)
    remaining = re.sub(r"\b\d+(?:[.,]\d+)*\b", " ", remaining)
    allowed_words = _PRICE_QUERY_STOPWORDS | _PLC_BRIDGE_EXTRA_STOPWORDS
    unknown_terms = [term for term in remaining.split() if term not in allowed_words]
    return not unknown_terms


def format_plc_bridge_reply() -> str:
    """Grounded technical-sales reply for iNut PLC Bridge (0đ lifetime free with iNut PC)."""
    return (
        "Phần mềm Windows iNut PLC Bridge miễn phí 0đ trọn đời đi kèm thiết bị phần cứng "
        "iNut PC / Data Logger (giá niêm yết từ 6.525.000đ đã gồm VAT 10%, bảo hành 12 tháng, "
        "xuất HĐĐT — chi tiết tại https://inut.vn/solutions/p/datalogger-cong-nghiep). "
        "Phần mềm kết nối bảo mật tới iNut PC để nạp code PLC từ xa, hỗ trợ chọn nhiều profile "
        "(mỗi profile 1 iNut PC, mỗi iNut PC nạp nhiều PLC) và tặng kèm luôn bản quyền FUXA PRO "
        "3,3 triệu + dựng SCADA mẫu miễn phí. Bạn đang dùng dòng PLC nào và dự kiến kết nối "
        "bao nhiêu tủ/trạm để mình gợi ý mã iNut PC phù hợp?"
    )


def has_unknown_price_terms(question: str) -> bool:
    """Reject a price question that mixes an allowlisted product with another item."""
    folded = _fold(question)
    aliases = sorted(
        {_fold(alias) for spec in PUBLIC_PRODUCT_SPECS for alias in spec["aliases"]},
        key=len,
        reverse=True,
    )
    padded = f" {folded} "
    has_known_product = any(f" {alias} " in padded for alias in aliases)
    remaining = folded
    for alias in aliases:
        remaining = re.sub(
            rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])",
            " ",
            remaining,
        )
    remaining = _VERSION_TOKEN_RE.sub(" ", remaining)
    remaining = re.sub(r"\b\d+(?:[.,]\d+)*\b", " ", remaining)
    allowed_words = (
        _PRICE_QUERY_STOPWORDS | _PRODUCT_EDITION_STOPWORDS
        if has_known_product
        else _PRICE_QUERY_STOPWORDS
    )
    terms = [term for term in remaining.split() if term not in allowed_words]
    return bool(terms)


def format_catalog(entries: list[dict[str, Any]] | None = None) -> str:
    catalog = [
        entry for entry in (entries if entries is not None else fetch_public_catalog())
        if _is_public_entry(entry)
    ]
    lines = [
        "Giá tham khảo công khai của iNut (chỉ lấy từ website, không lấy từ hóa đơn hoặc dữ liệu nội bộ):",
    ]
    for entry in catalog:
        lines.append(f"- {entry['name']}: {entry['price_text']} · {entry['url']}")
    return "\n".join(lines)


_QTY_UNIT_DISPLAY = {
    "may": "máy",
    "diem": "điểm",
    "ban": "bàn",
    "bo": "bộ",
    "cai": "cái",
    "dong ho": "đồng hồ",
    "cam bien": "cảm biến",
    "tu": "tủ",
    "tram": "trạm",
}
_QTY_RE = re.compile(
    r"(?<![a-z0-9])(?:khoang\s+)?(\d{1,4})\s*(dong\s+ho|cam\s+bien|may|diem|ban|bo|cai|tu|tram)\b"
)

def _best_quantity(folded: str, *, near: str = "") -> re.Match[str] | None:
    """Prefer machine/point counts, then the quantity nearest a product cue."""
    matches = list(_QTY_RE.finditer(folded))
    if not matches:
        return None
    ranked = [match for match in matches if match.group(2) in {"may", "diem"}] or matches
    if near:
        position = folded.find(near)
        if position >= 0:
            return min(ranked, key=lambda match: abs(match.start() - position))
    return ranked[-1]


def _quantity_label(match: re.Match[str]) -> str:
    approx = "khoảng " if match.group(0).startswith("khoang") else ""
    raw_unit = " ".join(match.group(2).split())
    unit = _QTY_UNIT_DISPLAY.get(raw_unit, raw_unit)
    return f"{approx}{match.group(1)} {unit}"


_ACCENTED_EDITION_RE = re.compile(r"(?i)(?<![a-zA-ZÀ-ỹ0-9])bản(?![a-zA-ZÀ-ỹ0-9])")
_UNACCENTED_EDITION_RE = re.compile(
    r"(?i)(?:\b(?:rs\s*485|inut\s*485|485|datalogger|dl\d+|r4wf\w*)\s+ban\b|"
    r"\bban\s+(?:wifi|4g|v1(?:\.1)?|v2|pro|chuan|tieu\s*chuan|co\s*ban|nang\s*cao)\b)"
)


def _strip_model_numbers(folded: str, raw: str = "") -> str:
    """Neutralize model numbers and 'bản' (version) so they never parse as 'bàn' (tables)."""
    source = raw or folded
    if raw:
        # Preserve distinction between Vietnamese 'bản' (edition) and 'bàn' (table) before folding.
        source = _ACCENTED_EDITION_RE.sub(" phienban ", source)
        cleaned = _fold(source)
    else:
        cleaned = folded
    cleaned = _UNACCENTED_EDITION_RE.sub(" phienban ", cleaned)
    return re.sub(
        r"\brs\s*485\b|\binut\s*485\b|\bs7\s*1200\b|\bs7\s*1500\b|\bs7\s*200\b|\b485\s+phienban\b",
        " ",
        cleaned,
    )


_PLC_BRIDGE_RE = re.compile(r"(?i)\b(?:inut\s+)?plc\s+bridge\b|\binut\s+bridge\b")


def _problem_hook(question: str) -> str:
    """Echo a concrete customer problem so the reply does not sound like a brochure."""
    raw = str(question or "").strip()
    if not raw:
        return ""
    raw = _PLC_BRIDGE_RE.sub(" ", raw).strip()
    if not raw:
        return ""
    folded = _PLC_BRIDGE_RE.sub(" ", _fold(raw)).strip()
    qty_text = _strip_model_numbers(folded, raw=raw)
    padded = f" {folded} "
    if re.search(r"(?i)\bplc\b", raw) or " plc " in padded:
        brand = ""
        for name in ("Siemens", "Omron", "Mitsubishi"):
            if name.casefold() in folded:
                brand = f" {name}"
                break
        parts = [f"PLC{brand}".strip()]
        quantity = _best_quantity(qty_text, near="plc")
        if quantity:
            parts.append(_quantity_label(quantity))
        return " ".join(parts)
    if " tram do " in padded:
        return "Trạm đo"
    if " clb bida " in padded or " cau lac bo bida " in padded:
        return "CLB bida"
    if " nha may " in padded:
        return "Nhà máy"
    quantity = _best_quantity(qty_text)
    if quantity:
        return _quantity_label(quantity)
    return ""


def has_concrete_problem(question: str) -> bool:
    """True when the customer named a specific problem, not just a site or config."""
    hook = _problem_hook(question)
    return (
        hook.startswith("PLC")
        or hook in {"Trạm đo", "CLB bida"}
        or any(unit in hook for unit in ("đồng hồ", "cảm biến", "máy", "điểm", "tủ", "trạm"))
    )


def looks_like_follow_up_details(question: str) -> bool:
    """A later turn that adds device/quantity detail instead of naming a new product."""
    return has_concrete_problem(question) or bool(_QTY_RE.search(_strip_model_numbers(_fold(question), raw=str(question or ""))))


def discovery_already_answered(question: str, product_key: str) -> bool:
    """Skip the stock discovery question when the customer already answered it."""
    hook = _problem_hook(question)
    has_qty = bool(_QTY_RE.search(_strip_model_numbers(_fold(question), raw=str(question or ""))))
    key = str(product_key or "")
    if key == "rs485":
        return (hook.startswith("PLC") or any(u in hook for u in ("đồng hồ", "cảm biến", "máy", "điểm", "tủ"))) and has_qty
    if key == "datalogger":
        return bool(hook) and has_qty
    if key == "billiard":
        return hook == "CLB bida" and has_qty
    return False


def _sku_lines_for_entry(entry: dict[str, Any]) -> list[str]:
    price_text = str(entry.get("price_text") or "")
    if price_text.casefold().startswith("chưa đọc"):
        return []
    skus = entry.get("skus")
    if skus is None:
        spec = next((item for item in PUBLIC_PRODUCT_SPECS if item["key"] == entry.get("key")), None)
        skus = spec.get("skus", ()) if spec else ()
    lines: list[str] = []
    for sku in skus or ():
        lines.append(
            f"  • {sku['code']} ({sku['label']}): niêm yết {sku['retail_price']}"
        )
    return lines


def format_prompt_catalog(entries: list[dict[str, Any]] | None = None) -> str:
    """Compact grounded public catalog for AI prompt context (all 5 public SKUs + solutions)."""
    catalog = [
        entry for entry in (entries if entries is not None else fetch_public_catalog())
        if _is_public_entry(entry)
    ]
    by_key = {str(entry.get("key") or ""): entry for entry in catalog}
    lines = ["CATALOG CÔNG KHAI INUT.VN (giá niêm yết đã gồm VAT 10%, bảo hành 12 tháng, xuất HĐĐT):"]

    rs = by_key.get("rs485")
    if rs:
        lines.append(
            f"- iNut RS485 Gateway ({rs['url']}): 1–4 slave Modbus RTU -> MQTT/app/web, "
            "báo OK/Timeout/CRC realtime, cấu hình từ xa, không lưu cục bộ, tặng cài giao diện app/web."
        )
        sku_lines = _sku_lines_for_entry(rs)
        if sku_lines:
            lines.extend(sku_lines)
        else:
            lines.append(f"  • Giá công khai: {rs.get('price_text', 'Chưa đọc được giá công khai')}")

    dl = by_key.get("datalogger")
    if dl:
        lines.append(
            f"- iNut Datalogger / iNut PC ({dl['url']}): Edge server self-hosted, 100+ PLC, "
            "Modbus/IEC 104/61850/MQTT/Camera IP/API, lưu ≥1 năm, tặng FUXA PRO 3,3 triệu + "
            "iNut PLC Bridge 0đ + dựng SCADA mẫu miễn phí theo bản vẽ, hỗ trợ iNut P2P giữa các thiết bị phần cứng iNut."
        )
        sku_lines = _sku_lines_for_entry(dl)
        if sku_lines:
            lines.extend(sku_lines)
            lines.append(
                "  • Lưu ý cấu hình tối thiểu: KHÔNG tư vấn dòng V1 (1GB RAM / INUT-SC-DL10); "
                "cấu hình tối thiểu tiêu chuẩn iNut PC là từ V1.1 (INUT-SC-DL11 · 2GB/16GB · 6.525.000đ) trở lên."
            )
        else:
            lines.append(f"  • Giá công khai: {dl.get('price_text', 'Chưa đọc được giá công khai')}")

    lines.append(
        f"- VNMAP ONE AI — Data Logger 4G/Wi-Fi Hợp Quy QCVN ({PUBLIC_QCVN_DATALOGGER_URL}): "
        "GCN PGC-ICT-T447-261030 (đạt 5 QCVN gồm QCVN 86:2025/BKHCN & QCVN 117:2023/BTTTT), "
        "niêm yết 8.020.000đ đã gồm VAT 10% (7.290.909đ chưa VAT), tích hợp sẵn FUXA PRO SCADA + "
        "iNut PLC Bridge trọn đời, chưa gồm gói SIM."
    )

    lines.append(
        "- iNut PLC Bridge — phần mềm Windows miễn phí 0đ trọn đời đi kèm thiết bị phần cứng "
        "iNut PC / Data Logger (giá niêm yết từ 6.525.000đ đã gồm VAT 10%), bao gồm bản v4.5.0: "
        "kết nối bảo mật nạp code PLC từ xa, hỗ trợ chọn nhiều profile "
        "(mỗi profile 1 iNut PC, mỗi iNut PC nạp nhiều PLC)."
    )

    lines.append(
        "- Chính sách B2B công khai: 1–9 bộ áp dụng giá niêm yết công khai (đã gồm VAT 10%, "
        "bảo hành 12 tháng, xuất HĐĐT, không có mã giảm -20%); từ 10 bộ trở lên / đại lý SI "
        "& combo dự án RS485+Datalogger áp dụng chiết khấu dự án riêng."
    )

    bd = by_key.get("billiard")
    bd_url = bd["url"] if bd else "https://inut.vn/solutions/billiard-live"
    lines.append(
        f"- iNut BilliardLive ({bd_url}) & Camera Live ({PUBLIC_CAMERALIVE_URL}): "
        "QR cắt clip Check VAR, livestream Full HD/3K, bảng điểm bida/pickleball — báo giá theo số bàn."
    )
    lines.append(
        f"- Giải pháp khác (khảo sát & báo giá theo hiện trạng): Smart City ({PUBLIC_SMARTCITY_URL}), "
        f"Cửa cuốn iNut Door ({PUBLIC_CUACUON_URL}), iNut OPC, giám sát nhà nấm/nông nghiệp/Data Center/ATM."
    )
    lines.append(
        f"- Trải nghiệm & bằng chứng thực tế: Video thực hành từ màn hình trắng ({PUBLIC_VIDEO_URL}), "
        f"Phòng Lab & Catalogue 3D ({PUBLIC_LAB_URL}), Tham quan Nhà máy 3D ({PUBLIC_TOUR_URL})."
    )
    lines.append(f"- Liên hệ kỹ sư iNut: Hotline/Zalo {PUBLIC_HOTLINE_DISPLAY} · {PUBLIC_CONTACT_URL}")
    return "\n".join(lines)


def format_human_handoff(
    entry: dict[str, Any] | None = None, *, has_session_phone: bool = False,
) -> str:
    """Direct, warm escalation to a human iNut sales engineer."""
    product_note = ""
    if entry and _is_public_entry(entry):
        product_note = f" về {entry['name']}"
    if has_session_phone:
        return (
            f"Dạ được ạ, mình đã ghi nhận yêu cầu tư vấn{product_note} và sẽ chuyển kỹ sư iNut "
            f"liên hệ lại qua số điện thoại/Zalo bạn đã để lại trên phiên này. "
            f"Nếu cần trao đổi ngay, bạn gọi/nhắn Zalo trực tiếp Hotline {PUBLIC_HOTLINE_DISPLAY} ({PUBLIC_CONTACT_URL}) nhé!"
        )
    return (
        f"Dạ được ạ, để kỹ sư iNut liên hệ tư vấn chi tiết{product_note}, bạn có thể gọi/nhắn Zalo trực tiếp "
        f"Hotline {PUBLIC_HOTLINE_DISPLAY} ({PUBLIC_CONTACT_URL}), hoặc để lại SĐT/Zalo kèm nhu cầu ngay tại đây để bên mình gọi lại nhé!"
    )


def format_sales_catalog(entries: list[dict[str, Any]] | None = None) -> str:
    """Return a short consultant-style overview using only public products."""
    catalog = [
        entry for entry in (entries if entries is not None else fetch_public_catalog())
        if _is_public_entry(entry)
    ]
    count = len(catalog) or 3
    lines = [f"iNut đang có {count} nhóm giải pháp chủ lực (giá niêm yết đã gồm VAT 10%, bảo hành 12 tháng):"]
    for entry in catalog:
        guide = _SALES_GUIDE.get(str(entry.get("key") or ""), {})
        benefit = guide.get("benefit") or "giải pháp IoT theo nhu cầu"
        price = str(entry.get("price_text") or "Chưa đọc được giá công khai")
        price_label = price if price.lower().startswith(("liên hệ", "chưa đọc")) else f"từ {price}"
        lines.append(f"- {entry['name']}: {benefit}; {price_label} · {entry['url']}")
    lines.append(
        f"Ngoài ra iNut còn có Smart City ({PUBLIC_SMARTCITY_URL}), Cửa cuốn thông minh ({PUBLIC_CUACUON_URL}) "
        f"và Camera Live ({PUBLIC_CAMERALIVE_URL}). Bạn đang giải quyết bài toán nào?"
    )
    return "\n".join(lines)


def format_price_discovery(entries: list[dict[str, Any]] | None = None) -> str:
    """Answer a vague price question like a consultant, not a data refusal."""
    catalog = [
        entry for entry in (entries if entries is not None else fetch_public_catalog())
        if _is_public_entry(entry)
    ]
    names = ", ".join(str(entry["name"]) for entry in catalog[:3])
    if not names:
        names = "RS485, Datalogger/iNut PC hoặc BilliardLive"
    return (
        "Mình báo giá ngay được ạ, nhưng cần biết bạn đang hỏi sản phẩm nào để không báo nhầm. "
        f"iNut hiện có {names}. Bạn đang quan tâm nhóm nào hoặc đang giải quyết bài toán gì?"
    )


def format_unknown_product_price(question: str = "") -> str:
    """Handle an unknown product name without exposing private catalog data."""
    return (
        "Mình chưa thấy giá công khai của sản phẩm bạn vừa nhắc trên website iNut nên không muốn báo nhầm. "
        "Bạn cho mình biết mục đích sử dụng và số lượng dự kiến; nhân viên iNut sẽ xác nhận cấu hình và giá "
        f"phù hợp qua Zalo/điện thoại (hoặc bạn nhắn trực tiếp Hotline/Zalo {PUBLIC_HOTLINE_DISPLAY}) nhé."
    )


def format_product_consultation(
    entry: dict[str, Any],
    *,
    include_price: bool = False,
    question: str = "",
    skip_discovery: bool = False,
) -> str:
    """Compose a short chat-style answer for one public product."""
    if not _is_public_entry(entry):
        return ""
    guide = _SALES_GUIDE.get(str(entry.get("key") or ""), {})
    benefit = guide.get("benefit") or "giải pháp IoT theo nhu cầu"
    fit = guide.get("fit") or "dự án IoT của bạn"
    price = str(entry.get("price_text") or "")
    price_line = ""
    if include_price and price and not price.lower().startswith("chưa đọc"):
        price_line = f" Giá tham khảo {price if price.lower().startswith('liên hệ') else 'từ ' + price}."
    discovery = guide.get("question") or "Bạn cho mình biết nhu cầu và số lượng để mình tư vấn chính xác nhé."
    hook = _problem_hook(question)
    if hook:
        opening = f"Với {hook} thì mình hay dùng {entry['name']} để {benefit}."
    else:
        opening = f"Mình hay dùng {entry['name']} để {benefit}, hợp với {fit}."
    if skip_discovery or discovery_already_answered(question, str(entry.get("key") or "")):
        discovery = "Nếu đúng hướng này, mình chuyển nhân viên xác nhận cấu hình nhé."
    return f"{opening}{price_line} Chi tiết đây: {entry['url']}. {discovery}"


def format_purchase_consultation(
    entry: dict[str, Any], *, question: str = "", skip_discovery: bool = False,
) -> str:
    """Answer a buy intent without the brochure formula."""
    if not _is_public_entry(entry):
        return ""
    guide = _SALES_GUIDE.get(str(entry.get("key") or ""), {})
    benefit = guide.get("benefit") or "giải pháp IoT theo nhu cầu"
    discovery = guide.get("question") or "Bạn cho mình biết nhu cầu và số lượng để tư vấn chính xác nhé."
    hook = _problem_hook(question)
    if hook:
        opening = f"Mình thấy {entry['name']} có thể phù hợp với {hook} vì giúp {benefit}."
    else:
        opening = f"Mình thấy {entry['name']} có thể phù hợp vì giúp {benefit}."
    if skip_discovery or discovery_already_answered(question, str(entry.get("key") or "")):
        discovery = "Nếu đúng hướng này, mình chuyển nhân viên xác nhận cấu hình nhé."
    return f"{opening} Chi tiết đây: {entry['url']}. {discovery}"


def format_product_link(entry: dict[str, Any]) -> str:
    """Return a direct link response without dumping unrelated catalog data."""
    if not _is_public_entry(entry):
        return ""
    guide = _SALES_GUIDE.get(str(entry.get("key") or ""), {})
    return (
        f"Mình gửi bạn link {entry['name']} đây ạ: {entry['url']} "
        f"Nếu bạn nói thêm bài toán và quy mô, mình sẽ gợi ý cấu hình sát hơn."
    )


def format_custom_order_handoff(entry: dict[str, Any] | None = None) -> str:
    """Move custom/volume requests to a human without exposing internal data."""
    if entry and _is_public_entry(entry):
        product = str(entry.get("name") or "giải pháp iNut")
        # Keep the handoff to one explicit discovery CTA; "bạn đang cần" would
        # look like a second question to clients that enforce one next step.
        opening = f"Mình hiểu nhu cầu {product} theo cấu hình riêng hoặc số lượng lớn."
    else:
        opening = "Mình hiểu nhu cầu cấu hình riêng hoặc đơn số lượng lớn của bạn."
    return (
        f"{opening} Đơn này cần nhân viên xác nhận cấu hình và giá theo quy mô, "
        "mình không tự chốt trên chat. "
        "Bạn cho mình biết số lượng/điểm đo và khu vực triển khai để mình chuyển tiếp nhé."
    )


def format_commercial_handoff(entry: dict[str, Any] | None = None) -> str:
    """Ask for the minimum context needed to confirm delivery or policy details."""
    if entry and _is_public_entry(entry):
        product = str(entry.get("name") or "sản phẩm iNut")
        return (
            f"Giao hàng/bảo hành của {product} mình không tự chốt trên chat, "
            "để nhân viên xác nhận theo khu vực và số lượng cho chuẩn. "
            "Bạn cho mình biết khu vực triển khai và số lượng dự kiến nhé."
        )
    return (
        "Giao hàng/bảo hành mình không tự chốt trên chat, "
        "để nhân viên xác nhận theo khu vực và số lượng cho chuẩn. "
        "Bạn cho mình biết sản phẩm, khu vực triển khai và số lượng dự kiến nhé."
    )


def format_demo_discovery(entry: dict[str, Any] | None = None) -> str:
    """Offer a low-pressure demo conversation with live interactive showcase proof links."""
    if entry and _is_public_entry(entry):
        product = str(entry.get("name") or "giải pháp iNut")
        link = str(entry.get("url") or "")
        if str(entry.get("key") or "") == "datalogger":
            return (
                f"Demo {product} được, bên mình còn hỗ trợ dựng SCADA mẫu miễn phí theo bản vẽ của bạn. "
                f"Chi tiết: {link} — bạn xem trước Nhà máy 3D ({PUBLIC_TOUR_URL}), "
                f"Phòng Lab 3D ({PUBLIC_LAB_URL}) và chuỗi video thực hành ({PUBLIC_VIDEO_URL}). "
                "Bạn muốn demo kết nối/thu thập dữ liệu theo bản vẽ hay một tính năng cụ thể nào?"
            )
        return (
            f"Demo {product} được, mình tư vấn theo bài toán thực tế hơn là gửi tài liệu chung. "
            f"Link: {link} — bạn xem trước Nhà máy 3D ({PUBLIC_TOUR_URL}), "
            f"Phòng Lab 3D ({PUBLIC_LAB_URL}) và video thực hành ({PUBLIC_VIDEO_URL}). "
            "Bạn muốn demo kết nối/thu thập dữ liệu hay một tính năng cụ thể nào?"
        )
    return (
        "Demo được, mình tư vấn theo bài toán thực tế hơn là gửi tài liệu chung. "
        f"Bạn xem trước Nhà máy 3D ({PUBLIC_TOUR_URL}), Phòng Lab 3D ({PUBLIC_LAB_URL}) "
        f"và video thực hành ({PUBLIC_VIDEO_URL}). "
        "Bạn muốn demo kết nối PLC/Modbus, thu thập dữ liệu hay BilliardLive cho CLB bida?"
    )


def format_matches(entries: list[dict[str, Any]]) -> str:
    entries = [entry for entry in entries if _is_public_entry(entry)]
    if not entries:
        return ""
    discovery = (
        _SALES_GUIDE.get(str(entries[0].get("key") or ""), {}).get("question")
        or "Bạn cho mình biết nhu cầu và số lượng để mình tư vấn cấu hình phù hợp nhé."
    )
    if len(entries) == 1:
        entry = entries[0]
        guide = _SALES_GUIDE.get(str(entry.get("key") or ""), {})
        benefit = guide.get("benefit") or "giải pháp IoT theo nhu cầu"
        price = str(entry.get("price_text") or "Chưa đọc được giá công khai")
        price_unavailable = price.lower().startswith(("liên hệ", "chưa đọc"))
        price_label = price if price_unavailable else f"từ {price}"
        if price_unavailable:
            vat_note = ""
        elif str(entry.get("key") or "") == "datalogger":
            vat_note = (
                " (đã gồm VAT 10%, BH 12 tháng, xuất HĐĐT; chiết khấu dự án/SI từ 10 bộ trở lên; "
                "tặng kèm bản quyền FUXA PRO 3,3 triệu + phần mềm Windows iNut PLC Bridge 0đ "
                "nạp nhiều PLC từ xa + dựng SCADA mẫu miễn phí, tham quan Nhà máy 3D tại "
                f"{PUBLIC_TOUR_URL})"
            )
        else:
            vat_note = " (đã gồm VAT 10%, BH 12 tháng, xuất HĐĐT; chiết khấu dự án/SI từ 10 bộ trở lên)"
        return (
            f"Giá niêm yết {entry['name']} trên web là {price_label}{vat_note} — {benefit}. "
            f"Chi tiết các phiên bản tại: {entry['url']}. {discovery}"
        )
    lines = ["Mình gửi giá tham khảo trên web luôn nhé:"]
    for entry in entries:
        guide = _SALES_GUIDE.get(str(entry.get("key") or ""), {})
        benefit = guide.get("benefit") or "giải pháp IoT theo nhu cầu"
        price = str(entry.get("price_text") or "Chưa đọc được giá công khai")
        price_label = price if price.lower().startswith(("liên hệ", "chưa đọc")) else f"từ {price}"
        lines.append(f"- {entry['name']}: {price_label} · {benefit} · {entry['url']}")
    lines.append(discovery)
    return "\n".join(lines)


def sales_guide(entry: dict[str, Any]) -> dict[str, str]:
    """Expose only the static sales guidance for an allowlisted product."""
    if not _is_public_entry(entry):
        return {}
    return dict(_SALES_GUIDE.get(str(entry.get("key") or ""), {}))
