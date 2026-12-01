#!/usr/bin/env python3
"""Đồng bộ zero-copy Báo giá tổng hợp + 6 thư mục con Video/Highlight AI lên KSP Drive.

Script hoàn toàn idempotent (chạy nhiều lần không tạo trùng thư mục/tệp, giữ cố định token
chia sẻ công khai `/d/<token>`). Không di chuyển, sửa hay xóa các thư mục/tệp gốc đã cấp.
"""
from __future__ import annotations

import hashlib
import json
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import delete, func, select  # noqa: E402

from app import db, drive, storage_drive  # noqa: E402
from app.config import get_settings  # noqa: E402

PROJECT_CODE = "BILLIARD-LIVE-MASTER-HUB"
LEGACY_PORTFOLIO_PROJECT_CODE = "BILLIARD-LIVE-PORTFOLIO"
ROOT_NAME = "Billiard Live — Portfolio, Báo Giá, Hướng Dẫn & Thư Viện Highlight AI"
ROOT_DESC = (
    "Kho Portfolio & video demo chính thức giải pháp Billiard Live (iNut JSC): "
    "Portfolio Bảng giá lẻ (4 / 8 / 10 / 16 camera · VAT 8% · tặng 01 license AI VIP 300k), "
    "video hướng dẫn trên điện thoại và thư viện Highlight AI / AI VAR thực tế tại các CLB."
)

INTERNAL_FILENAMES_TO_PURGE = {
    "BANG_GIA_PHAN_MEM_BILLIARD_LIVE.pdf",
    "BANG_GIA_PHAN_MEM_BILLIARD_LIVE.md",
    "PORTFOLIO_BAO_GIA_LE_BILLIARD_LIVE.md",
}
SUBFOLDER_PURGE_MAP: dict[str, set[str]] = {
    "03_Highlight_AI_99_Billiards": {"99-billiards-caption-dang-bai.md"},
    "06_Video_Ads_Pro_Kiosk_Va_AI_VAR": {"bida-facebook-ad-copy.md"},
}

SUBFOLDER_SPECS: list[dict] = [
    {
        "name": "01_Bao_Gia_Mau_PDF",
        "sort_order": 10,
        "description": "Portfolio & Bảng giá lẻ chính thức giải pháp Billiard Live (PDF A4 — INUT JSC)",
        "section_tag": "bao-gia-mau",
        "doc_ids": [],
        "asset_item_ids": [],
    },
    {
        "name": "02_Video_Huong_Dan_AI_Tren_Dien_Thoai",
        "sort_order": 20,
        "description": "Video hướng dẫn từng bước trên điện thoại (9:16 · giọng Việt Kokoro TTS · che hoàn toàn URL) tạo Highlight Bida AI",
        "section_tag": "huong-dan-ai",
        "doc_ids": [457, 469],
        "asset_item_ids": [],
    },
    {
        "name": "03_Highlight_AI_99_Billiards",
        "sort_order": 30,
        "description": "Bộ Video Marketing dọc 9:16 & 3 clip Highlight AI thực tế tại chuỗi 99 Billiards (CS6 · CS9 · CS11 VIP) kèm ảnh bìa Thumbnail",
        "section_tag": "99-billiards",
        "doc_ids": [],
        "asset_item_ids": [234, 235, 236, 237, 238],
    },
    {
        "name": "04_Highlight_AI_Zone_9_Billiards",
        "sort_order": 40,
        "description": "5 clip Highlight AI thực tế đủ bộ Carom 3 Băng · Carom Libre · Pool 9-Ball · Pool 15 Bi tại Zone 9 Billiards",
        "section_tag": "zone-9",
        "doc_ids": [],
        "asset_item_ids": [71, 72, 73, 74, 75],
    },
    {
        "name": "05_Highlight_AI_Magic_Arena_Va_NTV",
        "sort_order": 50,
        "description": "Clip Highlight AI thực tế 16:9 Ngang & 9:16 TikTok/Reels tại Magic Arena Đà Nẵng & NTV Billiards",
        "section_tag": "magic-ntv",
        "doc_ids": [439, 458, 471, 470],
        "asset_item_ids": [],
    },
    {
        "name": "06_Video_Ads_Pro_Kiosk_Va_AI_VAR",
        "sort_order": 60,
        "description": "Video & hình ảnh giới thiệu Bảng điểm Pro Kiosk và Trọng tài AI VAR Bida 4.0",
        "section_tag": "ads-kiosk-var",
        "doc_ids": [],
        "asset_item_ids": [221, 222, 223],
    },
]

