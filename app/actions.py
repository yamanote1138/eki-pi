"""Domain actions — high-level operations built on AudioManager primitives."""

import logging
import random as random_mod

import pygame

from app.audio import AMBIENT_CHANNEL, AudioManager, PlayResult

logger = logging.getLogger(__name__)


def play_random(audio: AudioManager) -> PlayResult | None:
    """Play a random sound from the entire library."""
    sounds = audio.list_sounds()
    if not sounds:
        return None
    choice = random_mod.choice(sounds)
    return audio.play(choice.id)


def play_next(audio: AudioManager) -> PlayResult | None:
    """Play the next sound in sequence (cycles through all sounds)."""
    sounds = audio.list_sounds()
    if not sounds:
        return None
    audio._next_sound_index = (audio._next_sound_index + 1) % len(sounds)
    return audio.play(sounds[audio._next_sound_index].id)


def play_random_from(audio: AudioManager, subdir: str) -> PlayResult | None:
    """Play a random sound from a subdirectory."""
    files = audio.list_dir(subdir)
    if not files:
        return None
    path = random_mod.choice(files)
    return audio.play(path.stem)


def stop_or_background(audio: AudioManager) -> PlayResult | None:
    """If anything is playing, stop all. Otherwise start a random background loop."""
    if audio.is_playing():
        audio.stop()
        return PlayResult(status="stopped", sound_id="", filename="")

    files = audio.list_dir("background")
    if not files:
        return None

    audio._bg_index = (audio._bg_index + 1) % len(files)
    path = files[audio._bg_index]
    sound = audio._get_sound(path)
    vol = audio._volume_for("background")
    ch = pygame.mixer.Channel(AMBIENT_CHANNEL)
    ch.set_volume(vol)
    ch.play(sound, loops=-1)
    logger.info("Background loop: %s (vol %d%%)", path.name, int(vol * 100))
    return PlayResult(status="playing", sound_id=path.stem, filename=path.name)


def play_announcement_pair(audio: AudioManager) -> PlayResult | None:
    """Play a random JP announcement, then queue its EN counterpart."""
    audio._stop_category("announcements")
    files = audio.list_dir("announcements")
    jp_files = [f for f in files if f.stem.endswith("_jp")]
    if not jp_files:
        return None

    jp = random_mod.choice(jp_files)
    en_stem = jp.stem.rsplit("_jp", 1)[0] + "_en"
    en_candidates = [f for f in files if f.stem == en_stem]

    if not audio._mixer_ok:
        logger.warning("No audio device — skipping announcement pair")
        return PlayResult(status="no_audio", sound_id=jp.stem, filename=jp.name)

    jp_sound = audio._get_sound(jp)
    vol = audio._volume_for("announcements")
    ch, _ = audio._pick_effect_channel("announcements")
    ch.set_volume(vol)
    ch.play(jp_sound)
    logger.info("Announcement pair: %s", jp.name)

    if en_candidates:
        en = en_candidates[0]
        en_sound = audio._get_sound(en)
        ch.queue(en_sound)
        logger.info("Announcement queued: %s", en.name)

    return PlayResult(status="playing", sound_id=jp.stem, filename=jp.name)
