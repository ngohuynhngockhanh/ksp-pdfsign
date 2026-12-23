import base64
from types import SimpleNamespace

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import ihoadon, ihoadon_sync
from app.db import Base, IhoadonInvoice


def _settings():
    return SimpleNamespace(
        ihoadon_base_url="https://example.test",
        ihoadon_tax_code="4401053694",
        ihoadon_username="user",
        ihoadon_password="pass",
        ihoadon_timeout=10,
    )


class FakeResponse:
    status_code = 200

    def __init__(self, data):
        self._data = data

    def json(self):
        return {"status": "success", "code": "IWS001", "data": self._data}


class FakeHTTP:
    def __init__(self, existing_status: str = "GHI_TAM"):
        self.posted = []
        self.put_calls = []
        self.existing_status = existing_status

    def close(self):
        pass

    def post(self, url, json=None, headers=None):
        self.posted.append((url, json))
        if url.endswith("/api/login"):
            return FakeResponse({"access_token": "token", "account": {"name": "INUT"}})
        if url.endswith("/api/new/invoices"):
            return FakeResponse({"invoice": {"id": "draft-1", "status": "GHI_TAM"}})
        if url.endswith("/api/invoice-reports"):
            return FakeResponse({"invoice_report": {"id": "rep-1", "status": "HOAT_DONG"}})
        if url.endswith("/api/invoices/export-report-false-invoice"):
            return FakeResponse({
                "invoice": {
                    "file_name": "Bien_ban_DIEU_CHINH_46.pdf",
                    "file_content": base64.b64encode(b"%PDF-1.4\n%fake\n").decode("ascii"),
                }
            })
        if url.endswith("/api/invoice-reports/send-email"):
            return FakeResponse({})
        raise AssertionError(url)

    def put(self, url, json=None, headers=None):
        self.put_calls.append((url, json))
        if url.endswith("/api/new/invoices/draft-1"):
            return FakeResponse({"invoice": {"id": "draft-1", "status": "GHI_TAM"}})
        if url.endswith("/api/invoice-reports/rep-1"):
            return FakeResponse({"invoice_report": {"id": "rep-1", "status": "HOAT_DONG", "signature_status": "NGUOI_BAN_KY"}})
        raise AssertionError(url)

    def get(self, url, params=None, headers=None):
        params = dict(params or [])
        if url.endswith("/api/invoice-reports/rep-1"):
            return FakeResponse({"invoice_report": {
                "id": "rep-1",
                "status": "HOAT_DONG",
                "signature_status": "NGUOI_BAN_KY",
                "include_file": params.get("options[file_content]"),
            }})
        if url.endswith("/api/templates"):
            return FakeResponse({"templates": [{
                "id": "tpl-1", "template_code": "1", "invoice_series": "C26TPK",
                "status": "HOAT_DONG", "is_decree_new": True,
            }]})
        if url.endswith("/api/invoices/draft-1"):
            return FakeResponse({"invoice": {
                "id": "draft-1",
                "status": self.existing_status,
                "template_id": "tpl-1",
                "template_code": "1",
                "invoice_series": "C26TPK",
                "adjustment_type": "1",
            }})
        if url.endswith("/api/invoices/orig-46"):
            return FakeResponse({
                "invoice": {
                    "id": "orig-46",
                    "status": "DA_XUAT",
                    "template_id": "tpl-1",
                    "template_code": "1",
                    "invoice_series": "C26TPK",
                    "invoice_number": "46",
                    "invoice_date": "2026-10-05 10:20:08",
                    "customer_name": "CÔNG TY TNHH 99 BILLIARDS",
                    "buyer_name": "ĐỊA ĐIỂM KINH DOANH 08",
                    "buyer_tax_code": "0111188974",
                    "buyer_address": "Hà Nội",
                    "buyer_email": "99billiards.ads@gmail.com",
                    "payment_method_name": "CK",
                    "currency_code": "VND",
                    "customer_object_code": "DOANH_NGHIEP",
                }
            })
        if url.endswith("/api/invoice-reports"):
            return FakeResponse({
                "meta": {"total": 1},
                "invoice_reports": [{"id": "rep-old", "doc_relate_symbol": "01/2026/BB-ĐCHĐ"}],
            })
        if url.endswith("/api/invoices"):
            status = params.get("filter_groups[0][filters][0][value]", "")
            totals = {"": 238, "GHI_TAM": 3, "DA_XUAT": 22, "GIU_SO": 0}
            return FakeResponse({"meta": {"total": totals[status]}, "invoices": []})
        raise AssertionError(url)


