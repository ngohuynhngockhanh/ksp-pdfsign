---
name: inut-post-production-labeling
description: Quy trình chuẩn sau sản xuất, kiểm định phần cứng, onboarding VNMap/SecoHome và in trọn bộ 6 nhóm tem Clabel 40x30mm nguyên tờ (0 cắt kéo) cho mạch mới iNut Go IoT / PYMID (Box nhôm RK3528, USB Hub 7 cổng 5+2, Hộp Relay 4CH khóa nút, Router Wi-Fi, từng cục USB-RS485 CH340 Wrap-L). Kích hoạt bất cứ khi nào xuất xưởng/hoàn thiện mạch mới, chuẩn hoá cảm biến RS485 9600 8N1, dán tem trọn bộ tủ/hub/relay/router/USB-RS485 sau sản xuất, hoặc chạy quy trình bàn giao thiết bị iNut Go IoT / PYMID.
---

# Quy Trình Sau Sản Xuất & Dán Tem Xuất Xưởng Mạch Mới iNut (`inut-post-production-labeling`)

Skill này chuẩn hoá quy trình **4 pha khép kín** sau khi lắp ráp phần cứng mạch mới **iNut Data Logger (RK3528 + `inut-go-backend`)**, đặc biệt cho cấu hình tủ nhà yến **iNut Go IoT / PYMID** (chuẩn hoá từ thực chiến triển khai & bàn giao `inut_206_44`):

1. **Pha 1 — Pre-Label Hardware & Software Checklist**: Armbian Gate, đo thực địa USB Hub & `lan0`, udev động, chuẩn hoá toàn bộ SHT30 về `9600 8N1`, probe Relay & khóa nút vật lý, cấu hình `inut-go-backend`, kiểm tra Router Wi-Fi.
2. **Pha 2 — Platform Onboarding & eMMC Flush**: Đăng ký **VNMap iNut** + **SecoHome** (100% App API, xử lý synthetic `device_token` boot đầu) → `POST /api/v1/system/storage/flush` chốt xuống eMMC.
3. **Pha 3 — Print Full Set (Bộ 6 nhóm tem Clabel `40×30mm`, 0 cắt kéo)**: Preview kiểm tra mắt từng mẫu → in BLE `CT221B-X420` (`77.88.207.23`) theo đúng kích thước vật lý thật.
4. **Pha 4 — Script Tái Sử Dụng 15 Tờ, REST API / MCP & Final Sign-off**.

---

## 1. Nguyên Tắc Vàng (Hard Invariants — Bắt Buộc Tuyệt Đối)

1. **100% tem nguyên tờ `40×30mm` bóc dán liền — CẤM cắt đôi / dùng kéo cắt**:
   - Mọi nhãn (Box, USB Hub, Relay 4CH, Router, từng cục USB-RS485) đều thiết kế nguyên tờ `40×30mm` (`320×240 dots @ 203.2 DPI`) để kỹ thuật viên bóc khỏi đế là dán ngay, không cắt kéo, bám chắc trong môi trường nhà yến ẩm `80%`.
2. **Đo đúng thực địa cổng USB Hub (`lsusb -t` & `readlink -f /sys/class/net/lan0/device`) trước khi in**:
   - **TUYỆT ĐỐI KHÔNG đoán mò** lỗ cắm `HUB 0.4.1` vs `HUB 0.4.2` (thực tế dây `lan0` Router có thể cắm ở `2-1.4.2` = `HUB 0.4.2` để chừa khe thoáng cạnh cục Relay `0.3`). Phải chạy lệnh kiểm tra trên box sống rồi mới điền tham số `--hub7` và `--lan-target`.
3. **Tự xoay Portrait lossless (`240×320 → 320×240`) cho tem dọc `30×40mm`**:
   - Tem mặt bạc **USB Hub 7 cổng** (`--hub7`) và khe dọc **Hộp Relay 4CH** (`--relay4ch`) mặc định render dọc `240×320 dots` (`orientation=portrait`) để vừa khít mặt dán rộng `28–32mm` mà không lẹm viền hay che đèn LED.
   - Hàm `build_label_tspl()` trong `/home/ksp/ksp-pdfsign/backend/app/clabel.py` tự động `Image.Transpose.ROTATE_90` không suy hao khi đóng gói TSPL cho cuộn `40×30mm`, đồng thời giữ ảnh `--preview-out` thẳng đứng để kiểm tra mắt dễ đọc.
4. **Khóa cứng nút nhấn tại chỗ trên hộp Relay 4CH để tăng độ bền**:
   - Trên `inut-go-backend`: bắt buộc cấu hình `ignore_toggle_button: true` (cả 4 output và 4 input), `group_relay_block_1.button_lock: true`, và tắt poll `FC02` theo cấu hình chuẩn loại bo.
   - Trên tem hộp Relay (`--relay4ch`): **mặc định bắt buộc in khung cảnh báo đảo màu `ĐÃ KHÓA NÚT NHẤN TẠI CHỖ (TĂNG ĐỘ BỀN)`**. Chỉ truyền `--no-button-locked` khi dự án có yêu cầu riêng cho phép bấm nút cơ tại chỗ.
