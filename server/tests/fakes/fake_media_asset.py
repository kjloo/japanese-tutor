from tests.fakes.bounded_media_reader import BoundedMediaReader


class FakeMediaAsset:
    def __init__(self, name: str, data: bytes):
        self.name = name
        self.data = data
        self.reader: BoundedMediaReader | None = None

    def size(self) -> int:
        return len(self.data)

    def open(self) -> BoundedMediaReader:
        self.reader = BoundedMediaReader(self.data, bounded=self.name.endswith(".mp4"))
        return self.reader
