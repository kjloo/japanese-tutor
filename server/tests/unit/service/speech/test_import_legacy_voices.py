import os
from unittest.mock import patch

import pytest

from app.service.speech import import_legacy_voices

CONFIGURED = (
    "app.service.speech.voice_profile_repository.VoiceProfileRepository.configured"
)


@pytest.fixture
def repository(tmp_path):
    with patch(CONFIGURED) as configured:
        repository = configured.return_value
        repository.legacy_dataset = tmp_path / "my_dataset" / "train.jsonl"
        repository.root = tmp_path / "voices"
        yield repository


def test_missing_legacy_dataset_is_a_no_op(repository, caplog):
    assert import_legacy_voices.main([]) == 0
    repository.import_legacy.assert_not_called()
    assert "nothing to import" in caplog.text


def test_imports_legacy_dataset_and_reports_count(repository, caplog):
    repository.legacy_dataset.parent.mkdir()
    repository.legacy_dataset.write_text("{}\n")
    repository.import_legacy.return_value = 2

    assert import_legacy_voices.main([]) == 0
    repository.import_legacy.assert_called_once_with()
    assert "Imported 2 legacy voice mood(s)" in caplog.text


def test_unwritable_voice_directory_fails(repository, caplog):
    repository.legacy_dataset.parent.mkdir()
    repository.legacy_dataset.write_text("{}\n")
    repository.import_legacy.side_effect = PermissionError("denied")

    assert import_legacy_voices.main([]) == 1
    assert "Could not write voice profiles" in caplog.text


def test_env_file_is_loaded_before_config(repository, tmp_path, monkeypatch):
    monkeypatch.delenv("JT_IMPORT_TEST", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("JT_IMPORT_TEST=loaded\n")

    assert import_legacy_voices.main(["--env-file", str(env_file)]) == 0
    assert os.environ.pop("JT_IMPORT_TEST") == "loaded"
