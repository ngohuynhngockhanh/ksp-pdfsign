"""Unit & integration tests for Remote Scanner backend, OCR/Vision pipeline, NAS collision fix & API."""
from __future__ import annotations

import io
import json
import os
import pwd
import subprocess
import time
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pypdf import PdfReader
from sqlalchemy import select

from app import ai, db as dbmod, nas, scanner, settings_store, storage
from app.config import get_settings
from app.db import Customer, Document, Folder, User
from app.main import app


# ---------------------------------------------------------------------------
# Helpers: synthetic test images
# ---------------------------------------------------------------------------
def _make_blank_jpeg(
    width: int = 800,
    height: int = 1120,
    *,
    bleed_through: bool = True,
    edge_punch_holes: bool = True,
) -> bytes:
    img = np.full((height, width, 3), 252, dtype=np.uint8)
    if bleed_through:
        # Mo nhe mat sau tham qua giay (gray ~218 > nguong 190)
        cv2.rectangle(img, (120, 180), (680, 260), (218, 218, 218), -1)
        cv2.rectangle(img, (120, 320), (620, 380), (222, 222, 222), -1)
    if edge_punch_holes:
        # Lo duc giay nam sat le trai (< 6% margin) -> phai bi bo qua
        cv2.circle(img, (16, 300), 12, (20, 20, 20), -1)
        cv2.circle(img, (16, 700), 12, (20, 20, 20), -1)
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    buf = io.BytesIO()
    pil.save(buf, format="JPEG", quality=80, dpi=(300, 300))
    return buf.getvalue()


def _make_red_stamp_only_jpeg(width: int = 800, height: int = 1120) -> bytes:
    """Trang sau chi co 1 con dau tron do nhat (luminance > 190 nhung chroma cao)."""
    img = np.full((height, width, 3), 255, dtype=np.uint8)
    # BGR = (172, 172, 250) -> RGB = (250, 172, 172), gray ~ 195 (> 190!)
    cv2.circle(img, (420, 560), 75, (172, 172, 250), 8)
    cv2.circle(img, (420, 560), 54, (175, 175, 250), 3)
    cv2.line(img, (370, 560), (470, 560), (175, 175, 250), 4)
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    buf = io.BytesIO()
    pil.save(buf, format="JPEG", quality=85, dpi=(300, 300))
    return buf.getvalue()


def _make_blue_signature_only_jpeg(width: int = 800, height: int = 1120) -> bytes:
    """Trang sau chi co chu ky muc xanh nhat."""
    img = np.full((height, width, 3), 255, dtype=np.uint8)
    pts = np.array([[300, 620], [340, 590], [385, 635], [440, 585], [490, 625], [540, 600]], np.int32)
    # BGR = (245, 175, 150) -> RGB = (150, 175, 245)
    cv2.polylines(img, [pts], isClosed=False, color=(245, 175, 150), thickness=6)
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    buf = io.BytesIO()
    pil.save(buf, format="JPEG", quality=85, dpi=(300, 300))
    return buf.getvalue()


def _make_bleed_through_noise_jpeg(width: int = 800, height: int = 1120) -> bytes:
    """Trang trang mat sau co tham mau vang/hong nhat + nhieu hat mau 1px rai rac."""
    rng = np.random.default_rng(7)
    img = np.full((height, width, 3), 248, dtype=np.uint8)
    # Tham mau nhat (chroma_diff=30, sat~45) -> nguong cu bao nham khong trang, nguong moi phai bo qua
    cv2.rectangle(img, (120, 180), (680, 920), (215, 225, 245), -1)
    # Hat nhieu mau 1px rai rac -> bi loai bo boi morph open 2x2
    ys = rng.integers(100, 1000, size=3000)
    xs = rng.integers(80, 720, size=3000)
    img[ys, xs] = (140, 140, 235)
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    buf = io.BytesIO()
    pil.save(buf, format="JPEG", quality=82, dpi=(300, 300))
    return buf.getvalue()


def _make_asymmetric_upside_down_jpeg(width: int = 800, height: int = 1120) -> bytes:
    """Trang ban dau bi lon nguoc 180°: co khoi muc den dam o nua DUOI (sau khi xoay 180° se len nua TREN)."""
    pil = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(pil)
    draw.rectangle((120, 820, 680, 980), fill=(15, 15, 15))
    buf = io.BytesIO()
    pil.save(buf, format="JPEG", quality=85, dpi=(300, 300))
    return buf.getvalue()


def _make_text_page_jpeg(width: int = 800, height: int = 1120) -> bytes:
    pil = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(pil)
    for y in range(140, 960, 48):
        draw.rectangle((100, y, 700, y + 14), fill=(25, 25, 25))
    buf = io.BytesIO()
    pil.save(buf, format="JPEG", quality=80, dpi=(300, 300))
    return buf.getvalue()


def _make_lineart_png(width: int = 800, height: int = 1120) -> bytes:
    pil = Image.new("1", (width, height), 1)
    draw = ImageDraw.Draw(pil)
    for y in range(150, 900, 55):
        draw.rectangle((100, y, 680, y + 12), fill=0)
    buf = io.BytesIO()
    pil.save(buf, format="PNG", dpi=(300, 300))
    return buf.getvalue()


