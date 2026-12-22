import base64
import importlib.util
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from ml.voice.inference.runtime.profile import (
    _resolve_trainer_path,
    load_reference_prompt,
    parse_manifest_row,
)
from ml.voice.inference.worker.protocol import (
    MAX_AUDIO_BYTES_PER_CHUNK,
    MAX_AUDIO_SAMPLES_PER_CHUNK,
    WorkerSpeechRequest,
    audio_chunk_events,
    encode_event,
    error_event,
    parse_speech_request,
)
from ml.voice.inference.worker.handler import serve_request


REQUEST_ID = "3a820d34-96a1-4633-93ea-e99d9d4db91a"
TEST_SAMPLE_COUNT = MAX_AUDIO_SAMPLES_PER_CHUNK + 5
TEST_SAMPLE_RATE_HZ = 24000
TEST_PCM = b"\x01\x00" * TEST_SAMPLE_COUNT


class FakeEngine:
    def __init__(self):
        self.request = None

    def synthesize(self, request):
        self.request = request
        yield TEST_SAMPLE_RATE_HZ, TEST_PCM


class InferenceWorkerTests(unittest.TestCase):
    def test_audio_chunks_round_trip_with_contiguous_sample_offsets(self):
        events = list(
            audio_chunk_events(
                REQUEST_ID,
                TEST_PCM,
                sequence=4,
                start_sample=11,
            )
        )

        self.assertGreater(len(events), 1)
        self.assertEqual(events[0]["sequence"], 4)
        self.assertEqual(events[0]["start_sample"], 11)
        self.assertTrue(
            all(
                len(base64.b64decode(event["audio_base64"]))
                <= MAX_AUDIO_BYTES_PER_CHUNK
                for event in events
            )
        )
        self.assertEqual(
            b"".join(base64.b64decode(event["audio_base64"]) for event in events),
            TEST_PCM,
        )
        for previous, current in zip(events, events[1:]):
            self.assertEqual(current["sequence"], previous["sequence"] + 1)
            self.assertEqual(
                current["start_sample"],
                previous["start_sample"] + previous["samples_per_channel"],
            )

    def test_error_events_are_single_line_and_do_not_include_exception_details(self):
        event = error_event(
            REQUEST_ID,
            "INFERENCE_FAILED",
            retryable=True,
        )
        encoded = encode_event(event).decode("utf-8")

        self.assertTrue(encoded.endswith("\n"))
        self.assertNotIn("checkpoint", encoded.lower())
        self.assertEqual(json.loads(encoded)["request_id"], REQUEST_ID)

    def test_manifest_prompt_text_is_hidden_from_repr(self):
        prompt = parse_manifest_row(
            "/private/reference.wav|mabel|en|private prompt phrase"
        )

        self.assertEqual(prompt.audio_path.as_posix(), "/private/reference.wav")
        self.assertNotIn("private prompt phrase", repr(prompt))

    def test_manifest_rejects_another_profile(self):
        with self.assertRaisesRegex(ValueError, "does not match"):
            parse_manifest_row("/private/reference.wav|other|en|prompt")

    def test_reference_loader_uses_the_reviewed_clip_name(self):
        with TemporaryDirectory() as temporary_directory:
            processed_root = Path(temporary_directory)
            clip_directory = processed_root / "mabel" / "clips"
            clip_directory.mkdir(parents=True)
            first_clip = clip_directory / "mabel_01.wav"
            selected_clip = clip_directory / "mabel_04.wav"
            first_clip.touch()
            selected_clip.touch()
            manifest = processed_root / "mabel" / "mabel.list"
            manifest.write_text(
                f"{first_clip}|mabel|en|first prompt\n"
                f"{selected_clip}|mabel|en|selected prompt\n",
                encoding="utf-8",
            )

            with patch(
                "ml.voice.inference.runtime.profile.PROCESSED_ROOT",
                processed_root,
            ):
                prompt = load_reference_prompt(manifest, "mabel_04.wav")

        self.assertEqual(prompt.audio_path.name, "mabel_04.wav")
        self.assertEqual(prompt.text, "selected prompt")

    def test_worker_request_defaults_match_the_contract(self):
        request = parse_speech_request(
            {
                "schema_version": "1.0",
                "request_id": REQUEST_ID,
                "voice_profile_id": "mabel",
                "text": "Hello.",
            }
        )

        self.assertEqual(request.language, "en")
        self.assertFalse(request.stream)

    def test_worker_emits_started_audio_and_completed_events(self):
        engine = FakeEngine()
        profile = SimpleNamespace(id="mabel", language="en")
        payload = {
            "schema_version": "1.0",
            "request_id": REQUEST_ID,
            "voice_profile_id": "mabel",
            "text": "Hello.",
        }
        output = io.StringIO()

        serve_request(engine, profile, payload, output)
        events = [json.loads(line) for line in output.getvalue().splitlines()]

        self.assertEqual(
            [event["type"] for event in events],
            [
                "speech.started",
                "audio.chunk",
                "audio.chunk",
                "speech.completed",
            ],
        )
        self.assertIsInstance(engine.request, WorkerSpeechRequest)
        self.assertEqual(events[-1]["total_samples"], TEST_SAMPLE_COUNT)
        self.assertEqual(
            b"".join(
                base64.b64decode(event["audio_base64"])
                for event in events
                if event["type"] == "audio.chunk"
            ),
            TEST_PCM,
        )

    @unittest.skipUnless(
        importlib.util.find_spec("jsonschema") is not None,
        "jsonschema is available in the isolated GPT-SoVITS environment",
    )
    def test_worker_events_match_the_shared_schema(self):
        import jsonschema

        schema_path = (
            Path(__file__).resolve().parents[2]
            / "shared"
            / "contracts"
            / "v1"
            / "ml.schema.json"
        )
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        event_schema = {
            "$schema": schema["$schema"],
            "$defs": schema["$defs"],
            "oneOf": schema["$defs"]["speechEvent"]["oneOf"],
        }
        validator = jsonschema.Draft202012Validator(event_schema)
        output = io.StringIO()

        serve_request(
            FakeEngine(),
            SimpleNamespace(id="mabel", language="en"),
            {
                "schema_version": "1.0",
                "request_id": REQUEST_ID,
                "voice_profile_id": "mabel",
                "text": "Hello.",
            },
            output,
        )
        for line in output.getvalue().splitlines():
            validator.validate(json.loads(line))

    def test_worker_rejects_unavailable_profile_without_synthesizing(self):
        class FakeEngine:
            def synthesize(self, _request):
                raise AssertionError("unavailable profiles must not reach synthesis")

        output = io.StringIO()
        serve_request(
            FakeEngine(),
            SimpleNamespace(id="mabel", language="en"),
            {
                "schema_version": "1.0",
                "request_id": REQUEST_ID,
                "voice_profile_id": "preset",
                "text": "Hello.",
            },
            output,
        )
        event = json.loads(output.getvalue())

        self.assertEqual(event["type"], "error")
        self.assertEqual(event["code"], "PROFILE_UNAVAILABLE")

    def test_base_checkpoint_name_is_rejected(self):
        with TemporaryDirectory() as temporary_directory:
            trainer_root = Path(temporary_directory)
            base_checkpoint = trainer_root / "base-model.ckpt"
            base_checkpoint.touch()

            with self.assertRaisesRegex(ValueError, "not the selected"):
                _resolve_trainer_path(
                    str(base_checkpoint),
                    trainer_root,
                    required_prefix="mabel_voice_v2pro-",
                    expected_suffix=".ckpt",
                )


if __name__ == "__main__":
    unittest.main()
