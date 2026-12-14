---
name: factory-release-certificate
description: Quy trình cấp và ký số Giấy chứng nhận xuất xưởng (Factory Release Certificate) cho khách hàng theo đúng hóa đơn GTGT điện tử (iHOADON) và Biên bản bàn giao (BBBG): đối chiếu thiết bị/lô sản xuất, nhúng con dấu tròn + chữ ký tươi INUT cạnh khung chữ ký số PAdES USB Token WIN-CA đúng thời điểm ký BBBG, lưu KSP PDFSign, đồng bộ NAS và gửi ảnh xem trước + link qua Telegram. Chỉ cấp theo yêu cầu từng đợt ("ai cần mới cấp").
---

# Quy Trình Cấp & Ký Số Giấy Chứng Nhận Xuất Xưởng (`ksp-pdfsign`)

## 1. Nguyên Tắc Nghiệp Vụ Bắt Buộc

1. **Chỉ cấp khi có yêu cầu cụ thể** — không tự động xuất hàng loạt cho mọi hóa đơn; chỉ cấp cho đúng các mã thiết bị khách hàng yêu cầu.
2. **Đối chiếu hóa đơn & Biên bản bàn giao (BBBG)**:
   - Bắt buộc tra cứu đúng hóa đơn (`ihoadon_invoices` + XML TT78) để lấy tên hàng hóa chuẩn hóa đơn, đơn vị tính, ngày hóa đơn (`NLap`), thông tin khách hàng (`customers`) và tổng số lượng đã xuất hóa đơn.
   - Tổng số lượng thiết bị trên Giấy chứng nhận xuất xưởng **bắt buộc `<=` số lượng hàng hóa** ghi trên dòng hóa đơn tương ứng.
   - Ghi rõ trong phần `Căn cứ` & `Ghi chú`: cấp cho bao nhiêu thiết bị trên tổng số bao nhiêu bộ thuộc lô hóa đơn & BBBG nào (ví dụ `05/17 Bộ ... theo HĐĐT số 53/C26TPK và BBBG số 53/2026/BBBG-INUT ngày 06/10/2026`).
