# Hướng dẫn Lắp đặt, Đấu nối & Nghiệm thu Hệ thống Cảm biến Trạm Gateway M3 — Dự án VNMAP

- **Mã tài liệu:** `VNMAP-M3-SENSOR-SOP-2026-12`
- **Phiên bản / Ngày ban hành:** `V3.0` — `29/12/2026`
- **Áp dụng cho:** Đội kỹ thuật lắp đặt, vận hành & nghiệm thu **46 trạm** dự án **VNMAP** (Tân Thanh Phương × iNut JSC)
  - **Loại 1 — Trạm Tiêu chuẩn (`43 trạm`):** Gateway M3 VNMap + **Báo khói `DHI-HY-C134`** (`DI39`) + **Bụi/Nhiệt/Ẩm `TT-PM/PMWS-N01`** (`ID 1`)
  - **Loại 2 — Trạm Đầy đủ / Thời tiết (`03 trạm`):** Toàn bộ Loại 1 **+ Đo lượng mưa `EPCB ES-RAINF-01`** (`ID 2`) **+ Tốc độ gió `EPCB ES-WS-02`** (`ID 3`)
- **Ứng dụng giám sát & cài Wi-Fi BLE:** **App SECOHOME** (`https://app.secohome.vn`)

> **Tuyên bố tích hợp phần cứng & dịch vụ:** Thiết bị Gateway M3 VNMap đã được nạp sẵn cấu hình chuẩn 4 cảm biến (11 thẻ giám sát) khi xuất xưởng. Nếu thiết bị cần đồng bộ cấu hình mới hoặc hỗ trợ nâng cấp phần mềm OTA từ xa, vui lòng liên hệ Công ty Cổ phần iNut (iNut JSC).

---

## 1. Quy tắc 4 màu dây, Nguồn DC & Bảng đèn màu (ĐỌC TRƯỚC KHI ĐẤU!)

### 1.1. Quy tắc 4 màu dây duy nhất — KHÔNG THỂ ĐẤU NHẦM

Toàn bộ cáp 4 lõi công trình và 3 cảm biến RS-485 (`TT-PM/PMWS-N01`, `ES-RAINF-01`, `ES-WS-02`) tuân thủ đúng **4 màu dây chuẩn** sau:

| Màu dây | Chức năng | Đấu vào đâu trên Gateway M3 VNMap? | Ghi chú dễ nhớ cho thợ |
| :---: | :--- | :--- | :--- |
| **ĐỎ** *(hoặc Nâu ở dây gốc cảm biến)* | **Nguồn dương (`+VDC`)** | Cọc trái **`+`** của khối nguồn xanh 2 chân (bên trái) | Nối chung nguồn `+VDC` cấp cho M3 + Khói + RS-485 |
| **ĐEN** | **Nguồn âm (`0V / GND`)** | Cọc phải **`-`** của khối nguồn xanh 2 chân (bên trái) | Nối chung mass `0V` cấp cho M3 + Khói + RS-485 |
| **TRẮNG / VÀNG** | **RS-485 `A+` (`D+`)** | Cọc giữa **`A+`** của khối RS-485 xanh 3 chân (bên phải) | **Cứ TRẮNG hoặc VÀNG là `A+`!** |
| **XANH DƯƠNG** | **RS-485 `B-` (`D-`)** | Cọc phải **`B-`** của khối RS-485 xanh 3 chân (bên phải) | **Cứ XANH DƯƠNG là `B-`!** |

### 1.2. Chọn nguồn điện cho trạm

- **Khuyên dùng chuẩn nhất:** Bộ nguồn ổn áp **`24V DC` (`≥ 2A`)** (nguồn tổ ong hoặc DIN-Rail) — cấp chung cho cả **Gateway M3** (`10–30V DC`), **Đầu báo khói `DHI-HY-C134`** (`16–28V DC`, danh định `24V`) và **các cảm biến RS-485** (`10–30V DC`).
- **Nếu tại công trình KHÔNG có nguồn `24V DC`:** Dùng nguồn **`12V – 15V DC`** (nên ưu tiên chỉnh lên **`15V DC`** để đầu báo khói hoạt động ổn định nhất). **KHÔNG dùng nguồn `5V` hay `9V`** vì cảm biến RS-485 và đầu báo khói không chạy được.

