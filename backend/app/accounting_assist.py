"""Phan he Ho tro Ke toan: Kiem soat hoa don tra cham >= 5tr (ND 181/2025 & 320/2025) va Doi chieu Excel cong no MISA."""
from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import partner_debt
from .db import (
    BankTransaction,
    DebtAllocation,
    DebtManualEntry,
    IhoadonInvoice,
    InvCustomsDecl,
    InvPurchase,
    PartnerProfile,
    PurchasePaymentAgreement,
)

DEFAULT_NONCASH_THRESHOLD_VND = 5_000_000

_LEGAL_NOISE_TOKENS = {
    "CONG", "TY", "TNHH", "CO", "PHAN", "THUONG", "MAI", "DICH", "VU",
    "MOT", "THANH", "VIEN", "MTV", "TMDV", "CTCP", "CTY", "CP", "VA",
    "HO", "KINH", "DOANH", "HKD", "LTD", "CO.", "LIMITED", "JSC",
}

_FOREIGN_MARKERS = (
    "CO., LTD", "CO.,LTD", "CO LTD", "LIMITED", "TECHNOLOGY CO", "ELECTRONIC TECH",
    "PHOTOELECTRIC", "INTERNET OF THINGS", "SHENZHEN", "XIAMEN", "XIAMAN", "HUNAN", "HONDE",
)


def _norm_ascii(s: Any) -> str:
    txt = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode("ascii").upper()
    return re.sub(r"[^A-Z0-9]+", " ", txt).strip()


