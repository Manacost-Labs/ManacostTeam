"""Падеж английского названия в русском тексте и склонение русской замены.

Автозамена `text_gates` подставляет русское название только там, где падеж
следует из устойчивого правила, а название склоняется надёжно:

- предлог одного падежа прямо перед названием («с Battlecry» — творительный,
  «без Taunt» — родительный). У «в», «на», «за», «под» два падежа: падеж
  не определён. «С» после глаголов вроде «начинать», «снять» значит «от»
  (родительный), поэтому там тоже не определён;
- начало строки (абзац, пункт списка, заголовок, жирный в начале), начало
  предложения, место после двоеточия или тире — именительный, если дальше
  не идёт глагол, при котором название — дополнение («Taunt держите»), или
  глагол с другим числом или родом («Groundbreaker получил» при русском
  «Землекрушительница»);
- однородные названия через «и», «или» или «/» берут падеж первого; запятая
  связывает только в перечне с союзом дальше («A, B и C»), иначе («с A, B
  держите») каждое название решается отдельно.

Склонение — pymorphy3. Слово склоняется надёжно, если все его разборы в
именительном падеже дают одну форму. Многословное название: прилагательные
согласуются с первым существительным, слова после него остаются как есть,
если это зависимые слова (родительный падеж, предложная группа, латиница);
слово с заглавной буквы после главного (прозвище, фамилия: «Балинда Каменный
Очаг», «Сайлас Новолуний») и несловарное слово через дефис («Бес-иллюзионист»)
не склоняются надёжно. Тогда замены нет, слово остаётся нарушением
`latin_in_body`, и его переписывает переплавка.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

CASE_NAMES = {
    "nomn": "именительный",
    "gent": "родительный",
    "datv": "дательный",
    "accs": "винительный",
    "ablt": "творительный",
    "loct": "предложный",
}

# Предлоги одного падежа. «по» + дательный («по Glambot»); винительный
# («по колено») и предложный («по приезде») — обороты не с названиями карт.
PREPOSITIONS = {
    **dict.fromkeys(
        "без безо для от ото до у из изо из-за из-под после против вместо кроме среди "
        "около возле ради вокруг мимо вне внутри вдоль".split(),
        "gent",
    ),
    **dict.fromkeys("к ко по благодаря вопреки навстречу согласно".split(), "datv"),
    **dict.fromkeys("про через сквозь".split(), "accs"),
    **dict.fromkeys("с со над надо перед передо между".split(), "ablt"),
    **dict.fromkeys("о об обо при".split(), "loct"),
}
# «с» в значении «от»: «начинать с …», «снять с …» — родительный
_FROM_BEFORE_S = frozenset(
    "начинать начать начинаться начаться переходить перейти снимать снять уходить уйти "
    "сходить сойти слезать слезть убирать убрать сбрасывать сбросить стартовать".split()
)
# Подлежащее при них не название: «Taunt вы держите», «Taunt можно держать»
_OBJECT_MARKERS = frozenset(
    "я ты мы вы он она оно они стоит стоило следует приходится придется придётся".split()
)
_ABBREVIATIONS = frozenset("т.е т.д т.п т.к см напр др пр ср им ок ур".split())

_CYR_WORD = re.compile(r"[А-Яа-яЁё]+(?:-[А-Яа-яЁё]+)*")
_HAS_CYR = re.compile(r"[А-Яа-яЁё]")
_WORD_BEFORE = re.compile(r"([А-Яа-яЁёA-Za-z0-9.\-]+)$")
_MARKUP = " \t*_"
_LINE_PREFIX = re.compile(
    r"[ \t]*(?:#{1,6}[ \t]+|>[ \t]*)*(?:(?:[-+•·]|\*(?=[ \t])|\d+[.)])[ \t]+)?(?:\d+[.)][ \t]+)?[*_]*[ \t]*"
)


@lru_cache(maxsize=1)
def _morph():
    import pymorphy3

    try:
        import pymorphy3_dicts_ru

        return pymorphy3.MorphAnalyzer(path=pymorphy3_dicts_ru.get_path())
    except (ImportError, AttributeError):
        return pymorphy3.MorphAnalyzer()


@lru_cache(maxsize=20_000)
def _parses(word: str) -> tuple:
    return tuple(_morph().parse(word.lower()))


# ── контекст ──────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Context:
    case: str | None
    # начало строки или предложения: первая буква замены — заглавная
    capitalize: bool = False
    # именительный по началу фразы: число и род проверяются по глаголу
    clause_start: bool = False


UNKNOWN = Context(None)


def context(text: str, start: int) -> Context:
    """Падеж названия, которое начинается с позиции `start` исходного текста."""
    line_start = text.rfind("\n", 0, start) + 1
    prefix = text[line_start:start]
    if _LINE_PREFIX.fullmatch(prefix):
        return Context("nomn", capitalize=True, clause_start=True)
    head = prefix.rstrip(_MARKUP)
    if len(head) == len(prefix) and head:
        # название приклеено к предыдущему символу: «мега-Glambot», «(Glambot»
        return UNKNOWN
    if head.endswith((":", "—", "–")) or head.endswith(" -"):
        return Context("nomn", clause_start=True)
    if head.endswith((".", "!", "?", "…")):
        word = _WORD_BEFORE.search(head[:-1])
        if head.endswith(".") and word and word.group(1).lower() in _ABBREVIATIONS:
            return UNKNOWN
        return Context("nomn", capitalize=True, clause_start=True)
    word = _WORD_BEFORE.search(head)
    if not word:
        return UNKNOWN
    if prefix[len(head) :].strip(" \t"):
        # между предлогом и названием разметка («с **Glambot**»)
        return UNKNOWN
    preposition = word.group(1).lower()
    case = PREPOSITIONS.get(preposition)
    if case is None:
        return UNKNOWN
    if preposition in {"с", "со"}:
        before = _WORD_BEFORE.search(head[: word.start()].rstrip())
        if before and _lemmas(before.group(1)) & _FROM_BEFORE_S:
            return UNKNOWN
    return Context(case)


def _lemmas(word: str) -> set[str]:
    return {p.normal_form for p in _parses(word)}


def subject_allowed(text: str, end: int, number: str | None, gender: str | None) -> bool:
    """Может ли название перед `end` быть подлежащим (именительный в начале фразы).

    Смотрит на первое русское слово после названия, пропуская наречия и
    частицы: повелительное наклонение, инфинитив, 1-е и 2-е лицо, «можно»,
    личное местоимение, переходный глагол множественного числа — название
    может быть дополнением. Глагол другого числа или рода тоже запрещает
    именительный. Число неизвестно — любой личный глагол запрещает.
    """
    pos = end
    for _ in range(3):
        while pos < len(text) and text[pos] in _MARKUP:
            pos += 1
        found = _CYR_WORD.match(text, pos)
        if not found:
            return True
        word = found.group(0).lower()
        if word in _OBJECT_MARKERS:
            return False
        parses = _parses(word)
        for p in parses:
            tag = p.tag
            if tag.POS in {"INFN", "PRED"} or (
                tag.POS == "VERB" and ({"impr", "1per", "2per"} & set(tag.grammemes))
            ):
                return False
        top = parses[0].tag if parses else None
        if top is not None and top.POS in {"ADVB", "PRCL"}:
            pos = found.end()
            continue
        if top is None or top.POS != "VERB":
            return True
        if any(p.tag.POS == "VERB" and p.tag.number == "plur" and "tran" in p.tag for p in parses):
            # «X и Y спустили на 5-й уровень»: неопределённо-личное, названия — дополнение
            return False
        if number is None:
            return False
        if top.number and top.number != number:
            return False
        return not (
            number == "sing"
            and top.gender
            and gender in {"masc", "femn", "neut"}
            and top.gender != gender
        )
    return True


# ── склонение ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Head:
    number: str | None
    gender: str | None


_PROPER = frozenset({"Surn", "Name", "Patr"})


def _noun_parses(word: str) -> list:
    """Разборы существительного в именительном; имя нарицательное важнее фамилии."""
    nouns = [
        p
        for p in _parses(word)
        if p.tag.POS == "NOUN" and p.tag.case == "nomn" and "Abbr" not in p.tag
    ]
    common = [p for p in nouns if not (_PROPER & p.tag.grammemes)]
    return common or nouns


def _adj_parses(word: str) -> list:
    return [
        p
        for p in _parses(word)
        if p.tag.POS in {"ADJF", "PRTF"} and p.tag.case == "nomn" and "Abbr" not in p.tag
    ]


def _one(values) -> str | None:
    values = set(values)
    return values.pop() if len(values) == 1 else None


def _split_hyphen(token: str) -> tuple[str, str] | None:
    """«S-тир» → («S-», «тир»): склоняется русская часть после латиницы.

    Словарное слово через дефис склоняется целиком; несловарное русское
    («Бес-иллюзионист», «Фитнес-свин») — ненадёжно.
    """
    if "-" not in token:
        return "", token
    first, _, rest = token.partition("-")
    if not _HAS_CYR.search(first) and _CYR_WORD.fullmatch(rest) and "-" not in rest:
        return first + "-", rest
    if _morph().word_is_known(token.lower()):
        return "", token
    return None


def _restyle(form: str, original: str) -> str:
    if "ё" not in original.lower():
        form = form.replace("ё", "е")
    if original[:1].isupper():
        form = form[:1].upper() + form[1:]
    return form


def _base(token: str) -> str | None:
    """Склоняемая часть слова названия или None (латиница, кавычки, цифры)."""
    split = _split_hyphen(token) if _HAS_CYR.search(token) else None
    if split is None or not _CYR_WORD.fullmatch(split[1]):
        return None
    return split[1]


def _structure(ru: str):
    """(слова, индекс главного существительного, его разборы) или None.

    Прилагательные идут до главного слова: слово с разбором прилагательного,
    за которым есть ещё слово-существительное или прилагательное, —
    определение («Мертвый звонарь»), а не субстантив.
    """
    words = ru.split(" ")
    for i, token in enumerate(words):
        base = _base(token)
        if base is None:
            return None
        following = _base(words[i + 1]) if i + 1 < len(words) else None
        if _adj_parses(base) and following and (_noun_parses(following) or _adj_parses(following)):
            continue
        nouns = _noun_parses(base)
        return (words, i, nouns) if nouns else None
    return None


def head(ru: str) -> Head | None:
    """Число и род главного слова русского названия (для согласования с глаголом)."""
    found = _structure(ru)
    if found is None:
        return None
    _, _, nouns = found
    return Head(_one(p.tag.number for p in nouns), _one(p.tag.gender for p in nouns))


def _tail_is_dependent(words: list[str], head_index: int, number: str | None) -> bool:
    """Слова после главного не меняются: родительный, предложная группа, латиница."""
    for token in words[head_index + 1 :]:
        if not _HAS_CYR.search(token):
            continue
        if not _CYR_WORD.fullmatch(token) or token[:1].isupper():
            return False
        parses = _parses(token)
        if parses and parses[0].tag.POS == "PREP":
            return True
        if any(p.tag.case == "nomn" and (number is None or p.tag.number == number) for p in parses):
            return False
        if not any(p.tag.case for p in parses):
            return False
    return True


def decline(ru: str, case: str) -> str | None:
    """Русское название в падеже `case` или None, если склонение ненадёжно."""
    if case == "nomn":
        return ru
    found = _structure(ru)
    if found is None:
        return None
    words, head_index, nouns = found
    number = _one(p.tag.number for p in nouns)
    gender = _one(p.tag.gender for p in nouns)
    if not _tail_is_dependent(words, head_index, number):
        return None
    if case == "accs" and (number != "sing" or gender not in {"femn", "neut"}):
        # винительный мужского рода и множественного числа зависит от
        # одушевлённости, а она у карты не словарная: «Кровавый очиститель»
        # в словаре предмет, в игре — существо («разыграть Кровавого очистителя»)
        return None
    prefix, base = _split_hyphen(words[head_index])
    head_form = _one(_inflect(p, {case}) for p in nouns)
    if head_form is None:
        return None
    out = list(words)
    out[head_index] = prefix + _restyle(head_form, base)
    for i in range(head_index):
        adj_prefix, adj = _split_hyphen(words[i])
        parses = [
            p
            for p in _adj_parses(adj)
            if (number is None or p.tag.number == number)
            and (number != "sing" or gender in {None, "Ms-f"} or p.tag.gender == gender)
        ]
        form = _one(_inflect(p, {case}) for p in parses)
        if form is None:
            return None
        out[i] = adj_prefix + _restyle(form, adj)
    return " ".join(out)


def _inflect(parse, grammemes: set[str]) -> str | None:
    """Форма того же числа и рода."""
    tag = parse.tag
    if "accs" in grammemes and (tag.number == "plur" or tag.gender in {"masc", "Ms-f"}):
        # форма зависит от одушевлённости (см. decline)
        return None
    form = parse.inflect(grammemes)
    if form is None or form.tag.number != tag.number:
        return None
    if tag.number == "sing" and tag.gender and form.tag.gender and form.tag.gender != tag.gender:
        return None
    return form.word


def indeclinable(ru: str) -> bool:
    """Все слова замены несклоняемые («комбо») или не русские: падеж не нужен."""
    words = _CYR_WORD.findall(ru)
    if not words:
        return True
    for word in words:
        parses = _parses(word)
        if not parses or not all("Fixd" in p.tag for p in parses if p.tag.POS):
            return False
    return True