def _login_admin(client: TestClient) -> None:
    r = client.post("/api/login", json={"username": "admin", "password": "test-admin-password-123"})
    assert r.status_code == 200, r.text


@pytest.fixture()
def scanner_client(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_ADMIN_PASSWORD", "test-admin-password-123")
    monkeypatch.setenv("AGENT_ADMIN_PASSWORD", "test-agent-password-123")
    monkeypatch.setenv("NAS_ENABLED", "false")
    monkeypatch.setenv("AI_ENABLED", "true")
    monkeypatch.setenv("SCANNER_ENABLED", "true")
    monkeypatch.setenv("SCANNER_BASE_URL", "http://77.88.207.29:14129")
    monkeypatch.setenv("SCANNER_ALLOWED_HOSTS", "77.88.207.29,127.0.0.1,localhost")
    monkeypatch.setenv("SCANNER_API_TOKEN", "test-gateway-secret-token")
    get_settings.cache_clear()
    dbmod.reset_engine_for_tests()
    scanner._JOBS.clear()
    scanner._SESSION_TO_JOB.clear()
    with TestClient(app) as c:
        _login_admin(c)
        yield c
    scanner._JOBS.clear()
    scanner._SESSION_TO_JOB.clear()
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 1. Filename Sanitization & NAS Collision Disambiguation
# ---------------------------------------------------------------------------
def test_sanitize_pdf_filename_vn_control_reserved_and_utf8_cap():
    assert (
        scanner.sanitize_pdf_filename("Biên bản\r\n bàn giao\t / thiết bị:*?\"<>|.pdf.pdf")
        == "Biên bản bàn giao - thiết bị.pdf"
    )
    assert scanner.sanitize_pdf_filename("CON") == "scan-CON.pdf"
    assert scanner.sanitize_pdf_filename("nul.pdf") == "scan-nul.pdf"
    assert scanner.sanitize_pdf_filename("COM9") == "scan-COM9.pdf"

    long_vn = "Biên bản nghiệm thu bàn giao hệ thống giám sát năng lượng thông minh " * 5
    clean = scanner.sanitize_pdf_filename(long_vn)
    assert clean.endswith(".pdf")
    assert not clean.endswith(".pdf.pdf")
    assert len(clean) <= 120
    assert len(clean.encode("utf-8")) <= 180

    fallback = scanner.sanitize_pdf_filename("   \x00\x1f...   ")
    assert fallback.startswith("Tai lieu scan ")
    assert fallback.endswith(".pdf")


def test_nas_collision_disambiguation_and_sanitize(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("NAS_HOST", "1.2.3.4")
    monkeypatch.setenv("NAS_SHARE", "inut")
    monkeypatch.setenv("NAS_BASE_PATH", "ho-so")
    get_settings.cache_clear()
    dbmod.reset_engine_for_tests()
    dbmod.init_db()
    settings = get_settings()

    # Preserve existing test_nas.py expectations + guard control chars & reserved names
    assert nas._sanitize("CÔNG TY / INUT") == "CÔNG TY _ INUT"
    assert nas._sanitize("CON.pdf") == "_CON.pdf"
    assert "\n" not in nas._sanitize("Hợp đồng\r\n2026.pdf")
    long_seg = nas._sanitize(("Biên bản bàn giao thiết bị iNut " * 10) + ".pdf")
    assert len(long_seg.encode("utf-8")) <= 200
    assert long_seg.endswith(".pdf")

    with dbmod._SessionLocal() as db:
        d1 = Document(doc_id="aaaa111122223333", filename="Biên bản bàn giao.pdf", customer_id=None)
        d2 = Document(doc_id="bbbb444455556666", filename="Biên bản bàn giao.pdf", customer_id=None)
        db.add_all([d1, d2])
        db.commit()
        db.refresh(d1)
        db.refresh(d2)

        p1 = nas.resolve_document_remote_path(settings, db, d1, check_remote_exists=False)
        p2 = nas.resolve_document_remote_path(settings, db, d2, check_remote_exists=False)
        assert p1 != p2
        assert "aaaa11" in p1
        assert "bbbb44" in p2

        # Unique document has clean path without suffix
        d3 = Document(doc_id="cccc777788889999", filename="Hop dong doc lap.pdf", customer_id=None)
        db.add(d3)
        db.commit()
        db.refresh(d3)
        p3 = nas.resolve_document_remote_path(settings, db, d3, check_remote_exists=False)
        assert p3.endswith(r"\_chua-phan-loai\Hop dong doc lap.pdf")

        # Remote SMB exists check disambiguates when file exists for another doc
        with patch.object(nas, "_ensure_session"), patch.object(nas.smbclient.path, "exists", return_value=True):
            p3_exists = nas.resolve_document_remote_path(settings, db, d3, check_remote_exists=True)
            assert p3_exists.endswith(r"\_chua-phan-loai\Hop dong doc lap_cccc77.pdf")


# ---------------------------------------------------------------------------
# 2. SSRF Host Allowlist & Fernet Token Encryption
# ---------------------------------------------------------------------------
def test_ssrf_allowlist_and_config_encryption(scanner_client: TestClient):
    assert (
        scanner.validate_scanner_base_url("http://77.88.207.29:14129/", {"77.88.207.29"})
        == "http://77.88.207.29:14129"
    )
    for bad in (
        "http://169.254.169.254/latest/meta-data",
        "http://evil.example.com:14129",
        "ftp://77.88.207.29:14129",
        "http://root:pass@77.88.207.29:14129",
    ):
        with pytest.raises(scanner.ScannerConfigError):
            scanner.validate_scanner_base_url(bad, {"77.88.207.29", "127.0.0.1"})

    # Reject disallowed host via PUT /api/scanner/config
    r_bad = scanner_client.put(
        "/api/scanner/config",
        json={"scanner_base_url": "http://169.254.169.254:14129"},
    )
    assert r_bad.status_code == 400

    # Save encrypted token and verify secret is never returned in plaintext + legacy agycli/ prefix normalized
    r_ok = scanner_client.put(
        "/api/scanner/config",
        json={
            "scanner_base_url": "http://77.88.207.29:14129",
            "scanner_api_token": "super-secret-scan-token-xyz",
            "scanner_agy_account": "nguyenhuuthoksp@gmail.com",
            "scanner_agy_bin": "/home/ksp/.local/bin/agy-bu",
            "scanner_vision_model": "agycli/gemini-4-hydrogen-low",
        },
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["scanner_api_token_set"] is True
    assert body["scanner_agy_account"] == "nguyenhuuthoksp@gmail.com"
    assert body["scanner_agy_bin"] == "/home/ksp/.local/bin/agy-bu"
    assert body["scanner_vision_model"] == "gemini-4-hydrogen-low"
    assert "super-secret-scan-token-xyz" not in json.dumps(body)

    # Invalid agy account or non-absolute agy bin path rejected with HTTP 400
    assert (
        scanner_client.put("/api/scanner/config", json={"scanner_agy_account": "bad user;rm -rf /"}).status_code
        == 400
    )
    assert (
        scanner_client.put("/api/scanner/config", json={"scanner_agy_bin": "relative/agy-bu"}).status_code
        == 400
    )

    # Confirm DB stores Fernet-encrypted value with enc: prefix
    with dbmod._SessionLocal() as db:
        row = db.get(dbmod.AppSetting, "scanner_api_token")
        assert row is not None
        assert row.value.startswith("enc:")
        assert "super-secret-scan-token-xyz" not in row.value
    assert get_settings().scanner_api_token == "super-secret-scan-token-xyz"
    assert get_settings().scanner_vision_model == "gemini-4-hydrogen-low"


# ---------------------------------------------------------------------------
# 3. Chroma-Aware Blank Page Detection
# ---------------------------------------------------------------------------
def test_chroma_aware_blank_page_detection():
    blank_ok, reason_blank, metrics_blank = scanner.detect_blank_page(_make_blank_jpeg(), threshold=0.003)
    assert blank_ok is True, f"Expected blank page to be detected, got {metrics_blank}"
    assert reason_blank is not None

    # Faint colored bleed-through + scattered 1px grain MUST be rejected as blank
    bleed_ok, _, metrics_bleed = scanner.detect_blank_page(_make_bleed_through_noise_jpeg(), threshold=0.003)
    assert bleed_ok is True, f"Expected bleed-through + 1px noise to be blank, got {metrics_bleed}"

    # Red stamp only MUST NOT be falsely marked blank!
    stamp_blank, _, metrics_stamp = scanner.detect_blank_page(_make_red_stamp_only_jpeg(), threshold=0.003)
    assert stamp_blank is False, f"Red stamp falsely marked blank! metrics={metrics_stamp}"
    assert metrics_stamp["chroma_ratio"] > 0.001

    # Blue wet-ink signature only MUST NOT be falsely marked blank!
    sig_blank, _, metrics_sig = scanner.detect_blank_page(_make_blue_signature_only_jpeg(), threshold=0.003)
    assert sig_blank is False, f"Blue signature falsely marked blank! metrics={metrics_sig}"
    assert metrics_sig["chroma_ratio"] > 0.0005

    # Normal text page
    text_blank, _, _ = scanner.detect_blank_page(_make_text_page_jpeg(), threshold=0.003)
    assert text_blank is False


# ---------------------------------------------------------------------------
# 4. Lossless PDF Assembly (JPEG verbatim & 1-bit CCITT Group4)
# ---------------------------------------------------------------------------
def test_assemble_pdf_lossless_color_jpeg_and_lineart_group4(tmp_path: Path):
    sdir = tmp_path / "sess"
    sdir.mkdir()
    jpg_bytes = _make_text_page_jpeg(800, 1120)
    png_bytes = _make_lineart_png(800, 1120)
    (sdir / "p1.jpg").write_bytes(jpg_bytes)
    (sdir / "p2.jpg").write_bytes(jpg_bytes)
    (sdir / "p3.png").write_bytes(png_bytes)

    pages = [
        {"page_id": "p1", "raw_file": "p1.jpg", "format": "jpeg", "dpi": 300, "rotation": 0, "excluded": False},
        {"page_id": "p2", "raw_file": "p2.jpg", "format": "jpeg", "dpi": 300, "rotation": 90, "excluded": False},
        {"page_id": "p3", "raw_file": "p3.png", "format": "png", "dpi": 300, "rotation": 0, "excluded": False},
        {"page_id": "p4", "raw_file": "p1.jpg", "format": "jpeg", "dpi": 300, "rotation": 0, "excluded": True},
    ]
    pdf_bytes = scanner.assemble_pdf(pages, session_dir=sdir, default_dpi=300)
    assert pdf_bytes.startswith(b"%PDF")
    assert b"DCTDecode" in pdf_bytes
    assert b"CCITTFaxDecode" in pdf_bytes

    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) == 3  # p4 excluded!
    # Page 1 is portrait (w < h), Page 2 rotated 90° is landscape (w > h)
    b0 = reader.pages[0].mediabox
    b1 = reader.pages[1].mediabox
    assert float(b0.width) < float(b0.height)
    assert float(b1.width) > float(b1.height)


# ---------------------------------------------------------------------------
# 5. Page-1 AGY-BU Vision CLI Invocation, Banner Stripping & Tesseract 180° Fallback
# ---------------------------------------------------------------------------
def test_vision_json_parsing_and_vn_ocr_heuristic(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AI_ENABLED", "false")  # AGY-BU must NOT depend on 9router/AI_ENABLED
    monkeypatch.setenv("SCANNER_VISION_MODEL", "agycli/gemini-4-hydrogen-low")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.scanner_vision_model == "gemini-4-hydrogen-low"

    raw_vision = (
        "\x1b[1;36m🚀 Đang mở agy\x1b[0m [nguyenhuuthoksp@gmail.com] (Pro) · plain · ✦ Phiên mới [ksp-pdfsign]\n"
        "```json\n"
        "{\n"
        '  "title": "Hợp đồng cung cấp thiết bị iNut số 18/2026",\n'
        '  "doc_type": "hop_dong",\n'
        '  "doc_number": "18/2026/HĐKT",\n'
        '  "doc_date": "2026-12-10",\n'
        '  "counterparty": "Công ty ABC",\n'
        '  "rotation_deg": 180,\n'
        '  "excerpt": "HỢP ĐỒNG CUNG CẤP THIẾT BỊ..."\n'
        "}\n"
        "```"
    )
    parsed = scanner._parse_vision_json(raw_vision)
    assert parsed["suggested_title"] == "Hợp đồng cung cấp thiết bị iNut số 18-2026"
    assert parsed["suggested_doc_type"] == "hop_dong"
    assert parsed["suggested_rotation"] == 180

    # Vietnamese header heuristic skips national motto and picks actual document heading
    ocr_text = (
        "CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT\n"
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
        "Độc lập - Tự do - Hạnh phúc\n"
        "Số: 25/BBBG-INUT\n"
        "Tuy Hòa, ngày 12 tháng 12 năm 2026\n"
        "BIÊN BẢN BÀN GIAO THIẾT BỊ\n"
        "V/v bàn giao iNut Data Logger v1.1\n"
        "Hôm nay, chúng tôi gồm có...\n"
    )
    title, dtype = scanner.extract_vn_title_from_ocr_text(ocr_text)
    assert title is not None
    assert "BIÊN BẢN BÀN GIAO THIẾT BỊ" in title
    assert "CỘNG HÒA" not in title
    assert dtype == "bbbg"

    # Full fallback chain when AGY-BU & Tesseract both fail -> timestamp fallback (ZERO 9router/Ollama)
    with (
        patch.object(scanner, "_run_agy_bu_vision", side_effect=scanner.ScannerError("offline")),
        patch.object(scanner, "is_tesseract_vie_available", return_value=False),
        patch.object(ai, "chat_vision", side_effect=AssertionError("9router must not be called")),
        patch.object(ai, "chat_ollama_vision", side_effect=AssertionError("Ollama must not be called")),
    ):
        meta = scanner.extract_page1_metadata(settings, _make_text_page_jpeg())
        assert meta["ocr_status"] == "fallback"
        assert meta["ocr_engine"] == "timestamp-fallback"
        assert meta["suggested_title"].startswith("Tai lieu scan ")


def test_agy_bu_vision_subprocess_and_tesseract_180_orientation_fallback(monkeypatch, tmp_path):
    fake_bin = tmp_path / "agy-bu"
    fake_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    fake_bin.chmod(0o755)

    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("HOME", str(tmp_path / "nested_profile_home"))
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "nested-should-be-stripped")
    monkeypatch.setenv("SCANNER_AGY_BIN", str(fake_bin))
    monkeypatch.setenv("SCANNER_AGY_ACCOUNT", "nguyenhuuthoksp@gmail.com")
    monkeypatch.setenv("SCANNER_VISION_MODEL", "agycli/gemini-4-hydrogen-low")
    monkeypatch.setenv("AI_ENABLED", "false")
    get_settings.cache_clear()
    dbmod.reset_engine_for_tests()
    settings = get_settings()

    captured: dict = {}

    def fake_subproc_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        add_dir = Path(cmd[cmd.index("--add-dir") + 1])
        jpgs = list(add_dir.glob("ocr_*.jpg"))
        assert len(jpgs) == 1
        captured["tmp_img"] = jpgs[0]
        assert str(jpgs[0]) in cmd[-1]
        stdout = (
            "🚀 Đang mở agy [nguyenhuuthoksp@gmail.com] (Pro) · plain · ✦ Phiên mới [ksp-pdfsign]\n"
            + json.dumps(
                {
                    "title": "Biên bản bàn giao kiêm phiếu xuất kho",
                    "doc_type": "bbbg",
                    "doc_number": "BBBG-01",
                    "doc_date": "2026-12-13",
                    "counterparty": "iNut",
                    "rotation_deg": 180,
                    "excerpt": "BIÊN BẢN BÀN GIAO KIÊM PHIẾU XUẤT KHO",
                },
                ensure_ascii=False,
            )
        )
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=stdout, stderr="")

    with patch.object(scanner.subprocess, "run", side_effect=fake_subproc_run):
        meta = scanner.extract_page1_metadata(settings, _make_text_page_jpeg())

    assert meta["ocr_status"] == "done"
    assert meta["ocr_engine"] == "agy-bu:gemini-4-hydrogen-low"
    assert meta["suggested_title"] == "Biên bản bàn giao kiêm phiếu xuất kho"
    assert meta["suggested_doc_type"] == "bbbg"
    assert meta["suggested_rotation"] == 180
    assert captured["cmd"][:7] == [
        str(fake_bin),
        "nguyenhuuthoksp@gmail.com",
        "--new",
        "--plain",
        "--",
        "--model",
        "gemini-4-hydrogen-low",
    ]
    assert "--disable-slash-commands" in captured["cmd"]
    assert "--output-format" in captured["cmd"]
    assert captured["kwargs"]["shell"] is False
    assert captured["kwargs"]["env"]["HOME"] == pwd.getpwuid(os.getuid()).pw_dir
    assert "/home/ksp/.local/bin" in captured["kwargs"]["env"]["PATH"].split(os.pathsep)
    assert "ANTIGRAVITY_CONVERSATION_ID" not in captured["kwargs"]["env"]
    # Temp OCR image MUST be cleaned up in finally
    assert not captured["tmp_img"].exists()

    # Fallback to Tesseract when AGY-BU fails: 0° returns empty -> checks 180° and sets suggested_rotation=180
    import sys
    from types import SimpleNamespace

    calls_seen: list[int] = []

    def fake_img_to_string(img, lang="vie+eng", timeout=12):
        calls_seen.append(1)
        if len(calls_seen) == 1:
            return ""  # 0° upside-down gives no text
        return "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nBIÊN BẢN BÀN GIAO THIẾT BỊ\nSố: 09/2026"

    fake_pytesseract = SimpleNamespace(
        Output=SimpleNamespace(DICT="dict"),
        image_to_osd=lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("too few characters")),
        image_to_string=fake_img_to_string,
    )
    with (
        patch.object(scanner, "_run_agy_bu_vision", side_effect=scanner.ScannerError("agy timeout")),
        patch.object(scanner, "is_tesseract_vie_available", return_value=True),
        patch.dict(sys.modules, {"pytesseract": fake_pytesseract}),
    ):
        meta_fb = scanner.extract_page1_metadata(settings, _make_text_page_jpeg())

    assert len(calls_seen) == 2
    assert meta_fb["ocr_status"] == "fallback"
    assert meta_fb["ocr_engine"] == "tesseract-vie"
    assert "BIÊN BẢN BÀN GIAO THIẾT BỊ" in meta_fb["suggested_title"]
    assert meta_fb["suggested_doc_type"] == "bbbg"
    assert meta_fb["suggested_rotation"] == 180


