from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.gateway.morphology import fugashi_morphology_gateway
from app.model.morphology.morph_token import MorphToken
from app.module.paths_module import UNIDIC_DIR
from app.util.exceptions import ServiceError


def test_tokenize_maps_unidic_features_without_exposing_sentinels(
    tmp_path, monkeypatch
):
    feature = SimpleNamespace(
        orth="食べ",
        orthBase="食べる",
        lemma="食べる-他",
        pos1="動詞",
        pos2="*",
        kana="タベ",
        kanaBase="タベル",
        pron="タベ",
        cType="下一段-バ行",
        cForm="連用形-一般",
        aType="  ",
    )
    tagger = Mock(
        return_value=[
            SimpleNamespace(
                surface="食べ",
                white_space=" ",
                feature=feature,
            )
        ]
    )
    create_tagger = Mock(return_value=tagger)
    monkeypatch.setattr(fugashi_morphology_gateway.fugashi, "Tagger", create_tagger)
    gateway = fugashi_morphology_gateway.FugashiMorphologyGateway(
        tmp_path, tmp_path / "unused.zip"
    )

    (token,) = gateway.tokenize(" 食べ")
    assert token == MorphToken(
        surface="食べ",
        whitespace=" ",
        spelling="食べ",
        base_form="食べる",
        lemma="食べる-他",
        part_of_speech="動詞",
        reading="タベ",
        base_reading="タベル",
        pronunciation="タベ",
        inflection_type="下一段-バ行",
        inflection_form="連用形-一般",
    )
    assert token.base_lemma == "食べる"
    tagger.assert_called_once_with(" 食べ")

    tagger.return_value = []
    assert gateway.tokenize("") == []
    create_tagger.assert_called_once()


def test_tokenize_translates_tagger_error(tmp_path, monkeypatch):
    tagger = Mock(side_effect=RuntimeError("failed to parse"))
    monkeypatch.setattr(
        fugashi_morphology_gateway.fugashi, "Tagger", Mock(return_value=tagger)
    )
    gateway = fugashi_morphology_gateway.FugashiMorphologyGateway(
        tmp_path, tmp_path / "unused.zip"
    )

    with pytest.raises(ServiceError, match="Could not tokenize text"):
        gateway.tokenize("猫")


def test_tokenize_with_dictionary_path_containing_spaces(tmp_path):
    dictionary_dir = tmp_path / "UniDic dictionary"
    dictionary_dir.symlink_to(UNIDIC_DIR, target_is_directory=True)

    gateway = fugashi_morphology_gateway.FugashiMorphologyGateway(
        dictionary_dir, tmp_path / "unused.zip"
    )

    (token,) = gateway.tokenize("猫")
    assert token.base_form == "猫"
