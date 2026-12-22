import os
import platform
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[4]
PROCESSED_ROOT = PROJECT_ROOT / "ml" / "datasets" / "processed"
PROFILE_ID = "mabel"
PROFILE_LANGUAGE = "en"
PROFILE_MODEL_VERSION = "gpt-sovits-v2Pro-finetuned"
DEFAULT_REFERENCE_CLIP_NAME = f"{PROFILE_ID}_04.wav"
DEFAULT_MANIFEST = (
    PROCESSED_ROOT / PROFILE_ID / "finetune_v2" / f"{PROFILE_ID}.list"
)


@dataclass(frozen=True)
class ReferencePrompt:
    audio_path: Path = field(repr=False)
    text: str = field(repr=False)


@dataclass(frozen=True)
class LocalVoiceProfile:
    id: str
    language: str
    model_version: str
    prompt_audio_path: Path = field(repr=False)
    prompt_text: str = field(repr=False)
    gpt_sovits_root: Path = field(repr=False)
    tts_config_path: Path = field(repr=False)
    t2s_weights_path: Path = field(repr=False)
    vits_weights_path: Path = field(repr=False)
    config_version: str = field(repr=False)


# The trainer checkout is user data, so its root can be moved without changing
# the project or baking a machine-specific path into the service.
def default_gpt_sovits_root() -> Path:
    configured = os.environ.get("MAEFEMI_GPT_SOVITS_HOME")
    if configured:
        return Path(configured).expanduser()

    if platform.system() == "Darwin":
        return (
            Path.home()
            / "Library"
            / "Application Support"
            / "MaeFemi"
            / "GPT-SoVITS"
        )
    if platform.system() == "Windows":
        app_data = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
        return app_data / "MaeFemi" / "GPT-SoVITS"

    data_home = Path(
        os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")
    )
    return data_home / "maefemi" / "GPT-SoVITS"


# Keeping row parsing separate lets tests check the private manifest format
# without copying real transcripts into fixtures or test output.
def parse_manifest_row(line: str) -> ReferencePrompt:
    fields = line.rstrip("\r\n").split("|", 3)
    if len(fields) != 4:
        raise ValueError("Voice manifest row is malformed")

    audio_path, voice_id, language, prompt_text = fields
    if voice_id != PROFILE_ID or language != PROFILE_LANGUAGE:
        raise ValueError("Voice manifest does not match the configured profile")
    if not audio_path or not prompt_text.strip():
        raise ValueError("Voice manifest row is missing its reference")

    return ReferencePrompt(Path(audio_path), prompt_text.strip())


# Use the reviewed training clip as the prompt so its transcript remains local
# and the service never accepts arbitrary reference-audio paths from requests.
def load_reference_prompt(
    manifest_path: Path | str,
    reference_clip_name: str = DEFAULT_REFERENCE_CLIP_NAME,
) -> ReferencePrompt:
    manifest_path = Path(manifest_path).expanduser().resolve()
    processed_root = PROCESSED_ROOT.resolve()
    # Resolve symlinks before the containment check so ignored data cannot
    # redirect a runtime prompt to an arbitrary recording outside the dataset.
    if not manifest_path.is_relative_to(processed_root):
        raise ValueError("Voice manifest must stay inside the ignored dataset folder")
    if not manifest_path.is_file():
        raise FileNotFoundError("Voice manifest is unavailable")
    if not reference_clip_name or Path(reference_clip_name).name != reference_clip_name:
        raise ValueError("Reference clip must be selected by a filename")

    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            prompt = parse_manifest_row(line)
            if prompt.audio_path.name != reference_clip_name:
                continue
            audio_path = prompt.audio_path.expanduser().resolve()
            if (
                not audio_path.is_relative_to(processed_root)
                or not audio_path.is_file()
            ):
                raise ValueError("Voice reference clip is unavailable")
            return ReferencePrompt(audio_path, prompt.text)

    raise FileNotFoundError("Configured voice reference clip is unavailable")


