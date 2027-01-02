from app.gateway.morphology.morphology_gateway import MorphologyGateway
from app.model.morphology.morph_token import MorphToken


class FakeMorphologyGateway(MorphologyGateway):
    def __init__(self, tokens: dict[str, list[MorphToken]]):
        self.tokens = tokens

    def tokenize(self, text: str) -> list[MorphToken]:
        return list(self.tokens.get(text, ()))