5. **Chuẩn hoá toàn bộ cảm biến SHT30 RS485 về `9600 8N1`, Slave ID 1 & dùng 100% `/dev/ttyInutHub_*`**:
   - **KHÔNG ghi mò thanh ghi**: luôn đọc kiểm tra `FC03` thanh ghi `0x07D0` (Slave ID = `1`) và `0x07D1` (Baudrate code: `0=2400`, `1=4800`, `2=9600`) trước khi ghi `FC06 0x07D1=2`.
   - Test đổi **1 cảm biến trước**, verify đọc lại ở `9600 8N1` (áp dụng tức thì không cần cắt nguồn) rồi mới đồng bộ toàn bộ các con còn lại.
   - **Cấm `/dev/ttyUSB*`** trong `config.yaml`: 100% bus RS485 bắt buộc trỏ qua symlink động `/dev/ttyInutHub_<hub>_<port>[_<subport>]` (không để symlink trùng `/dev/ttyInutHub_1_4`).
6. **Bắt buộc Preview → Kiểm tra mắt (`read_file`) → In BLE giãn cách `2–3s` → Không in trùng `sanxuat_v1.1`**:
   - Luôn chạy `--dry-run --preview-out <file.png>` và mở ảnh bằng `read_file` kiểm tra dấu tiếng Việt, độ sắc nét, không tràn/cắt chữ, khớp số lỗ USB thực đo trước khi in thật.
   - Kiểm tra sổ `sanxuat_device_labels` (`GET /api/clabel/sanxuat-devices`) trước khi in `--sanxuat-v1.1`; nếu thiết bị đã có `is_clabel_printed=true` (`clabel_print_count >= 1`) thì **không in trùng**.
   - Mỗi tờ chỉ in `--copies 1`, giãn cách `sleep 3` giữa các lệnh gửi tới `CT221B-X420` (`03:22:32:84:D6:7F` qua `77.88.207.23`) để BLE GATT ổn định (~3.0–3.7s/tờ).
7. **Zero Secrets & Zero Direct DB Access**:
   - Không lưu hay in mật khẩu Wi-Fi khách, `device_token`, API token, hay hash `/etc/shadow` vào log/Git/chat.
   - Onboarding SecoHome **100% qua App API** (`secohome-onboard.mjs`, theo skill `secohome-onboarding`); quản trị VNMap tuân thủ `ephemeral-admin-credentials` (tạo tài khoản tạm và xóa sạch ngay sau khi xong).

---

## 2. Quy Trình 4 Pha Chi Tiết

### Pha 1 — Pre-Label Hardware & Software Checklist (Trên Box `root@77.88.<X>.<Y>`)

Thực hiện tuần tự trước khi onboarding cloud và trước khi in tem:

1. **Armbian Legacy Account Gate (RK3518 / RK3528)**:
   - Nếu thiết bị có số thứ tự **trước `inut_209_4` (`77.88.209.4`)** (hoặc chưa rõ nguồn image) và chưa có trong danh sách đã xử lý sạch: **DỪNG và BÁO NGAY cho người dùng**, yêu cầu xóa tài khoản mặc định `armbian` (kiểm tra `id armbian`, `/home/armbian/{.cache,.history,.sudo_as_admin_successful}`, kích thước `/var/log/btmp`; tuyệt đối không in hash `/etc/shadow`).
2. **Đo thực địa cây USB Hub, CH340 & giao diện mạng `lan0`**:
   ```bash
   ssh root@77.88.<X>.<Y> '
     echo "=== USB TREE ===" && lsusb -t
     echo "=== INUT HUB SYMLINKS ===" && ls -la /dev/ttyInutHub_*
     echo "=== LAN0 PHYSICAL PORT ===" && readlink -f /sys/class/net/lan0/device
     echo "=== LAN0 CONFIG ===" && cat /etc/network/interfaces.d/lan0
   '
   ```
   - Quy ước ánh xạ trên box nhôm RK3528:
     - **USB 2.0 (lỗ Đen)** = **`HUB 0`** (Bus 2, vd. `2-1.x`: Relay 4CH, cảm biến tầng trên cùng, USB-LAN `lan0`).
     - **USB 3.0 (lỗ Xanh)** = **`HUB 1`** (Bus 1, vd. `1-1.x`: dàn cảm biến SHT30 tầng 1–3).
   - Xác nhận đã cài đủ bộ udev động: `/usr/local/sbin/inut-usb-hub-symlink.sh`, `/usr/local/sbin/inut-usb-perms.sh`, `/etc/udev/rules.d/23-inut-4g.rules`, `/etc/udev/rules.d/99-inut-usb-permissions.rules` để chịu đựng đổi số `ttyUSB*` khi rút cắm/swap Hub.
   - Ghi lại **bảng mapping thực tế** từng lỗ (`1_1..1_4_3`, `0_1..0_3`, và lỗ `lan0` như `0_4_2`) để dùng ở Pha 3.
