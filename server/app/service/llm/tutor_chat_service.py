import re
from itertools import pairwise
from unicodedata import name, normalize

from fugashi.fugashi import UnidicNode

from app.gateway.llm import llm_gateway
from app.model.llm.tutor_chat import (
    ChatRole,
    JLPTLevel,
    TutorMessage,
    TutorMode,
    TutorRegister,
)
from app.module.dictionary_module import wakati
from app.module.logging_module import logger
from app.service import word_service
from app.service.llm import tutor_vocabulary_service
from app.util.exceptions import ServiceError

_LEVELS = {
    JLPTLevel.N5: "基本の助詞と動詞の形、身近な言葉を使う。ひらがな・カタカナを中心に、基本的な漢字だけを使う。",
    JLPTLevel.N4: "短い文を基本的なつなぎ方で組み立て、よく使う動詞の形、日常の言葉、初級の漢字を使う。",
    JLPTLevel.N3: "理由や比較を表す中級の文法、日常でよく使う抽象的な言葉、中級の漢字まで使ってよい。",
    JLPTLevel.N2: "中上級の文法や慣用表現、細かな意味の違いがある言葉、幅広い常用漢字を場面に合わせて使ってよい。",
    JLPTLevel.N1: "高度な文法、細かなニュアンスのある言葉、難しい漢字も、会話で自然な場合に限って使ってよい。",
}
_REGISTERS = {
    TutorRegister.CASUAL: (
        "友達として、すべての返事を自然なタメ口にする。普通形や「〜だよ」「〜かな」「〜の？」などを使い、"
        "です・ます調や敬語は使わない。「おっしゃる」などの尊敬語も使わない。"
    ),
    TutorRegister.PROFESSIONAL: (
        "仕事相手として、すべての返事を自然なです・ます調にする。場面に合う仕事の言い方や敬語を使い、"
        "タメ口は使わない。"
    ),
}
_MODES = {
    TutorMode.EVERYDAY: (
        "日常会話の練習。希望の場面があればその場面で話す。なければ、学習者が練習したい内容に合わせて場面を作る。"
    ),
    TutorMode.VOCABULARY: (
        "目標の単語は、場面に合う自分のせりふの中で使う。別の言葉に言い換えない。"
    ),
    TutorMode.GRAMMAR: (
        "文法を一つ練習する。自然な場面の中で使い方を示す。"
        "目標の文法は、場面に合う自分のせりふの中で使う。"
        "「〜」には文脈に合う語を正しく活用して入れ、別の文法で代用しない。"
    ),
}
_KNOWN_WORD_LIMIT = 200
_MAX_ATTEMPTS = 3
_MAX_REPLY_LENGTH = 260
_MAX_SENTENCES = 4
_SENTENCE_BREAK = re.compile(r"[。!?]+|\.(?![a-zA-Z0-9])")
_THINK_TAG = re.compile(r"<\s*/?\s*think\b", re.IGNORECASE)
_SPEAKER_LABEL = re.compile(
    r"(?:^|[。!?\n])\s*(?:[-*]\s*)?(?:\*\*|__)?"
    r"(?:学習者|先生|教師|チューター|生徒|ユーザー|アシスタント|"
    r"learner|tutor|user|assistant|[A-Z])(?:\*\*|__)?\s*:",
    re.IGNORECASE,
)
_POLITE_END = re.compile(
    r"(?:です|ます|ません|でした|ました|でしょう|ましょう|ください(?:ませ)?)"
    r"(?:かね|よね|か|ね|よ|な)?$"
)
_POLITE_CLAUSE = re.compile(
    r"(?:です|ます|ません|でした|ました)(?=け[どれ]|から|ので|が(?:[、,\s]|$))"
)
_KEIGO = re.compile(r"おっしゃ|仰[るらりっ]|ございま|いたしま|致しま|いらっしゃ")
_CASUAL_ENDINGS = (("だ", "よ"), ("だ", "ね"), ("じゃん",), ("か", "な"), ("っけ",))
_QUESTION_SENTENCE = re.compile(r"([^。!?\n]+)([。!?]*)")
_QUESTION_END = re.compile(r"(?:ですか|ますか|ませんか|でしょうか|かな|だっけ)$")
_QUESTION_CONTENT_POS = {"名詞", "代名詞", "動詞", "形容詞", "形状詞", "副詞"}
_CLOCK_TIME = re.compile(
    r"(?:[0-9]+|[〇零一二三四五六七八九十]+)時(?:半|[0-9一二三四五六七八九十]+分)?"
)
_ECHO_CORRECTION = "学習者の質問や表現を繰り返さず、会話相手として自分の立場から具体的に答えてください。"
_TARGET_CORRECTION = "指定された目標を正しい形で会話に入れる"


