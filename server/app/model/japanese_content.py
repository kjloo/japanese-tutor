from collections import namedtuple
from collections.abc import Callable

from app.model.content.audio_clip import AudioClip

Timestamp = namedtuple("Timestamp", ["start_time", "end_time"])


class JapaneseContent:
    def __init__(
        self,
        sentence: str,
        timestamp: Timestamp | None = None,
        audio: AudioClip | None = None,
    ):
        self.sentence = sentence
        self.timestamp = (
            Timestamp(
                timestamp.start_time.replace(",", "."),
                timestamp.end_time.replace(",", "."),
            )
            if timestamp
            else None
        )
        self.audio = audio

    def to_dict(self, audio_label: Callable[[AudioClip], str] | None = None):
        return {
            "sentence": self.sentence,
            "start_time": self.timestamp.start_time if self.timestamp else None,
            "end_time": self.timestamp.end_time if self.timestamp else None,
            "audio": (
                None
                if self.audio is None
                else self.audio.name if audio_label is None else audio_label(self.audio)
            ),
        }
