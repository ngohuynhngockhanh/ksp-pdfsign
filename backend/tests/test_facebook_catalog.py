from __future__ import annotations

import httpx
import pytest


def test_public_catalog_has_exactly_three_allowlisted_web_products(monkeypatch):
    from app import facebook_catalog

    pages = {
        "https://inut.vn/solutions/p/rs485-gateway": "Giá niêm yết từ <strong>2.350.000<!-- -->đ</strong>",
        "https://inut.vn/solutions/p/datalogger-cong-nghiep": "Giá niêm yết từ <strong>4.895.000<!-- -->đ</strong>",
        "https://inut.vn/solutions/billiard-live": "Khảo sát &amp; báo giá theo quy mô CLB",
    }

    def fake_get(url, **kwargs):
        assert url in pages
        return httpx.Response(200, request=httpx.Request("GET", url), text=pages[url])

    monkeypatch.setattr(facebook_catalog.httpx, "get", fake_get)
    facebook_catalog.clear_cache()
    entries = facebook_catalog.fetch_public_catalog(force=True)

    assert len(entries) == 3
    assert {entry["url"] for entry in entries} == set(pages)
    assert entries[0]["price_text"] == "2.350.000đ"
    # Datalogger consultation minimum is V1.1 (6.525.000đ), flooring legacy V1 (4.895.000đ)
    assert entries[1]["price_text"] == "6.525.000đ"
    assert entries[2]["price_text"] == "Liên hệ báo giá theo quy mô"


def test_public_catalog_never_falls_back_to_internal_price(monkeypatch):
    from app import facebook_catalog

    def failed_get(url, **kwargs):
        raise httpx.ConnectError("offline", request=httpx.Request("GET", url))

    monkeypatch.setattr(facebook_catalog.httpx, "get", failed_get)
    facebook_catalog.clear_cache()
    entries = facebook_catalog.fetch_public_catalog(force=True)

    assert len(entries) == 3
    assert all(entry["price_text"] == "Chưa đọc được giá công khai" for entry in entries)
    assert all("nội bộ" not in entry["price_text"].casefold() for entry in entries)


def test_matching_products_rejects_internal_inventory_names():
    from app import facebook_catalog

    entries = [{
        "key": "rs485",
        "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("inut rs485", "rs485"),
        "price_text": "2.350.000đ",
        "source": "public-web",
    }]

    assert facebook_catalog.matching_products("module A76 bao nhiêu tiền", entries) == []
    assert facebook_catalog.matching_products("iNut RS485 bao nhiêu tiền", entries) == entries


def test_matching_products_uses_product_boundaries_and_common_aliases():
    from app import facebook_catalog

    entries = [{
        "key": "rs485",
        "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("inut rs485", "rs485", "rs 485"),
        "price_text": "2.350.000đ",
        "source": "public-web",
    }, {
        "key": "billiard",
        "name": "iNut BilliardLive",
        "url": "https://inut.vn/solutions/billiard-live",
        "aliases": ("inut billiardlive", "billiardlive", "billiard live"),
        "price_text": "Liên hệ báo giá theo quy mô",
        "source": "public-web",
    }]

    assert facebook_catalog.matching_products("rs485a bao nhiêu tiền", entries) == []
    assert facebook_catalog.matching_products("Billiard Live bao nhiêu tiền", entries) == [entries[1]]


def test_generic_livestream_does_not_guess_billiard_product():
    from app import facebook_catalog

    entries = [{
        "key": "billiard",
        "name": "iNut BilliardLive",
        "url": "https://inut.vn/solutions/billiard-live",
        "aliases": ("inut billiardlive", "billiardlive", "billiard live", "billiard", "bida", "check var"),
        "price_text": "Liên hệ báo giá theo quy mô",
        "source": "public-web",
    }]

    assert facebook_catalog.matching_products("Tôi muốn livestream", entries) == []
    assert facebook_catalog.suggested_products("Tôi muốn livestream", entries) == []
    assert [item["key"] for item in facebook_catalog.suggested_products("Livestream CLB bida", entries)] == ["billiard"]


