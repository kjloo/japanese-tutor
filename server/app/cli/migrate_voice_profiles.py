import argparse
import logging
from pathlib import Path

from dotenv import load_dotenv
from mongoengine.errors import MongoEngineException
from pymongo.errors import PyMongoError

from app.module.logging_module import logger


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Import voice profiles from voices.json."
    )
    parser.add_argument(
        "--source-dir", type=Path, help="Defaults to the configured voice directory."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Check the import without writing to MongoDB or S3.",
    )
    args = parser.parse_args()
    logger.setLevel(logging.INFO)
    load_dotenv(Path(__file__).resolve().parents[3] / ".env")

    try:
        from app.module import gateway_module
        from app.module.database_module import initialize_mongo_connection
        from app.module.tts_module import tts_config
        from app.service.speech.voice_profile_migration_service import (
            VoiceProfileMigrationService,
        )

        initialize_mongo_connection()
        service = VoiceProfileMigrationService(
            gateway_module.voice_profile_gateway,
            gateway_module.voice_media_gateway(tts_config.voices_dir),
        )
        result = service.migrate_from_directory(
            args.source_dir or tts_config.voices_dir, dry_run=args.dry_run
        )
    except (MongoEngineException, OSError, PyMongoError, ValueError) as exc:
        logger.error("Voice profile migration failed: %s", exc)
        return 1

    logger.info(
        "%s: created=%d skipped=%d uploaded=%d errors=%d",
        "Dry run (planned changes)" if args.dry_run else "Voice profile migration",
        result.created,
        result.skipped,
        result.uploaded,
        len(result.errors),
    )
    return int(bool(result.errors))


if __name__ == "__main__":
    raise SystemExit(main())
