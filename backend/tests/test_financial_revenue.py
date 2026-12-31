"""Tests for Financial Revenue (TK 515) calculation & Notes CRUD API."""
from __future__ import annotations

import pytest

from app.db import (
    BankStatement,
    BankTransaction,
    InvSale,
    get_session,
)


@pytest.fixture
def fin_client(client):
    r = client.post("/api/login", json={"username": "admin", "password": "NhapHang123@"})
    assert r.status_code == 200, r.text

    gen = get_session()
    db = next(gen)
    try:
        stmt_2025 = BankStatement(
            bank_code="TCB",
            account_number="79713",
            account_name="CONG TY CP INUT",
            period_from="2025-12-01",
            period_to="2025-12-31",
            opening_balance=100_000_000,
            closing_balance=50_000_000,
            tx_count=1,
            file_sha256="finrev_stmt_2025",
            filename="tcb_2025_12.csv",
        )
        stmt_2026 = BankStatement(
            bank_code="TCB",
            account_number="79713",
            account_name="CONG TY CP INUT",
            period_from="2026-01-01",
            period_to="2026-12-31",
            opening_balance=50_000_000,
            closing_balance=60_000_000,
            tx_count=8,
            file_sha256="finrev_stmt_2026",
            filename="tcb_2026.csv",
        )
        stmt_vcb = BankStatement(
            bank_code="VCB",
            account_number="0751000048509",
            account_name="CONG TY CP INUT",
            period_from="2026-01-01",
            period_to="2026-01-31",
            opening_balance=5_000_000,
            closing_balance=5_000_499,
            tx_count=1,
            file_sha256="finrev_stmt_vcb_2026_01",
            filename="vcb_2026_01.xlsx",
        )
        db.add_all([stmt_2025, stmt_2026, stmt_vcb])
        db.flush()

        txs = [
            # Cross-year term deposit opened 2025-12-30, settled 2026-06-30 (+1,121,918 interest)
            BankTransaction(
                statement_id=stmt_2025.id,
                bank_code="TCB",
                account_number="79713",
                txn_date="2025-12-30",
                reference_number="FT253640001",
                description="MO SO TIET KIEM SO 14901110895003",
                debit_amount=50_000_000,
                credit_amount=0,
                category="term_deposit",
                fingerprint_sha256="fin_td_open_2025",
            ),
            BankTransaction(
                statement_id=stmt_2026.id,
                bank_code="TCB",
                account_number="79713",
                txn_date="2026-06-30",
                reference_number="AZ14901110895003",
                description="TAT TOAN TIEN GUI CO KY HAN 14901110895003",
                debit_amount=0,
                credit_amount=51_121_918,
                category="term_deposit",
                fingerprint_sha256="fin_td_settle_2026_06",
            ),
            # Early withdrawal term deposit using FT reference + STK in description (+110 interest)
            BankTransaction(
                statement_id=stmt_2026.id,
                bank_code="TCB",
                account_number="79713",
                txn_date="2026-07-13",
                reference_number="FT261940001",
                description="MO TIEN GUI ONLINE STK 14901124890004",
                debit_amount=20_000_000,
                credit_amount=0,
                category="term_deposit",
                fingerprint_sha256="fin_td_open_early",
            ),
            BankTransaction(
                statement_id=stmt_2026.id,
                bank_code="TCB",
                account_number="79713",
                txn_date="2026-07-15",
                reference_number="FT261960099",
                description="RUT TRUOC HAN TIEN GUI SO 14901124890004",
                debit_amount=0,
                credit_amount=20_000_110,
                category="term_deposit",
                fingerprint_sha256="fin_td_settle_early",
            ),
            # Active unsettled term deposit (TK 1281 = 120,000,000)
            BankTransaction(
                statement_id=stmt_2026.id,
                bank_code="TCB",
                account_number="79713",
                txn_date="2026-10-27",
                reference_number="AZ14901133769005",
                description="QUY PHAT TRIEN KH&CN 14901133769005",
                debit_amount=120_000_000,
                credit_amount=0,
                category="term_deposit",
                fingerprint_sha256="fin_td_open_active",
            ),
            # Demand deposit interest (TCB + VCB)
            BankTransaction(
                statement_id=stmt_2026.id,
                bank_code="TCB",
                account_number="79713",
                txn_date="2026-03-31",
                reference_number="INT202603",
                description="TRA LAI TIEN GUI KHONG KY HAN T03/2026",
                debit_amount=0,
                credit_amount=12_345,
                category="bank_interest",
                fingerprint_sha256="fin_int_tcb_03",
            ),
            BankTransaction(
                statement_id=stmt_vcb.id,
                bank_code="VCB",
                account_number="0751000048509",
                txn_date="2026-01-31",
                reference_number="VCBINT01",
                description="TRA LAI TIEN GUI KKH THANG 01",
                debit_amount=0,
                credit_amount=499,
                category="bank_interest",
                fingerprint_sha256="fin_int_vcb_01",
            ),
            # Bank fee for reference
            BankTransaction(
                statement_id=stmt_2026.id,
                bank_code="TCB",
                account_number="79713",
                txn_date="2026-04-05",
                reference_number="FEE202604",
                description="PHI QUAN LY TAI KHOAN",
                debit_amount=55_000,
                credit_amount=0,
                fee_amount=11_000,
                vat_amount=1_100,
                category="bank_fee",
                fingerprint_sha256="fin_fee_04",
            ),
        ]
        db.add_all(txs)

        # Sales invoices (1 active + 1 voided that MUST be excluded)
        db.add_all([
            InvSale(
                so_hd="01",
                ky_hieu="C26TPK",
                mst_mua="2800817718",
                ten_mua="TAN THANH PHUONG",
                ngay="2026-06-15",
                tong_truoc_thue=100_000_000,
                tong_thue=8_000_000,
                tong_tien=108_000_000,
                status="reviewed",
            ),
            InvSale(
                so_hd="02",
                ky_hieu="C26TPK",
                mst_mua="2800817718",
                ten_mua="TAN THANH PHUONG",
                ngay="2026-06-20",
                tong_truoc_thue=999_000_000,
                tong_thue=79_920_000,
                tong_tien=1_078_920_000,
                status="void",
            ),
        ])
        db.commit()
    finally:
        gen.close()

    return client