def test_catalog_formatters_ignore_non_allowlisted_entries():
    from app import facebook_catalog

    entries = [{
        "key": "internal",
        "name": "Module A76",
        "url": "https://ksp-pdf-signer.p2p.inut.io.vn/api/inventory",
        "aliases": ("module a76",),
        "price_text": "9.999.999đ",
        "source": "internal-db",
    }]

    assert facebook_catalog.matching_products("module A76 giá", entries) == []
    assert "Module A76" not in facebook_catalog.format_catalog(entries)
    assert "9.999.999" not in facebook_catalog.format_matches(entries)


def test_public_price_query_detects_mixed_unknown_product_terms():
    from app import facebook_catalog

    assert facebook_catalog.has_unknown_price_terms("module A76 và iNut RS485 bao nhiêu tiền")
    assert not facebook_catalog.has_unknown_price_terms("mua iNut RS485 bao nhiêu tiền")
    assert not facebook_catalog.has_unknown_price_terms("iNut Datalogger giá niêm yết")


def test_sales_catalog_uses_benefit_led_copy_and_one_discovery_prompt():
    from app import facebook_catalog

    entries = [{
        "key": "rs485",
        "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("inut rs485", "rs485"),
        "price_text": "2.350.000đ",
        "source": "public-web",
    }]

    reply = facebook_catalog.format_sales_catalog(entries)

    assert "kết nối" in reply.casefold()
    assert "https://inut.vn/solutions/p/rs485-gateway" in reply
    assert "Bạn đang giải quyết" in reply
    assert "bao nhiêu thiết bị" not in reply
    assert "thời gian nào" not in reply


def test_sales_price_reply_adds_public_price_and_qualification_question():
    from app import facebook_catalog

    entries = [{
        "key": "rs485",
        "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("inut rs485", "rs485"),
        "price_text": "2.350.000đ",
        "source": "public-web",
    }]

    reply = facebook_catalog.format_matches(entries)

    assert "từ 2.350.000đ" in reply
    assert "Bạn đang kết nối thiết bị nào" in reply


def test_price_discovery_is_consultative_for_vague_price_question():
    from app import facebook_catalog

    entries = [{
        "key": "rs485",
        "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("inut rs485", "rs485"),
        "price_text": "2.350.000đ",
        "source": "public-web",
    }, {
        "key": "datalogger",
        "name": "iNut Datalogger / iNut PC",
        "url": "https://inut.vn/solutions/p/datalogger-cong-nghiep",
        "aliases": ("inut datalogger", "datalogger"),
        "price_text": "6.525.000đ",
        "source": "public-web",
    }]

    reply = facebook_catalog.format_price_discovery(entries)

    assert "cần biết bạn đang hỏi sản phẩm nào" in reply
    assert "iNut RS485" in reply
    assert "Datalogger" in reply
    assert "chỉ tra giá công khai" not in reply.casefold()


def test_unknown_product_price_returns_warm_staff_handoff():
    from app import facebook_catalog

    reply = facebook_catalog.format_unknown_product_price("Module A76 bao nhiêu tiền?")

    assert "chưa thấy giá" in reply.casefold()
    assert "nhân viên iNut" in reply
    assert "xác nhận" in reply
    assert "hóa đơn" not in reply.casefold()


def test_product_consultation_and_link_are_benefit_led_without_unrequested_price():
    from app import facebook_catalog

    entry = {
        "key": "datalogger",
        "name": "iNut Datalogger / iNut PC",
        "url": "https://inut.vn/solutions/p/datalogger-cong-nghiep",
        "aliases": ("inut datalogger", "datalogger"),
        "price_text": "6.525.000đ",
        "source": "public-web",
    }

    consultation = facebook_catalog.format_product_consultation(entry)
    link = facebook_catalog.format_product_link(entry)

    assert "thu thập, lưu trữ và xử lý dữ liệu" in consultation
    assert entry["url"] in consultation
    assert "4.895.000" not in consultation
    assert "6.525.000" not in consultation
    assert "phù hợp nếu bạn cần" not in consultation
    assert "Bạn xem thông tin tại" not in consultation
    assert entry["url"] in link
    assert "Mình gửi bạn link" in link


