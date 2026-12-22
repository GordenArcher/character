# Voice Data Preparation

`data/manifest.py` converts a consented, private voice recording and its
reviewed Whisper transcript into short 32 kHz mono WAV clips and the
`path|speaker|language|text` manifest expected by GPT-SoVITS.

The source recording and generated dataset must stay under ignored paths:
`assets/audio/private/` and `ml/datasets/processed/`. Do not commit the audio,
transcript, clips, checkpoints or speaker embeddings.

```bash
python3 -m ml.voice.data.cli
```

By default this prepares `mabel_voice.m4a` using the local ASR transcript.
Review `ml/datasets/processed/mabel/transcript_review.txt` first and correct
the corresponding JSON transcript before preparation.
