from typing import TypedDict


class SentenceBreakdown(TypedDict):
    sentence: str
    reading: str
    translation: str
    explanation: str


class GrammarNote(TypedDict):
    point: str
    meaning: str
    usage: str


class ExpressionNote(TypedDict):
    expression: str
    reading: str
    meaning: str
    nuance: str


class TutorLessonResponse(TypedDict):
    context: str
    sentences: list[SentenceBreakdown]
    grammar: list[GrammarNote]
    expressions: list[ExpressionNote]
