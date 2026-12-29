# Hướng dẫn Lắp đặt, Đấu nối & Nghiệm thu Hệ thống Cảm biến Trạm Gateway M3 — Dự án VNMAP

- **Mã tài liệu:** `VNMAP-M3-SENSOR-SOP-2026-12`
- **Phiên bản / Ngày ban hành:** `V2.0` — `29/12/2026`
- **Áp dụng cho:** Đội kỹ thuật lắp đặt, vận hành & nghiệm thu dự án **VNMAP** (Tân Thanh Phương × iNut JSC)
- **Bộ thiết bị chuẩn theo trạm:**
  - Bộ điều khiển trung tâm: **Gateway M3 VNMap** (bản độ RS-485 Wi-Fi/BLE tích hợp sẵn module opto cách ly `PC817C` 2 kênh vào chân `DI39`)
  - Báo khói / báo cháy: **Dahua `DHI-HY-C134`** (đế `DHI-TCDZ`, chuẩn `EN 54-7:2018`, nguồn `24V DC`)
  - Cảm biến môi trường đa thông số (Bụi mịn / Nhiệt / Ẩm): **`TT-PM/PMWS-N01`** (`RS-485 4800 8N1`, Slave ID `1`)
  - Cảm biến đo lượng mưa gáo lật: **`EPCB ES-RAINF-01`** (`RS-485 4800 8N1`, Slave ID `2`, hỗ trợ lệnh Reset `0x5A`)
  - Cảm biến đo tốc độ gió 3 cốc: **`EPCB ES-WS-02`** (`RS-485 4800 8N1`, Slave ID `3`)
  - Ứng dụng giám sát & cài Wi-Fi BLE: **App SECOHOME** (`https://app.secohome.vn`)

> **Tuyên bố tích hợp phần cứng & dịch vụ:** Thiết bị Gateway M3 VNMap đã được nạp sẵn cấu hình chuẩn 4 cảm biến (11 thẻ giám sát) khi xuất xưởng. Nếu thiết bị cần đồng bộ cấu hình mới hoặc hỗ trợ nâng cấp phần mềm OTA từ xa, vui lòng liên hệ Công ty Cổ phần iNut (iNut JSC).

---

## 1. Tóm tắt nhanh cho kỹ thuật viên hiện trường (TL;DR)

1. **Dùng chung 01 nguồn ổn áp `24V DC ≥ 2A` (DIN-Rail / tổ ong):** Cấp đồng thời cho **Gateway M3** (`10–30V DC`), **Đầu báo khói Dahua `DHI-HY-C134`** (`16–28V DC`, danh định `24V`) và **03 cảm biến RS-485** (`10–30V DC`).
2. **QUY TẮC BẮT BUỘC VỚI MẠCH BÁO KHÓI TRÊN M3 BẢN ĐỘ VNMAP:**
   - **Bước 1 — Test Linked trước:** Để nắp **jumper đen CẮM** trên kênh 1 của module opto `817` gắn trên bo M3 → đèn đỏ `817` sáng ngay → mở **App SECOHOME** xác nhận thẻ **`Báo khói / Báo cháy (DI39)`** đã ăn link đổi trạng thái.
   - **Bước 2 — BẮT BUỘC GỠ HỞ JUMPER ĐEN TRÊN M3 RA:** Rút hẳn nắp nhựa jumper đen khỏi module `817` trên M3 để **tách cách ly hoàn toàn mass `G` giữa nguồn `24V` và mạch ESP32**. Kiểm tra đèn đỏ `817` **tắt hẳn** khi đầu báo chờ (chớp `6s/lần`), thẻ DI39 trên App về **`Bình thường`**. *(Nếu quên gỡ jumper trên M3 bản độ VNMap, đèn `817` sẽ sáng giả → báo cháy giả 24/7!)*
   - **Bước 3 — Test khói & Reset chốt tự giữ (`latch`):** Đầu báo `DHI-HY-C134` giữ trạng thái báo cháy liên tục sau khi hết khói — bắt buộc **cắt nguồn `+24V` tại chân `1L+` khoảng `5–10 giây`** rồi cấp lại để reset.
