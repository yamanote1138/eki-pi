import logging
import threading
import time
from typing import Callable

import RPi.GPIO as GPIO  # type: ignore[import-untyped]

from app.config import GPIOConfig

logger = logging.getLogger(__name__)


class GPIOHandler:
    def __init__(
        self,
        config: GPIOConfig,
        on_short_press: Callable[[], None],
        on_long_press: Callable[[], None],
    ) -> None:
        self._config = config
        self._on_short_press = on_short_press
        self._on_long_press = on_long_press
        self._press_time: float = 0
        self._stop_event = threading.Event()

        GPIO.setmode(GPIO.BCM)
        GPIO.setup(config.button_pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)

    def start(self) -> None:
        GPIO.add_event_detect(
            self._config.button_pin,
            GPIO.BOTH,
            callback=self._edge_callback,
            bouncetime=50,
        )

    def _edge_callback(self, channel: int) -> None:
        state = GPIO.input(channel)
        if state == GPIO.LOW:
            # Button pressed (active low with pull-up)
            self._press_time = time.monotonic()
        else:
            # Button released
            if self._press_time == 0:
                return
            duration = time.monotonic() - self._press_time
            self._press_time = 0

            if duration >= self._config.long_press_seconds:
                logger.info("Long press detected (%.1fs) — stopping", duration)
                try:
                    self._on_long_press()
                except Exception:
                    logger.exception("Error in long press handler")
            elif duration > 0.05:  # ignore sub-50ms noise
                logger.info("Short press detected (%.1fs) — triggering", duration)
                try:
                    self._on_short_press()
                except Exception:
                    logger.exception("Error in short press handler")

    def stop(self) -> None:
        self._stop_event.set()
        GPIO.remove_event_detect(self._config.button_pin)
        GPIO.cleanup(self._config.button_pin)
        logger.info("GPIO cleaned up")
