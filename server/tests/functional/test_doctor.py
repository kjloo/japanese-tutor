import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(
    (
        "ready",
        "approval",
        "override_python",
        "dictionaries_ready",
        "compose_works",
        "key",
    ),
    [
        (False, "false", False, False, True, None),
        (True, "true", False, True, True, "test-key-not-a-credential"),
        (False, "0", True, True, True, None),
        (True, "true", False, False, True, None),
        (False, "true", False, True, True, '""'),
        (True, "true", False, True, False, None),
    ],
)
def test_doctor_status_and_exit(
    tmp_path, ready, approval, override_python, dictionaries_ready, compose_works, key
):
    for filename in ("Makefile", "scripts/doctor.sh"):
        destination = tmp_path / filename
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / filename, destination)

    tools = tmp_path / "bin"
    tools.mkdir()
    for name, body in {
        "git": "exit 0",
        "direnv": f"printf 'Found RC allowed {approval}\\n'",
        "python3.13": "exit 0" if ready or override_python else "exit 1",
        "node": "echo true" if ready or override_python else "echo false",
        "npm": "exit 0",
        "ffmpeg": "exit 0",
        "ss": "exit 0",
        "uname": (
            'if [ "$1" = -s ]; then echo Darwin; else echo arm64; fi'
            if override_python
            else "echo Linux"
        ),
        "docker": (
            'if [ "$2" = version ]; then echo 2.24.0; fi\n'
            f'if [ "$2" = ps ]; then exit {0 if compose_works else 1}; fi'
        ),
    }.items():
        path = tools / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    if ready or dictionaries_ready:
        (tmp_path / "dictionaries").mkdir()
    if dictionaries_ready:
        for filename in ("unidic-3.10.zip", "jmdict_english.zip"):
            (tmp_path / "dictionaries" / filename).write_bytes(b"PK")
    if ready:
        for directory in ("input", "output", "data/voices", "server"):
            (tmp_path / directory).mkdir(parents=True)
        (tmp_path / ".ignorelist.json").write_text("[]")
        for path in ("input", "output", "dictionaries", ".ignorelist.json"):
            (tmp_path / "server" / path).symlink_to(f"../{path}")
        venv = tmp_path / ".direnv/python-3.13"
        modules = tmp_path / "client/node_modules"
        for directory, filenames in (
            (venv / "bin", ("pip", "python", "uvicorn", "pytest", "ruff", "black")),
            (modules / ".bin", ("vite", "vitest", "eslint", "prettier")),
        ):
            directory.mkdir(parents=True)
            for filename in filenames:
                path = directory / filename
                path.write_text(f"#!{venv}/bin/python\n")
                path.chmod(0o755)
            (directory.parent / ".setup-stamp").touch()

    env_file = tmp_path / ".env"
    if key is not None:
        env_file.write_text(f"OPENROUTER_API_KEY={key}\n")

    command = ["make", "doctor"]
    python_override = f"PYTHON={tools / 'python3.13'}"
    if override_python:
        command.append(python_override)
    result = subprocess.run(
        command,
        cwd=tmp_path,
        env={
            **{
                key: value
                for key, value in os.environ.items()
                if key != "OPENROUTER_API_KEY"
            },
            "PATH": f"{tools}:{os.environ['PATH']}",
            "PYTHON": "python3.13",
            "DIRENV_DIR": f"-{tmp_path.resolve()}" if approval != "false" else "",
            "NO_COLOR": "1",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    expected_status = "[OK]" if ready else "[FAIL]"
    core_ready = dictionaries_ready and compose_works
    assert result.returncode == (0 if ready and core_ready else 2)
    for section in (
        "Core prerequisites (both launch modes)",
        "Docker mode (make docker/run)",
        "Local dev mode (make dev)",
        "LLM chat (optional)",
        "TTS voice cloning (optional)",
        "Developer conveniences (optional)",
        "Setup actions",
        "Minimal run setup",
        "Feature setup",
        "Summary",
    ):
        assert section in result.stdout
    minimal_setup = result.stdout[
        result.stdout.index("Minimal run setup") : result.stdout.index("Feature setup")
    ]
    if ready and core_ready:
        assert "No missing minimal setup actions" in minimal_setup
    else:
        assert "make setup" in minimal_setup or "make docker/run" in minimal_setup
    if not ready and not override_python:
        assert "PYTHON is a Make variable" in minimal_setup
        for missing_path in ("input/", "output/", "data/voices/", ".ignorelist.json"):
            assert f"missing canonical path: {missing_path}" in result.stdout
    feature_setup = result.stdout[result.stdout.index("Feature setup") :]
    openrouter = feature_setup[
        feature_setup.index("OpenRouter chat") : feature_setup.index("Ollama chat")
    ]
    assert "OPENROUTER_API_KEY" in openrouter
    assert "OPENROUTER_MODEL" in openrouter
    assert "OPENROUTER_BASE_URL" in openrouter
    assert "LLM_PROVIDER=openrouter" in openrouter
    assert ".env" in openrouter
    ollama = feature_setup[
        feature_setup.index("Ollama chat") : feature_setup.index("MLX chat")
    ]
    assert "OLLAMA_MODEL" in ollama
    assert "LLM_PROVIDER=ollama" in ollama
    assert ".env" in ollama
    mlx = feature_setup[
        feature_setup.index("MLX chat") : feature_setup.index("TTS voice cloning")
    ]
    assert "LLM_PROVIDER=mlx" in mlx
    assert "LLM_MODEL_NAME" in mlx
    assert ".env" in mlx
    assert "make sidecar/run" in mlx
    tts = feature_setup[feature_setup.index("TTS voice cloning") :]
    assert "make tts-sidecar/run" in tts
    assert "LLM_PROVIDER" in tts
    assert ".env" in tts
    assert "LLM_PROVIDER=none" in result.stdout
    assert "ollama pull qwen3:8b" in result.stdout
    assert "Python, Node.js, and FFmpeg are bundled" in result.stdout
    if core_ready:
        assert "[OK] Docker mode: ready. Run make docker/run." in result.stdout
    else:
        assert "[FAIL] Docker mode: blocked" in result.stdout
    if ready and core_ready:
        assert "[OK] Local dev mode: ready" in result.stdout
        assert "Run make dev." in result.stdout
    else:
        assert "[FAIL] Local dev mode: blocked" in result.stdout
    if not dictionaries_ready:
        assert "git lfs install && git lfs pull" in result.stdout
    assert f"{expected_status} Server venv" in result.stdout
    assert f"{expected_status} Client dependencies" in result.stdout
    if compose_works:
        assert "[WARN] MongoDB" in result.stdout
    else:
        assert "[FAIL] Compose project status unavailable" in result.stdout
        assert "[SKIP] MongoDB" in result.stdout
    if key is None:
        assert "[WARN] .env" in result.stdout
    else:
        assert "[OK] .env" in result.stdout
        assert key not in result.stdout
    if key in (None, '""'):
        assert (
            "[WARN] OpenRouter (LLM_PROVIDER=openrouter): API key is not set"
            in result.stdout
        )
        assert "Put OPENROUTER_API_KEY in .env" in result.stdout
    else:
        assert (
            "[OK] OpenRouter (LLM_PROVIDER=openrouter): API key is set" in result.stdout
        )
    assert "[OK] API port (:8000) is free" in result.stdout
    assert "[OK] Vite port (:5173) is free" in result.stdout
    if approval == "false":
        assert "[WARN] direnv (optional) has not approved .envrc" in result.stdout
    else:
        assert "[OK] direnv hook and .envrc" in result.stdout
    if override_python:
        assert "[OK] Python 3.13" in result.stdout
        for target in ("setup", "server/setup", "sidecar/setup"):
            assert f"Run make {target} {python_override}." in result.stdout
        for target in ("sidecar/run", "tts-sidecar/run", "doctor"):
            assert f"make {target} {python_override}." in result.stdout
    else:
        assert "[SKIP] Apple Silicon" in result.stdout
        if ready:
            assert "PYTHON=" not in result.stdout
    assert "make _" not in result.stdout
    assert "make server/prepare" not in result.stdout
    assert "\x1b" not in result.stdout
    assert (tmp_path / ".direnv").exists() is ready
    assert env_file.exists() is (key is not None)


def _voice_doctor(tmp_path, setup):
    for filename in ("Makefile", "scripts/doctor.sh"):
        destination = tmp_path / filename
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / filename, destination)
    tools = tmp_path / "bin"
    tools.mkdir()
    for name, body in {
        "git": "exit 0",
        "direnv": "exit 1",
        "python3.13": "exit 1",
        "node": "echo false",
        "ss": "exit 0",
        "uname": "echo Linux",
        "docker": 'if [ "$2" = version ]; then echo 2.24.0; fi',
    }.items():
        path = tools / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)
    voices = tmp_path / "data/voices"
    voices.mkdir(parents=True)
    setup(voices)
    return subprocess.run(
        ["make", "doctor"],
        cwd=tmp_path,
        env={
            **os.environ,
            "PATH": f"{tools}:{os.environ['PATH']}",
            "PYTHON": "python3.13",
            "NO_COLOR": "1",
        },
        capture_output=True,
        text=True,
        check=False,
    ).stdout


