import pytest

from app.service.speech.furigana_service import add_furigana


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "  テンション 高く\t掲げられた\nスマホに　",
            "テンション高[たか]く掲げられた[かかげられた]スマホに",
        ),
        (
            "映し出されたのは、小学校低学年ほどのあどけない顔立ちの女の子だった。",
            "映[うつ]し出[だ]されたのは、小学校[しょうがっこう]低学年[ていがくねん]ほどのあどけない顔立[かおだ]ちの女[おんな]の子[こ]だった。",
        ),
        ("決められた", "決められた[きめられた]"),
        ("Open AI\u00a0です。𠮷", "OpenAIです。𠮷"),
        ("\t　\n", ""),
    ],
)
def test_add_furigana(text, expected):
    assert add_furigana(text) == expected
