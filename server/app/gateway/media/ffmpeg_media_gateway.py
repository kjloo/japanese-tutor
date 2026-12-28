from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from typing import BinaryIO

import ffmpeg

from app.gateway.media.buffered_media_asset import BufferedMediaAsset
from app.gateway.media.media_gateway import AudioExtraction, MediaGateway
from app.gateway.storage.local_media_asset import LocalMediaAsset
from app.model.content.media_asset import MediaAsset
from app.module.logging_module import logger


class FFmpegMediaGateway(MediaGateway):
    @staticmethod
    @contextmanager
    def _local_input(source: MediaAsset) -> Iterator[Path]:
        if isinstance(source, LocalMediaAsset):
            yield source.path
            return
        with TemporaryDirectory() as directory:
            path = Path(directory) / ("input" + Path(source.name).suffix)
            with source.open() as stream, path.open("wb") as target:
                copyfileobj(stream, target)
            yield path

    @contextmanager
    def open_audio(self, source: MediaAsset, offset: str) -> Iterator[AudioExtraction]:
        with ExitStack() as stack:
            stream = None

            @contextmanager
            def extract(start_time: str, end_time: str) -> Iterator[BinaryIO | None]:
                nonlocal stream
                if stream is None:
                    path = stack.enter_context(self._local_input(source))
                    stream = ffmpeg.input(str(path), ss=offset).audio
                with TemporaryDirectory() as directory:
                    output = Path(directory) / "clip.mp3"
                    logger.debug(
                        "Extracting video segment Start: %s End: %s",
                        start_time,
                        end_time,
                    )
                    try:
                        (
                            stream.filter("atrim", start=start_time, end=end_time)
                            .filter("asetpts", "PTS-STARTPTS")
                            .output(str(output), format="mp3", acodec="libmp3lame")
                            .run(overwrite_output=True)
                        )
                    except ffmpeg.Error as exc:
                        logger.error("Failed to extract video segment: %s", exc.stderr)
                        yield None
                        return
                    with output.open("rb") as clip:
                        yield clip

            yield extract

    def convert_subtitles(self, source: MediaAsset) -> MediaAsset:
        try:
            with self._local_input(source) as path:
                if isinstance(source, LocalMediaAsset):
                    destination = path.with_suffix(".vtt")
                    ffmpeg.input(str(path)).output(
                        str(destination), format="webvtt"
                    ).run(overwrite_output=True)
                    return LocalMediaAsset(destination)
                data, _ = (
                    ffmpeg.input(str(path))
                    .output("pipe:", format="webvtt")
                    .run(capture_stdout=True)
                )
                return BufferedMediaAsset(
                    Path(source.name).with_suffix(".vtt").name, data
                )
        except ffmpeg.Error as exc:
            logger.debug("Error occurred during subtitle conversion: %s", exc.stderr)
            raise RuntimeError(f"Failed to convert {source.name} to .vtt") from exc
