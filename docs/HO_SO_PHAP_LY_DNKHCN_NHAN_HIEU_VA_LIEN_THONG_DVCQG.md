# HỒ SƠ PHÁP LÝ DN KH&CN, NHÃN HIỆU ĐỘC QUYỀN & HIỆN TRẠNG LIÊN THÔNG VNeID / DVC QUỐC GIA — INUT JSC

> **Phạm vi tài liệu:** Tổng hợp đối chiếu thực tế từ phiên đăng nhập trực tiếp Cổng Dịch vụ công Quốc gia (`dichvucong.gov.vn`), hệ thống tra cứu Sở hữu trí tuệ (`wipopublish.ipvietnam.gov.vn`, `dichvucong.ipvietnam.gov.vn`), dữ liệu pháp nhân INUT JSC và kho hồ sơ nội bộ `ksp-pdfsign` tại ngày **15/12/2026**.
>
> **Pháp nhân đối chiếu:** **CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT** (`INUT JSC`) · MST/MSDN: **`4401053694`** · Trụ sở ĐKKD hiện hành: `161 Trường Chinh, Phường Tuy Hòa, Tỉnh Đắk Lắk, Việt Nam` · Đại diện theo pháp luật: **Ngô Huỳnh Ngọc Khánh** (Giám đốc).

---

## 1. TỔNG QUAN HIỆN TRẠNG LIÊN THÔNG ("ĐÃ LINK CHƯA?") — MA TRẬN 4 TẦNG

**Kết luận ngắn gọn:** Giấy chứng nhận **DN KH&CN (`03/DNKHCN`)** và **các văn bằng Nhãn hiệu độc quyền** của INUT JSC **CHƯA tự động liên thông (link)** vào tài khoản VNeID lẫn kho `Tài liệu điện tử` trên Cổng Dịch vụ công Quốc gia (`dichvucong.gov.vn`).

Nguyên nhân đến từ **hai tầng**: (1) tài khoản VNeID của Giám đốc hiện mới có định danh cá nhân (chưa kích hoạt **Định danh Tổ chức** cho MST `4401053694`), và (2) ở cấp hạ tầng nhà nước, trong `37/37` CSDL đã công bố kết nối trên `dichvucong.gov.vn` (theo **Báo cáo số 817/BTP-KSTT ngày 02/10/2026**), dữ liệu doanh nghiệp mới tự động thay giấy tờ cho **Giấy chứng nhận Đăng ký doanh nghiệp**, còn **DN KH&CN** và **Sở hữu công nghiệp** vẫn quản lý ở cổng/sở chuyên ngành.

