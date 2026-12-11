---
name: bhxh-portal-login
description: >-
  Kiểm tra phiên đăng nhập, khởi động trình duyệt Chrome tương tác (CDP) kèm ứng
  dụng ký số vss-declaration.exe trên máy Windows DESKTOP-O3VN908 (windows-dev /
  192.168.1.12), bật quyền Local Network Access và mở sẵn form đăng nhập Cổng
  Dịch vụ công BHXH Việt Nam (dichvucong.baohiemxahoi.gov.vn) cho người dùng tự
  nhập Captcha. Dùng khi người dùng yêu cầu đăng nhập BHXH, kiểm tra phiên BHXH
  còn hạn không, mở sẵn cổng BHXH, hoặc kiểm tra kết nối ứng dụng ký số BHXH.
---

# Đăng Nhập Cổng DVC BHXH Việt Nam (`dichvucong.baohiemxahoi.gov.vn`)

Skill này chuẩn hóa thao tác kiểm tra hạ tầng, kiểm tra phiên JWT và chuẩn bị màn hình đăng nhập **Cổng Dịch vụ công BHXH Việt Nam** (`https://dichvucong.baohiemxahoi.gov.vn`) chạy trên trình duyệt Chrome tương tác của máy Windows **`DESKTOP-O3VN908`** (`windows-dev` / `192.168.1.12`), nơi cắm USB Token **WIN-CA** và cài sẵn ứng dụng ký số **`vss-declaration.exe`**.

## 1. Thông Số Hệ Thống & Đơn Vị (Không Chứa Bí Mật)

- **Cổng:** `https://dichvucong.baohiemxahoi.gov.vn`
- **URL mở popup đăng nhập đơn vị:** `https://dichvucong.baohiemxahoi.gov.vn/#/index?login=1&url=%2Fke-khai%2Fke-khai-don-vi&queryUrl=`
- **Đơn vị mặc định (Tổ chức):** CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT
  - **MST đăng nhập:** `4401053694`
  - **Mã đơn vị kê khai:** `4401053694DQN74`
  - **Cơ quan BHXH quản lý:** BHXH cơ sở Tuy Hòa (`05410`)
- **Máy Windows vận hành:** `windows-dev` (`DESKTOP-O3VN908`, LAN `192.168.1.12`)
  - **Chrome CDP port:** `127.0.0.1:9228` (Interactive Session 1 — `DESKTOP-O3VN908\KSP`)
  - **Chrome profile:** `C:\Users\KSP\AppData\Local\Google\Chrome\DKSD_HaiQuan_Profile`
  - **Node.js runtime:** `C:\ProgramData\n-storage-toolchains\node-v24.18.1-win-x64\node.exe`
  - **Ứng dụng ký số BHXH:** `C:\Program Files (x86)\Vietnam Social Security\Vietnam Social Security Declaration\vss-declaration.exe` (lắng nghe `https://+:61505/`, kiểm tra trong trang qua `window.VssSigning.checkPort()`)
- **File cấu hình bí mật cục bộ (ngoài Git, quyền `0600`):** `/home/ksp/.config/inut-bhxh/.env`
- **Script CLI:** [bhxh_portal.py](./scripts/bhxh_portal.py)

## 2. Nguyên Tắc Bắt Buộc (Guardrails)

