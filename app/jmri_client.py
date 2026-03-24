import json
import logging
import threading
import time

import websocket  # websocket-client

from app.audio import AudioManager
from app.config import JMRIConfig

logger = logging.getLogger(__name__)


class JMRIClient:
    def __init__(self, config: JMRIConfig, audio: AudioManager) -> None:
        self._config = config
        self._audio = audio
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._ws: websocket.WebSocketApp | None = None

        # Pre-build lookup: (type, name, state) -> (sound_id, loop)
        self._event_map: dict[tuple[str, str, str], tuple[str, bool]] = {}
        for m in config.event_mappings:
            key = (m.jmri_type.lower(), m.jmri_name, m.jmri_state.upper())
            self._event_map[key] = (m.sound, m.loop)
            logger.info("JMRI mapping: %s → %s (loop=%s)", key, m.sound, m.loop)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True, name="jmri-client")
        self._thread.start()

    def _run(self) -> None:
        """Main loop: connect, listen, reconnect on failure."""
        url = f"ws://{self._config.host}:{self._config.port}/json"
        backoff = 1

        while not self._stop_event.is_set():
            logger.info("Connecting to JMRI at %s", url)
            try:
                self._ws = websocket.WebSocketApp(
                    url,
                    on_open=self._on_open,
                    on_message=self._on_message,
                    on_error=self._on_error,
                    on_close=self._on_close,
                )
                self._ws.run_forever(ping_interval=30, ping_timeout=10)
            except Exception:
                logger.exception("JMRI WebSocket error")

            if self._stop_event.is_set():
                break

            logger.info("JMRI reconnecting in %ds...", backoff)
            self._stop_event.wait(backoff)
            backoff = min(backoff * 2, self._config.reconnect_interval)

    def _on_open(self, ws: websocket.WebSocket) -> None:
        logger.info("JMRI connected")
        # Subscribe to sensors and turnouts
        types_needed = {m.jmri_type.lower() for m in self._config.event_mappings}
        for t in types_needed:
            # JMRI JSON protocol: request list to start receiving updates
            msg = json.dumps({"type": t, "method": "list"})
            ws.send(msg)
            logger.info("Subscribed to JMRI %s updates", t)

    def _on_message(self, ws: websocket.WebSocket, message: str) -> None:
        try:
            data = json.loads(message)
        except json.JSONDecodeError:
            logger.debug("JMRI non-JSON message: %s", message[:100])
            return

        # JMRI sends individual items or lists
        items = data if isinstance(data, list) else [data]
        for item in items:
            self._process_item(item)

    def _process_item(self, item: dict) -> None:
        item_type = item.get("type", "").lower()
        item_data = item.get("data", {})
        name = item_data.get("name", "")
        state = str(item_data.get("state", "")).upper()

        # Map JMRI numeric states to names
        state = _normalize_state(item_type, state)

        key = (item_type, name, state)
        mapping = self._event_map.get(key)
        if mapping is None:
            return

        sound_id, loop = mapping
        logger.info("JMRI event matched: %s → playing %s", key, sound_id)
        try:
            self._audio.play(sound_id, loop=loop)
        except Exception:
            logger.exception("Error playing sound for JMRI event %s", key)

    def _on_error(self, ws: websocket.WebSocket, error: Exception) -> None:
        logger.warning("JMRI WebSocket error: %s", error)

    def _on_close(self, ws: websocket.WebSocket, close_status: int | None, close_msg: str | None) -> None:
        logger.info("JMRI connection closed (status=%s)", close_status)

    def stop(self) -> None:
        self._stop_event.set()
        if self._ws is not None:
            self._ws.close()
        if self._thread is not None:
            self._thread.join(timeout=5)
        logger.info("JMRI client stopped")


def _normalize_state(item_type: str, state: str) -> str:
    """Convert JMRI numeric states to named states."""
    # JMRI sensor states: 2=ACTIVE, 4=INACTIVE
    # JMRI turnout states: 2=CLOSED, 4=THROWN
    if item_type == "sensor":
        return {"2": "ACTIVE", "4": "INACTIVE"}.get(state, state)
    if item_type == "turnout":
        return {"2": "CLOSED", "4": "THROWN"}.get(state, state)
    return state
