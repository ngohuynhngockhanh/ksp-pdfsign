---
name: ihoadon-adjustment-minute
description: Quy trình lập Biên bản thỏa thuận ký số (invoice-reports) và Hóa đơn điều chỉnh tăng/giảm (adjustment_type=5) trên hệ thống EFY iHOADON (ihoadon.com.vn) tuân thủ Nghị định 123/2020/NĐ-CP, Nghị định 70/2025/NĐ-CP, Nghị định 254/2026/NĐ-CP và Thông tư 91/2026/TT-BTC.
---

# 📝 iHOADON Adjustment & Digital Minute (Biên Bản Ký Số & Hóa Đơn Điều Chỉnh)

Skill này chuẩn hóa toàn bộ quy trình **lập Biên bản thỏa thuận xử lý hóa đơn (`DIEU_CHINH` / `THAY_THE` / `HUY`) có ký số điện tử** và **tạo bản nháp Hóa đơn điều chỉnh (`adjustment_type = "5"`)** trên **EFY iHOADON** (`ihoadon.com.vn`).

---

## ⚖️ Tuân thủ pháp luật Việt Nam (từ 01/06/2025 & 01/07/2026)

1. **Không còn "hủy hóa đơn" thông thường**: Theo Nghị định `70/2025/NĐ-CP` (sửa đổi Điều 19 NĐ `123/2020/NĐ-CP`) và kế thừa tại Nghị định `254/2026/NĐ-CP` + Thông tư `91/2026/TT-BTC`, khi dừng/chấm dứt cung cấp dịch vụ hoặc điều chỉnh giảm tiền cho hóa đơn đã phát hành gửi người mua, doanh nghiệp lập **Hóa đơn điều chỉnh giảm** (số tiền âm) tham chiếu rõ số, ký hiệu, ngày hóa đơn gốc.
2. **Bắt buộc có Văn bản thỏa thuận 2 bên (B2B)**: Khi người mua là doanh nghiệp/tổ chức/hộ kinh doanh, **hai bên bắt buộc lập và ký văn bản thỏa thuận** (giấy hoặc điện tử ký số trên iHOADON) ghi rõ lý do và nội dung trước/sau điều chỉnh trước khi phát hành hóa đơn điều chỉnh.
3. **Bắt buộc đúng bản chất thực tế**: Nếu điều chỉnh do dừng dịch vụ/thu hồi phần mềm, phải thực hiện khóa/thu hồi dịch vụ thực tế và lưu log kỹ thuật khớp với ngày biên bản; tuyệt đối không lập điều chỉnh giảm hình thức để dời doanh thu sang kỳ sau.

---

## 🔒 Nguyên tắc an toàn vận hành (BẮT BUỘC)

1. **Luôn xuất xem trước PDF biên bản & bản nháp `GHI_TAM` trước** — kiểm tra trực quan (render PNG đọc mắt thường) nội dung trước/sau, số tiền âm/dương, thông tin bên mua, địa điểm kinh doanh và dòng tham chiếu hóa đơn gốc.
2. **Không tự ý ký số phát hành (`DA_XUAT`)** hóa đơn điều chỉnh khi **chưa có Biên bản thỏa thuận ký đủ 2 bên** và **chưa có lệnh xác nhận rõ ràng** từ người dùng.
3. **Không tự ý gửi email khách hàng** (`/invoice-reports/send-email` hoặc `/invoices-send-mail`) khi chưa được người dùng duyệt nội dung xem trước.

---

## 🔌 API iHOADON liên quan (`backend/app/ihoadon.py`)

### 1. Biên bản xử lý hóa đơn (`invoice-reports`)
- **Liệt kê / lấy số ký hiệu kế tiếp**: `GET /api/invoice-reports` (`client.list_invoice_reports()`, `client.next_report_symbol()`).
- **Xuất PDF biên bản xem trước (chưa ký)**:
  - Điều chỉnh: `POST /api/invoices/export-report-false-invoice` (`client.preview_invoice_report_pdf(payload)`)
  - Thay thế: `POST /api/invoices/export-report-replacement-minutes-invoice`
  - Hủy: `POST /api/invoices/export-report-cancel-invoice`
- **Lấy tọa độ khung ký số trên PDF biên bản**: `POST /api/public/helper/coordinate-token` với `key = "11SignSeller11"` (bên bán) hoặc `"22SignBuyer22"` (bên mua) (`client.get_report_sign_coordinate()`).
- **Lưu biên bản lên hệ thống**: `POST /api/invoice-reports` (`client.create_invoice_report(payload)`).
- **Gửi email biên bản cho người mua ký số**: `POST /api/invoice-reports/send-email` (`client.send_invoice_report_email(report_id, emails)`).
- **Hủy biên bản**: `POST /api/invoice-reports/cancel` (`client.cancel_invoice_report(report_id)`).

