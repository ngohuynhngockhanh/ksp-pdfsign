"""Unit tests cho module Clabel CT221B BLE printing (backend/app/clabel.py & clabel_api.py)."""
from __future__ import annotations

import base64
import io

from PIL import Image

from app import clabel


def test_normalize_paper_size_400x300_and_40x30():
    # 400x300 (don vi 0.1mm) -> 40mm x 30mm -> 320x240 dots @ 203dpi
    assert clabel.normalize_paper_size(400, 300) == (40, 30, 320, 240)
    # 40x30 (don vi mm) -> 40mm x 30mm -> 320x240 dots @ 203dpi
    assert clabel.normalize_paper_size(40, 30) == (40, 30, 320, 240)


def test_crc8_and_ttlv4_frame():
    frame = clabel.build_ttlv4_frame(0x05, 0x07, b"\x01")
    # 0xdd, mark=0x00, main=0x05, sub=0x07, len=0x0001, payload=0x01, crc8, 0xdd
    assert frame[0] == 0xDD
    assert frame[-1] == 0xDD
    assert frame[1:6] == b"\x00\x05\x07\x00\x01"
    assert frame[6] == 0x01
    assert frame[7] == clabel.crc8_poly07(frame[1:7])


def test_render_inut_label_and_tspl_builder():
    img = clabel.render_inut_label(
        title="iNut JSC",
        subtitle="IoT & Edge Computing",
        lines=["Gateway: 77.88.207.23", "Printer: CT221B-X420"],
        badge="INUT-BLE GATEWAY READY",
        qr_data="https://inut.vn",
        width=400,
        height=300,
    )
    assert img.size == (320, 240)
    assert img.mode == "1"

    # Kiem tra co ca pixel den (0) va pixel trang (255/1)
    extrema = img.getextrema()
    assert extrema[0] == 0
    assert extrema[1] > 0

    tspl = clabel.build_label_tspl(img, width=400, height=300, copies=1, density=8, speed=3)
    assert b"SIZE 40 mm,30 mm\r\n" in tspl
    assert b"GAP 2 mm,0 mm\r\n" in tspl
    assert b"DENSITY 8\r\n" in tspl
    assert b"SPEED 3\r\n" in tspl
    assert b"CLS\r\n" in tspl
    assert b"BITMAP 0,0,40,240,1," in tspl
    assert tspl.endswith(b"PRINT 1,1\r\n")
    # 40 bytes/row * 240 rows = 9600 bytes bitmap + header/footer
    assert len(tspl) > 9650


def test_render_elements_canvas_with_barcode_and_shapes():
    elements = [
        {"type": "logo", "x": 10, "y": 10, "size": 80},
        {"type": "text", "x": 100, "y": 14, "text": "Test Clabel", "font_size": 18, "bold": True},
        {"type": "badge", "x": 10, "y": 100, "width": 160, "height": 26, "text": "BADGE"},
        {"type": "barcode", "x": 10, "y": 136, "width": 180, "height": 50, "code": "INUT20723"},
        {"type": "qrcode", "x": 210, "y": 110, "size": 88, "data": "https://inut.vn"},
        {"type": "box", "x": 200, "y": 10, "width": 100, "height": 80, "radius": 6},
    ]
    canvas = clabel.render_elements_canvas(elements, width=400, height=300, border=True)
    assert canvas.size == (320, 240)
    assert canvas.mode == "1"


def test_tspl_native_commands():
    b = clabel.ClabelTSPLBuilder(width=400, height=300, memory_print=True)
    b.text(16, 16, "HELLO", font="TSS24.BF2")
    b.bar(10, 50, 200, 4)
    b.box(5, 5, 315, 235, thickness=2, radius=6)
    b.barcode(20, 80, "12345678", barcode_type="128", height=40)
    b.qrcode(220, 80, "https://inut.vn", ecc="M", cell_width=4)
    b.reverse(10, 10, 100, 30)
    raw = b.build(sets=1, copies=2)
    assert raw.startswith(b"\xdd\x00\x05\x07\x00\x01\x01")
    assert b'TEXT 16,16,"TSS24.BF2",0,1,1,"HELLO"\r\n' in raw
    assert b"BAR 10,50,200,4\r\n" in raw
    assert b"BOX 5,5,315,235,2,6\r\n" in raw
    assert b'BARCODE 20,80,"128",40,1,0,2,2,"12345678"\r\n' in raw
    assert b'QRCODE 220,80,M,4,A,0,"https://inut.vn"\r\n' in raw
    assert raw.endswith(b"PRINT 1,2\r\n")


