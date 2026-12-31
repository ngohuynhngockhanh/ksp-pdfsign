from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from weasyprint import HTML

from app import ihoadon, ihoadon_sign, token_backend
from app.schemas import CertInfo


def _make_test_key_and_cert():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "VN"),
        x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, "Phú Yên"),
        x509.NameAttribute(NameOID.COMMON_NAME, "CONG TY CP DAU TU VA PHAT TRIEN CONG NGHE INUT"),
        x509.NameAttribute(NameOID.USER_ID, "MST:4401053694"),
    ])
    issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "VN"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "WINGROUP"),
        x509.NameAttribute(NameOID.COMMON_NAME, "WINCA"),
    ])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(0x540116541CB8FB02E1F2B9EC34486DDF)
        .not_valid_before(now - timedelta(days=30))
        .not_valid_after(now + timedelta(days=365))
        .sign(key, hashes.SHA256())
    )
    der = cert.public_bytes(serialization.Encoding.DER)
    return key, cert, der


def _sample_unsigned_xml(inv_date: str = "2026-12-10", total: int = 162024750) -> bytes:
    return (
        f'<HDon><DLHDon Id="InvoiceData">'
        f"<TTChung><PBan>2.1.0</PBan><SHDon>63</SHDon><NLap>{inv_date}</NLap></TTChung>"
        f"<NDHDon><NBan><MST>4401053694</MST></NBan>"
        f"<NMua><MST>2800817718</MST></NMua>"
        f"<DSHHDVu>"
        f"<HHDVu><STT>1</STT><THHDVu>Ăng ten 4G</THHDVu><ThTien>19950000</ThTien><TSuat>10%</TSuat></HHDVu>"
        f"<HHDVu><STT>2</STT><THHDVu>USB 4G</THHDVu><ThTien>129703472</ThTien><TSuat>8%</TSuat></HHDVu>"
        f"</DSHHDVu>"
        f"<TToan><THTTLTSuat>"
        f"<LTSuat><TSuat>10%</TSuat><ThTien>19950000</ThTien><TThue>1995000</TThue></LTSuat>"
        f"<LTSuat><TSuat>8%</TSuat><ThTien>129703472</ThTien><TThue>10376278</TThue></LTSuat>"
        f"</THTTLTSuat>"
        f"<TgTCThue>149653472</TgTCThue><TgTThue>12371278</TgTThue><TgTTTBSo>{total}</TgTTTBSo>"
        f"</TToan></NDHDon></DLHDon><DSCKS><NBan/><NMua/></DSCKS></HDon>"
    ).encode("utf-8")


def _sample_draft_detail(missing_vat_buckets: bool = False) -> dict:
    detail = ihoadon.populate_vat_summary({
        "id": "draft-ttp-1",
        "status": "GHI_TAM",
        "template_id": "tpl-1",
        "template_code": "1",
        "invoice_series": "C26TPK",
        "customer_name": "CÔNG TY TÂN THANH PHƯƠNG",
        "buyer_tax_code": "2800817718",
        "buyer_address": "Số 28 Cao Thắng, Thanh Hóa",
        "total_payment_in_word": "Một trăm sáu mươi hai triệu không trăm hai mươi bốn nghìn bảy trăm năm mươi đồng chẵn",
        "invoice_products": [
            {
                "product_name": "Ăng ten 4G/LTE mã NW1111-1293",
                "unit_name": "Cái",
                "quantity": 350,
                "price": 57000,
                "vat": "10",
                "amount": 19950000,
                "amount_vat": 1995000,
                "amount_after_vat": 21945000,
            },
            {
                "product_name": "Mạch USB 4G Dongle LTE CAT 1",
                "unit_name": "Cái",
                "quantity": 1,
                "price": 129703472,
                "vat": "8",
                "amount": 129703472,
                "amount_vat": 10376278,
                "amount_after_vat": 140079750,
            },
        ],
    })
    if missing_vat_buckets:
        detail["amount_vat8"] = None
        detail["amount_vat10"] = None
    return detail


