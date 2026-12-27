import pytest

from app.model.llm.tutor_chat import JLPTLevel, TutorMode, TutorRegister
from app.service.llm import tutor_chat_service as service
from app.util.exceptions import ServiceError


@pytest.mark.parametrize("level", list(JLPTLevel))
@pytest.mark.parametrize(
    ("register", "register_instruction"),
    [
        (TutorRegister.CASUAL, "です・ます調や敬語は使わない"),
        (TutorRegister.PROFESSIONAL, "タメ口は使わない"),
    ],
)
@pytest.mark.parametrize(
    ("mode", "mode_instruction"),
    [
        (TutorMode.EVERYDAY, "希望の場面があればその場面で"),
        (TutorMode.VOCABULARY, "目標の単語は、場面に合う"),
        (TutorMode.GRAMMAR, "目標の文法は、場面に合う"),
    ],
)
def test_prompt_includes_level_register_and_mode(
    level, register, register_instruction, mode, mode_instruction
):
    prompt = service.build_system_prompt(level, register, mode, None, [])

    assert f"JLPT {level}" in prompt
    assert register_instruction in prompt
    assert mode_instruction in prompt
    assert "N+1" in prompt
    assert "相手の立場になって話さない" in prompt
    assert "一、二文" in prompt
    assert "英語やローマ字を混ぜず" in prompt
    assert "最初の一言からその場のせりふだけを話す" in prompt
    assert "練習の案内や目標、場面の説明はしない" in prompt
    assert (
        "学習者が変えたいと言わない限り、前のやり取りで決まった場所や状況を変えない"
        in prompt
    )
    assert "まず自分の立場から具体的に答える" in prompt
    assert "自分が相手のいる場所へ向かうときは「行く」" in prompt
    assert "待つのは相手" in prompt
    assert "このレベルまでのよく使う語彙と文法は知っているものとして使う" in prompt
    assert "あまり使わない語は必要なときだけ、二語くらいまで" in prompt
    if mode != TutorMode.EVERYDAY:
        assert "無理に足したり繰り返したりしない" in prompt
        assert "場所とそこで起きたことが伝わる" in prompt
        assert "名乗っていない名前で呼ばない" in prompt


@pytest.mark.parametrize(
    ("mode", "target", "instruction"),
    [
        (TutorMode.VOCABULARY, "忘れ物", "目標の単語は、場面に合う"),
        (TutorMode.GRAMMAR, "〜てもいいですか", "正しく活用"),
        (TutorMode.GRAMMAR, "〜たことがある", "正しく活用"),
        (TutorMode.GRAMMAR, "〜てみる", "正しく活用"),
    ],
)
def test_prompt_keeps_the_exact_target_in_context(mode, target, instruction):
    prompt = service.build_system_prompt(
        JLPTLevel.N4, TutorRegister.PROFESSIONAL, mode, target, ["資料", "見る"]
    )

    assert f"今回の目標：「{target}」" in prompt
    assert f"最初の返事で「{target}」を会話のせりふとして実際に使う" in prompt
    assert instruction in prompt
    assert "知っている語：見る、資料" in prompt
    assert "リストにない語も、このレベルでよく使うなら使ってよい" in prompt
    assert "名詞＋「でもいいですか」" not in prompt
    assert "確認してもいいですか" not in prompt


def test_prompt_keeps_the_previous_target_when_one_is_not_supplied():
    prompt = service.build_system_prompt(
        JLPTLevel.N4, TutorRegister.CASUAL, TutorMode.VOCABULARY, None, []
    )

    assert "すでに出てきた目標があれば同じものを使い続ける" in prompt
    assert "知っている語：" not in prompt


@pytest.mark.parametrize(
    ("name", "reply"),
    [("さくら", "さくらだよ。"), ("Ｓａｋｕｒａ", "Sakuraだよ。")],
)
def test_chat_uses_partner_name_and_accepts_it_in_replies(monkeypatch, name, reply):
    def respond(history, max_tokens):
        assert f"あなたの名前は「{name}」" in history[0]["content"]
        assert f"「{name}」と名乗る" in history[0]["content"]
        return reply

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    assert (
        service.chat(
            [{"role": "user", "content": "名前は何？"}],
            JLPTLevel.N5,
            TutorRegister.CASUAL,
            TutorMode.EVERYDAY,
            known_words=[],
            partner_name=name,
        )
        == reply
    )


