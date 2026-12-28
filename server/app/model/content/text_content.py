import re
from io import TextIOWrapper

from app.model.content.media_asset import MediaAsset
from app.model.content.source_content import SourceContent
from app.model.japanese_content import JapaneseContent


class TextContent(SourceContent):
    def __init__(self, name: str, text: MediaAsset):
        super().__init__(name)
        self.text = text

    def parse_file(self) -> list[JapaneseContent]:
        with self.text.open() as stream:
            data = TextIOWrapper(stream, encoding="utf-8").read().strip()
        lines = re.findall(r"[^。？！]+.?", data)
        content: list[JapaneseContent] = []
        for line in lines:
            jc = JapaneseContent(line, None, None)
            content.append(jc)
        return content
