import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


def _executable(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(0o755)


@pytest.fixture
def checkout(tmp_path):
    shutil.copy(ROOT / "Makefile", tmp_path)
    return tmp_path


@pytest.mark.parametrize("ready", [False, True])
def test_dependency_previews(checkout, ready):
    if ready:
        for venv, executables in (
            ("python-3.13", ("python", "uvicorn", "pytest", "ruff", "black")),
            ("mlx", ("python", "mlx_lm.server", "mlx_audio.server")),
        ):
            directory = checkout / ".direnv" / venv
            _executable(directory / "bin/pip", f"#!{directory}/bin/python\n")
            for executable in executables:
                _executable(directory / "bin" / executable, "#!/bin/sh\n")
            (directory / ".setup-stamp").touch()
        modules = checkout / "client/node_modules"
        for executable in ("vite", "vitest", "eslint", "prettier"):
            _executable(modules / ".bin" / executable, "#!/bin/sh\n")
        (modules / ".setup-stamp").touch()

    preview = subprocess.check_output(
        ["make", "-n", "setup", "sidecar/ensure"], cwd=checkout, text=True
    )
    assert ('pip" install -r requirements.txt' in preview) is not ready
    assert ('pip" install -r requirements-mlx.txt' in preview) is not ready
    assert ("npm ci" in preview) is not ready
    assert not (checkout / "input").exists()
    assert (checkout / ".direnv").exists() is ready
    assert (checkout / "client/node_modules").exists() is ready
