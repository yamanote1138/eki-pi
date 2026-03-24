from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request, UploadFile

from app.config import ALLOWED_EXTENSIONS, CATEGORIES

router = APIRouter()

MAX_UPLOAD_SIZE = 50 * 1024 * 1024  # 50MB


@router.post("/upload")
async def upload_sound(request: Request, file: UploadFile, category: str = Query("")):
    if file.filename is None:
        raise HTTPException(400, detail="No filename provided")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            400,
            detail=f"Invalid file type: {ext}. Allowed: {', '.join(ALLOWED_EXTENSIONS)}",
        )

    sound_dir: Path = request.app.state.settings.sound_dir
    if category:
        if category not in CATEGORIES:
            raise HTTPException(400, detail=f"Invalid category: {category}")
        dest_dir = sound_dir / category
        dest_dir.mkdir(parents=True, exist_ok=True)
    else:
        dest_dir = sound_dir
    dest = dest_dir / file.filename

    content = await file.read()
    if len(content) > MAX_UPLOAD_SIZE:
        raise HTTPException(413, detail="File too large (max 50MB)")

    dest.write_bytes(content)
    request.app.state.audio.invalidate_cache()

    return {
        "status": "uploaded",
        "filename": file.filename,
        "id": Path(file.filename).stem,
        "category": category,
        "size": len(content),
    }
