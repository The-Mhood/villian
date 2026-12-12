from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path


def file_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def find_media_executable(name: str) -> str | None:
    """Resolve FFmpeg tools, preferring an explicit desktop-bundle path."""
    environment_keys = {
        "ffmpeg": "VILLIAN_FFMPEG_PATH",
        "ffprobe": "VILLIAN_FFPROBE_PATH",
    }
    environment_key = environment_keys.get(name)
    if environment_key is None:
        raise ValueError(f"Unsupported media executable: {name}")
    configured = os.environ.get(environment_key)
    if configured:
        path = Path(configured).expanduser()
        if path.is_file():
            return str(path.resolve())
    return shutil.which(name)
