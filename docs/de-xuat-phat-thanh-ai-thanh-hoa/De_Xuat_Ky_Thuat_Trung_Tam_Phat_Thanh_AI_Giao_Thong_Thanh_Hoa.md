# Đề Xuất Kỹ Thuật: Trung Tâm Phát Thanh AI Giao Thông Tỉnh Thanh Hóa

> **Đặc tả kiến trúc 5 tầng, đánh giá 16 phân hệ, cây WBS, định biên nhân sự, hạ tầng – thiết bị và khung pháp lý 2026–2031** — Phục vụ thí điểm tại Phường Hạc Thành, các trục trọng điểm và mở rộng 166 xã, phường.

| Hạng mục | Thông tin kiểm soát |
| :--- | :--- |
| **Mã hồ sơ / Bản** | DXKT-TH-AIBC-2026-02 · Phiên bản **2.0** (06/12/2026) |
| **Liên danh đề xuất** | **Công ty CP ĐT & PT Công nghệ INUT** (MST 4401053694, DN KH&CN 03/DNKHCN — lõi AI, Truyền thanh thông minh, OEM Made in Vietnam) & **Công ty CP ĐT PT Công nghệ Tân Thanh Phương** (MST 2800817718 — Số 28 Cao Thắng, P. Hạc Thành, Thanh Hóa; ISO/IEC 27001:2022; GCN Hợp quy Phương thức 3 **PGC-ICT-T447-261030**) |
| **Cơ quan tiếp nhận** | Sở KH&CN; Báo và Đài PT-TH Thanh Hóa; Công an tỉnh (CSGT); Sở Xây dựng tỉnh Thanh Hóa |
| **Cơ sở tham chiếu** | Đề xuất sơ bộ 27/11/2026; TT 39/2020/TT-BTTTT; NĐ 49/2024/NĐ-CP; TT 14/2026/TT-BKHCN; NĐ 73/2019 & NĐ 82/2024/NĐ-CP |
| **Cam kết cốt lõi** | 100% xử lý dữ liệu & giọng nói AI nội tỉnh (**On-Premise**); mạng **iNut P2P** chỉ cài độc quyền trên thiết bị phần cứng iNut (tuyệt đối không cài trên PC/laptop/điện thoại) |

## Tóm tắt Điều hành

Liên danh INUT – Tân Thanh Phương triển khai **Trung tâm Phát thanh AI Giao thông** nội tỉnh trên hạ tầng thực chiến tại Thanh Hóa (**iNut VNMAP**, nhà máy hợp quy 2026–2031 tại P. Hạc Thành, **iNut Kokoro TTS** `0 VNĐ/ký tự`, **iNut Camera Hub**, **iNut P2P**). Lộ trình 4 giai đoạn bảo đảm **lên sóng thực tế sau 90 ngày**, chủ động hai phương án AI thị giác (**PA A**: API IOC + camera AI sẵn có; **PA B**: bổ sung **Edge AI Server**) và liên thông nguyên trạng **>2.200 cụm loa IP** hiện hữu.

| Giai đoạn | Thời gian | Định biên (FTE / NT) | Đầu ra kỹ thuật cốt lõi | Mô hình đầu tư |
| :--- | :--- | :--- | :--- | :--- |
| **GĐ 1A — Lõi Phát thanh AI** | Tuần 1–12 (3T) | PA A: **6,0 FTE** (18,0 NT); PA B: **7,5 FTE** (22,5 NT) | Lên sóng FM 92,3 MHz + luồng 24/7 App ThanhHoa & Zalo Mini App + API LED tại P. Hạc Thành & trục chính; SLA ≤ 2p; tùy chọn Edge AI Server. | **Thuê dịch vụ CNTT** (NĐ 73/2019 & 82/2024) gắn KPI/SLA |
| **GĐ 1B — Phản ánh 2 chiều** | Tuần 13–24 (3T) | PA A: **6,5 FTE** (19,5 NT); PA B: **7,0 FTE** (21,0 NT) | Mục 6.7: chụp/quay ≤ 30s giữ EXIF GPS, báo nhanh ASR, gộp điểm, tách vi phạm sang CSGT, che mờ NĐ 13/2023, phản hồi 4 bước & CTV. | Tiếp nối gói **Thuê dịch vụ CNTT** GĐ 1 (nghiệm thu 6T) |
| **GĐ 2 — >2.200 Loa & Thiên tai** | Tuần 25–36 (3T) | **5,5 FTE** (16,5 NT) | Multi-Vendor Gateway (SIP/RTP, HTTP/MQTT, TT 39/NĐ 49); CNHQ/CBHQ riêng mã loa; thiên tai theo xã, Sầm Sơn/Hải Tiến & LED VMS. | Thuê dịch vụ CNTT 3–5 năm theo cụm loa & kênh phát |
| **GĐ 3 — 166 Xã & Ô tô** | Tháng 10+ (4T) | **5,0 FTE** (20,0 NT) | Chuyển đổi ~83% xã còn lại sang loa IP Made in Vietnam; phân quyền bản tin 166 UBND xã/phường; nghe theo tuyến GPS trên ô tô. | Đầu tư công loa IP Made in Vietnam + thuê vận hành OTA |

---

## Phần 1 — Ánh xạ Yêu cầu Thanh Hóa & Giải pháp Khóa 4 Rủi ro Kỹ thuật

### 1.1. Ánh xạ Đầu bài Nghiệp vụ Thanh Hóa

| Hạng mục | Hiện trạng & Thông số đầu bài Thanh Hóa | Yêu cầu kỹ thuật & Chủ quản |
| :--- | :--- | :--- |
| **Dữ liệu & Camera** | **IOC** vận hành 20/03/2026 (**16 phân hệ**); camera AI CA tỉnh & **QĐ 502**; cảm biến mực nước, KTTV; thi công, đèn tín hiệu. | Chuẩn hóa API JSON 9 trường; chủ động PA A / PA B. Chủ quản: Sở KH&CN, CA tỉnh, Sở XD, BCH PCTT. |
| **Phát sóng & Kênh số** | Sóng **FM 92,3 MHz** & **TTV** (Báo & Đài PT-TH); **166/166 xã, phường** truyền thanh (**>17%** IP / **>2.200 cụm loa**); **App ThanhHoa (~105.000 lượt cài)** & Zalo OA. | Giữ thẩm quyền phát sóng của Báo & Đài PT-TH; liên thông toàn bộ loa IP đa hãng hiện hữu. |
| **Thí điểm (GĐ 1)** | Trung tâm **P. Hạc Thành** & trục chính: **Đại lộ Lê Lợi**, **Đại lộ Võ Nguyên Giáp**, **tuyến Thanh Hóa – Sầm Sơn**. | CA tỉnh & Sở XD chốt danh sách nút giao, ngưỡng ùn tắc và bảng tuyến thay thế cứng. |
| **4 loại bản tin & SLA** | **(1) Giao thông:** 6:15 & 16:15; 15p cao điểm (6:30–8:30, 16:30–18:30); 60p (6:00–22:00); chèn nóng ngay. **(2) Thiên tai:** lặp đến hết lệnh. **(3) Cơ sở (GĐ 3):** 166 xã. **(4) Du lịch (GĐ 2):** Sầm Sơn, Hải Tiến. | **30–60s**, 5 phần, ≤ 3 sự kiện, có tuyến tránh, cấm đọc biển số/danh tính; tổng trễ **≤ 2 phút**; lưu 100% log duyệt. |
| **Mục 6.7 (2 chiều)** | Ảnh, video **≤ 30s**, **báo nhanh giọng nói**, camera hành trình; đọc GPS/giờ, gộp điểm, lọc ảnh cũ, ẩn danh mặt/biển số, tách vi phạm sang CSGT (cấm phát sóng), hỏi ngược, phản hồi 4 trạng thái, CTV. | Triển khai trọn gói ở **GĐ 1B** (Tuần 13–24) để bảo vệ mốc lên sóng lõi 90 ngày của GĐ 1A. |