# Resolve only local fine-tuned model assets; upstream accepts arbitrary paths
# and silently substitutes base weights when its configured file is missing.
def _resolve_trainer_path(
    value: Any,
    trainer_root: Path,
    *,
    required_prefix: str | None = None,
    expected_suffix: str | None = None,
) -> Path:
    trainer_root = trainer_root.resolve()
    if not isinstance(value, str) or not value:
        raise ValueError("Fine-tuned voice model configuration is incomplete")

    # Upstream config paths can be relative; resolve them against its checkout,
    # then reject links or values that escape that private installation.
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = trainer_root / path
    path = path.resolve()

    if not path.is_relative_to(trainer_root):
        raise ValueError("Voice model files must stay inside the local trainer folder")
    if not path.is_file():
        raise FileNotFoundError("A configured fine-tuned voice model file is missing")
    if required_prefix and not path.name.startswith(required_prefix):
        raise ValueError("Configured model is not the selected fine-tuned voice")
    if expected_suffix and path.suffix != expected_suffix:
        raise ValueError("Configured fine-tuned model has an unexpected file type")
    return path


# GPT-SoVITS silently replaces missing checkpoint paths with base weights.
# Validate the authored config first so this profile can never fall back to a
# generic voice when a fine-tuned checkpoint is unavailable.
def load_local_voice_profile(
    *,
    manifest_path: Path | str = DEFAULT_MANIFEST,
    trainer_root: Path | str | None = None,
    config_path: Path | str | None = None,
) -> LocalVoiceProfile:
    # Go supplies paths as CLI strings; normalize them here before containment
    # checks so both absolute and repo-relative settings follow one code path.
    trainer_root = Path(
        trainer_root or default_gpt_sovits_root()
    ).expanduser().resolve()
    config_path = Path(
        config_path
        or trainer_root / "GPT_SoVITS" / "configs" / "mabel_tts_infer.yaml"
    ).expanduser().resolve()

    if not config_path.is_relative_to(trainer_root) or not config_path.is_file():
        raise FileNotFoundError("GPT-SoVITS inference config is unavailable")

    try:
        import yaml
    except ImportError as error:
        raise ValueError("PyYAML is required in the GPT-SoVITS environment") from error
    try:
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ValueError("GPT-SoVITS inference config could not be loaded") from error

    custom = config.get("custom") if isinstance(config, dict) else None
    # Reject a missing or base-voice profile before TTS_Config can silently
    # replace absent fine-tuned checkpoint paths with its bundled defaults.
    if not isinstance(custom, dict) or custom.get("version") != "v2Pro":
        raise ValueError("The configured model must use GPT-SoVITS v2Pro")

    t2s_weights = _resolve_trainer_path(
        custom.get("t2s_weights_path"),
        trainer_root,
        required_prefix=f"{PROFILE_ID}_voice_v2pro-",
        expected_suffix=".ckpt",
    )
    vits_weights = _resolve_trainer_path(
        custom.get("vits_weights_path"),
        trainer_root,
        required_prefix=f"{PROFILE_ID}_voice_v2pro_",
        expected_suffix=".pth",
    )

    for key in ("bert_base_path", "cnhuhbert_base_path"):
        value = custom.get(key)
        if not isinstance(value, str) or not value:
            raise ValueError("GPT-SoVITS text encoder configuration is incomplete")
        encoder_path = Path(value).expanduser()
        if not encoder_path.is_absolute():
            encoder_path = trainer_root / encoder_path
        encoder_path = encoder_path.resolve()
        # Text encoders are also checked in-place to prevent config fallback
        # from reaching outside the isolated trainer installation.
        if (
            not encoder_path.is_relative_to(trainer_root)
            or not encoder_path.exists()
        ):
            raise FileNotFoundError(
                "A configured GPT-SoVITS text encoder is unavailable"
            )

    # Read the transcript only after checkpoint validation, and keep it out of
    # returned reprs and service responses.
    prompt = load_reference_prompt(manifest_path)
    return LocalVoiceProfile(
        id=PROFILE_ID,
        language=PROFILE_LANGUAGE,
        model_version=PROFILE_MODEL_VERSION,
        prompt_audio_path=prompt.audio_path,
        prompt_text=prompt.text,
        gpt_sovits_root=trainer_root,
        tts_config_path=config_path,
        t2s_weights_path=t2s_weights,
        vits_weights_path=vits_weights,
        config_version=custom["version"],
    )