def _sample_pdf(include_all_lines: bool = True) -> bytes:
    line2 = (
        "<p>2 Mạch USB 4G Dongle LTE CAT 1 Cái 1 129.703.472 129.703.472 8 10.376.278 140.079.750</p>"
        if include_all_lines
        else ""
    )
    html = f"""
    <html><body>
      <p>CÔNG TY TÂN THANH PHƯƠNG</p>
      <p>2800817718</p>
      <p>Số 28 Cao Thắng, Thanh Hóa</p>
      <p>1 Ăng ten 4G/LTE mã NW1111-1293 Cái 350 57.000 19.950.000 10 1.995.000 21.945.000</p>
      {line2}
      <p>Tổng cộng tiền thanh toán 162.024.750</p>
      <p>Một trăm sáu mươi hai triệu không trăm hai mươi bốn nghìn bảy trăm năm mươi đồng chẵn</p>
    </body></html>
    """
    return HTML(string=html).write_pdf()


def test_sign_and_verify_tt78_xml_roundtrip_and_tamper_detection():
    key, _cert, cert_der = _make_test_key_and_cert()

    def sign_fn(data: bytes) -> bytes:
        return key.sign(data, padding.PKCS1v15(), hashes.SHA256())

    signed = ihoadon_sign.sign_tt78_xml(
        _sample_unsigned_xml(),
        cert_der,
        sign_fn,
        signing_time_iso="2026-12-10T16:40:00",
    )
    verified = ihoadon_sign.verify_tt78_xml_signature(signed)
    assert verified["valid"] is True
    assert verified["issuer_cn"] == "WINCA"
    assert verified["cert_serial"] == "540116541CB8FB02E1F2B9EC34486DDF"

    # Tampering with invoice total must fail verification
    tampered = signed.replace(b"162024750", b"162024751")
    with pytest.raises(ihoadon_sign.IhoadonSignError, match="InvoiceData"):
        ihoadon_sign.verify_tt78_xml_signature(tampered)


def test_verify_unsigned_tt78_xml_checks_date_and_tax_buckets():
    detail = _sample_draft_detail()
    res = ihoadon_sign.verify_unsigned_tt78_xml(_sample_unsigned_xml("2026-12-10"), detail, "2026-12-10")
    assert res["invoice_number"] == "63"
    assert res["total_payment"] == 162024750
    assert len(res["tax_summary"]) == 2

    with pytest.raises(ihoadon_sign.IhoadonSignError, match="Ngày lập"):
        ihoadon_sign.verify_unsigned_tt78_xml(_sample_unsigned_xml("2026-12-09"), detail, "2026-12-10")


def test_preflight_blocks_missing_vat_buckets_and_incomplete_pdf(monkeypatch):
    key, _cert, cert_der = _make_test_key_and_cert()
    settings = SimpleNamespace(
        agent_default_ip="192.168.1.12",
        agent_admin_password="pw",
        token_pin="12345678",
        ihoadon_tax_code="4401053694",
    )

    monkeypatch.setattr(
        token_backend,
        "list_certs",
        lambda *_a, **_kw: [
            CertInfo(
                id="CERT1",
                subject="OID.0.9.2342.19200300.100.1.1=MST:4401053694, CN=INUT",
                issuer="CN=WINCA",
                serial="540116541CB8FB02E1F2B9EC34486DDF",
                valid_from="2024-04-27T00:00:00",
                valid_to="2028-06-15T00:00:00",
            )
        ],
    )

    class FakeClient:
        base_url = "https://ihoadon.com.vn"

        def __init__(self, detail, pdf_bytes, latest_date="2026-12-02 15:19:30"):
            self._detail = detail
            self._pdf = pdf_bytes
            self._latest_date = latest_date

        def login(self):
            return {"account": {"tax_code": "4401053694", "cert_serial": "540116541CB8FB02E1F2B9EC34486DDF"}}

        def invoice_detail(self, _iid):
            return self._detail

        def invoice_pdf(self, _iid):
            return "draft.pdf", self._pdf

        def issued_page(self, **_kw):
            return {"invoices": [{"invoice_number": "62", "invoice_date": self._latest_date}]}

    # 1. Missing VAT buckets must fail preflight!
    bad_vat = ihoadon_sign.preflight_check_draft(
        FakeClient(_sample_draft_detail(missing_vat_buckets=True), _sample_pdf(True)),
        "draft-ttp-1",
        settings,
        now_vn=datetime(2026, 12, 10, 16, 40, 0, tzinfo=ihoadon_sign.VN_TZ),
    )
    assert bad_vat["ok"] is False
    assert bad_vat["checks"]["vat_buckets"]["ok"] is False

    # 2. Missing line in PDF must fail preflight!
    bad_pdf = ihoadon_sign.preflight_check_draft(
        FakeClient(_sample_draft_detail(False), _sample_pdf(False)),
        "draft-ttp-1",
        settings,
        now_vn=datetime(2026, 12, 10, 16, 40, 0, tzinfo=ihoadon_sign.VN_TZ),
    )
    assert bad_pdf["ok"] is False
    assert bad_pdf["checks"]["pdf_verification"]["ok"] is False

    # 3. Date earlier than latest issued invoice must fail preflight!
    bad_date = ihoadon_sign.preflight_check_draft(
        FakeClient(_sample_draft_detail(False), _sample_pdf(True), latest_date="2026-12-11 09:00:00"),
        "draft-ttp-1",
        settings,
        now_vn=datetime(2026, 12, 10, 16, 40, 0, tzinfo=ihoadon_sign.VN_TZ),
    )
    assert bad_date["ok"] is False
    assert bad_date["checks"]["signing_date"]["ok"] is False


