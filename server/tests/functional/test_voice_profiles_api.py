import io
import json
from struct import unpack

import numpy as np
import pytest
import soundfile as sf

from app.module import gateway_module
from app.service.speech import tts_service
from app.service.speech.voice_profile_repository import VoiceProfileRepository


def assert_same_wav_audio(actual, expected):
    with (
        sf.SoundFile(io.BytesIO(actual)) as actual_wav,
        sf.SoundFile(io.BytesIO(expected)) as expected_wav,
    ):
        for field in ("format", "subtype", "samplerate", "channels", "frames"):
            assert getattr(actual_wav, field) == getattr(expected_wav, field), field
        np.testing.assert_array_equal(actual_wav.read(), expected_wav.read())


def test_draft_preview_matches_created_mood(client, voice_store, wav):
    url = "/api/speech/profiles"
    files = {"wav": ("source.wav", wav(), "audio/wav")}
    recipe = '{"start":0.25,"end":0.75,"cuts":[{"start":0.1,"end":0.35},{"start":0.9,"end":1}]}'
    preview = client.post(f"{url}/preview", data={"recipe": recipe}, files=files)
    assert preview.status_code == 200, preview.text
    assert client.get(url).json() == []
    form = {"mood": "Calm", "transcript": "Hello", "recipe": recipe}
    created = client.post(
        url, data={"name": "Yui", "japanese_name": "ゆい", **form}, files=files
    )
    assert created.status_code == 201, created.text
    profile = created.json()
    added = client.post(
        f"{url}/{profile['id']}/moods", data={**form, "mood": "Happy"}, files=files
    )
    assert added.status_code == 201, added.text
    for mood in added.json()["moods"]:
        assert mood["recipe"]["cuts"] == json.loads(recipe)["cuts"]
        assert_same_wav_audio(
            client.get(f"{url}/{profile['id']}/moods/{mood['id']}/audio").content,
            preview.content,
        )
    assert len(sf.read(io.BytesIO(preview.content))[0]) == 3200