def test_clabel_api_endpoints(client):
    from tests.test_api import _login

    _login(client)

    # 1. GET /api/clabel/preview
    r_prev = client.get("/api/clabel/preview", params={"title": "iNut JSC", "subtitle": "BLE Endpoint"})
    assert r_prev.status_code == 200
    assert r_prev.headers["content-type"] == "image/png"
    im = Image.open(io.BytesIO(r_prev.content))
    assert im.size == (320, 240)

    # 2. POST /api/clabel/print (dry-run via print_remote=False)
    r_print = client.post(
        "/api/clabel/print",
        json={
            "title": "iNut JSC",
            "subtitle": "IoT & Edge Computing",
            "lines": ["Gateway: 77.88.207.23", "Printer: CT221B-X420"],
            "badge": "INUT-BLE GATEWAY READY",
            "qr_data": "https://inut.vn",
            "width": 400,
            "height": 300,
            "print_remote": False,
        },
    )
    assert r_print.status_code == 200
    body = r_print.json()
    assert body["width_mm"] == 40
    assert body["height_mm"] == 30
    assert body["width_dots"] == 320
    assert body["height_dots"] == 240
    assert body["tspl_bytes_len"] > 9650
    assert body["is_printed"] is False
    assert len(base64.b64decode(body["preview_png_base64"])) > 500

    # 3. POST /api/clabel/print-image (multipart upload, dry-run)
    buf = io.BytesIO()
    Image.new("RGB", (100, 100), (0, 0, 0)).save(buf, format="PNG")
    buf.seek(0)
    r_up = client.post(
        "/api/clabel/print-image",
        files={"file": ("test.png", buf.getvalue(), "image/png")},
        data={"width": "400", "height": "300", "print_remote": "false"},
    )
    assert r_up.status_code == 200
    assert r_up.json()["width_dots"] == 320


def test_sanxuat_v1_1_rockchip_label_and_api(client):
    from tests.test_api import _login

    img = clabel.render_sanxuat_v1_1_label("inut_207_153")
    assert img.size == (320, 240)
    assert img.mode == "1"
    extrema = img.getextrema()
    assert extrema[0] == 0
    assert extrema[1] > 0

    _login(client)
    r_prev = client.get("/api/clabel/preview-sanxuat", params={"device_id": "inut_207_153"})
    assert r_prev.status_code == 200
    assert r_prev.headers["content-type"] == "image/png"
    im = Image.open(io.BytesIO(r_prev.content))
    assert im.size == (320, 240)

    r_print = client.post(
        "/api/clabel/print-sanxuat",
        params={"device_id": "inut_207_153", "print_remote": "false"},
    )
    assert r_print.status_code == 200
    body = r_print.json()
    assert body["template"] == "sanxuat_v1.1"
    assert body["device_id"] == "inut_207_153"
    assert body["serial_number"] == "inut_207_153"
    assert body["wifi_pass"] == "inut12345"
    assert body["model_name"] == "iNut Smartcity - Data Logger v1.1 - Rockchip"
    assert body["width_dots"] == 320
    assert body["height_dots"] == 240
    assert body["is_printed"] is False


