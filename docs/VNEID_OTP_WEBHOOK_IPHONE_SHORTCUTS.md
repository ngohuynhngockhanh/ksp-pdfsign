# VNeID SMS OTP Webhook & iPhone Shortcuts Automation (`ksp-pdfsign`)

Tài liệu hướng dẫn cấu hình **Webhook nhận SMS OTP VNeID từ iPhone Shortcuts (Phím tắt)** phục vụ quy trình đăng nhập tự động khi được yêu cầu và **bảo vệ phát hiện SMS OTP mồ côi (Orphan Intrusion Alarm)** gửi cảnh báo khẩn cấp qua Telegram.

---

## 1. Kiến trúc bảo mật ("Đóng mặc định — Armed Listening")

1. **Mặc định ĐÓNG (`Unarmed`):** Bình thường cổng không chấp nhận giữ bất kỳ mã OTP nào.
2. **Khi anh nhờ Agent đăng nhập VNeID (`POST /api/vneid-otp/arm`):**
   * Hệ thống mở cổng lắng nghe có thời hạn (`ttl_seconds`: `30–300` giây, mặc định `180` giây) cho đúng 1 phiên (`session_id`).
   * Agent chờ tại `GET /api/vneid-otp/wait?session_id=...`.
   * Khi iPhone bắn SMS chứa mã OTP 6 số vào webhook, server khớp đúng phiên đang mở, **lập tức đóng cổng (auto-disarm)**, trả mã OTP cho duy nhất 1 lần `/wait` rồi **xóa sạch khỏi RAM** (lần đọc thứ 2 trả `410 Gone`).
3. **Khi KHÔNG nhờ Agent mà iPhone bắn SMS (`Tin nhắn mồ côi / Orphan`):**
   * Server đánh dấu sự kiện là **`orphan`**, **hủy mã OTP ngay lập tức** (tuyệt đối không lưu mã OTP thô vào RAM, SQLite, Audit Log hay Telegram), ghi nhận nhật ký đã che số (`******`), và **bắn cảnh báo bảo mật khẩn cấp qua Telegram** (`speak_tts=false`).
   * Điều này giúp anh phát hiện ngay nếu có người lạ/thiết bị lạ đang thử đăng nhập VNeID của anh.
4. **Xác thực & chống dò khóa:**
   * Webhook yêu cầu khóa bí mật `VNEID_OTP_WEBHOOK_KEY` qua header `X-OTP-Key` (hoặc `X-Webhook-Key` / `Authorization: Bearer ...`), so sánh thời gian hằng số `hmac.compare_digest`.
   * Sai khóa quá `10 lần / 5 phút / IP` sẽ bị chặn `429 Too Many Requests`.

---

## 2. Thông số kết nối Webhook

* **Endpoint URL (Public HTTPS):**
  ```text
  https://ksp-pdf-signer.p2p.inut.io.vn/api/vneid-otp/webhook
  ```
* **Method:** `POST`
* **Header bắt buộc:**
  * `X-OTP-Key: <VNEID_OTP_WEBHOOK_KEY>` *(giá trị thật chỉ lưu trong `.env` trên máy chủ và gửi riêng qua Telegram DM — tuyệt đối không ghi vào tài liệu/Git)*
  * `Content-Type: application/json` *(hoặc `text/plain` nếu truyền trực tiếp Shortcut Input)*

---

## 3. Hướng dẫn cài đặt trên iPhone — App Phím tắt (Shortcuts)

> **Lưu ý quan trọng trên iOS:** Hiện nay SMS của **VNeID** thường dùng Brandname chữ (`VNeID`), một số máy iOS không cho chọn Brandname chữ làm *Người gửi (Sender)* trong bộ lọc Tự động hóa. Cách ổn định nhất là lọc theo **nội dung `Tin nhắn chứa: VNeID`** (hoặc `ma xac nhan VNeID`), kết hợp chạy tự động không cần hỏi.