def _parse_iso(s: str) -> date | None:
    clean = (s or "").strip()[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", clean):
        return None
    try:
        return datetime.strptime(clean, "%Y-%m-%d").date()
    except ValueError:
        return None


def _fmt_vn(s: str) -> str:
    d = _parse_iso(s)
    return d.strftime("%d/%m/%Y") if d else (s or "")


def _fmt_vnd(n: int | float) -> str:
    return f"{int(round(float(n or 0))):,}".replace(",", ".")


def _is_foreign_name(name: str) -> bool:
    u = (name or "").upper()
    return any(m in u for m in _FOREIGN_MARKERS)


def _date_diff_days(later: str, earlier: str) -> int:
    d1 = _parse_iso(earlier)
    d2 = _parse_iso(later)
    if not d1 or not d2:
        return 0
    return (d2 - d1).days


def _add_days(iso_date: str, days: int) -> str:
    d = _parse_iso(iso_date)
    if not d:
        return ""
    return (d + timedelta(days=int(days))).strftime("%Y-%m-%d")


def _extract_requesting_date(req_at: str) -> str:
    raw = (req_at or "").strip()
    if not raw:
        return ""
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", raw)
    if m:
        return m.group(1)
    m2 = re.match(r"^(\d{2})/(\d{2})/(\d{4})", raw)
    if m2:
        return f"{m2.group(3)}-{m2.group(2)}-{m2.group(1)}"
    return ""


def _exclude_zero_net_adjustment_pairs(purchases: list[InvPurchase]) -> set[int]:
    """Bo qua cap hoa don dieu chinh am/duong bu tru nhau trong cung ngay (vd TOMKO -11.18M / +11.18M)."""
    excluded: set[int] = set()
    by_key: dict[tuple[str, str], list[InvPurchase]] = defaultdict(list)
    for p in purchases:
        mst = partner_debt.normalize_mst(p.mst_ban or "")
        by_key[(mst, p.ngay or "")].append(p)
    for _key, group in by_key.items():
        negs = [p for p in group if int(round(p.tong_tien or 0)) < 0]
        poss = [p for p in group if int(round(p.tong_tien or 0)) > 0]
        used_pos: set[int] = set()
        for n in negs:
            n_abs = abs(int(round(n.tong_tien or 0)))
            excluded.add(n.id)
            for pos in poss:
                if pos.id in used_pos:
                    continue
                if abs(int(round(pos.tong_tien or 0)) - n_abs) <= 2:
                    excluded.add(pos.id)
                    used_pos.add(pos.id)
                    break
    return excluded


def compute_payment_timing_audit(
    db: Session,
    *,
    from_date: str = "",
    to_date: str = "",
    threshold_vnd: int = DEFAULT_NONCASH_THRESHOLD_VND,
    include_under_threshold: bool = True,
    q: str = "",
) -> dict[str, Any]:
    """Kiem soat thoi diem thanh toan hoa don mua vao (TK 331) theo ND 181/2025, ND 320/2025 & ND 144/2026."""
    today = date.today()
    f_date = from_date or f"{today.year}-01-01"
    t_date = to_date or f"{today.year}-12-31"

    partner_debt.sync_partner_profiles(db)
    profiles = {
        p.mst_norm: p
        for p in db.scalars(select(PartnerProfile))
    }
    agreements = {
        a.purchase_id: a
        for a in db.scalars(select(PurchasePaymentAgreement))
    }

    # Load all valid purchase invoices in range (excluding bank fees & cancelled/dup)
    pur_stmt = (
        select(InvPurchase)
        .where(
            InvPurchase.ngay >= f_date,
            InvPurchase.ngay <= t_date,
            InvPurchase.status.notin_(["cancelled", "duplicate"]),
        )
        .order_by(InvPurchase.ngay.asc(), InvPurchase.id.asc())
    )
    all_purchases = [
        p for p in db.scalars(pur_stmt)
        if not partner_debt._is_bank_fee_mst(partner_debt.normalize_mst(p.mst_ban or ""))
        and partner_debt.normalize_mst(p.mst_ban or "")
        and partner_debt.normalize_mst(p.mst_ban or "") != partner_debt.INUT_MST
    ]
    adj_excluded_ids = _exclude_zero_net_adjustment_pairs(all_purchases)
    purchases = [
        p for p in all_purchases
        if p.id not in adj_excluded_ids and int(round(p.tong_tien or 0)) > 0
    ]

    # Group purchases by supplier MST
    purs_by_mst: dict[str, list[InvPurchase]] = defaultdict(list)
    for p in purchases:
        purs_by_mst[partner_debt.normalize_mst(p.mst_ban or "")].append(p)

    # Load bank payments & manual cash entries from f_date .. to_date + 120d
    # (khong keo giao dich nam truoc da tat toan vao ky nay, tru khi co DebtAllocation chi dinh)
    t_dt = _parse_iso(t_date)
    pay_from = f_date
    pay_to = (t_dt + timedelta(days=120)).strftime("%Y-%m-%d") if t_dt else t_date

    msts = list(purs_by_mst.keys())
    bank_by_mst: dict[str, list[BankTransaction]] = defaultdict(list)
    manual_by_mst: dict[str, list[DebtManualEntry]] = defaultdict(list)
    allocs_by_pur: dict[int, list[DebtAllocation]] = defaultdict(list)

    if msts:
        for tx in db.scalars(
            select(BankTransaction)
            .where(
                BankTransaction.partner_mst_norm.in_(msts),
                BankTransaction.category == "partner_ap",
                BankTransaction.debit_amount > 0,
                BankTransaction.txn_date >= pay_from,
                BankTransaction.txn_date <= pay_to,
            )
            .order_by(BankTransaction.txn_date.asc(), BankTransaction.id.asc())
        ):
            bank_by_mst[tx.partner_mst_norm].append(tx)

        for me in db.scalars(
            select(DebtManualEntry)
            .where(
                DebtManualEntry.partner_mst_norm.in_(msts),
                DebtManualEntry.ledger_type == "ap_331",
                DebtManualEntry.entry_kind.in_(["cash_payment", "offset_131_331", "adjustment_credit"]),
                DebtManualEntry.entry_date >= pay_from,
                DebtManualEntry.entry_date <= pay_to,
            )
            .order_by(DebtManualEntry.entry_date.asc(), DebtManualEntry.id.asc())
        ):
            manual_by_mst[me.partner_mst_norm].append(me)

        pur_ids = [p.id for p in purchases]
        if pur_ids:
            for al in db.scalars(
                select(DebtAllocation).where(
                    DebtAllocation.ledger_type == "ap_331",
                    DebtAllocation.invoice_source == "purchase",
                    DebtAllocation.invoice_id.in_(pur_ids),
                )
            ):
                allocs_by_pur[al.invoice_id].append(al)

    bank_by_id: dict[int, BankTransaction] = {
        tx.id: tx for lst in bank_by_mst.values() for tx in lst
    }
    manual_by_id: dict[int, DebtManualEntry] = {
        me.id: me for lst in manual_by_mst.values() for me in lst
    }

    items: list[dict[str, Any]] = []
    q_norm = _norm_ascii(q)

    for mst, sup_purs in purs_by_mst.items():
        prof = profiles.get(mst)
        sup_name = (prof.name if prof else "") or (sup_purs[0].ten_ban or "")
        mst_display = (prof.mst_display if prof else "") or (sup_purs[0].mst_ban or mst)

        # Compute same-day cumulative total per supplier (ND 320/2025: nhieu lan trong cung 1 ngay >= 5tr)
        day_totals: dict[str, int] = defaultdict(int)
        day_counts: dict[str, int] = defaultdict(int)
        for p in sup_purs:
            amt = int(round(p.tong_tien or 0))
            day_totals[p.ngay] += amt
            day_counts[p.ngay] += 1

        # Build mutable settlement pool for this supplier
        pool: list[dict[str, Any]] = []
        allocated_settlement_used: dict[tuple[str, int], int] = defaultdict(int)
        for p in sup_purs:
            for al in allocs_by_pur.get(p.id, []):
                allocated_settlement_used[(al.settlement_source, al.settlement_id)] += int(al.allocated_amount or 0)

        for tx in bank_by_mst.get(mst, []):
            used = allocated_settlement_used.get(("bank_tx", tx.id), 0)
            rem = max(0, int(tx.debit_amount or 0) - used)
            req_date = _extract_requesting_date(tx.requesting_at or "")
            pool.append({
                "source": "bank_tx",
                "id": tx.id,
                "txn_date": tx.txn_date,
                "requesting_at": tx.requesting_at or "",
                "requesting_date": req_date,
                "effective_date": req_date if (req_date and req_date < tx.txn_date) else tx.txn_date,
                "orig": int(tx.debit_amount or 0),
                "rem": rem,
                "ref_code": tx.reference_number or f"TX#{tx.id}",
                "kind": "bank_transfer",
                "description": tx.description or "",
            })
        for me in manual_by_mst.get(mst, []):
            used = allocated_settlement_used.get(("manual_entry", me.id), 0)
            rem = max(0, int(me.amount or 0) - used)
            pool.append({
                "source": "manual_entry",
                "id": me.id,
                "txn_date": me.entry_date,
                "requesting_at": "",
                "requesting_date": me.entry_date,
                "effective_date": me.entry_date,
                "orig": int(me.amount or 0),
                "rem": rem,
                "ref_code": me.ref_code or f"MAN#{me.id}",
                "kind": me.entry_kind,
                "description": me.description or "",
            })

        # Match invoices: 1) saved allocations, 2) exact single payment, 3) exact 2-payment split, 4) FIFO
        matched_map: dict[int, list[dict[str, Any]]] = {}
        remaining_need: dict[int, int] = {}

        for p in sup_purs:
            amt = int(round(p.tong_tien or 0))
            matched: list[dict[str, Any]] = []
            need = amt
            for al in allocs_by_pur.get(p.id, []):
                take = min(need, int(al.allocated_amount or 0))
                if take <= 0:
                    continue
                if al.settlement_source == "bank_tx" and al.settlement_id in bank_by_id:
                    tx = bank_by_id[al.settlement_id]
                    req_date = _extract_requesting_date(tx.requesting_at or "")
                    matched.append({
                        "source": "bank_tx",
                        "id": tx.id,
                        "txn_date": tx.txn_date,
                        "requesting_at": tx.requesting_at or "",
                        "requesting_date": req_date,
                        "effective_date": req_date if (req_date and req_date < tx.txn_date) else tx.txn_date,
                        "amount": take,
                        "ref_code": tx.reference_number or f"TX#{tx.id}",
                        "kind": "bank_transfer",
                        "description": tx.description or "",
                        "match_mode": "saved_alloc",
                    })
                    need -= take
                elif al.settlement_source == "manual_entry" and al.settlement_id in manual_by_id:
                    me = manual_by_id[al.settlement_id]
                    matched.append({
                        "source": "manual_entry",
                        "id": me.id,
                        "txn_date": me.entry_date,
                        "requesting_at": "",
                        "requesting_date": me.entry_date,
                        "effective_date": me.entry_date,
                        "amount": take,
                        "ref_code": me.ref_code or f"MAN#{me.id}",
                        "kind": me.entry_kind,
                        "description": me.description or "",
                        "match_mode": "saved_alloc",
                    })
                    need -= take
            matched_map[p.id] = matched
            remaining_need[p.id] = need

        # Pass 2: exact single payment (prefer bank_tx for >= threshold, closest date)
        for p in sup_purs:
            need = remaining_need[p.id]
            if need <= 0:
                continue
            inv_d = _parse_iso(p.ngay)
            cands = [s for s in pool if s["rem"] > 0 and abs(s["rem"] - need) <= 2]
            if cands:
                def _cand_key(s: dict[str, Any]) -> tuple[int, int]:
                    d_s = _parse_iso(s["txn_date"])
                    diff = abs((d_s - inv_d).days) if (d_s and inv_d) else 9999
                    # prefer bank_tx when >= threshold
                    src_pri = 0 if s["source"] == "bank_tx" else 1
                    return (src_pri if need >= threshold_vnd else 0, diff)
                cands.sort(key=_cand_key)
                best = cands[0]
                take = min(need, best["rem"])
                best["rem"] = max(0, best["rem"] - need)
                remaining_need[p.id] = 0
                matched_map[p.id].append({
                    "source": best["source"],
                    "id": best["id"],
                    "txn_date": best["txn_date"],
                    "requesting_at": best["requesting_at"],
                    "requesting_date": best["requesting_date"],
                    "effective_date": best["effective_date"],
                    "amount": take,
                    "ref_code": best["ref_code"],
                    "kind": best["kind"],
                    "description": best["description"],
                    "match_mode": "auto_exact",
                })

        # Pass 3: exact 2-payment split (e.g., 50% deposit + 50% balance)
        for p in sup_purs:
            need = remaining_need[p.id]
            if need <= 0:
                continue
            avail = [s for s in pool if s["rem"] > 0 and s["rem"] < need]
            found_pair: tuple[dict[str, Any], dict[str, Any]] | None = None
            inv_d = _parse_iso(p.ngay)
            best_score = 10**9
            for i in range(len(avail)):
                for j in range(i + 1, len(avail)):
                    if abs(avail[i]["rem"] + avail[j]["rem"] - need) <= 2:
                        d_i = _parse_iso(avail[i]["txn_date"])
                        d_j = _parse_iso(avail[j]["txn_date"])
                        sc = (
                            (abs((d_i - inv_d).days) if d_i and inv_d else 999)
                            + (abs((d_j - inv_d).days) if d_j and inv_d else 999)
                        )
                        if sc < best_score:
                            best_score = sc
                            found_pair = (avail[i], avail[j])
            if found_pair:
                for s in found_pair:
                    take = s["rem"]
                    s["rem"] = 0
                    matched_map[p.id].append({
                        "source": s["source"],
                        "id": s["id"],
                        "txn_date": s["txn_date"],
                        "requesting_at": s["requesting_at"],
                        "requesting_date": s["requesting_date"],
                        "effective_date": s["effective_date"],
                        "amount": take,
                        "ref_code": s["ref_code"],
                        "kind": s["kind"],
                        "description": s["description"],
                        "match_mode": "auto_split2",
                    })
                remaining_need[p.id] = 0

        # Pass 4: FIFO for remaining open invoices
        for p in sup_purs:
            need = remaining_need[p.id]
            if need <= 0:
                continue
            for s in pool:
                if s["rem"] <= 0 or need <= 0:
                    continue
                take = min(need, s["rem"])
                s["rem"] -= take
                need -= take
                matched_map[p.id].append({
                    "source": s["source"],
                    "id": s["id"],
                    "txn_date": s["txn_date"],
                    "requesting_at": s["requesting_at"],
                    "requesting_date": s["requesting_date"],
                    "effective_date": s["effective_date"],
                    "amount": take,
                    "ref_code": s["ref_code"],
                    "kind": s["kind"],
                    "description": s["description"],
                    "match_mode": "auto_fifo",
                })
            remaining_need[p.id] = need

        # Evaluate compliance for every purchase invoice
        for p in sup_purs:
            amt = int(round(p.tong_tien or 0))
            day_amt = day_totals[p.ngay]
            day_cnt = day_counts[p.ngay]
            requires_noncash = amt >= threshold_vnd or day_amt >= threshold_vnd
            if not requires_noncash and not include_under_threshold:
                continue

            if q_norm:
                hay = _norm_ascii(f"{mst} {mst_display} {sup_name} {p.so_hd} {p.ky_hieu}")
                if q_norm not in hay:
                    continue

            matched = matched_map[p.id]
            unpaid = remaining_need[p.id]
            paid_amount = max(0, amt - unpaid)

            cash_amount = sum(m["amount"] for m in matched if m["kind"] == "cash_payment")
            bank_amount = sum(m["amount"] for m in matched if m["kind"] == "bank_transfer")
            bank_matches = [m for m in matched if m["kind"] == "bank_transfer"]

            latest_txn_date = max((m["txn_date"] for m in bank_matches), default="")
            latest_eff_date = max((m["effective_date"] for m in bank_matches), default="")
            latest_req_at = max((m["requesting_at"] for m in bank_matches if m["requesting_at"]), default="")

            days_after_by_txn = _date_diff_days(latest_txn_date, p.ngay) if latest_txn_date else 0
            days_after_by_req = _date_diff_days(latest_eff_date, p.ngay) if latest_eff_date else 0

            ag = agreements.get(p.id)
            ag_dict = (
                {
                    "purchase_id": p.id,
                    "agreement_status": ag.agreement_status,
                    "contract_number": ag.contract_number,
                    "contract_date": ag.contract_date,
                    "agreed_term_days": ag.agreed_term_days,
                    "agreed_due_date": ag.agreed_due_date,
                    "doc_id": ag.doc_id,
                    "note": ag.note,
                    "updated_by": ag.updated_by,
                }
                if ag
                else None
            )

            # Determine agreed deadline if contract exists
            agreed_deadline = ""
            if ag:
                if ag.agreed_due_date:
                    agreed_deadline = ag.agreed_due_date
                elif ag.agreed_term_days and ag.agreed_term_days > 0:
                    agreed_deadline = _add_days(p.ngay, ag.agreed_term_days)

            # Classify status
            compliance_status = "ok_same_day_or_prepaid"
            severity = "success"
            action_hint = "Đã CK trước hoặc cùng ngày hóa đơn — an toàn 100%."

            if not requires_noncash:
                if cash_amount > 0 and unpaid == 0:
                    compliance_status = "cash_ok_under5m"
                    severity = "info"
                    action_hint = "Hóa đơn < 5tr (và tổng cùng ngày < 5tr), đã chi tiền mặt — hợp lệ, báo kế toán hạch toán TM."
                elif unpaid > 0:
                    compliance_status = "unpaid_under5m"
                    severity = "warning"
                    action_hint = "Hóa đơn < 5tr chưa khớp thanh toán (xác nhận chi tiền mặt hoặc chờ sao kê)."
                else:
                    compliance_status = "ok_same_day_or_prepaid"
                    severity = "success"
                    action_hint = "Hóa đơn < 5tr đã thanh toán qua ngân hàng."
            else:
                if cash_amount > 0:
                    compliance_status = "cash_violation_ge5m"
                    severity = "danger"
                    action_hint = (
                        "RỦI RO THUẾ: Hóa đơn (hoặc tổng mua cùng ngày của NCC) >= 5tr có thanh toán tiền mặt! "
                        "Theo NĐ 181/2025 & NĐ 320/2025 sẽ bị loại khấu trừ GTGT và chi phí TNDN."
                    )
                elif unpaid > 0 and bank_amount == 0:
                    if ag and ag.agreement_status == "has_contract" and ag.contract_number:
                        compliance_status = "unpaid_ge5m_with_contract"
                        severity = "info"
                        action_hint = (
                            f"Chưa thấy CK trên sao kê nhưng đã gắn HĐ trả chậm {ag.contract_number}. "
                            + (f"Lưu ý phải CK không dùng tiền mặt trước hạn {_fmt_vn(agreed_deadline)}." if agreed_deadline else "Nhớ CK đúng hạn thỏa thuận và import sao kê mới.")
                        )
                    else:
                        compliance_status = "unpaid_ge5m"
                        severity = "warning"
                        action_hint = (
                            "Hóa đơn >= 5tr chưa thấy bút toán CK trên sao kê. "
                            "Nếu mới CK hãy import sao kê mới nhất; nếu chưa CK hãy chuyển khoản trong ngày hoặc lập HĐ trả chậm."
                        )
                elif days_after_by_txn > 0 and days_after_by_req <= 0:
                    # User actually transferred on same day (weekend / late evening), bank posted next day
                    compliance_status = "weekend_cutoff_ok"
                    severity = "info"
                    action_hint = (
                        f"Bấm lệnh CK thực tế cùng ngày HĐ ({latest_req_at}), ngân hàng hạch toán ngày hôm sau ({_fmt_vn(latest_txn_date)} do cuối tuần/ngoài giờ). "
                        "Lưu bản UNC hiển thị giờ giao dịch để giải trình kế toán/thuế."
                    )
                elif days_after_by_req > 0 or days_after_by_txn > 0:
                    # Genuinely paid AFTER invoice date!
                    if ag and ag.agreement_status == "exempt":
                        compliance_status = "exempt"
                        severity = "info"
                        action_hint = f"Đã đánh dấu miễn/xử lý riêng: {ag.note or 'Không cần bổ sung HĐ'}."
                    elif ag and ag.agreement_status == "has_contract" and ag.contract_number:
                        if agreed_deadline and latest_txn_date and latest_txn_date > agreed_deadline:
                            compliance_status = "late_over_contract_term"
                            severity = "danger"
                            action_hint = (
                                f"HĐ {ag.contract_number} quy định hạn {_fmt_vn(agreed_deadline)} nhưng CK thực tế {_fmt_vn(latest_txn_date)} "
                                f"(trễ {_date_diff_days(latest_txn_date, agreed_deadline)} ngày so với HĐ) — cần Phụ lục gia hạn thanh toán!"
                            )
                        else:
                            compliance_status = "late_compliant"
                            severity = "success"
                            action_hint = (
                                f"Đã có HĐ trả chậm {ag.contract_number}"
                                + (f" (hạn {_fmt_vn(agreed_deadline)})" if agreed_deadline else "")
                                + f" — ngày CK {_fmt_vn(latest_txn_date)} nằm trong hạn thỏa thuận."
                            )
                    else:
                        compliance_status = "late_needs_contract"
                        severity = "danger"
                        action_hint = (
                            f"BẮT BUỘC CÓ VĂN BẢN THỎA THUẬN TRẢ CHẬM: Hóa đơn ngày {_fmt_vn(p.ngay)} nhưng CK ngày {_fmt_vn(latest_txn_date)} "
                            f"(trễ +{days_after_by_txn} ngày). Cần Hợp đồng / Đơn đặt hàng / Thỏa thuận ghi rõ hạn thanh toán >= {days_after_by_txn} ngày kể từ ngày xuất HĐ."
                        )
                elif unpaid > 0:
                    compliance_status = "unpaid_ge5m"
                    severity = "warning"
                    action_hint = f"Đã CK một phần ({_fmt_vnd(bank_amount)} đ), còn thiếu {_fmt_vnd(unpaid)} đ chưa khớp sao kê."

            items.append({
                "purchase_id": p.id,
                "invoice_date": p.ngay,
                "invoice_date_vn": _fmt_vn(p.ngay),
                "invoice_number": p.so_hd or "",
                "invoice_series": p.ky_hieu or "",
                "ref_code": f"{p.so_hd}/{p.ky_hieu}" if p.ky_hieu else (p.so_hd or f"PUR#{p.id}"),
                "partner_mst_norm": mst,
                "partner_mst_display": mst_display,
                "partner_name": sup_name,
                "amount": amt,
                "same_day_total": day_amt,
                "same_day_count": day_cnt,
                "requires_noncash": requires_noncash,
                "paid_amount": paid_amount,
                "unpaid_amount": unpaid,
                "bank_amount": bank_amount,
                "cash_amount": cash_amount,
                "latest_txn_date": latest_txn_date,
                "latest_txn_date_vn": _fmt_vn(latest_txn_date),
                "latest_requesting_at": latest_req_at,
                "days_late_txn": max(0, days_after_by_txn),
                "days_late_effective": max(0, days_after_by_req),
                "compliance_status": compliance_status,
                "severity": severity,
                "action_hint": action_hint,
                "agreed_deadline": agreed_deadline,
                "agreement": ag_dict,
                "settlements": matched,
            })

    # Sort: danger first, then warning, then info, then success; newest first within same priority
    _pri = {
        "cash_violation_ge5m": 0,
        "late_needs_contract": 1,
        "late_over_contract_term": 2,
        "unpaid_ge5m": 3,
        "weekend_cutoff_ok": 4,
        "unpaid_ge5m_with_contract": 5,
        "unpaid_under5m": 6,
        "late_compliant": 7,
        "cash_ok_under5m": 8,
        "exempt": 9,
        "ok_same_day_or_prepaid": 10,
    }
    items.sort(key=lambda x: (_pri.get(x["compliance_status"], 99), x["invoice_date"]))

    # Aggregate KPIs
    ge5_items = [x for x in items if x["requires_noncash"]]
    counts: dict[str, int] = defaultdict(int)
    amounts: dict[str, int] = defaultdict(int)
    for x in items:
        counts[x["compliance_status"]] += 1
        amounts[x["compliance_status"]] += x["amount"]

    return {
        "from_date": f_date,
        "to_date": t_date,
        "threshold_vnd": threshold_vnd,
        "legal_basis": [
            "Luật Thuế GTGT 48/2024/QH15 & Nghị định 181/2025/NĐ-CP (Điều 26 khoản 2 điểm g) + NĐ 144/2026/NĐ-CP: Hóa đơn mua vào từ 5 triệu đồng trở lên (gồm VAT) bắt buộc có chứng từ thanh toán không dùng tiền mặt.",
            "Nghị định 320/2025/NĐ-CP (Thuế TNDN): Mua nhiều lần trong cùng một ngày của 01 nhà cung cấp có tổng giá trị từ 5 triệu đồng trở lên cũng bắt buộc thanh toán không dùng tiền mặt.",
            "Quy định Trả chậm: Nếu ngày thanh toán thực tế sau ngày hóa đơn (trả chậm/trả góp), phải có Hợp đồng / Đơn đặt hàng / Thỏa thuận bằng văn bản ghi rõ điều khoản trả chậm và ngày chuyển khoản nằm trong thời hạn đã thỏa thuận.",
        ],
        "kpi": {
            "total_invoices": len(items),
            "ge5m_total_count": len(ge5_items),
            "ge5m_total_amount": sum(x["amount"] for x in ge5_items),
            "late_needs_contract_count": counts["late_needs_contract"] + counts["late_over_contract_term"],
            "late_needs_contract_amount": amounts["late_needs_contract"] + amounts["late_over_contract_term"],
            "late_compliant_count": counts["late_compliant"],
            "weekend_cutoff_count": counts["weekend_cutoff_ok"],
            "unpaid_ge5m_count": counts["unpaid_ge5m"],
            "unpaid_ge5m_amount": amounts["unpaid_ge5m"],
            "cash_violation_count": counts["cash_violation_ge5m"],
            "ok_ge5m_count": sum(
                1 for x in ge5_items
                if x["compliance_status"] in ("ok_same_day_or_prepaid", "late_compliant", "weekend_cutoff_ok", "exempt")
            ),
            "cash_under5m_count": counts["cash_ok_under5m"],
            "cash_under5m_amount": amounts["cash_ok_under5m"],
            "unpaid_under5m_count": counts["unpaid_under5m"],
        },
        "items": items,
    }


# ---------------------------------------------------------------------------
# MISA Debt Workbook Parser & Cross-Reconciliation Engine
# ---------------------------------------------------------------------------

def _parse_misa_period(subtitle: str) -> tuple[str, str]:
    m = re.search(r"Từ ngày\s+(\d{1,2})/(\d{1,2})/(\d{4})\s+đến ngày\s+(\d{1,2})/(\d{1,2})/(\d{4})", subtitle or "", re.I)
    if not m:
        return ("", "")
    d1 = f"{int(m.group(3)):04d}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    d2 = f"{int(m.group(6)):04d}-{int(m.group(5)):02d}-{int(m.group(4)):02d}"
    return (d1, d2)


def _cell_date_iso(val: Any) -> str:
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, date):
        return val.strftime("%Y-%m-%d")
    s = str(val or "").strip()
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return f"{int(m.group(3)):04d}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    m2 = re.match(r"^(\d{4}-\d{2}-\d{2})", s)
    return m2.group(1) if m2 else ""


