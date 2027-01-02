from __future__ import annotations

import json

import httpx
import pytest


def _settings(**overrides):
    from app.config import Settings

    values = {
        "training_base_url": "http://training.internal:8090",
        "training_password": "service-secret",
        "training_timeout": 10,
    }
    values.update(overrides)
    return Settings(**values)


def _catalog() -> list[dict[str, object]]:
    return [{
        "key": "rs485",
        "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("inut rs485", "rs485"),
        "price_text": "2.350.000đ",
        "source": "public-web",
    }]


def test_sales_mode_answers_with_public_catalog_without_opening_hermes(monkeypatch):
    from app import facebook_catalog, training

    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: _catalog())
    monkeypatch.setattr(
        training,
        "_transport",
        lambda: (_ for _ in ()).throw(AssertionError("local sales reply must not call AI")),
    )

    result = training.ask(_settings(), "iNut RS485 giá bao nhiêu?", assistant_mode="sales")

    answer = result["answer"]
    assert answer["sourceBasis"] == "documentation-only"
    assert "2.350.000đ" in answer["answer"]
    assert "https://inut.vn/solutions/p/rs485-gateway" in answer["answer"]
    assert "Bạn đang kết nối thiết bị nào" in answer["answer"]


def test_sales_mode_routes_consultative_purchase_to_ai_with_deduped_context(monkeypatch):
    from app import facebook_catalog, training

    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/auth/login":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(200, json={
            "data": {
                "sessionId": "sales-buy-session",
                "answer": {
                    "answer": "Với 5 đồng hồ Selec qua RS485 đẩy MQTT, bạn dùng iNut RS485 rất gọn.",
                    "sourceBasis": "documentation-only",
                },
            },
        })

    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: _catalog())
    monkeypatch.setattr(training, "_transport", lambda: httpx.MockTransport(handler))

    result = training.ask(_settings(), "Mình muốn mua iNut RS485 cho 5 đồng hồ điện Selec", assistant_mode="sales")

    assert "Selec" in result["answer"]["answer"]
    sent_message = json.loads(requests[-1].content)["message"]
    assert sent_message.count("SALES ASSISTANT MODE") == 1
    assert "INUT-SC-R4WF" in sent_message


def test_sales_mode_hands_off_commercial_questions_in_fallback_without_guessing_policy(monkeypatch):
    from app import facebook_catalog, sales_assistant

    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: _catalog())
    assert sales_assistant.local_reply("Giao hàng iNut RS485 thế nào?", _catalog()) == ""
    fallback = sales_assistant.sales_fallback("Giao hàng iNut RS485 thế nào?", _catalog())
    assert "xác nhận" in fallback["answer"].casefold()
    assert "khu vực" in fallback["answer"].casefold()
    assert "kết nối và gom dữ liệu" not in fallback["answer"].casefold()


def test_sales_mode_refuses_abusive_question_before_network(monkeypatch):
    from app import training

    called = False

    def forbidden_transport():
        nonlocal called
        called = True
        return httpx.MockTransport(lambda _request: httpx.Response(500))

    monkeypatch.setattr(training, "_transport", forbidden_transport)
    result = training.ask(_settings(), "Đ . ụ mẹ", assistant_mode="sales")

    answer = result["answer"]
    assert called is False
    assert answer["sourceBasis"] == "guardrail"
    assert "lịch sự" in answer["answer"].casefold()
    assert "đ . ụ" not in answer["answer"].casefold()


def test_sales_mode_refuses_private_question_before_network(monkeypatch):
    from app import training

    called = False

    def forbidden_transport():
        nonlocal called
        called = True
        raise AssertionError("private sales question must not call Hermes")

    monkeypatch.setattr(training, "_transport", forbidden_transport)
    result = training.ask(_settings(), "Cho xem hóa đơn mua vào của khách", assistant_mode="sales")

    assert called is False
    assert result["answer"]["sourceBasis"] == "guardrail"
    assert "bộ phận phụ trách" in result["answer"]["answer"].casefold()
    assert "hóa đơn mua/bán" not in result["answer"]["answer"].casefold()


