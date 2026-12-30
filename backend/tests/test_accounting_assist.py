"""Integration tests cho phan he Ho tro Ke toan: Kiem soat HD tra cham >= 5tr & Doi chieu Excel MISA."""
from __future__ import annotations

import io
import zipfile

import pytest
from openpyxl import Workbook, load_workbook

from app.db import (
    BankStatement,
    BankTransaction,
    DebtManualEntry,
    IhoadonInvoice,
    InvPurchase,
    PartnerProfile,
    get_session,
)


def _make_misa_tong_hop(
    *,
    ledger: str,
    period_text: str,
    rows: list[tuple[str, str, int, int, int, int, int, int]],
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Báo cáo"
    if ledger == "331":
        ws.append(["TỔNG HỢP CÔNG NỢ PHẢI TRẢ"])
        ws.append([f"Tài khoản: 331; Loại tiền: Tổng hợp; {period_text}"])
        ws.append(["Mã nhà cung cấp", "Tên nhà cung cấp", "TK công nợ", "Số dư đầu kỳ", None, "Phát sinh", None, "Số dư cuối kỳ", None])
    else:
        ws.append(["TỔNG HỢP CÔNG NỢ PHẢI THU"])
        ws.append([f"Tài khoản: 131; Loại tiền: Tổng hợp; {period_text}"])
        ws.append(["Mã khách hàng", "Tên khách hàng", "TK công nợ", "Số dư đầu kỳ", None, "Số phát sinh", None, "Số dư cuối kỳ", None])
    ws.append([None, None, None, "Nợ", "Có", "Nợ", "Có", "Nợ", "Có"])
    for code, name, on, oc, pn, pc, en, ec in rows:
        ws.append([code, name, ledger, on, oc, pn, pc, en, ec])
    ws.append([f"Số dòng = {len(rows)}", None, None, 0, 0, 0, 0, 0, 0])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_misa_chi_tiet(
    *,
    ledger: str,
    period_text: str,
    blocks: list[tuple[str, list[tuple[str, str, str, str, int, int, int, int]]]],
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Báo cáo"
    if ledger == "331":
        ws.append(["CHI TIẾT CÔNG NỢ PHẢI TRẢ"])
        ws.append([f"Tài khoản: 331; Loại tiền: Tổng hợp; {period_text}"])
        ws.append([None, "Tên nhà cung cấp", "Ngày hạch toán", "Ngày chứng từ", "Số chứng từ", "Diễn giải", "TK công nợ", "TK đối ứng", "Phát sinh", None, "Số dư", None])
    else:
        ws.append(["CHI TIẾT CÔNG NỢ PHẢI THU"])
        ws.append([f"Tài khoản: 131; Loại tiền: Tổng hợp; {period_text}"])
        ws.append([None, "Tên khách hàng", "Ngày hạch toán", "Ngày chứng từ", "Số chứng từ", "Diễn giải", "TK công nợ", "TK đối ứng", "Phát sinh", None, "Số dư", None])
    ws.append([None, None, None, None, None, None, None, None, "Nợ", "Có", "Nợ", "Có"])
    prefix = "Tên nhà cung cấp" if ledger == "331" else "Tên khách hàng"
    for pname, vrows in blocks:
        tot_n = sum(v[4] for v in vrows)
        tot_c = sum(v[5] for v in vrows)
        ws.append([f"{prefix} : {pname} ({len(vrows)} )", None, None, None, None, None, None, None, tot_n, tot_c, None, None])
        for dt, so_ct, dg, tk_du, pn, pc, dn, dc in vrows:
            ws.append([None, pname, dt, dt, so_ct, dg, ledger, tk_du, pn, pc, dn, dc])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def assist_client(client):
    r = client.post("/api/login", json={"username": "admin", "password": "NhapHang123@"})
    assert r.status_code == 200, r.text

    gen = get_session()
    db = next(gen)
    try:
        # Suppliers
        db.add_all([
            PartnerProfile(mst_norm="0311111111", mst_display="0311111111", name="CÔNG TY TNHH ĐỐI TÁC TRẢ CHẬM", is_supplier=True),
            PartnerProfile(mst_norm="0322222222", mst_display="0322222222", name="CÔNG TY TNHH CUỐI TUẦN", is_supplier=True),
            PartnerProfile(mst_norm="0333333333", mst_display="0333333333", name="CÔNG TY TNHH TIỀN MẶT NHỎ", is_supplier=True),
            PartnerProfile(mst_norm="0344444444", mst_display="0344444444", name="CÔNG TY TNHH SÓT SAO KÊ", is_supplier=True),
            PartnerProfile(mst_norm="0355555555", mst_display="0355555555", name="CÔNG TY TNHH ĐÚNG MÃ NCC", is_supplier=True),
            PartnerProfile(mst_norm="0366666666", mst_display="0366666666", name="CÔNG TY TNHH KHÁCH HÀNG A", is_customer=True),
            PartnerProfile(mst_norm="0377777777", mst_display="0377777777", name="BÊN B (BÊN : CÔNG TY TNHH KHÁCH HÀNG B", is_customer=True),
        ])
        db.flush()

        # 1) Late >= 5M invoice (+3 days)
        p_late = InvPurchase(
            so_hd="101", ky_hieu="C26TLC", mst_ban="0311111111",
            ten_ban="CÔNG TY TNHH ĐỐI TÁC TRẢ CHẬM", ngay="2026-08-03",
            tong_truoc_thue=10_000_000, tong_thue=800_000, tong_tien=10_800_000,
            status="posted", loai="hang_hoa",
        )
        # 2) Same-day requesting_at (Sunday 16/08 17:00), bank txn_date Monday 17/08 -> weekend_cutoff_ok
        p_wknd = InvPurchase(
            so_hd="202", ky_hieu="C26TCT", mst_ban="0322222222",
            ten_ban="CÔNG TY TNHH CUỐI TUẦN", ngay="2026-08-16",
            tong_truoc_thue=8_000_000, tong_thue=640_000, tong_tien=8_640_000,
            status="posted", loai="hang_hoa",
        )
        # 3) Zero-net adjustment pair on same day (must be ignored!)
        p_adj_neg = InvPurchase(
            so_hd="203", ky_hieu="C26TCT", mst_ban="0322222222",
            ten_ban="CÔNG TY TNHH CUỐI TUẦN", ngay="2026-08-20",
            tong_truoc_thue=-6_000_000, tong_thue=0, tong_tien=-6_000_000,
            status="posted", loai="hang_hoa",
        )
        p_adj_pos = InvPurchase(
            so_hd="204", ky_hieu="C26TCT", mst_ban="0322222222",
            ten_ban="CÔNG TY TNHH CUỐI TUẦN", ngay="2026-08-20",
            tong_truoc_thue=6_000_000, tong_thue=0, tong_tien=6_000_000,
            status="posted", loai="hang_hoa",
        )
        # 4) Cash < 5M invoice (valid)
        p_cash = InvPurchase(
            so_hd="301", ky_hieu="C26TTM", mst_ban="0333333333",
            ten_ban="CÔNG TY TNHH TIỀN MẶT NHỎ", ngay="2026-05-10",
            tong_truoc_thue=2_000_000, tong_thue=160_000, tong_tien=2_160_000,
            status="posted", loai="hang_hoa",
        )
        # 5) Same-day cumulative >= 5M (2 invoices 3M + 3M on same day) paid by bank same day -> OK
        p_same1 = InvPurchase(
            so_hd="401", ky_hieu="C26TSK", mst_ban="0344444444",
            ten_ban="CÔNG TY TNHH SÓT SAO KÊ", ngay="2026-07-10",
            tong_truoc_thue=3_000_000, tong_thue=0, tong_tien=3_000_000,
            status="posted", loai="dich_vu",
        )
        p_same2 = InvPurchase(
            so_hd="402", ky_hieu="C26TSK", mst_ban="0344444444",
            ten_ban="CÔNG TY TNHH SÓT SAO KÊ", ngay="2026-07-10",
            tong_truoc_thue=3_000_000, tong_thue=0, tong_tien=3_000_000,
            status="posted", loai="dich_vu",
        )
        db.add_all([p_late, p_wknd, p_adj_neg, p_adj_pos, p_cash, p_same1, p_same2])

        # Sales invoice for Customer A (split software misposted to Customer B in MISA)
        db.add(IhoadonInvoice(
            external_id="ext-sale-1",
            invoice_number="40", invoice_series="C26TPK", invoice_date="2026-09-18",
            buyer_tax_code="0366666666", buyer_tax_code_norm="0366666666",
            buyer_name="CÔNG TY TNHH KHÁCH HÀNG A", total_payment=90_000_000, status="DA_XUAT",
        ))

        stmt = BankStatement(
            bank_code="TCB", account_number="79713", account_name="INUT JSC",
            period_from="2026-01-01", period_to="2026-12-31",
            filename="test_tcb_2026.xlsx", file_sha256="sha_test_assist_1",
        )
        db.add(stmt)
        db.flush()

        # Bank transactions
        db.add_all([
            BankTransaction(
                statement_id=stmt.id, bank_code="TCB", account_number="79713",
                txn_date="2026-08-06", requesting_at="2026-08-06 10:15:00",
                reference_number="FT_LATE_01", counterparty_name="DOI TAC TRA CHAM",
                description="TT HD 101", debit_amount=10_800_000, credit_amount=0,
                fingerprint_sha256="fp_late_01", category="partner_ap", partner_mst_norm="0311111111",
            ),
            BankTransaction(
                statement_id=stmt.id, bank_code="TCB", account_number="79713",
                txn_date="2026-08-17", requesting_at="2026-08-16 17:05:00",
                reference_number="FT_WKND_01", counterparty_name="CUOI TUAN",
                description="TT HD 202 CN", debit_amount=8_640_000, credit_amount=0,
                fingerprint_sha256="fp_wknd_01", category="partner_ap", partner_mst_norm="0322222222",
            ),
            BankTransaction(
                statement_id=stmt.id, bank_code="TCB", account_number="79713",
                txn_date="2026-07-10", requesting_at="2026-07-10 14:00:00",
                reference_number="FT_MISSED_01", counterparty_name="SOT SAO KE",
                description="TT 2 HD", debit_amount=6_000_000, credit_amount=0,
                fingerprint_sha256="fp_missed_01", category="partner_ap", partner_mst_norm="0344444444",
            ),
            BankTransaction(
                statement_id=stmt.id, bank_code="TCB", account_number="79713",
                txn_date="2026-06-15", requesting_at="2026-06-15 09:30:00",
                reference_number="FT_MISPOST_01", counterparty_name="DUNG MA NCC",
                description="TT hang", debit_amount=4_230_000, credit_amount=0,
                fingerprint_sha256="fp_mispost_01", category="partner_ap", partner_mst_norm="0355555555",
            ),
            # Q4 customer receipt after MISA period_to (2026-09-30)
            BankTransaction(
                statement_id=stmt.id, bank_code="TCB", account_number="79713",
                txn_date="2026-10-12", requesting_at="2026-10-12 11:00:00",
                reference_number="FT_Q4_AR_01", counterparty_name="KHACH HANG A",
                description="TT sau ky", debit_amount=0, credit_amount=8_000_000,
                fingerprint_sha256="fp_q4_ar_01", category="partner_ar", partner_mst_norm="0366666666",
            ),
        ])

        # Manual cash payment < 5M
        db.add(DebtManualEntry(
            partner_mst_norm="0333333333", ledger_type="ap_331",
            entry_date="2026-05-10", entry_kind="cash_payment",
            amount=2_160_000, description="Chi tiền mặt HĐ 301 (< 5tr)",
        ))
        db.commit()
        client._late_purchase_id = p_late.id
    finally:
        try:
            next(gen)
        except StopIteration:
            pass
    return client


def test_payment_timing_audit_and_agreement_crud(assist_client):
    r = assist_client.get(
        "/api/partner-debt/accounting-assist/payment-timing",
        params={"from_date": "2026-01-01", "to_date": "2026-12-31"},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    kpi = data["kpi"]

    # Zero-net adjustment pair (203/204) must be excluded; 101 late, 202 weekend_cutoff_ok, 401/402 same-day >=5M ok, 301 cash<5M ok
    assert kpi["late_needs_contract_count"] == 1
    assert kpi["weekend_cutoff_count"] == 1
    assert kpi["cash_violation_count"] == 0
    assert kpi["cash_under5m_count"] == 1

    by_hd = {it["invoice_number"]: it for it in data["items"]}
    assert "203" not in by_hd and "204" not in by_hd
    assert by_hd["101"]["compliance_status"] == "late_needs_contract"
    assert by_hd["101"]["days_late_txn"] == 3
    assert by_hd["202"]["compliance_status"] == "weekend_cutoff_ok"
    assert by_hd["301"]["compliance_status"] == "cash_ok_under5m"
    assert by_hd["401"]["requires_noncash"] is True
    assert by_hd["401"]["compliance_status"] == "ok_same_day_or_prepaid"

    # Attach contract with 2-day term (too short for +3d payment -> late_over_contract_term!)
    pid = assist_client._late_purchase_id
    r2 = assist_client.put(
        f"/api/partner-debt/accounting-assist/agreements/{pid}",
        json={
            "agreement_status": "has_contract",
            "contract_number": "HD-01/2026",
            "contract_date": "2026-08-01",
            "agreed_term_days": 2,
            "note": "Hạn 2 ngày",
        },
    )
    assert r2.status_code == 200, r2.text
    d2 = assist_client.get("/api/partner-debt/accounting-assist/payment-timing", params={"from_date": "2026-01-01", "to_date": "2026-12-31"}).json()
    item101 = next(x for x in d2["items"] if x["invoice_number"] == "101")
    assert item101["compliance_status"] == "late_over_contract_term"

    # Update contract to 7-day term -> late_compliant!
    r3 = assist_client.put(
        f"/api/partner-debt/accounting-assist/agreements/{pid}",
        json={
            "agreement_status": "has_contract",
            "contract_number": "HD-01/2026-PL01",
            "contract_date": "2026-08-01",
            "agreed_term_days": 7,
            "note": "Hạn 7 ngày sau xuất HĐ",
        },
    )
    assert r3.status_code == 200, r3.text
    d3 = assist_client.get("/api/partner-debt/accounting-assist/payment-timing", params={"from_date": "2026-01-01", "to_date": "2026-12-31"}).json()
    assert d3["kpi"]["late_needs_contract_count"] == 0
    assert d3["kpi"]["late_compliant_count"] == 1

    # Export Excel
    r_xls = assist_client.get(
        "/api/partner-debt/accounting-assist/payment-timing/export-excel",
        params={"from_date": "2026-01-01", "to_date": "2026-12-31"},
    )
    assert r_xls.status_code == 200
    wb = load_workbook(io.BytesIO(r_xls.content))
    assert "1_KiemSoat_HD_Tu_5tr" in wb.sheetnames
    assert "2_Chi_TienMat_Duoi_5tr" in wb.sheetnames

    # Delete agreement -> reverts to late_needs_contract
    r_del = assist_client.delete(f"/api/partner-debt/accounting-assist/agreements/{pid}")
    assert r_del.status_code == 200
    d4 = assist_client.get("/api/partner-debt/accounting-assist/payment-timing", params={"from_date": "2026-01-01", "to_date": "2026-12-31"}).json()
    assert d4["kpi"]["late_needs_contract_count"] == 1


def test_misa_reconcile_and_annotate_package(assist_client):
    period = "Từ ngày 01/01/2026 đến ngày 30/9/2026"
    th331 = _make_misa_tong_hop(
        ledger="331",
        period_text=period,
        rows=[
            ("NCC001", "CÔNG TY TNHH TIỀN MẶT NHỎ", 0, 0, 0, 2_160_000, 0, 2_160_000),
            ("NCC002", "CÔNG TY TNHH SÓT SAO KÊ", 0, 0, 0, 6_000_000, 0, 6_000_000),
            ("NCC003", "CÔNG TY TNHH SAI MÃ", 0, 0, 4_230_000, 0, 4_230_000, 0),
            ("NCC004", "CÔNG TY TNHH ĐÚNG MÃ NCC", 0, 0, 0, 4_230_000, 0, 4_230_000),
        ],
    )
    ct331 = _make_misa_chi_tiet(
        ledger="331",
        period_text=period,
        blocks=[
            ("CÔNG TY TNHH TIỀN MẶT NHỎ", [("2026-05-10", "NK001", "Mua hàng lẻ", "156", 0, 2_160_000, 0, 2_160_000)]),
            ("CÔNG TY TNHH SÓT SAO KÊ", [("2026-07-10", "MDV001", "Dịch vụ", "6422", 0, 6_000_000, 0, 6_000_000)]),
            ("CÔNG TY TNHH SAI MÃ", [("2026-06-15", "UNC001", "CK trả hàng", "1121", 4_230_000, 0, 4_230_000, 0)]),
            ("CÔNG TY TNHH ĐÚNG MÃ NCC", [("2026-06-15", "NK002", "Mua hàng", "156", 0, 4_230_000, 0, 4_230_000)]),
        ],
    )
    ct131 = _make_misa_chi_tiet(
        ledger="131",
        period_text=period,
        blocks=[
            ("CÔNG TY TNHH KHÁCH HÀNG A", [("2026-09-18", "BH001", "Phần cứng", "5111", 30_000_000, 0, 30_000_000, 0)]),
            ("CÔNG TY TNHH KHÁCH HÀNG B", [("2026-09-18", "BH002", "Phần mềm", "51132", 60_000_000, 0, 60_000_000, 0)]),
        ],
    )

    files = [
        ("files", ("TONG_HOP_331.xlsx", th331, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ("files", ("CHI_TIET_331.xlsx", ct331, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ("files", ("CHI_TIET_131.xlsx", ct131, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
    ]
    r = assist_client.post("/api/partner-debt/accounting-assist/reconcile-misa", files=files)
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["period_from"] == "2026-01-01"
    assert res["period_to"] == "2026-09-30"

    by_name = {f["partner_name"]: f for f in res["findings"]}
    assert by_name["CÔNG TY TNHH TIỀN MẶT NHỎ"]["category"] == "cash_settled"
    assert by_name["CÔNG TY TNHH SÓT SAO KÊ"]["category"] == "misa_missed_bank_tx"
    assert "FT_MISSED_01" in by_name["CÔNG TY TNHH SÓT SAO KÊ"]["evidence_refs"]
    assert by_name["CÔNG TY TNHH SAI MÃ"]["category"] == "misa_misposted_partner"
    assert by_name["CÔNG TY TNHH ĐÚNG MÃ NCC"]["category"] == "misa_misposted_partner"
    assert by_name["CÔNG TY TNHH KHÁCH HÀNG B"]["category"] == "misa_misposted_partner"
    assert by_name["CÔNG TY TNHH KHÁCH HÀNG A"]["category"] == "misa_misposted_partner"
    assert "FT_MISSED_01" in res["reply_message"]

    # Download annotated multi-file ZIP
    r_zip = assist_client.post("/api/partner-debt/accounting-assist/annotate-misa", files=files)
    assert r_zip.status_code == 200
    assert r_zip.headers["content-type"].startswith("application/zip")
    with zipfile.ZipFile(io.BytesIO(r_zip.content)) as zf:
        names = zf.namelist()
        assert "00_BAO_CAO_DOI_CHIEU_KE_TOAN_INUT.xlsx" in names
        assert "TONG_HOP_331_INUT_GHI_CHU.xlsx" in names
        wb_ann = load_workbook(io.BytesIO(zf.read("TONG_HOP_331_INUT_GHI_CHU.xlsx")))
        ws_ann = wb_ann.active
        assert ws_ann.cell(3, 10).value == "Phân loại INUT"
        assert ws_ann.cell(5, 10).value == "Chi tiền mặt (< 5tr)"
        assert ws_ann.cell(6, 10).value == "Lỗi MISA: Sót bút toán CK"
