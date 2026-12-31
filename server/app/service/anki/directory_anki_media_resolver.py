from pathlib import Path

from app.module.paths_module import TTS_OUTPUT_DIR
from app.service.anki.anki_media_resolver import AnkiMediaResolver


class DirectoryAnkiMediaResolver(AnkiMediaResolver):
    def __init__(self, directory: Path):
        self._directory = directory

    def resolve(self, reference: str) -> tuple[str, bytes]:
        directory = self._directory.resolve()
        path = directory / reference
        if path.name != reference or path.is_symlink() or not path.is_file():
            raise FileNotFoundError("Generated Anki audio not found")
        return path.name, path.read_bytes()


default_media_resolver = DirectoryAnkiMediaResolver(TTS_OUTPUT_DIR)
