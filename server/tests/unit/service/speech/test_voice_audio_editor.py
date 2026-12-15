import io

import numpy as np
import pytest
import soundfile as sf

from app.service.speech.voice_audio_editor import (
    AudioRecipe,
    TimeRange,
    VoiceAudioEditor,
)

RATE = 16000


def wav(samples):
    source = io.BytesIO()
    sf.write(source, samples, RATE, format="WAV", subtype="PCM_16")
    source.seek(0)
    return source


@pytest.mark.parametrize("factor", [0.5, 2])
def test_render_trims_cuts_and_adjusts_gain_without_changing_rate_or_channels(factor):
    frames = np.arange(12) / 64
    stereo = np.column_stack((frames, -frames / 2))
    recipe = AudioRecipe(
        start=1 / RATE,
        end=11 / RATE,
        cuts=[
            TimeRange(start=8 / RATE, end=10 / RATE),
            TimeRange(start=3 / RATE, end=5 / RATE),
        ],
        gain_db=20 * np.log10(factor),
    )

    result = VoiceAudioEditor.render(wav(stereo), recipe)

    with sf.SoundFile(io.BytesIO(result)) as output:
        assert (output.samplerate, output.channels, output.subtype) == (
            RATE,
            2,
            "FLOAT",
        )
        expected = stereo[[1, 2, 5, 6, 7, 10]] * factor
        np.testing.assert_allclose(output.read(always_2d=True), expected, atol=1e-8)


def test_render_rejects_clipping_in_either_channel():
    with pytest.raises(ValueError, match="clip"):
        VoiceAudioEditor.render(wav([[0.25, -0.75]]), AudioRecipe(gain_db=6))


@pytest.mark.parametrize(
    ("recipe", "message"),
    [
        (AudioRecipe(start=1), "Trim boundaries"),
        (AudioRecipe(cuts=[TimeRange(start=0, end=2 / RATE)]), "Leave some audio"),
        (
            AudioRecipe(
                cuts=[
                    TimeRange(start=0, end=2 / RATE),
                    TimeRange(start=1 / RATE, end=2 / RATE),
                ]
            ),
            "must not overlap",
        ),
    ],
)
def test_render_rejects_invalid_edit_ranges(recipe, message):
    with pytest.raises(ValueError, match=message):
        VoiceAudioEditor.render(wav([0.25, 0.5]), recipe)
