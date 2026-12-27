#!/usr/bin/env python3
"""Đồng bộ tài liệu kỹ thuật đầu báo khói quang Dahua DHI-HY-C134 lên KSP Drive (idempotent)."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
os.chdir(REPO_ROOT)
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app import db, drive, storage_drive  # noqa: E402
from app.config import get_settings  # noqa: E402

PROJECT_CODE = "DAHUA-HY-C134-2026-12"
ROOT_NAME = "Hướng dẫn Đấu nối & Test Đầu báo khói Dahua DHI-HY-C134 (27/12/2026)"
ROOT_DESC = (
    "Tài liệu kỹ thuật thực chiến (INUT-TECH-HYC134-2026-12): Sơ đồ chân đế DHI-TCDZ theo Manual V1.0.3 (07/2026), "
    "kết quả đo kiểm thực tế, cách đấu qua opto cách ly PC817C (302 = 3 kΩ) với ESP32 ZENOPCB.VN, xử lý bẫy "
    "jumper mass chung, quy trình test không dùng khói và cơ chế Reset chốt tự giữ (latch)."
)

FILES_TO_PUBLISH = [
    {
        "path": HERE / "HUONG_DAN_DAU_NOI_VA_TEST_DHI_HY_C134.pdf",
        "display_name": "HUONG_DAN_DAU_NOI_VA_TEST_DHI_HY_C134.pdf",
        "note": "Bản PDF A4 hoàn chỉnh (sơ đồ SVG, tính toán trở 302, ảnh thực tế & checklist an toàn)",
        "section_tag": "tai-lieu-pdf",
        "sort_order": 5,
        "is_pinned": True,
    },
    {
        "path": HERE / "HUONG_DAN_DAU_NOI_VA_TEST_DHI_HY_C134.md",
        "display_name": "HUONG_DAN_DAU_NOI_VA_TEST_DHI_HY_C134.md",
        "note": "Bản đọc trực tuyến (/report) kèm code mẫu ESP32 và phương án dự phòng PNP",
        "section_tag": "tai-lieu-md",
        "sort_order": 10,
        "is_pinned": True,
    },
    {
        "path": HERE / "refs" / "DHI-HY-C134-Datasheet-Rev001.001.pdf",
        "display_name": "DHI-HY-C134-Datasheet-Rev001.001.pdf",
        "note": "Datasheet gốc chính hãng Dahua (Rev 001.001)",
        "section_tag": "tai-lieu-hang",
        "sort_order": 20,
        "is_pinned": False,
    },
    {
        "path": HERE / "refs" / "DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf",
        "display_name": "DHI-HY-C134-User-Manual-V1.0.3-2026-07.pdf",
        "note": "User's Manual gốc chính hãng Dahua V1.0.3 (07/2026 — Modify wiring)",
        "section_tag": "tai-lieu-hang",
        "sort_order": 25,
        "is_pinned": False,
    },
    {
        "path": HERE / "images" / "01-tem-dau-bao-dhi-hy-c134.jpg",
        "display_name": "01-tem-dau-bao-dhi-hy-c134.jpg",
        "note": "Ảnh thực tế tem gốc Dahua DHI-HY-C134 (2026-08)",
        "section_tag": "anh-thuc-te",
        "sort_order": 30,
        "is_pinned": False,
    },
    {
        "path": HERE / "images" / "02-de-dhi-tcdz-dau-day.jpg",
        "display_name": "02-de-dhi-tcdz-dau-day.jpg",
        "note": "Ảnh thực tế đấu dây trên đế DHI-TCDZ",
        "section_tag": "anh-thuc-te",
        "sort_order": 35,
        "is_pinned": False,
    },
    {
        "path": HERE / "images" / "03-module-opto-817-302.jpg",
        "display_name": "03-module-opto-817-302.jpg",
        "note": "Ảnh module opto cách ly PC817C 2 kênh (trở 302 = 3 kΩ) gắn trên ZENOPCB.VN",
        "section_tag": "anh-thuc-te",
        "sort_order": 40,
        "is_pinned": False,
    },
    {
        "path": HERE / "images" / "04-bay-jumper-sang-gia.jpg",
        "display_name": "04-bay-jumper-sang-gia.jpg",
        "note": "Ảnh hiện tượng sáng giả khi mass G chưa cách ly",
        "section_tag": "anh-thuc-te",
        "sort_order": 45,
        "is_pinned": False,
    },
    {
        "path": HERE / "images" / "05-buong-quang-chu-y.jpg",
        "display_name": "05-buong-quang-chu-y.jpg",
        "note": "Ảnh buồng quang chữ Y (2 mắt phát trên, 1 mắt thu dưới)",
        "section_tag": "anh-thuc-te",
        "sort_order": 50,
        "is_pinned": False,
    },
    {
        "path": HERE / "images" / "06-test-gia-lap-khoi-bao-chay.jpg",
        "display_name": "06-test-gia-lap-khoi-bao-chay.jpg",
        "note": "Ảnh LED2 sáng đứng chốt báo cháy khi đặt giấy trắng",
        "section_tag": "anh-thuc-te",
        "sort_order": 55,
        "is_pinned": False,
    },
]


def _save_local_asset(local_path: Path) -> storage_drive.StoredDriveFile:
    ext = storage_drive.validate_filename_extension(local_path.name)
    raw = local_path.read_bytes()
    storage_drive.validate_magic_bytes(raw[:4096], ext)
    digest = hashlib.sha256(raw).hexdigest()
    sid = uuid.uuid4().hex
    tmp_path = storage_drive._drive_dir().resolve() / f"{sid}{ext}.part"
    try:
        tmp_path.write_bytes(raw)
        return storage_drive._finalize_saved_file(tmp_path, sid, ext, len(raw), digest)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _upsert_file(sess, folder: db.Folder, spec: dict, admin_id: int | None) -> dict:
    local_path: Path = spec["path"]
    if not local_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy tệp cục bộ: {local_path}")

    raw = local_path.read_bytes()
    new_sha = hashlib.sha256(raw).hexdigest()
    orig_name = local_path.name[:255]

    existing = sess.scalar(
        select(db.FolderItem)
        .where(
            db.FolderItem.folder_id == folder.id,
            db.FolderItem.item_kind == "asset",
            db.FolderItem.original_filename == orig_name,
        )
        .order_by(db.FolderItem.id.asc())
    )

    if existing is not None:
        disk_ok = bool(storage_drive.find_asset_path(existing.storage_doc_id, existing.file_ext))
        if existing.sha256 == new_sha and disk_ok:
            existing.is_pinned = bool(spec["is_pinned"])
            existing.sort_order = int(spec["sort_order"])
            existing.note = spec["note"]
            existing.section_tag = spec["section_tag"]
            existing.updated_at = drive.utc_now()
            sess.commit()
            return {"id": existing.id, "filename": orig_name, "size": len(raw), "action": "unchanged"}

        old_sid = existing.storage_doc_id
        old_tid = existing.thumb_doc_id
        stored = _save_local_asset(local_path)
        existing.storage_doc_id = stored.storage_doc_id
        existing.thumb_doc_id = stored.thumb_doc_id
        existing.display_name = spec["display_name"][:255]
        existing.mime_type = stored.mime_type
        existing.file_ext = stored.file_ext
        existing.file_size = stored.file_size
        existing.sha256 = stored.sha256
        existing.media_meta_json = drive.dump_json_dict(stored.media_meta)
        existing.section_tag = spec["section_tag"]
        existing.note = spec["note"]
        existing.sort_order = int(spec["sort_order"])
        existing.is_pinned = bool(spec["is_pinned"])
        existing.updated_at = drive.utc_now()
        folder.updated_at = drive.utc_now()
        sess.commit()
        drive.gc_unreferenced_drive_assets(
            sess,
            {old_sid} if old_sid else set(),
            {old_tid} if old_tid else set(),
        )
        return {"id": existing.id, "filename": orig_name, "size": len(raw), "action": "updated"}

    stored = _save_local_asset(local_path)
    item = db.FolderItem(
        folder_id=folder.id,
        item_kind="asset",
        document_id=None,
        storage_doc_id=stored.storage_doc_id,
        thumb_doc_id=stored.thumb_doc_id,
        display_name=spec["display_name"][:255],
        original_filename=orig_name,
        section_tag=spec["section_tag"],
        mime_type=stored.mime_type,
        file_ext=stored.file_ext,
        file_size=stored.file_size,
        sha256=stored.sha256,
        media_meta_json=drive.dump_json_dict(stored.media_meta),
        note=spec["note"],
        sort_order=int(spec["sort_order"]),
        is_pinned=bool(spec["is_pinned"]),
        created_by=admin_id,
    )
    sess.add(item)
    folder.updated_at = drive.utc_now()
    sess.commit()
    sess.refresh(item)
    return {"id": item.id, "filename": orig_name, "size": len(raw), "action": "created"}


def sync() -> dict:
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
                customer_name="iNut JSC — Kỹ thuật Phần cứng & IoT",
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

        results = [_upsert_file(sess, root, spec, admin_id) for spec in FILES_TO_PUBLISH]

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
                label=ROOT_NAME,
                passcode_hash="",
                permission="view_download",
                allow_zip_download=True,
                allow_neac_verify=False,
                include_subfolders=True,
                notify_telegram=False,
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
        pdf_item = next((r for r in results if r["filename"] == "HUONG_DAN_DAU_NOI_VA_TEST_DHI_HY_C134.pdf"), None)
        return {
            "folder_id": root.id,
            "folder_name": root.name,
            "drive_url": f"{base}/d/{tok}",
            "report_url": f"{base}/d/{tok}/report",
            "pdf_view_url": f"{base}/api/public/drive/{tok}/items/{pdf_item['id']}/view" if pdf_item else "",
            "pdf_download_url": f"{base}/api/public/drive/{tok}/items/{pdf_item['id']}/download" if pdf_item else "",
            "zip_url": f"{base}/api/public/drive/{tok}/download.zip",
            "items": results,
        }
    finally:
        try:
            next(sess_gen)
        except StopIteration:
            pass


if __name__ == "__main__":
    print(json.dumps(sync(), ensure_ascii=False, indent=2))
