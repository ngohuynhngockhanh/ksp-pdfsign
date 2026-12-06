# Đề Xuất Giải Pháp Kỹ Thuật & Kế Hoạch Triển Khai: Trung Tâm Phát Thanh AI Giao Thông Tỉnh Thanh Hóa

> **Hồ sơ đề xuất giải pháp kỹ thuật tổng thể, kiến trúc hệ thống, đánh giá độ khó, cây khung thời gian (WBS), định biên nhân sự và mô hình đầu tư** — Phục vụ triển khai thí điểm tại Phường Hạc Thành, các trục giao thông trọng điểm và lộ trình mở rộng toàn tỉnh 166 xã, phường.

| Hạng mục kiểm soát | Thông tin chi tiết |
| :--- | :--- |
| **Mã hồ sơ / Phiên bản** | `DXKT-TH-AIBC-2026-01` · Phiên bản `1.1` (Ngày `06/12/2026` — Cập nhật Chứng nhận Hợp quy 2026–2031 `PGC-ICT-T447-261030`) |
| **Đơn vị đề xuất giải pháp** | **Liên danh Công nghệ & Triển khai Địa phương:** Công ty CP Đầu tư và Phát triển Công nghệ INUT (MST `4401053694` — Doanh nghiệp KH&CN, chủ sở hữu công nghệ lõi AI, Truyền thanh thông minh & OEM phần cứng Made in Vietnam) phối hợp Công ty CP Đầu tư Phát triển Công nghệ Tân Thanh Phương (MST `2800817718` — Đối tác triển khai, sản xuất & vận hành trực tiếp tại Số 28 Cao Thắng, P. Hạc Thành, Thanh Hóa; đạt chuẩn `ISO/IEC 27001:2022` và đã được cấp GCN Hợp quy Phương thức 3 hiệu lực 2026–2031 `PGC-ICT-T447-261030`) |
| **Cơ quan tiếp nhận dự kiến** | Sở Khoa học và Công nghệ; Báo và Đài Phát thanh – Truyền hình Thanh Hóa; Công an tỉnh (CSGT); Sở Xây dựng tỉnh Thanh Hóa |
| **Cơ sở tham chiếu** | Đề xuất sơ bộ *Trung tâm Phát thanh AI giao thông – tỉnh Thanh Hóa* (ngày `27/11/2026`) và các quy chuẩn pháp lý hiện hành về truyền thanh cơ sở, báo chí, an toàn thông tin |
| **Phạm vi triển khai** | `GĐ 1A` (90 ngày — Lên sóng lõi giao thông) → `GĐ 1B` (90 ngày — Phản ánh 2 chiều) → `GĐ 2` (Mở rộng >2.200 cụm loa, thiên tai, du lịch, LED) → `GĐ 3` (Toàn tỉnh 166 xã/phường & nghe theo tuyến trên ô tô) |
| **Cam kết chủ quyền & bảo mật** | Xử lý dữ liệu và tổng hợp giọng nói AI hoàn toàn nội tỉnh (`On-Premise`); mạng lưới thiết bị biên `iNut P2P` vận hành độc quyền trên phần cứng chuyên dụng (không cài đặt trên máy tính/điện thoại người dùng) |

---

## Tóm tắt Điều hành (Executive Summary)

Tỉnh Thanh Hóa đang hội tụ đầy đủ ba trụ cột hiếm có để xây dựng **Trung tâm Phát thanh AI Giao thông** kiểu mẫu cấp tỉnh: **(1) Nền tảng Dữ liệu** từ Trung tâm Điều hành Thông minh IOC (vận hành từ `20/03/2026` với `16 phân hệ`) cùng hệ thống camera AI của Công an tỉnh và camera tích hợp theo QĐ 502; **(2) Hạ tầng Phát sóng & Kênh số rộng khắp** gồm sóng `FM 92,3 MHz`, mạng lưới `166/166 xã, phường` duy trì truyền thanh (`>17%` đã chuyển đổi IP với `>2.200 cụm loa thông minh`) và ứng dụng `App ThanhHoa` (`~105.000 lượt cài`); **(3) Cơ quan Báo chí hợp nhất** — Báo và Đài Phát thanh – Truyền hình Thanh Hóa — trực tiếp bảo đảm bản quyền phát sóng và hành lang pháp lý nội dung.

> **Lợi thế khác biệt của Liên danh INUT – Tân Thanh Phương:** Không phải đơn vị trình diễn AI lý thuyết từ xa, liên danh đã và đang vận hành thực chiến hệ sinh thái truyền thanh thông minh `iNut VNMAP` ngay tại địa bàn tỉnh Thanh Hóa — có trụ sở và nhà máy sản xuất đặt tại **Số 28 Cao Thắng, Phường Hạc Thành** (đúng địa bàn thí điểm trung tâm), trạm chuẩn đang hoạt động ổn định tại **Phường Quảng Phú (Đài 116)**, quy mô thương mại hơn `177 gói bản quyền quản trị truyền thanh`, gần `300 thiết bị điều khiển biên công nghiệp` chuẩn hóa dòng Rockchip ARM64, hoàn tất nghiệm thu `100% (16/16 trạm)` hệ thống giám sát hạ tầng viễn thông cho VNPT Thanh Hóa ngày `25/11/2026`, và đặc biệt **nhà máy Tân Thanh Phương tại P. Hạc Thành vừa được cấp Giấy chứng nhận Hợp quy 5 năm `PGC-ICT-T447-261030`** (`26/11/2026` – `25/11/2031`, Phương thức 3 theo `TT 14/2026/TT-BKHCN`, dấu hợp quy `CR / ICT-T447`) cho thiết bị thu phát vô tuyến `VNMAP ONE AI` xuất xứ Việt Nam đạt trọn bộ 5 quy chuẩn gồm chuẩn mới `QCVN 86:2025/BKHCN` *(đáp ứng trước hạn bắt buộc `01/01/2027`)* và `QCVN 117:2023/BTTTT`.

Trên cơ sở kiểm tra kỹ lưỡng hiện trạng công nghệ và yêu cầu nghiệp vụ, đề xuất này xác lập **năm cam kết kỹ thuật trọng tâm**:

1. **Minh bạch hiện trạng và khẳng định khả thi 100% khi bố trí đúng nguồn lực:** Đề xuất tách bạch rõ phần nền tảng đã sẵn sàng vận hành thực tế (`40%–55%` khối lượng tùy giai đoạn) với các phân hệ cần mở rộng hoặc phát triển mới (`45%–60%`), đồng thời cung cấp đầy đủ bảng đánh giá độ khó, cây khung thời gian (WBS) và định biên nhân sự chi tiết để bảo đảm làm chủ hoàn toàn mọi hạng mục.
2. **Chiến lược phân kỳ khử rủi ro (`GĐ 1A` + `GĐ 1B`):** Tách Giai đoạn 1 (3–6 tháng) thành `GĐ 1A (90 ngày)` tập trung đưa luồng phát thanh AI giao thông lên sóng `FM 92,3 MHz`, `App ThanhHoa` và `Zalo Mini App` đúng hạn, nối tiếp bởi `GĐ 1B (90 ngày)` hoàn thiện vòng lặp phản ánh 2 chiều của người dân (Mục 6.7) mà không làm chậm ngày lên sóng.
3. **Hai phương án chủ động cho AI Thị giác Giao thông & Camera:** Kết nối trực tiếp API sự kiện IOC và sự kiện AI sẵn có trên camera đa hãng (`Phương án A`); hoặc bổ sung cụm **Edge AI Server** chuyên dụng nối vào nền tảng thu nhận camera đa hãng sẵn có của iNut để tự phân tích ùn tắc, vận tốc, hàng chờ, xe dừng đỗ bất thường và ngập úng (`Phương án B`), giúp tỉnh không bao giờ bị lệ thuộc hay ách tắc tiến độ nếu phân hệ phân tích giao thông tại IOC chưa sẵn sàng đồng bộ.
4. **Tự chủ hoàn toàn giọng nói AI Tiếng Việt nội tỉnh (`On-Premise`):** Triển khai hệ thống `iNut Kokoro TTS` (14 giọng đọc tự nhiên, chi phí theo ký tự bằng `0 VNĐ`) ngay trong Trung tâm Dữ liệu của tỉnh, kết hợp **Tòa soạn duyệt tin `SLA ≤ 2 phút`**, **Bộ trộn phát sóng 24/7**, **Cầu phát phòng máy FM 92,3 MHz có công tắc ngắt vật lý** và **nhật ký kiểm toán chuỗi băm SHA-256**.
5. **Liên thông đa hãng loa IP & Phần cứng Made in Vietnam chống bão:** Phát triển **Cổng liên thông đa hãng loa IP** (hỗ trợ SIP/RTP, HTTP/MQTT và Hệ thống Thông tin Nguồn cấp tỉnh theo `TT 39/2020/TT-BTTTT` và `NĐ 49/2024/NĐ-CP`) để kết nối mượt mà `>2.200 cụm loa` hiện hữu, đồng thời đưa thiết bị biên công nghiệp **Made in Vietnam (`HS 8517.62`, `VVC > 50%`)** có lưu lịch tự chạy 48 giờ, đo dòng CT Ampe và kiểm chứng âm thanh FFT làm chuẩn mực cho lộ trình chuyển đổi `~83%` xã, phường còn lại.

Bảng dưới đây tóm tắt lộ trình 4 bước từ thí điểm lên sóng nhanh tới phủ sóng toàn tỉnh.

| Giai đoạn | Khung thời gian | Mức sẵn sàng | Đầu ra trọng tâm & Giá trị tạo ra |
| :--- | :--- | :--- | :--- |
| **`GĐ 1A` — Lõi Phát thanh AI** | `Tuần 1–12` (Tháng 1–3) | `40% sẵn có` · `30% mở rộng` · `30% mới` | Lên sóng chính thức 1 khung giờ `FM 92,3 MHz` + luồng 24/7 trên `App ThanhHoa` & `Zalo Mini App` + văn bản LED tại Phường Hạc Thành & các trục chính; `SLA ≤ 2 phút`; có tùy chọn `Edge AI Server`. |
| **`GĐ 1B` — Tương tác 2 chiều** | `Tuần 13–24` (Tháng 4–6) | `15% sẵn có` · `25% mở rộng` · `60% mới` | Hoàn thiện phản ánh ảnh/video/giọng nói từ người dân (giữ GPS gốc, gộp điểm, tách luồng vi phạm sang CSGT, phản hồi 4 trạng thái, mạng lưới Cộng tác viên giao thông). |
| **`GĐ 2` — Mở rộng & Liên thông** | `Tuần 25–36` (Tháng 7–9) | `55% sẵn có` · `30% mở rộng` · `15% mới` | Kết nối `>2.200 cụm loa IP` đa hãng qua Cổng liên thông (`TT 39/2020` & `NĐ 49/2024`); kích hoạt cảnh báo thiên tai theo địa bàn, du lịch Sầm Sơn/Hải Tiến và Bảng LED VMS nút giao. |
| **`GĐ 3` — Phủ sóng Toàn tỉnh** | `Từ Tháng 10+` (Theo năm) | `45% sẵn có` · `25% mở rộng` · `30% mới` | Nhân rộng toàn bộ `166 xã, phường` theo tiến độ chuyển đổi `~83%` xã sang loa IP chuẩn Made in Vietnam; bản tin chính quyền cơ sở; chế độ nghe theo tuyến đường trên ô tô. |

---

## Chương 1 — Phân tích Yêu cầu Đề xuất Thanh Hóa & Làm rõ 4 Điểm Kỹ thuật Trọng yếu

Chương này đối chiếu toàn bộ yêu cầu nghiệp vụ trong Đề xuất sơ bộ ngày `27/11/2026`, đồng thời chỉ ra sớm bốn điểm chưa thống nhất trong tài liệu gốc và ba bài toán kỹ thuật ẩn để các cơ quan liên ngành chốt ngay từ phiên khảo sát đầu tiên.

### 1.1. Ánh xạ Hiện trạng & Phạm vi Yêu cầu của Tỉnh Thanh Hóa

Mục tiêu xuyên suốt của tỉnh là hình thành một trung tâm điều phối trung gian duy nhất theo chuỗi giá trị `4 nguồn dữ liệu → 3 bước xử lý (AI biên tập → Duyệt tin → Giọng đọc & Điều phối) → 4 kênh phát sóng`, bảo đảm nguyên tắc phân vùng địa lý chính xác (loa xã nào chỉ phát cảnh báo thuộc địa bàn xã đó) và giữ vững vai trò kiểm duyệt nội dung của cơ quan báo chí có giấy phép.

| Nhóm hiện trạng / Yêu cầu | Thông số & Phạm vi cụ thể tại Thanh Hóa | Đơn vị chủ quản / Phối hợp |
| :--- | :--- | :--- |
| **Nền tảng Dữ liệu & Camera** | Trung tâm IOC vận hành từ `20/03/2026` (`16 phân hệ`); camera AI của Công an tỉnh và camera tích hợp theo `QĐ 502`; cảm biến mực nước, khí tượng thủy văn; dữ liệu công trình thi công, đèn tín hiệu. | Sở KH&CN; Công an tỉnh (CSGT); Sở Xây dựng; Ban chỉ huy PCTT |
| **Hạ tầng Phát sóng & Kênh số** | Sóng phát thanh `FM 92,3 MHz`, kênh `TTV` và ứng dụng của Báo & Đài PT-TH; `166/166 xã, phường` có truyền thanh (`>17%` dùng IP với `>2.200 cụm loa`); `App ThanhHoa` (`~105.000 lượt cài`) và Zalo OA. | Báo và Đài PT-TH; Sở KH&CN; UBND 166 xã, phường |
| **Địa bàn Thí điểm (GĐ 1)** | Trung tâm **Phường Hạc Thành** và các trục chính do Công an tỉnh & Sở Xây dựng lựa chọn (dự kiến: **Đại lộ Lê Lợi**, **Đại lộ Võ Nguyên Giáp**, **tuyến Thanh Hóa – Sầm Sơn**). | CA tỉnh; Sở Xây dựng; UBND P. Hạc Thành |
| **Chuẩn Dữ liệu API IOC** | Chuỗi JSON/API thống nhất gồm 9 trường: `mã sự kiện`, `loại`, `mức độ`, `tọa độ và tên đường`, `hướng`, `thời gian bắt đầu`, `dự kiến kết thúc`, `nguồn`, `trạng thái xác minh`. | Sở KH&CN (đầu mối API IOC) |
| **Yêu cầu Vận hành Lõi** | Bản tin dài `30–60 giây`, bố cục 5 phần, tối đa 3 sự kiện ưu tiên, có tuyến đường thay thế; không đọc biển số/danh tính cá nhân; độ trễ từ xác minh đến phát sóng trên ứng dụng `≤ 2 phút`; lưu 100% nhật ký duyệt tin. | Báo và Đài PT-TH; Đơn vị triển khai |

Bốn dòng bản tin mục tiêu của Trung tâm Phát thanh AI có chu kỳ phát sóng, kênh phân phối và cơ chế phê duyệt khác biệt rõ rệt, đòi hỏi nền tảng phần mềm hỗ trợ phân luồng quy tắc linh hoạt ngay từ kiến trúc lõi.

| Loại bản tin | Tần suất & Điều kiện kích hoạt | Kênh phân phối chính | Cơ chế kiểm duyệt bắt buộc |
| :--- | :--- | :--- | :--- |
| **1. Giao thông** (ùn tắc, tai nạn, phân luồng, tuyến thay thế) | Thí điểm: `6:15` & `16:15` trước xuất phát; `15 phút/lần` giờ cao điểm (`6:30–8:30`, `16:30–18:30`); `60 phút/lần` khung `6:00–22:00`; tin nóng chèn ngay bất kỳ lúc nào. | `FM 92,3 MHz` (1 khung thí điểm), `App ThanhHoa`, `Zalo Mini App`, Bảng LED | **Tự động có giám sát:** ùn tắc vừa/nặng, xe dừng `>10 phút`, thi công/đèn hỏng. **Bắt buộc duyệt tay:** tai nạn, ngập úng, cấm đường/phân luồng. |
| **2. Cảnh báo thiên tai** (mưa lớn, ngập lụt, sạt lở, bão, xả lũ) | Kích hoạt theo sự kiện từ Ban chỉ huy PCTT / KTTV / cảm biến mực nước; lặp lại theo chu kỳ cho tới khi có lệnh kết thúc. | Cụm loa IP đúng xã/phường ảnh hưởng, `FM 92,3 MHz`, `App ThanhHoa` | **Luôn bắt buộc duyệt thủ công** bởi người có thẩm quyền trước khi phát sóng. |
| **3. Thông tin chính quyền** (tiếp dân, TTHC, tiêm chủng, cắt điện/nước) | Phát định kỳ hằng ngày theo lịch truyền thanh cơ sở của từng địa phương (`GĐ 3`). | Cụm loa IP xã/phường tương ứng, `App ThanhHoa` | **Cán bộ UBND xã, phường duyệt** theo phân quyền địa bàn. |
| **4. Du lịch & Sự kiện** (mật độ khách, bãi đỗ xe, cảnh báo tắm biển) | Phát theo mùa vụ và dịp cao điểm lễ hội tại **Sầm Sơn**, **Hải Tiến** (`GĐ 2`). | Loa công cộng khu du lịch, Bảng LED, `App ThanhHoa` | **Tự động** với bản tin định kỳ; duyệt tay với cảnh báo an toàn đột xuất. |

