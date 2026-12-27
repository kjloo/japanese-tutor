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
    prompt = service.build_system_prompt(level, register, mode, None)

    assert f"JLPT {level}" in prompt
    assert register_instruction in prompt
    assert mode_instruction in prompt
    assert "N+1" in prompt
    assert "一、二文" in prompt
    assert "自然な日本語で" in prompt
    assert "質問にはまず具体的に答える" in prompt
    assert "時刻・場所・役割を保つ" in prompt
    assert "難しい語は二語まで" in prompt
    if mode != TutorMode.EVERYDAY:
        assert "ふつうの会話の中で自然に使い直す" in prompt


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
        JLPTLevel.N4, TutorRegister.PROFESSIONAL, mode, target
    )

    assert f"今回の目標：「{target}」" in prompt
    assert "流れに沿って今回の答えに目標を使う" in prompt
    assert instruction in prompt
    assert "知っている語：" not in prompt
    assert "名詞＋「でもいいですか」" not in prompt
    assert "確認してもいいですか" not in prompt


def test_prompt_keeps_the_previous_target_when_one_is_not_supplied():
    prompt = service.build_system_prompt(
        JLPTLevel.N4, TutorRegister.CASUAL, TutorMode.VOCABULARY, None
    )

    assert "既出の目標を使い続ける" in prompt
    assert "知っている語：" not in prompt


def test_tutor_rules_leave_room_for_history():
    prompt = service.build_system_prompt(
        JLPTLevel.N5, TutorRegister.CASUAL, TutorMode.VOCABULARY, "約束"
    )

    assert len(prompt) <= 400
    assert "学習者の予定や行動を自分のこととして話さない" in prompt


def test_prompt_constrains_opening_to_one_shared_situation():
    settings = (JLPTLevel.N5, TutorRegister.CASUAL, TutorMode.VOCABULARY, "約束")
    opening = service.build_system_prompt(*settings)
    followup = service.build_system_prompt(*settings, opening=False)

    assert "相手が示した場面で話し始める" in opening
    assert "二人に関わる場面を一つ選ぶ" in opening
    assert "相手が示した場面で話し始める" not in followup


@pytest.mark.parametrize("register", list(TutorRegister))
def test_prompt_keeps_a_friendly_exchange_moving_in_either_register(register):
    prompt = service.build_system_prompt(
        JLPTLevel.N5, register, TutorMode.EVERYDAY, None, opening=False
    )

    assert "親しみのある会話相手" in prompt
    assert "解説せず" in prompt
    assert "相手の話題に沿い" in prompt
    assert "聞いていない話を既出にしない" in prompt
    assert "質問ばかりせず" in prompt
    assert "相づちだけなら今の話題で新しい提案を一つ" in prompt
    assert "場面・口調・レベルに合う、よく使う表現だけ" in prompt
    assert "無理に入れたり作ったりしない" in prompt


@pytest.mark.parametrize("opening", [True, False])
def test_prompt_prioritizes_clarification_over_target_reuse(opening):
    prompt = service.build_system_prompt(
        JLPTLevel.N5,
        TutorRegister.CASUAL,
        TutorMode.VOCABULARY,
        "約束",
        opening=opening,
    )

    assert "意味が曖昧なら" in prompt
    assert "分からない部分だけを短く聞き返す" in prompt
    assert "聞き返すときは目標を使わなくてよい" in prompt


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


