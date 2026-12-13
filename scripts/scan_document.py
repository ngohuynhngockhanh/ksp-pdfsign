#!/home/ksp/ksp-pdfsign/backend/.venv/bin/python
"""CLI quét tài liệu từ xa qua máy scan Fujitsu fi-6230 (AArch64 Gateway 77.88.207.29:14129 -> KSP PDFSign).

Mặc định gọi qua REST API nội bộ `http://127.0.0.1:2032/api/scanner/*` kèm loopback Bearer token
(`/home/ksp/.config/inut-crm/inut-crm.token`) để dùng chung khóa máy scan và phiên xem trước với Web UI.

Ví dụ:
  ./scripts/scan_document.py --status
  ./scripts/scan_document.py --quick-save --duplex --dpi 300 --color
  ./scripts/scan_document.py --quick-save --duplex --dpi 300 --gray --customer-id 12 --folder-id 5
  ./scripts/scan_document.py --flatbed --dpi 300 --color --title "Giay phep kinh doanh"
  ./scripts/scan_document.py --cancel <job_id>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

DEFAULT_API_BASE = os.environ.get("KSP_BACKEND_URL", "http://127.0.0.1:2032").rstrip("/")
DEFAULT_TOKEN_FILE = os.environ.get(
    "INUT_CRM_MCP_TOKEN_FILE",
    str(Path.home() / ".config" / "inut-crm" / "inut-crm.token"),
)


def _load_bearer_token(token_file: str) -> str:
    p = Path(token_file).expanduser()
    if not p.is_file():
        raise RuntimeError(f"Không tìm thấy tệp token loopback: {p}")
    token = p.read_text(encoding="utf-8").strip()
    if not token:
        raise RuntimeError(f"Tệp token loopback trống: {p}")
    return token


def _client(api_base: str, token: str, timeout: float = 30.0) -> httpx.Client:
    return httpx.Client(
        base_url=api_base.rstrip("/"),
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
        timeout=timeout,
        follow_redirects=False,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Quét tài liệu từ xa (duplex 300 DPI -> PDF + OCR tiêu đề trang 1) vào KSP PDFSign"
    )
    parser.add_argument("--api-base", default=DEFAULT_API_BASE, help=f"URL backend KSP (mặc định: {DEFAULT_API_BASE})")
    parser.add_argument("--token-file", default=DEFAULT_TOKEN_FILE, help="Đường dẫn token loopback Bearer")

    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--status", action="store_true", help="Kiểm tra trạng thái gateway & máy scan Fujitsu")
    mode_group.add_argument("--config", action="store_true", help="Xem cấu hình máy scan hiện tại")
    mode_group.add_argument("--cancel", metavar="JOB_ID", help="Hủy tác vụ quét đang chạy")

    src_group = parser.add_mutually_exclusive_group()
    src_group.add_argument("--duplex", action="store_true", help="Quét 2 mặt ADF Duplex (mặc định)")
    src_group.add_argument("--simplex", action="store_true", help="Quét 1 mặt ADF Front")
    src_group.add_argument("--flatbed", action="store_true", help="Quét mặt kính phẳng Flatbed")

    color_group = parser.add_mutually_exclusive_group()
    color_group.add_argument("--color", action="store_true", help="Quét màu (mặc định — giữ con dấu đỏ)")
    color_group.add_argument("--gray", action="store_true", help="Quét thang xám (nhỏ gọn)")
    color_group.add_argument("--lineart", action="store_true", help="Quét đen trắng 1-bit CCITT Group4 (siêu nhẹ)")

    parser.add_argument("--dpi", type=int, default=300, help="Độ phân giải DPI (100–600, mặc định: 300)")
    parser.add_argument(
        "--page-size",
        default="a4",
        choices=["a4", "letter", "legal", "auto"],
        help="Khổ giấy (mặc định: a4)",
    )
    parser.add_argument(
        "--quick-save",
        action="store_true",
        help="Quét nhanh & Tự lưu ngay vào Kho hồ sơ KSP sau khi OCR tiêu đề trang 1",
    )
    parser.add_argument("--session-id", default=None, help="Nối thêm trang vào phiên quét có sẵn")
    parser.add_argument("--customer-id", type=int, default=None, help="ID khách hàng cần gán")
    parser.add_argument("--order-id", type=int, default=None, help="ID đơn hàng cần gán")
    parser.add_argument("--folder-id", type=int, default=None, help="ID thư mục KSP Drive để tự động đính kèm")
    parser.add_argument("--doc-type", default=None, help="Loại hồ sơ (bbbg, hop_dong, hoa_don, bao_gia, ...)")
    parser.add_argument("--title", default=None, help="Tiêu đề tùy chỉnh (bỏ trống để tự trích từ OCR trang 1)")
    parser.add_argument("--note", default=None, help="Ghi chú hồ sơ")
    parser.add_argument("--no-blank-drop", action="store_true", help="Tắt tự ẩn trang trắng")
    parser.add_argument("--no-deskew", action="store_true", help="Tắt tự nắn thẳng trang nghiêng")
    parser.add_argument("--no-ocr", action="store_true", help="Tắt tự OCR tiêu đề trang 1")
    parser.add_argument("--no-df-detect", action="store_true", help="Tắt cảm biến kéo giấy đôi (dùng cho hóa đơn dán keo)")
    parser.add_argument("--notify-telegram", action="store_true", help="Gửi thông báo Telegram sau khi lưu")
    parser.add_argument("--timeout", type=int, default=300, help="Thời gian chờ tối đa (giây, mặc định: 300)")

    args = parser.parse_args()
    token = _load_bearer_token(args.token_file)

    with _client(args.api_base, token) as client:
        if args.status:
            r = client.get("/api/scanner/status")
            r.raise_for_status()
            print(json.dumps(r.json(), ensure_ascii=False, indent=2))
            return 0

        if args.config:
            r = client.get("/api/scanner/config")
            r.raise_for_status()
            print(json.dumps(r.json(), ensure_ascii=False, indent=2))
            return 0

        if args.cancel:
            r = client.post(f"/api/scanner/jobs/{args.cancel}/cancel")
            r.raise_for_status()
            print(json.dumps(r.json(), ensure_ascii=False, indent=2))
            return 0

        source = "flatbed" if args.flatbed else ("adf_simplex" if args.simplex else "adf_duplex")
        color_mode = "lineart" if args.lineart else ("gray" if args.gray else "color")

        payload = {
            "source": source,
            "dpi": args.dpi,
            "color_mode": color_mode,
            "page_size": args.page_size,
            "double_feed_detect": not args.no_df_detect,
            "auto_drop_blank": not args.no_blank_drop,
            "auto_deskew": not args.no_deskew,
            "auto_ocr_title": not args.no_ocr,
            "auto_save": bool(args.quick_save),
            "session_id": args.session_id,
            "customer_id": args.customer_id,
            "order_id": args.order_id,
            "folder_id": args.folder_id,
            "doc_type": args.doc_type,
            "note": args.note,
            "title_override": args.title,
            "notify_telegram": bool(args.notify_telegram),
        }

        start_resp = client.post("/api/scanner/jobs", json=payload)
        if start_resp.status_code >= 400:
            print(f"Lỗi khởi tạo lệnh quét (HTTP {start_resp.status_code}): {start_resp.text}", file=sys.stderr)
            return 1
        job = start_resp.json()
        job_id = job["job_id"]
        print(f"Đã bắt đầu job={job_id} session={job['session_id']} ({source}, {args.dpi} DPI, {color_mode})...", file=sys.stderr)

        deadline = time.monotonic() + max(15, args.timeout)
        last_seen = (-1, "")
        while True:
            poll = client.get(f"/api/scanner/jobs/{job_id}")
            poll.raise_for_status()
            state = poll.json()
            status_str = state.get("status", "")
            key = (state.get("pages_received", 0), status_str)
            if key != last_seen:
                print(
                    f"  status={status_str} pages={state.get('pages_received', 0)}/{state.get('pages_scanned', 0)} "
                    f"blank={state.get('blank_count', 0)} ocr={state.get('ocr_status')}",
                    file=sys.stderr,
                )
                last_seen = key

            if status_str in ("ready", "saved", "empty", "partial", "cancelled", "error"):
                # Đợi thêm tối đa 15s nếu ở chế độ preview mà OCR trang 1 vẫn đang chạy
                if status_str == "ready" and state.get("ocr_status") == "running" and time.monotonic() < deadline:
                    time.sleep(0.8)
                    continue
                print(json.dumps(state, ensure_ascii=False, indent=2))
                return 0 if status_str in ("ready", "saved", "empty", "partial") else 1

            if time.monotonic() >= deadline:
                print(f"Quá thời gian chờ ({args.timeout}s) cho job {job_id}", file=sys.stderr)
                return 2
            time.sleep(0.8)


if __name__ == "__main__":
    raise SystemExit(main())
