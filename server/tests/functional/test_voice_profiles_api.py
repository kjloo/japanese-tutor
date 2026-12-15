import io
import json
import wave

import numpy as np
import soundfile as sf

from app.service.speech import tts_service
from app.service.speech.voice_profile_repository import VoiceProfileRepository


def wav():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        out.writeframes(np.full(8000, 8192, dtype="<i2").tobytes())
    return buf.getvalue()


def test_upload_edit_and_clone(client, monkeypatch, tmp_path):
    monkeypatch.setattr(tts_service.tts_config, "voices_dir", tmp_path)
    monkeypatch.setattr(
        tts_service.tts_config, "legacy_dataset", tmp_path / "absent.jsonl"
    )
    monkeypatch.setattr(tts_service.tts_config, "reference_root", None)
    monkeypatch.setattr(tts_service, "OUTPUT_DIR", tmp_path)
    sent = []
    monkeypatch.setattr(
        tts_service.tts_gateway, "generate_speech", lambda r: sent.append(r) or b"mp3"
    )
    url = "/api/speech/profiles"
    result = client.post(
        url,
        data={"name": "Yui", "mood": "Calm", "transcript": "original"},
        files={"wav": ("source.wav", wav(), "audio/wav")},
    )
    assert result.status_code == 201, result.text
    profile = result.json()
    directory = tmp_path / profile["id"] / profile["moods"][0]["id"]
    assert (directory / "original.wav").read_bytes() == wav()
    assert (directory / "reference.wav").read_bytes() == wav()
    path = f"{url}/{profile['id']}/moods/{profile['moods'][0]['id']}"
    assert client.get(f"{path}/audio").content == wav()
    recipe = json.dumps(
        {"start": 0.1, "end": 0.9, "cuts": [{"start": 0.3, "end": 0.5}], "gain_db": 6}
    )
    form = {"mood": "Warm", "transcript": "edited", "recipe": recipe}
    preview = client.post(f"{path}/preview", data={"recipe": recipe})
    assert preview.status_code == 200, preview.text
    edited = client.put(path, data=form)
    assert edited.status_code == 200, edited.text
    assert client.get(f"{path}/audio?original=true").content == wav()
    assert client.get(f"{path}/audio").content == preview.content
    assert (directory / "reference.wav").read_bytes() == preview.content
    assert client.put(path, data=form).status_code == 200
    assert (directory / "reference.wav").read_bytes() == preview.content
    rendered, rate = sf.read(io.BytesIO(preview.content))
    assert rate == 8000
    assert len(rendered) == 4800
    np.testing.assert_allclose(rendered, 0.25 * 10 ** (6 / 20), atol=1e-6)
    (saved_profile,) = client.get(url).json()
    assert saved_profile["name"] == "Yui"
    assert [mood["mood"] for mood in saved_profile["moods"]] == ["Warm"]
    generated = client.post(
        "/api/speech/generate",
        json={
            "mode": "clone",
            "name": "Yui",
            "ref": "Warm",
            "text": "hi",
            "lang": "English",
        },
    )
    assert generated.status_code == 200, generated.text
    assert sent[0]["ref_text"] == "edited"
    with open(sent[0]["ref_audio"], "rb") as rendered_file:
        assert rendered_file.read() == preview.content


def test_legacy_sample_is_editable_without_overwriting_the_dataset(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(tts_service.tts_config, "voices_dir", tmp_path / "voices")
    monkeypatch.setattr(
        tts_service.tts_config, "legacy_dataset", tmp_path / "train.jsonl"
    )
    entry = {"name": "Ken", "label": "Happy", "text": "こんにちは", "audio": "ken.wav"}
    source = tmp_path / "ken.wav"
    source.write_bytes(wav())
    index = tmp_path / "train.jsonl"
    index.write_text(json.dumps(entry) + "\n")
    repo = VoiceProfileRepository.configured()
    repo.initialize()
    manifest = tmp_path / "voices" / "voices.json"
    initial = manifest.read_bytes()
    assert json.loads(initial)[0]["name"] == "Ken"
    repo.initialize()
    assert manifest.read_bytes() == initial
    url = "/api/speech/profiles"
    profile = client.get(url).json()[0]
    path = f"{url}/{profile['id']}/moods/{profile['moods'][0]['id']}"
    assert client.get(f"{path}/audio").content == wav()
    invalid = client.post(f"{path}/preview", data={"recipe": '{"gain_db": 20}'})
    assert invalid.status_code == 400
    assert "clip" in invalid.json()["error"]
    assert (
        client.put(path, data={"mood": "Soft", "transcript": entry["text"]}).status_code
        == 200
    )
    assert client.get(url).json()[0]["moods"][0]["mood"] == "Soft"
    assert source.read_bytes() == wav()
    assert json.loads(index.read_text()) == entry


def test_new_profiles_require_real_wav(client, monkeypatch, tmp_path):
    monkeypatch.setattr(tts_service.tts_config, "voices_dir", tmp_path)
    monkeypatch.setattr(
        tts_service.tts_config, "legacy_dataset", tmp_path / "absent.jsonl"
    )
    VoiceProfileRepository.configured().initialize()
    assert json.loads((tmp_path / "voices.json").read_text()) == []
    data = {"name": "Yui", "mood": "Calm", "transcript": "hello"}
    assert client.post("/api/speech/profiles", data=data).status_code == 422
    invalid = client.post(
        "/api/speech/profiles", data=data, files={"wav": ("invalid.wav", b"fake")}
    )
    assert invalid.status_code == 400
    assert client.get("/api/speech/profiles").json() == []