ROOT_PINNED_FILES = [
    {
        "path": HERE / "PORTFOLIO_BAO_GIA_LE_BILLIARD_LIVE.pdf",
        "display_name": "PORTFOLIO_BAO_GIA_LE_BILLIARD_LIVE.pdf",
        "note": "Portfolio & Bảng giá lẻ giải pháp Billiard Live — 4/8/10/16 cam + AI VIP (PDF A4 — INUT JSC)",
        "sort_order": 10,
        "section_tag": "portfolio",
        "quote_sort_order": 1,
    },
]


def _save_local_asset(local_path: Path) -> storage_drive.StoredDriveFile:
    """Lưu tệp cục bộ vào storage Drive bằng bộ kiểm tra đuôi & magic bytes chuẩn."""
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


def _sync_pinned_root_file(
    sess,
    root_folder: db.Folder,
    spec: dict,
    admin_id: int | None,
) -> dict:
    local_path: Path = spec["path"]
    if not local_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy tệp cục bộ: {local_path}")

    raw = local_path.read_bytes()
    new_sha = hashlib.sha256(raw).hexdigest()
    orig_name = local_path.name[:255]

    existing = sess.scalar(
        select(db.FolderItem)
        .where(
            db.FolderItem.folder_id == root_folder.id,
            db.FolderItem.item_kind == "asset",
            db.FolderItem.original_filename == orig_name,
        )
        .order_by(db.FolderItem.id.asc())
    )

    if existing is not None:
        disk_ok = bool(storage_drive.find_asset_path(existing.storage_doc_id, existing.file_ext))
        if existing.sha256 == new_sha and disk_ok:
            changed = False
            if not existing.is_pinned:
                existing.is_pinned = True
                changed = True
            if existing.sort_order != spec["sort_order"]:
                existing.sort_order = spec["sort_order"]
                changed = True
            if changed:
                existing.updated_at = drive.utc_now()
                sess.commit()
            return {"id": existing.id, "filename": orig_name, "action": "unchanged"}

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
        existing.sort_order = spec["sort_order"]
        existing.is_pinned = True
        existing.updated_at = drive.utc_now()
        root_folder.updated_at = drive.utc_now()
        sess.commit()
        drive.gc_unreferenced_drive_assets(
            sess,
            {old_sid} if old_sid else set(),
            {old_tid} if old_tid else set(),
        )
        return {"id": existing.id, "filename": orig_name, "action": "updated"}

    stored = _save_local_asset(local_path)
    item = db.FolderItem(
        folder_id=root_folder.id,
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
        sort_order=spec["sort_order"],
        is_pinned=True,
        created_by=admin_id,
    )
    sess.add(item)
    root_folder.updated_at = drive.utc_now()
    sess.commit()
    sess.refresh(item)
    return {"id": item.id, "filename": orig_name, "action": "created"}


