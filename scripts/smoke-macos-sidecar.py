#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from uuid import uuid4


def request_json(base_url: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=data,
        headers={"Content-Type": "application/json"} if data is not None else {},
        method="POST" if data is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"API {path} returned {error.code}: {body}") from error


def upload_video(base_url: str, project_id: str, video_path: Path) -> str:
    boundary = f"----VillianDesktopSmoke{uuid4().hex}"
    chunks = [
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{video_path.name}"\r\n'
            "Content-Type: video/mp4\r\n\r\n"
        ).encode("utf-8"),
        video_path.read_bytes(),
        b"\r\n",
    ]
    for field_name, value in (("media_kind", "video"), ("category", "media")):
        chunks.extend([
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{field_name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode("utf-8")
        ])
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    request = urllib.request.Request(
        f"{base_url}/api/projects/{project_id}/assets",
        data=b"".join(chunks),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            project = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Asset upload returned {error.code}: {body}") from error
    asset = next((item for item in project["assets"] if item["original_name"] == video_path.name), None)
    if asset is None:
        raise RuntimeError(f"Uploaded asset was not found in project response: {video_path.name}")
    return asset["id"]


def create_fixture_videos(work_dir: Path) -> tuple[Path, Path]:
    work_dir.mkdir(parents=True, exist_ok=True)
    first = work_dir / "smoke-first.mp4"
    second = work_dir / "smoke-second.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=24:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", str(first),
        ],
        check=True,
        timeout=60,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "color=c=blue:size=640x360:rate=30:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=660:sample_rate=48000:duration=2",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", str(second),
        ],
        check=True,
        timeout=60,
    )
    return first, second


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--work-dir", required=True, type=Path)
    args = parser.parse_args()
    base_url = args.base_url.rstrip("/")

    first, second = create_fixture_videos(args.work_dir)
    _, project = request_json(base_url, "/api/projects", {"title": "Packaged sidecar smoke test"})
    project_id = project["id"]
    first_asset_id = upload_video(base_url, project_id, first)
    second_asset_id = upload_video(base_url, project_id, second)

    status, job = request_json(
        base_url,
        f"/api/projects/{project_id}/timeline/render",
        {
            "clips": [
                {"clip_id": "a" * 32, "asset_id": first_asset_id, "start_seconds": 0.25, "end_seconds": 1.25},
                {"clip_id": "b" * 32, "asset_id": second_asset_id, "start_seconds": 0.25, "end_seconds": 1.25},
            ]
        },
    )
    if status != 202:
        raise RuntimeError(f"Timeline render expected HTTP 202, got {status}")
    job_id = job["job_id"]
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        _, job = request_json(base_url, f"/api/projects/{project_id}/timeline/jobs/{job_id}")
        if job["status"] == "completed":
            break
        if job["status"] in {"failed", "cancelled"}:
            raise RuntimeError(f"Timeline render {job['status']}: {job.get('error') or job.get('message')}")
        time.sleep(0.25)
    else:
        raise TimeoutError("Packaged timeline render did not finish within 90 seconds")

    result = job.get("result")
    if not result:
        raise RuntimeError("Completed timeline job did not include a render result")
    checks = result["quality_checks"]
    if checks.get("output_decodes") is not True or checks.get("source_original_preserved") is not True:
        raise RuntimeError(f"Timeline output quality checks failed: {checks}")
    if checks.get("output_audio_present") is not True:
        raise RuntimeError(f"Timeline output lost its audio stream: {checks}")
    duration = float(checks.get("output_duration_seconds", 0))
    if abs(duration - 2.0) > 0.75:
        raise RuntimeError(f"Timeline output duration was unexpected: {duration}")

    render_id = result["run_id"]
    output_url = f"{base_url}/api/projects/{project_id}/renders/{render_id}"
    with urllib.request.urlopen(output_url, timeout=30) as response:
        output_bytes = response.read()
    if len(output_bytes) < 1024 or output_bytes[4:8] != b"ftyp":
        raise RuntimeError("Rendered response is not a valid MP4 file")
    downloaded = args.work_dir / "smoke-rendered.mp4"
    downloaded.write_bytes(output_bytes)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type", "-of", "json", str(downloaded)],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    probe_payload = json.loads(probe.stdout)
    stream_types = {stream["codec_type"] for stream in probe_payload.get("streams", [])}
    if not {"video", "audio"}.issubset(stream_types):
        raise RuntimeError(f"Output is missing expected streams: {stream_types}")

    print(
        "Packaged API+FFmpeg integration smoke passed: "
        f"async job={job_id}, MP4 bytes={len(output_bytes)}, duration={duration:.3f}s, "
        f"streams={sorted(stream_types)}, QC={checks}"
    )


if __name__ == "__main__":
    main()
