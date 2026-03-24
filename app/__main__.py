import uvicorn

from app.config import load_settings

settings = load_settings()
uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)
