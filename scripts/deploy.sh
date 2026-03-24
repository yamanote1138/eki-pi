#!/bin/bash
# Deploy eki-pi to Raspberry Pi
# Usage: ./scripts/deploy.sh [user@host]
set -euo pipefail

PI_HOST="${1:-spitfire@raspi-zero.local}"
PI_USER="${PI_HOST%%@*}"
PI_PATH="/home/${PI_USER}/eki-pi"

echo "=== Deploying to ${PI_HOST}:${PI_PATH} ==="

rsync -avz --delete \
    --exclude='.git' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='.venv' \
    --exclude='sounds/*' \
    --exclude='!sounds/.gitkeep' \
    ./ "${PI_HOST}:${PI_PATH}/"

echo "=== Syncing dependencies ==="
ssh "${PI_HOST}" "cd ${PI_PATH} && \
    export PATH=\$HOME/.local/bin:\$PATH && \
    uv sync --no-dev"

echo "=== Restarting service ==="
ssh "${PI_HOST}" "sudo systemctl restart eki-pi"

echo "=== Deploy complete ==="
echo "Status: ssh ${PI_HOST} 'sudo systemctl status eki-pi'"
echo "Logs:   ssh ${PI_HOST} 'journalctl -u eki-pi -f'"
echo "Test:   curl http://raspi-zero.local:8000/api/list"
