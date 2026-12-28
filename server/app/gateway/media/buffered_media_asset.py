from dataclasses import dataclass
from io import BytesIO


@dataclass(frozen=True)
class BufferedMediaAsset:
    name: str
    data: bytes

    def size(self) -> int:
        return len(self.data)

    def open(self) -> BytesIO:
        return BytesIO(self.data)
