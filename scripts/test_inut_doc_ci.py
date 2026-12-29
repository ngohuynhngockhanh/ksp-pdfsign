#!/usr/bin/env python3
"""Offline unit & regression tests for /home/ksp/ksp-pdfsign/scripts/inut_doc_ci.py.

Tests every positive & negative CI gate (Gates #1-#9) with zero live Drive/Telegram mutations.
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

import httpx
import pytest
from PIL import Image, ImageDraw

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import inut_doc_ci as ci  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers to synthesize realistic offline test bundles
# ---------------------------------------------------------------------------
def _make_png(path: Path, width: int = 1440, height: int = 810, seed: int = 1) -> Path:
    """Create a rich, high-entropy 16:9 PNG (>30 KB each) simulating a real UI screenshot."""
    img = Image.new("RGB", (width, height), (11, 19, 36))
    draw = ImageDraw.Draw(img)
    for y in range(0, height, 6):
        c1 = (15 + (y * seed) % 90, 30 + (y * 3) % 120, 60 + (y * 5) % 140)
        draw.line([(0, y), (width, y)], fill=c1, width=2)
    for x in range(40, width - 40, 28):
        for y in range(40, height - 40, 28):
            col = ((x * seed + y) % 220 + 20, (x + y * 2) % 200 + 30, (x * 3 + y) % 210 + 25)
            draw.rectangle([x, y, x + 18, y + 18], fill=col, outline=(56, 189, 248))
    draw.rectangle([60, 60, width - 60, 150], fill=(16, 46, 44), outline=(245, 158, 11), width=4)
    path.write_bytes(_img_to_png_bytes(img))
    return path


def _img_to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=1)
    return buf.getvalue()


GOLDEN_MD = """# Hướng dẫn sử dụng iNut PC #5 | Cài đặt đọc Modbus RTU với iNut PC và FUXA SCADA

> **Lưu ý thiết bị:** Thiết bị iNut Smartcity khi xuất xưởng từ 12/2026 sẽ được tích hợp sẵn; nếu thiết bị chưa có, vui lòng liên hệ Công ty Cổ phần iNut (iNut JSC) để được hỗ trợ cập nhật OTA và mua gói nâng cấp.

## 1. Bộ Metadata YouTube Copy-Paste (YouTube Publish Kit)

- **Tiêu đề chính:** `Hướng dẫn sử dụng iNut PC #5 | Cài đặt đọc Modbus RTU với iNut PC và FUXA SCADA`
- **Mô tả chuẩn & Mục lục Timeline:**
  - `00:00` Giới thiệu bài toán 2 cổng USB RS-485
  - `02:30` Cấu hình Baudrate trên iNut Go Industrial
- **Thumbnail:** Chủ đề Dark Navy Cockpit, nhãn `TẬP #5`, độ dài đề xuất <= 18 từ.

## 2. Checklist Chuẩn Bị, Bảo Mật & Khóa An Toàn Trước Khi Quay

| Hạng mục | Yêu cầu chuẩn bị |
| --- | --- |
| Thiết bị | iNut PC truy cập tại `http://<IP-thiết-bị>:2023` và FUXA `:1881` |
| Bảo mật & Che mờ | Che mờ tên nhà máy khách hàng, KHÔNG bấm Save lên thẻ sản xuất thật |

## 3. Sơ Đồ Kiến Trúc & Bảng Quy Đổi Phép Chia

![Sơ đồ kiến trúc 2 cổng USB RS-485 kết nối FUXA SCADA](01_kien_truc.png)

| Tag | Thanh ghi | Giá trị thô | Công thức phép chia (Divisor / Scale) | Kết quả |
| --- | --- | --- | --- | --- |
| `V2` | `300001` | `2250` | `Divisor = 10` (`this / 10`) | `225.0 V` |
| `Cos2` | `300009` | `42` | `Scale Expression: this / 100` | `0.42` |

```mermaid
sequenceDiagram
    participant Sensor as Cảm biến RS-485
    participant Mbusd as mbusd :502
    participant FUXA as FUXA SCADA
    FUXA->>Mbusd: FC04 Slave ID 2
    Mbusd->>Sensor: Khung RTU 9600 8N1
    Sensor-->>Mbusd: Raw 2250
    Mbusd-->>FUXA: 2250 -> 225.0 V
```