### 1.2. Giải pháp Khóa 4 Mâu thuẫn & Bẫy Kỹ thuật trong Hồ sơ Sơ bộ (27/11/2026)

| Mâu thuẫn / Bẫy kỹ thuật | Rủi ro vận hành & tiến độ | Giải pháp khóa cứng trong Thiết kế v2.0 |
| :--- | :--- | :--- |
| **1. Dồn Mục 6.7 vào 90 ngày & lệch mốc LED/tần suất** | ASR ven đường, che mờ video và tách luồng CSGT dễ làm vỡ mốc 90 ngày; bản gốc lẫn 5–15p vs 15/60p và LED ở cả GĐ 1 & GĐ 2. | Tách **GĐ 1A** (90 ngày lên sóng) và **GĐ 1B** (90 ngày Mục 6.7); lịch tham số động (mặc định 15/60p, đổi được 5/10/30p); **GĐ 1A** xuất API LED + lắp 2–5 điểm mẫu, **GĐ 2** nối toàn bộ VMS. |
| **2. Zalo OA chat xóa EXIF GPS & không phát 24/7** | Zalo chat tự nén xóa sạch EXIF GPS/giờ chụp (vô hiệu lọc ảnh cũ) và không phát radio liên tục 24/7. | Triển khai **Zalo Mini App** cùng **App ThanhHoa**: nhúng player CMAF-HLS/Icecast 24/7 và chụp/quay ≤ 30s **trực tiếp trong app** để ký giữ EXIF GPS + timestamp gốc (tách ảnh thư viện sang hàng duyệt riêng). |
| **3. Khoảng trống im lặng trên luồng 24/7** | Bản tin 30–60s cách nhau 15–60p làm luồng số 24/7 chết sóng giữa hai bản tin. | **Continuous Playout Mixer 24/7**: nền FM 92,3/nhạc bản quyền + ducking (-14 dB) + jingle + AI cut-in + **Silence Detector** chuyển dự phòng < 2s. |
| **4. Mâu thuẫn duyệt tin vs "2–3 tin tự tin cậy" & nhãn AI** | Tự phát tin tai nạn/ngập qua 2–3 phản ánh không camera rủi ro pháp lý; kịch bản mẫu sót nhãn "bản tin tự động". | **Xác minh 2 tầng:** (a) điểm mù + ùn tắc nhẹ ≥ 2–3 tài khoản định danh/10p → nháp ưu tiên duyệt 1 chạm; (b) tai nạn/ngập/cấm đường/thiên tai **khóa duyệt cứng** bắt buộc camera/CSGT/Sở XD + BTV. Khóa nhãn *"Bản tin giao thông tự động"* vào Phần 1. |

---

## Phần 2 — Năng lực Nền tảng Đã Có Sẵn Phục vụ Trực tiếp Bài toán

| Trụ cột nền tảng | Minh chứng thực chiến & Thông số đã kiểm chứng | Vai trò trực tiếp trong dự án |
| :--- | :--- | :--- |
| **1. iNut VNMAP Truyền thanh Thông minh** | Đang chạy tại Thanh Hóa: trạm chuẩn **P. Quảng Phú (Đài 116)**, trụ sở & nhà máy **Tân Thanh Phương (28 Cao Thắng, P. Hạc Thành)**, thương mại **>177 gói bản quyền iNut Manager Prime** & **~300 thiết bị điều khiển biên ARM64**. Bản đồ GIS nghe kiểm tra từng cụm loa, phân cấp Tỉnh–Xã–Cụm–Thiết bị, Proof-of-Play & 10 công cụ AI có khóa khẩn cấp. | Xương sống quản trị 166 xã/phường, bản đồ điểm nóng – cụm loa và nền mở rộng Cổng liên thông đa hãng loa IP (GĐ 2–3). |
| **2. Phần cứng biên Made in Vietnam & GCN Hợp quy 2026–2031 (PGC-ICT-T447-261030)** | ARM64 xuất xứ Việt Nam (**HS 8517.62, VVC > 50%**), DAC 24-bit, LAN/Wi-Fi/4G LTE, 9–36 VDC, chống sét 6 kV/10 kA; **lưu lịch ngoại tuyến 48h**, **ghi âm 24/7**, **đo dòng CT Ampe** & **kiểm chứng âm thanh loa FFT**. **GCN PGC-ICT-T447-261030** (QĐ 26112601/QĐ-PGL, **26/11/2026–25/11/2031**, Phúc Gia **VICAS 123 - PRO**, Phương thức 3 **TT 14/2026/TT-BKHCN**, tem **CR / ICT-T447**) cấp cho nhà máy Tân Thanh Phương (P. Hạc Thành) & thiết bị **VNMAP ONE AI** (VNMAP®.AI, Việt Nam, EA6521QF + SIMCom A7680C-LANV), đạt trọn **5 QCVN**: QCVN 54:2020, 65:2021, 112:2017/BTTTT, **QCVN 86:2025/BKHCN** *(trước hạn 01/01/2027)* & **QCVN 117:2023/BTTTT** (6 băng tần LTE 1/3/5/8/40/41, **292/292 bài đo đạt**). | Hạt nhân Cầu FM 92,3 MHz, Bộ LED và cụm loa mẫu chống bão P. Hạc Thành (GĐ 1A). **Ranh giới minh bạch:** GCN cấp trực tiếp cho **VNMAP ONE AI** & nhà máy P. Hạc Thành; mã cụm loa **VNMAP-AUDIO-IP4G** kế thừa nền tảng hoàn tất CNHQ/CBHQ riêng theo model ở GĐ 2. |
| **3. iNut Kokoro TTS, iNut ASR & AI Router** | **14 giọng đọc Việt tự nhiên** (6 nữ, 8 nam), tổng hợp **1–3s/bản tin**, chạy On-Premise **0 VNĐ/ký tự**; động cơ **iNut ASR** tiếng Việt có VAD; bộ định tuyến AI đa mô hình kèm lớp đối chiếu cứng chống ảo giác. | Tổng hợp giọng đọc tức thời tại DC Sở KH&CN (GĐ 1A) & nhận dạng báo nhanh giọng nói ven đường (GĐ 1B). |
| **4. iNut Camera Hub & Edge NVR Đa hãng** | Quản lý camera **RaySharp, Dahua/KBVision, Hikvision, Tiandy, TVT**; sẵn adapter sự kiện AI **RaySharp**, mở rộng nhanh **Dahua/Hikvision IVS/ISAPI**; phát **WebRTC / CMAF-HLS** độ trễ thấp; Edge NVR siêu nhẹ (**~13 MB RAM**). | Đưa snapshot/video vào Cockpit duyệt tin (GĐ 1A); làm tầng thu luồng cho PA A và cụm Edge AI Server (PA B). |
| **5. iNut P2P Hardware Mesh & Smart LED** | Đường hầm mã hóa **STCP/SUDP** (mTLS/HMAC-SHA256) xuyên NAT/4G không cần IP tĩnh/mở cổng ngoài; chịu tải **5.000 thiết bị / 18.000 kênh**; kiểm toán **SHA-256**; sẵn **Bộ chuyển tiếp Phát thanh – Truyền hình sang Smart LED**. | Kết nối bảo mật Cầu FM, Bộ LED, cụm loa IP & trạm biên về DC (**chỉ chạy trên phần cứng iNut**, cấm cài trên PC/laptop/điện thoại). |

