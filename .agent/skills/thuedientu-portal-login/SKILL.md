---
name: thuedientu-portal-login
description: >-
  Đăng nhập tự động Cổng Thuế điện tử Việt Nam (thuedientu.gdt.gov.vn) bằng
  tài khoản Doanh nghiệp (4401053694-QL), giải Captcha ImageServlet bằng
  ddddocr nội bộ, trích xuất trọn bộ cookie phiên (JSESSIONID, TS0170a754*) và
  dse_sessionId lưu mã hóa Fernet thẳng vào CSDL ksp-pdfsign (ksp.db ->
  app_settings). Hỗ trợ tùy chọn --browser để nạp cookie và mở tab trực tiếp
  trên Chrome CDP windows-dev. Dùng khi người dùng yêu cầu đăng nhập cổng thuế
  lấy cookie bỏ vào ksp-pdfsign hoặc kiểm tra phiên thuedientu.
---

# Đăng Nhập Cổng Thuế Điện Tử (`thuedientu.gdt.gov.vn`) & Lưu Cookie Vào `ksp-pdfsign`

Skill này tự động đăng nhập phân hệ **Doanh nghiệp** trên **Cổng Thuế điện tử** (`https://thuedientu.gdt.gov.vn/etaxnnt/Request`), giải mã xác nhận 5 ký tự (`/etaxnnt/servlet/ImageServlet`) bằng `ddddocr`, lấy toàn bộ cookie phiên (`JSESSIONID`, `TS0170a754`, `TS0170a754030`) cùng `dse_sessionId`, và lưu **mã hóa Fernet** trực tiếp vào bảng `app_settings` của `ksp-pdfsign` (`backend/data/ksp.db`).

## 1. Thông Số Hệ Thống & Lưu Trữ Trong `ksp-pdfsign`

- **Cổng:** `https://thuedientu.gdt.gov.vn/etaxnnt/Request`
- **Tài khoản mặc định (INUT JSC):** `4401053694-QL` (`login_type=01` — Người nộp thuế)
- **File cấu hình bí mật cục bộ (quyền `0600`, ngoài Git):** `/home/ksp/.config/inut-tax/.env`
- **CSDL `ksp-pdfsign`:** `/home/ksp/ksp-pdfsign/backend/data/ksp.db` (`app_settings`, mã hóa qua `app.crypto.encrypt` với khóa `backend/data/crypto.key`)
  - `thuedientu_username`: tên đăng nhập (`4401053694-QL`)
  - `thuedientu_password_enc`: mật khẩu đã mã hóa Fernet
  - `thuedientu_cookies`: chuỗi `Cookie:` header hoàn chỉnh (đã mã hóa Fernet)
  - `thuedientu_cookies_json`: JSON danh sách đầy đủ cookie (`name`, `value`, `domain`, `path`, `httpOnly`, `secure`, `expires`) đã mã hóa Fernet
  - `thuedientu_dse_session_id`: `dse_sessionId` phiên WebSphere hiện hành (đã mã hóa Fernet)
  - `thuedientu_cookies_updated_at`: mốc cập nhật UTC ISO-8601
- **Script CLI:** [thuedientu_portal.py](./scripts/thuedientu_portal.py)

## 2. Nguyên Tắc An Toàn

1. **Không lộ bí mật:** Lệnh `login`, `status`, `sync-password` tuyệt đối không in mật khẩu, raw cookie hay `dse_sessionId` ra terminal/chat/Git.
2. **Chống khóa tài khoản:** Giới hạn thử Captcha tối đa `6` lần (`--max-attempts`) và dừng ngay lập tức nếu cổng báo sai mật khẩu/tài khoản.
3. **Không tự ký nộp tờ khai hay lập Giấy nộp tiền:** Skill chỉ cấp và lưu cookie phiên hợp lệ để người dùng hoặc module tra cứu sử dụng.

## 3. Quy Trình Sử Dụng

### Đăng nhập & bỏ cookie vào `ksp-pdfsign` (`login`)

```bash
python3 /home/ksp/ksp-pdfsign/.agent/skills/thuedientu-portal-login/scripts/thuedientu_portal.py login
```

- Nếu cookie + `dse_sessionId` lưu trong `ksp.db` vẫn còn sống (`corporateHomeProc` xác thực được), lệnh trả `status: "already_authenticated"` ngay.
- Thêm `--force` để đăng nhập lại lấy cookie mới; thêm `--browser` nếu muốn nạp cookie vừa lấy vào Chrome CDP (`windows-dev:9228`) và mở tab `thuedientu.gdt.gov.vn` để thao tác trực tiếp.

### Kiểm tra phiên & cookie đã lưu (`status`)

```bash
python3 /home/ksp/ksp-pdfsign/.agent/skills/thuedientu-portal-login/scripts/thuedientu_portal.py status
```

### Đọc cookie từ `ksp-pdfsign` để dùng trong script (`export-cookie` / Python SDK)

- Qua CLI (xuất file `0600` an toàn):
  ```bash
  python3 /home/ksp/ksp-pdfsign/.agent/skills/thuedientu-portal-login/scripts/thuedientu_portal.py export-cookie --format json --out /tmp/thuedientu_cookie.json
  ```
- Trực tiếp trong Python backend `ksp-pdfsign`:
  ```python
  from app import crypto
  from app.db import AppSetting, get_session

  for db in get_session():
      cookie_header = crypto.decrypt(db.get(AppSetting, "thuedientu_cookies").value)
      dse_sid = crypto.decrypt(db.get(AppSetting, "thuedientu_dse_session_id").value)
  ```

### Đồng bộ lại mật khẩu `4401053694-QL` từ Chrome `DKSD_HaiQuan_Profile`

```bash
python3 /home/ksp/ksp-pdfsign/.agent/skills/thuedientu-portal-login/scripts/thuedientu_portal.py sync-password
```
