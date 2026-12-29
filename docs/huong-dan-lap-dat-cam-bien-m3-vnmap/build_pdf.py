#!/usr/bin/env python3
"""Render A4 PDF installation manual for Gateway M3 VNMap Sensor Station via WeasyPrint."""
from __future__ import annotations

import base64
from pathlib import Path

import pypdf
import weasyprint

HERE = Path(__file__).resolve().parent
VNMAP_STAR_LOGO = HERE.parent / "hop-quy-tan-thanh-phuong" / "refs" / "vnmap_logo.png"
OUT_HTML = HERE / "_HUONG_DAN_LAP_DAT_CAM_BIEN_M3_VNMAP.html"
OUT_PDF = HERE / "HUONG_DAN_LAP_DAT_CAM_BIEN_M3_VNMAP.pdf"


def data_uri(path: Path, mime: str) -> str:
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def build_html() -> str:
    logo = data_uri(VNMAP_STAR_LOGO, "image/png")
    i0 = data_uri(HERE / "00_so_do_tong_the_tram_m3_vnmap.png", "image/png")
    i1 = data_uri(HERE / "01_quy_tac_3_buoc_test_linked_go_jumper_m3.png", "image/png")
    i2 = data_uri(HERE / "02_tem_dau_bao_khoi_dhi_hy_c134.jpg", "image/jpeg")
    i3 = data_uri(HERE / "03_de_dhi_tcdz_4_coc_dau_day.jpg", "image/jpeg")
    i4 = data_uri(HERE / "04_gateway_m3_vnmap_opto_817_jumper.jpg", "image/jpeg")
    i5 = data_uri(HERE / "05_test_linked_va_bay_jumper_m3_vnmap.jpg", "image/jpeg")
    i6 = data_uri(HERE / "06_buong_quang_chu_y_test_giay_trang.jpg", "image/jpeg")
    i7 = data_uri(HERE / "07_ket_qua_test_bao_khoi_latch.jpg", "image/jpeg")
    i8 = data_uri(HERE / "08_mau_tem_qr_ble_m3_vnmap.png", "image/png")

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<title>Hướng dẫn Lắp đặt &amp; Đấu nối Cảm biến Trạm Gateway M3 — Dự án VNMAP</title>
<style>
  @page {{
    size: A4;
    margin: 11mm 12mm 13mm 12mm;
    @bottom-left {{
      content: "VNMAP × iNut JSC · VNMAP-M3-SENSOR-SOP-2026-12 · Gateway M3 VNMap (Khói · Mưa · Gió · Bụi/Nhiệt/Ẩm)";
      font-family: "DejaVu Sans", sans-serif;
      font-size: 7.2pt;
      color: #64748b;
    }}
    @bottom-right {{
      content: "Trang " counter(page) " / " counter(pages);
      font-family: "DejaVu Sans", sans-serif;
      font-size: 7.2pt;
      color: #64748b;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
    font-size: 8.6pt;
    line-height: 1.44;
    color: #0f172a;
    margin: 0;
  }}
  .hero {{
    background: linear-gradient(135deg, #0b1324 0%, #0f2942 60%, #064e3b 100%);
    color: #f8fafc;
    padding: 10px 14px;
    border-radius: 9px;
    margin-bottom: 7px;
  }}
  .hero-top {{
    display: table;
    width: 100%;
    margin-bottom: 5px;
  }}
  .hero-logo-cell {{
    display: table-cell;
    width: 150px;
    vertical-align: middle;
  }}
  .hero-logo-box {{
    background: #ffffff;
    border-radius: 7px;
    padding: 5px 10px;
    display: inline-block;
  }}
  .hero-logo-box img {{
    height: 30px;
    width: auto;
    display: block;
  }}
  .hero-title-cell {{
    display: table-cell;
    vertical-align: middle;
    padding-left: 12px;
  }}
  .hero .tag {{
    display: inline-block;
    background: #10b981;
    color: #052e16;
    font-size: 7pt;
    font-weight: bold;
    padding: 2px 8px;
    border-radius: 99px;
    letter-spacing: 0.4px;
    margin-bottom: 4px;
  }}
  .hero h1 {{
    font-size: 13pt;
    line-height: 1.25;
    margin: 0 0 3px 0;
  }}
  .hero .sub {{
    font-size: 8pt;
    color: #cbd5e1;
    margin: 0;
  }}
  .meta-grid {{
    display: table;
    width: 100%;
    border-collapse: collapse;
    border-top: 1px solid rgba(148,163,184,0.28);
    padding-top: 6px;
    margin-top: 6px;
    font-size: 7.6pt;
    color: #e2e8f0;
  }}
  .meta-grid td {{
    padding: 2.5px 6px 0 0;
    vertical-align: top;
  }}
  h2 {{
    font-size: 10.4pt;
    color: #0f172a;
    border-bottom: 2px solid #10b981;
    padding-bottom: 2.5px;
    margin: 10px 0 6px 0;
    page-break-after: avoid;
  }}
  h3 {{
    font-size: 9.2pt;
    color: #0f2942;
    margin: 8px 0 4px 0;
    page-break-after: avoid;
  }}
  p {{ margin: 0 0 5px 0; }}
  ul, ol {{ margin: 3px 0 6px 17px; padding: 0; }}
  li {{ margin-bottom: 2.5px; }}
  table.data {{
    width: 100%;
    border-collapse: collapse;
    margin: 5px 0 8px 0;
    font-size: 7.9pt;
    page-break-inside: avoid;
  }}
  table.data th {{
    background: #0f2942;
    color: #fff;
    text-align: left;
    padding: 4px 6px;
    border: 1px solid #0f2942;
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
    border-left: 4px solid #0284c7;
    background: #f0f9ff;
    padding: 6px 9px;
    border-radius: 0 6px 6px 0;
    margin: 5px 0 7px 0;
    font-size: 8pt;
    page-break-inside: avoid;
  }}
  .callout.danger {{
    border-left-color: #dc2626;
    background: #fef2f2;
  }}
  .callout.warn {{
    border-left-color: #d97706;
    background: #fffbeb;
  }}
  .callout.ok {{
    border-left-color: #059669;
    background: #ecfdf5;
  }}
  code {{
    font-family: "Liberation Mono", "DejaVu Sans Mono", monospace;
    font-size: 7.7pt;
    background: #f1f5f9;
    padding: 1px 3.5px;
    border-radius: 3px;
    color: #0f172a;
  }}
  .diagram-box {{
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    background: #0b1324;
    padding: 4px;
    margin: 5px 0 8px 0;
    text-align: center;
    page-break-inside: avoid;
  }}
  .diagram-box img {{
    width: 100%;
    max-height: 350px;
    object-fit: contain;
    height: auto;
    display: block;
    margin: 0 auto;
    border-radius: 5px;
  }}
  .diagram-cap {{
    font-size: 7.4pt;
    color: #475569;
    text-align: center;
    margin: -4px 0 8px 0;
  }}
  .photo-row {{
    display: table;
    width: 100%;
    border-spacing: 7px 0;
    margin: 4px -7px 7px -7px;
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
    height: 158px;
    width: auto;
    object-fit: contain;
    border-radius: 4px;
    background: #fff;
    display: block;
    margin: 0 auto 4px auto;
  }}
  .photo-cell.tall img {{
    height: 198px;
  }}
  .photo-cell .cap {{
    font-size: 7.3pt;
    color: #334155;
    line-height: 1.32;
  }}
  .single-photo {{
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 5px;
    margin: 5px 0 8px 0;
    text-align: center;
    page-break-inside: avoid;
  }}
  .single-photo img {{
    width: 100%;
    max-height: 185px;
    object-fit: contain;
    border-radius: 4px;
    display: block;
    margin: 0 auto 4px auto;
  }}
  .single-photo .cap {{
    font-size: 7.4pt;
    color: #334155;
  }}
  .badge {{
    display: inline-block;
    padding: 1px 6px;
    border-radius: 99px;
    font-size: 7.2pt;
    font-weight: bold;
  }}
  .b-red {{ background: #fee2e2; color: #991b1b; }}
  .b-green {{ background: #d1fae5; color: #065f46; }}
  .b-blue {{ background: #dbeafe; color: #1e40af; }}
  .b-amber {{ background: #fef3c7; color: #92400e; }}
  .checklist li {{
    list-style: none;
    margin-left: -14px;
  }}
  .checklist li::before {{
    content: "☐  ";
    font-weight: bold;
    color: #0f2942;
  }}
  .page-break {{ page-break-before: always; }}
</style>
</head>
<body>

<div class="hero">
  <div class="hero-top">
    <div class="hero-logo-cell">
      <div class="hero-logo-box"><img src="{logo}" alt="VNMAP.AI Logo" /></div>
    </div>
    <div class="hero-title-cell">
      <div class="tag">VNMAP × INUT JSC · TÀI LIỆU LẮP ĐẶT &amp; NGHIỆM THU HIỆN TRƯỜNG</div>
      <h1>Hướng dẫn Lắp đặt, Đấu nối &amp; Kiểm định Hệ thống Cảm biến<br/>Trạm Gateway M3 — Dự án VNMAP</h1>
      <p class="sub">Trọn bộ 4 cảm biến: Khói Dahua DHI-HY-C134 (Opto PC817C → DI39) · Bụi/Nhiệt/Ẩm (ID 1) · Mưa gáo lật (ID 2) · Gió 3 cốc (ID 3) · Cài Wi-Fi BLE trên App SECOHOME.</p>
    </div>
  </div>
  <table class="meta-grid">
    <tr>
      <td><strong>Mã tài liệu:</strong> VNMAP-M3-SENSOR-SOP-2026-12 (V2.0)</td>
      <td><strong>Ngày ban hành:</strong> 29/12/2026</td>
    </tr>
    <tr>
      <td><strong>Gateway:</strong> M3 VNMap (Bản độ RS-485 Wi-Fi + Opto 817)</td>
      <td><strong>Nguồn chuẩn trạm:</strong> 24V DC ổn áp ≥ 2A</td>
    </tr>
    <tr>
      <td><strong>Bus RS-485:</strong> 4800 bps · 8N1 (ID 1 · ID 2 · ID 3)</td>
      <td><strong>Ứng dụng:</strong> App SECOHOME (app.secohome.vn · 11 thẻ)</td>
    </tr>
  </table>
</div>

<div class="callout danger">
  <strong>⚠ QUY TẮC SỐNG CÒN TRÊN M3 BẢN ĐỘ VNMAP (MẠCH BÁO KHÓI):</strong>
  <ol style="margin-bottom:0;">
    <li><strong>Bước 1 — Test Linked trước:</strong> Để <strong>cắm nắp jumper đen</strong> trên kênh 1 module opto <code>817</code> gắn trên M3 → đèn đỏ <code>817</code> sáng ngay → kiểm tra trên <strong>App SECOHOME</strong> thấy thẻ <code>Báo khói / Báo cháy (DI39)</code> đổi trạng thái (xác nhận ăn link).</li>
    <li><strong>Bước 2 — BẮT BUỘC GỠ HỞ JUMPER ĐEN TRÊN M3 RA:</strong> Rút hẳn nắp jumper đen khỏi bo M3 bản độ để cách ly mass <code>G</code> phía <code>24V</code> và ESP32 → đèn đỏ <code>817</code> <strong>tắt hẳn</strong> khi đầu báo chờ (chớp <code>6s/lần</code>), App về <code>Bình thường</code>. <strong>Quên gỡ jumper = báo cháy giả 24/7!</strong></li>
    <li><strong>Bước 3 — Test khói &amp; Reset Latch:</strong> Sau khi kích báo cháy, đầu báo tự giữ (<em>latch</em>) chuẩn EN 54 — bắt buộc <strong>cắt nguồn <code>+24V</code> ở <code>1L+</code> trong <code>5–10 giây</code></strong> rồi cấp lại để reset.</li>
  </ol>
</div>

<h2>1. Sơ đồ đấu nối tổng thể trạm Gateway M3 VNMap</h2>
<div class="diagram-box">
  <img src="{i0}" alt="Sơ đồ đấu nối tổng thể trạm Gateway M3 VNMap" />
</div>
<div class="diagram-cap">Hình 1. Sơ đồ đấu nối tổng thể nguồn 24V DC, nhánh báo khói cách ly Opto PC817C → DI39 và bus RS-485 4800 8N1 (Slave ID 1, 2, 3).</div>

<table class="data">
  <thead>
    <tr>
      <th style="width:14%;">Slave / Kênh</th>
      <th style="width:27%;">Thiết bị cảm biến</th>
      <th style="width:23%;">Giao tiếp &amp; Chuẩn</th>
      <th style="width:12%;">Nguồn cấp</th>
      <th style="width:24%;">Thẻ trên App SECOHOME</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><span class="badge b-red">Ảo #200</span></td>
      <td>Báo khói quang <strong>Dahua DHI-HY-C134</strong> (đế <code>DHI-TCDZ</code>)</td>
      <td>Opto <code>PC817C</code> → chân <code>DI39</code> (<code>Reg 1</code>)</td>
      <td><code>24V DC</code><br/>(16–28V)</td>
      <td><code>ID 0</code>: Báo khói / Báo cháy (DI39)</td>
    </tr>
    <tr>
      <td><span class="badge b-blue">ID 1</span></td>
      <td>Bụi / Nhiệt / Ẩm <strong>TT-PM/PMWS-N01</strong></td>
      <td>RS-485 · <code>4800 8N1</code> · FC03 <code>Reg 0..4</code></td>
      <td><code>24V DC</code><br/>(10–30V)</td>
      <td><code>ID 1–5</code>: Độ ẩm, Nhiệt độ (INT16), PM2.5, PM10, PM1.0</td>
    </tr>
    <tr>
      <td><span class="badge b-blue">ID 2</span></td>
      <td>Đo lượng mưa <strong>EPCB ES-RAINF-01</strong></td>
      <td>RS-485 · <code>4800 8N1</code> · FC03 <code>Reg 0..1</code></td>
      <td><code>24V DC</code><br/>(10–30V)</td>
      <td><code>ID 6–7</code>: Lượng mưa (mm), Lật gáo · <code>ID 10</code>: Nút Reset (<code>0x5A</code>)</td>
    </tr>
    <tr>
      <td><span class="badge b-green">ID 3</span></td>
      <td>Đo tốc độ gió <strong>EPCB ES-WS-02</strong></td>
      <td>RS-485 · <code>4800 8N1</code> · FC03 <code>Reg 0..1</code></td>
      <td><code>24V DC</code><br/>(10–30V)</td>
      <td><code>ID 8–9</code>: Tốc độ gió (m/s), Cấp Beaufort</td>
    </tr>
  </tbody>
</table>

<div class="page-break"></div>

<h2>2. Phần A — Lắp đặt, Test Linked &amp; Nghiệm thu Mạch Báo khói (DHI-HY-C134)</h2>

<p><strong>Đầu báo khói Dahua <code>DHI-HY-C134</code></strong> (không có hậu tố <code>-RE</code>) <strong>KHÔNG có tiếp điểm relay khô NO/NC</strong> và <strong>KHÔNG có PNP</strong>. Điện áp hoạt động <code>16–28V DC</code> (danh định <strong>24V DC</strong>), dòng chờ <code>≤ 60 µA</code>, dòng báo cháy <code>≤ 25 mA</code>, chuẩn <code>EN 54-7:2018</code>. Trạng thái đèn <code>LED2</code>: <strong>chớp 6s/lần</strong> = Chờ · <strong>sáng đứng</strong> = Báo cháy (tự giữ) · <strong>chớp 2s/lần</strong> = Lỗi.</p>

<table class="data">
  <thead>
    <tr>
      <th style="width:9%;">Cọc</th>
      <th style="width:15%;">Màu dây mẫu</th>
      <th style="width:36%;">Chức năng (Manual V1.0.3 — Fig. 3-2)</th>
      <th style="width:40%;">Đấu nối về tủ / Gateway M3 VNMap</th>
    </tr>
  </thead>
  <tbody>
    <tr><td><strong><code>1L+</code></strong></td><td>Đỏ dày</td><td>Nguồn <code>+24V DC</code> vào đầu báo (thông <code>~0Ω</code> với chân <code>3</code>)</td><td>Cầu đấu <code>+24V DC</code> (nên qua tiếp điểm <code>NC</code> nút/relay Reset)</td></tr>
    <tr><td><strong><code>2L-</code></strong></td><td>Đen dày</td><td>Nguồn <code>0V / GND</code> vào đầu báo (hở <code>OL</code> với chân <code>4</code>)</td><td>Cầu đấu <code>0V / GND</code></td></tr>
    <tr><td><strong><code>3</code></strong></td><td>Cam mảnh</td><td><code>+24V DC</code> đi ra (cực dương đèn báo phụ)</td><td>Cọc <strong><code>IN1 (+)</code></strong> của module opto <code>817</code> trên bo M3</td></tr>
    <tr><td><strong><code>4</code></strong></td><td>Xanh lá mảnh</td><td>Ngõ <strong>NPN kéo mass</strong> (hở lúc chờ, kéo <code>2L-</code> khi báo cháy)</td><td>Cọc <strong><code>G (IN1-)</code></strong> của module opto <code>817</code> trên bo M3</td></tr>
  </tbody>
</table>

<div class="photo-row">
  <div class="photo-cell">
    <img src="{i2}" alt="Tem đầu báo DHI-HY-C134" />
    <div class="cap">Hình 2. Tem gốc đầu báo khói quang Dahua DHI-HY-C134 (24V DC, EN 54-7:2018).</div>
  </div>
  <div class="photo-cell">
    <img src="{i3}" alt="Đế DHI-TCDZ đấu 4 dây" />
    <div class="cap">Hình 3. Đấu đúng 4 cọc trên đế DHI-TCDZ: 1L+(+24V), 2L-(0V), 3(Cam → IN1), 4(Xanh → G).</div>
  </div>
</div>

<div class="photo-row">
  <div class="photo-cell tall">
    <img src="{i4}" alt="Gateway M3 bản độ VNMap" />
    <div class="cap">Hình 4. Gateway M3 bản độ VNMap: vị trí module Opto PC817C (302 = 3 kΩ), chân DI39 và <strong>Jumper đen bắt buộc gỡ hở</strong> sau khi Test Linked.</div>
  </div>
  <div class="photo-cell tall">
    <img src="{i5}" alt="Test Linked và bẫy Jumper sáng giả" />
    <div class="cap">Hình 5. Toàn cảnh Test Linked: đèn đỏ 817 sáng khi còn jumper (xác nhận App ăn DI39), kèm vị trí cọc Nguồn 24V và cọc RS-485 (Vàng A+ / Xanh B-).</div>
  </div>
</div>

<div class="page-break"></div>

<h3>Quy tắc 3 bước bắt buộc kiểm định mạch báo khói trên M3 bản độ VNMap</h3>
<div class="diagram-box">
  <img src="{i1}" alt="Quy tắc 3 bước mạch khói M3 VNMap" />
</div>
<div class="diagram-cap">Hình 6. Quy trình bắt buộc: (1) Test Linked cắm jumper → (2) Gỡ hở jumper đen trên M3 bản độ → (3) Test khói &amp; Reset chốt tự giữ (5–10s).</div>

<h3>Test không cần lửa &amp; Reset chốt tự giữ (Latch)</h3>
<div class="photo-row">
  <div class="photo-cell">
    <img src="{i6}" alt="Buồng quang chữ Y" />
    <div class="cap">Hình 7. Đặt hờ mẩu giấy trắng sạch tại giao điểm buồng quang chữ Y (che tối 6–18s) hoặc dùng bình xịt test khói chuyên dụng.</div>
  </div>
  <div class="photo-cell">
    <img src="{i7}" alt="Kết quả test báo khói" />
    <div class="cap">Hình 8. Đạt nghiệm thu: LED2 đầu báo sáng đứng (latch) + đèn đỏ 817 trên M3 sáng rực + App nhảy BÁO KHÓI / CHÁY.</div>
  </div>
</div>

<table class="data">
  <thead>
    <tr>
      <th>Trạng thái kiểm thử</th>
      <th>Nắp Jumper trên M3</th>
      <th>Đèn <code>LED2</code> đầu báo</th>
      <th>Đèn đỏ <code>817</code></th>
      <th>Hiển thị App SECOHOME (<code>DI39</code>)</th>
    </tr>
  </thead>
  <tbody>
    <tr><td>Bước 1 — Test Linked</td><td><span class="badge b-amber">Đang cắm</span></td><td>Chớp <code>6s/lần</code></td><td><strong>SÁNG</strong></td><td>Đổi trạng thái (khẳng định thông tuyến)</td></tr>
    <tr><td>Bước 2 — Chờ vận hành</td><td><span class="badge b-green">ĐÃ GỠ HỞ</span></td><td>Chớp <code>6s/lần</code></td><td><strong>TẮT HẲN</strong></td><td><span class="badge b-green">Bình thường</span></td></tr>
    <tr><td>Bước 3 — Test có khói</td><td><span class="badge b-green">ĐÃ GỠ HỞ</span></td><td><strong>SÁNG ĐỨNG</strong></td><td><strong>SÁNG RỰC</strong></td><td><span class="badge b-red">BÁO KHÓI / CHÁY</span> (tự giữ)</td></tr>
    <tr><td>Sau Reset (cắt <code>1L+</code> 5–10s)</td><td><span class="badge b-green">ĐÃ GỠ HỞ</span></td><td>Chớp <code>6s/lần</code></td><td><strong>TẮT HẲN</strong></td><td><span class="badge b-green">Bình thường</span></td></tr>
  </tbody>
</table>

<div class="page-break"></div>

<h2>3. Phần B — Lắp đặt &amp; Đấu nối 3 Cảm biến RS-485 (4800 bps · 8N1)</h2>

<div class="callout warn">
  <strong>Quy tắc bắt buộc trước khi đấu chung bus RS-485:</strong> Cảm biến xuất xưởng từ hãng thường mặc định cùng địa chỉ <code>Slave ID = 1</code>. Phải xác nhận / cài đúng <strong><code>ID 1</code> (Bụi/Nhiệt/Ẩm)</strong>, <strong><code>ID 2</code> (Mưa)</strong>, <strong><code>ID 3</code> (Gió)</strong> và tốc độ <strong><code>4800 8N1</code></strong> cho từng con <em>riêng lẻ</em> rồi mới đấu song song chung vào cọc <code>A+</code> (giữa) và <code>B-</code> (phải) trên khối xanh 3 chân của Gateway M3.
</div>

<table class="data">
  <thead>
    <tr>
      <th style="width:19%;">Cảm biến (ID)</th>
      <th style="width:12%;">+24V DC</th>
      <th style="width:12%;">0V / GND</th>
      <th style="width:13%;">RS-485 A+</th>
      <th style="width:14%;">RS-485 B-</th>
      <th style="width:30%;">Thanh ghi &amp; Lưu ý lắp đặt cơ khí</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><strong>TT-PM/PMWS-N01</strong><br/><span class="badge b-blue">Slave ID 1</span></td>
      <td>Đỏ / Nâu</td>
      <td>Đen / Xanh dương</td>
      <td>Vàng / Xanh lá</td>
      <td>Trắng / Xanh dương</td>
      <td><code>Reg 0</code> Ẩm (<code>÷10</code>), <code>Reg 1</code> Nhiệt (<strong>INT16</strong> <code>÷10</code>), <code>Reg 2..4</code> PM2.5/10/1.0. Lắp hộp louver che nắng mưa, miệng hút hướng xuống, chờ 15–30s quạt laser ổn định.</td>
    </tr>
    <tr>
      <td><strong>EPCB ES-RAINF-01</strong><br/><span class="badge b-blue">Slave ID 2</span></td>
      <td><strong>Nâu</strong></td>
      <td><strong>Đen</strong></td>
      <td><strong>Vàng</strong></td>
      <td><strong>Xanh dương</strong></td>
      <td><code>Reg 0</code> Mưa tích lũy (<code>÷10</code> mm), <code>Reg 1</code> Lật gáo. Lắp thoáng trời 100%, <strong>chỉnh bọt thủy cân bằng chính giữa</strong>, tháo chốt vận chuyển. Test rót nước → bấm nút <strong><code>Reset bộ đếm mưa</code></strong> (<code>FC06</code>, <code>0x5A = 90</code>) về <code>0.0 mm</code>.</td>
    </tr>
    <tr>
      <td><strong>EPCB ES-WS-02</strong><br/><span class="badge b-green">Slave ID 3</span></td>
      <td><strong>Đỏ</strong></td>
      <td><strong>Đen</strong></td>
      <td><strong>Vàng</strong></td>
      <td><strong>Xanh lá</strong></td>
      <td><code>Reg 0</code> Tốc gió (<code>÷10</code> m/s), <code>Reg 1</code> Cấp Beaufort. Lắp trên cột thoáng gió, trục quay thẳng đứng, quay nhẹ kiểm tra trơn tru và số nhảy trên App.</td>
    </tr>
  </tbody>
</table>

<p style="font-size:7.8pt;color:#475569;"><em>Mẹo hiện trường:</em> Luôn kiểm tra lại tem màu dây trên vỏ từng lô cảm biến trước khi đấu nguồn. Nếu đấu đúng nguồn 24V và đúng ID nhưng vẫn báo <code>Timeout</code>, thử đảo chéo 2 dây <code>A+</code> và <code>B-</code> (không gây cháy hỏng cổng RS-485).</p>

<h2>4. Phần C — Cài Wi-Fi BLE bằng Tem QR 40×30mm &amp; Nghiệm thu 11 thẻ</h2>

<div class="single-photo">
  <img src="{i8}" alt="Mẫu tem xuất xưởng 40x30mm Gateway M3 VNMap" />
  <div class="cap">Hình 9. Mẫu tem 40×30mm dán trên hộp Gateway M3 VNMap: quét mã QR (secohome://ble-wifi) bằng App SECOHOME để tự động dò BLE và điền sẵn PIN 6 số.</div>
</div>

<ol>
  <li>Bật <strong>Bluetooth + GPS</strong> trên điện thoại, mở <strong>App SECOHOME</strong> (<code>app.secohome.vn</code>) → chọn biểu tượng <strong>Quét mã QR</strong> ngay tại Trang chủ và quét mã QR trên tem <code>40×30mm</code> của hộp M3.</li>
  <li>App tự dò sóng <code>IoTPro_M3_XXXXXX_XXX</code>, tự xác thực <strong>PIN 6 số</strong> → chọn Wi-Fi tại công trình, nhập mật khẩu và bấm <strong>Lưu</strong>.</li>
  <li>Nếu cần cài khi thiết bị đang offline / mờ tem: nhấn nút chip màu vàng <strong><code>PIN XXXXXX</code></strong> ngay trên thẻ thiết bị offline trong App SECOHOME để chép nhanh PIN 6 số hoặc gửi link cài nhanh BLE.</li>
  <li>Đợi 10–15 giây để M3 lên Online, kiểm tra đủ <strong>11/11 thẻ dashboard</strong> (<code>ID 0</code> Báo khói DI39 · <code>ID 1–5</code> Bụi/Nhiệt/Ẩm · <code>ID 6–7</code> Mưa · <code>ID 8–9</code> Gió · <code>ID 10</code> Nút <code>Reset bộ đếm mưa</code>).</li>
</ol>

<div class="page-break"></div>

<h2>5. Phần D — Bảng xử lý nhanh 6 lỗi thường gặp ngoài công trình</h2>
<table class="data">
  <thead>
    <tr>
      <th style="width:6%;">#</th>
      <th style="width:27%;">Triệu chứng thực tế</th>
      <th style="width:30%;">Nguyên nhân gốc</th>
      <th style="width:37%;">Cách xử lý dứt điểm</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><strong>1</strong></td>
      <td>Đầu báo chờ (chớp <code>6s/lần</code>) nhưng <strong>đèn đỏ 817 sáng liên tục</strong>, App báo cháy giả 24/7</td>
      <td><strong>Quên gỡ nắp jumper đen</strong> trên module opto <code>817</code> của M3 bản độ VNMap</td>
      <td>Rút hẳn nắp jumper đen trên bo M3 ra; đo kiểm <code>G (IN1-)</code> cách ly hoàn toàn với <code>GND</code> của M3</td>
    </tr>
    <tr>
      <td><strong>2</strong></td>
      <td>Hết khói / rút giấy nhưng <code>LED2</code> vẫn sáng đứng, App vẫn báo cháy</td>
      <td>Chốt tự giữ (<em>latch</em>) chuẩn <code>EN 54-7</code> của <code>DHI-HY-C134</code></td>
      <td>Ngắt nguồn <code>+24V</code> tại chân <code>1L+</code> trong <strong><code>5–10 giây</code></strong> rồi cấp lại</td>
    </tr>
    <tr>
      <td><strong>3</strong></td>
      <td>Đấu 1 cảm biến RS-485 chạy tốt, ghép con 2–3 vào thì <strong>cả bus Timeout</strong></td>
      <td>Hai cảm biến <strong>trùng Slave ID = 1</strong> hoặc 1 cảm biến đấu ngược <code>A+/B-</code></td>
      <td>Tách từng con kiểm tra riêng, đặt chuẩn <code>ID 1</code> (PM), <code>ID 2</code> (Mưa), <code>ID 3</code> (Gió) rồi ghép lại</td>
    </tr>
    <tr>
      <td><strong>4</strong></td>
      <td>Cả 3 cảm biến RS-485 đều Timeout, chỉ thẻ Khói <code>DI39</code> sống</td>
      <td>Ngược <code>A+/B-</code> tại cọc 3 chân M3, mất nguồn 24V cảm biến, hoặc sai baud <code>9600</code></td>
      <td>Đo nguồn <code>24V DC</code> tại cảm biến; đảo thử <code>A+ ↔ B-</code>; kiểm tra baud <code>4800 8N1</code></td>
    </tr>
    <tr>
      <td><strong>5</strong></td>
      <td>Bấm nút <code>Reset bộ đếm mưa</code> nhưng lượng mưa không về <code>0.0 mm</code></td>
      <td>Cảm biến mưa đang để nhầm <code>Slave ID 3</code> hoặc đứt dây RS-485</td>
      <td>Xác nhận <code>ES-RAINF-01</code> đúng <code>Slave ID = 2</code> và đang đọc sống rồi bấm Reset lại</td>
    </tr>
    <tr>
      <td><strong>6</strong></td>
      <td>Quét QR tem <code>40×30mm</code> không tìm thấy sóng BLE M3</td>
      <td>Chưa cấp nguồn M3, chưa bật Bluetooth/GPS hoặc đứng quá xa (<code>&gt; 5 m</code>)</td>
      <td>Kiểm tra đèn xanh nguồn M3, bật Bluetooth + GPS, đứng cách hộp M3 <code>&lt; 3 m</code> và quét lại</td>
    </tr>
  </tbody>
</table>

<h2>6. Checklist nghiệm thu &amp; bàn giao trạm Gateway M3 VNMap</h2>
<ul class="checklist">
  <li><strong>Nguồn tổng 24V DC:</strong> Đo điện áp ổn định <code>23.5–24.5V DC</code>, cầu đấu <code>+24V / 0V</code> siết chặt, không chạm vỏ.</li>
  <li><strong>Đế đầu báo khói <code>DHI-TCDZ</code>:</strong> Đấu đủ 4 dây (<code>1L+</code>, <code>2L-</code>, <code>3</code>, <code>4</code>), xoắn gọn sợi đồng thừa, siết chặt vít.</li>
  <li><strong>Bước 1 — Test Linked:</strong> Đã cắm jumper kiểm chứng đèn đỏ <code>817</code> sáng và App SECOHOME ăn tín hiệu <code>DI39</code>.</li>
  <li><strong>Bước 2 — ĐÃ GỠ JUMPER TRÊN M3:</strong> Xác nhận bằng mắt nắp jumper đen trên module <code>817</code> bo M3 <strong>đã rút bỏ hoàn toàn</strong>, đèn đỏ <code>817</code> tắt hẳn khi chờ.</li>
  <li><strong>Bước 3 — Test khói &amp; Reset:</strong> Đã test báo khói đạt, rút sạch giấy test (nếu dùng), đóng kín nắp mê cung đen + vỏ trắng, đã cắt nguồn <code>1L+</code> 5–10s reset về chớp <code>6s/lần</code> và App xanh <code>Bình thường</code>.</li>
  <li><strong>Bus RS-485 (<code>4800 8N1</code>):</strong> Đúng 3 địa chỉ <code>ID 1</code> (PM/Nhiệt/Ẩm), <code>ID 2</code> (Mưa), <code>ID 3</code> (Gió); chống nước đầu nối ngoài trời bằng băng keo tự dính / hộp IP65.</li>
  <li><strong>Cơ khí mưa &amp; gió:</strong> Bọt thủy cảm biến mưa <code>ES-RAINF-01</code> cân bằng chính giữa, đã bấm <code>Reset bộ đếm mưa</code> về <code>0.0 mm</code>; cánh gió <code>ES-WS-02</code> thẳng đứng quay nhẹ.</li>
  <li><strong>Wi-Fi &amp; 11 thẻ App SECOHOME:</strong> Thiết bị Online ổn định trên <code>app.secohome.vn</code>, đọc đủ <code>11/11</code> thẻ (không Timeout).</li>
  <li><strong>Tem &amp; An toàn tủ:</strong> Ốc kim loại không cấn chạm mạch; tem <code>40×30mm</code> (Mã M3 + BLE Key + QR) dán phẳng rõ nét.</li>
</ul>

<div class="callout ok">
  <strong>Tài liệu gốc hãng đính kèm trong thư mục KSP Drive:</strong>
  <code>ref_01_DHI-HY-C134-Datasheet-Rev001.001.pdf</code> (Datasheet Dahua) · <code>ref_02_DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf</code> (Manual V1.0.3 — Modify wiring).
</div>

</body>
</html>
"""


def main() -> None:
    html = build_html()
    weasyprint.HTML(string=html, base_url=str(HERE)).write_pdf(str(OUT_PDF))

    reader = pypdf.PdfReader(str(OUT_PDF))
    text_all = "\n".join(p.extract_text() or "" for p in reader.pages)
    # Hard safety check: zero ZENOPCB or internal ops leaks!
    lower = text_all.lower()
    for forbidden in ("zenopcb", "ansible", "77.88.", "/home/ksp", "inut-crm.token"):
        if forbidden in lower:
            raise SystemExit(f"FORBIDDEN STRING FOUND IN PDF: {forbidden}")
    print(f"WROTE {OUT_PDF.name} | size={OUT_PDF.stat().st_size} bytes | pages={len(reader.pages)} | leak_check=PASS")


if __name__ == "__main__":
    main()