## 4. Hướng Dẫn Thao Tác Từng Bước Kèm Ảnh

### Bước 1: Mở giao diện iNut Go Industrial và cấu hình 2 khe USB RS-485

Mở trình duyệt tới `http://<IP-thiết-bị>:2023`, chọn mục **Mạng & USB RS-485** rồi chọn tab **2. USB RS-485 & mbusd**.
Kiểm tra trạng thái `CH340_0` và cấu hình cổng `502` cùng `503`.

![Cấu hình 2 khe USB RS-485 và Baudrate trên iNut Go Industrial](02_cau_hinh_rs485.png)

```json
{"sample_html_in_code_is_ok": "<div>ignored</div>", "port": 502}
```

## 5. Bảng Shot List 7 Cột & Kịch Bản Lời Thoại TTS

| Shot # | Thời lượng | Loại cảnh | Ảnh tham chiếu | Phải thấy rõ | Khung Highlight | Lưu ý che mờ |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 0:00–0:20 | Slide | `01_kien_truc.png` | 2 cổng USB :502/:503 | Khung Cyan | Không lộ tên trạm |
| 2 | 0:20–1:30 | Split-Spotlight | `02_cau_hinh_rs485.png` | Baudrate 9600 8N1 | Khung Vàng | Che thanh địa chỉ |

### Kịch Bản Lời Thoại Chuẩn TTS & Bảng Phiên Âm TTS

Lời thoại mẫu: Bạn mở trang cấu hình iNut Go Industrial và chọn đúng cổng USB RS-485. [PAUSE 2s]

| Thuật ngữ | Phiên âm / Cách đọc TTS |
| --- | --- |
| `RS-485` | R-S bốn tám lăm |
| `Divisor` | Hệ số chia |

## 6. Ma Trận 4 Lỗi Thường Gặp (Troubleshooting)

| Lỗi | Triệu chứng | Nguyên nhân | Cách xử lý |
| --- | --- | --- | --- |
| 1 | Không lên Hex | Sai Baudrate hoặc ngược dây A/B | Kiểm tra datasheet cảm biến và đảo dây A/B |
| 2 | Sai giá trị 10x | Quên đặt hệ số chia Divisor | Điền Divisor 10 hoặc Scale Expression `this / 10` |
| 3 | Xung đột cổng | Trỏ nhầm cổng 1502 thay vì 502 | Đổi cổng Modbus TCP về 502 hoặc 503 |
| 4 | Nghẽn bus | Bật Socket Reuse khi có nhiều Slave | Tắt Socket Reuse trên từng Device FUXA |

## 7. Tóm Tắt 4 Bước & Nhá Hàng Tập Tiếp Theo

1. Cắm cảm biến RS-485 vào cổng USB của iNut PC.
2. Cấu hình Baudrate và 2 khe `mbusd` (`:502`, `:503`) trên iNut Go Industrial.
3. Khai báo Device và hệ số chia `Divisor` / `Scale Mode` trong FUXA SCADA.
4. Kiểm chứng dữ liệu thời gian thực và giám sát từ xa.

