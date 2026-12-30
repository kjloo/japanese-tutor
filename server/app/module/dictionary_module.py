import json
import os
import zipfile

import fugashi

from app.model.dictionary import Dictionary
from app.module import repository_module
from app.module.logging_module import logger
from app.module.paths_module import (
    DICTIONARIES_DIR,
    IGNORE_LIST_FILE,
    JMDICT_ZIP,
    LEGACY_IGNORE_LIST_FILE,
    UNIDIC_DIR,
    UNIDIC_ZIP,
)


def _check_and_create_directory() -> str:
    """
    Check if the directory exists, and create it if it does not.
    """
    if not UNIDIC_DIR.exists():
        logger.info(f"Dictionary not found at {UNIDIC_DIR}, extracting...")
        with zipfile.ZipFile(UNIDIC_ZIP, "r") as zip_ref:
            zip_ref.extractall(DICTIONARIES_DIR)
        logger.info("Extraction complete.")
    else:
        logger.info(f"Dictionary already exists at {UNIDIC_DIR}")
    return str(UNIDIC_DIR)


def _get_tagger():
    dict_path = _check_and_create_directory()
    return fugashi.Tagger(f"-r /dev/null -d {dict_path}")


wakati = _get_tagger()

dictionary = Dictionary(str(JMDICT_ZIP))

# Ignore these parts of speech [Auxillary Verbs, Punctuation, Particle]
IGNORE_POS = ["助動詞", "補助記号", "助詞"]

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