def _target_core(target: str) -> str:
    return normalize("NFKC", target).strip().lstrip("〜~").rstrip("!?。").strip()


def _latin_tokens(text: str) -> set[str]:
    latin_only = "".join(
        char if char.isdecimal() or name(char, "").startswith("LATIN ") else " "
        for char in text
    )
    return {token.casefold() for token in latin_only.split() if not token.isdecimal()}


def _grammar_key(nodes: list[UnidicNode]) -> tuple[str, ...]:
    return tuple(
        (
            "た"
            if node.feature.cType == "助動詞-タ"
            else (node.feature.orthBase or node.surface)
        )
        for node in nodes
        if not (
            node.feature.pos1 == "助動詞" and node.surface in {"ます", "まし", "です"}
        )
    )


def _contains_target(reply: str, mode: TutorMode, core: str) -> bool:
    if not core:
        return True
    if mode == TutorMode.VOCABULARY:
        if core.casefold() in reply.casefold():
            return True
        target_nodes = wakati(core)
        if not target_nodes or target_nodes[-1].feature.pos1 not in {"動詞", "形容詞"}:
            return False
        target = tuple(node.feature.orthBase for node in target_nodes)
        words = tuple(node.feature.orthBase for node in wakati(reply))
    elif core.startswith("てもいい"):
        nodes = wakati(reply)
        return any(
            node.surface in {"て", "で"}
            and prev.feature.pos1 == "動詞"
            and (prev.feature.cForm or "").startswith("連用形")
            and "".join(part.surface for part in nodes[index:]).startswith(
                node.surface + core[1:]
            )
            for index, (prev, node) in enumerate(pairwise(nodes), start=1)
        )
    else:
        target = _grammar_key(wakati(core))
        words = _grammar_key(wakati(reply))
    return bool(target) and any(
        words[index : index + len(target)] == target for index in range(len(words))
    )


def _has_humble_verb(reply: str) -> bool:
    nodes = wakati(reply)
    return any(
        prefix.surface == "お"
        and prefix.feature.pos1 == "接頭辞"
        and stem.feature.pos1 == "動詞"
        and (stem.feature.cForm or "").startswith("連用形")
        and helper.feature.orthBase in {"する", "いたす"}
        for prefix, stem, helper in zip(nodes, nodes[1:], nodes[2:])
    )


def _question_keys(text: str) -> list[set[str]]:
    questions = []
    for fragment, punctuation in _QUESTION_SENTENCE.findall(text):
        fragment = fragment.strip()
        if "?" not in punctuation and not _QUESTION_END.search(fragment):
            continue
        words = [
            node.feature.orthBase or node.surface
            for node in wakati(fragment)
            if node.feature.pos1 in _QUESTION_CONTENT_POS and node.surface != "そう"
        ]
        key = {
            part
            for word in words
            for part in (
                ("何", word[1:]) if word.startswith("何") and len(word) > 1 else (word,)
            )
        }
        if key:
            questions.append(key)
    return questions


