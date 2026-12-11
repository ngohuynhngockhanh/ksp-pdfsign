#!/usr/bin/env python3
"""Helper CLI for logging into Thue dien tu (thuedientu.gdt.gov.vn), extracting
session cookies (JSESSIONID + WAF TS*), and persisting them encrypted into ksp-pdfsign.

Security & compliance invariants:
- NEVER prints passwords or raw session cookies in normal status/login output.
- Stores encrypted secrets/cookies in ksp-pdfsign AppSetting (Fernet via app.crypto)
  and local ~/.config/inut-tax/.env at 0600 (never in Git).
- Caps CAPTCHA retries and stops immediately on credential errors to prevent lockout.
"""

from __future__ import annotations

import argparse
import base64
import http.cookiejar
import io
import json
import os
import re
import secrets
import sqlite3
import ssl
import stat
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_KSP_ROOT = Path("/home/ksp/ksp-pdfsign")
DEFAULT_ENV_FILE = Path("/home/ksp/.config/inut-tax/.env")
DEFAULT_USERNAME = "4401053694-QL"
DEFAULT_LOGIN_TYPE = "01"  # 01 = Nguoi nop thue, 02 = Dai ly thue
DEFAULT_SSH_HOST = "windows-dev"
DEFAULT_SSH_CONFIG = "/home/ksp/.ssh/config"
DEFAULT_SSH_KEY = "/home/ksp/.ssh/id_ed25519"
DEFAULT_CDP_PORT = 9228
DEFAULT_WIN_NODE = r"C:\ProgramData\n-storage-toolchains\node-v24.18.1-win-x64\node.exe"
DEFAULT_WIN_PROFILE = r"C:\Users\KSP\AppData\Local\Google\Chrome\DKSD_HaiQuan_Profile"
DEFAULT_WIN_USER = r"DESKTOP-O3VN908\KSP"
DEFAULT_REMOTE_TMP = r"C:\ksp"
DEFAULT_VENV_PYTHON = DEFAULT_KSP_ROOT / "backend" / ".venv" / "bin" / "python3"
THUEDIENTU_BASE = "https://thuedientu.gdt.gov.vn"
THUEDIENTU_REQUEST = f"{THUEDIENTU_BASE}/etaxnnt/Request"
THUEDIENTU_CAPTCHA = f"{THUEDIENTU_BASE}/etaxnnt/servlet/ImageServlet"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

DB_KEYS = {
    "username": "thuedientu_username",
    "password_enc": "thuedientu_password_enc",
    "cookies": "thuedientu_cookies",
    "cookies_json": "thuedientu_cookies_json",
    "dse_session_id": "thuedientu_dse_session_id",
    "updated_at": "thuedientu_cookies_updated_at",
}

ENV_TEMPLATE = """# Cau hinh dang nhap Cong Thue dien tu & DVC Thue (KHONG commit Git, quyen 0600)
THUEDIENTU_USERNAME=4401053694-QL
THUEDIENTU_PASSWORD=
DVC_THUE_USERNAME=4401053694-QL
DVC_THUE_PASSWORD=

TAX_SSH_HOST=windows-dev
TAX_SSH_CONFIG=/home/ksp/.ssh/config
TAX_SSH_KEY=/home/ksp/.ssh/id_ed25519
TAX_CDP_PORT=9228
"""

CREDENTIAL_ERROR_RE = re.compile(
    r"(mật khẩu|mat khau|tên đăng nhập|ten dang nhap|tài khoản.*khóa|tài khoản không tồn tại|bị khóa|không chính xác.*mật khẩu|không đúng)",
    re.IGNORECASE,
)


def maybe_reexec_venv() -> None:
    if os.environ.get("TAX_NO_VENV_REEXEC") == "1":
        return
    try:
        import ddddocr  # noqa: F401
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: F401
        from PIL import Image  # noqa: F401
        from sqlalchemy import select  # noqa: F401
        return
    except ImportError:
        pass
    candidates = [
        Path(__file__).resolve().parents[4] / "backend" / ".venv" / "bin" / "python3",
        DEFAULT_VENV_PYTHON,
    ]
    cur_exe = os.path.abspath(sys.executable)
    for cand in candidates:
        cand_abs = os.path.abspath(cand)
        if cand.is_file() and cur_exe != cand_abs:
            os.execv(cand_abs, [cand_abs, *sys.argv])


def load_env_file(path: Path) -> tuple[dict[str, str], list[str]]:
    values: dict[str, str] = {}
    warnings: list[str] = []
    if not path.exists():
        return values, warnings
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        warnings.append(f"Quyen file {path} dang la {oct(mode)}; nen chay: chmod 600 {path}")
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
            v = v[1:-1]
        values[k] = v
    return values, warnings


