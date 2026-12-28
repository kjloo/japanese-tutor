from app.gateway.storage.mining_storage_gateway import MiningStorageGateway
from app.model.frequency.word_entry import WordEntry
from app.module.file_module import get_mining_storage


def get_inputs(*, storage: MiningStorageGateway | None = None) -> list[str]:
    if storage is None:
        storage = get_mining_storage()
    return [f.get_name() for f in storage.source_content]


def write_to_json(
    source: str, entries: dict[str, WordEntry], *, storage: MiningStorageGateway
) -> None:
    storage.write_output(source, entries)