| Tầng hệ thống | Trạng thái kiểm tra thực tế (15/12/2026) | Dữ liệu đã có / Đã link | Dữ liệu chưa link / Khoảng trống | Việc cần làm tiếp |
| :--- | :--- | :--- | :--- | :--- |
| **1. VNeID Định danh Tổ chức** (`MST 4401053694`) | Đã kiểm tra SSO thực tế trên `sso.dancuquocgia.gov.vn` -> chọn mode **`Tổ chức`** | VNeID cá nhân Mức 2 đã hoạt động (`accountLevel: 2`) | SSO vẫn trả về `accountType: 1` (`type: "CITIZEN"`, `taxCode: ""`) — **chưa có thẻ Định danh Tổ chức INUT JSC** | Người đại diện pháp luật mở app **VNeID** -> **Định danh tổ chức** -> đăng ký cho MST `4401053694` |
| **2. Cổng DVC Quốc gia** (`dichvucong.gov.vn`) | Đã kiểm tra trực tiếp `/ho-so-cong-dan/dvc-thong-tin-tai-khoan`, `/dvc-giay-to-ca-nhan`, `/ket-noi-co-so-du-lieu` | `37/37` CSDL công bố; **CSDL quốc gia về ĐKDN** (QĐ `50/QĐ-BTC` & tin công bố `07/05/2026`) đã thay thế GCN ĐKKD giấy khi làm TTHC | Kho **`Tài liệu điện tử`** đang trống; **Bộ KH&CN** (mục 6/14 bảng Bộ ngành kết nối) hiện mới kết nối chiều nhận *CSDL Dân cư* & *CSDL ĐKDN*, **chưa đẩy tự động `03/DNKHCN` và Văn bằng SHTT sang DVCQG** | Hoàn tất VNeID Tổ chức để truy cập kho hồ sơ doanh nghiệp; khi nộp TTHC liên quan KH&CN/SHTT vẫn đính kèm bản điện tử/scan GCN |
| **3. Cổng chuyên ngành KH&CN & Cục SHTT** | Đã kiểm tra `dichvucong.ipvietnam.gov.vn` (`HTTP 200`), `wipopublish.ipvietnam.gov.vn` (TLS handshake reset tại thời điểm kiểm tra), dữ liệu `ip_trademarks` & hồ sơ KH&CN 2025–2026 | Cục SHTT đang lưu **4 bằng nhãn hiệu đã cấp + 1 đơn từ chối** (công bố công khai theo chủ đơn `INUT`); Sở KH&CN Đắk Lắk đang quản lý báo cáo định kỳ cho `03/DNKHCN` | Cổng Cục SHTT (`dichvucong.ipvietnam.gov.vn`) dùng tài khoản ngành riêng + USB Token (không phụ thuộc hoàn toàn VNeID); **4 văn bằng nhãn hiệu đang mang địa chỉ cũ Bình Tân, TP.HCM** | Làm thủ tục cập nhật địa chỉ chủ văn bằng về `161 Trường Chinh, P. Tuy Hòa, Đắk Lắk` (`1.015010.01`); bổ sung sản phẩm `03/DNKHCN` theo NĐ `268/2025/NĐ-CP` (`1.014446.01`) |
| **4. Kho hồ sơ nội bộ `ksp-pdfsign` & NAS** | Đã truy vấn `ksp.db` (`ip_trademarks`, `documents`) và `reports/2025_bao_cao_dnkhcn/` | Có dữ liệu 5 đơn nhãn hiệu trong `ip_trademarks`; có Công văn `6211/SKHCN-CN&ĐMST` (`#418`), `1781/CKN-DN` (`#419`), Báo cáo `01/2026/BC-INUT` đã ký WIN-CA (`#425`) và bản thuyết minh xuất xứ VNMAP/Data Logger (`#464`) | **Chưa tìm thấy bản PDF scan gốc** của **GCN `03/DNKHCN`** và **4 tờ Văn bằng bảo hộ nhãn hiệu** trong bảng `documents` của `ksp.db` | Dùng máy scan Fujitsu fi-6230 (`remote-scanner`) quét 2 mặt 300 DPI bản gốc `03/DNKHCN`, 4 văn bằng nhãn hiệu và ĐKKD mới nhất lưu vào `ksp-pdfsign` |

### Hướng dẫn 5 bước kích hoạt VNeID Tổ chức cho INUT JSC
*(Theo Nghị định `69/2024/NĐ-CP` và Quyết định `29/2026/QĐ-TTg`, từ `01/07/2025` các tài khoản doanh nghiệp cũ trên DVC Quốc gia ngừng hiệu lực; mọi đăng nhập SSO doanh nghiệp đi qua VNeID Tổ chức)*:
1. Mở app **VNeID** trên điện thoại của Người đại diện theo pháp luật (tài khoản **Mức độ 2**).
2. Vào mục **Định danh tổ chức** (hoặc *Đổi tài khoản* -> **Đăng ký định danh tổ chức**) và nhập passcode.
3. Chọn nhóm **Doanh nghiệp có mã số thuế**, kê khai đúng tên **CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT** và MST **`4401053694`**.
4. Xác nhận gửi yêu cầu để hệ thống đối soát với **CSDL quốc gia về đăng ký doanh nghiệp** (thường duyệt từ 3–15 ngày làm việc nếu dữ liệu trùng khớp).
5. Sau khi được cấp thẻ **Định danh Tổ chức**, anh có thể **ủy quyền ngay trên app VNeID** cho kế toán/nhân sự phụ trách nộp hồ sơ thuế, hải quan, BHXH, DVCQG mà không phải chia sẻ tài khoản VNeID cá nhân.