Hẹn gặp bạn ở tập tiếp theo về giao thức MQTT và cảnh báo tự động! Hãy đăng ký kênh để không bỏ lỡ, chúc bạn triển khai thành công.
"""


def _create_golden_bundle(tmp_path: Path) -> Path:
    bdir = tmp_path / "bundle"
    bdir.mkdir()
    (bdir / "Huong_Dan_Test.md").write_text(GOLDEN_MD, encoding="utf-8")
    _make_png(bdir / "01_kien_truc.png", 1440, 810, seed=1)
    _make_png(bdir / "02_cau_hinh_rs485.png", 1440, 810, seed=2)
    return bdir


# ---------------------------------------------------------------------------
# Gate #1, #3, #4, #5 & Editorial Tests (lint)
# ---------------------------------------------------------------------------
def test_lint_golden_bundle_passes(tmp_path: Path) -> None:
    bdir = _create_golden_bundle(tmp_path)
    rep = ci.lint_bundle(bdir, strict_editorial=True)
    assert rep.passed, f"Expected PASS, got errors: {rep.errors}"
    assert rep.errors == []
    assert rep.warnings == []
    assert all(rep.editorial_checks.values())
    assert rep.editorial_checks["block_8_recap_and_next_episode"] is True
    assert rep.stats["md_image_refs"] == 2
    assert rep.stats["unrewritten_images"] == 0
    assert rep.stats["escaped_html_tags"] == 0
    assert rep.stats["toc_count"] >= 6


def test_lint_strict_editorial_flags_missing_block_8(tmp_path: Path) -> None:
    bdir = _create_golden_bundle(tmp_path)
    md_p = bdir / "Huong_Dan_Test.md"
    trimmed = md_p.read_text(encoding="utf-8").split("## 7. Tóm Tắt 4 Bước")[0]
    md_p.write_text(trimmed, encoding="utf-8")
    rep = ci.lint_bundle(bdir, strict_editorial=True)
    assert not rep.passed
    assert rep.editorial_checks["block_8_recap_and_next_episode"] is False
    assert any("block_8_recap_and_next_episode" in e for e in rep.errors)


def test_lint_rejects_multiple_markdown_files(tmp_path: Path) -> None:
    bdir = _create_golden_bundle(tmp_path)
    (bdir / "extra.md").write_text("# Extra\n", encoding="utf-8")
    rep = ci.lint_bundle(bdir)
    assert not rep.passed
    assert any("2 tệp .md" in e for e in rep.errors)


def test_lint_rejects_images_subfolder_and_path_prefix(tmp_path: Path) -> None:
    bdir = _create_golden_bundle(tmp_path)
    sub = bdir / "images"
    sub.mkdir()
    _make_png(sub / "03_nested.png")
    md_p = bdir / "Huong_Dan_Test.md"
    md_p.write_text(md_p.read_text(encoding="utf-8").replace("(01_kien_truc.png)", "(images/01_kien_truc.png)"), encoding="utf-8")
    rep = ci.lint_bundle(bdir)
    assert not rep.passed
    assert any("thư mục con 'images/'" in e for e in rep.errors)
    assert any("images/01_kien_truc.png" in e for e in rep.errors)


def test_lint_rejects_missing_orphan_empty_alt_and_bad_png(tmp_path: Path) -> None:
    bdir = _create_golden_bundle(tmp_path)
    _make_png(bdir / "99_orphan.png")
    (bdir / "01_kien_truc.png").write_bytes(b"NOT_A_PNG_HEADER_AT_ALL")
    _make_png(bdir / "02_cau_hinh_rs485.png", width=400, height=225)
    md_p = bdir / "Huong_Dan_Test.md"
    txt = md_p.read_text(encoding="utf-8")
    txt = txt.replace("![Sơ đồ kiến trúc 2 cổng USB RS-485 kết nối FUXA SCADA](01_kien_truc.png)", "![](01_kien_truc.png)\n\n![Missing](missing_shot.png)")
    md_p.write_text(txt, encoding="utf-8")

    rep = ci.lint_bundle(bdir)
    assert not rep.passed
    joined = "\n".join(rep.errors)
    assert "trống mô tả alt text" in joined
    assert "Thiếu tệp ảnh 'missing_shot.png'" in joined
    assert "Ảnh mồ côi" in joined and "99_orphan.png" in joined
    assert "Sai chữ ký PNG" in joined
    assert "chiều rộng 400px < 720px" in joined


def test_lint_rejects_raw_html_non_sequence_mermaid_and_manual_toc(tmp_path: Path) -> None:
    bdir = _create_golden_bundle(tmp_path)
    md_p = bdir / "Huong_Dan_Test.md"
    bad_additions = (
        "\n\n## Mục lục thủ công\n"
        "1. [Đi tới bước 1](#1-buoc-1)\n\n"
        "Dòng có thẻ HTML vỡ <br> và <div>raw</div>.\n\n"
        "```mermaid\nflowchart LR\n  A --> B\n```\n"
    )
    md_p.write_text(md_p.read_text(encoding="utf-8") + bad_additions, encoding="utf-8")

    rep = ci.lint_bundle(bdir)
    assert not rep.passed
    joined = "\n".join(rep.errors)
    assert "thẻ HTML thô" in joined
    assert "không phải sequenceDiagram" in joined
    assert "link neo mục lục thủ công" in joined
    assert "bị escape thành chữ" in joined


@pytest.mark.parametrize(
    "leak_snippet,expected_rule",
    [
        ("Chạy ansible-playbook deploy.yml", "ansible_tooling"),
        ("```bash\nmake inut-update\n```", "internal_makefile"),
        ("Thư mục /build/armbian-build/ansible", "internal_armbian_path"),
        ("Xem tại /home/ksp/secret.txt", "internal_home_path"),
        ("Kết nối ssh -F config root@host", "ssh_command"),
        ("IP VPN là 77.88.207.58:2023", "tinc_vpn_ip"),
        ("Controller 172.16.5.180", "internal_controller_ip"),
        ("NAS nội bộ 172.32.0.100", "internal_nas_ip"),
        ("Token đọc từ inut-crm.token", "crm_token_file"),
        ("Authorization: Bearer abcdef123456", "bearer_token"),
        ("https://api.telegram.org/bot123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ1234/send", "telegram_bot_token"),
        ("login với password=supersecret", "plaintext_password_assign"),
        ("Cấu hình nằm trong file .env trên server", "dotenv_reference"),
    ],
)
def test_lint_security_and_internal_ops_scanner(tmp_path: Path, leak_snippet: str, expected_rule: str) -> None:
    bdir = _create_golden_bundle(tmp_path)
    md_p = bdir / "Huong_Dan_Test.md"
    md_p.write_text(md_p.read_text(encoding="utf-8") + f"\n\n{leak_snippet}\n", encoding="utf-8")
    rep = ci.lint_bundle(bdir)
    assert not rep.passed, f"Rule {expected_rule} should have failed for: {leak_snippet}"
    assert any(expected_rule in e for e in rep.errors), f"Expected {expected_rule} in {rep.errors}"


def test_lint_metadata_and_custom_forbid_regex(tmp_path: Path) -> None:
    bdir = _create_golden_bundle(tmp_path)
    md_p = bdir / "Huong_Dan_Test.md"
    md_p.write_text(md_p.read_text(encoding="utf-8") + "\nNhà máy THUỶ ĐIỆN VIỆT LONG.\n", encoding="utf-8")
    rep = ci.lint_bundle(
        bdir,
        extra_metadata_texts=["Hướng dẫn trên 77.88.207.58"],
        forbid_regexes=[r"THUỶ ĐIỆN VIỆT LONG|NẬM HÓP"],
    )
    assert not rep.passed
    joined = "\n".join(rep.errors)
    assert "tinc_vpn_ip" in joined
    assert "custom_forbid_1" in joined


# ---------------------------------------------------------------------------
# Gate #6 Tests (WeasyPrint PDF + pypdf verification)
# ---------------------------------------------------------------------------
def test_pdf_build_and_pypdf_verification(tmp_path: Path) -> None:
    bdir = _create_golden_bundle(tmp_path)
    rep = ci.build_and_verify_pdf(bdir)
    assert rep.passed, f"PDF build failed: {rep.errors}"
    pdf_p = Path(rep.pdf_path)
    assert pdf_p.is_file()
    assert pdf_p.name == "Huong_Dan_Test.pdf"
    assert rep.size_bytes >= 50_000
    assert rep.page_count >= 2
    assert rep.embedded_image_count >= 2
    assert rep.extracted_text_chars >= 200


# ---------------------------------------------------------------------------
# Gate #7, #8, #9 Mocked HTTP Pipeline Tests (ZERO live Drive/Telegram writes)
# ---------------------------------------------------------------------------
class _FakeKspDriveServer:
    """In-memory fake of ksp-pdfsign /api/drive/*, /api/public/drive/*, /d/<tok>/report & /api/telegram/*."""

    def __init__(self) -> None:
        self.folders: dict[int, dict[str, Any]] = {}
        self.items: dict[int, dict[str, Any]] = {}
        self.item_bytes: dict[int, bytes] = {}
        self.shares: dict[int, dict[str, Any]] = {}
        self.next_folder_id = 100
        self.next_item_id = 500
        self.next_share_id = 10
        self.telegram_calls: list[dict[str, Any]] = []
        self.telegram_doc_calls: list[dict[str, Any]] = []
        self.force_bad_default_view = False
        self.force_escaped_br = False
        self.force_nested_zip = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method

        # Admin: list folders
        if method == "GET" and path == "/api/drive/folders":
            q = (request.url.params.get("search") or "").lower()
            items = [
                f for f in self.folders.values()
                if not q or q in f["project_code"].lower() or q in f["name"].lower()
            ]
            return httpx.Response(200, json={"items": items, "total": len(items)})

        # Admin: create folder
        if method == "POST" and path == "/api/drive/folders":
            body = json.loads(request.content.decode("utf-8"))
            fid = self.next_folder_id
            self.next_folder_id += 1
            fobj = {
                "id": fid,
                "parent_id": None,
                "name": body["name"],
                "project_code": body.get("project_code", ""),
                "customer_name": body.get("customer_name", ""),
                "description": body.get("description", ""),
                "cover_meta": body.get("cover_meta") or {},
                "is_archived": False,
            }
            self.folders[fid] = fobj
            return httpx.Response(200, json={"folder": fobj, "items": [], "shares": []})

        # Admin: get/patch folder
        if path.startswith("/api/drive/folders/") and path.count("/") == 4:
            fid = int(path.rsplit("/", 1)[1])
            fobj = self.folders[fid]
            if method == "GET":
                fitems = [it for it in self.items.values() if it["folder_id"] == fid]
                return httpx.Response(200, json={"folder": fobj, "items": fitems})
            if method == "PATCH":
                body = json.loads(request.content.decode("utf-8"))
                fobj.update({k: v for k, v in body.items() if v is not None})
                return httpx.Response(200, json=fobj)

        # Admin: upload file to folder
        if method == "POST" and path.endswith("/upload") and path.startswith("/api/drive/folders/"):
            fid = int(path.split("/")[4])
            # Extract multipart filename & raw payload cleanly
            ct = request.headers.get("content-type", "")
            boundary = ct.split("boundary=")[-1].strip().encode("utf-8")
            parts = request.content.split(b"--" + boundary)
            fname = "upload.bin"
            raw_file = b""
            for part in parts:
                if b'name="file"' in part and b"\r\n\r\n" in part:
                    hdr, body_p = part.split(b"\r\n\r\n", 1)
                    raw_file = body_p[:-2] if body_p.endswith(b"\r\n") else body_p
                    m = ci.re.search(rb'filename="([^"]+)"', hdr)
                    if m:
                        fname = m.group(1).decode("utf-8")
            iid = self.next_item_id
            self.next_item_id += 1
            ext = Path(fname).suffix.lower()
            item = {
                "id": iid,
                "folder_id": fid,
                "display_name": fname,
                "original_filename": fname,
                "file_ext": ext,
                "file_size": len(raw_file),
                "sha256": hashlib.sha256(raw_file).hexdigest(),
                "is_pinned": False,
                "sort_order": 0,
                "section_tag": "",
                "note": "",
            }
            self.items[iid] = item
            self.item_bytes[iid] = raw_file
            return httpx.Response(200, json={"items": [item], "count": 1})

        # Admin: patch/delete item
        if path.startswith("/api/drive/items/"):
            iid = int(path.split("/")[4])
            if method == "PATCH":
                body = json.loads(request.content.decode("utf-8"))
                self.items[iid].update({k: v for k, v in body.items() if v is not None})
                return httpx.Response(200, json=self.items[iid])
            if method == "DELETE":
                self.items.pop(iid, None)
                self.item_bytes.pop(iid, None)
                return httpx.Response(200, json={"ok": True, "deleted_item_id": iid})

        # Admin: folder shares
        if path.endswith("/shares") and path.startswith("/api/drive/folders/"):
            fid = int(path.split("/")[4])
            if method == "GET":
                fsh = [s for s in self.shares.values() if s["folder_id"] == fid]
                return httpx.Response(200, json={"items": fsh})
            if method == "POST":
                body = json.loads(request.content.decode("utf-8"))
                sid = self.next_share_id
                self.next_share_id += 1
                tok = f"tok_{fid}_{sid}"
                sh = {
                    "id": sid,
                    "folder_id": fid,
                    "token": tok,
                    "share_url": f"https://ksp-pdf-signer.p2p.inut.io.vn/d/{tok}",
                    "url": f"https://ksp-pdf-signer.p2p.inut.io.vn/d/{tok}",
                    "revoked": False,
                    "expired": False,
                    **body,
                }
                self.shares[sid] = sh
                return httpx.Response(200, json=sh)

        if method == "PATCH" and path.startswith("/api/drive/shares/"):
            sid = int(path.split("/")[4])
            body = json.loads(request.content.decode("utf-8"))
            self.shares[sid].update(body)
            return httpx.Response(200, json=self.shares[sid])

        # Public: /api/public/drive/<tok>
        if method == "GET" and path.startswith("/api/public/drive/"):
            rest = path[len("/api/public/drive/"):].split("/")
            tok = rest[0]
            sh = next((s for s in self.shares.values() if s["token"] == tok), None)
            if not sh:
                return httpx.Response(404)
            fid = sh["folder_id"]
            fobj = dict(self.folders[fid])
            if self.force_bad_default_view:
                fobj["cover_meta"] = {}
            fitems = [it for it in self.items.values() if it["folder_id"] == fid]

            if len(rest) == 1:
                return httpx.Response(200, json={"locked": False, "folder": fobj, "items": fitems})
            if rest[1] == "items" and len(rest) == 4 and rest[3] == "view":
                iid = int(rest[2])
                ext = self.items[iid]["file_ext"]
                ctype = "image/png" if ext == ".png" else "application/octet-stream"
                return httpx.Response(200, content=self.item_bytes[iid], headers={"content-type": ctype})
            if rest[1] == "download.zip":
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w") as zf:
                    for it in fitems:
                        arc = f"images/{it['original_filename']}" if (self.force_nested_zip and it["file_ext"] == ".png") else it["original_filename"]
                        zf.writestr(arc, self.item_bytes[it["id"]])
                return httpx.Response(200, content=buf.getvalue(), headers={"content-type": "application/zip"})

        # Public: /d/<tok>/report
        if method == "GET" and path.startswith("/d/") and path.endswith("/report"):
            tok = path.split("/")[2]
            sh = next(s for s in self.shares.values() if s["token"] == tok)
            fid = sh["folder_id"]
            fitems = [it for it in self.items.values() if it["folder_id"] == fid]
            md_it = next(it for it in fitems if it["file_ext"] == ".md")
            sib = {
                it["original_filename"].lower(): {
                    "url": f"/api/public/drive/{tok}/items/{it['id']}/view",
                    "download_url": f"/api/public/drive/{tok}/items/{it['id']}/download",
                    "ext": it["file_ext"],
                    "name": it["original_filename"],
                }
                for it in fitems
            }
            html_out = ci.markdown_preview.render_markdown_preview_html(
                self.item_bytes[md_it["id"]],
                title=md_it["original_filename"],
                sibling_media=sib,
            )
            if self.force_escaped_br:
                html_out = html_out.replace("</main>", "<p>&lt;br&gt;</p></main>")
            return httpx.Response(200, text=html_out, headers={"content-type": "text/html; charset=utf-8"})

        # Telegram send
        if method == "POST" and path == "/api/telegram/send":
            body = json.loads(request.content.decode("utf-8"))
            self.telegram_calls.append(body)
            return httpx.Response(200, json={"ok": True, "delivered_count": 1, "message": body["message"]})

        if method == "POST" and path == "/api/telegram/send-document":
            self.telegram_doc_calls.append({"raw": request.content.decode("latin1")})
            return httpx.Response(200, json={"ok": True, "delivered_count": 1, "filename": "guide.pdf"})

        return httpx.Response(404, json={"detail": f"Unhandled {method} {path}"})


def test_publish_idempotent_and_verify_and_telegram(tmp_path: Path) -> None:
    bdir = _create_golden_bundle(tmp_path)
    assert ci.lint_bundle(bdir, strict_editorial=True).passed
    pdf_rep = ci.build_and_verify_pdf(bdir)
    assert pdf_rep.passed

    fake = _FakeKspDriveServer()
    client = httpx.Client(base_url="http://127.0.0.1:2032", transport=httpx.MockTransport(fake.handler))

    # 1st publish
    m1 = ci.publish_bundle(
        bdir,
        project_code="GUIDE-TEST-05",
        folder_name="Hướng Dẫn Test #5",
        description="Mô tả test",
        http_client=client,
    )
    assert m1["folder_action"] == "created"
    assert m1["share_action"] == "created"
    assert m1["default_view"] == "files"
    assert (bdir / ci.PUBLISH_RESULT_FILENAME).is_file()
    # Ensure .publish-result.json was NOT uploaded and all 4 real files WERE uploaded
    uploaded_names = {it["original_filename"] for it in fake.items.values()}
    assert uploaded_names == {"Huong_Dan_Test.md", "Huong_Dan_Test.pdf", "01_kien_truc.png", "02_cau_hinh_rs485.png"}
    # Ensure .md and .pdf pinned and PNGs carry alt captions as Drive notes
    md_item = next(it for it in fake.items.values() if it["file_ext"] == ".md")
    pdf_item = next(it for it in fake.items.values() if it["file_ext"] == ".pdf")
    png_item = next(it for it in fake.items.values() if it["original_filename"] == "01_kien_truc.png")
    assert md_item["is_pinned"] is True and md_item["sort_order"] == 10
    assert pdf_item["is_pinned"] is True and pdf_item["sort_order"] == 20
    assert png_item["section_tag"] == "screenshot" and "Sơ đồ kiến trúc" in png_item["note"]
    # Share link notify_telegram defaults to True (Video Delivery Gate tracking on by default)
    assert fake.shares[m1["share_id"]]["notify_telegram"] is True

    # 2nd publish (idempotent — unchanged files skipped, token preserved)
    m2 = ci.publish_bundle(
        bdir,
        project_code="GUIDE-TEST-05",
        folder_name="Hướng Dẫn Test #5",
        http_client=client,
    )
    assert m2["folder_action"] == "reused"
    assert m2["share_action"] == "reused"
    assert m2["token"] == m1["token"]
    assert all(f["action"] == "unchanged" for f in m2["files"])

    # Modify .md and re-publish -> only .md updated, token still stable
    md_p = bdir / "Huong_Dan_Test.md"
    md_p.write_text(md_p.read_text(encoding="utf-8") + "\n<!-- wait no html -->\n".replace("<!-- wait no html -->", "Cập nhật nhẹ."), encoding="utf-8")
    m3 = ci.publish_bundle(bdir, project_code="GUIDE-TEST-05", folder_name="Hướng Dẫn Test #5", http_client=client)
    actions_by_name = {f["filename"]: f["action"] for f in m3["files"]}
    assert actions_by_name["Huong_Dan_Test.md"] == "updated"
    assert actions_by_name["01_kien_truc.png"] == "unchanged"
    assert m3["token"] == m1["token"]

    # Gate #8 verify (positive)
    ver_ok = ci.verify_published(bdir, run_playwright=False, http_client=client)
    assert ver_ok["passed"], f"Verify failed: {ver_ok}"
    assert ver_ok["report_images_verified"] == 2
    assert ver_ok["zip_entries"] == 4

    # Gate #8 negative: Album Mode hijack (missing default_view="files")
    fake.force_bad_default_view = True
    ver_album = ci.verify_published(bdir, run_playwright=False, http_client=client)
    assert not ver_album["passed"]
    assert any("default_view" in e for e in ver_album["errors"])
    fake.force_bad_default_view = False

    # Gate #8 negative: escaped <br> in /report HTML
    fake.force_escaped_br = True
    ver_br = ci.verify_published(bdir, run_playwright=False, http_client=client)
    assert not ver_br["passed"]
    assert any("escape" in e for e in ver_br["errors"])
    fake.force_escaped_br = False

    # Gate #8 negative: non-flat nested folder inside ZIP
    fake.force_nested_zip = True
    ver_zip = ci.verify_published(bdir, run_playwright=False, http_client=client)
    assert not ver_zip["passed"]
    assert any("không phẳng" in e for e in ver_zip["errors"])
    fake.force_nested_zip = False

    # Gate #9 Telegram dry-run & live mock — ALWAYS speak_tts=False!
    tg_dry = ci.send_telegram_notification(
        bdir,
        title="Test & Demo <FUXA>",
        dry_run=True,
    )
    assert tg_dry["dry_run"] is True
    assert tg_dry["payload"]["speak_tts"] is False
    assert tg_dry["payload"]["parse_mode"] == "HTML"
    assert "Test &amp; Demo &lt;FUXA&gt;" in tg_dry["payload"]["message"]
    assert m1["report_url"] in tg_dry["payload"]["message"]
    assert m1["folder_url"] in tg_dry["payload"]["message"]

    tg_live = ci.send_telegram_notification(
        bdir,
        title="Modbus RTU & FUXA <SCADA>",
        attach_pdf=True,
        http_client=client,
    )
    assert tg_live["ok"] is True
    assert tg_live["speak_tts"] is False
    assert tg_live["pdf_attached"] is True
    assert len(fake.telegram_calls) == 1
    assert fake.telegram_calls[0]["speak_tts"] is False
    assert "Modbus RTU &amp; FUXA &lt;SCADA&gt;" in fake.telegram_calls[0]["message"]
    assert len(fake.telegram_doc_calls) == 1
    raw_doc = fake.telegram_doc_calls[0]["raw"]
    assert 'name="speak_tts"\r\n\r\nfalse' in raw_doc
    assert "Modbus RTU &amp; FUXA &lt;SCADA&gt;" in raw_doc
    assert "Modbus RTU & FUXA <SCADA>" not in raw_doc
    client.close()


def test_run_pipeline_halts_immediately_on_lint_failure(tmp_path: Path) -> None:
    bdir = _create_golden_bundle(tmp_path)
    md_p = bdir / "Huong_Dan_Test.md"
    md_p.write_text(md_p.read_text(encoding="utf-8") + "\nLeak 77.88.207.58\n", encoding="utf-8")
    rc = ci.main([
        "run",
        str(bdir),
        "--project-code",
        "HALT-TEST",
        "--folder-name",
        "Halt Test",
        "--skip-telegram",
        "--skip-playwright",
    ])
    assert rc == 1
    # Must NOT have generated PDF or .publish-result.json after lint failed!
    assert not (bdir / "Huong_Dan_Test.pdf").exists()
    assert not (bdir / ci.PUBLISH_RESULT_FILENAME).exists()


def test_notify_drive_opens_default_true_and_opt_out(tmp_path: Path) -> None:
    parser = ci.build_arg_parser()

    # Default True on both publish and run; --notify-drive-opens backward-compatible; --no-notify-drive-opens opts out
    for cmd in ("publish", "run"):
        base_argv = [cmd, str(tmp_path), "--project-code", "TEST-NOTIFY", "--folder-name", "Test Notify"]
        assert parser.parse_args(base_argv).notify_drive_opens is True
        assert parser.parse_args([*base_argv, "--notify-drive-opens"]).notify_drive_opens is True
        assert parser.parse_args([*base_argv, "--no-notify-drive-opens"]).notify_drive_opens is False

    # End-to-end mock publish with explicit opt-out sets notify_telegram=False on create & reuse
    bdir = _create_golden_bundle(tmp_path)
    assert ci.build_and_verify_pdf(bdir).passed
    fake = _FakeKspDriveServer()
    client = httpx.Client(base_url="http://127.0.0.1:2032", transport=httpx.MockTransport(fake.handler))
    try:
        m_off = ci.publish_bundle(
            bdir,
            project_code="GUIDE-OPT-OUT",
            folder_name="Opt Out Tracking",
            notify_drive_opens=False,
            http_client=client,
        )
        assert fake.shares[m_off["share_id"]]["notify_telegram"] is False

        # Re-publishing with default (True) re-enables notify_telegram on reused share
        m_on = ci.publish_bundle(
            bdir,
            project_code="GUIDE-OPT-OUT",
            folder_name="Opt Out Tracking",
            http_client=client,
        )
        assert m_on["share_id"] == m_off["share_id"]
        assert fake.shares[m_on["share_id"]]["notify_telegram"] is True
    finally:
        client.close()
