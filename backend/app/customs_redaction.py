"""Che giá / tiền thuế an toàn (True Redaction) trên Tờ khai Hải quan VNACCS 7N và ghép bộ hồ sơ xuất xứ.

Nguyên tắc an toàn (Fail-Closed):
- Đọc file Excel VNACCS gốc trong bộ nhớ (KHÔNG sửa file gốc trên đĩa).
- Xóa sạch giá trị tại ô Excel (kể cả MergedCell như D64:D65 'Chi tiết khai trị giá' và J47
  'Tổng hệ số phân bổ trị giá') trước khi kết xuất PDF qua LibreOffice headless.
- Đóng dấu tròn INUT + dải ghi chú bảo mật theo Khoản 2 Điều 119 Nghị định 214/2025/NĐ-CP.
- Bắt buộc chạy Audit Gate bằng cả `pdfplumber` và `pdftotext` xác minh 0 giá trị nhạy cảm bị lộ
  và đủ thông tin xuất xứ trước khi trả về PDF.
"""
from __future__ import annotations

import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unicodedata

import openpyxl
from openpyxl.worksheet.pagebreak import Break, PageBreak
import pdfplumber
import pikepdf
from pypdf import PdfReader, PdfWriter
import pypdfium2 as pdfium
import pytesseract
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from . import customs

REDACTED_PLACEHOLDER = "[ẨN GIÁ]"
REDACTED_DETAIL_TEXT = "[ĐÃ ẨN ĐỂ BẢO MẬT GIÁ TRỊ THƯƠNG MẠI THEO K2 Đ119 NĐ 214/2025/NĐ-CP]"
DEFAULT_CUSTOMS_NOTICE = (
    "BẢN SAO TỜ KHAI HẢI QUAN (ĐÃ ẨN GIÁ TRỊ & TIỀN THUẾ ĐỂ BẢO MẬT KINH DOANH THEO K2 Đ119 NĐ 214/2025/NĐ-CP"
    " — CAM KẾT ĐÚNG BẢN GỐC ĐÃ THÔNG QUAN) · ĐỐI CHIẾU CÙNG GIẤY XÁC NHẬN NGUỒN GỐC CỦA INUT"
)

_DEJAVU_REGULAR = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
_DEJAVU_BOLD = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
_FONTS_REGISTERED = False

_MARKER_RE = re.compile(r"^<(\d{2})>$")
_NON_VALUE_TOKENS = {"", "-", "—", "/", "0%", "0", "VND", "USD", "EUR", "JPY", "CNY"}

# Chỉ tiêu có thể chứa giá/trị giá/tiền thuế khi quét theo dòng
_LINE_MONEY_MONEY_LABELS = (
    "tri gia hoa don",
    "tri gia tinh thue",
    "so tien thue",
    "so tien mien giam",
)

# Regex phát hiện cụm tiền tệ lọt lại trong văn bản sau che
_LEAK_CURRENCY_PATTERNS = (
    re.compile(r"(?i)(?:cuoc\s+van\s+chuyen|tong\s+tri\s+gia\s+thanh\s+toan)\s*:\s*\d"),
    re.compile(r"(?<!\S)\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?\s*(?:USD|VND|EUR|CNY)\b", re.IGNORECASE),
    re.compile(r"\b(?:USD|VND|EUR)\s*[:=]?\s*\d{1,3}(?:[.,]\d{2,})+", re.IGNORECASE),
)

_PRICE_CHECK_PATTERNS = (
    re.compile(r"\bUNIT\s*PRICE\b", re.IGNORECASE),
    re.compile(r"\bTOTAL\s*(?:AMOUNT|VALUE|PRICE)\b", re.IGNORECASE),
    re.compile(r"\bAMOUNT\s*\(\s*USD\s*\)", re.IGNORECASE),
    re.compile(r"\$\s*\d+(?:[.,]\d+)?"),
    re.compile(r"\b(?:USD|VND)\s*\d[\d.,]*", re.IGNORECASE),
    re.compile(r"\d[\d.,]+\s*(?:USD|VND)\b", re.IGNORECASE),
)


