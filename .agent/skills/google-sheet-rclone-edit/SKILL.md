---
name: google-sheet-rclone-edit
description: Cập nhật trực tiếp Google Sheet trên Google Drive (như sổ Công nợ Tân Thanh Phương 2026 `1DMrKUA3e-FASQ4HNLLc6dAmnpoyIamZXmzbnSymXogo`) bằng OAuth token của `rclone` (`vnmap-drive`) qua Google Drive Media Upload `PATCH` (`upload/drive/v3/files/{SHEET_ID}?uploadType=media`) kèm backup, kiểm định 100% công thức/tab/ẩn dòng và đồng bộ lại vào `ksp.db` (`partner_internal_sheets`). Kích hoạt bất cứ khi nào cần sửa, bổ sung dòng hoặc cập nhật sổ Google Sheet trên Drive của INUT/TTP.
---

# Cập Nhật Trực Tiếp Google Sheet Qua Token `rclone` (`Drive API PATCH`)

## 1. Nguyên Tắc Kỹ Thuật Cốt Lõi (Tránh Nhầm `403 SERVICE_DISABLED`)

- Remote `vnmap-drive` trong `/home/ksp/.config/rclone/rclone.conf` dùng OAuth scope `https://www.googleapis.com/auth/drive` trên project chia sẻ của `rclone` — **KHÔNG bật Google Sheets API**, nên gọi `https://sheets.googleapis.com/v4/spreadsheets/...` sẽ luôn trả về **`403 SERVICE_DISABLED`**.
- **Đường cập nhật chuẩn đã kiểm chứng (`HTTP 200`):**
  - **KHÔNG** dừng ở lỗi `403` của Sheets API.
  - Xuất live `.xlsx` → sao lưu local → sửa có kiểm soát bằng `openpyxl` (`data_only=False`) → đẩy cập nhật tại chỗ (in-place) bằng **Google Drive Media Upload `PATCH`**:
    ```
    PATCH https://www.googleapis.com/upload/drive/v3/files/{SHEET_ID}?uploadType=media
    Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet
    Authorization: Bearer <rclone_access_token>
    ```
  - Thao tác `PATCH` giữ nguyên `File ID`, quyền chia sẻ, lịch sử phiên bản trên Google Drive, toàn bộ các tab, định dạng và công thức (Google Sheets tự tính lại toàn bộ công thức ngay sau khi nhận file).

## 2. Quy Trình An Toàn 7 Bước Bắt Buộc (Zero Data Loss · Zero Broken Formula)

1. **Sao lưu bản gốc trước khi sửa:**
   - Tải bản live từ `https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=xlsx` và lưu file backup có dấu thời gian trong thư mục `scratch/` (ví dụ `TTP_CongNo_backup_YYYYMMDD_HHMM.xlsx`).
2. **Khảo sát trước bằng cả 2 chế độ (`data_only=False` và `data_only=True`):**
   - Kiểm tra chính xác số lượng tab (vd. Sheet TTP có đủ `13` tab).
   - Kiểm tra công thức ở dòng dữ liệu cuối và các dòng tổng kết phía dưới (vd. `I93 = =I91+G93-H93`, `G94 = =SUM(G12:G91)`).
   - Kiểm tra trạng thái ẩn dòng (`ws.row_dimensions[r].hidden`).
   - **Ưu tiên điền vào dòng trống sẵn có** ngay trên khối tổng kết để không xê dịch dòng footer (`R93..R97`). Nếu bắt buộc phải `insert_rows()`, phải rà soát lại toàn bộ công thức phía dưới và bỏ cờ `hidden` bị lệch dòng.
3. **Giữ nguyên style & bỏ ẩn dòng mới:**
   - Sao chép `font`, `fill`, `border`, `alignment`, `number_format`, `protection`, `height` từ dòng dữ liệu liền trên sang dòng mới.
   - Bắt buộc gán `ws.row_dimensions[target_row].hidden = False`.
   - Cập nhật công thức dòng tổng kết (`I93`, `G94`, ...) khớp tới đúng dòng mới thêm.