def test_sign_and_issue_draft_dry_run_and_live_mock_flow(monkeypatch):
    key, _cert, cert_der = _make_test_key_and_cert()
    settings = SimpleNamespace(
        agent_default_ip="192.168.1.12",
        agent_admin_password="pw",
        token_pin="12345678",
        ihoadon_tax_code="4401053694",
    )

    monkeypatch.setattr(
        token_backend,
        "list_certs",
        lambda *_a, **_kw: [
            CertInfo(
                id="CERT1",
                subject="OID.0.9.2342.19200300.100.1.1=MST:4401053694, CN=INUT",
                issuer="CN=WINCA",
                serial="540116541CB8FB02E1F2B9EC34486DDF",
                valid_from="2024-04-27T00:00:00",
                valid_to="2028-06-15T00:00:00",
            )
        ],
    )
    monkeypatch.setattr(token_backend, "get_cert_chain", lambda *_a, **_kw: [cert_der])
    monkeypatch.setattr(
        token_backend,
        "sign_raw",
        lambda _s, _ag, _cid, data, _alg: key.sign(data, padding.PKCS1v15(), hashes.SHA256()),
    )

    today_iso = datetime.now(ihoadon_sign.VN_TZ).strftime("%Y-%m-%d")
    today_ts = datetime.now(ihoadon_sign.VN_TZ).strftime("%Y-%m-%d %H:%M:%S")

    class FakeClient:
        base_url = "https://ihoadon.com.vn"

        def __init__(self):
            self.reserved_called = False
            self.exported_xml = None
            self.issued = False

        def login(self):
            return {"account": {"tax_code": "4401053694", "cert_serial": "540116541CB8FB02E1F2B9EC34486DDF"}}

        def invoice_detail(self, _iid):
            d = _sample_draft_detail(False)
            if self.issued:
                d = {
                    **d,
                    "status": "DA_XUAT",
                    "invoice_number": "63",
                    "invoice_date": today_ts,
                    "tax_authority_code": "00MOCKCQT123",
                    "verify_code": "VERIFY63",
                }
            return d

        def invoice_pdf(self, _iid):
            return "draft.pdf", _sample_pdf(True)

        def issued_page(self, **_kw):
            return {"invoices": [{"invoice_number": "62", "invoice_date": "2026-12-02 15:19:30"}]}

        def reserve_for_sign(self, _iid, payload):
            self.reserved_called = True
            assert payload["issuer_name"] == "WINCA"
            assert payload["invoice_date"].startswith(today_iso)
            return {
                "invoice_number": "63",
                "invoice_date": today_ts,
                "invoice_sign_date": today_ts,
                "is_new_xml": True,
                "xml_string": base64.b64encode(_sample_unsigned_xml(today_iso)).decode("ascii"),
            }

        def export_signed_invoice(self, _iid, xml_b64):
            self.exported_xml = base64.b64decode(xml_b64)
            # Verify the exported XML signature is cryptographically valid!
            assert ihoadon_sign.verify_tt78_xml_signature(self.exported_xml)["valid"] is True
            self.issued = True
            return {"status": "success"}

    # 1. dry_run=True must NOT call reserve_for_sign or export_signed_invoice!
    fake = FakeClient()
    dry = ihoadon_sign.sign_and_issue_draft(fake, "draft-ttp-1", settings, dry_run=True)
    assert dry["dry_run"] is True
    assert dry["ready_to_issue"] is True
    assert dry["token_self_test"]["valid"] is True
    assert fake.reserved_called is False
    assert fake.exported_xml is None

    # 2. dry_run=False performs full reserve -> sign -> verify -> export -> DA_XUAT
    live = ihoadon_sign.sign_and_issue_draft(fake, "draft-ttp-1", settings, dry_run=False)
    assert live["dry_run"] is False
    assert live["issued"] is True
    assert live["status"] == "DA_XUAT"
    assert live["invoice_number"] == "63"
    assert live["tax_authority_code"] == "00MOCKCQT123"
    assert live["post_pdf_check"]["ok"] is True