3. **Chuẩn hoá toàn bộ cảm biến SHT30 RS485 về `9600 8N1`, Slave ID 1**:
   - Quét từng cổng cảm biến ở cả `4800` và `9600` (ID `1`).
   - Với các cảm biến đang ở `4800`:
     1. Đọc xác nhận `FC03` địa chỉ `0x07D0` (`2000`, qty=`2`) → phải trả `(SlaveID=1, BaudCode=1)`. Nếu không khớp, **DỪNG** và kiểm tra đúng register map trong `/home/ksp/inut-go-iot` (không ghi mò).
     2. Ghi `FC06` địa chỉ `0x07D1` (`2001`) = `2` (`9600 bps`) trên **1 cảm biến thử nghiệm trước**.
     3. Đọc lại ngay ở `9600 8N1` (`FC03 0x0000` qty=`2` Nhiệt/Ẩm và `0x07D1` == `2`). Cảm biến SHT30 áp dụng tức thì không cần power-cycle.
     4. Chuẩn hoá hết toàn bộ cảm biến còn lại về `9600 8N1`, Slave ID `1`.
4. **Probe bo Relay 4CH RS485 (`TYPE_2` / `TYPE_3`) & khóa nút tại chỗ**:
   - Probe thật trên cổng Relay (vd. `/dev/ttyInutHub_0_3`, `9600 8N1`, Slave ID `1`):
     - Test `FC01` / `FC02` với `qty=8` và `qty=4`, test `FC05 addr=0 ON/OFF` kèm readback xác nhận chính xác kiểu bo (thường gặp: `TYPE_2_FWD8_INPUT_ON` cho bo hộp 4CH dùng `FC01/02 qty=8`, `reserve_relay: false`, `reserve_button: true`, `active_low: true`, hoặc `TYPE_3` nếu phần cứng khác). Trả relay về trạng thái ban đầu sau khi test.
   - Bắt buộc áp đặt **khóa cứng nút vật lý**: `ignore_toggle_button: true` (trên cả output và input), `group_relay_block_1.button_lock: true`, tắt poll `FC02` định kỳ để tránh nhiễu/bấm nhầm làm hỏng tải.
5. **Cấu hình & kiểm định `inut-go-backend` (`:2090`)**:
   - Xác nhận `inut-go-backend.service` `active (running)` trên `:2090` / `:2023`, `ota-mqtt` `online` (`OTA_MQTT_PERSISTENT_DATASTREAM=1`), `tinc@inut` `active`.
   - Cấu hình đúng `site_title`, `node_name`, `node_code` (`cast<X>.<Y>`), `mode: "real"`, branding/partner (vd. PYMID: `partner_enabled: true`, `partner_name: "Pymid"`, `partner_url: "https://pymid.vn"`, `thermal_mode_locked: true`), `scaling` ẩn sạch module không mua (`audio`, `ampe`, `nh3`, `alarm`, `virtual_mode` = `0`).
   - Kiểm tra `GET http://127.0.0.1:2090/api/v1/state` (đo 2 lần cách nhau `5–10s`):
     - 100% bus dùng `/dev/ttyInutHub_*` và `9600 8N1`.
     - Đủ 100% cảm biến `connected: true`, `data_quality: "GOOD"`, `fault: ""`, `tx/rx` tăng đều.
     - Đủ 100% kênh Relay `connected: true`, `feedback_verified: true`.
     - Logic tầng (`floor_1..N`, vd. 2 CB → 1 Relay, `series_gate_output_ids: []`, `disable_sensor_average: true`, `quorum_1`, `misting_window`) hoạt động khớp hợp đồng.
   - Nếu tiện, chạy kiểm tra nhanh giao diện Web `http://77.88.<X>.<Y>:2090` (desktop `1440×900` & mobile `390×844`) đảm bảo `0` lỗi console/pageerror và ẩn sạch mục không mua.
6. **Kiểm tra Router Wi-Fi gắn cổng `lan0` (vd. Kasda KW5515)**:
   - Xác nhận `lan0` nhận IP từ Router và `ping <ROUTER_IP>` thông suốt, giữ nguyên `/etc/network/interfaces.d/lan0` (`dhcp`, `metric 100`).
   - Xác minh trên Router:
     - **Operation Mode:** `Gateway Mode`.
     - **LAN IP & DHCP:** Khác `192.168.0.1` và `192.168.1.1` (chuẩn dự án: **`192.168.30.1/24`**, DHCP Server bật).
     - **WAN Mode:** **`Dynamic IP` (DHCP Client)** để cắm mạng nhà khách là có Internet ngay.
     - **Wi-Fi 2.4GHz:** Đúng `SSID` dự án (vd. `PYMID`), `WPA/WPA2-PSK` (AES/CCMP), đúng mật khẩu bàn giao (xác nhận trực tiếp trên giao diện Router, không đoán).

---

### Pha 2 — Platform Onboarding (VNMap iNut + SecoHome) & Chốt eMMC