Đối với **Mục 6.7 (Tương tác 2 chiều với người dân)**, đề xuất đặt mục tiêu rất tiến bộ: tiếp nhận ảnh, video tối đa `30 giây`, nút **"báo nhanh bằng giọng nói"** cho tài xế đang lái xe và video camera hành trình; tự động phân loại sự cố, đọc tọa độ/thời điểm, gộp điểm trùng lặp, lọc ảnh cũ/ảnh chỉnh sửa, ẩn danh khuôn mặt và biển số, tách riêng video vi phạm giao thông gửi CSGT (tuyệt đối không phát sóng), vận hành cơ chế "hỏi ngược" người dân gần hiện trường, phản hồi 4 trạng thái xử lý và xây dựng mạng lưới **Cộng tác viên giao thông**.

### 1.2. Đề xuất Chuẩn hóa 4 Điểm Chưa Thống nhất trong Hồ sơ Sơ bộ

Qua phân tích kỹ thuật toàn văn bản đề xuất `27/11/2026`, nhóm kỹ sư ghi nhận bốn điểm có độ vênh nội tại giữa các chương mục. Việc chủ động chuẩn hóa ngay trong thiết kế sẽ giúp các cơ quan tỉnh dễ dàng ban hành Quy chế phối hợp và tránh vướng mắc khi nghiệm thu.

| Điểm cần chuẩn hóa | Khác biệt trong tài liệu sơ bộ | Rủi ro vận hành / pháp lý | Giải pháp kỹ thuật đề xuất |
| :--- | :--- | :--- | :--- |
| **1. Quy tắc xác minh phản ánh người dân** | Mục đầu yêu cầu *"chỉ dùng sau khi cán bộ trực xác minh qua camera"*; Mục 6.7 lại cho phép *"tin cậy nếu có 2–3 phản ánh độc lập cùng điểm trong 10 phút"* không cần camera. | Nếu tự động phát tin tai nạn/ngập úng chỉ qua 2–3 tin báo mà không có camera sẽ tiềm ẩn rủi ro pháp lý báo chí và tin giả có chủ đích. | Áp dụng **Xác minh 2 tầng:** (a) Điểm mù camera + sự cố mức nhẹ/ùn tắc có `≥ 2–3` tài khoản định danh báo độc lập được hệ thống tự soạn bản nháp kèm cờ ưu tiên để biên tập viên duyệt nhanh 1 chạm; (b) Tai nạn, ngập sâu, cấm đường **bắt buộc** xác thực camera hoặc CSGT/Sở XD. |
| **2. Nhãn công bố `"bản tin tự động"`** | Nguyên tắc chung quy định mọi bản tin phải ghi rõ *"bản tin tự động"*, nhưng kịch bản mẫu và khuôn 5 phần lại lược bỏ chi tiết này. | Thiếu tính minh bạch về nội dung có sự hỗ trợ của AI theo chuẩn mực đạo đức báo chí và quy định quản lý thông tin số. | Chuẩn hóa cứng vào phần (1) Mở đầu kịch bản: *"Bản tin giao thông tự động lúc [giờ] phút, Báo và Đài PT-TH Thanh Hóa thực hiện..."* và gắn siêu dữ liệu nhận diện trong tệp lưu trữ. |
| **3. Tần suất bản tin giao thông** | Bảng tổng quan ghi `5–15 phút` (cao điểm) / `30–60 phút` (bình thường); cấu hình thí điểm lại chốt cố định `15 phút` / `60 phút`. | Nếu mã nguồn cố định chu kỳ sẽ gây khó khăn khi cần tăng tần suất `5 phút/lần` trong giờ tan tầm hoặc dịp lễ cao điểm Sầm Sơn. | Thiết kế bộ lập lịch tham số hóa động trên giao diện Tòa soạn: mặc định thí điểm `15 phút / 60 phút` + chèn khẩn cấp, cho phép biên tập viên đổi sang `5/10/30 phút` theo từng tuyến hoặc khung giờ. |
| **4. Thời điểm triển khai Bảng LED** | Sơ đồ lộ trình đặt Bảng LED ở `GĐ 2`, nhưng đặc tả tối thiểu `GĐ 1` đã yêu cầu xuất chuỗi văn bản rút gọn cho Bảng LED. | Gây lúng túng về phạm vi bàn giao khi nghiệm thu Giai đoạn 1 (có phải lắp đặt/kết nối phần cứng LED ngay hay chỉ xuất API). | **GĐ 1A** xây dựng hoàn chỉnh **API & chuỗi văn bản rút gọn cho Bảng LED** (chi phí biên thấp) kèm tùy chọn ghép nối `2–5` điểm LED mẫu tại P. Hạc Thành; **GĐ 2** nhân rộng kết nối toàn bộ hệ thống Bảng LED nút giao. |

### 1.3. Hóa giải 3 Bài toán Kỹ thuật Ẩn Ngay từ Khâu Thiết kế

Bên cạnh 4 điểm chuẩn hóa trên, kinh nghiệm vận hành thực tế trong lĩnh vực phát thanh và truyền thông số cho thấy có ba bài toán kỹ thuật không được nêu chi tiết trong đề xuất sơ bộ nhưng mang tính sống còn đối với thành công của dự án:

1. **Zalo OA chat không phát được luồng âm thanh liên tục và Zalo tự xóa EXIF ảnh:** Kênh chat Zalo OA chỉ phù hợp gửi tin nhắn văn bản, đường dẫn hoặc tệp âm thanh rời rạc, không hỗ trợ phát radio trực tuyến 24/7; đồng thời khi người dân gửi ảnh qua cửa sổ chat Zalo, hệ thống nén ảnh tự động xóa bỏ hoàn toàn tọa độ GPS và thời điểm chụp gốc (EXIF), làm vô hiệu cơ chế lọc ảnh cũ/sai vị trí. **Giải pháp:** Triển khai **Zalo Mini App** song hành với **App ThanhHoa**, tích hợp trình phát audio trực tuyến (HLS/Icecast player) và mô-đun chụp ảnh/quay phim trực tiếp trong ứng dụng để ghi nhận tọa độ GPS + dấu thời gian ngay tại thiết bị trước khi tải lên (khóa ảnh lấy từ thư viện đối với luồng xác minh nhanh).
2. **Xử lý khoảng trống giữa các bản tin 30–60 giây trên "luồng âm thanh liên tục":** Bản tin giao thông chỉ dài `30–60 giây` và lặp lại mỗi `15–60 phút`, do đó một luồng âm thanh liên tục 24/7 không thể để im lặng giữa hai bản tin. **Giải pháp:** Đầu tư **Bộ trộn phát sóng 24/7 (Continuous Playout Mixer)** tiếp sóng chương trình gốc `FM 92,3 MHz` (hoặc kho nhạc nền có bản quyền), tự động hạ âm lượng nền (`ducking`), chèn nhạc hiệu (`jingle`) và phát đè bản tin AI giao thông đúng giây, sau đó trả lại luồng nền êm mượt.
3. **Khử rủi ro tiến độ bằng tách đôi `GĐ 1A` và `GĐ 1B`:** Mục 6.7 chứa nhiều bài toán AI và tích hợp ứng dụng có độ phức tạp cao (nhận dạng giọng nói ven đường có tiếng còi xe theo âm sắc Thanh Hóa, che mờ khuôn mặt/biển số trên video, phân luồng vi phạm CSGT, cơ chế hỏi ngược tiết kiệm pin). Nếu dồn chung vào 90 ngày đầu sẽ đe dọa trực tiếp mục tiêu lên sóng. Việc tách **`GĐ 1A` (Tháng 1–3: Lên sóng lõi giao thông)** và **`GĐ 1B` (Tháng 4–6: Tương tác 2 chiều người dân)** bảo đảm tỉnh có kết quả thực tế nghe được trên `FM 92,3 MHz` và `App ThanhHoa` ngay sau 90 ngày đầu tiên.

---

## Chương 2 — Năng lực Sẵn có & Nền tảng Thực chiến của Hệ sinh thái iNut

Điểm mạnh cốt lõi của đề xuất này nằm ở chỗ phần lớn hạ tầng kỹ thuật xương sống — từ phần mềm quản trị truyền thanh cơ sở, thiết bị điều khiển biên công nghiệp chống bão, giọng đọc AI tiếng Việt tự chủ cho đến nền tảng quản lý camera đa hãng và mạng truyền dẫn bảo mật — đều đã được INUT xây dựng, kiểm chứng thực chiến và có dấu ấn triển khai trực tiếp trên địa bàn tỉnh Thanh Hóa.

### 2.1. Dấu ấn Thực chiến & Hiện diện Ngay tại Tỉnh Thanh Hóa

Thay vì tiếp cận Thanh Hóa như một thị trường mới hoàn toàn, Liên danh INUT – Tân Thanh Phương đã tích lũy nền tảng vận hành thực tế nhiều năm tại địa phương:

- **Hiện diện trực tiếp ngay tại Phường Hạc Thành (địa bàn thí điểm trung tâm):** Đối tác triển khai chiến lược của INUT tại địa phương là **Công ty CP Đầu tư Phát triển Công nghệ Tân Thanh Phương** có trụ sở điều hành, kho kỹ thuật và xưởng lắp ráp đặt tại **Số 28 Cao Thắng, Phường Hạc Thành, Tỉnh Thanh Hóa** — cho phép đội kỹ sư hiện trường phản ứng nhanh tính bằng phút đối với phòng máy Báo & Đài PT-TH, Trung tâm IOC và các tuyến đường thí điểm.
- **Nền tảng truyền thanh thông minh đang vận hành thực tế tại địa bàn tỉnh:** Hệ thống quản trị truyền thanh **iNut VNMAP** và thiết bị thu phát `VNMAP-AUDIO-IP4G` đã được triển khai thực tế tại Thanh Hóa với **trạm chuẩn vận hành ổn định tại Phường Quảng Phú (Đài 116)**, lô sản xuất thiết bị tại Phường Hạc Thành cùng quy mô cung cấp đã chứng thực bằng chứng từ thương mại gồm **hơn 177 gói bản quyền phần mềm quản trị truyền thanh `iNut Manager Prime`** và **gần 300 thiết bị điều khiển biên công nghiệp** nền tảng Rockchip ARM64 tích hợp mạch đóng cắt công suất chuyên dụng.
- **Kinh nghiệm triển khai hạ tầng diện rộng trên địa bàn Thanh Hóa:** Ngày `25/11/2026`, công nghệ giám sát biên của INUT cùng đối tác kỹ thuật địa phương đã hoàn thành nghiệm thu **100% (16/16 trạm)** hệ thống giám sát hạ tầng viễn thông kết nối trực tiếp vào hệ thống quản trị mạng (NMS) của **VNPT Thanh Hóa**, chứng minh năng lực cấu hình, vận hành từ xa và lưu đệm chống mất dữ liệu ngay cả khi mất kết nối mạng diện rộng.
- **Tiền lệ tích hợp truyền thanh – Bảng điện tử Smart LED:** INUT đã cung cấp và đưa vào sử dụng thực tế thiết bị **Bộ chuyển tiếp tín hiệu nguồn Phát thanh – Truyền hình sang Smart LED**, tạo tiền đề kỹ thuật trực tiếp cho hạng mục hiển thị cảnh báo giao thông lên Bảng LED nút giao.
- **Nền tảng pháp lý Doanh nghiệp Khoa học & Công nghệ:** INUT JSC được cấp **Giấy chứng nhận Doanh nghiệp KH&CN số `03/DNKHCN`** (từ năm 2019), với danh mục sản phẩm nghiên cứu khoa học đã đăng ký gồm **`iNut Transportation`**, **`iNut Smart Cities`**, **`iNut Manager Prime`** và hồ sơ chứng minh xuất xứ hàng hóa **Made in Vietnam** (`HS 8517.62`, tỷ lệ giá trị gia tăng trong nước `VVC > 50%`).
- **Minh chứng năng lực sản xuất & Hợp quy thực tế 2026–2031 ngay tại Phường Hạc Thành:** Ngày `26/11/2026`, Tổ chức Chứng nhận **Phúc Gia** (`VICAS 123 - PRO`) đã ban hành Quyết định `26112601/QĐ-PGL` cấp **Giấy chứng nhận Hợp quy số `PGC-ICT-T447-261030`** (hiệu lực 5 năm đến `25/11/2031`, Phương thức 3 theo **`TT 14/2026/TT-BKHCN`**, dấu hợp quy **`CR / ICT-T447`**, tra cứu QR trực tuyến tại `https://tracuu.phucgia.com.vn/pgc-ict-t447-261030.html`) cho thiết bị thu phát vô tuyến **`VNMAP ONE AI`** (nhãn hiệu **`VNMAP®.AI`**, xuất xứ **Việt Nam**) do Tân Thanh Phương sản xuất trực tiếp tại **Số 28 Cao Thắng, P. Hạc Thành, tỉnh Thanh Hóa**. Thiết bị đã vượt qua trọn bộ **05 quy chuẩn kỹ thuật quốc gia** gồm: **`QCVN 54:2020/BTTTT`**, **`QCVN 65:2021/BTTTT`**, **`QCVN 112:2017/BTTTT`**, **`QCVN 86:2025/BKHCN`** *(đáp ứng trước hạn bắt buộc `01/01/2027`)* và **`QCVN 117:2023/BTTTT`** (4G LTE 6 băng tần 1/3/5/8/40/41, đạt `292/292` bài đo). Kết quả này chứng minh năng lực thực tế của nhà máy Tân Thanh Phương tại P. Hạc Thành đã vượt qua đánh giá Phương thức 3 và làm chủ hoàn toàn quy trình đo kiểm nền tảng 4G LTE/Wi-Fi 2 băng tần theo chuẩn mới; riêng các mã thiết bị cụm loa chuyên dụng (`VNMAP-AUDIO-IP4G`) sẽ kế thừa cùng nền tảng và nhà máy để hoàn tất chứng nhận/công bố hợp quy (`CNHQ/CBHQ`) riêng theo đúng mã sản phẩm ở Giai đoạn 2.

### 2.2. Sáu Trụ cột Công nghệ Lõi Sẵn sàng Kế thừa

Bảng sau tổng hợp sáu trụ cột công nghệ đã trưởng thành trong hệ sinh thái iNut và vai trò trực tiếp của từng trụ cột trong kiến trúc Trung tâm Phát thanh AI Giao thông Thanh Hóa.