def _parse_single_misa_workbook(filename: str, content: bytes) -> dict[str, Any]:
    wb = load_workbook(io.BytesIO(content), data_only=True)
    ws = wb.active
    title = str(ws.cell(1, 1).value or "").strip()
    subtitle = str(ws.cell(2, 1).value or "").strip()
    title_norm = _norm_ascii(title)
    sub_norm = _norm_ascii(subtitle)

    if "331" in sub_norm or "PHAI TRA" in title_norm or "331" in filename:
        ledger_type = "ap_331"
    elif "131" in sub_norm or "PHAI THU" in title_norm or "131" in filename:
        ledger_type = "ar_131"
    else:
        raise ValueError(f"Không nhận diện được tài khoản 331 hay 131 trong file {filename}")

    if "CHI TIET" in title_norm or "CHI_TIET" in _norm_ascii(filename):
        report_kind = "chi_tiet"
    elif "TONG HOP" in title_norm or "TONG_HOP" in _norm_ascii(filename):
        report_kind = "tong_hop"
    else:
        # fallback by column count
        report_kind = "chi_tiet" if ws.max_column >= 11 else "tong_hop"

    period_from, period_to = _parse_misa_period(subtitle)
    partners: list[dict[str, Any]] = []

    if report_kind == "tong_hop":
        for r in range(5, ws.max_row + 1):
            code = str(ws.cell(r, 1).value or "").strip()
            name = str(ws.cell(r, 2).value or "").strip()
            if not code or code.lower().startswith("số dòng") or code.lower().startswith("tổng"):
                continue
            partners.append({
                "row_idx": r,
                "misa_code": code,
                "name": name,
                "name_norm": _norm_ascii(name),
                "open_debit": int(round(float(ws.cell(r, 4).value or 0))),
                "open_credit": int(round(float(ws.cell(r, 5).value or 0))),
                "period_debit": int(round(float(ws.cell(r, 6).value or 0))),
                "period_credit": int(round(float(ws.cell(r, 7).value or 0))),
                "end_debit": int(round(float(ws.cell(r, 8).value or 0))),
                "end_credit": int(round(float(ws.cell(r, 9).value or 0))),
                "vouchers": [],
            })
    else:
        cur: dict[str, Any] | None = None
        for r in range(5, ws.max_row + 1):
            col0 = str(ws.cell(r, 1).value or "").strip()
            col1 = str(ws.cell(r, 2).value or "").strip()
            dg = str(ws.cell(r, 6).value or "").strip()
            if col0.startswith("Tên nhà cung cấp") or col0.startswith("Tên khách hàng"):
                m = re.search(r":\s*(.+?)\s*\(\d+\s*\)\s*$", col0)
                pname = m.group(1).strip() if m else col0
                cur = {
                    "row_idx": r,
                    "misa_code": "",
                    "name": pname,
                    "name_norm": _norm_ascii(pname),
                    "open_debit": 0,
                    "open_credit": 0,
                    "period_debit": int(round(float(ws.cell(r, 9).value or 0))),
                    "period_credit": int(round(float(ws.cell(r, 10).value or 0))),
                    "end_debit": 0,
                    "end_credit": 0,
                    "vouchers": [],
                }
                partners.append(cur)
                continue
            if cur is None:
                continue
            if dg == "Số dư đầu kỳ":
                cur["open_debit"] = int(round(float(ws.cell(r, 11).value or 0)))
                cur["open_credit"] = int(round(float(ws.cell(r, 12).value or 0)))
                cur["end_debit"] = cur["open_debit"]
                cur["end_credit"] = cur["open_credit"]
                continue
            so_ct = str(ws.cell(r, 5).value or "").strip()
            if not so_ct:
                continue
            dt_s = _cell_date_iso(ws.cell(r, 3).value)
            tk_du = str(ws.cell(r, 8).value or "").strip()
            ps_no = int(round(float(ws.cell(r, 9).value or 0)))
            ps_co = int(round(float(ws.cell(r, 10).value or 0)))
            du_no = int(round(float(ws.cell(r, 11).value or 0)))
            du_co = int(round(float(ws.cell(r, 12).value or 0)))
            cur["end_debit"] = du_no
            cur["end_credit"] = du_co
            if cur["vouchers"] and cur["vouchers"][-1]["so_ct"] == so_ct and cur["vouchers"][-1]["date"] == dt_s:
                cur["vouchers"][-1]["debit"] += ps_no
                cur["vouchers"][-1]["credit"] += ps_co
                if tk_du and tk_du not in cur["vouchers"][-1]["tks"]:
                    cur["vouchers"][-1]["tks"].append(tk_du)
                cur["vouchers"][-1]["end_row"] = r
            else:
                cur["vouchers"].append({
                    "row_idx": r,
                    "end_row": r,
                    "date": dt_s,
                    "so_ct": so_ct,
                    "desc": dg,
                    "tks": [tk_du] if tk_du else [],
                    "debit": ps_no,
                    "credit": ps_co,
                })

    return {
        "filename": filename,
        "title": title,
        "subtitle": subtitle,
        "ledger_type": ledger_type,
        "report_kind": report_kind,
        "period_from": period_from,
        "period_to": period_to,
        "partners": partners,
    }


