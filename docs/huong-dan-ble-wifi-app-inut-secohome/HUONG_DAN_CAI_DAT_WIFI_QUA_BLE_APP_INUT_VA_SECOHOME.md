# Hướng Dẫn Cài Đặt Wi-Fi & Kiểm Tra Trạng Thái Thiết Bị Qua Bluetooth BLE (App iNút & App SECOHOME)

Tài liệu này hướng dẫn chi tiết cách sử dụng **Bluetooth Low Energy (BLE)** trên điện thoại thông minh để **quét tìm thiết bị**, **kiểm tra trạng thái mạng/phần cứng** và **cấu hình kết nối Wi-Fi** cho thiết bị iNut thông qua hai ứng dụng chính thức: **iNút - IoT Platform** và **SECOHOME**.

> **Lưu ý về tính năng trên thiết bị:**
> Thiết bị **iNut Smartcity** khi xuất xưởng từ **12/2026** sẽ được tích hợp sẵn tính năng cấu hình qua BLE; nếu thiết bị chưa có, vui lòng liên hệ **Công ty Cổ phần iNut (iNut JSC)** để được hỗ trợ cập nhật OTA và mua gói nâng cấp.

---

## Mục lục

1. [Chuẩn bị & Tải ứng dụng](#1-chuẩn-bị--tải-ứng-dụng)
2. [Hướng dẫn trên App iNút (iNút - IoT Platform)](#2-hướng-dẫn-trên-app-inút-inút---iot-platform)
3. [Hướng dẫn trên App SECOHOME (Công cụ nhanh — Không cần đăng nhập)](#3-hướng-dẫn-trên-app-secohome-công-cụ-nhanh--không-cần-đăng-nhập)
4. [So sánh nhanh: Nên dùng App iNút hay App SECOHOME?](#4-so-sánh-nhanh-nên-dùng-app-inút-hay-app-secohome)
5. [Mẹo xử lý sự cố thường gặp (FAQ)](#5-mẹo-xử-lý-sự-cố-thường-gặp-faq)

---

## 1. Chuẩn bị & Tải ứng dụng

Trước khi thao tác, hãy chuẩn bị đầy đủ các điều kiện sau:

| Hạng mục | Yêu cầu cần chuẩn bị |
| --- | --- |
| **Ứng dụng di động** | Tải một trong hai ứng dụng chính thức từ kho ứng dụng (**Google Play** / **App Store**): **iNút - IoT Platform** (biểu tượng iNut) hoặc **SECOHOME**. |
| **Thiết bị iNut** | Thiết bị đã được cấp nguồn ổn định, hỗ trợ BLE (tên phát sóng dạng `inut-xxxxxx` hoặc `iNut_xxxxxx`, ví dụ trong ảnh minh họa là `inut-206-80`). |
| **Khoảng cách thao tác** | Đứng gần thiết bị trong phạm vi **2 – 5 mét** để tín hiệu Bluetooth ổn định. |
| **Quyền trên điện thoại** | Bật **Bluetooth** và **Vị trí (Location / GPS)** (bắt buộc trên Android để quét thiết bị BLE xung quanh). Cấp thêm quyền **Camera** nếu sử dụng tính năng quét mã QR. |
| **Mật khẩu mặc định thiết bị** | Mật khẩu xác thực thiết bị khi cấu hình mặc định là **`inut12345`** (dùng chung với mật khẩu trang cấu hình cục bộ; khuyến nghị đổi lại sau khi bàn giao vận hành). |
| **Thông tin Wi-Fi** | Chuẩn bị sẵn **tên mạng Wi-Fi (SSID)** và **mật khẩu Wi-Fi** nơi lắp đặt thiết bị (khuyến nghị mạng Wi-Fi 2.4GHz ổn định hoặc băng tần thiết bị hỗ trợ). |

---

## 2. Hướng dẫn trên App iNút (iNút - IoT Platform)

App **iNút** phù hợp khi bạn vừa muốn cấu hình Wi-Fi qua BLE, vừa muốn xem sâu hơn các thông số giao diện mạng (`eth`/`end0`, `wlan0`, `ap0`), radar cổng dịch vụ và quản lý thiết bị lâu dài trong tài khoản cá nhân.

### Bước 2.1: Đăng nhập hoặc Đăng ký tài khoản mới

1. Mở ứng dụng **iNút**, chọn ngôn ngữ hiển thị (**Tiếng Việt**).
2. Nếu đã có tài khoản, nhập **Email** và **Mật khẩu**, sau đó nhấn **ĐĂNG NHẬP**.
3. Nếu chưa có tài khoản, nhấn **Đăng ký** ở bên dưới nút đăng nhập.

   ![Màn hình đăng nhập App iNút](images/01_inut_dang_nhap.png)

4. Tại màn hình **Tạo Tài Khoản iNut**: nhập **Email** của bạn, nhập **Mật khẩu** (ít nhất 6 ký tự), nhập lại vào ô **Xác nhận mật khẩu**, rồi nhấn **TẠO TÀI KHOẢN**.

![Màn hình tạo tài khoản trên App iNút](images/02_inut_dang_ky.png)

---

### Bước 2.2: Chuyển sang tab Cài đặt và chọn Cài Đặt iNut PC (BLE)

1. Sau khi đăng nhập, ứng dụng mở màn hình **Bảng điều khiển** (nếu là tài khoản mới sẽ hiển thị các nút **CÀI ĐẶT THIẾT BỊ MỚI (WI-FI)**, **QUÉT MÃ QR**, **NHẬN CHIA SẺ**).
2. Để dùng Bluetooth BLE thay cho kết nối Wi-Fi Hotspot thủ công, hãy chạm vào tab **Cài đặt** (biểu tượng bánh răng) ở thanh điều hướng phía trên.

   ![Màn hình Bảng điều khiển trên App iNút](images/03_inut_bang_dieu_khien.png)

3. Trong tab **Cài đặt** → mục **TRONG MẠNG**, chạm vào thẻ màu xanh lá **Cài Đặt iNut PC — Cài đặt các thiết bị hỗ trợ BLE** nằm ở phía trên cùng.
   *(Lưu ý: Nút **+ Cài wifi nhanh** bên dưới dùng khi bạn kết nối trực tiếp vào Wi-Fi `iNut_xxxxxx` của thiết bị; thẻ **Cài Đặt iNut PC** dùng giao thức Bluetooth BLE nên điện thoại không bị mất Internet Wi-Fi/4G khi cài đặt).*

![Tab Cài đặt và lối vào Cài Đặt iNut PC BLE trên App iNút](images/04_inut_tab_cai_dat_ble.png)

---

### Bước 2.3: Quét tìm và kết nối thiết bị qua BLE

1. Nhấn nút **QUÉT TÌM THIẾT BỊ HỖ TRỢ BLE**.
2. Chờ vài giây để ứng dụng liệt kê các thiết bị lân cận trong mục **THIẾT BỊ INUT TÌM THẤY**. Mỗi thẻ hiển thị tên thiết bị (ví dụ `inut-206-80`), địa chỉ phần cứng (`02:0E:4D:58:66:80`) và cường độ sóng BLE (ví dụ `-70 dBm`).
3. Tìm đúng tên thiết bị cần cấu hình và nhấn nút **KẾT NỐI** bên phải.

![Danh sách thiết bị tìm thấy qua BLE trên App iNút](images/05_inut_quet_ble.png)

---

### Bước 2.4: Kiểm tra trạng thái mạng & Radar cổng dịch vụ

Ngay khi ghép nối thành công, nhãn trạng thái ở đầu màn hình chuyển sang **ENCRYPTED LINK** (kèm nút **NGẮT KẾT NỐI** khi muốn thoát). Tại đây bạn có thể kiểm tra tức thì:

1. **Giao diện mạng vật lý trực tiếp:**
   - **`ETH // end0`**: Trạng thái cổng mạng dây Ethernet (`LINK DOWN` nếu chưa cắm cáp mạng, hoặc trạng thái đang kết nối), địa chỉ IP nội bộ và MAC phần cứng.
   - **`WLAN // wlan0`**: Tên mạng Wi-Fi thiết bị đang kết nối (**TARGET SSID**), địa chỉ **IPV4 LEASE** (ví dụ `192.168.1.8`) và chất lượng sóng Wi-Fi (`-41 dBm`).
   - **`AP // ap0`**: Điểm phát cấu hình cục bộ dự phòng của thiết bị (ví dụ Gateway `192.168.50.1`, Hotspot `inut-206-80-config`).

   ![Trạng thái kết nối BLE và thông tin giao diện mạng trên App iNút](images/06_inut_trang_thai_mang.png)

2. **Radar cổng dịch vụ hệ thống:** Cuộn xuống phía dưới để quan sát trạng thái **`OPEN`** / **`CLOSED`** của các cổng dịch vụ trên thiết bị (cổng giao diện web hệ thống, cổng dịch vụ quản trị, cổng MQTT IoT...).

![Radar kiểm tra cổng dịch vụ hệ thống trên App iNút](images/07_inut_radar_cong_dich_vu.png)

---

### Bước 2.5: Quét Wi-Fi, nhập mật khẩu & xác nhận kết nối thành công

1. Cuộn xuống khung **CẤU HÌNH LIÊN KẾT WI-FI CHO iNUT PC**.
2. Nhấn **QUÉT LẠI WI-FI** để thiết bị tự dò các sóng Wi-Fi xung quanh.
3. Chạm vào tên mạng Wi-Fi bạn muốn kết nối trong danh sách **MẠNG WI-FI QUÉT ĐƯỢC (CHẠM ĐỂ CHỌN)** (ví dụ `MACHTUDONG_SMARTHOME`). Tên mạng sẽ tự động điền vào ô **TÊN WI-FI NHÀ BẠN (SSID)**.
4. Nhập **MẬT KHẨU WI-FI** (có thể nhấn biểu tượng con mắt bên phải để kiểm tra lại ký tự vừa nhập).
5. Nhập **MẬT KHẨU THIẾT BỊ INUT PC** (mặc định là **`inut12345`** nếu chưa từng đổi).
6. Nhấn nút màu xanh lá **KÍCH HOẠT & LIÊN KẾT WI-FI CHO INUT PC**.

   ![Danh sách Wi-Fi quét được và biểu mẫu cấu hình trên App iNút](images/08_inut_quet_wifi_va_form.png)

7. Chờ vài giây để thiết bị thực hiện kết nối vào mạng Wi-Fi mới. Khi thành công, hộp thoại **Kết nối Wi-Fi thành công!** sẽ hiển thị tên Wi-Fi vừa liên kết và **Địa chỉ IP mới** của thiết bị. Nhấn **OK** để đóng hộp thoại.

![Thông báo kết nối Wi-Fi thành công trên App iNút](images/09_inut_ket_noi_wifi_thanh_cong.png)

---

## 3. Hướng dẫn trên App SECOHOME (Công cụ nhanh — Không cần đăng nhập)

App **SECOHOME** nổi bật ở chỗ cho phép mở ngay công cụ **Cấu hình WiFI qua BLE** từ màn hình chào thông qua mục **Công cụ nhanh**, cực kỳ tiện lợi cho kỹ thuật viên lắp đặt tại công trình hoặc khi cần thao tác nhanh mà chưa cần đăng nhập tài khoản.

*(Ghi chú: Nếu bạn đã đăng nhập vào tài khoản SECOHOME, tính năng tương tự cũng có sẵn trong **Bộ công cụ** của ứng dụng với cùng giao diện thao tác).*

### Bước 3.1: Chọn Công cụ nhanh → Cấu hình WiFI qua BLE

1. Mở ứng dụng **SECOHOME**, tại màn hình chào ban đầu, nhấn vào nút **Công cụ nhanh** nằm ngay phía trên nút **Đăng nhập**.

   ![Màn hình chào App SECOHOME với nút Công cụ nhanh](images/10_secohome_man_hinh_chao.png)

2. Tại màn hình **Công cụ nhanh**, chạm vào mục **Cấu hình WiFI qua BLE** (có gắn thẻ *Hỗ trợ PIN 6 số* / đổi mật khẩu Wi-Fi & cấu hình trạm).

![Danh sách tiện ích trong Công cụ nhanh trên App SECOHOME](images/11_secohome_cong_cu_nhanh.png)

---

### Bước 3.2: Quét và chọn thiết bị BLE lân cận

1. Ứng dụng tự động quét các thiết bị **SecoHome / iNut** gần bạn trong mục **Thiết bị xung quanh** (có thể dùng bộ lọc **Mặc định**, **Inut PC**, **Inut M**, **Tất cả**, hoặc nhấn nút góc phải để dừng/quét lại).
2. Quan sát tên thiết bị và mức tín hiệu (ví dụ `inut-206-80` với tín hiệu `-70 dBm`), sau đó chạm vào dòng thiết bị cần cài đặt để kết nối.

![Màn hình quét thiết bị BLE trên App SECOHOME](images/12_secohome_quet_ble.png)

---

### Bước 3.3: Xem trạng thái Wi-Fi, Card mạng & Mạng Wi-Fi xung quanh

Sau khi thiết bị kết nối thành công và hiển thị nhãn xanh **Đã kết nối BLE**, ứng dụng hiển thị toàn bộ thông tin trên một màn hình gọn gàng:

1. **Trạng thái Wi-Fi của thiết bị** (có nút **Làm mới**): cho biết trạng thái (**Đã kết nối**), **Mạng Wi-Fi (SSID)**, **Địa chỉ IP**, **Tín hiệu** (`-41 dBm`). Nếu thiết bị đã từng lưu sẵn mạng Wi-Fi trước đó, mục **Wi-Fi đã lưu trên mạch (bấm để dùng lại nhanh)** sẽ hiện nút chọn nhanh màu xanh để kết nối lại tức thì.
2. **Card mạng**: hiển thị cổng dây `end0` cùng trạng thái cáp mạng, **Địa chỉ IP** và **Địa chỉ MAC**.
3. **Mạng Wi-Fi xung quanh** (có nút **Quét lại Wi-Fi**): liệt kê các sóng Wi-Fi khả dụng kèm mức phần trăm tín hiệu và chuẩn bảo mật (`wpa2`).

![Trạng thái Wi-Fi, card mạng và danh sách Wi-Fi xung quanh trên App SECOHOME](images/13_secohome_trang_thai_va_quet_wifi.png)

---

### Bước 3.4: Nhập mật khẩu thiết bị & mật khẩu Wi-Fi để kết nối

1. Chạm vào tên mạng Wi-Fi mong muốn trong danh sách **Mạng Wi-Fi xung quanh** (ví dụ `MACHTUDONG_SMARTHOME`) để mở hộp thoại **Kết nối Wi-Fi**.
2. Kiểm tra ô **MẬT KHẨU THIẾT BỊ** (mặc định là **`inut12345`**; có thể nhấn biểu tượng con mắt để xem rõ ký tự).
3. Nhập **MẬT KHẨU WI-FI** vào ô phía dưới. *(Mẹo: App có chú thích rõ đối với mạng Wi-Fi đã được lưu sẵn trên mạch trước đó, bạn có thể để trống mật khẩu để dùng lại hoặc nhập mật khẩu mới nếu vừa đổi mật khẩu router).*
4. Nhấn nút xanh **Kết nối**.

   ![Hộp thoại nhập mật khẩu thiết bị và mật khẩu Wi-Fi trên App SECOHOME](images/14_secohome_nhap_mat_khau_wifi.png)

5. Khi cấu hình hoàn tất, thanh thông báo màu xanh **Đã cập nhật trạng thái Wi-Fi** sẽ xuất hiện ở cạnh dưới màn hình, đồng thời thông số SSID, IP và tín hiệu được cập nhật tự động. Bạn có thể nhấn **Ngắt kết nối** ở góc trên bên phải nếu không thao tác thêm.

![Thông báo Đã cập nhật trạng thái Wi-Fi trên App SECOHOME](images/15_secohome_cap_nhat_wifi_thanh_cong.png)

---

## 4. So sánh nhanh: Nên dùng App iNút hay App SECOHOME?

| Tiêu chí | App iNút (`iNút - IoT Platform`) | App SECOHOME |
| --- | --- | --- |
| **Yêu cầu đăng nhập để cài BLE** | Đăng nhập tài khoản trước khi vào tab **Cài đặt** | **Không bắt buộc** (dùng ngay tại **Công cụ nhanh**) |
| **Xem trạng thái mạng** | Chi tiết từng giao diện (`end0`, `wlan0`, `ap0`) + tần số/kênh sóng | Gọn gàng: trạng thái Wi-Fi, IP, tín hiệu + Card mạng `end0` |
| **Kiểm tra cổng dịch vụ thiết bị** | Có **Radar cổng dịch vụ hệ thống** (`OPEN`/`CLOSED`) | Không hiển thị bảng Radar cổng |
| **Chọn nhanh Wi-Fi đã lưu** | Chọn từ danh sách quét Wi-Fi | Có chip **Wi-Fi đã lưu trên mạch (bấm để dùng lại nhanh)** |
| **Bộ lọc loại thiết bị BLE** | Liệt kê danh sách thiết bị iNut tìm thấy | Có bộ lọc **Mặc định / Inut PC / Inut M / Tất cả** |
| **Mật khẩu mặc định thiết bị** | `inut12345` | `inut12345` |

**Gợi ý chọn nhanh:**
- Dùng **App SECOHOME (Công cụ nhanh)** khi đi công trình cần đổi/cài đặt Wi-Fi nhanh cho nhiều thiết bị liên tục mà không muốn đăng nhập.
- Dùng **App iNút** khi cần theo dõi thêm trạng thái Hotspot dự phòng (`ap0`), kiểm tra **Radar cổng dịch vụ** hoặc quản lý thiết bị gắn trực tiếp vào tài khoản người dùng.

---

## 5. Mẹo xử lý sự cố thường gặp (FAQ)

- **Không tìm thấy thiết bị khi bấm quét BLE:**
  - Kiểm tra điện thoại đã bật cả **Bluetooth** và **Vị trí (GPS)**, đồng thời đã cấp quyền truy cập cho ứng dụng trong phần Cài đặt hệ thống của điện thoại.
  - Đứng trong phạm vi **2 – 5 mét** quanh thiết bị và bảo đảm thiết bị đang bật nguồn.
  - Nếu có điện thoại khác đang kết nối BLE vào đúng thiết bị đó, thiết bị có thể tạm ẩn quảng bá BLE — hãy nhấn **Ngắt kết nối** trên điện thoại kia trước rồi quét lại.

- **Kết nối BLE được nhưng không đổi được Wi-Fi:**
  - Kiểm tra lại **Mật khẩu thiết bị** (mặc định `inut12345`; nếu đã từng đổi ở trang cấu hình thiết bị thì phải nhập mật khẩu mới).
  - Kiểm tra chính xác **Mật khẩu Wi-Fi**, chú ý chữ hoa/thường và khoảng trắng ở cuối câu.
  - Đảm bảo bộ phát Wi-Fi không bật giới hạn địa chỉ MAC và có tín hiệu ổn định tại vị trí đặt thiết bị.

- **Đã báo thành công nhưng chưa thấy địa chỉ IP hoặc chưa vào được mạng:**
  - Nhấn nút **Làm mới** (trên SECOHOME) hoặc nút đồng bộ trạng thái (trên App iNút) sau 5–10 giây để đọc lại địa chỉ IP được Router cấp qua DHCP.
  - Nếu IP vẫn trống, kiểm tra lại Router Wi-Fi xem dải DHCP còn trống hoặc có chặn truy cập Internet hay không.

- **Thiết bị chưa hiển thị hoặc chưa hỗ trợ cấu hình qua Bluetooth BLE:**
  - Thiết bị **iNut Smartcity** khi xuất xưởng từ **12/2026** sẽ được tích hợp sẵn; nếu thiết bị chưa có, vui lòng liên hệ **Công ty Cổ phần iNut (iNut JSC)** để được hỗ trợ cập nhật OTA và mua gói nâng cấp.