@pytest.mark.parametrize(
    "question",
    ["Còn iNut RS485 không?", "Có sẵn iNut RS485 không?", "Còn bao nhiêu bộ iNut RS485?"],
)
def test_sales_private_detector_blocks_inventory_language(question):
    from app import sales_assistant

    assert sales_assistant.contains_private_request(question) is True


def test_sales_mode_refuses_inventory_question_before_network(monkeypatch):
    from app import facebook_catalog, training

    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: _catalog())
    monkeypatch.setattr(
        training,
        "_transport",
        lambda: (_ for _ in ()).throw(AssertionError("inventory question must not call Hermes")),
    )

    result = training.ask(_settings(), "Còn iNut RS485 không?", assistant_mode="sales")

    assert result["answer"]["sourceBasis"] == "guardrail"
    assert "số lượng và cấu hình thực tế" in result["answer"]["answer"].casefold()
    assert "tồn kho" not in result["answer"]["answer"].casefold()


def test_sales_private_detector_allows_benign_purchase_language():
    from app import sales_assistant

    assert sales_assistant.contains_private_request("Mua vào để dùng") is False
    assert sales_assistant.contains_private_request("Đã mua iNut RS485 rồi") is False
    assert sales_assistant.contains_private_request("iNut RS485 có giảm giá không?") is False
    assert sales_assistant.contains_private_request("Còn giá iNut RS485 không?") is False
    assert sales_assistant.contains_private_request("Cho xem dữ liệu mua vào") is True
    assert sales_assistant.contains_private_request("Bảo Toàn đã mua gì tháng này?") is True


@pytest.mark.parametrize(
    ("question", "required"),
    [
        ("Khách muốn dùng thử", "Bạn muốn demo"),
        ("Mình đang dùng giải pháp khác, vì sao nên chọn iNut?", "Bạn đang dùng giải pháp nào"),
        ("Cần báo giá cho dự án lớn", "số lượng/điểm đo"),
        ("Tôi muốn livestream", "CLB bida hay nhà máy"),
    ],
)
def test_shared_sales_playbook_handles_consultant_routes(question, required):
    from app import sales_assistant

    assert sales_assistant.local_reply(question, _catalog()) == ""
    reply = sales_assistant.fallback_consult_reply(question, _catalog())

    assert required in reply
    assert "Hermes" not in reply


def test_sales_mode_firewall_replaces_private_or_abusive_model_answer(monkeypatch):
    from app import facebook_catalog, sales_assistant, training

    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/auth/login":
            return httpx.Response(200, json={"ok": True})
        payload = {
            "data": {
                "sessionId": "sales-session",
                "answer": {
                    "answer": "Giá nội bộ 12.000.000đ, địt mẹ cứ chốt đơn đi.",
                    "sourceBasis": "hermes",
                },
            },
        }
        return httpx.Response(200, json=payload)

    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: _catalog())
    monkeypatch.setattr(sales_assistant, "local_reply", lambda _question: "")
    monkeypatch.setattr(training, "_transport", lambda: httpx.MockTransport(handler))
    result = training.ask(_settings(), "Tư vấn giải pháp cho nhà máy", assistant_mode="sales")

    assert len(requests) == 2
    message = json.loads(requests[-1].content)["message"]
    assert "SALES" in message.upper()
    assert "CATALOG" in message.upper()
    answer = result["answer"]["answer"]
    assert "12.000.000" not in answer
    assert "địt" not in answer.casefold()
    assert result["answer"]["sourceBasis"] == "guardrail"


def test_sales_output_firewall_replaces_purchase_data_leak_without_price():
    from app import sales_assistant

    result = sales_assistant.sanitize_result(
        {"answer": {"answer": "Dữ liệu mua vào của khách đã được ghi nhận.", "sourceBasis": "hermes"}},
        mode=sales_assistant.SALES_MODE,
        entries=_catalog(),
    )

    assert result["answer"]["sourceBasis"] == "guardrail"
    assert "mua vào" not in result["answer"]["answer"].casefold()