> **Tra cứu QR Hợp quy 2026–2031 (Phúc Gia VICAS 123 - PRO · Tem CR / ICT-T447):** Xác thực trực tuyến GCN **PGC-ICT-T447-261030** (26/11/2026–25/11/2031) tại: https://tracuu.phucgia.com.vn/pgc-ict-t447-261030.html

---

## Phần 3 — Đặc tả Kiến trúc Kỹ thuật 5 Tầng

```text
KIẾN TRÚC 5 TẦNG — PHÁT THANH AI GIAO THÔNG THANH HÓA

[T1] THU NHẬN & THỊ GIÁC: PA A (IOC 9 trường + Cam AI) ·
     PA B (Edge AI Server) · CSGT/Sở XD/KTTV · 1B App/Zalo
       |
       v
[T2] AI BIÊN TẬP & KOKORO TTS ON-PREMISE: Grounding 0% ảo
     giác · Tuyến cứng · Từ điển TH · 5 phần (30–60s) · LUFS
       |
       v
[T3] TÒA SOẠN DUYỆT <= 2p & SHA-256: Cockpit 1 chạm (Cam +
     TTS) · Khóa duyệt cứng · Auto-Expiry · Sổ cái 6 trường
       |
       v
[T4] TRỘN 24/7 + CẦU FM 92,3 + ĐA KÊNH SỐ: Mixer Ducking ·
     02 Cầu FM (DAC 24b, Kill-Switch <1s) · HLS · API LED
       |
       v
[T5] MULTI-VENDOR GATEWAY & MẠNG BIÊN: VNMAP + SIP/RTP +
     HTTP/MQTT (TT39/NĐ49) · iNut P2P (CHỈ PHẦN CỨNG iNut)
```

### 3.1. Tầng 1 — Thu nhận Dữ liệu & AI Thị giác Giao thông (PA A vs PA B)

**Schema JSON 9 trường IOC API** (`HTTPS REST/JSON TLS 1.3`, pull `1–5 phút` + webhook khẩn `< 3 giây`):

| Trường JSON | Kiểu & Ràng buộc | Giá trị chuẩn hóa & Ví dụ Thanh Hóa |
| :--- | :--- | :--- |
| **1. ma_su_kien** | String (UUID/Unique) | Mã định danh duy nhất (IOC-TH-20261206-0042), chống trùng lặp. |
| **2. loai** | Enum (7 nhóm) | un_tac, tai_nan, ngap_ung, thi_cong, cam_duong, den_hong, thien_tai. |
| **3. muc_do** | Enum (1–4) | 1 Nhẹ · 2 Trung bình · 3 Nặng · 4 Khẩn cấp (chèn nóng ngay). |
| **4. toa_do_ten_duong** | Object (lat, lon, ten, moc) | {lat: 19.8067, lon: 105.7764, ten: "Đại lộ Lê Lợi", moc: "Ngã tư Phú Sơn"}. |
| **5. huong** | String chuẩn hóa | Chiều lưu thông cụ thể ("Hướng P. Hạc Thành đi Sầm Sơn"). |
| **6. bat_dau** | ISO-8601 (+07:00) | Thời điểm phát sinh hoặc camera/cảm biến xác nhận đầu tiên. |
| **7. du_kien_ket_thuc** | ISO-8601 / Nullable | Dự kiến thông tuyến; căn cứ tính Auto-Expiry tự gỡ tin cũ. |
| **8. nguon** | Enum chuẩn | IOC_AI, CAMERA_CA, CSGT_NHAP, SO_XD, KTTV_PCTT, CONG_DAN_1B. |
| **9. trang_thai_xac_minh** | Enum (3 mức) | da_xac_minh (IOC/CSGT/Sở XD) · cho_xac_minh · da_giai_toa. |

**So sánh thông số thực thi PA A vs PA B:**

| Thông số | Phương án A — IOC & Camera AI sẵn có | Phương án B — Cụm Edge AI Server tại biên/DC |
| :--- | :--- | :--- |
| **Kiến trúc thu nhận** | API 9 trường IOC + sự kiện AI trên camera (**RaySharp** sẵn có; mở rộng adapter **Dahua/Hikvision IVS/ISAPI**) + form nhập nhanh CSGT/Sở XD. | **iNut Camera Hub** cấp luồng RTSP (H.264/H.265) vào **Edge AI Server** phát hiện/bám vết đa lớp (ô tô, tải, khách, xe máy) theo vùng ROI từng chiều. |
| **Chỉ tiêu & Hiệu năng** | Độ trễ nhận sự kiện **< 5 giây**; không cần GPU thị giác riêng; chỉ tiêu phụ thuộc phân hệ IOC hiện có. | Tự đo 6 chỉ tiêu: **mật độ**, **tốc độ TB**, **chiều dài hàng chờ**, **dừng đỗ > 10p**, **ngược chiều**, **ngập úng**; **1080p@10–15fps**, 2× L4 / 1× L40S gánh **30–50 luồng**, suy luận **< 200 ms**, xuất chuẩn 9 trường + snapshot. |

### 3.2. Tầng 2 — AI Biên tập Chống Ảo giác & iNut Kokoro TTS On-Premise

- **Grounding cứng (`0%` ảo giác) & Tuyến thay thế:** Cổng kiểm định tất định đối chiếu 100% tên đường, hướng, thời gian, nguyên nhân với JSON nguồn; lọc tuyệt đối biển số/họ tên cá nhân; **cấm LLM tự bịa đường vòng** — chỉ chọn tuyến tránh từ **Bảng định tuyến thay thế CSGT/Sở XD phê duyệt cứng**; tự động chuyển **Template Fallback** nếu sai lệch hoặc timeout `> 4s`.
- **Từ điển Thanh Hóa & Khuôn bản tin 5 phần (`30–60s`, ≤ 3 điểm nóng):** Từ điển **≥ 300 địa danh/viết tắt** (QL1A, CSGT, TNGT, km/h, P. Hạc Thành, P. Quảng Phú, Cầu Nguyệt Viên, Ngã tư Phú Sơn…) đạt phát âm đúng `≥ 98%`. Khuôn 5 phần: *(1) Mở đầu khóa nhãn* *"Bản tin giao thông tự động lúc [giờ] phút, Báo và Đài PT-TH Thanh Hóa thực hiện"* → *(2) ≤ 3 điểm nóng (đường, hướng, mốc, nguyên nhân)* → *(3) Tuyến thay thế cứng* → *(4) 1–2 tuyến chính thông thoáng* → *(5) Câu kết giờ bản tin sau*; kèm chuỗi LED `≤ 80` ký tự.
- **Chuẩn âm thanh `iNut Kokoro TTS`:** Cụm `8 tiến trình` nội tỉnh (`1–3s/bản tin`, `0 VNĐ/ký tự`), chuẩn **EBU R128 / ITU-R BS.1770**: **`-23 LUFS` (≤ -1 dBTP)** cho phòng máy FM 92,3 MHz và **`-16 LUFS` (≤ -1 dBTP)** cho luồng số App/Zalo.

