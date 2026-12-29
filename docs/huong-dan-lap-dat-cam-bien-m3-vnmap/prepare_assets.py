#!/usr/bin/env python3
"""Prepare all visual assets (V3.0) for the Gateway M3 VNMap Sensor Installation Manual.

- Two photo-embedded wiring diagrams for field technicians:
    00: Station Type 1 (43 sites) — Smoke DHI-HY-C134 + PM/Temp/Hum TT-PM/PMWS-N01 (ID 1)
    01: Station Type 2 (03 sites) — Full Weather + Smoke + PM (ID 1) + Rain (ID 2) + Wind (ID 3)
  Both show exact 4-wire RS-485 + power convention:
    RED = +VDC (24V DC, or 12-15V DC if 24V unavailable)
    BLACK = 0V / GND
    YELLOW / WHITE = RS-485 A+
    BLUE = RS-485 B-
- Color-LED 4-step Smoke Test SOP diagram (02):
    Step 1 Test Linked (jumper ON -> Red LED ON) -> Step 2 Remove Jumper (no smoke -> Red LED OFF) ->
    Step 3 Smoke Test (mini handheld mist/smoke maker recommended for sensor longevity -> Red LED ON) ->
    Step 4 Latch Reset (cut 1L+ 5-10s -> Red LED OFF).
- Retouched real hardware photos (03..08) with ZENOPCB.VN replaced by VNMAP.AI silkscreen.
- Annotated sample 40x30mm VNMap M3 Clabel QR card (09).
"""
from __future__ import annotations

import base64
import shutil
import subprocess
from pathlib import Path

