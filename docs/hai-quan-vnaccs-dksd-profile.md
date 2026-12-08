# Hồ Sơ Chuẩn Hóa Tài Khoản Hải Quan & VNACCS — INUT JSC

> Tài liệu tham chiếu chuẩn lưu trong kho `ksp-pdfsign` sau khi hoàn tất rà soát, làm sạch dữ liệu và cập nhật chữ ký số trên hệ thống Đăng ký và quản lý người sử dụng của Cục Hải quan (`https://dksd.customs.gov.vn/client/external`) theo Công văn `21692/CHQ-CNTT` (15/09/2026) và `23474/CHQ-CNTT` (26/10/2026).  
> **Lưu ý bảo mật:** Tài liệu này chỉ lưu mã định danh công khai và quy trình tra cứu/vận hành — **không lưu** mật khẩu đăng nhập cổng, mật khẩu khai báo VNACCS, mã PIN USB ký số hoặc khóa truy cập Terminal vào Git.

---

## 1. Thông tin định danh Hải quan & VNACCS chính thức

| Hạng mục | Giá trị chuẩn | Ghi chú |
|---|---|---|
| **Doanh nghiệp (Tiếng Việt)** | `CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT` | Đã sửa từ tên cá nhân cũ không dấu |
| **Doanh nghiệp (Tiếng Anh)** | `INUT TECHNOLOGY DEVELOPMENT AND INVESTMENT JOINT STOCK COMPANY` | Viết tắt: `INUT JSC` |
| **Mã số thuế / Số ĐKKD** | `4401053694` | Năm thành lập: `2018` (`10/08/2018`) |
| **Mã chương NSNN (mới sau 01/07/2025)** | **`854`** | Công ty cổ phần ngoài nhà nước thuộc `Thuế cơ sở 7 tỉnh Đắk Lắk` (thay mã cũ `754`; không dùng `855` của DNTN) |
| **Địa chỉ hành chính mới** | `Tỉnh Đắk Lắk, Phường Tuy Hòa` | Chi tiết: `161 Trường Chinh, Phường Tuy Hòa, Tỉnh Đắk Lắk` |
| **Lĩnh vực hoạt động** | `Vận chuyển, Xuất nhập khẩu` | SĐT DN & Đại diện: `0972768491` • Website: `https://inut.vn` |
| **User Code doanh nghiệp (5 ký tự)** | **`CB617`** | Tài khoản quản trị cổng DKSD: `4401053694` |
| **Mã VNACCS nhân viên khai báo (8 ký tự)** | **`CB617001`** | Gồm User Code `CB617` + User ID `001` (dùng điền vào ECUS5-VNACCS) |
| **Nhân viên khai báo / Đại diện PL** | `NGÔ HUỲNH NGỌC KHÁNH` | CCCD: `054096010424` • Ngày sinh: `29/11/1996` |
| **Email nhận OTP & thông báo Hải quan** | `ngohuynhngockhanh@gmail.com` | Trạng thái xác thực: `Xác thực thành công` ở cả 2 tài khoản |
| **Mã Terminal VNACCS hoạt động** | **`BC976C`**, **`BC966C`** | Xem khóa truy cập Terminal trực tiếp tại Tab 3 `Thông tin Terminal` |
| **Chữ ký số USB đang kích hoạt** | **`WINCA`** | Serial: `540116541cb8fb02e1f2b9ec34486ddf` • Hiệu lực: `27/04/2024` $\rightarrow$ `15/06/2027` |

---

## 2. Kết quả phê duyệt chuẩn hóa (hoàn tất ngày 08/12/2026)

1. **Phase 1 — Tài khoản quản trị (`CW_NKHQ_QLTKQT` • `4401053694` / `CB617`):**
   - Mã hồ sơ: `ENT_AD-U-26000058106` (`profileId: 632048`, `versionId: 858821`, Version `3`).
   - Thời điểm phê duyệt: `08/12/2026 14:37:00` — `[JOB] Tự động phê duyệt!` (`Sửa > Đồng ý (Tự động)` / `Kích hoạt`).
2. **Phase 2 — Tài khoản người khai Hải quan (`CW_NKHQ_TC` • `CB617001` / `User ID: 001`):**
   - Hồ sơ: `profileId: 397495`, `versionIdOfficial: 859086`.
   - Thời điểm phê duyệt: `08/12/2026 14:51:00` — `[JOB] Tự động phê duyệt!` (`Sửa > Đồng ý (Tự động)` / `Kích hoạt`).
   - Đã chuẩn hóa họ tên có dấu (`NGÔ HUỲNH NGỌC KHÁNH`), bổ sung ngày sinh (`29/11/1996`), xác thực Email OTP, tích hợp lại CKS `WINCA` và cập nhật lại mật khẩu khai báo VNACCS.

