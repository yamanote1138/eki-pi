# eki-pi

A sound playback service for Raspberry Pi, built for model railway layouts. Plays audio files from a USB speaker via REST API, a physical button, or JMRI layout events.

## Features

- **Web UI** — browser-based control panel at `http://raspi-zero.local:8000/`
- **REST API** — play, stop, loop, random, list, and upload sounds at `/api/`
- **GPIO button** — short press plays a random sound, long press stops playback
- **JMRI integration** — trigger sounds from layout sensor/turnout events via WebSocket
- **Multiple simultaneous sounds** — 8 mixer channels (1 ambient loop + 7 effects)
- **Runs as a systemd service** — starts on boot, restarts on failure

## Web UI

Open `http://raspi-zero.local:8000/` in a browser to get a control panel with play/stop/loop/random buttons, a sound list, and drag-and-drop upload.

## API

All API routes are under the `/api` prefix.

| Endpoint | Method | Description |
|---|---|---|
| `/api/list` | GET | List all available sounds |
| `/api/play/{id}` | GET | Play a sound (`/api/play/seseragi`, `/api/play/1`) |
| `/api/play/{id}?loop=true` | GET | Loop a sound on the ambient channel |
| `/api/stop` | GET | Stop all playback |
| `/api/stop/{id}` | GET | Stop a specific sound |
| `/api/random` | GET | Play a random sound |
| `/api/upload` | POST | Upload a sound file (multipart, .wav/.mp3/.ogg, max 50MB) |

Sound IDs match the filename stem — `seseragi.mp3` is `/api/play/seseragi`. Full filenames also work (`/api/play/seseragi.mp3`). Numeric filenames like `1.wav` resolve as `/api/play/1`.

## Requirements

- Raspberry Pi Zero W 2 (or any Pi with network and USB)
- USB speaker
- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager

## Installing on a Pi

### 1. Prepare the Pi

Flash Raspberry Pi OS Lite, enable SSH, connect to your network. Make sure the USB speaker is plugged in.

### 2. Clone or copy the project

From your dev machine:

```bash
rsync -avz --exclude='.git' --exclude='.venv' ./ pi@raspi-zero.local:/home/pi/eki-pi/
```

### 3. Run the setup script

```bash
ssh pi@raspi-zero.local 'bash -s' < scripts/setup_pi.sh
```

This installs system dependencies (`python3-pygame`, `libsdl2-mixer`, `alsa-utils`), installs `uv`, configures the USB speaker as the default ALSA audio device, and installs the systemd service.

### 4. Deploy and start

```bash
./scripts/deploy.sh
```

This rsyncs the code (excluding `sounds/`), runs `uv sync` on the Pi, and restarts the service.

The service is now running and will start automatically on boot.

### 5. Add sounds

Copy audio files to the Pi:

```bash
scp mysound.mp3 pi@raspi-zero.local:/home/pi/eki-pi/sounds/
```

Or upload via the API:

```bash
curl -F file=@mysound.mp3 http://raspi-zero.local:8000/api/upload
```

### 6. Test it

```bash
curl http://raspi-zero.local:8000/api/list
curl http://raspi-zero.local:8000/api/random
curl http://raspi-zero.local:8000/api/stop
```

## Managing the service

```bash
# Check status
ssh pi@raspi-zero.local 'sudo systemctl status eki-pi'

# View logs (follow)
ssh pi@raspi-zero.local 'journalctl -u eki-pi -f'

# Restart
ssh pi@raspi-zero.local 'sudo systemctl restart eki-pi'

# Stop
ssh pi@raspi-zero.local 'sudo systemctl stop eki-pi'

# Disable start-on-boot
ssh pi@raspi-zero.local 'sudo systemctl disable eki-pi'
```

## Configuration

All settings live in `config.yaml`:

```yaml
host: 0.0.0.0
port: 8000
sound_dir: ./sounds

audio:
  frequency: 44100
  channels: 8          # mixer channels (0=ambient loop, 1-7=effects)
  buffer: 512

gpio:
  enabled: false       # set true when a button is wired up
  button_pin: 17       # BCM pin number
  long_press_seconds: 1.5
  short_press_action: random  # "random" or "cycle"

jmri:
  enabled: false
  host: jmri.local
  port: 12080
  reconnect_interval: 10
  event_mappings:
    - jmri_type: sensor
      jmri_name: "IS:AUTO:0001"
      jmri_state: ACTIVE
      sound: horn.wav
      loop: false
```

After editing `config.yaml` on the Pi, restart the service:

```bash
ssh pi@raspi-zero.local 'sudo systemctl restart eki-pi'
```

## GPIO wiring

Wire a momentary push button between **GPIO 17** (BCM) and **GND**. The internal pull-up resistor is enabled, so no external resistor is needed. Short press triggers a random sound; long press (1.5s) stops all playback.

## Local development

```bash
uv sync
uv run python -m app          # uses host/port from config.yaml
# or
uv run uvicorn app.main:app --reload --port 8000
```

GPIO and JMRI modules are automatically skipped on non-Pi hardware.
