from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

CATEGORIES = ("eki-melo", "announcements", "background")
ALLOWED_EXTENSIONS = {".wav", ".mp3", ".ogg"}


class AudioConfig(BaseModel):
    frequency: int = 44100
    channels: int = 8
    buffer: int = 512
    default_volume: int = 50   # percentage, default for eki-melo and announcements
    max_volume: int = 80       # percentage, clamps all volume requests
    background_volume: int = 30  # percentage, default for background loops


class GPIOConfig(BaseModel):
    enabled: bool = False
    pin_top: int = 22      # BCM pin 22 — top button (yellow: announcement pair)
    pin_middle: int = 27   # BCM pin 27 — middle button (blue: eki-melo)
    pin_bottom: int = 17   # BCM pin 17 — bottom button (red: stop/bg)


class JMRIEventMapping(BaseModel):
    jmri_type: str  # "sensor" or "turnout"
    jmri_name: str
    jmri_state: str  # "ACTIVE", "INACTIVE", "THROWN", "CLOSED"
    action: str = "play"  # play, stop, random, next, announcement_pair, random_from, stop_or_background
    sound: str = ""       # used when action=play or action=random_from
    loop: bool = False    # only used when action=play


class JMRIConfig(BaseModel):
    enabled: bool = False
    host: str = "jmri.local"
    port: int = 12080
    reconnect_interval: int = 10
    event_mappings: list[JMRIEventMapping] = []


class Settings(BaseModel):
    sound_dir: Path = Path("./sounds")
    host: str = "0.0.0.0"
    port: int = 8000
    audio: AudioConfig = AudioConfig()
    gpio: GPIOConfig = GPIOConfig()
    jmri: JMRIConfig = JMRIConfig()


def load_settings(config_path: Path = Path("config.yaml")) -> Settings:
    """Load settings from YAML config file, falling back to defaults."""
    if config_path.exists():
        with open(config_path) as f:
            data: dict[str, Any] = yaml.safe_load(f) or {}
        return Settings(**data)
    return Settings()