import cairosvg
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SOURCES_DIR = HERE / ".sources"
SRC_SMOKE_DIR = HERE.parent / "dau-bao-khoi-dahua-dhi-hy-c134"
SRC_IMG_DIR = SRC_SMOKE_DIR / "images"
VNMAP_STAR_LOGO = HERE.parent / "hop-quy-tan-thanh-phuong" / "refs" / "vnmap_logo.png"
PRINT_CLABEL = HERE.parent.parent / "scripts" / "print_clabel.py"

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def _img_b64(path: Path, mime: str | None = None) -> str:
    if mime is None:
        ext = path.suffix.lower()
        mime = "image/jpeg" if ext in (".jpg", ".jpeg") else "image/png"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def _sample_pcb_bg(im: Image.Image, box: tuple[int, int, int, int]) -> tuple[int, int, int]:
    x1, y1, x2, y2 = box
    w, h = im.size
    pts = []
    for dx in (-8, -5, 5, 8):
        for y in range(max(0, y1), min(h, y2), max(1, (y2 - y1) // 8)):
            for x in (x1 + dx, x2 + dx):
                if 0 <= x < w and 0 <= y < h:
                    r, g, b = im.getpixel((x, y))
                    if r + g + b < 220:
                        pts.append((r, g, b))
    if not pts:
        return (34, 36, 40)
    pts.sort(key=lambda c: sum(c))
    return pts[len(pts) // 2]


def _replace_silkscreen_with_vnmap(
    im: Image.Image,
    box: tuple[int, int, int, int],
    *,
    rotate_deg: int,
    label_text: str = "VNMAP.AI",
    draw_border: bool = True,
) -> None:
    x1, y1, x2, y2 = box
    bg = _sample_pcb_bg(im, box)
    draw = ImageDraw.Draw(im)
    draw.rectangle((x1 - 3, y1 - 3, x2 + 3, y2 + 3), fill=bg)

    bw = max(12, x2 - x1)
    bh = max(12, y2 - y1)
    long_side, short_side, scale = bh, bw, 3
    badge = Image.new("RGBA", (long_side * scale, short_side * scale), (bg[0], bg[1], bg[2], 255))
    bdraw = ImageDraw.Draw(badge)
    if draw_border:
        bdraw.rounded_rectangle(
            (3, 3, long_side * scale - 4, short_side * scale - 4),
            radius=6,
            fill=(235, 238, 240, 242),
            outline=(245, 248, 250, 255),
            width=3,
        )
        fsize = max(18, int(short_side * scale * 0.62))
        f = _font(fsize, bold=True)
        tb = bdraw.textbbox((0, 0), label_text, font=f)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        while tw > long_side * scale - 22 and fsize > 12:
            fsize -= 2
            f = _font(fsize, bold=True)
            tb = bdraw.textbbox((0, 0), label_text, font=f)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
        tx = (long_side * scale - tw) // 2 - tb[0]
        ty = (short_side * scale - th) // 2 - tb[1]
        bdraw.text((tx, ty), label_text, font=f, fill=(22, 42, 34, 255))
    else:
        fsize = max(16, int(short_side * scale * 0.68))
        f = _font(fsize, bold=True)
        tb = bdraw.textbbox((0, 0), label_text, font=f)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        tx = (long_side * scale - tw) // 2 - tb[0]
        ty = (short_side * scale - th) // 2 - tb[1]
        bdraw.text((tx, ty), label_text, font=f, fill=(232, 236, 238, 255))

    rotated = badge.rotate(rotate_deg, expand=True, resample=Image.Resampling.BICUBIC)
    rotated = rotated.resize((bw, bh), Image.Resampling.LANCZOS)
    im.paste(rotated.convert("RGB"), (x1, y1), rotated.split()[3])


def _draw_callout(
    im: Image.Image,
    target: tuple[int, int],
    box_pos: tuple[int, int],
    lines: list[str],
    *,
    accent: tuple[int, int, int] = (14, 165, 233),
    bg: tuple[int, int, int, int] = (15, 23, 42, 232),
    font_size: int = 28,
) -> None:
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    f_bold = _font(font_size, bold=True)
    f_reg = _font(max(18, int(font_size * 0.84)), bold=False)

    pad_x, pad_y, line_gap = 16, 12, 6
    widths, heights = [], []
    for idx, ln in enumerate(lines):
        f = f_bold if idx == 0 else f_reg
        bb = draw.textbbox((0, 0), ln, font=f)
        widths.append(bb[2] - bb[0])
        heights.append(bb[3] - bb[1])

    bw = max(widths) + pad_x * 2
    bh = sum(heights) + line_gap * (len(lines) - 1) + pad_y * 2
    bx = max(12, min(im.size[0] - bw - 12, box_pos[0]))
    by = max(12, min(im.size[1] - bh - 12, box_pos[1]))

    tx, ty = target
    ax = bx if tx < bx else (bx + bw if tx > bx + bw else tx)
    ay = by if ty < by else (by + bh if ty > by + bh else ty)

    draw.line([(tx, ty), (ax, ay)], fill=(255, 255, 255, 230), width=8)
    draw.line([(tx, ty), (ax, ay)], fill=(accent[0], accent[1], accent[2], 255), width=4)
    draw.ellipse((tx - 14, ty - 14, tx + 14, ty + 14), fill=(255, 255, 255, 240))
    draw.ellipse((tx - 10, ty - 10, tx + 10, ty + 10), fill=(accent[0], accent[1], accent[2], 255))

    draw.rounded_rectangle(
        (bx, by, bx + bw, by + bh),
        radius=12,
        fill=bg,
        outline=(accent[0], accent[1], accent[2], 255),
        width=4,
    )
    cy = by + pad_y
    for idx, ln in enumerate(lines):
        f = f_bold if idx == 0 else f_reg
        color = (255, 255, 255, 255) if idx == 0 else (226, 232, 240, 255)
        bb = draw.textbbox((0, 0), ln, font=f)
        draw.text((bx + pad_x - bb[0], cy - bb[1]), ln, font=f, fill=color)
        cy += heights[idx] + line_gap

    im.paste(Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB"))


def prepare_photos() -> None:
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)

    # 03: Tem đầu báo khói Dahua DHI-HY-C134
    im1 = Image.open(SRC_IMG_DIR / "01-tem-dau-bao-dhi-hy-c134.jpg").convert("RGB")
    im1.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
    im1.save(HERE / "03_tem_dau_bao_khoi_dhi_hy_c134.jpg", quality=88, optimize=True)

    # 04: Đế DHI-TCDZ 4 cọc đấu dây
    im2 = Image.open(SRC_IMG_DIR / "02-de-dhi-tcdz-dau-day.jpg").convert("RGB")
    w2, h2 = im2.size
    _draw_callout(
        im2, (int(w2 * 0.69), int(h2 * 0.63)), (int(w2 * 0.64), int(h2 * 0.78)),
        ["1L+ (Đỏ)", "Nguồn +VDC (24V / 12–15V)"], accent=(220, 38, 38), font_size=33,
    )
    _draw_callout(
        im2, (int(w2 * 0.65), int(h2 * 0.39)), (int(w2 * 0.66), int(h2 * 0.14)),
        ["2L- (Đen)", "Nguồn 0V / GND"], accent=(100, 116, 139), font_size=33,
    )
    _draw_callout(
        im2, (int(w2 * 0.44), int(h2 * 0.68)), (int(w2 * 0.03), int(h2 * 0.78)),
        ["Chân 3 (Cam / Trắng)", "+VDC ra → IN1(+) opto 817"], accent=(234, 88, 12), font_size=33,
    )
    _draw_callout(
        im2, (int(w2 * 0.42), int(h2 * 0.44)), (int(w2 * 0.03), int(h2 * 0.12)),
        ["Chân 4 (Xanh lá / Xanh dương)", "NPN kéo GND → G(IN1-)"], accent=(22, 163, 74), font_size=33,
    )
    im2.thumbnail((1500, 1500), Image.Resampling.LANCZOS)
    im2.save(HERE / "04_de_dhi_tcdz_4_coc_dau_day.jpg", quality=88, optimize=True)

    # 05: Gateway M3 bản độ VNMap (sửa sạch ZENOPCB.VN → VNMAP.AI)
    im3 = Image.open(SRC_IMG_DIR / "03-module-opto-817-302.jpg").convert("RGB")
    _replace_silkscreen_with_vnmap(im3, (802, 194, 856, 446), rotate_deg=-90, label_text="VNMAP.AI")
    _replace_silkscreen_with_vnmap(im3, (249, 674, 287, 849), rotate_deg=90, label_text="VNMAP.AI")

    # Save clean unannotated M3 VNMap cutout for embedding into Diagrams 00 & 01!
    im3.crop((145, 55, 935, 1980)).resize((270, 650), Image.Resampling.LANCZOS).save(
        SOURCES_DIR / "prod_m3_vnmap.jpg", quality=92
    )

    _draw_callout(
        im3, (876, 320), (960, 140),
        ["Gateway M3 VNMap", "Bản độ tích hợp Opto 817 → DI39"], accent=(16, 185, 129), font_size=34,
    )
    _draw_callout(
        im3, (765, 835), (960, 620),
        ["Ngõ vào DI39 (I39)", "Đọc trạng thái báo khói (Slave #200)"], accent=(14, 165, 233), font_size=34,
    )
    _draw_callout(
        im3, (375, 1185), (920, 1010),
        ["JUMPER ĐEN (Kênh 1 & 2)", "1) Chưa tháo: Test Linked (ĐÈN ĐỎ SÁNG)", "2) THÁO RA: Không khói → ĐÈN TẮT!"],
        accent=(220, 38, 38), font_size=30,
    )
    _draw_callout(
        im3, (345, 1420), (920, 1390),
        ["Module Opto PC817C", "Trở 302 = 3 kΩ (an toàn 12–24V)"], accent=(245, 158, 11), font_size=34,
    )
    _draw_callout(
        im3, (355, 1630), (920, 1715),
        ["Cọc IN1(+) & G(IN1-)", "Nhận dây chân 3 & chân 4 từ Khói"], accent=(234, 88, 12), font_size=34,
    )
    im3.thumbnail((1500, 1600), Image.Resampling.LANCZOS)
    im3.save(HERE / "05_gateway_m3_vnmap_opto_817_jumper.jpg", quality=88, optimize=True)

    # 06: Toàn cảnh Test Linked đèn ĐỎ sáng (sửa ZENOPCB → VNMAP + cập nhật đúng 4 màu dây RS-485!)
    im4 = Image.open(SRC_IMG_DIR / "04-bay-jumper-sang-gia.jpg").convert("RGB")
    _replace_silkscreen_with_vnmap(im4, (605, 524, 630, 624), rotate_deg=-90, label_text="VNMAP")
    bg4 = _sample_pcb_bg(im4, (367, 717, 387, 758))
    ImageDraw.Draw(im4).rectangle((365, 715, 390, 758), fill=bg4)
    _draw_callout(
        im4, (455, 922), (735, 845),
        ["ĐÈN ĐỎ 817 SÁNG (Test Linked)", "Chưa tháo jumper → đèn đỏ sáng (App ăn DI39)", "Tháo jumper ra (k có khói) → ĐÈN ĐỎ TẮT!"],
        accent=(220, 38, 38), font_size=30,
    )
    _draw_callout(
        im4, (415, 1295), (30, 1145),
        ["Nguồn DC (24V / 12–15V)", "ĐỎ (+) · ĐEN (-)"], accent=(245, 158, 11), font_size=30,
    )
    _draw_callout(
        im4, (515, 1295), (735, 1255),
        ["Cọc RS-485 (4800 8N1)", "TRẮNG/VÀNG = A+ (Giữa) · XANH DƯƠNG = B- (Phải)"],
        accent=(14, 165, 233), font_size=28,
    )
    _draw_callout(
        im4, (1690, 480), (1300, 1020),
        ["Đầu báo khói quang", "Dahua DHI-HY-C134"], accent=(16, 185, 129), font_size=32,
    )
    im4.thumbnail((1600, 1200), Image.Resampling.LANCZOS)
    im4.save(HERE / "06_test_linked_va_bay_jumper_m3_vnmap.jpg", quality=88, optimize=True)

    # 07: Buồng quang chữ Y (dự phòng khi chưa có máy tạo khói hơi sương mini)
    im5 = Image.open(SRC_IMG_DIR / "05-buong-quang-chu-y.jpg").convert("RGB")
    w5, h5 = im5.size
    _draw_callout(
        im5, (int(w5 * 0.51), int(h5 * 0.52)), (int(w5 * 0.05), int(h5 * 0.07)),
        ["Dự phòng test bàn: Buồng quang chữ Y", "Ưu tiên máy tạo khói hơi sương mini cho bền!"],
        accent=(245, 158, 11), font_size=32,
    )
    im5.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
    im5.save(HERE / "07_buong_quang_chu_y_test_giay_trang.jpg", quality=88, optimize=True)

    # 08: Kết quả test báo khói thực tế (Đèn ĐỎ 817 sáng + LED2 đầu báo sáng đứng)
    im6 = Image.open(SRC_IMG_DIR / "06-test-gia-lap-khoi-bao-chay.jpg").convert("RGB")
    im6 = im6.resize((960, 1280), Image.Resampling.LANCZOS)
    _draw_callout(
        im6, (430, 338), (30, 75),
        ["M3 VNMap: ĐÈN ĐỎ 817 SÁNG RỰC", "App SECOHOME nhảy BÁO KHÓI / CHÁY"],
        accent=(220, 38, 38), font_size=26,
    )
    _draw_callout(
        im6, (640, 935), (30, 1075),
        ["Đầu báo: LED2 ĐỎ sáng đứng (Latch)", "Cắt nguồn + ở 1L+ (5–10s) → Đèn tắt!"],
        accent=(245, 158, 11), font_size=26,
    )
    im6.save(HERE / "08_ket_qua_test_bao_khoi_latch.jpg", quality=90, optimize=True)

    # 09: Mẫu tem xuất xưởng 40x30mm
    raw_lbl = Path("/tmp/m3_vnmap_sample_lbl_raw.png")
    subprocess.run(
        [
            str(PRINT_CLABEL),
            "--m3-vnmap",
            "--device-id", "M3_122026_001",
            "--ble-pin", "123456",
            "--node-type", "M3",
            "--mfg-date", "29/12/2026",
            "--dry-run",
            "--preview-out", str(raw_lbl),
        ],
        check=True,
    )
    lbl = Image.open(raw_lbl).convert("RGB")
    lbl_big = lbl.resize((960, 720), Image.Resampling.NEAREST)
    card = Image.new("RGB", (1600, 920), (241, 245, 249))
    cdraw = ImageDraw.Draw(card)
    cdraw.rectangle((0, 0, 1600, 106), fill=(15, 23, 42))
    logo_star = Image.open(VNMAP_STAR_LOGO).convert("RGBA")
    lh = 58
    lw = int(logo_star.width * lh / logo_star.height)
    logo_star_rs = logo_star.resize((lw, lh), Image.Resampling.LANCZOS)
    cdraw.rounded_rectangle((32, 20, 32 + lw + 28, 20 + lh + 12), radius=10, fill=(255, 255, 255))
    card.paste(logo_star_rs.convert("RGB"), (46, 26), logo_star_rs.split()[3])
    cdraw.text((32 + lw + 50, 26), "MẪU TEM XUẤT XƯỞNG 40×30mm — GATEWAY M3 VNMAP", font=_font(30, True), fill=(248, 250, 252))
    cdraw.text((32 + lw + 50, 66), "Quét mã QR bằng App SECOHOME để tự động tìm BLE, điền PIN 6 số và cài Wi-Fi tại công trình", font=_font(20, False), fill=(148, 163, 184))

    lx, ly = 56, 150
    cdraw.rounded_rectangle((lx + 8, ly + 8, lx + 976, ly + 736), radius=16, fill=(203, 213, 225))
    cdraw.rounded_rectangle((lx - 8, ly - 8, lx + 968, ly + 728), radius=16, fill=(255, 255, 255), outline=(148, 163, 184), width=3)
    card.paste(lbl_big, (lx, ly))

    _draw_callout(
        card, (lx + 548, ly + 215), (1080, 170),
        ["1. Mã thiết bị (Device ID)", "Đối chiếu đúng trạm", "trên App SECOHOME"],
        accent=(14, 165, 233), font_size=26,
    )
    _draw_callout(
        card, (lx + 548, ly + 455), (1080, 415),
        ["2. BLE KEY (PIN 6 số)", "Tự điền khi quét QR hoặc", "chép nhanh khi offline trên App"],
        accent=(245, 158, 11), font_size=26,
    )
    _draw_callout(
        card, (lx + 905, ly + 490), (1080, 660),
        ["3. Mã QR thống nhất", "secohome://ble-wifi?...", "Quét trực tiếp từ Trang chủ App"],
        accent=(16, 185, 129), font_size=26,
    )
    card.save(HERE / "09_mau_tem_qr_ble_m3_vnmap.png", optimize=True)


def build_svg_diagrams() -> None:
    vnmap_b64 = _img_b64(VNMAP_STAR_LOGO)
    m3_b64 = _img_b64(SOURCES_DIR / "prod_m3_vnmap.jpg")
    smoke_b64 = _img_b64(SOURCES_DIR / "prod_smoke.jpg")
    pmws_b64 = _img_b64(SOURCES_DIR / "prod_pmws.png")
    rain_b64 = _img_b64(SOURCES_DIR / "prod_rain.jpg")
    wind_b64 = _img_b64(SOURCES_DIR / "prod_wind.jpg")

    # =========================================================================
    # DIAGRAM 00: STATION TYPE 1 (43 SITES) — Smoke + PM/Temp/Hum (ID 1) ONLY
    # =========================================================================
    svg00 = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 740" width="1280" height="740" style="font-family:'DejaVu Sans',sans-serif;">
  <defs>
    <linearGradient id="bg0" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0b1324"/>
      <stop offset="100%" stop-color="#13223b"/>
    </linearGradient>
    <clipPath id="clipSmoke0"><rect x="44" y="330" width="112" height="122" rx="10"/></clipPath>
    <clipPath id="clipM30"><rect x="410" y="182" width="112" height="256" rx="8"/></clipPath>
    <clipPath id="clipPm0"><rect x="910" y="176" width="318" height="168" rx="10"/></clipPath>
  </defs>

  <rect width="1280" height="740" rx="16" fill="url(#bg0)"/>

  <!-- Header -->
  <rect x="24" y="20" width="1232" height="78" rx="12" fill="#0f172a" stroke="#10b981" stroke-width="2"/>
  <rect x="38" y="32" width="210" height="54" rx="8" fill="#ffffff"/>
  <image href="{vnmap_b64}" x="46" y="37" width="194" height="44" preserveAspectRatio="xMidYMid meet"/>
  <rect x="266" y="31" width="174" height="26" rx="13" fill="#10b981"/>
  <text x="353" y="48" text-anchor="middle" font-size="12.5" font-weight="bold" fill="#052e16">LOẠI 1 · 43 TRẠM</text>
  <text x="454" y="50" font-size="18" font-weight="bold" fill="#f8fafc">SƠ ĐỒ ĐẤU DÂY TRẠM TIÊU CHUẨN (KHÓI + BỤI / NHIỆT / ẨM)</text>
  <text x="266" y="79" font-size="12.5" fill="#cbd5e1">Cấp nguồn 24V DC (không có 24V dùng 12V–15V DC) · Chỉ đấu 2 cảm biến · Dây RS-485: ĐỎ (+) · ĐEN (-) · TRẮNG/VÀNG (A+) · XANH DƯƠNG (B-)</text>

  <!-- LEFT TOP: DC Power Supply -->
  <rect x="28" y="118" width="308" height="148" rx="12" fill="#2a1215" stroke="#ef4444" stroke-width="2.2"/>
  <text x="182" y="143" text-anchor="middle" font-size="14" font-weight="bold" fill="#fecaca">NGUỒN TỔNG DC (CẤP CHUNG)</text>
  <text x="182" y="163" text-anchor="middle" font-size="12" font-weight="bold" fill="#fde047">Chuẩn: 24V DC (≥ 2A ổn áp)</text>
  <text x="182" y="181" text-anchor="middle" font-size="11" fill="#fca5a5">Nếu không có 24V → dùng 12V–15V DC</text>
  <line x1="44" y1="192" x2="320" y2="192" stroke="#7f1d1d" stroke-width="1"/>
  <circle cx="322" cy="216" r="6" fill="#ef4444"/>
  <text x="308" y="220" text-anchor="end" font-size="12.5" font-weight="bold" fill="#f87171">Dây ĐỎ (+VDC)</text>
  <circle cx="322" cy="244" r="6" fill="#cbd5e1"/>
  <text x="308" y="248" text-anchor="end" font-size="12.5" font-weight="bold" fill="#e2e8f0">Dây ĐEN (0V / GND)</text>

  <!-- LEFT BOTTOM: Smoke Detector with real photo -->
  <rect x="28" y="288" width="308" height="296" rx="12" fill="#172554" stroke="#38bdf8" stroke-width="2"/>
  <rect x="44" y="300" width="118" height="22" rx="11" fill="#dc2626"/>
  <text x="103" y="315" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#ffffff">SLAVE ẢO #200</text>
  <text x="174" y="316" font-size="13" font-weight="bold" fill="#e0f2fe">Đầu báo khói quang</text>
  <rect x="42" y="328" width="116" height="126" rx="11" fill="#ffffff" stroke="#38bdf8" stroke-width="1.4"/>
  <image href="{smoke_b64}" x="44" y="330" width="112" height="122" clip-path="url(#clipSmoke0)" preserveAspectRatio="xMidYMid slice"/>
  <text x="168" y="350" font-size="12.5" font-weight="bold" fill="#38bdf8">Dahua DHI-HY-C134</text>
  <text x="168" y="368" font-size="10.8" fill="#cbd5e1">Đế gắn DHI-TCDZ</text>
  <text x="168" y="392" font-size="11.2" font-weight="bold" fill="#fca5a5">• 1L+ (Đỏ): +VDC vào</text>
  <text x="168" y="412" font-size="11.2" font-weight="bold" fill="#e2e8f0">• 2L- (Đen): 0V vào</text>
  <text x="168" y="434" font-size="11.2" font-weight="bold" fill="#fdba74">• Chân 3 (Cam): +VDC ra</text>
  <text x="168" y="454" font-size="11.2" font-weight="bold" fill="#86efac">• Chân 4 (Xanh): NPN</text>
  <rect x="42" y="470" width="280" height="52" rx="7" fill="#0f172a" stroke="#f59e0b" stroke-width="1.2"/>
  <text x="182" y="490" text-anchor="middle" font-size="11" font-weight="bold" fill="#fde68a">Test bằng máy tạo khói hơi sương mini</text>
  <text x="182" y="510" text-anchor="middle" font-size="10.4" fill="#cbd5e1">Chốt Latch: Cắt nguồn + ở 1L+ (5–10s) để Reset</text>
  <rect x="42" y="532" width="280" height="38" rx="7" fill="#7f1d1d" stroke="#ef4444" stroke-width="1.2"/>
  <text x="182" y="549" text-anchor="middle" font-size="10.4" font-weight="bold" fill="#ffffff">LED2 đỏ: Chớp 6s = Chờ · Sáng đứng = Cháy</text>
  <text x="182" y="564" text-anchor="middle" font-size="10" fill="#fef08a">Không có relay khô NO/NC — đấu qua Opto 817</text>

  <!-- CENTER: GATEWAY M3 VNMAP (Real photo + terminal map) -->
  <rect x="394" y="118" width="420" height="466" rx="14" fill="#0f172a" stroke="#10b981" stroke-width="2.6"/>
  <rect x="410" y="130" width="132" height="34" rx="6" fill="#ffffff"/>
  <image href="{vnmap_b64}" x="416" y="133" width="120" height="28" preserveAspectRatio="xMidYMid meet"/>
  <text x="554" y="146" font-size="14.5" font-weight="bold" fill="#34d399">GATEWAY M3 VNMAP</text>
  <text x="554" y="163" font-size="10.8" fill="#94a3b8">Bản độ RS-485 Wi-Fi · tích hợp Opto 817</text>

  <!-- Real photo of M3 board on left inside center card -->
  <rect x="408" y="180" width="116" height="260" rx="9" fill="#1e293b" stroke="#34d399" stroke-width="1.5"/>
  <image href="{m3_b64}" x="410" y="182" width="112" height="256" clip-path="url(#clipM30)" preserveAspectRatio="xMidYMid slice"/>

  <!-- Right half of M3 card: 3 terminal blocks -->
  <!-- Block 1: Power -->
  <rect x="536" y="180" width="264" height="74" rx="8" fill="#1e293b" stroke="#ef4444" stroke-width="1.4"/>
  <text x="548" y="200" font-size="11.2" font-weight="bold" fill="#fecaca">1. Cọc Nguồn DC (Khối xanh trái)</text>
  <text x="548" y="220" font-size="11.2" font-weight="bold" fill="#f87171">• Cọc trái (+): Dây ĐỎ (+VDC)</text>
  <text x="548" y="240" font-size="11.2" font-weight="bold" fill="#e2e8f0">• Cọc phải (-): Dây ĐEN (0V/GND)</text>

  <!-- Block 2: Smoke Opto 817 -->
  <rect x="536" y="266" width="264" height="122" rx="8" fill="#064e3b" fill-opacity="0.5" stroke="#10b981" stroke-width="1.6"/>
  <text x="548" y="286" font-size="11.2" font-weight="bold" fill="#6ee7b7">2. Opto 817 bản độ → chân DI39</text>
  <text x="548" y="306" font-size="11" font-weight="bold" fill="#fdba74">• IN1 (+): Chân 3 Khói (Cam)</text>
  <text x="548" y="325" font-size="11" font-weight="bold" fill="#86efac">• G (IN1-): Chân 4 Khói (Xanh lá)</text>
  <rect x="546" y="336" width="244" height="44" rx="6" fill="#7f1d1d" stroke="#ef4444" stroke-width="1.3"/>
  <text x="668" y="354" text-anchor="middle" font-size="10.2" font-weight="bold" fill="#ffffff">1) Chưa tháo Jumper: ĐÈN ĐỎ SÁNG</text>
  <text x="668" y="371" text-anchor="middle" font-size="10.2" font-weight="bold" fill="#fde047">2) THÁO JUMPER: K khói → ĐÈN TẮT!</text>

  <!-- Block 3: RS-485 -->
  <rect x="536" y="400" width="264" height="106" rx="8" fill="#1e293b" stroke="#38bdf8" stroke-width="1.6"/>
  <text x="548" y="420" font-size="11.2" font-weight="bold" fill="#38bdf8">3. Cọc RS-485 (Khối xanh phải)</text>
  <text x="548" y="438" font-size="10.5" font-weight="bold" fill="#fde68a">Chuẩn 4800 bps · 8N1</text>
  <rect x="548" y="448" width="116" height="46" rx="6" fill="#0f172a" stroke="#eab308" stroke-width="1.4"/>
  <text x="606" y="467" text-anchor="middle" font-size="11.2" font-weight="bold" fill="#fde047">A+ (Cọc giữa)</text>
  <text x="606" y="484" text-anchor="middle" font-size="10" fill="#ffffff">TRẮNG / VÀNG</text>
  <rect x="674" y="448" width="116" height="46" rx="6" fill="#0f172a" stroke="#3b82f6" stroke-width="1.4"/>
  <text x="732" y="467" text-anchor="middle" font-size="11.2" font-weight="bold" fill="#60a5fa">B- (Cọc phải)</text>
  <text x="732" y="484" text-anchor="middle" font-size="10" fill="#bfdbfe">XANH DƯƠNG</text>

  <!-- M3 Green Power LED note -->
  <rect x="408" y="518" width="392" height="52" rx="8" fill="#1e293b" stroke="#22c55e" stroke-width="1.2"/>
  <circle cx="430" cy="544" r="8" fill="#22c55e"/>
  <text x="448" y="540" font-size="11" font-weight="bold" fill="#86efac">Đèn XANH trên bo M3 sáng = Đã có nguồn DC</text>
  <text x="448" y="558" font-size="10.4" fill="#cbd5e1">Quét QR tem 40×30mm bằng App SECOHOME để cài Wi-Fi</text>

  <!-- RIGHT COLUMN: PM/Temp/Hum Sensor (ID 1) with REAL PRODUCT PHOTO -->
  <rect x="892" y="118" width="360" height="466" rx="14" fill="#0f2942" stroke="#38bdf8" stroke-width="2.4"/>
  <rect x="910" y="132" width="96" height="26" rx="13" fill="#0284c7"/>
  <text x="958" y="149" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#ffffff">SLAVE ID 1</text>
  <text x="1018" y="150" font-size="14" font-weight="bold" fill="#e0f2fe">Bụi · Nhiệt · Ẩm (4800 8N1)</text>

  <!-- Real product photo of TT-PM/PMWS-N01 -->
  <rect x="908" y="174" width="322" height="172" rx="11" fill="#ffffff" stroke="#38bdf8" stroke-width="1.6"/>
  <image href="{pmws_b64}" x="910" y="176" width="318" height="168" clip-path="url(#clipPm0)" preserveAspectRatio="xMidYMid meet"/>
  <text x="1072" y="366" text-anchor="middle" font-size="13.5" font-weight="bold" fill="#38bdf8">Model: TT-PM/PMWS-N01</text>
  <text x="1072" y="384" text-anchor="middle" font-size="11" fill="#cbd5e1">(Bản hộp gắn tường hoặc bản tán che nắng ngoài trời)</text>

  <!-- 4-wire color strip for PM sensor -->
  <rect x="910" y="398" width="324" height="106" rx="9" fill="#0f172a" stroke="#eab308" stroke-width="1.4"/>
  <text x="1072" y="418" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#fde047">ĐẤU ĐÚNG 4 MÀU DÂY CHUẨN:</text>
  <rect x="922" y="428" width="144" height="30" rx="5" fill="#7f1d1d"/>
  <text x="994" y="448" text-anchor="middle" font-size="11" font-weight="bold" fill="#ffffff">ĐỎ (Nâu) → +VDC</text>
  <rect x="1078" y="428" width="144" height="30" rx="5" fill="#334155"/>
  <text x="1150" y="448" text-anchor="middle" font-size="11" font-weight="bold" fill="#ffffff">ĐEN → 0V / GND</text>
  <rect x="922" y="466" width="144" height="30" rx="5" fill="#854d0e"/>
  <text x="994" y="486" text-anchor="middle" font-size="11" font-weight="bold" fill="#fef08a">VÀNG / TRẮNG → A+</text>
  <rect x="1078" y="466" width="144" height="30" rx="5" fill="#1d4ed8"/>
  <text x="1150" y="486" text-anchor="middle" font-size="11" font-weight="bold" fill="#ffffff">XANH DƯƠNG → B-</text>

  <text x="914" y="528" font-size="11" fill="#bae6fd">• Reg 0: Độ ẩm %RH (÷10) · Reg 1: Nhiệt °C (INT16 ÷10)</text>
  <text x="914" y="548" font-size="11" fill="#bae6fd">• Reg 2..4: PM2.5, PM10, PM1.0 (µg/m³)</text>
  <text x="914" y="568" font-size="10.8" font-weight="bold" fill="#34d399">• Nguồn: 10–30V DC (chạy tốt cả 12–15V &amp; 24V)</text>

  <!-- WIRES FOR TYPE 1 -->
  <!-- Power RED (+) to M3, Smoke, and PM Sensor -->
  <path d="M 328 216 L 394 216" fill="none" stroke="#ef4444" stroke-width="4"/>
  <path d="M 352 216 L 352 278 L 116 278 L 116 288" fill="none" stroke="#ef4444" stroke-width="3" stroke-dasharray="6 3"/>
  <!-- Power RED (+) and BLACK (-) jumper across top from Source to PM Sensor -->
  <path d="M 366 216 L 366 106 L 848 106 L 848 438 L 892 438" fill="none" stroke="#ef4444" stroke-width="3.5"/>
  <path d="M 328 244 L 394 244" fill="none" stroke="#cbd5e1" stroke-width="3.5"/>
  <path d="M 340 244 L 340 282 L 146 282 L 146 288" fill="none" stroke="#cbd5e1" stroke-width="2.5" stroke-dasharray="6 3"/>
  <path d="M 380 244 L 380 112 L 836 112 L 836 452 L 892 452" fill="none" stroke="#cbd5e1" stroke-width="3"/>

  <!-- Smoke pin 3 (Orange) & pin 4 (Green) -> M3 Opto -->
  <path d="M 336 430 L 364 430 L 364 302 L 394 302" fill="none" stroke="#fb923c" stroke-width="3.5"/>
  <path d="M 336 452 L 376 452 L 376 322 L 394 322" fill="none" stroke="#22c55e" stroke-width="3.5"/>

  <!-- RS-485 A+ (Yellow/White) & B- (Blue) from M3 to PM Sensor -->
  <path d="M 814 472 L 892 472" fill="none" stroke="#facc15" stroke-width="4.5"/>
  <path d="M 814 472 L 892 472" fill="none" stroke="#ffffff" stroke-width="1.5" stroke-dasharray="8 8"/>
  <path d="M 814 494 L 892 494" fill="none" stroke="#3b82f6" stroke-width="4.5"/>

  <!-- Wire legend pills between M3 and PM -->
  <rect x="820" y="388" width="66" height="36" rx="5" fill="#0f172a" stroke="#ef4444" stroke-width="1.2"/>
  <text x="853" y="403" text-anchor="middle" font-size="9.2" font-weight="bold" fill="#f87171">NGUỒN</text>
  <text x="853" y="417" text-anchor="middle" font-size="9" fill="#e2e8f0">Đỏ / Đen</text>
  <rect x="820" y="512" width="66" height="44" rx="5" fill="#0f172a" stroke="#eab308" stroke-width="1.2"/>
  <text x="853" y="529" text-anchor="middle" font-size="9.2" font-weight="bold" fill="#fde047">A+ Vàng</text>
  <text x="853" y="546" text-anchor="middle" font-size="9.2" font-weight="bold" fill="#60a5fa">B- Xanh</text>

  <!-- BOTTOM SUMMARY BAR -->
  <rect x="24" y="608" width="1232" height="108" rx="12" fill="#0f172a" stroke="#10b981" stroke-width="1.8"/>
  <text x="46" y="636" font-size="14" font-weight="bold" fill="#34d399">NGHIỆM THU LOẠI 1 (ÁP DỤNG CHO 43 TRẠM): ĐỦ 6 THẺ SỐNG TRÊN APP SECOHOME</text>
  <text x="46" y="662" font-size="12" fill="#e2e8f0">• Thẻ cần lên số thực: (1) Báo khói DI39 · (2) Độ ẩm %RH · (3) Nhiệt độ °C · (4) Bụi PM2.5 · (5) Bụi PM10 · (6) Bụi PM1.0.</text>
  <text x="46" y="686" font-size="12" fill="#fde68a">• Lưu ý cho thợ: Các thẻ Lượng mưa / Số lần lật gáo / Tốc độ gió / Cấp Beaufort báo Timeout là BÌNH THƯỜNG (43 trạm này không gắn cảm biến Mưa &amp; Gió).</text>
</svg>
"""

    # =========================================================================
    # DIAGRAM 01: STATION TYPE 2 (03 SITES) — FULL (Smoke + PM + Rain + Wind)
    # =========================================================================
    svg01 = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 820" width="1280" height="820" style="font-family:'DejaVu Sans',sans-serif;">
  <defs>
    <linearGradient id="bg1" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0b1324"/>
      <stop offset="100%" stop-color="#13223b"/>
    </linearGradient>
    <clipPath id="clipSmoke1"><rect x="42" y="344" width="94" height="102" rx="8"/></clipPath>
    <clipPath id="clipM31"><rect x="352" y="182" width="106" height="248" rx="8"/></clipPath>
    <clipPath id="clipPm1"><rect x="822" y="136" width="142" height="122" rx="8"/></clipPath>
    <clipPath id="clipRain1"><rect x="822" y="314" width="142" height="148" rx="8"/></clipPath>
    <clipPath id="clipWind1"><rect x="822" y="510" width="142" height="132" rx="8"/></clipPath>
  </defs>

  <rect width="1280" height="820" rx="16" fill="url(#bg1)"/>

  <!-- Header -->
  <rect x="24" y="20" width="1232" height="78" rx="12" fill="#0f172a" stroke="#38bdf8" stroke-width="2"/>
  <rect x="38" y="32" width="210" height="54" rx="8" fill="#ffffff"/>
  <image href="{vnmap_b64}" x="46" y="37" width="194" height="44" preserveAspectRatio="xMidYMid meet"/>
  <rect x="266" y="31" width="186" height="26" rx="13" fill="#38bdf8"/>
  <text x="359" y="48" text-anchor="middle" font-size="12.5" font-weight="bold" fill="#082f49">LOẠI 2 · 03 TRẠM FULL</text>
  <text x="464" y="50" font-size="17.5" font-weight="bold" fill="#f8fafc">SƠ ĐỒ ĐẤU DÂY TRẠM ĐẦY ĐỦ (KHÓI + BỤI + MƯA + GIÓ)</text>
  <text x="266" y="79" font-size="12.5" fill="#cbd5e1">Đấu song song 3 cảm biến RS-485 (4800 8N1) trên ĐÚNG 4 MÀU DÂY: ĐỎ (+) · ĐEN (-) · TRẮNG/VÀNG (A+) · XANH DƯƠNG (B-)</text>

  <!-- LEFT TOP: DC Power -->
  <rect x="24" y="116" width="266" height="148" rx="12" fill="#2a1215" stroke="#ef4444" stroke-width="2"/>
  <text x="157" y="140" text-anchor="middle" font-size="13.2" font-weight="bold" fill="#fecaca">NGUỒN TỔNG DC</text>
  <text x="157" y="160" text-anchor="middle" font-size="11.8" font-weight="bold" fill="#fde047">Chuẩn: 24V DC (≥ 2A)</text>
  <text x="157" y="178" text-anchor="middle" font-size="10.6" fill="#fca5a5">Không có 24V → 12V–15V DC</text>
  <line x1="38" y1="189" x2="276" y2="189" stroke="#7f1d1d" stroke-width="1"/>
  <circle cx="276" cy="213" r="5.5" fill="#ef4444"/>
  <text x="262" y="217" text-anchor="end" font-size="12" font-weight="bold" fill="#f87171">Dây ĐỎ (+VDC)</text>
  <circle cx="276" cy="241" r="5.5" fill="#cbd5e1"/>
  <text x="262" y="245" text-anchor="end" font-size="12" font-weight="bold" fill="#e2e8f0">Dây ĐEN (0V / GND)</text>

  <!-- LEFT BOTTOM: Smoke Detector -->
  <rect x="24" y="294" width="266" height="360" rx="12" fill="#172554" stroke="#38bdf8" stroke-width="2"/>
  <rect x="40" y="308" width="112" height="22" rx="11" fill="#dc2626"/>
  <text x="96" y="323" text-anchor="middle" font-size="10.2" font-weight="bold" fill="#ffffff">SLAVE ẢO #200</text>
  <text x="160" y="324" font-size="12.2" font-weight="bold" fill="#e0f2fe">Báo khói quang</text>
  <rect x="40" y="342" width="98" height="106" rx="9" fill="#ffffff"/>
  <image href="{smoke_b64}" x="42" y="344" width="94" height="102" clip-path="url(#clipSmoke1)" preserveAspectRatio="xMidYMid slice"/>
  <text x="148" y="362" font-size="11.8" font-weight="bold" fill="#38bdf8">Dahua</text>
  <text x="148" y="379" font-size="11.8" font-weight="bold" fill="#38bdf8">DHI-HY-C134</text>
  <text x="148" y="399" font-size="10.2" fill="#cbd5e1">Đế DHI-TCDZ</text>
  <text x="148" y="421" font-size="10.2" fill="#fde68a">Chớp 6s = Chờ</text>
  <text x="148" y="439" font-size="10.2" fill="#fca5a5">Đứng = Cháy</text>

  <text x="40" y="474" font-size="11" font-weight="bold" fill="#fca5a5">• 1L+ (Đỏ): +VDC nguồn vào</text>
  <text x="40" y="494" font-size="11" font-weight="bold" fill="#e2e8f0">• 2L- (Đen): 0V / GND nguồn vào</text>
  <text x="40" y="518" font-size="11" font-weight="bold" fill="#fdba74">• Chân 3 (Cam): +VDC → IN1(+)</text>
  <text x="40" y="538" font-size="11" font-weight="bold" fill="#86efac">• Chân 4 (Xanh): NPN → G(IN1-)</text>

  <rect x="38" y="556" width="238" height="82" rx="8" fill="#7f1d1d" stroke="#ef4444" stroke-width="1.3"/>
  <text x="157" y="576" text-anchor="middle" font-size="10.4" font-weight="bold" fill="#ffffff">QUY TẮC KHÓI M3 BẢN ĐỘ:</text>
  <text x="157" y="595" text-anchor="middle" font-size="10" fill="#fef08a">1) Chưa tháo jumper → ĐÈN ĐỎ SÁNG</text>
  <text x="157" y="612" text-anchor="middle" font-size="10" fill="#bbf7d0">2) Tháo jumper → K khói ĐÈN TẮT!</text>
  <text x="157" y="629" text-anchor="middle" font-size="9.8" fill="#e2e8f0">3) Test hơi sương mini · Reset 5–10s</text>

  <!-- CENTER: GATEWAY M3 VNMAP -->
  <rect x="336" y="116" width="374" height="538" rx="14" fill="#0f172a" stroke="#10b981" stroke-width="2.5"/>
  <rect x="352" y="128" width="124" height="32" rx="6" fill="#ffffff"/>
  <image href="{vnmap_b64}" x="357" y="131" width="114" height="26" preserveAspectRatio="xMidYMid meet"/>
  <text x="488" y="143" font-size="13.8" font-weight="bold" fill="#34d399">GATEWAY M3 VNMAP</text>
  <text x="488" y="160" font-size="10.4" fill="#94a3b8">Bản độ RS-485 Wi-Fi + Opto 817</text>

  <rect x="350" y="180" width="110" height="252" rx="9" fill="#1e293b" stroke="#34d399" stroke-width="1.4"/>
  <image href="{m3_b64}" x="352" y="182" width="106" height="248" clip-path="url(#clipM31)" preserveAspectRatio="xMidYMid slice"/>

  <!-- M3 Right sub-blocks -->
  <rect x="470" y="180" width="226" height="68" rx="8" fill="#1e293b" stroke="#ef4444" stroke-width="1.3"/>
  <text x="480" y="199" font-size="10.8" font-weight="bold" fill="#fecaca">1. Nguồn DC (Khối trái)</text>
  <text x="480" y="218" font-size="10.6" font-weight="bold" fill="#f87171">• (+) Trái: ĐỎ (+VDC)</text>
  <text x="480" y="236" font-size="10.6" font-weight="bold" fill="#e2e8f0">• (-) Phải: ĐEN (0V/GND)</text>

  <rect x="470" y="258" width="226" height="92" rx="8" fill="#064e3b" fill-opacity="0.5" stroke="#10b981" stroke-width="1.4"/>
  <text x="480" y="277" font-size="10.8" font-weight="bold" fill="#6ee7b7">2. Opto 817 → DI39</text>
  <text x="480" y="296" font-size="10.4" font-weight="bold" fill="#fdba74">• IN1 (+): Chân 3 (Cam)</text>
  <text x="480" y="314" font-size="10.4" font-weight="bold" fill="#86efac">• G (IN1-): Chân 4 (Xanh)</text>
  <text x="480" y="336" font-size="10.2" font-weight="bold" fill="#fde047">⚠ Nhớ THÁO JUMPER ĐEN!</text>

  <rect x="470" y="360" width="226" height="106" rx="8" fill="#1e293b" stroke="#38bdf8" stroke-width="1.5"/>
  <text x="480" y="379" font-size="10.8" font-weight="bold" fill="#38bdf8">3. RS-485 (4800 8N1)</text>
  <text x="480" y="396" font-size="10" fill="#cbd5e1">Khối xanh 3 chân bên phải:</text>
  <rect x="480" y="406" width="100" height="48" rx="6" fill="#0f172a" stroke="#eab308" stroke-width="1.4"/>
  <text x="530" y="425" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#fde047">A+ (Giữa)</text>
  <text x="530" y="443" text-anchor="middle" font-size="9.5" fill="#ffffff">TRẮNG/VÀNG</text>
  <rect x="588" y="406" width="98" height="48" rx="6" fill="#0f172a" stroke="#3b82f6" stroke-width="1.4"/>
  <text x="637" y="425" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#60a5fa">B- (Phải)</text>
  <text x="637" y="443" text-anchor="middle" font-size="9.5" fill="#bfdbfe">XANH DƯƠNG</text>

  <!-- 4-WIRE BUS LEGEND INSIDE M3 BOTTOM -->
  <rect x="350" y="480" width="346" height="158" rx="10" fill="#1e293b" stroke="#eab308" stroke-width="1.6"/>
  <text x="523" y="502" text-anchor="middle" font-size="11.8" font-weight="bold" fill="#fde047">QUY TẮC 4 MÀU DÂY CHUNG (RS-485 + NGUỒN)</text>
  <text x="523" y="520" text-anchor="middle" font-size="10.4" fill="#cbd5e1">Cả 3 cảm biến đều đấu SONG SONG đúng 4 màu dây:</text>
  <rect x="364" y="532" width="154" height="40" rx="6" fill="#7f1d1d"/>
  <text x="441" y="557" text-anchor="middle" font-size="12" font-weight="bold" fill="#ffffff">ĐỎ = +VDC</text>
  <rect x="528" y="532" width="154" height="40" rx="6" fill="#334155"/>
  <text x="605" y="557" text-anchor="middle" font-size="12" font-weight="bold" fill="#ffffff">ĐEN = 0V / GND</text>
  <rect x="364" y="582" width="154" height="42" rx="6" fill="#854d0e"/>
  <text x="441" y="608" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#fef08a">TRẮNG / VÀNG = A+</text>
  <rect x="528" y="582" width="154" height="42" rx="6" fill="#1d4ed8"/>
  <text x="605" y="608" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#ffffff">XANH DƯƠNG = B-</text>

  <!-- RIGHT COLUMN: 3 RS-485 SENSORS WITH REAL PRODUCT PHOTOS -->
  <!-- Sensor 1: PM/Temp/Hum (ID 1) -->
  <rect x="808" y="116" width="448" height="162" rx="12" fill="#0f2942" stroke="#38bdf8" stroke-width="2"/>
  <rect x="820" y="134" width="146" height="126" rx="9" fill="#ffffff"/>
  <image href="{pmws_b64}" x="822" y="136" width="142" height="122" clip-path="url(#clipPm1)" preserveAspectRatio="xMidYMid meet"/>
  <rect x="978" y="130" width="82" height="22" rx="11" fill="#0284c7"/>
  <text x="1019" y="145" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#ffffff">SLAVE ID 1</text>
  <text x="1068" y="146" font-size="12.5" font-weight="bold" fill="#e0f2fe">TT-PM/PMWS-N01</text>
  <text x="978" y="170" font-size="11" font-weight="bold" fill="#38bdf8">Bụi PM2.5/10/1.0 · Nhiệt · Ẩm</text>
  <text x="978" y="191" font-size="10.4" fill="#bae6fd">• Reg 0 Ẩm(÷10) · Reg 1 Nhiệt(INT16 ÷10)</text>
  <text x="978" y="209" font-size="10.4" fill="#bae6fd">• Reg 2..4 PM2.5 / PM10 / PM1.0</text>
  <text x="976" y="233" font-size="9.0" font-weight="bold" fill="#fde047">ĐỎ(+) · ĐEN(-) · VÀNG/TRẮNG(A+) · XANH DƯƠNG(B-)</text>
  <text x="978" y="256" font-size="10" fill="#94a3b8">Widget ID 1 → 5 trên App SECOHOME (4800 8N1)</text>

  <!-- Sensor 2: Rain Gauge (ID 2) -->
  <rect x="808" y="296" width="448" height="184" rx="12" fill="#0f2942" stroke="#2563eb" stroke-width="2.2"/>
  <rect x="820" y="312" width="146" height="152" rx="9" fill="#ffffff"/>
  <image href="{rain_b64}" x="822" y="314" width="142" height="148" clip-path="url(#clipRain1)" preserveAspectRatio="xMidYMid slice"/>
  <rect x="978" y="310" width="82" height="22" rx="11" fill="#2563eb"/>
  <text x="1019" y="325" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#ffffff">SLAVE ID 2</text>
  <text x="1068" y="326" font-size="12.5" font-weight="bold" fill="#dbeafe">EPCB ES-RAINF-01</text>
  <text x="978" y="350" font-size="11" font-weight="bold" fill="#60a5fa">Cảm biến Đo lượng mưa gáo lật</text>
  <text x="978" y="370" font-size="10.4" fill="#bfdbfe">• Reg 0 Lượng mưa mm (÷10)</text>
  <text x="978" y="388" font-size="10.4" fill="#bfdbfe">• Reg 1 Số lần lật gáo (÷1)</text>
  <text x="976" y="410" font-size="9.0" font-weight="bold" fill="#fde047">ĐỎ(+) · ĐEN(-) · VÀNG/TRẮNG(A+) · XANH DƯƠNG(B-)</text>
  <rect x="978" y="422" width="264" height="44" rx="6" fill="#172554" stroke="#60a5fa" stroke-width="1.2"/>
  <text x="1110" y="440" text-anchor="middle" font-size="10.2" font-weight="bold" fill="#93c5fd">Cân bọt thủy giữa · Nút App Reset mưa:</text>
  <text x="1110" y="457" text-anchor="middle" font-size="10" fill="#e0f2fe">FC06 · Slave ID 2 · Reg 0 · 0x5A (90)</text>

  <!-- Sensor 3: Wind Speed (ID 3) -->
  <rect x="808" y="498" width="448" height="156" rx="12" fill="#0f2942" stroke="#0d9488" stroke-width="2.2"/>
  <rect x="820" y="508" width="146" height="136" rx="9" fill="#ffffff"/>
  <image href="{wind_b64}" x="822" y="510" width="142" height="132" clip-path="url(#clipWind1)" preserveAspectRatio="xMidYMid slice"/>
  <rect x="978" y="512" width="82" height="22" rx="11" fill="#0d9488"/>
  <text x="1019" y="527" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#ffffff">SLAVE ID 3</text>
  <text x="1068" y="528" font-size="12.5" font-weight="bold" fill="#ccfbf1">EPCB ES-WS-02</text>
  <text x="978" y="552" font-size="11" font-weight="bold" fill="#2dd4bf">Cảm biến Tốc độ gió 3 cốc</text>
  <text x="978" y="572" font-size="10.4" fill="#99f6e4">• Reg 0 Tốc độ gió m/s (÷10)</text>
  <text x="978" y="590" font-size="10.4" fill="#99f6e4">• Reg 1 Cấp gió Beaufort (÷1)</text>
  <text x="976" y="614" font-size="9.0" font-weight="bold" fill="#fde047">ĐỎ(+) · ĐEN(-) · VÀNG/TRẮNG(A+) · XANH DƯƠNG(B-)</text>
  <text x="978" y="636" font-size="10" fill="#94a3b8">Lắp trục đứng thoáng gió · Widget ID 8 → 9</text>

  <!-- 4-WIRE SHARED TRUNK BETWEEN POWER/M3 AND 3 SENSORS -->
  <!-- Power to M3 & Smoke -->
  <path d="M 282 213 L 336 213" fill="none" stroke="#ef4444" stroke-width="3.8"/>
  <path d="M 282 241 L 336 241" fill="none" stroke="#cbd5e1" stroke-width="3.2"/>
  <path d="M 304 213 L 304 276 L 116 276 L 116 294" fill="none" stroke="#ef4444" stroke-width="2.6" stroke-dasharray="5 3"/>
  <path d="M 316 241 L 316 284 L 146 284 L 146 294" fill="none" stroke="#cbd5e1" stroke-width="2.4" stroke-dasharray="5 3"/>
  <!-- Smoke to M3 Opto -->
  <path d="M 290 515 L 310 515 L 310 296 L 336 296" fill="none" stroke="#fb923c" stroke-width="3.2"/>
  <path d="M 290 535 L 322 535 L 322 316 L 336 316" fill="none" stroke="#22c55e" stroke-width="3.2"/>

  <!-- 4-wire parallel trunk right of M3: RED (+), BLACK (-), YELLOW/WHITE (A+), BLUE (B-) -->
  <!-- Red +VDC trunk from power top -->
  <path d="M 304 213 L 304 106 L 734 106 L 734 552 L 808 552" fill="none" stroke="#ef4444" stroke-width="3.2"/>
  <line x1="734" y1="168" x2="808" y2="168" stroke="#ef4444" stroke-width="3.2"/>
  <line x1="734" y1="358" x2="808" y2="358" stroke="#ef4444" stroke-width="3.2"/>
  <!-- Black 0V trunk -->
  <path d="M 316 241 L 316 111 L 748 111 L 748 568 L 808 568" fill="none" stroke="#cbd5e1" stroke-width="2.8"/>
  <line x1="748" y1="184" x2="808" y2="184" stroke="#cbd5e1" stroke-width="2.8"/>
  <line x1="748" y1="374" x2="808" y2="374" stroke="#cbd5e1" stroke-width="2.8"/>
  <!-- Yellow/White A+ trunk from M3 -->
  <path d="M 710 424 L 764 424 L 764 200 L 808 200" fill="none" stroke="#facc15" stroke-width="3.8"/>
  <path d="M 764 424 L 764 584 L 808 584" fill="none" stroke="#facc15" stroke-width="3.8"/>
  <line x1="764" y1="390" x2="808" y2="390" stroke="#facc15" stroke-width="3.8"/>
  <!-- White dash overlay on Yellow to indicate White/Yellow -->
  <line x1="764" y1="200" x2="764" y2="584" stroke="#ffffff" stroke-width="1.4" stroke-dasharray="8 8"/>
  <!-- Blue B- trunk from M3 -->
  <path d="M 710 444 L 780 444 L 780 216 L 808 216" fill="none" stroke="#3b82f6" stroke-width="3.8"/>
  <path d="M 780 444 L 780 600 L 808 600" fill="none" stroke="#3b82f6" stroke-width="3.8"/>
  <line x1="780" y1="406" x2="808" y2="406" stroke="#3b82f6" stroke-width="3.8"/>

  <!-- Junction dots on bus -->
  <circle cx="734" cy="168" r="4" fill="#ef4444"/><circle cx="734" cy="358" r="4" fill="#ef4444"/>
  <circle cx="748" cy="184" r="4" fill="#cbd5e1"/><circle cx="748" cy="374" r="4" fill="#cbd5e1"/>
  <circle cx="764" cy="390" r="4.5" fill="#facc15"/><circle cx="764" cy="424" r="4.5" fill="#facc15"/>
  <circle cx="780" cy="406" r="4.5" fill="#3b82f6"/><circle cx="780" cy="444" r="4.5" fill="#3b82f6"/>

  <!-- BOTTOM SUMMARY BAR -->
  <rect x="24" y="676" width="1232" height="122" rx="12" fill="#0f172a" stroke="#38bdf8" stroke-width="1.8"/>
  <text x="46" y="704" font-size="14" font-weight="bold" fill="#38bdf8">NGHIỆM THU LOẠI 2 (ÁP DỤNG CHO 03 TRẠM FULL): ĐỦ 11/11 THẺ SỐNG TRÊN APP SECOHOME</text>
  <text x="46" y="730" font-size="11.8" fill="#e2e8f0">• Trước khi đấu chung 3 cảm biến RS-485: kiểm tra/đặt riêng đúng Slave ID (1 = Bụi/Nhiệt/Ẩm · 2 = Mưa · 3 = Gió), cùng 4800 8N1 (tránh trùng ID 1).</text>
  <text x="46" y="754" font-size="11.8" fill="#fde68a">• Quy tắc dây 4 lõi không thể nhầm: ĐỎ = +VDC · ĐEN = 0V/GND · TRẮNG hoặc VÀNG = A+ (cọc giữa) · XANH DƯƠNG = B- (cọc phải).</text>
  <text x="46" y="778" font-size="11.8" fill="#86efac">• Test xong cảm biến mưa (rót nước lật gáo) nhớ bấm nút "Reset bộ đếm mưa" (0x5A) trên App SECOHOME để đưa về 0.0 mm trước khi bàn giao.</text>
</svg>
"""

    # =========================================================================
    # DIAGRAM 02: 4-STEP COLOR-LED SMOKE RULE + MINI HANDHELD MIST/SMOKE MAKER
    # =========================================================================
    svg02 = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 560" width="1280" height="560" style="font-family:'DejaVu Sans',sans-serif;">
  <defs>
    <linearGradient id="bg2" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0b1324"/>
      <stop offset="100%" stop-color="#172038"/>
    </linearGradient>
    <marker id="arr2" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#f59e0b"/>
    </marker>
  </defs>

  <rect width="1280" height="560" rx="16" fill="url(#bg2)"/>

  <!-- Header -->
  <rect x="24" y="20" width="1232" height="68" rx="12" fill="#0f172a" stroke="#ef4444" stroke-width="1.8"/>
  <rect x="38" y="30" width="190" height="48" rx="8" fill="#ffffff"/>
  <image href="{vnmap_b64}" x="46" y="34" width="174" height="40" preserveAspectRatio="xMidYMid meet"/>
  <text x="246" y="50" font-size="17.5" font-weight="bold" fill="#fef2f2">QUY TRÌNH 4 BƯỚC &amp; CHÚ Ý ĐÈN MÀU — MẠCH BÁO KHÓI M3 BẢN ĐỘ VNMAP</text>
  <text x="246" y="73" font-size="12" fill="#fca5a5">Test Linked (chưa tháo jumper → ĐÈN ĐỎ SÁNG) → Tháo Jumper (không khói → ĐÈN ĐỎ TẮT) → Test khói hơi sương mini → Reset 5–10s</text>

  <!-- STEP 1 -->
  <rect x="24" y="108" width="286" height="352" rx="14" fill="#1e293b" stroke="#f59e0b" stroke-width="2.2"/>
  <rect x="40" y="122" width="150" height="26" rx="13" fill="#f59e0b"/>
  <text x="115" y="139" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#0f172a">BƯỚC 1 · TEST LINKED</text>
  <text x="40" y="172" font-size="14.2" font-weight="bold" fill="#fef3c7">Chưa tháo Jumper đen</text>
  <text x="40" y="194" font-size="11" fill="#cbd5e1">Đấu xong dây Khói vào M3, cấp</text>
  <text x="40" y="211" font-size="11" fill="#cbd5e1">nguồn 24V (hoặc 12–15V DC).</text>
  <text x="40" y="228" font-size="11" fill="#cbd5e1">Giữ NGUYÊN nắp jumper đen</text>
  <text x="40" y="245" font-size="11" fill="#cbd5e1">cắm trên kênh 1 module 817.</text>
  <!-- LED Visual Box -->
  <rect x="38" y="260" width="258" height="108" rx="9" fill="#0f172a" stroke="#ef4444" stroke-width="1.4"/>
  <circle cx="72" cy="294" r="14" fill="#ef4444"/>
  <circle cx="72" cy="294" r="21" fill="none" stroke="#ef4444" stroke-width="2.5" opacity="0.5"/>
  <text x="102" y="289" font-size="12.5" font-weight="bold" fill="#f87171">ĐÈN ĐỎ 817: SÁNG</text>
  <text x="102" y="308" font-size="10.4" fill="#e2e8f0">M3 đèn XANH nguồn sáng</text>
  <line x1="50" y1="326" x2="284" y2="326" stroke="#334155" stroke-width="1"/>
  <text x="167" y="348" text-anchor="middle" font-size="10.8" font-weight="bold" fill="#fde047">✔ App SECOHOME ăn DI39!</text>
  <text x="40" y="394" font-size="10.8" font-weight="bold" fill="#38bdf8">Ý nghĩa bước này:</text>
  <text x="40" y="413" font-size="10.5" fill="#e2e8f0">Chứng minh mạch Opto → DI39</text>
  <text x="40" y="430" font-size="10.5" fill="#e2e8f0">→ App đã nối thông (linked)</text>
  <text x="40" y="447" font-size="10.5" fill="#e2e8f0">100% trước khi test khói.</text>

  <line x1="312" y1="284" x2="334" y2="284" stroke="#f59e0b" stroke-width="3.2" marker-end="url(#arr2)"/>

  <!-- STEP 2 -->
  <rect x="338" y="108" width="286" height="352" rx="14" fill="#2b1215" stroke="#ef4444" stroke-width="2.6"/>
  <rect x="354" y="122" width="166" height="26" rx="13" fill="#dc2626"/>
  <text x="437" y="139" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#ffffff">BƯỚC 2 · THÁO JUMPER!</text>
  <text x="354" y="172" font-size="14.2" font-weight="bold" fill="#fecaca">Rút bỏ Jumper trên M3</text>
  <text x="354" y="194" font-size="11" fill="#fee2e2">Rút hẳn nắp nhựa jumper đen</text>
  <text x="354" y="211" font-size="11" fill="#fee2e2">trên module 817 của bo M3 ra</text>
  <text x="354" y="228" font-size="11" fill="#fee2e2">để cách ly mass hoàn toàn</text>
  <text x="354" y="245" font-size="11" fill="#fee2e2">(do M3 bản độ VNMap).</text>
  <!-- LED Visual Box -->
  <rect x="352" y="260" width="258" height="108" rx="9" fill="#0f172a" stroke="#10b981" stroke-width="1.5"/>
  <circle cx="386" cy="294" r="14" fill="#1e293b" stroke="#64748b" stroke-width="2.5"/>
  <text x="416" y="289" font-size="12.5" font-weight="bold" fill="#6ee7b7">ĐÈN ĐỎ 817: TẮT HẲN</text>
  <text x="416" y="308" font-size="10.4" fill="#cbd5e1">Đầu báo chớp đỏ 6s / lần</text>
  <line x1="364" y1="326" x2="598" y2="326" stroke="#334155" stroke-width="1"/>
  <text x="481" y="348" text-anchor="middle" font-size="10.8" font-weight="bold" fill="#34d399">✔ App SECOHOME: "Bình thường"</text>
  <rect x="352" y="382" width="258" height="64" rx="7" fill="#7f1d1d" stroke="#f87171" stroke-width="1.2"/>
  <text x="481" y="402" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#ffffff">⚠ CẤM QUÊN THÁO JUMPER!</text>
  <text x="481" y="420" text-anchor="middle" font-size="10.2" fill="#fef08a">Không có khói mà đèn đỏ vẫn sáng</text>
  <text x="481" y="436" text-anchor="middle" font-size="10.2" fill="#fef08a">= chưa tháo jumper hoặc chập mass.</text>

  <line x1="626" y1="284" x2="648" y2="284" stroke="#f59e0b" stroke-width="3.2" marker-end="url(#arr2)"/>

  <!-- STEP 3 -->
  <rect x="652" y="108" width="286" height="352" rx="14" fill="#0f2942" stroke="#38bdf8" stroke-width="2.2"/>
  <rect x="668" y="122" width="154" height="26" rx="13" fill="#38bdf8"/>
  <text x="745" y="139" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#082f49">BƯỚC 3 · TEST KHÓI</text>
  <text x="668" y="172" font-size="14.2" font-weight="bold" fill="#e0f2fe">Dùng hơi sương mini</text>
  <text x="668" y="194" font-size="11" fill="#bae6fd">Xịt máy tạo khói cầm tay kiểu</text>
  <text x="668" y="211" font-size="11" fill="#bae6fd">hơi sương mini (hoặc chai xịt</text>
  <text x="668" y="228" font-size="11" fill="#bae6fd">test khói) cách khe 15–20 cm,</text>
  <text x="668" y="245" font-size="11" fill="#bae6fd">chờ 6–18 giây (1–3 nhịp quét).</text>
  <!-- LED Visual Box -->
  <rect x="666" y="260" width="258" height="108" rx="9" fill="#0f172a" stroke="#ef4444" stroke-width="1.5"/>
  <circle cx="700" cy="294" r="14" fill="#ef4444"/>
  <circle cx="700" cy="294" r="21" fill="none" stroke="#ef4444" stroke-width="2.5" opacity="0.6"/>
  <text x="730" y="289" font-size="12.2" font-weight="bold" fill="#fca5a5">CẢ 2 ĐÈN ĐỎ SÁNG</text>
  <text x="730" y="308" font-size="10.4" fill="#e2e8f0">LED2 sáng đứng + 817 sáng</text>
  <line x1="678" y1="326" x2="912" y2="326" stroke="#334155" stroke-width="1"/>
  <text x="795" y="348" text-anchor="middle" font-size="10.8" font-weight="bold" fill="#f87171">✔ App nhảy "BÁO KHÓI / CHÁY"</text>
  <rect x="666" y="382" width="258" height="64" rx="7" fill="#064e3b" stroke="#34d399" stroke-width="1.2"/>
  <text x="795" y="402" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#6ee7b7">★ MẸO CHO BỀN CẢM BIẾN:</text>
  <text x="795" y="420" text-anchor="middle" font-size="10.2" fill="#e2e8f0">Mua máy tạo khói hơi sương mini</text>
  <text x="795" y="436" text-anchor="middle" font-size="10.2" fill="#e2e8f0">sạch buồng quang, không ám muội!</text>

  <line x1="940" y1="284" x2="962" y2="284" stroke="#f59e0b" stroke-width="3.2" marker-end="url(#arr2)"/>

  <!-- STEP 4 -->
  <rect x="966" y="108" width="290" height="352" rx="14" fill="#064e3b" fill-opacity="0.38" stroke="#10b981" stroke-width="2.2"/>
  <rect x="982" y="122" width="166" height="26" rx="13" fill="#10b981"/>
  <text x="1065" y="139" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#052e16">BƯỚC 4 · RESET LATCH</text>
  <text x="982" y="172" font-size="14.2" font-weight="bold" fill="#d1fae5">Cắt nguồn 1L+ (5–10s)</text>
  <text x="982" y="194" font-size="11" fill="#a7f3d0">Hết khói đèn ĐỎ KHÔNG tự tắt</text>
  <text x="982" y="211" font-size="11" fill="#a7f3d0">(chốt tự giữ chuẩn EN 54-7).</text>
  <text x="982" y="228" font-size="11" fill="#a7f3d0">Ngắt nguồn +VDC vào chân 1L+</text>
  <text x="982" y="245" font-size="11" fill="#a7f3d0">khoảng 5–10 giây rồi cấp lại.</text>
  <!-- LED Visual Box -->
  <rect x="980" y="260" width="262" height="108" rx="9" fill="#0f172a" stroke="#10b981" stroke-width="1.5"/>
  <circle cx="1014" cy="294" r="14" fill="#1e293b" stroke="#64748b" stroke-width="2.5"/>
  <text x="1044" y="289" font-size="12.5" font-weight="bold" fill="#6ee7b7">ĐÈN ĐỎ 817: TẮT HẲN</text>
  <text x="1044" y="308" font-size="10.4" fill="#cbd5e1">LED2 quay lại chớp 6s / lần</text>
  <line x1="992" y1="326" x2="1230" y2="326" stroke="#334155" stroke-width="1"/>
  <text x="1111" y="348" text-anchor="middle" font-size="10.8" font-weight="bold" fill="#34d399">✔ App về xanh "Bình thường"</text>
  <text x="982" y="394" font-size="10.8" font-weight="bold" fill="#fde047">Trước khi bàn giao:</text>
  <text x="982" y="413" font-size="10.5" fill="#e2e8f0">• Chắc chắn đã tháo jumper đen</text>
  <text x="982" y="430" font-size="10.5" fill="#e2e8f0">• Chắc chắn đèn ĐỎ 817 đã tắt</text>
  <text x="982" y="447" font-size="10.5" fill="#e2e8f0">• Đóng kín nắp đầu báo &amp; tủ.</text>

  <!-- Footer -->
  <rect x="24" y="478" width="1232" height="62" rx="10" fill="#0f172a" stroke="#334155" stroke-width="1.2"/>
  <text x="44" y="503" font-size="11.5" font-weight="bold" fill="#fca5a5">CẤM TUYỆT ĐỐI:</text>
  <text x="164" y="503" font-size="11" fill="#e2e8f0">Không dùng bật lửa / xì gas (nguy cơ cháy nổ + gas trong suốt không báo), không đốt nhang/thuốc lá khói dầu dày dễ bám bẩn buồng quang.</text>
  <text x="44" y="525" font-size="11" fill="#94a3b8">Ghi chú nguồn: Nguồn chuẩn 24V DC (dòng kích opto PC817C ~6.9 mA); nếu không có 24V có thể dùng 12V–15V DC (ưu tiên 15V DC để đầu báo khói ổn định nhất).</text>
</svg>
"""

    for stem, content in [
        ("00_so_do_loai_1_43_tram_khoi_bui_m3_vnmap", svg00),
        ("01_so_do_loai_2_3_tram_full_mua_gio_m3_vnmap", svg01),
        ("02_quy_tac_den_mau_test_linked_go_jumper_m3", svg02),
    ]:
        png_path = HERE / f"{stem}.png"
        cairosvg.svg2png(bytestring=content.encode("utf-8"), write_to=str(png_path), scale=1.5)
        print(f"Rendered {png_path.name} ({png_path.stat().st_size} bytes)")


def main() -> None:
    HERE.mkdir(parents=True, exist_ok=True)
    prepare_photos()
    build_svg_diagrams()
    for src_name, dst_name in (
        ("DHI-HY-C134-Datasheet-Rev001.001.pdf", "ref_01_DHI-HY-C134-Datasheet-Rev001.001.pdf"),
        ("DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf", "ref_02_DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf"),
    ):
        src = SRC_SMOKE_DIR / "refs" / src_name
        dst = HERE / dst_name
        if src.is_file() and not dst.exists():
            shutil.copy2(src, dst)
    print("ALL V3 ASSETS PREPARED SUCCESSFULLY")


if __name__ == "__main__":
    main()
