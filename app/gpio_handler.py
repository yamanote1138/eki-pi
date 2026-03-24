import logging
import time
from typing import Callable

import RPi.GPIO as GPIO  # type: ignore[import-untyped]

from app.config import GPIOConfig

logger = logging.getLogger(__name__)

DEBOUNCE_MS = 150
CONFIRM_DELAY = 0.02  # 20ms — re-read pin after this to confirm real press
COOLDOWN = 0.25       # seconds between accepted presses per button


class GPIOHandler:
    def __init__(
        self,
        config: GPIOConfig,
        actions: dict[int, tuple[str, Callable[[], None]]],
    ) -> None:
        self._actions = actions  # pin -> (name, callback)
        self._last_trigger: dict[int, float] = {}

        GPIO.setmode(GPIO.BCM)
        for pin in self._actions:
            GPIO.setup(pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)

    def start(self) -> None:
        for pin, (name, _) in self._actions.items():
            GPIO.add_event_detect(
                pin,
                GPIO.FALLING,
                callback=self._on_edge,
                bouncetime=DEBOUNCE_MS,
            )
            logger.info("GPIO pin %d registered: %s", pin, name)

    def _on_edge(self, channel: int) -> None:
        # Confirm: wait, then re-read — reject if pin bounced back HIGH
        time.sleep(CONFIRM_DELAY)
        if GPIO.input(channel) != GPIO.LOW:
            return

        # Per-button cooldown
        now = time.monotonic()
        last = self._last_trigger.get(channel, 0)
        if now - last < COOLDOWN:
            return
        self._last_trigger[channel] = now

        name, callback = self._actions[channel]
        logger.info("Button press: %s (pin %d)", name, channel)
        try:
            callback()
        except Exception:
            logger.exception("Error in %s button handler", name)

    def stop(self) -> None:
        for pin in self._actions:
            try:
                GPIO.remove_event_detect(pin)
            except Exception:
                pass
        GPIO.cleanup(list(self._actions.keys()))
        logger.info("GPIO cleaned up")
