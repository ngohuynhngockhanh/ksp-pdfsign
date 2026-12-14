---
name: import-origin-dossier
description: Lập, ẩn giá tuyệt đối trên Tờ khai Hải quan A11 và ký số WIN-CA Bộ hồ sơ Xác nhận nguồn gốc xuất xứ hàng hóa nhập khẩu (kèm Mã vạch thông quan & Packing List không giá), lưu KSP PDFSign, đồng bộ NAS và gửi xem trước Telegram / Email khách hàng. Chỉ dùng cho hàng nhập khẩu loại hình A11 bán lại nội địa (không áp dụng cho thiết bị tự sản xuất dùng factory-release-certificate).
---

# Quy trình Lập Hồ sơ Xác nhận Nguồn gốc Xuất xứ Hàng hóa Nhập khẩu (Tờ khai A11 che giá)

## 1. Nguyên tắc pháp lý bắt buộc (Luật VN 2025–2026)

1. **KHÔNG tự đặt tên văn bản là `"C/O"` hoặc `"CO thương mại"`**:
   - Hàng nhập khẩu theo loại hình **A11** (*Nhập kinh doanh tiêu dùng*) bán nội địa tại Việt Nam không thuộc diện cấp C/O. Tự chế tài liệu mang tên C/O hoặc tự ý sửa số liệu tờ khai vi phạm *Điều 44 NĐ 98/2020/NĐ-CP*, *K4 Đ16 Luật Đấu thầu 22/2023/QH15*, và có thể cấu thành rủi ro theo *Điều 341 BLHS*.
   - **Tên văn bản chuẩn hợp pháp**: **`GIẤY XÁC NHẬN NGUỒN GỐC XUẤT XỨ HÀNG HÓA NHẬP KHẨU`** (*Imported Goods Origin & Customs Declaration Confirmation*), đối chiếu trực tiếp: **HĐĐT bán ra + BBBG ↔ Model/Mã HS/SL ↔ Tờ khai Hải quan A11 ↔ Xuất xứ (`CN`)**.
2. **Căn cứ pháp lý ẩn giá đầu vào**:
   - **Khoản 2 Điều 119 Nghị định 214/2025/NĐ-CP** (hiệu lực 04/08/2025, kế thừa K2 Đ111 NĐ 24/2024/NĐ-CP): Thanh toán không căn cứ vào đơn giá đầu vào của nhà thầu.
   - Bản sao Tờ khai A11 đính kèm bắt buộc ghi rõ: *"BẢN SAO TỜ KHAI HẢI QUAN (ĐÃ ẨN GIÁ TRỊ & TIỀN THUẾ ĐỂ BẢO MẬT KINH DOANH THEO K2 Đ119 NĐ 214/2025/NĐ-CP — CAM KẾT ĐÚNG BẢN GỐC ĐÃ THÔNG QUAN)"* thay vì đóng dấu "Sao y" trống trơn (*NĐ 30/2020/NĐ-CP*).
3. **Tuyệt đối KHÔNG dùng Commercial Invoice (CI) có giá nhập** để ghép vào hồ sơ. Chỉ ghép:
   - Trang 1: Giấy xác nhận nguồn gốc xuất xứ INUT (chữ ký XNK + **chỉ 01 dấu tròn & chữ ký tươi trên trang bìa** + ký số PAdES WIN-CA đúng mốc `/M` của BBBG / ngày hóa đơn).
   - Phụ lục 1: Bản sao Tờ khai A11 đã **True-Redaction** ngay tại Excel VNACCS 7N gốc (`backend/app/customs_redaction.py`) trước khi xuất PDF qua LibreOffice + Audit Gate `0` giá lộ (kèm dải ghi chú bảo mật 2 dòng, mặc định không đóng dấu lặp lại lên các trang tờ khai; chỉ truyền `--stamp-customs` nếu cần).
   - Phụ lục 2: Bảng kê Mã vạch Hải quan thông quan (`MaVach_*.pdf`) xác nhận `Trạng thái: Thông quan`.
   - Phụ lục 3+: Phiếu đóng gói `Packing List` (đã qua OCR/text check `0` giá), `Manufacturer's CO/CQ` (nếu có), hoặc GCN kiểm định (`--extra-pdf "<path>::<nhãn>"`).

---

## 2. Những trường bắt buộc che trên Tờ khai VNACCS 7N

