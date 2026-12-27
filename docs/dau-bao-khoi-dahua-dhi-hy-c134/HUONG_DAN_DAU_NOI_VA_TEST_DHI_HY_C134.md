# Hướng dẫn Đấu nối, Test & Tích hợp Đầu báo khói quang Dahua `DHI-HY-C134` với Opto cách ly `PC817C` và ESP32 (`ZENOPCB.VN`)

- **Mã tài liệu:** `INUT-TECH-HYC134-2026-12`
- **Ngày lập & xác minh thực tế:** `27/12/2026`
- **Phạm vi áp dụng:** Kỹ thuật phần cứng & tích hợp IoT (iNut JSC)
- **Thiết bị thực tế kiểm thử:**
  - Đầu báo khói quang: **Dahua `DHI-HY-C134`** (`P/N: 1.0.01.36.16151-0012`, `Date: 2026-08`, `Software Version: V1.0`, `CE-HXC13`, `1008-CPR-MC 69267851`, chuẩn `EN 54-7:2018`)
  - Đế gắn đi kèm: **`DHI-TCDZ`**
  - Module cách ly tín hiệu: **`817 Module / 2 Channel Isolation`** (`PC817C`, trở hạn dòng **`302` = `3 kΩ`**)
  - Board điều khiển: **`ZENOPCB.VN` (ESP32)**
- **Tài liệu gốc hãng đối chiếu:** `DHI-HY-C134` Datasheet (`Rev 001.001`) & User's Manual **`V1.0.3` (`07/2026` — *Modify wiring*)**

---

## 1. Tóm tắt nhanh (TL;DR)

1. **`DHI-HY-C134` KHÔNG có tiếp điểm relay khô NO/NC** (nhiều shop ghi nhầm thông số từ mã `-RE`) và **KHÔNG có ngõ PNP**.
2. **Đúng sơ đồ `Figure 3-2` (Manual `V1.0.3`):**
   - **`1L+`**: `+24V DC` cấp vào từ tủ báo cháy / nguồn `24V DC`.
   - **`2L-`**: `0V / GND` cấp vào từ tủ báo cháy / nguồn `24V DC`.
   - **`3`**: `+24V DC` chuyền thẳng từ `1L+` đi ra (`1L+ ↔ 3` thông mạch `~0Ω`), cấp tiếp sang đầu báo kế tiếp và cực dương đèn báo phụ.
   - **`4`**: **Ngõ ra kéo mass kiểu `NPN` (`open-collector`)** — **hở mạch lúc chờ**, **kéo về `2L-` (`GND`) khi báo cháy**.
3. **Bẫy thực tế đã xử lý với module opto `PC817C` (`302` = `3 kΩ`):** Phải **gỡ hở jumper đen** trên module `817` để **không thông mass `G`** giữa phía `24V` và phía `ESP32` — nếu thông `G` đèn đỏ trên `817` sẽ sáng giả ngay cả khi đầu báo đang chờ bình thường.
4. **Hết khói / gỡ giấy giả lập khói KHÔNG tự hết báo cháy!** Đầu báo có **chốt tự giữ (`latch`)** chuẩn EN 54 — bắt buộc **cắt nguồn `24V` ở chân `1L+` khoảng `5–10 giây`** rồi cấp lại để reset về trạng thái chờ.

---

## 2. Thông số kỹ thuật chính

