# `inut-scan-gateway` — AArch64 Edge SANE HTTP Bridge

Lightweight FastAPI HTTP bridge for USB SANE document scanners attached to an iNut AArch64 Linux box (e.g. **Fujitsu fi-6230dj**, USB `04c5:1150` on `77.88.207.29`).

## Architecture
- **Runtime**: Native Ubuntu 24.04 `arm64` apt packages only (`sane-utils`, `libsane1`, `python3-fastapi`, `python3-uvicorn`, `python3-pil`).
- **Transport & Boot Safety**: Systemd socket activation (`inut-scan-gateway.socket`) with `ListenStream=77.88.207.29:14129` and `FreeBind=true` so boot / `tinc@inut` restarts never hit `Errno 99` and LAN `wlan0` is never exposed.
- **Auth**: `Authorization: Bearer <token>` loaded from `/etc/inut-scan-gateway/env` (`0600`, auto-generated 32-byte hex by `deploy.sh`). `GET /health` is unauthenticated and returns no secrets.
- **Tmpfs Storage**: Page buffers live under `/tmp/inut-scan/<job_id>/` (`2.0 GiB tmpfs`), deleted immediately upon backend `DELETE /api/jobs/{id}/pages/{n}` ACK, with a 5-min background TTL sweeper removing abandoned jobs older than 30 min.

## Verified Fujitsu fi-6230dj (`fujitsu:fi-6230dj:8318`) Flags
- **Color / Gray**: `--format=jpeg` (native Q=75 with JFIF DPI metadata)
- **Lineart (1-bit)**: `--format=png` (avoids `scanimage` 8-bit JPEG expansion)
- **ADF Duplex / Simplex**: `--page-width <W> --page-height <H> -x <W> -y <H> --buffermode On --df-action Stop --df-thickness=yes` (or `--df-action Continue` when double-feed detection is off), `--batch=/tmp/inut-scan/<job>/page_%04d.<ext> --batch-print` (wrapped with `stdbuf -oL`)
- **Flatbed**: `-x <W> -y <min(H, 296.9)> --output-file /tmp/inut-scan/<job>/page_0001.<ext>`

## Endpoints
- `GET /health`
- `GET /api/status` (`?refresh=true` optional; returns cached device list while busy)
- `POST /api/jobs` (`409 Conflict` if scanner lock is held)
- `GET /api/jobs/{job_id}`
- `GET /api/jobs/{job_id}/pages/{page_no}` (`X-Page-Format`, `X-Page-Dpi`)
- `DELETE /api/jobs/{job_id}/pages/{page_no}`
- `POST /api/jobs/{job_id}/cancel`
- `DELETE /api/jobs/{job_id}`

## Deploy / Update
```bash
./edge/inut-scan-gateway/deploy.sh
```
