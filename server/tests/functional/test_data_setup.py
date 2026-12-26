import shutil
import subprocess
from pathlib import Path

import yaml

from app.module import paths_module

ROOT = Path(__file__).resolve().parents[3]


def _run_setup(tmp_path):
    script = tmp_path / "scripts" / "setup_data.sh"
    script.parent.mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "scripts" / "setup_data.sh", script)
    return subprocess.run(
        ["bash", str(script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )


def _snapshot(tmp_path):
    return {
        path.relative_to(tmp_path).as_posix(): (
            path.read_bytes() if path.is_file() else None
        )
        for path in tmp_path.rglob("*")
        if path.relative_to(tmp_path).parts[0] != "scripts"
    }


def test_fresh_setup_creates_only_the_shared_data_paths(tmp_path):
    result = _run_setup(tmp_path)

    assert result.returncode == 0, result.stderr
    assert _snapshot(tmp_path) == {
        "server": None,
        "server/input": None,
        "server/output": None,
        "data": None,
        "data/voices": None,
        ".ignorelist.json": b"[]\n",
    }


def test_repeated_setup_leaves_existing_files_where_they_are(tmp_path):
    files = {
        "server/input/article/article.txt": b"current input",
        "input/article/article.txt": b"old input",
        "server/output/mine/mine/mine_sub.json": b"{}",
        "server/output/mine/tts/tts_0.mp3": b"partial export without json",
        "server/output/tts/Design_01.mp3": b"speech",
        "server/output/show/show_sub.json": b"old flat layout",
        "output/mine/show/show_sub.json": b"old root layout",
        "output/tts/Design_01.mp3": b"old speech",
        "server/.ignorelist.json": b'["old"]',
        "data/voices/voices.json": b"{}",
        ".ignorelist.json": b'["known"]',
    }
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    before = _snapshot(tmp_path)

    for _ in range(2):
        result = _run_setup(tmp_path)

        assert result.returncode == 0, result.stderr
        assert _snapshot(tmp_path) == before


def test_compose_mounts_the_app_data_directories():
    app = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"][
        "japanese-freq"
    ]
    data_root = Path(app["environment"]["APP_DATA_ROOT"])
    mounts = {mount["target"]: mount["source"] for mount in app["volumes"]}

    for directory in (paths_module.INPUT_DIR, paths_module.OUTPUT_DIR):
        relative = directory.relative_to(paths_module.DATA_ROOT)
        assert mounts[str(data_root / relative)] == f"./{relative}"
