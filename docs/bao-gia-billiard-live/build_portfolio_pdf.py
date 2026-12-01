#!/usr/bin/env python3
"""Dựng Portfolio & Bảng giá lẻ Billiard Live (2 trang A4) bằng WeasyPrint + Pillow + qrcode."""
from __future__ import annotations

import base64
import html
import io
import re
from pathlib import Path

from PIL import Image, ImageOps
import qrcode
from weasyprint import HTML

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent

MD_PATH = HERE / "PORTFOLIO_BAO_GIA_LE_BILLIARD_LIVE.md"
PDF_PATH = HERE / "PORTFOLIO_BAO_GIA_LE_BILLIARD_LIVE.pdf"

LOGO_PATH = REPO_ROOT / "backend" / "app" / "assets" / "logo.png"
ASSET_VAR_PATH = REPO_ROOT / "backend" / "data" / "drive" / "c4b14d3606a44eb29be3c56f75112da9.jpg"
ASSET_CAROM_PATH = REPO_ROOT / "backend" / "data" / "drive_thumbs" / "438ed2987427478e97cfbd709534153b.webp"
ASSET_POOL_PATH = REPO_ROOT / "backend" / "data" / "drive_thumbs" / "13e6bf38bf664b8197e69d4591b5c518.webp"

FALLBACK_PORTFOLIO_URL = "https://ksp-pdf-signer.p2p.inut.io.vn/d/lrh7yvXzGDXMRlrTxx7Pl2U1pEc78H2g"


def extract_portfolio_url(md_text: str) -> str:
    """Đọc URL Kho KSP Drive Portfolio từ tài liệu Markdown nguồn."""
    match = re.search(
        r"https://ksp-pdf-signer\.p2p\.inut\.io\.vn/d/[A-Za-z0-9_-]+",
        md_text,
    )
    return match.group(0) if match else FALLBACK_PORTFOLIO_URL


def encode_png_data_uri(path: Path) -> str:
    """Mã hóa tệp PNG thành data URI."""
    raw = path.read_bytes()
    return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")


