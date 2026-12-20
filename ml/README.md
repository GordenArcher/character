# ML

Speech and talking pipeline for PetRoot: text to speech, target-voice adaptation, talking cues, datasets, training, inference, evaluation and model packaging.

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
