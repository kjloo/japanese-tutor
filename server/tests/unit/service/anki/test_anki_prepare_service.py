from app.service.anki.anki_prepare_service import prepare


def test_prepare_keeps_a_standalone_noun_in_conjugation():
    assert prepare("", "犬")["values"]["conjugation"] == "犬"


def test_prepare_uses_the_sentence_conjugation_for_an_alternate_inflected_selection():
    result = prepare("水を飲んで、休んだ。", "飲みました")

    assert result["selected_word"] == "飲む"
    assert result["values"]["kanji"] == "飲む"
    assert result["values"]["conjugation"] == "飲んで"
