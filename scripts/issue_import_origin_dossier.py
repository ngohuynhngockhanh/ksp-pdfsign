#!/usr/bin/env python3
"""Cấp và ký số Hồ sơ Xác nhận Nguồn gốc Xuất xứ Hàng hóa Nhập khẩu (kèm Tờ khai A11 che giá).

Quy trình chuẩn (phù hợp Luật QLNT, NĐ 214/2025/NĐ-CP K2 Đ119, NĐ 30/2020/NĐ-CP):
  1. Đối chiếu HĐĐT (iHOADON XML), BBBG đã ký số và Tờ khai Hải quan nhập khẩu A11.
  2. Che toàn bộ chỉ tiêu giá trị, đơn giá, tiền thuế, tỷ giá và D64 ('Chi tiết khai trị giá')
     ngay trên Excel VNACCS 7N gốc -> xuất PDF vector và chạy Audit Gate (0 giá trị bị lộ).
  3. Ghép 1 tệp PDF hợp nhất ký số WIN-CA đúng mốc /M của BBBG:
     - Trang 1: Giấy xác nhận nguồn gốc xuất xứ & Bảng đối chiếu Tờ khai Hải quan
     - Phụ lục 1: Bản sao Tờ khai A11 đã ẩn giá (đóng dấu tròn + ghi chú bảo mật)
     - Phụ lục 2: Bảng kê Mã vạch Hải quan thông quan (MaVach_*.pdf, kiểm tra 0 giá)
     - Phụ lục 3+: Phiếu đóng gói Packing List / Tài liệu kỹ thuật không chứa giá (nếu có)
  4. Lưu vào Kho hồ sơ KSP (doc_type='xuat_xu_nhap_khau'), đồng bộ NAS, tạo link 365 ngày,
     gửi ảnh xem trước + link qua Telegram (hoặc email khách khi được duyệt).
"""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import html
import io
import json
import os
from pathlib import Path
import re
import secrets
import smtplib
import sys
import unicodedata
import xml.etree.ElementTree as ET

ROOT_DIR = Path(__file__).resolve().parent.parent
VENV_PYTHON = ROOT_DIR / "backend" / ".venv" / "bin" / "python3"
if VENV_PYTHON.exists() and sys.executable != str(VENV_PYTHON):
    os.execv(str(VENV_PYTHON), [str(VENV_PYTHON)] + sys.argv)

import pdfplumber  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402
from pyhanko.pdf_utils.images import PdfImage  # noqa: E402
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter  # noqa: E402
from pyhanko.pdf_utils.layout import AxisAlignment, InnerScaling, SimpleBoxLayoutRule  # noqa: E402
from pyhanko.pdf_utils.reader import PdfFileReader  # noqa: E402
from pyhanko.sign import fields, signers  # noqa: E402
from pyhanko.stamp import TextStampStyle  # noqa: E402
from sqlalchemy import desc, func, select  # noqa: E402

sys.path.insert(0, str(ROOT_DIR / "backend"))

from app import (  # noqa: E402
    appearance,
    bbbg,
    crypto,
    customs_redaction,
    nas,
    signing,
    storage,
    telegram,
    token_backend,
    verify,
)
from app.config import get_settings  # noqa: E402
from app.db import (  # noqa: E402
    AuditLog,
    Customer,
    Document,
    IhoadonInvoice,
    InvCustomsDecl,
    InvCustomsDriveDocument,
    InvCustomsLine,
    Share,
    TelegramConnection,
    get_session,
    init_db,
)
from app.schemas import AgentTarget, Rect, SignRequest  # noqa: E402

VN_TZ = timezone(timedelta(hours=7))

_CUSTOMS_OFFICE_LABELS = {
    "HQCPNHCM": "HQCPNHCM – Hải quan Chuyển phát nhanh (Chi cục HQ khu vực XV)",
}

_COUNTRY_LABELS = {
    "CN": "Trung Quốc (CN)",
}

_MODEL_RE = re.compile(r"\b([A-Z]{2,}[A-Z0-9]*(?:-[A-Z0-9]+)+)\b")


