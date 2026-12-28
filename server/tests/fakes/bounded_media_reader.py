from io import BytesIO


class BoundedMediaReader(BytesIO):
    def __init__(self, data: bytes, *, bounded: bool):
        super().__init__(data)
        self.bounded = bounded

    def read(self, size: int = -1) -> bytes:
        if self.bounded:
            assert 0 <= size <= 1024 * 1024
        return super().read(size)