def test_chat_preserves_thread_and_bounds_known_words(monkeypatch):
    monkeypatch.setattr(
        service.word_service,
        "get_ignore_list",
        lambda: {f"単語{i:03}" for i in range(201)},
    )
    messages = [
        {"role": "user", "content": "駅で練習したい"},
        {"role": "assistant", "content": "切符をなくしたの？"},
        {"role": "user", "content": "はい"},
    ]

    def chat(history, max_tokens):
        assert history[0]["role"] == "system"
        prompt = history[0]["content"]
        assert "忘れ物" in prompt
        assert "単語000" in prompt
        assert "単語199" in prompt
        assert "単語200" not in prompt
        assert prompt.index("単語000") < prompt.index("単語199")
        assert history[1:] == messages
        assert max_tokens == 250
        return "駅で忘れ物をしたんだね。"

    monkeypatch.setattr(service.llm_gateway, "chat", chat)
    assert (
        service.chat(
            messages,
            JLPTLevel.N4,
            TutorRegister.CASUAL,
            TutorMode.VOCABULARY,
            target_item="忘れ物",
            max_tokens=250,
        )
        == "駅で忘れ物をしたんだね。"
    )


@pytest.mark.parametrize("response", [None, "", " "])
def test_chat_rejects_missing_answer(monkeypatch, response):
    def unexpected_fallback():
        pytest.fail("Explicit empty known_words should not use the ignore list")

    monkeypatch.setattr(service.word_service, "get_ignore_list", unexpected_fallback)
    monkeypatch.setattr(service.llm_gateway, "chat", lambda *args, **kwargs: response)
    with pytest.raises(ServiceError):
        service.chat(
            [{"role": "user", "content": "こんにちは"}],
            JLPTLevel.N5,
            TutorRegister.CASUAL,
            TutorMode.EVERYDAY,
            known_words=[],
        )


@pytest.mark.parametrize(
    ("mode", "target", "register", "reply"),
    [
        (
            TutorMode.VOCABULARY,
            "JR",
            TutorRegister.CASUAL,
            "JRでÉmilieとiPhoneを見たよ。",
        ),
        (TutorMode.VOCABULARY, "予約する", TutorRegister.CASUAL, "もう予約したよ。"),
        (TutorMode.VOCABULARY, "食べる", TutorRegister.CASUAL, "先に食べたよ。"),
        (TutorMode.VOCABULARY, "楽しい", TutorRegister.CASUAL, "昨日は楽しかったよ。"),
        (
            TutorMode.GRAMMAR,
            "～てもいいですか",
            TutorRegister.PROFESSIONAL,
            "読んでもいいですか？",
        ),
        (
            TutorMode.GRAMMAR,
            "〜てもいいですか",
            TutorRegister.PROFESSIONAL,
            "確認してもいいですか？",
        ),
        (
            TutorMode.GRAMMAR,
            "〜たことがある",
            TutorRegister.PROFESSIONAL,
            "行ったことがあります。",
        ),
        (
            TutorMode.GRAMMAR,
            "〜てもいい",
            TutorRegister.CASUAL,
            "ここで待ってもいいよ。",
        ),
    ],
)
def test_chat_accepts_names_and_inflections(monkeypatch, mode, target, register, reply):
    calls = []

    def respond(history, max_tokens):
        calls.append(history)
        return reply

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    assert (
        service.chat(
            [{"role": "user", "content": "émilieとＩＰＨＯＮＥを見たよ。"}],
            JLPTLevel.N4,
            register,
            mode,
            target,
            known_words=[],
        )
        == reply
    )
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("invalid", "register", "mode", "target", "reason", "valid"),
    [
        (
            "OnePlusで予約したよ。",
            "CASUAL",
            "VOCABULARY",
            "予約",
            "ローマ字",
            "予約したよ。",
        ),
        (
            "<think>考える</think>予約したよ。",
            "CASUAL",
            "VOCABULARY",
            "予約",
            "思考",
            "予約したよ。",
        ),
        (
            "学習者：いいね。チューター：予約したよ。",
            "CASUAL",
            "VOCABULARY",
            "予約",
            "役名",
            "予約したよ。",
        ),
        (
            "あ。い。う。え。お。予約したよ。",
            "CASUAL",
            "VOCABULARY",
            "予約",
            "短く",
            "予約したよ。",
        ),
        (
            "あ" * 261 + "予約したよ。",
            "CASUAL",
            "VOCABULARY",
            "予約",
            "短く",
            "予約したよ。",
        ),
        ("予約しましたよ。", "CASUAL", "VOCABULARY", "予約", "タメ口", "予約したよ。"),
        (
            "おっしゃることは分かったよ。",
            "CASUAL",
            "EVERYDAY",
            None,
            "タメ口",
            "分かったよ。",
        ),
        (
            "あとでお聞きするよ。",
            "CASUAL",
            "EVERYDAY",
            None,
            "タメ口",
            "あとで聞くよ。",
        ),
        (
            "予約したよね。",
            "PROFESSIONAL",
            "VOCABULARY",
            "予約",
            "です・ます",
            "予約しました。",
        ),
        (
            "予約だね。確認します。",
            "PROFESSIONAL",
            "VOCABULARY",
            "予約",
            "です・ます",
            "予約を確認します。",
        ),
        ("席を取ったよ。", "CASUAL", "VOCABULARY", "予約", "目標", "予約したよ。"),
        ("食べ物だよ。", "CASUAL", "VOCABULARY", "食べる", "目標", "食べたよ。"),
        (
            "これでもいいですか？",
            "PROFESSIONAL",
            "GRAMMAR",
            "〜てもいいですか",
            "目標",
            "読んでもいいですか？",
        ),
        (
            "読むのもいいですか？",
            "PROFESSIONAL",
            "GRAMMAR",
            "〜てもいいですか",
            "目標",
            "読んでもいいですか？",
        ),
        (" ", "CASUAL", "EVERYDAY", None, "空", "分かったよ。"),
        ("うん！", "CASUAL", "EVERYDAY", None, "繰り返さず", "じゃあ行こうよ。"),
    ],
)
def test_chat_corrects_invalid_reply(
    monkeypatch, invalid, register, mode, target, reason, valid
):
    calls = []
    messages = [
        {"role": "user", "content": "友達と話したい。"},
        {"role": "assistant", "content": "OnePlusで話そう。"},
        {"role": "user", "content": "うん。"},
    ]

    def respond(history, max_tokens):
        calls.append(history)
        return invalid if len(calls) == 1 else valid

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    assert (
        service.chat(
            messages, JLPTLevel.N4, TutorRegister[register], TutorMode[mode], target, []
        )
        == valid
    )
    assert len(calls) == 2
    assert calls[0][1:] == calls[1][1:] == messages
    assert len(messages) == 3
    assert calls[1][0]["content"].startswith(calls[0][0]["content"])
    correction = calls[1][0]["content"][len(calls[0][0]["content"]) :]
    assert reason in correction
    if reason == "目標":
        assert target in correction


