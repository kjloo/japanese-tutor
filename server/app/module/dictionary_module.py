import json
import os

from app.module import repository_module
from app.module.logging_module import logger
from app.module.paths_module import IGNORE_LIST_FILE, LEGACY_IGNORE_LIST_FILE

ignore_list_file: str = str(IGNORE_LIST_FILE)
legacy_ignore_list_file: str = str(LEGACY_IGNORE_LIST_FILE)


def _read_ignore_list_file(path: str) -> set[str]:
    if not os.path.isfile(path):
        return set()
    with open(path, "r", encoding="utf-8") as f:
        return set(json.load(f))


def _load_ignore_list() -> set[str]:
    """
    Load the ignore list from MongoDB, or seed it from the ignore list file
    when MongoDB has no WordList document yet.
    """
    db_available = False
    try:
        db_words = repository_module.word_repository.get_words_if_initialized()
        db_available = True
        if db_words is not None:
            return set(db_words)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Ignore list unavailable from MongoDB: {e}")

    source_path: str | None = None
    words: set[str] = set()
    if os.path.isfile(ignore_list_file):
        source_path = ignore_list_file
        words = _read_ignore_list_file(ignore_list_file)
    elif legacy_ignore_list_file != ignore_list_file and os.path.isfile(
        legacy_ignore_list_file
    ):
        source_path = legacy_ignore_list_file
        words = _read_ignore_list_file(legacy_ignore_list_file)
        if words:
            logger.info(
                f"Loaded ignore list from legacy path {legacy_ignore_list_file}"
            )

    if words and db_available:
        try:
            repository_module.word_repository.add_words(list(words))
            logger.info(
                f"Loaded {len(words)} ignore list words from {source_path} into MongoDB"
            )
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Failed to persist ignore list to MongoDB: {e}")

    return words


ignore_list: set[str] = _load_ignore_list()