def render_card_jpeg_data_uri(
    path: Path,
    *,
    width: int = 600,
    height: int = 338,
    mode: str = "contain",
    bg_color: tuple[int, int, int] = (8, 17, 31),
) -> str:
    """Chuẩn hóa ảnh (.jpg/.webp/.png) qua Pillow thành JPEG 600x338 để WeasyPrint nhúng an toàn."""
    with Image.open(path) as img:
        rgb = img.convert("RGB")
        if mode == "contain":
            fitted = ImageOps.contain(rgb, (width, height), method=Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", (width, height), bg_color)
            offset = ((width - fitted.width) // 2, (height - fitted.height) // 2)
            canvas.paste(fitted, offset)
            out_img = canvas
        else:
            out_img = ImageOps.fit(rgb, (width, height), method=Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        out_img.save(buf, format="JPEG", quality=85, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def make_qr_data_uri(url: str) -> str:
    """Sinh mã QR sắc nét dưới dạng PNG data URI trỏ tới Kho Video Demo."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#071426", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def build_portfolio_html(portfolio_url: str) -> str:
    """Tạo tài liệu HTML/CSS chuẩn Portfolio 2 trang A4."""
    logo_uri = encode_png_data_uri(LOGO_PATH)
    img_var_uri = render_card_jpeg_data_uri(ASSET_VAR_PATH, mode="contain", bg_color=(8, 17, 31))
    img_carom_uri = render_card_jpeg_data_uri(ASSET_CAROM_PATH, mode="contain", bg_color=(8, 17, 31))
    img_pool_uri = render_card_jpeg_data_uri(ASSET_POOL_PATH, mode="contain", bg_color=(8, 17, 31))
    qr_uri = make_qr_data_uri(portfolio_url)

    esc_url = html.escape(portfolio_url)
    zip_url = esc_url.replace("/d/", "/api/public/drive/") + "/download.zip"
    report_url = esc_url + "/report"

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8" />
<title>Portfolio &amp; Bảng Giá Lẻ — Giải Pháp Billiard Live (iNut JSC)</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 9mm 10mm 12.5mm 10mm;
    @bottom-left {{
      content: "INUT JSC · Billiard Live Portfolio & Bảng Giá Lẻ · Hotline/Zalo: 0972 768 491";
      font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
      font-size: 7.4pt;
      color: #64748b;
      border-top: 0.6pt solid #cbd5e1;
      padding-top: 3pt;
    }}
    @bottom-right {{
      content: "Trang " counter(page) " / " counter(pages);
      font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
      font-size: 7.4pt;
      font-weight: 700;
      color: #0369a1;
      border-top: 0.6pt solid #cbd5e1;
      padding-top: 3pt;
    }}
  }}

  * {{
    box-sizing: border-box;
  }}

  body {{
    font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
    font-size: 8.3pt;
    line-height: 1.38;
    color: #0f172a;
    margin: 0;
    padding: 0;
  }}

  a {{
    color: #0369a1;
    text-decoration: none;
    font-weight: 600;
  }}

  .page-break {{
    page-break-before: always;
    break-before: page;
  }}

  /* Hero Header */
  .hero {{
    background: linear-gradient(135deg, #071426 0%, #0b2545 55%, #0c3559 100%);
    color: #ffffff;
    border-radius: 7pt;
    padding: 12pt 14pt;
    margin-bottom: 10pt;
  }}
  .hero-table {{
    width: 100%;
    border-collapse: collapse;
  }}
  .hero-table td {{
    border: none;
    padding: 0;
    vertical-align: middle;
  }}
  .logo-box {{
    width: 44pt;
    padding-right: 10pt !important;
  }}
  .logo-wrap {{
    width: 40pt;
    height: 40pt;
    background: #ffffff;
    border-radius: 7pt;
    padding: 3.5pt;
    text-align: center;
  }}
  .logo-wrap img {{
    width: 33pt;
    height: 33pt;
    object-fit: contain;
    display: block;
  }}
  .hero-eyebrow {{
    font-size: 7.1pt;
    letter-spacing: 0.6pt;
    text-transform: uppercase;
    color: #7dd3fc;
    font-weight: 700;
    margin-bottom: 2pt;
  }}
  .hero-title {{
    font-size: 14.5pt;
    font-weight: 700;
    line-height: 1.18;
    color: #ffffff;
    margin: 0 0 4pt 0;
  }}
  .hero-sub {{
    font-size: 8.1pt;
    color: #cbd5e1;
    margin: 0 0 7pt 0;
  }}
  .badge-row {{
    margin-top: 2pt;
  }}
  .badge {{
    display: inline-block;
    font-size: 6.9pt;
    font-weight: 700;
    padding: 2.2pt 6pt;
    border-radius: 99pt;
    margin: 0 3.5pt 3pt 0;
  }}
  .badge-sky {{
    background: #0284c7;
    color: #ffffff;
  }}
  .badge-emerald {{
    background: #059669;
    color: #ffffff;
  }}
  .badge-amber {{
    background: #d97706;
    color: #ffffff;
  }}
  .hero-contact {{
    width: 148pt;
    text-align: right;
    background: rgba(255, 255, 255, 0.08);
    border: 0.7pt solid rgba(125, 211, 252, 0.32);
    border-radius: 6pt;
    padding: 7pt 9pt !important;
    font-size: 7.4pt;
    line-height: 1.42;
    color: #e2e8f0;
  }}
  .hero-contact strong {{
    color: #38bdf8;
    font-size: 8.6pt;
  }}

  /* Section title */
  .sec-head {{
    font-size: 10.4pt;
    font-weight: 700;
    color: #071426;
    border-left: 3.5pt solid #0284c7;
    padding-left: 7pt;
    margin: 8pt 0 6pt 0;
    line-height: 1.25;
  }}
  .sec-head span {{
    font-weight: 400;
    font-size: 8pt;
    color: #475569;
    margin-left: 4pt;
  }}

  /* Gallery 3 columns */
  .gallery-table {{
    width: 100%;
    border-collapse: separate;
    border-spacing: 6pt 0;
    margin: 0 -6pt 8pt -6pt;
  }}
  .gallery-card {{
    width: 33.33%;
    background: #08111f;
    border: 0.8pt solid #1e293b;
    border-radius: 6pt;
    padding: 0;
    overflow: hidden;
    vertical-align: top;
  }}
  .gallery-card img {{
    width: 100%;
    height: auto;
    display: block;
    border-bottom: 0.8pt solid #1e293b;
  }}
  .gallery-cap {{
    padding: 5.5pt 7pt;
    color: #f8fafc;
    font-size: 7.5pt;
    line-height: 1.32;
  }}
  .gallery-cap strong {{
    display: block;
    color: #38bdf8;
    font-size: 7.9pt;
    margin-bottom: 1.5pt;
  }}

  /* 2-col features */
  .feat-grid {{
    width: 100%;
    border-collapse: separate;
    border-spacing: 8pt 0;
    margin: 0 -8pt 8pt -8pt;
  }}
  .feat-col {{
    width: 50%;
    vertical-align: top;
    border-radius: 6pt;
    padding: 9pt 10pt;
  }}
  .feat-default {{
    background: #f8fafc;
    border: 0.8pt solid #cbd5e1;
  }}
  .feat-ai {{
    background: #f0f9ff;
    border: 0.9pt solid #0284c7;
  }}
  .feat-title {{
    font-size: 9.4pt;
    font-weight: 700;
    margin: 0 0 3pt 0;
    padding-bottom: 4pt;
    border-bottom: 1pt solid #cbd5e1;
  }}
  .feat-default .feat-title {{
    color: #071426;
  }}
  .feat-ai .feat-title {{
    color: #0369a1;
    border-bottom-color: #bae6fd;
  }}
  .gift-pill {{
    background: #fef3c7;
    border: 0.7pt solid #f59e0b;
    color: #92400e;
    border-radius: 4.5pt;
    padding: 4.5pt 6.5pt;
    font-size: 7.7pt;
    line-height: 1.35;
    margin: 4pt 0 6pt 0;
    font-weight: 600;
  }}
  .feat-list {{
    margin: 4pt 0 0 0;
    padding: 0;
    list-style: none;
  }}
  .feat-list li {{
    position: relative;
    padding-left: 12pt;
    margin-bottom: 5pt;
    font-size: 7.95pt;
    line-height: 1.36;
  }}
  .feat-list li:last-child {{
    margin-bottom: 0;
  }}
  .tick-green {{
    position: absolute;
    left: 0;
    top: 0;
    color: #059669;
    font-weight: 700;
  }}
  .tick-blue {{
    position: absolute;
    left: 0;
    top: 0;
    color: #0284c7;
    font-weight: 700;
  }}

  /* Bottom 3 pillars on page 1 */
  .pillar-table {{
    width: 100%;
    border-collapse: separate;
    border-spacing: 6pt 0;
    margin: 2pt -6pt 0 -6pt;
  }}
  .pillar-cell {{
    width: 33.33%;
    background: #0b2545;
    color: #f8fafc;
    border-radius: 5pt;
    padding: 6.5pt 8pt;
    vertical-align: top;
    font-size: 7.6pt;
    line-height: 1.34;
  }}
  .pillar-cell strong {{
    display: block;
    color: #38bdf8;
    font-size: 8.1pt;
    margin-bottom: 1.5pt;
  }}

  /* Page 2 Top Banner */
  .p2-banner {{
    background: #071426;
    color: #ffffff;
    border-radius: 6pt;
    padding: 8pt 12pt;
    margin-bottom: 8pt;
  }}
  .p2-banner table {{
    width: 100%;
    border-collapse: collapse;
  }}
  .p2-banner td {{
    border: none;
    padding: 0;
    vertical-align: middle;
  }}
  .p2-title {{
    font-size: 11.5pt;
    font-weight: 700;
    color: #ffffff;
  }}
  .p2-sub {{
    font-size: 7.8pt;
    color: #bae6fd;
    margin-top: 1.5pt;
  }}
  .p2-tag {{
    text-align: right;
    font-size: 7.7pt;
    font-weight: 700;
    color: #34d399;
    white-space: nowrap;
    padding-left: 10pt !important;
  }}

  /* Pricing Table */
  .price-table {{
    width: 100%;
    border-collapse: collapse;
    margin: 4pt 0 7pt 0;
  }}
  .price-table th {{
    background: #0c3559;
    color: #ffffff;
    font-size: 7.8pt;
    font-weight: 700;
    padding: 5.5pt 6pt;
    border: 0.6pt solid #0c3559;
    text-align: left;
  }}
  .price-table th.r,
  .price-table td.r {{
    text-align: right;
    white-space: nowrap;
  }}
  .price-table th.c,
  .price-table td.c {{
    text-align: center;
  }}
  .price-table td {{
    border: 0.6pt solid #cbd5e1;
    padding: 5.5pt 6pt;
    font-size: 8pt;
    vertical-align: middle;
    line-height: 1.32;
  }}
  .price-table tr:nth-child(even) td {{
    background: #f8fafc;
  }}
  .price-table tr.popular td {{
    background: #e0f2fe;
    border-top: 1pt solid #0284c7;
    border-bottom: 1pt solid #0284c7;
  }}
  .price-table tr.custom-row td {{
    background: #fefce8;
  }}
  .pop-badge {{
    display: inline-block;
    background: #0284c7;
    color: #ffffff;
    font-size: 6.5pt;
    font-weight: 700;
    padding: 1pt 4.5pt;
    border-radius: 3pt;
    margin-left: 3pt;
    vertical-align: middle;
  }}
  .money-main {{
    font-weight: 700;
    color: #0369a1;
    font-size: 8.6pt;
  }}
  .money-vat {{
    font-weight: 700;
    color: #047857;
    font-size: 8.6pt;
  }}
  .vat-sub {{
    display: block;
    font-size: 6.9pt;
    color: #475569;
    font-weight: 400;
  }}

  /* AI Rule + Camera note box */
  .rule-box {{
    background: #f0f9ff;
    border: 0.8pt solid #7dd3fc;
    border-radius: 5.5pt;
    padding: 7pt 9pt;
    margin-bottom: 8pt;
    font-size: 7.9pt;
    line-height: 1.38;
  }}
  .rule-box p {{
    margin: 0 0 3.5pt 0;
  }}
  .rule-box p:last-child {{
    margin-bottom: 0;
  }}
  .chip {{
    display: inline-block;
    background: #ffffff;
    border: 0.6pt solid #38bdf8;
    border-radius: 3pt;
    padding: 1pt 5pt;
    font-size: 7.3pt;
    font-weight: 700;
    color: #0369a1;
    margin-right: 3pt;
  }}

  /* QR + Demo links panel */
  .demo-wrap {{
    border: 0.8pt solid #cbd5e1;
    border-radius: 6pt;
    background: #f8fafc;
    padding: 8pt 9pt;
    margin-bottom: 8pt;
  }}
  .demo-grid {{
    width: 100%;
    border-collapse: collapse;
  }}
  .demo-grid td {{
    border: none;
    padding: 0;
    vertical-align: top;
  }}
  .qr-col {{
    width: 108pt;
    padding-right: 10pt !important;
    text-align: center;
  }}
  .qr-frame {{
    background: #ffffff;
    border: 0.9pt solid #0284c7;
    border-radius: 6pt;
    padding: 6pt;
  }}
  .qr-frame img {{
    width: 84pt;
    height: 84pt;
    display: block;
    margin: 0 auto 3.5pt auto;
  }}
  .qr-cap {{
    font-size: 7pt;
    font-weight: 700;
    color: #071426;
    line-height: 1.28;
  }}
  .demo-links-title {{
    font-size: 8.6pt;
    font-weight: 700;
    color: #071426;
    margin: 0 0 4pt 0;
  }}
  .demo-subline {{
    font-size: 7.6pt;
    color: #334155;
    margin: 0 0 5pt 0;
  }}
  .demo-mini-table {{
    width: 100%;
    border-collapse: collapse;
  }}
  .demo-mini-table td {{
    border-top: 0.5pt solid #e2e8f0;
    padding: 3.3pt 4pt;
    font-size: 7.6pt;
    vertical-align: middle;
  }}
  .demo-mini-table tr:first-child td {{
    border-top: 0.8pt solid #cbd5e1;
  }}

  /* Warranty & Contact footer card */
  .info-grid {{
    width: 100%;
    border-collapse: separate;
    border-spacing: 7pt 0;
    margin: 0 -7pt;
  }}
  .info-box {{
    width: 50%;
    border-radius: 6pt;
    padding: 8pt 9.5pt;
    vertical-align: top;
    font-size: 7.8pt;
    line-height: 1.4;
  }}
  .info-warranty {{
    background: #ffffff;
    border: 0.8pt solid #cbd5e1;
  }}
  .info-contact {{
    background: #071426;
    color: #e2e8f0;
    border: 0.8pt solid #071426;
  }}
  .info-title {{
    font-size: 8.8pt;
    font-weight: 700;
    margin: 0 0 4pt 0;
  }}
  .info-warranty .info-title {{
    color: #0369a1;
  }}
  .info-contact .info-title {{
    color: #38bdf8;
  }}
  .info-warranty ul {{
    margin: 0;
    padding-left: 12pt;
  }}
  .info-warranty li {{
    margin-bottom: 2.5pt;
  }}
  .info-contact p {{
    margin: 0 0 2.8pt 0;
  }}
  .info-contact a {{
    color: #7dd3fc;
  }}
</style>
</head>
<body>

  <!-- ==================== TRANG 1 ==================== -->
  <div class="hero">
    <table class="hero-table">
      <tr>
        <td class="logo-box">
          <div class="logo-wrap">
            <img src="{logo_uri}" alt="iNut Logo" />
          </div>
        </td>
        <td>
          <div class="hero-eyebrow">INUT JSC · GIẢI PHÁP CÔNG NGHỆ CLB BILLIARDS</div>
          <h1 class="hero-title">BILLIARD LIVE · PORTFOLIO &amp; BẢNG GIÁ LẺ</h1>
          <div class="hero-sub">Cắt cam QR tải clip tại bàn · CheckVAR tua chậm Zoom · Livestream đa nền tảng · AI Highlight VIP</div>
          <div class="badge-row">
            <span class="badge badge-emerald">Mua đứt trọn đời · Không phí tháng</span>
            <span class="badge badge-sky">Thuế VAT thiết bị 8%</span>
            <span class="badge badge-amber">Tặng 01 License AI VIP 300.000 đ</span>
          </div>
        </td>
        <td class="hero-contact">
          <strong>Hotline / Zalo tư vấn</strong><br />
          0972 768 491<br />
          <strong>Website giải pháp</strong><br />
          inut.vn/solutions/billiard-live<br />
          <strong>MST:</strong> 4401053694
        </td>
      </tr>
    </table>
  </div>

  <div class="sec-head">Hình Ảnh Vận Hành Thực Tế Tại Các CLB <span>(Ảnh chụp từ hệ thống Billiard Live &amp; AI Highlight)</span></div>
  <table class="gallery-table">
    <tr>
      <td class="gallery-card">
        <img src="{img_var_uri}" alt="Bảng điểm và AI VAR Bida 4.0" />
        <div class="gallery-cap">
          <strong>Bảng Điểm &amp; CheckVAR Zoom 3×</strong>
          Tua chậm 0.25× soi từng milimet bi chạm, xuất clip QR chỉ trong vài giây.
        </div>
      </td>
      <td class="gallery-card">
        <img src="{img_carom_uri}" alt="AI Highlight Carom 3 Băng" />
        <div class="gallery-cap">
          <strong>AI Vẽ Quỹ Đạo Carom 3 Băng</strong>
          Đo tốc độ 13.5 km/h, góc đánh, đếm băng &amp; Mini-Map 2D tự động.
        </div>
      </td>
      <td class="gallery-card">
        <img src="{img_pool_uri}" alt="AI Highlight Pool 9ft" />
        <div class="gallery-cap">
          <strong>AI Highlight Pool — Phá Bi 24.7 km/h</strong>
          Nhận diện cú phá mạnh, tách chuỗi dọn bàn chuẩn 16:9 &amp; 9:16 Reels.
        </div>
      </td>
    </tr>
  </table>

  <div class="sec-head">Trọn Bộ Tính Năng Hệ Thống Billiard Live <span>(Phân tách rõ gói Mặc định &amp; gói Mở rộng AI VIP)</span></div>
  <table class="feat-grid">
    <tr>
      <td class="feat-col feat-default">
        <div class="feat-title">1. Tính Năng MẶC ĐỊNH Trong Mọi Gói (4 / 8 / 10 / 16 Cam)</div>
        <ul class="feat-list">
          <li><span class="tick-green">✔</span><strong>Cắt cam thông minh bằng mã QR tại bàn:</strong> Khách quét mã QR xem lại &amp; tải thẳng video MP4 độ nét gốc (Full HD / 2K / 3K) về Android &amp; iOS — <strong>không cần cài App</strong>.</li>
          <li><span class="tick-green">✔</span><strong>CheckVAR xem lại tức thì &amp; Zoom:</strong> Tua nhanh, tua chậm (Slow-Mo) &amp; phóng to Zoom soi rõ điểm chạm gây tranh cãi trên màn hình lớn hoặc điện thoại.</li>
          <li><span class="tick-green">✔</span><strong>Livestream đa nền tảng:</strong> Phát trực tiếp lên Facebook, Fanpage, YouTube, TikTok hoặc xuất luồng OBS kèm logo CLB &amp; bảng tỷ số.</li>
          <li><span class="tick-green">✔</span><strong>Bảng điểm điện tử &amp; Dashboard CLB (Miễn phí):</strong> Tùy biến màu sắc, logo, chạy khuyến mãi/sự kiện CLB; <strong>tặng thiết kế bộ mã QR tại từng bàn</strong>.</li>
          <li><span class="tick-green">✔</span><strong>Tương thích camera có sẵn:</strong> Kết nối trực tiếp camera IP / đầu ghi hiện hữu tại quán qua chuẩn RTSP, triển khai nhanh chóng.</li>
        </ul>
      </td>
      <td class="feat-col feat-ai">
        <div class="feat-title">2. Tính Năng Mở Rộng — Phần Mềm AI VIP</div>
        <div class="gift-pill">
          ★ ƯU ĐÃI KÈM SẴN MỌI GÓI: Tặng miễn phí 01 license AI VIP trị giá 300.000 đ (cho 01 bàn/cam VIP). Mở thêm cho các cam còn lại chỉ +300.000 đ / camera kèm theo gói.
        </div>
        <ul class="feat-list">
          <li><span class="tick-blue">★</span><strong>Tự nhận diện cú phá &amp; tách chuỗi đa cú:</strong> AI tự động phát hiện pha đánh hay và gom thành clip Highlight hoàn chỉnh, không cần thao tác cắt thủ công.</li>
          <li><span class="tick-blue">★</span><strong>Vẽ quỹ đạo đường bi chuẩn giải đấu:</strong> Hiển thị đường chạy bi trực quan trên video cùng <strong>Mini-Map 2D</strong> đồng bộ đúng màu vải bàn CLB.</li>
          <li><span class="tick-blue">★</span><strong>Đo thông số cơ thủ thời gian thực:</strong> Tính chính xác tốc độ rời cơ (km/h), góc cắt (°) và đếm số băng chạm.</li>
          <li><span class="tick-blue">★</span><strong>AI CheckVAR Hawk-Eye chuyên sâu:</strong> Tua siêu chậm 0.25× / 0.35× kết hợp kính lúp Zoom 3× soi rõ từng điểm tiếp xúc.</li>
          <li><span class="tick-blue">★</span><strong>Xuất clip đa khung hình 16:9 &amp; 9:16:</strong> Tối ưu sẵn video dọc cho TikTok / Facebook Reels giúp CLB viral tự nhiên mỗi ngày.</li>
        </ul>
      </td>
    </tr>
  </table>

  <table class="pillar-table">
    <tr>
      <td class="pillar-cell">
        <strong>Độ Nét Gốc 2K / 3K · 30 FPS</strong>
        Lưu trữ &amp; xuất video giữ nguyên chất lượng camera gốc, không bị nén mờ 720p như dịch vụ thuê bao.
      </td>
      <td class="pillar-cell">
        <strong>Vận Hành Tại Chỗ · Trọn Đời</strong>
        Xử lý mượt trên thiết bị tại CLB, mua đứt 1 lần dùng vĩnh viễn, không phát sinh cước duy trì hằng tháng.
      </td>
      <td class="pillar-cell">
        <strong>Triển Khai Nhanh Trên Cam Sẵn Có</strong>
        Gắn song song vào hệ thống camera/mạng hiện hữu, hoặc lắp mới trọn gói Camera 5MP + PoE theo nhu cầu.
      </td>
    </tr>
  </table>

  <!-- ==================== TRANG 2 ==================== -->
  <div class="page-break"></div>

  <div class="p2-banner">
    <table>
      <tr>
        <td>
          <div class="p2-title">BẢNG GIÁ LẺ CHÍNH THỨC &amp; THƯ VIỆN DEMO THỰC TẾ</div>
          <div class="p2-sub">Đơn giá Bộ Thiết bị xử lý &amp; Bản quyền phần mềm trọn đời (Thuế GTGT thiết bị: 8% · Chưa gồm Camera)</div>
        </td>
        <td class="p2-tag">BILLIARD LIVE · INUT JSC</td>
      </tr>
    </table>
  </div>

  <table class="price-table">
    <thead>
      <tr>
        <th style="width: 22%;">Gói Giải Pháp</th>
        <th class="c" style="width: 11%;">Quy Mô</th>
        <th class="r" style="width: 17%;">Giá Lẻ (Chưa VAT)</th>
        <th class="r" style="width: 18%;">Tổng Gồm VAT 8%</th>
        <th style="width: 17%;">Quà Tặng AI VIP</th>
        <th style="width: 15%;">Thêm AI Theo Cam</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>Gói 4 Cam</strong></td>
        <td class="c">1 – 4 cam</td>
        <td class="r"><span class="money-main">10.000.000 đ</span></td>
        <td class="r"><span class="money-vat">10.800.000 đ</span><span class="vat-sub">VAT 8%: 800.000 đ</span></td>
        <td>Tặng <strong>01 license</strong> AI VIP (trị giá 300.000 đ)</td>
        <td><strong>+300.000 đ</strong> / cam</td>
      </tr>
      <tr>
        <td><strong>Gói 8 Cam</strong></td>
        <td class="c">Tối đa 8 cam</td>
        <td class="r"><span class="money-main">14.790.000 đ</span></td>
        <td class="r"><span class="money-vat">15.973.200 đ</span><span class="vat-sub">VAT 8%: 1.183.200 đ</span></td>
        <td>Tặng <strong>01 license</strong> AI VIP (trị giá 300.000 đ)</td>
        <td><strong>+300.000 đ</strong> / cam</td>
      </tr>
      <tr class="popular">
        <td><strong>Gói 10 Cam</strong> <span class="pop-badge">PHỔ BIẾN NHẤT</span></td>
        <td class="c"><strong>Tối đa 10 cam</strong></td>
        <td class="r"><span class="money-main">17.790.000 đ</span></td>
        <td class="r"><span class="money-vat">19.213.200 đ</span><span class="vat-sub">VAT 8%: 1.423.200 đ</span></td>
        <td><strong>Tặng 01 license AI VIP</strong> (trị giá 300.000 đ)</td>
        <td><strong>+300.000 đ</strong> / cam</td>
      </tr>
      <tr>
        <td><strong>Gói 16 Cam</strong></td>
        <td class="c">Tối đa 16 cam</td>
        <td class="r"><span class="money-main">24.490.000 đ</span></td>
        <td class="r"><span class="money-vat">26.449.200 đ</span><span class="vat-sub">VAT 8%: 1.959.200 đ</span></td>
        <td>Tặng <strong>01 license</strong> AI VIP (trị giá 300.000 đ)</td>
        <td><strong>+300.000 đ</strong> / cam</td>
      </tr>
      <tr class="custom-row">
        <td><strong>Trên 16 Cam / Chuỗi Nhiều Cơ Sở</strong></td>
        <td class="c">&gt; 16 cam</td>
        <td class="r"><strong>Thương lượng</strong></td>
        <td class="r"><strong>Theo cấu hình</strong></td>
        <td>Tư vấn cấu hình &amp; chính sách riêng</td>
        <td>Theo quy mô CLB</td>
      </tr>
    </tbody>
  </table>

  <div class="rule-box">
    <p>
      <strong>• Quy tắc mở rộng AI VIP linh hoạt (+300.000 đ / camera kèm theo gói):</strong>
      Mỗi gói mặc định đã bao gồm tính năng chuẩn cho toàn bộ camera (Cắt cam QR, CheckVAR tua chậm Zoom, Livestream, Bảng điểm) và <strong>tặng sẵn 01 license AI VIP (300.000 đ)</strong>. CLB muốn bật thêm AI Highlight cho các bàn VIP còn lại chỉ cộng thêm <code>300.000 đ × số cam thêm</code>:<br />
      <span class="chip">Full AI 4 cam (+3): +900.000 đ</span>
      <span class="chip">Full AI 8 cam (+7): +2.100.000 đ</span>
      <span class="chip">Full AI 10 cam (+9): +2.700.000 đ</span>
      <span class="chip">Full AI 16 cam (+15): +4.500.000 đ</span>
    </p>
    <p>
      <strong>• Ghi chú Camera &amp; Thi công:</strong> Giá trên là bộ thiết bị xử lý &amp; bản quyền phần mềm (chưa bao gồm camera). Nếu CLB chưa có sẵn camera, iNut hỗ trợ khảo sát &amp; lắp đặt trọn bộ <strong>Camera 5MP Full Color + Switch PoE Gigabit + thi công hoàn thiện</strong> theo thực tế mặt bằng.
    </p>
  </div>

  <div class="sec-head">Kho Video Hướng Dẫn &amp; Highlight AI Thực Tế <span>(Quét mã QR hoặc bấm trực tiếp vào link bên dưới)</span></div>
  <div class="demo-wrap">
    <table class="demo-grid">
      <tr>
        <td class="qr-col">
          <div class="qr-frame">
            <img src="{qr_uri}" alt="QR Code Kho Video Demo Billiard Live" />
            <div class="qr-cap">Quét QR xem toàn bộ Video Demo trên KSP Drive</div>
          </div>
          <div style="margin-top: 5pt; font-size: 7.2pt;">
            <a href="{esc_url}">Mở Kho Drive</a> · <a href="{zip_url}">Tải ZIP</a>
          </div>
        </td>
        <td>
          <div class="demo-links-title">Trải nghiệm thực tế chất lượng quay &amp; hiệu ứng AI trước khi quyết định:</div>
          <div class="demo-subline">Kho Drive chính thức: <a href="{esc_url}">{esc_url}</a> · <a href="{report_url}">Xem bản web nhanh</a></div>
          <table class="demo-mini-table">
            <tr>
              <td style="width: 26%;"><strong>Hướng dẫn trên ĐT</strong></td>
              <td style="width: 49%;">Quét QR tạo &amp; tải Clip AI từng bước (9:16)</td>
              <td style="width: 25%; text-align: right;"><a href="https://ksp-pdf-signer.p2p.inut.io.vn/s/-ePRe-tspHylv-Gh00RlQz_f">Magic Arena</a> · <a href="https://ksp-pdf-signer.p2p.inut.io.vn/s/Fo24Q0bYKHcD876qiK6wpKrY">NTV</a></td>
            </tr>
            <tr>
              <td><strong>99 Billiards (AI 9:16)</strong></td>
              <td>Video giới thiệu + 3 clip Highlight AI Carom &amp; Pool</td>
              <td style="text-align: right;"><a href="https://ksp-pdf-signer.p2p.inut.io.vn/s/tIgy8C1hmvSx_ODSLWDsn4V_">Video chính</a> · <a href="https://ksp-pdf-signer.p2p.inut.io.vn/d/rIiK4ywwkggAO7PWLINaIiipuUeWKamn">Mở Folder</a></td>
            </tr>
            <tr>
              <td><strong>Zone 9 Billiards</strong></td>
              <td>Trọn bộ 5 clip AI Carom 3C, Libre, Pool 9 &amp; 15 Bi</td>
              <td style="text-align: right;"><a href="https://ksp-pdf-signer.p2p.inut.io.vn/d/joLTBF5cK-bk7Ryz6YhwEFXLBNo1guB1">Mở Bộ 5 Clip AI</a></td>
            </tr>
            <tr>
              <td><strong>Magic Arena &amp; NTV</strong></td>
              <td>Clip Full 1 chấm (3p10s) &amp; Slow-Mo AI vẽ đường bi</td>
              <td style="text-align: right;"><a href="https://ksp-pdf-signer.p2p.inut.io.vn/s/XRP-kNvdBtbpxpb8NhOHNg">Clip 16:9 MA</a> · <a href="https://ksp-pdf-signer.p2p.inut.io.vn/s/ZY11ftbtP3L1OxbDKrazg4i0">Clip NTV</a></td>
            </tr>
            <tr>
              <td><strong>Bảng điểm &amp; AI VAR</strong></td>
              <td>Giới thiệu Bảng điểm Pro Kiosk &amp; AI VAR Bida 4.0</td>
              <td style="text-align: right;"><a href="https://ksp-pdf-signer.p2p.inut.io.vn/d/Hg-gAM1brsRFGFv2tYovrKITmZTRQQi-">Xem Video 4.0</a></td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </div>

  <table class="info-grid">
    <tr>
      <td class="info-box info-warranty">
        <div class="info-title">Chính Sách Bảo Hành &amp; Thanh Toán Tiêu Chuẩn</div>
        <ul>
          <li><strong>Bảo hành thiết bị:</strong> Chính hãng <strong>1 năm — 1 đổi 1</strong> (từ năm thứ 2 trở đi phí dịch vụ kỹ thuật 300.000 đ/lần).</li>
          <li><strong>Bộ nhớ / Thẻ nhớ chuyên dụng:</strong> Bảo hành <strong>2 năm</strong>.</li>
          <li><strong>Phần mềm:</strong> Bản quyền trọn đời, không thu phí tháng, hỗ trợ kỹ thuật <strong>24/7</strong>.</li>
          <li><strong>Thanh toán 2 đợt:</strong> <strong>50%</strong> khi xác nhận đơn hàng — <strong>50%</strong> khi nghiệm thu bàn giao ổn định.</li>
        </ul>
      </td>
      <td class="info-box info-contact">
        <div class="info-title">Liên Hệ Tư Vấn &amp; Khảo Sát Triển Khai</div>
        <p><strong>CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT</strong></p>
        <p><strong>MST:</strong> 4401053694 · <strong>Địa chỉ:</strong> 161 Trường Chinh, P. Tuy Hòa, Tỉnh Đắk Lắk</p>
        <p><strong>Hotline / Zalo trực tiếp:</strong> <strong style="color: #38bdf8; font-size: 9pt;">0972 768 491</strong></p>
        <p><strong>Website:</strong> <a href="https://inut.vn/solutions/billiard-live">inut.vn/solutions/billiard-live</a></p>
        <p><strong>Fanpage:</strong> <a href="https://www.facebook.com/billiard.camera/">facebook.com/billiard.camera</a></p>
      </td>
    </tr>
  </table>

</body>
</html>
"""


def main() -> None:
    if not MD_PATH.is_file():
        raise FileNotFoundError(f"Không tìm thấy tệp nguồn: {MD_PATH}")
    md_text = MD_PATH.read_text(encoding="utf-8")
    portfolio_url = extract_portfolio_url(md_text)
    html_str = build_portfolio_html(portfolio_url)
    doc = HTML(string=html_str, base_url=str(HERE)).render()
    page_count = len(doc.pages)
    doc.write_pdf(str(PDF_PATH))
    size_kb = PDF_PATH.stat().st_size / 1024.0
    print(f"Generated: {PDF_PATH} ({size_kb:.1f} KB, {page_count} pages, url={portfolio_url})")


if __name__ == "__main__":
    main()
