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
  config.py        — Pydantic models loaded from config.yaml
  audio.py         — AudioManager: pygame.mixer wrapper, all playback logic
  gpio_handler.py  — RPi.GPIO edge detection (Pi only, loaded conditionally)
  jmri_client.py   — JMRI JSON WebSocket listener (loaded conditionally)
  __main__.py      — Entry point: reads config, launches uvicorn
  routes/
    playback.py    — GET /api/play/{id}, /api/stop, /api/stop/{id}, /api/random, /api/list
    upload.py      — POST /api/upload
static/
  index.html       — Vue 3 SPA (CDN-loaded, no build step), served at /
```

**Web UI**: Single `static/index.html` using Vue 3 from CDN. No build step, no Node.js. FastAPI serves it at `/` and mounts `/static` for any additional assets. API routes are all under `/api`.

**Platform guard** in `main.py`: `IS_PI = platform.machine() in ("armv6l", "armv7l", "aarch64")`. GPIO and JMRI modules are imported inside the lifespan only when conditions are met. This lets the app run on macOS/Linux for development.

**Audio channel strategy**: pygame.mixer has 8 channels. Channel 0 is reserved for ambient/looping sounds. Channels 1-7 round-robin for one-shot effects. This prevents a short effect from interrupting a looping ambient track.

**Sound ID resolution**: `_scan_sounds()` in AudioManager builds a dict mapping stem names (`seseragi`), full filenames (`seseragi.mp3`), and numeric stems (`1`) to file paths. Index is rebuilt on each resolve/list call (directory is small, overhead is negligible).

**JMRI client** runs in a daemon thread using `websocket-client` (sync). Event mappings from config are pre-built into a `(type, name, state)` tuple dict for O(1) lookup. Auto-reconnects with exponential backoff.

**No database** — the filesystem is the source of truth. Sound files live in the configured `sound_dir`.

## Conventions

- All config in `config.yaml`, validated by Pydantic at startup
- `uv` for all Python tooling — no pip, no requirements.txt
- `sounds/` is excluded from deploys (managed on-device)
- systemd service: `eki-pi.service`, installed to `/etc/systemd/system/`

## Pi-specific gotchas

- USB speaker must be default ALSA device (`~/.asoundrc`) or pygame plays to nothing
- `python3-pygame` via apt is pre-compiled; pip-installed pygame requires SDL headers and compiles from source on Pi Zero (slow, fragile)
- systemd unit has `After=sound.target` — without it, pygame.mixer.init can fail on boot
- MP3 decode is CPU-heavier than OGG/WAV on Pi Zero; fine for 1-2 simultaneous sounds
