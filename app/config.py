from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel
from pydantic_settings import BaseSettings


class AudioConfig(BaseModel):
    frequency: int = 44100
    channels: int = 8
    buffer: int = 512
    default_volume: int = 50   # percentage, applied at startup
    max_volume: int = 80       # percentage, clamps all volume requests


class GPIOConfig(BaseModel):
    enabled: bool = False
    button_pin: int = 17
    long_press_seconds: float = 1.5
    short_press_action: str = "random"  # "random" or "cycle"


class JMRIEventMapping(BaseModel):
    jmri_type: str  # "sensor" or "turnout"
    jmri_name: str
    jmri_state: str  # "ACTIVE", "INACTIVE", "THROWN", "CLOSED"
    sound: str
    loop: bool = False


class JMRIConfig(BaseModel):
    enabled: bool = False
    host: str = "jmri.local"
    port: int = 12080
    reconnect_interval: int = 10
    event_mappings: list[JMRIEventMapping] = []


class Settings(BaseSettings):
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
