import zipfile
from pathlib import Path
from shlex import quote

import fugashi
from fugashi.fugashi import UnidicNode

from app.gateway.morphology.morphology_gateway import MorphologyGateway
from app.model.morphology.morph_token import MorphToken
from app.module.logging_module import logger
from app.util.exceptions import ServiceError


def _feature(value: str | None) -> str | None:
    return value if value and value.strip() not in {"", "*"} else None


def _to_token(node: UnidicNode) -> MorphToken:
    feature = node.feature
    return MorphToken(
        surface=node.surface,
        whitespace=node.white_space,
        spelling=_feature(feature.orth),
        base_form=_feature(feature.orthBase),
        lemma=_feature(feature.lemma),
        part_of_speech=_feature(feature.pos1),
        part_of_speech_detail=_feature(feature.pos2),
        reading=_feature(feature.kana),
        base_reading=_feature(feature.kanaBase),
        pronunciation=_feature(feature.pron),
        inflection_type=_feature(feature.cType),
        inflection_form=_feature(feature.cForm),
        pitch_accent=_feature(feature.aType),
    )


class FugashiMorphologyGateway(MorphologyGateway):
    def __init__(self, dictionary_dir: Path, dictionary_archive: Path):
        try:
            if not dictionary_dir.exists():
                logger.info("Dictionary not found at %s, extracting", dictionary_dir)
                with zipfile.ZipFile(dictionary_archive) as archive:
                    archive.extractall(dictionary_dir.parent)
                logger.info("Dictionary extraction complete")
            self._tagger = fugashi.Tagger(
                f"-r /dev/null -d {quote(str(dictionary_dir))}"
            )
        except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
            raise ServiceError("Could not load UniDic") from exc

    def tokenize(self, text: str) -> list[MorphToken]:
        try:
            return [_to_token(node) for node in self._tagger(text)]
        except RuntimeError as exc:
            raise ServiceError("Could not tokenize text") from exc