def test_dashboard_counts():
    client = ihoadon.Client(_settings())
    client._http.close()
    client._http = FakeHTTP()
    result = client.dashboard()
    assert result["account_name"] == "INUT"
    assert result["total"] == 238
    assert result["draft"] == 3
    assert result["issued"] == 22


def test_create_draft_uses_current_template():
    client = ihoadon.Client(_settings())
    client._http.close()
    fake = FakeHTTP()
    client._http = fake
    result = client.create_draft({"other_id": "ksp-1", "invoice_products": []})
    assert result == {
        "id": "draft-1", "other_id": "ksp-1", "status": "GHI_TAM",
        "template_code": "1", "invoice_series": "C26TPK",
        "web_url": "https://example.test/system/vat-invoice",
    }
    assert fake.posted[-1][0].endswith("/api/new/invoices")
    assert "other_id" not in fake.posted[-1][1]["invoice"]


def test_populate_vat_summary_multi_rate_and_all_buckets():
    summary = ihoadon.populate_vat_summary({
        "invoice_products": [
            {"product_name": "Anten 4G", "quantity": 350, "price": 57000, "vat": "10", "amount": 19950000, "amount_vat": 1995000},
            {"product_name": "USB 4G", "quantity": 350, "price": 198200, "vat": "8", "amount": 69370000, "amount_vat": 5549600},
            {"product_name": "Data Logger", "quantity": 20, "price": 2850000, "vat": "8", "amount": 57000000, "amount_vat": 4560000},
            {"product_name": "Giao Lo", "quantity": 1, "price": 3333472, "vat": "8", "amount": 3333472, "amount_vat": 266678},
        ]
    })
    assert summary["amount"] == 149653472
    assert summary["total_amount_vat"] == 12371278
    assert summary["total_payment"] == 162024750
    assert summary["vat"] is None
    assert summary["total_amount_product_vat10"] == 19950000
    assert summary["amount_vat10"] == 1995000
    assert summary["amount_after_vat10"] == 21945000
    assert summary["total_amount_product_vat8"] == 129703472
    assert summary["amount_vat8"] == 10376278
    assert summary["amount_after_vat8"] == 140079750
    assert summary["amount_vat5"] is None
    assert summary["amount_vat_other"] is None
    assert summary["amount_vatx"] is None

    # Test 5%, 0%, KCT (-1), KKKNT (-2), and Other (7%) + auto-calc when amount_vat omitted
    mixed = ihoadon.populate_vat_summary({
        "amount_vat10": 999999,  # stale value must be cleared
        "invoice_products": [
            {"product_name": "Vat 5", "amount": 1000000, "vat": "5"},
            {"product_name": "Vat 0", "amount": 500000, "vat": "0"},
            {"product_name": "Phan mem", "amount": 2000000, "vat": "-1"},
            {"product_name": "Khong ke khai", "amount": 300000, "vat": "-2"},
            {"product_name": "Thue khac 7%", "amount": 1000000, "vat": "7"},
        ],
    })
    assert mixed["amount_vat10"] is None
    assert mixed["total_amount_product_vat5"] == 1000000
    assert mixed["amount_vat5"] == 50000
    assert mixed["amount_after_vat5"] == 1050000
    assert mixed["total_amount_product_vat0"] == 500000
    assert mixed["amount_vat0"] == 0
    assert mixed["total_amount_product_vatx"] == 2000000
    assert mixed["amount_vatx"] is None
    assert mixed["amount_after_vatx"] == 2000000
    assert mixed["total_amount_product_vat_kkknt"] == 300000
    assert mixed["amount_vat_kkknt"] is None
    assert mixed["total_amount_product_vat_other"] == 1000000
    assert mixed["amount_vat_other"] == 70000
    assert mixed["amount_after_vat_other"] == 1070000
    assert mixed["amount"] == 4800000
    assert mixed["total_amount_vat"] == 120000
    assert mixed["total_payment"] == 4920000


