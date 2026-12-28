from dataclasses import dataclass


@dataclass(frozen=True)
class AudioClip:
    source: str
    index: int

    @property
    def name(self) -> str:
        return f"{self.source}_{self.index}"