def _clone_zero_copy_assets(
    sess,
    dest_folder: db.Folder,
    source_item_ids: list[int],
    *,
    section_tag: str,
    admin_id: int | None,
) -> tuple[int, int]:
    """Ánh xạ zero-copy các FolderItem asset có sẵn vào thư mục con, chống trùng theo storage_doc_id."""
    if not source_item_ids:
        return 0, 0
    existing_sids = set(
        sess.scalars(
            select(db.FolderItem.storage_doc_id).where(
                db.FolderItem.folder_id == dest_folder.id,
                db.FolderItem.item_kind == "asset",
            )
        ).all()
    )
    added = 0
    skipped = 0
    for idx, src_id in enumerate(source_item_ids, start=1):
        src = sess.get(db.FolderItem, src_id)
        if not src or src.item_kind != "asset" or not src.storage_doc_id:
            skipped += 1
            continue
        if src.storage_doc_id in existing_sids:
            skipped += 1
            continue
        if not storage_drive.find_asset_path(src.storage_doc_id, src.file_ext):
            skipped += 1
            continue
        cloned = db.FolderItem(
            folder_id=dest_folder.id,
            item_kind="asset",
            document_id=None,
            storage_doc_id=src.storage_doc_id,
            thumb_doc_id=src.thumb_doc_id,
            display_name=src.display_name,
            original_filename=src.original_filename,
            section_tag=section_tag,
            mime_type=src.mime_type,
            file_ext=src.file_ext,
            file_size=src.file_size,
            sha256=src.sha256,
            media_meta_json=src.media_meta_json,
            note=src.note,
            sort_order=src.sort_order or (idx * 10),
            is_pinned=False,
            created_by=admin_id,
        )
        sess.add(cloned)
        existing_sids.add(src.storage_doc_id)
        added += 1
    if added:
        dest_folder.updated_at = drive.utc_now()
        sess.commit()
    return added, skipped


def _delete_folder_item_rows(
    sess,
    rows: list[db.FolderItem],
    gc_sids: set[str],
    gc_tids: set[str],
) -> int:
    """Xóa danh sách FolderItem khỏi DB (chỉ xóa liên kết thư mục, không xóa Document gốc)."""
    if not rows:
        return 0
    removed_ids = []
    for row in rows:
        removed_ids.append(row.id)
        if row.storage_doc_id:
            gc_sids.add(row.storage_doc_id)
        if row.thumb_doc_id:
            gc_tids.add(row.thumb_doc_id)
    sess.execute(
        delete(db.FolderAccessLog).where(db.FolderAccessLog.item_id.in_(removed_ids))
    )
    sess.execute(delete(db.FolderItem).where(db.FolderItem.id.in_(removed_ids)))
    sess.commit()
    return len(removed_ids)


def _purge_items_by_filename(
    sess,
    folder_id: int,
    filenames: set[str],
    gc_sids: set[str],
    gc_tids: set[str],
) -> int:
    """Xóa các FolderItem có original_filename nằm trong danh sách cần gỡ khỏi một thư mục."""
    if not filenames:
        return 0
    rows = sess.scalars(
        select(db.FolderItem).where(
            db.FolderItem.folder_id == folder_id,
            db.FolderItem.original_filename.in_(filenames),
        )
    ).all()
    return _delete_folder_item_rows(sess, rows, gc_sids, gc_tids)


def _purge_unlisted_document_items(
    sess,
    folder_id: int,
    allowed_doc_ids: list[int],
    gc_sids: set[str],
    gc_tids: set[str],
) -> int:
    """Gỡ các FolderItem dạng document không nằm trong allowed_doc_ids (giữ nguyên Document gốc)."""
    stmt = select(db.FolderItem).where(
        db.FolderItem.folder_id == folder_id,
        db.FolderItem.item_kind == "document",
    )
    if allowed_doc_ids:
        stmt = stmt.where(db.FolderItem.document_id.not_in(allowed_doc_ids))
    rows = sess.scalars(stmt).all()
    return _delete_folder_item_rows(sess, rows, gc_sids, gc_tids)


