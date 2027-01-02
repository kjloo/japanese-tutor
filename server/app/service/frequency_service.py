from app.form.frequency.process_settings import ProcessSettings
from app.gateway.storage.mining_storage_gateway import MiningStorageGateway
from app.model.content.source_content import SourceContent
from app.model.frequency.word_entry import WordEntry
from app.model.japanese_content import JapaneseContent
from app.model.progress import Progress
from app.module.file_module import get_mining_storage
from app.module.logging_module import logger
from app.module.socket_module import socketio
from app.service import io_service, subtitle_service, word_service
from app.service.dictionary.definition_service import DefinitionService

definitions = DefinitionService()


def process_words(
    process_settings: ProcessSettings,
    word_check_sid: str | None,
    *,
    storage: MiningStorageGateway | None = None,
):
    if storage is None:
        storage = get_mining_storage()
    logger.debug(f"Processing Words: {process_settings}")
    progress: Progress = Progress()

    pending_process: list[SourceContent] = [
        f for f in storage.source_content if f.get_name() in process_settings.inputs
    ]

    for processed, sc in enumerate(pending_process, start=1):
        logger.debug(f"Processing file: {sc.get_name()}")
        entries = _process_input(sc, process_settings)
        if word_check_sid is not None:
            try:
                entries = word_service.ask_user(entries, word_check_sid)
            except word_service.WordCheckCancelledError:
                logger.info(
                    f"Word Check cancelled for disconnected socket {word_check_sid}"
                )
                return
        if processed == len(pending_process):
            socketio.emit("word_check_complete", {})
        sc.download_media(entries.values())
        io_service.write_to_json(sc.get_name(), entries, storage=storage)
        progress.update_progress(processed / len(pending_process))
        socketio.emit("progress", progress.to_json())


def process_video(
    process_settings: ProcessSettings, *, storage: MiningStorageGateway | None = None
) -> dict[str, WordEntry]:
    if storage is None:
        storage = get_mining_storage()
    logger.debug(f"Processing Video: {process_settings}")
    source = storage.get_video_by_name(process_settings.inputs[0])
    return _process_input(source, process_settings)


def _process_input(
    source: SourceContent, settings: ProcessSettings
) -> dict[str, WordEntry]:
    ignore_list = word_service.get_ignore_list()
    return _analyze_content(source.parse_file(), ignore_list, settings)


def _analyze_content(
    content: list[JapaneseContent],
    ignore_list: set[str],
    settings: ProcessSettings,
) -> dict[str, WordEntry]:
    entries: dict[str, WordEntry] = {}
    for occurrence in content:
        for word in subtitle_service.get_base_words(occurrence.sentence):
            if (
                word is None
                or len(word) < settings.min_word_length
                or word in ignore_list
            ):
                continue
            if word not in entries:
                entries[word] = WordEntry(word, definitions.lookup_short(word))
            entries[word].add_occurrence(occurrence)

    filtered = (
        entry
        for entry in entries.values()
        if entry.frequency >= settings.freq_min
        and (not settings.requires_definition or entry.definition is not None)
    )
    return {
        entry.word: entry
        for entry in sorted(filtered, key=lambda entry: entry.frequency, reverse=True)
    }
