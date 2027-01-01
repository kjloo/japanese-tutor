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
        for directory in ("server/input", "server/output", "data/voices"):
            (tmp_path / directory).mkdir(parents=True)
        (tmp_path / "server/.ignorelist.json").write_text("[]")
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
        for missing_path in (
            "server/input/",
            "server/output/",
            "data/voices/",
            "server/.ignorelist.json",
        ):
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
    summary = result.stdout[result.stdout.index("Summary") :]
    mining = "Word-frequency mining"
    local_ready = bool(ready and core_ready)
    assert summary.count(f"[OK] {mining}: ready") == core_ready + local_ready
    assert summary.count(f"[FAIL] {mining}: blocked") == 2 - core_ready - local_ready
    assert "make _" not in result.stdout
    assert "make server/prepare" not in result.stdout
    assert "\x1b" not in result.stdout
    assert (tmp_path / ".direnv").exists() is ready
    assert env_file.exists() is (key is not None)


def _voice_doctor(tmp_path, setup, tool_bodies=None, extra_env=None):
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
        **(tool_bodies or {}),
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
            **{
                key: value
                for key, value in os.environ.items()
                if not key.startswith(("LLM_", "OPENROUTER_", "DOCKER_"))
                and not key.endswith("_SERVER_URL")
            },
            "PATH": f"{tools}:{os.environ['PATH']}",
            "PYTHON": "python3.13",
            "NO_COLOR": "1",
            **(extra_env or {}),
        },
        capture_output=True,
        text=True,
        check=False,
    ).stdout


def test_doctor_ignores_legacy_voice_dataset(tmp_path):
    dataset = tmp_path / "my_dataset/train.jsonl"

    def setup(voices):
        dataset.parent.mkdir()
        dataset.write_text("{}\n")

    output = _voice_doctor(tmp_path, setup)

    tts = output[output.index("TTS voice cloning") : output.index("Developer")]
    assert "[OK] Voice profiles in data/voices are writable" in tts
    assert "Legacy" not in output
    assert "voices/import" not in output
    assert dataset.read_text() == "{}\n"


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


def _ready_doctor(tmp_path, *, platform="Linux", listening=(), env_file=None):
    def setup(voices):
        (tmp_path / "dictionaries").mkdir()
        for filename in ("unidic-3.10.zip", "jmdict_english.zip"):
            (tmp_path / "dictionaries" / filename).write_bytes(b"PK")
        for directory in ("server/input", "server/output"):
            (tmp_path / directory).mkdir(parents=True)
        (tmp_path / "server/.ignorelist.json").write_text("[]")
        venv = tmp_path / ".direnv/python-3.13"
        for directory, names in (
            (venv / "bin", ("pip", "python", "uvicorn", "pytest", "ruff", "black")),
            (
                tmp_path / "client/node_modules/.bin",
                ("vite", "vitest", "eslint", "prettier"),
            ),
        ):
            directory.mkdir(parents=True)
            for name in names:
                binary = directory / name
                binary.write_text(f"#!{venv}/bin/python\n")
                binary.chmod(0o755)
            (directory.parent / ".setup-stamp").touch()
        if env_file is not None:
            (tmp_path / ".env").write_text(env_file)

    ports = "".join(f'*":{port} "*|*":{port}") echo LISTEN ;; ' for port in listening)
    return _voice_doctor(
        tmp_path,
        setup,
        tool_bodies={
            "uname": f'if [ "$1" = -s ]; then echo {platform}; else echo arm64; fi',
            "ss": f'case "$*" in {ports}esac',
            "node": "echo true",
            "npm": "exit 0",
            "ffmpeg": "exit 0",
        },
    )


def _docker_summary(tmp_path, **kwargs):
    output = _ready_doctor(tmp_path, **kwargs)
    summary = output[output.index("Summary") :]
    return summary[
        summary.index("Docker mode: ready") : summary.index("Local dev mode:")
    ]


@pytest.mark.parametrize("platform", ["Linux", "Darwin"])
def test_doctor_guidance_when_both_modes_have_configured_sidecars(tmp_path, platform):
    output = _ready_doctor(
        tmp_path,
        platform=platform,
        env_file=(
            "LLM_PROVIDER=mlx\nLLM_SERVER_URL=http://models.test:8080/v1\n"
            "TTS_SERVER_URL=http://models.test:8081/v1\n"
            "DOCKER_LLM_SERVER_URL=http://models.test:8080/v1\n"
            "DOCKER_TTS_SERVER_URL=http://models.test:8081/v1\n"
        ),
    )
    details, summary = output.split("Summary", 1)
    for text in (
        "MLX audio is not available in this shell",
        "MLX chat is not available on this platform",
        "not listening on :8080",
        "not listening on :8081",
        "run make sidecar/run",
        "run make tts-sidecar/run",
    ):
        assert text not in details
    docker, local = summary.split("Local dev mode:", 1)
    for prefix, section in (("DOCKER_", docker), ("", local)):
        for feature, variable in (
            ("MLX chat", "LLM_SERVER_URL"),
            ("TTS voice generation and cloning", "TTS_SERVER_URL"),
        ):
            assert (
                f"[WARN] {feature}: not checked; {prefix}{variable} "
                "points to a configured server"
            ) in section