### 3.3. Tầng 3 — Tòa soạn AI Duyệt tin SLA ≤ 2 phút & Kiểm toán SHA-256

| Nhóm sự kiện | Cơ chế duyệt | Ngưỡng SLA & Hết hạn | Yêu cầu xác thực |
| :--- | :--- | :--- | :--- |
| **Ùn tắc vừa/nặng (IOC), dừng > 10p, thi công, đèn hỏng** | Tự động có **Veto Window 20–30s** (BTV chặn nếu cần) | Tổng trễ **≤ 120s**; Auto-Expiry sau **10 phút** | Đối chiếu nguồn IOC/Sở XD + snapshot camera |
| **Tai nạn, ngập sâu, cấm đường, toàn bộ thiên tai** | **Khóa duyệt cứng** (CSDL & mã nguồn — cấm tự phát) | Duyệt 1 chạm **≤ 45s**; ưu tiên đỉnh hàng đợi | Bắt buộc camera hiện trường hoặc CSGT/Sở XD/PCTT |
| **Phản ánh công dân (GĐ 1B)** | **Xác minh 2 tầng** (ùn tắc nhẹ ≥ 2–3 tin/10p → nháp ưu tiên; nhóm nhạy cảm → khóa cứng) | Tiếp nhận **≤ 3p**; xác minh **≤ 10p** | Tách video vi phạm sang CSGT; không lên hàng sóng |
| **Chính quyền cơ sở (GĐ 3)** | Phân quyền duyệt **166 UBND xã/phường** theo địa bàn | Theo lịch định kỳ từng xã/phường | Tài khoản 2FA gắn mã đơn vị hành chính |

- **Cockpit 1 chạm & Sổ cái 6 trường SHA-256:** Màn hình duy nhất tích hợp đếm ngược SLA 120s, sửa từng câu (dựng TTS lại câu sửa < 2s), snapshot & xem nhanh camera (WebRTC/HLS), nghe thử audio sẵn và Auto-Expiry. Chuỗi băm bất biến *current_hash = SHA256(prev_hash || payload)* gồm **6 trường**: *(1)* JSON sự kiện nguồn, *(2)* snapshot/clip camera đối chứng, *(3)* lịch sử chỉnh sửa (diff), *(4)* tài khoản 2FA/SSO & dấu thời gian duyệt, *(5)* tệp audio phát sóng thực tế + LUFS, *(6)* mã băm SHA-256 liên kết bản ghi liền trước.

### 3.4. Tầng 4 — Bộ trộn 24/7, Cầu FM 92,3 MHz, Kênh số & Mục 6.7 (GĐ 1B)

- **Continuous Playout Mixer 24/7:** Lõi Liquidsoap / Go+FFmpeg dự phòng nóng (Active/Standby) + **Silence Detector** chuyển nguồn dự phòng `< 2s`: *Nền 24/7 (FM 92,3 MHz / nhạc bản quyền) → Ducking (-14 dB, fade 500 ms) → Intro Jingle (1,5s) → Bản tin AI (-23 / -16 LUFS) → Outro Jingle (1,5s) → Trả nền → Cầu FM + Luồng CMAF-HLS/Icecast 24/7*.
- **Cầu phát Phòng máy FM 92,3 MHz (`02 bộ` Chính + Dự phòng):** ARM64 Made in Vietnam, **DAC 24-bit**, ngõ ra **XLR cân bằng (+4 dBu) / AoIP / Watch-folder**, `-23 LUFS`, bắt buộc **Công tắc ngắt cơ khí vật lý (Physical Kill-Switch)** cách ly tín hiệu AI về sóng truyền thống `< 1 giây`.
- **Kênh số (`GĐ 1A`) & Mục 6.7 (`GĐ 1B`):** Trình phát CMAF-HLS/Icecast (`-16 LUFS`) nhúng **App ThanhHoa & Zalo Mini App** + Push/ZNS khẩn. Ở `GĐ 1B`: *(1)* Chụp/quay `≤ 30s` trực tiếp trong app khóa **EXIF GPS + dấu thời gian gốc** (ảnh thư viện/camera hành trình sang hàng duyệt riêng) + nút báo nhanh giọng nói **iNut ASR** phương ngữ Thanh Hóa; *(2)* Gộp điểm bán kính `200–300 m / 10p` & lọc tin giả; *(3)* **Tách riêng video vi phạm sang cổng CSGT** (cấm phát sóng) + tự động che mờ khuôn mặt/biển số (`NĐ 13/2023`); *(4)* **Hỏi ngược tiết kiệm pin** qua Push tự nguyện mạng **CTV giao thông** theo tuyến quen (không chạy GPS nền) + cảnh báo dừng xe an toàn; *(5)* **Phản hồi 4 trạng thái** (*Tiếp nhận → Xác minh → Phát tin/Điều động → Khắc phục*) & vinh danh CTV.

### 3.5. Tầng 5 — Multi-Vendor IP Speaker Gateway & Mạng Phần cứng iNut P2P

- **Liên thông đa hãng `>2.200 cụm loa IP` (`GĐ 2`):** Mở rộng trên `iNut VNMAP` hỗ trợ 3 chuẩn: *(1)* Bản địa **iNut VNMAP** (Offline 48h, ghi âm 24/7, CT Ampe, FFT); *(2)* **SIP/RTP & Multicast RTP** tới loa còi IP thương mại; *(3)* **HTTP/MQTT API & Hệ thống Thông tin Nguồn cấp tỉnh** đáp ứng ưu tiên 3 cấp TW–Tỉnh–Xã theo **TT 39/2020/TT-BTTTT** & **NĐ 49/2024/NĐ-CP**.
- **Ranh giới bảo mật cứng `iNut P2P`:** `iNut P2P Hub` đặt tại DC Sở KH&CN; client `iNut P2P` **CHỈ cài và chạy độc quyền trên thiết bị phần cứng iNut** (Cầu FM, Bộ LED, Cụm loa IP, Trạm biên camera) — **tuyệt đối không cài trên PC, laptop hay điện thoại** (người dùng chỉ thao tác qua Web HTTPS `2FA/SSO`).

---

## Phần 4 — Ma trận 16 Phân hệ: Hiện trạng, Độ Khó & Công sức (M01–M16)

> **Khẳng định khả thi 100%:** Liên danh làm chủ toàn bộ **16/16 phân hệ**; độ khó tập trung ở **6 phân hệ mức Cao** (M03, M07, M11, M12, M13, M16), không có điểm nghẽn R&D ngoài tầm kiểm soát khi bố trí đúng định biên tại Phần 6.

### 4.1. Ma trận Chi tiết 16 Phân hệ (GĐ 1A → GĐ 3)