def upsert_env_key(path: Path, key: str, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    if not path.exists():
        path.write_text(ENV_TEMPLATE, encoding="utf-8")
    lines = path.read_text(encoding="utf-8").splitlines()
    out: list[str] = []
    updated = False
    for line in lines:
        if line.strip().startswith(f"{key}="):
            out.append(f"{key}={value}")
            updated = True
        else:
            out.append(line)
    if not updated:
        out.append(f"{key}={value}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def cfg(env_map: dict[str, str], key: str, default: str) -> str:
    return os.environ.get(key) or env_map.get(key) or default


def ksp_backend_path(ksp_root: Path) -> Path:
    return ksp_root / "backend"


def _import_ksp_backend(ksp_root: Path):
    backend_dir = str(ksp_backend_path(ksp_root))
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    os.environ.setdefault("DATA_DIR", str(ksp_root / "backend" / "data"))
    from app import crypto  # type: ignore
    from app.db import AppSetting, get_session  # type: ignore

    return crypto, AppSetting, get_session


def save_to_ksp_db(
    ksp_root: Path,
    username: str,
    password: str,
    cookies_list: list[dict[str, Any]],
    dse_session_id: str,
) -> dict[str, Any]:
    crypto, AppSetting, get_session = _import_ksp_backend(ksp_root)
    cookie_header = "; ".join(f"{c['name']}={c['value']}" for c in cookies_list if c.get("name"))
    now_iso = datetime.now(timezone.utc).isoformat()

    def _upsert(db, k: str, v: str) -> None:
        row = db.get(AppSetting, k)
        if row is None:
            db.add(AppSetting(key=k, value=v))
        else:
            row.value = v
            row.updated_at = datetime.now(timezone.utc)

    for db in get_session():
        _upsert(db, DB_KEYS["username"], username)
        if password:
            _upsert(db, DB_KEYS["password_enc"], crypto.encrypt(password))
        _upsert(db, DB_KEYS["cookies"], crypto.encrypt(cookie_header))
        _upsert(db, DB_KEYS["cookies_json"], crypto.encrypt(json.dumps(cookies_list, ensure_ascii=False)))
        _upsert(db, DB_KEYS["dse_session_id"], crypto.encrypt(dse_session_id))
        _upsert(db, DB_KEYS["updated_at"], now_iso)
        db.commit()
    return {
        "saved_to_ksp_db": True,
        "db_path": str(ksp_root / "backend" / "data" / "ksp.db"),
        "app_settings_keys": list(DB_KEYS.values()),
        "updated_at": now_iso,
    }


def read_from_ksp_db(ksp_root: Path) -> dict[str, Any]:
    crypto, AppSetting, get_session = _import_ksp_backend(ksp_root)
    out: dict[str, Any] = {}
    for db in get_session():
        for alias, db_key in DB_KEYS.items():
            row = db.get(AppSetting, db_key)
            raw = row.value if row and row.value else ""
            if alias in ("password_enc", "cookies", "cookies_json", "dse_session_id"):
                out[alias] = crypto.decrypt(raw) if raw else ""
            else:
                out[alias] = raw
    if out.get("cookies_json"):
        try:
            out["cookies_list"] = json.loads(out["cookies_json"])
        except Exception:
            out["cookies_list"] = []
    else:
        out["cookies_list"] = []
    return out


def ssh_base_args(env_map: dict[str, str], is_scp: bool = False) -> list[str]:
    cmd = ["scp" if is_scp else "ssh"]
    ssh_cfg = cfg(env_map, "TAX_SSH_CONFIG", DEFAULT_SSH_CONFIG)
    ssh_key = cfg(env_map, "TAX_SSH_KEY", DEFAULT_SSH_KEY)
    if Path(ssh_cfg).is_file():
        cmd += ["-F", ssh_cfg]
    if Path(ssh_key).is_file():
        cmd += ["-i", ssh_key]
    cmd += ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=accept-new", "-q"]
    return cmd


def run_cmd(args: list[str], timeout: int = 45) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)


def sync_password_from_chrome(
    env_path: Path,
    env_map: dict[str, str],
    ksp_root: Path,
    target_username: str,
) -> dict[str, Any]:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    win_profile = cfg(env_map, "TAX_WIN_PROFILE", DEFAULT_WIN_PROFILE)
    win_user = cfg(env_map, "TAX_WIN_USER", DEFAULT_WIN_USER)
    host = cfg(env_map, "TAX_SSH_HOST", DEFAULT_SSH_HOST)
    tag = secrets.token_hex(6)
    tmp_dir = f"{DEFAULT_REMOTE_TMP}\\tax_sync_{tag}"
    remote_db = f"{tmp_dir}\\login_data.db"
    remote_mk = f"{tmp_dir}\\mk.txt"
    remote_task = f"Sync_Tax_PW_{tag}"

    inner_ps = (
        "$ErrorActionPreference = 'Stop'\n"
        "Add-Type -AssemblyName System.Security\n"
        f"$ls = Get-Content '{win_profile}\\Local State' -Raw | ConvertFrom-Json\n"
        "$encKey = [Convert]::FromBase64String($ls.os_crypt.encrypted_key)\n"
        "$dpapiBlob = $encKey[5..($encKey.Length - 1)]\n"
        "$masterKey = [System.Security.Cryptography.ProtectedData]::Unprotect("
        "$dpapiBlob, $null, [System.Security.Cryptography.DataProtectionScope]::CurrentUser)\n"
        f"  [System.IO.File]::WriteAllText('{remote_mk}', [Convert]::ToBase64String($masterKey))\n"
    )
    inner_b64 = base64.b64encode(inner_ps.encode("utf-16le")).decode("ascii")
    outer_ps = f"""
New-Item -ItemType Directory -Force -Path '{tmp_dir}' | Out-Null
Copy-Item '{win_profile}\\Default\\Login Data' '{remote_db}' -Force
$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -EncodedCommand {inner_b64}'
$p = New-ScheduledTaskPrincipal -UserId '{win_user}' -LogonType Interactive -RunLevel Highest
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName '{remote_task}' -Action $a -Principal $p -Settings $s -Force | Out-Null
try {{
  Start-ScheduledTask -TaskName '{remote_task}'
  for ($i = 0; $i -lt 25; $i++) {{
    if (Test-Path '{remote_mk}') {{ break }}
    Start-Sleep -Milliseconds 300
  }}
}} finally {{
  Unregister-ScheduledTask -TaskName '{remote_task}' -Confirm:$false -ErrorAction SilentlyContinue
}}
if (Test-Path '{remote_mk}') {{
  Write-Output ('__MK_B64__' + (Get-Content '{remote_mk}' -Raw).Trim())
}} else {{
  throw 'Khong lay duoc master key DPAPI tu Chrome profile'
}}
"""
    enc_outer = base64.b64encode(outer_ps.encode("utf-16le")).decode("ascii")
    try:
        r = run_cmd(ssh_base_args(env_map) + [host, f"powershell -NoProfile -EncodedCommand {enc_outer}"], timeout=45)
        mk_b64 = ""
        for line in r.stdout.splitlines():
            if "__MK_B64__" in line:
                mk_b64 = line.split("__MK_B64__", 1)[1].strip()
        if not mk_b64:
            raise RuntimeError(f"Khong doc duoc DPAPI master key: {r.stderr.strip() or r.stdout[:300]}")
        master_key = base64.b64decode(mk_b64)

        with tempfile.TemporaryDirectory() as td:
            local_db = Path(td) / "login_data.db"
            scp_target = f"{host}:{remote_db.replace(chr(92), '/')}"
            dl = run_cmd(ssh_base_args(env_map, is_scp=True) + [scp_target, str(local_db)], timeout=20)
            if dl.returncode != 0:
                raise RuntimeError(f"SCP Login Data that bai: {dl.stderr.strip()}")
            conn = sqlite3.connect(str(local_db))
            try:
                rows = conn.execute(
                    "SELECT origin_url, username_value, password_value FROM logins "
                    "WHERE origin_url LIKE '%gdt.gov.vn%'"
                ).fetchall()
            finally:
                conn.close()

        matched_pw = ""
        for _url, user, blob in rows:
            if not blob or not (blob.startswith(b"v10") or blob.startswith(b"v11")):
                continue
            pw = AESGCM(master_key).decrypt(blob[3:15], blob[15:], None).decode("utf-8")
            if user.lower() == target_username.lower() and pw:
                matched_pw = pw
                break
        if not matched_pw:
            raise RuntimeError(f"Khong tim thay mat khau v10 cho '{target_username}' trong {win_profile}")

        upsert_env_key(env_path, "THUEDIENTU_USERNAME", target_username)
        upsert_env_key(env_path, "THUEDIENTU_PASSWORD", matched_pw)
        env_map["THUEDIENTU_USERNAME"] = target_username
        env_map["THUEDIENTU_PASSWORD"] = matched_pw

        crypto, AppSetting, get_session = _import_ksp_backend(ksp_root)
        for db in get_session():
            for k, val in (
                (DB_KEYS["username"], target_username),
                (DB_KEYS["password_enc"], crypto.encrypt(matched_pw)),
            ):
                row = db.get(AppSetting, k)
                if row is None:
                    db.add(AppSetting(key=k, value=val))
                else:
                    row.value = val
                    row.updated_at = datetime.now(timezone.utc)
            db.commit()

        return {
            "ok": True,
            "synced": True,
            "env_file": str(env_path),
            "username": target_username,
            "password_length": len(matched_pw),
        }
    finally:
        cleanup = f'if exist "{tmp_dir}" rmdir /s /q "{tmp_dir}" >nul 2>&1'
        run_cmd(ssh_base_args(env_map) + [host, cleanup], timeout=10)


def _ssl_ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _build_opener(cookies_list: list[dict[str, Any]] | None = None):
    cj = http.cookiejar.CookieJar()
    if cookies_list:
        for item in cookies_list:
            name = item.get("name")
            val = item.get("value")
            if not name:
                continue
            c = http.cookiejar.Cookie(
                version=0,
                name=name,
                value=str(val or ""),
                port=None,
                port_specified=False,
                domain=item.get("domain") or "thuedientu.gdt.gov.vn",
                domain_specified=True,
                domain_initial_dot=str(item.get("domain") or "").startswith("."),
                path=item.get("path") or "/",
                path_specified=True,
                secure=bool(item.get("secure", True)),
                expires=int(item["expires"]) if item.get("expires") and item["expires"] > 0 else None,
                discard=not bool(item.get("expires") and item["expires"] > 0),
                comment=None,
                comment_url=None,
                rest={"HttpOnly": None} if item.get("httpOnly") else {},
                rfc2109=False,
            )
            cj.set_cookie(c)
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=_ssl_ctx()),
        urllib.request.HTTPCookieProcessor(cj),
    )
    opener.addheaders = [("User-Agent", UA)]
    return opener, cj