# ---------------------------------------------------------------------------
# 6. End-to-End API Tests (Interactive Preview, Quick Auto-Save, Jam Partial, Busy 409)
# ---------------------------------------------------------------------------
class _FakeGateway:
    def __init__(self, pages: list[tuple[bytes, str, int]], final_status: str = "completed", busy: bool = False):
        self.pages = pages
        self.final_status = final_status
        self.busy = busy
        self.deleted_pages: list[int] = []
        self.deleted_jobs: list[str] = []
        self.polls = 0

    def get_status(self):
        return {
            "ok": True,
            "devices": [{"id": "fujitsu:fi-6230:123", "vendor": "Fujitsu", "model": "fi-6230", "type": "scanner"}],
            "default_device": "fujitsu:fi-6230:123",
            "busy": self.busy,
            "active_job_id": "busy-job" if self.busy else None,
            "active_job_owner": "other" if self.busy else None,
        }

    def start_job(self, payload):
        if self.busy:
            raise scanner.ScannerBusyError("Máy scan đang bận", active_job_id="busy-job", active_job_owner="other")
        return {"job_id": "gwjob001"}

    def get_job(self, gw_job_id):
        self.polls += 1
        avail = list(range(1, len(self.pages) + 1))
        return {
            "job_id": gw_job_id,
            "status": self.final_status,
            "pages_scanned": len(self.pages),
            "available_pages": avail,
            "error_code": "no_docs" if self.final_status == "empty" else ("jam_or_cover" if self.final_status == "partial" else None),
            "error_message": None,
        }

    def fetch_page(self, gw_job_id, page_no):
        return self.pages[page_no - 1]

    def delete_page(self, gw_job_id, page_no):
        self.deleted_pages.append(page_no)

    def cancel_job(self, gw_job_id):
        return {"ok": True}

    def delete_job(self, gw_job_id):
        self.deleted_jobs.append(gw_job_id)