class TimedPdfSigner(signers.PdfSigner):
    """PdfSigner cho phép ghim system_time đúng thời điểm ký BBBG."""

    def __init__(self, *args, custom_system_time: datetime | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.custom_system_time = custom_system_time

    def init_signing_session(self, pdf_out, existing_fields_only=False):
        sess = super().init_signing_session(pdf_out, existing_fields_only=existing_fields_only)
        if self.custom_system_time is not None:
            sess.system_time = self.custom_system_time
        return sess


def _norm_text(s: str) -> str:
    raw = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    return re.sub(r"\s+", " ", "".join(c for c in raw if unicodedata.category(c) != "Mn")).strip()


def _iso_to_vn_date(iso_str: str) -> str:
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", (iso_str or "").strip())
    if not m:
        return (iso_str or "").strip()
    return f"{m.group(3).zfill(2)}/{m.group(2).zfill(2)}/{m.group(1)}"


def _iso_to_date_dict(iso_str: str) -> dict | None:
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", (iso_str or "").strip())
    if not m:
        return None
    return {"day": int(m.group(3)), "month": int(m.group(2)), "year": int(m.group(1))}


def _parse_pdf_date(raw_m: object) -> datetime | None:
    s = str(raw_m or "").strip()
    m = re.match(r"^D:(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})([+-])(\d{2})'?(\d{2})?", s)
    if not m:
        return None
    yr, mo, dy, hr, mn, sc, sign, zh, zm = m.groups()
    offset_min = int(zh) * 60 + int(zm or 0)
    if sign == "-":
        offset_min = -offset_min
    tz = timezone(timedelta(minutes=offset_min))
    return datetime(int(yr), int(mo), int(dy), int(hr), int(mn), int(sc), tzinfo=tz).astimezone(VN_TZ)


def _parse_cli_datetime(s: str) -> datetime:
    val = (s or "").strip()
    if val.endswith("Z"):
        val = val[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(val)
        return dt.replace(tzinfo=VN_TZ) if dt.tzinfo is None else dt.astimezone(VN_TZ)
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y %H:%M:%S", "%H:%M:%S %d/%m/%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(val, fmt).replace(tzinfo=VN_TZ)
        except ValueError:
            continue
    raise ValueError(f"Khong parse duoc thoi gian ky: {s}")


def _resolve_token_pin(settings) -> str:
    pin = (getattr(settings, "token_pin", "") or os.environ.get("TOKEN_PIN", "")).strip()
    if pin:
        return pin
    env_file = ROOT_DIR / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("TOKEN_PIN="):
                pin = line.split("=", 1)[1].strip().strip('"').strip("'")
                if pin:
                    return pin
    raise RuntimeError("Thieu TOKEN_PIN trong settings/.env hoac bien moi truong.")


def _parse_invoice_xml(xml_bytes: bytes) -> dict:
    root = ET.fromstring(xml_bytes)
    nlap = (root.findtext(".//NLap") or "").strip()
    signing_times = [el.text.strip() for el in root.findall(".//SigningTime") if el.text and el.text.strip()]
    items: list[dict] = []
    for hhd in root.findall(".//HHDVu"):
        name = (hhd.findtext("THHDVu") or "").strip()
        unit = (hhd.findtext("DVTinh") or "Cái").strip() or "Cái"
        qty_raw = (hhd.findtext("SLuong") or "1").strip()
        try:
            qty = float(qty_raw)
        except ValueError:
            qty = 1.0
        if name:
            items.append({"name": name, "unit": unit, "qty": qty})
    return {"nlap": nlap, "signing_times": signing_times, "items": items}


def _find_bbbg_for_invoice(
    db,
    customer_id: int | None,
    inv_no: str,
    inv_series: str,
    bbbg_doc_pk: int | None,
    bbbg_pdf: str | None,
) -> tuple[bytes, str]:
    if bbbg_pdf:
        p = Path(bbbg_pdf)
        if not p.is_file():
            raise FileNotFoundError(f"Khong tim thay file BBBG: {bbbg_pdf}")
        return p.read_bytes(), p.name

    if bbbg_doc_pk:
        doc = db.get(Document, bbbg_doc_pk)
        if not doc:
            raise FileNotFoundError(f"Khong tim thay Document BBBG #{bbbg_doc_pk}")
        data, _ = storage.read_doc_any(doc.doc_id)
        return data, doc.filename

    inv_num_clean = str(int(inv_no)) if inv_no.isdigit() else inv_no.strip()
    patterns = [
        f"so_{inv_num_clean}_",
        f"so {inv_num_clean} ",
        f"hd {inv_num_clean}/",
        f"hd {inv_num_clean} ",
        f"hd{inv_num_clean}_",
        f"hd{inv_num_clean}.",
    ]
    if customer_id:
        docs = db.scalars(
            select(Document)
            .where(Document.customer_id == customer_id, Document.doc_type == "bbbg")
            .order_by(desc(Document.signed), desc(Document.id))
        ).all()
        for doc in docs:
            hay = _norm_text(f"{doc.filename} {doc.note}")
            if any(p.replace("_", " ") in hay or p in doc.filename.lower() for p in patterns):
                data, _ = storage.read_doc_any(doc.doc_id)
                return data, doc.filename

    drive_docs = db.scalars(
        select(InvCustomsDriveDocument)
        .where(InvCustomsDriveDocument.doc_id != "")
        .order_by(desc(InvCustomsDriveDocument.id))
    ).all()
    for ddoc in drive_docs:
        low = ddoc.name.lower()
        if ("bbbg" in low or "ban_giao" in low) and (f"hd{inv_num_clean}" in low or f"so_{inv_num_clean}" in low):
            data, _ = storage.read_doc_any(ddoc.doc_id)
            return data, ddoc.name

    raise FileNotFoundError(f"Khong tim thay BBBG cho hoa don {inv_no}/{inv_series}")


def _extract_bbbg_metadata(pdf_bytes: bytes) -> dict:
    so_bb = ""
    dai_dien = ""
    chuc_vu = ""
    try:
        doc = pdfium.PdfDocument(pdf_bytes)
        txt = doc[0].get_textpage().get_text_range() if len(doc) else ""
        m_so = re.search(r"Số:\s*([^\s\r\n]+)", txt)
        if m_so:
            so_bb = m_so.group(1).strip()
        ben_b_idx = txt.find("Bên B")
        sub = txt[ben_b_idx:] if ben_b_idx != -1 else txt
        m_rep = re.search(r"Đại diện:\s*([^\r\n]+)", sub)
        if m_rep:
            line = m_rep.group(1).strip()
            if "Chức vụ:" in line:
                left, right = line.split("Chức vụ:", 1)
                dai_dien = left.strip()
                chuc_vu = right.strip()
            else:
                dai_dien = line
    except Exception:
        pass

    sign_dt: datetime | None = None
    try:
        reader = PdfFileReader(io.BytesIO(pdf_bytes), strict=False)
        for sig in reader.embedded_signatures:
            dt = _parse_pdf_date(sig.sig_object.get("/M"))
            if dt is not None:
                sign_dt = dt
                break
    except Exception:
        pass

    return {
        "bbbg_no": so_bb,
        "dai_dien": dai_dien,
        "chuc_vu": chuc_vu,
        "sign_dt": sign_dt,
    }


def _extract_model(text: str) -> str:
    raw = text or ""
    m_explicit = re.search(r"(?i)\bmodel\s*[:=]\s*([A-Z0-9][A-Z0-9._-]+)", raw)
    if m_explicit:
        return m_explicit.group(1).upper().rstrip(".,;:")
    for cand in _MODEL_RE.findall(raw.upper()):
        if cand not in {"NON-CONTACT", "HS-CODE"}:
            return cand
    return ""


def _reconcile_lines(inv_items: list[dict], customs_lines: list[dict], keep_lines: list[int] | None) -> list[dict]:
    """Đối chiếu từng dòng hàng giữ lại trên Tờ khai Hải quan A11 với dòng hàng hóa đơn bán ra.

    Lưu ý: Một hóa đơn có thể bán thêm các mặt hàng khác (vd camera, thiết bị iNut tự SX)
    không nằm trên tờ khai A11 đang xác nhận; nên đối chiếu theo từng dòng tờ khai -> hóa đơn.
    """
    kept_set = set(keep_lines) if keep_lines else {int(ln["stt"]) for ln in customs_lines}
    scoped_customs = [ln for ln in customs_lines if int(ln["stt"]) in kept_set]
    if not scoped_customs:
        raise ValueError("Khong co dong hang nao tren To khai khop --keep-lines.")

    matched: list[dict] = []
    for ln in scoped_customs:
        ln_desc = ln.get("mo_ta") or ""
        ln_model = _extract_model(ln_desc)
        ln_tokens = set(_norm_text(ln_desc).split())

        best_inv = None
        best_score = -1
        for inv_it in inv_items:
            inv_name = inv_it["name"]
            inv_model = _extract_model(inv_name)
            if ln_model and inv_model and ln_model == inv_model:
                best_inv = inv_it
                best_score = 1000
                break
            score = len(ln_tokens & set(_norm_text(inv_name).split()))
            if score > best_score:
                best_score = score
                best_inv = inv_it

        if best_inv is None or best_score < 4:
            raise ValueError(f"Khong tim thay dong hang tren hoa don khop voi dong TK #{ln['stt']} ('{ln_desc}').")

        customs_qty = float(ln.get("so_luong") or 0)
        sold_qty = float(best_inv.get("qty") or 0)
        if sold_qty <= 0 or sold_qty > customs_qty:
            raise ValueError(
                f"So luong ban ra ({sold_qty:g}) khong hop le so voi To khai ({customs_qty:g}) cho '{best_inv['name']}'."
            )

        matched.append(
            {
                "stt_tk": int(ln["stt"]),
                "name": best_inv["name"],
                "model": ln_model or _extract_model(best_inv["name"]),
                "ma_hs": ln.get("ma_hs") or "",
                "origin": (ln.get("nuoc_xk") or "CN").strip() or "CN",
                "unit": best_inv.get("unit") or ln.get("dvt") or "Cái",
                "customs_qty": customs_qty,
                "sold_qty": sold_qty,
                "status": "Mới 100%",
            }
        )

    return matched


def _find_drive_attachments(db, decl: InvCustomsDecl, decl_parsed: dict) -> tuple[tuple[bytes, str] | None, tuple[bytes, str] | None]:
    """Tìm Mã vạch HQ và Packing List cùng lô hàng với tờ khai trong Drive."""
    decl_drive = db.scalar(
        select(InvCustomsDriveDocument).where(InvCustomsDriveDocument.doc_id == decl.doc_id)
    )
    if decl_drive is None:
        # Một số tờ khai được đồng bộ lại doc_id riêng trong inv_customs_decls nên không trùng doc_id Drive.
        # Tìm theo kind='customs_declaration' & số tờ khai, ưu tiên thư mục con (folder_id lớn hơn) chứa đủ PL/Mã vạch.
        decl_drive = db.scalar(
            select(InvCustomsDriveDocument)
            .where(
                InvCustomsDriveDocument.kind == "customs_declaration",
                InvCustomsDriveDocument.name.contains(decl.so_to_khai),
            )
            .order_by(desc(InvCustomsDriveDocument.folder_id), InvCustomsDriveDocument.id)
        )
    folder_id = decl_drive.folder_id if decl_drive else None

    candidates: list[InvCustomsDriveDocument] = []
    if folder_id:
        candidates = list(
            db.scalars(
                select(InvCustomsDriveDocument)
                .where(
                    InvCustomsDriveDocument.folder_id == folder_id,
                    InvCustomsDriveDocument.doc_id != "",
                )
                .order_by(InvCustomsDriveDocument.id)
            ).all()
        )
    else:
        candidates = list(
            db.scalars(
                select(InvCustomsDriveDocument)
                .where(
                    InvCustomsDriveDocument.doc_id != "",
                    InvCustomsDriveDocument.name.contains(decl.so_to_khai),
                )
                .order_by(InvCustomsDriveDocument.id)
            ).all()
        )

    barcode_doc: tuple[bytes, str] | None = None
    for ddoc in candidates:
        low = ddoc.name.lower()
        if (ddoc.kind == "barcode" or "mavach" in low or f"mv_{decl.so_to_khai}" in low) and decl.so_to_khai in ddoc.name:
            data, _ = storage.read_doc_any(ddoc.doc_id)
            barcode_doc = (data, ddoc.name)
            break

    if not barcode_doc:
        # Fallback tìm toàn bộ Drive nếu MaVach nằm ở folder khác
        global_mv = db.scalars(
            select(InvCustomsDriveDocument)
            .where(
                InvCustomsDriveDocument.doc_id != "",
                InvCustomsDriveDocument.name.contains(decl.so_to_khai),
            )
        ).all()
        for ddoc in global_mv:
            low = ddoc.name.lower()
            if ddoc.kind == "barcode" or "mavach" in low or f"mv_{decl.so_to_khai}" in low:
                data, _ = storage.read_doc_any(ddoc.doc_id)
                barcode_doc = (data, ddoc.name)
                break

    # Tìm Packing List sạch giá trong cùng thư mục tờ khai
    inv_token = re.sub(r"^[A-Z]\s*-\s*", "", str(decl_parsed.get("so_hoa_don") or decl.so_hoa_don or "")).strip()
    inv_suffix = inv_token.replace("PI-", "").replace("CI-", "").strip()

    pl_candidates = [d for d in candidates if d.kind == "pl" or "packing list" in d.name.lower() or "pl-" in d.name.lower()]
    # Ưu tiên file khớp số hóa đơn/PI của tờ khai trước
    pl_candidates.sort(key=lambda d: (0 if (inv_suffix and inv_suffix.lower() in d.name.lower()) else 1, d.id))

    pl_doc: tuple[bytes, str] | None = None
    for ddoc in pl_candidates:
        if not ddoc.name.lower().endswith(".pdf") and ddoc.mime_type != "application/pdf":
            continue
        data, _ = storage.read_doc_any(ddoc.doc_id)
        try:
            customs_redaction.check_pdf_no_prices(data, label=ddoc.name)
            pl_doc = (data, ddoc.name)
            break
        except ValueError:
            # Nếu PL gộp chung giá hoặc lỗi OCR giá thì bỏ qua, không đưa file có giá vào hồ sơ
            continue

    return barcode_doc, pl_doc


def _extract_thong_quan_date(barcode_pdf: bytes | None, fallback_iso: str) -> str:
    if barcode_pdf:
        try:
            with pdfplumber.open(io.BytesIO(customs_redaction.normalize_pdf_bytes(barcode_pdf))) as pdf:
                txt = "\n".join(p.extract_text() or "" for p in pdf.pages)
            m = re.search(r"Ngày\s+tờ\s+khai:\s*(\d{2}/\d{2}/\d{4})", txt)
            if m:
                return m.group(1)
        except Exception:
            pass
    return _iso_to_vn_date(fallback_iso)


def _detect_right_pades_box(pdf_bytes: bytes) -> Rect:
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        page = pdf.pages[0]
        w = float(page.width)
        h = float(page.height)
        words = page.extract_words()

        rep_words = [
            wd for wd in words
            if float(wd["x0"]) > w * 0.45 and any(k in wd["text"].upper() for k in ("NGÔ", "HUỲNH", "NGỌC", "KHÁNH"))
        ]

        if rep_words:
            rep_bottom = max(float(wd["bottom"]) for wd in rep_words)
            col_center = (min(float(wd["x0"]) for wd in rep_words) + max(float(wd["x1"]) for wd in rep_words)) / 2.0
            box_w = 212.0
            x1 = max(310.0, min(col_center - box_w / 2.0, 558.0 - box_w))
            x2 = x1 + box_w
            y_top = h - rep_bottom - 5.0
            y_bot = y_top - 62.0

            footer_words = [
                wd for wd in words
                if float(wd["top"]) > rep_bottom and any(k in wd["text"].lower() for k in ("tài", "liệu", "phát", "hành"))
            ]
            if footer_words:
                footer_top = min(float(wd["top"]) for wd in footer_words)
                min_y_bot = h - footer_top + 4.0
                if y_bot < min_y_bot:
                    y_bot = min_y_bot
                    if y_top - y_bot < 48.0:
                        y_top = min(h - rep_bottom - 3.0, y_bot + 54.0)

            return Rect(page=0, x1=round(x1, 1), y1=round(y_bot, 1), x2=round(x2, 1), y2=round(y_top, 1))

    return Rect(page=0, x1=325.0, y1=82.0, x2=537.0, y2=144.0)


def _pick_winca_cert(settings, requested_cert_id: str | None) -> str:
    certs = token_backend.list_certs(settings, settings.agent_default_ip, settings.agent_admin_password)
    if requested_cert_id:
        return requested_cert_id.strip()
    now_iso = datetime.now(VN_TZ).strftime("%Y-%m-%dT%H:%M:%S")
    winca = [
        c for c in certs
        if "WINCA" in (c.issuer or "").upper() and (not c.valid_to or c.valid_to > now_iso)
    ]
    if winca:
        return winca[0].id
    valid = [c for c in certs if not c.valid_to or c.valid_to > now_iso]
    if valid:
        return valid[0].id
    raise RuntimeError("Khong tim thay chung thu so hop le tren USB Token.")


def _sign_dossier_pdf(
    settings,
    raw_pdf: bytes,
    sign_dt: datetime,
    reason: str,
    location: str,
    requested_cert_id: str | None,
) -> tuple[bytes, str]:
    pin = _resolve_token_pin(settings)
    cert_id = _pick_winca_cert(settings, requested_cert_id)
    chain = token_backend.get_cert_chain(settings, settings.agent_default_ip, settings.agent_admin_password, cert_id)
    signing_cert, registry = signing._build_cert_registry(chain)

    rect = _detect_right_pades_box(raw_pdf)
    signer_org = settings.bbbg_company or "CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT"
    req_obj = SignRequest(
        doc_id="import_origin_dossier",
        rect=rect,
        cert_id=cert_id,
        agent=AgentTarget(
            ip=settings.agent_default_ip,
            admin_password=settings.agent_admin_password,
            pin=pin,
        ),
        reason=reason,
        location=location,
        signer_name=signer_org,
        doc_type="xuat_xu_nhap_khau",
    )

    external_signer = signing.ExternalTokenSigner(settings, req_obj, signing_cert, registry)
    field_name = signing._next_field_name(raw_pdf)
    mst = signing._subject_mst(signing_cert) or settings.bbbg_mst or "4401053694"
    x1, y1, x2, y2 = rect.as_box()
    ts_str = sign_dt.astimezone(VN_TZ).strftime("%H:%M:%S %d/%m/%Y")

    stamp_img = appearance.render_signature(
        settings,
        x2 - x1,
        y2 - y1,
        signer_org,
        mst=mst,
        reason=reason,
        location=location,
        ts=ts_str,
    )
    stamp_style = TextStampStyle(
        stamp_text="",
        border_width=0,
        background=PdfImage(stamp_img),
        background_opacity=1.0,
        background_layout=SimpleBoxLayoutRule(
            x_align=AxisAlignment.ALIGN_MID,
            y_align=AxisAlignment.ALIGN_MID,
            inner_content_scaling=InnerScaling.STRETCH_FILL,
        ),
    )
    sig_meta = signers.PdfSignatureMetadata(
        field_name=field_name,
        name=signer_org,
        reason=reason,
        location=location,
        subfilter=fields.SigSeedSubFilter.PADES,
        embed_validation_info=False,
    )
    new_field = fields.SigFieldSpec(
        sig_field_name=field_name,
        on_page=rect.page,
        box=rect.as_box(),
    )
    pdf_signer = TimedPdfSigner(
        sig_meta,
        signer=external_signer,
        stamp_style=stamp_style,
        timestamper=None,
        new_field_spec=new_field,
        custom_system_time=sign_dt.astimezone(VN_TZ),
    )
    writer = IncrementalPdfFileWriter(io.BytesIO(raw_pdf))
    out = io.BytesIO()
    pdf_signer.sign_pdf(
        writer,
        existing_fields_only=False,
        output=out,
        appearance_text_params={"signer": signer_org},
    )
    return out.getvalue(), signer_org


def _render_all_previews_png(pdf_bytes: bytes, dpi: int = 200) -> list[bytes]:
    doc = pdfium.PdfDocument(pdf_bytes)
    if hasattr(doc, "init_forms"):
        doc.init_forms()
    out: list[bytes] = []
    for i in range(len(doc)):
        pil_img = doc[i].render(scale=dpi / 72.0, may_draw_forms=True).to_pil()
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        out.append(buf.getvalue())
    return out


def _slug_filename(inv_no: str, inv_series: str, decl_no: str, customer_name: str, signed: bool) -> str:
    raw = _norm_text(customer_name)
    short = "IOT" if "iot" in raw else re.sub(r"[^a-z0-9]+", "_", raw)[:24].strip("_").upper()
    inv_clean = str(int(inv_no)) if inv_no.isdigit() else inv_no
    suffix = "_signed" if signed else ""
    return f"Ho_So_Xac_Nhan_Xuat_Xu_So_{inv_clean}_{inv_series}_TK_{decl_no}_{short}{suffix}.pdf"


def _extract_dossier_summary_from_pdf(pdf_bytes: bytes) -> dict:
    info = {
        "certificate_no": "",
        "reference": "",
        "decl_no": "",
        "customer_name": "",
        "customer_mst": "",
        "customer_address": "",
        "customer_rep": "",
        "pages": 1,
    }
    try:
        doc = pdfium.PdfDocument(pdf_bytes)
        info["pages"] = len(doc)
        txt = doc[0].get_textpage().get_text_range() if len(doc) else ""
    except Exception:
        return info

    if m := re.search(r"Số:\s*([^\s\r\n]+)", txt):
        info["certificate_no"] = m.group(1).strip()
    if m := re.search(r"Căn cứ:\s*([^\r\n]+)", txt):
        info["reference"] = m.group(1).strip()
    if m := re.search(r"Số Tờ khai HQ\s+(\d+)", txt):
        info["decl_no"] = m.group(1).strip()
    if m := re.search(r"Tên đơn vị\s+([^\r\n]+)", txt):
        info["customer_name"] = m.group(1).strip()
    if m := re.search(r"Địa chỉ\s+([^\r\n]+)", txt[txt.find("ĐƠN VỊ NHẬN"):] if "ĐƠN VỊ NHẬN" in txt else ""):
        info["customer_address"] = m.group(1).strip()
    if m := re.search(r"Mã số thuế\s+(\S+)\s+Đại diện\s+([^\r\n]+)", txt):
        info["customer_mst"] = m.group(1).strip()
        info["customer_rep"] = m.group(2).strip()
    return info


def _build_doc_email_entry(settings, db, doc_pk: int) -> dict:
    doc = db.get(Document, doc_pk)
    if not doc:
        raise SystemExit(f"Khong tim thay Document #{doc_pk} trong ksp.db.")
    pdf_bytes, _ = storage.read_doc_any(doc.doc_id)
    summary = _extract_dossier_summary_from_pdf(pdf_bytes)
    customer = db.get(Customer, doc.customer_id) if doc.customer_id else None
    share = db.scalar(select(Share).where(Share.document_id == doc.id).order_by(desc(Share.id)))
    share_url = f"{settings.public_base_url.rstrip('/')}/s/{share.token}" if share else ""

    sign_dt_str = ""
    try:
        reader = PdfFileReader(io.BytesIO(pdf_bytes), strict=False)
        for sig in reader.embedded_signatures:
            dt = _parse_pdf_date(sig.sig_object.get("/M"))
            if dt is not None:
                sign_dt_str = dt.astimezone(VN_TZ).strftime("%H:%M:%S %d/%m/%Y")
                break
    except Exception:
        pass
    if not sign_dt_str and doc.signed_upload_at:
        sign_dt_str = doc.signed_upload_at.replace(tzinfo=timezone.utc).astimezone(VN_TZ).strftime("%H:%M:%S %d/%m/%Y")

    return {
        "document_pk": doc.id,
        "filename": doc.filename,
        "pdf_bytes": pdf_bytes,
        "pages": summary["pages"],
        "share_url": share_url,
        "certificate_no": summary["certificate_no"] or f"DOC-{doc.id}",
        "reference": summary["reference"],
        "decl_no": summary["decl_no"],
        "sign_time": sign_dt_str,
        "note": doc.note or "",
        "customer_name": customer.name if customer else summary["customer_name"],
        "customer_mst": customer.tax_code if customer else summary["customer_mst"],
        "customer_address": customer.address if customer else summary["customer_address"],
        "customer_email": (customer.email or "").strip() if customer else "",
        "customer_rep": summary["customer_rep"],
    }


def _send_dossiers_email(
    settings,
    db,
    docs_info: list[dict],
    *,
    to_email: str,
    cc_emails: list[str],
    subject: str = "",
    ben_b_rep: str = "",
    ben_b_title: str = "",
) -> dict:
    smtp_host = (settings.smtp_host or "").strip()
    smtp_port = int(settings.smtp_port or 587)
    smtp_user = (settings.smtp_username or "").strip()
    smtp_pw = (settings.smtp_password or "").strip()
    if smtp_pw.startswith("enc:"):
        smtp_pw = crypto.decrypt(smtp_pw)
    if not (smtp_host and smtp_user and smtp_pw):
        raise RuntimeError("Thieu cau hinh SMTP trong KSP.")

    to_clean = (to_email or "").strip()
    if not to_clean:
        raise ValueError("Thieu dia chi email nguoi nhan (--email-to).")
    cc_clean = [c.strip() for c in cc_emails if c.strip() and c.strip().lower() != to_clean.lower()]

    first = docs_info[0]
    cust_name = first.get("customer_name") or "Quý Công ty"
    cust_mst = first.get("customer_mst") or ""
    cust_addr = first.get("customer_address") or ""
    rep_display = (
        f"{ben_b_rep} – {ben_b_title}".strip(" –")
        if ben_b_rep
        else (first.get("customer_rep") or "Quý Lãnh đạo & Bộ phận Kỹ thuật")
    )

    sender_name = settings.bbbg_company or "CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT"
    sender_addr = settings.bbbg_address or "161 Trường Chinh, Phường Tuy Hòa, Tỉnh Đắk Lắk, Việt Nam"
    sender_mst = settings.bbbg_mst or "4401053694"
    sender_phone = settings.bbbg_phone or "0972768491"
    from_email = (settings.smtp_from or smtp_user).strip()
    reply_to = (settings.dntt_email or "khanhnhn@inut.vn").strip()

    if not subject.strip():
        cert_nos = ", ".join(d["certificate_no"] for d in docs_info)
        subject = f"[INUT JSC] Hồ sơ Xác nhận nguồn gốc xuất xứ & Tờ khai HQ ({cert_nos}) – {cust_name}"

    plain_lines = [
        f"Kính gửi: {rep_display} – {cust_name},",
        "",
        f"{sender_name} xin trân trọng gửi tới Quý Công ty Bộ hồ sơ Xác nhận nguồn gốc xuất xứ hàng hóa nhập khẩu (kèm Bản sao Tờ khai Hải quan A11 đã ẩn giá theo K2 Đ119 NĐ 214/2025/NĐ-CP, Bảng kê Mã vạch thông quan và Chứng từ đóng gói), đã ký số điện tử WIN-CA:",
        "",
    ]
    rows_html = []
    att_html = []
    for idx, d in enumerate(docs_info, start=1):
        plain_lines.extend(
            [
                f"{idx}. Văn bản số {d['certificate_no']} — Tờ khai HQ {d['decl_no']} ({d['pages']} trang)",
                f"   - Căn cứ: {d['reference'] or d['note']}",
                f"   - Ký số WIN-CA mốc BBBG: {d['sign_time']}",
                f"   - File đính kèm: {d['filename']}",
                f"   - Xem & thẩm định chữ ký số trực tuyến: {d['share_url']}",
                "",
            ]
        )
        rows_html.append(
            f"<tr>"
            f"<td style='text-align:center'><b>{idx}</b></td>"
            f"<td><b>{html.escape(d['certificate_no'])}</b><br><span style='font-size:12px;color:#475569'>{html.escape(d['reference'])}</span></td>"
            f"<td>Tờ khai A11 số <b>{html.escape(d['decl_no'])}</b> ({d['pages']} trang)</td>"
            f"<td>{html.escape(d['sign_time'])}</td>"
            f"<td><a href='{html.escape(d['share_url'])}' target='_blank'>Xem &amp; Tải bản ký số</a></td>"
            f"</tr>"
        )
        att_html.append(
            f"<li><code>{html.escape(d['filename'])}</code> ({len(d['pdf_bytes']) // 1024} KB · {d['pages']} trang — Ký số WIN-CA)</li>"
        )

    plain_lines.extend(
        [
            "Trân trọng cảm ơn sự hợp tác của Quý Công ty!",
            f"{sender_name} · Đại diện: Ông Ngô Huỳnh Ngọc Khánh – Giám đốc · Hotline: {sender_phone} · Email: {reply_to}",
        ]
    )

    html_body = f"""<!DOCTYPE html>
<html lang="vi">
<head><meta charset="utf-8"><style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; font-size: 14px; line-height: 1.6; color: #1e293b; margin: 0; padding: 16px; background: #f8fafc; }}
  .wrap {{ max-width: 760px; margin: 0 auto; background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 26px; }}
  .head {{ border-bottom: 2px solid #0b6e69; padding-bottom: 12px; margin-bottom: 16px; }}
  .co {{ font-size: 15.5px; font-weight: 700; color: #0b3d3a; text-transform: uppercase; }}
  .sub {{ font-size: 12px; color: #64748b; margin-top: 2px; }}
  table.tbl {{ width: 100%; border-collapse: collapse; margin: 14px 0; font-size: 13px; }}
  table.tbl th, table.tbl td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; vertical-align: top; }}
  table.tbl th {{ background: #e6f4f2; color: #0b3d3a; font-weight: 700; }}
  .box {{ background: #f8fafc; border: 1px solid #e2e8f0; border-left: 4px solid #0b6e69; border-radius: 4px; padding: 12px 14px; margin: 14px 0; font-size: 13px; }}
  .footer {{ margin-top: 22px; border-top: 1px solid #e2e8f0; padding-top: 12px; font-size: 12px; color: #64748b; }}
  a {{ color: #0052cc; font-weight: 600; }}
</style></head>
<body><div class="wrap">
  <div class="head"><div class="co">{html.escape(sender_name)}</div>
  <div class="sub">Trụ sở: {html.escape(sender_addr)} · MST: {html.escape(sender_mst)} · Hotline: {html.escape(sender_phone)}</div></div>
  <p><b>Kính gửi:</b> {html.escape(rep_display)} – <b>{html.escape(cust_name)}</b>{f" (MST: <code>{html.escape(cust_mst)}</code>)" if cust_mst else ""}</p>
  {f"<p style='font-size:13px;color:#475569;margin-top:-8px'>Địa chỉ: {html.escape(cust_addr)}</p>" if cust_addr else ""}
  <p>INUT xin trân trọng gửi tới Quý Công ty Bộ <b>Hồ sơ Xác nhận nguồn gốc xuất xứ hàng hóa nhập khẩu</b> (đã ẩn giá nhập theo Khoản 2 Điều 119 Nghị định 214/2025/NĐ-CP và ký số WIN-CA):</p>
  <table class="tbl"><thead><tr><th>STT</th><th>Số văn bản &amp; Căn cứ</th><th>Tờ khai HQ</th><th>Mốc ký số</th><th>Trực tuyến</th></tr></thead>
  <tbody>{"".join(rows_html)}</tbody></table>
  <div class="box"><b>Tệp PDF đính kèm:</b><ul style="margin:6px 0 0;padding-left:18px">{"".join(att_html)}</ul></div>
  <p>Mọi hỗ trợ xin liên hệ: Ông Ngô Huỳnh Ngọc Khánh – Giám đốc | Hotline: {html.escape(sender_phone)} | Email: <a href="mailto:{html.escape(reply_to)}">{html.escape(reply_to)}</a></p>
  <div class="footer"><b>{html.escape(sender_name)}</b><br>{html.escape(sender_addr)} · MST: {html.escape(sender_mst)}</div>
</div></body></html>"""

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f'"{sender_name}" <{from_email}>'
    msg["To"] = to_clean
    if cc_clean:
        msg["Cc"] = ", ".join(cc_clean)
    msg["Reply-To"] = reply_to
    msg.set_content("\n".join(plain_lines))
    msg.add_alternative(html_body, subtype="html")
    for d in docs_info:
        msg.add_attachment(d["pdf_bytes"], maintype="application", subtype="pdf", filename=d["filename"])

    with smtplib.SMTP(smtp_host, smtp_port, timeout=120) as client:
        client.ehlo()
        client.starttls()
        client.ehlo()
        client.login(smtp_user, smtp_pw)
        client.send_message(msg, to_addrs=[to_clean] + cc_clean)

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(
        AuditLog(
            ts=now_utc,
            username="admin",
            role="admin",
            ip="127.0.0.1",
            action="mail_send",
            target=to_clean,
            detail=f"{subject[:120]} [cc={','.join(cc_clean)}] [{len(docs_info)} pdf]",
        )
    )
    db.commit()

    return {
        "ok": True,
        "to": to_clean,
        "cc": cc_clean,
        "subject": subject,
        "attachments": [d["filename"] for d in docs_info],
        "share_urls": [d["share_url"] for d in docs_info],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Cấp và ký số Hồ sơ Xác nhận Nguồn gốc Xuất xứ Hàng hóa Nhập khẩu (kèm TK A11 che giá)"
    )
    parser.add_argument("--invoice-no", default="", help="Số hóa đơn bán ra (vd: 35)")
    parser.add_argument("--invoice-series", default="C26TPK", help="Ký hiệu hóa đơn (mặc định: C26TPK)")
    parser.add_argument("--declaration-no", default="", help="Số tờ khai hải quan A11 (vd: 108557295010)")
    parser.add_argument("--keep-lines", default="", help="Các STT dòng hàng trên TK cần giữ lại (vd: 1,2)")
    parser.add_argument("--certificate-no", default="", help="Số văn bản (mặc định: <inv_no>/<year>/XNXX-INUT)")
    parser.add_argument("--filename", default="", help="Tên file PDF đầu ra")
    parser.add_argument("--bbbg-doc-pk", type=int, default=0, help="Document ID BBBG chỉ định")
    parser.add_argument("--bbbg-pdf", default="", help="Đường dẫn PDF BBBG chỉ định")
    parser.add_argument("--sign-time", default="", help="Ghi đè thời gian ký BBBG ISO-8601")
    parser.add_argument("--no-barcode", action="store_true", help="Không đính kèm Bảng kê Mã vạch HQ")
    parser.add_argument("--no-pl", action="store_true", help="Không đính kèm Packing List")
    parser.add_argument("--extra-pdf", action="append", default=[], help="Đường dẫn PDF bổ sung ('<path>' hoặc '<path>::<nhãn hiển thị>')")
    parser.add_argument("--no-sign", action="store_true", help="Không ký số WIN-CA")
    parser.add_argument("--no-wet-stamp", action="store_true", help="Không nhúng dấu tròn + chữ ký tươi ở trang bìa")
    parser.add_argument("--stamp-customs", action="store_true", help="Đóng thêm dấu tròn INUT lên từng trang tờ khai (mặc định tắt, chỉ đóng 1 dấu ở trang bìa + ký số)")
    parser.add_argument("--cert-id", default="", help="Cert ID WIN-CA trên USB Token")
    parser.add_argument("--noi-lap", default="Đắk Lắk", help="Nơi lập trên văn bản")
    parser.add_argument("--location", default="Tuy Hòa, Đắk Lắk", help="Location trên chữ ký số")
    parser.add_argument("--inspector-name", default="Bộ phận XNK – INUT", help="Tên người/bộ phận kiểm tra bên trái")
    parser.add_argument("--replace-doc-pk", type=int, default=0, help="Ghi đè bản Document có sẵn giữ nguyên share token")
    parser.add_argument("--share-days", type=int, default=365, help="Số ngày hiệu lực link chia sẻ")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ xuất thử và audit, không ghi DB/NAS/Telegram/Email")
    parser.add_argument("--out-pdf", default="", help="Ghi PDF ra đường dẫn cục bộ")
    parser.add_argument("--preview-dir", default="", help="Thư mục lưu PNG 200 DPI từng trang để inspect")
    parser.add_argument("--send-telegram", action="store_true", help="Gửi ảnh xem trước & link lên Telegram")
    parser.add_argument("--telegram-chat-id", default="", help="Chat ID Telegram tùy chọn")
    parser.add_argument("--send-email", action="store_true", help="Gửi email hồ sơ tới khách hàng")
    parser.add_argument("--send-email-only", action="store_true", help="Chỉ gửi email cho các --doc-pks đã phát hành")
    parser.add_argument("--doc-pks", default="", help="Danh sách Document PK để gửi lại email")
    parser.add_argument("--email-to", default="", help="Email người nhận")
    parser.add_argument("--email-cc", default="khanhnhn@inut.vn", help="Email CC (cách nhau dấu phẩy)")
    parser.add_argument("--email-subject", default="", help="Tiêu đề email tùy chọn")
    args = parser.parse_args()

    settings = get_settings()
    init_db()

    with closing(next(get_session())) as db:
        if args.send_email_only:
            pk_tokens = [int(x.strip()) for x in re.split(r"[\s,;]+", args.doc_pks or "") if x.strip()]
            if not pk_tokens:
                raise SystemExit("Can truyen --doc-pks khi dung --send-email-only.")
            docs_info = [_build_doc_email_entry(settings, db, pk) for pk in pk_tokens]
            to_email = args.email_to.strip() or docs_info[0].get("customer_email", "")
            cc_list = [c.strip() for c in (args.email_cc or "").split(",") if c.strip()]
            email_res = _send_dossiers_email(
                settings, db, docs_info, to_email=to_email, cc_emails=cc_list, subject=args.email_subject
            )
            print(json.dumps({"send_email_only": True, "email": email_res}, ensure_ascii=False, indent=2))
            return 0

        if not args.invoice_no or not args.declaration_no:
            raise SystemExit("Can truyen --invoice-no va --declaration-no.")

        inv_no_raw = args.invoice_no.strip()
        inv_series = args.invoice_series.strip()
        inv_candidates = [inv_no_raw]
        if inv_no_raw.isdigit():
            n = int(inv_no_raw)
            inv_candidates = [str(n), f"{n:07d}", f"{n:08d}", inv_no_raw]

        inv = db.scalar(
            select(IhoadonInvoice)
            .where(
                IhoadonInvoice.invoice_series == inv_series,
                IhoadonInvoice.invoice_number.in_(inv_candidates),
            )
            .order_by(desc(IhoadonInvoice.id))
        )
        if not inv:
            raise SystemExit(f"Khong tim thay hoa don {inv_no_raw}/{inv_series}.")

        xml_bytes, _ = storage.read_doc_any(inv.xml_doc_id)
        inv_parsed = _parse_invoice_xml(xml_bytes)

        customer = db.get(Customer, inv.customer_id) if inv.customer_id else None
        cust_name = customer.name if customer else inv.buyer_name
        cust_addr = customer.address if customer else ""
        cust_mst = customer.tax_code if customer else (inv.buyer_tax_code or "")

        decl = db.scalar(
            select(InvCustomsDecl).where(InvCustomsDecl.so_to_khai == args.declaration_no.strip())
        )
        if not decl:
            raise SystemExit(f"Khong tim thay To khai {args.declaration_no} trong inv_customs_decls.")
        decl_lines = db.scalars(
            select(InvCustomsLine).where(InvCustomsLine.decl_id == decl.id).order_by(InvCustomsLine.stt)
        ).all()
        customs_lines_dicts = [
            {
                "stt": ln.stt,
                "ma_hs": ln.ma_hs,
                "mo_ta": ln.mo_ta,
                "so_luong": ln.so_luong,
                "dvt": ln.dvt,
                "nuoc_xk": decl.nuoc_xk or "CN",
            }
            for ln in decl_lines
        ]

        keep_lines = [int(x.strip()) for x in re.split(r"[\s,;]+", args.keep_lines or "") if x.strip()]
        reconciled_items = _reconcile_lines(inv_parsed["items"], customs_lines_dicts, keep_lines or None)

        bbbg_bytes, bbbg_filename = _find_bbbg_for_invoice(
            db,
            inv.customer_id,
            inv.invoice_number,
            inv.invoice_series,
            args.bbbg_doc_pk or None,
            args.bbbg_pdf or None,
        )
        bbbg_meta = _extract_bbbg_metadata(bbbg_bytes)
        bbbg_no = bbbg_meta["bbbg_no"] or f"{inv.invoice_number}/2026/BBBG-INUT"
        ben_b_rep = bbbg_meta["dai_dien"]
        ben_b_title = bbbg_meta["chuc_vu"]
        if not ben_b_rep or "dai dien ben nhan" in _norm_text(ben_b_rep):
            contact_raw = (customer.contact or "").strip() if customer else ""
            if "–" in contact_raw or "-" in contact_raw:
                parts = re.split(r"\s*[–-]\s*", contact_raw, maxsplit=1)
                ben_b_rep = parts[0].strip()
                if len(parts) > 1 and not ben_b_title:
                    ben_b_title = re.sub(r"\s*\([^)]*\)\s*$", "", parts[1]).strip()
            elif contact_raw:
                ben_b_rep = contact_raw
        ben_b_rep = ben_b_rep or "Ông Vũ Văn Thắng"
        ben_b_title = ben_b_title or "Giám đốc"

        if args.sign_time:
            sign_dt = _parse_cli_datetime(args.sign_time)
        elif bbbg_meta["sign_dt"] is not None:
            sign_dt = bbbg_meta["sign_dt"]
        elif inv_parsed["signing_times"]:
            sign_dt = _parse_cli_datetime(inv_parsed["signing_times"][0])
        else:
            raise RuntimeError("Khong xac dinh duoc thoi diem ky so BBBG.")

        inv_iso_date = inv.invoice_date or inv_parsed["nlap"]
        inv_date_dict = _iso_to_date_dict(inv_iso_date) or {"day": sign_dt.day, "month": sign_dt.month, "year": sign_dt.year}
        inv_date_vn = _iso_to_vn_date(inv_iso_date)
        cert_no = args.certificate_no.strip() or f"{inv.invoice_number}/{inv_date_dict['year']}/XNXX-INUT"

        # 1. Đọc & True-Redaction Excel Tờ khai A11 (mặc định không đóng dấu lặp trên tờ khai, chỉ đóng 1 dấu ở trang bìa)
        xlsx_bytes, _ = storage.read_doc_any(decl.doc_id)
        stamp_path = settings.data_path / "stamp_assets" / "inut_con_dau_tron.png"
        redacted_decl_pdf, redact_meta = customs_redaction.redact_customs_xlsx_to_pdf(
            xlsx_bytes,
            keep_lines=keep_lines or None,
            stamp_png_path=stamp_path if (args.stamp_customs and not args.no_wet_stamp) else None,
        )

        # 2. Tìm & kiểm tra không giá các phụ lục (Mã vạch + Packing List + extra PDFs)
        barcode_doc, pl_doc = _find_drive_attachments(db, decl, redact_meta["parsed_non_price"])
        appendices_meta: list[dict] = [
            {
                "code": "Phụ lục 1",
                "title": f"Bản sao Tờ khai Hải quan {decl.ma_loai_hinh} số {decl.so_to_khai} (đã ẩn giá trị & tiền thuế)",
                "pages": redact_meta["pages"],
            }
        ]
        appendix_pdfs: list[bytes] = [redacted_decl_pdf]
        price_checks: list[dict] = []

        next_idx = 2
        if not args.no_barcode and barcode_doc:
            mv_bytes, mv_name = barcode_doc
            mv_chk = customs_redaction.check_pdf_no_prices(mv_bytes, label=mv_name)
            price_checks.append(mv_chk)
            mv_stamped = customs_redaction.overlay_appendix_footer(
                mv_bytes, f"Phụ lục {next_idx} — Bảng kê Mã vạch Hải quan thông quan ({decl.so_to_khai})"
            )
            appendix_pdfs.append(mv_stamped)
            appendices_meta.append(
                {
                    "code": f"Phụ lục {next_idx}",
                    "title": f"Bảng kê Mã vạch Hải quan thông quan ({mv_name})",
                    "pages": mv_chk["pages"],
                }
            )
            next_idx += 1

        if not args.no_pl and pl_doc:
            pl_bytes, pl_name = pl_doc
            pl_chk = customs_redaction.check_pdf_no_prices(pl_bytes, label=pl_name)
            price_checks.append(pl_chk)
            pl_stamped = customs_redaction.overlay_appendix_footer(
                pl_bytes, f"Phụ lục {next_idx} — Phiếu đóng gói ({pl_name})"
            )
            appendix_pdfs.append(pl_stamped)
            appendices_meta.append(
                {
                    "code": f"Phụ lục {next_idx}",
                    "title": f"Phiếu đóng gói Packing List ({pl_name})",
                    "pages": pl_chk["pages"],
                }
            )
            next_idx += 1

        for extra_str in args.extra_pdf:
            if "::" in extra_str:
                path_str, display_label = extra_str.split("::", 1)
                ep = Path(path_str.strip())
                display_label = display_label.strip() or ep.name
            else:
                ep = Path(extra_str)
                display_label = ep.name
            if not ep.is_file():
                raise FileNotFoundError(f"Khong tim thay extra PDF: {ep}")
            eb = ep.read_bytes()
            echk = customs_redaction.check_pdf_no_prices(eb, label=display_label)
            price_checks.append(echk)
            e_stamped = customs_redaction.overlay_appendix_footer(eb, f"Phụ lục {next_idx} — {display_label}")
            appendix_pdfs.append(e_stamped)
            appendices_meta.append(
                {
                    "code": f"Phụ lục {next_idx}",
                    "title": display_label,
                    "pages": echk["pages"],
                }
            )
            next_idx += 1

        total_pages = 1 + sum(a["pages"] for a in appendices_meta)
        tq_date_vn = _extract_thong_quan_date(barcode_doc[0] if barcode_doc else None, decl.ngay_dang_ky)

        # 3. Sinh trang bìa Giấy xác nhận nguồn gốc xuất xứ (1 trang A4)
        clean_inv_ref = re.sub(r"^[A-Z]\s*-\s*", "", str(decl.so_hoa_don or "")).strip()
        cover_payload = {
            "certificate_no": cert_no,
            "invoice_ref": f"{inv.invoice_number}/{inv.invoice_series} ({inv_date_vn})",
            "bbbg_ref": f"BBBG số {bbbg_no}",
            "noi_lap": args.noi_lap,
            "ngay": inv_date_dict,
            "ben_b": {
                "name": cust_name,
                "address": cust_addr,
                "mst": cust_mst,
                "dai_dien": ben_b_rep,
                "chuc_vu": ben_b_title,
            },
            "decl": {
                "so_to_khai": decl.so_to_khai,
                "ma_loai_hinh": decl.ma_loai_hinh or "A11",
                "ngay_dang_ky_vn": _iso_to_vn_date(decl.ngay_dang_ky),
                "ngay_thong_quan_vn": tq_date_vn,
                "co_quan_hq": decl.co_quan_hq,
                "co_quan_hq_label": _CUSTOMS_OFFICE_LABELS.get(decl.co_quan_hq, decl.co_quan_hq),
                "nguoi_xk": decl.nguoi_xk,
                "nuoc_xx_label": _COUNTRY_LABELS.get((decl.nuoc_xk or "CN").upper(), decl.nuoc_xk or "CN"),
                "so_van_don": decl.so_van_don,
                "so_hoa_don": clean_inv_ref,
                "ngay_hoa_don_vn": _iso_to_vn_date(decl.ngay_hoa_don),
            },
            "items": reconciled_items,
            "appendices": appendices_meta,
            "total_pages": total_pages,
            "include_wet_stamp": not args.no_wet_stamp,
            "inspector_name": args.inspector_name,
        }
        cover_pdf = bbbg.render_import_origin_certificate(settings, cover_payload)
        if len(pdfium.PdfDocument(cover_pdf)) != 1:
            raise RuntimeError("Trang bia Giay xac nhan nguon goc vuot qua 1 trang A4 — can dieu chinh bo cuc.")

        # 4. Ghép bộ PDF & chạy Audit Gate lần 2 trên toàn bộ các trang tờ khai của PDF đã ghép
        merged_pdf = customs_redaction.merge_pdfs_clean([cover_pdf] + appendix_pdfs)
        if len(pdfium.PdfDocument(merged_pdf)) != total_pages:
            raise RuntimeError("Tong so trang sau khi ghep khong khop du kien.")

        # Kiểm tra không còn số tiền nhạy cảm nào trên các trang tờ khai (trang 2..1+customs_pages)
        skip_indices = {0} | set(range(1 + redact_meta["pages"], total_pages))
        # Chỉ chạy check regex currency trên trang tờ khai trong tệp đã ghép để defense-in-depth
        customs_redaction.audit_redacted_pdf(
            merged_pdf,
            sensitive_tokens=set(),
            required_terms=[decl.so_to_khai, decl.ma_loai_hinh or "A11", "CN"],
            skip_page_indices=skip_indices,
        )

        # 5. Ký số PAdES WIN-CA đè lên Trang 0 (bảo vệ toàn bộ tập hồ sơ nhiều trang)
        final_pdf = merged_pdf
        signer_label = settings.bbbg_rep
        verify_summary: list[dict] = []
        if not args.no_sign:
            reason = (
                f"Xác nhận nguồn gốc xuất xứ hàng nhập khẩu TK {decl.ma_loai_hinh} {decl.so_to_khai} "
                f"theo HĐ {inv.invoice_number}/{inv.invoice_series} & BBBG {bbbg_no}"
            )
            final_pdf, signer_label = _sign_dossier_pdf(
                settings,
                merged_pdf,
                sign_dt=sign_dt,
                reason=reason,
                location=args.location,
                requested_cert_id=args.cert_id.strip() or None,
            )
            vres = verify.verify_document(settings, final_pdf, "import_origin_check")
            if not vres.signatures:
                raise RuntimeError("Khong tim thay chu ky so trong PDF sau khi ky.")
            for sig in vres.signatures:
                verify_summary.append(
                    {
                        "field": sig.field_name,
                        "signer": sig.signer_name,
                        "intact": sig.intact,
                        "valid": sig.valid,
                        "trusted": sig.trusted,
                        "signing_time": sig.signing_time,
                    }
                )
                if not (sig.intact and sig.valid and sig.trusted):
                    raise RuntimeError(f"Chu ky so khong dat kiem dinh: {sig}")

        preview_pngs = _render_all_previews_png(final_pdf, dpi=200)
        if args.out_pdf:
            out_p = Path(args.out_pdf)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_bytes(final_pdf)
        if args.preview_dir:
            pdir = Path(args.preview_dir)
            pdir.mkdir(parents=True, exist_ok=True)
            for idx, png in enumerate(preview_pngs, start=1):
                (pdir / f"page_{idx:02d}.png").write_bytes(png)

        filename = args.filename.strip() or _slug_filename(
            inv.invoice_number, inv.invoice_series, decl.so_to_khai, cust_name, signed=not args.no_sign
        )
        result = {
            "dry_run": args.dry_run,
            "certificate_no": cert_no,
            "filename": filename,
            "customer": cust_name,
            "invoice": f"{inv.invoice_number}/{inv.invoice_series} ({inv_date_vn})",
            "bbbg": f"{bbbg_no} ({bbbg_filename})",
            "declaration_no": decl.so_to_khai,
            "sign_time_vn": sign_dt.astimezone(VN_TZ).strftime("%Y-%m-%d %H:%M:%S %z"),
            "pages": len(preview_pngs),
            "pdf_bytes": len(final_pdf),
            "customs_audit": redact_meta["audit"],
            "price_checks": price_checks,
            "appendices": appendices_meta,
            "items": reconciled_items,
            "signatures": verify_summary,
        }

        if not args.dry_run:
            saved_doc_id = storage.save_upload(final_pdf)
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            item_summary = ", ".join(f"{int(i['sold_qty'])}x {i['model'] or i['name']}" for i in reconciled_items)
            full_note = (
                f"Hồ sơ Xác nhận nguồn gốc xuất xứ ({cert_no}) · TK {decl.ma_loai_hinh} {decl.so_to_khai} (đã ẩn giá) · "
                f"HĐ {inv.invoice_number}/{inv.invoice_series} ({inv_date_vn}) · {item_summary} · "
                f"Ký số WIN-CA mốc {sign_dt.astimezone(VN_TZ).strftime('%d/%m/%Y %H:%M:%S')}"
            )
            signed_up_at = sign_dt.astimezone(timezone.utc).replace(tzinfo=None) if not args.no_sign else None
            share_days = max(1, int(args.share_days or 365))
            share_expires = now_utc + timedelta(days=share_days)

            if args.replace_doc_pk:
                doc = db.get(Document, args.replace_doc_pk)
                if not doc:
                    raise SystemExit(f"Khong tim thay Document #{args.replace_doc_pk}.")
                doc.doc_id = saved_doc_id
                doc.filename = filename
                doc.signer_name = signer_label
                doc.signed = not args.no_sign
                if customer:
                    doc.customer_id = customer.id
                doc.doc_type = "xuat_xu_nhap_khau"
                doc.note = full_note
                doc.signed_upload_id = saved_doc_id if not args.no_sign else ""
                doc.signed_upload_name = filename if not args.no_sign else ""
                doc.signed_upload_at = signed_up_at
                existing_share = db.scalar(
                    select(Share).where(Share.document_id == doc.id).order_by(desc(Share.id))
                )
                if existing_share:
                    share_token = existing_share.token
                    existing_share.expires_at = share_expires
                else:
                    share_token = secrets.token_urlsafe(16)
                    db.add(Share(token=share_token, document_id=doc.id, expires_at=share_expires, created_at=now_utc))
            else:
                doc = Document(
                    doc_id=saved_doc_id,
                    filename=filename,
                    signer_name=signer_label,
                    signed=not args.no_sign,
                    customer_id=customer.id if customer else None,
                    doc_type="xuat_xu_nhap_khau",
                    note=full_note,
                    created_at=now_utc,
                    signed_upload_id=saved_doc_id if not args.no_sign else "",
                    signed_upload_name=filename if not args.no_sign else "",
                    signed_upload_at=signed_up_at,
                )
                db.add(doc)
                db.flush()
                share_token = secrets.token_urlsafe(16)
                db.add(Share(token=share_token, document_id=doc.id, expires_at=share_expires, created_at=now_utc))

            db.add(
                AuditLog(
                    ts=now_utc,
                    username="admin",
                    role="admin",
                    ip="127.0.0.1",
                    action="import_origin_dossier_generate",
                    target=filename,
                    detail=f"{cust_name} · {cert_no} · TK {decl.so_to_khai} · {len(preview_pngs)} trang",
                )
            )
            db.commit()
            db.refresh(doc)

            nas_ok, nas_detail = nas.sync_document(settings, db, doc)
            share_url = f"{settings.public_base_url.rstrip('/')}/s/{share_token}"
            result.update(
                {
                    "document_pk": doc.id,
                    "doc_id": saved_doc_id,
                    "share_token": share_token,
                    "share_url": share_url,
                    "share_expires_at": share_expires.isoformat(),
                    "nas_ok": nas_ok,
                    "nas_detail": nas_detail,
                }
            )

            if args.send_telegram:
                chat_id = args.telegram_chat_id.strip()
                if not chat_id:
                    conn = db.scalar(
                        select(TelegramConnection)
                        .where(TelegramConnection.status == "active")
                        .order_by(TelegramConnection.id)
                    )
                    if not conn:
                        raise RuntimeError("Khong tim thay ket noi Telegram active trong DB.")
                    chat_id = conn.chat_id

                tg_client = telegram.TelegramClient(settings)
                caption_p1 = (
                    f"📄 Hồ sơ Xác nhận nguồn gốc xuất xứ {cert_no} ({len(preview_pngs)} trang)\n"
                    f"• Khách hàng: {cust_name} (MST: {cust_mst})\n"
                    f"• Hàng hóa: {item_summary}\n"
                    f"• Căn cứ: HĐ {inv.invoice_number}/{inv.invoice_series} ({inv_date_vn}) · TK {decl.ma_loai_hinh} {decl.so_to_khai}\n"
                    f"• Audit che giá A11: 0/{redact_meta['audit']['checked_tokens']} giá trị nhạy cảm bị lộ\n"
                    f"• Ký số WIN-CA mốc BBBG: {sign_dt.astimezone(VN_TZ).strftime('%d/%m/%Y %H:%M:%S')} (hợp lệ 100%)\n"
                    f"🔗 Xem & tải trọn bộ PDF ký số: {share_url}"
                )
                tg_ids: list[int] = []
                r1 = tg_client.send_photo(
                    chat_id,
                    preview_pngs[0],
                    filename=f"{cert_no.replace('/', '_')}_p1_cover.png",
                    caption=caption_p1,
                    mime_type="image/png",
                    speak_tts=False,
                )
                if r1.get("message_id"):
                    tg_ids.append(r1["message_id"])

                # Gửi thêm Trang 2 (TK A11 Trang 1 che giá) và Trang 4 (TK A11 dòng <01> che giá) để duyệt trực tiếp
                for page_idx, desc_label in (
                    (1, f"Trang 2/{len(preview_pngs)} — Bản sao TK {decl.so_to_khai} trang đầu (đã ẩn toàn bộ trị giá, D64, thuế, tỷ giá)"),
                    (3, f"Trang 4/{len(preview_pngs)} — Bản sao TK {decl.so_to_khai} dòng hàng <01> (đã ẩn đơn giá/trị giá/thuế, giữ HS & CN)"),
                ):
                    if page_idx < len(preview_pngs):
                        rp = tg_client.send_photo(
                            chat_id,
                            preview_pngs[page_idx],
                            filename=f"{decl.so_to_khai}_p{page_idx + 1}.png",
                            caption=desc_label,
                            mime_type="image/png",
                            speak_tts=False,
                        )
                        if rp.get("message_id"):
                            tg_ids.append(rp["message_id"])

                result["telegram_message_ids"] = tg_ids

            if args.send_email:
                doc_entry = _build_doc_email_entry(settings, db, doc.id)
                to_email = args.email_to.strip() or doc_entry.get("customer_email", "")
                cc_list = [c.strip() for c in (args.email_cc or "").split(",") if c.strip()]
                email_res = _send_dossiers_email(
                    settings,
                    db,
                    [doc_entry],
                    to_email=to_email,
                    cc_emails=cc_list,
                    subject=args.email_subject,
                    ben_b_rep=ben_b_rep,
                    ben_b_title=ben_b_title,
                )
                result["email"] = email_res

        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
