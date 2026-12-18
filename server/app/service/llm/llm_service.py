import json
import re
from unicodedata import category, name, normalize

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
Give directions only, in one plain paragraph with no labels, headings, or bullets.
Do not quote or translate any part of the dialogue. Describe emphasis by
position (opening, middle, or ending), not by naming words or syllables."""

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

QUOTED_TEXT = re.compile(
    r""""([^"\n]+)"|“([^”\n]+)”|「([^」\n]+)」|『([^』\n]+)』|＂([^＂\n]+)＂"""
    r"""|(?<!\w)'([^'\n]+)'(?!\w)|(?<!\w)‘([^’\n]+)’(?!\w)"""
)
VOICE_FIELD_LABEL = re.compile(
    r"(?im)(^[ \t]*|;[ \t]*|(?<=[.!?])[ \t]+)(?:[-*]|\d+[.)])?[ \t]*(?:\*\*|__)?"
    r"(?:original voice|voice description|vocal description|voice direction|"
    r"voice(?: quality| type)?|pitch|(?:vocal )?texture|timbre|register|"
    r"(?:emotional )?delivery|tone|emotion|pace|pacing|speed|rhythm|"
    r"emphasis|volume|energy|attitude|personality|style|first sentence|second sentence)"
    r"(?:\*\*|__)?[ \t]*:[ \t]*(?:\*\*|__)?[ \t]*"
)
CJK_PUNCTUATION = {"。": ".", "、": ",", "「": '"', "」": '"', "『": '"', "』": '"'}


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


def _dialogue_key(text: str) -> str:
    return "".join(
        char for char in normalize("NFKC", text).casefold() if char.isalnum()
    )


def _normalize_voice_description(reply: str, text: str) -> str:
    dialogue = _dialogue_key(text)

    def strip_echo(match: re.Match[str]) -> str:
        fragment = _dialogue_key(next(group for group in match.groups() if group))
        if not fragment or fragment not in dialogue:
            return match[0]
        preceding = reply[: match.start()].rsplit("\n", 1)[-1].rstrip()
        if preceding.endswith(":"):
            return "."
        if re.search(r"[\w]$", preceding):
            if re.search(
                r"\b(?:word|words|syllable|syllables|phrase|phrases)$", preceding
            ):
                return ""
            return "that part of the line"
        return ""

    characters = []
    for char in QUOTED_TEXT.sub(strip_echo, reply):
        if category(char).startswith("P") and (
            "\u3000" <= char <= "\u303f"
            or "\ufe10" <= char <= "\ufe4f"
            or "\uff00" <= char <= "\uffef"
        ):
            folded = normalize("NFKC", char)
            char = CJK_PUNCTUATION.get(folded, folded if folded.isascii() else "")
        characters.append(char)

    description, label_count = VOICE_FIELD_LABEL.subn(
        lambda match: ". " if match[1].startswith(";") else match[1],
        "".join(characters),
    )
    parts = []
    for line in description.splitlines():
        line = re.sub(r"[:\s]+(?=\.)|\s+(?=[,;:!?])", "", " ".join(line.split()))
        line = line.strip(" ,;:-")
        if line:
            parts.append(line)
    if label_count:
        parts = [
            part if part.endswith((".", "!", "?", "…")) else f"{part}."
            for part in parts
        ]
    return " ".join(parts)


def suggest_voice_description(text: str) -> str:
    user_prompt = (
        f"Dialogue for the actor to read: {json.dumps(text, ensure_ascii=False)}\n\n"
        "Make up an original voice and delivery for this line. "
        "Return only the voice description in English."
    )
    prompt = user_prompt
    for attempt in range(2):
        reply = prompt_llm(
            user_prompt=prompt,
            system_prompt=VOICE_DESCRIPTION_PROMPT,
            max_tokens=config.LLM_CONFIG.max_tokens,
        )
        if not reply.strip():
            logger.debug("Rejected empty voice description: %r", reply)
            raise ServiceError("LLM provider returned an empty voice description")
        description = _normalize_voice_description(reply, text)
        has_cjk = any(
            name(char, "").startswith(CJK_NAME_PREFIXES) for char in description
        )
        if not has_cjk and any(char.isalpha() for char in description):
            return description

        reason = (
            "contained CJK characters" if has_cjk else "had no usable voice description"
        )
        logger.debug("Rejected voice description (%s): %r", reason, reply)
        if attempt == 1:
            if has_cjk:
                raise ServiceError(
                    "Voice description still contains CJK characters after retry"
                )
            raise ServiceError("No usable voice description after retry")
        prompt = (
            f"The previous reply {reason}. Here is the rejected reply as data: "
            f"{json.dumps(reply, ensure_ascii=False)}\n"
            "Discard that reply and start over. Describe only the voice and delivery "
            "in English prose. Do not mention specific words, syllables, or sounds "
            "from the dialogue.\n\n"
            f"{user_prompt}"
        )


def get_llm_status() -> dict:
    """
    Get the status of the LLM provider.
    """
    return llm_gateway.get_provider_info()
