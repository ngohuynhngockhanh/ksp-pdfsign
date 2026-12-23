"""Client cho phan quan ly hoa don ban ra tren ihoadon.com.vn.

Hỗ trợ thao tác đọc, tạo/sửa bản GHI_TAM, và các bước cấp số + gửi XML đã ký
(chỉ được gọi thông qua ihoadon_sign sau khi vượt qua đầy đủ 7 cổng kiểm định).
"""
from __future__ import annotations

import base64
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from . import money


class IhoadonError(RuntimeError):
    pass


_VAT_BUCKET_KEYS = (
    ("0", "total_amount_product_vat0", "amount_vat0", "amount_after_vat0"),
    ("5", "total_amount_product_vat5", "amount_vat5", "amount_after_vat5"),
    ("8", "total_amount_product_vat8", "amount_vat8", "amount_after_vat8"),
    ("10", "total_amount_product_vat10", "amount_vat10", "amount_after_vat10"),
    ("-1", "total_amount_product_vatx", "amount_vatx", "amount_after_vatx"),
    ("-2", "total_amount_product_vat_kkknt", "amount_vat_kkknt", "amount_after_vat_kkknt"),
    ("other", "total_amount_product_vat_other", "amount_vat_other", "amount_after_vat_other"),
)


def _normalize_vat_code(raw: Any) -> str:
    if raw is None:
        return "0"
    s = str(raw).strip()
    if not s:
        return "0"
    if s.endswith(".0"):
        s = s[:-2]
    return s


def populate_vat_summary(invoice: dict[str, Any]) -> dict[str, Any]:
    """Tổng hợp đủ các trường thuế GTGT theo từng nhóm thuế suất cho iHOADON API.

    API /new/invoices của iHOADON không tự cộng lại các trường amount_vat5, amount_vat8,
    amount_vat10, amount_vat_other, total_amount_product_vat* từ invoice_products;
    nếu để trống thì form xem/sửa GHI_TAM trên web iHOADON hiển thị trống tiền thuế từng mức.
    """
    out = dict(invoice)
    raw_products = out.get("invoice_products")
    if not isinstance(raw_products, list) or not raw_products:
        return out

    # Xóa sạch bucket cũ để tránh sót số liệu khi cập nhật (PUT) hóa đơn nháp đổi thuế suất
    for _code, prod_key, vat_key, after_key in _VAT_BUCKET_KEYS:
        out[prod_key] = None
        out[vat_key] = None
        out[after_key] = None

    normalized_products: list[dict[str, Any]] = []
    buckets: dict[str, list[float]] = {}
    distinct_rates: set[str] = set()

    for raw_p in raw_products:
        p = dict(raw_p)
        base_raw = p.get("amount")
        if base_raw is None:
            base_raw = float(p.get("quantity") or 0) * float(p.get("price") or 0)
        base = float(base_raw or 0)
        vat_code = _normalize_vat_code(p.get("vat"))
        p["vat"] = vat_code
        distinct_rates.add(vat_code)

        if vat_code in ("-1", "-2"):
            p_vat = 0.0
            p["amount"] = round(base)
            p["amount_vat"] = None
            p["amount_after_vat"] = round(base)
            bucket_code = vat_code
        elif vat_code == "0":
            p_vat = 0.0
            p["amount"] = round(base)
            p["amount_vat"] = 0
            p["amount_after_vat"] = round(base)
            bucket_code = "0"
        else:
            if p.get("amount_vat") is not None:
                p_vat = float(p["amount_vat"])
            else:
                try:
                    rate_val = float(vat_code)
                except ValueError:
                    rate_val = 0.0
                p_vat = round(base * rate_val / 100.0)
            p["amount"] = round(base)
            p["amount_vat"] = round(p_vat)
            p["amount_after_vat"] = round(base + p_vat)
            bucket_code = vat_code if vat_code in ("5", "8", "10") else "other"

        acc = buckets.setdefault(bucket_code, [0.0, 0.0])
        adj_form = str(p.get("adjustment_form") or "").strip().upper()
        sign = -1.0 if adj_form == "GIAM" else 1.0
        acc[0] += sign * base
        acc[1] += sign * p_vat
        normalized_products.append(p)

    bucket_map = {code: (pk, vk, ak) for code, pk, vk, ak in _VAT_BUCKET_KEYS}
    grand_pre = 0
    grand_vat = 0
    for code, (b_pre, b_vat) in buckets.items():
        prod_key, vat_key, after_key = bucket_map[code]
        pre_i = round(b_pre)
        grand_pre += pre_i
        if code in ("-1", "-2"):
            out[prod_key] = pre_i
            out[vat_key] = None
            out[after_key] = pre_i
        elif code == "0":
            out[prod_key] = pre_i
            out[vat_key] = 0
            out[after_key] = pre_i
        else:
            vat_i = round(b_vat)
            grand_vat += vat_i
            out[prod_key] = pre_i
            out[vat_key] = vat_i
            out[after_key] = pre_i + vat_i

    out["invoice_products"] = normalized_products
    out["amount"] = grand_pre
    out["total_amount_vat"] = grand_vat
    out["amount_after_vat"] = grand_pre + grand_vat
    out["total_payment"] = grand_pre + grand_vat
    out["vat"] = next(iter(distinct_rates)) if len(distinct_rates) == 1 else None
    out.setdefault("money_decimal_format", False)
    out.setdefault("is_multiple_rate", False)
    out.setdefault("display_vat_symbol", False)
    return out


