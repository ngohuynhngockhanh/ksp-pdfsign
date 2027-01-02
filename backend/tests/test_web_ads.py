"""Comprehensive tests for iNut Website Ads Analytics & Lead Capture."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone

TEST_SECRET = "web-ads-secret-1234567890-abcdef"


def _canonical(method: str, path: str, timestamp: str, nonce: str, body: bytes) -> bytes:
    digest = hashlib.sha256(body).hexdigest()
    return f"{method.upper()}\n{path}\n{timestamp}\n{nonce}\n{digest}".encode("utf-8")


_NONCE_COUNTER = 0


def _signed(
    client,
    method: str,
    path: str,
    payload=None,
    *,
    secret: str = TEST_SECRET,
    nonce: str | None = None,
    timestamp: str | None = None,
    client_id: str = "inut-website",
):
    global _NONCE_COUNTER
    _NONCE_COUNTER += 1
    body = b"" if payload is None else json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ts = timestamp if timestamp is not None else str(int(time.time()))
    nc = nonce if nonce is not None else f"webads-nonce-{ts}-{_NONCE_COUNTER}"
    sig = hmac.new(secret.encode("utf-8"), _canonical(method, path, ts, nc, body), hashlib.sha256).hexdigest()
    headers = {
        "X-iNut-Training-Client": client_id,
        "X-iNut-Training-Timestamp": ts,
        "X-iNut-Training-Nonce": nc,
        "X-iNut-Training-Signature": sig,
        "Content-Type": "application/json",
    }
    return client.request(method, path, content=body, headers=headers)


def _configure(monkeypatch):
    monkeypatch.setenv("PUBLIC_TRAINING_HMAC_SECRET", TEST_SECRET)
    monkeypatch.setenv("PUBLIC_TRAINING_ENABLED", "true")
    from app.config import get_settings
    from app import web_ads

    get_settings.cache_clear()
    web_ads.reset_click_cooldowns_for_tests()


def _login_admin(client):
    resp = client.post("/api/login", json={"username": "admin", "password": "NhapHang123@"})
    assert resp.status_code == 200, resp.text


def test_internal_endpoints_require_valid_hmac_and_reject_replay(client, monkeypatch):
    _configure(monkeypatch)

    # Unauthenticated rejected
    r_ev = client.post(
        "/internal/web-ads/events",
        json={"visitor_id": "v1", "event_type": "pageview", "page_path": "/"},
    )
    assert r_ev.status_code == 401

    r_ld = client.post(
        "/internal/web-ads/leads",
        json={"name": "An", "phone": "0912345678"},
    )
    assert r_ld.status_code == 401

    # Expired timestamp rejected
    expired_ts = str(int(time.time()) - 300)
    r_exp = _signed(
        client,
        "POST",
        "/internal/web-ads/events",
        {"visitor_id": "v1", "event_type": "pageview", "page_path": "/"},
        timestamp=expired_ts,
    )
    assert r_exp.status_code == 401

    # Replay nonce rejected
    fixed_nonce = "webads-replay-check"
    r1 = _signed(
        client,
        "POST",
        "/internal/web-ads/events",
        {"visitor_id": "v1", "event_type": "pageview", "page_path": "/"},
        nonce=fixed_nonce,
    )
    r2 = _signed(
        client,
        "POST",
        "/internal/web-ads/events",
        {"visitor_id": "v1", "event_type": "pageview", "page_path": "/"},
        nonce=fixed_nonce,
    )
    assert r1.status_code == 201
    assert r2.status_code == 401


def test_event_ingestion_validation_and_click_alert_cooldown(client, monkeypatch):
    _configure(monkeypatch)
    from app import web_ads
    from app.db import WebAdEvent, get_session

    dispatched: list[int] = []
    monkeypatch.setattr(web_ads, "dispatch_click_alert", lambda settings, event_id: dispatched.append(event_id))

    # Validation failures
    bad_type = _signed(client, "POST", "/internal/web-ads/events", {
        "visitor_id": "v1", "event_type": "unknown_evt", "page_path": "/solutions/p/datalogger-cong-nghiep",
    })
    assert bad_type.status_code == 400

    missing_vid = _signed(client, "POST", "/internal/web-ads/events", {
        "visitor_id": "", "event_type": "pageview", "page_path": "/",
    })
    assert missing_vid.status_code == 400

    # Valid pageview infers product_key from path
    pv = _signed(client, "POST", "/internal/web-ads/events", {
        "visitor_id": "v_cool",
        "event_type": "pageview",
        "page_path": "/solutions/p/datalogger-cong-nghiep",
        "utm_source": "facebook",
        "utm_campaign": "dl_q4",
    })
    assert pv.status_code == 201
    assert pv.json()["ok"] is True
    pv_id = pv.json()["event_id"]

    # First click_call triggers alert; duplicate within 10 min suppressed
    c1 = _signed(client, "POST", "/internal/web-ads/events", {
        "visitor_id": "v_cool",
        "event_type": "click_call",
        "page_path": "/solutions/p/datalogger-cong-nghiep",
    })
    c2 = _signed(client, "POST", "/internal/web-ads/events", {
        "visitor_id": "v_cool",
        "event_type": "click_call",
        "page_path": "/solutions/p/datalogger-cong-nghiep",
    })
    # click_zalo on same page DOES alert (separate event_type)
    z1 = _signed(client, "POST", "/internal/web-ads/events", {
        "visitor_id": "v_cool",
        "event_type": "click_zalo",
        "page_path": "/solutions/p/datalogger-cong-nghiep",
    })
    assert c1.status_code == 201 and c2.status_code == 201 and z1.status_code == 201
    assert dispatched == [c1.json()["event_id"], z1.json()["event_id"]]

    gen = get_session()
    db = next(gen)
    ev_pv = db.get(WebAdEvent, pv_id)
    ev_c1 = db.get(WebAdEvent, c1.json()["event_id"])
    ev_c2 = db.get(WebAdEvent, c2.json()["event_id"])
    assert ev_pv is not None and ev_pv.product_key == "datalogger"
    assert ev_c1 is not None and ev_c1.notified is True
    assert ev_c2 is not None and ev_c2.notified is False
    gen.close()

    # Cooldown window expires after 600s
    assert web_ads.take_click_alert_slot("v_time", "click_call", "/p", now=1000.0) is True
    assert web_ads.take_click_alert_slot("v_time", "click_call", "/p", now=1599.0) is False
    assert web_ads.take_click_alert_slot("v_time", "click_call", "/p", now=1601.0) is True


def test_lead_capture_encryption_enrichment_and_cross_matching(client, monkeypatch):
    _configure(monkeypatch)
    from app import crypto, web_ads
    from app.db import (
        Customer,
        TrainingPublicQuery,
        TrainingPublicSession,
        WebAdEvent,
        WebLead,
        get_session,
    )

    lead_alerts: list[tuple[int, int]] = []
    monkeypatch.setattr(
        web_ads,
        "dispatch_lead_alert",
        lambda settings, lead_id, training_query_count=0: lead_alerts.append((lead_id, training_query_count)),
    )

    # Seed existing CRM Customer + TrainingPublicSession with same phone 0912345678
    gen = get_session()
    db = next(gen)
    cust = Customer(
        name="Công ty Cơ điện ABC",
        contact="Anh Minh - +84 912.345.678",
        email="minh@abc.vn",
    )
    db.add(cust)
    ts = TrainingPublicSession(
        token_hash="tokhash-test-1",
        phone_ciphertext=crypto.encrypt("0912345678"),
        phone_hash=crypto.fingerprint("0912345678"),
        phone_last4="5678",
        locale="vi",
    )
    db.add(ts)
    db.flush()
    db.add_all([
        TrainingPublicQuery(
            job_id="q-1",
            session_id=ts.id,
            question="Datalogger đọc được bao nhiêu PLC?",
            answer_json=json.dumps({"answer": {"answer": "Hỗ trợ hơn 100 PLC qua Modbus/IEC 104."}}),
            status="done",
        ),
        TrainingPublicQuery(
            job_id="q-2",
            session_id=ts.id,
            question="Có sẵn FUXA SCADA không?",
            answer_json=json.dumps({"answer": "Có sẵn FUXA Web SCADA self-hosted."}),
            status="done",
        ),
    ])
    db.commit()
    cust_id = cust.id
    ts_id = ts.id
    gen.close()

    # Record visitor journey before submitting lead
    for evt in (
        {
            "visitor_id": "v_lead_1",
            "event_type": "pageview",
            "page_path": "/solutions/p/datalogger-cong-nghiep",
            "utm_source": "facebook",
            "utm_medium": "cpc",
            "utm_campaign": "dl_fb_q4",
            "fbclid": "fb_xyz_999",
        },
        {
            "visitor_id": "v_lead_1",
            "event_type": "view_price",
            "page_path": "/solutions/p/datalogger-cong-nghiep",
            "utm_source": "facebook",
            "utm_campaign": "dl_fb_q4",
        },
        {
            "visitor_id": "v_lead_1",
            "event_type": "view_price",
            "page_path": "/solutions/p/datalogger-cong-nghiep",
        },
        {
            "visitor_id": "v_lead_1",
            "event_type": "select_sku",
            "page_path": "/solutions/p/datalogger-cong-nghiep",
            "sku": "INUT-SC-DL11",
            "coupon": "FBADS20",
        },
    ):
        resp = _signed(client, "POST", "/internal/web-ads/events", evt)
        assert resp.status_code == 201

    # Submit lead WITHOUT UTMs or SKU — backend should backfill from visitor's events!
    lead_resp = _signed(client, "POST", "/internal/web-ads/leads", {
        "visitor_id": "v_lead_1",
        "name": "Nguyễn Văn Minh",
        "phone": "+84 (912) 345-678",
        "company": "Công ty Cơ điện ABC",
        "quantity": 3,
        "device_info": "8 PLC Siemens S7-1200",
        "need": "Giám sát điện năng",
        "message": "Cần báo giá gấp tuần này",
    })
    assert lead_resp.status_code == 201, lead_resp.text
    body = lead_resp.json()
    assert body["ok"] is True
    assert body["matched_customer_id"] == cust_id
    assert body["matched_training_session_id"] == ts_id
    lead_id = body["lead_id"]

    # Telegram lead alert dispatched with training_query_count=2
    assert lead_alerts == [(lead_id, 2)]

    # Verify DB storage: phone encrypted, UTMs/SKU/pricing backfilled, submit_lead event created
    gen = get_session()
    db = next(gen)
    row = db.get(WebLead, lead_id)
    assert row is not None
    assert "0912345678" not in row.phone_ciphertext
    assert crypto.decrypt(row.phone_ciphertext) == "0912345678"
    assert row.phone_last4 == "5678"
    assert row.visit_count == 1
    assert row.price_view_count == 2
    assert row.utm_source == "facebook"
    assert row.utm_campaign == "dl_fb_q4"
    assert row.fbclid == "fb_xyz_999"
    assert row.sku == "INUT-SC-DL11"
    assert row.coupon_code == "FBADS20"
    assert row.discount_percent == 20.0
    # 6_525_000 * 0.8 = 5_220_000; qty=3 -> -5% volume = 4_959_000 * 3 = 14_877_000
    assert row.quoted_price_vnd == 14_877_000.0

    # Formatted Telegram message contains all key details (VAT 10%)
    tg_msg = web_ads.format_lead_telegram_message(
        row, phone="0912345678", training_query_count=2, public_base_url="https://ksp.inut.vn"
    )
    assert "Nguyễn Văn Minh" in tg_msg
    assert "INUT-SC-DL11" in tg_msg
    assert "FBADS20" in tg_msg
    assert "dl_fb_q4" in tg_msg
    assert "VAT 10%" in tg_msg
    assert "VAT 8%" not in tg_msg
    assert "2</b> câu hỏi" in tg_msg
    assert "Xem bảng giá: <b>2</b>" in tg_msg

    # Verify submit_lead event recorded
    submit_ev = db.query(WebAdEvent).filter_by(visitor_id="v_lead_1", event_type="submit_lead").first()
    assert submit_ev is not None
    assert json.loads(submit_ev.meta_json)["lead_id"] == lead_id
    gen.close()

    # Non-VN international phone fallback accepted so leads are never lost
    intl = _signed(client, "POST", "/internal/web-ads/leads", {
        "name": "John Doe",
        "phone": "+1 (415) 555-2671",
        "sku": "INUT-SC-R4WF4G",
        "locale": "en",
    })
    assert intl.status_code == 201, intl.text

    # Invalid too-short phone rejected
    bad_phone = _signed(client, "POST", "/internal/web-ads/leads", {
        "name": "Test",
        "phone": "12345",
    })
    assert bad_phone.status_code == 400


def test_admin_overview_leads_crud_customer_draft_quote_and_digest(client, monkeypatch):
    _configure(monkeypatch)
    from app import web_ads

    monkeypatch.setattr(web_ads, "dispatch_click_alert", lambda *a, **kw: None)
    monkeypatch.setattr(web_ads, "dispatch_lead_alert", lambda *a, **kw: None)

    # Admin endpoints reject unauthenticated requests
    assert client.get("/api/web-ads/overview").status_code == 401
    assert client.get("/api/web-ads/leads").status_code == 401

    # Non-admin customer role receives 403
    from app.db import Customer, User, get_session
    from app.security import hash_password

    gen = get_session()
    db = next(gen)
    c_only = Customer(name="Cust Role Test")
    db.add(c_only)
    db.flush()
    db.add(User(
        username="cust_webads",
        password_hash=hash_password("CustPass123!"),
        role="customer",
        customer_id=c_only.id,
    ))
    db.commit()
    gen.close()

    assert client.post("/api/login", json={"username": "cust_webads", "password": "CustPass123!"}).status_code == 200
    assert client.get("/api/web-ads/overview").status_code == 403
    assert client.get("/api/web-ads/leads").status_code == 403

    # Seed events & leads across two campaigns and two products
    for evt in (
        {"visitor_id": "va", "event_type": "pageview", "page_path": "/solutions/p/datalogger-cong-nghiep", "utm_source": "facebook", "utm_campaign": "camp_dl"},
        {"visitor_id": "va", "event_type": "view_price", "page_path": "/solutions/p/datalogger-cong-nghiep", "utm_source": "facebook", "utm_campaign": "camp_dl"},
        {"visitor_id": "va", "event_type": "select_sku", "page_path": "/solutions/p/datalogger-cong-nghiep", "sku": "INUT-SC-DL11", "utm_source": "facebook", "utm_campaign": "camp_dl"},
        {"visitor_id": "va", "event_type": "click_zalo", "page_path": "/solutions/p/datalogger-cong-nghiep", "utm_source": "facebook", "utm_campaign": "camp_dl"},
        {"visitor_id": "vb", "event_type": "pageview", "page_path": "/solutions/p/datalogger-cong-nghiep", "utm_source": "facebook", "utm_campaign": "camp_dl"},
        {"visitor_id": "vc", "event_type": "pageview", "page_path": "/solutions/p/rs485-gateway", "utm_source": "google", "utm_campaign": "camp_rs"},
        {"visitor_id": "vc", "event_type": "view_price", "page_path": "/solutions/p/rs485-gateway", "utm_source": "google", "utm_campaign": "camp_rs"},
        {"visitor_id": "vc", "event_type": "click_call", "page_path": "/solutions/p/rs485-gateway", "utm_source": "google", "utm_campaign": "camp_rs"},
    ):
        assert _signed(client, "POST", "/internal/web-ads/events", evt).status_code == 201

    ld1 = _signed(client, "POST", "/internal/web-ads/leads", {
        "visitor_id": "va",
        "name": "Trần Quang Hải",
        "phone": "0988777666",
        "email": "hai@factory.vn",
        "company": "Nhà máy Thủy điện Sông Hinh",
        "sku": "INUT-SC-DL11",
        "quantity": 3,
        "coupon_code": "FBADS20",
        "device_info": "PLC Schneider M340",
        "need": "SCADA nhà máy",
    }).json()["lead_id"]

    ld2 = _signed(client, "POST", "/internal/web-ads/leads", {
        "visitor_id": "vc",
        "name": "Lê Thị Lan",
        "phone": "0977111222",
        "product_key": "rs485",
        "sku": "INUT-SC-R4WF4G",
        "quantity": 10,
        "coupon_code": "INUTNEWBIE",
    }).json()["lead_id"]

    # Login as admin
    _login_admin(client)

    # 1. Overview unfiltered
    ov = client.get("/api/web-ads/overview?days=30")
    assert ov.status_code == 200, ov.text
    ov_data = ov.json()
    assert ov_data["days"] == 30
    totals = ov_data["totals"]
    assert totals["pageviews"] == 3
    assert totals["unique_visitors"] == 3
    assert totals["price_views"] == 2
    assert totals["sku_selects"] == 1
    assert totals["call_clicks"] == 1
    assert totals["zalo_clicks"] == 1
    assert totals["leads"] == 2
    assert totals["visit_to_price_rate"] == 66.67
    assert totals["price_to_lead_rate"] == 100.0
    assert totals["visit_to_lead_rate"] == 66.67
    assert len(ov_data["by_campaign"]) == 2
    assert len(ov_data["by_page"]) == 2
    assert len(ov_data["by_sku"]) == 2
    assert len(ov_data["daily"]) == 30
    assert set(ov_data["filters"]["product_keys"]) == {"datalogger", "rs485"}
    assert set(ov_data["filters"]["utm_campaigns"]) == {"camp_dl", "camp_rs"}

    # Overview filtered by product_key & utm_campaign
    ov_dl = client.get("/api/web-ads/overview?days=30&product_key=datalogger&utm_campaign=camp_dl").json()
    assert ov_dl["totals"]["pageviews"] == 2
    assert ov_dl["totals"]["leads"] == 1
    assert ov_dl["totals"]["zalo_clicks"] == 1
    assert ov_dl["totals"]["call_clicks"] == 0

    # 2. Leads listing, search & masking
    listed = client.get("/api/web-ads/leads?q=0988777666").json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == ld1
    assert listed["items"][0]["phone"] == "0988777666"
    assert listed["items"][0]["phone_last4"] == "7666"

    masked = client.get("/api/web-ads/leads?mask_phone=true&product_key=datalogger").json()
    assert masked["total"] == 1
    assert masked["items"][0]["phone"] == "••••••7666"

    # 3. Lead detail with chronological event timeline
    detail = client.get(f"/api/web-ads/leads/{ld1}")
    assert detail.status_code == 200
    d_json = detail.json()
    assert [e["event_type"] for e in d_json["events"]] == [
        "pageview",
        "view_price",
        "select_sku",
        "click_zalo",
        "submit_lead",
    ]

    # 4. Create CRM customer from lead (create then idempotent link)
    cc1 = client.post(f"/api/web-ads/leads/{ld1}/create-customer")
    assert cc1.status_code == 200, cc1.text
    cc1_data = cc1.json()
    assert cc1_data["ok"] is True
    assert cc1_data["created"] is True
    assert cc1_data["customer"]["name"] == "Nhà máy Thủy điện Sông Hinh"
    assert "0988777666" in cc1_data["customer"]["contact"]

    cc2 = client.post(f"/api/web-ads/leads/{ld1}/create-customer")
    assert cc2.status_code == 200
    assert cc2.json()["created"] is False
    assert cc2.json()["customer_id"] == cc1_data["customer_id"]

    # 5. Draft quote prefill with canonical SKU + coupon + volume discount (web price already incl. 10% VAT)
    dq1 = client.post(f"/api/web-ads/leads/{ld1}/draft-quote")
    assert dq1.status_code == 200, dq1.text
    q1 = dq1.json()
    assert q1["lead_id"] == ld1
    assert q1["customer_id"] == cc1_data["customer_id"]
    assert q1["customer_name"] == "Nhà máy Thủy điện Sông Hinh"
    assert q1["coupon_code"] == "FBADS20"
    assert q1["discount_percent"] == 20.0
    assert q1["volume_discount_percent"] == 5.0
    assert q1["vat_rate"] == 10
    assert q1["unit_price_incl_vat_vnd"] == 4_959_000
    assert len(q1["items"]) == 1
    assert q1["items"][0]["ten"] == "iNut Smartcity: Data Logger V1.1 (INUT-SC-DL11)"
    assert q1["items"][0]["dvt"] == "Bộ"
    assert q1["items"][0]["so_luong"] == 3
    # 4_959_000 / 1.10 = 4_508_182 (pre-VAT 10%) -> subtotal 13_524_546 + VAT 1_352_455 = 14_877_001
    assert q1["items"][0]["don_gia"] == 4_508_182
    assert q1["items"][0]["thue_suat"] == 10
    assert q1["subtotal_vnd"] == 13_524_546
    assert q1["vat_vnd"] == 1_352_455
    assert q1["total_vnd"] == 14_877_001
    assert "VAT 10%" in q1["note"]
    assert "VAT 8%" not in q1["note"]

    # Dealer tier draft quote (>=10 units, 10% VAT-inclusive -> pre-VAT unit price)
    dq2 = client.post(f"/api/web-ads/leads/{ld2}/draft-quote").json()
    assert dq2["items"][0]["ten"] == "iNut Smartcity: RS485 WIFI/4G (INUT-SC-R4WF4G)"
    # retail 3_295_000 -> -20% = 2_636_000 -> -5% volume = 2_504_200 incl. 10% VAT
    # pre-VAT = round(2_504_200 / 1.10) = 2_276_545
    assert dq2["unit_price_incl_vat_vnd"] == 2_504_200
    assert dq2["items"][0]["don_gia"] == 2_276_545
    assert dq2["items"][0]["thue_suat"] == 10
    assert "Đại lý SI" in dq2["note"]

    # 6. PATCH lead status, note, quantity
    patched = client.patch(
        f"/api/web-ads/leads/{ld1}",
        json={"status": "quoted", "note": "Đã gửi báo giá bản 1", "quantity": 4},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["status"] == "quoted"
    assert patched.json()["note"] == "Đã gửi báo giá bản 1"
    assert patched.json()["quantity"] == 4

    # Invalid status rejected
    bad_patch = client.patch(f"/api/web-ads/leads/{ld1}", json={"status": "invalid_st"})
    assert bad_patch.status_code == 400

    # 7. Daily digest (unconfigured -> sent=False, then mocked Telegram -> sent=True)
    dg_unconf = client.post("/api/web-ads/daily-digest?days=1")
    assert dg_unconf.status_code == 200
    assert dg_unconf.json()["ok"] is True
    assert dg_unconf.json()["sent"] is False
    assert dg_unconf.json()["summary"]["totals"]["leads"] == 2

    sent_payloads: list[str] = []
    monkeypatch.setattr(
        web_ads,
        "send_telegram_html",
        lambda db_sess, settings, html_text: (sent_payloads.append(html_text), 1)[1],
    )
    dg_sent = client.post("/api/web-ads/daily-digest?days=1")
    assert dg_sent.status_code == 200
    assert dg_sent.json()["sent"] is True
    assert dg_sent.json()["delivered_count"] == 1
    assert len(sent_payloads) == 1
    assert "camp_dl" in sent_payloads[0]
    assert "INUT-SC-DL11" in sent_payloads[0]

    # 8. DELETE lead
    deleted = client.delete(f"/api/web-ads/leads/{ld2}")
    assert deleted.status_code == 200
    assert deleted.json()["ok"] is True
    assert client.get(f"/api/web-ads/leads/{ld2}").status_code == 404


def test_canonical_coupon_and_volume_discount_prevent_double_counting_and_spoofing(client, monkeypatch):
    _configure(monkeypatch)
    from app import web_ads

    monkeypatch.setattr(web_ads, "dispatch_lead_alert", lambda *a, **kw: None)

    # Case 1: qty=3 + FBADS20 with combined/spoofed discount_percent=24 -> canonical 20% + 5% volume = 4_959_000/unit
    r_with_coupon = _signed(client, "POST", "/internal/web-ads/leads", {
        "name": "Double Discount Guard A",
        "phone": "0911222333",
        "sku": "INUT-SC-DL11",
        "quantity": 3,
        "coupon_code": "FBADS20",
        "discount_percent": 24,
    })
    assert r_with_coupon.status_code == 201, r_with_coupon.text
    lead_a_id = r_with_coupon.json()["lead_id"]

    # Case 2: qty=3 + NO coupon with spoofed/volume discount_percent=5 -> 0% coupon + 5% volume = 6_198_750/unit
    r_no_coupon = _signed(client, "POST", "/internal/web-ads/leads", {
        "name": "Double Discount Guard B",
        "phone": "0911222444",
        "sku": "INUT-SC-DL11",
        "quantity": 3,
        "discount_percent": 5,
    })
    assert r_no_coupon.status_code == 201, r_no_coupon.text
    lead_b_id = r_no_coupon.json()["lead_id"]

    # Case 3: Spoofed discount_percent=99 on known coupon or empty coupon is ignored
    p_with = web_ads.compute_sku_pricing("INUT-SC-DL11", quantity=3, coupon_code="FBADS20", discount_percent=99)
    p_no = web_ads.compute_sku_pricing("INUT-SC-DL11", quantity=3, coupon_code="", discount_percent=99)
    assert p_with["unit_price_incl_vat_vnd"] == 4_959_000
    assert p_with["unit_price_vnd"] == 4_508_182
    assert p_with["total_vnd"] == 14_877_001
    assert p_no["unit_price_incl_vat_vnd"] == 6_198_750
    assert p_no["unit_price_vnd"] == 5_635_227

    # Case 4: Custom non-catalog quoted_price_vnd (already incl. 10% VAT) backs out pre-VAT 10% cleanly
    r_custom = _signed(client, "POST", "/internal/web-ads/leads", {
        "name": "Custom Package Lead",
        "phone": "0911222555",
        "product_name": "Gói tích hợp SCADA tùy chỉnh",
        "quantity": 2,
        "quoted_price_vnd": 22_000_000,
    })
    assert r_custom.status_code == 201, r_custom.text
    lead_c_id = r_custom.json()["lead_id"]

    _login_admin(client)

    detail_a = client.get(f"/api/web-ads/leads/{lead_a_id}").json()
    assert detail_a["discount_percent"] == 20.0
    assert detail_a["quoted_price_vnd"] == 14_877_000.0
    draft_a = client.post(f"/api/web-ads/leads/{lead_a_id}/draft-quote").json()
    assert draft_a["discount_percent"] == 20.0
    assert draft_a["volume_discount_percent"] == 5.0
    assert draft_a["unit_price_incl_vat_vnd"] == 4_959_000
    assert draft_a["items"][0]["don_gia"] == 4_508_182
    assert draft_a["items"][0]["thue_suat"] == 10
    assert draft_a["subtotal_vnd"] == 13_524_546
    assert draft_a["vat_vnd"] == 1_352_455
    assert draft_a["total_vnd"] == 14_877_001

    detail_b = client.get(f"/api/web-ads/leads/{lead_b_id}").json()
    assert detail_b["discount_percent"] == 0.0
    assert detail_b["quoted_price_vnd"] == 18_596_250.0
    draft_b = client.post(f"/api/web-ads/leads/{lead_b_id}/draft-quote").json()
    assert draft_b["discount_percent"] == 0.0
    assert draft_b["volume_discount_percent"] == 5.0
    assert draft_b["unit_price_incl_vat_vnd"] == 6_198_750
    assert draft_b["items"][0]["don_gia"] == 5_635_227
    assert draft_b["items"][0]["thue_suat"] == 10
    assert draft_b["subtotal_vnd"] == 16_905_681
    assert draft_b["vat_vnd"] == 1_690_568
    assert draft_b["total_vnd"] == 18_596_249

    draft_c = client.post(f"/api/web-ads/leads/{lead_c_id}/draft-quote").json()
    assert draft_c["unit_price_incl_vat_vnd"] == 11_000_000
    assert draft_c["items"][0]["don_gia"] == 10_000_000
    assert draft_c["items"][0]["thue_suat"] == 10
    assert draft_c["subtotal_vnd"] == 20_000_000
    assert draft_c["vat_vnd"] == 2_000_000
    assert draft_c["total_vnd"] == 22_000_000


def test_bot_and_synthetic_event_detection_and_overview_filtering(client, monkeypatch):
    _configure(monkeypatch)
    from app import web_ads
    from app.db import WebAdEvent

    click_alerts: list[int] = []
    monkeypatch.setattr(web_ads, "dispatch_click_alert", lambda settings, event_id: click_alerts.append(event_id))

    # Unit checks for is_bot_or_synthetic_event across all 4 detection rules
    human_ev = WebAdEvent(
        visitor_id="v_human",
        event_type="pageview",
        page_path="/news/scada",
        client_ip="113.161.72.10",
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        meta_json='{"webdriver": false}',
        utm_campaign="youtube_scada_q1",
    )
    assert web_ads.is_bot_or_synthetic_event(human_ev) is False

    for ua in (
        "Mozilla/5.0 HeadlessChrome/131.0.0.0",
        "Mozilla/5.0 Playwright/1.48",
        "Googlebot/2.1 (+http://www.google.com/bot.html)",
        "GPTBot/1.0 (+https://openai.com/gptbot)",
        "ClaudeBot/1.0",
        "facebookexternalhit/1.1",
        "curl/8.5.0",
        "python-requests/2.32.3",
        "UptimeRobot/2.0",
    ):
        assert web_ads.is_bot_or_synthetic_event(WebAdEvent(visitor_id="b", event_type="pageview", page_path="/", user_agent=ua)) is True

    for ip in ("127.0.0.1", "::1", "localhost"):
        assert web_ads.is_bot_or_synthetic_event(WebAdEvent(visitor_id="b", event_type="pageview", page_path="/", client_ip=ip)) is True

    for meta_str in ('{"webdriver": true}', '{"synthetic": true}'):
        assert web_ads.is_bot_or_synthetic_event(WebAdEvent(visitor_id="b", event_type="pageview", page_path="/", meta_json=meta_str)) is True

    for camp in ("e2e", "e2e_verify", "smoke", "smoke_prod", "playwright_run", "qa-test-01"):
        assert web_ads.is_bot_or_synthetic_event(WebAdEvent(visitor_id="b", event_type="pageview", page_path="/", utm_campaign=camp)) is True

    # End-to-end ingestion: 1 human visitor + 4 bot/synthetic visitors
    events_to_send = [
        # Human
        {
            "visitor_id": "v_real_1",
            "event_type": "pageview",
            "page_path": "/news/chuoi-video-thuc-hanh-inut-pc",
            "referrer": "https://www.youtube.com/watch?v=abc",
            "client_ip": "14.231.10.5",
            "user_agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/131.0.0.0 Safari/537.36",
            "meta": {"webdriver": False},
        },
        {
            "visitor_id": "v_real_1",
            "event_type": "view_price",
            "page_path": "/solutions/p/datalogger-cong-nghiep",
            "client_ip": "14.231.10.5",
            "user_agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/131.0.0.0 Safari/537.36",
        },
        # Bot 1: Googlebot UA
        {
            "visitor_id": "v_bot_ua",
            "event_type": "pageview",
            "page_path": "/tour",
            "client_ip": "66.249.66.1",
            "user_agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
        },
        # Bot 2: Loopback IP
        {
            "visitor_id": "v_bot_loop",
            "event_type": "pageview",
            "page_path": "/platform",
            "client_ip": "127.0.0.1",
            "user_agent": "Mozilla/5.0 Chrome/131.0.0.0",
        },
        # Bot 3: webdriver=True + click_call (must NOT trigger Telegram click alert!)
        {
            "visitor_id": "v_bot_wd",
            "event_type": "pageview",
            "page_path": "/solutions/p/datalogger-cong-nghiep",
            "client_ip": "42.112.1.2",
            "user_agent": "Mozilla/5.0 Chrome/131.0.0.0",
            "meta": {"webdriver": True},
        },
        {
            "visitor_id": "v_bot_wd",
            "event_type": "click_call",
            "page_path": "/solutions/p/datalogger-cong-nghiep",
            "client_ip": "42.112.1.2",
            "meta": {"webdriver": True},
        },
        # Bot 4: Synthetic E2E utm_campaign
        {
            "visitor_id": "v_bot_e2e",
            "event_type": "pageview",
            "page_path": "/news/chuoi-video-thuc-hanh-inut-pc",
            "utm_source": "youtube",
            "utm_medium": "video",
            "utm_campaign": "e2e_verify",
            "client_ip": "42.112.1.3",
            "user_agent": "Mozilla/5.0 Chrome/131.0.0.0",
        },
        {
            "visitor_id": "v_bot_e2e",
            "event_type": "view_price",
            "page_path": "/solutions/p/datalogger-cong-nghiep",
            "utm_campaign": "e2e_verify",
            "client_ip": "42.112.1.3",
        },
    ]
    for ev in events_to_send:
        assert _signed(client, "POST", "/internal/web-ads/events", ev).status_code == 201

    assert click_alerts == []

    _login_admin(client)

    # Default exclude_bots=True filters all 4 bot pageviews & 6 bot events
    ov_filtered = client.get("/api/web-ads/overview?days=30").json()
    assert ov_filtered["exclude_bots"] is True
    assert ov_filtered["totals"]["pageviews"] == 1
    assert ov_filtered["totals"]["unique_visitors"] == 1
    assert ov_filtered["totals"]["price_views"] == 1
    assert ov_filtered["totals"]["call_clicks"] == 0
    assert ov_filtered["totals"]["bot_pageviews_filtered"] == 4
    assert ov_filtered["totals"]["bot_events_filtered"] == 6
    assert ov_filtered["totals"]["bot_pageviews_detected"] == 4
    assert ov_filtered["totals"]["bot_events_detected"] == 6
    assert "e2e_verify" not in ov_filtered["filters"]["utm_campaigns"]
    assert [s["section"] for s in ov_filtered["by_section"]] == ["news", "landing_datalogger"]
    assert sum(d["pageviews"] for d in ov_filtered["daily"]) == 1

    # exclude_bots=False includes all events while clearly reporting 0 filtered + detected bot counts
    ov_all = client.get("/api/web-ads/overview?days=30&exclude_bots=false").json()
    assert ov_all["exclude_bots"] is False
    assert ov_all["totals"]["pageviews"] == 5
    assert ov_all["totals"]["unique_visitors"] == 5
    assert ov_all["totals"]["price_views"] == 2
    assert ov_all["totals"]["call_clicks"] == 1
    assert ov_all["totals"]["bot_pageviews_filtered"] == 0
    assert ov_all["totals"]["bot_events_filtered"] == 0
    assert ov_all["totals"]["bot_pageviews_detected"] == 4
    assert ov_all["totals"]["bot_events_detected"] == 6
    assert "e2e_verify" in ov_all["filters"]["utm_campaigns"]


def test_traffic_channel_classification_and_sitewide_section_grouping(client, monkeypatch):
    _configure(monkeypatch)
    from app import web_ads

    monkeypatch.setattr(web_ads, "dispatch_click_alert", lambda *a, **kw: None)
    monkeypatch.setattr(web_ads, "dispatch_lead_alert", lambda *a, **kw: None)

    # Unit checks: classify_traffic_channel
    assert web_ads.classify_traffic_channel("youtube", "video", "scada_ep1", "", "", "") == ("youtube", "youtube")
    assert web_ads.classify_traffic_channel("yt", "", "", "", "", "") == ("youtube", "yt")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://youtu.be/abc123") == ("youtube", "youtube.com")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://m.youtube.com/watch?v=1") == ("youtube", "youtube.com")
    assert web_ads.classify_traffic_channel("", "", "", "gclid_xyz", "", "") == ("google_ads", "google")
    assert web_ads.classify_traffic_channel("google", "cpc", "brand", "", "", "") == ("google_ads", "google")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://www.google.com.vn/search?q=inut") == ("google_organic", "google")
    assert web_ads.classify_traffic_channel("google", "", "", "", "", "") == ("google_organic", "google")
    assert web_ads.classify_traffic_channel("chatgpt.com", "", "", "", "", "") == ("ai_search", "chatgpt.com")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://chatgpt.com/") == ("ai_search", "chatgpt.com")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://chat.openai.com/c/1") == ("ai_search", "chat.openai.com")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://www.perplexity.ai/search/inut") == ("ai_search", "perplexity.ai")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://claude.ai/chat/1") == ("ai_search", "claude.ai")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://gemini.google.com/app") == ("ai_search", "gemini.google.com")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://copilot.microsoft.com/") == ("ai_search", "copilot.microsoft.com")
    assert web_ads.classify_traffic_channel("facebook", "cpc", "dl_ads", "", "", "") == ("facebook_paid", "facebook")
    assert web_ads.classify_traffic_channel("", "", "", "", "fb_click_1", "") == ("facebook", "facebook.com")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://l.facebook.com/l.php?u=...") == ("facebook", "facebook.com")
    assert web_ads.classify_traffic_channel("zalo_oa", "", "", "", "", "") == ("zalo", "zalo")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://zalo.me/84912345678") == ("zalo", "zalo")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://tinhte.vn/thread/inut") == ("referral", "tinhte.vn")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "https://inut.vn/news") == ("direct", "(direct)")
    assert web_ads.classify_traffic_channel("", "", "", "", "", "") == ("direct", "(direct)")

    # Unit checks: classify_page_section
    assert web_ads.classify_page_section("/") == "home"
    assert web_ads.classify_page_section("") == "home"
    assert web_ads.classify_page_section("/vi") == "home"
    assert web_ads.classify_page_section("/en/") == "home"
    assert web_ads.classify_page_section("/solutions/p/datalogger-cong-nghiep") == "landing_datalogger"
    assert web_ads.classify_page_section("/vi/solutions/p/datalogger-cong-nghiep?utm_source=yt") == "landing_datalogger"
    assert web_ads.classify_page_section("/en/solutions/p/rs485-gateway") == "landing_rs485"
    assert web_ads.classify_page_section("/smartcity") == "smartcity"
    assert web_ads.classify_page_section("/solutions/scada") == "solutions"
    assert web_ads.classify_page_section("/news/chuoi-video-thuc-hanh-inut-pc") == "news"
    assert web_ads.classify_page_section("/en/news") == "news"
    assert web_ads.classify_page_section("/tour") == "tour"
    assert web_ads.classify_page_section("/vi/tour/nha-may") == "tour"
    assert web_ads.classify_page_section("/lab") == "lab"
    assert web_ads.classify_page_section("/platform") == "platform"
    assert web_ads.classify_page_section("/case-studies/solar") == "case_studies"
    assert web_ads.classify_page_section("/resources/datasheets") == "resources"
    assert web_ads.classify_page_section("/contact") == "contact"
    assert web_ads.classify_page_section("/partners") == "trust_partners"
    assert web_ads.classify_page_section("/trust") == "trust_partners"
    assert web_ads.classify_page_section("/video") == "other"
    assert web_ads.classify_page_section("/enterprise") == "other"

    # End-to-end site-wide tracking overview
    sitewide_events = [
        {"visitor_id": "v_yt", "event_type": "pageview", "page_path": "/news/chuoi-video-thuc-hanh-inut-pc", "referrer": "https://www.youtube.com/watch?v=demo"},
        {"visitor_id": "v_yt", "event_type": "pageview", "page_path": "/tour", "referrer": "https://www.youtube.com/watch?v=demo"},
        {"visitor_id": "v_gpt", "event_type": "pageview", "page_path": "/platform", "referrer": "https://chatgpt.com/"},
        {"visitor_id": "v_gg", "event_type": "pageview", "page_path": "/en/news/guide-modbus", "referrer": "https://www.google.com.vn/"},
        {"visitor_id": "v_dir", "event_type": "pageview", "page_path": "/vi"},
    ]
    for ev in sitewide_events:
        assert _signed(client, "POST", "/internal/web-ads/events", ev).status_code == 201

    assert _signed(client, "POST", "/internal/web-ads/leads", {
        "visitor_id": "v_yt",
        "name": "Kỹ sư YouTube",
        "phone": "0909888777",
        "page_path": "/tour",
        "sku": "INUT-SC-DL11",
    }).status_code == 201

    _login_admin(client)
    ov = client.get("/api/web-ads/overview?days=30").json()

    # Check by_channel: YouTube has lead so sorts first
    channels_by_key = {row["channel"]: row for row in ov["by_channel"]}
    assert ov["by_channel"][0]["channel"] == "youtube"
    assert channels_by_key["youtube"]["pageviews"] == 2
    assert channels_by_key["youtube"]["unique_visitors"] == 1
    assert channels_by_key["youtube"]["leads"] == 1
    assert channels_by_key["youtube"]["conversion_rate"] == 50.0
    assert channels_by_key["ai_search"]["pageviews"] == 1
    assert channels_by_key["google_organic"]["pageviews"] == 1
    assert channels_by_key["direct"]["pageviews"] == 1

    # Check by_section: /news/* (including /en/news/*), /tour, /platform, /home
    sections_by_key = {row["section"]: row for row in ov["by_section"]}
    assert sections_by_key["news"]["pageviews"] == 2
    assert sections_by_key["tour"]["pageviews"] == 1
    assert sections_by_key["tour"]["leads"] == 1
    assert sections_by_key["platform"]["pageviews"] == 1
    assert sections_by_key["home"]["pageviews"] == 1

    # Check by_campaign: referrer-only rows are labeled (organic) + effective_source, NOT lumped into (direct)
    camp_pairs = {(row["utm_campaign"], row["utm_source"]): row for row in ov["by_campaign"]}
    assert ("(organic)", "youtube.com") in camp_pairs
    assert ("(organic)", "chatgpt.com") in camp_pairs
    assert ("(organic)", "google") in camp_pairs
    assert ("(direct)", "(direct)") in camp_pairs
    assert camp_pairs[("(direct)", "(direct)")]["pageviews"] == 1

    # Check daily digest includes top channels & top sections concisely
    digest_msg = web_ads.format_daily_digest_message(ov, public_base_url="https://ksp.inut.vn")
    assert "Top nguồn truy cập" in digest_msg
    assert "YouTube" in digest_msg
    assert "AI Search / ChatGPT" in digest_msg
    assert "Top nhóm trang" in digest_msg
    assert "Tin tức (/news/*)" in digest_msg
    assert "Tour 3D (/tour)" in digest_msg


def test_sku_catalog_vat10_and_dl10_contact_for_quote(client, monkeypatch):
    _configure(monkeypatch)
    from app import web_ads

    monkeypatch.setattr(web_ads, "dispatch_lead_alert", lambda *a, **kw: None)

    assert web_ads.WEB_VAT_RATE == 10
    assert web_ads.WEB_VAT_DIVISOR == 1.10

    # Verify synced VAT-10%-inclusive catalog prices
    assert web_ads.SKU_CATALOG["INUT-SC-DL10"]["contact_for_price"] is True
    assert web_ads.SKU_CATALOG["INUT-SC-DL10"]["base_price"] == 0
    assert web_ads.SKU_CATALOG["INUT-SC-DL10"]["retail_price"] == 0
    assert web_ads.SKU_CATALOG["INUT-SC-DL11"]["retail_price"] == 6_525_000
    assert web_ads.SKU_CATALOG["INUT-SC-DL20"]["retail_price"] == 9_135_000
    assert web_ads.SKU_CATALOG["INUT-SC-R4WF"]["retail_price"] == 2_350_000
    assert web_ads.SKU_CATALOG["INUT-SC-R4WF4G"]["retail_price"] == 3_295_000

    # Verify qty=1 listed VAT 10% pre-VAT backout
    dl11 = web_ads.compute_sku_pricing("INUT-SC-DL11", quantity=1)
    assert dl11["vat_rate"] == 10
    assert dl11["unit_price_incl_vat_vnd"] == 6_525_000
    assert dl11["unit_price_vnd"] == round(6_525_000 / 1.10)
    assert dl11["total_vnd"] == 6_525_000

    dl10 = web_ads.compute_sku_pricing("INUT-SC-DL10", quantity=5, coupon_code="FBADS20")
    assert dl10["contact_for_price"] is True
    assert dl10["unit_price_incl_vat_vnd"] == 0
    assert dl10["unit_price_vnd"] == 0
    assert dl10["total_vnd"] == 0

    # Lead capture for INUT-SC-DL10 (even if stale price sent) -> quoted_price_vnd=0 & draft quote don_gia=0
    resp = _signed(client, "POST", "/internal/web-ads/leads", {
        "name": "Khách hỏi Data Logger V1",
        "phone": "0933444555",
        "sku": "INUT-SC-DL10",
        "quantity": 2,
        "quoted_price_vnd": 4_687_500,
    })
    assert resp.status_code == 201, resp.text
    lead_id = resp.json()["lead_id"]

    _login_admin(client)
    detail = client.get(f"/api/web-ads/leads/{lead_id}").json()
    assert detail["quoted_price_vnd"] == 0.0

    draft = client.post(f"/api/web-ads/leads/{lead_id}/draft-quote")
    assert draft.status_code == 200, draft.text
    dq = draft.json()
    assert dq["contact_for_price"] is True
    assert dq["vat_rate"] == 10
    assert dq["unit_price_incl_vat_vnd"] == 0
    assert dq["items"][0]["don_gia"] == 0
    assert dq["items"][0]["thue_suat"] == 10
    assert dq["subtotal_vnd"] == 0
    assert dq["vat_vnd"] == 0
    assert dq["total_vnd"] == 0
    assert "INUT-SC-DL10 (Data Logger V1): Giá liên hệ theo cấu hình dự án." in dq["note"]
    assert "VAT 10%" in dq["note"]
    serialized = json.dumps(dq, ensure_ascii=False)
    for forbidden in ("4.687.500", "4,687,500", "4687500", "4.895.000", "4,895,000", "4895000", "VAT 8%"):
        assert forbidden not in serialized

