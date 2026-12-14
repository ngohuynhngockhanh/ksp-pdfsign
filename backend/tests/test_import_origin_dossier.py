"""Test Hồ sơ Xác nhận nguồn gốc xuất xứ hàng hóa nhập khẩu & True Redaction Tờ khai A11."""
from __future__ import annotations

import io
from pathlib import Path
import re

import pytest

pytest.importorskip("weasyprint")

import pypdfium2 as pdfium  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402

from app import bbbg, customs_redaction  # noqa: E402
from app.config import get_settings  # noqa: E402

_DOCS_DIR = Path(__file__).resolve().parents[1] / "data" / "docs"

_A11_SENSOR_FILES = [
    ("108441630360", "a799ebc5aa3c44f585ab23ff2e1daa5c.xlsx", 3),
    ("108557295010", "61df148f31ea47efa936020a69f3c22c.xlsx", 4),
    ("108630898130", "02c729544cb041c8831871dc982a8168.xlsx", 3),
    ("108661925150", "bd3941e45afd4322b20cd5b59c9f072c.xlsx", 3),
    ("108682929610", "500ba6c8d03a4ab0887d36e0ebdd8631.xlsx", 3),
]

SAMPLE_ORIGIN = {
    "certificate_no": "35/2026/XNXX-INUT",
    "invoice_ref": "35/C26TPK (27/08/2026)",
    "bbbg_ref": "BBBG số 35/2026/BBBG-INUT",
    "noi_lap": "Đắk Lắk",
    "ngay": {"day": 27, "month": 8, "year": 2026},
    "ben_b": {
        "name": "CÔNG TY CỔ PHẦN KỸ THUẬT TỰ ĐỘNG HOÁ IOT",
        "address": "Số 01A, Ngõ 5, Đường 8/3, Tổ 5 Quyết Tâm, Phường Tô Hiệu, tỉnh Sơn La, Việt Nam",
        "mst": "5500649200",
        "dai_dien": "Ông Vũ Văn Thắng",
        "chuc_vu": "Giám đốc",
    },
    "decl": {
        "so_to_khai": "108557295010",
        "ma_loai_hinh": "A11",
        "ngay_dang_ky_vn": "23/08/2026",
        "ngay_thong_quan_vn": "23/08/2026",
        "co_quan_hq": "HQCPNHCM",
        "co_quan_hq_label": "HQCPNHCM – Hải quan Chuyển phát nhanh (Chi cục HQ khu vực XV)",
        "nguoi_xk": "XIAMEN HAICHUAN RUNZE INTERNET OF THINGS TECHNOLOGY CO., LTD",
        "nuoc_xx_label": "Trung Quốc (CN)",
        "so_van_don": "1Z9806RE0431120184",
        "so_hoa_don": "PI-INUT-26004",
        "ngay_hoa_don_vn": "05/08/2026",
    },
    "items": [
        {
            "name": "Cảm biến mực nước - Non-contact water level sensor",
            "model": "HCRZ-LD100",
            "ma_hs": "90261090",
            "origin": "CN",
            "unit": "Cái",
            "customs_qty": 2,
            "sold_qty": 2,
            "status": "Mới 100%",
        },
        {
            "name": "Cảm biến mực nước - Non-contact electromagnetic water level sensor",
            "model": "HCRZ-LL100",
            "ma_hs": "90261090",
            "origin": "CN",
            "unit": "Cái",
            "customs_qty": 1,
            "sold_qty": 1,
            "status": "Mới 100%",
        },
    ],
    "appendices": [
        {"code": "Phụ lục 1", "title": "Bản sao Tờ khai Hải quan A11 số 108557295010 (đã ẩn giá)", "pages": 4},
        {"code": "Phụ lục 2", "title": "Bảng kê Mã vạch Hải quan thông quan", "pages": 1},
    ],
    "total_pages": 6,
    "include_wet_stamp": True,
}


def _extract_text(pdf_bytes: bytes) -> str:
    doc = pdfium.PdfDocument(pdf_bytes)
    return "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))


