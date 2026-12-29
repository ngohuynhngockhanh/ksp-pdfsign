#!/usr/bin/env python3
"""iNut Video-Doc CI CLI (v1.0) — Standardized Lint, PDF Build, KSP Drive Publish, Verify & Telegram Dispatch.

Enforces the 9-gate iNut Video-Doc CI SOP v1.0 for video-crew Markdown + screenshot guides:
  - lint     : Gates #1, #3, #4, #5 + 8-Block Editorial Checklist (100% read-only)
  - pdf      : Gate #6 — WeasyPrint A4 PDF with embedded sibling PNGs + pypdf verification
  - publish  : Gate #7 — Idempotent HTTP upload to KSP Drive (127.0.0.1:2032/api/drive/*)
  - verify   : Gate #8 — Live public API, /d/<token>/report, Playwright DOM & ZIP verification
  - telegram : Gate #9 — Safe Telegram dispatch via /api/telegram/send (hardcoded speak_tts=false)
  - run      : Full pipeline lint -> pdf -> publish -> verify -> telegram (halts on first failure)

Usage:
  /home/ksp/ksp-pdfsign/scripts/inut_doc_ci.py lint <bundle_dir>
  /home/ksp/ksp-pdfsign/scripts/inut_doc_ci.py pdf <bundle_dir>
  /home/ksp/ksp-pdfsign/scripts/inut_doc_ci.py publish <bundle_dir> --project-code CODE --folder-name "Name"
  /home/ksp/ksp-pdfsign/scripts/inut_doc_ci.py verify <bundle_dir>
  /home/ksp/ksp-pdfsign/scripts/inut_doc_ci.py telegram <bundle_dir> [--dry-run]
  /home/ksp/ksp-pdfsign/scripts/inut_doc_ci.py run <bundle_dir> --project-code CODE --folder-name "Name"
"""
from __future__ import annotations

import argparse
import hashlib
import html as html_lib
import io
import json
import mimetypes
import os
import pwd
import re
import subprocess
import sys
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

# ---------------------------------------------------------------------------
# Paths & Auto-reexec into ksp-pdfsign backend venv when invoked with system python
# ---------------------------------------------------------------------------
SCRIPT_PATH = Path(__file__).resolve()
KSP_REPO_ROOT = SCRIPT_PATH.parent.parent
BACKEND_DIR = KSP_REPO_ROOT / "backend"
VENV_PYTHON = BACKEND_DIR / ".venv" / "bin" / "python"
FRONTEND_PKG_JSON = KSP_REPO_ROOT / "frontend" / "package.json"
INTER_FONT_PATH = KSP_REPO_ROOT / "frontend" / "dist" / "fonts" / "InterVariable.woff2"

DEFAULT_API_BASE = "http://127.0.0.1:2032"
DEFAULT_TOKEN_FILE = "/home/ksp/.config/inut-crm/inut-crm.token"
PUBLISH_RESULT_FILENAME = ".publish-result.json"

IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
VIDEO_EXTS = frozenset({".mp4"})
PUBLISHABLE_EXTS = frozenset({".md", ".pdf", ".png", ".jpg", ".jpeg", ".webp", ".mp4"})


def _ensure_venv_python() -> None:
    """Re-exec with backend/.venv/bin/python if key libraries are unavailable."""
    try:
        import httpx  # noqa: F401
        import PIL  # noqa: F401
        import pypdf  # noqa: F401
        import weasyprint  # noqa: F401
        return
    except ImportError:
        venv_root = str(VENV_PYTHON.parent.parent.resolve())
        if VENV_PYTHON.is_file() and str(Path(sys.prefix).resolve()) != venv_root:
            os.execv(str(VENV_PYTHON), [str(VENV_PYTHON), *sys.argv])
        raise


if __name__ == "__main__":
    _ensure_venv_python()

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import httpx  # noqa: E402
from PIL import Image  # noqa: E402
from pypdf import PdfReader  # noqa: E402
import weasyprint  # noqa: E402
from app import markdown_preview  # noqa: E402

# ---------------------------------------------------------------------------
# Compiled Lint Rules (Gates #1, #3, #4, #5)
# ---------------------------------------------------------------------------
_HTML_TAG_NAMES = (
    "br|div|span|img|details|summary|p|a|table|thead|tbody|tfoot|tr|td|th|"
    "ul|ol|li|h[1-6]|hr|kbd|font|center|small|b|i|u|strong|em|sub|sup|mark|"
    "del|ins|script|style|iframe|svg|video|audio|source|figure|figcaption|"
    "pre|code|blockquote|input|button|form|section|article|header|footer|"
    "nav|aside|main"
)
RAW_HTML_TAG_RE = re.compile(
    rf"</?(?:{_HTML_TAG_NAMES})\b[^>]*>|<!--[\s\S]*?-->",
    re.IGNORECASE,
)
ESCAPED_HTML_TAG_RE = re.compile(
    rf"&lt;/?(?:{_HTML_TAG_NAMES})\b[^&<>]*&gt;|&lt;!--[\s\S]*?--&gt;",
    re.IGNORECASE,
)
MANUAL_TOC_ANCHOR_RE = re.compile(r"(?<!\!)\[([^\]]+)\]\((#[^)\s]+)\)")
MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\n]+)\)")
MD_LINK_RE = re.compile(r"(?<!\!)\[([^\]]*)\]\(([^)\n]+)\)")
FENCED_BLOCK_RE = re.compile(r"(^|\n)([`~]{3,})([^\n]*)\n([\s\S]*?)\n\2[ \t]*(?=\n|$)")

# Hard-fail Internal Ops Isolation & Secret Scanner rules (Gate #5)
SECURITY_BLOCKLIST: list[tuple[str, re.Pattern[str]]] = [
    ("ansible_tooling", re.compile(r"\bansible(?:-playbook|-vault|-galaxy)?\b", re.IGNORECASE)),
    ("internal_makefile", re.compile(r"\bmake\s+(?:inut-|fuxa-)", re.IGNORECASE)),
    ("internal_armbian_path", re.compile(r"/build/armbian-build", re.IGNORECASE)),
    ("internal_home_path", re.compile(r"/home/ksp/", re.IGNORECASE)),
    ("ssh_command", re.compile(r"\bssh\s+(?:-[A-Za-z]|root@)", re.IGNORECASE)),
    ("tinc_vpn_ip", re.compile(r"\b77\.88\.\d{1,3}\.\d{1,3}\b")),
    ("internal_controller_ip", re.compile(r"\b172\.16\.5\.180\b")),
    ("internal_nas_ip", re.compile(r"\b172\.32\.0\.100\b")),
    ("crm_token_file", re.compile(r"inut-crm\.token", re.IGNORECASE)),
    ("bearer_token", re.compile(r"Bearer\s+")),
    (
        "telegram_bot_token",
        re.compile(r"\bbot\d{6,20}:[A-Za-z0-9_-]{20,}\b|\b\d{8,20}:[A-Za-z0-9_-]{30,}\b"),
    ),
    ("plaintext_password_assign", re.compile(r"\bpassword\s*=\s*\S+", re.IGNORECASE)),
    ("dotenv_reference", re.compile(r"(?:^|[\s`\"'(])\.env(?:\.local|\.prod|\.example)?(?:$|[\s`\"')/])")),
    (
        "secret_key_literal",
        re.compile(r"\b(?:api[_-]?key|jwt_secret|secret_key)\s*[:=]\s*['\"]?[A-Za-z0-9._-]{12,}", re.IGNORECASE),
    ),
]


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------
@dataclass
class LintReport:
    bundle_dir: str
    passed: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    editorial_checks: dict[str, bool] = field(default_factory=dict)
    stats: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PdfReport:
    pdf_path: str
    passed: bool
    size_bytes: int = 0
    page_count: int = 0
    embedded_image_count: int = 0
    expected_image_count: int = 0
    extracted_text_chars: int = 0
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Markdown Parsing & Sanitization Helpers
# ---------------------------------------------------------------------------
def _parse_md_target(raw_target: str) -> str:
    """Strip optional title/angle-brackets from Markdown link/image destination."""
    s = raw_target.strip()
    if s.startswith("<") and ">" in s:
        s = s[1 : s.index(">")].strip()
    else:
        # Handle optional "title" or 'title' after filename
        s = re.split(r"\s+[\"'(\[]", s, maxsplit=1)[0].strip()
    return unquote(s.split("?", 1)[0].split("#", 1)[0]).strip()


def _strip_fenced_code_blocks(md_text: str) -> str:
    """Replace fenced code block bodies with empty newlines to preserve line indices."""
    def _blank(match: re.Match[str]) -> str:
        prefix = match.group(1)
        newlines = "\n" * match.group(0).count("\n")
        return prefix + newlines[len(prefix):]

    return FENCED_BLOCK_RE.sub(_blank, md_text)


def _strip_inline_code(text: str) -> str:
    """Mask inline `code` spans (single or multi-backtick) so placeholders don't trigger HTML checks."""
    return re.sub(r"(`+)([^\n`]|(?<!`)\1(?!`))+?\1", lambda m: " " * len(m.group(0)), text)


def _extract_mermaid_blocks(md_text: str) -> list[tuple[int, str]]:
    """Return list of (start_line, block_body) for all ```mermaid blocks."""
    out: list[tuple[int, str]] = []
    for m in FENCED_BLOCK_RE.finditer(md_text):
        info = (m.group(3) or "").strip().lower()
        if info == "mermaid" or info.startswith("mermaid "):
            line_no = md_text[: m.start()].count("\n") + 1
            out.append((line_no, m.group(4)))
    return out


