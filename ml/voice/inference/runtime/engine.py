import os
import sys
from collections.abc import Iterator
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

from ml.voice.inference.runtime.profile import LocalVoiceProfile


PCM16_MIN = -32768
PCM16_MAX = 32767
FLOAT_PCM_MIN = -1.0
FLOAT_PCM_MAX = 1.0
FLOAT_TO_PCM16_SCALE = 32767
TOP_K = 15
TOP_P = 1.0
TEMPERATURE = 1.0
TEXT_SPLIT_METHOD = "cut5"
INFERENCE_BATCH_SIZE = 1
SPEED_FACTOR = 1.0
FRAGMENT_INTERVAL_SECONDS = 0.0
RANDOM_SEED = -1
OVERLAP_LENGTH = 2
MIN_CHUNK_LENGTH = 16


class GPTSoVITSEngine:
    def __init__(self, profile: LocalVoiceProfile, pipeline: Any) -> None:
        self.profile = profile
        self.pipeline = pipeline

    # Keep reference audio and transcript fixed to the reviewed local profile;
    # requests control only the text to speak, not model or file selection.
    def synthesize(self, request: Any) -> Iterator[tuple[int, bytes]]:
        inputs = {
            "text": request.text,
            "text_lang": request.language,
            "ref_audio_path": str(self.profile.prompt_audio_path),
            "prompt_lang": self.profile.language,
            "prompt_text": self.profile.prompt_text,
            "top_k": TOP_K,
            "top_p": TOP_P,
            "temperature": TEMPERATURE,
            "text_split_method": TEXT_SPLIT_METHOD,
            "batch_size": INFERENCE_BATCH_SIZE,
            "split_bucket": False,
            "speed_factor": SPEED_FACTOR,
            "fragment_interval": FRAGMENT_INTERVAL_SECONDS,
            "seed": RANDOM_SEED,
            "parallel_infer": False,
            "use_cuda_graph": False,
            "return_fragment": False,
            "streaming_mode": request.stream,
            "overlap_length": OVERLAP_LENGTH,
            "min_chunk_length": MIN_CHUNK_LENGTH,
            "fixed_length_chunk": False,
        }

        # GPT-SoVITS returns numpy int16 audio; normalize byte order here so
        # downstream sample offsets always describe PCM S16LE on every host.
        import numpy as np

        generator = iter(self.pipeline.run(inputs))
        try:
            for sample_rate, audio in _iterate_without_private_logs(generator):
                samples = _pcm16le_samples(np, audio)
                yield int(sample_rate), samples.tobytes()
        finally:
            close = getattr(generator, "close", None)
            if callable(close):
                close()


# The upstream pipeline prints the reference transcript and normalized request
# text. Redirect each model step so those private strings never reach logs.
def _iterate_without_private_logs(generator: Iterator[Any]) -> Iterator[Any]:
    with open(os.devnull, "w", encoding="utf-8") as private_output:
        while True:
            # Only the model's next step is muted; yielding the audio happens
            # after stdout/stderr are restored for the service process.
            with redirect_stdout(private_output), redirect_stderr(private_output):
                try:
                    item = next(generator)
                except StopIteration:
                    return
            yield item


# Normalize float and integer model outputs into the contract's signed
# little-endian 16-bit representation before calculating sample offsets.
def _pcm16le_samples(numpy: Any, audio: Any) -> Any:
    samples = numpy.asarray(audio).reshape(-1)
    if numpy.issubdtype(samples.dtype, numpy.floating):
        # GPT-SoVITS floating outputs are normalized to [-1, 1]; NaNs and
        # infinities must not become invalid PCM values.
        samples = numpy.nan_to_num(samples, nan=0.0, posinf=1.0, neginf=-1.0)
        samples = numpy.clip(samples, FLOAT_PCM_MIN, FLOAT_PCM_MAX)
        samples = numpy.rint(samples * FLOAT_TO_PCM16_SCALE).astype("<i2")
    else:
        samples = numpy.clip(samples, PCM16_MIN, PCM16_MAX).astype("<i2")
    return samples


# The upstream package imports sibling modules from its checkout root and
# resolves some assets relative to the current directory, so both paths matter.
def load_engine(profile: LocalVoiceProfile) -> GPTSoVITSEngine:
    trainer_root = Path(profile.gpt_sovits_root)
    import_paths = (trainer_root, trainer_root / "GPT_SoVITS")
    for import_path in import_paths:
        resolved = str(import_path)
        if resolved not in sys.path:
            sys.path.insert(0, resolved)

    # This process is dedicated to inference. Matching upstream's working
    # directory avoids accidentally creating or reading config in the project.
    os.chdir(trainer_root)

    from GPT_SoVITS.TTS_infer_pack.TTS import TTS, TTS_Config

    config = TTS_Config(str(profile.tts_config_path))
    if config.version != profile.config_version:
        raise RuntimeError("Loaded GPT-SoVITS version does not match the profile")
    if Path(config.t2s_weights_path).resolve() != profile.t2s_weights_path:
        raise RuntimeError("GPT-SoVITS selected an unexpected GPT checkpoint")
    if Path(config.vits_weights_path).resolve() != profile.vits_weights_path:
        raise RuntimeError("GPT-SoVITS selected an unexpected SoVITS checkpoint")

    return GPTSoVITSEngine(profile, TTS(config))