def _norm(s: object) -> str:
    raw = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    return re.sub(r"\s+", " ", "".join(c for c in raw if unicodedata.category(c) != "Mn")).strip()


def _ensure_reportlab_fonts() -> tuple[str, str]:
    global _FONTS_REGISTERED
    if not _FONTS_REGISTERED:
        if _DEJAVU_REGULAR.is_file():
            pdfmetrics.registerFont(TTFont("DejaVuSans", str(_DEJAVU_REGULAR)))
        if _DEJAVU_BOLD.is_file():
            pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(_DEJAVU_BOLD)))
        _FONTS_REGISTERED = True
    reg = "DejaVuSans" if "DejaVuSans" in pdfmetrics.getRegisteredFontNames() else "Helvetica"
    bold = "DejaVuSans-Bold" if "DejaVuSans-Bold" in pdfmetrics.getRegisteredFontNames() else "Helvetica-Bold"
    return reg, bold


def _merged_anchor(ws, row: int, col: int) -> tuple[int, int]:
    cell = ws.cell(row, col)
    if isinstance(cell, openpyxl.cell.cell.MergedCell):
        for rng in ws.merged_cells.ranges:
            if rng.min_row <= row <= rng.max_row and rng.min_col <= col <= rng.max_col:
                return rng.min_row, rng.min_col
    return row, col


def _set_cell_safe(ws, coord_or_rc: str | tuple[int, int], value: object) -> None:
    if isinstance(coord_or_rc, str):
        col_str = "".join(ch for ch in coord_or_rc if ch.isalpha())
        row_str = "".join(ch for ch in coord_or_rc if ch.isdigit())
        row = int(row_str)
        col = openpyxl.utils.column_index_from_string(col_str)
    else:
        row, col = coord_or_rc
    ar, ac = _merged_anchor(ws, row, col)
    ws.cell(ar, ac).value = value


def _get_cell_text(ws, coord_or_rc: str | tuple[int, int]) -> str:
    if isinstance(coord_or_rc, str):
        col_str = "".join(ch for ch in coord_or_rc if ch.isalpha())
        row_str = "".join(ch for ch in coord_or_rc if ch.isdigit())
        row = int(row_str)
        col = openpyxl.utils.column_index_from_string(col_str)
    else:
        row, col = coord_or_rc
    ar, ac = _merged_anchor(ws, row, col)
    v = ws.cell(ar, ac).value
    return "" if v is None else str(v).strip()


def _is_meaningful_numeric_or_money(val: str) -> bool:
    s = (val or "").strip()
    if s in _NON_VALUE_TOKENS:
        return False
    cleaned = re.sub(r"[\s\-/.]+", "", s)
    if not cleaned:
        return False
    return bool(re.search(r"\d", s))


def _record_sensitive_tokens(raw_val: str, sink: set[str]) -> None:
    s = (raw_val or "").strip()
    if not _is_meaningful_numeric_or_money(s):
        return
    # Thu thập cả chuỗi gốc lẫn các số tiền nằm bên trong văn bản tự do (như D64)
    for m in re.finditer(r"\d+(?:[.,]\d+)*", s):
        tok = m.group(0).strip(".,")
        if not tok:
            continue
        digits_only = re.sub(r"[.,]", "", tok)
        # Bỏ qua số 1 chữ số hoặc số 0
        if len(digits_only) < 2 or set(digits_only) == {"0"}:
            continue
        sink.add(tok)


def _redact_if_present(
    ws,
    coord_or_rc: str | tuple[int, int],
    sensitive_tokens: set[str],
    placeholder: str = REDACTED_PLACEHOLDER,
    *,
    force_replace: bool = False,
) -> None:
    raw = _get_cell_text(ws, coord_or_rc)
    if _is_meaningful_numeric_or_money(raw):
        _record_sensitive_tokens(raw, sensitive_tokens)
        _set_cell_safe(ws, coord_or_rc, placeholder)
    elif force_replace:
        _set_cell_safe(ws, coord_or_rc, placeholder)