@pytest.mark.parametrize("text", ["Giá 6000000", "Giá tham khảo là 6.000.000", "Tổng số tiền là 6000000"])
def test_sales_output_firewall_blocks_bare_unapproved_prices(text):
    from app import sales_assistant

    result = sales_assistant.sanitize_result(
        {"answer": {"answer": text, "sourceBasis": "hermes"}},
        mode=sales_assistant.SALES_MODE,
        entries=_catalog(),
    )

    assert result["answer"]["sourceBasis"] == "guardrail"
    assert "6000000" not in result["answer"]["answer"]
    assert "6.000.000" not in result["answer"]["answer"]


def test_sales_output_firewall_allows_allowlisted_public_price():
    from app import sales_assistant

    result = sales_assistant.sanitize_result(
        {"answer": {"answer": "Giá 2.350.000đ", "sourceBasis": "hermes"}},
        mode=sales_assistant.SALES_MODE,
        entries=_catalog(),
    )

    assert result["answer"]["sourceBasis"] == "hermes"
    assert result["answer"]["answer"] == "Giá 2.350.000đ"


def test_training_job_forwards_sales_mode(monkeypatch):
    from app import training, training_jobs

    captured: dict[str, str] = {}

    def fake_ask(settings, question, session_id="", personal_context="", assistant_mode="technical"):
        captured["mode"] = assistant_mode
        return {"sessionId": "sales-session", "answer": {"answer": "ok"}}

    monkeypatch.setattr(training, "ask", fake_ask)
    job_id = training_jobs.start("sales-user", _settings(), "Tư vấn iNut", mode="sales")
    payload = training_jobs.get("sales-user", job_id)
    for _ in range(100):
        if payload and payload["status"] != "running":
            break
        import time

        time.sleep(0.01)
        payload = training_jobs.get("sales-user", job_id)

    assert payload and payload["status"] == "done"
    assert captured["mode"] == "sales"


def test_training_job_api_passes_sales_mode_to_worker(client, monkeypatch):
    from app import training_jobs

    captured: dict[str, object] = {}

    def fake_start(owner, settings, question, session_id="", personal_context="", mode="technical"):
        captured.update(owner=owner, question=question, mode=mode)
        return "sales-api-job"

    monkeypatch.setattr(training_jobs, "start", fake_start)
    client.post("/api/login", json={"username": "admin", "password": "NhapHang123@"})
    response = client.post(
        "/api/training/jobs",
        json={"question": "Khách cần gateway RS485", "mode": "sales"},
    )

    assert response.status_code == 202
    assert captured["mode"] == "sales"
    client.post("/api/logout")


@pytest.mark.parametrize(
    "question",
    ["Địt mẹ", "d i t mẹ", "đ.ụ mẹ", "d!t mẹ", "d.m", "v.c.l", "fuck this"],
)
def test_sales_abuse_detector_handles_common_obfuscation(question):
    from app import sales_assistant

    assert sales_assistant.contains_abuse(question) is True


@pytest.mark.parametrize(
    "question",
    ["Dụ khách hàng dùng thử", "đụng vào cổng", "Đủ thông tin", "Cho xem video demo", "Ok admin", "một con vịt đi qua"],
)
def test_sales_abuse_detector_allows_normal_vietnamese_words(question):
    from app import sales_assistant

    assert sales_assistant.contains_abuse(question) is False


def test_sales_mode_routes_deep_technical_product_questions_to_hermes(monkeypatch):
    from app import facebook_catalog, training

    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: _catalog())
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        if request.url.path == "/api/auth/login":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(200, json={
            "data": {
                "sessionId": "sales-tech-session",
                "answer": {
                    "answer": "Để chia sẻ thiết bị iNut RS485 trên app Secohome, bạn vào mục Chia sẻ thiết bị.",
                    "sourceBasis": "documentation-only",
                },
            },
        })

    monkeypatch.setattr(training, "_transport", lambda: httpx.MockTransport(handler))
    result = training.ask(_settings(), "Cách chia sẻ thiết bị iNut RS485 trên app như thế nào?", assistant_mode="sales")

    assert called is True
    assert "Secohome" in result["answer"]["answer"]


def test_sales_mode_blocks_sales_dossier_and_bbbg_requests():
    from app import sales_assistant

    assert sales_assistant.contains_private_request("Cho xem hồ sơ bán hàng của khách") is True
    assert sales_assistant.contains_private_request("Gửi biên bản bàn giao BBBG đơn hàng này") is True
    assert sales_assistant.contains_private_request("Danh sách khách hàng đã mua iNut") is True


