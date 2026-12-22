import argparse
import json
from pathlib import Path

from ml.voice.data.manifest import (
    DEFAULT_LANGUAGE,
    DEFAULT_OUTPUT,
    DEFAULT_SAMPLE_RATE,
    DEFAULT_SOURCE,
    DEFAULT_TRANSCRIPT,
    DEFAULT_VOICE_ID,
    prepare_dataset,
)


# Keep the first run convenient for Mabel's consented recording while allowing
# each future voice profile to specify its own private files.
def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Prepare local speech clips for GPT-SoVITS adaptation."
    )
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--transcript", type=Path, default=DEFAULT_TRANSCRIPT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--voice-id", default=DEFAULT_VOICE_ID)
    parser.add_argument("--language", default=DEFAULT_LANGUAGE)
    parser.add_argument("--sample-rate", type=int, default=DEFAULT_SAMPLE_RATE)
    return parser.parse_args()


# Print only dataset metadata; transcript text stays in ignored files.
def main() -> None:
    args = parse_arguments()
    summary = prepare_dataset(
        source=args.source,
        transcript=args.transcript,
        output=args.output,
        voice_id=args.voice_id,
        language=args.language,
        sample_rate=args.sample_rate,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
