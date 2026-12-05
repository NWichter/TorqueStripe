import os
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter()
NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,80}\.(mp4|png|jpg|webp)$")
TYPES = {"mp4": "video/mp4", "png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


def media_dir() -> Path:
    return Path(os.getenv("SFS_MEDIA_DIR", "/data/media"))


@router.get("/api/media/{name}")
def media(name: str) -> FileResponse:
    """Files that show SFS document content: served from the server, never from the repo."""
    if not NAME.match(name):
        raise HTTPException(404, "Not found.")
    p = media_dir() / name
    if not p.is_file():
        raise HTTPException(404, "Not found.")
    return FileResponse(p, media_type=TYPES[name.rsplit(".", 1)[1]], headers={"Cache-Control": "public, max-age=300"})
