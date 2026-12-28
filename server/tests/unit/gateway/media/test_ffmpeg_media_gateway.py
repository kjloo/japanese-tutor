import logging
from pathlib import Path
from unittest.mock import Mock

import ffmpeg

from app.gateway.media.ffmpeg_media_gateway import FFmpegMediaGateway
from app.module.logging_module import logger
from tests.fakes.fake_media_asset import FakeMediaAsset


def test_extract_reuses_materialized_video_and_cleans_up(monkeypatch, caplog):
    asset = FakeMediaAsset("video.mp4", b"v" * (2 * 1024 * 1024))
    stream = Mock()
    make_input = Mock(return_value=Mock(audio=stream))
    monkeypatch.setattr(ffmpeg, "input", make_input)
    output = stream.filter.return_value.filter.return_value.output

    def encode(path, **kwargs):
        def run(**kwargs):
            Path(path).write_bytes(b"mp3")

        return Mock(run=run)

    output.side_effect = encode

    with (
        caplog.at_level(logging.DEBUG, logger=logger.name),
        FFmpegMediaGateway().open_audio(asset, "00:00:02.500") as extract,
    ):
        make_input.assert_not_called()
        with extract("1", "2") as audio:
            assert audio.read() == b"mp3"
            clip = Path(audio.name)
        assert not clip.exists()
        path = Path(make_input.call_args.args[0])
        assert path.stat().st_size == len(asset.data)
        make_input.assert_called_once_with(str(path), ss="00:00:02.500")
        stream.filter.side_effect = ffmpeg.Error("ffmpeg", b"", b"invalid input")
        with extract("2", "3") as audio:
            assert audio is None
        assert path.exists()
    make_input.assert_called_once()
    assert not path.exists()
    assert asset.reader.closed
    assert "Start: 1 End: 2" in caplog.text
    assert "invalid input" in caplog.text
