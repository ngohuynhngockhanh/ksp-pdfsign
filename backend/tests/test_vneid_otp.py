"""Unit & API tests for VNeID SMS OTP Webhook (Armed/Wait & Orphan Intrusion Alarm)."""
from __future__ import annotations

import os
import sys
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import config, db as dbmod, telegram, vneid_otp  # noqa: E402
from app.db import AuditLog, TelegramConnection, User  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client_and_env(client: TestClient, monkeypatch):
    monkeypatch.setenv("VNEID_OTP_WEBHOOK_KEY", "test_vneid_webhook_key_1234567890_secret")
    monkeypatch.setenv("TELEGRAM_ENABLED", "true")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "12345678:TEST_BOT_TOKEN_1234567890123456")
    monkeypatch.setenv("TELEGRAM_BOT_USERNAME", "inut_test_bot")
    config.get_settings.cache_clear()
    vneid_otp.reset_state_for_tests()

    with dbmod._SessionLocal() as db:
        admin = db.query(User).filter(User.role == "admin").first()
        assert admin is not None
        conn = db.query(TelegramConnection).filter(TelegramConnection.user_id == admin.id).first()
        if conn is None:
            db.add(
                TelegramConnection(
                    user_id=admin.id,
                    chat_id="999000111",
                    username="admin_tg",
                    display_name="Anh Khanh",
                    status="active",
                )
            )
            db.commit()

    yield client

    vneid_otp.reset_state_for_tests()
    config.get_settings.cache_clear()


def _login_admin(client: TestClient) -> None:
    r = client.post(
        "/api/login",
        json={"username": "admin", "password": os.environ["APP_ADMIN_PASSWORD"]},
    )
    assert r.status_code == 200, r.text


def test_extract_and_mask_otp():
    assert vneid_otp.extract_vneid_otp("Ma xac nhan VNeID cua ban la 397189, hieu luc 3 phut.") == "397189"
    assert vneid_otp.extract_vneid_otp("VNeID OTP: 649223") == "649223"
    assert vneid_otp.extract_vneid_otp("Tin nhan khong co ma") is None
    masked = vneid_otp.mask_otp_text("Ma xac nhan VNeID la 397189 (het han 180s)")
    assert "397189" not in masked
    assert "******" in masked


def test_webhook_auth_fail_closed_and_rate_limit(client_and_env: TestClient, monkeypatch):
    client = client_and_env

    # 1. Missing or wrong key -> 401
    r_missing = client.post("/api/vneid-otp/webhook", json={"message": "Ma VNeID la 123456"})
    assert r_missing.status_code == 401

    r_bad = client.post(
        "/api/vneid-otp/webhook",
        headers={"X-OTP-Key": "wrong_key"},
        json={"message": "Ma VNeID la 123456"},
    )
    assert r_bad.status_code == 401

    # 2. Unconfigured key -> fail-closed 503
    monkeypatch.setenv("VNEID_OTP_WEBHOOK_KEY", "")
    config.get_settings.cache_clear()
    r_unconf = client.post(
        "/api/vneid-otp/webhook",
        headers={"X-OTP-Key": "anything"},
        json={"message": "Ma VNeID la 123456"},
    )
    assert r_unconf.status_code == 503

    # Restore valid key and verify Bearer works, then test 429 rate limit
    monkeypatch.setenv("VNEID_OTP_WEBHOOK_KEY", "test_vneid_webhook_key_1234567890_secret")
    config.get_settings.cache_clear()
    vneid_otp.reset_state_for_tests()

    sent_msgs: list[tuple[str, str, bool]] = []

    def fake_send(self, chat_id: str, text: str, *, speak_tts: bool = True, parse_mode: str = ""):
        sent_msgs.append((chat_id, text, speak_tts))
        return {"message_id": 1}

    with patch.object(telegram.TelegramClient, "send_message", fake_send):
        r_bearer = client.post(
            "/api/vneid-otp/webhook",
            headers={"Authorization": "Bearer test_vneid_webhook_key_1234567890_secret"},
            json={"message": "Test ping", "test": True},
        )
        assert r_bearer.status_code == 200
        assert r_bearer.json()["mode"] == "test_ok"

    # Exhaust 10 invalid attempts from unique IP -> 11th returns 429
    for _ in range(10):
        resp = client.post(
            "/api/vneid-otp/webhook",
            headers={"X-OTP-Key": "bad", "X-Forwarded-For": "203.0.113.77"},
            json={"message": "hi"},
        )
        assert resp.status_code == 401
    resp_429 = client.post(
        "/api/vneid-otp/webhook",
        headers={"X-OTP-Key": "bad", "X-Forwarded-For": "203.0.113.77"},
        json={"message": "hi"},
    )
    assert resp_429.status_code == 429