### 2. Tạo bản nháp Hóa đơn điều chỉnh (`GHI_TAM`, `adjustment_type = "5"`)
- Endpoint: `POST /api/new/invoices` qua `client.create_adjustment_draft(...)`.
- Các trường bắt buộc của hóa đơn điều chỉnh:
  - `origin_id`: UUID hóa đơn gốc (`DA_XUAT`).
  - `adjustment_type`: `"5"`.
  - `adjustment_form`: `"TANG_GIAM"` (khi điều chỉnh tăng/giảm tiền) hoặc `"THONG_TIN"` (chỉ sửa chữ).
  - `adjustment_object`: `"HH_DV"` (hoặc `"TANG_GIAM"`, `"KHAC_GIAM"`, `"KHAC_TANG"`).
  - `destroy_reason`: Lý do điều chỉnh.
  - `doc_relate_symbol` & `doc_relate_date`: Số và ngày văn bản thỏa thuận 2 bên.
  - `note_view_on_invoice`: `"Hóa đơn này điều chỉnh cho hóa đơn số <so>, mẫu số <mau>, ký hiệu <ky_hieu> ngày <dd/mm/yyyy>"`.
- Quy tắc dòng hàng (`invoice_products`):
  - Trên từng dòng hàng, giữ `quantity`, `price`, `amount` dương và gắn **`"adjustment_form": "GIAM"`** cho dòng điều chỉnh giảm (hoặc `"TANG"` cho dòng tăng).
  - Hàm `populate_vat_summary()` tự cộng trừ theo dấu của `adjustment_form` để tính tổng tiền hóa đơn âm (ví dụ `amount = -5000000`, `total_amount_product_vatx = -5000000`, `total_payment = -5000000`).

---

## 🛠️ Quy trình 5 bước bằng CLI (`scripts/ihoadon_adjustment.py`)

### Bước 1: Xuất PDF Biên bản chưa ký để xem trước
```bash
/home/ksp/ksp-pdfsign/backend/.venv/bin/python scripts/ihoadon_adjustment.py preview-report \
  --origin-id "<UUID_HD_GOC>" \
  --reason "<Lý do dừng dịch vụ / điều chỉnh>" \
  --before "<Nội dung trước điều chỉnh>" \
  --after "<Nội dung sau điều chỉnh>" \
  --out /tmp/Bien_ban_preview.pdf
```

### Bước 2: Tạo bản nháp Hóa đơn điều chỉnh (`GHI_TAM`) & tải PDF nháp đối chiếu
```bash
/home/ksp/ksp-pdfsign/backend/.venv/bin/python scripts/ihoadon_adjustment.py create-draft \
  --origin-id "<UUID_HD_GOC>" \
  --reason "<Lý do điều chỉnh>" \
  --symbol "02/2026/BB-ĐCHĐ" \
  --date "2026-12-22" \
  --product-name "<Tên hàng hóa/dịch vụ>" \
  --quantity 5 --price 1000000 --vat -1 --product-adjustment-form GIAM \
  --pdf-out /tmp/HD_dieu_chinh_draft.pdf
```

### Bước 3: (Khi người dùng duyệt) Lưu Biên bản & ký số bên bán (WIN-CA)
```bash
/home/ksp/ksp-pdfsign/backend/.venv/bin/python scripts/ihoadon_adjustment.py create-report \
  --origin-id "<UUID_HD_GOC>" \
  --symbol "02/2026/BB-ĐCHĐ" \
  --date "2026-12-22" \
  --reason "<Lý do>" --before "<Trước>" --after "<Sau>" \
  --sign-seller --out /tmp/Bien_ban_signed_seller.pdf
```

### Bước 4: (Khi người dùng duyệt) Gửi email Biên bản để khách hàng ký số đối ứng
```bash
/home/ksp/ksp-pdfsign/backend/.venv/bin/python scripts/ihoadon_adjustment.py send-report-email \
  --report-id "<UUID_BIEN_BAN>" \
  --email "ketoan@khachhang.vn"
```

### Bước 5: Khi khách đã ký xong Biên bản → Ký số phát hành Hóa đơn điều chỉnh
- Chỉ thực hiện sau khi kiểm tra Biên bản đã có chữ ký đủ 2 bên và đúng ngày phát hành.
- Dùng luồng ký TT78 (`ihoadon_sign`) hoặc giao diện iHOADON để cấp số, ký số và lấy mã CQT cho bản nháp `GHI_TAM` đã duyệt, sau đó chạy `ihoadon_sync` để cập nhật công nợ về `ksp-pdfsign`.