def _validate_image_magic_and_dims(
    img_path: Path,
    *,
    min_width: int = 720,
) -> tuple[bool, str, tuple[int, int] | None]:
    """Validate image magic bytes (matching ksp-pdfsign storage_drive.py) and minimum width."""
    ext = img_path.suffix.lower()
    try:
        head = img_path.read_bytes()[:32]
    except OSError as exc:
        return False, f"Không đọc được ảnh {img_path.name}: {exc}", None

    if not head:
        return False, f"Ảnh trống (0 byte): {img_path.name}", None

    if ext == ".png":
        if not head.startswith(b"\x89PNG\r\n\x1a\n"):
            return False, f"Sai chữ ký PNG (magic bytes) ở {img_path.name}", None
    elif ext in {".jpg", ".jpeg"}:
        if not head.startswith(b"\xff\xd8\xff"):
            return False, f"Sai chữ ký JPEG (magic bytes) ở {img_path.name}", None
    elif ext == ".webp":
        if len(head) < 12 or head[:4] != b"RIFF" or head[8:12] != b"WEBP":
            return False, f"Sai chữ ký WebP (magic bytes) ở {img_path.name}", None
    else:
        return False, f"Định dạng ảnh không hỗ trợ: {img_path.name}", None

    try:
        with Image.open(img_path) as im:
            im.verify()
        with Image.open(img_path) as im:
            w, h = im.size
    except Exception as exc:  # noqa: BLE001
        return False, f"Ảnh bị hỏng ({img_path.name}): {exc}", None

    if w < min_width:
        return False, f"Ảnh {img_path.name} chiều rộng {w}px < {min_width}px (không đạt chuẩn quay video)", (w, h)
    return True, "", (w, h)


def _validate_video_magic(vid_path: Path) -> tuple[bool, str]:
    try:
        head = vid_path.read_bytes()[:32]
    except OSError as exc:
        return False, f"Không đọc được video {vid_path.name}: {exc}"
    if len(head) < 12 or head[4:8] != b"ftyp":
        return False, f"Sai chữ ký MP4 (thiếu box ftyp) ở {vid_path.name}"
    return True, ""


def _strip_pre_and_code_html(body_html: str) -> str:
    """Remove <pre>...</pre> and <code>...</code> from rendered HTML before escaped-tag checks."""
    cleaned = re.sub(r"<pre\b[^>]*>[\s\S]*?</pre>", "", body_html, flags=re.IGNORECASE)
    cleaned = re.sub(r"<code\b[^>]*>[\s\S]*?</code>", "", cleaned, flags=re.IGNORECASE)
    return cleaned


def _compute_editorial_checks(md_text: str, md_image_count: int) -> dict[str, bool]:
    """Check presence of the 8 mandatory blocks of iNut Video-Doc CI SOP v1.0."""
    low = md_text.lower()
    has_h1 = bool(re.search(r"^#\s+.+", md_text, flags=re.MULTILINE))
    has_ota = ("12/2026" in md_text) and ("inut" in low) and ("ota" in low)
    has_yt_kit = ("youtube" in low) and any(
        k in low for k in ("mục lục timeline", "mô tả", "description", "thumbnail", "publish kit")
    )
    has_preflight = any(k in low for k in ("chuẩn bị", "checklist", "pre-flight")) and any(
        k in low for k in ("che mờ", "bảo mật", "mask", "không bấm save", "khóa an toàn", "an toàn")
    )
    has_arch_ref = any(k in low for k in ("kiến trúc", "sơ đồ", "phân bổ", "tham số")) and any(
        k in low for k in ("phép chia", "divisor", "scale", "bảng quy đổi", "thanh ghi", "|")
    )
    has_steps = bool(re.search(r"bước\s+\d", low)) and md_image_count >= 1
    has_shot_list = any(k in low for k in ("shot list", "shot #", "loại cảnh")) and any(
        k in low for k in ("thời lượng", "khung highlight", "phải thấy rõ")
    )
    has_tts_glossary = any(k in low for k in ("lời thoại", "voiceover", "kịch bản", "tts")) and any(
        k in low for k in ("phiên âm", "cách đọc", "phonetic", "glossary")
    )
    has_4_errors = (
        any(k in low for k in ("lỗi thường gặp", "sự cố", "troubleshooting"))
        and ("nguyên nhân" in low)
        and ("cách xử lý" in low)
    )
    has_recap_next = any(
        k in low for k in ("tóm tắt", "tổng kết", "recap")
    ) and any(
        k in low for k in ("tập tiếp theo", "nhá hàng", "đăng ký", "kết thúc", "chúc bạn")
    )
    return {
        "block_1_header_and_ota_12_2026": has_h1 and has_ota,
        "block_2_youtube_publish_kit": has_yt_kit,
        "block_3_preflight_and_safety": has_preflight,
        "block_4_architecture_and_reference": has_arch_ref,
        "block_5_step_by_step_screenshots": has_steps,
        "block_6_shot_list": has_shot_list,
        "block_6b_tts_voiceover_and_glossary": has_tts_glossary,
        "block_7_four_error_matrix": has_4_errors,
        "block_8_recap_and_next_episode": has_recap_next,
    }


def _extract_image_captions(md_text: str) -> dict[str, str]:
    """Map lowercase image filename -> first non-empty alt text from Markdown."""
    stripped = _strip_inline_code(_strip_fenced_code_blocks(md_text))
    captions: dict[str, str] = {}
    for m in MD_IMAGE_RE.finditer(stripped):
        alt = m.group(1).strip()
        target = _parse_md_target(m.group(2))
        fname = Path(target).name.lower()
        if fname and alt and fname not in captions:
            captions[fname] = alt[:950]
    return captions


