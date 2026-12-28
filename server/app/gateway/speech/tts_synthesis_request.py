from dataclasses import dataclass


@dataclass(frozen=True)
class TTSSynthesisRequest:
    mode: str
    text: str
    language: str
    response_format: str = "mp3"
    instruct: str | None = None
    reference_audio: str | None = None
    reference_text: str | None = None
    temperature: float | None = None
    top_k: int | None = None
    top_p: float | None = None
    repetition_penalty: float | None = None
    max_tokens: int | None = None