def _mirrors_learner(reply: str, learner_turn: str) -> bool:
    learner = normalize("NFKC", learner_turn).strip()
    if reply.rstrip("。!?") == learner.rstrip("。!?"):
        return True
    questions = _question_keys(reply)
    if not questions:
        return False
    learner_questions = _question_keys(learner)
    first = _QUESTION_SENTENCE.match(reply)
    if "何時" in learner and first and _CLOCK_TIME.search(first[1]):
        first_question = _question_keys(_CLOCK_TIME.sub("何時", first[0]))
        if first_question:
            for asked in learner_questions:
                if len(asked) >= 3 and {"何", "時"} <= asked <= first_question[0]:
                    return True
    for asked in learner_questions:
        for repeated in questions:
            shared = len(asked & repeated)
            if asked == repeated or (
                shared >= 3 and 4 * shared >= 3 * len(asked | repeated)
            ):
                return True
    return False


def _violations(
    reply: str,
    register: TutorRegister,
    mode: TutorMode,
    target_core: str,
    allowed_latin: set[str],
    learner_turn: str,
) -> tuple[list[str], list[str]]:
    reply = normalize("NFKC", reply).strip()
    if not reply:
        return ["空の返事にしない"], []
    hard = []
    if _mirrors_learner(reply, learner_turn):
        hard.append(_ECHO_CORRECTION)
    if _THINK_TAG.search(reply):
        hard.append("思考過程やタグを書かない")
    if _latin_tokens(reply) - allowed_latin:
        hard.append("学習者が使っていない英語やローマ字を混ぜない")
    if not re.search(r"[ぁ-ゖァ-ヺ一-龯]", reply):
        hard.append("日本語の会話文で返す")
    if _SPEAKER_LABEL.search(reply):
        hard.append("台本や役名を書かない")
    if hard:
        return hard, []
    soft = []
    sentences = [
        fragment.strip()
        for fragment in _SENTENCE_BREAK.split(reply)
        if fragment.strip(' \t\n」』"”')
    ]
    if len(reply) > _MAX_REPLY_LENGTH or len(sentences) > _MAX_SENTENCES:
        soft.append("短く一、二文で返す")
    clauses = [
        clause.rstrip(' \t」』"”')
        for sentence in sentences
        for clause in re.split(r"[、,;\n]", sentence)
    ]
    if register == TutorRegister.CASUAL:
        if (
            _KEIGO.search(reply)
            or _POLITE_CLAUSE.search(reply)
            or any(_POLITE_END.search(clause) for clause in clauses)
            or _has_humble_verb(reply)
        ):
            soft.append("です・ます調や敬語を使わず、タメ口で返す")
    else:
        has_polite_form = _POLITE_CLAUSE.search(reply) or any(
            _POLITE_END.search(clause) for clause in clauses
        )
        has_casual_ending = False
        for clause in clauses:
            if clause.endswith(("だよね", "じゃんね")):
                has_casual_ending = True
                break
            surfaces = tuple(node.surface for node in wakati(clause))
            if any(surfaces[-len(end) :] == end for end in _CASUAL_ENDINGS):
                has_casual_ending = True
                break
        if not has_polite_form or has_casual_ending:
            soft.append("タメ口を使わず、です・ます調で返す")
    if target_core and not _contains_target(reply, mode, target_core):
        soft.append(_TARGET_CORRECTION)
    return [], soft


