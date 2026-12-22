import argparse
import json
import sys
from typing import TextIO

from ml.voice.inference.runtime.engine import load_engine
from ml.voice.inference.runtime.profile import (
    DEFAULT_MANIFEST,
    default_gpt_sovits_root,
    load_local_voice_profile,
)
from ml.voice.inference.worker.handler import serve_request
from ml.voice.inference.worker.protocol import send_event


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the private GPT-SoVITS inference worker."
    )
    parser.add_argument("--trainer-root", default=str(default_gpt_sovits_root()))
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--config")
    return parser.parse_args()


# Load model weights once per child process; one JSONL loop avoids repeated
# initialization and keeps the model's mutable inference state serialized.
def main() -> None:
    protocol_output: TextIO = sys.stdout
    # Upstream initialization prints diagnostics. Keep them away from the pipe
    # because Go treats every stdout line as a protocol message.
    sys.stdout = sys.stderr

    arguments = parse_arguments()
    profile = load_local_voice_profile(
        manifest_path=arguments.manifest,
        trainer_root=arguments.trainer_root,
        config_path=arguments.config,
    )
    engine = load_engine(profile)
    send_event(
        protocol_output,
        {
            "type": "worker.ready",
            "profile_id": profile.id,
            "model_version": profile.model_version,
        },
    )

    # The Go client sends another line only after the previous speech stream
    # reaches its terminal event.
    for raw_line in sys.stdin:
        try:
            payload = json.loads(raw_line)
        except json.JSONDecodeError:
            print("Invalid request from local service.", file=sys.stderr)
            return
        serve_request(engine, profile, payload, protocol_output)


if __name__ == "__main__":
    main()
