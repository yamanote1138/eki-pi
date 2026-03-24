import json
import logging
import threading
import time

import websocket  # websocket-client

from app import actions
from app.audio import AudioManager
from app.config import JMRIConfig

logger = logging.getLogger(__name__)

# Default JMRI heartbeat is 15s; we send a ping at half that interval
DEFAULT_HEARTBEAT_MS = 15000
class JMRIClient:
    def __init__(self, config: JMRIConfig, audio: AudioManager) -> None:
        self._config = config
        self._audio = audio
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._ws: websocket.WebSocketApp | None = None
        self._heartbeat_timer: threading.Timer | None = None
        self._heartbeat_interval: float = DEFAULT_HEARTBEAT_MS / 1000.0

        # Pre-build lookup: (type, name, state) -> (action, sound_id, loop)
        self._event_map: dict[tuple[str, str, str], tuple[str, str, bool]] = {}
        for m in config.event_mappings:
            key = (m.jmri_type.lower(), m.jmri_name, m.jmri_state.upper())
            self._event_map[key] = (m.action, m.sound, m.loop)
            logger.info("JMRI mapping: %s → %s %s", key, m.action, m.sound or "")

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True, name="jmri-client")
        self._thread.start()

    def _run(self) -> None:
        """Main loop: connect, listen, reconnect on failure."""
        url = f"ws://{self._config.host}:{self._config.port}/json/"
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
                # Disable websocket-client's own ping — we handle keepalive
                # via JMRI's application-level heartbeat protocol instead.
                self._ws.run_forever()
            except Exception:
                logger.exception("JMRI WebSocket error")

            self._stop_heartbeat()

            if self._stop_event.is_set():
                break

            logger.info("JMRI reconnecting in %ds...", backoff)
            self._stop_event.wait(backoff)
            backoff = min(backoff * 2, self._config.reconnect_interval)

    def _on_open(self, ws: websocket.WebSocket) -> None:
        logger.info("JMRI connected")
        # Subscribe to each individual sensor/turnout by name.
        # JMRI JSON protocol: sending {"type":"sensor","data":{"name":"X"}}
        # registers interest and JMRI will push state changes for that item.
        subscribed: set[tuple[str, str]] = set()
        for m in self._config.event_mappings:
            key = (m.jmri_type.lower(), m.jmri_name)
            if key in subscribed:
                continue
            subscribed.add(key)
            msg = json.dumps({"type": m.jmri_type.lower(), "data": {"name": m.jmri_name}})
            ws.send(msg)
            logger.info("Subscribed to JMRI %s %s", m.jmri_type, m.jmri_name)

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

        # Handle JMRI hello — extract heartbeat interval and start keepalive
        if item_type == "hello":
            hb_ms = item_data.get("heartbeat", DEFAULT_HEARTBEAT_MS)
            self._heartbeat_interval = hb_ms / 1000.0
            logger.info("JMRI heartbeat interval: %.1fs", self._heartbeat_interval)
            self._start_heartbeat()
            return

        # Handle JMRI pong (response to our ping) — just ignore
        if item_type == "pong":
            return

        name = item_data.get("name", "")
        state = str(item_data.get("state", "")).upper()

        # Map JMRI numeric states to names
        state = _normalize_state(item_type, state)

        logger.debug("JMRI item: type=%s name=%s state=%s", item_type, name, state)

        key = (item_type, name, state)
        mapping = self._event_map.get(key)
        if mapping is None:
            return

        action, sound_id, loop = mapping
        logger.info("JMRI event: %s → %s", key, action)
        self._dispatch(action, sound_id, loop)

    def _dispatch(self, action: str, sound_id: str, loop: bool) -> None:
        """Execute an action."""
        try:
            if action == "stop":
                self._audio.stop()
            elif action == "random":
                actions.play_random(self._audio)
            elif action == "next":
                actions.play_next(self._audio)
            elif action == "announcement_pair":
                actions.play_announcement_pair(self._audio)
            elif action == "random_from":
                actions.play_random_from(self._audio, sound_id)
            elif action == "stop_or_background":
                actions.stop_or_background(self._audio)
            elif action == "play":
                self._audio.play(sound_id, loop=loop)
        except Exception:
            logger.exception("Error dispatching action %s", action)

    # -- Heartbeat keepalive --------------------------------------------------

    def _start_heartbeat(self) -> None:
        """Schedule periodic pings to keep the JMRI connection alive."""
        self._stop_heartbeat()
        self._schedule_ping()

    def _schedule_ping(self) -> None:
        # Send ping at half the heartbeat interval to stay well within deadline
        interval = self._heartbeat_interval / 2.0
        self._heartbeat_timer = threading.Timer(interval, self._send_ping)
        self._heartbeat_timer.daemon = True
        self._heartbeat_timer.start()

    def _send_ping(self) -> None:
        if self._stop_event.is_set():
            return
        try:
            if self._ws and self._ws.sock and self._ws.sock.connected:
                self._ws.send(json.dumps({"type": "ping"}))
                logger.debug("JMRI heartbeat ping sent")
        except Exception:
            logger.debug("JMRI heartbeat ping failed")
            return
        self._schedule_ping()

    def _stop_heartbeat(self) -> None:
        if self._heartbeat_timer is not None:
            self._heartbeat_timer.cancel()
            self._heartbeat_timer = None

    # -- Lifecycle -------------------------------------------------------------

    def _on_error(self, ws: websocket.WebSocket, error: Exception) -> None:
        logger.warning("JMRI WebSocket error: %s", error)

    def _on_close(self, ws: websocket.WebSocket, close_status: int | None, close_msg: str | None) -> None:
        self._stop_heartbeat()
        logger.info("JMRI connection closed (status=%s)", close_status)

    def stop(self) -> None:
        self._stop_event.set()
        self._stop_heartbeat()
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
