---
name: remote-scanner
description: Quét tài liệu từ xa (duplex 2 mặt 300 DPI -> PDF lossless + tự động OCR/Vision trích tiêu đề trang 1) từ máy scan Fujitsu fi-6230 gắn qua USB trên thiết bị AArch64 (77.88.207.29:14129) và lưu trực tiếp vào Kho hồ sơ / KSP Drive của ksp-pdfsign.
---

# Remote Scanner — Quét Tài Liệu 2 Mặt 300 DPI Vào `ksp-pdfsign`

Skill này điều khiển máy scan **Fujitsu fi-6230** (`USB 04c5:1150`, ADF Duplex 60 ipm + Flatbed) gắn trên gateway Linux AArch64 **`77.88.207.29`** (`inut-207-29`, dịch vụ `inut-scan-gateway.service` v1.0.2 cổng `14129` qua Tinc VPN), xử lý lọc trang trắng nhận biết màu sắc (lọc thấm giấy/hạt nhiễu bằng morph open 2×2 nhưng bảo toàn con dấu đỏ & chữ ký mực xanh), nắn thẳng trang, trích xuất tiêu đề tiếng Việt từ trang 1 bằng **AGY-BU Vision CLI chính hãng** (`nguyenhuuthoksp@gmail.com` · `gemini-4-hydrogen-low`, fallback `tesseract-ocr-vie` tự nhận diện hướng xoay 0°/180°/OSD), tự xoay đứng trang bị lộn ngược khi quét nhanh (`--quick-save`), và đóng gói PDF lossless (`img2pdf`) lưu thẳng vào `ksp-pdfsign`.

---

## 1. Kiến Trúc & Thông Số Phần Cứng

| Thành phần | Giá trị | Ghi chú |
| :--- | :--- | :--- |
| **AArch64 Scanner Gateway** | `http://77.88.207.29:14129` (`inut-207-29`, v1.0.2) | RK3528A, Armbian Ubuntu 24.04 arm64, systemd socket `FreeBind=true`, Bearer auth, đọc cảm biến `omr-df`/`double-feed`/`cover-open` |
| **Máy scan USB** | `Fujitsu fi-6230` (`04c5:1150`) | Open-source `sane-fujitsu`, 50 tờ ADF Duplex + Flatbed, cảm biến siêu âm kéo giấy đôi (`omr-df`) |
| **Preset mặc định** | `ADF Duplex · 300 DPI · Color` | Giữ nguyên con dấu đỏ / chữ ký xanh; JPEG lossless `/DCTDecode` |
| **Chế độ siêu nhẹ** | `Lineart 1-bit` | Gateway xuất PNG 1-bit -> Server đóng gói CCITT Group4 (`~50-65 KB/trang`) |
| **OCR Tiêu đề Trang 1** | **AGY-BU CLI chính hãng** (`nguyenhuuthoksp@gmail.com` · `gemini-4-hydrogen-low`, không dùng `9router`) -> `tesseract-ocr-vie` (tự xoay OSD/0°/180°) -> timestamp fallback | Bỏ quốc hiệu/tiêu ngữ, gợi ý `doc_type` chuẩn và `rotation_deg` (90°/180°/270°); tự thử trang kế tiếp nếu trang 1 không đọc được |
| **Tự xoay Quét nhanh** | `auto_save=True` (`--quick-save`) | Tự áp dụng `suggested_rotation` (90°/180°/270°) cho mọi trang đang ở `0°` trước khi đóng gói PDF |
| **Kho lưu trữ** | `backend/data/docs/{doc_id}.pdf` (`Document.source_system = "remote_scanner"`) | Tự động backup NAS SMB (có hậu tố chống ghi đè trùng tên) + tùy chọn gắn KSP Drive |

---

## 2. Cách Sử Dụng Nhanh