1. **Onboarding lên VNMap iNut (`truyenthanh-strapi`)**:
   - Đọc và tuân thủ skill `ephemeral-admin-credentials` (tạo tài khoản tạm, tuyệt đối không lưu/in mật khẩu admin thật, xóa sạch tài khoản tạm + bảng liên kết sau khi xong).
   - Tra cứu trước nhóm `device` & `agency` đích (vd. `"Nhà Yến Anh Khoa Kĩ Thuật"`) và kiểm tra chưa tồn tại `cast<X>.<Y>` để tránh trùng lặp.
   - Tạo node qua Strapi REST API `POST /api/nodes` theo đúng quy ước các node mẫu cùng nhóm (`mqtt_id: "cast<X>.<Y>"`, `label: "<X>.<Y> - <Tên khách>"`, `type: "sbroadcast"`, đúng `device` ID).
   - Xác nhận Strapi `afterCreate` lifecycle tự sinh bản ghi `inut_nodes` tương ứng (`auth_key_cnt >= 1`), kiểm tra lại `GET /api/nodes/<id>` sau ~15s thấy `last_seen` và `realtime_info` lên live từ box.
2. **Onboarding lên SecoHome (100% App API qua `secohome-onboard.mjs`)**:
   - Đọc và tuân thủ tuyệt đối skill `secohome-onboarding` (**0 truy cập trực tiếp SQLite/Redis của SecoHome**).
   - **Kiểm tra bẫy synthetic `device_token` boot đầu trên box Go (`inut-go-backend`)**:
     - Lần boot đầu, `inut-go-backend` có thể tự tổng hợp `device_token = md5("iotpro:cast<X>.<Y>")` vào `/opt/inut-go-backend/iotpro_root.json` và bảng `kv_settings` (`_ram_first_iotpro_root_json`, `iotpro_device_token`).
     - Vì `secohome-onboard.mjs` luôn kích hoạt với `override_existing=false`, nếu box đã có synthetic token chưa đăng ký trên SecoHome, lệnh `--apply` sẽ bị từ chối (`activate-failed:1`).
     - **Cách xử lý chuẩn trước `--apply`** (chỉ khi box chưa onboard trên SecoHome): backup `iotpro_root.json`, xóa `device_token` về `""` đồng bộ trên disk (`/opt/inut-go-backend/iotpro_root.json` & `/opt/inut-go-backend/data/iotpro_root.json`), RAM SQLite (`/dev/shm/inut-go-ram-*/core.sqlite3`) và eMMC SQLite (`/opt/inut-go-backend/data/core.sqlite3`), rồi `systemctl restart inut-go-backend` (xác nhận live `iotpro.device_token` rỗng).
   - **Chạy 4 bước chuẩn CLI `secohome-onboard.mjs`**:
     ```bash
     # 1. Tra cứu Agency đích & kiểm tra node chưa tồn tại
     node /home/ksp/inut-fk3u-plc/scripts/secohome-onboard.mjs agencies --q "<Tên Agency>"
     node /home/ksp/inut-fk3u-plc/scripts/secohome-onboard.mjs inspect --nodes cast<X>.<Y>

     # 2. Dry-run (bắt buộc ok=true, conflicts=0, failed=0)
     node /home/ksp/inut-fk3u-plc/scripts/secohome-onboard.mjs \
       --agency "<Tên Agency>" \
       --owner <owner_user> \
       --node-manager <manager_user> --manager-agency-role manager \
       --nodes cast<X>.<Y> \
       --label-template "<X>.<Y> - <Tên khách>" \
       --type I1 \
       --dry-run

     # 3. Apply (sau đó chạy lặp 1 lần nữa xác nhận idempotent: created=0, already_onboarded=1)
     node /home/ksp/inut-fk3u-plc/scripts/secohome-onboard.mjs \
       --agency "<Tên Agency>" \
       --owner <owner_user> \
       --node-manager <manager_user> --manager-agency-role manager \
       --nodes cast<X>.<Y> \
       --label-template "<X>.<Y> - <Tên khách>" \
       --type I1 \
       --apply

     # 4. Verify độc lập (dùng --allow-offline cho box inut-go-backend không chạy inut-p2p shadow)
     node /home/ksp/inut-fk3u-plc/scripts/secohome-onboard.mjs verify \
       --agency "<Tên Agency>" \
       --nodes cast<X>.<Y> \
       --expect-owner <owner_user> \
       --expect-manager <manager_user> --manager-agency-role manager \
       --allow-offline
     ```
   - Xác nhận: `verify` exit `0`, `has_device_token: true (32 chars)`, `redis_db1_synced: true`, và trên box `inut-go-backend` ghi nhận nhận đủ **3/3 ACK (`MakeSession -> Activate -> i_get`)**.