3. **Chữ ký kép (Dấu tươi + Chữ ký Giám đốc + Chữ ký số WIN-CA đúng mốc thời gian BBBG)**:
   - Bố trí gọn gàng không chồng lấn trên **cùng 01 trang A4**:
     - Cột trái (**BỘ PHẬN KIỂM TRA**): Ảnh chữ ký tươi Giám đốc không dấu ([inut_chu_ky_giam_doc.png](file:///home/ksp/ksp-pdfsign/backend/data/stamp_assets/inut_chu_ky_giam_doc.png)) căn giữa ngay trên dòng `Bộ phận QC – INUT`.
     - Cột phải (**ĐẠI DIỆN INUT**): Ảnh con dấu đỏ + chữ ký tươi Giám đốc ([inut_chu_ky_kem_dau.png](file:///home/ksp/ksp-pdfsign/backend/data/stamp_assets/inut_chu_ky_kem_dau.png)) căn giữa ngay trên họ tên Giám đốc (`NGÔ HUỲNH NGỌC KHÁNH`), và **khung chữ ký số điện tử PAdES** (USB Token WIN-CA `192.168.1.12`) đặt gọn ngay phía dưới tên Giám đốc, phía trên đường kẻ footer.
   - Thời điểm ký số (`sign_dt` / `/M` & khung hiển thị) phải **khớp chính xác thời điểm ký trên Biên bản bàn giao (BBBG)** cùng hóa đơn đó (fallback về `SigningTime` của XML hóa đơn nếu BBBG chưa ký số).
4. **Hồ sơ lưu trữ & chia sẻ**:
   - Lưu vào Kho hồ sơ `ksp-pdfsign` với `doc_type='xuat_xuong'`, `signed=1`, đồng bộ SMB lên NAS và tạo link chia sẻ công khai (`365 ngày`).
   - Khi gửi qua Telegram cho người phụ trách/khách hàng xem kiểm tra: gửi ảnh PNG 200 DPI (đã bật `init_forms()` để hiện đầy đủ khung chữ ký số) kèm caption tóm tắt + link tải trực tiếp.

---

## 2. Tra Cứu Nhanh Trước Khi Cấp

Kiểm tra hóa đơn, BBBG, tem lô sản xuất và trạng thái USB Token WIN-CA:

```bash
/home/ksp/ksp-pdfsign/backend/.venv/bin/python - <<'PY'
import sqlite3, sys
sys.path.insert(0, "/home/ksp/ksp-pdfsign/backend")
from app.config import get_settings
from app import token_backend

conn = sqlite3.connect("file:/home/ksp/ksp-pdfsign/backend/data/ksp.db?mode=ro", uri=True)
for r in conn.execute("SELECT id, name, tax_code FROM customers WHERE lower(name) LIKE '%<tu_khoa>%'"):
    print("CUST:", r)
for r in conn.execute("SELECT invoice_number, invoice_series, invoice_date, buyer_name FROM ihoadon_invoices WHERE invoice_number='<so_hd>'"):
    print("INV:", r)
for r in conn.execute("SELECT device_id, model_name, mfg_date, last_batch_code FROM sanxuat_device_labels WHERE device_id LIKE '%<ma>%'"):
    print("LABEL:", r)

s = get_settings()
print("TOKEN CERTS:", token_backend.list_certs(s, s.agent_default_ip, s.agent_admin_password))
PY
```

---

## 3. Lệnh CLI Chuẩn (`scripts/issue_factory_certificate.py`)

Công cụ chuẩn tại [issue_factory_certificate.py](file:///home/ksp/ksp-pdfsign/scripts/issue_factory_certificate.py), sử dụng renderer [giay_chung_nhan_xuat_xuong.html](file:///home/ksp/ksp-pdfsign/backend/app/templates_bbbg/giay_chung_nhan_xuat_xuong.html) và hàm `bbbg.render_factory_certificate`.

### Bước A — Dựng & ký nháp kiểm tra bố cục (`--dry-run`)

```bash
/home/ksp/ksp-pdfsign/scripts/issue_factory_certificate.py \
  --invoice-no 53 --invoice-series C26TPK \
  --devices "M3_102026_001,M3_102026_002,M3_102026_003,M3_102026_004,M3_102026_005" \
  --product-name "iNut Smartcity: RS485 WIFI" \
  --features rs485_wifi \
  --dry-run \
  --out-pdf /tmp/gcn_53_preview.pdf \
  --preview-png /tmp/gcn_53_preview.png
```

Nếu mã hiển thị bàn giao khác serial in tem trên mạch (ví dụ ID ngắn `7.154`, `8.108` tương ứng serial `inut_207_154`, `inut_208_108`), truyền dạng `<ma_thiet_bi>=<serial>`:

```bash
--devices "7.154=inut_207_154,8.108=inut_208_108"
```

### Bước B — Phát hành chính thức, lưu DB/NAS & gửi Telegram

Bỏ `--dry-run`, thêm `--send-telegram`:

```bash
/home/ksp/ksp-pdfsign/scripts/issue_factory_certificate.py \
  --invoice-no 55 --invoice-series C26TPK \
  --devices "7.154=inut_207_154,8.108=inut_208_108" \
  --product-name "iNut Smartcity - Data Logger v1.1" \
  --batch-code "SX-V1.1-20261026-113440" \
  --features data_logger_v1_1 \
  --send-telegram
```

Các tùy chọn quan trọng khác:
- `--bbbg-doc-pk <id>` hoặc `--bbbg-pdf <path>`: chỉ định thủ công file BBBG khi một khách hàng có nhiều BBBG gần giống nhau.
- `--sign-time "2026-10-26T12:56:38+07:00"`: ghi đè thời điểm ký số (mặc định tự đọc `/M` từ BBBG).
- `--mfg-date DD/MM/YYYY`: ép ngày sản xuất nếu thiết bị chưa có trong bảng `sanxuat_device_labels`.
- `--replace-doc-pk <id>`: cập nhật đè lên Document PK đã có (giữ nguyên link chia sẻ cũ, đồng bộ lại NAS).
- `--no-wet-stamp` / `--no-sign`: chỉ xuất bản chưa đóng dấu tươi / chưa ký số (khi dựng mẫu xem trước nhanh).
- `--send-email`: gửi email đính kèm PDF ký số + link KSP PDFSign ngay sau khi phát hành (mặc định đọc `customer.email` và luôn CC `khanhnhn@inut.vn`).

### Bước C — Gửi Email Khách Hàng (Gộp 1 Hoặc Nhiều GCN Đã Ký Số)

```bash
/home/ksp/ksp-pdfsign/scripts/issue_factory_certificate.py \
  --send-email-only \
  --doc-pks 528,529 \
  --email-to kythuattudonghoaiot@gmail.com \
  --email-cc khanhnhn@inut.vn \
  --ben-b-rep "Ông Vũ Văn Thắng" \
  --ben-b-title "Giám đốc"
```

### Hồ Sơ Khách Hàng Định Kỳ Đã Lưu
- **CÔNG TY CỔ PHẦN KỸ THUẬT TỰ ĐỘNG HOÁ IOT** (Anh Vũ Văn Thắng – Sơn La · MST `5500649200` · `customer_id=5`):
  - **To mặc định**: `kythuattudonghoaiot@gmail.com`
  - **Luôn CC**: `khanhnhn@inut.vn`

---

## 4. Checklist Kiểm Định Bắt Buộc Trước Khi Gửi Khách

1. **Đủ 1 trang A4**: `pages == 1`, bảng mã thiết bị & serial đầy đủ, đúng tên hàng hóa hóa đơn.
2. **Không đè chữ/khung**: Mở ảnh `--preview-png` kiểm tra trực quan — chữ ký tươi (`inut_chu_ky_giam_doc.png`) nằm trên `Bộ phận QC – INUT`, dấu tròn + chữ ký tươi (`inut_chu_ky_kem_dau.png`) nằm giữa ngay trên tên Giám đốc, khung chữ ký số xanh WIN-CA nằm gọn bên dưới tên Giám đốc (phía trên footer) không chạm chữ/kẻ.
3. **Thẩm định chữ ký số đạt 100%**:
   - Nội bộ: `intact == true`, `valid == true`, `trusted == true`, `signing_time` đúng giờ ký BBBG.
   - Public HTTPS: `GET https://ksp-pdf-signer.p2p.inut.io.vn/s/<token>` và `GET .../api/share/<token>/verify-neac` trả HTTP 200 hợp lệ.
4. **Ghi chú minh bạch**: `note` trên hệ thống và trên mặt PDF nêu rõ số lượng cấp / tổng số lượng theo hóa đơn & BBBG đối chiếu.
