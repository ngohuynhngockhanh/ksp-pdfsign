"""Full-text OCR indexing (SQLite FTS5), 3-way document linking, audit flags, and coverage engine."""
from __future__ import annotations

import logging
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from . import storage
from .db import (
    Customer,
    Document,
    DocumentAuditFlag,
    DocumentLink,
    DocumentOcrPage,
    IhoadonInvoice,
    InvCustomsDecl,
    InvPurchase,
    Order,
)
from .doc_taxonomy import CANONICAL_DOC_TYPES, DOC_TYPE_LABELS, doc_type_label, fold_vi, normalize_doc_type

logger = logging.getLogger("ksp.doc_index")

VALID_LINK_TARGETS = frozenset(
    {"purchase_invoice", "ihoadon_invoice", "customs_decl", "order", "customer", "document"}
)
VALID_LINK_ROLES = frozenset(
    {"supports", "contract_of", "bbbg_of", "cq_co_of", "duplicate_of", "supersedes", "supplement_of", "related"}
)
VALID_FLAG_SEVERITIES = frozenset({"info", "warn", "block"})
VALID_FLAG_STATUSES = frozenset({"open", "waived", "resolved"})

_DOC_NUMBER_RE = re.compile(
    r"\b([A-Z]{2,6}-\d{3,10}(?:[-/][A-Z0-9]{1,8})*|\d{2,8}/\d{4}/[A-Z0-9\- ]{2,20}|S\d{6,12}|VN\d{2}/\d{4,8}/[A-Z0-9]+|PI-\d{6,}[A-Z0-9-]*|CI-\d{6,}[A-Z0-9-]*|QT-\d{8}-\d{4}|BG-\d{8}-\d{4}|HDB-\d{4}-\d{4}(?:/[A-Z0-9-]+)?)\b",
    re.IGNORECASE,
)
_MST_RE = re.compile(r"\b(\d{10}(?:-\d{3})?)\b")
_FTS_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_fts_table(db: Session) -> None:
    """Create SQLite FTS5 virtual table for full-text vault search if missing."""
    db.execute(
        text(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
                document_id UNINDEXED,
                filename,
                doc_type,
                doc_number,
                partner_name,
                partner_mst,
                summary_text,
                full_ocr_text,
                search_folded,
                tokenize = 'unicode61 remove_diacritics 2'
            )
            """
        )
    )
    db.commit()


def extract_embedded_pdf_text(doc_id_file: str, *, max_pages: int = 30, timeout: float = 12.0) -> list[dict[str, Any]]:
    """Extract embedded text layer per page from a PDF using pdftotext (returns [] for pure image PDFs)."""
    pdf_path: Path | None = None
    try:
        found = storage.find_doc_path(doc_id_file)
        if found is None:
            return []
        pdf_path = found[0] if isinstance(found, tuple) else Path(found)
        if not pdf_path.is_file() or pdf_path.suffix.lower() != ".pdf":
            return []
        proc = subprocess.run(
            ["pdftotext", "-l", str(max(1, min(max_pages, 100))), "-enc", "UTF-8", str(pdf_path), "-"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return []
        raw_pages = proc.stdout.split("\x0c")
        pages: list[dict[str, Any]] = []
        for idx, chunk in enumerate(raw_pages, start=1):
            cleaned = chunk.strip()
            if not cleaned:
                continue
            pages.append(
                {
                    "page_no": idx,
                    "ocr_text": cleaned[:20000],
                    "ocr_engine": "pdftotext",
                    "confidence": 1.0,
                }
            )
        return pages
    except Exception as exc:  # noqa: BLE001
        logger.debug("Embedded PDF text extraction skipped for %s: %s", doc_id_file, exc)
        return []


def _infer_doc_meta(db: Session, doc: Document, full_text: str) -> tuple[str, str, str]:
    """Infer (doc_number, partner_name, partner_mst) safely from Document + Customer + text."""
    blob = f"{doc.filename or ''} {doc.note or ''} {full_text[:1200]}"
    num_match = _DOC_NUMBER_RE.search(blob)
    doc_number = num_match.group(1).strip() if num_match else ""

    partner_name = ""
    partner_mst = ""
    if doc.customer_id:
        cust = db.get(Customer, doc.customer_id)
        if cust:
            partner_name = (cust.name or "").strip()
            partner_mst = (cust.tax_code or "").strip()
    if not partner_mst:
        m = _MST_RE.search(blob)
        if m:
            cand = m.group(1)
            # Prefer counterparty tax code over INUT's own tax code when both appear
            all_msts = [x for x in _MST_RE.findall(blob) if x != "4401053694"]
            partner_mst = all_msts[0] if all_msts else cand
    return doc_number[:120], partner_name[:255], partner_mst[:32]


def upsert_ocr_pages(
    db: Session,
    document_id: int,
    ocr_pages: list[dict[str, Any]],
) -> list[DocumentOcrPage]:
    """Replace stored OCR pages for a document."""
    db.query(DocumentOcrPage).filter(DocumentOcrPage.document_id == document_id).delete(synchronize_session=False)
    now = _utc_now()
    rows: list[DocumentOcrPage] = []
    for i, item in enumerate(ocr_pages, start=1):
        txt = str(item.get("ocr_text") or "").strip()
        if not txt:
            continue
        pno = int(item.get("page_no") or i)
        rows.append(
            DocumentOcrPage(
                document_id=document_id,
                page_no=pno,
                ocr_text=txt[:40000],
                ocr_engine=str(item.get("ocr_engine") or "manual")[:64],
                confidence=float(item["confidence"]) if item.get("confidence") is not None else None,
                rotation_applied=int(item.get("rotation_applied") or 0) % 360,
                has_red_stamp=bool(item.get("has_red_stamp", False)),
                has_signature=bool(item.get("has_signature", False)),
                extracted_at=now,
            )
        )
    if rows:
        db.add_all(rows)
    db.commit()
    return rows


def index_document(
    db: Session,
    doc: Document,
    *,
    ocr_pages: list[dict[str, Any]] | None = None,
    doc_number: str | None = None,
    partner_name: str | None = None,
    partner_mst: str | None = None,
    summary_text: str | None = None,
    extract_pdf_if_empty: bool = False,
) -> dict[str, Any]:
    """Index or refresh a single Document in document_ocr_pages + documents_fts."""
    ensure_fts_table(db)

    if ocr_pages is not None:
        stored_pages = upsert_ocr_pages(db, doc.id, ocr_pages)
    else:
        stored_pages = list(
            db.scalars(
                select(DocumentOcrPage)
                .where(DocumentOcrPage.document_id == doc.id)
                .order_by(DocumentOcrPage.page_no.asc())
            ).all()
        )
        if not stored_pages and extract_pdf_if_empty and doc.doc_id:
            extracted = extract_embedded_pdf_text(doc.doc_id)
            if extracted:
                stored_pages = upsert_ocr_pages(db, doc.id, extracted)

    full_ocr = "\n\n".join(p.ocr_text for p in stored_pages if p.ocr_text)
    inferred_num, inferred_partner, inferred_mst = _infer_doc_meta(db, doc, full_ocr)

    eff_type = normalize_doc_type(doc.doc_type) if doc.doc_type else ""
    eff_num = (doc_number if doc_number is not None else inferred_num).strip()
    eff_partner = (partner_name if partner_name is not None else inferred_partner).strip()
    eff_mst = (partner_mst if partner_mst is not None else inferred_mst).strip()
    eff_summary = (summary_text if summary_text is not None else (doc.note or "")).strip()

    folded_parts = [
        doc.filename or "",
        eff_type,
        doc_type_label(eff_type) if eff_type else "",
        eff_num,
        eff_partner,
        eff_mst,
        eff_summary,
        full_ocr[:60000],
    ]
    search_folded = fold_vi(" ".join(folded_parts))

    # Delete existing row first (FTS5 doesn't enforce UNIQUE on UNINDEXED column)
    db.execute(text("DELETE FROM documents_fts WHERE document_id = :did"), {"did": str(doc.id)})
    db.execute(
        text(
            """
            INSERT INTO documents_fts (
                document_id, filename, doc_type, doc_number,
                partner_name, partner_mst, summary_text, full_ocr_text, search_folded
            ) VALUES (
                :did, :filename, :doc_type, :doc_number,
                :partner_name, :partner_mst, :summary_text, :full_ocr_text, :search_folded
            )
            """
        ),
        {
            "did": str(doc.id),
            "filename": doc.filename or "",
            "doc_type": eff_type,
            "doc_number": eff_num,
            "partner_name": eff_partner,
            "partner_mst": eff_mst,
            "summary_text": eff_summary,
            "full_ocr_text": full_ocr[:80000],
            "search_folded": search_folded,
        },
    )
    db.commit()
    return {
        "document_id": doc.id,
        "pages_indexed": len(stored_pages),
        "ocr_chars": len(full_ocr),
        "doc_number": eff_num,
        "partner_name": eff_partner,
        "partner_mst": eff_mst,
    }


def delete_document_index(db: Session, document_id: int) -> None:
    """Remove a document from FTS5 and OCR/link/flag helper tables."""
    try:
        ensure_fts_table(db)
        db.execute(text("DELETE FROM documents_fts WHERE document_id = :did"), {"did": str(document_id)})
        db.query(DocumentOcrPage).filter(DocumentOcrPage.document_id == document_id).delete(synchronize_session=False)
        db.query(DocumentLink).filter(DocumentLink.document_id == document_id).delete(synchronize_session=False)
        db.query(DocumentAuditFlag).filter(DocumentAuditFlag.document_id == document_id).delete(synchronize_session=False)
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()


def _build_fts_match_query(raw_query: str) -> str:
    """Convert free-form user query into a safe prefix-AND FTS5 query on folded text."""
    folded = fold_vi(raw_query)
    tokens = _FTS_TOKEN_RE.findall(folded)
    if not tokens:
        return ""
    return " AND ".join(f'"{t}"*' for t in tokens[:12])


def _make_snippet(haystack: str, raw_query: str, max_len: int = 220) -> str:
    if not haystack:
        return ""
    text_clean = re.sub(r"\s+", " ", haystack).strip()
    if len(text_clean) <= max_len:
        return text_clean
    folded_q = fold_vi(raw_query)
    tokens = _FTS_TOKEN_RE.findall(folded_q)
    folded_hay = fold_vi(text_clean)
    pos = -1
    for tok in tokens:
        idx = folded_hay.find(tok)
        if idx >= 0:
            pos = idx
            break
    if pos < 0:
        return text_clean[:max_len] + "…"
    # Map roughly into original text
    start = max(0, pos - 60)
    end = min(len(text_clean), start + max_len)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(text_clean) else ""
    return f"{prefix}{text_clean[start:end]}{suffix}"


def _serialize_doc_summary(
    doc: Document,
    *,
    doc_number: str = "",
    partner_name: str = "",
    partner_mst: str = "",
    snippet: str = "",
    ocr_pages_count: int = 0,
    matched_pages: list[int] | None = None,
    links_count: int = 0,
    open_flags_count: int = 0,
) -> dict[str, Any]:
    return {
        "id": doc.id,
        "doc_id": doc.doc_id,
        "filename": doc.filename,
        "doc_type": doc.doc_type or "khac",
        "doc_type_label": doc_type_label(doc.doc_type),
        "customer_id": doc.customer_id,
        "order_id": doc.order_id,
        "signed": bool(doc.signed or doc.signed_upload_id),
        "source_system": doc.source_system or "",
        "note": doc.note or "",
        "nas_synced": bool(doc.nas_synced_at),
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
        "doc_number": doc_number,
        "partner_name": partner_name,
        "partner_mst": partner_mst,
        "snippet": snippet,
        "ocr_pages_count": ocr_pages_count,
        "matched_pages": matched_pages or [],
        "links_count": links_count,
        "open_flags_count": open_flags_count,
    }


def search_documents(
    db: Session,
    *,
    query: str = "",
    doc_type: str | None = None,
    customer_id: int | None = None,
    flag_status: str | None = None,
    has_ocr: bool | None = None,
    limit: int = 30,
    offset: int = 0,
) -> dict[str, Any]:
    """Fast Vietnamese accent-insensitive full-text search across vault documents + OCR + flags."""
    ensure_fts_table(db)
    eff_limit = max(1, min(int(limit or 30), 100))
    eff_offset = max(0, int(offset or 0))
    eff_type = normalize_doc_type(doc_type) if (doc_type and doc_type.strip()) else None
    fts_expr = _build_fts_match_query(query)

    # Candidate ordered document IDs + FTS metadata
    fts_meta: dict[int, dict[str, str]] = {}
    if fts_expr:
        rows = db.execute(
            text(
                """
                SELECT document_id, doc_number, partner_name, partner_mst, summary_text, full_ocr_text
                FROM documents_fts
                WHERE documents_fts MATCH :expr
                ORDER BY bm25(documents_fts) ASC
                LIMIT 500
                """
            ),
            {"expr": fts_expr},
        ).fetchall()
        ordered_ids: list[int] = []
        for r in rows:
            try:
                did = int(r[0])
            except (TypeError, ValueError):
                continue
            ordered_ids.append(did)
            fts_meta[did] = {
                "doc_number": r[1] or "",
                "partner_name": r[2] or "",
                "partner_mst": r[3] or "",
                "summary_text": r[4] or "",
                "full_ocr_text": r[5] or "",
            }
        if not ordered_ids:
            return {"items": [], "total": 0, "limit": eff_limit, "offset": eff_offset, "query": query}
        docs_map = {
            d.id: d for d in db.scalars(select(Document).where(Document.id.in_(ordered_ids))).all()
        }
        candidates = [docs_map[i] for i in ordered_ids if i in docs_map]
    else:
        stmt = select(Document).order_by(Document.id.desc())
        if eff_type:
            stmt = stmt.where(Document.doc_type == eff_type)
        if customer_id is not None:
            stmt = stmt.where(Document.customer_id == customer_id)
        candidates = list(db.scalars(stmt.limit(500)).all())
        if candidates:
            cids = [str(d.id) for d in candidates]
            marks = ",".join(f":id{i}" for i in range(len(cids)))
            params = {f"id{i}": v for i, v in enumerate(cids)}
            for r in db.execute(
                text(
                    f"SELECT document_id, doc_number, partner_name, partner_mst, summary_text, full_ocr_text FROM documents_fts WHERE document_id IN ({marks})"
                ),
                params,
            ).fetchall():
                try:
                    fts_meta[int(r[0])] = {
                        "doc_number": r[1] or "",
                        "partner_name": r[2] or "",
                        "partner_mst": r[3] or "",
                        "summary_text": r[4] or "",
                        "full_ocr_text": r[5] or "",
                    }
                except (TypeError, ValueError):
                    pass

    # Post-filter by doc_type / customer_id / flag_status / has_ocr
    cand_ids = [d.id for d in candidates]
    ocr_counts: dict[int, int] = {}
    link_counts: dict[int, int] = {}
    open_flag_counts: dict[int, int] = {}
    flag_match_ids: set[int] = set()
    if cand_ids:
        for did, cnt in db.execute(
            select(DocumentOcrPage.document_id, func.count(DocumentOcrPage.id))
            .where(DocumentOcrPage.document_id.in_(cand_ids))
            .group_by(DocumentOcrPage.document_id)
        ).all():
            ocr_counts[did] = cnt
        for did, cnt in db.execute(
            select(DocumentLink.document_id, func.count(DocumentLink.id))
            .where(DocumentLink.document_id.in_(cand_ids))
            .group_by(DocumentLink.document_id)
        ).all():
            link_counts[did] = cnt
        for did, cnt in db.execute(
            select(DocumentAuditFlag.document_id, func.count(DocumentAuditFlag.id))
            .where(DocumentAuditFlag.document_id.in_(cand_ids), DocumentAuditFlag.status == "open")
            .group_by(DocumentAuditFlag.document_id)
        ).all():
            open_flag_counts[did] = cnt
        if flag_status and flag_status in VALID_FLAG_STATUSES:
            flag_match_ids = {
                r[0]
                for r in db.execute(
                    select(DocumentAuditFlag.document_id).where(
                        DocumentAuditFlag.document_id.in_(cand_ids),
                        DocumentAuditFlag.status == flag_status,
                    )
                ).all()
            }

    filtered: list[Document] = []
    for d in candidates:
        if eff_type and (d.doc_type or "khac") != eff_type:
            continue
        if customer_id is not None and d.customer_id != customer_id:
            continue
        if flag_status and flag_status in VALID_FLAG_STATUSES and d.id not in flag_match_ids:
            continue
        if has_ocr is True and ocr_counts.get(d.id, 0) == 0:
            continue
        if has_ocr is False and ocr_counts.get(d.id, 0) > 0:
            continue
        filtered.append(d)

    total = len(filtered)
    page_docs = filtered[eff_offset : eff_offset + eff_limit]

    # Compute exact matched page numbers for returned page slice
    q_tokens = _FTS_TOKEN_RE.findall(fold_vi(query)) if query else []
    page_matches: dict[int, list[int]] = {}
    if q_tokens and page_docs:
        p_ids = [d.id for d in page_docs]
        for did, pno, ptxt in db.execute(
            select(DocumentOcrPage.document_id, DocumentOcrPage.page_no, DocumentOcrPage.ocr_text)
            .where(DocumentOcrPage.document_id.in_(p_ids))
            .order_by(DocumentOcrPage.page_no.asc())
        ).all():
            fp = fold_vi(ptxt)
            if all(t in fp for t in q_tokens[:4]) or any(t in fp for t in q_tokens[:2]):
                page_matches.setdefault(did, []).append(pno)

    items = []
    for d in page_docs:
        meta = fts_meta.get(d.id, {})
        hay = meta.get("full_ocr_text") or meta.get("summary_text") or d.note or d.filename
        snippet = _make_snippet(hay, query) if query else _make_snippet(d.note or meta.get("full_ocr_text", ""), "")
        items.append(
            _serialize_doc_summary(
                d,
                doc_number=meta.get("doc_number", ""),
                partner_name=meta.get("partner_name", ""),
                partner_mst=meta.get("partner_mst", ""),
                snippet=snippet,
                ocr_pages_count=ocr_counts.get(d.id, 0),
                matched_pages=page_matches.get(d.id, [])[:10],
                links_count=link_counts.get(d.id, 0),
                open_flags_count=open_flag_counts.get(d.id, 0),
            )
        )

    return {"items": items, "total": total, "limit": eff_limit, "offset": eff_offset, "query": query}


def _describe_link_target(db: Session, target_kind: str, target_id: int) -> dict[str, Any]:
    if target_kind == "purchase_invoice":
        row = db.get(InvPurchase, target_id)
        if row:
            return {
                "label": f"HĐ mua {row.so_hd}/{row.ky_hieu} · {row.ten_ban}",
                "date": str(row.ngay or ""),
                "amount": float(row.tong_tien or 0),
                "status": row.status or "",
            }
    elif target_kind == "ihoadon_invoice":
        row = db.get(IhoadonInvoice, target_id)
        if row:
            return {
                "label": f"HĐ bán #{row.id}",
                "date": str(getattr(row, "invoice_date", "") or ""),
                "amount": float(getattr(row, "total_amount", 0) or 0),
                "status": str(getattr(row, "status", "") or ""),
            }
    elif target_kind == "customs_decl":
        row = db.get(InvCustomsDecl, target_id)
        if row:
            return {
                "label": f"TKHQ {row.so_to_khai} ({row.ma_loai_hinh}) · {row.nguoi_xk}",
                "date": str(row.ngay_dang_ky or ""),
                "amount": float(row.tri_gia_nt or 0),
                "currency": row.nguyen_te or "",
                "status": row.status or "",
            }
    elif target_kind == "customer":
        row = db.get(Customer, target_id)
        if row:
            return {"label": f"{row.name} ({row.tax_code or '-'})"}
    elif target_kind == "order":
        row = db.get(Order, target_id)
        if row:
            return {"label": f"Đơn hàng #{row.id}"}
    elif target_kind == "document":
        row = db.get(Document, target_id)
        if row:
            return {"label": row.filename, "doc_type": row.doc_type or "khac"}
    return {"label": f"{target_kind} #{target_id}"}


def add_link(
    db: Session,
    *,
    document_id: int,
    target_kind: str,
    target_id: int,
    link_role: str = "supports",
    match_score: float = 1.0,
    matched_by: str = "manual",
    note: str = "",
) -> dict[str, Any]:
    if not db.get(Document, document_id):
        raise ValueError("Không tìm thấy tài liệu")
    tk = str(target_kind or "").strip().lower()
    if tk not in VALID_LINK_TARGETS:
        raise ValueError(f"target_kind không hợp lệ: {tk}")
    role = str(link_role or "supports").strip().lower()
    if role not in VALID_LINK_ROLES:
        role = "related"
    existing = db.scalar(
        select(DocumentLink).where(
            DocumentLink.document_id == document_id,
            DocumentLink.target_kind == tk,
            DocumentLink.target_id == int(target_id),
            DocumentLink.link_role == role,
        )
    )
    if existing:
        existing.note = (note or existing.note or "")[:500]
        existing.match_score = float(match_score)
        db.commit()
        db.refresh(existing)
        row = existing
    else:
        row = DocumentLink(
            document_id=document_id,
            target_kind=tk,
            target_id=int(target_id),
            link_role=role,
            match_score=float(match_score),
            matched_by=(matched_by or "manual")[:16],
            note=(note or "")[:500],
            created_at=_utc_now(),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return {
        "id": row.id,
        "document_id": row.document_id,
        "target_kind": row.target_kind,
        "target_id": row.target_id,
        "link_role": row.link_role,
        "match_score": row.match_score,
        "matched_by": row.matched_by,
        "note": row.note,
        "target_info": _describe_link_target(db, row.target_kind, row.target_id),
    }


def remove_link(db: Session, link_id: int) -> bool:
    row = db.get(DocumentLink, link_id)
    if not row:
        return False
    db.delete(row)
    db.commit()
    return True


def add_audit_flag(
    db: Session,
    *,
    document_id: int,
    rule_code: str,
    severity: str = "warn",
    message: str,
    status: str = "open",
    waived_reason: str = "",
) -> dict[str, Any]:
    if not db.get(Document, document_id):
        raise ValueError("Không tìm thấy tài liệu")
    sev = str(severity or "warn").strip().lower()
    if sev not in VALID_FLAG_SEVERITIES:
        sev = "warn"
    st = str(status or "open").strip().lower()
    if st not in VALID_FLAG_STATUSES:
        st = "open"
    code = str(rule_code or "manual_note").strip().lower()[:64]
    existing = db.scalar(
        select(DocumentAuditFlag).where(
            DocumentAuditFlag.document_id == document_id,
            DocumentAuditFlag.rule_code == code,
            DocumentAuditFlag.message == (message or "").strip()[:1000],
        )
    )
    if existing:
        row = existing
    else:
        row = DocumentAuditFlag(
            document_id=document_id,
            rule_code=code,
            severity=sev,
            message=(message or "").strip()[:1000],
            status=st,
            waived_reason=(waived_reason or "")[:500],
            resolved_at=_utc_now() if st in ("waived", "resolved") else None,
            created_at=_utc_now(),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return _serialize_flag(db, row)


def update_audit_flag(
    db: Session,
    flag_id: int,
    *,
    status: str,
    waived_reason: str | None = None,
) -> dict[str, Any] | None:
    row = db.get(DocumentAuditFlag, flag_id)
    if not row:
        return None
    st = str(status or "").strip().lower()
    if st not in VALID_FLAG_STATUSES:
        raise ValueError(f"status không hợp lệ: {st}")
    row.status = st
    if waived_reason is not None:
        row.waived_reason = waived_reason.strip()[:500]
    row.resolved_at = _utc_now() if st in ("waived", "resolved") else None
    db.commit()
    db.refresh(row)
    return _serialize_flag(db, row)


def _serialize_flag(db: Session, row: DocumentAuditFlag) -> dict[str, Any]:
    doc = db.get(Document, row.document_id)
    return {
        "id": row.id,
        "document_id": row.document_id,
        "filename": doc.filename if doc else "",
        "doc_type": doc.doc_type if doc else "",
        "rule_code": row.rule_code,
        "severity": row.severity,
        "message": row.message,
        "status": row.status,
        "waived_reason": row.waived_reason or "",
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def list_audit_flags(
    db: Session,
    *,
    status: str | None = None,
    severity: str | None = None,
    rule_code: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    stmt = select(DocumentAuditFlag).order_by(DocumentAuditFlag.id.desc())
    if status and status in VALID_FLAG_STATUSES:
        stmt = stmt.where(DocumentAuditFlag.status == status)
    if severity and severity in VALID_FLAG_SEVERITIES:
        stmt = stmt.where(DocumentAuditFlag.severity == severity)
    if rule_code:
        stmt = stmt.where(DocumentAuditFlag.rule_code == rule_code.strip().lower())
    rows = list(db.scalars(stmt.limit(max(1, min(limit, 500)))).all())
    return {"items": [_serialize_flag(db, r) for r in rows], "total": len(rows)}


def get_document_bundle(db: Session, document_id: int) -> dict[str, Any] | None:
    """Return complete 1-call bundle: Document metadata + OCR pages + links + audit flags."""
    doc = db.get(Document, document_id)
    if not doc:
        return None
    ensure_fts_table(db)
    ocr_pages = list(
        db.scalars(
            select(DocumentOcrPage)
            .where(DocumentOcrPage.document_id == doc.id)
            .order_by(DocumentOcrPage.page_no.asc())
        ).all()
    )
    links = list(
        db.scalars(
            select(DocumentLink).where(DocumentLink.document_id == doc.id).order_by(DocumentLink.id.asc())
        ).all()
    )
    flags = list(
        db.scalars(
            select(DocumentAuditFlag)
            .where(DocumentAuditFlag.document_id == doc.id)
            .order_by(DocumentAuditFlag.id.asc())
        ).all()
    )
    fts_row = db.execute(
        text(
            "SELECT doc_number, partner_name, partner_mst FROM documents_fts WHERE document_id = :did"
        ),
        {"did": str(doc.id)},
    ).fetchone()
    return {
        "document": _serialize_doc_summary(
            doc,
            doc_number=fts_row[0] if fts_row else "",
            partner_name=fts_row[1] if fts_row else "",
            partner_mst=fts_row[2] if fts_row else "",
            ocr_pages_count=len(ocr_pages),
            links_count=len(links),
            open_flags_count=sum(1 for f in flags if f.status == "open"),
        ),
        "ocr_pages": [
            {
                "id": p.id,
                "page_no": p.page_no,
                "ocr_engine": p.ocr_engine,
                "confidence": p.confidence,
                "rotation_applied": p.rotation_applied,
                "has_red_stamp": bool(p.has_red_stamp),
                "has_signature": bool(p.has_signature),
                "ocr_text": p.ocr_text,
            }
            for p in ocr_pages
        ],
        "links": [
            {
                "id": ln.id,
                "target_kind": ln.target_kind,
                "target_id": ln.target_id,
                "link_role": ln.link_role,
                "match_score": ln.match_score,
                "matched_by": ln.matched_by,
                "note": ln.note,
                "target_info": _describe_link_target(db, ln.target_kind, ln.target_id),
            }
            for ln in links
        ],
        "flags": [_serialize_flag(db, f) for f in flags],
    }


def compute_coverage_report(db: Session, *, year: int | None = None) -> dict[str, Any]:
    """Operational summary: vault indexing coverage, doc_type breakdown, invoice/customs link coverage, flags."""
    ensure_fts_table(db)
    total_docs = int(db.scalar(select(func.count(Document.id))) or 0)
    indexed_docs = int(db.execute(text("SELECT COUNT(*) FROM documents_fts")).scalar() or 0)
    docs_with_ocr = int(db.scalar(select(func.count(func.distinct(DocumentOcrPage.document_id)))) or 0)

    by_type = {
        (dt or "khac"): int(cnt)
        for dt, cnt in db.execute(
            select(Document.doc_type, func.count(Document.id)).group_by(Document.doc_type)
        ).all()
    }

    # Purchase invoice coverage
    inv_q = select(InvPurchase.id).where(InvPurchase.status == "posted")
    if year is not None:
        inv_q = inv_q.where(func.substr(InvPurchase.ngay, 1, 4) == str(year))
    inv_ids = set(db.scalars(inv_q).all())
    linked_inv_ids = {
        r[0]
        for r in db.execute(
            select(DocumentLink.target_id).where(
                DocumentLink.target_kind == "purchase_invoice",
                DocumentLink.target_id.in_(inv_ids) if inv_ids else False,
            )
        ).all()
    }

    # Customs declaration coverage
    tk_q = select(InvCustomsDecl.id).where(InvCustomsDecl.status == "posted")
    if year is not None:
        tk_q = tk_q.where(func.substr(InvCustomsDecl.ngay_dang_ky, 1, 4) == str(year))
    tk_ids = set(db.scalars(tk_q).all())
    linked_tk_ids = {
        r[0]
        for r in db.execute(
            select(DocumentLink.target_id).where(
                DocumentLink.target_kind == "customs_decl",
                DocumentLink.target_id.in_(tk_ids) if tk_ids else False,
            )
        ).all()
    }

    flag_counts = {
        st: int(cnt)
        for st, cnt in db.execute(
            select(DocumentAuditFlag.status, func.count(DocumentAuditFlag.id)).group_by(DocumentAuditFlag.status)
        ).all()
    }
    total_links = int(db.scalar(select(func.count(DocumentLink.id))) or 0)

    return {
        "year": year,
        "vault": {
            "total_documents": total_docs,
            "indexed_fts": indexed_docs,
            "with_ocr_text": docs_with_ocr,
            "total_links": total_links,
            "by_doc_type": by_type,
        },
        "purchase_invoices": {
            "total_posted": len(inv_ids),
            "with_linked_docs": len(linked_inv_ids),
            "coverage_pct": round(100.0 * len(linked_inv_ids) / len(inv_ids), 1) if inv_ids else 0.0,
        },
        "customs_decls": {
            "total_posted": len(tk_ids),
            "with_linked_docs": len(linked_tk_ids),
            "coverage_pct": round(100.0 * len(linked_tk_ids) / len(tk_ids), 1) if tk_ids else 0.0,
        },
        "audit_flags": {
            "open": flag_counts.get("open", 0),
            "waived": flag_counts.get("waived", 0),
            "resolved": flag_counts.get("resolved", 0),
        },
        "taxonomy": [{"key": k, "label": DOC_TYPE_LABELS[k]} for k in CANONICAL_DOC_TYPES],
    }


def reindex_all_documents(db: Session, *, extract_pdf_text: bool = True, limit: int | None = None) -> dict[str, Any]:
    """Reindex vault documents into documents_fts (fast metadata + optional pdftotext for PDFs missing OCR)."""
    ensure_fts_table(db)
    stmt = select(Document).order_by(Document.id.desc())
    if limit is not None:
        stmt = stmt.limit(max(1, min(limit, 5000)))
    docs = list(db.scalars(stmt).all())
    indexed = 0
    ocr_extracted = 0
    for doc in docs:
        res = index_document(db, doc, extract_pdf_if_empty=extract_pdf_text)
        indexed += 1
        if res["pages_indexed"] > 0:
            ocr_extracted += 1
    return {"indexed": indexed, "with_ocr_pages": ocr_extracted}