3. **Chốt RAM-First xuống eMMC (Bắt buộc sau khi config & sau khi nhận `device_token` thật)**:
   ```bash
   ssh root@77.88.<X>.<Y> '
     curl -sS -X POST http://127.0.0.1:2090/api/v1/system/storage/flush
     btrfs filesystem sync / && sync
   '
   ```
   - Bắt buộc thấy `"ok": true`, `"emmc_writable": true` và kiểm tra `sha256` (chỉ đối chiếu 12 ký tự đầu hash, không in raw token) khớp giữa `iotpro_root.json`, RAM SQLite và eMMC SQLite. Xóa tệp backup tạm `/tmp/iotpro_root.json.bak*` nếu có.

---

### Pha 3 — Bộ 6 Nhóm Tem Clabel `40×30mm` Bắt Buộc (0 Cắt Kéo)

#### 3.1. Bảng kích thước vật lý thật (mm) & quy cách hướng dán

| # | Nhóm tem & CLI flag | Thiết bị & Kích thước thật (mm) | Vùng dán phẳng (mm) | Quy cách tem `40×30mm` (nguyên tờ, 0 cắt kéo) | Số lượng chuẩn |
| :-: | :--- | :--- | :--- | :--- | :-: |
| **1** | **Tem xuất xưởng Box**<br>`--sanxuat-v1.1` | Box nhôm RK3528<br>`84 × 83 × 28 mm` | Mặt nắp trên box | Ngang `40×30mm` (`320×240`). Logo iNut®, `★ MAKE IN VIETNAM`, Model hóa đơn, SN/QR có logo iNut, Pass Wi-Fi AP, NSX, `QC PASS`. Tự ghi sổ `sanxuat_device_labels`. **Kiểm tra tránh in trùng!** | `1` tờ |
| **2** | **Tem cạnh USB Box**<br>`--usb-hub --safe-height-mm 24` | Cạnh hông 2 lỗ USB Box nhôm RK3528 (cao `28mm`) | Cạnh hông cao `≤ 28mm` | Ngang `40×30mm`, nén vùng nội dung an toàn **`--safe-height-mm 24`** (chừa `3mm` trắng trên/dưới, không lẹm góc bo `28mm`). Ghi rõ **`USB HUB 0 ▶` (`USB 2.0 Đen`)** và **`USB HUB 1 ▶` (`USB 3.0 Xanh`)**. | `1` tờ |
| **3** | **Tem mặt bạc Hub 7 cổng**<br>`--hub7 0` & `--hub7 1` | USB Hub 7 cổng 5+2 (vỏ bạc-đen)<br>`~81–85 × 44–46 × 14–24 mm` | Mặt bạc phẳng giữa<br>`~28–32 × 78–80 mm` | **Dọc `30×40mm`** (`240×320`, tự xoay 90° lossless khi in) vừa khít mặt bạc không lẹm viền cao su đen. Sơ đồ chuẩn hàng thực tế: cạnh trái 5 cổng (`◄ .4.2, .4.1, .3, .2, .1`), cạnh phải 2 cổng (`.4.3 ►` đối diện `.4.2`, `.4.4 ►` đi xuống kế tiếp), khung **`DÂY HOST ►`** chỉ đúng cáp nối Box. | `2` tờ<br>(`HUB 0` + `HUB 1`) |
| **4** | **Tem hộp Relay 4CH**<br>`--relay4ch` | Hộp nhựa Relay 4CH RS485<br>`~90–95 × 82 × 40 mm` | Khe dọc giữa domino xanh & 4 lỗ LED<br>`~30–32 × 70 mm` | **Dọc `30×40mm`** (`240×320`, tự xoay 90° lossless) lọt gọn khe giữa không che 4 lỗ LED hay 4 nút Đỏ/Vàng/Xanh/Đen. Ghi rõ `HUB 0.x · ID:1 · 9600 8N1 · 12V`, 4 kênh `K1..K4`, và khung đảo màu **`ĐÃ KHÓA NÚT NHẤN TẠI CHỖ (TĂNG ĐỘ BỀN)`**. | `1` tờ<br>(mỗi hộp Relay) |
| **5** | **Tem Router Wi-Fi**<br>`--router` | Router Wi-Fi (vd. Kasda KW5515 `180 × 115 × 26 mm`) | Mặt trên phẳng rộng | Ngang `40×30mm` (`320×240`). Ghi rõ `Wi-Fi SSID`, `Pass`, `IP Web` (`192.168.30.1`), `WAN: Mạng nhà (Internet)`, `LAN: Cắm → HUB 0.x (LAN0)` theo thực đo `lan0`, chân trang `Không tự ý Reset Router`. | `1` tờ |
| **6** | **Tem Wrap-L USB-RS485**<br>`--rs485-stick` | Cục USB-RS485 CH340 xanh<br>thân phẳng `~40–45 × 18–24 × 12–13 mm` | Cạnh hông lộ trên `12–13mm` + mặt rộng `18–24mm` | **Gập chữ L (`12mm + 18mm = 30mm`)**, 0 cắt kéo: dải trên `12mm` cạnh hông in chữ siêu to (`H1.1 \| CB T1.1`) đọc ngay từ trên xuống khi 5 cục cắm sát nhau trên Hub; đường nét đứt `▼ GẤP 90° ÔM THÂN ▼` ở `y=12mm`; dải dưới `18mm` gập ôm 90° mặt rộng cho siêu bám chắc trong nhà yến ẩm `80%`. | `N` tờ<br>(1 tờ / cục USB-RS485; chuẩn 8 CB + 1 Relay = `9` tờ) |