# ---------------------------------------------------------------------------
# Subcommand 1: LINT (Gates #1, #3, #4, #5 + 8-Block Editorial Checklist)
# ---------------------------------------------------------------------------
def lint_bundle(
    bundle_dir: Path,
    *,
    min_width: int = 720,
    allow_no_images: bool = False,
    strict_editorial: bool = False,
    extra_metadata_texts: list[str] | None = None,
    forbid_regexes: list[str] | None = None,
) -> LintReport:
    bdir = bundle_dir.resolve()
    errors: list[str] = []
    warnings: list[str] = []

    if not bdir.is_dir():
        return LintReport(bundle_dir=str(bdir), passed=False, errors=[f"Không tìm thấy thư mục bundle: {bdir}"])

    # Check flat layout: disallow subdirectories containing media/markdown (e.g., images/)
    for child in sorted(bdir.iterdir()):
        if child.name.startswith("."):
            continue
        if child.is_dir():
            nested = [
                p for p in child.rglob("*")
                if p.is_file() and p.suffix.lower() in (IMAGE_EXTS | VIDEO_EXTS | {".md", ".pdf"})
            ]
            if nested:
                errors.append(
                    f"[Gate #3] Phát hiện thư mục con '{child.name}/' chứa {len(nested)} tệp media/tài liệu. "
                    "BẮT BUỘC đóng gói phẳng (flat) cùng cấp với tệp .md để KSP Drive & ZIP hiển thị ảnh."
                )

    # Exactly 1 canonical .md file
    md_files = sorted(
        p for p in bdir.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() == ".md"
    )
    if len(md_files) == 0:
        errors.append("[Gate #3] Không tìm thấy tệp .md nào trong bundle.")
        return LintReport(bundle_dir=str(bdir), passed=False, errors=errors, warnings=warnings)
    if len(md_files) > 1:
        names = ", ".join(p.name for p in md_files)
        errors.append(
            f"[Gate #3] Có {len(md_files)} tệp .md ({names}). "
            "BẮT BUỘC chỉ có đúng 1 tệp .md chuẩn trong thư mục để /d/<token>/report không bị nhập nhằng."
        )
        return LintReport(bundle_dir=str(bdir), passed=False, errors=errors, warnings=warnings)

    md_path = md_files[0]
    try:
        md_bytes = md_path.read_bytes()
        md_text = md_bytes.decode("utf-8", errors="strict")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"[Gate #4] Tệp {md_path.name} không phải UTF-8 hợp lệ: {exc}")
        return LintReport(bundle_dir=str(bdir), passed=False, errors=errors, warnings=warnings)

    if not markdown_preview.is_valid_markdown(md_bytes, md_path.name):
        errors.append(f"[Gate #4] Tệp {md_path.name} không vượt qua kiểm tra markdown_preview.is_valid_markdown().")

    # Collect disk images & videos
    disk_images = sorted(
        p for p in bdir.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in IMAGE_EXTS
    )
    disk_videos = sorted(
        p for p in bdir.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in VIDEO_EXTS
    )
    disk_image_map = {p.name: p for p in disk_images}
    disk_image_lower = {p.name.lower(): p for p in disk_images}
    disk_video_lower = {p.name.lower(): p for p in disk_videos}

    # Gate #1: Validate every image on disk (magic bytes + min width >= 720px)
    image_dims: dict[str, tuple[int, int]] = {}
    for img_p in disk_images:
        ok, msg, dims = _validate_image_magic_and_dims(img_p, min_width=min_width)
        if not ok:
            errors.append(f"[Gate #1] {msg}")
        elif dims is not None:
            image_dims[img_p.name] = dims
            w, h = dims
            ratio = w / max(1, h)
            # Soft advisory if desktop image is far from 16:9 or mobile portrait
            if not (1.5 <= ratio <= 1.9 or 0.4 <= ratio <= 0.65):
                warnings.append(f"[Gate #1] Tỷ lệ khung hình {img_p.name} là {w}x{h} ({ratio:.2f}:1; chuẩn 16:9 hoặc 9:19.5).")

    for vid_p in disk_videos:
        ok, msg = _validate_video_magic(vid_p)
        if not ok:
            errors.append(f"[Gate #1] {msg}")

    # Strip code blocks/spans for Markdown syntax rules (Gates #3 & #4)
    no_fenced = _strip_fenced_code_blocks(md_text)
    no_code = _strip_inline_code(no_fenced)

    # Gate #3: Parse & validate all Markdown image references
    referenced_images_lower: set[str] = set()
    md_image_refs: list[tuple[str, str]] = []
    for m in MD_IMAGE_RE.finditer(no_code):
        alt = m.group(1).strip()
        raw_src = m.group(2).strip()
        target = _parse_md_target(raw_src)
        line_no = no_code[: m.start()].count("\n") + 1
        md_image_refs.append((alt, target))

        if not alt:
            errors.append(f"[Gate #3] Dòng {line_no}: Ảnh '{target}' bị trống mô tả alt text (![]({target})).")

        low_t = target.lower()
        if low_t.startswith(("http://", "https://", "data:")):
            errors.append(
                f"[Gate #3] Dòng {line_no}: Không dùng URL ngoài/data-URI cho ảnh '{target}'. "
                "Phải lưu PNG cục bộ phẳng cùng thư mục."
            )
            continue

        if "/" in target or "\\" in target or target.startswith(".."):
            errors.append(
                f"[Gate #3] Dòng {line_no}: Đường dẫn ảnh '{target}' chứa thư mục con/tương đối (vd. 'images/' hoặc '../'). "
                f"Phải dùng tên tệp phẳng trực tiếp: '{Path(target).name}'."
            )
            continue

        ext = Path(target).suffix.lower()
        if ext not in IMAGE_EXTS:
            errors.append(f"[Gate #3] Dòng {line_no}: Ảnh '{target}' có phần mở rộng không hợp lệ ({ext or 'none'}).")
            continue

        if target not in disk_image_map:
            if low_t in disk_image_lower:
                errors.append(
                    f"[Gate #3] Dòng {line_no}: Sai chữ hoa/thường tên ảnh '{target}' "
                    f"(trên đĩa là '{disk_image_lower[low_t].name}')."
                )
            else:
                errors.append(f"[Gate #3] Dòng {line_no}: Thiếu tệp ảnh '{target}' trong bundle.")
        else:
            referenced_images_lower.add(low_t)

    if not allow_no_images and len(md_image_refs) == 0:
        errors.append("[Gate #3] Tài liệu không nhúng ảnh chụp màn hình nào (![alt](file.png)).")

    # Orphan image check
    for img_p in disk_images:
        if img_p.name.lower() not in referenced_images_lower:
            errors.append(
                f"[Gate #3] Ảnh mồ côi (không được tham chiếu trong {md_path.name}): '{img_p.name}'."
            )

    # Check relative video links if any
    for m in MD_LINK_RE.finditer(no_code):
        target = _parse_md_target(m.group(2))
        if Path(target).suffix.lower() in VIDEO_EXTS and not target.lower().startswith(("http://", "https://")):
            line_no = no_code[: m.start()].count("\n") + 1
            if "/" in target or "\\" in target:
                errors.append(f"[Gate #3] Dòng {line_no}: Video '{target}' phải đặt phẳng cùng thư mục.")
            elif target.lower() not in disk_video_lower:
                errors.append(f"[Gate #3] Dòng {line_no}: Thiếu tệp video '{target}' trong bundle.")

    # Gate #4A: Raw HTML tags outside fenced/inline code
    for m in RAW_HTML_TAG_RE.finditer(no_code):
        line_no = no_code[: m.start()].count("\n") + 1
        errors.append(
            f"[Gate #4] Dòng {line_no}: Phát hiện thẻ HTML thô '{m.group(0)[:40]}' "
            "(KSP Markdown Viewer bật html=False nên sẽ hiển thị nguyên văn &lt;...&gt; bị vỡ)."
        )

    # Gate #4B: Non-sequenceDiagram Mermaid blocks
    for line_no, body in _extract_mermaid_blocks(md_text):
        first_real = ""
        for ln in body.splitlines():
            s = ln.strip()
            if s and not s.startswith("%%"):
                first_real = s
                break
        if not first_real.startswith("sequenceDiagram"):
            errors.append(
                f"[Gate #4] Dòng {line_no}: Khối mermaid '{first_real or '(trống)'}' không phải sequenceDiagram. "
                "KSP Viewer chỉ dựng SVG cho sequenceDiagram — hãy vẽ sơ đồ khác thành PNG @2x và nhúng trực tiếp."
            )

    # Gate #4C: Manual #... TOC anchor links
    for m in MANUAL_TOC_ANCHOR_RE.finditer(no_code):
        line_no = no_code[: m.start()].count("\n") + 1
        errors.append(
            f"[Gate #4] Dòng {line_no}: Phát hiện link neo mục lục thủ công '[{m.group(1)}]({m.group(2)})'. "
            "KSP Markdown Viewer tạo id dạng 'sec-<N>-...' và đã tự sinh Mục lục cố định từ H1–H3."
        )

    # Gate #4D: In-memory markdown_preview.render_markdown_body_parts() dry-run
    sim_sib: dict[str, dict[str, str]] = {}
    for idx, p in enumerate(disk_images + disk_videos, start=1):
        sim_sib[p.name.lower()] = {
            "url": f"/api/public/drive/CI_DRYRUN/items/{idx}/view",
            "download_url": f"/api/public/drive/CI_DRYRUN/items/{idx}/download",
            "ext": p.suffix.lower(),
            "name": p.name,
        }

    parsed = markdown_preview.render_markdown_body_parts(md_text, sibling_media=sim_sib)
    body_html = parsed["body_html"]
    rendered_img_srcs = re.findall(r'<img\b[^>]*\bsrc="([^"]+)"', body_html)
    unrewritten_imgs = [s for s in rendered_img_srcs if not s.startswith("/api/public/drive/CI_DRYRUN/items/")]
    if unrewritten_imgs:
        errors.append(
            f"[Gate #4] Dry-run markdown_preview còn {len(unrewritten_imgs)} ảnh chưa rewrite URL công khai: "
            f"{unrewritten_imgs[:5]}"
        )

    body_no_code = _strip_pre_and_code_html(body_html)
    escaped_html_matches = ESCAPED_HTML_TAG_RE.findall(body_no_code)
    if escaped_html_matches:
        errors.append(
            f"[Gate #4] Dry-run markdown_preview phát hiện {len(escaped_html_matches)} thẻ HTML bị escape thành chữ: "
            f"{escaped_html_matches[:5]}"
        )

    toc_count = len(parsed.get("toc", []))
    if toc_count < 3:
        errors.append(f"[Gate #4] Mục lục H1–H3 chỉ có {toc_count} mục (yêu cầu >= 3 mục để điều hướng rõ ràng).")

    # Gate #5: Hard-fail Internal Ops Isolation & Secret Scanner (scans ENTIRE .md including code blocks + metadata)
    scan_targets: list[tuple[str, str]] = [(md_path.name, md_text)]
    for idx, meta_txt in enumerate(extra_metadata_texts or [], start=1):
        if meta_txt:
            scan_targets.append((f"metadata#{idx}", meta_txt))

    compiled_custom: list[tuple[str, re.Pattern[str]]] = []
    for idx, pat in enumerate(forbid_regexes or [], start=1):
        compiled_custom.append((f"custom_forbid_{idx}", re.compile(pat, re.IGNORECASE)))

    for src_label, content in scan_targets:
        for rule_name, rx in SECURITY_BLOCKLIST + compiled_custom:
            for m in rx.finditer(content):
                line_no = content[: m.start()].count("\n") + 1
                snippet = m.group(0)
                if rule_name in {"telegram_bot_token", "bearer_token", "secret_key_literal", "plaintext_password_assign"}:
                    snippet = snippet[:12] + "***"
                errors.append(
                    f"[Gate #5] Vi phạm Internal Ops Isolation / Bảo mật ({rule_name}) tại {src_label}:{line_no} -> '{snippet}'"
                )

    # Editorial completeness check (8-block SOP)
    editorial_checks = _compute_editorial_checks(md_text, len(md_image_refs))
    missing_blocks = [k for k, ok in editorial_checks.items() if not ok]
    if missing_blocks:
        msg = f"[SOP 8-Block] Thiếu khối biên tập: {', '.join(missing_blocks)}"
        if strict_editorial:
            errors.append(msg)
        else:
            warnings.append(msg)

    stats = {
        "md_file": md_path.name,
        "md_bytes": len(md_bytes),
        "md_image_refs": len(md_image_refs),
        "disk_images": len(disk_images),
        "disk_videos": len(disk_videos),
        "rendered_images": len(rendered_img_srcs),
        "unrewritten_images": len(unrewritten_imgs),
        "escaped_html_tags": len(escaped_html_matches),
        "toc_count": toc_count,
        "word_count": parsed.get("word_count", 0),
        "read_min": parsed.get("read_min", 1),
        "image_dims": {k: list(v) for k, v in image_dims.items()},
    }
    return LintReport(
        bundle_dir=str(bdir),
        passed=(len(errors) == 0),
        errors=errors,
        warnings=warnings,
        editorial_checks=editorial_checks,
        stats=stats,
    )


