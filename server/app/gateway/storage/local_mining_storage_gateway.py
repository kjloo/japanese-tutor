import json
import os
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from shutil import copyfileobj
from typing import BinaryIO

from app.gateway.media.media_gateway import MediaGateway
from app.gateway.storage.local_media_asset import LocalMediaAsset
from app.gateway.storage.mining_storage_gateway import MiningStorageGateway
from app.model.content.audio_clip import AudioClip
from app.model.content.source_content import SourceContent
from app.model.content.text_content import TextContent
from app.model.content.video_content import VideoContent
from app.model.frequency.freq_enum import FileType
from app.model.frequency.word_entry import WordEntry
from app.module.logging_module import logger
from app.serde.encoder import CustomJSONEncoder


class LocalMiningStorageGateway(MiningStorageGateway):
    @property
    def source_content(self) -> list[SourceContent]:
        return self._sources

    def __init__(self, input_dir: str, output_dir: str, media: MediaGateway):
        self._output_dir = Path(output_dir)

        self._sources: list[SourceContent] = []
        for f in os.listdir(input_dir):
            full_path = os.path.join(input_dir, f)
            if not os.path.isdir(full_path):
                continue
            sub = None
            video = None
            offset = None
            text = None
            for name in os.listdir(full_path):
                if (
                    sub is None
                    and name.lower().endswith(FileType.SRT)
                    or name.lower().endswith(FileType.VTT)
                ):
                    sub = name
                elif (
                    name.lower().endswith(FileType.MP4)
                    or name.lower().endswith(FileType.MKV)
                    or name.lower().endswith(FileType.MP3)
                ):
                    video = name
                elif name.lower().endswith(FileType.OFFSET):
                    offset = name
                elif name.lower().endswith(FileType.TXT):
                    text = name
            if text:
                self.source_content.append(
                    TextContent(f, LocalMediaAsset(Path(full_path, text)))
                )
            elif sub and video:
                self.source_content.append(
                    VideoContent(
                        f,
                        LocalMediaAsset(Path(full_path, sub)),
                        LocalMediaAsset(Path(full_path, video)),
                        (
                            Path(full_path, offset).read_text().strip()
                            if offset
                            else "00:00:00.000"
                        ),
                        media=media,
                        save_clip=self._save_clip,
                    )
                )
            else:
                continue
            (self._output_dir / f).mkdir(parents=True, exist_ok=True)

    def get_video_by_name(self, name: str) -> VideoContent:
        try:
            return next(
                sc
                for sc in self.source_content
                if sc.get_name() == name and isinstance(sc, VideoContent)
            )
        except StopIteration:
            raise ValueError(f"Video with name '{name}' not found.")

    def write_output(self, source: str, entries: dict[str, WordEntry]) -> None:
        data = {
            word: entry.to_export_dict(self.audio_label)
            for word, entry in entries.items()
        }
        output_file = self._output_dir / source / f"{source}_sub.json"
        with output_file.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4, cls=CustomJSONEncoder)

    def audio_label(self, clip: AudioClip) -> str:
        return str(self._output_dir / clip.source / clip.name)

    def _save_clip(
        self,
        clip: AudioClip,
        render: Callable[[], AbstractContextManager[BinaryIO | None]],
    ) -> None:
        target = Path(f"{self.audio_label(clip)}.mp3")
        if target.exists():
            return
        with render() as audio:
            if audio is not None:
                with target.open("wb") as stream:
                    copyfileobj(audio, stream)
                logger.debug("Extracted video segment saved as %s", target)