| Trụ cột công nghệ lõi | Năng lực đã kiểm chứng ở môi trường thực tế | Vai trò trực tiếp trong dự án Thanh Hóa |
| :--- | :--- | :--- |
| **1. Nền tảng Quản trị Truyền thanh iNut VNMAP** | Bản đồ GIS theo cụm loa (trạng thái trực tuyến, đang phát, cảnh báo, bấm nghe kiểm tra ngay trên bản đồ); phân quyền hành chính `Tỉnh → Xã/Phường → Cụm → Thiết bị`; quản lý lịch phát, luồng duyệt danh sách phát, nhật ký chứng minh phát sóng (`Proof-of-Play`) và `10 công cụ AI` chuẩn mở có khóa xác nhận khi phát khẩn cấp. | Làm xương sống quản trị địa bàn 166 xã/phường, bản đồ điều hành cụm loa – điểm nóng giao thông và nền tảng gắn mở rộng Cổng liên thông đa hãng loa IP (`GĐ 2–3`). |
| **2. Thiết bị Biên Công nghiệp Made in Vietnam (iNut Smartcity / VNMAP-AUDIO-IP4G)** | Kiến trúc ARM64 công nghiệp (`HS 8517.62`, `VVC > 50%`), DAC âm thanh `24-bit`, LAN + Wi-Fi + `4G LTE Cat.1bis`; **lưu lịch tự chạy ngoại tuyến 48 giờ**; **ghi âm chứng minh phát 24/7**; **đo dòng CT Ampe** phát hiện cháy amply/đứt dây loa; **kiểm chứng âm thanh thực tế trên loa bằng phân tích phổ FFT**; chống sét `6 kV / 10 kA` (IEC 61000-4-5), nguồn `9–36 VDC`, tự phục hồi sau mất điện. | Làm hạt nhân cho Cầu phát phòng máy FM, Bộ chuyển tiếp Smart LED và cụm loa mẫu chống bão tại P. Hạc Thành (`GĐ 1A`); kế thừa nền tảng 4G LTE/Wi-Fi và nhà máy đã đạt Phương thức 3 (`PGC-ICT-T447-261030`) để hoàn tất CNHQ/CBHQ riêng cho mã cụm loa trước khi nhân rộng `~83%` xã (`GĐ 2–3`). |
| **3. AI Giọng nói Tự chủ iNut Kokoro TTS & iNut ASR** | **14 giọng đọc tiếng Việt tự nhiên** (6 nữ, 8 nam), tốc độ tổng hợp `1–3 giây`, chuẩn hóa âm lượng phát sóng tích hợp, vận hành `On-Premise` với **0 đồng chi phí ký tự**. Đi kèm động cơ nhận dạng giọng nói tiếng Việt (`ASR` có lọc khoảng lặng VAD, từ điển hành chính) và bộ định tuyến AI đa mô hình có lớp chống ảo giác số liệu. | Tổng hợp giọng đọc bản tin giao thông tức thời ngay trong Trung tâm Dữ liệu Sở KH&CN (`GĐ 1A`); xử lý tính năng báo nhanh bằng giọng nói trên đường (`GĐ 1B`). |
| **4. Nền tảng Thu nhận & Quản lý Camera Đa hãng (iNut Camera Hub & Edge NVR)** | Quản trị tập trung đa hãng camera phổ biến (**RaySharp, Dahua/KBVision, Hikvision, Tiandy, TVT…**); đã hỗ trợ sẵn sự kiện AI trên camera RaySharp; truyền luồng độ trễ thấp (`WebRTC` / `CMAF-HLS` chuẩn iOS/Web); lưu đoạn clip bằng chứng siêu nhẹ (`~13 MB RAM` tại biên) và giám sát sức khỏe luồng camera 24/7. | Đưa hình ảnh trực tiếp & ảnh chụp đối chứng vào Tòa soạn duyệt tin (`GĐ 1A`); làm tầng thu nhận luồng đầu vào cho sự kiện AI camera (`PA A`) hoặc Cụm Edge AI Server (`PA B`). |
| **5. Mạng lưới Bảo mật Phần cứng iNut P2P Hardware Mesh** | Đường hầm đảo ngược mã hóa (`STCP/SUDP`, `mTLS/HMAC-SHA256`) hoạt động xuyên NAT/4G không cần IP tĩnh và không mở cổng tường lửa ngoài; chịu tải kiểm chứng **5.000 thiết bị / 18.000 kênh truyền**; nhật ký kiểm toán chuỗi băm **SHA-256**. | Kết nối an toàn các thiết bị phần cứng biên (cầu FM, bộ điều khiển LED, cụm loa IP, trạm camera biên) về Trung tâm Dữ liệu tỉnh. **Tuyệt đối chỉ chạy trên thiết bị phần cứng iNut.** |
| **6. Nền tảng Quản trị Màn hình & Đồ họa (iNut Signage & AppHub)** | Quản trị tập trung thiết bị hiển thị công cộng, cập nhật cấu hình/ứng dụng có chữ ký số (`OTA`), tự động kết xuất bảng tin đồ họa/video kèm giọng đọc AI cho kênh số và màn hình công cộng. | Hỗ trợ kết nối màn hình LED nút giao, bảng điện tử bến xe, khu du lịch Sầm Sơn/Hải Tiến (`GĐ 2`) và thông tin công cộng tại UBND xã/phường (`GĐ 3`). |

---

## Chương 3 — Kiến trúc Tổng thể Hệ thống Trung tâm Phát thanh AI Giao thông

Kiến trúc tổng thể được thiết kế theo mô hình **5 tầng tách rời có khả năng dự phòng cao (High Availability)**, vận hành hoàn toàn trên hạ tầng nội tỉnh do Sở Khoa học và Công nghệ quản lý, bảo đảm vừa đáp ứng chuẩn mực khắt khe của một cơ quan báo chí phát thanh (`Báo & Đài PT-TH`), vừa sẵn sàng mở rộng kết nối toàn tỉnh `166 xã, phường`.

### 3.1. Sơ đồ Luồng Dữ liệu & Kiến trúc 5 Tầng

Sơ đồ cây dưới đây mô tả luồng dữ liệu khép kín từ nguồn sự kiện đầu vào qua lõi AI biên tập, kiểm duyệt tòa soạn đến bốn kênh phát sóng đồng bộ và chuỗi nhật ký kiểm toán.

```text
KIẾN TRÚC 5 TẦNG — TRUNG TÂM PHÁT THANH AI THANH HÓA

[TẦNG 1] THU NHẬN DỮ LIỆU & THỊ GIÁC GIAO THÔNG
  |-- Lớp 1A (PA A): API IOC (9 trường) + Camera AI sẵn có
  |     (RaySharp / Dahua / Hikvision qua iNut Camera Hub)
  |-- Lớp 1B (PA B): Cụm Edge AI Server (Tùy chọn GPU/NPU)
  |     Phân tích ùn tắc, vận tốc, hàng chờ, xe dừng, ngập
  |-- Lớp 1C: Nhập tay CSGT/Sở XD + KTTV + Cảm biến nước
  |     + Ma trận Tuyến thay thế phê duyệt cứng
  '-- Lớp 1D (1B): Phản ánh 2 chiều App ThanhHoa / Zalo Mini
        (Giữ GPS gốc, gộp điểm, tách luồng vi phạm CSGT)
          |
          v
[TẦNG 2] LÕI AI BIÊN TẬP, TỪ ĐIỂN THANH HÓA & KOKORO TTS
  |-- Gộp sự kiện & xếp hạng tối đa 3 điểm nóng ưu tiên
  |-- AI soạn kịch bản 30–60s (5 phần, nhãn "tự động")
  |-- Cổng chống ảo giác (đối chiếu cứng số liệu/tên đường)
  |-- Từ điển địa danh Thanh Hóa + Chuỗi văn bản LED ngắn
  '-- iNut Kokoro TTS On-Premise (0 VNĐ/ký tự, EBU R128)
          |
          v
[TẦNG 3] TÒA SOẠN AI DUYỆT TIN <= 2 PHÚT & LÁ CHẮN PHÁP LÝ
  |-- Cockpit 1 chạm: Bản thảo + Ảnh camera + Nghe thử TTS
  |-- Khóa duyệt cứng: Tai nạn, ngập sâu, cấm đường, bão lũ
  |-- Tự động hết hạn tin cũ (Auto-Expiry)
  '-- Chuỗi kiểm toán bất biến SHA-256 (Dữ liệu -> Âm thanh)
          |
          v
[TẦNG 4] BỘ TRỘN PHÁT SÓNG 24/7 & ĐA KÊNH SỐ
  |-- Mixer 24/7: Nền FM 92,3/Nhạc + Ducking + Jingle + Tin
  |-- Cầu phát FM 92,3 MHz (-23 LUFS, DAC 24b, Kill-Switch)
  |-- Luồng số liên tục (-16 LUFS): App ThanhHoa & Zalo Mini
  '-- API văn bản rút gọn & đồ họa: Bảng LED VMS nút giao
          |
          v
[TẦNG 5] CỔNG LIÊN THÔNG ĐA HÃNG LOA IP & MẠNG PHẦN CỨNG
  |-- Multi-Vendor Gateway: VNMAP + SIP/RTP + HTTP/MQTT
  |-- Liên thông Hệ thống Thông tin Nguồn (TT 39 & NĐ 49)
  '-- Mạng bảo mật iNut P2P (CHỈ CÀI TRÊN PHẦN CỨNG iNut)
```

Bảng tổng hợp dưới đây phân định rõ vị trí triển khai và chuẩn giao tiếp giữa năm tầng kiến trúc nhằm phục vụ công tác thẩm định hạ tầng và an toàn thông tin.

| Tầng kiến trúc | Thành phần cốt lõi | Chuẩn kết nối / Giao thức | Vị trí triển khai |
| :--- | :--- | :--- | :--- |
| **Tầng 1 — Thu nhận & Thị giác** | Bộ nối IOC API, `iNut Camera Hub`, bộ thu sự kiện AI camera, `Edge AI Server` (tùy chọn), Cổng nhập CSGT/Sở XD | REST/JSON (TLS 1.3), RTSP/ISAPI/DVRIP, MQTT/SSE nội bộ | Trung tâm Dữ liệu Sở KH&CN & cụm nút giao (nếu dùng Edge AI) |
| **Tầng 2 — Lõi AI & Giọng nói** | Bộ chuẩn hóa sự kiện, LLM biên tập nội tỉnh, Cổng chống ảo giác, Từ điển Thanh Hóa, `iNut Kokoro TTS`, `iNut ASR` | API nội bộ tốc độ cao, hàng đợi bất đồng bộ, chuẩn âm lượng `EBU R128` | Cụm máy chủ AI/GPU `On-Premise` tại Sở KH&CN |
| **Tầng 3 — Tòa soạn & Kiểm toán** | Giao diện duyệt tin 1 chạm, trình xem camera độ trễ thấp, bộ khóa phân tầng pháp lý, sổ cái băm `SHA-256` | HTTPS (Web SPA), WebRTC/CMAF-HLS, xác thực `2FA/SSO` | Máy chủ lõi Sở KH&CN; truy cập qua trình duyệt tại Báo & Đài PT-TH / IOC |
| **Tầng 4 — Trộn sóng 24/7 & Kênh số** | Bộ trộn Playout liên tục, Thiết bị Cầu phát FM 92,3 MHz, máy chủ luồng HLS/Icecast, API Bảng LED | Balanced XLR / AoIP / Watch-folder; CMAF-HLS; API JSON | Máy chủ lõi Sở KH&CN + Phòng máy FM Báo & Đài PT-TH + Điểm LED |
| **Tầng 5 — Liên thông Loa IP & Biên** | Cổng liên thông đa hãng (`VNMAP`, `SIP/RTP`, `TT 39/NĐ 49`), `iNut P2P Hub` nội tỉnh, thiết bị loa chống bão | `SIP/RTP`, `HTTP/MQTT`, `iNut P2P` (`STCP/SUDP` trên phần cứng) | Máy chủ lõi Sở KH&CN ↔ Hạ tầng truyền thanh 166 xã, phường |

### 3.2. Đặc tả Chuyên sâu Từng Tầng Kiến trúc

#### Tầng 1 — Thu nhận Dữ liệu Đa nguồn & Hai Phương án AI Thị giác Giao thông

Để hóa giải rủi ro phụ thuộc hoàn toàn vào tiến độ hoàn thiện phân tích giao thông thời gian thực tại IOC, Tầng 1 được thiết kế theo cấu trúc mở hỗ trợ song song hai phương án đầu tư:

- **Phương án A — Tích hợp API IOC & Khai thác Sự kiện Camera AI có sẵn (Tối ưu chi phí, nhanh lên sóng):**
  1. Thu nhận định kỳ `1–5 phút/chu kỳ` và theo sự kiện tức thời từ API của IOC Thanh Hóa (đầy đủ 9 trường theo đặc tả) cùng kênh nhập liệu nhanh dành cho trực ban CSGT và Sở Xây dựng.
  2. Kế thừa trực tiếp nền tảng `iNut Camera Hub` để kết nối hệ thống camera hiện có (Công an tỉnh, QĐ 502): khai thác sẵn bộ thu sự kiện AI của dòng RaySharp và phát triển bổ sung bộ điều hợp thu nhận sự kiện thông minh (`IVS / ISAPI`) từ các camera AI Dahua và Hikvision sẵn có ngoài hiện trường mà chưa cần đầu tư máy chủ GPU xử lý thị giác riêng.
- **Phương án B — Bổ sung Cụm Edge AI Server Phân tích Thị giác Giao thông (Chủ động hoàn toàn 100%):**
  1. Minh bạch năng lực hiện tại: hệ sinh thái iNut chưa đóng gói sẵn sản phẩm thị giác giao thông YOLO/RKNN thương mại, nhưng đã sở hữu hoàn chỉnh nền tảng thu nhận, giải mã và quản trị luồng camera đa hãng (`iNut Camera Hub` + `Edge NVR`) làm tầng đệm ổn định.
  2. Khi tỉnh có nhu cầu nâng cấp các tuyến đường đang lắp camera thường (chưa có AI trên thân máy) hoặc cần chủ động đo lường lưu lượng độc lập, Liên danh sẽ phát triển và triển khai **Cụm Edge AI Server** (máy chủ GPU/NPU đặt tại Trung tâm Dữ liệu hoặc tủ kỹ thuật nút giao trọng điểm), đấu nối thẳng vào luồng video chuẩn hóa từ `iNut Camera Hub`.
  3. Hệ thống thị giác trên Edge AI Server thực hiện phát hiện và bám vết phương tiện đa lớp (ô tô con, xe tải, xe khách, xe máy) theo vùng quan sát (`ROI`) từng chiều đường để xuất tự động: **mật độ phương tiện**, **vận tốc trung bình ước lượng**, **chiều dài hàng chờ tại nút giao**, **cảnh báo xe dừng đỗ bất thường quá 10 phút**, **phương tiện đi ngược chiều** và **nhận diện ngập úng mặt đường** — đồng thời đóng gói chuẩn 9 trường sự kiện y hệt API IOC kèm ảnh chụp hiện trường để chuyển thẳng sang Tầng 2.
- **Ma trận Tuyến đường Thay thế Phê duyệt cứng (Chống AI tự bịa lộ trình):** Đối với yêu cầu gợi ý *"hướng đi thay thế"* và *"1–2 tuyến thông thoáng"*, hệ thống không cho phép mô hình ngôn ngữ tự suy đoán đường vòng. Thay vào đó, Liên danh xây dựng **Bảng định tuyến thay thế theo từng đoạn/nút giao** (ví dụ: Đại lộ Lê Lợi, Đại lộ Võ Nguyên Giáp, tuyến Thanh Hóa – Sầm Sơn) do CSGT và Sở Xây dựng phê duyệt trước, kết hợp trạng thái thông thoáng thực tế từ IOC/Edge AI để AI lựa chọn chính xác tuyến thay thế an toàn.

#### Tầng 2 — Lõi AI Biên tập Chống Ảo giác, Từ điển Thanh Hóa & Giọng nói `iNut Kokoro TTS`

Tầng 2 chuyển hóa dữ liệu sự kiện thô thành kịch bản phát thanh chuẩn báo chí và tệp âm thanh hoàn chỉnh trong vòng `5–10 giây`:

- **Quy trình biên tập 5 phần chuẩn hóa (`30–60 giây`):** Hệ thống tự động gộp các sự kiện trùng vị trí, xếp hạng chọn tối đa **3 điểm nóng nghiêm trọng nhất**, sinh kịch bản đúng 5 phần: *(1) Câu mở đầu chuẩn mực có nhãn `"Bản tin giao thông tự động"` kèm mốc giờ*; *(2) Tối đa 3 sự kiện nóng nêu rõ tên đường, hướng di chuyển, địa điểm dễ nhận biết và nguyên nhân đã xác minh*; *(3) Hướng đi thay thế từ bảng phê duyệt cứng*; *(4) 1–2 tuyến chính đang thông thoáng*; *(5) Câu kết báo giờ bản tin tiếp theo*. Đồng thời, cùng một sự kiện sẽ tự động sinh **chuỗi văn bản rút gọn** phục vụ hiển thị Bảng LED.
- **Cổng kiểm định chống ảo giác (Deterministic Guardrail):** Mọi kịch bản do LLM tạo ra đều phải đi qua lớp kiểm tra tự động đối chiếu cứng tên đường, hướng tuyến, số liệu thời gian với bản ghi sự kiện gốc; lọc triệt để biển số xe, họ tên cá nhân, ngôn từ không phù hợp quy chuẩn báo chí. Nếu phát hiện sai lệch hoặc quá thời gian phản hồi, hệ thống tự động sử dụng **khuôn mẫu bản tin quy chuẩn (Template Fallback)** để bảo đảm không bao giờ sai sự thật và không bao giờ gián đoạn lịch phát.
- **Bộ từ điển địa danh & viết tắt Thanh Hóa:** Quản trị tập trung danh mục tên đường, phường, xã, cầu, ngã tư và cụm viết tắt chuyên ngành (`QL1A` → *"Quốc lộ Một A"*, `CSGT` → *"Cảnh sát giao thông"*, `TNGT` → *"Tai nạn giao thông"*, `km/h` → *"ki-lô-mét trên giờ"*, `P. Hạc Thành`, `P. Quảng Phú`, `Cầu Nguyệt Viên`, `Ngã tư Phú Sơn`…) giúp giọng đọc tự nhiên, đúng ngữ điệu địa phương.
- **Tổng hợp giọng nói `iNut Kokoro TTS` On-Premise:** Triển khai hoàn toàn bên trong Trung tâm Dữ liệu Sở KH&CN với cụm đa tiến trình xử lý song song, tích hợp bộ điều hợp hàng đợi bất đồng bộ vào CMS truyền thanh, cho phép biên tập viên chọn giọng đọc nam/nữ và điều chỉnh tốc độ đọc. Âm thanh đầu ra được xử lý chuẩn hóa độ ồn phát sóng **EBU R128 / ITU-R BS.1770**: mức **`-23 LUFS`** (True Peak `≤ -1 dBTP`) cho đường truyền phòng máy FM và **`-16 LUFS`** cho luồng phát số trên ứng dụng di động.