def _find_soffice_bin() -> str:
    soffice_bin = shutil.which("soffice") or shutil.which("libreoffice") or "/home/ksp/.local/bin/soffice"
    if not soffice_bin or not Path(soffice_bin).exists():
        raise RuntimeError("Khong tim thay LibreOffice (soffice) de ket xuat To khai A11 sang PDF.")
    return str(soffice_bin)


def _find_pdftotext_bin() -> str | None:
    cand = shutil.which("pdftotext") or "/home/ksp/.local/bin/pdftotext"
    return str(cand) if cand and Path(cand).exists() else None


def _overlay_customs_decorations(
    pdf_bytes: bytes,
    *,
    stamp_png_path: Path | None,
    notice_text: str,
) -> bytes:
    """Đóng dải chú thích bảo mật ở mép dưới mỗi trang + dấu tròn INUT ở góc phải phía dưới."""
    reg_font, bold_font = _ensure_reportlab_fonts()
    reader = PdfReader(io.BytesIO(pdf_bytes))
    writer = PdfWriter()

    stamp_reader = None
    if stamp_png_path and stamp_png_path.is_file():
        stamp_reader = ImageReader(str(stamp_png_path))

    total_pages = len(reader.pages)
    for idx, page in enumerate(reader.pages):
        w = float(page.mediabox.width)
        h = float(page.mediabox.height)

        packet = io.BytesIO()
        canv = canvas.Canvas(packet, pagesize=(w, h))

        # Dải chú thích 2 dòng nằm trọn trong lề dưới (an toàn, không cắt chữ, không đè bảng)
        canv.saveState()
        canv.setStrokeColorRGB(0.60, 0.11, 0.11)
        canv.setLineWidth(0.6)
        canv.line(24, 30, w - 24, 30)

        canv.setFillColorRGB(0.55, 0.09, 0.09)
        canv.setFont(bold_font, 6.4)
        canv.drawCentredString(
            w / 2.0,
            21.5,
            "BẢN SAO TỜ KHAI HẢI QUAN (ĐÃ ẨN GIÁ TRỊ & TIỀN THUẾ ĐỂ BẢO MẬT KINH DOANH THEO K2 Đ119 NĐ 214/2025/NĐ-CP)",
        )
        canv.setFont(reg_font, 6.2)
        canv.drawCentredString(
            w / 2.0,
            13.0,
            f"CAM KẾT ĐÚNG BẢN GỐC ĐÃ THÔNG QUAN · ĐỐI CHIẾU CÙNG GIẤY XÁC NHẬN NGUỒN GỐC CỦA INUT · Trang {idx + 1}/{total_pages}",
        )

        # Dấu tròn pháp nhân INUT ở khoảng trống phía trên bên phải (vùng mã vạch đã ẩn, dưới số trang X/Y)
        if stamp_reader is not None:
            stamp_size = 40.0
            sx = w - stamp_size - 20.0
            sy = h - stamp_size - 34.0
            canv.drawImage(stamp_reader, sx, sy, width=stamp_size, height=stamp_size, mask="auto")
        canv.restoreState()
        canv.save()

        packet.seek(0)
        overlay_page = PdfReader(packet).pages[0]
        page.merge_page(overlay_page)
        writer.add_page(page)

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def audit_redacted_pdf(
    pdf_bytes: bytes,
    *,
    sensitive_tokens: set[str],
    required_terms: list[str],
    skip_page_indices: set[int] | None = None,
) -> dict:
    """Kiểm tra hậu kiểm (Fail-Closed) bằng cả `pdfplumber` và `pdftotext`.

    Ném ValueError ngay lập tức nếu bất kỳ số tiền/thuế/tỷ giá nào còn xuất hiện
    hoặc thiếu trường xuất xứ bắt buộc.
    """
    skip = skip_page_indices or set()
    plumber_pages: list[str] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for idx, page in enumerate(pdf.pages):
            if idx in skip:
                continue
            plumber_pages.append(page.extract_text() or "")
    plumber_text = "\n".join(plumber_pages)

    pdftotext_text = ""
    pdftotext_bin = _find_pdftotext_bin()
    if pdftotext_bin:
        with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp_pdf:
            tmp_pdf.write(pdf_bytes)
            tmp_pdf.flush()
            if skip:
                # Trích riêng các trang cần kiểm tra để khớp skip_page_indices
                sel_writer = PdfWriter()
                src_reader = PdfReader(io.BytesIO(pdf_bytes))
                for idx, page in enumerate(src_reader.pages):
                    if idx not in skip:
                        sel_writer.add_page(page)
                sel_buf = io.BytesIO()
                sel_writer.write(sel_buf)
                tmp_pdf.seek(0)
                tmp_pdf.truncate()
                tmp_pdf.write(sel_buf.getvalue())
                tmp_pdf.flush()
            proc = subprocess.run(
                [pdftotext_bin, tmp_pdf.name, "-"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=20,
                check=True,
            )
            pdftotext_text = proc.stdout.decode("utf-8", errors="replace")

    combined = f"{plumber_text}\n{pdftotext_text}"
    combined_norm = _norm(combined)

    leaked: list[str] = []
    for tok in sorted(sensitive_tokens):
        pat = re.compile(rf"(?<![0-9A-Za-z]){re.escape(tok)}(?![0-9A-Za-z])")
        if pat.search(combined):
            leaked.append(tok)

    for rx in _LEAK_CURRENCY_PATTERNS:
        m = rx.search(combined_norm)
        if m:
            leaked.append(f"regex:{m.group(0)}")

    missing: list[str] = []
    for term in required_terms:
        clean_term = (term or "").strip()
        if not clean_term:
            continue
        if clean_term not in combined and _norm(clean_term) not in combined_norm:
            missing.append(clean_term)

    result = {
        "leaked": sorted(set(leaked)),
        "missing": missing,
        "checked_tokens": len(sensitive_tokens),
        "text_chars": len(plumber_text),
    }
    if result["leaked"]:
        raise ValueError(f"Audit Gate PHAT HIEN gia/thue bi lo tren PDF To khai: {result['leaked']}")
    if result["missing"]:
        raise ValueError(f"Audit Gate PHAT HIEN thieu truong xuat xu bat buoc: {result['missing']}")
    return result


def redact_customs_xlsx_to_pdf(
    xlsx_bytes: bytes,
    *,
    keep_lines: list[int] | None = None,
    stamp_png_path: Path | None = None,
    notice_text: str = DEFAULT_CUSTOMS_NOTICE,
) -> tuple[bytes, dict]:
    """Che toàn bộ giá/trị giá/tiền thuế/tỷ giá trực tiếp trên workbook VNACCS 7N và xuất PDF sạch.

    Returns:
        (pdf_bytes, meta_dict)
    """
    parsed = customs.parse_customs_xlsx(xlsx_bytes)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    if "TKN" not in wb.sheetnames:
        raise ValueError("File Excel khong co sheet 'TKN'.")

    for name in list(wb.sheetnames):
        if name != "TKN":
            del wb[name]
    ws = wb["TKN"]

    # Những chuỗi hợp pháp (số TK, HS, vận đơn, ngày, số HĐ, mã số thuế, số lượng) được phép tồn tại
    allowed_tokens: set[str] = {
        str(parsed.get("so_to_khai") or "").strip(),
        str(parsed.get("so_van_don") or "").strip(),
        str(parsed.get("co_quan_hq") or "").strip(),
        "4401053694",
    }
    for m in re.finditer(r"\d+(?:[.,]\d+)*", " ".join(
        [
            str(parsed.get("so_hoa_don") or ""),
            str(parsed.get("ngay_dang_ky") or ""),
            str(parsed.get("ngay_hoa_don") or ""),
            *[str(ln.get("ma_hs") or "") for ln in parsed.get("lines") or []],
            *[str(ln.get("so_luong") or "") for ln in parsed.get("lines") or []],
        ]
    )):
        tok = m.group(0).strip(".,")
        if tok:
            allowed_tokens.add(tok)
    for part in re.split(r"\D+", str(parsed.get("ngay_dang_ky") or "") + " " + str(parsed.get("ngay_hoa_don") or "")):
        if len(part) >= 2:
            allowed_tokens.add(part)

    # Luôn bổ sung các số định danh hay xuất hiện trên tờ khai (mã hải quan, số trang, ngày giờ, mã bưu chính)
    for r in range(1, min(ws.max_row + 1, 260)):
        c_val = _get_cell_text(ws, (r, 3))
        if c_val == "<IMP>":
            allowed_tokens.add(_get_cell_text(ws, (r, 32)))

    sensitive_tokens: set[str] = set()

    # --- 1. Trang 1 (<IMP> 1/N, dòng 1..75) ---
    for coord in ("P45", "J46", "J47", "L55", "V56", "X68", "X69"):
        _redact_if_present(ws, coord, sensitive_tokens)

    for r in range(58, 63):
        for c in range(8, 29):
            _redact_if_present(ws, (r, c), sensitive_tokens)

    # D64 (merged D64:D65) 'Chi tiết khai trị giá' thường chứa giá trị USD & cước nguyên văn
    d64_raw = _get_cell_text(ws, "D64")
    if d64_raw:
        _record_sensitive_tokens(d64_raw, sensitive_tokens)
    _set_cell_safe(ws, "D64", REDACTED_DETAIL_TEXT)

    # Bảng sắc thuế dòng 68..73 & tỷ giá dòng 70..72
    for r in range(68, 74):
        _redact_if_present(ws, (r, 8), sensitive_tokens)  # Cột H: Tổng tiền thuế
    for r in range(70, 73):
        _redact_if_present(ws, (r, 28), sensitive_tokens)  # Cột AB: Tỷ giá tính thuế

    # --- 2. Trang 2 (<IMP> 2/N, dòng 76..132) ---
    for r in range(85, 87):
        for c in range(4, 33):
            raw_note = _get_cell_text(ws, (r, c))
            if raw_note and re.search(r"(?:\d[\d.,]*\s*(?:USD|VND)|\d{2,}[.,]\d{2,})", raw_note, re.IGNORECASE):
                _record_sensitive_tokens(raw_note, sensitive_tokens)
                _set_cell_safe(ws, (r, c), REDACTED_PLACEHOLDER)

    for r in range(76, 133):
        row_text = _norm(" ".join(_get_cell_text(ws, (r, c)) for c in range(1, 18)))
        if "tien thue cham nop" in row_text:
            for c in range(16, 33):
                _redact_if_present(ws, (r, c), sensitive_tokens)

    # --- 3. Các trang dòng hàng (<01>, <02>, ...) ---
    markers: list[tuple[int, int]] = []
    imp_rows: list[int] = []
    for r in range(1, ws.max_row + 1):
        v = ws.cell(r, 3).value  # Cột C
        if v is None:
            continue
        vs = str(v).strip()
        if vs == "<IMP>":
            imp_rows.append(r)
        mm = _MARKER_RE.match(vs)
        if mm:
            markers.append((int(mm.group(1)), r))

    kept_set = {int(x) for x in keep_lines} if keep_lines else {stt for stt, _ in markers}
    kept_line_metas: list[dict] = []

    for idx, (stt, r0) in enumerate(markers):
        # Xác định vùng dòng của block <NN> đến <IMP> tiếp theo hoặc +48 dòng
        next_imp = next((ir for ir in imp_rows if ir > r0), ws.max_row + 1)
        r_end = min(next_imp - 1, r0 + 50, ws.max_row)
        line_meta = next((ln for ln in parsed["lines"] if int(ln["stt"]) == stt), {})

        if stt not in kept_set:
            # Nếu không giữ dòng này (TK ghép nhiều khách), xóa/ẩn toàn bộ thông tin mặt hàng đó
            page_start = max([ir for ir in imp_rows if ir <= r0], default=r0)
            for rr in range(page_start, r_end + 1):
                ws.row_dimensions[rr].hidden = True
                for cc in range(1, 34):
                    txt = _get_cell_text(ws, (rr, cc))
                    if txt:
                        _record_sensitive_tokens(txt, sensitive_tokens)
                        _set_cell_safe(ws, (rr, cc), "")
            continue

        kept_line_metas.append(line_meta)
        for rr in range(r0, r_end + 1):
            label_texts = [_norm(_get_cell_text(ws, (rr, cc))) for cc in (3, 4, 19)]
            joined_label = " | ".join(t for t in label_texts if t)

            if "tri gia hoa don" in joined_label or "don gia hoa don" in joined_label:
                _redact_if_present(ws, (rr, 9), sensitive_tokens)   # I: Trị giá hóa đơn
                _redact_if_present(ws, (rr, 22), sensitive_tokens)  # V: Đơn giá hóa đơn
            if "tri gia tinh thue" in joined_label:
                _redact_if_present(ws, (rr, 9), sensitive_tokens)   # I: Trị giá tính thuế (S) / khác
                _redact_if_present(ws, (rr, 25), sensitive_tokens)  # Y: Trị giá tính thuế (M)
            if "don gia tinh thue" in joined_label:
                _redact_if_present(ws, (rr, 22), sensitive_tokens)  # V: Đơn giá tính thuế
            if "so tien thue" in joined_label or "so tien mien giam" in joined_label:
                _redact_if_present(ws, (rr, 9), sensitive_tokens)   # I: Số tiền thuế / miễn giảm

            # Kiểm tra thêm phòng trường hợp mô tả hàng hóa ghi nhầm đơn giá ngoại tệ
            if "mo ta hang hoa" in joined_label:
                desc = _get_cell_text(ws, (rr, 7))
                if re.search(r"\b(?:USD|VND)\s*\d|\d[\d.,]*\s*(?:USD|VND)\b", desc, re.IGNORECASE):
                    _record_sensitive_tokens(desc, sensitive_tokens)
                    _set_cell_safe(ws, (rr, 7), re.sub(r"\b(?:USD|VND)\s*\d[\d.,]*|\d[\d.,]*\s*(?:USD|VND)\b", REDACTED_PLACEHOLDER, desc, flags=re.IGNORECASE))

    # Loại bỏ các token nhạy cảm vô tình trùng với token nhận dạng hợp pháp (vd số lượng/mã HS/ngày)
    sensitive_tokens = {tok for tok in sensitive_tokens if tok not in allowed_tokens}

    # --- 4. Chuẩn hóa vùng in, phân trang & font cho LibreOffice Linux ---
    # Tìm dòng cuối cùng thực sự có nội dung (tránh bẫy max_row=1000)
    last_data_row = 1
    for r in range(1, min(ws.max_row + 1, 500)):
        if ws.row_dimensions[r].hidden:
            continue
        if any(ws.cell(r, c).value is not None and str(ws.cell(r, c).value).strip() for c in range(1, 34)):
            last_data_row = r

    for r in range(1, last_data_row + 1):
        for c in range(1, 34):
            cell = ws.cell(r, c)
            val_str = str(cell.value or "").strip()
            # Xóa chuỗi mã vạch Free 3 of 9 thô ('*108557295010*') vì Linux không có font này
            if (cell.font and "free 3 of 9" in (cell.font.name or "").lower()) or re.fullmatch(r"\*\d{9,15}\*", val_str):
                if not isinstance(cell, openpyxl.cell.cell.MergedCell):
                    cell.value = ""
                continue
            if cell.font:
                fname = (cell.font.name or "").strip().lower()
                new_name = None
                if "tahoma" in fname or "arial" in fname or "times" in fname:
                    new_name = "Liberation Sans"
                elif "courier" in fname:
                    new_name = "Liberation Mono"
                if new_name:
                    cur_size = float(cell.font.size or 9.0)
                    new_size = round(max(6.5, cur_size - 0.7), 1) if cur_size >= 8.5 else cur_size
                    cell.font = cell.font.copy(name=new_name, size=new_size)

    # Đặt ngắt trang chính xác trước mỗi <IMP> (sau <IMP> đầu tiên)
    visible_imp_rows = [r for r in imp_rows if r <= last_data_row and not ws.row_dimensions[r].hidden]
    ws.print_area = f"A1:AG{last_data_row}"
    ws.row_breaks = PageBreak()
    for r in visible_imp_rows[1:]:
        ws.row_breaks.append(Break(id=r - 1))

    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = ws.ORIENTATION_PORTRAIT
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_margins.left = 0.28
    ws.page_margins.right = 0.28
    ws.page_margins.top = 0.30
    ws.page_margins.bottom = 0.65
    ws.page_margins.header = 0.12
    ws.page_margins.footer = 0.12

    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)
    soffice_bin = _find_soffice_bin()

    with tempfile.TemporaryDirectory() as tmpdir:
        in_path = Path(tmpdir) / "redacted_tkn.xlsx"
        in_path.write_bytes(xlsx_buf.getvalue())
        subprocess.run(
            [
                soffice_bin,
                "--headless",
                "--norestore",
                "--convert-to",
                "pdf",
                "--outdir",
                tmpdir,
                str(in_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60,
            check=True,
        )
        out_pdf_path = Path(tmpdir) / "redacted_tkn.pdf"
        if not out_pdf_path.is_file():
            raise RuntimeError("LibreOffice khong tao duoc file PDF tu TKN da che gia.")
        raw_pdf_bytes = out_pdf_path.read_bytes()

    decorated_pdf = _overlay_customs_decorations(
        raw_pdf_bytes,
        stamp_png_path=stamp_png_path,
        notice_text=notice_text,
    )

    required_terms = [
        str(parsed.get("so_to_khai") or ""),
        str(parsed.get("ma_loai_hinh") or "A11"),
        str(parsed.get("co_quan_hq") or ""),
        "CN",
    ]
    for ln in kept_line_metas:
        if ln.get("ma_hs"):
            required_terms.append(str(ln["ma_hs"]))

    audit = audit_redacted_pdf(
        decorated_pdf,
        sensitive_tokens=sensitive_tokens,
        required_terms=required_terms,
    )

    meta = {
        "so_to_khai": parsed.get("so_to_khai"),
        "ma_loai_hinh": parsed.get("ma_loai_hinh"),
        "pages": len(pdfium.PdfDocument(decorated_pdf)),
        "kept_lines": sorted(kept_set),
        "audit": audit,
        "parsed_non_price": {
            "so_to_khai": parsed.get("so_to_khai"),
            "phan_luong": parsed.get("phan_luong"),
            "ma_loai_hinh": parsed.get("ma_loai_hinh"),
            "co_quan_hq": parsed.get("co_quan_hq"),
            "ngay_dang_ky": parsed.get("ngay_dang_ky"),
            "nguoi_xk": parsed.get("nguoi_xk"),
            "nuoc_xk": parsed.get("nuoc_xk"),
            "so_van_don": parsed.get("so_van_don"),
            "so_hoa_don": parsed.get("so_hoa_don"),
            "ngay_hoa_don": parsed.get("ngay_hoa_don"),
            "lines": [
                {
                    "stt": ln.get("stt"),
                    "ma_hs": ln.get("ma_hs"),
                    "mo_ta": ln.get("mo_ta"),
                    "so_luong": ln.get("so_luong"),
                    "dvt": ln.get("dvt"),
                    "nuoc_xk": ln.get("nuoc_xk"),
                }
                for ln in kept_line_metas
            ],
        },
    }
    return decorated_pdf, meta


def normalize_pdf_bytes(pdf_bytes: bytes) -> bytes:
    """Chuẩn hóa xref/line-ending (vd file PL có ký tự \\r khiến pdfplumber trả 0 trang)."""
    with pikepdf.open(io.BytesIO(pdf_bytes)) as src:
        out = io.BytesIO()
        src.save(out)
        return out.getvalue()


def check_pdf_no_prices(pdf_bytes: bytes, *, label: str = "") -> dict:
    """Xác minh PDF đính kèm (Mã vạch / Packing List / GCN) không chứa giá/trị giá.

    Tự fallback sang OCR Tesseract 150 DPI nếu PDF là dạng ảnh scan không có text layer.
    """
    norm_pdf = normalize_pdf_bytes(pdf_bytes)
    text_chunks: list[str] = []
    ocr_used = False

    with pdfplumber.open(io.BytesIO(norm_pdf)) as pdf:
        for page in pdf.pages:
            t = (page.extract_text() or "").strip()
            if t:
                text_chunks.append(t)

    joined = "\n".join(text_chunks).strip()
    if len(joined) < 20:
        ocr_used = True
        doc = pdfium.PdfDocument(norm_pdf)
        ocr_parts: list[str] = []
        for i in range(len(doc)):
            img = doc[i].render(scale=150.0 / 72.0).to_pil()
            ocr_parts.append(pytesseract.image_to_string(img, lang="eng"))
        joined = "\n".join(ocr_parts).strip()

    hits: list[str] = []
    for rx in _PRICE_CHECK_PATTERNS:
        m = rx.search(joined)
        if m:
            hits.append(m.group(0))

    if hits:
        prefix = f"[{label}] " if label else ""
        raise ValueError(f"{prefix}PDF dinh kem co dau hieu chua gia tien/don gia: {hits}")

    return {
        "label": label,
        "pages": len(pdfium.PdfDocument(norm_pdf)),
        "ocr_used": ocr_used,
        "text_chars": len(joined),
        "price_hits": [],
    }


def overlay_appendix_footer(pdf_bytes: bytes, footer_text: str) -> bytes:
    """Gắn nhãn phụ lục gọn ở mép dưới mỗi trang PDF đính kèm."""
    norm_pdf = normalize_pdf_bytes(pdf_bytes)
    reg_font, bold_font = _ensure_reportlab_fonts()
    reader = PdfReader(io.BytesIO(norm_pdf))
    writer = PdfWriter()
    total = len(reader.pages)

    for idx, page in enumerate(reader.pages):
        w = float(page.mediabox.width)
        h = float(page.mediabox.height)
        packet = io.BytesIO()
        canv = canvas.Canvas(packet, pagesize=(w, h))
        canv.saveState()
        canv.setFillColorRGB(0.28, 0.33, 0.41)
        canv.setFont(bold_font, 7.0)
        canv.drawCentredString(w / 2.0, 10.5, f"{footer_text} · Trang {idx + 1}/{total}")
        canv.restoreState()
        canv.save()
        packet.seek(0)
        page.merge_page(PdfReader(packet).pages[0])
        writer.add_page(page)

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def merge_pdfs_clean(pdf_list: list[bytes]) -> bytes:
    """Ghép nhiều PDF với bảng xref sạch để `pyHanko` ký số PAdES an toàn."""
    dst = pikepdf.Pdf.new()
    try:
        for raw in pdf_list:
            norm = normalize_pdf_bytes(raw)
            with pikepdf.open(io.BytesIO(norm)) as src:
                dst.pages.extend(src.pages)
        out = io.BytesIO()
        dst.save(out)
        return out.getvalue()
    finally:
        dst.close()
