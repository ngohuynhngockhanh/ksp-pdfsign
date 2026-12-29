"""Hợp đồng Hộ Kinh Doanh — Ký tay eKYC trực tuyến (2 giai đoạn, Hướng B R&D, chuyển giao 100% IP)."""
from __future__ import annotations

import base64
import copy
import html
import io
import json
import logging
import os
import random
import re
import secrets
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import HTMLResponse, Response
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import BaseModel, Field
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.sign import fields, signers
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import audit, money, storage, verify as verify_mod
from .auth import CurrentUser, require_admin
from .config import Settings, get_settings
from .db import Document, HkdContract, HkdPartner, get_session
from .security_utils import error_detail, safe_content_disposition

logger = logging.getLogger("ksp.hkd")

router = APIRouter(tags=["hkd-contracts"])

TEMPLATES_DIR = Path(__file__).parent / "templates_bbbg"
_jinja = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)

VN_TZ = timezone(timedelta(hours=7))
_SAFE_IMG_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp);base64,[A-Za-z0-9+/=\s]+$")
_BANK_BIN_MAP = {
    "mb": "970422",
    "mbbank": "970422",
    "quân đội": "970422",
    "quan doi": "970422",
    "techcombank": "970407",
    "tcb": "970407",
    "vietcombank": "970436",
    "vcb": "970436",
    "vietinbank": "970415",
    "bidv": "970418",
    "acb": "970416",
    "vpbank": "970432",
    "tpbank": "970423",
    "agribank": "970405",
    "sacombank": "970403",
    "vib": "970441",
    "ocb": "970448",
    "hdbank": "970437",
    "shb": "970443",
    "msb": "970426",
}

_WARRANTY_WORDS = {
    0: "không",
    1: "một",
    2: "hai",
    3: "ba",
    4: "bốn",
    5: "năm",
    6: "sáu",
    9: "chín",
    12: "mười hai",
    18: "mười tám",
    24: "hai mươi bốn",
}


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _to_vn_dt(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=VN_TZ)
    return dt.astimezone(VN_TZ)


def _parse_ymd(val: str | None) -> tuple[str, str, str]:
    raw = (val or "").strip()
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", raw)
    if m:
        return f"{int(m.group(3)):02d}", f"{int(m.group(2)):02d}", m.group(1)
    m2 = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", raw)
    if m2:
        return f"{int(m2.group(1)):02d}", f"{int(m2.group(2)):02d}", m2.group(3)
    now = datetime.now(VN_TZ)
    return f"{now.day:02d}", f"{now.month:02d}", f"{now.year}"


def _format_vn_date(val: str | None) -> str:
    d, m, y = _parse_ymd(val)
    return f"{d}/{m}/{y}"


def _natural_time_on_date(ymd: str, hour_min: int = 9, hour_max: int = 16) -> datetime:
    """Tao thoi diem tu nhien tren 1 ngay (tranh 00s va phut chia het 10)."""
    d, m, y = _parse_ymd(ymd)
    minute = random.randint(11, 57)
    if minute % 10 == 0:
        minute += 3
    sec = random.randint(12, 56)
    hour = random.randint(hour_min, hour_max)
    return datetime(int(y), int(m), int(d), hour, minute, sec, tzinfo=VN_TZ)


def _parse_sign_date(raw_date: str | None, fallback_ymd: str) -> datetime:
    if raw_date and raw_date.strip():
        raw = raw_date.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        if re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
            return _natural_time_on_date(raw, 9, 15)
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=VN_TZ)
        else:
            dt = dt.astimezone(VN_TZ)
        if dt.hour == 0 and dt.minute == 0 and dt.second == 0:
            dt = dt.replace(hour=9, minute=random.randint(17, 53), second=random.randint(13, 56))
        if dt.second == 0:
            dt = dt.replace(second=random.randint(13, 56))
        if dt.minute % 10 == 0:
            dt = dt.replace(minute=min(58, dt.minute + random.randint(3, 7)))
        return dt
    return _natural_time_on_date(fallback_ymd, 9, 15)


def _safe_json_loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _safe_img_src(val: str | None) -> str:
    s = (val or "").strip()
    if not s or not _SAFE_IMG_RE.match(s):
        return ""
    return s


