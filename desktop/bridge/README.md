# Desktop ML Bridge

Go client for MaeFemi's loopback voice service. It parses the shared response
envelope, validates streamed speech events, decodes PCM chunks and viseme cues,
selects voice profiles, and exposes the speech stream through callbacks so the
desktop runtime can play audio or cancel for barge-in.

```text
desktop/bridge/
├── client/    # HTTP client and speech request orchestration
├── config/    # godenv-backed service URL configuration
├── contract/  # shared request, profile and API error types
├── stream/    # strict NDJSON event and PCM decoder
├── wav/       # PCM S16LE WAV writer
└── cmd/maefemi-bridge/  # manual verification CLI
```

Requires Go 1.25.1 or newer.

## Run the CLI

Start the local voice service first, then from `desktop/bridge/`:

```bash
go run ./cmd/maefemi-bridge health
go run ./cmd/maefemi-bridge voices
go run ./cmd/maefemi-bridge speak \
  --text "Hello there." \
  --voice mabel \
  --output "$HOME/Library/Application Support/MaeFemi/desktop-bridge-test.wav"
```

The CLI loads the nearest `.env` with `godenv` and reads
`MAEFEMI_VOICE_URL`, defaulting to `http://127.0.0.1:9881`. Command flags can
override the service URL. `--stream` opts into lower-latency GPT-SoVITS
synthesis; the default is quality-first. Saved WAV files are written with
owner-only permissions.

## Use from the desktop shell

```go
voiceClient, err := client.New(client.Config{BaseURL: settings.ServiceURL})
profile, err := voiceClient.SelectVoice(ctx, "mabel")
completed, err := voiceClient.Synthesize(
	ctx,
	contract.SpeechRequest{
		VoiceProfileID: profile.ID,
		Text:           "Hello there.",
		Language:       profile.Language,
	},
	stream.Callbacks{
		OnStarted: func(event stream.Started) error { return nil },
		OnAudio:   func(chunk stream.AudioChunk) error { return nil },
		OnViseme:  func(cue stream.VisemeCue) error { return nil },
	},
)
```

There is no default or fallback voice. `SelectVoice` fails when the requested
profile is absent or not ready. The caller controls total synthesis time with
the request context; returning an error from a callback stops reading the
stream immediately. PCM chunks are signed 16-bit little-endian, and the event
decoder rejects out-of-order chunks, mismatched offsets, wrong request IDs and
incomplete streams.

## Tests

```bash
cd desktop/bridge
go test ./...
```
