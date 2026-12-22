import base64
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from ml.voice.inference.runtime.profile import PROFILE_LANGUAGE


PCM_SAMPLE_WIDTH_BYTES = 2
MAX_AUDIO_SAMPLES_PER_CHUNK = 8192
MAX_AUDIO_BYTES_PER_CHUNK = MAX_AUDIO_SAMPLES_PER_CHUNK * PCM_SAMPLE_WIDTH_BYTES
SCHEMA_VERSION = "1.0"
MAX_REQUEST_TEXT_CHARACTERS = 4000
UUID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-"
    r"[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$"
)

ERROR_MESSAGES = {
    "INFERENCE_FAILED": "Speech generation failed.",
    "INVALID_REQUEST": "The speech request is invalid.",
    "LANGUAGE_UNSUPPORTED": "The requested language is unavailable for this voice.",
    "NO_AUDIO": "The speech model returned no audio.",
    "PROFILE_UNAVAILABLE": "The requested voice profile is unavailable.",
}


@dataclass(frozen=True)
class WorkerSpeechRequest:
    request_id: str
    voice_profile_id: str
    text: str
    language: str
    stream: bool


# Recheck the Go-to-worker contract at the process boundary so a future caller
# cannot smuggle model selection or arbitrary reference paths through IPC.
def parse_speech_request(payload: Any) -> WorkerSpeechRequest:
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported speech request")

    request_id = payload.get("request_id")
    if not isinstance(request_id, str) or not UUID_PATTERN.fullmatch(request_id):
        raise ValueError("Invalid request ID")

    text = payload.get("text")
    if (
        not isinstance(text, str)
        or not text.strip()
        or len(text) > MAX_REQUEST_TEXT_CHARACTERS
    ):
        raise ValueError("Invalid speech text")

    stream = payload.get("stream", False)
    if not isinstance(stream, bool):
        raise ValueError("Invalid stream option")

    language = payload.get("language", PROFILE_LANGUAGE)
    voice_profile_id = payload.get("voice_profile_id")
    if not isinstance(language, str) or not isinstance(voice_profile_id, str):
        raise ValueError("Invalid voice selection")

    return WorkerSpeechRequest(
        request_id=request_id,
        voice_profile_id=voice_profile_id,
        text=text,
        language=language,
        stream=stream,
    )


def request_id_for_error(payload: Any) -> str:
    if isinstance(payload, dict):
        request_id = payload.get("request_id")
        if isinstance(request_id, str) and UUID_PATTERN.fullmatch(request_id):
            return request_id
    return str(uuid4())


def encode_event(event: dict[str, Any]) -> bytes:
    return (
        json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def send_event(output: Any, event: dict[str, Any]) -> None:
    output.write(encode_event(event).decode("utf-8"))
    output.flush()


def error_event(
    request_id: str,
    code: str,
    *,
    retryable: bool,
) -> dict[str, Any]:
    return {
        "type": "error",
        "request_id": request_id,
        "code": code,
        "message": ERROR_MESSAGES[code],
        "retryable": retryable,
    }


# Sample-aligned chunks keep event sizes bounded without shifting playback or
# future viseme offsets between events.
def audio_chunk_events(
    request_id: str,
    pcm_s16le: bytes,
    *,
    sequence: int,
    start_sample: int,
) -> Iterator[dict[str, Any]]:
    # Splitting mid-sample would corrupt the PCM stream and all later offsets.
    if len(pcm_s16le) % PCM_SAMPLE_WIDTH_BYTES:
        raise ValueError("PCM data must contain whole 16-bit samples")

    for byte_offset in range(0, len(pcm_s16le), MAX_AUDIO_BYTES_PER_CHUNK):
        chunk = pcm_s16le[byte_offset : byte_offset + MAX_AUDIO_BYTES_PER_CHUNK]
        sample_count = len(chunk) // PCM_SAMPLE_WIDTH_BYTES
        yield {
            "type": "audio.chunk",
            "request_id": request_id,
            "sequence": sequence,
            "start_sample": start_sample,
            "samples_per_channel": sample_count,
            "audio_base64": base64.b64encode(chunk).decode("ascii"),
        }
        sequence += 1
        start_sample += sample_count
