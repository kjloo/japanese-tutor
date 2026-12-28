import io
import struct
import zlib

import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from app.module import gateway_module
from app.module.app_module import app, config, register_all_blueprints
from tests.fakes.fake_voice_profile_gateway import FakeVoiceProfileGateway

register_all_blueprints(app)


@pytest.fixture
def png():
    def build(width=20, height=10, *, pixels=True):
        def chunk(kind, body):
            return (
                struct.pack(">I", len(body))
                + kind
                + body
                + struct.pack(">I", zlib.crc32(kind + body))
            )

        header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        scanlines = (b"\0" + b"\xaf\x9f\x8f" * width) * height if pixels else b""
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(scanlines))
            + chunk(b"IEND", b"")
        )

    return build


@pytest.fixture
def wav():
    def build(samples=None, rate=8000):
        buffer = io.BytesIO()
        sf.write(
            buffer,
            [0.25] * rate if samples is None else samples,
            rate,
            format="WAV",
            subtype="PCM_16",
        )
        return buffer.getvalue()

    return build


@pytest.fixture
def voice_store(tmp_path, monkeypatch):
    monkeypatch.setattr(config.TTS_CONFIG, "voices_dir", tmp_path / "voices")
    monkeypatch.setattr(config.TTS_CONFIG, "reference_root", None)
    monkeypatch.setattr(
        gateway_module, "voice_profile_gateway", FakeVoiceProfileGateway()
    )
    return tmp_path / "voices"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    root = tmp_path_factory.mktemp("voice-profiles")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(config.TTS_CONFIG, "voices_dir", root / "voices")
        patch.setattr(
            gateway_module, "voice_profile_gateway", FakeVoiceProfileGateway()
        )
        with TestClient(app) as client:
            yield client