3. **QUY TẮC BUS RS-485 (`4800 bps · 8N1`):** Chuẩn VNMap cố định **Slave `1` = Bụi/Nhiệt/Ẩm**, **Slave `2` = Mưa** (khớp nút `Reset bộ đếm mưa` bắn `0x5A` vào ID `2`), **Slave `3` = Gió**. Luôn xác nhận đúng địa chỉ ID của từng cảm biến **riêng lẻ** trước khi đấu song song vào cọc `A+ / B-` của M3.
4. **Cài Wi-Fi nhanh không cần laptop:** Quét mã QR trên tem `40×30mm` dán trên vỏ M3 (`secohome://ble-wifi`) bằng **App SECOHOME** — ứng dụng tự dò BLE, tự điền PIN 6 số, chỉ việc chọn Wi-Fi công trình và nhập mật khẩu.

---

## 2. Sơ đồ đấu nối tổng thể trạm Gateway M3 VNMap

![Sơ đồ đấu nối tổng thể trạm Gateway M3 VNMap](00_so_do_tong_the_tram_m3_vnmap.png)

### 2.1. Bảng phân bổ kênh & địa chỉ chuẩn toàn dự án VNMap

| Kênh / Slave ID | Thiết bị cảm biến | Giao tiếp & Chuẩn truyền | Nguồn cấp | Thẻ hiển thị trên App SECOHOME |
| :---: | :--- | :--- | :---: | :--- |
| **Slave ảo `#200`** | Đầu báo khói quang Dahua `DHI-HY-C134` | Ngõ số cách ly Opto `PC817C` → chân `DI39` (`Reg 1`) | `24V DC` (`16–28V`) | `Widget 0`: Báo khói / Báo cháy (DI39) |
| **Slave ID `1`** | Cảm biến Bụi / Nhiệt / Ẩm `TT-PM/PMWS-N01` | RS-485 Modbus RTU · `4800 bps · 8N1` | `10–30V DC` (dùng `24V`) | `Widget 1–5`: Độ ẩm, Nhiệt độ, PM2.5, PM10, PM1.0 |
| **Slave ID `2`** | Cảm biến Đo mưa gáo lật `EPCB ES-RAINF-01` | RS-485 Modbus RTU · `4800 bps · 8N1` | `10–30V DC` (dùng `24V`) | `Widget 6–7`: Lượng mưa (mm), Số lần lật gáo · `Widget 10`: Nút Reset mưa (`0x5A`) |
| **Slave ID `3`** | Cảm biến Tốc độ gió 3 cốc `EPCB ES-WS-02` | RS-485 Modbus RTU · `4800 bps · 8N1` | `10–30V DC` (dùng `24V`) | `Widget 8–9`: Tốc độ gió (m/s), Cấp gió Beaufort |

### 2.2. Nhận diện các khối cọc đấu dây trên Gateway M3 bản độ VNMap

- **Khối cọc xanh 2 chân (bên trái phía dưới bo M3) — Nguồn DC:** Cọc trái `+` (dây Nâu/Đỏ `+24V DC`), cọc phải `-` (dây Đen `0V / GND`).
- **Khối cọc xanh 3 chân (bên phải phía dưới bo M3) — Bus RS-485:** Cọc trái `GND` (dây chống nhiễu/tùy chọn), cọc giữa `A+` (dây Vàng), cọc phải `B-` (dây Xanh dương / Xanh lá / Trắng tùy cảm biến).
- **Module Opto cách ly `PC817C` 2 kênh (bo xanh gắn sẵn trên M3 bản độ):**
  - Cặp vít `IN1 (+)` và `G (IN1-)` phía dưới bên trái nhận tín hiệu báo khói từ chân `3` và chân `4` của đế `DHI-TCDZ`.
  - Hai hàng chân **Jumper đen** ở giữa bo opto dùng cho quy tắc **Test Linked → Gỡ hở hoàn toàn**.
  - Ngõ ra kênh 1 đã được nhà sản xuất đấu sẵn cố định về chân **`DI39` (`I39`)** của Gateway M3.

---

## 3. Phần A — Lắp đặt, Test Linked & Nghiệm thu Mạch Báo khói (`Dahua DHI-HY-C134`)

### 3.1. Lưu ý phần cứng quan trọng của `DHI-HY-C134`

- **`DHI-HY-C134`** (không có hậu tố `-RE`) **KHÔNG có tiếp điểm relay khô NO/NC** và **KHÔNG có ngõ ra PNP**.
- Hoạt động ở **`DC 16V – 28V`** (danh định **`24V DC`**), dòng chờ cực nhỏ `≤ 60 µA`, dòng báo cháy `≤ 25 mA`, chuẩn `EN 54-7:2018`.
- **Trạng thái đèn `LED2` đỏ trên đầu báo:** Chớp **`6 giây / lần`** = Chờ bình thường · **Sáng đứng liên tục** = Báo cháy (tự giữ `latch`) · Chớp **`2 giây / lần`** = Lỗi cảm biến (`Fault`).