# ---------------------------------------------------------------------------
# Subcommand 2: PDF BUILD & VERIFY (Gate #6)
# ---------------------------------------------------------------------------
def _inject_pdf_print_css(html_str: str, doc_title: str) -> str:
    """Enhance markdown_preview print_mode HTML with local Inter font, A4 page numbers, and clean table/figure layout."""
    font_rule = ""
    if INTER_FONT_PATH.is_file():
        font_uri = INTER_FONT_PATH.resolve().as_uri()
        font_rule = f"""
@font-face {{
  font-family: "Inter";
  src: url("{font_uri}") format("woff2");
  font-weight: 400;
  font-style: normal;
}}
@font-face {{
  font-family: "Inter";
  src: url("{font_uri}") format("woff2");
  font-weight: 700;
  font-style: normal;
}}"""

    safe_running_title = doc_title.replace("\\", "\\\\").replace('"', '\\"')[:85]
    extra_css = f"""
{font_rule}
@page {{
  size: A4 portrait;
  margin: 15mm 12mm 16mm 12mm;
  @top-left {{
    content: "{safe_running_title}";
    font-family: "Inter", sans-serif;
    font-size: 7.5pt;
    color: #526661;
  }}
  @top-right {{
    content: "iNut JSC · Video-Doc CI";
    font-family: "Inter", sans-serif;
    font-size: 7.5pt;
    color: #526661;
  }}
  @bottom-left {{
    content: "Công ty Cổ phần Đầu tư và Phát triển Công nghệ iNut (iNut JSC)";
    font-family: "Inter", sans-serif;
    font-size: 7.5pt;
    color: #526661;
  }}
  @bottom-right {{
    content: "Trang " counter(page) " / " counter(pages);
    font-family: "Inter", sans-serif;
    font-size: 7.5pt;
    font-weight: 600;
    color: #102e2c;
  }}
}}
body {{ font-size: 10pt; line-height: 1.52; }}
.md-h1 {{ font-size: 18pt; margin-bottom: 10pt; }}
.md-h2 {{ font-size: 13.5pt; margin: 16pt 0 7pt; page-break-after: avoid; break-after: avoid; }}
.md-h3 {{ font-size: 11pt; margin: 12pt 0 5pt; page-break-after: avoid; break-after: avoid; }}
.md-table-wrap {{ overflow: visible !important; border-radius: 6px; margin: 8pt 0 12pt; }}
.md-table {{ width: 100% !important; font-size: 8.2pt !important; line-height: 1.38; table-layout: auto; }}
.md-table th, .md-table td {{ padding: 4.5pt 5.5pt; overflow-wrap: anywhere; white-space: normal !important; }}
.md-media-fig {{ page-break-inside: avoid; break-inside: avoid; margin: 10pt 0 14pt; padding: 7pt; }}
.md-media-img {{ max-width: 100%; max-height: 135mm; width: auto; height: auto; }}
.md-media-cap {{ font-size: 8.5pt; margin-top: 5pt; }}
.md-code-card, .md-diagram-card, blockquote {{ page-break-inside: avoid; break-inside: avoid; }}
.md-code-pre {{ font-size: 8.2pt; white-space: pre-wrap; overflow-wrap: anywhere; }}
"""
    return html_str.replace("</style>", extra_css + "\n</style>", 1)


def _count_pdf_embedded_images(reader: PdfReader) -> int:
    """Count embedded image XObjects across all pages (counting distinct image streams/refs)."""
    total = 0
    for page in reader.pages:
        try:
            total += len(page.images)
        except Exception:  # noqa: BLE001
            resources = page.get("/Resources") or {}
            xobjs = resources.get("/XObject") or {}
            for obj in xobjs.values():
                resolved = obj.get_object() if hasattr(obj, "get_object") else obj
                if resolved.get("/Subtype") == "/Image":
                    total += 1
    return total


def build_and_verify_pdf(
    bundle_dir: Path,
    *,
    out_path: Path | None = None,
    min_pages: int = 2,
    min_size_bytes: int = 50_000,
) -> PdfReport:
    bdir = bundle_dir.resolve()
    md_files = sorted(
        p for p in bdir.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() == ".md"
    )
    if len(md_files) != 1:
        return PdfReport(
            pdf_path="",
            passed=False,
            errors=[f"[Gate #6] Cần đúng 1 tệp .md trong {bdir} (tìm thấy {len(md_files)})."],
        )

    md_path = md_files[0]
    pdf_path = out_path.resolve() if out_path else (bdir / f"{md_path.stem}.pdf")
    md_text = md_path.read_text(encoding="utf-8")

    # Collect flat sibling media so markdown_preview wraps every PNG cleanly into <figure><img src="..."/></figure>
    disk_images = sorted(
        p for p in bdir.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in IMAGE_EXTS
    )
    local_sib: dict[str, dict[str, str]] = {
        p.name.lower(): {
            "url": p.name,
            "download_url": "",
            "ext": p.suffix.lower(),
            "name": p.name,
        }
        for p in disk_images
    }

    no_code = _strip_inline_code(_strip_fenced_code_blocks(md_text))
    expected_md_imgs = [
        Path(_parse_md_target(m.group(2))).name
        for m in MD_IMAGE_RE.finditer(no_code)
    ]

    html_raw = markdown_preview.render_markdown_preview_html(
        md_text,
        title=md_path.name,
        print_mode=True,
        sibling_media=local_sib,
    )
    # Extract H1 title for running header
    h1_m = re.search(r"^#\s+(.+)$", md_text, flags=re.MULTILINE)
    doc_title = h1_m.group(1).strip() if h1_m else md_path.stem
    html_str = _inject_pdf_print_css(html_raw, doc_title)

    # Strict offline local-only URL fetcher confined to bundle_dir and INTER_FONT_PATH.parent
    allowed_roots = [bdir]
    if INTER_FONT_PATH.parent.is_dir():
        allowed_roots.append(INTER_FONT_PATH.parent.resolve())
    fetched_local_images: set[str] = set()
    fetch_errors: list[str] = []

    def _safe_local_fetcher(url: str, timeout: int = 10, ssl_context: Any = None) -> dict[str, Any]:
        _ = (timeout, ssl_context)
        parsed_u = urlparse(url)
        if parsed_u.scheme != "file":
            raise ValueError(f"Blocked non-file URL in offline PDF build: {url}")
        target = Path(unquote(parsed_u.path)).resolve()
        allowed = False
        for root in allowed_roots:
            try:
                target.relative_to(root)
                allowed = True
                break
            except ValueError:
                continue
        if not allowed:
            raise ValueError(f"Blocked out-of-scope file URL: {target}")
        if not target.is_file():
            fetch_errors.append(f"Thiếu tài nguyên cục bộ khi dựng PDF: {target.name}")
            raise FileNotFoundError(str(target))
        if target.suffix.lower() in IMAGE_EXTS:
            fetched_local_images.add(target.name.lower())
        mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        data_bytes = target.read_bytes()
        url_resp_cls = getattr(getattr(weasyprint, "urls", None), "URLFetcherResponse", None)
        if url_resp_cls is not None:
            return url_resp_cls(url, body=data_bytes, headers={"Content-Type": mime})
        return {"string": data_bytes, "mime_type": mime}

    errors: list[str] = []
    try:
        weasyprint.HTML(
            string=html_str,
            base_url=bdir.as_uri() + "/",
            url_fetcher=_safe_local_fetcher,
        ).write_pdf(str(pdf_path))
    except Exception as exc:  # noqa: BLE001
        return PdfReport(
            pdf_path=str(pdf_path),
            passed=False,
            expected_image_count=len(expected_md_imgs),
            errors=[f"[Gate #6] Lỗi WeasyPrint dựng PDF: {exc}"],
        )

    errors.extend(f"[Gate #6] {e}" for e in fetch_errors)

    # Verify PDF bytes, page count, embedded images, and Vietnamese text via pypdf
    if not pdf_path.is_file():
        errors.append("[Gate #6] Tệp PDF không được tạo ra.")
        return PdfReport(pdf_path=str(pdf_path), passed=False, errors=errors)

    raw_head = pdf_path.read_bytes()[:16]
    size_bytes = pdf_path.stat().st_size
    if not raw_head.startswith(b"%PDF"):
        errors.append("[Gate #6] Tệp đầu ra không có chữ ký %PDF hợp lệ.")
    if size_bytes < min_size_bytes:
        errors.append(f"[Gate #6] Dung lượng PDF quá nhỏ: {size_bytes} B < {min_size_bytes} B.")

    page_count = 0
    embedded_images = 0
    extracted_chars = 0
    try:
        reader = PdfReader(str(pdf_path))
        page_count = len(reader.pages)
        embedded_images = _count_pdf_embedded_images(reader)
        extracted_text = "\n".join((p.extract_text() or "") for p in reader.pages).strip()
        extracted_chars = len(extracted_text)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"[Gate #6] pypdf không đọc được PDF: {exc}")

    if page_count < min_pages:
        errors.append(f"[Gate #6] Số trang PDF là {page_count} (yêu cầu >= {min_pages} trang).")

    unique_expected = {name.lower() for name in expected_md_imgs}
    missing_fetched = sorted(unique_expected - fetched_local_images)
    if missing_fetched:
        errors.append(f"[Gate #6] WeasyPrint chưa nạp được ảnh vào PDF: {missing_fetched}")

    if embedded_images < len(expected_md_imgs):
        errors.append(
            f"[Gate #6] Số ảnh nhúng trong PDF ({embedded_images}) < số ảnh trong Markdown ({len(expected_md_imgs)})."
        )

    if extracted_chars < 80:
        errors.append(f"[Gate #6] Văn bản UTF-8 trích xuất từ PDF quá ít ({extracted_chars} ký tự).")

    return PdfReport(
        pdf_path=str(pdf_path),
        passed=(len(errors) == 0),
        size_bytes=size_bytes,
        page_count=page_count,
        embedded_image_count=embedded_images,
        expected_image_count=len(expected_md_imgs),
        extracted_text_chars=extracted_chars,
        errors=errors,
    )


