import json
import re
from pathlib import Path
from typing import Any

MIN_CLIP_SECONDS = 2.5
MAX_CLIP_SECONDS = 10.0
MAX_INTERNAL_GAP_SECONDS = 1.2
PUNCTUATION_ENDINGS = (".", "!", "?", ";")


# Keep Whisper timing with its text because audio boundaries matter more than
# punctuation-only splitting when the source has natural pauses.
def load_transcript_segments(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    segments = []
    for raw in data.get("segments", []):
        text = clean_transcript_text(str(raw.get("text", "")))
        start = float(raw.get("start", 0.0))
        end = float(raw.get("end", 0.0))
        # Empty and zero-duration ASR artifacts cannot supervise audio.
        if text and end > start:
            segments.append({"start": start, "end": end, "text": text})
    if not segments:
        raise ValueError("Transcript contains no timed speech segments")
    return sorted(segments, key=lambda segment: segment["start"])


# Normalize ASR formatting without changing spoken words; corrections such as
# “cedis” must survive unchanged into the training manifest.
def clean_transcript_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    # GPT-SoVITS uses pipe-delimited rows, so literal pipes are unsafe.
    return text.replace("|", " ")


# Make utterance-sized clips rather than training on isolated words or long
# spans that include silence.
def group_transcript_segments(
    segments: list[dict[str, Any]],
) -> list[list[dict[str, Any]]]:
    groups: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []

    for segment in segments:
        gap = segment["start"] - current[-1]["end"] if current else 0.0
        current_duration = (
            current[-1]["end"] - current[0]["start"] if current else 0.0
        )
        # A long pause ends a clip only after enough speech has accrued; shorter
        # ASR fragments stay with the next phrase instead of becoming single words.
        if (
            current
            and gap > MAX_INTERNAL_GAP_SECONDS
            and current_duration >= MIN_CLIP_SECONDS
        ):
            groups.append(current)
            current = []

        current.append(segment)
        duration = current[-1]["end"] - current[0]["start"]
        sentence_ended = current[-1]["text"].endswith(PUNCTUATION_ENDINGS)
        if duration >= MAX_CLIP_SECONDS or (
            duration >= MIN_CLIP_SECONDS and sentence_ended
        ):
            groups.append(current)
            current = []

    if current:
        final_gap = current[0]["start"] - groups[-1][-1]["end"] if groups else 0.0
        combined_duration = (
            current[-1]["end"] - groups[-1][0]["start"] if groups else 0.0
        )
        # Do not merge a short tail across a long pause just to reach a duration
        # threshold; a real speech boundary is better than a silent training clip.
        if (
            groups
            and final_gap <= MAX_INTERNAL_GAP_SECONDS
            and combined_duration <= MAX_CLIP_SECONDS
        ):
            groups[-1].extend(current)
        else:
            groups.append(current)
    return groups