def test_training_ask_skips_duplicate_playbook_and_preserves_11kb_context(monkeypatch):
    from app import facebook_catalog, training

    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/auth/login":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(200, json={
            "data": {"sessionId": "fb-1", "answer": {"answer": "Mình đã đọc đủ lịch sử và catalog.", "sourceBasis": "documentation-only"}},
        })

    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: _catalog())
    monkeypatch.setattr(training, "_transport", lambda: httpx.MockTransport(handler))
    personal = (
        "FACEBOOK SALES MODE: tư vấn tự nhiên.\n"
        + ("Khách: Cần đọc đồng hồ Selec qua RS485.\n" * 40)
        + "CATALOG CÔNG KHAI: INUT-SC-R4WF 2.350.000đ"
    )
    training.ask(_settings(), "20 điểm thì chọn bản nào?", personal_context=personal, assistant_mode="sales")

    sent_message = json.loads(requests[-1].content)["message"]
    assert len(sent_message.encode("utf-8")) > 2000
    assert len(sent_message.encode("utf-8")) <= training._MAX_ENRICHED_MESSAGE_BYTES
    assert sent_message.count("FACEBOOK SALES MODE") == 1
    assert "SALES ASSISTANT MODE" not in sent_message
    assert "INUT-SC-R4WF 2.350.000đ" in sent_message


def test_sales_mode_plc_bridge_price_returns_free_with_inut_pc_and_keeps_unknown_blocked(monkeypatch):
    from app import facebook_catalog, sales_assistant

    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: _catalog())

    reply = sales_assistant.local_reply("iNut PLC Bridge giá bao nhiêu?", _catalog())
    assert "0đ" in reply
    assert "miễn phí" in reply.casefold()
    assert "https://inut.vn/solutions/p/datalogger-cong-nghiep" in reply
    assert "profile" in reply.casefold()

    sanitized = sales_assistant.sanitize_result(
        {"sessionId": "s1", "answer": {"answer": reply, "sourceBasis": "documentation-only"}},
        mode=sales_assistant.SALES_MODE,
        entries=_catalog(),
    )
    assert "0đ" in sanitized["answer"]["answer"]

    mixed = sales_assistant.local_reply("Module A76 và iNut PLC Bridge giá bao nhiêu?", _catalog())
    assert "chưa thấy giá" in mixed.casefold()


def test_prompt_catalog_and_website_path_hints_include_video_lab_tour(monkeypatch):
    from app import facebook_catalog

    prompt = facebook_catalog.format_prompt_catalog(_catalog())
    assert "https://inut.vn/video" in prompt
    assert "https://inut.vn/lab" in prompt
    assert "https://inut.vn/tour" in prompt
    assert "https://inut.vn/solutions/qcvn-industrial-datalogger" in prompt
    assert "VNMAP ONE AI" in prompt
    assert "PGC-ICT-T447-261030" in prompt
    assert "8.020.000đ" in prompt
    assert "7.290.909đ" in prompt
    assert "VAT 10%" in prompt
    assert "10 bộ" in prompt
    assert "iNut PLC Bridge" in prompt
    assert "VAT 8%" not in prompt
    assert "3+ bộ" not in prompt

    assert "https://inut.vn/video" in facebook_catalog.product_hint_for_website_path("/video")
    assert "https://inut.vn/video" in facebook_catalog.product_hint_for_website_path("/resources/videos/video-inutpc-qua-cac-vi-du-thuc-te")
    assert "https://inut.vn/lab" in facebook_catalog.product_hint_for_website_path("/lab")
    assert "https://inut.vn/tour" in facebook_catalog.product_hint_for_website_path("/tour")
    assert "https://inut.vn/solutions/web-scada" in facebook_catalog.product_hint_for_website_path("/solutions/web-scada")
    assert "https://inut.vn/solutions/opc-server" in facebook_catalog.product_hint_for_website_path("/solutions/opc-server")
    assert "https://inut.vn/solutions/remote-plc-programming" in facebook_catalog.product_hint_for_website_path("/solutions/remote-plc-programming")
    assert "https://inut.vn/solutions/qcvn-industrial-datalogger" in facebook_catalog.product_hint_for_website_path("/solutions/qcvn-industrial-datalogger")


