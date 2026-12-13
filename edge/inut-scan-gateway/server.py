"""Thin FastAPI HTTP Scanner Gateway for AArch64 Linux edge hosts (e.g. Fujitsu fi-6230 on 77.88.207.29).

Uses only Python stdlib + Ubuntu 24.04 arm64 apt packages:
- sane-utils (`scanimage`), libsane1 (`sane-fujitsu`)
- python3-fastapi, python3-uvicorn, python3-pil
"""
from __future__ import annotations

import hmac
import logging
import os
import re
import shutil
import signal
import subprocess
import threading
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

VERSION = "1.0.0"
SERVICE_NAME = "inut-scan-gateway"

SCAN_TMP_ROOT = Path(os.environ.get("SCAN_TMP_ROOT", "/tmp/inut-scan"))
DEVICE_CACHE_TTL_SEC = float(os.environ.get("SCAN_DEVICE_CACHE_TTL_SEC", "30"))
JOB_INACTIVITY_TIMEOUT_SEC = float(os.environ.get("SCAN_JOB_INACTIVITY_TIMEOUT_SEC", "120"))
JOB_TTL_SEC = float(os.environ.get("SCAN_JOB_TTL_SEC", "1800"))  # 30 min
SWEEP_INTERVAL_SEC = float(os.environ.get("SCAN_SWEEP_INTERVAL_SEC", "300"))  # 5 min
CANCEL_GRACE_SEC = 3.0

VALID_SOURCES = {
    "adf_duplex": "ADF Duplex",
    "adf_simplex": "ADF Front",
    "flatbed": "Flatbed",
}
VALID_COLOR_MODES = {
    "color": "Color",
    "gray": "Gray",
    "lineart": "Lineart",
}
# (width_mm, height_mm)
PAGE_SIZES_MM = {
    "a4": (210.0, 297.0),
    "letter": (215.9, 279.4),
    "legal": (215.9, 355.6),
    "auto": (215.9, 297.0),
}
FLATBED_MAX_WIDTH_MM = 227.0
FLATBED_MAX_HEIGHT_MM = 296.9  # fi-6230dj live max is 296.972mm

PAGE_FILE_RE = re.compile(r"^page_(\d{4,})\.(jpg|png)$")
SAFE_DEVICE_RE = re.compile(r"^[A-Za-z0-9_.:/@+-]{1,200}$")
SAFE_JOB_ID_RE = re.compile(r"^[a-f0-9]{8,64}$")

logger = logging.getLogger(SERVICE_NAME)
if not logger.handlers:
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

START_MONO = time.monotonic()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _get_expected_token() -> str:
    return os.environ.get("SCAN_GATEWAY_TOKEN", "").strip()


def require_bearer(authorization: Optional[str] = Header(default=None)) -> None:
    expected = _get_expected_token()
    if not expected:
        raise HTTPException(status_code=503, detail="SCAN_GATEWAY_TOKEN is not configured")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Missing Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    provided = authorization[7:].strip()
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=401,
            detail="Invalid Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _tmpfs_free_mb() -> float:
    target = SCAN_TMP_ROOT if SCAN_TMP_ROOT.exists() else Path("/tmp")
    try:
        st = os.statvfs(str(target))
        return round((st.f_bavail * st.f_frsize) / (1024 * 1024), 1)
    except OSError:
        return 0.0


def _pick_default_device(devices: List[Dict[str, str]]) -> Optional[str]:
    if not devices:
        return None
    for dev in devices:
        hay = f"{dev.get('id', '')} {dev.get('vendor', '')}".lower()
        if "fujitsu" in hay:
            return dev["id"]
    return devices[0]["id"]


