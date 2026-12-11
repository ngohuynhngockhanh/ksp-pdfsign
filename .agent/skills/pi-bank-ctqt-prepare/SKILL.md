---
name: pi-bank-ctqt-prepare
description: Chuẩn hoá Proforma Invoice (PI) nhập khẩu đạt yêu cầu P. CTQT ngân hàng (gộp gọn 1 trang A4 nền trắng đồng nhất, cắt bỏ khối ngân hàng trùng, làm rõ Ship to: same to Bill to, đặt xác nhận Bên Bán & Bên Mua trên cùng 1 trang để in ký đóng dấu tươi), cập nhật KSP PDFSign, gửi ảnh xem trước kèm link qua Telegram (không gửi kèm file PDF) và in A4 từ xa qua Windows dev.
---

# Chuẩn Hoá Proforma Invoice (PI) Nộp P. CTQT Ngân Hàng (`ksp-pdfsign`)

Skill chuẩn hoá quy trình xử lý PI từ nhà cung cấp nước ngoài trước khi trình **Phòng Chuyển Tiền Quốc Tế (P. CTQT)** ngân hàng làm lệnh chuyển tiền T/T.

## 1. Tiêu Chuẩn Bắt Buộc Của P. CTQT Ngân Hàng

1. **Nội dung giao hàng (`Ship to`):**
   - Nếu PI gốc ghi chung chung (vd. `Ship to: the same`), sửa gọn thành **`Ship to: same to Bill to`** (không cần lặp lại tên công ty & địa chỉ nếu đã có đầy đủ ở mục `Bill to`).
   - Khi tạo lệnh chuyển tiền trên cổng ngân hàng, nhắc người dùng điền vào mục *Thông báo tới ngân hàng*:
     `HANG HOA DUOC NHAP KHAU VA SU DUNG TAI VIET NAM`

2. **Hình thức chứng từ — Màu giấy đồng nhất & 1 trang duy nhất:**
   - Tuyệt đối không để tình trạng PI có 2 khối thông tin ngân hàng trùng nhau hoặc ghép trang chụp ảnh nền xám vào trang PDF nền trắng (P. CTQT sẽ từ chối vì *"có sự khác biệt về màu sắc giấy, dấu hiệu ghép từ nhiều trang"*).
   - Khi tách ảnh khối thông tin ngân hàng + con dấu Bên Bán từ trang chụp/scan:
     - Cắt bỏ hoàn toàn khối ngân hàng chữ đỏ/text thừa bị trùng trong PDF content stream (không để sót text ẩn).
     - Cân bằng ánh sáng (illumination leveling) để nền ảnh chuyển về **trắng tinh tuyệt đối `RGB(255, 255, 255)`** ở toàn bộ vùng giấy và mép viền (`outer_border_min_rgb == 255`), giữ nguyên độ nét chữ in và sắc đỏ tự nhiên của con dấu tròn Bên Bán (bảo vệ mọi pixel có độ đỏ `R - max(G, B) >= 9` để không làm nhạt mã số trên viền con dấu).

3. **Đầy đủ xác nhận Bên Bán & Bên Mua trên CÙNG MỘT TRANG:**
   - Bố trí **Bên Bán** (Bank information + chữ ký + dấu tròn đỏ) ở nửa trái phần chân bảng, và **khung xác nhận Bên Mua** (`CONFIRMED & ACCEPTED BY BUYER:` · `INUT TECHNOLOGY DEVELOPMENT AND INVESTMENT JOINT STOCK COMPANY` · `Tax Code (MST): 4401053694` · khoảng trắng ~39×71 mm cho chữ ký tay & dấu tròn 36 mm · `NGO HUYNH NGOC KHANH — Director`) ở nửa phải **trên cùng 1 trang A4**, nền trắng phẳng không khung màu.
   - Quy trình hoàn thiện vật lý: **In ra giấy A4 → Giám đốc ký tay & đóng dấu đỏ tươi INUT → scan lại 1 tờ giấy thật** để bảo đảm màu giấy đồng nhất 100%.

---

## 2. Quy Trình Lưu Trữ & Huỷ Bản Cũ

- Khi bản PI cũ bị ngân hàng từ chối:
  1. Thu hồi link chia sẻ cũ (`shares`), xoá bản ghi `documents` cũ + dọn file lưu trữ cục bộ (`storage.delete_doc_any`).
  2. Chuyển file bị từ chối trong thư mục Google Drive hồ sơ tờ khai tương ứng vào Thùng rác (`trashed=true`) — **giữ nguyên file PI gốc và Datasheet** của nhà cung cấp.
- Upload bản PI chuẩn 1 trang mới vào `ksp-pdfsign` (`signed=False`, `doc_type='hop_dong'`) và cấp/cập nhật link chia sẻ `/s/<token>` (xác minh `HTTP 200` + `1 page`).
- Chỉ đẩy bản mới lên Google Drive hồ sơ tờ khai sau khi người dùng duyệt hoặc đã ký/scan hoàn chỉnh.

---

## 3. Quy Chuẩn Gửi Telegram Kiểm Duyệt PI (Bắt Buộc)

> **CHỈ gửi 01 ảnh xem trước (`sendPhoto`, render ~200 DPI) kèm link xem/tải KSP PDFSign (`https://ksp-pdf-signer.p2p.inut.io.vn/s/<token>`) trong caption.**
> **KHÔNG gửi kèm file PDF (`sendDocument`)** để tránh làm rối luồng chat Telegram.

- Người nhận mặc định: `chat_id` đang `active` trong bảng `telegram_connections` (vd. `1229390861` / `@ksppro`).
- Lưu ý mạng trên máy chủ Linux hiện tại: ép IPv4 (`socket.AF_INET`) khi gọi `api.telegram.org` hoặc `www.googleapis.com` để tránh timeout IPv6.

---

## 4. In A4 Ra Máy Windows Dev (`brother-a4-print`)

Khi người dùng yêu cầu in ra giấy để ký & đóng dấu tươi:
1. Kiểm tra trạng thái máy in qua skill `brother-a4-print`:
   ```bash
   /home/ksp/ksp-pdfsign/scripts/print_a4_brother.py --status
   ```
2. Gửi lệnh in 1 bản, 1 mặt, khổ A4 cho `doc_pk` vừa cập nhật:
   ```bash
   /home/ksp/ksp-pdfsign/scripts/print_a4_brother.py --doc-id <DOC_PK> --unsigned --paper A4 --duplex simplex --copies 1
   ```
3. Kiểm tra lại hàng đợi (`--jobs`); nếu máy in đang `work_offline: true`, thông báo rõ lệnh đã được đưa vào hàng đợi Windows Spooler (hoặc lưu ý bật nguồn/cắm USB máy in trên `192.168.1.12`).
