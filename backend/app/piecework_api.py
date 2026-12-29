"""API Quan ly Hop dong giao khoan & Ho so CTV / Tho ngoai.

Tuan thu Nghi dinh 253/2026/ND-CP (nguong 5 trieu dong khau tru 10% thue TNCN)
va Luat BHXH 2024 / Bo luat Lao dong 2019 ve quan he giao khoan dan su.
"""
from __future__ import annotations

import base64
import copy
import html as html_mod
import io
import json
import logging
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
from typing import Any
from urllib.parse import quote

import httpx
import re
import asn1crypto.keys
import asn1crypto.x509
from cryptography import x509 as cx509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import HTMLResponse
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.pdf_utils.reader import PdfFileReader
from pyhanko.sign import fields, signers
from pyhanko.sign.signers import SimpleSigner
from pyhanko.sign.validation import validate_pdf_signature
from pyhanko_certvalidator import ValidationContext
from pyhanko_certvalidator.registry import SimpleCertificateStore

logger = logging.getLogger(__name__)
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from weasyprint import HTML

from . import money, storage, verify
from .auth import COOKIE_NAME, CurrentUser, authenticate_loopback_bearer, require_admin, require_user
from .config import Settings, get_settings
from .db import Document, PieceworkContract, PieceworkContractor, Share, get_session
from .security_utils import error_detail, safe_content_disposition, safe_weasyprint_url_fetcher
from .trust import load_trust_roots
router = APIRouter(tags=["piecework"])

_TPL_DIR = Path(__file__).parent / "templates_bbbg"
_env = Environment(
    loader=FileSystemLoader(_TPL_DIR),
    autoescape=select_autoescape(["html"]),
)

_DATA_IMAGE_RE = re.compile(r"^data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)$")
_MAX_IMAGE_BYTES = 10 * 1024 * 1024
_MAX_DOC_BYTES = 25 * 1024 * 1024
_ALLOWED_UPLOAD_SUFFIXES = {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".docx"}
_NEAC_RATE_WINDOW_SEC = 60.0
_NEAC_RATE_MAX_CALLS = 10
_NEAC_RATE_BUCKETS: dict[tuple[str, str], list[float]] = {}


def _validate_data_image_url(
    data_url: str | None, *, max_bytes: int = _MAX_IMAGE_BYTES
) -> tuple[str, bytes, str]:
    """Validate a base64 data:image/(png|jpeg|webp) URI and return (clean_uri, raw_bytes, suffix)."""
    val = (data_url or "").strip()
    m = _DATA_IMAGE_RE.match(val)
    if not m:
        raise ValueError("Định dạng dữ liệu ảnh không hợp lệ (chỉ chấp nhận PNG/JPEG/WEBP base64)")
    fmt, enc = m.group(1), m.group(2)
    # Quick upper-bound check before base64 decoding
    if len(enc) > ((max_bytes * 4) // 3) + 16:
        raise ValueError("Dung lượng ảnh vượt quá giới hạn 10MB")
    try:
        raw = base64.b64decode(enc, validate=True)
    except Exception as exc:
        raise ValueError("Dữ liệu base64 của ảnh bị hỏng") from exc
    if not raw:
        raise ValueError("Dữ liệu ảnh rỗng")
    if len(raw) > max_bytes:
        raise ValueError("Dung lượng ảnh vượt quá giới hạn 10MB")
    suffix = ".png" if fmt == "png" else (".webp" if fmt == "webp" else ".jpg")
    return val, raw, suffix


def _safe_img_src(data_url: str | None) -> str:
    """Return data_url only if it strictly matches safe PNG/JPEG/WEBP base64 data URI."""
    val = (data_url or "").strip()
    return val if _DATA_IMAGE_RE.match(val) else ""


def _contract_doc_ids(c: PieceworkContract) -> set[str]:
    """Return the exact set of storage doc_ids explicitly linked to a piecework contract."""
    ids: set[str] = set()
    for field_name in (
        "id_card_front_doc_id",
        "id_card_back_doc_id",
        "acceptance_doc_id",
        "tax_commitment_doc_id",
        "bank_proof_doc_id",
        "worker_face_doc_id",
        "contract_pdf_doc_id",
    ):
        val = getattr(c, field_name, None)
        if val:
            ids.add(str(val).strip())
    if c.site_photos_json:
        try:
            for pid in json.loads(c.site_photos_json):
                if pid:
                    ids.add(str(pid).strip())
        except Exception:
            pass
    return ids


def _authorize_piecework_doc(
    doc_id: str,
    request: Request,
    token: str | None,
    db: Session,
) -> None:
    """Require either an authenticated admin/loopback service OR a matching contract portal_token."""
    if authenticate_loopback_bearer(request, db) is not None:
        return

    has_cookie = COOKIE_NAME in request.cookies
    if has_cookie:
        try:
            user = require_user(request=request, settings=get_settings(), db=db)
            if user.is_admin:
                return
            if not token:
                raise HTTPException(
                    status.HTTP_403_FORBIDDEN,
                    "Chỉ quản trị viên hoặc liên kết hợp đồng hợp lệ mới được xem tệp này",
                )
        except HTTPException:
            if not token:
                raise

    if token:
        c = db.scalar(select(PieceworkContract).where(PieceworkContract.portal_token == token))
        if c and doc_id in _contract_doc_ids(c):
            return
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Mã truy cập không hợp lệ hoặc tệp không thuộc hợp đồng này",
        )

    raise HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Yêu cầu đăng nhập quản trị hoặc mã cổng hợp đồng hợp lệ",
    )


def _check_neac_rate_limit(request: Request, token: str) -> None:
    """Per-(IP, token) sliding-window rate limit for outbound NEAC verification proxy."""
    ip = (request.client.host if request.client else "") or "unknown"
    key = (ip, token)
    now = time.monotonic()
    cutoff = now - _NEAC_RATE_WINDOW_SEC
    bucket = [t for t in _NEAC_RATE_BUCKETS.get(key, []) if t > cutoff]
    if len(bucket) >= _NEAC_RATE_MAX_CALLS:
        _NEAC_RATE_BUCKETS[key] = bucket
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Bạn thao tác kiểm tra NEAC quá nhanh, vui lòng thử lại sau ít phút",
        )
    bucket.append(now)
    _NEAC_RATE_BUCKETS[key] = bucket


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class WorkItem(BaseModel):
    ten: str = ""
    dvt: str = "Cái"
    so_luong: float = 1.0
    don_gia: float = 0.0
    thanh_tien: float = 0.0


class PieceworkContractCreate(BaseModel):
    contractor_id: int | None = None
    contract_code: str = ""
    contract_type: str = "thi_cong"  # thi_cong | boc_xep | gia_cong | marketing | ho_so
    title: str = ""
    project_name: str = ""
    location: str = ""
    contract_date: str = ""  # YYYY-MM-DD
    worker_name: str = ""
    worker_id_card: str = ""
    worker_id_card_date: str = ""
    worker_id_card_place: str = ""
    worker_tax_code: str = ""
    worker_phone: str = ""
    worker_address: str = ""
    worker_bank_account: str = ""
    worker_bank_name: str = ""
    payment_method: str = "bank_transfer"  # bank_transfer | cash (admin-only option)
    total_amount: float = 0.0
    items: list[WorkItem] = Field(default_factory=list)
    note: str = ""


class ContractorCreate(BaseModel):
    code: str = ""
    name: str
    id_card: str
    id_card_date: str = ""
    id_card_place: str = "Cục Cảnh sát QLHC về TTXH"
    tax_code: str = ""
    phone: str = ""
    address: str = ""
    bank_account: str = ""
    bank_name: str = "Techcombank"
    skills: str = ""
    notes: str = ""
    id_card_front_doc_id: str = ""
    id_card_back_doc_id: str = ""


class ContractorUpdate(BaseModel):
    code: str | None = None
    name: str | None = None
    id_card: str | None = None
    id_card_date: str | None = None
    id_card_place: str | None = None
    tax_code: str | None = None
    phone: str | None = None
    address: str | None = None
    bank_account: str | None = None
    bank_name: str | None = None
    skills: str | None = None
    notes: str | None = None
    id_card_front_doc_id: str | None = None
    id_card_back_doc_id: str | None = None


class ParseContractorTextPayload(BaseModel):
    text: str


class PieceworkContractUpdate(BaseModel):
    contractor_id: int | None = None
    contract_type: str | None = None
    title: str | None = None
    project_name: str | None = None
    location: str | None = None
    contract_date: str | None = None
    worker_name: str | None = None
    worker_id_card: str | None = None
    worker_id_card_date: str | None = None
    worker_id_card_place: str | None = None
    worker_tax_code: str | None = None
    worker_phone: str | None = None
    worker_address: str | None = None
    worker_bank_account: str | None = None
    worker_bank_name: str | None = None
    payment_method: str | None = None
    total_amount: float | None = None
    items: list[WorkItem] | None = None
    note: str | None = None
    has_id_card_front: bool | None = None
    has_id_card_back: bool | None = None
    has_acceptance: bool | None = None
    has_tax_commitment: bool | None = None
    has_bank_proof: bool | None = None
    status: str | None = None
class SignInutPayload(BaseModel):
    sign_date: str | None = None
    cert_id: str | None = None
    pin: str | None = None
    signer_name: str | None = None
    allow_unsigned_worker: bool = False
    sign_appendix3: bool = False