> **Tổng số tờ cho tủ tiêu chuẩn 4 tầng (8 SHT30 + 1 Relay 4CH + 1 Router):** `1 + 1 + 2 + 1 + 1 + 9 = 15 tờ` (mỗi tờ `1` bản, `0` cắt kéo).

#### 3.2. Kiểm tra máy in, tránh in trùng & quy trình Preview bắt buộc

```bash
# 1. Kiểm tra BLE Gateway (77.88.207.23) & máy in Clabel CT221B-X420 (03:22:32:84:D6:7F)
/home/ksp/ksp-pdfsign/scripts/print_clabel.py --status

# 2. Kiểm tra thiết bị đã có trong sổ sanxuat_device_labels hay chưa (tránh in trùng sanxuat_v1.1!)
printf 'header = "Authorization: Bearer %s"\n' "$(<~/.config/inut-crm/inut-crm.token)" | \
  curl -sS --config - "http://127.0.0.1:2032/api/clabel/sanxuat-devices" | \
  python3 -c 'import sys,json; dev=sys.argv[1]; rows=json.load(sys.stdin)["devices"]; print([r for r in rows if r["device_id"]==dev])' "inut_206_44"
```

- **Bắt buộc chạy `--dry-run --preview-out /tmp/clabel_preview_*.png`** cho từng nhóm tem trước, sau đó dùng công cụ **`read_file`** mở kiểm tra từng file PNG xác nhận:
  1. Đúng mã thiết bị (`inut_XXX_YY`), tên nhà/khách hàng, baud `9600 8N1`.
  2. Đúng từng lỗ Hub (`.1 .. .4.4`), đúng lỗ `LAN0` đã đo thực địa (`.4.2` hoặc lỗ thực tế).
  3. Tem Relay 4CH có rõ khối cảnh báo đảo màu `ĐÃ KHÓA NÚT NHẤN TẠI CHỖ (TĂNG ĐỘ BỀN)`.
  4. Không bể font, không tràn khung, không sai dấu tiếng Việt.

---

### Pha 4 — Script Mẫu Tái Sử Dụng (15 Tờ), REST API / MCP & Final Sign-Off

#### 4.1. Lệnh mẫu hoàn chỉnh tái sử dụng cho tủ tiêu chuẩn (4 tầng · 8 SHT30 · 1 Relay 4CH · 1 Router = 15 tờ)

Chạy lần 1 với `DRY_RUN=1` để sinh toàn bộ ảnh preview vào `/tmp/clabel_preview_<DEVICE_ID>/` và kiểm tra bằng `read_file`; khi mọi ảnh đạt 100%, chạy lại với `DRY_RUN=0` (đặt `PRINT_SANXUAT=0` nếu tem `sanxuat_v1.1` đã in trước đó):

