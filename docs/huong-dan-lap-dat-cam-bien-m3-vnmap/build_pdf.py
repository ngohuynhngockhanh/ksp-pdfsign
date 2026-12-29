#!/usr/bin/env python3
"""Render A4 PDF installation manual (V3.0) for Gateway M3 VNMap Sensor Station via WeasyPrint."""
from __future__ import annotations

import base64
from pathlib import Path

import pypdf
import weasyprint

HERE = Path(__file__).resolve().parent
VNMAP_STAR_LOGO = HERE.parent / "hop-quy-tan-thanh-phuong" / "refs" / "vnmap_logo.png"
OUT_PDF = HERE / "HUONG_DAN_LAP_DAT_CAM_BIEN_M3_VNMAP.pdf"


def data_uri(path: Path, mime: str) -> str:
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def build_html() -> str:
    logo = data_uri(VNMAP_STAR_LOGO, "image/png")
    i0 = data_uri(HERE / "00_so_do_loai_1_43_tram_khoi_bui_m3_vnmap.png", "image/png")
    i1 = data_uri(HERE / "01_so_do_loai_2_3_tram_full_mua_gio_m3_vnmap.png", "image/png")
    i2 = data_uri(HERE / "02_quy_tac_den_mau_test_linked_go_jumper_m3.png", "image/png")
    i3 = data_uri(HERE / "03_tem_dau_bao_khoi_dhi_hy_c134.jpg", "image/jpeg")
    i4 = data_uri(HERE / "04_de_dhi_tcdz_4_coc_dau_day.jpg", "image/jpeg")
    i5 = data_uri(HERE / "05_gateway_m3_vnmap_opto_817_jumper.jpg", "image/jpeg")
    i6 = data_uri(HERE / "06_test_linked_va_bay_jumper_m3_vnmap.jpg", "image/jpeg")
    i7 = data_uri(HERE / "07_buong_quang_chu_y_test_giay_trang.jpg", "image/jpeg")
    i8 = data_uri(HERE / "08_ket_qua_test_bao_khoi_latch.jpg", "image/jpeg")
    i9 = data_uri(HERE / "09_mau_tem_qr_ble_m3_vnmap.png", "image/png")

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<title>Hướng dẫn Lắp đặt &amp; Đấu nối Cảm biến Trạm Gateway M3 — Dự án VNMAP (V3.0)</title>
<style>
  @page {{
    size: A4;
    margin: 10mm 11mm 12mm 11mm;
    @bottom-left {{
      content: "VNMAP × iNut JSC · VNMAP-M3-SENSOR-SOP-2026-12 (V3.0) · 43 Trạm Tiêu chuẩn & 03 Trạm Full";
      font-family: "DejaVu Sans", sans-serif;
      font-size: 7.1pt;
      color: #64748b;
    }}
    @bottom-right {{
      content: "Trang " counter(page) " / " counter(pages);
      font-family: "DejaVu Sans", sans-serif;
      font-size: 7.1pt;
      color: #64748b;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
    font-size: 8.4pt;
    line-height: 1.42;
    color: #0f172a;
    margin: 0;
  }}
  .hero {{
    background: linear-gradient(135deg, #0b1324 0%, #0f2942 58%, #064e3b 100%);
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
    width: 148px;
    vertical-align: middle;
  }}
  .hero-logo-box {{
    background: #ffffff;
    border-radius: 7px;
    padding: 4px 9px;
    display: inline-block;
  }}
  .hero-logo-box img {{
    height: 29px;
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
    font-size: 6.9pt;
    font-weight: bold;
    padding: 2px 8px;
    border-radius: 99px;
    letter-spacing: 0.35px;
    margin-bottom: 3px;
  }}
  .hero h1 {{
    font-size: 12.6pt;
    line-height: 1.24;
    margin: 0 0 3px 0;
  }}
  .hero .sub {{
    font-size: 7.8pt;
    color: #cbd5e1;
    margin: 0;
  }}
  .meta-grid {{
    display: table;
    width: 100%;
    border-collapse: collapse;
    border-top: 1px solid rgba(148,163,184,0.28);
    padding-top: 5px;
    margin-top: 5px;
    font-size: 7.5pt;
    color: #e2e8f0;
  }}
  .meta-grid td {{
    padding: 2px 6px 0 0;
    vertical-align: top;
  }}
  h2 {{
    font-size: 10.2pt;
    color: #0f172a;
    border-bottom: 2px solid #10b981;
    padding-bottom: 2px;
    margin: 9px 0 5px 0;
    page-break-after: avoid;
  }}
  h3 {{
    font-size: 9pt;
    color: #0f2942;
    margin: 7px 0 3.5px 0;
    page-break-after: avoid;
  }}
  p {{ margin: 0 0 4.5px 0; }}
  ul, ol {{ margin: 3px 0 5px 17px; padding: 0; }}
  li {{ margin-bottom: 2.2px; }}
  .wire-bar {{
    display: table;
    width: 100%;
    border-spacing: 5px 0;
    margin: 4px -5px 6px -5px;
    page-break-inside: avoid;
  }}
  .wire-chip {{
    display: table-cell;
    width: 25%;
    padding: 5px 6px;
    border-radius: 6px;
    text-align: center;
    font-size: 7.8pt;
    font-weight: bold;
    border: 1.4px solid transparent;
  }}
  .w-red {{ background: #fef2f2; color: #991b1b; border-color: #ef4444; }}
  .w-blk {{ background: #f1f5f9; color: #0f172a; border-color: #475569; }}
  .w-yel {{ background: #fefce8; color: #854d0e; border-color: #eab308; }}
  .w-blu {{ background: #eff6ff; color: #1e40af; border-color: #2563eb; }}
  table.data {{
    width: 100%;
    border-collapse: collapse;
    margin: 4px 0 7px 0;
    font-size: 7.8pt;
    page-break-inside: avoid;
  }}
  table.data th {{
    background: #0f2942;
    color: #fff;
    text-align: left;
    padding: 3.5px 5.5px;
    border: 1px solid #0f2942;
  }}
  table.data th code {{
    background: rgba(255,255,255,0.16);
    color: #fff;
  }}
  table.data td {{
    padding: 3.2px 5.5px;
    border: 1px solid #cbd5e1;
    vertical-align: top;
  }}
  table.data tr:nth-child(even) td {{
    background: #f8fafc;
  }}
  .callout {{
    border-left: 4px solid #0284c7;
    background: #f0f9ff;
    padding: 5.5px 8.5px;
    border-radius: 0 6px 6px 0;
    margin: 4.5px 0 6.5px 0;
    font-size: 7.9pt;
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
    font-size: 7.5pt;
    background: #f1f5f9;
    padding: 1px 3px;
    border-radius: 3px;
    color: #0f172a;
  }}
  .diagram-box {{
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    background: #0b1324;
    padding: 3.5px;
    margin: 4px 0 6px 0;
    text-align: center;
    page-break-inside: avoid;
  }}
  .diagram-box img {{
    width: 100%;
    height: auto;
    display: block;
    margin: 0 auto;
    border-radius: 5px;
  }}
  .diagram-cap {{
    font-size: 7.2pt;
    color: #475569;
    text-align: center;
    margin: -3px 0 7px 0;
  }}
  .photo-row {{
    display: table;
    width: 100%;
    border-spacing: 6px 0;
    margin: 3.5px -6px 6px -6px;
    page-break-inside: avoid;
  }}
  .photo-cell {{
    display: table-cell;
    width: 50%;
    vertical-align: top;
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 4.5px;
    text-align: center;
  }}
  .photo-cell img {{
    max-width: 100%;
    height: 154px;
    width: auto;
    object-fit: contain;
    border-radius: 4px;
    background: #fff;
    display: block;
    margin: 0 auto 3.5px auto;
  }}
  .photo-cell.tall img {{
    height: 196px;
  }}
  .photo-cell .cap {{
    font-size: 7.2pt;
    color: #334155;
    line-height: 1.3;
  }}
  .single-photo {{
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 4.5px;
    margin: 4px 0 6px 0;
    text-align: center;
    page-break-inside: avoid;
  }}
  .single-photo img {{
    width: 100%;
    max-height: 175px;
    object-fit: contain;
    border-radius: 4px;
    display: block;
    margin: 0 auto 3.5px auto;
  }}
  .single-photo .cap {{
    font-size: 7.2pt;
    color: #334155;
  }}
  .badge {{
    display: inline-block;
    padding: 1px 6px;
    border-radius: 99px;
    font-size: 7pt;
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

<!-- ==================== PAGE 1: RULES + STATION TYPE 1 (43 SITES) ==================== -->
<div class="hero">
  <div class="hero-top">
    <div class="hero-logo-cell">
      <div class="hero-logo-box"><img src="{logo}" alt="VNMAP.AI Logo" /></div>
    </div>
    <div class="hero-title-cell">
      <div class="tag">VNMAP × INUT JSC · CẨM NANG LẮP ĐẶT &amp; NGHIỆM THU 46 TRẠM (V3.0)</div>
      <h1>Hướng dẫn Lắp đặt &amp; Đấu nối Cảm biến Trạm Gateway M3 — VNMAP</h1>
      <p class="sub">Chia rõ 2 loại trạm (<strong>43 trạm Tiêu chuẩn</strong>: Khói + Bụi/Nhiệt/Ẩm · <strong>03 trạm Full</strong>: thêm Mưa &amp; Gió) · Chuẩn 4 màu dây · Quy tắc Đèn màu &amp; Gỡ Jumper.</p>
    </div>
  </div>
  <table class="meta-grid">
    <tr>
      <td><strong>Mã tài liệu:</strong> VNMAP-M3-SENSOR-SOP-2026-12 (V3.0 · 29/12/2026)</td>
      <td><strong>Nguồn cấp:</strong> Chuẩn <strong>24V DC</strong> (không có 24V → dùng <strong>12V–15V DC</strong>)</td>
    </tr>
    <tr>
      <td><strong>Gateway:</strong> M3 VNMap (Bản độ RS-485 Wi-Fi + Opto 817 → DI39)</td>
      <td><strong>App quản lý:</strong> App SECOHOME (<code>app.secohome.vn</code>)</td>
    </tr>
  </table>
</div>

<div class="wire-bar">
  <div class="wire-chip w-red">Dây ĐỎ (hoặc Nâu)<br/>= Nguồn +VDC</div>
  <div class="wire-chip w-blk">Dây ĐEN<br/>= Nguồn 0V / GND</div>
  <div class="wire-chip w-yel">Dây TRẮNG / VÀNG<br/>= RS-485 A+ (Cọc giữa)</div>
  <div class="wire-chip w-blu">Dây XANH DƯƠNG<br/>= RS-485 B- (Cọc phải)</div>
</div>

<div class="callout danger">
  <strong>⚠ CHÚ Ý ĐÈN MÀU &amp; QUY TẮC KHÓI TRÊN M3 BẢN ĐỘ VNMAP:</strong>
  (1) <strong>Chưa tháo jumper đen</strong> → <strong>Đèn ĐỎ 817 SÁNG</strong> (Test Linked: mở App thấy ăn <code>DI39</code>).
  (2) <strong>THÁO HẲN JUMPER ĐEN RA</strong> (không có khói) → <strong>Đèn ĐỎ 817 TẮT HẲN</strong>, App về xanh <code>Bình thường</code>.
  (3) <strong>Test khói</strong> bằng <strong>máy tạo khói cầm tay kiểu hơi sương mini</strong> (cho bền mắt quang) → cả 2 đèn ĐỎ sáng, App nhảy <code>BÁO KHÓI / CHÁY</code>.
  (4) <strong>Reset Latch:</strong> Cắt nguồn <code>+VDC</code> ở <code>1L+</code> <code>5–10 giây</code> → Đèn ĐỎ tắt!
</div>

<h2>1. LOẠI 1 — Sơ đồ đấu dây 43 Trạm Tiêu chuẩn (Khói + Bụi / Nhiệt / Ẩm)</h2>
<div class="diagram-box">
  <img src="{i0}" alt="Sơ đồ Loại 1 — 43 trạm tiêu chuẩn" />
</div>
<div class="diagram-cap">Hình 1. Sơ đồ trực quan Loại 1 (43 trạm): Nguồn 24V DC (hoặc 12–15V DC) + Đầu báo khói DHI-HY-C134 (DI39) + Cảm biến Bụi/Nhiệt/Ẩm TT-PM/PMWS-N01 (Slave ID 1).</div>

<div class="callout ok">
  <strong>Điều kiện nghiệm thu Loại 1 (43 trạm):</strong> App SECOHOME lên đủ <strong>6 thẻ sống</strong>: <code>Báo khói DI39</code>, <code>Độ ẩm %RH</code>, <code>Nhiệt độ °C</code>, <code>PM2.5</code>, <code>PM10</code>, <code>PM1.0</code>. Các thẻ Mưa/Gió báo <code>Timeout</code> là <strong>bình thường</strong> vì 43 trạm này không gắn cảm biến Mưa &amp; Gió.
</div>

<!-- ==================== PAGE 2: STATION TYPE 2 (03 FULL SITES) ==================== -->
<div class="page-break"></div>

<h2>2. LOẠI 2 — Sơ đồ đấu dây 03 Trạm Đầy đủ (Khói + Bụi + Mưa + Gió)</h2>
<div class="diagram-box">
  <img src="{i1}" alt="Sơ đồ Loại 2 — 03 trạm đầy đủ thời tiết" />
</div>
<div class="diagram-cap">Hình 2. Sơ đồ trực quan Loại 2 (03 trạm full): Đấu song song 3 cảm biến RS-485 (ID 1 Bụi/Nhiệt/Ẩm · ID 2 Mưa · ID 3 Gió) trên ĐÚNG 4 màu dây chuẩn (ĐỎ + · ĐEN - · TRẮNG/VÀNG A+ · XANH DƯƠNG B-).</div>

<table class="data">
  <thead>
    <tr>
      <th style="width:19%;">Cảm biến (Slave ID)</th>
      <th style="width:10%;">Áp dụng</th>
      <th style="width:10%;">+VDC</th>
      <th style="width:9%;">0V</th>
      <th style="width:13%;">RS-485 A+</th>
      <th style="width:12%;">RS-485 B-</th>
      <th style="width:27%;">Lắp đặt cơ khí &amp; Nghiệm thu</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><strong>TT-PM/PMWS-N01</strong><br/><span class="badge b-blue">Slave ID 1</span></td>
      <td><strong>46 trạm</strong><br/>(Loại 1&amp;2)</td>
      <td><strong>ĐỎ</strong> (Nâu)</td>
      <td><strong>ĐEN</strong></td>
      <td><strong>TRẮNG / VÀNG</strong></td>
      <td><strong>XANH DƯƠNG</strong></td>
      <td>Miệng hút hướng xuống / tán che nắng; chờ 15–30s quạt laser ổn định. Kiểm đủ 5 thẻ (Ẩm, Nhiệt INT16, PM2.5/10/1.0).</td>
    </tr>
    <tr>
      <td><strong>EPCB ES-RAINF-01</strong><br/><span class="badge b-blue">Slave ID 2</span></td>
      <td><strong>03 trạm</strong><br/>(Loại 2)</td>
      <td><strong>ĐỎ</strong> (Nâu)</td>
      <td><strong>ĐEN</strong></td>
      <td><strong>TRẮNG / VÀNG</strong></td>
      <td><strong>XANH DƯƠNG</strong></td>
      <td>Lắp thoáng trời, <strong>chỉnh bọt thủy chính giữa</strong>, tháo chốt gáo. Rót nước test lật gáo → bấm nút App <strong><code>Reset bộ đếm mưa</code></strong> (<code>0x5A</code>) về <code>0.0 mm</code>.</td>
    </tr>
    <tr>
      <td><strong>EPCB ES-WS-02</strong><br/><span class="badge b-green">Slave ID 3</span></td>
      <td><strong>03 trạm</strong><br/>(Loại 2)</td>
      <td><strong>ĐỎ</strong> (Nâu)</td>
      <td><strong>ĐEN</strong></td>
      <td><strong>TRẮNG / VÀNG</strong></td>
      <td><strong>XANH DƯƠNG</strong></td>
      <td>Lắp cột thoáng gió, trục quay thẳng đứng, quay nhẹ kiểm tra trơn tru và 2 thẻ gió nhảy số trên App.</td>
    </tr>
  </tbody>
</table>

<div class="callout warn">
  <strong>Lưu ý quan trọng ghép 3 cảm biến RS-485 (03 trạm Loại 2):</strong> Xuất xưởng hãng mặc định cả 3 con đều là <code>Slave ID = 1</code>. Phải xác nhận từng con đã đặt đúng <strong><code>ID 1</code> (Bụi/Nhiệt/Ẩm)</strong>, <strong><code>ID 2</code> (Mưa)</strong>, <strong><code>ID 3</code> (Gió)</strong> cùng tốc độ <strong><code>4800 bps · 8N1</code></strong> trước khi đấu song song vào 2 cọc <code>A+</code> (giữa) và <code>B-</code> (phải) của M3. Nguồn tổng khuyến nghị <strong><code>24V DC</code></strong>; nếu công trình không có 24V thì dùng <strong><code>12V–15V DC</code></strong> (ưu tiên <code>15V DC</code>, tuyệt đối không dùng <code>5V/9V</code>).
</div>

<!-- ==================== PAGE 3: SMOKE DETECTOR WIRING & REAL BOARD PHOTOS ==================== -->
<div class="page-break"></div>

<h2>3. Phần A — Lắp đặt &amp; Đấu nối Mạch Báo khói (Dahua DHI-HY-C134 + M3 Bản độ)</h2>

<p><strong>Đầu báo khói Dahua <code>DHI-HY-C134</code></strong> (không có hậu tố <code>-RE</code>) <strong>KHÔNG có tiếp điểm relay khô NO/NC</strong> và <strong>KHÔNG có PNP</strong>. Nguồn chuẩn <code>24V DC</code> (<code>16–28V</code>; nếu trạm không có 24V dùng nguồn <code>12V–15V DC</code> ưu tiên <code>15V</code>). Đấu đúng 4 cọc trên đế <code>DHI-TCDZ</code>:</p>

<table class="data">
  <thead>
    <tr>
      <th style="width:8%;">Cọc</th>
      <th style="width:18%;">Màu dây mẫu</th>
      <th style="width:35%;">Chức năng (Manual V1.0.3 — Fig. 3-2)</th>
      <th style="width:39%;">Đấu nối về tủ / Gateway M3 VNMap</th>
    </tr>
  </thead>
  <tbody>
    <tr><td><strong><code>1L+</code></strong></td><td><strong>Đỏ</strong></td><td>Nguồn <code>+VDC</code> vào (thông <code>~0Ω</code> với chân <code>3</code>)</td><td>Cầu đấu <code>+VDC</code> (nên qua tiếp điểm <code>NC</code> nút nhấn Reset)</td></tr>
    <tr><td><strong><code>2L-</code></strong></td><td><strong>Đen</strong></td><td>Nguồn <code>0V / GND</code> vào (hở <code>OL</code> với chân <code>4</code>)</td><td>Cầu đấu <code>0V / GND</code></td></tr>
    <tr><td><strong><code>3</code></strong></td><td><strong>Cam</strong> / Trắng</td><td><code>+VDC</code> đi ra (cực dương đèn báo phụ)</td><td>Cọc <strong><code>IN1 (+)</code></strong> module opto <code>817</code> trên bo M3</td></tr>
    <tr><td><strong><code>4</code></strong></td><td><strong>Xanh lá</strong> / Xanh dương</td><td>Ngõ <strong>NPN kéo mass</strong> (hở lúc chờ, kéo <code>2L-</code> khi báo cháy)</td><td>Cọc <strong><code>G (IN1-)</code></strong> module opto <code>817</code> trên bo M3</td></tr>
  </tbody>
</table>

<div class="photo-row">
  <div class="photo-cell">
    <img src="{i3}" alt="Tem đầu báo DHI-HY-C134" />
    <div class="cap">Hình 3. Tem gốc đầu báo khói quang Dahua DHI-HY-C134 (EN 54-7:2018).</div>
  </div>
  <div class="photo-cell">
    <img src="{i4}" alt="Đế DHI-TCDZ 4 cọc" />
    <div class="cap">Hình 4. Đấu đúng 4 cọc trên đế DHI-TCDZ: 1L+(Đỏ), 2L-(Đen), 3(→ IN1+), 4(→ G IN1-).</div>
  </div>
</div>

<div class="photo-row">
  <div class="photo-cell tall">
    <img src="{i5}" alt="Gateway M3 bản độ VNMap" />
    <div class="cap">Hình 5. Bo thật Gateway M3 bản độ VNMap: vị trí module Opto PC817C (302 = 3 kΩ), chân DI39 và <strong>Jumper đen (Test Linked xong BẮT BUỘC THÁO RA)</strong>.</div>
  </div>
  <div class="photo-cell tall">
    <img src="{i6}" alt="Test Linked đèn đỏ sáng" />
    <div class="cap">Hình 6. Bước 1 Test Linked (chưa tháo jumper → đèn ĐỎ 817 sáng), kèm vị trí cọc Nguồn DC (Đỏ+/Đen-) và RS-485 (Trắng/Vàng A+ · Xanh dương B-).</div>
  </div>
</div>

<!-- ==================== PAGE 4: 4-STEP COLOR LED RULE + SMOKE TEST ==================== -->
<div class="page-break"></div>

<h2>4. Quy trình 4 bước &amp; Bảng tra ĐÈN MÀU cho Mạch Báo khói</h2>
<div class="diagram-box">
  <img src="{i2}" alt="Quy trình 4 bước và bảng tra đèn màu" />
</div>
<div class="diagram-cap">Hình 7. Bảng tra đèn màu trực quan: (1) Test Linked chưa tháo jumper → ĐÈN ĐỎ SÁNG · (2) Tháo jumper không khói → ĐÈN ĐỎ TẮT · (3) Test máy hơi sương mini → ĐÈN ĐỎ SÁNG · (4) Cắt 1L+ 5–10s → ĐÈN ĐỎ TẮT.</div>

<div class="photo-row">
  <div class="photo-cell">
    <img src="{i7}" alt="Buồng quang chữ Y" />
    <div class="cap">Hình 8. Ưu tiên xịt <strong>máy tạo khói cầm tay kiểu hơi sương mini</strong> cho bền cảm biến (chỉ dùng mẩu giấy trắng trong buồng chữ Y khi test bàn).</div>
  </div>
  <div class="photo-cell">
    <img src="{i8}" alt="Kết quả test báo khói" />
    <div class="cap">Hình 9. Kết quả đạt: LED2 đầu báo sáng đứng + Đèn ĐỎ 817 sáng rực + App nhảy <strong>BÁO KHÓI / CHÁY</strong>. Cắt nguồn <code>1L+</code> 5–10s để Reset.</div>
  </div>
</div>

<table class="data">
  <thead>
    <tr>
      <th>Bước thực hiện</th>
      <th>Jumper đen M3</th>
      <th>Đèn XANH M3</th>
      <th>Đèn ĐỎ 817</th>
      <th>Đèn LED2 đầu báo</th>
      <th>App SECOHOME (<code>DI39</code>)</th>
    </tr>
  </thead>
  <tbody>
    <tr><td><strong>1. Test Linked</strong></td><td><span class="badge b-amber">Chưa tháo</span></td><td>Sáng</td><td><span class="badge b-red">SÁNG</span></td><td>Chớp <code>6s/lần</code></td><td>Đổi trạng thái (ăn link)</td></tr>
    <tr><td><strong>2. Chờ (không khói)</strong></td><td><span class="badge b-green">ĐÃ THÁO RA</span></td><td>Sáng</td><td><strong>TẮT HẲN</strong></td><td>Chớp <code>6s/lần</code></td><td><span class="badge b-green">Bình thường</span></td></tr>
    <tr><td><strong>3. Xịt hơi sương / khói</strong></td><td><span class="badge b-green">ĐÃ THÁO RA</span></td><td>Sáng</td><td><span class="badge b-red">SÁNG RỰC</span></td><td><strong>SÁNG ĐỨNG</strong></td><td><span class="badge b-red">BÁO KHÓI / CHÁY</span></td></tr>
    <tr><td><strong>4. Reset (<code>1L+</code> 5–10s)</strong></td><td><span class="badge b-green">ĐÃ THÁO RA</span></td><td>Sáng</td><td><strong>TẮT HẲN</strong></td><td>Chớp <code>6s/lần</code></td><td><span class="badge b-green">Bình thường</span></td></tr>
  </tbody>
</table>

<!-- ==================== PAGE 5: BLE QR SETUP + TROUBLESHOOTING + CHECKLIST ==================== -->
<div class="page-break"></div>

<h2>5. Cài Wi-Fi BLE bằng Tem QR 40×30mm &amp; Xử lý 6 lỗi thường gặp</h2>
<div class="single-photo">
  <img src="{i9}" alt="Mẫu tem xuất xưởng 40x30mm Gateway M3 VNMap" />
  <div class="cap">Hình 10. Mẫu tem 40×30mm dán trên hộp M3: bật Bluetooth + GPS, mở App SECOHOME (<code>app.secohome.vn</code>) → Quét mã QR để tự điền PIN 6 số &amp; cài Wi-Fi (hoặc nhấn chip vàng <code>PIN XXXXXX</code> ngay trên thẻ thiết bị offline để chép nhanh).</div>
</div>

<table class="data">
  <thead>
    <tr>
      <th style="width:5%;">#</th>
      <th style="width:27%;">Triệu chứng thực tế</th>
      <th style="width:30%;">Nguyên nhân</th>
      <th style="width:38%;">Cách xử lý ngay</th>
    </tr>
  </thead>
  <tbody>
    <tr><td><strong>1</strong></td><td>Không có khói nhưng <strong>đèn ĐỎ 817 sáng liên tục</strong>, App báo cháy giả 24/7</td><td><strong>Chưa tháo nắp jumper đen</strong> trên module 817 của M3 bản độ VNMap</td><td>Rút hẳn nắp jumper đen trên bo M3 ra; xác nhận đèn ĐỎ 817 tắt hẳn</td></tr>
    <tr><td><strong>2</strong></td><td>Hết hơi sương/khói nhưng đèn ĐỎ đầu báo &amp; 817 vẫn sáng đứng</td><td>Chốt tự giữ (<em>latch</em>) chuẩn <code>EN 54-7</code> của <code>DHI-HY-C134</code></td><td>Cắt nguồn <code>+VDC</code> chân <code>1L+</code> trong <strong><code>5–10 giây</code></strong> rồi cấp lại</td></tr>
    <tr><td><strong>3</strong></td><td>Đấu 1 CB RS-485 chạy, ghép con 2–3 vào thì <strong>cả bus Timeout</strong></td><td>Trùng <strong><code>Slave ID = 1</code></strong> hoặc 1 cảm biến đấu ngược <code>A+/B-</code></td><td>Tách từng con kiểm tra riêng, đặt chuẩn <code>ID 1 / 2 / 3</code> (<code>4800 8N1</code>)</td></tr>
    <tr><td><strong>4</strong></td><td>CB RS-485 Timeout, chỉ Khói <code>DI39</code> sống</td><td>Nhầm dây <code>A+</code> (Trắng/Vàng) và <code>B-</code> (Xanh dương) hoặc mất nguồn DC</td><td>Đo nguồn tại CB (<code>24V</code> hoặc <code>12–15V</code>); kiểm <strong>Trắng/Vàng = A+</strong>, <strong>Xanh dương = B-</strong></td></tr>
    <tr><td><strong>5</strong></td><td>Bấm <code>Reset bộ đếm mưa</code> nhưng mưa không về <code>0.0 mm</code></td><td>CB mưa đặt nhầm ID (phải là <strong><code>ID 2</code></strong>) hoặc mất RS-485</td><td>Xác nhận <code>ES-RAINF-01</code> đúng <code>ID 2</code> và đang đọc sống rồi bấm Reset lại</td></tr>
    <tr><td><strong>6</strong></td><td>Quét QR tem không thấy sóng BLE M3</td><td>Chưa cấp nguồn (đèn XANH tắt), tắt Bluetooth/GPS hoặc xa <code>&gt; 5 m</code></td><td>Kiểm đèn XANH M3, bật Bluetooth + GPS, đứng gần <code>&lt; 3 m</code> quét lại</td></tr>
  </tbody>
</table>

<h2>6. Checklist nghiệm thu &amp; bàn giao trạm Gateway M3 VNMap</h2>
<ul class="checklist">
  <li><strong>Nguồn DC:</strong> Đo ổn định <code>24V DC</code> <em>(hoặc <code>12V–15V DC</code> nếu không có 24V)</em>; đèn <strong>XANH LÁ</strong> M3 sáng; dây <strong>ĐỎ (+)</strong> &amp; <strong>ĐEN (-)</strong> siết chặt.</li>
  <li><strong>Mạch khói — Test Linked → THÁO JUMPER:</strong> Đã Test Linked (chưa tháo jumper → đèn ĐỎ sáng, App ăn <code>DI39</code>) → <strong>ĐÃ RÚT HẲN JUMPER ĐEN TRÊN M3 RA</strong> → không khói <strong>đèn ĐỎ 817 TẮT HẲN</strong>.</li>
  <li><strong>Mạch khói — Test hơi sương mini &amp; Reset:</strong> Đã test kích báo cháy đạt (nên dùng máy tạo khói hơi sương mini), đã cắt nguồn <code>1L+</code> 5–10s reset về <code>LED2</code> chớp <code>6s/lần</code> và App xanh <code>Bình thường</code>.</li>
  <li><strong>Bus RS-485 (<code>4800 8N1</code>):</strong> Đấu đúng 4 màu dây <strong>ĐỎ (+) · ĐEN (-) · TRẮNG/VÀNG (A+ giữa) · XANH DƯƠNG (B- phải)</strong>; chống nước mối nối IP65.</li>
  <li><strong>Nghiệm thu đúng loại trạm trên App SECOHOME:</strong> <strong>Loại 1 (43 trạm):</strong> đủ <strong>6 thẻ sống</strong> (Khói + Bụi/Nhiệt/Ẩm) · <strong>Loại 2 (03 trạm):</strong> đủ <strong>11/11 thẻ sống</strong>, cân bọt thủy mưa &amp; đã bấm <code>Reset bộ đếm mưa</code> về <code>0.0 mm</code>, cánh gió quay êm.</li>
  <li><strong>Tem &amp; An toàn tủ:</strong> Không chạm chập ốc kim loại; tem <code>40×30mm</code> (Mã M3 + PIN BLE + QR) dán phẳng, rõ nét.</li>
</ul>

<div class="callout ok" style="margin-bottom:0;">
  <strong>Tài liệu gốc hãng đính kèm (KSP Drive):</strong>
  <code>ref_01_DHI-HY-C134-Datasheet-Rev001.001.pdf</code> · <code>ref_02_DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf</code> · <code>ref_03_TT-PM-PMWS-N01-Datasheet.pdf</code>.
</div>

</body>
</html>
"""


def main() -> None:
    html = build_html()
    weasyprint.HTML(string=html, base_url=str(HERE)).write_pdf(str(OUT_PDF))

    reader = pypdf.PdfReader(str(OUT_PDF))
    text_all = "\n".join(p.extract_text() or "" for p in reader.pages)
    lower = text_all.lower()
    for forbidden in ("zenopcb", "ansible", "77.88.", "/home/ksp", "inut-crm.token"):
        if forbidden in lower:
            raise SystemExit(f"FORBIDDEN STRING FOUND IN PDF: {forbidden}")
    print(f"WROTE {OUT_PDF.name} | size={OUT_PDF.stat().st_size} bytes | pages={len(reader.pages)} | leak_check=PASS")


if __name__ == "__main__":
    main()
