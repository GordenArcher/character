import sys
from typing import Any, TextIO

from ml.voice.inference.worker.protocol import (
    PCM_SAMPLE_WIDTH_BYTES,
    WorkerSpeechRequest,
    audio_chunk_events,
    error_event,
    parse_speech_request,
    request_id_for_error,
    send_event,
)


MIN_SAMPLE_RATE_HZ = 8000
MAX_SAMPLE_RATE_HZ = 96000
MONO_CHANNEL_COUNT = 1


# Serialize one model call into the shared audio event contract; keeping this
# handler separate lets the JSONL bootstrap stay small and testable.
def serve_request(
    engine: Any,
    profile: Any,
    payload: Any,
    output: TextIO,
) -> None:
    try:
        request = parse_speech_request(payload)
    except ValueError:
        # Go validates first, but malformed internal input should not poison
        # the worker's request loop.
        send_event(
            output,
            error_event(
                request_id_for_error(payload),
                "INVALID_REQUEST",
                retryable=False,
            ),
        )
        return

    # One worker serves one consented profile; unknown IDs never choose a
    # fallback model or reference audio.
    if request.voice_profile_id != profile.id:
        send_event(
            output,
            error_event(
                request.request_id,
                "PROFILE_UNAVAILABLE",
                retryable=False,
            ),
        )
        return
    if request.language != profile.language:
        send_event(
            output,
            error_event(
                request.request_id,
                "LANGUAGE_UNSUPPORTED",
                retryable=False,
            ),
        )
        return

    generator = None
    started = False
    sample_rate = None
    total_samples = 0
    sequence = 0
    try:
        generator = iter(engine.synthesize(request))
        for chunk_rate, pcm_s16le in generator:
            if not MIN_SAMPLE_RATE_HZ <= chunk_rate <= MAX_SAMPLE_RATE_HZ:
                raise ValueError("Inference returned an unsupported sample rate")
            if len(pcm_s16le) % PCM_SAMPLE_WIDTH_BYTES:
                raise ValueError("Inference returned invalid PCM data")
            if not pcm_s16le:
                continue
            if sample_rate is not None and chunk_rate != sample_rate:
                raise ValueError("Inference changed sample rate mid-stream")
            sample_rate = chunk_rate

            if not started:
                send_event(
                    output,
                    {
                        "type": "speech.started",
                        "request_id": request.request_id,
                        "voice_profile_id": request.voice_profile_id,
                        "sample_rate_hz": sample_rate,
                        "channels": MONO_CHANNEL_COUNT,
                        "encoding": "pcm_s16le",
                    },
                )
                started = True

            for event in audio_chunk_events(
                request.request_id,
                pcm_s16le,
                sequence=sequence,
                start_sample=total_samples,
            ):
                send_event(output, event)
                sequence = event["sequence"] + 1
                total_samples += event["samples_per_channel"]

        if not started:
            send_event(
                output,
                error_event(request.request_id, "NO_AUDIO", retryable=True),
            )
            return

        send_event(
            output,
            {
                "type": "speech.completed",
                "request_id": request.request_id,
                "total_samples": total_samples,
            },
        )
    except Exception as error:
        # Upstream exception text can include private paths or transcripts.
        print(type(error).__name__, file=sys.stderr)
        send_event(
            output,
            error_event(request.request_id, "INFERENCE_FAILED", retryable=True),
        )
    finally:
        close = getattr(generator, "close", None)
        if callable(close):
            close()
