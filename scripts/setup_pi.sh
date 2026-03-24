#!/bin/bash
# First-run setup for eki-pi on Raspberry Pi
# Usage: ssh spitfire@raspi-zero.local 'bash -s' < scripts/setup_pi.sh
set -euo pipefail

APP_DIR="$HOME/eki-pi"

echo "=== eki-pi Pi setup (user: $USER, dir: $APP_DIR) ==="

# System dependencies
echo "Installing system packages..."
sudo apt-get update -qq
sudo apt-get install -y -qq \
    python3-pygame \
    libsdl2-mixer-2.0-0 \
    alsa-utils

# Install uv
if ! command -v uv &>/dev/null; then
    echo "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
fi

# Configure USB speaker as default ALSA device
echo "Configuring ALSA for USB speaker..."
USB_CARD=$(aplay -l 2>/dev/null | grep -i usb | head -1 | sed 's/card \([0-9]*\):.*/\1/' || true)
if [ -n "$USB_CARD" ]; then
    cat > "$HOME/.asoundrc" << ALSA
defaults.pcm.card ${USB_CARD}
defaults.ctl.card ${USB_CARD}
ALSA
    echo "USB speaker set as default (card ${USB_CARD})"
else
    echo "WARNING: No USB audio device found. Plug in speaker and re-run."
fi

# Create project directory and sounds folder
mkdir -p "$APP_DIR/sounds"

# Generate systemd service for this user
cat > /tmp/eki-pi.service << SVC
[Unit]
Description=eki-pi Model Railway Sound Service
After=network.target sound.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$APP_DIR
ExecStart=$HOME/.local/bin/uv run python -m app
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
SVC

echo "Installing systemd service..."
sudo cp /tmp/eki-pi.service /etc/systemd/system/
rm /tmp/eki-pi.service
sudo systemctl daemon-reload
sudo systemctl enable eki-pi

echo "=== Setup complete ==="
echo "Deploy with: ./scripts/deploy.sh"
echo "Then: sudo systemctl start eki-pi"