def test_chat_preserves_thread_and_keeps_saved_words_for_scoring_only(monkeypatch):
    saved_words = {f"単語{i:03}" for i in range(201)}
    monkeypatch.setattr(
        service.word_service,
        "get_ignore_list",
        lambda: saved_words,
    )
    score = service.tutor_vocabulary_service.analyze_n_plus_one
    scored = []

    def analyze(reply, known_words, *args):
        scored.append(set(known_words))
        return score(reply, known_words, *args)

    monkeypatch.setattr(service.tutor_vocabulary_service, "analyze_n_plus_one", analyze)
    messages = [
        {"role": "user", "content": "駅で練習したい"},
        {"role": "assistant", "content": "切符をなくしたの？"},
        {"role": "user", "content": "はい"},
    ]

    def chat(history, max_tokens):
        assert history[0]["role"] == "system"
        prompt = history[0]["content"]
        assert "忘れ物" in prompt
        assert "単語000" not in prompt
        assert "単語199" not in prompt
        assert "単語200" not in prompt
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
    assert scored == [saved_words]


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
    if reason == "目標":
        messages = messages[:1]
    original_messages = messages.copy()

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
    assert messages == original_messages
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


def test_chat_encourages_vocabulary_after_a_reply_without_it(monkeypatch):
    replies = iter(
        [
            "駅にいるよ。",
            "駅で忘れ物を見つけたよ。",
            "八時なら駅に着くよ。",
            "うん、東口で会おうね。",
            "うん、東口で忘れ物を渡すね。",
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
        ("じゃあ、東口で会おう。", "うん、東口で忘れ物を渡すね。"),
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
    assert "修正点" in prompts[1]
    assert "相手が示した場面で話し始める" in prompts[0]
    assert "相手が示した場面で話し始める" not in prompts[2]
    assert "今回の答えに目標を使う" not in prompts[2]
    assert "今回の目標：「忘れ物」" in prompts[3]
    assert "今回の答えに目標を使う" in prompts[3]
    assert "相手の質問に答えること" in prompts[4]


def test_missing_vocabulary_on_followup_does_not_block_an_usable_reply(monkeypatch):
    reply = "何のお店か、もう一度教えてくれる？"
    responses = iter([reply, None])
    monkeypatch.setattr(
        service.llm_gateway, "chat", lambda *args, **kwargs: next(responses)
    )

    assert (
        service.chat(
            [
                {"role": "user", "content": "駅の近くに静かなお店はある？"},
                {"role": "assistant", "content": "駅の裏に静かなお店があるよ。"},
                {"role": "user", "content": "ラニスってある？"},
            ],
            JLPTLevel.N5,
            TutorRegister.CASUAL,
            TutorMode.VOCABULARY,
            "喫茶店",
            [],
        )
        == reply
    )
    assert next(responses, "exhausted") == "exhausted"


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


@pytest.mark.parametrize("quoted", ["「相談」", "『相談』", '"相談"', "“相談”"])
def test_chat_retries_quoted_vocabulary_even_when_target_is_optional(
    monkeypatch, quoted
):
    messages = [
        {"role": "user", "content": "今日はどうしたの？"},
        {"role": "assistant", "content": "ちょっと相談があるんだ。"},
        {"role": "user", "content": "何の話？"},
    ]
    prompts = []
    answer = "仕事のことだよ。"

    def respond(history, max_tokens):
        prompts.append(history[0]["content"])
        return f"{quoted}の話だよ。" if len(prompts) == 1 else answer

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    assert (
        service.chat(
            messages,
            JLPTLevel.N4,
            TutorRegister.CASUAL,
            TutorMode.VOCABULARY,
            "相談",
            [],
        )
        == answer
    )
    assert len(prompts) == 2
    assert "目標の語は「」で囲まず" in prompts[0]
    assert "目標の語を「」で囲まず" in prompts[1]


@pytest.mark.parametrize(
    ("learner", "answer", "register"),
    [
        (
            "東口で待ってるね。",
            "友達も駅で待ってるよ。すぐ行くね。",
            TutorRegister.CASUAL,
        ),
        (
            "いつ会社に来ますか？",
            "午後に着きます。田中さんも後から来ます。",
            TutorRegister.PROFESSIONAL,
        ),
    ],
)
def test_chat_accepts_third_party_waiting_and_arrival(
    monkeypatch, learner, answer, register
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
            TutorMode.EVERYDAY,
            known_words=[],
        )
        == answer
    )
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("learner", "answer", "register"),
    [
        ("東口で待ってるね。", "東口で待っててね。すぐ行くよ。", TutorRegister.CASUAL),
        (
            "東口で待ってるね。",
            "東口で待っていてね。すぐ行くよ。",
            TutorRegister.CASUAL,
        ),
        (
            "東口でお待ちしています。",
            "そのままお待ちください。すぐ向かいます。",
            TutorRegister.PROFESSIONAL,
        ),
    ],
)
def test_chat_accepts_asking_waiting_learner_to_keep_waiting(
    monkeypatch, learner, answer, register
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
            TutorMode.EVERYDAY,
            known_words=[],
        )
        == answer
    )
    assert len(calls) == 1


