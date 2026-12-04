from __future__ import annotations

import hashlib
import hmac
import json
import time


def _canonical(method: str, path: str, timestamp: str, nonce: str, body: bytes) -> bytes:
    digest = hashlib.sha256(body).hexdigest()
    return f"{method.upper()}\n{path}\n{timestamp}\n{nonce}\n{digest}".encode()


TEST_SECRET = "public-secret-1234567890-abcdef12"


def _signed(client, method: str, path: str, payload=None, secret: str = TEST_SECRET, nonce: str | None = None):
    body = b"" if payload is None else json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    timestamp = str(int(time.time()))
    nonce = nonce or f"nonce-{timestamp}-{id(body)}"
    signature = hmac.new(secret.encode(), _canonical(method, path, timestamp, nonce, body), hashlib.sha256).hexdigest()
    headers = {
        "X-iNut-Training-Client": "inut-website",
        "X-iNut-Training-Timestamp": timestamp,
        "X-iNut-Training-Nonce": nonce,
        "X-iNut-Training-Signature": signature,
        "Content-Type": "application/json",
    }
    return client.request(method, path, content=body, headers=headers)


def _configure(monkeypatch):
    monkeypatch.setenv("PUBLIC_TRAINING_HMAC_SECRET", TEST_SECRET)
    monkeypatch.setenv("PUBLIC_TRAINING_ENABLED", "true")
    from app.config import get_settings

    get_settings.cache_clear()


def test_public_session_requires_hmac_and_stores_phone_encrypted(client, monkeypatch):
    _configure(monkeypatch)
    rejected = client.post("/internal/public-training/sessions", json={"phone": "0912345678", "consent": True})
    assert rejected.status_code == 401

    created = _signed(client, "POST", "/internal/public-training/sessions", {
        "phone": "0912345678", "locale": "vi", "consent": True, "websitePath": "/vi/news",
    })
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["sessionToken"]
    assert body["phoneLast4"] == "5678"
    assert "0912345678" not in created.text

    from app.db import TrainingPublicSession, get_session

    gen = get_session()
    db = next(gen)
    row = db.get(TrainingPublicSession, body["sessionId"])
    assert row is not None
    assert row.phone_ciphertext and row.phone_hash and row.phone_last4 == "5678"
    assert "0912345678" not in row.phone_ciphertext
    gen.close()


def test_public_session_can_be_restored_without_revealing_phone(client, monkeypatch):
    _configure(monkeypatch)
    created = _signed(client, "POST", "/internal/public-training/sessions", {
        "phone": "0912345678", "locale": "vi", "consent": True,
    })
    session = created.json()

    restored = _signed(
        client,
        "GET",
        f"/internal/public-training/sessions?sessionToken={session['sessionToken']}",
    )

    assert restored.status_code == 200, restored.text
    assert restored.json() == {
        "sessionId": session["sessionId"],
        "phoneLast4": "5678",
        "locale": "vi",
    }
    assert "0912345678" not in restored.text


def test_public_session_rejects_invalid_consent_phone_and_replay(client, monkeypatch):
    _configure(monkeypatch)
    invalid_phone = _signed(client, "POST", "/internal/public-training/sessions", {
        "phone": "123", "locale": "vi", "consent": True,
    })
    assert invalid_phone.status_code == 400

    invalid_consent = _signed(client, "POST", "/internal/public-training/sessions", {
        "phone": "0912345678", "locale": "vi", "consent": False,
    })
    assert invalid_consent.status_code == 400

    nonce = "replay-fixed"
    first = _signed(client, "POST", "/internal/public-training/sessions", {
        "phone": "0912345678", "locale": "vi", "consent": True,
    }, nonce=nonce)
    second = _signed(client, "POST", "/internal/public-training/sessions", {
        "phone": "0912345678", "locale": "vi", "consent": True,
    }, nonce=nonce)
    assert first.status_code == 201
    assert second.status_code == 401


def test_public_training_rejects_malformed_content_length(client, monkeypatch):
    _configure(monkeypatch)
    response = client.post(
        "/internal/public-training/sessions",
        content=b"{}",
        headers={"Content-Length": "not-a-number"},
    )
    assert response.status_code == 400