| Phân hệ & Giai đoạn | Hiện trạng | Độ khó | Công sức | Giải pháp thực thi & Khóa rủi ro |
| :--- | :--- | :--- | :--- | :--- |
| **M01 — API IOC 9 trường & Form CSGT/SXD** (1A) | Mới 20% | Trung bình | 4 TN | Lớp thích ứng JSON 9 trường + nhập 1 chạm + giả lập chạy song song. |
| **M02 — Camera Hub & AI Dahua/Hik** (1A · PA A) | Mở rộng 70% | Trung bình | 5 TN | Kế thừa RaySharp AI + WebRTC/HLS; thêm adapter IVS/ISAPI; chốt VLAN. |
| **M03 — Edge AI Server Thị giác** (1A/1B · PA B) | Mới 15% | **Cao** | 14 TN | Nối RTSP Camera Hub; 30–50 luồng 1080p@10–15fps; hiệu chuẩn ngày/đêm/mưa. |
| **M04 — AI Biên tập, Từ điển & Tuyến cứng** (1A) | Mở rộng 45% | Trung bình | 6 TN | Grounding 0% ảo giác + Fallback; ≥ 300 địa danh TH & tuyến tránh cứng. |
| **M05 — Kokoro TTS On-Prem & EBU R128** (1A) | Mở rộng 75% | Thấp | 3 TN | Cụm 8 tiến trình nội tỉnh (0 VNĐ/ký tự), hàng đợi CMS, chuẩn -23/-16 LUFS. |
| **M06 — Tòa soạn Duyệt ≤ 2p & SHA-256** (1A) | Mới 30% | Trung bình | 8 TN | Cockpit 1 chạm (SLA + snapshot + nghe thử TTS) + khóa cứng + sổ cái 6 trường. |
| **M07 — Bộ trộn Playout 24/7** (1A) | Mới 25% | **Cao** | 7 TN | Liquidsoap/Go+FFmpeg HA, Silence Detector < 2s; thử tải liên tục 72h. |
| **M08 — Cầu FM 92,3 MHz (DAC 24b + Switch)** (1A) | Mở rộng 65% | Trung bình | 4 TN | 02 bộ ARM64 Made in Vietnam (Chính + Dự phòng), XLR/AoIP/Watch-folder, ngắt < 1s. |
| **M09 — App ThanhHoa, Zalo Mini & API LED** (1A) | Mở rộng 40% | Trung bình | 6 TN | CMAF-HLS/Icecast nhúng App & Zalo Mini; xuất API chuỗi LED ≤ 80 ký tự. |
| **M10 — Bản đồ GIS & Điều phối VNMAP** (1A: 2 · 2: 4) | Mở rộng 65% | Trung bình | 6 TN | GĐ 1A lớp tuyến nóng & cam (2 TN); GĐ 2 phân vùng tự động cụm loa xã (4 TN). |
| **M11 — Phản ánh 2 chiều: EXIF, Gộp, CSGT** (1B) | Mới 15% | **Cao** | 12 TN | Chụp/quay ≤ 30s giữ EXIF GPS; gộp 200–300m/10p; tách CSGT; đẩy CTV. |
| **M12 — iNut ASR Báo nhanh & Che mờ NĐ 13** (1B) | Mở rộng 35% | **Cao** | 9 TN | ASR luồng ngắn lọc ồn + phương ngữ TH; che mờ mặt/biển số tự động. |
| **M13 — Multi-Vendor Loa IP (SIP/HTTP/TT39)** (2) | Mới 30% | **Cao** | 10 TN | Lớp đa giao thức trên VNMAP nối >2.200 loa đa hãng & Hệ thống TT Nguồn. |
| **M14 — Firmware Loa Chống bão (48h/CT/FFT)** (2) | Mở rộng 80% | Thấp | 4 TN | Đồng bộ CT Ampe, phổ FFT và lưu lịch 48h trên thiết bị nối iNut P2P phần cứng. |
| **M15 — Thiên tai, Du lịch & LED VMS** (2) | Mở rộng 55% | Trung bình | 7 TN | Tích hợp KTTV/mực nước phát đúng xã; Sầm Sơn/Hải Tiến; nối LED VMS. |
| **M16 — Chính quyền 166 Xã & Nghe Ô tô** (3) | Mới 30% | **Cao** | 14 TN | Phân quyền duyệt 166 UBND xã/phường; chế độ lái xe ưu tiên bản tin GPS ô tô. |

### 4.2. Tổng hợp Công sức Theo Giai đoạn (Khớp 100% Bảng 4.1)

| Giai đoạn | Hiện trạng sẵn / Mở rộng / Mới | Công sức kỹ thuật thuần | Độ khó | Điều kiện thành công |
| :--- | :--- | :--- | :--- | :--- |
| **GĐ 1A — PA A** (IOC + Cam AI) | 40% / 30% / 30% | **45 TN** (M01, M02, M04–M09 & M10 lõi 2 TN) | TB – Cao | Chốt sớm quy chế & điểm nối phòng máy FM 92,3 MHz. |
| **GĐ 1A — PA B** (+ Edge AI) | 32% / 25% / 43% | **59 TN** (PA A + 14 TN M03) | **Cao** | Cấp luồng camera mẫu 24/7 từ Tuần 2 để hiệu chuẩn. |
| **GĐ 1B — Mục 6.7 (2 chiều)** | 15% / 25% / 60% | **21 TN** (M11, M12) | **Cao** | Phối hợp App ThanhHoa & duyệt Zalo Mini App. |
| **GĐ 2 — >2.200 Loa & Thiên tai** | 55% / 30% / 15% | **25 TN** (M10 mở rộng 4 TN + M13–M15) | TB – Cao | Khảo sát sớm hãng loa IP & API Hệ thống TT Nguồn. |
| **GĐ 3 — 166 Xã & Ô tô** | 45% / 25% / 30% | **14 TN** phần mềm (M16 + phần cứng theo lô) | TB – Cao | Lộ trình vốn chuyển đổi ~83% xã sang loa IP. |
| **TỔNG (16 phân hệ · 6 Cao)** | Kế thừa lõi iNut tối ưu chi phí | **105 TN (PA A) / 119 TN (PA B)** | Khả thi 100% | M10 tách 2+4 TN; PM/QA/ATTT/hiện trường tại Phần 6. |

---

## Phần 5 — Cây WBS, Lịch biểu Nghiệm thu & Bộ 9 KPI Thí điểm

### 5.1. Cây Phân rã Công việc Tổng thể (WBS)

```text
CÂY WBS TỔNG THỂ — PHÁT THANH AI GIAO THÔNG THANH HÓA

1.0 GĐ 1A: LÊN SÓNG LÕI GIAO THÔNG (TUẦN 1–12 · 90 NGÀY)
  |-- 1.1 Khảo sát, chốt 4 chuẩn hóa & cài DC (T1–T2)
  |-- 1.2 API IOC 9 trường + Cam Hub + [PA B] Edge AI (T2–T7)
  |-- 1.3 Từ điển TH + Tuyến cứng + AI + Kokoro TTS (T3–T7)
  |-- 1.4 Cockpit <= 2p + Khóa cứng + Sổ cái SHA-256 (T4–T8)
  |-- 1.5 Mixer 24/7 + 02 Cầu FM + App/Zalo + Mẫu (T5–T9)
  '-- 1.6 Thử tải 72h + ATTT + Shadow 14d + Lên sóng (T9–T12)
2.0 GĐ 1B: TƯƠNG TÁC 2 CHIỀU NGƯỜI DÂN (TUẦN 13–24)
  |-- 2.1 Chụp/quay <= 30s giữ EXIF + Tách CSGT (T13–T17)
  '-- 2.2 Gộp điểm + ASR giọng TH + Che mờ + CTV (T15–T24)
3.0 GĐ 2: LIÊN THÔNG >2.200 LOA IP & THIÊN TAI (TUẦN 25–36)
  |-- 3.1 Multi-Vendor Gateway (SIP/HTTP/TT39-NĐ49) (T25–T31)
  '-- 3.2 FW 48h/CT/FFT + CNHQ loa + PCTT/LED VMS (T25–T36)
4.0 GĐ 3: PHỦ SÓNG 166 XÃ/PHƯỜNG & Ô TÔ (TỪ THÁNG 10+)
  '-- 4.1 Chuyển ~83% xã IP + 166 UBND duyệt + Chế độ ô tô
```