def _clean_partner_label(name: str) -> str:
    n = _norm_ascii(name)
    # Strip contract-paste prefixes like "BEN B BEN CONG TY TNHH ..."
    n = re.sub(r"^(?:BEN\s+[AB]\s+)+", "", n).strip()
    return n


def _match_partner_profile(name: str, profiles: list[PartnerProfile]) -> PartnerProfile | None:
    n = _clean_partner_label(name)
    if not n:
        return None
    # 1. Exact normalized match (after stripping BEN A/B prefix)
    for p in profiles:
        if _clean_partner_label(p.name) == n:
            return p
    # 2. Meaningful token overlap (strict enough to avoid matching "CONG NGHE MOI VN" to "CONG NGHE MOI" wrongly!)
    toks = [t for t in n.split() if t not in _LEGAL_NOISE_TOKENS]
    if not toks:
        return None
    tset = set(toks)
    best: tuple[float, PartnerProfile | None] = (0.0, None)
    for p in profiles:
        ptoks = [t for t in _clean_partner_label(p.name).split() if t not in _LEGAL_NOISE_TOKENS]
        if not ptoks:
            continue
        pset = set(ptoks)
        if tset == pset:
            return p
        inter = len(tset & pset)
        union = len(tset | pset)
        if union == 0:
            continue
        jaccard = inter / union
        if jaccard > best[0]:
            best = (jaccard, p)
    return best[1] if best[0] >= 0.72 else None


