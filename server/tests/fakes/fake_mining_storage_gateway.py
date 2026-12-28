from app.gateway.storage.mining_storage_gateway import MiningStorageGateway
from app.model.content.audio_clip import AudioClip


class FakeMiningStorageGateway(MiningStorageGateway):
    def __init__(self, sources):
        self._sources = sources
        self.outputs = {}
        self.clips: dict[AudioClip, bytes] = {}

    @property
    def source_content(self):
        return self._sources

    def get_video_by_name(self, name):
        return next(
            source for source in self.source_content if source.get_name() == name
        )

    def write_output(self, source, entries):
        self.outputs[source] = entries

    def audio_label(self, clip: AudioClip) -> str:
        return clip.name

    def save_clip(self, clip, render):
        with render() as audio:
            if audio is not None:
                self.clips[clip] = audio.read()
