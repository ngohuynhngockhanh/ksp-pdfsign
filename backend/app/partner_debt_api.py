"""REST API cho phan he Theo doi & Doi chieu Cong no Doi tac theo MST (TK 131 / TK 331)."""
from __future__ import annotations

import re
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import accounting_assist, audit, bank_parser, partner_debt
from .auth import CurrentUser, require_admin
from .config import get_settings
from .db import (
    BankStatement,
    BankTransaction,
    DebtAllocation,
    DebtManualEntry,
    FinancialRevenueNote,
    IhoadonInvoice,
    InvPurchase,
    PartnerBankAlias,
    PartnerInternalSheet,
    PartnerOpeningBalance,
    PartnerProfile,
    PurchasePaymentAgreement,
    get_session,
)
from .security_utils import error_detail, safe_content_disposition
from .storage import read_upload_limited

router = APIRouter(prefix="/api/partner-debt", tags=["partner_debt"])

_VALID_LEDGER_TYPES = {"all", "ar_131", "ap_331"}
_VALID_SINGLE_LEDGERS = {"ar_131", "ap_331"}
_VALID_TX_CATEGORIES = {
    "partner_ar",
    "partner_ap",
    "partner_refund_out",
    "partner_refund_in",
    "internal_transfer",
    "term_deposit",
    "tax_customs",
    "tax_payment",
    "payroll",
    "payroll_refund",
    "piecework",
    "personal_sale_ar",
    "card_payment",
    "card_refund",
    "import_payment",
    "director_loan",
    "bank_fee",
    "bank_interest",
    "other_expense",
    "unclassified",
}


def _validate_iso_date(value: str, field_name: str = "date") -> str:
    clean = (value or "").strip()
    if not clean:
        return ""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", clean):
        raise HTTPException(status_code=400, detail=f"{field_name} phải có định dạng YYYY-MM-DD")
    try:
        date.fromisoformat(clean)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"{field_name} không phải ngày hợp lệ") from exc
    return clean


def _require_partner_profile(db: Session, mst: str) -> PartnerProfile:
    mst_norm = partner_debt.normalize_mst(mst)
    if not mst_norm:
        raise HTTPException(status_code=400, detail="Mã số thuế không hợp lệ")
    prof = db.scalar(select(PartnerProfile).where(PartnerProfile.mst_norm == mst_norm))
    if prof is None:
        partner_debt.sync_partner_profiles(db)
        prof = db.scalar(select(PartnerProfile).where(PartnerProfile.mst_norm == mst_norm))
    if prof is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy đối tác MST {mst_norm}")
    return prof


def _upsert_alias(
    db: Session,
    *,
    alias_type: str,
    alias_value_norm: str,
    alias_display: str,
    bank_name: str,
    partner_mst_norm: str,
    source: str = "manual",
) -> PartnerBankAlias:
    existing = db.scalar(
        select(PartnerBankAlias).where(
            PartnerBankAlias.alias_type == alias_type,
            PartnerBankAlias.alias_value_norm == alias_value_norm,
        )
    )
    if existing is not None:
        existing.partner_mst_norm = partner_mst_norm
        existing.alias_display = alias_display or existing.alias_display
        if bank_name:
            existing.bank_name = bank_name
        existing.source = source
        return existing
    alias = PartnerBankAlias(
        alias_type=alias_type,
        alias_value_norm=alias_value_norm,
        alias_display=alias_display,
        bank_name=bank_name,
        partner_mst_norm=partner_mst_norm,
        source=source,
    )
    db.add(alias)
    return alias


class PartnerProfileUpdateBody(BaseModel):
    short_name: str | None = Field(default=None, max_length=150)
    payment_terms_days: int | None = Field(default=None, ge=0, le=3650)
    credit_limit: int | None = Field(default=None, ge=0)
    note: str | None = Field(default=None, max_length=2000)
    is_customer: bool | None = None
    is_supplier: bool | None = None


class AliasCreateBody(BaseModel):
    alias_type: Literal["account", "name", "keyword"]
    alias_value: str = Field(..., min_length=1, max_length=300)
    bank_name: str = Field(default="", max_length=120)
    run_rematch: bool = True


class OpeningBalanceBody(BaseModel):
    ledger_type: Literal["ar_131", "ap_331"]
    as_of_date: str
    opening_debit: int = Field(default=0, ge=0)
    opening_credit: int = Field(default=0, ge=0)
    source: Literal["manual", "bctc", "carryover"] = "manual"
    note: str = Field(default="", max_length=500)
    locked: bool = True


class BulkZeroExcludePair(BaseModel):
    mst: str
    ledger_type: Literal["ar_131", "ap_331"]


class BulkZeroOpeningBody(BaseModel):
    as_of_date: str
    exclude_msts: list[str] = Field(default_factory=list)
    exclude_pairs: list[BulkZeroExcludePair] = Field(default_factory=list)
    source: Literal["manual", "bctc", "carryover"] = "bctc"
    note: str = Field(default="", max_length=500)
    overwrite_existing: bool = False


class ManualEntryCreateBody(BaseModel):
    ledger_type: Literal["ar_131", "ap_331"]
    entry_date: str
    entry_kind: Literal[
        "cash_receipt",
        "cash_payment",
        "offset_131_331",
        "adjustment_debit",
        "adjustment_credit",
    ]
    amount: int = Field(..., gt=0)
    ref_code: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=500)
    doc_id: str = Field(default="", max_length=64)
    mirror_other_ledger: bool = False


class AutoReconcileBody(BaseModel):
    ledger_type: Literal["ar_131", "ap_331"] = "ar_131"
    from_date: str = ""
    to_date: str = ""
    history_from: str = ""


class SettleSmallCashBody(BaseModel):
    ledger_type: Literal["ar_131", "ap_331"] = "ap_331"
    from_date: str = ""
    to_date: str = ""
    max_amount: int = Field(default=5_000_000, gt=0, le=20_000_000)
    invoice_ids: list[int] | None = None
    note: str = Field(default="", max_length=500)
    history_from: str = ""


class BulkSettleSmallCashBody(BaseModel):
    ledger_type: Literal["ar_131", "ap_331"] = "ap_331"
    from_date: str = ""
    to_date: str = ""
    max_amount: int = Field(default=5_000_000, gt=0, le=20_000_000)
    exclude_msts: list[str] = Field(default_factory=list)
    note: str = Field(default="", max_length=500)
    history_from: str = ""


class AllocationCreateBody(BaseModel):
    ledger_type: Literal["ar_131", "ap_331"]
    invoice_source: Literal["ihoadon", "purchase"]
    invoice_id: int = Field(..., gt=0)
    settlement_source: Literal["bank_tx", "manual_entry"]
    settlement_id: int = Field(..., gt=0)
    allocated_amount: int = Field(..., gt=0)
    note: str = Field(default="", max_length=300)


class DriveSyncBody(BaseModel):
    years: list[str] | None = None