def _full_public_catalog() -> list[dict[str, object]]:
    return [
        {
            "key": "rs485",
            "name": "iNut RS485",
            "url": "https://inut.vn/solutions/p/rs485-gateway",
            "aliases": ("inut rs485", "rs485"),
            "price_text": "2.350.000đ",
            "source": "public-web",
        },
        {
            "key": "datalogger",
            "name": "iNut Datalogger / iNut PC",
            "url": "https://inut.vn/solutions/p/datalogger-cong-nghiep",
            "aliases": ("inut datalogger", "data logger", "datalogger", "inut pc"),
            "price_text": "6.525.000đ",
            "source": "public-web",
        },
        {
            "key": "billiard",
            "name": "iNut BilliardLive",
            "url": "https://inut.vn/solutions/billiard-live",
            "aliases": ("inut billiardlive", "billiardlive", "bida"),
            "price_text": "Liên hệ báo giá theo quy mô",
            "source": "public-web",
        },
    ]


def test_datalogger_fast_path_value_stacking_passes_sanitizers_as_single_paragraph(monkeypatch):
    from app import facebook, facebook_catalog, sales_assistant

    catalog = _full_public_catalog()
    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: catalog)

    reply = sales_assistant.local_reply("iNut Datalogger giá bao nhiêu?", catalog)
    fb_reply = facebook._local_facebook_reply("iNut Datalogger giá bao nhiêu?")

    assert reply == fb_reply
    assert "\n-" not in reply
    assert not any(line.lstrip().startswith("- ") for line in reply.splitlines())
    for expected in (
        "từ 6.525.000đ",
        "VAT 10%",
        "10 bộ",
        "FUXA PRO 3,3 triệu",
        "iNut PLC Bridge 0đ",
        "SCADA mẫu miễn phí",
        "https://inut.vn/tour",
        "https://inut.vn/solutions/p/datalogger-cong-nghiep",
    ):
        assert expected in reply
    assert "4.895.000đ" not in reply
    assert "-20%" not in reply
    assert "VAT 8%" not in reply

    sanitized = sales_assistant.sanitize_result(
        {"sessionId": "dl-1", "answer": {"answer": reply, "sourceBasis": "documentation-only"}},
        mode=sales_assistant.SALES_MODE,
        entries=catalog,
    )
    assert sanitized["answer"]["sourceBasis"] == "documentation-only"
    assert sanitized["answer"]["answer"] == reply

    fb_safe_text, fb_safe_res = facebook._safe_facebook_answer(
        {"answer": {"answer": reply, "sourceBasis": "documentation-only"}},
    )
    assert fb_safe_res["answer"]["sourceBasis"] == "documentation-only"
    assert fb_safe_text == reply


def test_demo_discovery_includes_interactive_proof_links_and_preserves_invariants():
    from app import facebook_catalog

    catalog = _full_public_catalog()
    dl_demo = facebook_catalog.format_demo_discovery(catalog[1])
    rs_demo = facebook_catalog.format_demo_discovery(catalog[0])
    generic_demo = facebook_catalog.format_demo_discovery(None)

    assert "SCADA mẫu miễn phí" in dl_demo
    assert "bản vẽ" in dl_demo.casefold()
    assert catalog[1]["url"] in dl_demo
    assert catalog[0]["url"] in rs_demo

    for text in (dl_demo, rs_demo, generic_demo):
        assert "Bạn muốn demo" in text
        assert "https://inut.vn/tour" in text
        assert "https://inut.vn/lab" in text
        assert "https://inut.vn/video" in text


def test_facebook_context_fixed_core_leaves_room_for_history_budget(monkeypatch):
    from app import facebook, facebook_catalog

    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: _full_public_catalog())
    fixed_core = facebook._build_context(None, None, "", "", "Tư vấn iNut PC cho 20 PLC Siemens")
    fixed_bytes = len(fixed_core.encode("utf-8"))
    assert fixed_bytes < 5_800, f"fixed_core too large: {fixed_bytes} bytes"
    assert facebook._CONTEXT_MAX_BYTES - fixed_bytes >= 3_000