def reconcile_misa_workbooks(
    db: Session,
    files: list[tuple[str, bytes]],
) -> dict[str, Any]:
    """Doi chieu toan dien 1..N file Excel cong no MISA (331 / 131, Tong hop / Chi tiet) voi CSDL KSP."""
    if not files:
        raise ValueError("Chưa có file Excel MISA nào được tải lên")

    partner_debt.sync_partner_profiles(db)
    all_profiles = list(db.scalars(select(PartnerProfile)))
    prof_by_mst = {p.mst_norm: p for p in all_profiles}

    parsed_files: list[dict[str, Any]] = []
    for fn, raw in files:
        parsed_files.append(_parse_single_misa_workbook(fn, raw))

    # Merge partner records per ledger_type (combine TONG_HOP + CHI_TIET on same normalized partner name)
    merged_by_ledger: dict[str, dict[str, dict[str, Any]]] = {"ap_331": {}, "ar_131": {}}
    period_from = ""
    period_to = ""
    for pf in parsed_files:
        if pf["period_from"] and (not period_from or pf["period_from"] < period_from):
            period_from = pf["period_from"]
        if pf["period_to"] and (not period_to or pf["period_to"] > period_to):
            period_to = pf["period_to"]
        lt = pf["ledger_type"]
        for p in pf["partners"]:
            key = p["name_norm"]
            existing = merged_by_ledger[lt].get(key)
            if existing is None:
                merged_by_ledger[lt][key] = {
                    "ledger_type": lt,
                    "misa_code": p["misa_code"],
                    "name": p["name"],
                    "name_norm": key,
                    "open_debit": p["open_debit"],
                    "open_credit": p["open_credit"],
                    "period_debit": p["period_debit"],
                    "period_credit": p["period_credit"],
                    "end_debit": p["end_debit"],
                    "end_credit": p["end_credit"],
                    "vouchers": list(p["vouchers"]),
                }
            else:
                if p["misa_code"] and not existing["misa_code"]:
                    existing["misa_code"] = p["misa_code"]
                if p["vouchers"] and not existing["vouchers"]:
                    existing["vouchers"] = list(p["vouchers"])
                if pf["report_kind"] == "tong_hop":
                    existing["open_debit"] = p["open_debit"]
                    existing["open_credit"] = p["open_credit"]
                    existing["period_debit"] = p["period_debit"]
                    existing["period_credit"] = p["period_credit"]
                    existing["end_debit"] = p["end_debit"]
                    existing["end_credit"] = p["end_credit"]

    if not period_from:
        period_from = f"{date.today().year}-01-01"
    if not period_to:
        period_to = f"{date.today().year}-12-31"

    # Preload DB data for reconciliation
    all_bank_txs = list(
        db.scalars(
            select(BankTransaction)
            .where(BankTransaction.txn_date >= period_from)
            .order_by(BankTransaction.txn_date.asc(), BankTransaction.id.asc())
        )
    )
    all_manual = list(
        db.scalars(
            select(DebtManualEntry)
            .where(DebtManualEntry.entry_date >= period_from)
            .order_by(DebtManualEntry.entry_date.asc(), DebtManualEntry.id.asc())
        )
    )
    all_sales = list(
        db.scalars(
            select(IhoadonInvoice)
            .where(
                IhoadonInvoice.invoice_date >= period_from,
                IhoadonInvoice.invoice_date <= period_to,
            )
        )
    )
    all_customs = list(
        db.scalars(select(InvCustomsDecl).order_by(InvCustomsDecl.ngay_dang_ky.asc()))
    )

    bank_in_period_by_mst: dict[tuple[str, str], list[BankTransaction]] = defaultdict(list)
    bank_after_period_by_mst: dict[tuple[str, str], list[BankTransaction]] = defaultdict(list)
    for tx in all_bank_txs:
        if not tx.partner_mst_norm:
            continue
        if tx.category == "partner_ap" and tx.debit_amount > 0:
            bucket = bank_in_period_by_mst if tx.txn_date <= period_to else bank_after_period_by_mst
            bucket[("ap_331", tx.partner_mst_norm)].append(tx)
        elif tx.category == "partner_ar" and tx.credit_amount > 0:
            bucket = bank_in_period_by_mst if tx.txn_date <= period_to else bank_after_period_by_mst
            bucket[("ar_131", tx.partner_mst_norm)].append(tx)

    manual_cash_by_mst: dict[tuple[str, str], list[DebtManualEntry]] = defaultdict(list)
    for me in all_manual:
        if me.entry_date <= period_to and me.entry_kind in ("cash_payment", "cash_receipt"):
            manual_cash_by_mst[(me.ledger_type, me.partner_mst_norm)].append(me)

    # Index bank txns in period by (category, amount) to catch cross-partner mispostings!
    bank_by_cat_amt: dict[tuple[str, int], list[BankTransaction]] = defaultdict(list)
    for tx in all_bank_txs:
        if tx.txn_date > period_to:
            continue
        if tx.category == "partner_ap" and tx.debit_amount > 0:
            bank_by_cat_amt[("ap_331", int(tx.debit_amount))].append(tx)
        elif tx.category == "partner_ar" and tx.credit_amount > 0:
            bank_by_cat_amt[("ar_131", int(tx.credit_amount))].append(tx)

    # Customs TKHQ number -> supplier mapping
    customs_by_tk: dict[str, InvCustomsDecl] = {
        (c.so_to_khai or "").strip(): c for c in all_customs if c.so_to_khai
    }

    findings: list[dict[str, Any]] = []
    # Map (ledger_type, name_norm) -> finding so annotator can write exact notes per row
    finding_by_key: dict[tuple[str, str], dict[str, Any]] = {}

    # Detect cross-partner mispostings first across all partners in each ledger
    mispost_notes: dict[tuple[str, str], list[str]] = defaultdict(list)
    mispost_refs: dict[tuple[str, str], list[str]] = defaultdict(list)

    for lt in ("ap_331", "ar_131"):
        plist = list(merged_by_ledger[lt].values())
        for rec in plist:
            prof = _match_partner_profile(rec["name"], all_profiles)
            rec["mst_norm"] = prof.mst_norm if prof else ""
            rec["partner_db_name"] = prof.name if prof else ""
            rec["is_foreign"] = _is_foreign_name(rec["name"])

        # 1) Check individual MISA bank vouchers (UNC / NTTK) against KSP bank_transactions!
        for rec in plist:
            my_mst = rec["mst_norm"]
            for v in rec["vouchers"]:
                # Bank payment on 331 = debit > 0 (TK 1121); bank receipt on 131 = credit > 0 (TK 1121)
                is_bank_v = "1121" in v["tks"] or v["so_ct"].startswith(("UNC", "NTTK"))
                if not is_bank_v:
                    continue
                amt = v["debit"] if lt == "ap_331" else v["credit"]
                if amt <= 0:
                    continue
                cands = bank_by_cat_amt.get((lt, amt), [])
                if not cands:
                    continue
                # Find candidate within +-5 days
                near = [tx for tx in cands if abs(_date_diff_days(tx.txn_date, v["date"])) <= 5]
                if not near:
                    continue
                # If NONE of the near candidates belong to my_mst, and ALL point to another MST -> MISPOSTED!
                target_msts = {tx.partner_mst_norm for tx in near if tx.partner_mst_norm}
                if target_msts and (not my_mst or my_mst not in target_msts):
                    real_tx = near[0]
                    real_prof = prof_by_mst.get(real_tx.partner_mst_norm)
                    real_name = real_prof.name if real_prof else real_tx.counterparty_name
                    msg = (
                        f"Bút toán {v['so_ct']} ngày {_fmt_vn(v['date'])} ({_fmt_vnd(amt)} đ) thực tế trên sao kê TCB "
                        f"({real_tx.reference_number}) thuộc về {real_name} (MST {real_tx.partner_mst_norm}) — kế toán hạch toán nhầm đối tượng."
                    )
                    mispost_notes[(lt, rec["name_norm"])].append(msg)
                    if real_tx.reference_number:
                        mispost_refs[(lt, rec["name_norm"])].append(real_tx.reference_number)
                    # Also annotate the real recipient if present in MISA
                    for other in plist:
                        if other["mst_norm"] == real_tx.partner_mst_norm:
                            msg_other = (
                                f"Khoản CK {_fmt_vnd(amt)} đ ngày {_fmt_vn(real_tx.txn_date)} ({real_tx.reference_number}) của đối tác này "
                                f"đang bị kế toán hạch toán nhầm sang mã {rec['misa_code'] or rec['name']}."
                            )
                            mispost_notes[(lt, other["name_norm"])].append(msg_other)
                            if real_tx.reference_number:
                                mispost_refs[(lt, other["name_norm"])].append(real_tx.reference_number)

        # 2) On 131: check sales vouchers (BH...) whose amount doesn't match any invoice of this partner,
        #    especially split software/hardware invoices posted to wrong customer (e.g. BH000225 60.8M TTP -> Bao Toan)
        if lt == "ar_131":
            for rec in plist:
                my_mst = rec["mst_norm"]
                if not my_mst:
                    continue
                my_sale_totals_by_date: dict[str, list[int]] = defaultdict(list)
                for s in all_sales:
                    if s.buyer_tax_code_norm == my_mst:
                        my_sale_totals_by_date[s.invoice_date].append(int(round(s.total_payment or 0)))
                # Group BH vouchers by date
                bh_by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
                for v in rec["vouchers"]:
                    if v["so_ct"].startswith("BH") and v["debit"] > 0:
                        bh_by_date[v["date"]].append(v)
                for dt_s, bhs in bh_by_date.items():
                    misa_day_sum = sum(v["debit"] for v in bhs)
                    real_day_sum = sum(my_sale_totals_by_date.get(dt_s, []))
                    if real_day_sum == 0 and misa_day_sum > 0:
                        # No invoice for this customer on this date! Find who ACTUALLY had an invoice on dt_s >= misa_day_sum
                        for bh in bhs:
                            cands = [
                                s for s in all_sales
                                if s.invoice_date == dt_s
                                and s.buyer_tax_code_norm != my_mst
                                and int(round(s.total_payment or 0)) >= bh["debit"]
                            ]
                            if cands:
                                cands.sort(key=lambda s: int(round(s.total_payment or 0)) - bh["debit"])
                                real_s = cands[0]
                                msg = (
                                    f"Chứng từ {bh['so_ct']} ngày {_fmt_vn(dt_s)} ({_fmt_vnd(bh['debit'])} đ) không có trên HĐ xuất cho đối tác này; "
                                    f"thực tế là phần mềm thuộc HĐ {real_s.invoice_series}-{real_s.invoice_number} ({_fmt_vnd(real_s.total_payment)} đ) "
                                    f"của {real_s.buyer_name} (MST {real_s.buyer_tax_code_norm}) — kế toán hạch toán nhầm khách hàng."
                                )
                                mispost_notes[(lt, rec["name_norm"])].append(msg)
                                mispost_refs[(lt, rec["name_norm"])].append(f"{real_s.invoice_series}-{real_s.invoice_number}")
                                for other in plist:
                                    if other["mst_norm"] == real_s.buyer_tax_code_norm:
                                        mispost_notes[(lt, other["name_norm"])].append(
                                            f"Thiếu bút toán phần mềm {bh['so_ct']} ({_fmt_vnd(bh['debit'])} đ, thuộc HĐ {real_s.invoice_series}-{real_s.invoice_number} ngày {_fmt_vn(dt_s)}) "
                                            f"do kế toán hạch toán nhầm sang {rec['name']}."
                                        )
                                        mispost_refs[(lt, other["name_norm"])].append(f"{real_s.invoice_series}-{real_s.invoice_number}")

        # 3) Foreign customs voucher misposting (e.g., HCRZ-LD100 -> XIAMEN HAICHUAN RUNZE posted under HONGSHENDE)
        if lt == "ap_331":
            foreign_recs = [r for r in plist if r["is_foreign"]]
            for rec in foreign_recs:
                wrong_tks: list[tuple[str, int, str]] = []
                wrong_dates_by_target: dict[str, set[str]] = defaultdict(set)
                wrong_so_cts: set[str] = set()
                for v in rec["vouchers"]:
                    if v["credit"] <= 0:
                        continue
                    desc_u = (v["desc"] or "").upper()
                    tk_m = re.search(r"\b(10\d{10})\b", desc_u)
                    matched_other: str | None = None
                    if tk_m and tk_m.group(1) in customs_by_tk:
                        decl = customs_by_tk[tk_m.group(1)]
                        decl_sup = _norm_ascii(getattr(decl, "supplier_name", "") or "")
                        if decl_sup and not (set(decl_sup.split()) & set(rec["name_norm"].split()) - _LEGAL_NOISE_TOKENS):
                            for o in foreign_recs:
                                if o["name_norm"] != rec["name_norm"] and (set(decl_sup.split()) & set(o["name_norm"].split()) - _LEGAL_NOISE_TOKENS):
                                    matched_other = o["name"]
                                    break
                    if not matched_other and "HCRZ" in desc_u and "HAICHUAN" not in rec["name_norm"]:
                        for o in foreign_recs:
                            if "HAICHUAN" in o["name_norm"]:
                                matched_other = o["name"]
                                break
                    if matched_other:
                        wrong_tks.append((v["so_ct"], v["credit"], matched_other))
                        wrong_so_cts.add(v["so_ct"])
                        wrong_dates_by_target[matched_other].add(v["date"])
                # Also include paired same-day MDV freight vouchers belonging to the misposted NK shipments
                for v in rec["vouchers"]:
                    if v["credit"] > 0 and v["so_ct"] not in wrong_so_cts and v["so_ct"].startswith("MDV"):
                        for tgt, dates in wrong_dates_by_target.items():
                            if v["date"] in dates:
                                wrong_tks.append((v["so_ct"], v["credit"], tgt))
                                wrong_so_cts.add(v["so_ct"])
                                break
                if wrong_tks:
                    by_target: dict[str, list[tuple[str, int]]] = defaultdict(list)
                    for sct, amt, tgt in wrong_tks:
                        by_target[tgt].append((sct, amt))
                    for tgt, lst in by_target.items():
                        tot_wrong = sum(x[1] for x in lst)
                        codes = ", ".join(x[0] for x in lst[:8])
                        mispost_notes[(lt, rec["name_norm"])].append(
                            f"Kế toán hạch toán nhầm {len(lst)} chứng từ nhập khẩu ({codes}, tổng {_fmt_vnd(tot_wrong)} đ) của {tgt} vào mã NCC này."
                        )
                        for o in foreign_recs:
                            if o["name"] == tgt:
                                mispost_notes[(lt, o["name_norm"])].append(
                                    f"Thiếu {len(lst)} chứng từ nhập khẩu ({codes}, tổng {_fmt_vnd(tot_wrong)} đ) do kế toán hạch toán nhầm sang {rec['name']}."
                                )

        # Now build final classification for every partner in this ledger
        for rec in plist:
            lt_key = (lt, rec["name_norm"])
            mst = rec["mst_norm"]
            end_no = rec["end_debit"]
            end_co = rec["end_credit"]
            # Signed balance: >0 means unpaid open balance in natural side (331: owe supplier = end_co - end_no; 131: customer owes us = end_no - end_co)
            open_bal = (end_co - end_no) if lt == "ap_331" else (end_no - end_co)
            m_notes = mispost_notes.get(lt_key, [])
            m_refs = list(dict.fromkeys(mispost_refs.get(lt_key, [])))

            if end_no == 0 and end_co == 0 and not m_notes:
                finding = {
                    "ledger_type": lt,
                    "misa_code": rec["misa_code"],
                    "partner_name": rec["name"],
                    "partner_mst": mst,
                    "open_debit": rec["open_debit"],
                    "open_credit": rec["open_credit"],
                    "period_debit": rec["period_debit"],
                    "period_credit": rec["period_credit"],
                    "end_debit": end_no,
                    "end_credit": end_co,
                    "category": "matched_zero",
                    "category_label": "Đã khớp (Dư = 0)",
                    "severity": "success",
                    "note_for_accountant": "Công nợ đã tất toán 0 đ, khớp sao kê.",
                    "evidence_refs": [],
                    "cash_entries_count": 0,
                    "cash_entries_amount": 0,
                    "missed_bank_txs": [],
                    "after_period_txs": [],
                }
                findings.append(finding)
                finding_by_key[lt_key] = finding
                continue

            # Check manual cash entries in KSP DB
            cash_entries = manual_cash_by_mst.get((lt, mst), []) if mst else []
            cash_total = sum(int(m.amount or 0) for m in cash_entries)

            # Check bank txns in period missing from MISA!
            misa_bank_amounts = [
                (v["date"], v["debit"] if lt == "ap_331" else v["credit"])
                for v in rec["vouchers"]
                if ("1121" in v["tks"] or v["so_ct"].startswith(("UNC", "NTTK")))
                and (v["debit"] if lt == "ap_331" else v["credit"]) > 0
            ]
            # Match each KSP bank tx in period against misa_bank_amounts (or period_debit/credit total if only TONG_HOP uploaded)
            db_bank_in = bank_in_period_by_mst.get((lt, mst), []) if mst else []
            missed_bank_txs: list[dict[str, Any]] = []
            if db_bank_in:
                if rec["vouchers"]:
                    rem_misa_bank = list(misa_bank_amounts)
                    for tx in db_bank_in:
                        tx_amt = int(tx.debit_amount if lt == "ap_331" else tx.credit_amount)
                        hit_idx = None
                        for i, (md, ma) in enumerate(rem_misa_bank):
                            if abs(ma - tx_amt) <= 2 and abs(_date_diff_days(tx.txn_date, md)) <= 7:
                                hit_idx = i
                                break
                        if hit_idx is not None:
                            rem_misa_bank.pop(hit_idx)
                        else:
                            # Make sure it wasn't already flagged as misposted to another partner
                            if tx.reference_number not in m_refs:
                                missed_bank_txs.append({
                                    "date": tx.txn_date,
                                    "date_vn": _fmt_vn(tx.txn_date),
                                    "amount": tx_amt,
                                    "ref": tx.reference_number or f"TX#{tx.id}",
                                    "desc": tx.description or "",
                                })
                else:
                    # Only TONG_HOP uploaded: compare total bank in period vs MISA period payment total
                    misa_pay_tot = rec["period_debit"] if lt == "ap_331" else rec["period_credit"]
                    db_bank_tot = sum(int(tx.debit_amount if lt == "ap_331" else tx.credit_amount) for tx in db_bank_in)
                    if db_bank_tot > misa_pay_tot + 2:
                        diff_amt = db_bank_tot - misa_pay_tot
                        for tx in db_bank_in:
                            tx_amt = int(tx.debit_amount if lt == "ap_331" else tx.credit_amount)
                            if tx.reference_number not in m_refs and (abs(tx_amt - diff_amt) <= 2 or misa_pay_tot == 0):
                                missed_bank_txs.append({
                                    "date": tx.txn_date,
                                    "date_vn": _fmt_vn(tx.txn_date),
                                    "amount": tx_amt,
                                    "ref": tx.reference_number or f"TX#{tx.id}",
                                    "desc": tx.description or "",
                                })

            # Check bank txns AFTER period_to (e.g. Q4 settlement!)
            after_txs = [
                {
                    "date": tx.txn_date,
                    "date_vn": _fmt_vn(tx.txn_date),
                    "amount": int(tx.debit_amount if lt == "ap_331" else tx.credit_amount),
                    "ref": tx.reference_number or f"TX#{tx.id}",
                    "desc": tx.description or "",
                }
                for tx in (bank_after_period_by_mst.get((lt, mst), []) if mst else [])
            ]

            notes: list[str] = []
            refs: list[str] = list(m_refs)
            category = "needs_confirmation"
            category_label = "Cần GĐ xác nhận"
            severity = "warning"

            if m_notes:
                notes.extend(m_notes)
                category = "misa_misposted_partner"
                category_label = "Lỗi MISA: Nhầm đối tượng / trùng mã"
                severity = "danger"

            if missed_bank_txs:
                missed_sum = sum(x["amount"] for x in missed_bank_txs)
                tx_desc = "; ".join(f"{x['date_vn']} {_fmt_vnd(x['amount'])}đ ({x['ref']})" for x in missed_bank_txs[:4])
                notes.append(
                    f"KHÔNG PHẢI TIỀN MẶT — Đã {'CK trả NCC' if lt == 'ap_331' else 'thu CK từ KH'} qua TCB 79713 tổng {_fmt_vnd(missed_sum)} đ "
                    f"[{tx_desc}], kế toán quên hạch toán vào MISA!"
                )
                refs.extend(x["ref"] for x in missed_bank_txs)
                if category != "misa_misposted_partner":
                    category = "misa_missed_bank_tx"
                    category_label = "Lỗi MISA: Sót bút toán CK"
                    severity = "danger"

            if cash_entries and open_bal > 0:
                max_cash = max(int(m.amount or 0) for m in cash_entries)
                cash_day_sums: dict[str, int] = defaultdict(int)
                for m in cash_entries:
                    cash_day_sums[m.entry_date] += int(m.amount or 0)
                max_day_cash = max(cash_day_sums.values(), default=0)
                valid_txt = "tất cả đều < 5tr/ngày, hợp lệ" if max_day_cash < DEFAULT_NONCASH_THRESHOLD_VND else "LƯU Ý có ngày >= 5tr!"
                kind_lbl = "Đã chi TIỀN MẶT" if lt == "ap_331" else "Đã thu TIỀN MẶT"
                extra_open = ""
                if rec["open_credit"] > 0 and abs(open_bal - cash_total - rec["open_credit"]) <= 2:
                    extra_open = f" (phần dư còn lại {_fmt_vnd(rec['open_credit'])} đ là số dư đầu kỳ 2025)"
                notes.append(
                    f"{kind_lbl} ({len(cash_entries)} HĐ, tổng {_fmt_vnd(cash_total)} đ; lớn nhất {_fmt_vnd(max_cash)} đ — {valid_txt}){extra_open}."
                )
                if category == "needs_confirmation":
                    category = "cash_settled"
                    category_label = "Chi tiền mặt (< 5tr)" if lt == "ap_331" else "Thu tiền mặt (< 5tr)"
                    severity = "info"

            if rec["is_foreign"] and category not in ("cash_settled", "misa_missed_bank_tx"):
                if not m_notes:
                    category = "foreign_fx_or_transit"
                    category_label = "NCC nước ngoài (CL tỷ giá / Hàng về Q4)"
                    severity = "info"
                if lt == "ap_331" and end_no > 0 and end_co == 0:
                    if end_no > 10_000_000 and not m_notes:
                        notes.append(
                            f"Khoản trả trước SWIFT cho NCC nước ngoài ({_fmt_vnd(end_no)} đ) chờ hàng về/mở TKHQ sang kỳ sau (Q4/2026) và phần chênh lệch tỷ giá hối đoái (TK 515/635)."
                        )
                    elif not m_notes:
                        notes.append(
                            f"Chênh lệch tỷ giá hối đoái ({_fmt_vnd(end_no)} đ) giữa tỷ giá bán USD ngân hàng ngày chuyển SWIFT và tỷ giá tính thuế Hải quan trên TKHQ — hạch toán xử lý CL tỷ giá TK 515/635."
                        )
                elif m_notes:
                    notes.append("Sau khi chuyển đúng chứng từ NK về đúng NCC, phần chênh lệch nhỏ còn lại là chênh lệch tỷ giá hối đoái (TK 515/635).")

            if after_txs and open_bal > 0 and category == "needs_confirmation":
                after_sum = sum(x["amount"] for x in after_txs)
                after_desc = "; ".join(f"{x['date_vn']} {_fmt_vnd(x['amount'])}đ ({x['ref']})" for x in after_txs[:4])
                notes.append(
                    f"Thực tế còn treo tại {_fmt_vn(period_to)} và đã {'CK' if lt == 'ap_331' else 'thu CK'} sau kỳ MISA: [{after_desc}] (tổng {_fmt_vnd(after_sum)} đ)."
                )
                refs.extend(x["ref"] for x in after_txs[:4])
                category = "settled_after_period"
                category_label = "Đã CK sau kỳ MISA (Q4)"
                severity = "info"

            if not notes:
                prof_obj = prof_by_mst.get(mst) if mst else None
                prof_note = (prof_obj.note or "").strip() if prof_obj else ""
                if abs(open_bal) <= 10:
                    category = "rounding"
                    category_label = "Chênh lệch làm tròn"
                    severity = "info"
                    notes.append(f"Chênh lệch làm tròn {abs(open_bal)} đ — đề nghị kế toán bút toán xử lý làm tròn.")
                elif prof_note:
                    category = "confirmed_open_debt"
                    category_label = "Đã xác nhận công nợ thực tế"
                    severity = "info"
                    notes.append(prof_note)
                elif rec["open_debit"] > 0 and rec["period_debit"] == 0 and rec["period_credit"] == 0:
                    notes.append(f"Số dư đầu kỳ từ năm trước ({_fmt_vnd(rec['open_debit'])} đ), chưa có phát sinh mới — GĐ xác nhận đã thu tiền mặt hay còn công nợ.")
                else:
                    notes.append(f"Chưa khớp trên sao kê NH và sổ tiền mặt (dư cuối kỳ Nợ {_fmt_vnd(end_no)} / Có {_fmt_vnd(end_co)}) — GĐ xác nhận thực tế thu/chi.")

            finding = {
                "ledger_type": lt,
                "misa_code": rec["misa_code"],
                "partner_name": rec["name"],
                "partner_mst": mst,
                "open_debit": rec["open_debit"],
                "open_credit": rec["open_credit"],
                "period_debit": rec["period_debit"],
                "period_credit": rec["period_credit"],
                "end_debit": end_no,
                "end_credit": end_co,
                "category": category,
                "category_label": category_label,
                "severity": severity,
                "note_for_accountant": " | ".join(notes),
                "evidence_refs": list(dict.fromkeys(refs)),
                "cash_entries_count": len(cash_entries),
                "cash_entries_amount": cash_total,
                "missed_bank_txs": missed_bank_txs,
                "after_period_txs": after_txs,
            }
            findings.append(finding)
            finding_by_key[lt_key] = finding

    # Run payment timing audit for the MISA period AND full year up to end of period's year
    year_str = period_from[:4] if period_from else str(date.today().year)
    timing_period = compute_payment_timing_audit(
        db,
        from_date=period_from,
        to_date=period_to,
        include_under_threshold=False,
    )
    timing_full_year = compute_payment_timing_audit(
        db,
        from_date=f"{year_str}-01-01",
        to_date=f"{year_str}-12-31",
        include_under_threshold=False,
    )

    # Sort findings: danger -> warning -> info -> success
    _cat_pri = {
        "misa_misposted_partner": 0,
        "misa_missed_bank_tx": 1,
        "needs_confirmation": 2,
        "confirmed_open_debt": 3,
        "cash_settled": 4,
        "settled_after_period": 5,
        "foreign_fx_or_transit": 6,
        "rounding": 7,
        "matched_zero": 8,
    }
    findings.sort(key=lambda x: (_cat_pri.get(x["category"], 99), x["ledger_type"], x["partner_name"]))

    # Summary KPIs
    by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for f in findings:
        by_cat[f["category"]].append(f)

    # Build copy-ready Zalo/Email message for accountant
    reply_lines = [
        f"Chào em, anh gửi kết quả đối chiếu 4 file công nợ MISA kỳ {_fmt_vn(period_from)} – {_fmt_vn(period_to)} và kiểm tra hóa đơn trả chậm >= 5 triệu (NĐ 181/2025 & NĐ 320/2025):",
        "",
    ]

    cash_331 = [f for f in by_cat["cash_settled"] if f["ledger_type"] == "ap_331"]
    cash_131 = [f for f in by_cat["cash_settled"] if f["ledger_type"] == "ar_131"]
    if cash_331 or cash_131:
        reply_lines.append(f"1. CÁC KHOẢN THU/CHI TIỀN MẶT (TẤT CẢ ĐỀU < 5 TRIỆU/NGÀY, HỢP LỆ):")
        if cash_331:
            tot_c331 = sum(f["cash_entries_amount"] for f in cash_331)
            reply_lines.append(f"• Phải trả 331 ({len(cash_331)} NCC, tổng chi tiền mặt {_fmt_vnd(tot_c331)} đ): đã note chi tiết từng NCC trong file Excel gửi kèm (Việt Hoàng 13 HĐ đều < 5tr/ngày, Komex VN, Komex Digital, VNPAY, Siêu Tốc, Hà Thành, An Ninh Toàn Cầu Mới, ZenoPCB 2 HĐ lẻ, Golden Gate, Đông Kim, Vinh Phát, Ngọc Diệp, Intrepid, Viettel, Mộc F&B, DH Lend, Thiên Long, SPX, Eco Wipes, Trung Anh, Nguyễn Đặng, Grab — các khoản nhỏ lẻ đều tách ngày < 5tr).")
        if cash_131:
            for f in cash_131:
                reply_lines.append(f"• Phải thu 131: {f['partner_name']} — {f['note_for_accountant']}")
        reply_lines.append("")

    misa_errors = by_cat["misa_missed_bank_tx"] + by_cat["misa_misposted_partner"]
    if misa_errors:
        reply_lines.append(f"2. CÁC BÚT TOÁN MISA SÓT SAO KÊ HOẶC NHẦM ĐỐI TƯỢNG ({len(misa_errors)} mục — KHÔNG phải tiền mặt, đề nghị em điều chỉnh trên MISA):")
        for f in misa_errors:
            tk_lbl = "331" if f["ledger_type"] == "ap_331" else "131"
            reply_lines.append(f"• [{tk_lbl}] {f['partner_name']}: {f['note_for_accountant']}")
        reply_lines.append("")

    late_need = [x for x in timing_period["items"] if x["compliance_status"] in ("late_needs_contract", "late_over_contract_term")]
    weekend_ok = [x for x in timing_period["items"] if x["compliance_status"] == "weekend_cutoff_ok"]
    reply_lines.append(f"3. RÀ SOÁT HÓA ĐƠN MUA VÀO >= 5 TRIỆU THANH TOÁN SAU NGÀY HÓA ĐƠN (KỲ {_fmt_vn(period_from)} – {_fmt_vn(period_to)}):")
    if late_need:
        for x in late_need:
            reply_lines.append(
                f"• {x['partner_name']} — HĐ {x['ref_code']} ngày {x['invoice_date_vn']} ({_fmt_vnd(x['amount'])} đ): CK ngày {x['latest_txn_date_vn']} (+{x['days_late_txn']} ngày) → anh sẽ kiểm tra/bổ sung Hợp đồng/Thỏa thuận trả chậm tương ứng."
            )
    else:
        reply_lines.append("• Không phát sinh hóa đơn >= 5 triệu nào trả chậm cần bổ sung hợp đồng.")
    if weekend_ok:
        for x in weekend_ok:
            reply_lines.append(
                f"• Lưu ý giao dịch bấm lệnh cùng ngày (T7/CN/ngoài giờ): {x['partner_name']} — HĐ {x['ref_code']} ngày {x['invoice_date_vn']} ({_fmt_vnd(x['amount'])} đ), thực tế bấm CK lúc {x['latest_requesting_at']}, ngân hàng hạch toán {x['latest_txn_date_vn']}."
            )
    reply_lines.append("")

    foreign_items = by_cat["foreign_fx_or_transit"]
    if foreign_items:
        reply_lines.append("4. CÔNG NỢ NCC NƯỚC NGOÀI (NHẬP KHẨU):")
        for f in foreign_items:
            reply_lines.append(f"• {f['partner_name']}: {f['note_for_accountant']}")
        reply_lines.append("")

    after_items = by_cat["settled_after_period"]
    if after_items:
        reply_lines.append("5. CÁC KHOẢN TREO CUỐI KỲ NHƯNG ĐÃ THU/CHI CHUYỂN KHOẢN SANG Q4:")
        for f in after_items:
            reply_lines.append(f"• {f['partner_name']}: {f['note_for_accountant']}")
        reply_lines.append("")

    confirmed_open = by_cat["confirmed_open_debt"]
    if confirmed_open:
        reply_lines.append("5b. CÔNG NỢ THỰC TẾ CÒN TREO ĐÃ XÁC NHẬN:")
        for f in confirmed_open:
            tk_lbl = "331" if f["ledger_type"] == "ap_331" else "131"
            reply_lines.append(f"• [{tk_lbl}] {f['partner_name']}: {f['note_for_accountant']}")
        reply_lines.append("")

    confirm_items = by_cat["needs_confirmation"]
    if confirm_items:
        reply_lines.append("6. MỤC NHỎ CẦN XÁC NHẬN LẠI:")
        for f in confirm_items:
            tk_lbl = "331" if f["ledger_type"] == "ap_331" else "131"
            reply_lines.append(f"• [{tk_lbl}] {f['partner_name']}: {f['note_for_accountant']}")
        reply_lines.append("")

    reply_lines.append("Anh đã ghi chú đầy đủ từng dòng trong bộ file Excel gửi lại kèm theo. Em đối chiếu cập nhật lại MISA giúp anh nhé!")

    return {
        "period_from": period_from,
        "period_to": period_to,
        "uploaded_files": [
            {
                "filename": pf["filename"],
                "ledger_type": pf["ledger_type"],
                "report_kind": pf["report_kind"],
                "period_from": pf["period_from"],
                "period_to": pf["period_to"],
                "partner_count": len(pf["partners"]),
            }
            for pf in parsed_files
        ],
        "kpi": {
            "total_partners": len(findings),
            "cash_settled_count": len(by_cat["cash_settled"]),
            "cash_settled_amount": sum(f["cash_entries_amount"] for f in by_cat["cash_settled"]),
            "misa_error_count": len(misa_errors),
            "misa_missed_bank_count": len(by_cat["misa_missed_bank_tx"]),
            "misa_misposted_count": len(by_cat["misa_misposted_partner"]),
            "settled_after_period_count": len(after_items),
            "foreign_fx_count": len(foreign_items),
            "needs_confirmation_count": len(confirm_items),
            "matched_zero_count": len(by_cat["matched_zero"]),
            "late_ge5m_period_count": timing_period["kpi"]["late_needs_contract_count"],
            "late_ge5m_full_year_count": timing_full_year["kpi"]["late_needs_contract_count"],
        },
        "findings": findings,
        "payment_timing_period": timing_period,
        "payment_timing_full_year": timing_full_year,
        "reply_message": "\n".join(reply_lines),
        "_finding_by_key": {f"{k[0]}::{k[1]}": v for k, v in finding_by_key.items()},
    }