def test_upload_edit_and_clone(client, monkeypatch, tmp_path, voice_store, wav):
    monkeypatch.setattr(tts_service, "OUTPUT_DIR", tmp_path)
    sent = []
    monkeypatch.setattr(
        gateway_module.tts_gateway, "synthesize", lambda r: sent.append(r) or b"mp3"
    )
    url = "/api/speech/profiles"
    result = client.post(
        url,
        data={
            "name": "Yui",
            "japanese_name": "ゆい",
            "mood": "Calm",
            "transcript": "original",
        },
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
    reference = directory / "reference.wav"
    assert client.get(f"{path}/audio").content == reference.read_bytes()
    assert_same_wav_audio(reference.read_bytes(), preview.content)
    assert client.put(path, data=form).status_code == 200
    assert_same_wav_audio(reference.read_bytes(), preview.content)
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
    assert sent[0].reference_text == "edited"
    with open(sent[0].reference_audio, "rb") as rendered_file:
        assert rendered_file.read() == reference.read_bytes()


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
    created = client.post(
        url, data={"name": "Yui", "japanese_name": "ゆい", **form}, files=files
    )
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
    assert_same_wav_audio(client.get(f"{path}/audio").content, preview.content)


def test_stored_mood_edit_rejects_clipping_without_rewriting_original(
    client, voice_store, wav
):
    url = "/api/speech/profiles"
    created = client.post(
        url,
        data={
            "name": "Ken",
            "japanese_name": "けん",
            "mood": "Happy",
            "transcript": "こんにちは",
        },
        files={"wav": ("ken.wav", wav(), "audio/wav")},
    )
    assert created.status_code == 201, created.text
    repo = VoiceProfileRepository.configured()
    assert not (voice_store / "voices.json").exists()
    profile = created.json()
    stored = repo.profile_gateway.get_profile(profile["id"])
    assert stored.moods[0].original == f"{stored.id}/{stored.moods[0].id}/original.wav"
    assert (
        stored.moods[0].reference == f"{stored.id}/{stored.moods[0].id}/reference.wav"
    )
    path = f"{url}/{profile['id']}/moods/{profile['moods'][0]['id']}"
    assert client.get(f"{path}/audio").content == wav()
    invalid = client.post(f"{path}/preview", data={"recipe": '{"gain_db": 20}'})
    assert invalid.status_code == 400
    assert "clip" in invalid.json()["error"]
    assert (
        client.put(path, data={"mood": "Soft", "transcript": "こんにちは"}).status_code
        == 200
    )
    assert client.get(url).json()[0]["moods"][0]["mood"] == "Soft"
    assert repo.profile_gateway.get_profile(stored.id).moods[0].mood == "Soft"
    assert client.get(f"{path}/audio?original=true").content == wav()


def test_new_profiles_require_real_wav(client, voice_store):
    assert VoiceProfileRepository.configured().profile_gateway.list_profiles() == []
    assert not (voice_store / "voices.json").exists()
    data = {
        "name": "Yui",
        "japanese_name": "ゆい",
        "mood": "Calm",
        "transcript": "hello",
    }
    assert client.post("/api/speech/profiles", data=data).status_code == 422
    invalid = client.post(
        "/api/speech/profiles", data=data, files={"wav": ("invalid.wav", b"fake")}
    )
    assert invalid.status_code == 400
    assert client.get("/api/speech/profiles").json() == []


def test_voice_profiles_ignore_legacy_entries(client, voice_store, wav):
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
    manifest = root / "train.jsonl"
    before = manifest.read_bytes()
    response = client.get("/api/speech/profiles")
    assert response.status_code == 200
    assert response.json() == []
    assert manifest.read_bytes() == before
    for entry in entries:
        assert (root / entry["audio"]).read_bytes() == wav([0.0])


def test_create_and_rename_bilingual_profile(client, voice_store, wav):
    endpoint = "/api/speech/profiles"
    data = {
        "name": "Yui",
        "japanese_name": "ゆい",
        "mood": "Calm",
        "transcript": "こんにちは",
    }
    files = {"wav": ("source.wav", wav(), "audio/wav")}
    invalid = client.post(
        endpoint, data={**data, "japanese_name": "あ" * 101}, files=files
    )
    assert invalid.status_code == 400
    assert client.get(endpoint).json() == []

    created = client.post(endpoint, data=data, files=files)
    assert created.status_code == 201
    profile = created.json()
    assert profile["japanese_name"] == "ゆい"
    profile_url = f"{endpoint}/{profile['id']}"
    renamed = client.put(profile_url, json={"name": "Yui", "japanese_name": "結衣"})
    assert renamed.status_code == 200
    assert renamed.json()["japanese_name"] == "結衣"
    assert client.get(endpoint).json()[0]["japanese_name"] == "結衣"
    assert renamed.json()["moods"] == profile["moods"]


@pytest.mark.parametrize(
    "bad_names",
    [
        {"name": "Yui"},
        {"japanese_name": "ゆい"},
        {"name": " ", "japanese_name": "ゆい"},
        {"name": "Yui", "japanese_name": " "},
        {"name": "Yui", "japanese_name": "Yui"},
        {"name": "123", "japanese_name": "ゆい"},
        {"name": "京子", "japanese_name": "ゆい"},
        {"name": "Kyoko123", "japanese_name": "ゆい"},
        {"name": "Kyoko", "japanese_name": "Kyokoあ"},
        {"name": "Mary-Jane", "japanese_name": "ゆい"},
        {"name": "Mary Jane", "japanese_name": "ゆい"},
        {"name": "O'Connor", "japanese_name": "ゆい"},
        {"name": "Taro", "japanese_name": "タロウ・ヤマダ"},
        {"name": "Taro", "japanese_name": "山田　太郎"},
    ],
)
def test_clone_profile_create_and_rename_require_valid_names(
    client, voice_store, wav, bad_names
):
    endpoint = "/api/speech/profiles"
    data = {"mood": "Calm", "transcript": "こんにちは"}
    files = {"wav": ("source.wav", wav(), "audio/wav")}
    assert (
        client.post(endpoint, data={**data, **bad_names}, files=files).status_code
        == 400
    )
    created = client.post(
        endpoint, data={**data, "name": "Yui", "japanese_name": "ゆい"}, files=files
    )
    assert created.status_code == 201
    assert (
        client.put(f"{endpoint}/{created.json()['id']}", json=bad_names).status_code
        == 400
    )


@pytest.mark.parametrize("missing", ["name", "japanese_name"])
def test_incomplete_profile_can_be_repaired_without_replacing_recordings(
    client, voice_store, wav, monkeypatch, tmp_path, missing
):
    endpoint = "/api/speech/profiles"
    names = {"name": "Yui", "japanese_name": "ゆい"}
    created = client.post(
        endpoint,
        data={**names, "mood": "Calm", "transcript": "こんにちは"},
        files={"wav": ("source.wav", wav())},
    )
    assert created.status_code == 201
    profile = created.json()
    gateway = VoiceProfileRepository.configured().profile_gateway
    stored = gateway.get_profile(profile["id"])
    setattr(stored, missing, "")
    gateway.save_profile(stored)
    profile_url = f"{endpoint}/{profile['id']}"
    mood_url = f"{profile_url}/moods/{profile['moods'][0]['id']}/audio"
    assert client.get(profile_url).json()[missing] == ""
    assert client.get(endpoint).json()[0]["moods"] == profile["moods"]
    assert client.get(mood_url).content == wav()
    output = {
        "mode": "clone",
        "text": "おはよう",
        "lang": "Japanese",
        "name": client.get(profile_url).json()["name"],
        "ref": "Calm",
    }
    blocked = client.post("/api/speech/generate", json=output)
    assert blocked.status_code == 400
    assert "both" in blocked.json()["error"]
    repaired = client.put(profile_url, json=names)
    assert repaired.status_code == 200
    assert repaired.json()["moods"] == profile["moods"]
    assert client.get(mood_url).content == wav()
    monkeypatch.setattr(tts_service, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(gateway_module.tts_gateway, "synthesize", lambda _: b"reply")
    assert (
        client.post("/api/speech/generate", json={**output, "name": "Yui"}).status_code
        == 200
    )


def test_voice_profiles_without_entries_is_empty(client, voice_store):
    response = client.get("/api/speech/profiles")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize("target", ["clone", "learner"])
def test_avatar_round_trip_caps_saved_dimensions(client, voice_store, wav, png, target):
    profiles = "/api/speech/profiles"
    created = client.post(
        profiles,
        data={
            "name": "Yui",
            "japanese_name": "ゆい",
            "mood": "Calm",
            "transcript": "こんにちは",
        },
        files={"wav": ("source.wav", wav(), "audio/wav")},
    ).json()
    assert created["has_avatar"] is False
    profile_url = f"{profiles}/{created['id']}"
    endpoint = (
        f"{profile_url}/avatar" if target == "clone" else "/api/speech/learner/avatar"
    )
    status_url = profile_url if target == "clone" else f"{endpoint}/status"
    assert client.get(endpoint).status_code == 404
    assert client.get(status_url).json()["has_avatar"] is False

    def upload(data):
        return client.put(endpoint, files={"file": ("avatar.png", data, "image/png")})

    assert upload(png(1200, 800)).status_code == 200
    assert client.get(status_url).json()["has_avatar"] is True
    image = client.get(endpoint)
    assert image.headers["content-type"] == "image/png"
    assert image.headers["cache-control"] == "no-cache"
    assert unpack(">II", image.content[16:24]) == (512, 341)
    assert upload(b"invalid").status_code == 400
    assert upload(png(9000, 8, pixels=False)).status_code == 400
    assert upload(b"x" * (5 * 1024 * 1024 + 1)).status_code == 400
    assert client.get(endpoint).content == image.content

    assert upload(png(20, 10)).status_code == 200
    assert unpack(">II", client.get(endpoint).content[16:24]) == (20, 10)
    assert client.delete(endpoint).status_code == 204
    assert client.get(endpoint).status_code == 404
    assert client.get(status_url).json()["has_avatar"] is False
    assert not list(voice_store.rglob("*.png"))


def test_unknown_clone_has_no_avatar_endpoint(client, voice_store, png):
    endpoint = "/api/speech/profiles/unknown/avatar"
    assert client.get(endpoint).status_code == 404
    assert (
        client.put(endpoint, files={"file": ("avatar.png", png())}).status_code == 404
    )
    assert client.delete(endpoint).status_code == 404


def test_session_voice_designs_once_and_clones_the_same_reference_for_each_reply(
    client, voice_store, wav, monkeypatch, tmp_path
):
    calls = []

    def speech(request):
        calls.append(request)
        return wav() if request.response_format == "wav" else b"reply audio"

    monkeypatch.setattr(gateway_module.tts_gateway, "synthesize", speech)
    monkeypatch.setattr(tts_service, "OUTPUT_DIR", tmp_path)
    mapped_root = tmp_path / "sidecar-voices"
    monkeypatch.setattr(tts_service.tts_config, "reference_root", mapped_root)
    created = client.post(
        "/api/speech/session-voice", json={"instruct": "A calm voice"}
    )
    assert created.status_code == 201
    voice = created.json()
    reference = next(voice_store.rglob("reference.wav"))
    assert voice["session_voice_id"] == reference.parent.name
    assert sf.info(reference).format == "WAV"
    assert client.get("/api/speech/profiles").json() == []
    for line in ("おはよう。", "またね。"):
        response = client.post(
            "/api/speech/generate",
            json={
                "mode": "clone",
                "text": line,
                "lang": "Japanese",
                "session_voice_id": voice["session_voice_id"],
            },
        )
        assert response.status_code == 200
    assert [request.mode for request in calls] == [
        "generate",
        "clone",
        "clone",
    ]
    assert calls[0].text == voice["transcript"]
    assert calls[0].instruct == "A calm voice"
    for request in calls[1:]:
        assert request.reference_audio == str(
            mapped_root / reference.relative_to(voice_store)
        )
        assert request.reference_text == voice["transcript"]


def test_session_voice_rejects_invalid_and_unknown_requests(client, voice_store):
    design = "/api/speech/session-voice"
    assert client.post(design, json={"instruct": " "}).status_code == 400
    assert (
        client.post(
            design, json={"instruct": "Voice", "seed_text": "x" * 301}
        ).status_code
        == 400
    )
    clone = {"mode": "clone", "text": "こんにちは", "lang": "Japanese"}
    assert client.post("/api/speech/generate", json=clone).status_code == 400
    assert (
        client.post(
            "/api/speech/generate", json={**clone, "session_voice_id": "../../etc"}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/speech/generate", json={**clone, "session_voice_id": "a" * 32}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/speech/generate",
            json={**clone, "session_voice_id": "a" * 32, "name": "Yui", "ref": "calm"},
        ).status_code
        == 400
    )