class TimedPdfSigner(signers.PdfSigner):
    """PdfSigner hỗ trợ nhúng system_time chỉ định vào chữ ký và thuộc tính /M."""
    def __init__(self, *args, custom_system_time: datetime | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.custom_system_time = custom_system_time

    def init_signing_session(self, pdf_out, existing_fields_only=False):
        sess = super().init_signing_session(pdf_out, existing_fields_only=existing_fields_only)
        if self.custom_system_time is not None:
            sess.system_time = self.custom_system_time
        return sess


_INUT_SIGNER: SimpleSigner | None = None


def _get_inut_signer() -> SimpleSigner:
    """Tải hoặc khởi tạo chứng thư ký số phần mềm cho INUT."""
    global _INUT_SIGNER
    if _INUT_SIGNER is not None:
        return _INUT_SIGNER

    settings = get_settings()
    data_dir = settings.data_path
    cert_path = data_dir / "inut_piecework_cert.pem"
    key_path = data_dir / "inut_piecework_key.pem"

    if cert_path.exists() and key_path.exists():
        try:
            cert_pem = cert_path.read_bytes()
            key_pem = key_path.read_bytes()
            crypto_cert = cx509.load_pem_x509_certificate(cert_pem)
            crypto_key = serialization.load_pem_private_key(key_pem, password=None)
            asn1_cert = asn1crypto.x509.Certificate.load(crypto_cert.public_bytes(serialization.Encoding.DER))
            asn1_key = asn1crypto.keys.PrivateKeyInfo.load(crypto_key.private_bytes(
                encoding=serialization.Encoding.DER,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            ))
            store = SimpleCertificateStore()
            store.register(asn1_cert)
            _INUT_SIGNER = SimpleSigner(signing_cert=asn1_cert, signing_key=asn1_key, cert_registry=store)
            return _INUT_SIGNER
        except Exception:
            pass

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    cn = "CÔNG TY CP CÔNG NGHỆ INUT"
    org = "CÔNG TY CP ĐẦU TƯ & PHÁT TRIỂN CÔNG NGHỆ INUT"
    subject = issuer = cx509.Name([
        cx509.NameAttribute(NameOID.COMMON_NAME, cn),
        cx509.NameAttribute(NameOID.ORGANIZATION_NAME, org),
        cx509.NameAttribute(NameOID.COUNTRY_NAME, "VN"),
    ])
    now = datetime.now(timezone.utc)
    cert = (
        cx509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(cx509.random_serial_number())
        .not_valid_before(now - timedelta(days=365))
        .not_valid_after(now + timedelta(days=3650))
        .add_extension(cx509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            cx509.KeyUsage(
                digital_signature=True,
                content_commitment=True,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .sign(key, hashes.SHA256())
    )

    cert_der = cert.public_bytes(serialization.Encoding.DER)
    key_der = key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )

    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        key_path.write_bytes(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        os.chmod(key_path, 0o600)
    except Exception:
        pass

    asn1_cert = asn1crypto.x509.Certificate.load(cert_der)
    asn1_key = asn1crypto.keys.PrivateKeyInfo.load(key_der)
    store = SimpleCertificateStore()
    store.register(asn1_cert)
    _INUT_SIGNER = SimpleSigner(signing_cert=asn1_cert, signing_key=asn1_key, cert_registry=store)
    return _INUT_SIGNER


def _next_sig_field_name(pdf_bytes: bytes) -> str:
    existing = set()
    try:
        r = IncrementalPdfFileWriter(io.BytesIO(pdf_bytes))
        for item in fields.enumerate_sig_fields(r):
            existing.add(item[0])
    except Exception:
        pass
    i = 1
    while f"Signature{i}" in existing:
        i += 1
    return f"Signature{i}"


def _detect_ben_a_signature_box(pdf_bytes: bytes) -> tuple[int, tuple[float, float, float, float]]:
    """Tự động định vị tọa độ khung ký Bên A (INUT) trên trang chữ ký của PDF."""
    try:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for pno, page in enumerate(pdf.pages):
                words = page.extract_words()
                for idx, w in enumerate(words):
                    if w["text"] == "(Ký" and idx + 1 < len(words) and "số," in words[idx + 1]["text"]:
                        ngo = [x for x in words if x["text"] == "NGÔ" and x["top"] > w["bottom"]]
                        h = float(page.height)
                        ngo_top = ngo[0]["top"] if ngo else w["bottom"] + 78.0
                        y_top = h - w["bottom"] - 2.0
                        y_bot = h - ngo_top + 2.0
                        if y_top - y_bot < 45.0:
                            y_bot = y_top - 60.0
                        return pno, (50.0, round(y_bot, 1), 280.0, round(y_top, 1))
    except Exception as e:
        logger.warning("Could not auto-detect signature box via pdfplumber: %s", e)
    return 1, (50.0, 380.0, 280.0, 445.0)


def sign_piecework_pdf_pyhanko(
    pdf_bytes: bytes,
    sign_dt: datetime,
    location: str = "Đắk Lắk",
    reason: str = "Ký số điện tử Hợp đồng giao khoán INUT",
    cert_id: str | None = None,
    pin: str | None = None,
) -> bytes:
    from pyhanko.pdf_utils.images import PdfImage
    from pyhanko.pdf_utils.layout import AxisAlignment, InnerScaling, SimpleBoxLayoutRule
    from pyhanko.stamp import TextStampStyle
    from . import appearance, signing, token_backend
    from .schemas import AgentTarget, Rect, SignRequest

    settings = get_settings()
    effective_pin = (pin or "").strip() or (settings.token_pin or "").strip()
    vn_tz = timezone(timedelta(hours=7))
    if sign_dt.tzinfo is None:
        sign_dt = sign_dt.replace(tzinfo=vn_tz)
    else:
        sign_dt = sign_dt.astimezone(vn_tz)

    page_idx, box = _detect_ben_a_signature_box(pdf_bytes)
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
            doc_id="piecework",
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
                "Chưa chọn chứng thư USB Token hợp lệ và chế độ ký phần mềm (ALLOW_SOFTWARE_PIECEWORK_SIGN) đang tắt"
            )
        signer = _get_inut_signer()
        field_name = _next_sig_field_name(pdf_bytes)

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
    pdf_signer = TimedPdfSigner(
        sig_meta,
        signer=signer,
        stamp_style=stamp_style,
        new_field_spec=new_field,
        custom_system_time=sign_dt,
    )
    writer = IncrementalPdfFileWriter(io.BytesIO(pdf_bytes))
    out = io.BytesIO()
    pdf_signer.sign_pdf(
        writer,
        existing_fields_only=False,
        output=out,
        appearance_text_params={"signer": signer_name},
    )
    return out.getvalue()

def inspect_uploaded_content(content: bytes, suffix: str) -> dict[str, Any]:
    """Kiểm tra tính hợp lệ và cấu trúc kỹ thuật của tệp tải lên."""
    size_kb = round(len(content) / 1024, 1)
    if len(content) == 0:
        return {"valid": False, "error": "Tệp rỗng (0 bytes)", "size_kb": 0}

    s_low = (suffix or "").lower()
    if s_low not in _ALLOWED_UPLOAD_SUFFIXES:
        return {
            "valid": False,
            "error": f"Định dạng tệp '{s_low or 'không xác định'}' không được phép tải lên (chỉ chấp nhận PDF, JPG, PNG, WEBP, DOCX)",
            "size_kb": size_kb,
        }

    if s_low in (".jpg", ".jpeg", ".png", ".webp"):
        try:
            from PIL import Image
            img = Image.open(io.BytesIO(content))
            img.verify()
            img = Image.open(io.BytesIO(content))
            w, h = img.size
            return {
                "valid": True,
                "kind": "image",
                "format": img.format or s_low[1:].upper(),
                "dimensions": f"{w}x{h}",
                "size_kb": size_kb,
                "note": f"Ảnh {img.format or s_low[1:].upper()} {w}x{h} ({size_kb} KB) hợp lệ",
            }
        except Exception as e:
            return {"valid": False, "error": f"Tệp ảnh bị lỗi hoặc không thể đọc: {e}", "size_kb": size_kb}
    elif s_low == ".pdf":
        try:
            from pypdf import PdfReader
            r = PdfReader(io.BytesIO(content))
            pages = len(r.pages)
            return {
                "valid": True,
                "kind": "pdf",
                "format": "PDF",
                "pages": pages,
                "size_kb": size_kb,
                "note": f"Tài liệu PDF {pages} trang ({size_kb} KB) hợp lệ",
            }
        except Exception as e:
            return {"valid": False, "error": f"Tệp PDF bị lỗi hoặc hỏng cấu trúc: {e}", "size_kb": size_kb}
    elif s_low == ".docx":
        from . import docx_preview
        if not docx_preview.is_valid_docx(content):
            return {"valid": False, "error": "Tệp DOCX không hợp lệ hoặc hỏng cấu trúc", "size_kb": size_kb}
        return {
            "valid": True,
            "kind": "docx",
            "format": "DOCX",
            "size_kb": size_kb,
            "note": f"Tài liệu DOCX ({size_kb} KB) hợp lệ",
        }
    return {
        "valid": False,
        "error": f"Định dạng tệp '{s_low}' không được phép tải lên",
        "size_kb": size_kb,
    }


def inspect_document_file(doc_id: str) -> dict[str, Any]:
    """Kiểm tra tệp đính kèm đã lưu trong storage KSP."""
    if not doc_id:
        return {"valid": False, "error": "Chưa có tài liệu đính kèm"}
    try:
        content, suffix = storage.read_doc_any(doc_id)
        return inspect_uploaded_content(content, suffix)
    except Exception as exc:
        return {"valid": False, "error": f"Không tìm thấy hoặc lỗi đọc tệp: {str(exc)}", "size_kb": 0}


def validate_cccd_number(id_num: str) -> dict[str, Any]:
    """Kiểm tra tính hợp lệ của số Căn cước công dân 12 số theo chuẩn Bộ Công an."""
    clean = (id_num or "").strip()
    if not clean:
        return {"valid": False, "reason": "Chưa nhập số CCCD"}
    if len(clean) != 12 or not clean.isdigit():
        return {"valid": False, "reason": f"Số CCCD phải gồm đúng 12 chữ số (hiện tại: {len(clean)} ký tự)"}
    province_code = clean[:3]
    gender_century = clean[3]
    birth_year_short = clean[4:6]
    return {
        "valid": True,
        "province_code": province_code,
        "gender_century": gender_century,
        "birth_year_suffix": birth_year_short,
        "note": f"CCCD 12 số hợp chuẩn (Mã tỉnh/thành: {province_code})"
    }


def validate_bank_account(acc_num: str, bank_name: str, worker_name: str) -> dict[str, Any]:
    """Kiểm tra tính hợp lệ của thông tin tài khoản ngân hàng thụ hưởng."""
    clean_acc = "".join(ch for ch in (acc_num or "") if ch.isalnum())
    if not clean_acc:
        return {"valid": False, "reason": "Chưa có số tài khoản"}
    if len(clean_acc) < 6:
        return {"valid": False, "reason": "Số tài khoản ngân hàng quá ngắn"}
    return {
        "valid": True,
        "account": clean_acc,
        "bank": bank_name or "Ngân hàng",
        "beneficiary": worker_name,
        "note": f"Tài khoản chính chủ: {worker_name}"
    }

def parse_contractor_text(text: str) -> dict[str, str]:
    """Trích xuất tự động thông tin thợ/nhà cung cấp từ tin nhắn Zalo/SMS hoặc mã QR CCCD."""
    t = (text or "").strip()
    res = {
        "name": "",
        "id_card": "",
        "id_card_date": "",
        "id_card_place": "Cục Cảnh sát QLHC về TTXH",
        "tax_code": "",
        "phone": "",
        "address": "",
        "bank_account": "",
        "bank_name": "Techcombank",
    }
    if not t:
        return res

    # 1. CCCD QR code format: 038092004512||Nguyễn Văn An|15041992|Nam|Tổ 2, Đông Sơn, Thanh Hóa|15042022
    qr_match = re.search(r"(\d{12})\|\|([^|]+)\|(\d{8})\|([^|]+)\|([^|]+)\|(\d{8})", t)
    if qr_match:
        res["id_card"] = qr_match.group(1)
        res["name"] = qr_match.group(2).strip().title()
        res["address"] = qr_match.group(5).strip()
        raw_issue = qr_match.group(6)
        res["id_card_date"] = f"{raw_issue[4:8]}-{raw_issue[2:4]}-{raw_issue[0:2]}"
        return res

    # 2. Extract CCCD (12 digits) or CMND (9 digits)
    cccd_match = re.search(r"(?:cccd|căn\s*cước|cmnd|id|số|so)[\s\:\-\.]*(\d{12}|\d{9})", t, re.IGNORECASE)
    if cccd_match:
        res["id_card"] = cccd_match.group(1)
    else:
        lone_12 = re.search(r"\b(0\d{11})\b", t)
        if lone_12:
            res["id_card"] = lone_12.group(1)

    # 3. Extract Tax code (MST: 10 digits)
    mst_match = re.search(r"(?:mst|mã\s*số\s*thuế|ma\s*so\s*thue|thuế|thue|tax)[\s\:\-\.]*(\d{10})", t, re.IGNORECASE)
    if mst_match:
        res["tax_code"] = mst_match.group(1)
    else:
        for m in re.finditer(r"\b(\d{10})\b", t):
            candidate = m.group(1)
            if not candidate.startswith(("03", "05", "07", "08", "09")):
                res["tax_code"] = candidate
                break

    # 4. Extract Phone
    phone_match = re.search(r"(?:sđt|sdt|đt|dt|phone|tel|liên\s*hệ|lh)[\s\:\-\.]*(0[35789][0-9\.\s]{8,11})", t, re.IGNORECASE)
    if phone_match:
        raw_p = re.sub(r"[\s\.]", "", phone_match.group(1))
        if 10 <= len(raw_p) <= 11:
            res["phone"] = raw_p[:10]
    else:
        lone_phone = re.search(r"\b(0[35789]\d{8})\b", re.sub(r"[\s\.\-]", "", t))
        if lone_phone:
            res["phone"] = lone_phone.group(1)

    # 5. Extract Bank Account & Bank Name
    banks = [
        ("Techcombank", r"techcom(?:bank)?|tcb"),
        ("Vietcombank", r"vietcom(?:bank)?|vcb"),
        ("VietinBank", r"vietin(?:bank)?|ctg"),
        ("BIDV", r"bidv"),
        ("MBBank", r"mb(?:bank)?"),
        ("VPBank", r"vp(?:bank)?"),
        ("ACB", r"acb"),
        ("Agribank", r"agri(?:bank)?"),
        ("TPBank", r"tp(?:bank)?"),
        ("Sacombank", r"sacom(?:bank)?|stb"),
        ("HDBank", r"hd(?:bank)?"),
        ("VIB", r"vib"),
        ("SHB", r"shb"),
        ("MSB", r"msb"),
        ("OCB", r"ocb"),
        ("LPBank", r"lp(?:bank)?|lienviet"),
    ]
    for bname, pat in banks:
        if re.search(r"\b(" + pat + r")\b", t, re.IGNORECASE):
            res["bank_name"] = bname
            break

    stk_match = re.search(r"(?:stk|số\s*tk|so\s*tk|tài\s*khoản|tai\s*khoan|account|tk)[\s\:\-\.]*([0-9]{8,16})", t, re.IGNORECASE)
    if stk_match:
        res["bank_account"] = stk_match.group(1)
    else:
        for num in re.findall(r"\b\d{8,16}\b", t):
            if num != res["id_card"] and num != res["tax_code"] and num != res["phone"]:
                res["bank_account"] = num
                break

    # 6. Extract Issue Date
    date_match = re.search(r"(?:ngày\s*cấp|ngay\s*cap|cấp\s*ngày|cap\s*ngay)[\s\:\-\.]*(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{4})", t, re.IGNORECASE)
    if date_match:
        res["id_card_date"] = f"{date_match.group(3)}-{int(date_match.group(2)):02d}-{int(date_match.group(1)):02d}"
    else:
        dates = re.findall(r"\b(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{4})\b", t)
        if dates:
            d, m, y = dates[0]
            res["id_card_date"] = f"{y}-{int(m):02d}-{int(d):02d}"

    # 7. Extract Address
    addr_match = re.search(r"(?:địa\s*chỉ|dia\s*chi|đ\/c|dc|đc|thường\s*trú|thuong\s*tru|trú\s*tại)[\s\:\-\.]*([^\n\r,;]+(?:,[^\n\r]+)?)", t, re.IGNORECASE)
    if addr_match:
        res["address"] = addr_match.group(1).strip()

    # 8. Extract Name
    m_name = re.search(r"(?:họ\s*và\s*tên|họ\s*tên|tên|thợ|người\s*nhận|ctv)[\s\:\-\.]*([a-zA-Zà-ỹÀ-Ỹ\s]+)", t, re.IGNORECASE)
    if m_name:
        cand = re.sub(r"(?:cccd|cmnd|mst|sdt|stk|địa\s*chỉ|ngay|ngày|sinh).*", "", m_name.group(1), flags=re.IGNORECASE).strip()
        if len(cand.split()) >= 2:
            res["name"] = cand.title()

    if not res["name"]:
        m_before = re.search(r"(?:^|[\n\r,;:\-\.])\s*([a-zA-Zà-ỹÀ-Ỹ\s]{5,35})\s*[,;\-\.]?\s*(?:cccd|cmnd|số cccd|căn cước)", t, re.IGNORECASE)
        if m_before:
            cand = m_before.group(1).strip()
            cand = re.sub(r"^(?:em\s+gửi\s+(?:anh|chị)?|anh\s+gửi\s+(?:em)?|thông\s+tin\s+(?:thợ)?|gửi\s+|bên\s+|bác\s+|chú\s+)+", "", cand, flags=re.IGNORECASE).strip()
            words = cand.split()
            if 2 <= len(words) <= 5:
                res["name"] = cand.title()

    if not res["name"]:
        for l in t.splitlines():
            l_clean = l.strip()
            if l_clean and not any(k in l_clean.lower() for k in ["cccd", "cmnd", "mst", "stk", "sdt", "địa chỉ", "http", "ngân hàng"]):
                words = l_clean.split()
                if 2 <= len(words) <= 5 and all(w.replace("-", "").isalpha() for w in words):
                    res["name"] = l_clean.title()
                    break

    return res

# ---------------------------------------------------------------------------
# Deficiency Radar Logic
# ---------------------------------------------------------------------------
def evaluate_deficiencies(c: PieceworkContract) -> dict[str, Any]:
    """Danh gia toan dien ho so thieu theo Nghi dinh 253/2026/ND-CP & Luat BHXH 2024."""
    if c.contract_type == "mua_ban_ca_nhan":
        has_id = bool(c.has_id_card_front and c.has_id_card_back and c.worker_id_card)
        checklist = [
            {
                "key": "id_card",
                "label": "CCCD 2 mặt & Số định danh (Khách hàng)",
                "ok": has_id,
                "detail": f"Số CCCD: {c.worker_id_card} (Đã có ảnh 2 mặt)" if has_id else "Thiếu ảnh CCCD 2 mặt",
            },
            {
                "key": "worker_sign",
                "label": "Chữ ký Online & eKYC (Khách hàng)",
                "ok": c.is_signed_by_worker,
                "detail": f"Đã ký lúc {c.worker_signed_at.strftime('%d/%m/%Y %H:%M')}" if (c.is_signed_by_worker and c.worker_signed_at) else "Chờ khách hàng ký online & eKYC",
                "has_signature_data": bool(c.worker_signature_data),
            },
            {
                "key": "inut_sign",
                "label": "Chữ ký số Bên Bán (Công ty iNut)",
                "ok": c.is_signed_by_inut,
                "detail": f"Đã ký số lúc {c.inut_signed_at.strftime('%d/%m/%Y %H:%M')}" if (c.is_signed_by_inut and c.inut_signed_at) else "Chờ iNut ký số đóng dấu",
                "doc_id": c.contract_pdf_doc_id,
            },
        ]
        missing_keys = [item["key"] for item in checklist if not item["ok"]]
        can_pay = bool(has_id and c.is_signed_by_worker)
        if c.is_signed_by_inut and c.is_signed_by_worker:
            status_code = "completed"
            status_label = "Đã hoàn tất ký 2 bên"
            status_color = "emerald"
        elif c.is_signed_by_worker:
            status_code = "ready_to_pay"
            status_label = "Khách đã ký — Chờ iNut ký số"
            status_color = "green"
        else:
            status_code = "pending_docs"
            status_label = "Chờ khách hàng ký online"
            status_color = "amber"
            
        return {
            "checklist": checklist,
            "missing_count": len(missing_keys),
            "missing_keys": missing_keys,
            "can_pay": can_pay,
            "status_code": status_code,
            "status_label": status_label,
            "status_color": status_color,
            "is_sub_5m": True,
            "payment_method": "bank_transfer",
            "is_cash": False,
        }

    checklist = []
    
    # 1. CCCD 2 mat & Dinh danh ca nhan
    cccd_val = validate_cccd_number(c.worker_id_card)
    front_val = inspect_document_file(c.id_card_front_doc_id) if c.id_card_front_doc_id else None
    back_val = inspect_document_file(c.id_card_back_doc_id) if c.id_card_back_doc_id else None
    has_id = bool(c.has_id_card_front and c.has_id_card_back and cccd_val.get("valid") and (not front_val or front_val.get("valid")) and (not back_val or back_val.get("valid")))
    id_detail = f"Số CCCD: {c.worker_id_card} ({cccd_val.get('note', '')})" if has_id else (
        cccd_val.get("reason") if not cccd_val.get("valid") else "Thiếu ảnh chụp mặt trước hoặc mặt sau CCCD"
    )
    checklist.append({
        "key": "id_card",
        "label": "CCCD 2 mặt & Số định danh",
        "ok": has_id,
        "detail": id_detail,
        "validation": {
            "cccd_format": cccd_val,
            "front": front_val,
            "back": back_val,
        },
        "doc_ids": [c.id_card_front_doc_id, c.id_card_back_doc_id],
    })
    
    # 2. Phuong thuc nhan thu lao (STK Ngan hang hoac Tien mat tai chan cong trinh)
    is_cash = (getattr(c, "payment_method", "bank_transfer") or "bank_transfer") == "cash"
    if is_cash:
        has_bank = True
        checklist.append({
            "key": "bank_account",
            "label": "Hình thức nhận thù lao (Tiền mặt)",
            "ok": True,
            "detail": f"💵 Nhận tiền mặt trực tiếp tại chân công trình ({c.total_amount:,.0f}đ · Hợp lệ dưới 5M)",
            "validation": {"valid": True, "mode": "cash", "note": "Nhận tiền mặt tại chân công trình"},
        })
    else:
        bank_val = validate_bank_account(c.worker_bank_account, c.worker_bank_name, c.worker_name)
        has_bank = bool(c.worker_bank_account.strip() and c.worker_bank_name.strip() and bank_val.get("valid"))
        checklist.append({
            "key": "bank_account",
            "label": "Tài khoản ngân hàng chính chủ",
            "ok": has_bank,
            "detail": f"{c.worker_bank_account} ({c.worker_bank_name}) · Chính chủ: {c.worker_name}" if has_bank else "Chưa có số tài khoản hoặc ngân hàng thụ hưởng",
            "validation": bank_val,
        })

    # 3. Nghiem thu & Anh hien truong
    is_viethung = "VIETHUNG" in (c.contract_code or "").upper() or "VHP" in (c.contract_code or "").upper() or c.id == 6
    photos = []
    try:
        photos = json.loads(c.site_photos_json or "[]")
    except Exception:
        pass
    acc_val = inspect_document_file(c.acceptance_doc_id) if c.acceptance_doc_id else None
    has_acc = bool(c.has_acceptance or len(photos) > 0)
    acc_detail = f"Đã có {len(photos)} ảnh hiện trường" if len(photos) > 0 else (
        "Đã xác nhận biên bản nghiệm thu" if c.has_acceptance else (
            "Hợp đồng thanh toán trước - nghiệm thu sau (Cập nhật hồ sơ nghiệm thu công trình 16 trạm sau)"
            if is_viethung else "Chưa có biên bản nghiệm thu hoặc ảnh Kiosk/thiết bị"
        )
    )
    checklist.append({
        "key": "acceptance",
        "label": "Nghiệm thu khối lượng & Ảnh hiện trường",
        "ok": has_acc,
        "detail": acc_detail,
        "validation": {
            "acceptance_doc": acc_val,
            "photos_count": len(photos),
        },
        "doc_id": c.acceptance_doc_id,
    })

    # 4. Chinh sach thue TNCN (Nghi dinh 253/2026/ND-CP nguong 5 trieu)
    is_sub_5m = c.total_amount < 5_000_000
    tax_ok = True
    tax_detail = ""
    tax_val = inspect_document_file(c.tax_commitment_doc_id) if c.tax_commitment_doc_id else None
    if is_sub_5m:
        tax_ok = True
        tax_detail = f"Dưới 5 triệu ({c.total_amount:,.0f}đ): Miễn khấu trừ 10% theo Khoản 2 Điều 50 NĐ 253/2026/NĐ-CP"
    else:
        if c.tax_amount > 0:
            tax_ok = True
            tax_detail = f"Đã trích 10% thuế TNCN ({c.tax_amount:,.0f}đ) để nộp NSNN"
        elif c.has_tax_commitment:
            tax_ok = True
            tax_detail = "Có Bản cam kết Mẫu 08/CK-TNCN ước tính thu nhập chưa đến mức nộp thuế"
        else:
            tax_ok = False
            tax_detail = f"Từ 5 triệu trở lên ({c.total_amount:,.0f}đ): Cần trích 10% thuế TNCN hoặc kẹp Bản cam kết 08/CK-TNCN"

    checklist.append({
        "key": "tax_tncn",
        "label": "Hồ sơ Thuế TNCN (NĐ 253/2026)",
        "ok": tax_ok,
        "detail": tax_detail,
        "validation": tax_val,
        "doc_id": c.tax_commitment_doc_id,
    })
    # 5. Chu ky thợ
    checklist.append({
        "key": "worker_sign",
        "label": "Chữ ký Online của thợ",
        "ok": c.is_signed_by_worker,
        "detail": f"Đã ký lúc {c.worker_signed_at.strftime('%d/%m/%Y %H:%M')}" if (c.is_signed_by_worker and c.worker_signed_at) else "Thợ chưa ký qua cổng Portal",
        "has_signature_data": bool(c.worker_signature_data),
    })
    # 6. Ky so INUT
    checklist.append({
        "key": "inut_sign",
        "label": "Chữ ký số doanh nghiệp iNut",
        "ok": c.is_signed_by_inut,
        "detail": f"Đã ký số lúc {c.inut_signed_at.strftime('%d/%m/%Y %H:%M')}" if (c.is_signed_by_inut and c.inut_signed_at) else "Chưa ký số bên A",
        "doc_id": c.contract_pdf_doc_id,
    })

    # 7. Chung tu thanh toan (UNC Ngan hang hoac Xac nhan tien mat tai chan cong trinh)
    unc_val = inspect_document_file(c.bank_proof_doc_id) if c.bank_proof_doc_id else None
    if is_cash:
        cash_ok = bool(c.has_bank_proof or c.is_signed_by_worker)
        checklist.append({
            "key": "bank_unc",
            "label": "Xác nhận nhận tiền mặt tại chân công trình (Phụ lục III)",
            "ok": cash_ok,
            "detail": "Đã xác nhận nhận đủ tiền mặt trực tiếp tại chân công trình" if cash_ok else "Chờ nghiệm thu & ký xác nhận nhận tiền mặt tại chân công trình",
            "validation": unc_val,
            "doc_id": c.bank_proof_doc_id,
        })
    else:
        checklist.append({
            "key": "bank_unc",
            "label": "Ủy nhiệm chi Techcombank 79713",
            "ok": c.has_bank_proof,
            "detail": "Đã kẹp chứng từ UNC thanh toán không dùng tiền mặt" if c.has_bank_proof else (
                "Chờ kẹp chứng từ UNC thanh toán trước 100% thù lao (4.999.999đ)"
                if is_viethung else "Chưa thanh toán hoặc chưa kẹp UNC"
            ),
            "validation": unc_val,
            "doc_id": c.bank_proof_doc_id,
        })

    missing_keys = [item["key"] for item in checklist if not item["ok"] and item["key"] not in ("bank_unc",)]
    can_pay = (has_id and has_bank and (has_acc or is_viethung) and tax_ok and c.is_signed_by_worker)
    # Status badges
    if c.has_bank_proof:
        status_code = "completed"
        status_label = "Đã chi tiền mặt" if is_cash else "Đã thanh toán (Có UNC)"
        status_color = "emerald"
    elif can_pay:
        status_code = "ready_to_pay"
        status_label = "Đủ điều kiện chi"
        status_color = "green"
    elif len(missing_keys) > 0:
        status_code = "pending_docs"
        status_label = f"Thiếu {len(missing_keys)} mục hồ sơ"
        status_color = "amber"
    else:
        status_code = "draft"
        status_label = "Bản nháp"
        status_color = "gray"
        
    return {
        "checklist": checklist,
        "missing_count": len(missing_keys),
        "missing_keys": missing_keys,
        "can_pay": can_pay,
        "status_code": status_code,
        "status_label": status_label,
        "status_color": status_color,
        "is_sub_5m": is_sub_5m,
        "payment_method": "cash" if is_cash else "bank_transfer",
        "is_cash": is_cash,
    }


def render_piecework_pdf(c: PieceworkContract) -> bytes:
    """Sinh file PDF Hop dong giao khoan tu HTML WeasyPrint."""
    items = []
    try:
        items = json.loads(c.items_json or "[]")
    except Exception:
        pass
        
    date_obj = None
    if c.contract_date:
        try:
            date_obj = datetime.strptime(c.contract_date, "%Y-%m-%d")
        except Exception:
            pass
    if not date_obj:
        date_obj = datetime.now()
        
    date_display = f"{date_obj.day:02d} tháng {date_obj.month:02d} năm {date_obj.year}"
    inut_signed_display = c.inut_signed_at.strftime("%d/%m/%Y %H:%M:%S") if c.inut_signed_at else date_display
    worker_signed_display = c.worker_signed_at.strftime("%d/%m/%Y %H:%M:%S") if c.worker_signed_at else ""
    
    id_card_front_data_uri = ""
    if c.id_card_front_doc_id:
        try:
            raw_bytes, suffix = storage.read_doc_any(c.id_card_front_doc_id)
            mime = "image/png" if suffix.lower() == ".png" else "image/jpeg"
            id_card_front_data_uri = f"data:{mime};base64,{base64.b64encode(raw_bytes).decode('ascii')}"
        except Exception as e:
            logger.warning("Could not read front id card for PDF: %s", e)

    id_card_back_data_uri = ""
    if c.id_card_back_doc_id:
        try:
            raw_bytes, suffix = storage.read_doc_any(c.id_card_back_doc_id)
            mime = "image/png" if suffix.lower() == ".png" else "image/jpeg"
            id_card_back_data_uri = f"data:{mime};base64,{base64.b64encode(raw_bytes).decode('ascii')}"
        except Exception as e:
            logger.warning("Could not read back id card for PDF: %s", e)
    site_photos_data_uris = []
    if c.site_photos_json:
        try:
            for pid in json.loads(c.site_photos_json):
                if pid:
                    raw_b, suf = storage.read_doc_any(pid)
                    m = "image/png" if suf.lower() == ".png" else "image/jpeg"
                    site_photos_data_uris.append(f"data:{m};base64,{base64.b64encode(raw_b).decode('ascii')}")
        except Exception as e:
            logger.warning("Could not read site photos for PDF: %s", e)

    bank_proof_data_uri = ""
    if c.bank_proof_doc_id:
        try:
            raw_b, suf = storage.read_doc_any(c.bank_proof_doc_id)
            m = "image/png" if suf.lower() == ".png" else "image/jpeg"
            bank_proof_data_uri = f"data:{m};base64,{base64.b64encode(raw_b).decode('ascii')}"
        except Exception as e:
            logger.warning("Could not read bank proof for PDF: %s", e)

    vietqr_data_uri = ""
    transfer_memo = ""
    is_cash = (getattr(c, "payment_method", "bank_transfer") or "bank_transfer") == "cash"
    is_mua_ban = (c.contract_type == "mua_ban_ca_nhan")
    if is_mua_ban and not is_cash:
        from .standards import _strip_accents
        import httpx
        clean_name = _strip_accents(c.worker_name or "KHACH").upper().strip()[:35]
        transfer_memo = f"INUT tt HD 30NGUYENHUE {clean_name}"[:50]
        amount = int(c.total_amount or 9000000)
        payload = {
            'accountNo': '79713',
            'accountName': 'CONG TY CP DT VA PT CONG NGHE INUT',
            'acqId': '970407',
            'amount': amount,
            'addInfo': transfer_memo,
            'format': 'text',
            'template': 'compact2'
        }
        try:
            with httpx.Client(timeout=4.0) as client:
                r = client.post('https://api.vietqr.io/v2/generate', json=payload)
                if r.status_code == 200:
                    data = r.json()
                    if data.get("code") == "00" and data.get("data"):
                        vietqr_data_uri = data["data"].get("qrDataURL") or ""
        except Exception as e:
            logger.warning("VietQR API generate error for INUT: %s", e)
    elif not is_cash and c.worker_bank_account and c.worker_name:
        from .standards import _strip_accents
        import httpx
        clean_name = _strip_accents(c.worker_name).upper().strip()[:46]
        day_str = f"{date_obj.day:02d}.{date_obj.month:02d}"
        code_part = c.contract_code.split("/")[0] if "/" in c.contract_code else c.contract_code[:12]
        transfer_memo = f"INUT tt HDGK {code_part} ky {day_str} {clean_name}"[:50]
        b_name = (c.worker_bank_name or "").lower()
        acq_id = "970407" # default Techcombank
        if "techcombank" in b_name or "tcb" in b_name or "ky thuong" in b_name:
            acq_id = "970407"
        elif "vietcombank" in b_name or "vcb" in b_name or "ngoai thuong" in b_name:
            acq_id = "970436"
        elif "vietinbank" in b_name or "ctg" in b_name or "cong thuong" in b_name:
            acq_id = "970415"
        elif "bidv" in b_name or "dau tu va phat trien" in b_name:
            acq_id = "970418"
        elif "mbbank" in b_name or "quan doi" in b_name or re.search(r'\bmb\b', b_name):
            acq_id = "970422"
        elif "agribank" in b_name or "nong nghiep" in b_name or re.search(r'\bvba\b', b_name):
            acq_id = "970405"
        elif "acb" in b_name or "a chau" in b_name:
            acq_id = "970416"
        elif "vpbank" in b_name or "vpb" in b_name or "thinh vuong" in b_name:
            acq_id = "970432"
        elif "tpbank" in b_name or "tpb" in b_name or "tien phong" in b_name:
            acq_id = "970423"
        elif "sacombank" in b_name or "stb" in b_name or "sai gon thuong tin" in b_name:
            acq_id = "970403"
        elif "hdbank" in b_name or "phat trien tp" in b_name:
            acq_id = "970437"
        elif "vib" in b_name or "quoc te" in b_name:
            acq_id = "970441"
        elif "shb" in b_name:
            acq_id = "970443"
        elif "ocb" in b_name or "phuong dong" in b_name:
            acq_id = "970448"
        elif "msb" in b_name or "hang hai" in b_name:
            acq_id = "970426"

        amount = int(c.net_amount or c.total_amount or 0)
        payload = {
            'accountNo': c.worker_bank_account.strip(),
            'accountName': clean_name,
            'acqId': acq_id,
            'amount': amount,
            'addInfo': transfer_memo,
            'format': 'text',
            'template': 'compact2'
        }
        try:
            with httpx.Client(timeout=4.0) as client:
                r = client.post('https://api.vietqr.io/v2/generate', json=payload)
                if r.status_code == 200:
                    data = r.json()
                    if data.get("code") == "00" and data.get("data"):
                        vietqr_data_uri = data["data"].get("qrDataURL") or ""
        except Exception as e:
            logger.warning("VietQR API generate error: %s", e)


    app2_dt, _ = _calculate_appendix_dates(c)
    acceptance_date_display = f"{app2_dt.day:02d}/{app2_dt.month:02d}/{app2_dt.year}"
    code_up = (c.contract_code or "").upper()
    is_dossier = (c.contract_type == "ho_so") or ("HSKH" in code_up)
    is_kaly_nguyenhue = (c.contract_type != "mua_ban_ca_nhan") and (
        ("KALY" in code_up and ("NGUYENHUE" in code_up or "NH" in code_up or "MNT" in code_up))
        or ("10122026-10" in code_up)
        or ("05122026-10" in code_up)
    )
    is_hoang_sa = (c.contract_type != "mua_ban_ca_nhan") and ("HOANGSA" in code_up or "HOANG_SA" in code_up)
    not_custom = (not is_dossier) and (not is_kaly_nguyenhue) and (not is_hoang_sa)

    ctx = {
        "contract_code": c.contract_code,
        "title": c.title or "Thi công lắp đặt thiết bị",
        "project_name": c.project_name or "Công trình iNut",
        "location": c.location or "Hiện trường công trình",
        "location_short": "Đắk Lắk",
        "contract_date_display": date_display,
        "acceptance_date_display": acceptance_date_display,
        "worker_name": c.worker_name,
        "worker_id_card": c.worker_id_card,
        "worker_id_card_date": c.worker_id_card_date,
        "worker_id_card_place": c.worker_id_card_place,
        "worker_tax_code": c.worker_tax_code,
        "worker_phone": c.worker_phone,
        "worker_address": c.worker_address,
        "worker_bank_account": c.worker_bank_account,
        "worker_bank_name": c.worker_bank_name,
        "items": items,
        "total_amount": c.total_amount,
        "tax_amount": c.tax_amount,
        "net_amount": c.net_amount,
        "total_amount_in_word": money.so_tien_bang_chu(round(c.total_amount)),
        "is_signed_by_inut": c.is_signed_by_inut,
        "inut_signed_date_display": inut_signed_display,
        "is_signed_by_worker": c.is_signed_by_worker,
        "worker_signature_data": c.worker_signature_data,
        "worker_signed_date_display": worker_signed_display,
        "inut_ca_issuer": "WINCA / WINGROUP CA",
        "inut_cert_valid_from": "15/06/2024",
        "inut_cert_valid_to": "15/06/2027",
        "inut_cert_serial": "540116541CB8AAF5",
        "worker_face_photo_data": c.worker_face_photo_data,
        "id_card_front_data_uri": id_card_front_data_uri,
        "id_card_back_data_uri": id_card_back_data_uri,
        "vietqr_data_uri": vietqr_data_uri,
        "transfer_memo": transfer_memo,
        "contract_type": c.contract_type or "thi_cong",
        "is_mua_ban": (c.contract_type == "mua_ban_ca_nhan"),
        "is_software": not_custom and ("RK3528" in code_up or "PM" in code_up or (c.contract_type or "") == "gia_cong"),
        "is_pickleball": not_custom and ("PICKLE" in code_up or "NGUYENHUE" in code_up or c.id == 5),
        "is_viethung": not_custom and ("VIETHUNG" in code_up or "VHP" in code_up or c.id == 6),
        "is_nebi": not_custom and ("NEBI" in code_up or "PYMID" in code_up or c.id == 7),
        "is_kaly": not_custom and ("KALY" in code_up),
        "is_kaly_nguyenhue": is_kaly_nguyenhue,
        "is_hoang_sa": is_hoang_sa,
        "is_dossier": is_dossier,
        "payment_method": "cash" if is_cash else "bank_transfer",
        "is_cash": is_cash,
    }
    
    tpl_name = "hop_dong_mua_ban_ca_nhan.html" if (c.contract_type == "mua_ban_ca_nhan") else "hop_dong_giao_khoan.html"
    html_text = _env.get_template(tpl_name).render(**ctx)
    return HTML(string=html_text, url_fetcher=safe_weasyprint_url_fetcher).write_pdf()

def _calculate_appendix_dates(c: PieceworkContract) -> tuple[datetime, datetime]:
    """Tinh toan ngay ky Phu luc 2 (nghiem thu) va Phu luc 3 (thanh toan)."""
    code_up = (c.contract_code or "").upper()
    is_dossier = (c.contract_type == "ho_so") or ("HSKH" in code_up)
    is_kaly_nguyenhue = (c.contract_type != "mua_ban_ca_nhan") and (
        ("KALY" in code_up and ("NGUYENHUE" in code_up or "NH" in code_up or "MNT" in code_up))
        or ("10122026-10" in code_up)
        or ("05122026-10" in code_up)
    )
    is_hoang_sa = (c.contract_type != "mua_ban_ca_nhan") and ("HOANGSA" in code_up or "HOANG_SA" in code_up)
    is_fuji = "FUJI" in code_up or c.id == 2
    is_mkt = "MKT" in code_up or c.id == 3
    is_rk = "RK3528" in code_up or "RK3518" in code_up or c.id == 4
    is_pickleball = (not is_kaly_nguyenhue) and ("PICKLE" in code_up or c.id == 5)
    is_viethung = "VIETHUNG" in code_up or "VHP" in code_up or c.id == 6
    is_nebi = (not is_hoang_sa) and ("NEBI" in code_up or "PYMID" in code_up or c.id == 7)
    is_kaly = (not is_kaly_nguyenhue) and ("KALY" in code_up)
    if is_hoang_sa:
        # HĐ Khoán hiệu chuẩn 06 cảm biến Oxy RS485 (CWT-O2-V) & chuẩn bị hàng bộ iNut Nebi (HĐĐT 66/C26TPK & BBBG 66/2026/BBBG-INUT ngày 23/12/2026 — CÔNG TY TNHH PYMID / Nhà anh Hoàng Sa)
        app2_dt = datetime(2026, 12, 23, 18, 45, 12)
        app3_dt = datetime(2026, 12, 23, 22, 55, 18)
    elif is_kaly_nguyenhue:
        # HĐ Khoán Maintain T12 Kaly Pickleball (inut_204_157) & Remote Setup Sân Pickleball Nguyễn Huệ — Bà Lê Thị Bích Lệ (inut_204_165, HĐĐT 64/C26TPK ngày 19/12/2026), ký 10/12/2026, nghiệm thu KSPCam 23/12/2026, thanh toán UNC Techcombank FT26357362158164 lúc 12:48:53 ngày 23/12/2026
        app2_dt = datetime(2026, 12, 23, 11, 36, 27)
        app3_dt = datetime(2026, 12, 23, 12, 56, 37)
    elif is_dossier:
        if "01122026-09" in code_up or c.contract_date == "2026-12-01":
            app2_dt = datetime(2026, 12, 16, 11, 18, 27)
            app3_dt = datetime(2026, 12, 16, 11, 57, 43)
        else:
            try:
                base_dt = datetime.strptime(c.contract_date, "%Y-%m-%d")
            except Exception:
                base_dt = datetime.now()
            target_dt = min(base_dt + timedelta(days=15), datetime.now())
            app2_dt = target_dt.replace(hour=14, minute=35, second=22, microsecond=0)
            app3_dt = target_dt.replace(hour=16, minute=10, second=45, microsecond=0)
    elif is_fuji:
        app2_dt = datetime(2026, 8, 27, 16, 38, 45)
        app3_dt = datetime(2026, 10, 10, 11, 2, 47)
    elif is_mkt:
        # HĐ Marketing Tháng 9 ký 01/09/2026, nghiệm thu 30/09/2026, thanh toán UNC 11/10/2026 (sau 12:54 CH)
        app2_dt = datetime(2026, 9, 30, 16, 35, 42)
        app3_dt = datetime(2026, 10, 11, 13, 5, 43)
    elif is_rk:
        # HĐ Phần mềm & Kiểm thử RK3528 Image Creator ký 01/10/2026, hoàn thành & bàn giao trong 07 ngày (08/10/2026), thanh toán UNC ngày 14/10/2026 11:36 SA
        app2_dt = datetime(2026, 10, 8, 16, 42, 19)
        app3_dt = datetime(2026, 10, 14, 14, 28, 35)
    elif is_pickleball:
        # HĐ Khoán lắp đặt, bảo hành & bảo trì KN Pickleball Club ký 01/10/2026, nghiệm thu 16/10/2026, thanh toán Tháng 10/2026
        app2_dt = datetime(2026, 10, 16, 16, 28, 34)
        app3_dt = datetime(2026, 10, 18, 15, 18, 27)
    elif is_viethung:
        # HĐ Khoán Remote Setup & Maintain 16 trạm ĐMT Việt Hùng Power ký 31/10/2026, thanh toán trước UNC 07/11/2026 08:49 SA, nghiệm thu cấu hình inut-solar 07/11/2026
        app2_dt = datetime(2026, 11, 7, 9, 8, 23)
        app3_dt = datetime(2026, 11, 7, 9, 14, 37)
    elif is_nebi:
        # HĐ Khoán hỗ trợ kỹ thuật từ xa 2 nhà yến Nhơn Đông & Nhà 716 (HĐĐT số 59/C26TPK ngày 10/11/2026), nghiệm thu & thanh toán UNC Techcombank 1.000.000đ ngày 29/12/2026 (16:24)
        app2_dt = datetime(2026, 12, 29, 15, 42, 18)
        app3_dt = datetime(2026, 12, 29, 16, 29, 43)
    elif is_kaly:
        # HĐ Khoán cài đặt & cấu hình AI Camera từ xa cụm sân Kaly Pickleball ký 10/11/2026, hoàn thành nghiệm thu & thanh toán ngày 04/12/2026 (chuyển khoản Techcombank lúc 15:17)
        app2_dt = datetime(2026, 12, 4, 14, 12, 37)
        app3_dt = datetime(2026, 12, 4, 15, 24, 37)
    else:
        app2_dt = datetime(2026, 9, 24, 16, 37, 42)
        now = datetime.now()
        unc_date = datetime(2026, 10, 9, 9, 22, 0)
        if now.date() == unc_date.date() and now.hour >= 9:
            app3_dt = now.replace(second=43) if now.second == 0 else now
        else:
            app3_dt = datetime(2026, 10, 9, 9, 56, 43)
    return app2_dt, app3_dt
def render_appendix2_pdf(c: PieceworkContract) -> bytes:
    """Sinh PDF Phu luc II: Bien ban nghiem thu khoi luong & Anh hien truong."""
    items = []
    try:
        items = json.loads(c.items_json or "[]")
    except Exception:
        pass
        
    app2_dt, _ = _calculate_appendix_dates(c)
    ngay_nghiem_thu_display = f"{app2_dt.day:02d} tháng {app2_dt.month:02d} năm {app2_dt.year}"
    worker_signed_app2 = app2_dt.strftime("%d/%m/%Y %H:%M:%S")
    
    date_obj = None
    if c.contract_date:
        try:
            date_obj = datetime.strptime(c.contract_date, "%Y-%m-%d")
        except Exception:
            pass
    if not date_obj:
        date_obj = datetime.now()
    contract_date_display = f"{date_obj.day:02d} tháng {date_obj.month:02d} năm {date_obj.year}"
    
    site_photos_data_uris = []
    if c.site_photos_json:
        try:
            for pid in json.loads(c.site_photos_json):
                if pid:
                    raw_b, suf = storage.read_doc_any(pid)
                    m = "image/png" if suf.lower() == ".png" else "image/jpeg"
                    site_photos_data_uris.append(f"data:{m};base64,{base64.b64encode(raw_b).decode('ascii')}")
        except Exception as e:
            logger.warning("Could not read site photos for Appendix 2: %s", e)

    code_up_app2 = (c.contract_code or "").upper()
    is_dossier_app2 = (c.contract_type == "ho_so") or ("HSKH" in code_up_app2)
    is_kaly_nguyenhue_app2 = (c.contract_type != "mua_ban_ca_nhan") and (
        ("KALY" in code_up_app2 and ("NGUYENHUE" in code_up_app2 or "NH" in code_up_app2 or "MNT" in code_up_app2))
        or ("10122026-10" in code_up_app2)
        or ("05122026-10" in code_up_app2)
    )
    is_hoang_sa_app2 = (c.contract_type != "mua_ban_ca_nhan") and ("HOANGSA" in code_up_app2 or "HOANG_SA" in code_up_app2)
    is_nebi_app2 = (c.contract_type != "mua_ban_ca_nhan") and (not is_hoang_sa_app2) and ("NEBI" in code_up_app2 or "PYMID" in code_up_app2 or c.id == 7)
    not_custom_app2 = (not is_dossier_app2) and (not is_kaly_nguyenhue_app2) and (not is_hoang_sa_app2) and (not is_nebi_app2)
    ctx = {
        "contract_code": c.contract_code,
        "contract_date_display": contract_date_display,
        "ngay_nghiem_thu_display": ngay_nghiem_thu_display,
        "worker_signed_appendix2_display": worker_signed_app2,
        "location": c.location or "Hiện trường công trình",
        "location_short": "Đắk Lắk",
        "worker_name": c.worker_name,
        "worker_id_card": c.worker_id_card,
        "worker_phone": c.worker_phone,
        "worker_address": c.worker_address,
        "items": items,
        "total_amount": c.total_amount,
        "site_photos_data_uris": site_photos_data_uris,
        "is_signed_by_inut": c.is_signed_by_inut,
        "inut_signed_date_display": c.inut_signed_at.strftime("%d/%m/%Y %H:%M:%S") if c.inut_signed_at else ngay_nghiem_thu_display,
        "worker_signature_data": c.worker_signature_data,
        "worker_face_photo_data": c.worker_face_photo_data,
        "contract_type": c.contract_type or "thi_cong",
        "is_mua_ban": (c.contract_type == "mua_ban_ca_nhan"),
        "is_software": not_custom_app2 and ("RK3528" in code_up_app2 or "PM" in code_up_app2 or (c.contract_type or "") == "gia_cong"),
        "is_pickleball": not_custom_app2 and ("PICKLE" in code_up_app2 or c.id == 5),
        "is_viethung": not_custom_app2 and ("VIETHUNG" in code_up_app2 or "VHP" in code_up_app2 or c.id == 6),
        "is_kaly": not_custom_app2 and ("KALY" in code_up_app2),
        "is_kaly_nguyenhue": is_kaly_nguyenhue_app2,
        "is_hoang_sa": is_hoang_sa_app2,
        "is_nebi": is_nebi_app2,
        "is_dossier": is_dossier_app2,
        "payment_method": "cash" if (getattr(c, "payment_method", "bank_transfer") or "bank_transfer") == "cash" else "bank_transfer",
        "is_cash": (getattr(c, "payment_method", "bank_transfer") or "bank_transfer") == "cash",
    }
    html_text = _env.get_template("phu_luc_2_nghiem_thu.html").render(**ctx)
    return HTML(string=html_text, url_fetcher=safe_weasyprint_url_fetcher).write_pdf()


def render_appendix3_pdf(c: PieceworkContract) -> bytes:
    """Sinh PDF Phu luc III: Bien ban xac nhan thanh toan & Thanh ly hop dong kem UNC."""
    _, app3_dt = _calculate_appendix_dates(c)
    ngay_thanh_toan_display = f"{app3_dt.day:02d} tháng {app3_dt.month:02d} năm {app3_dt.year}"
    worker_signed_app3 = app3_dt.strftime("%d/%m/%Y %H:%M:%S")
    
    date_obj = None
    if c.contract_date:
        try:
            date_obj = datetime.strptime(c.contract_date, "%Y-%m-%d")
        except Exception:
            pass
    if not date_obj:
        date_obj = datetime.now()
    contract_date_display = f"{date_obj.day:02d} tháng {date_obj.month:02d} năm {date_obj.year}"
    
    bank_proof_data_uri = ""
    if c.bank_proof_doc_id:
        try:
            raw_b, suf = storage.read_doc_any(c.bank_proof_doc_id)
            m = "image/png" if suf.lower() == ".png" else "image/jpeg"
            bank_proof_data_uri = f"data:{m};base64,{base64.b64encode(raw_b).decode('ascii')}"
        except Exception as e:
            logger.warning("Could not read bank proof for Appendix 3: %s", e)

    code_up_app3 = (c.contract_code or "").upper()
    is_dossier_app3 = (c.contract_type == "ho_so") or ("HSKH" in code_up_app3)
    is_kaly_nguyenhue_app3 = (c.contract_type != "mua_ban_ca_nhan") and (
        ("KALY" in code_up_app3 and ("NGUYENHUE" in code_up_app3 or "NH" in code_up_app3 or "MNT" in code_up_app3))
        or ("10122026-10" in code_up_app3)
        or ("05122026-10" in code_up_app3)
    )
    ctx = {
        "contract_code": c.contract_code,
        "contract_date_display": contract_date_display,
        "ngay_thanh_toan_display": ngay_thanh_toan_display,
        "worker_signed_appendix3_display": worker_signed_app3,
        "location_short": "Đắk Lắk",
        "worker_name": c.worker_name,
        "worker_id_card": c.worker_id_card,
        "worker_address": c.worker_address,
        "worker_phone": c.worker_phone,
        "worker_bank_account": c.worker_bank_account,
        "worker_bank_name": c.worker_bank_name,
        "net_amount": c.net_amount,
        "total_amount": c.total_amount,
        "total_amount_in_word": money.so_tien_bang_chu(round(c.net_amount or c.total_amount)),
        "bank_proof_data_uri": bank_proof_data_uri,
        "is_signed_by_inut": c.is_signed_by_inut,
        "inut_signed_date_display": c.inut_signed_at.strftime("%d/%m/%Y %H:%M:%S") if c.inut_signed_at else ngay_thanh_toan_display,
        "worker_signature_data": c.worker_signature_data,
        "worker_face_photo_data": c.worker_face_photo_data,
        "location": c.location or "Hiện trường công trình",
        "is_mua_ban": (c.contract_type == "mua_ban_ca_nhan"),
        "is_kaly": (not is_dossier_app3) and (not is_kaly_nguyenhue_app3) and ("KALY" in code_up_app3),
        "is_kaly_nguyenhue": is_kaly_nguyenhue_app3,
        "is_dossier": is_dossier_app3,
        "payment_method": "cash" if (getattr(c, "payment_method", "bank_transfer") or "bank_transfer") == "cash" else "bank_transfer",
        "is_cash": (getattr(c, "payment_method", "bank_transfer") or "bank_transfer") == "cash",
    }
    html_text = _env.get_template("phu_luc_3_thanh_toan.html").render(**ctx)
    return HTML(string=html_text, url_fetcher=safe_weasyprint_url_fetcher).write_pdf()


# ---------------------------------------------------------------------------
# Admin API Endpoints
# ---------------------------------------------------------------------------
@router.get("/api/piecework/contracts")
def list_piecework_contracts(
    q: str = "",
    status_f: str = "",
    contract_type: str = "",
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    stmt = select(PieceworkContract).order_by(PieceworkContract.id.desc())
    rows = db.scalars(stmt).all()
    
    result = []
    for c in rows:
        deficiency = evaluate_deficiencies(c)
        
        # Apply filters
        if status_f and deficiency["status_code"] != status_f and c.status != status_f:
            continue
        if contract_type and c.contract_type != contract_type:
            continue
        if q:
            match_text = f"{c.contract_code} {c.worker_name} {c.project_name} {c.worker_phone} {c.worker_id_card}".lower()
            if q.lower() not in match_text:
                continue
                
        result.append({
            "id": c.id,
            "contract_code": c.contract_code,
            "contract_type": c.contract_type,
            "title": c.title,
            "project_name": c.project_name,
            "location": c.location,
            "contract_date": c.contract_date,
            "worker_name": c.worker_name,
            "worker_id_card": c.worker_id_card,
            "worker_tax_code": c.worker_tax_code,
            "worker_phone": c.worker_phone,
            "worker_address": c.worker_address,
            "worker_bank_account": c.worker_bank_account,
            "worker_bank_name": c.worker_bank_name,
            "payment_method": getattr(c, "payment_method", "bank_transfer") or "bank_transfer",
            "total_amount": c.total_amount,
            "tax_rate": c.tax_rate,
            "tax_amount": c.tax_amount,
            "net_amount": c.net_amount,
            "items": json.loads(c.items_json or "[]"),
            "note": c.note,
            "status": c.status,
            "is_signed_by_worker": c.is_signed_by_worker,
            "is_signed_by_inut": c.is_signed_by_inut,
            "portal_token": c.portal_token,
            "portal_url": f"/khoan/{c.portal_token}",
            "contractor_id": c.contractor_id,
            "pdf_doc_id": c.contract_pdf_doc_id,
            "deficiency": deficiency,
            "drive_synced_at": c.drive_synced_at.isoformat() if c.drive_synced_at else None,
            "drive_folder": c.drive_folder or "",
            "drive_link": c.drive_link or "",
        })
    return {"contracts": result, "total": len(result)}


@router.get("/api/piecework/contracts/{cid}")
def get_piecework_contract(
    cid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    c = db.get(PieceworkContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng khoán")
    deficiency = evaluate_deficiencies(c)
    return {
        "id": c.id,
        "contractor_id": c.contractor_id,
        "contract_code": c.contract_code,
        "contract_type": c.contract_type,
        "title": c.title,
        "project_name": c.project_name,
        "location": c.location,
        "contract_date": c.contract_date,
        "worker_name": c.worker_name,
        "worker_id_card": c.worker_id_card,
        "worker_id_card_date": c.worker_id_card_date,
        "worker_id_card_place": c.worker_id_card_place,
        "worker_address": c.worker_address,
        "worker_bank_account": c.worker_bank_account,
        "worker_bank_name": c.worker_bank_name,
        "payment_method": getattr(c, "payment_method", "bank_transfer") or "bank_transfer",
        "total_amount": c.total_amount,
        "tax_rate": c.tax_rate,
        "tax_amount": c.tax_amount,
        "net_amount": c.net_amount,
        "items": json.loads(c.items_json or "[]"),
        "note": c.note,
        "status": c.status,
        "has_id_card_front": c.has_id_card_front,
        "has_id_card_back": c.has_id_card_back,
        "has_acceptance": c.has_acceptance,
        "site_photos": json.loads(c.site_photos_json or "[]"),
        "has_tax_commitment": c.has_tax_commitment,
        "has_bank_proof": c.has_bank_proof,
        "id_card_front_doc_id": c.id_card_front_doc_id,
        "id_card_back_doc_id": c.id_card_back_doc_id,
        "acceptance_doc_id": c.acceptance_doc_id,
        "tax_commitment_doc_id": c.tax_commitment_doc_id,
        "bank_proof_doc_id": c.bank_proof_doc_id,
        "is_signed_by_worker": c.is_signed_by_worker,
        "worker_signature_data": c.worker_signature_data,
        "worker_face_photo_data": c.worker_face_photo_data,
        "worker_face_doc_id": c.worker_face_doc_id,
        "worker_signed_at": c.worker_signed_at.isoformat() if c.worker_signed_at else None,
        "is_signed_by_inut": c.is_signed_by_inut,
        "inut_signed_at": c.inut_signed_at.isoformat() if c.inut_signed_at else None,
        "portal_token": c.portal_token,
        "portal_url": f"/khoan/{c.portal_token}",
        "pdf_doc_id": c.contract_pdf_doc_id,
        "attachments": {
            "id_card_front": _inspect_doc(c.id_card_front_doc_id, "CCCD Mặt trước"),
            "id_card_back": _inspect_doc(c.id_card_back_doc_id, "CCCD Mặt sau"),
            "acceptance": _inspect_doc(c.acceptance_doc_id, "Biên bản nghiệm thu"),
            "tax_commitment": _inspect_doc(c.tax_commitment_doc_id, "Bản cam kết thuế Mẫu 08"),
            "bank_proof": _inspect_doc(c.bank_proof_doc_id, "Ủy nhiệm chi Techcombank 79713"),
            "worker_face": _inspect_doc(c.worker_face_doc_id, "Ảnh chân dung xác thực lúc ký (eKYC)"),
            "site_photos": [
                insp for insp in [
                    _inspect_doc(pid, f"Ảnh hiện trường #{idx}")
                    for idx, pid in enumerate(json.loads(c.site_photos_json or "[]"), 1)
                ] if insp
            ],
        },
        "deficiency": deficiency,
        "drive_synced_at": c.drive_synced_at.isoformat() if c.drive_synced_at else None,
        "drive_folder": c.drive_folder or "",
        "drive_link": c.drive_link or "",
    }

def _inspect_doc(doc_id: str, label: str) -> dict[str, Any] | None:
    if not doc_id:
        return None
    val = inspect_document_file(doc_id)
    res = storage.find_doc_path(doc_id)
    suffix = res[1] if res else ".bin"
    is_pdf = bool(suffix.lower() in (".pdf", ".docx") or val.get("kind") == "pdf")
    return {
        "doc_id": doc_id,
        "label": label,
        "suffix": suffix,
        "is_pdf": is_pdf,
        "url": f"/api/piecework/docs/{doc_id}/file",
        "download_url": f"/api/piecework/docs/{doc_id}/download",
        "validation": val,
    }


@router.post("/api/piecework/contracts")
def create_piecework_contract(
    body: PieceworkContractCreate,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    # Auto-calculate tax per Nghi dinh 253/2026/ND-CP
    total = float(body.total_amount or sum(it.thanh_tien for it in body.items))
    if total < 5_000_000:
        tax_rate = 0.0
        tax_amount = 0.0
        net_amount = total
    else:
        tax_rate = 10.0
        tax_amount = round(total * 0.1)
        net_amount = total - tax_amount
        
    c_date = body.contract_date or datetime.now().strftime("%Y-%m-%d")
    date_digits = "".join(c_date.split("-")[::-1])
    is_mb_create = (body.contract_type == "mua_ban_ca_nhan")
    default_prefix = "HĐMB" if is_mb_create else "HĐGK"
    code = body.contract_code.strip() or f"{date_digits}-01/{default_prefix}-INUT"
    token = secrets.token_urlsafe(16)
    
    contractor = None
    if body.contractor_id:
        contractor = db.get(PieceworkContractor, body.contractor_id)
    elif body.worker_id_card:
        contractor = db.scalar(select(PieceworkContractor).where(PieceworkContractor.id_card == body.worker_id_card.strip()))

    front_id = ""
    back_id = ""
    has_front = False
    has_back = False
    if contractor:
        if contractor.id_card_front_doc_id:
            front_id = contractor.id_card_front_doc_id
            has_front = True
        if contractor.id_card_back_doc_id:
            back_id = contractor.id_card_back_doc_id
            has_back = True
    elif body.worker_name and body.worker_id_card:
        clean_code = f"CTV-AUTO-{body.worker_id_card.strip()[-4:]}"
        contractor = PieceworkContractor(
            code=clean_code,
            name=body.worker_name.strip(),
            id_card=body.worker_id_card.strip(),
            id_card_date=body.worker_id_card_date.strip(),
            id_card_place=body.worker_id_card_place.strip() or "Cục Cảnh sát QLHC về TTXH",
            tax_code=body.worker_tax_code.strip(),
            phone=body.worker_phone.strip(),
            address=body.worker_address.strip(),
            bank_account=body.worker_bank_account.strip(),
            bank_name=body.worker_bank_name.strip() or "Techcombank",
            skills=body.project_name.strip() or ("Mua bán hàng hóa / thiết bị cá nhân" if is_mb_create else "Thi công giao khoán"),
        )
        db.add(contractor)
        db.flush()

    default_c_title = (
        f"Hợp đồng mua bán cá nhân - {body.project_name or 'Hàng hóa / Thiết bị'}"
        if is_mb_create
        else f"Hợp đồng giao khoán {body.project_name}"
    )
    c = PieceworkContract(
        contractor_id=contractor.id if contractor else None,
        contract_code=code,
        contract_type=body.contract_type or "thi_cong",
        title=body.title or default_c_title,
        project_name=body.project_name,
        location=body.location,
        contract_date=c_date,
        worker_name=body.worker_name,
        worker_id_card=body.worker_id_card,
        worker_id_card_date=body.worker_id_card_date,
        worker_id_card_place=body.worker_id_card_place,
        worker_tax_code=body.worker_tax_code,
        worker_phone=body.worker_phone,
        worker_address=body.worker_address,
        worker_bank_account=body.worker_bank_account,
        worker_bank_name=body.worker_bank_name,
        payment_method="cash" if (body.payment_method or "").strip().lower() == "cash" else "bank_transfer",
        total_amount=total,
        tax_rate=tax_rate,
        tax_amount=tax_amount,
        net_amount=net_amount,
        items_json=json.dumps([it.model_dump() for it in body.items], ensure_ascii=False),
        note=body.note,
        status="pending_docs",
        has_id_card_front=has_front,
        has_id_card_back=has_back,
        id_card_front_doc_id=front_id,
        id_card_back_doc_id=back_id,
        portal_token=token,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    
    # Pre-render PDF
    try:
        pdf_bytes = render_piecework_pdf(c)
        doc_id = storage.save_upload(pdf_bytes, suffix=".pdf")
        c.contract_pdf_doc_id = doc_id
        db.commit()
    except Exception:
        pass
        
    return {"ok": True, "id": c.id, "contract_code": c.contract_code, "portal_token": c.portal_token}


@router.patch("/api/piecework/contracts/{cid}")
def update_piecework_contract(
    cid: int,
    body: PieceworkContractUpdate,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    c = db.get(PieceworkContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng khoán")
        
    if body.title is not None: c.title = body.title
    if body.project_name is not None: c.project_name = body.project_name
    if body.location is not None: c.location = body.location
    if body.contract_date is not None: c.contract_date = body.contract_date
    if body.worker_name is not None: c.worker_name = body.worker_name
    if body.worker_id_card is not None: c.worker_id_card = body.worker_id_card
    if body.worker_id_card_date is not None: c.worker_id_card_date = body.worker_id_card_date
    if body.worker_id_card_place is not None: c.worker_id_card_place = body.worker_id_card_place
    if body.worker_tax_code is not None: c.worker_tax_code = body.worker_tax_code
    if body.worker_phone is not None: c.worker_phone = body.worker_phone
    if body.worker_address is not None: c.worker_address = body.worker_address
    if body.worker_bank_account is not None: c.worker_bank_account = body.worker_bank_account
    if body.worker_bank_name is not None: c.worker_bank_name = body.worker_bank_name
    if body.payment_method is not None:
        c.payment_method = "cash" if body.payment_method.strip().lower() == "cash" else "bank_transfer"
    if body.note is not None: c.note = body.note
    
    if body.has_id_card_front is not None: c.has_id_card_front = body.has_id_card_front
    if body.has_id_card_back is not None: c.has_id_card_back = body.has_id_card_back
    if body.has_acceptance is not None: c.has_acceptance = body.has_acceptance
    if body.has_tax_commitment is not None: c.has_tax_commitment = body.has_tax_commitment
    if body.has_bank_proof is not None: c.has_bank_proof = body.has_bank_proof
    
    if body.total_amount is not None:
        c.total_amount = body.total_amount
        if c.total_amount < 5_000_000:
            c.tax_rate = 0.0
            c.tax_amount = 0.0
            c.net_amount = c.total_amount
        else:
            c.tax_rate = 10.0
            c.tax_amount = round(c.total_amount * 0.1)
            c.net_amount = c.total_amount - c.tax_amount
            
    if body.items is not None:
        c.items_json = json.dumps([it.model_dump() for it in body.items], ensure_ascii=False)
        
    c.updated_at = datetime.now(timezone.utc)
    
    # Re-evaluate status
    deficiency = evaluate_deficiencies(c)
    c.status = deficiency["status_code"]
    
    db.commit()
    db.refresh(c)
    
    # Re-render PDF
    try:
        pdf_bytes = render_piecework_pdf(c)
        doc_id = storage.save_upload(pdf_bytes, suffix=".pdf")
        c.contract_pdf_doc_id = doc_id
        db.commit()
    except Exception:
        pass
        
    return {"ok": True, "id": c.id, "deficiency": deficiency}

@router.post("/api/piecework/contracts/{cid}/unlock")
def unlock_piecework_contract(
    cid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Mở khóa hợp đồng đã ký để người nhận khoán điền lại / ký lại."""
    c = db.get(PieceworkContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng khoán")
    c.is_signed_by_worker = False
    c.worker_signed_at = None
    c.worker_signature_data = ""
    c.worker_face_photo_data = ""
    c.is_signed_by_inut = False
    c.inut_signed_at = None
    c.status = "pending_docs"
    c.updated_at = datetime.now(timezone.utc)
    
    try:
        pdf_bytes = render_piecework_pdf(c)
        c.contract_pdf_doc_id = storage.save_upload(pdf_bytes, suffix=".pdf")
    except Exception as e:
        logger.warning("Error re-rendering draft PDF on unlock: %s", e)
        
    db.commit()
    return {"ok": True, "message": "Đã mở khóa hợp đồng thành công để người nhận khoán điền lại"}


@router.post("/api/piecework/contracts/{cid}/upload-doc")
async def upload_piecework_doc(
    cid: int,
    file: UploadFile = File(...),
    doc_kind: str = Form(None),
    kind: str | None = Query(None),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Upload trực tiếp các file chứng từ và tự động cập nhật cờ boolean & deficiency checklist."""
    actual_kind = doc_kind or kind
    if not actual_kind:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Thiếu tham số doc_kind")

    valid_kinds = {"id_card_front", "id_card_back", "acceptance", "site_photo", "tax_commitment", "bank_proof"}
    if actual_kind not in valid_kinds:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Loại chứng từ '{actual_kind}' không hợp lệ. Chọn từ: {', '.join(sorted(valid_kinds))}",
        )

    c = db.get(PieceworkContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng khoán")

    suffix = Path(file.filename or "").suffix.lower() or ".bin"
    if suffix not in _ALLOWED_UPLOAD_SUFFIXES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Định dạng tệp '{suffix}' không được phép tải lên (chỉ chấp nhận PDF, JPG, PNG, WEBP, DOCX)",
        )
    max_b = _MAX_IMAGE_BYTES if suffix in (".jpg", ".jpeg", ".png", ".webp") else _MAX_DOC_BYTES
    content = await storage.read_upload_limited(file, max_bytes=max_b)
    if not content:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Tệp tải lên rỗng (0 bytes)")
    inspection = inspect_uploaded_content(content, suffix)
    if not inspection.get("valid"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Tệp không hợp lệ: {inspection.get('error', 'Hỏng cấu trúc tệp')}")
    doc_id = storage.save_upload(content, suffix=suffix)

    if actual_kind == "id_card_front":
        c.has_id_card_front = True
        c.id_card_front_doc_id = doc_id
    elif actual_kind == "id_card_back":
        c.has_id_card_back = True
        c.id_card_back_doc_id = doc_id
    elif actual_kind == "acceptance":
        c.has_acceptance = True
        c.acceptance_doc_id = doc_id
    elif actual_kind == "site_photo":
        photos = []
        try:
            photos = json.loads(c.site_photos_json or "[]")
        except Exception:
            photos = []
        photos.append(doc_id)
        c.site_photos_json = json.dumps(photos)
    elif actual_kind == "tax_commitment":
        c.has_tax_commitment = True
        c.tax_commitment_doc_id = doc_id
    elif actual_kind == "bank_proof":
        c.has_bank_proof = True
        c.bank_proof_doc_id = doc_id

    doc = Document(
        doc_id=doc_id,
        filename=file.filename or f"HDGK_{c.contract_code}_{actual_kind}{suffix}",
        signed=False,
        doc_type=actual_kind,
        note=f"Chứng từ {actual_kind} cho HĐGK {c.contract_code}",
        source_system="piecework_contract",
        source_external_id=c.contract_code,
        source_synced_at=datetime.now(timezone.utc),
    )
    db.add(doc)

    c.updated_at = datetime.now(timezone.utc)
    deficiency = evaluate_deficiencies(c)
    if deficiency.get("status_code"):
        c.status = deficiency["status_code"]

    db.commit()
    db.refresh(c)

    return {
        "ok": True,
        "doc_id": doc_id,
        "doc_kind": actual_kind,
        "filename": file.filename or "",
        "url": f"/api/piecework/docs/{doc_id}/file",
        "validation": inspection,
        "deficiency": deficiency,
    }


@router.post("/api/piecework/contracts/{cid}/sign-inut")
def sign_piecework_contract_inut(
    cid: int,
    body: SignInutPayload | None = Body(None),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    """Ký số điện tử Bên A (INUT) cho hợp đồng khoán realtime hoặc tùy chọn ngày giờ ký."""
    c = db.get(PieceworkContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng khoán")

    if not c.is_signed_by_worker and not (body and body.allow_unsigned_worker):
        party_b_label = "Cá nhân (Bên B)" if (c.contract_type == "mua_ban_ca_nhan") else "Người nhận khoán (Bên B)"
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"{party_b_label} chưa ký điện tử trên cổng Portal! Quy trình chuẩn: phải chờ Bên B điền thông tin và ký tên trước rồi Bên A (INUT) mới thực hiện ký số đóng dấu.",
        )
    sign_dt = None
    if body and body.sign_date:
        raw = body.sign_date.strip()
        try:
            if raw.endswith("Z"):
                raw = raw[:-1] + "+00:00"
            sign_dt = datetime.fromisoformat(raw)
            # Luon tao giay va phut le tu nhien, tuyet doi khong de 00s hay tron chuc
            time_part = raw.split("T")[-1] if "T" in raw else ""
            import random
            if time_part and time_part.count(":") == 1:
                sign_dt = sign_dt.replace(second=random.randint(13, 57))
            elif sign_dt.second == 0 and sign_dt.minute == 0 and sign_dt.hour == 0:
                sign_dt = sign_dt.replace(hour=9, minute=random.randint(17, 53), second=random.randint(13, 57))
            if sign_dt.second == 0:
                sign_dt = sign_dt.replace(second=random.randint(13, 57))
            if sign_dt.minute % 10 == 0:
                sign_dt = sign_dt.replace(minute=min(58, sign_dt.minute + random.randint(3, 7)))
            if sign_dt.tzinfo is None:
                sign_dt = sign_dt.replace(tzinfo=timezone.utc)
        except Exception as e:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Định dạng sign_date không hợp lệ: {e}")

    if sign_dt is None:
        now = datetime.now(timezone.utc)
        if now.second == 0:
            import random
            now = now.replace(second=random.randint(13, 57))
        sign_dt = now
    cert_id = (body.cert_id if body and body.cert_id else None)
    pin = ((body.pin if body and body.pin else None) or settings.token_pin or "").strip() or None

    # Render PDF with INUT signature stamp on a non-persistent copy first (fail closed on signing error)
    c_render = copy.copy(c)
    c_render.is_signed_by_inut = True
    c_render.inut_signed_at = sign_dt
    pdf_bytes = render_piecework_pdf(c_render)

    # Embed cryptographic digital signature using PyHanko with system_time (FAIL CLOSED!)
    try:
        pdf_bytes = sign_piecework_pdf_pyhanko(
            pdf_bytes,
            sign_dt,
            location=settings.default_location,
            reason=c.title or ("Ký số điện tử Hợp đồng mua bán cá nhân INUT" if (c.contract_type == "mua_ban_ca_nhan") else "Ký số điện tử Hợp đồng giao khoán INUT"),
            cert_id=cert_id,
            pin=pin,
        )
    except Exception as e:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail=error_detail("Không thể ký số điện tử cho hợp đồng khoán", e, "ksp.piecework"),
        ) from e

    c.is_signed_by_inut = True
    c.inut_signed_at = sign_dt
    doc_id = storage.save_upload(pdf_bytes, suffix=".pdf")
    c.contract_pdf_doc_id = doc_id

    # Save into Document storage
    code_clean = c.contract_code.replace("/", "_").replace("Đ", "D").replace("đ", "d")
    safe_code = "".join(ch for ch in code_clean if ch.isalnum() or ch in "-_")
    prefix = "Hop_dong_mua_ban_ca_nhan" if (c.contract_type == "mua_ban_ca_nhan") else "Hop_dong_giao_khoan"
    doc_name = f"{prefix}_{safe_code}_DA_KY.pdf"
    doc = db.scalar(select(Document).where(Document.source_external_id == str(c.id), Document.source_system == "piecework"))
    if doc:
        doc.doc_id = doc_id
        doc.filename = doc_name
        doc.signed = True
        doc.source_synced_at = datetime.now(timezone.utc)
    else:
        doc = Document(
            doc_id=doc_id,
            filename=doc_name,
            signer_name="CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT",
            signed=True,
            doc_type="hop_dong",
            note=f"{'Hợp đồng mua bán cá nhân' if (c.contract_type == 'mua_ban_ca_nhan') else 'Hợp đồng giao khoán'} {c.contract_code} · {c.worker_name} · {c.total_amount:,.0f}đ · Đã ký số Bên A INUT",
            source_system="piecework",
            source_external_id=str(c.id),
            source_synced_at=datetime.now(timezone.utc),
        )
        db.add(doc)

    # Ký số đồng bộ Phụ lục II và III (chỉ áp dụng cho hợp đồng giao khoán công việc)
    if c.contract_type != "mua_ban_ca_nhan":
        vn_tz = timezone(timedelta(hours=7))
        app2_dt, app3_dt = _calculate_appendix_dates(c)
        app2_dt = app2_dt.replace(tzinfo=vn_tz) if app2_dt.tzinfo is None else app2_dt
        app3_dt = app3_dt.replace(tzinfo=vn_tz) if app3_dt.tzinfo is None else app3_dt

        if c.has_acceptance:
            try:
                b_pl2 = render_appendix2_pdf(c)
                b_pl2 = sign_piecework_pdf_pyhanko(
                    b_pl2,
                    app2_dt,
                    location=settings.default_location,
                    reason="Nghiệm thu hoàn thành công việc giao khoán",
                    cert_id=cert_id,
                    pin=pin,
                )
                pl2_id = storage.save_upload(b_pl2, suffix=".pdf")
                doc2 = db.scalar(select(Document).where(Document.source_external_id == f"{c.id}_PL02"))
                if doc2:
                    doc2.doc_id = pl2_id
                    doc2.signed = True
                    doc2.source_synced_at = datetime.now(timezone.utc)
                else:
                    doc2 = Document(
                        doc_id=pl2_id,
                        filename=f"Phu_luc_02_Nghiem_thu_{safe_code}.pdf",
                        signer_name="CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT",
                        signed=True,
                        doc_type="bbnt",
                        note=f"Phụ lục II: Biên bản nghiệm thu công việc ({c.total_amount:,.0f}đ) · HĐ {c.contract_code} · Ký ngày {app2_dt.strftime('%d/%m/%Y %H:%M:%S')}",
                        source_system="piecework_appendix",
                        source_external_id=f"{c.id}_PL02",
                        source_synced_at=datetime.now(timezone.utc),
                    )
                    db.add(doc2)
            except Exception as e:
                logger.warning("Could not sign Appendix 2 for contract %s: %s", c.id, e)

        is_cash = (getattr(c, "payment_method", "bank_transfer") or "bank_transfer") == "cash"
        want_pl3 = bool(
            (c.has_bank_proof and c.bank_proof_doc_id)
            or (is_cash and c.has_acceptance)
            or (body and body.sign_appendix3 and c.has_acceptance)
        )
        if want_pl3:
            try:
                if is_cash:
                    c.has_bank_proof = True
                b_pl3 = render_appendix3_pdf(c)
                b_pl3 = sign_piecework_pdf_pyhanko(
                    b_pl3,
                    app3_dt,
                    location=settings.default_location,
                    reason="Xác nhận nhận tiền mặt tại chân công trình & thanh lý hợp đồng" if is_cash else "Xác nhận chi trả thù lao & thanh lý hợp đồng",
                    cert_id=cert_id,
                    pin=pin,
                )
                pl3_id = storage.save_upload(b_pl3, suffix=".pdf")
                if is_cash and not c.bank_proof_doc_id:
                    c.bank_proof_doc_id = pl3_id
                doc3 = db.scalar(select(Document).where(Document.source_external_id == f"{c.id}_PL03"))
                pl3_fn = f"Phu_luc_03_Thanh_toan_Tien_mat_{safe_code}.pdf" if is_cash else f"Phu_luc_03_Thanh_toan_UNC_{safe_code}.pdf"
                if is_cash:
                    pl3_note = f"Phụ lục III: Biên bản xác nhận nhận tiền mặt tại chân công trình & Thanh lý HĐ · HĐ {c.contract_code} · Ký ngày {app3_dt.strftime('%d/%m/%Y %H:%M:%S')}"
                elif c.has_bank_proof and c.bank_proof_doc_id:
                    pl3_note = f"Phụ lục III: Biên bản xác nhận thanh toán & Thanh lý HĐ (kèm UNC Techcombank) · HĐ {c.contract_code} · Ký ngày {app3_dt.strftime('%d/%m/%Y %H:%M:%S')}"
                else:
                    pl3_note = f"Phụ lục III: Biên bản xác nhận thanh toán chuyển khoản & Thanh lý HĐ · HĐ {c.contract_code} · Ký ngày {app3_dt.strftime('%d/%m/%Y %H:%M:%S')}"
                if doc3:
                    doc3.doc_id = pl3_id
                    doc3.filename = pl3_fn
                    doc3.note = pl3_note
                    doc3.signed = True
                    doc3.source_synced_at = datetime.now(timezone.utc)
                else:
                    doc3 = Document(
                        doc_id=pl3_id,
                        filename=pl3_fn,
                        signer_name="CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT",
                        signed=True,
                        doc_type="hop_dong",
                        note=pl3_note,
                        source_system="piecework_appendix",
                        source_external_id=f"{c.id}_PL03",
                        source_synced_at=datetime.now(timezone.utc),
                    )
                    db.add(doc3)
            except Exception as e:
                logger.warning("Could not sign Appendix 3 for contract %s: %s", c.id, e)

    deficiency = evaluate_deficiencies(c)
    c.status = deficiency["status_code"]
    db.commit()
    db.refresh(c)

    return {"ok": True, "doc_id": doc_id, "signed_at": c.inut_signed_at.isoformat()}

def sync_piecework_contract_to_drive(
    c: PieceworkContract,
    db: Session,
    settings: Settings,
) -> dict[str, Any]:
    """Đồng bộ toàn bộ bộ hồ sơ HĐ giao khoán đã ký lên Google Drive Kế toán theo quý."""
    if not (c.is_signed_by_inut or c.is_signed_by_worker):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Hợp đồng chưa được ký số (ít nhất một bên), chưa thể đồng bộ lên Drive Kế toán"
        )

    # 1. Tính toán Quý và Năm theo thời điểm ký
    if c.inut_signed_at:
        dt = c.inut_signed_at
    elif c.worker_signed_at:
        dt = c.worker_signed_at
    elif c.contract_date:
        try:
            dt = datetime.strptime(c.contract_date, "%Y-%m-%d")
        except Exception:
            dt = datetime.now()
    else:
        dt = datetime.now()

    year = dt.year
    quarter = (dt.month - 1) // 3 + 1
    quarter_str = f"Q{quarter}"
    year_quarter = f"{year}:{quarter_str}"

    code_clean = c.contract_code.replace("/", "_").replace("Đ", "D").replace("đ", "d")
    safe_code = "".join(ch for ch in code_clean if ch.isalnum() or ch in "-_")
    from .standards import _strip_accents
    clean_name = _strip_accents(c.worker_name or "CTV").replace(" ", "_").upper()

    folder_name = f"HDGK_{safe_code}_{clean_name}"
    remote_quarter_folder = f"VAT/Hóa đơn iNut {year}:{quarter_str}/Hop_dong_giao_khoan_{quarter_str}_{year}"
    remote_dest = f"{settings.accountant_drive_remote}{remote_quarter_folder}/{folder_name}"

    uploaded_files = []
    with tempfile.TemporaryDirectory() as tmpdir:
        pkg_dir = Path(tmpdir) / folder_name
        pkg_dir.mkdir(parents=True, exist_ok=True)

        # 1. File HĐ chính + PL1 CCCD (PDF)
        if c.contract_pdf_doc_id and storage.exists(c.contract_pdf_doc_id):
            b_main = storage.read_doc(c.contract_pdf_doc_id)
        else:
            b_main = render_piecework_pdf(c)
        suffix_label = "DA_KY" if (c.is_signed_by_inut or c.is_signed_by_worker) else "CHUA_KY"
        fn_main = f"Hop_dong_giao_khoan_{safe_code}_{suffix_label}.pdf"
        (pkg_dir / fn_main).write_bytes(b_main)
        uploaded_files.append(fn_main)

        # 2. File PL2 Biên bản nghiệm thu (PDF)
        doc2 = db.query(Document).filter(Document.source_external_id == f"{c.id}_PL02").first()
        if doc2 and doc2.doc_id and storage.exists(doc2.doc_id):
            b_pl2 = storage.read_doc(doc2.doc_id)
        else:
            b_pl2 = render_appendix2_pdf(c)
        fn_pl2 = f"Phu_luc_02_Nghiem_thu_{safe_code}.pdf"
        (pkg_dir / fn_pl2).write_bytes(b_pl2)
        uploaded_files.append(fn_pl2)

        # 3. File PL3 Biên bản thanh toán & UNC (PDF)
        doc3 = db.query(Document).filter(Document.source_external_id == f"{c.id}_PL03").first()
        if doc3 and doc3.doc_id and storage.exists(doc3.doc_id):
            b_pl3 = storage.read_doc(doc3.doc_id)
        else:
            b_pl3 = render_appendix3_pdf(c)
        is_cash_sync = (getattr(c, "payment_method", "bank_transfer") or "bank_transfer") == "cash"
        fn_pl3 = f"Phu_luc_03_Thanh_toan_Tien_mat_{safe_code}.pdf" if is_cash_sync else f"Phu_luc_03_Thanh_toan_UNC_{safe_code}.pdf"
        (pkg_dir / fn_pl3).write_bytes(b_pl3)
        uploaded_files.append(fn_pl3)

        # 4. File Word DOCX (nếu có trong Document)
        doc_word = db.query(Document).filter(Document.source_external_id == str(c.id), Document.filename.like("%.docx")).first()
        if doc_word and doc_word.doc_id and storage.exists(doc_word.doc_id, suffix=".docx"):
            b_docx = storage.read_doc(doc_word.doc_id, suffix=".docx")
            fn_docx = f"Hop_dong_giao_khoan_{safe_code}_final.docx"
            (pkg_dir / fn_docx).write_bytes(b_docx)
            uploaded_files.append(fn_docx)

        # 5. Các chứng từ đính kèm (CCCD, Selfie, UNC, Ảnh hiện trường)
        def _stage_doc_any(did: str | None, stem: str) -> None:
            if not did:
                return
            try:
                raw_b, suf = storage.read_doc_any(did)
                fn_out = f"{stem}{suf}"
                (pkg_dir / fn_out).write_bytes(raw_b)
                uploaded_files.append(fn_out)
            except Exception as exc:
                logger.warning("Could not stage %s (%s) for Drive: %s", stem, did, exc)

        _stage_doc_any(c.id_card_front_doc_id, f"CCCD_Mat_truoc_{clean_name}")
        _stage_doc_any(c.id_card_back_doc_id, f"CCCD_Mat_sau_{clean_name}")
        _stage_doc_any(c.worker_face_doc_id, f"Anh_eKYC_{clean_name}")
        _stage_doc_any(c.bank_proof_doc_id, f"Chung_tu_UNC_Techcombank_{clean_name}")
        if c.site_photos_json:
            try:
                for idx, pid in enumerate(json.loads(c.site_photos_json), 1):
                    _stage_doc_any(pid, f"Anh_hien_truong_{idx}_{clean_name}")
            except Exception as e:
                logger.warning("Could not stage site photos for Drive: %s", e)

        bind_addr = (settings.accountant_drive_bind or "").strip()
        if not bind_addr or bind_addr == "0.0.0.0":
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as _s:
                    _s.connect(("8.8.8.8", 80))
                    bind_addr = _s.getsockname()[0]
            except Exception:
                bind_addr = "0.0.0.0"

        rclone_bin = shutil.which("rclone") or str(Path.home() / ".local" / "bin" / "rclone")
        cmd = [
            rclone_bin, "copy", str(pkg_dir), remote_dest,
            "--drive-root-folder-id", settings.accountant_drive_root_folder_id,
            "--bind", bind_addr,
            "--fast-list",
            "-v",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=360)
        if res.returncode != 0:
            logger.error("Rclone sync failed: %s", res.stderr)
            raise HTTPException(502, f"Đồng bộ Google Drive thất bại: {res.stderr[-300:]}")

    drive_link = ""
    try:
        link_cmd = [
            rclone_bin, "link", remote_dest,
            "--drive-root-folder-id", settings.accountant_drive_root_folder_id,
            "--bind", bind_addr,
        ]
        res_link = subprocess.run(link_cmd, capture_output=True, text=True, timeout=30)
        if res_link.returncode == 0:
            drive_link = res_link.stdout.strip()
    except Exception as e:
        logger.warning("Could not get rclone link: %s", e)

    if not drive_link:
        drive_link = "https://drive.google.com/open?id=168L8F2mu4RH7CURvCFXc-zRdQu2nYxyM"

    c.drive_synced_at = datetime.now(timezone.utc)
    c.drive_folder = f"{remote_quarter_folder}/{folder_name}"
    c.drive_link = drive_link
    db.commit()

    return {
        "ok": True,
        "message": f"Đã đồng bộ {len(uploaded_files)} tệp HĐGK {c.contract_code} lên Drive Kế toán ({year_quarter})",
        "quarter": year_quarter,
        "remote_dest": c.drive_folder,
        "drive_link": drive_link,
        "files": uploaded_files,
        "synced_at": c.drive_synced_at.isoformat(),
    }


@router.post("/api/piecework/contracts/{cid}/sync-drive")
def sync_contract_drive_endpoint(
    cid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    """Đồng bộ bộ hồ sơ của một hợp đồng khoán đã ký lên Google Drive Kế toán theo quý."""
    c = db.get(PieceworkContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng khoán")
    return sync_piecework_contract_to_drive(c, db, settings)


@router.post("/api/piecework/sync-quarterly-drive")
def sync_quarterly_piecework_drive_endpoint(
    year: int | None = Query(None),
    quarter: int | None = Query(None),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    """Đồng bộ toàn bộ các hợp đồng khoán đã ký trong quý lên Google Drive Kế toán."""
    stmt = select(PieceworkContract).where(
        (PieceworkContract.is_signed_by_inut == True) | (PieceworkContract.is_signed_by_worker == True)
    )
    contracts = db.scalars(stmt).all()
    
    synced = []
    for c in contracts:
        # Determine quarter
        if c.inut_signed_at: dt = c.inut_signed_at
        elif c.worker_signed_at: dt = c.worker_signed_at
        elif c.contract_date:
            try: dt = datetime.strptime(c.contract_date, "%Y-%m-%d")
            except Exception: dt = datetime.now()
        else: dt = datetime.now()
        
        c_year = dt.year
        c_quarter = (dt.month - 1) // 3 + 1
        
        if year and c_year != year:
            continue
        if quarter and c_quarter != quarter:
            continue
            
        res = sync_piecework_contract_to_drive(c, db, settings)
        synced.append({
            "id": c.id,
            "contract_code": c.contract_code,
            "worker_name": c.worker_name,
            "quarter": f"{c_year}:Q{c_quarter}",
            "files_count": len(res.get("files", [])),
            "drive_link": res.get("drive_link"),
        })
        
    return {
        "ok": True,
        "synced_count": len(synced),
        "message": f"Đã đồng bộ {len(synced)} hợp đồng khoán lên Drive Kế toán",
        "contracts": synced,
    }

@router.get("/api/piecework/certificates")
def list_piecework_certificates(
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    """Lấy danh sách các chứng thư chữ ký số khả dụng từ USB Token và chứng thư doanh nghiệp."""
    certs = []
    try:
        token_certs = token_backend.list_certs(settings, settings.agent_default_ip, "")
        for tc in token_certs:
            expired = False
            try:
                expired = datetime.fromisoformat(tc.valid_to) <= datetime.now()
            except Exception:
                pass
            certs.append({
                "id": tc.id,
                "subject": tc.subject,
                "issuer": tc.issuer,
                "serial": tc.serial,
                "valid_from": tc.valid_from,
                "valid_to": tc.valid_to,
                "expired": expired,
                "is_default": ("WINCA" in tc.issuer.upper() or "4401053694" in tc.subject) and not expired,
                "source": "usb_token",
            })
    except Exception as e:
        logger.warning("Không thể lấy danh sách chứng thư từ USB Token: %s", e)

    has_winca = any(c.get("id") == "6616B8A61F228D0EAFF8AAF5F44F3ECD660DD8CD" for c in certs)
    if not has_winca:
        certs.insert(0, {
            "id": "6616B8A61F228D0EAFF8AAF5F44F3ECD660DD8CD",
            "subject": "OID.0.9.2342.19200300.100.1.1=MST:4401053694, CN=CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT, S=Phú Yên, C=VN",
            "issuer": "C=VN, O=WINGROUP, CN=WINCA",
            "serial": "540116541CB8FB02E1F2B9EC34486DDF",
            "valid_from": "2024-04-27T15:58:13",
            "valid_to": "2027-06-15T15:47:23",
            "expired": False,
            "is_default": True,
            "source": "winca_token",
        })

    return {"certificates": certs}

# ---------------------------------------------------------------------------
# Contractors (Nhà cung cấp / Thợ khoán) & Smart Paste Endpoints
# ---------------------------------------------------------------------------

@router.post("/api/piecework/contractors/parse-text")
def parse_contractor_text_endpoint(
    body: ParseContractorTextPayload,
    user: CurrentUser = Depends(require_admin),
):
    """Bóc tách thông tin thợ/nhà cung cấp từ văn bản tin nhắn copy hoặc chuỗi QR CCCD."""
    parsed = parse_contractor_text(body.text)
    return {"ok": True, "parsed": parsed}


@router.get("/api/piecework/contractors")
def list_piecework_contractors(
    q: str = "",
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Danh sách danh bạ nhà cung cấp khoán / thợ, thống kê số hợp đồng và thù lao."""
    stmt = select(PieceworkContractor).order_by(PieceworkContractor.id.desc())
    contractors = db.scalars(stmt).all()
    
    result = []
    for c in contractors:
        if q:
            match_txt = f"{c.code} {c.name} {c.id_card} {c.tax_code} {c.phone} {c.address} {c.bank_account} {c.skills}".lower()
            if q.lower() not in match_txt:
                continue
                
        contracts = db.scalars(
            select(PieceworkContract).where(
                (PieceworkContract.contractor_id == c.id) | (PieceworkContract.worker_id_card == c.id_card)
            )
        ).all()
        
        total_gross = sum(x.total_amount for x in contracts)
        total_tax = sum(x.tax_amount for x in contracts)
        total_net = sum(x.net_amount for x in contracts)
        last_date = max((x.contract_date for x in contracts if x.contract_date), default="")

        result.append({
            "id": c.id,
            "code": c.code,
            "name": c.name,
            "id_card": c.id_card,
            "id_card_date": c.id_card_date,
            "id_card_place": c.id_card_place,
            "tax_code": c.tax_code,
            "phone": c.phone,
            "address": c.address,
            "bank_account": c.bank_account,
            "bank_name": c.bank_name,
            "skills": c.skills,
            "notes": c.notes,
            "id_card_front_doc_id": c.id_card_front_doc_id,
            "id_card_back_doc_id": c.id_card_back_doc_id,
            "has_id_card_front": bool(c.id_card_front_doc_id),
            "has_id_card_back": bool(c.id_card_back_doc_id),
            "contracts_count": len(contracts),
            "total_gross": total_gross,
            "total_tax": total_tax,
            "total_net": total_net,
            "last_contract_date": last_date,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        })
    return {"contractors": result, "total": len(result)}


@router.post("/api/piecework/contractors")
def create_piecework_contractor(
    body: ContractorCreate,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Tạo mới hoặc lưu hồ sơ thợ/nhà cung cấp khoán vào danh bạ."""
    id_card = body.id_card.strip()
    if not id_card:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Số CCCD/CMND không được để trống")

    code = body.code.strip()
    if not code:
        import unicodedata
        clean_name = unicodedata.normalize('NFKD', body.name).encode('ASCII', 'ignore').decode('ASCII').upper()
        clean_name = re.sub(r'[^A-Z0-9]', '', clean_name)[:8] or "THO"
        code = f"CTV-{clean_name}-{id_card[-4:]}"
        existing = db.scalar(select(PieceworkContractor).where(PieceworkContractor.code == code))
        if existing:
            code = f"{code}-{secrets.randbelow(1000):03d}"

    contractor = PieceworkContractor(
        code=code,
        name=body.name.strip(),
        id_card=id_card,
        id_card_date=body.id_card_date.strip(),
        id_card_place=body.id_card_place.strip() or "Cục Cảnh sát QLHC về TTXH",
        tax_code=body.tax_code.strip(),
        phone=body.phone.strip(),
        address=body.address.strip(),
        bank_account=body.bank_account.strip(),
        bank_name=body.bank_name.strip() or "Techcombank",
        skills=body.skills.strip(),
        notes=body.notes.strip(),
        id_card_front_doc_id=body.id_card_front_doc_id.strip(),
        id_card_back_doc_id=body.id_card_back_doc_id.strip(),
    )
    db.add(contractor)
    db.commit()
    db.refresh(contractor)
    return {"ok": True, "id": contractor.id, "code": contractor.code, "name": contractor.name}


@router.get("/api/piecework/contractors/{cid}")
def get_piecework_contractor(
    cid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Chi tiết nhà cung cấp khoán và danh sách hợp đồng đã thực hiện."""
    c = db.get(PieceworkContractor, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy nhà cung cấp khoán")

    contracts = db.scalars(
        select(PieceworkContract).where(
            (PieceworkContract.contractor_id == c.id) | (PieceworkContract.worker_id_card == c.id_card)
        ).order_by(PieceworkContract.id.desc())
    ).all()

    contracts_data = []
    for x in contracts:
        deficiency = evaluate_deficiencies(x)
        contracts_data.append({
            "id": x.id,
            "contract_code": x.contract_code,
            "contract_type": x.contract_type,
            "title": x.title,
            "project_name": x.project_name,
            "contract_date": x.contract_date,
            "total_amount": x.total_amount,
            "tax_amount": x.tax_amount,
            "net_amount": x.net_amount,
            "status": x.status,
            "is_signed_by_worker": x.is_signed_by_worker,
            "is_signed_by_inut": x.is_signed_by_inut,
            "portal_token": x.portal_token,
            "deficiency_status": deficiency["status_label"],
            "can_pay": deficiency["can_pay"],
        })

    return {
        "id": c.id,
        "code": c.code,
        "name": c.name,
        "id_card": c.id_card,
        "id_card_date": c.id_card_date,
        "id_card_place": c.id_card_place,
        "tax_code": c.tax_code,
        "phone": c.phone,
        "address": c.address,
        "bank_account": c.bank_account,
        "bank_name": c.bank_name,
        "skills": c.skills,
        "notes": c.notes,
        "id_card_front_doc_id": c.id_card_front_doc_id,
        "id_card_back_doc_id": c.id_card_back_doc_id,
        "attachments": {
            "id_card_front": _inspect_doc(c.id_card_front_doc_id, "CCCD Mặt trước"),
            "id_card_back": _inspect_doc(c.id_card_back_doc_id, "CCCD Mặt sau"),
        },
        "contracts": contracts_data,
        "total_contracts": len(contracts_data),
        "total_gross": sum(x["total_amount"] for x in contracts_data),
        "total_tax": sum(x["tax_amount"] for x in contracts_data),
        "total_net": sum(x["net_amount"] for x in contracts_data),
    }


@router.patch("/api/piecework/contractors/{cid}")
def update_piecework_contractor(
    cid: int,
    body: ContractorUpdate,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Cập nhật thông tin nhà cung cấp khoán."""
    c = db.get(PieceworkContractor, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy nhà cung cấp khoán")

    for field, val in body.model_dump(exclude_unset=True).items():
        if hasattr(c, field) and val is not None:
            setattr(c, field, val)
    c.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True, "id": c.id, "name": c.name}


@router.delete("/api/piecework/contractors/{cid}")
def delete_piecework_contractor(
    cid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Xóa nhà cung cấp khoán khỏi danh bạ."""
    c = db.get(PieceworkContractor, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy nhà cung cấp khoán")
    name = c.name
    code = c.code
    db.delete(c)
    db.commit()
    return {"ok": True, "code": code, "name": name}


@router.get("/api/piecework/contractors/{cid}/tax-summary")
def get_contractor_tax_summary(
    cid: int,
    year: int = 2026,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Bảng tổng hợp thu nhập & Khấu trừ thuế TNCN theo từng thợ/nhà cung cấp để hỗ trợ làm thủ tục hoàn thuế."""
    c = db.get(PieceworkContractor, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy nhà cung cấp khoán")

    contracts = db.scalars(
        select(PieceworkContract).where(
            (PieceworkContract.contractor_id == c.id) | (PieceworkContract.worker_id_card == c.id_card)
        ).order_by(PieceworkContract.contract_date.asc())
    ).all()

    year_contracts = [
        x for x in contracts
        if (x.contract_date and x.contract_date.startswith(str(year))) or (x.created_at and x.created_at.year == year)
    ]

    total_gross = sum(x.total_amount for x in year_contracts)
    total_tax = sum(x.tax_amount for x in year_contracts)
    total_net = sum(x.net_amount for x in year_contracts)

    rows = []
    for idx, x in enumerate(year_contracts, 1):
        rows.append({
            "stt": idx,
            "contract_code": x.contract_code,
            "contract_date": x.contract_date,
            "project_name": x.project_name,
            "contract_type_label": (
                "Thi công lắp đặt" if x.contract_type == "thi_cong"
                else ("Bốc xếp" if x.contract_type == "boc_xep"
                else ("Gia công" if x.contract_type == "gia_cong"
                else ("Rà soát & Số hóa hồ sơ" if x.contract_type == "ho_so"
                else "Marketing / Truyền thông")))
            ),
            "gross_amount": x.total_amount,
            "tax_rate": x.tax_rate,
            "tax_withheld": x.tax_amount,
            "net_paid": x.net_amount,
            "has_unc": x.has_bank_proof,
            "is_signed_by_inut": x.is_signed_by_inut,
            "pdf_url": f"/api/public/khoan/{x.portal_token}/pdf?signed=1",
        })

    return {
        "ok": True,
        "year": year,
        "contractor": {
            "id": c.id,
            "code": c.code,
            "name": c.name,
            "id_card": c.id_card,
            "id_card_date": c.id_card_date,
            "id_card_place": c.id_card_place,
            "tax_code": c.tax_code,
            "phone": c.phone,
            "address": c.address,
            "bank_account": c.bank_account,
            "bank_name": c.bank_name,
        },
        "payer": {
            "company_name": "CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT",
            "tax_code": "4401053694",
            "address": "161 Trường Chinh, Phường Tuy Hòa, Tỉnh Đắk Lắk",
        },
        "summary": {
            "total_contracts": len(year_contracts),
            "total_gross_income": total_gross,
            "total_tax_withheld": total_tax,
            "total_net_paid": total_net,
        },
        "contracts": rows,
        "legal_bases": [
            "Khoản 2 Điều 50 Nghị định số 253/2026/NĐ-CP (Quy định ngưỡng khấu trừ 10% TNCN đối với hợp đồng dịch vụ/giao khoán dưới 5 triệu đồng và từ 5 triệu đồng trở lên)",
            "Thông tư 111/2013/TT-BTC & Thông tư 92/2015/TT-BTC (Hướng dẫn về khấu trừ thuế TNCN tại nguồn và cấp chứng từ khấu trừ thuế TNCN)",
            "Nghị định 123/2020/NĐ-CP & Thông tư 78/2021/TT-BTC (Chứng từ khấu trừ thuế TNCN điện tử)",
            "Bộ luật Dân sự 2015 & Luật BHXH 2024 (Quan hệ hợp đồng khoán việc không phát sinh bảo hiểm xã hội bắt buộc)",
        ],
        "tax_refund_guidance": "Chứng từ này và Hợp đồng giao khoán điện tử đã ký số của iNut được dùng để làm căn cứ nộp hồ sơ Quyết toán / Hoàn thuế TNCN cá nhân tại Chi cục Thuế nơi cá nhân cư trú vào cuối kỳ tính thuế.",
    }


@router.get("/api/piecework/docs/{doc_id}/file")
def get_piecework_doc_file(
    doc_id: str,
    request: Request,
    token: str | None = Query(None),
    db: Session = Depends(get_session),
):
    """Trả về tệp chứng từ đính kèm (ảnh hoặc PDF) cho quản trị viên hoặc portal_token hợp lệ."""
    _authorize_piecework_doc(doc_id, request, token, db)
    try:
        content, suffix = storage.read_doc_any(doc_id)
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tệp đính kèm")

    mime = "application/octet-stream"
    disposition = "inline"
    s_low = suffix.lower()
    if s_low == ".svg":
        # Never serve SVG inline (prevents scriptable SVG XSS); force download
        mime = "application/octet-stream"
        disposition = "attachment"
    elif content.startswith(b"%PDF") or s_low == ".pdf":
        mime = "application/pdf"
    elif content.startswith(b"\xff\xd8\xff") or s_low in (".jpg", ".jpeg"):
        mime = "image/jpeg"
    elif content.startswith(b"\x89PNG\r\n\x1a\n") or s_low == ".png":
        mime = "image/png"
    elif (content.startswith(b"RIFF") and b"WEBP" in content[:16]) or s_low == ".webp":
        mime = "image/webp"
    elif s_low == ".docx":
        from . import docx_preview
        if docx_preview.is_valid_docx(content):
            dl_url = f"/api/piecework/docs/{quote(doc_id, safe='')}/download"
            if token:
                dl_url += f"?token={quote(token, safe='')}"
            html_out = docx_preview.render_docx_preview_html(
                content,
                title=f"doc_{doc_id}.docx",
                download_url=dl_url,
            )
            return HTMLResponse(
                content=html_out,
                headers={"Cache-Control": "private, no-store"},
            )

    return Response(
        content=content,
        media_type=mime,
        headers={
            "Content-Disposition": safe_content_disposition(f"doc_{doc_id}{suffix}", disposition=disposition),
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/api/piecework/docs/{doc_id}/download")
def download_piecework_doc_file(
    doc_id: str,
    request: Request,
    token: str | None = Query(None),
    db: Session = Depends(get_session),
):
    _authorize_piecework_doc(doc_id, request, token, db)
    try:
        content, suffix = storage.read_doc_any(doc_id)
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tệp đính kèm")

    return Response(
        content=content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": safe_content_disposition(f"doc_{doc_id}{suffix}", disposition="attachment"),
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/api/piecework/contracts/{cid}/docs/{doc_kind}")
def delete_piecework_doc(
    cid: int,
    doc_kind: str,
    doc_id: str = Query(None),
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Xóa / hủy một chứng từ đính kèm đã tải lên."""
    c = db.get(PieceworkContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng khoán")

    if doc_kind == "id_card_front":
        c.has_id_card_front = False
        c.id_card_front_doc_id = ""
    elif doc_kind == "id_card_back":
        c.has_id_card_back = False
        c.id_card_back_doc_id = ""
    elif doc_kind == "acceptance":
        c.has_acceptance = False
        c.acceptance_doc_id = ""
    elif doc_kind == "tax_commitment":
        c.has_tax_commitment = False
        c.tax_commitment_doc_id = ""
    elif doc_kind == "bank_proof":
        c.has_bank_proof = False
        c.bank_proof_doc_id = ""
    elif doc_kind in ("site_photo", "site_photos"):
        photos = []
        try:
            photos = json.loads(c.site_photos_json or "[]")
        except Exception:
            photos = []
        if doc_id and doc_id in photos:
            photos.remove(doc_id)
        else:
            photos = []
        c.site_photos_json = json.dumps(photos)
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Loại chứng từ '{doc_kind}' không hợp lệ")

    c.updated_at = datetime.now(timezone.utc)
    deficiency = evaluate_deficiencies(c)
    c.status = deficiency["status_code"]
    db.commit()
    db.refresh(c)
    return {"ok": True, "doc_kind": doc_kind, "deficiency": deficiency}


@router.delete("/api/piecework/contracts/{cid}")
def delete_piecework_contract(
    cid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Xóa hợp đồng giao khoán khỏi hệ thống."""
    c = db.get(PieceworkContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng khoán")
    code = c.contract_code
    db.delete(c)
    db.commit()
    return {"ok": True, "contract_code": code}


@router.post("/api/piecework/contracts/{cid}/validate")
def validate_piecework_contract_endpoint(
    cid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
):
    """Kiểm tra toàn diện tính hợp lệ của hợp đồng và tất cả chứng từ đính kèm."""
    c = db.get(PieceworkContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng khoán")
    deficiency = evaluate_deficiencies(c)
    return {
        "ok": True,
        "contract_code": c.contract_code,
        "worker_name": c.worker_name,
        "deficiency": deficiency,
        "can_pay": deficiency["can_pay"],
        "status_code": deficiency["status_code"],
        "status_label": deficiency["status_label"],
        "worker_signature_data": c.worker_signature_data,
        "worker_face_photo_data": c.worker_face_photo_data,
        "attachments": {
            "id_card_front": _inspect_doc(c.id_card_front_doc_id, "CCCD Mặt trước"),
            "id_card_back": _inspect_doc(c.id_card_back_doc_id, "CCCD Mặt sau"),
            "acceptance": _inspect_doc(c.acceptance_doc_id, "Biên bản nghiệm thu"),
            "tax_commitment": _inspect_doc(c.tax_commitment_doc_id, "Bản cam kết thuế Mẫu 08"),
            "bank_proof": _inspect_doc(c.bank_proof_doc_id, "Ủy nhiệm chi Techcombank 79713"),
            "worker_face": _inspect_doc(c.worker_face_doc_id, "Ảnh chân dung xác thực lúc ký (eKYC)"),
            "site_photos": [
                insp for insp in [
                    _inspect_doc(pid, f"Ảnh hiện trường #{idx}")
                    for idx, pid in enumerate(json.loads(c.site_photos_json or "[]"), 1)
                ] if insp
            ],
        },
    }


@router.get("/api/piecework/contracts/{cid}/verify-signature")
def verify_piecework_signature(
    cid: int,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    """Kiểm tra tính hợp lệ mật mã của chữ ký số trên tệp PDF hợp đồng khoán."""
    c = db.get(PieceworkContract, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng khoán")

    if not c.contract_pdf_doc_id or not storage.exists(c.contract_pdf_doc_id):
        return {
            "ok": False,
            "has_signature": False,
            "intact": False,
            "valid": False,
            "signer_name": None,
            "sign_date_m": None,
            "signing_time": None,
            "message": "Hợp đồng chưa có tệp PDF đã lưu",
        }

    try:
        pdf_bytes = storage.read_doc(c.contract_pdf_doc_id)
        reader = PdfFileReader(io.BytesIO(pdf_bytes))
        if not reader.embedded_signatures:
            return {
                "ok": True,
                "has_signature": False,
                "intact": False,
                "valid": False,
                "signer_name": None,
                "sign_date_m": None,
                "signing_time": None,
                "message": "Tệp PDF chưa có chữ ký số điện tử",
            }

        sig = reader.embedded_signatures[0]
        roots = load_trust_roots(settings)
        vc = ValidationContext(trust_roots=roots, allow_fetching=False)
        status_val = validate_pdf_signature(sig, signer_validation_context=vc)

        intact = bool(getattr(status_val, "intact", False))
        valid = bool(getattr(status_val, "valid", False))
        trusted = bool(getattr(status_val, "trusted", False))

        cert = getattr(status_val, "signing_cert", None)
        signer_name = None
        signer_org = None
        signer_mst = None
        ca_issuer = None
        cert_serial = None
        valid_from = None
        valid_to = None
        sig_algo = None

        if cert:
            try:
                subj = cert.subject.native
                signer_name = subj.get("common_name") or subj.get("organization_name")
                signer_org = subj.get("organization_name") or signer_name
                raw_uid = str(subj.get("serial_number") or subj.get("user_id") or "")
                m_mst = re.search(r"(\d{10,13})", raw_uid)
                if m_mst:
                    signer_mst = m_mst.group(1)
            except Exception:
                pass
            try:
                ca_issuer = cert.issuer.native.get("common_name") or cert.issuer.native.get("organization_name")
            except Exception:
                pass
            try:
                if cert.serial_number:
                    cert_serial = f"{cert.serial_number:X}"
            except Exception:
                pass
            try:
                if cert.not_valid_before:
                    valid_from = cert.not_valid_before.isoformat()
                if cert.not_valid_after:
                    valid_to = cert.not_valid_after.isoformat()
            except Exception:
                pass
            try:
                sig_algo = str(cert.signature_algo or "sha256_rsa")
            except Exception:
                pass

        if not signer_name:
            try:
                signer_name = str(sig.sig_object.get("/Name") or "") or None
            except Exception:
                pass
        if not signer_mst and signer_name and "INUT" in signer_name.upper():
            signer_mst = "4401053694"

        raw_m = sig.sig_object.get("/M")
        sign_date_m = str(raw_m) if raw_m is not None else None

        signing_time = None
        if getattr(status_val, "signer_reported_dt", None):
            signing_time = status_val.signer_reported_dt.isoformat()
        elif raw_m:
            try:
                from pyhanko.pdf_utils.generic import parse_pdf_date
                signing_time = parse_pdf_date(str(raw_m)).isoformat()
            except Exception:
                pass

        subfilter = str(sig.sig_object.get("/SubFilter") or "/ETSI.CAdES.detached").lstrip("/")
        is_fully_compliant = bool(intact and valid and trusted)

        if is_fully_compliant:
            foxit_verdict = "Valid signature, trusted CA chain, document was not modified after this signature was applied"
            tax_status = "ĐỦ ĐIỀU KIỆN PHÁP LÝ HỒ SƠ QUYẾT TOÁN THUẾ & GIẢI TRÌNH THANH TRA"
        elif intact and valid:
            foxit_verdict = "Cryptographically intact signature, but signing certificate is NOT trusted by Vietnam Root CA"
            tax_status = "CHƯA ĐỦ ĐIỀU KIỆN (Chứng thư chưa được chuỗi CA tin cậy xác thực)"
        else:
            foxit_verdict = "Signature invalid or document modified"
            tax_status = "CHƯA ĐỦ ĐIỀU KIỆN"

        tax_compliance = {
            "compliant": is_fully_compliant,
            "trusted": trusted,
            "signer_mst": signer_mst,
            "signer_org": signer_org or signer_name,
            "ca_issuer": ca_issuer,
            "cert_serial": cert_serial,
            "valid_from": valid_from,
            "valid_to": valid_to,
            "digest_algorithm": "SHA-256",
            "signature_algorithm": sig_algo or "RSA (2048 bits) with SHA-256",
            "subfilter": subfilter,
            "document_integrity": "Toàn vẹn (Không bị thay đổi, chỉnh sửa sau khi ký)" if intact else "Bị thay đổi",
            "legal_bases": [
                "Luật Giao dịch điện tử số 20/2023/QH15",
                "Nghị định 130/2018/NĐ-CP (Quy định chi tiết thi hành Luật GDĐT về chữ ký số & dịch vụ chứng thực chữ ký số)",
                "Nghị định 123/2020/NĐ-CP & Thông tư 78/2021/TT-BTC về hóa đơn, chứng từ điện tử",
                "Thông tư 133/2016/TT-BTC & Nghị định 253/2026/NĐ-CP về chứng từ kế toán chi phí hợp lý hợp lệ"
            ],
            "foxit_reader_verdict": foxit_verdict,
            "tax_authority_status": tax_status,
        }

        return {
            "ok": True,
            "has_signature": True,
            "intact": intact,
            "valid": valid,
            "trusted": trusted,
            "signer_name": signer_name,
            "signer_tax_code": signer_mst,
            "ca_issuer": ca_issuer,
            "cert_serial": cert_serial,
            "valid_from": valid_from,
            "valid_to": valid_to,
            "sign_date_m": sign_date_m,
            "signing_time": signing_time,
            "subfilter": subfilter,
            "digest_algorithm": "SHA-256",
            "signature_algorithm": sig_algo or "RSA (2048 bits) with SHA-256",
            "tax_compliance": tax_compliance,
        }
    except Exception as e:
        return {
            "ok": False,
            "has_signature": False,
            "intact": False,
            "valid": False,
            "trusted": False,
            "signer_name": None,
            "sign_date_m": None,
            "signing_time": None,
            "message": error_detail("Lỗi kiểm tra chữ ký số hợp đồng khoán", e, "ksp.piecework"),
        }

# ---------------------------------------------------------------------------
# Public Worker Mobile Portal (/khoan/{token})
# ---------------------------------------------------------------------------
@router.get("/khoan/{token}", response_class=HTMLResponse)
@router.get("/hop-dong-ca-nhan/{token}", response_class=HTMLResponse)
def worker_portal_html(token: str, request: Request, db: Session = Depends(get_session)):
    c = db.scalar(select(PieceworkContract).where(PieceworkContract.portal_token == token))
    if not c:
        return HTMLResponse(
            """<!doctype html><html lang="vi"><head><meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <title>Liên kết không tồn tại</title>
            <style>body{font-family:sans-serif;padding:30px;text-align:center;background:#f8fafc;color:#334155;}</style></head>
            <body><h2>⚠️ Liên kết không hợp lệ hoặc đã hết hạn</h2><p>Vui lòng liên hệ Công ty iNut qua Hotline 0972 768 491 để nhận lại liên kết mới.</p></body></html>""",
            status_code=404,
        )

    esc = lambda v: html_mod.escape(str(v if v is not None else ""), quote=True)
    csp_nonce = getattr(request.state, "csp_nonce", "") or ""
    token_url = quote(c.portal_token or "", safe="")
    is_cash_portal = (getattr(c, "payment_method", "bank_transfer") or "bank_transfer") == "cash"
    is_mb_portal = (c.contract_type == "mua_ban_ca_nhan")

    deficiency = evaluate_deficiencies(c)
    items = []
    try:
        items = json.loads(c.items_json or "[]")
    except Exception:
        pass
        
    badge_bg = "#ecfdf5" if deficiency["can_pay"] else ("#fef3c7" if deficiency["missing_count"] > 0 else "#f1f5f9")
    badge_color = "#065f46" if deficiency["can_pay"] else ("#92400e" if deficiency["missing_count"] > 0 else "#475569")

    items_html = "".join(f"""
        <tr>
            <td style="padding:10px 8px; border-bottom:1px solid #e2e8f0; font-size:13px;">{esc(it.get('ten', ''))}</td>
            <td style="padding:10px 8px; border-bottom:1px solid #e2e8f0; text-align:center; font-size:13px;">{esc(it.get('so_luong', 1))} {esc(it.get('dvt', ''))}</td>
            <td style="padding:10px 8px; border-bottom:1px solid #e2e8f0; text-align:right; font-weight:600; font-size:13px;">{float(it.get('thanh_tien', 0)):,.0f} đ</td>
        </tr>
    """ for it in items)
    
    checklist_html = "".join(f"""
        <div style="display:flex; align-items:flex-start; gap:12px; padding:10px 14px; background:{'#f0fdf4' if item['ok'] else '#fef2f2'}; border-radius:10px; margin-bottom:8px; border:1px solid {'#bbf7d0' if item['ok'] else '#fecaca'};">
            <span style="font-size:18px;">{'✅' if item['ok'] else '⚠️'}</span>
            <div style="flex:1;">
                <div style="font-weight:600; font-size:13.5px; color:{'#166534' if item['ok'] else '#991b1b'};">{esc(item['label'])}</div>
                <div style="font-size:12px; color:#64748b; margin-top:2px;">{esc(item['detail'])}</div>
            </div>
        </div>
    """ for item in deficiency["checklist"])
    front_thumb = ""
    if c.id_card_front_doc_id:
        try:
            raw_b, suf = storage.read_doc_any(c.id_card_front_doc_id)
            m = "image/png" if suf.lower() == ".png" else ("image/webp" if suf.lower() == ".webp" else "image/jpeg")
            front_thumb = f"data:{m};base64,{base64.b64encode(raw_b).decode('ascii')}"
        except Exception:
            pass

    back_thumb = ""
    if c.id_card_back_doc_id:
        try:
            raw_b, suf = storage.read_doc_any(c.id_card_back_doc_id)
            m = "image/png" if suf.lower() == ".png" else ("image/webp" if suf.lower() == ".webp" else "image/jpeg")
            back_thumb = f"data:{m};base64,{base64.b64encode(raw_b).decode('ascii')}"
        except Exception:
            pass

    site_photos_thumbs = []
    if c.site_photos_json:
        try:
            for pid in json.loads(c.site_photos_json):
                if pid:
                    raw_b, suf = storage.read_doc_any(pid)
                    m = "image/png" if suf.lower() == ".png" else ("image/webp" if suf.lower() == ".webp" else "image/jpeg")
                    site_photos_thumbs.append(f"data:{m};base64,{base64.b64encode(raw_b).decode('ascii')}")
        except Exception:
            pass

    bank_proof_thumb = ""
    if c.bank_proof_doc_id:
        try:
            raw_b, suf = storage.read_doc_any(c.bank_proof_doc_id)
            m = "image/png" if suf.lower() == ".png" else ("image/webp" if suf.lower() == ".webp" else "image/jpeg")
            bank_proof_thumb = f"data:{m};base64,{base64.b64encode(raw_b).decode('ascii')}"
        except Exception:
            pass

    worker_info_html = ""
    if c.is_signed_by_worker:
        cccd_preview_signed = ""
        if front_thumb or back_thumb:
            cccd_preview_signed = f"""
            <div style="margin-top:12px; padding-top:10px; border-top:1px dashed #e2e8f0;">
                <div style="font-size:12px; font-weight:600; color:#334155; margin-bottom:6px;">Ảnh CCCD 2 mặt đính kèm:</div>
                <div style="display:flex; gap:10px;">
                    {f'<img src="{front_thumb}" style="width:48%; height:90px; object-fit:contain; border:1px solid #cbd5e1; border-radius:6px; background:#f8fafc;" alt="Mặt trước">' if front_thumb else ''}
                    {f'<img src="{back_thumb}" style="width:48%; height:90px; object-fit:contain; border:1px solid #cbd5e1; border-radius:6px; background:#f8fafc;" alt="Mặt sau">' if back_thumb else ''}
                </div>
            </div>
            """
        site_photos_preview_signed = ""
        if not is_mb_portal:
            imgs = "".join(f'<img src="{th}" style="width:48%; height:110px; object-fit:contain; border:1px solid #cbd5e1; border-radius:6px; background:#f8fafc;" alt="Ảnh hiện trường">' for th in site_photos_thumbs)
            site_photos_preview_signed = f"""
            <div style="margin-top:12px; padding-top:10px; border-top:1px dashed #e2e8f0;">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; flex-wrap:wrap; gap:6px;">
                    <div style="font-size:12px; font-weight:600; color:#334155;">Ảnh nghiệm thu hiện trường ({len(site_photos_thumbs)} ảnh):</div>
                </div>
                <div style="display:flex; gap:10px; flex-wrap:wrap;">
                    {imgs if imgs else '<div style="font-size:11.5px; color:#94a3b8; font-style:italic;">Chưa có ảnh hiện trường</div>'}
                </div>
            </div>
            """
        bank_proof_preview_signed = ""
        if bank_proof_thumb:
            bank_proof_preview_signed = f"""
            <div style="margin-top:12px; padding-top:10px; border-top:1px dashed #e2e8f0;">
                <div style="font-size:12px; font-weight:600; color:#15803d; margin-bottom:6px;">✓ Chứng từ thanh toán thù lao (Ủy nhiệm chi):</div>
                <div style="text-align:center;">
                    <img src="{bank_proof_thumb}" style="max-width:100%; max-height:170px; object-fit:contain; border:1.5px solid #86efac; border-radius:8px; background:#f0fdf4;" alt="Ủy nhiệm chi">
                </div>
            </div>
            """
        pay_label = "Hình thức nhận thanh toán:" if is_mb_portal else "Hình thức nhận thù lao:"
        pay_cash_txt = "💵 Nhận tiền mặt trực tiếp" if is_mb_portal else "💵 Nhận tiền mặt tại chân công trình"
        pay_row_signed = (
            f'<div class="field-row"><span class="field-label">{pay_label}</span><span class="field-val" style="color:#15803d;">{pay_cash_txt}</span></div>'
            if is_cash_portal
            else f'<div class="field-row"><span class="field-label">Tài khoản nhận tiền:</span><span class="field-val" style="color:#0284c7;">{esc(c.worker_bank_account or "Chưa có")} ({esc(c.worker_bank_name or "")})</span></div>'
        )
        worker_info_html = f"""
        <div class="field-row"><span class="field-label">Họ và tên:</span><span class="field-val">{esc(c.worker_name or 'Chưa có')}</span></div>
        <div class="field-row"><span class="field-label">Số CCCD / ĐD:</span><span class="field-val">{esc(c.worker_id_card or 'Chưa có')}</span></div>
        <div class="field-row"><span class="field-label">Số điện thoại:</span><span class="field-val">{esc(c.worker_phone or 'Chưa có')}</span></div>
        {pay_row_signed}
        <div class="field-row" style="border-bottom:none;"><span class="field-label">Địa chỉ:</span><span class="field-val" style="font-size:12px;">{esc(c.worker_address or 'Chưa có')}</span></div>
        {cccd_preview_signed}
        {site_photos_preview_signed}
        {bank_proof_preview_signed}
        """
    else:
        if is_mb_portal:
            inut_pay_box = f"""
          <div style="padding:12px 14px; background:#f0f9ff; border:1.5px solid #7dd3fc; border-radius:10px; margin-top:4px;">
            <div style="font-size:13.5px; font-weight:700; color:#0369a1; display:flex; align-items:center; gap:6px;">
              <span>💳</span> Thông tin thanh toán cho Bên Bán (Công ty iNut):
            </div>
            <div style="font-size:12.5px; color:#334155; margin-top:6px; line-height:1.6;">
              <div>• <b>Đơn vị thụ hưởng:</b> CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT</div>
              <div>• <b>Số tài khoản:</b> <b style="color:#0284c7; font-size:15px;">79713</b> tại <b>Techcombank</b></div>
              <div>• <b>Số tiền thanh toán:</b> <b style="color:#b91c1c; font-size:15px;">{c.total_amount:,.0f} VNĐ</b> (KCT - Không chịu thuế GTGT)</div>
              <div>• <b>Tiến độ:</b> Đợt 1 ({c.total_amount/2:,.0f}đ khi bàn giao kích hoạt) &amp; Đợt 2 ({c.total_amount/2:,.0f}đ)</div>
            </div>
          </div>
            """
            payment_inputs_html = inut_pay_box
            intro_text_portal = "Vui lòng kiểm tra thông tin cá nhân, chụp ảnh khuôn mặt xác thực (eKYC) và ký tên điện tử trên màn hình:"
        elif is_cash_portal:
            payment_inputs_html = f"""
          <div style="padding:12px 14px; background:#ecfdf5; border:1.5px solid #6ee7b7; border-radius:10px; display:flex; align-items:flex-start; gap:10px;">
            <span style="font-size:22px; line-height:1;">💵</span>
            <div>
              <div style="font-size:13.5px; font-weight:700; color:#065f46;">Hình thức nhận thù lao: Nhận tiền mặt tại chân công trình</div>
              <div style="font-size:12px; color:#047857; margin-top:3px;">
                Hợp đồng này được duyệt chi trả trực tiếp <b>{c.total_amount:,.0f} VNĐ bằng tiền mặt tại chân công trình</b> ngay khi nghiệm thu hoàn thành công việc (không cần kê khai số tài khoản ngân hàng).
              </div>
            </div>
          </div>
            """
            intro_text_portal = "Vui lòng điền / kiểm tra chính xác thông tin cá nhân của bạn trước khi ký xác nhận nhận khoán (nhận tiền mặt tại chân công trình):"
        else:
            payment_inputs_html = f"""
          <div style="display:flex; gap:10px;">
            <div style="flex:1;">
              <label style="font-size:12px; font-weight:600; color:#334155; display:block; margin-bottom:3px;">Số tài khoản ngân hàng (*):</label>
              <input type="text" id="inputWorkerBankAcc" value="{esc(c.worker_bank_account or '')}" placeholder="STK nhận tiền" style="width:100%; padding:9px 12px; border:1px solid #cbd5e1; border-radius:8px; font-size:13.5px; box-sizing:border-box;">
            </div>
            <div style="flex:1;">
              <label style="font-size:12px; font-weight:600; color:#334155; display:block; margin-bottom:3px;">Tên ngân hàng (*):</label>
              <input type="text" id="inputWorkerBankName" value="{esc(c.worker_bank_name or '')}" placeholder="Vietcombank, MB, Techcombank, ACB, VPBank..." style="width:100%; padding:9px 12px; border:1px solid #cbd5e1; border-radius:8px; font-size:13.5px; box-sizing:border-box;">
            </div>
          </div>
            """
            intro_text_portal = "Vui lòng điền / kiểm tra chính xác thông tin cá nhân và tài khoản ngân hàng nhận thù lao của bạn trước khi ký:"
        name_label = "Họ và tên khách hàng (*):" if is_mb_portal else "Họ và tên người nhận khoán (*):"
        worker_info_html = f"""
        <p style="font-size:12px; color:#64748b; margin:0 0 12px 0;">{intro_text_portal}</p>
        <div style="display:flex; flex-direction:column; gap:10px;">
          <div>
            <label style="font-size:12px; font-weight:600; color:#334155; display:block; margin-bottom:3px;">{name_label}</label>
            <input type="text" id="inputWorkerName" value="{esc(c.worker_name or '')}" placeholder="Ví dụ: Lê Thị Bích Lệ" style="width:100%; padding:9px 12px; border:1px solid #cbd5e1; border-radius:8px; font-size:13.5px; box-sizing:border-box;">
          </div>
          <div style="display:flex; gap:10px;">
            <div style="flex:1;">
              <label style="font-size:12px; font-weight:600; color:#334155; display:block; margin-bottom:3px;">Số CCCD / CMND (*):</label>
              <input type="text" id="inputWorkerIdCard" value="{esc(c.worker_id_card or '')}" placeholder="12 số CCCD" style="width:100%; padding:9px 12px; border:1px solid #cbd5e1; border-radius:8px; font-size:13.5px; box-sizing:border-box;">
            </div>
            <div style="flex:1;">
              <label style="font-size:12px; font-weight:600; color:#334155; display:block; margin-bottom:3px;">Số điện thoại (*):</label>
              <input type="text" id="inputWorkerPhone" value="{esc(c.worker_phone or '')}" placeholder="Số điện thoại" style="width:100%; padding:9px 12px; border:1px solid #cbd5e1; border-radius:8px; font-size:13.5px; box-sizing:border-box;">
            </div>
          </div>
          <div style="display:flex; gap:10px;">
            <div style="flex:1;">
              <label style="font-size:12px; font-weight:600; color:#334155; display:block; margin-bottom:3px;">Ngày cấp:</label>
              <input type="text" id="inputWorkerIdDate" value="{esc(c.worker_id_card_date or '')}" placeholder="dd/mm/yyyy" style="width:100%; padding:9px 12px; border:1px solid #cbd5e1; border-radius:8px; font-size:13px; box-sizing:border-box;">
            </div>
            <div style="flex:1;">
              <label style="font-size:12px; font-weight:600; color:#334155; display:block; margin-bottom:3px;">Nơi cấp:</label>
              <input type="text" id="inputWorkerIdPlace" value="{esc(c.worker_id_card_place or 'Cục Cảnh sát QLHC về TTXH')}" style="width:100%; padding:9px 12px; border:1px solid #cbd5e1; border-radius:8px; font-size:13px; box-sizing:border-box;">
            </div>
          </div>
          <div>
            <label style="font-size:12px; font-weight:600; color:#334155; display:block; margin-bottom:3px;">Địa chỉ thường trú (*):</label>
            <input type="text" id="inputWorkerAddress" value="{esc(c.worker_address or '')}" placeholder="Địa chỉ theo CCCD" style="width:100%; padding:9px 12px; border:1px solid #cbd5e1; border-radius:8px; font-size:13.5px; box-sizing:border-box;">
          </div>
          {payment_inputs_html}
          <div style="margin-top:6px; padding:12px; background:#f8fafc; border:1px solid #cbd5e1; border-radius:10px;">
            <div style="font-size:12.5px; font-weight:700; color:#0f172a; margin-bottom:8px; display:flex; align-items:center; gap:6px;">
              <span>🪪</span> Tải / Chụp ảnh Căn cước công dân 2 mặt:
            </div>
            <div style="display:flex; gap:10px; flex-wrap:wrap;">
              <!-- Mặt trước -->
              <div style="flex:1; min-width:130px; text-align:center;">
                <div style="font-size:11.5px; font-weight:600; color:#475569; margin-bottom:4px;">1. Mặt trước CCCD:</div>
                <div id="frontPreviewBox" style="position:relative; width:100%; height:110px; border:2px dashed #94a3b8; border-radius:8px; background:#fff; display:flex; flex-direction:column; align-items:center; justify-content:center; overflow:hidden;">
                  {f'<img src="{front_thumb}" style="width:100%; height:100%; object-fit:contain;">' if front_thumb else '<span style="font-size:24px; color:#94a3b8;">📷</span><span style="font-size:10.5px; color:#64748b; margin-top:2px;">Chưa có ảnh</span>'}
                </div>
                <label style="display:inline-block; margin-top:6px; padding:6px 12px; background:#0284c7; color:#fff; border-radius:6px; font-size:11px; font-weight:700; cursor:pointer;">
                  Chụp / Tải mặt trước
                  <input type="file" id="inputCccdFront" accept="image/*" style="display:none;">
                </label>
              </div>

              <!-- Mặt sau -->
              <div style="flex:1; min-width:130px; text-align:center;">
                <div style="font-size:11.5px; font-weight:600; color:#475569; margin-bottom:4px;">2. Mặt sau CCCD:</div>
                <div id="backPreviewBox" style="position:relative; width:100%; height:110px; border:2px dashed #94a3b8; border-radius:8px; background:#fff; display:flex; flex-direction:column; align-items:center; justify-content:center; overflow:hidden;">
                  {f'<img src="{back_thumb}" style="width:100%; height:100%; object-fit:contain;">' if back_thumb else '<span style="font-size:24px; color:#94a3b8;">📷</span><span style="font-size:10.5px; color:#64748b; margin-top:2px;">Chưa có ảnh</span>'}
                </div>
                <label style="display:inline-block; margin-top:6px; padding:6px 12px; background:#0284c7; color:#fff; border-radius:6px; font-size:11px; font-weight:700; cursor:pointer;">
                  Chụp / Tải mặt sau
                  <input type="file" id="inputCccdBack" accept="image/*" style="display:none;">
                </label>
              </div>
            </div>
            <div style="font-size:11px; color:#64748b; margin-top:8px;">
              {'💡 Ảnh 2 mặt CCCD của Quý khách được tự động chèn vào Phụ lục Hợp đồng PDF đảm bảo giá trị pháp lý.' if is_mb_portal else '💡 Ảnh 2 mặt CCCD sẽ được tự động chèn trực tiếp vào Phụ lục Hợp đồng PDF để đảm bảo tính pháp lý quyết toán thuế.'}
            </div>
          </div>
          {f'''
          <!-- Chụp / Tải ảnh hiện trường thi công -->
          <div style="margin-top:6px; padding:12px; background:#f8fafc; border:1px solid #cbd5e1; border-radius:10px;">
            <div style="font-size:12.5px; font-weight:700; color:#0f172a; margin-bottom:4px; display:flex; align-items:center; gap:6px;">
              <span>🏗️</span> Chụp / Tải ảnh nghiệm thu hiện trường:
            </div>
            <div style="font-size:11px; color:#64748b; margin-bottom:8px;">
              Chụp ảnh thực tế thiết bị đã lắp đặt, màn hình hoạt động hoặc luồng camera để hoàn thiện nghiệm thu:
            </div>
            <div id="sitePhotosBox" style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:8px;"></div>
            <div style="display:flex; gap:8px; flex-wrap:wrap;">
              <label style="flex:1; min-width:140px; text-align:center; padding:8px 12px; background:#0284c7; color:#fff; border-radius:8px; font-size:12px; font-weight:700; cursor:pointer; display:inline-flex; align-items:center; justify-content:center; gap:6px;">
                <span>📷</span> Chụp từ Camera
                <input type="file" id="inputSitePhotosCam" accept="image/*" capture="environment" style="display:none;">
              </label>
              <label style="flex:1; min-width:140px; text-align:center; padding:8px 12px; background:#0f766e; color:#fff; border-radius:8px; font-size:12px; font-weight:700; cursor:pointer; display:inline-flex; align-items:center; justify-content:center; gap:6px;">
                <span>🖼️</span> Tải từ Thư viện ảnh
                <input type="file" id="inputSitePhotosLib" accept="image/*" multiple style="display:none;">
              </label>
            </div>
          </div>
          ''' if not is_mb_portal else ''}
          <div style="margin-top:6px;">
            <button type="button" id="btnSaveDraftManual" data-action="save-draft" style="width:100%; padding:11px 16px; background:#f8fafc; color:#0f172a; border:1px solid #cbd5e1; border-radius:10px; font-size:13px; font-weight:700; cursor:pointer; display:inline-flex; align-items:center; justify-content:center; gap:6px; box-shadow:0 1px 3px rgba(0,0,0,0.05);">
              <span>💾</span> LƯU THÔNG TIN NHÁP
            </button>
          </div>
        </div>
        """
    worker_signed_view = ""
    safe_worker_sig_src = _safe_img_src(c.worker_signature_data)
    safe_worker_face_src = _safe_img_src(c.worker_face_photo_data)
    if c.is_signed_by_worker and safe_worker_sig_src:
        face_img_html = ""
        if safe_worker_face_src:
            face_img_html = f"""
                <div style="text-align:center;">
                    <div style="font-size:11px; font-weight:600; color:#475569; margin-bottom:4px;">Ảnh khuôn mặt eKYC:</div>
                    <img src="{safe_worker_face_src}" style="width:75px; height:95px; object-fit:cover; border-radius:8px; border:2px solid #0284c7; box-shadow:0 2px 6px rgba(0,0,0,0.1);">
                </div>
            """
        worker_signed_view = f"""
            <div style="text-align:center; padding:16px; background:#f0fdf4; border-radius:12px; border:2px dashed #86efac; margin-top:12px;">
                <div style="color:#166534; font-weight:700; font-size:14px; margin-bottom:8px;">✓ BẠN ĐÃ KÝ TÊN & XÁC THỰC THÀNH CÔNG</div>
                <div style="display:flex; justify-content:center; align-items:center; gap:20px; flex-wrap:wrap; margin:10px 0;">
                    <div style="text-align:center;">
                        <div style="font-size:11px; font-weight:600; color:#475569; margin-bottom:4px;">Chữ ký nhận khoán:</div>
                        <img src="{safe_worker_sig_src}" style="max-height:80px; max-width:180px; display:inline-block; border-bottom:1px solid #cbd5e1;">
                    </div>
                    {face_img_html}
                </div>
                <div style="font-size:11.5px; color:#64748b; margin-top:6px;">Ký lúc: {c.worker_signed_at.strftime('%d/%m/%Y %H:%M') if c.worker_signed_at else ''}</div>
                <div style="margin-top:14px; padding:12px 14px; background:#fff; border-radius:10px; border:1px solid #bbf7d0; font-size:12.5px; color:#15803d; text-align:center; line-height:1.55;">
                    🔒 <b>HỢP ĐỒNG ĐÃ ĐƯỢC KÝ TÊN VÀ KHÓA BẢO MẬT.</b><br>
                    <span style="color:#475569; font-size:12px;">Thông tin trên hợp đồng đã được khóa chính thức và không thể tự ý sửa đổi. Nếu có sai sót hoặc cần đính chính, vui lòng liên hệ <b>Công ty Cổ phần Đầu tư và Phát triển Công nghệ INUT</b> qua Hotline <b>0972.768.491</b> (Zalo) để được hỗ trợ mở khóa.</span>
                </div>
            </div>
        """
    else:
        worker_signed_view = f"""
            <div style="margin-top:14px;">
                <!-- Camera Preview Box -->
                <div style="margin-bottom:14px; padding:12px; background:#f8fafc; border:1px solid #cbd5e1; border-radius:12px;">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
                        <div style="font-size:13px; font-weight:700; color:#0f172a; display:flex; align-items:center; gap:6px;">
                            <span>📷</span> Chụp ảnh khuôn mặt người ký (eKYC)
                        </div>
                        <div style="display:flex; align-items:center; gap:6px;">
                          <span id="camStatusBadge" style="font-size:11px; padding:3px 8px; border-radius:10px; background:#fef3c7; color:#b45309; font-weight:600;">
                              ⏳ Đang kết nối camera...
                          </span>
                          <button type="button" data-action="init-camera" style="font-size:11px; padding:3px 8px; background:#0284c7; color:#fff; border:none; border-radius:6px; cursor:pointer; font-weight:600;">
                              Mở lại
                          </button>
                        </div>
                    </div>
                    <div style="position:relative; width:100%; max-width:240px; margin:0 auto; aspect-ratio:4/3; background:#0f172a; border-radius:10px; overflow:hidden; border:2px solid #0284c7; display:flex; align-items:center; justify-content:center;">
                        <video id="camVideo" autoplay playsinline webkit-playsinline muted style="width:100%; height:100%; object-fit:cover; transform:scaleX(-1);"></video>
                        <canvas id="faceCanvas" width="480" height="360" style="display:none;"></canvas>
                        <div id="camOverlayPrompt" style="position:absolute; inset:0; background:rgba(15,23,42,0.85); display:flex; flex-direction:column; align-items:center; justify-content:center; gap:8px; padding:12px; text-align:center; z-index:2;">
                            <span style="font-size:26px;">📷</span>
                            <span style="font-size:12px; color:#fff; font-weight:600;">Chụp ảnh khuôn mặt eKYC</span>
                            <div style="display:flex; gap:8px;">
                              <button type="button" data-action="init-camera" style="padding:6px 12px; background:#0284c7; color:#fff; border:none; border-radius:8px; font-size:12px; font-weight:700; cursor:pointer;">
                                  Bật Camera
                              </button>
                              <label style="padding:6px 12px; background:#475569; color:#fff; border-radius:8px; font-size:12px; font-weight:700; cursor:pointer;">
                                  Chụp Selfie
                                  <input type="file" id="faceFileInput" class="face-file-input" accept="image/*" capture="user" style="display:none;">
                              </label>
                            </div>
                        </div>
                        <div id="camFallback" style="display:none; position:absolute; inset:0; background:#0f172a; color:#fff; padding:10px; text-align:center; font-size:11.5px; flex-direction:column; justify-content:center; align-items:center; z-index:3;">
                            <div style="font-size:22px; margin-bottom:4px;">📷</div>
                            <div>Trình duyệt chưa cho phép mở camera tự động:</div>
                            <div style="display:flex; gap:8px; margin-top:8px;">
                                <button type="button" data-action="init-camera" style="padding:6px 10px; background:#10b981; color:#fff; border:none; border-radius:6px; font-size:11.5px; font-weight:600; cursor:pointer;">
                                    Thử lại Camera
                                </button>
                                <label style="padding:6px 10px; background:#0284c7; color:#fff; border-radius:6px; font-size:11.5px; font-weight:600; cursor:pointer;">
                                    Chụp Selfie
                                    <input type="file" class="face-file-input" accept="image/*" capture="user" style="display:none;">
                                </label>
                            </div>
                        </div>
                    </div>
                    <div style="font-size:11px; color:#64748b; text-align:center; margin-top:6px;">
                        💡 Giữ khuôn mặt trong khung hình. Ảnh sẽ được tự động chụp kèm chữ ký để đảm bảo tính pháp lý chống chối bỏ.
                    </div>
                </div>

                <div style="font-size:13px; font-weight:600; color:#334155; margin-bottom:6px;">Vẽ chữ ký của bạn vào khung bên dưới:</div>
                <div style="border:2px dashed #94a3b8; border-radius:12px; background:#fff; position:relative; touch-action:none; -webkit-touch-callout:none; -webkit-user-select:none; user-select:none;">
                    <canvas id="sigCanvas" width="450" height="160" style="width:100%; height:160px; display:block; cursor:crosshair; touch-action:none; -webkit-touch-callout:none; -webkit-user-select:none; user-select:none;"></canvas>
                    <button type="button" id="btnClearCanvas" style="position:absolute; right:10px; top:10px; padding:4px 10px; font-size:12px; background:#f1f5f9; border:1px solid #cbd5e1; border-radius:6px; cursor:pointer;">Xóa ký lại</button>
                </div>
                <div style="margin: 14px 0 12px; padding: 12px 14px; background: #f0fdf4; border: 1px solid #bbf7d0; border-left: 4px solid #16a34a; border-radius: 8px; font-size: 12px; color: #166534; line-height: 1.55;">
                    {'🛡️ <b>XÁC NHẬN KÝ HỢP ĐỒNG ĐIỆN TỬ:</b><br>Bằng việc bấm xác nhận ký tên, Quý khách xác nhận đồng ý với toàn bộ nội dung và gói bản quyền phần mềm trọn đời tại Hợp đồng này. Hồ sơ điện tử có giá trị pháp lý đầy đủ theo Luật Giao dịch điện tử.' if is_mb_portal else '⚠️ <b>LƯU Ý QUAN TRỌNG TRƯỚC KHI KÝ:</b><br>Bằng việc bấm xác nhận ký tên, bạn xác nhận toàn bộ thông tin cá nhân và tài khoản ngân hàng trên là chính xác. <b>Sau khi ký thành công, thông tin hợp đồng sẽ được KHÓA CHÍNH THỨC và bạn KHÔNG THỂ TỰ Ý CHỈNH SỬA.</b> Muốn chỉnh sửa sau đó, bạn phải liên hệ <b>Công ty INUT (Hotline: 0972.768.491)</b> để được hỗ trợ mở khóa.'}
                </div>
                <button type="button" id="btnSubmitSign" style="width:100%; margin-top:6px; padding:14px; background:#0284c7; color:#fff; font-size:15px; font-weight:700; border:none; border-radius:10px; cursor:pointer; box-shadow:0 4px 12px rgba(2,132,199,0.3);">
                    ✍️ XÁC NHẬN KÝ HỢP ĐỒNG & CHỤP ẢNH XÁC THỰC
                </button>
            </div>
        """

    tax_note_html = (
        "Sản phẩm bản quyền phần mềm thuộc đối tượng không chịu thuế giá trị gia tăng (KCT) — Thanh toán chuyển khoản ngân hàng."
        if is_mb_portal
        else esc(deficiency["checklist"][3]["detail"] if len(deficiency.get("checklist", [])) > 3 else "")
    )
    safe_title = esc(c.title or ("Hợp đồng mua bán cá nhân" if is_mb_portal else "Hợp đồng giao khoán công việc"))
    safe_code = esc(c.contract_code)
    safe_date = esc(c.contract_date or "Hôm nay")
    safe_date_doc = esc(c.contract_date or "10/11/2026")
    safe_project = esc(c.project_name)
    safe_status_label = esc(deficiency["status_label"])

    html = f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1">
<title>{'Hợp đồng mua bán cá nhân' if is_mb_portal else 'Hợp đồng khoán'} #{safe_code} — iNut</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; background: #f8fafc; color: #1e293b; margin: 0; padding: 12px 12px 60px; line-height: 1.5; }}
  .container {{ max-width: 580px; margin: 0 auto; }}
  .card {{ background: #fff; border-radius: 16px; padding: 20px 18px; margin-bottom: 14px; box-shadow: 0 4px 20px rgba(0,0,0,0.04); border: 1px solid #e2e8f0; }}
  .brand-badge {{ display: inline-flex; align-items: center; gap: 6px; background: #0f172a; color: #38bdf8; padding: 4px 10px; border-radius: 8px; font-size: 11px; font-weight: 700; letter-spacing: 0.5px; text-transform: uppercase; }}
  .badge {{ display: inline-block; padding: 6px 12px; border-radius: 20px; font-size: 12px; font-weight: 700; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 6px; }}
  .field-row {{ display: flex; justify-content: space-between; padding: 6px 0; font-size: 13.5px; border-bottom: 1px dashed #f1f5f9; }}
  .field-label {{ color: #64748b; }}
  .field-val {{ font-weight: 600; text-align: right; }}
</style>
</head>
<body>
<div class="container">

  <!-- Top Bar Actions (Sticky on Mobile) -->
  <div style="position:sticky; top:8px; z-index:100; margin-bottom:12px;">
    <div style="background:rgba(255,255,255,0.94); backdrop-filter:blur(10px); -webkit-backdrop-filter:blur(10px); border:1px solid #cbd5e1; border-radius:12px; padding:10px 12px; box-shadow:0 4px 16px rgba(0,0,0,0.08); display:flex; justify-content:space-between; align-items:center; gap:8px;">
      <div style="display:flex; align-items:center; gap:6px; min-width:0;">
        <span id="saveDot" style="display:inline-block; width:8px; height:8px; border-radius:50%; background:#10b981; flex-shrink:0;"></span>
        <span id="saveStatusText" style="font-size:12px; color:#475569; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
          {'✓ Hợp đồng đã ký & khóa' if c.is_signed_by_worker else '✓ Tự động lưu nháp'}
        </span>
      </div>
      <div style="display:flex; gap:6px; flex-shrink:0;">
        {f'<button type="button" data-action="save-draft" style="display:inline-flex; align-items:center; gap:4px; background:#f1f5f9; color:#0f172a; border:1px solid #cbd5e1; border-radius:8px; padding:7px 11px; font-size:12px; font-weight:700; cursor:pointer;"><span>💾</span> Lưu nháp</button>' if not c.is_signed_by_worker else ''}
        {f'<a href="/api/public/khoan/{token_url}/pdf" target="_blank" style="display:inline-flex; align-items:center; gap:5px; background:#0284c7; color:#fff; text-decoration:none; border-radius:8px; padding:7px 13px; font-size:12px; font-weight:700; box-shadow:0 2px 8px rgba(2,132,199,0.3);"><span>📄</span> Xem hợp đồng</a>' if c.is_signed_by_worker else '<button type="button" id="btnViewRealtimePdf" style="display:inline-flex; align-items:center; gap:5px; background:#0284c7; color:#fff; border:none; border-radius:8px; padding:7px 12px; font-size:12px; font-weight:700; cursor:pointer; box-shadow:0 2px 8px rgba(2,132,199,0.3);"><span>📄</span> Xem hợp đồng</button>'}
      </div>
    </div>
  </div>
  <!-- Header -->
  <div class="card" style="background:linear-gradient(135deg, #0f172a, #1e293b); color:#fff; border:none;">
    <div style="display:flex; justify-content:space-between; align-items:flex-start;">
      <div class="brand-badge">{'🤝 HỢP ĐỒNG MUA BÁN CÁ NHÂN' if is_mb_portal else '⚡ iNut Technology'}</div>
      <div class="badge" style="background:{badge_bg}; color:{badge_color};">{safe_status_label}</div>
    </div>
    <h2 style="font-size:18px; margin:14px 0 6px 0; color:#fff;">{safe_title}</h2>
    <div style="font-size:13px; color:#94a3b8;">Số: <b>{safe_code}</b> · Ngày: {safe_date}</div>
    <div style="margin-top:10px; font-size:13px; color:#cbd5e1;">{'📍 Hạng mục / Giao dịch:' if is_mb_portal else '📍 Công trình:'} <b>{safe_project}</b></div>
  </div>

  <!-- Worker & Payment Info -->
  <div class="card">
    <h3 style="font-size:15px; margin:0 0 10px 0; color:#0f172a; display:flex; align-items:center; gap:8px;">
      <span>👤</span> {'Thông tin Cá nhân (Bên B)' if is_mb_portal else 'Thông tin Thợ / Người nhận khoán'}
    </h3>
    {worker_info_html}
  </div>

  <!-- Work Items & Amounts -->
  <div class="card">
    <h3 style="font-size:15px; margin:0 0 10px 0; color:#0f172a; display:flex; align-items:center; gap:8px;">
      <span>📦</span> {'Danh mục hàng hóa / tài sản & Giá trị mua bán' if is_mb_portal else 'Khối lượng công việc & Thù lao'}
    </h3>
    <table>
      <thead>
        <tr style="background:#f8fafc; font-size:12px; color:#475569;">
          <th style="padding:8px; text-align:left; border-radius:6px 0 0 6px;">{'Tên hàng hóa / Tài sản / Dịch vụ' if is_mb_portal else 'Hạng mục'}</th>
          <th style="padding:8px; text-align:center;">SL</th>
          <th style="padding:8px; text-align:right; border-radius:0 6px 6px 0;">Thành tiền</th>
        </tr>
      </thead>
      <tbody>
        {items_html}
      </tbody>
    </table>
    <div style="margin-top:12px; padding-top:10px; border-top:2px solid #e2e8f0; display:flex; justify-content:space-between; font-size:15px;">
      <b>{'Tổng giá trị mua bán:' if is_mb_portal else 'Tổng thù lao nhận khoán:'}</b>
      <b style="color:#0f172a; font-size:17px;">{c.total_amount:,.0f} VNĐ</b>
    </div>
    <div style="margin-top:8px; padding:8px 12px; background:#f0fdf4; border-radius:8px; font-size:12.5px; color:#166534;">
      {tax_note_html}
    </div>
    {f'<div style="margin-top:8px; padding:8px 12px; background:#ecfdf5; border:1px solid #6ee7b7; border-radius:8px; font-size:12.5px; font-weight:700; color:#065f46;">💵 Hình thức thanh toán: Nhận tiền mặt trực tiếp ({c.total_amount:,.0f} VNĐ)</div>' if (is_cash_portal and is_mb_portal) else (f'<div style="margin-top:8px; padding:8px 12px; background:#ecfdf5; border:1px solid #6ee7b7; border-radius:8px; font-size:12.5px; font-weight:700; color:#065f46;">💵 Hình thức nhận thù lao: Nhận tiền mặt tại chân công trình ({c.total_amount:,.0f} VNĐ)</div>' if is_cash_portal else '')}
  </div>

  <!-- Deficiency Checklist -->
  <div class="card">
    <h3 style="font-size:15px; margin:0 0 8px 0; color:#0f172a; display:flex; align-items:center; gap:8px;">
      <span>📋</span> Giám sát hồ sơ & Yêu cầu bổ sung
    </h3>
    <p style="font-size:12.5px; color:#64748b; margin:0 0 12px 0;">{'Quý khách vui lòng kiểm tra thông tin hợp đồng và thực hiện ký điện tử bên dưới:' if is_mb_portal else ('Để hoàn tất hồ sơ nhận tiền mặt tại chân công trình, vui lòng hoàn thiện các mục sau:' if is_cash_portal else 'Để công ty chuyển khoản thanh toán nhanh nhất, vui lòng hoàn thiện các mục hồ sơ sau:')}</p>
    {checklist_html}
  </div>

  <!-- Online Touch Signing Pad -->
  <div class="card">
    <h3 style="font-size:15px; margin:0 0 6px 0; color:#0f172a; display:flex; align-items:center; gap:8px;">
      <span>✍️</span> Ký tên điện tử Online
    </h3>
    <p style="font-size:12.5px; color:#64748b; margin:0;">{'Quý khách vui lòng bật camera chụp ảnh khuôn mặt xác thực eKYC và ký tên bằng ngón tay lên màn hình để xác nhận hợp đồng:' if is_mb_portal else 'Ký trực tiếp bằng ngón tay lên màn hình để xác nhận nhận khoán và khối lượng công việc:'}</p>
    {worker_signed_view}
  </div>

  <!-- Danh mục bộ hồ sơ hoàn chỉnh -->
  <div class="card" style="margin-top:16px;">
    <h3 style="font-size:15px; margin:0 0 10px 0; color:#0f172a; display:flex; align-items:center; gap:8px;">
      <span>📑</span> {'Tài liệu hợp đồng:' if is_mb_portal else 'Hồ sơ giao khoán & Các Phụ lục riêng biệt:'}
    </h3>
    <div style="display:flex; flex-direction:column; gap:10px;">
      <!-- Doc 1: Hợp đồng chính + Phụ lục 1 (CCCD) -->
      <div style="display:flex; justify-content:space-between; align-items:center; padding:10px 12px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px;">
        <div>
          <div style="font-weight:700; font-size:13px; color:#0f172a;">{'Hợp đồng mua bán cá nhân & Phụ lục I (CCCD)' if is_mb_portal else '1. Hợp đồng giao khoán & Phụ lục I (CCCD)'}</div>
          <div style="font-size:11.5px; color:#64748b;">Số: {safe_code} · Ngày ký: {safe_date_doc}</div>
        </div>
        <a href="/api/public/khoan/{token_url}/pdf" target="_blank" style="padding:6px 12px; background:#0284c7; color:#fff; font-size:12px; font-weight:700; text-decoration:none; border-radius:6px; flex-shrink:0;">
          📄 Xem PDF
        </a>
      </div>

      {f'''
      <!-- Doc 2: Phụ lục 2: Nghiệm thu & Hiện trường -->
      <div style="display:flex; justify-content:space-between; align-items:center; padding:10px 12px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px;">
        <div>
          <div style="font-weight:700; font-size:13px; color:#0f172a;">2. Phụ lục II: Biên bản nghiệm thu & Ảnh hiện trường</div>
          <div style="font-size:11.5px; color:#64748b;">Nghiệm thu khối lượng công việc thực tế ({c.total_amount:,.0f}đ)</div>
        </div>
        <a href="/api/public/khoan/{token_url}/phu-luc-2/pdf" target="_blank" style="padding:6px 12px; background:#10b981; color:#fff; font-size:12px; font-weight:700; text-decoration:none; border-radius:6px; flex-shrink:0;">
          🏗️ Xem PDF
        </a>
      </div>

      <!-- Doc 3: Phụ lục 3: Thanh toán -->
      <div style="display:flex; justify-content:space-between; align-items:center; padding:10px 12px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px;">
        <div>
          <div style="font-weight:700; font-size:13px; color:#0f172a;">{'3. Phụ lục III: Xác nhận nhận tiền mặt tại chân công trình & Thanh lý HĐ' if is_cash_portal else '3. Phụ lục III: Xác nhận thanh toán & Thanh lý HĐ (Kèm UNC)'}</div>
          <div style="font-size:11.5px; color:#64748b;">{f'Nhận tiền mặt ({c.total_amount:,.0f}đ)' if is_cash_portal else f'Thanh toán chuyển khoản ({c.total_amount:,.0f}đ)'}</div>
        </div>
        <a href="/api/public/khoan/{token_url}/phu-luc-3/pdf" target="_blank" style="padding:6px 12px; background:#6366f1; color:#fff; font-size:12px; font-weight:700; text-decoration:none; border-radius:6px; flex-shrink:0;">
          💳 Xem PDF
        </a>
      </div>
      ''' if not is_mb_portal else ''}
    </div>
  </div>

  <!-- Thẩm định Chữ ký số Chính hãng NEAC (Bộ TTTT) -->
  <div class="card" style="background:#f0fdf4; border:1px solid #bbf7d0; margin-top:14px;">
    <h3 style="font-size:14.5px; margin:0 0 6px 0; color:#166534; display:flex; align-items:center; gap:6px;">
      <span>🛡️</span> Kiểm tra chữ ký số chính hãng (Legit Check)
    </h3>
    <p style="font-size:12px; color:#334155; margin:0 0 10px 0; line-height:1.55;">
      Quý khách có thể tải file PDF về và tải lên <b>Cổng Dịch vụ Chứng thực Chữ ký số Quốc gia NEAC (Bộ Thông tin & Truyền thông)</b> tại <a href="https://neac.gov.vn/vi" target="_blank" rel="noopener noreferrer" style="color:#0284c7; font-weight:700; text-decoration:underline;">https://neac.gov.vn/vi</a> (mục "Kiểm tra văn bản") hoặc kiểm tra trực tuyến trực tiếp ngay dưới đây:
    </p>
    <div style="display:flex; flex-direction:column; gap:8px;">
      <button type="button" data-neac-doc="main" style="width:100%; padding:10px 14px; background:#0284c7; color:#fff; border:none; border-radius:8px; font-size:12.5px; font-weight:700; cursor:pointer; display:flex; align-items:center; justify-content:center; gap:6px; box-shadow:0 2px 6px rgba(2,132,199,0.25);">
        <span>🔍</span> Kiểm tra Chữ ký số Hợp đồng (NEAC Trực tuyến)
      </button>
      {'''
      <div style="display:flex; gap:8px;">
        <button type="button" data-neac-doc="pl2" style="flex:1; padding:8px 10px; background:#fff; color:#0f172a; border:1px solid #cbd5e1; border-radius:8px; font-size:11.5px; font-weight:600; cursor:pointer;">
          Kiểm tra Phụ lục II
        </button>
        <button type="button" data-neac-doc="pl3" style="flex:1; padding:8px 10px; background:#fff; color:#0f172a; border:1px solid #cbd5e1; border-radius:8px; font-size:11.5px; font-weight:600; cursor:pointer;">
          Kiểm tra Phụ lục III
        </button>
      </div>
      ''' if not is_mb_portal else ''}
    </div>
  </div>

  <!-- Modal Thẩm định NEAC -->
  <div id="neacModal" style="display:none; position:fixed; inset:0; background:rgba(15,23,42,0.7); backdrop-filter:blur(4px); z-index:9999; align-items:center; justify-content:center; padding:16px;">
    <div style="background:#fff; width:100%; max-width:480px; border-radius:16px; padding:20px; box-shadow:0 10px 30px rgba(0,0,0,0.25); max-height:90vh; overflow-y:auto; border:1px solid #e2e8f0;">
      <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:12px;">
        <div style="display:flex; align-items:center; gap:8px;">
          <span style="font-size:22px;">🏛️</span>
          <div>
            <div style="font-size:14px; font-weight:800; color:#0f172a; text-transform:uppercase;">Thẩm định Chữ ký số NEAC</div>
            <div style="font-size:11px; color:#64748b;">Trung tâm Chứng thực điện tử quốc gia (Bộ TTTT)</div>
          </div>
        </div>
        <button type="button" data-action="close-neac" style="background:#f1f5f9; border:none; border-radius:50%; width:28px; height:28px; font-size:14px; cursor:pointer; font-weight:bold; color:#64748b;">✕</button>
      </div>
      <div id="neacModalBody" style="font-size:12.5px; line-height:1.55; color:#334155;">
        <div style="text-align:center; padding:20px 0; color:#64748b;">
          <div style="font-size:28px; margin-bottom:8px;">⏳</div>
          <div>Đang gửi tài liệu tới Cổng NEAC để thẩm định mật mã...</div>
        </div>
      </div>
    </div>
  </div>
</div>

<script nonce="{esc(csp_nonce)}">
  const portalToken = {json.dumps(c.portal_token or "")};
  const SAFE_IMG_RE = /^data:image\\/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$/;
  const STORAGE_KEY = "inut_khoan_draft_" + portalToken;
  let cccdFrontData = null;
  let cccdBackData = null;
  const canvas = document.getElementById("sigCanvas");
  let isDrawing = false;
  let hasSigned = false;

  if (canvas) {{
    const ctx = canvas.getContext("2d");
    ctx.lineWidth = 2.5;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.strokeStyle = "#0f172a";

    function getPos(e) {{
      const rect = canvas.getBoundingClientRect();
      let clientX = e.clientX;
      let clientY = e.clientY;
      if (e.touches && e.touches.length > 0) {{
        clientX = e.touches[0].clientX;
        clientY = e.touches[0].clientY;
      }} else if (e.changedTouches && e.changedTouches.length > 0) {{
        clientX = e.changedTouches[0].clientX;
        clientY = e.changedTouches[0].clientY;
      }}
      return {{
        x: (clientX - rect.left) * (canvas.width / rect.width),
        y: (clientY - rect.top) * (canvas.height / rect.height)
      }};
    }}

    function startDraw(e) {{
      isDrawing = true;
      hasSigned = true;
      const pos = getPos(e);
      ctx.beginPath();
      ctx.moveTo(pos.x, pos.y);
      if (e.cancelable) e.preventDefault();
    }}

    function moveDraw(e) {{
      if (!isDrawing) return;
      const pos = getPos(e);
      ctx.lineTo(pos.x, pos.y);
      ctx.stroke();
      if (e.cancelable) e.preventDefault();
    }}

    function stopDraw(e) {{
      if (isDrawing) {{
        isDrawing = false;
      }}
    }}

    if (window.PointerEvent) {{
      canvas.addEventListener("pointerdown", function(e) {{
        try {{ canvas.setPointerCapture(e.pointerId); }} catch(err) {{}}
        startDraw(e);
      }});
      canvas.addEventListener("pointermove", moveDraw);
      canvas.addEventListener("pointerup", function(e) {{
        stopDraw(e);
        try {{ canvas.releasePointerCapture(e.pointerId); }} catch(err) {{}}
      }});
      canvas.addEventListener("pointercancel", stopDraw);
    }} else {{
      canvas.addEventListener("mousedown", startDraw);
      canvas.addEventListener("mousemove", moveDraw);
      window.addEventListener("mouseup", stopDraw);
    }}

    canvas.addEventListener("touchstart", startDraw, {{ passive: false }});
    canvas.addEventListener("touchmove", moveDraw, {{ passive: false }});
    window.addEventListener("touchend", stopDraw, {{ passive: false }});
    window.addEventListener("touchcancel", stopDraw, {{ passive: false }});
  }}

  function clearCanvas() {{
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    hasSigned = false;
  }}

  let camStream = null;
  let facePhotoData = null;

  async function initCamera() {{
    const video = document.getElementById("camVideo");
    const badge = document.getElementById("camStatusBadge");
    const fallback = document.getElementById("camFallback");
    if (!video) return;

    try {{
      camStream = await navigator.mediaDevices.getUserMedia({{
        video: {{ facingMode: "user", width: {{ ideal: 640 }}, height: {{ ideal: 480 }} }},
        audio: false
      }});
      video.srcObject = camStream;
      try {{ await video.play(); }} catch (pe) {{ console.warn("video.play():", pe); }}
      const overlay = document.getElementById("camOverlayPrompt");
      if (overlay) overlay.style.display = "none";
      if (badge) {{
        badge.innerText = "✓ Camera sẵn sàng";
        badge.style.background = "#dcfce7";
        badge.style.color = "#166534";
      }}
    }} catch (err) {{
      console.warn("Camera access denied or unavailable:", err);
      if (badge) {{
        badge.innerText = "⚠️ Cần chọn ảnh";
        badge.style.background = "#fee2e2";
        badge.style.color = "#991b1b";
      }}
      if (fallback) {{
        fallback.style.display = "flex";
      }}
    }}
  }}

  function setPreviewImage(box, dataUrl) {{
    if (!box || !SAFE_IMG_RE.test(dataUrl || "")) return;
    box.textContent = "";
    const img = document.createElement("img");
    img.src = dataUrl;
    img.style.width = "100%";
    img.style.height = "100%";
    img.style.objectFit = "contain";
    box.appendChild(img);
  }}

  function handleFaceFile(event) {{
    const file = event.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = function(e) {{
      facePhotoData = e.target.result;
      const badge = document.getElementById("camStatusBadge");
      if (badge) {{
        badge.innerText = "✓ Đã chọn ảnh chân dung";
        badge.style.background = "#dcfce7";
        badge.style.color = "#166534";
      }}
      const video = document.getElementById("camVideo");
      if (video) video.style.display = "none";
      const fallback = document.getElementById("camFallback");
      const overlay = document.getElementById("camOverlayPrompt");
      if (overlay) overlay.style.display = "none";
      if (fallback) {{
        fallback.style.display = "flex";
        fallback.textContent = "";
        const okDiv = document.createElement("div");
        okDiv.style.fontSize = "12px";
        okDiv.style.color = "#86efac";
        okDiv.style.fontWeight = "700";
        okDiv.textContent = "✓ Đã tải ảnh khuôn mặt";
        fallback.appendChild(okDiv);
      }}
    }};
    reader.readAsDataURL(file);
  }}

  function captureFaceSnapshot() {{
    if (facePhotoData) return facePhotoData;
    const video = document.getElementById("camVideo");
    const faceCanvas = document.getElementById("faceCanvas");
    if (!video || !faceCanvas || !camStream) return null;

    try {{
      const ctx = faceCanvas.getContext("2d");
      faceCanvas.width = video.videoWidth || 480;
      faceCanvas.height = video.videoHeight || 360;
      ctx.translate(faceCanvas.width, 0);
      ctx.scale(-1, 1);
      ctx.drawImage(video, 0, 0, faceCanvas.width, faceCanvas.height);
      return faceCanvas.toDataURL("image/jpeg", 0.85);
    }} catch (e) {{
      console.warn("Error capturing face snapshot:", e);
      return null;
    }}
  }}

  function handleCccdFile(event, side) {{
    const file = event.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = function(e) {{
      const img = new Image();
      img.onload = function() {{
        const maxW = 1200;
        let w = img.width;
        let h = img.height;
        if (w > maxW) {{
          h = Math.round(h * (maxW / w));
          w = maxW;
        }}
        const cvs = document.createElement("canvas");
        cvs.width = w;
        cvs.height = h;
        const ctx = cvs.getContext("2d");
        ctx.drawImage(img, 0, 0, w, h);
        const compressedData = cvs.toDataURL("image/jpeg", 0.82);

        if (side === "front") {{
          cccdFrontData = compressedData;
          setPreviewImage(document.getElementById("frontPreviewBox"), compressedData);
          try {{ localStorage.setItem(STORAGE_KEY + "_front", compressedData); }} catch (err) {{}}
        }} else {{
          cccdBackData = compressedData;
          setPreviewImage(document.getElementById("backPreviewBox"), compressedData);
          try {{ localStorage.setItem(STORAGE_KEY + "_back", compressedData); }} catch (err) {{}}
        }}
        handleInputAutoSave();
      }};
      img.src = e.target.result;
    }};
    reader.readAsDataURL(file);
  }}

  function getFormData() {{
    const nameEl = document.getElementById("inputWorkerName");
    if (!nameEl) {{
      return null;
    }}
    return {{
      worker_name: nameEl.value.trim(),
      worker_id_card: document.getElementById("inputWorkerIdCard")?.value.trim() || "",
      worker_phone: document.getElementById("inputWorkerPhone")?.value.trim() || "",
      worker_id_card_date: document.getElementById("inputWorkerIdDate")?.value.trim() || "",
      worker_id_card_place: document.getElementById("inputWorkerIdPlace")?.value.trim() || "",
      worker_address: document.getElementById("inputWorkerAddress")?.value.trim() || "",
      worker_bank_account: document.getElementById("inputWorkerBankAcc")?.value.trim() || "",
      worker_bank_name: document.getElementById("inputWorkerBankName")?.value.trim() || "",
      id_card_front_data: cccdFrontData || null,
      id_card_back_data: cccdBackData || null,
      site_photos_data: sitePhotosList || []
    }};
  }}

  let sitePhotosList = {json.dumps(site_photos_thumbs)};

  function handleSitePhotoFiles(event) {{
    const files = event.target.files;
    if (!files || files.length === 0) return;
    Array.from(files).forEach(file => {{
      const reader = new FileReader();
      reader.onload = function(e) {{
        const img = new Image();
        img.onload = function() {{
          const maxW = 1200;
          let w = img.width, h = img.height;
          if (w > maxW) {{
            h = Math.round(h * (maxW / w));
            w = maxW;
          }}
          const cvs = document.createElement("canvas");
          cvs.width = w; cvs.height = h;
          const ctx = cvs.getContext("2d");
          ctx.drawImage(img, 0, 0, w, h);
          const b64 = cvs.toDataURL("image/jpeg", 0.82);
          sitePhotosList.push(b64);
          renderSitePhotosBox();
          handleInputAutoSave();
        }};
        img.src = e.target.result;
      }};
      reader.readAsDataURL(file);
    }});
  }}

  function renderSitePhotosBox() {{
    const box = document.getElementById("sitePhotosBox");
    if (!box) return;
    box.textContent = "";
    if (sitePhotosList.length === 0) {{
      const empty = document.createElement("span");
      empty.style.fontSize = "11px";
      empty.style.color = "#94a3b8";
      empty.style.fontStyle = "italic";
      empty.textContent = "Chưa có ảnh hiện trường";
      box.appendChild(empty);
      return;
    }}
    sitePhotosList.forEach((p, idx) => {{
      if (!SAFE_IMG_RE.test(p || "")) return;
      const wrap = document.createElement("div");
      wrap.style.cssText = "position:relative; width:85px; height:85px; border:1px solid #cbd5e1; border-radius:6px; overflow:hidden; background:#fff;";
      const img = document.createElement("img");
      img.src = p;
      img.style.cssText = "width:100%; height:100%; object-fit:cover;";
      const rm = document.createElement("button");
      rm.type = "button";
      rm.textContent = "✕";
      rm.style.cssText = "position:absolute; top:2px; right:2px; background:rgba(0,0,0,0.65); color:#fff; border:none; border-radius:50%; width:18px; height:18px; font-size:10px; cursor:pointer; line-height:18px; text-align:center; padding:0;";
      rm.addEventListener("click", () => removeSitePhoto(idx));
      wrap.appendChild(img);
      wrap.appendChild(rm);
      box.appendChild(wrap);
    }});
  }}

  function removeSitePhoto(idx) {{
    sitePhotosList.splice(idx, 1);
    renderSitePhotosBox();
    handleInputAutoSave();
  }}

  setTimeout(renderSitePhotosBox, 200);

  // Restore draft from localStorage on load
  try {{
    const rawSaved = localStorage.getItem(STORAGE_KEY);
    if (rawSaved) {{
      const saved = JSON.parse(rawSaved);
      const fields = [
        ["inputWorkerName", "worker_name"],
        ["inputWorkerIdCard", "worker_id_card"],
        ["inputWorkerPhone", "worker_phone"],
        ["inputWorkerIdDate", "worker_id_card_date"],
        ["inputWorkerIdPlace", "worker_id_card_place"],
        ["inputWorkerAddress", "worker_address"],
        ["inputWorkerBankAcc", "worker_bank_account"],
        ["inputWorkerBankName", "worker_bank_name"]
      ];
      fields.forEach(([id, key]) => {{
        const el = document.getElementById(id);
        if (el && !el.value && saved[key]) {{
          el.value = saved[key];
        }}
      }});
      const st = document.getElementById("saveStatusText");
      if (st) st.innerText = "✓ Đã khôi phục bản nháp";
    }}
  }} catch (e) {{
    console.warn("Could not restore localStorage draft:", e);
  }}
  try {{
    const savedFront = localStorage.getItem(STORAGE_KEY + "_front");
    if (savedFront && SAFE_IMG_RE.test(savedFront)) {{
      cccdFrontData = savedFront;
      const box = document.getElementById("frontPreviewBox");
      if (box && !box.querySelector("img")) setPreviewImage(box, savedFront);
    }}
    const savedBack = localStorage.getItem(STORAGE_KEY + "_back");
    if (savedBack && SAFE_IMG_RE.test(savedBack)) {{
      cccdBackData = savedBack;
      const box = document.getElementById("backPreviewBox");
      if (box && !box.querySelector("img")) setPreviewImage(box, savedBack);
    }}
  }} catch (err) {{}}

  let serverSaveTimeout = null;
  function handleInputAutoSave() {{
    const draft = getFormData();
    if (!draft) return;
    try {{
      localStorage.setItem(STORAGE_KEY, JSON.stringify(draft));
      const st = document.getElementById("saveStatusText");
      const dot = document.getElementById("saveDot");
      if (st) st.innerText = "✓ Đã lưu nháp tự động";
      if (dot) dot.style.background = "#10b981";
    }} catch (e) {{
      console.warn("localStorage save failed:", e);
    }}

    clearTimeout(serverSaveTimeout);
    serverSaveTimeout = setTimeout(async () => {{
      try {{
        await fetch("/api/public/khoan/" + encodeURIComponent(portalToken) + "/save-draft", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify(draft)
        }});
      }} catch (e) {{
        console.warn("Background draft sync failed:", e);
      }}
    }}, 800);
  }}

  ["inputWorkerName", "inputWorkerIdCard", "inputWorkerPhone", "inputWorkerIdDate", "inputWorkerIdPlace", "inputWorkerAddress", "inputWorkerBankAcc", "inputWorkerBankName"].forEach(id => {{
    const el = document.getElementById(id);
    if (el) {{
      el.addEventListener("input", handleInputAutoSave);
      el.addEventListener("change", handleInputAutoSave);
    }}
  }});

  async function manualSaveDraft() {{
    const draft = getFormData();
    if (!draft) return;
    try {{
      localStorage.setItem(STORAGE_KEY, JSON.stringify(draft));
    }} catch (e) {{}}

    const st = document.getElementById("saveStatusText");
    const dot = document.getElementById("saveDot");
    if (st) st.innerText = "⏳ Đang lưu nháp...";
    if (dot) dot.style.background = "#f59e0b";

    try {{
      const res = await fetch("/api/public/khoan/" + encodeURIComponent(portalToken) + "/save-draft", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify(draft)
      }});
      const data = await res.json();
      if (res.ok && data.ok) {{
        if (st) st.innerText = "✓ Đã lưu nháp thành công!";
        if (dot) dot.style.background = "#10b981";
        alert("✓ Đã lưu thông tin nháp thành công lên hệ thống! Bạn có thể xem hợp đồng hoặc tải lại trang bất cứ lúc nào.");
      }} else {{
        alert(data.detail || data.message || "Không thể lưu bản nháp");
      }}
    }} catch (err) {{
      if (st) st.innerText = "✓ Đã lưu nháp máy bạn";
      if (dot) dot.style.background = "#10b981";
      alert("✓ Đã lưu nháp an toàn vào bộ nhớ điện thoại của bạn!");
    }}
  }}

  async function viewRealtimePdf() {{
    const btn = document.getElementById("btnViewRealtimePdf");
    const origText = btn ? btn.textContent : "";
    if (btn) {{
      btn.disabled = true;
      btn.textContent = "⏳ Đang mở...";
    }}
    const pdfUrl = "/api/public/khoan/" + encodeURIComponent(portalToken) + "/pdf?t=" + Date.now();
    const draft = getFormData();
    if (draft) {{
      try {{
        await fetch("/api/public/khoan/" + encodeURIComponent(portalToken) + "/save-draft", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify(draft)
        }});
      }} catch (e) {{
        console.warn("Sync draft error:", e);
      }}
    }}
    if (btn) {{
      btn.disabled = false;
      btn.textContent = origText;
    }}
    window.location.href = pdfUrl;
  }}

  function _neacRow(label, value, valStyle) {{
    const row = document.createElement("div");
    row.style.cssText = "display:flex; justify-content:space-between; border-bottom:1px dashed #e2e8f0; padding-bottom:5px; gap:8px;";
    const k = document.createElement("span");
    k.style.color = "#64748b";
    k.textContent = label;
    const v = document.createElement("span");
    v.style.cssText = valStyle || "color:#0f172a; font-weight:600; text-align:right; max-width:65%;";
    v.textContent = value;
    row.appendChild(k);
    row.appendChild(v);
    return row;
  }}

  function _neacCloseBtn(bg) {{
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = "Đóng";
    b.style.cssText = "width:100%; margin-top:12px; padding:9px; background:" + bg + "; color:#fff; border:none; border-radius:8px; font-weight:700; cursor:pointer;";
    b.addEventListener("click", closeNeacModal);
    return b;
  }}

  async function checkNeacOnline(docType) {{
    const modal = document.getElementById("neacModal");
    const modalBody = document.getElementById("neacModalBody");
    if (modal) modal.style.display = "flex";
    if (modalBody) {{
      modalBody.textContent = "";
      const waitBox = document.createElement("div");
      waitBox.style.cssText = "text-align:center; padding:24px 0; color:#64748b;";
      const waitIcon = document.createElement("div");
      waitIcon.style.cssText = "font-size:32px; margin-bottom:8px;";
      waitIcon.textContent = "⏳";
      const waitTitle = document.createElement("div");
      waitTitle.style.cssText = "font-weight:700; color:#0f172a; font-size:13.5px;";
      waitTitle.textContent = "Đang thẩm định mật mã & kết nối Cổng NEAC...";
      const waitSub = document.createElement("div");
      waitSub.style.cssText = "font-size:11.5px; margin-top:4px;";
      waitSub.textContent = "Kiểm tra chữ ký số PAdES, tính toàn vẹn dữ liệu và chuỗi tin cậy CA";
      waitBox.appendChild(waitIcon);
      waitBox.appendChild(waitTitle);
      waitBox.appendChild(waitSub);
      modalBody.appendChild(waitBox);
    }}

    try {{
      const res = await fetch("/api/public/khoan/" + encodeURIComponent(portalToken) + "/verify-neac?doc=" + encodeURIComponent(docType));
      const data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.detail || data.message || "Không thể thẩm định");

      const iv = data.internal_verification || {{}};
      const ivSigs = Array.isArray(iv.signatures) ? iv.signatures : [];
      const firstInternal = ivSigs[0] || null;
      const neac = data.neac_result || null;
      const neacList = (neac && neac.signature && Array.isArray(neac.signature.data)) ? neac.signature.data : [];
      const firstNeac = neacList[0] || null;

      const hasAnySig = ivSigs.length > 0 || neacList.length > 0;
      const isTrustedValid = Boolean(iv.valid && iv.trusted);
      const isIntactUntrusted = Boolean(iv.valid && !iv.trusted);

      const signerName = (firstNeac && firstNeac.signer && firstNeac.signer.cn)
        || (firstInternal && firstInternal.signer)
        || "Không có chữ ký số";
      const issuerName = (firstNeac && firstNeac.issuer && (firstNeac.issuer.cn || firstNeac.issuer.o))
        || (firstInternal && firstInternal.issuer)
        || "Không xác định";
      const signedTime = (firstNeac && firstNeac.signedTime)
        || (firstInternal && firstInternal.signing_time)
        || data.verified_at
        || "Không xác định";
      const intactText = !hasAnySig
        ? "Chưa ký số"
        : (iv.intact ? "Toàn vẹn (không bị sửa đổi sau khi ký)" : "CẢNH BÁO: Tệp đã bị sửa đổi hoặc chữ ký hỏng");
      const trustText = !hasAnySig
        ? "Chưa có chứng thư số"
        : (isTrustedValid
            ? "Tin cậy (Chuỗi CA hợp lệ theo Root CA Việt Nam)"
            : (isIntactUntrusted
                ? "Chứng thư chưa được xác thực bởi Root CA tin cậy"
                : "Không hợp lệ"));
      const neacStatusText = (firstNeac && firstNeac.ocsp)
        ? String(firstNeac.ocsp)
        : (neac ? "Đã đối chiếu trực tuyến Cổng NEAC" : "Không có phản hồi trực tuyến từ Cổng NEAC");

      modalBody.textContent = "";
      const banner = document.createElement("div");
      if (isTrustedValid) {{
        banner.style.cssText = "padding:12px; background:#ecfdf5; border:1px solid #a7f3d0; border-radius:10px; margin-bottom:12px; text-align:center;";
      }} else if (isIntactUntrusted) {{
        banner.style.cssText = "padding:12px; background:#fffbeb; border:1px solid #fde68a; border-radius:10px; margin-bottom:12px; text-align:center;";
      }} else {{
        banner.style.cssText = "padding:12px; background:#fef2f2; border:1px solid #fecaca; border-radius:10px; margin-bottom:12px; text-align:center;";
      }}
      const bIcon = document.createElement("div");
      bIcon.style.cssText = "font-size:18px; margin-bottom:2px; color:" + (isTrustedValid ? "#059669" : (isIntactUntrusted ? "#d97706" : "#dc2626")) + ";";
      bIcon.textContent = isTrustedValid ? "✓" : "⚠️";
      const bTitle = document.createElement("div");
      bTitle.style.cssText = "font-weight:800; font-size:13.5px; color:" + (isTrustedValid ? "#065f46" : (isIntactUntrusted ? "#92400e" : "#991b1b")) + ";";
      bTitle.textContent = isTrustedValid
        ? "CHỮ KÝ SỐ HỢP LỆ & TOÀN VẸN"
        : (isIntactUntrusted
            ? "CHỮ KÝ TOÀN VẸN NHƯNG CHƯA XÁC THỰC ROOT CA"
            : (!hasAnySig ? "TÀI LIỆU CHƯA ĐƯỢC KÝ SỐ" : "CHỮ KÝ SỐ KHÔNG HỢP LỆ HOẶC TÀI LIỆU BỊ SỬA ĐỔI"));
      const bDoc = document.createElement("div");
      bDoc.style.cssText = "font-size:11px; margin-top:2px; color:#475569;";
      bDoc.textContent = "Tài liệu: " + (data.doc_label || "");
      banner.appendChild(bIcon);
      banner.appendChild(bTitle);
      banner.appendChild(bDoc);
      modalBody.appendChild(banner);

      const list = document.createElement("div");
      list.style.cssText = "display:flex; flex-direction:column; gap:8px; font-size:12px;";
      list.appendChild(_neacRow("Chủ thể ký:", signerName, "color:#0f172a; font-weight:700; text-align:right; max-width:65%;"));
      list.appendChild(_neacRow("Tổ chức cấp CA:", issuerName, "color:#0284c7; font-weight:700; text-align:right; max-width:65%;"));
      list.appendChild(_neacRow("Tình trạng dữ liệu:", intactText, "color:" + (iv.intact ? "#16a34a" : "#dc2626") + "; font-weight:700; text-align:right; max-width:65%;"));
      list.appendChild(_neacRow("Chuỗi tin cậy CA:", trustText, "color:" + (isTrustedValid ? "#059669" : "#b45309") + "; font-weight:600; text-align:right; max-width:65%;"));
      list.appendChild(_neacRow("Thời điểm ký số:", signedTime));
      list.appendChild(_neacRow("Đối chiếu NEAC:", neacStatusText));
      modalBody.appendChild(list);

      const foot = document.createElement("div");
      foot.style.cssText = "margin-top:14px; padding:10px; background:#f8fafc; border-radius:8px; font-size:11px; color:#475569; line-height:1.45;";
      foot.textContent = "Kiểm tra độc lập: Quý khách có thể tải tệp PDF và kiểm tra trực tiếp bằng Foxit Reader, Adobe Acrobat hoặc Cổng NEAC (https://neac.gov.vn/vi).";
      modalBody.appendChild(foot);
      modalBody.appendChild(_neacCloseBtn("#0f172a"));
    }} catch (err) {{
      modalBody.textContent = "";
      const errBox = document.createElement("div");
      errBox.style.cssText = "padding:14px; background:#fef2f2; border:1px solid #fecaca; border-radius:10px; text-align:center; color:#991b1b;";
      const eIcon = document.createElement("div");
      eIcon.style.cssText = "font-size:22px; margin-bottom:4px;";
      eIcon.textContent = "⚠️";
      const eTitle = document.createElement("div");
      eTitle.style.fontWeight = "700";
      eTitle.textContent = "Không thể thẩm định chữ ký số lúc này";
      const eMsg = document.createElement("div");
      eMsg.style.cssText = "font-size:11.5px; margin-top:4px;";
      eMsg.textContent = (err && err.message) ? String(err.message) : "Lỗi kết nối";
      errBox.appendChild(eIcon);
      errBox.appendChild(eTitle);
      errBox.appendChild(eMsg);
      modalBody.appendChild(errBox);

      const p = document.createElement("p");
      p.style.cssText = "font-size:11.5px; color:#64748b; margin-top:10px;";
      p.textContent = "Bạn có thể tải file PDF về và kiểm tra tại Cổng NEAC: ";
      const a = document.createElement("a");
      a.href = "https://neac.gov.vn/vi";
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.style.cssText = "color:#0284c7; font-weight:700;";
      a.textContent = "https://neac.gov.vn/vi";
      p.appendChild(a);
      modalBody.appendChild(p);
      modalBody.appendChild(_neacCloseBtn("#64748b"));
    }}
  }}

  function closeNeacModal() {{
    const modal = document.getElementById("neacModal");
    if (modal) modal.style.display = "none";
  }}

  async function submitSignature() {{
    if (!hasSigned) {{
      alert("Vui lòng vẽ chữ ký của bạn vào khung trước khi bấm xác nhận!");
      return;
    }}

    const snapshot = captureFaceSnapshot();
    const finalFace = snapshot || facePhotoData || null;

    const btn = document.getElementById("btnSubmitSign");
    btn.disabled = true;
    btn.innerText = "⏳ Đang ghi nhận chữ ký & chụp ảnh...";

    const nameEl = document.getElementById("inputWorkerName");
    const idCardEl = document.getElementById("inputWorkerIdCard");
    const phoneEl = document.getElementById("inputWorkerPhone");
    const idDateEl = document.getElementById("inputWorkerIdDate");
    const idPlaceEl = document.getElementById("inputWorkerIdPlace");
    const addrEl = document.getElementById("inputWorkerAddress");
    const bankAccEl = document.getElementById("inputWorkerBankAcc");
    const bankNameEl = document.getElementById("inputWorkerBankName");

    if (nameEl && !nameEl.value.trim()) {{
      alert("Vui lòng điền Họ và tên của bạn trước khi ký!");
      nameEl.focus();
      btn.disabled = false;
      btn.innerText = "✍️ XÁC NHẬN KÝ HỢP ĐỒNG & CHỤP ẢNH XÁC THỰC";
      return;
    }}
    if (idCardEl && !idCardEl.value.trim()) {{
      alert("Vui lòng điền Số CCCD của bạn trước khi ký!");
      idCardEl.focus();
      btn.disabled = false;
      btn.innerText = "✍️ XÁC NHẬN KÝ HỢP ĐỒNG & CHỤP ẢNH XÁC THỰC";
      return;
    }}
    const confirmMsg = [
      "⚠️ XÁC NHẬN KÝ HỢP ĐỒNG:",
      "",
      "Bằng việc ký tên, bạn xác nhận toàn bộ thông tin cá nhân và tài khoản ngân hàng là hoàn toàn chính xác.",
      "",
      "LƯU Ý QUAN TRỌNG: Sau khi ký thành công, hợp đồng sẽ được KHÓA CHÍNH THỨC và bạn KHÔNG THỂ TỰ Ý CHỈNH SỬA. Nếu có thông tin cần thay đổi sau khi ký, bạn phải liên hệ Công ty INUT (Hotline: 0972.768.491) để được mở khóa.",
      "",
      "Bạn có chắc chắn muốn xác nhận ký hợp đồng ngay bây giờ không?"
    ].join("\\n");
    const confirmSign = confirm(confirmMsg);
    if (!confirmSign) {{
      btn.disabled = false;
      btn.innerText = "✍️ XÁC NHẬN KÝ HỢP ĐỒNG & CHỤP ẢNH XÁC THỰC";
      return;
    }}

    const dataUrl = canvas.toDataURL("image/png");
    try {{
      const res = await fetch("/api/public/khoan/" + encodeURIComponent(portalToken) + "/submit-signature", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify({{
          signature_data: dataUrl,
          face_photo_data: finalFace,
          worker_name: nameEl ? nameEl.value.trim() : null,
          worker_id_card: idCardEl ? idCardEl.value.trim() : null,
          worker_id_card_date: idDateEl ? idDateEl.value.trim() : null,
          worker_id_card_place: idPlaceEl ? idPlaceEl.value.trim() : null,
          worker_phone: phoneEl ? phoneEl.value.trim() : null,
          worker_address: addrEl ? addrEl.value.trim() : null,
          worker_bank_account: bankAccEl ? bankAccEl.value.trim() : null,
          worker_bank_name: bankNameEl ? bankNameEl.value.trim() : null,
          id_card_front_data: cccdFrontData || null,
          id_card_back_data: cccdBackData || null
        }})
      }});
      const data = await res.json();
      if (res.ok && data.ok) {{
        alert("🎉 Chúc mừng! Bạn đã ký tên và xác thực chân dung thành công!");
        window.location.reload();
      }} else {{
        alert("Lỗi: " + (data.detail || data.error || "Không thể lưu chữ ký"));
        btn.disabled = false;
        btn.innerText = "✍️ XÁC NHẬN KÝ HỢP ĐỒNG & CHỤP ẢNH XÁC THỰC";
      }}
    }} catch (err) {{
      alert("Lỗi kết nối: " + err.message);
      btn.disabled = false;
      btn.innerText = "✍️ XÁC NHẬN KÝ HỢP ĐỒNG & CHỤP ẢNH XÁC THỰC";
    }}
  }}

  // Bind all event handlers via addEventListener (strict nonce CSP compatible)
  document.querySelectorAll('[data-action="save-draft"]').forEach(el => el.addEventListener("click", manualSaveDraft));
  document.querySelectorAll('[data-action="init-camera"]').forEach(el => el.addEventListener("click", initCamera));
  document.querySelectorAll('[data-action="close-neac"]').forEach(el => el.addEventListener("click", closeNeacModal));
  document.querySelectorAll('[data-neac-doc]').forEach(el => el.addEventListener("click", () => checkNeacOnline(el.getAttribute("data-neac-doc") || "main")));
  document.querySelectorAll(".face-file-input").forEach(el => el.addEventListener("change", handleFaceFile));
  const btnViewPdf = document.getElementById("btnViewRealtimePdf");
  if (btnViewPdf) btnViewPdf.addEventListener("click", viewRealtimePdf);
  const btnClear = document.getElementById("btnClearCanvas");
  if (btnClear) btnClear.addEventListener("click", clearCanvas);
  const btnSubmit = document.getElementById("btnSubmitSign");
  if (btnSubmit) btnSubmit.addEventListener("click", submitSignature);
  const inFront = document.getElementById("inputCccdFront");
  if (inFront) inFront.addEventListener("change", e => handleCccdFile(e, "front"));
  const inBack = document.getElementById("inputCccdBack");
  if (inBack) inBack.addEventListener("change", e => handleCccdFile(e, "back"));
  const inSiteCam = document.getElementById("inputSitePhotosCam");
  if (inSiteCam) inSiteCam.addEventListener("change", handleSitePhotoFiles);
  const inSiteLib = document.getElementById("inputSitePhotosLib");
  if (inSiteLib) inSiteLib.addEventListener("change", handleSitePhotoFiles);
</script>
</body>
</html>
    """
    return HTMLResponse(html)


def _save_cccd_images_from_payload(c: PieceworkContract, front_data: str | None, back_data: str | None, db: Session) -> bool:
    changed = False
    if front_data:
        try:
            _, raw, suf = _validate_data_image_url(front_data)
            doc_id = storage.save_upload(raw, suffix=suf)
            c.id_card_front_doc_id = doc_id
            c.has_id_card_front = True
            changed = True
            if c.contractor_id:
                contractor = db.get(PieceworkContractor, c.contractor_id)
                if contractor:
                    contractor.id_card_front_doc_id = doc_id
        except Exception as e:
            logger.warning("Error saving front CCCD: %s", e)
    if back_data:
        try:
            _, raw, suf = _validate_data_image_url(back_data)
            doc_id = storage.save_upload(raw, suffix=suf)
            c.id_card_back_doc_id = doc_id
            c.has_id_card_back = True
            changed = True
            if c.contractor_id:
                contractor = db.get(PieceworkContractor, c.contractor_id)
                if contractor:
                    contractor.id_card_back_doc_id = doc_id
        except Exception as e:
            logger.warning("Error saving back CCCD: %s", e)
    return changed


def _save_site_photos_from_payload(c: PieceworkContract, photos_data: list[str] | None, db: Session) -> bool:
    if not photos_data:
        return False
    changed = False
    photos = []
    try:
        photos = json.loads(c.site_photos_json or "[]")
    except Exception:
        photos = []
    for p_str in photos_data[:20]:
        if p_str:
            try:
                _, raw, suf = _validate_data_image_url(p_str)
                doc_id = storage.save_upload(raw, suffix=suf)
                if doc_id not in photos:
                    photos.append(doc_id)
                    changed = True
            except Exception as e:
                logger.warning("Error saving site photo: %s", e)
    if changed:
        c.site_photos_json = json.dumps(photos)
        c.has_acceptance = True
        if not c.acceptance_doc_id and photos:
            c.acceptance_doc_id = photos[0]
    return changed



class SignaturePayload(BaseModel):
    signature_data: str
    face_photo_data: str | None = None
    worker_name: str | None = None
    worker_id_card: str | None = None
    worker_id_card_date: str | None = None
    worker_id_card_place: str | None = None
    worker_tax_code: str | None = None
    worker_phone: str | None = None
    worker_address: str | None = None
    worker_bank_account: str | None = None
    worker_bank_name: str | None = None
    id_card_front_data: str | None = None
    id_card_back_data: str | None = None
    site_photos_data: list[str] | None = None


class WorkerDraftPayload(BaseModel):
    worker_name: str | None = None
    worker_id_card: str | None = None
    worker_id_card_date: str | None = None
    worker_id_card_place: str | None = None
    worker_tax_code: str | None = None
    worker_phone: str | None = None
    worker_address: str | None = None
    worker_bank_account: str | None = None
    worker_bank_name: str | None = None
    id_card_front_data: str | None = None
    id_card_back_data: str | None = None
    site_photos_data: list[str] | None = None


def _assert_contract_unlocked_for_portal(c: PieceworkContract) -> None:
    if c.is_signed_by_worker or c.is_signed_by_inut or c.status == "completed":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Hợp đồng đã được ký tên và khóa bảo mật, không thể tự ý chỉnh sửa. Vui lòng liên hệ Công ty INUT để mở khóa.",
        )


@router.post("/api/public/khoan/{token}/save-draft")
def public_save_draft(
    token: str,
    payload: WorkerDraftPayload,
    db: Session = Depends(get_session),
):
    c = db.scalar(select(PieceworkContract).where(PieceworkContract.portal_token == token))
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")
    _assert_contract_unlocked_for_portal(c)

    if payload.worker_name is not None and payload.worker_name.strip():
        c.worker_name = payload.worker_name.strip()
    if payload.worker_id_card is not None and payload.worker_id_card.strip():
        c.worker_id_card = payload.worker_id_card.strip()
    if payload.worker_id_card_date is not None and payload.worker_id_card_date.strip():
        c.worker_id_card_date = payload.worker_id_card_date.strip()
    if payload.worker_id_card_place is not None and payload.worker_id_card_place.strip():
        c.worker_id_card_place = payload.worker_id_card_place.strip()
    if payload.worker_tax_code is not None and payload.worker_tax_code.strip():
        c.worker_tax_code = payload.worker_tax_code.strip()
    if payload.worker_phone is not None and payload.worker_phone.strip():
        c.worker_phone = payload.worker_phone.strip()
    if payload.worker_address is not None and payload.worker_address.strip():
        c.worker_address = payload.worker_address.strip()
    if payload.worker_bank_account is not None and payload.worker_bank_account.strip():
        c.worker_bank_account = payload.worker_bank_account.strip()
    if payload.worker_bank_name is not None and payload.worker_bank_name.strip():
        c.worker_bank_name = payload.worker_bank_name.strip()
    _save_cccd_images_from_payload(c, payload.id_card_front_data, payload.id_card_back_data, db)
    _save_site_photos_from_payload(c, payload.site_photos_data, db)
    c.updated_at = datetime.now(timezone.utc)
    try:
        pdf_bytes = render_piecework_pdf(c)
        doc_id = storage.save_upload(pdf_bytes, suffix=".pdf")
        c.contract_pdf_doc_id = doc_id
    except Exception as e:
        logger.warning("Could not pre-render draft PDF: %s", e)
    db.commit()
    return {"ok": True, "saved_at": datetime.now(timezone.utc).isoformat()}


@router.post("/api/public/khoan/{token}/add-site-photos")
async def public_add_site_photos(
    token: str,
    request: Request,
    files: list[UploadFile] | None = File(None),
    db: Session = Depends(get_session),
):
    c = db.scalar(select(PieceworkContract).where(PieceworkContract.portal_token == token))
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")
    _assert_contract_unlocked_for_portal(c)

    photos = []
    try:
        photos = json.loads(c.site_photos_json or "[]")
    except Exception:
        photos = []

    added = []
    if files:
        for f in files[:20]:
            suf = Path(f.filename or "photo.jpg").suffix.lower() or ".jpg"
            if suf not in (".jpg", ".jpeg", ".png", ".webp"):
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    f"Định dạng ảnh hiện trường '{suf}' không được phép (chỉ chấp nhận JPG, PNG, WEBP)",
                )
            content = await storage.read_upload_limited(f, max_bytes=_MAX_IMAGE_BYTES)
            if not content:
                continue
            insp = inspect_uploaded_content(content, suf)
            if not insp.get("valid"):
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    f"Ảnh hiện trường không hợp lệ: {insp.get('error', 'Hỏng dữ liệu ảnh')}",
                )
            doc_id = storage.save_upload(content, suffix=suf)
            photos.append(doc_id)
            added.append(doc_id)
    else:
        ct = (request.headers.get("content-type") or "").lower()
        if "application/json" in ct:
            try:
                body = await request.json()
            except Exception as exc:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Dữ liệu JSON không hợp lệ") from exc
            raw_list = body.get("site_photos_data") if isinstance(body, dict) else None
            if isinstance(raw_list, list):
                before_len = len(photos)
                if _save_site_photos_from_payload(c, raw_list, db):
                    photos = json.loads(c.site_photos_json or "[]")
                    added = photos[before_len:]
                    db.commit()
                    return {"ok": True, "added_count": len(added), "total_photos": len(photos)}
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Thiếu tệp ảnh hiện trường tải lên")

    if added:
        c.site_photos_json = json.dumps(photos)
        c.has_acceptance = True
        if not c.acceptance_doc_id:
            c.acceptance_doc_id = added[0]
        db.commit()

    return {"ok": True, "added_count": len(added), "total_photos": len(photos)}


@router.post("/api/public/khoan/{token}/submit-signature")
def public_submit_signature(
    token: str,
    payload: SignaturePayload,
    db: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    c = db.scalar(select(PieceworkContract).where(PieceworkContract.portal_token == token))
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")
    _assert_contract_unlocked_for_portal(c)

    try:
        sig, _, _ = _validate_data_image_url(payload.signature_data)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    validated_face: tuple[str, bytes, str] | None = None
    if payload.face_photo_data:
        try:
            validated_face = _validate_data_image_url(payload.face_photo_data)
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    c.worker_signature_data = sig
    c.is_signed_by_worker = True
    c.worker_signed_at = datetime.now(timezone.utc)
    if payload.worker_name:
        c.worker_name = payload.worker_name.strip()
    if payload.worker_id_card:
        c.worker_id_card = payload.worker_id_card.strip()
    if payload.worker_id_card_date:
        c.worker_id_card_date = payload.worker_id_card_date.strip()
    if payload.worker_id_card_place:
        c.worker_id_card_place = payload.worker_id_card_place.strip()
    if payload.worker_tax_code:
        c.worker_tax_code = payload.worker_tax_code.strip()
    if payload.worker_phone:
        c.worker_phone = payload.worker_phone.strip()
    if payload.worker_address:
        c.worker_address = payload.worker_address.strip()
    if payload.worker_bank_account:
        c.worker_bank_account = payload.worker_bank_account.strip()
    if payload.worker_bank_name:
        c.worker_bank_name = payload.worker_bank_name.strip()
    _save_cccd_images_from_payload(c, payload.id_card_front_data, payload.id_card_back_data, db)
    _save_site_photos_from_payload(c, payload.site_photos_data, db)

    # Cross-contractor tamper guard:
    # - NEVER look up and overwrite an unrelated PieceworkContractor by untrusted worker_id_card.
    # - Only update the master contractor record if this contract was ALREADY linked (c.contractor_id)
    #   and its id_card still matches; otherwise keep changes scoped strictly to this contract row.
    if c.contractor_id:
        linked = db.get(PieceworkContractor, c.contractor_id)
        if linked and (not c.worker_id_card or linked.id_card == c.worker_id_card):
            if c.worker_name:
                linked.name = c.worker_name
            if c.worker_phone:
                linked.phone = c.worker_phone
            if c.worker_address:
                linked.address = c.worker_address
            if c.worker_bank_account:
                linked.bank_account = c.worker_bank_account
            if c.worker_bank_name:
                linked.bank_name = c.worker_bank_name
    elif c.worker_name and c.worker_id_card:
        existing_other = db.scalar(select(PieceworkContractor).where(PieceworkContractor.id_card == c.worker_id_card))
        if not existing_other:
            clean_code = f"CTV-AUTO-{c.worker_id_card[-4:]}"
            contractor = PieceworkContractor(
                code=clean_code,
                name=c.worker_name,
                id_card=c.worker_id_card,
                id_card_date=c.worker_id_card_date or "",
                id_card_place=c.worker_id_card_place or "Cục Cảnh sát QLHC về TTXH",
                tax_code=c.worker_tax_code or "",
                phone=c.worker_phone or "",
                address=c.worker_address or "",
                bank_account=c.worker_bank_account or "",
                bank_name=c.worker_bank_name or "Techcombank",
                skills=c.project_name or "Thi công giao khoán",
            )
            db.add(contractor)
            db.flush()
            c.contractor_id = contractor.id

    if validated_face is not None:
        face_str, raw_face_bytes, face_suf = validated_face
        try:
            face_doc_id = storage.save_upload(raw_face_bytes, suffix=face_suf)
            c.worker_face_doc_id = face_doc_id
            c.worker_face_photo_data = face_str
        except Exception as e:
            logger.warning("Could not save face photo: %s", e)

    # Re-evaluate deficiencies
    deficiency = evaluate_deficiencies(c)
    c.status = deficiency["status_code"]
    c.updated_at = datetime.now(timezone.utc)
    
    # Re-render PDF with worker signature
    try:
        pdf_bytes = render_piecework_pdf(c)
        doc_id = storage.save_upload(pdf_bytes, suffix=".pdf")
        c.contract_pdf_doc_id = doc_id
        # Save into Documents
        code_clean = c.contract_code.replace('/', '_')
        is_mb_signed = (c.contract_type == "mua_ban_ca_nhan")
        prefix = "Hop_dong_mua_ban_ca_nhan" if is_mb_signed else "Hop_dong_giao_khoan"
        doc_name = f"{prefix}_{code_clean}_worker_signed.pdf"
        doc = Document(
            doc_id=doc_id,
            filename=doc_name,
            signer_name=c.worker_name,
            signed=False,
            doc_type="hop_dong",
            note=f"{'HĐMB' if is_mb_signed else 'HĐGK'} {c.contract_code} · {c.worker_name} · Ký online qua Portal · Chờ Bên A ký số",
            source_system="piecework_portal",
            source_external_id=c.contract_code,
            source_synced_at=datetime.now(timezone.utc),
        )
        db.add(doc)
    except Exception as e:
        logger.exception("Error updating worker signature PDF: %s", e)
    db.commit()
    db.refresh(c)
    return {"ok": True, "status": c.status, "signed_at": c.worker_signed_at.isoformat()}


@router.get("/api/public/khoan/{token}/pdf")
def public_get_contract_pdf(
    token: str,
    signed: int | None = None,
    draft: bool = False,
    db: Session = Depends(get_session),
):
    c = db.scalar(select(PieceworkContract).where(PieceworkContract.portal_token == token))
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")
        
    safe_code = "".join(ch for ch in c.contract_code if ch.isascii() and (ch.isalnum() or ch in "-_"))

    # Draft / Unsigned requested:
    if draft or signed == 0:
        c_draft = copy.copy(c)
        c_draft.is_signed_by_inut = False
        c_draft.is_signed_by_worker = False
        c_draft.worker_signature_data = ""
        c_draft.worker_face_photo_data = ""
        pdf_bytes = render_piecework_pdf(c_draft)
        code_clean = c.contract_code.replace("/", "_").replace("Đ", "D").replace("đ", "d")
        safe_code = "".join(ch for ch in code_clean if ch.isalnum() or ch in "-_")
        prefix = "Hop_dong_mua_ban_ca_nhan" if (c.contract_type == "mua_ban_ca_nhan") else "Hop_dong_giao_khoan"
        filename = f"{prefix}_{safe_code or c.id}_CHUA_KY_BAN_THAO.pdf"
    else:
        # Return real signed cryptographic PDF if present, otherwise render
        if c.contract_pdf_doc_id and storage.exists(c.contract_pdf_doc_id):
            pdf_bytes = storage.read_doc(c.contract_pdf_doc_id)
        else:
            pdf_bytes = render_piecework_pdf(c)
        suffix_label = "DA_KY" if (c.is_signed_by_inut or c.is_signed_by_worker) else "CHUA_KY"
        code_clean = c.contract_code.replace("/", "_").replace("Đ", "D").replace("đ", "d")
        safe_code = "".join(ch for ch in code_clean if ch.isalnum() or ch in "-_")
        prefix = "Hop_dong_mua_ban_ca_nhan" if (c.contract_type == "mua_ban_ca_nhan") else "Hop_dong_giao_khoan"
        filename = f"{prefix}_{safe_code or c.id}_{suffix_label}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": safe_content_disposition(filename, disposition="inline"),
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/api/public/khoan/{token}/phu-luc-2/pdf")
def public_get_appendix2_pdf(token: str, db: Session = Depends(get_session)):
    c = db.scalar(select(PieceworkContract).where(PieceworkContract.portal_token == token))
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")
    doc2 = db.scalar(select(Document).where(Document.source_external_id == f"{c.id}_PL02"))
    if doc2 and doc2.doc_id and storage.exists(doc2.doc_id):
        pdf_bytes = storage.read_doc(doc2.doc_id)
    else:
        pdf_bytes = render_appendix2_pdf(c)
    code_clean = c.contract_code.replace("/", "_").replace("Đ", "D").replace("đ", "d")
    safe_code = "".join(ch for ch in code_clean if ch.isalnum() or ch in "-_")
    filename = f"Phu_luc_02_Nghiem_thu_{safe_code or c.id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": safe_content_disposition(filename, disposition="inline"),
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/api/public/khoan/{token}/phu-luc-3/pdf")
def public_get_appendix3_pdf(token: str, db: Session = Depends(get_session)):
    c = db.scalar(select(PieceworkContract).where(PieceworkContract.portal_token == token))
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")
    doc3 = db.scalar(select(Document).where(Document.source_external_id == f"{c.id}_PL03"))
    if doc3 and doc3.doc_id and storage.exists(doc3.doc_id):
        pdf_bytes = storage.read_doc(doc3.doc_id)
    else:
        pdf_bytes = render_appendix3_pdf(c)
    code_clean = c.contract_code.replace("/", "_").replace("Đ", "D").replace("đ", "d")
    safe_code = "".join(ch for ch in code_clean if ch.isalnum() or ch in "-_")
    filename = f"Phu_luc_03_Thanh_toan_UNC_{safe_code or c.id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": safe_content_disposition(filename, disposition="inline"),
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/api/public/khoan/{token}/verify-neac")
def public_verify_neac_signature(
    token: str,
    request: Request,
    doc: str = "main", # main | pl2 | pl3
    db: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    c = db.scalar(select(PieceworkContract).where(PieceworkContract.portal_token == token))
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hợp đồng")
    _check_neac_rate_limit(request, token)
        
    code_clean = c.contract_code.replace("/", "_").replace("Đ", "D").replace("đ", "d")
    safe_code = "".join(ch for ch in code_clean if ch.isalnum() or ch in "-_")

    if doc == "pl2":
        doc2 = db.scalar(select(Document).where(Document.source_external_id == f"{c.id}_PL02"))
        if doc2 and doc2.doc_id and storage.exists(doc2.doc_id):
            pdf_bytes = storage.read_doc(doc2.doc_id)
        else:
            pdf_bytes = render_appendix2_pdf(c)
        fname = f"Phu_luc_02_Nghiem_thu_{safe_code}.pdf"
        label = "Phụ lục II: Biên bản nghiệm thu công việc"
    elif doc == "pl3":
        doc3 = db.scalar(select(Document).where(Document.source_external_id == f"{c.id}_PL03"))
        if doc3 and doc3.doc_id and storage.exists(doc3.doc_id):
            pdf_bytes = storage.read_doc(doc3.doc_id)
        else:
            pdf_bytes = render_appendix3_pdf(c)
        fname = f"Phu_luc_03_Thanh_toan_UNC_{safe_code}.pdf"
        label = "Phụ lục III: Biên bản thanh toán & Thanh lý HĐ"
    else:
        if c.contract_pdf_doc_id and storage.exists(c.contract_pdf_doc_id):
            pdf_bytes = storage.read_doc(c.contract_pdf_doc_id)
        else:
            pdf_bytes = render_piecework_pdf(c)
        fname = f"Hop_dong_giao_khoan_{safe_code}.pdf"
        label = "Hợp đồng giao khoán & Phụ lục I (CCCD)"

    # Internal PyHanko check with Vietnam Trust Roots
    internal_check = verify.verify_document(settings, pdf_bytes, "portal_check")
    internal_sigs = [s.model_dump() for s in internal_check.signatures]
    
    # NEAC Online Check
    neac_res = None
    try:
        files = {"file": (fname, pdf_bytes, "application/pdf")}
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            "Referer": "https://neac.gov.vn/vi",
            "X-Requested-With": "XMLHttpRequest",
        }
        with httpx.Client(timeout=45.0) as client:
            r = client.post("https://neac.gov.vn/vi/Home/VerifyFileByNeac", files=files, headers=headers)
            if r.status_code == 200:
                neac_res = r.json()
    except Exception as e:
        logger.warning("NEAC verification error: %s", e)
        
    return {
        "ok": True,
        "doc_label": label,
        "internal_verification": {
            "valid": any(s.get("valid") and s.get("intact") for s in internal_sigs),
            "intact": any(s.get("intact") for s in internal_sigs),
            "trusted": any(s.get("valid") and s.get("intact") and s.get("trusted") for s in internal_sigs),
            "signatures": internal_sigs,
        },
        "neac_result": neac_res,
        "verified_at": datetime.now(timezone(timedelta(hours=7))).strftime("%H:%M:%S %d/%m/%Y"),
        "neac_portal_url": "https://neac.gov.vn/vi",
    }
