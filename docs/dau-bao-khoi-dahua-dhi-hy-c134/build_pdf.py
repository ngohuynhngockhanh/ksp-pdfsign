#!/usr/bin/env python3
"""Render A4 PDF documentation for Dahua DHI-HY-C134 using WeasyPrint."""
from __future__ import annotations

import base64
from pathlib import Path

import weasyprint

HERE = Path(__file__).resolve().parent
IMG_DIR = HERE / "images"
OUT_HTML = HERE / "HUONG_DAN_DAU_NOI_VA_TEST_DHI_HY_C134.html"
OUT_PDF = HERE / "HUONG_DAN_DAU_NOI_VA_TEST_DHI_HY_C134.pdf"


def img_data_uri(filename: str) -> str:
    path = IMG_DIR / filename
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def build_html() -> str:
    i1 = img_data_uri("01-tem-dau-bao-dhi-hy-c134.jpg")
    i2 = img_data_uri("02-de-dhi-tcdz-dau-day.jpg")
    i3 = img_data_uri("03-module-opto-817-302.jpg")
    i4 = img_data_uri("04-bay-jumper-sang-gia.jpg")
    i5 = img_data_uri("05-buong-quang-chu-y.jpg")
    i6 = img_data_uri("06-test-gia-lap-khoi-bao-chay.jpg")

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<title>Hướng dẫn Đấu nối &amp; Test Đầu báo khói Dahua DHI-HY-C134</title>
<style>
  @page {{
    size: A4;
    margin: 12mm 13mm 14mm 13mm;
    @bottom-left {{
      content: "iNut JSC · INUT-TECH-HYC134-2026-12 · Dahua DHI-HY-C134 + PC817C + ESP32";
      font-family: "DejaVu Sans", sans-serif;
      font-size: 7.5pt;
      color: #64748b;
    }}
    @bottom-right {{
      content: "Trang " counter(page) " / " counter(pages);
      font-family: "DejaVu Sans", sans-serif;
      font-size: 7.5pt;
      color: #64748b;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
    font-size: 9pt;
    line-height: 1.48;
    color: #0f172a;
    margin: 0;
  }}
  .hero {{
    background: linear-gradient(135deg, #0f172a 0%, #1e3a5f 100%);
    color: #f8fafc;
    padding: 14px 18px;
    border-radius: 8px;
    margin-bottom: 10px;
  }}
  .hero .tag {{
    display: inline-block;
    background: #0ea5e9;
    color: #fff;
    font-size: 7.2pt;
    font-weight: bold;
    padding: 2px 8px;
    border-radius: 99px;
    letter-spacing: 0.4px;
    margin-bottom: 6px;
  }}
  .hero h1 {{
    font-size: 13.6pt;
    line-height: 1.28;
    margin: 0 0 5px 0;
  }}
  .hero .sub {{
    font-size: 8.6pt;
    color: #cbd5e1;
    margin: 0;
  }}
  .meta-grid {{
    display: table;
    width: 100%;
    border-collapse: collapse;
    margin-top: 10px;
    font-size: 7.8pt;
    color: #e2e8f0;
  }}
  .meta-grid td {{
    padding: 3px 6px 0 0;
    vertical-align: top;
  }}
  h2 {{
    font-size: 10.8pt;
    color: #0f172a;
    border-bottom: 2px solid #0ea5e9;
    padding-bottom: 2.5px;
    margin: 10px 0 6px 0;
    page-break-after: avoid;
  }}
  h3 {{
    font-size: 9.8pt;
    color: #1e3a5f;
    margin: 10px 0 4px 0;
    page-break-after: avoid;
  }}
  p {{ margin: 0 0 6px 0; }}
  ul, ol {{ margin: 4px 0 8px 18px; padding: 0; }}
  li {{ margin-bottom: 3px; }}
  table.data {{
    width: 100%;
    border-collapse: collapse;
    margin: 6px 0 10px 0;
    font-size: 8.2pt;
  }}
  table.data th {{
    background: #1e3a5f;
    color: #fff;
    text-align: left;
    padding: 4px 6px;
    border: 1px solid #1e3a5f;
  }}
  table.data th code {{
    background: rgba(255,255,255,0.16);
    color: #fff;
  }}
  table.data td {{
    padding: 3.5px 6px;
    border: 1px solid #cbd5e1;
    vertical-align: top;
  }}
  table.data tr:nth-child(even) td {{
    background: #f8fafc;
  }}
  .callout {{
    border-left: 4px solid #0ea5e9;
    background: #f0f9ff;
    padding: 6px 10px;
    border-radius: 0 6px 6px 0;
    margin: 5px 0 7px 0;
    font-size: 8.1pt;
    page-break-inside: avoid;
  }}
  .callout.warn {{
    border-left-color: #d97706;
    background: #fffbeb;
  }}
  .callout.ok {{
    border-left-color: #059669;
    background: #ecfdf5;
  }}
  .callout.danger {{
    border-left-color: #dc2626;
    background: #fef2f2;
  }}
  code {{
    font-family: "Liberation Mono", "DejaVu Sans Mono", monospace;
    font-size: 8pt;
    background: #f1f5f9;
    padding: 1px 4px;
    border-radius: 3px;
    color: #0f172a;
  }}
  pre {{
    font-family: "Liberation Mono", "DejaVu Sans Mono", monospace;
    font-size: 7.2pt;
    line-height: 1.38;
    background: #0f172a;
    color: #e2e8f0;
    padding: 7px 10px;
    border-radius: 6px;
    overflow: hidden;
    white-space: pre-wrap;
    margin: 5px 0 7px 0;
    page-break-inside: avoid;
  }}
  .photo-row {{
    display: table;
    width: 100%;
    border-spacing: 8px 0;
    margin: 5px -8px 7px -8px;
    page-break-inside: avoid;
  }}
  .photo-cell {{
    display: table-cell;
    width: 50%;
    vertical-align: top;
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 5px;
    text-align: center;
  }}
  .photo-cell img {{
    max-width: 100%;
    height: 150px;
    width: auto;
    object-fit: contain;
    border-radius: 4px;
    background: #fff;
    display: block;
    margin: 0 auto 4px auto;
  }}
  .photo-cell .cap {{
    font-size: 7.4pt;
    color: #475569;
  }}
  .svg-box {{
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    background: #ffffff;
    padding: 8px;
    margin: 6px 0 10px 0;
    page-break-inside: avoid;
  }}
  .checklist li {{
    list-style: none;
    margin-left: -14px;
  }}
  .checklist li::before {{
    content: "☐  ";
    font-weight: bold;
    color: #1e3a5f;
  }}
  .page-break {{ page-break-before: always; }}
</style>
</head>
<body>

<div class="hero">
  <div class="tag">INUT JSC · TÀI LIỆU KỸ THUẬT PHẦN CỨNG</div>
  <h1>Hướng dẫn Đấu nối, Test &amp; Tích hợp<br/>Dahua DHI-HY-C134 + Opto PC817C + ESP32 (ZENOPCB.VN)</h1>
  <p class="sub">Ghi nhận đầy đủ thông số chính hãng (Manual V1.0.3 — 07/2026), kết quả đo kiểm thực tế ngày 27/12/2026, cách xử lý bẫy jumper mass chung và cơ chế reset chốt tự giữ (latch).</p>
  <table class="meta-grid">
    <tr>
      <td><strong>Mã tài liệu:</strong> INUT-TECH-HYC134-2026-12</td>
      <td><strong>Ngày xác minh:</strong> 27/12/2026</td>
    </tr>
    <tr>
      <td><strong>Thiết bị:</strong> Dahua DHI-HY-C134 (Đế DHI-TCDZ)</td>
      <td><strong>P/N:</strong> 1.0.01.36.16151-0012 · Date: 2026-08</td>
    </tr>
    <tr>
      <td><strong>Chuẩn:</strong> CE EN 54-7:2018 · 1008-CPR-MC 69267851</td>
      <td><strong>Giao tiếp:</strong> Opto 817 2 kênh (trở 302 = 3 kΩ)</td>
    </tr>
  </table>
</div>

<div class="callout ok">
  <strong>Tóm tắt kết luận thực chiến:</strong>
  <ul style="margin-bottom:0;">
    <li><strong>DHI-HY-C134</strong> (không có hậu tố <code>-RE</code>) <strong>KHÔNG có relay khô NO/NC</strong> và <strong>KHÔNG có PNP</strong>.</li>
    <li>Chân <strong><code>3</code></strong> là <code>+24V DC</code> chuyền thẳng từ <code>1L+</code>; chân <strong><code>4</code></strong> là ngõ <strong>NPN (open-collector)</strong> hở mạch lúc chờ, <strong>kéo xuống <code>2L- (GND)</code> khi báo cháy</strong>.</li>
    <li>Trên module opto <strong>PC817C (302 = 3 kΩ)</strong> bắt buộc <strong>gỡ hở jumper đen</strong> để không thông mass <code>G</code> hai bên (tránh sáng giả đèn đỏ).</li>
    <li>Gỡ giấy trắng / hết khói <strong>KHÔNG tự hết báo cháy</strong> — đầu báo tự giữ (<em>latch</em>), phải <strong>ngắt nguồn <code>24V</code> tại <code>1L+</code> trong <code>5–10 giây</code></strong> để reset.</li>
  </ul>
</div>

<h2>1. Thông số kỹ thuật chính hãng (Manual V1.0.3 &amp; Tem gốc)</h2>
<table class="data">
  <thead>
    <tr>
      <th style="width:28%;">Thông số</th>
      <th style="width:42%;">Giá trị công bố</th>
      <th style="width:30%;">Ghi chú thực tế</th>
    </tr>
  </thead>
  <tbody>
    <tr><td>Nhà sản xuất</td><td>Zhejiang Huaxiao Technology Co., Ltd. (Dahua / Wisualarm)</td><td>Bản kiểm thử: SW V1.0, 2026-08</td></tr>
    <tr><td>Nguyên lý phát hiện</td><td>Quang điện mê cung chữ Y (2 phát xanh + IR, 1 thu)</td><td>Tự bù nhiễm bụi buồng quang</td></tr>
    <tr><td>Điện áp làm việc</td><td><code>DC 16V – DC 28V</code> (danh định <strong>DC 24V</strong>)</td><td>Chạy ổn định ở 24V DC</td></tr>
    <tr><td>Dòng chờ (Monitoring)</td><td><code>≤ 60 µA</code></td><td>Gần như 0 mA trên VOM</td></tr>
    <tr><td>Dòng báo động (Alarm)</td><td><code>≤ 25 mA</code></td><td>Tăng ~400× so với lúc chờ</td></tr>
    <tr><td>LED đỏ (<code>LED2</code>)</td><td>Chờ: <strong>chớp 6s/lần</strong> · Báo cháy: <strong>sáng đứng</strong> · Lỗi: <strong>chớp 2s/lần</strong></td><td>Tự giữ khi báo cháy (latch)</td></tr>
    <tr><td>Ngõ ra phụ (<code>3</code>, <code>4</code>)</td><td>Cấp đèn báo phụ <code>LED remote indicator</code> (DHI-HY-RI151)</td><td>Dòng HY-RI151 @24V: <code>&lt; 15 mA</code></td></tr>
    <tr><td>Diện tích bảo vệ</td><td><code>150 m²</code> (trần &lt; 4 m) · <code>80 m²</code> (trần 4–12 m)</td><td>Theo Datasheet Rev 001.001</td></tr>
    <tr><td>Nhiệt độ / Độ ẩm</td><td><code>-10°C ~ +55°C</code> (DS: +50°C), <code>≤ 95% RH</code></td><td>Không ngưng tụ</td></tr>
    <tr><td>Kích thước / Khối lượng</td><td><code>Φ100 × 46.3 mm</code> · <code>104.6 g</code> (DS: 96 g)</td><td>Tính cả đế DHI-TCDZ</td></tr>
  </tbody>
</table>

<div class="photo-row">
  <div class="photo-cell">
    <img src="{i1}" alt="Tem đầu báo DHI-HY-C134" />
    <div class="cap">Hình 1. Tem gốc đầu báo khói quang Dahua DHI-HY-C134 (2026-08).</div>
  </div>
  <div class="photo-cell">
    <img src="{i2}" alt="Đấu dây đế DHI-TCDZ" />
    <div class="cap">Hình 2. Đấu dây thực tế trên đế DHI-TCDZ (đỏ=1L+, đen=2L-, cam=3, xanh=4).</div>
  </div>
</div>

<h2>2. Sơ đồ chân đế DHI-TCDZ &amp; kết quả đo kiểm thực tế</h2>
<table class="data">
  <thead>
    <tr>
      <th>Chân</th>
      <th>Dây thực tế</th>
      <th>Chức năng (Figure 3-2)</th>
      <th>Đo tháo rời (không điện)</th>
      <th>Đo cấp 24V lúc chờ (6s/lần)</th>
    </tr>
  </thead>
  <tbody>
    <tr><td><strong><code>1L+</code></strong></td><td>Đỏ dày</td><td>Nguồn <code>+24V DC</code> vào</td><td>Thông <code>~0Ω</code> với chân <code>3</code></td><td><code>+24V DC</code></td></tr>
    <tr><td><strong><code>2L-</code></strong></td><td>Đen dày</td><td>Nguồn <code>0V / GND</code> vào</td><td>Hở mạch (<code>OL</code>) với chân <code>4</code></td><td><code>0V / GND</code></td></tr>
    <tr><td><strong><code>3</code></strong></td><td>Cam mảnh</td><td><code>+24V DC</code> đi ra (đèn phụ &amp; đầu kế)</td><td>Thông <code>~0Ω</code> với chân <code>1L+</code></td><td><code>+24V DC</code> thường trực</td></tr>
    <tr><td><strong><code>4</code></strong></td><td>Xanh lá mảnh</td><td>Ngõ NPN kéo mass (đèn phụ)</td><td>Hở mạch (<code>OL</code>) với chân <code>2L-</code></td><td><strong>Hở mạch</strong> (<code>V(3↔4) = 0V</code>)</td></tr>
  </tbody>
</table>

<h2>3. Sơ đồ đấu nối chuẩn với Module Opto PC817C (302 = 3 kΩ) &amp; ESP32</h2>

<div class="svg-box">
<svg viewBox="0 0 760 225" width="100%" xmlns="http://www.w3.org/2000/svg" style="font-family:'DejaVu Sans',sans-serif;">
  <rect x="0" y="0" width="760" height="225" fill="#fff"/>
  <!-- Power Box -->
  <rect x="12" y="18" width="130" height="90" rx="8" fill="#fef2f2" stroke="#dc2626" stroke-width="1.6"/>
  <text x="77" y="38" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#991b1b">NGUỒN 24V DC</text>
  <text x="77" y="55" text-anchor="middle" font-size="8.5" fill="#475569">(16–28V · ổn áp)</text>
  <text x="130" y="76" text-anchor="end" font-size="9.5" font-weight="bold" fill="#dc2626">+24V</text>
  <text x="130" y="97" text-anchor="end" font-size="9.5" font-weight="bold" fill="#0f172a">0V</text>

  <!-- Relay Reset Box -->
  <rect x="16" y="128" width="150" height="78" rx="8" fill="#fffbeb" stroke="#d97706" stroke-width="1.4" stroke-dasharray="4 3"/>
  <text x="91" y="147" text-anchor="middle" font-size="9.2" font-weight="bold" fill="#92400e">TÙY CHỌN RESET TỪ XA</text>
  <text x="91" y="163" text-anchor="middle" font-size="8.2" fill="#78350f">Relay 1 kênh (tiếp điểm NC)</text>
  <text x="91" y="177" text-anchor="middle" font-size="8.0" fill="#78350f">Cắt +24V → 1L+ trong 5–10s</text>
  <text x="91" y="191" text-anchor="middle" font-size="7.8" fill="#92400e">để xả chốt tự giữ (latch)</text>

  <!-- Detector Box -->
  <rect x="195" y="18" width="170" height="150" rx="8" fill="#f0f9ff" stroke="#0284c7" stroke-width="1.8"/>
  <text x="280" y="38" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#0c4a6e">Dahua DHI-HY-C134</text>
  <text x="280" y="52" text-anchor="middle" font-size="8.5" fill="#0369a1">Đế gắn DHI-TCDZ</text>
  <circle cx="207" cy="73" r="4" fill="#dc2626"/>
  <text x="217" y="76" font-size="9.5" font-weight="bold" fill="#0f172a">1L+ (+24V vào)</text>
  <circle cx="207" cy="94" r="4" fill="#0f172a"/>
  <text x="217" y="97" font-size="9.5" font-weight="bold" fill="#0f172a">2L- (0V / GND)</text>
  <line x1="210" y1="109" x2="350" y2="109" stroke="#bae6fd" stroke-width="1"/>
  <circle cx="353" cy="126" r="4" fill="#ea580c"/>
  <text x="343" y="129" text-anchor="end" font-size="9.5" font-weight="bold" fill="#c2410c">3 (+24V ra)</text>
  <circle cx="353" cy="149" r="4" fill="#16a34a"/>
  <text x="343" y="152" text-anchor="end" font-size="9.5" font-weight="bold" fill="#15803d">4 (NPN kéo GND)</text>
  <text x="280" y="163" text-anchor="middle" font-size="7.4" fill="#475569">1L+ ↔ 3 thông (~0Ω) · 2L- ↔ 4 hở</text>

  <!-- Opto Box -->
  <rect x="420" y="65" width="160" height="122" rx="8" fill="#ecfdf5" stroke="#059669" stroke-width="1.8"/>
  <text x="500" y="84" text-anchor="middle" font-size="10" font-weight="bold" fill="#065f46">Module 817 (PC817C)</text>
  <text x="500" y="98" text-anchor="middle" font-size="8.2" fill="#047857">Trở đầu vào: 302 = 3 kΩ</text>
  <text x="500" y="110" text-anchor="middle" font-size="7.6" fill="#047857">(Dòng LED ≈ 6.9 mA @24V)</text>
  <line x1="500" y1="117" x2="500" y2="160" stroke="#dc2626" stroke-width="1.2" stroke-dasharray="3 2"/>
  <text x="430" y="129" font-size="9" font-weight="bold" fill="#c2410c">IN1 (+)</text>
  <text x="430" y="152" font-size="9" font-weight="bold" fill="#15803d">G (IN1-)</text>
  <text x="570" y="129" text-anchor="end" font-size="9" font-weight="bold" fill="#1d4ed8">V1</text>
  <text x="570" y="152" text-anchor="end" font-size="9" font-weight="bold" fill="#0f172a">G (OUT)</text>
  <rect x="435" y="164" width="130" height="16" rx="3" fill="#fef2f2" stroke="#dc2626" stroke-width="1"/>
  <text x="500" y="175" text-anchor="middle" font-size="7.6" font-weight="bold" fill="#b91c1c">JUMPER ĐEN: ĐỂ HỞ!</text>

  <!-- ESP32 Box -->
  <rect x="625" y="65" width="122" height="106" rx="8" fill="#f1f5f9" stroke="#334155" stroke-width="1.8"/>
  <text x="686" y="86" text-anchor="middle" font-size="10" font-weight="bold" fill="#0f172a">ZENOPCB.VN</text>
  <text x="686" y="100" text-anchor="middle" font-size="8.4" fill="#334155">ESP32 Controller</text>
  <text x="635" y="129" font-size="8.8" font-weight="bold" fill="#1d4ed8">GPIO (PULLUP)</text>
  <text x="635" y="152" font-size="8.8" font-weight="bold" fill="#0f172a">GND</text>
  <text x="686" y="165" text-anchor="middle" font-size="7.4" fill="#475569">LOW = Báo cháy</text>

  <!-- Wires -->
  <line x1="142" y1="73" x2="203" y2="73" stroke="#dc2626" stroke-width="2.2"/>
  <line x1="142" y1="94" x2="203" y2="94" stroke="#0f172a" stroke-width="2.2"/>
  <line x1="357" y1="126" x2="420" y2="126" stroke="#ea580c" stroke-width="2"/>
  <line x1="357" y1="149" x2="420" y2="149" stroke="#16a34a" stroke-width="2"/>
  <line x1="580" y1="126" x2="625" y2="126" stroke="#1d4ed8" stroke-width="2"/>
  <line x1="580" y1="149" x2="625" y2="149" stroke="#0f172a" stroke-width="2"/>
  <!-- Reset note arrow -->
  <path d="M 166 156 C 178 156, 178 73, 178 73" fill="none" stroke="#d97706" stroke-width="1.2" stroke-dasharray="3 2"/>
  <circle cx="178" cy="73" r="3" fill="#d97706"/>
  <text x="389" y="120" text-anchor="middle" font-size="7.3" fill="#c2410c">Cam</text>
  <text x="389" y="143" text-anchor="middle" font-size="7.3" fill="#15803d">Xanh lá</text>
</svg>
</div>

<table class="data">
  <thead>
    <tr>
      <th>Trạng thái đầu báo</th>
      <th>Đèn <code>LED2</code></th>
      <th>Đèn đỏ module <code>817</code></th>
      <th>GPIO ESP32 (<code>INPUT_PULLUP</code>)</th>
      <th>Diễn giải</th>
    </tr>
  </thead>
  <tbody>
    <tr><td>Chờ bình thường</td><td>Chớp <code>6s / lần</code></td><td><strong>TẮT hẳn</strong></td><td><code>HIGH (1)</code></td><td>An toàn</td></tr>
    <tr><td>Có khói / Báo cháy</td><td><strong>Sáng đứng</strong></td><td><strong>SÁNG rực</strong></td><td><code>LOW (0)</code></td><td>Cảnh báo (giữ latch)</td></tr>
    <tr><td>Mất nguồn / Tháo đầu</td><td>Tắt</td><td><strong>TẮT hẳn</strong></td><td><code>HIGH (1)</code></td><td>Không báo cháy giả</td></tr>
  </tbody>
</table>

<p><strong>Kiểm chứng dòng &amp; công suất trở <code>302</code> (3 kΩ):</strong> <code>I ≈ (24 − 1.2 − 2.0) / 3000 ≈ 6.9 mA</code> (thấp hơn một nửa ngưỡng <code>15 mA</code> của đèn phụ DHI-HY-RI151). Công suất <code>~0.15–0.17 W</code> — nếu trở SMD cỡ <code>0805</code> (1/8 W), treo alarm liên tục lâu có thể hơi ấm; reset sớm sau khi xác nhận hoặc đổi <code>4.7 kΩ</code> nếu cần ngâm báo kéo dài.</p>

<div class="photo-row">
  <div class="photo-cell">
    <img src="{i3}" alt="Module opto 817" />
    <div class="cap">Hình 3. Module opto cách ly PC817C (302 = 3 kΩ) gắn trên ZENOPCB.VN.</div>
  </div>
  <div class="photo-cell">
    <img src="{i4}" alt="Bẫy jumper sáng giả" />
    <div class="cap">Hình 4. Hiện tượng sáng giả khi mass G chưa được cách ly hoàn toàn.</div>
  </div>
</div>

<h2>4. Quy trình test không cần khói &amp; cơ chế Reset (Latch)</h2>
<div class="photo-row">
  <div class="photo-cell">
    <img src="{i5}" alt="Buồng quang chữ Y" />
    <div class="cap">Hình 5. Buồng quang mê cung chữ Y (2 mắt phát trên, 1 mắt thu dưới).</div>
  </div>
  <div class="photo-cell">
    <img src="{i6}" alt="Test giả lập khói thành công" />
    <div class="cap">Hình 6. LED2 trên bo đen sáng đứng liên tục khi đặt mẩu giấy trắng sạch.</div>
  </div>
</div>

<ul>
  <li><strong>Nên dùng:</strong> Bình xịt test khói chuyên dụng; hơi nước ấm / máy phun sương cách khe <code>15–20 cm</code>; hoặc khi mở nắp đặt hờ <strong>mẩu giấy trắng sạch</strong> ở ngã ba chữ Y (tán xạ ánh sáng, che tối phía trên, đợi <code>6–18 giây</code> = 1–3 nhịp quét).</li>
  <li><strong>Không nên / cấm dùng:</strong> Vật đen che đèn (nguyên lý tán xạ chứ không chắn tia); <strong>khí gas / bật lửa</strong> (gas trong suốt không kích được + nguy cơ cháy nổ); đèn flash iPhone (dễ bão hòa lỗi <code>Fault</code> 2s/lần).</li>
</ul>

<div class="callout warn">
  <strong>Gỡ giấy trắng / hết khói bao lâu thì hết cảnh báo?</strong> — <strong>KHÔNG TỰ HẾT!</strong> Đầu báo tự giữ trạng thái (<em>latch</em>) chuẩn EN 54. Phải <strong>ngắt nguồn <code>24V</code> tại <code>1L+</code> khoảng <code>5–10 giây</code></strong> rồi cấp lại. Nếu tích hợp reset từ xa trên ESP32, dùng 1 relay (tiếp điểm <strong><code>NC</code></strong>) cắt <code>+24V → 1L+</code> trong <code>5–10 giây</code>. Tránh tự động reset lặp vô hạn trong firmware nếu khói vẫn còn.
</div>

<pre>// Gợi ý firmware ESP32 (ZENOPCB.VN)
constexpr int PIN_SMOKE_OPTO  = 21;   // V1 module PC817C (đổi theo chân thực tế)
constexpr int PIN_RESET_RELAY = 22;   // Kích relay NC ngắt +24V cấp 1L+ (tùy chọn)
constexpr unsigned long DEBOUNCE_MS = 1000;

void setup() {{
  pinMode(PIN_SMOKE_OPTO, INPUT_PULLUP); // HIGH = bình thường, LOW = báo cháy
  pinMode(PIN_RESET_RELAY, OUTPUT);
  digitalWrite(PIN_RESET_RELAY, LOW);    // Relay nghỉ -> NC đóng -> cấp 24V
}}</pre>

<h2>5. Phương án dự phòng: Đọc dòng <code>1L+</code> (60 µA → 25 mA) qua PNP</h2>
<p>Dùng khi gặp đầu báo thường 2 dây không có chân <code>4</code> (giữ nguyên module <code>817</code> zin, 3 linh kiện ngoài):</p>
<pre>+24V ──┬──── E [ PNP: S8550 / 2N3906 ] C ────► IN1 (module 817, trở 302)
       │                   │ B
       │                 [1kΩ]
       │                   │
       └───[ R_shunt 100Ω ]┴──► [ R_lim 150Ω (0.5–1W) ] ──► 1L+ (đầu báo khói)
0V (GND) ─────────────────────────────────────────────────► 2L- &amp; G (IN1-)</pre>
<p style="font-size:8.2pt;color:#475569;">Chờ (<code>60 µA</code>): <code>V_shunt = 0.006 V</code> → PNP tắt, đèn <code>817</code> tắt. Báo cháy (<code>25 mA</code>): <code>V_shunt ≈ 2.5 V</code> (đầu báo còn <code>17.8–21.5 V</code>) → PNP dẫn bão hòa, đèn <code>817</code> sáng rực.</p>

<h2>6. Checklist an toàn trước khi đóng nắp &amp; vận hành</h2>
<ul class="checklist">
  <li>Lấy mẩu giấy trắng khỏi buồng quang chữ Y, thổi nhẹ sạch bụi và đậy kín nắp mê cung đen + vỏ trắng.</li>
  <li>Xoắn gọn sợi đồng thừa ở cọc <code>1L+</code> trên đế <code>DHI-TCDZ</code>, siết chặt cả 4 vít.</li>
  <li>Xác nhận <strong>jumper đen trên module <code>817</code> để hở</strong>, đo không thông giữa <code>G (IN1)</code> và <code>G (V1)</code>.</li>
  <li>Kiểm tra ốc kim loại và mặt dưới module <code>817</code> không chạm chân hàn bo đen <code>ZENOPCB.VN</code>.</li>
  <li>Test đủ 3 trạng thái: Chờ (<code>6s/lần</code>, <code>817</code> tắt, <code>HIGH</code>) → Báo cháy (<code>LED2</code> đứng, <code>817</code> sáng, <code>LOW</code>) → Reset (cắt <code>24V</code> <code>5–10s</code>).</li>
</ul>

<div class="callout">
  <strong>Tài liệu gốc đính kèm:</strong> <code>refs/DHI-HY-C134-Datasheet-Rev001.001.pdf</code> · <code>refs/DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf</code> · Ảnh chụp kiểm thử thực tế <code>images/01</code> – <code>06</code>.
</div>

</body>
</html>
"""


def main() -> None:
    html = build_html()
    OUT_HTML.write_text(html, encoding="utf-8")
    weasyprint.HTML(string=html, base_url=str(HERE)).write_pdf(str(OUT_PDF))
    print(f"WROTE {OUT_HTML.name} ({OUT_HTML.stat().st_size} bytes)")
    print(f"WROTE {OUT_PDF.name} ({OUT_PDF.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