def build_system_prompt(
    jlpt_level: JLPTLevel,
    register: TutorRegister,
    mode: TutorMode,
    target_item: str | None,
    known_words: list[str] | None,
    *,
    opening: bool = True,
    required_target: bool = True,
    partner_name: str | None = None,
) -> str:
    words = word_service.get_ignore_list() if known_words is None else known_words
    snapshot = sorted(words)[:_KNOWN_WORD_LIMIT]
    parts = [
        (
            "あなたは学習者の日本語の会話相手。英語やローマ字を混ぜず、自然な日本語で短く一、二文だけ返す。"
            "相手の立場になって話さない。相手のしたことを自分のしたこととして言わない。"
            "質問にはまず自分の立場から具体的に答える。時間・場所・意見・許可を聞かれたら、その内容に答える。"
            "質問をそのまま聞き返さない。次の質問が必要なら、答えた後に会話を進める別の質問をする。"
        ),
    ]
    parts += [
        (
            "自分が相手のいる場所へ向かうときは「行く」。「来る？」と聞かれても自分の移動は「行く」で答える。"
            "相手が「待ってるね」と言ったら、待つのは相手。"
            "相手の言葉を繰り返さず、自分がどうするかを答える。"
            "自分の役のせりふだけを書く。台本、役名、解説、思考過程は書かない。"
            "学習者の発言や目標にある名前や用語は元の表記で使ってよい。"
        ),
        f"学習者の日本語力：JLPT {jlpt_level}。{_LEVELS[jlpt_level]}",
        _REGISTERS[register],
        _MODES[mode],
        (
            "会話相手になりきり、最初の一言からその場のせりふだけを話す。"
            "練習の案内や目標、場面の説明はしない。"
            "学習者が変えたいと言わない限り、前のやり取りで決まった場所や状況を変えない。"
            "続きでは同じ場面で、それまでの出来事を踏まえて話す。"
            "このレベルまでのよく使う語彙と文法は知っているものとして使う。"
            "あまり使わない語は必要なときだけ、二語くらいまでにする（N+1）。"
            "練習の目標は別に、会話の流れに合うところで使う。"
        ),
    ]
    if partner_name:
        parts.append(
            f"あなたの名前は「{partner_name}」。名前を聞かれたり自己紹介したりするときは「{partner_name}」と名乗る。"
        )
    if snapshot:
        parts.append(
            "知っている語："
            + "、".join(snapshot)
            + "。リストにない語も、このレベルでよく使うなら使ってよい。"
        )
    if mode != TutorMode.EVERYDAY:
        parts.append(
            f"今回の目標：「{target_item}」"
            if target_item
            else "すでに出てきた目標があれば同じものを使い続ける。なければ、学習者のレベルに合う目標を一つ選ぶ。"
        )
    if mode != TutorMode.EVERYDAY:
        if opening:
            parts.append(
                "最初は、場所とそこで起きたことが伝わるせりふで話し始める。"
                "学習者に希望の場面がなければ、目標に合う具体的な場所を選ぶ。"
                "どこで練習するかを相談せず、その場所で自分が見たことやしたことを言う。"
                "学習者が名乗っていない名前で呼ばない。"
            )
            if target_item and required_target:
                parts.append(
                    f"最初の返事で「{target_item}」を会話のせりふとして実際に使う。"
                    "練習する言葉として紹介するのではなく、その場での行動や提案に自然に入れる。"
                )
        parts.append(
            "質問への答えを先に言う。学習者が目標を言わなくても、会話全体で自然に使い直す。"
            "目標を無理に足したり繰り返したりしない。"
        )
        if target_item and required_target and not opening:
            parts.append(
                f"次の返事では「{target_item}」を、答えか場面に合う行動や提案に使う。"
            )
        elif target_item and not required_target:
            parts.append(
                "前の返事で目標を使ったので、今回は目標なしで答えてもよい。"
                "何時に来られるか聞かれたら、自分が行ける時刻を疑問形にせず伝える。"
            )
    return "\n".join(parts)


