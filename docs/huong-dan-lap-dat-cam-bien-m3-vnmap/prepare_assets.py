#!/usr/bin/env python3
"""Prepare all visual assets for the M3 VNMap Sensor Installation Manual.

- Replaces ZENOPCB.VN PCB silkscreen with crisp VNMAP branding on real test photos.
- Adds clean high-contrast Vietnamese technical callouts (Jumper, DI39, IN1/G, 24V, RS-485).
- Renders sample 40x30mm VNMap M3 Clabel QR card (dummy sample ID/PIN).
- Generates two publication-grade SVG technical diagrams + @2x PNG exports via CairoSVG.
"""
from __future__ import annotations

import base64
import shutil
import subprocess
from pathlib import Path

import cairosvg
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SRC_SMOKE_DIR = HERE.parent / "dau-bao-khoi-dahua-dhi-hy-c134"
SRC_IMG_DIR = SRC_SMOKE_DIR / "images"
VNMAP_WORDMARK = Path("/home/ksp/inut-meet/frontend/public/vnmap-logo-transparent.png")
VNMAP_STAR_LOGO = HERE.parent / "hop-quy-tan-thanh-phuong" / "refs" / "vnmap_logo.png"
PRINT_CLABEL = HERE.parent.parent / "scripts" / "print_clabel.py"

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def _img_b64(path: Path, mime: str = "image/png") -> str:
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def _sample_pcb_bg(im: Image.Image, box: tuple[int, int, int, int]) -> tuple[int, int, int]:
    """Sample dark matte-black PCB color just outside the silkscreen box."""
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
    mid = pts[len(pts) // 2]
    return mid


def _replace_silkscreen_with_vnmap(
    im: Image.Image,
    box: tuple[int, int, int, int],
    *,
    rotate_deg: int,
    label_text: str = "VNMAP.AI",
    draw_border: bool = True,
) -> None:
    """Cleanly paint out old PCB silkscreen box and stamp realistic rotated VNMAP silkscreen."""
    x1, y1, x2, y2 = box
    bg = _sample_pcb_bg(im, box)
    draw = ImageDraw.Draw(im)
    # Paint over slightly expanded box so no white edge of old border remains
    draw.rectangle((x1 - 3, y1 - 3, x2 + 3, y2 + 3), fill=bg)

    bw = max(12, x2 - x1)
    bh = max(12, y2 - y1)
    # Build horizontal silkscreen badge then rotate into place
    long_side = bh
    short_side = bw
    scale = 3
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
        # Draw crisp VNMAP wordmark in dark charcoal/emerald to match real white-boxed silkscreen
        # (matching IO-0 / GND / 5V white-fill inverted silkscreen boxes on the same PCB!)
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
    bg: tuple[int, int, int, int] = (15, 23, 42, 230),
    font_size: int = 28,
) -> None:
    """Draw a high-contrast callout pill with leader line and target dot."""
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
    bx, by = box_pos
    bx = max(12, min(im.size[0] - bw - 12, bx))
    by = max(12, min(im.size[1] - bh - 12, by))

    # Anchor point on box edge closest to target
    tx, ty = target
    ax = bx if tx < bx else (bx + bw if tx > bx + bw else tx)
    ay = by if ty < by else (by + bh if ty > by + bh else ty)

    # Leader line (white halo + accent stroke)
    draw.line([(tx, ty), (ax, ay)], fill=(255, 255, 255, 230), width=8)
    draw.line([(tx, ty), (ax, ay)], fill=(accent[0], accent[1], accent[2], 255), width=4)
    # Target ring
    draw.ellipse((tx - 14, ty - 14, tx + 14, ty + 14), fill=(255, 255, 255, 240))
    draw.ellipse((tx - 10, ty - 10, tx + 10, ty + 10), fill=(accent[0], accent[1], accent[2], 255))

    # Pill card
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
    # 02: Tem đầu báo khói Dahua DHI-HY-C134
    im1 = Image.open(SRC_IMG_DIR / "01-tem-dau-bao-dhi-hy-c134.jpg").convert("RGB")
    im1.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
    im1.save(HERE / "02_tem_dau_bao_khoi_dhi_hy_c134.jpg", quality=88, optimize=True)

    # 03: Đế DHI-TCDZ với chú thích 4 cọc rõ nét
    im2 = Image.open(SRC_IMG_DIR / "02-de-dhi-tcdz-dau-day.jpg").convert("RGB")
    w2, h2 = im2.size
    _draw_callout(
        im2, (int(w2 * 0.69), int(h2 * 0.63)), (int(w2 * 0.66), int(h2 * 0.78)),
        ["1L+ (Đỏ dày)", "Nguồn +24V DC vào"], accent=(220, 38, 38), font_size=34,
    )
    _draw_callout(
        im2, (int(w2 * 0.65), int(h2 * 0.39)), (int(w2 * 0.68), int(h2 * 0.14)),
        ["2L- (Đen dày)", "Nguồn 0V / GND vào"], accent=(100, 116, 139), font_size=34,
    )
    _draw_callout(
        im2, (int(w2 * 0.44), int(h2 * 0.68)), (int(w2 * 0.03), int(h2 * 0.78)),
        ["Chân 3 (Cam mảnh)", "+24V ra → IN1(+) opto 817"], accent=(234, 88, 12), font_size=34,
    )
    _draw_callout(
        im2, (int(w2 * 0.42), int(h2 * 0.44)), (int(w2 * 0.03), int(h2 * 0.12)),
        ["Chân 4 (Xanh lá)", "NPN kéo GND → G(IN1-)"], accent=(22, 163, 74), font_size=34,
    )
    im2.thumbnail((1500, 1500), Image.Resampling.LANCZOS)
    im2.save(HERE / "03_de_dhi_tcdz_4_coc_dau_day.jpg", quality=88, optimize=True)

    # 04: Gateway M3 bản độ VNMap (sửa 2 logo ZENOPCB.VN → VNMAP.AI + chú thích Jumper/DI39/Opto 817)
    im3 = Image.open(SRC_IMG_DIR / "03-module-opto-817-302.jpg").convert("RGB")
    # Replace top-right & mid-left ZENOPCB.VN silkscreen boxes cleanly
    _replace_silkscreen_with_vnmap(im3, (802, 194, 856, 446), rotate_deg=-90, label_text="VNMAP.AI")
    _replace_silkscreen_with_vnmap(im3, (249, 674, 287, 849), rotate_deg=90, label_text="VNMAP.AI")
    # Add crisp callouts on the right side (plenty of clean gray cloth background!)
    _draw_callout(
        im3, (876, 320), (960, 140),
        ["Gateway M3 VNMap", "Bản độ tích hợp Opto 817 → DI39"], accent=(16, 185, 129), font_size=34,
    )
    _draw_callout(
        im3, (765, 835), (960, 620),
        ["Ngõ vào DI39 (I39)", "Đọc trạng thái báo khói (Slave #200)"], accent=(14, 165, 233), font_size=34,
    )
    _draw_callout(
        im3, (375, 1185), (920, 1020),
        ["JUMPER ĐEN (Kênh 1 & 2)", "1) Cắm test linked · 2) GỠ HỞ khi chạy!"], accent=(220, 38, 38), font_size=34,
    )
    _draw_callout(
        im3, (345, 1420), (920, 1380),
        ["Module Opto PC817C", "Trở 302 = 3 kΩ (~6.9 mA @ 24V)"], accent=(245, 158, 11), font_size=34,
    )
    _draw_callout(
        im3, (355, 1630), (920, 1710),
        ["Cọc IN1(+) & G(IN1-)", "Nhận dây 3 (Cam) & 4 (Xanh lá) từ Khói"], accent=(234, 88, 12), font_size=34,
    )
    im3.thumbnail((1500, 1600), Image.Resampling.LANCZOS)
    im3.save(HERE / "04_gateway_m3_vnmap_opto_817_jumper.jpg", quality=88, optimize=True)

    # 05: Toàn cảnh Test Linked & Bẫy Jumper sáng giả (sửa ZENOPCB.VN → VNMAP + chú thích Nguồn/RS485/817)
    im4 = Image.open(SRC_IMG_DIR / "04-bay-jumper-sang-gia.jpg").convert("RGB")
    _replace_silkscreen_with_vnmap(im4, (605, 524, 630, 624), rotate_deg=-90, label_text="VNMAP")
    # Mid-left silkscreen is half covered by cable; paint over cleanly with PCB black
    bg4 = _sample_pcb_bg(im4, (367, 717, 387, 758))
    ImageDraw.Draw(im4).rectangle((365, 715, 390, 758), fill=bg4)
    _draw_callout(
        im4, (455, 922), (735, 860),
        ["Đèn đỏ Opto 817 ĐANG SÁNG", "Test Linked: xác nhận App ăn DI39", "Xong BẮT BUỘC GỠ JUMPER để tắt!"],
        accent=(220, 38, 38), font_size=32,
    )
    _draw_callout(
        im4, (415, 1295), (40, 1160),
        ["Nguồn DC 24V", "Nâu (+) · Đen (-)"], accent=(245, 158, 11), font_size=32,
    )
    _draw_callout(
        im4, (515, 1295), (735, 1265),
        ["Cọc RS-485 (4800 8N1)", "Vàng = A+ · Xanh = B- (ID 1·2·3)"], accent=(14, 165, 233), font_size=32,
    )
    _draw_callout(
        im4, (1690, 480), (1320, 1020),
        ["Đầu báo khói quang", "Dahua DHI-HY-C134 (24V DC)"], accent=(16, 185, 129), font_size=32,
    )
    im4.thumbnail((1600, 1200), Image.Resampling.LANCZOS)
    im4.save(HERE / "05_test_linked_va_bay_jumper_m3_vnmap.jpg", quality=88, optimize=True)

    # 06: Buồng quang chữ Y
    im5 = Image.open(SRC_IMG_DIR / "05-buong-quang-chu-y.jpg").convert("RGB")
    w5, h5 = im5.size
    _draw_callout(
        im5, (int(w5 * 0.51), int(h5 * 0.52)), (int(w5 * 0.06), int(h5 * 0.08)),
        ["Giao điểm buồng quang chữ Y", "Đặt hờ mẩu giấy trắng sạch, che tối 6–18s"],
        accent=(245, 158, 11), font_size=34,
    )
    im5.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
    im5.save(HERE / "06_buong_quang_chu_y_test_giay_trang.jpg", quality=88, optimize=True)

    # 07: Kết quả test giả lập khói (LED2 sáng đứng chốt latch + đèn 817 sáng)
    im6 = Image.open(SRC_IMG_DIR / "06-test-gia-lap-khoi-bao-chay.jpg").convert("RGB")
    # Upscale mildly for crisp captioning
    im6 = im6.resize((960, 1280), Image.Resampling.LANCZOS)
    _draw_callout(
        im6, (430, 338), (30, 80),
        ["M3 VNMap: Đèn đỏ 817 SÁNG", "App SecoHome nhảy BÁO KHÓI / CHÁY"],
        accent=(220, 38, 38), font_size=26,
    )
    _draw_callout(
        im6, (640, 935), (30, 1080),
        ["Đầu báo: LED2 sáng đứng (Latch)", "Cắt nguồn 24V ở 1L+ (5–10s) để Reset"],
        accent=(245, 158, 11), font_size=26,
    )
    im6.save(HERE / "07_ket_qua_test_bao_khoi_latch.jpg", quality=90, optimize=True)

    # 08: Mẫu tem QR 40x30mm chuẩn VNMap (dùng mã mẫu minh họa M3_122026_XXX, không lộ PIN thật!)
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
    # Upscale 3x crisp nearest-neighbor (960x720) and place on clean annotated studio card (1600x920)
    lbl_big = lbl.resize((960, 720), Image.Resampling.NEAREST)
    card = Image.new("RGB", (1600, 920), (241, 245, 249))
    cdraw = ImageDraw.Draw(card)
    # Header bar with VNMap logo
    cdraw.rectangle((0, 0, 1600, 106), fill=(15, 23, 42))
    logo_star = Image.open(VNMAP_STAR_LOGO).convert("RGBA")
    lh = 58
    lw = int(logo_star.width * lh / logo_star.height)
    logo_star_rs = logo_star.resize((lw, lh), Image.Resampling.LANCZOS)
    # White pill behind VNMAP logo for crisp contrast
    cdraw.rounded_rectangle((32, 20, 32 + lw + 28, 20 + lh + 12), radius=10, fill=(255, 255, 255))
    card.paste(logo_star_rs.convert("RGB"), (46, 26), logo_star_rs.split()[3])
    cdraw.text((32 + lw + 50, 26), "MẪU TEM XUẤT XƯỞNG 40×30mm — GATEWAY M3 VNMAP", font=_font(30, True), fill=(248, 250, 252))
    cdraw.text((32 + lw + 50, 66), "Quét mã QR bằng App SECOHOME để tự động tìm BLE, điền PIN 6 số và cài Wi-Fi tại công trình", font=_font(20, False), fill=(148, 163, 184))

    # Drop shadow + framed label on left
    lx, ly = 56, 150
    cdraw.rounded_rectangle((lx + 8, ly + 8, lx + 976, ly + 736), radius=16, fill=(203, 213, 225))
    cdraw.rounded_rectangle((lx - 8, ly - 8, lx + 968, ly + 728), radius=16, fill=(255, 255, 255), outline=(148, 163, 184), width=3)
    card.paste(lbl_big, (lx, ly))

    # Right side callouts explaining the 3 parts of the label
    _draw_callout(
        card, (lx + 548, ly + 215), (1080, 170),
        ["1. Mã thiết bị (Device ID)", "Dùng đối chiếu đúng trạm", "trên App SECOHOME"],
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
    card.save(HERE / "08_mau_tem_qr_ble_m3_vnmap.png", optimize=True)


def build_svg_diagrams() -> None:
    vnmap_b64 = _img_b64(VNMAP_STAR_LOGO, "image/png")

    # Diagram 00: Full Station Wiring & Architecture (M3 VNMap + 3 RS-485 Sensors + DI39 Smoke + SecoHome App)
    svg00 = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 720" width="1200" height="720" role="img" aria-labelledby="t00 d00" style="font-family:'DejaVu Sans',sans-serif;">
  <title id="t00">Sơ đồ Đấu nối Tổng thể Trạm Quan trắc Môi trường &amp; Báo cháy Gateway M3 VNMap</title>
  <desc id="d00">Sơ đồ đấu nguồn 24V DC, bus RS-485 4800 8N1 gồm 3 cảm biến Slave 1, 2, 3 và nhánh báo khói cách ly Opto PC817C vào DI39 trên Gateway M3 bản độ VNMap.</desc>
  <defs>
    <linearGradient id="bg00" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0b1324"/>
      <stop offset="100%" stop-color="#13223b"/>
    </linearGradient>
    <marker id="arr-cyan" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#38bdf8"/>
    </marker>
    <marker id="arr-amber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#f59e0b"/>
    </marker>
    <marker id="arr-emerald" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#10b981"/>
    </marker>
  </defs>

  <rect width="1200" height="720" rx="16" fill="url(#bg00)"/>
  <!-- Subtle grid -->
  <g stroke="#1e293b" stroke-width="1" opacity="0.45">
    <line x1="0" y1="120" x2="1200" y2="120"/><line x1="0" y1="240" x2="1200" y2="240"/>
    <line x1="0" y1="360" x2="1200" y2="360"/><line x1="0" y1="480" x2="1200" y2="480"/>
    <line x1="0" y1="600" x2="1200" y2="600"/>
  </g>

  <!-- Header bar with VNMap official logo -->
  <rect x="24" y="20" width="1152" height="74" rx="12" fill="#0f172a" stroke="#1e3a5f" stroke-width="1.5"/>
  <rect x="40" y="31" width="214" height="52" rx="8" fill="#ffffff"/>
  <image href="{vnmap_b64}" x="50" y="36" width="194" height="42" preserveAspectRatio="xMidYMid meet"/>
  <text x="274" y="51" font-size="18" font-weight="bold" fill="#f8fafc">SƠ ĐỒ ĐẤU NỐI TỔNG THỂ TRẠM GATEWAY M3 — DỰ ÁN VNMAP</text>
  <text x="274" y="75" font-size="12.5" fill="#94a3b8">Nguồn chung 24V DC · Bus RS-485 (4800 8N1 · ID 1, 2, 3) · Báo khói cách ly Opto PC817C → DI39 · App SECOHOME (11 thẻ)</text>

  <!-- LEFT COLUMN: 24V Power Supply -->
  <rect x="28" y="116" width="210" height="142" rx="12" fill="#2a1215" stroke="#ef4444" stroke-width="2"/>
  <text x="133" y="142" text-anchor="middle" font-size="13.5" font-weight="bold" fill="#fca5a5">NGUỒN TỔNG 24V DC</text>
  <text x="133" y="160" text-anchor="middle" font-size="11" fill="#fecaca">Ổn áp DIN-Rail ≥ 2A (16–28V)</text>
  <line x1="44" y1="172" x2="222" y2="172" stroke="#7f1d1d" stroke-width="1"/>
  <circle cx="222" cy="196" r="5" fill="#ef4444"/>
  <text x="208" y="200" text-anchor="end" font-size="12" font-weight="bold" fill="#f87171">+24V DC (Đỏ / Nâu)</text>
  <circle cx="222" cy="224" r="5" fill="#94a3b8"/>
  <text x="208" y="228" text-anchor="end" font-size="12" font-weight="bold" fill="#cbd5e1">0V / GND (Đen)</text>
  <text x="133" y="248" text-anchor="middle" font-size="10" fill="#fca5a5">Cấp chung M3 + Khói + 3 CB RS-485</text>

  <!-- LEFT BOTTOM: Smoke Detector DHI-HY-C134 -->
  <rect x="28" y="294" width="256" height="236" rx="12" fill="#172554" stroke="#38bdf8" stroke-width="2"/>
  <rect x="44" y="308" width="114" height="22" rx="11" fill="#dc2626"/>
  <text x="101" y="323" text-anchor="middle" font-size="10.2" font-weight="bold" fill="#ffffff">SLAVE ẢO #200</text>
  <text x="156" y="352" text-anchor="middle" font-size="13.5" font-weight="bold" fill="#e0f2fe">Đầu báo khói quang</text>
  <text x="156" y="370" text-anchor="middle" font-size="11.2" font-weight="bold" fill="#38bdf8">Dahua DHI-HY-C134 (Đế DHI-TCDZ)</text>
  <line x1="44" y1="384" x2="268" y2="384" stroke="#1e40af" stroke-width="1"/>
  <text x="44" y="406" font-size="10.8" font-weight="bold" fill="#fca5a5">• 1L+ (Đỏ): +24V DC vào</text>
  <text x="44" y="426" font-size="10.8" font-weight="bold" fill="#cbd5e1">• 2L- (Đen): 0V / GND vào</text>
  <text x="44" y="452" font-size="10.8" font-weight="bold" fill="#fdba74">• Chân 3 (Cam): +24V đi ra →</text>
  <text x="44" y="476" font-size="10.8" font-weight="bold" fill="#86efac">• Chân 4 (Xanh lá): NPN kéo GND →</text>
  <rect x="40" y="492" width="232" height="28" rx="6" fill="#1e293b" stroke="#f59e0b" stroke-width="1"/>
  <text x="156" y="510" text-anchor="middle" font-size="10" font-weight="bold" fill="#fde68a">Chốt tự giữ (Latch): Cắt 1L+ 5–10s reset</text>

  <!-- CENTER: GATEWAY M3 VNMAP (BẢN ĐỘ) -->
  <rect x="326" y="116" width="388" height="456" rx="14" fill="#0f172a" stroke="#10b981" stroke-width="2.5"/>
  <rect x="344" y="130" width="136" height="34" rx="6" fill="#ffffff"/>
  <image href="{vnmap_b64}" x="350" y="133" width="124" height="28" preserveAspectRatio="xMidYMid meet"/>
  <text x="494" y="145" font-size="14" font-weight="bold" fill="#34d399">GATEWAY M3 VNMAP</text>
  <text x="494" y="162" font-size="10.5" fill="#94a3b8">Bản độ RS-485 Wi-Fi · tích hợp Opto 817</text>

  <!-- M3 Power block -->
  <rect x="344" y="178" width="352" height="62" rx="8" fill="#1e293b" stroke="#475569" stroke-width="1.2"/>
  <text x="358" y="198" font-size="11.2" font-weight="bold" fill="#f8fafc">Cọc Nguồn DC (Khối xanh 2 chân — bên trái)</text>
  <text x="358" y="218" font-size="10.5" fill="#fca5a5">• (+) Nâu/Đỏ: +24V DC (10–30V)</text>
  <text x="562" y="218" font-size="10.5" fill="#cbd5e1">• (-) Đen: 0V / GND</text>

  <!-- M3 Opto 817 Mod block -->
  <rect x="344" y="254" width="352" height="176" rx="10" fill="#064e3b" fill-opacity="0.45" stroke="#10b981" stroke-width="1.8"/>
  <text x="520" y="276" text-anchor="middle" font-size="11.2" font-weight="bold" fill="#6ee7b7">MODULE OPTO CÁCH LY PC817C (BẢN ĐỘ TRÊN M3)</text>
  <text x="520" y="294" text-anchor="middle" font-size="10.2" fill="#a7f3d0">Trở hạn dòng 302 = 3 kΩ (~6.9 mA @ 24V) · Nối sẵn vào DI39</text>
  <rect x="358" y="306" width="150" height="58" rx="6" fill="#0f172a" stroke="#34d399" stroke-width="1"/>
  <text x="433" y="324" text-anchor="middle" font-size="10.2" font-weight="bold" fill="#fdba74">IN1 (+) ← Chân 3 (Cam)</text>
  <text x="433" y="346" text-anchor="middle" font-size="10.2" font-weight="bold" fill="#86efac">G (IN1-) ← Chân 4 (Xanh)</text>
  <line x1="516" y1="335" x2="546" y2="335" stroke="#34d399" stroke-width="2" marker-end="url(#arr-emerald)"/>
  <rect x="554" y="306" width="128" height="58" rx="6" fill="#0f172a" stroke="#38bdf8" stroke-width="1"/>
  <text x="618" y="326" text-anchor="middle" font-size="10.8" font-weight="bold" fill="#38bdf8">Chân DI39 (I39)</text>
  <text x="618" y="346" text-anchor="middle" font-size="9.8" fill="#cbd5e1">Slave #200 · Reg 1</text>

  <!-- Critical Red Banner inside M3 -->
  <rect x="358" y="376" width="324" height="44" rx="6" fill="#7f1d1d" stroke="#ef4444" stroke-width="1.6"/>
  <text x="520" y="394" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#ffffff">QUY TẮC BẮT BUỘC TRÊN M3 BẢN ĐỘ VNMAP:</text>
  <text x="520" y="411" text-anchor="middle" font-size="9.6" font-weight="bold" fill="#fde68a">1) Test Linked (cắm jumper) → 2) GỠ HỞ JUMPER ĐEN ra!</text>

  <!-- M3 RS485 block -->
  <rect x="344" y="444" width="352" height="112" rx="10" fill="#1e293b" stroke="#38bdf8" stroke-width="1.8"/>
  <text x="520" y="465" text-anchor="middle" font-size="10.8" font-weight="bold" fill="#38bdf8">CỔNG RS-485 MODBUS RTU (Khối xanh 3 chân — bên phải)</text>
  <text x="520" y="484" text-anchor="middle" font-size="10.2" font-weight="bold" fill="#fde68a">Thông số chuẩn: 4800 bps · 8N1 · Timeout 2000 ms · Quét 3s</text>
  <rect x="362" y="498" width="98" height="42" rx="6" fill="#0f172a" stroke="#eab308" stroke-width="1.4"/>
  <text x="411" y="516" text-anchor="middle" font-size="11" font-weight="bold" fill="#fde047">A+ (Giữa)</text>
  <text x="411" y="532" text-anchor="middle" font-size="9.6" fill="#fef08a">Dây Vàng</text>
  <rect x="470" y="498" width="104" height="42" rx="6" fill="#0f172a" stroke="#3b82f6" stroke-width="1.4"/>
  <text x="522" y="516" text-anchor="middle" font-size="11" font-weight="bold" fill="#93c5fd">B- (Phải)</text>
  <text x="522" y="532" text-anchor="middle" font-size="9.6" fill="#bfdbfe">Xanh dương/lá</text>
  <rect x="584" y="498" width="94" height="42" rx="6" fill="#0f172a" stroke="#64748b" stroke-width="1.2"/>
  <text x="631" y="516" text-anchor="middle" font-size="11" font-weight="bold" fill="#cbd5e1">GND (Trái)</text>
  <text x="631" y="532" text-anchor="middle" font-size="9.6" fill="#94a3b8">Chống nhiễu</text>

  <!-- RIGHT COLUMN: 3 RS-485 SENSORS -->
  <!-- Sensor 1: TT-PM/PMWS-N01 -->
  <rect x="780" y="116" width="394" height="134" rx="12" fill="#0f2942" stroke="#38bdf8" stroke-width="2"/>
  <rect x="794" y="128" width="84" height="22" rx="11" fill="#0284c7"/>
  <text x="836" y="143" text-anchor="middle" font-size="10.2" font-weight="bold" fill="#ffffff">SLAVE ID 1</text>
  <text x="888" y="143" font-size="11.6" font-weight="bold" fill="#e0f2fe">Bụi · Nhiệt · Ẩm (TT-PM/PMWS-N01)</text>
  <text x="794" y="168" font-size="10.4" fill="#bae6fd">• Reg 0: Độ ẩm %RH (UINT16 ÷10) · Reg 1: Nhiệt °C (INT16 ÷10)</text>
  <text x="794" y="187" font-size="10.4" fill="#bae6fd">• Reg 2..4: PM2.5, PM10, PM1.0 (µg/m³ · UINT16 ÷1)</text>
  <text x="794" y="208" font-size="10.4" fill="#fde68a">Dây: Đỏ/Nâu(+24V) · Đen(0V) · Vàng(A+) · Trắng/Xanh(B-)</text>
  <text x="794" y="232" font-size="10" fill="#94a3b8">5 thẻ trên App SECOHOME (Widget ID 1 → 5) · 4800 8N1</text>

  <!-- Sensor 2: EPCB ES-RAINF-01 -->
  <rect x="780" y="270" width="394" height="148" rx="12" fill="#0f2942" stroke="#2563eb" stroke-width="2"/>
  <rect x="794" y="282" width="84" height="22" rx="11" fill="#2563eb"/>
  <text x="836" y="297" text-anchor="middle" font-size="10.2" font-weight="bold" fill="#ffffff">SLAVE ID 2</text>
  <text x="888" y="297" font-size="11.6" font-weight="bold" fill="#dbeafe">Lượng mưa gáo lật (EPCB ES-RAINF-01)</text>
  <text x="794" y="322" font-size="10.4" fill="#bfdbfe">• Reg 0: Lượng mưa tích lũy mm (UINT16 ÷10)</text>
  <text x="794" y="341" font-size="10.4" fill="#bfdbfe">• Reg 1: Số lần lật gáo (UINT16 ÷1)</text>
  <text x="794" y="362" font-size="10.4" fill="#fde68a">Dây chuẩn: Nâu(+24V) · Đen(0V) · Vàng(A+) · Xanh dương(B-)</text>
  <rect x="794" y="376" width="366" height="28" rx="6" fill="#172554" stroke="#60a5fa" stroke-width="1"/>
  <text x="977" y="394" text-anchor="middle" font-size="10.2" font-weight="bold" fill="#93c5fd">Nút App "Reset bộ đếm mưa": FC06 · ID 2 · Reg 0 · 0x5A (90)</text>

  <!-- Sensor 3: EPCB ES-WS-02 -->
  <rect x="780" y="438" width="394" height="134" rx="12" fill="#0f2942" stroke="#0d9488" stroke-width="2"/>
  <rect x="794" y="450" width="84" height="22" rx="11" fill="#0d9488"/>
  <text x="836" y="465" text-anchor="middle" font-size="10.2" font-weight="bold" fill="#ffffff">SLAVE ID 3</text>
  <text x="888" y="465" font-size="11.6" font-weight="bold" fill="#ccfbf1">Tốc độ gió 3 cốc (EPCB ES-WS-02)</text>
  <text x="794" y="490" font-size="10.4" fill="#99f6e4">• Reg 0: Tốc độ gió m/s (UINT16 ÷10)</text>
  <text x="794" y="509" font-size="10.4" fill="#99f6e4">• Reg 1: Cấp gió Beaufort (UINT16 ÷1)</text>
  <text x="794" y="530" font-size="10.4" fill="#fde68a">Dây chuẩn: Đỏ(+24V) · Đen(0V) · Vàng(A+) · Xanh lá(B-)</text>
  <text x="794" y="554" font-size="10" fill="#94a3b8">2 thẻ trên App SECOHOME (Widget ID 8 → 9) · 4800 8N1</text>

  <!-- BOTTOM BAR: Wi-Fi / BLE -> SecoHome Cloud -->
  <rect x="28" y="600" width="1144" height="96" rx="12" fill="#0f172a" stroke="#10b981" stroke-width="1.6"/>
  <text x="52" y="628" font-size="13.5" font-weight="bold" fill="#34d399">KẾT NỐI CLOUD &amp; CÀI WI-FI HIỆN TRƯỜNG (APP SECOHOME — app.secohome.vn)</text>
  <text x="52" y="652" font-size="11.5" fill="#e2e8f0">1. Quét mã QR trên tem 40×30mm (secohome://ble-wifi) hoặc nhấn chép nhanh PIN BLE 6 số trên App (kể cả lúc thiết bị đang offline).</text>
  <text x="52" y="674" font-size="11.5" fill="#e2e8f0">2. Sau khi kết nối Wi-Fi, kiểm tra đủ 11 thẻ dashboard: 1 thẻ Báo khói DI39 + 5 thẻ Bụi/Nhiệt/Ẩm + 2 thẻ Mưa + 1 nút Reset mưa + 2 thẻ Gió.</text>

  <!-- WIRES -->
  <!-- 24V Power -> M3 -->
  <path d="M 238 196 L 330 196" fill="none" stroke="#ef4444" stroke-width="3"/>
  <path d="M 238 224 L 330 224" fill="none" stroke="#94a3b8" stroke-width="2.5"/>
  <!-- 24V Power -> Smoke -->
  <path d="M 262 196 L 262 276 L 140 276 L 140 294" fill="none" stroke="#ef4444" stroke-width="2.2" stroke-dasharray="5 3"/>
  <path d="M 278 224 L 278 282 L 168 282 L 168 294" fill="none" stroke="#94a3b8" stroke-width="2" stroke-dasharray="5 3"/>
  <!-- Smoke pin 3 & 4 -> M3 Opto IN1/G -->
  <path d="M 280 448 L 304 448 L 304 322 L 348 322" fill="none" stroke="#fb923c" stroke-width="3"/>
  <path d="M 280 472 L 316 472 L 316 346 L 348 346" fill="none" stroke="#22c55e" stroke-width="3"/>
  <!-- M3 RS485 bus trunk -> 3 sensors (A+ Yellow, B- Blue) -->
  <path d="M 692 508 L 742 508 L 742 178 L 780 178" fill="none" stroke="#eab308" stroke-width="3"/>
  <path d="M 742 336 L 780 336" fill="none" stroke="#eab308" stroke-width="3"/>
  <path d="M 742 496 L 780 496" fill="none" stroke="#eab308" stroke-width="3"/>
  <path d="M 692 526 L 758 526 L 758 194 L 780 194" fill="none" stroke="#3b82f6" stroke-width="3"/>
  <path d="M 758 352 L 780 352" fill="none" stroke="#3b82f6" stroke-width="3"/>
  <path d="M 758 512 L 780 512" fill="none" stroke="#3b82f6" stroke-width="3"/>
  <!-- Bus label -->
  <rect x="708" y="384" width="64" height="44" rx="6" fill="#0f172a" stroke="#eab308" stroke-width="1.2"/>
  <text x="740" y="403" text-anchor="middle" font-size="10" font-weight="bold" fill="#fde047">RS-485</text>
  <text x="740" y="418" text-anchor="middle" font-size="9.5" fill="#93c5fd">A+ / B-</text>
  <!-- M3 -> Bottom cloud bar -->
  <line x1="520" y1="572" x2="520" y2="598" stroke="#10b981" stroke-width="2.6" marker-end="url(#arr-emerald)"/>
</svg>
"""

    # Diagram 01: 3-Step Smoke Circuit SOP (Test Linked -> Remove Jumper on M3 -> Smoke Test & Latch Reset)
    svg01 = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 540" width="1200" height="540" role="img" aria-labelledby="t01 d01" style="font-family:'DejaVu Sans',sans-serif;">
  <title id="t01">Quy tắc 3 Bước Lắp &amp; Kiểm định Mạch Báo khói trên Gateway M3 Bản độ VNMap</title>
  <desc id="d01">Sơ đồ chi tiết quy tắc bắt buộc: Bước 1 Test Linked cắm jumper kiểm tra ăn link App SecoHome, Bước 2 Gỡ hở jumper đen trên M3 bản độ để cách ly mass, Bước 3 Test báo khói và cắt nguồn 1L+ 5 đến 10 giây để reset latch.</desc>
  <defs>
    <linearGradient id="bg01" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0b1324"/>
      <stop offset="100%" stop-color="#172038"/>
    </linearGradient>
    <marker id="arr-w" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#f59e0b"/>
    </marker>
  </defs>

  <rect width="1200" height="540" rx="16" fill="url(#bg01)"/>

  <!-- Header -->
  <rect x="24" y="20" width="1152" height="66" rx="12" fill="#0f172a" stroke="#ef4444" stroke-width="1.6"/>
  <rect x="38" y="30" width="186" height="46" rx="8" fill="#ffffff"/>
  <image href="{vnmap_b64}" x="46" y="34" width="170" height="38" preserveAspectRatio="xMidYMid meet"/>
  <text x="244" y="49" font-size="17" font-weight="bold" fill="#fef2f2">QUY TẮC 3 BƯỚC BẮT BUỘC — MẠCH BÁO KHÓI TRÊN M3 BẢN ĐỘ VNMAP</text>
  <text x="244" y="71" font-size="12" fill="#fca5a5">Dahua DHI-HY-C134 (24V DC) → Opto PC817C (trở 302 = 3 kΩ) → DI39 · PHẢI TEST LINKED TRƯỚC RỒI GỠ JUMPER RA!</text>

  <!-- STEP 1 -->
  <rect x="28" y="110" width="356" height="330" rx="14" fill="#1e293b" stroke="#f59e0b" stroke-width="2.2"/>
  <rect x="46" y="126" width="132" height="28" rx="14" fill="#f59e0b"/>
  <text x="112" y="145" text-anchor="middle" font-size="12.5" font-weight="bold" fill="#0f172a">BƯỚC 1 · LINKED</text>
  <text x="46" y="180" font-size="15.5" font-weight="bold" fill="#fef3c7">Test Linked trước (Cắm Jumper)</text>
  <text x="46" y="202" font-size="11.5" fill="#cbd5e1">Đấu xong 1L+(+24V), 2L-(0V), chân 3→IN1(+),</text>
  <text x="46" y="220" font-size="11.5" fill="#cbd5e1">chân 4→G(IN1-). Để nắp jumper đen CẮM trên</text>
  <text x="46" y="238" font-size="11.5" fill="#cbd5e1">kênh 1 module 817 (gắn sẵn trên M3 bản độ).</text>

  <rect x="46" y="256" width="320" height="84" rx="8" fill="#0f172a" stroke="#f59e0b" stroke-width="1.2"/>
  <circle cx="68" cy="284" r="9" fill="#ef4444"/>
  <circle cx="68" cy="284" r="14" fill="none" stroke="#ef4444" stroke-width="2" opacity="0.5"/>
  <text x="90" y="280" font-size="11.4" font-weight="bold" fill="#fca5a5">Đèn đỏ 817 SÁNG NGAY LẬP TỨC</text>
  <text x="90" y="298" font-size="10.4" fill="#e2e8f0">Do jumper nối mass G chung với nguồn 24V.</text>
  <text x="58" y="325" font-size="10.6" font-weight="bold" fill="#fde68a">✔ Mở App SECOHOME: thẻ DI39 nhảy trạng thái!</text>

  <text x="46" y="366" font-size="11.5" font-weight="bold" fill="#38bdf8">Mục đích kiểm chứng:</text>
  <text x="46" y="386" font-size="11.2" fill="#e2e8f0">Xác nhận 100% tuyến Opto 817 → DI39 → M3</text>
  <text x="46" y="404" font-size="11.2" fill="#e2e8f0">→ Cloud/App đã ăn link (linked) trước khi</text>
  <text x="46" y="422" font-size="11.2" fill="#e2e8f0">kiểm tra đầu báo khói.</text>

  <!-- Arrow 1 -> 2 -->
  <line x1="386" y1="275" x2="418" y2="275" stroke="#f59e0b" stroke-width="3.5" marker-end="url(#arr-w)"/>

  <!-- STEP 2 (CRITICAL) -->
  <rect x="422" y="110" width="356" height="330" rx="14" fill="#2b1215" stroke="#ef4444" stroke-width="2.6"/>
  <rect x="440" y="126" width="166" height="28" rx="14" fill="#dc2626"/>
  <text x="523" y="145" text-anchor="middle" font-size="12.5" font-weight="bold" fill="#ffffff">BƯỚC 2 · BẮT BUỘC!</text>
  <text x="440" y="180" font-size="15.5" font-weight="bold" fill="#fecaca">Rút bỏ Jumper đen trên M3 ra</text>
  <text x="440" y="202" font-size="11.5" fill="#fee2e2">Rút hẳn nắp nhựa jumper đen trên module</text>
  <text x="440" y="220" font-size="11.5" fill="#fee2e2">opto 817 của bo M3 VNMap để cách ly hoàn</text>
  <text x="440" y="238" font-size="11.5" fill="#fee2e2">toàn mass G (24V) với mass G (ESP32).</text>

  <rect x="440" y="256" width="320" height="84" rx="8" fill="#0f172a" stroke="#10b981" stroke-width="1.4"/>
  <circle cx="466" cy="284" r="10" fill="#334155" stroke="#64748b" stroke-width="2"/>
  <text x="490" y="280" font-size="12" font-weight="bold" fill="#6ee7b7">Đèn đỏ 817 TẮT HẲN lúc chờ</text>
  <text x="490" y="298" font-size="11" fill="#cbd5e1">Đầu báo DHI-HY-C134 chớp LED2 mỗi 6 giây.</text>
  <text x="490" y="324" font-size="11.5" font-weight="bold" fill="#34d399">✔ App SECOHOME: DI39 về "Bình thường"</text>

  <rect x="440" y="354" width="320" height="72" rx="8" fill="#7f1d1d" stroke="#f87171" stroke-width="1.2"/>
  <text x="600" y="375" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#ffffff">⚠ CẢNH BÁO QUÊN GỠ JUMPER:</text>
  <text x="600" y="395" text-anchor="middle" font-size="11" fill="#fef08a">Nếu để quên jumper trên M3 bản độ VNMap,</text>
  <text x="600" y="413" text-anchor="middle" font-size="11" fill="#fef08a">đèn 817 sẽ sáng giả → BÁO CHÁY GIẢ 24/7!</text>

  <!-- Arrow 2 -> 3 -->
  <line x1="780" y1="275" x2="812" y2="275" stroke="#f59e0b" stroke-width="3.5" marker-end="url(#arr-w)"/>

  <!-- STEP 3 -->
  <rect x="816" y="110" width="356" height="330" rx="14" fill="#0f2942" stroke="#10b981" stroke-width="2.2"/>
  <rect x="834" y="126" width="182" height="28" rx="14" fill="#10b981"/>
  <text x="925" y="145" text-anchor="middle" font-size="12" font-weight="bold" fill="#0f172a">BƯỚC 3 · NGHIỆM THU</text>
  <text x="834" y="180" font-size="15.5" font-weight="bold" fill="#d1fae5">Test Khói thật &amp; Reset Latch</text>
  <text x="834" y="202" font-size="11.5" fill="#bae6fd">Xịt bình test khói chuyên dụng (hoặc đặt hờ</text>
  <text x="834" y="220" font-size="11.5" fill="#bae6fd">mẩu giấy trắng sạch tại buồng quang chữ Y,</text>
  <text x="834" y="238" font-size="11.5" fill="#bae6fd">che nhẹ ánh sáng phòng, đợi 6–18 giây).</text>

  <rect x="834" y="256" width="320" height="84" rx="8" fill="#0f172a" stroke="#ef4444" stroke-width="1.2"/>
  <circle cx="856" cy="284" r="9" fill="#ef4444"/>
  <text x="876" y="280" font-size="11.4" font-weight="bold" fill="#fca5a5">LED2 sáng đứng + Đèn 817 SÁNG</text>
  <text x="876" y="298" font-size="10.4" fill="#e2e8f0">Chân 4 kéo GND → Opto dẫn → DI39 kích.</text>
  <text x="846" y="325" font-size="10.6" font-weight="bold" fill="#f87171">✔ App SECOHOME nhảy "BÁO KHÓI / CHÁY"</text>

  <rect x="834" y="354" width="320" height="72" rx="8" fill="#1e293b" stroke="#38bdf8" stroke-width="1.2"/>
  <text x="994" y="375" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#38bdf8">RESET CHỐT TỰ GIỮ (LATCH — EN 54-7):</text>
  <text x="994" y="395" text-anchor="middle" font-size="11" fill="#e2e8f0">Rút giấy/hết khói KHÔNG tự tắt! Cắt nguồn</text>
  <text x="994" y="413" text-anchor="middle" font-size="11" fill="#fde68a">+24V ở 1L+ khoảng 5–10 giây rồi cấp lại.</text>

  <!-- Footer bar -->
  <rect x="28" y="460" width="1144" height="58" rx="10" fill="#0f172a" stroke="#334155" stroke-width="1.2"/>
  <text x="48" y="485" font-size="11.5" font-weight="bold" fill="#fde68a">LƯU Ý AN TOÀN:</text>
  <text x="160" y="485" font-size="10.5" fill="#e2e8f0">CẤM dùng bật lửa / xì khí gas để test (nguy cơ cháy nổ + không tán xạ ánh sáng). Kiểm tra đã rút giấy trắng và đóng nắp mê cung đen + vỏ trắng trước bàn giao.</text>
  <text x="48" y="506" font-size="10.5" fill="#94a3b8">Dòng kích Opto PC817C (trở 302 = 3 kΩ): I ≈ 6.9 mA @ 24V DC (an toàn &lt; 50% ngưỡng 15 mA của ngõ đèn phụ Dahua DHI-HY-RI151).</text>
</svg>
"""

    for stem, content in [
        ("00_so_do_tong_the_tram_m3_vnmap", svg00),
        ("01_quy_tac_3_buoc_test_linked_go_jumper_m3", svg01),
    ]:
        png_path = HERE / f"{stem}.png"
        cairosvg.svg2png(bytestring=content.encode("utf-8"), write_to=str(png_path), scale=1.5)
        print(f"Rendered {png_path.name} ({png_path.stat().st_size} bytes)")


def main() -> None:
    HERE.mkdir(parents=True, exist_ok=True)
    prepare_photos()
    build_svg_diagrams()
    # Copy Dahua official PDFs with ref_ prefix so main guide PDF sorts first and gets pinned on KSP Drive
    for src_name, dst_name in (
        ("DHI-HY-C134-Datasheet-Rev001.001.pdf", "ref_01_DHI-HY-C134-Datasheet-Rev001.001.pdf"),
        ("DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf", "ref_02_DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf"),
    ):
        src = SRC_SMOKE_DIR / "refs" / src_name
        dst = HERE / dst_name
        if src.is_file() and not dst.exists():
            shutil.copy2(src, dst)
    print("ALL ASSETS PREPARED SUCCESSFULLY")


if __name__ == "__main__":
    main()