def test_public_question_is_scoped_to_session_and_sanitizes_internal_urls(client, monkeypatch):
    _configure(monkeypatch)
    session = _signed(client, "POST", "/internal/public-training/sessions", {
        "phone": "0912345678", "locale": "vi", "consent": True,
    }).json()

    from app import public_training_jobs

    monkeypatch.setattr(public_training_jobs, "start", lambda **kwargs: kwargs["job_id"])
    question = _signed(client, "POST", "/internal/public-training/questions", {
        "sessionToken": session["sessionToken"], "question": "FRPC là gì?", "locale": "vi",
    })
    assert question.status_code == 202, question.text
    job_id = question.json()["jobId"]

    from app import public_training_jobs as jobs

    monkeypatch.setattr(jobs, "get", lambda **kwargs: {
        "status": "done",
        "stage": "Hoàn tất",
        "result": {
            "sessionId": "hermes-session",
            "answer": {
                "answer": "Xem https://ksp-pdf-signer.p2p.inut.io.vn/training/help#frpc",
                "documentationEvidence": [{
                    "title": "FRPC", "url": "https://ksp-pdf-signer.p2p.inut.io.vn/training/help#frpc",
                }],
            },
        },
    })
    status = _signed(client, "GET", f"/internal/public-training/questions/{job_id}?sessionToken={session['sessionToken']}")
    assert status.status_code == 200
    text = status.text
    assert "ksp-pdf-signer.p2p.inut.io.vn" not in text
    assert "https://inut.vn/help#frpc" in text

    wrong_session = _signed(client, "GET", f"/internal/public-training/questions/{job_id}?sessionToken=wrong")
    assert wrong_session.status_code == 401