def test_update_draft_populates_vat_and_rejects_issued():
    client = ihoadon.Client(_settings())
    client._http.close()
    fake = FakeHTTP(existing_status="GHI_TAM")
    client._http = fake
    res = client.update_draft("draft-1", {
        "invoice_products": [
            {"product_name": "SP A", "quantity": 2, "price": 500000, "vat": "8", "amount": 1000000},
        ],
    })
    assert res["id"] == "draft-1"
    assert res["status"] == "GHI_TAM"
    assert fake.put_calls[-1][0].endswith("/api/new/invoices/draft-1")
    sent = fake.put_calls[-1][1]["invoice"]
    assert sent["vat"] == "8"
    assert sent["total_amount_product_vat8"] == 1000000
    assert sent["amount_vat8"] == 80000
    assert sent["amount_after_vat8"] == 1080000
    assert sent["total_payment"] == 1080000

    # Must refuse to touch DA_XUAT invoices
    client_issued = ihoadon.Client(_settings())
    client_issued._http.close()
    client_issued._http = FakeHTTP(existing_status="DA_XUAT")
    try:
        client_issued.update_draft("draft-1", {"invoice_products": []})
    except ihoadon.IhoadonError as exc:
        assert "GHI_TAM" in str(exc)
    else:
        raise AssertionError("Expected IhoadonError when updating DA_XUAT invoice")


def test_upsert_metadata_matches_external_id_case_insensitively():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    with SessionLocal() as db:
        payload_upper = {
            "id": "86EB9FBE-DC34-4A53-93DB-F05C6B8B1FCD",
            "invoice_number": "62",
            "invoice_series": "C26TPK",
            "invoice_date": "2026-12-02",
            "buyer_tax_code": "5500649200",
            "buyer_name": "CÔNG TY CỔ PHẦN KỸ THUẬT TỰ ĐỘNG HOÁ IOT",
            "total_payment": 34905600,
            "status": "DA_XUAT",
            "adjustment_type": "1",
            "updated_at": "2026-12-02 15:19:35.760",
        }
        row1, created1 = ihoadon_sync._upsert_metadata(db, payload_upper, {})
        db.commit()
        assert created1 is True
        assert row1.external_id == "86EB9FBE-DC34-4A53-93DB-F05C6B8B1FCD"

        payload_lower = {
            **payload_upper,
            "id": "86eb9fbe-dc34-4a53-93db-f05c6b8b1fcd",
            "updated_at": "2026-12-02T08:19:35.760000Z",
        }
        row2, created2 = ihoadon_sync._upsert_metadata(db, payload_lower, {})
        db.commit()
        assert created2 is False
        assert row2.id == row1.id
        assert row2.external_id == "86eb9fbe-dc34-4a53-93db-f05c6b8b1fcd"

        rows = db.scalars(select(IhoadonInvoice)).all()
        assert len(rows) == 1


def test_populate_vat_summary_supports_giam_adjustment():
    kct = ihoadon.populate_vat_summary({
        "adjustment_type": "5",
        "adjustment_form": "TANG_GIAM",
        "invoice_products": [{
            "product_name": "License phần mềm",
            "quantity": 5,
            "price": 1000000,
            "amount": 5000000,
            "vat": "-1",
            "adjustment_form": "GIAM",
        }],
    })
    assert kct["amount"] == -5000000
    assert kct["total_amount_product_vatx"] == -5000000
    assert kct["amount_after_vatx"] == -5000000
    assert kct["total_payment"] == -5000000
    assert kct["invoice_products"][0]["amount"] == 5000000

    vat8 = ihoadon.populate_vat_summary({
        "adjustment_type": "5",
        "invoice_products": [{
            "product_name": "Hàng A",
            "quantity": 1,
            "price": 1000000,
            "vat": "8",
            "adjustment_form": "GIAM",
        }],
    })
    assert vat8["amount"] == -1000000
    assert vat8["total_amount_vat"] == -80000
    assert vat8["amount_vat8"] == -80000
    assert vat8["total_payment"] == -1080000


