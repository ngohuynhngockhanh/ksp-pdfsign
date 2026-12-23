"""CLI hỗ trợ lập Biên bản điều chỉnh / thay thế / hủy & Bản nháp Hóa đơn điều chỉnh trên iHOADON.

Mặc định chỉ tạo bản nháp (GHI_TAM) hoặc xuất PDF biên bản chưa ký để xem trước;
chỉ ký số USB Token WIN-CA và gửi email người mua khi truyền cờ tường minh.
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app import ihoadon, ihoadon_sign, signing, storage, token_backend  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.schemas import AgentTarget, Rect, SignRequest  # noqa: E402

VN_TZ = timezone(timedelta(hours=7))


def _load_products(args: argparse.Namespace) -> list[dict]:
    if getattr(args, "products_json", ""):
        return json.loads(Path(args.products_json).read_text(encoding="utf-8"))
    return [{
        "product_name": args.product_name,
        "unit_code": args.unit_code,
        "unit_name": args.unit_name,
        "quantity": args.quantity,
        "price": args.price,
        "amount": round(args.quantity * args.price),
        "vat": args.vat,
        "adjustment_form": args.product_adjustment_form,
        "order": 1,
    }]


def _parse_coordinate_box(coord_raw: str, *, min_height: float = 72.0) -> tuple[float, float, float, float]:
    """Chuyển chuỗi tọa độ iHOADON ('x1;x2;y1;y2' hoặc 'x1;y1') sang box (x1, y1, x2, y2) PDF BL."""
    parts = [float(p.strip()) for p in str(coord_raw or "").split(";") if p.strip()]
    if len(parts) == 4:
        lx, rx = sorted((parts[0], parts[1]))
        by, ty = sorted((parts[2], parts[3]))
        if (ty - by) < min_height:
            top = ty + 4.0
            bottom = max(top - min_height, 18.0)
            return (lx, bottom, rx, top)
        return (lx, by, rx, ty)
    if len(parts) == 2:
        x1, y1 = parts
        return (x1, max(y1 - 20.0, 18.0), x1 + 240.0, y1 + 52.0)
    raise RuntimeError(f"Định dạng tọa độ ký không hợp lệ từ iHOADON: {coord_raw!r}")


def _pick_active_cert(certs: list, *, tax_code: str = "4401053694", now: datetime | None = None) -> str:
    """Chọn chứng thư số còn hạn khớp MST (ưu tiên WIN-CA rồi tới hạn xa nhất)."""
    matched = [c for c in certs if not tax_code or tax_code in (getattr(c, "subject", "") or "")]
    if not matched:
        raise RuntimeError(f"Không tìm thấy chứng thư số MST {tax_code} trên máy Windows")

    ref_naive = (now or datetime.now()).replace(tzinfo=None)
    active = []
    for cert in matched:
        valid_to_raw = str(getattr(cert, "valid_to", "") or "").strip()
        if valid_to_raw:
            try:
                exp_dt = datetime.fromisoformat(valid_to_raw.replace("Z", "+00:00")).replace(tzinfo=None)
                if exp_dt <= ref_naive:
                    continue
            except ValueError:
                pass
        active.append(cert)

    if not active:
        raise RuntimeError(f"Tất cả chứng thư số MST {tax_code} trên máy Windows đều đã hết hạn")

    chosen = max(
        active,
        key=lambda c: (
            1 if "WINCA" in (getattr(c, "issuer", "") or "").upper() else 0,
            str(getattr(c, "valid_to", "") or ""),
        ),
    )
    return str(chosen.id)


def _sign_report_pdf_with_winca(
    settings,
    client: ihoadon.Client,
    pdf_bytes: bytes,
    *,
    win_ip: str = "",
) -> bytes:
    """Ký số PDF biên bản tại tọa độ 11SignSeller11 bằng USB Token WIN-CA qua Windows SSH."""
    import io
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter

    coord_info = client.get_report_sign_coordinate(pdf_bytes, key="11SignSeller11")
    coord_raw = str(coord_info.get("coordinate") or "").strip()
    page_sign = str(coord_info.get("pageSign") or "PAGE_LAST").strip()
    if not coord_raw or ";" not in coord_raw:
        raise RuntimeError(f"Không lấy được tọa độ ký 11SignSeller11 từ iHOADON: {coord_info}")

    x1, y1, x2, y2 = _parse_coordinate_box(coord_raw)
    page_count = int(IncrementalPdfFileWriter(io.BytesIO(pdf_bytes)).prev.root["/Pages"]["/Count"])
    page_idx = max(page_count - 1, 0) if page_sign == "PAGE_LAST" else max(int(page_sign) - 1, 0)

    host = win_ip or settings.agent_default_ip or "192.168.1.12"
    pin = ihoadon_sign._resolve_token_pin(settings)
    if not pin:
        raise RuntimeError("Thiếu TOKEN_PIN trong .env để ký USB Token WIN-CA")
    certs = token_backend.list_certs(settings, host, "")
    cert_id = _pick_active_cert(certs, tax_code=(settings.ihoadon_tax_code or "4401053694").strip())

    temp_doc_id = storage.save_upload(pdf_bytes, suffix=".pdf")
    req = SignRequest(
        doc_id=temp_doc_id,
        agent=AgentTarget(ip=host, admin_password="", pin=pin),
        cert_id=cert_id,
        rect=Rect(page=page_idx, x1=x1, y1=y1, x2=x2, y2=y2),
    )
    signed_doc_id, _label = signing.sign_document(settings, req)
    return storage.read_doc(signed_doc_id)


def _build_report_from_args(client: ihoadon.Client, args: argparse.Namespace) -> dict:
    origin = client.invoice_detail(args.origin_id)
    today = datetime.now(VN_TZ).strftime("%Y-%m-%d")
    symbol = args.symbol or client.next_report_symbol(int((args.date or today)[:4]))
    return client.build_adjustment_report_payload(
        origin,
        doc_relate_symbol=symbol,
        doc_relate_date=args.date or today,
        adjustment_reason=args.reason,
        adjustment_content_before=args.before,
        adjustment_content_after=args.after,
        buyer_surrogate_name=args.buyer_rep,
        buyer_surrogate_position=args.buyer_pos,
        buyer_mobile=args.buyer_mobile,
        email=args.email,
        report_type=args.type,
        signature_status="NGUOI_BAN_KY" if getattr(args, "sign_seller", False) else "CHUA_KY",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Công cụ lập Biên bản & Hóa đơn điều chỉnh iHOADON")
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add_report_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--origin-id", required=True, help="UUID hóa đơn gốc trên iHOADON")
        p.add_argument("--type", default="DIEU_CHINH", choices=["DIEU_CHINH", "THAY_THE", "HUY"])
        p.add_argument("--symbol", default="", help="Số biên bản (mặc định tự tăng NN/YYYY/BB-ĐCHĐ)")
        p.add_argument("--date", default="", help="Ngày biên bản YYYY-MM-DD (mặc định hôm nay)")
        p.add_argument("--reason", required=True, help="Lý do điều chỉnh/thay thế/hủy")
        p.add_argument("--before", required=True, help="Nội dung trước điều chỉnh")
        p.add_argument("--after", required=True, help="Nội dung sau điều chỉnh")
        p.add_argument("--buyer-rep", default="", help="Người đại diện bên mua")
        p.add_argument("--buyer-pos", default="Giám đốc", help="Chức vụ bên mua")
        p.add_argument("--buyer-mobile", default="", help="SĐT bên mua")
        p.add_argument("--email", default="", help="Email nhận biên bản")

    p_prev = sub.add_parser("preview-report", help="Xuất PDF biên bản chưa ký để xem trước")
    add_report_args(p_prev)
    p_prev.add_argument("--out", required=True, help="Đường dẫn lưu PDF xem trước")

    p_rep = sub.add_parser("create-report", help="Tạo/cập nhật biên bản trên iHOADON (tùy chọn ký số bên bán)")
    add_report_args(p_rep)
    p_rep.add_argument("--report-id", default="", help="UUID biên bản sẵn có để PUT cập nhật thay vì POST mới")
    p_rep.add_argument("--sign-seller", action="store_true", help="Ký số WIN-CA bên bán tại 11SignSeller11")
    p_rep.add_argument("--win-ip", default="", help="IP máy Windows gắn USB Token")
    p_rep.add_argument("--out", default="", help="Đường dẫn lưu bản PDF biên bản")

    p_mail = sub.add_parser("send-report-email", help="Gửi email biên bản cho người mua ký số")
    p_mail.add_argument("--report-id", required=True, help="UUID biên bản trên iHOADON")
    p_mail.add_argument("--email", required=True, help="Email hoặc danh sách cách nhau bởi dấu ;")

    p_draft = sub.add_parser("create-draft", help="Tạo bản nháp GHI_TAM hóa đơn điều chỉnh (type=5)")
    p_draft.add_argument("--origin-id", required=True, help="UUID hóa đơn gốc trên iHOADON")
    p_draft.add_argument("--reason", required=True, help="Lý do điều chỉnh (destroy_reason)")
    p_draft.add_argument("--symbol", default="", help="Số văn bản thỏa thuận (doc_relate_symbol)")
    p_draft.add_argument("--date", default="", help="Ngày văn bản thỏa thuận YYYY-MM-DD")
    p_draft.add_argument("--adjustment-form", default="TANG_GIAM", choices=["TANG_GIAM", "THONG_TIN"])
    p_draft.add_argument("--adjustment-object", default="HH_DV", choices=["HH_DV", "TANG_GIAM", "KHAC_GIAM", "KHAC_TANG", "KHAC"])
    p_draft.add_argument("--products-json", default="", help="File JSON danh sách invoice_products")
    p_draft.add_argument("--product-name", default="", help="Tên hàng hóa/dịch vụ (khi không dùng --products-json)")
    p_draft.add_argument("--unit-code", default="goi")
    p_draft.add_argument("--unit-name", default="Gói")
    p_draft.add_argument("--quantity", type=float, default=1)
    p_draft.add_argument("--price", type=float, default=0)
    p_draft.add_argument("--vat", default="-1")
    p_draft.add_argument("--product-adjustment-form", default="GIAM", choices=["GIAM", "TANG", ""])
    p_draft.add_argument("--pdf-out", default="", help="Tải PDF nháp vừa tạo về đường dẫn này")

    args = parser.parse_args()
    settings = get_settings()

    with ihoadon.Client(settings) as client:
        if args.cmd == "preview-report":
            payload = _build_report_from_args(client, args)
            fname, pdf_bytes = client.preview_invoice_report_pdf(payload)
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(pdf_bytes)
            print(json.dumps({
                "status": "ok",
                "file_name": fname,
                "out": str(out_path),
                "doc_relate_symbol": payload["invoice_report"]["doc_relate_symbol"],
                "doc_relate_date": payload["invoice_report"]["doc_relate_date"],
                "bytes": len(pdf_bytes),
            }, ensure_ascii=False, indent=2))
            return 0

        if args.cmd == "create-report":
            payload = _build_report_from_args(client, args)
            fname, pdf_bytes = client.preview_invoice_report_pdf(payload)
            if args.sign_seller:
                pdf_bytes = _sign_report_pdf_with_winca(settings, client, pdf_bytes, win_ip=args.win_ip)
                payload["invoice_report"]["seller_sign_date"] = datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S")
                payload["invoice_report"]["seller_sign_position"] = ""
                payload["invoice_report"]["json_data"]["seller_sign_name"] = (
                    payload["invoice_report"]["json_data"]["seller_name"]
                )
            payload["invoice_report"]["file_content"] = base64.b64encode(pdf_bytes).decode("ascii")
            if args.out:
                out_path = Path(args.out)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(pdf_bytes)
            if args.report_id:
                created = client.update_invoice_report(args.report_id, payload)
            else:
                created = client.create_invoice_report(payload)
            print(json.dumps(created, ensure_ascii=False, indent=2))
            return 0

        if args.cmd == "send-report-email":
            res = client.send_invoice_report_email(args.report_id, args.email)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0

        if args.cmd == "create-draft":
            products = _load_products(args)
            res = client.create_adjustment_draft(
                args.origin_id,
                products=products,
                destroy_reason=args.reason,
                doc_relate_symbol=args.symbol,
                doc_relate_date=args.date,
                adjustment_form=args.adjustment_form,
                adjustment_object=args.adjustment_object,
            )
            if args.pdf_out and res.get("id"):
                _fname, pdf_bytes = client.invoice_pdf(res["id"])
                out_path = Path(args.pdf_out)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(pdf_bytes)
                res["pdf_out"] = str(out_path)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
