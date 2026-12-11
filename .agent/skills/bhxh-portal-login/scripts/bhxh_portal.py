#!/usr/bin/env python3
"""Safe helper CLI for preparing and checking BHXH Vietnam portal login sessions.

Operates the interactive Chrome instance (CDP) and vss-declaration.exe signing helper
on the Windows signing host (DESKTOP-O3VN908 / windows-dev).

Security & compliance invariants:
- NEVER extracts, captures, OCRs, forwards, solves, or submits CAPTCHA challenges.
- NEVER prints passwords, PINs, or raw JWT access tokens to stdout/stderr.
- NEVER passes secrets via command-line arguments (uses short-lived remote temp files
  removed unconditionally in a finally block).
- NEVER triggers digital signing or submits government filings.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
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
BHXH_ORIGIN = "https://dichvucong.baohiemxahoi.gov.vn"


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


PREPARE_JS = (
    CDP_PRELUDE
    + r"""
(async () => {
  const ver = await (await fetch(`http://127.0.0.1:${cfg.cdp_port}/json/version`)).json();
  const bcdp = new CDP(ver.webSocketDebuggerUrl);
  let cdp = null;
  try {
    const pages = await listPages(cfg.cdp_port);
    let tab = pages.find(t => (t.url || '').includes('dichvucong.baohiemxahoi.gov.vn'));
    if (tab && !cfg.force) {
      cdp = new CDP(tab.webSocketDebuggerUrl);
      await cdp.send('Runtime.enable');
      const cur = await readSession(cdp);
      if (cur.authenticated && cur.mins_left !== null && cur.mins_left > 1.0) {
        await bcdp.send('Target.activateTarget', { targetId: tab.id });
        emit({ status: 'already_authenticated', ...cur });
        return;
      }
      cdp.close();
      cdp = null;
    }

    if (!tab) {
      const created = await bcdp.send('Target.createTarget', { url: cfg.login_url });
      await sleep(3000);
      const refreshed = await listPages(cfg.cdp_port);
      tab = refreshed.find(t => t.id === created.targetId) || refreshed.find(t => (t.url || '').includes('baohiemxahoi'));
      if (!tab) throw new Error('Khong tim thay tab BHXH sau khi mo');
      await bcdp.send('Target.activateTarget', { targetId: tab.id });
      cdp = new CDP(tab.webSocketDebuggerUrl);
      await cdp.send('Runtime.enable');
      await cdp.send('Page.enable');
    } else {
      await bcdp.send('Target.activateTarget', { targetId: tab.id });
      cdp = new CDP(tab.webSocketDebuggerUrl);
      await cdp.send('Runtime.enable');
      await cdp.send('Page.enable');
      await cdp.send('Page.navigate', { url: cfg.login_url });
      await sleep(3000);
    }

    // Ensure login dialog is visible (do NOT click submit or inspect/touch CAPTCHA image).
    for (let attempt = 0; attempt < 3; attempt++) {
      const hasPwd = await cdp.evalJs(`Boolean(document.querySelector('input[type="password"]'))`);
      if (hasPwd) break;
      await cdp.evalJs(`(() => {
        const btns = Array.from(document.querySelectorAll('button, a'));
        const btn = btns.find(b => (b.innerText || '').trim().toLowerCase() === 'đăng nhập');
        if (btn) btn.click();
      })()`);
      await sleep(1500);
    }

    const accountType = cfg.account_type;
    const username = cfg.username || '';
    const password = cfg.password || '';
    const fillResult = await cdp.evalJs(`(() => {
      const wantOrg = ${JSON.stringify(accountType === 'org')};
      const targetRegex = wantOrg ? /tổ\\s*chức/i : /cá\\s*nhân/i;
      let accountSelected = null;

      // Prefer matching Angular Material checkbox/radio by visible label text.
      const containers = Array.from(document.querySelectorAll('mat-checkbox, mat-radio-button, label'));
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
      if (!accountSelected) {
        const fallbackId = wantOrg ? 'mat-checkbox-2-input' : 'mat-checkbox-1-input';
        const cb = document.getElementById(fallbackId);
        if (cb) {
          if (!cb.checked) cb.click();
          accountSelected = { via: 'id', id: fallbackId, checked: Boolean(cb.checked) };
        }
      }

      const visibleInputs = Array.from(document.querySelectorAll('input')).filter(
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

      const pwdIdx = visibleInputs.findIndex(i => i.type === 'password');
      const userInput = pwdIdx > 0 ? visibleInputs[pwdIdx - 1] : visibleInputs[0];
      const pwdInput = pwdIdx >= 0 ? visibleInputs[pwdIdx] : null;
      const captchaInput = pwdIdx >= 0 && visibleInputs[pwdIdx + 1] ? visibleInputs[pwdIdx + 1] : null;

      const userFilled = setNative(userInput, ${JSON.stringify(username)});
      const pwdFilled = setNative(pwdInput, ${JSON.stringify(password)});

      let focused = null;
      if (pwdInput && !pwdFilled) {
        pwdInput.focus();
        focused = 'password';
      } else if (captchaInput) {
        captchaInput.focus();
        focused = 'captcha_for_user';
      }

      return {
        url: location.href,
        modal_open: Boolean(pwdInput),
        account_type: wantOrg ? 'org' : 'personal',
        account_selected: accountSelected,
        username_filled: userFilled,
        password_filled: pwdFilled,
        focused_field: focused,
        fields: visibleInputs.map(i => ({
          type: i.type,
          placeholder: i.placeholder || '',
          value_preview: i.type === 'password' ? (i.value ? '***(' + i.value.length + ')' : '') : i.value,
        })),
      };
    })()`);

    emit({
      status: fillResult.modal_open ? 'awaiting_user_captcha' : 'login_modal_not_found',
      ...fillResult,
    });
  } finally {
    if (cdp) cdp.close();
    bcdp.close();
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


def cmd_prepare(args: argparse.Namespace, env_map: dict[str, str], warnings: list[str]) -> int:
    probe = probe_windows_host(env_map)
    if not probe.get("cdp_listening") or not probe.get("vss_listening"):
        if args.ensure:
            # Start missing services quietly before proceeding.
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

    if args.type == "org":
        username = args.username or cfg(env_map, "BHXH_ORG_USERNAME", DEFAULT_ORG_USERNAME)
        password = "" if args.no_password else cfg(env_map, "BHXH_ORG_PASSWORD", "")
    else:
        username = args.username or cfg(env_map, "BHXH_PERSONAL_USERNAME", "")
        password = "" if args.no_password else cfg(env_map, "BHXH_PERSONAL_PASSWORD", "")

    login_url = f"{BHXH_ORIGIN}/#/index?login=1&url={quote(args.target_url, safe='')}&queryUrl="
    payload = {
        "cdp_port": int(probe["cdp_port"]),
        "account_type": args.type,
        "username": username,
        "password": password,
        "login_url": login_url,
        "force": bool(args.force),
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
        description="Quan ly va chuan bi dang nhap Cong DVC BHXH Viet Nam tren windows-dev (human-in-the-loop Captcha)."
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

    env_map, warnings = load_env_file(env_path)
    try:
        if args.command in ("status", "check"):
            return cmd_status(env_path, env_map, warnings)
        if args.command == "ensure-env":
            return cmd_ensure_env(env_map, warnings)
        if args.command == "prepare":
            return cmd_prepare(args, env_map, warnings)
        if args.command == "enable-lna":
            return cmd_enable_lna(env_map, warnings)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
