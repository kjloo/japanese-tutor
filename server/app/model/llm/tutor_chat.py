from enum import StrEnum
from typing import TypedDict


class JLPTLevel(StrEnum):
    N5 = "N5"
    N4 = "N4"
    N3 = "N3"
    N2 = "N2"
    N1 = "N1"


class TutorRegister(StrEnum):
    CASUAL = "casual"
    PROFESSIONAL = "professional"


class TutorMode(StrEnum):
    EVERYDAY = "everyday"
    VOCABULARY = "vocabulary"
    GRAMMAR = "grammar"


class ChatRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class TutorMessage(TypedDict):
    role: str
    content: str


class TutorChatResponse(TypedDict):
    response: str
