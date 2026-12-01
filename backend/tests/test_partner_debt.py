"""Integration tests cho nghiep vu & REST API Theo doi Cong no Doi tac theo MST (isolated tmp_path DB)."""
from __future__ import annotations

import io

import pytest
from openpyxl import Workbook, load_workbook

from app import partner_debt
from app.db import (
    BankTransaction,
    Customer,
    Document,
    IhoadonInvoice,
    InvCustomsDecl,
    InvCustomsDriveDocument,
    InvCustomsDriveFolder,
    InvCustomsDriveSource,
    InvPurchase,
    PayrollEmployee,
    PayrollImport,
    PayrollStatement,
    PieceworkContract,
    PieceworkContractor,
    get_session,
)

TTP_MST = "2800817718"
ZENO_MST = "0318774051"
DUAL_MST = "0109998888"


def _make_tcb_workbook_bytes(
    *,
    account_number: str = "79713",
    period_label: str,
    opening_balance: int,
    closing_balance: int,
    tx_rows_oldest_first: list[tuple[str, str, str, str, str, str, int, int]],
) -> bytes:
    """Tao sao ke TCB 12 cot chuan (sap xep moi -> cu nhu sao ke that)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Txn enquiry"
    ws.append(["Số tài khoản", account_number])
    ws.append(["Tên tài khoản", "CONG TY CP INUT"])
    ws.append([period_label])
    ws.append(["Số dư đầu kỳ", opening_balance])
    ws.append(["Số dư cuối kỳ", closing_balance])
    ws.append([
        "Ngày giao dịch",
        "Ngày KH thực hiện",
        "Số bút toán",
        "Ngân hàng đối ứng",
        "Tài khoản đối ứng",
        "Tên tài khoản đối ứng",
        "Diễn giải",
        "Nợ/Debit",
        "Có/Credit",
        "Phí/Fee",
        "Thuế/VAT",
        "Số dư/Balance",
    ])
    bal = opening_balance
    built_rows = []
    for idx, (d_vn, ref, bank, cp_acct, cp_name, desc, dr, cr) in enumerate(tx_rows_oldest_first, 1):
        bal = bal + cr - dr
        built_rows.append([
            d_vn,
            f"{d_vn} 09:{idx:02d}:00",
            ref,
            bank,
            cp_acct,
            cp_name,
            desc,
            dr,
            cr,
            0,
            0,
            bal,
        ])
    for row in reversed(built_rows):
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def debt_client(client):
    r = client.post("/api/login", json={"username": "admin", "password": "NhapHang123@"})
    assert r.status_code == 200, r.text

    gen = get_session()
    db = next(gen)
    try:
        # Customers & Suppliers
        c_ttp = Customer(
            name="CÔNG TY CỔ PHẦN ĐẦU TƯ PHÁT TRIỂN CÔNG NGHỆ TÂN THANH PHƯƠNG",
            tax_code=TTP_MST,
            address="Hà Nội",
        )
        c_dual = Customer(
            name="CÔNG TY TNHH ĐỐI TÁC HAI CHIỀU",
            tax_code=DUAL_MST,
            address="TP HCM",
        )
        db.add_all([c_ttp, c_dual])
        db.flush()

        # 2025 TTP invoices (20/C25TPK paid in Dec 2025; 21/C25TPK unpaid until 2026)
        db.add_all([
            IhoadonInvoice(
                external_id="ttp-2025-20",
                invoice_number="20",
                invoice_series="C25TPK",
                invoice_date="2025-12-18",
                buyer_tax_code=TTP_MST,
                buyer_tax_code_norm=TTP_MST,
                buyer_name="CTY CP DAU TU PHAT TRIEN CONG NGHE TAN THANH PHUONG",
                status="DA_XUAT",
                total_payment=28_512_000,
            ),
            IhoadonInvoice(
                external_id="ttp-2025-21",
                invoice_number="21",
                invoice_series="C25TPK",
                invoice_date="2025-12-24",
                buyer_tax_code=TTP_MST,
                buyer_tax_code_norm=TTP_MST,
                buyer_name="CTY CP DAU TU PHAT TRIEN CONG NGHE TAN THANH PHUONG",
                status="DA_XUAT",
                total_payment=168_416_000,
            ),
            # Cancelled / adjustment replacement / draft invoices MUST be excluded
            IhoadonInvoice(
                external_id="ttp-2026-draft",
                invoice_number="99",
                invoice_series="C26TPK",
                invoice_date="2026-11-20",
                buyer_tax_code=TTP_MST,
                buyer_tax_code_norm=TTP_MST,
                buyer_name="CTY CP TAN THANH PHUONG",
                status="NHAP",
                total_payment=500_000_000,
            ),
            IhoadonInvoice(
                external_id="ttp-2026-adj2",
                invoice_number="98",
                invoice_series="C26TPK",
                invoice_date="2026-11-19",
                buyer_tax_code=TTP_MST,
                buyer_tax_code_norm=TTP_MST,
                buyer_name="CTY CP TAN THANH PHUONG",
                status="DA_XUAT",
                adjustment_type="2",
                total_payment=99_000_000,
            ),
        ])

        # 2026 TTP 11 valid sales invoices totaling 1,787,880,330 (with 37/C26TPK = 29,651,400)
        ttp_2026_invoices = [
            ("13", "2026-03-05", 160_000_000),
            ("14", "2026-03-20", 140_000_000),
            ("19", "2026-04-12", 180_000_000),
            ("27", "2026-05-15", 170_000_000),
            ("30", "2026-06-08", 155_000_000),
            ("34", "2026-07-02", 190_000_000),
            ("37", "2026-07-28", 29_651_400),
            ("40", "2026-08-25", 200_000_000),
            ("44", "2026-09-18", 210_000_000),
            ("56", "2026-10-15", 175_000_000),
            ("60", "2026-11-10", 178_228_930),
        ]
        assert sum(x[2] for x in ttp_2026_invoices) == 1_787_880_330
        for num, dt_str, amt in ttp_2026_invoices:
            db.add(
                IhoadonInvoice(
                    external_id=f"ttp-2026-{num}",
                    invoice_number=num,
                    invoice_series="C26TPK",
                    invoice_date=dt_str,
                    buyer_tax_code=TTP_MST,
                    buyer_tax_code_norm=TTP_MST,
                    buyer_name="CTY CP TAN THANH PHUONG",
                    status="DA_XUAT",
                    total_payment=amt,
                )
            )

        # Zenopcb supplier invoice (0318774051) + void/dup purchase exclusions
        db.add_all([
            InvPurchase(
                ngay="2025-12-10",
                ky_hieu="1C25TZN",
                so_hd="105",
                mst_ban=ZENO_MST,
                ten_ban="ZENOPCB ELECTRONICS TECHNOLOGY COMPANY LIMITED",
                tong_tien=23_220_000,
                status="active",
            ),
            InvPurchase(
                ngay="2026-02-01",
                ky_hieu="1C26TZN",
                so_hd="201",
                mst_ban=ZENO_MST,
                ten_ban="ZENOPCB ELECTRONICS TECHNOLOGY COMPANY LIMITED",
                tong_tien=88_000_000,
                status="void",
            ),
            InvPurchase(
                ngay="2026-02-02",
                ky_hieu="1C26TZN",
                so_hd="202",
                mst_ban=ZENO_MST,
                ten_ban="ZENOPCB ELECTRONICS TECHNOLOGY COMPANY LIMITED",
                tong_tien=77_000_000,
                status="active",
                dup_of=1,
            ),
            # Dual-role partner: sells 10M to INUT & buys 25M from INUT in 2026
            IhoadonInvoice(
                external_id="dual-2026-1",
                invoice_number="61",
                invoice_series="C26TPK",
                invoice_date="2026-06-01",
                buyer_tax_code=DUAL_MST,
                buyer_tax_code_norm=DUAL_MST,
                buyer_name="CONG TY TNHH DOI TAC HAI CHIEU",
                status="DA_XUAT",
                total_payment=25_000_000,
            ),
            InvPurchase(
                ngay="2026-06-05",
                ky_hieu="1C26TDC",
                so_hd="55",
                mst_ban=DUAL_MST,
                ten_ban="CONG TY TNHH DOI TAC HAI CHIEU",
                tong_tien=10_000_000,
                status="active",
            ),
        ])
        db.commit()
    finally:
        gen.close()

    return client


def test_ttp_2025_2026_reconciliation_alerts_and_exports(debt_client):
    # 1. Import 2025 statement (starts 2025-01-01, includes TTP 20/C25TPK payment & Zenopcb cross-mention)
    st_2025 = _make_tcb_workbook_bytes(
        period_label="Từ ngày 01/01/2025 đến 31/12/2025",
        opening_balance=100_000_000,
        closing_balance=105_292_000,
        tx_rows_oldest_first=[
            ("16/12/2025", "FT253500001", "TCB", "14021809266869", "TPC JOIN STOCK COMPANY .", "Thanh toan HD 20", 0, 28_512_000),
            ("16/12/2025", "FT253500002", "ACB", "99887766", "ZENOPCB ELECTRONICS TECHNOLOGY", "Tra tien mach cho tan thanh phuong", 23_220_000, 0),
        ],
    )
    r1 = debt_client.post(
        "/api/partner-debt/bank-statements/import",
        files={"file": ("tcb_2025.xlsx", st_2025, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["balance_verified"] is True

    # 2. Import 2026 statement (15 TTP credits = 2,083,300,350, incl. transposed 29,615,400, plus 1 refund debit = 53,553,250, plus 1 unmapped TX sharing STK with another unmapped TX)
    ttp_2026_txs = [
        ("15/01/2026", "FT260150001", "TCB", "14021809266869", "TPC JOIN STOCK COMPANY .", "TT HD 21/C25TPK", 0, 168_416_000),
        ("10/03/2026", "FT260690001", "TCB", "1271373999", "CTY CP DAU TU PHAT TRIEN CN TAN", "TT HD 13", 0, 160_000_000),
        ("25/03/2026", "FT260840001", "VCB", "1070101811", "CONG TY CP DT PT CN TAN THANH", "TT HD 14", 0, 140_000_000),
        ("18/04/2026", "FT261080001", "VCB", "1070470409", "CTY CP DT PT CN TAN THANH PHU", "TT HD 19", 0, 180_000_000),
        ("20/05/2026", "FT261400001", "VCB", "1070945259", "TAN THANH PHUONG TECH", "TT HD 27", 0, 170_000_000),
        ("12/06/2026", "FT261630001", "VCB", "1072627773", "TAN THANH PHUONG JSC", "TT HD 30", 0, 155_000_000),
        ("05/07/2026", "FT261860001", "VCB", "1072925009", "TAN THANH PHUONG", "TT HD 34", 0, 190_000_000),
        ("03/08/2026", "FT262150001", "TCB", "1271373999", "TAN THANH PHUONG", "TT HD 37", 0, 29_615_400),
        ("28/08/2026", "FT262400001", "TCB", "14021809266869", "TPC JOIN STOCK COMPANY .", "TT HD 40", 0, 200_000_000),
        ("20/09/2026", "FT262630001", "TCB", "1271373999", "TAN THANH PHUONG", "TT HD 44", 0, 210_000_000),
        ("18/10/2026", "FT262910001", "TCB", "1271373999", "TAN THANH PHUONG", "TT HD 56", 0, 175_000_000),
        ("22/10/2026", "FT262950001", "TCB", "1271373999", "TAN THANH PHUONG", "Chuyen du tien hang", 0, 53_553_250),
        ("26/10/2026", "FT26299198509745", "TCB", "1271373999", "TAN THANH PHUONG", "Hoan tra tien chuyen thua TTP", 53_553_250, 0),
        ("01/11/2026", "FT263050001", "TCB", "1070101811", "TAN THANH PHUONG", "Tam ung don moi T11", 0, 30_000_000),
        ("12/11/2026", "FT263160001", "TCB", "14021809266869", "TPC JOIN STOCK COMPANY .", "TT HD 60", 0, 178_228_930),
        ("20/11/2026", "FT263240001", "TCB", "1271373999", "TAN THANH PHUONG", "Ung truoc lo T12", 0, 43_486_770),
        # Unmapped alias-learning test transactions (unknown truncated bank name sharing STK 555666777)
        ("21/11/2026", "FT263250001", "MBB", "555666777", "DOI TAC LA A", "CK thanh toan dot 1", 0, 10_000_000),
        ("22/11/2026", "FT263260001", "MBB", "555666777", "DOI TAC LA A", "CK thanh toan dot 2", 0, 5_000_000),
    ]
    assert sum(x[7] for x in ttp_2026_txs[:16]) == 2_083_300_350
    total_net_2026 = sum(x[7] - x[6] for x in ttp_2026_txs)
    st_2026 = _make_tcb_workbook_bytes(
        period_label="Từ ngày 01/01/2026 đến 30/11/2026",
        opening_balance=105_292_000,
        closing_balance=105_292_000 + total_net_2026,
        tx_rows_oldest_first=ttp_2026_txs,
    )
    r2 = debt_client.post(
        "/api/partner-debt/bank-statements/import",
        files={"file": ("tcb_2026.xlsx", st_2026, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r2.status_code == 200, r2.text
    assert r2.json()["balance_verified"] is True

    # 3. Verify TTP 2026 detail numbers match exact ground truth
    det = debt_client.get(
        f"/api/partner-debt/partners/{TTP_MST}?from_date=2026-01-01&to_date=2026-12-31&ledger_type=ar_131"
    )
    assert det.status_code == 200, det.text
    data = det.json()
    s = data["summary"]
    assert s["opening_net"] == 168_416_000
    assert s["invoices_total"] == 1_787_880_330
    assert s["invoice_count"] == 11
    assert s["gross_paid"] == 2_083_300_350
    assert s["refunds_total"] == 53_553_250
    assert s["net_paid"] == 2_029_747_100
    assert s["closing_net"] == -73_450_770
    assert s["status"] == "credit"

    # Transposed-digits alert on 37/C26TPK (29,651,400 vs 29,615,400 -> diff 36,000)
    alert_codes = {a["code"] for a in data["alerts"]}
    assert "transposed_digits" in alert_codes
    assert "unbilled_advance" in alert_codes
    inv_37 = next(i for i in data["invoices"] if i["ref_code"] == "37/C26TPK")
    assert "36.000" in inv_37["shortfall_note"]

    # 4. Verify Zenopcb debit was NOT hijacked to TTP (void/dup 2026 purchase invoices ignored -> 0 balance for Zeno in 2026)
    zeno = debt_client.get(
        f"/api/partner-debt/partners/{ZENO_MST}?from_date=2025-01-01&to_date=2026-12-31&ledger_type=ap_331"
    )
    assert zeno.status_code == 200
    assert zeno.json()["summary"]["invoices_total"] == 23_220_000
    assert zeno.json()["summary"]["net_paid"] == 23_220_000
    assert zeno.json()["summary"]["closing_net"] == 0

    # 5. Alias learning via PATCH /bank-transactions/{id} auto-maps sibling TX sharing STK 555666777
    unmapped = debt_client.get("/api/partner-debt/bank-transactions?unmapped_only=true").json()
    mbb_txs = [t for t in unmapped["items"] if t["counterparty_account"] == "555666777"]
    assert len(mbb_txs) == 2

    p_resp = debt_client.patch(
        f"/api/partner-debt/bank-transactions/{mbb_txs[0]['id']}",
        json={"partner_mst": DUAL_MST, "remember_account": True},
    )
    assert p_resp.status_code == 200
    unmapped_after = debt_client.get("/api/partner-debt/bank-transactions?unmapped_only=true").json()
    assert not any(t["counterparty_account"] == "555666777" for t in unmapped_after["items"])

    # Also test POST/DELETE alias explicitly
    al_post = debt_client.post(
        f"/api/partner-debt/partners/{DUAL_MST}/aliases",
        json={"alias_type": "keyword", "alias_value": "TU KHOA THU", "run_rematch": False},
    )
    assert al_post.status_code == 200
    al_id = al_post.json()["alias"]["id"]
    al_del = debt_client.delete(f"/api/partner-debt/aliases/{al_id}")
    assert al_del.status_code == 200

    # Clean up learned alias test effect on DUAL_MST via DELETE /aliases/{id} + rematch after checking dual ledger
    # 6. Auto-reconcile idempotency on TTP
    rec1 = debt_client.post(f"/api/partner-debt/partners/{TTP_MST}/auto-reconcile", json={"ledger_type": "ar_131", "from_date": "2026-01-01", "to_date": "2026-12-31"})
    assert rec1.status_code == 200
    assert rec1.json()["created_allocations"] >= 1
    rec2 = debt_client.post(f"/api/partner-debt/partners/{TTP_MST}/auto-reconcile", json={"ledger_type": "ar_131", "from_date": "2026-01-01", "to_date": "2026-12-31"})
    assert rec2.status_code == 200
    assert rec2.json()["created_allocations"] == 0

    # 7. Dual-role partner + mirror offset_131_331 + manual opening anchor
    off_resp = debt_client.post(
        f"/api/partner-debt/partners/{DUAL_MST}/manual-entries",
        json={
            "ledger_type": "ar_131",
            "entry_date": "2026-06-10",
            "entry_kind": "offset_131_331",
            "amount": 10_000_000,
            "description": "Bien ban bu tru 131-331",
            "mirror_other_ledger": True,
        },
    )
    assert off_resp.status_code == 200
    assert off_resp.json()["mirrored_entry_id"] is not None
    dual_ap = debt_client.get(
        f"/api/partner-debt/partners/{DUAL_MST}?from_date=2026-01-01&to_date=2026-12-31&ledger_type=ap_331"
    ).json()
    assert dual_ap["summary"]["closing_net"] == 0

    ob_resp = debt_client.put(
        f"/api/partner-debt/partners/{DUAL_MST}/opening-balance",
        json={"ledger_type": "ap_331", "as_of_date": "2025-12-31", "opening_credit": 5_000_000, "note": "Chot BCTC 2025"},
    )
    assert ob_resp.status_code == 200
    dual_ap_2 = debt_client.get(
        f"/api/partner-debt/partners/{DUAL_MST}?from_date=2026-01-01&to_date=2026-12-31&ledger_type=ap_331"
    ).json()
    assert dual_ap_2["summary"]["opening_net"] == 5_000_000
    assert dual_ap_2["summary"]["closing_net"] == 5_000_000

    # 8. Excel export
    xlsx_resp = debt_client.get(
        f"/api/partner-debt/export-excel?mst={TTP_MST}&ledger_type=ar_131&from_date=2026-01-01&to_date=2026-12-31"
    )
    assert xlsx_resp.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_resp.content))
    assert "Tong hop Cong no" in wb.sheetnames
    assert "So chi tiet" in wb.sheetnames

    # 9. PDF export creates Document ready to sign
    pdf_resp = debt_client.post(
        f"/api/partner-debt/partners/{TTP_MST}/export-pdf",
        json={"ledger_type": "ar_131", "from_date": "2026-01-01", "to_date": "2026-12-31"},
    )
    assert pdf_resp.status_code == 200, pdf_resp.text
    pdf_info = pdf_resp.json()
    assert pdf_info["filename"].endswith(".pdf")

    gen = get_session()
    db = next(gen)
    try:
        doc = db.get(Document, pdf_info["document_id"])
        assert doc is not None
        assert doc.doc_type == "doi_chieu_cong_no"
        assert doc.signed is False
    finally:
        gen.close()


def test_individuals_piecework_and_payroll_reconciliation(debt_client):
    gen = get_session()
    db = next(gen)
    try:
        # Remove startup demo seed rows in isolated tmp_path DB for deterministic totals
        db.query(PieceworkContract).delete()
        db.query(PieceworkContractor).delete()
        db.commit()

        # Seed Huỳnh Đức Nhâm as PayrollEmployee + seed PieceworkContractor sharing his STK 101872057703 (like demo CTV-DUNG-8231)
        emp_khanh = PayrollEmployee(code="HR-KHANH", name="Ngô Huỳnh Ngọc Khánh", position="GD")
        emp_nham = PayrollEmployee(code="HR-NHAM", name="Huỳnh Đức Nhâm", position="NV")
        emp_trial = PayrollEmployee(code="HR-TRIAL", name="THỬ VIỆC", position="")
        db.add_all([emp_khanh, emp_nham, emp_trial])
        db.flush()

        p_imp = PayrollImport(month="2026-05", filename="luong_test.xlsx", sha256="test_sha_2026_05")
        db.add(p_imp)
        db.flush()

        # Monthly statements for 2026-01 & 2026-05
        db.add_all([
            PayrollStatement(
                employee_id=emp_khanh.id,
                month="2026-01",
                source_import_id=p_imp.id,
                is_current=True,
                gross_income=23_700_000,
                pit_withheld=0,
                net_payable=23_122_500,
            ),
            PayrollStatement(
                employee_id=emp_khanh.id,
                month="2026-05",
                source_import_id=p_imp.id,
                is_current=True,
                gross_income=20_650_000,
                pit_withheld=0,
                net_payable=20_072_500,
            ),
            PayrollStatement(
                employee_id=emp_nham.id,
                month="2026-01",
                source_import_id=p_imp.id,
                is_current=True,
                gross_income=17_650_000,
                pit_withheld=0,
                net_payable=17_072_500,
            ),
        ])

        # Seed contractor colliding on Nhâm's salary account
        db.add(
            PieceworkContractor(
                code="CTV-COLLIDE",
                name="Hoàng Văn Dũng",
                id_card="014095008231",
                bank_account="101872057703",
                bank_name="VietinBank",
            )
        )

        # Piecework contracts (Loc: 2 bank paid + 1 unpaid; Nam: cash completed; Le: unpaid bank_transfer)
        db.add_all([
            PieceworkContract(
                contract_code="01102026-04/HĐGK-INUT-RK3528",
                contract_type="gia_cong",
                contract_date="2026-10-01",
                worker_name="Huỳnh Đức Lộc",
                worker_id_card="054206009127",
                worker_bank_account="0343323746",
                payment_method="bank_transfer",
                total_amount=4_900_000,
                net_amount=4_900_000,
                status="completed",
                portal_token="tok-loc-1",
            ),
            PieceworkContract(
                contract_code="31102026-06/HĐGK-INUT-VIETHUNGPOWER",
                contract_type="thi_cong",
                contract_date="2026-10-31",
                worker_name="Huỳnh Đức Lộc",
                worker_id_card="054206009127",
                worker_bank_account="0343323746",
                payment_method="bank_transfer",
                total_amount=4_999_999,
                net_amount=4_999_999,
                status="completed",
                portal_token="tok-loc-2",
            ),
            PieceworkContract(
                contract_code="10112026-07/HĐGK-INUT-PYMID-NEBI",
                contract_type="thi_cong",
                contract_date="2026-11-10",
                worker_name="Huỳnh Đức Lộc",
                worker_id_card="054206009127",
                worker_bank_account="0343323746",
                payment_method="bank_transfer",
                total_amount=1_000_000,
                net_amount=1_000_000,
                status="pending_docs",
                portal_token="tok-loc-3",
            ),
            PieceworkContract(
                contract_code="01102026-05/HĐGK-INUT-KN",
                contract_type="thi_cong",
                contract_date="2026-10-01",
                worker_name="Phạm Đức Nam",
                worker_id_card="066201012256",
                payment_method="cash",
                total_amount=4_999_999,
                net_amount=4_999_999,
                status="completed",
                portal_token="tok-nam-1",
            ),
            PieceworkContract(
                contract_code="10112026-INUT-30NGUYENHUE",
                contract_type="mua_ban_ca_nhan",
                contract_date="2026-11-10",
                worker_name="Lê Thị Bích Lệ",
                worker_id_card="046170009832",
                worker_bank_account="046170009832",
                payment_method="bank_transfer",
                total_amount=9_000_000,
                net_amount=9_000_000,
                status="pending_docs",
                portal_token="tok-le-1",
            ),
            PieceworkContract(
                contract_code="15112026-MB-TEST",
                contract_type="mua_ban_ca_nhan",
                contract_date="2026-11-15",
                project_name="Sân Test Cá Nhân",
                worker_name="Nguyễn Văn Bán",
                worker_id_card="079090000111",
                worker_bank_account="8888777766",
                payment_method="bank_transfer",
                total_amount=3_000_000,
                net_amount=3_000_000,
                status="completed",
                portal_token="tok-ban-1",
            ),
        ])
        db.commit()
    finally:
        gen.close()

    stmt_bytes = _make_tcb_workbook_bytes(
        period_label="Từ ngày 01/11/2025 đến 30/11/2026",
        opening_balance=300_000_000,
        closing_balance=300_000_000 - (
            5_680_000 + 12_322_500 + 23_212_500 + 17_072_500 + 21_742_500 + 19_982_500 - 21_742_500
            + 4_900_000 + 4_999_999 - 3_000_000
        ),
        tx_rows_oldest_first=[
            ("11/11/2025", "FT253150001", "VCB", "0972768491", "NGO HUYNH NGOC KHANH", "Tra luong thang 11 nam 2025", 5_680_000, 0),
            ("06/01/2026", "FT260060001", "VCB", "0972768491", "NGO HUYNH NGOC KHANH", "Chuyen khoan tien luong t12-2025", 12_322_500, 0),
            ("27/01/2026", "FT260270001", "VCB", "0972768491", "NGO HUYNH NGOC KHANH", "Chuyen khoan tien luong t1 2026", 23_212_500, 0),
            ("27/01/2026", "FT260270002", "CTG", "101872057703", "HUYNH DUC NHAM", "Chuyen khoan tien luong thuong t1 2026", 17_072_500, 0),
            ("27/05/2026", "FT261470001", "VCB", "0972768491", "NGO HUYNH NGOC KHANH", "Chuyen khoan luong t5 2026", 21_742_500, 0),
            ("27/05/2026", "FT261470002", "VCB", "0972768491", "NGO HUYNH NGOC KHANH", "Chuyen khoan luong t5 2026", 19_982_500, 0),
            ("27/05/2026", "FT261470003", "VCB", "0972768491", "", "NGO HUYNH NGOC KHANH chuyen lai tie n luong vi chuyen khoan nham so tie n cho cty inut", 0, 21_742_500),
            ("14/10/2026", "FT262870001", "CTG", "0343323746", "HUYNH DUC LOC 109882264689", "INUT tt HDGK 0110202604 ky 0110 HUYNH DUC LOC", 4_900_000, 0),
            ("07/11/2026", "FT263110001", "CTG", "0343323746", "HUYNH DUC LOC 109882264689", "INUT tt HDGK 3110202606 ky 3110 HUYNH DUC LOC", 4_999_999, 0),
            ("16/11/2026", "FT263200001", "VCB", "8888777766", "NGUYEN VAN BAN", "Thu tien 15112026MBTEST NGUYEN VAN BAN", 0, 3_000_000),
        ],
    )
    imp = debt_client.post(
        "/api/partner-debt/bank-statements/import",
        files={"file": ("indiv.xlsx", stmt_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert imp.status_code == 200, imp.text

    # Verify raw categories on bank transactions
    txs_resp = debt_client.get("/api/partner-debt/bank-transactions?limit=200").json()["items"]
    by_ref = {t["reference_number"]: t for t in txs_resp}
    assert by_ref["FT253150001"]["category"] == "payroll"
    assert by_ref["FT260270002"]["category"] == "payroll"  # Not hijacked by seed PieceworkContractor on 101872057703
    assert by_ref["FT261470003"]["category"] == "payroll_refund"
    assert by_ref["FT262870001"]["category"] == "piecework"
    assert by_ref["FT263110001"]["category"] == "piecework"
    assert by_ref["FT263200001"]["category"] == "personal_sale_ar"

    # Verify corporate MST summary is unaffected (0 unmapped, no individuals mixed into MST ledger)
    summ = debt_client.get("/api/partner-debt/summary?from_date=2026-01-01&to_date=2026-12-31").json()
    assert summ["kpi"]["unmapped_bank_tx_count"] == 0
    assert not any("Lộc" in it["name"] or "Khánh" in it["name"] for it in summ["items"])

    # Verify /api/partner-debt/individuals
    ind = debt_client.get("/api/partner-debt/individuals?from_date=2026-01-01&to_date=2026-12-31")
    assert ind.status_code == 200, ind.text
    kpi = ind.json()["kpi"]
    assert kpi["piecework_owing_total"] == 1_000_000
    assert kpi["piecework_worker_count"] == 2
    assert kpi["personal_sales_total"] == 12_000_000
    assert kpi["personal_sales_collected"] == 3_000_000
    assert kpi["personal_sales_receivable"] == 9_000_000
    assert kpi["personal_sales_buyer_count"] == 2
    assert kpi["total_individual_owing"] == 1_000_000

    data = ind.json()
    loc = next(w for w in data["piecework_workers"] if w["name"] == "Huỳnh Đức Lộc")
    assert loc["total_net"] == 10_899_999
    assert loc["paid_bank"] == 9_899_999
    assert loc["closing_net"] == 1_000_000

    assert not any(w["name"] == "Lê Thị Bích Lệ" for w in data["piecework_workers"])

    nam = next(w for w in data["piecework_workers"] if w["name"] == "Phạm Đức Nam")
    assert nam["paid_cash"] == 4_999_999
    assert nam["closing_net"] == 0

    le = next(b for b in data["personal_sales_buyers"] if b["name"] == "Lê Thị Bích Lệ")
    assert le["total_value"] == 9_000_000
    assert le["collected_total"] == 0
    assert le["closing_net"] == 9_000_000
    assert le["status"] == "owing"

    khanh = next(e for e in data["payroll_employees"] if e["name"] == "Ngô Huỳnh Ngọc Khánh")
    assert khanh["total_net_payable"] == 43_195_000
    assert khanh["paid_for_period"] == 43_195_000
    assert khanh["prior_period_paid"] == 12_322_500
    assert khanh["refund_total"] == 21_742_500
    assert khanh["closing_net"] == 0

    nham = next(e for e in data["payroll_employees"] if e["name"] == "Huỳnh Đức Nhâm")
    assert nham["total_net_payable"] == 17_072_500
    assert nham["paid_for_period"] == 17_072_500
    assert nham["closing_net"] == 0


def test_card_pos_shopee_and_refund_reconciliation(debt_client):
    gen = get_session()
    db = next(gen)
    try:
        db.add(
            InvPurchase(
                ngay="2025-12-29",
                ky_hieu="K25TAB",
                so_hd="1155666",
                mst_ban="0106773786",
                ten_ban="CÔNG TY TNHH SHOPEE",
                tong_tien=29_000,
                status="active",
            )
        )
        db.commit()
    finally:
        gen.close()

    stmt_bytes = _make_tcb_workbook_bytes(
        period_label="Từ ngày 01/12/2025 đến 31/07/2026",
        opening_balance=100_000_000,
        closing_balance=100_000_000 - (11_531_000 + 12_246_000 - 11_531_000 - 12_246_000 + 4_877_660 + 2_820_000 - 2_820_000),
        tx_rows_oldest_first=[
            ("02/04/2026", "FT26092524078172", "ACB", "77997799168", "CONG TY CO PHAN PHAT TRIEN CONG NGHE SO VIETNAM", "Chuyen khoan mua them f5d ve kiem thu firmware inut", 2_820_000, 0),
            ("02/04/2026", "FT26092A01035774", "ACB", ".", "_ACB HOI SO", "(B/O ACB HOI SO) 23655 Hoan Tra LCC 10003923 Ngay 02/04/2026 do Sai ten DVH FT26092524078172", 0, 2_820_000),
            ("01/06/2026", "FT26152814301200", "TCB", "VND1500200270001", "", "GD THE QUA POS SO THE 402156...7668 NGAY 01/06/2026 TAI Shopee 19001221 VN APPCODE 559944 TID R2410896", 11_531_000, 0),
            ("10/06/2026", "FT26161498537678", "TCB", "VND1500200110001", ".", "GD CREDIT/REV APP: 052519 ARN: 7846 05 TAI Shopee SO THE 402156XXXXXX76 68", 0, 11_531_000),
            ("08/07/2026", "FT26189750336387", "TCB", "VND1500200270001", "", "GD THE TREN INTERNET SO THE 402156...7668 NGAY 08/07/2026 TAI Alibaba.com Luxembourg LU APPCODE 573689", 4_877_660, 0),
            ("15/07/2026", "FT26196601325780", "TCB", "VND1500200270001", "", "GD THE QUA POS SO THE 402156...7668 NGAY 15/07/2026 TAI Shopee 19001221 VN APPCODE 771880 TID R2410896", 12_246_000, 0),
            ("20/07/2026", "FT26201030850348", "TCB", "VND1500200110001", ".", "GD CREDIT/REV APP: 067799 ARN: 5102 06 TAI Shopee SO THE 402156XXXXXX76 68", 0, 12_246_000),
        ],
    )
    imp = debt_client.post(
        "/api/partner-debt/bank-statements/import",
        files={"file": ("card_pos.xlsx", stmt_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert imp.status_code == 200, imp.text

    txs_resp = debt_client.get("/api/partner-debt/bank-transactions?limit=200").json()["items"]
    by_ref = {t["reference_number"]: t for t in txs_resp}
    assert by_ref["FT26152814301200"]["category"] == "card_payment"
    assert by_ref["FT26152814301200"]["partner_mst_norm"] == ""
    assert by_ref["FT26196601325780"]["category"] == "card_payment"
    assert by_ref["FT26161498537678"]["category"] == "card_refund"
    assert by_ref["FT26201030850348"]["category"] == "card_refund"
    assert by_ref["FT26189750336387"]["category"] == "card_payment"
    assert by_ref["FT26092524078172"]["category"] == "internal_transfer"
    assert by_ref["FT26092A01035774"]["category"] == "internal_transfer"

    summ = debt_client.get("/api/partner-debt/summary?ledger_type=ap_331&from_date=2026-01-01&to_date=2026-12-31").json()
    shopee_item = next(it for it in summ["items"] if it["mst_norm"] == "0106773786")
    assert shopee_item["gross_paid"] == 0
    assert shopee_item["closing_net"] == 29_000

    recon = debt_client.get("/api/partner-debt/card-reconciliation?from_date=2026-01-01&to_date=2026-12-31")
    assert recon.status_code == 200, recon.text
    rc = recon.json()
    kpi = rc["kpi"]
    assert kpi["debit_count"] == 3
    assert kpi["debit_total"] == 28_654_660
    assert kpi["refund_count"] == 2
    assert kpi["refund_total"] == 23_777_000
    assert kpi["paired_count"] == 2
    assert kpi["paired_total"] == 23_777_000
    assert kpi["net_spend_total"] == 4_877_660
    assert kpi["unmatched_refund_count"] == 0
    assert len(rc["pairs"]) == 2
    assert len(rc["open_debits"]) == 1
    assert len(rc["unmatched_refunds"]) == 0

    m_shopee = next(m for m in rc["merchants"] if m["merchant_key"] == "shopee")
    assert m_shopee["status"] == "refunded_all"
    assert m_shopee["net_spend"] == 0

    m_alibaba = next(m for m in rc["merchants"] if m["merchant_key"] == "alibaba")
    assert m_alibaba["status"] == "net_spend"
    assert m_alibaba["net_spend"] == 4_877_660


def test_customs_import_usd_and_alibaba_reconciliation(debt_client):
    gen = get_session()
    db = next(gen)
    try:
        d1 = InvCustomsDecl(
            so_to_khai="108286660050",
            ngay_dang_ky="2026-05-28",
            nguoi_xk="SHENZHEN HAOYU TECHNOLOGY CO., LTD",
            nuoc_xk="CN",
            so_hoa_don="A - VN01/230426/26NNH001",
            ngay_hoa_don="2026-04-26",
            nguyen_te="USD",
            tri_gia_nt=1530.0,
            phi_ship_nt=50.0,
            ti_gia=26161.0,
            tri_gia_tinh_thue=41_334_380.0,
            tong_thue_nk=0.0,
            tong_thue_vat=3_306_750.0,
            status="posted",
        )
        d2 = InvCustomsDecl(
            so_to_khai="108441630360",
            ngay_dang_ky="2026-07-16",
            nguoi_xk="XIAMEN HAICHUAN RUNZE IOT CO., LTD",
            nuoc_xk="CN",
            so_hoa_don="A - PI-INUT-26003",
            ngay_hoa_don="2026-07-08",
            nguyen_te="USD",
            tri_gia_nt=145.0,
            phi_ship_nt=30.0,
            ti_gia=26111.0,
            tri_gia_tinh_thue=4_569_425.0,
            tong_thue_nk=0.0,
            tong_thue_vat=365_554.0,
            status="posted",
        )
        db.add_all([d1, d2])
        db.flush()

        src = db.query(InvCustomsDriveSource).filter_by(year=2026).first()
        if src is None:
            src = InvCustomsDriveSource(year=2026, folder_id="drv-src-2026", enabled=True)
            db.add(src)
            db.flush()

        f_linked = InvCustomsDriveFolder(
            source_id=src.id,
            drive_folder_id="drv-f-26003",
            name="Cảm biến mực nước - Không tiếp xúc",
            path="Cảm biến mực nước - Không tiếp xúc",
            customs_id=d2.id,
            link_status="linked",
            dossier_status="complete",
        )
        f_wait = InvCustomsDriveFolder(
            source_id=src.id,
            drive_folder_id="drv-f-rain",
            name="Cảm biến lượng mưa - nhiễu 0.2mm",
            path="Cảm biến lượng mưa - nhiễu 0.2mm",
            customs_id=None,
            link_status="waiting_declaration",
            dossier_status="missing_documents",
        )
        db.add_all([f_linked, f_wait])
        db.flush()

        db.add_all([
            InvCustomsDriveDocument(
                folder_id=f_linked.id,
                drive_file_id="doc-debit-1",
                name="DebitNote08.07.2026.pdf",
                kind="payment",
                extracted_text="So giao dich FT26189750336387 VND 4,877,660",
            ),
            InvCustomsDriveDocument(
                folder_id=f_wait.id,
                drive_file_id="doc-debit-2",
                name="DebitNote22.07.2026.pdf",
                kind="payment",
                extracted_text="So giao dich FT26203464088120 VND 3,820,690",
            ),
        ])
        db.commit()
    finally:
        gen.close()

    stmt_bytes = _make_tcb_workbook_bytes(
        period_label="Từ ngày 01/04/2026 đến 30/11/2026",
        opening_balance=500_000_000,
        closing_balance=500_000_000 - (
            41_661_440 + 3_306_750 + 20_000 + 4_877_660 + 365_554 + 20_000 + 3_820_690 + 35_335_440
        ),
        tx_rows_oldest_first=[
            ("29/04/2026", "FT26119802245754", "TCB", "19040068677011", "INUT TECHNOLOGY DEVELOPMENT AND INVESTMENT JOINT STOCK COMPANY", "OT1777429455XCFR ty gia 26368 so tien mua 1580 USD noi dung thanh toan: INUTJSC PAYMENT FOR COMMERCIAL INVOICE 26NNH001", 41_661_440, 0),
            ("01/06/2026", "FT261529990001", "KB", "711102995431", "KBNN", "HQDT+ID0+MST4401053694+TK10828666 005+TM1702+T3306750", 3_306_750, 0),
            ("01/06/2026", "FT261529990002", "KB", "351102995431", "KBNN", "HQDT+ID0+MST4401053694+TK10828666 005+TM2663+T20000", 20_000, 0),
            ("08/07/2026", "FT26189750336387", "TCB", "VND1500200270001", "", "GD THE TREN INTERNET SO THE 402156...7668 NGAY 08/07/2026 TAI Alibaba.com Luxembourg LU APPCODE 573689", 4_877_660, 0),
            ("17/07/2026", "FT261989990001", "KB", "711102995431", "KBNN", "HQDT+ID0+MST4401053694+TK10844163 036+TM1702+T365554", 365_554, 0),
            ("17/07/2026", "FT261989990002", "KB", "351102995431", "KBNN", "HQDT+ID0+MST4401053694+TK10844163 036+TM2663+T20000", 20_000, 0),
            ("22/07/2026", "FT26203464088120", "TCB", "VND1500200270001", "", "GD THE TREN INTERNET SO THE 402156...7668 NGAY 22/07/2026 TAI Alibaba.com Luxembourg LU APPCODE 981619", 3_820_690, 0),
            ("12/11/2026", "FT26316493356450", "TCB", "19040068677011", "INUT TECHNOLOGY DEVELOPMENT AND INVESTMENT JOINT STOCK COMPANY", "OT1794448777FKEX ty gia 25830 so tien mua 1368 USD noi dung thanh toan: INUTJSC PAYMENT FOR COMMERCIAL INVOICE 26NNH004", 35_335_440, 0),
        ],
    )
    imp = debt_client.post(
        "/api/partner-debt/bank-statements/import",
        files={"file": ("customs_fx.xlsx", stmt_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert imp.status_code == 200, imp.text

    txs_resp = debt_client.get("/api/partner-debt/bank-transactions?limit=200").json()["items"]
    by_ref = {t["reference_number"]: t for t in txs_resp}
    assert by_ref["FT26119802245754"]["category"] == "import_payment"
    assert by_ref["FT26316493356450"]["category"] == "import_payment"
    assert by_ref["FT26189750336387"]["category"] == "card_payment"

    summ = debt_client.get("/api/partner-debt/summary?from_date=2026-01-01&to_date=2026-12-31").json()
    assert summ["kpi"]["unmapped_bank_tx_count"] == 0

    res = debt_client.get("/api/partner-debt/customs-reconciliation?from_date=2026-01-01&to_date=2026-12-31")
    assert res.status_code == 200, res.text
    rc = res.json()
    kpi = rc["kpi"]
    assert kpi["decl_count"] == 2
    assert kpi["matched_decl_count"] == 2
    assert kpi["tt_matched_count"] == 1
    assert kpi["card_matched_count"] == 1
    assert kpi["unpaid_decl_count"] == 0
    assert kpi["tax_paid_decl_count"] == 2
    assert kpi["in_transit_count"] == 2
    assert kpi["in_transit_paid_vnd"] == 39_156_130

    d_haoyu = next(d for d in rc["declarations"] if d["so_to_khai"] == "108286660050")
    assert d_haoyu["payment_channel"] == "tt_usd"
    assert d_haoyu["paid_fx_amount"] == 1580.0
    assert d_haoyu["paid_bank_vnd"] == 41_661_440
    assert d_haoyu["customs_tax_paid"] == 3_306_750

    d_xiamen = next(d for d in rc["declarations"] if d["so_to_khai"] == "108441630360")
    assert d_xiamen["payment_channel"] == "card_alibaba"
    assert d_xiamen["paid_bank_vnd"] == 4_877_660

    tr_rain = next(t for t in rc["in_transit_payments"] if t["reference_number"] == "FT26203464088120")
    assert tr_rain["folder_name"] == "Cảm biến lượng mưa - nhiễu 0.2mm"


def test_canonical_vietnamese_name_invoice_amt_and_mistaken_credit_matching(debt_client):
    gen = get_session()
    db = next(gen)
    try:
        db.add_all([
            InvPurchase(
                ngay="2026-11-28",
                ky_hieu="1C26TMN",
                so_hd="10",
                mst_ban="0318867669",
                ten_ban="CÔNG TY CỔ PHẦN PHÁT TRIỂN ỨNG DỤNG CÔNG NGHỆ MỚI VN",
                tong_tien=2_730_000,
                status="active",
            ),
            InvPurchase(
                ngay="2026-04-21",
                ky_hieu="1C26TMA",
                so_hd="11",
                mst_ban="0316022507",
                ten_ban="CÔNG TY CỔ PHẦN PHÁT TRIỂN ỨNG DỤNG CÔNG NGHỆ MỚI",
                tong_tien=3_225_000,
                status="active",
            ),
            InvPurchase(
                ngay="2025-06-09",
                ky_hieu="1C25TMB",
                so_hd="12",
                mst_ban="0316924600",
                ten_ban="CÔNG TY TNHH THƯƠNG MẠI DỊCH VỤ PHÁT TRIỂN ỨNG DỤNG CÔNG NGHỆ MỚI",
                tong_tien=20_042_000,
                status="active",
            ),
            InvPurchase(
                ngay="2026-08-06",
                ky_hieu="1C26TCS",
                so_hd="15",
                mst_ban="0318495428",
                ten_ban="CÔNG TY CỔ PHẦN PHÁT TRIỂN THIẾT BỊ CÔNG NGHỆ SỐ VIỆT NAM",
                tong_tien=750_000,
                status="active",
            ),
            InvPurchase(
                ngay="2026-09-24",
                ky_hieu="1C26TEF",
                so_hd="19320",
                mst_ban="0102519041",
                ten_ban="Công ty Cổ phần Công nghệ Tin học EFY Việt Nam",
                tong_tien=350_000,
                status="active",
            ),
            InvPurchase(
                ngay="2026-06-03",
                ky_hieu="1C26TTD",
                so_hd="1",
                mst_ban="0319401528",
                ten_ban="CÔNG TY TNHH ĐIỆN TỬ TD",
                tong_tien=816_480,
                status="active",
            ),
            InvPurchase(
                ngay="2026-05-26",
                ky_hieu="1C26TTT",
                so_hd="00000110",
                mst_ban="0105385702",
                ten_ban="CÔNG TY TNHH PHÁT TRIỂN THƯƠNG MẠI VÀ DỊCH VỤ QUỐC TẾ T&T",
                tong_tien=11_718_000,
                status="active",
            ),
            IhoadonInvoice(
                external_id="ln-2025-10",
                invoice_number="10",
                invoice_series="C25TLN",
                invoice_date="2025-09-09",
                buyer_tax_code="4101023233",
                buyer_tax_code_norm="4101023233",
                buyer_name="CÔNG TY TNHH THƯƠNG MẠI - DỊCH VỤ TIN HỌC VÀ QUẢNG CÁO LONG NHÂN",
                status="DA_XUAT",
                total_payment=5_700_000,
            ),
            IhoadonInvoice(
                external_id="king-2026-2",
                invoice_number="2",
                invoice_series="C26TK",
                invoice_date="2026-02-03",
                buyer_tax_code="4601638588",
                buyer_tax_code_norm="4601638588",
                buyer_name="CÔNG TY CỔ PHẦN DỊCH VỤ VÀ THƯƠNG MẠI THE KING",
                status="DA_XUAT",
                total_payment=22_000_000,
            ),
        ])
        db.commit()
    finally:
        gen.close()

    stmt_bytes = _make_tcb_workbook_bytes(
        period_label="Từ ngày 01/06/2025 đến 30/11/2026",
        opening_balance=200_000_000,
        closing_balance=200_000_000 - (
            20_042_000 - 5_700_000 - 22_000_000 - 22_000_000 + 22_000_000 + 3_225_000
            + 11_718_000 + 816_480 + 750_000 + 350_000 + 2_730_000
        ),
        tx_rows_oldest_first=[
            ("09/06/2025", "FT251600001", "TCB", "9999777168", "CTY TNHH TMDV PHAT TRIEN UNG DUNG CONG NGHE MOI", "Chuyen khoan mua cam", 20_042_000, 0),
            ("08/10/2025", "FT252810001", "TCB", "VND1500266660010", "Cty TNHH TM-DV-TH &amp; QC Long Nhan", "Long Nhan thanh toan", 0, 5_700_000),
            ("03/02/2026", "FT260340001", "ACB", "110604832688", "CTCP DICH VU VA TM THE KING", "(B/O CTCP DICH VU VA TM THE KING) TT tien hang", 0, 22_000_000),
            ("03/02/2026", "FT260340002", "TCB", "0923016789", "", "The King Luxury Club chuyen khoan nhanh qua Zalo", 0, 22_000_000),
            ("03/02/2026", "FT260340003", "TCB", "0923016789", "TONG VAN CHUNG", "Hoan tra giao dich chuyen khoan nham", 22_000_000, 0),
            ("21/04/2026", "FT261110001", "TCB", "7778168", "CONG TY CP PHAT TRIEN UNG DUNG CONG NGHE MOI", "Chuyen khoan mua cam", 3_225_000, 0),
            ("26/05/2026", "FT261460001", "TCB", "19039129720012", "TT INTERNATIONAL SERVICE AND TRADI NG DEVELOPMENT COMPANY LIMITED", "Chuyen khoan 2605-OPI-BG-2026", 11_718_000, 0),
            ("03/06/2026", "FT261540001", "TCB", "152899", "TD ELECTRONIC COMPANY LIMITED", "4401053694 mua hang S26063483", 816_480, 0),
            ("06/08/2026", "FT262180001", "TCB", "77997799168", "CONG TY CP PHAT TRIEN TBI CONG NGHE SO VIET NAM", "Chuyen khoan mua cam", 750_000, 0),
            ("24/09/2026", "FT262670001", "CTG", "111000178399", "CTY CP CONG NGHE TIN HOC EFY VN", "Goi gia han hoa don dien tu", 350_000, 0),
            ("28/11/2026", "FT26332351990488", "TCB", "77799168", "CONG TY CP PHAT TRIEN UNG DUNG CONG NGHE MOI VN", "Chuyen khoan mua camera", 2_730_000, 0),
        ],
    )
    imp = debt_client.post(
        "/api/partner-debt/bank-statements/import",
        files={"file": ("canon_names.xlsx", stmt_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert imp.status_code == 200, imp.text

    txs_resp = debt_client.get("/api/partner-debt/bank-transactions?limit=200").json()["items"]
    by_ref = {t["reference_number"]: t for t in txs_resp}
    assert by_ref["FT251600001"]["partner_mst_norm"] == "0316924600"
    assert by_ref["FT261110001"]["partner_mst_norm"] == "0316022507"
    assert by_ref["FT26332351990488"]["partner_mst_norm"] == "0318867669"
    assert by_ref["FT26332351990488"]["category"] == "partner_ap"
    assert by_ref["FT252810001"]["partner_mst_norm"] == "4101023233"
    assert by_ref["FT260340001"]["partner_mst_norm"] == "4601638588"
    assert by_ref["FT260340001"]["category"] == "partner_ar"
    assert by_ref["FT260340002"]["category"] == "internal_transfer"
    assert by_ref["FT260340003"]["category"] == "internal_transfer"
    assert by_ref["FT261460001"]["partner_mst_norm"] == "0105385702"
    assert by_ref["FT261540001"]["partner_mst_norm"] == "0319401528"
    assert by_ref["FT262180001"]["partner_mst_norm"] == "0318495428"
    assert by_ref["FT262670001"]["partner_mst_norm"] == "0102519041"

    summ = debt_client.get("/api/partner-debt/summary?from_date=2026-01-01&to_date=2026-12-31").json()
    assert summ["kpi"]["unmapped_bank_tx_count"] == 0


def test_pymid_vi_en_mistaken_transfer_and_2025_opening_zero_cutoff(debt_client):
    """Kiem tra:
    1) PYMID TNHH (+3.642.960) <-> PYMID COMPANY LIMITED (-3.642.960) & token-only fallback deu la internal_transfer;
    2) Bulk-zero chot so du cuoi 2025 = 0 (tru TTP 2800817718 ar_131) loai bo hoan toan du no ao tu 2025 nhung giu nguyen so 2025 & hoa don TTP;
    3) unmapped_bank_tx_count theo dung ky from_date..to_date va hide_bank_fees an ca VCB (0100112437-*).
    """
    gen = get_session()
    db = next(gen)
    try:
        db.add_all([
            IhoadonInvoice(
                external_id="pymid-2026-18",
                invoice_number="18",
                invoice_series="C26TPK",
                invoice_date="2026-07-06",
                buyer_tax_code="0313610275",
                buyer_tax_code_norm="0313610275",
                buyer_name="CÔNG TY TNHH PYMID",
                status="DA_XUAT",
                total_payment=1_000_000,
            ),
            IhoadonInvoice(
                external_id="yennhat-2025-9",
                invoice_number="9",
                invoice_series="C25TPK",
                invoice_date="2025-12-05",
                buyer_tax_code="3401182514",
                buyer_tax_code_norm="3401182514",
                buyer_name="CÔNG TY TNHH YẾN NHẤT 2025",
                status="DA_XUAT",
                total_payment=33_000_000,
            ),
            InvPurchase(
                ngay="2025-12-01",
                ky_hieu="1C25TAD",
                so_hd="100",
                mst_ban="5500649200",
                ten_ban="CTY TNHH ACTIVE 2026",
                tong_tien=31_493_000,
                status="active",
            ),
            InvPurchase(
                ngay="2026-10-15",
                ky_hieu="1C26TAD",
                so_hd="200",
                mst_ban="5500649200",
                ten_ban="CTY TNHH ACTIVE 2026",
                tong_tien=10_000_000,
                status="active",
            ),
            InvPurchase(
                ngay="2026-01-24",
                ky_hieu="1C26TVB",
                so_hd="51660",
                mst_ban="0100112437-075",
                ten_ban="Ngân hàng TMCP Ngoại thương Việt Nam - Chi nhánh Phú Yên",
                tong_tien=22_000,
                status="active",
            ),
        ])
        db.commit()
    finally:
        gen.close()

    stmt_bytes = _make_tcb_workbook_bytes(
        period_label="Từ ngày 01/12/2025 đến 30/11/2026",
        opening_balance=100_000_000,
        closing_balance=287_428_000,
        tx_rows_oldest_first=[
            ("15/12/2025", "FT253490001", "TCB", "111222333", "CONG TY TNHH UNMAPPED 2025", "Chuyen khoan nam 2025", 500_000, 0),
            ("16/12/2025", "FT253500001", "TCB", "14021809266869", "TPC JOIN STOCK COMPANY .", "Thanh toan HD 20", 0, 28_512_000),
            ("05/01/2026", "FT260050001", "MB", "444555666", "TAN THANH PHUONG", "TT Hoa don so 21 C25TPK", 0, 168_416_000),
            ("06/07/2026", "FT26187554815912", "TCB", "150912212230", "CONG TY TNHH PYMID", "CONG TY TNHH PYMID chuyen tien", 0, 1_000_000),
            ("22/09/2026", "FT26265686000938", "TCB", "150912212230", "CONG TY TNHH PYMID", "Chuyen tien vao tai khoan", 0, 3_642_960),
            ("22/09/2026", "FT26265545606402", "TCB", "150912212230", "PYMID COMPANY LIMITED", "Hoan tra giao dich chuyen khoan nham", 3_642_960, 0),
            ("23/09/2026", "FT262660001", "TCB", "", "CONG TY TNHH PYMID", "Chuyen nham lan 2", 0, 2_111_000),
            ("23/09/2026", "FT262660002", "TCB", "", "PYMID COMPANY LIMITED", "Hoan tra giao dich chuyen khoan nham", 2_111_000, 0),
            ("15/10/2026", "FT262880001", "TCB", "8888999900", "CTY TNHH ACTIVE 2026", "TT mua hang 2026", 10_000_000, 0),
        ],
    )
    imp = debt_client.post(
        "/api/partner-debt/bank-statements/import",
        files={"file": ("cutoff_pymid.xlsx", stmt_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert imp.status_code == 200, imp.text

    # 1. Both PYMID mistaken-transfer pairs are excluded from AR/AP as internal_transfer
    txs = debt_client.get("/api/partner-debt/bank-transactions?limit=100").json()["items"]
    by_ref = {t["reference_number"]: t for t in txs}
    for ref in ("FT26265686000938", "FT26265545606402", "FT262660001", "FT262660002"):
        assert by_ref[ref]["category"] == "internal_transfer"
        assert by_ref[ref]["partner_mst_norm"] == ""
    assert by_ref["FT26187554815912"]["category"] == "partner_ar"
    assert by_ref["FT26187554815912"]["partner_mst_norm"] == "0313610275"

    # 2. Period-scoped unmapped count & VCB fee hiding
    pre_2026 = debt_client.get("/api/partner-debt/summary?from_date=2026-01-01&to_date=2026-12-31").json()
    assert pre_2026["kpi"]["unmapped_bank_tx_count"] == 0
    pre_2025 = debt_client.get("/api/partner-debt/summary?from_date=2025-01-01&to_date=2025-12-31").json()
    assert pre_2025["kpi"]["unmapped_bank_tx_count"] == 1
    assert not any(it["mst_norm"].startswith("0100112437") for it in pre_2026["items"])

    with_fees = debt_client.get("/api/partner-debt/summary?from_date=2026-01-01&to_date=2026-12-31&hide_bank_fees=false").json()
    assert any(it["mst_norm"] == "0100112437075" for it in with_fees["items"])

    pre_map = {(it["mst_norm"], it["ledger_type"]): it for it in pre_2026["items"]}
    assert pre_map[("3401182514", "ar_131")]["opening_net"] == 33_000_000
    assert pre_map[("5500649200", "ap_331")]["opening_net"] == 31_493_000

    # 3. Bulk-zero 2025-12-31 opening cutoff excluding ONLY TTP (2800817718, ar_131)
    bz = debt_client.post(
        "/api/partner-debt/opening-balances/bulk-zero",
        json={
            "as_of_date": "2025-12-31",
            "exclude_pairs": [{"mst": TTP_MST, "ledger_type": "ar_131"}],
            "source": "bctc",
            "note": "Chốt sổ 2025 = 0, chỉ giữ TTP",
        },
    )
    assert bz.status_code == 200, bz.text
    bz_data = bz.json()
    assert bz_data["skipped_excluded"] == 1
    assert bz_data["created"] >= 3

    post_2026 = debt_client.get("/api/partner-debt/summary?from_date=2026-01-01&to_date=2026-12-31").json()
    post_map = {(it["mst_norm"], it["ledger_type"]): it for it in post_2026["items"]}
    # 2025-only partners vanish from 2026 view
    assert ("3401182514", "ar_131") not in post_map
    assert (ZENO_MST, "ap_331") not in post_map
    # Active 2026 partner resets opening to 0 and shows closing = 0
    act = post_map[("5500649200", "ap_331")]
    assert act["opening_net"] == 0
    assert act["opening_basis"] == "locked_anchor"
    assert act["closing_net"] == 0
    # PYMID has 0 opening, 1M invoice, 1M paid -> closing = 0
    py = post_map[("0313610275", "ar_131")]
    assert py["opening_net"] == 0
    assert py["invoices_total"] == 1_000_000
    assert py["net_paid"] == 1_000_000
    assert py["closing_net"] == 0
    # ONLY TTP keeps 168.416M 2025 carryover and settles against 05/01/2026 receipt
    assert [it["mst_norm"] for it in post_2026["items"] if it["opening_net"] != 0] == [TTP_MST]
    ttp_row = post_map[(TTP_MST, "ar_131")]
    assert ttp_row["opening_net"] == 168_416_000
    assert ttp_row["invoices_total"] == 1_787_880_330
    assert ttp_row["closing_net"] == 1_787_880_330
    ttp_det = debt_client.get(f"/api/partner-debt/partners/{TTP_MST}?ledger_type=ar_131&from_date=2026-01-01&to_date=2026-12-31").json()
    assert any(inv["ref_code"] == "21/C25TPK" and inv["status"] == "paid" for inv in ttp_det["invoices"])

    # Historical 2025 report stays intact
    hist_2025 = debt_client.get("/api/partner-debt/summary?from_date=2025-01-01&to_date=2025-12-31").json()
    hist_map = {(it["mst_norm"], it["ledger_type"]): it for it in hist_2025["items"]}
    assert hist_map[("3401182514", "ar_131")]["closing_net"] == 33_000_000
    assert hist_map[("5500649200", "ap_331")]["closing_net"] == 31_493_000

    # Delete opening anchor restores automatic carryover for 5500649200
    act_det = debt_client.get("/api/partner-debt/partners/5500649200?ledger_type=ap_331&from_date=2026-01-01&to_date=2026-12-31").json()
    ob_id = act_det["opening_balances"][0]["id"]
    del_resp = debt_client.delete(f"/api/partner-debt/partners/5500649200/opening-balance/{ob_id}")
    assert del_resp.status_code == 200
    restored = debt_client.get("/api/partner-debt/summary?from_date=2026-01-01&to_date=2026-12-31").json()
    rest_map = {(it["mst_norm"], it["ledger_type"]): it for it in restored["items"]}
    assert rest_map[("5500649200", "ap_331")]["opening_net"] == 31_493_000


def test_multi_installment_match_and_small_cash_invoice_settlement(debt_client):
    """Kiem tra:
    1) inv_import._extract_labeled_totals doc dung hoa don chiet khau ca chieu xuoi lan chieu dao PDF;
    2) Pass 1B ghep dung hoa don tra lam 2 dot (exact_multi: 12.798M + 12.798M = 25.596M) de giu nguyen cac HD le < 5tr chua TT;
    3) Canh bao small_cash_candidates va API POST /settle-cash-small (+ tinh luy bien & xoa but toan khoi phuc dung con no).
    """
    from app import inv_import

    fwd_txt = (
        "Tổng tiền hàng: 5,385,185\n"
        "Số tiền chiết khấu: 1,651,852\n"
        "Tổng tiền chưa thuế: 3,733,333\n"
        "Thuế suất GTGT: 8% Tiền thuế GTGT: 298,667\n"
        "Tổng tiền thanh toán: 4,032,000\n"
    )
    rev_txt = (
        "5,385,185Tổng tiền hàng: \n"
        "1,651,852Số tiền chiết khấu: \n"
        "3,733,333Tổng tiền chưa thuế: \n"
        "Thuế suất GTGT: 8% 298,667Tiền thuế GTGT: \n"
        "4,032,000Tổng tiền thanh toán: \n"
    )
    assert inv_import._extract_labeled_totals(fwd_txt) == (3_733_333.0, 298_667.0, 4_032_000.0)
    assert inv_import._extract_labeled_totals(rev_txt) == (3_733_333.0, 298_667.0, 4_032_000.0)

    gen = get_session()
    db = next(gen)
    try:
        inv50 = InvPurchase(
            ngay="2026-07-20",
            ky_hieu="C26TNO",
            so_hd="50",
            mst_ban=ZENO_MST,
            ten_ban="CÔNG TY TNHH CÔNG NGHỆ ĐIỆN TỬ ZENOPCB",
            tong_tien=756_000,
            status="posted",
        )
        inv59 = InvPurchase(
            ngay="2026-08-05",
            ky_hieu="C26TNO",
            so_hd="59",
            mst_ban=ZENO_MST,
            ten_ban="CÔNG TY TNHH CÔNG NGHỆ ĐIỆN TỬ ZENOPCB",
            tong_tien=1_782_000,
            status="posted",
        )
        inv69 = InvPurchase(
            ngay="2026-08-26",
            ky_hieu="C26TNO",
            so_hd="69",
            mst_ban=ZENO_MST,
            ten_ban="CÔNG TY TNHH CÔNG NGHỆ ĐIỆN TỬ ZENOPCB",
            tong_tien=25_596_000,
            status="posted",
        )
        db.add_all([inv50, inv59, inv69])
        db.commit()
        inv50_id = inv50.id
        inv59_id = inv59.id
        inv69_id = inv69.id
    finally:
        gen.close()

    # Lock ZENO 2025-12-31 opening = 0 so 2026 tests pure 2026 invoices
    r_ob = debt_client.put(
        f"/api/partner-debt/partners/{ZENO_MST}/opening-balance",
        json={"ledger_type": "ap_331", "as_of_date": "2025-12-31", "opening_debit": 0, "opening_credit": 0, "source": "bctc", "locked": True},
    )
    assert r_ob.status_code == 200, r_ob.text

    stmt_bytes = _make_tcb_workbook_bytes(
        period_label="Từ ngày 01/01/2026 đến 30/11/2026",
        opening_balance=100_000_000,
        closing_balance=100_000_000 - 25_596_000,
        tx_rows_oldest_first=[
            ("31/07/2026", "FT26212740983389", "TCB", "1053907340", "ZENOPCB ELECTRONICS TECHNOLOGY", "Coc 50% don hang Zeno", 12_798_000, 0),
            ("26/08/2026", "FT26238581266981", "TCB", "1053907340", "ZENOPCB ELECTRONICS TECHNOLOGY", "Thanh toan 50% con lai", 12_798_000, 0),
        ],
    )
    imp = debt_client.post(
        "/api/partner-debt/bank-statements/import",
        files={"file": ("zeno_installments.xlsx", stmt_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert imp.status_code == 200, imp.text

    det = debt_client.get(
        f"/api/partner-debt/partners/{ZENO_MST}?ledger_type=ap_331&from_date=2026-01-01&to_date=2026-12-31"
    ).json()
    assert det["summary"]["closing_net"] == 2_538_000
    inv_by_id = {inv["source_id"]: inv for inv in det["invoices"]}
    assert inv_by_id[inv69_id]["match_kind"] == "exact_multi"
    assert inv_by_id[inv69_id]["status"] == "paid"
    assert inv_by_id[inv69_id]["remaining_amount"] == 0
    assert inv_by_id[inv50_id]["remaining_amount"] == 756_000
    assert inv_by_id[inv59_id]["remaining_amount"] == 1_782_000
    assert any(al["code"] == "small_cash_candidates" for al in det["alerts"])

    # 1. Settle single <5M invoice first
    r1 = debt_client.post(
        f"/api/partner-debt/partners/{ZENO_MST}/settle-cash-small",
        json={"ledger_type": "ap_331", "from_date": "2026-01-01", "to_date": "2026-12-31", "invoice_ids": [inv50_id]},
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["settled_count"] == 1
    assert r1.json()["settled_total"] == 756_000

    # 2. Settle remaining <5M invoices
    r2 = debt_client.post(
        f"/api/partner-debt/partners/{ZENO_MST}/settle-cash-small",
        json={"ledger_type": "ap_331", "from_date": "2026-01-01", "to_date": "2026-12-31"},
    )
    assert r2.status_code == 200, r2.text
    assert r2.json()["settled_count"] == 1
    assert r2.json()["settled_total"] == 1_782_000
    me59_id = r2.json()["entries"][0]["manual_entry_id"]

    # 3. Idempotent re-call settles 0
    r3 = debt_client.post(
        f"/api/partner-debt/partners/{ZENO_MST}/settle-cash-small",
        json={"ledger_type": "ap_331", "from_date": "2026-01-01", "to_date": "2026-12-31"},
    )
    assert r3.status_code == 200, r3.text
    assert r3.json()["settled_count"] == 0

    det_after = debt_client.get(
        f"/api/partner-debt/partners/{ZENO_MST}?ledger_type=ap_331&from_date=2026-01-01&to_date=2026-12-31"
    ).json()
    assert det_after["summary"]["closing_net"] == 0
    assert not any(al["code"] == "small_cash_candidates" for al in det_after["alerts"])

    # 4. Deleting manual cash entry cleanly restores unpaid remaining amount
    del_r = debt_client.delete(f"/api/partner-debt/manual-entries/{me59_id}")
    assert del_r.status_code == 200
    det_undo = debt_client.get(
        f"/api/partner-debt/partners/{ZENO_MST}?ledger_type=ap_331&from_date=2026-01-01&to_date=2026-12-31"
    ).json()
    assert det_undo["summary"]["closing_net"] == 1_782_000
    assert any(inv["source_id"] == inv59_id and inv["remaining_amount"] == 1_782_000 for inv in det_undo["invoices"])

    # 5. Bulk <5M AP settlement settles ZENO remaining + small supplier, leaves >=5M supplier & AR untouched
    gen = get_session()
    db = next(gen)
    try:
        db.add_all([
            InvPurchase(
                ngay="2026-04-10",
                ky_hieu="1C26TCM",
                so_hd="10",
                mst_ban="0311111111",
                ten_ban="CTY TNHH CAMERA LE NHO",
                tong_tien=2_800_000,
                status="posted",
            ),
            InvPurchase(
                ngay="2026-04-11",
                ky_hieu="1C26TLC",
                so_hd="20",
                mst_ban="0322222222",
                ten_ban="CTY TNHH CAMERA DON LON",
                tong_tien=6_500_000,
                status="posted",
            ),
        ])
        db.commit()
    finally:
        gen.close()

    rb = debt_client.post(
        "/api/partner-debt/settle-cash-small-bulk",
        json={"ledger_type": "ap_331", "from_date": "2026-01-01", "to_date": "2026-12-31", "note": "Chi TM < 5tr"},
    )
    assert rb.status_code == 200, rb.text
    rb_data = rb.json()
    assert rb_data["partners_settled"] == 2
    assert rb_data["settled_count"] == 2
    assert rb_data["settled_total"] == 1_782_000 + 2_800_000

    # Idempotent repeat
    rb2 = debt_client.post(
        "/api/partner-debt/settle-cash-small-bulk",
        json={"ledger_type": "ap_331", "from_date": "2026-01-01", "to_date": "2026-12-31"},
    )
    assert rb2.status_code == 200 and rb2.json()["settled_count"] == 0

    summ_after = debt_client.get("/api/partner-debt/summary?from_date=2026-01-01&to_date=2026-12-31").json()
    smap = {(it["mst_norm"], it["ledger_type"]): it for it in summ_after["items"]}
    assert smap[(ZENO_MST, "ap_331")]["closing_net"] == 0
    assert smap[("0311111111", "ap_331")]["closing_net"] == 0
    assert smap[("0322222222", "ap_331")]["closing_net"] == 6_500_000
    assert smap[(DUAL_MST, "ap_331")]["closing_net"] == 10_000_000
    assert smap[(DUAL_MST, "ar_131")]["closing_net"] == 25_000_000


def test_internal_sheet_parser_formula_audit_and_two_book_bridge(debt_client):
    """Kiem tra phan tich Google Sheet So Noi bo (2 so), bat loi thieu cong thuc I50 (3.175.200d),
    tong tien mat, dong chua dien don gia, bao ve SSRF URL, va cau doi chieu 2 so (Tax vs Noi bo).
    """
    import datetime as _dt

    # 1. Import 2025 + 2026 TTP statements so Tax Book matches 1,956,296,330 billed vs 2,029,747,100 net paid (-73,450,770)
    st25 = _make_tcb_workbook_bytes(
        period_label="Từ ngày 01/01/2025 đến 31/12/2025",
        opening_balance=100_000_000,
        closing_balance=128_512_000,
        tx_rows_oldest_first=[
            ("16/12/2025", "FT25350732758965", "TCB", "14021809266869", "TPC JOIN STOCK COMPANY .", "TT HD 20", 0, 28_512_000),
        ],
    )
    assert debt_client.post(
        "/api/partner-debt/bank-statements/import",
        files={"file": ("ttp25_int.xlsx", st25, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    ).status_code == 200

    # Replace 21/C25TPK + 2026 payments summing to 2,083,300,350 in - 53,553,250 refund = 2,029,747,100
    ttp_rows = [
        ("27/01/2026", "FT26027450049182", "TCB", "14021809266869", "TPC JOIN STOCK COMPANY .", "TT Dot 1", 0, 50_000_000),
        ("26/02/2026", "FT26057874450787", "TCB", "14021809266869", "TPC JOIN STOCK COMPANY .", "TT Dot 2", 0, 43_533_070),
        ("29/04/2026", "FT26119575203532", "TCB", "14021809266869", "TPC JOIN STOCK COMPANY .", "TT Dot 3", 0, 41_526_000),
        ("25/05/2026", "FT26145376291026", "TCB", "1271373999", "TAN THANH PHUONG", "TT Dot 4", 0, 40_882_270),
        ("26/05/2026", "FT26146272844690", "TCB", "1271373999", "TAN THANH PHUONG", "TT Dot 5", 0, 33_356_930),
        ("27/06/2026", "FT26178276065962", "TCB", "1271373999", "TAN THANH PHUONG", "TT Dot 6", 0, 30_000_000),
        ("10/07/2026", "FT26191036905007", "TCB", "1271373999", "TAN THANH PHUONG", "TT Dot 7", 0, 60_000_000),
        ("03/08/2026", "FT26215A06005398", "TCB", "1271373999", "TAN THANH PHUONG", "TT Dot 8", 0, 114_212_480),
        ("03/08/2026", "FT26215374445254", "TCB", "1271373999", "TAN THANH PHUONG", "TT Dot 9", 0, 29_615_400),
        ("13/08/2026", "FT26225A06000173", "TCB", "1271373999", "TAN THANH PHUONG", "TT Dot 10", 0, 245_014_200),
        ("26/08/2026", "FT26238A06002841", "TCB", "1271373999", "TAN THANH PHUONG", "TT Dot 11", 0, 155_032_000),
        ("28/09/2026", "FT26271062525273", "TCB", "1271373999", "TAN THANH PHUONG", "TT Dot 12", 0, 93_960_000),
        ("28/09/2026", "FT26271407527990", "TCB", "1271373999", "TAN THANH PHUONG", "TT Dot 13", 0, 90_608_000),
        ("13/10/2026", "FT26286A06002929", "TCB", "1271373999", "TAN THANH PHUONG", "TT Dot 14", 0, 871_560_000),
        ("22/10/2026", "FT26295A06002123", "TCB", "1271373999", "TAN THANH PHUONG", "TT Dot 15", 0, 184_000_000),
        ("26/10/2026", "FT26299198509745", "TCB", "1271373999", "TAN THANH PHUONG", "Hoan tra tien chuyen khoan thua TTP", 53_553_250, 0),
    ]
    st26 = _make_tcb_workbook_bytes(
        period_label="Từ ngày 01/01/2026 đến 30/11/2026",
        opening_balance=128_512_000,
        closing_balance=128_512_000 + 2_029_747_100,
        tx_rows_oldest_first=ttp_rows,
    )
    assert debt_client.post(
        "/api/partner-debt/bank-statements/import",
        files={"file": ("ttp26_int.xlsx", st26, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    ).status_code == 200

    # 2. Build realistic internal workbook with the exact missing-formula bug on row 50 (3,175,200) & cash mismatch
    wb = Workbook()
    ws = wb.active
    ws.title = "Công nợ Tân Thanh Phương 2026 -"
    for _ in range(7):
        ws.append([])
    ws.append([None, "Ngày", "TÊN HÀNG", "ĐƠN VỊ TÍNH", "SỐ LƯỢNG", "ĐƠN GIÁ", "THÀNH TIỀN", "Số tiền Thanh toán", "Tồn nợ cuối"])
    # Rows 9..11 zero template
    for i in range(1, 4):
        ws.append([None, i, f"Template {i}", "cái", 0, 100_000, 0])

    # Helper to append data row while keeping track of exact row numbers
    def _add(b, c, qty=0, price=0, g=0, h=0, i_val=None, i_f=None, j="", k=""):
        r = ws.max_row + 1
        ws.cell(r, 2, b)
        ws.cell(r, 3, c)
        if qty:
            ws.cell(r, 5, qty)
        if price:
            ws.cell(r, 6, price)
        if g:
            ws.cell(r, 7, g)
        if h:
            ws.cell(r, 8, h)
        if i_val is not None:
            ws.cell(r, 9, i_val)
        if j:
            ws.cell(r, 10, j)
        if k:
            ws.cell(r, 11, k)

    # Opening old debt 133,783,070 + Dec items -> 143,533,070
    _add(1, "Công nợ cũ Tân Thanh Phương (chỉ gồm phần mềm)", 1, 133_783_070, 133_783_070, 0, 133_783_070)
    _add(2, "Tính năng CMS VNMAP.AI + Update 12/2025", 1, 9_750_000, 9_750_000, 0, 143_533_070)
    _add(_dt.datetime(2026, 1, 26), "thanh toán công nợ", h=50_000_000, i_val=93_533_070)
    _add(_dt.datetime(2026, 2, 26), "thanh toán công nợ", h=43_533_070, i_val=50_000_000)
    _add(_dt.datetime(2026, 4, 7), "Lô thiết bị T4/2026", 1, 21_958_000, 21_958_000, 0, 71_958_000)
    _add(_dt.datetime(2026, 4, 28), "thanh toán công nợ", h=41_526_000, i_val=30_432_000)
    # 2026-05..07 bank payments + goods + cash (Tomko + Scan = 25,875,070)
    _add(None, "Cảm biến & vật tư + Màn hình Tomko + Scan", 1, 1_880_351_100, 1_880_351_100, 0, 1_910_783_100)
    _add(None, "thanh toán màn hình tomko (TM)", h=8_275_070, i_val=1_902_508_030, j="TT TM", k="VIB 22/06/2026")
    _add(None, "Thanh toán màn hình tomko (TM)", h=10_600_000, i_val=1_891_908_030, j="TT TM", k="VIB 22/06/2026")
    _add(None, "Thanh toán mua máy scan", h=7_000_000, i_val=1_884_908_030)
    # Missing balance cell on this row (3,175,200)!
    r_bug = ws.max_row + 1
    _add(None, "cam usb shopee 8mp", 3, 1_058_400, 3_175_200, 0, None, j="e tính vat rùi")
    # Next row skips r_bug cleanly (only reflects +10,000,000 on 1,884,908,030 -> 1,894,908,030)
    _add(None, "Hàng chưa xuất VAT (LK Thủ Đức)", 1, 10_000_000, 10_000_000, 0, 1_894_908_030)
    # Remainder of bank payments totaling (2,083,300,350 - 50M - 43.53307M - 41.526M = 1,948,241,280)
    _add(None, "Các đợt thanh toán NH T5-T10/2026", h=1_948_241_280, i_val=-53_333_250)
    # Refund row on sheet: wait check charge so true_running = 3,175,200 & sheet_bal = 0 -> charge = 53,553,250, let's adjust preceding goods so exact match!
    ws.cell(r_bug - 3, 7, 1_880_351_100 - 220_000)  # placeholder adjusted below for exact 0 sheet_bal

    # Recompute cleanly so sheet_bal lands at 0 while true_running lands at 3,175,200!
    ws.delete_rows(r_bug - 4, 10)
    # Exact check:
    # Opening + goods_before_bug: (133,783,070 + 9,750,000 + 21,958,000 + 1,880,131,100) = 2,045,622,170
    # Wait: make total goods = 2,058,797,370 and refund = 53,553,250, total pay = 2,083,300,350 + 25,875,070 = 2,109,175,420
    # So remaining after 2,045,622,170 before bug + 3,175,200 (bug) + 10,000,000 = 2,058,797,370! Exact!!
    _add(None, "Cảm biến & vật tư + Màn hình Tomko + Scan", 1, 1_880_131_100, 1_880_131_100, 0, 1_910_563_100)
    _add(None, "thanh toán màn hình tomko (TM)", h=8_275_070, i_val=1_902_288_030, j="TT TM", k="VIB 22/06/2026")
    _add(None, "Thanh toán màn hình tomko (TM)", h=10_600_000, i_val=1_891_688_030, j="TT TM", k="VIB 22/06/2026")
    _add(None, "Thanh toán mua máy scan", h=7_000_000, i_val=1_884_688_030)
    _add(None, "cam usb shopee 8mp", 3, 1_058_400, 3_175_200, 0, None, j="e tính vat rùi")
    _add(None, "Hàng chưa xuất VAT (LK Thủ Đức)", 1, 10_000_000, 10_000_000, 0, 1_894_688_030)
    _add(None, "Các đợt thanh toán NH T5-T10/2026", h=1_948_241_280, i_val=-53_553_250)
    _add(None, "iNut JSC chuyển khoản lại để clear công nợ thực tế", g=53_553_250, i_val=0)
    _add(None, "IPEX Mua mới", qty=50)
    ws.append([None, "TỔNG CỘNG", None, None, None, None, "=SUM(G9:G20)"])
    ws.append([None, None, None, None, None, None, None, "TT Tiền mặt", 18_875_070])

    buf = io.BytesIO()
    wb.save(buf)

    # 3. SSRF protection test on API endpoint
    bad_r = debt_client.post(
        f"/api/partner-debt/partners/{TTP_MST}/internal-sheet/sync",
        json={"sheet_url": "http://127.0.0.1:2032/secret", "ledger_type": "ar_131"},
    )
    assert bad_r.status_code == 400

    # 4. Sync via service helper with raw xlsx_bytes and verify via REST API
    gen = get_session()
    db = next(gen)
    try:
        rep = partner_debt.sync_partner_internal_sheet(
            db,
            TTP_MST,
            sheet_url="https://docs.google.com/spreadsheets/d/1DMrKUA3e-FASQ4HNLLc6dAmnpoyIamZXmzbnSymXogo/edit",
            sheet_tab="Công nợ Tân Thanh Phương 2026 -",
            ledger_type="ar_131",
            xlsx_bytes=buf.getvalue(),
        )
    finally:
        gen.close()

    assert rep["kpi"]["true_closing_balance"] == 3_175_200
    assert rep["kpi"]["sheet_claimed_closing"] == 0
    assert rep["kpi"]["formula_discrepancy"] == 3_175_200
    assert rep["kpi"]["cash_payments_total"] == 25_875_070
    assert rep["kpi"]["bank_payments_total"] == 2_083_300_350
    assert rep["kpi"]["refund_out_total"] == 53_553_250
    assert rep["kpi"]["unpriced_rows_count"] == 1
    codes = {iss["code"] for iss in rep["audit_issues"]}
    assert "closing_balance_discrepancy" in codes
    assert "missing_balance_formula" in codes
    assert "footer_cash_mismatch" in codes
    assert "unpriced_items" in codes

    br = rep["two_book_bridge"]
    assert br["bank_in_diff"] == 0
    assert br["refund_diff"] == 0
    assert br["net_unbilled_gap"] == 76_625_970
    assert br["vat_needed_current_bank"] == 73_450_770
    assert br["vat_needed_if_shortfall_paid"] == 76_625_970

    # Embedded in /partners/{mst} and GET /internal-sheet
    det_r = debt_client.get(f"/api/partner-debt/partners/{TTP_MST}?ledger_type=ar_131&from_date=2026-01-01&to_date=2026-12-31")
    assert det_r.status_code == 200 and det_r.json()["internal_sheet"]["kpi"]["true_closing_balance"] == 3_175_200
    sh_r = debt_client.get(f"/api/partner-debt/partners/{TTP_MST}/internal-sheet?ledger_type=ar_131")
    assert sh_r.status_code == 200 and sh_r.json()["internal_sheet"]["kpi"]["formula_discrepancy"] == 3_175_200

    # Unlink cleanly
    del_sh = debt_client.delete(f"/api/partner-debt/partners/{TTP_MST}/internal-sheet?ledger_type=ar_131")
    assert del_sh.status_code == 200 and del_sh.json()["ok"] is True
    assert debt_client.get(f"/api/partner-debt/partners/{TTP_MST}/internal-sheet?ledger_type=ar_131").json()["internal_sheet"] is None
