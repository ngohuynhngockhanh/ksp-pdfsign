#!/usr/bin/env bash
# Deploy / update inut-scan-gateway on the AArch64 scanner host (default: root@77.88.207.29).
# Idempotent: preserves existing /etc/inut-scan-gateway/env token if already generated.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_HOST="${SCAN_GATEWAY_SSH_HOST:-77.88.207.29}"
TARGET_USER="${SCAN_GATEWAY_SSH_USER:-root}"
SSH_KEY="${SCAN_GATEWAY_SSH_KEY:-/home/ksp/.ssh/id_ed25519}"
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new)
if [[ -f "$SSH_KEY" ]]; then
  SSH_OPTS+=(-i "$SSH_KEY")
fi

echo "==> Deploying inut-scan-gateway to ${TARGET_USER}@${TARGET_HOST}..."

ssh "${SSH_OPTS[@]}" "${TARGET_USER}@${TARGET_HOST}" 'mkdir -p /opt/inut-scan-gateway /etc/inut-scan-gateway && chmod 700 /etc/inut-scan-gateway'

scp "${SSH_OPTS[@]}" \
  "${SCRIPT_DIR}/server.py" \
  "${TARGET_USER}@${TARGET_HOST}:/opt/inut-scan-gateway/server.py"

scp "${SSH_OPTS[@]}" \
  "${SCRIPT_DIR}/inut-scan-gateway.socket" \
  "${SCRIPT_DIR}/inut-scan-gateway.service" \
  "${TARGET_USER}@${TARGET_HOST}:/etc/systemd/system/"

ssh "${SSH_OPTS[@]}" "${TARGET_USER}@${TARGET_HOST}" 'bash -s' <<'REMOTE'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

# Ensure required native arm64 apt packages are present
MISSING=()
for pkg in sane-utils libsane1 python3-fastapi python3-uvicorn python3-pil; do
  if ! dpkg -s "$pkg" >/dev/null 2>&1; then
    MISSING+=("$pkg")
  fi
done
if (( ${#MISSING[@]} > 0 )); then
  apt-get update -qq
  apt-get install -y -qq "${MISSING[@]}"
fi

chmod 755 /opt/inut-scan-gateway/server.py

# Generate 32-byte random Bearer token once (never overwrite existing token)
if [[ ! -s /etc/inut-scan-gateway/env ]]; then
  umask 077
  {
    printf 'SCAN_GATEWAY_TOKEN='
    openssl rand -hex 32
    printf 'SCAN_TMP_ROOT=/tmp/inut-scan\n'
  } > /etc/inut-scan-gateway/env
  chmod 600 /etc/inut-scan-gateway/env
  echo "Generated new /etc/inut-scan-gateway/env (0600)."
else
  chmod 600 /etc/inut-scan-gateway/env
  echo "Preserved existing /etc/inut-scan-gateway/env."
fi

systemctl daemon-reload
systemctl enable inut-scan-gateway.socket inut-scan-gateway.service
systemctl stop inut-scan-gateway.service || true
systemctl restart inut-scan-gateway.socket
systemctl start inut-scan-gateway.service

sleep 1
systemctl is-active inut-scan-gateway.socket inut-scan-gateway.service
ss -tlnp | grep ':14129' || true
REMOTE

echo "==> Deploy complete."
