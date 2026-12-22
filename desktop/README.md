# Desktop

Desktop client for MaeFemi: an always-on-top mascot that lives on your screen and talks with you.

## Scope

- **App shell:** transparent mascot window, tray menu, global hotkeys, click-through, autostart and OS permission prompts.
- **Character runtime:** loads runtime assets from `assets/runtime/`, drives expression keys (`Blink`, `MouthOpen`, `Smile`, `Squint`), idle motion, look-at behavior and lip sync timelines.
- **Voice loop:** microphone capture, voice activity detection, push-to-talk and wake controls, playback queue, barge-in interruption and audio routing.
- **ML bridge:** local client for the inference service, handling streamed audio, viseme timelines, voice profile selection and timeouts.
- **UI:** onboarding, voice picker, captions or chat bubbles, settings and privacy controls.
- **Packaging:** installers, code signing, auto-updates and bundled assets per OS.

## Integration

The desktop client uses mascot assets generated under `mascot/` and calls the local ML inference service through the contracts in `shared/contracts/`. The Go client library lives in `desktop/bridge/` and handles envelope parsing, streamed PCM and viseme callbacks, profile selection, cancellation and WAV export. The macOS Wails shell lives in `desktop/app/` and connects the shell UI to that client. Microphone state and the active voice profile are visible in the UI, and saved recordings and voice profiles can be deleted by the user.
