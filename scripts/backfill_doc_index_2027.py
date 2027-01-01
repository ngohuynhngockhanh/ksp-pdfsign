#!/home/ksp/ksp-pdfsign/backend/.venv/bin/python
"""Idempotent backfill: reclassify 01/01/2027 scanned docs, ingest full Markdown OCR, link invoices/customs, add audit flags, and FTS5-index the entire Vault."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import select

from app import doc_index
from app.db import Document, get_session, init_db

ARCHIVE_DIR = Path("/home/ksp/ksp-pdfsign/backend/data/scan_text_archive/2027-01-01_bbbg_inut")

RECLASSIFY_MAP: dict[int, str] = {
    626: "van_ban",
    627: "van_ban",
    628: "van_ban",
    629: "van_ban",
    631: "xuat_xu_nhap_khau",
    632: "xuat_xu_nhap_khau",
    633: "don_dat_hang",
    634: "xuat_xu_nhap_khau",
    637: "xuat_xu_nhap_khau",
    638: "bank_proof",
    643: "xuat_xu_nhap_khau",
    644: "van_ban",
}

LINKS: list[tuple[int, str, int, str, str]] = [
    (616, "purchase_invoice", 681, "bbbg_of", "HĐ 155/C26MYY (16/12/2026, 12.831.000đ)"),
    (617, "purchase_invoice", 641, "bbbg_of", "HĐ 89/C26TNO (05/10/2026, 29.700.000đ)"),
    (618, "purchase_invoice", 146, "bbbg_of", "HĐ 00000116/1C26TYY (08/05/2026, 10 bộ)"),
    (618, "purchase_invoice", 147, "bbbg_of", "HĐ 00000140/1C26TYY (27/05/2026, 60 bộ)"),
    (618, "purchase_invoice", 148, "bbbg_of", "HĐ 00000177/1C26TYY (26/06/2026, 100 bộ)"),
    (618, "purchase_invoice", 629, "bbbg_of", "HĐ 261/C26TYY (15/09/2026, 30 bộ)"),
    (618, "purchase_invoice", 630, "bbbg_of", "HĐ 262/C26TYY (15/09/2026, 500 bộ)"),
    (618, "purchase_invoice", 653, "bbbg_of", "HĐ 305/C26TYY (24/10/2026, 250 bộ)"),
    (619, "purchase_invoice", 147, "contract_of", "HĐKT 260508/2026 -> HĐ 00000140"),
    (620, "purchase_invoice", 148, "contract_of", "HĐKT 260610/2026 -> HĐ 00000177"),
    (621, "purchase_invoice", 676, "contract_of", "HĐMB S261021075 -> HĐ 182/1C26TTD (72.727.200đ)"),
    (623, "purchase_invoice", 670, "bbbg_of", "PXK/BBBG S261041136 -> HĐ 539/C26TYY (21.175.000đ)"),
    (625, "purchase_invoice", 676, "bbbg_of", "BBBG S261021075 -> HĐ 182/1C26TTD"),
    (625, "document", 525, "duplicate_of", "Trùng số phiếu S261021075 với bản scan cũ #525"),
    (629, "document", 628, "supplement_of", "Bản gốc thứ 2 của BB họp HĐTV 02/2024."),
    (630, "purchase_invoice", 684, "bbbg_of", "BBGH 1 + CQ 12/2026 + C/O Form E -> HĐ 1557/C26TEP (9.234.000đ)"),
    (632, "document", 520, "supplement_of", "Bản giấy đã ký đóng dấu của PI 2026120901 (#520)"),
    (633, "document", 230, "supplement_of", "Bản scan giấy của ĐĐH 13-10-2026/ĐDH-INUT-TTP (#230)"),
    (633, "document", 362, "supports", "Khớp HĐ nháp TTP 871.560.000đ (#362)"),
    (634, "customs_decl", 1, "supports", "TKHQ 108286660050 (28/05/2026, A12, Haoyu VN01/230426/26NNH001)"),
    (635, "purchase_invoice", 205, "contract_of", "HĐ + PL 36.228.000đ -> HĐ 402/C26TNL (04/08/2026)"),
    (636, "purchase_invoice", 160, "bbbg_of", "BBGH 1 -> HĐ 547/1C26TEP (26/05/2026, 5.022.000đ)"),
    (637, "document", 631, "supplement_of", "SC Tr.1 + CI + PL bổ sung trọn bộ LubanCat 1N (#631)"),
    (640, "document", 639, "contract_of", "HĐMB 02-IOT/HDNT đi kèm BBBG 29-12-2025 (#639)"),
    (642, "document", 641, "contract_of", "HĐNT 01-IOT/HDNT đi kèm BBBG 11-11-2025 (#641)"),
    (643, "customs_decl", 11, "supports", "TKHQ 108792055520 (05/11/2026, A12, Haoyu VN01/101026/26NNH003)"),
    (645, "purchase_invoice", 648, "bbbg_of", "PGH/BH DAKIA -> HĐ 718/C26TDA (19/10/2026, 4.337.600đ)"),
    (646, "purchase_invoice", 641, "supports", "Báo giá QT-20261005-0001 + BBBG bản 2 -> HĐ 89/C26TNO"),
    (646, "document", 617, "duplicate_of", "Chứa bản gốc thứ 2 của BBBG BG-20261005-0001 (#617)"),
    (647, "purchase_invoice", 295, "contract_of", "HĐMB HDB-2026-0001 -> HĐ 69/C26TNO (25.596.000đ)"),
    (648, "purchase_invoice", 295, "bbbg_of", "Bộ DNTU-02 / BGNT-01 / DNTT-02 -> HĐ 69/C26TNO"),
    (649, "purchase_invoice", 630, "contract_of", "HĐKT 260627 (Bản 1) -> HĐ 262/C26TYY (60.500.000đ)"),
    (650, "purchase_invoice", 630, "contract_of", "HĐKT 260627 (Bản 2) -> HĐ 262/C26TYY (60.500.000đ)"),
    (650, "document", 649, "supplement_of", "Bản gốc thứ 2 của HĐKT 260627/2026/ INUT JSC-KADO"),
    (651, "purchase_invoice", 217, "contract_of", "HĐMB TOMKO -> HĐ 773/C26MYY (236.700.000đ)"),
    (652, "purchase_invoice", 217, "bbbg_of", "PXK + BBBG TOMKO -> HĐ 773/C26MYY (236.700.000đ)"),
]

WAIVED_REASON = "Đã xác nhận 01/01/2027: sai số nhỏ/thiếu hình thức không làm thay đổi bản chất giao dịch."

FLAGS: list[tuple[int, str, str, str]] = [
    (616, "missing_date", "warn", "BBGN-1375 bỏ trống ngày/tháng trên bản giấy."),
    (616, "sku_mismatch", "warn", "BBGN ghi DHI-HY-C133 nhưng GPLT 45/PCCC mục 4 ghi DHI-HY-C134."),
    (618, "date_typo", "warn", "Mục 2 BBNT 260626 ghi nhầm 27/05/2026; BBNT 261024 ghi nhầm 15/09/2026."),
    (625, "missing_stamp", "warn", "Bên nhận INUT ký tay nhưng chưa đóng dấu tròn; trùng số phiếu doc #525."),
    (626, "date_mismatch", "warn", "Đề ngày 10/08/2018 nhưng phần căn cứ trích dẫn Luật DN 59/2020/QH14."),
    (627, "missing_pages", "warn", "Hồ sơ thay đổi ĐKDN 12/11/2025 mới có trang 3–5, thiếu trang 1–2."),
    (630, "missing_signature", "warn", "BBGH Số 1 EPCB (22/12/2026) bỏ trống ngày và Bên A (INUT) chưa ký."),
    (631, "unlinked_customs", "info", "TKHQ 107006061520 (11/03/2025, 248.512đ) chưa có trong inv_customs_decls."),
    (633, "missing_signature", "warn", "ĐĐH 13-10-2026/ĐDH-INUT-TTP: Bên Mua TTP chưa ký/đóng dấu."),
    (635, "math_typo", "warn", "Phụ lục 2 × 3.564.000 in thành tiền 10.728.000đ (lệch 3.600.000đ; tổng HĐ+PL vẫn khớp HĐ #205); HĐ INUT chưa đóng dấu; tờ AMIZ sai dòng chữ tiền."),
    (636, "missing_date", "warn", "BBGH Số 1 EPCB (lô 05/2026) bỏ trống ngày/tháng trên bản giấy."),
    (640, "math_typo", "warn", "HĐ 02-IOT/HDNT in VAT 8% = 14.847.480đ (lệch 1.080đ so với 14.846.400đ)."),
    (652, "math_typo", "warn", "BBBG Tr.1 in nhầm dòng 15×T27G16 = 26.666.667đ (đúng là 155.277.777đ; tổng cộng vẫn đúng 236.700.000đ); PXK/BBBG bỏ trống số & ngày."),
]


def main() -> None:
    init_db()
    gen = get_session()
    db = next(gen)
    try:
        doc_index.ensure_fts_table(db)

        # 1. Reclassify the 12 'khac' documents from 01/01/2027
        reclassified = 0
        for doc_pk, new_type in RECLASSIFY_MAP.items():
            doc = db.get(Document, doc_pk)
            if doc and doc.doc_type != new_type:
                doc.doc_type = new_type
                reclassified += 1
        db.commit()
        print(f"Reclassified {reclassified} documents")

        # 2. Ingest full Markdown OCR transcripts for #616..#652
        batch_state = json.loads((ARCHIVE_DIR / "batch_state.json").read_text(encoding="utf-8"))
        md_ingested = 0
        for item in batch_state["items"]:
            doc_pk = int(item["doc_id_pk"])
            doc = db.get(Document, doc_pk)
            if not doc:
                continue
            md_path = ARCHIVE_DIR / item["md_filename"]
            md_text = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
            pages = [{"page_no": 1, "ocr_text": md_text, "ocr_engine": "vision_md_2027-01-01"}] if md_text else None
            doc_index.index_document(
                db,
                doc,
                ocr_pages=pages,
                doc_number=item.get("doc_number", ""),
                partner_name=item.get("partner", ""),
                summary_text=item.get("summary", ""),
            )
            md_ingested += 1
        print(f"Ingested {md_ingested} full Markdown transcripts into OCR/FTS5")

        # 3. Populate document_links
        links_added = 0
        for doc_pk, tkind, tid, role, note in LINKS:
            if db.get(Document, doc_pk):
                doc_index.add_link(
                    db,
                    document_id=doc_pk,
                    target_kind=tkind,
                    target_id=tid,
                    link_role=role,
                    matched_by="auto",
                    note=note,
                )
                links_added += 1
        print(f"Upserted {links_added} document links")

        # 4. Populate audit flags (pre-waived per user's instruction on 01/01/2027)
        flags_added = 0
        for doc_pk, code, sev, msg in FLAGS:
            if db.get(Document, doc_pk):
                doc_index.add_audit_flag(
                    db,
                    document_id=doc_pk,
                    rule_code=code,
                    severity=sev,
                    message=msg,
                    status="waived",
                    waived_reason=WAIVED_REASON,
                )
                flags_added += 1
        print(f"Upserted {flags_added} audit flags (waived)")

        # 5. Backfill remaining Vault docs metadata + embedded pdftotext into FTS5
        ingested_ids = {int(it["doc_id_pk"]) for it in batch_state["items"]}
        other_docs = list(db.scalars(select(Document).where(~Document.id.in_(ingested_ids)).order_by(Document.id.desc())).all())
        other_ocr = 0
        for doc in other_docs:
            res = doc_index.index_document(db, doc, extract_pdf_if_empty=True)
            if res["pages_indexed"] > 0:
                other_ocr += 1
        print(f"Backfilled {len(other_docs)} existing vault docs ({other_ocr} had embedded PDF text)")

        cov = doc_index.compute_coverage_report(db, year=2026)
        print("COVERAGE 2026:", json.dumps({k: v for k, v in cov.items() if k != "taxonomy"}, ensure_ascii=False, indent=2))
    finally:
        gen.close()


if __name__ == "__main__":
    main()
