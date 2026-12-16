import argparse
import logging
from pathlib import Path

from app.module.logging_module import logger


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Copy legacy my_dataset/train.jsonl voices into the voice profile "
            "directory. Safe to rerun; the legacy dataset is never modified."
        )
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        help="Load settings such as TTS_VOICES_DIR from this .env file first.",
    )
    args = parser.parse_args(argv)
    logger.setLevel(logging.INFO)
    if args.env_file:
        from dotenv import load_dotenv

        load_dotenv(args.env_file)
    # Config reads the environment on import, so import it after --env-file.
    from app.service.speech.voice_profile_repository import VoiceProfileRepository

    repository = VoiceProfileRepository.configured()
    if not repository.legacy_dataset.is_file():
        logger.info(
            "No legacy dataset at %s; nothing to import.", repository.legacy_dataset
        )
        return 0
    try:
        added = repository.import_legacy()
    except OSError as exc:
        logger.error(
            "Could not write voice profiles to %s: %s. Make the directory "
            "writable by this user; make doctor shows the command.",
            repository.root,
            exc,
        )
        return 1
    logger.info(
        "Imported %d legacy voice mood(s) from %s into %s.",
        added,
        repository.legacy_dataset,
        repository.root,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
