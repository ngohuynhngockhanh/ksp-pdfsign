"""Ký số tự động hóa đơn TT78 trên iHOADON bằng USB Token CKS (WIN-CA trên Windows).

Luồng ký hoàn toàn headless (không mở trình duyệt, không vướng popup nhập PIN) dựa trên
win_ssh / token_backend đã tích hợp sẵn trong ksp-pdfsign:

1. Preflight check 7 lớp (READ-ONLY — chạy trước khi giữ số hóa đơn):
   - Trạng thái GHI_TAM (hoặc GIU_SO), không bao giờ đụng DA_XUAT.
   - Đủ thông tin người mua (tên, MST, địa chỉ, số tiền bằng chữ).
   - Khớp phép nhân/cộng từng dòng hàng hóa.
   - Đủ & khớp toàn bộ bucket thuế GTGT (0%, 5%, 8%, 10%, KCT, KKKNT, Khác).
   - Đối chiếu PDF nháp render từ iHOADON: có đủ người mua, từng dòng hàng,
     từng mức thuế/tiền thuế và tổng cộng thanh toán.
   - Ngày ký lấy đúng ngày/giờ hiện tại (UTC+7) và >= ngày hóa đơn đã phát hành gần nhất.
   - Kiểm tra USB Token CKS trên máy Windows (còn hạn, đúng MST doanh nghiệp,
     trùng serial đã đăng ký trên iHOADON, đã cấu hình PIN).
2. Khi dry_run=False (có xác nhận rõ ràng):
   - Cấp số & lấy XML TT78 chưa ký (PUT /new/invoices/{id}?options[invoice_number]=1)
     với invoice_date = thời điểm ký thực tế.
   - Kiểm tra XML chưa ký (<NLap>, <DSHHDVu>, <THTTLTSuat>, <TgTCThue>, <TgTThue>, <TgTTTBSo>).
   - Ký XMLDSig chuẩn EFY/GDT (<Signature Id="proid"> trong //HDon/DSCKS/NBan) bằng WIN-CA.
   - Tự kiểm chứng chữ ký RSA-SHA256 & digest #InvoiceData / #TimeStamp trước khi gửi.
   - Gửi POST /invoices-export để phát hành & nhận mã CQT.
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import pypdfium2 as pdfium
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.x509.oid import NameOID
from lxml import etree

from . import ihoadon, token_backend
from .config import Settings
from .schemas import AgentTarget

VN_TZ = timezone(timedelta(hours=7))
DS_NS = "http://www.w3.org/2000/09/xmldsig#"
GDT_SIGN_NS = "https://hoadondientu.gdt.gov.vn"


class IhoadonSignError(RuntimeError):
    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.details = details or {}


def _norm_text(value: str) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text


def _fmt_vnd_dots(val: float | int) -> str:
    return f"{round(float(val)):,}".replace(",", ".")


def _fmt_qty(qty: float | int) -> str:
    f = float(qty)
    if abs(f - round(f)) < 1e-6:
        return str(int(round(f)))
    return f"{f:g}"


def _resolve_token_pin(settings: Settings, explicit_pin: str = "") -> str:
    pin = (explicit_pin or getattr(settings, "token_pin", "") or os.environ.get("TOKEN_PIN", "")).strip()
    if pin:
        return pin
    env_file = Path(__file__).resolve().parent.parent.parent / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("TOKEN_PIN="):
                val = line.split("=", 1)[1].strip().strip('"').strip("'")
                if val:
                    return val
    return ""


def _cert_subject_dotnet_style(cert: x509.Certificate) -> str:
    """Format Subject khớp chính xác chuỗi X509SubjectName của .NET / EFY.Signatures."""
    parts = [f"{attr.rfc4514_attribute_name}={attr.value}" for attr in reversed(list(cert.subject))]
    return ", ".join(parts)


def _cert_issuer_cn(cert: x509.Certificate) -> str:
    attrs = cert.issuer.get_attributes_for_oid(NameOID.COMMON_NAME)
    return str(attrs[0].value).strip() if attrs else ""


def _c14n_standalone(el: etree._Element) -> bytes:
    """Canonicalize 1 subtree theo W3C C14N 1.0 (giữ nguyên xmlns kế thừa chuẩn .NET SignedXml)."""
    reparsed = etree.fromstring(etree.tostring(el, encoding="utf-8"))
    return etree.tostring(reparsed, method="c14n", exclusive=False, with_comments=False)


def sign_tt78_xml(
    unsigned_xml_bytes: bytes,
    cert_der: bytes,
    sign_fn: Callable[[bytes], bytes],
    *,
    signing_time_iso: str,
    subject_name: str = "",
) -> bytes:
    """Ký số XMLDSig chuẩn TT78 / EFY iHOADON vào //HDon/DSCKS/NBan và tự kiểm chứng."""
    root = etree.fromstring(unsigned_xml_bytes)
    dlhdon = root.find(".//DLHDon[@Id='InvoiceData']")
    if dlhdon is None:
        raise IhoadonSignError("XML hóa đơn thiếu thẻ <DLHDon Id='InvoiceData'>")

    dscks = root.find("DSCKS")
    if dscks is None:
        dscks = etree.SubElement(root, "DSCKS")
    nban = dscks.find("NBan")
    if nban is None:
        nban = etree.SubElement(dscks, "NBan")
    # Xóa chữ ký NBan cũ nếu ký lại (trường hợp GIU_SO)
    for child in list(nban):
        nban.remove(child)

    # 1. Digest #InvoiceData (C14N 1.0 + SHA-256)
    c14n_data = _c14n_standalone(dlhdon)
    dig_data = base64.b64encode(hashlib.sha256(c14n_data).digest()).decode("ascii")

    # 2. <Object Id="TimeStamp"> + Digest #TimeStamp
    obj_xml = (
        f'<Object xmlns="{DS_NS}" Id="TimeStamp">'
        f"<SignatureProperties>"
        f'<SignatureProperty Target="#proid">'
        f'<SigningTime xmlns="{GDT_SIGN_NS}">{signing_time_iso}</SigningTime>'
        f"</SignatureProperty>"
        f"</SignatureProperties>"
        f"</Object>"
    ).encode("utf-8")
    c14n_ts = _c14n_standalone(etree.fromstring(obj_xml))
    dig_ts = base64.b64encode(hashlib.sha256(c14n_ts).digest()).decode("ascii")

    # 3. <SignedInfo> + C14N + RSA-SHA256 bằng USB Token
    si_xml = (
        f'<SignedInfo xmlns="{DS_NS}">'
        f'<CanonicalizationMethod Algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315"/>'
        f'<SignatureMethod Algorithm="http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"/>'
        f'<Reference URI="#InvoiceData">'
        f'<Transforms><Transform Algorithm="http://www.w3.org/2000/09/xmldsig#enveloped-signature"/></Transforms>'
        f'<DigestMethod Algorithm="http://www.w3.org/2001/04/xmlenc#sha256"/>'
        f"<DigestValue>{dig_data}</DigestValue>"
        f"</Reference>"
        f'<Reference URI="#TimeStamp">'
        f'<DigestMethod Algorithm="http://www.w3.org/2001/04/xmlenc#sha256"/>'
        f"<DigestValue>{dig_ts}</DigestValue>"
        f"</Reference>"
        f"</SignedInfo>"
    ).encode("utf-8")
    c14n_si = _c14n_standalone(etree.fromstring(si_xml))

    raw_sig = sign_fn(c14n_si)
    cert = x509.load_der_x509_certificate(cert_der)
    # Tự kiểm chứng chữ ký ngay trước khi gắn vào XML
    try:
        cert.public_key().verify(raw_sig, c14n_si, padding.PKCS1v15(), hashes.SHA256())
    except Exception as exc:  # noqa: BLE001
        raise IhoadonSignError(f"Tự kiểm chứng chữ ký RSA-SHA256 thất bại: {exc}") from exc

    sig_b64 = base64.b64encode(raw_sig).decode("ascii")
    cert_b64 = base64.b64encode(cert_der).decode("ascii")
    subj = subject_name or _cert_subject_dotnet_style(cert)

    sig_str = (
        f'<Signature xmlns="{DS_NS}" Id="proid">'
        + si_xml.decode("utf-8").replace(f' xmlns="{DS_NS}"', "")
        + f"<SignatureValue>{sig_b64}</SignatureValue>"
        + f"<KeyInfo><X509Data><X509SubjectName>{subj}</X509SubjectName>"
        + f"<X509Certificate>{cert_b64}</X509Certificate></X509Data></KeyInfo>"
        + obj_xml.decode("utf-8").replace(f' xmlns="{DS_NS}"', "")
        + "</Signature>"
    )
    nban.append(etree.fromstring(sig_str.encode("utf-8")))
    signed_bytes = etree.tostring(root, encoding="utf-8", xml_declaration=False)

    # Kiểm chứng lại lần cuối trên cây XML đã ghép hoàn chỉnh
    verify_tt78_xml_signature(signed_bytes)
    return signed_bytes


