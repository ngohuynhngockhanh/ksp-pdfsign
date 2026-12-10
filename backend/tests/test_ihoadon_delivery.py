from __future__ import annotations

import io
import zipfile

import pypdfium2 as pdfium
from weasyprint import HTML

from app import ihoadon_delivery


def _text(pdf: bytes) -> str:
    doc = pdfium.PdfDocument(pdf)
    return "\n".join(doc[i].get_textpage().get_text_bounded() for i in range(len(doc)))


def test_build_delivery_bundle_stamps_date_and_keeps_original():
    source = HTML(string="<h1>Hóa đơn nháp</h1><p>7.300.800 đồng</p>").write_pdf()

    bundle = ihoadon_delivery.build_delivery_bundle(
        source,
        expected_issue_date="2026-07-28",
        basename="hoa-don-nhap-baotoantech-2026-07-28",
    )

    assert bundle.pdf.startswith(b"%PDF")
    assert "BẢN NHÁP" in _text(bundle.pdf)
    assert "28/07/2026" in _text(bundle.pdf)
    with zipfile.ZipFile(io.BytesIO(bundle.zip_bytes)) as packed:
        assert packed.namelist() == [
            "hoa-don-nhap-baotoantech-2026-07-28.pdf",
            "hoa-don-nhap-baotoantech-2026-07-28-ihoadon-goc.pdf",
        ]
        assert packed.read(packed.namelist()[0]) == bundle.pdf
        assert packed.read(packed.namelist()[1]) == source


def test_build_delivery_bundle_rejects_invalid_input():
    try:
        ihoadon_delivery.build_delivery_bundle(
            b"not-a-pdf", expected_issue_date="28/07/2026", basename="draft"
        )
    except ValueError as exc:
        assert "PDF" in str(exc)
    else:
        raise AssertionError("invalid source must be rejected")