def test_consultation_echoes_the_customer_problem_instead_of_a_brochure():
    from app import facebook_catalog

    entry = {
        "key": "datalogger",
        "name": "iNut Datalogger / iNut PC",
        "url": "https://inut.vn/solutions/p/datalogger-cong-nghiep",
        "aliases": ("inut datalogger", "datalogger"),
        "price_text": "6.525.000đ",
        "source": "public-web",
    }

    reply = facebook_catalog.format_product_consultation(
        entry, question="Mình cần kết nối PLC Siemens khoảng 20 máy",
    )

    assert "PLC Siemens" in reply
    assert "20 máy" in reply
    assert "phù hợp nếu bạn cần" not in reply
    assert "thường dùng cho" not in reply
    assert "mình" in reply.casefold()


def test_problem_hook_prefers_device_scale_over_an_earlier_count():
    from app import facebook_catalog

    entry = {
        "key": "datalogger",
        "name": "iNut Datalogger / iNut PC",
        "url": "https://inut.vn/solutions/p/datalogger-cong-nghiep",
        "aliases": ("inut datalogger", "datalogger"),
        "price_text": "6.525.000đ",
        "source": "public-web",
    }

    reply = facebook_catalog.format_product_consultation(
        entry, question="Mình có 3 cái cảm biến, cần kết nối PLC Siemens khoảng 20 máy",
    )

    assert "PLC Siemens" in reply
    assert "20 máy" in reply
    assert "3 cái" not in reply


def test_problem_hook_understands_unaccented_messenger_vietnamese():
    from app import facebook_catalog

    entry = {
        "key": "datalogger",
        "name": "iNut Datalogger / iNut PC",
        "url": "https://inut.vn/solutions/p/datalogger-cong-nghiep",
        "aliases": ("inut datalogger", "datalogger"),
        "price_text": "6.525.000đ",
        "source": "public-web",
    }

    reply = facebook_catalog.format_product_consultation(
        entry, question="Minh can ket noi PLC Siemens khoang 20 may",
    )

    assert "PLC Siemens" in reply
    assert "20 máy" in reply


def test_purchase_consultation_echoes_the_customer_problem():
    from app import facebook_catalog

    entry = {
        "key": "datalogger",
        "name": "iNut Datalogger / iNut PC",
        "url": "https://inut.vn/solutions/p/datalogger-cong-nghiep",
        "aliases": ("inut datalogger", "datalogger"),
        "price_text": "6.525.000đ",
        "source": "public-web",
    }

    reply = facebook_catalog.format_purchase_consultation(
        entry, question="Mình muốn mua iNut Datalogger cho PLC Siemens 20 máy",
    )

    assert "có thể phù hợp" in reply
    assert "PLC Siemens" in reply
    assert "20 máy" in reply
    assert "4.895.000" not in reply
    assert "6.525.000" not in reply


def test_follow_up_helpers_detect_details_and_answered_discovery():
    from app import facebook_catalog

    assert facebook_catalog.looks_like_follow_up_details("PLC Siemens khoảng 20 điểm") is True
    assert facebook_catalog.looks_like_follow_up_details("20 điểm") is True
    assert facebook_catalog.looks_like_follow_up_details("Xin chào") is False
    assert facebook_catalog.discovery_already_answered(
        "PLC Siemens khoảng 20 điểm", "rs485",
    ) is True
    assert facebook_catalog.discovery_already_answered("Tôi cần 5 bộ iNut RS485", "rs485") is False


def test_single_price_reply_is_a_chat_line_not_a_catalog_dump():
    from app import facebook_catalog

    entries = [{
        "key": "rs485",
        "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("inut rs485", "rs485"),
        "price_text": "2.350.000đ",
        "source": "public-web",
    }]

    reply = facebook_catalog.format_matches(entries)

    assert "từ 2.350.000đ" in reply
    assert "Bạn đang kết nối thiết bị nào" in reply
    assert "\n-" not in reply
    assert not any(line.lstrip().startswith("- ") for line in reply.splitlines())


def test_solution_hints_suggest_a_public_product_without_infering_price():
    from app import facebook_catalog

    entries = [{
        "key": "datalogger",
        "name": "iNut Datalogger / iNut PC",
        "url": "https://inut.vn/solutions/p/datalogger-cong-nghiep",
        "aliases": ("inut datalogger", "datalogger"),
        "price_text": "6.525.000đ",
        "source": "public-web",
    }, {
        "key": "rs485",
        "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("inut rs485", "rs485"),
        "price_text": "2.350.000đ",
        "source": "public-web",
    }]

    result = facebook_catalog.suggested_products(
        "Tôi cần kết nối PLC Siemens khoảng 20 máy", entries,
    )

    assert [item["key"] for item in result] == ["datalogger"]


