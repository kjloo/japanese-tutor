from abc import ABC, abstractmethod

from app.model.morphology.morph_token import MorphToken


class MorphologyGateway(ABC):
    @abstractmethod
    def tokenize(self, text: str) -> list[MorphToken]: ...
