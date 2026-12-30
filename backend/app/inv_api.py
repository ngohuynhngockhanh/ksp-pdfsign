"""API ton kho (admin-only): /api/inv/*."""
from __future__ import annotations

import json
import re
import secrets
import threading as _threading
import time as _time
import uuid as _uuid
from datetime import datetime, timedelta, timezone

import pypdfium2 as pdfium
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import ai, audit, customs, email_sync, ihoadon, ihoadon_delivery, ihoadon_sign, ihoadon_sync, inv_export, inv_import, inventory, money, nas, storage, tax
from .auth import CurrentUser, require_admin
from .config import Settings, get_settings
from .db import (
    Customer,
    Document,
    InvCustomsCost,
    InvCustomsDecl,
    InvCustomsLine,
    InvIssue,
    InvIssueLine,
    IhoadonInvoice,
    InvItem,
    InvItemAlias,
    InvMove,
    InvProduction,
    InvProductionLine,
    InvPurchase,
    InvPurchaseLine,
    InvRecipe,
    InvRecipeLine,
    InvSale,
    InvSaleLine,
    InvWarehouse,
    JobRun,
    Share,
    get_session,
)
from .inventory import NegativeStockError, PostConflictError, PostError, normalize_name
from .storage import read_upload_limited
from .schemas import (
    AssembleIn,
    BulkIds,
    PostOverrideIn,
    DescribeBomIn,
    InvCustomsCostOut,
    InvCustomsDeclOut,
    InvCustomsLineOut,
    InvCustomsUpdate,
    InvImportUrlIn,
    IhoadonDraftIn,
    IhoadonDraftDeliveryIn,
    IhoadonSendEmailIn,
    IhoadonSignIn,
    InvIssueIn,
    InvIssueLineOut,
    InvIssueOut,
    InvItemCreate,
    InvItemOut,
    InvItemUpdate,
    EmailSyncRunIn,
    EmailSyncSettingsIn,
    EmailSyncSettingsOut,
    EmailSyncTestIn,
    InvPurchaseLineOut,
    InvPurchaseOut,
    InvPurchaseUpdate,
    InvRecipeIn,
    InvRecipeOut,
    InvSaleLineOut,
    SuggestBomIn,
    InvSaleOut,
    InvSaleSummaryOut,
    InvSaleUpdate,
    InvWarehouseOut,
    OpeningImportResult,
    SaleDraftExportIn,
    StockReport,
    SuggestInvoiceLinesIn,
    StockRowOut,
)


class StockCardRow(BaseModel):
    id: int
    ngay: str
    loai: str
    loai_label: str
    nhap: float
    xuat: float
    don_gia: float
    gia_tri: float
    ton: float
    ton_gia_tri: float
    ref_type: str = ""
    ref_id: int | None = None
    lot_number: str = ""
    serial_numbers: str = ""

router = APIRouter(prefix="/api/inv")


def _audit(db, user, action: str, target: str = "", detail: str = "") -> None:
    audit.record(db, user.username, user.role, user.ip, action, target, detail)


def _neg(e: NegativeStockError) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail=e.detail())


def _jload(s: str) -> list:
    try:
        return json.loads(s or "[]")
    except json.JSONDecodeError:
        return []


_STATUS_VI = {"draft": "Nháp", "posted": "Đã ghi sổ", "reviewed": "Đã duyệt", "void": "Đã hủy"}


def _export_scope(stmt, Model, ids: str, tu: str, den: str, status_f: str):
    """Loc pham vi xuat: co ids -> uu tien loc theo ids (bo qua tu/den/status_f).
    Khong co ids -> loc theo status_f + tu/den (giong list-endpoint)."""
    if ids.strip():
        try:
            id_list = [int(x) for x in ids.split(",") if x.strip()]
        except ValueError:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "ids không hợp lệ")
        return stmt.where(Model.id.in_(id_list))
    if status_f:
        stmt = stmt.where(Model.status == status_f)
    if tu:
        stmt = stmt.where(Model.ngay >= tu)
    if den:
        stmt = stmt.where(Model.ngay <= den)
    return stmt


