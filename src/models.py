from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class CharacterProfile:
    name: str
    appearance: str
    voice_id: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CharacterProfile":
        return cls(
            name=str(data.get("name", "")).strip() or "narrator",
            appearance=str(data.get("appearance", "")).strip()
            or "young adult, black hair, simple clothing, cinematic portrait",
            voice_id=str(data.get("voice_id", "")).strip() or "narrator_01",
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "appearance": self.appearance,
            "voice_id": self.voice_id,
        }


@dataclass(slots=True)
class Dialogue:
    character: str
    text: str
    voice_id: str
    start_time: float = 0.0
    duration: float = 0.0
    audio_path: str = ""

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
        character_voice_map: dict[str, str] | None = None,
    ) -> "Dialogue":
        character = str(data.get("character", "narrator")).strip() or "narrator"
        voice_map = character_voice_map or {}
        return cls(
            character=character,
            text=str(data.get("text", "")).strip(),
            voice_id=str(data.get("voice_id", "")).strip()
            or voice_map.get(character, "narrator_01"),
            start_time=float(data.get("start_time", 0.0) or 0.0),
            duration=float(data.get("duration", 0.0) or 0.0),
            audio_path=str(data.get("audio_path", "")).strip(),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "character": self.character,
            "text": self.text,
            "voice_id": self.voice_id,
            "start_time": self.start_time,
            "duration": self.duration,
            "audio_path": self.audio_path,
        }


@dataclass(slots=True)
class Scene:
    id: int
    emotion: str
    visual_description: str
    characters_in_scene: list[str] = field(default_factory=list)
    dialogues: list[Dialogue] = field(default_factory=list)

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
        character_voice_map: dict[str, str] | None = None,
    ) -> "Scene":
        raw_characters = data.get("characters_in_scene") or data.get("characters") or []
        dialogues = [
            Dialogue.from_dict(item, character_voice_map)
            for item in data.get("dialogues", [])
            if str(item.get("text", "")).strip()
        ]
        return cls(
            id=int(data.get("id", 0) or 0),
            emotion=str(data.get("emotion", "平静")).strip() or "平静",
            visual_description=str(data.get("visual_description", "")).strip(),
            characters_in_scene=[str(item).strip() for item in raw_characters if str(item).strip()],
            dialogues=dialogues,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "emotion": self.emotion,
            "visual_description": self.visual_description,
            "characters_in_scene": self.characters_in_scene,
            "dialogues": [dialogue.to_dict() for dialogue in self.dialogues],
        }


@dataclass(slots=True)
class SubtitleCue:
    start: float
    end: float
    text: str


@dataclass(slots=True)
class SceneRender:
    scene_id: int
    duration: float
    video_path: str
    audio_path: str
    bgm_path: str | None
    dialogues: list[Dialogue] = field(default_factory=list)
    subtitles: list[SubtitleCue] = field(default_factory=list)


@dataclass(slots=True)
class ParsedNovel:
    characters: list[CharacterProfile]
    scenes: list[Scene]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ParsedNovel":
        characters = [CharacterProfile.from_dict(item) for item in data.get("characters", [])]
        character_voice_map = {character.name: character.voice_id for character in characters}
        scenes = [
            Scene.from_dict(item, character_voice_map)
            for item in data.get("scenes", [])
            if int(item.get("id", 0) or 0) >= 0
        ]
        return cls(characters=characters, scenes=scenes)

    def character_map(self) -> dict[str, CharacterProfile]:
        return {character.name: character for character in self.characters}

    def to_dict(self) -> dict[str, Any]:
        return {
            "characters": [character.to_dict() for character in self.characters],
            "scenes": [scene.to_dict() for scene in self.scenes],
        }
