"""Nghiep vu theo doi va doi chieu cong no doi tac (TK 131 / TK 331) anh xa theo MST."""
from __future__ import annotations

import html
import io
import json
import logging
import re
import shutil
import subprocess
import tempfile
import unicodedata
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session
from weasyprint import HTML

from . import bank_parser, money, storage
from .config import Settings
from .db import (
    BankStatement,
    BankTransaction,
    Customer,
    DebtAllocation,
    DebtManualEntry,
    Document,
    FinancialRevenueNote,
    IhoadonInvoice,
    InvCustomsDecl,
    InvCustomsDriveDocument,
    InvCustomsDriveFolder,
    InvPurchase,
    InvSale,
    PartnerBankAlias,
    PartnerInternalSheet,
    PartnerOpeningBalance,
    PartnerProfile,
    PayrollEmployee,
    PayrollStatement,
    PieceworkContract,
)

logger = logging.getLogger(__name__)

INUT_MST = "4401053694"
TECHCOMBANK_MST = "0100230800"
VIETCOMBANK_MST_PREFIX = "0100112437"


def _is_bank_fee_mst(mst_norm: str) -> bool:
    return bool(mst_norm) and (mst_norm == TECHCOMBANK_MST or mst_norm.startswith(VIETCOMBANK_MST_PREFIX))
_TPL_DIR = Path(__file__).parent / "templates_bbbg"

