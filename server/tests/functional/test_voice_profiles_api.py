import io
import json

import numpy as np
import soundfile as sf

from app.service.speech import tts_service
from app.service.speech.voice_profile_repository import VoiceProfileRepository


def test_draft_preview_matches_created_mood(client, voice_store, wav):
    url = "/api/speech/profiles"
    files = {"wav": ("source.wav", wav(), "audio/wav")}
    recipe = '{"start":0.25,"end":0.75,"cuts":[{"start":0.1,"end":0.35},{"start":0.9,"end":1}]}'
    preview = client.post(f"{url}/preview", data={"recipe": recipe}, files=files)
    assert preview.status_code == 200, preview.text
    assert client.get(url).json() == []
    form = {"mood": "Calm", "transcript": "Hello", "recipe": recipe}
    created = client.post(url, data={"name": "Yui", **form}, files=files)
    assert created.status_code == 201, created.text
    profile = created.json()
    added = client.post(
        f"{url}/{profile['id']}/moods", data={**form, "mood": "Happy"}, files=files
    )
    assert added.status_code == 201, added.text
    for mood in added.json()["moods"]:
        assert mood["recipe"]["cuts"] == json.loads(recipe)["cuts"]
        assert (
            client.get(f"{url}/{profile['id']}/moods/{mood['id']}/audio").content
            == preview.content
        )
    assert len(sf.read(io.BytesIO(preview.content))[0]) == 3200


def test_upload_edit_and_clone(client, monkeypatch, tmp_path, voice_store, wav):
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
    directory = voice_store / profile["id"] / profile["moods"][0]["id"]
    assert (directory / "original.wav").read_bytes() == wav()
    assert (directory / "reference.wav").read_bytes() == wav()
    path = f"{url}/{profile['id']}/moods/{profile['moods'][0]['id']}"
    assert client.get(f"{path}/audio").content == wav()
    unchanged = client.post(f"{path}/preview", data={"recipe": "{}"})
    assert unchanged.status_code == 200
    assert unchanged.content == wav()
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


def test_replacement_is_decoded_once_per_request(client, monkeypatch, voice_store, wav):
    files = {"wav": ("source.wav", wav(), "audio/wav")}
    original_sound_file = sf.SoundFile
    decodes = []

    def counted_sound_file(*args, **kwargs):
        if kwargs.get("mode", args[1] if len(args) > 1 else "r") == "r":
            decodes.append(args[0])
        return original_sound_file(*args, **kwargs)

    monkeypatch.setattr(sf, "SoundFile", counted_sound_file)
    url = "/api/speech/profiles"
    form = {"mood": "Calm", "transcript": "words"}
    created = client.post(url, data={"name": "Yui", **form}, files=files)
    assert created.status_code == 201
    assert len(decodes) == 1
    profile = created.json()
    path = f"{url}/{profile['id']}/moods/{profile['moods'][0]['id']}"
    recipe = '{"gain_db": -6}'
    decodes.clear()
    preview = client.post(f"{path}/preview", data={"recipe": recipe}, files=files)
    assert preview.status_code == 200
    assert len(decodes) == 1
    decodes.clear()
    saved = client.put(path, data={**form, "recipe": recipe}, files=files)
    assert saved.status_code == 200
    assert len(decodes) == 1
    assert client.get(f"{path}/audio").content == preview.content


def test_legacy_mood_is_editable_without_overwriting_the_dataset(
    client, tmp_path, voice_store, wav
):
    entry = {"name": "Ken", "label": "Happy", "text": "こんにちは", "audio": "ken.wav"}
    source = tmp_path / "ken.wav"
    source.write_bytes(wav())
    index = tmp_path / "train.jsonl"
    index.write_text(json.dumps(entry) + "\n")
    repo = VoiceProfileRepository.configured()
    repo.initialize()
    manifest = voice_store / "voices.json"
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


def test_new_profiles_require_real_wav(client, voice_store):
    VoiceProfileRepository.configured().initialize()
    assert json.loads((voice_store / "voices.json").read_text()) == []
    data = {"name": "Yui", "mood": "Calm", "transcript": "hello"}
    assert client.post("/api/speech/profiles", data=data).status_code == 422
    invalid = client.post(
        "/api/speech/profiles", data=data, files={"wav": ("invalid.wav", b"fake")}
    )
    assert invalid.status_code == 400
    assert client.get("/api/speech/profiles").json() == []


def test_list_voice_profiles_returns_migrated_moods(client, voice_store, wav):
    entries = [
        {"name": "Yui", "label": "happy", "audio": "yui_happy.wav"},
        {"name": "Yui", "label": "calm", "audio": "yui_calm.wav"},
        {"name": "Ken", "label": "calm", "audio": "ken_calm.wav"},
    ]
    root = voice_store.parent
    (root / "train.jsonl").write_text(
        "\n".join(json.dumps(entry) for entry in entries) + "\n"
    )
    for entry in entries:
        (root / entry["audio"]).write_bytes(wav([0.0]))
    response = client.get("/api/speech/profiles")
    assert response.status_code == 200
    assert {
        profile["name"]: sorted(mood["mood"] for mood in profile["moods"])
        for profile in response.json()
    } == {"Ken": ["calm"], "Yui": ["calm", "happy"]}


def test_voice_profiles_without_legacy_entries_is_empty(client, voice_store):
    response = client.get("/api/speech/profiles")
    assert response.status_code == 200
    assert response.json() == []