def test_chat_prefers_an_on_topic_answer_to_a_quoted_target(monkeypatch):
    answer = "公園で少し休もうよ。"
    replies = iter(["『遠足』っていう映画を見よう。", answer, "「遠足」はどう？"])
    monkeypatch.setattr(
        service.llm_gateway, "chat", lambda *args, **kwargs: next(replies)
    )
    assert (
        service.chat(
            [{"role": "user", "content": "公園で少し時間があるね。"}],
            JLPTLevel.N4,
            TutorRegister.CASUAL,
            TutorMode.VOCABULARY,
            "遠足",
            [],
        )
        == answer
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


@pytest.mark.parametrize(
    ("previous", "repeated"),
    [
        ("駅前に本屋があるよ！", "駅前に本屋があるよ!"),
        ("駅前に本屋があるよ。中は広いよ。", "いいね。駅前に本屋があるよ。"),
    ],
)
def test_chat_retries_a_normalized_repeat_of_its_previous_sentence(
    monkeypatch, previous, repeated
):
    answer = "その本屋なら駅からすぐだよ。"
    replies = iter([repeated, answer])
    prompts = []

    def respond(history, max_tokens):
        prompts.append(history[0]["content"])
        return next(replies)

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    assert (
        service.chat(
            [
                {"role": "user", "content": "本を買いたいな。"},
                {"role": "assistant", "content": previous},
                {"role": "user", "content": "うん。"},
            ],
            JLPTLevel.N4,
            TutorRegister.CASUAL,
            TutorMode.VOCABULARY,
            "本屋",
            [],
        )
        == answer
    )
    assert len(prompts) == 2
    assert "前の自分の返事を繰り返さず、話題を少し前に進める" in prompts[1]


@pytest.mark.parametrize(
    ("register", "previous", "draft", "answer"),
    [
        (
            TutorRegister.CASUAL,
            "駅前の店はどう？",
            "歩いて五分だよ。行ってみる？",
            "歩いて五分だよ。",
        ),
        (
            TutorRegister.PROFESSIONAL,
            "駅前のお店はどうですか。",
            "歩いて五分です。行ってみませんか。",
            "歩いて五分です。",
        ),
        (
            TutorRegister.CASUAL,
            "この近くにもあるかな",
            "そっちなら五分だよ。少し遠いかも？",
            "そっちなら五分だよ。",
        ),
        (
            TutorRegister.CASUAL,
            "駅から近いか？",
            "歩ける距離だよ。少し遠いかな？",
            "歩ける距離だよ。",
        ),
    ],
)
def test_chat_coaches_against_consecutive_question_endings(
    monkeypatch, register, previous, draft, answer
):
    replies = iter([draft, answer])
    prompts = []

    def respond(history, max_tokens):
        prompts.append(history[0]["content"])
        return next(replies)

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    assert (
        service.chat(
            [
                {"role": "user", "content": "本を買えるところはある？"},
                {"role": "assistant", "content": previous},
                {"role": "user", "content": "駅から何分ぐらい？"},
            ],
            JLPTLevel.N4,
            register,
            TutorMode.EVERYDAY,
            known_words=[],
        )
        == answer
    )
    assert len(prompts) == 2
    assert "前の返事で質問したので" in prompts[0]
    assert "修正点：質問で終わらず、感想や提案で会話をつなぐ" in prompts[1]


def test_chat_allows_a_question_after_a_reply_ending_in_a_statement(monkeypatch):
    reply = "その店なら駅の前だよ。先に本を買う？"
    prompts = []

    def respond(history, max_tokens):
        prompts.append(history[0]["content"])
        return reply

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    assert (
        service.chat(
            [
                {"role": "user", "content": "本を買いたいな。"},
                {
                    "role": "assistant",
                    "content": "どの店がいい？駅の前にもお店があるよ。",
                },
                {"role": "user", "content": "駅の近くがいいな。"},
            ],
            JLPTLevel.N4,
            TutorRegister.CASUAL,
            TutorMode.EVERYDAY,
            known_words=[],
        )
        == reply
    )
    assert len(prompts) == 1
    assert "前の返事で質問したので" not in prompts[0]


def test_chat_prefers_moving_forward_to_repeating_the_target(monkeypatch):
    repetition = "駅の近くにお店があるよ。本屋なんだ。"
    suggestion = "駅の東口を出るとすぐだよ。"
    replies = iter([repetition, suggestion, repetition])
    monkeypatch.setattr(
        service.llm_gateway, "chat", lambda *args, **kwargs: next(replies)
    )
    assert (
        service.chat(
            [
                {"role": "user", "content": "本を買いたいな。"},
                {"role": "assistant", "content": "駅の近くにお店があるよ。"},
                {"role": "user", "content": "うん。"},
            ],
            JLPTLevel.N4,
            TutorRegister.CASUAL,
            TutorMode.VOCABULARY,
            "本屋",
            [],
        )
        == suggestion
    )


@pytest.mark.parametrize(
    "question",
    ["どの色が似合うかな？", "どの色が似合う", "何色にするの", "青も似合うか"],
)
def test_chat_retries_opening_with_another_question_instead_of_an_answer(
    monkeypatch, question
):
    answer = "青がいいと思うよ。"
    replies = iter(["水色は好き？青もいいと思うよ。", answer])
    prompts = []

    def respond(history, max_tokens):
        prompts.append(history[0]["content"])
        return next(replies)

    monkeypatch.setattr(service.llm_gateway, "chat", respond)
    assert (
        service.chat(
            [{"role": "user", "content": question}],
            JLPTLevel.N5,
            TutorRegister.CASUAL,
            TutorMode.EVERYDAY,
            known_words=[],
        )
        == answer
    )
    assert len(prompts) == 2
    assert "意味が明らかなら、一文目で質問に具体的に答える" in prompts[1]


@pytest.mark.parametrize(
    "statement",
    [
        "どこかに置いた",
        "何を買うか決めた",
        "どうしても行きたい",
        "それは私の",
        "そうか",
    ],
)
def test_statement_is_not_mistaken_for_a_spoken_question(statement):
    assert not service._looks_like_learner_question(statement)


@pytest.mark.parametrize(
    "question",
    [
        "どこに置いた",
        "いつ行く",
        "どうしたらいい",
        "これですか",
        "行きますか",
        "いつでしょうか",
    ],
)
def test_spoken_question_markers_without_punctuation(question):
    assert service._looks_like_learner_question(question)


def test_chat_can_still_return_a_needed_clarification(monkeypatch):
    clarification = "どの服のこと？"
    monkeypatch.setattr(
        service.llm_gateway, "chat", lambda *args, **kwargs: clarification
    )
    assert (
        service.chat(
            [{"role": "user", "content": "それには何色がいいかな？"}],
            JLPTLevel.N5,
            TutorRegister.CASUAL,
            TutorMode.EVERYDAY,
            known_words=[],
        )
        == clarification
    )