### 1.3. Chú ý ĐÈN MÀU khi kiểm tra trạm

- **Đèn XANH LÁ trên bo M3:** Sáng = M3 đã có nguồn DC.
- **Đèn ĐỎ trên module Opto `817` (bo xanh gắn trên M3 bản độ VNMap):**
  1. **Bước 1 — Test Linked (CHƯA THÁO JUMPER ĐEN):** Đèn **ĐỎ SÁNG** → mở App SECOHOME xác nhận thẻ `DI39` ăn link!
  2. **Bước 2 — THÁO HẲN JUMPER ĐEN RA (không có khói):** Đèn **ĐỎ TẮT HẲN** → App SECOHOME về xanh **`Bình thường`**. *(Không có khói mà đèn đỏ vẫn sáng là chưa tháo jumper!)*
  3. **Bước 3 — Test bằng khói / hơi sương mini:** Đèn **ĐỎ `LED2`** trên đầu báo **SÁNG ĐỨNG** + đèn **ĐỎ `817`** **SÁNG RỰC** → App nhảy đỏ **`BÁO KHÓI / CHÁY`**.
  4. **Bước 4 — Reset chốt tự giữ (`Latch`):** Cắt nguồn `+VDC` ở chân `1L+` **`5–10 giây`** rồi cấp lại → Đèn **ĐỎ `817` TẮT HẲN**, `LED2` chớp đỏ `6 giây / lần`, App về xanh **`Bình thường`**.

---

## 2. Sơ đồ đấu dây theo 2 loại trạm (NHÌN HÌNH ĐẤU THẲNG)

### 2.1. LOẠI 1 — Trạm Tiêu chuẩn (`43 trạm`): Khói + Bụi / Nhiệt / Ẩm

Áp dụng cho **43 trạm chỉ gắn 2 cảm biến** (Đầu báo khói `DHI-HY-C134` vào Opto `817 → DI39` và Cảm biến Bụi/Nhiệt/Ẩm `TT-PM/PMWS-N01` `ID 1` vào RS-485):

![Sơ đồ đấu dây Loại 1 cho 43 trạm tiêu chuẩn: Khói DHI-HY-C134 và Bụi Nhiệt Ẩm TT-PM PMWS-N01](00_so_do_loai_1_43_tram_khoi_bui_m3_vnmap.png)

- **Nghiệm thu Loại 1 (`43 trạm`) — Đủ `6` thẻ sống trên App SECOHOME:** `Báo khói / Báo cháy (DI39)`, `Độ ẩm không khí (%RH)`, `Nhiệt độ môi trường (°C)`, `Bụi mịn PM2.5`, `Bụi mịn PM10`, `Bụi siêu mịn PM1.0`.
- *Lưu ý:* 4 thẻ Mưa / Lật gáo / Tốc gió / Cấp Beaufort hiện `Timeout` trên 43 trạm Loại 1 là **bình thường** vì trạm không gắn cảm biến Mưa & Gió.

### 2.2. LOẠI 2 — Trạm Đầy đủ / Thời tiết (`03 trạm`): Khói + Bụi + Mưa + Gió

Áp dụng cho **03 trạm có thêm cảm biến Đo lượng mưa gáo lật (`ID 2`) và Tốc độ gió (`ID 3`)**. Cả 3 cảm biến RS-485 đều đấu **SONG SONG** chung đúng **4 màu dây (`ĐỎ +`, `ĐEN -`, `TRẮNG/VÀNG A+`, `XANH DƯƠNG B-`)**:

