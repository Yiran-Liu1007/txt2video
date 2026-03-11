from __future__ import annotations

import base64
import json
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any, Iterable


MINIMAL_PNG_BASE64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4////fwAJ"
    "+AP7L0Y5WQAAAABJRU5ErkJggg=="
)


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def resolve_path(path_like: str | Path) -> Path:
    path = Path(path_like)
    return path if path.is_absolute() else project_root() / path


def ensure_dir(path_like: str | Path) -> Path:
    path = Path(path_like)
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_text(path_like: str | Path) -> str:
    return Path(path_like).read_text(encoding="utf-8")


def write_json(path_like: str | Path, data: dict[str, Any]) -> Path:
    path = Path(path_like)
    ensure_dir(path.parent)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def read_json(path_like: str | Path) -> dict[str, Any]:
    return json.loads(Path(path_like).read_text(encoding="utf-8"))


def slugify(text: str) -> str:
    normalized = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", text.strip())
    normalized = re.sub(r"_+", "_", normalized)
    return normalized.strip("_") or "item"


def strip_json_fence(raw: str) -> str:
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned)
    cleaned = re.sub(r"```$", "", cleaned)
    if cleaned.startswith("{") and cleaned.endswith("}"):
        return cleaned
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    return match.group(0) if match else cleaned


def run_command(args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(args, check=False, capture_output=True, text=True)
    if check and result.returncode != 0:
        stderr = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"Command failed: {' '.join(args)}\n{stderr}")
    return result


def has_command(command: str) -> bool:
    return shutil.which(command) is not None


def ffprobe_duration(path_like: str | Path) -> float:
    path = Path(path_like)
    if not path.exists():
        return 0.0
    if has_command("ffprobe"):
        result = run_command(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            check=False,
        )
        try:
            return max(0.0, float((result.stdout or "0").strip()))
        except ValueError:
            pass
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as handle:
            if handle.getframerate() == 0:
                return 0.0
            return handle.getnframes() / float(handle.getframerate())
    return 0.0


def create_placeholder_png(path_like: str | Path) -> Path:
    path = Path(path_like)
    ensure_dir(path.parent)
    path.write_bytes(base64.b64decode(MINIMAL_PNG_BASE64))
    return path


def estimate_speech_duration(text: str) -> float:
    compact = re.sub(r"\s+", "", text)
    punctuation_bonus = len(re.findall(r"[，。！？!?；;,.]", compact)) * 0.08
    return max(1.2, min(12.0, max(1, len(compact)) * 0.22 + punctuation_bonus))


def create_silence_wav(
    path_like: str | Path,
    duration: float,
    sample_rate: int = 16000,
) -> Path:
    path = Path(path_like)
    ensure_dir(path.parent)
    frames = int(max(duration, 0.1) * sample_rate)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(b"\x00\x00" * frames)
    return path


def concat_wav_files(
    input_paths: Iterable[str | Path],
    output_path: str | Path,
    gap_seconds: float = 0.2,
) -> float:
    source_paths = [Path(item) for item in input_paths]
    if not source_paths:
        create_silence_wav(output_path, 1.0)
        return 1.0

    with wave.open(str(source_paths[0]), "rb") as template:
        sample_rate = template.getframerate()
        channels = template.getnchannels()
        sample_width = template.getsampwidth()

    gap_frames = int(max(gap_seconds, 0.0) * sample_rate)
    silence_chunk = b"\x00" * gap_frames * channels * sample_width
    total_frames = 0
    output = Path(output_path)
    ensure_dir(output.parent)

    with wave.open(str(output), "wb") as sink:
        sink.setnchannels(channels)
        sink.setsampwidth(sample_width)
        sink.setframerate(sample_rate)
        for index, source_path in enumerate(source_paths):
            with wave.open(str(source_path), "rb") as source:
                if (
                    source.getframerate() != sample_rate
                    or source.getnchannels() != channels
                    or source.getsampwidth() != sample_width
                ):
                    raise ValueError(f"Incompatible wav format: {source_path}")
                sink.writeframes(source.readframes(source.getnframes()))
                total_frames += source.getnframes()
            if index < len(source_paths) - 1 and gap_frames:
                sink.writeframes(silence_chunk)
                total_frames += gap_frames
    return total_frames / float(sample_rate)


def resolution_to_size(resolution: str) -> tuple[int, int]:
    mapping = {
        "1080p": (1920, 1080),
        "720p": (1280, 720),
        "480p": (854, 480),
    }
    return mapping.get(resolution, (1920, 1080))


def create_placeholder_video(
    path_like: str | Path,
    duration: float,
    resolution: str,
    fps: int,
) -> Path:
    width, height = resolution_to_size(resolution)
    path = Path(path_like)
    ensure_dir(path.parent)
    run_command(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x141414:s={width}x{height}:r={fps}:d={max(duration, 1.0):.3f}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ]
    )
    return path


def seconds_to_srt_timestamp(seconds: float) -> str:
    milliseconds = int(round(max(seconds, 0.0) * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def write_srt(cues: Iterable[tuple[float, float, str]], output_path: str | Path) -> Path:
    path = Path(output_path)
    ensure_dir(path.parent)
    lines = []
    for index, (start, end, text) in enumerate(cues, start=1):
        lines.append(str(index))
        lines.append(
            f"{seconds_to_srt_timestamp(start)} --> {seconds_to_srt_timestamp(end)}"
        )
        lines.append(text.strip())
        lines.append("")
    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    return path


def escape_subtitle_path(path_like: str | Path) -> str:
    path = str(Path(path_like).resolve())
    path = path.replace("\\", "\\\\")
    path = path.replace(":", "\\:")
    path = path.replace("'", r"\'")
    return path


def find_first_input_txt(input_path: str | Path | None) -> Path:
    if input_path:
        path = resolve_path(input_path)
        if path.exists():
            return path
    candidates = sorted((project_root() / "input").glob("*.txt"))
    if not candidates:
        raise FileNotFoundError("No TXT file found under input/")
    return candidates[0]