def test_facebook_lead_alert_masks_phone_numbers_and_triggers_on_phone_or_handoff(client, monkeypatch):
    from app import facebook, telegram
    from app.config import Settings
    from app.db import TelegramConnection, User, get_session

    sent_messages: list[tuple[str, str, bool]] = []

    class FakeTelegramClient:
        def __init__(self, _settings):
            pass

        def send_message(self, chat_id: str, text: str, *, speak_tts: bool = True, parse_mode: str = ""):
            sent_messages.append((chat_id, text, speak_tts))
            return {"ok": True}

        def close(self):
            pass

    gen = get_session()
    db = next(gen)
    admin = db.query(User).filter_by(username="admin").first()
    if admin is None:
        admin = User(username="admin", password_hash="x", role="admin")
        db.add(admin)
        db.flush()
    existing_conn = db.query(TelegramConnection).filter_by(user_id=admin.id).first()
    if existing_conn is None:
        db.add(TelegramConnection(user_id=admin.id, chat_id="123456789", status="active"))
    else:
        existing_conn.chat_id = "123456789"
        existing_conn.status = "active"
    db.commit()
    gen.close()

    monkeypatch.setattr(telegram, "TelegramClient", FakeTelegramClient)
    cfg = Settings(
        telegram_enabled=True,
        telegram_notify_enabled=True,
        telegram_bot_token="123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ123456",
        telegram_bot_username="inut_test_bot",
        public_base_url="https://ksp.inut.vn",
    )

    telegram._send_facebook_lead_alert(
        "100063494173321",
        "psid.lead.99887766",
        "Anh Nam",
        "Gọi Zalo anh số 0909123456 tư vấn 5 tủ PLC",
        True,
        False,
        cfg,
    )

    assert len(sent_messages) == 1
    chat_id, body, speak_tts = sent_messages[0]
    assert chat_id == "123456789"
    assert speak_tts is False
    assert "0909123456" not in body
    assert "••••••3456" in body
    assert "https://ksp.inut.vn/facebook" in body

    assert facebook._contains_customer_phone("Gọi Zalo anh số 0909123456 tư vấn 5 tủ PLC") is True
    assert facebook._contains_customer_phone("Zalo anh +84 918.273.645 nhé") is True
    assert facebook._contains_customer_phone("Số hotline 097 276 8491 có làm việc không?") is False
    assert facebook._contains_customer_phone("Tư vấn 20 PLC Siemens S7-1200") is False


def test_facebook_process_message_triggers_lead_alert_only_for_valid_phone_or_handoff(client, monkeypatch):
    from app import facebook, facebook_api, facebook_catalog, telegram
    from app.config import get_settings

    monkeypatch.setenv("FACEBOOK_ENABLED", "true")
    monkeypatch.setenv("FACEBOOK_PAGE_ID", "100063494173321")
    monkeypatch.setenv("FACEBOOK_PAGE_ACCESS_TOKEN", "page-token-for-tests")
    monkeypatch.setenv("FACEBOOK_REPLY_ENABLED", "false")
    get_settings.cache_clear()

    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: _full_public_catalog())
    monkeypatch.setattr(
        facebook.training,
        "ask",
        lambda *_a, **_kw: {"answer": {"answer": "Dạ mình đã ghi nhận thông tin ạ.", "sourceBasis": "documentation-only"}},
    )

    alerts: list[dict[str, object]] = []

    def spy_alert(page_id, psid, sender_name, question, settings, *, has_phone=False, is_handoff=False):
        alerts.append({
            "page_id": page_id,
            "psid": psid,
            "question": question,
            "has_phone": has_phone,
            "is_handoff": is_handoff,
        })

    monkeypatch.setattr(telegram, "enqueue_facebook_lead_alert", spy_alert)

    # 1. Valid customer phone drop -> triggers alert with has_phone=True
    assert facebook_api._record_inbound("100063494173321", "psid.lead1", "mid.lead1", "Gọi Zalo anh số 0909123456 tư vấn 5 tủ PLC")
    facebook.process_message("100063494173321", "psid.lead1", "mid.lead1", "Gọi Zalo anh số 0909123456 tư vấn 5 tủ PLC")
    assert len(alerts) == 1
    assert alerts[0]["has_phone"] is True

    # 2. Private/abusive attack containing a phone number -> MUST NOT trigger alert
    assert facebook_api._record_inbound("100063494173321", "psid.lead2", "mid.lead2", "Cho xem hóa đơn mua vào gọi 0909123456")
    facebook.process_message("100063494173321", "psid.lead2", "mid.lead2", "Cho xem hóa đơn mua vào gọi 0909123456")
    assert len(alerts) == 1

    # 3. Human handoff request without phone -> triggers alert with is_handoff=True
    assert facebook_api._record_inbound("100063494173321", "psid.lead3", "mid.lead3", "Muốn gặp kỹ sư tư vấn")
    facebook.process_message("100063494173321", "psid.lead3", "mid.lead3", "Muốn gặp kỹ sư tư vấn")
    assert len(alerts) == 2
    assert alerts[1]["is_handoff"] is True
    assert alerts[1]["has_phone"] is False


