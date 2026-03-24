import logging
import random as random_mod
from pathlib import Path

import pygame
from pydantic import BaseModel

from app.config import AudioConfig

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".wav", ".mp3", ".ogg"}

# Channel 0 is reserved for ambient/looping sounds
AMBIENT_CHANNEL = 0
EFFECT_CHANNEL_START = 1


class SoundInfo(BaseModel):
    id: str
    filename: str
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
        self._next_effect_channel = EFFECT_CHANNEL_START

        pygame.mixer.init(
            frequency=config.frequency,
            channels=2,  # stereo
            buffer=config.buffer,
        )
        pygame.mixer.set_num_channels(config.channels)
        logger.info(
            "Audio initialised: %dHz, %d channels, buffer %d",
            config.frequency,
            config.channels,
            config.buffer,
        )

    def _scan_sounds(self) -> dict[str, Path]:
        """Scan sound directory and build ID-to-path index."""
        index: dict[str, Path] = {}
        if not self._sound_dir.exists():
            logger.warning("Sound directory does not exist: %s", self._sound_dir)
            return index

        for f in sorted(self._sound_dir.iterdir()):
            if not f.is_file() or f.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue
            stem = f.stem
            # Register by stem name (e.g., "horn", "seseragi")
            index[stem] = f
            # Also register by numeric ID if stem is a number
            if stem.isdigit():
                index[stem] = f  # already there, but explicit
            # Also register by full filename
            index[f.name] = f
        return index

    def _get_sound(self, path: Path) -> pygame.mixer.Sound:
        """Load and cache a Sound object."""
        key = str(path)
        if key not in self._sounds:
            self._sounds[key] = pygame.mixer.Sound(str(path))
            logger.debug("Loaded sound: %s", path.name)
        return self._sounds[key]

    def _pick_effect_channel(self) -> pygame.mixer.Channel:
        """Round-robin through effect channels (1..N-1)."""
        max_ch = self._config.channels - 1
        if max_ch < EFFECT_CHANNEL_START:
            max_ch = EFFECT_CHANNEL_START
        ch_num = self._next_effect_channel
        self._next_effect_channel = EFFECT_CHANNEL_START + (
            (ch_num - EFFECT_CHANNEL_START + 1) % max_ch
        )
        return pygame.mixer.Channel(ch_num)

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
                    numeric=path.stem.isdigit(),
                )
            )
        return result

    def play(self, sound_id: str, loop: bool = False) -> PlayResult | None:
        """Play a sound by ID. Returns None if not found."""
        path = self.resolve(sound_id)
        if path is None:
            return None

        sound = self._get_sound(path)

        if loop:
            ch = pygame.mixer.Channel(AMBIENT_CHANNEL)
            ch.play(sound, loops=-1)
            logger.info("Looping: %s (ambient channel)", path.name)
        else:
            ch = self._pick_effect_channel()
            ch.play(sound)
            logger.info("Playing: %s (channel %d)", path.name, ch.get_sound() and ch.get_sound is not None)

        return PlayResult(status="playing", sound_id=sound_id, filename=path.name)

    def stop(self, sound_id: str | None = None) -> None:
        """Stop playback. If sound_id given, stop that sound only. Otherwise stop all."""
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

    def play_random(self) -> PlayResult | None:
        """Play a random sound."""
        sounds = self.list_sounds()
        if not sounds:
            return None
        choice = random_mod.choice(sounds)
        return self.play(choice.id)

    def cleanup(self) -> None:
        """Stop everything and quit the mixer."""
        pygame.mixer.stop()
        pygame.mixer.quit()
        logger.info("Audio cleaned up")

    def invalidate_cache(self) -> None:
        """Clear cached Sound objects (call after uploading new files)."""
        self._sounds.clear()
