from __future__ import annotations

import asyncio
import base64
import json
import urllib.request
from pathlib import Path
from typing import Any

from src.config_loader import AppConfig, load_config
from src.models import CharacterProfile
from src.utils import create_placeholder_png, ensure_dir, resolve_path, slugify


async def generate_all(
    characters: list[CharacterProfile | dict[str, Any]],
    config: AppConfig | None = None,
) -> dict[str, str]:
    app_config = config or load_config()
    cache_dir = ensure_dir(resolve_path(app_config.cache.dir) / "characters")
    outputs: dict[str, str] = {}

    for raw_character in characters:
        character = (
            raw_character
            if isinstance(raw_character, CharacterProfile)
            else CharacterProfile.from_dict(raw_character)
        )
        image_path = cache_dir / f"{slugify(character.name)}.png"
        if image_path.exists():
            outputs[character.name] = str(image_path)
            continue
        created = await asyncio.to_thread(
            _generate_remote_sync,
            character,
            image_path,
            app_config,
        )
        if not created:
            create_placeholder_png(image_path)
        outputs[character.name] = str(image_path)
    return outputs


def _generate_remote_sync(
    character: CharacterProfile,
    output_path: Path,
    config: AppConfig,
) -> bool:
    if not config.apis.atlas_base_url or not config.apis.atlas_api_key:
        return False

    url = config.apis.atlas_base_url.rstrip("/") + "/v1/images/generate"
    headers = {"Authorization": f"Bearer {config.apis.atlas_api_key}"}
    payload = {"prompt": character.appearance, "size": "1024x1024", "n": 1}

    try:
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={**headers, "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=90) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception:
        return False

    image_bytes = _extract_image_bytes(data)
    if not image_bytes:
        image_url = _extract_image_url(data)
        if not image_url:
            return False
        try:
            with urllib.request.urlopen(image_url, timeout=90) as response:
                image_bytes = response.read()
        except Exception:
            return False

    ensure_dir(output_path.parent)
    output_path.write_bytes(image_bytes)
    return True


def _extract_image_bytes(data: dict[str, Any]) -> bytes | None:
    candidates = [data.get("image_base64"), data.get("b64_json")]
    if isinstance(data.get("data"), list) and data["data"]:
        first = data["data"][0]
        candidates.extend([first.get("b64_json"), first.get("image_base64")])
    if isinstance(data.get("images"), list) and data["images"]:
        first = data["images"][0]
        candidates.extend([first.get("b64_json"), first.get("image_base64")])

    for candidate in candidates:
        if not candidate:
            continue
        try:
            return base64.b64decode(candidate)
        except Exception:
            continue
    return None


def _extract_image_url(data: dict[str, Any]) -> str | None:
    candidates = [data.get("image_url"), data.get("url")]
    if isinstance(data.get("data"), list) and data["data"]:
        first = data["data"][0]
        candidates.extend([first.get("url"), first.get("image_url")])
    if isinstance(data.get("images"), list) and data["images"]:
        first = data["images"][0]
        candidates.extend([first.get("url"), first.get("image_url")])

    for candidate in candidates:
        if candidate:
            return str(candidate)
    return None
