import logging
import platform
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import actions
from app.audio import AudioManager
from app.config import load_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger(__name__)

IS_PI = platform.machine() in ("armv6l", "armv7l", "aarch64")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = load_settings()
    settings.sound_dir.mkdir(parents=True, exist_ok=True)

    audio = AudioManager(settings.sound_dir, settings.audio)
    app.state.settings = settings
    app.state.audio = audio

    # GPIO — only on Pi hardware
    gpio_handler = None
    if IS_PI and settings.gpio.enabled:
        try:
            from app.gpio_handler import GPIOHandler

            gpio = settings.gpio
            gpio_handler = GPIOHandler(
                config=gpio,
                actions={
                    gpio.pin_top: ("announcement", lambda: actions.play_announcement_pair(audio)),
                    gpio.pin_middle: ("eki-melo", lambda: actions.play_random_from(audio, "eki-melo")),
                    gpio.pin_bottom: ("stop/bg", lambda: actions.stop_or_background(audio)),
                },
            )
            gpio_handler.start()
            logger.info("GPIO handler started (pins %d/%d/%d)",
                        gpio.pin_top, gpio.pin_middle, gpio.pin_bottom)
        except ImportError:
            logger.warning("RPi.GPIO not available — GPIO disabled")
    elif not IS_PI:
        logger.info("Not running on Pi — GPIO disabled")

    # JMRI WebSocket client
    jmri_client = None
    if settings.jmri.enabled:
        try:
            from app.jmri_client import JMRIClient

            jmri_client = JMRIClient(config=settings.jmri, audio=audio)
            jmri_client.start()
            logger.info("JMRI client started (%s:%d)", settings.jmri.host, settings.jmri.port)
        except Exception:
            logger.exception("Failed to start JMRI client")

    sounds = audio.list_sounds()
    logger.info("eki-pi ready — %d sounds loaded", len(sounds))

    yield

    # Shutdown
    if jmri_client is not None:
        jmri_client.stop()
    if gpio_handler is not None:
        gpio_handler.stop()
    audio.cleanup()
    logger.info("eki-pi shut down")


app = FastAPI(title="eki-pi", description="Model railway sound service", lifespan=lifespan)

from app.routes.playback import router as playback_router  # noqa: E402
from app.routes.upload import router as upload_router  # noqa: E402

app.include_router(playback_router, prefix="/api")
app.include_router(upload_router, prefix="/api")

STATIC_DIR = Path(__file__).parent.parent / "static"


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
