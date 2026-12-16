import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


def _checkout(tmp_path, approval="false", override_python=False):
    for filename in ("Makefile", "scripts/doctor.sh"):
        destination = tmp_path / filename
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / filename, destination)

    tools = tmp_path / "bin"
    tools.mkdir()
    for name, body in {
        "git": "exit 0",
        "direnv": f"printf 'Found RC allowed {approval}\\n'",
        "python3.13": "exit 0",
        "node": "echo true",
        "npm": "exit 0",
        "ffmpeg": "exit 0",
        "ss": "exit 0",
        "uname": (
            'if [ "$1" = -s ]; then echo Darwin; else echo arm64; fi'
            if override_python
            else "echo Linux"
        ),
        "docker": 'if [ "$2" = version ]; then echo 2.24.0; fi',
    }.items():
        path = tools / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)
    return tools


def _run_doctor(tmp_path, tools, approval="false", extra=()):
    return subprocess.run(
        ["make", "doctor", *extra],
        cwd=tmp_path,
        env={
            **os.environ,
            "PATH": f"{tools}:{os.environ['PATH']}",
            "PYTHON": "python3.13",
            "DIRENV_DIR": f"-{tmp_path.resolve()}" if approval != "false" else "",
            "NO_COLOR": "1",
        },
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    ("ready", "approval", "override_python"),
    [(False, "false", False), (True, "true", False), (False, "0", True)],
)
def test_doctor_status_and_exit(tmp_path, ready, approval, override_python):
    tools = _checkout(tmp_path, approval, override_python)

    if ready:
        for directory in ("input", "output", "data/voices", "dictionaries", "server"):
            (tmp_path / directory).mkdir(parents=True)
        for filename in ("unidic-3.10.zip", "jmdict_english.zip"):
            (tmp_path / "dictionaries" / filename).write_bytes(b"PK")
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

    python_override = f"PYTHON={tools / 'python3.13'}"
    extra = [python_override] if override_python else []
    result = _run_doctor(tmp_path, tools, approval, extra)
    expected_status = "[OK]" if ready else "[FAIL]"
    assert result.returncode == (0 if ready else 2)
    assert f"{expected_status} Server venv" in result.stdout
    assert f"{expected_status} Client dependencies" in result.stdout
    assert "[WARN] MongoDB" in result.stdout
    assert "[WARN] .env" in result.stdout
    assert "[OK] API port (:8000) is free" in result.stdout
    assert "[OK] Vite port (:5173) is free" in result.stdout
    if approval == "false":
        assert "[WARN] direnv (optional) has not approved .envrc" in result.stdout
    else:
        assert "[OK] direnv hook and .envrc" in result.stdout
    if override_python:
        assert "[OK] Python 3.13" in result.stdout
        for target in ("server/prepare", "server/setup", "sidecar/setup"):
            assert f"Run make {target} {python_override}." in result.stdout
        for target in ("sidecar/run", "tts-sidecar/run", "doctor"):
            assert f"make {target} {python_override}." in result.stdout
        assert f"make dev {python_override} for the stack." in result.stdout
    else:
        assert "[SKIP] Apple Silicon" in result.stdout
        assert "PYTHON=" not in result.stdout
    assert "Next:" in result.stdout
    assert "\x1b" not in result.stdout
    assert (tmp_path / ".direnv").exists() is ready
    assert not (tmp_path / ".env").exists()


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
    tools = _checkout(tmp_path)
    voices = tmp_path / "data/voices"
    voices.mkdir(parents=True)
    dataset = tmp_path / "my_dataset/train.jsonl"
    if legacy:
        dataset.parent.mkdir()
        dataset.write_text("{}\n")
    if manifest:
        (voices / "voices.json").write_text("[]\n")
        offset = 60 if manifest == "newer" else -60
        stamp = dataset.stat().st_mtime + offset
        os.utime(voices / "voices.json", (stamp, stamp))

    result = _run_doctor(tmp_path, tools)

    assert "[OK] Voice profiles in data/voices are writable" in result.stdout
    if expected is None:
        assert "Legacy" not in result.stdout
    else:
        line = "Legacy my_dataset/train.jsonl is imported into data/voices"
        assert f"{expected} {line}" in result.stdout
        warned = expected.startswith("[WARN]")
        assert ("Run make voices/import" in result.stdout) is warned
    assert dataset.exists() is legacy


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write any file")
def test_doctor_warns_when_voice_profiles_are_not_writable(tmp_path):
    tools = _checkout(tmp_path)
    mood = tmp_path / "data/voices/profile/mood"
    mood.mkdir(parents=True)
    mood.chmod(0o555)
    try:
        result = _run_doctor(tmp_path, tools)
    finally:
        mood.chmod(0o755)

    assert "[WARN] Voice profiles in data/voices are writable" in result.stdout
    assert f"sudo chown -R {os.getuid()}:{os.getgid()} data/voices" in result.stdout