![Tem gốc đầu báo khói quang Dahua DHI-HY-C134](02_tem_dau_bao_khoi_dhi_hy_c134.jpg)

### 3.2. Đấu nối 4 cọc trên đế gắn `DHI-TCDZ`

| Cọc trên đế | Ký hiệu hãng | Màu dây chuẩn khi lắp | Chức năng điện (Manual `V1.0.3`, Fig. 3-2) | Đấu về đâu? |
| :---: | :--- | :--- | :--- | :--- |
| **`1L+`** | `Signal input (+)` | Đỏ dày | Nguồn **`+24V DC`** vào đầu báo | Nguồn `+24V DC` (hoặc qua tiếp điểm `NC` nút/relay Reset) |
| **`2L-`** | `Signal input (-)` | Đen dày | Nguồn **`0V / GND`** vào đầu báo | Nguồn `0V / GND` |
| **`3`** | `Signal output` | Cam mảnh | **`+24V DC` đi ra** (thông `~0Ω` với `1L+`) | Cọc **`IN1 (+)`** trên module `817` của M3 |
| **`4`** | `Signal output` | Xanh lá mảnh | Ngõ ra **NPN kéo mass** (hở lúc chờ, kéo về `2L-` khi báo cháy) | Cọc **`G (IN1-)`** trên module `817` của M3 |

> **Tính tương thích dòng điện:** Module opto `PC817C` trên M3 dùng điện trở hạn dòng **`302` = `3.0 kΩ`**, dòng kích ở `24V DC` là `I ≈ (24 - 1.2 - 2.0) / 3000 ≈ 6.9 mA` — nhỏ hơn một nửa ngưỡng chịu tải `< 15 mA` của ngõ đèn báo phụ Dahua (`DHI-HY-RI151`), rất an toàn cho đầu báo.

![Đấu dây thực tế 4 cọc trên đế DHI-TCDZ](03_de_dhi_tcdz_4_coc_dau_day.jpg)

![Chi tiết Gateway M3 VNMap bản độ với module Opto 817, vị trí Jumper và ngõ vào DI39](04_gateway_m3_vnmap_opto_817_jumper.jpg)

### 3.3. QUY TẮC 3 BƯỚC BẮT BUỘC: Test Linked trước → Gỡ Jumper trên M3 ra → Test khói & Reset

Vì **Gateway M3 cho dự án VNMap là phiên bản độ** gắn sẵn module opto `PC817C` và dùng **chung nguồn `24V DC`** với đầu báo khói, kỹ thuật viên **BẮT BUỘC** thực hiện đúng thứ tự 3 bước sau:

![Quy tắc 3 bước bắt buộc: Test Linked, Gỡ Jumper trên M3 bản độ và Test Khói Reset Latch](01_quy_tac_3_buoc_test_linked_go_jumper_m3.png)

#### Bước 1 — Test Linked trước (Cắm Jumper đen để kiểm tra thông tuyến)
1. Cấp nguồn `24V DC` cho Gateway M3 và đế `DHI-TCDZ`, đấu xong dây `3 (Cam) → IN1 (+)` và `4 (Xanh lá) → G (IN1-)`, vặn khóa đầu báo lên đế.
2. **Để nắp jumper đen CẮM trên kênh 1 của module `817` gắn trên bo M3.**
3. Quan sát **đèn LED đỏ trên module `817` bật sáng ngay lập tức** (vì jumper đang nối thông mass `G` đầu vào sang `GND` của M3, tạo mạch khép kín từ `+24V` chân `3` qua opto về `0V`).
4. Mở **App SECOHOME** (`app.secohome.vn`) vào đúng thiết bị `M3_XXXXXX_XXX`, quan sát thẻ **`Báo khói / Báo cháy (DI39)`** chuyển trạng thái báo động theo đúng đèn đỏ `817`.
5. *Kết luận Bước 1:* Tuyến **Opto `817` → chân `DI39` trên M3 → Cloud/App SECOHOME** đã **linked (thông suốt 100%)**.

![Hiện tượng đèn đỏ 817 sáng khi cắm jumper Test Linked và vị trí cọc Nguồn 24V / RS-485 trên M3 VNMap](05_test_linked_va_bay_jumper_m3_vnmap.jpg)

