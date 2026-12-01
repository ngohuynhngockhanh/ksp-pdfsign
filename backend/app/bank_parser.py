"""Chuan hoa va phan tich sao ke ngan hang (Techcombank XLSX/CSV, Vietcombank HTML XLS)."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import openpyxl
from bs4 import BeautifulSoup


def _norm_ascii(value: Any) -> str:
    if value is None:
        return ""
    s = unicodedata.normalize("NFD", str(value).strip().lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.replace("đ", "d")).strip()


def _parse_int_vnd(value: Any) -> int:
    """Chuyen gia tri tien te (so, chuoi '1,234,567.00', float) ve so nguyen VND."""
    if value is None:
        return 0
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value))
    s = str(value).strip().replace("\u00a0", "").replace(" ", "")
    if not s or s in {"-", "--"}:
        return 0
    # Strip trailing .00 or decimal zeros while keeping thousands separators handled
    if "," in s and "." in s:
        if s.rfind(".") > s.rfind(","):
            s = s.replace(",", "")
        else:
            s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        parts = s.split(",")
        if len(parts) == 2 and len(parts[1]) <= 2:
            s = s.replace(",", ".")
        else:
            s = s.replace(",", "")
    try:
        dec = Decimal(s)
        return int(dec.to_integral_value())
    except (InvalidOperation, ValueError):
        return 0


def _parse_iso_date(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    s = str(value).strip()
    if not s:
        return ""
    # YYYY-MM-DD or YYYY-MM-DD HH:MM:SS
    m_iso = re.match(r"^(\d{4}-\d{2}-\d{2})", s)
    if m_iso:
        return m_iso.group(1)
    # DD/MM/YYYY or DD-MM-YYYY
    m_vn = re.match(r"^(\d{2})[/-](\d{2})[/-](\d{4})", s)
    if m_vn:
        return f"{m_vn.group(3)}-{m_vn.group(2)}-{m_vn.group(1)}"
    return s[:10]


def _parse_period_text(text: str) -> tuple[str, str]:
    if not text:
        return "", ""
    isos = re.findall(r"\d{4}-\d{2}-\d{2}", text)
    if len(isos) >= 2:
        return isos[0], isos[1]
    vns = re.findall(r"(\d{2})[/-](\d{2})[/-](\d{4})", text)
    if len(vns) >= 2:
        return f"{vns[0][2]}-{vns[0][1]}-{vns[0][0]}", f"{vns[1][2]}-{vns[1][1]}-{vns[1][0]}"
    return "", ""


def compute_tx_fingerprint(
    bank_code: str,
    account_number: str,
    txn_date: str,
    reference_number: str,
    debit_amount: int,
    credit_amount: int,
    fee_amount: int,
    vat_amount: int,
    running_balance: int | None,
    description: str,
) -> str:
    """Sinh SHA-256 chong trung bat bien giua cac file sao ke chong lan ngay."""
    desc_norm = re.sub(r"\s+", " ", (description or "").strip())[:160]
    payload = [
        bank_code.upper(),
        str(account_number or "").strip(),
        txn_date,
        str(reference_number or "").strip(),
        int(debit_amount),
        int(credit_amount),
        int(fee_amount),
        int(vat_amount),
        int(running_balance) if running_balance is not None else None,
        desc_norm,
    ]
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass
class ParsedTransaction:
    txn_date: str
    requesting_at: str
    reference_number: str
    counterparty_bank: str
    counterparty_account: str
    counterparty_name: str
    description: str
    debit_amount: int
    credit_amount: int
    fee_amount: int
    vat_amount: int
    running_balance: int | None
    fingerprint_sha256: str


@dataclass
class ParsedStatement:
    bank_code: str
    account_number: str
    account_name: str
    currency: str
    period_from: str
    period_to: str
    opening_balance: int
    closing_balance: int
    total_debit: int
    total_credit: int
    balance_verified: bool
    verify_note: str
    file_sha256: str
    filename: str
    transactions: list[ParsedTransaction] = field(default_factory=list)


def _map_tcb_headers(header_cells: list[Any]) -> dict[str, int]:
    col_map: dict[str, int] = {}
    for idx, raw in enumerate(header_cells):
        h = _norm_ascii(raw)
        if not h:
            continue
        if "requesting" in h or "kh thuc hien" in h:
            col_map["req_date"] = idx
        elif "transaction date" in h or "ngay giao dich" in h:
            col_map["txn_date"] = idx
        elif "reference" in h or "so but toan" in h:
            col_map["ref"] = idx
        elif "bank" in h or "ngan hang doi" in h:
            col_map["bank"] = idx
        elif "account name" in h or "ten tai khoan" in h:
            col_map["name"] = idx
        elif "account number" in h or "tai khoan dich" in h or "tai khoan doi ung" in h:
            col_map["acct"] = idx
        elif "description" in h or "dien giai" in h:
            col_map["desc"] = idx
        elif "debit" in h or h.startswith("no/"):
            col_map["debit"] = idx
        elif "credit" in h or h.startswith("co/"):
            col_map["credit"] = idx
        elif "fee" in h or "phi" in h:
            col_map["fee"] = idx
        elif "vat" in h or "thue" in h:
            col_map["vat"] = idx
        elif "balance" in h or "so du" in h:
            col_map["balance"] = idx
    return col_map


def _verify_running_balance_stream(
    transactions: list[ParsedTransaction],
    opening_balance: int | None,
    closing_balance: int | None,
) -> tuple[bool, str, int, int]:
    """Kiem tra mach so du tu danh sach giao dich (ho tro moi->cu va cu->moi)."""
    if not transactions:
        op = opening_balance or 0
        cl = closing_balance if closing_balance is not None else op
        ok = op == cl
        return ok, ("Sao kê trống, khớp số dư đầu/cuối" if ok else "Sao kê trống nhưng lệch số dư"), op, cl

    has_rb = all(t.running_balance is not None for t in transactions)
    total_in = sum(t.credit_amount for t in transactions)
    total_out = sum(t.debit_amount + t.fee_amount + t.vat_amount for t in transactions)

    if not has_rb:
        op = opening_balance if opening_balance is not None else 0
        cl = closing_balance if closing_balance is not None else (op + total_in - total_out)
        ok = (op + total_in - total_out) == cl
        note = "Khớp tổng thu/chi đầu-cuối" if ok else f"Lệch thu/chi: đầu {op:,} + {total_in:,} - {total_out:,} != cuối {cl:,}"
        return ok, note, op, cl

    # TCB files are normally newest-first; test both chronological orders against running_balance
    for order_name, ordered in [("newest_first", list(reversed(transactions))), ("oldest_first", transactions)]:
        start_bal = opening_balance
        if start_bal is None and ordered[0].running_balance is not None:
            first = ordered[0]
            start_bal = first.running_balance - first.credit_amount + (first.debit_amount + first.fee_amount + first.vat_amount)
        if start_bal is None:
            continue
        bal = start_bal
        matched = True
        for t in ordered:
            bal += t.credit_amount - (t.debit_amount + t.fee_amount + t.vat_amount)
            if bal != t.running_balance:
                matched = False
                break
        if matched:
            end_bal = bal
            if closing_balance is not None and closing_balance != end_bal:
                return (
                    False,
                    f"Lệch số dư cuối kỳ ({order_name}): tính được {end_bal:,} != {closing_balance:,}",
                    start_bal,
                    closing_balance,
                )
            return True, f"Khớp 100% số dư từng dòng ({len(transactions)} GD)", start_bal, end_bal

    op = opening_balance if opening_balance is not None else 0
    cl = closing_balance if closing_balance is not None else (op + total_in - total_out)
    ok_sum = (op + total_in - total_out) == cl
    return (
        ok_sum,
        "Khớp tổng kỳ nhưng có giao dịch đồng thời cùng thời điểm lệch thứ tự dòng"
        if ok_sum
        else f"Lệch mạch running balance (đầu {op:,}, cuối {cl:,})",
        op,
        cl,
    )


def _parse_tcb_xlsx(content: bytes, filename: str, file_sha256: str) -> ParsedStatement:
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    try:
        ws = wb["Txn enquiry"] if "Txn enquiry" in wb.sheetnames else wb[wb.sheetnames[0]]
        hdr_row = None
        col_map: dict[str, int] = {}
        for r in range(1, min(40, ws.max_row + 1)):
            row_vals = [ws.cell(r, c).value for c in range(1, min(20, ws.max_column + 1))]
            joined = " ".join(_norm_ascii(v) for v in row_vals if v)
            if ("transaction date" in joined or "ngay giao dich" in joined) and (
                "reference" in joined or "so but toan" in joined
            ):
                hdr_row = r
                col_map = _map_tcb_headers(row_vals)
                break
        if hdr_row is None or "txn_date" not in col_map or "ref" not in col_map:
            raise ValueError(f"Không tìm thấy dòng tiêu đề Techcombank trong {filename}")

        account_number = ""
        account_name = ""
        currency = "VND"
        period_from = ""
        period_to = ""
        opening_balance: int | None = None
        closing_balance: int | None = None

        for r in range(1, hdr_row):
            vals = [ws.cell(r, c).value for c in range(1, min(14, ws.max_column + 1))]
            for idx, v in enumerate(vals):
                nv = _norm_ascii(v)
                if not nv:
                    continue
                if "tu ngay" in nv or ("from" in nv and "to" in nv):
                    pf, pt = _parse_period_text(str(v))
                    if pf and pt:
                        period_from, period_to = pf, pt
                elif ("so tai khoan" in nv or "account number" in nv) and idx + 1 < len(vals):
                    cand = str(vals[idx + 1] or "").strip()
                    if cand:
                        account_number = cand
                elif ("ten tai khoan" in nv or "account name" in nv) and idx + 1 < len(vals):
                    cand = str(vals[idx + 1] or "").strip()
                    if cand:
                        account_name = cand
                elif ("loai tien" in nv or nv == "currency") and idx + 1 < len(vals):
                    cand = str(vals[idx + 1] or "").strip()
                    if cand:
                        currency = cand
                elif "opening balance" in nv or "so du dau" in nv:
                    for nxt in vals[idx + 1 :]:
                        if nxt not in (None, "", " "):
                            opening_balance = _parse_int_vnd(nxt)
                            break
                elif "closing balance" in nv or "so du cuoi" in nv:
                    for nxt in vals[idx + 1 :]:
                        if nxt not in (None, "", " "):
                            closing_balance = _parse_int_vnd(nxt)
                            break

        transactions: list[ParsedTransaction] = []
        for r in range(hdr_row + 1, ws.max_row + 1):
            row_vals = [ws.cell(r, c).value for c in range(1, min(20, ws.max_column + 1))]
            ref_raw = row_vals[col_map["ref"]] if col_map["ref"] < len(row_vals) else None
            if not ref_raw:
                continue
            ref = str(ref_raw).strip()
            txn_date = _parse_iso_date(row_vals[col_map["txn_date"]])
            if not txn_date:
                continue
            req_at = (
                str(row_vals[col_map["req_date"]] or "").strip()
                if "req_date" in col_map and col_map["req_date"] < len(row_vals)
                else ""
            )
            bank = (
                str(row_vals[col_map["bank"]] or "").strip()
                if "bank" in col_map and col_map["bank"] < len(row_vals)
                else ""
            )
            acct = (
                str(row_vals[col_map["acct"]] or "").strip()
                if "acct" in col_map and col_map["acct"] < len(row_vals)
                else ""
            )
            name = (
                str(row_vals[col_map["name"]] or "").strip()
                if "name" in col_map and col_map["name"] < len(row_vals)
                else ""
            )
            desc = (
                str(row_vals[col_map["desc"]] or "").replace("\r", " ").replace("\n", " ").strip()
                if "desc" in col_map and col_map["desc"] < len(row_vals)
                else ""
            )
            debit = abs(_parse_int_vnd(row_vals[col_map["debit"]])) if "debit" in col_map else 0
            credit = abs(_parse_int_vnd(row_vals[col_map["credit"]])) if "credit" in col_map else 0
            fee = abs(_parse_int_vnd(row_vals[col_map["fee"]])) if "fee" in col_map else 0
            vat = abs(_parse_int_vnd(row_vals[col_map["vat"]])) if "vat" in col_map else 0
            rb = (
                _parse_int_vnd(row_vals[col_map["balance"]])
                if "balance" in col_map and row_vals[col_map["balance"]] not in (None, "", " ")
                else None
            )
            fp = compute_tx_fingerprint(
                "TCB", account_number, txn_date, ref, debit, credit, fee, vat, rb, desc
            )
            transactions.append(
                ParsedTransaction(
                    txn_date=txn_date,
                    requesting_at=req_at,
                    reference_number=ref,
                    counterparty_bank=bank,
                    counterparty_account=acct,
                    counterparty_name=name,
                    description=desc,
                    debit_amount=debit,
                    credit_amount=credit,
                    fee_amount=fee,
                    vat_amount=vat,
                    running_balance=rb,
                    fingerprint_sha256=fp,
                )
            )
    finally:
        wb.close()

    if not period_from and transactions:
        dates = sorted(t.txn_date for t in transactions)
        period_from, period_to = dates[0], dates[-1]

    verified, verify_note, open_bal, close_bal = _verify_running_balance_stream(
        transactions, opening_balance, closing_balance
    )
    return ParsedStatement(
        bank_code="TCB",
        account_number=account_number or "79713",
        account_name=account_name or "INUT JSC",
        currency=currency or "VND",
        period_from=period_from,
        period_to=period_to,
        opening_balance=open_bal,
        closing_balance=close_bal,
        total_debit=sum(t.debit_amount for t in transactions),
        total_credit=sum(t.credit_amount for t in transactions),
        balance_verified=verified,
        verify_note=verify_note,
        file_sha256=file_sha256,
        filename=filename,
        transactions=transactions,
    )


def _parse_tcb_csv(content: bytes, filename: str, file_sha256: str) -> ParsedStatement:
    text = content.decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    hdr_row = None
    col_map: dict[str, int] = {}
    for idx, row in enumerate(rows[:30]):
        joined = " ".join(_norm_ascii(c) for c in row if c)
        if ("transaction date" in joined or "ngay giao dich" in joined) and (
            "reference" in joined or "so but toan" in joined
        ):
            hdr_row = idx
            col_map = _map_tcb_headers(row)
            break
    if hdr_row is None or "txn_date" not in col_map or "ref" not in col_map:
        raise ValueError(f"Không nhận diện được cấu trúc CSV Techcombank trong {filename}")

    account_number = ""
    account_name = ""
    currency = "VND"
    opening_balance: int | None = None
    closing_balance: int | None = None
    for row in rows[:hdr_row]:
        for i, cell in enumerate(row):
            nc = _norm_ascii(cell)
            if ("so tai khoan" in nc or "account number" in nc) and i + 1 < len(row):
                account_number = str(row[i + 1]).strip()
            elif ("ten tai khoan" in nc or "account name" in nc) and i + 1 < len(row):
                account_name = str(row[i + 1]).strip()
            elif ("loai tien" in nc or nc == "currency") and i + 1 < len(row):
                currency = str(row[i + 1]).strip() or "VND"
            elif ("opening balance" in nc or "so du dau" in nc) and i + 1 < len(row):
                opening_balance = _parse_int_vnd(row[i + 1])
            elif ("closing balance" in nc or "so du cuoi" in nc) and i + 1 < len(row):
                closing_balance = _parse_int_vnd(row[i + 1])

    transactions: list[ParsedTransaction] = []
    for row in rows[hdr_row + 1 :]:
        if col_map["ref"] >= len(row):
            continue
        ref = str(row[col_map["ref"]] or "").strip()
        if not ref:
            continue
        txn_date = _parse_iso_date(row[col_map["txn_date"]])
        if not txn_date:
            continue
        req_at = str(row[col_map["req_date"]] or "").strip() if "req_date" in col_map and col_map["req_date"] < len(row) else ""
        bank = str(row[col_map["bank"]] or "").strip() if "bank" in col_map and col_map["bank"] < len(row) else ""
        acct = str(row[col_map["acct"]] or "").strip() if "acct" in col_map and col_map["acct"] < len(row) else ""
        name = str(row[col_map["name"]] or "").strip() if "name" in col_map and col_map["name"] < len(row) else ""
        desc = str(row[col_map["desc"]] or "").replace("\r", " ").replace("\n", " ").strip() if "desc" in col_map and col_map["desc"] < len(row) else ""
        debit = abs(_parse_int_vnd(row[col_map["debit"]])) if "debit" in col_map and col_map["debit"] < len(row) else 0
        credit = abs(_parse_int_vnd(row[col_map["credit"]])) if "credit" in col_map and col_map["credit"] < len(row) else 0
        fee = abs(_parse_int_vnd(row[col_map["fee"]])) if "fee" in col_map and col_map["fee"] < len(row) else 0
        vat = abs(_parse_int_vnd(row[col_map["vat"]])) if "vat" in col_map and col_map["vat"] < len(row) else 0
        rb = (
            _parse_int_vnd(row[col_map["balance"]])
            if "balance" in col_map and col_map["balance"] < len(row) and str(row[col_map["balance"]]).strip()
            else None
        )
        fp = compute_tx_fingerprint(
            "TCB", account_number, txn_date, ref, debit, credit, fee, vat, rb, desc
        )
        transactions.append(
            ParsedTransaction(
                txn_date=txn_date,
                requesting_at=req_at,
                reference_number=ref,
                counterparty_bank=bank,
                counterparty_account=acct,
                counterparty_name=name,
                description=desc,
                debit_amount=debit,
                credit_amount=credit,
                fee_amount=fee,
                vat_amount=vat,
                running_balance=rb,
                fingerprint_sha256=fp,
            )
        )

    dates = sorted(t.txn_date for t in transactions)
    period_from = dates[0] if dates else ""
    period_to = dates[-1] if dates else ""
    verified, verify_note, open_bal, close_bal = _verify_running_balance_stream(
        transactions, opening_balance, closing_balance
    )
    return ParsedStatement(
        bank_code="TCB",
        account_number=account_number or "79713",
        account_name=account_name or "INUT JSC",
        currency=currency,
        period_from=period_from,
        period_to=period_to,
        opening_balance=open_bal,
        closing_balance=close_bal,
        total_debit=sum(t.debit_amount for t in transactions),
        total_credit=sum(t.credit_amount for t in transactions),
        balance_verified=verified,
        verify_note=verify_note,
        file_sha256=file_sha256,
        filename=filename,
        transactions=transactions,
    )


def _parse_vcb_html(content: bytes, filename: str, file_sha256: str) -> ParsedStatement:
    html = content.decode("utf-8", errors="replace")
    soup = BeautifulSoup(html, "lxml")
    rows = [
        [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
        for tr in soup.find_all("tr")
    ]
    account_number = ""
    account_name = ""
    currency = "VND"
    period_from = ""
    period_to = ""
    opening_balance: int | None = None
    closing_balance: int | None = None
    hdr_idx = None
    col_map: dict[str, int] = {}

    for idx, r in enumerate(rows):
        joined = " ".join(_norm_ascii(c) for c in r if c)
        if not joined:
            continue
        if "ngay giao dich" in joined and "so tham chieu" in joined:
            hdr_idx = idx
            for ci, cell in enumerate(r):
                nc = _norm_ascii(cell)
                if "ngay giao dich" in nc:
                    col_map["date"] = ci
                elif "so tham chieu" in nc:
                    col_map["ref"] = ci
                elif "ghi no" in nc:
                    col_map["debit"] = ci
                elif "ghi co" in nc:
                    col_map["credit"] = ci
                elif "mo ta" in nc or "dien giai" in nc:
                    col_map["desc"] = ci
            break
        for ci, cell in enumerate(r):
            nc = _norm_ascii(cell)
            if "so tai khoan" in nc and ci + 1 < len(r):
                account_number = str(r[ci + 1]).strip()
            elif "chu tai khoan" in nc and ci + 1 < len(r):
                account_name = str(r[ci + 1]).strip()
            elif "loai tien" in nc and ci + 1 < len(r):
                currency = str(r[ci + 1]).strip() or "VND"
            elif "tu:" in nc and "den:" in nc:
                pf, pt = _parse_period_text(cell)
                if pf and pt:
                    period_from, period_to = pf, pt
            elif "so du dau ky" in nc and ci + 1 < len(r):
                opening_balance = _parse_int_vnd(r[ci + 1])
            elif "so du cuoi ky" in nc and ci + 1 < len(r):
                closing_balance = _parse_int_vnd(r[ci + 1])

    if hdr_idx is None or "date" not in col_map:
        raise ValueError(f"Không nhận diện được bảng sao kê Vietcombank trong {filename}")

    transactions: list[ParsedTransaction] = []
    for r in rows[hdr_idx + 1 :]:
        if len(r) <= col_map["date"]:
            continue
        first_norm = _norm_ascii(r[0])
        if first_norm.startswith("tong so") or first_norm.startswith("tran trong"):
            break
        txn_date = _parse_iso_date(r[col_map["date"]])
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", txn_date):
            continue
        ref = str(r[col_map["ref"]] if "ref" in col_map and col_map["ref"] < len(r) else "").strip()
        debit = abs(_parse_int_vnd(r[col_map["debit"]])) if "debit" in col_map and col_map["debit"] < len(r) else 0
        credit = abs(_parse_int_vnd(r[col_map["credit"]])) if "credit" in col_map and col_map["credit"] < len(r) else 0
        desc = str(r[col_map["desc"]] if "desc" in col_map and col_map["desc"] < len(r) else "").replace("\r", " ").replace("\n", " ").strip()
        fp = compute_tx_fingerprint(
            "VCB", account_number or "VCB_INUT", txn_date, ref, debit, credit, 0, 0, None, desc
        )
        transactions.append(
            ParsedTransaction(
                txn_date=txn_date,
                requesting_at="",
                reference_number=ref,
                counterparty_bank="",
                counterparty_account="",
                counterparty_name="",
                description=desc,
                debit_amount=debit,
                credit_amount=credit,
                fee_amount=0,
                vat_amount=0,
                running_balance=None,
                fingerprint_sha256=fp,
            )
        )

    if not period_from and transactions:
        dates = sorted(t.txn_date for t in transactions)
        period_from, period_to = dates[0], dates[-1]

    verified, verify_note, open_bal, close_bal = _verify_running_balance_stream(
        transactions, opening_balance, closing_balance
    )
    return ParsedStatement(
        bank_code="VCB",
        account_number=account_number or "VCB_INUT",
        account_name=account_name or "INUT JSC",
        currency=currency,
        period_from=period_from,
        period_to=period_to,
        opening_balance=open_bal,
        closing_balance=close_bal,
        total_debit=sum(t.debit_amount for t in transactions),
        total_credit=sum(t.credit_amount for t in transactions),
        balance_verified=verified,
        verify_note=verify_note,
        file_sha256=file_sha256,
        filename=filename,
        transactions=transactions,
    )


def parse_bank_statement(content: bytes, filename: str) -> ParsedStatement:
    """Tu nhan dien va parse sao ke Techcombank (.xlsx/.csv) hoac Vietcombank (.xls HTML)."""
    if not content:
        raise ValueError("File sao kê rỗng")
    file_sha256 = hashlib.sha256(content).hexdigest()
    ext = Path(filename or "").suffix.lower()
    head = content[:512].lstrip()

    if ext == ".csv":
        return _parse_tcb_csv(content, filename, file_sha256)
    if head.startswith(b"<") or b"<html" in head.lower() or b"<table" in head.lower():
        return _parse_vcb_html(content, filename, file_sha256)
    if ext == ".xlsx" or content[:2] == b"PK":
        return _parse_tcb_xlsx(content, filename, file_sha256)
    if ext == ".xls":
        # Fallback try HTML first (VCB exports HTML with .xls suffix)
        return _parse_vcb_html(content, filename, file_sha256)
    raise ValueError(f"Định dạng sao kê chưa được hỗ trợ: {filename}")


def check_statements_continuity(
    statements: list[Any],
    transactions_by_account: dict[tuple[str, str], list[Any]] | None = None,
) -> dict[str, Any]:
    """Kiem tra tinh lien tuc so du giua cac ky sao ke va tren dong thoi gian giao dich."""
    issues: list[dict[str, Any]] = []
    by_acct: dict[tuple[str, str], list[Any]] = {}
    for st in statements:
        by_acct.setdefault((st.bank_code, st.account_number), []).append(st)

    account_summaries: list[dict[str, Any]] = []
    for (bank_code, acct), sts in sorted(by_acct.items()):
        # Sort chronologically; when period_from ties, prefer broader range ending later
        ordered = sorted(sts, key=lambda s: (s.period_from or "", s.period_to or "", getattr(s, "id", 0) or 0))
        min_from = min((s.period_from for s in ordered if s.period_from), default="")
        max_to = max((s.period_to for s in ordered if s.period_to), default="")

        # Verify statement-level unverified files
        for st in ordered:
            if not st.balance_verified:
                issues.append({
                    "severity": "danger",
                    "code": "statement_unverified",
                    "bank_code": bank_code,
                    "account_number": acct,
                    "filename": st.filename,
                    "message": f"{st.filename}: {st.verify_note}",
                })

        # Verify deduplicated running_balance chain when transactions have running_balance
        txs = (transactions_by_account or {}).get((bank_code, acct), [])
        tx_chain_ok = True
        if txs:
            # Sort by txn_date asc; for same day, chain running_balance using greedy link if needed
            by_date: dict[str, list[Any]] = {}
            for t in txs:
                by_date.setdefault(t.txn_date, []).append(t)
            prev_end_bal: int | None = None
            prev_date = ""
            for d in sorted(by_date.keys()):
                day_txs = [t for t in by_date[d] if t.running_balance is not None]
                if not day_txs:
                    continue
                if prev_end_bal is not None and len(day_txs) == 1:
                    t = day_txs[0]
                    expected = prev_end_bal + t.credit_amount - (t.debit_amount + t.fee_amount + t.vat_amount)
                    if expected != t.running_balance:
                        tx_chain_ok = False
                        issues.append({
                            "severity": "warning",
                            "code": "balance_chain_gap",
                            "bank_code": bank_code,
                            "account_number": acct,
                            "date_from": prev_date,
                            "date_to": d,
                            "message": f"{bank_code} {acct} ngày {d}: số dư kỳ vọng {expected:,}đ != thực tế {t.running_balance:,}đ (có thể thiếu giao dịch trung gian).",
                        })
                # For multi-tx same day, solve chain from prev_end_bal if possible, else find terminal balance
                if len(day_txs) > 1 and prev_end_bal is not None:
                    # Try ordering day transactions by id desc / requesting_at asc to chain
                    ordered_day = sorted(
                        day_txs,
                        key=lambda x: (x.requesting_at or "", -(x.id or 0)),
                    )
                    bal = prev_end_bal
                    chained = True
                    for t in ordered_day:
                        bal += t.credit_amount - (t.debit_amount + t.fee_amount + t.vat_amount)
                        if bal != t.running_balance:
                            chained = False
                            break
                    if chained:
                        prev_end_bal = bal
                        prev_date = d
                        continue
                    # Fallback: try reverse order (same-day batch exports)
                    bal = prev_end_bal
                    chained_rev = True
                    for t in reversed(ordered_day):
                        bal += t.credit_amount - (t.debit_amount + t.fee_amount + t.vat_amount)
                        if bal != t.running_balance:
                            chained_rev = False
                            break
                    if chained_rev:
                        prev_end_bal = bal
                        prev_date = d
                        continue
                    # Check net day delta against any running balance matching start + net
                    net_day = sum(t.credit_amount - (t.debit_amount + t.fee_amount + t.vat_amount) for t in day_txs)
                    candidate_end = prev_end_bal + net_day
                    if any(t.running_balance == candidate_end for t in day_txs):
                        prev_end_bal = candidate_end
                        prev_date = d
                        continue
                    tx_chain_ok = False
                    issues.append({
                        "severity": "warning",
                        "code": "balance_chain_gap",
                        "bank_code": bank_code,
                        "account_number": acct,
                        "date_from": prev_date,
                        "date_to": d,
                        "message": f"{bank_code} {acct} ngày {d}: tổng phát sinh trong ngày không nối khớp số dư trước đó ({prev_end_bal:,}đ).",
                    })
                    prev_end_bal = day_txs[0].running_balance
                    prev_date = d
                else:
                    # First day or single tx
                    if len(day_txs) == 1:
                        prev_end_bal = day_txs[0].running_balance
                    else:
                        ordered_day = sorted(day_txs, key=lambda x: (x.requesting_at or "", -(x.id or 0)))
                        prev_end_bal = ordered_day[-1].running_balance
                    prev_date = d
        else:
            # Statement boundary check for accounts without per-row running_balance (e.g. VCB)
            non_overlap: list[Any] = []
            for st in ordered:
                if non_overlap and st.period_from <= non_overlap[-1].period_to:
                    # Merge/skip narrower overlapping export if same end or covered
                    if st.period_to <= non_overlap[-1].period_to:
                        continue
                non_overlap.append(st)
            for prev_st, cur_st in zip(non_overlap, non_overlap[1:]):
                if prev_st.period_to and cur_st.period_from:
                    d_prev = date.fromisoformat(prev_st.period_to)
                    d_cur = date.fromisoformat(cur_st.period_from)
                    if (d_cur - d_prev).days > 1:
                        issues.append({
                            "severity": "warning",
                            "code": "period_gap",
                            "bank_code": bank_code,
                            "account_number": acct,
                            "message": f"{bank_code} {acct}: thiếu sao kê từ {prev_st.period_to} đến {cur_st.period_from}.",
                        })
                    elif prev_st.closing_balance != cur_st.opening_balance:
                        tx_chain_ok = False
                        issues.append({
                            "severity": "warning",
                            "code": "statement_balance_mismatch",
                            "bank_code": bank_code,
                            "account_number": acct,
                            "message": f"{bank_code} {acct}: cuối kỳ {prev_st.filename} ({prev_st.closing_balance:,}đ) != đầu kỳ {cur_st.filename} ({cur_st.opening_balance:,}đ).",
                        })

        account_summaries.append({
            "bank_code": bank_code,
            "account_number": acct,
            "statement_count": len(ordered),
            "period_from": min_from,
            "period_to": max_to,
            "verified": tx_chain_ok and all(s.balance_verified for s in ordered),
        })

    return {
        "ok": len(issues) == 0,
        "accounts": account_summaries,
        "issues": issues,
    }
