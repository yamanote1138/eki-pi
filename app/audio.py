import logging
import os
import subprocess
from pathlib import Path

import pygame
from pydantic import BaseModel

from app.config import ALLOWED_EXTENSIONS, AudioConfig

logger = logging.getLogger(__name__)


def _detect_usb_speaker() -> str | None:
    """Auto-detect USB audio device card number via aplay -l.

    Returns ALSA device string like 'hw:1,0', or None if not found.
    This lets pygame use the USB speaker without depending on .asoundrc.
    """
    try:
        out = subprocess.run(
            ["aplay", "-l"], capture_output=True, text=True, timeout=5,
        ).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    for line in out.splitlines():
        if "USB Audio" in line and "card" in line:
            # e.g. "card 1: UACDemoV10 [UACDemoV1.0], device 0: USB Audio [USB Audio]"
            card = line.split(":")[0].replace("card", "").strip()
            logger.info("Auto-detected USB audio: card %s", card)
            return f"hw:{card},0"
    return None

# Channel 0 is reserved for ambient/looping sounds
AMBIENT_CHANNEL = 0
EFFECT_CHANNEL_START = 1


class SoundInfo(BaseModel):
    id: str
    filename: str
    category: str = ""
    numeric: bool = False


class PlayResult(BaseModel):
    status: str
    sound_id: str
    filename: str