@pytest.mark.parametrize(
    ("legacy", "manifest", "expected"),
    [
        (False, None, None),
        (True, None, "[WARN]"),
        (True, "older", "[WARN]"),
        (True, "newer", "[OK]"),
    ],
)
def test_doctor_legacy_voice_import_advisory(tmp_path, legacy, manifest, expected):
    dataset = tmp_path / "my_dataset/train.jsonl"

    def setup(voices):
        if legacy:
            dataset.parent.mkdir()
            dataset.write_text("{}\n")
        if manifest:
            (voices / "voices.json").write_text("[]\n")
            offset = 60 if manifest == "newer" else -60
            stamp = dataset.stat().st_mtime + offset
            os.utime(voices / "voices.json", (stamp, stamp))

    output = _voice_doctor(tmp_path, setup)

    tts = output[output.index("TTS voice cloning") : output.index("Developer")]
    assert "[OK] Voice profiles in data/voices are writable" in tts
    if expected is None:
        assert "Legacy" not in output
    else:
        line = "Legacy my_dataset/train.jsonl is imported into data/voices"
        assert f"{expected} {line}" in tts
        warned = expected == "[WARN]"
        assert ("run make voices/import" in tts) is warned
    assert dataset.exists() is legacy


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write any file")
def test_doctor_warns_when_voice_profiles_are_not_writable(tmp_path):
    mood = tmp_path / "data/voices/profile/mood"
    try:
        output = _voice_doctor(
            tmp_path, lambda voices: (mood.mkdir(parents=True), mood.chmod(0o555))
        )
    finally:
        mood.chmod(0o755)

    assert "[WARN] Voice profiles in data/voices are writable" in output
    assert f"sudo chown -R {os.getuid()}:{os.getgid()} data/voices" in output