def test_sign_endpoint_requires_explicit_confirm(client):
    login = client.post("/api/login", json={"username": "admin", "password": "NhapHang123@"})
    assert login.status_code == 200
    res = client.post(
        "/api/inv/ihoadon/drafts/draft-1/sign",
        json={"dry_run": False, "confirm": False},
    )
    assert res.status_code == 400
    assert "confirm=true" in res.json()["detail"]


def _sample_individual_kct_detail(buyer_id_card: str | None = "046170009832") -> dict:
    return ihoadon.populate_vat_summary({
        "id": "draft-ca-nhan-1",
        "status": "GHI_TAM",
        "template_id": "tpl-1",
        "template_code": "1",
        "invoice_series": "C26TPK",
        "customer_object_code": "CA_NHAN",
        "customer_name": None,
        "buyer_tax_code": None,
        "buyer_name": "Lê Thị Bích Lệ",
        "buyer_id_card": buyer_id_card,
        "buyer_address": "Khu phố 2, Phường Nam Đông Hà, Tỉnh Quảng Trị",
        "total_payment_in_word": "Chín triệu đồng chẵn",
        "invoice_products": [
            {
                "product_name": "iNut Manager Prime v2: License Phần mềm iNut HLS và MP4",
                "unit_name": "Gói",
                "quantity": 8,
                "price": 1000000,
                "vat": "-1",
                "amount": 8000000,
                "amount_vat": None,
                "amount_after_vat": 8000000,
            },
            {
                "product_name": "iNut Manager Prime v2: License Phần mềm iNut quản trị camera tại biên",
                "unit_name": "Gói",
                "quantity": 1,
                "price": 1000000,
                "vat": "-1",
                "amount": 1000000,
                "amount_vat": None,
                "amount_after_vat": 1000000,
            },
        ],
    })


def _sample_individual_kct_pdf() -> bytes:
    html = """
    <html><body>
      <p>Lê Thị Bích Lệ</p>
      <p>Khu phố 2, Phường Nam Đông Hà, Tỉnh Quảng Trị</p>
      <p>1 iNut Manager Prime v2: License Phần mềm iNut HLS và MP4 Gói 8 1.000.000 8.000.000 - 8.000.000</p>
      <p>2 iNut Manager Prime v2: License Phần mềm iNut quản trị camera tại biên Gói 1 1.000.000 1.000.000 - 1.000.000</p>
      <p>Tổng cộng tiền thanh toán 9.000.000</p>
      <p>Chín triệu đồng chẵn</p>
    </body></html>
    """
    return HTML(string=html).write_pdf()


def _sample_individual_kct_xml(inv_date: str, cccd: str = "046170009832") -> bytes:
    cccd_xml = f"<CCCDan>{cccd}</CCCDan>" if cccd else ""
    return (
        f'<HDon><DLHDon Id="InvoiceData">'
        f"<TTChung><PBan>2.1.0</PBan><SHDon>64</SHDon><NLap>{inv_date}</NLap></TTChung>"
        f"<NDHDon><NBan><MST>4401053694</MST></NBan>"
        f"<NMua><HVTNMHang>Lê Thị Bích Lệ</HVTNMHang>{cccd_xml}"
        f"<DChi>Khu phố 2, Phường Nam Đông Hà, Tỉnh Quảng Trị</DChi></NMua>"
        f"<DSHHDVu>"
        f"<HHDVu><STT>1</STT><THHDVu>iNut Manager Prime v2</THHDVu><ThTien>8000000</ThTien><TSuat>KCT</TSuat></HHDVu>"
        f"<HHDVu><STT>2</STT><THHDVu>iNut Manager Prime v2 bien</THHDVu><ThTien>1000000</ThTien><TSuat>KCT</TSuat></HHDVu>"
        f"</DSHHDVu>"
        f"<TToan><THTTLTSuat><LTSuat><TSuat>KCT</TSuat><ThTien>9000000</ThTien><TThue>0</TThue></LTSuat></THTTLTSuat>"
        f"<TgTCThue>9000000</TgTCThue><TgTThue>0</TgTThue><TgTTTBSo>9000000</TgTTTBSo>"
        f"</TToan></NDHDon></DLHDon><DSCKS><NBan/><NMua/></DSCKS></HDon>"
    ).encode("utf-8")


