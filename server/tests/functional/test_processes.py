import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _write_executable(path: Path, body: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


def _checkout(tmp_path, ps_body, docker_body):
    script = tmp_path / "scripts" / "processes.sh"
    script.parent.mkdir()
    shutil.copyfile(ROOT / "scripts" / "processes.sh", script)
    tools = tmp_path / "bin"
    _write_executable(tools / "ps", ps_body)
    _write_executable(tools / "docker", docker_body)
    _write_executable(
        tools / "lsof",
        f'if [ "$3" = 124 ]; then printf "n%s\\n" "{tmp_path.resolve()}/client"; fi',
    )
    return script, tools


def _run(script, tools, action, extra_env=None):
    return subprocess.run(
        ["bash", str(script), action],
        cwd=script.parents[1],
        env={
            **os.environ,
            **(extra_env or {}),
            "PATH": f"{tools}:{os.environ['PATH']}",
        },
        capture_output=True,
        text=True,
        check=False,
    )


def test_processes_lists_project_processes_and_compose_containers(tmp_path):
    root = tmp_path.resolve()
    ps_body = f"""cat <<'EOF'
  123 python {root}/.direnv/python-3.13/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
  124 node ./node_modules/.bin/vite --port 5173
  125 python {root}/.direnv/mlx/bin/mlx_lm.server --host 127.0.0.1
  126 python {root}/.direnv/mlx/bin/mlx_audio.server --host 127.0.0.1 --port 8081
  998 ffmpeg -i /media/japanese-tutor-episode.mp4 /tmp/out.mp3
  999 python /opt/other/.direnv/mlx/bin/mlx_audio.server --port 8081
EOF"""
    docker_body = f"""if [ "$1" = ps ]; then
  printf 'abc123|japanese-tutor-mongodb-1|mongo:8.0.8|Up 1 hour|127.0.0.1:27017->27017/tcp\\n'
elif [ "$1" = inspect ]; then
  printf 'japanese-tutor|mongodb|{root}\\n'
fi"""
    script, tools = _checkout(tmp_path, ps_body, docker_body)

    result = _run(script, tools, "list")

    assert result.returncode == 0, result.stderr
    assert "API server" in result.stdout
    assert "PID 123" in result.stdout
    assert ":8000" in result.stdout
    assert "Vite dev server" in result.stdout
    assert "PID 124" in result.stdout
    assert f"checkout: {root}\n" in result.stdout
    assert "MLX chat sidecar" in result.stdout
    assert "MLX audio sidecar" in result.stdout
    assert "MongoDB" in result.stdout
    assert "japanese-tutor-mongodb-1" in result.stdout
    assert "27017" in result.stdout
    assert "PID 998" not in result.stdout
    assert "PID 999" not in result.stdout


def test_processes_stop_stops_only_project_processes_and_containers(tmp_path):
    root = tmp_path.resolve()
    ps_body = f"""cat <<'EOF'
  123 python {root}/.direnv/python-3.13/bin/uvicorn app.main:app --port 8000
  126 python {root}/.direnv/mlx/bin/mlx_audio.server --port 8081
  998 ffmpeg -i /media/japanese-tutor-episode.mp4 /tmp/out.mp3
  999 python /opt/other/.direnv/mlx/bin/mlx_audio.server --port 8081
EOF"""
    docker_log = tmp_path / "docker-stop.log"
    docker_body = f"""if [ "$1" = ps ]; then
  printf 'abc123|japanese-tutor-mongodb-1|mongo:8.0.8|Up 1 hour|127.0.0.1:27017->27017/tcp\\n'
elif [ "$1" = inspect ]; then
  printf 'japanese-tutor|mongodb|{root}\\n'
elif [ "$1" = stop ]; then
  printf '%s\\n' "$*" >> {docker_log}
fi"""
    kill_log = tmp_path / "kill.log"
    kill_command = tmp_path / "bin/log-kill"
    script, tools = _checkout(tmp_path, ps_body, docker_body)
    _write_executable(kill_command, f"printf '%s\\n' \"$*\" >> {kill_log}")

    result = _run(
        script,
        tools,
        "stop",
        {"PROCESS_KILL_CMD": str(kill_command)},
    )

    assert result.returncode == 0, result.stderr
    killed = kill_log.read_text()
    assert "123" in killed
    assert "126" in killed
    assert "998" not in killed
    assert "999" not in killed
    assert "abc123" in docker_log.read_text()
    assert "Stopped" in result.stdout