def test_chat_fails_after_three_rejected_replies(monkeypatch):
    calls = []

    def respond(history, max_tokens):
        calls.append(history)
        return "OnePlusで予約したよ。"

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    with pytest.raises(ServiceError, match="quality"):
        service.chat(
            [{"role": "user", "content": "会話しよう。"}],
            JLPTLevel.N4,
            TutorRegister.CASUAL,
            TutorMode.VOCABULARY,
            "予約",
            [],
        )
    assert len(calls) == 3


@pytest.mark.parametrize(
    ("second", "expected_unknown"),
    [
        ("駅に財布があったよ。", "[]"),
        ("稟議、忖度、改竄の前に財布を見たよ。", "['稟議', '忖度', '改竄']"),
    ],
)
def test_chat_corrects_and_ranks_by_new_vocabulary(
    monkeypatch, caplog, second, expected_unknown
):
    caplog.set_level("INFO")
    rare = "稟議、忖度、改竄、瑕疵の前に財布を見たよ。"
    replies = iter([rare, second, rare])
    prompts = []

    def respond(history, max_tokens):
        prompts.append(history[0]["content"])
        return next(replies)

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    monkeypatch.setattr(service.word_service, "get_ignore_list", set)
    assert (
        service.chat(
            [{"role": "user", "content": "財布はどこ？"}],
            JLPTLevel.N4,
            TutorRegister.CASUAL,
            TutorMode.VOCABULARY,
            "財布",
        )
        == second
    )
    assert "稟議、忖度、改竄、瑕疵" in prompts[1]
    assert f"unknown_words={expected_unknown}" in caplog.text
    assert "known_used=" in caplog.text
    assert "is_n_plus_one=" in caplog.text


@pytest.mark.parametrize(
    ("candidates", "expected"),
    [
        (["八時なら行けるよ。"] * 3, "八時なら行けるよ。"),
        (
            [
                "八時なら行けるよ。",
                "八時なら行けます。忘れ物も持っていきます。",
                "",
            ],
            "八時なら行けます。忘れ物も持っていきます。",
        ),
        (
            ["八時なら行けます。忘れ物も持っていきます。"] * 3,
            "八時なら行けます。忘れ物も持っていきます。",
        ),
        (
            [
                "八時なら行けます。",
                "八時なら行けるよ。",
                "<think>メモ</think>忘れ物を渡すよ。",
            ],
            "八時なら行けるよ。",
        ),
        (["八時なら行けるよ。", "八時なら行けます。", None], "八時なら行けるよ。"),
    ],
)
def test_chat_returns_best_usable_reply_when_corrections_fail(
    monkeypatch, candidates, expected
):
    remaining = iter(candidates)
    monkeypatch.setattr(
        service.llm_gateway, "chat", lambda *args, **kwargs: next(remaining)
    )

    assert (
        service.chat(
            [{"role": "user", "content": "何時なら来られる？"}],
            JLPTLevel.N4,
            TutorRegister.CASUAL,
            TutorMode.VOCABULARY,
            "忘れ物",
            [],
        )
        == expected
    )
    assert next(remaining, "exhausted") == "exhausted"


