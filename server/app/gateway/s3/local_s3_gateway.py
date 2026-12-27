import os
from pathlib import Path
from uuid import uuid4

from app.gateway.s3.s3_gateway import S3Gateway
from app.gateway.s3.s3_object_not_found_error import S3ObjectNotFoundError


class LocalS3Gateway(S3Gateway):
    def __init__(self, root: Path):
        self.root = root.resolve()

    def put_object(
        self, key: str, data: bytes, *, content_type: str | None = None
    ) -> None:
        path = self._target_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{uuid4().hex}.tmp")
        stream = temporary.open("xb")
        try:
            with stream:
                stream.write(data)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

    def get_object(self, key: str) -> bytes:
        try:
            return self.object_path(key).read_bytes()
        except FileNotFoundError as exc:
            raise S3ObjectNotFoundError(key) from exc

    def delete_object(self, key: str) -> None:
        path = self._target_path(key)
        if path.is_symlink() or path.is_file():
            path.unlink(missing_ok=True)

    def object_exists(self, key: str) -> bool:
        return self._resolve_path(key).is_file()

    def object_path(self, key: str) -> Path:
        path = self._resolve_path(key)
        if not path.is_file():
            raise S3ObjectNotFoundError(key)
        return path

    def _target_path(self, key: str) -> Path:
        relative = Path(key)
        if (
            relative.is_absolute()
            or "\\" in key
            or any(part in ("", ".", "..") for part in key.split("/"))
        ):
            raise ValueError("Invalid local media object key.")
        parent = (self.root / relative.parent).resolve()
        if not parent.is_relative_to(self.root):
            raise ValueError("Media object path is outside its configured directory.")
        return parent / relative.name

    def _resolve_path(self, key: str) -> Path:
        path = self._target_path(key).resolve()
        if path == self.root or not path.is_relative_to(self.root):
            raise ValueError("Media object path is outside its configured directory.")
        return path