### 5.2. Lịch biểu Mốc Triển khai & Sản phẩm Bàn giao

| GĐ / Mã | Mốc | Sản phẩm bàn giao (Deliverables) | Cổng nghiệm thu |
| :--- | :--- | :--- | :--- |
| **1A (1.1)** | T1–T2 | Biên bản chốt 4 chuẩn hóa; HLD/LLD; môi trường DC Sở KH&CN. | 4 cơ quan ký chốt phạm vi & tuyến thí điểm. |
| **1A (1.2)** | T2–T7 | API IOC 9 trường + Form CSGT/SXD; Camera Hub; *(PA B)* Edge AI Server. | Nhận sự kiện < 5s; đạt ngưỡng chính xác cam kết. |
| **1A (1.3)** | T3–T7 | Từ điển ≥ 300 địa danh TH; Bảng tuyến cứng; AI 5 phần + Kokoro TTS. | Phát âm đúng ≥ 98% trên 50 kịch bản; 0 ảo giác. |
| **1A (1.4)** | T4–T8 | Cockpit 1 chạm (SLA + snapshot + TTS); Khóa cứng; Sổ cái SHA-256. | BTV duyệt tin nóng TB ≤ 45s; tổng trễ ≤ 120s. |
| **1A (1.5)** | T5–T9 | Mixer 24/7; 02 Cầu FM (Kill-Switch); App/Zalo Mini; 2–5 LED & 5–10 loa mẫu. | Kill-Switch < 1s; luồng số chạy 72h không rớt. |
| **1A (1.6)** | T9–T12 | Báo cáo tải/ATTT; SOP; đào tạo BTV/KT; Shadow Broadcast 14 ngày. | Đạt 100% KPI lõi → **Lên sóng FM 92,3 & kênh số**. |
| **1B (2.1–2.2)** | T13–T24 | Chụp/quay ≤ 30s giữ EXIF GPS; tách CSGT; gộp điểm; ASR TH; che mờ; CTV. | 100% giữ GPS; 0 vi phạm lọt sóng; đạt 9/9 KPI. |
| **2 (3.1–3.2)** | T25–T36 | Multi-Vendor Gateway (SIP/RTP, HTTP/MQTT, TT39/NĐ49); FW 48h/CT/FFT & CNHQ/CBHQ riêng **VNMAP-AUDIO-IP4G**; thiên tai, Sầm Sơn/Hải Tiến, LED VMS. | Phát đúng xã tới >2.200 loa hiện hữu; diễn tập thiên tai đạt 100% khóa duyệt & phân vùng. |
| **3 (4.1)** | T10+ | Loa IP Made in Vietnam cho ~83% xã còn lại; phân quyền 166 xã; chế độ ô tô. | 100% xã quản trị thống nhất; cảnh báo đúng tuyến GPS. |

### 5.3. Bộ 9 Chỉ số KPI Nghiệm thu Giai đoạn Thí điểm

| TT | Chỉ số KPI | Ngưỡng mục tiêu đề xuất | Cơ chế đo tự động |
| :--- | :--- | :--- | :--- |
| **1** | **Độ chính xác AI** | Sửa lớn **< 15%** sau 30 ngày; **0** sai sự thật / lộ dữ liệu cá nhân. | Diff sổ cái SHA-256 & phản hồi thính giả. |
| **2** | **Độ kịp thời (SLA)** | **≥ 95%** sự kiện xác minh lên sóng App/Zalo **≤ 120s** (≤ 2 phút). | Chênh lệch dấu thời gian xác minh → phát. |
| **3** | **Bao phủ sự kiện** | **≥ 90%** sự kiện đạt ngưỡng IOC/CSGT phản ánh đúng khung giờ. | Đối chiếu log API IOC với log phát sóng. |
| **4** | **Sử dụng kênh số** | Đạt tăng trưởng lượt nghe/theo dõi theo quý trên App & Zalo Mini. | Bộ đếm phiên nghe HLS/Icecast theo giờ. |
| **5** | **Hài lòng thính giả** | **≥ 80%** đánh giá hữu ích/hài lòng khảo sát cuối đợt thí điểm. | Biểu mẫu khảo sát trên App ThanhHoa. |
| **6** | **Hiệu quả tòa soạn** | **1 biên tập viên** trực ban giám sát mượt **100%** luồng thí điểm. | Số bản tin/BTV/ca & thời gian duyệt TB. |
| **7** | **Sản lượng tin (1B)** | Đạt mục tiêu phản ánh hợp lệ/ngày theo quy mô phát động P. Hạc Thành. | Bộ đếm cổng 2 chiều sau gộp trùng/lọc rác. |
| **8** | **Tỷ lệ xác minh (1B)** | **≥ 85%** phản ánh hợp lệ đối chiếu camera hoặc cán bộ xác minh. | Báo cáo hàng đợi xác minh 2 tầng. |
| **9** | **Phản hồi dân (1B)** | Tiếp nhận tự động **≤ 3 phút**; cập nhật xác minh **≤ 10 phút** cao điểm. | Log gửi Push 4 trạng thái App/Zalo Mini. |

---

## Phần 6 — Định biên Nhân sự, Hạ tầng – Thiết bị & Khung Pháp lý

### 6.1. Định biên 7 Vai trò Kỹ sư Theo Giai đoạn (FTE & Người-tháng)

**INUT** chủ trì kiến trúc, phần mềm lõi và OEM phần cứng; **Tân Thanh Phương** (28 Cao Thắng, P. Hạc Thành, ISO/IEC 27001:2022) trực tiếp sản xuất tại nhà máy Phương thức 3, triển khai hiện trường và duy trì tối thiểu 01 kỹ sư trực 24/7 tại P. Hạc Thành.

