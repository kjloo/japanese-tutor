import json
import os
import shlex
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


def test_help_lists_only_public_commands(checkout):
    output = subprocess.check_output(["make", "help"], cwd=checkout, text=True)
    commands = {
        line.strip().split("  ", 1)[0]
        for line in output.splitlines()
        if line.startswith("  ") and "  " in line.strip()
    }
    assert commands == {
        "help",
        "setup",
        "doctor",
        "dev",
        "run",
        "stop",
        "processes",
        "processes/stop",
        "infra/up",
        "docker/build",
        "docker/run",
        "docker/logs",
        "docker/stop",
        "server/setup",
        "server/run",
        "server/test",
        "server/test/unit",
        "server/test/functional",
        "server/test/integration",
        "server/lint",
        "server/format",
        "server/clean",
        "client/setup",
        "client/run",
        "client/test",
        "client/lint",
        "client/format",
        "client/clean",
        "sidecar/setup",
        "sidecar/run",
        "sidecars/run",
        "tts-sidecar/run",
        "voices/migrate",
        "hooks/install",
        "quality",
        "format",
        "clean",
    }


def test_sidecars_run_starts_both_mlx_sidecars(checkout):
    preview = subprocess.check_output(
        ["make", "-n", "sidecars/run"], cwd=checkout, text=True
    )

    assert "mlx_lm.server" in preview
    assert "mlx_audio.server" in preview
    assert "-j2 sidecar/run tts-sidecar/run" in preview


@pytest.mark.parametrize(
    ("dotenv_root", "make_root", "expected"),
    [
        (None, None, "default"),
        ("", None, "default"),
        ("/srv/voices", None, "/srv/voices"),
        ("/srv/voices", "/other/voices", "/other/voices"),
    ],
)
def test_docker_reference_root_precedence(checkout, dotenv_root, make_root, expected):
    docker = shutil.which("docker")
    if (
        not docker
        or subprocess.run(
            [docker, "compose", "version"], capture_output=True, check=False
        ).returncode
    ):
        pytest.skip("Docker Compose CLI is not available")

    shutil.copy(ROOT / "docker-compose.yml", checkout)
    if dotenv_root is not None:
        (checkout / ".env").write_text(f"DOCKER_TTS_REFERENCE_ROOT={dotenv_root}\n")
    script = checkout / "bin/docker"
    _executable(
        script, f"#!/bin/sh\nexec {shlex.quote(docker)} compose config --format json\n"
    )
    env = os.environ.copy()
    env.pop("DOCKER_TTS_REFERENCE_ROOT", None)
    env["PATH"] = f"{script.parent}:{env['PATH']}"
    args = ["make", "-s", "docker/build"]
    if make_root is not None:
        args.append(f"DOCKER_TTS_REFERENCE_ROOT={make_root}")
    config = json.loads(subprocess.check_output(args, cwd=checkout, env=env, text=True))

    if expected == "default":
        expected = str(checkout / "data/voices")
    assert config["services"]["japanese-freq"]["environment"]["TTS_REFERENCE_ROOT"] == (
        expected
    )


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
        ["make", "-n", "setup", "_sidecar/ensure"], cwd=checkout, text=True
    )
    assert ('pip" install -r requirements.txt' in preview) is not ready
    assert ('pip" install -r requirements-mlx.txt' in preview) is not ready
    assert ("npm ci" in preview) is not ready
    assert not (checkout / "server/input").exists()
    assert (checkout / ".direnv").exists() is ready
    assert (checkout / "client/node_modules").exists() is ready
