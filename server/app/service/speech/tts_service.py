from pathlib import Path

from app.gateway.speech import tts_gateway
from app.module.logging_module import logger
from app.module.tts_module import tts_config
from app.service.speech.voice_profile_repository import (
    ProfileNotFound,
    VoiceProfileRepository,
)
from app.util.exceptions import ServiceError
from app.util.tts_utils import get_unique_path

OUTPUT_DIR = Path(__file__).resolve().parents[3] / "output"

MODEL_IDS = {
    "clone": tts_config.clone_model,
    "generate": tts_config.design_model,
}

SAMPLING_KEYS = (
    "temperature",
    "top_k",
    "top_p",
    "repetition_penalty",
    "max_tokens",
)


def _sampling_options(payload: dict) -> dict:
    """Collect optional Qwen sampling settings from the request payload."""
    options = {}
    for key in SAMPLING_KEYS:
        value = payload.get(key)
        if value is not None and value != "":
            options[key] = (
                int(value) if key in ("top_k", "max_tokens") else float(value)
            )
    return options


def generate_speech(payload: dict) -> dict:
    """
    Generate MP3 audio from a request payload via the TTS sidecar.

    Two modes are supported:

    - ``clone``: Clone a dataset voice using its reference audio and transcript.
    - ``generate``: Create a new voice from a natural-language description.

    Expected payload:
    {
        "mode": "clone" | "generate",
        "text": "Hello world",
        "lang": "English",
        "filename": "my_audio_file",
        "name": "SpeakerName",      // clone only
        "ref": "label",             // clone only
        "instruct": "A calm ...",   // generate only
        "temperature": 0.9,         // generate (optional)
        "top_k": 50,                // generate (optional)
        "top_p": 1.0,               // generate (optional)
        "repetition_penalty": 1.05, // generate (optional)
        "max_tokens": 2048          // generate (optional)
    }

    The filename is optional. When provided, it is indexed starting at _01
    (e.g. Fiora_hello_01.mp3) and prefixed with the speaker name in clone mode.
    """
    text = payload.get("text")
    lang = payload.get("lang")
    name = payload.get("name")
    ref = payload.get("ref")
    filename = payload.get("filename") or payload.get("out")
    instruct = payload.get("instruct")

    mode = payload.get("mode")
    if mode is None:
        # Backwards compatibility for older clients that sent name/ref only.
        mode = "clone" if name and ref else "generate"

    if mode not in MODEL_IDS:
        raise ValueError("Invalid mode: expected 'clone' or 'generate'")
    if not text or not lang:
        raise ValueError("Missing required fields: text, lang")
    if mode == "clone" and not all([name, ref]):
        raise ValueError("Clone mode requires: name, ref")
    if mode == "generate" and not instruct:
        raise ValueError("Generate mode requires: instruct")

    speech_request = {
        "model": MODEL_IDS[mode],
        "input": text,
        "lang_code": lang,
        **_sampling_options(payload),
    }

    if mode == "clone":
        repository = VoiceProfileRepository.configured()
        try:
            ref_audio_path, reference_text = repository.reference(name, ref)
        except ProfileNotFound as exc:
            raise ValueError(str(exc)) from exc
        if tts_config.reference_root:
            relative_path = ref_audio_path.relative_to(repository.root)
            ref_audio_path = Path(tts_config.reference_root) / relative_path
        speech_request["ref_audio"] = str(ref_audio_path)
        speech_request["ref_text"] = reference_text
    else:
        speech_request["instruct"] = instruct

    audio = tts_gateway.generate_speech(speech_request)
    if audio is None:
        raise ServiceError(
            "TTS provider returned no audio. Check the mlx-audio sidecar."
        )

    # Save as MP3. The filename is always indexed and prefixed by speaker name.
    file_speaker = name if mode == "clone" else (name or "Design")
    out_path = get_unique_path(
        str(OUTPUT_DIR),
        "clone" if mode == "clone" else "voice_design",
        file_speaker,
        lang,
        filename,
        suffix=".mp3",
    )

    out_path.write_bytes(audio)
    logger.info(f"💾 Saved generated audio to: {out_path}")

    return {
        "filepath": f"/api/speech/output/{out_path.name}",
        "filename": out_path.name,
        "mode": mode,
    }


def get_tts_status() -> dict:
    """
    Get the status of the TTS provider.
    """
    return tts_gateway.get_provider_info()