### Bước 1: Tạo Tự động hóa mới (Automation)
1. Mở app **Phím tắt (Shortcuts)** trên iPhone → chọn tab **Tự động hóa (Automation)** ở thanh dưới cùng.
2. Bấm dấu **`+`** (góc trên phải) → kéo xuống chọn **Tin nhắn (Message)**.
3. Cấu hình điều kiện kích hoạt:
   * **Người gửi (Sender):** *(Có thể bỏ trống nếu iOS không chọn được Brandname chữ `VNeID`; nếu iPhone anh cho chọn contact/tên `VNeID` thì chọn luôn cho chặt).*
   * **Tin nhắn chứa (Message Contains):** nhập `VNeID`
   * Tích chọn **Chạy ngay lập tức (Run Immediately)** *(để iOS gửi webhook tự động khi màn hình đang khóa, không cần bấm xác nhận)*.
   * Bấm **Tiếp (Next)** → chọn **Tạo phím tắt trống mới (New Blank Automation)**.

### Bước 2: Thêm hành động gửi Webhook (`Get Contents of URL`)
1. Bấm **Thêm tác vụ (Add Action)** → tìm **`Lấy nội dung của URL`** (tiếng Anh: *Get Contents of URL*).
2. Ở ô **URL**, dán chính xác:
   ```text
   https://ksp-pdf-signer.p2p.inut.io.vn/api/vneid-otp/webhook
   ```
3. Bấm mũi tên **`>`** để mở rộng phần cấu hình của tác vụ này:
   * **Phương thức (Method):** chọn **`POST`**
   * **Tiêu đề (Headers)** → bấm **Thêm tiêu đề mới (Add new header)**:
     * Khóa (Key): `X-OTP-Key`
     * Văn bản (Text): `<Dán khóa bí mật đã gửi qua Telegram DM>`
   * **Nội dung yêu cầu (Request Body):** chọn **`JSON`** → thêm 3 trường:
     * `sender` (`Văn bản`): `VNeID` *(hoặc biến Người gửi từ `Đầu vào phím tắt` nếu muốn)*
     * `message` (`Văn bản`): chạm vào ô giá trị → chọn biến **`Đầu vào phím tắt`** (**`Shortcut Input`** → chọn thuộc tính *Nội dung / Content* nếu iOS hỏi).
     * `device` (`Văn bản`): `iPhone cua Khanh`
4. Bấm **Xong (Done)** để lưu.

*(Mẹo nếu dùng cách tối giản hơn: đổi **Request Body** sang **Tệp (File)** rồi chọn thẳng `Đầu vào phím tắt` — backend hỗ trợ cả `JSON` lẫn `text/plain`.)*

---

## 4. Kiểm tra nhanh trong 10 giây (Test thực tế)

1. Nhờ một máy khác (hoặc tự nhắn SMS tới chính số của anh) tin nhắn có chữ:
   ```text
   VNeID test 123456
   ```
2. Vì chưa ai bấm `arm`, trong vòng **1–2 giây**, anh sẽ nhận ngay cảnh báo bảo mật qua Telegram:
   * `🚨 CẢNH BÁO BẢO MẬT VNeID — PHÁT HIỆN SMS OTP MỒ CÔI!`
   * Toàn bộ dãy `123456` được tự động che thành `******`.
3. Để chỉ kiểm tra kết nối từ iPhone mà không phát còi mồ côi, thêm trường JSON `"test": true` (`Boolean`) khi chạy tay 1 phím tắt test — server sẽ phản hồi `✅ [TEST KẾT NỐI]`.

---

## 5. API điều khiển cho Admin / Agent nội bộ

* `POST /api/vneid-otp/arm` (`require_admin`): `{"purpose": "...", "ttl_seconds": 180, "force": false}` → trả `session_id`.
* `GET /api/vneid-otp/wait?session_id=...&timeout=90` (`require_admin`): chặn đợi tới khi nhận OTP hoặc hết hạn; trả `otp` đúng 1 lần duy nhất rồi xóa ngay.
* `POST /api/vneid-otp/disarm` (`require_admin`): hủy phiên lắng nghe và xóa OTP còn tồn.
* `GET /api/vneid-otp/status` (`require_admin`): xem trạng thái `armed`, `orphan_count`, 15 sự kiện gần nhất (luôn che số).
* `POST /api/vneid-otp/rotate-key` (`require_admin`): xoay khóa bí mật mới mã hóa Fernet lưu vào `app_settings` (`settings_store` / `SECRET_KEYS`).