# ---------------------------------------------------------------------------
# Auth & HTTP Helpers (Loopback Bearer Token — NEVER prints secret)
# ---------------------------------------------------------------------------
def resolve_bearer_token(explicit_token_file: str | None = None) -> str:
    """Resolve KSP loopback Bearer token without relying solely on $HOME (Antigravity profile trap)."""
    candidates: list[Path] = []
    if explicit_token_file:
        candidates.append(Path(explicit_token_file))
    for env_key in ("KSP_DRIVE_TOKEN_FILE", "INUT_CRM_BACKEND_TOKEN_FILE", "INUT_CRM_MCP_TOKEN_FILE"):
        val = os.environ.get(env_key, "").strip()
        if val:
            candidates.append(Path(val))
    candidates.append(Path(DEFAULT_TOKEN_FILE))
    try:
        pw_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
        candidates.append(pw_home / ".config" / "inut-crm" / "inut-crm.token")
    except Exception:  # noqa: BLE001
        pass
    candidates.append(Path.home() / ".config" / "inut-crm" / "inut-crm.token")

    seen: set[str] = set()
    for path in candidates:
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        if path.is_file():
            tok = path.read_text(encoding="utf-8").strip()
            if tok:
                return tok
    raise RuntimeError(
        f"Không tìm thấy loopback token hợp lệ (đã kiểm tra {DEFAULT_TOKEN_FILE} và các biến môi trường)."
    )


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Subcommand 3: PUBLISH (Gate #7 — Idempotent HTTP API to KSP Drive)
# ---------------------------------------------------------------------------
def _collect_publish_specs(bundle_dir: Path) -> list[dict[str, Any]]:
    """Collect flat publishable files (.md, .pdf, images, optional .mp4) excluding dotfiles."""
    bdir = bundle_dir.resolve()
    md_files = sorted(
        p for p in bdir.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() == ".md"
    )
    if len(md_files) != 1:
        raise ValueError(f"Cần đúng 1 tệp .md trong {bdir} (tìm thấy {len(md_files)}).")
    md_path = md_files[0]
    md_text = md_path.read_text(encoding="utf-8")
    captions = _extract_image_captions(md_text)

    pdf_files = sorted(
        p for p in bdir.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() == ".pdf"
    )
    if len(pdf_files) == 0:
        raise ValueError(f"Chưa có tệp .pdf đi kèm trong {bdir}. Hãy chạy lệnh 'pdf' trước khi 'publish'.")

    images = sorted(
        p for p in bdir.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in IMAGE_EXTS
    )
    videos = sorted(
        p for p in bdir.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in VIDEO_EXTS
    )

    specs: list[dict[str, Any]] = [
        {
            "path": md_path,
            "section_tag": "guide",
            "note": "Bản hướng dẫn tương tác trực tuyến (/report · Mục lục cố định · Ảnh nhúng trực tiếp)",
            "sort_order": 10,
            "is_pinned": True,
        }
    ]
    for idx, pdf_p in enumerate(pdf_files):
        specs.append(
            {
                "path": pdf_p,
                "section_tag": "guide-pdf",
                "note": "Bản PDF A4 đầy đủ (nhúng sẵn toàn bộ ảnh chụp màn hình — dùng đọc offline hoặc in ấn)",
                "sort_order": 20 + idx,
                "is_pinned": (idx == 0),
            }
        )
    for idx, img_p in enumerate(images):
        cap = captions.get(img_p.name.lower(), f"Ảnh chụp màn hình #{idx + 1}")
        specs.append(
            {
                "path": img_p,
                "section_tag": "screenshot",
                "note": cap,
                "sort_order": 30 + idx * 10,
                "is_pinned": False,
            }
        )
    for idx, vid_p in enumerate(videos):
        specs.append(
            {
                "path": vid_p,
                "section_tag": "video",
                "note": f"Video minh họa {vid_p.stem}",
                "sort_order": 500 + idx * 10,
                "is_pinned": False,
            }
        )
    return specs


def publish_bundle(
    bundle_dir: Path,
    *,
    project_code: str,
    folder_name: str,
    customer_name: str = "Đội Video (Nhâm) — iNut JSC",
    description: str = "",
    share_label: str = "",
    notify_drive_opens: bool = True,
    api_base: str = DEFAULT_API_BASE,
    token_file: str | None = None,
    http_client: httpx.Client | None = None,
) -> dict[str, Any]:
    bdir = bundle_dir.resolve()
    specs = _collect_publish_specs(bdir)
    base = api_base.rstrip("/")
    bearer = "" if http_client is not None else resolve_bearer_token(token_file)
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}

    own_client = http_client is None
    client = http_client or httpx.Client(base_url=base, headers=headers, timeout=120.0)

    try:
        # 1. Find or create permanent root folder by project_code (with default_view="files")
        r_list = client.get("/api/drive/folders", params={"search": project_code, "all": "false"})
        r_list.raise_for_status()
        existing_folders = r_list.json().get("items", [])
        folder_obj = next(
            (
                f for f in existing_folders
                if (f.get("project_code") or "").strip() == project_code.strip()
                and f.get("parent_id") is None
            ),
            None,
        )

        if folder_obj is None:
            create_payload = {
                "name": folder_name,
                "project_code": project_code,
                "customer_name": customer_name,
                "description": description,
                "cover_meta": {"default_view": "files"},
            }
            r_create = client.post("/api/drive/folders", json=create_payload)
            r_create.raise_for_status()
            detail = r_create.json()
            folder_obj = detail["folder"]
            folder_id = int(folder_obj["id"])
            existing_items = detail.get("items", [])
            folder_action = "created"
        else:
            folder_id = int(folder_obj["id"])
            merged_meta = dict(folder_obj.get("cover_meta") or {})
            merged_meta["default_view"] = "files"
            patch_payload = {
                "name": folder_name,
                "customer_name": customer_name,
                "description": description,
                "cover_meta": merged_meta,
                "is_archived": False,
            }
            r_patch = client.patch(f"/api/drive/folders/{folder_id}", json=patch_payload)
            r_patch.raise_for_status()
            folder_obj = r_patch.json()
            r_detail = client.get(f"/api/drive/folders/{folder_id}")
            r_detail.raise_for_status()
            existing_items = r_detail.json().get("items", [])
            folder_action = "reused"

        # 2. Idempotent upsert of all flat bundle files (by original_filename + sha256)
        by_name: dict[str, list[dict[str, Any]]] = {}
        for it in existing_items:
            fname = (it.get("original_filename") or it.get("display_name") or "").strip()
            by_name.setdefault(fname, []).append(it)

        file_results: list[dict[str, Any]] = []
        for spec in specs:
            fpath: Path = spec["path"]
            fname = fpath.name
            local_sha = _sha256_file(fpath)
            matches = by_name.get(fname, [])

            if len(matches) == 1 and (matches[0].get("sha256") or "").lower() == local_sha.lower():
                item_id = int(matches[0]["id"])
                r_upd = client.patch(
                    f"/api/drive/items/{item_id}",
                    json={
                        "is_pinned": bool(spec["is_pinned"]),
                        "sort_order": int(spec["sort_order"]),
                        "section_tag": spec["section_tag"],
                        "note": spec["note"],
                    },
                )
                r_upd.raise_for_status()
                file_results.append({"filename": fname, "item_id": item_id, "action": "unchanged", "sha256": local_sha})
                continue

            # Remove stale / duplicate versions before uploading fresh file
            for old in matches:
                r_del = client.delete(f"/api/drive/items/{int(old['id'])}")
                r_del.raise_for_status()

            mime = mimetypes.guess_type(fname)[0] or "application/octet-stream"
            with fpath.open("rb") as fh:
                r_up = client.post(
                    f"/api/drive/folders/{folder_id}/upload",
                    files={"file": (fname, fh, mime)},
                    data={"section_tag": spec["section_tag"], "note": spec["note"]},
                )
            r_up.raise_for_status()
            uploaded_items = r_up.json().get("items", [])
            if not uploaded_items:
                raise RuntimeError(f"Upload {fname} thành công nhưng không trả về item.")
            new_item_id = int(uploaded_items[0]["id"])
            r_pin = client.patch(
                f"/api/drive/items/{new_item_id}",
                json={
                    "is_pinned": bool(spec["is_pinned"]),
                    "sort_order": int(spec["sort_order"]),
                    "section_tag": spec["section_tag"],
                    "note": spec["note"],
                },
            )
            r_pin.raise_for_status()
            file_results.append(
                {
                    "filename": fname,
                    "item_id": new_item_id,
                    "action": "updated" if matches else "uploaded",
                    "sha256": local_sha,
                }
            )

        # 3. Reuse or create active public share link (stable /d/<token>)
        r_shares = client.get(f"/api/drive/folders/{folder_id}/shares")
        r_shares.raise_for_status()
        shares = r_shares.json().get("items", [])
        active_share = next((s for s in shares if not s.get("revoked") and not s.get("expired")), None)

        effective_label = share_label.strip() or folder_name[:150]
        if active_share is None:
            r_sh = client.post(
                f"/api/drive/folders/{folder_id}/shares",
                json={
                    "label": effective_label,
                    "permission": "view_download",
                    "allow_zip_download": True,
                    "allow_neac_verify": False,
                    "include_subfolders": True,
                    "notify_telegram": bool(notify_drive_opens),
                },
            )
            r_sh.raise_for_status()
            active_share = r_sh.json()
            share_action = "created"
        else:
            r_sh_patch = client.patch(
                f"/api/drive/shares/{int(active_share['id'])}",
                json={
                    "label": effective_label,
                    "permission": "view_download",
                    "allow_zip_download": True,
                    "include_subfolders": True,
                    "notify_telegram": bool(notify_drive_opens),
                },
            )
            r_sh_patch.raise_for_status()
            active_share = r_sh_patch.json()
            share_action = "reused"

        share_token = active_share["token"]
        folder_url = (active_share.get("share_url") or active_share.get("url") or "").rstrip("/")
        parsed_pub = urlparse(folder_url)
        pub_origin = f"{parsed_pub.scheme}://{parsed_pub.netloc}" if parsed_pub.scheme else ""
        report_url = f"{folder_url}/report"
        zip_url = f"{pub_origin}/api/public/drive/{share_token}/download.zip" if pub_origin else f"/api/public/drive/{share_token}/download.zip"

        manifest = {
            "ok": True,
            "project_code": project_code,
            "folder_id": folder_id,
            "folder_name": folder_name,
            "folder_action": folder_action,
            "default_view": (folder_obj.get("cover_meta") or {}).get("default_view"),
            "share_id": active_share["id"],
            "share_action": share_action,
            "token": share_token,
            "folder_url": folder_url,
            "report_url": report_url,
            "zip_url": zip_url,
            "md_file": specs[0]["path"].name,
            "pdf_file": specs[1]["path"].name,
            "files": file_results,
        }
        (bdir / PUBLISH_RESULT_FILENAME).write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return manifest
    finally:
        if own_client:
            client.close()