#### Bước 2 — BẮT BUỘC GỠ HỞ JUMPER ĐEN TRÊN M3 RA (Tách cách ly mass)
1. Ngay sau khi xác nhận Test Linked đạt ở Bước 1, dùng tay hoặc nhíp **rút hẳn nắp nhựa jumper đen trên module `817` (cả kênh 1 và kênh 2) khỏi bo M3**.
2. Kiểm tra đồng thời 3 dấu hiệu chuẩn khi hệ thống ở trạng thái chờ:
   - Đèn `LED2` đỏ trên đầu báo `DHI-HY-C134`: **chớp đều `6 giây / lần`**.
   - Đèn đỏ trên module `817` của M3: **TẮT HẲN**.
   - Thẻ **`Báo khói / Báo cháy (DI39)`** trên App SECOHOME: màu xanh **`Bình thường`**.
3. **Cảnh báo nghiêm trọng:** Tuyệt đối **KHÔNG để sót jumper trên M3 bản độ VNMap** khi đóng tủ bàn giao — nếu còn jumper nối mass chung, hệ thống sẽ báo cháy giả liên tục 24/7 dù không hề có khói!

#### Bước 3 — Test báo khói an toàn (không dùng lửa) & Reset chốt tự giữ (`Latch`)
Đầu báo `DHI-HY-C134` không có nút nhấn `TEST` và không dùng nam châm. Chọn 1 trong 2 cách test chuẩn:
- **Cách 1 (Khuyên dùng tại công trình):** Dùng **bình xịt test khói chuyên dụng** (*Smoke Detector Tester*), xịt ngắn 1–2 giây cách khe lưới `15–20 cm`.
- **Cách 2 (Test bàn nhanh không cần khói):** Mở nắp vỏ trắng + nắp mê cung đen, đặt hờ **mẩu giấy trắng sạch** đúng giao điểm buồng quang chữ Y (tuyệt đối không chạm tay vào mắt LED/mắt thu), che nhẹ ánh sáng đèn phòng và chờ **`6–18 giây`** (`1–3` nhịp quét).
- **CẤM TUYỆT ĐỐI:** Không dùng bật lửa/xì khí gas (gas trong suốt không gây tán xạ sáng và cực kỳ nguy hiểm cháy nổ), không dùng vật đen che mắt phát, không rọi flash điện thoại.

![Vị trí đặt mẩu giấy trắng sạch tại giao điểm buồng quang chữ Y để test giả lập khói](06_buong_quang_chu_y_test_giay_trang.jpg)

- **Kiểm chứng đạt:** Đèn `LED2` trên đầu báo chuyển sang **sáng đứng liên tục**, đèn đỏ trên module `817` của M3 **sáng rực**, App SECOHOME lập tức nhảy đỏ **`BÁO KHÓI / CHÁY`**.

![Kết quả test giả lập khói thành công: LED2 đầu báo sáng đứng và đèn đỏ 817 trên M3 sáng rực](07_ket_qua_test_bao_khoi_latch.jpg)

- **Reset trạng thái báo cháy (`Latch`):** Rút giấy trắng / hết khói **KHÔNG tự hết báo cháy**. Phải **ngắt nguồn `+24V` vào chân `1L+` trong `5–10 giây`** (rút cọc nguồn `1L+` hoặc bấm nút nhấn thường đóng `NC` mắc nối tiếp đường `1L+`) rồi cấp lại. Đầu báo sẽ trở về chớp `6s/lần`, đèn `817` tắt, App SECOHOME về **`Bình thường`**.

### 3.4. Bảng đối chiếu logic mạch báo khói

| Trạng thái thực tế | Nắp Jumper `817` trên M3 | Đèn `LED2` đầu báo | Đèn đỏ module `817` | Hiển thị trên App SECOHOME (`DI39`) |
| :--- | :---: | :--- | :---: | :--- |
| Bước 1 — Test Linked | **Đang cắm** | Chớp `6s/lần` | **SÁNG** | Chuyển trạng thái (xác nhận ăn link) |
| Chờ bình thường (Vận hành) | **ĐÃ GỠ HỞ** | Chớp `6s/lần` | **TẮT HẲN** | **`Bình thường`** (xanh lá) |
| Có khói / Báo cháy | **ĐÃ GỠ HỞ** | **SÁNG ĐỨNG** | **SÁNG RỰC** | **`BÁO KHÓI / CHÁY`** (đỏ, tự giữ) |
| Đã reset (cắt `1L+` `5–10s`) | **ĐÃ GỠ HỞ** | Chớp `6s/lần` | **TẮT HẲN** | **`Bình thường`** (xanh lá) |

