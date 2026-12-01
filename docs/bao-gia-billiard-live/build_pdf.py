#!/usr/bin/env python3
"""Render BANG_GIA_PHAN_MEM_BILLIARD_LIVE.md thành PDF A4 chuẩn doanh nghiệp bằng WeasyPrint.

Không phụ thuộc thư viện Markdown bên ngoài — chỉ dùng thư viện chuẩn Python và WeasyPrint
trong `/home/ksp/ksp-pdfsign/backend/.venv`.
"""
from __future__ import annotations

import base64
import html
import re
from pathlib import Path

from pypdf import PdfReader
from weasyprint import HTML

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
MD_PATH = HERE / "BANG_GIA_PHAN_MEM_BILLIARD_LIVE.md"
PDF_PATH = HERE / "BANG_GIA_PHAN_MEM_BILLIARD_LIVE.pdf"
LOGO_PATH = REPO_ROOT / "backend" / "app" / "assets" / "logo.png"


def _escape_css_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def extract_meta(md_text: str) -> dict[str, str]:
    """Trích xuất mã tài liệu, phiên bản và ngày cập nhật từ đầu file Markdown."""
    code_m = re.search(r"\*\*Mã tài liệu:\*\*\s*`([^`]+)`", md_text)
    ver_m = re.search(r"\*\*Phiên bản:\*\*\s*`([^`]+)`", md_text)
    date_m = re.search(r"\*\*Ngày cập nhật:\*\*\s*`([^`]+)`", md_text)
    title_m = re.search(r"^#\s+(.+)$", md_text, flags=re.MULTILINE)
    return {
        "doc_code": code_m.group(1).strip() if code_m else "BG-BL-MASTER",
        "version": ver_m.group(1).strip() if ver_m else "v1.0",
        "updated_at": date_m.group(1).strip() if date_m else "",
        "title": title_m.group(1).strip() if title_m else "BẢNG TỔNG HỢP BÁO GIÁ BILLIARD LIVE",
    }


def render_inline(text: str) -> str:
    """Chuyển đổi định dạng inline Markdown (`code`, **bold**, *italic*, link) sang HTML an toàn."""
    code_tokens: list[str] = []

    def _hold_code(match: re.Match[str]) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{html.escape(match.group(1))}</code>")
        return f"\x00CODE{idx}\x00"

    text = re.sub(r"`([^`]+)`", _hold_code, text)

    link_tokens: list[str] = []

    def _hold_md_link(match: re.Match[str]) -> str:
        idx = len(link_tokens)
        label = html.escape(match.group(1))
        url = html.escape(match.group(2), quote=True)
        link_tokens.append(f'<a href="{url}">{label}</a>')
        return f"\x00LINK{idx}\x00"

    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", _hold_md_link, text)

    def _hold_bare_url(match: re.Match[str]) -> str:
        idx = len(link_tokens)
        raw_url = match.group(0)
        escaped = html.escape(raw_url, quote=True)
        link_tokens.append(f'<a href="{escaped}">{escaped}</a>')
        return f"\x00LINK{idx}\x00"

    text = re.sub(r"https?://[^\s<>()]+", _hold_bare_url, text)

    escaped = html.escape(text)
    # Bold then italic (avoid breaking inside words)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"<em>\1</em>", escaped)

    for idx, tok in enumerate(link_tokens):
        escaped = escaped.replace(f"\x00LINK{idx}\x00", tok)
    for idx, tok in enumerate(code_tokens):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", tok)
    return escaped


def _split_pipe_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _is_table_sep(line: str) -> list[str] | None:
    stripped = line.strip()
    if "|" not in stripped:
        return None
    cells = _split_pipe_row(stripped)
    if not cells:
        return None
    aligns: list[str] = []
    for c in cells:
        if not re.fullmatch(r":?-{3,}:?", c):
            return None
        if c.startswith(":") and c.endswith(":"):
            aligns.append("center")
        elif c.endswith(":"):
            aligns.append("right")
        else:
            aligns.append("left")
    return aligns


