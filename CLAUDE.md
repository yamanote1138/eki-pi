# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

eki-pi is a model railway sound service for Raspberry Pi Zero W 2. See README.md for user-facing docs, API reference, and Pi installation steps.

## Commands

```bash
uv sync                              # install deps
uv run python -m app                 # run with config.yaml host/port
uv run uvicorn app.main:app --reload # run with hot reload (dev)
./scripts/deploy.sh                  # deploy to Pi + restart service
```

## Architecture

```
app/
  main.py          — FastAPI app, lifespan wires all subsystems
  config.py        — Pydantic models loaded from config.yaml; CATEGORIES and ALLOWED_EXTENSIONS constants
  audio.py         — AudioManager: pygame.mixer wrapper (play, stop, volume, channel management)
  actions.py       — Domain actions: play_random, play_announcement_pair, stop_or_background, etc.
  gpio_handler.py  — RPi.GPIO edge detection (Pi only, loaded conditionally)
  jmri_client.py   — JMRI JSON WebSocket listener with heartbeat keepalive
  __main__.py      — Entry point: reads config, launches uvicorn
  routes/
    playback.py    — GET /api/play, /api/stop, /api/random, /api/announcement, /api/eki-melo, /api/list, /api/volume
    upload.py      — POST /api/upload
static/
  index.html       — Vue 3 SPA (CDN-loaded, no build step), served at /
sounds/
  announcements/   — JP/EN announcement pairs (announcement_01_jp.wav, announcement_01_en.wav)
  eki-melo/        — Station melodies and ambient sounds
  background/      — Ambient loops (station atmosphere, etc.)
```

**Web UI**: Single `static/index.html` using Vue 3 from CDN. No build step, no Node.js. FastAPI serves it at `/` and mounts `/static` for any additional assets. API routes are all under `/api`.

**Platform guard** in `main.py`: `IS_PI = platform.machine() in ("armv6l", "armv7l", "aarch64")`. GPIO module is imported inside the lifespan only on Pi hardware. JMRI connects if enabled regardless of platform.

**Separation of concerns**: `AudioManager` (audio.py) handles mixer primitives — play, stop, volume, channel management, sound index caching. `actions.py` contains domain logic — announcement pairing, stop-or-background toggle, random-from-category. Routes, GPIO, and JMRI all call `actions.*` functions, passing the AudioManager instance.

**Audio channel strategy**: pygame.mixer has 8 channels. Channel 0 is reserved for ambient/looping sounds. Channels 1-7 round-robin for one-shot effects. Per-category channel tracking (`_category_channel` dict) ensures categories don't interrupt each other. `play_announcement_pair()` uses `ch.queue()` to chain JP then EN on the same channel.

**Per-category volume**: Background, eki-melo, and announcements each have independent volume levels, clamped to `max_volume`. Volume is applied per-channel at play time.

**Sound organization**: Sounds live in subdirectories under `sound_dir`. `_scan_sounds()` uses `rglob` to scan recursively and caches the result (invalidated on upload). `list_dir(subdir)` lists files in a specific subdirectory.

**USB speaker auto-detection**: `_detect_usb_speaker()` parses `aplay -l` for USB Audio devices and sets `SDL_AUDIODRIVER`/`AUDIODEV` env vars, removing the hard dependency on `.asoundrc`.

**JMRI client** runs in a daemon thread using `websocket-client` (sync). Subscribes to individual sensors/turnouts by name (not via list method). Responds to JMRI's application-level heartbeat (parsed from hello message) by sending periodic pings at half the heartbeat interval. Event mappings support actions: `play`, `stop`, `random`, `next`, `announcement_pair`, `random_from`, `stop_or_background`.

**No database** — the filesystem is the source of truth.

## Conventions

- All config in `config.yaml`, validated by Pydantic (`BaseModel`, not `BaseSettings`) at startup
- Constants (`CATEGORIES`, `ALLOWED_EXTENSIONS`) live in `config.py` — import from there, don't hardcode
- `uv` for all Python tooling — no pip, no requirements.txt
- `sounds/` are deployed with code (not excluded) — managed on-device but synced from dev
- systemd service: `eki-pi.service`, installed to `/etc/systemd/system/`
- JMRI event mappings use `action` field to support stop/random/next/announcement_pair/random_from/stop_or_background

## Pi-specific gotchas

- USB speaker is auto-detected via `aplay -l`; `.asoundrc` is a fallback, not a requirement
- `python3-pygame` via apt is pre-compiled; pip-installed pygame requires SDL headers and compiles from source on Pi Zero (slow, fragile)
- systemd unit has `After=sound.target` — without it, pygame.mixer.init can fail on boot
- MP3 decode is CPU-heavier than OGG/WAV on Pi Zero; fine for 1-2 simultaneous sounds

## JMRI protocol notes

- WebSocket URL must have trailing slash: `ws://host:port/json/`
- Subscribe to individual items with `{"type":"sensor","data":{"name":"X"}}`, NOT `{"type":"sensor","method":"list"}` (list just dumps current state, doesn't subscribe)
- JMRI sends `{"type":"hello","data":{"heartbeat":15000,...}}` on connect — client must send any message within that interval or get disconnected
- LCC sensor names include semicolons: `MS02.01.57.40.02.66.00.36;02.01.57.40.02.66.00.37`
- Numeric states: sensor 2=ACTIVE/4=INACTIVE, turnout 2=CLOSED/4=THROWN