---

## 4. Phần B — Lắp đặt & Đấu nối Bus RS-485 (`4800 8N1`) cho 3 Cảm biến Môi trường

### 4.1. Quy tắc vàng trước khi ghép chung 3 cảm biến lên 1 dây RS-485

1. **Cả 3 cảm biến xuất xưởng từ nhà sản xuất thường mặc định trùng địa chỉ `Slave ID = 1`.** Nếu đấu cả 3 vào chung bus RS-485 mà chưa đổi địa chỉ sẽ gây xung đột khung truyền (tất cả đều `Timeout` hoặc nhảy số loạn).
2. **Bắt buộc kiểm tra / cài đặt địa chỉ từng cảm biến riêng lẻ** (hoặc xác nhận tem dán sẵn ID từ kho iNut/VNMap) trước khi ghép song song:
   - Cảm biến Bụi/Nhiệt/Ẩm **`TT-PM/PMWS-N01`**: **`Slave ID = 1`**, `4800 bps · 8N1`.
   - Cảm biến Đo mưa **`EPCB ES-RAINF-01`**: **`Slave ID = 2`**, `4800 bps · 8N1`.
   - Cảm biến Tốc độ gió **`EPCB ES-WS-02`**: **`Slave ID = 3`**, `4800 bps · 8N1`.
3. **Đấu nối song song (Daisy-Chain):** Tất cả dây `A+` nối chung về cọc giữa **`A+`** của khối xanh 3 chân trên M3; tất cả dây `B-` nối chung về cọc phải **`B-`**; nguồn `+24V` và `0V` của 3 cảm biến đấu về thanh cầu đấu nguồn tổng `24V DC`.

### 4.2. Bảng màu dây & thông số 3 cảm biến RS-485

| Cảm biến (Slave ID) | Nguồn `+24V DC` | Nguồn `0V / GND` | RS-485 `A+` (`D+`) | RS-485 `B-` (`D-`) | Thanh ghi & Tỷ lệ quy đổi |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`TT-PM/PMWS-N01`** (`ID 1`) | Đỏ *(hoặc Nâu)* | Đen *(hoặc Xanh dương)* | Vàng *(hoặc Xanh lá)* | Trắng *(hoặc Xanh dương)* | `Reg 0`: Ẩm `%RH` (`÷10`) · `Reg 1`: Nhiệt `°C` (`INT16 ÷10`) · `Reg 2..4`: PM2.5, PM10, PM1.0 (`µg/m³`) |
| **`EPCB ES-RAINF-01`** (`ID 2`) | **Nâu** | **Đen** | **Vàng** | **Xanh dương** | `Reg 0`: Lượng mưa tích lũy `mm` (`÷10`) · `Reg 1`: Số lần lật gáo (`÷1`) |
| **`EPCB ES-WS-02`** (`ID 3`) | **Đỏ** | **Đen** | **Vàng** | **Xanh lá** | `Reg 0`: Tốc độ gió `m/s` (`÷10`) · `Reg 1`: Cấp gió Beaufort (`÷1`) |

> **Lưu ý khi đối chiếu lô hàng thực tế:** Luôn đọc lại tem nhãn dán trên vỏ hoặc dây cảm biến trước khi siết ốc vì một số lô cảm biến OEM có thể khác màu dây `B-`. Nếu đấu xong chỉ riêng 1 cảm biến báo `Timeout` (đã đúng ID và baud `4800`), thử đảo chéo 2 dây `A+` và `B-` — đảo ngược `A/B` không gây cháy hỏng cổng RS-485.

### 4.3. Hướng dẫn lắp đặt cơ khí & test nghiệm thu từng cảm biến

#### 1) Cảm biến Bụi mịn / Nhiệt độ / Độ ẩm — `TT-PM/PMWS-N01` (Slave ID `1`)
- **Lắp đặt:** Đặt trong hộp louver (mái che nắng mưa có khe thoáng gió tự nhiên), miệng hút bụi hướng xuống dưới để tránh nước mưa hắt thẳng vào buồng laser PM2.5; tránh gắn sát dàn nóng điều hòa hoặc nguồn sinh nhiệt.
- **Test nghiệm thu:** Sau khi cấp `24V DC` khoảng `15–30 giây` cho quạt laser ổn định, kiểm tra 5 thẻ `Độ ẩm không khí (%RH)`, `Nhiệt độ môi trường (°C)`, `Bụi mịn PM2.5`, `PM10`, `PM1.0` trên App SECOHOME hiển thị số thực hợp lý (không `Timeout`).

