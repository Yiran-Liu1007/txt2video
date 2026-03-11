from __future__ import annotations

import asyncio
import base64
import json
import math
import urllib.request
from pathlib import Path
from typing import Any, Iterable

from src.config_loader import AppConfig, load_config
from src.models import CharacterProfile, Scene
from src.utils import create_placeholder_video, ensure_dir, ffprobe_duration, resolve_path


EMOTION_STYLE = {
    "紧张": "dramatic lighting, high contrast, shallow depth of field",
    "悲伤": "soft lighting, desaturated, slow motion",
    "温馨": "warm golden hour, soft bokeh",
    "战斗": "dynamic angle, motion blur, intense energy",
    "神秘": "fog, low key lighting, wide shot",
    "欢快": "bright, vibrant colors, handheld camera",
    "平静": "static shot, natural lighting, wide establishing shot",
}


def build_visual_prompt(scene: Scene, character_map: dict[str, CharacterProfile]) -> str:
    appearance_lines = []
    for name in scene.characters_in_scene:
        character = character_map.get(name)
        if character and character.name != "narrator":
            appearance_lines.append(character.appearance)
    appearance_text = "; ".join(appearance_lines) or "no visible protagonist"
    style = EMOTION_STYLE.get(scene.emotion, EMOTION_STYLE["平静"])
    prompt = (
        f"{appearance_text}, {scene.visual_description}, "
        f"cinematic composition, 8K, photorealistic, {style}"
    )
    return prompt[:500]


async def generate(
    scene_id: int,
    prompt: str,
    duration: float,
    config: AppConfig | None = None,
    reference_images: Iterable[str] | None = None,
) -> str:
    app_config = config or load_config()
    video_dir = ensure_dir(resolve_path(app_config.cache.dir) / "video")
    output_path = video_dir / f"scene_{scene_id}.mp4"
    if output_path.exists() and ffprobe_duration(output_path) > 0.1:
        return str(output_path)

    created = False
    created = await asyncio.to_thread(
        _generate_remote_sync,
        output_path,
        prompt,
        duration,
        app_config,
        reference_images,
    )

    if not created:
        create_placeholder_video(
            output_path,
            max(duration, 1.0),
            app_config.video.resolution,
            app_config.video.fps,
        )
    return str(output_path)


def _generate_remote_sync(
    output_path: Path,
    prompt: str,
    duration: float,
    config: AppConfig,
    reference_images: Iterable[str] | None,
) -> bool:
    if not config.apis.atlas_base_url or not config.apis.atlas_api_key:
        return False

    url = config.apis.atlas_base_url.rstrip("/") + "/v1/video/generate"
    headers = {"Authorization": f"Bearer {config.apis.atlas_api_key}"}
    payload: dict[str, Any] = {
        "model": config.video.model,
        "prompt": prompt,
        "duration": max(1, math.ceil(duration)),
        "resolution": config.video.resolution,
    }
    encoded_reference = _first_reference_image(reference_images)
    if encoded_reference:
        payload["first_frame_image"] = encoded_reference

    try:
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={**headers, "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception:
        return False

    direct_video_url = _extract_video_url(data)
    if direct_video_url:
        return _download_video_sync(direct_video_url, output_path)

    task_id = _extract_task_id(data)
    status_url = _extract_status_url(data, config, task_id)
    if not status_url:
        return False

    for _ in range(120):
        import time

        time.sleep(5)
        try:
            request = urllib.request.Request(status_url, headers=headers, method="GET")
            with urllib.request.urlopen(request, timeout=60) as response:
                status_data = json.loads(response.read().decode("utf-8"))
        except Exception:
            return False
        status = str(status_data.get("status", "")).lower()
        if status in {"failed", "error", "cancelled"}:
            return False
        video_url = _extract_video_url(status_data)
        if video_url:
            return _download_video_sync(video_url, output_path)
        if status in {"completed", "succeeded", "success"}:
            break
    return False


def _first_reference_image(reference_images: Iterable[str] | None) -> str | None:
    for path_like in reference_images or []:
        path = Path(path_like)
        if not path.exists():
            continue
        try:
            return base64.b64encode(path.read_bytes()).decode("utf-8")
        except Exception:
            continue
    return None


def _extract_task_id(data: dict[str, Any]) -> str | None:
    candidates = [data.get("task_id"), data.get("id"), data.get("job_id")]
    nested = data.get("data")
    if isinstance(nested, dict):
        candidates.extend([nested.get("task_id"), nested.get("id")])
    for candidate in candidates:
        if candidate:
            return str(candidate)
    return None


def _extract_status_url(data: dict[str, Any], config: AppConfig, task_id: str | None) -> str | None:
    candidates = [data.get("status_url"), data.get("poll_url")]
    nested = data.get("data")
    if isinstance(nested, dict):
        candidates.extend([nested.get("status_url"), nested.get("poll_url")])
    for candidate in candidates:
        if candidate:
            return str(candidate)
    if task_id:
        return config.apis.atlas_base_url.rstrip("/") + f"/v1/video/tasks/{task_id}"
    return None


def _extract_video_url(data: dict[str, Any]) -> str | None:
    candidates = [data.get("video_url"), data.get("url"), data.get("download_url")]
    nested = data.get("data")
    if isinstance(nested, dict):
        candidates.extend([nested.get("video_url"), nested.get("url"), nested.get("download_url")])
    for candidate in candidates:
        if candidate:
            return str(candidate)
    return None


def _download_video_sync(url: str, output_path: Path) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=120) as response:
            ensure_dir(output_path.parent)
            output_path.write_bytes(response.read())
        return True
    except Exception:
        return False
