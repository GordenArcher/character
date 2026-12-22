import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from ml.voice.data.transcript import (
    clean_transcript_text,
    group_transcript_segments,
    load_transcript_segments,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
PRIVATE_AUDIO_ROOT = PROJECT_ROOT / "assets" / "audio" / "private"
PROCESSED_ROOT = PROJECT_ROOT / "ml" / "datasets" / "processed"
DEFAULT_SOURCE = PRIVATE_AUDIO_ROOT / "mabel_voice.m4a"
DEFAULT_TRANSCRIPT = (
    PROCESSED_ROOT / "mabel" / "mabel_voice_transcript_large_en.json"
)
DEFAULT_OUTPUT = PROCESSED_ROOT / "mabel" / "finetune_v1"
DEFAULT_VOICE_ID = "mabel"
DEFAULT_LANGUAGE = "en"
DEFAULT_SAMPLE_RATE = 32000
CLIP_PADDING_SECONDS = 0.12
HASH_BLOCK_SIZE = 1024 * 1024


# Voice recordings and derived transcripts are sensitive, so writes stay inside
# directories excluded from Git.
def validate_private_paths(source: Path, transcript: Path, output: Path) -> None:
    source = source.resolve()
    transcript = transcript.resolve()
    output = output.resolve()
    if not source.is_relative_to(PRIVATE_AUDIO_ROOT.resolve()):
        raise ValueError("Source audio must be inside assets/audio/private")
    if not transcript.is_relative_to(PROCESSED_ROOT.resolve()):
        raise ValueError("Transcript must be inside ml/datasets/processed")
    if not output.is_relative_to(PROCESSED_ROOT.resolve()):
        raise ValueError("Output directory must be inside ml/datasets/processed")


# Record the source identity without copying private audio bytes into metadata.
def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as audio_file:
        # Stream large recordings rather than loading them all into memory.
        for block in iter(lambda: audio_file.read(HASH_BLOCK_SIZE), b""):
            digest.update(block)
    return digest.hexdigest()


# Produce a fresh set of GPT-SoVITS clips and a manifest. Refusing an existing
# output directory prevents reruns from overwriting a reviewed dataset.
def prepare_dataset(
    source: Path,
    transcript: Path,
    output: Path,
    voice_id: str,
    language: str,
    sample_rate: int,
) -> dict[str, Any]:
    source = source.resolve()
    transcript = transcript.resolve()
    output = output.resolve()
    validate_private_paths(source, transcript, output)
    if not voice_id or any(character in voice_id for character in "|/\\"):
        raise ValueError("Voice ID must be non-empty and cannot contain pipes or paths")
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite existing dataset: {output}")

    groups = group_transcript_segments(load_transcript_segments(transcript))
    clips_dir = output / "clips"
    clips_dir.mkdir(parents=True)
    manifest_clips = []
    list_lines = []

    for index, group in enumerate(groups, start=1):
        start = max(0.0, group[0]["start"] - CLIP_PADDING_SECONDS)
        end = group[-1]["end"] + CLIP_PADDING_SECONDS
        duration = end - start
        clip_path = clips_dir / f"{voice_id}_{index:02d}.wav"
        # Resample for GPT-SoVITS while preserving the original recording and
        # its natural loudness; denoising/normalization is a separate review step.
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostdin",
                "-i",
                str(source),
                "-ss",
                f"{start:.3f}",
                "-t",
                f"{duration:.3f}",
                "-map",
                "0:a:0",
                "-vn",
                "-ac",
                "1",
                "-ar",
                str(sample_rate),
                "-c:a",
                "pcm_s16le",
                str(clip_path),
            ],
            check=True,
        )
        text = clean_transcript_text(" ".join(segment["text"] for segment in group))
        list_lines.append(
            f"{clip_path.resolve()}|{voice_id}|{language}|{text}"
        )
        manifest_clips.append(
            {
                "path": str(clip_path.resolve()),
                "start_seconds": round(start, 3),
                "end_seconds": round(end, 3),
                "duration_seconds": round(duration, 3),
                "transcript_characters": len(text),
            }
        )

    list_path = output / f"{voice_id}.list"
    list_path.write_text("\n".join(list_lines) + "\n", encoding="utf-8")
    manifest = {
        "voice_id": voice_id,
        "language": language,
        "sample_rate": sample_rate,
        "source_audio": str(source),
        "source_sha256": file_sha256(source),
        "transcript_source": str(transcript),
        "clips": manifest_clips,
        "total_clip_seconds": round(
            sum(clip["duration_seconds"] for clip in manifest_clips), 3
        ),
    }
    manifest_path = output / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "clip_count": len(manifest_clips),
        "total_clip_seconds": manifest["total_clip_seconds"],
        "list_path": str(list_path),
        "manifest_path": str(manifest_path),
    }