---

## 3. Cách tra cứu Mã VNACCS (`CB617001`) và Terminal trên cổng `dksd.customs.gov.vn`

Sau khi đăng nhập `https://dksd.customs.gov.vn/client/external` bằng tài khoản quản trị `4401053694`:

- **Cách 1 (Nhanh nhất — xem trọn bộ User ID + Terminal):**
  1. Mở menu **`CW_NKHQ_QLTKQT: Quản lý tài khoản quản trị đối với người sử dụng`**.
  2. Chọn tab **`Thông tin tài khoản khai báo`** để xem danh sách `User ID` (`CB617001`).
  3. Chọn tab **`Thông tin Terminal`** để xem `Terminal ID` (`BC976C`, `BC966C`) và khóa truy cập Terminal khi cấu hình máy trạm ECUS5-VNACCS.
- **Cách 2 (Xem/sửa hồ sơ từng nhân viên khai báo):**
  1. Mở menu **`CW_NKHQ_TC: Tra cứu thông tin đăng ký người sử dụng`**.
  2. Đổi bộ lọc **`Trạng thái`** từ mặc định sang **`Kích hoạt`** rồi bấm **`Tìm kiếm`**.
  3. Bấm dấu **`⋮`** ở cuối dòng `054096010424` $\rightarrow$ **`Xem chi tiết`** (hoặc **`Sửa`**): mục `Thông tin tài khoản người khai Hải quan` hiển thị `Tên đăng nhập: CB617001` và `User ID: 001`.

---

## 4. Hạ tầng Plugin CKS & Lưu ý khi gia hạn USB ký số (trước 15/06/2027)

- **Máy cài đặt (`windows-dev` — `192.168.1.12`):**
  - Plugin CKS chính thức của Cục Hải quan (`eSign_v20261028`): `C:\pro\eSignCustoms_v20261028\Esign\CertCA.exe` (lắng nghe `http://localhost:18686`, có shortcut Desktop `Plugin CKS Hai Quan (CertCA)`).
  - Hồ sơ Chrome riêng: `C:\Users\KSP\AppData\Local\Google\Chrome\DKSD_HaiQuan_Profile` (đã cấp sẵn quyền site `Local network` và `Apps on device` cho `https://dksd.customs.gov.vn` để Chrome không chặn kết nối tới `localhost:18686`).
- **Quy trình cập nhật lại khi gia hạn chữ ký số mới:**
  1. Cắm USB ký số mới và chạy `CertCA.exe`.
  2. Vào `CW_NKHQ_QLTKQT` $\rightarrow$ `Sửa thông tin`: xóa dòng CKS cũ, bấm `+ Nhập chữ ký số` $\rightarrow$ `USB ký số` $\rightarrow$ `Tích hợp CKS` $\rightarrow$ chọn đúng chứng thư còn hạn $\rightarrow$ `Lưu` $\rightarrow$ `Gửi cập nhật`.
  3. Lặp lại bước tích hợp CKS tương tự ở `CW_NKHQ_TC` (`Trạng thái = Kích hoạt` $\rightarrow$ `CB617001` $\rightarrow$ `Sửa`) và ký xác nhận nếu cổng yêu cầu.
- **Đồng bộ phần mềm ECUS5-VNACCS:** Mỗi khi thay đổi mật khẩu khai báo VNACCS của `CB617001` trên `CW_NKHQ_TC`, cần cập nhật lại mật khẩu tương ứng trong phần mềm ECUS5-VNACCS và thông báo cho đơn vị khai thuê (nếu dùng chung `CB617001`).

---

## 5. Hồ sơ ảnh chụp & biên bản lưu trữ trên KSP Drive

- **KSP Drive Folder `#113`** (*40 tệp: Biên bản hoàn tất, 33 ảnh chụp từng bước khảo sát/chuẩn hóa/phê duyệt, 2 tài liệu HDSD chính thức của Cục Hải quan*):  
  `https://ksp-pdf-signer.p2p.inut.io.vn/d/9oL7KhtGGxyiEK3P_YRNhMALeKkL1tzD`