![Sơ đồ đấu dây Loại 2 cho 3 trạm đầy đủ: Khói, Bụi Nhiệt Ẩm ID 1, Đo mưa ID 2 và Tốc độ gió ID 3](01_so_do_loai_2_3_tram_full_mua_gio_m3_vnmap.png)

- **Nghiệm thu Loại 2 (`03 trạm`) — Đủ `11/11` thẻ sống trên App SECOHOME** (bao gồm 6 thẻ của Loại 1 + 2 thẻ Mưa + nút **`Reset bộ đếm mưa`** `0x5A` + 2 thẻ Gió).

---

## 3. Phần A — Quy trình lắp & kiểm định Mạch Báo khói (`Dahua DHI-HY-C134`)

### 3.1. Sơ đồ 4 cọc trên đế `DHI-TCDZ` & chi tiết bo M3 bản độ VNMap

Đầu báo khói **`DHI-HY-C134`** (không có hậu tố `-RE`) **KHÔNG có relay khô NO/NC** và **KHÔNG có PNP**. Chuẩn đấu nối 4 cọc trên đế `DHI-TCDZ` (theo Manual `V1.0.3`, Figure 3-2):

| Cọc trên đế | Màu dây chuẩn | Chức năng điện | Đấu về đâu? |
| :---: | :--- | :--- | :--- |
| **`1L+`** | **Đỏ** | Nguồn **`+VDC`** vào đầu báo (`24V DC`, hoặc `12–15V DC`; thông `~0Ω` với chân `3`) | Nguồn `+VDC` (nên qua nút nhấn thường đóng `NC` để reset nhanh) |
| **`2L-`** | **Đen** | Nguồn **`0V / GND`** vào đầu báo | Nguồn `0V / GND` |
| **`3`** | **Cam** *(hoặc Trắng)* | **`+VDC` đi ra** (cực dương đèn báo phụ) | Cọc **`IN1 (+)`** của module opto `817` trên bo M3 |
| **`4`** | **Xanh lá** *(hoặc Xanh dương)* | Ngõ **NPN kéo mass** (hở lúc chờ, kéo `2L-` khi báo cháy) | Cọc **`G (IN1-)`** của module opto `817` trên bo M3 |

![Tem gốc đầu báo khói quang Dahua DHI-HY-C134](03_tem_dau_bao_khoi_dhi_hy_c134.jpg)

![Đấu dây thực tế 4 cọc trên đế DHI-TCDZ](04_de_dhi_tcdz_4_coc_dau_day.jpg)

![Chi tiết Gateway M3 bản độ VNMap: vị trí module Opto PC817C, chân DI39 và Jumper đen](05_gateway_m3_vnmap_opto_817_jumper.jpg)

### 3.2. Quy trình 4 bước & Chú ý ĐÈN MÀU trên M3 bản độ VNMap

Vì **Gateway M3 cho dự án VNMap là phiên bản độ** gắn sẵn module opto `PC817C` (trở `302 = 3 kΩ`, dòng kích an toàn `~6.9 mA @ 24V`) dùng chung nguồn với đầu báo khói, thợ **BẮT BUỘC** làm đúng 4 bước theo màu đèn dưới đây:

![Quy trình 4 bước và bảng tra đèn màu cho mạch báo khói trên Gateway M3 bản độ VNMap](02_quy_tac_den_mau_test_linked_go_jumper_m3.png)

1. **Bước 1 — Test Linked (CHƯA THÁO JUMPER ĐEN):**
   - Đấu xong dây, cấp nguồn, **giữ nguyên nắp jumper đen cắm trên kênh 1 module `817` của M3**.
   - **Kiểm tra đèn:** Đèn **XANH LÁ** nguồn M3 sáng + **Đèn ĐỎ trên module `817` SÁNG NGAY LẬP TỨC**.
   - Mở **App SECOHOME** kiểm tra thẻ **`Báo khói / Báo cháy (DI39)`** đã ăn link đổi trạng thái → khẳng định 100% tuyến Opto `817 → DI39 → M3 → App` thông suốt!

