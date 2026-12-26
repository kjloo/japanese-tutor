from app.model.content.video_content import VideoContent


def test_parses_final_cue_in_ffmpeg_output(tmp_path):
    media_dir = tmp_path / "input" / "sample"
    media_dir.mkdir(parents=True)
    output_dir = tmp_path / "output" / "mine" / "sample"
    (media_dir / "sample.mp4").touch()
    (media_dir / "sample.srt").write_text(
        "1\n00:00:01,000 --> 00:00:02,000\nTest\n", encoding="utf-8"
    )

    video = VideoContent(str(media_dir), str(output_dir), "sample.srt", "sample.mp4")
    cues = video.parse_file()

    assert [cue.sentence for cue in cues] == ["Test"]
