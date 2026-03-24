# eki-pi

A sound playback service for Raspberry Pi, built for model railway layouts. Plays audio files from a USB speaker via REST API, physical GPIO buttons, or JMRI layout events.

## Features

- **Web UI** — browser-based control panel at `http://raspi-zero.local:8000/`
- **REST API** — play, stop, loop, random, list, upload, plus dedicated announcement and eki-melo endpoints
- **GPIO buttons** — 3 buttons: announcement pair (yellow), random eki-melo (blue), stop/background toggle (red)
- **JMRI integration** — trigger actions from layout sensor/turnout events via WebSocket
- **Announcement pairs** — plays a Japanese announcement followed by its English counterpart
- **Multiple simultaneous sounds** — 8 mixer channels (1 ambient loop + 7 effects)
- **Runs as a systemd service** — starts on boot, restarts on failure

## Sound Organization

```
sounds/
  announcements/           # JP/EN train announcement pairs
    announcement_01_jp.wav
    announcement_01_en.wav
    ...
  eki-melo/                # Station departure melodies
    seseragi.mp3
    tetsuwan_atom_a.mp3
    water_crown.mp3
    ...
  background/              # Ambient loops (station atmosphere, crowd noise, etc.)
```

Sounds are organized in subdirectories by category. The audio engine scans recursively. A few example sounds are included in the repo; the full collection lives on-device.

### Getting more eki-melo

