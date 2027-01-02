import re
from itertools import pairwise
from unicodedata import name, normalize

from app.gateway.llm import llm_gateway
from app.model.llm.tutor_chat import (
    ChatRole,
    JLPTLevel,
    TutorMessage,
    TutorMode,
    TutorRegister,
)
from app.model.morphology.morph_token import MorphToken
from app.module import gateway_module
from app.module.logging_module import logger
from app.service import word_service
from app.service.llm import tutor_vocabulary_service
from app.util.exceptions import ServiceError

_LEVELS = {
    JLPTLevel.N5: "基本の文法と身近な言葉",
    JLPTLevel.N4: "初級の文法と日常の言葉",
    JLPTLevel.N3: "中級の日常会話",
    JLPTLevel.N2: "中上級の自然な表現",
    JLPTLevel.N1: "場面に合う幅広い表現",
}
_REGISTERS = {
    TutorRegister.CASUAL: "友達として、です・ます調や敬語は使わない。",
    TutorRegister.PROFESSIONAL: "仕事相手として、です・ます調で話す。タメ口は使わない。",
}
_MODES = {
    TutorMode.EVERYDAY: "希望の場面があればその場面で話す。",
    TutorMode.VOCABULARY: "目標の単語は、場面に合う形で使う。",
    TutorMode.GRAMMAR: "目標の文法は、場面に合う形に正しく活用して使う。",
}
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
_INTERROGATIVES = {
    "何",
    "何時",
    "何色",
    "いつ",
    "どこ",
    "どちら",
    "誰",
    "だれ",
    "どう",
    "どうして",
    "なぜ",
    "どの",
    "どんな",
    "いくつ",
    "いくら",
}
_PREDICATE_POS = {"動詞", "形容詞", "形状詞", "助動詞"}
_QUESTION_CONTENT_POS = {"名詞", "代名詞", "動詞", "形容詞", "形状詞", "副詞"}
_CLOCK_TIME = re.compile(
    r"(?:[0-9]+|[〇零一二三四五六七八九十]+)時(?:半|[0-9一二三四五六七八九十]+分)?"
)
_ECHO_CORRECTION = "学習者の質問や表現を繰り返さず、会話相手として自分の立場から具体的に答えてください。"
_REPEAT_CORRECTION = "前の自分の返事を繰り返さず、話題を少し前に進める"
_QUESTION_LOOP_CORRECTION = "質問で終わらず、感想や提案で会話をつなぐ"
_ANSWER_FIRST_CORRECTION = "意味が明らかなら、一文目で質問に具体的に答える"
_TARGET_CORRECTION = "指定された目標を正しい形で会話に入れる"
_QUOTED_TARGET_CORRECTION = "目標の語を「」で囲まず、ふつうの会話の言葉として自然に使う"
_QUOTED_SPAN = re.compile(r'「([^」]+)」|『([^』]+)』|"([^"]+)"|“([^”]+)”')


def _target_core(target: str) -> str:
    return normalize("NFKC", target).strip().lstrip("〜~").rstrip("!?。").strip()


def _latin_tokens(text: str) -> set[str]:
    latin_only = "".join(
        char if char.isdecimal() or name(char, "").startswith("LATIN ") else " "
        for char in text
    )
    return {token.casefold() for token in latin_only.split() if not token.isdecimal()}


def _grammar_key(nodes: list[MorphToken]) -> tuple[str, ...]:
    return tuple(
        (
            "た"
            if node.inflection_type == "助動詞-タ"
            else (node.base_form or node.surface)
        )
        for node in nodes
        if not (
            node.part_of_speech == "助動詞" and node.surface in {"ます", "まし", "です"}
        )
    )


def _contains_target(reply: str, mode: TutorMode, core: str) -> bool:
    if not core:
        return True
    if mode == TutorMode.VOCABULARY:
        if core.casefold() in reply.casefold():
            return True
        target_nodes = gateway_module.morphology_gateway.tokenize(core)
        if not target_nodes or target_nodes[-1].part_of_speech not in {
            "動詞",
            "形容詞",
        }:
            return False
        target = tuple(node.base_form for node in target_nodes)
        words = tuple(
            node.base_form for node in gateway_module.morphology_gateway.tokenize(reply)
        )
    elif core.startswith("てもいい"):
        nodes = gateway_module.morphology_gateway.tokenize(reply)
        return any(
            node.surface in {"て", "で"}
            and prev.part_of_speech == "動詞"
            and (prev.inflection_form or "").startswith("連用形")
            and "".join(part.surface for part in nodes[index:]).startswith(
                node.surface + core[1:]
            )
            for index, (prev, node) in enumerate(pairwise(nodes), start=1)
        )
    else:
        target = _grammar_key(gateway_module.morphology_gateway.tokenize(core))
        words = _grammar_key(gateway_module.morphology_gateway.tokenize(reply))
    return bool(target) and any(
        words[index : index + len(target)] == target for index in range(len(words))
    )


