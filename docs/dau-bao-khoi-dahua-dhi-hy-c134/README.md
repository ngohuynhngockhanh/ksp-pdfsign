# Hồ sơ kỹ thuật: Đầu báo khói quang Dahua `DHI-HY-C134`

- **Mã tài liệu:** `INUT-TECH-HYC134-2026-12`
- **Ngày xác minh thực tế:** `27/12/2026`
- **KSP Drive Folder `#166`:**
  - Thư mục chia sẻ: https://ksp-pdf-signer.p2p.inut.io.vn/d/KOelgJqk2KD9QZNKFx8zEF2nAh8LZQz9
  - Bản đọc trực tuyến (`/report`): https://ksp-pdf-signer.p2p.inut.io.vn/d/KOelgJqk2KD9QZNKFx8zEF2nAh8LZQz9/report
  - Tải PDF A4 (3 trang): https://ksp-pdf-signer.p2p.inut.io.vn/api/public/drive/KOelgJqk2KD9QZNKFx8zEF2nAh8LZQz9/items/1000/view

## Danh mục tệp trong thư mục
- [`HUONG_DAN_DAU_NOI_VA_TEST_DHI_HY_C134.md`](HUONG_DAN_DAU_NOI_VA_TEST_DHI_HY_C134.md) — Tài liệu Markdown đầy đủ (thông số, sơ đồ chân `DHI-TCDZ`, đấu nối `PC817C` `302` = `3 kΩ`, bẫy jumper mass chung, test không dùng khói, latch/reset, code ESP32, phương án dự phòng PNP).
- [`HUONG_DAN_DAU_NOI_VA_TEST_DHI_HY_C134.pdf`](HUONG_DAN_DAU_NOI_VA_TEST_DHI_HY_C134.pdf) — Bản PDF A4 (3 trang) xuất từ `build_pdf.py` (WeasyPrint).
- `build_pdf.py` — Script tạo HTML & PDF A4 nhúng ảnh trực tiếp.
- `sync_drive.py` — Script đồng bộ idempotent lên KSP Drive (giữ cố định token `/d/KOelgJqk2KD9QZNKFx8zEF2nAh8LZQz9`).
- `refs/` — Datasheet (`Rev 001.001`) & User's Manual (`V1.0.3`, `07/2026`) gốc của Dahua.
- `images/` — 6 ảnh thực tế kiểm thử ngày `27/12/2026`.