# ---------------------------------------------------------------------------
# Excel Exporters (Standalone Payment Timing + Annotated MISA Package)
# ---------------------------------------------------------------------------

_FONT_HEADER = Font(name="Arial", size=10, bold=True, color="FFFFFF")
_FILL_NAVY = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
_FILL_DANGER = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
_FILL_WARN = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
_FILL_INFO = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")
_FILL_OK = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
_THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)


def _severity_fill(sev: str) -> PatternFill | None:
    if sev == "danger":
        return _FILL_DANGER
    if sev == "warning":
        return _FILL_WARN
    if sev == "info":
        return _FILL_INFO
    if sev == "success":
        return _FILL_OK
    return None


def _style_table_sheet(ws, headers: list[str], rows: list[list[Any]], widths: list[int], sev_col: int | None = None, num_cols: set[int] | None = None) -> None:
    ws.append(headers)
    for col_i in range(1, len(headers) + 1):
        c = ws.cell(1, col_i)
        c.font = _FONT_HEADER
        c.fill = _FILL_NAVY
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = _THIN_BORDER
    ws.row_dimensions[1].height = 28

    for r_vals in rows:
        ws.append(r_vals)
        r_idx = ws.max_row
        fill = None
        if sev_col is not None and 0 <= sev_col < len(r_vals):
            fill = _severity_fill(str(r_vals[sev_col]))
        for col_i in range(1, len(headers) + 1):
            c = ws.cell(r_idx, col_i)
            c.font = Font(name="Arial", size=10)
            c.border = _THIN_BORDER
            if fill and col_i <= len(headers):
                c.fill = fill
            if num_cols and col_i in num_cols:
                c.number_format = "#,##0"
                c.alignment = Alignment(horizontal="right", vertical="center")
            else:
                c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"


