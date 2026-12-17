# ĐÁNH GIÁ TÁC ĐỘNG NGHỊ ĐỊNH 441/2026/NĐ-CP VỀ ƯU ĐÃI THUẾ TNDN ĐỐI VỚI INUT JSC (`03/DNKHCN`)

> **Mục đích tài liệu:** Lưu trữ phân tích chi tiết các quy định mới tại **Nghị định số 441/2026/NĐ-CP** đối chiếu trực tiếp với hồ sơ pháp nhân, Giấy chứng nhận Doanh nghiệp KH&CN (`03/DNKHCN`) và số liệu doanh thu/chi phí thực tế của **INUT JSC**, phục vụ ra quyết định chiến lược thuế & hồ sơ pháp lý giai đoạn `2026–2030`.
>
> **Ngày lập:** `17/12/2026` · **Tài liệu liên quan:** [Hồ sơ pháp lý DN KH&CN, Nhãn hiệu & Liên thông DVCQG](./HO_SO_PHAP_LY_DNKHCN_NHAN_HIEU_VA_LIEN_THONG_DVCQG.md)

---

## 1. THÔNG TIN VĂN BẢN & NGUỒN ĐỐI CHIẾU

* **Bài đăng tham chiếu:** Fanpage *Thông tin Chính phủ* — [Link bài viết gốc](https://www.facebook.com/share/p/1A5jJAYPsb/?mibextid=wwXIfr) (`post ID: 1672420664922707`), tóm tắt nội dung *“Sửa đổi, bổ sung một số quy định về ưu đãi thuế thu nhập doanh nghiệp”*.
* **Văn bản trọng tâm — Nghị định số `441/2026/NĐ-CP`:**
  * Ban hành ngày **`14/12/2026`**, sửa đổi, bổ sung một số điều của Nghị định **`320/2025/NĐ-CP`** (đã được sửa đổi, bổ sung bởi Nghị định **`141/2026/NĐ-CP`**) quy định chi tiết thi hành **Luật Thuế TNDN số `67/2025/QH15`**.
  * **Hiệu lực thi hành:** Từ ngày ký (`14/12/2026`); trong đó nhóm quy định về **ưu đãi công nghệ cao / KH&CN** (Điều 2, 3, 4, 5 sửa đổi Điều 18, 19, 20, 23) áp dụng từ **`01/07/2026`**; nhóm quy định về **chi phí được trừ** (Điều 9) áp dụng cho cả **kỳ tính thuế năm `2026`**.
* **Các văn bản pháp luật liên quan đồng bộ:**
  * **Luật Thuế TNDN số `67/2025/QH15`** (hiệu lực `01/10/2025`, áp dụng từ kỳ thuế `2025`): Quy định thuế suất phổ thông theo quy mô doanh thu (`15%` nếu doanh thu năm trước liền kề `≤ 3 tỷ đ`; `17%` nếu `> 3 tỷ` đến `≤ 50 tỷ đ`; `20%` nếu `> 50 tỷ đ`).
  * **Luật Công nghệ cao số `133/2025/QH15`** (hiệu lực `01/07/2026`): Phân tách rõ *DN sản xuất sản phẩm công nghệ cao*, *DN công nghệ cao Nhóm 2*, *DN công nghệ cao Nhóm 1* và *DN công nghệ chiến lược*.
  * **Quyết định số `23/2026/QĐ-TTg`** (ban hành `15/05/2026`, hiệu lực `01/07/2026`): Ban hành Danh mục công nghệ cao ưu tiên đầu tư phát triển & **100 sản phẩm công nghệ cao được khuyến khích phát triển** (có nhóm IoT, Edge Computing, AI, thiết bị/phần mềm điều khiển thông minh).
  * **Luật Khoa học, Công nghệ và Đổi mới sáng tạo 2025** & **Nghị định `268/2025/NĐ-CP`** (hiệu lực `14/10/2025`, thay thế Nghị định `13/2019/NĐ-CP` về DN KH&CN).
* **Pháp nhân đối chiếu:**
  * **Tên doanh nghiệp:** Công ty Cổ phần Đầu tư và Phát triển Công nghệ iNut (**INUT JSC**)
  * **Mã số doanh nghiệp / MST:** **`4401053694`** (thành lập lần đầu `10/08/2018`)
  * **Trụ sở ĐKKD hiện hành:** `161 Trường Chinh, Phường Tuy Hòa, Tỉnh Đắk Lắk, Việt Nam`
  * **Đại diện theo pháp luật:** **Ngô Huỳnh Ngọc Khánh** (Giám đốc)
* **Nguồn dữ liệu nội bộ `ksp-pdfsign` đã đối chiếu:**
  * Báo cáo `01/2026/BC-INUT` ngày `16/11/2026` đã ký số WIN-CA (*Document `#425`* — `Bao_Cao_DNKHCN_INUT_theo_CV_6211_SKHCN_DA_KY.pdf`).
  * Biểu A phụ lục số liệu (*Document `#421`* — `Bieu_A_Bao_Cao_DNKHCN_INUT_theo_CV_6211_SKHCN_CN_DMST.xlsx`).
  * Bản thuyết minh & minh chứng xuất xứ Việt Nam iNut Data Logger v1.1 Rockchip (*Document `#464`* — `Minh_Chung_Xuat_Xu_Viet_Nam_iNut_Data_Logger_v1.1_Rockchip.pdf`).
  * Bảng hóa đơn điện tử bán ra `ihoadon_invoices` trong `ksp.db`.

---

## 2. HIỆN TRẠNG PHÁP LÝ DN KH&CN & SỐ LIỆU THỰC TẾ CỦA INUT JSC

* **Giấy chứng nhận DN KH&CN hiện tại:**
  * Số Giấy chứng nhận: **`03/DNKHCN`**
  * Ngày cấp lần đầu: **`31/05/2019`**
  * Cơ quan cấp: Sở KH&CN tỉnh Phú Yên *(nay thuộc phạm vi quản lý của **Sở KH&CN tỉnh Đắk Lắk** sau sáp nhập địa giới hành chính)*.
  * Kết quả KH&CN được công nhận: *“Xây dựng và phát triển nền tảng kết nối vạn vật iNut Platform”*.
* **Chế độ ưu đãi đang hưởng (theo NĐ `13/2019/NĐ-CP` cũ):**
  * Miễn thuế TNDN **4 năm**, giảm **50%** số thuế phải nộp trong **9 năm tiếp theo** đối với thu nhập từ sản phẩm hình thành từ kết quả KH&CN.
  * Theo `01/2026/BC-INUT`, giai đoạn `2025–2026` là những năm cuối của chu kỳ giấy chứng nhận lần đầu, công ty đang chuẩn bị hồ sơ đăng ký bổ sung giải pháp mới cho chu kỳ `2026–2030`.
* **Số liệu thực tế năm `2025` (theo `01/2026/BC-INUT` & `Biểu A`):**
  * Tổng doanh thu trước thuế (`22` HĐĐT `C25TPK`): **`556.839.575 đ`** (`556,84 triệu đ`).
  * Doanh thu từ sản phẩm KH&CN: **`482.849.075 đ`** (chiếm **`86,71%`**, vượt xa ngưỡng tối thiểu `30%`).
  * Tổng chi phí đầu tư R&D & KH&CN năm 2025: **`507,57 triệu đ`** *(gồm `351,47 triệu đ` chi nghiên cứu phát triển công nghệ + `156,10 triệu đ` linh kiện điện tử, chip ESP32, module nguồn, truyền thông 4G IoT & hạ tầng cloud kiểm thử)*.
  * Thuế TNDN phát sinh: `10.020.400 đ`, được giảm `50%` theo ưu đãi DN KH&CN (`5.010.200 đ`), thực nộp **`5.010.200 đ`**.
* **Số liệu năm `2026`:**
  * Tổng giá trị thanh toán trên **`63` HĐĐT** đã phát hành trong `ihoadon_invoices` đến `16/12/2026`: **`~2,888 tỷ đ`** (~`2,89 tỷ đ`).
  * Ước cả năm theo Báo cáo `01/2026/BC-INUT`: **`~2,95 tỷ đ`**, trong đó doanh thu từ sản phẩm KH&CN ước **`~2,60 tỷ đ`** (**`~88%`**).
  * **Lưu ý ngưỡng `3 tỷ đ`:** Doanh thu `2025 < 3 tỷ` nên năm `2026` phần doanh thu ngoài ưu đãi vẫn được áp thuế suất SME **`15%`**. Tuy nhiên năm `2026` đã tiến sát mốc `3 tỷ đ` — nếu vượt mốc này, thuế suất SME từ `2027` sẽ chuyển sang **`17%`**, làm cho việc giữ và tối ưu ưu đãi DN KH&CN / Công nghệ cao càng có giá trị lớn.

---

## 3. ĐỐI CHIẾU 17 HẠNG MỤC TRÊN `03/DNKHCN` VỚI DANH MỤC SẢN PHẨM THỰC TẾ

### 3.1. Nhóm ĐÃ KHỚP tên/nhóm trên Giấy `03/DNKHCN` (được áp ưu đãi thuế ngay)
* `iNut Smart Cities` → khớp dòng **iNut Smartcity Data Logger (v1.0–v4.0)**, **iNut Smartcity RS485 WiFi / RS485 4G**, hệ thống Kiosk đô thị thông minh.
* `iNut PLC`, `iNut Monitoring`, `iNut Control`, `iNut Sensor`, `iNut Environment`, `iNut Manufacturing`, `iNut Smart Buildings` → khớp mảng **iNut Multi-PLC, quan trắc môi trường tự động TT10/BTNMT, giám sát Solar/năng lượng, SCADA nhà máy & tòa nhà**.
* `iNut Manager (Prime, XS, Pro, Edge, Plus)` → khớp **phần mềm điều khiển thiết bị & phát thanh thông minh iNut Manager Prime / Edge**.
* `iNut Precision Farming` → khớp giải pháp **iNut Nhà Yến / nông nghiệp chính xác**.
* Các tên nhãn còn lại đã có sẵn trên Giấy `03/DNKHCN`: `iNut Transportation`, `iNut MNC`, `iNut Oil-Gas-Mining`, `iNut Digital HealthCare`, `iNut Smarthome`, `iNut STEM`, `iNut Personal`.

### 3.2. Nhóm MỚI CHƯA CÓ TÊN ĐÍCH DANH trên `03/DNKHCN` (cần bổ sung để không bị loại ưu đãi khi quyết toán)
* **SportLive / Billiard Live / AI VAR** (giải pháp camera chuyên dụng giám sát & checkvar thể thao) — không khớp trực tiếp `17` nhóm trên giấy cấp năm `2019`.
* **iNut OPC, n-storage, DeepSeek Harness / Edge AI, VNMAP ONE AI / Kiosk thông tin nguồn, dòng Data Logger Rockchip (v1.1–v4.0)** — cần đưa rõ tên thương mại và cấu phần công nghệ vào phụ lục cập nhật cho chu kỳ `2026–2030` (khớp Kiến nghị 1 trong `01/2026/BC-INUT`).

### 3.3. Nhóm KHÔNG thuộc diện ưu đãi KH&CN (bắt buộc hạch toán tách riêng)
* Hàng hóa thương mại nhập khẩu (tờ khai `A11`) và thiết bị/vật tư mua ngoài bán kèm hợp đồng (cảm biến mua rời, đầu báo khói Dahua, dây cáp Saicom, màn hình/phụ kiện bán lại nguyên trạng).
* Phải mở sổ/khoản mục tách riêng khỏi doanh thu sản phẩm KH&CN; áp dụng thuế suất SME (**`15%`** cho kỳ `2026`, **`17%`** từ `2027` nếu doanh thu năm `2026` vượt `3 tỷ đ`).

---

## 4. PHÂN TÍCH TÁC ĐỘNG TỪNG ĐIỂM MỚI CỦA NGHỊ ĐỊNH 441/2026/NĐ-CP

### 4.1. Những lợi ích iNut ĐƯỢC HƯỞNG TRỰC TIẾP
* **Định danh rõ khung ưu đãi cho DN KH&CN theo Luật mới (`điểm e khoản 2 Điều 18`):**
  * Liên kết chuẩn theo Luật KH,CN&ĐMST `2025` với mức ưu đãi chuẩn: **thuế suất `10%` trong `15 năm`; miễn `4 năm` (`0%`), giảm `50%` trong `9 năm` tiếp theo (`5%`)** đối với phần thu nhập từ sản phẩm KH&CN.
* **Thêm quyền chọn dời năm bắt đầu hưởng ưu đãi (`điểm a khoản 6 Điều 23` — mới bổ sung):**
  * Nếu kỳ tính thuế đầu tiên phát sinh doanh thu/thu nhập từ giấy chứng nhận mới có thời gian hưởng ưu đãi **dưới `12` tháng**, doanh nghiệp được chọn **hưởng ngay** hoặc **đăng ký cơ quan thuế tính từ kỳ tính thuế tiếp theo** (tránh lãng phí 1 năm miễn/giảm thuế khi lợi nhuận kỳ đầu còn thấp).
* **Cơ chế "nối dài & nâng hạng" không mất thời gian ưu đãi (`khoản 2 Điều 23` — sửa đổi mới):**
  * Nếu DN đang hưởng hoặc đã hưởng hết ưu đãi cũ mà được cấp văn bản xác nhận/chứng nhận ở bậc ưu đãi cao hơn (như **DN Công nghệ cao Nhóm 1** hoặc **DN Công nghệ chiến lược**), thì **vẫn được hưởng tiếp cho thời gian còn lại** theo công thức: `Tổng thời gian ưu đãi mới − Số năm đã hưởng trước đó`.
  * Cùng một thời gian nếu có nhiều mức ưu đãi trên cùng một khoản thu nhập → **được quyền chọn mức có lợi nhất** (trong kỳ `2026`: phần SP KH&CN chọn ưu đãi DN KH&CN; phần thương mại ngoài danh mục hưởng thuế SME `15%`).
* **Mở đường lên hạng "DN Công nghệ cao Nhóm 1" (`điểm e1 khoản 2 Điều 18`):**
  * Mức ưu đãi kịch trần: **thuế suất `10%` trong `25 năm`** (miễn `4 năm`, giảm `50%` trong `9 năm`). Với cơ chế trừ lùi tại khoản 2 Điều 23, dù iNut đã hưởng ~`7–8` năm từ `2019`, nếu đạt chuẩn Nhóm 1 vẫn còn **~`17–18` năm thuế suất `10%`** (kéo dài tới khoảng năm `2044`).
* **Gỡ vướng chứng từ thanh toán tiền mặt ở vùng khó khăn (`Điều 9` — áp dụng ngay kỳ `2026`):**
  * Chi trả lương hoặc mua hàng hóa/dịch vụ của hộ/cá nhân có **"Nơi ở hiện tại"** thuộc địa bàn có điều kiện KT-XH khó khăn hoặc đặc biệt khó khăn (ví dụ nhân sự/CTV ở các huyện miền núi như Sông Hinh, Sơn Hòa, Đồng Xuân...) **không bắt buộc chứng từ thanh toán không dùng tiền mặt** vẫn được tính vào chi phí được trừ.

### 4.2. Những điểm KHÔNG hưởng thêm (tránh tốn công theo đuổi sai hướng)
* **Mục "Doanh nghiệp sản xuất sản phẩm công nghệ cao" (`điểm e2 khoản 2 Điều 18` — thuế suất `17%` trong `10 năm`):**
  * **Không có lợi thêm cho iNut** vì iNut đã là DN KH&CN (ưu đãi `0% → 5% → 10%` vượt trội hơn nhiều) và thuế SME dưới `50` tỷ vốn cũng chỉ `15%–17%`. Chỉ có ý nghĩa nếu một DN thường vượt mốc doanh thu `50 tỷ` (tránh thuế `20%`).
* **Ngoại lệ tiền mặt theo địa bàn trụ sở:**
  * Trụ sở iNut tại **Phường Tuy Hòa, Đắk Lắk** không thuộc địa bàn khó khăn/đặc biệt khó khăn, nên quy định thanh toán không dùng tiền mặt thông thường vẫn áp dụng đầy đủ.

### 4.3. So sánh 3 phương án chiến lược cho giai đoạn `2026–2030`

| Tiêu chí so sánh | Phương án 1: Giữ nguyên `03/DNKHCN` cũ (`NĐ 13/2019`) | Phương án 2: Cấp đổi/bổ sung `03/DNKHCN` (`NĐ 268/2025` + `NĐ 441/2026`) | Phương án 3: Nâng hạng lên DN Công nghệ cao Nhóm 1 (`Luật CNC 133/2025` + `NĐ 441/2026`) |
| :--- | :--- | :--- | :--- |
| **Thuế suất & Thời hạn** | Miễn `4 năm`, giảm `50%` trong `9 năm` tiếp theo (bảo lưu theo điều khoản chuyển tiếp NĐ `268/2025`). | **Thuế suất `10%` trong `15 năm`** (`5%` trong giai đoạn giảm `50%`, sau đó `10%` đến hết chu kỳ 15 năm trừ phần đã hưởng). | **Thuế suất `10%` trong `25 năm`** (trừ số năm đã hưởng từ 2019 vẫn còn **~`17–18 năm`** hưởng `10%` tới ~`2044`). |
| **Phạm vi sản phẩm được miễn/giảm** | Chỉ `17` nhóm ghi trên giấy năm `2019`; rủi ro bị soi/loại doanh thu `Billiard Live`, `n-storage`, `Edge AI`, `Data Logger` mới. | Bao phủ **đầy đủ toàn bộ danh mục sản phẩm mới** bổ sung cho chu kỳ `2026–2030`. | Bao phủ toàn bộ danh mục sản phẩm công nghệ cao đạt chuẩn theo **QĐ `23/2026/QĐ-TTg`**. |
| **Điều kiện đáp ứng của iNut** | Đã có sẵn, không cần làm thêm thủ tục. | **Rất khả thi:** Đã có nền `03/DNKHCN`, chỉ cần cập nhật địa chỉ, bổ sung SP mới và bổ sung **quyền tác giả phần mềm** (hoặc sáng chế/GPHI). | **Sáng cửa nhưng cần chuẩn hóa:** Đã đạt chuẩn chi R&D (`507,57 tr` >> 1%), SP khớp `QĐ 23/2026`, có hồ sơ nội địa hóa (`#464`) & QCVN; cần bổ sung **HTQL chất lượng (ISO 9001/QCVN)**, quyền sở hữu công nghệ (bản quyền phần mềm) & chứng minh **tỷ lệ nội địa hóa `≥ 40%`**. |
| **Đề xuất chọn** | Không khuyến nghị (rủi ro hụt danh mục SP mới). | **Ưu tiên làm ngay trong `2026–2027`** (làm bàn đạp an toàn). | **Mục tiêu nâng hạng `2027–2028`** sau khi hoàn tất Bước 1 & Bước 2. |

### 4.4. Combo ưu đãi R&D đi kèm (theo Luật KH,CN&ĐMST `2025`)
* **Tính chi phí R&D được trừ lên đến `200%` chi phí thực tế** khi xác định thu nhập chịu thuế TNDN (nếu tập hợp đủ hồ sơ, chứng từ đề tài/nhiệm vụ R&D hợp lệ).
* **Trích lập Quỹ phát triển KH&CN và ĐMST tối đa `20%` thu nhập tính thuế hằng năm** (hữu ích nhất khi kết thúc giai đoạn miễn thuế `0%` để tái đầu tư mở rộng hạ tầng, thiết bị lab, AI/IoT).

---

## 5. CHECKLIST LỘ TRÌNH HÀNH ĐỘNG ĐỀ XUẤT

### P0 — Khóa sổ & Quyết toán thuế năm `2026` (Làm ngay)
- [ ] **Soát bảng kê mua hàng/dịch vụ của hộ, cá nhân (`Điều 9` NĐ `441/2026/NĐ-CP` — áp dụng ngay kỳ `2026`):** Kiểm tra toàn bộ giao dịch lập bảng kê có giá trị từ **`5 triệu đồng/ngày` trở lên** (cộng dồn cùng một người bán trong ngày) phải có **chứng từ chuyển khoản** (trừ trường hợp cá nhân cư trú tại xã/huyện KT-XH khó khăn/đặc biệt khó khăn).
- [ ] **Tách rõ sổ kế toán doanh thu/chi phí 2 mảng:**
  - Mảng 1: Sản phẩm KH&CN thuộc `03/DNKHCN` (`~88%` doanh thu 2026) → áp ưu đãi DN KH&CN.
  - Mảng 2: Hàng thương mại nhập khẩu (`A11`) & vật tư mua ngoài bán lại → áp thuế suất SME (`15%` cho kỳ `2026`).
- [ ] **Scan lưu trữ bản gốc `03/DNKHCN`** (`31/05/2019`) vào kho `ksp-pdfsign` (hiện trong DB mới có công văn & báo cáo `#418`, `#425`, chưa có file scan tờ Giấy chứng nhận gốc).

### P1 — Chuẩn hóa `03/DNKHCN` & SHTT (`2026–2027`)
- [ ] **Kích hoạt VNeID Định danh Tổ chức** cho MST `4401053694` và làm thủ tục cập nhật địa chỉ Đắk Lắk trên `4` văn bằng nhãn hiệu (`1.015010.01`) theo [Hồ sơ pháp lý DN KH&CN](./HO_SO_PHAP_LY_DNKHCN_NHAN_HIEU_VA_LIEN_THONG_DVCQG.md).
- [ ] **Đăng ký Quyền tác giả Chương trình máy tính (`1.005160.01` — Cục Bản quyền tác giả)** cho các phần mềm/firmware tự phát triển: *iNut Platform / Data Logger firmware, iNut OPC, n-storage, Billiard Live / SportLive, KSP PDF Signer* (lệ phí nhà nước thấp, giải quyết dứt điểm điểm nghẽn SHTT nêu trong `01/2026/BC-INUT`).
- [ ] **Làm thủ tục cấp thay đổi/bổ sung `03/DNKHCN` (`1.014446.01` theo NĐ `268/2025/NĐ-CP`)** tại Sở KH&CN Đắk Lắk:
  - Cập nhật địa chỉ mới (`161 Trường Chinh, Phường Tuy Hòa, Tỉnh Đắk Lắk`).
  - Bổ sung đích danh các dòng sản phẩm chủ lực mới (*iNut Data Logger v1.1–v4.0 Rockchip, iNut RS485 WiFi/4G, Kiosk thông tin nguồn / VNMAP ONE AI, SportLive / Billiard Live, iNut OPC, n-storage, Edge AI*) vào danh mục sản phẩm hình thành từ kết quả KH&CN.

### P2 — Chuẩn bị hồ sơ nâng hạng "DN Công nghệ cao Nhóm 1" (`2027–2028`)
- [ ] **Hoàn thiện hệ thống quản lý chất lượng** (đánh giá áp dụng `ISO 9001` kết hợp các chứng nhận hợp quy QCVN hiện có).
- [ ] **Chuẩn hóa hồ sơ tỷ lệ nội địa hóa `≥ 40%`** kế thừa từ mẫu `Minh_Chung_Xuat_Xu_Viet_Nam_iNut_Data_Logger_v1.1_Rockchip.pdf` (`#464`) + bảng tính giá thành chi tiết (PCBA nhập `8473` vs giá trị vỏ nhôm VN, firmware độc quyền, tích hợp, đo kiểm tại VN).
- [ ] **Đánh giá nộp hồ sơ DN Công nghệ cao Nhóm 1** (Luật `133/2025/QH15`) để hưởng khung **thuế suất `10%` trong `25 năm`** (áp dụng cơ chế trừ lùi tại `khoản 2 Điều 23` NĐ `441/2026/NĐ-CP`), kéo dài vùng đệm thuế thấp tới khoảng năm `2044`.