| Thông số | Giá trị (Tem gốc / Manual V1.0.3) | Ghi chú thực tế |
| --- | --- | --- |
| Nhà sản xuất | Zhejiang Huaxiao Technology Co., Ltd. (Dahua / Wisualarm) | `MADE IN CHINA`, `Date: 2026-08` |
| Nguyên lý cảm biến | Quang điện buồng mê cung chữ Y (2 mắt phát xanh + hồng ngoại, 1 mắt thu) | Tự bù nhiễm bụi buồng quang |
| Điện áp hoạt động | `DC 16V – DC 28V` (danh định **`DC 24V`**) | Khuyên dùng nguồn ổn áp `24V DC` |
| Dòng chờ (*Monitoring*) | `≤ 60 µA` | Đo chờ gần như bằng `0 mA` |
| Dòng báo động (*Alarm*) | `≤ 25 mA` | Tăng ~400 lần so với dòng chờ |
| Đèn LED đỏ (`LED2`) — Chờ | **Chớp `6 giây / lần`** | *Polling* bình thường |
| Đèn LED đỏ (`LED2`) — Báo cháy | **Sáng đứng liên tục** (*Remain lit*) | **Tự giữ (`latch`)**, không tự reset |
| Đèn LED đỏ (`LED2`) — Lỗi | **Chớp `2 giây / lần`** | *Fault* (cảm biến/hư hỏng) |
| Ngõ ra phụ (`3`, `4`) | Cấp cho đèn báo phụ `LED remote indicator` (vd. `DHI-HY-RI151`) | Dòng `HY-RI151` ở `24V`: `< 15 mA` |
| Diện tích bảo vệ (Datasheet) | `150 m²` (trần `< 4 m`) · `80 m²` (trần `4 m – 12 m`) | Theo chuẩn lắp đặt trần |
| Môi trường hoạt động | `-10°C đến +55°C` *(Datasheet ghi `+50°C`)*, `≤ 95% RH` | Không ngưng tụ |
| Kích thước / Khối lượng (cả đế) | `Φ100 mm × 46.3 mm` · `104.6 g` *(Datasheet ghi `96 g`)* | Chuẩn `EN 54-7:2018` |

> **Phân biệt mã hàng:** Mã **`DHI-HY-C134`** (bản đang kiểm thử) là bản tương thích đèn báo phụ (`4` kéo `GND`), **không** có relay khô NO/NC tích hợp như biến thể `-RE`. Khi triển khai luôn đối chiếu trực tiếp chữ in trên tem và sơ đồ đế `DHI-TCDZ`.

![Tem gốc đầu báo khói quang Dahua DHI-HY-C134](images/01-tem-dau-bao-dhi-hy-c134.jpg)

---

## 3. Sơ đồ chân đế `DHI-TCDZ` & kết quả đo kiểm thực tế

### 3.1. Bảng ý nghĩa 4 cọc đấu dây

| Cọc trên đế | Nhãn tem | Màu dây khi test | Chức năng theo `Figure 3-2` (V1.0.3) | Kết quả đo khi tháo đầu báo (không điện) | Trạng thái khi cấp `24V` lúc chờ (`6s/lần`) |
| --- | --- | --- | --- | --- | --- |
| **`1L+`** | `Signal input (+)` | Đỏ dày | Nguồn **`+24V DC`** vào | Thông **`~0Ω`** với chân `3` | `+24V DC` |
| **`2L-`** | `Signal input (-)` | Đen dày | Nguồn **`0V / GND`** vào | Hở mạch (`OL`) với chân `4` | `0V / GND` |
| **`3`** | `Signal output` | Cam mảnh | **`+24V DC` đi ra** (nối tiếp sang đầu sau + cực `24V` đèn phụ) | Thông **`~0Ω`** với chân `1L+` | `+24V DC` thường trực |
| **`4`** | `Signal output` | Xanh lá mảnh | **Ngõ kéo mass `NPN`** (cực `GND` đèn phụ `LED remote indicator`) | Hở mạch (`OL`) với chân `2L-` | **Hở mạch** → `V(3 ↔ 4) = 0V` |

*(Ghi chú: Trên tủ báo cháy hệ thường có thêm điện trở cuối tuyến `EOL` nối giữa chân **`3`** và **`2L-`** tại đầu báo cuối cùng của nhánh để giám sát đứt dây/tháo đầu báo. Khi đọc đơn lẻ 1 đầu báo bằng ESP32 + opto thì không bắt buộc lắp `EOL`.)*

![Sơ đồ đấu nối thực tế trên đế DHI-TCDZ](images/02-de-dhi-tcdz-dau-day.jpg)

### 3.2. Tính toán tương thích với module opto `PC817C` (`302` = `3 kΩ`)

- Điện trở hạn dòng trên board `817 Module 2 Channel Isolation`: mã SMD **`302` = `3.0 kΩ`**.
- Dòng kích LED đầu vào ở `24V DC` (qua IR LED `PC817C` `~1.2V` + LED báo đỏ SMD `~1.8–2.0V`):
  - `I ≈ (24 - 1.2 - 2.0) / 3000 ≈ 6.9 mA` *(nếu chỉ có IR LED nối tiếp: `~7.6 mA`)*.
