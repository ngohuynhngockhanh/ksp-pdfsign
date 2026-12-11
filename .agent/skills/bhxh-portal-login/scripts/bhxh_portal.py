#!/usr/bin/env python3
"""Helper CLI for logging into and checking BHXH Vietnam portal sessions.

Operates the interactive Chrome instance (CDP) and vss-declaration.exe signing helper
on the Windows signing host (DESKTOP-O3VN908 / windows-dev).

Security & compliance invariants:
- NEVER prints passwords, PINs, or raw JWT access tokens to stdout/stderr.
- NEVER passes secrets via command-line arguments (uses short-lived remote temp files
  removed unconditionally in a finally block).
- NEVER triggers digital signing or submits government filings without explicit user action.
- Solves portal image CAPTCHAs in-memory via local ddddocr with a strict retry cap and
  stops immediately on credential errors to prevent account lockout.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import secrets
import sqlite3
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

DEFAULT_ENV_FILE = Path("/home/ksp/.config/inut-bhxh/.env")
DEFAULT_SSH_HOST = "windows-dev"
DEFAULT_SSH_CONFIG = "/home/ksp/.ssh/config"
DEFAULT_SSH_KEY = "/home/ksp/.ssh/id_ed25519"
DEFAULT_CDP_PORT = 9228
DEFAULT_VSS_PORT = 61505
DEFAULT_ORG_USERNAME = "4401053694"
DEFAULT_TARGET_HASH = "/ke-khai/ke-khai-don-vi"
DEFAULT_WIN_NODE = r"C:\ProgramData\n-storage-toolchains\node-v24.18.1-win-x64\node.exe"
DEFAULT_WIN_CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
DEFAULT_WIN_PROFILE = r"C:\Users\KSP\AppData\Local\Google\Chrome\DKSD_HaiQuan_Profile"
DEFAULT_WIN_VSS_EXE = r"C:\Program Files (x86)\Vietnam Social Security\Vietnam Social Security Declaration\vss-declaration.exe"
DEFAULT_WIN_USER = r"DESKTOP-O3VN908\KSP"
DEFAULT_REMOTE_TMP = r"C:\ksp"
DEFAULT_VENV_PYTHON = Path("/home/ksp/ksp-pdfsign/backend/.venv/bin/python3")
BHXH_ORIGIN = "https://dichvucong.baohiemxahoi.gov.vn"
CREDENTIAL_ERROR_RE = re.compile(
    r"(mật khẩu|mat khau|password|không đúng thông tin|tài khoản.*khóa|tài khoản không tồn tại|bị khóa|unauthorized|invalid_grant|vượt quá)",
    re.IGNORECASE,
)
CAPTCHA_ERROR_RE = re.compile(
    r"(captcha|mã kiểm tra|ma kiem tra|mã xác nhận|ma xac nhan|invalid_captcha)",
    re.IGNORECASE,
)


def maybe_reexec_venv() -> None:
    if os.environ.get("BHXH_NO_VENV_REEXEC") == "1":
        return
    try:
        import ddddocr  # noqa: F401
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: F401
        from PIL import Image  # noqa: F401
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

def upsert_env_key(path: Path, key: str, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    if not path.exists():
        path.write_text(ENV_TEMPLATE, encoding="utf-8")
    lines = path.read_text(encoding="utf-8").splitlines()
    updated = False
    out: list[str] = []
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


ENV_TEMPLATE = """# Cau hinh dang nhap Cong DVC BHXH Viet Nam (KHONG commit len Git, giu quyen 0600)
BHXH_ORG_USERNAME=4401053694
BHXH_ORG_PASSWORD=
BHXH_PERSONAL_USERNAME=
BHXH_PERSONAL_PASSWORD=

# Tuy chon ket noi may Windows cam USB Token WIN-CA
BHXH_SSH_HOST=windows-dev
BHXH_SSH_CONFIG=/home/ksp/.ssh/config
BHXH_SSH_KEY=/home/ksp/.ssh/id_ed25519
BHXH_CDP_PORT=9228
BHXH_VSS_PORT=61505
"""


def load_env_file(path: Path) -> tuple[dict[str, str], list[str]]:
    values: dict[str, str] = {}
    warnings: list[str] = []
    if not path.exists():
        return values, warnings
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        warnings.append(
            f"Quyen file {path} dang la {oct(mode)}; nen chay: chmod 600 {path}"
        )
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        values[key] = val
    return values, warnings


def cfg(env_map: dict[str, str], key: str, default: str) -> str:
    return os.environ.get(key) or env_map.get(key) or default


def ssh_base_args(env_map: dict[str, str], is_scp: bool = False) -> list[str]:
    cmd = ["scp" if is_scp else "ssh"]
    ssh_cfg = cfg(env_map, "BHXH_SSH_CONFIG", DEFAULT_SSH_CONFIG)
    ssh_key = cfg(env_map, "BHXH_SSH_KEY", DEFAULT_SSH_KEY)
    if Path(ssh_cfg).is_file():
        cmd += ["-F", ssh_cfg]
    if Path(ssh_key).is_file():
        cmd += ["-i", ssh_key]
    cmd += [
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-q",
    ]
    return cmd


def run_cmd(args: list[str], timeout: int = 45) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def run_remote_ps(env_map: dict[str, str], script_body: str, timeout: int = 40) -> str:
    host = cfg(env_map, "BHXH_SSH_HOST", DEFAULT_SSH_HOST)
    tag = secrets.token_hex(8)
    remote_ps = f"{DEFAULT_REMOTE_TMP}\\bhxh_{tag}.ps1"
    remote_out = f"{DEFAULT_REMOTE_TMP}\\bhxh_{tag}.out"
    scp_target = f"{host}:{remote_ps.replace(chr(92), '/')}"

    with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False, encoding="utf-8") as tf:
        tf.write("[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n")
        tf.write("$ErrorActionPreference = 'Stop'\n")
        tf.write(script_body + "\n")
        local_ps = Path(tf.name)
    os.chmod(local_ps, 0o600)

    try:
        up = run_cmd(ssh_base_args(env_map, is_scp=True) + [str(local_ps), scp_target], timeout=20)
        if up.returncode != 0:
            raise RuntimeError(f"SCP PowerShell that bai ({up.returncode}): {up.stderr.strip()}")
        remote_cmd = (
            f'powershell -NoProfile -ExecutionPolicy Bypass -File "{remote_ps}" '
            f'> "{remote_out}" 2>&1 & '
            f'type "{remote_out}" & '
            f'del /f /q "{remote_ps}" "{remote_out}" >nul 2>&1'
        )
        res = run_cmd(ssh_base_args(env_map) + [host, remote_cmd], timeout=timeout)
        if res.returncode != 0 and not res.stdout.strip():
            raise RuntimeError(f"SSH PowerShell that bai ({res.returncode}): {res.stderr.strip()}")
        return res.stdout.strip()
    finally:
        local_ps.unlink(missing_ok=True)


def run_remote_node(
    env_map: dict[str, str],
    js_body: str,
    payload: dict[str, Any],
    timeout: int = 45,
) -> dict[str, Any]:
    host = cfg(env_map, "BHXH_SSH_HOST", DEFAULT_SSH_HOST)
    win_node = cfg(env_map, "BHXH_WIN_NODE", DEFAULT_WIN_NODE)
    tag = secrets.token_hex(8)
    remote_js = f"{DEFAULT_REMOTE_TMP}\\bhxh_{tag}.cjs"
    remote_cfg = f"{DEFAULT_REMOTE_TMP}\\bhxh_{tag}.json"
    remote_out = f"{DEFAULT_REMOTE_TMP}\\bhxh_{tag}.out"

    with tempfile.NamedTemporaryFile("w", suffix=".cjs", delete=False, encoding="utf-8") as tf_js:
        tf_js.write(js_body)
        local_js = Path(tf_js.name)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf_cfg:
        json.dump(payload, tf_cfg, ensure_ascii=False)
        local_cfg = Path(tf_cfg.name)
    os.chmod(local_js, 0o600)
    os.chmod(local_cfg, 0o600)

    uploaded = False
    try:
        for local_p, remote_p in ((local_js, remote_js), (local_cfg, remote_cfg)):
            scp_target = f"{host}:{remote_p.replace(chr(92), '/')}"
            up = run_cmd(ssh_base_args(env_map, is_scp=True) + [str(local_p), scp_target], timeout=20)
            if up.returncode != 0:
                raise RuntimeError(f"SCP that bai ({up.returncode}): {up.stderr.strip()}")
        uploaded = True
        remote_cmd = (
            f'"{win_node}" "{remote_js}" "{remote_cfg}" '
            f'> "{remote_out}" 2>&1 & '
            f'type "{remote_out}" & '
            f'del /f /q "{remote_js}" "{remote_cfg}" "{remote_out}" >nul 2>&1'
        )
        res = run_cmd(ssh_base_args(env_map) + [host, remote_cmd], timeout=timeout)
        raw = res.stdout.strip()
        marker = "__BHXH_JSON__"
        idx = raw.rfind(marker)
        if idx == -1:
            raise RuntimeError(f"Khong nhan duoc JSON tu Windows node helper: {raw[:600] or res.stderr[:400]}")
        return json.loads(raw[idx + len(marker) :].strip())
    finally:
        local_js.unlink(missing_ok=True)
        local_cfg.unlink(missing_ok=True)
        if uploaded:
            cleanup_cmd = f'del /f /q "{remote_js}" "{remote_cfg}" "{remote_out}" >nul 2>&1'
            run_cmd(ssh_base_args(env_map) + [host, cleanup_cmd], timeout=10)


CDP_PRELUDE = r"""
const fs = require('fs');
const cfgPath = process.argv[2];
const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
try { fs.unlinkSync(cfgPath); } catch {}
const sleep = ms => new Promise(r => setTimeout(r, ms));
const emit = obj => console.log('__BHXH_JSON__' + JSON.stringify(obj));