![Toàn cảnh Test Linked: đèn đỏ 817 sáng khi chưa tháo jumper và vị trí cọc nguồn, cọc RS-485 trên M3 VNMap](06_test_linked_va_bay_jumper_m3_vnmap.jpg)

2. **Bước 2 — BẮT BUỘC THÁO JUMPER ĐEN TRÊN M3 RA:**
   - Rút hẳn nắp nhựa jumper đen trên module `817` (cả kênh 1 và kênh 2) khỏi bo M3 để cách ly hoàn toàn mass `G`.
   - **Kiểm tra đèn khi KHÔNG có khói:** **Đèn ĐỎ `817` phải TẮT HẲN**, đèn `LED2` trên đầu báo **chớp đỏ mỗi `6 giây / lần`**, App SECOHOME hiện màu xanh **`Bình thường`**.
   - **Cảnh báo:** Nếu chưa tháo jumper hoặc để quên jumper khi đóng tủ, đèn đỏ `817` sẽ sáng giả liên tục → **báo cháy giả 24/7**!

3. **Bước 3 — Test báo khói (Khuyên dùng Máy tạo khói cầm tay kiểu hơi sương mini):**
   - **Khuyên dùng ngoài công trình:** Mua **máy tạo khói cầm tay kiểu hơi sương mini** (hoặc bình xịt test khói chuyên dụng), xịt nhẹ cách khe đầu báo `15–20 cm` trong `2–3 giây` và chờ `6–18 giây` (`1–3` nhịp quét). Hơi sương mini sạch, không ám dầu/muội than, **giúp buồng quang cảm biến cực bền**!
   - **Dự phòng khi test bàn chưa có máy phun sương:** Mở nắp vỏ trắng + nắp mê cung đen, đặt hờ **mẩu giấy trắng sạch** đúng giao điểm buồng quang chữ Y (không chạm tay vào mắt LED/mắt thu), che tối phía trên, chờ `6–18 giây`.
   - **CẤM TUYỆT ĐỐI:** Không dùng bật lửa/xì khí gas (nguy hiểm cháy nổ và gas trong suốt không kích báo cháy), không đốt nhang/thuốc lá khói dày làm bẩn mắt quang giảm tuổi thọ cảm biến.
   - **Kiểm tra đèn đạt:** Đèn **ĐỎ `LED2`** trên đầu báo **SÁNG ĐỨNG**, **Đèn ĐỎ `817`** trên M3 **SÁNG RỰC**, App SECOHOME nhảy đỏ **`BÁO KHÓI / CHÁY`**.

![Buồng quang chữ Y dùng test dự phòng khi chưa có máy tạo khói hơi sương mini](07_buong_quang_chu_y_test_giay_trang.jpg)

![Kết quả test báo khói thành công: đèn đỏ 817 sáng rực và LED2 đầu báo sáng đứng chốt latch](08_ket_qua_test_bao_khoi_latch.jpg)

4. **Bước 4 — Reset chốt tự giữ (`Latch`):**
   - Sau khi hết sương/khói (hoặc rút giấy), đèn ĐỎ **KHÔNG TỰ TẮT** vì đầu báo có chốt tự giữ chuẩn `EN 54-7`.
   - **Cách Reset:** Ngắt nguồn `+VDC` vào chân **`1L+` khoảng `5–10 giây`** rồi cấp lại → **Đèn ĐỎ `817` TẮT HẲN**, đèn `LED2` quay lại chớp `6s/lần`, App SECOHOME về xanh **`Bình thường`**.

