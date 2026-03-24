from fastapi import APIRouter, HTTPException, Query, Request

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
    result = audio.play_random()
    if result is None:
        raise HTTPException(404, detail="No sounds available")
    return result


@router.get("/announcement")
def play_announcement_pair(request: Request):
    audio = request.app.state.audio
    result = audio.play_announcement_pair()
    if result is None:
        raise HTTPException(404, detail="No announcement pairs available")
    return result


@router.get("/eki-melo")
def play_random_eki_melo(request: Request):
    audio = request.app.state.audio
    result = audio.play_random_from("eki-melo")
    if result is None:
        raise HTTPException(404, detail="No eki-melo sounds available")
    return result


@router.get("/list")
def list_sounds(request: Request):
    return request.app.state.audio.list_sounds()


@router.get("/volume")
def get_volume(request: Request):
    audio = request.app.state.audio
    return {"volume": audio.get_volume(), "max_volume": audio.get_max_volume()}


@router.get("/volume/{level}")
def set_volume(request: Request, level: int):
    audio = request.app.state.audio
    if level < 0 or level > 100:
        raise HTTPException(400, detail="Volume must be 0-100")
    actual = audio.set_volume(level)
    return {"volume": actual, "max_volume": audio.get_max_volume()}
