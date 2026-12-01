"""Unit tests cho bo phan tich sao ke ngan hang TCB (.xlsx/.csv) va VCB (HTML .xls)."""
from __future__ import annotations

import csv
import io
from types import SimpleNamespace

from openpyxl import Workbook

from app import bank_parser


def _build_tcb_11col_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Txn enquiry"
    ws.append(["Account Number", "79713"])
    ws.append(["Account Name", "CONG TY CO PHAN INUT"])
    ws.append(["Currency", "VND"])
    ws.append(["From 01/01/2025 to 31/03/2025"])
    ws.append(["Opening balance", "100,000,000"])
    ws.append([
        "Transaction Date",
        "Requesting Date & Time",
        "Reference number",
        "Offset Account Number",
        "Account Name",
        "Description",
        "Debit",
        "Credit",
        "Fee",
        "VAT",
        "Balance",
    ])
    # Newest-first (like TCB Q1-Q3 2025 export)
    ws.append([
        "15/02/2025",
        "15/02/2025 14:20:00",
        "FT250460001",
        "12345678",
        "CTY A",
        "CTY A thanh toan",
        0,
        "50,000,000",
        0,
        0,
        "130,000,000",
    ])
    ws.append([
        "10/01/2025",
        "10/01/2025 09:00:00",
        "FT250100001",
        "87654321",
        "NCC B",
        "Tra tien NCC B",
        "20,000,000",
        0,
        0,
        0,
        "80,000,000",
    ])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_tcb_12col_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Txn enquiry"
    ws.append(["Số tài khoản", "79713"])
    ws.append(["Tên tài khoản", "CONG TY CO PHAN INUT"])
    ws.append(["Từ ngày 01/10/2025 đến 31/12/2025"])
    ws.append(["Số dư đầu kỳ", "130,000,000.00"])
    ws.append(["Số dư cuối kỳ", "298,416,000.00"])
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
    ws.append([
        "16/12/2025",
        "16/12/2025 10:05:00",
        "FT253501111",
        "TCB",
        "14021809266869",
        "TPC JOIN STOCK COMPANY .",
        "TPC thanh toan HD 20",
        0,
        "28,512,000",
        0,
        0,
        "298,416,000",
    ])
    ws.append([
        "15/11/2025",
        "15/11/2025 08:30:00",
        "FT253190002",
        "VCB",
        "001100112233",
        "KHACH C",
        "Thu tien KHACH C",
        0,
        "139,904,000",
        0,
        0,
        "269,904,000",
    ])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_tcb_csv_overlapping() -> bytes:
    sio = io.StringIO()
    writer = csv.writer(sio)
    writer.writerow(["Account Number", "79713"])
    writer.writerow(["Account Name", "CONG TY CO PHAN INUT"])
    writer.writerow(["Opening balance", "269,904,000"])
    writer.writerow(["Closing balance", "298,416,000"])
    writer.writerow([
        "Transaction Date",
        "Requesting Date & Time",
        "Reference number",
        "Offset Bank",
        "Offset Account Number",
        "Account Name",
        "Description",
        "Debit",
        "Credit",
        "Fee",
        "VAT",
        "Balance",
    ])
    writer.writerow([
        "16/12/2025",
        "16/12/2025 10:05:00",
        "FT253501111",
        "TCB",
        "14021809266869",
        "TPC JOIN STOCK COMPANY .",
        "TPC thanh toan HD 20",
        0,
        "28,512,000",
        0,
        0,
        "298,416,000",
    ])
    return sio.getvalue().encode("utf-8-sig")


def _build_vcb_html_xls(open_bal: int, close_bal: int, credit: int, period_text: str) -> bytes:
    html = f"""<html><body><table>
    <tr><td>Số tài khoản</td><td>0751000048509</td><td>Loại tiền</td><td>VND</td></tr>
    <tr><td>Chủ tài khoản</td><td>CONG TY CP INUT</td><td>{period_text}</td><td></td></tr>
    <tr><td>Số dư đầu kỳ</td><td>{open_bal:,}</td><td>Số dư cuối kỳ</td><td>{close_bal:,}</td></tr>
    <tr><th>Ngày giao dịch</th><th>Số tham chiếu</th><th>Ghi nợ</th><th>Ghi có</th><th>Mô tả</th></tr>
    <tr><td>05/01/2025</td><td>VCB001</td><td>0</td><td>{credit:,}</td><td>Khach thanh toan VCB</td></tr>
    </table></body></html>"""
    return html.encode("utf-8")


def test_parse_tcb_11col_and_12col_and_csv_dedup():
    st1 = bank_parser.parse_bank_statement(_build_tcb_11col_xlsx(), "tech_q1_2025.xlsx")
    assert st1.bank_code == "TCB"
    assert st1.account_number == "79713"
    assert st1.period_from == "2025-01-01"
    assert st1.period_to == "2025-03-31"
    assert st1.opening_balance == 100_000_000
    assert st1.closing_balance == 130_000_000
    assert st1.balance_verified is True
    assert len(st1.transactions) == 2

    st2 = bank_parser.parse_bank_statement(_build_tcb_12col_xlsx(), "tech_q4_2025.xlsx")
    assert st2.balance_verified is True
    assert st2.opening_balance == 130_000_000
    assert st2.closing_balance == 298_416_000
    assert st2.transactions[0].counterparty_bank == "TCB"
    assert st2.transactions[0].credit_amount == 28_512_000

    st_csv = bank_parser.parse_bank_statement(_build_tcb_csv_overlapping(), "tcb_12_2025.csv")
    assert st_csv.balance_verified is True
    assert st_csv.transactions[0].fingerprint_sha256 == st2.transactions[0].fingerprint_sha256


def test_parse_vcb_html_and_continuity_checks():
    v1 = bank_parser.parse_bank_statement(
        _build_vcb_html_xls(10_000_000, 15_000_000, 5_000_000, "Từ: 01/01/2025 Đến: 31/01/2025"),
        "vcb_01_2025.xls",
    )
    assert v1.bank_code == "VCB"
    assert v1.account_number == "0751000048509"
    assert v1.balance_verified is True
    assert v1.total_credit == 5_000_000

    v2_mismatch = bank_parser.parse_bank_statement(
        _build_vcb_html_xls(14_000_000, 14_000_000, 0, "Từ: 01/02/2025 Đến: 28/02/2025"),
        "vcb_02_2025.xls",
    )
    ok_cont = bank_parser.check_statements_continuity([v1], {})
    assert ok_cont["ok"] is True

    bad_cont = bank_parser.check_statements_continuity(
        [
            SimpleNamespace(**v1.__dict__, id=1),
            SimpleNamespace(**v2_mismatch.__dict__, id=2),
        ],
        {},
    )
    assert bad_cont["ok"] is False
    assert any(i["code"] == "statement_balance_mismatch" for i in bad_cont["issues"])