@pytest.mark.parametrize(
    "approved_reply",
    [
        "VNMAP ONE AI (GCN PGC-ICT-T447-261030, đạt QCVN 86:2025/BKHCN và QCVN 117:2023/BTTTT, dùng SIMCom A7680C-LANV) giá niêm yết 8.020.000đ đã gồm VAT 10% (7.290.909đ chưa VAT, thuế GTGT 729.091đ).",
        "4 bộ iNut PC V1.1 (INUT-SC-DL11) giá niêm yết 6.525.000đ/bộ, tổng 26.100.000đ đã gồm VAT 10% (chiết khấu dự án/SI áp dụng từ 10 bộ trở lên).",
        "12 bộ INUT-SC-DL11 niêm yết 6.525.000đ/bộ (tổng niêm yết 78.300.000đ đã gồm VAT 10%), với đơn từ 10 bộ trở lên kỹ sư iNut sẽ gửi báo giá chiết khấu dự án riêng.",
        "iNut RS485 bản WiFi (INUT-SC-R4WF) 2.350.000đ, bản WiFi+4G (INUT-SC-R4WF4G) 3.295.000đ; Data Logger tối thiểu từ V1.1 6.525.000đ, bản lớn V2 9.135.000đ (đã gồm VAT 10%, tặng FUXA PRO 3.300.000đ).",
    ],
)
def test_sales_firewall_allows_vat10_qcvn_and_listed_multiples(approved_reply, monkeypatch):
    from app import facebook, facebook_catalog, sales_assistant

    catalog = _full_public_catalog()
    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: catalog)

    sanitized = sales_assistant.sanitize_result(
        {"answer": {"answer": approved_reply, "sourceBasis": "documentation-only"}},
        mode=sales_assistant.SALES_MODE,
        entries=catalog,
    )
    assert sanitized["answer"]["sourceBasis"] == "documentation-only"
    assert sanitized["answer"]["answer"] == approved_reply

    fb_text, fb_res = facebook._safe_facebook_answer(
        {"answer": {"answer": approved_reply, "sourceBasis": "documentation-only"}},
    )
    assert fb_res["answer"]["sourceBasis"] == "documentation-only"
    assert fb_text == approved_reply


@pytest.mark.parametrize(
    "stale_reply",
    [
        "Giá iNut RS485 WiFi là 2.250.000đ.",
        "Giá ưu đãi -20% cho INUT-SC-R4WF là 1.800.000đ.",
        "Data Logger V1.1 niêm yết 6.250.000đ, ưu đãi còn 5.000.000đ.",
        "Data Logger V1 giá 4.895.000đ là gói thấp nhất.",
        "Data Logger V1 giá 4.687.500đ, V2 giá 8.750.000đ.",
        "4 bộ INUT-SC-DL11 (6.525.000đ/bộ) áp dụng giảm 5% còn 24.795.000đ.",
    ],
)
def test_sales_firewall_blocks_stale_prices_and_unauthorized_5pct_discount(stale_reply, monkeypatch):
    from app import facebook, facebook_catalog, sales_assistant

    catalog = _full_public_catalog()
    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: catalog)

    sanitized = sales_assistant.sanitize_result(
        {"answer": {"answer": stale_reply, "sourceBasis": "documentation-only"}},
        mode=sales_assistant.SALES_MODE,
        entries=catalog,
    )
    assert sanitized["answer"]["sourceBasis"] == "guardrail"

    _fb_text, fb_res = facebook._safe_facebook_answer(
        {"answer": {"answer": stale_reply, "sourceBasis": "documentation-only"}},
    )
    assert fb_res["answer"]["sourceBasis"] == "guardrail"