def test_financial_revenue_computation_and_notes_crud(fin_client):
    r = fin_client.get(
        "/api/partner-debt/financial-revenue",
        params={"from_date": "2026-01-01", "to_date": "2026-12-31"},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    s = data["summary"]

    # Demand interest: 12,345 + 499 = 12,844
    assert s["demand_interest_count"] == 2
    assert s["demand_interest_total"] == 12_844

    # Settled term deposits: 1,121,918 (cross-year!) + 110 (early FT) = 1,122,028
    assert s["term_deposit_settled_count"] == 2
    assert s["term_deposit_settled_principal"] == 70_000_000
    assert s["term_deposit_interest_total"] == 1_122_028
    assert s["bank_financial_revenue_total"] == 1_134_872
    assert s["total_financial_revenue"] == 1_134_872

    # Active TK 1281 deposit
    assert s["active_term_deposit_count"] == 1
    assert s["active_term_deposit_principal"] == 120_000_000

    # Bank fee context
    assert s["bank_fee_total"] == 66_000
    assert s["bank_fee_vat_total"] == 1_100

    # TK 511 excludes voided invoice + combines with TK 515
    assert s["sales_invoice_count"] == 1
    assert s["sales_revenue_pre_vat"] == 100_000_000
    assert s["sales_revenue_total"] == 108_000_000
    assert s["grand_total_revenue_pre_vat"] == 101_134_872
    assert s["grand_total_revenue_with_vat"] == 109_134_872

    # Check Q1/Q2/Q3 rollups
    q_map = {row["quarter"]: row for row in data["by_quarter"]}
    assert q_map["2026-Q1"]["demand_interest"] == 12_844
    assert q_map["2026-Q2"]["term_deposit_interest"] == 1_121_918
    assert q_map["2026-Q3"]["term_deposit_interest"] == 110

    # Historical as-of cutoff: querying up to 2026-03-31 must treat 2025-12-30 deposit as ACTIVE!
    r_q1 = fin_client.get(
        "/api/partner-debt/financial-revenue",
        params={"from_date": "2026-01-01", "to_date": "2026-03-31"},
    )
    assert r_q1.status_code == 200
    q1_data = r_q1.json()
    assert q1_data["summary"]["term_deposit_settled_count"] == 0
    assert q1_data["summary"]["active_term_deposit_count"] == 1
    assert q1_data["summary"]["active_term_deposit_principal"] == 50_000_000

    # Bank filter works
    r_vcb = fin_client.get(
        "/api/partner-debt/financial-revenue",
        params={"from_date": "2026-01-01", "to_date": "2026-12-31", "bank_code": "VCB"},
    )
    assert r_vcb.status_code == 200
    assert r_vcb.json()["summary"]["demand_interest_total"] == 499
    assert r_vcb.json()["summary"]["term_deposit_settled_count"] == 0

    # Validation checks on note creation
    bad_date = fin_client.post(
        "/api/partner-debt/financial-revenue/notes",
        json={"entry_date": "2026-99-99", "kind": "fx_gain", "title": "X"},
    )
    assert bad_date.status_code == 400

    empty_txt = fin_client.post(
        "/api/partner-debt/financial-revenue/notes",
        json={"entry_date": "2026-12-31", "kind": "tx_note", "title": "  ", "note": ""},
    )
    assert empty_txt.status_code == 400

    missing_tx = fin_client.post(
        "/api/partner-debt/financial-revenue/notes",
        json={"entry_date": "2026-12-31", "kind": "tx_note", "bank_tx_id": 999999, "title": "Test"},
    )
    assert missing_tx.status_code == 404

    # Create note 1: included adjustment (+5,000 VND for Dec 31 late-night demand interest)
    c1 = fin_client.post(
        "/api/partner-debt/financial-revenue/notes",
        json={
            "entry_date": "2026-12-31",
            "kind": "demand_interest",
            "bank_code": "TCB",
            "account_number": "79713",
            "amount": 5_000,
            "include_in_total": True,
            "title": "Lai KKH TCB cuoi ngay 31/12/2026",
            "note": "Bo sung do sao ke xuat luc 18:32",
        },
    )
    assert c1.status_code == 200, c1.text
    note1 = c1.json()
    assert note1["amount"] == 5_000
    assert note1["include_in_total"] is True

    # Create note 2: memo note attached to deposit account 14901110895003 (not included in total)
    settle_tx_id = data["settled_term_deposits"][0]["settle_tx_id"]
    c2 = fin_client.post(
        "/api/partner-debt/financial-revenue/notes",
        json={
            "entry_date": "2026-06-30",
            "kind": "tx_note",
            "bank_code": "TCB",
            "deposit_account": "14901110895003",
            "bank_tx_id": settle_tx_id,
            "amount": 0,
            "include_in_total": False,
            "title": "Giai trinh so mo 30/12/2025",
            "note": "Goc mo nam 2025, nhan lai tron goi Q2/2026",
        },
    )
    assert c2.status_code == 200, c2.text
    note2 = c2.json()

    # Re-query and verify totals + inline attachment without duplicates
    r2 = fin_client.get(
        "/api/partner-debt/financial-revenue",
        params={"from_date": "2026-01-01", "to_date": "2026-12-31"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["summary"]["manual_notes_count"] == 2
    assert d2["summary"]["manual_included_total"] == 5_000
    assert d2["summary"]["total_financial_revenue"] == 1_139_872
    assert d2["summary"]["grand_total_revenue_pre_vat"] == 101_139_872
    dep_notes = d2["settled_term_deposits"][0]["notes"]
    assert len(dep_notes) == 1
    assert dep_notes[0]["id"] == note2["id"]

    # Update note 1 amount -> 6,200
    u1 = fin_client.patch(
        f"/api/partner-debt/financial-revenue/notes/{note1['id']}",
        json={"amount": 6_200, "note": "Da doi chieu sao ke 01/01"},
    )
    assert u1.status_code == 200, u1.text
    assert u1.json()["amount"] == 6_200

    # Delete note 2
    del2 = fin_client.delete(f"/api/partner-debt/financial-revenue/notes/{note2['id']}")
    assert del2.status_code == 200
    assert del2.json()["ok"] is True

    # Verify final totals after update + delete
    r3 = fin_client.get(
        "/api/partner-debt/financial-revenue",
        params={"from_date": "2026-01-01", "to_date": "2026-12-31"},
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["summary"]["manual_notes_count"] == 1
    assert d3["summary"]["manual_included_total"] == 6_200
    assert d3["summary"]["total_financial_revenue"] == 1_141_072