#### Tầng 3 — Tòa soạn AI Duyệt tin `SLA ≤ 2 phút` & Lá chắn Pháp lý Báo chí

Để một biên tập viên trực ban có thể giám sát đồng thời nhiều tuyến và giữ vững cam kết **độ trễ từ xác minh đến phát sóng `≤ 2 phút`** ngay cả trong giờ cao điểm hay mưa bão, Tầng 3 tập trung tối ưu trải nghiệm thao tác và kiểm soát pháp lý:

- **Cockpit Duyệt tin 1 chạm:** Mỗi bản tin chờ duyệt hiển thị gọn trên một màn hình duy nhất gồm: mức độ ưu tiên, đồng hồ đếm ngược SLA (`120 giây`), văn bản kịch bản cho phép sửa trực tiếp từng từ, **khung ảnh chụp tức thời & luồng xem nhanh camera gần nhất** từ `iNut Camera Hub`, và **thanh nghe thử tệp giọng đọc Kokoro TTS đã tổng hợp sẵn** (chỉ tổng hợp lại phần câu bị sửa nếu biên tập viên chỉnh chữ).
- **Cơ chế phân tầng phê duyệt và tự động hết hạn (`Auto-Expiry`):**
  - *Luồng tự động có cửa sổ chặn (Veto Window):* Áp dụng cho ùn tắc vừa/nặng đã xác thực từ IOC hoặc thông báo thi công/đèn hỏng từ Sở Xây dựng; biên tập viên nhìn thấy thông báo đếm ngược (ví dụ `20–30 giây`) để nhấn chặn nếu cần, hết giờ hệ thống tự chuyển phát.
  - *Luồng khóa duyệt cứng (Mandatory Human Gate):* Áp dụng bắt buộc cho **tai nạn giao thông**, **ngập úng**, **cấm đường/phân luồng**, **toàn bộ bản tin cảnh báo thiên tai** và **bản tin chính quyền cơ sở**. Hệ thống khóa ở cấp mã nguồn và cơ sở dữ liệu: tuyệt đối không thể đưa lên sóng nếu thiếu chữ ký thao tác xác nhận của tài khoản có thẩm quyền.
  - *Tự động hủy bản tin quá hạn:* Mọi bản tin giao thông chờ duyệt quá ngưỡng thời gian cấu hình (ví dụ `10 phút` với tin nóng) tự động chuyển trạng thái hết hiệu lực để tránh phát thông tin lỗi thời.
- **Chuỗi Nhật ký Kiểm toán Bất biến `SHA-256`:** Mọi bản tin đã phát sóng được đóng gói thành một bản ghi kiểm toán liên kết chuỗi băm mật mã gồm: `Dữ liệu sự kiện nguồn + Ảnh camera đối chứng + Phiên bản chỉnh sửa văn bản + Tài khoản & dấu thời gian người duyệt + Tệp âm thanh thực tế đã phát sóng`, lưu trữ dài hạn phục vụ hậu kiểm báo chí và thanh tra an toàn thông tin.

#### Tầng 4 — Bộ trộn Phát sóng 24/7, Cầu phát FM 92,3 MHz & Đa kênh số

Đây là lớp kỹ thuật phát thanh chuyên nghiệp giúp hệ thống vận hành mượt mà như một kênh phát thanh giao thông thực thụ:

- **Bộ trộn Phát sóng Trung tâm 24/7 (Continuous Playout Mixer):** Xây dựng chuyên biệt trên lõi xử lý âm thanh thời gian thực (kiến trúc Liquidsoap / dịch vụ trộn âm thanh độ ổn định cao):
  1. Duy trì luồng nền liên tục 24/7 (tiếp sóng hợp pháp chương trình `FM 92,3 MHz` của Báo & Đài PT-TH hoặc nguồn nhạc nền không bản quyền theo khung giờ Đài quy định).
  2. Tự động nhận tín hiệu phát bản tin định kỳ (`15/60 phút`) hoặc chèn tin nóng khẩn cấp (`Breaking Cut-in`), thực hiện hạ âm lượng nền mượt mà (`ducking`), phát nhạc hiệu mở bản tin (`intro jingle`), phát giọng đọc AI, phát nhạc hiệu kết (`outro jingle`) rồi nâng lại âm lượng nền.
  3. Cơ chế tự bảo vệ chống mất sóng (`Silence Detector`): tự động chuyển về nguồn dự phòng nếu bất kỳ thành phần sinh âm thanh nào gặp sự cố.
- **Cầu phát Phòng máy FM 92,3 MHz (FM Studio Playout Bridge):** Bố trí `02 bộ` (Chính + Dự phòng nóng) thiết bị phần cứng công nghiệp `Made in Vietnam` tại phòng kỹ thuật Báo & Đài PT-TH, trang bị bộ giải mã âm thanh 24-bit cân bằng (kết nối trực tiếp cổng `XLR` / `AoIP` vào bàn trộn phòng máy hoặc đồng bộ tự động qua thư mục phát `Watch-folder` của phần mềm phát sóng hiện hữu). Điểm bắt buộc về an toàn phát sóng là **công tắc ngắt/chuyển mạch vật lý (`Physical Kill-Switch`)** cho phép kỹ sư trực phòng máy lập tức cách ly tín hiệu AI và trả về sóng phát thanh truyền thống trong chưa đầy 1 giây khi có sự cố đột xuất.
- **Luồng Số Liên tục cho App ThanhHoa & Zalo Mini App:** Xuất luồng `CMAF-HLS / Icecast` (chuẩn `-16 LUFS`, hỗ trợ thích ứng băng thông 4G/5G và bộ đệm chống đứt quãng) nhúng trực tiếp vào **App ThanhHoa** và **Zalo Mini App**, đồng thời gửi thông báo đẩy (Push / ZNS) kèm nút nghe nhanh khi có cảnh báo nghiêm trọng.

#### Tầng 5 — Cổng Liên thông Đa hãng Loa IP & Mạng lưới Thiết bị Biên Bảo mật

- **Cổng Liên thông Đa hãng Loa IP (`Multi-Vendor IP Speaker Gateway`):** Thay vì yêu cầu tỉnh thay thế hơn `2.200 cụm loa IP` đã đầu tư tại `>17%` xã, phường, Liên danh phát triển lớp bộ điều hợp mở rộng ngay trên nền tảng `iNut VNMAP` hỗ trợ đồng thời ba chuẩn giao tiếp:
  1. *Chuẩn bản địa `iNut VNMAP`:* Khai thác trọn vẹn tính năng nâng cao của cụm loa iNut (lưu lịch ngoại tuyến 48 giờ, ghi âm đối chứng 24/7, đo dòng CT Ampe và kiểm chứng âm thanh thực tế trên loa bằng phổ FFT).
  2. *Chuẩn `SIP / RTP` và `Multicast RTP`:* Đẩy âm thanh trực tiếp tới các dòng loa còi IP thương mại phổ biến có hỗ trợ giao thức SIP.
  3. *Chuẩn `HTTP / MQTT API` & Kết nối `Hệ thống Thông tin Nguồn cấp tỉnh`:* Đáp ứng mô hình truyền dẫn, phân quyền 3 cấp (Trung ương – Tỉnh – Xã), thứ tự ưu tiên chèn tin thiên tai/khẩn cấp và báo cáo trạng thái cụm loa theo **Thông tư 39/2020/TT-BTTTT** và **Nghị định 49/2024/NĐ-CP**.
- **Nguyên tắc Bảo mật Phần cứng Tuyệt đối cho `iNut P2P`:** Mạng truyền dẫn đường hầm `iNut P2P` (chạy trên máy chủ tập trung `iNut P2P Hub` đặt ngay trong Trung tâm Dữ liệu Sở KH&CN) **chỉ được phép cài đặt và vận hành độc quyền trên các thiết bị phần cứng chuyên dụng do iNut cung cấp** (cầu phát FM, bộ điều khiển LED, cụm loa IP, trạm biên camera). Tuyệt đối không cài đặt phần mềm khách P2P lên máy tính xách tay, máy tính để bàn của biên tập viên, cán bộ CSGT hay thiết bị của người dân — mọi người dùng đều thao tác qua trình duyệt Web HTTPS bảo mật xác thực hai lớp.

### 3.3. Thiết kế Luồng Tương tác 2 Chiều với Người dân (`GĐ 1B` — Mục 6.7)

Để triển khai hiệu quả Mục 6.7 trong Giai đoạn 1B mà không vướng lỗi mất siêu dữ liệu ảnh, hao pin hay vi phạm quyền riêng tư, quy trình tương tác 2 chiều được thiết kế khép kín theo 5 bước:

1. **Bước 1 — Tiếp nhận định danh & Chống giả mạo từ gốc:** Người dân gửi phản ánh qua **App ThanhHoa** hoặc **Zalo Mini App** bằng tài khoản đã định danh. Tính năng chụp ảnh/quay video tối đa `30 giây` mở trực tiếp máy ảnh trong ứng dụng để ký gắn tọa độ GPS và dấu thời gian ngay lúc ghi hình (tách riêng luồng ảnh tải từ thư viện hoặc video camera hành trình sang hàng đợi kiểm tra thủ công, không đưa vào luồng gộp tự động). Nút **"Báo nhanh bằng giọng nói"** gửi đoạn thoại ngắn qua `iNut ASR` (tinh chỉnh từ điển địa danh và phương ngữ Thanh Hóa) chuyển thành bản ghi sự cố có tọa độ.
2. **Bước 2 — Phân loại AI, Gộp điểm trùng lặp & Tách luồng Vi phạm CSGT:** Hệ thống tự động gộp các phản ánh cùng loại trong bán kính địa lý (ví dụ `200–300 m`) và cửa sổ `10 phút`. Mọi phản ánh thuộc nhóm **vi phạm trật tự an toàn giao thông** được tách ngay sang phân hệ tiếp nhận riêng của **Công an tỉnh (CSGT)**, tuyệt đối không xuất hiện trên hàng đợi biên tập phát thanh.
3. **Bước 3 — Ẩn danh dữ liệu cá nhân & Kiểm chứng hai tầng:** Ảnh/video lưu phục vụ hiển thị nghiệp vụ đi qua bộ lọc tự động làm mờ khuôn mặt và biển số (bản gốc mã hóa chỉ mở cho cán bộ có thẩm quyền phục vụ xử lý vi phạm); bản tin phát thanh chỉ truyền tải âm thanh nên loại bỏ hoàn toàn nguy cơ lộ hình ảnh cá nhân trên sóng. Việc xác minh tuân thủ nguyên tắc hai tầng đã chuẩn hóa tại Mục 1.2 (đối chiếu camera gần nhất hoặc biên tập viên kiểm tra nhanh 1 chạm / gọi xác minh).
4. **Bước 4 — Hỏi ngược tiết kiệm pin & bảo đảm an toàn lái xe:** Thay vì thu thập GPS chạy nền liên tục gây hao pin và bị hệ điều hành di động hạn chế, hệ thống vận hành cơ chế **thông báo đẩy theo đăng ký tự nguyện của mạng lưới Cộng tác viên giao thông (CTV)** theo phường/tuyến đường quen thuộc, kèm khuyến cáo chỉ gửi ảnh khi đang dừng xe an toàn.
5. **Bước 5 — Phản hồi 4 trạng thái & Vinh danh CTV:** Người gửi nhận thông báo tiến độ tự động (`Đã tiếp nhận → Đã xác minh → Đã phát bản tin / Đã điều động xử lý → Đã khắc phục`), cho phép gắn lời cảm ơn *"theo phản ánh của người dân"* trên sóng khi được đồng ý, tích điểm đánh giá uy tín tài khoản (tự động hạn chế quyền đối với tài khoản báo sai lặp lại) và hỗ trợ tổng kết vinh danh CTV giao thông định kỳ.

---

## Chương 4 — Ma trận Đánh giá Hiện trạng, Độ Khó Kỹ thuật & Kế hoạch Phát triển Bổ sung

Chương này cung cấp đánh giá kỹ thuật trung thực, không tô hồng đối với toàn bộ 16 phân hệ cấu thành dự án. Mục tiêu là giúp Lãnh đạo tỉnh và các sở, ngành nhìn rõ phần nào đã có sẵn để tận dụng ngay, phần nào đòi hỏi công sức phát triển mới chuyên sâu và cách hóa giải rủi ro kỹ thuật để bảo đảm thành công `100%`.

> **Đánh giá tổng thể về mức độ khả thi:** Toàn bộ 16 phân hệ của Trung tâm Phát thanh AI Giao thông Thanh Hóa — bao gồm cả phương án bổ sung Cụm Edge AI Server thị giác giao thông, Bộ trộn phát sóng liên tục 24/7, Tòa soạn duyệt tin `SLA ≤ 2 phút` và Cổng liên thông đa hãng loa IP — đều **hoàn toàn khả thi về mặt kỹ thuật (làm chủ 100%)**. Độ khó tập trung chủ yếu ở **6 phân hệ (mức Cao)** gồm `M03`, `M07`, `M11`, `M12`, `M13`, `M16`; hoàn toàn không có hạng mục nào mang tính rủi ro nghiên cứu không kiểm soát được nếu bố trí đúng định biên nhân sự và cơ chế phối hợp liên ngành nêu tại Chương 6.

### 4.1. Ma trận Đánh giá 16 Phân hệ Cốt lõi (`GĐ 1A` → `GĐ 3`)

Bảng 4.1 phân loại mức độ sẵn sàng hiện tại, đánh giá độ khó theo thang 3 mức thực tế (Thấp, Trung bình, Cao), ước lượng công sức kỹ thuật thuần (tuần-người) và nêu rõ giải pháp hóa giải rủi ro cho từng phân hệ.

