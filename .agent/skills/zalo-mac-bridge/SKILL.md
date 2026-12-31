---
name: zalo-mac-bridge
description: Đọc hội thoại, tìm nhóm/liên hệ theo thread_id chính xác, gửi tin nhắn văn bản và gửi hồ sơ PDF/ảnh từ KSP Vault qua Zalo Web (Chrome đang đăng nhập trên MacBook Pro 192.168.30.77). Kích hoạt khi người dùng yêu cầu kiểm tra tin nhắn Zalo, tìm nhóm Zalo, gửi tin nhắn hoặc gửi báo giá/PDF/ảnh/mã vận đơn SPX qua Zalo từ ksp-pdfsign hoặc MCP inut-crm.
---

# Zalo Web Bridge (Chrome MacBook Pro)

Cầu nối chính thức của `ksp-pdfsign` tới tab Zalo Web (`https://chat.zalo.me`) đang đăng nhập trên Chrome MacBook Pro (`192.168.30.77`, user `macbookpro`) qua **SSH + `osascript`**.

## Nguyên tắc an toàn bắt buộc

1. **Không bao giờ trích xuất cookie, token, secret `localStorage` hay tự vượt QR/CAPTCHA.** Chỉ thao tác DOM hợp lệ trên phiên đã đăng nhập của chủ máy.
2. **Luôn tìm trước (`search`) để lấy `thread_id` chính xác (`g<số>` cho nhóm, `<số>` cho cá nhân, `self` cho My Documents).** Nhiều nhóm trùng tên (ví dụ `PYMID - INUT` `g4964393890029411107` đang hoạt động vs `Pymid - iNut` `g7293593710364256254` trống) — tuyệt đối không gửi mờ theo tên.
3. **Luôn dùng `dry_run: true` (hoặc bước `mode="prepare"` của MCP) và xác nhận với người dùng trước khi gửi cho khách hàng bên ngoài.**
4. **Dùng `thread_id: "self"` (`My Documents`) để kiểm thử gửi PDF/ảnh mới** — không xả tin test vào nhóm đồng nghiệp/khách hàng.
5. **Truyền `idempotency_key` khi có khả năng retry** để SQLite `zalo_send_logs` chống gửi trùng.
6. **Không in giá gốc, tỷ giá nội bộ hoặc bí mật vào tin nhắn gửi khách hàng.**
7. **Không dùng để spam hàng loạt** — backend tự khóa `zalo_min_send_interval_seconds` (mặc định `2s`) và `zalo_max_sends_per_minute` (mặc định `12`).

## Điều kiện phía MacBook Pro

- Máy mở nguồn, không ngủ (sleep).
- Google Chrome đang chạy và giữ tab `https://chat.zalo.me` đã đăng nhập (khuyến nghị đặt ở cửa sổ Chrome riêng).
- Chrome đã bật menu: **View → Developer → Allow JavaScript from Apple Events**.

## Giao diện REST API (`/api/zalo/*`)

Xác thực: **Admin JWT** hoặc **loopback Bearer token**.

