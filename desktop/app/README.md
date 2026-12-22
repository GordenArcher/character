# MaeFemi Desktop Shell

macOS Wails v3 shell for the local voice companion. The Go backend imports the
`desktop/bridge` client, exposes shell methods to the WebView, and emits speech
status/audio events. The frontend is embedded static HTML, CSS and JavaScript,
so it needs no npm or Vite build step.

## Run

Start the local voice service first, then from the repository root:

```bash
cd desktop/app
go run ./cmd/maefemi
```

The shell reads `MAEFEMI_VOICE_URL` through the bridge config (including the
nearest ignored `.env`) and defaults to `http://127.0.0.1:9881`.

Use `Stream` only when lower latency is worth the quality tradeoff. The default
is quality-first synthesis. Generated audio stays in WebView memory and is
played with the system audio pipeline; the shell does not save it to disk.

## Build

macOS needs the deployment target flags that match Wails' native objects:

```bash
cd desktop/app
CGO_CFLAGS="-mmacosx-version-min=12.0" \
CGO_LDFLAGS="-mmacosx-version-min=12.0" \
MACOSX_DEPLOYMENT_TARGET="12.0" \
go build -tags production -o /tmp/maefemi ./cmd/maefemi
```

Requires Go 1.26+ and Wails v3.1.0. The app uses Wails' bundled runtime at
`/wails/runtime.js`, so the frontend calls Go methods with `Call.ByName`.

## Current Shell

- macOS hidden-inset titlebar window with dark local UI
- health and voice-profile snapshot with refresh
- explicit voice selection with no fallback when Mabel is absent
- quality-first speech generation with optional low-latency toggle
- stop cancellation and in-memory WAV playback
- future viseme events are counted and left ready for the character runtime

Transparent always-on-top mascot window behavior and native click-through are
deliberately deferred until the shell integration is validated.

## Tests

```bash
cd desktop/app
CGO_CFLAGS="-mmacosx-version-min=12.0" \
CGO_LDFLAGS="-mmacosx-version-min=12.0" \
MACOSX_DEPLOYMENT_TARGET="12.0" \
go test -race ./...
```