| Bước kiểm tra | Jumper đen trên M3 | Đèn XANH nguồn M3 | Đèn ĐỎ `817` | Đèn `LED2` đầu báo | App SECOHOME (`DI39`) |
| :--- | :---: | :---: | :---: | :--- | :--- |
| **Bước 1 — Test Linked** | **Đang cắm** | Sáng | **SÁNG** | Chớp `6s/lần` | Đổi trạng thái (ăn link) |
| **Bước 2 — Chờ (k khói)** | **ĐÃ THÁO RA** | Sáng | **TẮT HẲN** | Chớp `6s/lần` | **`Bình thường`** (xanh) |
| **Bước 3 — Xịt hơi sương / khói** | **ĐÃ THÁO RA** | Sáng | **SÁNG RỰC** | **SÁNG ĐỨNG** | **`BÁO KHÓI / CHÁY`** (đỏ) |
| **Bước 4 — Reset (`1L+` 5–10s)** | **ĐÃ THÁO RA** | Sáng | **TẮT HẲN** | Chớp `6s/lần` | **`Bình thường`** (xanh) |

---

## 4. Phần B — Đấu nối & Lắp đặt 3 Cảm biến RS-485 (`4800 bps · 8N1`)

### 4.1. Bảng tổng hợp màu dây & Slave ID chuẩn cho cả 3 cảm biến