class BankTxUpdateBody(BaseModel):
    category: str | None = None
    partner_mst: str | None = None
    note: str | None = Field(default=None, max_length=500)
    remember_account: bool = False
    remember_name: bool = False
    lock_manual: bool = True


class RematchBody(BaseModel):
    force_rematch: bool = False


class ExportPdfBody(BaseModel):
    ledger_type: Literal["ar_131", "ap_331"] = "ar_131"
    from_date: str = ""
    to_date: str = ""
    note: str = Field(default="", max_length=1000)
    history_from: str = ""


class InternalSheetSyncBody(BaseModel):
    sheet_url: str = Field(..., min_length=10, max_length=500)
    sheet_tab: str = Field(default="", max_length=160)
    ledger_type: Literal["ar_131", "ap_331"] = "ar_131"
    note: str = Field(default="", max_length=500)
    from_date: str = ""
    to_date: str = ""
    history_from: str = ""


class PurchasePaymentAgreementBody(BaseModel):
    agreement_status: Literal["needed", "has_contract", "weekend_cutoff_ok", "exempt"] = "has_contract"
    contract_number: str = Field(default="", max_length=120)
    contract_date: str = Field(default="", max_length=10)
    agreed_term_days: int = Field(default=0, ge=0, le=3650)
    agreed_due_date: str = Field(default="", max_length=10)
    doc_id: str = Field(default="", max_length=64)
    note: str = Field(default="", max_length=500)