#### 2) Cảm biến Đo lượng mưa gáo lật — `EPCB ES-RAINF-01` (Slave ID `2`)
- **Lắp đặt cơ khí (cực kỳ quan trọng):**
  - Lắp tại vị trí **thoáng trời 100%**, không bị mái tôn, tường cao hay tán cây che chắn hoặc nhỏ giọt nước thừa vào phễu thu.
  - Bắt chặt chân đế lên mặt phẳng cứng và chỉnh ốc cân bằng sao cho **bọt nước thước thủy (level bubble) bên trong nằm đúng chính giữa vòng tròn** — nếu đặt nghiêng sẽ làm sai lệch lượng mưa trên mỗi lần lật gáo.
  - Tháo hết dây rút / xốp chèn cố định gáo lật khi vận chuyển (nếu có) và lắp lưới lọc rác trên miệng phễu.
- **Test nghiệm thu & Reset bộ đếm mưa (`0x5A`):**
  1. Đổ từ từ một ít nước sạch vào miệng phễu (hoặc gạt nhẹ gáo lật bên trong vài lần) → nghe tiếng *tách* đều khi gáo lật.
  2. Quan sát trên App SECOHOME sau `3–6 giây`: thẻ **`Số lần lật gáo`** tăng theo số lần gạt và thẻ **`Lượng mưa tích lũy (mm)`** tăng tương ứng.
  3. **Bấm nút `Reset bộ đếm mưa` ngay trên App SECOHOME** (lệnh chuẩn `FC06`, Slave ID `2`, thanh ghi `0x0000`, giá trị `90` = `0x5A`) → xác nhận **`Lượng mưa tích lũy`** trở về **`0.0 mm`** trước khi bàn giao trạm.

#### 3) Cảm biến Đo tốc độ gió 3 cốc — `EPCB ES-WS-02` (Slave ID `3`)
- **Lắp đặt cơ khí:** Gắn chắc chắn trên đỉnh cột / tay đòn ngang sao cho **trục quay 3 cốc thẳng đứng vuông góc mặt đất**, không bị vật cản che khuất luồng gió, quay tay thấy trục trơn nhẹ không cọ sát.
- **Test nghiệm thu:** Dùng tay xoay nhẹ cụm 3 cốc → quan sát thẻ **`Tốc độ gió (m/s)`** và **`Cấp gió Beaufort`** trên App SECOHOME tăng lên rồi giảm về `0.0 m/s` khi dừng tay.

---

## 5. Phần C — Cài Wi-Fi tại chân công trình & Nghiệm thu đủ 11 thẻ trên App SECOHOME

### 5.1. Cài Wi-Fi nhanh qua BLE bằng Tem QR `40×30mm`

Mỗi hộp Gateway M3 VNMap khi xuất xưởng đều dán **tem 40×30mm** chứa Mã thiết bị (`M3_MMYYYY_NNN`), **6 số BLE Key (PIN)** và **Mã QR thống nhất** (`secohome://ble-wifi`):

![Mẫu tem xuất xưởng 40x30mm Gateway M3 VNMap kèm mã QR cài Wi-Fi BLE và PIN 6 số](08_mau_tem_qr_ble_m3_vnmap.png)

1. Bật **Bluetooth** và **Định vị (GPS)** trên điện thoại, mở **App SECOHOME** (`https://app.secohome.vn`).
2. Bấm biểu tượng **Quét mã QR** ngay tại Trang chủ (hoặc vào mục *Cài đặt Wi-Fi BLE*) và quét mã QR trên tem `40×30mm` của hộp M3.
3. App tự động tìm đúng sóng `IoTPro_M3_XXXXXX_XXX`, tự kết nối và tự điền **PIN 6 số** → kỹ thuật viên chỉ cần chọn Wi-Fi tại công trình, nhập mật khẩu và bấm **Lưu**.
4. **Trường hợp tem bị mờ hoặc cài từ xa khi thiết bị đang offline:** Mở **App SECOHOME** (hoặc web `https://app.secohome.vn`), nhấn thẳng vào nút chip màu vàng **`PIN XXXXXX`** ngay trên thẻ thiết bị đang offline để **chép nhanh PIN 6 số** (hoặc gửi **link cài nhanh BLE** cho kỹ thuật viên tại công trình).