# ---------------------------------------------------------------------------
# Danh muc
# ---------------------------------------------------------------------------
@router.get("/warehouses", response_model=list[InvWarehouseOut])
def list_warehouses(
    user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    return [
        InvWarehouseOut(id=w.id, code=w.code, name=w.name)
        for w in db.scalars(select(InvWarehouse).order_by(InvWarehouse.id))
    ]


def _item_out(i: InvItem) -> InvItemOut:
    return InvItemOut(
        id=i.id, ma_hang=i.ma_hang, ten=i.ten, dvt=i.dvt,
        note=i.note, active=i.active, product_id=i.product_id,
    )


@router.get("/items", response_model=list[InvItemOut])
def list_items(
    q: str = "",
    include_inactive: bool = False,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    stmt = select(InvItem)
    if not include_inactive:
        stmt = stmt.where(InvItem.active.is_(True))
    if q.strip():
        like = f"%{q.strip()}%"
        norm = f"%{normalize_name(q)}%"
        stmt = stmt.where(
            InvItem.ten.ilike(like) | InvItem.ma_hang.ilike(like) | InvItem.ten_norm.ilike(norm)
        )
    stmt = stmt.order_by(InvItem.ma_hang).limit(5000)
    return [_item_out(i) for i in db.scalars(stmt)]


_MISA_SEQ_PATTERNS = {
    # Bo qua ma cu HH9xxx (tu sinh truoc dong bo MISA) va ma dang ngay 6+ chu so (vd HH080826)
    "HH": (re.compile(r"^HH([1-8]\d{2,3})$"), 3),
    "TP": (re.compile(r"^TP0*(\d{1,4})$"), 4),
    "NVL": (re.compile(r"^NVL0*(\d{1,4})$"), 0),
}
_HH9_RE = re.compile(r"^HH9(\d{3,})$")


@router.get("/items/suggest-code")
def suggest_item_code(
    prefix: str = "HH",
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Goi y ma hang tiep theo noi tiep danh muc MISA ke toan (HH6xx+, TP00xx+, NVLxx+)."""
    pfx = (prefix or "HH").strip().upper()
    if not re.fullmatch(r"[A-Z0-9_]{1,12}", pfx):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Prefix mã hàng không hợp lệ")
    existing = {ma for ma in db.scalars(select(InvItem.ma_hang)) if ma}
    spec = _MISA_SEQ_PATTERNS.get(pfx)
    if spec:
        pat, pad = spec
        best = 0
        for ma in existing:
            m = pat.match(ma)
            if m:
                best = max(best, int(m.group(1)))
        if best == 0 and pfx == "HH":
            # Fallback cho CSDL rong/chua nap MISA: noi tiep HH00xxx hoac HH9xxx neu co
            for ma in existing:
                m0 = re.match(r"^HH0*(\d{1,4})$", ma)
                if m0:
                    val = int(m0.group(1))
                    if val < 9000:
                        best = max(best, val)
            if best == 0:
                best_legacy = 0
                for ma in existing:
                    m9 = _HH9_RE.match(ma)
                    if m9:
                        best_legacy = max(best_legacy, int(m9.group(1)))
                if best_legacy > 0:
                    cand = f"HH9{best_legacy + 1:03d}"
                    return {"code": cand, "prefix": pfx}
        nxt = best + 1
        while True:
            cand = f"{pfx}{nxt:0{pad}d}" if pad else f"{pfx}{nxt}"
            if cand not in existing:
                return {"code": cand, "prefix": pfx}
            nxt += 1

    # Custom prefix
    pat = re.compile(rf"^{re.escape(pfx)}0*(\d{{1,5}})$")
    best = 0
    for ma in existing:
        m = pat.match(ma)
        if m:
            best = max(best, int(m.group(1)))
    nxt = best + 1
    while f"{pfx}{nxt}" in existing:
        nxt += 1
    return {"code": f"{pfx}{nxt}", "prefix": pfx}


def _last_thue_suat(db: Session, item_id: int) -> float:
    """Thue suat cua lan mua gan nhat (da ghi so) cua mat hang -> uoc luong gia von co thue."""
    last = db.scalars(
        select(InvPurchaseLine)
        .join(InvPurchase, InvPurchaseLine.invoice_id == InvPurchase.id)
        .where(InvPurchaseLine.item_id == item_id, InvPurchase.status == "posted")
        .order_by(InvPurchase.ngay.desc())
    ).first()
    return last.thue_suat if last and last.thue_suat else 8.0


@router.get("/items/{item_id}/cost")
def item_cost(
    item_id: int,
    ngay: str = "",
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Gia von binh quan (chua thue) + thue suat uoc luong + kha dung tai ngay, cho 1 mat hang.

    Dung khi user tu chon linh kien (khong qua AI) trong panel Ghep bo.
    """
    it = db.get(InvItem, item_id)
    if not it:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy mặt hàng")
    ton = gia_tri = 0.0
    best_wh: tuple[int, float] | None = None  # (warehouse_id, ton) kho co ton nhieu nhat
    for r in inventory.stock_snapshot(db):
        if r.item_id == item_id:
            ton += r.ton
            gia_tri += r.gia_tri
            if r.ton > inventory.EPS and (best_wh is None or r.ton > best_wh[1]):
                best_wh = (r.warehouse_id, r.ton)
    don_gia_bq = gia_tri / ton if ton > inventory.EPS else 0.0
    kha_dung = 0.0
    best_wh_avail: tuple[int, float] | None = None  # kho co kha dung nhieu nhat TAI NGAY do
    if ngay:
        for r in inventory.availability(db, ngay):
            if r.item_id == item_id:
                kha_dung += r.kha_dung or 0.0
                if (r.kha_dung or 0.0) > inventory.EPS and (
                    best_wh_avail is None or (r.kha_dung or 0.0) > best_wh_avail[1]
                ):
                    best_wh_avail = (r.warehouse_id, r.kha_dung or 0.0)
    # Uu tien kho co kha dung tai ngay HD; neu chua ro ngay hoac chua co ton tai
    # ngay do thi fallback ve kho dang giu ton nhieu nhat (giup UI khong mac
    # dinh sai kho "HH" cho hang von thuc chat nam o kho NVL/TP).
    warehouse_id = (best_wh_avail or best_wh)[0] if (best_wh_avail or best_wh) else None
    return {
        "dvt": it.dvt,
        "don_gia_bq": round(don_gia_bq, 2),
        "thue_suat_est": _last_thue_suat(db, item_id),
        "ton_hien_tai": round(ton, 4),
        "kha_dung_tai_ngay": round(kha_dung, 4),
        "warehouse_id": warehouse_id,
    }


@router.post("/items", response_model=InvItemOut)
def create_item(
    body: InvItemCreate,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    ma = body.ma_hang.strip()
    if not ma or not body.ten.strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cần mã hàng và tên hàng")
    if db.scalars(select(InvItem).where(InvItem.ma_hang == ma)).first():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Mã hàng '{ma}' đã tồn tại")
    it = InvItem(
        ma_hang=ma, ten=body.ten.strip(), ten_norm=normalize_name(body.ten),
        dvt=body.dvt.strip(), note=body.note,
    )
    db.add(it)
    db.commit()
    db.refresh(it)
    _audit(db, user, "inv_item_create", ma, body.ten[:100])
    return _item_out(it)


@router.patch("/items/{item_id}", response_model=InvItemOut)
def update_item(
    item_id: int,
    body: InvItemUpdate,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    it = db.get(InvItem, item_id)
    if not it:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy mặt hàng")
    old_ma = it.ma_hang
    renamed = False
    if body.ma_hang is not None:
        new_ma = body.ma_hang.strip()
        if not new_ma:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mã hàng không được để trống")
        if new_ma != it.ma_hang:
            clash = db.scalars(
                select(InvItem).where(InvItem.ma_hang == new_ma, InvItem.id != item_id)
            ).first()
            if clash:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, f"Mã hàng '{new_ma}' đã tồn tại (#{clash.id})"
                )
            it.ma_hang = new_ma
            renamed = True
    if body.ten is not None:
        it.ten = body.ten.strip()
        it.ten_norm = normalize_name(it.ten)
    if body.dvt is not None:
        it.dvt = body.dvt.strip()
    if body.note is not None:
        it.note = body.note
    if body.active is not None:
        it.active = body.active
    if body.product_id is not None:
        it.product_id = body.product_id or None
    db.commit()
    db.refresh(it)
    if renamed:
        _audit(db, user, "inv_item_rename", f"{old_ma} → {it.ma_hang}", it.ten[:80])
    return _item_out(it)


@router.post("/items/import-misa")
async def import_misa_catalog(
    file: UploadFile = File(...),
    dry_run: bool = True,
    update_names: bool = False,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Import danh muc vat tu MISA (3 cot: Ma | Ten | Kho ngam dinh) vao inv_items."""
    data = await read_upload_limited(file, max_bytes=25 * 1024 * 1024)
    try:
        rows = inv_import.parse_misa_catalog_xlsx(data)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Không đọc được file Excel MISA: {e}")

    existing = {it.ma_hang: it for it in db.scalars(select(InvItem))}
    to_create = [r for r in rows if r["ma_hang"] not in existing]
    to_update = [
        r for r in rows
        if r["ma_hang"] in existing and update_names and r["ten"] and existing[r["ma_hang"]].ten != r["ten"]
    ]
    if dry_run:
        return {
            "dry_run": True,
            "total_rows": len(rows),
            "existing": len(rows) - len(to_create),
            "to_create": len(to_create),
            "to_update": len(to_update),
            "preview_create": to_create[:50],
        }

    res = inv_import.apply_misa_catalog(db, rows, update_names=update_names)
    _audit(
        db,
        user,
        "inv_misa_import",
        file.filename or "",
        f"thêm {res['created']}, cập nhật {res['updated']}, bỏ qua {res['skipped']}",
    )
    return {"dry_run": False, **res}


@router.post("/items/merge")
def merge_items(
    source_id: int,
    target_id: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Gộp mã NGUỒN vào mã ĐÍCH: dồn hết sổ kho + chứng từ, xóa mã nguồn,
    tính lại giá bình quân. Nguồn biến mất, đích giữ nguyên tên/mã."""
    if source_id == target_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Không thể gộp một mã vào chính nó")
    src = db.get(InvItem, source_id)
    tgt = db.get(InvItem, target_id)
    if not src or not tgt:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy mặt hàng")

    # Cac cap (mat hang, kho) bi anh huong tren mã dich (de replay lai)
    pairs = {
        (target_id, m.warehouse_id)
        for m in db.scalars(select(InvMove).where(InvMove.item_id == source_id))
    }
    pairs |= {
        (target_id, m.warehouse_id)
        for m in db.scalars(select(InvMove).where(InvMove.item_id == target_id))
    }
    # Doi item_id nguon -> dich o moi bang tham chieu
    for m in db.scalars(select(InvMove).where(InvMove.item_id == source_id)):
        m.item_id = target_id
    for ln in db.scalars(select(InvPurchaseLine).where(InvPurchaseLine.item_id == source_id)):
        ln.item_id = target_id
    for ln in db.scalars(select(InvSaleLine).where(InvSaleLine.item_id == source_id)):
        ln.item_id = target_id
    for ln in db.scalars(select(InvIssueLine).where(InvIssueLine.item_id == source_id)):
        ln.item_id = target_id
    for ln in db.scalars(select(InvProductionLine).where(InvProductionLine.item_id == source_id)):
        ln.item_id = target_id
    for ln in db.scalars(select(InvProductionLine).where(InvProductionLine.orig_item_id == source_id)):
        ln.orig_item_id = target_id
    for ln in db.scalars(select(InvRecipeLine).where(InvRecipeLine.item_id == source_id)):
        ln.item_id = target_id
    for r in db.scalars(select(InvRecipe).where(InvRecipe.output_item_id == source_id)):
        r.output_item_id = target_id
    for ln in db.scalars(select(InvCustomsLine).where(InvCustomsLine.item_id == source_id)):
        ln.item_id = target_id
    existing_aliases = {
        (a.ten_norm, a.mst_ban)
        for a in db.scalars(select(InvItemAlias).where(InvItemAlias.item_id == target_id))
    }
    for al in list(db.scalars(select(InvItemAlias).where(InvItemAlias.item_id == source_id))):
        if (al.ten_norm, al.mst_ban) in existing_aliases:
            db.delete(al)
        else:
            al.item_id = target_id
            existing_aliases.add((al.ten_norm, al.mst_ban))
    src_ma = src.ma_hang
    db.delete(src)
    db.flush()
    try:
        inventory.validate_pairs(db, pairs)  # tinh lai gia binh quan + chan am kho + sync phieu xuat
    except NegativeStockError as e:
        db.rollback()
        raise _neg(e)
    db.commit()
    _audit(db, user, "inv_item_merge", f"{src_ma} → {tgt.ma_hang}", tgt.ten[:80])
    return _item_out(tgt)


# ---------------------------------------------------------------------------
# Bao cao ton / the kho / kha dung
# ---------------------------------------------------------------------------
def _stock_rows(db: Session, rows) -> list[StockRowOut]:
    items = {i.id: i for i in db.scalars(select(InvItem))}
    whs = {w.id: w for w in db.scalars(select(InvWarehouse))}
    out = []
    for r in rows:
        it = items.get(r.item_id)
        wh = whs.get(r.warehouse_id)
        if not it or not wh:
            continue
        out.append(StockRowOut(
            item_id=r.item_id, ma_hang=it.ma_hang, ten=it.ten, dvt=it.dvt,
            warehouse_id=r.warehouse_id, warehouse_code=wh.code,
            ton=round(r.ton, 4), don_gia_bq=round(r.don_gia_bq, 2),
            gia_tri=r.gia_tri, kha_dung=r.kha_dung, nhap_cuoi=r.nhap_cuoi,
        ))
    out.sort(key=lambda r: (r.warehouse_code, r.ma_hang))
    return out


@router.get("/stock", response_model=StockReport)
def stock_report(
    warehouse_id: int | None = None,
    date: str | None = None,
    all_items: bool = False,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    rows = inventory.stock_snapshot(db, warehouse_id=warehouse_id, as_of=date)
    if not all_items:
        rows = [r for r in rows if abs(r.ton) > inventory.EPS or abs(r.gia_tri) > 0.5]
    out = _stock_rows(db, rows)
    return StockReport(rows=out, tong_gia_tri=sum(r.gia_tri for r in out), ngay=date)


@router.get("/availability", response_model=StockReport)
def availability_report(
    date: str,
    warehouse_id: int | None = None,
    only_available: bool = True,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Kha dung tai ngay `date` — nguon cho picker phieu xuat (chan am kho)."""
    rows = inventory.availability(db, date, warehouse_id=warehouse_id)
    if only_available:
        rows = [r for r in rows if (r.kha_dung or 0) > inventory.EPS]
    out = _stock_rows(db, rows)
    return StockReport(rows=out, tong_gia_tri=sum(r.gia_tri for r in out), ngay=date)


@router.get("/items/{item_id}/card", response_model=list[StockCardRow])
def stock_card(
    item_id: int,
    warehouse_id: int,
    tu: str | None = None,
    den: str | None = None,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    if not db.get(InvItem, item_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy mặt hàng")
    return [
        StockCardRow(**r)
        for r in inventory.stock_card(db, item_id, warehouse_id, tu=tu, den=den)
    ]


@router.get("/items/{item_id}/flow")
def item_flow(
    item_id: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Dong chay 1 mat hang: vao tu dau, chay vao cai gi (SX), ket o dau (chung tu nhap giu).

    Gom timeline tu inv_moves (moi kho chung 1 danh sach, sap theo ngay+uu tien loai+id),
    kem tra nguoc ve chung tu goc (mua/xuat/SX) va cac chung tu NHAP con o trang thai
    nhap dang giu mat hang nay (chua ghi so).
    """
    item = db.get(InvItem, item_id)
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy mặt hàng")

    whs = {w.id: w for w in db.scalars(select(InvWarehouse))}

    # --- Ton hien tai theo kho ---
    ton = [
        {
            "warehouse_code": whs[r.warehouse_id].code,
            "ton": round(r.ton, 4),
            "gia_tri": r.gia_tri,
        }
        for r in inventory.stock_snapshot(db)
        if r.item_id == item_id
        and whs.get(r.warehouse_id)
        and (abs(r.ton) > inventory.EPS or abs(r.gia_tri) > 0.5)
    ]

    # --- Timeline: toan bo dong so cua mat hang, gop moi kho, sap theo thoi gian ---
    moves = list(db.scalars(select(InvMove).where(InvMove.item_id == item_id)))
    moves.sort(key=inventory.sort_key)

    purchase_ids = {m.ref_id for m in moves if m.ref_type == "purchase" and m.ref_id}
    issue_ids = {m.ref_id for m in moves if m.ref_type == "issue" and m.ref_id}
    prod_ids = {m.ref_id for m in moves if m.ref_type == "production" and m.ref_id}
    customs_ids = {m.ref_id for m in moves if m.ref_type == "customs" and m.ref_id}

    purchases = {
        p.id: p for p in db.scalars(select(InvPurchase).where(InvPurchase.id.in_(purchase_ids)))
    } if purchase_ids else {}
    issues = {
        i.id: i for i in db.scalars(select(InvIssue).where(InvIssue.id.in_(issue_ids)))
    } if issue_ids else {}
    prods = {
        p.id: p for p in db.scalars(select(InvProduction).where(InvProduction.id.in_(prod_ids)))
    } if prod_ids else {}
    customs_decls = {
        d.id: d for d in db.scalars(select(InvCustomsDecl).where(InvCustomsDecl.id.in_(customs_ids)))
    } if customs_ids else {}
    cust_ids = {i.customer_id for i in issues.values() if i.customer_id}
    customers = {
        c.id: c for c in db.scalars(select(Customer).where(Customer.id.in_(cust_ids)))
    } if cust_ids else {}

    # Thanh pham dau ra cua cac LSX lien quan (dich den cho dong sx_out)
    out_lines: dict[int, list[dict]] = {}
    if prod_ids:
        items_map = {i.id: i for i in db.scalars(select(InvItem))}
        for ln in db.scalars(
            select(InvProductionLine).where(
                InvProductionLine.production_id.in_(prod_ids),
                InvProductionLine.chieu == "ra",
            )
        ):
            it = items_map.get(ln.item_id)
            out_lines.setdefault(ln.production_id, []).append({
                "ma_hang": it.ma_hang if it else "",
                "ten": it.ten if it else "",
                "so_luong": ln.so_luong,
            })

    def _doc(m: InvMove) -> dict | None:
        if m.ref_type == "purchase" and m.ref_id in purchases:
            p = purchases[m.ref_id]
            label = f"HĐ mua {p.so_hd or ('#' + str(p.id))}"
            if p.ten_ban:
                label += f" · {p.ten_ban}"
            return {"kind": "purchase", "id": p.id, "label": label, "status": p.status}
        if m.ref_type == "issue" and m.ref_id in issues:
            iss = issues[m.ref_id]
            cust = customers.get(iss.customer_id)
            label = iss.so_ct or f"PX nháp #{iss.id}"
            if cust:
                label += f" · {cust.name}"
            return {"kind": "issue", "id": iss.id, "label": label, "status": iss.status}
        if m.ref_type == "production" and m.ref_id in prods:
            prod = prods[m.ref_id]
            label = prod.so_ct or f"LSX nháp #{prod.id}"
            return {"kind": "production", "id": prod.id, "label": label, "status": prod.status}
        if m.ref_type == "customs" and m.ref_id in customs_decls:
            d = customs_decls[m.ref_id]
            return {"kind": "customs", "id": d.id, "label": f"TKNK {d.so_to_khai}", "status": d.status}
        if m.ref_type == "opening":
            return {"kind": "opening", "id": None, "label": "Tồn đầu kỳ", "status": "posted"}
        if m.ref_type:
            return {"kind": m.ref_type, "id": m.ref_id, "label": m.ref_type, "status": ""}
        return None

    so_du_kho: dict[int, float] = {}
    steps = []
    for m in moves:
        wh = whs.get(m.warehouse_id)
        inbound = m.loai in inventory.IN_TYPES or (m.loai == "dieu_chinh" and m.so_luong >= 0)
        signed_qty = abs(m.so_luong) if inbound else -abs(m.so_luong)
        so_du_kho[m.warehouse_id] = so_du_kho.get(m.warehouse_id, 0.0) + signed_qty
        flow_to = out_lines.get(m.ref_id) if (m.loai == "sx_out" and m.ref_id) else None
        steps.append({
            "ngay": m.ngay,
            "loai": m.loai,
            "loai_label": inventory.LOAI_LABELS.get(m.loai, m.loai),
            "warehouse_code": wh.code if wh else "",
            "so_luong": round(signed_qty, 4),
            "gia_tri": m.gia_tri if inbound else -m.gia_tri,
            "so_du": round(so_du_kho[m.warehouse_id], 4),
            "doc": _doc(m),
            "flow_to": flow_to,
        })

    # --- Ket o dau: chung tu NHAP (draft) dang giu mat hang nay ---
    stuck = []
    for ln in db.scalars(
        select(InvIssueLine)
        .join(InvIssue, InvIssueLine.issue_id == InvIssue.id)
        .where(InvIssueLine.item_id == item_id, InvIssue.status == "draft")
    ):
        iss = issues.get(ln.issue_id) or db.get(InvIssue, ln.issue_id)
        wh = whs.get(ln.warehouse_id)
        stuck.append({
            "kind": "issue",
            "id": iss.id,
            "label": iss.so_ct or f"Phiếu xuất nháp #{iss.id}",
            "ngay": iss.ngay,
            "so_luong": ln.so_luong,
            "warehouse_code": wh.code if wh else "",
        })
    for ln in db.scalars(
        select(InvProductionLine)
        .join(InvProduction, InvProductionLine.production_id == InvProduction.id)
        .where(
            InvProductionLine.item_id == item_id,
            InvProductionLine.chieu == "vao",
            InvProduction.status == "draft",
        )
    ):
        prod = prods.get(ln.production_id) or db.get(InvProduction, ln.production_id)
        wh = whs.get(ln.warehouse_id)
        stuck.append({
            "kind": "production",
            "id": prod.id,
            "label": prod.so_ct or f"Lệnh SX nháp #{prod.id}",
            "ngay": prod.ngay,
            "so_luong": ln.so_luong,
            "warehouse_code": wh.code if wh else "",
        })

    return {
        "item": {"id": item.id, "ma_hang": item.ma_hang, "ten": item.ten, "dvt": item.dvt},
        "ton": ton,
        "steps": steps,
        "stuck": stuck,
    }


# ---------------------------------------------------------------------------
# Import ton dau ky tu Excel
# ---------------------------------------------------------------------------
@router.post("/opening/import", response_model=OpeningImportResult)
async def opening_import(
    file: UploadFile = File(...),
    dry_run: bool = True,
    ngay: str = "2025-12-31",
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    data = await read_upload_limited(file, max_bytes=25 * 1024 * 1024)
    try:
        parsed = inv_import.parse_opening_xlsx(data)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Không đọc được file Excel: {e}")

    preview = []
    for ma, it in parsed["items"].items():
        for wh, s in it["stocks"].items():
            if s.get("skip") or s["sl"] <= 0:
                continue
            preview.append({
                "ma_hang": ma, "ten": it["ten"], "dvt": it["dvt"], "kho": wh,
                "so_luong": s["sl"], "gia_tri": s["gt"],
                "don_gia": round(s["gt"] / s["sl"], 2) if s["sl"] else 0,
            })
    preview.sort(key=lambda r: (r["kho"], r["ma_hang"]))

    applied = None
    if not dry_run:
        try:
            applied = inv_import.apply_opening(db, parsed, ngay=ngay)
        except PermissionError as e:
            raise HTTPException(status.HTTP_409_CONFLICT, str(e))
        _audit(
            db, user, "inv_opening_import", file.filename or "",
            f"{applied['moves']} dòng tồn · {parsed['tong']['tong_gia_tri']:,.0f}đ",
        )
    return OpeningImportResult(
        dry_run=dry_run, tong=parsed["tong"], warnings=parsed["warnings"],
        preview=preview, applied=applied,
    )


# ---------------------------------------------------------------------------
# Hoa don mua vao
# ---------------------------------------------------------------------------
def _purchase_out(db: Session, inv: InvPurchase, with_lines: bool = True) -> InvPurchaseOut:
    items = {i.id: i for i in db.scalars(select(InvItem))}
    lines = []
    if with_lines:
        all_items = [i for i in items.values() if i.active]
        aliases = inv_import.load_purchase_aliases(db)
        for ln in sorted(inv.lines, key=lambda x: (x.stt, x.id)):
            it = items.get(ln.item_id) if ln.item_id else None
            sugg = []
            if not ln.item_id:
                _m, _k, cands = inv_import.match_suggestions(
                    all_items, ln.ten_raw, aliases=aliases, mst_ban=inv.mst_ban
                )
                sugg = [
                    {
                        "item_id": c.id, "ma_hang": c.ma_hang, "ten": c.ten, "dvt": c.dvt,
                        "score": round(r, 2),
                        "reason": ("Trùng 100%" if r >= 0.99 else f"Giống {round(r * 100)}%")
                        + (f" · cùng ĐVT" if c.dvt and c.dvt == ln.dvt else ""),
                    }
                    for c, r in cands
                ]
            lines.append(InvPurchaseLineOut(
                id=ln.id, stt=ln.stt, ten_raw=ln.ten_raw, dvt=ln.dvt,
                so_luong=ln.so_luong, don_gia=ln.don_gia, thanh_tien=ln.thanh_tien,
                thue_suat=ln.thue_suat, item_id=ln.item_id,
                item_ma_hang=it.ma_hang if it else "", item_ten=it.ten if it else "",
                warehouse_id=ln.warehouse_id, match_kind=ln.match_kind,
                confidence=ln.confidence, warnings=_jload(ln.warnings),
                suggestions=sugg,
            ))
    dup_of = inv.dup_of
    warnings = _jload(inv.warnings)
    if dup_of and not db.get(InvPurchase, dup_of):
        dup_of = None
        warnings = [w for w in warnings if w.get("code") != "trung_hd"]

    return InvPurchaseOut(
        id=inv.id, so_hd=inv.so_hd, ky_hieu=inv.ky_hieu, mst_ban=inv.mst_ban,
        ten_ban=inv.ten_ban, ngay=inv.ngay,
        tong_truoc_thue=inv.tong_truoc_thue, tong_thue=inv.tong_thue,
        tong_tien=inv.tong_tien, source=inv.source, status=inv.status,
        loai=inv.loai or "hang_hoa",
        confidence=inv.confidence, warnings=warnings, dup_of=dup_of,
        created_at=inv.created_at.isoformat() if inv.created_at else "",
        doc_url=f"/api/inv/purchase/{inv.id}/file" if inv.doc_id else "",
        lines=lines,
    )


def _import_one_file(
    db: Session, settings: Settings, user: CurrentUser, name: str, content: bytes
) -> dict:
    """Parse 1 file (XML/PDF) hoa don mua vao -> tao draft + audit. Tra ve dict ket qua."""
    try:
        if name.lower().endswith(".xml") or content.lstrip()[:5] == b"<?xml":
            data = inv_import.parse_purchase_xml(content)
            doc_id = storage.save_upload(content, suffix=".xml")
            suffix = ".xml"
        elif content.startswith(b"%PDF"):
            data = inv_import.parse_purchase_pdf(content)
            suffix = ".pdf"
            _items = data.get("items") or []
            # thanh_tien tu bang PDF con la CHUOI ('1.975.001') -> phai parse_num
            _rong_gia_tri = (
                sum(money.parse_num(it.get("thanh_tien")) for it in _items) == 0
                and money.parse_num(data.get("tong_truoc_thue")) > 0
            )
            if not _items or _rong_gia_tri:
                # PDF khong co bang text, HOAC bang bi boc RONG gia tri (bang scan
                # loi anh -> pdfplumber doc duoc khung nhung khong ra so) -> thu AI
                try:
                    data = inv_import.extract_purchase_ai(settings, content)
                except ai.AINotConfigured:
                    data["warnings"] = (data.get("warnings") or []) + [{
                        "code": "scan",
                        "msg": "PDF scan không đọc được bảng, AI chưa bật — nhập tay từng dòng",
                    }]
                    data["confidence"] = 0.3
                except ai.AIError as e:
                    data["warnings"] = (data.get("warnings") or []) + [{
                        "code": "ai_loi", "msg": f"AI lỗi: {e} — nhập tay từng dòng",
                    }]
                    data["confidence"] = 0.3
            doc_id = storage.save_upload(content, suffix=".pdf")
        else:
            raise ValueError("Chỉ nhận file PDF hoặc XML hóa đơn")
        inv = inv_import.create_purchase_draft(db, data, doc_id=doc_id, doc_suffix=suffix)
        _audit(db, user, "inv_purchase_upload", name, f"HĐ #{inv.id} · {inv.ten_ban[:80]}")
        return {"filename": name, "ok": True, "purchase_id": inv.id,
                "confidence": inv.confidence, "dup_of": inv.dup_of}
    except Exception as e:  # noqa: BLE001
        return {"filename": name, "ok": False, "error": str(e)}


@router.post("/purchase/upload")
async def purchase_upload(
    files: list[UploadFile] = File(...),
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Upload nhieu file hoa don (XML/PDF/ZIP). Moi file (hoac moi file trong ZIP) -> 1 draft (hoac loi)."""
    results = []
    for f in files:
        name = f.filename or "file"
        content = await read_upload_limited(f, max_bytes=50 * 1024 * 1024)
        try:
            expanded = inv_import.expand_zip(name, content)
        except inv_import.ZipLimitError as e:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, str(e)) from e
        except Exception as e:  # noqa: BLE001
            results.append({"filename": name, "ok": False, "error": str(e)})
            continue
        for sub_name, sub_content in expanded:
            results.append(_import_one_file(db, settings, user, sub_name, sub_content))
    return {"results": results}


@router.post("/purchase/import-url")
async def purchase_import_url(
    body: InvImportUrlIn,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Import HD tu link (Google Drive folder/file, hoac link PDF/XML/ZIP truc tiep)."""
    try:
        files = inv_import.fetch_from_url(body.url)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    results = []
    for name, content in files:
        try:
            expanded = inv_import.expand_zip(name, content)
        except inv_import.ZipLimitError as e:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, str(e)) from e
        except Exception as e:  # noqa: BLE001
            results.append({"filename": name, "ok": False, "error": str(e)})
            continue
        for sub_name, sub_content in expanded:
            results.append(_import_one_file(db, settings, user, sub_name, sub_content))
    _audit(db, user, "inv_import_url", body.url[:255], f"{len(results)} file")
    return {"results": results}


@router.post("/purchase/bang-ke")
async def purchase_bang_ke(
    file: UploadFile = File(...),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Doi chieu bang ke hoa don mua vao (Excel ke khai thue) voi cac HD da import."""
    data = await read_upload_limited(file, max_bytes=25 * 1024 * 1024)
    try:
        rows = inv_import.parse_bang_ke_xlsx(data)
        result = inv_import.reconcile_bang_ke(db, rows)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except Exception as e:  # noqa: BLE001 — file hong/khong phai xlsx
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Không đọc được file Excel bảng kê: {e}")
    _audit(
        db, user, "inv_bang_ke", file.filename or "",
        f"khớp {len(result['khop'])} · lệch tiền {len(result['lech_tien'])} · "
        f"thiếu file {len(result['thieu_file'])} · ngoài bảng kê {len(result['ngoai_bang_ke'])}",
    )
    return result


@router.post("/purchase", response_model=InvPurchaseOut)
def purchase_create_manual(
    body: InvPurchaseUpdate,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Tao hoa don mua nhap tay (phieu ban le khong co PDF/XML)."""
    data = {
        "source": "manual",
        "so_hd": body.so_hd or "", "ky_hieu": body.ky_hieu or "",
        "mst_ban": body.mst_ban or "", "ten_ban": body.ten_ban or "",
        "ngay": body.ngay or "",
        "items": [ln.model_dump() | {"ten": ln.ten_raw} for ln in (body.lines or [])],
        "confidence": 1.0,
    }
    inv = inv_import.create_purchase_draft(db, data)
    # Nhap tay: giu item da chon neu co
    if body.lines:
        for ln, src in zip(sorted(inv.lines, key=lambda x: (x.stt, x.id)), body.lines):
            if src.item_id:
                ln.item_id = src.item_id
                ln.match_kind = "manual"
            if src.warehouse_id:
                ln.warehouse_id = src.warehouse_id
        db.commit()
    _audit(db, user, "inv_purchase_manual", f"HĐ #{inv.id}", inv.ten_ban[:100])
    return _purchase_out(db, inv)


@router.post("/purchase/sync-nas")
def purchase_sync_nas(
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Dong bo file goc HD mua len NAS theo checksum: chi upload file moi/da doi.

    Duyet moi HD mua co file goc; sync_purchase_file tu bo qua file da co (sha256 khop).
    """
    if not settings.nas_enabled:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "NAS đang tắt (bật trong Cài đặt)")
    synced = skipped = failed = 0
    for p in db.scalars(select(InvPurchase).where(InvPurchase.doc_id != "")):
        try:
            changed, _msg = nas.sync_purchase_file(settings, db, p)
            if changed:
                synced += 1
            else:
                skipped += 1
        except Exception:  # noqa: BLE001
            failed += 1
    _audit(db, user, "inv_purchase_sync_nas", "HĐ mua", f"{synced} sync, {skipped} bỏ qua, {failed} lỗi")
    return {"ok": True, "synced": synced, "skipped": skipped, "failed": failed}


# ---------------------------------------------------------------------------
# Dong bo hoa don PDF/XML tu Zoho Mail (REST API OAuth 2.0 & IMAP)
# ---------------------------------------------------------------------------
@router.get("/email-sync/settings", response_model=EmailSyncSettingsOut)
def email_sync_get_settings(
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Lay cau hinh ket noi Zoho Mail REST API / IMAP."""
    cfg = email_sync.get_zoho_settings(db, settings)
    return EmailSyncSettingsOut(
        enabled=cfg["enabled"],
        mode=cfg.get("mode", "rest_api"),
        client_id=cfg.get("client_id", ""),
        has_client_secret=bool(cfg.get("client_secret")),
        has_refresh_token=bool(cfg.get("refresh_token")),
        accounts_url=cfg.get("accounts_url", "https://accounts.zoho.com"),
        mail_api_url=cfg.get("mail_api_url", "https://mail.zoho.com"),
        server=cfg["server"],
        port=cfg["port"],
        username=cfg["username"],
        has_password=bool(cfg["password"]),
        mailbox=cfg["mailbox"],
        days=cfg["days"],
    )


@router.post("/email-sync/settings", response_model=EmailSyncSettingsOut)
def email_sync_save_settings(
    body: EmailSyncSettingsIn,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Luu cau hinh ket noi Zoho Mail REST API / IMAP vao AppSetting."""
    current = email_sync.get_zoho_settings(db, settings)

    client_id = body.client_id.strip() if body.client_id.strip() else current.get("client_id", "")
    client_secret = body.client_secret.strip() if body.client_secret.strip() else current.get("client_secret", "")
    refresh_token = body.refresh_token.strip() if body.refresh_token.strip() else current.get("refresh_token", "")
    accounts_url = body.accounts_url.strip() or current.get("accounts_url", "https://accounts.zoho.com")
    mail_api_url = body.mail_api_url.strip() or current.get("mail_api_url", "https://mail.zoho.com")

    # Neu user nhap grant_token (code mot lan) -> tu dong exchange lay refresh_token
    if body.grant_token.strip() and client_id and client_secret:
        try:
            token_resp = email_sync.exchange_grant_token(
                client_id=client_id,
                client_secret=client_secret,
                grant_token=body.grant_token.strip(),
                accounts_url=accounts_url,
            )
            if token_resp.get("refresh_token"):
                refresh_token = token_resp["refresh_token"]
        except Exception as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Lỗi đổi Grant Token Zoho: {exc}") from exc

    pwd = body.password.strip() if body.password.strip() else current["password"]
    config = {
        "enabled": "true" if body.enabled else "false",
        "mode": body.mode or "rest_api",
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "accounts_url": accounts_url,
        "mail_api_url": mail_api_url,
        "server": body.server.strip() or "imappro.zoho.com",
        "port": str(body.port or 993),
        "username": body.username.strip(),
        "password": pwd,
        "mailbox": body.mailbox.strip() or "INBOX",
        "days": str(body.days or 30),
    }
    try:
        email_sync.save_zoho_settings(db, config)
    except email_sync.EmailSyncError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    _audit(db, user, "email_sync_save_settings", body.mode, f"Mode: {body.mode}")
    return EmailSyncSettingsOut(
        enabled=body.enabled,
        mode=config["mode"],
        client_id=config["client_id"],
        has_client_secret=bool(config["client_secret"]),
        has_refresh_token=bool(config["refresh_token"]),
        accounts_url=config["accounts_url"],
        mail_api_url=config["mail_api_url"],
        server=config["server"],
        port=int(config["port"]),
        username=config["username"],
        has_password=bool(config["password"]),
        mailbox=config["mailbox"],
        days=int(config["days"]),
    )


@router.post("/email-sync/test")
def email_sync_test(
    body: EmailSyncTestIn,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Kiem tra ket noi Zoho Mail REST API OAuth 2.0 hoac IMAP SSL."""
    current = email_sync.get_zoho_settings(db, settings)
    mode = body.mode or current.get("mode") or ("rest_api" if (body.client_id or body.grant_token or body.refresh_token) else "imap")

    if mode == "rest_api" and (body.client_id or body.grant_token or body.refresh_token or current.get("client_id")):
        client_id = body.client_id.strip() or current.get("client_id", "")
        client_secret = body.client_secret.strip() or current.get("client_secret", "")
        refresh_token = body.refresh_token.strip() or current.get("refresh_token", "")
        grant_token = body.grant_token.strip()
        accounts_url = body.accounts_url.strip() or current.get("accounts_url", "https://accounts.zoho.com")
        mail_api_url = body.mail_api_url.strip() or current.get("mail_api_url", "https://mail.zoho.com")

        try:
            res = email_sync.test_rest_api_connection(
                client_id=client_id,
                client_secret=client_secret,
                refresh_token=refresh_token,
                grant_token=grant_token,
                accounts_url=accounts_url,
                mail_api_url=mail_api_url,
                timeout=getattr(settings, "zoho_imap_timeout", 15.0),
            )
            # Neu co refresh_token moi doi duoc thi luu lai luon
            if res.get("refresh_token") and res["refresh_token"] != current.get("refresh_token"):
                email_sync.save_zoho_settings(db, {"refresh_token": res["refresh_token"]})
            return res
        except email_sync.EmailAuthError as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc))
        except email_sync.EmailConnectionError as exc:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))
        except Exception as exc:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"Lỗi kiểm tra kết nối REST API: {exc}")

    # IMAP mode
    pwd = body.password.strip() if body.password.strip() else current["password"]
    server = body.server.strip() or current["server"] or "imappro.zoho.com"
    port = body.port or current["port"] or 993
    username = body.username.strip() or current["username"]
    mailbox = body.mailbox.strip() or current["mailbox"] or "INBOX"

    try:
        res = email_sync.test_connection(
            server=server,
            port=port,
            username=username,
            password=pwd,
            mailbox=mailbox,
            timeout=getattr(settings, "zoho_imap_timeout", 15.0),
        )
        return res
    except email_sync.EmailAuthError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc))
    except email_sync.EmailConnectionError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))
    except Exception as exc:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"Lỗi kiểm tra kết nối: {exc}")


@router.post("/email-sync/run")
def email_sync_run(
    body: EmailSyncRunIn | None = None,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Chay quet va dong bo hoa don PDF/XML tu Zoho Mail."""
    days = body.days if body and body.days > 0 else 30
    try:
        job = email_sync.run_sync(db, settings, days=days)
    except email_sync.EmailSyncBusy as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    except email_sync.EmailAuthError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc))
    except email_sync.EmailConnectionError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))
    except email_sync.EmailSyncError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))

    _audit(db, user, "email_sync_run", f"Job #{job.id}", job.status)
    stats_data = json.loads(job.stats) if job.stats else {}
    return {
        "id": job.id,
        "kind": job.kind,
        "status": job.status,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "needs_action": bool(job.needs_action),
        "error": job.error or "",
        "stats": stats_data,
    }


@router.get("/email-sync/runs")
def email_sync_runs(
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Liet ke lich su cac lan chay dong bo email."""
    rows = db.scalars(
        select(JobRun).where(JobRun.kind == "email_invoice_sync").order_by(JobRun.id.desc()).limit(30)
    )
    res = []
    for r in rows:
        res.append({
            "id": r.id,
            "kind": r.kind,
            "status": r.status,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            "needs_action": bool(r.needs_action),
            "error": r.error or "",
            "stats": json.loads(r.stats) if r.stats else {},
        })
    return res


@router.get("/purchase", response_model=list[InvPurchaseOut])
def purchase_list(
    status_f: str = "",
    q: str = "",
    tu: str = "",
    den: str = "",
    vat: str = "",
    limit: int = 100,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    stmt = select(InvPurchase)
    if status_f:
        stmt = stmt.where(InvPurchase.status == status_f)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            InvPurchase.ten_ban.ilike(like)
            | InvPurchase.so_hd.ilike(like)
            | InvPurchase.mst_ban.ilike(like)
        )
    if tu:
        stmt = stmt.where(InvPurchase.ngay >= tu)
    if den:
        stmt = stmt.where(InvPurchase.ngay <= den)
    if vat != "":
        # Loc HD co it nhat 1 dong dung thue suat (list khong tra lines -> loc o server)
        stmt = stmt.where(
            InvPurchase.id.in_(
                select(InvPurchaseLine.invoice_id).where(
                    InvPurchaseLine.thue_suat == float(vat)
                )
            )
        )
    # ISO invoice dates sort naturally; keep the newest business date at the top.
    stmt = stmt.order_by(InvPurchase.ngay.desc(), InvPurchase.id.desc()).limit(min(limit, 500))
    return [_purchase_out(db, p, with_lines=False) for p in db.scalars(stmt)]


@router.get("/purchase/export-zip")
def purchase_export_zip(
    tu: str = "",
    den: str = "",
    status_f: str = "",
    ids: str = "",
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Zip cac file goc (PDF/XML) cua cac HD mua khop pham vi loc."""
    stmt = _export_scope(select(InvPurchase), InvPurchase, ids, tu, den, status_f)
    stmt = stmt.order_by(InvPurchase.ngay, InvPurchase.id)
    files: list[tuple[str, bytes]] = []
    for inv in db.scalars(stmt):
        suffix = inv.doc_suffix or ".pdf"
        if not inv.doc_id or not storage.exists(inv.doc_id, suffix):
            continue
        data = storage.read_doc(inv.doc_id, suffix)
        stem = inv_export.sanitize_arcname(f"{inv.ngay}_{inv.so_hd}_{inv.ten_ban[:40]}")
        files.append((f"{stem}{suffix}", data))
    if not files:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có file gốc nào trong phạm vi lọc")
    return inv_export.zip_response(files, "hoa-don-mua.zip")


@router.get("/purchase/export-xlsx")
def purchase_export_xlsx(
    tu: str = "",
    den: str = "",
    status_f: str = "",
    ids: str = "",
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    stmt = _export_scope(select(InvPurchase), InvPurchase, ids, tu, den, status_f)
    stmt = stmt.order_by(InvPurchase.ngay, InvPurchase.id)
    items = {i.id: i for i in db.scalars(select(InvItem))}
    hd_rows, dong_rows = [], []
    for inv in db.scalars(stmt):
        hd_rows.append([
            inv.so_hd, inv.ky_hieu, inv.ngay, inv.ten_ban, inv.mst_ban,
            inv.tong_truoc_thue, inv.tong_thue, inv.tong_tien,
            inv.source, inv.loai or "hang_hoa", _STATUS_VI.get(inv.status, inv.status),
        ])
        for ln in sorted(inv.lines, key=lambda x: (x.stt, x.id)):
            it = items.get(ln.item_id) if ln.item_id else None
            dong_rows.append([
                inv.so_hd, ln.ten_raw, ln.dvt, ln.so_luong, ln.don_gia, ln.thanh_tien,
                ln.thue_suat, it.ma_hang if it else "",
            ])
    sheets = [
        ("Hóa đơn", [
            "Số HĐ", "Ký hiệu", "Ngày", "Người bán", "MST", "Trước thuế", "Thuế",
            "Tổng", "Nguồn", "Loại", "Trạng thái",
        ], hd_rows),
        ("Dòng hàng", [
            "Số HĐ", "Tên trên HĐ", "ĐVT", "SL", "Đơn giá", "Thành tiền", "VAT %",
            "Mã hàng đã khớp",
        ], dong_rows),
    ]
    return inv_export.xlsx_response(sheets, "hoa-don-mua.xlsx")


@router.get("/purchase/{pid}", response_model=InvPurchaseOut)
def purchase_get(
    pid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    inv = db.get(InvPurchase, pid)
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hóa đơn")
    return _purchase_out(db, inv)


@router.get("/purchase/{pid}/file")
def purchase_file(
    pid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    inv = db.get(InvPurchase, pid)
    if not inv or not inv.doc_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Hóa đơn không có file gốc")
    if storage.exists(inv.doc_id, ".pdf"):
        data = storage.read_doc(inv.doc_id, suffix=".pdf")
        return Response(content=data, media_type="application/pdf")
    suffix = inv.doc_suffix or ".xml"
    data = storage.read_doc(inv.doc_id, suffix=suffix)
    media = "application/pdf" if suffix == ".pdf" else "application/xml"
    return Response(content=data, media_type=media)

@router.get("/purchase/{pid}/html")
def purchase_html(
    pid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    """Ban the hien HTML tu chua (tu cong thue) — xem/luu tru. File {doc_id}.html."""
    inv = db.get(InvPurchase, pid)
    if not inv or not inv.doc_id or not storage.exists(inv.doc_id, ".html"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chưa có bản thể hiện HTML")
    return Response(content=storage.read_doc(inv.doc_id, ".html"), media_type="text/html; charset=utf-8")


@router.get("/purchase/{pid}/pdf")
def purchase_pdf(
    pid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    """Convert PDF (de share): render tu HTML luu tru sang PDF theo yeu cau."""
    inv = db.get(InvPurchase, pid)
    if inv and inv.doc_id and storage.exists(inv.doc_id, ".pdf"):
        pdf = storage.read_doc(inv.doc_id, ".pdf")
    elif not inv or not inv.doc_id or not storage.exists(inv.doc_id, ".html"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chưa có bản thể hiện HTML để chuyển PDF")
    else:
        pdf = tax.html_to_pdf(storage.read_doc(inv.doc_id, ".html"))
        if not pdf:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Không chuyển được PDF")
        storage.path_for(inv.doc_id, ".pdf").write_bytes(pdf)
    name = inv_export.sanitize_arcname(f"HD_{inv.so_hd}_{inv.ten_ban[:30]}")
    return Response(
        content=pdf, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'},
    )


@router.post("/purchase/{pid}/attach-pdf")
async def purchase_attach_pdf(
    pid: int,
    file: UploadFile = File(...),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Bo sung ban PDF ma khong lam mat XML/HTML goc da dong bo tu cong thue."""
    inv = db.get(InvPurchase, pid)
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hóa đơn mua")
    content = await read_upload_limited(file, max_bytes=25 * 1024 * 1024)
    if not content.startswith(b"%PDF"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File bổ sung phải là PDF hợp lệ")
    if inv.doc_id:
        storage.path_for(inv.doc_id, ".pdf").write_bytes(content)
        inv.doc_suffix = ".pdf"
    else:
        inv.doc_id = storage.save_upload(content, suffix=".pdf")
        inv.doc_suffix = ".pdf"
    inv.nas_path = ""
    inv.nas_sha256 = ""
    inv.nas_synced_at = None
    db.commit()
    _audit(db, user, "inv_purchase_attach_pdf", f"HĐ mua #{pid}", file.filename or "")
    return {"ok": True, "state": "ready", "doc_url": f"/api/inv/purchase/{inv.id}/file"}


@router.patch("/purchase/{pid}", response_model=InvPurchaseOut)
def purchase_update(
    pid: int,
    body: InvPurchaseUpdate,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    inv = db.get(InvPurchase, pid)
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hóa đơn")
    if inv.status != "draft":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chỉ sửa được bản nháp (hủy ghi sổ trước)")
    for f in ("so_hd", "ky_hieu", "mst_ban", "ten_ban", "ngay"):
        v = getattr(body, f)
        if v is not None:
            setattr(inv, f, v.strip())
    if body.loai is not None:
        if body.loai not in ("hang_hoa", "dich_vu"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "loai phải là 'hang_hoa' hoặc 'dich_vu'")
        inv.loai = body.loai
    if body.lines is not None:
        for ln in list(inv.lines):
            db.delete(ln)
        for i, src in enumerate(body.lines, start=1):
            db.add(InvPurchaseLine(
                invoice=inv, stt=src.stt or i, ten_raw=src.ten_raw, dvt=src.dvt,
                so_luong=src.so_luong, don_gia=src.don_gia,
                thanh_tien=src.thanh_tien or round(src.so_luong * src.don_gia),
                thue_suat=src.thue_suat, item_id=src.item_id,
                warehouse_id=src.warehouse_id,
                match_kind=src.match_kind if src.item_id else "none",
            ))
    db.commit()
    db.refresh(inv)
    return _purchase_out(db, inv)


@router.post("/purchase/{pid}/recalc-totals")
def purchase_recalc_totals(
    pid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    """Tinh lai TONG hoa don tu cac dong (draft): truoc thue = Σ thanh_tien,
    thue = Σ(thanh_tien × suat), tong = cong — sua header bi parse sai."""
    inv = db.get(InvPurchase, pid)
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hóa đơn")
    if inv.status != "draft":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chỉ tính lại được bản nháp")
    tt = sum(ln.thanh_tien or 0 for ln in inv.lines)
    thue = sum(round((ln.thanh_tien or 0) * (ln.thue_suat or 0) / 100) for ln in inv.lines)
    inv.tong_truoc_thue = round(tt)
    inv.tong_thue = thue
    inv.tong_tien = round(tt + thue)
    db.commit()
    db.refresh(inv)
    _audit(db, user, "inv_purchase_update", f"HĐ mua #{pid}", "tính lại tổng từ dòng")
    return _purchase_out(db, inv)


@router.delete("/purchase/{pid}")
def purchase_delete(
    pid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    inv = db.get(InvPurchase, pid)
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hóa đơn")
    if inv.status == "posted":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Hóa đơn đã ghi sổ — hủy ghi sổ trước khi xóa")
    db.delete(inv)
    db.commit()
    _audit(db, user, "inv_purchase_delete", f"HĐ #{pid}")
    return {"ok": True}


@router.post("/purchase/{pid}/post", response_model=InvPurchaseOut)
def purchase_post(
    pid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    inv = db.get(InvPurchase, pid)
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hóa đơn")
    try:
        inventory.post_purchase(db, inv)
    except PostConflictError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    except PostError as e:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except NegativeStockError as e:
        db.rollback()
        raise _neg(e)
    _audit(db, user, "inv_purchase_post", f"HĐ #{pid}", f"{inv.ten_ban[:60]} · {inv.ngay}")
    return _purchase_out(db, inv)


@router.post("/purchase/{pid}/void", response_model=InvPurchaseOut)
def purchase_void(
    pid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    inv = db.get(InvPurchase, pid)
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hóa đơn")
    try:
        inventory.unpost_purchase(db, inv)
    except PostConflictError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    except PostError as e:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except NegativeStockError as e:
        db.rollback()
        raise _neg(e)
    _audit(db, user, "inv_purchase_void", f"HĐ #{pid}")
    return _purchase_out(db, inv)


@router.post("/purchase/bulk-delete")
def purchase_bulk_delete(
    body: BulkIds, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    """Xoa hang loat hoa don NHAP (bo qua cai da ghi so)."""
    deleted = skipped = 0
    for pid in body.ids:
        inv = db.get(InvPurchase, pid)
        if not inv:
            continue
        if inv.status == "posted":
            skipped += 1
            continue
        db.delete(inv)
        deleted += 1
    db.commit()
    _audit(db, user, "inv_purchase_delete", f"{deleted} HĐ (hàng loạt)")
    return {"deleted": deleted, "skipped": skipped}


@router.post("/purchase/bulk-post")
def purchase_bulk_post(
    body: BulkIds, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    """Ghi so hang loat. Tung cai duyet rieng; loi cai nao bao cai do."""
    results = []
    for pid in body.ids:
        inv = db.get(InvPurchase, pid)
        if not inv:
            continue
        if inv.status != "draft":
            results.append({"id": pid, "ok": False, "error": "không phải bản nháp"})
            continue
        ten = f"#{pid} {inv.ten_ban[:30]}"
        try:
            inventory.post_purchase(db, inv)
            results.append({"id": pid, "ok": True, "ten": ten})
        except PostError as e:
            db.rollback()
            results.append({"id": pid, "ok": False, "ten": ten, "error": str(e)})
        except NegativeStockError as e:
            db.rollback()
            results.append({"id": pid, "ok": False, "ten": ten, "error": e.detail()["message"]})
    ok = sum(1 for r in results if r["ok"])
    _audit(db, user, "inv_purchase_post", f"{ok}/{len(results)} HĐ (hàng loạt)")
    return {"results": results, "ok": ok, "total": len(results)}


# ---------------------------------------------------------------------------
# Hoa don BAN RA (iNut ban) — GD1: import + doi chieu ton, KHONG tru kho
# ---------------------------------------------------------------------------
def _fmt(x: float) -> str:
    return f"{round(x, 4):g}"


def _sale_line_lech(so_luong: float, don_gia_ban: float, thanh_tien: float, is_dieu_chinh: bool) -> bool:
    """SL x don_gia_ban lech thanh_tien (loi parse PDF/XML) — cung nguong voi Nhap hang."""
    if is_dieu_chinh or not thanh_tien or not so_luong:
        return False
    return abs(so_luong * don_gia_ban - thanh_tien) > max(1.0, thanh_tien * 0.01)


def _sale_fulfil_batch(
    db: Session, sales: list[InvSale]
) -> dict[int, tuple[str, list[str], dict | None]]:
    """Tinh trang thai XUAT KHO + LOI NHUAN cho danh sach HD ban — batch 1 lan.

    Tra ve {sale_id: (fulfil_status, [ghi chu], profit|None)}. profit:
    {ln_truoc_nc, nhan_cong, ln_sau_nc, uoc} — doanh thu truoc thue tru gia von
    cac phieu xuat lien ket; nhan cong 300k/SP CHI tinh dong xuat tu kho TP
    (thanh pham SX — hang thuong mai khong co nhan cong). uoc=True khi con
    phieu nhap/chua xuat het (gia von uoc tinh theo BQ hien tai).
    """
    ids = [s.id for s in sales]
    if not ids:
        return {}

    issues = list(db.scalars(select(InvIssue).where(InvIssue.sale_id.in_(ids))))
    issue_ids = [i.id for i in issues]
    issue_lines = (
        list(db.scalars(select(InvIssueLine).where(InvIssueLine.issue_id.in_(issue_ids))))
        if issue_ids else []
    )
    lines_by_issue: dict[int, list[InvIssueLine]] = {}
    for il in issue_lines:
        lines_by_issue.setdefault(il.issue_id, []).append(il)
    issues_by_sale: dict[int, list[InvIssue]] = {}
    for iss in issues:
        issues_by_sale.setdefault(iss.sale_id, []).append(iss)

    # Cho tinh loi nhuan: kho TP (nhan cong) + gia BQ hien tai cho phieu nhap
    wh_code = {w.id: w.code for w in db.scalars(select(InvWarehouse))}
    snap_pair: dict[tuple[int, int], list[float]] = {}
    if any(i.status == "draft" for i in issues):
        for r in inventory.stock_snapshot(db):
            b = snap_pair.setdefault((r.item_id, r.warehouse_id), [0.0, 0.0])
            b[0] += r.ton
            b[1] += r.gia_tri

    prods = list(db.scalars(select(InvProduction).where(InvProduction.sale_id.in_(ids))))
    prods_by_sale: dict[int, list[InvProduction]] = {}
    for p in prods:
        prods_by_sale.setdefault(p.sale_id, []).append(p)

    out: dict[int, tuple[str, list[str], dict | None]] = {}
    for s in sales:
        # Loi nhuan tu cac phieu xuat lien ket (posted: gia von dong bang;
        # draft: uoc theo BQ hien tai). Nhan cong chi cho dong kho TP.
        profit: dict | None = None
        s_iss = issues_by_sale.get(s.id, [])
        if s_iss:
            cost = 0.0
            nc_qty = 0.0
            uoc = False
            for iss in s_iss:
                for il in lines_by_issue.get(iss.id, []):
                    if iss.status == "posted":
                        cost += il.gia_von or 0.0
                    else:
                        uoc = True
                        b = snap_pair.get((il.item_id, il.warehouse_id), [0.0, 0.0])
                        bq = (b[1] / b[0]) if b[0] > inventory.EPS else 0.0
                        cost += il.so_luong * bq
                    if wh_code.get(il.warehouse_id) == "TP":
                        nc_qty += il.so_luong
            doanh_thu = s.tong_truoc_thue or 0.0
            nhan_cong = inventory.NHAN_CONG_PER_SP * nc_qty
            profit = {
                "ln_truoc_nc": round(doanh_thu - cost),
                "nhan_cong": round(nhan_cong),
                "ln_sau_nc": round(doanh_thu - cost - nhan_cong),
                "uoc": uoc,
            }
        need_lines = [
            ln for ln in s.lines
            if ln.item_id and ln.so_luong > 0 and ln.fulfil_kind != "doanh_thu"
        ]
        # Dong CHUA khop ma nhung van la hang phai giao (khong phai doanh thu/PM)
        # -> tinh la CHUA XUAT DUOC, chan trang thai "du" (bug: truoc day chi note).
        unmatched = [
            ln for ln in s.lines
            if not ln.item_id and ln.so_luong > 0
            and ln.fulfil_kind != "doanh_thu" and ln.line_class != "phan_mem"
        ]
        if not need_lines and not unmatched:
            out[s.id] = ("na", [], profit)
            continue

        s_issues = issues_by_sale.get(s.id, [])
        notes: list[str] = []
        any_posted = False
        all_du = True
        for ln in need_lines:
            posted = draft = 0.0
            for iss in s_issues:
                for il in lines_by_issue.get(iss.id, []):
                    if il.item_id != ln.item_id:
                        continue
                    if iss.status == "posted":
                        posted += il.so_luong
                    elif iss.status == "draft":
                        draft += il.so_luong
            if posted >= ln.so_luong - inventory.EPS:
                any_posted = True
                continue
            all_du = False
            if posted > inventory.EPS:
                any_posted = True
            if draft <= inventory.EPS and posted <= inventory.EPS:
                notes.append(
                    f"Dòng '{ln.ten_raw[:30]}' thiếu {_fmt(ln.so_luong - posted)} sp chưa có phiếu xuất"
                )

        # dong chua khop ma kho -> chua the xuat -> khong duoc tinh "du"
        for ln in unmatched:
            all_du = False
            notes.append(f"Dòng '{ln.ten_raw[:30]}' chưa khớp mã kho")

        for iss in s_issues:
            if iss.status == "draft":
                giu = sum(il.so_luong for il in lines_by_issue.get(iss.id, []))
                notes.append(f"PX#{iss.id} còn NHÁP (giữ {_fmt(giu)} sp) — vào Xuất kho ghi sổ")

        for p in prods_by_sale.get(s.id, []):
            if p.status == "draft":
                nhan = p.so_ct or f"#{p.id}"
                notes.append(f"LSX {nhan} còn NHÁP — vào Sản xuất ghi sổ")

        if all_du:
            status_out = "du"
        elif any_posted:
            status_out = "mot_phan"
        else:
            status_out = "chua"
        # Chua xuat het -> gia von con thieu -> loi nhuan chi la tam tinh
        if profit is not None and status_out != "du":
            profit["uoc"] = True
        out[s.id] = (status_out, [] if status_out == "du" else notes, profit)

    return out


def _sale_out(
    db: Session, inv: InvSale, with_lines: bool = True,
    fulfil_pre: tuple[str, list[str], dict | None] | None = None,
) -> InvSaleOut:
    lines_out: list[InvSaleLineOut] = []
    if with_lines:
        items = {i.id: i for i in db.scalars(select(InvItem))}
        all_items = [i for i in items.values() if i.active]
        aliases = inv_import.load_purchase_aliases(db)
        avail: dict[tuple[int, int], float] = {}
        snap: dict[tuple[int, int], float] = {}
        if inv.ngay and not inv.is_dieu_chinh:
            for r in inventory.availability(db, inv.ngay):
                avail[(r.item_id, r.warehouse_id)] = r.kha_dung or 0.0
            for r in inventory.stock_snapshot(db, as_of=inv.ngay):
                snap[(r.item_id, r.warehouse_id)] = r.ton
        # SL da co trong phieu xuat lien ket (draft hoac posted) cua CHINH HD nay —
        # tru bot khoi nhu cau moi dong de khong bao "chua co ton" nham khi thuc ra
        # da xuat roi (kho bi tru dung boi phieu xuat cua chinh minh).
        already_pool: dict[tuple[int, int], float] = {}
        for iss in db.scalars(select(InvIssue).where(InvIssue.sale_id == inv.id)):
            for il in iss.lines:
                k = (il.item_id, il.warehouse_id)
                already_pool[k] = already_pool.get(k, 0.0) + il.so_luong

        for ln in sorted(inv.lines, key=lambda x: (x.stt, x.id)):
            it = items.get(ln.item_id) if ln.item_id else None
            sugg = []
            if not inv.is_dieu_chinh and ln.fulfil_kind != "doanh_thu":
                _m, _k, cands = inv_import.match_suggestions(all_items, ln.ten_raw, aliases=aliases)
                sugg = [
                    {
                        "item_id": c.id, "ma_hang": c.ma_hang, "ten": c.ten, "dvt": c.dvt,
                        "score": round(r, 2),
                        "reason": ("Trùng 100%" if r >= 0.99 else f"Giống {round(r * 100)}%"),
                    }
                    for c, r in cands
                ]
            key = (ln.item_id, ln.warehouse_id)
            kd = avail.get(key, 0.0) if ln.item_id else 0.0
            ton = snap.get(key, 0.0) if ln.item_id else 0.0
            already = 0.0
            if ln.item_id and key in already_pool:
                already = min(already_pool[key], ln.so_luong)
                already_pool[key] -= already
            need = max(0.0, round(ln.so_luong - already, 6))
            # LSX rieng cho dong nay con NHAP (vd Ghep bo thu cong, chua ghi so nen
            # chua vao avail) -> cong vao kd de khong bao nham "thieu kho"/"chua co ton".
            if ln.item_id and need > inventory.EPS:
                prior_draft_prod = sum(
                    pl.so_luong for pl in db.scalars(
                        select(InvProductionLine)
                        .join(InvProduction, InvProductionLine.production_id == InvProduction.id)
                        .where(
                            InvProduction.sale_line_id == ln.id, InvProduction.status == "draft",
                            InvProductionLine.chieu == "ra", InvProductionLine.item_id == ln.item_id,
                            InvProductionLine.warehouse_id == ln.warehouse_id,
                        )
                    )
                )
                kd += prior_draft_prod
            fulfil = ln.fulfil_kind
            de_xuat, warn = "", False
            if inv.is_dieu_chinh:
                de_xuat = "↩︎ HĐ điều chỉnh — bỏ qua đối chiếu kho"
            elif ln.fulfil_kind == "doanh_thu":
                de_xuat = "Phần mềm — ghi doanh thu, không trừ kho" + (" (KCT)" if ln.thue_kct else "")
            elif ln.item_id and need <= inventory.EPS and already > inventory.EPS:
                fulfil = "ton"
                de_xuat = f"✅ Đã xuất đủ theo phiếu xuất kho (SL {_fmt(already)})"
            elif ln.item_id and kd >= need - inventory.EPS:
                fulfil = "ton"
                de_xuat = (
                    f"✅ Xuất từ kho (khả dụng {_fmt(kd)})"
                    if already <= inventory.EPS
                    else f"✅ Đã xuất {_fmt(already)} theo phiếu trước, còn lại xuất từ kho (khả dụng {_fmt(kd)})"
                )
            elif ln.item_id and ton > inventory.EPS:
                fulfil, warn = "ton", True
                da_xuat = f", đã xuất {_fmt(already)}" if already > inventory.EPS else ""
                de_xuat = f"⚠️ Thiếu kho tại ngày HĐ (khả dụng {_fmt(kd)} < {_fmt(need)}{da_xuat}) — cần SX/nhập trước"
            elif ln.line_class == "bo":
                fulfil = "sx"
                de_xuat = "🧩 Cần ghép bộ — khai báo linh kiện (bấm Ghép bộ, AI gợi ý)"
            elif ln.line_class == "inut":
                fulfil = "sx"
                de_xuat = "🏭 Cần sản xuất (chưa có thành phẩm tồn)"
            elif ln.item_id and already > inventory.EPS:
                fulfil, warn = "ton", True
                de_xuat = f"⚠️ Đã xuất {_fmt(already)}/{_fmt(ln.so_luong)}, còn thiếu {_fmt(need)} — cần nhập/mua thêm trước"
            elif ln.item_id:
                fulfil, warn = "ton", True
                de_xuat = "⚠️ Chưa có tồn tại ngày HĐ — cần nhập/mua trước"
            else:
                de_xuat = "❓ Chưa khớp mặt hàng — gán tay"
            lines_out.append(InvSaleLineOut(
                id=ln.id, stt=ln.stt, ten_raw=ln.ten_raw, dvt=ln.dvt,
                so_luong=ln.so_luong, don_gia_ban=ln.don_gia_ban, thanh_tien=ln.thanh_tien,
                thue_suat=ln.thue_suat, thue_kct=ln.thue_kct,
                item_id=ln.item_id, item_ma_hang=it.ma_hang if it else "",
                item_ten=it.ten if it else "", warehouse_id=ln.warehouse_id,
                match_kind=ln.match_kind, line_class=ln.line_class, fulfil_kind=fulfil,
                confidence=ln.confidence, warnings=_jload(ln.warnings), suggestions=sugg,
                ton_hien_co=round(ton, 4), kha_dung_tai_ngay=round(kd, 4),
                de_xuat=de_xuat, warn_am_kho=warn,
                lech_dong=_sale_line_lech(ln.so_luong, ln.don_gia_ban, ln.thanh_tien, inv.is_dieu_chinh),
            ))
    cust = db.get(Customer, inv.customer_id) if inv.customer_id else None
    if fulfil_pre is None:
        fulfil_pre = _sale_fulfil_batch(db, [inv]).get(inv.id, ("na", [], None))
    fulfil_status, fulfil_note, profit = fulfil_pre
    return InvSaleOut(
        id=inv.id, so_hd=inv.so_hd, ky_hieu=inv.ky_hieu, mst_mua=inv.mst_mua,
        ten_mua=inv.ten_mua, customer_id=inv.customer_id or (cust.id if cust else None),
        ngay=inv.ngay, tong_truoc_thue=inv.tong_truoc_thue, tong_thue=inv.tong_thue,
        tong_tien=inv.tong_tien, source=inv.source, status=inv.status,
        is_dieu_chinh=inv.is_dieu_chinh, dc_ref=inv.dc_ref,
        confidence=inv.confidence, warnings=_jload(inv.warnings), dup_of=inv.dup_of,
        created_at=inv.created_at.isoformat() if inv.created_at else "",
        doc_url=f"/api/inv/sale/{inv.id}/file" if inv.doc_id else "",
        lines=lines_out,
        fulfil_status=fulfil_status, fulfil_note=fulfil_note,
        ln_truoc_nc=(profit or {}).get("ln_truoc_nc"),
        nhan_cong_uoc=(profit or {}).get("nhan_cong") or 0,
        ln_sau_nc=(profit or {}).get("ln_sau_nc"),
        ln_uoc=bool((profit or {}).get("uoc")),
    )


def _import_one_sale(db: Session, user: CurrentUser, name: str, content: bytes) -> dict:
    try:
        if name.lower().endswith(".xml") or content.lstrip()[:5] == b"<?xml":
            data = inv_import.parse_sale_xml(content)
            doc_id = storage.save_upload(content, suffix=".xml")
            suffix = ".xml"
        elif content.startswith(b"%PDF"):
            data = inv_import.parse_sale_pdf(content, filename=name)
            doc_id = storage.save_upload(content, suffix=".pdf")
            suffix = ".pdf"
        elif name.lower().endswith(".xlsx") or content[:4] == b"PK\x03\x04":
            # Excel bang ke iHoadon da dien -> tao draft (so HD/ky hieu de trong)
            data = inv_import.parse_sale_bang_ke_xlsx(content)
            doc_id = storage.save_upload(content, suffix=".xlsx")
            suffix = ".xlsx"
        else:
            raise ValueError("Chỉ nhận file PDF, XML, hoặc Excel bảng kê hóa đơn")
        inv = inv_import.create_sale_draft(db, data, doc_id=doc_id, doc_suffix=suffix)
        _audit(db, user, "inv_sale_upload", name, f"HĐ bán #{inv.id} · {inv.ten_mua[:80]}")
        return {"filename": name, "ok": True, "sale_id": inv.id,
                "confidence": inv.confidence, "dup_of": inv.dup_of,
                "is_dieu_chinh": inv.is_dieu_chinh}
    except Exception as e:  # noqa: BLE001
        return {"filename": name, "ok": False, "error": str(e)}


@router.post("/sale/upload")
async def sale_upload(
    files: list[UploadFile] = File(...),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    results = []
    for f in files:
        name = f.filename or "file"
        content = await read_upload_limited(f, max_bytes=50 * 1024 * 1024)
        try:
            expanded = inv_import.expand_zip(name, content)
        except inv_import.ZipLimitError as e:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, str(e)) from e
        except Exception as e:  # noqa: BLE001
            results.append({"filename": name, "ok": False, "error": str(e)})
            continue
        for sub_name, sub_content in expanded:
            results.append(_import_one_sale(db, user, sub_name, sub_content))
    return {"results": results}


@router.post("/sale/import-url")
async def sale_import_url(
    body: InvImportUrlIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    try:
        files = inv_import.fetch_from_url(body.url)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    results = []
    for name, content in files:
        try:
            expanded = inv_import.expand_zip(name, content)
        except inv_import.ZipLimitError as e:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, str(e)) from e
        except Exception as e:  # noqa: BLE001
            results.append({"filename": name, "ok": False, "error": str(e)})
            continue
        for sub_name, sub_content in expanded:
            results.append(_import_one_sale(db, user, sub_name, sub_content))
    _audit(db, user, "inv_sale_import_url", body.url[:255], f"{len(results)} file")
    return {"results": results}


@router.post("/sale/sync-ihoadon")
def sale_sync_ihoadon(
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Dong bo hoa don da xuat va nap cac XML chua co vao so ban ra."""
    from_date = "2026-01-01"
    job = ihoadon_sync.run_sync(db, settings, from_date=from_date)
    if job.status == "failed":
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, job.error or "Đồng bộ iHOADON thất bại")

    existing = {
        (inv.ky_hieu.strip(), inventory.normalize_so_hd(inv.so_hd))
        for inv in db.scalars(select(InvSale))
        if inv.ky_hieu.strip() and inventory.normalize_so_hd(inv.so_hd)
    }
    imported = skipped = errors = 0
    details = []
    rows = db.scalars(
        select(IhoadonInvoice)
        .where(IhoadonInvoice.invoice_date >= from_date)
        .order_by(IhoadonInvoice.invoice_date, IhoadonInvoice.id)
    )
    for source in rows:
        key = (source.invoice_series.strip(), inventory.normalize_so_hd(source.invoice_number))
        if key[0] and key[1] and key in existing:
            skipped += 1
            continue
        if not source.xml_doc_id:
            errors += 1
            details.append(f"HĐ {source.invoice_number or source.external_id}: chưa có XML")
            continue
        try:
            content = storage.read_doc(source.xml_doc_id, ".xml")
            result = _import_one_sale(db, user, source.xml_filename or "ihoadon.xml", content)
            if result.get("ok"):
                imported += 1
                existing.add(key)
            else:
                errors += 1
                details.append(f"HĐ {source.invoice_number}: {result.get('error', 'không nạp được')}")
        except Exception as exc:  # noqa: BLE001
            errors += 1
            details.append(f"HĐ {source.invoice_number}: {exc}")
    _audit(db, user, "inv_sale_sync_ihoadon", "Bán ra", f"{imported} mới, {skipped} đã có, {errors} lỗi")
    return {
        "imported": imported, "skipped": skipped, "errors": errors,
        "details": details[:20], "sync_status": job.status, "from_date": from_date,
    }


@router.get("/sale", response_model=list[InvSaleOut])
def sale_list(
    status_f: str = "",
    q: str = "",
    tu: str = "",
    den: str = "",
    limit: int = 100,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    stmt = select(InvSale)
    if status_f:
        stmt = stmt.where(InvSale.status == status_f)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            InvSale.ten_mua.ilike(like) | InvSale.so_hd.ilike(like) | InvSale.mst_mua.ilike(like)
        )
    if tu:
        stmt = stmt.where(InvSale.ngay >= tu)
    if den:
        stmt = stmt.where(InvSale.ngay <= den)
    stmt = stmt.order_by(InvSale.id.desc()).limit(min(limit, 500))
    sales = list(db.scalars(stmt))
    fulfil_map = _sale_fulfil_batch(db, sales)
    return [
        _sale_out(db, s, with_lines=False, fulfil_pre=fulfil_map.get(s.id, ("na", [], None)))
        for s in sales
    ]


@router.get("/sale/summary", response_model=InvSaleSummaryOut)
def sale_summary(
    status_f: str = "",
    tu: str = "",
    den: str = "",
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Thong ke ban ra trong khoang loc: doanh thu phan mem vs hang hoa + ti suat LN.

    Bo qua HD huy (void) va HD dieu chinh (khong tinh doanh thu moi). Doanh thu chia
    theo dong: line_class=='phan_mem' -> PM (doanh thu, KCT), con lai -> hang hoa.
    Loi nhuan lay tu _sale_fulfil_batch (gia von phieu xuat lien ket).
    """
    stmt = select(InvSale).where(InvSale.status != "void", InvSale.is_dieu_chinh.is_(False))
    if status_f:
        stmt = stmt.where(InvSale.status == status_f)
    if tu:
        stmt = stmt.where(InvSale.ngay >= tu)
    if den:
        stmt = stmt.where(InvSale.ngay <= den)
    sales = list(db.scalars(stmt))
    dt_pm = dt_hh = 0.0
    for s in sales:
        for ln in s.lines:
            if ln.line_class == "phan_mem":
                dt_pm += ln.thanh_tien or 0.0
            else:
                dt_hh += ln.thanh_tien or 0.0
    fulfil_map = _sale_fulfil_batch(db, sales)
    ln_truoc = ln_sau = 0.0
    co_uoc = False
    for s in sales:
        _st, _notes, profit = fulfil_map.get(s.id, ("na", [], None))
        if profit:
            ln_truoc += profit.get("ln_truoc_nc") or 0.0
            ln_sau += profit.get("ln_sau_nc") or 0.0
            if profit.get("uoc"):
                co_uoc = True
    doanh_thu = dt_pm + dt_hh
    return InvSaleSummaryOut(
        so_hd_count=len(sales),
        dt_phan_mem=round(dt_pm), dt_hang_hoa=round(dt_hh),
        doanh_thu_truoc_thue=round(doanh_thu),
        ln_truoc_nc=round(ln_truoc), ln_sau_nc=round(ln_sau),
        ti_suat_ln=round(ln_sau / doanh_thu * 100, 1) if doanh_thu else 0.0,
        co_uoc_tinh=co_uoc,
    )


@router.get("/sale/export-zip")
def sale_export_zip(
    tu: str = "",
    den: str = "",
    status_f: str = "",
    ids: str = "",
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Zip cac file goc (PDF/XML) cua cac HD ban khop pham vi loc."""
    stmt = _export_scope(select(InvSale), InvSale, ids, tu, den, status_f)
    stmt = stmt.order_by(InvSale.ngay, InvSale.id)
    files: list[tuple[str, bytes]] = []
    for inv in db.scalars(stmt):
        suffix = inv.doc_suffix or ".pdf"
        if not inv.doc_id or not storage.exists(inv.doc_id, suffix):
            continue
        data = storage.read_doc(inv.doc_id, suffix)
        stem = inv_export.sanitize_arcname(f"{inv.ngay}_{inv.so_hd}_{inv.ten_mua[:40]}")
        files.append((f"{stem}{suffix}", data))
    if not files:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có file gốc nào trong phạm vi lọc")
    return inv_export.zip_response(files, "hoa-don-ban.zip")


@router.get("/sale/export-xlsx")
def sale_export_xlsx(
    tu: str = "",
    den: str = "",
    status_f: str = "",
    ids: str = "",
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    stmt = _export_scope(select(InvSale), InvSale, ids, tu, den, status_f)
    stmt = stmt.order_by(InvSale.ngay, InvSale.id)
    items = {i.id: i for i in db.scalars(select(InvItem))}
    hd_rows, dong_rows = [], []
    for inv in db.scalars(stmt):
        hd_rows.append([
            inv.so_hd, inv.ky_hieu, inv.ngay, inv.ten_mua, inv.mst_mua,
            inv.tong_truoc_thue, inv.tong_thue, inv.tong_tien,
            _STATUS_VI.get(inv.status, inv.status),
        ])
        for ln in sorted(inv.lines, key=lambda x: (x.stt, x.id)):
            it = items.get(ln.item_id) if ln.item_id else None
            dong_rows.append([
                inv.so_hd, ln.ten_raw, ln.dvt, ln.so_luong, ln.don_gia_ban, ln.thanh_tien,
                ln.thue_suat, it.ma_hang if it else "",
            ])
    sheets = [
        ("Hóa đơn", [
            "Số HĐ", "Ký hiệu", "Ngày", "Người mua", "MST mua", "Trước thuế", "Thuế",
            "Tổng", "Trạng thái",
        ], hd_rows),
        ("Dòng hàng", [
            "Số HĐ", "Tên trên HĐ", "ĐVT", "SL", "Đơn giá", "Thành tiền", "VAT %",
            "Mã hàng đã khớp",
        ], dong_rows),
    ]
    return inv_export.xlsx_response(sheets, "hoa-don-ban.xlsx")


@router.get("/sale/{sid}", response_model=InvSaleOut)
def sale_get(
    sid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    inv = db.get(InvSale, sid)
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hóa đơn bán")
    return _sale_out(db, inv)


@router.get("/sale/{sid}/file")
def sale_file(
    sid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    inv = db.get(InvSale, sid)
    if not inv or not inv.doc_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Hóa đơn không có file gốc")
    data = storage.read_doc(inv.doc_id, suffix=inv.doc_suffix or ".pdf")
    media = "application/pdf" if (inv.doc_suffix or ".pdf") == ".pdf" else "application/xml"
    return Response(content=data, media_type=media)


@router.patch("/sale/{sid}", response_model=InvSaleOut)
def sale_update(
    sid: int,
    body: InvSaleUpdate,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    inv = db.get(InvSale, sid)
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hóa đơn bán")
    if inv.status == "void":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Hóa đơn đã hủy")
    for f in ("so_hd", "ky_hieu", "mst_mua", "ten_mua", "ngay"):
        v = getattr(body, f)
        if v is not None:
            setattr(inv, f, v.strip())
    if body.customer_id is not None:
        inv.customer_id = body.customer_id or None
    if body.status is not None:
        if body.status not in ("draft", "reviewed"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "status phải là 'draft' hoặc 'reviewed'")
        if body.status == "reviewed":
            # Chan cung: khong cho duyet khi con dong SL x don gia lech thanh tien
            # (loi parse PDF/XML — vd nhet don gia vao o thanh tien). Xet tren du lieu
            # SE luu (body.lines neu co gui kem, khong thi lay dong hien co).
            check_lines = (
                [(src.so_luong, src.don_gia_ban, src.thanh_tien) for src in body.lines]
                if body.lines is not None
                else [(ln.so_luong, ln.don_gia_ban, ln.thanh_tien) for ln in inv.lines]
            )
            bad = [
                i + 1 for i, (sl, dg, tt) in enumerate(check_lines)
                if _sale_line_lech(sl, dg, tt, inv.is_dieu_chinh)
            ]
            if bad:
                db.rollback()
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    f"Còn {len(bad)} dòng SL×đơn giá lệch thành tiền trên hóa đơn (dòng số "
                    f"{', '.join(map(str, bad))}) — sửa lại số lượng/đơn giá trước khi duyệt "
                    "(nghi ngờ lỗi parse PDF/XML)",
                )
        inv.status = body.status
    if body.lines is not None:
        existing_lines = sorted(inv.lines, key=lambda x: (x.stt, x.id))
        replaced_old_items: set[int] = set()
        kept_line_ids: set[int] = set()
        for i, src in enumerate(body.lines, start=1):
            target_ln = existing_lines[i - 1] if i - 1 < len(existing_lines) else None
            if target_ln is not None:
                if target_ln.item_id and target_ln.item_id != src.item_id:
                    replaced_old_items.add(target_ln.item_id)
                    # Xoa LSX nhap cu gan voi dong nay khi user doi mat hang kho
                    for d_prod in list(db.scalars(
                        select(InvProduction).where(
                            InvProduction.sale_line_id == target_ln.id,
                            InvProduction.status == "draft",
                        )
                    )):
                        db.delete(d_prod)
                target_ln.stt = src.stt or i
                target_ln.ten_raw = src.ten_raw
                target_ln.dvt = src.dvt
                target_ln.so_luong = src.so_luong
                target_ln.don_gia_ban = src.don_gia_ban
                target_ln.thanh_tien = src.thanh_tien or round(src.so_luong * src.don_gia_ban)
                target_ln.thue_suat = src.thue_suat
                target_ln.thue_kct = src.thue_kct
                target_ln.item_id = src.item_id
                target_ln.warehouse_id = src.warehouse_id
                target_ln.match_kind = src.match_kind if src.item_id else "none"
                target_ln.line_class = src.line_class
                target_ln.fulfil_kind = src.fulfil_kind
                kept_line_ids.add(target_ln.id)
                ln_obj = target_ln
            else:
                ln_obj = InvSaleLine(
                    invoice=inv, stt=src.stt or i, ten_raw=src.ten_raw, dvt=src.dvt,
                    so_luong=src.so_luong, don_gia_ban=src.don_gia_ban,
                    thanh_tien=src.thanh_tien or round(src.so_luong * src.don_gia_ban),
                    thue_suat=src.thue_suat, thue_kct=src.thue_kct,
                    item_id=src.item_id, warehouse_id=src.warehouse_id,
                    match_kind=src.match_kind if src.item_id else "none",
                    line_class=src.line_class, fulfil_kind=src.fulfil_kind,
                )
                db.add(ln_obj)
            # Ghi nho alias khi nguoi dung chon tay mat hang kho tren HD ban
            if ln_obj.item_id and ln_obj.match_kind in ("manual", "learned"):
                ten_norm = normalize_name(ln_obj.ten_raw)
                if ten_norm:
                    ex_al = db.scalars(
                        select(InvItemAlias).where(
                            InvItemAlias.ten_norm == ten_norm, InvItemAlias.mst_ban == ""
                        )
                    ).first()
                    if ex_al is None:
                        db.add(InvItemAlias(
                            ten_norm=ten_norm, mst_ban="",
                            item_id=ln_obj.item_id, warehouse_id=ln_obj.warehouse_id,
                        ))
                    else:
                        ex_al.item_id = ln_obj.item_id
                        ex_al.warehouse_id = ln_obj.warehouse_id
        for extra_ln in existing_lines[len(body.lines):]:
            if extra_ln.item_id:
                replaced_old_items.add(extra_ln.item_id)
            db.delete(extra_ln)
        new_item_ids = {src.item_id for src in body.lines if src.item_id}
        stale_items = replaced_old_items - new_item_ids
        if stale_items:
            for d_prod in list(db.scalars(
                select(InvProduction).where(
                    InvProduction.sale_id == inv.id, InvProduction.status == "draft"
                )
            )):
                if any(pl.chieu == "ra" and pl.item_id in stale_items for pl in d_prod.lines):
                    db.delete(d_prod)
            for d_iss in list(db.scalars(
                select(InvIssue).where(
                    InvIssue.sale_id == inv.id, InvIssue.status == "draft"
                )
            )):
                for il in list(d_iss.lines):
                    if il.item_id in stale_items:
                        db.delete(il)
                db.flush()
                if not d_iss.lines:
                    db.delete(d_iss)
    db.commit()
    db.refresh(inv)
    return _sale_out(db, inv)


@router.delete("/sale/{sid}")
def sale_delete(
    sid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    inv = db.get(InvSale, sid)
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hóa đơn bán")
    db.delete(inv)
    db.commit()
    _audit(db, user, "inv_sale_delete", f"HĐ bán #{sid}")
    return {"ok": True}


@router.post("/sale/bulk-delete")
def sale_bulk_delete(
    body: BulkIds, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    deleted = 0
    for sid in body.ids:
        inv = db.get(InvSale, sid)
        if not inv:
            continue
        db.delete(inv)
        deleted += 1
    db.commit()
    _audit(db, user, "inv_sale_delete", f"{deleted} HĐ bán (hàng loạt)")
    return {"deleted": deleted, "skipped": 0}


@router.post("/sale/{sid}/generate")
def sale_generate(
    sid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    """GD2: sinh phieu xuat + lenh san xuat NHAP (draft) tu HD ban. KHONG post."""
    inv = db.get(InvSale, sid)
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hóa đơn bán")
    if inv.status != "reviewed":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Chỉ sinh chứng từ từ hóa đơn ĐÃ DUYỆT (bấm 'Lưu & Đánh dấu đã duyệt' trước)",
        )
    try:
        result = inventory.generate_from_sale(db, inv)
    except PostError as e:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    _audit(
        db, user, "inv_sale_generate", f"HĐ bán #{sid}",
        f"{len(result['issues'])} phiếu xuất · {len(result['productions'])} lệnh SX (nháp)",
    )
    return result


def _sale_line(db: Session, sid: int, line_id: int):
    inv = db.get(InvSale, sid)
    if not inv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy hóa đơn bán")
    ln = next((l for l in inv.lines if l.id == line_id), None)
    if not ln:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy dòng hàng")
    return inv, ln


@router.post("/sale/{sid}/rematch/{line_id}")
def sale_line_rematch(
    sid: int, line_id: int,
    user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session),
):
    """Khop lai ma hang cho 1 dong HD ban con draft, dung danh muc MOI NHAT.

    Sua truong hop dong duoc khop LUC TAO DRAFT nhung ma hang dich chua kip
    tao/ghi so (phieu mua duyet sau) -> luc do roi xuong fuzzy chon nham ma
    gan giong nhung thieu tu phan biet. Bam lai sau khi ma dung da co trong
    danh muc se tim thay exact match dung.
    """
    inv, ln = _sale_line(db, sid, line_id)
    if inv.status == "void":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Hóa đơn đã hủy")
    all_items = list(db.scalars(select(InvItem).where(InvItem.active.is_(True))))
    aliases = inv_import.load_purchase_aliases(db)
    matched, kind, sugg = inv_import.match_suggestions(all_items, ln.ten_raw, aliases=aliases)
    if not matched:
        return {
            "changed": False, "item_id": None, "match_kind": "none",
            "suggestions": [
                {"item_id": it.id, "ma_hang": it.ma_hang, "ten": it.ten, "score": round(sc, 3)}
                for it, sc in sugg
            ],
        }
    old_item_id = ln.item_id
    best_wh, best_ton = None, 0.0
    for r in inventory.stock_snapshot(db):
        if r.item_id == matched.id and r.ton > inventory.EPS and r.ton > best_ton:
            best_ton = r.ton
            best_wh = r.warehouse_id
    ln.item_id = matched.id
    ln.match_kind = kind
    if best_wh:
        ln.warehouse_id = best_wh
    db.commit()
    _audit(
        db, user, "inv_sale_rematch", f"HĐ bán #{sid}",
        f"Dòng #{line_id}: item {old_item_id}→{matched.id} ({kind})",
    )
    return {
        "changed": old_item_id != matched.id, "item_id": matched.id,
        "ma_hang": matched.ma_hang, "ten": matched.ten,
        "match_kind": kind, "warehouse_id": ln.warehouse_id,
    }


def _suggest_bom_core(
    db: Session,
    settings: Settings,
    user: CurrentUser,
    sid: int,
    line_id: int,
    body: SuggestBomIn,
) -> dict:
    """Loi chinh AI boc tach BOM — dung chung cho endpoint sync va job nen."""
    inv, ln = _sale_line(db, sid, line_id)
    all_items = list(db.scalars(select(InvItem).where(InvItem.active.is_(True))))
    agg: dict[int, list[float]] = {}
    agg_wh: dict[int, tuple[int, float]] = {}  # item_id -> (warehouse_id, ton) kho giu nhieu nhat
    for r in inventory.stock_snapshot(db):
        a = agg.setdefault(r.item_id, [0.0, 0.0])
        a[0] += r.ton
        a[1] += r.gia_tri
        if r.ton > inventory.EPS and (r.item_id not in agg_wh or r.ton > agg_wh[r.item_id][1]):
            agg_wh[r.item_id] = (r.warehouse_id, r.ton)
    avail: dict[int, float] = {}
    avail_wh: dict[int, tuple[int, float]] = {}  # item_id -> (warehouse_id, kha_dung) kho kha dung nhieu nhat
    if inv.ngay:
        for r in inventory.availability(db, inv.ngay):
            avail[r.item_id] = avail.get(r.item_id, 0.0) + (r.kha_dung or 0.0)
            kd = r.kha_dung or 0.0
            if kd > inventory.EPS and (r.item_id not in avail_wh or kd > avail_wh[r.item_id][1]):
                avail_wh[r.item_id] = (r.warehouse_id, kd)
    # Chi dua vao AI cac ma THUC SU con ton (SL > 0) — neu co ngay HD thi uu tien
    # kha dung tai ngay do (tranh AI goi y dung ma da het/chua ve kip, dan den
    # canh bao thieu thoi gian nhap sau nay).
    stock_items = []
    for it in all_items:
        ton_hien_tai = agg.get(it.id, [0.0, 0.0])[0]
        con_hang = avail.get(it.id, ton_hien_tai) if inv.ngay else ton_hien_tai
        if con_hang <= inventory.EPS:
            continue
        stock_items.append({
            "ma_hang": it.ma_hang, "ten": it.ten, "dvt": it.dvt,
            "don_gia_bq": (agg[it.id][1] / agg[it.id][0]) if ton_hien_tai > inventory.EPS else 0.0,
        })
    try:
        res = ai.suggest_bom(
            settings, ln.ten_raw, ln.don_gia_ban or ln.thanh_tien, stock_items,
            context=body.context,
            existing=[e.model_dump() for e in body.existing] or None,
        )
    except ai.AINotConfigured as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except ai.AIError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"AI lỗi: {e}")

    thue_cache: dict[int, float] = {}
    out = []
    cost_pretax = 0.0
    unmatched = 0
    clamped = 0
    for c in res["components"]:
        m, kind, cands = inv_import.match_suggestions(all_items, c["ten"])
        best = m or (cands[0][0] if cands else None)
        score = 1.0 if kind == "exact" else (cands[0][1] if cands else 0.0)
        dvt = don_gia_bq = thue_suat_est = kha_dung = 0.0
        dvt = ""
        warehouse_id = None
        if best:
            dvt = best.dvt
            a = agg.get(best.id, [0.0, 0.0])
            don_gia_bq = (a[1] / a[0]) if a[0] > inventory.EPS else 0.0
            if best.id not in thue_cache:
                thue_cache[best.id] = _last_thue_suat(db, best.id)
            thue_suat_est = thue_cache[best.id]
            kha_dung = avail.get(best.id, 0.0)
            # Uu tien kho co kha dung tai ngay HD; fallback kho dang giu ton
            # nhieu nhat — tranh gan mac dinh sai kho (vd luon "HH") cho hang
            # thuc chat nam o kho NVL/TP.
            best_wh = avail_wh.get(best.id) or agg_wh.get(best.id)
            warehouse_id = best_wh[0] if best_wh else None
            # Clamp SL AI de xuat theo ton kha dung — tranh de xuat vuot qua
            # so thuc te co the xuat/ghep bo, dan den am kho sau nay.
            if (c["so_luong"] or 0.0) > kha_dung > inventory.EPS:
                sl_cu = c["so_luong"]
                sl_moi = round(kha_dung, 4)
                c["so_luong"] = sl_moi
                c["ly_do"] = (c.get("ly_do") or "") + (
                    f" (đã hạ từ {sl_cu:g} xuống {sl_moi:g} theo tồn khả dụng)"
                )
                clamped += 1
        else:
            unmatched += 1
        cost_pretax += (c["so_luong"] or 0.0) * don_gia_bq
        out.append({
            **c,
            "match": {
                "item_id": best.id, "ma_hang": best.ma_hang, "ten": best.ten,
                "dvt": best.dvt, "score": round(score, 2), "warehouse_id": warehouse_id,
            } if best else None,
            "dvt": dvt,
            "don_gia_bq": round(don_gia_bq, 2),
            "thue_suat_est": thue_suat_est,
            "kha_dung_tai_ngay": round(kha_dung, 4),
        })

    gia_ban = ln.don_gia_ban or (ln.thanh_tien / ln.so_luong if ln.so_luong else 0.0)
    cost_with_tax = sum(
        (o["so_luong"] or 0.0) * o["don_gia_bq"] * (1 + (o["thue_suat_est"] or 0.0) / 100)
        for o in out
    )
    actual_margin = ((gia_ban - cost_pretax) / gia_ban * 100) if gia_ban else None
    note = res["note"] or ""
    if clamped:
        note = (note + " " if note else "") + (
            f"Đã tự động hạ số lượng {clamped} linh kiện theo tồn khả dụng."
        )
    _audit(db, user, "inv_bom_suggest", f"HĐ bán #{sid}", ln.ten_raw[:80])
    return {
        "components": out, "cost_est": res["cost_est"],
        "margin_est": res["margin_est"], "note": note,
        "totals": {
            "cost_pretax": round(cost_pretax, 2),
            "cost_with_tax": round(cost_with_tax, 2),
            "unmatched_count": unmatched,
            "suggested_price_low": round(cost_pretax / 0.85, 2) if cost_pretax else 0.0,
            "suggested_price_high": round(cost_pretax / 0.80, 2) if cost_pretax else 0.0,
            "actual_gia_ban": round(gia_ban, 2),
            "actual_margin_pct": round(actual_margin, 1) if actual_margin is not None else None,
        },
    }


@router.post("/sale/{sid}/suggest-bom/{line_id}")
def sale_suggest_bom(
    sid: int,
    line_id: int,
    body: SuggestBomIn = SuggestBomIn(),
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """AI boc tach dong 'bo lap dat' -> linh kien (dong bo — co the cham).

    Enrich moi linh kien: DVT, gia von binh quan, thue suat, kha dung tai ngay HD,
    kem totals. Voi AI cham (>60s) proxy co the cat 504 — dung cap endpoint
    /suggest-bom/{line_id}/start + /suggest-bom-job/{job_id} thay the.
    """
    return _suggest_bom_core(db, settings, user, sid, line_id, body)


# Job nen cho AI goi y BOM — tranh 504 khi reverse proxy timeout truoc AI.
_BOM_JOBS: dict[str, dict] = {}
_BOM_JOBS_LOCK = _threading.Lock()


def _bom_jobs_prune() -> None:
    cutoff = _time.time() - 1800  # giu ket qua 30 phut
    with _BOM_JOBS_LOCK:
        for k in [k for k, v in _BOM_JOBS.items() if v.get("ts", 0) < cutoff]:
            _BOM_JOBS.pop(k, None)


@router.post("/sale/{sid}/suggest-bom/{line_id}/start")
def sale_suggest_bom_start(
    sid: int,
    line_id: int,
    body: SuggestBomIn = SuggestBomIn(),
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Chay AI goi y BOM o thread nen, tra job_id de FE tham do ket qua."""
    _sale_line(db, sid, line_id)  # validate truoc khi nhan job
    _bom_jobs_prune()
    job_id = _uuid.uuid4().hex
    with _BOM_JOBS_LOCK:
        _BOM_JOBS[job_id] = {"status": "running", "ts": _time.time()}
    u = CurrentUser(
        id=user.id, username=user.username, role=user.role,
        customer_id=user.customer_id, ip=user.ip,
    )

    def _work() -> None:
        gen = get_session()
        db2 = next(gen)
        try:
            res = _suggest_bom_core(db2, settings, u, sid, line_id, body)
            with _BOM_JOBS_LOCK:
                _BOM_JOBS[job_id] = {"status": "done", "result": res, "ts": _time.time()}
        except HTTPException as e:
            with _BOM_JOBS_LOCK:
                _BOM_JOBS[job_id] = {"status": "error", "error": str(e.detail), "ts": _time.time()}
        except Exception as e:  # noqa: BLE001
            with _BOM_JOBS_LOCK:
                _BOM_JOBS[job_id] = {"status": "error", "error": str(e), "ts": _time.time()}
        finally:
            gen.close()

    _threading.Thread(target=_work, daemon=True).start()
    return {"job_id": job_id}


@router.get("/suggest-bom-job/{job_id}")
def sale_suggest_bom_job(
    job_id: str, user: CurrentUser = Depends(require_admin)
):
    with _BOM_JOBS_LOCK:
        job = _BOM_JOBS.get(job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy job (đã hết hạn?)")
    return {k: v for k, v in job.items() if k != "ts"}


# ---------------------------------------------------------------------------
# Tao hoa don nhap: soan dong (lay ten tu kho) -> xuat Excel bang ke iHoadon
# + AI goi y dong hang (job nen, giong BOM)
# ---------------------------------------------------------------------------
@router.post("/sale-draft/export-xlsx")
def sale_draft_export_xlsx(
    body: SaleDraftExportIn, user: CurrentUser = Depends(require_admin)
):
    """Xuat danh sach dong da soan ra file Excel 'Bảng kê hàng hóa dịch vụ' iHoadon."""
    if not body.lines:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chưa có dòng hàng nào để xuất")
    lines = [ln.model_dump() for ln in body.lines]
    return inv_export.ihoadon_response(lines, "bang-ke-hoa-don.xlsx")


def _ihoadon_client(settings: Settings) -> ihoadon.Client:
    if not settings.ihoadon_enabled:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "iHOADON đang tắt trong Cài đặt")
    try:
        return ihoadon.Client(settings)
    except ihoadon.IhoadonError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))


@router.get("/ihoadon/dashboard")
def ihoadon_dashboard(
    user: CurrentUser = Depends(require_admin), settings: Settings = Depends(get_settings)
):
    try:
        with _ihoadon_client(settings) as client:
            return client.dashboard()
    except ihoadon.IhoadonError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"iHOADON: {e}")


@router.get("/ihoadon/drafts")
def ihoadon_drafts(
    page: int = 1, limit: int = 30,
    user: CurrentUser = Depends(require_admin), settings: Settings = Depends(get_settings),
):
    try:
        with _ihoadon_client(settings) as client:
            return client.drafts(max(1, page), min(max(1, limit), 100))
    except ihoadon.IhoadonError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"iHOADON: {e}")


def _vat_value(name: str) -> str:
    low = (name or "").strip().lower()
    if "không kê khai" in low or "khong ke khai" in low or low in ("kkknt", "-2"):
        return "-2"
    if "không chịu" in low or "khong chiu" in low or low in ("kct", "-1"):
        return "-1"
    m_ratio = re.match(r"(\d+(?:[.,]\d+)?)\s*%?\s*[x×*]\s*(\d+(?:[.,]\d+)?)\s*%", low)
    if m_ratio:
        val = float(m_ratio.group(1).replace(",", ".")) * float(m_ratio.group(2).replace(",", ".")) / 100.0
        return f"{val:g}"
    m = re.match(r"(\d+(?:[.,]\d+)?)", low)
    if not m:
        return "0"
    norm = m.group(1).replace(",", ".")
    return norm[:-2] if norm.endswith(".0") else norm


def _build_ihoadon_draft(body: IhoadonDraftIn, db: Session) -> tuple[dict, list[str]]:
    lines = [ln for ln in body.lines if ln.ten.strip()]
    if not lines:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chưa có dòng hàng hóa/dịch vụ")
    if not body.customer_name.strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chưa nhập tên khách hàng")
    if not body.buyer_tax_code.strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chưa nhập mã số thuế bên mua")
    if not body.buyer_address.strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chưa nhập địa chỉ bên mua")
    products = []
    stock_warnings = []
    item_codes = {x.id: x.ma_hang for x in db.scalars(select(InvItem))}
    stock_by_code = {}
    for row in inventory.stock_snapshot(db):
        code = item_codes.get(row.item_id, "")
        if code:
            stock_by_code[code] = stock_by_code.get(code, 0.0) + row.ton
    for pos, ln in enumerate(lines, 1):
        base = ln.thanh_tien or (ln.so_luong * ln.don_gia)
        vat_code = _vat_value(ln.vat_name)
        if vat_code in ("-1", "-2"):
            vat_amount: float | None = None
            after_vat = round(base)
        elif vat_code == "0":
            vat_amount = 0
            after_vat = round(base)
        elif ln.tien_thue is not None:
            vat_amount = round(ln.tien_thue)
            after_vat = round(base) + vat_amount
        else:
            try:
                rate_val = float(vat_code)
            except ValueError:
                rate_val = 0.0
            vat_amount = round(base * rate_val / 100.0)
            after_vat = round(base) + vat_amount
        products.append({
            "product_code": ln.ma_hang or None,
            "product_name": ln.ten.strip(),
            "unit_name": ln.dvt.strip(),
            "quantity": ln.so_luong,
            "price": ln.don_gia,
            "vat": vat_code,
            "amount": round(base),
            "amount_vat": vat_amount,
            "amount_after_vat": after_vat,
            "view_order": pos,
            "is_promotion": False,
            "is_promotion_new": False,
            "commercial_discount": False,
        })
        if not ln.is_dich_vu:
            if not ln.ma_hang:
                stock_warnings.append(f"Dòng {pos} chưa map mã kho")
            elif ln.ma_hang not in stock_by_code:
                stock_warnings.append(f"{ln.ma_hang}: không tìm thấy trong kho")
            elif stock_by_code[ln.ma_hang] + inventory.EPS < ln.so_luong:
                stock_warnings.append(
                    f"{ln.ma_hang}: cần {ln.so_luong:g}, tồn {stock_by_code[ln.ma_hang]:g}"
                )
    other_id = f"ksp-{_uuid.uuid4().hex}"
    invoice = ihoadon.populate_vat_summary({
        "other_id": other_id,
        "customer_object_code": "DOANH_NGHIEP" if body.buyer_tax_code.strip() else "CA_NHAN",
        "customer_name": body.customer_name.strip(),
        "buyer_tax_code": body.buyer_tax_code.strip(),
        "buyer_name": body.buyer_name.strip(),
        "buyer_email": body.buyer_email.strip(),
        "buyer_address": body.buyer_address.strip(),
        "payment_method_name": body.payment_method_name.strip() or "TM/CK",
        "payment_method_view_name": body.payment_method_name.strip() or "TM/CK",
        "note": body.note.strip(),
        "currency_code": "VND",
        "invoice_products": products,
    })
    invoice["total_payment_in_word"] = money.so_tien_bang_chu(round(invoice["total_payment"]))
    return invoice, stock_warnings


def _draft_required_fields(invoice: dict) -> dict[str, bool]:
    return {
        "customer_name": bool(str(invoice.get("customer_name") or "").strip()),
        "buyer_tax_code": bool(str(invoice.get("buyer_tax_code") or "").strip()),
        "buyer_address": bool(str(invoice.get("buyer_address") or "").strip()),
        "total_payment_in_word": bool(str(invoice.get("total_payment_in_word") or "").strip()),
    }


def _validate_synced_draft(invoice: dict, pdf: bytes) -> dict[str, bool]:
    checks = _draft_required_fields(invoice)
    labels = {
        "customer_name": "tên công ty bên mua",
        "buyer_tax_code": "mã số thuế bên mua",
        "buyer_address": "địa chỉ bên mua",
        "total_payment_in_word": "số tiền bằng chữ",
    }
    missing = [key for key, valid in checks.items() if not valid]
    if missing:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Hóa đơn nháp thiếu " + ", ".join(labels[key] for key in missing),
        )
    if not pdf.startswith(b"%PDF"):
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "iHOADON trả file PDF không hợp lệ")
    try:
        document = pdfium.PdfDocument(pdf)
        text = " ".join(
            document[index].get_textpage().get_text_range() for index in range(len(document))
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Không đọc được PDF nháp từ iHOADON") from exc
    normalized_text = normalize_name(text)
    for key in checks:
        expected = normalize_name(str(invoice.get(key) or ""))
        if expected and expected not in normalized_text:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"PDF nháp chưa hiển thị đầy đủ {labels[key]}",
            )
    return checks


def _draft_customer(db: Session, invoice: dict) -> Customer:
    tax_code = ihoadon_sync.normalize_tax_code(str(invoice.get("buyer_tax_code") or ""))
    customer = next(
        (
            row for row in db.scalars(select(Customer))
            if ihoadon_sync.normalize_tax_code(row.tax_code) == tax_code
        ),
        None,
    )
    if customer is None:
        customer = Customer(
            name=str(invoice.get("customer_name") or "").strip(),
            tax_code=str(invoice.get("buyer_tax_code") or "").strip(),
        )
        db.add(customer)
        db.flush()
    customer.name = str(invoice.get("customer_name") or "").strip()
    customer.tax_code = str(invoice.get("buyer_tax_code") or "").strip()
    customer.address = str(invoice.get("buyer_address") or "").strip()
    customer.email = str(invoice.get("buyer_email") or "").strip()
    return customer


@router.post("/ihoadon/drafts/{invoice_id}/sync-to-crm")
def ihoadon_sync_draft_to_crm(
    invoice_id: str,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    try:
        with _ihoadon_client(settings) as client:
            invoice = client.invoice_detail(invoice_id)
            _remote_name, pdf = client.invoice_pdf(invoice_id)
    except ihoadon.IhoadonError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"iHOADON: {exc}") from exc
    if str(invoice.get("status") or "") != "GHI_TAM":
        raise HTTPException(status.HTTP_409_CONFLICT, "Chỉ đồng bộ hóa đơn đang ở trạng thái GHI_TAM")
    checks = _validate_synced_draft(invoice, pdf)
    customer = _draft_customer(db, invoice)
    document = db.scalar(select(Document).where(
        Document.source_system == "ihoadon_draft",
        Document.source_external_id == invoice_id,
    ))
    now = datetime.now(timezone.utc)
    total_label = f"{round(float(invoice.get('total_payment') or 0)):,.0f}".replace(",", ".")
    if document is None:
        doc_id = storage.save_upload(pdf, suffix=".pdf")
        document = Document(
            doc_id=doc_id,
            filename=f"hoa-don-nhap-{normalize_name(customer.name).replace(' ', '-')}.pdf",
            signed=False,
            note=f"iHOADON GHI_TAM · {total_label}đ",
            customer_id=customer.id,
            doc_type="hoa_don",
            source_system="ihoadon_draft",
            source_external_id=invoice_id,
            source_synced_at=now,
        )
        db.add(document)
        db.flush()
    else:
        storage.write_doc(document.doc_id, pdf, suffix=".pdf")
        document.customer_id = customer.id
        document.source_synced_at = now
        document.note = f"iHOADON GHI_TAM · đã đồng bộ · {total_label}đ"
    share = db.scalar(
        select(Share).where(Share.document_id == document.id).order_by(Share.expires_at.desc())
    )
    if share is None:
        share = Share(
            token=secrets.token_urlsafe(16),
            document_id=document.id,
            expires_at=datetime.now(timezone.utc).replace(tzinfo=None)
            + timedelta(days=settings.share_default_days),
        )
        db.add(share)
    db.commit()
    _audit(db, user, "ihoadon_sync_draft", customer.name, invoice_id)
    return {
        "document_id": document.id,
        "customer_id": customer.id,
        "share_url": f"{settings.public_base_url.rstrip('/')}/s/{share.token}",
        "synced_at": document.source_synced_at.isoformat(),
        "checks": checks,
    }


@router.post("/ihoadon/drafts")
def ihoadon_create_draft(
    body: IhoadonDraftIn,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    invoice, stock_warnings = _build_ihoadon_draft(body, db)
    other_id = invoice["other_id"]
    try:
        with _ihoadon_client(settings) as client:
            result = client.create_draft(invoice)
    except ihoadon.IhoadonError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"iHOADON: {e}")
    if isinstance(result, dict):
        result["stock_warnings"] = stock_warnings
    _audit(db, user, "ihoadon_create_draft", body.customer_name, f"{other_id}; cảnh báo kho={len(stock_warnings)}")
    return result


@router.put("/ihoadon/drafts/{invoice_id}")
def ihoadon_update_draft(
    invoice_id: str,
    body: IhoadonDraftIn,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    invoice, stock_warnings = _build_ihoadon_draft(body, db)
    try:
        with _ihoadon_client(settings) as client:
            result = client.update_draft(invoice_id, invoice)
    except ihoadon.IhoadonError as e:
        status_code = status.HTTP_409_CONFLICT if "GHI_TAM" in str(e) else status.HTTP_502_BAD_GATEWAY
        raise HTTPException(status_code, f"iHOADON: {e}")
    if isinstance(result, dict):
        result["stock_warnings"] = stock_warnings
    _audit(db, user, "ihoadon_update_draft", body.customer_name, f"{invoice_id}; cảnh báo kho={len(stock_warnings)}")
    return result


@router.post("/ihoadon/drafts/{invoice_id}/sign-check")
def ihoadon_sign_check_draft(
    invoice_id: str,
    body: IhoadonSignIn = Body(default_factory=IhoadonSignIn),
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Kiểm định 7 lớp (READ-ONLY trên iHOADON) + tự thử ký offline bằng USB Token CKS."""
    try:
        with _ihoadon_client(settings) as client:
            res = ihoadon_sign.sign_and_issue_draft(
                client,
                invoice_id,
                settings,
                dry_run=True,
                host_ip=body.host_ip,
                pin=body.pin,
                run_token_self_test=body.run_token_self_test,
            )
    except ihoadon_sign.IhoadonSignError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"message": str(e), **e.details})
    except ihoadon.IhoadonError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"iHOADON: {e}")
    _audit(db, user, "ihoadon_sign_check", invoice_id, "dry_run=True; ok=True")
    return res


@router.post("/ihoadon/drafts/{invoice_id}/sign")
def ihoadon_sign_issue_draft(
    invoice_id: str,
    body: IhoadonSignIn,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Ký số tự động bằng USB Token CKS & phát hành hóa đơn TT78 trên iHOADON.

    Bắt buộc gửi {confirm: true, dry_run: false} để tránh vô tình phát hành hóa đơn pháp lý.
    """
    is_dry = body.dry_run or (not body.confirm)
    if not body.dry_run and not body.confirm:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Phải truyền confirm=true và dry_run=false để ký số phát hành hóa đơn pháp lý",
        )
    try:
        with _ihoadon_client(settings) as client:
            res = ihoadon_sign.sign_and_issue_draft(
                client,
                invoice_id,
                settings,
                dry_run=is_dry,
                host_ip=body.host_ip,
                pin=body.pin,
                run_token_self_test=body.run_token_self_test,
            )
    except ihoadon_sign.IhoadonSignError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"message": str(e), **e.details})
    except ihoadon.IhoadonError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"iHOADON: {e}")
    if is_dry:
        _audit(db, user, "ihoadon_sign_check", invoice_id, "dry_run=True; ok=True")
    else:
        _audit(
            db,
            user,
            "ihoadon_sign_issue",
            invoice_id,
            f"so={res.get('invoice_number')}/{res.get('invoice_series')}; status={res.get('status')}; mccqt={res.get('tax_authority_code') or ''}",
        )
    return res


@router.post("/ihoadon/drafts/deliver")
def ihoadon_create_draft_delivery(
    body: IhoadonDraftDeliveryIn,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    invoice, stock_warnings = _build_ihoadon_draft(body, db)
    issue_date = body.expected_issue_date.strftime("%d/%m/%Y")
    date_note = f"Ngày xuất dự kiến: {issue_date}."
    invoice["note"] = " ".join(x for x in (date_note, invoice["note"]) if x).strip()
    try:
        with _ihoadon_client(settings) as client:
            result = client.create_draft(invoice)
            if result.get("status") != "GHI_TAM" or not result.get("id"):
                raise ihoadon.IhoadonError("iHOADON không xác nhận trạng thái GHI_TAM")
            _remote_name, source_pdf = client.invoice_pdf(str(result["id"]))
    except ihoadon.IhoadonError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"iHOADON: {exc}") from exc

    tax_code = ihoadon_sync.normalize_tax_code(body.buyer_tax_code)
    customer = next(
        (
            row for row in db.scalars(select(Customer))
            if ihoadon_sync.normalize_tax_code(row.tax_code) == tax_code
        ),
        None,
    ) if tax_code else None
    safe_customer = re.sub(r"[^a-z0-9]+", "-", normalize_name(body.customer_name))
    basename = f"hoa-don-nhap-{safe_customer[:60].strip('-') or 'khach-hang'}-{body.expected_issue_date.isoformat()}"
    try:
        bundle = ihoadon_delivery.build_delivery_bundle(
            source_pdf,
            expected_issue_date=body.expected_issue_date.isoformat(),
            basename=basename,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc

    pdf_doc_id = storage.save_upload(bundle.pdf, suffix=".pdf")
    zip_doc_id = storage.save_upload(bundle.zip_bytes, suffix=".zip")
    document = Document(
        doc_id=pdf_doc_id,
        filename=bundle.pdf_filename,
        signed=False,
        note=f"iHOADON GHI_TAM · dự kiến xuất {issue_date}",
        customer_id=customer.id if customer else None,
        doc_type="hoa_don",
        source_system="ihoadon_draft",
        source_external_id=str(result["id"]),
        source_synced_at=datetime.now(timezone.utc),
    )
    db.add(document)
    db.flush()
    token = secrets.token_urlsafe(16)
    expires = datetime.now(timezone.utc) + timedelta(days=body.share_days)
    db.add(Share(token=token, document_id=document.id, expires_at=expires))
    db.commit()
    _audit(
        db, user, "ihoadon_create_draft_delivery", body.customer_name,
        f"{result['id']}; {issue_date}; cảnh báo kho={len(stock_warnings)}",
    )
    return {
        "draft_id": result["id"],
        "status": result["status"],
        "template_code": result.get("template_code", ""),
        "invoice_series": result.get("invoice_series", ""),
        "document_id": document.id,
        "customer_id": document.customer_id,
        "share_token": token,
        "share_url": f"{settings.public_base_url.rstrip('/')}/s/{token}",
        "share_expires_at": expires.isoformat(),
        "zip_url": f"/api/inv/ihoadon/deliveries/{zip_doc_id}.zip",
        "zip_filename": bundle.zip_filename,
        "web_url": result.get("web_url", ""),
        "stock_warnings": stock_warnings,
    }


@router.get("/ihoadon/deliveries/{zip_doc_id}.zip")
def ihoadon_delivery_zip(
    zip_doc_id: str,
    _user: CurrentUser = Depends(require_admin),
):
    if not storage.exists(zip_doc_id, suffix=".zip"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy ZIP hóa đơn nháp")
    return Response(
        content=storage.read_doc(zip_doc_id, suffix=".zip"),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="hoa-don-nhap-ihoadon.zip"'},
    )


@router.post("/ihoadon/invoices/{invoice_id}/send-email")
def ihoadon_send_invoice_email(
    invoice_id: str,
    body: IhoadonSendEmailIn,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Gửi email hóa đơn điện tử bán ra tới khách hàng qua iHOADON."""
    clean_emails = ";".join(e.strip() for e in re.split(r"[,;\s]+", body.emails) if e.strip())
    if not clean_emails:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Email không hợp lệ")
    try:
        with _ihoadon_client(settings) as client:
            res = client.send_invoice_email(invoice_id, clean_emails)
    except ihoadon.IhoadonError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"iHOADON: {exc}") from exc

    ih_inv = db.scalar(select(IhoadonInvoice).where(
        (IhoadonInvoice.external_id == invoice_id) | (IhoadonInvoice.id == int(invoice_id) if invoice_id.isdigit() else False)
    ))
    if ih_inv:
        ih_inv.buyer_email = clean_emails
        if ih_inv.customer_id:
            cust = db.get(Customer, ih_inv.customer_id)
            if cust and not cust.email:
                cust.email = clean_emails.split(";")[0]
        db.commit()

    _audit(db, user, "ihoadon_send_email", invoice_id, clean_emails)
    return {"ok": True, "invoice_id": invoice_id, "emails": clean_emails, "message": "Đã gửi email hóa đơn thành công", "result": res}


def _stock_items_for_ai(db: Session, ngay: str = "") -> list[dict]:
    """Danh muc mat hang CON TON (uu tien kha dung tai ngay neu co) cho AI goi y."""
    agg: dict[int, list[float]] = {}
    for r in inventory.stock_snapshot(db):
        a = agg.setdefault(r.item_id, [0.0, 0.0])
        a[0] += r.ton
        a[1] += r.gia_tri
    items = {i.id: i for i in db.scalars(select(InvItem).where(InvItem.active.is_(True)))}
    out: list[dict] = []
    for iid, (ton, gt) in agg.items():
        if ton <= inventory.EPS:
            continue
        it = items.get(iid)
        if not it:
            continue
        out.append({
            "ma_hang": it.ma_hang, "ten": it.ten, "dvt": it.dvt,
            "don_gia_bq": round(gt / ton) if ton else 0,
        })
    return out


_INVLINE_JOBS: dict[str, dict] = {}
_INVLINE_JOBS_LOCK = _threading.Lock()


def _invline_jobs_prune() -> None:
    cutoff = _time.time() - 1800
    with _INVLINE_JOBS_LOCK:
        for k in [k for k, v in _INVLINE_JOBS.items() if v.get("ts", 0) < cutoff]:
            _INVLINE_JOBS.pop(k, None)


@router.post("/sale-draft/suggest-lines/start")
def sale_draft_suggest_lines_start(
    body: SuggestInvoiceLinesIn = SuggestInvoiceLinesIn(),
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    """AI goi y dong hoa don o thread nen -> tra job_id de FE tham do (tranh 504)."""
    if not settings.ai_enabled:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "AI đang tắt (bật trong Cài đặt)")
    if not body.mo_ta.strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chưa nhập mô tả nội dung cần bán")
    _invline_jobs_prune()
    job_id = _uuid.uuid4().hex
    with _INVLINE_JOBS_LOCK:
        _INVLINE_JOBS[job_id] = {"status": "running", "ts": _time.time()}

    def _work() -> None:
        gen = get_session()
        db2 = next(gen)
        try:
            stock = _stock_items_for_ai(db2)
            res = ai.suggest_invoice_lines(settings, body.mo_ta, stock, context=body.context)
            # khop moi dong voi ma kho de FE dien san
            all_items = list(db2.scalars(select(InvItem).where(InvItem.active.is_(True))))
            for ln in res.get("lines", []):
                m, kind, _ = inv_import.match_suggestions(all_items, ln.get("ten", ""))
                if m:
                    ln["match"] = {"item_id": m.id, "ma_hang": m.ma_hang, "ten": m.ten,
                                   "dvt": m.dvt, "kind": kind}
            with _INVLINE_JOBS_LOCK:
                _INVLINE_JOBS[job_id] = {"status": "done", "result": res, "ts": _time.time()}
        except Exception as e:  # noqa: BLE001
            with _INVLINE_JOBS_LOCK:
                _INVLINE_JOBS[job_id] = {"status": "error", "error": str(e), "ts": _time.time()}
        finally:
            gen.close()

    _threading.Thread(target=_work, daemon=True).start()
    return {"job_id": job_id}


@router.get("/sale-draft/suggest-lines-job/{job_id}")
def sale_draft_suggest_lines_job(job_id: str, user: CurrentUser = Depends(require_admin)):
    with _INVLINE_JOBS_LOCK:
        job = _INVLINE_JOBS.get(job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy job (đã hết hạn?)")
    return {k: v for k, v in job.items() if k != "ts"}


@router.post("/sale/{sid}/assemble/{line_id}")
def sale_assemble(
    sid: int,
    line_id: int,
    body: AssembleIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Tao LENH GHEP BO (draft) tu BOM da chot: tieu hao linh kien -> ra 1 Bo.

    Tuy chon: tao mat hang thanh pham moi cho bo, luu InvRecipe de dung lai.
    KHONG post — user duyet & ghi so tay (chan am kho).
    """
    inv, ln = _sale_line(db, sid, line_id)
    if inv.status == "void":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Hóa đơn đã hủy")
    if not body.components:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chưa có linh kiện cấu thành")

    # Kiem tra thoi gian: linh kien phai co ton TRUOC ngay HD (ngay san xuat = ngay HD).
    # KHONG chan cung o day (user co the co ly do — hang ve trong ngay...) nhung PHAI canh bao
    # ro rang; validate_pairs khi POST that su moi la lop chan cung cuoi cung.
    timing_warnings: list[str] = []
    if inv.ngay:
        avail_now: dict[tuple[int, int], float] = {
            (r.item_id, r.warehouse_id): (r.kha_dung or 0.0)
            for r in inventory.availability(db, inv.ngay)
        }
        for c in body.components:
            kd = avail_now.get((c.item_id, c.warehouse_id), 0.0)
            if kd < c.so_luong - inventory.EPS:
                it = db.get(InvItem, c.item_id)
                timing_warnings.append(
                    f"⚠️ '{it.ten[:45] if it else c.item_id}' thiếu tại ngày {inv.ngay} "
                    f"(cần {c.so_luong:g}, khả dụng {kd:g}) — kiểm tra lại ngày nhập hàng "
                    f"trước khi ghi sổ (bán thứ chưa có đầu vào là sai thuế)"
                )

    out_item_id = body.output_item_id
    if not out_item_id:
        ma = body.output_ma_hang.strip()
        if not ma:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cần mã hàng cho thành phẩm bộ")
        if db.scalars(select(InvItem).where(InvItem.ma_hang == ma)).first():
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Mã '{ma}' đã tồn tại")
        it = InvItem(
            ma_hang=ma, ten=ln.ten_raw[:500], ten_norm=normalize_name(ln.ten_raw),
            dvt=ln.dvt or "Bộ",
        )
        db.add(it)
        db.flush()
        out_item_id = it.id
    ln.item_id = out_item_id
    ln.match_kind = "manual"
    ln.fulfil_kind = "sx"

    # SL thanh pham can SX = SL dong HD. body.components la DINH MUC CHO 1 SP;
    # tieu hao LSX = dinh muc x qty (SX N cai thi tieu hao N lan dinh muc).
    qty = ln.so_luong or 1.0
    prod = InvProduction(
        ngay=inv.ngay, status="draft", sale_id=inv.id, sale_line_id=ln.id,
        note=f"Ghép bộ cho HĐ bán {inv.ky_hieu} {inv.so_hd} · {ln.ten_raw[:50]}",
    )
    db.add(prod)
    db.add(InvProductionLine(
        production=prod, chieu="ra", item_id=out_item_id,
        warehouse_id=body.output_warehouse_id, so_luong=qty,
    ))
    for c in body.components:
        db.add(InvProductionLine(
            production=prod, chieu="vao", item_id=c.item_id,
            warehouse_id=c.warehouse_id, so_luong=c.so_luong * qty, note=c.note,
        ))
    db.flush()

    recipe_id = None
    if body.save_recipe:
        # Cong thuc luu theo mo hinh "dinh muc cho 1 san pham" (output_qty=1).
        r = InvRecipe(
            name=(body.recipe_name or ln.ten_raw)[:255], output_item_id=out_item_id,
            output_qty=1, note=f"Từ ghép bộ HĐ bán {inv.ky_hieu} {inv.so_hd}",
        )
        db.add(r)
        for c in body.components:
            db.add(InvRecipeLine(
                recipe=r, item_id=c.item_id, warehouse_id=c.warehouse_id, so_luong=c.so_luong,
            ))
        db.flush()
        recipe_id = r.id

    db.commit()
    _audit(db, user, "inv_sale_assemble", f"HĐ bán #{sid}", f"LSX #{prod.id} · {ln.ten_raw[:60]}")
    return {
        "production_id": prod.id, "output_item_id": out_item_id, "recipe_id": recipe_id,
        "warnings": timing_warnings,
    }


# ---------------------------------------------------------------------------
# Phieu xuat kho
# ---------------------------------------------------------------------------
def _issue_out(db: Session, iss: InvIssue) -> InvIssueOut:
    items = {i.id: i for i in db.scalars(select(InvItem))}
    whs = {w.id: w for w in db.scalars(select(InvWarehouse))}
    moves = {
        m.ref_line_id: m
        for m in db.scalars(
            select(InvMove).where(InvMove.ref_type == "issue", InvMove.ref_id == iss.id)
        )
    }
    # Don gia binh quan hien tai theo cap (item, kho) -> uoc tinh gia von cho draft
    snap_pair: dict[tuple[int, int], list[float]] = {}
    for r in inventory.stock_snapshot(db):
        b = snap_pair.setdefault((r.item_id, r.warehouse_id), [0.0, 0.0])
        b[0] += r.ton
        b[1] += r.gia_tri
    lines = []
    for ln in iss.lines:
        it = items.get(ln.item_id)
        mv = moves.get(ln.id)
        wh = whs.get(ln.warehouse_id)
        # Giu mo hinh binh quan di dong: hien gia von SONG tu so kho (tinh lai khi
        # co HD mua lui ngay). Cot ln.gia_von chi la snapshot luu khi post (in an).
        gia_von = mv.gia_tri if mv is not None else (ln.gia_von or 0)
        b = snap_pair.get((ln.item_id, ln.warehouse_id), [0.0, 0.0])
        bq = (b[1] / b[0]) if b[0] > inventory.EPS else 0.0
        lines.append(InvIssueLineOut(
            id=ln.id, item_id=ln.item_id,
            ma_hang=it.ma_hang if it else "", ten=it.ten if it else "",
            dvt=it.dvt if it else "", warehouse_id=ln.warehouse_id,
            warehouse_code=wh.code if wh else "",
            so_luong=ln.so_luong, don_gia_ban=ln.don_gia_ban,
            thanh_tien_ban=ln.thanh_tien_ban or round(ln.so_luong * (ln.don_gia_ban or 0)),
            gia_von=gia_von,
            gia_von_uoc=round(ln.so_luong * bq),
            don_gia_von_uoc=round(bq, 2),
        ))
    cust = db.get(Customer, iss.customer_id) if iss.customer_id else None
    # Dinh khoan goi y tuc thoi (khi con draft chua luu tk) de FE hien thi
    tk_no, tk_co = iss.tk_no, iss.tk_co
    if not tk_no or not tk_co:
        dn, dc = inventory.dinh_khoan_xuat(iss.muc_dich or "ban")
        tk_no = tk_no or dn
        tk_co = tk_co or dc
    return InvIssueOut(
        id=iss.id, so_ct=iss.so_ct, ngay=iss.ngay, customer_id=iss.customer_id,
        customer_name=cust.name if cust else "", muc_dich=iss.muc_dich or "ban",
        ly_do=iss.ly_do, nguoi_nhan=iss.nguoi_nhan, bo_phan=iss.bo_phan,
        tk_no=tk_no, tk_co=tk_co,
        tong_gia_von=sum(l.gia_von for l in lines),
        tong_gia_von_uoc=sum(l.gia_von_uoc for l in lines),
        note=iss.note, status=iss.status,
        am_kho_override=bool(getattr(iss, "am_kho_override", False)),
        created_at=iss.created_at.isoformat() if iss.created_at else "", lines=lines,
    )


@router.post("/issues", response_model=InvIssueOut)
def issue_create(
    body: InvIssueIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    iss = InvIssue(
        ngay=body.ngay, customer_id=body.customer_id, note=body.note,
        muc_dich=body.muc_dich or "ban", ly_do=body.ly_do,
        nguoi_nhan=body.nguoi_nhan, bo_phan=body.bo_phan,
        tk_no=body.tk_no, tk_co=body.tk_co, created_by=user.id,
    )
    db.add(iss)
    for ln in body.lines:
        db.add(InvIssueLine(
            issue=iss, item_id=ln.item_id, warehouse_id=ln.warehouse_id,
            so_luong=ln.so_luong, don_gia_ban=ln.don_gia_ban,
        ))
    db.commit()
    db.refresh(iss)
    _audit(db, user, "inv_issue_create", f"PX #{iss.id}", body.ngay)
    return _issue_out(db, iss)


@router.get("/issues", response_model=list[InvIssueOut])
def issue_list(
    status_f: str = "",
    tu: str = "",
    den: str = "",
    limit: int = 100,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    stmt = select(InvIssue)
    if status_f:
        stmt = stmt.where(InvIssue.status == status_f)
    if tu:
        stmt = stmt.where(InvIssue.ngay >= tu)
    if den:
        stmt = stmt.where(InvIssue.ngay <= den)
    stmt = stmt.order_by(InvIssue.id.desc()).limit(min(limit, 500))
    return [_issue_out(db, i) for i in db.scalars(stmt)]


@router.get("/issues/export-xlsx")
def issue_export_xlsx(
    tu: str = "",
    den: str = "",
    status_f: str = "",
    ids: str = "",
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    stmt = _export_scope(select(InvIssue), InvIssue, ids, tu, den, status_f)
    stmt = stmt.order_by(InvIssue.ngay, InvIssue.id)
    items = {i.id: i for i in db.scalars(select(InvItem))}
    whs = {w.id: w for w in db.scalars(select(InvWarehouse))}
    customers = {c.id: c for c in db.scalars(select(Customer))}
    px_rows, dong_rows = [], []
    for iss in db.scalars(stmt):
        cust = customers.get(iss.customer_id) if iss.customer_id else None
        tong_gia_von = sum(l.gia_von for l in iss.lines)
        px_rows.append([
            iss.so_ct, iss.ngay, cust.name if cust else "", iss.muc_dich,
            iss.tk_no, iss.tk_co, iss.note, tong_gia_von, _STATUS_VI.get(iss.status, iss.status),
        ])
        for ln in iss.lines:
            it = items.get(ln.item_id)
            wh = whs.get(ln.warehouse_id)
            dong_rows.append([
                iss.so_ct, it.ma_hang if it else "", it.ten if it else "",
                wh.code if wh else "", ln.so_luong, ln.don_gia_ban, ln.gia_von,
            ])
    sheets = [
        ("Phiếu xuất", [
            "Số CT", "Ngày", "Khách hàng", "Mục đích", "TK Nợ", "TK Có", "Ghi chú",
            "Tổng giá vốn", "Trạng thái",
        ], px_rows),
        ("Dòng", ["Số CT", "Mã hàng", "Tên", "Kho", "SL", "Giá bán", "Giá vốn"], dong_rows),
    ]
    return inv_export.xlsx_response(sheets, "phieu-xuat-kho.xlsx")


@router.patch("/issues/{iid}", response_model=InvIssueOut)
def issue_update(
    iid: int,
    body: InvIssueIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    iss = db.get(InvIssue, iid)
    if not iss:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy phiếu xuất")
    if iss.status != "draft":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chỉ sửa được bản nháp")
    iss.ngay = body.ngay
    iss.customer_id = body.customer_id
    iss.note = body.note
    iss.muc_dich = body.muc_dich or "ban"
    iss.ly_do = body.ly_do
    iss.nguoi_nhan = body.nguoi_nhan
    iss.bo_phan = body.bo_phan
    iss.tk_no = body.tk_no
    iss.tk_co = body.tk_co
    for ln in list(iss.lines):
        db.delete(ln)
    for ln in body.lines:
        db.add(InvIssueLine(
            issue=iss, item_id=ln.item_id, warehouse_id=ln.warehouse_id,
            so_luong=ln.so_luong, don_gia_ban=ln.don_gia_ban,
        ))
    db.commit()
    db.refresh(iss)
    return _issue_out(db, iss)


@router.delete("/issues/{iid}")
def issue_delete(
    iid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    iss = db.get(InvIssue, iid)
    if not iss:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy phiếu xuất")
    if iss.status == "posted":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Phiếu đã ghi sổ — hủy ghi sổ trước")
    db.delete(iss)
    db.commit()
    _audit(db, user, "inv_issue_delete", f"PX #{iid}")
    return {"ok": True}


@router.post("/issues/{iid}/post", response_model=InvIssueOut)
def issue_post(
    iid: int,
    body: PostOverrideIn | None = Body(default=None),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    iss = db.get(InvIssue, iid)
    if not iss:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy phiếu xuất")
    override = (body.override_reason or "").strip() if body else ""
    try:
        inventory.post_issue(db, iss, override_reason=override or None)
    except PostConflictError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    except PostError as e:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except NegativeStockError as e:
        db.rollback()
        raise _neg(e)
    if override:
        _audit(db, user, "inv_issue_post_override", f"PX #{iid}", f"ÂM KHO: {override[:180]}")
    else:
        _audit(db, user, "inv_issue_post", f"PX #{iid}", iss.ngay)
    return _issue_out(db, iss)


@router.post("/issues/{iid}/void", response_model=InvIssueOut)
def issue_void(
    iid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    iss = db.get(InvIssue, iid)
    if not iss:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy phiếu xuất")
    try:
        inventory.unpost_issue(db, iss)
    except PostConflictError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    except PostError as e:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except NegativeStockError as e:
        db.rollback()
        raise _neg(e)
    _audit(db, user, "inv_issue_void", f"PX #{iid}")
    return _issue_out(db, iss)


# ---------------------------------------------------------------------------
# San xuat & Dinh muc & Truy vet lo / serial
# ---------------------------------------------------------------------------

class InvProductionLineIn(BaseModel):
    chieu: str  # vao | ra
    item_id: int
    warehouse_id: int
    so_luong: float
    don_gia_tam: float = 0
    lot_number: str = ""
    serial_numbers: str = ""
    note: str = ""
    orig_item_id: int | None = None


class InvProductionIn(BaseModel):
    ngay: str
    note: str = ""
    description: str = ""
    recipe_id: int | None = None
    output_qty: float | None = None
    output_item_id: int | None = None
    warehouse_id: int | None = None
    cp_nhan_cong: float = 0
    cp_sxc: float = 0
    gia_ban_du_kien: float = 0
    lot_number: str = ""
    serial_numbers: str = ""
    mfg_date: str = ""
    exp_date: str = ""
    lines: list[InvProductionLineIn] = Field(default_factory=list)


class InvProductionLineOut(BaseModel):
    id: int
    chieu: str
    item_id: int
    ma_hang: str = ""
    ten: str = ""
    dvt: str = ""
    warehouse_id: int
    so_luong: float
    don_gia_tam: float = 0
    gia_tri: float = 0
    gia_tri_uoc: float = 0
    so_luong_dinh_muc: float | None = None
    gia_tri_dinh_muc: float | None = None
    lot_number: str = ""
    serial_numbers: str = ""
    note: str = ""
    orig_item_id: int | None = None


class InvProductionOut(BaseModel):
    id: int
    so_ct: str = ""
    ngay: str
    note: str
    description: str = ""
    status: str
    recipe_id: int | None = None
    cp_nhan_cong: float = 0
    cp_sxc: float = 0
    tong_gia_thanh: float = 0
    tong_gia_thanh_uoc: float = 0
    gia_thanh_dv_uoc: float = 0
    gia_ban_du_kien: float = 0
    sale_id: int | None = None
    lot_number: str = ""
    serial_numbers: str = ""
    mfg_date: str = ""
    exp_date: str = ""
    am_kho_override: bool = False
    created_at: str = ""
    lines: list[InvProductionLineOut] = Field(default_factory=list)


class ShortageCheckLineIn(BaseModel):
    item_id: int
    so_luong: float
    warehouse_id: int | None = None


class ShortageCheckIn(BaseModel):
    recipe_id: int | None = None
    output_item_id: int | None = None
    output_qty: float = 1.0
    warehouse_id: int | None = None
    ngay: str = ""
    lines: list[ShortageCheckLineIn] = Field(default_factory=list)


class ShortageItemOut(BaseModel):
    item_id: int
    ma_hang: str = ""
    ten: str = ""
    dvt: str = ""
    warehouse_id: int = 0
    warehouse_code: str = ""
    required_qty: float
    available_qty: float
    shortage_qty: float
    is_shortage: bool
    warning_level: str  # "ok" | "amber" | "red"


class ShortageCheckOut(BaseModel):
    has_shortage: bool
    can_produce: bool
    items: list[ShortageItemOut]


class TraceabilityOutputItemOut(BaseModel):
    id: int
    ma_hang: str = ""
    ten: str = ""
    dvt: str = ""
    qty: float
    warehouse_id: int = 0
    warehouse_code: str = ""


class TraceabilityConsumedMaterialOut(BaseModel):
    item_id: int
    ma_hang: str = ""
    ten: str = ""
    dvt: str = ""
    so_luong: float
    lot_number: str = ""
    batch_no: str = ""
    serial_numbers: list[str] = Field(default_factory=list)
    warehouse_id: int = 0
    warehouse_code: str = ""


class TraceabilityRecordOut(BaseModel):
    production_id: int
    so_ct: str = ""
    ngay: str = ""
    status: str = ""
    batch_no: str = ""
    lot_number: str = ""
    serial_numbers: list[str] = Field(default_factory=list)
    mfg_date: str = ""
    exp_date: str = ""
    output_item: TraceabilityOutputItemOut | None = None
    consumed_materials: list[TraceabilityConsumedMaterialOut] = Field(default_factory=list)


class TraceabilityResponseOut(BaseModel):
    records: list[TraceabilityRecordOut]


def _parse_serials(s: str | list | None) -> list[str]:
    if not s:
        return []
    if isinstance(s, list):
        return [str(x).strip() for x in s if str(x).strip()]
    s = str(s).strip()
    if s.startswith("[") and s.endswith("]"):
        try:
            val = json.loads(s)
            if isinstance(val, list):
                return [str(x).strip() for x in val if str(x).strip()]
        except Exception:
            pass
    parts = re.split(r"[,;\n\r]+", s)
    return [p.strip() for p in parts if p.strip()]


def _prod_out(db: Session, prod: InvProduction) -> InvProductionOut:
    items = {i.id: i for i in db.scalars(select(InvItem))}
    moves = {
        m.ref_line_id: m
        for m in db.scalars(
            select(InvMove).where(
                InvMove.ref_type == "production", InvMove.ref_id == prod.id
            )
        )
    }
    # Dinh muc tu cong thuc (neu gan recipe_id): item_id -> so_luong dinh muc,
    # da quy doi theo ti le SL thanh pham cua lenh / SL thanh pham cua cong thuc.
    dinh_muc: dict[int, float] = {}
    if prod.recipe_id:
        rec = db.get(InvRecipe, prod.recipe_id)
        if rec and rec.output_qty:
            out_qty_prod = sum(l.so_luong for l in prod.lines if l.chieu == "ra")
            ratio = (out_qty_prod / rec.output_qty) if rec.output_qty else 1.0
            for rl in rec.lines:
                dinh_muc[rl.item_id] = dinh_muc.get(rl.item_id, 0.0) + rl.so_luong * ratio
    # Don gia binh quan hien tai: snap theo item (dinh muc) + theo cap (item,kho)
    # cho uoc tinh gia von tieu hao dung theo kho.
    snap: dict[int, list[float]] = {}
    snap_pair: dict[tuple[int, int], list[float]] = {}
    for r in inventory.stock_snapshot(db):
        a = snap.setdefault(r.item_id, [0.0, 0.0])
        a[0] += r.ton
        a[1] += r.gia_tri
        b = snap_pair.setdefault((r.item_id, r.warehouse_id), [0.0, 0.0])
        b[0] += r.ton
        b[1] += r.gia_tri
    lines = []
    nvl_uoc = 0.0
    for ln in sorted(prod.lines, key=lambda x: (x.chieu != "vao", x.id)):
        it = items.get(ln.item_id)
        mv = moves.get(ln.id)
        sl_dm = gt_dm = None
        if ln.chieu == "vao" and ln.item_id in dinh_muc:
            sl_dm = round(dinh_muc[ln.item_id], 4)
            a = snap.get(ln.item_id, [0.0, 0.0])
            dg = (a[1] / a[0]) if a[0] > inventory.EPS else (ln.don_gia_tam or 0.0)
            gt_dm = round(sl_dm * dg)
        gia_tri_uoc = 0
        if ln.chieu == "vao":
            b = snap_pair.get((ln.item_id, ln.warehouse_id), [0.0, 0.0])
            bq = (b[1] / b[0]) if b[0] > inventory.EPS else (ln.don_gia_tam or 0.0)
            gia_tri_uoc = round(ln.so_luong * bq)
            nvl_uoc += gia_tri_uoc
        lines.append(InvProductionLineOut(
            id=ln.id, chieu=ln.chieu, item_id=ln.item_id,
            ma_hang=it.ma_hang if it else "", ten=it.ten if it else "",
            dvt=it.dvt if it else "", warehouse_id=ln.warehouse_id,
            so_luong=ln.so_luong, don_gia_tam=ln.don_gia_tam or 0,
            gia_tri=mv.gia_tri if mv else 0, gia_tri_uoc=gia_tri_uoc,
            so_luong_dinh_muc=sl_dm, gia_tri_dinh_muc=gt_dm,
            lot_number=getattr(ln, "lot_number", "") or "",
            serial_numbers=getattr(ln, "serial_numbers", "") or "",
            note=ln.note or "", orig_item_id=ln.orig_item_id,
        ))
    out_qty = sum(l.so_luong for l in prod.lines if l.chieu == "ra")
    tong_uoc = nvl_uoc + (prod.cp_nhan_cong or 0) + (prod.cp_sxc or 0)
    return InvProductionOut(
        id=prod.id, so_ct=prod.so_ct, ngay=prod.ngay, note=prod.note,
        description=prod.description, status=prod.status, recipe_id=prod.recipe_id,
        cp_nhan_cong=prod.cp_nhan_cong or 0, cp_sxc=prod.cp_sxc or 0,
        tong_gia_thanh=prod.tong_gia_thanh or 0,
        tong_gia_thanh_uoc=tong_uoc,
        gia_thanh_dv_uoc=round(tong_uoc / out_qty) if out_qty else 0,
        gia_ban_du_kien=prod.gia_ban_du_kien or 0,
        sale_id=prod.sale_id,
        lot_number=getattr(prod, "lot_number", "") or "",
        serial_numbers=getattr(prod, "serial_numbers", "") or "",
        mfg_date=getattr(prod, "mfg_date", "") or "",
        exp_date=getattr(prod, "exp_date", "") or "",
        am_kho_override=bool(getattr(prod, "am_kho_override", False)),
        created_at=prod.created_at.isoformat() if prod.created_at else "", lines=lines,
    )


@router.post("/productions/check-shortage", response_model=ShortageCheckOut)
def production_check_shortage(
    body: ShortageCheckIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    items_map = {i.id: i for i in db.scalars(select(InvItem))}
    whs_map = {w.id: w for w in db.scalars(select(InvWarehouse))}
    default_wh_id = next(iter(whs_map.keys()), 1) if whs_map else 1
    ngay = body.ngay or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    needed: list[tuple[int, int, float]] = []
    if body.lines:
        for ln in body.lines:
            if ln.so_luong > 0:
                wh_id = ln.warehouse_id or body.warehouse_id or default_wh_id
                needed.append((ln.item_id, wh_id, ln.so_luong))
    elif body.recipe_id:
        rec = db.get(InvRecipe, body.recipe_id)
        if not rec:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy công thức định mức")
        ratio = (body.output_qty / rec.output_qty) if rec.output_qty else 1.0
        for rl in rec.lines:
            wh_id = body.warehouse_id or rl.warehouse_id or default_wh_id
            needed.append((rl.item_id, wh_id, round(rl.so_luong * ratio, 4)))
    elif body.output_item_id:
        rec = db.scalar(
            select(InvRecipe)
            .where(InvRecipe.output_item_id == body.output_item_id)
            .order_by(InvRecipe.id.desc())
        )
        if rec:
            ratio = (body.output_qty / rec.output_qty) if rec.output_qty else 1.0
            for rl in rec.lines:
                wh_id = body.warehouse_id or rl.warehouse_id or default_wh_id
                needed.append((rl.item_id, wh_id, round(rl.so_luong * ratio, 4)))

    req_by_pair: dict[tuple[int, int], float] = {}
    for item_id, wh_id, qty in needed:
        req_by_pair[(item_id, wh_id)] = req_by_pair.get((item_id, wh_id), 0.0) + qty

    avail_rows = inventory.availability(db, ngay)
    avail_map: dict[tuple[int, int], float] = {
        (r.item_id, r.warehouse_id): r.kha_dung for r in avail_rows
    }

    out_items: list[ShortageItemOut] = []
    for (item_id, wh_id), req_qty in req_by_pair.items():
        it = items_map.get(item_id)
        wh = whs_map.get(wh_id)
        avail = max(0.0, avail_map.get((item_id, wh_id), 0.0))
        if avail < req_qty - 1e-6:
            shortage = round(req_qty - avail, 4)
            is_short = True
            warn = "red" if avail <= 1e-6 else "amber"
        else:
            shortage = 0.0
            is_short = False
            warn = "ok"
        out_items.append(ShortageItemOut(
            item_id=item_id,
            ma_hang=it.ma_hang if it else "",
            ten=it.ten if it else "",
            dvt=it.dvt if it else "",
            warehouse_id=wh_id,
            warehouse_code=wh.code if wh else "",
            required_qty=req_qty,
            available_qty=avail,
            shortage_qty=shortage,
            is_shortage=is_short,
            warning_level=warn,
        ))

    has_shortage = any(x.is_shortage for x in out_items)
    return ShortageCheckOut(
        has_shortage=has_shortage,
        can_produce=not has_shortage,
        items=out_items,
    )


@router.get("/productions/{pid}/readiness", response_model=ShortageCheckOut)
def production_readiness(
    pid: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prod = db.get(InvProduction, pid)
    if not prod:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy lệnh sản xuất")
    items_map = {i.id: i for i in db.scalars(select(InvItem))}
    whs_map = {w.id: w for w in db.scalars(select(InvWarehouse))}
    default_wh_id = next(iter(whs_map.keys()), 1) if whs_map else 1
    ngay = prod.ngay or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    consumes = [ln for ln in prod.lines if ln.chieu == "vao"]
    needed: list[tuple[int, int, float]] = []
    if consumes:
        for ln in consumes:
            needed.append((ln.item_id, ln.warehouse_id, ln.so_luong))
    elif prod.recipe_id:
        rec = db.get(InvRecipe, prod.recipe_id)
        if rec:
            out_qty = sum(l.so_luong for l in prod.lines if l.chieu == "ra") or rec.output_qty or 1.0
            ratio = (out_qty / rec.output_qty) if rec.output_qty else 1.0
            for rl in rec.lines:
                wh_id = rl.warehouse_id or default_wh_id
                needed.append((rl.item_id, wh_id, round(rl.so_luong * ratio, 4)))

    req_by_pair: dict[tuple[int, int], float] = {}
    for item_id, wh_id, qty in needed:
        req_by_pair[(item_id, wh_id)] = req_by_pair.get((item_id, wh_id), 0.0) + qty

    avail_rows = inventory.availability(db, ngay)
    avail_map: dict[tuple[int, int], float] = {
        (r.item_id, r.warehouse_id): r.kha_dung for r in avail_rows
    }

    out_items: list[ShortageItemOut] = []
    for (item_id, wh_id), req_qty in req_by_pair.items():
        it = items_map.get(item_id)
        wh = whs_map.get(wh_id)
        avail = max(0.0, avail_map.get((item_id, wh_id), 0.0))
        if avail < req_qty - 1e-6:
            shortage = round(req_qty - avail, 4)
            is_short = True
            warn = "red" if avail <= 1e-6 else "amber"
        else:
            shortage = 0.0
            is_short = False
            warn = "ok"
        out_items.append(ShortageItemOut(
            item_id=item_id,
            ma_hang=it.ma_hang if it else "",
            ten=it.ten if it else "",
            dvt=it.dvt if it else "",
            warehouse_id=wh_id,
            warehouse_code=wh.code if wh else "",
            required_qty=req_qty,
            available_qty=avail,
            shortage_qty=shortage,
            is_shortage=is_short,
            warning_level=warn,
        ))

    has_shortage = any(x.is_shortage for x in out_items)
    return ShortageCheckOut(
        has_shortage=has_shortage,
        can_produce=not has_shortage,
        items=out_items,
    )


@router.post("/productions", response_model=InvProductionOut)
def production_create(
    body: InvProductionIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prod = InvProduction(
        ngay=body.ngay,
        note=body.note,
        description=body.description,
        recipe_id=body.recipe_id,
        cp_nhan_cong=body.cp_nhan_cong or 0,
        cp_sxc=body.cp_sxc or 0,
        gia_ban_du_kien=body.gia_ban_du_kien or 0,
        lot_number=body.lot_number or "",
        serial_numbers=body.serial_numbers or "",
        mfg_date=body.mfg_date or "",
        exp_date=body.exp_date or "",
    )
    db.add(prod)

    has_consumes = any(ln.chieu == "vao" for ln in body.lines)
    has_outputs = any(ln.chieu == "ra" for ln in body.lines)

    if body.recipe_id and not has_consumes:
        rec = db.get(InvRecipe, body.recipe_id)
        if rec:
            out_qty = sum(l.so_luong for l in body.lines if l.chieu == "ra")
            if out_qty <= 0:
                out_qty = body.output_qty or rec.output_qty or 1.0

            if not has_outputs:
                wh_out = body.warehouse_id or (rec.lines[0].warehouse_id if rec.lines else 1)
                db.add(InvProductionLine(
                    production=prod,
                    chieu="ra",
                    item_id=rec.output_item_id,
                    warehouse_id=wh_out,
                    so_luong=out_qty,
                    don_gia_tam=0,
                    lot_number=body.lot_number or "",
                    serial_numbers=body.serial_numbers or "",
                    note="",
                ))
            else:
                for ln in body.lines:
                    if ln.chieu == "ra":
                        db.add(InvProductionLine(
                            production=prod,
                            chieu="ra",
                            item_id=ln.item_id,
                            warehouse_id=ln.warehouse_id,
                            so_luong=ln.so_luong,
                            don_gia_tam=ln.don_gia_tam or 0,
                            lot_number=ln.lot_number or body.lot_number or "",
                            serial_numbers=ln.serial_numbers or body.serial_numbers or "",
                            note=ln.note or "",
                            orig_item_id=ln.orig_item_id,
                        ))

            ratio = (out_qty / rec.output_qty) if rec.output_qty else 1.0
            for rl in rec.lines:
                db.add(InvProductionLine(
                    production=prod,
                    chieu="vao",
                    item_id=rl.item_id,
                    warehouse_id=rl.warehouse_id,
                    so_luong=round(rl.so_luong * ratio, 4),
                    don_gia_tam=0,
                    lot_number="",
                    serial_numbers="",
                    note="",
                    orig_item_id=None,
                ))
    else:
        for ln in body.lines:
            if ln.chieu not in ("vao", "ra"):
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "chieu phải là 'vao' hoặc 'ra'")
            db.add(InvProductionLine(
                production=prod,
                chieu=ln.chieu,
                item_id=ln.item_id,
                warehouse_id=ln.warehouse_id,
                so_luong=ln.so_luong,
                don_gia_tam=ln.don_gia_tam or 0,
                lot_number=ln.lot_number or (body.lot_number if ln.chieu == "ra" else ""),
                serial_numbers=ln.serial_numbers or (body.serial_numbers if ln.chieu == "ra" else ""),
                note=ln.note or "",
                orig_item_id=ln.orig_item_id,
            ))

    db.commit()
    db.refresh(prod)
    _audit(db, user, "inv_production_create", f"LSX #{prod.id}", body.ngay)
    return _prod_out(db, prod)


@router.get("/productions", response_model=list[InvProductionOut])
def production_list(
    status_f: str = "",
    tu: str = "",
    den: str = "",
    limit: int = 100,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    stmt = select(InvProduction)
    if status_f:
        stmt = stmt.where(InvProduction.status == status_f)
    if tu:
        stmt = stmt.where(InvProduction.ngay >= tu)
    if den:
        stmt = stmt.where(InvProduction.ngay <= den)
    stmt = stmt.order_by(InvProduction.id.desc()).limit(min(limit, 500))
    return [_prod_out(db, p) for p in db.scalars(stmt)]


@router.get("/productions/{pid}", response_model=InvProductionOut)
def production_get(
    pid: int,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prod = db.get(InvProduction, pid)
    if not prod:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy lệnh sản xuất")
    return _prod_out(db, prod)


@router.get("/productions/export-xlsx")
def production_export_xlsx(
    tu: str = "",
    den: str = "",
    status_f: str = "",
    ids: str = "",
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    stmt = _export_scope(select(InvProduction), InvProduction, ids, tu, den, status_f)
    stmt = stmt.order_by(InvProduction.ngay, InvProduction.id)
    items = {i.id: i for i in db.scalars(select(InvItem))}
    whs = {w.id: w for w in db.scalars(select(InvWarehouse))}
    moves = {
        (m.ref_id, m.ref_line_id): m
        for m in db.scalars(select(InvMove).where(InvMove.ref_type == "production"))
    }
    lsx_rows, dong_rows = [], []
    for prod in db.scalars(stmt):
        out_line = next((l for l in prod.lines if l.chieu == "ra"), None)
        it_out = items.get(out_line.item_id) if out_line else None
        lsx_rows.append([
            prod.so_ct, prod.ngay, it_out.ten if it_out else "",
            prod.tong_gia_thanh, prod.cp_nhan_cong, prod.cp_sxc,
            _STATUS_VI.get(prod.status, prod.status),
        ])
        for ln in sorted(prod.lines, key=lambda x: (x.chieu != "vao", x.id)):
            it = items.get(ln.item_id)
            wh = whs.get(ln.warehouse_id)
            mv = moves.get((prod.id, ln.id))
            dong_rows.append([
                prod.so_ct, ln.chieu, it.ma_hang if it else "", it.ten if it else "",
                wh.code if wh else "", ln.so_luong, mv.gia_tri if mv else 0,
            ])
    sheets = [
        ("Lệnh SX", [
            "Số CT", "Ngày", "Thành phẩm", "Tổng giá thành", "CP NC", "CP SXC", "Trạng thái",
        ], lsx_rows),
        ("Dòng", ["Số CT", "Chiều", "Mã hàng", "Tên", "Kho", "SL", "Giá trị"], dong_rows),
    ]
    return inv_export.xlsx_response(sheets, "lenh-san-xuat.xlsx")


@router.patch("/productions/{pid}", response_model=InvProductionOut)
def production_update(
    pid: int,
    body: InvProductionIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prod = db.get(InvProduction, pid)
    if not prod:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy lệnh sản xuất")
    if prod.status != "draft":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chỉ sửa được bản nháp")
    prod.ngay = body.ngay
    prod.note = body.note
    prod.description = body.description
    prod.recipe_id = body.recipe_id
    prod.cp_nhan_cong = body.cp_nhan_cong or 0
    prod.cp_sxc = body.cp_sxc or 0
    prod.gia_ban_du_kien = body.gia_ban_du_kien or 0
    prod.lot_number = body.lot_number or ""
    prod.serial_numbers = body.serial_numbers or ""
    prod.mfg_date = body.mfg_date or ""
    prod.exp_date = body.exp_date or ""
    for ln in list(prod.lines):
        db.delete(ln)
    for ln in body.lines:
        db.add(InvProductionLine(
            production=prod, chieu=ln.chieu, item_id=ln.item_id,
            warehouse_id=ln.warehouse_id, so_luong=ln.so_luong,
            don_gia_tam=ln.don_gia_tam or 0,
            lot_number=ln.lot_number or (body.lot_number if ln.chieu == "ra" else ""),
            serial_numbers=ln.serial_numbers or (body.serial_numbers if ln.chieu == "ra" else ""),
            note=ln.note or "", orig_item_id=ln.orig_item_id,
        ))
    db.commit()
    db.refresh(prod)
    return _prod_out(db, prod)


@router.delete("/productions/{pid}")
def production_delete(
    pid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    prod = db.get(InvProduction, pid)
    if not prod:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy lệnh sản xuất")
    if prod.status == "posted":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Lệnh đã ghi sổ — hủy ghi sổ trước")
    db.delete(prod)
    db.commit()
    _audit(db, user, "inv_production_delete", f"LSX #{pid}")
    return {"ok": True}


@router.post("/productions/{pid}/post", response_model=InvProductionOut)
def production_post(
    pid: int,
    body: PostOverrideIn | None = Body(default=None),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    prod = db.get(InvProduction, pid)
    if not prod:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy lệnh sản xuất")
    override = (body.override_reason or "").strip() if body else ""
    try:
        inventory.post_production(db, prod, override_reason=override or None)
    except PostConflictError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    except PostError as e:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except NegativeStockError as e:
        db.rollback()
        raise _neg(e)
    if override:
        _audit(db, user, "inv_production_post_override", f"LSX #{pid}", f"ÂM KHO: {override[:180]}")
    else:
        _audit(db, user, "inv_production_post", f"LSX #{pid}", prod.ngay)
    return _prod_out(db, prod)


@router.post("/productions/{pid}/void", response_model=InvProductionOut)
def production_void(
    pid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    prod = db.get(InvProduction, pid)
    if not prod:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy lệnh sản xuất")
    try:
        inventory.unpost_production(db, prod)
    except PostConflictError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    except PostError as e:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except NegativeStockError as e:
        db.rollback()
        raise _neg(e)
    _audit(db, user, "inv_production_void", f"LSX #{pid}")
    return _prod_out(db, prod)


@router.get("/traceability", response_model=TraceabilityResponseOut)
def inventory_traceability(
    batch_no: str = "",
    serial_no: str = "",
    item_id: int | None = None,
    production_id: int | None = None,
    tu: str = "",
    den: str = "",
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    items_map = {i.id: i for i in db.scalars(select(InvItem))}
    whs_map = {w.id: w for w in db.scalars(select(InvWarehouse))}

    stmt = select(InvProduction)
    if production_id:
        stmt = stmt.where(InvProduction.id == production_id)
    if tu:
        stmt = stmt.where(InvProduction.ngay >= tu)
    if den:
        stmt = stmt.where(InvProduction.ngay <= den)
    prods = list(db.scalars(stmt.order_by(InvProduction.id.desc())))

    records: list[TraceabilityRecordOut] = []
    b_clean = (batch_no or "").strip()
    s_clean = (serial_no or "").strip()

    for p in prods:
        out_lines = [ln for ln in p.lines if ln.chieu == "ra"]
        in_lines = [ln for ln in p.lines if ln.chieu == "vao"]

        match = True
        if b_clean:
            p_lot = getattr(p, "lot_number", "") or ""
            line_lots = [getattr(ln, "lot_number", "") or "" for ln in p.lines]
            if b_clean.lower() not in p_lot.lower() and not any(b_clean.lower() in l.lower() for l in line_lots):
                match = False

        if s_clean and match:
            p_serials = _parse_serials(getattr(p, "serial_numbers", "") or "")
            line_serials = []
            for ln in p.lines:
                line_serials.extend(_parse_serials(getattr(ln, "serial_numbers", "") or ""))
            all_serials = p_serials + line_serials
            if not any(s_clean.lower() in x.lower() for x in all_serials):
                match = False

        if item_id and match:
            if not any(ln.item_id == item_id for ln in p.lines):
                match = False

        if not match:
            continue

        first_out = out_lines[0] if out_lines else None
        it_out = items_map.get(first_out.item_id) if first_out else None
        wh_out = whs_map.get(first_out.warehouse_id) if first_out else None
        out_obj = None
        if first_out and it_out:
            out_obj = TraceabilityOutputItemOut(
                id=it_out.id,
                ma_hang=it_out.ma_hang,
                ten=it_out.ten,
                dvt=it_out.dvt,
                qty=sum(ln.so_luong for ln in out_lines if ln.item_id == it_out.id),
                warehouse_id=first_out.warehouse_id,
                warehouse_code=wh_out.code if wh_out else "",
            )

        consumed_list: list[TraceabilityConsumedMaterialOut] = []
        for ln in in_lines:
            it = items_map.get(ln.item_id)
            wh = whs_map.get(ln.warehouse_id)
            ln_lot = getattr(ln, "lot_number", "") or ""
            consumed_list.append(TraceabilityConsumedMaterialOut(
                item_id=ln.item_id,
                ma_hang=it.ma_hang if it else "",
                ten=it.ten if it else "",
                dvt=it.dvt if it else "",
                so_luong=ln.so_luong,
                lot_number=ln_lot,
                batch_no=ln_lot,
                serial_numbers=_parse_serials(getattr(ln, "serial_numbers", "") or ""),
                warehouse_id=ln.warehouse_id,
                warehouse_code=wh.code if wh else "",
            ))

        p_lot = getattr(p, "lot_number", "") or ""
        records.append(TraceabilityRecordOut(
            production_id=p.id,
            so_ct=p.so_ct,
            ngay=p.ngay,
            status=p.status,
            batch_no=p_lot,
            lot_number=p_lot,
            serial_numbers=_parse_serials(getattr(p, "serial_numbers", "") or ""),
            mfg_date=getattr(p, "mfg_date", "") or "",
            exp_date=getattr(p, "exp_date", "") or "",
            output_item=out_obj,
            consumed_materials=consumed_list,
        ))

    return TraceabilityResponseOut(records=records)


# ---------------------------------------------------------------------------
# Cong thuc san xuat
# ---------------------------------------------------------------------------
def _recipe_out(
    db: Session, r: InvRecipe, snap: dict[int, list[float]] | None = None
) -> InvRecipeOut:
    items = {i.id: i for i in db.scalars(select(InvItem))}
    out_item = items.get(r.output_item_id)
    # Don gia binh quan hien tai (giong _prod_out) de uoc tinh gia thanh cong thuc
    if snap is None:
        snap = {}
        for row in inventory.stock_snapshot(db):
            a = snap.setdefault(row.item_id, [0.0, 0.0])
            a[0] += row.ton
            a[1] += row.gia_tri
    lines = []
    tong_gia_tri = 0.0
    thieu_gia = False
    for ln in r.lines:
        a = snap.get(ln.item_id, [0.0, 0.0])
        don_gia_bq = (a[1] / a[0]) if a[0] > inventory.EPS else 0.0
        gia_tri = round(ln.so_luong * don_gia_bq)
        tong_gia_tri += gia_tri
        if don_gia_bq == 0:
            thieu_gia = True
        lines.append({
            "item_id": ln.item_id,
            "ma_hang": items[ln.item_id].ma_hang if ln.item_id in items else "",
            "ten": items[ln.item_id].ten if ln.item_id in items else "",
            "dvt": items[ln.item_id].dvt if ln.item_id in items else "",
            "warehouse_id": ln.warehouse_id,
            "so_luong": ln.so_luong,
            "don_gia_bq": round(don_gia_bq, 2),
            "gia_tri": gia_tri,
        })
    return InvRecipeOut(
        id=r.id, name=r.name, output_item_id=r.output_item_id,
        output_ma_hang=out_item.ma_hang if out_item else "",
        output_ten=out_item.ten if out_item else "", output_qty=r.output_qty,
        description=r.description or "",
        tong_gia_tri=tong_gia_tri,
        gia_thanh_dv=round(tong_gia_tri / r.output_qty) if r.output_qty else 0,
        thieu_gia=thieu_gia,
        lines=lines,
    )


@router.get("/recipes", response_model=list[InvRecipeOut])
def recipe_list(
    user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    # Tinh snapshot ton kho 1 lan roi tai dung cho moi cong thuc (tranh O(N x snapshot))
    snap: dict[int, list[float]] = {}
    for row in inventory.stock_snapshot(db):
        a = snap.setdefault(row.item_id, [0.0, 0.0])
        a[0] += row.ton
        a[1] += row.gia_tri
    return [
        _recipe_out(db, r, snap)
        for r in db.scalars(select(InvRecipe).order_by(InvRecipe.name))
    ]


@router.post("/recipes", response_model=InvRecipeOut)
def recipe_create(
    body: InvRecipeIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    r = InvRecipe(
        name=body.name, output_item_id=body.output_item_id,
        output_qty=body.output_qty, description=body.description,
    )
    db.add(r)
    for ln in body.lines:
        db.add(InvRecipeLine(
            recipe=r, item_id=ln.item_id, warehouse_id=ln.warehouse_id, so_luong=ln.so_luong,
        ))
    db.commit()
    db.refresh(r)
    _audit(db, user, "inv_recipe_create", body.name)
    return _recipe_out(db, r)


@router.patch("/recipes/{rid}", response_model=InvRecipeOut)
def recipe_update(
    rid: int,
    body: InvRecipeIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    r = db.get(InvRecipe, rid)
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy công thức")
    r.name = body.name
    r.output_item_id = body.output_item_id
    r.output_qty = body.output_qty
    r.description = body.description
    for ln in list(r.lines):
        db.delete(ln)
    for ln in body.lines:
        db.add(InvRecipeLine(
            recipe=r, item_id=ln.item_id, warehouse_id=ln.warehouse_id, so_luong=ln.so_luong,
        ))
    db.commit()
    db.refresh(r)
    _audit(db, user, "inv_recipe_update", body.name)
    return _recipe_out(db, r)


@router.delete("/recipes/{rid}")
def recipe_delete(
    rid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    r = db.get(InvRecipe, rid)
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy công thức")
    db.delete(r)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# AI sinh mo ta NVL + tien ich gia von
# ---------------------------------------------------------------------------
def _ai_describe(settings: Settings, output_ten, output_dvt, output_qty, lines) -> str:
    """Goi AI sinh mo ta; chuyen doi loi AI thanh HTTP 400/502."""
    try:
        return ai.describe_bom(settings, output_ten, lines, output_qty, output_dvt)
    except ai.AINotConfigured as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except ai.AIError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"AI lỗi: {e}")


@router.post("/describe-bom")
def describe_bom_adhoc(
    body: DescribeBomIn,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    """Sinh mo ta tu danh sach NVL truyen truc tiep (form chua luu). Khong luu DB."""
    lines = [
        {"ten": ln.ten, "so_luong": ln.so_luong, "dvt": ln.dvt} for ln in body.lines
    ]
    text = _ai_describe(settings, body.output_ten, body.output_dvt, body.output_qty, lines)
    return {"description": text}


@router.post("/recipes/{rid}/describe", response_model=InvRecipeOut)
def recipe_describe(
    rid: int,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    r = db.get(InvRecipe, rid)
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy công thức")
    items = {i.id: i for i in db.scalars(select(InvItem))}
    out_item = items.get(r.output_item_id)
    lines = [
        {
            "ten": items[ln.item_id].ten if ln.item_id in items else "",
            "so_luong": ln.so_luong,
            "dvt": items[ln.item_id].dvt if ln.item_id in items else "",
        }
        for ln in r.lines
    ]
    text = _ai_describe(
        settings, out_item.ten if out_item else "",
        out_item.dvt if out_item else "", r.output_qty, lines,
    )
    r.description = text[:500]
    db.commit()
    db.refresh(r)
    _audit(db, user, "inv_recipe_describe", r.name)
    return _recipe_out(db, r)


@router.post("/productions/{pid}/describe", response_model=InvProductionOut)
def production_describe(
    pid: int,
    user: CurrentUser = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
):
    prod = db.get(InvProduction, pid)
    if not prod:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy lệnh sản xuất")
    items = {i.id: i for i in db.scalars(select(InvItem))}
    outs = [ln for ln in prod.lines if ln.chieu == "ra"]
    out_item = items.get(outs[0].item_id) if outs else None
    out_qty = sum(ln.so_luong for ln in outs) or 1
    lines = [
        {
            "ten": items[ln.item_id].ten if ln.item_id in items else "",
            "so_luong": ln.so_luong,
            "dvt": items[ln.item_id].dvt if ln.item_id in items else "",
        }
        for ln in prod.lines if ln.chieu == "vao"
    ]
    text = _ai_describe(
        settings, out_item.ten if out_item else "",
        out_item.dvt if out_item else "", out_qty, lines,
    )
    prod.description = text[:500]
    db.commit()
    db.refresh(prod)
    _audit(db, user, "inv_production_describe", f"LSX #{pid}")
    return _prod_out(db, prod)


@router.post("/recalc-cost")
def recalc_cost(
    user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    """Tinh lai gia xuat kho (replay) cho toan bo cap (mat hang, kho).

    Gan lai don_gia/gia_tri cac dong xuat theo binh quan gia quyen hien hanh —
    khac phuc phieu treo don gia. Bao am kho neu co (rollback + 400).
    """
    pairs = {(m.item_id, m.warehouse_id) for m in db.scalars(select(InvMove))}
    try:
        inventory.validate_pairs(db, pairs)
    except NegativeStockError as e:
        db.rollback()
        raise _neg(e)
    db.commit()
    _audit(db, user, "inv_recalc_cost", f"{len(pairs)} cặp")
    return {"ok": True, "pairs": len(pairs)}


@router.get("/hanging-value")
def hanging_value(
    user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    """Liet ke mat hang co gia tri treo: SL>0 nhung gia tri=0, hoac nguoc lai."""
    items = {i.id: i for i in db.scalars(select(InvItem))}
    whs = {w.id: w for w in db.scalars(select(InvWarehouse))}
    rows = []
    for r in inventory.stock_snapshot(db):
        ton, gt = r.ton, r.gia_tri
        treo = (ton > inventory.EPS and abs(gt) < 1) or (abs(ton) <= inventory.EPS and abs(gt) >= 1)
        if not treo:
            continue
        it = items.get(r.item_id)
        wh = whs.get(r.warehouse_id)
        rows.append({
            "item_id": r.item_id,
            "ma_hang": it.ma_hang if it else "",
            "ten": it.ten if it else "",
            "warehouse_code": wh.code if wh else "",
            "ton": round(ton, 4),
            "gia_tri": round(gt, 2),
        })
    return {"rows": rows}


# ---------------------------------------------------------------------------
# To khai nhap khau (customs): parse Excel VNACCS 7N + PDF giay nop thue -> gia von
# ---------------------------------------------------------------------------
def _customs_default_wh(ma_loai_hinh: str, wh_map: dict[str, InvWarehouse]) -> InvWarehouse | None:
    """A12 (nhap gia cong/SXXK NVL) -> kho NVL; con lai (A11 kinh doanh...) -> kho HH."""
    code = "NVL" if ma_loai_hinh == "A12" else "HH"
    return wh_map.get(code)


def _customs_out(db: Session, decl: InvCustomsDecl) -> InvCustomsDeclOut:
    items = {i.id: i for i in db.scalars(select(InvItem))}
    whs = {w.id: w for w in db.scalars(select(InvWarehouse))}
    all_items = [i for i in items.values() if i.active]

    lines = []
    for ln in sorted(decl.lines, key=lambda x: (x.stt, x.id)):
        it = items.get(ln.item_id) if ln.item_id else None
        wh = whs.get(ln.warehouse_id) if ln.warehouse_id else None
        sugg = []
        if not ln.item_id:
            _m, _k, cands = inv_import.match_suggestions(all_items, ln.mo_ta)
            sugg = [
                {
                    "item_id": c.id, "ma_hang": c.ma_hang, "ten": c.ten, "dvt": c.dvt,
                    "score": round(r, 2),
                    "reason": "Trùng 100%" if r >= 0.99 else f"Giống {round(r * 100)}%",
                }
                for c, r in cands
            ]
        lines.append(InvCustomsLineOut(
            id=ln.id, stt=ln.stt, ma_hs=ln.ma_hs, mo_ta=ln.mo_ta,
            so_luong=ln.so_luong, dvt=ln.dvt, don_gia_nt=ln.don_gia_nt,
            tri_gia_nt=ln.tri_gia_nt, tri_gia_tinh_thue=ln.tri_gia_tinh_thue,
            thue_suat_nk=ln.thue_suat_nk, tien_thue_nk=ln.tien_thue_nk,
            thue_suat_vat=ln.thue_suat_vat, tien_thue_vat=ln.tien_thue_vat,
            item_id=ln.item_id, item_ma_hang=it.ma_hang if it else "",
            item_ten=it.ten if it else "", warehouse_id=ln.warehouse_id,
            warehouse_code=wh.code if wh else "", match_kind=ln.match_kind,
            gia_von=ln.gia_von, suggestions=sugg,
        ))
    costs = [
        InvCustomsCostOut(
            id=c.id, loai=c.loai, ten=c.ten, so_tien=c.so_tien, ghi_chu=c.ghi_chu,
            doc_url=f"/api/inv/customs/costs/{c.id}/file" if c.doc_id else "",
        )
        for c in sorted(decl.costs, key=lambda x: x.id)
    ]
    return InvCustomsDeclOut(
        id=decl.id, so_to_khai=decl.so_to_khai, ngay_dang_ky=decl.ngay_dang_ky,
        ma_loai_hinh=decl.ma_loai_hinh, phan_luong=decl.phan_luong,
        co_quan_hq=decl.co_quan_hq, nguoi_xk=decl.nguoi_xk, nuoc_xk=decl.nuoc_xk,
        so_van_don=decl.so_van_don, so_hoa_don=decl.so_hoa_don,
        ngay_hoa_don=decl.ngay_hoa_don, phuong_thuc_tt=decl.phuong_thuc_tt,
        incoterm=decl.incoterm, nguyen_te=decl.nguyen_te,
        tri_gia_nt=decl.tri_gia_nt, phi_ship_nt=decl.phi_ship_nt, ti_gia=decl.ti_gia,
        tri_gia_tinh_thue=decl.tri_gia_tinh_thue, tong_thue_nk=decl.tong_thue_nk,
        tong_thue_vat=decl.tong_thue_vat, status=decl.status, note=decl.note,
        created_at=decl.created_at.isoformat() if decl.created_at else "",
        doc_url=f"/api/inv/customs/{decl.id}/file" if decl.doc_id else "",
        tong_costs=sum(c.so_tien for c in decl.costs),
        lines=lines, costs=costs,
    )


def _import_one_customs_file(db: Session, user: CurrentUser, name: str, content: bytes) -> dict:
    """Parse 1 file Excel to khai VNACCS 7N -> tao draft (chong trung theo so to khai)."""
    try:
        data = customs.parse_customs_xlsx(content)
    except ValueError as e:
        return {"filename": name, "ok": False, "error": str(e)}
    except Exception as e:  # noqa: BLE001
        return {"filename": name, "ok": False, "error": f"Không đọc được file: {e}"}

    existing = db.scalars(
        select(InvCustomsDecl).where(InvCustomsDecl.so_to_khai == data["so_to_khai"])
    ).first()
    if existing is not None:
        return {
            "filename": name, "ok": False,
            "error": f"Tờ khai {data['so_to_khai']} đã tồn tại (#{existing.id}) — coi chừng import trùng",
        }

    doc_id = storage.save_upload(content, suffix=".xlsx")
    decl = InvCustomsDecl(
        so_to_khai=data["so_to_khai"], ngay_dang_ky=data["ngay_dang_ky"],
        ma_loai_hinh=data["ma_loai_hinh"], phan_luong=data["phan_luong"],
        co_quan_hq=data["co_quan_hq"], nguoi_xk=data["nguoi_xk"], nuoc_xk=data["nuoc_xk"],
        so_van_don=data["so_van_don"], so_hoa_don=data["so_hoa_don"],
        ngay_hoa_don=data["ngay_hoa_don"], phuong_thuc_tt=data["phuong_thuc_tt"],
        incoterm=data["incoterm"], nguyen_te=data["nguyen_te"],
        tri_gia_nt=data["tri_gia_nt"], phi_ship_nt=data["phi_ship_nt"], ti_gia=data["ti_gia"],
        tri_gia_tinh_thue=data["tri_gia_tinh_thue"], tong_thue_nk=data["tong_thue_nk"],
        tong_thue_vat=data["tong_thue_vat"], doc_id=doc_id, doc_suffix=".xlsx",
    )
    db.add(decl)

    all_items = list(db.scalars(select(InvItem).where(InvItem.active.is_(True))))
    wh_map = inventory.get_warehouse_map(db)
    wh = _customs_default_wh(decl.ma_loai_hinh, wh_map)
    for ln in data["lines"]:
        matched, kind, _sugg = inv_import.match_suggestions(all_items, ln["mo_ta"])
        db.add(InvCustomsLine(
            decl=decl, stt=ln["stt"], ma_hs=ln["ma_hs"], mo_ta=ln["mo_ta"],
            so_luong=ln["so_luong"], dvt=ln["dvt"], don_gia_nt=ln["don_gia_nt"],
            tri_gia_nt=ln["tri_gia_nt"], tri_gia_tinh_thue=ln["tri_gia_tinh_thue"],
            thue_suat_nk=ln["thue_suat_nk"], tien_thue_nk=ln["tien_thue_nk"],
            thue_suat_vat=ln["thue_suat_vat"], tien_thue_vat=ln["tien_thue_vat"],
            item_id=matched.id if matched else None,
            warehouse_id=wh.id if wh else None, match_kind=kind,
        ))
    db.commit()
    db.refresh(decl)
    _audit(db, user, "inv_customs_upload", name, f"TK #{decl.id} · {decl.so_to_khai}")
    return {"filename": name, "ok": True, "customs_id": decl.id, "so_to_khai": decl.so_to_khai}


@router.post("/customs/upload")
async def customs_upload(
    files: list[UploadFile] = File(...),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Upload nhieu file Excel to khai VNACCS 7N. Moi file -> 1 draft (hoac loi rieng)."""
    results = []
    for f in files:
        name = f.filename or "file"
        content = await read_upload_limited(f, max_bytes=25 * 1024 * 1024)
        results.append(_import_one_customs_file(db, user, name, content))
    return {"results": results}


@router.get("/customs", response_model=list[InvCustomsDeclOut])
def customs_list(
    status_f: str = "",
    tu: str = "",
    den: str = "",
    limit: int = 100,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    stmt = select(InvCustomsDecl)
    if status_f:
        stmt = stmt.where(InvCustomsDecl.status == status_f)
    if tu:
        stmt = stmt.where(InvCustomsDecl.ngay_dang_ky >= tu)
    if den:
        stmt = stmt.where(InvCustomsDecl.ngay_dang_ky <= den)
    stmt = stmt.order_by(InvCustomsDecl.id.desc()).limit(min(limit, 500))
    return [_customs_out(db, d) for d in db.scalars(stmt)]


@router.get("/customs/{cid}", response_model=InvCustomsDeclOut)
def customs_get(
    cid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    decl = db.get(InvCustomsDecl, cid)
    if not decl:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tờ khai")
    return _customs_out(db, decl)


@router.get("/customs/{cid}/file")
def customs_file(
    cid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    decl = db.get(InvCustomsDecl, cid)
    if not decl or not decl.doc_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tờ khai không có file gốc")
    data = storage.read_doc(decl.doc_id, suffix=decl.doc_suffix or ".xlsx")
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.patch("/customs/{cid}", response_model=InvCustomsDeclOut)
def customs_update(
    cid: int,
    body: InvCustomsUpdate,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Sua ban nhap: note + tung dong (item/kho/SL) + thay toan bo chi phi THU CONG
    (khong file — chi phi co file dinh kem qua /attach van giu nguyen)."""
    decl = db.get(InvCustomsDecl, cid)
    if not decl:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tờ khai")
    if decl.status != "draft":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chỉ sửa được bản nháp (hủy ghi sổ trước)")
    if body.note is not None:
        decl.note = body.note
    if body.lines is not None:
        by_id = {ln.id: ln for ln in decl.lines}
        for src in body.lines:
            ln = by_id.get(src.id)
            if ln is None:
                continue
            if src.item_id is not None:
                ln.item_id = src.item_id
                ln.match_kind = "manual"
            if src.warehouse_id is not None:
                ln.warehouse_id = src.warehouse_id
            if src.so_luong is not None:
                ln.so_luong = src.so_luong
    if body.costs is not None:
        for c in list(decl.costs):
            if not c.doc_id:  # chi phi co file (tu /attach) khong bi dong nay dung toi
                db.delete(c)
        for c in body.costs:
            db.add(InvCustomsCost(
                decl=decl, loai=c.loai, ten=c.ten, so_tien=c.so_tien, ghi_chu=c.ghi_chu,
            ))
    db.commit()
    db.refresh(decl)
    return _customs_out(db, decl)


@router.delete("/customs/{cid}")
def customs_delete(
    cid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    decl = db.get(InvCustomsDecl, cid)
    if not decl:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tờ khai")
    if decl.status == "posted":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Tờ khai đã ghi sổ — hủy ghi sổ trước khi xóa")
    db.delete(decl)
    db.commit()
    _audit(db, user, "inv_customs_delete", f"TK #{cid}")
    return {"ok": True}


@router.post("/customs/{cid}/post", response_model=InvCustomsDeclOut)
def customs_post(
    cid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    decl = db.get(InvCustomsDecl, cid)
    if not decl:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tờ khai")
    try:
        inventory.post_customs(db, decl)
    except PostConflictError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    except PostError as e:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except NegativeStockError as e:
        db.rollback()
        raise _neg(e)
    _audit(db, user, "inv_customs_post", f"TK #{cid}", f"{decl.so_to_khai} · {decl.ngay_dang_ky}")
    return _customs_out(db, decl)


@router.post("/customs/{cid}/void", response_model=InvCustomsDeclOut)
def customs_void(
    cid: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    decl = db.get(InvCustomsDecl, cid)
    if not decl:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tờ khai")
    try:
        inventory.unpost_customs(db, decl)
    except PostConflictError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    except PostError as e:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except NegativeStockError as e:
        db.rollback()
        raise _neg(e)
    _audit(db, user, "inv_customs_void", f"TK #{cid}")
    return _customs_out(db, decl)


@router.post("/customs/{cid}/attach")
async def customs_attach(
    cid: int,
    file: UploadFile = File(...),
    loai_goi_y: str = Form(""),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_session),
):
    """Dinh kem giay nop tien thue (C1-02/NS) hoac dien MT103 vao to khai.

    Giay nop tien: tu nhan dien khoan VAT (chi ghi nhan, KHONG tao cost — da nam
    trong tri_gia_tinh_thue tren to khai) vs khoan khac (le phi/TTDB -> tao
    InvCustomsCost, se duoc PHAN BO vao gia von khi ghi so).
    Khong phai giay nop tien -> thu doc nhu dien MT103 (chuyen tien quoc te) ->
    tra ve goi y + tao san 1 dong chi phi phi ngan hang (so_tien=0, sua tay).
    Khong khop ca 2 dinh dang -> 400.
    """
    decl = db.get(InvCustomsDecl, cid)
    if not decl:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tờ khai")
    content = await read_upload_limited(file, max_bytes=25 * 1024 * 1024)

    try:
        parsed = customs.parse_giay_nop_tien(content)
    except ValueError:
        parsed = None

    if parsed is not None:
        prefix = parsed["so_to_khai_prefix"]
        if prefix and not decl.so_to_khai.startswith(prefix):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Số tờ khai trên giấy nộp tiền ({prefix}) không khớp tờ khai này ({decl.so_to_khai})",
            )
        doc_id = storage.save_upload(content, suffix=".pdf")
        vat_paid = []
        for kn in parsed["khoan_nop"]:
            if kn["phan_loai"] == "vat":
                vat_paid.append(kn)
                continue
            loai = loai_goi_y or ("le_phi_hq" if kn["phan_loai"] == "le_phi" else kn["phan_loai"])
            db.add(InvCustomsCost(
                decl=decl, loai=loai, ten=kn["noi_dung"][:255] or "Khoản nộp hải quan",
                so_tien=kn["so_tien"], doc_id=doc_id, doc_suffix=".pdf",
                ghi_chu=f"Mã NDKT {kn['ma_ndkt']}",
            ))
        db.commit()
        db.refresh(decl)
        _audit(db, user, "inv_customs_attach", file.filename or "", f"TK #{cid} · giấy nộp tiền")
        return {
            "decl": _customs_out(db, decl),
            "parse_info": {"kind": "giay_nop_tien", "khoan_nop": parsed["khoan_nop"], "vat_paid": vat_paid},
        }

    try:
        mt = customs.parse_mt103(content)
    except ValueError:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Không nhận diện được file — chỉ nhận giấy nộp tiền NSNN (C1-02/NS) hoặc điện MT103",
        )
    doc_id = storage.save_upload(content, suffix=".pdf")
    db.add(InvCustomsCost(
        decl=decl, loai=loai_goi_y or "phi_ngan_hang", ten="Phí ngân hàng (chuyển tiền quốc tế)",
        so_tien=0.0, doc_id=doc_id, doc_suffix=".pdf", ghi_chu=mt.get("remittance", ""),
    ))
    db.commit()
    db.refresh(decl)
    _audit(db, user, "inv_customs_attach", file.filename or "", f"TK #{cid} · MT103")
    return {"decl": _customs_out(db, decl), "parse_info": {"kind": "mt103", "mt103": mt}}


@router.get("/customs/costs/{cost_id}/file")
def customs_cost_file(
    cost_id: int, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_session)
):
    cost = db.get(InvCustomsCost, cost_id)
    if not cost or not cost.doc_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chi phí không có file gốc")
    data = storage.read_doc(cost.doc_id, suffix=cost.doc_suffix or ".pdf")
    return Response(content=data, media_type="application/pdf")