# ---------------------------------------------------------------------------
# Subcommand 4: VERIFY (Gate #8 — Public API + /report + Playwright DOM + ZIP)
# ---------------------------------------------------------------------------
def _run_playwright_dom_smoke(api_base: str, token: str, expected_img_count: int) -> dict[str, Any]:
    """Run headless Chromium verification on /d/<token>/report and /d/<token> via ksp-pdfsign Playwright."""
    js_script = r"""
const { createRequire } = require('node:module');
const pkgPath = process.argv[1];
const apiBase = process.argv[2];
const token = process.argv[3];
const expectedImgs = parseInt(process.argv[4], 10);
const req = createRequire(pkgPath);
const { chromium } = req('playwright');

(async () => {
  const browser = await chromium.launch({ headless: true });
  const errors = [];
  const report = { report_page: {}, folder_page: {}, errors };
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    // Isolate external third-party GeoIP calls & skip POST /telemetry (prevents localhost CSRF 403 and log pollution)
    await context.route('**/*', (route) => {
      const url = route.request().url();
      if (url.endsWith('/telemetry')) {
        return route.fulfill({ status: 200, contentType: 'application/json', body: '{"ok":true}' });
      }
      if (url.startsWith(apiBase) || url.startsWith('data:') || url.startsWith('blob:')) {
        return route.continue();
      }
      return route.fulfill({ status: 200, contentType: 'application/json', body: '{}' });
    });

    // 1. Check /d/<token>/report
    const p1 = await context.newPage();
    const c1 = [];
    const pe1 = [];
    const badHttp1 = [];
    p1.on('console', (m) => { if (m.type() === 'error') c1.push(m.text()); });
    p1.on('pageerror', (e) => pe1.push(String(e)));
    p1.on('response', (res) => {
      if (res.url().startsWith(apiBase) && res.status() >= 400) {
        badHttp1.push(`${res.status()} ${res.url()}`);
      }
    });
    const resp1 = await p1.goto(`${apiBase}/d/${encodeURIComponent(token)}/report`, { waitUntil: 'networkidle', timeout: 30000 });
    await p1.waitForSelector('main.md-sheet', { timeout: 15000 });
    // Scroll through page so lazy images load completely
    await p1.evaluate(async () => {
      const imgs = Array.from(document.querySelectorAll('main.md-sheet img'));
      for (const img of imgs) {
        img.loading = 'eager';
        img.scrollIntoView();
      }
      await Promise.all(imgs.map((img) => (
        img.complete ? Promise.resolve() : new Promise((res) => { img.onload = res; img.onerror = res; setTimeout(res, 10000); })
      )));
    });
    const imgStats = await p1.evaluate(() => {
      const imgs = Array.from(document.querySelectorAll('main.md-sheet img'));
      return {
        total: imgs.length,
        broken: imgs.filter((i) => !i.complete || i.naturalWidth === 0).map((i) => i.getAttribute('src')),
      };
    });
    report.report_page = {
      status: resp1 ? resp1.status() : 0,
      img_total: imgStats.total,
      broken_imgs: imgStats.broken,
      same_origin_http_errors: badHttp1,
      console_notices: c1,
      page_errors: pe1,
    };
    if (!resp1 || resp1.status() !== 200) errors.push(`Report page HTTP ${resp1 ? resp1.status() : 0}`);
    if (imgStats.total < expectedImgs) errors.push(`Report DOM imgs ${imgStats.total} < expected ${expectedImgs}`);
    if (imgStats.broken.length > 0) errors.push(`Report DOM broken imgs: ${JSON.stringify(imgStats.broken)}`);
    if (badHttp1.length > 0) errors.push(`Report same-origin HTTP errors: ${badHttp1.join(' | ')}`);
    if (pe1.length > 0) errors.push(`Report page errors: ${pe1.join(' | ')}`);
    await p1.close();

    // 2. Check /d/<token> (must default to Files view, NOT Album Mode!)
    const p2 = await context.newPage();
    const c2 = [];
    const pe2 = [];
    const badHttp2 = [];
    p2.on('console', (m) => { if (m.type() === 'error') c2.push(m.text()); });
    p2.on('pageerror', (e) => pe2.push(String(e)));
    p2.on('response', (res) => {
      if (res.url().startsWith(apiBase) && res.status() >= 400) {
        badHttp2.push(`${res.status()} ${res.url()}`);
      }
    });
    const resp2 = await p2.goto(`${apiBase}/d/${encodeURIComponent(token)}`, { waitUntil: 'networkidle', timeout: 30000 });
    await p2.waitForSelector('[data-page="public-drive"]', { timeout: 15000 });
    await p2.waitForTimeout(600);
    const folderState = await p2.evaluate(() => {
      const reportBtn = document.querySelector('a[href$="/report"]');
      const albumHero = document.querySelector('.alb-hero-cover');
      const filesModePressed = Array.from(document.querySelectorAll('.alb-mode-btn')).some(
        (b) => (b.textContent || '').includes('Thư mục') && b.getAttribute('aria-pressed') === 'true'
      );
      return {
        has_report_button: Boolean(reportBtn),
        is_album_mode: Boolean(albumHero),
        files_mode_pressed: filesModePressed,
      };
    });
    report.folder_page = {
      status: resp2 ? resp2.status() : 0,
      ...folderState,
      same_origin_http_errors: badHttp2,
      console_notices: c2,
      page_errors: pe2,
    };
    if (!resp2 || resp2.status() !== 200) errors.push(`Folder page HTTP ${resp2 ? resp2.status() : 0}`);
    if (folderState.is_album_mode) errors.push('Folder page opened in Album Mode instead of Files view!');
    if (!folderState.has_report_button) errors.push('Folder page missing "Xem báo cáo tổng hợp" (/report) button in Files view!');
    if (badHttp2.length > 0) errors.push(`Folder same-origin HTTP errors: ${badHttp2.join(' | ')}`);
    if (pe2.length > 0) errors.push(`Folder page errors: ${pe2.join(' | ')}`);
    await p2.close();

    await context.close();
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify(report));
  process.exit(errors.length === 0 ? 0 : 1);
})().catch((err) => {
  console.error(String(err));
  process.exit(2);
});
"""
    pw_env = dict(os.environ)
    if not pw_env.get("PLAYWRIGHT_BROWSERS_PATH"):
        pw_candidates: list[Path] = []
        try:
            pw_candidates.append(Path(pwd.getpwuid(os.getuid()).pw_dir) / ".cache" / "ms-playwright")
        except Exception:  # noqa: BLE001
            pass
        pw_candidates.append(Path("/home/ksp/.cache/ms-playwright"))
        for cand in pw_candidates:
            if cand.is_dir():
                pw_env["PLAYWRIGHT_BROWSERS_PATH"] = str(cand)
                break

    proc = subprocess.run(
        ["node", "-e", js_script, str(FRONTEND_PKG_JSON), api_base.rstrip("/"), token, str(expected_img_count)],
        capture_output=True,
        text=True,
        env=pw_env,
        timeout=90,
        check=False,
    )
    stdout = (proc.stdout or "").strip()
    stderr = (proc.stderr or "").strip()
    if stdout:
        try:
            data = json.loads(stdout.splitlines()[-1])
            return {"ok": proc.returncode == 0, **data}
        except json.JSONDecodeError:
            pass
    return {"ok": False, "errors": [f"Playwright smoke lỗi (rc={proc.returncode}): {stderr or stdout}"]}


