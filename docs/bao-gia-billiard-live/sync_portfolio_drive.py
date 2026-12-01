#!/usr/bin/env python3
"""Đồng bộ zero-copy Bộ Portfolio Báo giá lẻ & 5 thư mục Video Demo sạch dành riêng cho khách hàng.

Script hoàn toàn idempotent (chạy nhiều lần không tạo trùng thư mục/tệp, giữ cố định token
chia sẻ công khai `/d/<token>`). Tách biệt hoàn toàn với Kho tổng hợp nội bộ.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func, select  # noqa: E402

from app import db, drive  # noqa: E402
from app.config import get_settings  # noqa: E402
from sync_drive import _clone_zero_copy_assets, _sync_pinned_root_file  # noqa: E402

PROJECT_CODE = "BILLIARD-LIVE-PORTFOLIO"
ROOT_NAME = "Billiard Live — Portfolio, Bảng Giá Lẻ & Demo Highlight AI"
ROOT_DESC = (
    "Portfolio & Bảng giá lẻ chính thức giải pháp Billiard Live (iNut JSC): "
    "cấu hình 4 / 8 / 10 / 16 camera (VAT thiết bị 8%, tặng 01 license AI VIP 300k), "
    "bộ tính năng mặc định & nâng cấp AI kèm thư viện Video hướng dẫn, Highlight AI thực tế tại các CLB."
)

SUBFOLDER_SPECS: list[dict] = [
    {
        "name": "01_Video_Huong_Dan_Tren_Dien_Thoai",
        "sort_order": 10,
        "description": "Video hướng dẫn từng bước trên điện thoại (9:16) cách quét QR tải clip & tạo Highlight Bida AI",
        "section_tag": "huong-dan",
        "doc_ids": [457, 469],
        "asset_item_ids": [],
    },
    {
        "name": "02_Highlight_AI_99_Billiards",
        "sort_order": 20,
        "description": "Video giới thiệu & clip Highlight AI thực tế tại chuỗi 99 Billiards kèm ảnh bìa minh họa",
        "section_tag": "99-billiards",
        "doc_ids": [],
        "asset_item_ids": [234, 235, 236, 237, 238],
    },
    {
        "name": "03_Highlight_AI_Zone_9_Billiards",
        "sort_order": 30,
        "description": "5 clip Highlight AI thực tế đủ bộ Carom 3 Băng, Libre, Pool 9-Ball & Pool 15 Bi tại Zone 9 Billiards",
        "section_tag": "zone-9",
        "doc_ids": [],
        "asset_item_ids": [71, 72, 73, 74, 75],
    },
    {
        "name": "04_Highlight_AI_Magic_Arena_Va_NTV",
        "sort_order": 40,
        "description": "Clip Highlight AI thực tế 16:9 Ngang & 9:16 Dọc tại CLB Magic Arena Đà Nẵng & NTV Billiards",
        "section_tag": "magic-ntv",
        "doc_ids": [439, 458, 471, 470],
        "asset_item_ids": [],
    },
    {
        "name": "05_Video_Gioi_Thieu_Bang_Diem_Va_AI_VAR",
        "sort_order": 50,
        "description": "Video & hình ảnh giới thiệu Bảng điểm điện tử Pro Kiosk và Trọng tài AI VAR Bida 4.0",
        "section_tag": "pro-kiosk-var",
        "doc_ids": [],
        "asset_item_ids": [221, 222, 223],
    },
]

ROOT_PINNED_FILES = [
    {
        "path": HERE / "PORTFOLIO_BAO_GIA_LE_BILLIARD_LIVE.pdf",
        "display_name": "PORTFOLIO_BAO_GIA_LE_BILLIARD_LIVE.pdf",
        "note": "Portfolio & Bảng giá lẻ giải pháp Billiard Live (PDF A4 — INUT JSC)",
        "sort_order": 10,
        "section_tag": "portfolio",
    },
    {
        "path": HERE / "PORTFOLIO_BAO_GIA_LE_BILLIARD_LIVE.md",
        "display_name": "PORTFOLIO_BAO_GIA_LE_BILLIARD_LIVE.md",
        "note": "Tài liệu Portfolio & Bảng giá lẻ Billiard Live (bản Markdown)",
        "sort_order": 20,
        "section_tag": "portfolio",
    },
]


def sync(*, allow_missing_root: bool = False) -> dict:
    """Khởi tạo hoặc cập nhật idempotent Kho KSP Drive Portfolio dành cho khách hàng."""
    settings = get_settings()
    sess_gen = db.get_session()
    sess = next(sess_gen)
    try:
        admin_user = sess.scalar(
            select(db.User).where(db.User.role == "admin").order_by(db.User.id.asc())
        )
        admin_id = admin_user.id if admin_user else None

        root = sess.scalar(
            select(db.Folder)
            .where(
                db.Folder.parent_id.is_(None),
                db.Folder.project_code == PROJECT_CODE,
            )
            .order_by(db.Folder.id.asc())
        )
        if root is None:
            root = drive.create_folder_with_optional_preset(
                sess,
                name=ROOT_NAME,
                parent_id=None,
                customer_name="Giải pháp Billiard Live (iNut JSC)",
                project_code=PROJECT_CODE,
                description=ROOT_DESC,
                sort_order=0,
                created_by=admin_id,
            )
        else:
            root.is_archived = False
            root.name = ROOT_NAME
            root.description = ROOT_DESC
            sess.commit()

        root_files_result: list[dict] = []
        for spec in ROOT_PINNED_FILES:
            local_path: Path = spec["path"]
            if allow_missing_root and not local_path.is_file():
                root_files_result.append(
                    {"id": None, "filename": local_path.name, "action": "missing"}
                )
                continue
            root_files_result.append(_sync_pinned_root_file(sess, root, spec, admin_id))

        subfolders_out: list[dict] = []
        for spec in SUBFOLDER_SPECS:
            sub = sess.scalar(
                select(db.Folder)
                .where(
                    db.Folder.parent_id == root.id,
                    db.Folder.name == spec["name"],
                )
                .order_by(db.Folder.id.asc())
            )
            if sub is None:
                sub = drive.create_folder_with_optional_preset(
                    sess,
                    name=spec["name"],
                    parent_id=root.id,
                    customer_name=root.customer_name,
                    project_code=PROJECT_CODE,
                    description=spec["description"],
                    sort_order=spec["sort_order"],
                    created_by=admin_id,
                )
            else:
                sub.is_archived = False
                sub.description = spec["description"]
                sub.sort_order = spec["sort_order"]
                sess.commit()

            doc_attached, doc_skipped = drive.attach_documents_to_folder(
                sess,
                sub,
                spec["doc_ids"],
                section_tag=spec["section_tag"],
                created_by=admin_id,
            )
            asset_added, asset_skipped = _clone_zero_copy_assets(
                sess,
                sub,
                spec["asset_item_ids"],
                section_tag=spec["section_tag"],
                admin_id=admin_id,
            )
            item_count = int(
                sess.scalar(
                    select(func.count(db.FolderItem.id)).where(
                        db.FolderItem.folder_id == sub.id
                    )
                )
                or 0
            )
            subfolders_out.append(
                {
                    "id": sub.id,
                    "name": sub.name,
                    "sort_order": sub.sort_order,
                    "item_count": item_count,
                    "docs_attached": len(doc_attached),
                    "docs_skipped": len(doc_skipped),
                    "assets_added": asset_added,
                    "assets_skipped": asset_skipped,
                }
            )

        share = sess.scalar(
            select(db.FolderShare)
            .where(
                db.FolderShare.folder_id == root.id,
                db.FolderShare.revoked.is_(False),
            )
            .order_by(db.FolderShare.id.asc())
        )
        if share is None:
            share = db.FolderShare(
                folder_id=root.id,
                token=drive.generate_share_token(),
                label="Portfolio Billiard Live — Bảng Giá Lẻ & Video Demo Highlight AI",
                passcode_hash="",
                permission="view_download",
                allow_zip_download=True,
                allow_neac_verify=False,
                include_subfolders=True,
                notify_telegram=True,
                expires_at=None,
                max_views=None,
                view_count=0,
                revoked=False,
                created_by=admin_id,
            )
            sess.add(share)
            sess.commit()
            sess.refresh(share)

        base = settings.public_base_url.rstrip("/")
        tok = share.token
        return {
            "root_folder_id": root.id,
            "root_name": root.name,
            "share_token": tok,
            "drive_url": f"{base}/d/{tok}",
            "report_url": f"{base}/d/{tok}/report",
            "zip_url": f"{base}/api/public/drive/{tok}/download.zip",
            "root_files": root_files_result,
            "subfolders": subfolders_out,
        }
    finally:
        try:
            next(sess_gen)
        except StopIteration:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Đồng bộ Portfolio Billiard Live lên KSP Drive.")
    parser.add_argument(
        "--init",
        action="store_true",
        help="Khởi tạo cây thư mục và share token ngay cả khi chưa có tệp PDF/MD gốc.",
    )
    args = parser.parse_args()
    print(json.dumps(sync(allow_missing_root=args.init), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
