from unittest.mock import patch

import ffmpeg
import pytest

from app.gateway.media.ffmpeg_media_gateway import FFmpegMediaGateway
from app.gateway.storage.local_mining_storage_gateway import LocalMiningStorageGateway


@pytest.mark.parametrize(
    "offset, expected_offset",
    [(None, "00:00:00.000"), ("00:00:02.500", "00:00:02.500")],
)
def test_file_manager_loads_mp4_and_srt_with_or_without_offset(
    tmp_path, offset, expected_offset
):
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "output"
    media_dir = input_dir / "sample"
    media_dir.mkdir(parents=True)
    output_dir.mkdir()
    video = media_dir / "sample.mp4"
    video.touch()
    (media_dir / "sample.srt").write_text(
        "1\n00:00:01,000 --> 00:00:02,000\nTest\n", encoding="utf-8"
    )
    if offset is not None:
        (media_dir / "sample.offset").write_text(offset + "\n", encoding="utf-8")

    with patch(
        "app.gateway.media.ffmpeg_media_gateway.ffmpeg.input", wraps=ffmpeg.input
    ) as ffmpeg_input:
        manager = LocalMiningStorageGateway(
            str(input_dir), str(output_dir), FFmpegMediaGateway()
        )
        source = manager.get_video_by_name("sample")
        assert source.offset == expected_offset
        ffmpeg_input.assert_called_with(str(media_dir / "sample.srt"))

    assert source.subtitles.name == "sample.vtt"
    assert (media_dir / "sample.vtt").is_file()