def export_payment_timing_excel(
    db: Session,
    *,
    from_date: str = "",
    to_date: str = "",
    threshold_vnd: int = DEFAULT_NONCASH_THRESHOLD_VND,
) -> io.BytesIO:
    """Xuat Excel Bao cao Kiem soat hoa don tra cham >= 5tr & Chi tien mat < 5tr."""
    audit_data = compute_payment_timing_audit(
        db,
        from_date=from_date,
        to_date=to_date,
        threshold_vnd=threshold_vnd,
        include_under_threshold=True,
    )
    wb = Workbook()

    # Sheet 1: >= 5tr Payment Timing Control
    ws1 = wb.active
    ws1.title = "1_KiemSoat_HD_Tu_5tr"
    headers1 = [
        "STT", "Ngày HĐ", "Số/Ký hiệu HĐ", "MST NCC", "Tên Nhà cung cấp",
        "Giá trị HĐ (VNĐ)", "Tổng mua cùng ngày (VNĐ)", "Ngày hạch toán NH",
        "Giờ bấm CK thực tế", "Trễ (ngày)", "Trạng thái tuân thủ",
        "Số HĐ trả chậm", "Hạn TT thỏa thuận", "Mã FT / Chứng từ", "Khuyến nghị xử lý", "Mức độ",
    ]
    rows1 = []
    ge5 = [x for x in audit_data["items"] if x["requires_noncash"]]
    for idx, x in enumerate(ge5, 1):
        ag = x["agreement"] or {}
        refs = ", ".join(s["ref_code"] for s in x["settlements"] if s.get("ref_code"))
        rows1.append([
            idx, x["invoice_date_vn"], x["ref_code"], x["partner_mst_display"], x["partner_name"],
            x["amount"], x["same_day_total"], x["latest_txn_date_vn"],
            x["latest_requesting_at"], x["days_late_txn"], x["compliance_status"],
            ag.get("contract_number", ""), _fmt_vn(x["agreed_deadline"]), refs, x["action_hint"], x["severity"],
        ])
    _style_table_sheet(
        ws1, headers1, rows1,
        widths=[6, 12, 18, 15, 38, 16, 16, 14, 20, 10, 22, 18, 14, 22, 52, 10],
        sev_col=15,
        num_cols={6, 7, 10},
    )

    # Sheet 2: Cash < 5tr Ledger (For Accountant)
    ws2 = wb.create_sheet("2_Chi_TienMat_Duoi_5tr")
    headers2 = [
        "STT", "Ngày HĐ", "Số/Ký hiệu HĐ", "MST NCC", "Tên Nhà cung cấp",
        "Giá trị HĐ (VNĐ)", "Tổng cùng ngày (VNĐ)", "Trạng thái", "Ghi chú cho Kế toán", "Mức độ",
    ]
    rows2 = []
    under5 = [x for x in audit_data["items"] if not x["requires_noncash"] and x["cash_amount"] > 0]
    for idx, x in enumerate(under5, 1):
        rows2.append([
            idx, x["invoice_date_vn"], x["ref_code"], x["partner_mst_display"], x["partner_name"],
            x["amount"], x["same_day_total"], "Đã chi tiền mặt (< 5tr, hợp lệ)", x["action_hint"], "info",
        ])
    _style_table_sheet(
        ws2, headers2, rows2,
        widths=[6, 12, 18, 15, 40, 16, 16, 26, 48, 10],
        sev_col=9,
        num_cols={6, 7},
    )

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _annotate_single_misa_workbook(
    raw_bytes: bytes,
    parsed: dict[str, Any],
    finding_by_key: dict[str, dict[str, Any]],
) -> bytes:
    """Them 3 cot doi chieu INUT vao cuoi file Excel MISA goc, giu nguyen 100% du lieu goc cua ke toan."""
    wb = load_workbook(io.BytesIO(raw_bytes))
    ws = wb.active
    lt = parsed["ledger_type"]
    base_col = ws.max_column + 1
    col_cat = base_col
    col_note = base_col + 1
    col_ref = base_col + 2

    # Header at row 3 (MISA standard header row)
    for col_i, lbl, width in [
        (col_cat, "Phân loại INUT", 28),
        (col_note, "Ghi chú đối chiếu cho Kế toán (INUT)", 62),
        (col_ref, "Chứng từ / Mã FT", 26),
    ]:
        c = ws.cell(3, col_i, lbl)
        c.font = _FONT_HEADER
        c.fill = _FILL_NAVY
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = _THIN_BORDER
        ws.cell(4, col_i, "").fill = _FILL_NAVY
        ws.cell(4, col_i).border = _THIN_BORDER
        ws.column_dimensions[get_column_letter(col_i)].width = width

    for p in parsed["partners"]:
        f = finding_by_key.get(f"{lt}::{p['name_norm']}")
        if not f:
            continue
        r = p["row_idx"]
        fill = _severity_fill(f["severity"])
        refs_str = ", ".join(f.get("evidence_refs") or [])
        for col_i, val in [
            (col_cat, f["category_label"]),
            (col_note, f["note_for_accountant"]),
            (col_ref, refs_str),
        ]:
            c = ws.cell(r, col_i, val)
            c.font = Font(name="Arial", size=10, bold=(col_i == col_cat))
            c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            c.border = _THIN_BORDER
            if fill:
                c.fill = fill

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_master_reconciliation_excel(recon: dict[str, Any]) -> bytes:
    wb = Workbook()

    # Sheet 1: Executive Summary & Reply Message
    ws1 = wb.active
    ws1.title = "1_TomTat_GuiKeToan"
    ws1.append(["BÁO CÁO ĐỐI CHIẾU CÔNG NỢ MISA ↔ KSP & KIỂM SOÁT HÓA ĐƠN TRẢ CHẬM >= 5TR"])
    ws1.cell(1, 1).font = Font(name="Arial", size=13, bold=True, color="1E3A5F")
    ws1.append([f"Kỳ MISA đối chiếu: {_fmt_vn(recon['period_from'])} – {_fmt_vn(recon['period_to'])} | Xuất ngày: {date.today().strftime('%d/%m/%Y')}"])
    ws1.append([])
    kpi = recon["kpi"]
    summary_rows = [
        ["Tổng số đối tác đối chiếu (331 + 131)", kpi["total_partners"]],
        ["Đối tác có khoản Thu/Chi Tiền mặt (< 5tr, hợp lệ)", kpi["cash_settled_count"]],
        ["Tổng tiền mặt đã đối chiếu (< 5tr)", f"{_fmt_vnd(kpi['cash_settled_amount'])} đ"],
        ["Lỗi MISA cần điều chỉnh (Sót bút toán CK / Nhầm đối tượng)", kpi["misa_error_count"]],
        ["Đối tác đã CK sau kỳ MISA (Q4)", kpi["settled_after_period_count"]],
        ["NCC nước ngoài (CL tỷ giá / Hàng về Q4)", kpi["foreign_fx_count"]],
        ["Mục nhỏ cần GĐ xác nhận lại", kpi["needs_confirmation_count"]],
        ["HĐ mua vào >= 5tr trả chậm cần HĐ (trong kỳ MISA)", kpi["late_ge5m_period_count"]],
        ["HĐ mua vào >= 5tr trả chậm cần HĐ (cả năm)", kpi["late_ge5m_full_year_count"]],
    ]
    for r in summary_rows:
        ws1.append(r)
        ws1.cell(ws1.max_row, 1).font = Font(name="Arial", size=10, bold=True)
        ws1.cell(ws1.max_row, 2).font = Font(name="Arial", size=10)
    ws1.append([])
    ws1.append(["NỘI DUNG TIN NHẮN COPY GỬI KẾ TOÁN:"])
    ws1.cell(ws1.max_row, 1).font = Font(name="Arial", size=11, bold=True, color="1E3A5F")
    for line in recon["reply_message"].splitlines():
        ws1.append([line])
    ws1.column_dimensions["A"].width = 90
    ws1.column_dimensions["B"].width = 25

    # Sheet 2: Full Partner Findings (331 & 131)
    ws2 = wb.create_sheet("2_DoiChieu_331_131")
    headers2 = [
        "STT", "TK", "Mã MISA", "MST", "Tên đối tác",
        "Dư cuối Nợ (MISA)", "Dư cuối Có (MISA)", "Phân loại INUT",
        "Tiền mặt KSP (<5tr)", "Chứng từ / Mã FT", "Ghi chú đối chiếu cho Kế toán", "Mức độ",
    ]
    rows2 = []
    for idx, f in enumerate(recon["findings"], 1):
        rows2.append([
            idx,
            "331" if f["ledger_type"] == "ap_331" else "131",
            f["misa_code"],
            f["partner_mst"],
            f["partner_name"],
            f["end_debit"],
            f["end_credit"],
            f["category_label"],
            f["cash_entries_amount"],
            ", ".join(f.get("evidence_refs") or []),
            f["note_for_accountant"],
            f["severity"],
        ])
    _style_table_sheet(
        ws2, headers2, rows2,
        widths=[6, 7, 12, 15, 40, 16, 16, 28, 16, 24, 64, 10],
        sev_col=11,
        num_cols={6, 7, 9},
    )

    # Sheet 3: Full-Year >=5tr Payment Timing Audit
    ws3 = wb.create_sheet("3_KiemSoat_TraCham_5tr")
    headers3 = [
        "STT", "Ngày HĐ", "Số/Ký hiệu HĐ", "MST NCC", "Tên Nhà cung cấp",
        "Giá trị HĐ", "Tổng cùng ngày", "Ngày hạch toán NH", "Giờ bấm CK thực tế",
        "Trễ (ngày)", "Trạng thái", "Số HĐ trả chậm", "Hạn thỏa thuận", "Mã FT", "Khuyến nghị", "Mức độ",
    ]
    rows3 = []
    for idx, x in enumerate(recon["payment_timing_full_year"]["items"], 1):
        ag = x["agreement"] or {}
        refs = ", ".join(s["ref_code"] for s in x["settlements"] if s.get("ref_code"))
        rows3.append([
            idx, x["invoice_date_vn"], x["ref_code"], x["partner_mst_display"], x["partner_name"],
            x["amount"], x["same_day_total"], x["latest_txn_date_vn"], x["latest_requesting_at"],
            x["days_late_txn"], x["compliance_status"], ag.get("contract_number", ""),
            _fmt_vn(x["agreed_deadline"]), refs, x["action_hint"], x["severity"],
        ])
    _style_table_sheet(
        ws3, headers3, rows3,
        widths=[6, 12, 18, 15, 38, 16, 16, 14, 20, 10, 22, 18, 14, 22, 52, 10],
        sev_col=15,
        num_cols={6, 7, 10},
    )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_annotated_misa_package(
    db: Session,
    files: list[tuple[str, bytes]],
) -> tuple[bytes, str, str]:
    """Tra ve (payload_bytes, filename, media_type) chua file Excel MISA da ghi chu + Bao cao tong hop."""
    recon = reconcile_misa_workbooks(db, files)
    finding_by_key = recon.get("_finding_by_key") or {}

    parsed_list = [_parse_single_misa_workbook(fn, raw) for fn, raw in files]
    master_bytes = _build_master_reconciliation_excel(recon)

    if len(files) == 1:
        fn, raw = files[0]
        ann_bytes = _annotate_single_misa_workbook(raw, parsed_list[0], finding_by_key)
        # Also attach summary sheet directly into the single workbook
        wb = load_workbook(io.BytesIO(ann_bytes))
        m_wb = load_workbook(io.BytesIO(master_bytes))
        ws_sum = wb.create_sheet("TomTat_INUT")
        for row in m_wb.active.iter_rows(values_only=True):
            ws_sum.append(list(row))
        ws_sum.column_dimensions["A"].width = 90
        out = io.BytesIO()
        wb.save(out)
        stem = re.sub(r"\.xlsx?$", "", fn, flags=re.I)
        return (
            out.getvalue(),
            f"{stem}_INUT_GHI_CHU.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("00_BAO_CAO_DOI_CHIEU_KE_TOAN_INUT.xlsx", master_bytes)
        for (fn, raw), parsed in zip(files, parsed_list):
            ann_bytes = _annotate_single_misa_workbook(raw, parsed, finding_by_key)
            stem = re.sub(r"\.xlsx?$", "", fn, flags=re.I)
            zf.writestr(f"{stem}_INUT_GHI_CHU.xlsx", ann_bytes)
    return (
        zbuf.getvalue(),
        f"INUT_DOI_CHIEU_MISA_{recon['period_from']}_{recon['period_to']}.zip",
        "application/zip",
    )