class AudioManager:
    def __init__(self, sound_dir: Path, config: AudioConfig) -> None:
        self._sound_dir = sound_dir.resolve()
        self._config = config
        self._sounds: dict[str, pygame.mixer.Sound] = {}
        self._path_index: dict[str, Path] | None = None  # cached by _scan_sounds
        self._next_effect_channel = EFFECT_CHANNEL_START
        self._next_sound_index = -1
        self._bg_index = -1
        self._mixer_ok = False
        # Track last channel used per category, so we only stop our own
        self._category_channel: dict[str, int] = {}
        self._max_volume = config.max_volume
        self._volumes: dict[str, int] = {
            "background": min(config.background_volume, config.max_volume),
            "eki-melo": min(config.default_volume, config.max_volume),
            "announcements": min(config.default_volume, config.max_volume),
        }

        # Auto-detect USB speaker so we don't depend on .asoundrc
        usb_dev = _detect_usb_speaker()
        if usb_dev:
            os.environ["SDL_AUDIODRIVER"] = "alsa"
            os.environ["AUDIODEV"] = usb_dev
            logger.info("Using audio device: %s", usb_dev)

        try:
            pygame.mixer.init(
                frequency=config.frequency,
                channels=2,  # stereo
                buffer=config.buffer,
            )
            pygame.mixer.set_num_channels(config.channels)
            self._mixer_ok = True
            logger.info(
                "Audio initialised: %dHz, %d channels, buffer %d, max %d%%, bg %d%%",
                config.frequency,
                config.channels,
                config.buffer,
                self._max_volume,
                self._volumes["background"],
            )
        except pygame.error as e:
            logger.warning("Audio device unavailable: %s — running without audio", e)

    def _scan_sounds(self) -> dict[str, Path]:
        """Scan sound directory (recursively) and build ID-to-path index. Cached."""
        if self._path_index is not None:
            return self._path_index

        index: dict[str, Path] = {}
        if not self._sound_dir.exists():
            logger.warning("Sound directory does not exist: %s", self._sound_dir)
            return index

        for f in sorted(self._sound_dir.rglob("*")):
            if not f.is_file() or f.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue
            index[f.stem] = f
            index[f.name] = f

        self._path_index = index
        return index

    def _get_sound(self, path: Path) -> pygame.mixer.Sound:
        """Load and cache a Sound object."""
        key = str(path)
        if key not in self._sounds:
            self._sounds[key] = pygame.mixer.Sound(str(path))
            logger.debug("Loaded sound: %s", path.name)
        return self._sounds[key]

    def _pick_effect_channel(self, category: str = "") -> tuple[pygame.mixer.Channel, int]:
        """Round-robin through effect channels (1..N-1). Returns (channel, channel_num)."""
        max_ch = self._config.channels - 1
        if max_ch < EFFECT_CHANNEL_START:
            max_ch = EFFECT_CHANNEL_START
        ch_num = self._next_effect_channel
        self._next_effect_channel = EFFECT_CHANNEL_START + (
            (ch_num - EFFECT_CHANNEL_START + 1) % max_ch
        )
        if category:
            self._category_channel[category] = ch_num
        return pygame.mixer.Channel(ch_num), ch_num

    def _category_of(self, path: Path) -> str:
        """Return the category (subdirectory name) of a sound file."""
        if path.parent == self._sound_dir:
            return ""
        try:
            return path.relative_to(self._sound_dir).parts[0]
        except (ValueError, IndexError):
            return ""

    def _volume_for(self, category: str) -> float:
        """Return pygame volume float (0.0-1.0) for a category."""
        level = self._volumes.get(category, self._volumes.get("eki-melo", 50))
        return level / 100.0

    def resolve(self, sound_id: str) -> Path | None:
        """Resolve a sound ID to a file path."""
        index = self._scan_sounds()
        return index.get(sound_id)

    def list_sounds(self) -> list[SoundInfo]:
        """List all available sounds."""
        index = self._scan_sounds()
        seen: set[str] = set()
        result: list[SoundInfo] = []
        for path in sorted(set(index.values()), key=lambda p: p.name):
            if path.name in seen:
                continue
            seen.add(path.name)
            result.append(
                SoundInfo(
                    id=path.stem,
                    filename=path.name,
                    category=self._category_of(path),
                    numeric=path.stem.isdigit(),
                )
            )
        return result

    def play(self, sound_id: str, loop: bool = False) -> PlayResult | None:
        """Play a sound by ID. Returns None if not found."""
        path = self.resolve(sound_id)
        if path is None:
            return None

        if not self._mixer_ok:
            logger.warning("No audio device — skipping playback of %s", path.name)
            return PlayResult(status="no_audio", sound_id=sound_id, filename=path.name)

        sound = self._get_sound(path)
        category = self._category_of(path)
        vol = self._volume_for(category)

        if loop:
            ch = pygame.mixer.Channel(AMBIENT_CHANNEL)
            ch.set_volume(vol)
            ch.play(sound, loops=-1)
            logger.info("Looping: %s (ambient, vol %d%%)", path.name, int(vol * 100))
        else:
            # Stop previous sound in same category only
            self._stop_category(category)
            ch, _ = self._pick_effect_channel(category)
            ch.set_volume(vol)
            ch.play(sound)
            logger.info("Playing: %s (vol %d%%)", path.name, int(vol * 100))

        return PlayResult(status="playing", sound_id=sound_id, filename=path.name)

    def stop(self, sound_id: str | None = None) -> None:
        """Stop playback. If sound_id given, stop that sound only. Otherwise stop all."""
        if not self._mixer_ok:
            return

        if sound_id is None:
            pygame.mixer.stop()
            logger.info("Stopped all playback")
            return

        path = self.resolve(sound_id)
        if path is None:
            return

        target = self._get_sound(path)
        for i in range(self._config.channels):
            ch = pygame.mixer.Channel(i)
            if ch.get_busy() and ch.get_sound() == target:
                ch.stop()
                logger.info("Stopped: %s (channel %d)", path.name, i)

    def _stop_category(self, category: str) -> None:
        """Stop only the channel belonging to this category."""
        if not self._mixer_ok or not category:
            return
        ch_num = self._category_channel.get(category)
        if ch_num is not None:
            ch = pygame.mixer.Channel(ch_num)
            if ch.get_busy():
                ch.stop()

    def is_playing(self) -> bool:
        """Return True if any channel is currently playing."""
        if not self._mixer_ok:
            return False
        return any(
            pygame.mixer.Channel(i).get_busy()
            for i in range(self._config.channels)
        )

    def list_dir(self, subdir: str) -> list[Path]:
        """List sound files in a subdirectory."""
        d = self._sound_dir / subdir
        if not d.exists():
            return []
        return sorted(
            f for f in d.iterdir()
            if f.is_file() and f.suffix.lower() in ALLOWED_EXTENSIONS
        )

    def get_volumes(self) -> dict:
        """Return all category volumes and max."""
        return {"max_volume": self._max_volume, **self._volumes}

    def set_volume(self, category: str, level: int) -> int:
        """Set volume for a category (0-100), clamped to max. Returns actual level."""
        if category not in self._volumes:
            self._volumes[category] = 0
        self._volumes[category] = max(0, min(level, self._max_volume))
        # Apply immediately to any currently-playing channel 0 if background
        if self._mixer_ok and category == "background":
            ch = pygame.mixer.Channel(AMBIENT_CHANNEL)
            if ch.get_busy():
                ch.set_volume(self._volumes[category] / 100.0)
        logger.info("Volume %s set to %d%%", category, self._volumes[category])
        return self._volumes[category]

    def cleanup(self) -> None:
        """Stop everything and quit the mixer."""
        if self._mixer_ok:
            pygame.mixer.stop()
            pygame.mixer.quit()
        logger.info("Audio cleaned up")

    def invalidate_cache(self) -> None:
        """Clear cached Sound objects and path index (call after uploading new files)."""
        self._sounds.clear()
        self._path_index = None