def test_chat_requires_vocabulary_on_opening_and_after_a_turn_without_it(monkeypatch):
    replies = iter(
        [
            "駅にいるよ。",
            "駅で忘れ物を見つけたよ。",
            "八時なら駅に着くよ。",
            "東口で待ってるね。",
            "東口で忘れ物を渡すね。",
        ]
    )
    prompts = []

    def respond(history, max_tokens):
        prompts.append(history[0]["content"])
        return next(replies)

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    messages = []
    for learner, expected in [
        ("忘れ物の練習をしたいな。", "駅で忘れ物を見つけたよ。"),
        ("何時なら来られる？", "八時なら駅に着くよ。"),
        ("じゃあ、東口で会おう。", "東口で忘れ物を渡すね。"),
    ]:
        messages.append({"role": "user", "content": learner})
        reply = service.chat(
            messages,
            JLPTLevel.N4,
            TutorRegister.CASUAL,
            TutorMode.VOCABULARY,
            "忘れ物",
            [],
        )
        assert reply == expected
        messages.append({"role": "assistant", "content": reply})

    assert len(prompts) == 5
    assert "修正点" in prompts[1] and "修正点" in prompts[4]
    assert "場所とそこで起きたことが伝わる" in prompts[0]
    assert "場所とそこで起きたことが伝わる" not in prompts[2]
    assert "次の返事では" not in prompts[2]
    assert "次の返事では「忘れ物」" in prompts[3]


@pytest.mark.parametrize(
    ("learner", "mirrored", "answer", "register"),
    [
        (
            "明日の朝、駅で会う約束だったよね。何時なら来られる？",
            "あ、明日の朝、駅で会う約束だったよね。何時来られるかな？",
            "八時なら行けるよ。駅の東口で会おうか？",
            TutorRegister.CASUAL,
        ),
        (
            "そのかばん、どこに置いたか覚えてる？",
            "うん、そのかばんをどこに置いたか覚えてるの？",
            "駅のベンチの下に置いたよ。先に駅に電話しようか？",
            TutorRegister.CASUAL,
        ),
        (
            "今日の会議は何時からですか。",
            "そうですね、今日の会議は何時からでしょうか。",
            "会議は三時からです。先に資料を確認してもいいですか？",
            TutorRegister.PROFESSIONAL,
        ),
        (
            "何時？",
            "何時かな？",
            "八時だよ。どこで会おうか？",
            TutorRegister.CASUAL,
        ),
        (
            "何時なら公園に来られる？",
            "今日は八時から公園に来られるかな？",
            "今日は八時なら公園に行けるよ。",
            TutorRegister.CASUAL,
        ),
    ],
)
def test_chat_regenerates_mirrored_questions(
    monkeypatch, learner, mirrored, answer, register
):
    messages = [{"role": "user", "content": learner}]
    prompts = []

    def respond(history, max_tokens):
        assert history[1:] == messages
        prompts.append(history[0]["content"])
        return mirrored if len(prompts) == 1 else answer

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    assert (
        service.chat(
            messages, JLPTLevel.N4, register, TutorMode.EVERYDAY, known_words=[]
        )
        == answer
    )
    assert len(prompts) == 2
    assert (
        "学習者の質問や表現を繰り返さず、会話相手として自分の立場から具体的に答えてください。"
        in prompts[1]
    )


@pytest.mark.parametrize(
    ("learner", "answer", "mode", "target", "register"),
    [
        (
            "駅で会う約束だったよね。駅には何時なら来られる？",
            "駅で会う約束だったね。八時なら着くよ。東口で会おうか？",
            TutorMode.VOCABULARY,
            "約束",
            TutorRegister.CASUAL,
        ),
        (
            "今日の会議は何時からですか。",
            "今日の会議は三時からです。資料を先に配ってもいいですか？",
            TutorMode.GRAMMAR,
            "〜てもいいですか",
            TutorRegister.PROFESSIONAL,
        ),
        (
            "どこに置いたの？",
            "駅の椅子に置いたよ。何を置いたか聞いてくれる？",
            TutorMode.EVERYDAY,
            None,
            TutorRegister.CASUAL,
        ),
    ],
)
def test_chat_keeps_concrete_answers_with_related_followups(
    monkeypatch, learner, answer, mode, target, register
):
    calls = []

    def respond(history, max_tokens):
        calls.append(history)
        return answer

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    assert (
        service.chat(
            [{"role": "user", "content": learner}],
            JLPTLevel.N4,
            register,
            mode,
            target,
            [],
        )
        == answer
    )
    assert len(calls) == 1
