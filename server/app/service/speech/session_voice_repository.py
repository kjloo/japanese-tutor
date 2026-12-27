import re
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from uuid import uuid4

from app.service.speech.voice_profile_repository import ProfileNotFound

SESSION_VOICE_TTL_SECONDS = 24 * 60 * 60
SESSION_ID = re.compile(r"[0-9a-f]{32}")


def valid_session_voice_id(value: object) -> bool:
    return isinstance(value, str) and SESSION_ID.fullmatch(value) is not None


class SessionVoiceRepository:
    def __init__(self, voices_root: Path):
        self.root = voices_root / "_sessions"

    def save(self, wav: bytes, transcript: str) -> str:
        self.root.mkdir(parents=True, exist_ok=True)
        self._remove_expired()
        session_id = uuid4().hex
        with TemporaryDirectory(dir=self.root) as temporary:
            directory = Path(temporary)
            (directory / "reference.wav").write_bytes(wav)
            (directory / "transcript.txt").write_text(transcript, encoding="utf-8")
            directory.rename(self.root / session_id)
        return session_id

    def reference(self, session_id: str) -> tuple[Path, str]:
        if not valid_session_voice_id(session_id):
            raise ValueError("Invalid session_voice_id.")
        directory = self.root / session_id
        reference = directory / "reference.wav"
        try:
            if not self._expired(directory):
                return reference, (directory / "transcript.txt").read_text(
                    encoding="utf-8"
                )
        except FileNotFoundError:
            pass
        raise ProfileNotFound(
            "Generated session voice not found or expired. Start a new voice or session."
        )

    @staticmethod
    def _expired(directory: Path) -> bool:
        stamp = (directory / "reference.wav").stat().st_mtime
        return stamp < time() - SESSION_VOICE_TTL_SECONDS

    def _remove_expired(self) -> None:
        for directory in self.root.iterdir():
            if not valid_session_voice_id(directory.name) or directory.is_symlink():
                continue
            try:
                if self._expired(directory):
                    (directory / "reference.wav").unlink(missing_ok=True)
                    (directory / "transcript.txt").unlink(missing_ok=True)
                    directory.rmdir()
            except FileNotFoundError:
                continue
