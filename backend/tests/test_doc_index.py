"""Tests for canonical doc taxonomy, SQLite FTS5 full-text search, links, audit flags, and coverage API."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app import doc_index
from app.db import Customer, Document, InvCustomsDecl, InvPurchase, get_session
from app.doc_taxonomy import fold_vi, normalize_doc_type


def test_taxonomy_and_fold_vi():
    assert normalize_doc_type("van_ban") == "van_ban"
    assert normalize_doc_type("xuat_xu_nhap_khau") == "xuat_xu_nhap_khau"
    assert normalize_doc_type("don_dat_hang") == "don_dat_hang"
    assert normalize_doc_type("bank_proof") == "bank_proof"
    assert normalize_doc_type("HDKT") == "hop_dong"
    assert normalize_doc_type("po") == "don_dat_hang"
    assert normalize_doc_type("unknown_xyz") == "khac"
    assert fold_vi("Tân Thanh Phương — ĐĐH") == "tan thanh phuong ddh"


def _login(client: TestClient) -> None:
    r = client.post("/api/login", json={"username": "admin", "password": "NhapHang123@"})
    assert r.status_code == 200


def test_fts5_search_links_flags_and_coverage(client: TestClient):
    _login(client)
    gen = get_session()
    db = next(gen)
    try:
        cust = Customer(name="CÔNG TY CỔ PHẦN TÂN THANH PHƯƠNG", tax_code="2800817718")
        db.add(cust)
        db.flush()

        inv = InvPurchase(
            so_hd="155",
            ky_hieu="C26MYY",
            mst_ban="0111403149",
            ten_ban="CÔNG TY TNHH GIẢI PHÁP CE VIỆT NAM",
            ngay="2026-12-16",
            tong_truoc_thue=11880556,
            tong_thue=950444,
            tong_tien=12831000,
            status="posted",
        )
        tk = InvCustomsDecl(
            so_to_khai="108792055520",
            ngay_dang_ky="2026-11-05",
            ma_loai_hinh="A12",
            nguoi_xk="SHENZHEN HAOYU",
            tri_gia_nt=13500,
            status="posted",
        )
        doc1 = Document(
            doc_id="test_doc_file_1",
            filename="BBGN-1375 CE Viet Nam.pdf",
            doc_type="bbbg",
            customer_id=cust.id,
            note="47 đầu báo khói Dahua",
        )
        doc2 = Document(
            doc_id="test_doc_file_2",
            filename="CI Haoyu 1000 RK3518.pdf",
            doc_type="xuat_xu_nhap_khau",
            note="Shenzhen Haoyu VN01/101026/26NNH003",
        )
        db.add_all([inv, tk, doc1, doc2])
        db.commit()
        db.refresh(doc1)
        db.refresh(doc2)
        db.refresh(inv)
        db.refresh(tk)

        doc_index.index_document(
            db,
            doc1,
            ocr_pages=[
                {"page_no": 1, "ocr_text": "Biên bản giao nhận BBGN-1375 DHI-HY-C133", "ocr_engine": "test"},
                {"page_no": 5, "ocr_text": "Giấy phép lưu thông DHI-HY-C134 Tân Thanh Phương", "ocr_engine": "test"},
            ],
        )
        doc_index.index_document(
            db,
            doc2,
            ocr_pages=[{"page_no": 1, "ocr_text": "Commercial Invoice 108792055520 RK3518-eMCP", "ocr_engine": "test"}],
        )
    finally:
        gen.close()

    # 1. Taxonomy endpoint
    r_tax = client.get("/api/doc-index/taxonomy")
    assert r_tax.status_code == 200
    keys = [it["key"] for it in r_tax.json()["items"]]
    assert "xuat_xu_nhap_khau" in keys and "bank_proof" in keys and "van_ban" in keys

    # 2. Accent-insensitive search returns exact page number match
    r_s = client.get("/api/doc-index/search?q=tan%20thanh%20phuong%20c134")
    assert r_s.status_code == 200
    body = r_s.json()
    assert body["total"] == 1
    assert body["items"][0]["id"] == doc1.id
    assert body["items"][0]["matched_pages"] == [5]

    # 3. Link doc1 -> purchase invoice & doc2 -> customs decl
    r_l1 = client.post(
        f"/api/doc-index/documents/{doc1.id}/links",
        json={"target_kind": "purchase_invoice", "target_id": inv.id, "link_role": "bbbg_of"},
    )
    assert r_l1.status_code == 200
    r_l2 = client.post(
        f"/api/doc-index/documents/{doc2.id}/links",
        json={"target_kind": "customs_decl", "target_id": tk.id, "link_role": "supports"},
    )
    assert r_l2.status_code == 200

    # 4. Create and waive audit flag
    r_f = client.post(
        f"/api/doc-index/documents/{doc1.id}/flags",
        json={"rule_code": "sku_mismatch", "severity": "warn", "message": "BBGN C133 vs GPLT C134"},
    )
    assert r_f.status_code == 200
    flag_id = r_f.json()["id"]

    r_w = client.patch(
        f"/api/doc-index/flags/{flag_id}",
        json={"status": "waived", "waived_reason": "Không làm thay đổi bản chất giao dịch"},
    )
    assert r_w.status_code == 200
    assert r_w.json()["status"] == "waived"

    # 5. Bundle view
    r_b = client.get(f"/api/doc-index/documents/{doc1.id}")
    assert r_b.status_code == 200
    b = r_b.json()
    assert len(b["ocr_pages"]) == 2
    assert len(b["links"]) == 1
    assert len(b["flags"]) == 1

    # 6. Coverage report
    r_cov = client.get("/api/doc-index/coverage?year=2026")
    assert r_cov.status_code == 200
    cov = r_cov.json()
    assert cov["vault"]["indexed_fts"] >= 2
    assert cov["purchase_invoices"]["with_linked_docs"] == 1
    assert cov["customs_decls"]["with_linked_docs"] == 1
    assert cov["audit_flags"]["waived"] == 1
