---
name: bhxh-portal-login
description: >-
  Đăng nhập thẳng và quản lý phiên Cổng Dịch vụ công BHXH Việt Nam
  (dichvucong.baohiemxahoi.gov.vn) trên trình duyệt Chrome tương tác (CDP)
  kèm ứng dụng ký số vss-declaration.exe trên máy Windows DESKTOP-O3VN908
  (windows-dev / 192.168.1.12). Tự động khởi động Chrome/VSS khi thiếu,
  đồng bộ mật khẩu đã lưu từ Chrome DKSD profile vào .env (0600), giải
  Captcha bằng ddddocr nội bộ, bật quyền Local Network Access và điều hướng
  vào trang kê khai. Dùng khi người dùng yêu cầu đăng nhập BHXH, vô thẳng cổng
  BHXH, kiểm tra phiên BHXH còn hạn không, hoặc kiểm tra kết nối ký số BHXH.
---

# Đăng Nhập Cổng DVC BHXH Việt Nam (`dichvucong.baohiemxahoi.gov.vn`)

Skill này giúp kiểm tra hạ tầng, tự động đăng nhập thẳng và chuẩn bị sẵn phiên làm việc **Cổng Dịch vụ công BHXH Việt Nam** (`https://dichvucong.baohiemxahoi.gov.vn`) trên trình duyệt Chrome tương tác của máy Windows **`DESKTOP-O3VN908`** (`windows-dev` / `192.168.1.12`), nơi cắm USB Token **WIN-CA** và cài sẵn ứng dụng ký số **`vss-declaration.exe`**.

## 1. Thông Số Hệ Thống & Đơn Vị (Không Chứa Bí Mật)

- **Cổng:** `https://dichvucong.baohiemxahoi.gov.vn`
- **URL đăng nhập & trang đích mặc định:** `https://dichvucong.baohiemxahoi.gov.vn/#/index?login=1&url=%2Fke-khai%2Fke-khai-don-vi&queryUrl=`
- **Đơn vị mặc định (Tổ chức):** CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT
  - **MST đăng nhập:** `4401053694`
  - **Mã đơn vị kê khai:** `4401053694DQN74`
  - **Cơ quan BHXH quản lý:** BHXH cơ sở Tuy Hòa (`05410`)
- **Máy Windows vận hành:** `windows-dev` (`DESKTOP-O3VN908`, LAN `192.168.1.12`)
  - **Chrome CDP port:** `127.0.0.1:9228` (Interactive Session 1 — `DESKTOP-O3VN908\KSP`)
  - **Chrome profile:** `C:\Users\KSP\AppData\Local\Google\Chrome\DKSD_HaiQuan_Profile`
  - **Node.js runtime:** `C:\ProgramData\n-storage-toolchains\node-v24.18.1-win-x64\node.exe`
  - **Ứng dụng ký số BHXH:** `C:\Program Files (x86)\Vietnam Social Security\Vietnam Social Security Declaration\vss-declaration.exe` (lắng nghe `https://+:61505/`, kiểm tra trong trang qua `window.VssSigning.checkPort()`)
- **Python venv giải Captcha (`ddddocr`):** `/home/ksp/ksp-pdfsign/backend/.venv/bin/python3` (script tự động chuyển sang `.venv` khi chạy `login` / `sync-password`)
- **File cấu hình bí mật cục bộ (ngoài Git, quyền `0600`):** `/home/ksp/.config/inut-bhxh/.env`
- **Script CLI:** [bhxh_portal.py](./scripts/bhxh_portal.py)

## 2. Nguyên Tắc An Toàn (Guardrails)