| Phân hệ & Giai đoạn | Hiện trạng | Độ khó | Công sức | Giải pháp kỹ thuật & Cách hóa giải rủi ro |
| :--- | :--- | :--- | :--- | :--- |
| **M01 — Cổng tích hợp API IOC & Nhập liệu nhanh CSGT/Sở XD** (GĐ 1A) | Phát triển mới (20%) | Trung bình | 4 tuần-người | Chuẩn hóa lớp thích ứng 9 trường IOC; xây dựng sẵn form nhập nhanh 1 chạm & bộ giả lập sự kiện để phát triển song song ngay cả khi API IOC đang hoàn thiện. |
| **M02 — Nền tảng Camera Đa hãng & Mở rộng sự kiện AI Dahua/Hikvision** (GĐ 1A · PA A) | Mở rộng (70%) | Trung bình | 5 tuần-người | Kế thừa `iNut Camera Hub` (đã có RaySharp AI + WebRTC/HLS); viết thêm bộ nhận sự kiện `IVS/ISAPI` cho Dahua/Hikvision; phối hợp sớm với CA tỉnh về phân vùng mạng. |
| **M03 — Cụm Edge AI Server Thị giác Giao thông: ùn tắc, tốc độ, hàng chờ, xe dừng, ngập** (GĐ 1A/1B · PA B) | Phát triển mới (15%) | **Cao** | 14 tuần-người | Xây dựng trên tầng thu luồng sẵn có `iNut Camera Hub`; dùng mô hình phát hiện/bám vết chuẩn công nghiệp tối ưu GPU/NPU + tinh chỉnh dữ liệu thực địa Thanh Hóa (ban đêm, mưa lớn); xuất đúng chuẩn 9 trường sự kiện. |
| **M04 — Lõi AI Biên tập Chống Ảo giác, Từ điển Thanh Hóa & Ma trận Tuyến thay thế** (GĐ 1A) | Mở rộng (45%) | Trung bình | 6 tuần-người | Kế thừa bộ chuẩn hóa văn bản & chống ảo giác số liệu của iNut; kết hợp bảng tuyến thay thế phê duyệt cứng từ CSGT/Sở XD và cơ chế khuôn mẫu dự phòng (`Template Fallback`). |
| **M05 — Hệ thống iNut Kokoro TTS On-Premise & Chuẩn âm lượng EBU R128** (GĐ 1A) | Mở rộng (75%) | Thấp | 3 tuần-người | Đóng gói cụm 8 tiến trình `Kokoro TTS` chạy nội tỉnh (`0 VNĐ/ký tự`), thêm bộ điều hợp hàng đợi bất đồng bộ vào CMS và bộ xử lý âm lượng chuẩn `-23 / -16 LUFS`. |
| **M06 — Tòa soạn AI Duyệt tin SLA ≤ 2 phút & Sổ cái Kiểm toán SHA-256** (GĐ 1A) | Phát triển mới (30%) | Trung bình | 8 tuần-người | Phát triển Cockpit 1 chạm tích hợp sẵn ảnh camera + nghe thử TTS + đồng hồ SLA + khóa duyệt cứng cho tin tai nạn/ngập/cấm đường/thiên tai + chuỗi băm `SHA-256`. |
| **M07 — Bộ trộn Phát sóng Liên tục 24/7: FM/Nhạc nền + Ducking + Jingle + Cut-in** (GĐ 1A) | Phát triển mới (25%) | **Cao** | 7 tuần-người | Xây dựng lõi Playout chuyên dụng (Liquidsoap/Go+FFmpeg) có dự phòng nóng, phát hiện im lặng (`Silence Detector`) và kiểm thử tải liên tục 72 giờ trước khi nối sóng chính thức. |
| **M08 — Cầu phát Phòng máy FM 92,3 MHz: Phần cứng DAC 24-bit + Kill-Switch** (GĐ 1A) | Mở rộng (65%) | Trung bình | 4 tuần-người | Đóng gói `02 bộ` phần cứng công nghiệp `Made in Vietnam` (chính + dự phòng), hỗ trợ cả cổng âm thanh cân bằng `XLR/AoIP` lẫn `Watch-folder` và công tắc ngắt cơ khí tức thì. |
| **M09 — Luồng Âm thanh Liên tục App ThanhHoa, Zalo Mini App & API LED** (GĐ 1A) | Mở rộng (40%) | Trung bình | 6 tuần-người | Phát luồng `CMAF-HLS/Icecast` độ trễ thấp tích hợp vào App ThanhHoa và Zalo Mini App; xuất đồng thời API chuỗi văn bản rút gọn cho Bảng LED ngay từ GĐ 1A. |
| **M10 — Bản đồ GIS Giao thông & Điều phối Địa bàn Phát trên iNut VNMAP** (GĐ 1A: 2 TN · GĐ 2: 4 TN) | Mở rộng (65%) | Trung bình | 6 tuần-người | Mở rộng bản đồ cụm loa sẵn có của `iNut VNMAP`: GĐ 1A bổ sung lớp tuyến đường nóng & camera xem nhanh (`2 TN`); GĐ 2 bổ sung vùng địa lý chọn tự động cụm loa xã/phường (`4 TN`). |
| **M11 — Phản ánh 2 chiều App/Zalo Mini App: Chụp giữ GPS, Gộp điểm, CSGT, CTV** (GĐ 1B) | Phát triển mới (15%) | **Cao** | 12 tuần-người | Chụp trực tiếp trong Mini App/App để giữ GPS & thời gian gốc (tránh mất EXIF Zalo chat); tách riêng cổng video vi phạm cho CSGT; dùng thông báo đẩy CTV theo khu vực để tiết kiệm pin. |
| **M12 — Nhận dạng Giọng nói iNut ASR (Báo nhanh) & Che mờ Ẩn danh Ảnh/Video** (GĐ 1B) | Mở rộng (35%) | **Cao** | 9 tuần-người | Nâng cấp lõi `iNut ASR` từ xử lý lô sang xử lý đoạn ngắn có lọc tiếng ồn đường phố & từ điển giọng Thanh Hóa; tích hợp bộ che mờ khuôn mặt/biển số tuân thủ `NĐ 13/2023`. |
| **M13 — Cổng Liên thông Đa hãng Loa IP: SIP/RTP, HTTP/MQTT, TT 39/NĐ 49** (GĐ 2) | Phát triển mới (30%) | **Cao** | 10 tuần-người | Xây dựng tầng chuyển đổi đa giao thức trên `iNut VNMAP` (cầu nối SIP/RTP và API chuẩn Hệ thống Thông tin Nguồn cấp tỉnh) để kết nối mượt mà `>2.200 cụm loa` đa hãng. |
| **M14 — Phần mềm Biên Hợp nhất Cụm loa Chống bão: 48h + CT Ampe + FFT** (GĐ 2) | Mở rộng (80%) | Thấp | 4 tuần-người | Tích hợp đồng bộ mô-đun đo dòng CT Ampe và kiểm chứng âm thanh phổ FFT vào bộ điều khiển thu phát biên `Made in Vietnam`, hoàn thiện chuyển đổi bảo mật `iNut P2P` phần cứng. |
| **M15 — Cảnh báo Thiên tai Theo địa bàn, Du lịch Sầm Sơn/Hải Tiến & LED VMS** (GĐ 2) | Mở rộng (55%) | Trung bình | 7 tuần-người | Kết nối dữ liệu KTTV/cảm biến mực nước, kích hoạt kịch bản lặp lại khẩn cấp theo vùng xã/phường và nối hoàn chỉnh các Bảng LED VMS nút giao + khu du lịch. |
| **M16 — Bản tin Chính quyền 166 Xã/Phường & Chế độ Nghe theo Tuyến trên Ô tô** (GĐ 3) | Phát triển mới (30%) | **Cao** | 14 tuần-người | Phân quyền duyệt bản tin cho 166 UBND xã/phường; phát triển chế độ lái xe tự động ưu tiên bản tin theo cung đường GPS đang di chuyển trên ứng dụng di động và kết nối màn hình ô tô. |

### 4.2. Tổng hợp Mức độ Sẵn sàng & Công sức Theo Giai đoạn

Bảng tổng hợp dưới đây đối chiếu khớp 100% tổng công sức `119 tuần-người` (Phương án B) và `105 tuần-người` (Phương án A) từ 16 phân hệ tại Bảng 4.1, trong đó phân hệ `M10` (`6 tuần-người`) được phân bổ `2 tuần-người` phần lõi ở `GĐ 1A` và `4 tuần-người` mở rộng điều phối cụm loa ở `GĐ 2`.

| Giai đoạn triển khai | Tỷ lệ sẵn có / Mở rộng / Mới | Công sức kỹ thuật thuần | Mức độ phức tạp | Yếu tố quyết định thành công |
| :--- | :--- | :--- | :--- | :--- |
| **GĐ 1A — Phương án A** (Dùng API IOC & Camera AI có sẵn) | 40% sẵn có · 30% mở rộng · 30% mới | **45 tuần-người** *(M01, M02, M04–M09 & M10 lõi 2 TN)* | Trung bình – Cao | Chốt sớm quy chế phối hợp & điểm đấu nối phòng máy FM `92,3 MHz` tại Báo & Đài PT-TH. |
| **GĐ 1A — Phương án B** (Bổ sung Cụm Edge AI Server thị giác) | 32% sẵn có · 25% mở rộng · 43% mới | **59 tuần-người** *(PA A + 14 TN cho M03)* | **Cao** | Cung cấp luồng camera mẫu 24/7 (ngày/đêm/mưa) từ Tuần 2 để huấn luyện & hiệu chuẩn ngưỡng ùn tắc. |
| **GĐ 1B — Phản ánh 2 chiều Người dân** (Mục 6.7) | 15% sẵn có · 25% mở rộng · 60% mới | **21 tuần-người** *(M11, M12)* | **Cao** | Phối hợp chặt chẽ với đơn vị vận hành `App ThanhHoa` & quy trình duyệt `Zalo Mini App`. |
| **GĐ 2 — Mở rộng >2.200 Loa IP, Thiên tai, Du lịch, LED** | 55% sẵn có · 30% mở rộng · 15% mới | **25 tuần-người** *(M10 mở rộng 4 TN + M13, M14, M15)* | Trung bình – Cao | Khảo sát sớm danh mục hãng loa IP hiện hữu và tài liệu API Hệ thống Thông tin Nguồn cấp tỉnh. |
| **GĐ 3 — Toàn tỉnh 166 Xã/Phường & Nghe trên Ô tô** | 45% sẵn có · 25% mở rộng · 30% mới | **14 tuần-người** phần mềm *(M16 + phần cứng theo lô)* | Trung bình – Cao | Kế hoạch bố trí nguồn vốn chuyển đổi hạ tầng loa IP cho `~83%` xã, phường còn lại. |
| **TỔNG CỘNG TOÀN CHƯƠNG TRÌNH (16 phân hệ)** | Kế thừa lõi iNut tối ưu chi phí | **105 TN** (PA A) / **119 TN** (PA B) | Khả thi 100% | Triển khai cuốn chiếu theo WBS và duy trì đội kỹ thuật thường trực tại Thanh Hóa. |

*(Lưu ý kỹ thuật: Công sức kỹ thuật thuần ở trên chưa bao gồm thời lượng quản trị dự án, kiểm thử ATTT, đào tạo biên tập viên và trực triển khai hiện trường tại Thanh Hóa — toàn bộ các vai trò đó được hạch toán đầy đủ trong bảng định biên nhân sự tại Chương 6.)*

---

## Chương 5 — Cây Khung Thời gian (WBS) & Lộ trình Triển khai Chi tiết

Để bảo đảm dự án bám sát tiến độ thực địa và dễ dàng kiểm soát theo từng tuần, toàn bộ phạm vi công việc từ Giai đoạn 1A đến Giai đoạn 3 được phân rã theo **Cây cấu trúc công việc chuẩn WBS (Work Breakdown Structure)** kèm lịch biểu bàn giao và bộ chỉ số KPI nghiệm thu định lượng.

### 5.1. Cây Phân rã Công việc Tổng thể (WBS Tree)

Cấu trúc WBS được tổ chức thành hai nhánh liền mạch: **Nhánh 1 (`1.0` — Giai đoạn 1A)** kiểm soát chặt 90 ngày lên sóng lõi giao thông và **Nhánh 2 (`2.0 → 4.0` — Giai đoạn 1B, 2 và 3)** quản trị lộ trình tương tác 2 chiều, liên thông hơn `2.200 cụm loa IP` và phủ sóng `166 xã, phường`.

```text
NHÁNH 1 — GIAI ĐOẠN 1A: LÕI PHÁT THANH AI (TUẦN 1–12)

1.0 GIAI ĐOẠN 1A: LÊN SÓNG LÕI GIAO THÔNG (90 NGÀY)
  |-- 1.1 Khảo sát, Chốt kiến trúc & Hạ tầng (Tuần 1–2)
  |     |-- 1.1.1 Chốt quy chế phối hợp & 4 điểm chuẩn hóa
  |     |-- 1.1.2 Chốt API IOC, tuyến đường & camera thí điểm
  |     '-- 1.1.3 Cài đặt cụm máy chủ On-Premise tại Sở KH&CN
  |-- 1.2 Thu nhận Dữ liệu & Camera Đa hãng (Tuần 2–7)
  |     |-- 1.2.1 Tích hợp API IOC (9 trường) + Form CSGT/SXD
  |     |-- 1.2.2 Đấu nối Camera Hub + sự kiện AI Dahua/Hik
  |     '-- 1.2.3 [PA B] Phát triển & hiệu chuẩn Edge AI
  |-- 1.3 Lõi AI Biên tập, Từ điển & Kokoro TTS (Tuần 3–7)
  |     |-- 1.3.1 Từ điển địa danh & Bảng tuyến thay thế cứng
  |     |-- 1.3.2 Lõi AI 5 phần + Cổng chống ảo giác + LED
  |     '-- 1.3.3 Đóng gói Kokoro TTS On-Prem (-23/-16 LUFS)
  |-- 1.4 Tòa soạn Duyệt tin & Kiểm toán (Tuần 4–8)
  |     |-- 1.4.1 Cockpit 1 chạm <= 2 phút + Ảnh cam + TTS
  |     '-- 1.4.2 Khóa duyệt cứng + Auto-Expiry + SHA-256
  |-- 1.5 Bộ trộn 24/7, Cầu FM 92,3 & Kênh số (Tuần 5–9)
  |     |-- 1.5.1 Bộ trộn Playout 24/7 + Ducking + Jingle
  |     |-- 1.5.2 Lắp 02 bộ Cầu FM (DAC 24-bit, Kill-Switch)
  |     |-- 1.5.3 Nhúng luồng số vào App ThanhHoa & Zalo Mini
  |     '-- 1.5.4 Lắp 2–5 bộ LED mẫu & 5–10 loa P. Hạc Thành
  '-- 1.6 Kiểm thử, Đào tạo & Nghiệm thu 1A (Tuần 9–12)
        |-- 1.6.1 Kiểm thử tải 72h, ATTT & diễn tập sự cố
        |-- 1.6.2 Chạy thử nội bộ (Shadow Broadcast) 2 tuần
        '-- 1.6.3 Lên sóng chính thức & Nghiệm thu GĐ 1A
```

Tiếp nối ngay sau khi GĐ 1A lên sóng ổn định, Nhánh 2 triển khai vòng lặp tương tác công dân (`GĐ 1B`), mở rộng liên thông đa hãng loa IP (`GĐ 2`) và hoàn thiện phủ sóng toàn tỉnh (`GĐ 3`).

```text
NHÁNH 2 — MỞ RỘNG TƯƠNG TÁC 2 CHIỀU & TOÀN TỈNH (TUẦN 13+)

2.0 GIAI ĐOẠN 1B: TƯƠNG TÁC 2 CHIỀU NGƯỜI DÂN (TUẦN 13–24)
  |-- 2.1 Phản ánh giữ GPS gốc trên App & Zalo Mini (T13–17)
  |     |-- 2.1.1 Chụp ảnh/quay 30s trực tiếp trong ứng dụng
  |     '-- 2.1.2 Cổng tiếp nhận & Tách luồng vi phạm CSGT
  |-- 2.2 AI Gộp điểm, iNut ASR & Ẩn danh (T15–20)
  |     |-- 2.2.1 Gộp điểm trùng lặp & lọc tin rác/tài khoản
  |     |-- 2.2.2 iNut ASR báo nhanh tinh chỉnh giọng Thanh Hóa
  |     '-- 2.2.3 Che mờ khuôn mặt/biển số (NĐ 13/2023)
  |-- 2.3 Cộng tác viên & Phản hồi 4 trạng thái (T18–22)
  |     |-- 2.3.1 Phản hồi tự động 4 bước & Hỏi ngược CTV
  |     '-- 2.3.2 Xếp hạng uy tín & Báo cáo vinh danh CTV
  '-- 2.4 Chạy thử mở rộng & Nghiệm thu GĐ 1B (T22–24)

3.0 GIAI ĐOẠN 2: MỞ RỘNG >2.200 LOA IP & THIÊN TAI (T25–36)
  |-- 3.1 Cổng Liên thông Đa hãng Loa IP (T25–31)
  |     |-- 3.1.1 Bộ điều hợp SIP/RTP & HTTP/MQTT đa hãng
  |     '-- 3.1.2 Liên thông Hệ thống TT Nguồn (TT 39/NĐ 49)
  |-- 3.2 Hợp nhất Cụm loa Chống bão & Hợp quy (T25–32)
  |     |-- 3.2.1 Tích hợp Offline 48h + CT Ampe + FFT Audio
  |     '-- 3.2.2 CNHQ/CBHQ mã loa (QCVN 86:2025/BKHCN & 117)
  |-- 3.3 Thiên tai, Du lịch & Bảng LED Nút giao (T29–34)
  |     |-- 3.3.1 Kịch bản PCTT tự động theo xã/phường ảnh hưởng
  |     '-- 3.3.2 Du lịch Sầm Sơn/Hải Tiến & LED VMS nút giao
  '-- 3.4 Diễn tập Toàn vùng & Nghiệm thu GĐ 2 (T35–36)

4.0 GIAI ĐOẠN 3: PHỦ SÓNG 166 XÃ/PHƯỜNG & Ô TÔ (THÁNG 10+)
  |-- 4.1 Nhân rộng 166 xã/phường (~83% xã chuyển đổi IP)
  |-- 4.2 Bản tin Chính quyền cơ sở phân quyền UBND cấp xã
  '-- 4.3 Chế độ nghe theo tuyến GPS & màn hình ô tô
```