| Method & Path | Chức năng |
|---|---|
| `GET /api/zalo/status` | Kiểm tra SSH, Chrome, tab Zalo, `#header`, số badge chưa đọc, trạng thái ô nhập/nháp đính kèm, cấu hình allowlist/rate-limit |
| `GET /api/zalo/threads?limit=20&unread_only=false&cached=false&q=&tag=&customer_id=&due_only=false` | Đọc hội thoại cột trái; khi truyền `cached=true`, `q`, `tag`, `customer_id` hoặc `due_only` sẽ lọc tức thì `<5ms` trên cache CRM `zalo_threads` (không dấu, chuẩn hóa slug tag vd. `iNut PC` ↔ `inut-pc`) |
| `PATCH /api/zalo/threads/{thread_id}` | Gắn tag CRM (`tags`/`add_tags`/`remove_tags`), liên kết `customer_id` (`clear_customer`), `note`, và ngày hẹn `follow_up_at` (`YYYY-MM-DD`) |
| `GET /api/zalo/search?q=<keyword>` | Tìm nhóm/liên hệ, trả về `thread_id`, `dom_id`, `kind`, `name` và lưu cache vào `zalo_threads` |
| `GET /api/zalo/threads/{thread_id}/messages?limit=30&scroll_up_steps=0` | Mở đúng `dom_id`, kiểm tra `#header`, tùy chọn cuộn lên tải lịch sử cũ (`0..5`), đọc tin nhắn kèm `iso_time`, `sender`, `kind`, `status` |
| `GET /api/zalo/logs?thread_id=...&limit=50` | Xem nhật ký gửi và `idempotency_key` (`zalo_send_logs`) |
| `POST /api/zalo/composer/clear` | Dọn bản nháp đính kèm (`Xoá tất cả`) và chữ trong `#richInput` |
| `POST /api/zalo/send-text` | Gửi chữ (`thread_id`, `text`, tùy chọn `expected_name`, `dry_run`, `idempotency_key`) |
| `POST /api/zalo/send-document/{doc_pk}` | Gửi hồ sơ PDF/ảnh trực tiếp từ KSP Vault (`thread_id`, `prefer_signed`, `caption`, `dry_run`, `idempotency_key`) |
| `POST /api/zalo/send-file` | Multipart upload gửi file/ảnh trực tiếp (`file`, `thread_id`, `caption`, `dry_run`, `idempotency_key`; chỉ REST quản trị/loopback, không mở qua MCP) |

Đuôi tệp được phép: `.pdf`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`, `.xlsx`, `.xls`, `.csv`, `.docx`, `.doc`, `.txt`, `.zip` (mặc định tối đa `15 MB`, trần cứng `25 MB`).

## Công cụ MCP `inut-crm`

- **`zalo_read`** (`read`):
  - Kiểm tra kết nối: `{"filters": {"resource": "status"}}`
  - Xem hội thoại chưa đọc: `{"filters": {"resource": "threads", "unread_only": true}}`
  - Tìm nhóm: `{"filters": {"resource": "search"}, "query": "pymid"}`
  - Đọc tin nhắn nhóm: `{"filters": {"resource": "messages", "limit": 20, "scroll_up_steps": 0}, "id": "g4964393890029411107"}`
  - Xem log gửi: `{"filters": {"resource": "logs", "limit": 20}}`
  - Lọc khách theo tag CRM (`<5ms`, không gọi SSH): `{"filters": {"resource": "threads", "tag": "iNut PC"}}` (hỗ trợ `q`, `customer_id`, `due_only`)
- **`zalo_thread_update`** (`write`, 2 bước `prepare` → `execute`):
  - `operation: "update"`, `payload: {"id": "3292352860996020086", "customer_id": 27, "add_tags": ["iNut PC"], "note": "...", "follow_up_at": "2027-01-01"}`
- **`zalo_send`** (`high_risk`, bắt buộc 2 bước `mode="prepare"` → `mode="execute"`, `confirm=true`):
  - `operation: "send_text"`, `payload: {"thread_id": "g...", "text": "...", "dry_run": false, "idempotency_key": "..."}`
  - `operation: "send_document"`, `payload: {"id": <doc_pk>, "thread_id": "g...", "prefer_signed": true, "caption": "...", "dry_run": false, "idempotency_key": "..."}`
  - `operation: "clear_composer"`, `payload: {}`

## Quy trình chuẩn khi gửi

1. Gọi `zalo_read` (`resource="search"`) để xác nhận đúng `thread_id` và đọc vài tin nhắn gần nhất (`resource="messages"`) nếu có nhiều nhóm trùng tên.
2. Gọi `zalo_send` ở chế độ `prepare` (hoặc `dry_run: true`) để xác minh mở đúng nhóm & `#header` khớp.
3. Thực thi `execute` với `confirm: true` và `idempotency_key` rõ nghĩa (vd. `spx-86-thanh-20261231`).
4. Kiểm tra kết quả trả về có `zalo_msg_id` (`bb_msg_id_*`) và trạng thái (`sent` / `received` / `uploading`).