def markdown_to_html(md_text: str) -> str:
    """Chuyển đổi Markdown GFM (heading, callout, table, list, fenced code) thành HTML."""
    lines = md_text.splitlines()
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            cls = f' class="lang-{html.escape(lang)}"' if lang else ""
            out.append(f"<pre{cls}><code>{html.escape(chr(10).join(code_lines))}</code></pre>")
            continue

        # Horizontal rule
        if re.fullmatch(r"-{3,}|\*{3,}", stripped):
            out.append("<hr>")
            i += 1
            continue

        # Headings (skip duplicate top H1 — rendered inside hero banner)
        h_match = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if h_match:
            level = len(h_match.group(1))
            text = h_match.group(2).strip()
            if level == 1 and not out:
                i += 1
                continue
            out.append(f"<h{level}>{render_inline(text)}</h{level}>")
            i += 1
            continue

        # Blockquote / Callout
        if stripped.startswith(">"):
            bq_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                content = re.sub(r"^>\s?", "", lines[i].strip())
                bq_lines.append(content)
                i += 1
            rendered_lines = [render_inline(l) for l in bq_lines if l]
            cls = "callout meta-callout" if not out else "callout"
            out.append(f'<div class="{cls}">' + "<br>".join(rendered_lines) + "</div>")
            continue

        # GFM Pipe Table
        if stripped.startswith("|") and i + 1 < n:
            aligns = _is_table_sep(lines[i + 1])
            if aligns is not None:
                headers = _split_pipe_row(line)
                i += 2
                rows: list[list[str]] = []
                while i < n and lines[i].strip().startswith("|"):
                    rows.append(_split_pipe_row(lines[i]))
                    i += 1
                ncols = len(headers)
                if ncols >= 8:
                    table_cls = "wide-table"
                elif ncols >= 7:
                    table_cls = "dense-table"
                else:
                    table_cls = "std-table"

                parts = [f'<table class="{table_cls}"><thead><tr>']
                for idx_col, h_cell in enumerate(headers):
                    al = aligns[idx_col] if idx_col < len(aligns) else "left"
                    parts.append(f'<th class="align-{al}">{render_inline(h_cell)}</th>')
                parts.append("</tr></thead><tbody>")
                for row in rows:
                    parts.append("<tr>")
                    for idx_col in range(ncols):
                        cell = row[idx_col] if idx_col < len(row) else ""
                        al = aligns[idx_col] if idx_col < len(aligns) else "left"
                        nowrap = " num-col" if al == "right" else ""
                        parts.append(f'<td class="align-{al}{nowrap}">{render_inline(cell)}</td>')
                    parts.append("</tr>")
                parts.append("</tbody></table>")
                out.append("".join(parts))
                continue

        # Lists (ordered & unordered with optional level-2 bullets)
        ol_m = re.match(r"^(\d+)\.\s+(.+)$", line)
        ul_m = re.match(r"^[-*]\s+(.+)$", line)
        if ol_m or ul_m:
            is_ordered = bool(ol_m)
            tag = "ol" if is_ordered else "ul"
            start_num = int(ol_m.group(1)) if ol_m else 1
            items_html: list[str] = []

            while i < n:
                cur = lines[i]
                if not cur.strip():
                    # Look ahead past blank lines to continue the same list if matching item follows
                    j = i + 1
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n:
                        nxt_ol = re.match(r"^(\d+)\.\s+(.+)$", lines[j])
                        nxt_ul = re.match(r"^[-*]\s+(.+)$", lines[j])
                        if (is_ordered and nxt_ol) or ((not is_ordered) and nxt_ul):
                            i = j
                            continue
                    break
                cur_ol = re.match(r"^(\d+)\.\s+(.+)$", cur)
                cur_ul = re.match(r"^[-*]\s+(.+)$", cur)
                if is_ordered and cur_ol:
                    item_parts = [render_inline(cur_ol.group(2).strip())]
                    i += 1
                elif (not is_ordered) and cur_ul:
                    item_parts = [render_inline(cur_ul.group(1).strip())]
                    i += 1
                else:
                    break

                # Consume nested sub-bullets / continuation lines under this item
                sub_bullets: list[str] = []
                while i < n:
                    nxt = lines[i]
                    if not nxt.strip():
                        if i + 1 < n and (lines[i + 1].startswith("   ") or lines[i + 1].strip().startswith("```")) and is_ordered:
                            i += 1
                            continue
                        break
                    sub_m = re.match(r"^\s{2,4}[-*]\s+(.+)$", nxt)
                    cont_m = re.match(r"^\s{2,4}(?!\d+\.\s)(?!```)(.+)$", nxt)
                    if sub_m:
                        sub_bullets.append(f"<li>{render_inline(sub_m.group(1).strip())}</li>")
                        i += 1
                    elif nxt.strip().startswith("```") and is_ordered:
                        if sub_bullets:
                            item_parts.append(f"<ul>{''.join(sub_bullets)}</ul>")
                            sub_bullets = []
                        lang = nxt.strip()[3:].strip()
                        i += 1
                        code_lines = []
                        while i < n and not lines[i].strip().startswith("```"):
                            code_lines.append(lines[i])
                            i += 1
                        if i < n:
                            i += 1
                        cls = f' class="lang-{html.escape(lang)}"' if lang else ""
                        item_parts.append(f"<pre{cls}><code>{html.escape(chr(10).join(code_lines))}</code></pre>")
                    elif cont_m:
                        if sub_bullets:
                            item_parts.append(f"<ul>{''.join(sub_bullets)}</ul>")
                            sub_bullets = []
                        item_parts.append(f"<br>{render_inline(cont_m.group(1).strip())}")
                        i += 1
                    else:
                        break
                if sub_bullets:
                    item_parts.append(f"<ul>{''.join(sub_bullets)}</ul>")
                items_html.append(f"<li>{''.join(item_parts)}</li>")

            open_tag = f'<ol start="{start_num}">' if (is_ordered and start_num != 1) else f"<{tag}>"
            out.append(f"{open_tag}{''.join(items_html)}</{tag}>")
            continue

        # Paragraph (group consecutive plain text lines)
        para_lines: list[str] = []
        while i < n:
            cur = lines[i]
            cs = cur.strip()
            if (
                not cs
                or cs.startswith("#")
                or cs.startswith(">")
                or cs.startswith("```")
                or re.fullmatch(r"-{3,}|\*{3,}", cs)
                or re.match(r"^[-*]\s+", cur)
                or re.match(r"^\d+\.\s+", cur)
                or (cs.startswith("|") and i + 1 < n and _is_table_sep(lines[i + 1]) is not None)
            ):
                break
            para_lines.append(cs)
            i += 1
        out.append("<p>" + "<br>".join(render_inline(l) for l in para_lines) + "</p>")

    return "\n".join(out)