def _validate_and_decode_data_uri(val: str, max_bytes: int = 8 * 1024 * 1024) -> tuple[bytes, str, str]:
    s = (val or "").strip()
    if not _SAFE_IMG_RE.match(s):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Định dạng ảnh không hợp lệ (chỉ chấp nhận PNG/JPEG/WEBP)")
    header, b64 = s.split(",", 1)
    mime = header.split(";")[0].replace("data:", "").strip().lower()
    suffix = ".png" if "png" in mime else (".webp" if "webp" in mime else ".jpg")
    try:
        raw = base64.b64decode(b64, validate=True)
    except Exception as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Dữ liệu base64 ảnh bị lỗi") from exc
    if not raw or len(raw) > max_bytes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Dung lượng ảnh vượt quá giới hạn ({max_bytes // (1024*1024)} MB)")
    return raw, suffix, f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _doc_id_to_data_uri(doc_id: str | None) -> str:
    if not doc_id:
        return ""
    for suffix, mime in ((".jpg", "image/jpeg"), (".jpeg", "image/jpeg"), (".png", "image/png"), (".webp", "image/webp")):
        p = storage.path_for(doc_id, suffix=suffix)
        if p.exists():
            try:
                raw = p.read_bytes()
                return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
            except Exception:
                return ""
    return ""


def _inut_wet_stamp_data_uri() -> str:
    """Đọc ảnh con dấu tròn + chữ ký tươi Giám đốc INUT từ stamp_assets."""
    p = get_settings().data_path / "stamp_assets" / "inut_chu_ky_kem_dau.png"
    if not p.exists():
        return ""
    try:
        return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")
    except Exception:
        return ""


def _find_doc_file(doc_id: str | None) -> tuple[Path | None, str]:
    if not doc_id:
        return None, ""
    for suffix, mime in (
        (".pdf", "application/pdf"),
        (".jpg", "image/jpeg"),
        (".jpeg", "image/jpeg"),
        (".png", "image/png"),
        (".webp", "image/webp"),
    ):
        p = storage.path_for(doc_id, suffix=suffix)
        if p.exists():
            return p, mime
    return None, ""


def _generate_vietqr_data_uri(bank_name: str, bank_account: str, account_holder: str, amount: float, memo: str) -> str:
    acc = re.sub(r"[^0-9A-Za-z]", "", bank_account or "")
    if not acc or not bank_name:
        return ""
    bn_low = bank_name.lower()
    acq_id = ""
    for k, code in _BANK_BIN_MAP.items():
        if k in bn_low:
            acq_id = code
            break
    if not acq_id:
        return ""
    try:
        import httpx

        payload = {
            "accountNo": acc,
            "accountName": (account_holder or "").upper()[:60],
            "acqId": acq_id,
            "amount": int(round(amount or 0)),
            "addInfo": (memo or "")[:50],
            "template": "compact2",
        }
        with httpx.Client(timeout=4.0) as client:
            r = client.post("https://api.vietqr.io/v2/generate", json=payload)
            if r.status_code == 200:
                url = (r.json().get("data") or {}).get("qrDataURL") or ""
                if url.startswith("data:image/"):
                    return url
    except Exception as exc:
        logger.debug("VietQR generate skipped: %s", exc)
    return ""


def _detect_hkd_inut_sig_box(
    pdf_bytes: bytes, *, below_name: bool = False
) -> tuple[int, tuple[float, float, float, float]]:
    """Tự động định vị chính xác khung ký số của INUT (hỗ trợ cả đặt giữa ô ký lẫn đặt dưới tên khi kèm dấu tươi)."""
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for pno, page in enumerate(pdf.pages):
                words = page.extract_words()
                page_w = float(page.width)
                page_h = float(page.height)
                for idx, w in enumerate(words):
                    next_txt = words[idx + 1]["text"] if idx + 1 < len(words) else ""
                    is_inut_hint = (
                        (w["text"] == "(Ký" and "số," in next_txt)
                        or (w["text"] == "(Ký," and "ghi" in next_txt and float(w["x0"]) < page_w * 0.48)
                    )
                    if is_inut_hint:
                        is_right_col = float(w["x0"]) > page_w * 0.48
                        x_bounds = (305.0, 545.0) if is_right_col else (42.0, 282.0)
                        col_filter = (lambda x: float(x["x0"]) > page_w * 0.42) if is_right_col else (lambda x: float(x["x0"]) < page_w * 0.55)
                        ngo = [x for x in words if x["text"] == "NGÔ" and x["top"] > w["bottom"] and col_filter(x)]
                        if below_name and ngo:
                            # Tim dong thap nhat cua khoi ten + chuc danh Ben A (trong pham vi +35pt duoi "NGÔ")
                            ngo_y = float(ngo[0]["top"])
                            below_words = [
                                x for x in words
                                if col_filter(x)
                                and ngo_y <= float(x["top"]) <= ngo_y + 38.0
                                and float(x["bottom"]) < page_h - 45.0
                            ]
                            anchor_bottom = max(float(x["bottom"]) for x in below_words) if below_words else float(ngo[0]["bottom"])
                            y_top = page_h - anchor_bottom - 6.0
                            y_bot = max(34.0, y_top - 58.0)
                            if y_top - y_bot < 44.0:
                                y_top = y_bot + 52.0
                            return pno, (x_bounds[0], round(y_bot, 1), x_bounds[1], round(y_top, 1))
                        ngo_top = float(ngo[0]["top"]) if ngo else float(w["bottom"]) + 80.0
                        y_top = page_h - float(w["bottom"]) - 2.0
                        y_bot = page_h - ngo_top + 2.0
                        if y_top - y_bot < 48.0:
                            y_bot = y_top - 66.0
                        return pno, (x_bounds[0], round(y_bot, 1), x_bounds[1], round(y_top, 1))
    except Exception as exc:
        logger.warning("Could not auto-detect HKD INUT signature box: %s", exc)
    return 0, (42.0, 220.0, 282.0, 290.0)


def _sign_hkd_pdf_pyhanko(
    pdf_bytes: bytes,
    sign_dt: datetime,
    *,
    location: str = "Đắk Lắk",
    reason: str = "Ký số điện tử Hợp đồng Hộ Kinh Doanh INUT",
    cert_id: str | None = None,
    pin: str | None = None,
    below_name: bool = False,
) -> bytes:
    from pyhanko.pdf_utils.images import PdfImage
    from pyhanko.pdf_utils.layout import AxisAlignment, InnerScaling, SimpleBoxLayoutRule
    from pyhanko.stamp import TextStampStyle

    from . import appearance, piecework_api, signing, token_backend
    from .schemas import AgentTarget, Rect, SignRequest

    settings = get_settings()
    effective_pin = (pin or "").strip() or (settings.token_pin or "").strip()
    sign_dt = _to_vn_dt(sign_dt) or datetime.now(VN_TZ)

    page_idx, box = _detect_hkd_inut_sig_box(pdf_bytes, below_name=below_name)
    x1, y1, x2, y2 = box
    box_w, box_h = x2 - x1, y2 - y1

    signer_name = "CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT"
    mst = "4401053694"
    signer = None
    field_name = "Signature_INUT"

    if cert_id:
        if not effective_pin:
            raise RuntimeError("Thiếu mã PIN USB Token (vui lòng nhập PIN hoặc cấu hình TOKEN_PIN)")
        chain = token_backend.get_cert_chain(settings, settings.agent_default_ip, "", cert_id)
        signing_cert, registry = signing._build_cert_registry(chain)
        req_obj = SignRequest(
            doc_id="hkd_contract",
            rect=Rect(page=page_idx, x1=x1, y1=y1, x2=x2, y2=y2),
            cert_id=cert_id,
            agent=AgentTarget(ip=settings.agent_default_ip, admin_password="", pin=effective_pin),
            reason=reason,
            location=location or "Đắk Lắk",
            signer_name=signer_name,
        )
        signer = signing.ExternalTokenSigner(settings, req_obj, signing_cert, registry)
        signer_name = signing._subject_common_name(signing_cert) or signer_name
        mst = signing._subject_mst(signing_cert) or mst

    if signer is None:
        if not getattr(settings, "allow_software_piecework_sign", False):
            raise RuntimeError(
                "Chưa chọn chứng thư USB Token WIN-CA hợp lệ (hoặc bật ALLOW_SOFTWARE_PIECEWORK_SIGN khi kiểm thử)"
            )
        signer = piecework_api._get_inut_signer()
        field_name = piecework_api._next_sig_field_name(pdf_bytes)

    ts_str = sign_dt.strftime("%H:%M:%S %d/%m/%Y")
    img = appearance.render_signature(
        settings,
        box_w,
        box_h,
        signer_name,
        mst=mst,
        reason=reason,
        location=location or "Đắk Lắk",
        ts=ts_str,
    )
    stamp_style = TextStampStyle(
        stamp_text="",
        border_width=0,
        background=PdfImage(img),
        background_opacity=1.0,
        background_layout=SimpleBoxLayoutRule(
            x_align=AxisAlignment.ALIGN_MID,
            y_align=AxisAlignment.ALIGN_MID,
            inner_content_scaling=InnerScaling.STRETCH_FILL,
        ),
    )
    new_field = fields.SigFieldSpec(
        sig_field_name=field_name,
        on_page=page_idx,
        box=box,
    )
    sig_meta = signers.PdfSignatureMetadata(
        field_name=field_name,
        name=signer_name,
        reason=reason,
        location=location or "Đắk Lắk",
        subfilter=fields.SigSeedSubFilter.PADES,
    )
    pdf_signer = piecework_api.TimedPdfSigner(
        sig_meta,
        signer=signer,
        stamp_style=stamp_style,
        new_field_spec=new_field,
        custom_system_time=sign_dt,
    )
    w = IncrementalPdfFileWriter(io.BytesIO(pdf_bytes))
    out = io.BytesIO()
    pdf_signer.sign_pdf(
        w,
        existing_fields_only=False,
        output=out,
        appearance_text_params={"signer": signer_name},
    )
    return out.getvalue()


def _contract_heading(c: HkdContract) -> str:
    cat = (c.contract_category or "rd_software").strip().lower()
    if cat == "rd_software":
        return "HỢP ĐỒNG NGHIÊN CỨU, PHÁT TRIỂN CÔNG NGHỆ VÀ CHUYỂN GIAO TOÀN QUYỀN SỞ HỮU KẾT QUẢ – MÃ NGUỒN"
    if cat == "service":
        return "HỢP ĐỒNG CUNG CẤP DỊCH VỤ CÔNG NGHỆ THÔNG TIN & KỸ THUẬT"
    if cat == "supply":
        return "HỢP ĐỒNG CUNG ỨNG HÀNG HÓA, THIẾT BỊ & TRIỂN KHAI"
    return "HỢP ĐỒNG KINH TẾ HỘ KINH DOANH"


def _build_template_context(c: HkdContract, *, include_vietqr: bool = True) -> dict[str, Any]:
    items = _safe_json_loads(c.items_json, [])
    business_lines = _safe_json_loads(c.business_lines_json, [])
    raw_photos = _safe_json_loads(c.result_photos_json, [])

    c_day, c_month, c_year = _parse_ymd(c.contract_date)
    d_day, d_month, d_year = _parse_ymd(c.decision_date or c.contract_date)
    acc_ymd = c.acceptance_date or c.expected_acceptance_date or c.contract_date
    a_day, a_month, a_year = _parse_ymd(acc_ymd)

    owner_signed_vn = _to_vn_dt(c.owner_signed_at)
    owner_signed_display = (
        owner_signed_vn.strftime("%d/%m/%Y %H:%M") if owner_signed_vn else _format_vn_date(c.contract_date)
    )

    acc_sig = _safe_img_src(c.acceptance_owner_signature_data) or _safe_img_src(c.owner_signature_data) if c.is_acceptance_signed_by_owner else ""
    acc_face = _safe_img_src(c.acceptance_owner_face_photo_data) or _safe_img_src(c.owner_face_photo_data) if c.is_acceptance_signed_by_owner else ""
    acc_signed_vn = _to_vn_dt(c.acceptance_owner_signed_at)
    acc_signed_display = (
        acc_signed_vn.strftime("%d/%m/%Y %H:%M") if acc_signed_vn else _format_vn_date(acc_ymd)
    )

    result_photos = []
    for p in raw_photos:
        if isinstance(p, dict) and p.get("doc_id"):
            uri = _doc_id_to_data_uri(p["doc_id"])
            if uri:
                result_photos.append({
                    "doc_id": p["doc_id"],
                    "caption": p.get("caption") or "Kết quả chạy thực tế",
                    "data_uri": uri,
                })

    vietqr = ""
    if include_vietqr and c.bank_account and c.bank_name:
        vietqr = _generate_vietqr_data_uri(
            c.bank_name,
            c.bank_account,
            c.bank_account_holder or c.hkd_name,
            c.total_amount,
            f"INUT TT {c.contract_code}",
        )

    wm = int(c.warranty_months or 0)
    return {
        "contract_code": c.contract_code,
        "decision_code": c.decision_code or f"QĐ-RD-{c.contract_code}",
        "contract_heading": _contract_heading(c),
        "title": c.title,
        "project_name": c.project_name,
        "location": c.location or "Đắk Lắk",
        "accounting_mode": c.accounting_mode or "rd_expense",
        "signing_mode": (getattr(c, "signing_mode", "") or "ekyc").strip().lower(),
        "contract_day": c_day,
        "contract_month": c_month,
        "contract_year": c_year,
        "contract_date_vn": f"{c_day}/{c_month}/{c_year}",
        "work_start_date_vn": _format_vn_date(getattr(c, "work_start_date", "") or c.contract_date),
        "decision_day": d_day,
        "decision_month": d_month,
        "decision_year": d_year,
        "decision_date_vn": f"{d_day}/{d_month}/{d_year}",
        "expected_acceptance_date_vn": _format_vn_date(c.expected_acceptance_date or acc_ymd),
        "acc_day": a_day,
        "acc_month": a_month,
        "acc_year": a_year,
        "acceptance_date_vn": f"{a_day}/{a_month}/{a_year}",
        "hkd_name": c.hkd_name,
        "hkd_tax_code": c.hkd_tax_code,
        "hkd_reg_number": c.hkd_reg_number,
        "hkd_address": c.hkd_address,
        "owner_name": c.owner_name,
        "owner_id_card": c.owner_id_card,
        "owner_id_card_date": c.owner_id_card_date,
        "owner_id_card_place": c.owner_id_card_place,
        "owner_phone": c.owner_phone,
        "owner_email": c.owner_email,
        "bank_account": c.bank_account,
        "bank_name": c.bank_name,
        "bank_account_holder": c.bank_account_holder or c.hkd_name,
        "business_lines": business_lines,
        "items": items,
        "total_amount": float(c.total_amount or 0),
        "total_amount_vnd_dot": f"{float(c.total_amount or 0):,.0f}".replace(",", "."),
        "total_amount_words": money.so_tien_bang_chu(c.total_amount or 0),
        "deposit_amount": float(c.deposit_amount or 0),
        "warranty_months": wm,
        "warranty_months_words": _WARRANTY_WORDS.get(wm, str(wm)),
        "pay_on_acceptance_only": bool(c.pay_on_acceptance_only),
        "full_ip_transfer": bool(c.full_ip_transfer),
        "custom_terms": (c.custom_terms or "").strip(),
        "owner_signature_data": _safe_img_src(c.owner_signature_data) if c.is_signed_by_owner else "",
        "owner_face_photo_data": _safe_img_src(c.owner_face_photo_data) if c.is_signed_by_owner else "",
        "owner_signed_date_display": owner_signed_display,
        "inut_wet_stamp_data_uri": _inut_wet_stamp_data_uri() if (c.is_signed_by_inut or c.is_acceptance_signed_by_inut) else "",
        "acc_owner_signature_data": acc_sig,
        "acc_owner_face_photo_data": acc_face,
        "acc_owner_signed_display": acc_signed_display,
        "dkkd_data_uri": _doc_id_to_data_uri(c.dkkd_doc_id),
        "dkkd_extra_data_uri": _doc_id_to_data_uri(c.dkkd_extra_doc_id),
        "id_card_front_data_uri": _doc_id_to_data_uri(c.id_card_front_doc_id),
        "id_card_back_data_uri": _doc_id_to_data_uri(c.id_card_back_doc_id),
        "bank_proof_data_uri": _doc_id_to_data_uri(c.bank_proof_doc_id),
        "deliverable_package_name": c.deliverable_package_name,
        "deliverable_sha256": c.deliverable_sha256,
        "test_summary": c.test_summary,
        "acceptance_notes": c.acceptance_notes,
        "result_photos": result_photos,
        "invoice_number": c.invoice_number,
        "invoice_date": c.invoice_date,
        "vietqr_data_uri": vietqr,
    }


def _render_html_to_pdf(template_name: str, ctx: dict[str, Any]) -> bytes:
    from weasyprint import HTML

    tpl = _jinja.get_template(template_name)
    html_str = tpl.render(**ctx)
    return HTML(string=html_str, base_url=str(TEMPLATES_DIR)).write_pdf()


def render_hkd_decision_pdf(c: HkdContract) -> bytes:
    return _render_html_to_pdf("hkd_quyet_dinh_rd.html", _build_template_context(c, include_vietqr=False))


def render_hkd_contract_pdf(c: HkdContract, *, include_vietqr: bool = True) -> bytes:
    return _render_html_to_pdf("hkd_hop_dong.html", _build_template_context(c, include_vietqr=include_vietqr))


def render_hkd_acceptance_pdf(c: HkdContract) -> bytes:
    return _render_html_to_pdf("hkd_bbnt_ban_giao.html", _build_template_context(c, include_vietqr=False))


def render_hkd_liquidation_pdf(c: HkdContract) -> bytes:
    return _render_html_to_pdf("hkd_thanh_ly.html", _build_template_context(c, include_vietqr=False))


def _evaluate_hkd_checklist(c: HkdContract) -> dict[str, Any]:
    photos = _safe_json_loads(c.result_photos_json, [])
    stage1 = [
        {"key": "dkkd", "label": "Ảnh GCN ĐKHKD & Ngành nghề", "ok": bool(c.dkkd_doc_id)},
        {"key": "owner_sign", "label": "Chủ HKD ký tay eKYC Hợp đồng", "ok": bool(c.is_signed_by_owner)},
        {"key": "owner_face", "label": "Ảnh chân dung eKYC Chủ HKD", "ok": bool(c.owner_face_photo_data or c.owner_face_doc_id)},
        {"key": "inut_sign", "label": "INUT ký số WIN-CA Hợp đồng", "ok": bool(c.is_signed_by_inut)},
    ]
    stage2 = [
        {"key": "deliverable", "label": "Gói mã nguồn & SHA-256 / Test", "ok": bool(c.deliverable_sha256 or c.test_summary)},
        {"key": "result_photos", "label": f"Ảnh chụp kết quả thực tế ({len(photos)} ảnh)", "ok": len(photos) > 0},
        {"key": "acc_owner_sign", "label": "Chủ HKD ký Nghiệm thu & Thanh lý", "ok": bool(c.is_acceptance_signed_by_owner)},
        {"key": "acc_inut_sign", "label": "INUT ký số BBNT & Thanh lý", "ok": bool(c.is_acceptance_signed_by_inut)},
        {"key": "bank_proof", "label": "UNC chuyển khoản TCB 79713 → HKD", "ok": bool(c.bank_proof_doc_id)},
        {"key": "invoice", "label": "Hóa đơn bán hàng điện tử HKD", "ok": bool(c.invoice_doc_id or c.invoice_number)},
    ]
    stage1_ok = all(x["ok"] for x in stage1)
    stage2_ok = all(x["ok"] for x in stage2)
    if stage1_ok and stage2_ok:
        st = "completed"
    elif c.is_signed_by_inut and c.acceptance_enabled:
        st = "acceptance_pending"
    elif c.is_signed_by_inut:
        st = "contract_signed"
    elif c.is_signed_by_owner:
        st = "owner_signed"
    else:
        st = "waiting_owner_sign"
    return {
        "status": st,
        "stage1": stage1,
        "stage2": stage2,
        "stage1_ok": stage1_ok,
        "stage2_ok": stage2_ok,
        "stage1_done": sum(1 for x in stage1 if x["ok"]),
        "stage1_total": len(stage1),
        "stage2_done": sum(1 for x in stage2 if x["ok"]),
        "stage2_total": len(stage2),
    }


def _recompute_status(c: HkdContract) -> dict[str, Any]:
    chk = _evaluate_hkd_checklist(c)
    c.status = chk["status"]
    return chk


def _serialize_partner(p: HkdPartner) -> dict[str, Any]:
    return {
        "id": p.id,
        "code": p.code,
        "name": p.name,
        "tax_code": p.tax_code,
        "reg_number": p.reg_number,
        "reg_date": p.reg_date,
        "address": p.address,
        "owner_name": p.owner_name,
        "owner_id_card": p.owner_id_card,
        "owner_id_card_date": p.owner_id_card_date,
        "owner_id_card_place": p.owner_id_card_place,
        "owner_phone": p.owner_phone,
        "owner_email": p.owner_email,
        "bank_account": p.bank_account,
        "bank_name": p.bank_name,
        "bank_account_holder": p.bank_account_holder,
        "business_lines": _safe_json_loads(p.business_lines_json, []),
        "dkkd_doc_id": p.dkkd_doc_id,
        "dkkd_extra_doc_id": p.dkkd_extra_doc_id,
        "id_card_front_doc_id": p.id_card_front_doc_id,
        "id_card_back_doc_id": p.id_card_back_doc_id,
        "has_cached_ekyc": bool(p.cached_signature_data),
        "notes": p.notes,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def _serialize_contract(c: HkdContract, *, include_detail: bool = False) -> dict[str, Any]:
    chk = _evaluate_hkd_checklist(c)
    base = {
        "id": c.id,
        "partner_id": c.partner_id,
        "contract_code": c.contract_code,
        "decision_code": c.decision_code,
        "contract_category": c.contract_category,
        "accounting_mode": c.accounting_mode,
        "signing_mode": getattr(c, "signing_mode", "ekyc") or "ekyc",
        "title": c.title,
        "project_name": c.project_name,
        "location": c.location,
        "decision_date": c.decision_date,
        "work_start_date": getattr(c, "work_start_date", "") or c.contract_date,
        "contract_date": c.contract_date,
        "expected_acceptance_date": c.expected_acceptance_date,
        "acceptance_date": c.acceptance_date,
        "hkd_name": c.hkd_name,
        "hkd_tax_code": c.hkd_tax_code,
        "hkd_reg_number": c.hkd_reg_number,
        "hkd_address": c.hkd_address,
        "owner_name": c.owner_name,
        "owner_id_card": c.owner_id_card,
        "owner_id_card_date": c.owner_id_card_date,
        "owner_id_card_place": c.owner_id_card_place,
        "owner_phone": c.owner_phone,
        "owner_email": c.owner_email,
        "bank_account": c.bank_account,
        "bank_name": c.bank_name,
        "bank_account_holder": c.bank_account_holder,
        "business_lines": _safe_json_loads(c.business_lines_json, []),
        "total_amount": c.total_amount,
        "deposit_amount": c.deposit_amount,
        "warranty_months": c.warranty_months,
        "pay_on_acceptance_only": c.pay_on_acceptance_only,
        "full_ip_transfer": c.full_ip_transfer,
        "include_rd_decision": c.include_rd_decision,
        "is_signed_by_owner": c.is_signed_by_owner,
        "owner_signed_at": c.owner_signed_at.isoformat() if c.owner_signed_at else None,
        "owner_signed_actual_at": c.owner_signed_actual_at.isoformat() if c.owner_signed_actual_at else None,
        "is_signed_by_inut": c.is_signed_by_inut,
        "inut_signed_at": c.inut_signed_at.isoformat() if c.inut_signed_at else None,
        "acceptance_enabled": c.acceptance_enabled,
        "is_acceptance_signed_by_owner": c.is_acceptance_signed_by_owner,
        "acceptance_owner_signed_at": c.acceptance_owner_signed_at.isoformat() if c.acceptance_owner_signed_at else None,
        "is_acceptance_signed_by_inut": c.is_acceptance_signed_by_inut,
        "acceptance_inut_signed_at": c.acceptance_inut_signed_at.isoformat() if c.acceptance_inut_signed_at else None,
        "status": chk["status"],
        "checklist": chk,
        "portal_token": c.portal_token,
        "portal_url": f"/hkd/{c.portal_token}",
        "drive_synced_at": c.drive_synced_at.isoformat() if c.drive_synced_at else None,
        "drive_folder": c.drive_folder,
        "drive_link": c.drive_link,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }
    if include_detail:
        base.update({
            "items": _safe_json_loads(c.items_json, []),
            "custom_terms": c.custom_terms,
            "note": c.note,
            "owner_signed_ip": c.owner_signed_ip,
            "has_owner_face": bool(c.owner_face_photo_data or c.owner_face_doc_id),
            "owner_signature_data": _safe_img_src(c.owner_signature_data),
            "owner_face_photo_data": _safe_img_src(c.owner_face_photo_data),
            "owner_face_doc_id": c.owner_face_doc_id,
            "contract_pdf_doc_id": c.contract_pdf_doc_id,
            "decision_pdf_doc_id": c.decision_pdf_doc_id,
            "deliverable_package_name": c.deliverable_package_name,
            "deliverable_sha256": c.deliverable_sha256,
            "test_summary": c.test_summary,
            "acceptance_notes": c.acceptance_notes,
            "result_photos": _safe_json_loads(c.result_photos_json, []),
            "acceptance_pdf_doc_id": c.acceptance_pdf_doc_id,
            "liquidation_pdf_doc_id": c.liquidation_pdf_doc_id,
            "dkkd_doc_id": c.dkkd_doc_id,
            "dkkd_extra_doc_id": c.dkkd_extra_doc_id,
            "id_card_front_doc_id": c.id_card_front_doc_id,
            "id_card_back_doc_id": c.id_card_back_doc_id,
            "bank_proof_doc_id": c.bank_proof_doc_id,
            "invoice_doc_id": c.invoice_doc_id,
            "invoice_number": c.invoice_number,
            "invoice_date": c.invoice_date,
        })
    return base


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------


class BusinessLineIn(BaseModel):
    code: str
    name: str
    detail: str = ""
    is_primary: bool = False


class HkdPartnerIn(BaseModel):
    code: str = ""
    name: str
    tax_code: str
    reg_number: str = ""
    reg_date: str = ""
    address: str = ""
    owner_name: str
    owner_id_card: str = ""
    owner_id_card_date: str = ""
    owner_id_card_place: str = "Cục Cảnh sát QLHC về TTXH"
    owner_phone: str = ""
    owner_email: str = ""
    bank_account: str = ""
    bank_name: str = ""
    bank_account_holder: str = ""
    business_lines: list[BusinessLineIn] = Field(default_factory=list)
    notes: str = ""


class HkdWorkPackageIn(BaseModel):
    code: str = ""
    name: str
    scope: str = ""
    kpi: str = ""
    vsic: str = "7212"
    unit: str = "Gói"
    qty: float = 1.0
    unit_price: float = 0.0
    amount: float = 0.0


class HkdContractIn(BaseModel):
    partner_id: int | None = None
    contract_code: str
    decision_code: str = ""
    contract_category: str = "rd_software"
    accounting_mode: str = "rd_expense"
    signing_mode: str = "ekyc"  # ekyc | paper
    title: str
    project_name: str = ""
    location: str = "Đắk Lắk"
    decision_date: str = ""
    work_start_date: str = ""
    contract_date: str
    expected_acceptance_date: str = ""
    acceptance_date: str = ""

    hkd_name: str = ""
    hkd_tax_code: str = ""
    hkd_reg_number: str = ""
    hkd_address: str = ""
    owner_name: str = ""
    owner_id_card: str = ""
    owner_id_card_date: str = ""
    owner_id_card_place: str = "Cục Cảnh sát QLHC về TTXH"
    owner_phone: str = ""
    owner_email: str = ""
    bank_account: str = ""
    bank_name: str = ""
    bank_account_holder: str = ""
    business_lines: list[BusinessLineIn] | None = None

    total_amount: float | None = None
    deposit_amount: float = 0.0
    warranty_months: int = 6
    pay_on_acceptance_only: bool = True
    full_ip_transfer: bool = True
    include_rd_decision: bool = True
    items: list[HkdWorkPackageIn] = Field(default_factory=list)
    custom_terms: str = ""
    note: str = ""

    acceptance_enabled: bool = False
    deliverable_package_name: str = ""
    deliverable_sha256: str = ""
    test_summary: str = ""
    acceptance_notes: str = ""
    invoice_number: str = ""
    invoice_date: str = ""
    owner_signed_at: str | None = None
    acceptance_owner_signed_at: str | None = None


class HkdSignInutIn(BaseModel):
    stage: str = "contract"  # contract | acceptance
    sign_date: str | None = None
    decision_sign_date: str | None = None
    cert_id: str | None = None
    pin: str | None = None
    allow_unsigned_owner: bool = False
    sign_decision: bool = True


class HkdReuseEkycIn(BaseModel):
    stage: str = "contract"  # contract | acceptance
    signed_at: str | None = None


class HkdUnlockIn(BaseModel):
    stage: str = "contract"  # contract | acceptance


class HkdPublicDraftIn(BaseModel):
    owner_name: str | None = None
    owner_id_card: str | None = None
    owner_id_card_date: str | None = None
    owner_id_card_place: str | None = None
    owner_phone: str | None = None
    owner_email: str | None = None
    bank_account: str | None = None
    bank_name: str | None = None
    dkkd_data: str | None = None
    dkkd_extra_data: str | None = None
    id_card_front_data: str | None = None
    id_card_back_data: str | None = None


class HkdPublicSubmitIn(BaseModel):
    stage: str = "contract"  # contract | acceptance
    signature_data: str = ""
    face_photo_data: str = ""
    reuse_previous_ekyc: bool = False
    owner_name: str | None = None
    owner_id_card: str | None = None
    owner_id_card_date: str | None = None
    owner_id_card_place: str | None = None
    owner_phone: str | None = None
    owner_email: str | None = None
    bank_account: str | None = None
    bank_name: str | None = None
    dkkd_data: str | None = None
    dkkd_extra_data: str | None = None
    id_card_front_data: str | None = None
    id_card_back_data: str | None = None


# ---------------------------------------------------------------------------
# Admin API — Danh bạ Hộ Kinh Doanh
# ---------------------------------------------------------------------------


@router.get("/api/hkd/partners")
def list_hkd_partners(
    q: str = Query("", max_length=120),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    rows = db.scalars(select(HkdPartner).order_by(HkdPartner.updated_at.desc(), HkdPartner.id.desc())).all()
    ql = q.strip().lower()
    if ql:
        rows = [
            r for r in rows
            if ql in (r.name or "").lower()
            or ql in (r.tax_code or "").lower()
            or ql in (r.owner_name or "").lower()
            or ql in (r.code or "").lower()
        ]
    return {"items": [_serialize_partner(r) for r in rows], "total": len(rows)}


@router.post("/api/hkd/partners")
def create_hkd_partner(
    body: HkdPartnerIn,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    code = (body.code or "").strip().upper() or f"HKD-{re.sub(r'[^0-9A-Z]', '', body.tax_code.upper())[-6:] or secrets.token_hex(3).upper()}"
    if db.scalar(select(HkdPartner).where(HkdPartner.code == code)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Mã hộ kinh doanh {code} đã tồn tại")
    p = HkdPartner(
        code=code,
        name=body.name.strip(),
        tax_code=body.tax_code.strip(),
        reg_number=body.reg_number.strip(),
        reg_date=body.reg_date.strip(),
        address=body.address.strip(),
        owner_name=body.owner_name.strip(),
        owner_id_card=body.owner_id_card.strip(),
        owner_id_card_date=body.owner_id_card_date.strip(),
        owner_id_card_place=body.owner_id_card_place.strip() or "Cục Cảnh sát QLHC về TTXH",
        owner_phone=body.owner_phone.strip(),
        owner_email=body.owner_email.strip(),
        bank_account=body.bank_account.strip(),
        bank_name=body.bank_name.strip(),
        bank_account_holder=(body.bank_account_holder or body.name).strip(),
        business_lines_json=json.dumps([b.model_dump() for b in body.business_lines], ensure_ascii=False),
        notes=body.notes.strip(),
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    audit.record(db, user.username, user.role, user.ip, "hkd_partner_create", p.code, f"{p.name} ({p.tax_code})")
    return _serialize_partner(p)


@router.put("/api/hkd/partners/{pid}")
def update_hkd_partner(
    pid: int,
    body: HkdPartnerIn,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    p = db.get(HkdPartner, pid)
    if not p:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy Hộ kinh doanh")
    p.name = body.name.strip()
    p.tax_code = body.tax_code.strip()
    p.reg_number = body.reg_number.strip()
    p.reg_date = body.reg_date.strip()
    p.address = body.address.strip()
    p.owner_name = body.owner_name.strip()
    p.owner_id_card = body.owner_id_card.strip()
    p.owner_id_card_date = body.owner_id_card_date.strip()
    p.owner_id_card_place = body.owner_id_card_place.strip() or p.owner_id_card_place
    p.owner_phone = body.owner_phone.strip()
    p.owner_email = body.owner_email.strip()
    p.bank_account = body.bank_account.strip()
    p.bank_name = body.bank_name.strip()
    p.bank_account_holder = (body.bank_account_holder or body.name).strip()
    p.business_lines_json = json.dumps([b.model_dump() for b in body.business_lines], ensure_ascii=False)
    p.notes = body.notes.strip()
    p.updated_at = _now_utc()
    db.commit()
    db.refresh(p)
    audit.record(db, user.username, user.role, user.ip, "hkd_partner_update", p.code, p.name)
    return _serialize_partner(p)


@router.delete("/api/hkd/partners/{pid}")
def delete_hkd_partner(
    pid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    p = db.get(HkdPartner, pid)
    if not p:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy Hộ kinh doanh")
    code = p.code
    db.delete(p)
    db.commit()
    audit.record(db, user.username, user.role, user.ip, "hkd_partner_delete", code, "")
    return {"ok": True}


@router.post("/api/hkd/partners/{pid}/upload-doc")
async def upload_hkd_partner_doc(
    pid: int,
    kind: str = Form(...),  # dkkd | dkkd_extra | id_card_front | id_card_back
    file: UploadFile = File(...),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    p = db.get(HkdPartner, pid)
    if not p:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy Hộ kinh doanh")
    if kind not in {"dkkd", "dkkd_extra", "id_card_front", "id_card_back"}:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Loại tài liệu không hợp lệ")
    raw = await file.read()
    if not raw or len(raw) > 15 * 1024 * 1024:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Tệp trống hoặc vượt quá 15MB")
    ext = Path(file.filename or "upload.jpg").suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp", ".pdf"}:
        ext = ".jpg"
    doc_id = storage.save_upload(raw, suffix=ext)
    if kind == "dkkd":
        p.dkkd_doc_id = doc_id
    elif kind == "dkkd_extra":
        p.dkkd_extra_doc_id = doc_id
    elif kind == "id_card_front":
        p.id_card_front_doc_id = doc_id
    elif kind == "id_card_back":
        p.id_card_back_doc_id = doc_id
    p.updated_at = _now_utc()
    db.commit()
    audit.record(db, user.username, user.role, user.ip, "hkd_partner_upload", p.code, f"{kind} -> {doc_id}")
    return {"ok": True, "kind": kind, "doc_id": doc_id, "partner": _serialize_partner(p)}


# ---------------------------------------------------------------------------
# Admin API — Hợp đồng Hộ Kinh Doanh
# ---------------------------------------------------------------------------


@router.get("/api/hkd/contracts")
def list_hkd_contracts(
    q: str = Query("", max_length=120),
    status_filter: str = Query("", alias="status"),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    rows = db.scalars(select(HkdContract).order_by(HkdContract.contract_date.desc(), HkdContract.id.desc())).all()
    items = [_serialize_contract(r) for r in rows]
    ql = q.strip().lower()
    if ql:
        items = [
            it for it in items
            if ql in (it["contract_code"] or "").lower()
            or ql in (it["hkd_name"] or "").lower()
            or ql in (it["owner_name"] or "").lower()
            or ql in (it["title"] or "").lower()
            or ql in (it["project_name"] or "").lower()
            or ql in (it["hkd_tax_code"] or "").lower()
        ]
    if status_filter:
        items = [it for it in items if it["status"] == status_filter]
    total_value = sum(float(it["total_amount"] or 0) for it in items)
    signed_count = sum(1 for it in items if it["is_signed_by_owner"] and it["is_signed_by_inut"])
    completed_count = sum(1 for it in items if it["status"] == "completed")
    return {
        "items": items,
        "summary": {
            "total_contracts": len(items),
            "total_value": total_value,
            "signed_contracts": signed_count,
            "completed_contracts": completed_count,
        },
    }


@router.post("/api/hkd/contracts")
def create_hkd_contract(
    body: HkdContractIn,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    code = body.contract_code.strip()
    if db.scalar(select(HkdContract).where(HkdContract.contract_code == code)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Số hợp đồng {code} đã tồn tại")

    partner = db.get(HkdPartner, body.partner_id) if body.partner_id else None
    items_data = []
    calc_total = 0.0
    for idx, it in enumerate(body.items, 1):
        amt = float(it.amount or (it.qty * it.unit_price))
        calc_total += amt
        d = it.model_dump()
        d["code"] = d["code"] or f"WP-{idx:02d}"
        d["amount"] = amt
        if not d["unit_price"] and d["qty"]:
            d["unit_price"] = amt / d["qty"]
        items_data.append(d)

    total_amount = float(body.total_amount) if body.total_amount is not None else calc_total
    bl_json = (
        json.dumps([b.model_dump() for b in body.business_lines], ensure_ascii=False)
        if body.business_lines is not None
        else (partner.business_lines_json if partner else "[]")
    )

    c = HkdContract(
        partner_id=partner.id if partner else None,
        contract_code=code,
        decision_code=(body.decision_code or "").strip(),
        contract_category=(body.contract_category or "rd_software").strip(),
        accounting_mode=(body.accounting_mode or "rd_expense").strip(),
        signing_mode=(body.signing_mode or "ekyc").strip().lower(),
        title=body.title.strip(),
        project_name=(body.project_name or body.title).strip(),
        location=(body.location or "Đắk Lắk").strip(),
        decision_date=(body.decision_date or body.contract_date).strip(),
        work_start_date=(body.work_start_date or body.contract_date).strip(),
        contract_date=body.contract_date.strip(),
        expected_acceptance_date=(body.expected_acceptance_date or "").strip(),
        acceptance_date=(body.acceptance_date or body.expected_acceptance_date or "").strip(),
        hkd_name=(body.hkd_name or (partner.name if partner else "")).strip(),
        hkd_tax_code=(body.hkd_tax_code or (partner.tax_code if partner else "")).strip(),
        hkd_reg_number=(body.hkd_reg_number or (partner.reg_number if partner else "")).strip(),
        hkd_address=(body.hkd_address or (partner.address if partner else "")).strip(),
        owner_name=(body.owner_name or (partner.owner_name if partner else "")).strip(),
        owner_id_card=(body.owner_id_card or (partner.owner_id_card if partner else "")).strip(),
        owner_id_card_date=(body.owner_id_card_date or (partner.owner_id_card_date if partner else "")).strip(),
        owner_id_card_place=(body.owner_id_card_place or (partner.owner_id_card_place if partner else "Cục Cảnh sát QLHC về TTXH")).strip(),
        owner_phone=(body.owner_phone or (partner.owner_phone if partner else "")).strip(),
        owner_email=(body.owner_email or (partner.owner_email if partner else "")).strip(),
        bank_account=(body.bank_account or (partner.bank_account if partner else "")).strip(),
        bank_name=(body.bank_name or (partner.bank_name if partner else "")).strip(),
        bank_account_holder=(body.bank_account_holder or (partner.bank_account_holder if partner else "") or body.hkd_name or (partner.name if partner else "")).strip(),
        business_lines_json=bl_json,
        total_amount=total_amount,
        deposit_amount=0.0 if body.pay_on_acceptance_only else float(body.deposit_amount or 0.0),
        warranty_months=int(body.warranty_months),
        pay_on_acceptance_only=bool(body.pay_on_acceptance_only),
        full_ip_transfer=bool(body.full_ip_transfer),
        include_rd_decision=bool(body.include_rd_decision),
        items_json=json.dumps(items_data, ensure_ascii=False),
        custom_terms=body.custom_terms.strip(),
        note=body.note.strip(),
        acceptance_enabled=bool(body.acceptance_enabled),
        deliverable_package_name=body.deliverable_package_name.strip(),
        deliverable_sha256=body.deliverable_sha256.strip(),
        test_summary=body.test_summary.strip(),
        acceptance_notes=body.acceptance_notes.strip(),
        invoice_number=body.invoice_number.strip(),
        invoice_date=body.invoice_date.strip(),
        dkkd_doc_id=partner.dkkd_doc_id if partner else "",
        dkkd_extra_doc_id=partner.dkkd_extra_doc_id if partner else "",
        id_card_front_doc_id=partner.id_card_front_doc_id if partner else "",
        id_card_back_doc_id=partner.id_card_back_doc_id if partner else "",
        portal_token=secrets.token_urlsafe(18),
    )
    _recompute_status(c)
    db.add(c)
    db.commit()
    db.refresh(c)
    audit.record(db, user.username, user.role, user.ip, "hkd_contract_create", c.contract_code, f"{c.hkd_name} · {c.total_amount:,.0f}đ")
    return _serialize_contract(c, include_detail=True)


@router.get("/api/hkd/contracts/{cid}")
def get_hkd_contract(
    cid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    c = db.get(HkdContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng Hộ kinh doanh")
    return _serialize_contract(c, include_detail=True)


@router.put("/api/hkd/contracts/{cid}")
def update_hkd_contract(
    cid: int,
    body: HkdContractIn,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    c = db.get(HkdContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng Hộ kinh doanh")

    new_code = body.contract_code.strip()
    if new_code != c.contract_code and db.scalar(select(HkdContract).where(HkdContract.contract_code == new_code)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Số hợp đồng {new_code} đã tồn tại")

    items_data = []
    calc_total = 0.0
    for idx, it in enumerate(body.items, 1):
        amt = float(it.amount or (it.qty * it.unit_price))
        calc_total += amt
        d = it.model_dump()
        d["code"] = d["code"] or f"WP-{idx:02d}"
        d["amount"] = amt
        if not d["unit_price"] and d["qty"]:
            d["unit_price"] = amt / d["qty"]
        items_data.append(d)

    c.contract_code = new_code
    c.decision_code = (body.decision_code or "").strip()
    c.contract_category = (body.contract_category or "rd_software").strip()
    c.accounting_mode = (body.accounting_mode or "rd_expense").strip()
    c.signing_mode = (body.signing_mode or getattr(c, "signing_mode", "ekyc") or "ekyc").strip().lower()
    c.title = body.title.strip()
    c.project_name = (body.project_name or body.title).strip()
    c.location = (body.location or "Đắk Lắk").strip()
    c.decision_date = (body.decision_date or body.contract_date).strip()
    c.work_start_date = (body.work_start_date or getattr(c, "work_start_date", "") or body.contract_date).strip()
    c.contract_date = body.contract_date.strip()
    c.expected_acceptance_date = (body.expected_acceptance_date or "").strip()
    c.acceptance_date = (body.acceptance_date or body.expected_acceptance_date or "").strip()

    if body.hkd_name:
        c.hkd_name = body.hkd_name.strip()
    if body.hkd_tax_code:
        c.hkd_tax_code = body.hkd_tax_code.strip()
    c.hkd_reg_number = body.hkd_reg_number.strip()
    if body.hkd_address:
        c.hkd_address = body.hkd_address.strip()
    if body.owner_name:
        c.owner_name = body.owner_name.strip()
    c.owner_id_card = body.owner_id_card.strip()
    c.owner_id_card_date = body.owner_id_card_date.strip()
    c.owner_id_card_place = body.owner_id_card_place.strip() or c.owner_id_card_place
    c.owner_phone = body.owner_phone.strip()
    c.owner_email = body.owner_email.strip()
    c.bank_account = body.bank_account.strip()
    c.bank_name = body.bank_name.strip()
    c.bank_account_holder = (body.bank_account_holder or c.hkd_name).strip()
    if body.business_lines is not None:
        c.business_lines_json = json.dumps([b.model_dump() for b in body.business_lines], ensure_ascii=False)

    c.total_amount = float(body.total_amount) if body.total_amount is not None else calc_total
    c.deposit_amount = 0.0 if body.pay_on_acceptance_only else float(body.deposit_amount or 0.0)
    c.warranty_months = int(body.warranty_months)
    c.pay_on_acceptance_only = bool(body.pay_on_acceptance_only)
    c.full_ip_transfer = bool(body.full_ip_transfer)
    c.include_rd_decision = bool(body.include_rd_decision)
    c.items_json = json.dumps(items_data, ensure_ascii=False)
    c.custom_terms = body.custom_terms.strip()
    c.note = body.note.strip()

    c.acceptance_enabled = bool(body.acceptance_enabled)
    c.deliverable_package_name = body.deliverable_package_name.strip()
    c.deliverable_sha256 = body.deliverable_sha256.strip()
    c.test_summary = body.test_summary.strip()
    c.acceptance_notes = body.acceptance_notes.strip()
    c.invoice_number = body.invoice_number.strip()
    c.invoice_date = body.invoice_date.strip()

    # Cho phép điều chỉnh / lùi ngày ký Chủ HKD khớp với ngày Hợp đồng / Nghiệm thu
    if body.owner_signed_at:
        c.owner_signed_at = _parse_sign_date(body.owner_signed_at, c.contract_date)
    if body.acceptance_owner_signed_at:
        c.acceptance_owner_signed_at = _parse_sign_date(body.acceptance_owner_signed_at, c.acceptance_date or c.expected_acceptance_date or c.contract_date)

    _recompute_status(c)
    c.updated_at = _now_utc()
    db.commit()
    db.refresh(c)
    audit.record(db, user.username, user.role, user.ip, "hkd_contract_update", c.contract_code, f"{c.total_amount:,.0f}đ")
    return _serialize_contract(c, include_detail=True)


@router.delete("/api/hkd/contracts/{cid}")
def delete_hkd_contract(
    cid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    c = db.get(HkdContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng Hộ kinh doanh")
    code = c.contract_code
    db.delete(c)
    db.commit()
    audit.record(db, user.username, user.role, user.ip, "hkd_contract_delete", code, "")
    return {"ok": True}


@router.post("/api/hkd/contracts/{cid}/upload-doc")
async def upload_hkd_contract_doc(
    cid: int,
    kind: str = Form(...),  # dkkd | dkkd_extra | id_card_front | id_card_back | bank_proof | invoice | result_photo
    caption: str = Form(""),
    file: UploadFile = File(...),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    c = db.get(HkdContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng Hộ kinh doanh")
    allowed = {"dkkd", "dkkd_extra", "id_card_front", "id_card_back", "bank_proof", "invoice", "result_photo"}
    if kind not in allowed:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Loại chứng từ không hợp lệ")
    raw = await file.read()
    if not raw or len(raw) > 20 * 1024 * 1024:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Tệp trống hoặc vượt quá 20MB")
    ext = Path(file.filename or "upload.jpg").suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp", ".pdf"}:
        ext = ".jpg"
    doc_id = storage.save_upload(raw, suffix=ext)

    partner = db.get(HkdPartner, c.partner_id) if c.partner_id else None
    if kind == "dkkd":
        c.dkkd_doc_id = doc_id
        if partner:
            partner.dkkd_doc_id = doc_id
    elif kind == "dkkd_extra":
        c.dkkd_extra_doc_id = doc_id
        if partner:
            partner.dkkd_extra_doc_id = doc_id
    elif kind == "id_card_front":
        c.id_card_front_doc_id = doc_id
        if partner:
            partner.id_card_front_doc_id = doc_id
    elif kind == "id_card_back":
        c.id_card_back_doc_id = doc_id
        if partner:
            partner.id_card_back_doc_id = doc_id
    elif kind == "bank_proof":
        c.bank_proof_doc_id = doc_id
    elif kind == "invoice":
        c.invoice_doc_id = doc_id
    elif kind == "result_photo":
        photos = _safe_json_loads(c.result_photos_json, [])
        photos.append({
            "doc_id": doc_id,
            "caption": caption.strip() or Path(file.filename or "Ket_qua").stem,
            "filename": file.filename or f"{doc_id}{ext}",
        })
        c.result_photos_json = json.dumps(photos, ensure_ascii=False)

    _recompute_status(c)
    c.updated_at = _now_utc()
    db.commit()
    db.refresh(c)
    audit.record(db, user.username, user.role, user.ip, "hkd_contract_upload", c.contract_code, f"{kind} -> {doc_id}")
    return {"ok": True, "kind": kind, "doc_id": doc_id, "contract": _serialize_contract(c, include_detail=True)}


@router.delete("/api/hkd/contracts/{cid}/result-photos/{idx}")
def delete_hkd_result_photo(
    cid: int,
    idx: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    c = db.get(HkdContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")
    photos = _safe_json_loads(c.result_photos_json, [])
    if idx < 0 or idx >= len(photos):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy ảnh kết quả")
    photos.pop(idx)
    c.result_photos_json = json.dumps(photos, ensure_ascii=False)
    _recompute_status(c)
    c.updated_at = _now_utc()
    db.commit()
    return {"ok": True, "contract": _serialize_contract(c, include_detail=True)}


@router.post("/api/hkd/contracts/{cid}/reuse-owner-ekyc")
def reuse_hkd_owner_ekyc(
    cid: int,
    body: HkdReuseEkycIn = Body(default_factory=HkdReuseEkycIn),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Lấy chữ ký tay & ảnh chân dung eKYC từ kho của Chủ HKD (hoặc từ Đợt 1) dán vào Đợt 1 / Đợt 2."""
    c = db.get(HkdContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")
    partner = db.get(HkdPartner, c.partner_id) if c.partner_id else None

    sig = _safe_img_src(c.owner_signature_data) or (_safe_img_src(partner.cached_signature_data) if partner else "")
    face = _safe_img_src(c.owner_face_photo_data) or (_safe_img_src(partner.cached_face_photo_data) if partner else "")
    face_doc = c.owner_face_doc_id or (partner.cached_face_doc_id if partner else "")

    if not sig:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chưa có chữ ký tay eKYC lưu trong kho của Chủ hộ kinh doanh này")

    if body.stage == "acceptance":
        dt = _parse_sign_date(body.signed_at, c.acceptance_date or c.expected_acceptance_date or c.contract_date)
        c.is_acceptance_signed_by_owner = True
        c.acceptance_owner_signature_data = sig
        c.acceptance_owner_face_photo_data = face
        c.acceptance_owner_signed_at = dt
        c.acceptance_enabled = True
    else:
        dt = _parse_sign_date(body.signed_at, c.contract_date)
        c.is_signed_by_owner = True
        c.owner_signature_data = sig
        c.owner_face_photo_data = face
        c.owner_face_doc_id = face_doc
        c.owner_signed_at = dt
        c.owner_signed_actual_at = _now_utc()

    _recompute_status(c)
    c.updated_at = _now_utc()
    db.commit()
    db.refresh(c)
    audit.record(db, user.username, user.role, user.ip, "hkd_reuse_owner_ekyc", c.contract_code, f"stage={body.stage}")
    return {"ok": True, "contract": _serialize_contract(c, include_detail=True)}


@router.post("/api/hkd/contracts/{cid}/unlock-owner")
def unlock_hkd_owner_sign(
    cid: int,
    body: HkdUnlockIn = Body(default_factory=HkdUnlockIn),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    c = db.get(HkdContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")
    if body.stage == "acceptance":
        c.is_acceptance_signed_by_owner = False
        c.acceptance_owner_signature_data = ""
        c.acceptance_owner_face_photo_data = ""
        c.acceptance_owner_signed_at = None
    else:
        c.is_signed_by_owner = False
        c.owner_signature_data = ""
        c.owner_face_photo_data = ""
        c.owner_signed_at = None
    _recompute_status(c)
    c.updated_at = _now_utc()
    db.commit()
    audit.record(db, user.username, user.role, user.ip, "hkd_unlock_owner", c.contract_code, f"stage={body.stage}")
    return {"ok": True, "contract": _serialize_contract(c, include_detail=True)}


def _upsert_vault_doc(
    db: Session,
    *,
    source_system: str,
    source_external_id: str,
    doc_id: str,
    filename: str,
    doc_type: str,
    note: str,
) -> Document:
    doc = db.scalar(
        select(Document).where(
            Document.source_system == source_system,
            Document.source_external_id == source_external_id,
        )
    )
    if doc:
        doc.doc_id = doc_id
        doc.filename = filename
        doc.signed = True
        doc.note = note
        doc.source_synced_at = _now_utc()
        return doc
    doc = Document(
        doc_id=doc_id,
        filename=filename,
        signer_name="CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT",
        signed=True,
        doc_type=doc_type,
        note=note,
        source_system=source_system,
        source_external_id=source_external_id,
        source_synced_at=_now_utc(),
    )
    db.add(doc)
    return doc


@router.post("/api/hkd/contracts/{cid}/sign-inut")
def sign_hkd_contract_inut(
    cid: int,
    body: HkdSignInutIn | None = Body(None),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    """Ký số WIN-CA Bên A (INUT) theo từng đợt (contract | acceptance), hỗ trợ chọn/lùi ngày ký."""
    c = db.get(HkdContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng Hộ kinh doanh")

    req = body or HkdSignInutIn()
    stage = (req.stage or "contract").strip().lower()
    if stage not in {"contract", "acceptance"}:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "stage phải là 'contract' hoặc 'acceptance'")

    code_clean = c.contract_code.replace("/", "_").replace("Đ", "D").replace("đ", "d")
    safe_code = "".join(ch for ch in code_clean if ch.isalnum() or ch in "-_")
    cert_id = req.cert_id
    pin = ((req.pin or "").strip() or (settings.token_pin or "").strip()) or None

    if stage == "contract":
        if not c.is_signed_by_owner and not req.allow_unsigned_owner:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Chủ Hộ kinh doanh (Bên B) chưa ký tay eKYC trên cổng Portal! Gửi link /hkd/... để Chủ hộ ký trước hoặc bật tùy chọn ký trước.",
            )
        sign_dt = _parse_sign_date(req.sign_date, c.contract_date)
        c_render = copy.copy(c)
        c_render.is_signed_by_inut = True
        c_render.inut_signed_at = sign_dt
        has_wet_stamp = bool(_inut_wet_stamp_data_uri())
        try:
            pdf_contract = render_hkd_contract_pdf(c_render)
            pdf_contract = _sign_hkd_pdf_pyhanko(
                pdf_contract,
                sign_dt,
                location=settings.default_location,
                reason=f"Ký số Hợp đồng HKD {c.contract_code} — {c.title}",
                cert_id=cert_id,
                pin=pin,
                below_name=has_wet_stamp,
            )
        except Exception as exc:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                detail=error_detail("Không thể ký số Hợp đồng Hộ kinh doanh", exc, "ksp.hkd"),
            ) from exc

        c.is_signed_by_inut = True
        c.inut_signed_at = sign_dt
        c.contract_pdf_doc_id = storage.save_upload(pdf_contract, suffix=".pdf")
        _upsert_vault_doc(
            db,
            source_system="hkd_contract",
            source_external_id=f"{c.id}_HD",
            doc_id=c.contract_pdf_doc_id,
            filename=f"Hop_dong_HKD_{safe_code}_DA_KY.pdf",
            doc_type="hop_dong",
            note=f"Hợp đồng HKD {c.contract_code} · {c.hkd_name} ({c.hkd_tax_code}) · {c.total_amount:,.0f}đ · Đã ký số INUT ({sign_dt.strftime('%d/%m/%Y')})",
        )

        # Ký luôn Quyết định phê duyệt Nhiệm vụ R&D (Hướng B) nếu bật
        if c.include_rd_decision and req.sign_decision:
            dec_dt = _parse_sign_date(req.decision_sign_date, c.decision_date or c.contract_date)
            try:
                pdf_dec = render_hkd_decision_pdf(c_render)
                pdf_dec = _sign_hkd_pdf_pyhanko(
                    pdf_dec,
                    dec_dt,
                    location=settings.default_location,
                    reason=f"Phê duyệt Nhiệm vụ R&D {c.decision_code or c.contract_code}",
                    cert_id=cert_id,
                    pin=pin,
                    below_name=has_wet_stamp,
                )
                c.decision_pdf_doc_id = storage.save_upload(pdf_dec, suffix=".pdf")
                _upsert_vault_doc(
                    db,
                    source_system="hkd_contract",
                    source_external_id=f"{c.id}_QD",
                    doc_id=c.decision_pdf_doc_id,
                    filename=f"Quyet_dinh_RD_{safe_code}_DA_KY.pdf",
                    doc_type="van_ban",
                    note=f"Quyết định phê duyệt nhiệm vụ R&D {c.decision_code or c.contract_code} · {c.project_name} · Ký ngày {dec_dt.strftime('%d/%m/%Y')}",
                )
            except Exception as exc:
                logger.warning("Could not sign R&D decision PDF for HKD contract %s: %s", c.id, exc)

        _recompute_status(c)
        c.updated_at = _now_utc()
        db.commit()
        db.refresh(c)
        audit.record(db, user.username, user.role, user.ip, "hkd_sign_inut_contract", c.contract_code, f"sign_dt={sign_dt.isoformat()}")
        return {"ok": True, "stage": "contract", "signed_at": sign_dt.isoformat(), "contract": _serialize_contract(c, include_detail=True)}

    # stage == "acceptance": Ký đồng bộ Biên bản Nghiệm thu & Bàn giao Mã nguồn + Biên bản Thanh lý
    if not c.is_acceptance_signed_by_owner and not req.allow_unsigned_owner:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Chủ HKD chưa ký xác nhận Nghiệm thu & Thanh lý (có thể bấm 'Dùng lại chữ ký eKYC từ kho' hoặc gửi link Portal).",
        )
    acc_dt = _parse_sign_date(req.sign_date, c.acceptance_date or c.expected_acceptance_date or c.contract_date)
    liq_dt = acc_dt + timedelta(minutes=random.randint(7, 19), seconds=random.randint(11, 47))
    has_wet_stamp = bool(_inut_wet_stamp_data_uri())
    c_acc_render = copy.copy(c)
    c_acc_render.is_acceptance_signed_by_inut = True
    try:
        pdf_acc = render_hkd_acceptance_pdf(c_acc_render)
        pdf_acc = _sign_hkd_pdf_pyhanko(
            pdf_acc,
            acc_dt,
            location=settings.default_location,
            reason=f"Nghiệm thu kỹ thuật & bàn giao mã nguồn HĐ {c.contract_code}",
            cert_id=cert_id,
            pin=pin,
            below_name=has_wet_stamp,
        )
        pdf_liq = render_hkd_liquidation_pdf(c_acc_render)
        pdf_liq = _sign_hkd_pdf_pyhanko(
            pdf_liq,
            liq_dt,
            location=settings.default_location,
            reason=f"Thanh lý & xác nhận chuyển giao toàn quyền SHTT HĐ {c.contract_code}",
            cert_id=cert_id,
            pin=pin,
            below_name=has_wet_stamp,
        )
    except Exception as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail=error_detail("Không thể ký số Biên bản Nghiệm thu & Thanh lý HKD", exc, "ksp.hkd"),
        ) from exc

    c.acceptance_enabled = True
    c.is_acceptance_signed_by_inut = True
    c.acceptance_inut_signed_at = acc_dt
    c.acceptance_pdf_doc_id = storage.save_upload(pdf_acc, suffix=".pdf")
    c.liquidation_pdf_doc_id = storage.save_upload(pdf_liq, suffix=".pdf")

    _upsert_vault_doc(
        db,
        source_system="hkd_contract",
        source_external_id=f"{c.id}_BBNT",
        doc_id=c.acceptance_pdf_doc_id,
        filename=f"BBNT_Ban_giao_Source_Code_{safe_code}_DA_KY.pdf",
        doc_type="bbnt",
        note=f"Biên bản Nghiệm thu & Bàn giao Mã nguồn {c.contract_code} · {c.hkd_name} · {c.total_amount:,.0f}đ · Ký ngày {acc_dt.strftime('%d/%m/%Y')}",
    )
    _upsert_vault_doc(
        db,
        source_system="hkd_contract",
        source_external_id=f"{c.id}_TL",
        doc_id=c.liquidation_pdf_doc_id,
        filename=f"Bien_ban_Thanh_ly_Chuyen_giao_IP_{safe_code}_DA_KY.pdf",
        doc_type="hop_dong",
        note=f"Biên bản Thanh lý & Chuyển giao 100% quyền sở hữu trí tuệ {c.contract_code} · {c.hkd_name} · Ký ngày {liq_dt.strftime('%d/%m/%Y')}",
    )

    _recompute_status(c)
    c.updated_at = _now_utc()
    db.commit()
    db.refresh(c)
    audit.record(db, user.username, user.role, user.ip, "hkd_sign_inut_acceptance", c.contract_code, f"acc_dt={acc_dt.isoformat()}")
    return {"ok": True, "stage": "acceptance", "signed_at": acc_dt.isoformat(), "contract": _serialize_contract(c, include_detail=True)}


def _verify_pdf_doc_id(doc_id: str | None) -> dict[str, Any]:
    if not doc_id:
        return {"present": False, "valid": False, "signatures": []}
    p = storage.path_for(doc_id, suffix=".pdf")
    if not p.exists():
        return {"present": False, "valid": False, "signatures": []}
    try:
        res = verify_mod.verify_document(get_settings(), p.read_bytes(), doc_id)
        sigs = res.signatures if hasattr(res, "signatures") else []
        sig_list = []
        all_ok = len(sigs) > 0
        for s in sigs:
            d = s.model_dump() if hasattr(s, "model_dump") else dict(s)
            d["signer_cn"] = d.get("signer_name") or ""
            d["issuer_cn"] = d.get("certificate_issuer") or ""
            d["signed_at"] = d.get("signing_time") or ""
            sig_list.append(d)
            if not (d.get("intact") and d.get("valid")):
                all_ok = False
        return {"present": True, "valid": all_ok, "signatures": sig_list}
    except Exception as exc:
        return {"present": True, "valid": False, "error": str(exc), "signatures": []}


@router.get("/api/hkd/contracts/{cid}/verify-signature")
def verify_hkd_contract_signatures(
    cid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    c = db.get(HkdContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")
    return {
        "contract_code": c.contract_code,
        "decision": _verify_pdf_doc_id(c.decision_pdf_doc_id),
        "contract": _verify_pdf_doc_id(c.contract_pdf_doc_id),
        "acceptance": _verify_pdf_doc_id(c.acceptance_pdf_doc_id),
        "liquidation": _verify_pdf_doc_id(c.liquidation_pdf_doc_id),
    }


@router.post("/api/hkd/contracts/{cid}/sync-drive")
def sync_hkd_contract_drive(
    cid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Đồng bộ trọn bộ hồ sơ Hợp đồng HKD lên Google Drive Kế toán (VAT/Hóa đơn iNut YYYY:QN/Hop_dong_HKD_QN_YYYY/...)."""
    c = db.get(HkdContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")

    _, m_str, y_str = _parse_ymd(c.acceptance_date or c.expected_acceptance_date or c.contract_date)
    q_num = (int(m_str) - 1) // 3 + 1
    safe_code = re.sub(r"[^A-Za-z0-9_-]+", "_", c.contract_code.replace("/", "_").replace("Đ", "D"))
    safe_hkd = re.sub(r"[^A-Za-z0-9_-]+", "_", c.hkd_tax_code or "HKD")
    folder_path = f"VAT/Hóa đơn iNut {y_str}:Q{q_num}/Hop_dong_HKD_Q{q_num}_{y_str}/HDHKD_{safe_code}_{safe_hkd}"

    with tempfile.TemporaryDirectory(prefix="hkd_drive_") as tmpdir:
        tmp = Path(tmpdir)
        exported: list[str] = []

        def _put_pdf(doc_id: str | None, fallback_fn, filename: str):
            p = storage.path_for(doc_id, suffix=".pdf") if doc_id else None
            if p and p.exists():
                (tmp / filename).write_bytes(p.read_bytes())
                exported.append(filename)
            elif fallback_fn:
                (tmp / filename).write_bytes(fallback_fn())
                exported.append(filename)

        if c.include_rd_decision:
            _put_pdf(c.decision_pdf_doc_id, lambda: render_hkd_decision_pdf(c), f"00_Quyet_dinh_RD_{safe_code}.pdf")
        _put_pdf(c.contract_pdf_doc_id, lambda: render_hkd_contract_pdf(c), f"01_Hop_dong_HKD_{safe_code}.pdf")
        if c.acceptance_pdf_doc_id or c.acceptance_enabled:
            _put_pdf(c.acceptance_pdf_doc_id, lambda: render_hkd_acceptance_pdf(c), f"02_BBNT_Ban_giao_Ma_nguon_{safe_code}.pdf")
        if c.liquidation_pdf_doc_id or c.acceptance_enabled:
            _put_pdf(c.liquidation_pdf_doc_id, lambda: render_hkd_liquidation_pdf(c), f"03_Bien_ban_Thanh_ly_IP_{safe_code}.pdf")

        for prefix_name, did in (
            ("04_GCN_DKKD", c.dkkd_doc_id),
            ("04b_GCN_DKKD_Mat_truoc", c.dkkd_extra_doc_id),
            ("05_CCCD_Mat_truoc", c.id_card_front_doc_id),
            ("05b_CCCD_Mat_sau", c.id_card_back_doc_id),
            ("06_Anh_eKYC_Chu_HKD", c.owner_face_doc_id),
            ("07_UNC_Chuyen_khoan", c.bank_proof_doc_id),
            ("08_Hoa_don_dien_tu_HKD", c.invoice_doc_id),
        ):
            fp, _ = _find_doc_file(did)
            if fp and fp.exists():
                fname = f"{prefix_name}{fp.suffix}"
                (tmp / fname).write_bytes(fp.read_bytes())
                exported.append(fname)

        env = dict(os.environ)
        cfg_args: list[str] = []
        if not Path(env.get("HOME", ""), ".config/rclone/rclone.conf").exists() and Path("/home/ksp/.config/rclone/rclone.conf").exists():
            env["HOME"] = "/home/ksp"
            cfg_args = ["--config", "/home/ksp/.config/rclone/rclone.conf"]

        rclone_bin = shutil.which("rclone")
        if not rclone_bin:
            for cand in (Path.home() / ".local/bin/rclone", Path("/home/ksp/.local/bin/rclone")):
                if cand.is_file():
                    rclone_bin = str(cand)
                    break
        if not rclone_bin:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Không tìm thấy công cụ rclone trên máy chủ")

        bind_ip = (getattr(get_settings(), "accountant_drive_bind", "") or "0.0.0.0").strip()
        r_copy = subprocess.run(
            [rclone_bin, *cfg_args, "copy", str(tmp), f"vnmap-drive:{folder_path}", "--transfers", "4", "--bind", bind_ip],
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
        if r_copy.returncode != 0:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Lỗi rclone sync Drive: {r_copy.stderr.strip()[:300]}")

        r_link = subprocess.run(
            [rclone_bin, *cfg_args, "link", f"vnmap-drive:{folder_path}", "--bind", bind_ip],
            capture_output=True,
            text=True,
            timeout=30,
            env=env,
        )
        drive_link = r_link.stdout.strip() if r_link.returncode == 0 else ""

    c.drive_synced_at = _now_utc()
    c.drive_folder = folder_path
    c.drive_link = drive_link
    c.updated_at = _now_utc()
    db.commit()
    audit.record(db, user.username, user.role, user.ip, "hkd_sync_drive", c.contract_code, f"{len(exported)} files -> {folder_path}")
    return {"ok": True, "files": exported, "drive_folder": folder_path, "drive_link": drive_link}


def _serve_hkd_pdf(c: HkdContract, doc_kind: str) -> Response:
    safe_code = re.sub(r"[^A-Za-z0-9_-]+", "_", c.contract_code.replace("/", "_").replace("Đ", "D"))
    kind_map = {
        "decision": (c.decision_pdf_doc_id, render_hkd_decision_pdf, f"Quyet_dinh_RD_{safe_code}.pdf"),
        "contract": (c.contract_pdf_doc_id, render_hkd_contract_pdf, f"Hop_dong_HKD_{safe_code}.pdf"),
        "acceptance": (c.acceptance_pdf_doc_id, render_hkd_acceptance_pdf, f"BBNT_Ban_giao_Source_Code_{safe_code}.pdf"),
        "liquidation": (c.liquidation_pdf_doc_id, render_hkd_liquidation_pdf, f"Bien_ban_Thanh_ly_IP_{safe_code}.pdf"),
    }
    if doc_kind not in kind_map:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Loại tài liệu PDF không hợp lệ")
    doc_id, render_fn, filename = kind_map[doc_kind]
    if doc_id:
        p = storage.path_for(doc_id, suffix=".pdf")
        if p.exists():
            return Response(
                content=p.read_bytes(),
                media_type="application/pdf",
                headers={"Content-Disposition": safe_content_disposition(filename, disposition="inline")},
            )
    pdf_bytes = render_fn(c)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": safe_content_disposition(filename, disposition="inline")},
    )


@router.get("/api/hkd/contracts/{cid}/pdf/{doc_kind}")
def admin_hkd_pdf(
    cid: int,
    doc_kind: str,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    c = db.get(HkdContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")
    return _serve_hkd_pdf(c, doc_kind)


@router.get("/api/hkd/docs/{doc_id}")
def admin_hkd_doc(
    doc_id: str,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    if not re.match(r"^[a-f0-9]{16,64}$", doc_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mã tệp không hợp lệ")
    fp, mime = _find_doc_file(doc_id)
    if not fp:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tệp")
    return Response(content=fp.read_bytes(), media_type=mime)


# ---------------------------------------------------------------------------
# Public Portal — Cổng Ký tay eKYC Online cho Chủ Hộ Kinh Doanh (/hkd/{token})
# ---------------------------------------------------------------------------


@router.get("/api/public/hkd/{token}/pdf/{doc_kind}")
def public_hkd_pdf(token: str, doc_kind: str, db: Session = Depends(get_session)):
    c = db.scalar(select(HkdContract).where(HkdContract.portal_token == token))
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Liên kết hợp đồng không tồn tại")
    return _serve_hkd_pdf(c, doc_kind)


@router.get("/api/public/hkd/{token}/verify")
def public_hkd_verify(token: str, doc: str = Query("contract"), db: Session = Depends(get_session)):
    c = db.scalar(select(HkdContract).where(HkdContract.portal_token == token))
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Liên kết không hợp lệ")
    mapping = {
        "decision": c.decision_pdf_doc_id,
        "contract": c.contract_pdf_doc_id,
        "acceptance": c.acceptance_pdf_doc_id,
        "liquidation": c.liquidation_pdf_doc_id,
    }
    return _verify_pdf_doc_id(mapping.get(doc))


@router.post("/api/public/hkd/{token}/save-draft")
def public_hkd_save_draft(
    token: str,
    body: HkdPublicDraftIn,
    db: Session = Depends(get_session),
):
    c = db.scalar(select(HkdContract).where(HkdContract.portal_token == token))
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Liên kết không hợp lệ")
    if c.is_signed_by_owner and not c.acceptance_enabled:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Hợp đồng đã được ký khóa")

    partner = db.get(HkdPartner, c.partner_id) if c.partner_id else None

    if body.owner_name is not None and body.owner_name.strip():
        c.owner_name = body.owner_name.strip()
    if body.owner_id_card is not None:
        c.owner_id_card = body.owner_id_card.strip()
    if body.owner_id_card_date is not None:
        c.owner_id_card_date = body.owner_id_card_date.strip()
    if body.owner_id_card_place is not None and body.owner_id_card_place.strip():
        c.owner_id_card_place = body.owner_id_card_place.strip()
    if body.owner_phone is not None:
        c.owner_phone = body.owner_phone.strip()
    if body.owner_email is not None:
        c.owner_email = body.owner_email.strip()
    if body.bank_account is not None and body.bank_account.strip():
        c.bank_account = body.bank_account.strip()
    if body.bank_name is not None and body.bank_name.strip():
        c.bank_name = body.bank_name.strip()

    for field_name, val in (
        ("dkkd_doc_id", body.dkkd_data),
        ("dkkd_extra_doc_id", body.dkkd_extra_data),
        ("id_card_front_doc_id", body.id_card_front_data),
        ("id_card_back_doc_id", body.id_card_back_data),
    ):
        if val:
            raw, suffix, _ = _validate_and_decode_data_uri(val)
            did = storage.save_upload(raw, suffix=suffix)
            setattr(c, field_name, did)
            if partner:
                setattr(partner, field_name, did)

    _recompute_status(c)
    c.updated_at = _now_utc()
    db.commit()
    return {"ok": True}


@router.post("/api/public/hkd/{token}/submit-signature")
def public_hkd_submit_signature(
    token: str,
    body: HkdPublicSubmitIn,
    request: Request,
    db: Session = Depends(get_session),
):
    c = db.scalar(select(HkdContract).where(HkdContract.portal_token == token))
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Liên kết không hợp lệ")

    stage = (body.stage or "contract").strip().lower()
    if stage not in {"contract", "acceptance"}:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Giai đoạn ký không hợp lệ")

    partner = db.get(HkdPartner, c.partner_id) if c.partner_id else None
    client_ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() or (request.client.host if request.client else "")

    if stage == "contract":
        if c.is_signed_by_owner:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Hợp đồng đã được Chủ Hộ kinh doanh ký xác nhận")
        if not body.signature_data:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Vui lòng ký tay vào khung chữ ký trước khi xác nhận")
        _, _, clean_sig = _validate_and_decode_data_uri(body.signature_data, max_bytes=3 * 1024 * 1024)

        clean_face = ""
        face_doc_id = ""
        if body.face_photo_data:
            face_raw, face_suf, clean_face = _validate_and_decode_data_uri(body.face_photo_data, max_bytes=8 * 1024 * 1024)
            face_doc_id = storage.save_upload(face_raw, suffix=face_suf)

        # Cập nhật thông tin bổ sung nếu Chủ HKD điền thêm
        if body.owner_name and body.owner_name.strip():
            c.owner_name = body.owner_name.strip()
        if body.owner_id_card is not None and body.owner_id_card.strip():
            c.owner_id_card = body.owner_id_card.strip()
        if body.owner_id_card_date is not None and body.owner_id_card_date.strip():
            c.owner_id_card_date = body.owner_id_card_date.strip()
        if body.owner_id_card_place and body.owner_id_card_place.strip():
            c.owner_id_card_place = body.owner_id_card_place.strip()
        if body.owner_phone is not None and body.owner_phone.strip():
            c.owner_phone = body.owner_phone.strip()
        if body.owner_email is not None and body.owner_email.strip():
            c.owner_email = body.owner_email.strip()
        if body.bank_account and body.bank_account.strip():
            c.bank_account = body.bank_account.strip()
        if body.bank_name and body.bank_name.strip():
            c.bank_name = body.bank_name.strip()

        for field_name, val in (
            ("dkkd_doc_id", body.dkkd_data),
            ("dkkd_extra_doc_id", body.dkkd_extra_data),
            ("id_card_front_doc_id", body.id_card_front_data),
            ("id_card_back_doc_id", body.id_card_back_data),
        ):
            if val:
                raw, suffix, _ = _validate_and_decode_data_uri(val)
                did = storage.save_upload(raw, suffix=suffix)
                setattr(c, field_name, did)
                if partner:
                    setattr(partner, field_name, did)

        # Đồng bộ ngày ký hiển thị theo contract_date (hỗ trợ ngày thỏa thuận trước / lùi ngày), vẫn ghi audit actual_at!
        display_signed_dt = _natural_time_on_date(c.contract_date, 9, 11)
        c.is_signed_by_owner = True
        c.owner_signature_data = clean_sig
        c.owner_face_photo_data = clean_face
        c.owner_face_doc_id = face_doc_id
        c.owner_signed_at = display_signed_dt
        c.owner_signed_actual_at = _now_utc()
        c.owner_signed_ip = client_ip

        if partner:
            partner.cached_signature_data = clean_sig
            if clean_face:
                partner.cached_face_photo_data = clean_face
                partner.cached_face_doc_id = face_doc_id
            if c.owner_id_card:
                partner.owner_id_card = c.owner_id_card
            if c.owner_id_card_date:
                partner.owner_id_card_date = c.owner_id_card_date
            partner.updated_at = _now_utc()

        _recompute_status(c)
        c.updated_at = _now_utc()
        db.commit()
        audit.record(db, f"hkd:{c.hkd_tax_code}", "public", client_ip, "hkd_owner_sign_contract", c.contract_code, f"owner={c.owner_name}")
        return {"ok": True, "stage": "contract", "signed_at": display_signed_dt.isoformat()}

    # stage == "acceptance"
    if not c.acceptance_enabled:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Đợt 2 (Nghiệm thu & Thanh lý) chưa được Bên A mở ký")
    if c.is_acceptance_signed_by_owner:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Biên bản Nghiệm thu & Thanh lý đã được Chủ HKD ký xác nhận")

    if body.reuse_previous_ekyc and c.owner_signature_data:
        clean_sig = _safe_img_src(c.owner_signature_data)
        clean_face = _safe_img_src(c.owner_face_photo_data)
    else:
        if not body.signature_data:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Vui lòng ký tay hoặc chọn dùng lại chữ ký đã xác thực")
        _, _, clean_sig = _validate_and_decode_data_uri(body.signature_data, max_bytes=3 * 1024 * 1024)
        clean_face = ""
        if body.face_photo_data:
            _, _, clean_face = _validate_and_decode_data_uri(body.face_photo_data, max_bytes=8 * 1024 * 1024)
        elif c.owner_face_photo_data:
            clean_face = _safe_img_src(c.owner_face_photo_data)

    acc_ymd = c.acceptance_date or c.expected_acceptance_date or c.contract_date
    acc_signed_dt = _natural_time_on_date(acc_ymd, 14, 16)
    c.is_acceptance_signed_by_owner = True
    c.acceptance_owner_signature_data = clean_sig
    c.acceptance_owner_face_photo_data = clean_face
    c.acceptance_owner_signed_at = acc_signed_dt
    _recompute_status(c)
    c.updated_at = _now_utc()
    db.commit()
    audit.record(db, f"hkd:{c.hkd_tax_code}", "public", client_ip, "hkd_owner_sign_acceptance", c.contract_code, f"owner={c.owner_name}")
    return {"ok": True, "stage": "acceptance", "signed_at": acc_signed_dt.isoformat()}


@router.get("/hkd/{token}", response_class=HTMLResponse)
def public_hkd_portal(token: str, request: Request, db: Session = Depends(get_session)):
    """Cổng ký tay điện tử eKYC di động cho Chủ Hộ Kinh Doanh (2 giai đoạn)."""
    c = db.scalar(select(HkdContract).where(HkdContract.portal_token == token))
    if not c:
        return HTMLResponse(
            "<div style='font-family:sans-serif;max-width:480px;margin:60px auto;text-align:center;padding:24px;'>"
            "<h2>Không tìm thấy hồ sơ Hợp đồng Hộ kinh doanh</h2>"
            "<p style='color:#64748b;'>Liên kết không tồn tại hoặc đã bị thu hồi. Vui lòng liên hệ Công ty CP INUT (0972.768.491).</p></div>",
            status_code=404,
        )

    esc = html.escape
    csp_nonce = getattr(request.state, "csp_nonce", "")
    items = _safe_json_loads(c.items_json, [])
    bls = _safe_json_loads(c.business_lines_json, [])
    photos = _safe_json_loads(c.result_photos_json, [])

    dkkd_thumb = _doc_id_to_data_uri(c.dkkd_doc_id)
    dkkd_extra_thumb = _doc_id_to_data_uri(c.dkkd_extra_doc_id)
    front_thumb = _doc_id_to_data_uri(c.id_card_front_doc_id)
    back_thumb = _doc_id_to_data_uri(c.id_card_back_doc_id)

    bl_badges = "".join(
        f'<span style="display:inline-block;background:{"#0f3d68" if b.get("is_primary") else "#e0f2fe"};color:{"#fff" if b.get("is_primary") else "#0369a1"};padding:2px 7px;border-radius:999px;font-size:11px;font-weight:700;margin:2px 4px 2px 0;">'
        f'{esc(str(b.get("code","")))}{" (Chính)" if b.get("is_primary") else ""} · {esc(str(b.get("name",""))[:48])}</span>'
        for b in bls
    )

    wp_rows = "".join(
        f'<tr>'
        f'<td style="padding:7px 6px;border-bottom:1px solid #e2e8f0;font-weight:700;color:#0f3d68;white-space:nowrap;">{esc(str(it.get("code") or f"WP-{idx:02d}"))}</td>'
        f'<td style="padding:7px 6px;border-bottom:1px solid #e2e8f0;"><div style="font-weight:700;color:#0f172a;">{esc(str(it.get("name","")))}</div>'
        f'<div style="font-size:11px;color:#475569;margin-top:2px;">KPI: {esc(str(it.get("kpi","")))}</div></td>'
        f'<td style="padding:7px 6px;border-bottom:1px solid #e2e8f0;text-align:right;font-weight:700;color:#0f172a;white-space:nowrap;">{float(it.get("amount") or 0):,.0f} đ</td>'
        f'</tr>'
        for idx, it in enumerate(items, 1)
    )

    stage1_signed_html = ""
    if c.is_signed_by_owner:
        sig_src = _safe_img_src(c.owner_signature_data)
        face_src = _safe_img_src(c.owner_face_photo_data)
        s_dt = _to_vn_dt(c.owner_signed_at)
        stage1_signed_html = f"""
        <div style="background:#f0fdf4;border:1.5px solid #86efac;border-radius:12px;padding:14px;text-align:center;">
          <div style="color:#166534;font-weight:800;font-size:14px;">✓ ĐÃ KÝ TAY eKYC HỢP ĐỒNG THÀNH CÔNG</div>
          <div style="display:flex;justify-content:center;align-items:center;gap:16px;margin:10px 0;flex-wrap:wrap;">
            {f'<img src="{sig_src}" style="max-height:72px;max-width:170px;background:#fff;padding:4px;border-radius:6px;border:1px solid #cbd5e1;">' if sig_src else ''}
            {f'<img src="{face_src}" style="width:64px;height:80px;object-fit:cover;border-radius:8px;border:2px solid #0284c7;">' if face_src else ''}
          </div>
          <div style="font-size:12px;color:#334155;">Chủ HKD: <b>{esc(c.owner_name)}</b> · Ngày ký trên HĐ: <b>{s_dt.strftime('%d/%m/%Y %H:%M') if s_dt else _format_vn_date(c.contract_date)}</b></div>
          <div style="font-size:11.5px;color:#0369a1;margin-top:4px;">{'✓ Bên A (INUT JSC) đã ký số WIN-CA hoàn tất Hợp đồng.' if c.is_signed_by_inut else '⏳ Đang chờ Công ty CP INUT ký số WIN-CA xác nhận.'}</div>
        </div>
        """

    stage2_section_html = ""
    if c.acceptance_enabled:
        photos_preview = "".join(
            f'<div style="width:48%;border:1px solid #cbd5e1;border-radius:8px;padding:6px;background:#fff;text-align:center;">'
            f'<img src="{_doc_id_to_data_uri(p.get("doc_id"))}" style="width:100%;height:110px;object-fit:contain;border-radius:4px;">'
            f'<div style="font-size:11px;font-weight:600;color:#334155;margin-top:4px;">{esc(str(p.get("caption","")))}</div></div>'
            for p in photos if isinstance(p, dict) and _doc_id_to_data_uri(p.get("doc_id"))
        )
        if c.is_acceptance_signed_by_owner:
            acc_dt = _to_vn_dt(c.acceptance_owner_signed_at)
            stage2_body = f"""
            <div style="background:#f0fdf4;border:1.5px solid #86efac;border-radius:10px;padding:12px;text-align:center;">
              <div style="color:#166534;font-weight:800;font-size:13.5px;">✓ ĐÃ KÝ XÁC NHẬN NGHIỆM THU &amp; THANH LÝ</div>
              <div style="font-size:12px;color:#334155;margin-top:4px;">Ngày ký: <b>{acc_dt.strftime('%d/%m/%Y %H:%M') if acc_dt else _format_vn_date(c.acceptance_date)}</b></div>
              <div style="margin-top:8px;display:flex;gap:8px;justify-content:center;flex-wrap:wrap;">
                <a href="/api/public/hkd/{esc(token)}/pdf/acceptance" target="_blank" style="padding:7px 12px;background:#0f766e;color:#fff;border-radius:8px;font-size:12px;font-weight:700;text-decoration:none;">📄 Xem BBNT &amp; Mã nguồn</a>
                <a href="/api/public/hkd/{esc(token)}/pdf/liquidation" target="_blank" style="padding:7px 12px;background:#4f46e5;color:#fff;border-radius:8px;font-size:12px;font-weight:700;text-decoration:none;">📄 Xem Biên bản Thanh lý</a>
              </div>
            </div>
            """
        else:
            stage2_body = f"""
            <div style="font-size:12px;color:#334155;margin-bottom:10px;">
              <div>Gói bàn giao: <code>{esc(c.deliverable_package_name or 'inut-ai-edge-v1.0.0-release.zip')}</code></div>
              {f'<div style="margin-top:3px;">SHA-256: <code style="word-break:break-all;">{esc(c.deliverable_sha256)}</code></div>' if c.deliverable_sha256 else ''}
              {f'<div style="margin-top:3px;">Kiểm thử: <b>{esc(c.test_summary)}</b></div>' if c.test_summary else ''}
            </div>
            {f'<div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px;">{photos_preview}</div>' if photos_preview else ''}
            <button type="button" id="btnSignAcceptanceReuse" style="width:100%;padding:12px;background:#0f766e;color:#fff;border:none;border-radius:10px;font-size:13.5px;font-weight:800;cursor:pointer;">
              ✓ DÙNG CHỮ KÝ eKYC ĐÃ XÁC THỰC KÝ NGHIỆM THU &amp; THANH LÝ
            </button>
            """
        stage2_section_html = f"""
        <div class="card" style="border:1.5px solid #99f6e4;background:#f0fdfa;">
          <h3 style="margin:0 0 8px 0;font-size:15px;color:#115e59;">📦 ĐỢT 2: NGHIỆM THU BÀN GIAO MÃ NGUỒN &amp; THANH LÝ ({esc(_format_vn_date(c.acceptance_date or c.expected_acceptance_date))})</h3>
          {stage2_body}
        </div>
        """

    sign_form_html = ""
    if not c.is_signed_by_owner:
        sign_form_html = f"""
        <div class="card">
          <h3 style="margin:0 0 8px 0;font-size:14.5px;color:#0f3d68;">1. Kiểm tra thông tin Chủ Hộ Kinh Doanh &amp; Hồ sơ pháp lý</h3>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
            <div style="grid-column:span 2;">
              <label class="lbl">Họ tên Chủ Hộ Kinh Doanh (*)</label>
              <input id="inOwnerName" class="inp" value="{esc(c.owner_name)}">
            </div>
            <div>
              <label class="lbl">Số CCCD Chủ hộ</label>
              <input id="inOwnerIdCard" class="inp" value="{esc(c.owner_id_card)}" placeholder="12 số CCCD">
            </div>
            <div>
              <label class="lbl">Điện thoại</label>
              <input id="inOwnerPhone" class="inp" value="{esc(c.owner_phone)}">
            </div>
            <div>
              <label class="lbl">Số TK Hộ kinh doanh (*)</label>
              <input id="inBankAcc" class="inp" value="{esc(c.bank_account)}">
            </div>
            <div>
              <label class="lbl">Ngân hàng (*)</label>
              <input id="inBankName" class="inp" value="{esc(c.bank_name)}">
            </div>
          </div>

          <div style="margin-top:10px;padding:10px;background:#f8fafc;border:1px solid #cbd5e1;border-radius:10px;">
            <div style="font-size:12px;font-weight:700;color:#0f172a;margin-bottom:6px;">📑 Hồ sơ GCN ĐKHKD &amp; CCCD đính kèm vào Phụ lục Hợp đồng:</div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
              <div class="upload-tile">
                <div class="ut-title">GCN ĐKHKD (Ngành nghề)</div>
                <div id="prevDkkd" class="ut-box">{f'<img src="{dkkd_thumb}">' if dkkd_thumb else '<span>Chưa tải</span>'}</div>
                <label class="ut-btn">Tải / Đổi ảnh<input type="file" id="upDkkd" accept="image/*" hidden></label>
              </div>
              <div class="upload-tile">
                <div class="ut-title">GCN ĐKHKD (Mặt trước)</div>
                <div id="prevDkkdExtra" class="ut-box">{f'<img src="{dkkd_extra_thumb}">' if dkkd_extra_thumb else '<span>Tùy chọn</span>'}</div>
                <label class="ut-btn">Chụp / Tải ảnh<input type="file" id="upDkkdExtra" accept="image/*" hidden></label>
              </div>
              <div class="upload-tile">
                <div class="ut-title">CCCD Mặt trước</div>
                <div id="prevFront" class="ut-box">{f'<img src="{front_thumb}">' if front_thumb else '<span>Tùy chọn</span>'}</div>
                <label class="ut-btn">Chụp / Tải ảnh<input type="file" id="upFront" accept="image/*" hidden></label>
              </div>
              <div class="upload-tile">
                <div class="ut-title">CCCD Mặt sau</div>
                <div id="prevBack" class="ut-box">{f'<img src="{back_thumb}">' if back_thumb else '<span>Tùy chọn</span>'}</div>
                <label class="ut-btn">Chụp / Tải ảnh<input type="file" id="upBack" accept="image/*" hidden></label>
              </div>
            </div>
          </div>
        </div>

        <div class="card">
          <h3 style="margin:0 0 6px 0;font-size:14.5px;color:#0f3d68;">2. Xác thực khuôn mặt eKYC (Chụp trực tiếp)</h3>
          <p style="font-size:12px;color:#475569;margin:0 0 8px 0;">Chụp 01 ảnh chân dung Chủ Hộ Kinh Doanh tại thời điểm ký để nhúng xác thực vào Hợp đồng.</p>
          <div style="position:relative;background:#0f172a;border-radius:12px;overflow:hidden;min-height:190px;display:flex;align-items:center;justify-content:center;">
            <video id="camVideo" autoplay playsinline muted style="display:none;width:100%;max-height:260px;object-fit:cover;transform:scaleX(-1);"></video>
            <img id="facePreview" style="display:none;width:100%;max-height:260px;object-fit:contain;background:#0f172a;">
            <div id="camPlaceholder" style="color:#cbd5e1;text-align:center;padding:24px;font-size:12.5px;">
              📷 Nhấn <b>Mở Camera eKYC</b> hoặc <b>Chụp ảnh trực tiếp</b> bên dưới
            </div>
          </div>
          <canvas id="faceCanvas" style="display:none;"></canvas>
          <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap;">
            <button type="button" id="btnStartCam" class="btn-sec" style="flex:1;">🎥 Mở Camera eKYC</button>
            <button type="button" id="btnSnapCam" class="btn-pri" style="flex:1;display:none;">📸 Chụp ảnh này</button>
            <label class="btn-sec" style="flex:1;text-align:center;cursor:pointer;">
              📱 Chụp / Chọn ảnh
              <input type="file" id="upFaceFile" accept="image/*" capture="user" hidden>
            </label>
          </div>
          <div id="faceStatus" style="font-size:11.5px;color:#64748b;margin-top:6px;">Chưa có ảnh chân dung eKYC</div>
        </div>

        <div class="card">
          <h3 style="margin:0 0 6px 0;font-size:14.5px;color:#0f3d68;">3. Ký tay điện tử trực tiếp (Chủ {esc(c.hkd_name)})</h3>
          <p style="font-size:12px;color:#475569;margin:0 0 8px 0;">Dùng ngón tay hoặc chuột ký trực tiếp vào khung bên dưới:</p>
          <div style="border:2px dashed #0284c7;border-radius:12px;background:#fff;overflow:hidden;touch-action:none;">
            <canvas id="sigCanvas" width="600" height="220" style="width:100%;height:185px;display:block;cursor:crosshair;"></canvas>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-top:8px;">
            <span style="font-size:11.5px;color:#64748b;">Mực bút xanh · Hỗ trợ cảm ứng điện thoại</span>
            <button type="button" id="btnClearSig" style="padding:5px 12px;border:1px solid #cbd5e1;background:#fff;border-radius:6px;font-size:12px;cursor:pointer;">↺ Xóa ký lại</button>
          </div>

          <label style="display:flex;align-items:flex-start;gap:8px;margin:12px 0;font-size:12px;color:#1e293b;cursor:pointer;">
            <input type="checkbox" id="chkAgree" style="margin-top:2px;width:16px;height:16px;">
            <span>Tôi (<b>{esc(c.owner_name)}</b> — Chủ <b>{esc(c.hkd_name)}</b>) đã đọc kỹ toàn văn Hợp đồng số <b>{esc(c.contract_code)}</b> (ngày <b>{esc(_format_vn_date(c.contract_date))}</b>), đồng ý cơ chế <b>0% tạm ứng – đạt 100% KPI mới thanh toán</b> và <b>chuyển giao 100% toàn quyền sở hữu trí tuệ sang INUT JSC</b>.</span>
          </label>

          <button type="button" id="btnSubmitSign" style="width:100%;padding:14px;background:linear-gradient(135deg,#0f3d68,#0284c7);color:#fff;border:none;border-radius:12px;font-size:14.5px;font-weight:800;cursor:pointer;box-shadow:0 4px 12px rgba(2,132,199,0.3);">
            ✍️ XÁC NHẬN KÝ HỢP ĐỒNG eKYC
          </button>
          <div id="submitMsg" style="margin-top:8px;font-size:12.5px;text-align:center;"></div>
        </div>
        """

    page_html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>Ký Hợp đồng HKD {esc(c.contract_code)} — INUT JSC</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; background:#f1f5f9; color:#0f172a; }}
  .wrap {{ max-width:620px; margin:0 auto; padding:12px 12px 36px; }}
  .hero {{ background:linear-gradient(135deg,#0f3d68 0%,#0369a1 100%); color:#fff; border-radius:16px; padding:16px; margin-bottom:12px; box-shadow:0 6px 20px rgba(15,61,104,0.2); }}
  .card {{ background:#fff; border:1px solid #e2e8f0; border-radius:14px; padding:14px; margin-bottom:12px; box-shadow:0 1px 3px rgba(15,23,42,0.04); }}
  .lbl {{ display:block; font-size:11.5px; font-weight:700; color:#334155; margin-bottom:3px; }}
  .inp {{ width:100%; padding:8px 10px; border:1px solid #cbd5e1; border-radius:8px; font-size:13px; }}
  .btn-pri {{ padding:9px 12px; background:#0284c7; color:#fff; border:none; border-radius:8px; font-size:12.5px; font-weight:700; cursor:pointer; }}
  .btn-sec {{ padding:9px 12px; background:#f8fafc; color:#0f172a; border:1px solid #cbd5e1; border-radius:8px; font-size:12.5px; font-weight:700; cursor:pointer; }}
  .upload-tile {{ background:#fff; border:1px solid #e2e8f0; border-radius:8px; padding:8px; text-align:center; }}
  .ut-title {{ font-size:11px; font-weight:700; color:#334155; margin-bottom:4px; }}
  .ut-box {{ height:76px; border:1.5px dashed #cbd5e1; border-radius:6px; display:flex; align-items:center; justify-content:center; overflow:hidden; font-size:11px; color:#94a3b8; margin-bottom:5px; }}
  .ut-box img {{ width:100%; height:100%; object-fit:contain; }}
  .ut-btn {{ display:inline-block; padding:4px 10px; background:#0284c7; color:#fff; border-radius:6px; font-size:11px; font-weight:700; cursor:pointer; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <div style="font-size:11px;opacity:0.85;text-transform:uppercase;letter-spacing:0.6px;">Cổng Ký Điện Tử Hộ Kinh Doanh · INUT JSC</div>
    <h1 style="margin:4px 0 4px;font-size:17px;line-height:1.3;">{esc(c.title)}</h1>
    <div style="font-size:12px;opacity:0.92;">Số HĐ: <b>{esc(c.contract_code)}</b> · Ngày HĐ: <b>{esc(_format_vn_date(c.contract_date))}</b> · Giá trị: <b>{c.total_amount:,.0f} VNĐ</b></div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">
      <a href="/api/public/hkd/{esc(token)}/pdf/contract" target="_blank" style="padding:7px 12px;background:#fff;color:#0f3d68;border-radius:8px;font-size:12px;font-weight:800;text-decoration:none;">📄 Xem toàn văn Hợp đồng PDF</a>
      {f'<a href="/api/public/hkd/{esc(token)}/pdf/decision" target="_blank" style="padding:7px 12px;background:rgba(255,255,255,0.18);color:#fff;border:1px solid rgba(255,255,255,0.35);border-radius:8px;font-size:12px;font-weight:700;text-decoration:none;">📋 Xem QĐ Phê duyệt R&amp;D</a>' if c.include_rd_decision else ''}
    </div>
  </div>

  <div class="card">
    <div style="font-size:12.5px;line-height:1.5;">
      <div><b>Bên đặt hàng &amp; Chủ sở hữu (Bên A):</b> CÔNG TY CP ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT (MST: 4401053694)</div>
      <div style="margin-top:4px;"><b>Bên thực hiện (Bên B):</b> <b>{esc(c.hkd_name)}</b> (MST: <b>{esc(c.hkd_tax_code)}</b>) · Chủ hộ: <b>{esc(c.owner_name)}</b></div>
      <div style="margin-top:4px;"><b>Tài khoản nhận TT:</b> {esc(c.bank_account)} — {esc(c.bank_name)}</div>
    </div>
    {f'<div style="margin-top:8px;padding-top:8px;border-top:1px dashed #e2e8f0;">{bl_badges}</div>' if bl_badges else ''}

    <div style="margin-top:10px;padding:9px 11px;background:#fef2f2;border-left:3px solid #b91c1c;border-radius:6px;font-size:12px;color:#7f1d1d;">
      <b>⚡ Cơ chế Khoán kết quả:</b> Đặt cọc <b>0 đ (0%)</b> — Nghiệm thu đạt <b>100% KPI</b> mới thanh toán <b>{c.total_amount:,.0f} VNĐ</b> (không đạt KPI = 0 đồng).
    </div>
    <div style="margin-top:6px;padding:9px 11px;background:#eff6ff;border-left:3px solid #0f3d68;border-radius:6px;font-size:12px;color:#1e3a8a;">
      <b>🔐 Quyền Sở hữu Trí tuệ:</b> Chuyển giao <b>100% toàn quyền sở hữu mã nguồn &amp; quyền tác giả (Điều 20, 39 Luật SHTT)</b> sang <b>INUT JSC</b> sau khi thanh toán.
    </div>

    <table style="width:100%;border-collapse:collapse;margin-top:10px;font-size:12px;">
      <thead><tr style="background:#f8fafc;"><th style="text-align:left;padding:6px;border-bottom:1px solid #cbd5e1;">Gói</th><th style="text-align:left;padding:6px;border-bottom:1px solid #cbd5e1;">Nội dung &amp; KPI</th><th style="text-align:right;padding:6px;border-bottom:1px solid #cbd5e1;">Giá trị</th></tr></thead>
      <tbody>{wp_rows}</tbody>
    </table>
  </div>

  {stage1_signed_html}
  {sign_form_html}
  {stage2_section_html}
</div>

<script nonce="{esc(csp_nonce)}">
(function() {{
  const token = {json.dumps(token)};
  let facePhotoData = "";
  let dkkdData = "", dkkdExtraData = "", frontData = "", backData = "";
  let camStream = null;
  let hasDrawn = false;

  const canvas = document.getElementById("sigCanvas");
  if (canvas) {{
    const ctx = canvas.getContext("2d");
    ctx.lineWidth = 2.8;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.strokeStyle = "#0f2a5e";
    let drawing = false;
    const pos = (e) => {{
      const r = canvas.getBoundingClientRect();
      const pt = e.touches ? e.touches[0] : e;
      return {{ x: (pt.clientX - r.left) * (canvas.width / r.width), y: (pt.clientY - r.top) * (canvas.height / r.height) }};
    }};
    const start = (e) => {{ drawing = true; hasDrawn = true; const p = pos(e); ctx.beginPath(); ctx.moveTo(p.x, p.y); if (e.cancelable) e.preventDefault(); }};
    const move = (e) => {{ if (!drawing) return; const p = pos(e); ctx.lineTo(p.x, p.y); ctx.stroke(); if (e.cancelable) e.preventDefault(); }};
    const end = () => {{ drawing = false; }};
    canvas.addEventListener("pointerdown", start);
    canvas.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
    document.getElementById("btnClearSig")?.addEventListener("click", () => {{
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      hasDrawn = false;
    }});
  }}

  function compressImage(file, maxW, cb) {{
    const reader = new FileReader();
    reader.onload = (ev) => {{
      const img = new Image();
      img.onload = () => {{
        let w = img.width, h = img.height;
        if (w > maxW) {{ h = Math.round(h * (maxW / w)); w = maxW; }}
        const c = document.createElement("canvas");
        c.width = w; c.height = h;
        c.getContext("2d").drawImage(img, 0, 0, w, h);
        cb(c.toDataURL("image/jpeg", 0.84));
      }};
      img.src = ev.target.result;
    }};
    reader.readAsDataURL(file);
  }}

  function bindUpload(inputId, boxId, setter) {{
    document.getElementById(inputId)?.addEventListener("change", (e) => {{
      const f = e.target.files?.[0];
      if (!f) return;
      compressImage(f, 1400, (b64) => {{
        setter(b64);
        const box = document.getElementById(boxId);
        if (box) {{
          box.textContent = "";
          const im = document.createElement("img");
          im.src = b64;
          box.appendChild(im);
        }}
      }});
    }});
  }}
  bindUpload("upDkkd", "prevDkkd", (v) => {{ dkkdData = v; }});
  bindUpload("upDkkdExtra", "prevDkkdExtra", (v) => {{ dkkdExtraData = v; }});
  bindUpload("upFront", "prevFront", (v) => {{ frontData = v; }});
  bindUpload("upBack", "prevBack", (v) => {{ backData = v; }});

  const video = document.getElementById("camVideo");
  const facePrev = document.getElementById("facePreview");
  const camPh = document.getElementById("camPlaceholder");
  const btnSnap = document.getElementById("btnSnapCam");
  const faceSt = document.getElementById("faceStatus");

  document.getElementById("btnStartCam")?.addEventListener("click", async () => {{
    try {{
      camStream = await navigator.mediaDevices.getUserMedia({{ video: {{ facingMode: "user", width: {{ ideal: 720 }} }}, audio: false }});
      if (video) {{
        video.srcObject = camStream;
        video.style.display = "block";
      }}
      if (facePrev) facePrev.style.display = "none";
      if (camPh) camPh.style.display = "none";
      if (btnSnap) btnSnap.style.display = "inline-block";
    }} catch (err) {{
      if (faceSt) faceSt.textContent = "Không mở được camera trực tiếp (" + err.message + "). Vui lòng bấm nút 'Chụp / Chọn ảnh'.";
    }}
  }});

  btnSnap?.addEventListener("click", () => {{
    if (!video || !camStream) return;
    const fc = document.getElementById("faceCanvas");
    fc.width = video.videoWidth || 640;
    fc.height = video.videoHeight || 480;
    const fctx = fc.getContext("2d");
    fctx.translate(fc.width, 0);
    fctx.scale(-1, 1);
    fctx.drawImage(video, 0, 0, fc.width, fc.height);
    facePhotoData = fc.toDataURL("image/jpeg", 0.85);
    camStream.getTracks().forEach((t) => t.stop());
    camStream = null;
    video.style.display = "none";
    btnSnap.style.display = "none";
    if (facePrev) {{ facePrev.src = facePhotoData; facePrev.style.display = "block"; }}
    if (faceSt) {{ faceSt.textContent = "✓ Đã chụp ảnh chân dung eKYC sắc nét"; faceSt.style.color = "#166534"; }}
  }});

  document.getElementById("upFaceFile")?.addEventListener("change", (e) => {{
    const f = e.target.files?.[0];
    if (!f) return;
    compressImage(f, 900, (b64) => {{
      facePhotoData = b64;
      if (video) video.style.display = "none";
      if (camPh) camPh.style.display = "none";
      if (facePrev) {{ facePrev.src = b64; facePrev.style.display = "block"; }}
      if (faceSt) {{ faceSt.textContent = "✓ Đã chọn ảnh chân dung eKYC"; faceSt.style.color = "#166534"; }}
    }});
  }});

  document.getElementById("btnSubmitSign")?.addEventListener("click", async () => {{
    const msg = document.getElementById("submitMsg");
    if (!hasDrawn) {{ msg.textContent = "⚠️ Vui lòng ký tay vào khung chữ ký."; msg.style.color = "#b91c1c"; return; }}
    if (!facePhotoData && camStream && btnSnap) {{ btnSnap.click(); }}
    if (!facePhotoData) {{ msg.textContent = "⚠️ Vui lòng chụp hoặc tải 01 ảnh chân dung eKYC trước khi xác nhận."; msg.style.color = "#b91c1c"; return; }}
    if (!document.getElementById("chkAgree")?.checked) {{ msg.textContent = "⚠️ Vui lòng tích xác nhận đã đọc và đồng ý điều khoản Hợp đồng."; msg.style.color = "#b91c1c"; return; }}

    const btn = document.getElementById("btnSubmitSign");
    btn.disabled = true;
    msg.textContent = "⏳ Đang lưu chữ ký tay & ảnh eKYC...";
    msg.style.color = "#0369a1";
    try {{
      const res = await fetch("/api/public/hkd/" + encodeURIComponent(token) + "/submit-signature", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify({{
          stage: "contract",
          signature_data: canvas.toDataURL("image/png"),
          face_photo_data: facePhotoData,
          owner_name: document.getElementById("inOwnerName")?.value || "",
          owner_id_card: document.getElementById("inOwnerIdCard")?.value || "",
          owner_phone: document.getElementById("inOwnerPhone")?.value || "",
          bank_account: document.getElementById("inBankAcc")?.value || "",
          bank_name: document.getElementById("inBankName")?.value || "",
          dkkd_data: dkkdData || null,
          dkkd_extra_data: dkkdExtraData || null,
          id_card_front_data: frontData || null,
          id_card_back_data: backData || null
        }})
      }});
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Lỗi gửi chữ ký");
      msg.textContent = "✓ Ký Hợp đồng thành công! Đang tải lại...";
      msg.style.color = "#166534";
      setTimeout(() => location.reload(), 800);
    }} catch (err) {{
      btn.disabled = false;
      msg.textContent = "❌ " + err.message;
      msg.style.color = "#b91c1c";
    }}
  }});

  document.getElementById("btnSignAcceptanceReuse")?.addEventListener("click", async () => {{
    const btn = document.getElementById("btnSignAcceptanceReuse");
    btn.disabled = true;
    btn.textContent = "⏳ Đang ký xác nhận Nghiệm thu & Thanh lý...";
    try {{
      const res = await fetch("/api/public/hkd/" + encodeURIComponent(token) + "/submit-signature", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify({{ stage: "acceptance", reuse_previous_ekyc: true }})
      }});
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Lỗi ký nghiệm thu");
      location.reload();
    }} catch (err) {{
      btn.disabled = false;
      alert("Lỗi: " + err.message);
    }}
  }});
}})();
</script>
</body>
</html>
"""
    return HTMLResponse(page_html)