def test_individual_ca_nhan_cccd_preflight_xml_and_issue(monkeypatch):
    key, _cert, cert_der = _make_test_key_and_cert()
    settings = SimpleNamespace(
        agent_default_ip="192.168.1.12",
        agent_admin_password="pw",
        token_pin="12345678",
        ihoadon_tax_code="4401053694",
    )
    monkeypatch.setattr(
        token_backend,
        "list_certs",
        lambda *_a, **_kw: [
            CertInfo(
                id="CERT1",
                subject="OID.0.9.2342.19200300.100.1.1=MST:4401053694, CN=INUT",
                issuer="CN=WINCA",
                serial="540116541CB8FB02E1F2B9EC34486DDF",
                valid_from="2024-04-27T00:00:00",
                valid_to="2028-06-15T00:00:00",
            )
        ],
    )
    monkeypatch.setattr(token_backend, "get_cert_chain", lambda *_a, **_kw: [cert_der])
    monkeypatch.setattr(
        token_backend,
        "sign_raw",
        lambda _s, _ag, _cid, data, _alg: key.sign(data, padding.PKCS1v15(), hashes.SHA256()),
    )

    today_iso = datetime.now(ihoadon_sign.VN_TZ).strftime("%Y-%m-%d")
    today_ts = datetime.now(ihoadon_sign.VN_TZ).strftime("%Y-%m-%d %H:%M:%S")
    pdf_bytes = _sample_individual_kct_pdf()

    class FakeIndividualClient:
        base_url = "https://ihoadon.com.vn"

        def __init__(self, buyer_id_card: str | None = "046170009832"):
            self.buyer_id_card = buyer_id_card
            self.issued = False
            self.reserved_payload = None

        def login(self):
            return {"account": {"tax_code": "4401053694", "cert_serial": "540116541CB8FB02E1F2B9EC34486DDF"}}

        def invoice_detail(self, _iid):
            d = _sample_individual_kct_detail(self.buyer_id_card)
            if self.issued:
                d = {
                    **d,
                    "status": "DA_XUAT",
                    "invoice_number": "64",
                    "invoice_date": today_ts,
                    "tax_authority_code": "00MOCKCQT64",
                    "verify_code": "VERIFY64",
                }
            return d

        def invoice_pdf(self, _iid):
            return "draft.pdf", pdf_bytes

        def issued_page(self, **_kw):
            return {"invoices": [{"invoice_number": "63", "invoice_date": "2026-12-10 16:57:26"}]}

        def reserve_for_sign(self, _iid, payload):
            self.reserved_payload = payload
            return {
                "invoice_number": "64",
                "invoice_date": today_ts,
                "invoice_sign_date": today_ts,
                "is_new_xml": True,
                "xml_string": base64.b64encode(_sample_individual_kct_xml(today_iso)).decode("ascii"),
            }

        def export_signed_invoice(self, _iid, xml_b64):
            signed_xml = base64.b64decode(xml_b64)
            assert ihoadon_sign.verify_tt78_xml_signature(signed_xml)["valid"] is True
            self.issued = True
            return {"status": "success"}

    # Missing buyer_id_card must fail preflight for CA_NHAN
    bad_pf = ihoadon_sign.preflight_check_draft(FakeIndividualClient(buyer_id_card=None), "draft-ca-nhan-1", settings)
    assert bad_pf["ok"] is False
    assert "buyer_id_card" in bad_pf["checks"]["buyer_fields"]["missing"]

    # XML verification must reject missing or mismatched <CCCDan>
    detail = _sample_individual_kct_detail()
    with pytest.raises(ihoadon_sign.IhoadonSignError, match="CCCDan"):
        ihoadon_sign.verify_unsigned_tt78_xml(_sample_individual_kct_xml(today_iso, cccd=""), detail, today_iso)
    with pytest.raises(ihoadon_sign.IhoadonSignError, match="CCCDan"):
        ihoadon_sign.verify_unsigned_tt78_xml(_sample_individual_kct_xml(today_iso, cccd="000000000000"), detail, today_iso)

    # Full mock sign & issue preserves buyer_id_card and customer_object_code
    fake = FakeIndividualClient()
    live = ihoadon_sign.sign_and_issue_draft(fake, "draft-ca-nhan-1", settings, dry_run=False)
    assert live["issued"] is True
    assert live["invoice_number"] == "64"
    assert live["xml_check"]["buyer_id_card"] == "046170009832"
    assert fake.reserved_payload["customer_object_code"] == "CA_NHAN"
    assert fake.reserved_payload["buyer_id_card"] == "046170009832"