1. **Giải Captcha nội bộ có giới hạn chống khóa tài khoản:** Ảnh Captcha đọc trực tiếp trong bộ nhớ từ DOM Chrome bằng `ddddocr` (không lưu ảnh rác, không gửi bên thứ ba); mặc định thử tối đa `6` lần (`--max-attempts`) và **dừng ngay lập tức** nếu cổng báo lỗi sai mật khẩu/tài khoản để tránh khóa tài khoản.
2. **Không tạo cronjob giữ phiên (keep-alive):** Cổng `dichvucong.baohiemxahoi.gov.vn` cấp JWT có `exp` hết hạn cứng sau **30 phút** kể từ lúc đăng nhập, không có `refresh_token`. Ping API hay thao tác trên trang **không** gia hạn được `exp`; chỉ cần lưu tạm hồ sơ trên cổng trước khi hết hạn rồi chạy `login` lại khi cần.
3. **Không tự ký số hoặc nộp hồ sơ:** Mọi thao tác bấm `Kê khai`, nhập PIN USB Token **WIN-CA**, hoặc gửi hồ sơ lên cơ quan BHXH chỉ thực hiện sau khi người dùng kiểm tra và xác nhận rõ ràng.
4. **Bảo vệ bí mật:** Tuyệt đối không lưu/in mật khẩu, PIN hoặc raw JWT vào Git, `SKILL.md`, câu trả lời chat hoặc log. Giữ thư mục `/home/ksp/.config/inut-bhxh` ở quyền `0700` và file `.env` ở quyền `0600`.
5. **Dọn tệp tạm trên Windows:** Script tạo tệp tạm có hậu tố ngẫu nhiên trong `C:\ksp\` trên `windows-dev` và xóa sạch trong `finally` (kể cả `Login Data` tạm khi đồng bộ mật khẩu từ Chrome).

## 3. Đăng Nhập Thẳng Vào Cổng (`login` — Dùng Mặc Định)

Một lệnh duy nhất để vào thẳng cổng BHXH (tự kiểm tra phiên hiện tại, tự khởi động Chrome CDP `9228` + `vss-declaration.exe` `61505` nếu chưa chạy, tự lấy mật khẩu từ Chrome `DKSD_HaiQuan_Profile` nếu `.env` chưa có, giải Captcha `ddddocr`, bấm **ĐĂNG NHẬP**, bật quyền Local Network Access nếu bị chặn, và chuyển vào trang kê khai):

```bash
python3 /home/ksp/ksp-pdfsign/.agent/skills/bhxh-portal-login/scripts/bhxh_portal.py login
```

- **Đích sau khi vào cổng:** mặc định `/ke-khai/ke-khai-don-vi`; đổi bằng `--target-url /tra-cuu/lich-su-ke-khai`.
- **Đăng nhập tài khoản Cá nhân:** truyền `--type personal --username <CCCD_HOAC_MA_BHXH>` (cần cấu hình `BHXH_PERSONAL_PASSWORD` trong `.env` nếu chưa lưu).
- **Buộc đăng nhập lại dù phiên còn hạn:** thêm `--force`.
- **Chế độ thủ công (khi Captcha đổi kiểu hoặc cần người dùng tự gõ):** dùng `prepare --type org --ensure` để mở sẵn form + điền user/pass rồi dừng ở ô Captcha.

## 4. Các Lệnh Hỗ Trợ Khác

### Kiểm tra nhanh hạ tầng, phiên JWT & plugin ký số

```bash
python3 /home/ksp/ksp-pdfsign/.agent/skills/bhxh-portal-login/scripts/bhxh_portal.py status
```

Trả về JSON gồm `cdp_listening`, `vss_listening`, `vss_process_pids`, `session.authenticated`, `session.mins_left`, `session.expires_at_vn`, và `session.vss_check_port`. Nếu `authenticated == true` và `mins_left > 5`, người dùng thao tác được ngay.

### Khởi động Chrome tương tác & `vss-declaration.exe`

```bash
python3 /home/ksp/ksp-pdfsign/.agent/skills/bhxh-portal-login/scripts/bhxh_portal.py ensure-env
```

Có tính idempotent: cổng nào đang lắng nghe sẽ giữ nguyên, chỉ khởi chạy dịch vụ thiếu trong Interactive Session 1 (`DESKTOP-O3VN908\KSP`) qua Scheduled Task tạm rồi xóa task ngay.

### Đồng bộ mật khẩu từ Chrome `DKSD_HaiQuan_Profile` vào `.env`

```bash
python3 /home/ksp/ksp-pdfsign/.agent/skills/bhxh-portal-login/scripts/bhxh_portal.py sync-password --type org
```

Giải mã mục đã lưu (`v10` DPAPI) cho `dichvucong.baohiemxahoi.gov.vn` trong Chrome profile của `windows-dev` và ghi thẳng vào `/home/ksp/.config/inut-bhxh/.env` (quyền `0600`, không in mật khẩu ra stdout).

### Khởi tạo file `.env` mẫu (nếu thiết lập máy mới)

```bash
python3 /home/ksp/ksp-pdfsign/.agent/skills/bhxh-portal-login/scripts/bhxh_portal.py init-config
```

### Bật quyền Local Network Access (khi plugin ký số báo không kết nối được)

```bash
python3 /home/ksp/ksp-pdfsign/.agent/skills/bhxh-portal-login/scripts/bhxh_portal.py enable-lna
```

## 5. Xử Lý Sự Cố Thường Gặp

| Hiện tượng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `SSH` lỗi quyền hoặc không tìm thấy host | Profile agent đổi `HOME` hoặc IP LAN đổi | Script đã mặc định truyền `-F /home/ksp/.ssh/config -i /home/ksp/.ssh/id_ed25519`; kiểm tra LAN `192.168.1.12` hoặc chạy `python3 /home/ksp/ksp-pdfsign/scripts/discover_windows_host.py`. |
| `cdp_listening: false` | Chrome interactive trên `windows-dev` chưa mở | Chạy `login` (tự gọi `ensure-env`) hoặc chạy `ensure-env`. |
| `vss_listening: true` nhưng `vss_check_port.ok: false` | Chrome chặn truy cập mạng cục bộ tới `localhost:61505` | `login` tự gọi `enable-lna`; có thể chạy riêng `enable-lna` rồi reload tab và kiểm tra bằng `status`. |
| `captcha_retry_exhausted` | Captcha đổi nhiễu hoặc OCR hụt quá `--max-attempts` | Chạy lại `login` hoặc dùng `prepare` để mở sẵn màn hình cho người dùng gõ tay qua AnyDesk/UltraViewer. |
| `login_failed` (`credential_error`) | Sai mật khẩu hoặc tài khoản thay đổi | Dừng ngay (không retry); cập nhật mật khẩu trên Chrome hoặc `BHXH_ORG_PASSWORD` trong `/home/ksp/.config/inut-bhxh/.env` (hoặc chạy `sync-password`). |
| `401 Phiên đăng nhập đã hết hạn` | Hết cửa sổ JWT cứng **30 phút** | Chạy lại `login` để cấp JWT mới. |
| Cảnh báo quyền file `.env` không phải `0600` | File cấu hình bị mở quyền đọc rộng | Chạy `chmod 700 /home/ksp/.config/inut-bhxh && chmod 600 /home/ksp/.config/inut-bhxh/.env`. |