def test_custom_order_and_demo_formatters_stay_consultative():
    from app import facebook_catalog

    entry = {
        "key": "rs485",
        "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("inut rs485", "rs485"),
        "price_text": "2.350.000đ",
        "source": "public-web",
    }

    custom = facebook_catalog.format_custom_order_handoff(entry)
    demo = facebook_catalog.format_demo_discovery(entry)

    assert "nhân viên" in custom.casefold()
    assert "2.350.000" not in custom
    assert "số lượng/điểm đo" in custom
    assert entry["url"] in demo
    assert "Bạn muốn demo" in demo


def test_custom_order_handoff_has_one_discovery_question():
    from app import facebook_catalog

    entry = {
        "key": "rs485",
        "name": "iNut RS485",
        "url": "https://inut.vn/solutions/p/rs485-gateway",
        "aliases": ("inut rs485", "rs485"),
        "price_text": "2.350.000đ",
        "source": "public-web",
    }

    reply = facebook_catalog.format_custom_order_handoff(entry)

    assert "Mình hiểu bạn đang" not in reply
    assert reply.count("Bạn cho mình biết") == 1


@pytest.mark.parametrize(
    ("question", "expected_hook"),
    [
        ("Mình cần đọc 5 đồng hồ điện Selec qua RS485 bản WiFi", "5 đồng hồ"),
        ("iNut 485 bản WiFi", ""),
        ("cần 485 bản", ""),
        ("rs485 ban 4g", ""),
        ("CLB bida 12 bàn", "CLB bida"),
        ("12 bàn", "12 bàn"),
    ],
)
def test_problem_hook_never_turns_rs485_ban_into_485_tables(question, expected_hook):
    from app import facebook_catalog

    hook = facebook_catalog._problem_hook(question)
    assert "485 bàn" not in hook
    assert hook == expected_hook


def test_prompt_catalog_exposes_active_skus_v11_minimum_and_verified_urls():
    from app import facebook_catalog

    entries = [
        {
            "key": "rs485",
            "name": "iNut RS485",
            "url": "https://inut.vn/solutions/p/rs485-gateway",
            "aliases": ("rs485",),
            "price_text": "2.350.000đ",
            "source": "public-web",
        },
        {
            "key": "datalogger",
            "name": "iNut Datalogger / iNut PC",
            "url": "https://inut.vn/solutions/p/datalogger-cong-nghiep",
            "aliases": ("datalogger",),
            "price_text": "6.525.000đ",
            "source": "public-web",
        },
        {
            "key": "billiard",
            "name": "iNut BilliardLive",
            "url": "https://inut.vn/solutions/billiard-live",
            "aliases": ("bida",),
            "price_text": "Liên hệ báo giá theo quy mô",
            "source": "public-web",
        },
    ]

    prompt_catalog = facebook_catalog.format_prompt_catalog(entries)
    for token in (
        "INUT-SC-R4WF", "2.350.000đ",
        "INUT-SC-R4WF4G", "3.295.000đ",
        "INUT-SC-DL11", "6.525.000đ",
        "INUT-SC-DL20", "9.135.000đ",
        "VNMAP ONE AI", "PGC-ICT-T447-261030", "8.020.000đ", "7.290.909đ",
        "https://inut.vn/solutions/qcvn-industrial-datalogger",
        "KHÔNG tư vấn dòng V1",
        "VAT 10%", "12 tháng", "10 bộ", "097 276 8491",
        "https://inut.vn/smartcity", "https://inut.vn/solutions/p/cua-cuon",
    ):
        assert token in prompt_catalog
    for stale in (
        "4.895.000đ",
        "1.800.000đ", "2.250.000đ", "2.525.000đ", "3.156.250đ",
        "3.750.000đ", "4.687.500đ", "5.000.000đ", "6.250.000đ",
        "7.000.000đ", "8.750.000đ", "VAT 8%", "ưu đãi -20%", "3+ bộ",
    ):
        assert stale not in prompt_catalog
    assert "https://inut.vn/solutions/smart-city" not in prompt_catalog
    assert "https://inut.vn/solutions/cua-cuon" not in prompt_catalog


