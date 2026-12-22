# Shared Contracts

Versioned schemas and typed models shared by the desktop client and ML pipeline:

- speech requests and streamed audio chunks
- viseme and expression timelines
- voice profile metadata
- runtime asset manifests
- error envelopes

Each contract carries a version so desktop and ML releases can be checked for compatibility.

The version 1 ML request/event schema is in `v1/ml.schema.json`. Audio and viseme
positions use sample offsets so playback and character cues remain synchronized
even when the chosen sample rate changes. Voice profiles expose only a local
profile ID and model metadata; raw recordings and speaker embeddings stay private.
