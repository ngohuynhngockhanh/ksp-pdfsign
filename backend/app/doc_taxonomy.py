"""Single canonical document-type taxonomy and Vietnamese search normalization for ksp-pdfsign."""
from __future__ import annotations

import re
import unicodedata

# Canonical document types used across scanner, vault, FTS5 search, Drive, and MCP.
DOC_TYPE_LABELS: dict[str, str] = {
    "bbbg": "Biên bản bàn giao / Giao nhận",
    "bbnt": "Biên bản nghiệm thu",
    "hop_dong": "Hợp đồng kinh tế / nguyên tắc",
    "phu_luc_hd": "Phụ lục hợp đồng",
    "don_dat_hang": "Đơn đặt hàng (PO)",
    "bao_gia": "Báo giá",
    "hoa_don": "Hóa đơn bán ra",
    "hoa_don_mua": "Hóa đơn mua vào",
    "de_nghi_tt": "Đề nghị thanh toán / tạm ứng",
    "bank_proof": "Chứng từ ngân hàng / UNC",
    "xuat_xu_nhap_khau": "Hồ sơ nhập khẩu (SC/CI/PI/PL/TKHQ)",
    "customs_barcode": "Mã vạch hải quan",
    "xuat_xuong": "Giấy chứng nhận xuất xưởng",
    "cq_co": "Chứng nhận chất lượng / xuất xứ (CQ/CO)",
    "van_ban": "Văn bản pháp lý / nội bộ",
    "khac": "Khác",
}

CANONICAL_DOC_TYPES: tuple[str, ...] = tuple(DOC_TYPE_LABELS.keys())
CANONICAL_DOC_TYPE_SET: frozenset[str] = frozenset(CANONICAL_DOC_TYPES)

_DOC_TYPE_ALIASES: dict[str, str] = {
    "hopdong": "hop_dong",
    "contract": "hop_dong",
    "hd": "hop_dong",
    "hdkt": "hop_dong",
    "hdmb": "hop_dong",
    "hdnt": "hop_dong",
    "phuluc": "phu_luc_hd",
    "phu_luc": "phu_luc_hd",
    "phuluchd": "phu_luc_hd",
    "dondathang": "don_dat_hang",
    "po": "don_dat_hang",
    "ddh": "don_dat_hang",
    "baogia": "bao_gia",
    "quote": "bao_gia",
    "hoadon": "hoa_don",
    "hoa_don_vat": "hoa_don",
    "invoice": "hoa_don",
    "hoadonmua": "hoa_don_mua",
    "denghitt": "de_nghi_tt",
    "dntt": "de_nghi_tt",
    "dntu": "de_nghi_tt",
    "unc": "bank_proof",
    "nganhang": "bank_proof",
    "bank": "bank_proof",
    "nhapkhau": "xuat_xu_nhap_khau",
    "xnk": "xuat_xu_nhap_khau",
    "import": "xuat_xu_nhap_khau",
    "tokhai": "xuat_xu_nhap_khau",
    "mavach": "customs_barcode",
    "xuatxuong": "xuat_xuong",
    "cq": "cq_co",
    "co": "cq_co",
    "cqco": "cq_co",
    "vanban": "van_ban",
    "phaply": "van_ban",
    "legal": "van_ban",
    "bien_ban": "bbbg",
    "bien_ban_nghiem_thu": "bbnt",
    "nghiem_thu": "bbnt",
    "acceptance": "bbnt",
    "other": "khac",
}

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def normalize_doc_type(raw: str | None) -> str:
    """Normalize arbitrary doc_type input into a canonical key (defaults to 'khac')."""
    key = str(raw or "").strip().lower()
    if key in CANONICAL_DOC_TYPE_SET:
        return key
    compact = key.replace("-", "_").replace(" ", "_")
    if compact in CANONICAL_DOC_TYPE_SET:
        return compact
    return _DOC_TYPE_ALIASES.get(compact, _DOC_TYPE_ALIASES.get(compact.replace("_", ""), "khac"))


def doc_type_label(raw: str | None) -> str:
    """Return human-friendly Vietnamese label for a doc_type."""
    return DOC_TYPE_LABELS.get(normalize_doc_type(raw), DOC_TYPE_LABELS["khac"])


def fold_vi(text: str | None) -> str:
    """Fold Vietnamese text into lowercase ASCII tokens for accent-insensitive search."""
    s = str(text or "").strip().lower()
    if not s:
        return ""
    s = s.replace("đ", "d").replace("Đ", "d")
    decomposed = unicodedata.normalize("NFKD", s)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _NON_ALNUM_RE.sub(" ", stripped).strip()
