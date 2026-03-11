from __future__ import annotations

import argparse
import asyncio
import json

from src.bgm import match as match_bgm
from src.characters import generate_all
from src.composer import compose
from src.config_loader import AppConfig, load_config
from src.models import Dialogue, ParsedNovel, Scene, SceneRender, SubtitleCue
from src.parser import parse as parse_novel
from src.tts import build_scene_audio, synthesize
from src.utils import ensure_dir, find_first_input_txt, resolve_path, write_json
from src.video import build_visual_prompt, generate as generate_video


def _build_subtitles(dialogues: list[Dialogue]) -> list[SubtitleCue]:
    subtitles = []
    for dialogue in dialogues:
        if not dialogue.text:
            continue
        text = dialogue.text if dialogue.character == "narrator" else f"{dialogue.character}：{dialogue.text}"
        subtitles.append(
            SubtitleCue(
                start=dialogue.start_time,
                end=dialogue.start_time + dialogue.duration,
                text=text,
            )
        )
    return subtitles


async def process_scene(
    scene: Scene,
    project: ParsedNovel,
    config: AppConfig,
    character_images: dict[str, str],
    semaphore: asyncio.Semaphore,
) -> SceneRender:
    dialogues = await synthesize(scene.id, scene.dialogues, config)
    audio_path, duration, dialogues = build_scene_audio(scene.id, dialogues, config)
    prompt = build_visual_prompt(scene, project.character_map())
    reference_images = [character_images[name] for name in scene.characters_in_scene if name in character_images]

    async with semaphore:
        video_path = await generate_video(
            scene.id,
            prompt,
            duration,
            config=config,
            reference_images=reference_images,
        )

    return SceneRender(
        scene_id=scene.id,
        duration=duration,
        video_path=video_path,
        audio_path=audio_path,
        bgm_path=match_bgm(scene.emotion, duration, config),
        dialogues=dialogues,
        subtitles=_build_subtitles(dialogues),
    )


async def run_pipeline(input_path: str | None, output_path: str, config_path: str) -> dict[str, object]:
    config = load_config(config_path)
    resolved_input = find_first_input_txt(input_path)
    resolved_output = resolve_path(output_path)
    ensure_dir(resolved_output.parent)

    parsed_payload = await parse_novel(str(resolved_input), config)
    project = ParsedNovel.from_dict(parsed_payload)
    character_images = await generate_all(project.characters, config)
    semaphore = asyncio.Semaphore(config.video.max_concurrent)

    failures = []
    scene_results = []

    async def _capture_scene(scene: Scene) -> tuple[int, SceneRender | None, str | None]:
        try:
            return scene.id, await process_scene(scene, project, config, character_images, semaphore), None
        except Exception as exc:
            return scene.id, None, str(exc)

    tasks = [asyncio.create_task(_capture_scene(scene)) for scene in project.scenes]
    for task in asyncio.as_completed(tasks):
        scene_id, result, error = await task
        if error:
            failures.append({"scene_id": scene_id, "error": error})
        elif result is not None:
            scene_results.append(result)

    if not scene_results:
        raise RuntimeError("All scene jobs failed; no video could be composed")

    final_output = compose(scene_results, str(resolved_output), config)
    report = {
        "input": str(resolved_input),
        "output": final_output,
        "scene_count": len(project.scenes),
        "success_count": len(scene_results),
        "failures": failures,
    }
    write_json(resolved_output.parent / "report.json", report)
    return report


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Novel to video batch pipeline")
    parser.add_argument("--input", help="Input TXT path, defaults to first file under input/")
    parser.add_argument("--output", default="output/final_1080p.mp4", help="Output video path")
    parser.add_argument("--config", default="config/config.yaml", help="Config YAML path")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    report = asyncio.run(run_pipeline(args.input, args.output, args.config))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
