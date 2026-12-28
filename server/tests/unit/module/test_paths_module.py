from pathlib import Path

from app.module import paths_module


def test_data_paths_use_one_checkout_root():
    repo_root = Path(__file__).resolve().parents[4]

    assert paths_module.DATA_ROOT == repo_root
    assert paths_module.INPUT_DIR == repo_root / "server" / "input"
    assert paths_module.OUTPUT_DIR == repo_root / "server" / "output"
    assert paths_module.MINING_OUTPUT_DIR == repo_root / "server" / "output" / "mine"
    assert paths_module.TTS_OUTPUT_DIR == repo_root / "server" / "output" / "tts"
    assert paths_module.DICTIONARIES_DIR == repo_root / "dictionaries"
    assert paths_module.IGNORE_LIST_FILE == repo_root / "server" / ".ignorelist.json"
    assert paths_module.LEGACY_IGNORE_LIST_FILE == repo_root / ".ignorelist.json"


def test_mining_output_is_the_mine_subdirectory():
    from app.module import file_module

    assert file_module.output_dir == str(paths_module.MINING_OUTPUT_DIR)


def test_tts_output_is_the_tts_subdirectory():
    from app.service.speech import tts_service

    assert tts_service.OUTPUT_DIR == paths_module.TTS_OUTPUT_DIR
