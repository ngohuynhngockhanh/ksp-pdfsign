# SOP Cập Nhật Trực Tiếp Google Sheet Trên Google Drive Qua Token `rclone` (`ksp-pdfsign`)

Tài liệu vận hành nội bộ hướng dẫn cập nhật trực tiếp các file **Google Sheets** trên Google Drive (trọng tâm là sổ **`Công nợ Tân Thanh Phương 2026 -`**) bằng OAuth token của remote `vnmap-drive` (`rclone`), bảo toàn 100% tab, định dạng, công thức và đồng bộ ngay về `ksp.db`.

---

## 1. Tại sao dùng Drive Media Upload `PATCH` thay vì Google Sheets API?

- Remote `vnmap-drive` trong `/home/ksp/.config/rclone/rclone.conf` được cấp quyền `scope = https://www.googleapis.com/auth/drive` trên OAuth client chia sẻ của `rclone`.
- Project OAuth này **không bật `sheets.googleapis.com`**, nên mọi lệnh gọi `GET/PUT https://sheets.googleapis.com/v4/spreadsheets/...` đều trả lỗi **`403 SERVICE_DISABLED`**.
- Ngược lại, **Google Drive API v3 Media Upload `PATCH`** (`https://www.googleapis.com/upload/drive/v3/files/{SHEET_ID}?uploadType=media`) chấp nhận file `.xlsx` và cập nhật **tại chỗ (in-place)** lên chính Google Sheet đó:
  - Giữ nguyên `SHEET_ID`, URL chia sẻ và toàn bộ quyền truy cập.
  - Giữ nguyên toàn bộ lịch sử phiên bản (Version History) trên Google Drive để có thể khôi phục bất kỳ lúc nào.
  - Google Sheets tự động tính toán lại toàn bộ công thức (`SUM`, số dư lũy kế, tỷ lệ VAT...) ngay khi nhận file.

---

## 2. Quy Trình 7 Bước Chuẩn (Đã Kiểm Chứng Thực Tế `24/12/2026` & `30/12/2026`)

1. **Sao lưu bản gốc trước khi sửa:**
   - Tải trực tiếp file hiện hành qua `https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=xlsx`.
   - Ghi ngay ra đĩa local (`scratch/TTP_CongNo_backup_YYYYMMDD_HHMM.xlsx`).
2. **Đọc & kiểm tra công thức (`data_only=False`) và giá trị (`data_only=True`):**
   - Đếm số tab hiện có (`len(wb.sheetnames)` — với Sheet TTP là `13` tab).
   - Kiểm tra xem dưới dòng dữ liệu cuối có **dòng trống sẵn** ngay trên khối tổng kết không. **Ưu tiên ghi vào dòng trống sẵn có** thay vì `insert_rows()` để không làm lệch tham chiếu công thức phía dưới.
   - Nếu bắt buộc `insert_rows()`, phải rà soát thủ công toàn bộ công thức phía dưới vùng chèn và cờ `hidden` trên từng dòng (`openpyxl.insert_rows` không tự dịch chuyển thuộc tính `row_dimensions[r].hidden`).
3. **Ghi dòng mới & sao chép định dạng:**
   - Sao chép trọn bộ style (`font`, `fill`, `border`, `alignment`, `number_format`, `protection`, `height`) từ dòng liền trên.
   - Gán cứng `ws.row_dimensions[row].hidden = False`.
   - Cập nhật công thức dòng tổng kết (ví dụ trên Sheet TTP: `I93 = =I{last_row}+G93-H93` và `G94 = =SUM(G12:G{last_row})`).
4. **Làm mới OAuth token của `rclone` qua IPv4:**
   - Luôn truyền `HOME=/home/ksp` (khi chạy trong profile Antigravity có `HOME` riêng) và `--bind <LAN_IPv4>` (tránh treo IPv6).
   - Đọc `access_token` trong bộ nhớ Python từ `/home/ksp/.config/rclone/rclone.conf` (tuyệt đối **không** in token ra stdout/log/chat).
5. **Đẩy file cập nhật bằng `PATCH` kèm retry `rateLimitExceeded`:**
   - Gửi `PATCH https://www.googleapis.com/upload/drive/v3/files/{SHEET_ID}?uploadType=media` với header `Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`.
   - Nếu nhận `403 rateLimitExceeded` (do quota dùng chung của rclone), chờ `10s` và thử lại (tối đa `5` lần).
6. **Xác minh trực tiếp trên bản Live sau khi đẩy (BẮT BUỘC):**
   - Chờ `2–3s`, tải lại `export?format=xlsx` với `data_only=True`.
   - Khẳng định:
     - Số lượng tab không đổi (`13/13`).
     - Dòng mới không bị ẩn (`hidden == False`).
     - Giá trị Google Sheets tự tính lại ở dòng mới và khối tổng kết khớp 100% số dự kiến.
     - Không tồn tại bất kỳ ô nào bắt đầu bằng `#` (`#REF!`, `#NAME?`, `#VALUE!`, `#N/A`, `#DIV/0!`).
     - `partner_debt.parse_internal_sheet_workbook(live_bytes, sheet_tab=TAB)` trả `formula_discrepancy == 0` và `0` cảnh báo `danger`.
7. **Đồng bộ vào CSDL `ksp.db`:**
   - Gọi `partner_debt.sync_partner_internal_sheet(...)` để cập nhật bảng `partner_internal_sheets` (hiển thị tức thì trên trang Công nợ đối tác & MCP `partner_debt_ledger`).

---

## 3. Mẫu Script Chuẩn (Python — `backend/.venv/bin/python`)