def verify_tt78_xml_signature(signed_xml_bytes: bytes) -> dict[str, Any]:
    """Kiểm chứng toàn bộ DigestValue (#InvoiceData, #TimeStamp) & RSA-SHA256 của chữ ký NBan."""
    root = etree.fromstring(signed_xml_bytes)
    ns = {"ds": DS_NS}
    sig = root.find(".//NBan/ds:Signature", ns)
    if sig is None:
        raise IhoadonSignError("Không tìm thấy chữ ký <NBan><Signature> trong XML")

    dlhdon = root.find(".//DLHDon[@Id='InvoiceData']")
    if dlhdon is None:
        raise IhoadonSignError("Thiếu <DLHDon Id='InvoiceData'>")

    ref_data = sig.find("ds:SignedInfo/ds:Reference[@URI='#InvoiceData']/ds:DigestValue", ns)
    ref_ts = sig.find("ds:SignedInfo/ds:Reference[@URI='#TimeStamp']/ds:DigestValue", ns)
    obj_ts = sig.find("ds:Object[@Id='TimeStamp']", ns)
    signed_info = sig.find("ds:SignedInfo", ns)
    sig_val_el = sig.find("ds:SignatureValue", ns)
    cert_el = sig.find("ds:KeyInfo/ds:X509Data/ds:X509Certificate", ns)

    if any(x is None for x in (ref_data, ref_ts, obj_ts, signed_info, sig_val_el, cert_el)):
        raise IhoadonSignError("Cấu trúc XMLDSig NBan thiếu thành phần bắt buộc")

    calc_data = base64.b64encode(hashlib.sha256(_c14n_standalone(dlhdon)).digest()).decode("ascii")
    if calc_data != (ref_data.text or "").strip():
        raise IhoadonSignError("Digest #InvoiceData không khớp")

    calc_ts = base64.b64encode(hashlib.sha256(_c14n_standalone(obj_ts)).digest()).decode("ascii")
    if calc_ts != (ref_ts.text or "").strip():
        raise IhoadonSignError("Digest #TimeStamp không khớp")

    cert = x509.load_der_x509_certificate(base64.b64decode((cert_el.text or "").strip()))
    c14n_si = _c14n_standalone(signed_info)
    cert.public_key().verify(
        base64.b64decode((sig_val_el.text or "").strip()),
        c14n_si,
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return {
        "valid": True,
        "digest_invoice_data": calc_data,
        "digest_timestamp": calc_ts,
        "cert_serial": f"{cert.serial_number:X}",
        "issuer_cn": _cert_issuer_cn(cert),
    }


def verify_unsigned_tt78_xml(
    unsigned_xml_bytes: bytes,
    expected_invoice: dict[str, Any],
    expected_date_iso: str,
) -> dict[str, Any]:
    """Kiểm tra XML TT78 chưa ký do iHOADON sinh ra trước khi đặt bút ký CKS."""
    root = etree.fromstring(unsigned_xml_bytes)
    nlap = (root.findtext(".//TTChung/NLap") or "").strip()
    shdon = (root.findtext(".//TTChung/SHDon") or "").strip()
    buyer_mst = (root.findtext(".//NMua/MST") or "").strip()
    xml_cccd = (root.findtext(".//NMua/CCCDan") or "").strip()
    xml_buyer_name = (root.findtext(".//NMua/HVTNMHang") or "").strip()
    items = root.findall(".//DSHHDVu/HHDVu")
    expected_prods = expected_invoice.get("invoice_products") or []

    errors: list[str] = []
    if nlap != expected_date_iso:
        errors.append(f"Ngày lập <NLap> trên XML ({nlap}) khác ngày ký hôm nay ({expected_date_iso})")
    if not shdon:
        errors.append("XML chưa có số hóa đơn <SHDon>")
    if buyer_mst != str(expected_invoice.get("buyer_tax_code") or "").strip():
        errors.append(f"MST người mua trên XML ({buyer_mst}) không khớp ({expected_invoice.get('buyer_tax_code')})")
    expected_cccd = str(expected_invoice.get("buyer_id_card") or "").strip()
    if expected_cccd and xml_cccd != expected_cccd:
        errors.append(f"CCCD người mua <CCCDan> trên XML ({xml_cccd}) không khớp ({expected_cccd})")
    expected_buyer_name = str(expected_invoice.get("buyer_name") or "").strip()
    if expected_buyer_name and _norm_text(xml_buyer_name) != _norm_text(expected_buyer_name):
        errors.append(f"Tên người mua <HVTNMHang> trên XML ({xml_buyer_name}) không khớp ({expected_buyer_name})")
    if len(items) != len(expected_prods):
        errors.append(f"Số dòng hàng trên XML ({len(items)}) khác bản nháp ({len(expected_prods)})")

    xml_pre = round(float(root.findtext(".//TToan/TgTCThue") or 0))
    xml_vat = round(float(root.findtext(".//TToan/TgTThue") or 0))
    xml_tot = round(float(root.findtext(".//TToan/TgTTTBSo") or 0))
    exp_pre = round(float(expected_invoice.get("amount") or 0))
    exp_vat = round(float(expected_invoice.get("total_amount_vat") or 0))
    exp_tot = round(float(expected_invoice.get("total_payment") or 0))

    if xml_pre != exp_pre:
        errors.append(f"Cộng tiền hàng <TgTCThue> trên XML ({xml_pre}) != nháp ({exp_pre})")
    if xml_vat != exp_vat:
        errors.append(f"Tổng tiền thuế <TgTThue> trên XML ({xml_vat}) != nháp ({exp_vat})")
    if xml_tot != exp_tot:
        errors.append(f"Tổng thanh toán <TgTTTBSo> trên XML ({xml_tot}) != nháp ({exp_tot})")

    # Kiểm tra bảng tổng hợp từng mức thuế <THTTLTSuat><LTSuat>
    ltsuats = root.findall(".//TToan/THTTLTSuat/LTSuat")
    xml_tax_rows = []
    for node in ltsuats:
        xml_tax_rows.append({
            "tsuat": (node.findtext("TSuat") or "").strip(),
            "thtien": round(float(node.findtext("ThTien") or 0)),
            "tthue": round(float(node.findtext("TThue") or 0)),
        })
    if not xml_tax_rows:
        errors.append("XML thiếu bảng tổng hợp thuế suất <THTTLTSuat>")
    else:
        sum_ts_pre = sum(r["thtien"] for r in xml_tax_rows)
        sum_ts_vat = sum(r["tthue"] for r in xml_tax_rows)
        if sum_ts_pre != exp_pre:
            errors.append(f"Tổng tiền hàng theo <THTTLTSuat> ({sum_ts_pre}) != {exp_pre}")
        if sum_ts_vat != exp_vat:
            errors.append(f"Tổng tiền thuế theo <THTTLTSuat> ({sum_ts_vat}) != {exp_vat}")

    if errors:
        raise IhoadonSignError("XML TT78 chưa ký không đạt kiểm tra: " + "; ".join(errors), {"errors": errors})

    return {
        "invoice_number": shdon,
        "invoice_date": nlap,
        "buyer_id_card": xml_cccd,
        "buyer_name": xml_buyer_name,
        "line_count": len(items),
        "tax_summary": xml_tax_rows,
        "amount": xml_pre,
        "total_amount_vat": xml_vat,
        "total_payment": xml_tot,
    }


def _check_pdf_completeness(detail: dict[str, Any], pdf_bytes: bytes) -> tuple[bool, list[str], dict[str, Any]]:
    errors: list[str] = []
    if not pdf_bytes.startswith(b"%PDF"):
        return False, ["iHOADON trả file PDF không hợp lệ"], {}
    doc = pdfium.PdfDocument(pdf_bytes)
    raw_text = "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
    norm = _norm_text(raw_text)

    required_header = [
        ("customer_name", str(detail.get("customer_name") or "")),
        ("buyer_name", str(detail.get("buyer_name") or "")),
        ("buyer_tax_code", str(detail.get("buyer_tax_code") or "")),
        ("buyer_address", str(detail.get("buyer_address") or "")),
        ("total_payment_in_word", str(detail.get("total_payment_in_word") or "")),
        ("total_payment", _fmt_vnd_dots(detail.get("total_payment") or 0)),
    ]
    for label, expected in required_header:
        if expected and _norm_text(expected) not in norm:
            errors.append(f"PDF thiếu mục '{label}' ({expected})")

    line_results: list[dict[str, Any]] = []
    for idx, prod in enumerate(detail.get("invoice_products") or [], 1):
        name = str(prod.get("product_name") or "").strip()
        # Lấy 3 từ đầu của tên hàng để kiểm tra xuất hiện (tránh gãy dòng giữa tên dài)
        name_probe = " ".join(name.split()[:3])
        qty_val = prod.get("quantity") or 0
        qty_s = _fmt_qty(qty_val)
        qty_candidates = {qty_s}
        try:
            qf = float(qty_val)
            if abs(qf - round(qf)) < 1e-6:
                qty_candidates.add(_fmt_vnd_dots(qf))
            else:
                qty_candidates.add(qty_s.replace(".", ","))
        except (TypeError, ValueError):
            pass
        price_s = _fmt_vnd_dots(prod.get("price") or 0)
        amt_s = _fmt_vnd_dots(prod.get("amount") or 0)
        after_s = _fmt_vnd_dots(prod.get("amount_after_vat") or 0)
        vat_code = str(prod.get("vat") if prod.get("vat") is not None else "0").strip()
        vat_amt = prod.get("amount_vat")

        missing_parts = []
        if name_probe and _norm_text(name_probe) not in norm:
            missing_parts.append(f"tên '{name_probe}'")
        if not any(c in norm for c in qty_candidates):
            missing_parts.append(f"SL {qty_s}")
        if price_s not in norm:
            missing_parts.append(f"đơn giá {price_s}")
        if amt_s not in norm:
            missing_parts.append(f"thành tiền {amt_s}")
        if vat_code not in ("-1", "-2", "0") and vat_amt is not None:
            vat_s = _fmt_vnd_dots(vat_amt)
            if vat_s not in norm:
                missing_parts.append(f"tiền thuế {vat_s}")
        if after_s not in norm:
            missing_parts.append(f"tiền thanh toán {after_s}")

        line_results.append({
            "stt": idx,
            "product_name": name,
            "ok": not missing_parts,
            "missing": missing_parts,
        })
        if missing_parts:
            errors.append(f"PDF thiếu dữ liệu ở dòng {idx} ({name[:35]}): {', '.join(missing_parts)}")

    return not errors, errors, {
        "page_count": len(doc),
        "pdf_bytes": len(pdf_bytes),
        "lines_checked": len(line_results),
        "lines": line_results,
    }


def _find_matching_token_cert(
    settings: Settings,
    *,
    host_ip: str,
    seller_tax_code: str,
    expected_serial: str = "",
) -> dict[str, Any]:
    certs = token_backend.list_certs(settings, host_ip, settings.agent_admin_password)
    now_naive = datetime.now(VN_TZ).replace(tzinfo=None)
    want_serial = re.sub(r"[^0-9A-Fa-f]", "", expected_serial or "").upper()
    want_mst = re.sub(r"\D", "", seller_tax_code or "")

    candidates: list[dict[str, Any]] = []
    for c in certs:
        c_serial = re.sub(r"[^0-9A-Fa-f]", "", c.serial or "").upper()
        try:
            valid_to = datetime.fromisoformat(str(c.valid_to).replace("Z", ""))
            valid_from = datetime.fromisoformat(str(c.valid_from).replace("Z", ""))
            is_active = valid_from <= now_naive <= valid_to
        except Exception:  # noqa: BLE001
            is_active = False
        mst_match = bool(want_mst and want_mst in (c.subject or ""))
        serial_match = bool(want_serial and c_serial == want_serial)
        candidates.append({
            "id": c.id,
            "serial": c_serial,
            "subject": c.subject,
            "issuer": c.issuer,
            "valid_from": c.valid_from,
            "valid_to": c.valid_to,
            "is_active": is_active,
            "mst_match": mst_match,
            "serial_match": serial_match,
        })

    # Ưu tiên tuyệt đối chứng thư còn hạn + trùng serial đăng ký trên iHOADON
    chosen = next((x for x in candidates if x["is_active"] and x["serial_match"]), None)
    if chosen is None and not want_serial:
        chosen = next((x for x in candidates if x["is_active"] and x["mst_match"]), None)
    return {"chosen": chosen, "all_certs": candidates}


def preflight_check_draft(
    client: ihoadon.Client,
    invoice_id: str,
    settings: Settings,
    *,
    host_ip: str = "",
    pin: str = "",
    now_vn: datetime | None = None,
) -> dict[str, Any]:
    """Chạy đủ 7 cổng kiểm định trước khi ký hóa đơn (100% READ-ONLY trên iHOADON)."""
    now = now_vn or datetime.now(VN_TZ)
    sign_date_str = now.strftime("%Y-%m-%d %H:%M:%S")
    sign_date_iso = now.strftime("%Y-%m-%d")

    login_info = client.login()
    account = login_info.get("account") or {}
    detail = client.invoice_detail(invoice_id)
    _pdf_name, pdf_bytes = client.invoice_pdf(invoice_id)
    issued = client.issued_page(page=1, limit=1)
    latest_issued = (issued.get("invoices") or [None])[0]

    errors: list[str] = []
    checks: dict[str, Any] = {}

    # Gate 1: Trạng thái hóa đơn
    inv_status = str(detail.get("status") or "")
    status_ok = inv_status in ("GHI_TAM", "GIU_SO")
    checks["status"] = {"ok": status_ok, "value": inv_status}
    if not status_ok:
        errors.append(f"Hóa đơn đang ở trạng thái '{inv_status}' (chỉ được ký GHI_TAM hoặc GIU_SO)")

    # Gate 2: Thông tin bên mua & số tiền bằng chữ (hỗ trợ cả DOANH_NGHIEP & CA_NHAN có CCCD)
    obj_code = str(detail.get("customer_object_code") or "").strip().upper()
    is_individual = (
        obj_code == "CA_NHAN"
        or (
            not str(detail.get("buyer_tax_code") or "").strip()
            and bool(str(detail.get("buyer_id_card") or "").strip())
        )
    )
    missing_buyer: list[str] = []
    if is_individual:
        if not (str(detail.get("buyer_name") or "").strip() or str(detail.get("customer_name") or "").strip()):
            missing_buyer.append("buyer_name")
        if not (str(detail.get("buyer_id_card") or "").strip() or str(detail.get("buyer_passport") or "").strip()):
            missing_buyer.append("buyer_id_card")
        if not str(detail.get("buyer_address") or "").strip():
            missing_buyer.append("buyer_address")
        if not str(detail.get("total_payment_in_word") or "").strip():
            missing_buyer.append("total_payment_in_word")
    else:
        missing_buyer = [
            k for k in ("customer_name", "buyer_tax_code", "buyer_address", "total_payment_in_word")
            if not str(detail.get(k) or "").strip()
        ]
    checks["buyer_fields"] = {
        "ok": not missing_buyer,
        "missing": missing_buyer,
        "customer_object_code": obj_code or ("CA_NHAN" if is_individual else "DOANH_NGHIEP"),
        "buyer_name": detail.get("buyer_name"),
        "buyer_id_card": detail.get("buyer_id_card"),
    }
    if missing_buyer:
        errors.append("Thiếu thông tin bắt buộc: " + ", ".join(missing_buyer))

    # Gate 3: Kiểm toán phép nhân & cộng từng dòng hàng
    prods = detail.get("invoice_products") or []
    line_errors: list[str] = []
    if not prods:
        line_errors.append("Hóa đơn không có dòng hàng hóa nào")
    for idx, p in enumerate(prods, 1):
        name = str(p.get("product_name") or "").strip()
        qty = float(p.get("quantity") or 0)
        price = float(p.get("price") or 0)
        amt = round(float(p.get("amount") or 0))
        vat_amt = round(float(p.get("amount_vat") or 0))
        after_amt = round(float(p.get("amount_after_vat") or 0))
        if not name:
            line_errors.append(f"Dòng {idx} trống tên hàng")
        if qty <= 0:
            line_errors.append(f"Dòng {idx} số lượng <= 0")
        if abs(amt - round(qty * price)) > 1:
            line_errors.append(f"Dòng {idx}: thành tiền {amt} != {qty} × {price}")
        if abs(after_amt - (amt + vat_amt)) > 1:
            line_errors.append(f"Dòng {idx}: tiền thanh toán {after_amt} != {amt} + {vat_amt}")
    checks["line_math"] = {"ok": not line_errors, "line_count": len(prods), "errors": line_errors}
    errors.extend(line_errors)

    # Gate 4: Kiểm tra đầy đủ & khớp từng mức thuế GTGT (5% / 8% / 10% / 0% / KCT / KKKNT / Khác)
    expected = ihoadon.populate_vat_summary(detail)
    vat_errors: list[str] = []
    vat_summary: dict[str, Any] = {}
    for top_key in ("amount", "total_amount_vat", "amount_after_vat", "total_payment"):
        actual_v = detail.get(top_key)
        exp_v = expected.get(top_key)
        if actual_v != exp_v:
            vat_errors.append(f"Trường {top_key}: đang là {actual_v}, đúng phải là {exp_v}")
    for code, prod_k, vat_k, after_k in ihoadon._VAT_BUCKET_KEYS:
        exp_p, exp_v, exp_a = expected.get(prod_k), expected.get(vat_k), expected.get(after_k)
        act_p, act_v, act_a = detail.get(prod_k), detail.get(vat_k), detail.get(after_k)
        if exp_p is not None or act_p is not None:
            vat_summary[code] = {
                "product_amount": act_p,
                "vat_amount": act_v,
                "after_vat_amount": act_a,
                "expected": {"product_amount": exp_p, "vat_amount": exp_v, "after_vat_amount": exp_a},
                "ok": (act_p == exp_p and act_v == exp_v and act_a == exp_a),
            }
            if not vat_summary[code]["ok"]:
                vat_errors.append(
                    f"Nhóm thuế '{code}': trên iHOADON=({act_p}, {act_v}, {act_a}) "
                    f"!= tính từ dòng hàng=({exp_p}, {exp_v}, {exp_a})"
                )
    checks["vat_buckets"] = {"ok": not vat_errors, "buckets": vat_summary, "errors": vat_errors}
    errors.extend(vat_errors)

    # Gate 5: Đối chiếu bản PDF nháp render trực tiếp từ iHOADON
    pdf_ok, pdf_errors, pdf_info = _check_pdf_completeness(detail, pdf_bytes)
    checks["pdf_verification"] = {"ok": pdf_ok, **pdf_info, "errors": pdf_errors}
    errors.extend(pdf_errors)

    # Gate 6: Kiểm tra ngày ký (lấy đúng ngày hiện tại >= ngày hóa đơn gần nhất đã phát hành)
    latest_date_str = str((latest_issued or {}).get("invoice_date") or "")
    latest_num = (latest_issued or {}).get("invoice_number")
    latest_date_iso = latest_date_str[:10] if len(latest_date_str) >= 10 else ""
    date_ok = (not latest_date_iso) or (sign_date_iso >= latest_date_iso)
    expected_next_num = (int(latest_num) + 1) if str(latest_num or "").isdigit() else None
    checks["signing_date"] = {
        "ok": date_ok,
        "signing_timestamp": sign_date_str,
        "signing_date": sign_date_iso,
        "latest_issued_number": latest_num,
        "latest_issued_date": latest_date_str,
        "expected_next_number": expected_next_num,
    }
    if not date_ok:
        errors.append(
            f"Ngày ký hiện tại ({sign_date_iso}) nhỏ hơn ngày HĐ đã phát hành gần nhất ({latest_date_iso})"
        )

    # Gate 7: Kiểm tra USB Token WIN-CA trên máy Windows + PIN
    target_ip = (host_ip or settings.agent_default_ip or "").strip()
    token_pin = _resolve_token_pin(settings, pin)
    seller_mst = str(account.get("tax_code") or settings.ihoadon_tax_code or "").strip()
    registered_serial = str(account.get("cert_serial") or "").strip()
    token_errors: list[str] = []
    chosen_cert: dict[str, Any] | None = None
    try:
        tok_res = _find_matching_token_cert(
            settings,
            host_ip=target_ip,
            seller_tax_code=seller_mst,
            expected_serial=registered_serial,
        )
        chosen_cert = tok_res["chosen"]
        if chosen_cert is None:
            token_errors.append(
                f"Không tìm thấy chứng thư số còn hạn trên máy {target_ip} "
                f"khớp MST {seller_mst} / serial {registered_serial}"
            )
    except Exception as exc:  # noqa: BLE001
        token_errors.append(f"Không kết nối được USB Token trên máy {target_ip}: {exc}")
    if not token_pin:
        token_errors.append("Chưa cấu hình TOKEN_PIN cho USB Token CKS")

    checks["cks_token"] = {
        "ok": not token_errors,
        "windows_host": target_ip,
        "registered_serial": registered_serial,
        "has_pin": bool(token_pin),
        "cert": chosen_cert,
        "errors": token_errors,
    }
    errors.extend(token_errors)

    return {
        "ok": not errors,
        "invoice_id": invoice_id,
        "status": inv_status,
        "template_code": detail.get("template_code"),
        "invoice_series": detail.get("invoice_series"),
        "customer_object_code": detail.get("customer_object_code"),
        "customer_name": detail.get("customer_name"),
        "buyer_name": detail.get("buyer_name"),
        "buyer_tax_code": detail.get("buyer_tax_code"),
        "buyer_id_card": detail.get("buyer_id_card"),
        "amount": detail.get("amount"),
        "total_amount_vat": detail.get("total_amount_vat"),
        "total_payment": detail.get("total_payment"),
        "checks": checks,
        "errors": errors,
        "_detail": detail,
    }


def _build_edit_payload_for_sign(detail: dict[str, Any], *, invoice_date_str: str, issuer_name: str) -> dict[str, Any]:
    """Chuẩn bị payload PUT /new/invoices/{id}?options[invoice_number]=1 đúng như iHOADON web UI."""
    prods = []
    for idx, p in enumerate(detail.get("invoice_products") or [], 1):
        item = {
            "id": p.get("id"),
            "product_code": p.get("product_code"),
            "product_name": p.get("product_name"),
            "unit_name": p.get("unit_name"),
            "quantity": p.get("quantity"),
            "price": p.get("price"),
            "vat": p.get("vat"),
            "amount": p.get("amount"),
            "amount_vat": p.get("amount_vat"),
            "amount_after_vat": p.get("amount_after_vat"),
            "view_order": p.get("view_order") or idx,
            "order": p.get("order") or idx,
            "is_promotion": bool(p.get("is_promotion", False)),
            "is_promotion_new": bool(p.get("is_promotion_new", False)),
            "commercial_discount": bool(p.get("commercial_discount", False)),
        }
        if p.get("unit_code") is not None:
            item["unit_code"] = p.get("unit_code")
        if p.get("adjustment_form") is not None:
            item["adjustment_form"] = p.get("adjustment_form")
        prods.append(item)

    raw: dict[str, Any] = {
        "id": detail.get("id"),
        "template_id": detail.get("template_id"),
        "template_code": detail.get("template_code"),
        "invoice_series": detail.get("invoice_series"),
        "adjustment_type": detail.get("adjustment_type") or "1",
        "invoice_date": invoice_date_str,
        "issuer_name": issuer_name,
        "customer_object_code": detail.get("customer_object_code") or "DOANH_NGHIEP",
        "customer_name": detail.get("customer_name"),
        "buyer_tax_code": detail.get("buyer_tax_code"),
        "buyer_name": detail.get("buyer_name") or "",
        "buyer_id_card": detail.get("buyer_id_card"),
        "buyer_passport": detail.get("buyer_passport"),
        "buyer_budgetary_unit_code": detail.get("buyer_budgetary_unit_code"),
        "buyer_mobile": detail.get("buyer_mobile"),
        "buyer_email": detail.get("buyer_email") or "",
        "buyer_address": detail.get("buyer_address") or "",
        "payment_method_name": detail.get("payment_method_name") or "TM/CK",
        "payment_method_view_name": detail.get("payment_method_view_name") or "TM/CK",
        "note": detail.get("note") or "",
        "currency_code": detail.get("currency_code") or "VND",
        "total_payment_in_word": detail.get("total_payment_in_word"),
        "invoice_products": prods,
    }
    for adj_key in (
        "origin_id",
        "adjustment_form",
        "adjustment_object",
        "destroy_reason",
        "doc_relate_symbol",
        "doc_relate_date",
        "note_view_on_invoice",
    ):
        if detail.get(adj_key) is not None:
            raw[adj_key] = detail.get(adj_key)

    return ihoadon.populate_vat_summary(raw)


def sign_and_issue_draft(
    client: ihoadon.Client,
    invoice_id: str,
    settings: Settings,
    *,
    dry_run: bool = True,
    host_ip: str = "",
    pin: str = "",
    run_token_self_test: bool = True,
) -> dict[str, Any]:
    """Kiểm định 7 lớp và (khi dry_run=False) ký số phát hành hóa đơn TT78 tự động bằng USB Token."""
    now_vn = datetime.now(VN_TZ)
    preflight = preflight_check_draft(
        client, invoice_id, settings, host_ip=host_ip, pin=pin, now_vn=now_vn
    )
    detail = preflight.pop("_detail")
    if not preflight["ok"]:
        raise IhoadonSignError(
            "Không đạt kiểm tra trước khi ký: " + "; ".join(preflight["errors"]),
            {"preflight": preflight},
        )

    tok_info = preflight["checks"]["cks_token"]
    cert_meta = tok_info["cert"]
    target_ip = tok_info["windows_host"]
    cert_id = cert_meta["id"]
    token_pin = _resolve_token_pin(settings, pin)

    chain = token_backend.get_cert_chain(settings, target_ip, settings.agent_admin_password, cert_id)
    cert_der = chain[0]
    cert_obj = x509.load_der_x509_certificate(cert_der)
    issuer_cn = _cert_issuer_cn(cert_obj) or "WINCA"
    agent = AgentTarget(ip=target_ip, admin_password=settings.agent_admin_password, pin=token_pin)

    def _sign_sha256(payload: bytes) -> bytes:
        return token_backend.sign_raw(settings, agent, cert_id, payload, "sha256")

    if dry_run:
        self_test_res: dict[str, Any] = {"skipped": True}
        if run_token_self_test:
            # Tự thử ký XML TT78 giả lập offline bằng USB Token thật (KHÔNG đụng API cấp số iHOADON)
            test_time_iso = now_vn.strftime("%Y-%m-%dT%H:%M:%S")
            synthetic_xml = (
                f'<HDon><DLHDon Id="InvoiceData">'
                f"<TTChung><SHDon>DRYRUN</SHDon><NLap>{now_vn.strftime('%Y-%m-%d')}</NLap></TTChung>"
                f"<NDHDon><TToan><TgTTTBSo>{round(float(detail.get('total_payment') or 0))}</TgTTTBSo></TToan></NDHDon>"
                f"</DLHDon><DSCKS><NBan/><NMua/></DSCKS></HDon>"
            ).encode("utf-8")
            signed_test = sign_tt78_xml(
                synthetic_xml,
                cert_der,
                _sign_sha256,
                signing_time_iso=test_time_iso,
            )
            self_test_res = {
                **verify_tt78_xml_signature(signed_test),
                "headless_no_pin_popup": True,
                "signed_bytes": len(signed_test),
            }
        return {
            "dry_run": True,
            "ready_to_issue": True,
            "issuer_name": issuer_cn,
            "preflight": preflight,
            "token_self_test": self_test_res,
        }

    # --- PHÁT HÀNH PHÁP LÝ THỰC TẾ (dry_run=False) ---
    sign_ts = now_vn.strftime("%Y-%m-%d %H:%M:%S")
    sign_date_iso = now_vn.strftime("%Y-%m-%d")
    edit_payload = _build_edit_payload_for_sign(
        detail, invoice_date_str=sign_ts, issuer_name=issuer_cn
    )

    # Bước 1: Cấp số hóa đơn & lấy XML TT78 chưa ký từ iHOADON
    reserved = client.reserve_for_sign(invoice_id, edit_payload)
    xml_b64 = str(reserved.get("xml_string") or "").strip()
    if not xml_b64:
        raise IhoadonSignError("iHOADON không trả về xml_string sau khi cấp số hóa đơn")
    unsigned_xml_bytes = base64.b64decode(xml_b64)

    # Bước 2: Kiểm tra XML chưa ký khớp ngày hôm nay, dòng hàng & từng mức thuế
    xml_check = verify_unsigned_tt78_xml(unsigned_xml_bytes, detail, sign_date_iso)

    # Bước 3: Ký XMLDSig bằng USB Token WIN-CA (headless) theo invoice_sign_date từ iHOADON
    raw_sign_dt = str(reserved.get("invoice_sign_date") or sign_ts).strip()
    signing_time_iso = raw_sign_dt.replace(" ", "T")[:19]
    signed_xml_bytes = sign_tt78_xml(
        unsigned_xml_bytes,
        cert_der,
        _sign_sha256,
        signing_time_iso=signing_time_iso,
    )
    sig_verify = verify_tt78_xml_signature(signed_xml_bytes)

    # Bước 4: Gửi XML đã ký lên iHOADON (POST /invoices-export) để phát hành & cấp mã CQT
    signed_b64 = base64.b64encode(signed_xml_bytes).decode("ascii")
    export_res = client.export_signed_invoice(invoice_id, signed_b64)

    # Bước 5: Đọc lại chi tiết & PDF sau khi phát hành để xác nhận DA_XUAT
    issued_detail = client.invoice_detail(invoice_id)
    _post_pdf_name, post_pdf_bytes = client.invoice_pdf(invoice_id)
    post_pdf_ok, post_pdf_errors, post_pdf_info = _check_pdf_completeness(issued_detail, post_pdf_bytes)

    return {
        "dry_run": False,
        "issued": str(issued_detail.get("status") or "") == "DA_XUAT",
        "invoice_id": invoice_id,
        "status": issued_detail.get("status"),
        "invoice_number": issued_detail.get("invoice_number") or xml_check["invoice_number"],
        "invoice_series": issued_detail.get("invoice_series"),
        "invoice_date": issued_detail.get("invoice_date"),
        "tax_authority_code": issued_detail.get("tax_authority_code"),
        "verify_code": issued_detail.get("verify_code"),
        "total_payment": issued_detail.get("total_payment"),
        "issuer_name": issuer_cn,
        "xml_check": xml_check,
        "signature_verify": sig_verify,
        "post_pdf_check": {"ok": post_pdf_ok, "errors": post_pdf_errors, **post_pdf_info},
        "export_response": export_res,
        "web_url": f"{client.base_url}/system/vat-invoice",
    }