def chat(
    messages: list[TutorMessage],
    jlpt_level: JLPTLevel,
    register: TutorRegister,
    mode: TutorMode,
    target_item: str | None = None,
    known_words: list[str] | None = None,
    max_tokens: int = 1000,
    partner_name: str | None = None,
) -> str:
    target_core = (
        _target_core(target_item) if target_item and mode != TutorMode.EVERYDAY else ""
    )
    previous_reply = next(
        (
            message["content"]
            for message in reversed(messages)
            if message["role"] == ChatRole.ASSISTANT
        ),
        None,
    )
    if (
        target_core
        and previous_reply is not None
        and _contains_target(normalize("NFKC", previous_reply), mode, target_core)
    ):
        target_core = ""
    words = list(word_service.get_ignore_list()) if known_words is None else known_words
    system_prompt = build_system_prompt(
        jlpt_level,
        register,
        mode,
        target_item,
        words,
        opening=previous_reply is None,
        required_target=bool(target_core),
        partner_name=partner_name,
    )
    allowed_latin = _latin_tokens(normalize("NFKC", target_item or ""))
    allowed_latin.update(_latin_tokens(normalize("NFKC", partner_name or "")))
    learner_messages = []
    for message in messages:
        if message["role"] == ChatRole.USER:
            learner_messages.append(message["content"])
            allowed_latin.update(_latin_tokens(normalize("NFKC", message["content"])))

    prompt = system_prompt
    best_usable: (
        tuple[tuple[bool, int, int], str, tutor_vocabulary_service.NPlusOneAnalysis]
        | None
    ) = None
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        history = [
            {"role": "system", "content": prompt},
            *(
                {"role": message["role"], "content": message["content"]}
                for message in messages
            ),
        ]
        response = llm_gateway.chat(history, max_tokens=max_tokens)
        if response is None:
            if best_usable is None:
                raise ServiceError("LLM provider returned no tutor response.")
            break
        hard, soft = _violations(
            response,
            register,
            mode,
            target_core,
            allowed_latin,
            messages[-1]["content"],
        )
        if not hard:
            vocabulary = tutor_vocabulary_service.analyze_n_plus_one(
                response, words, learner_messages, target_item, jlpt_level
            )
            excess = 0
            if not vocabulary.is_n_plus_one:
                excess = len(vocabulary.unknown_words) - vocabulary.max_new_words
                unknown = "、".join(vocabulary.unknown_words[:5])
                soft.append(
                    f"あまり使わない語（{unknown}）を減らし、このレベルでよく使う言葉で自然に答える"
                )
            if not soft:
                _log_vocabulary(vocabulary)
                return response
            score = (_TARGET_CORRECTION in soft, len(soft) + max(0, excess - 1), excess)
            if best_usable is None or score < best_usable[0]:
                best_usable = score, response, vocabulary
        violations = hard or soft
        logger.info(
            "%s tutor reply %s/%s: %s",
            "Rejected" if hard else "Usable with pedagogical issues",
            attempt,
            _MAX_ATTEMPTS,
            "、".join(violations),
        )
        prompt = (
            system_prompt
            + "\n直前の返事は使わず、学習者の最後の発言に答え直す。修正点："
            + "。".join(reason.rstrip("。") for reason in violations)
            + "。"
            + (f"今回の目標は「{target_item}」。" if target_core else "")
            + "直した会話のせりふだけを返す。"
        )
    if best_usable is not None:
        logger.info(
            "Returning best usable tutor reply with pedagogical score %s after %s attempt(s)",
            best_usable[0][1],
            attempt,
        )
        _log_vocabulary(best_usable[2])
        return best_usable[1]
    logger.warning(
        "Tutor reply quality checks exhausted after %s attempts", _MAX_ATTEMPTS
    )
    raise ServiceError("Tutor reply did not meet quality checks after retries.")


def _log_vocabulary(
    vocabulary: tutor_vocabulary_service.NPlusOneAnalysis,
) -> None:
    logger.info(
        "Tutor vocabulary: known_used=%s level_familiar_used=%s unknown_words=%s max_new_words=%s is_n_plus_one=%s",
        vocabulary.known_used,
        vocabulary.level_familiar_used,
        vocabulary.unknown_words,
        vocabulary.max_new_words,
        vocabulary.is_n_plus_one,
    )