def test_unknown_price_stopwords_allow_colloquial_vietnamese_price_questions():
    from app import facebook_catalog

    for q in (
        "Cái này giá sao?",
        "Bên mình giá sao nhỉ?",
        "Thiết bị đó giá thế nào ạ?",
        "Shop ơi cái này giá nha?",
    ):
        assert not facebook_catalog.has_unknown_price_terms(q), f"Unexpected unknown term in {q!r}"


def test_version_tokens_and_edition_qualifiers_handled_safely_in_price_matching():
    from app import facebook_catalog

    # Pure PLC Bridge queries with version numbers and edition words
    for q in (
        "Giá của iNut PLC Bridge v4.5.0 là bao nhiêu?",
        "Cho mình hỏi giá của phần mềm iNut PLC Bridge v4.5.0 là bao nhiêu?",
        "iNut PLC Bridge ver 4.5 miễn phí trọn đời không?",
        "Giá phần mềm iNut PLC Bridge phiên bản mới nhất là bao nhiêu?",
    ):
        assert facebook_catalog.is_pure_plc_bridge_price_or_info(q), f"Expected pure PLC Bridge query: {q!r}"

    # Mixed unknown items alongside PLC Bridge must still fail pure check
    for q in (
        "Module A76 và iNut PLC Bridge v4.5.0 giá bao nhiêu?",
        "PLC Siemens S7-1200 và iNut PLC Bridge v4.5.0 giá bao nhiêu?",
    ):
        assert not facebook_catalog.is_pure_plc_bridge_price_or_info(q), f"Should reject mixed query: {q!r}"

    # Known public products with version tokens & edition qualifiers must NOT be rejected
    for q in (
        "Giá của iNut Smartcity: Data Logger V1.1 là bao nhiêu?",
        "Giá của iNut PC V1.1 là bao nhiêu?",
        "Giá của iNut PC V2 là bao nhiêu?",
        "Giá iNut Datalogger V2 là bao nhiêu?",
        "Giá iNut RS485 bản WiFi bao nhiêu?",
        "Giá iNut RS485 phiên bản 4G bao nhiêu?",
    ):
        assert not facebook_catalog.has_unknown_price_terms(q), f"Unexpected unknown term in {q!r}"

    # Unknown hardware model codes must NEVER be stripped as version tokens
    for q in (
        "module A76 và iNut RS485 bao nhiêu tiền",
        "Module A76 và iNut PLC Bridge v4.5.0 giá bao nhiêu?",
        "PM5350 và iNut RS485 bao nhiêu tiền",
        "FX3U và iNut PC V2 giá bao nhiêu",
        "S7-1200 và iNut PC V1.1 giá bao nhiêu",
        "Giá iNut Smartcity Pro là bao nhiêu?",
    ):
        assert facebook_catalog.has_unknown_price_terms(q), f"Should flag unknown model/product in {q!r}"


def test_plc_bridge_reply_and_prompt_catalog_state_lifetime_free_with_hardware():
    from app import facebook_catalog

    reply = facebook_catalog.format_plc_bridge_reply()
    for token in (
        "0đ",
        "miễn phí",
        "trọn đời",
        "6.525.000đ",
        "VAT 10%",
        "https://inut.vn/solutions/p/datalogger-cong-nghiep",
        "profile",
        "FUXA PRO 3,3 triệu",
    ):
        assert token in reply

    prompt_catalog = facebook_catalog.format_prompt_catalog([
        {
            "key": "datalogger",
            "name": "iNut Datalogger / iNut PC",
            "url": "https://inut.vn/solutions/p/datalogger-cong-nghiep",
            "aliases": ("inut datalogger", "data logger", "datalogger", "inut pc"),
            "price_text": "6.525.000đ",
            "source": "public-web",
        },
    ])
    assert (
        "miễn phí 0đ trọn đời đi kèm thiết bị phần cứng iNut PC / Data Logger "
        "(giá niêm yết từ 6.525.000đ đã gồm VAT 10%), bao gồm bản v4.5.0"
    ) in prompt_catalog