def _wait_for_job_terminal(client: TestClient, job_id: str, timeout: float = 10.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        r = client.get(f"/api/scanner/jobs/{job_id}")
        assert r.status_code == 200, r.text
        data = r.json()
        if data["status"] in ("ready", "saved", "empty", "partial", "cancelled", "error"):
            if data["status"] == "ready" and data["ocr_status"] == "running":
                time.sleep(0.05)
                continue
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def test_interactive_scan_preview_edit_and_save_with_drive(scanner_client: TestClient):
    fake_gw = _FakeGateway(
        pages=[
            (_make_text_page_jpeg(), "jpeg", 300),
            (_make_blank_jpeg(), "jpeg", 300),
            (_make_red_stamp_only_jpeg(), "jpeg", 300),
        ],
        final_status="completed",
    )
    vision_reply = json.dumps(
        {
            "title": "Biên bản bàn giao thiết bị iNut",
            "doc_type": "bbbg",
            "doc_number": "01/BBBG",
            "doc_date": "2026-12-13",
            "counterparty": "VNPT Thanh Hóa",
            "rotation_deg": 0,
            "excerpt": "BIÊN BẢN BÀN GIAO THIẾT BỊ INUT",
        },
        ensure_ascii=False,
    )

    with dbmod._SessionLocal() as db:
        folder = Folder(name="Hồ sơ Scan Test", slug="ho-so-scan-test", root_id=0)
        db.add(folder)
        db.commit()
        db.refresh(folder)
        folder.root_id = folder.id
        db.commit()
        folder_id = folder.id

    with (
        patch.object(scanner, "ScannerGatewayClient", return_value=fake_gw),
        patch.object(scanner, "_run_agy_bu_vision", return_value=vision_reply),
    ):
        # Status check
        rs = scanner_client.get("/api/scanner/status")
        assert rs.status_code == 200
        st_json = rs.json()
        assert st_json["gateway_ok"] is True
        assert st_json["devices"][0]["model"] == "fi-6230"
        assert st_json["vision_model"] == "gemini-4-hydrogen-low"
        assert st_json["agy_account"] == "nguyenhuuthoksp@gmail.com"
        assert isinstance(st_json["agy_available"], bool)

        # Start interactive preview scan
        r_start = scanner_client.post(
            "/api/scanner/jobs",
            json={
                "source": "adf_duplex",
                "dpi": 300,
                "color_mode": "color",
                "auto_drop_blank": True,
                "auto_deskew": False,
                "auto_ocr_title": True,
                "auto_save": False,
            },
        )
        assert r_start.status_code == 200, r_start.text
        job_id = r_start.json()["job_id"]
        session_id = r_start.json()["session_id"]

        state = _wait_for_job_terminal(scanner_client, job_id)
        assert state["status"] == "ready"
        assert state["pages_received"] == 3
        assert state["blank_count"] == 1
        assert state["suggested_title"] == "Biên bản bàn giao thiết bị iNut"
        assert state["suggested_doc_type"] == "bbbg"
        assert state["ocr_status"] == "done"
        assert state["ocr_engine"] == "agy-bu:gemini-4-hydrogen-low"
        assert sorted(fake_gw.deleted_pages) == [1, 2, 3]
        assert fake_gw.deleted_jobs == ["gwjob001"]

        pages = state["pages"]
        assert pages[0]["is_blank"] is False and pages[0]["excluded"] is False
        assert pages[1]["is_blank"] is True and pages[1]["excluded"] is True
        assert pages[2]["is_blank"] is False and pages[2]["excluded"] is False  # red stamp preserved!

        # Same-origin thumb & preview endpoints
        rt = scanner_client.get(pages[0]["thumb_url"])
        assert rt.status_code == 200 and rt.headers["content-type"] == "image/webp"
        rp = scanner_client.get(pages[0]["preview_url"])
        assert rp.status_code == 200 and rp.headers["content-type"] == "image/jpeg"

        # Rotate all 180° + verify session resume endpoint
        r_patch = scanner_client.patch(
            f"/api/scanner/sessions/{session_id}/pages",
            json={"rotate_all_delta": 180},
        )
        assert r_patch.status_code == 200
        assert all(p["rotation"] == 180 for p in r_patch.json()["pages"])

        # Re-run OCR on Page 1
        r_ocr = scanner_client.post(f"/api/scanner/sessions/{session_id}/ocr-title")
        assert r_ocr.status_code == 200
        assert r_ocr.json()["suggested_title"] == "Biên bản bàn giao thiết bị iNut"

        # Save to KSP Vault + attach to KSP Drive folder
        r_save = scanner_client.post(
            f"/api/scanner/sessions/{session_id}/save",
            json={
                "title": "Biên bản bàn giao thiết bị iNut - Đã chỉnh sửa",
                "doc_type": "bbbg",
                "folder_id": folder_id,
                "note": "Quét 2 mặt 300 DPI",
            },
        )
        assert r_save.status_code == 200, r_save.text
        saved = r_save.json()
        assert saved["page_count"] == 2  # 3 pages minus 1 excluded blank
        assert saved["document"]["filename"] == "Biên bản bàn giao thiết bị iNut - Đã chỉnh sửa.pdf"
        assert saved["document"]["doc_type"] == "bbbg"
        assert saved["drive_item"] is not None
        assert saved["warnings"] == []

        # Verify physical PDF & DB Document record
        pdf_bytes = storage.read_doc(saved["document"]["doc_id"])
        assert pdf_bytes.startswith(b"%PDF")
        assert len(PdfReader(io.BytesIO(pdf_bytes)).pages) == 2

        with dbmod._SessionLocal() as db:
            doc = db.get(Document, saved["document"]["id"])
            assert doc is not None
            assert doc.source_system == "remote_scanner"
            assert doc.source_external_id == session_id

        # Discard session temp dir
        r_del = scanner_client.delete(f"/api/scanner/sessions/{session_id}")
        assert r_del.status_code == 200
        assert not (get_settings().data_path / "scan_tmp" / session_id).exists()


def test_quick_scan_auto_save_end_to_end(scanner_client: TestClient):
    fake_gw = _FakeGateway(
        pages=[(_make_text_page_jpeg(), "jpeg", 300), (_make_blank_jpeg(), "jpeg", 300)],
        final_status="completed",
    )
    vision_reply = json.dumps(
        {
            "title": "Hóa đơn GTGT mua thiết bị mạng",
            "doc_type": "hoa_don",
            "doc_number": "0001234",
            "doc_date": "2026-12-13",
            "counterparty": "Nhà cung cấp X",
            "rotation_deg": 0,
            "excerpt": "HÓA ĐƠN GIÁ TRỊ GIA TĂNG",
        },
        ensure_ascii=False,
    )

    with (
        patch.object(scanner, "ScannerGatewayClient", return_value=fake_gw),
        patch.object(scanner, "_run_agy_bu_vision", return_value=vision_reply),
    ):
        r_start = scanner_client.post(
            "/api/scanner/jobs",
            json={
                "source": "adf_duplex",
                "dpi": 300,
                "color_mode": "color",
                "auto_drop_blank": True,
                "auto_deskew": False,
                "auto_ocr_title": True,
                "auto_save": True,
            },
        )
        assert r_start.status_code == 200
        state = _wait_for_job_terminal(scanner_client, r_start.json()["job_id"])
        assert state["status"] == "saved"
        assert state["saved_document"] is not None
        assert state["saved_document"]["filename"] == "Hóa đơn GTGT mua thiết bị mạng.pdf"
        assert state["saved_document"]["doc_type"] == "hoa_don"
        assert state["saved_document"]["page_count"] == 1

        # Verify persisted in DB & disk
        with dbmod._SessionLocal() as db:
            doc = db.get(Document, state["saved_document"]["id"])
            assert doc is not None
            assert doc.source_system == "remote_scanner"
            assert storage.exists(doc.doc_id)


def test_quick_scan_auto_rotates_180_and_next_page_ocr_fallback(scanner_client: TestClient):
    # Case 1: Quick Scan auto_save=True applies suggested_rotation=180 to saved PDF
    upside_down = _make_asymmetric_upside_down_jpeg()
    fake_gw = _FakeGateway(
        pages=[(_make_blank_jpeg(), "jpeg", 300), (upside_down, "jpeg", 300)],
        final_status="completed",
    )
    vision_180 = json.dumps(
        {
            "title": "Biên bản bàn giao kiêm phiếu xuất kho",
            "doc_type": "bbbg",
            "doc_number": "",
            "doc_date": "2026-12-13",
            "counterparty": "iNut",
            "rotation_deg": 180,
            "excerpt": "BIÊN BẢN BÀN GIAO KIÊM PHIẾU XUẤT KHO",
        },
        ensure_ascii=False,
    )
    with (
        patch.object(scanner, "ScannerGatewayClient", return_value=fake_gw),
        patch.object(scanner, "_run_agy_bu_vision", return_value=vision_180),
    ):
        r_start = scanner_client.post(
            "/api/scanner/jobs",
            json={
                "source": "adf_duplex",
                "dpi": 300,
                "color_mode": "color",
                "auto_drop_blank": True,
                "auto_deskew": False,
                "auto_ocr_title": True,
                "auto_save": True,
            },
        )
        assert r_start.status_code == 200
        state = _wait_for_job_terminal(scanner_client, r_start.json()["job_id"])
        assert state["status"] == "saved"
        assert state["suggested_rotation"] == 180
        active_pages = [p for p in state["pages"] if not p["excluded"]]
        assert len(active_pages) == 1
        assert active_pages[0]["rotation"] == 180

        pdf_bytes = storage.read_doc(state["saved_document"]["doc_id"])
        reader = PdfReader(io.BytesIO(pdf_bytes))
        assert len(reader.pages) == 1
        embedded = list(reader.pages[0].images)[0].data
        arr = np.array(Image.open(io.BytesIO(embedded)).convert("L"))
        # Dark bar was originally at bottom (y=820..980); after 180° rotation it MUST be at top half!
        top_dark = float(np.mean(arr[: arr.shape[0] // 2, :] < 100))
        bot_dark = float(np.mean(arr[arr.shape[0] // 2 :, :] < 100))
        assert top_dark > 0.05 and bot_dark < 0.01

    # Case 2: Page 1 non-excluded yields timestamp-fallback -> automatically retries Page 2 once
    fake_gw2 = _FakeGateway(
        pages=[(_make_text_page_jpeg(), "jpeg", 300), (_make_text_page_jpeg(), "jpeg", 300)],
        final_status="completed",
    )
    ocr_calls = {"n": 0}

    def fake_extract(settings, image_bytes, *, rotation=0):
        ocr_calls["n"] += 1
        if ocr_calls["n"] == 1:
            return {
                "ocr_status": "fallback",
                "ocr_engine": "timestamp-fallback",
                "suggested_title": "Tai lieu scan 2026-12-14 08-00",
                "suggested_doc_type": "khac",
                "suggested_rotation": None,
                "ocr_excerpt": None,
                "doc_number": "",
                "doc_date": "",
                "counterparty": "",
            }
        return {
            "ocr_status": "done",
            "ocr_engine": "agy-bu:gemini-4-hydrogen-low",
            "suggested_title": "Biên bản nghiệm thu trang 2",
            "suggested_doc_type": "bbnt",
            "suggested_rotation": None,
            "ocr_excerpt": "BIÊN BẢN NGHIỆM THU",
            "doc_number": "",
            "doc_date": "",
            "counterparty": "",
        }

    with (
        patch.object(scanner, "ScannerGatewayClient", return_value=fake_gw2),
        patch.object(scanner, "extract_page1_metadata", side_effect=fake_extract),
    ):
        r2 = scanner_client.post(
            "/api/scanner/jobs",
            json={
                "source": "adf_duplex",
                "auto_drop_blank": True,
                "auto_deskew": False,
                "auto_ocr_title": True,
                "auto_save": True,
            },
        )
        assert r2.status_code == 200
        st2 = _wait_for_job_terminal(scanner_client, r2.json()["job_id"])
        assert ocr_calls["n"] == 2
        assert st2["status"] == "saved"
        assert st2["saved_document"]["filename"] == "Biên bản nghiệm thu trang 2.pdf"
        assert st2["saved_document"]["doc_type"] == "bbnt"


def test_jam_partial_does_not_auto_save_and_busy_returns_409(scanner_client: TestClient):
    # Jam / partial with auto_save=True must stay partial (never auto-save incomplete stack!)
    jam_gw = _FakeGateway(pages=[(_make_text_page_jpeg(), "jpeg", 300)], final_status="partial")
    with (
        patch.object(scanner, "ScannerGatewayClient", return_value=jam_gw),
        patch.object(scanner, "_run_agy_bu_vision", side_effect=scanner.ScannerError("skip")),
        patch.object(scanner, "is_tesseract_vie_available", return_value=False),
    ):
        r = scanner_client.post(
            "/api/scanner/jobs",
            json={"source": "adf_duplex", "auto_save": True, "auto_deskew": False},
        )
        assert r.status_code == 200
        state = _wait_for_job_terminal(scanner_client, r.json()["job_id"])
        assert state["status"] == "partial"
        assert state["saved_document"] is None
        assert state["pages_received"] == 1

    # Busy gateway returns HTTP 409 Conflict immediately
    busy_gw = _FakeGateway(pages=[], busy=True)
    with patch.object(scanner, "ScannerGatewayClient", return_value=busy_gw):
        r409 = scanner_client.post("/api/scanner/jobs", json={"source": "adf_duplex"})
        assert r409.status_code == 409

    # Empty hopper returns clean empty status
    empty_gw = _FakeGateway(pages=[], final_status="empty")
    with patch.object(scanner, "ScannerGatewayClient", return_value=empty_gw):
        r_empty = scanner_client.post("/api/scanner/jobs", json={"source": "adf_duplex", "auto_save": True})
        assert r_empty.status_code == 200
        st_empty = _wait_for_job_terminal(scanner_client, r_empty.json()["job_id"])
        assert st_empty["status"] == "empty"
        assert st_empty["error_code"] == "no_docs"


def test_scanner_auth_rejects_unauthenticated():
    with TestClient(app) as anon:
        r = anon.get("/api/scanner/status")
        assert r.status_code == 401