```bash
#!/usr/bin/env bash
set -euo pipefail

PRINT_BIN="/home/ksp/ksp-pdfsign/scripts/print_clabel.py"

# === CẤU HÌNH THỰC ĐỊA CHO MẠCH MỚI (CHỈNH ĐÚNG THEO PHA 1) ===
DEVICE_ID="inut_206_XX"                 # VD: inut_206_44
SITE_LABEL="6.XX Tên Khách"             # VD: 6.44 Chú Lý Phạm
SITE_SHORT="6.XX Khách"                 # Bản gọn cho tem Relay dọc
MFG_DATE="$(date +%d/%m/%Y)"            # Ngày xuất xưởng DD/MM/YYYY
AP_WIFI_PASS="${CLABEL_DEFAULT_WIFI_PASS:-inut12345}"

ROUTER_MODEL="Kasda KW5515"
ROUTER_SSID="PYMID"                     # SSID thực đo trên Router
ROUTER_PASS="<ROUTER_WIFI_PASS>"        # Điền từ Router thực tế (KHÔNG commit vào Git!)
ROUTER_IP="192.168.30.1"
LAN_HUB_PORT=".4.2"                     # ĐO THỰC TẾ bằng readlink -f /sys/class/net/lan0/device!
LAN_TARGET="HUB 0${LAN_HUB_PORT} (LAN0)"

DRY_RUN="${DRY_RUN:-1}"                 # 1 = chỉ preview PNG; 0 = in thật sang CT221B-X420
PRINT_SANXUAT="${PRINT_SANXUAT:-1}"     # 0 nếu đã có trong sổ sanxuat_device_labels
OUT_DIR="/tmp/clabel_preview_${DEVICE_ID}"
mkdir -p "$OUT_DIR"

run_label() {
  local tag="$1"; shift
  local extra=(--preview-out "${OUT_DIR}/${tag}.png" --copies 1)
  if [[ "$DRY_RUN" == "1" ]]; then
    extra+=(--dry-run)
  fi
  echo ">>> [$tag]"
  "$PRINT_BIN" "$@" "${extra[@]}"
  if [[ "$DRY_RUN" != "1" ]]; then
    sleep 3
  fi
}

# 1) Tem xuất xưởng Box (bỏ qua nếu PRINT_SANXUAT=0 để không in trùng)
if [[ "$PRINT_SANXUAT" == "1" ]]; then
  run_label "01_sanxuat" \
    --sanxuat-v1.1 "$DEVICE_ID" \
    --wifi-pass "$AP_WIFI_PASS" \
    --mfg-date "$MFG_DATE"
fi

# 2) Tem cạnh hông USB Box nhôm RK3528 (cao 28mm -> vùng an toàn 24mm)
run_label "02_box_usb" \
  --usb-hub --safe-height-mm 24 \
  --hub-header "${DEVICE_ID} · CỔNG USB BOX" \
  --line1 "USB HUB 0 ▶" --sub1 "USB 2.0 (Đen) · Relay + T4 + LAN" \
  --line2 "USB HUB 1 ▶" --sub2 "USB 3.0 (Xanh) · CB T1–T3"

# 3) Tem mặt bạc USB HUB 1 (Portrait 30x40mm, tự xoay 90° lossless khi in)
run_label "03_hub1" \
  --hub7 1 --device-id "$DEVICE_ID" --site-label "$SITE_LABEL" --baud "9600 8N1" \
  --usb-bus-hint "USB 3.0 (Xanh)" \
  --port ".1=CB T1.1" --port ".2=CB T1.2" --port ".3=CB T2.1" \
  --port ".4.1=CB T2.2" --port ".4.2=CB T3.1" --port ".4.3=CB T3.2"

# 4) Tem mặt bạc USB HUB 0 (Portrait 30x40mm — điền đúng lỗ LAN_HUB_PORT thực đo!)
run_label "04_hub0" \
  --hub7 0 --device-id "$DEVICE_ID" --site-label "$SITE_LABEL" --baud "9600 8N1" \
  --usb-bus-hint "USB 2.0 (Đen)" \
  --port ".1=CB T4.1" --port ".2=CB T4.2" --port ".3=RELAY 4CH" \
  --port "${LAN_HUB_PORT}=LAN0 Router"

# 5) Tem khe dọc Hộp Relay 4CH RS485 (Portrait 30x40mm, mặc định khóa nút tại chỗ)
run_label "05_relay4ch" \
  --relay4ch --device-id "$DEVICE_ID" --site-label "$SITE_SHORT" \
  --hub-port "HUB 0.3" --slave-id 1 --baud "9600 8N1" --voltage "12V" \
  --channel "P.Sương Tầng 1" --channel "P.Sương Tầng 2" \
  --channel "P.Sương Tầng 3" --channel "P.Sương Tầng 4"

# 6) Tem Router Wi-Fi (Landscape 40x30mm)
run_label "06_router" \
  --router --device-id "$DEVICE_ID" --site-label "$SITE_LABEL" \
  --router-model "$ROUTER_MODEL" --ssid "$ROUTER_SSID" --wifi-pass "$ROUTER_PASS" \
  --router-ip "$ROUTER_IP" --wan-note "Mạng nhà (Internet)" --lan-target "$LAN_TARGET"

# 7–15) 9 Tem Wrap-L dán cạnh hông ôm thân cho 9 cục USB-RS485 CH340 (12mm + 18mm = 30mm)
STICKS=(
  "07_h1_1|H1.1|CB T1.1|HUB 1 · Cổng .1|CB Nhiệt Ẩm T1.1 · 9600 8N1"
  "08_h1_2|H1.2|CB T1.2|HUB 1 · Cổng .2|CB Nhiệt Ẩm T1.2 · 9600 8N1"
  "09_h1_3|H1.3|CB T2.1|HUB 1 · Cổng .3|CB Nhiệt Ẩm T2.1 · 9600 8N1"
  "10_h1_4_1|H1.4.1|CB T2.2|HUB 1 · Cổng .4.1|CB Nhiệt Ẩm T2.2 · 9600 8N1"
  "11_h1_4_2|H1.4.2|CB T3.1|HUB 1 · Cổng .4.2|CB Nhiệt Ẩm T3.1 · 9600 8N1"
  "12_h1_4_3|H1.4.3|CB T3.2|HUB 1 · Cổng .4.3|CB Nhiệt Ẩm T3.2 · 9600 8N1"
  "13_h0_1|H0.1|CB T4.1|HUB 0 · Cổng .1|CB Nhiệt Ẩm T4.1 · 9600 8N1"
  "14_h0_2|H0.2|CB T4.2|HUB 0 · Cổng .2|CB Nhiệt Ẩm T4.2 · 9600 8N1"
  "15_h0_3|H0.3|RELAY 4CH|HUB 0 · Cổng .3|Relay 4CH ID:1 · 9600 8N1"
)
for row in "${STICKS[@]}"; do
  IFS='|' read -r tag code sname hfull detail <<< "$row"
  run_label "$tag" \
    --rs485-stick --device-id "$DEVICE_ID" --site-label "$SITE_LABEL" \
    --port-code "$code" --short-name "$sname" \
    --hub-port-full "$hfull" --detail-line "$detail"
done

echo "Hoàn tất (DRY_RUN=${DRY_RUN}) -> ảnh preview tại: ${OUT_DIR}"
```

