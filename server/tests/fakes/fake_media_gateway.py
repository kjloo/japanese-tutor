from contextlib import contextmanager
from io import BytesIO

from app.gateway.media.media_gateway import MediaGateway
from app.model.content.media_asset import MediaAsset
from tests.fakes.fake_media_asset import FakeMediaAsset


class FakeMediaGateway(MediaGateway):
    def __init__(self):
        self.conversions: list[str] = []
        self.extractions: list[tuple[str, str]] = []

    def convert_subtitles(self, source: MediaAsset) -> MediaAsset:
        self.conversions.append(source.name)
        return FakeMediaAsset(
            source.name.removesuffix(".srt") + ".vtt",
            "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n猫。\n".encode(),
        )

    @contextmanager
    def open_audio(self, source: MediaAsset, offset: str):
        @contextmanager
        def extract(start_time, end_time):
            self.extractions.append((start_time, end_time))
            with BytesIO(b"fake mp3") as clip:
                yield clip

        yield extract
