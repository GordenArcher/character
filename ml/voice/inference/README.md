# Local Voice Inference

The app-facing local service is written in Go. A persistent Python worker
loads GPT-SoVITS v2Pro and communicates with Go through private JSONL over
stdin/stdout; it does not open a second HTTP server.

## Run

From the repository root:

```bash
cd ml/voice/inference/service
go run ./cmd/maefemi-voice
```

Requires Go 1.25.1 or newer.

The Go service waits for model initialization, then binds only to
`127.0.0.1:9881`. Its child uses the trainer checkout at
`~/Library/Application Support/MaeFemi/GPT-SoVITS` by default, including that
checkout's isolated `.venv`.

Use the ignored root `.env` or CLI flags to select a moved installation:

```dotenv
MAEFEMI_GPT_SOVITS_HOME="/path/to/GPT-SoVITS"
MAEFEMI_PYTHON="/path/to/GPT-SoVITS/.venv/bin/python"
```

The reference manifest defaults to
`ml/datasets/processed/mabel/finetune_v2/mabel.list`. Alternative manifests
must remain inside the Git-ignored processed-data folder. Startup fails when
the v2Pro fine-tuned `mabel` checkpoints, text encoders, or reference clip are
missing. There is no preset-voice fallback, and requests cannot provide model
or audio paths.

The local profile uses `mabel_04.wav` as its reviewed reference clip because it
reduced audible artifacts in the initial comparison.

## API and worker protocol

- `GET /health` reports worker readiness in the shared response envelope.
- `GET /v1/voices` returns metadata for the active local profile.
- `POST /v1/speech` streams the shared version 1 NDJSON event contract.

Audio events carry base64 PCM S16LE mono chunks with sample offsets. The Python
worker suppresses upstream transcript output and emits no viseme events until
a phoneme aligner is integrated. Go owns HTTP validation, request IDs, response
envelopes, loopback binding, and worker lifecycle.

The request's `stream` flag controls GPT-SoVITS synthesis, not the HTTP
transport. It defaults to `false` for clarity; setting it to `true` opts into
lower-latency synthesis, which may reduce speech quality. Both modes return the
same NDJSON event stream.

## Tests

Run Go service tests from its module folder:

```bash
cd ml/voice/inference/service
go test ./...
```

Run worker and dataset tests from the repository root using the GPT-SoVITS
environment:

```bash
"$HOME/Library/Application Support/MaeFemi/GPT-SoVITS/.venv/bin/python" \
  -m unittest discover -s ml/tests -v
```
