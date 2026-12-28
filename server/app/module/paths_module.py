import os
from pathlib import Path

_DEFAULT_DATA_ROOT = Path(__file__).resolve().parents[3]
DATA_ROOT = Path(os.environ.get("APP_DATA_ROOT", _DEFAULT_DATA_ROOT)).expanduser()

INPUT_DIR = DATA_ROOT / "server" / "input"
OUTPUT_DIR = DATA_ROOT / "server" / "output"
MINING_OUTPUT_DIR = OUTPUT_DIR / "mine"
TTS_OUTPUT_DIR = OUTPUT_DIR / "tts"
DICTIONARIES_DIR = DATA_ROOT / "dictionaries"
UNIDIC_DIR = DICTIONARIES_DIR / "unidic"
UNIDIC_ZIP = DICTIONARIES_DIR / "unidic-3.10.zip"
JMDICT_ZIP = DICTIONARIES_DIR / "jmdict_english.zip"
IGNORE_LIST_FILE = DATA_ROOT / "server" / ".ignorelist.json"
LEGACY_IGNORE_LIST_FILE = DATA_ROOT / ".ignorelist.json"