def test_sanxuat_batch_printer_api(client):
    from tests.test_api import _login

    _login(client)
    r_devs = client.get("/api/clabel/sanxuat-devices")
    assert r_devs.status_code == 200
    seeded = {d["device_id"] for d in r_devs.json()["devices"]}
    assert "inut_207_153" in seeded
    assert "inut_207_183" in seeded

    csv_10 = "inut_207_153,inut_207_159,inut_207_160,inut_207_161,inut_207_178,inut_207_179,inut_207_180,inut_207_181,inut_207_182,inut_207_183"
    r_batch = client.post(
        "/api/clabel/sanxuat-batch",
        json={
            "device_ids": csv_10,
            "auto_print_missing_clabel": False,
            "print_batch_sheet_remote": False,
        },
    )
    assert r_batch.status_code == 200
    data = r_batch.json()
    assert data["device_count"] == 10
    assert data["device_ids_csv"] == csv_10
    assert len(data["already_clabel_printed"]) == 10
    assert data["auto_clabel_printed"] == []
    assert len(data["items"]) == 10
    assert all(it["mfg_date"] == "19/10/2026" for it in data["items"])

    r_batches = client.get("/api/clabel/sanxuat-batches")
    assert r_batches.status_code == 200
    assert r_batches.json()["count"] == 1


def test_usb_hub_label_and_endpoints(client):
    from tests.test_api import _login

    img = clabel.render_usb_hub_label(line1="USB HUB 0 =>", line2="USB HUB 1 =>", align="center")
    assert img.size == (320, 240)
    assert img.mode == "1"
    extrema = img.getextrema()
    assert extrema[0] == 0
    assert extrema[1] > 0

    out = clabel.print_usb_hub_label(line1="USB HUB 0 =>", line2="USB HUB 1 =>", print_remote=False)
    assert out["template"] == "usb_hub"
    assert out["line1"] == "USB HUB 0 =>"
    assert out["line2"] == "USB HUB 1 =>"
    assert out["width_dots"] == 320
    assert out["height_dots"] == 240
    assert out["is_printed"] is False
    assert len(out["preview_png_base64"]) > 100

    _login(client)
    # Preview endpoint
    r_prev = client.get("/api/clabel/preview-usb-hub")
    assert r_prev.status_code == 200
    assert r_prev.headers["content-type"] == "image/png"
    im_prev = Image.open(io.BytesIO(r_prev.content))
    assert im_prev.size == (320, 240)

    # Print shortcut endpoint
    r_print = client.post("/api/clabel/print-usb-hub?print_remote=false")
    assert r_print.status_code == 200
    data = r_print.json()
    assert data["template"] == "usb_hub"
    assert data["line1"] == "USB HUB 0 =>"
    assert data["line2"] == "USB HUB 1 =>"
    assert data["is_printed"] is False

    # General /api/clabel/print with template='usb_hub'
    r_gen = client.post("/api/clabel/print", json={"template": "usb_hub", "print_remote": False})
    assert r_gen.status_code == 200
    data_gen = r_gen.json()
    assert data_gen["width_dots"] == 320
    assert data_gen["height_dots"] == 240
    assert data_gen["is_printed"] is False