- So với dòng chịu đựng của ngõ ra đèn phụ Dahua `DHI-HY-RI151` (`< 15 mA @ 24V DC`): **dòng `~7 mA` rất an toàn**, còn dư hơn 50% biên.
- Công suất tiêu tán trên điện trở `302`: `P = I² × R ≈ 0.15 – 0.17 W`.
  - *Lưu ý:* Nếu điện trở SMD là cỡ `0805` (`0.125 W`), khi để đầu báo **treo báo cháy liên tục hàng giờ**, con trở có thể hơi ấm — khuyến nghị reset sớm sau khi xác nhận báo động, hoặc nâng điện trở hạn dòng lên `4.7 kΩ` (`~4.4 mA`, `0.09 W`) nếu cần treo báo dài hạn.
- Hệ số truyền dòng (CTR) của `PC817C` đạt `200%–400%` → hoàn toàn bão hòa khi kéo chân GPIO `INPUT_PULLUP` của ESP32 (`< 0.1 mA`), mức `LOW` sạch khoảng `0.1–0.2 V`.

![Module opto cách ly 817 2 kênh gắn trên ZENOPCB.VN ESP32](images/03-module-opto-817-302.jpg)

---

## 4. Sơ đồ đấu nối chuẩn với ESP32 (`ZENOPCB.VN`)

```text
  Nguồn 24V DC (có hạn dòng / hoặc qua relay NC để reset từ xa)
    +24V ──[ Relay NC (tùy chọn reset) ]──► 1L+ (đế DHI-TCDZ)
      0V ─────────────────────────────────► 2L- (đế DHI-TCDZ)

  Đầu báo Dahua DHI-HY-C134 (đế DHI-TCDZ)        Module Opto PC817C (302 = 3kΩ)       ZENOPCB.VN (ESP32)
    Chân 3 (+24V ra)     ──────────────────────► IN1 (+)     │     V1 ──────────────► GPIO Input (INPUT_PULLUP)
    Chân 4 (NPN kéo GND) ──────────────────────► G (IN1 -)   │     G  ──────────────► GND (ESP32)
                                                  [JUMPER ĐEN: ĐỂ HỞ — CẤM CẮM!]
```

### Bảng logic trạng thái tín hiệu

| Trạng thái đầu báo | Đèn `LED2` trên đầu báo | Đèn đỏ trên `817` | Mức `GPIO` ESP32 (`INPUT_PULLUP`) | Hành động |
| --- | --- | --- | --- | --- |
| Chờ bình thường | Chớp **`6s / lần`** | **TẮT** | **`HIGH` (`1`)** | Bình thường |
| Có khói / Báo cháy | **Sáng đứng** | **SÁNG** | **`LOW` (`0`)** | Kích hoạt cảnh báo (tự giữ) |
| Mất nguồn / Tháo đầu báo | Tắt | **TẮT** | **`HIGH` (`1`)** | Không báo cháy giả |

> **Cảnh báo "bẫy" jumper mass chung:** Trên một số module `817` 2 kênh, việc cắm jumper làm **thông `G` đầu vào (phía `24V`) với `G` đầu ra (phía `ESP32`)**. Khi thử nghiệm thực tế, nếu `G` bị thông mass, **đèn đỏ `817` sẽ sáng giả liên tục dù không có khói** (tháo đầu báo ra khỏi đế mới tắt). Luôn **gỡ hở jumper** và kiểm tra không có đường mass chung giữa `24V` và `ESP32` trước khi chạy thật.

![Hiện tượng đèn đỏ sáng giả trên module 817 khi chưa gỡ cách ly mass](images/04-bay-jumper-sang-gia.jpg)

---

## 5. Cách test không cần khói & cơ chế Reset (`Latch`)

### 5.1. Quy trình kiểm thử an toàn (không đốt khói)

Đầu báo `DHI-HY-C134` **không có nút nhấn `TEST`** và Manual `V1.0.3` **không công bố hỗ trợ nam châm**.