def _sync_zero_copy_pinned_into_subfolder(
    sess,
    dest_folder: db.Folder,
    root_folder_id: int,
    specs: list[dict],
    *,
    section_tag: str,
    admin_id: int | None,
    gc_sids: set[str],
    gc_tids: set[str],
) -> tuple[int, int]:
    """Ánh xạ zero-copy và ghim đầu mục các tệp Portfolio từ thư mục gốc vào mục Báo giá."""
    added_or_updated = 0
    skipped = 0
    for spec in specs:
        orig_name = spec["path"].name[:255]
        src = sess.scalar(
            select(db.FolderItem)
            .where(
                db.FolderItem.folder_id == root_folder_id,
                db.FolderItem.item_kind == "asset",
                db.FolderItem.original_filename == orig_name,
            )
            .order_by(db.FolderItem.id.asc())
        )
        if not src or not src.storage_doc_id:
            skipped += 1
            continue

        matches = sess.scalars(
            select(db.FolderItem)
            .where(
                db.FolderItem.folder_id == dest_folder.id,
                db.FolderItem.item_kind == "asset",
                db.FolderItem.original_filename == orig_name,
            )
            .order_by(db.FolderItem.id.asc())
        ).all()

        existing = matches[0] if matches else None
        for dup in matches[1:]:
            if dup.storage_doc_id:
                gc_sids.add(dup.storage_doc_id)
            if dup.thumb_doc_id:
                gc_tids.add(dup.thumb_doc_id)
            sess.execute(delete(db.FolderAccessLog).where(db.FolderAccessLog.item_id == dup.id))
            sess.delete(dup)

        target_sort = int(spec.get("quote_sort_order", spec["sort_order"]))
        if existing is not None:
            same_file = (
                existing.storage_doc_id == src.storage_doc_id
                and existing.sha256 == src.sha256
                and bool(existing.is_pinned)
                and existing.sort_order == target_sort
                and existing.section_tag == section_tag
                and existing.display_name == src.display_name
                and existing.note == src.note
            )
            if same_file:
                skipped += 1
                continue
            if existing.storage_doc_id and existing.storage_doc_id != src.storage_doc_id:
                gc_sids.add(existing.storage_doc_id)
            if existing.thumb_doc_id and existing.thumb_doc_id != src.thumb_doc_id:
                gc_tids.add(existing.thumb_doc_id)
            existing.storage_doc_id = src.storage_doc_id
            existing.thumb_doc_id = src.thumb_doc_id
            existing.display_name = src.display_name
            existing.mime_type = src.mime_type
            existing.file_ext = src.file_ext
            existing.file_size = src.file_size
            existing.sha256 = src.sha256
            existing.media_meta_json = src.media_meta_json
            existing.section_tag = section_tag
            existing.note = src.note
            existing.sort_order = target_sort
            existing.is_pinned = True
            existing.updated_at = drive.utc_now()
            dest_folder.updated_at = drive.utc_now()
            sess.commit()
            added_or_updated += 1
            continue

        cloned = db.FolderItem(
            folder_id=dest_folder.id,
            item_kind="asset",
            document_id=None,
            storage_doc_id=src.storage_doc_id,
            thumb_doc_id=src.thumb_doc_id,
            display_name=src.display_name,
            original_filename=src.original_filename,
            section_tag=section_tag,
            mime_type=src.mime_type,
            file_ext=src.file_ext,
            file_size=src.file_size,
            sha256=src.sha256,
            media_meta_json=src.media_meta_json,
            note=src.note,
            sort_order=target_sort,
            is_pinned=True,
            created_by=admin_id,
        )
        sess.add(cloned)
        dest_folder.updated_at = drive.utc_now()
        sess.commit()
        added_or_updated += 1
    return added_or_updated, skipped