### 5.2. Bảng đối chiếu nghiệm thu đủ 11 thẻ Dashboard trên App SECOHOME

| STT | Widget ID | Tên thẻ trên App SECOHOME | Nguồn (Slave · Reg) | Điều kiện đạt nghiệm thu |
| :---: | :---: | :--- | :---: | :--- |
| 1 | `0` | **Báo khói / Báo cháy (DI39)** | `#200 · Reg 1` | Đã Test Linked → Đã gỡ Jumper → Chờ xanh `Bình thường`, Test khói đỏ `BÁO KHÓI / CHÁY`, Reset về xanh |
| 2 | `1` | **Độ ẩm không khí** (`%RH`) | `ID 1 · Reg 0` (`÷10`) | Hiển thị `%RH` thực tế (vd. `40–90%RH`), không `Timeout` |
| 3 | `2` | **Nhiệt độ môi trường** (`°C`) | `ID 1 · Reg 1` (`INT16 ÷10`) | Hiển thị `°C` thực tế (vd. `15–40°C`), có dấu âm nếu `< 0°C` |
| 4 | `3` | **Bụi mịn PM2.5** (`µg/m³`) | `ID 1 · Reg 2` | Hiển thị số nguyên `µg/m³` ổn định |
| 5 | `4` | **Bụi mịn PM10** (`µg/m³`) | `ID 1 · Reg 3` | Hiển thị số nguyên `µg/m³` ổn định |
| 6 | `5` | **Bụi siêu mịn PM1.0** (`µg/m³`) | `ID 1 · Reg 4` | Hiển thị số nguyên `µg/m³` ổn định |
| 7 | `6` | **Lượng mưa tích lũy** (`mm`) | `ID 2 · Reg 0` (`÷10`) | Tăng khi rót nước/lật gáo; về `0.0 mm` sau khi bấm Reset |
| 8 | `7` | **Số lần lật gáo** (`lần`) | `ID 2 · Reg 1` | Đếm tăng chính xác theo từng nhịp lật gáo |
| 9 | `8` | **Tốc độ gió** (`m/s`) | `ID 3 · Reg 0` (`÷10`) | Tăng ngay khi quay cốc gió, về `0.0 m/s` khi đứng yên |
| 10 | `9` | **Cấp gió Beaufort** (`cấp`) | `ID 3 · Reg 1` | Cập nhật tương ứng theo tốc độ gió |
| 11 | `10` | **Reset bộ đếm mưa** *(Nút bấm)* | `ID 2 · FC06 · Reg 0 = 90` | Nhấn nút reset lượng mưa về `0.0 mm` thành công |

---

## 6. Phần D — Bảng xử lý nhanh 6 lỗi thường gặp ngoài công trình

| Lỗi # | Triệu chứng thực tế | Nguyên nhân gốc | Cách xử lý dứt điểm |
| :---: | :--- | :--- | :--- |
| **1** | Đầu báo khói đang chờ (chớp `6s/lần`) nhưng **đèn đỏ `817` trên M3 sáng liên tục**, App báo cháy giả 24/7 | **Quên gỡ nắp jumper đen** trên module opto `817` của M3 bản độ VNMap (hoặc mass `G` hai bên còn bị chập) | Rút hẳn nắp jumper đen trên module `817` ra; đo thông mạch xác nhận `G (IN1-)` hoàn toàn cách ly với `GND` của M3 |
| **2** | Đã hết khói / rút giấy test nhưng `LED2` đầu báo vẫn sáng đứng, App vẫn `BÁO KHÓI / CHÁY` | Cơ chế **chốt tự giữ (`latch`)** chuẩn `EN 54-7` của `DHI-HY-C134`, không tự nhả | Ngắt nguồn **`+24V` tại chân `1L+` trong `5–10 giây`** rồi cấp lại; kiểm tra `LED2` quay về chớp `6s/lần` |
| **3** | Đấu 1 cảm biến RS-485 chạy ngon, đấu thêm cảm biến thứ 2–3 vào thì **cả bus `Timeout`** | Hai cảm biến **trùng địa chỉ `Slave ID`** (mặc định hãng đều là `1`), hoặc có 1 con đấu ngược `A+/B-` | Tháo từng cảm biến kiểm tra riêng, đặt đúng `ID 1` (PM), `ID 2` (Mưa), `ID 3` (Gió) và kiểm tra đúng cực `A+ / B-` |
| **4** | Cả 3 cảm biến RS-485 đều báo `Timeout`, chỉ riêng thẻ Khói `DI39` hoạt động | Đấu ngược cặp dây `A+ / B-` tại cọc 3 chân trên M3, hoặc cảm biến chưa có nguồn `24V`, hoặc sai tốc độ `9600` thay vì `4800` | Đo nguồn `24V DC` tại chân cảm biến; đảo thử 2 dây `A+` và `B-`; xác nhận cảm biến đang ở `4800 bps · 8N1` |
| **5** | Nhấn nút **`Reset bộ đếm mưa`** trên App nhưng lượng mưa không về `0.0 mm` | Cảm biến mưa đang gắn nhầm sang `Slave ID 3` (hoặc dây RS-485 bị gián đoạn lúc gửi lệnh `FC06`) | Kiểm tra cảm biến mưa `ES-RAINF-01` đúng `Slave ID = 2`, kiểm tra thẻ mưa đang đọc sống (`không Timeout`) rồi nhấn Reset lại |
| **6** | Quét mã QR trên tem `40×30mm` không thấy sóng BLE của M3 | Chưa cấp nguồn M3, chưa bật Bluetooth/Định vị GPS trên điện thoại, hoặc đang đứng quá xa tủ (`> 5 m`) | Cấp nguồn M3 (đèn xanh nguồn sáng), bật Bluetooth + GPS, đứng cách hộp M3 `< 3 m` và quét lại |

