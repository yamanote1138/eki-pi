#!/bin/bash
# First-run setup for eki-pi on Raspberry Pi
# Usage: ssh pi@raspi-zero.local 'bash -s' < scripts/setup_pi.sh
set -euo pipefail

echo "=== eki-pi Pi setup ==="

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
# Find the USB audio card number
USB_CARD=$(aplay -l 2>/dev/null | grep -i usb | head -1 | sed 's/card \([0-9]*\):.*/\1/')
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
mkdir -p /home/pi/eki-pi/sounds

# Install systemd service
echo "Installing systemd service..."
sudo cp /home/pi/eki-pi/eki-pi.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable eki-pi

echo "=== Setup complete ==="
echo "Deploy with: ./scripts/deploy.sh"
echo "Then: sudo systemctl start eki-pi"
