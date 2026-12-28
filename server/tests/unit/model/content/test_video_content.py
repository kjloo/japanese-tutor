from app.gateway.media.ffmpeg_media_gateway import FFmpegMediaGateway
from app.gateway.storage.local_media_asset import LocalMediaAsset
from app.model.content.video_content import VideoContent
from tests.fakes.fake_media_asset import FakeMediaAsset
from tests.fakes.fake_media_gateway import FakeMediaGateway


def test_video_content_uses_injected_media_gateway():
    media = FakeMediaGateway()
    content = VideoContent(
        "sample",
        FakeMediaAsset("source.srt", b""),
        FakeMediaAsset("source.mp4", b""),
        media=media,
        save_clip=lambda *_: None,
    )
    assert content.subtitles.name == "source.vtt"
    assert media.conversions == ["source.srt"]


def test_parses_final_cue_in_ffmpeg_output(tmp_path):
    media_dir = tmp_path / "input" / "sample"
    media_dir.mkdir(parents=True)
    (media_dir / "sample.mp4").touch()
    (media_dir / "sample.srt").write_text(
        "1\n00:00:01,000 --> 00:00:02,000\nTest\n", encoding="utf-8"
    )

    video = VideoContent(
        "sample",
        LocalMediaAsset(media_dir / "sample.srt"),
        LocalMediaAsset(media_dir / "sample.mp4"),
        media=FFmpegMediaGateway(),
        save_clip=lambda *_: None,
    )
    cues = video.parse_file()

    assert [cue.sentence for cue in cues] == ["Test"]
