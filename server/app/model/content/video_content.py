import re
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from functools import partial
from io import TextIOWrapper
from typing import BinaryIO

from app.gateway.media.media_gateway import MediaGateway
from app.model.content.audio_clip import AudioClip
from app.model.content.media_asset import MediaAsset
from app.model.content.source_content import SourceContent
from app.model.frequency.freq_enum import FileType
from app.model.frequency.word_entry import WordEntry
from app.model.japanese_content import JapaneseContent, Timestamp


class VideoContent(SourceContent):
    def __init__(
        self,
        name: str,
        subtitles: MediaAsset,
        video: MediaAsset,
        offset: str = "00:00:00.000",
        *,
        media: MediaGateway,
        save_clip: Callable[
            [AudioClip, Callable[[], AbstractContextManager[BinaryIO | None]]], None
        ],
    ):
        super().__init__(name)
        if subtitles.name.endswith(FileType.SRT):
            subtitles = media.convert_subtitles(subtitles)
        elif not subtitles.name.endswith(FileType.VTT):
            raise ValueError(f"Unsupported subtitle format: {subtitles.name}")
        self.subtitles = subtitles
        self.video = video
        self.offset = offset
        self.media = media
        self.save_clip = save_clip

    def read_subtitles(self) -> list[str]:
        with self.subtitles.open() as stream:
            return TextIOWrapper(stream, encoding="utf-8").readlines()

    def parse_file(self) -> list[JapaneseContent]:
        data = self.read_subtitles()
        # Treat EOF as a cue separator.
        data.append("")

        time_pattern = re.compile(
            r"((\d{2}:)?\d{2}:\d{2}[,.]\d{3}) --> ((\d{2}:)?\d{2}:\d{2}[,.]\d{3})"
        )
        build_sentence: list[str] | None = None
        timestamp: Timestamp = None
        counter = 0
        content: list[JapaneseContent] = []
        for line in data:
            # Look for sections
            if build_sentence is None and time_pattern.match(line):
                # Section start
                build_sentence = []
            elif build_sentence is not None and not line.strip():
                # Found section break. Store and reset
                jc = JapaneseContent(
                    "".join(build_sentence),
                    timestamp,
                    AudioClip(self.name, counter),
                )
                counter += 1
                content.append(jc)
                build_sentence = None

            if build_sentence is None:
                continue

            ts = time_pattern.match(line)
            if ts:
                timestamp = Timestamp(ts.group(1), ts.group(3))
                continue
            if not line.strip() or line[0].isdigit():
                continue
            clean_sentence = self._remove_parentheses(line.strip()).strip()
            if not clean_sentence:
                continue

            build_sentence.append(clean_sentence)

        return content

    def download_media(self, entries: Iterable[WordEntry]) -> None:
        seen: set[AudioClip] = set()
        with self.media.open_audio(self.video, self.offset) as extract:
            for entry in entries:
                for occurrence in entry.content:
                    clip = occurrence.audio
                    timestamp = occurrence.timestamp
                    if clip is not None and timestamp is not None and clip not in seen:
                        seen.add(clip)
                        self.save_clip(
                            clip,
                            partial(extract, timestamp.start_time, timestamp.end_time),
                        )

    def _remove_parentheses(self, text: str) -> str:
        stack = []
        result = []

        for char in text:
            if char == "(" or char == "（":
                stack.append(len(result))
            elif (char == ")" or char == "）") and stack:
                start = stack.pop()
                result = result[:start]
            elif not stack:
                result.append(char)

        return "".join(result)
