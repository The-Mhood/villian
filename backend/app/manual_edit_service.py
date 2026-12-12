from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from collections import deque
from queue import Empty, Queue
from threading import Event, Thread
from typing import Callable
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.media_utils import file_sha256, find_media_executable
from app.photo_editing import apply_photo_plan, validate_operation
from app.schemas import Confidence, ManualEditResponse, PhotoEditPlan, PlannedPhotoOperation, PlannedVideoOperation, TimelineClip, VideoEditPlan
from app.video_editing import apply_video_plan, probe_video, validate_video_operation


def _atomic_json(destination: Path, payload: dict[str, object]) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="villian-", suffix=".tmp", dir=destination.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, destination)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def _safe_relative_path(project_directory: Path, value: object) -> Path:
    relative = Path(str(value))
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Edit state contains an unsafe media path")
    resolved = (project_directory / relative).resolve()
    if project_directory.resolve() not in resolved.parents or not resolved.is_file():
        raise FileNotFoundError("Edit base media file is missing")
    return resolved


def _resolve_base(
    project_directory: Path,
    source_asset_id: str,
    source_relative_path: str,
    current_edit_state: dict[str, object],
    mode: str,
) -> tuple[Path, str]:
    state_mode = current_edit_state.get("mode")
    state_source_id = current_edit_state.get("source_asset_id")
    if state_source_id == source_asset_id and state_mode == f"manual-{mode}":
        base_relative = current_edit_state.get("base_output_path")
        if not base_relative:
            raise ValueError("Manual edit state is missing its stable base output")
        return _safe_relative_path(project_directory, base_relative), str(base_relative)
    if state_source_id == source_asset_id and state_mode == "viralize":
        viralize_output = current_edit_state.get("output_path")
        if viralize_output:
            return _safe_relative_path(project_directory, viralize_output), str(viralize_output)
    return _safe_relative_path(project_directory, source_relative_path), source_relative_path