class CDP {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 0;
    this.pending = new Map();
    this.ready = new Promise((res, rej) => {
      this.ws.addEventListener('open', res, { once: true });
      this.ws.addEventListener('error', e => rej(new Error('WS error: ' + (e.message || 'connect failed'))), { once: true });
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
      const timer = setTimeout(() => {
        if (this.pending.has(id)) {
          this.pending.delete(id);
          rej(new Error('CDP timeout: ' + method));
        }
      }, 15000);
      this.pending.set(id, {
        res: v => { clearTimeout(timer); res(v); },
        rej: e => { clearTimeout(timer); rej(e); },
      });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  async evalJs(expression) {
    const r = await this.send('Runtime.evaluate', {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (r.exceptionDetails) {
      throw new Error(r.exceptionDetails.text || JSON.stringify(r.exceptionDetails));
    }
    return r.result ? r.result.value : undefined;
  }
  close() { try { this.ws.close(); } catch {} }
}

async function listPages(port) {
  const r = await fetch(`http://127.0.0.1:${port}/json/list`);
  const arr = await r.json();
  return arr.filter(t => t.type === 'page');
}

async function readSession(cdp) {
  return await cdp.evalJs(`(async () => {
    const expRaw = Number(localStorage.getItem('expires_at') || 0);
    let jwtMeta = null;
    try {
      const cu = JSON.parse(localStorage.getItem('currentUser') || '{}');
      const tok = cu && typeof cu.token === 'string' ? cu.token : '';
      if (tok && tok.split('.').length === 3) {
        const rawB64 = tok.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
        const padded = rawB64.padEnd(rawB64.length + (4 - (rawB64.length % 4)) % 4, '=');
        const bytes = Uint8Array.from(atob(padded), c => c.charCodeAt(0));
        const p = JSON.parse(new TextDecoder('utf-8').decode(bytes));
        const safeKeys = ['sub', 'unique_name', 'username', 'maDonVi', 'ma_don_vi', 'maCoQuan', 'tenDonVi', 'role'];
        const claims = {};
        for (const k of safeKeys) {
          if (p[k] !== undefined && p[k] !== null && String(p[k]).length < 160) claims[k] = p[k];
        }
        jwtMeta = {
          has_token: true,
          iat: p.iat || null,
          exp: p.exp || null,
          ttl_minutes: (p.iat && p.exp) ? Math.round((p.exp - p.iat) / 60) : null,
          claims,
        };
      }
    } catch {}
    const expMs = expRaw || (jwtMeta && jwtMeta.exp ? jwtMeta.exp * 1000 : 0);
    const now = Date.now();
    const minsLeft = expMs ? Number(((expMs - now) / 60000).toFixed(1)) : null;
    const authenticated = Boolean(jwtMeta && jwtMeta.has_token && expMs && expMs > now);
    const hasLoginPasswordInput = Boolean(document.querySelector('input[type="password"]'));
    let vssCheckPort = null;
    if (typeof window.VssSigning === 'object' && window.VssSigning && typeof window.VssSigning.checkPort === 'function') {
      try {
        const val = await Promise.race([
          window.VssSigning.checkPort(),
          new Promise((_, rej) => setTimeout(() => rej(new Error('timeout_5s')), 5000)),
        ]);
        vssCheckPort = { ok: true, value: val };
      } catch (e) {
        vssCheckPort = { ok: false, error: (e && e.message) ? e.message : String(e) };
      }
    }
    return {
      url: location.href,
      title: document.title,
      authenticated,
      has_login_modal: hasLoginPasswordInput,
      expires_at_ms: expMs || null,
      mins_left: minsLeft,
      jwt_ttl_minutes: jwtMeta ? jwtMeta.ttl_minutes : null,
      claims: jwtMeta ? jwtMeta.claims : {},
      vss_check_port: vssCheckPort,
    };
  })()`);
}
"""


STATUS_JS = (
    CDP_PRELUDE
    + r"""
(async () => {
  const pages = await listPages(cfg.cdp_port);
  const bhxh = pages.find(t => (t.url || '').includes('dichvucong.baohiemxahoi.gov.vn'));
  if (!bhxh) {
    emit({ tab_found: false, open_page_count: pages.length, authenticated: false });
    return;
  }
  const cdp = new CDP(bhxh.webSocketDebuggerUrl);
  try {
    await cdp.send('Runtime.enable');
    const info = await readSession(cdp);
    emit({ tab_found: true, open_page_count: pages.length, ...info });
  } finally {
    cdp.close();
  }
})().catch(e => {
  emit({ ok: false, error: e.message || String(e) });
  process.exitCode = 1;
});
"""
)


DIALOG_HELPERS_JS = r"""
function selectAndFillJs(accountType, username, password, captchaText) {
  return `(() => {
    const dialog = document.querySelector('app-dialog-login, mat-dialog-container, .mat-dialog-container, [role="dialog"]') || document;
    const wantOrg = ${JSON.stringify(accountType === 'org')};
    const targetRegex = wantOrg ? /tổ\\s*chức/i : /cá\\s*nhân/i;
    let accountSelected = null;

    const fcName = wantOrg ? 'tochuc' : 'canhan';
    const fcCheckbox = dialog.querySelector('mat-checkbox[formcontrolname="' + fcName + '"] input[type="checkbox"]');
    if (fcCheckbox) {
      if (!fcCheckbox.checked) fcCheckbox.click();
      accountSelected = { via: 'formcontrolname', control: fcName, checked: Boolean(fcCheckbox.checked) };
    }
    if (!accountSelected) {
      const containers = Array.from(dialog.querySelectorAll('mat-checkbox, mat-radio-button, label'));
      for (const el of containers) {
        const txt = (el.innerText || '').trim();
        if (targetRegex.test(txt) && txt.length <= 30) {
          const inp = el.querySelector('input[type="checkbox"], input[type="radio"]');
          if (inp) {
            if (!inp.checked) inp.click();
            accountSelected = { via: 'label', label: txt, checked: Boolean(inp.checked) };
            break;
          }
        }
      }
    }

    const visibleInputs = Array.from(dialog.querySelectorAll('input')).filter(
      i => i.offsetParent !== null && !['checkbox', 'radio', 'hidden', 'file'].includes(i.type)
    );
    const setNative = (el, val) => {
      if (!el || !val) return false;
      const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
      el.focus();
      setter.call(el, val);
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      el.blur();
      return true;
    };

    const userInput = dialog.querySelector('input[formcontrolname="username"]') || visibleInputs[0] || null;
    const pwdIdx = visibleInputs.findIndex(i => i.type === 'password');
    const pwdInput = dialog.querySelector('input[formcontrolname="password"]') || (pwdIdx >= 0 ? visibleInputs[pwdIdx] : null);
    const captchaInput = dialog.querySelector('input[formcontrolname="textCaptcha"]') || (pwdIdx >= 0 && visibleInputs[pwdIdx + 1] ? visibleInputs[pwdIdx + 1] : null);

    const userFilled = setNative(userInput, ${JSON.stringify(username)});
    const pwdFilled = setNative(pwdInput, ${JSON.stringify(password)});
    const captchaFilled = setNative(captchaInput, ${JSON.stringify(captchaText || '')});

    let focused = null;
    if (pwdInput && !pwdFilled) {
      pwdInput.focus();
      focused = 'password';
    } else if (captchaInput && !captchaFilled) {
      captchaInput.focus();
      focused = 'captcha_for_user';
    }

    const capImg = dialog.querySelector('img[alt="captcha"]');
    const submitBtn = dialog.querySelector('button.login[type="submit"], button[type="submit"].mat-primary');
    return {
      url: location.href,
      modal_open: Boolean(pwdInput && userInput),
      account_type: wantOrg ? 'org' : 'personal',
      account_selected: accountSelected,
      username_filled: userFilled,
      password_filled: pwdFilled,
      password_in_dom: Boolean(pwdInput && pwdInput.value),
      captcha_filled: captchaFilled,
      submit_enabled: Boolean(submitBtn && !submitBtn.disabled),
      captcha_src: capImg && (capImg.src || '').startsWith('data:image/') ? capImg.src : '',
      focused_field: focused,
      fields: visibleInputs.map(i => ({
        type: i.type,
        placeholder: i.placeholder || '',
        value_preview: i.type === 'password' ? (i.value ? '***(' + i.value.length + ')' : '') : i.value,
      })),
    };
  })()`;
}

async function waitForCaptchaSrc(cdp, prevSrc, timeoutMs = 6000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const src = await cdp.evalJs(`(() => {
      const dialog = document.querySelector('app-dialog-login, mat-dialog-container, .mat-dialog-container, [role="dialog"]') || document;
      const img = dialog.querySelector('img[alt="captcha"]');
      return img ? (img.src || '') : '';
    })()`);
    if (src && src.startsWith('data:image/') && src.length > 200 && (!prevSrc || src !== prevSrc)) {
      return src;
    }
    await sleep(250);
  }
  return '';
}

async function ensureDialogAndFill(bcdp, cfg, includeCaptcha) {
  const pages = await listPages(cfg.cdp_port);
  let tab = pages.find(t => (t.url || '').includes('dichvucong.baohiemxahoi.gov.vn'));
  if (tab && !cfg.force) {
    const checkCdp = new CDP(tab.webSocketDebuggerUrl);
    try {
      await checkCdp.send('Runtime.enable');
      const cur = await readSession(checkCdp);
      if (cur.authenticated && cur.mins_left !== null && cur.mins_left > 1.0) {
        if (cfg.target_full_url && /^https?:\/\/dichvucong\.baohiemxahoi\.gov\.vn\/?#\/(index|$)/i.test(cur.url || '')) {
          await checkCdp.send('Page.enable');
          await checkCdp.send('Page.navigate', { url: cfg.target_full_url });
          await sleep(1800);
          const updated = await readSession(checkCdp);
          await bcdp.send('Target.activateTarget', { targetId: tab.id });
          return { already_authenticated: true, session: updated };
        }
        await bcdp.send('Target.activateTarget', { targetId: tab.id });
        return { already_authenticated: true, session: cur };
      }
    } finally {
      checkCdp.close();
    }
  }

  let tcdp = null;
  if (!tab) {
    const created = await bcdp.send('Target.createTarget', { url: cfg.login_url });
    await sleep(3000);
    const refreshed = await listPages(cfg.cdp_port);
    tab = refreshed.find(t => t.id === created.targetId) || refreshed.find(t => (t.url || '').includes('baohiemxahoi'));
    if (!tab) throw new Error('Khong tim thay tab BHXH sau khi mo');
    await bcdp.send('Target.activateTarget', { targetId: tab.id });
    tcdp = new CDP(tab.webSocketDebuggerUrl);
    await tcdp.send('Runtime.enable');
    await tcdp.send('Page.enable');
  } else {
    await bcdp.send('Target.activateTarget', { targetId: tab.id });
    tcdp = new CDP(tab.webSocketDebuggerUrl);
    await tcdp.send('Runtime.enable');
    await tcdp.send('Page.enable');
    await tcdp.send('Page.navigate', { url: cfg.login_url });
    await sleep(2500);
  }

  for (let attempt = 0; attempt < 5; attempt++) {
    const hasDialog = await tcdp.evalJs(`Boolean(document.querySelector('app-dialog-login input[formcontrolname="password"], input[type="password"]'))`);
    if (hasDialog) break;
    await tcdp.evalJs(`(() => {
      const btns = Array.from(document.querySelectorAll('button, a'));
      const btn = btns.find(b => (b.innerText || '').trim().toLowerCase() === 'đăng nhập');
      if (btn) btn.click();
    })()`);
    await sleep(1200);
  }

  if (includeCaptcha) {
    await waitForCaptchaSrc(tcdp, '', 6000);
  }
  const fillResult = await tcdp.evalJs(selectAndFillJs(cfg.account_type, cfg.username || '', cfg.password || '', ''));
  if (!includeCaptcha) {
    delete fillResult.captcha_src;
  }
  return { already_authenticated: false, tab, tcdp, fillResult };
}
"""

PREPARE_JS = (
    CDP_PRELUDE
    + DIALOG_HELPERS_JS
    + r"""
(async () => {
  const ver = await (await fetch(`http://127.0.0.1:${cfg.cdp_port}/json/version`)).json();
  const bcdp = new CDP(ver.webSocketDebuggerUrl);
  let tcdp = null;
  try {
    const res = await ensureDialogAndFill(bcdp, cfg, Boolean(cfg.include_captcha));
    if (res.already_authenticated) {
      emit({ status: 'already_authenticated', ...res.session });
      return;
    }
    tcdp = res.tcdp;
    const fillResult = res.fillResult;
    emit({
      status: fillResult.modal_open ? (cfg.include_captcha ? 'ready_for_submit' : 'awaiting_user_captcha') : 'login_modal_not_found',
      ...fillResult,
    });
  } finally {
    if (tcdp) tcdp.close();
    bcdp.close();
  }
})().catch(e => {
  emit({ ok: false, error: e.message || String(e) });
  process.exitCode = 1;
});
"""
)


REFRESH_CAPTCHA_JS = (
    CDP_PRELUDE
    + DIALOG_HELPERS_JS
    + r"""
(async () => {
  const pages = await listPages(cfg.cdp_port);
  const tab = pages.find(t => (t.url || '').includes('dichvucong.baohiemxahoi.gov.vn'));
  if (!tab) throw new Error('Khong tim thay tab BHXH de lam moi captcha');
  const cdp = new CDP(tab.webSocketDebuggerUrl);
  try {
    await cdp.send('Runtime.enable');
    const prevSrc = await cdp.evalJs(`(() => {
      const d = document.querySelector('app-dialog-login, mat-dialog-container, .mat-dialog-container, [role="dialog"]') || document;
      return d.querySelector('img[alt="captcha"]')?.src || '';
    })()`);
    await cdp.evalJs(`(() => {
      const d = document.querySelector('app-dialog-login, mat-dialog-container, .mat-dialog-container, [role="dialog"]') || document;
      const btn = d.querySelector('img[alt="reset"]');
      if (btn) btn.click();
    })()`);
    const nextSrc = await waitForCaptchaSrc(cdp, prevSrc, 6000);
    emit({ ok: Boolean(nextSrc), captcha_src: nextSrc });
  } finally {
    cdp.close();
  }
})().catch(e => {
  emit({ ok: false, error: e.message || String(e) });
  process.exitCode = 1;
});
"""
)


SUBMIT_LOGIN_JS = (
    CDP_PRELUDE
    + DIALOG_HELPERS_JS
    + r"""
(async () => {
  const ver = await (await fetch(`http://127.0.0.1:${cfg.cdp_port}/json/version`)).json();
  const bcdp = new CDP(ver.webSocketDebuggerUrl);
  const pages = await listPages(cfg.cdp_port);
  const tab = pages.find(t => (t.url || '').includes('dichvucong.baohiemxahoi.gov.vn'));
  if (!tab) throw new Error('Khong tim thay tab BHXH de dang nhap');
  await bcdp.send('Target.activateTarget', { targetId: tab.id });
  const cdp = new CDP(tab.webSocketDebuggerUrl);
  try {
    await cdp.send('Runtime.enable');
    await cdp.send('Page.enable');
    const fillResult = await cdp.evalJs(selectAndFillJs(cfg.account_type, cfg.username || '', cfg.password || '', cfg.captcha_text || ''));
    if (!fillResult.modal_open) {
      emit({ ok: false, status: 'login_modal_not_found', ...fillResult });
      return;
    }
    await sleep(180);
    const clickState = await cdp.evalJs(`(() => {
      const d = document.querySelector('app-dialog-login, mat-dialog-container, .mat-dialog-container, [role="dialog"]') || document;
      const btn = d.querySelector('button.login[type="submit"], button[type="submit"].mat-primary');
      if (!btn) return { clicked: false, reason: 'submit_button_not_found' };
      if (btn.disabled) return { clicked: false, reason: 'submit_button_disabled' };
      btn.click();
      return { clicked: true };
    })()`);
    if (!clickState.clicked) {
      emit({ ok: false, status: 'submit_blocked', reason: clickState.reason, captcha_src: fillResult.captcha_src || '' });
      return;
    }

    const prevSrc = fillResult.captcha_src || '';
    const deadline = Date.now() + 9500;
    let outcome = null;
    while (Date.now() < deadline) {
      await sleep(300);
      const st = await cdp.evalJs(`(() => {
        let authenticated = false;
        try {
          const expRaw = Number(localStorage.getItem('expires_at') || 0);
          const cu = JSON.parse(localStorage.getItem('currentUser') || '{}');
          const tok = cu && typeof cu.token === 'string' ? cu.token : '';
          if (tok && tok.split('.').length === 3) {
            const rawB64 = tok.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
            const padded = rawB64.padEnd(rawB64.length + (4 - (rawB64.length % 4)) % 4, '=');
            const p = JSON.parse(atob(padded));
            const expMs = expRaw || (p.exp ? p.exp * 1000 : 0);
            authenticated = Boolean(expMs && expMs > Date.now());
          }
        } catch {}
        const d = document.querySelector('app-dialog-login, mat-dialog-container, .mat-dialog-container, [role="dialog"]');
        const cap = d ? d.querySelector('img[alt="captcha"]') : null;
        const capSrc = cap && (cap.src || '').startsWith('data:image/') ? cap.src : '';
        const toastEls = Array.from(document.querySelectorAll('.toast-error, .toast-message, .ngx-toastr .toast, .msg-box-error'));
        const errText = toastEls.map(e => (e.innerText || '').trim()).filter(Boolean).join(' | ');
        return {
          authenticated,
          modal_open: Boolean(d && d.querySelector('input[formcontrolname="password"]')),
          cap_src: capSrc,
          err_text: errText,
          url: location.href,
        };
      })()`);

      if (st.authenticated) {
        await sleep(1200);
        if (cfg.target_full_url && /^https?:\/\/dichvucong\.baohiemxahoi\.gov\.vn\/?#\/(index|$)/i.test(await cdp.evalJs('location.href'))) {
          await cdp.send('Page.navigate', { url: cfg.target_full_url });
          await sleep(1800);
        }
        const session = await readSession(cdp);
        outcome = { ok: true, status: 'authenticated', ...session };
        break;
      }
      if (st.err_text || (st.cap_src && prevSrc && st.cap_src !== prevSrc)) {
        await sleep(350);
        const refreshedSrc = await waitForCaptchaSrc(cdp, prevSrc, 2500) || st.cap_src || '';
        const errNow = await cdp.evalJs(`Array.from(document.querySelectorAll('.toast-error, .toast-message, .ngx-toastr .toast, .msg-box-error')).map(e => (e.innerText || '').trim()).filter(Boolean).join(' | ')`);
        outcome = {
          ok: false,
          status: 'attempt_failed',
          error_text: errNow || st.err_text || '',
          captcha_src: refreshedSrc,
          modal_open: st.modal_open,
        };
        break;
      }
    }

    if (!outcome) {
      const capNow = await waitForCaptchaSrc(cdp, prevSrc, 1500);
      outcome = {
        ok: false,
        status: 'attempt_timeout',
        error_text: 'Het thoi gian cho phan hoi dang nhap tu cong BHXH',
        captcha_src: capNow,
      };
    }
    emit(outcome);
  } finally {
    cdp.close();
    bcdp.close();
  }
})().catch(e => {
  emit({ ok: false, error: e.message || String(e) });
  process.exitCode = 1;
});
"""
)


RELOAD_AND_STATUS_JS = (
    CDP_PRELUDE
    + r"""
(async () => {
  const pages = await listPages(cfg.cdp_port);
  const bhxh = pages.find(t => (t.url || '').includes('dichvucong.baohiemxahoi.gov.vn'));
  if (!bhxh) {
    emit({ tab_found: false, authenticated: false });
    return;
  }
  const cdp = new CDP(bhxh.webSocketDebuggerUrl);
  try {
    await cdp.send('Runtime.enable');
    await cdp.send('Page.enable');
    await cdp.send('Page.reload', { ignoreCache: false });
    await sleep(2500);
    const info = await readSession(cdp);
    emit({ tab_found: true, ...info });
  } finally {
    cdp.close();
  }
})().catch(e => {
  emit({ ok: false, error: e.message || String(e) });
  process.exitCode = 1;
});
"""
)


ENABLE_LNA_JS = (
    CDP_PRELUDE
    + r"""
(async () => {
  const ver = await (await fetch(`http://127.0.0.1:${cfg.cdp_port}/json/version`)).json();
  const bcdp = new CDP(ver.webSocketDebuggerUrl);
  const settingsUrl = 'chrome://settings/content/siteDetails?site=' + encodeURIComponent(cfg.origin);
  const { targetId } = await bcdp.send('Target.createTarget', { url: settingsUrl });
  let scdp = null;
  try {
    await sleep(2000);
    const pages = await listPages(cfg.cdp_port);
    const tab = pages.find(t => t.id === targetId);
    if (!tab) throw new Error('Khong mo duoc tab chrome://settings');
    scdp = new CDP(tab.webSocketDebuggerUrl);
    await scdp.send('Runtime.enable');
    const changed = await scdp.evalJs(`(() => {
      const updated = [];
      const found = [];
      function walk(root) {
        if (!root) return;
        const els = root.querySelectorAll ? root.querySelectorAll('*') : [];
        for (const el of els) {
          if (el.tagName === 'SITE-DETAILS-PERMISSION') {
            const lbl = el.shadowRoot?.querySelector('#permissionHeader')?.innerText?.trim() || el.getAttribute('label') || '';
            const sel = el.shadowRoot?.querySelector('select#permission');
            found.push({ label: lbl, current: sel?.value || '' });
            if (sel && /local network|loopback|apps on device|insecure content|mạng cục bộ|nội bộ|ứng dụng trên thiết bị/i.test(lbl)) {
              const allowOpt = Array.from(sel.options).find(o => o.value === 'allow' || /allow|cho phép/i.test(o.text));
              if (allowOpt && sel.value !== allowOpt.value) {
                sel.value = allowOpt.value;
                sel.dispatchEvent(new Event('change', { bubbles: true }));
                updated.push({ label: lbl, set_to: allowOpt.value });
              }
            }
          }
          if (el.shadowRoot) walk(el.shadowRoot);
        }
      }
      walk(document);
      return { updated, matched: found.filter(f => /local network|loopback|apps on device|insecure content|mạng cục bộ|nội bộ/i.test(f.label)) };
    })()`);
    emit({ ok: true, origin: cfg.origin, ...changed });
  } finally {
    if (scdp) scdp.close();
    try { await bcdp.send('Target.closeTarget', { targetId }); } catch {}
    bcdp.close();
  }
})().catch(e => {
  emit({ ok: false, error: e.message || String(e) });
  process.exitCode = 1;
});
"""
)


def probe_windows_host(env_map: dict[str, str]) -> dict[str, Any]:
    cdp_port = int(cfg(env_map, "BHXH_CDP_PORT", str(DEFAULT_CDP_PORT)))
    vss_port = int(cfg(env_map, "BHXH_VSS_PORT", str(DEFAULT_VSS_PORT)))
    win_node = cfg(env_map, "BHXH_WIN_NODE", DEFAULT_WIN_NODE)
    win_chrome = cfg(env_map, "BHXH_WIN_CHROME", DEFAULT_WIN_CHROME)
    win_vss = cfg(env_map, "BHXH_WIN_VSS_EXE", DEFAULT_WIN_VSS_EXE)
    ps = f"""
function Test-LocalPort([int]$Port) {{
  $client = New-Object System.Net.Sockets.TcpClient
  try {{
    $ar = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
    if ($ar.AsyncWaitHandle.WaitOne(800, $false)) {{
      $client.EndConnect($ar)
      return $true
    }}
    return $false
  }} catch {{
    return $false
  }} finally {{
    $client.Close()
  }}
}}
$pids = @(Get-Process -Name 'vss-declaration' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
$obj = [ordered]@{{
  host = $env:COMPUTERNAME
  cdp_port = {cdp_port}
  cdp_listening = (Test-LocalPort {cdp_port})
  vss_port = {vss_port}
  vss_listening = (Test-LocalPort {vss_port})
  vss_process_pids = $pids
  node_exists = (Test-Path '{win_node}')
  chrome_exists = (Test-Path '{win_chrome}')
  vss_exe_exists = (Test-Path '{win_vss}')
}}
Write-Output ($obj | ConvertTo-Json -Compress)
"""
    raw = run_remote_ps(env_map, ps)
    for line in reversed(raw.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            return json.loads(line)
    raise RuntimeError(f"Phan hoi probe Windows khong hop le: {raw[:500]}")


def format_exp_vn(exp_ms: int | None) -> str | None:
    if not exp_ms:
        return None
    from datetime import datetime, timedelta, timezone

    tz_vn = timezone(timedelta(hours=7))
    return datetime.fromtimestamp(exp_ms / 1000.0, tz=tz_vn).strftime("%Y-%m-%d %H:%M:%S+07:00")


def cmd_init_config(args: argparse.Namespace) -> int:
    env_path = Path(args.env_file)
    env_path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(env_path.parent, 0o700)
    if env_path.exists() and not args.force:
        os.chmod(env_path, 0o600)
        print(json.dumps({"ok": True, "created": False, "path": str(env_path), "note": "File da ton tai (giu nguyen noi dung, da dam bao chmod 0600)."}, ensure_ascii=False, indent=2))
        return 0
    env_path.write_text(ENV_TEMPLATE, encoding="utf-8")
    os.chmod(env_path, 0o600)
    print(json.dumps({"ok": True, "created": True, "path": str(env_path), "note": "Da tao file cau hinh mau (chmod 0600). Hay tu dien BHXH_ORG_PASSWORD neu muon dien vao form tu dong."}, ensure_ascii=False, indent=2))
    return 0


def cmd_ensure_env(env_map: dict[str, str], warnings: list[str]) -> int:
    cdp_port = int(cfg(env_map, "BHXH_CDP_PORT", str(DEFAULT_CDP_PORT)))
    vss_port = int(cfg(env_map, "BHXH_VSS_PORT", str(DEFAULT_VSS_PORT)))
    win_chrome = cfg(env_map, "BHXH_WIN_CHROME", DEFAULT_WIN_CHROME)
    win_profile = cfg(env_map, "BHXH_WIN_PROFILE", DEFAULT_WIN_PROFILE)
    win_vss = cfg(env_map, "BHXH_WIN_VSS_EXE", DEFAULT_WIN_VSS_EXE)
    win_vss_dir = str(Path(win_vss).parent).replace("/", "\\")
    win_user = cfg(env_map, "BHXH_WIN_USER", DEFAULT_WIN_USER)
    start_url = f"{BHXH_ORIGIN}/#/index?login=1&url={quote(DEFAULT_TARGET_HASH, safe='')}&queryUrl="
    tag = secrets.token_hex(4)

    ps = f"""
function Test-LocalPort([int]$Port) {{
  $client = New-Object System.Net.Sockets.TcpClient
  try {{
    $ar = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
    if ($ar.AsyncWaitHandle.WaitOne(800, $false)) {{ $client.EndConnect($ar); return $true }}
    return $false
  }} catch {{ return $false }} finally {{ $client.Close() }}
}}
function Start-InteractiveOnce([string]$Name, [string]$Exe, [string]$WorkDir, [string]$ArgStr) {{
  $actParams = @{{ Execute = $Exe }}
  if ($WorkDir) {{ $actParams.WorkingDirectory = $WorkDir }}
  if ($ArgStr) {{ $actParams.Argument = $ArgStr }}
  $a = New-ScheduledTaskAction @actParams
  $p = New-ScheduledTaskPrincipal -UserId '{win_user}' -LogonType Interactive -RunLevel Highest
  $s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 0)
  Register-ScheduledTask -TaskName $Name -Action $a -Principal $p -Settings $s -Force | Out-Null
  try {{
    Start-ScheduledTask -TaskName $Name
  }} finally {{
    Start-Sleep -Seconds 3
    Unregister-ScheduledTask -TaskName $Name -Confirm:$false -ErrorAction SilentlyContinue
  }}
}}

$startedVss = $false
if (-not (Test-LocalPort {vss_port}) -and (Test-Path '{win_vss}')) {{
  Start-InteractiveOnce 'Launch_BHXH_VSS_{tag}' '{win_vss}' '{win_vss_dir}' ''
  $startedVss = $true
  Start-Sleep -Seconds 2
}}

$startedChrome = $false
if (-not (Test-LocalPort {cdp_port}) -and (Test-Path '{win_chrome}')) {{
  $chromeArgs = '--remote-debugging-port={cdp_port} --user-data-dir="{win_profile}" --start-maximized --no-first-run --no-default-browser-check "{start_url}"'
  Start-InteractiveOnce 'Launch_BHXH_Chrome_{tag}' '{win_chrome}' '' $chromeArgs
  $startedChrome = $true
  Start-Sleep -Seconds 3
}}

$pids = @(Get-Process -Name 'vss-declaration' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
$obj = [ordered]@{{
  ok = ((Test-LocalPort {cdp_port}) -and (Test-LocalPort {vss_port}))
  started_vss = $startedVss
  started_chrome = $startedChrome
  cdp_listening = (Test-LocalPort {cdp_port})
  vss_listening = (Test-LocalPort {vss_port})
  vss_process_pids = $pids
}}
Write-Output ($obj | ConvertTo-Json -Compress)
"""
    raw = run_remote_ps(env_map, ps, timeout=50)
    result: dict[str, Any] | None = None
    for line in reversed(raw.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            result = json.loads(line)
            break
    if result is None:
        raise RuntimeError(f"ensure-env khong tra ve JSON hop le: {raw[:500]}")
    if warnings:
        result["warnings"] = warnings
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


def cmd_status(env_path: Path, env_map: dict[str, str], warnings: list[str]) -> int:
    probe = probe_windows_host(env_map)
    out: dict[str, Any] = {
        "ssh_host": cfg(env_map, "BHXH_SSH_HOST", DEFAULT_SSH_HOST),
        **probe,
        "env_file": str(env_path),
        "org_password_configured": bool(cfg(env_map, "BHXH_ORG_PASSWORD", "")),
    }
    if probe.get("cdp_listening") and probe.get("node_exists"):
        cdp_port = int(probe["cdp_port"])
        session = run_remote_node(env_map, STATUS_JS, {"cdp_port": cdp_port})
        if session.get("expires_at_ms"):
            session["expires_at_vn"] = format_exp_vn(session["expires_at_ms"])
        out["session"] = session
    else:
        out["session"] = {
            "tab_found": False,
            "authenticated": False,
            "note": "Chrome CDP hoac Node.js chua san sang; chay ensure-env.",
        }
    if warnings:
        out["warnings"] = warnings
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def sync_password_from_chrome(
    env_path: Path,
    env_map: dict[str, str],
    target_username: str,
    env_key: str,
) -> dict[str, Any]:
    """Decrypt saved Chrome password from DKSD_HaiQuan_Profile (v10 DPAPI) into .env."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    win_profile = cfg(env_map, "BHXH_WIN_PROFILE", DEFAULT_WIN_PROFILE)
    win_user = cfg(env_map, "BHXH_WIN_USER", DEFAULT_WIN_USER)
    host = cfg(env_map, "BHXH_SSH_HOST", DEFAULT_SSH_HOST)
    tag = secrets.token_hex(6)
    tmp_dir = f"{DEFAULT_REMOTE_TMP}\\bhxh_sync_{tag}"
    remote_db = f"{tmp_dir}\\login_data.db"
    remote_mk = f"{tmp_dir}\\mk.txt"
    remote_task = f"Sync_BHXH_PW_{tag}"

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

    ps = f"""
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
    try:
        raw = run_remote_ps(env_map, ps, timeout=45)
        mk_b64 = ""
        for line in raw.splitlines():
            if "__MK_B64__" in line:
                mk_b64 = line.split("__MK_B64__", 1)[1].strip()
        if not mk_b64:
            raise RuntimeError("Khong doc duoc master key DPAPI tu Windows")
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
                    "WHERE origin_url LIKE '%baohiemxahoi%'"
                ).fetchall()
            finally:
                conn.close()

        matched_pw = ""
        for _url, user, blob in rows:
            if not blob or not (blob.startswith(b"v10") or blob.startswith(b"v11")):
                continue
            pw = AESGCM(master_key).decrypt(blob[3:15], blob[15:], None).decode("utf-8")
            if user == target_username and pw:
                matched_pw = pw
                break
            if not matched_pw and pw:
                matched_pw = pw

        if not matched_pw:
            raise RuntimeError(
                f"Khong tim thay mat khau v10 cho '{target_username}' trong Chrome profile {win_profile}"
            )
        upsert_env_key(env_path, env_key, matched_pw)
        env_map[env_key] = matched_pw
        return {
            "ok": True,
            "synced": True,
            "env_file": str(env_path),
            "env_key": env_key,
            "username": target_username,
            "password_length": len(matched_pw),
        }
    finally:
        cleanup = f'if exist "{tmp_dir}" rmdir /s /q "{tmp_dir}" >nul 2>&1'
        run_cmd(ssh_base_args(env_map) + [host, cleanup], timeout=10)


class CaptchaSolver:
    def __init__(self) -> None:
        import ddddocr

        self.ocr_beta = ddddocr.DdddOcr(show_ad=False, beta=True)
        self.ocr_default = ddddocr.DdddOcr(show_ad=False)

    @staticmethod
    def _clean_code(raw: str) -> str:
        return re.sub(r"[^A-Za-z0-9]", "", raw or "").upper()

    @staticmethod
    def _composite_white_png(png_bytes: bytes) -> bytes:
        from PIL import Image

        im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        comp = Image.alpha_composite(bg, im).convert("RGB")
        out = io.BytesIO()
        comp.save(out, format="PNG")
        return out.getvalue()

    def solve_data_url(self, src: str) -> str:
        if not src or "," not in src:
            return ""
        raw_png = base64.b64decode(src.split(",", 1)[1])
        white_png = self._composite_white_png(raw_png)
        for model, img_bytes in (
            (self.ocr_beta, white_png),
            (self.ocr_beta, raw_png),
            (self.ocr_default, white_png),
            (self.ocr_default, raw_png),
        ):
            code = self._clean_code(model.classification(img_bytes))
            if len(code) == 4:
                return code
        return ""


def _ensure_env_ready(
    args: argparse.Namespace,
    env_map: dict[str, str],
    auto_ensure: bool,
) -> dict[str, Any]:
    probe = probe_windows_host(env_map)
    if not probe.get("cdp_listening") or not probe.get("vss_listening"):
        if auto_ensure:
            rc = subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--env-file", str(args.env_file), "ensure-env"],
                capture_output=True,
                text=True,
                check=False,
            )
            probe = probe_windows_host(env_map)
            if not probe.get("cdp_listening"):
                raise RuntimeError(f"Khong khoi dong duoc Chrome CDP: {rc.stdout or rc.stderr}")
        else:
            raise RuntimeError("Chrome CDP (9228) chua chay. Hay chay 'ensure-env' hoac them co '--ensure'.")
    return probe


def _ensure_lna_and_check(env_map: dict[str, str], cdp_port: int, session: dict[str, Any]) -> dict[str, Any]:
    vss_cp = session.get("vss_check_port")
    if isinstance(vss_cp, dict) and vss_cp.get("ok"):
        return session
    lna = run_remote_node(
        env_map,
        ENABLE_LNA_JS,
        {"cdp_port": cdp_port, "origin": BHXH_ORIGIN},
    )
    if lna.get("ok"):
        reloaded = run_remote_node(env_map, RELOAD_AND_STATUS_JS, {"cdp_port": cdp_port})
        if reloaded.get("expires_at_ms"):
            reloaded["expires_at_vn"] = format_exp_vn(reloaded["expires_at_ms"])
        reloaded["lna_applied"] = lna.get("updated", [])
        return reloaded
    return session


def cmd_sync_password(
    args: argparse.Namespace,
    env_path: Path,
    env_map: dict[str, str],
    warnings: list[str],
) -> int:
    env_key = "BHXH_ORG_PASSWORD" if args.type == "org" else "BHXH_PERSONAL_PASSWORD"
    username = args.username or (
        cfg(env_map, "BHXH_ORG_USERNAME", DEFAULT_ORG_USERNAME)
        if args.type == "org"
        else cfg(env_map, "BHXH_PERSONAL_USERNAME", "")
    )
    if not username:
        raise RuntimeError("Thieu username de doi chieu trong Chrome Login Data.")
    res = sync_password_from_chrome(env_path, env_map, username, env_key)
    if warnings:
        res["warnings"] = warnings
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_prepare(
    args: argparse.Namespace,
    env_path: Path,
    env_map: dict[str, str],
    warnings: list[str],
) -> int:
    probe = _ensure_env_ready(args, env_map, bool(args.ensure))

    if args.type == "org":
        username = args.username or cfg(env_map, "BHXH_ORG_USERNAME", DEFAULT_ORG_USERNAME)
        env_key = "BHXH_ORG_PASSWORD"
    else:
        username = args.username or cfg(env_map, "BHXH_PERSONAL_USERNAME", "")
        env_key = "BHXH_PERSONAL_PASSWORD"

    password = "" if args.no_password else cfg(env_map, env_key, "")
    if not args.no_password and not password and args.type == "org":
        try:
            sync_password_from_chrome(env_path, env_map, username, env_key)
            password = cfg(env_map, env_key, "")
        except Exception as exc:
            warnings.append(f"Khong tu dong bo duoc mat khau tu Chrome: {exc}")

    target_hash = args.target_url if args.target_url.startswith("/") else f"/{args.target_url}"
    login_url = f"{BHXH_ORIGIN}/#/index?login=1&url={quote(target_hash, safe='')}&queryUrl="
    payload = {
        "cdp_port": int(probe["cdp_port"]),
        "account_type": args.type,
        "username": username,
        "password": password,
        "login_url": login_url,
        "target_url": target_hash,
        "target_full_url": f"{BHXH_ORIGIN}/#{target_hash}",
        "force": bool(args.force),
        "include_captcha": False,
    }
    res = run_remote_node(env_map, PREPARE_JS, payload, timeout=45)
    if res.get("expires_at_ms"):
        res["expires_at_vn"] = format_exp_vn(res["expires_at_ms"])
    res["vss_listening"] = bool(probe.get("vss_listening"))
    if res.get("status") == "awaiting_user_captcha":
        res["next_step"] = (
            "Mo AnyDesk/UltraViewer vao windows-dev (DESKTOP-O3VN908), "
            "nhap truc tiep ma kiem tra (Captcha)"
            + (" va mat khau" if not res.get("password_filled") else "")
            + " tren cua so Chrome, bam DANG NHAP, roi chay lai lenh 'status'."
        )
    if warnings:
        res["warnings"] = warnings
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_login(
    args: argparse.Namespace,
    env_path: Path,
    env_map: dict[str, str],
    warnings: list[str],
) -> int:
    probe = _ensure_env_ready(args, env_map, not args.no_ensure)
    cdp_port = int(probe["cdp_port"])

    if args.type == "org":
        username = args.username or cfg(env_map, "BHXH_ORG_USERNAME", DEFAULT_ORG_USERNAME)
        env_key = "BHXH_ORG_PASSWORD"
    else:
        username = args.username or cfg(env_map, "BHXH_PERSONAL_USERNAME", "")
        env_key = "BHXH_PERSONAL_PASSWORD"
    if not username:
        raise RuntimeError("Thieu ten dang nhap (truyen --username hoac cau hinh trong .env).")

    password = cfg(env_map, env_key, "")
    password_synced = False
    if not password and not args.no_sync_password:
        sync_password_from_chrome(env_path, env_map, username, env_key)
        password = cfg(env_map, env_key, "")
        password_synced = True

    target_hash = args.target_url if args.target_url.startswith("/") else f"/{args.target_url}"
    target_full_url = f"{BHXH_ORIGIN}/#{target_hash}"
    login_url = f"{BHXH_ORIGIN}/#/index?login=1&url={quote(target_hash, safe='')}&queryUrl="

    prep = run_remote_node(
        env_map,
        PREPARE_JS,
        {
            "cdp_port": cdp_port,
            "account_type": args.type,
            "username": username,
            "password": password,
            "login_url": login_url,
            "target_url": target_hash,
            "target_full_url": target_full_url,
            "force": bool(args.force),
            "include_captcha": True,
        },
        timeout=45,
    )

    if prep.get("status") == "already_authenticated":
        if probe.get("vss_listening"):
            prep = _ensure_lna_and_check(env_map, cdp_port, prep)
            prep["status"] = "already_authenticated"
        if prep.get("expires_at_ms"):
            prep["expires_at_vn"] = format_exp_vn(prep["expires_at_ms"])
        prep["vss_listening"] = bool(probe.get("vss_listening"))
        if warnings:
            prep["warnings"] = warnings
        print(json.dumps(prep, ensure_ascii=False, indent=2))
        return 0

    if not prep.get("modal_open"):
        raise RuntimeError("Khong mo duoc popup dang nhap BHXH tren Chrome.")
    if not password and not prep.get("password_in_dom"):
        raise RuntimeError(f"Chua co {env_key} trong {env_path} va Chrome chua dien mat khau.")

    solver = CaptchaSolver()
    cap_src = prep.get("captcha_src", "")
    last_error = ""
    submit_attempts = 0
    ocr_refreshes = 0
    max_attempts = max(1, int(args.max_attempts))

    while submit_attempts < max_attempts:
        code = solver.solve_data_url(cap_src)
        if len(code) != 4:
            ocr_refreshes += 1
            if ocr_refreshes > 6:
                raise RuntimeError("OCR khong doc duoc ma Captcha 4 ky tu sau 6 lan lam moi.")
            ref = run_remote_node(env_map, REFRESH_CAPTCHA_JS, {"cdp_port": cdp_port}, timeout=30)
            cap_src = ref.get("captcha_src", "")
            continue

        submit_attempts += 1
        res = run_remote_node(
            env_map,
            SUBMIT_LOGIN_JS,
            {
                "cdp_port": cdp_port,
                "account_type": args.type,
                "username": username,
                "password": password,
                "captcha_text": code,
                "target_full_url": target_full_url,
            },
            timeout=45,
        )
        if res.get("authenticated"):
            if probe.get("vss_listening"):
                res = _ensure_lna_and_check(env_map, cdp_port, res)
            res["ok"] = True
            res["status"] = "authenticated"
            res["attempts_used"] = submit_attempts
            res["ocr_refreshes"] = ocr_refreshes
            res["password_synced_from_chrome"] = password_synced
            res["vss_listening"] = bool(probe.get("vss_listening"))
            if res.get("expires_at_ms"):
                res["expires_at_vn"] = format_exp_vn(res["expires_at_ms"])
            if warnings:
                res["warnings"] = warnings
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0

        last_error = str(res.get("error_text") or res.get("reason") or "")
        if last_error and CREDENTIAL_ERROR_RE.search(last_error) and not CAPTCHA_ERROR_RE.search(last_error):
            out = {
                "ok": False,
                "status": "login_failed",
                "reason": "credential_error",
                "error": last_error,
                "attempts_used": submit_attempts,
            }
            print(json.dumps(out, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1

        cap_src = res.get("captcha_src", "")
        if not cap_src:
            ref = run_remote_node(env_map, REFRESH_CAPTCHA_JS, {"cdp_port": cdp_port}, timeout=30)
            cap_src = ref.get("captcha_src", "")

    out = {
        "ok": False,
        "status": "captcha_retry_exhausted",
        "attempts_used": submit_attempts,
        "ocr_refreshes": ocr_refreshes,
        "last_error": last_error or "Vuot qua so lan thu Captcha tu dong",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2), file=sys.stderr)
    return 1


def cmd_enable_lna(env_map: dict[str, str], warnings: list[str]) -> int:
    probe = probe_windows_host(env_map)
    if not probe.get("cdp_listening"):
        raise RuntimeError("Chrome CDP (9228) chua chay. Hay chay 'ensure-env' truoc.")
    res = run_remote_node(
        env_map,
        ENABLE_LNA_JS,
        {"cdp_port": int(probe["cdp_port"]), "origin": BHXH_ORIGIN},
    )
    if warnings:
        res["warnings"] = warnings
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Dang nhap tu dong va quan ly phien Cong DVC BHXH Viet Nam tren windows-dev."
    )
    p.add_argument(
        "--env-file",
        default=str(DEFAULT_ENV_FILE),
        help=f"Duong dan file .env cuc bo (mac dinh: {DEFAULT_ENV_FILE})",
    )
    sub = p.add_subparsers(dest="command", required=True)

    s_init = sub.add_parser("init-config", help="Tao file .env mau quyen 0600 ngoai Git")
    s_init.add_argument("--force", action="store_true", help="Ghi de file .env neu da ton tai")

    sub.add_parser("status", aliases=["check"], help="Kiem tra Chrome CDP, vss-declaration va phien JWT BHXH")
    sub.add_parser("ensure-env", help="Khoi dong Chrome tuong tac (9228) va vss-declaration (61505) neu thieu")

    s_sync = sub.add_parser("sync-password", help="Dong bo mat khau BHXH da luu trong Chrome DKSD profile vao .env (0600)")
    s_sync.add_argument("--type", choices=["org", "personal"], default="org", help="Loai tai khoan (mac dinh: org)")
    s_sync.add_argument("--username", default="", help="Ten dang nhap can doi chieu trong Chrome")

    s_login = sub.add_parser("login", help="Dang nhap thang vao cong BHXH (tu dong lay mat khau + giai Captcha ddddocr)")
    s_login.add_argument("--type", choices=["org", "personal"], default="org", help="Loai tai khoan (mac dinh: org)")
    s_login.add_argument("--username", default="", help="MST (org) hoac ma so BHXH/CCCD (personal)")
    s_login.add_argument("--target-url", default=DEFAULT_TARGET_HASH, help="Route dich sau khi dang nhap")
    s_login.add_argument("--max-attempts", type=int, default=6, help="So lan thu giai Captcha toi da (mac dinh: 6)")
    s_login.add_argument("--no-ensure", action="store_true", help="Khong tu chay ensure-env khi CDP/VSS chua chay")
    s_login.add_argument("--no-sync-password", action="store_true", help="Khong tu dong lay mat khau tu Chrome neu .env trong")
    s_login.add_argument("--force", action="store_true", help="Dang nhap lai ke ca khi phien con han")

    s_prep = sub.add_parser("prepare", help="Mo san popup dang nhap BHXH va dung tai o Captcha cho nguoi dung")
    s_prep.add_argument("--type", choices=["org", "personal"], default="org", help="Loai tai khoan (mac dinh: org)")
    s_prep.add_argument("--username", default="", help="MST (org) hoac ma so BHXH/CCCD (personal)")
    s_prep.add_argument("--target-url", default=DEFAULT_TARGET_HASH, help="Route dich sau khi dang nhap")
    s_prep.add_argument("--no-password", action="store_true", help="Khong tu dien mat khau tu .env")
    s_prep.add_argument("--ensure", action="store_true", help="Tu chay ensure-env neu CDP/VSS chua chay")
    s_prep.add_argument("--force", action="store_true", help="Mo lai form dang nhap ke ca khi phien con han")

    sub.add_parser("enable-lna", help="Bat quyen Local Network Access tren Chrome cho cong BHXH (localhost:61505)")
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    env_path = Path(args.env_file)

    if args.command == "init-config":
        return cmd_init_config(args)
    if args.command in ("login", "sync-password", "prepare"):
        maybe_reexec_venv()

    env_map, warnings = load_env_file(env_path)
    try:
        if args.command in ("status", "check"):
            return cmd_status(env_path, env_map, warnings)
        if args.command == "ensure-env":
            return cmd_ensure_env(env_map, warnings)
        if args.command == "sync-password":
            return cmd_sync_password(args, env_path, env_map, warnings)
        if args.command == "login":
            return cmd_login(args, env_path, env_map, warnings)
        if args.command == "prepare":
            return cmd_prepare(args, env_path, env_map, warnings)
        if args.command == "enable-lna":
            return cmd_enable_lna(env_map, warnings)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