| Vai trò kỹ sư & Phạm vi đảm nhiệm | GĐ 1A (3T) | GĐ 1B (3T) | GĐ 2 (3T) | GĐ 3 (4T) |
| :--- | :--- | :--- | :--- | :--- |
| **1. Kiến trúc sư trưởng / PM:** WBS, HLD/LLD, liên ngành & nghiệm thu. | 1,0 FTE (3,0 NT) | 1,0 FTE (3,0 NT) | 0,8 FTE (2,4 NT) | 0,8 FTE (3,2 NT) |
| **2. Backend, IOC & Playout 24/7:** API IOC, Mixer, SHA-256, Multi-Vendor GW. | 1,5 FTE (4,5 NT) | 1,0 FTE (3,0 NT) | 1,5 FTE (4,5 NT) | 1,2 FTE (4,8 NT) |
| **3. AI / LLM / Kokoro TTS / ASR:** Biên tập, Từ điển TH, TTS, ASR, che mờ. | 1,0 FTE (3,0 NT) | 1,5 FTE (4,5 NT) | 0,5 FTE (1,5 NT) | 0,5 FTE (2,0 NT) |
| **4. Thị giác & Camera Edge:** PA A: Camera Hub/IVS; **PA B:** +Edge AI. | 0,5 (1,5) · **B: 2,0 (6,0)** | 0,5 (1,5) · **B: 1,0 (3,0)** | 0,5 FTE (1,5 NT) | 0,3 FTE (1,2 NT) |
| **5. Frontend, GIS & App/Zalo:** Cockpit, GIS VNMAP, App/Zalo Mini, ô tô. | 1,0 FTE (3,0 NT) | 1,5 FTE (4,5 NT) | 0,7 FTE (2,1 NT) | 1,2 FTE (4,8 NT) |
| **6. Nhúng, Phần cứng & iNut P2P:** Cầu FM, LED, FW 48h/CT/FFT, QCVN. | 0,5 FTE (1,5 NT) | 0,2 FTE (0,6 NT) | 0,8 FTE (2,4 NT) | 0,5 FTE (2,0 NT) |
| **7. QA, ATTT & Hiện trường TH:** Thử tải/ATTT CĐ 2–3, lắp đặt, trực 24/7. | 0,5 FTE (1,5 NT) | 0,8 FTE (2,4 NT) | 0,7 FTE (2,1 NT) | 0,5 FTE (2,0 NT) |
| **TỔNG — PHƯƠNG ÁN A** (IOC + Cam AI sẵn có) | **6,0 FTE (18,0 NT)** | **6,5 FTE (19,5 NT)** | **5,5 FTE (16,5 NT)** | **5,0 FTE (20,0 NT)** |
| **TỔNG — PHƯƠNG ÁN B** (+ Edge AI Server) | **7,5 FTE (22,5 NT)** | **7,0 FTE (21,0 NT)** | **5,5 FTE (16,5 NT)** | **5,0 FTE (20,0 NT)** |

### 6.2. Ma trận Phối hợp 5 Bên (RACI: R Thực hiện · A Phê duyệt · C Tham vấn · I Thông báo)

| Hạng mục nghiệp vụ & kỹ thuật | Sở KH&CN | Báo-Đài | CA/Sở XD | UBND Xã | Liên danh |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **1. Cung cấp API IOC, hạ tầng DC & hồ sơ ATTT** | A / R | I | C | I | R |
| **2. Chốt tuyến thí điểm, ngưỡng ùn tắc & tuyến tránh cứng** | C | C | A / R | I | R |
| **3. Duyệt quy chuẩn biên tập, từ điển & khung FM 92,3 MHz** | I | A | C | I | R |
| **4. Phát triển phần mềm, tích hợp & lắp thiết bị mẫu** | C | C | C | I | A / R |
| **5. Trực duyệt bản tin hàng ngày & trách nhiệm báo chí** | I | A / R | C | I | C |
| **6. Tiếp nhận & xử lý luồng video vi phạm (GĐ 1B)** | C | I | A / R | I | R |
| **7. Liên thông loa IP & phát cảnh báo thiên tai/cơ sở (GĐ 2–3)** | A | C | C | A / R | R |
| **8. Nghiệm thu KPI, đánh giá định kỳ & nhân rộng toàn tỉnh** | A / R | A / R | C | C | R |

### 6.3. Cấu hình Hạ tầng DC Nội tỉnh & Thiết bị Mẫu Made in Vietnam (GĐ 1A)

| Hạng mục Hạ tầng / Thiết bị | Cấu hình & Thông số kỹ thuật thực thi | Vai trò & Phạm vi |
| :--- | :--- | :--- |
| **1. Cụm Máy chủ Lõi & Playout (HA)** | 16–32 vCPU · 64 GB RAM · 2×2 TB NVMe RAID-1 + 8–16 TB lưu audio & sổ cái SHA-256 (2 nút Active/Standby). | Bắt buộc GĐ 1A tại DC Sở KH&CN (CMS, Cockpit, Mixer 24/7, API IOC/LED, iNut P2P Hub). |
| **2. Cụm Máy chủ AI & Kokoro TTS** | 16 vCPU · 64 GB RAM · 1–2× NVIDIA L4 24 GB (hoặc L40S 48 GB) · 1 TB NVMe. | Bắt buộc GĐ 1A nội tỉnh (LLM 14B–32B, 8 tiến trình Kokoro TTS, ASR & che mờ GĐ 1B). |
| **3. Cụm Edge AI Server (Thị giác)** | GPU 2× NVIDIA L4 hoặc 1× L40S (30–50 luồng 1080p@10–15fps) hoặc thiết bị biên NPU nút giao. | **Tùy chọn PA B** — chạy Camera Hub + phân tích 6 chỉ tiêu giao thông. |
| **4. Mạng quang & Phân vùng ATTT** | Cáp quang dự phòng Sở KH&CN ↔ Báo-Đài ↔ CA tỉnh; tường lửa tách DMZ (stream số) khỏi lõi IOC/CSGT & iNut P2P. | Bắt buộc GĐ 1A; cách ly dữ liệu camera & bảo vệ luồng nghe công cộng. |
| **5. Cầu phát Phòng máy FM 92,3 MHz** | **02 bộ** (Chính + Dự phòng): ARM64 Made in Vietnam, DAC 24-bit, XLR cân bằng (+4 dBu) / AoIP / Watch-folder, -23 LUFS, **Kill-Switch cơ khí < 1s**, iNut P2P phần cứng. | Bắt buộc GĐ 1A tại phòng máy Báo & Đài PT-TH; cách ly tức thì khi có sự cố. |
| **6. Bộ chuyển tiếp Smart LED VMS** | **02–05 bộ mẫu** P. Hạc Thành: nguồn 9–36 VDC, chống sét 6 kV/10 kA (IEC 61000-4-5), nhận chuỗi ≤ 80 ký tự. | GĐ 1A đối chứng đồng bộ âm thanh + LED tại Lê Lợi, Võ Nguyên Giáp, TH–Sầm Sơn. |
| **7. Cụm Loa IP Chống bão Mẫu** | **05–10 cụm mẫu** (VNMAP-AUDIO-IP4G, HS 8517.62, VVC > 50%): Offline 48h, ghi âm 24/7, CT Ampe, FFT, LAN + 4G LTE qua iNut P2P phần cứng. | GĐ 1A đối chứng hiện trường P. Hạc Thành; chuẩn mẫu mở rộng ~83% xã (GĐ 2–3). |

### 6.4. Khung Pháp lý, Hợp quy 2026–2031 & Mô hình Thương mại

