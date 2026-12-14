"""Unit tests for edge/inut-scan-gateway/server.py (cold-wake retry & hardware sensors)."""
from __future__ import annotations

import importlib.util
import io
import logging
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, List, Optional

import pytest

GATEWAY_SERVER_PATH = Path(__file__).resolve().parents[2] / "edge" / "inut-scan-gateway" / "server.py"

SAMPLE_FUJITSU_SENSORS_STDOUT = """
Output format is not set, using pnm as a default.
  Sensors:
    --top-edge[=(yes|no)] [no] [hardware]
        Paper is pulled partly into ADF
    --page-loaded[=(yes|no)] [no] [hardware]
        Page loaded
    --omr-df[=(yes|no)] [no] [hardware]
        OMR or double feed detected
    --cover-open[=(yes|no)] [yes] [hardware]
        Cover open
    --power-save[=(yes|no)] [no] [hardware]
        Scanner in power saving mode
    --double-feed[=(yes|no)] [no] [hardware]
        Double feed detected
    --error-code <int> [80] [hardware]
        Hardware error code
    --skew-angle <int> [0] [hardware]
        Requires black background for scanning
"""


def _load_gateway_module() -> ModuleType:
    mod_name = "inut_scan_gateway_server"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, str(GATEWAY_SERVER_PATH))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


class _FakePopen:
    def __init__(
        self,
        *,
        rc: int,
        stdout_text: str = "",
        stderr_text: str = "",
        on_start: Optional[Callable[[], None]] = None,
        delay_sec: float = 0.0,
    ) -> None:
        self.pid = 999999
        self._rc = rc
        self._exited = False
        self._delay_sec = delay_sec
        if on_start is not None:
            on_start()
        self.stdout = io.StringIO(stdout_text)
        self.stderr = io.StringIO(stderr_text)

    def poll(self) -> Optional[int]:
        return self._rc if self._exited else None

    def wait(self, timeout: Optional[float] = None) -> int:
        if self._delay_sec > 0:
            time.sleep(self._delay_sec)
        self._exited = True
        return self._rc

    def terminate(self) -> None:
        self._exited = True

    def kill(self) -> None:
        self._exited = True


def _make_job(gw: ModuleType, tmp_path: Path, *, source: str = "adf_duplex") -> Any:
    job_dir = tmp_path / "job_dir"
    job_dir.mkdir(parents=True, exist_ok=True)
    return gw.ScanJob(
        job_id="a1b2c3d4e5f60718",
        device="fujitsu:fi-6230dj:8318",
        source=source,
        dpi=300,
        color_mode="color",
        page_size="a4",
        double_feed_detect=True,
        owner="tester",
        fmt="jpeg",
        ext="jpg",
        job_dir=job_dir,
    )


def test_parse_and_format_hardware_sensors():
    gw = _load_gateway_module()
    assert gw.VERSION == "1.0.2"
    parsed = gw._parse_hardware_sensors(SAMPLE_FUJITSU_SENSORS_STDOUT)
    assert parsed == {
        "page-loaded": "no",
        "omr-df": "no",
        "cover-open": "yes",
        "power-save": "no",
        "double-feed": "no",
        "error-code": "0x50",
    }
    flags_adf = gw._format_sensor_flags(parsed, is_adf=True)
    assert flags_adf == "cover-open=yes, error-code=0x50, page-loaded=no"
    flags_flatbed = gw._format_sensor_flags(parsed, is_adf=False)
    assert flags_flatbed == "cover-open=yes, error-code=0x50"

    # Ultrasonic double-feed / plastic-card stop surfaces omr-df=yes clearly
    omr_stdout = (
        "    --page-loaded[=(yes|no)] [yes] [hardware]\n"
        "    --omr-df[=(yes|no)] [yes] [hardware]\n"
        "    --cover-open[=(yes|no)] [no] [hardware]\n"
        "    --double-feed[=(yes|no)] [no] [hardware]\n"
        "    --error-code <int> [0] [hardware]\n"
    )
    parsed_omr = gw._parse_hardware_sensors(omr_stdout)
    assert parsed_omr["omr-df"] == "yes"
    assert gw._format_sensor_flags(parsed_omr, is_adf=True) == "omr-df=yes"

    # Zero error-code and all-no sensors produce no noisy flags on flatbed
    clean_sensors = {
        "page-loaded": "no",
        "omr-df": "no",
        "cover-open": "no",
        "power-save": "no",
        "double-feed": "no",
        "error-code": "0",
    }
    assert gw._format_sensor_flags(clean_sensors, is_adf=False) is None
    assert gw._format_sensor_flags(clean_sensors, is_adf=True) == "page-loaded=no"


