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
        self._next_effect_channel = EFFECT_CHANNEL_START
        self._mixer_ok = False
        self._volume = min(config.default_volume, config.max_volume)
        self._max_volume = config.max_volume

        try:
            pygame.mixer.init(
                frequency=config.frequency,
                channels=2,  # stereo
                buffer=config.buffer,
            )
            pygame.mixer.set_num_channels(config.channels)
            self._mixer_ok = True
            self._apply_volume()
            logger.info(
                "Audio initialised: %dHz, %d channels, buffer %d, volume %d%% (max %d%%)",
                config.frequency,
                config.channels,
                config.buffer,
                self._volume,
                self._max_volume,
            )
        except pygame.error as e:
            logger.warning("Audio device unavailable: %s — running without audio", e)

    def _scan_sounds(self) -> dict[str, Path]:
        """Scan sound directory (recursively) and build ID-to-path index."""
        index: dict[str, Path] = {}
        if not self._sound_dir.exists():
            logger.warning("Sound directory does not exist: %s", self._sound_dir)
            return index

        for f in sorted(self._sound_dir.rglob("*")):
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
            # Category = immediate subdirectory name (e.g. "eki-melo", "announcements")
            try:
                category = path.relative_to(self._sound_dir).parts[0] if path.parent != self._sound_dir else ""
            except (ValueError, IndexError):
                category = ""
            result.append(
                SoundInfo(
                    id=path.stem,
                    filename=path.name,
                    category=category,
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

        if loop:
            ch = pygame.mixer.Channel(AMBIENT_CHANNEL)
            ch.play(sound, loops=-1)
            logger.info("Looping: %s (ambient channel)", path.name)
        else:
            ch = self._pick_effect_channel()
            ch.play(sound)
            logger.info("Playing: %s", path.name)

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

    def play_random(self) -> PlayResult | None:
        """Play a random sound."""
        sounds = self.list_sounds()
        if not sounds:
            return None
        choice = random_mod.choice(sounds)
        return self.play(choice.id)

    def play_next(self) -> PlayResult | None:
        """Play the next sound in sequence (cycles)."""
        sounds = self.list_sounds()
        if not sounds:
            return None
        self._next_sound_index = (getattr(self, "_next_sound_index", -1) + 1) % len(sounds)
        return self.play(sounds[self._next_sound_index].id)

    def _list_dir(self, subdir: str) -> list[Path]:
        """List sound files in a subdirectory."""
        d = self._sound_dir / subdir
        if not d.exists():
            return []
        return sorted(
            f for f in d.iterdir()
            if f.is_file() and f.suffix.lower() in ALLOWED_EXTENSIONS
        )

    def play_random_from(self, subdir: str) -> PlayResult | None:
        """Play a random sound from a subdirectory."""
        files = self._list_dir(subdir)
        if not files:
            return None
        path = random_mod.choice(files)
        return self.play(path.stem)

    def play_announcement_pair(self) -> PlayResult | None:
        """Play a random JP announcement, then queue its EN counterpart."""
        files = self._list_dir("announcements")
        jp_files = [f for f in files if f.stem.endswith("_jp")]
        if not jp_files:
            return None

        jp = random_mod.choice(jp_files)
        # Find EN counterpart: same name with _en instead of _jp
        en_stem = jp.stem.rsplit("_jp", 1)[0] + "_en"
        en_candidates = [f for f in files if f.stem == en_stem]

        if not self._mixer_ok:
            logger.warning("No audio device — skipping announcement pair")
            return PlayResult(status="no_audio", sound_id=jp.stem, filename=jp.name)

        jp_sound = self._get_sound(jp)
        ch = self._pick_effect_channel()
        ch.play(jp_sound)
        logger.info("Announcement pair: %s", jp.name)

        # Queue the EN counterpart on the same channel
        if en_candidates:
            en = en_candidates[0]
            en_sound = self._get_sound(en)
            ch.queue(en_sound)
            logger.info("Announcement queued: %s", en.name)

        return PlayResult(status="playing", sound_id=jp.stem, filename=jp.name)

    def _apply_volume(self) -> None:
        """Apply current volume to all channels."""
        vol = self._volume / 100.0
        for i in range(self._config.channels):
            pygame.mixer.Channel(i).set_volume(vol)

    def get_volume(self) -> int:
        """Return current volume as percentage."""
        return self._volume

    def get_max_volume(self) -> int:
        """Return max volume as percentage."""
        return self._max_volume

    def set_volume(self, level: int) -> int:
        """Set volume (0-100), clamped to max. Returns actual volume set."""
        self._volume = max(0, min(level, self._max_volume))
        if self._mixer_ok:
            self._apply_volume()
        logger.info("Volume set to %d%%", self._volume)
        return self._volume

    def cleanup(self) -> None:
        """Stop everything and quit the mixer."""
        if self._mixer_ok:
            pygame.mixer.stop()
            pygame.mixer.quit()
        logger.info("Audio cleaned up")

    def invalidate_cache(self) -> None:
        """Clear cached Sound objects (call after uploading new files)."""
        self._sounds.clear()