### 2.1. CLI (`scripts/scan_document.py`)
```bash
# Kiểm tra trạng thái gateway & máy scan Fujitsu fi-6230
./scripts/scan_document.py --status

# Quét nhanh 2 mặt 300 DPI Màu -> tự bỏ trang trắng -> tự OCR tiêu đề trang 1 -> tự lưu vào KSP PDFSign
./scripts/scan_document.py --quick-save --duplex --dpi 300 --color

# Quét nhanh 2 mặt 300 DPI Xám và gán sẵn Khách hàng + Thư mục KSP Drive
./scripts/scan_document.py --quick-save --duplex --dpi 300 --gray --customer-id 12 --folder-id 5

# Quét mặt kính Flatbed 1 trang, đặt tiêu đề thủ công
./scripts/scan_document.py --quick-save --flatbed --dpi 300 --color --title "Giay phep kinh doanh INUT"

# Quét đen trắng 1-bit CCITT Group4 (tắt cảm biến kéo giấy đôi cho hóa đơn dán keo)
./scripts/scan_document.py --quick-save --duplex --dpi 300 --lineart --no-df-detect

# Quét vào chế độ Xem trước (trả về session_id để xem/xoay trên Web UI /scan rồi mới lưu)
./scripts/scan_document.py --duplex --dpi 300 --color

# Hủy job đang chạy
./scripts/scan_document.py --cancel <job_id>
```

### 2.2. REST API (`http://127.0.0.1:2032/api/scanner/*`, Admin JWT hoặc loopback Bearer token)
- `GET /api/scanner/status` — trạng thái gateway, danh sách thiết bị, trạng thái bận, `vision_model`, `agy_account`, `agy_available`, `tesseract_vie_available`.
- `GET /api/scanner/config` & `PUT /api/scanner/config` — đọc/cập nhật cấu hình động (`scanner_agy_account`, `scanner_agy_bin`, `scanner_vision_model` tự chuẩn hóa bỏ tiền tố cũ `agycli/`, `scanner_api_token` mã hóa Fernet).
- `POST /api/scanner/jobs` — bắt đầu quét (`auto_save: false` cho xem trước, `auto_save: true` cho quét nhanh tự lưu, `session_id` để quét nối thêm). Trả `409 Conflict` nếu máy scan đang bận.
- `GET /api/scanner/jobs/{job_id}` & `GET /api/scanner/sessions/{session_id}` — theo dõi tiến độ & khôi phục phiên.
- `POST /api/scanner/jobs/{job_id}/cancel` — hủy tác vụ đang chạy.
- `PATCH /api/scanner/sessions/{session_id}/pages` — xoay trang (`0/90/180/270`), xoay tất cả (`rotate_all_delta: 180`), sắp xếp lại, ẩn/khôi phục trang trắng.
- `POST /api/scanner/sessions/{session_id}/ocr-title` — chạy lại OCR trang 1 sau khi xoay/đổi trang đầu.
- `POST /api/scanner/sessions/{session_id}/save` — đóng gói PDF lossless và lưu vào `Document` (+ tùy chọn `folder_id`, `notify_telegram`).
- `DELETE /api/scanner/sessions/{session_id}` — hủy phiên tạm.

### 2.3. MCP Tools (`inut-crm`)
- `scanner_status` (`read`): kiểm tra trạng thái gateway hoặc poll job (`filters: { resource: "job_status" }, id: "<job_id>"`).
- `scanner` (`prepare_execute`): `scan`, `save`, `cancel`, `ocr_title`, `discard`.

---

## 3. Lưu Ý Vận Hành & An Toàn
- **Chống kẹt giấy & kéo giấy đôi (`omr-df`)**: nếu ADF kẹt giấy hoặc cảm biến siêu âm kéo giấy đôi / thẻ nhựa kích hoạt (`status: "partial"`, cảm biến `omr-df=yes` hiển thị rõ trong `error_message` và `sensors`), chế độ `--quick-save` sẽ **không** tự lưu thiếu trang mà giữ nguyên các trang đã quét được (`1..K`) để người dùng gỡ giấy và bấm **Quét nối thêm** (`--session-id`). Với hóa đơn dán keo hoặc thẻ dày, truyền `--no-df-detect`.
- **Giới hạn dung lượng**: PDF `> 25 MB` sẽ kèm cảnh báo tải lên lại bản ký tay; PDF `> 50 MB` sẽ kèm cảnh báo giới hạn in trực tiếp Brother A4. Với bộ hồ sơ dày (> 40 tờ), nên chọn `--gray` hoặc `--lineart`.
- **Bảo mật**: `scanner_base_url` bị chặn SSRF bởi `scanner_allowed_hosts` (`follow_redirects=False`); token chỉ lưu mã hóa Fernet trong `app_settings` (`scanner_api_token`).