def apply_manual_photo_edit(
    project_id: str,
    project_directory: Path,
    source_asset_id: str,
    source_relative_path: str,
    source_original_path: Path,
    current_edit_state: dict[str, object],
    operations: list[PlannedPhotoOperation],
) -> ManualEditResponse:
    if any(operation.operation == "generative_edit" for operation in operations):
        raise ValueError("Manual photo controls cannot invoke generative editing")
    for operation in operations:
        validate_operation(operation)
    base_path, base_relative = _resolve_base(project_directory, source_asset_id, source_relative_path, current_edit_state, "photo")
    plan = PhotoEditPlan(summary="User-applied manual photo adjustments.", operations=operations, confidence=Confidence.HIGH, provider="local-planner")
    run_id, snapshot_id = uuid4().hex, uuid4().hex
    snapshot = {
        "snapshot_id": snapshot_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": "before-manual-photo-edit",
        "project_id": project_id,
        "source_asset_id": source_asset_id,
        "edit_state": current_edit_state,
    }
    _atomic_json(project_directory / "snapshots" / f"{snapshot_id}.json", snapshot)

    suffix = base_path.suffix.lower()
    if suffix in {".heic", ".tif", ".tiff"}:
        suffix = ".jpg"
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        suffix = ".jpg"
    renders = project_directory / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    output_relative = Path("renders") / f"{run_id}{suffix}"
    output_path = project_directory / output_relative
    temporary_output = renders / f".{run_id}.tmp{suffix}"
    original_hash = file_sha256(source_original_path)
    try:
        quality_checks = apply_photo_plan(base_path, temporary_output, plan)
        quality_checks["source_asset_preserved"] = file_sha256(source_original_path) == original_hash
        if not quality_checks.get("output_decodes") or not quality_checks.get("source_asset_preserved"):
            raise RuntimeError("Manual photo edit failed required output/source-integrity checks")
        os.replace(temporary_output, output_path)
    except Exception:
        temporary_output.unlink(missing_ok=True)
        raise

    next_edit_state: dict[str, object] = {
        "mode": "manual-photo",
        "source_asset_id": source_asset_id,
        "base_output_path": base_relative,
        "output_path": output_relative.as_posix(),
        "manual_plan": plan.model_dump(mode="json"),
        "snapshot_id": snapshot_id,
        "quality_checks": quality_checks,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return ManualEditResponse(
        status="ready",
        run_id=run_id,
        snapshot_id=snapshot_id,
        output_url=f"/api/projects/{project_id}/renders/{run_id}",
        edit_state=next_edit_state,
        quality_checks=quality_checks,
        message="Manual photo adjustments applied from a stable base; the previous edit state is recoverable.",
    )


def apply_manual_video_edit(
    project_id: str,
    project_directory: Path,
    source_asset_id: str,
    source_relative_path: str,
    source_original_path: Path,
    current_edit_state: dict[str, object],
    operations: list[PlannedVideoOperation],
) -> ManualEditResponse:
    base_path, base_relative = _resolve_base(project_directory, source_asset_id, source_relative_path, current_edit_state, "video")
    profile = probe_video(base_path)
    for operation in operations:
        validate_video_operation(operation, profile)
    plan = VideoEditPlan(summary="User-applied manual video adjustments.", operations=operations, confidence=Confidence.HIGH, provider="local-planner")
    run_id, snapshot_id = uuid4().hex, uuid4().hex
    snapshot = {
        "snapshot_id": snapshot_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": "before-manual-video-edit",
        "project_id": project_id,
        "source_asset_id": source_asset_id,
        "edit_state": current_edit_state,
    }
    _atomic_json(project_directory / "snapshots" / f"{snapshot_id}.json", snapshot)

    renders = project_directory / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    output_relative = Path("renders") / f"{run_id}.mp4"
    output_path = project_directory / output_relative
    temporary_output = renders / f".{run_id}.tmp.mp4"
    original_hash = file_sha256(source_original_path)
    try:
        quality_checks = apply_video_plan(base_path, temporary_output, plan)
        quality_checks["source_asset_preserved"] = file_sha256(source_original_path) == original_hash
        if not quality_checks.get("output_decodes") or not quality_checks.get("source_asset_preserved"):
            raise RuntimeError("Manual video edit failed required output/source-integrity checks")
        os.replace(temporary_output, output_path)
    except Exception:
        temporary_output.unlink(missing_ok=True)
        raise

    next_edit_state: dict[str, object] = {
        "mode": "manual-video",
        "source_asset_id": source_asset_id,
        "base_output_path": base_relative,
        "output_path": output_relative.as_posix(),
        "manual_plan": plan.model_dump(mode="json"),
        "snapshot_id": snapshot_id,
        "quality_checks": quality_checks,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return ManualEditResponse(
        status="ready",
        run_id=run_id,
        snapshot_id=snapshot_id,
        output_url=f"/api/projects/{project_id}/renders/{run_id}",
        edit_state=next_edit_state,
        quality_checks=quality_checks,
        message="Manual video adjustments applied from a stable base; the previous edit state is recoverable.",
    )


class TimelineRenderCancelled(Exception):
    """Raised when a user cancels an active timeline render."""


def _run_ffmpeg_with_progress(
    command: list[str],
    *,
    expected_duration: float,
    stage: str,
    progress_callback: Callable[[float, str], None] | None,
    cancel_event: Event | None,
    progress_start: float,
    progress_span: float,
    timeout_seconds: float = 900,
) -> None:
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    started_at = time.monotonic()
    progress_lines: Queue[str | None] = Queue()
    stderr_tail: deque[str] = deque(maxlen=100)

    def drain_progress() -> None:
        if process.stdout is None:
            progress_lines.put(None)
            return
        try:
            for line in iter(process.stdout.readline, ""):
                progress_lines.put(line)
        finally:
            progress_lines.put(None)

    def drain_stderr() -> None:
        if process.stderr is None:
            return
        for line in iter(process.stderr.readline, ""):
            stderr_tail.append(line)

    progress_reader = Thread(target=drain_progress, daemon=True, name="villian-ffmpeg-progress")
    stderr_reader = Thread(target=drain_stderr, daemon=True, name="villian-ffmpeg-stderr")
    progress_reader.start()
    stderr_reader.start()

    def stop_process() -> None:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    stdout_done = False
    try:
        while True:
            if cancel_event is not None and cancel_event.is_set():
                stop_process()
                raise TimelineRenderCancelled("Timeline render cancelled by user.")
            if time.monotonic() - started_at > timeout_seconds:
                stop_process()
                raise subprocess.TimeoutExpired(command, timeout_seconds)
            try:
                line = progress_lines.get(timeout=0.2)
            except Empty:
                if stdout_done and process.poll() is not None:
                    break
                continue
            if line is None:
                stdout_done = True
                if process.poll() is not None:
                    break
                continue
            key, separator, value = line.strip().partition("=")
            if separator and key == "out_time" and progress_callback is not None:
                try:
                    hours, minutes, seconds = value.split(":")
                    elapsed = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
                    ratio = min(1.0, max(0.0, elapsed / max(expected_duration, 0.001)))
                    progress_callback(min(99.0, progress_start + ratio * progress_span), stage)
                except (ValueError, TypeError):
                    pass
        return_code = process.wait()
        progress_reader.join(timeout=1)
        stderr_reader.join(timeout=1)
        stderr_text = "".join(stderr_tail)
        if return_code != 0:
            raise subprocess.CalledProcessError(return_code, command, stderr=stderr_text)
        if cancel_event is not None and cancel_event.is_set():
            raise TimelineRenderCancelled("Timeline render cancelled by user.")
    except Exception:
        stop_process()
        raise
    finally:
        progress_reader.join(timeout=1)
        stderr_reader.join(timeout=1)
        if process.stdout is not None:
            process.stdout.close()
        if process.stderr is not None:
            process.stderr.close()


def _build_multi_clip_filter_graph(
    clips: list[tuple[TimelineClip, Path, str]],
    profiles: list[dict[str, object]],
    target_width: int,
    target_height: int,
    target_fps: float,
    audio_present: bool,
) -> str:
    """Normalize each segment and synthesize silence for clips lacking audio."""
    filter_parts: list[str] = []
    concat_inputs: list[str] = []
    for index, ((clip, _, _), profile) in enumerate(zip(clips, profiles)):
        video_label = f"v{index}"
        video_filters = (
            f"[{index}:v:0]trim=start={clip.start_seconds:.3f}:end={clip.end_seconds:.3f},"
            f"setpts=PTS-STARTPTS,scale={target_width}:{target_height}:force_original_aspect_ratio=decrease,"
            f"pad={target_width}:{target_height}:(ow-iw)/2:(oh-ih)/2,fps={target_fps:.3f},format=yuv420p"
        )
        segment_duration = clip.end_seconds - clip.start_seconds
        if clip.video_fade_out_seconds > 0:
            fade_start = max(0.0, segment_duration - clip.video_fade_out_seconds)
            video_filters += f",fade=t=out:st={fade_start:.3f}:d={clip.video_fade_out_seconds:.3f}:color=black"
        video_filters += f"[{video_label}]"
        filter_parts.append(video_filters)
        concat_inputs.append(f"[{video_label}]")
        if audio_present:
            audio_label = f"a{index}"
            segment_duration = clip.end_seconds - clip.start_seconds
            if profile.get("audio_present"):
                audio_filter = (
                    f"[{index}:a:0]atrim=start={clip.start_seconds:.3f}:end={clip.end_seconds:.3f},"
                    f"asetpts=PTS-STARTPTS,aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
                )
            else:
                audio_filter = (
                    f"anullsrc=r=48000:cl=stereo:d={segment_duration:.3f},"
                    f"aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS"
                )
            if clip.audio_volume_factor != 1.0:
                audio_filter += f",volume={clip.audio_volume_factor:.3f}"
            if clip.audio_fade_in_seconds > 0:
                audio_filter += f",afade=t=in:st=0:d={clip.audio_fade_in_seconds:.3f}"
            if clip.audio_fade_out_seconds > 0:
                fade_start = max(0.0, segment_duration - clip.audio_fade_out_seconds)
                audio_filter += f",afade=t=out:st={fade_start:.3f}:d={clip.audio_fade_out_seconds:.3f}"
            audio_filter += f"[{audio_label}]"
            filter_parts.append(audio_filter)
            concat_inputs.append(f"[{audio_label}]")
    if not any(clip.transition_out == "crossfade" for clip, _, _ in clips[:-1]):
        filter_parts.append(
            "".join(concat_inputs)
            + f"concat=n={len(clips)}:v=1:a={1 if audio_present else 0}[vout]"
            + ("[aout]" if audio_present else "")
        )
        return ";".join(filter_parts)

    current_video = "v0"
    current_audio = "a0"
    accumulated_duration = clips[0][0].end_seconds - clips[0][0].start_seconds
    for index in range(1, len(clips)):
        previous_clip = clips[index - 1][0]
        next_clip = clips[index][0]
        next_video = f"v{index}"
        next_audio = f"a{index}"
        video_output = f"vx{index}"
        audio_output = f"ax{index}"
        if previous_clip.transition_out == "crossfade":
            transition_duration = previous_clip.transition_duration_seconds
            transition_offset = max(0.0, accumulated_duration - transition_duration)
            filter_parts.append(
                f"[{current_video}][{next_video}]xfade=transition=fade:"
                f"duration={transition_duration:.3f}:offset={transition_offset:.3f}[{video_output}]"
            )
            if audio_present:
                filter_parts.append(
                    f"[{current_audio}][{next_audio}]acrossfade=d={transition_duration:.3f}:c1=tri:c2=tri[{audio_output}]"
                )
            accumulated_duration += next_clip.end_seconds - next_clip.start_seconds - transition_duration
        else:
            filter_parts.append(f"[{current_video}][{next_video}]concat=n=2:v=1:a=0[{video_output}]")
            if audio_present:
                filter_parts.append(f"[{current_audio}][{next_audio}]concat=n=2:v=0:a=1[{audio_output}]")
            accumulated_duration += next_clip.end_seconds - next_clip.start_seconds
        current_video = video_output
        current_audio = audio_output
    filter_parts.append(f"[{current_video}]null[vout]")
    if audio_present:
        filter_parts.append(f"[{current_audio}]anull[aout]")
    return ";".join(filter_parts)


def render_multi_clip_timeline(
    project_id: str,
    project_directory: Path,
    current_edit_state: dict[str, object],
    clips: list[tuple[TimelineClip, Path, str]],
    progress_callback: Callable[[float, str], None] | None = None,
    cancel_event: Event | None = None,
) -> ManualEditResponse:
    """Render ordered, trimmed local video clips into one immutable timeline output."""
    if not clips:
        raise ValueError("Timeline must contain at least one clip")
    profiles = [probe_video(path) for _, path, _ in clips]
    audio_present = any(bool(profile.get("audio_present")) for profile in profiles)
    target_width = int(profiles[0]["width"])
    target_height = int(profiles[0]["height"])
    target_width -= target_width % 2
    target_height -= target_height % 2
    target_fps = float(profiles[0].get("fps") or 30.0)
    expected_duration = 0.0
    for index, ((clip, _, _), profile) in enumerate(zip(clips, profiles)):
        duration = profile.get("duration_seconds")
        if duration is None or clip.end_seconds > float(duration) + 0.05:
            raise ValueError("Timeline clip end exceeds its source duration")
        segment_duration = clip.end_seconds - clip.start_seconds
        if index < len(clips) - 1 and clip.transition_out == "crossfade":
            next_duration = clips[index + 1][0].end_seconds - clips[index + 1][0].start_seconds
            if clip.transition_duration_seconds > next_duration:
                raise ValueError("Crossfade duration cannot exceed the next clip's segment duration")
        expected_duration += segment_duration
    expected_duration -= sum(
        clip.transition_duration_seconds
        for clip, _, _ in clips[:-1]
        if clip.transition_out == "crossfade"
    )

    run_id, snapshot_id = uuid4().hex, uuid4().hex
    snapshot = {
        "snapshot_id": snapshot_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": "before-multi-clip-timeline-render",
        "project_id": project_id,
        "edit_state": current_edit_state,
    }
    _atomic_json(project_directory / "snapshots" / f"{snapshot_id}.json", snapshot)
    renders = project_directory / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    output_relative = Path("renders") / f"{run_id}.mp4"
    output_path = project_directory / output_relative
    temporary_output = renders / f".{run_id}.tmp.mp4"
    command = [find_media_executable("ffmpeg") or "ffmpeg", "-y", "-v", "error"]
    for _, path, _ in clips:
        command.extend(["-i", str(path)])
    filter_graph = _build_multi_clip_filter_graph(clips, profiles, target_width, target_height, target_fps, audio_present)
    command.extend(["-filter_complex", filter_graph, "-map", "[vout]"])
    if audio_present:
        command.extend(["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"])
    else:
        command.extend(["-an"])
    command.extend(["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-stats_period", "0.25", "-progress", "pipe:1", "-nostats", str(temporary_output)])
    source_hashes = [file_sha256(path) for _, path, _ in clips]
    try:
        if cancel_event is not None and cancel_event.is_set():
            raise TimelineRenderCancelled("Timeline render cancelled by user.")
        if progress_callback is not None:
            progress_callback(5.0, "rendering")
        _run_ffmpeg_with_progress(
            command,
            expected_duration=expected_duration,
            stage="rendering",
            progress_callback=progress_callback,
            cancel_event=cancel_event,
            progress_start=5.0,
            progress_span=80.0,
        )
        if cancel_event is not None and cancel_event.is_set():
            raise TimelineRenderCancelled("Timeline render cancelled by user.")
        if progress_callback is not None:
            progress_callback(86.0, "verifying")
        rendered_profile = probe_video(temporary_output)
        ffmpeg = find_media_executable("ffmpeg") or "ffmpeg"
        decode_command = [ffmpeg, "-v", "error", "-i", str(temporary_output), "-stats_period", "0.25", "-progress", "pipe:1", "-nostats", "-f", "null", "-"]
        _run_ffmpeg_with_progress(
            decode_command,
            expected_duration=expected_duration,
            stage="verifying",
            progress_callback=progress_callback,
            cancel_event=cancel_event,
            progress_start=86.0,
            progress_span=13.0,
        )
        if abs(float(rendered_profile.get("duration_seconds") or 0) - expected_duration) > max(0.75, expected_duration * 0.03):
            raise RuntimeError("Timeline render duration does not match the requested clip sequence")
        originals_preserved = all(file_sha256(path) == digest for (_, path, _), digest in zip(clips, source_hashes))
        if not originals_preserved:
            raise RuntimeError("A source original changed during timeline rendering")
        if cancel_event is not None and cancel_event.is_set():
            raise TimelineRenderCancelled("Timeline render cancelled by user.")
        if progress_callback is not None:
            progress_callback(99.0, "saving")
        os.replace(temporary_output, output_path)
        if progress_callback is not None:
            progress_callback(100.0, "completed")
    except Exception:
        temporary_output.unlink(missing_ok=True)
        raise

    next_state: dict[str, object] = {
        "mode": "timeline",
        "output_path": output_relative.as_posix(),
        "run_id": run_id,
        "snapshot_id": snapshot_id,
        "timeline_clips": [clip.model_dump(mode="json") for clip, _, _ in clips],
        "quality_checks": {
            "output_decodes": True,
            "source_original_preserved": originals_preserved,
            "output_resolution": f"{rendered_profile['width']}x{rendered_profile['height']}",
            "output_duration_seconds": round(float(rendered_profile.get("duration_seconds") or 0), 3),
            "output_audio_present": bool(rendered_profile.get("audio_present")),
            "output_file_bytes": output_path.stat().st_size,
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return ManualEditResponse(
        status="ready",
        run_id=run_id,
        snapshot_id=snapshot_id,
        output_url=f"/api/projects/{project_id}/renders/{run_id}",
        edit_state=next_state,
        quality_checks=next_state["quality_checks"],
        message="Multi-clip timeline rendered and decoded. Source originals remain unchanged; the previous project state is recoverable.",
    )