def test_adjustment_draft_and_report_helpers():
    client = ihoadon.Client(_settings())
    client._http.close()
    fake = FakeHTTP()
    client._http = fake

    assert client.next_report_symbol(2026) == "02/2026/BB-ĐCHĐ"

    draft = client.create_adjustment_draft(
        "orig-46",
        products=[{
            "product_name": "License iNut",
            "unit_code": "goi",
            "unit_name": "Gói",
            "quantity": 5,
            "price": 1000000,
            "amount": 5000000,
            "vat": "-1",
            "adjustment_form": "GIAM",
        }],
        destroy_reason="Dừng dịch vụ cơ sở 08",
        doc_relate_symbol="02/2026/BB-ĐCHĐ",
        doc_relate_date="2026-12-22",
    )
    assert draft["status"] == "GHI_TAM"
    assert draft["total_payment"] == -5000000
    sent_inv = fake.posted[-1][1]["invoice"]
    assert sent_inv["origin_id"] == "orig-46"
    assert sent_inv["adjustment_type"] == "5"
    assert sent_inv["adjustment_form"] == "TANG_GIAM"
    assert sent_inv["adjustment_object"] == "HH_DV"
    assert sent_inv["note_view_on_invoice"] == (
        "Hóa đơn này điều chỉnh cho hóa đơn số 46, mẫu số 1, ký hiệu C26TPK ngày 05/10/2026"
    )

    origin = client.invoice_detail("orig-46")
    rep_payload = client.build_adjustment_report_payload(
        origin,
        doc_relate_symbol="02/2026/BB-ĐCHĐ",
        doc_relate_date="2026-12-22",
        adjustment_reason="Dừng dịch vụ cơ sở 08",
        adjustment_content_before="5 gói = 5.000.000 đ",
        adjustment_content_after="-5 gói = -5.000.000 đ",
    )
    fname, pdf_bytes = client.preview_invoice_report_pdf(rep_payload)
    assert fname == "Bien_ban_DIEU_CHINH_46.pdf"
    assert pdf_bytes.startswith(b"%PDF")

    created_rep = client.create_invoice_report(rep_payload)
    assert created_rep["id"] == "rep-1"
    fetched_rep = client.get_invoice_report("rep-1", include_file_content=True)
    assert fetched_rep["include_file"] == "1"
    signed_payload = client.build_adjustment_report_payload(
        origin,
        doc_relate_symbol="02/2026/BB-ĐCHĐ",
        doc_relate_date="2026-12-23",
        adjustment_reason="Dừng dịch vụ cơ sở 08",
        adjustment_content_before="5 gói = 5.000.000 đ",
        adjustment_content_after="-5 gói = -5.000.000 đ",
        signature_status="NGUOI_BAN_KY",
    )
    assert signed_payload["invoice_report"]["json_data"]["seller_sign_name"] == signed_payload["invoice_report"]["json_data"]["seller_name"]
    updated_rep = client.update_invoice_report("rep-1", signed_payload)
    assert updated_rep["signature_status"] == "NGUOI_BAN_KY"
    assert fake.put_calls[-1][0].endswith("/api/invoice-reports/rep-1")
    mail_res = client.send_invoice_report_email("rep-1", ["a@test.vn", "b@test.vn"])
    assert mail_res["status"] == "success"
    assert fake.posted[-1][1] == {"invoice_report": {"id": "rep-1", "email": "a@test.vn;b@test.vn"}}


def test_adjustment_cli_coordinate_and_cert_selection():
    import importlib.util
    from datetime import datetime
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "ihoadon_adjustment",
        Path(__file__).resolve().parent.parent.parent / "scripts" / "ihoadon_adjustment.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod._parse_coordinate_box("38;278;54;94") == (38.0, 26.0, 278.0, 98.0)
    assert mod._parse_coordinate_box("40;80") == (40.0, 60.0, 280.0, 132.0)

    certs = [
        SimpleNamespace(
            id="EXPIRED_LCS",
            subject="OID.0.9.2342.19200300.100.1.1=MST:4401053694, CN=CONG TY INUT",
            issuer="CN=LCS-CA G1",
            valid_to="2025-03-20T17:50:36",
        ),
        SimpleNamespace(
            id="ACTIVE_WINCA",
            subject="OID.0.9.2342.19200300.100.1.1=MST:4401053694, CN=CONG TY INUT",
            issuer="C=VN, O=WINGROUP, CN=WINCA",
            valid_to="2027-06-15T15:47:23",
        ),
    ]
    assert mod._pick_active_cert(certs, tax_code="4401053694", now=datetime(2026, 12, 23, 13, 0, 0)) == "ACTIVE_WINCA"