### 5.2. Tiến độ Biểu Chi tiết & Sản phẩm Bàn giao (Deliverables)

#### Bảng 5.1 — Lộ trình Thực hiện Giai đoạn 1A (`Tuần 1–12` · 90 Ngày Lên sóng Lõi)

Giai đoạn 1A được tổ chức chạy song song tối đa 4 luồng kỹ thuật ngay từ Tuần 3 để bảo đảm Tuần 10 bước vào chạy thử nội bộ (`Shadow Broadcast`) và Tuần 12 chính thức lên sóng nghiệm thu.

| Mã WBS | Hạng mục triển khai | Thời gian | Sản phẩm bàn giao (Deliverables) | Cổng kiểm soát / Nghiệm thu |
| :--- | :--- | :--- | :--- | :--- |
| **`1.1`** | Khảo sát hiện trường, chốt kiến trúc & cài đặt máy chủ nội tỉnh | `Tuần 1–2` | Biên bản chốt 4 quy chuẩn; Tài liệu thiết kế chi tiết (`HLD/LLD`); Môi trường máy chủ On-Premise tại Sở KH&CN. | Sở KH&CN, Báo & Đài PT-TH, CA tỉnh, Sở XD ký chốt phạm vi thí điểm. |
| **`1.2`** | Kết nối API IOC, Camera đa hãng (`PA A`) & Cụm Edge AI (`PA B` tùy chọn) | `Tuần 2–7` | Dịch vụ thu sự kiện IOC 9 trường; Cổng `iNut Camera Hub` đọc sự kiện AI; *(Tùy chọn)* Cụm `Edge AI Server` đo lưu lượng/ùn tắc/ngập. | Kiểm thử nhận sự kiện thực tế `< 5 giây`, độ chính xác đếm/phát hiện đạt ngưỡng cam kết. |
| **`1.3`** | Lõi AI Biên tập, Từ điển Thanh Hóa & `iNut Kokoro TTS` | `Tuần 3–7` | Bộ từ điển `≥ 300` địa danh Thanh Hóa; Bảng tuyến thay thế phê duyệt cứng; Cụm `Kokoro TTS` On-Premise (`-23 / -16 LUFS`). | Báo & Đài PT-TH thẩm định phát âm đúng `≥ 98%` trên 50 kịch bản mẫu; 0 lỗi ảo giác. |
| **`1.4`** | Tòa soạn AI Duyệt tin `SLA ≤ 2 phút` & Kiểm toán `SHA-256` | `Tuần 4–8` | Giao diện Cockpit 1 chạm (văn bản + camera + nghe thử TTS); Khóa duyệt cứng; Sổ cái kiểm toán `SHA-256`. | Biên tập viên duyệt xong 1 bản tin nóng trung bình `≤ 45 giây`, tổng trễ `≤ 120 giây`. |
| **`1.5`** | Bộ trộn 24/7, Cầu phát `FM 92,3 MHz`, Kênh số & Thiết bị mẫu | `Tuần 5–9` | Bộ trộn Playout 24/7; `02 bộ` Cầu FM có Kill-Switch; Trình phát audio trên `App ThanhHoa` & `Zalo Mini App`; Thiết bị LED/loa mẫu P. Hạc Thành. | Kiểm thử chuyển mạch Kill-Switch `< 1 giây`; luồng số phát liên tục `72 giờ` không rớt kết nối. |
| **`1.6`** | Kiểm thử tải/ATTT, Chạy thử nội bộ, Đào tạo & Nghiệm thu `1A` | `Tuần 9–12` | Báo cáo kiểm thử ATTT; Tài liệu SOP vận hành; Đào tạo trực tiếp tổ biên tập & kỹ thuật viên; Biên bản nghiệm thu `GĐ 1A`. | Chạy thử `Shadow Broadcast` 14 ngày đạt 100% KPI lõi → Chính thức lên sóng thí điểm. |

#### Bảng 5.2 — Lộ trình Thực hiện Giai đoạn 1B (`Tuần 13–24` · 90 Ngày Tương tác 2 chiều)

Giai đoạn 1B diễn ra song song với quá trình vận hành ổn định của GĐ 1A, bổ sung nguồn dữ liệu trực quan từ người dân tại các điểm mù camera mà không ảnh hưởng tới sóng đang phát.

| Mã WBS | Hạng mục triển khai | Thời gian | Sản phẩm bàn giao (Deliverables) | Cổng kiểm soát / Nghiệm thu |
| :--- | :--- | :--- | :--- | :--- |
| **`2.1`** | Mô-đun phản ánh trực tiếp trên `App ThanhHoa` & `Zalo Mini App` | `Tuần 13–17` | Giao diện chụp ảnh/quay `≤ 30s` giữ nguyên GPS/thời gian; Cổng tách riêng video vi phạm sang CSGT. | 100% tin chụp trong ứng dụng bảo toàn GPS; 0 video vi phạm lọt sang hàng đợi phát sóng. |
| **`2.2`** | Gộp điểm trùng lặp, `iNut ASR` báo nhanh & Ẩn danh khuôn mặt/biển số | `Tuần 15–20` | Động cơ gộp điểm theo bán kính/thời gian; Nút báo nhanh bằng giọng nói tinh chỉnh âm sắc Thanh Hóa; Bộ lọc che mờ dữ liệu cá nhân. | Tỷ lệ nhận dạng đúng tên đường qua giọng nói đạt chuẩn; 100% ảnh hiển thị được che mờ. |
| **`2.3`** | Quy trình phản hồi 4 trạng thái & Mạng lưới Cộng tác viên giao thông | `Tuần 18–22` | Hệ thống thông báo tiến độ tự động 4 bước; Cơ chế hỏi ngược CTV tự nguyện theo tuyến đường; Bảng chấm điểm & lọc tin giả. | Thời gian phản hồi tiếp nhận tự động `≤ 3 phút`; xác minh tuân thủ nguyên tắc 2 tầng. |
| **`2.4`** | Chạy thử mở rộng, Tinh chỉnh mô hình & Nghiệm thu `GĐ 1B` | `Tuần 22–24` | Báo cáo đánh giá 6 tháng thí điểm tổng thể (`1A + 1B`); Bộ hồ sơ nhân rộng trình UBND tỉnh. | Nghiệm thu tổng thể Giai đoạn 1 đạt đầy đủ 9/9 chỉ số KPI. |

#### Bảng 5.3 — Lộ trình Mở rộng Giai đoạn 2 (`Tuần 25–36`) & Giai đoạn 3 (`Từ Tháng 10+`)

Sau khi mô hình thí điểm tại Phường Hạc Thành và các trục chính được chứng minh hiệu quả, hệ thống bước vào hai giai đoạn nhân rộng quy mô cấp tỉnh.

| Giai đoạn / Mã | Hạng mục triển khai chính | Thời gian | Sản phẩm bàn giao & Phạm vi áp dụng | Điều kiện nghiệm thu then chốt |
| :--- | :--- | :--- | :--- | :--- |
| **`GĐ 2` (`3.1–3.2`)** | Cổng Liên thông Đa hãng Loa IP & Hợp nhất cụm loa chống bão | `Tuần 25–32` | Bộ điều hợp `SIP/RTP`, `HTTP/MQTT`, kết nối Hệ thống Thông tin Nguồn (`TT 39/2020`, `NĐ 49/2024`); Firmware hợp nhất Offline 48h + CT Ampe + FFT; Hoàn tất CNHQ/CBHQ riêng cho mã cụm loa `VNMAP-AUDIO-IP4G` (`QCVN 86:2025/BKHCN`, `QCVN 117:2023/BTTTT`, kế thừa nhà máy Phương thức 3 `PGC-ICT-T447-261030`). | Phát tin đúng địa bàn tới `>2.200 cụm loa IP` hiện hữu; đủ hồ sơ CNHQ/CBHQ riêng theo đúng mã cụm loa khi nhân rộng. |
| **`GĐ 2` (`3.3–3.4`)** | Cảnh báo Thiên tai, Du lịch Sầm Sơn/Hải Tiến & Bảng LED nút giao | `Tuần 29–36` | Luồng tự động tiếp nhận KTTV/mực nước & phân vùng phát khẩn cấp; Kênh bản tin du lịch mùa cao điểm; Mạng lưới Bảng LED VMS nút giao. | Diễn tập cảnh báo thiên tai toàn vùng đạt 100% mục tiêu khóa duyệt và phát đúng xã ảnh hưởng. |
| **`GĐ 3` (`4.1–4.3`)** | Phủ sóng `166 xã/phường`, Bản tin cơ sở & Nghe theo tuyến trên ô tô | `Từ Tháng 10+` | Triển khai cụm loa IP `Made in Vietnam` cho `~83%` xã còn lại theo lộ trình ngân sách; Phân quyền duyệt tin 166 UBND xã/phường; Chế độ nghe theo cung đường GPS trên ô tô. | 100% xã, phường vận hành thống nhất trên một nền tảng; người lái ô tô nhận cảnh báo đúng cung đường đang chạy. |

### 5.3. Bộ 9 Chỉ số KPI Đề xuất cho Đợt Thí điểm (Chuẩn hóa Khung Nghiệm thu)

Vì bản đề xuất sơ bộ ngày `27/11/2026` đang để mở các ngưỡng số lượng cho 9 chỉ số KPI, Liên danh đề xuất bộ chỉ số mục tiêu rõ ràng, đo đếm tự động bằng hệ thống để làm căn cứ nghiệm thu minh bạch:

| TT | Nhóm & Tên chỉ số KPI | Ngưỡng mục tiêu đề xuất (Thí điểm) | Phương thức đo lường tự động |
| :--- | :--- | :--- | :--- |
| **1** | **Độ chính xác nội dung AI** | Tỷ lệ bản tin phải chỉnh sửa lớn `< 15%` sau 30 ngày tinh chỉnh; `0` sự cố sai sự thật hoặc lộ dữ liệu cá nhân. | Thống kê lịch sử chỉnh sửa (diff) trong sổ cái `SHA-256` & phản hồi thính giả. |
| **2** | **Độ kịp thời (Latency SLA)** | `≥ 95%` sự kiện đã xác minh lên sóng App/Zalo trong **`≤ 120 giây`** (`≤ 2 phút`); tin khẩn cấp ưu tiên tối đa. | Đo tự động chênh lệch dấu thời gian từ sự kiện xác minh đến phát audio. |
| **3** | **Tỷ lệ bao phủ sự kiện thí điểm** | `≥ 90%` sự kiện đạt ngưỡng từ IOC/CSGT trên tuyến thí điểm được phản ánh thành bản tin đúng khung giờ. | Đối chiếu tự động nhật ký API IOC với nhật ký phát sóng trung tâm. |
| **4** | **Mức độ sử dụng kênh số** | Đạt mức tăng trưởng lượt nghe & người theo dõi theo mục tiêu quý thống nhất cùng Sở KH&CN trên `App ThanhHoa` & `Zalo Mini App`. | Bộ đếm phiên nghe trực tuyến (HLS/Icecast analytics) theo ngày/khung giờ. |
| **5** | **Mức độ hài lòng người nghe** | `≥ 80%` đánh giá hữu ích/hài lòng trong đợt khảo sát cuối giai đoạn thí điểm trên `App ThanhHoa`. | Biểu mẫu khảo sát trực tiếp tích hợp trên ứng dụng di động. |
| **6** | **Hiệu quả vận hành tòa soạn** | `1 biên tập viên` trực ban giám sát mượt mà `100%` luồng bản tin thí điểm mà không tăng biên chế nhân sự. | Thống kê số bản tin xử lý/biên tập viên/ca trực và thời gian thao tác trung bình. |
| **7** | **Sản lượng phản ánh hợp lệ (GĐ 1B)** | Đạt mục tiêu trung bình ngày thống nhất theo quy mô phát động chiến dịch truyền thông tại P. Hạc Thành. | Thống kê tự động trên cổng tiếp nhận phản ánh 2 chiều (sau lọc trùng/rác). |
| **8** | **Tỷ lệ phản ánh được xác minh (GĐ 1B)** | `≥ 85%` phản ánh hợp lệ được đối chiếu camera hoặc cán bộ trực xác minh trong ca làm việc. | Báo cáo trạng thái xử lý hàng đợi xác minh. |
| **9** | **Thời gian phản hồi công dân (GĐ 1B)** | Phản hồi tiếp nhận tự động **`≤ 3 phút`**; cập nhật kết quả xác minh ban đầu **`≤ 10 phút`** trong giờ cao điểm. | Log tự động gửi thông báo đẩy 4 trạng thái trên App/Zalo Mini App. |

---

## Chương 6 — Kế hoạch Tổ chức Nhân sự, Định biên Nguồn lực & Phối hợp Liên ngành (RACI)

Chìa khóa để hiện thực hóa toàn bộ lộ trình 16 phân hệ mà không xảy ra đứt gãy tiến độ là một cơ cấu tổ chức **Liên danh rõ trách nhiệm** kết hợp bảng định biên nhân sự thực tế cho cả khối phát triển phần mềm lõi, khối AI/Thị giác và lực lượng kỹ sư bám sát hiện trường tại Thanh Hóa.

### 6.1. Cơ cấu Tổ chức Liên danh Thực hiện Dự án

Dự án được tổ chức theo mô hình **Liên danh Ba lớp chuyên môn hóa**, phát huy thế mạnh riêng của từng đơn vị và loại bỏ hoàn toàn điểm yếu của nhà thầu đơn lẻ:

- **Khối 1 — Đơn vị Công nghệ Lõi & OEM Phần cứng (`Công ty CP ĐT & PT Công nghệ INUT`):** Chịu trách nhiệm Kiến trúc sư trưởng toàn hệ thống, phát triển lõi AI biên tập, `iNut Kokoro TTS` On-Premise, `iNut ASR`, Tòa soạn duyệt tin `SLA ≤ 2 phút`, Bộ trộn phát sóng 24/7, Nền tảng Camera / `Edge AI Server`, Cổng liên thông đa hãng loa IP, phần mềm nhúng thiết bị biên và cung ứng phần cứng chuẩn `Made in Vietnam`.
- **Khối 2 — Đối tác Triển khai, Sản xuất & Vận hành Địa phương (`Công ty CP ĐT PT Công nghệ Tân Thanh Phương` — Số 28 Cao Thắng, Phường Hạc Thành, Thanh Hóa):** Đóng vai trò đầu mối làm việc trực tiếp hàng ngày với các sở, ban, ngành tỉnh; tổ chức khảo sát hiện trường phòng máy FM, các tuyến đường thí điểm và cụm loa IP tại 166 xã/phường; trực tiếp sản xuất/lắp ráp phần cứng tại nhà máy đã đạt đánh giá Phương thức 3 (`PGC-ICT-T447-261030`, hiệu lực đến `25/11/2031`), quản lý kho thiết bị dự phòng và duy trì tổ trực ứng cứu kỹ thuật 24/7 theo quy trình quản lý ATTT `ISO/IEC 27001:2022`.
- **Khối 3 — Lực lượng Thi công Hạ tầng M&E / Viễn thông Địa phương (Kích hoạt mở rộng `GĐ 2–3`):** Phối hợp các đội ngũ kỹ thuật điện – viễn thông địa phương đã qua kiểm chứng thực tế tại `16/16 trạm VNPT Thanh Hóa` khi triển khai lắp đặt đồng loạt hàng nghìn cụm loa IP và bảng LED ngoài trời trên địa bàn toàn tỉnh.

### 6.2. Bảng Định biên Nhân sự Chi tiết Theo Vai trò & Giai đoạn (`FTE` & `Người-tháng`)

Bảng 6.1 trình bày định biên nhân sự tổng hợp của Liên danh (quy đổi theo nhân sự toàn thời gian tương đương — `FTE` — và tổng công `người-tháng`), tách bạch rõ nhu cầu bổ sung khi tỉnh lựa chọn **Phương án B (Edge AI Server)**.

