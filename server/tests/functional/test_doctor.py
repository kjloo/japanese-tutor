import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("ready", [False, True])
def test_doctor_status_and_exit(tmp_path, ready):
    for filename in ("Makefile", "scripts/doctor.sh"):
        destination = tmp_path / filename
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / filename, destination)

    tools = tmp_path / "bin"
    tools.mkdir()
    for name, body in {
        "git": "exit 0",
        "direnv": "printf 'Found RC allowed false\\n'",
        "python3.13": "exit 0",
        "node": "echo true",
        "npm": "exit 0",
        "ffmpeg": "exit 0",
        "ss": "exit 0",
        "uname": "echo Linux",
        "docker": 'if [ "$2" = version ]; then echo 2.24.0; fi',
    }.items():
        path = tools / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    if ready:
        for directory in ("input", "output", "my_dataset", "dictionaries", "server"):
            (tmp_path / directory).mkdir()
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

    result = subprocess.run(
        ["make", "doctor"],
        cwd=tmp_path,
        env={
            **os.environ,
            "PATH": f"{tools}:{os.environ['PATH']}",
            "NO_COLOR": "1",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    expected_status = "[OK]" if ready else "[FAIL]"
    assert result.returncode == (0 if ready else 2)
    assert f"{expected_status} Server venv" in result.stdout
    assert f"{expected_status} Client dependencies" in result.stdout
    assert "[WARN] MongoDB" in result.stdout
    assert "[WARN] .env" in result.stdout
    assert "[OK] API port (:8000) is free" in result.stdout
    assert "[OK] Vite port (:5173) is free" in result.stdout
    assert "[SKIP] Apple Silicon" in result.stdout
    assert "Next:" in result.stdout
    assert "\x1b" not in result.stdout
    assert (tmp_path / ".direnv").exists() is ready
    assert not (tmp_path / ".env").exists()
