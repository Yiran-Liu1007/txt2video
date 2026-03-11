from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(slots=True)
class ApiConfig:
    atlas_base_url: str = ""
    atlas_api_key: str = ""
    llm_provider: str = "anthropic"
    llm_model: str = "claude-haiku-4-5"
    anthropic_api_key: str = ""
    tts_provider: str = "azure"
    azure_tts_key: str = ""
    azure_tts_region: str = "eastasia"
    freesound_api_key: str = ""


@dataclass(slots=True)
class VideoConfig:
    resolution: str = "1080p"
    model: str = "seeddance-1.5-pro"
    max_concurrent: int = 3
    segment_max_duration: int = 12
    fps: int = 30


@dataclass(slots=True)
class OutputConfig:
    bgm_volume_db: int = -15
    subtitle: bool = True
    output_dir: str = "output/"


@dataclass(slots=True)
class CacheConfig:
    enabled: bool = True
    dir: str = "cache/"


@dataclass(slots=True)
class AppConfig:
    apis: ApiConfig = field(default_factory=ApiConfig)
    video: VideoConfig = field(default_factory=VideoConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    cache: CacheConfig = field(default_factory=CacheConfig)


def _coerce(cls: type[Any], payload: dict[str, Any] | None) -> Any:
    data = payload or {}
    values = {}
    for field_info in cls.__dataclass_fields__.values():
        values[field_info.name] = data.get(field_info.name, field_info.default)
    return cls(**values)


def load_config(config_path: str | Path | None = None) -> AppConfig:
    path = Path(config_path or "config/config.yaml")
    if not path.is_absolute():
        path = Path.cwd() / path
    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    return AppConfig(
        apis=_coerce(ApiConfig, raw.get("apis")),
        video=_coerce(VideoConfig, raw.get("video")),
        output=_coerce(OutputConfig, raw.get("output")),
        cache=_coerce(CacheConfig, raw.get("cache")),
    )