---

## 7. Checklist nghiệm thu trước khi đóng tủ & bàn giao trạm VNMap

- [ ] **Nguồn tổng:** Đo điện áp đầu ra bộ nguồn đạt chuẩn **`24V DC`** ổn định (trong dải `23.5–24.5V`), siết chặt cầu đấu `+24V` và `0V`.
- [ ] **Mạch khói — Đế `DHI-TCDZ`:** Đấu đủ 4 dây (`1L+`, `2L-`, `3`, `4`), xoắn gọn sợi đồng thừa, không bung chạm cọc kế bên.
- [ ] **Mạch khói — Quy tắc Test Linked:** Đã thực hiện **Bước 1 Test Linked** (cắm jumper thấy đèn đỏ `817` sáng & App nhảy `DI39`).
- [ ] **Mạch khói — ĐÃ GỠ JUMPER:** Xác nhận bằng mắt **nắp jumper đen trên module `817` của bo M3 VNMap ĐÃ ĐƯỢC RÚT BỎ HOÀN TOÀN**, đèn đỏ `817` tắt hẳn khi chờ.
- [ ] **Mạch khói — Đóng nắp & Reset:** Đã rút mẩu giấy test (nếu test bàn), đóng kín nắp mê cung đen + vỏ trắng, đã reset cắt nguồn `1L+` `5–10s`, đèn `LED2` chớp `6s/lần`, App hiển thị **`Bình thường`**.
- [ ] **Bus RS-485 (`4800 8N1`):** Xác nhận đúng 3 địa chỉ **`ID 1` (Bụi/Nhiệt/Ẩm)**, **`ID 2` (Mưa)**, **`ID 3` (Gió)**, dây `A+/B-` đấu chắc chắn, chống nước đầu nối ngoài trời bằng băng keo tự dính / hộp nối IP65.
- [ ] **Cơ khí cảm biến mưa & gió:** Thước thủy cảm biến mưa `ES-RAINF-01` cân bằng chính giữa, đã tháo chốt vận chuyển gáo lật, đã bấm **`Reset bộ đếm mưa`** về `0.0 mm`; cảm biến gió `ES-WS-02` trục thẳng đứng, quay êm.
- [ ] **Wi-Fi & App SECOHOME:** M3 đã kết nối Wi-Fi công trình, trạng thái Online trên App SECOHOME, đủ **11/11 thẻ dashboard** hoạt động bình thường.
- [ ] **Tem & An toàn hộp tủ:** Kiểm tra ốc kim loại và bo mạch không chạm chập; tem `40×30mm` (Mã thiết bị + BLE Key + QR) dán phẳng, rõ nét bên ngoài/bên trong nắp tủ.

---

## 8. Tài liệu gốc chính hãng đính kèm trong thư mục

- Datasheet đầu báo khói Dahua: `ref_01_DHI-HY-C134-Datasheet-Rev001.001.pdf`
- Hướng dẫn sử dụng gốc hãng Dahua (`V1.0.3`, `07/2026 — Modify wiring`): `ref_02_DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf`