Module `backend/app/customs_redaction.py` tự động xóa ngay trên sheet `TKN` trong bộ nhớ (không sửa file gốc) và kiểm tra hậu kiểm bằng cả `pdfplumber` lẫn `pdftotext`:
- **Trang 1**: `P45` (`Tổng trị giá hóa đơn`), `J46` (`Tổng trị giá tính thuế`), `J47` (`Tổng hệ số phân bổ trị giá`), `L55` (`Phí vận chuyển`), `V56` (`Phí bảo hiểm`), `J58:AB62` (`Khoản điều chỉnh`), **`D64` (`Chi tiết khai trị giá` — ô merged chứa thẳng tiền USD cước & tổng trị giá)**, `H68:H73`, `X68`, `X69`, `AB70:AB72` (thuế NK/GTGT, bảo lãnh, tỷ giá).
- **Trang 2**: `D85:D86` nếu chứa số tiền, `Tổng số tiền thuế chậm nộp`.
- **Từng dòng hàng `<01>..`**: `Trị giá hóa đơn`, `Đơn giá hóa đơn`, `Trị giá tính thuế (S)/(M)`, `Đơn giá tính thuế`, `Số tiền thuế` & `Số tiền miễn giảm` (Thuế NK và Thuế GTGT).
- **Giữ nguyên vẹn**: Số tờ khai, loại hình `A11`, ngày ĐK, `HQCPNHCM`, nhà xuất khẩu, số vận đơn, số & ngày Invoice, mã HS, mô tả/model hàng hóa, số lượng, `CN - CHINA`.

---

## 3. Lệnh thực thi chuẩn

### Dry-run & Inspect hình ảnh trước khi phát hành
```bash
./scripts/issue_import_origin_dossier.py \
  --invoice-no 35 --invoice-series C26TPK --declaration-no 108557295010 \
  --dry-run \
  --out-pdf /tmp/dossier_35.pdf \
  --preview-dir /tmp/pages_35
```

### Phát hành chính thức, ký số WIN-CA & gửi xem trước Telegram (chưa email khách)
```bash
./scripts/issue_import_origin_dossier.py \
  --invoice-no 35 --invoice-series C26TPK --declaration-no 108557295010 \
  --send-telegram
```

### Gửi Email cho khách hàng SAU KHI đã được duyệt
```bash
./scripts/issue_import_origin_dossier.py \
  --send-email-only --doc-pks <pk_list> \
  --email-to kythuattudonghoaiot@gmail.com \
  --email-cc khanhnhn@inut.vn
```

---

## 4. Danh mục 5 đơn cảm biến của Công ty CP Kỹ thuật Tự động hoá IoT (Anh Vũ Văn Thắng – Sơn La)

* Quy ước gửi Email cố định cho khách hàng này: **`To: kythuattudonghoaiot@gmail.com`**, **luôn `CC: khanhnhn@inut.vn`** *(chỉ gửi khi người dùng xác nhận đồng ý gửi email)*.

| HĐĐT bán ra | Ngày HĐ | Hàng hóa & Số lượng | Số Tờ khai A11 | Nhà cung cấp (CN) | Ghi chú phụ lục đặc biệt |
|---|---:|---|---|---|---:|
| `22/C26TPK` | `19/07/2026` | 1× `HCRZ-LD100` | `108441630360` | Xiamen Haichuan Runze | Có PL `Samples PL-INUT-26003` + MaVach |
| `35/C26TPK` | `27/08/2026` | 2× `HCRZ-LD100` + 1× `HCRZ-LL100` | `108557295010` | Xiamen Haichuan Runze | Có PL `Samples PL-INUT-26004` + MaVach |
| `39/C26TPK` | `18/09/2026` | 4× `HCRZ-LD100` | `108630898130` | Xiamen Haichuan Runze | Thiếu PL riêng (chỉ có MaVach) |
| `45/C26TPK` | `28/09/2026` | 1× `HD-RG-TSS` | `108661925150` | Honde Technology | Có PL `3840PACKING LIST` + MaVach |
| `52/C26TPK` | `05/10/2026` | 2× `HCRZ-LL100` | `108682929610` | Xiamen Haichuan Runze | Thiếu PL; có **GCN Kiểm định KTTV `TV1810926`** (`f1a1f28d6cef4926ac2d41b807bae190.pdf`) |

---

## 5. Quy tắc bảo mật & kiểm thử bắt buộc

1. Không dùng `factory-release-certificate` để cấp GCN xuất xưởng cho cảm biến thương mại nhập khẩu — chỉ dùng `issue_import_origin_dossier.py` với `doc_type='xuat_xu_nhap_khau'`.
2. Nếu một tờ khai ghép nhiều khách hàng, truyền `--keep-lines 1,2` để ẩn toàn bộ dòng hàng không liên quan.
3. Chạy `backend/.venv/bin/pytest backend/tests/test_import_origin_dossier.py` sau mọi chỉnh sửa `customs_redaction.py` hoặc `giay_xac_nhan_xuat_xu_nhap_khau.html`.