| Cách test | Có hiệu quả? | Hướng dẫn / Lưu ý |
| --- | --- | --- |
| **Bình xịt test khói chuyên dụng** (*Smoke Detector Tester*) | **Tốt nhất** | Xịt cách khe lưới theo hướng dẫn chai, sạch, không bẩn buồng quang. |
| **Hơi nước ấm / máy phun sương mini** | **Có** | Đưa cách miệng ly nước sôi / vòi phun `15–20 cm` cho sương loãng bay vào; tránh đọng giọt nước vào mạch, test xong thổi khô. |
| **Đặt mẩu giấy trắng sạch tại giao điểm chữ Y** *(khi mở nắp)* | **Có (cực nhạy)** | Phản xạ ánh sáng từ 2 mắt phát trên xuống mắt thu dưới. Che nhẹ ánh sáng phòng, **không chạm tay vào mắt LED/mắt thu**, chờ **1–3 nhịp quét (`6–18 giây`)**. |
| **Dùng vật đen che mắt phát** | **Không** | Cảm biến hoạt động theo nguyên lý **tán xạ ánh sáng** (không phải chắn tia) — che đen càng tối nên không báo. |
| **Xì khí gas / bật lửa** | **Không — NGUY HIỂM** | Khí butane trong suốt không làm tán xạ ánh sáng; nguy cơ cháy nổ gần bo `24V`/ESP32 và chảy nhựa, ám muội. |
| **Chiếu đèn flash iPhone** | **Không tin cậy** | Mạch thu chỉ lấy mẫu đồng bộ theo xung IR + xanh dương; chiếu flash mạnh dễ gây bão hòa báo lỗi (`Fault`, chớp `2s/lần`). |

![Buồng quang chữ Y — 2 mắt phát trên, 1 mắt thu dưới](images/05-buong-quang-chu-y.jpg)

![Kết quả test giả lập khói — LED2 trên đầu báo sáng đứng chốt báo cháy](images/06-test-gia-lap-khoi-bao-chay.jpg)

### 5.2. Gỡ mẩu giấy trắng / hết khói bao lâu thì hết báo cháy?

- **KHÔNG BAO GIỜ tự hết!** Giống hầu hết đầu báo khói thường chuẩn `EN 54-7`, `DHI-HY-C134` có cơ chế **chốt tự giữ trạng thái báo động (`latch`)**. Sau khi rút mẩu giấy trắng (hoặc tan hết khói), `LED2` đỏ và opto `817` vẫn sáng liên tục cho tới khi được **reset bằng nguồn**.
- **Cách reset thủ công:** Ngắt nguồn **`24V DC` tại `1L+` khoảng `5–10 giây`** (cho tụ điện bên trong xả hết) rồi cấp lại. Đầu báo sẽ quay về chế độ chờ (đèn `LED2` chớp **`6s / lần`**), đèn đỏ `817` tắt, GPIO ESP32 quay về **`HIGH` (`1`)**.
- **Cách reset từ xa bằng ESP32 (`ZENOPCB.VN`):** Mắc nối tiếp **tiếp điểm `NC` của 1 module relay 1 kênh** vào đường **`+24V → 1L+`**. Khi người dùng nhấn nút **Reset báo cháy** trên app/web/SCADA:
  1. ESP32 kích relay **`5–10 giây`** để cắt nguồn `1L+`.
  2. Nhả relay cấp lại `24V`.
  3. Chờ thêm **`~2–3 giây`** ổn định khởi động rồi tiếp tục giám sát (hoặc debounce `1 giây` bỏ qua xung khởi động nếu có).
  4. **Lưu ý:** Nếu trong buồng quang vẫn còn giấy trắng/khói thật, sau khoảng `1–3 nhịp polling (6–18 giây)` đầu báo sẽ **báo cháy lại ngay** — tránh vòng lặp reset tự động vô hạn trong firmware!

```cpp
// Gợi ý cấu hình & debounce phía ESP32 (ZENOPCB.VN)
constexpr int PIN_SMOKE_OPTO = 21;   // V1 của module PC817C (kiểm tra đúng chân trống trên board)
constexpr int PIN_RESET_RELAY = 22;  // Kích relay NC cắt nguồn +24V cấp 1L+ (tùy chọn)
constexpr unsigned long DEBOUNCE_MS = 1000;

void setup() {
  pinMode(PIN_SMOKE_OPTO, INPUT_PULLUP); // HIGH = bình thường, LOW = báo cháy
  pinMode(PIN_RESET_RELAY, OUTPUT);
  digitalWrite(PIN_RESET_RELAY, LOW);    // Relay nghỉ -> NC đóng -> cấp 24V
}
```