def verify_published(
    bundle_dir: Path | None,
    *,
    token: str | None = None,
    api_base: str = DEFAULT_API_BASE,
    run_playwright: bool = True,
    http_client: httpx.Client | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    expected_files: list[str] = []
    expected_imgs: list[str] = []

    if bundle_dir is not None:
        bdir = bundle_dir.resolve()
        if not token:
            res_file = bdir / PUBLISH_RESULT_FILENAME
            if not res_file.is_file():
                return {"passed": False, "errors": [f"[Gate #8] Thiếu --token và không tìm thấy {res_file}."]}
            saved = json.loads(res_file.read_text(encoding="utf-8"))
            token = saved.get("token")
        for p in sorted(bdir.iterdir()):
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in PUBLISHABLE_EXTS:
                expected_files.append(p.name)
                if p.suffix.lower() in IMAGE_EXTS:
                    expected_imgs.append(p.name)

    if not token:
        return {"passed": False, "errors": ["[Gate #8] Thiếu share token để xác minh."]}

    base = api_base.rstrip("/")
    own_client = http_client is None
    client = http_client or httpx.Client(base_url=base, timeout=60.0)

    summary: dict[str, Any] = {"token": token, "api_base": base}
    try:
        # 1. Public Drive JSON metadata check
        r_pub = client.get(f"/api/public/drive/{token}")
        if r_pub.status_code != 200:
            errors.append(f"[Gate #8] GET /api/public/drive/{token} trả HTTP {r_pub.status_code}.")
            return {"passed": False, "errors": errors, **summary}

        pub = r_pub.json()
        if pub.get("locked") is not False:
            errors.append("[Gate #8] Public share đang bị khóa (locked != false).")
        folder_meta = (pub.get("folder") or {}).get("cover_meta") or {}
        if folder_meta.get("default_view") != "files":
            errors.append(
                f"[Gate #8] cover_meta.default_view={folder_meta.get('default_view')!r} (BẮT BUỘC == 'files' để chống Album Mode hijack)."
            )
        remote_names = {
            (it.get("original_filename") or it.get("display_name") or "")
            for it in (pub.get("items") or [])
        }
        missing_remote = [f for f in expected_files if f not in remote_names]
        if missing_remote:
            errors.append(f"[Gate #8] Thiếu tệp trên KSP Drive: {missing_remote}")
        summary["remote_item_count"] = len(remote_names)
        summary["default_view"] = folder_meta.get("default_view")

        # 2. /d/<token>/report HTML + rewritten images + 200 image fetches
        r_rep = client.get(f"/d/{token}/report")
        if r_rep.status_code != 200:
            errors.append(f"[Gate #8] GET /d/{token}/report trả HTTP {r_rep.status_code}.")
        else:
            rep_html = r_rep.text
            if 'class="md-sheet"' not in rep_html:
                errors.append("[Gate #8] /d/<token>/report không có khung nội dung Markdown (md-sheet).")

            body_only = _strip_pre_and_code_html(rep_html)
            escaped_tags = ESCAPED_HTML_TAG_RE.findall(body_only)
            if escaped_tags:
                errors.append(f"[Gate #8] /d/<token>/report có thẻ HTML bị escape: {escaped_tags[:5]}")

            img_srcs = re.findall(r'<img\b[^>]*\bsrc="([^"]+)"', rep_html)
            unrewritten = [s for s in img_srcs if not s.startswith(f"/api/public/drive/{token}/items/")]
            if unrewritten:
                errors.append(f"[Gate #8] /d/<token>/report có ảnh chưa rewrite URL công khai: {unrewritten[:5]}")
            if expected_imgs and len(img_srcs) < len(expected_imgs):
                errors.append(
                    f"[Gate #8] /d/<token>/report chỉ dựng {len(img_srcs)} ảnh (kỳ vọng >= {len(expected_imgs)})."
                )

            img_http_ok = 0
            for src in dict.fromkeys(img_srcs):
                r_img = client.get(src)
                ctype = (r_img.headers.get("content-type") or "").lower()
                if r_img.status_code != 200 or not ctype.startswith("image/") or len(r_img.content) < 100:
                    errors.append(f"[Gate #8] Ảnh {src} lỗi: HTTP {r_img.status_code}, content-type={ctype!r}, bytes={len(r_img.content)}")
                else:
                    img_http_ok += 1
            summary["report_images_verified"] = img_http_ok

        # 3. /api/public/drive/<token>/download.zip integrity check
        r_zip = client.get(f"/api/public/drive/{token}/download.zip")
        if r_zip.status_code != 200:
            errors.append(f"[Gate #8] GET /download.zip trả HTTP {r_zip.status_code}.")
        else:
            try:
                with zipfile.ZipFile(io.BytesIO(r_zip.content)) as zf:
                    bad = zf.testzip()
                    if bad is not None:
                        errors.append(f"[Gate #8] Tệp nén ZIP bị lỗi CRC tại: {bad}")
                    zip_entries = zf.namelist()
                    zip_basenames = {Path(n).name for n in zip_entries}
                    # Verify flat paths inside ZIP (no unexpected nested folder breaking local .md refs)
                    nested_in_zip = [n for n in zip_entries if "/" in n.strip("/")]
                    if nested_in_zip:
                        errors.append(f"[Gate #8] Tệp ZIP chứa đường dẫn lồng nhau không phẳng: {nested_in_zip[:5]}")
                    missing_in_zip = [f for f in expected_files if f not in zip_basenames]
                    if missing_in_zip:
                        errors.append(f"[Gate #8] Tệp ZIP thiếu các tệp: {missing_in_zip}")
                    summary["zip_entries"] = len(zip_entries)
            except zipfile.BadZipFile as exc:
                errors.append(f"[Gate #8] /download.zip không phải tệp ZIP hợp lệ: {exc}")

        # 4. Headless Playwright DOM smoke test
        if run_playwright:
            pw_res = _run_playwright_dom_smoke(base, token, len(expected_imgs))
            summary["playwright"] = pw_res
            if not pw_res.get("ok"):
                errors.extend(f"[Gate #8 Playwright] {e}" for e in pw_res.get("errors", ["Playwright failed"]))
    finally:
        if own_client:
            client.close()

    return {"passed": len(errors) == 0, "errors": errors, **summary}


# ---------------------------------------------------------------------------
# Subcommand 5: TELEGRAM DISPATCH (Gate #9 — Hardcoded speak_tts=False!)
# ---------------------------------------------------------------------------
def build_telegram_payload(
    *,
    title: str,
    report_url: str,
    folder_url: str,
    summary: str = "",
    chat_id: str | None = None,
) -> dict[str, Any]:
    """Build safe HTML Telegram payload with speak_tts HARDCODED to False."""
    safe_title = html_lib.escape(title.strip())
    safe_report = html_lib.escape(report_url.strip())
    safe_folder = html_lib.escape(folder_url.strip())
    lines = [
        f"🎬 <b>{safe_title}</b>",
    ]
    if summary.strip():
        lines.append(html_lib.escape(summary.strip()))
    lines.extend(
        [
            "",
            f"📖 <b>Đọc hướng dẫn trực tuyến (kèm ảnh &amp; mục lục):</b>\n{safe_report}",
            "",
            f"📁 <b>Thư mục đầy đủ (.md + .pdf + toàn bộ ảnh + tải ZIP):</b>\n{safe_folder}",
            "",
            "👉 Anh có thể copy gửi thẳng link trên cho đội quay video (Nhâm) sử dụng ngay không cần đăng nhập.",
        ]
    )
    payload: dict[str, Any] = {
        "message": "\n".join(lines),
        "chat_id": chat_id.strip() if chat_id and chat_id.strip() else None,
        "speak_tts": False,  # HARDCODED: NEVER speak raw URLs over office BLE speaker!
        "parse_mode": "HTML",
    }
    return payload


def send_telegram_notification(
    bundle_dir: Path | None = None,
    *,
    title: str = "",
    report_url: str = "",
    folder_url: str = "",
    summary: str = "",
    chat_id: str | None = None,
    dry_run: bool = False,
    attach_pdf: bool = False,
    api_base: str = DEFAULT_API_BASE,
    token_file: str | None = None,
    http_client: httpx.Client | None = None,
) -> dict[str, Any]:
    pdf_path: Path | None = None
    if bundle_dir is not None:
        bdir = bundle_dir.resolve()
        res_file = bdir / PUBLISH_RESULT_FILENAME
        if res_file.is_file():
            saved = json.loads(res_file.read_text(encoding="utf-8"))
            title = title or saved.get("folder_name", "")
            report_url = report_url or saved.get("report_url", "")
            folder_url = folder_url or saved.get("folder_url", "")
            pdf_name = saved.get("pdf_file", "")
            if pdf_name and (bdir / pdf_name).is_file():
                pdf_path = bdir / pdf_name

    if not title or not report_url or not folder_url:
        raise ValueError("Thiếu title / report_url / folder_url (hãy truyền tham số hoặc chạy publish trước).")

    payload = build_telegram_payload(
        title=title,
        report_url=report_url,
        folder_url=folder_url,
        summary=summary,
        chat_id=chat_id,
    )
    # Belt-and-suspenders invariant
    assert payload["speak_tts"] is False, "Invariant violation: speak_tts MUST be False"

    if dry_run:
        return {"ok": True, "dry_run": True, "payload": payload, "attach_pdf": bool(attach_pdf and pdf_path)}

    base = api_base.rstrip("/")
    bearer = "" if http_client is not None else resolve_bearer_token(token_file)
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}

    own_client = http_client is None
    client = http_client or httpx.Client(base_url=base, headers=headers, timeout=60.0)
    try:
        r = client.post("/api/telegram/send", json=payload)
        r.raise_for_status()
        res = r.json()
        if not res.get("ok") or int(res.get("delivered_count") or 0) < 1:
            raise RuntimeError(f"Telegram send trả kết quả không đạt: {res}")

        pdf_sent = False
        if attach_pdf and pdf_path is not None and pdf_path.is_file():
            safe_pdf_caption = f"📄 Bản PDF offline: {html_lib.escape(title.strip()[:450])}"
            with pdf_path.open("rb") as fh:
                r_doc = client.post(
                    "/api/telegram/send-document",
                    files={"file": (pdf_path.name, fh, "application/pdf")},
                    data={
                        "caption": safe_pdf_caption,
                        "chat_id": payload["chat_id"] or "",
                        "parse_mode": "HTML",
                        "speak_tts": "false",
                    },
                )
            r_doc.raise_for_status()
            pdf_sent = bool(r_doc.json().get("ok"))

        return {
            "ok": True,
            "dry_run": False,
            "delivered_count": res.get("delivered_count", 0),
            "speak_tts": False,
            "chat_id": payload["chat_id"] or "(default admin DM)",
            "pdf_attached": pdf_sent,
        }
    finally:
        if own_client:
            client.close()


