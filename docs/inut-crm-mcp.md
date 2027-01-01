# inut-crm MCP

`inut-crm` là MCP Gateway cục bộ cho KSP. Gateway bind tại `127.0.0.1:2037` và gọi REST backend KSP tại `127.0.0.1:2032` bằng session owner; không mở cổng LAN/WAN.

## Transports

- Codex: Streamable HTTP `http://127.0.0.1:2037/mcp`
- agy: Streamable HTTP `http://127.0.0.1:2037/mcp`
- Legacy SDK compatibility: SSE `http://127.0.0.1:2037/sse`
- Diagnostics: `/health` và `/tools`

## Cài đặt

```bash
cp .env.example .env
# Đặt APP_ADMIN_PASSWORD hợp lệ trong .env
./scripts/install-inut-crm-mcp.sh
./scripts/verify-inut-crm-mcp.sh
```

Installer tạo token tại `~/.config/inut-crm/inut-crm.token` với quyền `0600`, cài user service và đăng ký cả Codex lẫn agy. Token không được commit hoặc in ra terminal.
Installer cũng thêm một dòng source idempotent vào `~/.bashrc` để Codex CLI nhận `INUT_CRM_MCP_TOKEN`; mở terminal mới hoặc chạy `source ~/.bashrc` sau lần cài đầu.
Với agy, installer thêm allow-rule giới hạn `mcp(inut-crm/*)` để print/headless mode gọi được riêng các tool của `inut-crm` mà không bật auto-approve cho MCP khác.

## Quy tắc gọi tool

Tool đọc chạy trực tiếp. Tool ghi dùng hai bước:

1. Gọi `mode=prepare` để nhận preview và `confirmation_token`.
2. Gọi lại cùng payload với `mode=execute`, `confirm=true`, token chưa hết hạn.

Token xác nhận dùng một lần và bị vô hiệu khi gateway restart. Thao tác high-risk như ký số, đồng bộ thuế/hóa đơn, gửi Telegram, in SPX, NAS sync và xóa dữ liệu luôn được audit.

Với đồng bộ thuế, dùng `tax_sync` với `operation=auto_sync` để backend tự kiểm tra token và tự giải CAPTCHA bằng `tax.solve_svg_captcha` khi cần. Khoảng ngày có thể gửi bằng `from_date`/`to_date` (MCP tự chuyển sang query schema của backend); không cần gửi `ckey`/`cvalue` thủ công cho luồng này.

Mọi kết quả có `status`, `summary`, `data`, `next_actions`, `artifacts` và `meta`. Dữ liệu e-GP/AI fallback được đánh dấu rõ là `mock`, `cache` hoặc `heuristic`.

## Kiểm tra nhanh

```bash
codex mcp list
agy mcp list
systemctl --user status inut-crm-mcp.service --no-pager
```

Không expose qua MCP các webhook inbound, public share page, raw SQL, shell hoặc endpoint tùy ý.

## Hợp đồng Hộ Kinh Doanh (eKYC Ký tay)

- `hkd_contracts_read` (read): Tra cứu danh bạ Hộ Kinh Doanh (`filters.resource="partners"`), danh sách hợp đồng (`contracts`), chi tiết (`detail` + `id`), hoặc thẩm định chữ ký số (`verify` + `id`).
- `hkd_contracts` (high_risk `prepare_execute`): Tạo/cập nhật HKD (`create_partner`, `update_partner`), tạo/cập nhật hợp đồng (`create_contract`, `update_contract`), tái sử dụng chữ ký eKYC (`reuse_ekyc`), mở khóa ký lại (`unlock_owner`), ký số WIN-CA chọn ngày (`sign_inut`), và đồng bộ Drive Kế toán (`sync_drive`).
- Cổng ký tay di động công khai `/hkd/{token}` (không mở qua MCP) dành riêng cho Chủ Hộ Kinh Doanh ký tay + chụp ảnh chân dung eKYC trực tuyến.

## Zalo Web Bridge (Chrome MacBook Pro)

- `zalo_read` (read): Đọc trạng thái cầu nối Zalo Web (`filters.resource="status"`), danh sách hội thoại đang hiển thị hoặc lọc nhanh cache CRM (`threads`, hỗ trợ `query`/`q`, `tag`, `customer_id`, `due_only`, `unread_only`, `cached`), tìm nhóm/liên hệ (`search` + `query`), đọc tin nhắn theo `thread_id` (`messages` + `id` + tùy chọn `filters.scroll_up_steps`, `filters.expected_name`), và nhật ký gửi (`logs`).
- `zalo_thread_update` (write `prepare_execute`): Gắn tag CRM chuẩn hóa slug (vd. `iNut PC` → `inut-pc`), liên kết `customer_id`, ghi chú và lịch hẹn `follow_up_at` (`YYYY-MM-DD`) qua `PATCH /api/zalo/threads/{thread_id}`.
- `zalo_send` (high_risk `prepare_execute`): Gửi tin nhắn văn bản (`operation="send_text"`), gửi hồ sơ/PDF/ảnh từ KSP Vault (`operation="send_document"`, `payload.id=<doc_pk>`, ưu tiên bản ký số `prefer_signed=true`), hoặc dọn bản nháp ô nhập (`operation="clear_composer"`).
- Mọi thao tác gửi đi qua cầu nối SSH + macOS `osascript` tới tab `https://chat.zalo.me` đang đăng nhập sẵn trên MacBook Pro (không trích xuất cookie/token, không vượt QR/CAPTCHA), bắt buộc khớp `thread_id` và tiêu đề `#header`, hỗ trợ `dry_run`, `idempotency_key`, giới hạn tốc độ và allowlist `zalo_allowed_thread_ids`.
- Endpoint `POST /api/zalo/send-file` (multipart upload trực tiếp) chỉ mở trên REST quản trị/loopback, không mở qua MCP.


## Full-Text Document Index (`doc_index_*` · `/api/doc-index/*`)

| MCP Tool | Mode | REST Route | Purpose |
| :--- | :---: | :--- | :--- |
| `doc_index_search` | `read` | `GET /api/doc-index/search` | Vietnamese accent-insensitive FTS5 search across all Vault docs, OCR pages, and audit flags (`query`, `filters: { doc_type, customer_id, flag_status, has_ocr }`). |
| `doc_index_get` | `read` | `GET /api/doc-index/documents/{id}` / `coverage` / `flags` / `taxonomy` | Document bundle (metadata + OCR pages + links + flags), or `filters: { resource: "coverage" | "flags" | "taxonomy" }`. |
| `doc_index_write` | `prepare_execute` | `POST/PATCH/DELETE /api/doc-index/*` | Operations: `link`, `unlink`, `add_flag`, `update_flag` (`open`/`waived`/`resolved`), `reindex`, `reindex_all`. |