def build_html(md_text: str) -> str:
    meta = extract_meta(md_text)
    body_html = markdown_to_html(md_text)

    logo_uri = ""
    if LOGO_PATH.exists():
        logo_uri = "data:image/png;base64," + base64.b64encode(LOGO_PATH.read_bytes()).decode()

    footer_left = _escape_css_string(
        f"INUT JSC · {meta['doc_code']} · Phiên bản {meta['version']} ({meta['updated_at']})"
    )
    footer_right = "Trang \" counter(page) \" / \" counter(pages) \""

    logo_html = (
        f'<img class="brand-logo" src="{logo_uri}" alt="INUT JSC Logo">'
        if logo_uri
        else ""
    )

    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<title>{html.escape(meta['title'])}</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 11mm 10mm 13mm 10mm;
    @bottom-left {{
      content: "{footer_left}";
      font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
      font-size: 7.2pt;
      color: #64748b;
      border-top: 0.5pt solid #cbd5e1;
      padding-top: 3pt;
      white-space: nowrap;
    }}
    @bottom-center {{
      content: "";
      border-top: 0.5pt solid #cbd5e1;
      padding-top: 3pt;
    }}
    @bottom-right {{
      content: "{footer_right}";
      font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
      font-size: 7.2pt;
      color: #475569;
      font-weight: 700;
      border-top: 0.5pt solid #cbd5e1;
      padding-top: 3pt;
      white-space: nowrap;
    }}
  }}
  @page :first {{
    margin-top: 10mm;
  }}

  * {{
    box-sizing: border-box;
  }}
  body {{
    font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
    font-size: 8.2pt;
    line-height: 1.38;
    color: #0f172a;
    margin: 0;
    padding: 0;
  }}

  .hero-banner {{
    background: linear-gradient(135deg, #0f172a 0%, #0369a1 100%);
    color: #ffffff;
    border-radius: 6pt;
    padding: 10pt 12pt;
    margin-bottom: 8pt;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10pt;
  }}
  .hero-left {{
    display: flex;
    align-items: center;
    gap: 10pt;
    flex: 1;
  }}
  .brand-logo {{
    width: 36pt;
    height: 36pt;
    object-fit: contain;
    background: #ffffff;
    border-radius: 6pt;
    padding: 3pt;
    flex-shrink: 0;
  }}
  .hero-kicker {{
    font-size: 7pt;
    letter-spacing: 0.8pt;
    text-transform: uppercase;
    color: #bae6fd;
    font-weight: 700;
    margin-bottom: 2pt;
  }}
  .hero-title {{
    font-size: 13pt;
    font-weight: 700;
    line-height: 1.22;
    margin: 0;
    color: #ffffff;
    text-transform: uppercase;
  }}
  .hero-badge {{
    background: rgba(16, 185, 129, 0.22);
    border: 0.8pt solid #6ee7b7;
    color: #ecfdf5;
    border-radius: 5pt;
    padding: 5pt 8pt;
    text-align: right;
    font-size: 7.4pt;
    line-height: 1.35;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .hero-badge strong {{
    font-size: 8.6pt;
    color: #ffffff;
  }}

  h2 {{
    font-size: 10.6pt;
    font-weight: 700;
    color: #0369a1;
    border-bottom: 1.4pt solid #0284c7;
    padding-bottom: 2.5pt;
    margin: 10pt 0 5pt 0;
    break-after: avoid;
    page-break-after: avoid;
  }}
  h3 {{
    font-size: 9.2pt;
    font-weight: 700;
    color: #0f172a;
    margin: 6.5pt 0 3.5pt 0;
    padding-left: 6pt;
    border-left: 2.5pt solid #0ea5e9;
    break-after: avoid;
    page-break-after: avoid;
  }}
  p {{
    margin: 2.5pt 0 4.5pt 0;
  }}
  hr {{
    border: none;
    border-top: 0.6pt solid #e2e8f0;
    margin: 8pt 0;
  }}
  a {{
    color: #0369a1;
    text-decoration: none;
  }}
  code {{
    font-family: "DejaVu Sans Mono", monospace;
    font-size: 7.5pt;
    background: #f1f5f9;
    color: #0f172a;
    padding: 0.6pt 2.5pt;
    border-radius: 2pt;
  }}
  pre {{
    font-family: "DejaVu Sans Mono", monospace;
    font-size: 7.2pt;
    line-height: 1.35;
    background: #f8fafc;
    border: 0.6pt solid #cbd5e1;
    border-left: 2.5pt solid #0284c7;
    border-radius: 3pt;
    padding: 5pt 7pt;
    margin: 4pt 0 6pt 0;
    white-space: pre-wrap;
    word-break: break-all;
    break-inside: avoid;
  }}
  pre code {{
    background: transparent;
    padding: 0;
    font-size: inherit;
  }}

  .callout {{
    background: #f0f9ff;
    border: 0.6pt solid #bae6fd;
    border-left: 3pt solid #0284c7;
    border-radius: 4pt;
    padding: 5.5pt 8pt;
    margin: 5pt 0 7pt 0;
    font-size: 7.9pt;
    line-height: 1.4;
    break-inside: avoid;
  }}
  .meta-callout {{
    background: #f8fafc;
    border: 0.7pt solid #cbd5e1;
    border-left: 3pt solid #10b981;
  }}

  ul, ol {{
    margin: 2.5pt 0 5pt 0;
    padding-left: 15pt;
  }}
  li {{
    margin-bottom: 2pt;
  }}
  li > ul {{
    margin-top: 2pt;
    margin-bottom: 2pt;
  }}

  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 3.5pt 0 6pt 0;
    table-layout: auto;
  }}
  thead {{
    display: table-header-group;
  }}
  tr {{
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  th, td {{
    border: 0.5pt solid #cbd5e1;
    padding: 3pt 4pt;
    vertical-align: top;
    font-size: 7.7pt;
    line-height: 1.3;
    word-wrap: break-word;
  }}
  th {{
    background: #e0f2fe;
    color: #0c4a6e;
    font-weight: 700;
    font-size: 7.5pt;
    border-bottom: 1pt solid #0284c7;
  }}
  tbody tr:nth-child(even) {{
    background: #f8fafc;
  }}

  table.dense-table th,
  table.dense-table td {{
    font-size: 7.1pt;
    padding: 3pt 3.5pt;
    line-height: 1.26;
  }}
  table.wide-table th,
  table.wide-table td {{
    font-size: 6.7pt;
    padding: 2.8pt 2.8pt;
    line-height: 1.22;
  }}
  table.wide-table td:first-child {{
    white-space: nowrap;
  }}

  .align-left {{ text-align: left; }}
  .align-center {{ text-align: center; }}
  .align-right {{ text-align: right; }}
  .num-col {{
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }}
  td.num-col strong {{
    color: #065f46;
  }}
</style>
</head>
<body>
  <div class="hero-banner">
    <div class="hero-left">
      {logo_html}
      <div>
        <div class="hero-kicker">CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT · HỆ SINH THÁI BILLIARD LIVE</div>
        <h1 class="hero-title">{html.escape(meta['title'])}</h1>
      </div>
    </div>
    <div class="hero-badge">
      <div>Mã: <strong>{html.escape(meta['doc_code'])}</strong></div>
      <div>Phiên bản: <strong>{html.escape(meta['version'])}</strong></div>
      <div>Cập nhật: {html.escape(meta['updated_at'])}</div>
    </div>
  </div>
  {body_html}
</body>
</html>
"""


def main() -> None:
    md_text = MD_PATH.read_text(encoding="utf-8")
    html_str = build_html(md_text)
    HTML(string=html_str, base_url=str(HERE)).write_pdf(str(PDF_PATH))
    pages = len(PdfReader(str(PDF_PATH)).pages)
    size_kb = PDF_PATH.stat().st_size / 1024.0
    print(f"Generated: {PDF_PATH} ({size_kb:.1f} KB, {pages} pages)")


if __name__ == "__main__":
    main()