@router.get("/summary")
def api_partner_debt_summary(
    ledger_type: str = Query("all"),
    from_date: str = Query(""),
    to_date: str = Query(""),
    status: str = Query("all"),
    q: str = Query(""),
    hide_bank_fees: bool = Query(True),
    history_from: str = Query(""),
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    if ledger_type not in _VALID_LEDGER_TYPES:
        raise HTTPException(status_code=400, detail="ledger_type phải là all, ar_131 hoặc ap_331")
    return partner_debt.compute_partner_summary(
        db,
        ledger_type=ledger_type,
        from_date=_validate_iso_date(from_date, "from_date"),
        to_date=_validate_iso_date(to_date, "to_date"),
        status_filter=status,
        q=q,
        hide_bank_fees=hide_bank_fees,
        history_from="all" if history_from == "all" else _validate_iso_date(history_from, "history_from"),
    )


@router.get("/individuals")
def api_partner_debt_individuals(
    from_date: str = Query(""),
    to_date: str = Query(""),
    q: str = Query(""),
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    return partner_debt.compute_individuals_summary(
        db,
        from_date=_validate_iso_date(from_date, "from_date"),
        to_date=_validate_iso_date(to_date, "to_date"),
        q=q,
    )


@router.get("/card-reconciliation")
def api_partner_debt_card_reconciliation(
    from_date: str = Query(""),
    to_date: str = Query(""),
    q: str = Query(""),
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    return partner_debt.compute_card_reconciliation(
        db,
        from_date=_validate_iso_date(from_date, "from_date"),
        to_date=_validate_iso_date(to_date, "to_date"),
        q=q,
    )


@router.get("/customs-reconciliation")
def api_partner_debt_customs_reconciliation(
    from_date: str = Query(""),
    to_date: str = Query(""),
    q: str = Query(""),
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    return partner_debt.compute_customs_reconciliation(
        db,
        from_date=_validate_iso_date(from_date, "from_date"),
        to_date=_validate_iso_date(to_date, "to_date"),
        q=q,
    )


@router.get("/partners")
def api_list_partners(
    q: str = Query(""),
    refresh: bool = Query(False),
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    if refresh or not db.scalar(select(func.count(PartnerProfile.id))):
        partner_debt.sync_partner_profiles(db)
    q_norm = partner_debt.normalize_text(q)
    items = []
    for p in db.scalars(select(PartnerProfile).order_by(PartnerProfile.name.asc())):
        if q_norm:
            hay = f"{p.mst_norm} {partner_debt.normalize_text(p.mst_display)} {partner_debt.normalize_text(p.name)} {partner_debt.normalize_text(p.short_name)}"
            if q_norm not in hay:
                continue
        items.append({
            "id": p.id,
            "mst_norm": p.mst_norm,
            "mst_display": p.mst_display or p.mst_norm,
            "name": p.name,
            "short_name": p.short_name,
            "customer_id": p.customer_id,
            "is_customer": p.is_customer,
            "is_supplier": p.is_supplier,
            "payment_terms_days": p.payment_terms_days,
            "credit_limit": p.credit_limit,
        })
    return {"items": items, "total": len(items)}


@router.get("/partners/{mst}")
def api_partner_debt_detail(
    mst: str,
    ledger_type: str = Query("ar_131"),
    from_date: str = Query(""),
    to_date: str = Query(""),
    hide_bank_fees: bool = Query(False),
    history_from: str = Query(""),
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    if ledger_type not in _VALID_SINGLE_LEDGERS:
        raise HTTPException(status_code=400, detail="ledger_type phải là ar_131 hoặc ap_331")
    h_from = "all" if history_from == "all" else _validate_iso_date(history_from, "history_from")
    try:
        return partner_debt.get_partner_detail(
            db,
            mst,
            ledger_type=ledger_type,
            from_date=_validate_iso_date(from_date, "from_date"),
            to_date=_validate_iso_date(to_date, "to_date"),
            hide_bank_fees=hide_bank_fees,
            history_from=h_from,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/partners/{mst}")
def api_partner_profile_update(
    mst: str,
    body: PartnerProfileUpdateBody,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prof = _require_partner_profile(db, mst)
    if body.short_name is not None:
        prof.short_name = body.short_name.strip()
    if body.payment_terms_days is not None:
        prof.payment_terms_days = body.payment_terms_days
    if body.credit_limit is not None:
        prof.credit_limit = body.credit_limit
    if body.note is not None:
        prof.note = body.note.strip()
    if body.is_customer is not None:
        prof.is_customer = body.is_customer
    if body.is_supplier is not None:
        prof.is_supplier = body.is_supplier
    db.commit()
    db.refresh(prof)
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_profile_update",
        prof.mst_norm,
        f"terms={prof.payment_terms_days}d limit={prof.credit_limit}",
    )
    return {
        "mst_norm": prof.mst_norm,
        "mst_display": prof.mst_display or prof.mst_norm,
        "name": prof.name,
        "short_name": prof.short_name,
        "is_customer": prof.is_customer,
        "is_supplier": prof.is_supplier,
        "payment_terms_days": prof.payment_terms_days,
        "credit_limit": prof.credit_limit,
        "note": prof.note,
    }


@router.post("/partners/{mst}/aliases")
def api_partner_alias_create(
    mst: str,
    body: AliasCreateBody,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prof = _require_partner_profile(db, mst)
    raw = (body.alias_value or "").strip()
    if body.alias_type == "account":
        val_norm = re.sub(r"\s+", "", raw)
        if len(val_norm) < 4:
            raise HTTPException(status_code=400, detail="Số tài khoản ngân hàng quá ngắn")
    else:
        val_norm = partner_debt.normalize_text(raw)
        if len(val_norm) < 3:
            raise HTTPException(status_code=400, detail="Tên / từ khóa nhận diện phải từ 3 ký tự trở lên")

    alias = _upsert_alias(
        db,
        alias_type=body.alias_type,
        alias_value_norm=val_norm,
        alias_display=raw,
        bank_name=body.bank_name.strip(),
        partner_mst_norm=prof.mst_norm,
        source="manual",
    )
    db.flush()

    # Apply immediately to matching non-manual transactions, then run full rematch
    if body.alias_type == "account":
        for tx in db.scalars(select(BankTransaction).where(BankTransaction.mapping_source != "manual")):
            if re.sub(r"\s+", "", tx.counterparty_account or "") == val_norm:
                tx.partner_mst_norm = prof.mst_norm
                tx.category = partner_debt._resolve_partner_category(tx, prof)
                tx.mapping_source = "account_alias"
                tx.mapping_confidence = 1.0
                tx.mapping_reason = f"Khớp STK {val_norm}"
    db.commit()
    db.refresh(alias)
    remap_stats = partner_debt.classify_and_map_transactions(db) if body.run_rematch else None
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_alias_create",
        f"{prof.mst_norm}:{alias.alias_type}",
        raw[:120],
    )
    return {
        "alias": {
            "id": alias.id,
            "alias_type": alias.alias_type,
            "alias_value_norm": alias.alias_value_norm,
            "alias_display": alias.alias_display,
            "bank_name": alias.bank_name,
            "partner_mst_norm": alias.partner_mst_norm,
            "source": alias.source,
        },
        "remap_stats": remap_stats,
    }


@router.delete("/aliases/{alias_id}")
def api_partner_alias_delete(
    alias_id: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    alias = db.scalar(select(PartnerBankAlias).where(PartnerBankAlias.id == alias_id))
    if alias is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy alias")
    target = f"{alias.partner_mst_norm}:{alias.alias_type}:{alias.alias_value_norm}"
    db.delete(alias)
    db.commit()
    remap_stats = partner_debt.classify_and_map_transactions(db)
    audit.record(db, user.username, user.role, user.ip, "partner_debt_alias_delete", target)
    return {"ok": True, "remap_stats": remap_stats}


@router.put("/partners/{mst}/opening-balance")
def api_partner_opening_balance_upsert(
    mst: str,
    body: OpeningBalanceBody,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prof = _require_partner_profile(db, mst)
    as_of = _validate_iso_date(body.as_of_date, "as_of_date")
    if not as_of:
        raise HTTPException(status_code=400, detail="as_of_date là bắt buộc (YYYY-MM-DD)")
    ob = db.scalar(
        select(PartnerOpeningBalance).where(
            PartnerOpeningBalance.partner_mst_norm == prof.mst_norm,
            PartnerOpeningBalance.ledger_type == body.ledger_type,
            PartnerOpeningBalance.as_of_date == as_of,
        )
    )
    if ob is None:
        ob = PartnerOpeningBalance(
            partner_mst_norm=prof.mst_norm,
            ledger_type=body.ledger_type,
            as_of_date=as_of,
        )
        db.add(ob)
    ob.opening_debit = body.opening_debit
    ob.opening_credit = body.opening_credit
    ob.source = body.source
    ob.note = body.note.strip()
    ob.locked = body.locked
    ob.updated_by = user.username
    db.commit()
    db.refresh(ob)
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_opening_update",
        f"{prof.mst_norm}:{body.ledger_type}:{as_of}",
        f"Nợ={ob.opening_debit} Có={ob.opening_credit}",
    )
    return {
        "id": ob.id,
        "partner_mst_norm": ob.partner_mst_norm,
        "ledger_type": ob.ledger_type,
        "as_of_date": ob.as_of_date,
        "opening_debit": ob.opening_debit,
        "opening_credit": ob.opening_credit,
        "source": ob.source,
        "note": ob.note,
        "locked": ob.locked,
    }


@router.post("/opening-balances/bulk-zero")
def api_partner_opening_balance_bulk_zero(
    body: BulkZeroOpeningBody,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    as_of = _validate_iso_date(body.as_of_date, "as_of_date")
    if not as_of:
        raise HTTPException(status_code=400, detail="as_of_date là bắt buộc (YYYY-MM-DD)")
    res = partner_debt.bulk_zero_opening_balances(
        db,
        as_of_date=as_of,
        exclude_msts=set(body.exclude_msts),
        exclude_pairs={(p.mst, p.ledger_type) for p in body.exclude_pairs},
        source=body.source,
        note=body.note,
        updated_by=user.username,
        overwrite_existing=body.overwrite_existing,
    )
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_opening_bulk_zero",
        as_of,
        f"created={res['created']} updated={res['updated']} excluded={res['skipped_excluded']}",
    )
    return res


@router.delete("/partners/{mst}/opening-balance/{ob_id}")
def api_partner_opening_balance_delete(
    mst: str,
    ob_id: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prof = _require_partner_profile(db, mst)
    ob = db.scalar(
        select(PartnerOpeningBalance).where(
            PartnerOpeningBalance.id == ob_id,
            PartnerOpeningBalance.partner_mst_norm == prof.mst_norm,
        )
    )
    if ob is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy mốc chốt số dư đầu kỳ")
    target = f"{ob.partner_mst_norm}:{ob.ledger_type}:{ob.as_of_date}"
    db.delete(ob)
    db.commit()
    audit.record(db, user.username, user.role, user.ip, "partner_debt_opening_delete", target)
    return {"ok": True}


@router.post("/partners/{mst}/manual-entries")
def api_partner_manual_entry_create(
    mst: str,
    body: ManualEntryCreateBody,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prof = _require_partner_profile(db, mst)
    entry_date = _validate_iso_date(body.entry_date, "entry_date")
    if not entry_date:
        raise HTTPException(status_code=400, detail="entry_date là bắt buộc (YYYY-MM-DD)")
    entry = DebtManualEntry(
        partner_mst_norm=prof.mst_norm,
        ledger_type=body.ledger_type,
        entry_date=entry_date,
        entry_kind=body.entry_kind,
        amount=body.amount,
        ref_code=body.ref_code.strip(),
        description=body.description.strip() or partner_debt._manual_kind_label(body.entry_kind),
        doc_id=body.doc_id.strip(),
        created_by=user.username,
    )
    db.add(entry)
    mirrored_id = None
    if body.mirror_other_ledger and body.entry_kind == "offset_131_331":
        other_lt = "ap_331" if body.ledger_type == "ar_131" else "ar_131"
        mirror = DebtManualEntry(
            partner_mst_norm=prof.mst_norm,
            ledger_type=other_lt,
            entry_date=entry_date,
            entry_kind="offset_131_331",
            amount=body.amount,
            ref_code=body.ref_code.strip(),
            description=body.description.strip() or "Bù trừ 131↔331 (đối ứng tự động)",
            doc_id=body.doc_id.strip(),
            created_by=user.username,
        )
        db.add(mirror)
        db.flush()
        mirrored_id = mirror.id
    db.commit()
    db.refresh(entry)
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_manual_create",
        f"{prof.mst_norm}:{body.ledger_type}",
        f"{entry.entry_kind} {entry.amount}",
    )
    return {
        "id": entry.id,
        "partner_mst_norm": entry.partner_mst_norm,
        "ledger_type": entry.ledger_type,
        "entry_date": entry.entry_date,
        "entry_kind": entry.entry_kind,
        "amount": entry.amount,
        "ref_code": entry.ref_code,
        "description": entry.description,
        "mirrored_entry_id": mirrored_id,
    }


@router.delete("/manual-entries/{entry_id}")
def api_partner_manual_entry_delete(
    entry_id: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    entry = db.scalar(select(DebtManualEntry).where(DebtManualEntry.id == entry_id))
    if entry is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bút toán thủ công")
    for al in db.scalars(
        select(DebtAllocation).where(
            DebtAllocation.settlement_source == "manual_entry",
            DebtAllocation.settlement_id == entry_id,
        )
    ):
        db.delete(al)
    target = f"{entry.partner_mst_norm}:{entry.ledger_type}:{entry.amount}"
    db.delete(entry)
    db.commit()
    audit.record(db, user.username, user.role, user.ip, "partner_debt_manual_delete", target)
    return {"ok": True}


@router.post("/partners/{mst}/auto-reconcile")
def api_partner_auto_reconcile(
    mst: str,
    body: AutoReconcileBody | None = None,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prof = _require_partner_profile(db, mst)
    b = body or AutoReconcileBody()
    h_from = "all" if b.history_from == "all" else _validate_iso_date(b.history_from, "history_from")
    res = partner_debt.auto_reconcile_partner(
        db,
        prof.mst_norm,
        ledger_type=b.ledger_type,
        from_date=_validate_iso_date(b.from_date, "from_date"),
        to_date=_validate_iso_date(b.to_date, "to_date"),
        history_from=h_from,
    )
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_auto_reconcile",
        f"{prof.mst_norm}:{b.ledger_type}",
        f"created={res['created_allocations']}",
    )
    return res


@router.post("/partners/{mst}/settle-cash-small")
def api_partner_settle_cash_small(
    mst: str,
    body: SettleSmallCashBody | None = None,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prof = _require_partner_profile(db, mst)
    b = body or SettleSmallCashBody()
    h_from = "all" if b.history_from == "all" else _validate_iso_date(b.history_from, "history_from")
    res = partner_debt.settle_small_cash_invoices(
        db,
        mst=prof.mst_norm,
        ledger_type=b.ledger_type,
        from_date=_validate_iso_date(b.from_date, "from_date"),
        to_date=_validate_iso_date(b.to_date, "to_date"),
        max_amount=b.max_amount,
        invoice_ids=b.invoice_ids,
        note=b.note,
        created_by=user.username,
        history_from=h_from,
    )
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_settle_cash_small",
        f"{prof.mst_norm}:{b.ledger_type}",
        f"settled={res['settled_count']} total={res['settled_total']}",
    )
    return res


@router.post("/settle-cash-small-bulk")
def api_partner_settle_cash_small_bulk(
    body: BulkSettleSmallCashBody | None = None,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    b = body or BulkSettleSmallCashBody()
    h_from = "all" if b.history_from == "all" else _validate_iso_date(b.history_from, "history_from")
    res = partner_debt.bulk_settle_small_cash_invoices(
        db,
        ledger_type=b.ledger_type,
        from_date=_validate_iso_date(b.from_date, "from_date"),
        to_date=_validate_iso_date(b.to_date, "to_date"),
        max_amount=b.max_amount,
        exclude_msts=set(b.exclude_msts),
        note=b.note,
        created_by=user.username,
        history_from=h_from,
    )
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_settle_cash_small_bulk",
        b.ledger_type,
        f"partners={res['partners_settled']} settled={res['settled_count']} total={res['settled_total']}",
    )
    return res


@router.post("/partners/{mst}/allocations")
def api_partner_allocation_create(
    mst: str,
    body: AllocationCreateBody,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prof = _require_partner_profile(db, mst)
    if body.invoice_source == "ihoadon":
        inv = db.scalar(select(IhoadonInvoice).where(IhoadonInvoice.id == body.invoice_id))
        if inv is None or inv.buyer_tax_code_norm != prof.mst_norm:
            raise HTTPException(status_code=404, detail="Không tìm thấy hóa đơn bán ra khớp MST")
    else:
        pinv = db.scalar(select(InvPurchase).where(InvPurchase.id == body.invoice_id))
        if pinv is None or partner_debt.normalize_mst(pinv.mst_ban) != prof.mst_norm:
            raise HTTPException(status_code=404, detail="Không tìm thấy hóa đơn mua vào khớp MST")

    if body.settlement_source == "bank_tx":
        tx = db.scalar(select(BankTransaction).where(BankTransaction.id == body.settlement_id))
        if tx is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy giao dịch ngân hàng")
    else:
        me = db.scalar(select(DebtManualEntry).where(DebtManualEntry.id == body.settlement_id))
        if me is None or me.partner_mst_norm != prof.mst_norm:
            raise HTTPException(status_code=404, detail="Không tìm thấy bút toán thủ công")

    alloc = DebtAllocation(
        partner_mst_norm=prof.mst_norm,
        ledger_type=body.ledger_type,
        invoice_source=body.invoice_source,
        invoice_id=body.invoice_id,
        settlement_source=body.settlement_source,
        settlement_id=body.settlement_id,
        allocated_amount=body.allocated_amount,
        match_mode="manual",
        note=body.note.strip() or "Đối trừ thủ công",
    )
    db.add(alloc)
    db.commit()
    db.refresh(alloc)
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_allocation_create",
        f"{prof.mst_norm}:{body.invoice_source}:{body.invoice_id}",
        f"amount={alloc.allocated_amount}",
    )
    return {
        "id": alloc.id,
        "partner_mst_norm": alloc.partner_mst_norm,
        "ledger_type": alloc.ledger_type,
        "allocated_amount": alloc.allocated_amount,
        "match_mode": alloc.match_mode,
    }


@router.delete("/allocations/{alloc_id}")
def api_partner_allocation_delete(
    alloc_id: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    alloc = db.scalar(select(DebtAllocation).where(DebtAllocation.id == alloc_id))
    if alloc is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy liên kết phân bổ")
    target = f"{alloc.partner_mst_norm}:{alloc.invoice_source}:{alloc.invoice_id}"
    db.delete(alloc)
    db.commit()
    audit.record(db, user.username, user.role, user.ip, "partner_debt_allocation_delete", target)
    return {"ok": True}


@router.get("/bank-statements")
def api_list_bank_statements(
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    stmts = list(db.scalars(select(BankStatement).order_by(BankStatement.period_from.desc(), BankStatement.id.desc())))
    all_txs = list(db.scalars(select(BankTransaction)))
    txs_by_acct: dict[tuple[str, str], list[BankTransaction]] = {}
    unmapped_by_stmt: dict[int, int] = {}
    for t in all_txs:
        txs_by_acct.setdefault((t.bank_code, t.account_number), []).append(t)
        if t.mapping_source == "unmapped" and t.category == "unclassified":
            unmapped_by_stmt[t.statement_id] = unmapped_by_stmt.get(t.statement_id, 0) + 1
    continuity = bank_parser.check_statements_continuity(stmts, txs_by_acct)
    return {
        "continuity": continuity,
        "items": [
            {
                "id": s.id,
                "bank_code": s.bank_code,
                "account_number": s.account_number,
                "account_name": s.account_name,
                "currency": s.currency,
                "period_from": s.period_from,
                "period_to": s.period_to,
                "opening_balance": s.opening_balance,
                "closing_balance": s.closing_balance,
                "total_debit": s.total_debit,
                "total_credit": s.total_credit,
                "tx_count": s.tx_count,
                "unmapped_count": unmapped_by_stmt.get(s.id, 0),
                "filename": s.filename,
                "source": s.source,
                "drive_path": s.drive_path,
                "balance_verified": s.balance_verified,
                "verify_note": s.verify_note,
                "imported_by": s.imported_by,
                "imported_at": s.imported_at.isoformat() if s.imported_at else None,
            }
            for s in stmts
        ],
    }


@router.post("/bank-statements/import")
async def api_import_bank_statement(
    file: UploadFile = File(...),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    filename = (file.filename or "statement.xlsx").strip()
    if not filename.lower().endswith((".xlsx", ".xls", ".csv")):
        raise HTTPException(status_code=400, detail="Chỉ hỗ trợ tệp sao kê .xlsx, .xls hoặc .csv")
    content = await read_upload_limited(file)
    if not content:
        raise HTTPException(status_code=400, detail="Tệp sao kê rỗng")
    try:
        res = partner_debt.import_statement_bytes(
            db,
            content,
            filename,
            source="upload",
            imported_by=user.username,
            run_remap=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=error_detail("Không đọc được tệp sao kê ngân hàng", exc)) from exc

    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_statement_import",
        filename[:120],
        f"{res['status']} inserted={res.get('inserted_txs', 0)}",
    )
    return res


@router.post("/bank-statements/sync-drive")
def api_sync_bank_statements_drive(
    body: DriveSyncBody | None = None,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    settings = get_settings()
    years = body.years if body and body.years else None
    try:
        res = partner_debt.sync_bank_statements_from_drive(
            db,
            settings,
            years=years,
            imported_by=user.username,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=error_detail("Lỗi đồng bộ sao kê từ Google Drive", exc)) from exc

    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_drive_sync",
        ",".join(res.get("years", [])),
        f"imported={res.get('files_imported', 0)} txs={res.get('transactions_inserted', 0)}",
    )
    return res


@router.get("/bank-transactions")
def api_list_bank_transactions(
    statement_id: int | None = Query(None),
    category: str = Query(""),
    mapping_source: str = Query(""),
    partner_mst: str = Query(""),
    bank_code: str = Query(""),
    from_date: str = Query(""),
    to_date: str = Query(""),
    q: str = Query(""),
    unmapped_only: bool = Query(False),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    stmt = select(BankTransaction)
    if statement_id is not None:
        stmt = stmt.where(BankTransaction.statement_id == statement_id)
    if category:
        stmt = stmt.where(BankTransaction.category == category)
    if mapping_source:
        stmt = stmt.where(BankTransaction.mapping_source == mapping_source)
    if partner_mst:
        mst_norm = partner_debt.normalize_mst(partner_mst)
        stmt = stmt.where(BankTransaction.partner_mst_norm == mst_norm)
    if bank_code:
        stmt = stmt.where(BankTransaction.bank_code == bank_code)
    f_date = _validate_iso_date(from_date, "from_date")
    t_date = _validate_iso_date(to_date, "to_date")
    if f_date:
        stmt = stmt.where(BankTransaction.txn_date >= f_date)
    if t_date:
        stmt = stmt.where(BankTransaction.txn_date <= t_date)
    if unmapped_only:
        stmt = stmt.where(
            BankTransaction.mapping_source == "unmapped",
            BankTransaction.category == "unclassified",
        )

    rows = list(db.scalars(stmt.order_by(BankTransaction.txn_date.desc(), BankTransaction.id.desc())))
    q_norm = partner_debt.normalize_text(q)
    if q_norm:
        rows = [
            tx
            for tx in rows
            if q_norm in partner_debt.normalize_text(tx.description)
            or q_norm in partner_debt.normalize_text(tx.counterparty_name)
            or q_norm in (tx.counterparty_account or "").lower()
            or q_norm in (tx.reference_number or "").lower()
            or q_norm in (tx.partner_mst_norm or "").lower()
        ]

    stats_by_cat: dict[str, int] = {}
    for tx in rows:
        stats_by_cat[tx.category] = stats_by_cat.get(tx.category, 0) + 1

    total = len(rows)
    page_rows = rows[offset : offset + limit]
    profiles = {p.mst_norm: p for p in db.scalars(select(PartnerProfile))}

    items = []
    for tx in page_rows:
        prof = profiles.get(tx.partner_mst_norm) if tx.partner_mst_norm else None
        items.append({
            "id": tx.id,
            "statement_id": tx.statement_id,
            "bank_code": tx.bank_code,
            "account_number": tx.account_number,
            "txn_date": tx.txn_date,
            "reference_number": tx.reference_number,
            "counterparty_bank": tx.counterparty_bank,
            "counterparty_account": tx.counterparty_account,
            "counterparty_name": tx.counterparty_name,
            "description": tx.description,
            "debit_amount": tx.debit_amount,
            "credit_amount": tx.credit_amount,
            "running_balance": tx.running_balance,
            "category": tx.category,
            "partner_mst_norm": tx.partner_mst_norm,
            "partner_name": prof.name if prof else "",
            "partner_mst_display": (prof.mst_display or prof.mst_norm) if prof else "",
            "mapping_source": tx.mapping_source,
            "mapping_confidence": tx.mapping_confidence,
            "mapping_reason": tx.mapping_reason,
            "note": tx.note,
        })

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "stats_by_category": stats_by_cat,
        "items": items,
    }


@router.patch("/bank-transactions/{tx_id}")
def api_update_bank_transaction(
    tx_id: int,
    body: BankTxUpdateBody,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    tx = db.scalar(select(BankTransaction).where(BankTransaction.id == tx_id))
    if tx is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy giao dịch ngân hàng")

    if body.category is not None and body.category not in _VALID_TX_CATEGORIES:
        raise HTTPException(status_code=400, detail="Nhóm phân loại giao dịch không hợp lệ")

    prof: PartnerProfile | None = None
    if body.partner_mst is not None:
        clean_mst = partner_debt.normalize_mst(body.partner_mst)
        if clean_mst:
            prof = _require_partner_profile(db, clean_mst)
            tx.partner_mst_norm = prof.mst_norm
            if body.category and body.category != "unclassified":
                tx.category = body.category
            else:
                tx.category = partner_debt._resolve_partner_category(tx, prof)
            tx.mapping_source = "manual" if body.lock_manual else "account_alias"
            tx.mapping_confidence = 1.0
            tx.mapping_reason = f"Gán thủ công bởi {user.username}"

            if body.remember_account and tx.counterparty_account:
                acct_norm = re.sub(r"\s+", "", tx.counterparty_account)
                if len(acct_norm) >= 4:
                    _upsert_alias(
                        db,
                        alias_type="account",
                        alias_value_norm=acct_norm,
                        alias_display=tx.counterparty_account,
                        bank_name=tx.counterparty_bank or "",
                        partner_mst_norm=prof.mst_norm,
                        source="manual",
                    )
            if body.remember_name and tx.counterparty_name:
                name_norm = partner_debt.normalize_text(tx.counterparty_name)
                if len(name_norm) >= 3:
                    _upsert_alias(
                        db,
                        alias_type="name",
                        alias_value_norm=name_norm,
                        alias_display=tx.counterparty_name,
                        bank_name=tx.counterparty_bank or "",
                        partner_mst_norm=prof.mst_norm,
                        source="manual",
                    )
        else:
            tx.partner_mst_norm = ""
            if body.category == "unclassified":
                tx.category = "unclassified"
                tx.mapping_source = "unmapped"
                tx.mapping_confidence = 0.0
                tx.mapping_reason = ""
            elif body.category:
                tx.category = body.category
                tx.mapping_source = "manual"
                tx.mapping_confidence = 1.0
                tx.mapping_reason = f"Phân loại thủ công bởi {user.username}"
    elif body.category is not None:
        tx.category = body.category
        if body.category == "unclassified":
            tx.partner_mst_norm = ""
            tx.mapping_source = "unmapped"
            tx.mapping_confidence = 0.0
            tx.mapping_reason = ""
        else:
            if body.category not in {"partner_ar", "partner_ap", "partner_refund_out", "partner_refund_in"}:
                tx.partner_mst_norm = ""
            tx.mapping_source = "manual" if body.lock_manual else tx.mapping_source
            tx.mapping_confidence = 1.0
            tx.mapping_reason = f"Phân loại thủ công bởi {user.username}"

    if body.note is not None:
        tx.note = body.note.strip()

    db.commit()
    remap_stats = None
    if prof and (body.remember_account or body.remember_name):
        remap_stats = partner_debt.classify_and_map_transactions(db)
    db.refresh(tx)

    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_tx_update",
        f"tx:{tx.id}",
        f"cat={tx.category} mst={tx.partner_mst_norm or '-'}",
    )
    return {
        "item": {
            "id": tx.id,
            "category": tx.category,
            "partner_mst_norm": tx.partner_mst_norm,
            "partner_name": prof.name if prof else "",
            "mapping_source": tx.mapping_source,
            "mapping_confidence": tx.mapping_confidence,
            "mapping_reason": tx.mapping_reason,
            "note": tx.note,
        },
        "remap_stats": remap_stats,
    }


@router.post("/rematch")
def api_rematch_transactions(
    body: RematchBody | None = None,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    force = bool(body.force_rematch) if body else False
    stats = partner_debt.classify_and_map_transactions(db, force_rematch=force)
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_rematch",
        f"force={force}",
        f"mapped={stats['mapped']} unmapped={stats['unmapped']}",
    )
    return stats


@router.get("/export-excel")
def api_export_debt_excel(
    mst: str = Query(""),
    ledger_type: str = Query("all"),
    from_date: str = Query(""),
    to_date: str = Query(""),
    hide_bank_fees: bool = Query(True),
    history_from: str = Query(""),
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    if ledger_type not in _VALID_LEDGER_TYPES:
        raise HTTPException(status_code=400, detail="ledger_type phải là all, ar_131 hoặc ap_331")
    h_from = "all" if history_from == "all" else _validate_iso_date(history_from, "history_from")
    buf = partner_debt.export_debt_excel(
        db,
        mst=mst,
        ledger_type=ledger_type,
        from_date=_validate_iso_date(from_date, "from_date"),
        to_date=_validate_iso_date(to_date, "to_date"),
        hide_bank_fees=hide_bank_fees,
        history_from=h_from,
    )
    suffix = partner_debt.normalize_mst(mst) or "tong-hop"
    filename = f"doi-chieu-cong-no-{suffix}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": safe_content_disposition(filename)},
    )


@router.post("/partners/{mst}/export-pdf")
def api_export_debt_pdf(
    mst: str,
    body: ExportPdfBody | None = None,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    settings = get_settings()
    b = body or ExportPdfBody()
    h_from = "all" if b.history_from == "all" else _validate_iso_date(b.history_from, "history_from")
    try:
        res = partner_debt.export_debt_pdf(
            db,
            settings,
            mst,
            ledger_type=b.ledger_type,
            from_date=_validate_iso_date(b.from_date, "from_date"),
            to_date=_validate_iso_date(b.to_date, "to_date"),
            note=b.note,
            history_from=h_from,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_export_pdf",
        f"{partner_debt.normalize_mst(mst)}:{b.ledger_type}",
        res["filename"],
    )
    return res


@router.get("/partners/{mst}/internal-sheet")
def api_partner_internal_sheet_get(
    mst: str,
    ledger_type: str = Query("ar_131"),
    from_date: str = Query(""),
    to_date: str = Query(""),
    history_from: str = Query(""),
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    if ledger_type not in _VALID_SINGLE_LEDGERS:
        raise HTTPException(status_code=400, detail="ledger_type phải là ar_131 hoặc ap_331")
    prof = _require_partner_profile(db, mst)
    h_from = "all" if history_from == "all" else _validate_iso_date(history_from, "history_from")
    report = partner_debt.get_partner_internal_sheet(
        db,
        prof.mst_norm,
        ledger_type=ledger_type,
        from_date=_validate_iso_date(from_date, "from_date"),
        to_date=_validate_iso_date(to_date, "to_date"),
        history_from=h_from,
    )
    return {"internal_sheet": report}


@router.post("/partners/{mst}/internal-sheet/sync")
def api_partner_internal_sheet_sync(
    mst: str,
    body: InternalSheetSyncBody,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prof = _require_partner_profile(db, mst)
    h_from = "all" if body.history_from == "all" else _validate_iso_date(body.history_from, "history_from")
    try:
        report = partner_debt.sync_partner_internal_sheet(
            db,
            prof.mst_norm,
            sheet_url=body.sheet_url,
            sheet_tab=body.sheet_tab,
            ledger_type=body.ledger_type,
            note=body.note,
            updated_by=user.username,
            from_date=_validate_iso_date(body.from_date, "from_date"),
            to_date=_validate_iso_date(body.to_date, "to_date"),
            history_from=h_from,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Không thể tải Google Sheet (kiểm tra quyền xem công khai hoặc link): {error_detail(exc)}",
        ) from exc

    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_internal_sheet_sync",
        f"{prof.mst_norm}:{body.ledger_type}",
        f"tab={report['sheet_tab']} true={report['kpi']['true_closing_balance']}",
    )
    return report


@router.delete("/partners/{mst}/internal-sheet")
def api_partner_internal_sheet_delete(
    mst: str,
    ledger_type: str = Query("ar_131"),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    if ledger_type not in _VALID_SINGLE_LEDGERS:
        raise HTTPException(status_code=400, detail="ledger_type phải là ar_131 hoặc ap_331")
    prof = _require_partner_profile(db, mst)
    link = db.scalar(
        select(PartnerInternalSheet).where(
            PartnerInternalSheet.partner_mst_norm == prof.mst_norm,
            PartnerInternalSheet.ledger_type == ledger_type,
        )
    )
    if link is None:
        raise HTTPException(status_code=404, detail="Chưa có liên kết Sổ Nội bộ")
    db.delete(link)
    db.commit()
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "partner_debt_internal_sheet_unlink",
        f"{prof.mst_norm}:{ledger_type}",
    )
    return {"ok": True}


# ---------------------------------------------------------------------------
# Ho tro Ke toan: Kiem soat hoa don tra cham >= 5tr & Doi chieu Excel MISA
# ---------------------------------------------------------------------------


@router.get("/accounting-assist/payment-timing")
def api_accounting_payment_timing(
    from_date: str = Query(""),
    to_date: str = Query(""),
    threshold_vnd: int = Query(accounting_assist.DEFAULT_NONCASH_THRESHOLD_VND, ge=1_000_000, le=50_000_000),
    include_under_threshold: bool = Query(True),
    q: str = Query(""),
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    return accounting_assist.compute_payment_timing_audit(
        db,
        from_date=_validate_iso_date(from_date, "from_date"),
        to_date=_validate_iso_date(to_date, "to_date"),
        threshold_vnd=threshold_vnd,
        include_under_threshold=include_under_threshold,
        q=q,
    )


@router.put("/accounting-assist/agreements/{purchase_id}")
def api_accounting_agreement_upsert(
    purchase_id: int,
    body: PurchasePaymentAgreementBody,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    pur = db.scalar(select(InvPurchase).where(InvPurchase.id == purchase_id))
    if pur is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy hóa đơn mua vào")
    contract_date = _validate_iso_date(body.contract_date, "contract_date") if body.contract_date else ""
    agreed_due_date = _validate_iso_date(body.agreed_due_date, "agreed_due_date") if body.agreed_due_date else ""
    mst_norm = partner_debt.normalize_mst(pur.mst_ban or "")

    ag = db.scalar(
        select(PurchasePaymentAgreement).where(PurchasePaymentAgreement.purchase_id == purchase_id)
    )
    if ag is None:
        ag = PurchasePaymentAgreement(purchase_id=purchase_id, partner_mst_norm=mst_norm)
        db.add(ag)
    ag.partner_mst_norm = mst_norm
    ag.agreement_status = body.agreement_status
    ag.contract_number = body.contract_number.strip()
    ag.contract_date = contract_date
    ag.agreed_term_days = int(body.agreed_term_days or 0)
    ag.agreed_due_date = agreed_due_date
    ag.doc_id = body.doc_id.strip()
    ag.note = body.note.strip()
    ag.updated_by = user.username
    db.commit()
    db.refresh(ag)

    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "accounting_agreement_upsert",
        f"purchase:{purchase_id}",
        f"status={ag.agreement_status} contract={ag.contract_number or '-'} days={ag.agreed_term_days}",
    )
    return {
        "purchase_id": ag.purchase_id,
        "partner_mst_norm": ag.partner_mst_norm,
        "agreement_status": ag.agreement_status,
        "contract_number": ag.contract_number,
        "contract_date": ag.contract_date,
        "agreed_term_days": ag.agreed_term_days,
        "agreed_due_date": ag.agreed_due_date,
        "doc_id": ag.doc_id,
        "note": ag.note,
        "updated_by": ag.updated_by,
    }


@router.delete("/accounting-assist/agreements/{purchase_id}")
def api_accounting_agreement_delete(
    purchase_id: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    ag = db.scalar(
        select(PurchasePaymentAgreement).where(PurchasePaymentAgreement.purchase_id == purchase_id)
    )
    if ag is None:
        raise HTTPException(status_code=404, detail="Chưa có thông tin thỏa thuận trả chậm cho hóa đơn này")
    db.delete(ag)
    db.commit()
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "accounting_agreement_delete",
        f"purchase:{purchase_id}",
    )
    return {"ok": True}


@router.get("/accounting-assist/payment-timing/export-excel")
def api_accounting_payment_timing_export(
    from_date: str = Query(""),
    to_date: str = Query(""),
    threshold_vnd: int = Query(accounting_assist.DEFAULT_NONCASH_THRESHOLD_VND, ge=1_000_000, le=50_000_000),
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    f_d = _validate_iso_date(from_date, "from_date")
    t_d = _validate_iso_date(to_date, "to_date")
    buf = accounting_assist.export_payment_timing_excel(
        db,
        from_date=f_d,
        to_date=t_d,
        threshold_vnd=threshold_vnd,
    )
    suffix = f"{f_d}_{t_d}" if (f_d and t_d) else "2026"
    filename = f"kiem-soat-tra-cham-5tr-{suffix}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": safe_content_disposition(filename)},
    )


async def _read_misa_uploads(files: list[UploadFile]) -> list[tuple[str, bytes]]:
    if not files:
        raise HTTPException(status_code=400, detail="Vui lòng chọn ít nhất 1 file Excel MISA (.xlsx)")
    if len(files) > 8:
        raise HTTPException(status_code=400, detail="Tối đa 8 file Excel MISA mỗi lần đối chiếu")
    loaded: list[tuple[str, bytes]] = []
    for f in files:
        fn = (f.filename or "misa.xlsx").strip()
        if not fn.lower().endswith(".xlsx"):
            raise HTTPException(status_code=400, detail=f"File {fn} phải có định dạng .xlsx")
        raw = await read_upload_limited(f, max_bytes=25 * 1024 * 1024)
        if not raw:
            raise HTTPException(status_code=400, detail=f"File {fn} rỗng")
        loaded.append((fn, raw))
    return loaded


@router.post("/accounting-assist/reconcile-misa")
async def api_accounting_reconcile_misa(
    files: list[UploadFile] = File(...),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    loaded = await _read_misa_uploads(files)
    try:
        res = accounting_assist.reconcile_misa_workbooks(db, loaded)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=error_detail("Không đọc được file Excel công nợ MISA", exc, "ksp.accounting_assist"),
        ) from exc
    res.pop("_finding_by_key", None)
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "accounting_misa_reconcile",
        f"{res['period_from']}..{res['period_to']}",
        f"files={len(loaded)} misa_errors={res['kpi']['misa_error_count']} cash={res['kpi']['cash_settled_count']}",
    )
    return res


@router.post("/accounting-assist/annotate-misa")
async def api_accounting_annotate_misa(
    files: list[UploadFile] = File(...),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    loaded = await _read_misa_uploads(files)
    try:
        payload, filename, media_type = accounting_assist.build_annotated_misa_package(db, loaded)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=error_detail("Lỗi tạo bộ Excel ghi chú gửi Kế toán", exc, "ksp.accounting_assist"),
        ) from exc
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "accounting_misa_annotate",
        filename,
        f"files={len(loaded)} bytes={len(payload)}",
    )
    import io as _io
    return StreamingResponse(
        _io.BytesIO(payload),
        media_type=media_type,
        headers={"Content-Disposition": safe_content_disposition(filename)},
    )


class FinancialRevenueNoteCreateBody(BaseModel):
    entry_date: str = Field(..., min_length=10, max_length=10)
    kind: Literal[
        "demand_interest",
        "term_deposit_interest",
        "fx_gain",
        "other_financial",
        "tx_note",
    ] = "other_financial"
    bank_code: str = Field(default="", max_length=20)
    account_number: str = Field(default="", max_length=80)
    deposit_account: str = Field(default="", max_length=80)
    bank_tx_id: int | None = None
    amount: int = 0
    include_in_total: bool = True
    title: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=2000)


class FinancialRevenueNoteUpdateBody(BaseModel):
    entry_date: str | None = Field(default=None, min_length=10, max_length=10)
    kind: Literal[
        "demand_interest",
        "term_deposit_interest",
        "fx_gain",
        "other_financial",
        "tx_note",
    ] | None = None
    bank_code: str | None = Field(default=None, max_length=20)
    account_number: str | None = Field(default=None, max_length=80)
    deposit_account: str | None = Field(default=None, max_length=80)
    bank_tx_id: int | None = None
    amount: int | None = None
    include_in_total: bool | None = None
    title: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=2000)


@router.get("/financial-revenue")
def api_partner_debt_financial_revenue(
    from_date: str = Query(""),
    to_date: str = Query(""),
    bank_code: str = Query(""),
    q: str = Query(""),
    _user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    f_d = _validate_iso_date(from_date, "from_date")
    t_d = _validate_iso_date(to_date, "to_date")
    return partner_debt.compute_financial_revenue(
        db,
        from_date=f_d,
        to_date=t_d,
        bank_code=bank_code,
        q=q,
    )


@router.post("/financial-revenue/notes")
def api_financial_revenue_note_create(
    body: FinancialRevenueNoteCreateBody,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    e_date = _validate_iso_date(body.entry_date, "entry_date")
    if not e_date:
        raise HTTPException(status_code=400, detail="Ngày ghi nhận không hợp lệ (YYYY-MM-DD)")
    if body.bank_tx_id is not None:
        if db.get(BankTransaction, body.bank_tx_id) is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy giao dịch ngân hàng liên kết")
    title = body.title.strip()
    note_txt = body.note.strip()
    if not title and not note_txt:
        raise HTTPException(status_code=400, detail="Vui lòng nhập tiêu đề hoặc nội dung ghi chú")
    row = FinancialRevenueNote(
        entry_date=e_date,
        kind=body.kind,
        bank_code=body.bank_code.strip().upper(),
        account_number=body.account_number.strip(),
        deposit_account=body.deposit_account.strip(),
        bank_tx_id=body.bank_tx_id,
        amount=int(body.amount or 0),
        include_in_total=bool(body.include_in_total),
        title=title,
        note=note_txt,
        created_by=user.username,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "financial_revenue_note_create",
        f"fin_note:{row.id}",
        f"{row.entry_date} {row.kind} amount={row.amount} include={row.include_in_total} {row.title[:80]}",
    )
    return partner_debt._serialize_financial_note(row)


@router.patch("/financial-revenue/notes/{note_id}")
def api_financial_revenue_note_update(
    note_id: int,
    body: FinancialRevenueNoteUpdateBody,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    row = db.get(FinancialRevenueNote, note_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy ghi chú doanh thu tài chính")
    if body.entry_date is not None:
        e_date = _validate_iso_date(body.entry_date, "entry_date")
        if not e_date:
            raise HTTPException(status_code=400, detail="Ngày ghi nhận không hợp lệ (YYYY-MM-DD)")
        row.entry_date = e_date
    if body.kind is not None:
        row.kind = body.kind
    if body.bank_code is not None:
        row.bank_code = body.bank_code.strip().upper()
    if body.account_number is not None:
        row.account_number = body.account_number.strip()
    if body.deposit_account is not None:
        row.deposit_account = body.deposit_account.strip()
    if body.bank_tx_id is not None:
        if body.bank_tx_id > 0 and db.get(BankTransaction, body.bank_tx_id) is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy giao dịch ngân hàng liên kết")
        row.bank_tx_id = body.bank_tx_id if body.bank_tx_id > 0 else None
    if body.amount is not None:
        row.amount = int(body.amount)
    if body.include_in_total is not None:
        row.include_in_total = bool(body.include_in_total)
    if body.title is not None:
        row.title = body.title.strip()
    if body.note is not None:
        row.note = body.note.strip()
    if not row.title and not row.note:
        raise HTTPException(status_code=400, detail="Tiêu đề và nội dung ghi chú không được cùng rỗng")
    db.commit()
    db.refresh(row)
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "financial_revenue_note_update",
        f"fin_note:{row.id}",
        f"{row.entry_date} {row.kind} amount={row.amount} include={row.include_in_total}",
    )
    return partner_debt._serialize_financial_note(row)


@router.delete("/financial-revenue/notes/{note_id}")
def api_financial_revenue_note_delete(
    note_id: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    row = db.get(FinancialRevenueNote, note_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy ghi chú doanh thu tài chính")
    summary = f"{row.entry_date} {row.kind} amount={row.amount} {row.title[:80]}"
    db.delete(row)
    db.commit()
    audit.record(
        db,
        user.username,
        user.role,
        user.ip,
        "financial_revenue_note_delete",
        f"fin_note:{note_id}",
        summary,
    )
    return {"ok": True}

