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
    InvPurchase,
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
