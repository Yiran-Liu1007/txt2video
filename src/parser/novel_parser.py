from __future__ import annotations

import hashlib
import math
import re
from typing import Any

from src.config_loader import AppConfig, load_config
from src.models import CharacterProfile, Dialogue, ParsedNovel, Scene
from src.utils import project_root, read_json, read_text, resolve_path, strip_json_fence, write_json


EMOTION_KEYWORDS = {
    "紧张": ["紧张", "危险", "追", "逃", "枪", "威胁", "惊", "慌"],
    "悲伤": ["哭", "泪", "离开", "失去", "绝望", "孤独", "悲"],
    "温馨": ["拥抱", "微笑", "家", "陪伴", "温暖", "安心"],
    "战斗": ["打", "战", "冲", "砍", "爆炸", "厮杀"],
    "神秘": ["黑暗", "迷雾", "影子", "秘密", "诡异", "未知"],
    "欢快": ["笑", "快乐", "轻松", "明亮", "热闹", "庆祝"],
    "平静": [],
}

EMOTION_VISUALS = {
    "紧张": "night street, dramatic lighting, close-up tension, cinematic realism",
    "悲伤": "rainy window light, muted color palette, quiet cinematic composition",
    "温馨": "warm indoor light, intimate framing, gentle cinematic atmosphere",
    "战斗": "dynamic movement, strong contrast, cinematic action framing",
    "神秘": "foggy environment, low key lighting, wide cinematic shot",
    "欢快": "bright daylight, lively movement, vibrant cinematic frame",
    "平静": "natural lighting, steady camera, wide cinematic establishing shot",
}

VOICE_POOL = ["male_01", "female_01", "male_02", "female_02", "narrator_01"]
SPEECH_VERB_PATTERN = r"(?:低声说|轻声说|回答|回道|说道|问道|喊道|说|问|喊|答|道)"


async def parse(novel_path: str, config: AppConfig | None = None) -> dict[str, Any]:
    app_config = config or load_config()
    cache_path = resolve_path(app_config.cache.dir) / "scenes" / "scenes.json"
    novel_text = read_text(resolve_path(novel_path))
    source_hash = hashlib.sha1(novel_text.encode("utf-8")).hexdigest()
    if app_config.cache.enabled and cache_path.exists():
        cached = read_json(cache_path)
        cached_meta = cached.get("_meta") or {}
        if cached_meta.get("source_hash") == source_hash:
            return _normalize_payload(cached)

    parsed = await _parse_with_llm(novel_text, app_config)
    if not parsed:
        parsed = _fallback_parse(novel_text)

    normalized = _normalize_payload(parsed)
    normalized["_meta"] = {"source_hash": source_hash, "source_path": str(resolve_path(novel_path))}
    write_json(cache_path, normalized)
    return normalized


async def _parse_with_llm(novel_text: str, config: AppConfig) -> dict[str, Any] | None:
    if config.apis.llm_provider != "anthropic" or not config.apis.anthropic_api_key:
        return None
    try:
        from anthropic import AsyncAnthropic
    except ImportError:
        return None

    prompt_template = read_text(project_root() / "prompts" / "scene_split.md")
    prompt = prompt_template.replace("{novel_text}", novel_text[:100_000])
    client = AsyncAnthropic(api_key=config.apis.anthropic_api_key)

    try:
        response = await client.messages.create(
            model=config.apis.llm_model,
            max_tokens=8_000,
            temperature=0.2,
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception:
        return None

    content_parts = []
    for block in getattr(response, "content", []):
        text_value = getattr(block, "text", "")
        if text_value:
            content_parts.append(text_value)

    raw_text = "\n".join(content_parts).strip()
    if not raw_text:
        return None

    try:
        import json

        return json.loads(strip_json_fence(raw_text))
    except Exception:
        return None


def _fallback_parse(novel_text: str) -> dict[str, Any]:
    chunks = _split_into_chunks(novel_text)
    characters: dict[str, CharacterProfile] = {
        "narrator": CharacterProfile(
            name="narrator",
            appearance="neutral narrator, no visible character portrait required",
            voice_id="narrator_01",
        )
    }
    scenes = []

    for index, chunk in enumerate(chunks, start=1):
        dialogue_dicts, names = _extract_dialogues(chunk)
        emotion = _infer_emotion(chunk)
        for name in sorted(names):
            if name not in characters:
                characters[name] = CharacterProfile(
                    name=name,
                    appearance=(
                        "young adult, black hair, simple everyday clothing, "
                        "natural expression, cinematic portrait"
                    ),
                    voice_id=VOICE_POOL[len(characters) % len(VOICE_POOL)],
                )
        if not dialogue_dicts:
            excerpt = _first_sentence(chunk)[:90]
            dialogue_dicts = [{"character": "narrator", "text": excerpt or "场景推进。"}]
        scenes.append(
            {
                "id": index,
                "emotion": emotion,
                "visual_description": _build_visual_description(chunk, emotion),
                "characters_in_scene": sorted(names) or ["narrator"],
                "dialogues": dialogue_dicts,
            }
        )

    return {
        "characters": [character.to_dict() for character in characters.values()],
        "scenes": scenes,
    }


def _split_into_chunks(novel_text: str) -> list[str]:
    paragraphs = [item.strip() for item in re.split(r"\n\s*\n", novel_text) if item.strip()]
    if not paragraphs:
        sentences = re.split(r"(?<=[。！？!?])", novel_text)
        paragraphs = [item.strip() for item in sentences if item.strip()]
    if len(paragraphs) <= 18:
        return paragraphs

    chunk_size = max(1, math.ceil(len(paragraphs) / 18))
    return [
        "\n".join(paragraphs[start : start + chunk_size])
        for start in range(0, len(paragraphs), chunk_size)
    ]


def _extract_dialogues(chunk: str) -> tuple[list[dict[str, str]], set[str]]:
    dialogues: list[dict[str, str]] = []
    names: set[str] = set()

    colon_pattern = re.compile(r"([\u4e00-\u9fffA-Za-z0-9_]{1,12})[：:]\s*([^\n]+)")
    for speaker, text in colon_pattern.findall(chunk):
        speaker = speaker.strip()
        text = _trim_dialogue_text(text)
        if not text:
            continue
        if speaker.lower() == "旁白":
            speaker = "narrator"
        dialogues.append({"character": speaker, "text": text})
        if speaker != "narrator":
            names.add(speaker)

    quote_pattern = re.compile(r"[“\"「](.*?)[”\"」]")
    for match in quote_pattern.finditer(chunk):
        text = _trim_dialogue_text(match.group(1))
        if not text or any(item["text"] == text for item in dialogues):
            continue
        before_context = chunk[max(0, match.start() - 12) : match.start()]
        after_context = chunk[match.end() : min(len(chunk), match.end() + 12)]
        speaker = _detect_speaker(before_context, after_context)
        dialogues.append({"character": speaker, "text": text})
        if speaker != "narrator":
            names.add(speaker)

    inferred_names = re.findall(
        rf"(?<![\u4e00-\u9fff])([\u4e00-\u9fff]{{1,4}}?)(?={SPEECH_VERB_PATTERN}){SPEECH_VERB_PATTERN}",
        chunk,
    )
    names.update(name for name in inferred_names if name not in {"自己", "大家", "众人"})
    return dialogues[:6], names


def _trim_dialogue_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" \n\t“”\"「」")


