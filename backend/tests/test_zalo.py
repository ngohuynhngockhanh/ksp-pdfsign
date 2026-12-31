"""Unit & FastAPI route tests for Zalo Web MacBook Chrome bridge."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import db as dbmod, storage, zalo  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db import Document, ZaloSendLog, ZaloThread  # noqa: E402

SAMPLE_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
SAMPLE_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc`\x00\x00\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"


@pytest.fixture()
def tmp_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("APP_ADMIN_PASSWORD", "test-admin-password-1234")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-long-enough-123456")
    from app.config import get_settings

    get_settings.cache_clear()
    dbmod.reset_engine_for_tests()
    dbmod.init_db()
    zalo._last_send_monotonic = 0.0
    yield tmp_path
    dbmod.reset_engine_for_tests()
    get_settings.cache_clear()


def _make_settings(**overrides) -> Settings:
    data = {
        "zalo_enabled": True,
        "zalo_mac_host": "192.168.30.77",
        "zalo_mac_user": "macbookpro",
        "zalo_allowed_hosts": "192.168.30.77,macbookpro",
        "zalo_allowed_thread_ids": "",
        "zalo_min_send_interval_seconds": 0.0,
        "zalo_max_sends_per_minute": 12,
        "zalo_max_file_bytes": 5 * 1024 * 1024,
    }
    data.update(overrides)
    return Settings(**data)


def test_normalize_thread_id_and_rejections():
    assert zalo.normalize_thread_id("self") == {"thread_id": "self", "dom_id": "self", "kind": "self"}
    assert zalo.normalize_thread_id("My_Documents")["kind"] == "self"
    assert zalo.normalize_thread_id("g4964393890029411107") == {
        "thread_id": "g4964393890029411107",
        "dom_id": "group-item-g4964393890029411107",
        "kind": "group",
    }
    assert zalo.normalize_thread_id("group-item-g4964393890029411107")["thread_id"] == "g4964393890029411107"
    assert zalo.normalize_thread_id("6243592457470200163")["dom_id"] == "friend-item-6243592457470200163"
    assert zalo.normalize_thread_id("friend-item-6243592457470200163")["kind"] == "friend"

    for bad in ("", "../etc", "group-item-abc", "g12", "g123456;id", "PYMID - INUT"):
        with pytest.raises(ValueError):
            zalo.normalize_thread_id(bad)


def test_header_matching_prevents_duplicate_prefix_confusion():
    assert zalo.header_matches_expected("PYMID - INUT 4 thành viên", "PYMID - INUT", "group") is True
    assert zalo.header_matches_expected("PYMID - INUT", "PYMID - INUT", "group") is True
    assert zalo.header_matches_expected("PYMID - INUT\u00a0 4 thành viên", "PYMID - INUT", "group") is True
    assert zalo.header_matches_expected("Trần Đức Tuấn TTP Vừa truy cập", "Trần Đức Tuấn TTP", "friend") is True
    assert zalo.header_matches_expected("Hưng Thực vật - 8.20 12 phút trước", "Hưng Thực vật - 8.20", "friend") is True
    assert zalo.header_matches_expected("My Documents Lưu và đồng bộ dữ liệu", "", "self") is True
    # Must NOT match a different group whose name merely starts with the prefix
    assert zalo.header_matches_expected("PYMID - INUT 2 5 thành viên", "PYMID - INUT", "group") is False
    assert zalo.header_matches_expected("Pymid - iNut HCM 3 thành viên", "Pymid - iNut", "group") is False
    assert zalo.header_matches_expected("", "PYMID - INUT", "group") is False


def test_validators_hosts_filename_attachment_and_idempotency():
    cfg = _make_settings()
    assert zalo.validate_mac_target(cfg) == ("macbookpro", "192.168.30.77")
    with pytest.raises(ValueError):
        zalo.validate_mac_target(cfg, host="8.8.8.8")
    with pytest.raises(ValueError):
        zalo.validate_mac_target(_make_settings(zalo_mac_user="root;rm"))

    assert zalo.sanitize_filename("../../Bao Gia: 2026?.pdf") == "Bao Gia_ 2026_.pdf"
    safe_name, mime = zalo.validate_attachment(SAMPLE_PDF, "doc.pdf", settings=cfg)
    assert safe_name == "doc.pdf"
    assert mime == "application/pdf"

    with pytest.raises(ValueError):
        zalo.validate_attachment(b"", "empty.pdf", settings=cfg)
    with pytest.raises(ValueError):
        zalo.validate_attachment(b"shell", "evil.sh", settings=cfg)
    with pytest.raises(ValueError):
        zalo.validate_attachment(b"a" * 100, "big.pdf", max_bytes=50, settings=cfg)
    with pytest.raises(ValueError):
        zalo.validate_idempotency_key("bad key with spaces")
    assert zalo.validate_idempotency_key("spx-86-thanh-20261231") == "spx-86-thanh-20261231"


def test_build_remote_script_preserves_emoji_without_surrogates():
    import base64 as _b64
    import re as _re

    script = zalo._build_remote_script({"text": "Hú Bro 😅 Mai 1/1 nhé!"}, "print(PAYLOAD['text'])")
    # Must encode cleanly as UTF-8 and reconstruct exact supplementary-plane emoji
    assert script.encode("utf-8")
    m = _re.search(r'base64\.b64decode\("([A-Za-z0-9+/=]+)"\)', script)
    assert m is not None
    decoded = json.loads(_b64.b64decode(m.group(1)).decode("utf-8"))
    assert decoded["text"] == "Hú Bro 😅 Mai 1/1 nhé!"
    # Also ensure JS text_json with ensure_ascii=True produces valid ASCII without raw surrogates
    js_lit = json.dumps(decoded["text"], ensure_ascii=True)
    assert js_lit.encode("utf-8")
    assert json.loads(js_lit) == "Hú Bro 😅 Mai 1/1 nhé!"


def test_send_text_idempotency_allowlist_and_rate_limit(tmp_env):
    cfg = _make_settings(zalo_allowed_thread_ids="g4964393890029411107,self")
    db = dbmod._SessionLocal()
    try:
        db.add(
            ZaloThread(
                thread_id="g4964393890029411107",
                dom_id="group-item-g4964393890029411107",
                kind="group",
                name="PYMID - INUT",
            )
        )
        db.commit()

        # Disallowed thread rejected
        with pytest.raises(ValueError, match="zalo_allowed_thread_ids"):
            zalo.send_text(
                db,
                thread_id="g7293593710364256254",
                text="hello",
                expected_name="Pymid - iNut",
                settings=cfg,
            )

        fake_reply = json.dumps({
            "ok": True,
            "thread_id": "g4964393890029411107",
            "header_text": "PYMID - INUT 4 thành viên",
            "zalo_msg_id": "bb_msg_id_1798701999000",
            "status": "received",
            "status_label": "Đã nhận",
        })
        with patch.object(zalo, "_run_remote_python", return_value=fake_reply) as mock_run:
            first = zalo.send_text(
                db,
                thread_id="g4964393890029411107",
                text="hello test",
                idempotency_key="idem-1",
                created_by="admin",
                settings=cfg,
            )
            assert first["ok"] is True
            assert first["deduplicated"] is False
            assert first["zalo_msg_id"] == "bb_msg_id_1798701999000"
            assert mock_run.call_count == 1

            # Retry with same idempotency key does NOT hit MacBook Pro again
            second = zalo.send_text(
                db,
                thread_id="g4964393890029411107",
                text="hello test",
                idempotency_key="idem-1",
                created_by="admin",
                settings=cfg,
            )
            assert second["deduplicated"] is True
            assert second["log"]["zalo_msg_id"] == "bb_msg_id_1798701999000"
            assert mock_run.call_count == 1

        # Rate limit blocks too-fast follow-up send
        cfg_slow = _make_settings(zalo_min_send_interval_seconds=60.0)
        zalo._last_send_monotonic = zalo.time.monotonic()
        with pytest.raises(ValueError, match="Gửi quá nhanh"):
            zalo.send_text(db, thread_id="self", text="too fast", settings=cfg_slow)

        # Dry run never sends or burns idempotency key
        dry_reply = json.dumps({
            "ok": True,
            "thread_id": "g4964393890029411107",
            "header_text": "PYMID - INUT 4 thành viên",
            "member_count": 4,
            "total_loaded": 1,
            "count": 1,
            "messages": [],
        })
        with patch.object(zalo, "_run_remote_python", return_value=dry_reply):
            dry = zalo.send_text(
                db,
                thread_id="g4964393890029411107",
                text="preview only",
                dry_run=True,
                idempotency_key="idem-dry",
                settings=cfg,
            )
        assert dry["dry_run"] is True
        assert db.query(ZaloSendLog).filter_by(idempotency_key="idem-dry").first() is None
    finally:
        db.close()


def test_api_routes_authz_and_send_document_and_file(client: TestClient):
    zalo._last_send_monotonic = 0.0
    # Unauthenticated blocked
    assert client.get("/api/zalo/status").status_code in (401, 403)

    login = client.post("/api/login", json={"username": "admin", "password": "NhapHang123@"})
    assert login.status_code == 200, login.text

    # Create a real KSP document with signed upload
    raw_id = storage.save_upload(SAMPLE_PDF, ".pdf")
    signed_id = storage.save_upload(SAMPLE_PDF, ".pdf")
    gen = dbmod.get_session()
    db = next(gen)
    try:
        doc = Document(
            doc_id=raw_id,
            filename="bao-gia-goc.pdf",
            signed_upload_id=signed_id,
            signed_upload_name="bao-gia-da-ky.pdf",
            signed=True,
        )
        db.add(doc)
        db.commit()
        doc_pk = doc.id
    finally:
        gen.close()

    search_reply = json.dumps({
        "ok": True,
        "query": "pymid",
        "count": 2,
        "matches": [
            {"thread_id": "g4964393890029411107", "dom_id": "group-item-g4964393890029411107", "kind": "group", "name": "PYMID - INUT"},
            {"thread_id": "g7293593710364256254", "dom_id": "group-item-g7293593710364256254", "kind": "group", "name": "Pymid - iNut"},
        ],
    })
    with patch.object(zalo, "_run_remote_python", return_value=search_reply):
        r = client.get("/api/zalo/search?q=pymid")
    assert r.status_code == 200
    assert r.json()["count"] == 2

    # Cached threads populated by search
    cached = client.get("/api/zalo/threads?cached=true")
    assert cached.status_code == 200
    assert cached.json()["count"] == 2

    # Dry-run send-document selects signed_upload_name automatically
    read_reply = json.dumps({
        "ok": True,
        "thread_id": "g4964393890029411107",
        "header_text": "PYMID - INUT 4 thành viên",
        "member_count": 4,
        "total_loaded": 0,
        "count": 0,
        "messages": [],
    })
    with patch.object(zalo, "_run_remote_python", return_value=read_reply):
        doc_res = client.post(
            f"/api/zalo/send-document/{doc_pk}",
            json={"thread_id": "g4964393890029411107", "prefer_signed": True, "dry_run": True},
        )
    assert doc_res.status_code == 200
    assert doc_res.json()["filename"] == "bao-gia-da-ky.pdf"
    assert doc_res.json()["dry_run"] is True

    # Multipart send-file dry-run + invalid extension rejected
    with patch.object(zalo, "_run_remote_python", return_value=read_reply):
        f_ok = client.post(
            "/api/zalo/send-file",
            data={"thread_id": "self", "caption": "test png", "dry_run": "true"},
            files={"file": ("label.png", SAMPLE_PNG, "image/png")},
        )
    assert f_ok.status_code == 200
    assert f_ok.json()["mime_type"] == "image/png"

    f_bad = client.post(
        "/api/zalo/send-file",
        data={"thread_id": "self", "dry_run": "true"},
        files={"file": ("payload.exe", b"MZ", "application/octet-stream")},
    )
    assert f_bad.status_code == 400

    # Logs endpoint lists dry_run entries
    logs = client.get("/api/zalo/logs")
    assert logs.status_code == 200
    assert logs.json()["count"] == 2


def test_thread_tags_customer_link_and_scalable_cache_filters(client: TestClient):
    from app.db import Customer

    login = client.post("/api/login", json={"username": "admin", "password": "NhapHang123@"})
    assert login.status_code == 200

    # Pure tag normalization checks
    assert zalo.normalize_tags(["iNut PC", "Quan Trắc", "inut-pc", "VIP"]) == ["inut-pc", "quan-trac", "vip"]
    assert zalo.normalize_tags("iNut PC, Báo giá; inut pc") == ["bao-gia", "inut-pc"]

    gen = dbmod.get_session()
    db = next(gen)
    try:
        cust = Customer(name="CÔNG TY TNHH NỀN TẢNG LOW POWER", tax_code="0319100249", contact="Anh Duy Lê")
        db.add(cust)
        db.commit()
        cid = cust.id
    finally:
        gen.close()

    # Patch thread metadata creates/links cached thread cleanly
    r1 = client.patch(
        "/api/zalo/threads/3292352860996020086",
        json={
            "expected_name": "Duy Le iNut PC",
            "customer_id": cid,
            "add_tags": ["iNut PC", "Quan Trắc"],
            "note": "Hẹn cafe Lab SG, đã gửi báo giá 25/12",
            "follow_up_at": "2026-12-30",
        },
    )
    assert r1.status_code == 200, r1.text
    t1 = r1.json()["thread"]
    assert t1["tags"] == ["inut-pc", "quan-trac"]
    assert t1["customer"]["tax_code"] == "0319100249"

    r2 = client.patch(
        "/api/zalo/threads/1555684119121410384",
        json={"expected_name": "Too Min - Tuấn Tô inut pc", "tags": ["iNut PC"], "follow_up_at": "2099-01-01"},
    )
    assert r2.status_code == 200

    # Filter by tag (accent/case/space normalized)
    by_tag = client.get("/api/zalo/threads?tag=iNut%20PC").json()
    assert by_tag["source"] == "cache"
    assert by_tag["count"] == 2

    # Accent-insensitive substring search matches company name + notes + alias suffix
    assert client.get("/api/zalo/threads?q=low%20power").json()["count"] == 1
    assert client.get("/api/zalo/threads?q=quan%20trac").json()["count"] == 1
    assert client.get("/api/zalo/threads?q=0319100249").json()["count"] == 1

    # Filter by customer_id & due_only
    assert client.get(f"/api/zalo/threads?customer_id={cid}").json()["count"] == 1
    due = client.get("/api/zalo/threads?due_only=true").json()
    assert [t["thread_id"] for t in due["threads"]] == ["3292352860996020086"]

    # remove_tags & validation errors
    r3 = client.patch("/api/zalo/threads/3292352860996020086", json={"remove_tags": ["quan-trac"]})
    assert r3.status_code == 200
    assert r3.json()["thread"]["tags"] == ["inut-pc"]
    assert client.patch("/api/zalo/threads/3292352860996020086", json={"follow_up_at": "31/12/2026"}).status_code == 400
    assert client.patch("/api/zalo/threads/3292352860996020086", json={"customer_id": 999999}).status_code == 404
