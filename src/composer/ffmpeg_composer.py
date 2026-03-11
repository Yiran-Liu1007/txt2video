from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Iterable

from src.config_loader import AppConfig, load_config
from src.models import SceneRender
from src.utils import (
    ensure_dir,
    escape_subtitle_path,
    resolution_to_size,
    resolve_path,
    run_command,
    write_srt,
)


def compose(
    scenes: list[SceneRender],
    output_path: str,
    config: AppConfig | None = None,
) -> str:
    app_config = config or load_config()
    output = resolve_path(output_path)
    ensure_dir(output.parent)
    temp_dir = ensure_dir(resolve_path(app_config.cache.dir) / "composed")
    ordered_scenes = sorted(scenes, key=lambda item: item.scene_id)

    scene_files = []
    for scene in ordered_scenes:
        scene_output = temp_dir / f"scene_{scene.scene_id}_final.mp4"
        _compose_scene(scene, scene_output, app_config)
        scene_files.append(scene_output)

    stitched = temp_dir / "stitched.mp4"
    _concat_scenes(scene_files, stitched, app_config)

    srt_path = output.parent / "subtitles.srt"
    _write_global_subtitles(ordered_scenes, srt_path)

    if app_config.output.subtitle:
        escaped_srt = escape_subtitle_path(srt_path)
        run_command(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(stitched),
                "-vf",
                f"subtitles='{escaped_srt}'",
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(output),
            ]
        )
    else:
        shutil.copy2(stitched, output)

    return str(output)


def _compose_scene(scene: SceneRender, output_path: Path, config: AppConfig) -> None:
    width, height = resolution_to_size(config.video.resolution)
    duration = max(scene.duration, 0.1)
    video_filter = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={config.video.fps}[v]"
    )

    cmd = ["ffmpeg", "-y", "-i", scene.video_path, "-i", scene.audio_path]
    filter_parts = [video_filter]
    map_audio = "[a1]"
    filter_parts.append(f"[1:a]apad,atrim=duration={duration:.3f}[a1]")
    if scene.bgm_path:
        cmd.extend(["-stream_loop", "-1", "-i", scene.bgm_path])
        filter_parts.append(
            f"[2:a]volume={config.output.bgm_volume_db}dB,"
            f"atrim=duration={duration:.3f},asetpts=N/SR/TB[a2]"
        )
        filter_parts.append(
            f"[a1][a2]amix=inputs=2:duration=longest:dropout_transition=0,"
            f"atrim=duration={duration:.3f}[aout]"
        )
        map_audio = "[aout]"

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[v]",
            "-map",
            map_audio,
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(config.video.fps),
            "-movflags",
            "+faststart",
            str(output_path),
        ]
    )
    run_command(cmd)


def _concat_scenes(scene_files: Iterable[Path], output_path: Path, config: AppConfig) -> None:
    files = list(scene_files)
    if not files:
        raise RuntimeError("No scene files to compose")
    if len(files) == 1:
        shutil.copy2(files[0], output_path)
        return

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as handle:
        concat_file = Path(handle.name)
        for file_path in files:
            safe_path = str(file_path.resolve()).replace("'", r"'\''")
            handle.write(f"file '{safe_path}'\n")

    try:
        run_command(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_file),
                "-c",
                "copy",
                str(output_path),
            ]
        )
    finally:
        if concat_file.exists():
            os.unlink(concat_file)


def _write_global_subtitles(scenes: list[SceneRender], output_path: Path) -> None:
    cues = []
    offset = 0.0
    for scene in scenes:
        for subtitle in scene.subtitles:
            cues.append((offset + subtitle.start, offset + subtitle.end, subtitle.text))
        offset += scene.duration
    write_srt(cues, output_path)