#### 4.2. Ánh xạ đầy đủ CLI ↔ REST API (`ksp-pdfsign :2032`) ↔ MCP (`inut-crm-mcp`)

Mọi REST API tại `http://127.0.0.1:2032/api/clabel/*` **bắt buộc xác thực** bằng Admin session cookie hoặc loopback `Authorization: Bearer` token (nạp an toàn từ `~/.config/inut-crm/inut-crm.token` qua `curl --config -`); lệnh in chỉ chấp nhận **`POST`**. MCP tool **`clabel_ble_print`** áp dụng cơ chế 2 bước `mode: "prepare"` → `mode: "execute"` (`confirm: true` + `confirmation_token`).

| Nhóm tem | CLI `scripts/print_clabel.py` | REST Preview (`GET`) | REST Print (`POST`) | `POST /api/clabel/print` `template` | MCP `clabel_ble_print` `operation` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Xuất xưởng Box** | `--sanxuat-v1.1 <ID>` | `/api/clabel/preview-sanxuat` | `/api/clabel/print-sanxuat` | `sanxuat_v1.1` | `print` *(với `template: "sanxuat_v1.1"`)* |
| **Cạnh USB Box** | `--usb-hub --safe-height-mm 24` | `/api/clabel/preview-usb-hub` | `/api/clabel/print-usb-hub` | `usb_hub` | `print_usb_hub` |
| **Mặt bạc Hub 7 cổng** | `--hub7 <0\|1>` | `/api/clabel/preview-hub7` | `/api/clabel/print-hub7` | `hub7` | `print_hub7` |
| **Hộp Relay 4CH** | `--relay4ch` | `/api/clabel/preview-relay4ch` | `/api/clabel/print-relay4ch` | `relay4ch` | `print_relay4ch` |
| **Router Wi-Fi** | `--router` | `/api/clabel/preview-router-wifi` | `/api/clabel/print-router-wifi` | `router_wifi` | `print_router_wifi` |
| **Wrap-L USB-RS485** | `--rs485-stick` | `/api/clabel/preview-rs485-stick` | `/api/clabel/print-rs485-stick` | `rs485_stick` | `print_rs485_stick` |

> **Lưu ý thêm:**
> - Xem toàn bộ danh sách cờ CLI & thông số kỹ thuật BLE GATT của máy in `CT221B-X420` tại skill [`clabel-ble-print`](/home/ksp/.agents/skills/clabel-ble-print/SKILL.md).
> - Khi gọi in hàng loạt qua REST/MCP, vẫn giữ giãn cách `2–3s` giữa các lệnh gửi tới BLE Gateway `77.88.207.23`.

#### 4.3. Checklist nghiệm thu cuối trước khi đóng thùng bàn giao (Final Sign-Off)

- [ ] **Bảo mật OS:** Thiết bị `< inut_209_4` đã xác nhận không còn user `armbian`, `/var/log/btmp` sạch; mọi tài khoản tạm (VNMap) và tệp backup tạm (`/tmp/iotpro_root.json.bak*`) đã xóa sạch.
- [ ] **RS-485 & Điều khiển:** `100%` bus dùng `/dev/ttyInutHub_*` ở **`9600 8N1`**, `100%` SHT30 `GOOD`, `100%` kênh Relay `feedback_verified: true`, nút nhấn vật lý trên hộp Relay đã khóa cứng (`ignore_toggle_button: true`, `button_lock: true`).
- [ ] **Router Wi-Fi:** IP LAN khác `0.1`/`1.1` (`192.168.30.1`), WAN = DHCP Client, SSID/Pass chuẩn dự án, đã xác nhận đúng lỗ cắm `lan0` trên Hub.
- [ ] **Cloud & Persistence:** VNMap iNut đã có đúng node trong đúng group và nhận `realtime_info`; SecoHome `verify` exit `0` (`has_device_token=true`, `redis_db1_synced=true`); đã gọi **`POST /api/v1/system/storage/flush`** (`ok: true`) + `btrfs filesystem sync / && sync` sau khi nhận `device_token` thật.
- [ ] **Bộ tem xuất xưởng:** Đã preview + kiểm tra mắt toàn bộ bằng `read_file`; in đủ **6 nhóm tem** (15/15 tờ cho tủ 4 tầng chuẩn), `1` bản/tờ, `0` in trùng `sanxuat_v1.1`, `0` cắt kéo, khớp 100% thực địa `lsusb -t` và `lan0`.