| Vai trò chuyên môn | Phạm vi đảm nhiệm chính | `GĐ 1A` (3T) | `GĐ 1B` (3T) | `GĐ 2` (3T) | `GĐ 3` (4T) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Kiến trúc sư trưởng / Quản trị Dự án (`PM/SA`)** | Quản trị tiến độ WBS, kiến trúc tổng thể, làm việc liên ngành, quản trị rủi ro & hồ sơ nghiệm thu. | `1,0 FTE` (`3,0 NT`) | `1,0 FTE` (`3,0 NT`) | `0,8 FTE` (`2,4 NT`) | `0,8 FTE` (`3,2 NT`) |
| **2. Kỹ sư Backend, Tích hợp IOC & Playout 24/7** | API IOC, Bộ trộn phát sóng 24/7, Sổ cái `SHA-256`, Cổng liên thông loa đa hãng (`SIP/RTP`, `TT 39/NĐ 49`). | `1,5 FTE` (`4,5 NT`) | `1,0 FTE` (`3,0 NT`) | `1,5 FTE` (`4,5 NT`) | `1,2 FTE` (`4,8 NT`) |
| **3. Kỹ sư AI / LLM / `Kokoro TTS` / `iNut ASR`** | Lõi AI biên tập chống ảo giác, Từ điển Thanh Hóa, `Kokoro TTS` On-Premise, `iNut ASR` báo nhanh & ẩn danh. | `1,0 FTE` (`3,0 NT`) | `1,5 FTE` (`4,5 NT`) | `0,5 FTE` (`1,5 NT`) | `0,5 FTE` (`2,0 NT`) |
| **4. Kỹ sư Thị giác Máy tính & Camera Edge** | **PA A:** `iNut Camera Hub` + sự kiện Dahua/Hik (`0,5 FTE`). **PA B:** Bổ sung `Edge AI Server` phân tích giao thông (`+1,5 FTE`). | `0,5 FTE` (`1,5 NT`) *(PA B: `2,0 FTE` / `6,0 NT`)* | `0,5 FTE` (`1,5 NT`) *(PA B: `1,0 FTE` / `3,0 NT`)* | `0,5 FTE` (`1,5 NT`) | `0,3 FTE` (`1,2 NT`) |
| **5. Kỹ sư Frontend, GIS VNMAP & App/Zalo Mini App** | Cockpit duyệt tin 1 chạm, Bản đồ GIS giao thông, Luồng nghe & Phản ánh 2 chiều App ThanhHoa / Zalo Mini App, Chế độ ô tô. | `1,0 FTE` (`3,0 NT`) | `1,5 FTE` (`4,5 NT`) | `0,7 FTE` (`2,1 NT`) | `1,2 FTE` (`4,8 NT`) |
| **6. Kỹ sư Nhúng, Phần cứng & Mạng `iNut P2P`** | Cầu phát phòng máy FM (Kill-Switch), Bộ điều khiển LED, Firmware cụm loa chống bão (48h + CT Ampe + FFT), đo kiểm QCVN. | `0,5 FTE` (`1,5 NT`) | `0,2 FTE` (`0,6 NT`) | `0,8 FTE` (`2,4 NT`) | `0,5 FTE` (`2,0 NT`) |
| **7. Kỹ sư QA, ATTT & Hiện trường Thanh Hóa** | Kiểm thử tải/ATTT cấp độ 2–3, lắp đặt phòng máy FM & điểm mẫu P. Hạc Thành, đào tạo & trực kỹ thuật 24/7 tại địa phương. | `0,5 FTE` (`1,5 NT`) | `0,8 FTE` (`2,4 NT`) | `0,7 FTE` (`2,1 NT`) | `0,5 FTE` (`2,0 NT`) |
| **TỔNG CỘNG — PHƯƠNG ÁN A** *(IOC + Camera AI sẵn có)* | Đầy đủ kỹ thuật lõi, kiểm thử, ATTT và hỗ trợ trực tiếp tại Thanh Hóa. | **`6,0 FTE`** (`18,0 NT`) | **`6,5 FTE`** (`19,5 NT`) | **`5,5 FTE`** (`16,5 NT`) | **`5,0 FTE`** (`20,0 NT`) |
| **TỔNG CỘNG — PHƯƠNG ÁN B** *(Kèm Cụm Edge AI Server)* | Bổ sung tổ kỹ sư Thị giác Máy tính xây dựng, huấn luyện & hiệu chuẩn `Edge AI Server`. | **`7,5 FTE`** (`22,5 NT`) | **`7,0 FTE`** (`21,0 NT`) | **`5,5 FTE`** (`16,5 NT`) | **`5,0 FTE`** (`20,0 NT`) |

> **Ghi chú quản trị nguồn lực:** Đội ngũ trên sử dụng nhân sự chuyên sâu theo đúng miền nghiệp vụ (phát thanh thực tế, AI giọng nói, thị giác máy tính, phần cứng nhúng) và duy trì tối thiểu 01 đầu mối kỹ thuật thường trực ngay tại Phường Hạc Thành xuyên suốt thời gian thí điểm để hỗ trợ phòng máy Báo & Đài PT-TH và Trung tâm IOC không độ trễ.

### 6.3. Ma trận Trách nhiệm Phối hợp Liên ngành (RACI)

Quy ước trách nhiệm: `R` — Trực tiếp thực hiện; `A` — Phê duyệt và chịu trách nhiệm cuối cùng; `C` — Tham vấn chuyên môn; `I` — Nhận báo cáo/thông báo.

| Hạng mục nghiệp vụ & kỹ thuật | Sở KH&CN | Báo & Đài PT-TH | CA tỉnh / Sở XD | UBND Xã/Phường | Liên danh INUT |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **1. Cung cấp API IOC, hạ tầng DC & hồ sơ ATTT** | `A / R` | `I` | `C` | `I` | `R` |
| **2. Chọn tuyến thí điểm, ngưỡng ùn tắc & tuyến thay thế** | `C` | `C` | `A / R` | `I` | `R` |
| **3. Duyệt quy chuẩn biên tập, từ điển & khung giờ FM 92,3 MHz** | `I` | `A` | `C` | `I` | `R` |
| **4. Phát triển, lắp đặt, tích hợp phần mềm & thiết bị biên** | `C` | `C` | `C` | `I` | `A / R` |
| **5. Trực duyệt tin hàng ngày & chịu trách nhiệm nội dung báo chí** | `I` | `A / R` | `C` *(tin sự cố)* | `I` | `C` *(hỗ trợ KT)* |
| **6. Tiếp nhận & xử lý luồng video vi phạm giao thông (GĐ 1B)** | `C` | `I` | `A / R` | `I` | `R` *(kỹ thuật)* |
| **7. Kết nối cụm loa IP & phát cảnh báo thiên tai/cơ sở (GĐ 2–3)** | `A` | `C` | `C` | `A / R` *(cấp xã)* | `R` |
| **8. Nghiệm thu KPI, đánh giá định kỳ & đề xuất nhân rộng** | `A / R` | `A / R` | `C` | `C` | `R` |

---

## Chương 7 — Yêu cầu Hạ tầng, Thiết bị Mẫu, Khung Pháp lý – Hợp quy & Mô hình Đầu tư

Chương này làm rõ cấu hình hạ tầng máy chủ nội tỉnh, danh mục thiết bị phần cứng mẫu Made in Vietnam cho giai đoạn thí điểm, bộ tiêu chuẩn pháp lý – minh chứng hợp quy thực tế `2026–2031` đón đầu mốc `01/01/2027` và đề xuất mô hình đầu tư phù hợp nhất với thủ tục ngân sách nhà nước.

### 7.1. Yêu cầu Hạ tầng Máy chủ Nội tỉnh (`On-Premise` tại Trung tâm Dữ liệu Sở KH&CN)

Toàn bộ dữ liệu giao thông, hình ảnh camera, nhật ký kiểm toán báo chí và mô hình xử lý giọng nói AI được bố trí vận hành hoàn toàn nội tỉnh (không truyền dữ liệu nhạy cảm ra dịch vụ đám mây công cộng ngoài lãnh thổ/ngoài tỉnh).

| Nhóm hạ tầng máy chủ | Cấu hình tham chiếu khuyến nghị | Thành phần phần mềm chạy trên nút | Phạm vi áp dụng |
| :--- | :--- | :--- | :--- |
| **1. Cụm Máy chủ Lõi Phát thanh & Tòa soạn** *(Khuyến nghị 2 nút HA hoặc 1 nút + dự phòng)* | `16–32 vCPU` · `64 GB RAM` · `2×2 TB NVMe RAID-1` (thêm ổ lưu trữ `8–16 TB` cho kho âm thanh & nhật ký `SHA-256`) | CMS quản trị, Tòa soạn duyệt tin, Bộ trộn Playout 24/7, Cổng API IOC/LED, `iNut P2P Hub` nội tỉnh, CSDL & sao lưu. | **Bắt buộc `GĐ 1A`** |
| **2. Cụm Máy chủ AI Biên tập & Giọng nói `On-Premise`** | `16 vCPU` · `64 GB RAM` · `1–2 GPU` chuyên dụng (ví dụ: `NVIDIA L4 24 GB` hoặc `L40S 48 GB`) · `1 TB NVMe` | Mô hình ngôn ngữ biên tập nội tỉnh (`14B–32B`), Cụm `8 tiến trình` `iNut Kokoro TTS` (`0 VNĐ/ký tự`), `iNut ASR` & bộ ẩn danh (`GĐ 1B`). | **Bắt buộc `GĐ 1A`** *(mở rộng thêm GPU nếu cần ở `1B`)* |
| **3. Cụm `Edge AI Server` Thị giác Giao thông** | Máy chủ GPU công nghiệp (`2× NVIDIA L4` hoặc `1× L40S` xử lý `30–50` luồng `1080p@10–15fps`), hoặc thiết bị biên NPU tại nút giao | `iNut Camera Hub` + Động cơ phát hiện/bám vết phương tiện, tính lưu lượng, chiều dài hàng chờ, xe dừng đỗ bất thường và ngập úng. | **Tùy chọn `Phương án B`** *(khi cần tự phân tích camera)* |
| **4. Mạng truyền dẫn & Phân vùng ATTT** | Đường truyền cáp quang dự phòng Sở KH&CN ↔ Báo & Đài PT-TH ↔ CA tỉnh; Tường lửa tách vùng `DMZ` (luồng nghe công cộng) khỏi vùng lõi `IOC/CSGT`. | Phân phối luồng `CMAF-HLS/Icecast` ra `App ThanhHoa` & `Zalo Mini App`; cách ly hoàn toàn mạng thiết bị biên `iNut P2P`. | **Bắt buộc `GĐ 1A`** |

### 7.2. Danh mục Thiết bị Phần cứng Mẫu "Made in Vietnam" Tích hợp Ngay từ `GĐ 1A`

Để giai đoạn thí điểm không chỉ dừng ở phần mềm mà còn tạo ra bộ chuẩn mẫu vật lý vững chắc cho việc nhân rộng toàn tỉnh ở Giai đoạn 2–3, Liên danh đề xuất tích hợp bộ thiết bị mẫu sản xuất tại Việt Nam:

| Thiết bị phần cứng mẫu | Số lượng gợi ý (`GĐ 1A`) | Thông số & Đặc tính kỹ thuật nổi bật | Vai trò chiến lược |
| :--- | :--- | :--- | :--- |
| **1. Cầu phát Phòng máy FM 92,3 MHz** (`iNut FM Playout Bridge`) | `02 bộ` *(01 Chính + 01 Dự phòng nóng)* | Bo mạch công nghiệp ARM64, DAC `24-bit` cân bằng độ méo thấp, chuẩn âm lượng `-23 LUFS`, tích hợp **công tắc ngắt cơ khí (`Physical Kill-Switch`)**, kết nối `iNut P2P` phần cứng. | Bảo đảm ghép nối an toàn tuyệt đối vào phòng máy phát sóng Báo & Đài PT-TH Thanh Hóa. |
| **2. Bộ chuyển tiếp Smart LED VMS** (`iNut Smart LED Bridge`) | `02–05 bộ mẫu` *(tại các nút giao chính P. Hạc Thành)* | Chuyển tiếp trực tiếp văn bản/đồ họa cảnh báo rút gọn sang bảng LED nút giao, nguồn `9–36 VDC`, chống sét lan truyền `6 kV / 10 kA` (IEC 61000-4-5). | Kiểm chứng đồng bộ âm thanh + hình ảnh tại nút giao Lê Lợi, Võ Nguyên Giáp, tuyến Sầm Sơn. |
| **3. Cụm Thu phát Loa IP Chống bão** (`iNut Smartcity` / `VNMAP-AUDIO-IP4G`) | `05–10 cụm mẫu` *(tại Phường Hạc Thành)* | Xuất xứ Việt Nam (`HS 8517.62`, `VVC > 50%`); lưu lịch tự chạy ngoại tuyến `48 giờ`; ghi âm chứng minh phát `24/7`; đo dòng `CT Ampe` phát hiện cháy amply/đứt dây; **kiểm chứng âm thanh thực tế trên loa bằng phổ FFT**; kết nối kép LAN + 4G LTE qua `iNut P2P` phần cứng. | Trạm đối chứng thực tế ngoài hiện trường và là chuẩn mẫu kỹ thuật để nhân rộng cho `~83%` xã còn lại. |

*(Lưu ý bảo mật bắt buộc: Toàn bộ thiết bị biên ở trên vận hành phần mềm kết nối `iNut P2P` độc quyền trên phần cứng do Liên danh cung cấp và quản trị tập trung; thiết bị đầu cuối của cán bộ và người dân tuyệt đối không cài đặt phần mềm P2P.)*

### 7.3. Ma trận Tuân thủ Pháp lý, ATTT & Hợp quy QCVN 2026–2031

Dự án chạm tới đồng thời bốn lĩnh vực quản lý nhà nước chặt chẽ (báo chí – phát thanh, truyền thanh cơ sở, an toàn thông tin/dữ liệu cá nhân và hợp quy thiết bị viễn thông). Bảng sau xác lập đầy đủ khung tuân thủ ngay từ ngày đầu thiết kế.

| Văn bản pháp lý & Quy chuẩn áp dụng | Yêu cầu cốt lõi cần tuân thủ | Cam kết đáp ứng của Giải pháp Liên danh |
| :--- | :--- | :--- |
| **TT 39/2020/TT-BTTTT & NĐ 49/2024/NĐ-CP** | Tiêu chuẩn đài truyền thanh ứng dụng CNTT-VT; kết nối Hệ thống Thông tin Nguồn cấp tỉnh; phân tầng quyền ưu tiên khẩn cấp Trung ương – Tỉnh – Xã. | Đáp ứng đầy đủ trên nền tảng `iNut VNMAP` và Cổng liên thông đa hãng loa IP (`GĐ 2`), bảo đảm lưu lịch dự phòng, kiểm soát phát sóng theo địa bàn. |
| **NĐ 85/2016/NĐ-CP & TT 12/2022/TT-BTTTT** | Bảo đảm An toàn hệ thống thông tin theo cấp độ (dự kiến **Cấp độ 2 hoặc Cấp độ 3** theo phân loại của Sở KH&CN). | Vận hành dữ liệu nội tỉnh (`On-Premise`), tách vùng DMZ, mã hóa đường truyền `TLS 1.3 / mTLS`, xác thực `2FA`, lưu nhật ký `SHA-256`, rà quét lỗ hổng định kỳ và phối hợp lập Hồ sơ đề xuất cấp độ ATTT. |
| **NĐ 13/2023/NĐ-CP** *(Bảo vệ Dữ liệu Cá nhân)* | Thu thập dữ liệu có sự đồng thuận minh bạch; hạn chế mục đích sử dụng; bảo vệ hình ảnh, giọng nói, vị trí người dân. | Hiển thị điều khoản đồng thuận rõ ràng trên App ThanhHoa/Zalo Mini App; tự động che mờ khuôn mặt/biển số; tách riêng luồng CSGT; không đọc danh tính/biển số lên sóng phát thanh. |
| **Luật Báo chí & Chuẩn ITU-R BS.1770 / EBU R128** | Trách nhiệm pháp lý của cơ quan báo chí được cấp phép; kiểm duyệt nội dung nhạy cảm; chuẩn kỹ thuật độ ồn phát sóng. | Khóa duyệt cứng đối với tai nạn, ngập úng, cấm đường, thiên tai; công bố rõ nhãn `"Bản tin giao thông tự động"`; chuẩn hóa âm lượng `-23 LUFS` (FM) / `-16 LUFS` (số) và công tắc ngắt vật lý tại phòng máy. |
| **TT 14/2026 & TT 36/2026/TT-BKHCN** *(Hợp quy QCVN 2026–2031)* | Hợp quy thiết bị thu phát 4G LTE / Wi-Fi theo Phương thức 3 (5 năm); mốc bắt buộc áp dụng **`QCVN 86:2025/BKHCN`** từ `01/01/2027` cùng **`QCVN 117:2023/BTTTT`**. *(Lưu ý: `QCVN 134:2024/BTTTT` về SAR chỉ áp dụng thiết bị cầm tay/gần cơ thể, không áp dụng thiết bị lắp đặt cố định.)* | **Đã có minh chứng thực tế 2026–2031:** Nhà máy Tân Thanh Phương (Số 28 Cao Thắng, P. Hạc Thành, Thanh Hóa) đã được **Phúc Gia (`VICAS 123 - PRO`)** cấp **GCN `PGC-ICT-T447-261030`** (QĐ `26112601/QĐ-PGL`, `26/11/2026` – `25/11/2031`, Phương thức 3 `TT 14/2026/TT-BKHCN`, dấu **`CR / ICT-T447`**) cho thiết bị **`VNMAP ONE AI`** (`VNMAP®.AI`, xuất xứ Việt Nam), đạt trọn **05 QCVN**: `QCVN 54:2020/BTTTT`, `QCVN 65:2021/BTTTT`, `QCVN 112:2017/BTTTT`, **`QCVN 86:2025/BKHCN`** *(đạt trước hạn `01/01/2027`)* và **`QCVN 117:2023/BTTTT`** (6 băng tần LTE 1/3/5/8/40/41, `292/292` bài đo đạt). **Phạm vi minh bạch:** riêng mã cụm loa chuyên dụng (`VNMAP-AUDIO-IP4G`) kế thừa cùng nền tảng/nhà máy để hoàn tất CNHQ/CBHQ riêng ở GĐ 2; duy trì hiệu lực `ISO/IEC 27001:2022` và hoàn thiện hồ sơ `ISO 9001:2015` cập nhật trước mở thầu. |
| **NĐ 214/2025/NĐ-CP & NĐ 384/2026/NĐ-CP** | Ưu đãi đối với hàng hóa sản xuất trong nước trong lựa chọn nhà thầu (tính cả chi phí R&D phần mềm nội địa từ `01/01/2027`). | Thiết bị điều khiển biên `iNut Smartcity` mã `HS 8517.62` đã có hồ sơ chứng minh nguồn gốc Việt Nam với tỷ lệ **`VVC > 50%`**, giúp chủ đầu tư hưởng trọn chính sách ưu đãi hàng Việt công nghệ cao. |