def _make_simple_pdf(text_line: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(50, 750, text_line)
    c.save()
    return buf.getvalue()


def test_import_origin_template_registered_and_wording_safe():
    keys = [item["key"] for item in bbbg.list_import_origin_templates()]
    assert keys == ["giay_xac_nhan_xuat_xu_nhap_khau"]

    pdf = bbbg.render_import_origin_certificate(get_settings(), SAMPLE_ORIGIN)
    doc = pdfium.PdfDocument(pdf)
    assert len(doc) == 1

    txt = _extract_text(pdf)
    compact = re.sub(r"\s+", " ", txt)
    assert "GIẤY XÁC NHẬN NGUỒN GỐC XUẤT XỨ HÀNG HÓA NHẬP KHẨU" in compact
    assert "214/2025/NĐ-CP" in compact
    assert "108557295010" in compact
    assert "HCRZ-LD100" in compact
    assert "HCRZ-LL100" in compact
    # Tuyệt đối không mạo danh C/O chính thức
    assert "CO thương mại" not in compact
    assert "Certificate of Origin" not in compact
    assert "C/O" not in compact


def test_audit_redacted_pdf_fails_closed_on_leaked_amount():
    bad_pdf = _make_simple_pdf("To khai 108557295010 A11 HQCPNHCM CN 90261090 Tong tri gia: 891 USD")
    with pytest.raises(ValueError, match="Audit Gate"):
        customs_redaction.audit_redacted_pdf(
            bad_pdf,
            sensitive_tokens={"891"},
            required_terms=["108557295010", "A11", "CN", "90261090"],
        )


def test_check_pdf_no_prices_rejects_priced_pdf_and_accepts_clean_pdf():
    clean_pdf = _make_simple_pdf("PACKING LIST Total quantity 3 PCS Made in China")
    res = customs_redaction.check_pdf_no_prices(clean_pdf, label="clean_pl")
    assert res["price_hits"] == []

    priced_pdf = _make_simple_pdf("COMMERCIAL INVOICE UNIT PRICE USD 550.00 TOTAL AMOUNT USD 1100.00")
    with pytest.raises(ValueError, match="co dau hieu chua gia"):
        customs_redaction.check_pdf_no_prices(priced_pdf, label="priced_ci")


@pytest.mark.parametrize("decl_no,filename,expected_pages", _A11_SENSOR_FILES)
def test_redact_real_a11_sensor_declarations(decl_no: str, filename: str, expected_pages: int):
    xlsx_path = _DOCS_DIR / filename
    if not xlsx_path.is_file():
        pytest.skip(f"Missing real customs file {xlsx_path}")

    settings = get_settings()
    stamp_path = settings.data_path / "stamp_assets" / "inut_con_dau_tron.png"
    pdf_bytes, meta = customs_redaction.redact_customs_xlsx_to_pdf(
        xlsx_path.read_bytes(),
        stamp_png_path=stamp_path if stamp_path.is_file() else None,
    )
    assert meta["so_to_khai"] == decl_no
    assert meta["pages"] == expected_pages
    assert meta["audit"]["leaked"] == []
    assert meta["audit"]["missing"] == []


def test_real_pl_vs_ci_for_108557295010():
    pl_path = _DOCS_DIR / "90b8ba1068914c80a80b358e9b9ca404.pdf"
    ci_path = _DOCS_DIR / "455f9d9825414d12b59546ad73e54b09.pdf"
    if not pl_path.is_file() or not ci_path.is_file():
        pytest.skip("Missing real PL/CI files for 108557295010")

    pl_res = customs_redaction.check_pdf_no_prices(pl_path.read_bytes(), label="Samples PL-INUT-26004")
    assert pl_res["pages"] == 1
    assert pl_res["ocr_used"] is True
    assert pl_res["price_hits"] == []

    with pytest.raises(ValueError, match="co dau hieu chua gia"):
        customs_redaction.check_pdf_no_prices(ci_path.read_bytes(), label="CI-INUT-26004")