def test_m3_vnmap_factory_label_qr_roundtrip_and_api(client):
    import cv2
    import numpy as np
    import pytest
    from tests.test_api import _login

    # 1. BLE PIN derivation parity with BleConfigManager.cpp & SecoHome crypto.ts
    assert clabel.derive_iotpro_ble_pin("") == "123456"
    assert clabel.derive_iotpro_ble_pin("0123456789abcdef") == "210024"
    assert clabel.derive_iotpro_ble_pin("ffffffffffffffff") == "373971"
    assert clabel.derive_iotpro_ble_pin("ABCDEF0123456789") == "744108"
    assert clabel.derive_iotpro_ble_pin(" 0123456789abcdef ") == "319449"

    # 2. Canonical unified QR URI builder
    qr_uri = clabel.build_ble_wifi_qr_uri("M3_122026_002", "482910", node_type="M3")
    assert qr_uri == "secohome://ble-wifi?t=M3&id=M3_122026_002&pin=482910"
    assert (
        clabel.build_ble_wifi_qr_uri("IoTPro_K5_122026_001", "654321", node_type="K5")
        == "secohome://ble-wifi?t=K5&id=K5_122026_001&pin=654321"
    )
    with pytest.raises(ValueError):
        clabel.build_ble_wifi_qr_uri("M3_122026_002", "12345")

    # 3. Render 40x30mm (320x240 dots) and verify OpenCV QRCodeDetector decodes exact URI!
    img = clabel.render_m3_vnmap_label(
        device_id="M3_122026_002",
        ble_pin="482910",
        node_type="M3",
        mfg_date="27/12/2026",
        width=400,
        height=300,
    )
    assert img.size == (320, 240)
    assert img.mode == "1"
    detector = cv2.QRCodeDetector()
    arr = np.array(img.convert("RGB"))
    decoded, _, _ = detector.detectAndDecode(arr)
    assert decoded == qr_uri

    # 4. Also verify portrait orientation (30x40mm = 240x320 dots) decodes cleanly
    img_port = clabel.render_m3_vnmap_label(
        device_id="M3_122026_002",
        ble_pin="482910",
        node_type="M3",
        mfg_date="27/12/2026",
        width=300,
        height=400,
    )
    assert img_port.size == (240, 320)
    decoded_port, _, _ = detector.detectAndDecode(np.array(img_port.convert("RGB")))
    assert decoded_port == qr_uri

    # 5. API endpoints: GET preview-m3-vnmap, POST print-m3-vnmap, POST print (template=m3_vnmap)
    _login(client)
    r_prev = client.get(
        "/api/clabel/preview-m3-vnmap",
        params={"device_id": "M3_122026_002", "ble_pin": "482910", "node_type": "M3"},
    )
    assert r_prev.status_code == 200
    assert r_prev.headers["content-type"] == "image/png"
    im_prev = Image.open(io.BytesIO(r_prev.content))
    assert im_prev.size == (320, 240)

    r_print = client.post(
        "/api/clabel/print-m3-vnmap",
        json={
            "device_id": "M3_122026_002",
            "ble_pin": "482910",
            "node_type": "M3",
            "mfg_date": "27/12/2026",
            "print_remote": False,
        },
    )
    assert r_print.status_code == 200
    body = r_print.json()
    assert body["template"] == "m3_vnmap"
    assert body["device_id"] == "M3_122026_002"
    assert body["ble_pin"] == "482910"
    assert body["qr_data"] == qr_uri
    assert body["width_mm"] == 40
    assert body["height_mm"] == 30
    assert body["width_dots"] == 320
    assert body["height_dots"] == 240
    assert body["is_printed"] is False

    r_gen = client.post(
        "/api/clabel/print",
        json={
            "template": "m3_vnmap",
            "device_id": "M3_122026_002",
            "ble_pin": "482910",
            "node_type": "M3",
            "print_remote": False,
        },
    )
    assert r_gen.status_code == 200
    assert r_gen.json()["width_dots"] == 320
    assert r_gen.json()["height_dots"] == 240