> **Xác thực trực tuyến GCN Hợp quy (`PGC-ICT-T447-261030`):** Quý cơ quan có thể tra cứu trực tuyến hiệu lực chứng nhận qua mã QR chính thức của Tổ chức Chứng nhận Phúc Gia (`VICAS 123 - PRO`) tại `https://tracuu.phucgia.com.vn/pgc-ict-t447-261030.html` (QĐ `26112601/QĐ-PGL`, hiệu lực `26/11/2026` – `25/11/2031`, dấu hợp quy `CR / ICT-T447`, sản xuất tại Số 28 Cao Thắng, P. Hạc Thành, tỉnh Thanh Hóa). Chứng nhận này xác lập năng lực thực tế của nhà máy Phương thức 3 và nền tảng 4G LTE/Wi-Fi 2 băng tần cho thiết bị `VNMAP ONE AI`; từng mã thiết bị cụm loa chuyên dụng (`VNMAP-AUDIO-IP4G`) sẽ hoàn tất hồ sơ CNHQ/CBHQ riêng theo đúng quy định quản lý chất lượng sản phẩm hàng hóa nhóm 2.

### 7.4. Đề xuất Mô hình Đầu tư & Khung Cấu trúc Chi phí Minh bạch

Do đề xuất sơ bộ ngày `27/11/2026` chưa ấn định ngân sách và còn chờ khảo sát quy mô nút giao/camera/máy chủ hiện có, Liên danh kiến nghị mô hình tài chính linh hoạt, phù hợp quy định quản lý đầu tư ứng dụng CNTT hiện hành:

- **Giai đoạn 1A & 1B (Thí điểm 6 tháng) — Đề xuất mô hình `Thuê dịch vụ CNTT` theo `Nghị định 73/2019/NĐ-CP` và `Nghị định 82/2024/NĐ-CP`:**
  - *Ưu điểm vượt trội cho ngân sách tỉnh:* Rút gọn đáng kể thời gian chuẩn bị đầu tư so với dự án mua sắm tài sản công phức tạp, giúp hệ thống kịp lên sóng trong `90 ngày`; thanh toán dịch vụ gắn trực tiếp với **chỉ số chất lượng vận hành thực tế (`KPI/SLA`)**; chi phí trọn gói đã bao gồm phần mềm lõi, tích hợp, thiết bị mẫu đối chứng, cập nhật nâng cấp OTA và trực hỗ trợ kỹ thuật 24/7 tại Phường Hạc Thành.
  - *Tùy chọn linh hoạt:* Tỉnh có thể ký gói cơ bản theo **Phương án A** (tận dụng sự kiện IOC và camera AI có sẵn) và kích hoạt hạng mục bổ sung **Phương án B (`Edge AI Server`)** tính theo số lượng luồng camera cần phân tích.
- **Giai đoạn 2 & 3 (Mở rộng >2.200 cụm loa và Toàn tỉnh 166 xã/phường):** Chuyển tiếp mượt mà sang một trong hai hình thức tùy định hướng của UBND tỉnh: *(a) Thuê dịch vụ CNTT toàn tỉnh theo chu kỳ 3–5 năm* (tính theo số cụm loa quản lý & số kênh phát sóng); hoặc *(b) Dự án đầu tư công mua sắm thiết bị cụm loa IP chuẩn Made in Vietnam cho ~83% xã còn lại kết hợp hợp đồng bảo trì – vận hành và nâng cấp OTA định kỳ*.
- **Cấu trúc 4 nhóm hạng mục lập dự toán minh bạch (hoàn thiện số liệu chính xác sau 14 ngày khảo sát):**
  1. *Nhóm 1 — Thiết lập & Dịch vụ phần mềm lõi Trung tâm Phát thanh AI:* Lõi AI biên tập, Từ điển Thanh Hóa, `iNut Kokoro TTS` On-Premise, Tòa soạn duyệt tin `SLA ≤ 2 phút`, Bộ trộn 24/7, Sổ cái kiểm toán `SHA-256` và phân hệ `GĐ 1B` / Cổng liên thông `GĐ 2`.
  2. *Nhóm 2 — Tích hợp hệ thống & Tùy chọn AI Thị giác:* Kết nối API IOC, `iNut Camera Hub` (RaySharp/Dahua/Hikvision), tích hợp `App ThanhHoa` & `Zalo Mini App`; *(tùy chọn tách riêng)* Cụm `Edge AI Server` phân tích giao thông theo gói `10 / 30 / 50` luồng camera.
  3. *Nhóm 3 — Hạ tầng & Thiết bị phần cứng biên `Made in Vietnam`:* Bổ sung máy chủ GPU (nếu Trung tâm Dữ liệu Sở KH&CN chưa có sẵn GPU trống), `02 bộ` Cầu phát phòng máy FM `92,3 MHz`, `2–5 bộ` Smart LED mẫu và `5–10 cụm` loa IP chống bão đối chứng tại Phường Hạc Thành.
  4. *Nhóm 4 — Vận hành, Đào tạo, ATTT & Trực kỹ thuật 24/7:* Đào tạo biên tập viên/kỹ thuật viên, kiểm thử ATTT, tài liệu quy chế phối hợp và trực vận hành tại chỗ tại Thanh Hóa.

---

## Chương 8 — Kế hoạch Hành động 14 Ngày Đầu & Bộ 12 Câu hỏi Khảo sát Liên ngành

Để đưa đề xuất từ tài liệu kỹ thuật sang hành động thực chất mà không lãng phí thời gian chờ đợi, Liên danh đề xuất lộ trình khởi động **14 ngày khảo sát – kiểm chứng kỹ thuật (PoC)** và bộ 12 câu hỏi chuyên sâu phục vụ ngay buổi làm việc liên ngành đầu tiên.

### 8.1. Lịch trình Hành động 14 Ngày Đầu tiên

| Giai đoạn | Hạng mục công việc thực hiện | Đơn vị phối hợp | Kết quả đầu ra cụ thể |
| :--- | :--- | :--- | :--- |
| **Ngày 1 – 3** | Họp liên ngành khởi động; chốt 4 điểm chuẩn hóa nghiệp vụ; tiếp nhận tài liệu đặc tả API IOC và danh mục tuyến đường thí điểm. | Sở KH&CN; Báo & Đài PT-TH; CA tỉnh; Sở XD | Biên bản thống nhất phạm vi `GĐ 1A–1B` và danh sách đầu mối kỹ thuật 4 bên. |
| **Ngày 4 – 7** | Khảo sát thực địa tại Trung tâm IOC, phòng máy `FM 92,3 MHz` Báo & Đài PT-TH, một số nút giao P. Hạc Thành và mẫu cụm loa IP hiện hữu. | Liên danh INUT – TTP & Tổ kỹ thuật các đơn vị | Báo cáo khảo sát hạ tầng DC, giao diện ghép nối phòng máy FM và thực trạng camera/loa. |
| **Ngày 8 – 11** | Dựng bản chạy thử kỹ thuật (`PoC`): sinh thử 10 bản tin giao thông thực tế bằng `iNut Kokoro TTS` (có 20 địa danh Thanh Hóa), mô phỏng màn hình duyệt tin `≤ 2 phút` và luồng trộn phát sóng thử. | Liên danh INUT – TTP; Biên tập viên Báo & Đài PT-TH | Bản trình diễn nghe thực tế (audio + giao diện duyệt tin + luồng thử nghiệm) để Lãnh đạo đánh giá trực quan. |
| **Ngày 12 – 14** | Hoàn thiện Báo cáo Khảo sát, Hồ sơ Kiến trúc chi tiết, chốt chọn **Phương án A hay B** cho AI thị giác, bộ KPI chính thức và Dự toán chi tiết `GĐ 1A–1B`. | Liên danh INUT – TTP trình Sở KH&CN chủ trì tổng hợp | Hồ sơ hoàn chỉnh đủ điều kiện trình UBND tỉnh phê duyệt chủ trương triển khai. |

### 8.2. Bộ 12 Câu hỏi Khảo sát Kỹ thuật Dành cho Phiên Làm việc Liên ngành

#### Nhóm 1 — Dành cho Sở Khoa học và Công nghệ (Trung tâm IOC, Hạ tầng DC & App ThanhHoa)

- **Câu 1 — Thực trạng dữ liệu giao thông thời gian thực tại IOC:** Hiện tại phân hệ giao thông của IOC Thanh Hóa đã xuất sẵn API sự kiện (`mật độ, vận tốc, chiều dài hàng chờ` chu kỳ 1–5 phút và cảnh báo sự cố) hay chủ yếu mới tổng hợp luồng hình ảnh camera? *(Câu trả lời quyết định việc triển khai theo Phương án A hay bật ngay Phương án B — Edge AI Server.)*
- **Câu 2 — Năng lực hạ tầng máy chủ & Cấp độ ATTT mục tiêu:** Trung tâm Dữ liệu của tỉnh hiện có sẵn tài nguyên máy chủ GPU/vCPU trống để cấp phát cho cụm `iNut Kokoro TTS` và AI biên tập `On-Premise` không, hay cần đưa vào gói đầu tư/thuê? Hệ thống được định hướng phê duyệt hồ sơ ATTT **Cấp độ 2 hay Cấp độ 3**?
- **Câu 3 — Cơ chế tích hợp kênh số `App ThanhHoa` & `Zalo Mini App`:** Đơn vị vận hành `App ThanhHoa` hỗ trợ tích hợp trình phát audio trực tuyến (`CMAF-HLS`) và mô-đun chụp ảnh giữ GPS trực tiếp qua SDK/WebView theo quy trình nào, và tỉnh có sẵn pháp nhân Zalo OA để đăng ký mở `Zalo Mini App` ngay trong `GĐ 1A` không?

#### Nhóm 2 — Dành cho Công an tỉnh (CSGT) & Sở Xây dựng

- **Câu 4 — Danh mục tuyến thí điểm & chủng loại camera:** Đề nghị chốt danh sách nút giao, tuyến đường thí điểm (dự kiến Phường Hạc Thành, Đại lộ Lê Lợi, Võ Nguyên Giáp, tuyến Thanh Hóa – Sầm Sơn), tổng số camera liên quan, chủng loại hãng camera (`RaySharp`, `Dahua`, `Hikvision`, hãng khác) và quy định phân vùng mạng khi trích xuất ảnh chụp đối chứng sang Tòa soạn.
- **Câu 5 — Ngưỡng định lượng ùn tắc & Bảng tuyến thay thế phê duyệt cứng:** Đề nghị thống nhất định nghĩa định lượng thế nào là ùn tắc vừa/nặng theo từng trục đường, đồng thời cung cấp sớm danh mục các **tuyến đường thay thế an toàn** được phép gợi ý trên sóng phát thanh.
- **Câu 6 — Quy trình tách riêng luồng video vi phạm (`GĐ 1B`):** Đối với các đoạn video ghi nhận vi phạm giao thông do người dân gửi lên ở Giai đoạn 1B, Công an tỉnh yêu cầu chuyển tiếp qua API tự động vào hệ thống xử lý phạt nguội hiện hữu hay thông qua cổng quản trị phân quyền riêng?

#### Nhóm 3 — Dành cho Báo và Đài Phát thanh – Truyền hình Thanh Hóa

- **Câu 7 — Giao diện ghép nối phòng máy `FM 92,3 MHz` & khung giờ thí điểm:** Phòng máy phát sóng hiện sử dụng phần mềm playout và bàn trộn âm thanh chủng loại nào (ưu tiên ghép nối qua ngõ âm thanh cân bằng `XLR/AoIP`, hay nhận tệp tự động qua `Watch-folder`)? Khung giờ cụ thể dự kiến phát sóng thí điểm trên `FM 92,3 MHz` là khung nào?
- **Câu 8 — Chốt 4 quy chuẩn biên tập & kiểm duyệt:** Đài có thống nhất đưa câu dẫn chuẩn *"Bản tin giao thông tự động"* vào mở đầu, áp dụng mặc định chu kỳ thí điểm `15 phút / 60 phút` + chèn tin nóng, khóa duyệt cứng đối với tai nạn/ngập úng/cấm đường/thiên tai và cơ chế xác minh 2 tầng cho tin người dân không?
- **Câu 9 — Nguồn âm thanh nền cho luồng số liên tục 24/7:** Giữa các bản tin giao thông AI trên `App ThanhHoa` và `Zalo Mini App`, Đài định hướng tiếp sóng trực tiếp chương trình `FM 92,3 MHz` hiện hữu hay sử dụng một kênh nhạc nền riêng có bản quyền để Bộ trộn 24/7 tự động hạ nền và chèn bản tin?

#### Nhóm 4 — Dành cho Công tác Mở rộng Toàn tỉnh (`GĐ 2–3`) & Mô hình Đầu tư

- **Câu 10 — Hiện trạng `>2.200 cụm loa IP` & Hệ thống Thông tin Nguồn cấp tỉnh:** Hơn `2.200 cụm loa IP` hiện có tại `>17%` xã, phường đang sử dụng những hãng/nền tảng quản trị nào và Hệ thống Thông tin Nguồn cấp tỉnh đã có tài liệu API mở kết nối chưa để Liên danh thiết kế sớm bộ điều hợp đa hãng?
- **Câu 11 — Định hướng mô hình đầu tư cho `GĐ 1A–1B`:** Tỉnh dự kiến triển khai giai đoạn thí điểm theo hình thức **Thuê dịch vụ CNTT (`NĐ 73/2019` & `NĐ 82/2024`)**, đầu tư công hay kết hợp xã hội hóa để Liên danh xây dựng cơ cấu hồ sơ kỹ thuật – dự toán khớp đúng trình tự pháp lý?
- **Câu 12 — Lịch tổ chức phiên trình diễn kỹ thuật (`PoC`) sau 14 ngày:** Các cơ quan có thể cử tổ công tác kỹ thuật gồm 4 đầu mối (Sở KH&CN, Báo & Đài PT-TH, CA tỉnh, Sở XD) tham gia buổi nghe thử trực tiếp bản tin AI giọng `iNut Kokoro TTS` và kiểm chứng Cockpit duyệt tin vào cuối Tuần thứ 2 hay không?

---

> **Thông tin liên hệ kỹ thuật — Liên danh Đề xuất Giải pháp:**  
> **Công ty Cổ phần Đầu tư và Phát triển Công nghệ INUT** (MST `4401053694` · Doanh nghiệp Khoa học và Công nghệ) — Website: `https://inut.vn` · Hotline kỹ thuật: `0972.768.491`  
> **Đối tác Triển khai Địa phương tại Thanh Hóa:** Công ty Cổ phần Đầu tư Phát triển Công nghệ Tân Thanh Phương (MST `2800817718`) — Địa chỉ: Số 28 Cao Thắng, Phường Hạc Thành, Tỉnh Thanh Hóa.