_PDF_ENV = Environment(
    loader=FileSystemLoader(str(_TPL_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)
_PDF_ENV.filters["vnd"] = money.vnd

_LEGAL_STOPWORDS = (
    "cong ty co phan thuong mai va dich vu",
    "cong ty co phan thuong mai dich vu",
    "cong ty co phan dau tu phat trien cong nghe",
    "cong ty co phan dau tu va phat trien",
    "cong ty co phan ky thuat tu dong hoa",
    "cong ty tnhh thuong mai dich vu ky thuat",
    "cong ty tnhh thuong mai va dich vu",
    "cong ty tnhh thuong mai dich vu",
    "cty tnhh thuong mai dich vu",
    "cong ty tnhh tm dv",
    "cty tnhh tm dv",
    "cong ty tnhh tmdv",
    "cty tnhh tmdv",
    "cong ty tnhh thuong mai",
    "cong ty tnhh mot thanh vien",
    "cong ty tnhh mtv",
    "cong ty co phan",
    "cong ty cp",
    "cong ty tnhh",
    "cty co phan",
    "cty cp",
    "cty tnhh",
    "ho kinh doanh",
    "joint stock company",
    "company limited",
    "co ltd",
    "ctcp dtptcn",
    "ctcp kt tdh",
    "ctcp tm dv",
    "cty tmdv",
    "ctcp",
    "tnhh",
    "tmdv",
    "cty",
    "hkd",
    "jsc",
    "ltd",
)

# Alias an toan cao da kiem chung (chi seed neu MST ton tai trong partner_profiles)
_SAFE_SEED_ALIASES: list[tuple[str, str, str, str]] = [
    # (alias_type, alias_value_norm, mst_norm, alias_display)
    ("account", "14021809266869", "2800817718", "14021809266869 (TPC / Tân Thanh Phương)"),
    ("name", "tpc join stock company", "2800817718", "TPC JOIN STOCK COMPANY ."),
    ("keyword", "tan thanh phuong", "2800817718", "Tân Thanh Phương"),
    ("keyword", "ctcp kt tdh iot", "5500649200", "CTCP KT TDH IOT"),
    ("keyword", "ct iot", "5500649200", "CT IOT"),
    ("keyword", "tu dong hoa iot", "5500649200", "Tự động hóa IOT"),
    ("keyword", "cty bao toan", "0314360282", "Cty Bảo Toàn"),
    ("keyword", "bao toan", "0314360282", "Bảo Toàn"),
    ("keyword", "merap", "0101400572", "Merap Group"),
    ("keyword", "pymid", "0313610275", "PYMID"),
    ("keyword", "kn pickleball", "0319378237", "KN Pickleball"),
    ("keyword", "viet hung power", "2802975029", "Việt Hùng Power"),
    ("keyword", "khang linh elv", "4101672446", "Khang Linh ELV"),
    ("keyword", "fuji vn", "0801211700", "Fuji VN"),
    ("keyword", "takichi", "0107735021", "Takichi"),
    ("keyword", "vinaphe", "0111356361", "VinaPHE"),
    ("keyword", "pksg", "0319373768", "PKSG Sports"),
    ("keyword", "hoa duoc vn", "0100108945", "Hóa Dược VN"),
    ("keyword", "hoang duong", "0106457237", "Hoàng Dương"),
    ("keyword", "xuan cuong", "1402189685", "Xuân Cường"),
    ("keyword", "dtd", "0111353402", "ĐTĐ / DTD JSC"),
    ("keyword", "song long", "068088006912", "HKD Song Long"),
    ("keyword", "zenopcb", "0318774051", "ZenoPCB"),
    ("keyword", "zeno", "0318774051", "ZenoPCB"),
    ("keyword", "kadotech", "0109099420", "Kadotech"),
    ("keyword", "kado", "0109099420", "Kadotech"),
    ("keyword", "nextstep", "0319148473", "Nextstep"),
    ("keyword", "giao lo", "0311641951", "Giao Lộ"),
    ("keyword", "nolulu", "0317735028", "Nolulu"),
    ("keyword", "tomko", "0108570238", "Tomko"),
]

_REFUND_KEYWORDS = (
    "hoan lai so tien",
    "hoan lai tien thua",
    "chuyen khoan thua",
    "tra lai tien thua",
    "hoan tra tien thua",
)


def normalize_mst(value: str | None) -> str:
    return "".join(re.findall(r"\d", str(value or "")))


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    s = unicodedata.normalize("NFD", str(value).strip().lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.replace("đ", "d")
    s = re.sub(r"[^a-z0-9\s]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def strip_legal_prefix(name_norm: str) -> str:
    s = normalize_text(name_norm)
    for prefix in _LEGAL_STOPWORDS:
        s = re.sub(rf"(?<![a-z0-9]){re.escape(prefix)}(?![a-z0-9])", " ", s)
    return re.sub(r"\s+", " ", s).strip()


_CANON_ABBREV_RULES: tuple[tuple[str, str], ...] = (
    (r"\bctcp\b", "cong ty co phan"),
    (r"\bcty\b", "cong ty"),
    (r"^ct\b", "cong ty"),
    (r"\bcp\b", "co phan"),
    (r"\btmdv\b", "thuong mai dich vu"),
    (r"\btbi\b", "thiet bi"),
    (r"\bvn\b", "viet nam"),
    (r"\bqc\b", "quang cao"),
    (r"\bsx\b", "san xuat"),
    (r"\bxd\b", "xay dung"),
    (r"\bvt\b", "vien thong"),
    (r"\bkt\b", "ky thuat"),
    (r"\bdt\b", "dau tu"),
    (r"\bpt\b", "phat trien"),
    (r"\bcn\b", "cong nghe"),
    (r"\btdh\b", "tu dong hoa"),
    (r"\bmtv\b", "mot thanh vien"),
    (r"\bhkd\b", "ho kinh doanh"),
    (r"\btm\b", "thuong mai"),
    (r"\bdv\b", "dich vu"),
    (r"\bdich vu th\b", "dich vu tin hoc"),
)

_GENERIC_MATCH_STOPWORDS: frozenset[str] = frozenset({
    "cong", "ty", "cty", "ct", "co", "phan", "cp", "ctcp", "tnhh", "tm", "dv", "tmdv",
    "thuong", "mai", "dich", "vu", "va", "viet", "nam", "vn", "company", "limited", "ltd",
    "jsc", "international", "service", "trading", "development", "group", "tech", "technology",
    "nghe", "dau", "tu", "phat", "trien", "ky", "thuat", "san", "xuat", "xay", "dung",
    "chuyen", "khoan", "tien", "thanh", "toan", "mua", "hang", "ban", "inut", "cho", "cua",
    "don", "hd", "hoa", "so", "ngay", "thang", "theo", "hop", "dong", "bo", "the", "qua",
    "tai", "and", "for", "the", "of", "in",
})


def canonicalize_company_name(text: str | None) -> tuple[str, str]:
    """Chuan hoa ten doanh nghiep khong dau va mo rong viet tat ngan hang (CP, TMDV, TBI, VN, &amp;)."""
    raw = html.unescape(text or "")
    if not raw.strip():
        return "", ""
    # Collapse single-letter tight ampersands like T&T -> TT, then expand remaining '&' -> ' va '
    pre = re.sub(r"\b([A-Za-z])&([A-Za-z])\b", r"\1\2", raw)
    pre = pre.replace("&", " va ")
    s = normalize_text(pre)
    for pat, repl in _CANON_ABBREV_RULES:
        s = re.sub(pat, repl, s)
    canon = re.sub(r"\s+", " ", s).strip()
    canon_nova = re.sub(r"\s+", " ", re.sub(r"\bva\b", "", canon)).strip()
    return canon, canon_nova


def _extract_distinctive_tokens(text: str | None) -> set[str]:
    raw = html.unescape(text or "")
    pre = re.sub(r"\b([A-Za-z])&([A-Za-z])\b", r"\1\2", raw)
    norm = normalize_text(pre)
    return {t for t in norm.split() if len(t) >= 2 and t not in _GENERIC_MATCH_STOPWORDS}


def _format_date_vn(iso_date: str) -> str:
    if len(iso_date) >= 10 and iso_date[4] == "-" and iso_date[7] == "-":
        return f"{iso_date[8:10]}/{iso_date[5:7]}/{iso_date[0:4]}"
    return iso_date


def _word_match(haystack: str, needle: str) -> bool:
    if not haystack or not needle:
        return False
    return re.search(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])", haystack) is not None


def _is_valid_sale_invoice(row: IhoadonInvoice) -> bool:
    if not row.buyer_tax_code_norm:
        return False
    if row.status != "DA_XUAT":
        return False
    if (row.adjustment_type or "").strip() in {"2", "7"}:
        return False
    if (row.invoice_date or "").startswith("2024") and str(row.invoice_number) == "15" and row.invoice_series == "C24TPK":
        return False
    return True


def _is_valid_purchase_invoice(row: InvPurchase) -> bool:
    if not normalize_mst(row.mst_ban):
        return False
    if (row.status or "").lower() == "void":
        return False
    if row.dup_of is not None:
        return False
    return True


def sync_partner_profiles(db: Session) -> dict[str, int]:
    """Dong bo danh muc PartnerProfile theo MST tu customers, ihoadon_invoices, inv_purchase_invoices."""
    existing = {p.mst_norm: p for p in db.scalars(select(PartnerProfile))}
    customers_by_mst: dict[str, Customer] = {}
    for c in db.scalars(select(Customer).order_by(Customer.id.asc())):
        m = normalize_mst(c.tax_code)
        if m and m != INUT_MST and m not in customers_by_mst:
            customers_by_mst[m] = c

    aggregated: dict[str, dict[str, Any]] = {}

    def _touch(mst_raw: str, name: str, is_cust: bool = False, is_supp: bool = False) -> None:
        m = normalize_mst(mst_raw)
        if not m or m == INUT_MST:
            return
        entry = aggregated.setdefault(
            m,
            {
                "mst_display": (mst_raw or m).strip(),
                "name": "",
                "customer_id": None,
                "is_customer": False,
                "is_supplier": False,
            },
        )
        if "-" in str(mst_raw or "") and "-" not in entry["mst_display"]:
            entry["mst_display"] = str(mst_raw).strip()
        if is_cust:
            entry["is_customer"] = True
        if is_supp:
            entry["is_supplier"] = True
        nm = (name or "").strip()
        if nm and (not entry["name"] or len(nm) > len(entry["name"])):
            entry["name"] = nm

    for m, c in customers_by_mst.items():
        _touch(c.tax_code or m, c.name, is_cust=True)
        aggregated[m]["customer_id"] = c.id
        aggregated[m]["name"] = c.name.strip() or aggregated[m]["name"]

    for inv in db.scalars(select(IhoadonInvoice)):
        if _is_valid_sale_invoice(inv):
            _touch(inv.buyer_tax_code or inv.buyer_tax_code_norm, inv.buyer_name, is_cust=True)

    for pinv in db.scalars(select(InvPurchase)):
        if _is_valid_purchase_invoice(pinv):
            _touch(pinv.mst_ban, pinv.ten_ban, is_supp=True)

    created = 0
    updated = 0
    for m, info in aggregated.items():
        prof = existing.get(m)
        if prof is None:
            prof = PartnerProfile(
                mst_norm=m,
                mst_display=info["mst_display"],
                name=info["name"] or m,
                short_name=strip_legal_prefix(info["name"]).upper()[:140],
                customer_id=info["customer_id"],
                is_customer=bool(info["is_customer"]),
                is_supplier=bool(info["is_supplier"]),
            )
            db.add(prof)
            existing[m] = prof
            created += 1
        else:
            changed = False
            if info["customer_id"] and prof.customer_id != info["customer_id"]:
                prof.customer_id = info["customer_id"]
                changed = True
            if info["is_customer"] and not prof.is_customer:
                prof.is_customer = True
                changed = True
            if info["is_supplier"] and not prof.is_supplier:
                prof.is_supplier = True
                changed = True
            if info["name"] and not prof.name:
                prof.name = info["name"]
                changed = True
            if changed:
                updated += 1

    db.flush()
    ensure_seed_aliases(db, set(existing.keys()))
    db.commit()
    return {"total": len(existing), "created": created, "updated": updated}


def ensure_seed_aliases(db: Session, existing_msts: set[str] | None = None) -> int:
    if existing_msts is None:
        existing_msts = set(db.scalars(select(PartnerProfile.mst_norm)))
    existing_keys = {
        (a.alias_type, a.alias_value_norm) for a in db.scalars(select(PartnerBankAlias))
    }
    added = 0
    for atype, aval, mst, display in _SAFE_SEED_ALIASES:
        if mst not in existing_msts:
            continue
        key = (atype, aval)
        if key in existing_keys:
            continue
        db.add(
            PartnerBankAlias(
                alias_type=atype,
                alias_value_norm=aval,
                alias_display=display,
                partner_mst_norm=mst,
                source="seed",
            )
        )
        existing_keys.add(key)
        added += 1
    if added:
        db.flush()
    return added


def _piecework_code_token(contract_code: str) -> str:
    prefix = (contract_code or "").split("/")[0]
    tok = re.sub(r"[^a-z0-9]", "", normalize_text(prefix))
    if len(tok) >= 6:
        return tok
    return re.sub(r"[^a-z0-9]", "", normalize_text(contract_code))


def _parse_card_tx_meta(tx: BankTransaction) -> dict[str, Any]:
    """Trich xuat so the, kenh POS/Internet, merchant, APPCODE, ARN, TID tu mo ta giao dich the."""
    raw = (tx.description or "").strip()
    desc_norm = normalize_text(raw)

    card_mask = ""
    m_card = re.search(r"(?:so\s*the\s*)?(\d{6})[\.\*xX\s]+(\d{2}\s*\d{2})", raw, re.IGNORECASE)
    if m_card:
        tail4 = re.sub(r"\s+", "", m_card.group(2))
        card_mask = f"{m_card.group(1)}...{tail4}"

    if "gd the qua pos" in desc_norm:
        channel = "pos"
    elif "gd the tren internet" in desc_norm:
        channel = "internet"
    elif "gd credit rev" in desc_norm or "credit/rev" in raw.lower():
        channel = "refund"
    else:
        channel = "card"

    merchant_raw = ""
    m_merch = re.search(r"\bTAI\s+(.+?)(?:\s+APPCODE\b|\s+TID\b|\s+SO\s+THE\b|$)", raw, re.IGNORECASE)
    if m_merch:
        merchant_raw = m_merch.group(1).strip()

    merch_norm = normalize_text(merchant_raw)
    if "shopee" in merch_norm or "tai shopee" in desc_norm:
        merchant_name = "Shopee"
        merchant_key = "shopee"
    elif "alibaba" in merch_norm or "alibaba" in desc_norm:
        merchant_name = "Alibaba.com"
        merchant_key = "alibaba"
    else:
        cleaned = re.sub(r"\s+(?:\d{6,}|VN|US|SG|LU|UK)\b.*$", "", merchant_raw, flags=re.IGNORECASE).strip()
        merchant_name = cleaned or merchant_raw or "Thẻ doanh nghiệp"
        merchant_key = re.sub(r"[^a-z0-9]+", "", normalize_text(merchant_name))[:32] or "card"

    m_app = re.search(r"\b(?:APPCODE|APP:)\s*([A-Z0-9]+)", raw, re.IGNORECASE)
    app_code = m_app.group(1).upper() if m_app else ""

    m_arn = re.search(r"\bARN:\s*([0-9\s]+?)(?:\s+TAI\b|\s+SO\s+THE\b|$)", raw, re.IGNORECASE)
    arn = re.sub(r"\s+", "", m_arn.group(1)) if m_arn else ""

    m_tid = re.search(r"\bTID\s+([A-Z0-9]+)", raw, re.IGNORECASE)
    tid = m_tid.group(1).upper() if m_tid else ""

    m_dt = re.search(r"\bNGAY\s+(\d{2})/(\d{2})/(\d{4})", raw, re.IGNORECASE)
    actual_date = f"{m_dt.group(3)}-{m_dt.group(2)}-{m_dt.group(1)}" if m_dt else ""

    return {
        "card_mask": card_mask,
        "channel": channel,
        "merchant_raw": merchant_raw,
        "merchant_name": merchant_name,
        "merchant_key": merchant_key,
        "app_code": app_code,
        "arn": arn,
        "tid": tid,
        "actual_date": actual_date,
    }


def _parse_fx_num(token: str) -> float:
    clean = (token or "").strip().replace(" ", "")
    if not clean:
        return 0.0
    if "," in clean and "." in clean:
        clean = clean.replace(",", "")
    elif "," in clean:
        parts = clean.split(",")
        clean = "".join(parts) if len(parts[-1]) == 3 else clean.replace(",", ".")
    try:
        return float(clean)
    except ValueError:
        return 0.0


def _parse_fx_wire_meta(tx: BankTransaction) -> dict[str, Any]:
    """Nhan dien va trich xuat lenh chuyen tien ngoai te (TT / USD) thanh toan to khai nhap khau."""
    raw = (tx.description or "").strip()
    desc_norm = normalize_text(raw)
    acct_norm = re.sub(r"\s+", "", tx.counterparty_account or "")

    is_fx_wire = tx.debit_amount > 0 and (
        bool(re.search(r"\bso\s+tien\s+mua\s+[\d.,]+\s*(usd|eur|cny|jpy|sgd)\b", desc_norm))
        or (acct_norm == "19040068677011" and "payment" in desc_norm)
        or ("commercial invoice" in desc_norm and "ty gia" in desc_norm)
    )
    if not is_fx_wire:
        return {
            "is_fx_wire": False,
            "fx_ref": "",
            "fx_rate": 0.0,
            "fx_amount": 0.0,
            "currency": "",
            "invoice_ref": "",
        }

    m_fx_ref = re.search(r"\b(OT[A-Z0-9]{10,})\b", raw, re.IGNORECASE)
    fx_ref = m_fx_ref.group(1).upper() if m_fx_ref else ""

    m_rate = re.search(r"\bty\s+gia\s+([\d.,]+)", desc_norm)
    fx_rate = _parse_fx_num(m_rate.group(1)) if m_rate else 0.0

    m_amt = re.search(r"\bso\s+tien\s+mua\s+([\d.,]+)\s*(usd|eur|cny|jpy|sgd)\b", desc_norm)
    fx_amount = _parse_fx_num(m_amt.group(1)) if m_amt else 0.0
    currency = m_amt.group(2).upper() if m_amt else "USD"

    invoice_ref = ""
    for pat in (
        r"\bCOMMERCIAL\s+INVOICE\s*(?:NO\.?\s*)?(?:[A-Z0-9]+/[A-Z0-9]+/)?([A-Z0-9][A-Z0-9_-]{4,})\b",
        r"\b(PI-[A-Z0-9-]{4,})\b",
        r"\bPI\s+(?:NO\.?\s*)?([A-Z0-9][A-Z0-9/_-]{4,})\b",
        r"\b(26NNH\d+|[A-Z]{2,4}\d{6,}[A-Z0-9]*)\b",
    ):
        m_inv = re.search(pat, raw, re.IGNORECASE)
        if m_inv:
            invoice_ref = m_inv.group(1).strip().upper()
            break

    return {
        "is_fx_wire": True,
        "fx_ref": fx_ref,
        "fx_rate": fx_rate,
        "fx_amount": fx_amount,
        "currency": currency,
        "invoice_ref": invoice_ref,
    }


def _classify_non_partner(
    tx: BankTransaction,
    piecework_contracts: list[PieceworkContract] | None = None,
    bounced_wire_refs: dict[str, tuple[int, str]] | None = None,
    mistaken_credit_ids: dict[int, str] | None = None,
) -> tuple[str, str] | None:
    """Tra ve (category, reason) neu la giao dich noi bo/ngan hang/luong/HD khoan/the/thue."""
    ref = (tx.reference_number or "").upper()
    acct_norm = re.sub(r"\s+", "", tx.counterparty_account or "")
    name_norm = normalize_text(tx.counterparty_name)
    desc_norm = normalize_text(tx.description)
    desc_nospace = re.sub(r"\s+", "", desc_norm)
    combined = f"{name_norm} {desc_norm}".strip()

    if tx.credit_amount == 0 and tx.debit_amount == 0 and (tx.fee_amount > 0 or tx.vat_amount > 0):
        return "bank_fee", "Phí / VAT ngân hàng"
    if "thu phi qltk" in combined or "thu phi duy tri dich vu" in combined:
        return "bank_fee", "Phí quản lý tài khoản ngân hàng"
    if "tra lai so du" in combined or "interest payment" in combined:
        return "bank_interest", "Lãi tiền gửi ngân hàng"
    if (
        ref.startswith("AZ-")
        or "tat toan tien gui" in combined
        or "mo moi tien gui" in combined
        or "gui tiet kiem" in combined
        or "tiet kiem online" in combined
        or "lap du phong" in combined
        or "lap quy du phong" in combined
        or "save an toan" in combined
        or desc_norm.startswith("ok 149011")
    ):
        return "term_deposit", "Tiền gửi có kỳ hạn / Quỹ dự phòng"

    # Failed outbound wire transfers and their exact return credits (HOAN TRA LCC / LENH GOC)
    if tx.credit_amount > 0 and ("hoan tra lcc" in combined or "hoan tra lenh goc" in combined):
        return "internal_transfer", "Hoàn trả lệnh chuyển khoản gốc bị từ chối"
    if (
        tx.debit_amount > 0
        and bounced_wire_refs
        and ref in bounced_wire_refs
        and bounced_wire_refs[ref][0] == tx.debit_amount
    ):
        return "internal_transfer", f"Lệnh CK gốc bị hoàn trả (đối ứng {bounced_wire_refs[ref][1]})"

    if tx.credit_amount > 0 and mistaken_credit_ids and tx.id in mistaken_credit_ids:
        return "internal_transfer", f"Khoản chuyển nhầm vào TK đã hoàn trả (đối ứng {mistaken_credit_ids[tx.id]})"

    if (
        "nttq+" in (tx.description or "").lower()
        or "ntdt+" in (tx.description or "").lower()
        or "hqdt+" in (tx.description or "").lower()
        or "kho bac nha nuoc" in combined
        or "thue co so" in combined
        or "bao hiem xa hoi" in combined
        or "bhxh" in combined
        or "lien doan lao dong" in combined
        or "quy phong chong thien tai" in combined
        or "quy pctt" in combined
        or "phong ke toan nha nuoc" in combined
    ):
        return "tax_customs", "Nộp thuế / Hải quan / BHXH / Công đoàn / Quỹ"

    # Corporate card POS / Internet charges and matching card refunds (checked BEFORE partner keyword matching)
    if tx.credit_amount > 0 and (
        "gd credit rev" in combined
        or "credit/rev" in (tx.description or "").lower()
        or ("hoan tien" in desc_norm and "so the" in desc_norm)
    ):
        meta = _parse_card_tx_meta(tx)
        suffix = f" ({meta['card_mask']})" if meta["card_mask"] else ""
        return "card_refund", f"Hoàn tiền giao dịch thẻ {meta['merchant_name']}{suffix}"

    if tx.debit_amount > 0 and (
        "gd the qua pos" in desc_norm
        or "gd the tren internet" in desc_norm
        or (
            "so the " in desc_norm
            and (
                "appcode" in desc_norm
                or "tid " in desc_norm
                or acct_norm.startswith("VND150020027")
            )
        )
    ):
        meta = _parse_card_tx_meta(tx)
        ch_lbl = "POS" if meta["channel"] == "pos" else ("Internet" if meta["channel"] == "internet" else "Thẻ")
        suffix = f" ({meta['card_mask']})" if meta["card_mask"] else ""
        return "card_payment", f"Chi tiêu thẻ qua {ch_lbl} tại {meta['merchant_name']}{suffix}"

    # Foreign currency import TT wires (USD/EUR -> Overseas suppliers for Customs declarations)
    fx_meta = _parse_fx_wire_meta(tx)
    if fx_meta["is_fx_wire"]:
        parts = ["Thanh toán NK"]
        if fx_meta["fx_amount"] > 0:
            parts.append(f"{fx_meta['fx_amount']:g} {fx_meta['currency']}")
        if fx_meta["invoice_ref"]:
            parts.append(f"· {fx_meta['invoice_ref']}")
        return "import_payment", " ".join(parts) if len(parts) > 1 else "Thanh toán nhập khẩu ngoại tệ (TT)"

    # Check salary refund / payout FIRST so seed piecework contractors sharing staff bank accounts never hijack payroll
    if (
        tx.credit_amount > 0
        and ("chuyen khoan nham" in combined or "nham so tie" in combined or "nham so tien" in combined)
        and ("luong" in combined or "tienluong" in desc_nospace)
    ):
        return "payroll_refund", "Hoàn trả lương chuyển nhầm (TK 334)"
    if (
        tx.debit_amount > 0
        and any(
            k in combined
            for k in (
                "chuyen khoan luong",
                "chuyen khoan tien luong",
                "luong thuong",
                "tra luong",
                "thanh toan luong",
                "chi luong",
                "thuong kqkd",
                "thuong tet",
                "chi thuong",
            )
        )
        and "chuyen khoan nham" not in combined
    ):
        return "payroll", "Chi lương / Thưởng HĐLĐ (TK 334)"

    # Piecework AP (exclude mua_ban_ca_nhan customer sales) and Personal Sales AR credits
    if tx.debit_amount > 0:
        for c in piecework_contracts or ():
            if (c.status or "").lower() == "cancelled":
                continue
            if (c.contract_type or "").lower() == "mua_ban_ca_nhan":
                continue
            w_norm = normalize_text(c.worker_name)
            if not w_norm or w_norm == "test":
                continue
            code_tok = _piecework_code_token(c.contract_code)
            w_acct = re.sub(r"\s+", "", c.worker_bank_account or "")
            c_net = int(round(c.net_amount or 0))
            if len(code_tok) >= 6 and code_tok in desc_nospace:
                return "piecework", f"Thanh toán HĐGK {c.contract_code} ({c.worker_name})"
            name_hit = len(w_norm) >= 5 and (_word_match(name_norm, w_norm) or _word_match(desc_norm, w_norm))
            acct_hit = bool(w_acct and len(w_acct) >= 6 and acct_norm == w_acct)
            amt_hit = c_net > 0 and tx.debit_amount == c_net
            if name_hit and (acct_hit or amt_hit):
                return "piecework", f"Thanh toán HĐGK {c.contract_code} ({c.worker_name})"
        if any(
            k in desc_norm
            for k in (
                "hdgk",
                "hop dong khoan",
                "hop dong giao khoan",
                "giao khoan",
                "thanh toan khoan",
                "hop dong thoi vu",
            )
        ):
            return "piecework", "Thanh toán Hợp đồng giao khoán / cá nhân"

    if tx.credit_amount > 0:
        for c in piecework_contracts or ():
            if (c.status or "").lower() == "cancelled":
                continue
            if (c.contract_type or "").lower() != "mua_ban_ca_nhan":
                continue
            w_norm = normalize_text(c.worker_name)
            if not w_norm or w_norm == "test":
                continue
            code_tok = _piecework_code_token(c.contract_code)
            w_acct = re.sub(r"\s+", "", c.worker_bank_account or "")
            c_net = int(round(c.net_amount or 0))
            if len(code_tok) >= 6 and code_tok in desc_nospace:
                return "personal_sale_ar", f"Thu tiền HĐ Mua bán cá nhân {c.contract_code} ({c.worker_name})"
            name_hit = len(w_norm) >= 5 and (_word_match(name_norm, w_norm) or _word_match(desc_norm, w_norm))
            acct_hit = bool(w_acct and len(w_acct) >= 6 and acct_norm == w_acct)
            amt_hit = c_net > 0 and tx.credit_amount == c_net
            if name_hit and (acct_hit or amt_hit):
                return "personal_sale_ar", f"Thu tiền HĐ Mua bán cá nhân {c.contract_code} ({c.worker_name})"

    if (
        "giam doc nop tien" in combined
        or "chuyen khoan noi bo" in combined
        or "tam ung kinh phi" in combined
        or "hoan tra lai tam ung" in combined
        or "rut tien tu tai khoan" in combined
        or "tra tien chuyen nham" in combined
        or "chuyen lai tien luong vi chuyen khoan nham" in combined
        or "hoan tra giao dich chuyen khoan nham" in combined
        or (tx.credit_amount > 0 and acct_norm == "19036539311013" and "ngo huynh ngoc khanh" in name_norm)
        or ("inut technology development" in name_norm and "payment" not in desc_norm)
    ):
        return "internal_transfer", "Giao dịch nội bộ / Giám đốc nộp / Chuyển nhầm"
    return None


def _match_invoice_ref_mst(
    db: Session, tx: BankTransaction, sale_by_num: dict[str, list[IhoadonInvoice]], purch_by_num: dict[str, list[InvPurchase]]
) -> tuple[str, str] | None:
    m = re.search(r"(?:hd|hoa don)\s*(?:so\s*)?0*(\d{1,6})", normalize_text(tx.description))
    if not m:
        return None
    inv_no = str(int(m.group(1)))
    if tx.credit_amount > 0:
        cands = sale_by_num.get(inv_no, [])
        exact_amt = [c for c in cands if int(round(c.total_payment or 0)) == tx.credit_amount and c.buyer_tax_code_norm]
        if len({c.buyer_tax_code_norm for c in exact_amt}) == 1:
            return exact_amt[0].buyer_tax_code_norm, f"Khớp số HĐ #{inv_no} & số tiền"
        # Near date within 60 days and single candidate
        near = [
            c for c in cands
            if c.buyer_tax_code_norm and c.invoice_date and abs((date.fromisoformat(tx.txn_date) - date.fromisoformat(c.invoice_date)).days) <= 60
        ]
        if len({c.buyer_tax_code_norm for c in near}) == 1:
            return near[0].buyer_tax_code_norm, f"Khớp số HĐ #{inv_no} trong 60 ngày"
    elif tx.debit_amount > 0:
        cands = purch_by_num.get(inv_no, [])
        exact_amt = [c for c in cands if int(round(c.tong_tien or 0)) == tx.debit_amount]
        msts = {normalize_mst(c.mst_ban) for c in exact_amt if normalize_mst(c.mst_ban)}
        if len(msts) == 1:
            return next(iter(msts)), f"Khớp số HĐ mua #{inv_no} & số tiền"
    return None


def _match_invoice_amount_date_mst(
    tx: BankTransaction,
    profiles: dict[str, PartnerProfile],
    valid_sales: list[IhoadonInvoice],
    valid_purchs: list[InvPurchase],
) -> tuple[str, str] | None:
    """Khop doi tac nho so tien & ngay hoa don (±3 ngay) kem trung tu khoa thuong hieu/ten rieng."""
    try:
        tx_dt = date.fromisoformat(tx.txn_date)
    except ValueError:
        return None

    cp_tokens = _extract_distinctive_tokens(tx.counterparty_name)
    tx_tokens = cp_tokens if cp_tokens else _extract_distinctive_tokens(f"{tx.counterparty_name} {tx.description}")
    if not tx_tokens:
        return None

    matched_hits: list[tuple[str, str, str]] = []
    if tx.debit_amount > 0:
        amt = int(tx.debit_amount)
        for p in valid_purchs:
            if int(round(p.tong_tien or 0)) != amt or not p.ngay:
                continue
            mst = normalize_mst(p.mst_ban)
            if not mst or mst not in profiles:
                continue
            try:
                inv_dt = date.fromisoformat(p.ngay)
            except ValueError:
                continue
            if abs((tx_dt - inv_dt).days) > 3:
                continue
            prof_tokens = _extract_distinctive_tokens(profiles[mst].name)
            if prof_tokens & tx_tokens:
                matched_hits.append((mst, str(p.so_hd or ""), p.ngay))
    elif tx.credit_amount > 0:
        amt = int(tx.credit_amount)
        for s in valid_sales:
            if int(round(s.total_payment or 0)) != amt or not s.invoice_date:
                continue
            mst = s.buyer_tax_code_norm or ""
            if not mst or mst not in profiles:
                continue
            try:
                inv_dt = date.fromisoformat(s.invoice_date)
            except ValueError:
                continue
            if abs((tx_dt - inv_dt).days) > 3:
                continue
            prof_tokens = _extract_distinctive_tokens(profiles[mst].name)
            if prof_tokens & tx_tokens:
                matched_hits.append((mst, str(s.invoice_number or ""), s.invoice_date))

    unique_msts = {h[0] for h in matched_hits}
    if len(unique_msts) == 1:
        mst, inv_no, inv_dt_str = matched_hits[0]
        return mst, f"Khớp HĐ #{inv_no} ({_format_date_vn(inv_dt_str)}) & số tiền"
    return None


def _resolve_partner_category(tx: BankTransaction, profile: PartnerProfile | None) -> str:
    desc_norm = normalize_text(tx.description)
    is_cust = profile.is_customer if profile else False
    is_supp = profile.is_supplier if profile else False
    if tx.credit_amount > 0:
        if is_cust:
            return "partner_ar"
        if is_supp:
            return "partner_refund_in"
        return "partner_ar"
    if tx.debit_amount > 0:
        if is_cust and any(k in desc_norm for k in _REFUND_KEYWORDS):
            return "partner_refund_out"
        if is_cust and not is_supp and "hoan" in desc_norm:
            return "partner_refund_out"
        return "partner_ap"
    return "bank_fee"


def classify_and_map_transactions(db: Session, force_rematch: bool = False) -> dict[str, int]:
    """Phan loai va anh xa giao dich ngan hang vao MST doi tac (khong ghi de manual)."""
    sync_partner_profiles(db)
    profiles = {p.mst_norm: p for p in db.scalars(select(PartnerProfile))}
    aliases = list(db.scalars(select(PartnerBankAlias)))
    acct_aliases = {a.alias_value_norm: a.partner_mst_norm for a in aliases if a.alias_type == "account"}
    name_aliases = {a.alias_value_norm: a.partner_mst_norm for a in aliases if a.alias_type == "name"}
    kw_aliases = sorted(
        [(a.alias_value_norm, a.partner_mst_norm) for a in aliases if a.alias_type == "keyword"],
        key=lambda x: len(x[0]),
        reverse=True,
    )

    # Precompute full normalized name, core name, and canonical expanded name across all profiles
    profile_norms: list[tuple[str, str, str]] = []
    profile_canons: list[tuple[str, str, str]] = []
    canon_by_exact: dict[str, list[str]] = {}
    canon_nova_by_exact: dict[str, list[str]] = {}
    for mst, p in profiles.items():
        full_n = normalize_text(p.name)
        core_n = strip_legal_prefix(p.name)
        profile_norms.append((mst, full_n, core_n))
        canon, canon_nova = canonicalize_company_name(p.name)
        if canon:
            canon_by_exact.setdefault(canon, []).append(mst)
        if canon_nova:
            canon_nova_by_exact.setdefault(canon_nova, []).append(mst)
        profile_canons.append((mst, canon, canon_nova))
    profile_norms.sort(key=lambda x: len(x[2]), reverse=True)

    valid_sales: list[IhoadonInvoice] = []
    sale_by_num: dict[str, list[IhoadonInvoice]] = {}
    for s in db.scalars(select(IhoadonInvoice)):
        if _is_valid_sale_invoice(s):
            valid_sales.append(s)
            if s.invoice_number:
                sale_by_num.setdefault(str(int(s.invoice_number)) if s.invoice_number.isdigit() else s.invoice_number.strip(), []).append(s)

    valid_purchs: list[InvPurchase] = []
    purch_by_num: dict[str, list[InvPurchase]] = {}
    for p in db.scalars(select(InvPurchase)):
        if _is_valid_purchase_invoice(p):
            valid_purchs.append(p)
            if p.so_hd:
                key = str(int(p.so_hd)) if p.so_hd.isdigit() else p.so_hd.strip()
                purch_by_num.setdefault(key, []).append(p)

    piecework_contracts = [
        c
        for c in db.scalars(select(PieceworkContract).order_by(PieceworkContract.id.asc()))
        if (c.status or "").lower() != "cancelled" and normalize_text(c.worker_name) != "test"
    ]

    all_txs = list(db.scalars(select(BankTransaction)))
    bounced_wire_refs: dict[str, tuple[int, str]] = {}
    for row in all_txs:
        if row.credit_amount <= 0:
            continue
        comb = normalize_text(f"{row.counterparty_name} {row.description}")
        if "hoan tra lcc" in comb or "hoan tra lenh goc" in comb:
            own_ref = (row.reference_number or "").upper()
            for orig_ref in re.findall(r"\b(FT[A-Z0-9]{10,})\b", (row.description or "").upper()):
                if orig_ref != own_ref:
                    bounced_wire_refs[orig_ref] = (int(row.credit_amount), own_ref)

    # Pair inbound mistaken transfers against outbound "hoan tra ... chuyen khoan nham" refunds
    mistaken_credit_ids: dict[int, str] = {}
    for rd in all_txs:
        if rd.debit_amount <= 0:
            continue
        rd_desc = normalize_text(rd.description)
        if "hoan tra giao dich chuyen khoan nham" not in rd_desc and "tra tien chuyen nham" not in rd_desc:
            continue
        try:
            rd_dt = date.fromisoformat(rd.txn_date)
        except ValueError:
            continue
        rd_amt = int(rd.debit_amount)
        rd_acct = re.sub(r"\s+", "", rd.counterparty_account or "")
        rd_cp_raw = (rd.counterparty_name or "").upper()
        rd_tokens = _extract_distinctive_tokens(rd.counterparty_name)
        rd_ref = rd.reference_number or f"#{rd.id}"

        tier1_hits: list[BankTransaction] = []
        tier1b_hits: list[BankTransaction] = []
        tier2_hits: list[BankTransaction] = []
        for cr in all_txs:
            if cr.credit_amount != rd_amt or cr.id in mistaken_credit_ids:
                continue
            if cr.mapping_source == "manual" and not force_rematch:
                continue
            try:
                cr_dt = date.fromisoformat(cr.txn_date)
            except ValueError:
                continue
            days = (rd_dt - cr_dt).days
            if days < 0 or days > 3:
                continue
            cr_acct = re.sub(r"\s+", "", cr.counterparty_account or "")
            if cr_acct and len(cr_acct) >= 6 and (cr_acct == rd_acct or cr_acct in rd_cp_raw):
                tier1_hits.append(cr)
            elif rd_tokens and (_extract_distinctive_tokens(cr.counterparty_name) & rd_tokens):
                tier1b_hits.append(cr)
            elif days == 0 and not (cr.counterparty_name or "").strip():
                tier2_hits.append(cr)

        if len(tier1_hits) == 1:
            mistaken_credit_ids[tier1_hits[0].id] = rd_ref
        elif not tier1_hits and len(tier1b_hits) == 1:
            mistaken_credit_ids[tier1b_hits[0].id] = rd_ref
        elif not tier1_hits and not tier1b_hits and len(tier2_hits) == 1:
            mistaken_credit_ids[tier2_hits[0].id] = rd_ref

    stats = {"processed": 0, "mapped": 0, "non_partner": 0, "unmapped": 0, "skipped_manual": 0}
    for tx in all_txs:
        if tx.mapping_source == "manual" and not force_rematch:
            stats["skipped_manual"] += 1
            continue
        stats["processed"] += 1

        non_p = _classify_non_partner(
            tx,
            piecework_contracts,
            bounced_wire_refs=bounced_wire_refs,
            mistaken_credit_ids=mistaken_credit_ids,
        )
        if non_p is not None:
            tx.category, tx.mapping_reason = non_p
            tx.partner_mst_norm = ""
            tx.mapping_source = "system_rule"
            tx.mapping_confidence = 1.0
            stats["non_partner"] += 1
            continue

        acct_norm = re.sub(r"\s+", "", tx.counterparty_account or "")
        cp_name_norm = normalize_text(tx.counterparty_name)
        desc_norm = normalize_text(tx.description)

        matched_mst = ""
        src = "unmapped"
        conf = 0.0
        reason = ""

        # 1. Exact bank account alias
        if acct_norm and acct_norm in acct_aliases:
            matched_mst = acct_aliases[acct_norm]
            src, conf, reason = "account_alias", 1.0, f"Khớp STK {acct_norm}"

        # 2. Exact counterparty name alias
        if not matched_mst and cp_name_norm and cp_name_norm in name_aliases:
            matched_mst = name_aliases[cp_name_norm]
            src, conf, reason = "name_alias", 0.98, f"Khớp tên TK '{tx.counterparty_name}'"

        # 3. Keyword alias on counterparty_name first (prevents description cross-mention hijack like Zenopcb)
        if not matched_mst and cp_name_norm:
            for kw, mst in kw_aliases:
                if _word_match(cp_name_norm, kw):
                    matched_mst = mst
                    src, conf, reason = "name_alias", 0.95, f"Khớp từ khóa tên TK '{kw}'"
                    break

        # 4A. Canonical Vietnamese company name match (expands CP/CTCP/TMDV/TBI/VN while preserving TNHH vs CP)
        if not matched_mst and cp_name_norm:
            cp_canon, cp_canon_nova = canonicalize_company_name(tx.counterparty_name)
            if len(cp_canon) >= 8:
                exact_canon = canon_by_exact.get(cp_canon, [])
                if len(exact_canon) == 1:
                    matched_mst = exact_canon[0]
                    src, conf, reason = "name_canonical", 0.96, f"Khớp chuẩn hóa tên DN '{tx.counterparty_name}'"
                elif len(cp_canon_nova) >= 8:
                    exact_nova = canon_nova_by_exact.get(cp_canon_nova, [])
                    if len(exact_nova) == 1:
                        matched_mst = exact_nova[0]
                        src, conf, reason = "name_canonical", 0.95, f"Khớp chuẩn hóa tên DN '{tx.counterparty_name}'"
                if not matched_mst and len(cp_canon_nova) >= 16:
                    canon_pref_hits = [
                        mst for mst, _, p_canon_nova in profile_canons
                        if p_canon_nova and p_canon_nova.startswith(cp_canon_nova)
                    ]
                    if len(canon_pref_hits) == 1:
                        matched_mst = canon_pref_hits[0]
                        src, conf, reason = "name_canonical", 0.93, "Khớp tiền tố chuẩn hóa tên DN"

        # 4B. Prefix / core match on counterparty_name (handles 30-char bank truncation)
        if not matched_mst and len(cp_name_norm) >= 10:
            prefix_hits = [mst for mst, full_n, _ in profile_norms if full_n.startswith(cp_name_norm)]
            if len(prefix_hits) == 1:
                matched_mst = prefix_hits[0]
                src, conf, reason = "fuzzy", 0.92, "Khớp tiền tố tên đầy đủ đối ứng"
            elif not prefix_hits:
                cp_core = strip_legal_prefix(cp_name_norm)
                if len(cp_core) >= 5:
                    core_hits = [
                        mst for mst, _, core_n in profile_norms
                        if core_n and (_word_match(core_n, cp_core) or _word_match(cp_core, core_n))
                    ]
                    if len(core_hits) == 1:
                        matched_mst = core_hits[0]
                        src, conf, reason = "fuzzy", 0.88, f"Khớp tên lõi '{cp_core}'"

        # 5A. Invoice reference inside description
        if not matched_mst:
            inv_hit = _match_invoice_ref_mst(db, tx, sale_by_num, purch_by_num)
            if inv_hit:
                matched_mst, reason = inv_hit
                src, conf = "invoice_ref", 0.94

        # 5B. Exact invoice amount & date (±3 days) + distinctive company/brand token overlap
        if not matched_mst:
            amt_hit = _match_invoice_amount_date_mst(tx, profiles, valid_sales, valid_purchs)
            if amt_hit:
                matched_mst, reason = amt_hit
                src, conf = "invoice_amt_date", 0.90

        # 6. Keyword alias or unique core partner name inside description
        # Only run when counterparty_name didn't already look like another named company
        if not matched_mst:
            for kw, mst in kw_aliases:
                if _word_match(desc_norm, kw):
                    matched_mst = mst
                    src, conf, reason = "name_alias", 0.9, f"Khớp từ khóa diễn giải '{kw}'"
                    break
        if not matched_mst and desc_norm:
            desc_hits = [
                (mst, core_n)
                for mst, _, core_n in profile_norms
                if len(core_n) >= 6 and _word_match(desc_norm, core_n)
            ]
            if len({m for m, _ in desc_hits}) == 1:
                matched_mst, matched_core = desc_hits[0]
                src, conf, reason = "fuzzy", 0.85, f"Khớp tên '{matched_core}' trong diễn giải"

        if matched_mst:
            tx.partner_mst_norm = matched_mst
            tx.category = _resolve_partner_category(tx, profiles.get(matched_mst))
            tx.mapping_source = src
            tx.mapping_confidence = conf
            tx.mapping_reason = reason[:290]
            stats["mapped"] += 1
        else:
            tx.partner_mst_norm = ""
            tx.category = "unclassified"
            tx.mapping_source = "unmapped"
            tx.mapping_confidence = 0.0
            tx.mapping_reason = ""
            stats["unmapped"] += 1

    db.commit()
    return stats


def import_statement_bytes(
    db: Session,
    content: bytes,
    filename: str,
    *,
    source: str = "upload",
    drive_path: str = "",
    imported_by: str = "",
    run_remap: bool = True,
) -> dict[str, Any]:
    parsed = bank_parser.parse_bank_statement(content, filename)
    existing = db.scalar(select(BankStatement).where(BankStatement.file_sha256 == parsed.file_sha256))
    if existing is not None:
        return {
            "status": "duplicate_file",
            "statement_id": existing.id,
            "filename": filename,
            "inserted_txs": 0,
            "skipped_txs": len(parsed.transactions),
        }

    stmt = BankStatement(
        bank_code=parsed.bank_code,
        account_number=parsed.account_number,
        account_name=parsed.account_name,
        currency=parsed.currency,
        period_from=parsed.period_from,
        period_to=parsed.period_to,
        opening_balance=parsed.opening_balance,
        closing_balance=parsed.closing_balance,
        total_debit=parsed.total_debit,
        total_credit=parsed.total_credit,
        tx_count=len(parsed.transactions),
        filename=filename,
        file_sha256=parsed.file_sha256,
        source=source,
        drive_path=drive_path,
        balance_verified=parsed.balance_verified,
        verify_note=parsed.verify_note,
        imported_by=imported_by,
    )
    db.add(stmt)
    db.flush()

    fps = [t.fingerprint_sha256 for t in parsed.transactions]
    existing_fps: set[str] = set()
    if fps:
        for i in range(0, len(fps), 400):
            chunk = fps[i : i + 400]
            existing_fps.update(
                db.scalars(select(BankTransaction.fingerprint_sha256).where(BankTransaction.fingerprint_sha256.in_(chunk)))
            )

    inserted = 0
    skipped = 0
    for t in parsed.transactions:
        if t.fingerprint_sha256 in existing_fps:
            skipped += 1
            continue
        existing_fps.add(t.fingerprint_sha256)
        db.add(
            BankTransaction(
                statement_id=stmt.id,
                bank_code=parsed.bank_code,
                account_number=parsed.account_number,
                txn_date=t.txn_date,
                requesting_at=t.requesting_at,
                reference_number=t.reference_number,
                counterparty_bank=t.counterparty_bank,
                counterparty_account=t.counterparty_account,
                counterparty_name=t.counterparty_name,
                description=t.description,
                debit_amount=t.debit_amount,
                credit_amount=t.credit_amount,
                fee_amount=t.fee_amount,
                vat_amount=t.vat_amount,
                running_balance=t.running_balance,
                fingerprint_sha256=t.fingerprint_sha256,
            )
        )
        inserted += 1

    db.commit()
    remap_stats = classify_and_map_transactions(db) if run_remap and inserted > 0 else None
    return {
        "status": "imported",
        "statement_id": stmt.id,
        "filename": filename,
        "bank_code": stmt.bank_code,
        "account_number": stmt.account_number,
        "period_from": stmt.period_from,
        "period_to": stmt.period_to,
        "balance_verified": stmt.balance_verified,
        "verify_note": stmt.verify_note,
        "inserted_txs": inserted,
        "skipped_txs": skipped,
        "remap_stats": remap_stats,
    }


def _rclone_binary() -> str:
    local = Path.home() / ".local" / "bin" / "rclone"
    binary = shutil.which("rclone") or (str(local) if local.is_file() else "")
    if not binary:
        raise RuntimeError("Không tìm thấy công cụ rclone trên máy chủ")
    return binary


def _rclone_config_args() -> list[str]:
    user_cfg = Path.home() / ".config" / "rclone" / "rclone.conf"
    if user_cfg.is_file():
        return []
    ksp_cfg = Path("/home/ksp/.config/rclone/rclone.conf")
    if ksp_cfg.is_file():
        return ["--config", str(ksp_cfg)]
    return []


def sync_bank_statements_from_drive(
    db: Session,
    settings: Settings,
    *,
    years: list[str] | None = None,
    imported_by: str = "",
) -> dict[str, Any]:
    """Dong bo toan bo sao ke Excel/CSV tu Google Drive Ke toan ('Sao Ke Ngan hang/{year}')."""
    target_years = years or ["2025", "2026"]
    rclone = _rclone_binary()
    cfg_args = _rclone_config_args()
    remote = settings.accountant_drive_remote.rstrip(":") + ":"
    root_id = settings.accountant_drive_root_folder_id
    bind_ip = settings.accountant_drive_bind or "0.0.0.0"

    results: list[dict[str, Any]] = []
    errors: list[str] = []
    imported_count = 0
    duplicate_count = 0
    inserted_txs_total = 0

    with tempfile.TemporaryDirectory(prefix="ksp_sao_ke_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        for yr in target_years:
            yr_clean = yr.strip()
            if not re.fullmatch(r"\d{4}", yr_clean):
                continue
            remote_dir = f"{remote}Sao Kê Ngân hàng/{yr_clean}"
            local_yr = tmp_path / yr_clean
            local_yr.mkdir(parents=True, exist_ok=True)
            cmd = [
                rclone,
                *cfg_args,
                "copy",
                remote_dir,
                str(local_yr),
                "--drive-root-folder-id",
                root_id,
                "--bind",
                bind_ip,
                "--include",
                "*.xlsx",
                "--include",
                "*.xls",
                "--include",
                "*.csv",
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if proc.returncode != 0:
                errors.append(f"Năm {yr_clean}: {(proc.stderr or proc.stdout).strip()[:300]}")
                continue

            for file_path in sorted(local_yr.rglob("*")):
                if not file_path.is_file():
                    continue
                if file_path.suffix.lower() not in {".xlsx", ".xls", ".csv"}:
                    continue
                rel = str(file_path.relative_to(local_yr))
                try:
                    res = import_statement_bytes(
                        db,
                        file_path.read_bytes(),
                        file_path.name,
                        source="drive",
                        drive_path=f"Sao Kê Ngân hàng/{yr_clean}/{rel}",
                        imported_by=imported_by,
                        run_remap=False,
                    )
                    results.append(res)
                    if res["status"] == "imported":
                        imported_count += 1
                        inserted_txs_total += res["inserted_txs"]
                    else:
                        duplicate_count += 1
                except Exception as exc:
                    errors.append(f"{yr_clean}/{rel}: {exc}")

    remap_stats = classify_and_map_transactions(db)
    return {
        "ok": len(errors) == 0,
        "years": target_years,
        "files_imported": imported_count,
        "files_duplicate": duplicate_count,
        "transactions_inserted": inserted_txs_total,
        "remap_stats": remap_stats,
        "files": results,
        "errors": errors,
    }


def _collect_ledger_events_for_partner(
    mst_norm: str,
    ledger_type: str,
    sale_invs: list[IhoadonInvoice],
    purchase_invs: list[InvPurchase],
    bank_txs: list[BankTransaction],
    manual_entries: list[DebtManualEntry],
) -> list[dict[str, Any]]:
    """Chuan hoa moi chung tu cua 1 MST + 1 loai so ve tap su kien (date, debit, credit)."""
    events: list[dict[str, Any]] = []
    if ledger_type == "ar_131":
        for inv in sale_invs:
            amt = int(round(inv.total_payment or 0))
            events.append({
                "date": inv.invoice_date or "",
                "kind": "invoice_sale",
                "entry_type_label": "HĐ bán ra",
                "ref_code": f"{inv.invoice_number}/{inv.invoice_series}",
                "description": f"Hóa đơn bán ra số {inv.invoice_number} ({inv.invoice_series})",
                "debit": amt,
                "credit": 0,
                "source": "ihoadon",
                "source_id": inv.id,
            })
        for tx in bank_txs:
            if tx.category == "partner_ar" and tx.credit_amount > 0:
                events.append({
                    "date": tx.txn_date,
                    "kind": "bank_receipt",
                    "entry_type_label": "CK thu tiền",
                    "ref_code": tx.reference_number,
                    "description": tx.description or tx.counterparty_name,
                    "debit": 0,
                    "credit": int(tx.credit_amount),
                    "source": "bank_tx",
                    "source_id": tx.id,
                    "counterparty_account": tx.counterparty_account,
                })
            elif tx.category == "partner_refund_out" and tx.debit_amount > 0:
                events.append({
                    "date": tx.txn_date,
                    "kind": "bank_refund_out",
                    "entry_type_label": "Hoàn tiền thừa",
                    "ref_code": tx.reference_number,
                    "description": tx.description or "Hoàn trả tiền chuyển thừa",
                    "debit": int(tx.debit_amount),
                    "credit": 0,
                    "source": "bank_tx",
                    "source_id": tx.id,
                    "counterparty_account": tx.counterparty_account,
                })
        for me in manual_entries:
            amt = int(me.amount or 0)
            if me.entry_kind in {"adjustment_debit"}:
                dr, cr = amt, 0
            else:
                dr, cr = 0, amt
            events.append({
                "date": me.entry_date,
                "kind": me.entry_kind,
                "entry_type_label": _manual_kind_label(me.entry_kind),
                "ref_code": me.ref_code or f"BT-{me.id}",
                "description": me.description,
                "debit": dr,
                "credit": cr,
                "source": "manual_entry",
                "source_id": me.id,
            })
    else:  # ap_331
        for pinv in purchase_invs:
            amt = int(round(pinv.tong_tien or 0))
            events.append({
                "date": pinv.ngay or "",
                "kind": "invoice_purchase",
                "entry_type_label": "HĐ mua vào",
                "ref_code": f"{pinv.so_hd}/{pinv.ky_hieu}",
                "description": f"Hóa đơn mua vào số {pinv.so_hd} ({pinv.ky_hieu})",
                "debit": 0,
                "credit": amt,
                "source": "purchase",
                "source_id": pinv.id,
            })
        for tx in bank_txs:
            if tx.category == "partner_ap" and tx.debit_amount > 0:
                events.append({
                    "date": tx.txn_date,
                    "kind": "bank_payment",
                    "entry_type_label": "CK trả NCC",
                    "ref_code": tx.reference_number,
                    "description": tx.description or tx.counterparty_name,
                    "debit": int(tx.debit_amount),
                    "credit": 0,
                    "source": "bank_tx",
                    "source_id": tx.id,
                    "counterparty_account": tx.counterparty_account,
                })
            elif tx.category == "partner_refund_in" and tx.credit_amount > 0:
                events.append({
                    "date": tx.txn_date,
                    "kind": "bank_refund_in",
                    "entry_type_label": "NCC hoàn tiền",
                    "ref_code": tx.reference_number,
                    "description": tx.description or tx.counterparty_name,
                    "debit": 0,
                    "credit": int(tx.credit_amount),
                    "source": "bank_tx",
                    "source_id": tx.id,
                    "counterparty_account": tx.counterparty_account,
                })
        for me in manual_entries:
            amt = int(me.amount or 0)
            if me.entry_kind in {"adjustment_credit"}:
                dr, cr = 0, amt
            else:
                dr, cr = amt, 0
            events.append({
                "date": me.entry_date,
                "kind": me.entry_kind,
                "entry_type_label": _manual_kind_label(me.entry_kind),
                "ref_code": me.ref_code or f"BT-{me.id}",
                "description": me.description,
                "debit": dr,
                "credit": cr,
                "source": "manual_entry",
                "source_id": me.id,
            })

    events.sort(key=lambda e: (e["date"], 0 if "invoice" in e["kind"] else 1, e["source_id"]))
    return events


def _manual_kind_label(kind: str) -> str:
    return {
        "cash_receipt": "Thu tiền mặt",
        "cash_payment": "Chi tiền mặt",
        "offset_131_331": "Bù trừ 131↔331",
        "adjustment_debit": "Điều chỉnh Nợ",
        "adjustment_credit": "Điều chỉnh Có",
    }.get(kind, kind)


def _compute_single_partner_state(
    mst_norm: str,
    ledger_type: str,
    from_date: str,
    to_date: str,
    min_stmt_date: str,
    history_from: str,
    sale_invs: list[IhoadonInvoice],
    purchase_invs: list[InvPurchase],
    bank_txs: list[BankTransaction],
    manual_entries: list[DebtManualEntry],
    opening_anchors: list[PartnerOpeningBalance],
) -> dict[str, Any]:
    """Tinh toan dong nhat So du dau ky, Phat sinh, So du cuoi ky va Dong thoi gian cho 1 MST."""
    events = _collect_ledger_events_for_partner(
        mst_norm, ledger_type, sale_invs, purchase_invs, bank_txs, manual_entries
    )

    # Determine anchor date & anchor balance
    effective_from = from_date or (min_stmt_date if history_from != "all" else "")
    effective_to = to_date or "9999-12-31"

    eligible_anchors = [
        a for a in opening_anchors
        if not effective_from or a.as_of_date < effective_from
    ]
    anchor = max(eligible_anchors, key=lambda a: a.as_of_date) if eligible_anchors else None

    if anchor is not None:
        anchor_date = anchor.as_of_date
        anchor_strict = True
        anchor_net = (
            (int(anchor.opening_debit) - int(anchor.opening_credit))
            if ledger_type == "ar_131"
            else (int(anchor.opening_credit) - int(anchor.opening_debit))
        )
        opening_basis = "locked_anchor"
    elif history_from == "all":
        anchor_date = ""
        anchor_strict = False
        anchor_net = 0
        opening_basis = "all_history"
    elif history_from:
        anchor_date = history_from
        anchor_strict = False
        anchor_net = 0
        opening_basis = "custom_history_from"
    elif min_stmt_date:
        anchor_date = min_stmt_date
        anchor_strict = False
        anchor_net = 0
        opening_basis = "auto_from_statements_start"
    else:
        anchor_date = effective_from
        anchor_strict = False
        anchor_net = 0
        opening_basis = "no_statements_yet"

    opening_net = anchor_net
    in_period_events: list[dict[str, Any]] = []
    pre_period_invoices = 0

    for ev in events:
        d = ev["date"]
        if not d:
            continue
        if anchor_date:
            if anchor_strict and d <= anchor_date:
                continue
            if not anchor_strict and d < anchor_date:
                continue
        if effective_from and d < effective_from:
            delta = (ev["debit"] - ev["credit"]) if ledger_type == "ar_131" else (ev["credit"] - ev["debit"])
            opening_net += delta
            if "invoice" in ev["kind"]:
                pre_period_invoices += 1
        elif d <= effective_to:
            in_period_events.append(ev)

    running = opening_net
    ledger_rows: list[dict[str, Any]] = []
    period_debit = 0
    period_credit = 0
    invoices_total = 0
    invoice_count = 0
    gross_paid = 0
    refunds_total = 0

    for ev in in_period_events:
        period_debit += ev["debit"]
        period_credit += ev["credit"]
        if "invoice" in ev["kind"]:
            invoices_total += ev["debit"] if ledger_type == "ar_131" else ev["credit"]
            invoice_count += 1
        elif ev["kind"] in {"bank_receipt", "bank_payment", "cash_receipt", "cash_payment", "offset_131_331"}:
            gross_paid += ev["credit"] if ledger_type == "ar_131" else ev["debit"]
        elif ev["kind"] in {"bank_refund_out", "bank_refund_in"}:
            refunds_total += ev["debit"] if ledger_type == "ar_131" else ev["credit"]

        delta = (ev["debit"] - ev["credit"]) if ledger_type == "ar_131" else (ev["credit"] - ev["debit"])
        running += delta
        ledger_rows.append({
            **ev,
            "date_vn": _format_date_vn(ev["date"]),
            "running_balance": running,
        })

    closing_net = running
    net_paid = gross_paid - refunds_total
    if closing_net > 0:
        debt_status = "owing"
    elif closing_net < 0:
        debt_status = "credit"
    else:
        debt_status = "settled"

    return {
        "ledger_type": ledger_type,
        "from_date": effective_from or min((e["date"] for e in events), default=""),
        "to_date": to_date or max((e["date"] for e in events), default=""),
        "anchor_date": anchor_date,
        "opening_basis": opening_basis,
        "opening_net": opening_net,
        "period_debit": period_debit,
        "period_credit": period_credit,
        "invoices_total": invoices_total,
        "invoice_count": invoice_count,
        "gross_paid": gross_paid,
        "refunds_total": refunds_total,
        "net_paid": net_paid,
        "closing_net": closing_net,
        "status": debt_status,
        "pre_period_invoices_count": pre_period_invoices,
        "ledger_rows": ledger_rows,
        "all_post_anchor_events": [
            ev for ev in events
            if (not anchor_date or (ev["date"] > anchor_date if anchor_strict else ev["date"] >= anchor_date))
            and ev["date"] <= effective_to
        ],
    }


def _build_invoice_reconciliation_and_alerts(
    mst_norm: str,
    ledger_type: str,
    state: dict[str, Any],
    saved_allocs: list[DebtAllocation],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Doi chieu tung hoa don (da luu + tu dong goi y) va sinh canh bao thong minh."""
    all_events = state["all_post_anchor_events"]
    inv_events = [e for e in all_events if "invoice" in e["kind"]]
    pay_events = [
        e for e in all_events
        if e["kind"] in {"bank_receipt", "bank_payment", "cash_receipt", "cash_payment", "offset_131_331"}
    ]

    # Map saved allocations
    inv_alloc_map: dict[tuple[str, int], int] = {}
    pay_alloc_map: dict[tuple[str, int], int] = {}
    for al in saved_allocs:
        ik = (al.invoice_source, al.invoice_id)
        sk = (al.settlement_source, al.settlement_id)
        inv_alloc_map[ik] = inv_alloc_map.get(ik, 0) + int(al.allocated_amount)
        pay_alloc_map[sk] = pay_alloc_map.get(sk, 0) + int(al.allocated_amount)

    inv_items = [
        {
            "source": e["source"],
            "source_id": e["source_id"],
            "date": e["date"],
            "ref_code": e["ref_code"],
            "description": e["description"],
            "amount": e["debit"] if ledger_type == "ar_131" else e["credit"],
            "saved_allocated": inv_alloc_map.get((e["source"], e["source_id"]), 0),
            "suggested_allocated": 0,
            "matched_refs": [],
            "match_kind": "manual" if inv_alloc_map.get((e["source"], e["source_id"]), 0) > 0 else "unmatched",
            "shortfall_note": "",
        }
        for e in inv_events
    ]
    pay_items = [
        {
            "source": e["source"],
            "source_id": e["source_id"],
            "date": e["date"],
            "ref_code": e["ref_code"],
            "description": e["description"],
            "amount": e["credit"] if ledger_type == "ar_131" else e["debit"],
            "saved_allocated": pay_alloc_map.get((e["source"], e["source_id"]), 0),
            "suggested_allocated": 0,
        }
        for e in pay_events
    ]

    alerts: list[dict[str, Any]] = []
    suggested_pairs: list[dict[str, Any]] = []

    def _inv_rem(it: dict[str, Any]) -> int:
        return max(0, it["amount"] - it["saved_allocated"] - it["suggested_allocated"])

    def _pay_rem(pt: dict[str, Any]) -> int:
        return max(0, pt["amount"] - pt["saved_allocated"] - pt["suggested_allocated"])

    # Pass 1: exact 1:1 amount match (closest in date within 90 days)
    for it in inv_items:
        rem_i = _inv_rem(it)
        if rem_i <= 0:
            continue
        exact_cands = [
            pt for pt in pay_items
            if _pay_rem(pt) == rem_i
        ]
        if exact_cands:
            best = min(
                exact_cands,
                key=lambda pt: abs((date.fromisoformat(pt["date"]) - date.fromisoformat(it["date"])).days),
            )
            it["suggested_allocated"] += rem_i
            best["suggested_allocated"] += rem_i
            it["matched_refs"].append(f"{best['ref_code']} ({_format_date_vn(best['date'])})")
            it["match_kind"] = "exact_1_1"
            suggested_pairs.append({"inv": it, "pay": best, "amount": rem_i, "mode": "auto_exact"})
            if best["date"][:7] != it["date"][:7] and best["date"] < it["date"]:
                alerts.append({
                    "severity": "info",
                    "code": "cross_month_prepayment",
                    "title": f"Đặt cọc / trả trước khác tháng tại HĐ {it['ref_code']}",
                    "detail": (
                        f"Thanh toán {money.vnd(rem_i)}đ ngày {_format_date_vn(best['date'])} trước ngày xuất HĐ "
                        f"{_format_date_vn(it['date'])}. Cần lưu kèm ĐĐH/Hợp đồng ghi rõ điều khoản tạm ứng."
                    ),
                })

    # Pass 1B: 2-installment exact match (e.g. 50% deposit + 50% completion matching 100% of invoice)
    for it in inv_items:
        rem_i = _inv_rem(it)
        if rem_i <= 0:
            continue
        try:
            d_inv = date.fromisoformat(it["date"])
        except ValueError:
            continue
        avail_pts: list[tuple[int, dict[str, Any], date]] = []
        for idx, pt in enumerate(pay_items):
            if _pay_rem(pt) <= 0:
                continue
            try:
                d_pt = date.fromisoformat(pt["date"])
            except ValueError:
                continue
            if abs((d_pt - d_inv).days) <= 120:
                avail_pts.append((idx, pt, d_pt))

        best_pair: tuple[int, dict[str, Any], dict[str, Any]] | None = None
        for i in range(len(avail_pts)):
            _, p1, d1 = avail_pts[i]
            a1 = _pay_rem(p1)
            if a1 >= rem_i:
                continue
            need = rem_i - a1
            for j in range(i + 1, len(avail_pts)):
                _, p2, d2 = avail_pts[j]
                if _pay_rem(p2) == need:
                    dist = abs((d1 - d_inv).days) + abs((d2 - d_inv).days)
                    if best_pair is None or dist < best_pair[0]:
                        best_pair = (dist, p1, p2)

        if best_pair is not None:
            _, p1, p2 = best_pair
            a1 = _pay_rem(p1)
            a2 = _pay_rem(p2)
            it["suggested_allocated"] += a1 + a2
            p1["suggested_allocated"] += a1
            p2["suggested_allocated"] += a2
            it["matched_refs"].extend([
                f"{p1['ref_code']} ({_format_date_vn(p1['date'])})",
                f"{p2['ref_code']} ({_format_date_vn(p2['date'])})",
            ])
            it["match_kind"] = "exact_multi"
            suggested_pairs.append({"inv": it, "pay": p1, "amount": a1, "mode": "auto_exact"})
            suggested_pairs.append({"inv": it, "pay": p2, "amount": a2, "mode": "auto_exact"})

    # Pass 2: detect near-match / transposed digits (e.g. 29,651,400 vs 29,615,400 = 36,000)
    for it in inv_items:
        rem_i = _inv_rem(it)
        if rem_i <= 0:
            continue
        tol = max(100_000, int(rem_i * 0.005))
        near_cands = [
            pt for pt in pay_items
            if _pay_rem(pt) > 0 and 0 < abs(rem_i - _pay_rem(pt)) <= tol
        ]
        if near_cands:
            best = min(near_cands, key=lambda pt: abs(rem_i - _pay_rem(pt)))
            prem = _pay_rem(best)
            diff = rem_i - prem
            is_transposed = sorted(str(rem_i)) == sorted(str(prem))
            it["suggested_allocated"] += min(rem_i, prem)
            best["suggested_allocated"] += min(rem_i, prem)
            it["matched_refs"].append(f"{best['ref_code']} ({_format_date_vn(best['date'])})")
            it["match_kind"] = "near_mismatch"
            it["shortfall_note"] = f"Lệch {money.vnd(diff)}đ so với CK {money.vnd(prem)}đ"
            suggested_pairs.append({"inv": it, "pay": best, "amount": min(rem_i, prem), "mode": "auto_fifo"})
            alerts.append({
                "severity": "warning",
                "code": "transposed_digits" if is_transposed else "near_match_shortfall",
                "title": (
                    f"Phát hiện khả năng gõ nhầm đảo số ở HĐ {it['ref_code']}"
                    if is_transposed
                    else f"Lệch nhỏ ở HĐ {it['ref_code']}"
                ),
                "detail": (
                    f"HĐ {it['ref_code']} ({_format_date_vn(it['date'])}) giá trị {money.vnd(rem_i)}đ, "
                    f"giao dịch {best['ref_code']} ({_format_date_vn(best['date'])}) chuyển {money.vnd(prem)}đ "
                    f"→ chênh lệch {money.vnd(diff)}đ."
                ),
            })

    # Pass 3: FIFO allocation for remaining balances (minus refunds out if ar_131)
    all_refunds_total = sum(
        (e["debit"] if ledger_type == "ar_131" else e["credit"])
        for e in all_events
        if e["kind"] in {"bank_refund_out", "bank_refund_in"}
    )
    avail_pay_pool = sum(_pay_rem(pt) for pt in pay_items) - all_refunds_total
    for it in inv_items:
        if avail_pay_pool <= 0:
            break
        rem_i = _inv_rem(it)
        if rem_i <= 0:
            continue
        take = min(rem_i, avail_pay_pool)
        it["suggested_allocated"] += take
        avail_pay_pool -= take
        if it["match_kind"] == "unmatched":
            it["match_kind"] = "fifo_full" if _inv_rem(it) == 0 else "fifo_partial"

    # Compute final status per invoice
    for it in inv_items:
        total_covered = min(it["amount"], it["saved_allocated"] + it["suggested_allocated"])
        it["paid_amount"] = total_covered
        it["remaining_amount"] = max(0, it["amount"] - total_covered)
        if it["remaining_amount"] == 0:
            it["status"] = "paid"
        elif total_covered > 0:
            it["status"] = "partial"
        else:
            it["status"] = "unpaid"

    # High-level alerts
    unpaid_invs = [it for it in inv_items if it["remaining_amount"] > 0]
    if state["closing_net"] > 0 and unpaid_invs and all(it["amount"] < 5_000_000 for it in unpaid_invs):
        small_sum = sum(it["remaining_amount"] for it in unpaid_invs)
        alerts.append({
            "severity": "info",
            "code": "small_cash_candidates",
            "title": f"Có {len(unpaid_invs)} hóa đơn dưới 5 triệu chưa thấy CK ({money.vnd(small_sum)}đ)",
            "detail": (
                "Theo quy định từ 01/07/2025, hóa đơn dưới 5 triệu được phép thanh toán bằng tiền mặt. "
                "Nếu đã thanh toán tiền mặt ngoài sao kê ngân hàng, dùng nút 'Tất toán TM (< 5tr)' để chốt sổ."
            ),
        })

    if state["pre_period_invoices_count"] > 0 and state["opening_net"] != 0:
        alerts.append({
            "severity": "info",
            "code": "cross_year_carryover",
            "title": f"Có công nợ đầu kỳ chuyển từ trước { _format_date_vn(state['from_date']) }",
            "detail": (
                f"Số dư đầu kỳ là {money.vnd(state['opening_net'])}đ "
                f"(gồm {state['pre_period_invoices_count']} hóa đơn từ kỳ trước chuyển sang)."
            ),
        })

    if ledger_type == "ar_131" and state["closing_net"] <= -10_000_000:
        alerts.append({
            "severity": "warning",
            "code": "unbilled_advance",
            "title": f"Khách hàng đang trả dư / ứng trước {money.vnd(-state['closing_net'])}đ",
            "detail": (
                "Cần rà soát xem khoản dư Có TK 131 là tiền hàng đã giao nhưng chưa xuất hóa đơn "
                "(phải xuất HĐ kịp kỳ) hay tiền đặt cọc / chuyển thừa cần hoàn trả hoặc cấn trừ."
            ),
        })
    elif ledger_type == "ap_331" and state["closing_net"] <= -10_000_000:
        alerts.append({
            "severity": "info",
            "code": "supplier_prepayment",
            "title": f"INUT đang đặt cọc / trả trước NCC {money.vnd(-state['closing_net'])}đ",
            "detail": "Kiểm tra hóa đơn đầu vào từ nhà cung cấp tương ứng với khoản đã chuyển.",
        })

    return inv_items, alerts, suggested_pairs


def _load_ledger_inputs(
    db: Session,
    mst_norm: str | None = None,
    *,
    hide_bank_fees: bool = True,
) -> dict[str, Any]:
    stmts = list(db.scalars(select(BankStatement)))
    min_stmt_date = min((s.period_from for s in stmts if s.period_from), default="")

    sale_q = select(IhoadonInvoice)
    purch_q = select(InvPurchase)
    tx_q = select(BankTransaction).where(BankTransaction.partner_mst_norm != "")
    manual_q = select(DebtManualEntry)
    open_q = select(PartnerOpeningBalance)
    if mst_norm:
        sale_q = sale_q.where(IhoadonInvoice.buyer_tax_code_norm == mst_norm)
        purch_q = purch_q.where(
            func.replace(func.replace(InvPurchase.mst_ban, "-", ""), " ", "") == mst_norm
        )
        tx_q = tx_q.where(BankTransaction.partner_mst_norm == mst_norm)
        manual_q = manual_q.where(DebtManualEntry.partner_mst_norm == mst_norm)
        open_q = open_q.where(PartnerOpeningBalance.partner_mst_norm == mst_norm)

    sales_by_mst: dict[str, list[IhoadonInvoice]] = {}
    for inv in db.scalars(sale_q):
        if _is_valid_sale_invoice(inv):
            sales_by_mst.setdefault(inv.buyer_tax_code_norm, []).append(inv)

    purch_by_mst: dict[str, list[InvPurchase]] = {}
    for pinv in db.scalars(purch_q):
        if not _is_valid_purchase_invoice(pinv):
            continue
        pmst = normalize_mst(pinv.mst_ban)
        if hide_bank_fees and _is_bank_fee_mst(pmst):
            continue
        purch_by_mst.setdefault(pmst, []).append(pinv)

    txs_by_mst_ledger: dict[tuple[str, str], list[BankTransaction]] = {}
    for tx in db.scalars(tx_q):
        ltype = "ar_131" if tx.category in {"partner_ar", "partner_refund_out"} else "ap_331"
        txs_by_mst_ledger.setdefault((tx.partner_mst_norm, ltype), []).append(tx)

    manual_by_mst_ledger: dict[tuple[str, str], list[DebtManualEntry]] = {}
    for me in db.scalars(manual_q):
        manual_by_mst_ledger.setdefault((me.partner_mst_norm, me.ledger_type), []).append(me)

    open_by_mst_ledger: dict[tuple[str, str], list[PartnerOpeningBalance]] = {}
    for ob in db.scalars(open_q):
        open_by_mst_ledger.setdefault((ob.partner_mst_norm, ob.ledger_type), []).append(ob)

    return {
        "statements": stmts,
        "min_stmt_date": min_stmt_date,
        "sales_by_mst": sales_by_mst,
        "purch_by_mst": purch_by_mst,
        "txs_by_mst_ledger": txs_by_mst_ledger,
        "manual_by_mst_ledger": manual_by_mst_ledger,
        "open_by_mst_ledger": open_by_mst_ledger,
    }


def compute_partner_summary(
    db: Session,
    *,
    ledger_type: str = "all",
    from_date: str = "",
    to_date: str = "",
    status_filter: str = "all",
    q: str = "",
    hide_bank_fees: bool = True,
    history_from: str = "",
) -> dict[str, Any]:
    """Tong hop cong no toan bo doi tac theo MST."""
    profiles = {p.mst_norm: p for p in db.scalars(select(PartnerProfile))}
    if not profiles:
        sync_partner_profiles(db)
        profiles = {p.mst_norm: p for p in db.scalars(select(PartnerProfile))}

    data = _load_ledger_inputs(db, hide_bank_fees=hide_bank_fees)
    min_stmt_date = data["min_stmt_date"]
    if not from_date:
        from_date = f"{date.today().year}-01-01"

    unmapped_q = select(func.count(BankTransaction.id)).where(
        BankTransaction.mapping_source == "unmapped",
        BankTransaction.category == "unclassified",
    )
    if from_date:
        unmapped_q = unmapped_q.where(BankTransaction.txn_date >= from_date)
    if to_date:
        unmapped_q = unmapped_q.where(BankTransaction.txn_date <= to_date)
    unmapped_tx_count = db.scalar(unmapped_q) or 0

    all_txs = list(db.scalars(select(BankTransaction)))
    txs_by_acct: dict[tuple[str, str], list[BankTransaction]] = {}
    for t in all_txs:
        txs_by_acct.setdefault((t.bank_code, t.account_number), []).append(t)
    continuity = bank_parser.check_statements_continuity(data["statements"], txs_by_acct)

    # Collect allocs for quick alert check
    allocs_by_mst_ledger: dict[tuple[str, str], list[DebtAllocation]] = {}
    for al in db.scalars(select(DebtAllocation)):
        allocs_by_mst_ledger.setdefault((al.partner_mst_norm, al.ledger_type), []).append(al)

    target_ledgers = ["ar_131", "ap_331"] if ledger_type == "all" else [ledger_type]
    items: list[dict[str, Any]] = []
    q_norm = normalize_text(q)

    kpi = {
        "ar_owing_total": 0,
        "ar_credit_total": 0,
        "ap_owing_total": 0,
        "ap_credit_total": 0,
        "unmapped_bank_tx_count": int(unmapped_tx_count),
        "partner_count": 0,
    }

    for mst, prof in profiles.items():
        if hide_bank_fees and _is_bank_fee_mst(mst) and ledger_type != "ar_131":
            if not data["sales_by_mst"].get(mst):
                continue
        if q_norm:
            hay = f"{mst} {normalize_text(prof.mst_display)} {normalize_text(prof.name)} {normalize_text(prof.short_name)}"
            if q_norm not in hay:
                continue

        for lt in target_ledgers:
            if lt == "ar_131" and not prof.is_customer and not data["txs_by_mst_ledger"].get((mst, "ar_131")) and not data["open_by_mst_ledger"].get((mst, "ar_131")) and not data["manual_by_mst_ledger"].get((mst, "ar_131")):
                continue
            if lt == "ap_331" and not prof.is_supplier and not data["txs_by_mst_ledger"].get((mst, "ap_331")) and not data["open_by_mst_ledger"].get((mst, "ap_331")) and not data["manual_by_mst_ledger"].get((mst, "ap_331")):
                continue

            state = _compute_single_partner_state(
                mst,
                lt,
                from_date,
                to_date,
                min_stmt_date,
                history_from,
                data["sales_by_mst"].get(mst, []),
                data["purch_by_mst"].get(mst, []),
                data["txs_by_mst_ledger"].get((mst, lt), []),
                data["manual_by_mst_ledger"].get((mst, lt), []),
                data["open_by_mst_ledger"].get((mst, lt), []),
            )

            # Skip completely inactive partners across all metrics
            if (
                state["opening_net"] == 0
                and state["period_debit"] == 0
                and state["period_credit"] == 0
                and state["closing_net"] == 0
            ):
                continue

            _, alerts, _ = _build_invoice_reconciliation_and_alerts(
                mst, lt, state, allocs_by_mst_ledger.get((mst, lt), [])
            )

            # Update KPIs across all matching period rows before status_filter
            if lt == "ar_131":
                if state["closing_net"] > 0:
                    kpi["ar_owing_total"] += state["closing_net"]
                elif state["closing_net"] < 0:
                    kpi["ar_credit_total"] += -state["closing_net"]
            else:
                if state["closing_net"] > 0:
                    kpi["ap_owing_total"] += state["closing_net"]
                elif state["closing_net"] < 0:
                    kpi["ap_credit_total"] += -state["closing_net"]

            if status_filter == "owing" and state["status"] != "owing":
                continue
            if status_filter == "credit" and state["status"] != "credit":
                continue
            if status_filter == "settled" and state["status"] != "settled":
                continue
            if status_filter == "alert" and not any(a["severity"] in {"warning", "danger"} for a in alerts):
                continue

            items.append({
                "mst_norm": mst,
                "mst_display": prof.mst_display or mst,
                "name": prof.name,
                "customer_id": prof.customer_id,
                "is_customer": prof.is_customer,
                "is_supplier": prof.is_supplier,
                "ledger_type": lt,
                "from_date": state["from_date"],
                "to_date": state["to_date"],
                "anchor_date": state["anchor_date"],
                "opening_basis": state["opening_basis"],
                "opening_net": state["opening_net"],
                "invoices_total": state["invoices_total"],
                "invoice_count": state["invoice_count"],
                "gross_paid": state["gross_paid"],
                "refunds_total": state["refunds_total"],
                "net_paid": state["net_paid"],
                "period_debit": state["period_debit"],
                "period_credit": state["period_credit"],
                "closing_net": state["closing_net"],
                "status": state["status"],
                "alert_count": len([a for a in alerts if a["severity"] in {"warning", "danger"}]),
                "alerts": alerts,
            })

    items.sort(key=lambda x: (abs(x["closing_net"]), x["invoices_total"], x["net_paid"]), reverse=True)
    kpi["partner_count"] = len({it["mst_norm"] for it in items})
    return {
        "from_date": from_date,
        "to_date": to_date,
        "min_statement_date": min_stmt_date,
        "kpi": kpi,
        "continuity": continuity,
        "items": items,
    }


def get_partner_detail(
    db: Session,
    mst: str,
    *,
    ledger_type: str = "ar_131",
    from_date: str = "",
    to_date: str = "",
    hide_bank_fees: bool = False,
    history_from: str = "",
) -> dict[str, Any]:
    mst_norm = normalize_mst(mst)
    if not mst_norm:
        raise ValueError("Mã số thuế không hợp lệ")
    prof = db.scalar(select(PartnerProfile).where(PartnerProfile.mst_norm == mst_norm))
    if prof is None:
        sync_partner_profiles(db)
        prof = db.scalar(select(PartnerProfile).where(PartnerProfile.mst_norm == mst_norm))
    if prof is None:
        raise KeyError(f"Không tìm thấy đối tác MST {mst_norm}")

    if not from_date:
        from_date = f"{date.today().year}-01-01"

    data = _load_ledger_inputs(db, mst_norm=mst_norm, hide_bank_fees=hide_bank_fees)
    state = _compute_single_partner_state(
        mst_norm,
        ledger_type,
        from_date,
        to_date,
        data["min_stmt_date"],
        history_from,
        data["sales_by_mst"].get(mst_norm, []),
        data["purch_by_mst"].get(mst_norm, []),
        data["txs_by_mst_ledger"].get((mst_norm, ledger_type), []),
        data["manual_by_mst_ledger"].get((mst_norm, ledger_type), []),
        data["open_by_mst_ledger"].get((mst_norm, ledger_type), []),
    )
    saved_allocs = list(
        db.scalars(
            select(DebtAllocation).where(
                DebtAllocation.partner_mst_norm == mst_norm,
                DebtAllocation.ledger_type == ledger_type,
            )
        )
    )
    invoices_recon, alerts, _ = _build_invoice_reconciliation_and_alerts(
        mst_norm, ledger_type, state, saved_allocs
    )

    aliases = list(
        db.scalars(
            select(PartnerBankAlias)
            .where(PartnerBankAlias.partner_mst_norm == mst_norm)
            .order_by(PartnerBankAlias.alias_type.asc(), PartnerBankAlias.id.asc())
        )
    )
    # Also surface distinct bank accounts actually seen in bank_transactions for this MST
    seen_accounts = sorted(
        {
            tx.counterparty_account
            for tx in db.scalars(
                select(BankTransaction).where(
                    BankTransaction.partner_mst_norm == mst_norm,
                    BankTransaction.counterparty_account != "",
                )
            )
        }
    )

    cust = db.get(Customer, prof.customer_id) if prof.customer_id else None
    other_ledger = "ap_331" if ledger_type == "ar_131" else "ar_131"
    other_state = _compute_single_partner_state(
        mst_norm,
        other_ledger,
        from_date,
        to_date,
        data["min_stmt_date"],
        history_from,
        data["sales_by_mst"].get(mst_norm, []),
        data["purch_by_mst"].get(mst_norm, []),
        data["txs_by_mst_ledger"].get((mst_norm, other_ledger), []),
        data["manual_by_mst_ledger"].get((mst_norm, other_ledger), []),
        data["open_by_mst_ledger"].get((mst_norm, other_ledger), []),
    )

    internal_row = db.scalar(
        select(PartnerInternalSheet).where(
            PartnerInternalSheet.partner_mst_norm == mst_norm,
            PartnerInternalSheet.ledger_type == ledger_type,
        )
    )
    internal_sheet_report = _assemble_internal_sheet_report(internal_row, state) if internal_row is not None else None

    return {
        "partner": {
            "mst_norm": prof.mst_norm,
            "mst_display": prof.mst_display or prof.mst_norm,
            "name": prof.name,
            "short_name": prof.short_name,
            "customer_id": prof.customer_id,
            "address": cust.address if cust else "",
            "contact": cust.contact if cust else "",
            "email": cust.email if cust else "",
            "is_customer": prof.is_customer,
            "is_supplier": prof.is_supplier,
            "payment_terms_days": prof.payment_terms_days,
            "credit_limit": prof.credit_limit,
            "note": prof.note,
        },
        "ledger_type": ledger_type,
        "summary": {
            "from_date": state["from_date"],
            "to_date": state["to_date"],
            "anchor_date": state["anchor_date"],
            "opening_basis": state["opening_basis"],
            "opening_net": state["opening_net"],
            "period_debit": state["period_debit"],
            "period_credit": state["period_credit"],
            "invoices_total": state["invoices_total"],
            "invoice_count": state["invoice_count"],
            "gross_paid": state["gross_paid"],
            "refunds_total": state["refunds_total"],
            "net_paid": state["net_paid"],
            "closing_net": state["closing_net"],
            "status": state["status"],
        },
        "other_ledger_summary": {
            "ledger_type": other_ledger,
            "closing_net": other_state["closing_net"],
            "invoices_total": other_state["invoices_total"],
        },
        "ledger_rows": state["ledger_rows"],
        "invoices": invoices_recon,
        "alerts": alerts,
        "allocations": [
            {
                "id": al.id,
                "invoice_source": al.invoice_source,
                "invoice_id": al.invoice_id,
                "settlement_source": al.settlement_source,
                "settlement_id": al.settlement_id,
                "allocated_amount": al.allocated_amount,
                "match_mode": al.match_mode,
                "note": al.note,
            }
            for al in saved_allocs
        ],
        "aliases": [
            {
                "id": a.id,
                "alias_type": a.alias_type,
                "alias_value_norm": a.alias_value_norm,
                "alias_display": a.alias_display,
                "bank_name": a.bank_name,
                "source": a.source,
            }
            for a in aliases
        ],
        "seen_bank_accounts": seen_accounts,
        "opening_balances": [
            {
                "id": ob.id,
                "ledger_type": ob.ledger_type,
                "as_of_date": ob.as_of_date,
                "opening_debit": ob.opening_debit,
                "opening_credit": ob.opening_credit,
                "source": ob.source,
                "note": ob.note,
                "locked": ob.locked,
            }
            for ob in data["open_by_mst_ledger"].get((mst_norm, ledger_type), [])
        ],
        "manual_entries": [
            {
                "id": me.id,
                "ledger_type": me.ledger_type,
                "entry_date": me.entry_date,
                "entry_kind": me.entry_kind,
                "amount": me.amount,
                "ref_code": me.ref_code,
                "description": me.description,
                "created_by": me.created_by,
            }
            for me in sorted(
                data["manual_by_mst_ledger"].get((mst_norm, ledger_type), []),
                key=lambda x: x.entry_date,
                reverse=True,
            )
        ],
        "internal_sheet": internal_sheet_report,
    }


def auto_reconcile_partner(
    db: Session,
    mst: str,
    *,
    ledger_type: str = "ar_131",
    from_date: str = "",
    to_date: str = "",
    history_from: str = "",
) -> dict[str, Any]:
    """Luu cac cap ghep 1:1 va FIFO hop le vao debt_allocations."""
    mst_norm = normalize_mst(mst)
    if not from_date:
        from_date = f"{date.today().year}-01-01"
    data = _load_ledger_inputs(db, mst_norm=mst_norm, hide_bank_fees=False)
    state = _compute_single_partner_state(
        mst_norm,
        ledger_type,
        from_date,
        to_date,
        data["min_stmt_date"],
        history_from,
        data["sales_by_mst"].get(mst_norm, []),
        data["purch_by_mst"].get(mst_norm, []),
        data["txs_by_mst_ledger"].get((mst_norm, ledger_type), []),
        data["manual_by_mst_ledger"].get((mst_norm, ledger_type), []),
        data["open_by_mst_ledger"].get((mst_norm, ledger_type), []),
    )
    saved_allocs = list(
        db.scalars(
            select(DebtAllocation).where(
                DebtAllocation.partner_mst_norm == mst_norm,
                DebtAllocation.ledger_type == ledger_type,
            )
        )
    )
    _, _, pairs = _build_invoice_reconciliation_and_alerts(mst_norm, ledger_type, state, saved_allocs)
    created = 0
    for p in pairs:
        if p["amount"] <= 0:
            continue
        db.add(
            DebtAllocation(
                partner_mst_norm=mst_norm,
                ledger_type=ledger_type,
                invoice_source=p["inv"]["source"],
                invoice_id=p["inv"]["source_id"],
                settlement_source=p["pay"]["source"],
                settlement_id=p["pay"]["source_id"],
                allocated_amount=int(p["amount"]),
                match_mode=p["mode"],
                note="Tự động đối chiếu",
            )
        )
        created += 1
    db.commit()
    return {"created_allocations": created}


def settle_small_cash_invoices(
    db: Session,
    *,
    mst: str,
    ledger_type: str = "ap_331",
    from_date: str = "",
    to_date: str = "",
    max_amount: int = 5_000_000,
    invoice_ids: list[int] | None = None,
    note: str = "",
    created_by: str = "",
    history_from: str = "",
) -> dict[str, Any]:
    """Hach toan thanh toan / thu tien mat cho cac hoa don duoi nguong (mac dinh < 5tr) chua doi tru."""
    mst_norm = normalize_mst(mst)
    detail = get_partner_detail(
        db,
        mst_norm,
        ledger_type=ledger_type,
        from_date=from_date,
        to_date=to_date,
        hide_bank_fees=False,
        history_from=history_from,
    )
    target_ids = set(invoice_ids) if invoice_ids is not None else None
    entry_kind = "cash_payment" if ledger_type == "ap_331" else "cash_receipt"
    ref_prefix = "PC-TM" if ledger_type == "ap_331" else "PT-TM"
    action_label = "Chi tiền mặt" if ledger_type == "ap_331" else "Thu tiền mặt"
    note_clean = note.strip()

    created: list[dict[str, Any]] = []
    for inv in detail["invoices"]:
        if inv["remaining_amount"] <= 0 or inv["amount"] >= max_amount:
            continue
        if from_date and inv["date"] < from_date:
            continue
        if to_date and inv["date"] > to_date:
            continue
        if target_ids is not None and inv["source_id"] not in target_ids:
            continue

        amt = int(inv["remaining_amount"])
        desc = (
            f"{note_clean} ({inv['ref_code']})"[:500]
            if note_clean
            else f"{action_label} HĐ {inv['ref_code']} (< 5tr)"[:500]
        )
        me = DebtManualEntry(
            partner_mst_norm=mst_norm,
            ledger_type=ledger_type,
            entry_date=inv["date"],
            entry_kind=entry_kind,
            amount=amt,
            ref_code=f"{ref_prefix}-{inv['ref_code']}"[:100],
            description=desc,
            created_by=created_by,
        )
        db.add(me)
        db.flush()
        db.add(
            DebtAllocation(
                partner_mst_norm=mst_norm,
                ledger_type=ledger_type,
                invoice_source=inv["source"],
                invoice_id=inv["source_id"],
                settlement_source="manual_entry",
                settlement_id=me.id,
                allocated_amount=amt,
                match_mode="manual",
                note="Thanh toán tiền mặt (< 5tr)",
            )
        )
        created.append({
            "manual_entry_id": me.id,
            "invoice_id": inv["source_id"],
            "ref_code": inv["ref_code"],
            "date": inv["date"],
            "amount": amt,
        })

    db.commit()
    return {
        "mst_norm": mst_norm,
        "ledger_type": ledger_type,
        "settled_count": len(created),
        "settled_total": sum(x["amount"] for x in created),
        "entries": created,
    }


def bulk_settle_small_cash_invoices(
    db: Session,
    *,
    ledger_type: str = "ap_331",
    from_date: str = "",
    to_date: str = "",
    max_amount: int = 5_000_000,
    exclude_msts: set[str] | None = None,
    note: str = "",
    created_by: str = "",
    history_from: str = "",
) -> dict[str, Any]:
    """Hach toan thanh toan tien mat hang loat cho cac hoa don duoi nguong (< 5tr) tren tat ca doi tac dang du no."""
    sync_partner_profiles(db)
    summary = compute_partner_summary(
        db,
        ledger_type=ledger_type,
        from_date=from_date,
        to_date=to_date,
        hide_bank_fees=True,
        history_from=history_from,
    )
    excl = {normalize_mst(m) for m in (exclude_msts or set()) if normalize_mst(m)}
    details: list[dict[str, Any]] = []
    total_count = 0
    total_amount = 0

    for it in summary["items"]:
        if it["closing_net"] <= 0 or it["mst_norm"] in excl:
            continue
        res = settle_small_cash_invoices(
            db,
            mst=it["mst_norm"],
            ledger_type=ledger_type,
            from_date=from_date,
            to_date=to_date,
            max_amount=max_amount,
            note=note,
            created_by=created_by,
            history_from=history_from,
        )
        if res["settled_count"] > 0:
            total_count += res["settled_count"]
            total_amount += res["settled_total"]
            details.append({
                "mst_norm": it["mst_norm"],
                "name": it["name"],
                "settled_count": res["settled_count"],
                "settled_total": res["settled_total"],
            })

    return {
        "ledger_type": ledger_type,
        "from_date": from_date,
        "to_date": to_date,
        "max_amount": max_amount,
        "partners_settled": len(details),
        "settled_count": total_count,
        "settled_total": total_amount,
        "details": details,
    }


def bulk_zero_opening_balances(
    db: Session,
    *,
    as_of_date: str,
    exclude_msts: set[str] | None = None,
    exclude_pairs: set[tuple[str, str]] | None = None,
    source: str = "bctc",
    note: str = "",
    updated_by: str = "",
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Chot so du cuoi ky = 0 tai ngay as_of_date cho toan bo doi tac co phat sinh truoc cutoff (tru danh sach loai tru)."""
    cutoff = (as_of_date or "").strip()
    if not cutoff or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", cutoff):
        raise ValueError("as_of_date phải có định dạng YYYY-MM-DD")

    pairs: set[tuple[str, str]] = set()
    for inv in db.scalars(select(IhoadonInvoice)):
        if _is_valid_sale_invoice(inv) and inv.invoice_date and inv.invoice_date <= cutoff and inv.buyer_tax_code_norm:
            pairs.add((inv.buyer_tax_code_norm, "ar_131"))
    for pinv in db.scalars(select(InvPurchase)):
        if _is_valid_purchase_invoice(pinv) and pinv.ngay and pinv.ngay <= cutoff:
            pmst = normalize_mst(pinv.mst_ban)
            if pmst:
                pairs.add((pmst, "ap_331"))
    for tx in db.scalars(select(BankTransaction).where(BankTransaction.partner_mst_norm != "")):
        if tx.txn_date and tx.txn_date <= cutoff:
            lt = "ar_131" if tx.category in {"partner_ar", "partner_refund_out"} else "ap_331"
            pairs.add((tx.partner_mst_norm, lt))
    for me in db.scalars(select(DebtManualEntry)):
        if me.entry_date and me.entry_date <= cutoff and me.partner_mst_norm:
            pairs.add((me.partner_mst_norm, me.ledger_type))

    norm_excl_msts = {normalize_mst(m) for m in (exclude_msts or set()) if normalize_mst(m)}
    norm_excl_pairs = {
        (normalize_mst(m), lt)
        for m, lt in (exclude_pairs or set())
        if normalize_mst(m)
    }

    created = 0
    updated = 0
    skipped_excluded = 0
    skipped_existing = 0
    note_clean = note.strip()

    for mst_norm, lt in sorted(pairs):
        if mst_norm in norm_excl_msts or (mst_norm, lt) in norm_excl_pairs:
            skipped_excluded += 1
            continue
        existing = db.scalar(
            select(PartnerOpeningBalance).where(
                PartnerOpeningBalance.partner_mst_norm == mst_norm,
                PartnerOpeningBalance.ledger_type == lt,
                PartnerOpeningBalance.as_of_date == cutoff,
            )
        )
        if existing is not None:
            if not overwrite_existing:
                skipped_existing += 1
                continue
            existing.opening_debit = 0
            existing.opening_credit = 0
            existing.source = source
            existing.note = note_clean
            existing.locked = True
            existing.updated_by = updated_by
            updated += 1
        else:
            db.add(
                PartnerOpeningBalance(
                    partner_mst_norm=mst_norm,
                    ledger_type=lt,
                    as_of_date=cutoff,
                    opening_debit=0,
                    opening_credit=0,
                    source=source,
                    note=note_clean,
                    locked=True,
                    updated_by=updated_by,
                )
            )
            created += 1

    db.commit()
    return {
        "as_of_date": cutoff,
        "created": created,
        "updated": updated,
        "skipped_excluded": skipped_excluded,
        "skipped_existing": skipped_existing,
        "total_pre_cutoff_pairs": len(pairs),
    }


def export_debt_excel(
    db: Session,
    *,
    mst: str = "",
    ledger_type: str = "all",
    from_date: str = "",
    to_date: str = "",
    hide_bank_fees: bool = True,
    history_from: str = "",
) -> io.BytesIO:
    wb = Workbook()
    ws_sum = wb.active
    ws_sum.title = "Tong hop Cong no"

    font_title = Font(name="Times New Roman", size=13, bold=True)
    font_hdr = Font(name="Times New Roman", size=11, bold=True, color="FFFFFF")
    font_body = Font(name="Times New Roman", size=11)
    font_bold = Font(name="Times New Roman", size=11, bold=True)
    fill_hdr = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    thin = Side(border_style="thin", color="94A3B8")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    summary = compute_partner_summary(
        db,
        ledger_type=ledger_type,
        from_date=from_date,
        to_date=to_date,
        q=mst,
        hide_bank_fees=hide_bank_fees,
        history_from=history_from,
    )

    ws_sum["A1"] = "BẢNG TỔNG HỢP CÔNG NỢ ĐỐI TÁC THEO MÃ SỐ THUẾ — INUT JSC"
    ws_sum["A1"].font = font_title
    ws_sum["A2"] = f"Kỳ đối chiếu: {_format_date_vn(summary['from_date'])} đến {_format_date_vn(summary['to_date'] or date.today().isoformat())}"
    ws_sum["A2"].font = font_body

    headers = [
        "STT",
        "Mã số thuế",
        "Tên đối tác",
        "Loại sổ",
        "Dư đầu kỳ (VNĐ)",
        "Hóa đơn phát sinh (VNĐ)",
        "Thanh toán ròng (VNĐ)",
        "Dư cuối kỳ (VNĐ)",
        "Trạng thái",
    ]
    for col_i, h in enumerate(headers, 1):
        cell = ws_sum.cell(4, col_i, h)
        cell.font = font_hdr
        cell.fill = fill_hdr
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border

    status_labels = {
        ("ar_131", "owing"): "Khách còn nợ INUT",
        ("ar_131", "credit"): "Khách trả dư / Ứng trước",
        ("ar_131", "settled"): "Đã tất toán",
        ("ap_331", "owing"): "INUT còn nợ NCC",
        ("ap_331", "credit"): "INUT trả trước NCC",
        ("ap_331", "settled"): "Đã tất toán",
    }

    for idx, it in enumerate(summary["items"], 1):
        r = 4 + idx
        vals = [
            idx,
            it["mst_display"],
            it["name"],
            "TK 131 (Phải thu)" if it["ledger_type"] == "ar_131" else "TK 331 (Phải trả)",
            it["opening_net"],
            it["invoices_total"],
            it["net_paid"],
            it["closing_net"],
            status_labels.get((it["ledger_type"], it["status"]), it["status"]),
        ]
        for ci, v in enumerate(vals, 1):
            c = ws_sum.cell(r, ci, v)
            c.font = font_body
            c.border = border
            if ci in {5, 6, 7, 8}:
                c.number_format = "#,##0"
                c.alignment = Alignment(horizontal="right")
            elif ci == 1:
                c.alignment = Alignment(horizontal="center")

    widths = [6, 16, 44, 18, 18, 20, 20, 20, 24]
    for ci, w in enumerate(widths, 1):
        ws_sum.column_dimensions[get_column_letter(ci)].width = w

    if mst:
        lt = "ar_131" if ledger_type == "all" else ledger_type
        detail = get_partner_detail(
            db, mst, ledger_type=lt, from_date=from_date, to_date=to_date, history_from=history_from
        )
        ws_det = wb.create_sheet("So chi tiet")
        ws_det["A1"] = f"SỔ CHI TIẾT CÔNG NỢ: {detail['partner']['name']} (MST: {detail['partner']['mst_display']})"
        ws_det["A1"].font = font_title
        ws_det["A2"] = f"Dư đầu kỳ: {detail['summary']['opening_net']:,}đ | Dư cuối kỳ: {detail['summary']['closing_net']:,}đ"
        ws_det["A2"].font = font_bold

        d_headers = ["Ngày", "Loại", "Số CT / Bút toán", "Diễn giải", "Phát sinh Nợ", "Phát sinh Có", "Lũy kế"]
        for ci, h in enumerate(d_headers, 1):
            c = ws_det.cell(4, ci, h)
            c.font = font_hdr
            c.fill = fill_hdr
            c.alignment = Alignment(horizontal="center")
            c.border = border

        for idx, row in enumerate(detail["ledger_rows"], 1):
            rr = 4 + idx
            vals = [
                row["date_vn"],
                row["entry_type_label"],
                row["ref_code"],
                row["description"],
                row["debit"],
                row["credit"],
                row["running_balance"],
            ]
            for ci, v in enumerate(vals, 1):
                c = ws_det.cell(rr, ci, v)
                c.font = font_body
                c.border = border
                if ci in {5, 6, 7}:
                    c.number_format = "#,##0"
                    c.alignment = Alignment(horizontal="right")

        for ci, w in enumerate([13, 16, 20, 50, 18, 18, 18], 1):
            ws_det.column_dimensions[get_column_letter(ci)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def export_debt_pdf(
    db: Session,
    settings: Settings,
    mst: str,
    *,
    ledger_type: str = "ar_131",
    from_date: str = "",
    to_date: str = "",
    note: str = "",
    history_from: str = "",
) -> dict[str, Any]:
    """Ket xuat Bien ban Doi chieu Cong no PDF, luu vao kho Document de ky so ngay."""
    from .bbbg import _logo_data_uri, default_ben_a

    detail = get_partner_detail(
        db,
        mst,
        ledger_type=ledger_type,
        from_date=from_date,
        to_date=to_date,
        history_from=history_from,
    )
    s = detail["summary"]
    partner = detail["partner"]
    closing_net = int(s["closing_net"])
    closing_abs = abs(closing_net)

    if ledger_type == "ar_131":
        account_code = "131"
        account_label = "Phải thu của khách hàng"
        debit_label = "Phát sinh tăng phải thu (HĐ bán ra & hoàn tiền thừa)"
        credit_label = "Phát sinh giảm phải thu (Thanh toán / Thu tiền)"
        if s["opening_net"] > 0:
            opening_label = "Bên B còn nợ Bên A"
        elif s["opening_net"] < 0:
            opening_label = "Bên B ứng trước / trả dư Bên A"
        else:
            opening_label = "Số dư bằng 0"
        if closing_net > 0:
            closing_label = "Bên B còn phải thanh toán cho Bên A"
            conclusion = "Bên B còn nợ Bên A"
        elif closing_net < 0:
            closing_label = "Bên A đang nhận dư / Bên B ứng trước"
            conclusion = "Bên A đang thu dư / Bên B ứng trước Bên A"
        else:
            closing_label = "Hai bên đã tất toán hết công nợ"
            conclusion = "hai bên không còn dư nợ, số dư bằng"
    else:
        account_code = "331"
        account_label = "Phải trả người bán"
        debit_label = "Phát sinh giảm phải trả (Bên A đã thanh toán)"
        credit_label = "Phát sinh tăng phải trả (HĐ mua hàng hóa / dịch vụ)"
        opening_label = "Bên A còn nợ Bên B" if s["opening_net"] > 0 else ("Bên A trả trước Bên B" if s["opening_net"] < 0 else "Số dư bằng 0")
        if closing_net > 0:
            closing_label = "Bên A còn phải trả cho Bên B"
            conclusion = "Bên A còn nợ Bên B"
        elif closing_net < 0:
            closing_label = "Bên A đang trả trước / đặt cọc cho Bên B"
            conclusion = "Bên A đang trả trước / đặt cọc cho Bên B"
        else:
            closing_label = "Hai bên đã tất toán hết công nợ"
            conclusion = "hai bên không còn dư nợ, số dư bằng"

    basis_labels = {
        "locked_anchor": f"chốt sổ tại {_format_date_vn(s['anchor_date'])}",
        "auto_from_statements_start": f"lũy kế từ sao kê {_format_date_vn(s['anchor_date'])}",
        "all_history": "toàn bộ lịch sử",
        "custom_history_from": f"từ {_format_date_vn(s['anchor_date'])}",
        "no_statements_yet": "chưa nạp sao kê",
    }

    today = date.today()
    eff_to = to_date or today.isoformat()
    ctx = {
        "ben_a": default_ben_a(settings),
        "partner": partner,
        "noi_lap": settings.default_location or "Đắk Lắk",
        "ngay": {"day": today.day, "month": today.month, "year": today.year},
        "account_code": account_code,
        "account_label": account_label,
        "from_date_vn": _format_date_vn(s["from_date"]),
        "to_date_vn": _format_date_vn(eff_to),
        "note": note.strip(),
        "logo_data_uri": _logo_data_uri(settings),
        "ledger_rows": detail["ledger_rows"],
        "summary": {
            "opening_net": s["opening_net"],
            "opening_label": opening_label,
            "opening_basis_label": basis_labels.get(s["opening_basis"], s["opening_basis"]),
            "period_debit": s["period_debit"],
            "period_credit": s["period_credit"],
            "debit_label": debit_label,
            "credit_label": credit_label,
            "debit_sub": f"Gồm {s['invoice_count']} HĐ" if ledger_type == "ar_131" else "Chuyển khoản & bù trừ",
            "credit_sub": "Chuyển khoản ngân hàng & bù trừ" if ledger_type == "ar_131" else f"Gồm {s['invoice_count']} HĐ",
            "closing_net": closing_net,
            "closing_abs": closing_abs,
            "closing_label": closing_label,
            "conclusion_sentence": conclusion,
            "closing_words": money.so_tien_bang_chu(closing_abs),
        },
    }

    html = _PDF_ENV.get_template("doi_chieu_cong_no.html").render(**ctx)
    pdf_bytes = HTML(string=html).write_pdf()
    doc_id = storage.save_upload(pdf_bytes, ".pdf")
    slug = re.sub(r"[^a-z0-9]+", "-", normalize_text(partner["name"]))[:48].strip("-") or partner["mst_norm"]
    filename = f"bien-ban-doi-chieu-cong-no-{slug}-{eff_to}.pdf"

    doc = Document(
        doc_id=doc_id,
        filename=filename,
        doc_type="doi_chieu_cong_no",
        customer_id=partner["customer_id"],
        signed=False,
        note=f"Biên bản đối chiếu công nợ TK {account_code} · MST {partner['mst_display']} · Kỳ {ctx['from_date_vn']}–{ctx['to_date_vn']} · Dư cuối: {money.vnd(closing_net)}đ",
        source_system="partner_debt",
        source_external_id=f"{partner['mst_norm']}:{ledger_type}:{s['from_date']}:{eff_to}",
        source_synced_at=datetime.now(timezone.utc),
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    return {
        "document_id": doc.id,
        "doc_id": doc.doc_id,
        "filename": doc.filename,
        "customer_id": doc.customer_id,
    }


def _extract_payroll_month(description: str, txn_date: str) -> str:
    """Trich xuat ky luong YYYY-MM tu dien giai sao ke (vd: t12-2025, 06 2026, thang 11 nam 2025)."""
    d = normalize_text(description)
    m = re.search(r"\bt(0?[1-9]|1[0-2])\s*[-/ ]\s*(20\d{2})\b", d)
    if m:
        return f"{m.group(2)}-{int(m.group(1)):02d}"
    m = re.search(r"\bthang\s*(0?[1-9]|1[0-2])\s*(?:nam\s*)?(20\d{2})\b", d)
    if m:
        return f"{m.group(2)}-{int(m.group(1)):02d}"
    m = re.search(r"(?:luong|thuong)\s+(0?[1-9]|1[0-2])\s*[-/ ]\s*(20\d{2})\b", d)
    if m:
        return f"{m.group(2)}-{int(m.group(1)):02d}"
    return (txn_date or "")[:7]


def compute_individuals_summary(
    db: Session,
    *,
    from_date: str = "",
    to_date: str = "",
    q: str = "",
) -> dict[str, Any]:
    """Doi chieu chi tiet Hop dong Giao khoan (HDGK) & Luong Hop dong Lao dong (TK 334)."""
    if not from_date:
        from_date = f"{date.today().year}-01-01"
    eff_to = to_date or "9999-12-31"
    from_ym = from_date[:7]
    to_ym = eff_to[:7]
    q_norm = normalize_text(q)

    # ── 1. Piecework Contracts (HDGK) vs Bank Transactions ('piecework') ──
    all_contracts = [
        c
        for c in db.scalars(select(PieceworkContract).order_by(PieceworkContract.contract_date.asc(), PieceworkContract.id.asc()))
        if (c.status or "").lower() != "cancelled" and normalize_text(c.worker_name) != "test"
    ]
    period_contracts = [
        c
        for c in all_contracts
        if not c.contract_date or (from_date <= c.contract_date <= eff_to)
    ]
    piecework_only = [c for c in period_contracts if (c.contract_type or "").lower() != "mua_ban_ca_nhan"]
    personal_sales = [c for c in period_contracts if (c.contract_type or "").lower() == "mua_ban_ca_nhan"]

    pw_txs = list(
        db.scalars(
            select(BankTransaction)
            .where(BankTransaction.category == "piecework")
            .order_by(BankTransaction.txn_date.asc(), BankTransaction.id.asc())
        )
    )
    in_period_pw_txs = [
        t for t in pw_txs if (not t.txn_date) or (from_date <= t.txn_date <= eff_to)
    ]

    used_tx_ids: set[int] = set()
    contract_rows: list[dict[str, Any]] = []

    def _match_txs_for_contract(
        c: PieceworkContract,
        pool: list[BankTransaction],
        pool_used: set[int],
        pass_mode: str,
        *,
        is_credit: bool = False,
    ) -> list[BankTransaction]:
        hits: list[BankTransaction] = []
        code_tok = _piecework_code_token(c.contract_code)
        w_norm = normalize_text(c.worker_name)
        w_acct = re.sub(r"\s+", "", c.worker_bank_account or "")
        c_net = int(round(c.net_amount or 0))

        for t in pool:
            tx_amt = int(t.credit_amount if is_credit else t.debit_amount or 0)
            if t.id in pool_used or tx_amt <= 0:
                continue
            t_desc = normalize_text(t.description)
            t_desc_ns = re.sub(r"\s+", "", t_desc)
            t_name = normalize_text(t.counterparty_name)
            t_acct = re.sub(r"\s+", "", t.counterparty_account or "")
            if pass_mode == "code":
                if len(code_tok) >= 6 and code_tok in t_desc_ns:
                    hits.append(t)
                    pool_used.add(t.id)
            else:
                name_ok = len(w_norm) >= 5 and (_word_match(t_name, w_norm) or _word_match(t_desc, w_norm))
                acct_ok = bool(w_acct and len(w_acct) >= 6 and t_acct == w_acct)
                amt_ok = c_net > 0 and tx_amt == c_net
                date_ok = (not c.contract_date) or (not t.txn_date) or (t.txn_date >= c.contract_date)
                if name_ok and (acct_ok or amt_ok) and date_ok:
                    hits.append(t)
                    pool_used.add(t.id)
                    break
        return hits

    # Pass 1: match by exact contract code prefix across all contracts first
    matched_by_cid: dict[int, list[BankTransaction]] = {}
    for c in piecework_only:
        matched_by_cid[c.id] = _match_txs_for_contract(c, pw_txs, used_tx_ids, "code", is_credit=False)
    # Pass 2: fallback match by worker + bank account + exact amount
    for c in piecework_only:
        if not matched_by_cid[c.id]:
            extra = _match_txs_for_contract(c, pw_txs, used_tx_ids, "worker_amt", is_credit=False)
            if extra:
                matched_by_cid[c.id].extend(extra)

    workers_map: dict[str, dict[str, Any]] = {}
    piecework_total_net = 0
    piecework_paid_total = 0
    piecework_owing_total = 0

    for c in piecework_only:
        c_gross = int(round(c.total_amount or 0))
        c_tax = int(round(c.tax_amount or 0))
        c_net = int(round(c.net_amount or 0))
        tx_hits = matched_by_cid.get(c.id, [])
        paid_bank = sum(int(t.debit_amount or 0) for t in tx_hits if (not t.txn_date) or t.txn_date <= eff_to)
        paid_cash = c_net if (c.payment_method == "cash" and (c.status or "").lower() == "completed" and paid_bank == 0) else 0
        paid_total = paid_bank + paid_cash
        remaining = c_net - paid_total
        if remaining == 0:
            c_status = "paid"
        elif paid_total > 0 and remaining > 0:
            c_status = "partial"
        elif remaining < 0:
            c_status = "overpaid"
        else:
            c_status = "unpaid"

        row_item = {
            "contract_id": c.id,
            "contract_code": c.contract_code,
            "contract_type": c.contract_type,
            "contract_date": c.contract_date,
            "date_vn": _format_date_vn(c.contract_date),
            "title": c.title or c.project_name or c.contract_code,
            "payment_method": c.payment_method or "bank_transfer",
            "doc_status": c.status,
            "gross_amount": c_gross,
            "tax_amount": c_tax,
            "net_amount": c_net,
            "paid_bank": paid_bank,
            "paid_cash": paid_cash,
            "paid_total": paid_total,
            "remaining_amount": remaining,
            "status": c_status,
            "matched_txs": [
                {
                    "id": t.id,
                    "txn_date": t.txn_date,
                    "date_vn": _format_date_vn(t.txn_date),
                    "reference_number": t.reference_number,
                    "amount": int(t.debit_amount or 0),
                    "description": t.description,
                }
                for t in tx_hits
            ],
        }
        contract_rows.append(row_item)

        wkey = (c.worker_id_card or "").strip() or normalize_mst(c.worker_tax_code) or normalize_text(c.worker_name)
        w = workers_map.setdefault(
            wkey,
            {
                "worker_key": wkey,
                "name": c.worker_name,
                "id_card": c.worker_id_card or "",
                "tax_code": c.worker_tax_code or "",
                "bank_account": c.worker_bank_account or "",
                "bank_name": c.worker_bank_name or "",
                "contract_count": 0,
                "total_gross": 0,
                "total_tax": 0,
                "total_net": 0,
                "paid_bank": 0,
                "paid_cash": 0,
                "paid_total": 0,
                "closing_net": 0,
                "pending_docs_count": 0,
                "contracts": [],
            },
        )
        if not w["bank_account"] and c.worker_bank_account:
            w["bank_account"] = c.worker_bank_account
            w["bank_name"] = c.worker_bank_name or w["bank_name"]
        w["contract_count"] += 1
        w["total_gross"] += c_gross
        w["total_tax"] += c_tax
        w["total_net"] += c_net
        w["paid_bank"] += paid_bank
        w["paid_cash"] += paid_cash
        w["paid_total"] += paid_total
        w["closing_net"] += remaining
        if (c.status or "").lower() != "completed":
            w["pending_docs_count"] += 1
        w["contracts"].append(row_item)

    unmatched_piecework_txs = [
        {
            "id": t.id,
            "txn_date": t.txn_date,
            "date_vn": _format_date_vn(t.txn_date),
            "reference_number": t.reference_number,
            "counterparty_account": t.counterparty_account,
            "counterparty_name": t.counterparty_name,
            "description": t.description,
            "amount": int(t.debit_amount or 0),
        }
        for t in in_period_pw_txs
        if t.id not in used_tx_ids and int(t.debit_amount or 0) > 0
    ]

    piecework_workers = []
    for w in workers_map.values():
        w["status"] = "owing" if w["closing_net"] > 0 else ("overpaid" if w["closing_net"] < 0 else "settled")
        if q_norm:
            hay = " ".join([
                normalize_text(w["name"]),
                normalize_text(w["id_card"]),
                normalize_text(w["tax_code"]),
                normalize_text(w["bank_account"]),
                " ".join(normalize_text(c["contract_code"]) for c in w["contracts"]),
            ])
            if q_norm not in hay:
                continue
        piecework_total_net += w["total_net"]
        piecework_paid_total += w["paid_total"]
        if w["closing_net"] > 0:
            piecework_owing_total += w["closing_net"]
        piecework_workers.append(w)

    piecework_workers.sort(key=lambda x: (abs(x["closing_net"]), x["total_net"]), reverse=True)

    # ── 2. Payroll Labor Contracts (TK 334) ──
    employees = list(db.scalars(select(PayrollEmployee).order_by(PayrollEmployee.id.asc())))
    statements_by_emp: dict[int, list[PayrollStatement]] = {}
    for st in db.scalars(select(PayrollStatement).where(PayrollStatement.is_current == True).order_by(PayrollStatement.month.asc())):  # noqa: E712
        statements_by_emp.setdefault(st.employee_id, []).append(st)

    all_payroll_txs = list(
        db.scalars(
            select(BankTransaction)
            .where(BankTransaction.category.in_(["payroll", "payroll_refund"]))
            .order_by(BankTransaction.txn_date.asc(), BankTransaction.id.asc())
        )
    )

    emp_norms: list[tuple[int, str]] = [
        (e.id, normalize_text(e.name))
        for e in employees
        if normalize_text(e.name) not in {"", "thu viec", "tong a + b"}
    ]

    # Build primary employee -> bank accounts from debit payroll transactions
    emp_accounts: dict[int, set[str]] = {}
    emp_id_by_tx: dict[int, int] = {}
    for tx in all_payroll_txs:
        t_name = normalize_text(tx.counterparty_name)
        t_desc = normalize_text(tx.description)
        t_acct = re.sub(r"\s+", "", tx.counterparty_account or "")
        matched_eid: int | None = None
        for eid, ename in emp_norms:
            if ename and (_word_match(t_name, ename) or _word_match(t_desc, ename)):
                matched_eid = eid
                break
        if matched_eid is not None:
            emp_id_by_tx[tx.id] = matched_eid
            if t_acct and tx.debit_amount > 0:
                emp_accounts.setdefault(matched_eid, set()).add(t_acct)

    # Second pass by learned bank account for credits/refunds where counterparty_name may be blank
    acct_to_eid: dict[str, int] = {}
    for eid, accts in emp_accounts.items():
        for ac in accts:
            acct_to_eid.setdefault(ac, eid)
    for tx in all_payroll_txs:
        if tx.id not in emp_id_by_tx:
            t_acct = re.sub(r"\s+", "", tx.counterparty_account or "")
            if t_acct and t_acct in acct_to_eid:
                emp_id_by_tx[tx.id] = acct_to_eid[t_acct]

    txs_by_emp: dict[int, list[BankTransaction]] = {}
    for tx in all_payroll_txs:
        eid = emp_id_by_tx.get(tx.id)
        if eid is not None:
            txs_by_emp.setdefault(eid, []).append(tx)

    payroll_employees: list[dict[str, Any]] = []
    payroll_total_net_payable = 0
    payroll_paid_for_period = 0
    payroll_prior_period_paid = 0
    payroll_owing_total = 0

    for emp in employees:
        if normalize_text(emp.name) in {"", "thu viec", "tong a + b"}:
            continue
        emp_sts = [
            s for s in statements_by_emp.get(emp.id, [])
            if from_ym <= s.month <= to_ym
        ]
        emp_period_txs = [
            t for t in txs_by_emp.get(emp.id, [])
            if (not t.txn_date) or (from_date <= t.txn_date <= eff_to)
        ]
        if not emp_sts and not emp_period_txs:
            continue

        total_gross = sum(int(round(s.gross_income or 0)) for s in emp_sts)
        total_pit = sum(int(round(s.pit_withheld or 0)) for s in emp_sts)
        total_net_payable = sum(int(round(s.net_payable or 0)) for s in emp_sts)

        stmt_by_ym: dict[str, int] = {}
        for s in emp_sts:
            stmt_by_ym[s.month] = stmt_by_ym.get(s.month, 0) + int(round(s.net_payable or 0))

        paid_in_period_net = 0
        prior_period_paid = 0
        refund_total = 0
        paid_by_ym: dict[str, int] = {}
        refs_by_ym: dict[str, list[str]] = {}
        tx_rows: list[dict[str, Any]] = []

        for t in emp_period_txs:
            target_ym = _extract_payroll_month(t.description, t.txn_date)
            dr = int(t.debit_amount or 0)
            cr = int(t.credit_amount or 0)
            net_out = dr - cr
            if cr > 0:
                refund_total += cr
            if target_ym < from_ym and t.category != "payroll_refund":
                prior_period_paid += net_out
                bucket = "prior_period"
            else:
                paid_in_period_net += net_out
                paid_by_ym[target_ym] = paid_by_ym.get(target_ym, 0) + net_out
                refs_by_ym.setdefault(target_ym, []).append(
                    f"{t.reference_number or 'CK'} ({_format_date_vn(t.txn_date)})"
                )
                bucket = "in_period"

            tx_rows.append({
                "id": t.id,
                "txn_date": t.txn_date,
                "date_vn": _format_date_vn(t.txn_date),
                "target_month": target_ym,
                "bucket": bucket,
                "category": t.category,
                "reference_number": t.reference_number,
                "description": t.description,
                "debit_amount": dr,
                "credit_amount": cr,
            })

        months = sorted(set(stmt_by_ym.keys()) | set(paid_by_ym.keys()))
        monthly_rows = []
        for ym in months:
            st_amt = stmt_by_ym.get(ym, 0)
            pd_amt = paid_by_ym.get(ym, 0)
            monthly_rows.append({
                "month": ym,
                "statement_net": st_amt,
                "paid_net": pd_amt,
                "diff": st_amt - pd_amt,
                "tx_refs": refs_by_ym.get(ym, []),
            })

        if len(emp_sts) > 0:
            closing_net = total_net_payable - paid_in_period_net
            basis = "statements_matched"
            emp_status = "owing" if closing_net > 0 else ("overpaid" if closing_net < 0 else "settled")
        else:
            closing_net = 0
            basis = "bank_only_no_statements"
            emp_status = "bank_only"

        accts = sorted(emp_accounts.get(emp.id, set()))
        emp_item = {
            "employee_id": emp.id,
            "code": emp.code,
            "name": emp.name,
            "position": emp.position or "NV",
            "bank_account": accts[0] if accts else "",
            "statement_months": len(emp_sts),
            "basis": basis,
            "total_gross": total_gross,
            "total_pit": total_pit,
            "total_net_payable": total_net_payable,
            "paid_for_period": paid_in_period_net,
            "prior_period_paid": prior_period_paid,
            "refund_total": refund_total,
            "closing_net": closing_net,
            "status": emp_status,
            "monthly_rows": monthly_rows,
            "transactions": tx_rows,
        }

        if q_norm:
            hay = f"{normalize_text(emp.name)} {normalize_text(emp.code)} {emp_item['bank_account']}"
            if q_norm not in hay:
                continue

        payroll_total_net_payable += total_net_payable
        payroll_paid_for_period += paid_in_period_net
        payroll_prior_period_paid += prior_period_paid
        if closing_net > 0:
            payroll_owing_total += closing_net
        payroll_employees.append(emp_item)

    # ── 3. Personal Sales Contracts (mua_ban_ca_nhan -> AR 131 from individual buyers) ──
    ps_txs = list(
        db.scalars(
            select(BankTransaction)
            .where(BankTransaction.category.in_(["personal_sale_ar", "unclassified"]), BankTransaction.credit_amount > 0)
            .order_by(BankTransaction.txn_date.asc(), BankTransaction.id.asc())
        )
    )
    used_ps_ids: set[int] = set()
    ps_matched_by_cid: dict[int, list[BankTransaction]] = {}
    for c in personal_sales:
        ps_matched_by_cid[c.id] = _match_txs_for_contract(c, ps_txs, used_ps_ids, "code", is_credit=True)
    for c in personal_sales:
        if not ps_matched_by_cid[c.id]:
            extra = _match_txs_for_contract(c, ps_txs, used_ps_ids, "worker_amt", is_credit=True)
            if extra:
                ps_matched_by_cid[c.id].extend(extra)

    buyers_map: dict[str, dict[str, Any]] = {}
    for c in personal_sales:
        c_gross = int(round(c.total_amount or 0))
        c_tax = int(round(c.tax_amount or 0))
        c_net = int(round(c.net_amount or 0))
        tx_hits = ps_matched_by_cid.get(c.id, [])
        collected_bank = sum(int(t.credit_amount or 0) for t in tx_hits if (not t.txn_date) or t.txn_date <= eff_to)
        collected_cash = c_net if (c.payment_method == "cash" and (c.status or "").lower() == "completed" and collected_bank == 0) else 0
        collected_total = collected_bank + collected_cash
        remaining = c_net - collected_total
        c_status = "paid" if remaining == 0 else ("partial" if collected_total > 0 and remaining > 0 else ("overpaid" if remaining < 0 else "unpaid"))

        row_item = {
            "contract_id": c.id,
            "contract_code": c.contract_code,
            "contract_type": c.contract_type,
            "contract_date": c.contract_date,
            "date_vn": _format_date_vn(c.contract_date),
            "project_name": c.project_name or "",
            "title": c.title or c.project_name or c.contract_code,
            "payment_method": c.payment_method or "bank_transfer",
            "doc_status": c.status,
            "gross_amount": c_gross,
            "tax_amount": c_tax,
            "net_amount": c_net,
            "paid_bank": collected_bank,
            "paid_cash": collected_cash,
            "paid_total": collected_total,
            "remaining_amount": remaining,
            "status": c_status,
            "matched_txs": [
                {
                    "id": t.id,
                    "txn_date": t.txn_date,
                    "date_vn": _format_date_vn(t.txn_date),
                    "reference_number": t.reference_number,
                    "amount": int(t.credit_amount or 0),
                    "description": t.description,
                }
                for t in tx_hits
            ],
        }

        bkey = (c.worker_id_card or "").strip() or normalize_mst(c.worker_tax_code) or normalize_text(c.worker_name)
        b = buyers_map.setdefault(
            bkey,
            {
                "buyer_key": bkey,
                "name": c.worker_name,
                "project_name": c.project_name or "",
                "id_card": c.worker_id_card or "",
                "tax_code": c.worker_tax_code or "",
                "bank_account": c.worker_bank_account or "",
                "bank_name": c.worker_bank_name or "",
                "contract_count": 0,
                "total_value": 0,
                "collected_bank": 0,
                "collected_cash": 0,
                "collected_total": 0,
                "closing_net": 0,
                "pending_docs_count": 0,
                "contracts": [],
            },
        )
        b["contract_count"] += 1
        b["total_value"] += c_net
        b["collected_bank"] += collected_bank
        b["collected_cash"] += collected_cash
        b["collected_total"] += collected_total
        b["closing_net"] += remaining
        if (c.status or "").lower() != "completed":
            b["pending_docs_count"] += 1
        b["contracts"].append(row_item)

    personal_sales_buyers: list[dict[str, Any]] = []
    personal_sales_total = 0
    personal_sales_collected = 0
    personal_sales_receivable = 0
    for b in buyers_map.values():
        b["status"] = "owing" if b["closing_net"] > 0 else ("overpaid" if b["closing_net"] < 0 else "settled")
        if q_norm:
            hay = " ".join([
                normalize_text(b["name"]),
                normalize_text(b["project_name"]),
                normalize_text(b["id_card"]),
                normalize_text(b["bank_account"]),
                " ".join(normalize_text(c["contract_code"]) for c in b["contracts"]),
            ])
            if q_norm not in hay:
                continue
        personal_sales_total += b["total_value"]
        personal_sales_collected += b["collected_total"]
        if b["closing_net"] > 0:
            personal_sales_receivable += b["closing_net"]
        personal_sales_buyers.append(b)
    personal_sales_buyers.sort(key=lambda x: (abs(x["closing_net"]), x["total_value"]), reverse=True)

    return {
        "from_date": from_date,
        "to_date": to_date,
        "kpi": {
            "piecework_total_net": piecework_total_net,
            "piecework_paid_total": piecework_paid_total,
            "piecework_owing_total": piecework_owing_total,
            "piecework_worker_count": len(piecework_workers),
            "piecework_contract_count": sum(w["contract_count"] for w in piecework_workers),
            "personal_sales_total": personal_sales_total,
            "personal_sales_collected": personal_sales_collected,
            "personal_sales_receivable": personal_sales_receivable,
            "personal_sales_buyer_count": len(personal_sales_buyers),
            "personal_sales_contract_count": sum(b["contract_count"] for b in personal_sales_buyers),
            "payroll_total_net_payable": payroll_total_net_payable,
            "payroll_paid_for_period": payroll_paid_for_period,
            "payroll_prior_period_paid": payroll_prior_period_paid,
            "payroll_owing_total": payroll_owing_total,
            "payroll_employee_count": len(payroll_employees),
            "total_individual_owing": piecework_owing_total + payroll_owing_total,
        },
        "piecework_workers": piecework_workers,
        "unmatched_piecework_txs": unmatched_piecework_txs,
        "personal_sales_buyers": personal_sales_buyers,
        "payroll_employees": payroll_employees,
    }


def _card_tx_payload(tx: BankTransaction, meta: dict[str, Any], is_credit: bool) -> dict[str, Any]:
    return {
        "id": tx.id,
        "txn_date": tx.txn_date,
        "actual_date": meta["actual_date"] or tx.txn_date,
        "amount": int(tx.credit_amount if is_credit else tx.debit_amount),
        "reference_number": tx.reference_number or "",
        "account_number": tx.account_number or "",
        "counterparty_account": tx.counterparty_account or "",
        "description": tx.description or "",
        "card_mask": meta["card_mask"],
        "channel": meta["channel"],
        "merchant_key": meta["merchant_key"],
        "merchant_name": meta["merchant_name"],
        "app_code": meta["app_code"],
        "arn": meta["arn"],
        "tid": meta["tid"],
    }


def _in_iso_period(dt: str, from_date: str, to_date: str) -> bool:
    if from_date and dt < from_date:
        return False
    if to_date and dt > to_date:
        return False
    return True


def compute_card_reconciliation(
    db: Session,
    *,
    from_date: str = "",
    to_date: str = "",
    q: str = "",
) -> dict[str, Any]:
    """Doi chieu chi tieu the doanh nghiệp (POS/Internet) va cac giao dich hoan the tuong ung."""
    if not from_date:
        from_date = f"{date.today().year}-01-01"
    if not to_date:
        to_date = f"{date.today().year}-12-31"

    rows = list(
        db.scalars(
            select(BankTransaction)
            .where(BankTransaction.category.in_(("card_payment", "card_refund")))
            .order_by(BankTransaction.txn_date.asc(), BankTransaction.id.asc())
        )
    )

    debits: list[tuple[BankTransaction, dict[str, Any]]] = []
    credits: list[tuple[BankTransaction, dict[str, Any]]] = []
    for tx in rows:
        meta = _parse_card_tx_meta(tx)
        if tx.category == "card_payment" and tx.debit_amount > 0:
            debits.append((tx, meta))
        elif tx.category == "card_refund" and tx.credit_amount > 0:
            credits.append((tx, meta))

    used_debits: set[int] = set()
    used_credits: set[int] = set()
    all_pairs: list[dict[str, Any]] = []

    for cr_idx, (cr, cr_meta) in enumerate(credits):
        try:
            cr_dt = date.fromisoformat(cr.txn_date)
        except ValueError:
            continue
        cr_amt = int(cr.credit_amount)
        cr_mask = cr_meta["card_mask"]
        cr_mkey = cr_meta["merchant_key"]

        matched_idx: int | None = None
        matched_days = 0
        for dr_idx, (dr, dr_meta) in enumerate(debits):
            if dr_idx in used_debits:
                continue
            if int(dr.debit_amount) != cr_amt:
                continue
            try:
                dr_dt = date.fromisoformat(dr.txn_date)
            except ValueError:
                continue
            days = (cr_dt - dr_dt).days
            if days < 0 or days > 45:
                continue
            dr_mask = dr_meta["card_mask"]
            if cr_mask and dr_mask and cr_mask != dr_mask:
                continue
            dr_mkey = dr_meta["merchant_key"]
            if cr_mkey and dr_mkey and cr_mkey != dr_mkey and cr_mkey not in dr_mkey and dr_mkey not in cr_mkey:
                continue
            matched_idx = dr_idx
            matched_days = days
            break

        if matched_idx is not None:
            used_debits.add(matched_idx)
            used_credits.add(cr_idx)
            dr, dr_meta = debits[matched_idx]
            all_pairs.append({
                "pair_id": f"{dr.id}-{cr.id}",
                "merchant_key": dr_meta["merchant_key"] or cr_meta["merchant_key"] or "card",
                "merchant_name": dr_meta["merchant_name"] or cr_meta["merchant_name"] or "Thẻ doanh nghiệp",
                "card_mask": dr_meta["card_mask"] or cr_meta["card_mask"],
                "channel": dr_meta["channel"] if dr_meta["channel"] in ("pos", "internet") else "card",
                "amount": cr_amt,
                "days_to_refund": matched_days,
                "debit_tx": _card_tx_payload(dr, dr_meta, is_credit=False),
                "refund_tx": _card_tx_payload(cr, cr_meta, is_credit=True),
            })

    q_norm = normalize_text(q)

    def _matches_q_tx(item: dict[str, Any]) -> bool:
        if not q_norm:
            return True
        hay = normalize_text(
            " ".join([
                item.get("merchant_name", ""),
                item.get("card_mask", ""),
                item.get("description", ""),
                item.get("reference_number", ""),
                item.get("app_code", ""),
                item.get("arn", ""),
            ])
        )
        return q_norm in hay

    period_pairs = [
        p
        for p in all_pairs
        if (
            _in_iso_period(p["debit_tx"]["txn_date"], from_date, to_date)
            or _in_iso_period(p["refund_tx"]["txn_date"], from_date, to_date)
        )
        and (not q_norm or _matches_q_tx(p["debit_tx"]) or _matches_q_tx(p["refund_tx"]))
    ]
    open_debits = [
        _card_tx_payload(dr, dr_meta, is_credit=False)
        for idx, (dr, dr_meta) in enumerate(debits)
        if idx not in used_debits and _in_iso_period(dr.txn_date, from_date, to_date)
    ]
    open_debits = [d for d in open_debits if _matches_q_tx(d)]

    unmatched_refunds = [
        _card_tx_payload(cr, cr_meta, is_credit=True)
        for idx, (cr, cr_meta) in enumerate(credits)
        if idx not in used_credits and _in_iso_period(cr.txn_date, from_date, to_date)
    ]
    unmatched_refunds = [c for c in unmatched_refunds if _matches_q_tx(c)]

    merchant_buckets: dict[tuple[str, str], dict[str, Any]] = {}

    def _bucket(mkey: str, mname: str, mask: str) -> dict[str, Any]:
        k = (mkey or "card", mask or "")
        b = merchant_buckets.get(k)
        if b is None:
            b = {
                "merchant_key": k[0],
                "merchant_name": mname or "Thẻ doanh nghiệp",
                "card_mask": mask,
                "channels": set(),
                "debit_count": 0,
                "debit_total": 0,
                "refund_count": 0,
                "refund_total": 0,
                "paired_count": 0,
                "paired_total": 0,
            }
            merchant_buckets[k] = b
        return b

    for p in period_pairs:
        b = _bucket(p["merchant_key"], p["merchant_name"], p["card_mask"])
        b["channels"].add(p["channel"])
        b["debit_count"] += 1
        b["debit_total"] += p["amount"]
        b["refund_count"] += 1
        b["refund_total"] += p["amount"]
        b["paired_count"] += 1
        b["paired_total"] += p["amount"]

    for d in open_debits:
        b = _bucket(d["merchant_key"], d["merchant_name"], d["card_mask"])
        b["channels"].add(d["channel"])
        b["debit_count"] += 1
        b["debit_total"] += d["amount"]

    for c in unmatched_refunds:
        b = _bucket(c["merchant_key"], c["merchant_name"], c["card_mask"])
        b["channels"].add(c["channel"])
        b["refund_count"] += 1
        b["refund_total"] += c["amount"]

    merchants: list[dict[str, Any]] = []
    for b in merchant_buckets.values():
        net_spend = b["debit_total"] - b["refund_total"]
        if net_spend == 0 and b["debit_total"] > 0:
            st = "refunded_all"
        elif net_spend > 0:
            st = "net_spend"
        else:
            st = "credit_excess"
        merchants.append({
            "merchant_key": b["merchant_key"],
            "merchant_name": b["merchant_name"],
            "card_mask": b["card_mask"],
            "channels": sorted(ch for ch in b["channels"] if ch),
            "debit_count": b["debit_count"],
            "debit_total": b["debit_total"],
            "refund_count": b["refund_count"],
            "refund_total": b["refund_total"],
            "paired_count": b["paired_count"],
            "paired_total": b["paired_total"],
            "net_spend": net_spend,
            "status": st,
        })

    merchants.sort(key=lambda m: (-m["debit_total"], m["merchant_name"]))
    period_pairs.sort(key=lambda p: (p["refund_tx"]["txn_date"], p["debit_tx"]["txn_date"], p["pair_id"]), reverse=True)
    open_debits.sort(key=lambda d: (d["txn_date"], d["id"]), reverse=True)
    unmatched_refunds.sort(key=lambda c: (c["txn_date"], c["id"]), reverse=True)

    debit_total = sum(p["amount"] for p in period_pairs) + sum(d["amount"] for d in open_debits)
    refund_total = sum(p["amount"] for p in period_pairs) + sum(c["amount"] for c in unmatched_refunds)
    paired_total = sum(p["amount"] for p in period_pairs)

    return {
        "from_date": from_date,
        "to_date": to_date,
        "kpi": {
            "debit_count": len(period_pairs) + len(open_debits),
            "debit_total": debit_total,
            "refund_count": len(period_pairs) + len(unmatched_refunds),
            "refund_total": refund_total,
            "paired_count": len(period_pairs),
            "paired_total": paired_total,
            "net_spend_total": debit_total - refund_total,
            "unmatched_refund_count": len(unmatched_refunds),
        },
        "merchants": merchants,
        "pairs": period_pairs,
        "open_debits": open_debits,
        "unmatched_refunds": unmatched_refunds,
    }


def _decl_invoice_tokens(so_hoa_don: str) -> list[str]:
    clean = re.sub(r"^\s*A\s*[-–—]\s*", "", (so_hoa_don or "").strip(), flags=re.IGNORECASE)
    if not clean:
        return []
    parts = [p.strip() for p in re.split(r"[/\s]+", clean) if p.strip()]
    tokens: list[str] = []
    full_ns = re.sub(r"[^a-z0-9]", "", normalize_text(clean))
    if len(full_ns) >= 6:
        tokens.append(full_ns)
    for part in reversed(parts):
        tok = re.sub(r"[^a-z0-9]", "", normalize_text(part))
        if len(tok) >= 6 and tok not in tokens:
            tokens.append(tok)
    return tokens


def compute_customs_reconciliation(
    db: Session,
    *,
    from_date: str = "",
    to_date: str = "",
    q: str = "",
) -> dict[str, Any]:
    """Doi chieu to khai nhap khau voi lenh TT ngoai te (USD), the Alibaba Internet va thue/phi HQDT."""
    if not from_date:
        from_date = f"{date.today().year}-01-01"
    if not to_date:
        to_date = f"{date.today().year}-12-31"

    decls = [
        d
        for d in db.scalars(select(InvCustomsDecl).order_by(InvCustomsDecl.ngay_dang_ky.asc(), InvCustomsDecl.id.asc()))
        if (d.status or "").lower() != "void"
    ]

    folders = list(db.scalars(select(InvCustomsDriveFolder)))
    folder_by_id = {f.id: f for f in folders}
    folder_name_by_customs_id: dict[int, str] = {}
    for f in folders:
        if f.customs_id:
            folder_name_by_customs_id[f.customs_id] = f.name or f.path or ""

    drive_refs_by_customs_id: dict[int, set[str]] = {}
    unlinked_folder_by_ref: dict[str, dict[str, str]] = {}
    for doc in db.scalars(select(InvCustomsDriveDocument)):
        txt = (doc.extracted_text or "").upper()
        if not txt:
            continue
        f = folder_by_id.get(doc.folder_id)
        if f is None:
            continue
        ft_refs = re.findall(r"\b(FT[A-Z0-9]{10,})\b", txt)
        if not ft_refs:
            continue
        if f.customs_id:
            s = drive_refs_by_customs_id.setdefault(f.customs_id, set())
            s.update(ft_refs)
        elif f.link_status in ("waiting_declaration", "ambiguous"):
            for ref in ft_refs:
                unlinked_folder_by_ref.setdefault(
                    ref,
                    {"folder_name": f.name or "", "link_status": f.link_status or ""},
                )

    tx_rows = list(
        db.scalars(
            select(BankTransaction)
            .where(BankTransaction.category.in_(("import_payment", "card_payment", "tax_customs", "bank_fee")))
            .order_by(BankTransaction.txn_date.asc(), BankTransaction.id.asc())
        )
    )

    fx_txs: list[tuple[BankTransaction, dict[str, Any]]] = []
    foreign_card_txs: list[tuple[BankTransaction, dict[str, Any]]] = []
    tax_txs: list[BankTransaction] = []
    fee_txs: list[BankTransaction] = []

    for tx in tx_rows:
        if tx.category == "import_payment" and tx.debit_amount > 0:
            fx_txs.append((tx, _parse_fx_wire_meta(tx)))
        elif tx.category == "card_payment" and tx.debit_amount > 0:
            cmeta = _parse_card_tx_meta(tx)
            if cmeta["channel"] == "internet" or cmeta["merchant_key"] == "alibaba":
                foreign_card_txs.append((tx, cmeta))
        elif tx.category == "tax_customs" and tx.debit_amount > 0 and "hqdt+" in (tx.description or "").lower():
            tax_txs.append(tx)
        elif tx.category == "bank_fee" and tx.debit_amount == 0 and (tx.fee_amount + tx.vat_amount) > 0:
            fee_txs.append(tx)

    used_pay_tx_ids: set[int] = set()
    used_fee_tx_ids: set[int] = set()
    decl_matches: dict[int, tuple[list[tuple[BankTransaction, str, dict[str, Any]]], str]] = {}

    # Pass 1: exact FT reference found in linked Customs Drive documents (Debit Notes for Alibaba/USD)
    for decl in decls:
        refs = drive_refs_by_customs_id.get(decl.id, set())
        if not refs:
            continue
        hits: list[tuple[BankTransaction, str, dict[str, Any]]] = []
        for tx, fxm in fx_txs:
            if tx.id not in used_pay_tx_ids and (tx.reference_number or "").upper() in refs:
                hits.append((tx, "tt_usd", fxm))
                used_pay_tx_ids.add(tx.id)
        for tx, cm in foreign_card_txs:
            if tx.id not in used_pay_tx_ids and (tx.reference_number or "").upper() in refs:
                hits.append((tx, "card_alibaba", cm))
                used_pay_tx_ids.add(tx.id)
        if hits:
            decl_matches[decl.id] = (hits, "Khớp số chứng từ Debit Note trên Drive Hải quan")

    # Pass 2: exact Commercial Invoice / PI token in import_payment description
    for decl in decls:
        if decl.id in decl_matches:
            continue
        tokens = _decl_invoice_tokens(decl.so_hoa_don)
        if not tokens:
            continue
        decl_fx = round(float(decl.tri_gia_nt or 0) + float(decl.phi_ship_nt or 0), 2)
        cands: list[tuple[BankTransaction, dict[str, Any]]] = []
        for tx, fxm in fx_txs:
            if tx.id in used_pay_tx_ids:
                continue
            desc_ns = re.sub(r"[^a-z0-9]", "", normalize_text(tx.description))
            inv_tok = re.sub(r"[^a-z0-9]", "", (fxm.get("invoice_ref") or "").lower())
            if any(tok in desc_ns or (inv_tok and (tok == inv_tok or tok in inv_tok or inv_tok in tok)) for tok in tokens):
                cands.append((tx, fxm))
        if not cands:
            continue
        cands.sort(key=lambda pair: (abs((pair[1].get("fx_amount") or 0.0) - decl_fx), pair[0].txn_date))
        tx, fxm = cands[0]
        used_pay_tx_ids.add(tx.id)
        decl_matches[decl.id] = ([(tx, "tt_usd", fxm)], f"Khớp mã Invoice/PI ({decl.so_hoa_don})")

    # Pass 3: unique foreign/Alibaba internet card payment near invoice/declaration date & VND total
    for decl in decls:
        if decl.id in decl_matches:
            continue
        decl_vnd = int(round(decl.tri_gia_tinh_thue or 0))
        if decl_vnd <= 0:
            continue
        anchor_str = decl.ngay_hoa_don or decl.ngay_dang_ky
        try:
            anchor_dt = date.fromisoformat(anchor_str)
            decl_dt = date.fromisoformat(decl.ngay_dang_ky or anchor_str)
        except ValueError:
            continue
        cands_card: list[tuple[BankTransaction, dict[str, Any]]] = []
        for tx, cm in foreign_card_txs:
            if tx.id in used_pay_tx_ids:
                continue
            try:
                tx_dt = date.fromisoformat(tx.txn_date)
            except ValueError:
                continue
            if (anchor_dt - tx_dt).days <= 15 and (tx_dt - decl_dt).days <= 3:
                if 0.92 * decl_vnd <= tx.debit_amount <= 1.15 * decl_vnd:
                    cands_card.append((tx, cm))
        if len(cands_card) == 1:
            tx, cm = cands_card[0]
            used_pay_tx_ids.add(tx.id)
            decl_matches[decl.id] = ([(tx, "card_alibaba", cm)], "Khớp giá trị & ngày thẻ Alibaba")

    def _claim_wire_fee(tx: BankTransaction, inv_tokens: list[str]) -> int:
        total_fee = 0
        for ftx in fee_txs:
            if ftx.id in used_fee_tx_ids or ftx.txn_date != tx.txn_date:
                continue
            fdesc_ns = re.sub(r"[^a-z0-9]", "", normalize_text(ftx.description))
            if any(tok in fdesc_ns for tok in inv_tokens):
                used_fee_tx_ids.add(ftx.id)
                total_fee += int(ftx.fee_amount + ftx.vat_amount)
        return total_fee

    q_norm = normalize_text(q)
    decl_items: list[dict[str, Any]] = []

    for decl in decls:
        if not _in_iso_period(decl.ngay_dang_ky or "", from_date, to_date):
            continue
        inv_tokens = _decl_invoice_tokens(decl.so_hoa_don)
        matched_list, match_reason = decl_matches.get(decl.id, ([], ""))

        payment_txs: list[dict[str, Any]] = []
        wire_fee_vnd = 0
        paid_fx_amount = 0.0
        paid_bank_vnd = 0
        channels_seen: set[str] = set()

        for tx, ch, meta in matched_list:
            channels_seen.add(ch)
            paid_bank_vnd += int(tx.debit_amount or 0)
            fx_amt = float(meta.get("fx_amount") or 0.0) if ch == "tt_usd" else 0.0
            paid_fx_amount += fx_amt
            if ch == "tt_usd":
                tx_tokens = list(inv_tokens)
                inv_ref = re.sub(r"[^a-z0-9]", "", (meta.get("invoice_ref") or "").lower())
                if len(inv_ref) >= 6 and inv_ref not in tx_tokens:
                    tx_tokens.append(inv_ref)
                wire_fee_vnd += _claim_wire_fee(tx, tx_tokens)
            payment_txs.append({
                "id": tx.id,
                "txn_date": tx.txn_date,
                "date_vn": _format_date_vn(tx.txn_date),
                "reference_number": tx.reference_number or "",
                "channel": ch,
                "amount_vnd": int(tx.debit_amount or 0),
                "fx_amount": fx_amt,
                "fx_rate": float(meta.get("fx_rate") or 0.0) if ch == "tt_usd" else 0.0,
                "currency": meta.get("currency") or decl.nguyen_te or "USD",
                "description": tx.description or "",
            })

        # Match HQDT+ import VAT/duty & 20k fee
        tk_prefix = (decl.so_to_khai or "")[:11]
        matched_tax_txs: list[dict[str, Any]] = []
        customs_tax_paid = 0
        customs_fee_paid = 0
        if len(tk_prefix) >= 11:
            needle = f"TK{tk_prefix}".upper()
            for ttx in tax_txs:
                desc_ns = re.sub(r"\s+", "", (ttx.description or "").upper())
                if needle in desc_ns:
                    is_fee = "TM2663" in desc_ns or int(ttx.debit_amount or 0) == 20_000
                    amt = int(ttx.debit_amount or 0)
                    if is_fee:
                        customs_fee_paid += amt
                    else:
                        customs_tax_paid += amt
                    matched_tax_txs.append({
                        "id": ttx.id,
                        "txn_date": ttx.txn_date,
                        "date_vn": _format_date_vn(ttx.txn_date),
                        "reference_number": ttx.reference_number or "",
                        "amount": amt,
                        "is_fee": is_fee,
                    })

        decl_fx_total = round(float(decl.tri_gia_nt or 0) + float(decl.phi_ship_nt or 0), 2)
        decl_customs_vnd = int(round(decl.tri_gia_tinh_thue or 0))
        customs_tax_expected = int(round((decl.tong_thue_nk or 0) + (decl.tong_thue_vat or 0)))

        if "tt_usd" in channels_seen:
            pay_ch = "tt_usd"
            pay_status = "matched_fx"
        elif "card_alibaba" in channels_seen:
            pay_ch = "card_alibaba"
            pay_status = "matched_card"
        else:
            pay_ch = "unmatched"
            pay_status = "unpaid"

        if customs_tax_expected > 0 and customs_tax_paid >= customs_tax_expected - 5:
            tax_status = "paid"
        elif customs_tax_expected == 0 and (customs_tax_paid > 0 or customs_fee_paid > 0):
            tax_status = "paid"
        elif customs_tax_paid > 0 or customs_fee_paid > 0:
            tax_status = "partial"
        else:
            tax_status = "unpaid"

        folder_name = folder_name_by_customs_id.get(decl.id, "")
        item = {
            "decl_id": decl.id,
            "so_to_khai": decl.so_to_khai,
            "ngay_dang_ky": decl.ngay_dang_ky,
            "date_vn": _format_date_vn(decl.ngay_dang_ky),
            "so_hoa_don": decl.so_hoa_don,
            "ngay_hoa_don": decl.ngay_hoa_don,
            "nguoi_xk": decl.nguoi_xk,
            "nuoc_xk": decl.nuoc_xk,
            "folder_name": folder_name,
            "nguyen_te": decl.nguyen_te or "USD",
            "tri_gia_nt": round(float(decl.tri_gia_nt or 0), 2),
            "phi_ship_nt": round(float(decl.phi_ship_nt or 0), 2),
            "decl_fx_total": decl_fx_total,
            "ti_gia": float(decl.ti_gia or 0),
            "decl_customs_vnd": decl_customs_vnd,
            "paid_fx_amount": round(paid_fx_amount, 2),
            "paid_bank_vnd": paid_bank_vnd,
            "wire_fee_vnd": wire_fee_vnd,
            "fx_diff_vnd": (paid_bank_vnd - decl_customs_vnd) if paid_bank_vnd > 0 else 0,
            "customs_tax_expected": customs_tax_expected,
            "customs_tax_paid": customs_tax_paid,
            "customs_fee_paid": customs_fee_paid,
            "payment_channel": pay_ch,
            "payment_status": pay_status,
            "tax_status": tax_status,
            "match_reason": match_reason,
            "payment_txs": payment_txs,
            "tax_txs": matched_tax_txs,
        }

        if q_norm:
            hay = normalize_text(
                " ".join([
                    decl.so_to_khai or "",
                    decl.so_hoa_don or "",
                    decl.nguoi_xk or "",
                    folder_name,
                    " ".join(p["reference_number"] for p in payment_txs),
                ])
            )
            if q_norm not in hay:
                continue

        decl_items.append(item)

    # Unmatched / in-transit import payments awaiting declaration (e.g. 26NNH004, Alibaba waiting_declaration)
    in_transit_payments: list[dict[str, Any]] = []
    for tx, fxm in fx_txs:
        if tx.id in used_pay_tx_ids or not _in_iso_period(tx.txn_date, from_date, to_date):
            continue
        inv_ref = fxm.get("invoice_ref") or ""
        inv_tok = re.sub(r"[^a-z0-9]", "", inv_ref.lower())
        wire_fee_vnd = _claim_wire_fee(tx, [inv_tok] if len(inv_tok) >= 6 else [])
        hint = unlinked_folder_by_ref.get((tx.reference_number or "").upper(), {})
        entry = {
            "id": tx.id,
            "txn_date": tx.txn_date,
            "date_vn": _format_date_vn(tx.txn_date),
            "reference_number": tx.reference_number or "",
            "channel": "tt_usd",
            "amount_vnd": int(tx.debit_amount or 0),
            "fx_amount": round(float(fxm.get("fx_amount") or 0.0), 2),
            "fx_rate": float(fxm.get("fx_rate") or 0.0),
            "currency": fxm.get("currency") or "USD",
            "invoice_ref": inv_ref,
            "wire_fee_vnd": wire_fee_vnd,
            "folder_name": hint.get("folder_name", ""),
            "folder_status": hint.get("link_status", ""),
            "description": tx.description or "",
        }
        if q_norm:
            hay = normalize_text(
                f"{entry['reference_number']} {entry['invoice_ref']} {entry['folder_name']} {entry['description']}"
            )
            if q_norm not in hay:
                continue
        in_transit_payments.append(entry)

    for tx, cm in foreign_card_txs:
        if tx.id in used_pay_tx_ids or not _in_iso_period(tx.txn_date, from_date, to_date):
            continue
        hint = unlinked_folder_by_ref.get((tx.reference_number or "").upper(), {})
        entry = {
            "id": tx.id,
            "txn_date": tx.txn_date,
            "date_vn": _format_date_vn(tx.txn_date),
            "reference_number": tx.reference_number or "",
            "channel": "card_alibaba",
            "amount_vnd": int(tx.debit_amount or 0),
            "fx_amount": 0.0,
            "fx_rate": 0.0,
            "currency": "VND",
            "invoice_ref": cm.get("app_code") or "",
            "wire_fee_vnd": 0,
            "folder_name": hint.get("folder_name", ""),
            "folder_status": hint.get("link_status", ""),
            "description": tx.description or "",
        }
        if q_norm:
            hay = normalize_text(
                f"{entry['reference_number']} {entry['invoice_ref']} {entry['folder_name']} {entry['description']}"
            )
            if q_norm not in hay:
                continue
        in_transit_payments.append(entry)

    decl_items.sort(key=lambda d: (d["ngay_dang_ky"], d["decl_id"]), reverse=True)
    in_transit_payments.sort(key=lambda t: (t["txn_date"], t["id"]), reverse=True)

    return {
        "from_date": from_date,
        "to_date": to_date,
        "kpi": {
            "decl_count": len(decl_items),
            "matched_decl_count": sum(1 for d in decl_items if d["payment_status"] != "unpaid"),
            "tt_matched_count": sum(1 for d in decl_items if d["payment_channel"] == "tt_usd"),
            "card_matched_count": sum(1 for d in decl_items if d["payment_channel"] == "card_alibaba"),
            "unpaid_decl_count": sum(1 for d in decl_items if d["payment_status"] == "unpaid"),
            "tax_paid_decl_count": sum(1 for d in decl_items if d["tax_status"] == "paid"),
            "total_decl_fx_usd": round(sum(d["decl_fx_total"] for d in decl_items), 2),
            "total_decl_customs_vnd": sum(d["decl_customs_vnd"] for d in decl_items),
            "matched_bank_paid_vnd": sum(d["paid_bank_vnd"] for d in decl_items),
            "total_wire_fee_vnd": sum(d["wire_fee_vnd"] for d in decl_items) + sum(t["wire_fee_vnd"] for t in in_transit_payments),
            "total_customs_tax_paid_vnd": sum(d["customs_tax_paid"] for d in decl_items),
            "total_customs_fee_paid_vnd": sum(d["customs_fee_paid"] for d in decl_items),
            "in_transit_count": len(in_transit_payments),
            "in_transit_paid_vnd": sum(t["amount_vnd"] for t in in_transit_payments),
        },
        "declarations": decl_items,
        "in_transit_payments": in_transit_payments,
    }


_GSHEET_URL_RE = re.compile(
    r"^https://docs\.google\.com/spreadsheets/d/([A-Za-z0-9_-]{20,80})(?:[/?#].*)?$"
)


def extract_google_sheet_id(url: str) -> str:
    """Trich xuat Google Sheet ID hop le va chan moi URL ngoai docs.google.com/spreadsheets/d/."""
    clean = (url or "").strip()
    m = _GSHEET_URL_RE.match(clean)
    if not m:
        raise ValueError("Link Google Sheet không hợp lệ (chỉ chấp nhận https://docs.google.com/spreadsheets/d/...)")
    return m.group(1)


def _cell_num(val: Any) -> int:
    if val is None or isinstance(val, bool):
        return 0
    if isinstance(val, (int, float)):
        return int(round(float(val)))
    s = str(val).strip()
    if not s:
        return 0
    try:
        return int(round(money.parse_num(s)))
    except Exception:
        return 0


def _cell_qty(val: Any) -> float:
    if val is None or isinstance(val, bool):
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    try:
        return float(money.parse_num(str(val).strip()))
    except Exception:
        return 0.0


def _extract_sheet_row_date(date_cell: Any, *extra_texts: Any) -> str:
    if isinstance(date_cell, datetime):
        return date_cell.date().isoformat()
    if isinstance(date_cell, date):
        return date_cell.isoformat()
    candidates = [str(date_cell or "")]
    candidates.extend(str(x or "") for x in extra_texts)
    for raw in candidates:
        if not raw.strip():
            continue
        m_iso = re.search(r"\b(202[4-9]-\d{2}-\d{2})\b", raw)
        if m_iso:
            return m_iso.group(1)
        m_vn = re.search(r"\b(0?[1-9]|[12]\d|3[01])[/-](0?[1-9]|1[0-2])[/-](202[4-9])\b", raw)
        if m_vn:
            return f"{m_vn.group(3)}-{int(m_vn.group(2)):02d}-{int(m_vn.group(1)):02d}"
        m_sp = re.search(r"(?:thanh toan|ngay)\s+(0?[1-9]|[12]\d|3[01])\s+(0?[1-9]|1[0-2])\s+(202[4-9])\b", normalize_text(raw))
        if m_sp:
            return f"{m_sp.group(3)}-{int(m_sp.group(2)):02d}-{int(m_sp.group(1)):02d}"
    return ""


def parse_internal_sheet_workbook(xlsx_bytes: bytes, sheet_tab: str = "") -> dict[str, Any]:
    """Phan tich va kiem toan cong thuc Google Sheet so theo doi noi bo doi tac."""
    wb_val = load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    wb_frm = load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
    available_tabs = list(wb_val.sheetnames)
    if not available_tabs:
        raise ValueError("File bảng tính không có trang (sheet) nào")

    chosen_tab = ""
    if sheet_tab and sheet_tab in wb_val.sheetnames:
        chosen_tab = sheet_tab
    elif sheet_tab:
        target_norm = normalize_text(sheet_tab)
        for name in available_tabs:
            if target_norm and target_norm in normalize_text(name):
                chosen_tab = name
                break
    if not chosen_tab:
        for name in available_tabs:
            if "cong no" in normalize_text(name):
                chosen_tab = name
                break
    if not chosen_tab:
        chosen_tab = available_tabs[0]

    ws_v = wb_val[chosen_tab]
    ws_f = wb_frm[chosen_tab]

    header_row = 0
    col_map: dict[str, int] = {}
    for r in range(1, min(ws_v.max_row + 1, 25)):
        row_norms = {c: normalize_text(str(ws_v.cell(r, c).value or "")) for c in range(1, min(ws_v.max_column + 1, 16))}
        if any("ten hang" in v for v in row_norms.values()):
            header_row = r
            for c, txt in row_norms.items():
                if not txt:
                    continue
                if txt == "ngay" or txt == "tt" or "ngay" in txt:
                    col_map.setdefault("date", c)
                elif "ten hang" in txt:
                    col_map.setdefault("desc", c)
                elif "don vi" in txt:
                    col_map.setdefault("unit", c)
                elif "so luong" in txt:
                    col_map.setdefault("qty", c)
                elif "don gia" in txt:
                    col_map.setdefault("unit_price", c)
                elif "thanh tien" in txt:
                    col_map.setdefault("charge", c)
                elif "thanh toan" in txt:
                    col_map.setdefault("payment", c)
                elif "ton no" in txt or "du cuoi" in txt or "con lai" in txt:
                    col_map.setdefault("balance", c)
            break

    if header_row == 0:
        header_row = 8
    c_date = col_map.get("date", 2)
    c_desc = col_map.get("desc", 3)
    c_unit = col_map.get("unit", 4)
    c_qty = col_map.get("qty", 5)
    c_price = col_map.get("unit_price", 6)
    c_charge = col_map.get("charge", 7)
    c_pay = col_map.get("payment", 8)
    c_bal = col_map.get("balance", 9)
    c_note = c_bal + 1
    c_note2 = c_bal + 2

    footer_row = ws_v.max_row + 1
    for r in range(header_row + 1, ws_v.max_row + 1):
        head_txt = normalize_text(
            " ".join(str(ws_v.cell(r, c).value or "") for c in range(1, c_desc + 1))
        )
        if "tong cong" in head_txt or head_txt.startswith("thanh tien:") or head_txt.startswith("khach hang"):
            footer_row = r
            break

    rows: list[dict[str, Any]] = []
    audit_issues: list[dict[str, Any]] = []
    started = False
    true_running = 0
    last_sheet_bal: int | None = 0
    opening_debt = 0
    goods_charges_total = 0
    refund_out_total = 0
    bank_payments_total = 0
    cash_payments_total = 0
    unpriced_rows: list[tuple[int, str, float]] = []
    last_active_charge_row = header_row
    last_missing_formula_delta: int | None = None

    for r in range(header_row + 1, footer_row):
        desc = str(ws_v.cell(r, c_desc).value or "").replace("\n", " ").strip()
        desc_norm = normalize_text(desc)
        unit = str(ws_v.cell(r, c_unit).value or "").strip()
        qty = _cell_qty(ws_v.cell(r, c_qty).value)
        unit_price = _cell_num(ws_v.cell(r, c_price).value)
        charge = _cell_num(ws_v.cell(r, c_charge).value)
        payment = _cell_num(ws_v.cell(r, c_pay).value)
        bal_raw = ws_v.cell(r, c_bal).value
        sheet_bal = _cell_num(bal_raw) if bal_raw is not None and str(bal_raw).strip() != "" else None
        bal_formula = str(ws_f.cell(r, c_bal).value or "").strip() if isinstance(ws_f.cell(r, c_bal).value, str) else ""
        note1 = str(ws_v.cell(r, c_note).value or "").replace("\n", " ").strip()
        note2 = str(ws_v.cell(r, c_note2).value or "").replace("\n", " ").strip()

        if not started and qty == 0 and charge == 0 and payment == 0:
            continue
        if not desc and charge == 0 and payment == 0:
            continue
        if charge == 0 and payment == 0 and desc_norm.startswith("thue (khong xuat vat)"):
            continue

        row_kind = "note"
        if payment > 0:
            started = True
            comb_norm = normalize_text(f"{desc} {note1} {note2}")
            if "(tm)" in f"{desc} {note1}".lower() or any(
                k in comb_norm for k in ("tt tm", "tien mat", "vib", "may scan")
            ):
                row_kind = "payment_cash"
                cash_payments_total += payment
            else:
                row_kind = "payment_bank"
                bank_payments_total += payment
        elif charge > 0:
            started = True
            last_active_charge_row = r
            if any(k in desc_norm for k in ("chuyen khoan lai", "hoan lai", "clear cong no")):
                row_kind = "refund_out"
                refund_out_total += charge
            elif opening_debt == 0 and not rows and "cong no cu" in desc_norm:
                row_kind = "opening_debt"
                opening_debt = charge
                goods_charges_total += charge
            else:
                row_kind = "charge"
                goods_charges_total += charge
        elif desc and (
            qty > 0
            or any(k in desc_norm for k in ("mua", "bo chia", "may in", "nhan", "jack", "day noi"))
        ):
            started = True
            row_kind = "unpriced_item"
            unpriced_rows.append((r, desc, qty))
        else:
            continue

        true_running += charge - payment
        row_discrepancy = (sheet_bal - true_running) if sheet_bal is not None else None
        has_formula_bug = False
        formula_bug_note = ""

        if charge != 0 or payment != 0:
            if sheet_bal is None:
                has_formula_bug = True
                delta = charge - payment
                last_missing_formula_delta = delta
                formula_bug_note = f"Ô tồn nợ I{r} bị để trống công thức — bỏ sót {money.vnd(delta)}đ khỏi lũy kế."
                audit_issues.append({
                    "severity": "danger",
                    "code": "missing_balance_formula",
                    "row": r,
                    "title": f"Dòng {r} ({desc[:48]}): thiếu công thức lũy kế tại ô I{r}",
                    "detail": (
                        f"Dòng {r} phát sinh {money.vnd(charge or payment)}đ nhưng cột Tồn nợ cuối (I{r}) trống. "
                        f"Dòng kế tiếp nhảy cóc nên khoản {money.vnd(delta)}đ này bị bỏ sót khỏi số dư cuối."
                    ),
                    "amount_impact": delta,
                })
            else:
                expected_step = charge - payment
                actual_step = sheet_bal - (last_sheet_bal or 0)
                if actual_step != expected_step:
                    step_diff = expected_step - actual_step
                    if last_missing_formula_delta is not None and abs(step_diff) == abs(last_missing_formula_delta):
                        formula_bug_note = f"Công thức {bal_formula or f'I{r}'} tham chiếu nhảy cóc qua dòng bị thiếu."
                        last_missing_formula_delta = None
                    else:
                        has_formula_bug = True
                        formula_bug_note = f"Công thức {bal_formula or f'I{r}'} lệch bước lũy kế {money.vnd(step_diff)}đ."
                        audit_issues.append({
                            "severity": "warning",
                            "code": "step_formula_mismatch",
                            "row": r,
                            "title": f"Dòng {r} ({desc[:48]}): công thức {bal_formula or f'I{r}'} lệch lũy kế",
                            "detail": formula_bug_note,
                            "amount_impact": step_diff,
                        })
                else:
                    last_missing_formula_delta = None
                last_sheet_bal = sheet_bal

        date_iso = _extract_sheet_row_date(ws_v.cell(r, c_date).value, desc, note1, note2)
        notes_joined = " · ".join(x for x in (note1, note2) if x and x != desc)
        rows.append({
            "row_num": r,
            "date": date_iso,
            "date_vn": _format_date_vn(date_iso) if date_iso else "",
            "description": desc,
            "unit": unit,
            "qty": qty,
            "unit_price": unit_price,
            "charge": charge,
            "payment": payment,
            "sheet_balance": sheet_bal,
            "true_balance": true_running,
            "discrepancy": row_discrepancy,
            "balance_formula": bal_formula,
            "row_kind": row_kind,
            "note": notes_joined,
            "has_formula_bug": has_formula_bug,
            "formula_bug_note": formula_bug_note,
        })

    # Audit footer formulas (truncated SUM range & incomplete cash sum)
    for fr in range(footer_row, min(ws_v.max_row + 1, footer_row + 6)):
        f_label = normalize_text(str(ws_v.cell(fr, c_date).value or ws_v.cell(fr, c_desc).value or ""))
        if "tong cong" in f_label:
            gf = str(ws_f.cell(fr, c_charge).value or "")
            m_sum = re.search(r"SUM\([A-Z]+(\d+):[A-Z]+(\d+)\)", gf, re.IGNORECASE)
            if m_sum and int(m_sum.group(2)) < last_active_charge_row:
                audit_issues.append({
                    "severity": "warning",
                    "code": "footer_sum_truncated",
                    "row": fr,
                    "title": f"Dòng TỔNG CỘNG (I/G{fr}) chỉ cộng tới dòng {m_sum.group(2)}",
                    "detail": (
                        f"Công thức '{gf}' mới cộng đến dòng {m_sum.group(2)} trong khi phát sinh hàng hóa còn tới dòng {last_active_charge_row}."
                    ),
                    "amount_impact": 0,
                })
        pay_lbl = normalize_text(str(ws_v.cell(fr, c_pay).value or ""))
        if "tien mat" in pay_lbl:
            claimed_cash = _cell_num(ws_v.cell(fr, c_bal).value)
            if claimed_cash != cash_payments_total:
                cash_diff = cash_payments_total - claimed_cash
                audit_issues.append({
                    "severity": "warning",
                    "code": "footer_cash_mismatch",
                    "row": fr,
                    "title": f"Ô TT Tiền mặt cuối bảng thiếu {money.vnd(cash_diff)}đ",
                    "detail": (
                        f"Ô tổng tiền mặt trên Sheet đang ghi {money.vnd(claimed_cash)}đ, "
                        f"trong khi tổng các dòng thanh toán tiền mặt/cá nhân là {money.vnd(cash_payments_total)}đ."
                    ),
                    "amount_impact": cash_diff,
                })

    if unpriced_rows:
        sample = "; ".join(f"D{rr}: {dd}" for rr, dd, _ in unpriced_rows[:5])
        more = f" (+{len(unpriced_rows) - 5} dòng khác)" if len(unpriced_rows) > 5 else ""
        audit_issues.append({
            "severity": "warning",
            "code": "unpriced_items",
            "row": unpriced_rows[0][0],
            "title": f"Có {len(unpriced_rows)} dòng hàng phát sinh chưa điền đơn giá (D{unpriced_rows[0][0]}–D{unpriced_rows[-1][0]})",
            "detail": f"Các dòng này mới ghi số lượng/tên hàng, chưa chốt đơn giá nên chưa cộng vào công nợ: {sample}{more}.",
            "amount_impact": 0,
        })

    sheet_claimed_closing = last_sheet_bal if last_sheet_bal is not None else 0
    formula_discrepancy = true_running - sheet_claimed_closing
    if formula_discrepancy != 0:
        audit_issues.insert(0, {
            "severity": "danger",
            "code": "closing_balance_discrepancy",
            "row": 0,
            "title": f"Lệch số dư cuối Sổ Nội bộ: thực tính {money.vnd(true_running)}đ vs Sheet đang báo {money.vnd(sheet_claimed_closing)}đ",
            "detail": (
                f"Tổng phát sinh thực tế ({money.vnd(goods_charges_total + refund_out_total)}đ) trừ tổng đã thanh toán "
                f"({money.vnd(bank_payments_total + cash_payments_total)}đ) ra {money.vnd(true_running)}đ — "
                f"chênh đúng {money.vnd(formula_discrepancy)}đ do lỗi thiếu công thức lũy kế."
            ),
            "amount_impact": formula_discrepancy,
        })

    return {
        "sheet_tab": chosen_tab,
        "available_tabs": available_tabs,
        "rows": rows,
        "kpi": {
            "opening_debt": opening_debt,
            "goods_charges_total": goods_charges_total,
            "refund_out_total": refund_out_total,
            "total_debits": goods_charges_total + refund_out_total,
            "bank_payments_total": bank_payments_total,
            "cash_payments_total": cash_payments_total,
            "total_credits": bank_payments_total + cash_payments_total,
            "sheet_claimed_closing": sheet_claimed_closing,
            "true_closing_balance": true_running,
            "formula_discrepancy": formula_discrepancy,
            "row_count": len(rows),
            "unpriced_rows_count": len(unpriced_rows),
        },
        "audit_issues": audit_issues,
    }


def build_two_book_bridge(parsed: dict[str, Any], tax_state: dict[str, Any]) -> dict[str, Any]:
    """Doi chieu 2 so: So Thue (hoa don VAT + sao ke NH) va So Noi bo (Google Sheet thuc te)."""
    kpi = parsed["kpi"]
    tax_opening_net = int(tax_state["opening_net"])
    tax_invoices_total = int(tax_state["invoices_total"])
    tax_total_billed = tax_opening_net + tax_invoices_total
    tax_bank_in = int(tax_state["gross_paid"])
    tax_bank_refund = int(tax_state["refunds_total"])
    tax_closing_net = int(tax_state["closing_net"])

    internal_opening_debt = int(kpi["opening_debt"])
    internal_goods_total = int(kpi["goods_charges_total"])
    internal_bank_in = int(kpi["bank_payments_total"])
    internal_cash_in = int(kpi["cash_payments_total"])
    internal_refund_out = int(kpi["refund_out_total"])
    internal_true_closing = int(kpi["true_closing_balance"])
    internal_sheet_closing = int(kpi["sheet_claimed_closing"])

    bank_in_diff = internal_bank_in - tax_bank_in
    refund_diff = internal_refund_out - tax_bank_refund
    net_unbilled_gap = (internal_goods_total - internal_cash_in) - tax_total_billed
    vat_needed_current_bank = max(0, -tax_closing_net)
    vat_needed_if_shortfall_paid = max(0, -tax_closing_net + max(0, internal_true_closing))

    alerts: list[dict[str, str]] = []
    if bank_in_diff == 0 and refund_diff == 0:
        alerts.append({
            "severity": "info",
            "code": "bank_two_books_exact",
            "title": "100% lệnh chuyển khoản NH khớp tuyệt đối giữa 2 sổ",
            "detail": (
                f"Tổng thu qua TK công ty ({money.vnd(tax_bank_in)}đ) và hoàn chuyển thừa ({money.vnd(tax_bank_refund)}đ) "
                "trên Google Sheet nội bộ trùng khớp 100% từng đồng với sao kê ngân hàng TCB."
            ),
        })
    else:
        alerts.append({
            "severity": "warning",
            "code": "bank_two_books_diff",
            "title": f"Lệch dòng tiền ngân hàng giữa 2 sổ ({money.vnd(bank_in_diff)}đ / hoàn {money.vnd(refund_diff)}đ)",
            "detail": "Kiểm tra lại các dòng chuyển khoản ngân hàng trên Sheet nội bộ so với sao kê TCB.",
        })

    if vat_needed_current_bank > 0:
        alerts.append({
            "severity": "info",
            "code": "vat_invoice_gap_explained",
            "title": f"Nghĩa vụ xuất bù HĐ VAT trên Sổ Thuế: {money.vnd(vat_needed_current_bank)}đ",
            "detail": (
                f"Sổ Thuế đang ghi nhận khách trả dư {money.vnd(vat_needed_current_bank)}đ (chưa xuất hết hóa đơn). "
                f"Khớp với Sổ Nội bộ (trừ {money.vnd(internal_cash_in)}đ thu tiền mặt/VIB ngoài công ty): "
                f"nếu khách thanh toán nốt {money.vnd(max(0, internal_true_closing))}đ còn thiếu thì tổng phần hàng cần xuất HĐ VAT = {money.vnd(vat_needed_if_shortfall_paid)}đ."
            ),
        })

    return {
        "tax_opening_net": tax_opening_net,
        "tax_invoices_total": tax_invoices_total,
        "tax_total_billed": tax_total_billed,
        "tax_bank_in": tax_bank_in,
        "tax_bank_refund": tax_bank_refund,
        "tax_closing_net": tax_closing_net,
        "internal_opening_debt": internal_opening_debt,
        "internal_goods_total": internal_goods_total,
        "internal_bank_in": internal_bank_in,
        "internal_cash_in": internal_cash_in,
        "internal_refund_out": internal_refund_out,
        "internal_true_closing": internal_true_closing,
        "internal_sheet_closing": internal_sheet_closing,
        "bank_in_diff": bank_in_diff,
        "refund_diff": refund_diff,
        "net_unbilled_gap": net_unbilled_gap,
        "vat_needed_current_bank": vat_needed_current_bank,
        "vat_needed_if_shortfall_paid": vat_needed_if_shortfall_paid,
        "alerts": alerts,
    }


def _assemble_internal_sheet_report(
    link: PartnerInternalSheet,
    tax_state: dict[str, Any],
) -> dict[str, Any]:
    parsed = json.loads(link.cached_json) if link.cached_json else {
        "sheet_tab": link.sheet_tab,
        "available_tabs": [link.sheet_tab] if link.sheet_tab else [],
        "rows": [],
        "kpi": {
            "opening_debt": 0,
            "goods_charges_total": 0,
            "refund_out_total": 0,
            "total_debits": 0,
            "bank_payments_total": 0,
            "cash_payments_total": 0,
            "total_credits": 0,
            "sheet_claimed_closing": 0,
            "true_closing_balance": 0,
            "formula_discrepancy": 0,
            "row_count": 0,
            "unpriced_rows_count": 0,
        },
        "audit_issues": [],
    }
    return {
        "id": link.id,
        "partner_mst_norm": link.partner_mst_norm,
        "ledger_type": link.ledger_type,
        "sheet_id": link.sheet_id,
        "sheet_url": link.sheet_url,
        "sheet_tab": parsed.get("sheet_tab") or link.sheet_tab,
        "available_tabs": parsed.get("available_tabs") or [],
        "note": link.note,
        "last_synced_at": link.last_synced_at.isoformat() if link.last_synced_at else None,
        "updated_by": link.updated_by,
        "kpi": parsed["kpi"],
        "audit_issues": parsed["audit_issues"],
        "rows": parsed["rows"],
        "two_book_bridge": build_two_book_bridge(parsed, tax_state),
    }


def sync_partner_internal_sheet(
    db: Session,
    mst: str,
    *,
    sheet_url: str,
    sheet_tab: str = "",
    ledger_type: str = "ar_131",
    note: str = "",
    updated_by: str = "",
    from_date: str = "",
    to_date: str = "",
    history_from: str = "",
    xlsx_bytes: bytes | None = None,
) -> dict[str, Any]:
    mst_norm = normalize_mst(mst)
    sheet_id = extract_google_sheet_id(sheet_url)

    raw_bytes = xlsx_bytes
    if raw_bytes is None:
        export_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"
        req_obj = urllib.request.Request(export_url, headers={"User-Agent": "ksp-pdfsign/1.0"})
        with urllib.request.urlopen(req_obj, timeout=30) as resp:  # noqa: S310
            raw_bytes = resp.read(20 * 1024 * 1024 + 1)
        if len(raw_bytes) > 20 * 1024 * 1024:
            raise ValueError("File Google Sheet vượt quá giới hạn 20MB")

    parsed = parse_internal_sheet_workbook(raw_bytes, sheet_tab=sheet_tab.strip())
    link = db.scalar(
        select(PartnerInternalSheet).where(
            PartnerInternalSheet.partner_mst_norm == mst_norm,
            PartnerInternalSheet.ledger_type == ledger_type,
        )
    )
    if link is None:
        link = PartnerInternalSheet(
            partner_mst_norm=mst_norm,
            ledger_type=ledger_type,
        )
        db.add(link)

    link.sheet_id = sheet_id
    link.sheet_url = sheet_url.strip()
    link.sheet_tab = parsed["sheet_tab"]
    link.cached_json = json.dumps(parsed, ensure_ascii=False)
    if note or not link.note:
        link.note = note.strip()
    link.last_synced_at = datetime.now(timezone.utc)
    link.updated_by = updated_by
    db.commit()
    db.refresh(link)

    eff_from = from_date or f"{date.today().year}-01-01"
    data = _load_ledger_inputs(db, mst_norm=mst_norm, hide_bank_fees=False)
    tax_state = _compute_single_partner_state(
        mst_norm,
        ledger_type,
        eff_from,
        to_date,
        data["min_stmt_date"],
        history_from,
        data["sales_by_mst"].get(mst_norm, []),
        data["purch_by_mst"].get(mst_norm, []),
        data["txs_by_mst_ledger"].get((mst_norm, ledger_type), []),
        data["manual_by_mst_ledger"].get((mst_norm, ledger_type), []),
        data["open_by_mst_ledger"].get((mst_norm, ledger_type), []),
    )
    return _assemble_internal_sheet_report(link, tax_state)


def get_partner_internal_sheet(
    db: Session,
    mst: str,
    *,
    ledger_type: str = "ar_131",
    from_date: str = "",
    to_date: str = "",
    history_from: str = "",
) -> dict[str, Any] | None:
    mst_norm = normalize_mst(mst)
    link = db.scalar(
        select(PartnerInternalSheet).where(
            PartnerInternalSheet.partner_mst_norm == mst_norm,
            PartnerInternalSheet.ledger_type == ledger_type,
        )
    )
    if link is None:
        return None
    eff_from = from_date or f"{date.today().year}-01-01"
    data = _load_ledger_inputs(db, mst_norm=mst_norm, hide_bank_fees=False)
    tax_state = _compute_single_partner_state(
        mst_norm,
        ledger_type,
        eff_from,
        to_date,
        data["min_stmt_date"],
        history_from,
        data["sales_by_mst"].get(mst_norm, []),
        data["purch_by_mst"].get(mst_norm, []),
        data["txs_by_mst_ledger"].get((mst_norm, ledger_type), []),
        data["manual_by_mst_ledger"].get((mst_norm, ledger_type), []),
        data["open_by_mst_ledger"].get((mst_norm, ledger_type), []),
    )
    return _assemble_internal_sheet_report(link, tax_state)


VALID_FINANCIAL_REVENUE_NOTE_KINDS = {
    "demand_interest",
    "term_deposit_interest",
    "fx_gain",
    "other_financial",
    "tx_note",
}

_DEPOSIT_ACCT_REF_RE = re.compile(r"(?:^|[^0-9])AZ[-_]?(\d{10,20})(?:$|[^0-9])", re.IGNORECASE)
_DEPOSIT_ACCT_DESC_RE = re.compile(
    r"(?:STK\s*[:#]?\s*|SO\s+|TIEN\s+GUI\s+(?:SO\s+)?)(\d{10,20})",
    re.IGNORECASE,
)
_DEPOSIT_ACCT_TAIL_RE = re.compile(r"\b(\d{12,18})\b")


def _extract_deposit_account(tx: BankTransaction) -> str:
    """Trich so so tiet kiem (STK tien gui co ky han, vd 14901125943004) tu ref/description."""
    ref = str(tx.reference_number or "").strip()
    m = _DEPOSIT_ACCT_REF_RE.search(ref)
    if m:
        return m.group(1)
    desc = str(tx.description or "").strip()
    m = _DEPOSIT_ACCT_DESC_RE.search(desc)
    if m:
        return m.group(1)
    matches = _DEPOSIT_ACCT_TAIL_RE.findall(desc)
    if matches:
        return matches[-1]
    return ""


def _parse_iso_date_safe(value: str) -> date | None:
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def _quarter_of(iso_date: str) -> str:
    if len(iso_date) < 7:
        return ""
    try:
        y = int(iso_date[:4])
        m = int(iso_date[5:7])
        q = (m - 1) // 3 + 1
        return f"{y}-Q{q}"
    except ValueError:
        return ""


def _serialize_financial_note(n: FinancialRevenueNote) -> dict[str, Any]:
    return {
        "id": n.id,
        "entry_date": n.entry_date,
        "kind": n.kind,
        "bank_code": n.bank_code,
        "account_number": n.account_number,
        "deposit_account": n.deposit_account,
        "bank_tx_id": n.bank_tx_id,
        "amount": int(n.amount or 0),
        "include_in_total": bool(n.include_in_total),
        "title": n.title,
        "note": n.note,
        "created_by": n.created_by,
        "created_at": n.created_at.isoformat() if n.created_at else "",
        "updated_at": n.updated_at.isoformat() if n.updated_at else "",
    }


def compute_financial_revenue(
    db: Session,
    *,
    from_date: str = "",
    to_date: str = "",
    bank_code: str = "",
    q: str = "",
) -> dict[str, Any]:
    """Tong hop Doanh thu hoat dong tai chinh (TK 515) tu sao ke ngan hang + ghi chu dieu chinh.

    - Lai tien gui khong ky han (category='bank_interest')
    - Lai tien gui co ky han (ghep cap mo/tat toan category='term_deposit' theo so so STK,
      ho tro so mo nam truoc tat toan nam nay)
    - So tiet kiem dang gui chua tat toan tai cuoi ky (TK 1281)
    - Ghi chu & khoan bo sung thu cong (financial_revenue_notes)
    - Doi chieu tong doanh thu ky/nam: TK 511 (inv_sale_invoices) + TK 515
    """
    bank_filter = (bank_code or "").strip().upper()
    q_norm = normalize_text(q)

    # 1. Load all notes (attach inline to bank_tx_id / deposit_account, and filter by period for list/totals)
    all_notes = list(
        db.scalars(
            select(FinancialRevenueNote).order_by(
                FinancialRevenueNote.entry_date.desc(), FinancialRevenueNote.id.desc()
            )
        )
    )
    notes_by_tx: dict[int, list[dict[str, Any]]] = {}
    notes_by_deposit: dict[str, list[dict[str, Any]]] = {}
    period_notes: list[dict[str, Any]] = []
    for n in all_notes:
        ser = _serialize_financial_note(n)
        if n.bank_tx_id is not None:
            notes_by_tx.setdefault(n.bank_tx_id, []).append(ser)
        if n.deposit_account:
            notes_by_deposit.setdefault(n.deposit_account, []).append(ser)
        if from_date and n.entry_date and n.entry_date < from_date:
            continue
        if to_date and n.entry_date and n.entry_date > to_date:
            continue
        if bank_filter and (n.bank_code or "").upper() != bank_filter:
            continue
        if q_norm:
            hay = normalize_text(
                f"{n.title} {n.note} {n.deposit_account} {n.account_number} {n.bank_code} {n.kind}"
            )
            if q_norm not in hay:
                continue
        period_notes.append(ser)

    # 2. Demand deposit interest (category='bank_interest')
    interest_stmt = select(BankTransaction).where(
        BankTransaction.category == "bank_interest",
        BankTransaction.credit_amount > 0,
    )
    if from_date:
        interest_stmt = interest_stmt.where(BankTransaction.txn_date >= from_date)
    if to_date:
        interest_stmt = interest_stmt.where(BankTransaction.txn_date <= to_date)
    if bank_filter:
        interest_stmt = interest_stmt.where(BankTransaction.bank_code == bank_filter)
    interest_txs = list(
        db.scalars(interest_stmt.order_by(BankTransaction.txn_date.asc(), BankTransaction.id.asc()))
    )

    demand_items: list[dict[str, Any]] = []
    for tx in interest_txs:
        if q_norm:
            hay = normalize_text(
                f"{tx.description} {tx.reference_number} {tx.bank_code} {tx.account_number} {tx.note}"
            )
            if q_norm not in hay:
                continue
        attached = notes_by_tx.get(tx.id, [])
        demand_items.append({
            "tx_id": tx.id,
            "txn_date": tx.txn_date,
            "bank_code": tx.bank_code,
            "account_number": tx.account_number,
            "reference_number": tx.reference_number,
            "description": tx.description,
            "amount": int(tx.credit_amount or 0),
            "tx_note": tx.note or "",
            "notes": attached,
        })

    # 3. Term deposit pairing across ALL history (so 2025-12-30 open -> 2026-06-30 settle pairs accurately)
    td_stmt = select(BankTransaction).where(BankTransaction.category == "term_deposit")
    if bank_filter:
        td_stmt = td_stmt.where(BankTransaction.bank_code == bank_filter)
    td_txs = list(
        db.scalars(td_stmt.order_by(BankTransaction.txn_date.asc(), BankTransaction.id.asc()))
    )

    grouped_td: dict[str, dict[str, list[BankTransaction]]] = {}
    unkeyed_td: list[BankTransaction] = []
    for tx in td_txs:
        stk = _extract_deposit_account(tx)
        if not stk:
            unkeyed_td.append(tx)
            continue
        bucket = grouped_td.setdefault(stk, {"opens": [], "settles": []})
        if (tx.debit_amount or 0) > 0:
            bucket["opens"].append(tx)
        elif (tx.credit_amount or 0) > 0:
            bucket["settles"].append(tx)

    as_of_date = _parse_iso_date_safe(to_date) or date.today()
    settled_deposits: list[dict[str, Any]] = []
    active_deposits: list[dict[str, Any]] = []
    unmatched_settlements: list[dict[str, Any]] = []

    for stk, bucket in sorted(grouped_td.items(), key=lambda kv: (kv[1]["opens"][0].txn_date if kv[1]["opens"] else (kv[1]["settles"][0].txn_date if kv[1]["settles"] else ""), kv[0])):
        opens = list(bucket["opens"])
        settles = list(bucket["settles"])
        # Match settlements against openings (usually 1-to-1 per deposit STK)
        if opens and settles:
            open_tx = opens[0]
            principal = sum(int(x.debit_amount or 0) for x in opens)
            settle_tx = settles[-1]
            settled_total = sum(int(x.credit_amount or 0) for x in settles)
            interest_amt = settled_total - principal
            d_open = _parse_iso_date_safe(open_tx.txn_date)
            d_settle = _parse_iso_date_safe(settle_tx.txn_date)
            days_held = max(0, (d_settle - d_open).days) if (d_open and d_settle) else 0
            annual_rate = (
                round((interest_amt / principal) * (365.0 / days_held) * 100.0, 2)
                if principal > 0 and days_held > 0 and interest_amt >= 0
                else 0.0
            )
            # Filter settled deposits into the requested period by settlement date
            in_period = True
            if from_date and settle_tx.txn_date < from_date:
                in_period = False
            if to_date and settle_tx.txn_date > to_date:
                in_period = False
            # If opened on/before to_date and settled AFTER to_date, it was still ACTIVE as of to_date!
            if to_date and open_tx.txn_date <= to_date and settle_tx.txn_date > to_date:
                days_open = max(0, (as_of_date - d_open).days) if d_open else 0
                active_attached = []
                seen_active_nid: set[int] = set()
                for nitem in notes_by_deposit.get(stk, []) + notes_by_tx.get(open_tx.id, []):
                    if nitem["id"] not in seen_active_nid:
                        seen_active_nid.add(nitem["id"])
                        active_attached.append(nitem)
                active_row = {
                    "deposit_account": stk,
                    "bank_code": open_tx.bank_code,
                    "account_number": open_tx.account_number,
                    "open_tx_id": open_tx.id,
                    "open_date": open_tx.txn_date,
                    "open_ref": open_tx.reference_number,
                    "description": open_tx.description,
                    "principal": principal,
                    "days_elapsed": days_open,
                    "notes": active_attached,
                }
                if not q_norm or q_norm in normalize_text(f"{stk} {open_tx.description} {open_tx.bank_code}"):
                    active_deposits.append(active_row)
            if in_period:
                attached = []
                seen_nid: set[int] = set()
                for nitem in (
                    notes_by_deposit.get(stk, [])
                    + notes_by_tx.get(settle_tx.id, [])
                    + notes_by_tx.get(open_tx.id, [])
                ):
                    if nitem["id"] not in seen_nid:
                        seen_nid.add(nitem["id"])
                        attached.append(nitem)
                row_obj = {
                    "deposit_account": stk,
                    "bank_code": settle_tx.bank_code,
                    "account_number": settle_tx.account_number,
                    "open_tx_id": open_tx.id,
                    "open_date": open_tx.txn_date,
                    "open_description": open_tx.description,
                    "settle_tx_id": settle_tx.id,
                    "settle_date": settle_tx.txn_date,
                    "settle_ref": settle_tx.reference_number,
                    "settle_description": settle_tx.description,
                    "principal": principal,
                    "settled_amount": settled_total,
                    "interest_amount": interest_amt,
                    "days_held": days_held,
                    "annual_rate_pct": annual_rate,
                    "notes": attached,
                }
                if not q_norm or q_norm in normalize_text(
                    f"{stk} {open_tx.description} {settle_tx.description} {settle_tx.reference_number}"
                ):
                    settled_deposits.append(row_obj)
        elif opens and not settles:
            open_tx = opens[0]
            if to_date and open_tx.txn_date > to_date:
                continue
            principal = sum(int(x.debit_amount or 0) for x in opens)
            d_open = _parse_iso_date_safe(open_tx.txn_date)
            days_open = max(0, (as_of_date - d_open).days) if d_open else 0
            attached = []
            seen_nid = set()
            for nitem in notes_by_deposit.get(stk, []) + notes_by_tx.get(open_tx.id, []):
                if nitem["id"] not in seen_nid:
                    seen_nid.add(nitem["id"])
                    attached.append(nitem)
            row_obj = {
                "deposit_account": stk,
                "bank_code": open_tx.bank_code,
                "account_number": open_tx.account_number,
                "open_tx_id": open_tx.id,
                "open_date": open_tx.txn_date,
                "open_ref": open_tx.reference_number,
                "description": open_tx.description,
                "principal": principal,
                "days_elapsed": days_open,
                "notes": attached,
            }
            if not q_norm or q_norm in normalize_text(f"{stk} {open_tx.description} {open_tx.bank_code}"):
                active_deposits.append(row_obj)
        elif settles and not opens:
            for stx in settles:
                if from_date and stx.txn_date < from_date:
                    continue
                if to_date and stx.txn_date > to_date:
                    continue
                unmatched_settlements.append({
                    "deposit_account": stk,
                    "tx_id": stx.id,
                    "txn_date": stx.txn_date,
                    "bank_code": stx.bank_code,
                    "account_number": stx.account_number,
                    "reference_number": stx.reference_number,
                    "description": stx.description,
                    "settled_amount": int(stx.credit_amount or 0),
                })

    settled_deposits.sort(key=lambda r: (r["settle_date"], r["deposit_account"]))
    active_deposits.sort(key=lambda r: (r["open_date"], r["deposit_account"]))

    # 4. Aggregate monthly & quarterly TK 515 rollups
    by_month_map: dict[str, dict[str, Any]] = {}
    by_quarter_map: dict[str, dict[str, Any]] = {}

    def _add_bucket(iso_d: str, field: str, amt: int) -> None:
        if len(iso_d) < 7:
            return
        ym = iso_d[:7]
        m_row = by_month_map.setdefault(
            ym,
            {"month": ym, "demand_interest": 0, "term_deposit_interest": 0, "manual_adjustment": 0, "total": 0},
        )
        m_row[field] += amt
        m_row["total"] += amt
        qt = _quarter_of(iso_d)
        if qt:
            q_row = by_quarter_map.setdefault(
                qt,
                {"quarter": qt, "demand_interest": 0, "term_deposit_interest": 0, "manual_adjustment": 0, "total": 0},
            )
            q_row[field] += amt
            q_row["total"] += amt

    for item in demand_items:
        _add_bucket(item["txn_date"], "demand_interest", item["amount"])
    for dep in settled_deposits:
        _add_bucket(dep["settle_date"], "term_deposit_interest", dep["interest_amount"])
    for nitem in period_notes:
        if nitem["include_in_total"] and nitem["amount"] != 0:
            _add_bucket(nitem["entry_date"], "manual_adjustment", nitem["amount"])

    demand_total = sum(x["amount"] for x in demand_items)
    td_interest_total = sum(x["interest_amount"] for x in settled_deposits)
    td_principal_settled = sum(x["principal"] for x in settled_deposits)
    active_td_principal = sum(x["principal"] for x in active_deposits)
    bank_fin_total = demand_total + td_interest_total
    manual_included_total = sum(x["amount"] for x in period_notes if x["include_in_total"])
    manual_memo_total = sum(x["amount"] for x in period_notes if not x["include_in_total"])
    total_fin_rev = bank_fin_total + manual_included_total

    # 5. Sales revenue (TK 511) for the same period so user sees full revenue picture (511 + 515)
    sale_q = select(InvSale).where(InvSale.status != "void")
    if from_date:
        sale_q = sale_q.where(InvSale.ngay >= from_date)
    if to_date:
        sale_q = sale_q.where(InvSale.ngay <= to_date)
    sale_rows = list(db.scalars(sale_q))
    sales_count = len(sale_rows)
    sales_pre_vat = int(round(sum(float(s.tong_truoc_thue or 0) for s in sale_rows)))
    sales_vat = int(round(sum(float(s.tong_thue or 0) for s in sale_rows)))
    sales_total = int(round(sum(float(s.tong_tien or 0) for s in sale_rows)))

    # Bank fee / finance expense reference (for context)
    fee_q = select(BankTransaction)
    if from_date:
        fee_q = fee_q.where(BankTransaction.txn_date >= from_date)
    if to_date:
        fee_q = fee_q.where(BankTransaction.txn_date <= to_date)
    if bank_filter:
        fee_q = fee_q.where(BankTransaction.bank_code == bank_filter)
    fee_txs = list(db.scalars(fee_q))
    bank_fee_total = sum(int(t.fee_amount or 0) for t in fee_txs) + sum(
        int(t.debit_amount or 0) for t in fee_txs if t.category == "bank_fee"
    )
    bank_fee_vat_total = sum(int(t.vat_amount or 0) for t in fee_txs)

    return {
        "from_date": from_date,
        "to_date": to_date,
        "bank_code": bank_filter,
        "summary": {
            "demand_interest_count": len(demand_items),
            "demand_interest_total": demand_total,
            "term_deposit_settled_count": len(settled_deposits),
            "term_deposit_settled_principal": td_principal_settled,
            "term_deposit_interest_total": td_interest_total,
            "bank_financial_revenue_total": bank_fin_total,
            "manual_notes_count": len(period_notes),
            "manual_included_total": manual_included_total,
            "manual_memo_total": manual_memo_total,
            "total_financial_revenue": total_fin_rev,
            "active_term_deposit_count": len(active_deposits),
            "active_term_deposit_principal": active_td_principal,
            "unmatched_settlement_count": len(unmatched_settlements),
            "bank_fee_total": bank_fee_total,
            "bank_fee_vat_total": bank_fee_vat_total,
            "sales_invoice_count": sales_count,
            "sales_revenue_pre_vat": sales_pre_vat,
            "sales_revenue_vat": sales_vat,
            "sales_revenue_total": sales_total,
            "grand_total_revenue_pre_vat": sales_pre_vat + total_fin_rev,
            "grand_total_revenue_with_vat": sales_total + total_fin_rev,
        },
        "by_month": [by_month_map[k] for k in sorted(by_month_map)],
        "by_quarter": [by_quarter_map[k] for k in sorted(by_quarter_map)],
        "demand_interest_items": demand_items,
        "settled_term_deposits": settled_deposits,
        "active_term_deposits": active_deposits,
        "unmatched_settlements": unmatched_settlements,
        "notes": period_notes,
    }