def _cleanup_legacy_portfolio_drive(sess, gc_sids: set[str], gc_tids: set[str]) -> list[int]:
    """Thu hồi và dọn sạch kho Drive trùng BILLIARD-LIVE-PORTFOLIO cũ sau khi đã gộp vào Drive #24."""
    roots = sess.scalars(
        select(db.Folder)
        .where(
            db.Folder.parent_id.is_(None),
            db.Folder.project_code == LEGACY_PORTFOLIO_PROJECT_CODE,
        )
        .order_by(db.Folder.id.asc())
    ).all()
    if not roots:
        return []
    removed_folder_ids: list[int] = []
    for legacy_root in roots:
        children = sess.scalars(
            select(db.Folder).where(db.Folder.parent_id == legacy_root.id)
        ).all()
        child_ids = [c.id for c in children]
        all_folder_ids = child_ids + [legacy_root.id]
        items = sess.scalars(
            select(db.FolderItem).where(db.FolderItem.folder_id.in_(all_folder_ids))
        ).all()
        for it in items:
            if it.storage_doc_id:
                gc_sids.add(it.storage_doc_id)
            if it.thumb_doc_id:
                gc_tids.add(it.thumb_doc_id)
        sess.execute(
            delete(db.FolderAccessLog).where(db.FolderAccessLog.folder_id.in_(all_folder_ids))
        )
        sess.execute(delete(db.FolderItem).where(db.FolderItem.folder_id.in_(all_folder_ids)))
        sess.execute(delete(db.FolderShare).where(db.FolderShare.folder_id.in_(all_folder_ids)))
        if child_ids:
            sess.execute(delete(db.Folder).where(db.Folder.id.in_(child_ids)))
        sess.execute(delete(db.Folder).where(db.Folder.id == legacy_root.id))
        sess.commit()
        removed_folder_ids.extend(all_folder_ids)
    return removed_folder_ids


def sync() -> dict:
    settings = get_settings()
    sess_gen = db.get_session()
    sess = next(sess_gen)
    gc_sids: set[str] = set()
    gc_tids: set[str] = set()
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

        purged_root_internal = _purge_items_by_filename(
            sess, root.id, INTERNAL_FILENAMES_TO_PURGE, gc_sids, gc_tids
        )

        root_files_result = [
            _sync_pinned_root_file(sess, root, spec, admin_id)
            for spec in ROOT_PINNED_FILES
        ]

        subfolders_out: list[dict] = []
        purged_sub_internal = 0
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

            purge_names = set(INTERNAL_FILENAMES_TO_PURGE) | SUBFOLDER_PURGE_MAP.get(
                spec["name"], set()
            )
            purged_sub_internal += _purge_items_by_filename(
                sess, sub.id, purge_names, gc_sids, gc_tids
            )
            purged_sub_internal += _purge_unlisted_document_items(
                sess, sub.id, spec["doc_ids"], gc_sids, gc_tids
            )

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
            if spec["name"] == "01_Bao_Gia_Mau_PDF":
                p_added, p_skipped = _sync_zero_copy_pinned_into_subfolder(
                    sess,
                    sub,
                    root.id,
                    ROOT_PINNED_FILES,
                    section_tag=spec["section_tag"],
                    admin_id=admin_id,
                    gc_sids=gc_sids,
                    gc_tids=gc_tids,
                )
                asset_added += p_added
                asset_skipped += p_skipped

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

        removed_legacy_folders = _cleanup_legacy_portfolio_drive(sess, gc_sids, gc_tids)
        if gc_sids or gc_tids:
            drive.gc_unreferenced_drive_assets(sess, gc_sids, gc_tids)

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
                label="Kho Portfolio & Tài liệu Billiard Live — Báo giá, Hướng dẫn & Highlight AI",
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
            "purged_internal_items": purged_root_internal + purged_sub_internal,
            "removed_legacy_portfolio_folders": removed_legacy_folders,
            "root_files": root_files_result,
            "subfolders": subfolders_out,
        }
    finally:
        try:
            next(sess_gen)
        except StopIteration:
            pass


if __name__ == "__main__":
    print(json.dumps(sync(), ensure_ascii=False, indent=2))