def _has_humble_verb(reply: str) -> bool:
    nodes = gateway_module.morphology_gateway.tokenize(reply)
    return any(
        prefix.surface == "お"
        and prefix.part_of_speech == "接頭辞"
        and stem.part_of_speech == "動詞"
        and (stem.inflection_form or "").startswith("連用形")
        and helper.base_form in {"する", "いたす"}
        for prefix, stem, helper in zip(nodes, nodes[1:], nodes[2:])
    )


def _question_keys(text: str) -> list[set[str]]:
    questions = []
    for fragment, punctuation in _QUESTION_SENTENCE.findall(text):
        fragment = fragment.strip()
        if "?" not in punctuation and not _QUESTION_END.search(fragment):
            continue
        words = [
            node.base_form or node.surface
            for node in gateway_module.morphology_gateway.tokenize(fragment)
            if node.part_of_speech in _QUESTION_CONTENT_POS and node.surface != "そう"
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


def _quotes_target(reply: str, core: str) -> bool:
    return bool(core) and any(
        (part or "").strip().casefold() == core.casefold()
        for match in _QUOTED_SPAN.finditer(reply)
        for part in match.groups()
    )


def _ends_with_question(reply: str) -> bool:
    ending = normalize("NFKC", reply).rstrip("。.! \t\n")
    if ending.endswith("?") or _QUESTION_END.search(ending):
        return True
    if not ending.endswith(("の", "か")):
        return False
    nodes = gateway_module.morphology_gateway.tokenize(ending)
    return (
        len(nodes) >= 2
        and nodes[-1].surface in {"の", "か"}
        and nodes[-1].part_of_speech == "助詞"
        and nodes[-2].part_of_speech in _PREDICATE_POS
    )


def _looks_like_learner_question(turn: str) -> bool:
    fragments = _QUESTION_SENTENCE.findall(normalize("NFKC", turn))
    if any(
        _ends_with_question(fragment + punctuation)
        for fragment, punctuation in fragments
    ):
        return True
    if not fragments:
        return False
    last, _ = fragments[-1]
    surfaces = [
        node.surface for node in gateway_module.morphology_gateway.tokenize(last)
    ]
    if not surfaces or surfaces[-1] in {"ね", "よ", "さ", "ぞ"}:
        return False
    for index, surface in enumerate(surfaces):
        if surface not in _INTERROGATIVES:
            continue
        following = surfaces[index + 1 :]
        if "か" in following or "".join(following).startswith(("も", "でも", "しても")):
            continue
        return True
    return False


def _violations(
    reply: str,
    register: TutorRegister,
    mode: TutorMode,
    target_core: str,
    allowed_latin: set[str],
    learner_turn: str,
    *,
    previous_reply: str | None,
    required_target: bool,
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
    first_sentence = _QUESTION_SENTENCE.match(reply)
    if (
        first_sentence
        and _ends_with_question(first_sentence[0])
        and _looks_like_learner_question(learner_turn)
    ):
        soft.append(_ANSWER_FIRST_CORRECTION)
    sentences = [
        fragment.strip()
        for fragment in _SENTENCE_BREAK.split(reply)
        if fragment.strip(' \t\n」』"”')
    ]
    if previous_reply is not None:
        previous_sentences = {
            fragment.strip()
            for fragment in _SENTENCE_BREAK.split(normalize("NFKC", previous_reply))
        }
        if previous_sentences.intersection(sentences):
            soft.append(_REPEAT_CORRECTION)
        if _ends_with_question(previous_reply) and _ends_with_question(reply):
            soft.append(_QUESTION_LOOP_CORRECTION)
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
            surfaces = tuple(
                node.surface
                for node in gateway_module.morphology_gateway.tokenize(clause)
            )
            if any(surfaces[-len(end) :] == end for end in _CASUAL_ENDINGS):
                has_casual_ending = True
                break
        if not has_polite_form or has_casual_ending:
            soft.append("タメ口を使わず、です・ます調で返す")
    if _quotes_target(reply, target_core):
        soft.append(_QUOTED_TARGET_CORRECTION)
    if required_target and not _contains_target(reply, mode, target_core):
        soft.append(_TARGET_CORRECTION)
    return [], soft


def build_system_prompt(
    jlpt_level: JLPTLevel,
    register: TutorRegister,
    mode: TutorMode,
    target_item: str | None,
    *,
    opening: bool = True,
    required_target: bool = True,
    previous_ended_with_question: bool = False,
    partner_name: str | None = None,
) -> str:
    parts = [
        "親しみのある会話相手。解説せず、自然な日本語で一、二文。",
        "相手の話題に沿い、質問にはまず具体的に答える。時刻・場所・役割を保つ。聞いていない話を既出にしない。",
        "質問ばかりせず、相づちだけなら今の話題で新しい提案を一つ。",
        "場面・口調・レベルに合う、よく使う表現だけ。無理に入れたり作ったりしない。",
        "学習者の予定や行動を自分のこととして話さない。",
        "意味が曖昧なら、分からない部分だけを短く聞き返す。",
        f"JLPT {jlpt_level}：{_LEVELS[jlpt_level]}を使い、難しい語は二語まで（N+1）。",
        _REGISTERS[register],
        _MODES[mode],
    ]
    if partner_name:
        parts.append(
            f"あなたの名前は「{partner_name}」。名前を聞かれたり自己紹介したりするときは「{partner_name}」と名乗る。"
        )
    if opening:
        parts.append(
            "相手が示した場面で話し始める。なければ二人に関わる場面を一つ選ぶ。"
        )
    if mode != TutorMode.EVERYDAY:
        if target_item:
            parts.append(f"今回の目標：「{target_item}」")
            if required_target:
                parts.append("流れに沿って今回の答えに目標を使う。")
        else:
            parts.append("既出の目標を使い続ける。なければ目標を一つ選ぶ。")
        parts.append(
            "目標の語は「」で囲まず、ふつうの会話の中で自然に使い直す。"
            "聞き返すときは目標を使わなくてよい。"
        )
    if not opening and previous_ended_with_question:
        parts.append("前の返事で質問したので、今回は答えや提案で言い切る。")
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
    opening = previous_reply is None
    required_target = bool(target_core) and (
        previous_reply is None
        or _quotes_target(normalize("NFKC", previous_reply), target_core)
        or not _contains_target(normalize("NFKC", previous_reply), mode, target_core)
    )
    words = list(word_service.get_ignore_list()) if known_words is None else known_words
    system_prompt = build_system_prompt(
        jlpt_level,
        register,
        mode,
        target_item,
        opening=opening,
        required_target=required_target,
        previous_ended_with_question=previous_reply is not None
        and _ends_with_question(previous_reply),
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
        tuple[
            tuple[int, bool, bool, int, int],
            str,
            tutor_vocabulary_service.NPlusOneAnalysis,
        ]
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
            previous_reply=previous_reply,
            required_target=required_target,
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
            score = (
                sum(
                    reason in soft
                    for reason in (
                        _REPEAT_CORRECTION,
                        _QUESTION_LOOP_CORRECTION,
                        _ANSWER_FIRST_CORRECTION,
                    )
                ),
                _QUOTED_TARGET_CORRECTION in soft,
                _TARGET_CORRECTION in soft,
                len(soft) + max(0, excess - 1),
                excess,
            )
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
            + "\n前の案は使わず、学習者の発言を受けて会話を続ける。修正点："
            + "。".join(reason.rstrip("。") for reason in violations)
            + "。"
            + (
                f"自然に使えるなら目標の「{target_item}」を入れる。"
                "相手の質問に答えること、話のつじつま、必要な聞き返しを優先する。"
                if _TARGET_CORRECTION in soft
                else ""
            )
            + "直した会話のせりふだけを返す。"
        )
    if best_usable is not None:
        logger.info(
            "Returning best usable tutor reply with pedagogical score %s after %s attempt(s)",
            best_usable[0][3],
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