def test_orphan_sms_triggers_telegram_alarm_and_never_leaks_otp(client_and_env: TestClient):
    client = client_and_env
    _login_admin(client)

    sent_msgs: list[dict] = []

    def fake_send(self, chat_id: str, text: str, *, speak_tts: bool = True, parse_mode: str = ""):
        sent_msgs.append({"chat_id": chat_id, "text": text, "speak_tts": speak_tts})
        return {"message_id": 42}

    with patch.object(telegram.TelegramClient, "send_message", fake_send):
        resp = client.post(
            "/api/vneid-otp/webhook",
            headers={"X-OTP-Key": "test_vneid_webhook_key_1234567890_secret"},
            json={
                "sender": "VNeID",
                "message": "Ma xac nhan dang nhap VNeID cua ban la 847291",
                "device": "iPhone cua Khanh",
            },
        )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["mode"] == "orphan"
    assert body["reason"] == "no_active_session"
    assert body["alarm_sent"] is True
    assert body["otp_discarded"] is True

    # Telegram alarm sent with speak_tts=False and NO raw OTP digits
    assert len(sent_msgs) == 1
    assert sent_msgs[0]["speak_tts"] is False
    assert "MỒ CÔI" in sent_msgs[0]["text"]
    assert "847291" not in sent_msgs[0]["text"]
    assert "******" in sent_msgs[0]["text"]

    # /status & AuditLog must NEVER contain raw OTP
    st = client.get("/api/vneid-otp/status").json()
    assert st["armed"] is False
    assert st["orphan_count"] == 1
    assert "847291" not in str(st)

    with dbmod._SessionLocal() as db:
        logs = db.query(AuditLog).filter(AuditLog.action == "vneid_otp_orphan").all()
        assert len(logs) == 1
        assert "847291" not in logs[0].detail
        assert "******" in logs[0].detail


def test_armed_single_use_consume_and_auto_disarm_for_second_sms(client_and_env: TestClient):
    client = client_and_env
    _login_admin(client)

    sent_msgs: list[dict] = []

    def fake_send(self, chat_id: str, text: str, *, speak_tts: bool = True, parse_mode: str = ""):
        sent_msgs.append({"chat_id": chat_id, "text": text, "speak_tts": speak_tts})
        return {"message_id": 99}

    with patch.object(telegram.TelegramClient, "send_message", fake_send):
        arm = client.post(
            "/api/vneid-otp/arm",
            json={"purpose": "DVC Quoc gia - To chuc", "ttl_seconds": 120},
        )
        assert arm.status_code == 200, arm.text
        sid = arm.json()["session_id"]

        # Test ping while armed must NOT disarm
        ping = client.post(
            "/api/vneid-otp/webhook",
            headers={"X-OTP-Key": "test_vneid_webhook_key_1234567890_secret"},
            json={"test": True, "device": "iPhone 16 Pro"},
        )
        assert ping.status_code == 200
        assert ping.json()["mode"] == "test_ok"
        assert client.get("/api/vneid-otp/status").json()["armed"] is True

        # Raw text/plain Shortcut Input SMS matched to armed session
        wh = client.post(
            "/api/vneid-otp/webhook",
            headers={
                "X-OTP-Key": "test_vneid_webhook_key_1234567890_secret",
                "Content-Type": "text/plain; charset=utf-8",
            },
            content="VNeID: Ma xac thuc giao dich cua Quy khach la 554433. Hieu luc 3 phut.",
        )
        assert wh.status_code == 200, wh.text
        assert wh.json() == {"ok": True, "mode": "matched", "session_id": sid, "otp_received": True}

        # Single-use consume returns exact OTP once
        got = client.get(f"/api/vneid-otp/wait?session_id={sid}&timeout=5")
        assert got.status_code == 200, got.text
        assert got.json()["otp"] == "554433"
        assert got.json()["status"] == "consumed"

        # 2nd read returns 410 Gone
        got2 = client.get(f"/api/vneid-otp/wait?session_id={sid}&timeout=5")
        assert got2.status_code == 410

        # Auto-disarm means a 2nd SMS triggers ORPHAN alarm immediately!
        wh2 = client.post(
            "/api/vneid-otp/webhook",
            headers={"X-OTP-Key": "test_vneid_webhook_key_1234567890_secret"},
            json={"sender": "VNeID", "message": "Ma VNeID la 998877"},
        )
        assert wh2.status_code == 200
        assert wh2.json()["mode"] == "orphan"
        assert "998877" not in sent_msgs[-1]["text"]
        assert "554433" not in str(sent_msgs)


def test_expired_session_triggers_orphan_and_disarm_wipes(client_and_env: TestClient):
    client = client_and_env
    _login_admin(client)

    arm = client.post("/api/vneid-otp/arm", json={"purpose": "Test expiry", "ttl_seconds": 60}).json()
    sid = arm["session_id"]

    # Disarm works cleanly
    dis = client.post("/api/vneid-otp/disarm", json={"session_id": sid, "reason": "cancel_test"})
    assert dis.status_code == 200
    assert dis.json()["disarmed"] is True
    assert client.get(f"/api/vneid-otp/wait?session_id={sid}&timeout=2").json()["status"] == "disarmed"

    # Re-arm and backdate expiry
    arm2 = client.post("/api/vneid-otp/arm", json={"purpose": "Expired window", "ttl_seconds": 60}).json()
    with vneid_otp._state_cond:
        vneid_otp._sessions[arm2["session_id"]].expires_at = vneid_otp._now_utc() - timedelta(seconds=5)

    with patch.object(telegram.TelegramClient, "send_message", return_value={"message_id": 7}):
        wh = client.post(
            "/api/vneid-otp/webhook",
            headers={"X-OTP-Key": "test_vneid_webhook_key_1234567890_secret"},
            json={"sender": "VNeID", "message": "Ma VNeID la 246810"},
        )
    assert wh.status_code == 200
    assert wh.json()["mode"] == "orphan"
    assert wh.json()["reason"] == "session_expired"


def test_admin_endpoints_require_auth(client_and_env: TestClient):
    client = client_and_env
    assert client.get("/api/vneid-otp/status").status_code == 401
    assert client.post("/api/vneid-otp/arm", json={"purpose": "x"}).status_code == 401
    assert client.post("/api/vneid-otp/disarm", json={}).status_code == 401
    assert client.get("/api/vneid-otp/wait?session_id=vneid_1234").status_code == 401
    assert client.post("/api/vneid-otp/rotate-key").status_code == 401