---

## 2. HỒ SƠ GIẤY CHỨNG NHẬN DOANH NGHIỆP KHOA HỌC VÀ CÔNG NGHỆ (`03/DNKHCN`)

### 2.1. Thông số pháp lý hiện hành
Trích xuất thống nhất từ Báo cáo `01/2026/BC-INUT` đã ký số WIN-CA ([Document #425](https://ksp-pdf-signer.p2p.inut.io.vn/s/LuJACYKygJXa55dS0Dmxce8_41VHIwLT)) và hồ sơ KH&CN nội bộ:
* **Số Giấy chứng nhận:** **`03/DNKHCN`**
* **Ngày cấp lần đầu:** **`31/05/2019`**
* **Cơ quan cấp:** Sở Khoa học và Công nghệ tỉnh Phú Yên *(hiện trụ sở `161 Trường Chinh, P. Tuy Hòa, Tỉnh Đắk Lắk` thuộc phạm vi quản lý hành chính của **Sở KH&CN tỉnh Đắk Lắk** sau sáp nhập địa giới hành chính)*
* **Kết quả KH&CN được công nhận:** *“Xây dựng và phát triển nền tảng kết nối vạn vật iNut Platform”*
* **Danh mục sản phẩm ghi trên GCN `03/DNKHCN`:** `iNut PLC`, `iNut Sensor`, `iNut Monitoring`, `iNut Control`, `iNut Transportation`, `iNut Smart Cities`, `iNut MNC`, `iNut Manufacturing`, `iNut Oil-Gas-Mining`, `iNut Smart Buildings`, `iNut Precision Farming`, `iNut Digital HealthCare`, `iNut Smarthome`, `iNut STEM`, `iNut Environment`, `iNut Personal`, `iNut Manager` (`Prime`, `XS`, `Pro`, `Edge`, `Plus`).

### 2.2. Tình hình thực hiện & Ưu đãi thuế TNDN
* **Điều kiện tỷ trọng doanh thu sản phẩm KH&CN (tối thiểu `30%` theo NĐ `13/2019/NĐ-CP`):**
  * **Năm 2025 (đối soát 22 HĐĐT `C25TPK`):** Doanh thu trước thuế đạt `556.839.575 đ`, trong đó doanh thu từ sản phẩm KH&CN đạt **`482.849.075 đ` (`86,71%`)** — vượt xa ngưỡng `30%`. Thuế TNDN phát sinh `10.020.400 đ`, được giảm `50%` theo ưu đãi DN KH&CN (`5.010.200 đ`), thực nộp `5.010.200 đ`.
  * **Năm 2026 (đến 16/11/2026, đối soát 60 HĐĐT):** Đã phát hành **`2.655.791.847 đ`** (ước cả năm `2.950.000.000 đ`, sản phẩm KH&CN ~`88%`).
* **Khung ưu đãi thuế TNDN DN KH&CN:** Miễn **`4` năm** và giảm **`50%` số thuế phải nộp trong `9` năm tiếp theo** đối với thu nhập từ sản xuất, kinh doanh sản phẩm hình thành từ kết quả KH&CN được chứng nhận *(cần lưu giữ đầy đủ bảng kê tách riêng doanh thu/chi phí sản phẩm KH&CN từng kỳ quyết toán thuế)*.
* **Hồ sơ báo cáo đã nộp trong hệ thống:**
  * Công văn `6211/SKHCN-CN&ĐMST` (`15/11/2026`, Sở KH&CN Đắk Lắk) — Document `#418`
  * Công văn `1781/CKN-DN` (`28/10/2026`, Cục Khởi nghiệp & Doanh nghiệp công nghệ - Bộ KH&CN) — Document `#419`
  * Báo cáo `01/2026/BC-INUT` (đã ký số WIN-CA ngày `16/11/2026`) — Document `#425`

### 2.3. Việc cần làm với `03/DNKHCN` cho giai đoạn 2026–2030
Trên DVC Quốc gia hiện đã chuẩn hóa bộ thủ tục mới theo **Nghị định `268/2025/NĐ-CP`**:
* **Mã TTHC `1.014446.01`**: *Thủ tục cấp thay đổi nội dung, cấp lại Giấy chứng nhận doanh nghiệp khoa học và công nghệ (Nghị định số `268/2025/NĐ-CP`)* — Cơ quan giải quyết: `Ủy ban nhân dân cấp tỉnh` (đầu mối tiếp nhận tại địa phương là **Sở KH&CN tỉnh Đắk Lắk**).
* **Lý do nên làm trong 2026–2027:**
  1. Cập nhật thông tin địa chỉ hành chính mới (`Phường Tuy Hòa, Tỉnh Đắk Lắk`) cho đồng bộ ĐKKD hiện hành.
  2. **Bổ sung danh mục sản phẩm mới** sinh doanh thu chủ lực hiện tại (`iNut Data Logger v1.1–v4.0` nền tảng Rockchip, `iNut RS485 WiFi/4G`, `Kiosk truyền thanh thông minh`, giải pháp `Edge AI` / `VNMAP ONE AI`, `SportLive / Billiard Live`, nền tảng `n-storage`) để toàn bộ doanh thu mới tiếp tục đủ điều kiện hưởng ưu đãi thuế TNDN hợp lệ khi thanh tra/kiểm tra thuế.
  3. **Bổ trợ hồ sơ năng lực:** Nên đăng ký thêm **Quyền tác giả Chương trình máy tính (`1.005160.01`)** cho `iNut Platform` / `n-storage` / `KSP` để làm căn cứ chứng minh kết quả KH&CN tự chủ khi thẩm định bổ sung danh mục.

---

## 3. KIỂM TOÁN DANH MỤC VĂN BẰNG NHÃN HIỆU ĐỘC QUYỀN (`ip_trademarks`)

### 3.1. Giải đáp thắc mắc "3 nhãn hiệu" vs thực tế "4 bằng đã cấp"
Trong cơ sở dữ liệu `ksp.db` (`ip_trademarks`) đồng bộ theo hồ sơ Cục SHTT (`WIPO Publish`), INUT JSC đã nộp **5 đơn nhãn hiệu** trong cùng đợt cuối năm 2019 (cùng **Nhóm 09 & Nhóm 42**). Trong đó:
* **Đợt cấp bằng thứ nhất (`09/12/2021`) có `3` bằng:** **`iNut`**, **`iNutPlatform`**, **`iNutDoor`** *(đây là 3 bằng anh thường nhớ tới)*.
* **Đợt cấp bằng thứ hai (`06/10/2022`) có thêm `1` bằng:** **`iNutMuro`** *(tổng cộng hiện có **4 văn bằng đang được bảo hộ có hiệu lực**)*.
* **Còn `1` đơn bị từ chối:** **`iNutNebi`** (`VN-4-2019-48906`).

*(Ghi chú kiểm tra live ngày 15/12/2026: Máy chủ `wipopublish.ipvietnam.gov.vn` tại IP `103.226.251.127:443` bị ngắt bắt tay TLS `SSL_ERROR_SYSCALL` ở thời điểm truy vấn tự động nên chưa tải lại ảnh/XML mới nhất; toàn bộ số đơn, số bằng và thời hạn dưới đây đối chiếu từ tập dữ liệu chuẩn trong `backend/app/trademark.py` và bảng `ip_trademarks` của `ksp.db`.)*

### 3.2. Bảng chi tiết 5 hồ sơ nhãn hiệu của INUT JSC

| STT | Nhãn hiệu | Số đơn (`App ID`) | Số văn bằng | Nhóm (Nice) | Ngày nộp đơn | Ngày cấp bằng | Trạng thái | Hạn bảo hộ (10 năm) | Mở cửa gia hạn (trước 6 tháng) | Hạn chót ân hạn (muộn +6 tháng) |
| :-: | :--- | :--- | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| 1 | **`iNut`** | `VN-4-2019-43953` | **`4-0405854-000`** | `9, 42` | `04/11/2019` | `09/12/2021` | **Cấp bằng** | **`04/11/2029`** | `04/05/2029` | `04/05/2030` |
| 2 | **`iNutPlatform`** | `VN-4-2019-43954` | **`4-0405855-000`** | `9, 42` | `04/11/2019` | `09/12/2021` | **Cấp bằng** | **`04/11/2029`** | `04/05/2029` | `04/05/2030` |
| 3 | **`iNutDoor`** | `VN-4-2019-43955` | **`4-0405856-000`** | `9, 42` | `04/11/2019` | `09/12/2021` | **Cấp bằng** | **`04/11/2029`** | `04/05/2029` | `04/05/2030` |
| 4 | **`iNutMuro`** | `VN-4-2019-48905` | **`4-0440677-000`** | `9, 42` | `02/12/2019` | `06/10/2022` | **Cấp bằng** | **`02/12/2029`** | `02/06/2029` | `02/06/2030` |
| 5 | **`iNutNebi`** | `VN-4-2019-48906` | *(Không có)* | `9, 42` | `02/12/2019` | — | **Từ chối** | — | — | — |

### 3.3. Cảnh báo quan trọng về địa chỉ chủ văn bằng & dự toán gia hạn
1. **Lệch địa chỉ trụ sở trên cả 4 văn bằng đã cấp:**
   * Trên hồ sơ Cục SHTT, chủ văn bằng đang ghi địa chỉ cũ thời điểm nộp đơn năm 2019: **`Số 161/2 đường Trương Phước Phan, Khu phố 1, Phường Bình Trị Đông, Quận Bình Tân, TP. Hồ Chí Minh`**.
   * Trong khi ĐKKD hiện hành của công ty là: **`161 Trường Chinh, Phường Tuy Hòa, Tỉnh Đắk Lắk, Việt Nam`**.
   * **Tác động:** Khi dùng văn bằng nhãn hiệu để đi đấu thầu, đưa vào hồ sơ DN KH&CN hoặc làm thủ tục bảo vệ SHTT với Hải quan (`1.007797.04`), bên đối chiếu sẽ soi sự khác biệt địa chỉ. Cần làm **Thủ tục sửa đổi thông tin trên văn bằng bảo hộ (`1.015010.01` — Cục Sở hữu trí tuệ)** để ghi nhận địa chỉ Đắk Lắk trên Sổ đăng ký quốc gia về sở hữu công nghiệp.
2. **Dự toán lệ phí gia hạn đúng hạn (chu kỳ 10 năm tiếp theo, mở từ `04/05/2029`):**
   * Theo TT `263/2016/TT-BTC` & TT `63/2023/TT-BTC` (đã cài sẵn trong `backend/app/trademark.py`), mỗi nhãn hiệu `2` nhóm (`9, 42`) hết đúng **`1.000.000 VNĐ`/văn bằng**:
     * Lệ phí gia hạn hiệu lực: `100.000 đ × 2 nhóm = 200.000 đ`
     * Phí sử dụng văn bằng (10 năm): `250.000 đ (nhóm đầu) + 150.000 đ (nhóm 2) = 400.000 đ`
     * Phí thẩm định yêu cầu gia hạn: `160.000 đ`
     * Phí công bố thông tin gia hạn: `120.000 đ`
     * Phí đăng bạ thông tin gia hạn: `120.000 đ`
   * **Tổng cộng gia hạn cả 4 văn bằng đúng hạn:** **`4.000.000 VNĐ`** *(nếu nộp muộn trong 6 tháng ân hạn chịu thêm 10% lệ phí gia hạn/tháng muộn)*.

---

## 4. BẢN ĐỒ THỦ TỤC DOANH NGHIỆP GIÁ TRỊ CAO TRÊN DVC QUỐC GIA CHO INUT JSC

Tổng số thủ tục khối **Doanh nghiệp** tra cứu được trên `dichvucong.gov.vn` tại thời điểm kiểm tra là **`4.855` thủ tục**, chia thành **11 nhóm vòng đời**: *Khởi sự kinh doanh · Lao động và BHXH · Tài chính doanh nghiệp · Điện lực, đất đai, xây dựng · Thương mại, quảng cáo · Sở hữu trí tuệ, đăng ký tài sản · Thành lập chi nhánh, VPĐD · Đấu thầu, mua sắm công · Tái cấu trúc doanh nghiệp · Giải quyết tranh chấp hợp đồng · Tạm dừng, chấm dứt hoạt động*.

Dưới đây là các mã TTHC thực chiến nhất mà INUT JSC có thể khai thác sau khi kích hoạt **VNeID Tổ chức** (phần lớn khi nộp trực tuyến sẽ SSO hoặc chuyển sang cổng chuyên ngành kèm **USB Token doanh nghiệp**):

| Nhóm mục tiêu | Tên thủ tục trên DVC Quốc gia | Mã TTHC | Cơ quan giải quyết | Giá trị thực tế cho INUT JSC |
| :--- | :--- | :---: | :--- | :--- |
| **KH&CN** | Cấp thay đổi nội dung, cấp lại GCN DN KH&CN *(NĐ `268/2025/NĐ-CP`)* | `1.014446.01` | UBND cấp tỉnh *(Sở KH&CN Đắk Lắk)* | Cập nhật địa chỉ mới & bổ sung sản phẩm Rockchip/Edge AI để giữ ưu đãi thuế TNDN |
| **Bản quyền phần mềm** | Cấp GCN đăng ký quyền tác giả — **Chương trình máy tính** | `1.005160.01` | Cục Công nghiệp văn hóa & Bản quyền tác giả (Bộ VHTTDL) | Bảo hộ pháp lý mã nguồn `iNut Platform`, `n-storage`, `KSP` cho đấu thầu & hồ sơ `03/DNKHCN` |
| **SHTT — Nhãn hiệu** | Sửa đổi thông tin trên văn bằng bảo hộ, thay đổi trong Sổ ĐKQG SHCN | `1.015010.01` | Cục Sở hữu trí tuệ | Cập nhật địa chỉ Bình Tân -> Tuy Hòa, Đắk Lắk trên 4 văn bằng `iNut*` |
| **SHTT — Mở rộng** | Thủ tục đăng ký nhãn hiệu *(nộp mới cho `VNMAP` / sản phẩm mới nếu cần)* | `1.015002.01` | Cục Sở hữu trí tuệ | Bổ sung bảo hộ thương hiệu mới khi mở rộng hệ sinh thái |
| **Tiêu chuẩn — Bao bì** | Cấp quyền sử dụng **Mã số, Mã vạch (GS1)** | `1.115187.01` | Trung tâm Mã số, mã vạch quốc gia | Gắn mã vạch GS1 chính chủ lên hộp/tem thiết bị iNut Data Logger & cảm biến |
| **Thương mại điện tử** | Thông báo nền tảng/website TMĐT bán hàng có chức năng đặt hàng trực tuyến | `1.115417.01` | Bộ Công Thương (`online.gov.vn`) | Bắt buộc nếu web công ty (`inut.vn`) mở giỏ hàng/đặt mua online trực tiếp |
| **Xúc tiến thương mại** | Thông báo hoạt động khuyến mại | `2.000033.01` | Sở Công Thương | Tuân thủ pháp luật khi chạy chương trình giảm giá, tặng kèm thiết bị rộng rãi |
| **Tần số / Vô tuyến** | Cấp phép mạng thông tin vô tuyến điện nội bộ / thiết bị tần số riêng | `2.002788.02` | Cục Tần số vô tuyến điện | Chỉ áp dụng nếu triển khai thiết bị phát ngoài băng tần/công suất miễn cấp phép |
| **Mật mã dân sự** | Cấp mới GP kinh doanh / GP XNK sản phẩm mật mã dân sự | `1.013199.01`<br>`1.013203.01` | Ban Cơ yếu Chính phủ | Chỉ cần rà soát nếu thiết bị/phần mềm thuộc Danh mục sản phẩm mật mã dân sự phải xin phép |
| **Hải quan & XNK** | Thủ tục hải quan NK/XK; C/O ưu đãi; Đề nghị kiểm tra/giám sát hàng hóa bảo hộ SHTT | `1.006440.01`<br>`1.007797.04` | Hải quan / Xuất nhập khẩu *(liên thông Một cửa Quốc gia `vnsw.gov.vn`)* | Phục vụ nhập bo mạch/linh kiện, xin C/O và bảo hộ thương hiệu iNut ở cửa khẩu |
| **Đấu thầu & Tài chính** | Nhóm *Đấu thầu, mua sắm công*; Thanh toán trực tuyến thuế/BHXH/lệ phí | — | Hệ thống Mạng đấu thầu QG (`muasamcong.mpi.gov.vn`) / Thuế / BHXH | Tham gia gói thầu công, tra cứu lịch sử đóng thuế/BHXH, nộp phí TTHC |

---

## 5. LỘ TRÌNH HÀNH ĐỘNG ƯU TIÊN (CHECKLIST 2026–2029)

### Giai đoạn P0 — Làm ngay (Tuần này)
- [ ] **Kích hoạt Định danh Tổ chức trên app VNeID** cho **Công ty Cổ phần Đầu tư và Phát triển Công nghệ INUT** (`MST 4401053694`) để mở khóa toàn bộ luồng `Tổ chức` trên `dichvucong.gov.vn`.
- [ ] **Scan lưu trữ bản gốc lên `ksp-pdfsign`** (dùng máy scan `remote-scanner` 300 DPI duplex):
  - Giấy chứng nhận DN KH&CN số **`03/DNKHCN`** (`31/05/2019`)
  - **4 Văn bằng bảo hộ nhãn hiệu**: `4-0405854-000` (`iNut`), `4-0405855-000` (`iNutPlatform`), `4-0405856-000` (`iNutDoor`), `4-0440677-000` (`iNutMuro`)
  - Giấy chứng nhận ĐKDN mới nhất (địa chỉ `161 Trường Chinh, P. Tuy Hòa, Tỉnh Đắk Lắk`)

### Giai đoạn P1 — Trong năm 2026–2027 (Hoàn thiện đồng bộ & mở rộng bảo hộ)
- [ ] **Sửa đổi địa chỉ trên 4 văn bằng nhãn hiệu (`1.015010.01`)** tại Cục SHTT (trực tiếp qua `dichvucong.ipvietnam.gov.vn` + USB Token doanh nghiệp) từ địa chỉ cũ Bình Tân, TP.HCM sang `161 Trường Chinh, Phường Tuy Hòa, Tỉnh Đắk Lắk`.
- [ ] **Đăng ký Quyền tác giả Chương trình máy tính (`1.005160.01`)** cho bộ phần mềm cốt lõi (`iNut Platform`, `n-storage`, `KSP PDF Signer`) để tăng điểm năng lực đấu thầu và làm hồ sơ nguồn cho DN KH&CN.
- [ ] **Cấp thay đổi/bổ sung danh mục sản phẩm `03/DNKHCN` (`1.014446.01`, NĐ `268/2025/NĐ-CP`)** tại Sở KH&CN tỉnh Đắk Lắk cho chu kỳ `2026–2030`, cập nhật đầy đủ dòng Data Logger Rockchip, Kiosk truyền thanh, Edge AI (`VNMAP ONE AI`), SportLive/Billiard Live.
- [ ] **Cân nhắc bổ sung theo nhu cầu thương mại:** Đăng ký **Mã số, Mã vạch GS1 (`1.115187.01`)** nếu thương mại hóa đóng hộp bán lẻ; **Thông báo Website TMĐT (`1.115417.01`)** nếu mở tính năng đặt hàng trực tuyến trên website.

### Giai đoạn P2 — Theo dõi dài hạn (Mốc năm 2029)
- [ ] **`04/05/2029`:** Mở cửa sổ gia hạn 3 văn bằng `iNut`, `iNutPlatform`, `iNutDoor` (hạn chót đúng hạn `04/11/2029`, ngân sách dự kiến `3.000.000 đ`).
- [ ] **`02/06/2029`:** Mở cửa sổ gia hạn văn bằng `iNutMuro` (hạn chót đúng hạn `02/12/2029`, ngân sách dự kiến `1.000.000 đ`).
- [ ] Định kỳ kiểm tra lại khi `wipopublish.ipvietnam.gov.vn` mở lại kết nối ổn định để chạy đồng bộ logo & trạng thái trong `/api/trademarks/sync` trên `ksp-pdfsign`.
