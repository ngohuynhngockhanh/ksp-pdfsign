#!/usr/bin/env python3
"""Tự động kiểm định 7 lớp, ký số USB Token WIN-CA và phát hành hóa đơn iHOADON một lần theo lịch."""
from __future__ import annotations

import argparse
import fcntl
import io
import json
import secrets
import subprocess
import sys
import time
import traceback
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
from sqlalchemy import select

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import db as app_db, ihoadon, ihoadon_sign, settings_store, storage, telegram  # noqa: E402
from app.config import Settings, get_settings  # noqa: E402
from app.db import Document, Share  # noqa: E402

VN_TZ = ihoadon_sign.VN_TZ


def _remove_cron_tag(tag: str) -> bool:
    """Xóa mọi dòng crontab kết thúc bằng '# <tag>' để job chỉ chạy đúng 1 lần."""
    clean_tag = (tag or "").strip()
    if not clean_tag:
        return False
    marker = f"# {clean_tag}"
    res = subprocess.run(["crontab", "-l"], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return False
    lines = res.stdout.splitlines()
    kept = [ln for ln in lines if not ln.rstrip().endswith(marker)]
    if len(kept) == len(lines):
        return False
    new_text = "\n".join(kept).rstrip() + ("\n" if kept else "")
    proc = subprocess.run(["crontab", "-"], input=new_text, text=True, capture_output=True, check=False)
    return proc.returncode == 0


@contextmanager
def _issue_lock(data_path: Path, invoice_id: str):
    lock_path = data_path / f"scheduled_issue_{invoice_id}.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _send_telegram_text(settings: Settings, text: str) -> None:
    db = next(app_db.get_session())
    try:
        chats = telegram.admin_chat_ids(db)
    finally:
        db.close()
    if not chats or not telegram.is_configured(settings):
        return
    tg = telegram.TelegramClient(settings)
    try:
        for chat_id in chats:
            tg.send_message(chat_id, text, speak_tts=False)
    finally:
        tg.close()


def _format_ddmmyyyy(raw_date: str) -> str:
    part = str(raw_date or "")[:10]
    try:
        return datetime.strptime(part, "%Y-%m-%d").strftime("%d%m%Y")
    except ValueError:
        return datetime.now(VN_TZ).strftime("%d%m%Y")


def _save_issued_to_vault(
    settings: Settings,
    detail: dict[str, Any],
    pdf_bytes: bytes,
    invoice_id: str,
) -> tuple[int, str]:
    db = next(app_db.get_session())
    try:
        so_hd = str(detail.get("invoice_number") or "issued").strip()
        series = str(detail.get("invoice_series") or "").strip()
        date_tag = _format_ddmmyyyy(str(detail.get("invoice_date") or ""))
        tax_code = str(settings.ihoadon_tax_code or "4401053694").strip()
        filename = f"ihoadon_{tax_code}_{so_hd}_{series}_{date_tag}.pdf"
        buyer = str(detail.get("customer_name") or detail.get("buyer_name") or "").strip()
        cqt = str(detail.get("tax_authority_code") or "").strip()
        total_label = f"{round(float(detail.get('total_payment') or 0)):,.0f}".replace(",", ".")
        note = (
            f"iHOADON DA_XUAT · {series} số {so_hd} · "
            f"{'Mã CQT ' + cqt if cqt else 'Đã ký số CKS'} · {buyer} · {total_label}đ"
        )
        now = datetime.now(timezone.utc)
        doc = db.scalar(
            select(Document).where(
                Document.source_system == "ihoadon_issued",
                Document.source_external_id == invoice_id,
            )
        )
        if doc is None:
            doc_id = storage.save_upload(pdf_bytes, suffix=".pdf")
            doc = Document(
                doc_id=doc_id,
                filename=filename,
                signer_name=buyer,
                signed=True,
                note=note,
                customer_id=None,
                doc_type="hoa_don",
                source_system="ihoadon_issued",
                source_external_id=invoice_id,
                source_synced_at=now,
            )
            db.add(doc)
            db.flush()
        else:
            storage.write_doc(doc.doc_id, pdf_bytes, suffix=".pdf")
            doc.filename = filename
            doc.signed = True
            doc.note = note
            doc.source_synced_at = now

        share = db.scalar(
            select(Share)
            .where(Share.document_id == doc.id)
            .order_by(Share.expires_at.desc())
        )
        if share is None:
            share = Share(
                token=secrets.token_urlsafe(16),
                document_id=doc.id,
                expires_at=datetime.now(timezone.utc).replace(tzinfo=None)
                + timedelta(days=settings.share_default_days),
            )
            db.add(share)
        db.commit()
        db.refresh(doc)
        db.refresh(share)
        share_url = f"{settings.public_base_url.rstrip('/')}/s/{share.token}"
        return int(doc.id), share_url
    finally:
        db.close()


def _render_first_page_png(pdf_bytes: bytes, dpi: int = 150) -> bytes:
    doc = pdfium.PdfDocument(pdf_bytes)
    bitmap = doc[0].render(scale=dpi / 72.0)
    buf = io.BytesIO()
    bitmap.to_pil().save(buf, format="PNG")
    return buf.getvalue()


def _send_issued_telegram(
    settings: Settings,
    detail: dict[str, Any],
    pdf_bytes: bytes,
    pdf_filename: str,
    xml_bytes: bytes,
    xml_filename: str,
    png_bytes: bytes,
    share_url: str,
) -> None:
    db = next(app_db.get_session())
    try:
        chats = telegram.admin_chat_ids(db)
    finally:
        db.close()
    if not chats or not telegram.is_configured(settings):
        return
    so_hd = str(detail.get("invoice_number") or "").strip()
    series = str(detail.get("invoice_series") or "").strip()
    inv_date = str(detail.get("invoice_date") or "").strip()
    cqt = str(detail.get("tax_authority_code") or "").strip() or "(đang chờ CQT cấp mã)"
    verify_code = str(detail.get("verify_code") or "").strip()
    buyer = str(detail.get("customer_name") or detail.get("buyer_name") or "").strip()
    cccd = str(detail.get("buyer_id_card") or "").strip()
    mst = str(detail.get("buyer_tax_code") or "").strip()
    id_line = f"MST: {mst}" if mst else (f"CCCD: {cccd}" if cccd else "Khách lẻ")
    total_label = f"{round(float(detail.get('total_payment') or 0)):,.0f}".replace(",", ".")

    caption = (
        f"✅ ĐÃ KÝ SỐ & PHÁT HÀNH HÓA ĐƠN iHOADON\n"
        f"• Số HĐ: {so_hd} · Ký hiệu: {series}\n"
        f"• Ngày xuất: {inv_date}\n"
        f"• Mã CQT: {cqt}\n"
        + (f"• Mã tra cứu: {verify_code}\n" if verify_code else "")
        + f"• Khách hàng: {buyer} ({id_line})\n"
        f"• Tổng tiền: {total_label} đ\n"
        f"• Link xem online: {share_url}"
    )

    tg = telegram.TelegramClient(settings)
    try:
        for chat_id in chats:
            tg.send_photo(
                chat_id,
                png_bytes,
                filename=f"hoa-don-{so_hd}-{series}.png",
                caption=caption,
                mime_type="image/png",
                speak_tts=False,
            )
            tg.send_document(
                chat_id,
                pdf_bytes,
                filename=pdf_filename,
                caption=f"PDF hóa đơn đã phát hành số {so_hd} ({series})",
                mime_type="application/pdf",
                speak_tts=False,
            )
            tg.send_document(
                chat_id,
                xml_bytes,
                filename=xml_filename,
                caption=f"XML gốc TT78 đã ký số & cấp mã CQT — HĐ {so_hd} ({series})",
                mime_type="application/zip",
                speak_tts=False,
            )
    finally:
        tg.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Ký số và phát hành hóa đơn iHOADON một lần theo lịch.")
    parser.add_argument("--invoice-id", required=True, help="UUID hóa đơn nháp trên iHOADON")
    parser.add_argument("--expected-date", default="", help="Ngày dự kiến xuất YYYY-MM-DD (UTC+7)")
    parser.add_argument("--cancel-file", default="", help="Đường dẫn cờ hủy; nếu tồn tại sẽ dừng an toàn")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ kiểm định 7 lớp + tự ký thử Token, không phát hành")
    parser.add_argument("--notify-telegram", action="store_true", help="Gửi kết quả qua Telegram cho admin")
    parser.add_argument("--remove-cron-tag", default="", help="Xóa dòng crontab kết thúc bằng '# <tag>' sau khi chạy live")
    args = parser.parse_args()

    settings_store.reload_settings()
    settings = get_settings()
    today_vn = datetime.now(VN_TZ).strftime("%Y-%m-%d")

    if args.expected_date and today_vn != args.expected_date:
        msg = f"Bỏ qua phát hành {args.invoice_id}: ngày hiện tại {today_vn} != ngày dự kiến {args.expected_date}"
        print(msg)
        if not args.dry_run and args.remove_cron_tag:
            _remove_cron_tag(args.remove_cron_tag)
        return 0

    if args.cancel_file and Path(args.cancel_file).exists():
        msg = f"Đã hủy phát hành hóa đơn {args.invoice_id} theo cờ hủy ({args.cancel_file})."
        print(msg)
        if not args.dry_run:
            if args.notify_telegram:
                try:
                    _send_telegram_text(settings, f"⏹️ {msg}")
                except Exception:  # noqa: BLE001
                    traceback.print_exc()
            if args.remove_cron_tag:
                _remove_cron_tag(args.remove_cron_tag)
        return 0

    if args.dry_run:
        with ihoadon.Client(settings) as client:
            res = ihoadon_sign.sign_and_issue_draft(
                client,
                args.invoice_id,
                settings,
                dry_run=True,
                run_token_self_test=True,
            )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ready_to_issue") else 1

    # --- LIVE ONE-SHOT ISSUANCE ---
    try:
        with _issue_lock(settings.data_path, args.invoice_id):
            with ihoadon.Client(settings) as client:
                current = client.invoice_detail(args.invoice_id)
                if str(current.get("status") or "") == "DA_XUAT":
                    msg = (
                        f"ℹ️ Hóa đơn {args.invoice_id} đã phát hành trước đó "
                        f"(số {current.get('invoice_number')}/{current.get('invoice_series')}). Cron đã tự dừng."
                    )
                    print(msg)
                    if args.notify_telegram:
                        _send_telegram_text(settings, msg)
                    return 0

                sign_res = ihoadon_sign.sign_and_issue_draft(
                    client,
                    args.invoice_id,
                    settings,
                    dry_run=False,
                )

                # Chờ tối đa ~15s để CQT trả mã cấp trên chi tiết nếu chưa kịp về ngay lúc export
                issued_detail = client.invoice_detail(args.invoice_id)
                for _ in range(5):
                    if str(issued_detail.get("tax_authority_code") or "").strip():
                        break
                    time.sleep(3)
                    issued_detail = client.invoice_detail(args.invoice_id)

                _raw_pdf_name, pdf_bytes = client.invoice_pdf(args.invoice_id)
                xml_name, xml_bytes = client.invoice_xml_zip(args.invoice_id)

            so_hd = str(issued_detail.get("invoice_number") or sign_res.get("invoice_number") or "").strip()
            series = str(issued_detail.get("invoice_series") or "C26TPK").strip()
            date_tag = _format_ddmmyyyy(str(issued_detail.get("invoice_date") or ""))
            tax_code = str(settings.ihoadon_tax_code or "4401053694").strip()
            pdf_filename = f"ihoadon_{tax_code}_{so_hd}_{series}_{date_tag}.pdf"

            vault_doc_id, share_url = _save_issued_to_vault(settings, issued_detail, pdf_bytes, args.invoice_id)
            png_bytes = _render_first_page_png(pdf_bytes, dpi=150)

            if args.notify_telegram:
                _send_issued_telegram(
                    settings,
                    issued_detail,
                    pdf_bytes,
                    pdf_filename,
                    xml_bytes,
                    xml_name or f"ihoadon_{so_hd}_{series}.zip",
                    png_bytes,
                    share_url,
                )

            print(
                json.dumps(
                    {
                        "issued": True,
                        "invoice_id": args.invoice_id,
                        "invoice_number": so_hd,
                        "invoice_series": series,
                        "tax_authority_code": issued_detail.get("tax_authority_code"),
                        "verify_code": issued_detail.get("verify_code"),
                        "vault_doc_id": vault_doc_id,
                        "share_url": share_url,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        if args.notify_telegram:
            try:
                _send_telegram_text(
                    settings,
                    f"❌ Lỗi khi tự động ký xuất hóa đơn {args.invoice_id}: {exc}\n"
                    f"Cron job đã tự gỡ lịch để tránh lặp lại — vui lòng kiểm tra log và xử lý thủ công.",
                )
            except Exception:  # noqa: BLE001
                traceback.print_exc()
        return 1
    finally:
        if args.remove_cron_tag:
            removed = _remove_cron_tag(args.remove_cron_tag)
            print(f"cron_tag_removed({args.remove_cron_tag})={removed}")


if __name__ == "__main__":
    raise SystemExit(main())
