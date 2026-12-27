import pytest

from app.service.speech.furigana_service import add_furigana


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "  テンション 高く\t掲げられた\nスマホに　",
            "テンション 高[たか]く 掲げられた[かかげられた]スマホに",
        ),
        (
            "映し出されたのは、小学校低学年ほどのあどけない顔立ちの女の子だった。",
            "映[うつ]し 出[だ]されたのは、 小学校[しょうがっこう] 低学年[ていがくねん]ほどのあどけない 顔立[かおだ]ちの 女[おんな]の 子[こ]だった。",
        ),
        ("学校です", "学校[がっこう]です"),
        ("決められた", "決められた[きめられた]"),
        ("Open AI\u00a0です。𠮷", "OpenAIです。𠮷"),
        ("\t　\n", ""),
    ],
)
def test_add_furigana(text, expected):
    assert add_furigana(text) == expected