*(Đổi lại mức kích hoạt `HIGH/LOW` của `PIN_RESET_RELAY` nếu dùng module relay kích mức thấp.)*

---

## 6. Phương án dự phòng: Đọc dòng `1L+` (`60 µA → 25 mA`) bằng transistor `PNP`

Trong trường hợp dùng chung với **nhiều model đầu báo khói thường 2 dây** không có chân `4` (hoặc cần phát hiện đứt dây / mất kết nối qua đường nguồn), vẫn có thể kích thẳng vào **`IN1 / G`** của module `817` bằng **3 linh kiện rời** (`S8550` / `2N3906` / `A1015` + `R_shunt 100Ω` + `R_b 1kΩ`):

```text
+24V ──┬──── E [ PNP: S8550 / 2N3906 ] C ────► IN1 (module 817 zin, trở 302)
       │                   │ B
       │                 [1kΩ]
       │                   │
       └───[ R_shunt 100Ω ]┴──► [ R_lim 150Ω (0.5–1W) ] ──► 1L+ (đầu báo khói)

0V (GND) ─────────────────────────────────────────────────► 2L- (đầu báo) & G (IN1-)
```

- **Lúc chờ (`60 µA`):** Sụt áp trên `100Ω` chỉ **`0.006 V`** → transistor ngắt cứng → đèn `817` tắt.
- **Lúc báo cháy (`25 mA`):** Sụt áp trên `100Ω` đạt **`~2.5 V`** (đầu báo vẫn còn `~17.8–21.5 V`, nằm gọn trong `16–28 V`) → transistor mở bão hòa → đèn `817` sáng rực, GPIO kéo `LOW`.

---

## 7. Checklist an toàn trước khi đóng nắp & lắp đặt thực tế

- [ ] Rút **mẩu giấy trắng** khỏi buồng chữ Y, thổi nhẹ sạch bụi và **đậy kín nắp mê cung đen + vỏ trắng**.
- [ ] **Xoắn gọn các sợi đồng mảnh** tại cọc **`1L+`** trên đế `DHI-TCDZ` (tránh bung sợi chạm sang cọc khác khi xoay khóa đầu báo).
- [ ] Xác nhận **jumper đen trên module `817` đã gỡ hở**, đo thông mạch `G (IN1)` và `G (V1)` không thông nhau.
- [ ] Kiểm tra mặt dưới module `817` và **ốc bắt kim loại góc bo** không chạm vào chân hàn / đường mạch trên `ZENOPCB.VN`.
- [ ] Nếu dùng nguồn `24V` tổ ong rời chưa có bảo vệ dòng khi test bàn, mắc nối tiếp trở hạn dòng `470Ω–1kΩ` ở dây `+24V` vào `1L+` (khi lắp vận hành chuẩn với `DHI-HY-C134`, giữ điện áp trên `1L+/2L-` trong dải `16–28 V DC`).
- [ ] Đã kiểm đủ **3 bước**: Chờ (`6s/lần`, `817` tắt, `HIGH`) → Báo cháy (`LED2` sáng đứng, `817` sáng, `LOW`) → Reset (cắt `24V` `5–10s`, về chờ `6s/lần`, `817` tắt, `HIGH`).
- [ ] Tránh lắp đầu báo ở khu vực nhiều hơi nước, bụi mịn, bếp, hoặc luồng gió điều hòa thổi thẳng.

---

## 8. Tài liệu gốc & hồ sơ đính kèm

- Datasheet hãng Dahua: [`refs/DHI-HY-C134-Datasheet-Rev001.001.pdf`](refs/DHI-HY-C134-Datasheet-Rev001.001.pdf)
- Hướng dẫn sử dụng hãng Dahua (`V1.0.3`, `07/2026`): [`refs/DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf`](refs/DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf)
- Ảnh thực tế đối chiếu: `images/01` đến `images/06`