def _cj_to_list(cj: http.cookiejar.CookieJar) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for c in cj:
        items.append(
            {
                "name": c.name,
                "value": c.value,
                "domain": c.domain,
                "path": c.path,
                "secure": bool(c.secure),
                "httpOnly": "HttpOnly" in (c._rest or {}),
                "expires": int(c.expires) if c.expires else -1,
            }
        )
    return items


def _extract_hidden_form(html: str, form_id: str) -> dict[str, str]:
    m = re.search(rf"<form[^>]+id=['\"]{re.escape(form_id)}['\"][^>]*>(.*?)</form>", html, re.S | re.I)
    if not m:
        return {}
    return dict(re.findall(r'<input[^>]+name="([^"]+)"[^>]+value="([^"]*)"', m.group(1)))


SESSION_EXPIRED_RE = re.compile(
    r"(phiên giao dịch (đã )?hết hạn|phien giao dich (da )?het han|vui lòng đăng nhập lại|vui long dang nhap lai)",
    re.IGNORECASE,
)


def _extract_home_summary(html: str) -> dict[str, Any]:
    plain = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", html, flags=re.S | re.I)
    plain = re.sub(r"\s+", " ", plain).strip()
    mst_match = re.search(r"Mã số thuế:\s*([0-9\-]+)", plain)
    sid_match = re.search(r"dse_sessionId=([A-Za-z0-9\-_]+)", html)
    has_login_form = "id='loginForm'" in html or 'id="loginForm"' in html
    is_expired = bool(SESSION_EXPIRED_RE.search(plain))
    has_auth_marker = ("corpUserLogoutProc" in html) or (
        ("corpHomePageProc" in html or "corpQueryOperationLogProc" in html) and bool(mst_match)
    )
    is_auth = has_auth_marker and not has_login_form and not is_expired
    reason = ""
    if not is_auth:
        if is_expired:
            reason = "session_expired"
        elif has_login_form:
            reason = "login_required"
        else:
            reason = "unauthenticated"
    return {
        "authenticated": bool(is_auth),
        "mst": mst_match.group(1) if mst_match else "",
        "dse_session_id": "" if is_expired else (sid_match.group(1) if sid_match else ""),
        "reason": reason,
    }