def _detect_speaker(before_context: str, after_context: str) -> str:
    speaker_pattern = rf"([\u4e00-\u9fff]{{1,4}}?)(?={SPEECH_VERB_PATTERN}){SPEECH_VERB_PATTERN}"
    after_match = re.search(
        rf"^\s*{speaker_pattern}",
        after_context,
    )
    if after_match:
        return after_match.group(1)

    before_match = re.search(
        rf"{speaker_pattern}\s*$",
        before_context,
    )
    if before_match:
        return before_match.group(1)

    return "narrator"


def _infer_emotion(text: str) -> str:
    scores = {
        emotion: sum(text.count(keyword) for keyword in keywords)
        for emotion, keywords in EMOTION_KEYWORDS.items()
    }
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "平静"


def _build_visual_description(text: str, emotion: str) -> str:
    setting = "cinematic scene adapted from a Chinese novel"
    if any(keyword in text for keyword in ["夜", "黑", "月"]):
        setting = "nighttime cinematic scene with realistic atmosphere"
    elif any(keyword in text for keyword in ["雨", "潮湿", "雷"]):
        setting = "rain-soaked cinematic scene with realistic texture"
    elif any(keyword in text for keyword in ["房间", "客厅", "屋", "室内"]):
        setting = "interior cinematic scene with grounded details"
    elif any(keyword in text for keyword in ["街", "路", "巷"]):
        setting = "urban street cinematic scene with layered depth"
    return f"{setting}, {EMOTION_VISUALS.get(emotion, EMOTION_VISUALS['平静'])}"


def _first_sentence(text: str) -> str:
    for sentence in re.split(r"(?<=[。！？!?])", text):
        sentence = sentence.strip()
        if sentence:
            return sentence
    return text.strip()


def _normalize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    parsed = ParsedNovel.from_dict(payload)
    characters = parsed.characters or [
        CharacterProfile(
            name="narrator",
            appearance="neutral narrator, no visible character portrait required",
            voice_id="narrator_01",
        )
    ]
    character_map = {character.name: character for character in characters}
    character_voice_map = {character.name: character.voice_id for character in characters}

    normalized_scenes = []
    for index, raw_scene in enumerate(payload.get("scenes", []), start=1):
        scene = Scene.from_dict(
            {
                "id": raw_scene.get("id", index),
                "emotion": raw_scene.get("emotion", "平静"),
                "visual_description": raw_scene.get("visual_description", ""),
                "characters_in_scene": raw_scene.get("characters_in_scene")
                or raw_scene.get("characters")
                or [],
                "dialogues": raw_scene.get("dialogues", []),
            },
            character_voice_map,
        )
        if not scene.characters_in_scene:
            detected = [dialogue.character for dialogue in scene.dialogues if dialogue.character]
            scene.characters_in_scene = sorted(
                {
                    name
                    for name in detected
                    if name in character_map and name != "narrator"
                }
            ) or ["narrator"]
        for dialogue in scene.dialogues:
            if dialogue.character not in character_map:
                character_map[dialogue.character] = CharacterProfile(
                    name=dialogue.character,
                    appearance=(
                        "young adult, black hair, everyday clothing, "
                        "natural look, cinematic portrait"
                    ),
                    voice_id=VOICE_POOL[len(character_map) % len(VOICE_POOL)],
                )
            dialogue.voice_id = character_map[dialogue.character].voice_id
        if not scene.dialogues:
            scene.dialogues = [
                Dialogue(character="narrator", text="场景推进。", voice_id="narrator_01")
            ]
        normalized_scenes.append(scene.to_dict())

    normalized_characters = [character.to_dict() for character in character_map.values()]
    return {"characters": normalized_characters, "scenes": normalized_scenes}