| Cảm biến | Áp dụng cho | Slave ID | Nguồn `+VDC` | Nguồn `0V` | RS-485 `A+` (Giữa) | RS-485 `B-` (Phải) | Thanh ghi đọc (`4800 8N1`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Bụi / Nhiệt / Ẩm `TT-PM/PMWS-N01`** | **Cả 46 trạm** (Loại 1 & 2) | **`1`** | **ĐỎ** *(Nâu)* | **ĐEN** | **TRẮNG / VÀNG** | **XANH DƯƠNG** | `Reg 0` Ẩm (`÷10`), `Reg 1` Nhiệt (`INT16 ÷10`), `Reg 2..4` PM2.5 / PM10 / PM1.0 |
| **Đo lượng mưa `EPCB ES-RAINF-01`** | **03 trạm** (Loại 2) | **`2`** | **ĐỎ** *(Nâu)* | **ĐEN** | **TRẮNG / VÀNG** | **XANH DƯƠNG** | `Reg 0` Lượng mưa (`÷10` mm), `Reg 1` Lật gáo · Nút Reset `FC06 Reg 0 = 90 (0x5A)` |
| **Tốc độ gió `EPCB ES-WS-02`** | **03 trạm** (Loại 2) | **`3`** | **ĐỎ** *(Nâu)* | **ĐEN** | **TRẮNG / VÀNG** | **XANH DƯƠNG** | `Reg 0` Tốc gió (`÷10` m/s), `Reg 1` Cấp gió Beaufort |

> **Quy tắc ghép chung 3 cảm biến trên 03 trạm Loại 2:** Cảm biến mới xuất xưởng hãng mặc định thường trùng **`Slave ID = 1`**. Trước khi nối song song cả 3 cảm biến vào chung bus RS-485 của M3, phải đảm bảo từng con đã được cài đúng địa chỉ riêng **`ID 1` (Bụi/Nhiệt/Ẩm)**, **`ID 2` (Mưa)**, **`ID 3` (Gió)** và cùng tốc độ **`4800 bps · 8N1`**.

### 4.2. Lưu ý lắp đặt cơ khí & test từng cảm biến

1. **Bụi / Nhiệt / Ẩm `TT-PM/PMWS-N01` (`ID 1` — có ở cả 46 trạm):**
   - Gắn miệng hút hướng xuống dưới (hoặc dùng phiên bản tán che nắng ngoài trời), tránh mưa tạt trực tiếp vào buồng laser và tránh đặt sát cục nóng điều hòa.
   - Chờ `15–30 giây` sau khi cấp nguồn để quạt laser quay ổn định rồi kiểm tra đủ 5 thẻ (`Độ ẩm`, `Nhiệt độ`, `PM2.5`, `PM10`, `PM1.0`) trên App SECOHOME.
2. **Đo lượng mưa gáo lật `EPCB ES-RAINF-01` (`ID 2` — chỉ ở 03 trạm Loại 2):**
   - Đặt nơi thoáng trời 100% (không bị mái tôn, tường hay tán cây che/nhỏ giọt thừa).
   - Bắt chặt chân đế và chỉnh ốc cho **bọt nước thước thủy bên trong nằm chính giữa vòng tròn**; tháo hết xốp/dây rút cố định gáo lật (nếu có) và lắp lưới lọc rác.
   - Rót từ từ ít nước sạch để gáo lật nghe tiếng *tách* → kiểm tra App tăng `Số lần lật gáo` và `Lượng mưa tích lũy (mm)` → **bấm nút `Reset bộ đếm mưa` (`0x5A`) trên App SECOHOME** đưa lượng mưa về `0.0 mm` trước khi bàn giao.
3. **Tốc độ gió 3 cốc `EPCB ES-WS-02` (`ID 3` — chỉ ở 03 trạm Loại 2):**
   - Lắp trên cột thoáng gió, **trục quay thẳng đứng vuông góc mặt đất**, xoay nhẹ bằng tay kiểm tra trơn êm và xác nhận thẻ `Tốc độ gió (m/s)` + `Cấp gió Beaufort` nhảy số trên App.

---

## 5. Phần C — Cài Wi-Fi tại chân công trình bằng Tem QR `40×30mm` & App SECOHOME

![Mẫu tem xuất xưởng 40x30mm Gateway M3 VNMap kèm mã QR cài Wi-Fi BLE và PIN 6 số](09_mau_tem_qr_ble_m3_vnmap.png)

1. Bật **Bluetooth + GPS** trên điện thoại, mở **App SECOHOME** (`https://app.secohome.vn`).
2. Bấm biểu tượng **Quét mã QR** ngay tại Trang chủ và quét mã QR trên tem `40×30mm` dán trên hộp M3.
3. App tự dò sóng `IoTPro_M3_XXXXXX_XXX`, tự xác thực **PIN 6 số** → chọn Wi-Fi tại công trình, nhập mật khẩu và bấm **Lưu**.
4. Nếu tem mờ hoặc cần lấy PIN từ xa khi thiết bị đang offline: nhấn thẳng chip vàng **`PIN XXXXXX`** trên thẻ thiết bị trong App SECOHOME để chép nhanh PIN 6 số hoặc gửi link cài nhanh BLE.

---

## 6. Phần D — Bảng xử lý nhanh 6 lỗi thường gặp ngoài công trình

| # | Triệu chứng thực tế | Nguyên nhân | Cách xử lý ngay |
| :-: | :--- | :--- | :--- |
| **1** | Không có khói nhưng **đèn ĐỎ `817` sáng liên tục**, App báo cháy giả 24/7 | **Chưa tháo nắp jumper đen** trên module `817` của bo M3 bản độ VNMap | Rút hẳn nắp jumper đen trên bo M3 ra; kiểm tra đèn ĐỎ `817` tắt hẳn |
| **2** | Đã hết hơi sương/khói nhưng đèn ĐỎ đầu báo & `817` vẫn sáng đứng | Chốt tự giữ (`latch`) chuẩn `EN 54-7` của `DHI-HY-C134` | Cắt nguồn `+VDC` ở chân **`1L+` trong `5–10 giây`** rồi cấp lại |
| **3** | Đấu 1 cảm biến RS-485 chạy, ghép thêm con 2–3 vào thì **cả bus `Timeout`** | Hai cảm biến **trùng `Slave ID = 1`** hoặc 1 con đấu ngược `A+/B-` | Tách từng con kiểm tra riêng, đặt đúng `ID 1 / 2 / 3` (`4800 8N1`) rồi ghép lại |
| **4** | Cảm biến RS-485 `Timeout` dù đã cấp nguồn, chỉ Khói `DI39` hoạt động | Đấu nhầm 2 dây **`A+` (Trắng/Vàng)** và **`B-` (Xanh dương)** hoặc mất nguồn cảm biến | Đo điện áp tại cảm biến (`24V` hoặc `12–15V DC`); kiểm tra đúng **Trắng/Vàng = `A+` (giữa)**, **Xanh dương = `B-` (phải)** |
| **5** | Bấm **`Reset bộ đếm mưa`** trên App nhưng mưa không về `0.0 mm` | Cảm biến mưa đặt nhầm `Slave ID` (phải là **`ID 2`**) | Xác nhận cảm biến mưa đang ở `ID 2` và đọc sống trên App rồi nhấn Reset lại |
| **6** | Quét mã QR tem `40×30mm` không thấy sóng BLE của M3 | Chưa cấp nguồn M3 (đèn XANH chưa sáng), chưa bật Bluetooth/GPS hoặc đứng quá xa (`> 5 m`) | Kiểm tra đèn XANH trên M3, bật Bluetooth + GPS, đứng cách hộp `< 3 m` quét lại |

---

## 7. Checklist nghiệm thu trước khi đóng tủ & bàn giao trạm VNMap

- [ ] **Nguồn DC:** Đo điện áp ổn định **`24V DC`** *(hoặc **`12V–15V DC`** nếu công trình không có `24V`)*; đèn **XANH LÁ** trên M3 sáng; dây **ĐỎ (`+`)** và **ĐEN (`-`)** siết chặt.
- [ ] **Đế báo khói `DHI-TCDZ`:** Đấu đủ 4 dây (`1L+`, `2L-`, `3`, `4`), xoắn gọn sợi đồng thừa.
- [ ] **Mạch khói — Bước 1 Test Linked:** Đã để cắm jumper kiểm chứng **đèn ĐỎ `817` SÁNG** và App SECOHOME ăn `DI39`.
- [ ] **Mạch khói — Bước 2 ĐÃ THÁO JUMPER:** Xác nhận bằng mắt **nắp jumper đen trên bo M3 ĐÃ ĐƯỢC THÁO HẲN**, **đèn ĐỎ `817` TẮT HẲN** khi không có khói.
- [ ] **Mạch khói — Bước 3 & 4 Test khói & Reset:** Đã test bằng máy tạo khói hơi sương mini (hoặc giấy trắng sạch, đã rút ra & đóng kín nắp), đã cắt nguồn `1L+` `5–10s` reset về `LED2` chớp `6s/lần` và App xanh **`Bình thường`**.
- [ ] **Bus RS-485 (`4800 8N1`):** Đúng quy tắc 4 màu dây **ĐỎ (`+`) · ĐEN (`-`) · TRẮNG/VÀNG (`A+` giữa) · XANH DƯƠNG (`B-` phải)**; chống nước mối nối ngoài trời (băng keo tự dính / hộp IP65).
- [ ] **Nghiệm thu đúng loại trạm trên App SECOHOME:**
  - **Loại 1 (`43 trạm`):** Đủ **6 thẻ sống** (`Báo khói DI39`, `Độ ẩm`, `Nhiệt độ`, `PM2.5`, `PM10`, `PM1.0`).
  - **Loại 2 (`03 trạm`):** Đủ **11/11 thẻ sống**; cảm biến mưa cân bọt thủy giữa và đã bấm **`Reset bộ đếm mưa`** về `0.0 mm`; cảm biến gió trục đứng quay êm.
- [ ] **Tem & An toàn tủ:** Bo mạch & ốc kim loại không cấn chạm; tem `40×30mm` (Mã M3 + PIN BLE + QR) dán phẳng, rõ nét.

---

## 8. Tài liệu gốc chính hãng đính kèm trong thư mục

- Datasheet đầu báo khói Dahua: `ref_01_DHI-HY-C134-Datasheet-Rev001.001.pdf`
- Hướng dẫn sử dụng đầu báo khói Dahua (`V1.0.3`, `07/2026`): `ref_02_DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf`
- Datasheet cảm biến Bụi mịn / Nhiệt / Ẩm `TT-PM/PMWS-N01`: `ref_03_TT-PM-PMWS-N01-Datasheet.pdf`
