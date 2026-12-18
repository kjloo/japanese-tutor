import json
from unicodedata import name

from app.gateway.llm import llm_gateway
from app.module.config_module import config
from app.module.logging_module import logger
from app.util.exceptions import ServiceError

VOICE_DESCRIPTION_PROMPT = """You are a voice director for Qwen3-TTS VoiceDesign.
Direct an actor reading one line of dialogue. Do not answer the dialogue.
Invent a distinct voice for this line. Use its wording and punctuation to
pick an attitude and delivery; notice irony or a shift in feeling if present.
Write two short sentences in English only, even when the dialogue is not English.
First describe the sound of the voice (pitch and texture). Then describe how
the actor should deliver the line (pace, emphasis, or a change in tone).
Give directions only. Do not quote or translate the dialogue."""

CJK_NAME_PREFIXES = (
    "CJK ",
    "IDEOGRAPHIC ",
    "HIRAGANA ",
    "KATAKANA ",
    "KANA ",
    "BOPOMOFO ",
    "HANGUL ",
    "HALFWIDTH IDEOGRAPHIC ",
    "HALFWIDTH KATAKANA ",
    "HALFWIDTH HANGUL ",
)


def prompt_llm(user_prompt: str, system_prompt: str, max_tokens: int) -> str:
    """
    Sends a prompt to the LLM and returns the generated text.
    Delegates to the configured LLM provider via the gateway.
    """
    logger.debug(f"LLM Prompting with: {user_prompt[:50]}...")

    # Use the gateway function from llm_module.py
    response = llm_gateway.generate(
        prompt=user_prompt, system_prompt=system_prompt, max_tokens=max_tokens
    )

    if response is None:
        raise ServiceError("LLM provider returned no response. Check logs.")

    logger.debug(f"LLM Response: {response[:50]}...")
    return response


def suggest_voice_description(text: str) -> str:
    user_prompt = (
        f"Dialogue for the actor to read: {json.dumps(text, ensure_ascii=False)}\n\n"
        "Make up an original voice and delivery for this line. "
        "Return only the voice description in English."
    )
    correction = (
        "The previous reply contained CJK characters. Rewrite the description "
        "entirely in English without any Chinese, Japanese, or Korean characters.\n\n"
    )
    for prompt in (user_prompt, correction + user_prompt):
        description = prompt_llm(
            user_prompt=prompt,
            system_prompt=VOICE_DESCRIPTION_PROMPT,
            max_tokens=config.LLM_CONFIG.max_tokens,
        ).strip()
        if not description:
            raise ServiceError("LLM provider returned an empty voice description")
        if not any(
            name(char, "").startswith(CJK_NAME_PREFIXES) for char in description
        ):
            return description

    raise ServiceError("Voice description still contains CJK characters after retry")


def get_llm_status() -> dict:
    """
    Get the status of the LLM provider.
    """
    return llm_gateway.get_provider_info()