The [Eki-melo Database](https://eki.weebly.com/yamanote-line.html) has recordings of Yamanote Line station melodies with embedded audio players. These sounds are **not ours** — they are hosted by a third party for reference purposes. To download them for personal use, inspect the page for `<audio>` elements and grab the MP3 URLs, or use a tool like `wget`:

```bash
# Example: download a single melody
wget -O sounds/eki-melo/twilight.mp3 \
  "https://eki.weebly.com/uploads/6/3/8/0/6380497/jr_twilight.mp3"
```

Drop any `.mp3`, `.wav`, or `.ogg` files into `sounds/eki-melo/` and they'll be picked up automatically.

## Web UI

Open `http://raspi-zero.local:8000/` in a browser. The control panel groups sounds by category (eki-melo, announcements, other) and provides dedicated buttons:

- **Announcement** — plays a random JP announcement, then queues its EN counterpart
- **Eki-Melo** — plays a random station melody
- **Random** — plays any random sound
- **Stop** — stops all playback
- **Shutdown Pi** — shuts down the Pi (on non-Pi hosts, displays a message of disappointment)

## API

All routes are under `/api`.

| Endpoint | Method | Description |
|---|---|---|
| `/api/list` | GET | List all available sounds |
| `/api/play/{id}` | GET | Play a sound by ID |
| `/api/play/{id}?loop=true` | GET | Loop a sound on the ambient channel |
| `/api/stop` | GET | Stop all playback |
| `/api/stop/{id}` | GET | Stop a specific sound |
| `/api/random` | GET | Play a random sound |
| `/api/announcement` | GET | Play a random JP/EN announcement pair |
| `/api/eki-melo` | GET | Play a random eki-melo |
| `/api/volume` | GET | Get all category volumes and max |
| `/api/volume/{category}/{level}` | GET | Set volume for a category (0-100, clamped to max) |
| `/api/upload` | POST | Upload a sound file (multipart, .wav/.mp3/.ogg, max 50MB) |
| `/api/upload?category=eki-melo` | POST | Upload to a specific category subdirectory |
| `/api/shutdown` | GET | Shut down the Pi (no-op with insult on non-Pi hosts) |

Sound IDs match the filename stem — `seseragi.mp3` is `/api/play/seseragi`. Full filenames also work.

## GPIO Wiring

Three momentary push buttons wired to GND with internal pull-ups enabled:

| BCM Pin | Physical Pin | Color | Function |
|---|---|---|---|
| GPIO 22 | Pin 15 | Yellow | Random JP/EN announcement pair |
| GPIO 27 | Pin 13 | Blue | Random eki-melo |
| GPIO 17 | Pin 11 | Red | Stop all (or start background loop if silent) |

No external resistors needed. Triple-layer debounce: 150ms edge debounce, 20ms confirm delay, 250ms per-button cooldown.

## JMRI Integration

Connects via WebSocket to `ws://{host}:{port}/json/`. Subscribes to individual sensors/turnouts and dispatches actions when state changes match configured mappings. Supports application-level heartbeat to maintain the connection.

Available actions: `play`, `stop`, `random`, `next`, `announcement_pair`, `random_from`, `stop_or_background`.

```yaml
jmri:
  enabled: true
  host: raspi-jmri.local
  port: 12080
  event_mappings:
    - jmri_type: sensor
      jmri_name: "MS02.01..."
      jmri_state: ACTIVE
      action: stop                    # stop all playback
    - jmri_type: sensor
      jmri_name: "MS02.01..."
      jmri_state: ACTIVE
      action: announcement_pair       # random JP then EN announcement
    - jmri_type: sensor
      jmri_name: "MS02.01..."
      jmri_state: ACTIVE
      action: random_from
      sound: eki-melo                 # random from sounds/eki-melo/
```

## Requirements

- Raspberry Pi Zero W 2 (or any Pi with network and USB)
- USB audio speaker (tested with [Odseven Mini External USB Stereo Speaker](https://www.adafruit.com/product/3369))
- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager

### Hardware notes

**Pi Zero W 2 has two micro-USB ports** — one is labelled `PWR IN` (power only), the other `USB` (data). The speaker must be plugged into the **USB data port**.

**The Odseven speaker** identifies as `UACDemoV1.0` over USB (USB Audio Class). Plug-and-play on Linux. The setup script auto-detects it and configures ALSA.

## Installing on a Pi

### 1. Prepare the Pi

Flash Raspberry Pi OS Lite, enable SSH, connect to your network. Plug the USB speaker into the **USB data port** (not the PWR IN port).

### 2. Clone or copy the project

From your dev machine:

```bash
rsync -avz --exclude='.git' --exclude='.venv' ./ spitfire@raspi-zero.local:~/eki-pi/
```

### 3. Run the setup script

```bash
ssh spitfire@raspi-zero.local 'bash -s' < scripts/setup_pi.sh
```

This installs system dependencies, `uv`, auto-detects the USB speaker and configures ALSA, and installs + enables the systemd service.

### 4. Deploy and start

```bash
./scripts/deploy.sh
```

Rsyncs code and sounds to the Pi, runs `uv sync`, and restarts the service.

### 5. Add sounds

Copy audio files to the Pi:

```bash
scp mysound.mp3 spitfire@raspi-zero.local:~/eki-pi/sounds/eki-melo/
```

Or upload via the API:

```bash
curl -F file=@mysound.mp3 http://raspi-zero.local:8000/api/upload
```

### 6. Test it

```bash
curl http://raspi-zero.local:8000/api/list
curl http://raspi-zero.local:8000/api/announcement
curl http://raspi-zero.local:8000/api/eki-melo
curl http://raspi-zero.local:8000/api/stop
```

Or open `http://raspi-zero.local:8000/` in a browser.

## Managing the service

```bash
# Check status
ssh spitfire@raspi-zero.local 'sudo systemctl status eki-pi'

# View logs (follow)
ssh spitfire@raspi-zero.local 'journalctl -u eki-pi -f'

# Restart
ssh spitfire@raspi-zero.local 'sudo systemctl restart eki-pi'

# Stop
ssh spitfire@raspi-zero.local 'sudo systemctl stop eki-pi'
```

## Configuration

All settings live in `config.yaml`. After editing on the Pi, restart the service.

## Local development

```bash
uv sync
uv run python -m app          # uses host/port from config.yaml
# or
uv run uvicorn app.main:app --reload --port 8000
```

GPIO is automatically skipped on non-Pi hardware. JMRI connects if `jmri.enabled` is true and the host is reachable.

## Troubleshooting

**No audio output** — Check `aplay -l` on the Pi. If no USB device is listed, the speaker isn't on the data port. The app auto-detects USB speakers via `aplay -l` and sets `SDL_AUDIODRIVER`/`AUDIODEV` accordingly, so `.asoundrc` is not strictly required.

**Service starts but `"status": "no_audio"`** — The USB speaker wasn't detected at startup. Ensure it's plugged into the data port and restart the service.

**Speaker not detected** — Some USB hubs have charging-only ports. Use a data-capable port.

**JMRI events not triggering** — Ensure `jmri.enabled: true`, sensor names match exactly (including the `MS` prefix and semicolons for LCC sensors), and the JMRI JSON WebSocket server is running on the configured port.