def test_admin_can_manage_public_leads_and_reveal_phone_with_audit(client, monkeypatch):
    _configure(monkeypatch)
    session = _signed(client, "POST", "/internal/public-training/sessions", {
        "phone": "0912345678", "locale": "en", "consent": True,
    }).json()
    from app.db import get_session, TrainingPublicQuery

    gen = get_session()
    db = next(gen)
    db.add(TrainingPublicQuery(
        job_id="admin-job", session_id=session["sessionId"], question="What is FRPC?",
        answer_json=json.dumps({"answer": "A"}), status="done",
    ))
    db.commit()
    gen.close()

    client.post("/api/login", json={"username": "admin", "password": "NhapHang123@"})
    listing = client.get("/api/training/public-leads")
    assert listing.status_code == 200
    assert listing.json()["items"][0]["phone"] == "••••••5678"

    detail = client.get(f"/api/training/public-leads/{session['sessionId']}?reveal=true")
    assert detail.status_code == 200
    assert detail.json()["phone"] == "0912345678"

    # Hermes jobs created before the admin transcript contract was normalized
    # store the full response as {"answer": {"answer": "..."}}.
    nested = db.query(TrainingPublicQuery).filter_by(job_id="admin-job").one()
    nested.answer_json = json.dumps({"sessionId": "legacy", "answer": {"answer": "A"}})
    db.commit()
    normalized = client.get(f"/api/training/public-leads/{session['sessionId']}")
    assert normalized.status_code == 200
    assert normalized.json()["queries"][0]["answer"]["answer"] == "A"

    updated = client.patch(f"/api/training/public-leads/{session['sessionId']}", json={"status": "qualified", "note": "Gọi lại"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "qualified"

    deleted = client.delete(f"/api/training/public-leads/{session['sessionId']}")
    assert deleted.status_code == 200
    assert client.get(f"/api/training/public-leads/{session['sessionId']}").status_code == 404


def test_public_training_job_injects_prior_conversation_history_and_resumes_session(client, monkeypatch):
    _configure(monkeypatch)
    session = _signed(client, "POST", "/internal/public-training/sessions", {
        "phone": "0912345678", "locale": "vi", "consent": True,
    }).json()
    from app import public_training_jobs, training
    from app.config import get_settings
    from app.db import TrainingPublicQuery, get_session

    gen = get_session()
    db = next(gen)
    db.add_all([
        TrainingPublicQuery(
            job_id="turn-1",
            session_id=session["sessionId"],
            question="Tôi cần kết nối 5 đồng hồ điện RS485",
            answer_json=json.dumps({"answer": {"answer": "Bạn có thể dùng iNut RS485 đọc Modbus RTU. Đồng hồ của bạn hãng nào?"}}),
            status="done",
        ),
        TrainingPublicQuery(
            job_id="turn-2",
            session_id=session["sessionId"],
            question="Đồng hồ Selec, kéo dây khoảng 100m thì cấu hình sao?",
            status="running",
        ),
    ])
    db.commit()
    gen.close()

    captured: dict[str, str] = {}

    def fake_ask(settings, question, session_id="", personal_context="", assistant_mode="technical"):
        captured["question"] = question
        captured["session_id"] = session_id
        captured["personal_context"] = personal_context
        captured["assistant_mode"] = assistant_mode
        return {
            "sessionId": session_id,
            "answer": {
                "answer": "Với đồng hồ Selec kéo dây 100m qua iNut RS485, bạn đấu A-B xoắn đôi chống nhiễu và cấu hình Baudrate 9600.",
                "sourceBasis": "documentation-only",
            },
        }

    monkeypatch.setattr(training, "ask", fake_ask)
    public_training_jobs._run(
        "turn-2",
        public_training_jobs.public_training_token_hash(session["sessionToken"]),
        session["sessionToken"],
        get_settings(),
        "Đồng hồ Selec, kéo dây khoảng 100m thì cấu hình sao?",
        "",
    )

    assert captured["assistant_mode"] == "sales"
    assert captured["session_id"].startswith("public-")
    assert "Tôi cần kết nối 5 đồng hồ điện RS485" in captured["personal_context"]
    assert "Bạn có thể dùng iNut RS485 đọc Modbus RTU" in captured["personal_context"]

    history = _signed(
        client,
        "GET",
        f"/internal/public-training/history?sessionToken={session['sessionToken']}&limit=200",
    )
    assert history.status_code == 200
    assert len(history.json()["items"]) == 2


def test_public_question_forwards_website_path_and_locale_to_sales_context(client, monkeypatch):
    _configure(monkeypatch)
    session = _signed(client, "POST", "/internal/public-training/sessions", {
        "phone": "0912345678", "locale": "en", "consent": True,
    }).json()
    from app import facebook_catalog, public_training_jobs, training
    from app.config import get_settings

    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: [{
        "key": "rs485", "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("rs485",), "price_text": "2.250.000đ", "source": "public-web",
    }])

    captured_start: dict[str, object] = {}

    def spy_start(**kwargs):
        captured_start.update(kwargs)
        return kwargs["job_id"]

    monkeypatch.setattr(public_training_jobs, "start", spy_start)
    created = _signed(client, "POST", "/internal/public-training/questions", {
        "sessionToken": session["sessionToken"],
        "question": "Can this read 5 Selec power meters over Modbus RTU?",
        "locale": "en",
        "websitePath": "/solutions/p/rs485-gateway",
    })
    assert created.status_code == 202
    assert captured_start["website_path"] == "/solutions/p/rs485-gateway"
    assert captured_start["locale"] == "en"

    captured_ask: dict[str, str] = {}

    def fake_ask(settings, question, session_id="", personal_context="", assistant_mode="technical"):
        captured_ask.update(personal_context=personal_context, assistant_mode=assistant_mode)
        return {"sessionId": session_id, "answer": {"answer": "Yes, iNut RS485 supports Modbus RTU.", "sourceBasis": "documentation-only"}}

    monkeypatch.setattr(training, "ask", fake_ask)
    public_training_jobs._run(
        str(captured_start["job_id"]),
        public_training_jobs.public_training_token_hash(session["sessionToken"]),
        session["sessionToken"],
        get_settings(),
        "Can this read 5 Selec power meters over Modbus RTU?",
        "",
        website_path="/solutions/p/rs485-gateway",
        locale="en",
    )

    ctx = captured_ask["personal_context"]
    assert captured_ask["assistant_mode"] == "sales"
    assert "WEB_SESSION_HAS_PHONE: true" in ctx
    assert "/solutions/p/rs485-gateway" in ctx
    assert "LOCALE: en" in ctx
    assert "INUT-SC-R4WF" in ctx
    assert "hermes" not in ctx.casefold()


def test_public_training_job_returns_grounded_fallback_and_alerts_on_upstream_error(client, monkeypatch):
    _configure(monkeypatch)
    session = _signed(client, "POST", "/internal/public-training/sessions", {
        "phone": "0912345678", "locale": "vi", "consent": True,
    }).json()
    from app import facebook_catalog, public_training_jobs, telegram, training
    from app.config import get_settings
    from app.db import TrainingPublicQuery, get_session

    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: [{
        "key": "rs485", "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("rs485",), "price_text": "2.250.000đ", "source": "public-web",
    }])
    gen = get_session()
    db = next(gen)
    db.add(TrainingPublicQuery(
        job_id="orchid-fallback-job",
        session_id=session["sessionId"],
        question="Mình có khách hàng trồng Lan hồ điệp muốn quan sát nhiệt độ và độ ẩm trên điện thoại",
        status="running",
    ))
    db.commit()
    gen.close()

    alerts: list[tuple[str, str]] = []
    monkeypatch.setattr(
        training, "ask",
        lambda *_a, **_kw: (_ for _ in ()).throw(training.TrainingError("Tro ly iNut loi ket noi (HTTP 502)")),
    )
    monkeypatch.setattr(
        telegram, "enqueue_assistant_error_alert",
        lambda channel, error, preview, settings, ref="": alerts.append((channel, error)),
    )

    public_training_jobs._run(
        "orchid-fallback-job",
        public_training_jobs.public_training_token_hash(session["sessionToken"]),
        session["sessionToken"],
        get_settings(),
        "Mình có khách hàng trồng Lan hồ điệp muốn quan sát nhiệt độ và độ ẩm trên điện thoại",
        "",
    )

    assert alerts and alerts[0][0] == "web"
    status_resp = _signed(
        client, "GET",
        f"/internal/public-training/questions/orchid-fallback-job?sessionToken={session['sessionToken']}",
    )
    assert status_resp.status_code == 200
    body = status_resp.json()
    assert body["status"] == "done"
    answer_text = body["result"]["answer"]["answer"]
    assert "097 276 8491" in answer_text
    assert "hermes" not in json.dumps(body, ensure_ascii=False).casefold()