| Văn bản pháp lý / Thương mại | Yêu cầu cốt lõi | Cam kết đáp ứng của Giải pháp |
| :--- | :--- | :--- |
| **TT 39/2020 & NĐ 49/2024** | Chuẩn đài truyền thanh IP; kết nối Hệ thống TT Nguồn; ưu tiên 3 cấp TW–Tỉnh–Xã. | Đáp ứng trên iNut VNMAP & Multi-Vendor Gateway (GĐ 2), lưu lịch 48h, phân vùng đúng xã. |
| **TT 14/2026 & TT 36/2026/TT-BKHCN** | Hợp quy Phương thức 3 (5 năm); bắt buộc **QCVN 86:2025/BKHCN** từ 01/01/2027 & **QCVN 117:2023/BTTTT** *(QCVN 134:2024 SAR không áp dụng thiết bị cố định)*. | Đã có **GCN PGC-ICT-T447-261030** (26/11/2026–25/11/2031, Phúc Gia, tem CR / ICT-T447) tại nhà máy P. Hạc Thành cho **VNMAP ONE AI** đạt 5 QCVN (gồm QCVN 86:2025/BKHCN & QCVN 117 292/292 đạt); mã cụm loa **VNMAP-AUDIO-IP4G** hoàn tất CNHQ/CBHQ riêng ở GĐ 2; duy trì ISO/IEC 27001:2022 & cập nhật ISO 9001:2015 trước mở thầu. |
| **NĐ 85/2016 & TT 12/2022** | ATTT hệ thống thông tin Cấp độ 2 hoặc Cấp độ 3. | On-Premise nội tỉnh, tách DMZ, TLS 1.3/mTLS, 2FA/SSO, sổ cái SHA-256, iNut P2P phần cứng độc quyền; lập hồ sơ cấp độ ATTT. |
| **NĐ 13/2023 & Luật Báo chí** | Bảo vệ dữ liệu cá nhân; trách nhiệm báo chí; chuẩn ITU-R BS.1770. | Đồng thuận App/Zalo Mini; che mờ mặt/biển số; tách luồng CSGT; khóa duyệt cứng; nhãn "Bản tin giao thông tự động"; -23/-16 LUFS & Kill-Switch. |
| **NĐ 214/2025 & NĐ 384/2026** | Ưu đãi hàng hóa sản xuất trong nước (tính R&D phần mềm nội địa từ 01/01/2027). | Phần cứng biên mã **HS 8517.62** chứng minh xuất xứ Việt Nam **VVC > 50%**. |
| **Thuê dịch vụ CNTT (NĐ 73/2019 & 82/2024)** | Rút gọn thủ tục lên sóng 90 ngày; thanh toán gắn KPI/SLA thực tế. | **GĐ 1A–1B:** Thuê trọn gói chia 4 nhóm dự toán sau 14 ngày (1. Lõi & AI; 2. Tích hợp & tùy chọn Edge AI 10/30/50 cam; 3. Hạ tầng/Thiết bị mẫu Made in Vietnam; 4. Vận hành, ATTT & trực 24/7). **GĐ 2–3:** Thuê 3–5 năm hoặc đầu tư công loa IP. |

---

## Phần 7 — Kế hoạch 14 Ngày Đầu & 10 Câu hỏi Khảo sát Liên ngành

### 7.1. Lộ trình 14 Ngày Khảo sát & Trình diễn Kỹ thuật (PoC)

| Mốc | Nội dung triển khai | Đơn vị phối hợp | Sản phẩm đầu ra |
| :--- | :--- | :--- | :--- |
| **Ngày 1–3** | Họp liên ngành; chốt 4 chuẩn hóa nghiệp vụ; nhận đặc tả API IOC & tuyến thí điểm. | Sở KH&CN; Báo-Đài; CA tỉnh; Sở XD | Biên bản thống nhất phạm vi GĐ 1A–1B & đầu mối 4 bên. |
| **Ngày 4–7** | Khảo sát DC Sở KH&CN, phòng máy FM 92,3 MHz, nút giao P. Hạc Thành & hãng loa IP. | Liên danh INUT–TTP & Tổ kỹ thuật | Báo cáo khảo sát DC, giao diện FM, camera & loa IP. |
| **Ngày 8–11** | Dựng **PoC**: 10 bản tin Kokoro TTS (20 địa danh TH), Cockpit ≤ 2p & Mixer 24/7. | Liên danh INUT–TTP; BTV Báo-Đài | Bản trình diễn nghe thực tế (audio + Cockpit + luồng thử). |
| **Ngày 12–14** | Hoàn thiện HLD, chốt **PA A hay PA B**, chốt 9 KPI & Dự toán 4 nhóm hạng mục. | Liên danh trình Sở KH&CN tổng hợp | Hồ sơ đủ điều kiện trình UBND tỉnh phê duyệt chủ trương. |

### 7.2. Bộ 10 Câu hỏi Khảo sát Liên ngành

- **Câu 1 — [Sở KH&CN] Trạng thái API dữ liệu IOC:** IOC đã xuất sẵn API sự kiện (mật độ, tốc độ, hàng chờ 1–5p, sự cố) hay chủ yếu gom luồng camera? *(Chốt PA A hay bật PA B — Edge AI Server.)*
- **Câu 2 — [Sở KH&CN] Hạ tầng DC & Cấp độ ATTT:** DC tỉnh có sẵn GPU/vCPU trống cho Kokoro TTS và LLM nội tỉnh không, hay đưa vào gói thuê? Mục tiêu thẩm định ATTT là **Cấp độ 2 hay 3**?
- **Câu 3 — [Sở KH&CN] App ThanhHoa & Zalo Mini App:** Quy trình nhúng player CMAF-HLS và chụp giữ GPS trên App ThanhHoa (SDK/WebView) ra sao; tỉnh có sẵn Zalo OA mở Zalo Mini App từ GĐ 1A không?
- **Câu 4 — [CA tỉnh & Sở XD] Tuyến thí điểm, camera & VLAN:** Chốt danh sách nút giao (P. Hạc Thành, Lê Lợi, Võ Nguyên Giáp, TH–Sầm Sơn), số lượng & hãng camera (RaySharp/Dahua/Hikvision) và quy định VLAN sang Tòa soạn.
- **Câu 5 — [CA tỉnh & Sở XD] Ngưỡng ùn tắc, tuyến tránh & cổng CSGT 1B:** Cung cấp ngưỡng ùn tắc vừa/nặng, danh mục **tuyến tránh an toàn** và chuẩn nhận video vi phạm GĐ 1B (API phạt nguội hay cổng riêng).
- **Câu 6 — [Báo & Đài PT-TH] Phòng máy FM 92,3 MHz & khung giờ:** Phòng máy dùng phần mềm playout/bàn trộn nào (ưu tiên XLR cân bằng / AoIP hay Watch-folder), và khung giờ phát thí điểm trên FM 92,3 MHz?
- **Câu 7 — [Báo & Đài PT-TH] 4 quy chuẩn & nguồn nền 24/7:** Đài có thống nhất nhãn *"Bản tin giao thông tự động"*, chu kỳ 15/60p, khóa duyệt cứng, xác minh 2 tầng và nguồn nền luồng số (FM 92,3 hay nhạc bản quyền)?
- **Câu 8 — [Liên ngành — GĐ 2] Hãng >2.200 loa IP & API TT Nguồn:** Các cụm loa IP tại >17% xã thuộc hãng/nền tảng nào và Hệ thống Thông tin Nguồn cấp tỉnh đã có API mở theo TT 39/2020 & NĐ 49/2024 chưa?
- **Câu 9 — [Sở KH&CN & Tài chính] Mô hình đầu tư GĐ 1A–1B:** Tỉnh định hướng triển khai theo **Thuê dịch vụ CNTT (NĐ 73/2019 & 82/2024)**, đầu tư công hay xã hội hóa để lập dự toán khớp thủ tục?
- **Câu 10 — [Tổ công tác 4 bên] Lịch PoC cuối Tuần 2:** Bốn cơ quan có thể cử đầu mối dự nghe thử 10 bản tin Kokoro TTS (20 địa danh TH) và thao tác Cockpit duyệt ≤ 2 phút vào Ngày 11–12 không?

---

> **Đầu mối Kỹ thuật — Liên danh Đề xuất Giải pháp:**  
> **Công ty CP Đầu tư và Phát triển Công nghệ INUT** (MST 4401053694 · DN KH&CN 03/DNKHCN) · `https://inut.vn` · Hotline: `0972.768.491`  
> **Công ty CP Đầu tư Phát triển Công nghệ Tân Thanh Phương** (MST 2800817718) · Số 28 Cao Thắng, Phường Hạc Thành, Tỉnh Thanh Hóa.