def test_wake_retry_succeeds_on_attempt_2(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture):
    """Attempt 1 returns rc=9 (cold-wake I/O error, 0 pages) -> cleans 0-byte file, sleeps, retries -> Attempt 2 succeeds with 2 pages."""
    gw = _load_gateway_module()
    monkeypatch.setattr(gw, "WAKE_RETRY_MAX", 1)
    monkeypatch.setattr(gw, "WAKE_RETRY_DELAY_SEC", 0.05)

    state = gw.GatewayState()
    job = _make_job(gw, tmp_path, source="adf_duplex")
    state._jobs[job.job_id] = job
    state._active_job_id = job.job_id

    calls: List[int] = []
    sensor_calls: List[str] = []

    def fake_popen(cmd: List[str], **kwargs: Any) -> _FakePopen:
        attempt = len(calls) + 1
        calls.append(attempt)
        if attempt == 1:
            # Leave behind a 0-byte file to verify cleanup before retry
            (job.job_dir / "page_0001.jpg").write_bytes(b"")
            return _FakePopen(
                rc=9,
                stderr_text="scanimage: sane_start: Error during device I/O\n",
            )
        # Attempt 2: verify 0-byte artifact was cleaned before retry
        assert not (job.job_dir / "page_0001.jpg").exists()

        def write_two_pages() -> None:
            (job.job_dir / "page_0001.jpg").write_bytes(b"\xff\xd8\xff\xe0page1")
            (job.job_dir / "page_0002.jpg").write_bytes(b"\xff\xd8\xff\xe0page2")

        return _FakePopen(
            rc=0,
            stdout_text=f"{job.job_dir}/page_0001.jpg\n{job.job_dir}/page_0002.jpg\n",
            on_start=write_two_pages,
        )

    def fake_sensors(device: str, timeout: float = 5.0) -> dict[str, Any]:
        sensor_calls.append(device)
        return {}

    monkeypatch.setattr(gw.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(gw, "_read_hardware_sensors", fake_sensors)

    with caplog.at_level(logging.WARNING, logger=gw.SERVICE_NAME):
        state._run_job_worker(job, ["scanimage", "-d", job.device])

    assert calls == [1, 2]
    assert sensor_calls == []
    assert state._active_job_id is None
    data = job.to_dict()
    assert data["status"] == "completed"
    assert data["pages_scanned"] == 2
    assert data["available_pages"] == [1, 2]
    assert data["error_code"] is None
    assert "sensors" not in data
    assert any("Scanner cold-wake I/O error on attempt 1" in rec.message for rec in caplog.records)


def test_no_retry_when_pages_already_scanned(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Does NOT retry if pages_count >= 1 (e.g. jam/IO error after page 1 -> status='partial' immediately)."""
    gw = _load_gateway_module()
    monkeypatch.setattr(gw, "WAKE_RETRY_MAX", 2)
    monkeypatch.setattr(gw, "WAKE_RETRY_DELAY_SEC", 0.05)

    state = gw.GatewayState()
    job = _make_job(gw, tmp_path, source="adf_duplex")
    state._jobs[job.job_id] = job
    state._active_job_id = job.job_id

    calls: List[int] = []

    def fake_popen(cmd: List[str], **kwargs: Any) -> _FakePopen:
        calls.append(len(calls) + 1)

        def write_one_page() -> None:
            (job.job_dir / "page_0001.jpg").write_bytes(b"\xff\xd8\xff\xe0page1")

        return _FakePopen(
            rc=6,
            stdout_text=f"{job.job_dir}/page_0001.jpg\n",
            stderr_text="scanimage: sane_start: Document feeder jammed\n",
            on_start=write_one_page,
        )

    def fake_run(cmd: List[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert cmd == ["scanimage", "-d", job.device, "-A"]
        assert kwargs.get("timeout") == 5.0
        assert job.proc is None  # scanimage must have exited before sensor probe
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout="    --double-feed[=(yes|no)] [yes] [hardware]\n    --error-code <int> [80] [hardware]\n",
            stderr="",
        )

    monkeypatch.setattr(gw.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(gw.subprocess, "run", fake_run)

    state._run_job_worker(job, ["scanimage", "-d", job.device])

    assert calls == [1]
    assert state._active_job_id is None
    data = job.to_dict()
    assert data["status"] == "partial"
    assert data["pages_scanned"] == 1
    assert data["available_pages"] == [1]
    assert data["error_code"] == "jam_or_cover"
    assert "double-feed=yes" in (data["error_message"] or "")
    assert "error-code=0x50" in (data["error_message"] or "")
    assert data["sensors"] == {"double-feed": "yes", "error-code": "0x50"}


def test_no_retry_when_cancel_requested(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Does NOT retry if cancel_requested=True (both during attempt 1 and mid-retry-sleep)."""
    gw = _load_gateway_module()
    monkeypatch.setattr(gw, "WAKE_RETRY_MAX", 2)
    monkeypatch.setattr(gw, "WAKE_RETRY_DELAY_SEC", 2.0)

    # Case A: cancel_requested becomes True before/during attempt 1
    state_a = gw.GatewayState()
    job_a = _make_job(gw, tmp_path / "case_a", source="adf_duplex")
    state_a._jobs[job_a.job_id] = job_a
    state_a._active_job_id = job_a.job_id

    calls_a: List[int] = []

    def fake_popen_a(cmd: List[str], **kwargs: Any) -> _FakePopen:
        calls_a.append(len(calls_a) + 1)

        def trigger_cancel() -> None:
            with job_a.lock:
                job_a.cancel_requested = True

        return _FakePopen(
            rc=9,
            stderr_text="scanimage: sane_start: Error during device I/O\n",
            on_start=trigger_cancel,
        )

    monkeypatch.setattr(gw.subprocess, "Popen", fake_popen_a)
    state_a._run_job_worker(job_a, ["scanimage", "-d", job_a.device])

    assert calls_a == [1]
    assert state_a._active_job_id is None
    assert job_a.status == "cancelled"
    assert job_a.error_code == "cancelled"

    # Case B: cancel_requested arrives during the wake-retry delay -> aborts sleep early, no attempt 2
    state_b = gw.GatewayState()
    job_b = _make_job(gw, tmp_path / "case_b", source="adf_duplex")
    state_b._jobs[job_b.job_id] = job_b
    state_b._active_job_id = job_b.job_id

    calls_b: List[int] = []
    entered_attempt_1 = threading.Event()

    def fake_popen_b(cmd: List[str], **kwargs: Any) -> _FakePopen:
        calls_b.append(len(calls_b) + 1)
        entered_attempt_1.set()
        return _FakePopen(
            rc=9,
            stderr_text="scanimage: sane_start: Error during device I/O\n",
        )

    monkeypatch.setattr(gw.subprocess, "Popen", fake_popen_b)

    t0 = time.monotonic()
    worker = threading.Thread(target=state_b._run_job_worker, args=(job_b, ["scanimage", "-d", job_b.device]))
    worker.start()
    assert entered_attempt_1.wait(timeout=2.0)
    time.sleep(0.05)
    state_b.cancel_job(job_b.job_id)
    worker.join(timeout=2.0)
    elapsed = time.monotonic() - t0

    assert not worker.is_alive()
    assert calls_b == [1]
    assert elapsed < 1.0  # aborted 2.0s retry sleep early
    assert state_b._active_job_id is None
    assert job_b.status == "cancelled"
    assert job_b.error_code == "cancelled"


def test_exhausted_retry_transitions_to_error_with_sensors_and_releases_lock(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """When attempt 2 also returns rc=9, job transitions cleanly to error/hardware_io_error with sensors and releases _active_job_id."""
    gw = _load_gateway_module()
    monkeypatch.setattr(gw, "WAKE_RETRY_MAX", 1)
    monkeypatch.setattr(gw, "WAKE_RETRY_DELAY_SEC", 0.05)

    state = gw.GatewayState()
    job = _make_job(gw, tmp_path, source="adf_duplex")
    state._jobs[job.job_id] = job
    state._active_job_id = job.job_id

    calls: List[int] = []
    sensor_invoked_after_exit: List[bool] = []

    def fake_popen(cmd: List[str], **kwargs: Any) -> _FakePopen:
        calls.append(len(calls) + 1)
        return _FakePopen(
            rc=9,
            stderr_text="scanimage: sane_start: Error during device I/O\n",
        )

    def fake_run(cmd: List[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        sensor_invoked_after_exit.append(job.proc is None)
        assert cmd == ["scanimage", "-d", job.device, "-A"]
        assert kwargs.get("timeout") == 5.0
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout=SAMPLE_FUJITSU_SENSORS_STDOUT,
            stderr="",
        )

    monkeypatch.setattr(gw.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(gw.subprocess, "run", fake_run)

    state._run_job_worker(job, ["scanimage", "-d", job.device])

    assert calls == [1, 2]
    assert sensor_invoked_after_exit == [True]
    assert state._active_job_id is None
    data = job.to_dict()
    assert data["status"] == "error"
    assert data["error_code"] == "hardware_io_error"
    assert data["pages_scanned"] == 0
    assert data["finished_at"] is not None
    assert "cover-open=yes" in (data["error_message"] or "")
    assert "error-code=0x50" in (data["error_message"] or "")
    assert data["sensors"] == {
        "page-loaded": "no",
        "omr-df": "no",
        "cover-open": "yes",
        "power-save": "no",
        "double-feed": "no",
        "error-code": "0x50",
    }


def test_omr_df_sensor_surfaces_in_error_message_and_sensors(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Ultrasonic double-feed / plastic-card stop sets omr-df=yes in sensors and error_message."""
    gw = _load_gateway_module()
    monkeypatch.setattr(gw, "WAKE_RETRY_MAX", 0)

    state = gw.GatewayState()
    job = _make_job(gw, tmp_path, source="adf_duplex")
    state._jobs[job.job_id] = job
    state._active_job_id = job.job_id

    def fake_popen(cmd: List[str], **kwargs: Any) -> _FakePopen:
        return _FakePopen(
            rc=6,
            stderr_text="scanimage: sane_start: Document feeder jammed\n",
        )

    def fake_run(cmd: List[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout=(
                "    --page-loaded[=(yes|no)] [yes] [hardware]\n"
                "    --omr-df[=(yes|no)] [yes] [hardware]\n"
                "    --double-feed[=(yes|no)] [no] [hardware]\n"
                "    --error-code <int> [0] [hardware]\n"
            ),
            stderr="",
        )

    monkeypatch.setattr(gw.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(gw.subprocess, "run", fake_run)

    state._run_job_worker(job, ["scanimage", "-d", job.device])

    data = job.to_dict()
    assert data["status"] == "error"
    assert data["error_code"] == "jam_or_cover"
    assert "omr-df=yes" in (data["error_message"] or "")
    assert data["sensors"]["omr-df"] == "yes"


def test_flatbed_too_few_scanlines_retries_and_recovers(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Flatbed rc=0 + 'too few scanlines' + 0-byte output file triggers wake retry and succeeds on attempt 2."""
    gw = _load_gateway_module()
    monkeypatch.setattr(gw, "WAKE_RETRY_MAX", 1)
    monkeypatch.setattr(gw, "WAKE_RETRY_DELAY_SEC", 0.05)

    state = gw.GatewayState()
    job = _make_job(gw, tmp_path, source="flatbed")
    state._jobs[job.job_id] = job
    state._active_job_id = job.job_id

    calls: List[int] = []

    def fake_popen(cmd: List[str], **kwargs: Any) -> _FakePopen:
        attempt = len(calls) + 1
        calls.append(attempt)
        if attempt == 1:
            (job.job_dir / "page_0001.jpg").write_bytes(b"")
            return _FakePopen(
                rc=0,
                stderr_text="scanimage: WARNING: read too few scanlines\n",
            )
        assert not (job.job_dir / "page_0001.jpg").exists()

        def write_flatbed_page() -> None:
            (job.job_dir / "page_0001.jpg").write_bytes(b"\xff\xd8\xff\xe0flatbed_ok")

        return _FakePopen(rc=0, on_start=write_flatbed_page)

    monkeypatch.setattr(gw.subprocess, "Popen", fake_popen)
    state._run_job_worker(job, ["scanimage", "-d", job.device])

    assert calls == [1, 2]
    assert state._active_job_id is None
    assert job.status == "completed"
    assert len(job.seen_pages) == 1
