from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

from src.config_loader import AppConfig, load_config
from src.utils import create_silence_wav, ensure_dir, resolve_path, slugify


EMOTION_TAGS = {
    "紧张": ["tense", "suspense", "thriller"],
    "悲伤": ["sad", "melancholy", "emotional"],
    "温馨": ["warm", "gentle", "peaceful"],
    "战斗": ["action", "intense", "epic"],
    "神秘": ["mysterious", "dark ambient"],
    "欢快": ["happy", "upbeat", "cheerful"],
    "平静": ["ambient", "calm", "relaxing"],
}


def match(emotion: str, duration: float, config: AppConfig | None = None) -> str:
    app_config = config or load_config()
    bgm_dir = ensure_dir(resolve_path(app_config.cache.dir) / "bgm")
    emotion_key = emotion if emotion in EMOTION_TAGS else "平静"
    duration_key = int(max(duration, 1.0) * 10)

    remote_candidate = bgm_dir / f"{slugify(emotion_key)}.mp3"
    if remote_candidate.exists():
        return str(remote_candidate)

    if app_config.apis.freesound_api_key:
        if _download_from_freesound(emotion_key, remote_candidate, app_config.apis.freesound_api_key):
            return str(remote_candidate)

    fallback = bgm_dir / f"{slugify(emotion_key)}_{duration_key}.wav"
    if not fallback.exists():
        create_silence_wav(fallback, max(duration, 1.0))
    return str(fallback)


def _download_from_freesound(emotion: str, output_path: Path, api_key: str) -> bool:
    tags = " ".join(EMOTION_TAGS.get(emotion, EMOTION_TAGS["平静"]))
    params = urllib.parse.urlencode(
        {
            "query": tags,
            "fields": "id,name,previews,duration",
            "page_size": 5,
            "token": api_key,
        }
    )
    url = f"https://freesound.org/apiv2/search/text/?{params}"
    try:
        with urllib.request.urlopen(url, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:
        return False

    for item in payload.get("results") or []:
        previews = item.get("previews") or {}
        preview_url = previews.get("preview-hq-mp3") or previews.get("preview-lq-mp3")
        if not preview_url:
            continue
        try:
            with urllib.request.urlopen(preview_url, timeout=30) as response:
                ensure_dir(output_path.parent)
                output_path.write_bytes(response.read())
            return True
        except Exception:
            continue
    return False