def test_postprod_label_suite_portrait_autorotate_and_api(client):
    from tests.test_api import _login

    # 1. USB Box label with safe_height_mm=24 leaves top & bottom white buffer rows (for 28mm box wall)
    img_usb = clabel.render_usb_hub_label(
        line1="USB HUB 0 ▶",
        line2="USB HUB 1 ▶",
        sub1="USB 2.0 (Đen) · Relay + T4 + LAN",
        sub2="USB 3.0 (Xanh) · CB T1–T3",
        header="inut_206_44 · CỔNG USB BOX",
        safe_height_mm=24,
    )
    assert img_usb.size == (320, 240)
    # Top 20 rows and bottom 20 rows must be pure white (255 in mode '1' -> getpixel == 255)
    assert all(img_usb.getpixel((x, 4)) != 0 for x in range(0, 320, 10))
    assert all(img_usb.getpixel((x, 235)) != 0 for x in range(0, 320, 10))

    # 2. Hub 7-port map (Portrait 240x320) auto-rotates to 320x240 in TSPL for 40x30mm roll!
    img_hub1 = clabel.render_hub7_map_label(
        hub_index=1,
        device_id="inut_206_44",
        site_label="6.44 Chú Lý Phạm",
        ports={".1": "CB T1.1", ".2": "CB T1.2", ".3": "CB T2.1", ".4.1": "CB T2.2", ".4.2": "CB T3.1", ".4.3": "CB T3.2"},
    )
    assert img_hub1.size == (240, 320)
    assert img_hub1.mode == "1"
    tspl_hub1 = clabel.build_label_tspl(img_hub1, width=400, height=300, copies=1)
    assert b"SIZE 40 mm,30 mm\r\n" in tspl_hub1
    assert b"BITMAP 0,0,40,240,1," in tspl_hub1

    # 3. Relay 4CH RS485 (Portrait 240x320) auto-rotates cleanly
    img_relay = clabel.render_relay4ch_label(
        device_id="inut_206_44",
        site_label="6.44 Lý Phạm",
        channels=["P.Sương Tầng 1", "P.Sương Tầng 2", "P.Sương Tầng 3", "P.Sương Tầng 4"],
        button_locked=True,
    )
    assert img_relay.size == (240, 320)
    tspl_relay = clabel.build_label_tspl(img_relay, width=400, height=300, copies=1)
    assert b"BITMAP 0,0,40,240,1," in tspl_relay

    # 4. Router Wi-Fi (Landscape 320x240)
    img_router = clabel.render_router_wifi_label(
        device_id="inut_206_44",
        site_label="6.44 Chú Lý Phạm",
        ssid="iNut-WiFi",
        wifi_pass="inut12345",
        router_ip="192.168.30.1",
        lan_target="HUB 0.4.2 (LAN0)",
    )
    assert img_router.size == (320, 240)

    # 5. USB-RS485 Wrap-L (12mm spine + 18mm wrap = 30mm, Landscape 320x240)
    img_stick = clabel.render_rs485_stick_label(
        port_code="H1.4.3",
        short_name="CB T3.2",
        hub_port_full="HUB 1 · Cổng .4.3",
        detail_line="CB Nhiệt Ẩm T3.2 · 9600 8N1",
        device_id="inut_206_44",
        site_label="6.44 Chú Lý Phạm",
    )
    assert img_stick.size == (320, 240)

    # 6. REST API preview & dry-run print endpoints
    _login(client)
    for url, params, expected_sz in (
        ("/api/clabel/preview-hub7", {"hub_index": "1", "device_id": "inut_206_44"}, (240, 320)),
        ("/api/clabel/preview-relay4ch", {"device_id": "inut_206_44"}, (240, 320)),
        ("/api/clabel/preview-router-wifi", {"device_id": "inut_206_44", "ssid": "PYMID"}, (320, 240)),
        ("/api/clabel/preview-rs485-stick", {"port_code": "H0.3", "short_name": "RELAY 4CH"}, (320, 240)),
    ):
        r = client.get(url, params=params)
        assert r.status_code == 200
        assert r.headers["content-type"] == "image/png"
        assert Image.open(io.BytesIO(r.content)).size == expected_sz

    for url, body, tpl in (
        ("/api/clabel/print-hub7", {"hub_index": 0, "device_id": "inut_206_44", "ports": {".3": "RELAY 4CH"}, "print_remote": False}, "hub7_map"),
        ("/api/clabel/print-relay4ch", {"device_id": "inut_206_44", "button_locked": True, "print_remote": False}, "relay4ch"),
        ("/api/clabel/print-router-wifi", {"device_id": "inut_206_44", "ssid": "PYMID", "print_remote": False}, "router_wifi"),
        ("/api/clabel/print-rs485-stick", {"port_code": "H1.1", "short_name": "CB T1.1", "print_remote": False}, "rs485_stick"),
    ):
        r = client.post(url, json=body)
        assert r.status_code == 200
        j = r.json()
        assert j["template"] == tpl
        assert j["is_printed"] is False
        assert j["tspl_bytes_len"] > 9650

    for tpl in ("hub7", "relay4ch", "router_wifi", "rs485_stick"):
        r = client.post("/api/clabel/print", json={"template": tpl, "device_id": "inut_206_44", "print_remote": False})
        assert r.status_code == 200
        assert r.json()["tspl_bytes_len"] > 9650