@pytest.mark.parametrize("prefix", ["", "DOCKER_"])
def test_doctor_keeps_default_sidecar_guidance_for_the_other_mode(tmp_path, prefix):
    output = _ready_doctor(
        tmp_path,
        platform="Darwin",
        env_file=(
            f"LLM_PROVIDER=mlx\n{prefix}LLM_SERVER_URL=http://models.test:8080/v1\n"
            f"{prefix}TTS_SERVER_URL=http://models.test:8081/v1\n"
        ),
    )
    details, summary = output.split("Summary", 1)
    mode = "Docker" if prefix else "local API"
    assert (
        f"MLX chat: configured endpoint for {mode} ({prefix}LLM_SERVER_URL)" in details
    )
    assert (
        f"MLX audio: configured endpoint for {mode} ({prefix}TTS_SERVER_URL)" in details
    )
    assert "MLX venv is current with requirements-mlx.txt" in details
    docker, local = summary.split("Local dev mode:", 1)
    configured, default = (docker, local) if prefix else (local, docker)
    for label, feature, port, target, variable in (
        ("MLX chat", "MLX chat", 8080, "sidecar/run", "LLM_SERVER_URL"),
        (
            "MLX audio",
            "TTS voice generation and cloning",
            8081,
            "tts-sidecar/run",
            "TTS_SERVER_URL",
        ),
    ):
        assert f"{label}: not listening on :{port}" in details
        assert f"Run `make {target}`" in details
        assert (
            f"{feature}: not checked; {prefix}{variable} points to a configured server"
            in configured
        )
        assert f"{feature}: run make sidecar/setup, then make {target}" in default


def test_doctor_probes_default_sidecar_urls(tmp_path):
    output = _ready_doctor(
        tmp_path,
        platform="Darwin",
        listening=(8080, 8081),
        env_file=(
            "LLM_PROVIDER=mlx\nLLM_SERVER_URL=http://localhost:8080/v1\n"
            "DOCKER_TTS_SERVER_URL=http://host.docker.internal:8081/v1\n"
        ),
    )
    docker, local = output.split("Summary", 1)[1].split("Local dev mode:", 1)
    assert "[OK] MLX chat: listening on :8080" in local
    assert "[OK] TTS voice generation and cloning: listening on :8081" in docker


@pytest.mark.parametrize(
    ("provider", "expected"),
    [
        (
            "none",
            [
                "[SKIP] OpenRouter chat: available; set LLM_PROVIDER=openrouter",
                "[SKIP] Ollama chat: available; set LLM_PROVIDER=ollama",
                "[SKIP] TTS voice generation and cloning: available; set LLM_PROVIDER",
            ],
        ),
        (
            "Ollama",
            [
                "[OK] Ollama chat: listening on :11434",
                "[SKIP] OpenRouter chat: available; set LLM_PROVIDER=openrouter",
                "[OK] TTS voice generation and cloning: listening on :8081",
            ],
        ),
        (
            "openrouter",
            [
                "[OK] OpenRouter chat: API key is set",
                "[SKIP] Ollama chat: available; set LLM_PROVIDER=ollama",
            ],
        ),
    ],
)
def test_doctor_summary_follows_selected_provider(tmp_path, provider, expected):
    summary = _docker_summary(
        tmp_path,
        platform="Darwin",
        listening=(8081, 8765, 11434),
        env_file=f"LLM_PROVIDER={provider}\nOPENROUTER_API_KEY=test-only",
    )

    for line in [*expected, "[OK] Anki cards: listening on :8765"]:
        assert line in summary
    assert "[WARN] MLX chat: run make sidecar/setup, then make sidecar/run" in summary


@pytest.mark.parametrize(
    ("env_file", "expected"),
    [
        (None, "[WARN] Anki cards: listening on :8765, but container access"),
        (
            "DOCKER_TTS_SERVER_URL=http://voices.test/v1\n",
            (
                "[WARN] TTS voice generation and cloning: not checked; "
                "DOCKER_TTS_SERVER_URL points to a configured server"
            ),
        ),
        (
            "LLM_PROVIDER=openrouter\n",
            (
                "[FAIL] Word-frequency mining: the API will not start until "
                "OPENROUTER_API_KEY"
            ),
        ),
        (
            "LLM_PROVIDER=typo\n",
            "[FAIL] Word-frequency mining: the API will not start; LLM_PROVIDER",
        ),
    ],
)
def test_doctor_summary_does_not_overstate_docker_readiness(
    tmp_path, env_file, expected
):
    summary = _docker_summary(tmp_path, listening=(8765,), env_file=env_file)

    assert expected in summary