def test_delivery_endpoint_creates_share_and_zip(client, monkeypatch):
    login = client.post(
        "/api/login", json={"username": "admin", "password": "NhapHang123@"}
    )
    assert login.status_code == 200
    customer = client.post(
        "/api/customers",
        json={
            "name": "CÔNG TY BẢO TOÀN",
            "tax_code": "0314360282",
            "email": "baotoan@example.test",
        },
    ).json()
    source = HTML(string="<h1>Hóa đơn iHOADON</h1><p>7.300.800 đồng</p>").write_pdf()
    calls = []

    class FakeIhoadon:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def create_draft(self, invoice):
            calls.append(invoice)
            return {
                "id": "draft-baotoan-1",
                "status": "GHI_TAM",
                "template_code": "1",
                "invoice_series": "C26TPK",
                "web_url": "https://example.test/system/vat-invoice",
            }

        def invoice_pdf(self, invoice_id):
            assert invoice_id == "draft-baotoan-1"
            return "ihoadon-draft.pdf", source

    from app import inv_api

    monkeypatch.setattr(inv_api, "_ihoadon_client", lambda _settings: FakeIhoadon())
    response = client.post(
        "/api/inv/ihoadon/drafts/deliver",
        json={
            "customer_name": "CÔNG TY BẢO TOÀN",
            "buyer_tax_code": "0314360282",
            "buyer_email": "baotoan@example.test",
            "buyer_address": "TP.HCM",
            "payment_method_name": "TM/CK",
            "note": "",
            "expected_issue_date": "2026-07-28",
            "share_days": 7,
            "lines": [
                {
                    "ten": "iNut Smartcity - Data Logger",
                    "dvt": "Bộ",
                    "so_luong": 2,
                    "don_gia": 3_380_000,
                    "thanh_tien": 6_760_000,
                    "vat_name": "8%",
                    "tien_thue": 540_800,
                    "is_dich_vu": False,
                }
            ],
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["draft_id"] == "draft-baotoan-1"
    assert result["status"] == "GHI_TAM"
    assert result["document_id"] > 0
    assert result["customer_id"] == customer["id"]
    assert result["share_url"].endswith(result["share_token"])
    assert "28/07/2026" in calls[0]["note"]
    assert calls[0]["invoice_products"][0]["quantity"] == 2
    assert calls[0]["total_payment_in_word"] == (
        "Bảy triệu ba trăm nghìn tám trăm đồng chẵn"
    )

    share_path = "/api/share/" + result["share_token"] + "/download"
    shared = client.get(share_path)
    assert shared.status_code == 200
    assert "BẢN NHÁP" in _text(shared.content)
    packed = client.get(result["zip_url"])
    assert packed.status_code == 200
    with zipfile.ZipFile(io.BytesIO(packed.content)) as archive:
        assert len(archive.namelist()) == 2


def test_draft_rejects_incomplete_company_information(client, monkeypatch):
    login = client.post(
        "/api/login", json={"username": "admin", "password": "NhapHang123@"}
    )
    assert login.status_code == 200

    response = client.post(
        "/api/inv/ihoadon/drafts",
        json={
            "customer_name": "CÔNG TY TNHH PYMID",
            "buyer_tax_code": "0313610275",
            "buyer_address": "",
            "lines": [{"ten": "Camera", "dvt": "Cái", "so_luong": 1, "don_gia": 501000}],
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Chưa nhập địa chỉ bên mua"


def test_sync_ihoadon_draft_to_crm_is_idempotent_and_preserves_share(client, monkeypatch):
    login = client.post(
        "/api/login", json={"username": "admin", "password": "NhapHang123@"}
    )
    assert login.status_code == 200
    source = HTML(string="""
        <h1>CÔNG TY TNHH PYMID</h1>
        <p>0313610275</p>
        <p>234/48 Lê Đức Thọ, Phường An Nhơn, Thành phố Hồ Chí Minh</p>
        <p>Bốn triệu ba trăm hai mươi mốt nghìn không trăm tám mươi đồng chẵn</p>
    """).write_pdf()

    class FakeIhoadon:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def invoice_detail(self, invoice_id):
            assert invoice_id == "pymid-draft-1"
            return {
                "id": invoice_id,
                "status": "GHI_TAM",
                "customer_name": "CÔNG TY TNHH PYMID",
                "buyer_tax_code": "0313610275",
                "buyer_email": "pymid@example.test",
                "buyer_address": "234/48 Lê Đức Thọ, Phường An Nhơn, Thành phố Hồ Chí Minh",
                "total_payment": 4_321_080,
                "total_payment_in_word": "Bốn triệu ba trăm hai mươi mốt nghìn không trăm tám mươi đồng chẵn",
            }

        def invoice_pdf(self, invoice_id):
            assert invoice_id == "pymid-draft-1"
            return "hoa-don-nhap-pymid.pdf", source

    from app import inv_api

    monkeypatch.setattr(inv_api, "_ihoadon_client", lambda _settings: FakeIhoadon())

    first = client.post("/api/inv/ihoadon/drafts/pymid-draft-1/sync-to-crm")
    assert first.status_code == 200, first.text
    second = client.post("/api/inv/ihoadon/drafts/pymid-draft-1/sync-to-crm")
    assert second.status_code == 200, second.text

    assert second.json()["document_id"] == first.json()["document_id"]
    assert second.json()["share_url"] == first.json()["share_url"]
    assert second.json()["customer_id"] == first.json()["customer_id"]
    assert second.json()["checks"] == {
        "customer_name": True,
        "buyer_tax_code": True,
        "buyer_address": True,
        "total_payment_in_word": True,
    }

    shared = client.get(first.json()["share_url"].split("/s/")[-1].join(["/api/share/", "/download"]))
    assert shared.status_code == 200
    assert "234/48 Lê Đức Thọ" in _text(shared.content)


def test_create_and_update_ihoadon_draft_populates_vat_buckets(client, monkeypatch):
    login = client.post(
        "/api/login", json={"username": "admin", "password": "NhapHang123@"}
    )
    assert login.status_code == 200

    created_payloads = []
    updated_payloads = []

    class FakeIhoadon:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def create_draft(self, invoice):
            created_payloads.append(invoice)
            return {
                "id": "draft-multi-1",
                "status": "GHI_TAM",
                "template_code": "1",
                "invoice_series": "C26TPK",
                "web_url": "https://example.test/system/vat-invoice",
            }

        def update_draft(self, invoice_id, invoice):
            if invoice_id == "issued-1":
                from app import ihoadon as ihd_mod
                raise ihd_mod.IhoadonError("Chỉ được cập nhật hóa đơn đang ở trạng thái GHI_TAM")
            updated_payloads.append((invoice_id, invoice))
            return {
                "id": invoice_id,
                "status": "GHI_TAM",
                "template_code": "1",
                "invoice_series": "C26TPK",
                "web_url": "https://example.test/system/vat-invoice",
            }

    from app import inv_api
    monkeypatch.setattr(inv_api, "_ihoadon_client", lambda _settings: FakeIhoadon())

    # 1. Create multi-VAT draft (10% + 8%, with tien_thue omitted on line 2 to verify auto-calc)
    res = client.post(
        "/api/inv/ihoadon/drafts",
        json={
            "customer_name": "CÔNG TY TÂN THANH PHƯƠNG",
            "buyer_tax_code": "2800817718",
            "buyer_address": "Thanh Hóa",
            "lines": [
                {"ten": "Ăng ten 4G", "dvt": "Cái", "so_luong": 350, "don_gia": 57000, "thanh_tien": 19950000, "vat_name": "10%", "tien_thue": 1995000},
                {"ten": "USB 4G", "dvt": "Cái", "so_luong": 350, "don_gia": 198200, "thanh_tien": 69370000, "vat_name": "8%"},
            ],
        },
    )
    assert res.status_code == 200, res.text
    sent = created_payloads[0]
    assert sent["amount"] == 89320000
    assert sent["total_amount_product_vat10"] == 19950000
    assert sent["amount_vat10"] == 1995000
    assert sent["amount_after_vat10"] == 21945000
    assert sent["total_amount_product_vat8"] == 69370000
    assert sent["amount_vat8"] == 5549600
    assert sent["amount_after_vat8"] == 74919600
    assert sent["amount_vat5"] is None
    assert sent["amount_vat_other"] is None
    assert sent["total_amount_vat"] == 7544600
    assert sent["total_payment"] == 96864600
    assert sent["vat"] is None

    # 2. Update GHI_TAM draft
    upd = client.put(
        "/api/inv/ihoadon/drafts/draft-multi-1",
        json={
            "customer_name": "CÔNG TY TÂN THANH PHƯƠNG",
            "buyer_tax_code": "2800817718",
            "buyer_address": "Thanh Hóa",
            "lines": [
                {"ten": "Phần mềm", "dvt": "Gói", "so_luong": 1, "don_gia": 1000000, "thanh_tien": 1000000, "vat_name": "Không chịu thuế"},
                {"ten": "Hàng giảm thuế", "dvt": "Cái", "so_luong": 1, "don_gia": 1000000, "thanh_tien": 1000000, "vat_name": "10%x70%"},
            ],
        },
    )
    assert upd.status_code == 200, upd.text
    upd_id, upd_sent = updated_payloads[0]
    assert upd_id == "draft-multi-1"
    assert upd_sent["total_amount_product_vatx"] == 1000000
    assert upd_sent["amount_vatx"] is None
    assert upd_sent["total_amount_product_vat_other"] == 1000000
    assert upd_sent["amount_vat_other"] == 70000
    assert upd_sent["amount_vat8"] is None
    assert upd_sent["amount_vat10"] is None
    assert upd_sent["total_payment"] == 2070000

    # 3. Updating non-GHI_TAM invoice returns 409
    bad = client.put(
        "/api/inv/ihoadon/drafts/issued-1",
        json={
            "customer_name": "CÔNG TY TÂN THANH PHƯƠNG",
            "buyer_tax_code": "2800817718",
            "buyer_address": "Thanh Hóa",
            "lines": [{"ten": "SP", "dvt": "Cái", "so_luong": 1, "don_gia": 100000, "vat_name": "8%"}],
        },
    )
    assert bad.status_code == 409