def verify_saved_session(cookies_list: list[dict[str, Any]], dse_session_id: str) -> dict[str, Any]:
    if not cookies_list or not dse_session_id:
        return {"authenticated": False, "reason": "no_saved_cookie_or_session"}
    opener, cj = _build_opener(cookies_list)
    url = (
        f"{THUEDIENTU_REQUEST}?&dse_sessionId={urllib.parse.quote(dse_session_id)}"
        "&dse_applicationId=-1&dse_pageId=1&dse_operationName=corporateHomeProc"
        "&dse_errorPage=error_page.jsp&dse_processorState=initial&dse_nextEventName=start"
    )
    try:
        html = opener.open(url, timeout=15).read().decode("utf-8", errors="ignore")
    except Exception as exc:
        return {"authenticated": False, "reason": f"request_error: {exc}"}
    summary = _extract_home_summary(html)
    summary["cookies_list"] = _cj_to_list(cj)
    if not summary["dse_session_id"]:
        summary["dse_session_id"] = dse_session_id
    return summary


def solve_captcha_5char(img_bytes: bytes, ocr_beta, ocr_def) -> str:
    from PIL import Image

    im = Image.open(io.BytesIO(img_bytes)).convert("L")
    up = im.resize((im.width * 3, im.height * 3), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    up.save(buf, format="PNG")
    up_bytes = buf.getvalue()

    for model, payload in (
        (ocr_beta, img_bytes),
        (ocr_beta, up_bytes),
        (ocr_def, img_bytes),
        (ocr_def, up_bytes),
    ):
        txt = re.sub(r"[^A-Za-z0-9]", "", model.classification(payload) or "")
        if len(txt) == 5:
            return txt
    return ""


def login_thuedientu_http(
    username: str,
    password: str,
    login_type: str = DEFAULT_LOGIN_TYPE,
    max_attempts: int = 6,
) -> dict[str, Any]:
    import ddddocr

    opener, cj = _build_opener()
    h1 = opener.open(THUEDIENTU_REQUEST, timeout=20).read().decode("utf-8", errors="ignore")
    m = re.search(r"window\.location\.href\s*=\s*'([^']+)'", h1)
    if not m:
        raise RuntimeError("Khong nhan duoc duong dan EstablishSession tu thuedientu.gdt.gov.vn")
    h2 = opener.open(f"{THUEDIENTU_BASE}{m.group(1)}", timeout=20).read().decode("utf-8", errors="ignore")
    f2 = _extract_hidden_form(h2, "mainForm")
    h3 = opener.open(THUEDIENTU_REQUEST, data=urllib.parse.urlencode(f2).encode(), timeout=20).read().decode("utf-8", errors="ignore")
    f3 = _extract_hidden_form(h3, "nextEventForm")
    f3["dse_nextEventName"] = "menuFrameProc"
    h4 = opener.open(THUEDIENTU_REQUEST, data=urllib.parse.urlencode(f3).encode(), timeout=20).read().decode("utf-8", errors="ignore")
    f4 = _extract_hidden_form(h4, "goProcForm")
    f4["dse_operationName"] = "corpIndexProc"
    f4["dse_nextEventName"] = "login"
    cur_html = opener.open(THUEDIENTU_REQUEST, data=urllib.parse.urlencode(f4).encode(), timeout=20).read().decode("utf-8", errors="ignore")

    if "id='loginForm'" not in cur_html and 'id="loginForm"' not in cur_html:
        raise RuntimeError("Khong mo duoc form dang nhap thuedientu.gdt.gov.vn")

    ocr_beta = ddddocr.DdddOcr(show_ad=False, beta=True)
    ocr_def = ddddocr.DdddOcr(show_ad=False)

    submit_attempts = 0
    ocr_refreshes = 0
    last_error = ""

    while submit_attempts < max_attempts:
        cap_bytes = opener.open(f"{THUEDIENTU_CAPTCHA}?d={int(time.time() * 1000)}", timeout=15).read()
        code = solve_captcha_5char(cap_bytes, ocr_beta, ocr_def)
        if len(code) != 5:
            ocr_refreshes += 1
            if ocr_refreshes > 6:
                raise RuntimeError("OCR khong doc duoc ma Captcha 5 ky tu sau 6 lan lam moi.")
            continue

        submit_attempts += 1
        lf = _extract_hidden_form(cur_html, "loginForm")
        lf["_userName"] = username
        lf["_password"] = password
        lf["login_type"] = login_type
        lf["_verifyCode"] = code
        cur_html = opener.open(
            THUEDIENTU_REQUEST,
            data=urllib.parse.urlencode(lf).encode(),
            timeout=20,
        ).read().decode("utf-8", errors="ignore")

        if "id='loginForm'" not in cur_html and 'id="loginForm"' not in cur_html:
            gp = _extract_hidden_form(cur_html, "goProcForm")
            if gp:
                gp["dse_operationName"] = "corporateHomeProc"
                gp["dse_nextEventName"] = "start"
                home_html = opener.open(
                    THUEDIENTU_REQUEST,
                    data=urllib.parse.urlencode(gp).encode(),
                    timeout=20,
                ).read().decode("utf-8", errors="ignore")
            else:
                home_html = cur_html

            summary = _extract_home_summary(home_html)
            if not summary["authenticated"]:
                raise RuntimeError("Da qua form dang nhap nhung khong xac nhan duoc phien corporateHomeProc.")
            return {
                "ok": True,
                "authenticated": True,
                "username": username,
                "mst": summary["mst"],
                "dse_session_id": summary["dse_session_id"],
                "cookies_list": _cj_to_list(cj),
                "attempts_used": submit_attempts,
                "ocr_refreshes": ocr_refreshes,
            }

        if "Mã xác thực không chính xác" in cur_html:
            last_error = "Mã xác thực không chính xác"
            continue

        err_match = re.search(r'<span[^>]*style="color:\s*#fcdf00[^"]*"[^>]*>(.*?)</span>', cur_html, re.S | re.I)
        err_text = re.sub(r"<[^>]+>", " ", err_match.group(1)).strip() if err_match else ""
        if not err_text:
            m2 = CREDENTIAL_ERROR_RE.search(re.sub(r"<script.*?</script>|<[^>]+>", " ", cur_html, flags=re.S | re.I))
            err_text = m2.group(0) if m2 else "Dang nhap that bai"
        last_error = err_text
        if CREDENTIAL_ERROR_RE.search(last_error) and "Mã xác thực" not in last_error:
            raise RuntimeError(f"CREDENTIAL_ERROR: {last_error}")

    raise RuntimeError(f"Vuot qua {max_attempts} lan thu Captcha ({last_error or 'khong xac dinh'}).")


def inject_cookies_to_chrome(
    env_map: dict[str, str],
    cookies_list: list[dict[str, Any]],
    dse_session_id: str,
) -> dict[str, Any]:
    cdp_port = int(cfg(env_map, "TAX_CDP_PORT", str(DEFAULT_CDP_PORT)))
    host = cfg(env_map, "TAX_SSH_HOST", DEFAULT_SSH_HOST)
    win_node = cfg(env_map, "TAX_WIN_NODE", DEFAULT_WIN_NODE)
    target_url = (
        f"{THUEDIENTU_REQUEST}?&dse_sessionId={urllib.parse.quote(dse_session_id)}"
        "&dse_applicationId=-1&dse_pageId=1&dse_operationName=corporateHomeProc"
        "&dse_errorPage=error_page.jsp&dse_processorState=initial&dse_nextEventName=start"
    )
    js = r"""
const fs = require('fs');
const cfgPath = process.argv[2];
const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
try { fs.unlinkSync(cfgPath); } catch {}
const sleep = ms => new Promise(r => setTimeout(r, ms));
class CDP {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 0;
    this.pending = new Map();
    this.ready = new Promise((res, rej) => {
      this.ws.addEventListener('open', res, { once: true });
      this.ws.addEventListener('error', e => rej(new Error(e.message || 'WS failed')), { once: true });
    });
    this.ws.addEventListener('message', ev => {
      const m = JSON.parse(ev.data);
      if (m.id && this.pending.has(m.id)) {
        const { res, rej } = this.pending.get(m.id);
        this.pending.delete(m.id);
        m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
      }
    });
  }
  async send(method, params = {}) {
    await this.ready;
    const id = ++this.id;
    return new Promise((res, rej) => {
      const t = setTimeout(() => { if (this.pending.has(id)) { this.pending.delete(id); rej(new Error('CDP timeout: ' + method)); } }, 15000);
      this.pending.set(id, { res: v => { clearTimeout(t); res(v); }, rej: e => { clearTimeout(t); rej(e); } });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() { try { this.ws.close(); } catch {} }
}
(async () => {
  const ver = await (await fetch(`http://127.0.0.1:${cfg.cdp_port}/json/version`)).json();
  const bcdp = new CDP(ver.webSocketDebuggerUrl);
  try {
    const pages = (await (await fetch(`http://127.0.0.1:${cfg.cdp_port}/json/list`)).json()).filter(t => t.type === 'page');
    let tab = pages.find(t => (t.url || '').includes('thuedientu.gdt.gov.vn'));
    if (!tab) {
      const created = await bcdp.send('Target.createTarget', { url: 'about:blank' });
      await sleep(500);
      const refreshed = (await (await fetch(`http://127.0.0.1:${cfg.cdp_port}/json/list`)).json()).filter(t => t.type === 'page');
      tab = refreshed.find(t => t.id === created.targetId);
    }
    const cdp = new CDP(tab.webSocketDebuggerUrl);
    try {
      await cdp.send('Network.enable');
      await cdp.send('Page.enable');
      await cdp.send('Network.setCookies', {
        cookies: cfg.cookies.map(c => ({
          name: c.name,
          value: c.value,
          domain: c.domain,
          path: c.path || '/',
          secure: Boolean(c.secure),
          httpOnly: Boolean(c.httpOnly),
          url: 'https://thuedientu.gdt.gov.vn/'
        }))
      });
      await cdp.send('Page.navigate', { url: cfg.target_url });
      await bcdp.send('Target.activateTarget', { targetId: tab.id });
      await sleep(2000);
      console.log('__TAX_JSON__' + JSON.stringify({ ok: true, tab_id: tab.id }));
    } finally {
      cdp.close();
    }
  } finally {
    bcdp.close();
  }
})().catch(e => { console.log('__TAX_JSON__' + JSON.stringify({ ok: false, error: e.message })); process.exitCode = 1; });
"""
    tag = secrets.token_hex(6)
    remote_js = f"{DEFAULT_REMOTE_TMP}\\tax_etax_{tag}.cjs"
    remote_cfg = f"{DEFAULT_REMOTE_TMP}\\tax_etax_{tag}.json"
    remote_out = f"{DEFAULT_REMOTE_TMP}\\tax_etax_{tag}.out"
    with tempfile.NamedTemporaryFile("w", suffix=".cjs", delete=False, encoding="utf-8") as tf_js:
        tf_js.write(js)
        local_js = Path(tf_js.name)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf_cfg:
        json.dump({"cdp_port": cdp_port, "cookies": cookies_list, "target_url": target_url}, tf_cfg)
        local_cfg = Path(tf_cfg.name)
    os.chmod(local_js, 0o600)
    os.chmod(local_cfg, 0o600)
    try:
        for lp, rp in ((local_js, remote_js), (local_cfg, remote_cfg)):
            up = run_cmd(ssh_base_args(env_map, is_scp=True) + [str(lp), f"{host}:{rp.replace(chr(92), '/')}"], timeout=20)
            if up.returncode != 0:
                raise RuntimeError(f"SCP that bai: {up.stderr.strip()}")
        cmd = f'"{win_node}" "{remote_js}" "{remote_cfg}" > "{remote_out}" 2>&1 & type "{remote_out}" & del /f /q "{remote_js}" "{remote_cfg}" "{remote_out}" >nul 2>&1'
        res = run_cmd(ssh_base_args(env_map) + [host, cmd], timeout=35)
        idx = res.stdout.rfind("__TAX_JSON__")
        if idx == -1:
            raise RuntimeError(f"Khong mo duoc tab Chrome thuedientu: {res.stdout[:300] or res.stderr[:200]}")
        return json.loads(res.stdout[idx + len("__TAX_JSON__") :].strip())
    finally:
        local_js.unlink(missing_ok=True)
        local_cfg.unlink(missing_ok=True)
        run_cmd(ssh_base_args(env_map) + [host, f'del /f /q "{remote_js}" "{remote_cfg}" "{remote_out}" >nul 2>&1'], timeout=10)


def cmd_init_config(args: argparse.Namespace) -> int:
    env_path = Path(args.env_file)
    env_path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(env_path.parent, 0o700)
    if env_path.exists() and not args.force:
        os.chmod(env_path, 0o600)
        print(json.dumps({"ok": True, "created": False, "path": str(env_path)}, ensure_ascii=False, indent=2))
        return 0
    env_path.write_text(ENV_TEMPLATE, encoding="utf-8")
    os.chmod(env_path, 0o600)
    print(json.dumps({"ok": True, "created": True, "path": str(env_path)}, ensure_ascii=False, indent=2))
    return 0


def cmd_status(args: argparse.Namespace, env_map: dict[str, str], warnings: list[str]) -> int:
    ksp_root = Path(args.ksp_root)
    saved = read_from_ksp_db(ksp_root)
    cookies_list = saved.get("cookies_list") or []
    sid = saved.get("dse_session_id") or ""
    live = verify_saved_session(cookies_list, sid) if cookies_list and sid else {"authenticated": False, "reason": "no_saved_cookie"}
    out = {
        "portal": THUEDIENTU_BASE,
        "username": saved.get("username") or cfg(env_map, "THUEDIENTU_USERNAME", DEFAULT_USERNAME),
        "password_configured": bool(cfg(env_map, "THUEDIENTU_PASSWORD", "") or saved.get("password_enc")),
        "saved_in_ksp_db": bool(cookies_list),
        "cookie_names": [c.get("name") for c in cookies_list if c.get("name")],
        "has_dse_session_id": bool(sid),
        "updated_at": saved.get("updated_at") or None,
        "live_session": {
            "authenticated": bool(live.get("authenticated")),
            "mst": live.get("mst") or "",
            "reason": live.get("reason") or "",
        },
        "env_file": str(args.env_file),
        "ksp_db": str(ksp_root / "backend" / "data" / "ksp.db"),
    }
    if warnings:
        out["warnings"] = warnings
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_login(args: argparse.Namespace, env_map: dict[str, str], warnings: list[str]) -> int:
    ksp_root = Path(args.ksp_root)
    env_path = Path(args.env_file)
    username = args.username or cfg(env_map, "THUEDIENTU_USERNAME", DEFAULT_USERNAME)

    if not args.force:
        saved = read_from_ksp_db(ksp_root)
        cookies_list = saved.get("cookies_list") or []
        sid = saved.get("dse_session_id") or ""
        if cookies_list and sid:
            live = verify_saved_session(cookies_list, sid)
            if live.get("authenticated"):
                fresh_cookies = live.get("cookies_list") or cookies_list
                fresh_sid = live.get("dse_session_id") or sid
                db_info = save_to_ksp_db(ksp_root, username, "", fresh_cookies, fresh_sid)
                browser_res = inject_cookies_to_chrome(env_map, fresh_cookies, fresh_sid) if args.browser else None
                out = {
                    "ok": True,
                    "status": "already_authenticated",
                    "portal": THUEDIENTU_BASE,
                    "username": username,
                    "mst": live.get("mst") or "",
                    "cookie_names": [c.get("name") for c in fresh_cookies if c.get("name")],
                    **db_info,
                }
                if browser_res is not None:
                    out["browser"] = browser_res
                if warnings:
                    out["warnings"] = warnings
                print(json.dumps(out, ensure_ascii=False, indent=2))
                return 0

    password = cfg(env_map, "THUEDIENTU_PASSWORD", "")
    if not password:
        saved = read_from_ksp_db(ksp_root)
        password = saved.get("password_enc") or ""
    password_synced = False
    if not password and not args.no_sync_password:
        sync_password_from_chrome(env_path, env_map, ksp_root, username)
        password = cfg(env_map, "THUEDIENTU_PASSWORD", "")
        password_synced = True
    if not password:
        raise RuntimeError(f"Chua co THUEDIENTU_PASSWORD trong {env_path} hoac ksp.db")

    res = login_thuedientu_http(
        username=username,
        password=password,
        login_type=args.login_type,
        max_attempts=max(1, int(args.max_attempts)),
    )
    cookies_list = res["cookies_list"]
    dse_sid = res["dse_session_id"]
    db_info = save_to_ksp_db(ksp_root, username, password, cookies_list, dse_sid)
    browser_res = inject_cookies_to_chrome(env_map, cookies_list, dse_sid) if args.browser else None

    out = {
        "ok": True,
        "status": "authenticated",
        "portal": THUEDIENTU_BASE,
        "username": username,
        "mst": res.get("mst") or "",
        "attempts_used": res["attempts_used"],
        "ocr_refreshes": res["ocr_refreshes"],
        "password_synced_from_chrome": password_synced,
        "cookie_names": [c.get("name") for c in cookies_list if c.get("name")],
        "has_dse_session_id": bool(dse_sid),
        **db_info,
    }
    if browser_res is not None:
        out["browser"] = browser_res
    if warnings:
        out["warnings"] = warnings
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_export_cookie(args: argparse.Namespace) -> int:
    ksp_root = Path(args.ksp_root)
    saved = read_from_ksp_db(ksp_root)
    cookies_list = saved.get("cookies_list") or []
    if not cookies_list:
        raise RuntimeError("Chua co cookie thuedientu nao duoc luu trong ksp.db; hay chay 'login' truoc.")

    if args.format == "header":
        payload = saved.get("cookies") or "; ".join(f"{c['name']}={c['value']}" for c in cookies_list)
    elif args.format == "json":
        payload = json.dumps(
            {
                "portal": THUEDIENTU_BASE,
                "username": saved.get("username") or "",
                "dse_session_id": saved.get("dse_session_id") or "",
                "updated_at": saved.get("updated_at") or "",
                "cookie_header": saved.get("cookies") or "",
                "cookies": cookies_list,
            },
            ensure_ascii=False,
            indent=2,
        )
    else:
        lines = ["# Netscape HTTP Cookie File"]
        for c in cookies_list:
            dom = c.get("domain") or "thuedientu.gdt.gov.vn"
            flag = "TRUE" if dom.startswith(".") else "FALSE"
            sec = "TRUE" if c.get("secure") else "FALSE"
            exp = str(c.get("expires") if c.get("expires") and c["expires"] > 0 else 0)
            lines.append(f"{dom}\t{flag}\t{c.get('path') or '/'}\t{sec}\t{exp}\t{c['name']}\t{c['value']}")
        payload = "\n".join(lines) + "\n"

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload + ("" if payload.endswith("\n") else "\n"), encoding="utf-8")
        os.chmod(out_path, 0o600)
        print(json.dumps({"ok": True, "written_to": str(out_path), "format": args.format, "cookie_count": len(cookies_list)}, ensure_ascii=False, indent=2))
        return 0

    if not args.raw:
        print(
            json.dumps(
                {
                    "ok": True,
                    "format": args.format,
                    "cookie_names": [c.get("name") for c in cookies_list if c.get("name")],
                    "updated_at": saved.get("updated_at") or "",
                    "note": "Truyen --out <file> (0600) hoac --raw de xuat gia tri cookie tho.",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    print(payload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Dang nhap Thue dien tu (thuedientu.gdt.gov.vn) lay cookie luu ma hoa vao ksp-pdfsign.")
    p.add_argument("--env-file", default=str(DEFAULT_ENV_FILE), help=f"Duong dan .env cuc bo (mac dinh: {DEFAULT_ENV_FILE})")
    p.add_argument("--ksp-root", default=str(DEFAULT_KSP_ROOT), help=f"Thu muc goc ksp-pdfsign (mac dinh: {DEFAULT_KSP_ROOT})")
    sub = p.add_subparsers(dest="command", required=True)

    s_init = sub.add_parser("init-config", help="Tao file .env mau quyen 0600")
    s_init.add_argument("--force", action="store_true")

    sub.add_parser("status", aliases=["check"], help="Kiem tra cookie thuedientu da luu trong ksp.db va xac minh song")

    s_sync = sub.add_parser("sync-password", help="Dong bo mat khau 4401053694-QL tu Chrome DKSD profile vao .env va ksp.db")
    s_sync.add_argument("--username", default="")

    s_login = sub.add_parser("login", help="Dang nhap thuedientu.gdt.gov.vn, giai Captcha va luu cookie vao ksp-pdfsign")
    s_login.add_argument("--username", default="")
    s_login.add_argument("--login-type", choices=["01", "02"], default=DEFAULT_LOGIN_TYPE)
    s_login.add_argument("--max-attempts", type=int, default=6)
    s_login.add_argument("--no-sync-password", action="store_true")
    s_login.add_argument("--browser", action="store_true", help="Nap them cookie va mo tab thuedientu tren Chrome windows-dev (9228)")
    s_login.add_argument("--force", action="store_true", help="Dang nhap lai du phien cu con song")

    s_exp = sub.add_parser("export-cookie", help="Doc va giai ma cookie thuedientu tu ksp.db")
    s_exp.add_argument("--format", choices=["header", "json", "netscape"], default="header")
    s_exp.add_argument("--out", default="", help="Ghi ra file quyen 0600 thay vi in ra terminal")
    s_exp.add_argument("--raw", action="store_true", help="In thang chuoi cookie/JSON ra stdout")
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    env_path = Path(args.env_file)

    if args.command == "init-config":
        return cmd_init_config(args)

    maybe_reexec_venv()
    env_map, warnings = load_env_file(env_path)
    try:
        if args.command in ("status", "check"):
            return cmd_status(args, env_map, warnings)
        if args.command == "sync-password":
            uname = args.username or cfg(env_map, "THUEDIENTU_USERNAME", DEFAULT_USERNAME)
            res = sync_password_from_chrome(env_path, env_map, Path(args.ksp_root), uname)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        if args.command == "login":
            return cmd_login(args, env_map, warnings)
        if args.command == "export-cookie":
            return cmd_export_cookie(args)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
