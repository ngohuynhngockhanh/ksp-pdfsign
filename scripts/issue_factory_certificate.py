#!/usr/bin/env python3
"""Cấp và ký số Giấy chứng nhận xuất xưởng (Factory Release Certificate) theo hóa đơn & BBBG.

Quy trình chuẩn:
  1. Chỉ cấp khi khách hàng yêu cầu, đối chiếu chặt chẽ với HĐĐT (iHOADON) & BBBG đã ký.
  2. Kiểm tra số lượng thiết bị cấp GCN <= số lượng hàng hóa trên dòng hóa đơn tương ứng.
  3. Nhúng chữ ký & con dấu tươi (inut_chu_ky_kem_dau.png) cạnh khung chữ ký số WIN-CA.
  4. Ký số điện tử PAdES bằng USB Token WIN-CA đúng thời điểm ký Biên bản bàn giao (/M).
  5. Lưu PDF vào Kho hồ sơ KSP (doc_type='xuat_xuong'), đồng bộ NAS, tạo link chia sẻ 365 ngày
     và gửi ảnh xem trước + link qua Telegram (tùy chọn).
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
from sqlalchemy import desc, select  # noqa: E402

sys.path.insert(0, str(ROOT_DIR / "backend"))

from app import appearance, bbbg, crypto, nas, signing, storage, telegram, token_backend, verify  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import (  # noqa: E402
    AuditLog,
    Customer,
    Document,
    IhoadonInvoice,
    InvCustomsDriveDocument,
    SanxuatDeviceLabel,
    Share,
    TelegramConnection,
    get_session,
    init_db,
)
from app.schemas import AgentTarget, Rect, SignRequest  # noqa: E402

VN_TZ = timezone(timedelta(hours=7))

FEATURE_PRESETS: dict[str, list[str]] = {
    "default": bbbg.FACTORY_CERTIFICATE_FEATURES,
    "rs485_wifi": [
        "Thu thập dữ liệu từ cảm biến / đồng hồ chuẩn Modbus RTU qua cổng RS485.",
        "Truyền dữ liệu thời gian thực qua Wi-Fi theo giao thức MQTT / HTTP.",
        "Hỗ trợ cấu hình tham số, định danh thiết bị và kiểm tra trạng thái kết nối.",
        "Đồng bộ hiển thị, thống kê và cảnh báo trên hệ sinh thái iNut.",
        "Hỗ trợ cập nhật cấu hình và vận hành ổn định theo firmware bàn giao.",
    ],
    "data_logger_v1_1": [
        "Thu thập và lưu trữ dữ liệu đo lường công nghiệp theo thời gian thực.",
        "Kết nối đa giao thức Modbus RTU/TCP, MQTT và SCADA theo cấu hình dự án.",
        "Bộ nhớ đệm nội bộ chống mất dữ liệu khi gián đoạn đường truyền.",
        "Quản trị, thống kê và xuất báo cáo tập trung trong hệ sinh thái iNut.",
        "Hỗ trợ quản lý, cấu hình và chẩn đoán từ xa theo firmware bàn giao.",
    ],
}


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
    raw = unicodedata.normalize("NFD", str(s or "").lower())
    return re.sub(r"\s+", " ", "".join(c for c in raw if unicodedata.category(c) != "Mn")).strip()


def _parse_ddmmyyyy(s: str) -> dict | None:
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", (s or "").strip())
    if not m:
        return None
    return {"day": int(m.group(1)), "month": int(m.group(2)), "year": int(m.group(3))}


def _parse_iso_date(s: str) -> dict | None:
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", (s or "").strip())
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
        unit = (hhd.findtext("DVTinh") or "Bộ").strip() or "Bộ"
        qty_raw = (hhd.findtext("SLuong") or "1").strip()
        try:
            qty = float(qty_raw)
        except ValueError:
            qty = 1.0
        if name:
            items.append({"name": name, "unit": unit, "qty": qty})
    return {"nlap": nlap, "signing_times": signing_times, "items": items}


def _find_bbbg_for_invoice(db, customer_id: int | None, inv_no: str, inv_series: str, bbbg_doc_pk: int | None, bbbg_pdf: str | None) -> tuple[bytes, str]:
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

    patterns = [f"so_{inv_no}_", f"so {inv_no} ", f"hd {inv_no}/", f"hd {inv_no} ", f"hd{inv_no}_", f"hd{inv_no}."]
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
        if ("bbbg" in low or "ban_giao" in low) and (f"hd{inv_no}" in low or f"so_{inv_no}" in low):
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
        # Lay dai dien & chuc vu o khoi Ben B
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


def _parse_device_specs(raw_devices: str, db, default_mfg: dict | None, override_mfg: dict | None) -> tuple[list[dict], str]:
    specs: list[dict] = []
    detected_batch = ""
    tokens = [t.strip() for t in re.split(r"[,;\n]+", raw_devices or "") if t.strip()]
    if not tokens:
        raise ValueError("Danh sach --devices dang trong.")

    for tok in tokens:
        if "=" in tok:
            disp, serial = tok.split("=", 1)
            disp, serial = disp.strip(), serial.strip()
        else:
            disp, serial = tok, tok

        label = db.scalar(
            select(SanxuatDeviceLabel).where(SanxuatDeviceLabel.device_id.in_([serial, disp]))
        )
        mfg = override_mfg
        if not mfg and label and label.mfg_date:
            mfg = _parse_ddmmyyyy(label.mfg_date)
        if not mfg:
            mfg = default_mfg
        if not detected_batch and label and label.last_batch_code:
            detected_batch = label.last_batch_code.strip()

        specs.append(
            {
                "ma_thiet_bi": disp,
                "serial_number": serial,
                "ngay_san_xuat": mfg,
            }
        )
    return specs, detected_batch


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


def _sign_certificate_pdf(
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
        doc_id="factory_certificate",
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
        doc_type="xuat_xuong",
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


def _render_preview_png(pdf_bytes: bytes, dpi: int = 200) -> bytes:
    doc = pdfium.PdfDocument(pdf_bytes)
    if hasattr(doc, "init_forms"):
        doc.init_forms()
    pil_img = doc[0].render(scale=dpi / 72.0, may_draw_forms=True).to_pil()
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    return buf.getvalue()


def _slug_filename(inv_no: str, inv_series: str, customer_name: str, count: int, product_name: str, signed: bool) -> str:
    raw = _norm_text(f"{customer_name} {product_name}")
    short = "IOT" if "iot" in raw else re.sub(r"[^a-z0-9]+", "_", raw)[:24].strip("_")
    prod_slug = re.sub(r"[^a-zA-Z0-9]+", "_", _norm_text(product_name)).strip("_")[:28]
    suffix = "_signed" if signed else ""
    return f"Giay_chung_nhan_xuat_xuong_So_{inv_no}_{inv_series}_{short}_{count}_bo_{prod_slug}{suffix}.pdf"


def _extract_cert_summary_from_pdf(pdf_bytes: bytes) -> dict:
    info = {
        "certificate_no": "",
        "reference": "",
        "product_name": "",
        "quantity": "",
        "devices": [],
        "customer_name": "",
        "customer_mst": "",
        "customer_address": "",
        "customer_rep": "",
    }
    try:
        doc = pdfium.PdfDocument(pdf_bytes)
        txt = doc[0].get_textpage().get_text_range() if len(doc) else ""
    except Exception:
        return info

    if m := re.search(r"Số:\s*([^\s\r\n]+)", txt):
        info["certificate_no"] = m.group(1).strip()
    if m := re.search(r"Căn cứ:\s*([^\r\n]+)", txt):
        info["reference"] = m.group(1).strip()
    if m := re.search(r"Tên đơn vị\s+([^\r\n]+)", txt):
        info["customer_name"] = m.group(1).strip()
    if m := re.search(r"Địa chỉ\s+([^\r\n]+)", txt[txt.find("ĐƠN VỊ NHẬN"):] if "ĐƠN VỊ NHẬN" in txt else ""):
        info["customer_address"] = m.group(1).strip()
    if m := re.search(r"Mã số thuế\s+(\S+)\s+Đại diện\s+([^\r\n]+)", txt):
        info["customer_mst"] = m.group(1).strip()
        info["customer_rep"] = m.group(2).strip()
    if m := re.search(r"Tên sản phẩm\s+(.+?)\s+Model\s+", txt):
        info["product_name"] = m.group(1).strip()
    if m := re.search(r"Số lượng cấp GCN\s+([^\r\n]+?)(?:\s+(?:Lô sản xuất|Firmware))", txt):
        info["quantity"] = m.group(1).strip()

    for m in re.finditer(r"^\s*\d+\s+(\S+)\s+(\S+)\s+\d{2}/\d{2}/\d{4}\s+Đạt\b", txt, re.MULTILINE):
        dev_id, serial = m.group(1).strip(), m.group(2).strip()
        info["devices"].append(dev_id if dev_id == serial else f"{dev_id} ({serial})")
    return info


def _build_doc_email_entry(settings, db, doc_pk: int) -> dict:
    doc = db.get(Document, doc_pk)
    if not doc:
        raise SystemExit(f"Khong tim thay Document #{doc_pk} trong ksp.db.")
    pdf_bytes, _ = storage.read_doc_any(doc.doc_id)
    summary = _extract_cert_summary_from_pdf(pdf_bytes)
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
        sign_dt_str = (doc.signed_upload_at.replace(tzinfo=timezone.utc).astimezone(VN_TZ)).strftime("%H:%M:%S %d/%m/%Y")

    return {
        "document_pk": doc.id,
        "filename": doc.filename,
        "pdf_bytes": pdf_bytes,
        "share_url": share_url,
        "certificate_no": summary["certificate_no"] or f"DOC-{doc.id}",
        "reference": summary["reference"],
        "product_name": summary["product_name"],
        "quantity": summary["quantity"],
        "devices": summary["devices"],
        "sign_time": sign_dt_str,
        "note": doc.note or "",
        "customer_id": customer.id if customer else None,
        "customer_name": customer.name if customer else summary["customer_name"],
        "customer_mst": customer.tax_code if customer else summary["customer_mst"],
        "customer_address": customer.address if customer else summary["customer_address"],
        "customer_email": (customer.email or "").strip() if customer else "",
        "customer_rep": summary["customer_rep"],
    }


def _send_certificates_email(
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
    if not docs_info:
        raise ValueError("Khong co tai lieu nao de gui email.")

    smtp_host = (settings.smtp_host or "").strip()
    smtp_port = int(settings.smtp_port or 587)
    smtp_user = (settings.smtp_username or "").strip()
    smtp_pw = (settings.smtp_password or "").strip()
    if smtp_pw.startswith("enc:"):
        smtp_pw = crypto.decrypt(smtp_pw)
    if not (smtp_host and smtp_user and smtp_pw):
        raise RuntimeError("Thieu cau hinh SMTP (smtp_host / smtp_username / smtp_password) trong KSP.")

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
        subject = f"[{sender_name.split()[-1]} JSC] Giấy chứng nhận xuất xưởng ({cert_nos}) – {cust_name}"

    plain_lines = [
        f"Kính gửi: {rep_display} – {cust_name},",
        "",
        f"{sender_name} xin trân trọng gửi tới Quý Công ty các Giấy chứng nhận xuất xưởng thiết bị đã hoàn tất đóng dấu pháp nhân và ký số điện tử WIN-CA (đính kèm file PDF trong email này):",
        "",
    ]
    rows_html = []
    att_html = []
    for idx, d in enumerate(docs_info, start=1):
        dev_str = ", ".join(d["devices"]) if d["devices"] else "Theo bảng kê đính kèm"
        plain_lines.extend(
            [
                f"{idx}. GCN số {d['certificate_no']} — {d['product_name']} ({d['quantity']})",
                f"   - Mã thiết bị / Serial: {dev_str}",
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
            f"<td><b>{html.escape(d['product_name'])}</b> ({html.escape(d['quantity'])})<br><span style='font-size:12px;color:#0f172a'>Mã/Serial: <code>{html.escape(dev_str)}</code></span></td>"
            f"<td>{html.escape(d['sign_time'])}</td>"
            f"<td><a href='{html.escape(d['share_url'])}' target='_blank'>Xem &amp; Tải bản ký số</a></td>"
            f"</tr>"
        )
        att_html.append(
            f"<li><code>{html.escape(d['filename'])}</code> ({len(d['pdf_bytes']) // 1024} KB — Bản gốc PDF ký số WIN-CA)</li>"
        )

    plain_lines.extend(
        [
            "Quý Công ty có thể tải trực tiếp các tệp PDF đính kèm trong email hoặc mở link để xem và kiểm định tính toàn vẹn chữ ký số điện tử trực tuyến.",
            "",
            "Mọi yêu cầu hỗ trợ kỹ thuật hoặc bảo hành, xin vui lòng liên hệ:",
            f"- Đại diện: Ông Ngô Huỳnh Ngọc Khánh – Giám đốc | Hotline: {sender_phone} | Email: {reply_to}",
            "",
            "Trân trọng cảm ơn sự tin tưởng và hợp tác của Quý Công ty!",
            f"{sender_name}",
            f"Địa chỉ: {sender_addr} · MST: {sender_mst}",
        ]
    )

    html_body = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; font-size: 14px; line-height: 1.6; color: #1e293b; margin: 0; padding: 16px; background: #f8fafc; }}
  .wrap {{ max-width: 760px; margin: 0 auto; background: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 26px; }}
  .head {{ border-bottom: 2px solid #0b6e69; padding-bottom: 12px; margin-bottom: 16px; }}
  .co {{ font-size: 15.5px; font-weight: 700; color: #0b3d3a; text-transform: uppercase; }}
  .sub {{ font-size: 12px; color: #64748b; margin-top: 2px; }}
  table.tbl {{ width: 100%; border-collapse: collapse; margin: 14px 0; font-size: 13px; }}
  table.tbl th, table.tbl td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; vertical-align: top; }}
  table.tbl th {{ background: #e6f4f2; color: #0b3d3a; font-weight: 700; }}
  .box {{ background: #f8fafc; border: 1px solid #e2e8f0; border-left: 4px solid #0b6e69; border-radius: 4px; padding: 12px 14px; margin: 14px 0; font-size: 13px; }}
  .footer {{ margin-top: 22px; border-top: 1px solid #e2e8f0; padding-top: 12px; font-size: 12px; color: #64748b; }}
  a {{ color: #0052cc; font-weight: 600; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="head">
    <div class="co">{html.escape(sender_name)}</div>
    <div class="sub">Trụ sở: {html.escape(sender_addr)} · MST: {html.escape(sender_mst)} · Hotline: {html.escape(sender_phone)}</div>
  </div>
  <p><b>Kính gửi:</b> {html.escape(rep_display)} – <b>{html.escape(cust_name)}</b>{f" (MST: <code>{html.escape(cust_mst)}</code>)" if cust_mst else ""}</p>
  {f"<p style='font-size:13px;color:#475569;margin-top:-8px'>Địa chỉ: {html.escape(cust_addr)}</p>" if cust_addr else ""}
  <p>Công ty Cổ phần Đầu tư và Phát triển Công nghệ INUT xin trân trọng gửi tới Quý Công ty các <b>Giấy chứng nhận xuất xưởng thiết bị</b> đã hoàn tất đóng dấu pháp nhân và ký số điện tử USB Token WIN-CA theo đúng thời điểm bàn giao:</p>
  <table class="tbl">
    <thead>
      <tr>
        <th style="width:5%;text-align:center">STT</th>
        <th style="width:22%">Số GCN &amp; Căn cứ</th>
        <th style="width:37%">Sản phẩm &amp; Mã thiết bị</th>
        <th style="width:17%">Mốc ký số WIN-CA</th>
        <th style="width:19%">Hồ sơ trực tuyến</th>
      </tr>
    </thead>
    <tbody>
      {"".join(rows_html)}
    </tbody>
  </table>
  <div class="box">
    <b>Tệp PDF bản gốc ký số đính kèm trong email:</b>
    <ul style="margin:6px 0 0;padding-left:18px">{"".join(att_html)}</ul>
  </div>
  <p>Quý Công ty có thể mở trực tiếp tệp PDF đính kèm hoặc nhấn vào đường link trên để xem và kiểm định tính hợp lệ của chữ ký số điện tử.</p>
  <p>Mọi yêu cầu hỗ trợ kỹ thuật hoặc bảo hành, xin vui lòng liên hệ:<br>
  • <b>Đại diện INUT:</b> Ông Ngô Huỳnh Ngọc Khánh – Giám đốc<br>
  • <b>Hotline / Zalo:</b> {html.escape(sender_phone)} | <b>Email:</b> <a href="mailto:{html.escape(reply_to)}">{html.escape(reply_to)}</a> | <b>Website:</b> <a href="https://inut.vn" target="_blank">https://inut.vn</a></p>
  <p>Trân trọng cảm ơn sự tin tưởng và hợp tác của Quý Công ty!</p>
  <div class="footer">
    <b>{html.escape(sender_name)}</b><br>
    {html.escape(sender_addr)} · MST: {html.escape(sender_mst)}
  </div>
</div>
</body>
</html>"""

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
        msg.add_attachment(
            d["pdf_bytes"],
            maintype="application",
            subtype="pdf",
            filename=d["filename"],
        )

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as client:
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
        description="Cấp và ký số Giấy chứng nhận xuất xưởng theo hóa đơn & BBBG"
    )
    parser.add_argument("--invoice-no", default="", help="Số hóa đơn (vd: 53, 55)")
    parser.add_argument("--invoice-series", default="C26TPK", help="Ký hiệu hóa đơn (mặc định: C26TPK)")
    parser.add_argument("--devices", default="", help="Danh sách thiết bị: 'ID1,ID2' hoặc '7.154=inut_207_154,8.108=inut_208_108'")
    parser.add_argument("--product-name", default="", help="Tên hàng hóa trên hóa đơn (tự khớp nếu bỏ trống)")
    parser.add_argument("--model", default="", help="Model hiển thị trên GCN (mặc định bằng product-name)")
    parser.add_argument("--certificate-no", default="", help="Số GCN (mặc định: <invoice_no>/<year>/GCXX-INUT)")
    parser.add_argument("--filename", default="", help="Tên file PDF đầu ra")
    parser.add_argument("--batch-code", default="", help="Mã lô sản xuất (tự tra nếu có trong sanxuat_device_labels)")
    parser.add_argument("--mfg-date", default="", help="Ngày sản xuất ép buộc DD/MM/YYYY")
    parser.add_argument("--bbbg-doc-pk", type=int, default=None, help="Document PK của BBBG trong ksp.db")
    parser.add_argument("--bbbg-pdf", default="", help="Đường dẫn file PDF BBBG để lấy thời điểm ký & thông tin")
    parser.add_argument("--sign-time", default="", help="Thời điểm ký số (ISO hoặc DD/MM/YYYY HH:MM:SS); mặc định lấy từ BBBG")
    parser.add_argument("--location", default="Đắk Lắk", help="Nơi ký số (mặc định: Đắk Lắk)")
    parser.add_argument("--noi-lap", default="Đắk Lắk", help="Địa danh trên đầu văn bản")
    parser.add_argument("--features", default="default", help="Preset tính năng (default | rs485_wifi | data_logger_v1_1) hoặc phân tách dấu ';'")
    parser.add_argument("--warranty", default="", help="Điều khoản bảo hành")
    parser.add_argument("--note", default="", help="Ghi chú cấp GCN theo hóa đơn / BBBG")
    parser.add_argument("--ben-b-rep", default="", help="Đại diện Bên nhận")
    parser.add_argument("--ben-b-title", default="", help="Chức vụ đại diện Bên nhận")
    parser.add_argument("--inspector-name", default="Bộ phận QC – INUT", help="Tên bộ phận kiểm tra")
    parser.add_argument("--cert-id", default="", help="Thumbprint chứng thư WIN-CA (tự chọn nếu bỏ trống)")
    parser.add_argument("--no-wet-stamp", action="store_true", help="Không nhúng ảnh dấu tròn & chữ ký tươi")
    parser.add_argument("--no-sign", action="store_true", help="Không ký số USB Token WIN-CA")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ dựng/ký thử, không ghi ksp.db & NAS")
    parser.add_argument("--out-pdf", default="", help="Lưu bản sao PDF ra đường dẫn này")
    parser.add_argument("--preview-png", default="", help="Xuất ảnh xem trước 200 DPI PNG")
    parser.add_argument("--send-telegram", action="store_true", help="Gửi ảnh xem trước + link chia sẻ qua Telegram")
    parser.add_argument("--telegram-chat-id", default="", help="Chat ID Telegram (mặc định lấy chat active trong DB)")
    parser.add_argument("--share-days", type=int, default=365, help="Số ngày hiệu lực link chia sẻ (mặc định: 365)")
    parser.add_argument("--replace-doc-pk", type=int, default=None, help="Cập nhật đè lên Document PK đã có (giữ nguyên link share)")
    parser.add_argument("--send-email", action="store_true", help="Gửi email PDF ký số + link chia sẻ cho khách hàng sau khi cấp")
    parser.add_argument("--send-email-only", action="store_true", help="Chỉ gửi email cho các Document PK trong --doc-pks (không dựng mới)")
    parser.add_argument("--doc-pks", default="", help="Danh sách Document PK cách nhau dấu phẩy dùng với --send-email-only (vd: 528,529)")
    parser.add_argument("--email-to", default="", help="Email người nhận (mặc định lấy từ hồ sơ khách hàng)")
    parser.add_argument("--email-cc", default="khanhnhn@inut.vn", help="Danh sách email CC cách nhau dấu phẩy (mặc định: khanhnhn@inut.vn)")
    parser.add_argument("--email-subject", default="", help="Tiêu đề email tùy chọn")

    args = parser.parse_args()
    settings = get_settings()
    init_db()

    with closing(next(get_session())) as db:
        if args.send_email_only:
            pks = [int(x.strip()) for x in (args.doc_pks or "").split(",") if x.strip()]
            if not pks:
                raise SystemExit("Can truyen --doc-pks (vd: 528,529) khi dung --send-email-only.")
            docs_info = [_build_doc_email_entry(settings, db, pk) for pk in pks]
            to_email = args.email_to.strip() or docs_info[0].get("customer_email", "")
            cc_list = [c.strip() for c in (args.email_cc or "").split(",") if c.strip()]
            email_res = _send_certificates_email(
                settings,
                db,
                docs_info,
                to_email=to_email,
                cc_emails=cc_list,
                subject=args.email_subject,
                ben_b_rep=args.ben_b_rep.strip(),
                ben_b_title=args.ben_b_title.strip(),
            )
            print(json.dumps({"send_email_only": True, **email_res}, ensure_ascii=False, indent=2))
            return 0

        if not args.invoice_no.strip() or not args.devices.strip():
            raise SystemExit("Can truyen --invoice-no va --devices (hoac dung --send-email-only --doc-pks ...).")
        inv = db.scalar(
            select(IhoadonInvoice)
            .where(
                IhoadonInvoice.invoice_number == str(args.invoice_no).strip(),
                IhoadonInvoice.invoice_series == str(args.invoice_series).strip(),
            )
            .order_by(desc(IhoadonInvoice.id))
        )
        if not inv:
            raise SystemExit(f"Khong tim thay hoa don {args.invoice_no}/{args.invoice_series} trong ihoadon_invoices.")

        customer = db.get(Customer, inv.customer_id) if inv.customer_id else None
        if not customer and inv.buyer_tax_code_norm:
            customer = db.scalar(select(Customer).where(Customer.tax_code == inv.buyer_tax_code_norm))

        xml_info = {"nlap": inv.invoice_date, "signing_times": [], "items": []}
        if inv.xml_doc_id:
            xml_bytes, _ = storage.read_doc_any(inv.xml_doc_id)
            xml_info = _parse_invoice_xml(xml_bytes)

        inv_date_dict = _parse_iso_date(xml_info["nlap"] or inv.invoice_date)
        if not inv_date_dict:
            raise SystemExit(f"Khong doc duoc ngay hoa don: {inv.invoice_date}")
        inv_date_str = f"{inv_date_dict['day']:02d}/{inv_date_dict['month']:02d}/{inv_date_dict['year']}"

        items = xml_info["items"]
        chosen_item = None
        if args.product_name.strip():
            q_norm = _norm_text(args.product_name)
            for it in items:
                if q_norm in _norm_text(it["name"]):
                    chosen_item = it
                    break
            if not chosen_item:
                raise SystemExit(f"Ten san pham '{args.product_name}' khong khop dong nao trong hoa don {inv.invoice_number}/{inv.invoice_series}: {items}")
        elif len(items) == 1:
            chosen_item = items[0]
        else:
            raise SystemExit(f"Hoa don {inv.invoice_number}/{inv.invoice_series} co {len(items)} dong hang hoa, hay truyen --product-name: {items}")

        product_name = args.product_name.strip() or chosen_item["name"]
        model_name = args.model.strip() or product_name
        unit = chosen_item["unit"] or "Bộ"
        invoice_qty = int(round(chosen_item["qty"]))

        override_mfg = _parse_ddmmyyyy(args.mfg_date) if args.mfg_date.strip() else None
        devices, detected_batch = _parse_device_specs(args.devices, db, inv_date_dict, override_mfg)
        if len(devices) > invoice_qty:
            raise SystemExit(f"So luong cap GCN ({len(devices)}) vuot qua so luong hoa don ({invoice_qty}) cho '{product_name}'.")

        bbbg_bytes, bbbg_filename = _find_bbbg_for_invoice(
            db,
            customer.id if customer else None,
            inv.invoice_number,
            inv.invoice_series,
            args.bbbg_doc_pk,
            args.bbbg_pdf or None,
        )
        bbbg_meta = _extract_bbbg_metadata(bbbg_bytes)

        sign_dt: datetime | None = None
        if args.sign_time.strip():
            sign_dt = _parse_cli_datetime(args.sign_time)
        elif bbbg_meta["sign_dt"] is not None:
            sign_dt = bbbg_meta["sign_dt"]
        elif xml_info["signing_times"]:
            sign_dt = _parse_cli_datetime(xml_info["signing_times"][0])
        else:
            sign_dt = datetime(inv_date_dict["year"], inv_date_dict["month"], inv_date_dict["day"], 17, 0, 0, tzinfo=VN_TZ)

        bbbg_no = bbbg_meta["bbbg_no"] or f"{inv.invoice_number}/{inv_date_dict['year']}/BBBG-INUT"
        certificate_no = args.certificate_no.strip() or f"{inv.invoice_number}/{inv_date_dict['year']}/GCXX-INUT"
        batch_code = args.batch_code.strip() or detected_batch

        cust_name = customer.name if customer else inv.buyer_name
        cust_addr = customer.address if customer else ""
        cust_mst = customer.tax_code if customer else inv.buyer_tax_code
        ben_b_rep = args.ben_b_rep.strip() or bbbg_meta["dai_dien"]
        ben_b_title = args.ben_b_title.strip() or bbbg_meta["chuc_vu"]

        feat_raw = args.features.strip()
        if feat_raw in FEATURE_PRESETS:
            features = FEATURE_PRESETS[feat_raw]
        else:
            features = [x.strip() for x in feat_raw.split(";") if x.strip()]

        warranty = args.warranty.strip() or (
            f"Bảo hành 12 tháng kể từ ngày bàn giao ({inv_date_str}) theo chính sách bảo hành của INUT."
        )
        batch_note = f" (thuộc lô {batch_code})" if batch_code else ""
        note = args.note.strip() or (
            f"Giấy chứng nhận xuất xưởng cấp theo yêu cầu của khách hàng cho {len(devices):02d}/{invoice_qty:02d} "
            f"{unit} thiết bị {product_name}{batch_note} đã bàn giao theo Hóa đơn GTGT điện tử số "
            f"{inv.invoice_number}/{inv.invoice_series} và Biên bản bàn giao thiết bị số {bbbg_no} ngày {inv_date_str}."
        )

        filename = args.filename.strip() or _slug_filename(
            inv.invoice_number, inv.invoice_series, cust_name, len(devices), product_name, signed=not args.no_sign
        )

        payload = {
            "certificate_no": certificate_no,
            "noi_lap": args.noi_lap,
            "ngay": inv_date_dict,
            "ben_b": {
                "name": cust_name,
                "address": cust_addr,
                "mst": cust_mst,
                "dai_dien": ben_b_rep,
                "chuc_vu": ben_b_title,
            },
            "product_name": product_name,
            "model": model_name,
            "quantity": len(devices),
            "unit": unit,
            "ngay_san_xuat": inv_date_dict,
            "devices": devices,
            "reference_invoice": f"HĐĐT số {inv.invoice_number}/{inv.invoice_series} ({inv_date_str})",
            "reference_bbbg": f"BBBG số {bbbg_no}",
            "batch_code": batch_code,
            "include_wet_stamp": not args.no_wet_stamp,
            "inspector_name": args.inspector_name,
            "features": features,
            "quality_status": "Đạt",
            "warranty": warranty,
            "note": note,
            "filename": filename,
        }

        raw_pdf = bbbg.render_factory_certificate(settings, payload)
        if len(pdfium.PdfDocument(raw_pdf)) != 1:
            raise RuntimeError("PDF GCN xuat xuong vuot qua 1 trang A4 — can dieu chinh bo cuc.")

        final_pdf = raw_pdf
        signer_label = settings.bbbg_rep
        verify_summary: list[dict] = []

        if not args.no_sign:
            reason = f"Chứng nhận xuất xưởng {len(devices):02d} {unit} {product_name} theo HĐ {inv.invoice_number}/{inv.invoice_series} & BBBG {bbbg_no}"
            final_pdf, signer_label = _sign_certificate_pdf(
                settings,
                raw_pdf,
                sign_dt=sign_dt,
                reason=reason,
                location=args.location,
                requested_cert_id=args.cert_id.strip() or None,
            )
            vres = verify.verify_document(settings, final_pdf, "factory_cert_check")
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

        if len(pdfium.PdfDocument(final_pdf)) != 1:
            raise RuntimeError("PDF sau khi ky so vuot qua 1 trang A4.")

        preview_png_bytes = _render_preview_png(final_pdf, dpi=200)
        if args.out_pdf:
            out_p = Path(args.out_pdf)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_bytes(final_pdf)
        if args.preview_png:
            png_p = Path(args.preview_png)
            png_p.parent.mkdir(parents=True, exist_ok=True)
            png_p.write_bytes(preview_png_bytes)

        result = {
            "dry_run": args.dry_run,
            "certificate_no": certificate_no,
            "filename": filename,
            "customer": cust_name,
            "invoice": f"{inv.invoice_number}/{inv.invoice_series} ({inv_date_str})",
            "bbbg": f"{bbbg_no} ({bbbg_filename})",
            "sign_time_vn": sign_dt.astimezone(VN_TZ).strftime("%Y-%m-%d %H:%M:%S %z"),
            "devices": devices,
            "pages": len(pdfium.PdfDocument(final_pdf)),
            "pdf_bytes": len(final_pdf),
            "signed": not args.no_sign,
            "wet_stamp": not args.no_wet_stamp,
            "signatures": verify_summary,
        }

        if not args.dry_run:
            saved_doc_id = storage.save_upload(final_pdf)
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            full_note = f"{note} · Ký số WIN-CA mốc {sign_dt.astimezone(VN_TZ).strftime('%d/%m/%Y %H:%M:%S')}"
            signed_up_at = sign_dt.astimezone(timezone.utc).replace(tzinfo=None) if not args.no_sign else None
            share_days = max(1, int(args.share_days or 365))
            share_expires = now_utc + timedelta(days=share_days)

            if args.replace_doc_pk:
                doc = db.get(Document, args.replace_doc_pk)
                if not doc:
                    raise SystemExit(f"Khong tim thay Document #{args.replace_doc_pk} de cap nhat.")
                doc.doc_id = saved_doc_id
                doc.filename = filename
                doc.signer_name = signer_label
                doc.signed = not args.no_sign
                if customer:
                    doc.customer_id = customer.id
                doc.doc_type = "xuat_xuong"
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
                    doc_type="xuat_xuong",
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
                    action="factory_certificate_generate",
                    target=filename,
                    detail=f"{cust_name} · {certificate_no} · {len(devices)} thiết bị"
                    + (f" · replace #{args.replace_doc_pk}" if args.replace_doc_pk else ""),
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
                dev_list = ", ".join(d["ma_thiet_bi"] for d in devices)
                caption = (
                    f"📄 Giấy chứng nhận xuất xưởng {certificate_no}\n"
                    f"• Khách hàng: {cust_name} (MST: {cust_mst})\n"
                    f"• Sản phẩm: {product_name} ({len(devices):02d}/{invoice_qty:02d} {unit})\n"
                    f"• Mã thiết bị: {dev_list}\n"
                    f"• Căn cứ: HĐ {inv.invoice_number}/{inv.invoice_series} ({inv_date_str}) · BBBG {bbbg_no}\n"
                    f"• Ký số WIN-CA mốc BBBG: {sign_dt.astimezone(VN_TZ).strftime('%d/%m/%Y %H:%M:%S')} (hợp lệ 100%)\n"
                    f"🔗 Xem & tải bản gốc ký số: {share_url}"
                )
                tg_client = telegram.TelegramClient(settings)
                tg_res = tg_client.send_photo(
                    chat_id,
                    preview_png_bytes,
                    filename=f"{certificate_no.replace('/', '_')}.png",
                    caption=caption,
                    mime_type="image/png",
                    speak_tts=False,
                )
                result["telegram_message_id"] = tg_res.get("message_id")

            if args.send_email:
                doc_entry = _build_doc_email_entry(settings, db, doc.id)
                to_email = args.email_to.strip() or doc_entry.get("customer_email", "")
                cc_list = [c.strip() for c in (args.email_cc or "").split(",") if c.strip()]
                email_res = _send_certificates_email(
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