def test_build_edit_payload_preserves_adjustment_giam_metadata():
    detail = {
        "id": "adj-draft-1",
        "template_id": "tpl-1",
        "template_code": "1",
        "invoice_series": "C26TPK",
        "origin_id": "orig-46",
        "adjustment_type": "5",
        "adjustment_form": "TANG_GIAM",
        "adjustment_object": "HH_DV",
        "destroy_reason": "Dừng dịch vụ phần mềm",
        "doc_relate_symbol": "02/2026/BB-ĐCHĐ",
        "doc_relate_date": "2026-12-23",
        "note_view_on_invoice": "Hóa đơn này điều chỉnh cho hóa đơn số 46",
        "customer_name": "CÔNG TY MẪU",
        "buyer_name": "ĐĐKD MẪU",
        "buyer_tax_code": "0123456789",
        "buyer_address": "Hà Nội",
        "total_payment_in_word": "Âm năm triệu đồng chẵn.",
        "invoice_products": [
            {
                "id": "prod-1",
                "product_name": "License phần mềm",
                "unit_code": "goi",
                "unit_name": "Gói",
                "quantity": 5,
                "price": 1000000,
                "vat": "-1",
                "amount": 5000000,
                "amount_vat": None,
                "amount_after_vat": 5000000,
                "adjustment_form": "GIAM",
                "order": 1,
            }
        ],
    }
    out = ihoadon_sign._build_edit_payload_for_sign(
        detail, invoice_date_str="2026-12-24 09:50:00", issuer_name="WINCA"
    )
    assert out["origin_id"] == "orig-46"
    assert out["adjustment_type"] == "5"
    assert out["adjustment_form"] == "TANG_GIAM"
    assert out["adjustment_object"] == "HH_DV"
    assert out["doc_relate_symbol"] == "02/2026/BB-ĐCHĐ"
    assert out["doc_relate_date"] == "2026-12-23"
    assert out["destroy_reason"] == "Dừng dịch vụ phần mềm"
    assert out["note_view_on_invoice"] == "Hóa đơn này điều chỉnh cho hóa đơn số 46"
    assert out["invoice_products"][0]["adjustment_form"] == "GIAM"
    assert out["invoice_products"][0]["unit_code"] == "goi"
    assert out["amount"] == -5000000
    assert out["total_amount_product_vatx"] == -5000000
    assert out["amount_after_vatx"] == -5000000
    assert out["total_payment"] == -5000000


def test_check_pdf_completeness_accepts_thousands_dotted_quantity():
    detail = ihoadon.populate_vat_summary({
        "customer_name": "CÔNG TY TÂN THANH PHƯƠNG",
        "buyer_tax_code": "2800817718",
        "buyer_address": "Số 28 Cao Thắng, Thanh Hóa",
        "total_payment_in_word": "Chín triệu một trăm tám mươi nghìn đồng chẵn",
        "invoice_products": [
            {
                "product_name": "Dây điện thoại inside 2x2x0.5-saicom",
                "unit_name": "Mét",
                "quantity": 2000,
                "price": 4250,
                "vat": "8",
                "amount": 8500000,
                "amount_vat": 680000,
                "amount_after_vat": 9180000,
            },
        ],
    })
    pdf = HTML(string="""
    <html><body>
      <p>CÔNG TY TÂN THANH PHƯƠNG</p>
      <p>2800817718</p>
      <p>Số 28 Cao Thắng, Thanh Hóa</p>
      <p>1 Dây điện thoại inside 2x2x0.5-saicom Mét 2.000 4.250 8.500.000 8 680.000 9.180.000</p>
      <p>Tổng cộng tiền thanh toán 9.180.000</p>
      <p>Chín triệu một trăm tám mươi nghìn đồng chẵn</p>
    </body></html>
    """).write_pdf()
    ok, errors, _info = ihoadon_sign._check_pdf_completeness(detail, pdf)
    assert ok, errors