# ---------------------------------------------------------------------------
# Pretty Printing & CLI Entrypoint
# ---------------------------------------------------------------------------
def _print_lint_report(rep: LintReport, as_json: bool) -> None:
    if as_json:
        print(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2))
        return
    status_str = "PASS" if rep.passed else "FAIL"
    print(f"=== iNut Video-Doc CI Lint [{status_str}] ===")
    print(f"Bundle : {rep.bundle_dir}")
    if rep.stats:
        print(
            f"Stats  : md={rep.stats.get('md_file')} | imgs={rep.stats.get('md_image_refs')}/{rep.stats.get('disk_images')} "
            f"| toc={rep.stats.get('toc_count')} | words={rep.stats.get('word_count')} (~{rep.stats.get('read_min')}m)"
        )
    if rep.editorial_checks:
        print("8-Block Editorial Checklist:")
        for block, ok in rep.editorial_checks.items():
            mark = "PASS" if ok else "WARN"
            print(f"  [{mark}] {block}")
    if rep.warnings:
        print(f"Warnings ({len(rep.warnings)}):")
        for w in rep.warnings:
            print(f"  - {w}")
    if rep.errors:
        print(f"Errors ({len(rep.errors)}):")
        for e in rep.errors:
            print(f"  - {e}")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="inut_doc_ci.py",
        description="iNut Video-Doc CI CLI (v1.0) — Lint, PDF, KSP Drive Publish, Verify & Telegram",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # lint
    p_lint = sub.add_parser("lint", help="Run Gates #1/#3/#4/#5 + 8-Block Editorial Checklist")
    p_lint.add_argument("bundle_dir", type=Path)
    p_lint.add_argument("--min-width", type=int, default=720)
    p_lint.add_argument("--allow-no-images", action="store_true")
    p_lint.add_argument("--strict-editorial", action="store_true")
    p_lint.add_argument("--forbid-regex", action="append", default=[])
    p_lint.add_argument("--json", action="store_true")

    # pdf
    p_pdf = sub.add_parser("pdf", help="Run Gate #6 — Build A4 PDF with WeasyPrint & verify via pypdf")
    p_pdf.add_argument("bundle_dir", type=Path)
    p_pdf.add_argument("--out", type=Path, default=None)
    p_pdf.add_argument("--min-pages", type=int, default=2)
    p_pdf.add_argument("--min-size-bytes", type=int, default=50_000)
    p_pdf.add_argument("--json", action="store_true")

    # publish
    p_pub = sub.add_parser("publish", help="Run Gate #7 — Idempotent HTTP upload to KSP Drive")
    p_pub.add_argument("bundle_dir", type=Path)
    p_pub.add_argument("--project-code", required=True)
    p_pub.add_argument("--folder-name", required=True)
    p_pub.add_argument("--customer", default="Đội Video (Nhâm) — iNut JSC")
    p_pub.add_argument("--description", default="")
    p_pub.add_argument("--share-label", default="")
    p_pub.add_argument(
        "--notify-drive-opens",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Bật/tắt báo Telegram khi khách xem link Drive (mặc định: bật)",
    )
    p_pub.add_argument("--api-base", default=DEFAULT_API_BASE)
    p_pub.add_argument("--token-file", default=None)
    p_pub.add_argument("--json", action="store_true")

    # verify
    p_ver = sub.add_parser("verify", help="Run Gate #8 — Live public API, /report, Playwright DOM & ZIP verify")
    p_ver.add_argument("bundle_dir", type=Path, nargs="?", default=None)
    p_ver.add_argument("--token", default=None)
    p_ver.add_argument("--api-base", default=DEFAULT_API_BASE)
    p_ver.add_argument("--skip-playwright", action="store_true")
    p_ver.add_argument("--json", action="store_true")

    # telegram
    p_tg = sub.add_parser("telegram", help="Run Gate #9 — Safe Telegram dispatch (speak_tts=false)")
    p_tg.add_argument("bundle_dir", type=Path, nargs="?", default=None)
    p_tg.add_argument("--report-url", default="")
    p_tg.add_argument("--folder-url", default="")
    p_tg.add_argument("--title", default="")
    p_tg.add_argument("--summary", default="")
    p_tg.add_argument("--chat-id", default=None)
    p_tg.add_argument("--dry-run", action="store_true")
    p_tg.add_argument("--attach-pdf", action="store_true")
    p_tg.add_argument("--api-base", default=DEFAULT_API_BASE)
    p_tg.add_argument("--token-file", default=None)
    p_tg.add_argument("--json", action="store_true")

    # run
    p_run = sub.add_parser("run", help="Full pipeline: lint -> pdf -> publish -> verify -> telegram")
    p_run.add_argument("bundle_dir", type=Path)
    p_run.add_argument("--project-code", required=True)
    p_run.add_argument("--folder-name", required=True)
    p_run.add_argument("--customer", default="Đội Video (Nhâm) — iNut JSC")
    p_run.add_argument("--description", default="")
    p_run.add_argument("--share-label", default="")
    p_run.add_argument("--summary", default="")
    p_run.add_argument("--chat-id", default=None)
    p_run.add_argument("--strict-editorial", action="store_true")
    p_run.add_argument("--forbid-regex", action="append", default=[])
    p_run.add_argument(
        "--notify-drive-opens",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Bật/tắt báo Telegram khi khách xem link Drive (mặc định: bật)",
    )
    p_run.add_argument("--skip-playwright", action="store_true")
    p_run.add_argument("--skip-telegram", action="store_true")
    p_run.add_argument("--dry-run-telegram", action="store_true")
    p_run.add_argument("--attach-pdf", action="store_true")
    p_run.add_argument("--api-base", default=DEFAULT_API_BASE)
    p_run.add_argument("--token-file", default=None)
    p_run.add_argument("--json", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.command == "lint":
        rep = lint_bundle(
            args.bundle_dir,
            min_width=args.min_width,
            allow_no_images=args.allow_no_images,
            strict_editorial=args.strict_editorial,
            forbid_regexes=args.forbid_regex,
        )
        _print_lint_report(rep, args.json)
        return 0 if rep.passed else 1

    if args.command == "pdf":
        rep = build_and_verify_pdf(
            args.bundle_dir,
            out_path=args.out,
            min_pages=args.min_pages,
            min_size_bytes=args.min_size_bytes,
        )
        print(json.dumps(asdict(rep), ensure_ascii=False, indent=2))
        return 0 if rep.passed else 1

    if args.command == "publish":
        manifest = publish_bundle(
            args.bundle_dir,
            project_code=args.project_code,
            folder_name=args.folder_name,
            customer_name=args.customer,
            description=args.description,
            share_label=args.share_label,
            notify_drive_opens=args.notify_drive_opens,
            api_base=args.api_base,
            token_file=args.token_file,
        )
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0

    if args.command == "verify":
        res = verify_published(
            args.bundle_dir,
            token=args.token,
            api_base=args.api_base,
            run_playwright=not args.skip_playwright,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("passed") else 1

    if args.command == "telegram":
        res = send_telegram_notification(
            args.bundle_dir,
            title=args.title,
            report_url=args.report_url,
            folder_url=args.folder_url,
            summary=args.summary,
            chat_id=args.chat_id,
            dry_run=args.dry_run,
            attach_pdf=args.attach_pdf,
            api_base=args.api_base,
            token_file=args.token_file,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.command == "run":
        # Stage 1: Lint (Gates #1, #3, #4, #5)
        lint_rep = lint_bundle(
            args.bundle_dir,
            strict_editorial=args.strict_editorial,
            extra_metadata_texts=[args.folder_name, args.description, args.share_label],
            forbid_regexes=args.forbid_regex,
        )
        if not lint_rep.passed:
            _print_lint_report(lint_rep, args.json)
            return 1

        # Stage 2: PDF Build & Verify (Gate #6)
        pdf_rep = build_and_verify_pdf(args.bundle_dir)
        if not pdf_rep.passed:
            print(json.dumps({"stage": "pdf", "passed": False, "pdf": asdict(pdf_rep)}, ensure_ascii=False, indent=2))
            return 1

        # Stage 3: Idempotent HTTP Publish (Gate #7)
        pub_manifest = publish_bundle(
            args.bundle_dir,
            project_code=args.project_code,
            folder_name=args.folder_name,
            customer_name=args.customer,
            description=args.description,
            share_label=args.share_label,
            notify_drive_opens=args.notify_drive_opens,
            api_base=args.api_base,
            token_file=args.token_file,
        )

        # Stage 4: Live Verification (Gate #8)
        ver_res = verify_published(
            args.bundle_dir,
            token=pub_manifest["token"],
            api_base=args.api_base,
            run_playwright=not args.skip_playwright,
        )
        if not ver_res.get("passed"):
            print(
                json.dumps(
                    {"stage": "verify", "passed": False, "publish": pub_manifest, "verify": ver_res},
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 1

        # Stage 5: Safe Telegram Dispatch (Gate #9)
        tg_res: dict[str, Any] = {"skipped": True}
        if not args.skip_telegram:
            tg_res = send_telegram_notification(
                args.bundle_dir,
                title=args.folder_name,
                report_url=pub_manifest["report_url"],
                folder_url=pub_manifest["folder_url"],
                summary=args.summary,
                chat_id=args.chat_id,
                dry_run=args.dry_run_telegram,
                attach_pdf=args.attach_pdf,
                api_base=args.api_base,
                token_file=args.token_file,
            )

        out = {
            "ok": True,
            "lint": lint_rep.to_dict(),
            "pdf": asdict(pdf_rep),
            "publish": pub_manifest,
            "verify": ver_res,
            "telegram": tg_res,
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
