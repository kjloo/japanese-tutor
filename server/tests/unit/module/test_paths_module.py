from pathlib import Path

from app.module import paths_module


def test_data_paths_use_one_checkout_root():
    repo_root = Path(__file__).resolve().parents[4]

    assert paths_module.DATA_ROOT == repo_root
    assert paths_module.INPUT_DIR == repo_root / "input"
    assert paths_module.OUTPUT_DIR == repo_root / "output"
    assert paths_module.DICTIONARIES_DIR == repo_root / "dictionaries"
    assert paths_module.IGNORE_LIST_FILE == repo_root / ".ignorelist.json"


def test_mining_and_tts_share_the_output_directory():
    from app.module import app_module, file_module
    from app.service.speech import tts_service

    assert file_module.output_dir == str(paths_module.OUTPUT_DIR)
    assert tts_service.OUTPUT_DIR == paths_module.OUTPUT_DIR
    assert app_module.OUTPUT_DIR == paths_module.OUTPUT_DIR