def _probe_sane_devices(timeout: float = 15.0) -> List[Dict[str, str]]:
    """Run `scanimage -f` to discover attached SANE devices. Must NOT run while scanner lock is held."""
    try:
        proc = subprocess.run(
            ["scanimage", "-f", "%d|%v|%m|%t%n"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("Device discovery failed: %s", exc)
        return []

    devices: List[Dict[str, str]] = []
    for raw_line in (proc.stdout or "").splitlines():
        line = raw_line.strip()
        if not line or "|" not in line:
            continue
        parts = line.split("|", 3)
        if len(parts) < 4:
            continue
        dev_id, vendor, model, dev_type = (p.strip() for p in parts)
        if not dev_id:
            continue
        devices.append(
            {
                "id": dev_id,
                "vendor": vendor,
                "model": model,
                "type": dev_type,
            }
        )
    return devices


def _build_scanimage_cmd(
    *,
    device: str,
    source: str,
    dpi: int,
    color_mode: str,
    page_size: str,
    double_feed_detect: bool,
    job_dir: Path,
) -> tuple[List[str], str, str]:
    """Build verified `scanimage` command for Fujitsu fi-6230dj and generic SANE devices.

    Returns (argv, fmt, ext).
    """
    is_adf = source in ("adf_duplex", "adf_simplex")
    fmt = "png" if color_mode == "lineart" else "jpeg"
    ext = "png" if fmt == "png" else "jpg"

    w_mm, h_mm = PAGE_SIZES_MM[page_size]

    cmd: List[str] = []
    stdbuf_bin = shutil.which("stdbuf")
    if is_adf and stdbuf_bin:
        # Force line-buffered stdout so `--batch-print` emits every page immediately over pipe.
        cmd.extend([stdbuf_bin, "-oL"])

    cmd.extend(
        [
            "scanimage",
            "-d",
            device,
            "--source",
            VALID_SOURCES[source],
            "--mode",
            VALID_COLOR_MODES[color_mode],
            "--resolution",
            str(dpi),
        ]
    )

    is_fujitsu = "fujitsu" in device.lower()
    if is_adf:
        if is_fujitsu:
            # Fujitsu fi-6230dj requires --page-width/--page-height BEFORE -x/-y to avoid Letter (279.4mm) cropping.
            cmd.extend(
                [
                    "--page-width",
                    f"{w_mm:g}",
                    "--page-height",
                    f"{h_mm:g}",
                ]
            )
        cmd.extend(["-x", f"{w_mm:g}", "-y", f"{h_mm:g}"])
        if is_fujitsu:
            cmd.extend(["--buffermode", "On"])
            if double_feed_detect:
                cmd.extend(["--df-action", "Stop", "--df-thickness=yes"])
            else:
                cmd.extend(["--df-action", "Continue"])
        cmd.extend(
            [
                f"--format={fmt}",
                f"--batch={job_dir}/page_%04d.{ext}",
                "--batch-print",
            ]
        )
    else:
        fb_w = min(w_mm, FLATBED_MAX_WIDTH_MM)
        fb_h = min(h_mm, FLATBED_MAX_HEIGHT_MM)
        cmd.extend(
            [
                "-x",
                f"{fb_w:g}",
                "-y",
                f"{fb_h:g}",
                f"--format={fmt}",
                "--output-file",
                str(job_dir / f"page_0001.{ext}"),
            ]
        )

    return cmd, fmt, ext


def _terminate_process_group(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    except OSError:
        try:
            proc.terminate()
        except OSError:
            return
    deadline = time.monotonic() + CANCEL_GRACE_SEC
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return
        time.sleep(0.1)
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            try:
                proc.kill()
            except OSError:
                pass


@dataclass
class ScanJob:
    job_id: str
    device: str
    source: str
    dpi: int
    color_mode: str
    page_size: str
    double_feed_detect: bool
    owner: Optional[str]
    fmt: str
    ext: str
    job_dir: Path
    status: str = "running"  # running | completed | empty | partial | cancelled | error
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    started_at: str = field(default_factory=_utc_now_iso)
    finished_at: Optional[str] = None
    created_mono: float = field(default_factory=time.monotonic)
    finished_mono: Optional[float] = None
    seen_pages: Set[int] = field(default_factory=set)
    deleted_pages: Set[int] = field(default_factory=set)
    cancel_requested: bool = False
    timed_out: bool = False
    proc: Optional[subprocess.Popen[str]] = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def page_path(self, page_no: int) -> Path:
        return self.job_dir / f"page_{page_no:04d}.{self.ext}"

    def available_pages_locked(self) -> List[int]:
        pages: List[int] = []
        for n in sorted(self.seen_pages - self.deleted_pages):
            p = self.page_path(n)
            if p.is_file():
                pages.append(n)
        return pages

    def to_dict(self) -> Dict[str, Any]:
        with self.lock:
            avail = self.available_pages_locked()
            return {
                "job_id": self.job_id,
                "status": self.status,
                "device": self.device,
                "source": self.source,
                "dpi": self.dpi,
                "color_mode": self.color_mode,
                "page_size": self.page_size,
                "format": self.fmt,
                "owner": self.owner,
                "pages_scanned": len(self.seen_pages),
                "available_pages": avail,
                "error_code": self.error_code,
                "error_message": self.error_message,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
            }


class GatewayState:
    def __init__(self) -> None:
        self._state_lock = threading.Lock()
        self._discovery_lock = threading.Lock()
        self._active_job_id: Optional[str] = None
        self._jobs: Dict[str, ScanJob] = {}
        self._cached_devices: List[Dict[str, str]] = []
        self._cached_devices_mono: float = 0.0
        self._stop_event = threading.Event()
        self._sweeper_thread: Optional[threading.Thread] = None

    def start_background(self) -> None:
        SCAN_TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.sweep_expired()
        if self._sweeper_thread is None or not self._sweeper_thread.is_alive():
            self._stop_event.clear()
            self._sweeper_thread = threading.Thread(
                target=self._sweeper_loop,
                name="inut-scan-ttl-sweeper",
                daemon=True,
            )
            self._sweeper_thread.start()

    def stop_background(self) -> None:
        self._stop_event.set()
        active = self.get_active_job()
        if active is not None:
            self.cancel_job(active.job_id)

    def _sweeper_loop(self) -> None:
        while not self._stop_event.wait(SWEEP_INTERVAL_SEC):
            try:
                self.sweep_expired()
            except Exception as exc:
                logger.warning("TTL sweep error: %s", exc)

    def sweep_expired(self) -> int:
        now_mono = time.monotonic()
        now_wall = time.time()
        removed = 0

        with self._state_lock:
            active_id = self._active_job_id
            stale_ids = [
                jid
                for jid, job in self._jobs.items()
                if jid != active_id
                and job.finished_mono is not None
                and (now_mono - job.finished_mono) > JOB_TTL_SEC
            ]
            for jid in stale_ids:
                job = self._jobs.pop(jid, None)
                if job and job.job_dir.exists():
                    shutil.rmtree(job.job_dir, ignore_errors=True)
                    removed += 1
            known_dirs = {j.job_dir.name for j in self._jobs.values()}

        if SCAN_TMP_ROOT.exists():
            for child in SCAN_TMP_ROOT.iterdir():
                if not child.is_dir():
                    continue
                if child.name == active_id or child.name in known_dirs:
                    continue
                try:
                    age = now_wall - child.stat().st_mtime
                    if age > JOB_TTL_SEC:
                        shutil.rmtree(child, ignore_errors=True)
                        removed += 1
                except OSError:
                    pass
        return removed

    def get_active_job(self) -> Optional[ScanJob]:
        with self._state_lock:
            if not self._active_job_id:
                return None
            return self._jobs.get(self._active_job_id)

    def get_job(self, job_id: str) -> Optional[ScanJob]:
        if not SAFE_JOB_ID_RE.match(job_id):
            return None
        with self._state_lock:
            return self._jobs.get(job_id)

    def get_devices(self, *, refresh: bool = False) -> tuple[List[Dict[str, str]], Optional[ScanJob], bool]:
        """Return (devices, active_job, is_busy). Never invokes `scanimage -f` while scanner is busy."""
        with self._state_lock:
            is_busy = self._active_job_id is not None
            active_job = self._jobs.get(self._active_job_id) if self._active_job_id else None
            cached = list(self._cached_devices)
            cache_age = time.monotonic() - self._cached_devices_mono

        if is_busy:
            return cached, active_job, True

        if cached and not refresh and cache_age < DEVICE_CACHE_TTL_SEC:
            return cached, None, False

        with self._discovery_lock:
            with self._state_lock:
                is_busy = self._active_job_id is not None
                active_job = self._jobs.get(self._active_job_id) if self._active_job_id else None
                if is_busy:
                    return list(self._cached_devices), active_job, True
                if (
                    self._cached_devices
                    and not refresh
                    and (time.monotonic() - self._cached_devices_mono) < DEVICE_CACHE_TTL_SEC
                ):
                    return list(self._cached_devices), None, False

            found = _probe_sane_devices()
            with self._state_lock:
                self._cached_devices = found
                self._cached_devices_mono = time.monotonic()
                is_busy = self._active_job_id is not None
                active_job = self._jobs.get(self._active_job_id) if self._active_job_id else None
            return found, active_job, is_busy

    def start_job(self, req: "CreateJobRequest") -> tuple[Optional[ScanJob], Optional[JSONResponse]]:
        # Claim active slot atomically
        job_id = uuid.uuid4().hex
        with self._state_lock:
            if self._active_job_id is not None:
                active = self._jobs.get(self._active_job_id)
                pages_scanned = len(active.seen_pages) if active else 0
                owner = active.owner if active else None
                return None, JSONResponse(
                    status_code=409,
                    content={
                        "detail": "Scanner is busy with an active job",
                        "active_job_id": self._active_job_id,
                        "active_job_owner": owner,
                        "pages_scanned": pages_scanned,
                    },
                )
            # Reserve slot during device discovery so concurrent requests get 409 immediately
            self._active_job_id = job_id

        try:
            device = (req.device or "").strip()
            if device:
                if device.startswith("-") or not SAFE_DEVICE_RE.match(device):
                    raise HTTPException(status_code=400, detail="Invalid scanner device identifier")
            else:
                # Resolve dynamically (never hardcode libusb:001:002)
                with self._state_lock:
                    cached = list(self._cached_devices)
                    cache_fresh = bool(cached) and (time.monotonic() - self._cached_devices_mono) < DEVICE_CACHE_TTL_SEC
                if not cache_fresh:
                    found = _probe_sane_devices()
                    with self._state_lock:
                        self._cached_devices = found
                        self._cached_devices_mono = time.monotonic()
                    cached = found
                device = _pick_default_device(cached) or ""
                if not device:
                    raise HTTPException(status_code=503, detail="No SANE scanner device detected")

            SCAN_TMP_ROOT.mkdir(parents=True, exist_ok=True)
            job_dir = SCAN_TMP_ROOT / job_id
            job_dir.mkdir(parents=True, exist_ok=True)
            os.chmod(job_dir, 0o700)

            cmd, fmt, ext = _build_scanimage_cmd(
                device=device,
                source=req.source,
                dpi=req.dpi,
                color_mode=req.color_mode,
                page_size=req.page_size,
                double_feed_detect=req.double_feed_detect,
                job_dir=job_dir,
            )

            job = ScanJob(
                job_id=job_id,
                device=device,
                source=req.source,
                dpi=req.dpi,
                color_mode=req.color_mode,
                page_size=req.page_size,
                double_feed_detect=req.double_feed_detect,
                owner=(req.owner or "").strip() or None,
                fmt=fmt,
                ext=ext,
                job_dir=job_dir,
            )

            with self._state_lock:
                self._jobs[job_id] = job

            worker = threading.Thread(
                target=self._run_job_worker,
                args=(job, cmd),
                name=f"scan-job-{job_id[:8]}",
                daemon=True,
            )
            worker.start()
            return job, None
        except Exception:
            with self._state_lock:
                if self._active_job_id == job_id:
                    self._active_job_id = None
                self._jobs.pop(job_id, None)
            raise

    def _run_job_worker(self, job: ScanJob, cmd: List[str]) -> None:
        stderr_chunks: List[str] = []
        last_activity = [time.monotonic()]
        is_adf = job.source in ("adf_duplex", "adf_simplex")

        def _record_page_path(path_str: str) -> None:
            name = Path(path_str.strip()).name
            m = PAGE_FILE_RE.match(name)
            if not m:
                return
            page_no = int(m.group(1))
            full_path = job.page_path(page_no)
            if full_path.is_file() and full_path.stat().st_size > 0:
                with job.lock:
                    if page_no not in job.seen_pages:
                        job.seen_pages.add(page_no)
                        last_activity[0] = time.monotonic()

        def _stderr_reader(pipe: Any) -> None:
            total = 0
            try:
                for line in pipe:
                    last_activity[0] = time.monotonic()
                    if total < 4096:
                        stderr_chunks.append(line)
                        total += len(line)
            except Exception:
                pass
            finally:
                try:
                    pipe.close()
                except Exception:
                    pass

        proc: Optional[subprocess.Popen[str]] = None
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                start_new_session=True,
            )
            with job.lock:
                job.proc = proc

            err_thread = threading.Thread(target=_stderr_reader, args=(proc.stderr,), daemon=True)
            err_thread.start()

            def _watchdog() -> None:
                while proc.poll() is None:
                    with job.lock:
                        cancelled = job.cancel_requested
                    if cancelled:
                        _terminate_process_group(proc)
                        return
                    if (time.monotonic() - last_activity[0]) > JOB_INACTIVITY_TIMEOUT_SEC:
                        with job.lock:
                            job.timed_out = True
                        logger.warning("Scan job %s timed out after %ss inactivity", job.job_id, JOB_INACTIVITY_TIMEOUT_SEC)
                        _terminate_process_group(proc)
                        return
                    time.sleep(0.5)

            wd_thread = threading.Thread(target=_watchdog, daemon=True)
            wd_thread.start()

            if proc.stdout is not None:
                for line in proc.stdout:
                    text = line.strip()
                    if text:
                        last_activity[0] = time.monotonic()
                        _record_page_path(text)
                try:
                    proc.stdout.close()
                except Exception:
                    pass

            rc = proc.wait()
            err_thread.join(timeout=2.0)
            wd_thread.join(timeout=1.0)

            # Final reconciliation with files on disk (especially flatbed single-page capture)
            if job.job_dir.exists():
                for child in sorted(job.job_dir.iterdir()):
                    if child.is_file() and child.stat().st_size > 0:
                        _record_page_path(child.name)

            stderr_text = "".join(stderr_chunks).strip()
            stderr_lower = stderr_text.lower()
            # Filter out benign rounding notices from scanimage
            meaningful_err_lines = [
                ln.strip()
                for ln in stderr_text.splitlines()
                if ln.strip() and not ln.strip().startswith("scanimage: rounded value of")
            ]
            err_summary = " | ".join(meaningful_err_lines[-4:]) if meaningful_err_lines else None

            with job.lock:
                pages_count = len(job.seen_pages)
                if job.cancel_requested:
                    job.status = "cancelled"
                    job.error_code = "cancelled"
                    job.error_message = "Scan cancelled by user"
                elif job.timed_out:
                    job.status = "partial" if pages_count >= 1 else "error"
                    job.error_code = "timeout"
                    job.error_message = f"Scanner inactive for {int(JOB_INACTIVITY_TIMEOUT_SEC)}s"
                elif rc == 0:
                    if pages_count >= 1:
                        job.status = "completed"
                    elif not is_adf or "too few scanlines" in stderr_lower or "error during device i/o" in stderr_lower:
                        job.status = "error"
                        job.error_code = "hardware_io_error"
                        job.error_message = err_summary or "Scanner returned 0 bytes (check power/lock/cover)"
                    else:
                        job.status = "empty"
                        job.error_code = "no_docs"
                        job.error_message = err_summary or "No pages were scanned"
                elif rc == 7 or ("out of documents" in stderr_lower and pages_count == 0):
                    if pages_count >= 1:
                        job.status = "completed"
                    else:
                        job.status = "empty"
                        job.error_code = "no_docs"
                        job.error_message = err_summary or "Document feeder out of documents"
                elif rc in (6, 8) or any(k in stderr_lower for k in ("jammed", "cover open", "double feed")):
                    job.status = "partial" if pages_count >= 1 else "error"
                    job.error_code = "jam_or_cover"
                    job.error_message = err_summary or f"Scanner feeder jam or cover open (exit {rc})"
                elif rc == 3:
                    job.status = "partial" if pages_count >= 1 else "error"
                    job.error_code = "device_busy"
                    job.error_message = err_summary or "Scanner device is busy"
                elif rc == 9 or "error during device i/o" in stderr_lower:
                    job.status = "partial" if pages_count >= 1 else "error"
                    job.error_code = "hardware_io_error"
                    job.error_message = (
                        err_summary
                        or "Scanner device I/O or mechanical/optical error (check scanner power, lock switch, and ADF cover)"
                    )
                else:
                    job.status = "partial" if pages_count >= 1 else "error"
                    job.error_code = f"scanimage_exit_{rc}"
                    job.error_message = err_summary or f"scanimage exited with code {rc}"
                # Clean up empty 0-byte artifact on flatbed/ADF failure
                if not is_adf and pages_count == 0:
                    p1 = job.page_path(1)
                    if p1.exists() and p1.stat().st_size == 0:
                        try:
                            p1.unlink()
                        except OSError:
                            pass
                job.finished_at = _utc_now_iso()
                job.finished_mono = time.monotonic()
                job.proc = None
        except Exception as exc:
            logger.exception("Unhandled error in scan worker %s", job.job_id)
            with job.lock:
                job.status = "partial" if len(job.seen_pages) >= 1 else "error"
                job.error_code = "internal_error"
                job.error_message = str(exc)
                job.finished_at = _utc_now_iso()
                job.finished_mono = time.monotonic()
                job.proc = None
        finally:
            if proc is not None and proc.poll() is None:
                _terminate_process_group(proc)
            with self._state_lock:
                if self._active_job_id == job.job_id:
                    self._active_job_id = None

    def cancel_job(self, job_id: str) -> Optional[ScanJob]:
        job = self.get_job(job_id)
        if job is None:
            return None
        with job.lock:
            job.cancel_requested = True
            proc = job.proc
        if proc is not None:
            _terminate_process_group(proc)
            # Give worker thread a moment to finalize status & release lock
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                with job.lock:
                    if job.finished_at is not None:
                        break
                time.sleep(0.05)
        return job

    def delete_job(self, job_id: str) -> bool:
        job = self.get_job(job_id)
        if job is None:
            return False
        if job.status == "running":
            self.cancel_job(job_id)
        with self._state_lock:
            self._jobs.pop(job_id, None)
            if self._active_job_id == job_id:
                self._active_job_id = None
        if job.job_dir.exists():
            shutil.rmtree(job.job_dir, ignore_errors=True)
        return True


class CreateJobRequest(BaseModel):
    device: Optional[str] = None
    source: str = "adf_duplex"
    dpi: int = 300
    color_mode: str = "color"
    page_size: str = "a4"
    double_feed_detect: bool = True
    owner: Optional[str] = None


state = GatewayState()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    state.start_background()
    try:
        yield
    finally:
        state.stop_background()


app = FastAPI(title="iNut Scanner Gateway", version=VERSION, lifespan=lifespan)


@app.get("/health")
def health() -> Dict[str, Any]:
    return {
        "ok": True,
        "service": SERVICE_NAME,
        "version": VERSION,
    }


@app.get("/api/status", dependencies=[Depends(require_bearer)])
def api_status(refresh: bool = Query(default=False)) -> Dict[str, Any]:
    devices, active_job, is_busy = state.get_devices(refresh=refresh)
    default_dev = _pick_default_device(devices)
    return {
        "ok": True,
        "devices": devices,
        "default_device": default_dev,
        "busy": is_busy,
        "active_job_id": active_job.job_id if active_job else None,
        "active_job_owner": active_job.owner if active_job else None,
        "uptime_sec": round(time.monotonic() - START_MONO, 1),
        "tmpfs_free_mb": _tmpfs_free_mb(),
    }


@app.post("/api/jobs", dependencies=[Depends(require_bearer)])
def api_create_job(req: CreateJobRequest):
    if req.source not in VALID_SOURCES:
        raise HTTPException(status_code=400, detail=f"Invalid source: {req.source}")
    if req.color_mode not in VALID_COLOR_MODES:
        raise HTTPException(status_code=400, detail=f"Invalid color_mode: {req.color_mode}")
    if req.page_size not in PAGE_SIZES_MM:
        raise HTTPException(status_code=400, detail=f"Invalid page_size: {req.page_size}")
    if not (50 <= int(req.dpi) <= 600):
        raise HTTPException(status_code=400, detail="dpi must be between 50 and 600")

    job, conflict_resp = state.start_job(req)
    if conflict_resp is not None:
        return conflict_resp
    assert job is not None
    return job.to_dict()


@app.get("/api/jobs/{job_id}", dependencies=[Depends(require_bearer)])
def api_get_job(job_id: str) -> Dict[str, Any]:
    job = state.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.to_dict()


@app.get("/api/jobs/{job_id}/pages/{page_no}", dependencies=[Depends(require_bearer)])
def api_get_page(job_id: str, page_no: int):
    if page_no < 1:
        raise HTTPException(status_code=400, detail="Invalid page number")
    job = state.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    with job.lock:
        if page_no not in job.seen_pages or page_no in job.deleted_pages:
            raise HTTPException(status_code=404, detail="Page not available")
        path = job.page_path(page_no)
        fmt = job.fmt
        dpi = job.dpi
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Page file not found")
    media_type = "image/png" if fmt == "png" else "image/jpeg"
    return FileResponse(
        path=str(path),
        media_type=media_type,
        headers={
            "X-Page-Format": fmt,
            "X-Page-Dpi": str(dpi),
            "Cache-Control": "no-store",
        },
    )


@app.delete("/api/jobs/{job_id}/pages/{page_no}", dependencies=[Depends(require_bearer)])
def api_delete_page(job_id: str, page_no: int) -> Dict[str, Any]:
    if page_no < 1:
        raise HTTPException(status_code=400, detail="Invalid page number")
    job = state.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    deleted = False
    with job.lock:
        path = job.page_path(page_no)
        job.deleted_pages.add(page_no)
        if path.is_file():
            try:
                path.unlink()
                deleted = True
            except OSError:
                pass
    return {"ok": True, "job_id": job_id, "page_no": page_no, "deleted": deleted}


@app.post("/api/jobs/{job_id}/cancel", dependencies=[Depends(require_bearer)])
def api_cancel_job(job_id: str) -> Dict[str, Any]:
    job = state.cancel_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"ok": True, "job_id": job.job_id, "status": job.status}


@app.delete("/api/jobs/{job_id}", dependencies=[Depends(require_bearer)])
def api_delete_job(job_id: str) -> Dict[str, Any]:
    deleted = state.delete_job(job_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"ok": True, "job_id": job_id, "deleted": True}
