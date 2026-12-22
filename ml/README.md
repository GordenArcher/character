# ML

Speech and talking pipeline for MaeFemi: text to speech, target-voice adaptation, talking cues, datasets, training, inference, evaluation and model packaging.

## Scope

- **Text to speech:** normalization, phonemization, acoustic generation and waveform synthesis, with phoneme or viseme timing returned alongside audio.
- **Voice conversion:** target-voice adaptation so the mascot can speak in a chosen voice, including speaker embeddings or adapters and voice profile metadata.
- **Talking cues:** speech timing converted into viseme, mouth-open, blink and smile cues for the character runtime.
- **Datasets:** manifests, splits, labels, licenses and preprocessing for speech and voice data.
- **Training:** configs, launchers, checkpointing, logging and reproducible experiment records.
- **Inference:** local service used by the desktop bridge, with streaming synthesis, talking cues, health checks and CPU/GPU fallback.
- **Evaluation:** intelligibility, voice similarity, naturalness, latency and lip-sync checks before models are promoted.
- **Models:** model registry, versions, checksums and packaging notes.

## Integration

The desktop client calls the local inference service using the versioned contracts in `shared/contracts/`. Reference voices are used with the speaker's permission, and voice profiles can be removed from the desktop client.

## First voice-adaptation path

The first prototype fine-tunes GPT-SoVITS v2Pro for the explicit `mabel` voice
profile; it does not fall back to a preset voice. The reference recording stays
in the Git-ignored `assets/audio/private/` folder, and reviewed transcripts and
training clips stay in Git-ignored `ml/datasets/processed/`. The upstream
checkout, base weights and fine-tuned checkpoints stay outside the repository
in the local application-support directory. Model and voice-asset licenses
must be checked again before redistribution.

The initial recording is segmented into 32 kHz mono WAV clips and a
`path|speaker|language|text` manifest by `ml/voice/data/`. The desktop contract
uses PCM audio chunks and sample-based viseme cues. The first local test phrase
is generated through the GPT-SoVITS API; phoneme alignment and the desktop
bridge follow once the voice quality is reviewed.

The app-facing local inference service is written in Go under
`ml/voice/inference/service/`. It owns the loopback API and supervises a
persistent Python worker in the isolated GPT-SoVITS environment. The worker
loads only the fine-tuned `mabel` profile and streams PCM chunks over private
JSONL IPC. Missing fine-tuned weights fail startup rather than falling back to
a preset. Viseme events remain unavailable until a phoneme aligner is
integrated.