4. **Làm mới OAuth token `rclone` qua IPv4 (tuyệt đối không in token ra log):**
   - Luôn chạy kèm `HOME=/home/ksp` (tránh profile Antigravity có `HOME` riêng không thấy `~/.config/rclone/rclone.conf`) và `--bind <LAN_IPv4>` (tránh treo IPv6):
     ```bash
     LAN_IP=$(python3 -c 'import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.connect(("8.8.8.8",80)); print(s.getsockname()[0]); s.close()')
     env HOME=/home/ksp /home/ksp/.local/bin/rclone lsjson vnmap-drive: --max-depth 1 --bind "$LAN_IP" >/dev/null
     ```
   - Đọc `access_token` trực tiếp trong bộ nhớ Python từ `/home/ksp/.config/rclone/rclone.conf` (mục `[vnmap-drive]`) — **cấm `print` token**.
5. **Upload `PATCH` có cơ chế retry khi gặp `rateLimitExceeded`:**
   - Gửi `httpx.patch(...)` tới `https://www.googleapis.com/upload/drive/v3/files/{SHEET_ID}?uploadType=media` (`timeout=60`).
   - Nếu gặp `HTTP 403` chứa `rateLimitExceeded` (hạn mức chung/phút của client chia sẻ `rclone`), chờ `10s` và thử lại tối đa `5` lần.
6. **Cổng kiểm định bắt buộc trên bản Live sau khi upload:**
   - Chờ `2–3s`, tải lại live `.xlsx` từ `export?format=xlsx` và mở bằng `openpyxl(..., data_only=True)` để xác minh:
     - Đủ đúng số tab gốc (không mất tab).
     - Dòng mới thêm có `hidden == False`.
     - Các ô công thức (`F`, `G`, `I`, ô tổng kết `I93`, `G94`) được Google Sheets tự tính ra **đúng từng đồng**.
     - Quét toàn bảng đảm bảo **`0` lỗi Excel** (`#REF!`, `#NAME?`, `#VALUE!`, `#N/A`, `#DIV/0!`).
     - Với sổ công nợ đối tác: chạy `partner_debt.parse_internal_sheet_workbook(live_bytes, sheet_tab=TAB)` xác nhận `formula_discrepancy == 0` và không có `audit_issues` mức `danger`.
7. **Đồng bộ ngược vào `ksp.db` (`partner_internal_sheets`):**
   - Gọi `partner_debt.sync_partner_internal_sheet(db, mst, sheet_url=..., sheet_tab=..., ledger_type="ar_131", updated_by="agent-sync", xlsx_bytes=live_bytes)` để giao diện công nợ & MCP của `ksp-pdfsign` cập nhật tức thì.

## 3. Thẻ Tham Chiếu Nhanh — Sổ Công Nợ Tân Thanh Phương (`2800817718`)

- **Google Sheet ID:** `1DMrKUA3e-FASQ4HNLLc6dAmnpoyIamZXmzbnSymXogo` (`VNMAP Tân Thanh Phương 2024/2025/2026`, tổng `13` tab)
- **Tab chính:** `Công nợ Tân Thanh Phương 2026 -`
- **Cấu trúc cột:**
  - `B`: Ngày (`d/m/yyyy`)
  - `C`: Diễn giải / tên hàng hóa, dịch vụ
  - `D`: ĐVT · `E`: Số lượng
  - `F`: Đơn giá **gồm VAT** (có thể dùng `=don_gia_chua_vat*1.08` hoặc `=G{r}/E{r}`)
  - `G`: Thành tiền **gồm VAT** (phát sinh nợ)
  - `H`: Thanh toán (phát sinh có)
  - `I`: Số dư lũy kế (`=I{r-1}+G{r}-H{r}`)
  - `J`: Ghi chú (tờ khai, trạng thái kho, tách chưa VAT / VAT)
- **Lưu ý bảo toàn:** Luôn giữ nguyên khối dòng footer (`Thuế (KHÔNG XUẤT VAT)`, `TỔNG CỘNG`, `TT Tiền mặt`, ghi chú hợp đồng & chữ ký) và kiểm tra cập nhật phạm vi `SUM(G12:G<last_row>)` cùng dòng số dư footer.
- **Tài liệu vận hành đầy đủ kèm mẫu code Python:** xem [google-sheet-rclone-update-sop.md](file:///home/ksp/ksp-pdfsign/docs/google-sheet-rclone-update-sop.md).
