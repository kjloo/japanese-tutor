from app.gateway.s3.s3_gateway import S3Gateway
from app.gateway.s3.s3_object_not_found_error import S3ObjectNotFoundError


class FakeS3Gateway(S3Gateway):
    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def put_object(
        self, key: str, data: bytes, *, content_type: str | None = None
    ) -> None:
        self.objects[key] = data

    def get_object(self, key: str) -> bytes:
        try:
            return self.objects[key]
        except KeyError as exc:
            raise S3ObjectNotFoundError(key) from exc

    def delete_object(self, key: str) -> None:
        self.objects.pop(key, None)

    def object_exists(self, key: str) -> bool:
        return key in self.objects
