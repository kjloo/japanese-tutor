import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _copy_script(tmp_path):
    destination = tmp_path / "scripts" / "consolidate_data.sh"
    destination.parent.mkdir()
    shutil.copyfile(ROOT / "scripts" / "consolidate_data.sh", destination)
    return destination


def _run_consolidation(tmp_path):
    script = _copy_script(tmp_path)
    return subprocess.run(
        ["bash", str(script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )


def test_removes_legacy_compatibility_links_and_empty_server_directories(tmp_path):
    (tmp_path / "input").mkdir()
    (tmp_path / "output").mkdir()
    (tmp_path / "server").mkdir()
    (tmp_path / "server/input").symlink_to("../input")
    (tmp_path / "server/output").mkdir()

    result = _run_consolidation(tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "input").is_dir()
    assert (tmp_path / "output").is_dir()
    assert not (tmp_path / "server/input").exists()
    assert not (tmp_path / "server/input").is_symlink()
    assert not (tmp_path / "server/output").exists()


def test_merges_legacy_input_and_output_into_one_output_directory(tmp_path):
    legacy_media = tmp_path / "server/input/episode"
    legacy_media.mkdir(parents=True)
    (legacy_media / "episode.mp4").write_bytes(b"video")
    legacy_output = tmp_path / "server/output/show"
    legacy_output.mkdir(parents=True)
    (legacy_output / "show_sub.json").write_text("{}")
    (tmp_path / "server/output/Fiora_legacy_01.mp3").write_bytes(b"legacy tts")
    mining_output = tmp_path / "output/mine/episode"
    mining_output.mkdir(parents=True)
    (mining_output / "episode_sub.json").write_text("{}")
    tts_output = tmp_path / "output/tts"
    tts_output.mkdir()
    (tts_output / "Fiora_hello_01.mp3").write_bytes(b"tts")

    result = _run_consolidation(tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "input/episode/episode.mp4").read_bytes() == b"video"
    assert (tmp_path / "output/Fiora_hello_01.mp3").read_bytes() == b"tts"
    assert (tmp_path / "output/Fiora_legacy_01.mp3").read_bytes() == b"legacy tts"
    assert (tmp_path / "output/episode/episode_sub.json").exists()
    assert (tmp_path / "output/show/show_sub.json").exists()
    assert not (tmp_path / "output/mine").exists()
    assert not (tmp_path / "output/tts").exists()
    assert not (tmp_path / "server/input").exists()
    assert not (tmp_path / "server/output").exists()


def test_merges_a_real_legacy_dictionary_directory(tmp_path):
    extracted = tmp_path / "server/dictionaries/unidic"
    extracted.mkdir(parents=True)
    (extracted / "dicrc").write_text("legacy dictionary")
    (tmp_path / "dictionaries").mkdir()
    (tmp_path / "dictionaries/unidic-3.10.zip").write_bytes(b"PK")

    result = _run_consolidation(tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "dictionaries/unidic/dicrc").read_text() == "legacy dictionary"
    assert not (tmp_path / "server/dictionaries").exists()


def test_identical_legacy_dictionaries_are_duplicates_not_conflicts(tmp_path):
    for root in (tmp_path / "dictionaries", tmp_path / "server/dictionaries"):
        extracted = root / "unidic"
        extracted.mkdir(parents=True)
        (extracted / "dicrc").write_text("same dictionary")
        (root / "unidic-3.10.zip").write_bytes(b"same zip")

    result = _run_consolidation(tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "dictionaries/unidic/dicrc").read_text() == "same dictionary"
    assert (tmp_path / "dictionaries/unidic-3.10.zip").read_bytes() == b"same zip"
    assert not (tmp_path / "server/dictionaries").exists()


def test_removes_dangling_reverse_compatibility_links(tmp_path):
    (tmp_path / "input").symlink_to("server/input")
    (tmp_path / ".ignorelist.json").symlink_to("server/.ignorelist.json")

    result = _run_consolidation(tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "input").is_dir()
    assert not (tmp_path / "input").is_symlink()
    assert (tmp_path / ".ignorelist.json").is_file()
    assert not (tmp_path / ".ignorelist.json").is_symlink()


def test_conflicting_legacy_input_is_not_overwritten_or_deleted(tmp_path):
    root_source = tmp_path / "input/episode"
    legacy_source = tmp_path / "server/input/episode"
    root_source.mkdir(parents=True)
    legacy_source.mkdir(parents=True)
    (root_source / "episode.txt").write_text("root")
    (legacy_source / "episode.txt").write_text("legacy")

    result = _run_consolidation(tmp_path)

    assert result.returncode != 0
    assert "input/episode" in result.stderr
    assert "server/input/episode" in result.stderr
    assert (root_source / "episode.txt").read_text() == "root"
    assert (legacy_source / "episode.txt").read_text() == "legacy"


def test_fresh_setup_creates_only_the_shared_data_paths(tmp_path):
    result = _run_consolidation(tmp_path)

    assert result.returncode == 0, result.stderr
    created = {
        path.relative_to(tmp_path).as_posix()
        for path in tmp_path.rglob("*")
        if path.relative_to(tmp_path).parts[0] != "scripts"
    }
    assert created == {"input", "output", "data", "data/voices", ".ignorelist.json"}


def test_keeps_the_output_of_sources_named_like_the_old_subdirectories(tmp_path):
    for name in ("mine", "tts"):
        (tmp_path / "output" / name).mkdir(parents=True)
        (tmp_path / "output" / name / f"{name}_sub.json").write_text("{}")

    result = _run_consolidation(tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "output/mine/mine_sub.json").exists()
    assert (tmp_path / "output/tts/tts_sub.json").exists()


def test_flattening_does_not_overwrite_conflicting_output(tmp_path):
    flat = tmp_path / "output/clip_01.mp3"
    split = tmp_path / "output/tts/clip_01.mp3"
    split.parent.mkdir(parents=True)
    flat.write_bytes(b"new")
    split.write_bytes(b"old")

    result = _run_consolidation(tmp_path)

    assert result.returncode != 0
    assert "output/tts/clip_01.mp3" in result.stderr
    assert flat.read_bytes() == b"new"
    assert split.read_bytes() == b"old"
