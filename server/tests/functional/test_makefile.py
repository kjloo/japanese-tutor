import os
import shlex
import shutil
import subprocess
import sys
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
    helper = Path("server/app/module/config/native_mongo.py")
    (tmp_path / helper).parent.mkdir(parents=True)
    shutil.copy(ROOT / helper, tmp_path / helper)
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


@pytest.mark.parametrize("source", ["defaults", "dotenv", "overrides"])
def test_native_mongo_settings_for_probe_and_api(checkout, source):
    if source != "defaults":
        (checkout / ".env").write_text(
            "MONGO_HOST=localhost\nMONGO_PORT=27018\n"
            'MONGO_USER=developer\nMONGO_PASSWORD="local test password"\n'
        )
    venv = checkout / "test-venv"
    _executable(
        venv / "bin/python", f'#!/bin/sh\nexec {shlex.quote(sys.executable)} "$@"\n'
    )
    _executable(
        venv / "bin/uvicorn",
        '#!/bin/sh\nprintf "api:%s:%s:%s:%s\\n" '
        '"$MONGO_HOST" "$MONGO_PORT" "$MONGO_USER" "$MONGO_PASSWORD"\n',
    )
    _executable(
        venv / "bin/mongosh",
        '#!/bin/sh\nprintf "probe:%s:%s\\n" "$3" "$5" >&2\n',
    )
    env = {
        key: value for key, value in os.environ.items() if not key.startswith("MONGO_")
    }
    env["PATH"] = f"{venv / 'bin'}:{env['PATH']}"
    args = ["make", "-o", "server/ensure", f"VENV={venv}", "MONGO_MODE=native"]
    if source == "overrides":
        env["MONGO_HOST"] = "127.0.0.1"
        env["MONGO_PORT"] = "27019"
        args.extend(["MONGO_PORT=27020", "MONGO_USER="])
    result = subprocess.run(
        [*args, "infra/up", "server/serve"],
        cwd=checkout,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    expected_host, expected_port, expected_user, expected_password = {
        "defaults": ("127.0.0.1", "27017", "", ""),
        "dotenv": ("localhost", "27018", "developer", "local test password"),
        "overrides": ("127.0.0.1", "27020", "", "local test password"),
    }[source]
    assert f"probe:{expected_host}:{expected_port}" in result.stderr
    assert (
        f"api:{expected_host}:{expected_port}:{expected_user}:{expected_password}"
        in result.stdout
    )