1. **Không tự giải hay chuyển tiếp Captcha:** Tuyệt đối không OCR, không giải tự động, không trích xuất ảnh/DOM/base64 của mã kiểm tra (Captcha) gửi qua Telegram và không tự bấm nút `Đăng nhập`. Người dùng phải tự gõ mã kiểm tra trực tiếp trên cửa sổ Chrome hiển thị của `windows-dev` (qua AnyDesk/UltraViewer hoặc màn hình trực tiếp).
2. **Không tạo cronjob giữ phiên (keep-alive):** Cổng `dichvucong.baohiemxahoi.gov.vn` cấp JWT có `exp` hết hạn cứng sau **30 phút** kể từ lúc đăng nhập, không có `refresh_token`. Ping API hay thao tác trên trang **không** gia hạn được `exp`; chỉ cần lưu tạm hồ sơ trên cổng trước khi hết hạn rồi đăng nhập lại khi cần.
3. **Không tự ký số hoặc nộp hồ sơ:** Mọi thao tác bấm `Kê khai`, nhập PIN USB Token **WIN-CA**, hoặc gửi hồ sơ lên cơ quan BHXH chỉ thực hiện sau khi người dùng kiểm tra và xác nhận rõ ràng.
4. **Bảo vệ bí mật:** Tuyệt đối không lưu mật khẩu/PIN/JWT vào Git, `SKILL.md`, câu trả lời chat hoặc log. Giữ thư mục `/home/ksp/.config/inut-bhxh` ở quyền `0700` và file `.env` ở quyền `0600`.
5. **Dọn tệp tạm trên Windows:** Script tự động tạo tệp tạm có hậu tố ngẫu nhiên trong `C:\ksp\` trên `windows-dev` và xóa ngay trong `finally` (đồng thời xóa ngay file JSON cấu hình khi Node.js vừa đọc vào bộ nhớ).

## 3. Thiết Lập Cấu Hình Lần Đầu

Khởi tạo file mẫu `/home/ksp/.config/inut-bhxh/.env` (quyền `0600`, không ghi đè nếu đã tồn tại):

```bash
python3 .agent/skills/bhxh-portal-login/scripts/bhxh_portal.py init-config
```

Sau đó người dùng tự mở `/home/ksp/.config/inut-bhxh/.env` và điền `BHXH_ORG_PASSWORD` (nếu muốn `prepare` điền sẵn mật khẩu; có thể để trống để tự nhập tay hoặc dùng trình quản lý mật khẩu của Chrome). Các khóa hỗ trợ:

```env
BHXH_ORG_USERNAME=4401053694
BHXH_ORG_PASSWORD=
BHXH_PERSONAL_USERNAME=
BHXH_PERSONAL_PASSWORD=
BHXH_SSH_HOST=windows-dev
BHXH_SSH_CONFIG=/home/ksp/.ssh/config
BHXH_SSH_KEY=/home/ksp/.ssh/id_ed25519
BHXH_CDP_PORT=9228
BHXH_VSS_PORT=61505
```

## 4. Quy Trình Vận Hành Chuẩn

### Bước 1: Kiểm tra trạng thái hạ tầng & phiên JWT hiện tại

```bash
python3 .agent/skills/bhxh-portal-login/scripts/bhxh_portal.py status
```

Kết quả JSON cho biết:
- `cdp_listening`: Chrome CDP (`9228`) đã chạy hay chưa.
- `vss_process_pids` và `vss_listening`: `vss-declaration.exe` (`61505`) đã chạy hay chưa.
- `tab_found`, `authenticated`, `mins_left`, `expires_at_vn`: phiên JWT trên tab BHXH còn hiệu lực bao nhiêu phút (không bao giờ in raw token).
- `vss_check_port`: kết quả gọi `window.VssSigning.checkPort()` ngay trong ngữ cảnh trình duyệt.

Nếu `authenticated == true` và còn đủ thời gian thao tác (`mins_left > 5`), có thể làm việc ngay mà không cần chạy `prepare`.

### Bước 2: Khởi động Chrome tương tác & `vss-declaration.exe` (chỉ khi Bước 1 báo chưa chạy)

```bash
python3 .agent/skills/bhxh-portal-login/scripts/bhxh_portal.py ensure-env
```

Lệnh có tính idempotent: cổng nào đang lắng nghe sẽ giữ nguyên, chỉ khởi chạy dịch vụ còn thiếu trong Interactive Session 1 (`DESKTOP-O3VN908\KSP`) qua Scheduled Task tạm rồi xóa task ngay lập tức.

### Bước 3: Mở sẵn màn hình đăng nhập BHXH

- Đăng nhập tài khoản **Tổ chức** (mặc định MST `4401053694`):
  ```bash
  python3 .agent/skills/bhxh-portal-login/scripts/bhxh_portal.py prepare --type org --ensure
  ```
- Đăng nhập tài khoản **Cá nhân** (truyền mã số BHXH/CCCD nếu chưa đặt `BHXH_PERSONAL_USERNAME`):
  ```bash
  python3 .agent/skills/bhxh-portal-login/scripts/bhxh_portal.py prepare --type personal --username <CCCD_HOAC_MA_BHXH>
  ```
- Chỉ điền tên đăng nhập, không tự điền mật khẩu: thêm cờ `--no-password`.
- Đang có phiên còn hạn nhưng vẫn muốn mở lại form đăng nhập: thêm cờ `--force`.
- Tùy chỉnh trang đích sau khi đăng nhập: thêm `--target-url /tra-cuu/lich-su-ke-khai` (mặc định `/ke-khai/ke-khai-don-vi`).

Khi lệnh in `status: "awaiting_user_captcha"`:
1. **Dừng lại** và báo người dùng mở **AnyDesk / UltraViewer** vào `windows-dev` (`DESKTOP-O3VN908`).
2. Nhắc người dùng kiểm tra cửa sổ Chrome đang bật sẵn popup **Đăng nhập**, gõ **mã kiểm tra (Captcha)** (và mật khẩu nếu `password_filled == false`) rồi bấm **ĐĂNG NHẬP**.
3. Sau khi người dùng phản hồi đã đăng nhập, chạy lại **Bước 1 (`status`)** để xác nhận `authenticated: true` và ghi nhận mốc hết hạn JWT (+30 phút).

### Bước 4: Bật quyền Local Network Access (chỉ khi ký số báo không thấy plugin)

Nếu `vss_listening == true` nhưng `vss_check_port.ok == false` (Chrome chặn gọi `https://localhost:61505` do chính sách Local Network Access):

```bash
python3 .agent/skills/bhxh-portal-login/scripts/bhxh_portal.py enable-lna
```

Sau đó tải lại tab BHXH (chỉ tải lại khi chưa có dữ liệu nhập dở chưa lưu tạm) và chạy lại `status` để xác nhận `vss_check_port.ok == true`.

## 5. Xử Lý Sự Cố Thường Gặp

| Hiện tượng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `SSH` lỗi quyền hoặc không tìm thấy host | Profile Antigravity đổi `HOME` | Script đã mặc định truyền `-F /home/ksp/.ssh/config -i /home/ksp/.ssh/id_ed25519`; kiểm tra LAN tới `192.168.1.12` hoặc chạy `scripts/discover_windows_host.py`. |
| `cdp_listening: false` | Chrome interactive trên `windows-dev` chưa mở | Chạy `bhxh_portal.py ensure-env` (hoặc thêm `--ensure` vào `prepare`). |
| `vss_listening: true` nhưng `vss_check_port.ok: false` | Chrome chặn truy cập mạng cục bộ tới `localhost:61505` | Chạy `bhxh_portal.py enable-lna`, rồi kiểm tra lại bằng `status`. |
| `401 Phiên đăng nhập đã hết hạn` | Hết cửa sổ JWT cứng **30 phút** | Chạy `prepare`, nhờ người dùng nhập lại Captcha trên `windows-dev`, rồi kiểm tra lại `status`. |
| Cảnh báo quyền file `.env` không phải `0600` | File cấu hình bị mở quyền đọc rộng | Chạy `chmod 700 /home/ksp/.config/inut-bhxh && chmod 600 /home/ksp/.config/inut-bhxh/.env`. |