class Client:
    def __init__(self, settings):
        self.base_url = settings.ihoadon_base_url.rstrip("/")
        self.tax_code = settings.ihoadon_tax_code.strip()
        self.username = settings.ihoadon_username.strip()
        self.password = settings.ihoadon_password
        self.timeout = settings.ihoadon_timeout
        if not (self.base_url and self.tax_code and self.username and self.password):
            raise IhoadonError("Chưa cấu hình đầy đủ tài khoản iHOADON trong Cài đặt")
        self._http = httpx.Client(timeout=self.timeout, follow_redirects=True)
        self._token = ""

    def close(self) -> None:
        self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()

    def login(self) -> dict:
        r = self._http.post(
            f"{self.base_url}/api/login",
            json={
                "tax_code": self.tax_code,
                "username": self.username,
                "password": self.password,
                "authen": "IHOADON",
            },
        )
        data = self._response(r)
        self._token = data.get("access_token", "")
        if not self._token:
            raise IhoadonError("iHOADON không trả access token")
        return data

    def _headers(self) -> dict[str, str]:
        if not self._token:
            self.login()
        return {
            "Authorization": f"Bearer {self._token}",
            "TaxCode": self.tax_code,
            "Accept": "application/json",
        }

    @staticmethod
    def _response(r: httpx.Response) -> Any:
        try:
            body = r.json()
        except ValueError as e:
            raise IhoadonError(f"iHOADON trả dữ liệu không hợp lệ (HTTP {r.status_code})") from e
        if r.status_code >= 400 or body.get("status") != "success":
            message = body.get("message") or body.get("code") or f"HTTP {r.status_code}"
            raise IhoadonError(str(message))
        return body.get("data")

    def get(self, path: str, params: list[tuple[str, str]] | None = None) -> Any:
        return self._response(
            self._http.get(f"{self.base_url}/api{path}", params=params, headers=self._headers())
        )

    def post(self, path: str, body: dict) -> Any:
        return self._response(
            self._http.post(f"{self.base_url}/api{path}", json=body, headers=self._headers())
        )

    def put(self, path: str, body: dict) -> Any:
        return self._response(
            self._http.put(f"{self.base_url}/api{path}", json=body, headers=self._headers())
        )

    @staticmethod
    def _status_params(status: str = "") -> list[tuple[str, str]]:
        if not status:
            return []
        return [
            ("filter_groups[0][filters][0][key]", "status"),
            ("filter_groups[0][filters][0][value]", status),
            ("filter_groups[0][filters][0][operator]", "eq"),
        ]

    def invoice_count(self, status: str = "") -> int:
        params = [("limit", "1"), ("page", "1"), *self._status_params(status)]
        data = self.get("/invoices", params)
        return int((data.get("meta") or {}).get("total") or 0)

    def dashboard(self) -> dict:
        login = self.login()
        return {
            "connected": True,
            "account_name": ((login.get("account") or {}).get("name") or ""),
            "tax_code": self.tax_code,
            "total": self.invoice_count(),
            "draft": self.invoice_count("GHI_TAM"),
            "issued": self.invoice_count("DA_XUAT"),
            "waiting": self.invoice_count("GIU_SO"),
            "web_url": f"{self.base_url}/system/vat-invoice",
        }

    def drafts(self, page: int = 1, limit: int = 30) -> dict:
        params = [
            ("limit", str(limit)),
            ("page", str(page)),
            ("includes[]", "template"),
            ("sort[0][key]", "created_at"),
            ("sort[0][direction]", "DESC"),
            *self._status_params("GHI_TAM"),
        ]
        data = self.get("/invoices", params)
        rows = []
        for inv in data.get("invoices") or []:
            template = inv.get("template") or {}
            rows.append({
                "id": inv.get("id"),
                "other_id": inv.get("other_id"),
                "customer_name": inv.get("customer_name") or inv.get("buyer_name") or "",
                "buyer_tax_code": inv.get("buyer_tax_code") or "",
                "total_payment": inv.get("total_payment") or 0,
                "created_at": inv.get("created_at") or "",
                "template_code": template.get("template_code") or inv.get("template_code") or "",
                "invoice_series": template.get("invoice_series") or inv.get("invoice_series") or "",
                "status": inv.get("status") or "",
            })
        return {"items": rows, "total": int((data.get("meta") or {}).get("total") or 0)}

    def invoice_detail(self, invoice_id: str) -> dict:
        data = self.get(f"/invoices/{invoice_id}")
        invoice = data.get("invoice", data) if isinstance(data, dict) else None
        if not isinstance(invoice, dict):
            raise IhoadonError("iHOADON không trả chi tiết hóa đơn")
        return invoice

    def issued_page(self, page: int = 1, limit: int = 100) -> dict:
        params = [
            ("limit", str(limit)),
            ("page", str(page)),
            ("sort[0][key]", "invoice_date"),
            ("sort[0][direction]", "DESC"),
            *self._status_params("DA_XUAT"),
        ]
        return self.get("/invoices", params)

    @staticmethod
    def _decode_file(data: Any, label: str) -> tuple[str, bytes]:
        if not isinstance(data, dict) or not data.get("file_content"):
            raise IhoadonError(f"iHOADON không trả file {label}")
        try:
            content = base64.b64decode(data["file_content"], validate=True)
        except (ValueError, TypeError) as e:
            raise IhoadonError(f"File {label} từ iHOADON không hợp lệ") from e
        return str(data.get("file_name") or label), content

    def invoice_pdf(self, invoice_id: str) -> tuple[str, bytes]:
        data = self.post(
            "/invoices/export-file-base-pdf",
            {"invoice": [invoice_id], "is_conversion": False},
        )
        if isinstance(data, list):
            data = data[0] if data else None
        return self._decode_file(data, "hoa-don.pdf")

    def invoice_xml_zip(self, invoice_id: str) -> tuple[str, bytes]:
        data = self.post("/invoices/export-file-zip-xml", {"invoice": [invoice_id]})
        return self._decode_file(data, "hoa-don-xml.zip")

    def active_template(self) -> dict:
        data = self.get("/templates", [("limit", "100"), ("page", "1")])
        templates = data.get("templates") or []
        active = [t for t in templates if t.get("status") == "HOAT_DONG"]
        current = next((t for t in active if t.get("is_decree_new")), None)
        current = current or (active[-1] if active else None)
        if not current:
            raise IhoadonError("Tài khoản chưa có mẫu hóa đơn hoạt động")
        return current

    def create_draft(self, invoice: dict) -> dict:
        template = self.active_template()
        invoice = populate_vat_summary(invoice)
        invoice = {
            **invoice,
            "template_id": template.get("id"),
            "template_code": template.get("template_code"),
            "invoice_series": template.get("invoice_series"),
            "adjustment_type": "1",
        }
        # TT78 uses the /new API; the legacy endpoint rejects accounts migrated from TT32.
        endpoint = "/new/invoices" if template.get("is_decree_new") else "/invoices"
        payload = {
            key: value for key, value in invoice.items()
            if key not in {"other_id", "is_decree_new"}
        }
        data = self.post(endpoint, {"invoice": payload})
        created = data.get("invoice") if isinstance(data, dict) and data.get("invoice") else data
        if not isinstance(created, dict):
            created = {}
        return {
            "id": created.get("id"),
            "other_id": created.get("other_id") or invoice.get("other_id"),
            "status": created.get("status") or "GHI_TAM",
            "template_code": template.get("template_code"),
            "invoice_series": template.get("invoice_series"),
            "web_url": f"{self.base_url}/system/vat-invoice",
        }

    def update_draft(self, invoice_id: str, invoice: dict) -> dict:
        """Cập nhật hóa đơn đang ở trạng thái GHI_TAM (không bao giờ sửa HĐ đã cấp số/ký)."""
        existing = self.invoice_detail(invoice_id)
        if str(existing.get("status") or "") != "GHI_TAM":
            raise IhoadonError("Chỉ được cập nhật hóa đơn đang ở trạng thái GHI_TAM")
        template = self.active_template()
        invoice = populate_vat_summary(invoice)
        invoice = {
            **invoice,
            "template_id": existing.get("template_id") or template.get("id"),
            "template_code": existing.get("template_code") or template.get("template_code"),
            "invoice_series": existing.get("invoice_series") or template.get("invoice_series"),
            "adjustment_type": existing.get("adjustment_type") or "1",
        }
        endpoint = f"/new/invoices/{invoice_id}" if template.get("is_decree_new") else f"/invoices/{invoice_id}"
        payload = {
            key: value for key, value in invoice.items()
            if key not in {"other_id", "is_decree_new"}
        }
        data = self.put(endpoint, {"invoice": payload})
        updated = data.get("invoice") if isinstance(data, dict) and data.get("invoice") else data
        if not isinstance(updated, dict):
            updated = {}
        return {
            "id": updated.get("id") or invoice_id,
            "other_id": updated.get("other_id") or invoice.get("other_id"),
            "status": updated.get("status") or "GHI_TAM",
            "template_code": invoice.get("template_code"),
            "invoice_series": invoice.get("invoice_series"),
            "web_url": f"{self.base_url}/system/vat-invoice",
        }

    def reserve_for_sign(self, invoice_id: str, invoice: dict) -> dict:
        """Cấp số hóa đơn & lấy XML TT78 chưa ký (PUT /new/invoices/{id}?options[invoice_number]=1)."""
        existing = self.invoice_detail(invoice_id)
        if str(existing.get("status") or "") not in ("GHI_TAM", "GIU_SO"):
            raise IhoadonError("Chỉ được cấp số cho hóa đơn GHI_TAM hoặc GIU_SO")
        template = self.active_template()
        invoice = populate_vat_summary(invoice)
        invoice = {
            **invoice,
            "template_id": existing.get("template_id") or template.get("id"),
            "template_code": existing.get("template_code") or template.get("template_code"),
            "invoice_series": existing.get("invoice_series") or template.get("invoice_series"),
            "adjustment_type": existing.get("adjustment_type") or "1",
        }
        base_ep = f"/new/invoices/{invoice_id}" if template.get("is_decree_new") else f"/invoices/{invoice_id}"
        payload = {
            key: value for key, value in invoice.items()
            if key not in {"other_id", "is_decree_new", "template"}
        }
        data = self.put(f"{base_ep}?options[invoice_number]=1", {"invoice": payload})
        return data if isinstance(data, dict) else {}

    def export_signed_invoice(self, invoice_id: str, xml_string_b64: str) -> dict:
        """Gửi XML TT78 đã ký số CKS lên iHOADON để phát hành & nhận mã CQT."""
        if not (xml_string_b64 or "").strip():
            raise IhoadonError("Thiếu xml_string đã ký")
        data = self.post(
            "/invoices-export",
            {"invoice": {"id": invoice_id, "xml_string": xml_string_b64}},
        )
        return data if isinstance(data, dict) else {"status": "success"}

    def send_invoice_email(self, invoice_id: str, emails: str | list[str]) -> dict:
        """Gửi email hóa đơn điện tử cho khách hàng qua iHOADON API.

        emails: chuỗi các email phân cách bởi dấu chấm phẩy (;) hoặc danh sách các email.
        """
        if isinstance(emails, (list, set, tuple)):
            email_str = ";".join(str(e).strip() for e in emails if str(e).strip())
        else:
            email_str = str(emails).strip()
        if not email_str:
            raise IhoadonError("Chưa cung cấp địa chỉ email người nhận")
        payload = {
            "invoices": [
                {
                    "id": invoice_id,
                    "email": email_str,
                }
            ]
        }
        res = self.post("/invoices-send-mail", payload)
        return res or {"status": "success", "invoice_id": invoice_id, "emails": email_str}

    @staticmethod
    def _format_vn_date(raw_date: str) -> str:
        raw = str(raw_date or "").strip()[:10]
        if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
            yyyy, mm, dd = raw.split("-")
            return f"{dd}/{mm}/{yyyy}"
        return raw

    def create_adjustment_draft(
        self,
        origin_invoice_id: str,
        *,
        products: list[dict[str, Any]],
        destroy_reason: str,
        doc_relate_symbol: str = "",
        doc_relate_date: str = "",
        adjustment_form: str = "TANG_GIAM",
        adjustment_object: str = "HH_DV",
        note_view_on_invoice: str = "",
        extra: dict[str, Any] | None = None,
    ) -> dict:
        """Tạo bản nháp GHI_TAM cho hóa đơn điều chỉnh (adjustment_type='5') tham chiếu HĐ gốc DA_XUAT."""
        origin = self.invoice_detail(origin_invoice_id)
        if str(origin.get("status") or "") != "DA_XUAT":
            raise IhoadonError("Chỉ được lập hóa đơn điều chỉnh cho hóa đơn gốc đã phát hành (DA_XUAT)")

        template = self.active_template()
        inv_no = str(origin.get("invoice_number") or "").strip()
        tpl_code = str(origin.get("template_code") or template.get("template_code") or "1").strip()
        series = str(origin.get("invoice_series") or template.get("invoice_series") or "").strip()
        date_vn = self._format_vn_date(str(origin.get("invoice_date") or ""))
        note = note_view_on_invoice.strip() or (
            f"Hóa đơn này điều chỉnh cho hóa đơn số {inv_no}, mẫu số {tpl_code}, ký hiệu {series} ngày {date_vn}"
        )

        invoice: dict[str, Any] = {
            "origin_id": str(origin.get("id") or origin_invoice_id),
            "template_id": origin.get("template_id") or template.get("id"),
            "template_code": tpl_code,
            "invoice_series": series,
            "adjustment_type": "5",
            "adjustment_form": adjustment_form,
            "adjustment_object": adjustment_object,
            "destroy_reason": destroy_reason,
            "doc_relate_symbol": doc_relate_symbol,
            "doc_relate_date": doc_relate_date,
            "note_view_on_invoice": note,
            "customer_object_code": origin.get("customer_object_code") or "DOANH_NGHIEP",
            "customer_name": origin.get("customer_name") or origin.get("buyer_name") or "",
            "buyer_name": origin.get("buyer_name") or "",
            "buyer_tax_code": origin.get("buyer_tax_code") or "",
            "buyer_address": origin.get("buyer_address") or "",
            "buyer_email": origin.get("buyer_email") or "",
            "payment_method_name": origin.get("payment_method_name") or "CK",
            "payment_method_view_name": origin.get("payment_method_view_name") or origin.get("payment_method_name") or "CK",
            "currency_code": origin.get("currency_code") or "VND",
            "invoice_products": products,
        }
        if extra:
            invoice.update(extra)
        invoice = populate_vat_summary(invoice)
        if not invoice.get("total_payment_in_word"):
            invoice["total_payment_in_word"] = money.so_tien_bang_chu(invoice.get("total_payment") or 0) + "."
        endpoint = "/new/invoices" if template.get("is_decree_new") else "/invoices"
        payload = {
            key: value for key, value in invoice.items()
            if key not in {"other_id", "is_decree_new"}
        }
        data = self.post(endpoint, {"invoice": payload})
        created = data.get("invoice") if isinstance(data, dict) and data.get("invoice") else data
        if not isinstance(created, dict):
            created = {}
        return {
            "id": created.get("id"),
            "origin_id": invoice["origin_id"],
            "status": created.get("status") or "GHI_TAM",
            "adjustment_type": "5",
            "template_code": tpl_code,
            "invoice_series": series,
            "total_payment": invoice.get("total_payment"),
            "web_url": f"{self.base_url}/system/vat-invoice",
        }

    def list_invoice_reports(
        self,
        invoice_id: str = "",
        report_type: str = "",
        page: int = 1,
        limit: int = 30,
    ) -> dict:
        """Lấy danh sách biên bản xử lý hóa đơn (/invoice-reports)."""
        params: list[tuple[str, str]] = [("limit", str(limit)), ("page", str(page))]
        if invoice_id:
            params.extend([
                ("filter_groups[0][filters][0][key]", "invoice_id"),
                ("filter_groups[0][filters][0][value]", invoice_id),
                ("filter_groups[0][filters][0][operator]", "eq"),
            ])
        if report_type:
            params.extend([
                ("filter_groups[1][filters][0][key]", "type"),
                ("filter_groups[1][filters][0][value]", report_type),
                ("filter_groups[1][filters][0][operator]", "eq"),
            ])
        data = self.get("/invoice-reports", params)
        return data if isinstance(data, dict) else {"invoice_reports": [], "meta": {"total": 0}}

    def next_report_symbol(self, year: int | None = None, suffix: str = "BB-ĐCHĐ") -> str:
        """Sinh số ký hiệu biên bản kế tiếp theo mẫu NN/YYYY/BB-ĐCHĐ."""
        yr = year or datetime.now(timezone(timedelta(hours=7))).year
        data = self.list_invoice_reports(limit=100)
        max_seq = 0
        pattern = re.compile(rf"^(\d+)/{yr}/")
        for rep in data.get("invoice_reports") or []:
            sym = str(rep.get("doc_relate_symbol") or "").strip()
            m = pattern.match(sym)
            if m:
                max_seq = max(max_seq, int(m.group(1)))
        return f"{max_seq + 1:02d}/{yr}/{suffix}"

    @staticmethod
    def build_adjustment_report_payload(
        origin_invoice: dict[str, Any],
        *,
        doc_relate_symbol: str,
        doc_relate_date: str,
        adjustment_reason: str,
        adjustment_content_before: str,
        adjustment_content_after: str,
        buyer_surrogate_name: str = "",
        buyer_surrogate_position: str = "Giám đốc",
        seller_name: str = "CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT",
        seller_address: str = "161 Trường Chinh, Phường Tuy Hòa, Đắk Lắk",
        seller_tax_code: str = "4401053694",
        seller_surrogate_name: str = "Ngô Huỳnh Ngọc Khánh",
        seller_surrogate_position: str = "Tổng giám đốc",
        seller_mobile: str = "0972768491",
        buyer_mobile: str = "",
        email: str = "",
        report_type: str = "DIEU_CHINH",
        signature_status: str = "CHUA_KY",
    ) -> dict[str, Any]:
        """Tạo payload chuẩn cho API biên bản (/invoice-reports & export-report-false-invoice)."""
        inv_no = str(origin_invoice.get("invoice_number") or "").strip()
        buyer_org = str(origin_invoice.get("customer_name") or origin_invoice.get("buyer_name") or "").strip()
        buyer_email = email or str(origin_invoice.get("buyer_email") or "").strip()
        return {
            "invoice_report": {
                "invoice_id": str(origin_invoice.get("id") or ""),
                "type": report_type,
                "status": "HOAT_DONG",
                "signature_status": signature_status,
                "doc_relate_symbol": doc_relate_symbol,
                "doc_relate_date": doc_relate_date,
                "destroy_reason": adjustment_reason if report_type == "HUY" else None,
                "adjustment_reason": adjustment_reason if report_type != "HUY" else None,
                "adjustment_content_before": adjustment_content_before,
                "adjustment_content_after": adjustment_content_after,
                "email": buyer_email,
                "is_paper_report": False,
                "file_name": f"Bien_ban_{report_type}_{inv_no}.pdf",
                "json_data": {
                    "seller_name": seller_name,
                    "seller_address": seller_address,
                    "seller_tax_code": seller_tax_code,
                    "seller_mobile": seller_mobile,
                    "seller_surrogate_name": seller_surrogate_name,
                    "seller_surrogate_position": seller_surrogate_position,
                    "buyer_name": buyer_org,
                    "buyer_address": origin_invoice.get("buyer_address") or "",
                    "buyer_tax_code": origin_invoice.get("buyer_tax_code") or "",
                    "buyer_mobile": buyer_mobile,
                    "buyer_surrogate_name": buyer_surrogate_name,
                    "buyer_surrogate_position": buyer_surrogate_position,
                    "template_code": str(origin_invoice.get("template_code") or "1"),
                    "invoice_series": str(origin_invoice.get("invoice_series") or ""),
                    "invoice_date": str(origin_invoice.get("invoice_date") or ""),
                    "invoice_number": inv_no,
                    **({"seller_sign_name": seller_name} if signature_status == "NGUOI_BAN_KY" else {}),
                },
            }
        }

    def preview_invoice_report_pdf(self, report_payload: dict[str, Any]) -> tuple[str, bytes]:
        """Sinh file PDF biên bản chưa ký từ mẫu iHOADON để xem trước / ký số."""
        rep = report_payload.get("invoice_report") or {}
        rtype = str(rep.get("type") or "DIEU_CHINH").upper()
        endpoint_map = {
            "DIEU_CHINH": "/invoices/export-report-false-invoice",
            "THAY_THE": "/invoices/export-report-replacement-minutes-invoice",
            "HUY": "/invoices/export-report-cancel-invoice",
        }
        endpoint = endpoint_map.get(rtype)
        if not endpoint:
            raise IhoadonError(f"Loại biên bản không hợp lệ: {rtype}")
        data = self.post(endpoint, report_payload)
        inv = data.get("invoice") if isinstance(data, dict) else None
        return self._decode_file(inv, str(rep.get("file_name") or "Bien_ban.pdf"))

    def get_report_sign_coordinate(self, pdf_bytes: bytes, key: str = "11SignSeller11") -> dict:
        """Lấy tọa độ và trang đặt chữ ký số cho biên bản PDF (/public/helper/coordinate-token)."""
        b64 = base64.b64encode(pdf_bytes).decode("ascii")
        data = self.post("/public/helper/coordinate-token", {"key": key, "contentFile": b64})
        return data if isinstance(data, dict) else {}

    def get_invoice_report(self, report_id: str, include_file_content: bool = False) -> dict:
        """Lấy chi tiết 1 biên bản xử lý hóa đơn (/invoice-reports/{id})."""
        params = [("options[file_content]", "1")] if include_file_content else None
        data = self.get(f"/invoice-reports/{report_id}", params=params)
        if isinstance(data, dict) and isinstance(data.get("invoice_report"), dict):
            return data["invoice_report"]
        return data if isinstance(data, dict) else {}

    def create_invoice_report(self, report_payload: dict[str, Any]) -> dict:
        """Tạo biên bản xử lý hóa đơn trên iHOADON (POST /invoice-reports)."""
        data = self.post("/invoice-reports", report_payload)
        if isinstance(data, dict) and isinstance(data.get("invoice_report"), dict):
            return data["invoice_report"]
        return data if isinstance(data, dict) else {}

    def update_invoice_report(self, report_id: str, report_payload: dict[str, Any]) -> dict:
        """Cập nhật biên bản xử lý hóa đơn trên iHOADON (PUT /invoice-reports/{id})."""
        data = self.put(f"/invoice-reports/{report_id}", report_payload)
        if isinstance(data, dict) and isinstance(data.get("invoice_report"), dict):
            return data["invoice_report"]
        return data if isinstance(data, dict) else {}

    def send_invoice_report_email(self, report_id: str, emails: str | list[str]) -> dict:
        """Gửi email biên bản cho người mua ký số (/invoice-reports/send-email)."""
        if isinstance(emails, (list, set, tuple)):
            email_str = ";".join(str(e).strip() for e in emails if str(e).strip())
        else:
            email_str = str(emails).strip()
        if not email_str:
            raise IhoadonError("Chưa cung cấp địa chỉ email người nhận biên bản")
        res = self.post(
            "/invoice-reports/send-email",
            {"invoice_report": {"id": report_id, "email": email_str}},
        )
        return res or {"status": "success", "id": report_id, "email": email_str}

    def cancel_invoice_report(self, report_id: str) -> dict:
        """Hủy biên bản trên iHOADON (/invoice-reports/cancel)."""
        res = self.post("/invoice-reports/cancel", {"invoice_report": {"id": report_id}})
        return res or {"status": "success", "id": report_id}
