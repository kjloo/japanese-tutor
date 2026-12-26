import json
import os
import zipfile

import fugashi

from app.model.dictionary import Dictionary
from app.module.logging_module import logger
from app.module.paths_module import (
    DICTIONARIES_DIR,
    IGNORE_LIST_FILE,
    JMDICT_ZIP,
    UNIDIC_DIR,
    UNIDIC_ZIP,
)
from app.repository.word.word_repository import word_repository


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


def _load_ignore_list() -> set[str]:
    """
    Load the ignore list from a database or file.
    """
    try:
        ignore_list = set(word_repository.get_words())
        if ignore_list:
            return ignore_list
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Ignore list unavailable from MongoDB: {e}")

    if os.path.isfile(ignore_list_file):
        with open(ignore_list_file, "r") as f:
            return set(json.load(f))
    return set()


ignore_list: set[str] = _load_ignore_list()
