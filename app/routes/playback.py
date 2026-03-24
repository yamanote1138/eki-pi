import logging
import subprocess

from fastapi import APIRouter, HTTPException, Query, Request

from app import actions

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/play/{sound_id}")
def play_sound(request: Request, sound_id: str, loop: bool = Query(False)):
    audio = request.app.state.audio
    result = audio.play(sound_id, loop=loop)
    if result is None:
        raise HTTPException(404, detail=f"Sound not found: {sound_id}")
    return result


@router.get("/stop")
def stop_all(request: Request):
    request.app.state.audio.stop()
    return {"status": "stopped"}


@router.get("/stop/{sound_id}")
def stop_sound(request: Request, sound_id: str):
    audio = request.app.state.audio
    if audio.resolve(sound_id) is None:
        raise HTTPException(404, detail=f"Sound not found: {sound_id}")
    audio.stop(sound_id)
    return {"status": "stopped", "sound_id": sound_id}


@router.get("/random")
def play_random(request: Request):
    audio = request.app.state.audio
    result = actions.play_random(audio)
    if result is None:
        raise HTTPException(404, detail="No sounds available")
    return result


@router.get("/announcement")
def play_announcement_pair(request: Request):
    audio = request.app.state.audio
    result = actions.play_announcement_pair(audio)
    if result is None:
        raise HTTPException(404, detail="No announcement pairs available")
    return result


@router.get("/eki-melo")
def play_random_eki_melo(request: Request):
    audio = request.app.state.audio
    result = actions.play_random_from(audio, "eki-melo")
    if result is None:
        raise HTTPException(404, detail="No eki-melo sounds available")
    return result


@router.get("/list")
def list_sounds(request: Request):
    return request.app.state.audio.list_sounds()


@router.get("/volume")
def get_volumes(request: Request):
    return request.app.state.audio.get_volumes()


@router.get("/volume/{category}/{level}")
def set_volume(request: Request, category: str, level: int):
    audio = request.app.state.audio
    if level < 0 or level > 100:
        raise HTTPException(400, detail="Volume must be 0-100")
    actual = audio.set_volume(category, level)
    return audio.get_volumes()


@router.get("/shutdown")
def shutdown_pi(request: Request):
    from app.main import IS_PI

    if not IS_PI:
        return {
            "status": "denied",
            "message": (
                "This is a Mac, you absolute donut. "
                "What exactly did you think was going to happen? "
                "Go find the actual Pi if you want to shut something down."
            ),
        }

    logger.info("Shutdown requested via Web UI")
    subprocess.Popen(["sudo", "shutdown", "-h", "now"])
    return {"status": "ok", "message": "Shutting down... goodbye, cruel world."}
