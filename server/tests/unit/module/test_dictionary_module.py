import json
from unittest.mock import Mock

from app.module import dictionary_module


def test_load_ignore_list_returns_db_words_without_reading_files(monkeypatch, tmp_path):
    canonical = tmp_path / "server" / ".ignorelist.json"
    canonical.parent.mkdir(parents=True)
    canonical.write_text(json.dumps(["犬"]), encoding="utf-8")

    repo = Mock()
    repo.get_words_if_initialized.return_value = ["猫"]
    monkeypatch.setattr(dictionary_module, "word_repository", repo)
    monkeypatch.setattr(dictionary_module, "ignore_list_file", str(canonical))
    monkeypatch.setattr(
        dictionary_module,
        "legacy_ignore_list_file",
        str(tmp_path / ".ignorelist.json"),
    )

    assert dictionary_module._load_ignore_list() == {"猫"}
    repo.add_words.assert_not_called()


def test_load_ignore_list_respects_deliberately_cleared_db_without_reimporting(
    monkeypatch, tmp_path
):
    canonical = tmp_path / "server" / ".ignorelist.json"
    canonical.parent.mkdir(parents=True)
    canonical.write_text(json.dumps(["猫"]), encoding="utf-8")

    legacy = tmp_path / ".ignorelist.json"
    legacy.write_text(json.dumps(["犬"]), encoding="utf-8")

    repo = Mock()
    repo.get_words_if_initialized.return_value = []
    monkeypatch.setattr(dictionary_module, "word_repository", repo)
    monkeypatch.setattr(dictionary_module, "ignore_list_file", str(canonical))
    monkeypatch.setattr(dictionary_module, "legacy_ignore_list_file", str(legacy))

    assert dictionary_module._load_ignore_list() == set()
    repo.add_words.assert_not_called()


def test_load_ignore_list_reads_canonical_file_and_seeds_uninitialized_db(
    monkeypatch, tmp_path
):
    canonical = tmp_path / "server" / ".ignorelist.json"
    canonical.parent.mkdir(parents=True)
    canonical.write_text(json.dumps(["猫", "犬"]), encoding="utf-8")

    repo = Mock()
    repo.get_words_if_initialized.return_value = None
    monkeypatch.setattr(dictionary_module, "word_repository", repo)
    monkeypatch.setattr(dictionary_module, "ignore_list_file", str(canonical))
    monkeypatch.setattr(
        dictionary_module,
        "legacy_ignore_list_file",
        str(tmp_path / ".ignorelist.json"),
    )

    loaded = dictionary_module._load_ignore_list()

    assert loaded == {"猫", "犬"}
    repo.add_words.assert_called_once()
    assert set(repo.add_words.call_args.args[0]) == {"猫", "犬"}


def test_load_ignore_list_falls_back_to_legacy_only_when_canonical_missing(
    monkeypatch, tmp_path
):
    canonical = tmp_path / "server" / ".ignorelist.json"
    legacy = tmp_path / ".ignorelist.json"
    legacy.write_text(json.dumps(["鳥"]), encoding="utf-8")

    repo = Mock()
    repo.get_words_if_initialized.return_value = None
    monkeypatch.setattr(dictionary_module, "word_repository", repo)
    monkeypatch.setattr(dictionary_module, "ignore_list_file", str(canonical))
    monkeypatch.setattr(dictionary_module, "legacy_ignore_list_file", str(legacy))

    loaded = dictionary_module._load_ignore_list()

    assert loaded == {"鳥"}
    repo.add_words.assert_called_once()
    assert set(repo.add_words.call_args.args[0]) == {"鳥"}


def test_load_ignore_list_respects_empty_canonical_over_legacy(monkeypatch, tmp_path):
    canonical = tmp_path / "server" / ".ignorelist.json"
    canonical.parent.mkdir(parents=True)
    canonical.write_text("[]\n", encoding="utf-8")

    legacy = tmp_path / ".ignorelist.json"
    legacy.write_text(json.dumps(["鳥"]), encoding="utf-8")

    repo = Mock()
    repo.get_words_if_initialized.return_value = None
    monkeypatch.setattr(dictionary_module, "word_repository", repo)
    monkeypatch.setattr(dictionary_module, "ignore_list_file", str(canonical))
    monkeypatch.setattr(dictionary_module, "legacy_ignore_list_file", str(legacy))

    assert dictionary_module._load_ignore_list() == set()
    repo.add_words.assert_not_called()


def test_load_ignore_list_prefers_canonical_over_legacy(monkeypatch, tmp_path):
    canonical = tmp_path / "server" / ".ignorelist.json"
    canonical.parent.mkdir(parents=True)
    canonical.write_text(json.dumps(["猫"]), encoding="utf-8")

    legacy = tmp_path / ".ignorelist.json"
    legacy.write_text(json.dumps(["犬"]), encoding="utf-8")

    repo = Mock()
    repo.get_words_if_initialized.return_value = None
    monkeypatch.setattr(dictionary_module, "word_repository", repo)
    monkeypatch.setattr(dictionary_module, "ignore_list_file", str(canonical))
    monkeypatch.setattr(dictionary_module, "legacy_ignore_list_file", str(legacy))

    loaded = dictionary_module._load_ignore_list()

    assert loaded == {"猫"}
    repo.add_words.assert_called_once()
    assert set(repo.add_words.call_args.args[0]) == {"猫"}


def test_load_ignore_list_reads_file_without_writing_when_db_unavailable(
    monkeypatch, tmp_path
):
    canonical = tmp_path / "server" / ".ignorelist.json"
    canonical.parent.mkdir(parents=True)
    canonical.write_text(json.dumps(["魚"]), encoding="utf-8")

    repo = Mock()
    repo.get_words_if_initialized.side_effect = RuntimeError("db unavailable")
    monkeypatch.setattr(dictionary_module, "word_repository", repo)
    monkeypatch.setattr(dictionary_module, "ignore_list_file", str(canonical))
    monkeypatch.setattr(
        dictionary_module,
        "legacy_ignore_list_file",
        str(tmp_path / ".ignorelist.json"),
    )

    assert dictionary_module._load_ignore_list() == {"魚"}
    repo.add_words.assert_not_called()
