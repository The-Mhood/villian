from pathlib import Path

import pytest

from app.media_utils import find_media_executable


def test_find_media_executable_prefers_configured_bundle_path(tmp_path, monkeypatch):
    binary = tmp_path / "ffmpeg"
    binary.write_text("fake executable")
    monkeypatch.setenv("VILLIAN_FFMPEG_PATH", str(binary))
    monkeypatch.setattr("app.media_utils.shutil.which", lambda name: None)
    assert find_media_executable("ffmpeg") == str(binary.resolve())


def test_find_media_executable_falls_back_to_path_when_configured_path_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_FFPROBE_PATH", str(tmp_path / "missing-ffprobe"))
    monkeypatch.setattr("app.media_utils.shutil.which", lambda name: "/usr/bin/ffprobe" if name == "ffprobe" else None)
    assert find_media_executable("ffprobe") == "/usr/bin/ffprobe"


def test_find_media_executable_rejects_unsupported_name():
    with pytest.raises(ValueError, match="Unsupported media executable"):
        find_media_executable("ffplay")
