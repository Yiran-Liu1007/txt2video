from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from src.config_loader import AppConfig, load_config
from src.models import Dialogue
from src.utils import (
    concat_wav_files,
    create_silence_wav,
    ensure_dir,
    estimate_speech_duration,
    ffprobe_duration,
    resolve_path,
)


VOICE_MAP = {
    "male_01": "zh-CN-YunxiNeural",
    "female_01": "zh-CN-XiaoxiaoNeural",
    "male_02": "zh-CN-YunyangNeural",
    "female_02": "zh-CN-XiaochenNeural",
    "narrator_01": "zh-CN-XiaoyiNeural",
}
DEFAULT_GAP_SECONDS = 0.2


async def synthesize(
    scene_id: int,
    dialogues: list[Dialogue | dict[str, Any]],
    config: AppConfig | None = None,
) -> list[Dialogue]:
    app_config = config or load_config()
    audio_dir = ensure_dir(resolve_path(app_config.cache.dir) / "audio")
    outputs: list[Dialogue] = []

    for index, raw_dialogue in enumerate(dialogues, start=1):
        dialogue = raw_dialogue if isinstance(raw_dialogue, Dialogue) else Dialogue.from_dict(raw_dialogue)
        audio_path = audio_dir / f"scene_{scene_id}_{index}.wav"
        if audio_path.exists():
            dialogue.audio_path = str(audio_path)
            dialogue.duration = ffprobe_duration(audio_path)
            outputs.append(dialogue)
            continue

        created = False
        if app_config.apis.tts_provider == "azure" and app_config.apis.azure_tts_key:
            created = await _synthesize_with_azure(dialogue, audio_path, app_config)
        if not created:
            create_silence_wav(audio_path, estimate_speech_duration(dialogue.text))

        dialogue.audio_path = str(audio_path)
        dialogue.duration = ffprobe_duration(audio_path) or estimate_speech_duration(dialogue.text)
        outputs.append(dialogue)
    return outputs


def build_scene_audio(
    scene_id: int,
    dialogues: list[Dialogue],
    config: AppConfig | None = None,
) -> tuple[str, float, list[Dialogue]]:
    app_config = config or load_config()
    audio_dir = ensure_dir(resolve_path(app_config.cache.dir) / "audio")
    track_path = audio_dir / f"scene_{scene_id}_mix.wav"

    cursor = 0.0
    for index, dialogue in enumerate(dialogues):
        dialogue.start_time = cursor
        cursor += dialogue.duration
        if index < len(dialogues) - 1:
            cursor += DEFAULT_GAP_SECONDS

    total_duration = concat_wav_files(
        [dialogue.audio_path for dialogue in dialogues],
        track_path,
        gap_seconds=DEFAULT_GAP_SECONDS,
    )
    return str(track_path), total_duration, dialogues


async def _synthesize_with_azure(
    dialogue: Dialogue,
    output_path: Path,
    config: AppConfig,
) -> bool:
    try:
        import azure.cognitiveservices.speech as speechsdk
    except ImportError:
        return False

    def _run() -> bool:
        speech_config = speechsdk.SpeechConfig(
            subscription=config.apis.azure_tts_key,
            region=config.apis.azure_tts_region,
        )
        speech_config.speech_synthesis_voice_name = VOICE_MAP.get(
            dialogue.voice_id,
            VOICE_MAP["narrator_01"],
        )
        speech_config.set_speech_synthesis_output_format(
            speechsdk.SpeechSynthesisOutputFormat.Riff16Khz16BitMonoPcm
        )
        audio_config = speechsdk.audio.AudioOutputConfig(filename=str(output_path))
        synthesizer = speechsdk.SpeechSynthesizer(
            speech_config=speech_config,
            audio_config=audio_config,
        )
        result = synthesizer.speak_text_async(dialogue.text).get()
        return result.reason == speechsdk.ResultReason.SynthesizingAudioCompleted

    try:
        return await asyncio.to_thread(_run)
    except Exception:
        return False