```python
import configparser, copy, datetime, io, json, socket, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, "/home/ksp/ksp-pdfsign/backend")
import httpx, openpyxl
from app import db as app_db, partner_debt

SHEET_ID = "1DMrKUA3e-FASQ4HNLLc6dAmnpoyIamZXmzbnSymXogo"
TAB = "Công nợ Tân Thanh Phương 2026 -"

# 1. Backup bản live
raw = httpx.get(
    f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=xlsx",
    follow_redirects=True,
    timeout=30,
).content
Path("/tmp/sheet_backup.xlsx").write_bytes(raw)

# 2. Chỉnh sửa bằng openpyxl (data_only=False)
wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=False)
ws = wb[TAB]
# ... điền dòng mới, copy style từ dòng liền trên, set hidden=False, cập nhật footer SUM/balance ...
buf = io.BytesIO()
wb.save(buf)
payload = buf.getvalue()

# 3. Làm mới token rclone (IPv4 bind + HOME=/home/ksp)
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
    s.connect(("8.8.8.8", 80))
    lan_ip = s.getsockname()[0]

subprocess.run(
    ["env", "HOME=/home/ksp", "/home/ksp/.local/bin/rclone", "lsjson", "vnmap-drive:", "--max-depth", "1", "--bind", lan_ip],
    check=True,
    capture_output=True,
)
cfg = configparser.ConfigParser()
cfg.read("/home/ksp/.config/rclone/rclone.conf")
tok = json.loads(cfg["vnmap-drive"]["token"])["access_token"]

# 4. PATCH lên Google Drive (retry khi rateLimitExceeded)
patch_url = f"https://www.googleapis.com/upload/drive/v3/files/{SHEET_ID}?uploadType=media"
for attempt in range(5):
    resp = httpx.patch(
        patch_url,
        headers={
            "Authorization": f"Bearer {tok}",
            "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        },
        content=payload,
        timeout=60,
    )
    if resp.status_code == 200:
        break
    if resp.status_code == 403 and "rateLimitExceeded" in resp.text and attempt < 4:
        time.sleep(10)
        continue
    raise RuntimeError(f"Drive PATCH failed: HTTP {resp.status_code} {resp.text[:250]}")

# 5. Tải lại live export & kiểm định (13 tab, 0 lỗi công thức, khớp KPI)
time.sleep(3)
live_bytes = httpx.get(
    f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=xlsx",
    follow_redirects=True,
    timeout=30,
).content
wb_live = openpyxl.load_workbook(io.BytesIO(live_bytes), data_only=True)
assert len(wb_live.sheetnames) == 13
parsed = partner_debt.parse_internal_sheet_workbook(live_bytes, sheet_tab=TAB)
assert parsed["kpi"]["formula_discrepancy"] == 0

# 6. Đồng bộ vào ksp.db
db = next(app_db.get_session())
try:
    partner_debt.sync_partner_internal_sheet(
        db,
        "2800817718",
        sheet_url=f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit?usp=drivesdk",
        sheet_tab=TAB,
        ledger_type="ar_131",
        updated_by="agent-sync",
        xlsx_bytes=live_bytes,
    )
finally:
    db.close()
```

---

## 4. Lỗi Thường Gặp & Cách Xử Lý

| Hiện tượng | Nguyên nhân | Cách khắc phục |
|---|---|---|
| `403 SERVICE_DISABLED` ở `sheets.googleapis.com` | Project chia sẻ của `rclone` chỉ bật Drive API, không bật Sheets API | Không dùng Sheets API v4; dùng Drive Media Upload `PATCH` ở Mục 3 |
| `403 rateLimitExceeded` khi gọi Drive API | Hạn mức chung/phút của shared `client_id` rclone chạm trần tạm thời | Chờ `10s` và retry (tối đa 5 lần); tránh gửi nhiều request Drive liên tiếp |
| `Config file .../.config/rclone/rclone.conf not found` | Chạy trong profile Antigravity có `HOME` riêng | Luôn truyền `HOME=/home/ksp` (hoặc `--config /home/ksp/.config/rclone/rclone.conf`) |
| `rclone` treo 30s rồi timeout | Kết nối ưu tiên IPv6 bị nghẽn | Luôn truyền `--bind <LAN_IPv4>` |
| Dòng mới thêm bị ẩn trên Google Sheet | Dùng `insert_rows()` đẩy nội dung vào dòng cũ vốn mang cờ `hidden=True` | Ưu tiên ghi vào dòng trống sẵn có và luôn gán `ws.row_dimensions[row].hidden = False` rồi verify lại bản live |

---

## 5. Sổ Tham Chiếu Hiện Hành — Tân Thanh Phương (`2800817718`)

- **Link Google Sheet:** https://docs.google.com/spreadsheets/d/1DMrKUA3e-FASQ4HNLLc6dAmnpoyIamZXmzbnSymXogo/edit
- **Tab theo dõi công nợ 2 sổ:** `Công nợ Tân Thanh Phương 2026 -` (tổng `13` tab)
- **Mốc cập nhật gần nhất (`30/12/2026`):**
  - Đã thêm **Dòng `R91`** (`96 Cái` Switch PoE công nghiệp `IPS33064P`, TK `108971253640`, thành tiền gồm VAT 8% `78.789.054 đ`), cập nhật `I93 = =I91+G93-H93` (`97.581.054 đ`) và `G94 = =SUM(G12:G91)` (`2.496.600.454 đ`), đồng bộ `ksp.db` (`formula_discrepancy = 0`).