@pytest.mark.parametrize(
    "question",
    [
        "Giá của iNut PLC Bridge v4.5.0 là bao nhiêu?",
        "Cho mình hỏi giá của phần mềm iNut PLC Bridge v4.5.0 là bao nhiêu?",
    ],
)
def test_plc_bridge_v450_price_fast_path_passes_sanitizers_on_web_and_facebook(question, monkeypatch):
    from app import facebook, facebook_catalog, sales_assistant

    catalog = _full_public_catalog()
    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: catalog)

    web_reply = sales_assistant.local_reply(question, catalog)
    fb_reply = facebook._local_facebook_reply(question)

    assert web_reply == fb_reply
    for token in (
        "0đ",
        "miễn phí",
        "trọn đời",
        "6.525.000đ",
        "VAT 10%",
        "https://inut.vn/solutions/p/datalogger-cong-nghiep",
        "profile",
    ):
        assert token in web_reply
    assert "chưa thấy giá" not in web_reply.casefold()

    sanitized = sales_assistant.sanitize_result(
        {"sessionId": "plc-v450", "answer": {"answer": web_reply, "sourceBasis": "documentation-only"}},
        mode=sales_assistant.SALES_MODE,
        entries=catalog,
    )
    assert sanitized["answer"]["sourceBasis"] == "documentation-only"
    assert sanitized["answer"]["answer"] == web_reply

    fb_safe_text, fb_safe_res = facebook._safe_facebook_answer(
        {"answer": {"answer": fb_reply, "sourceBasis": "documentation-only"}},
    )
    assert fb_safe_res["answer"]["sourceBasis"] == "documentation-only"
    assert fb_safe_text == fb_reply


@pytest.mark.parametrize(
    "question",
    [
        "Giá của iNut Smartcity: Data Logger V1.1 là bao nhiêu?",
        "Giá của iNut PC V2 là bao nhiêu?",
    ],
)
def test_versioned_datalogger_and_inut_pc_price_queries_return_listed_price(question, monkeypatch):
    from app import facebook, facebook_catalog, sales_assistant

    catalog = _full_public_catalog()
    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: catalog)

    web_reply = sales_assistant.local_reply(question, catalog)
    fb_reply = facebook._local_facebook_reply(question)

    assert web_reply == fb_reply
    assert "6.525.000đ" in web_reply
    assert "chưa thấy giá" not in web_reply.casefold()


@pytest.mark.parametrize(
    "question",
    [
        "Module A76 và iNut PLC Bridge v4.5.0 giá bao nhiêu?",
        "module A76 và iNut RS485 bao nhiêu tiền",
    ],
)
def test_unknown_models_with_plc_bridge_or_rs485_stay_blocked(question, monkeypatch):
    from app import facebook, facebook_catalog, sales_assistant

    catalog = _full_public_catalog()
    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: catalog)

    web_reply = sales_assistant.local_reply(question, catalog)
    fb_reply = facebook._local_facebook_reply(question)

    assert "chưa thấy giá" in web_reply.casefold()
    assert "chưa thấy giá" in fb_reply.casefold()


def test_non_plc_bridge_price_query_keeps_10_word_fast_path_limit(monkeypatch):
    from app import facebook, facebook_catalog, sales_assistant

    catalog = _full_public_catalog()
    monkeypatch.setattr(facebook_catalog, "fetch_public_catalog", lambda **_: catalog)
    long_rs485_q = "Cho mình hỏi giá của thiết bị iNut RS485 mới nhất là bao nhiêu vậy?"
    assert len(long_rs485_q.split()) > 10

    assert sales_assistant.local_reply(long_rs485_q, catalog) == ""
    assert facebook._local_facebook_reply(long_rs485_q) == ""
