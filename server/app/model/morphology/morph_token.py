from dataclasses import dataclass


def lemma_stem(lemma: str) -> str:
    return lemma.partition("-")[0]


@dataclass(frozen=True)
class MorphToken:
    surface: str
    whitespace: str = ""
    spelling: str | None = None
    base_form: str | None = None
    lemma: str | None = None
    part_of_speech: str | None = None
    part_of_speech_detail: str | None = None
    reading: str | None = None
    base_reading: str | None = None
    pronunciation: str | None = None
    inflection_type: str | None = None
    inflection_form: str | None = None
    pitch_accent: str | None = None

    @property
    def base_lemma(self) -> str:
        return lemma_stem(self.lemma or self.base_form or self.surface)
