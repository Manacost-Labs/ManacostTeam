"""Метрики текста статьи без модели (только отчёт).

    python -m editorteam.text_metrics статья.md --json
    python -m editorteam.text_metrics --update-names            # снимок en→ru из кеша
    python -m editorteam.text_metrics --update-names --download # сначала скачать HearthstoneJSON

Пять метрик:

- `latin_tokens` — слова латиницей в теле: без фронтматтера, шорткодов, кода,
  ссылок Markdown, URL, доменов и кодов колод; топ-20;
- `en_card_names` — английские названия карт и однозначные короткие имена
  (снимок HearthstoneJSON enUS→ruRU), ключевые слова, типы существ, термины
  и жаргон с эквивалентом из корпуса (`config/terminology.yaml`, раздел
  `latin`) с русской заменой; у неоднозначного названия замены нет, есть
  кандидаты;
- `concrete_share` — доля предложений с названием карты, числом, ходом/маной/
  таверной, повелительным глаголом, классом, архетипом или типом существ;
- `hedge_density` — страховочные оговорки на 1000 слов;
- `report_leak` — служебный язык отчёта в теле (API, endpoint, TOP_50_PERCENT…).

Словари лежат в `config/text_metrics.yaml` и `config/terminology.yaml`, а не
в коде. Гейты на этих метриках — `editorteam.text_gates`.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import urllib.request
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable

from editorteam import rules

NAMES = Path(__file__).with_name("card_names_en_ru.json")
HSJSON_URL = "https://api.hearthstonejson.com/v1/latest/{locale}/cards.json"
TOP_N = 20
MAX_NAME_TOKENS = 6
# Иноязычная цитата или заголовок видео: строка или кавычки без кириллицы,
# от четырёх латинских слов, из них хотя бы два служебных английских слова
# или половина — капслоком. Список карт через запятую цитатой не считается.
FOREIGN_MIN_WORDS = 4
_EN_FUNCTION = frozenset(
    "a an the is are was were be to of and or in on for with it this that you i my not".split()
)

# Те же карты, что в снимке текстов card_paraphrase, плюс герои Полей сражений
_BG_TYPES = {
    "MINION",
    "SPELL",
    "HERO",
    "HERO_POWER",
    "BATTLEGROUND_SPELL",
    "BATTLEGROUND_TRINKET",
    "BATTLEGROUND_QUEST_REWARD",
    "BATTLEGROUND_ANOMALY",
}

_FRONTMATTER = re.compile(r"\A---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", re.S)
_PROTECTED = (
    re.compile(r"```.*?(?:```|\Z)", re.S),
    re.compile(r"`[^`\n]*`"),
    re.compile(r"<!--.*?-->", re.S),
    re.compile(r"<[^>\n]+>"),
    re.compile(r"!?\[[^\]\n]*\]\([^)\n]*\)"),
    re.compile(r"\[/?[A-Za-z][\w-]*(?:\s[^\]\n]*)?\](?!\()"),
    re.compile(r"(?:https?://|www\.)\S+"),
    re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    re.compile(
        r"(?<![\w.])[A-Za-z0-9][A-Za-z0-9-]*(?:\.[A-Za-z0-9-]+)*"
        r"\.(?:com|net|org|ru|gg|io|tv|me|info|app|dev|co|cn|kr|jp|fr)\b(?:/\S*)?"
    ),
    re.compile(r"\bAAE[A-Za-z0-9+/=]{10,}"),
)
# Шорткод с содержимым: «[hs_card id="…"]Glambot[/hs_card]» не меняется и не проверяется
_SHORTCODE_PAIR = re.compile(r"\[(hs_[A-Za-z]+)\b[^\]\n]*\][^\n]*?\[/\1\]")
_QUOTED = re.compile(r"«[^«»\n]*»|“[^“”\n]*”|\"[^\"\n]*\"")
_CYR = re.compile(r"[А-Яа-яЁё]")
_LATIN = re.compile(
    r"(?<![\w'’])[A-Za-z][A-Za-z0-9_]*(?:['’][A-Za-z]+)*"
    r"(?:-[A-Za-z0-9_]+(?:['’][A-Za-z]+)*)*(?!\w)"
)
_WORD = re.compile(r"[А-Яа-яЁёA-Za-z0-9]+(?:['’-][А-Яа-яЁёA-Za-z0-9]+)*")
_RU_WORD = re.compile(r"[А-Яа-яЁё]+(?:-[А-Яа-яЁё]+)*")
# внутри одного названия: пробел или запятая («Deathwing, Mad Aspect»)
_NAME_GAP = re.compile(r"[ \t]+|,[ \t]+")
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
_LIST_MARK = re.compile(r"^\s*(?:[-*+•·]|\d+[.)])\s+")
_IMPERATIVE = re.compile(r"[а-яё]{2,}(?:ите|йте|ьте)$")


# ── конфигурация и данные ─────────────────────────────────────────────────


@lru_cache(maxsize=1)
def config() -> dict:
    """Словари метрик: `config/text_metrics.yaml`."""
    return rules._load_yaml("text_metrics.yaml")


@lru_cache(maxsize=1)
def latin_config() -> dict:
    """Раздел `latin` словаря терминологии: механики, типы, белый список."""
    return rules._load_yaml("terminology.yaml").get("latin") or {}


@lru_cache(maxsize=4)
def card_names(path: Path = NAMES) -> dict:
    """Снимок `{names: {en: ru}, ambiguous: {en: [ru…]}, aliases: {en: ru}}`."""
    if not path.exists():
        return {"names": {}, "ambiguous": {}, "aliases": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "names": data.get("names") or {},
        "ambiguous": data.get("ambiguous") or {},
        "aliases": data.get("aliases") or {},
    }


@lru_cache(maxsize=1)
def _latin_patterns() -> list[tuple[re.Pattern, str]]:
    """Шаблоны `latin.patterns`: запись вида «3-on-3» → «3 на 3»."""
    return [(re.compile(p["pattern"]), p["ru"]) for p in latin_config().get("patterns") or []]


def _ru_card_names() -> frozenset[str]:
    """Русские названия карт (строчными, без «ё») из снимка HearthstoneJSON."""
    return rules._card_names()


# ── тело статьи ───────────────────────────────────────────────────────────


def _blank(chars: list[str], start: int, end: int) -> None:
    for i in range(start, end):
        if chars[i] != "\n":
            chars[i] = " "


def mask(text: str, *, shortcode_text: bool = False) -> str:
    """Текст той же длины, где служебные зоны заменены пробелами.

    Фронтматтер, код, HTML, ссылки Markdown целиком, теги шорткодов, URL,
    домены, почта, коды колод и иноязычные цитаты (`_foreign`) не входят
    в тело статьи.
    Смещения совпадают с исходным текстом, поэтому замены делаются по ним.
    Шорткод с содержимым закрыт целиком; `shortcode_text=True` оставляет
    видимое название карты (для конкретики и подсчёта слов).
    """
    chars = list(text)
    head = _FRONTMATTER.match(text)
    if head:
        _blank(chars, 0, head.end())
    if not shortcode_text:
        for found in _SHORTCODE_PAIR.finditer(text):
            _blank(chars, found.start(), found.end())
    for pattern in _PROTECTED:
        for found in pattern.finditer(text):
            _blank(chars, found.start(), found.end())
    masked = "".join(chars)
    for found in _QUOTED.finditer(masked):
        if _foreign(found.group(0)):
            _blank(chars, found.start(), found.end())
    masked = "".join(chars)
    pos = 0
    for line in masked.split("\n"):
        if _foreign(line):
            _blank(chars, pos, pos + len(line))
        pos += len(line) + 1
    return "".join(chars)


def _foreign(fragment: str) -> bool:
    """Иноязычная фраза, а не перечень английских названий."""
    if _CYR.search(fragment):
        return False
    words = _LATIN.findall(fragment)
    if len(words) < FOREIGN_MIN_WORDS:
        return False
    function = sum(1 for w in words if w.lower() in _EN_FUNCTION)
    caps = sum(1 for w in words if len(w) > 1 and w.isupper())
    return function >= 2 or caps * 2 >= len(words)


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


# ── латиница и английские названия ────────────────────────────────────────


@dataclass(frozen=True)
class Token:
    start: int
    end: int
    word: str


def _latin(masked: str) -> list[Token]:
    return [Token(m.start(), m.end(), m.group(0)) for m in _LATIN.finditer(masked)]


def latin_tokens(text: str) -> dict:
    tokens = _latin(mask(text))
    counts = Counter(t.word for t in tokens)
    return {"count": len(tokens), "top": counts.most_common(TOP_N)}


def name_key(name: str) -> str:
    """Ключ сравнения: регистр, дефисы, запятые и апострофы не различаются."""
    value = name.casefold().replace("’", "'").replace("-", " ").replace(",", " ")
    return " ".join(value.split())


@dataclass(frozen=True)
class Entry:
    en: str
    ru: str | None
    # card | alias | mechanic | type | term | jargon | hold | whitelist |
    # official_latin | ambiguous
    kind: str
    candidates: tuple[str, ...] = ()


@dataclass(frozen=True)
class NameHit:
    start: int
    end: int
    surface: str
    entry: Entry


def _lexicon(names: dict | None) -> dict[str, Entry]:
    names = card_names() if names is None else names
    lat = latin_config()
    lex: dict[str, Entry] = {}
    # короткое имя уступает полному названию, словарям и белому списку
    for en, ru in (names.get("aliases") or {}).items():
        lex[name_key(en)] = Entry(en, ru, "alias")
    for en, ru in (names.get("names") or {}).items():
        kind = "official_latin" if name_key(en) == name_key(ru) else "card"
        lex[name_key(en)] = Entry(en, None if kind == "official_latin" else ru, kind)
    for en, variants in (names.get("ambiguous") or {}).items():
        lex[name_key(en)] = Entry(en, None, "ambiguous", tuple(variants))
    sections = (
        ("type", "types"),
        ("mechanic", "mechanics"),
        ("term", "terms"),
        ("jargon", "jargon"),
    )
    for kind, section in sections:
        for en, ru in (lat.get(section) or {}).items():
            lex[name_key(en)] = Entry(en, ru, kind)
    for en in lat.get("no_equivalent") or []:
        lex[name_key(str(en))] = Entry(str(en), None, "hold")
    for en in [*(lat.get("platforms") or []), *(lat.get("whitelist") or [])]:
        lex[name_key(str(en))] = Entry(str(en), None, "whitelist")
    return lex


@lru_cache(maxsize=1)
def _default_lexicon() -> dict[str, Entry]:
    return _lexicon(None)


def _runs(masked: str, tokens: list[Token]) -> Iterable[list[Token]]:
    """Подряд идущие латинские слова, разделённые пробелом или запятой."""
    run: list[Token] = []
    for token in tokens:
        if run and not _NAME_GAP.fullmatch(masked[run[-1].end : token.start]):
            yield run
            run = []
        run.append(token)
    if run:
        yield run


# Узнаются только с заглавной буквы: названия карт, короткие имена и ключевые
# слова механик («rush», «taunt» строчными — не ключевое слово)
_CAPITALIZED = {"card", "alias", "ambiguous", "official_latin", "mechanic"}
# Словарные слова: перед английским служебным словом это часть имени собственного
_DICTIONARY = {"mechanic", "type", "term", "jargon", "hold"}


def _case_key(name: str) -> str:
    return " ".join(name.replace("’", "'").replace("-", " ").replace(",", " ").split())


def _pattern_hits(text: str, masked: str) -> list[NameHit]:
    hits = []
    for pattern, ru in _latin_patterns():
        for found in pattern.finditer(masked):
            surface = text[found.start() : found.end()]
            entry = Entry(surface, found.expand(ru), "jargon")
            hits.append(NameHit(found.start(), found.end(), surface, entry))
    return hits


def find_names(text: str, names: dict | None = None, masked: str | None = None) -> list[NameHit]:
    """Английские названия в теле: самое длинное совпадение побеждает.

    Название карты, короткое имя и ключевое слово механики узнаются только
    с заглавной буквы (строчное «glambot», «taunt» — не название); типы,
    термины и белый список — в любом регистре; жаргон — как в словаре или строчными
    («Combo» с заглавной — ключевое слово, а не «комбо»).
    """
    lex = _default_lexicon() if names is None else _lexicon(names)
    masked = mask(text) if masked is None else masked
    hits = _pattern_hits(text, masked)
    spans = [(h.start, h.end) for h in hits]
    tokens = [t for t in _latin(masked) if not any(s <= t.start and t.end <= e for s, e in spans)]
    for run in _runs(masked, tokens):
        i = 0
        while i < len(run):
            for n in range(min(MAX_NAME_TOKENS, len(run) - i), 0, -1):
                start, end = run[i].start, run[i + n - 1].end
                surface = text[start:end]
                entry = lex.get(name_key(surface))
                if entry is None:
                    continue
                if entry.kind in _CAPITALIZED and not surface[0].isupper():
                    continue
                if entry.kind == "jargon" and not (
                    surface.islower() or _case_key(surface) == _case_key(entry.en)
                ):
                    continue
                after = run[i + n].word if i + n < len(run) else ""
                if entry.kind in _DICTIONARY and after in _EN_FUNCTION:
                    # «Dark Gifts of Dalaran» — имя сезона, а не механика с хвостом
                    continue
                hits.append(NameHit(start, end, surface, entry))
                i += n
                break
            else:
                i += 1
    return sorted(hits, key=lambda h: h.start)


def en_card_names(text: str, names: dict | None = None) -> list[dict]:
    """Английские названия, короткие имена, ключевые слова, типы и жаргон с заменой."""
    counts: Counter = Counter()
    entries: dict[str, Entry] = {}
    for hit in find_names(text, names):
        if hit.entry.kind in {"whitelist", "official_latin", "hold"}:
            continue
        counts[hit.entry.en] += 1
        entries[hit.entry.en] = hit.entry
    return [
        {
            "en": en,
            "ru": entries[en].ru,
            "kind": "card" if entries[en].kind == "ambiguous" else entries[en].kind,
            "count": count,
            "candidates": list(entries[en].candidates),
        }
        for en, count in counts.most_common()
    ]


# ── конкретика ────────────────────────────────────────────────────────────


def _norm(word: str) -> str:
    return word.lower().replace("ё", "е")


def _word_matcher(items: Iterable[str]):
    exact = {_norm(x) for x in items if not x.endswith("*")}
    prefixes = tuple(_norm(x[:-1]) for x in items if x.endswith("*"))
    return lambda word: word in exact or (bool(prefixes) and word.startswith(prefixes))


@lru_cache(maxsize=1)
def _concrete_matchers():
    conf = config().get("concrete") or {}
    vocab = [*conf.get("game_terms", []), *conf.get("classes", [])]
    vocab += [*conf.get("archetypes", []), *conf.get("types", [])]
    return _word_matcher(vocab), frozenset(_norm(x) for x in conf.get("imperative_not_after", []))


def _prefix_len(word: str) -> int:
    return len(word) if len(word) <= 3 else max(3, len(word) - 2)


@lru_cache(maxsize=1)
def _ru_index() -> dict[str, list[tuple[str, ...]]]:
    """Названия карт по первым трём буквам: слова названия как основы."""
    index: dict[str, list[tuple[str, ...]]] = {}
    for name in _ru_card_names():
        words = tuple(_norm(w) for w in _RU_WORD.findall(name))
        if words:
            stems = tuple(w[: _prefix_len(w)] for w in words)
            index.setdefault(stems[0][:3], []).append(stems)
    return index


def _has_ru_card(words: list[str]) -> bool:
    """Название карты в любом падеже: слова начинаются с основ названия.

    Первое слово должно быть с заглавной (так пишут карты); однословное
    название в начале предложения не считается: там заглавная у любого слова.
    """
    index = _ru_index()
    low = [_norm(w) for w in words]
    for i, word in enumerate(words):
        if not word[:1].isupper():
            continue
        for stems in index.get(low[i][:3], ()):
            if i + len(stems) > len(low) or (i == 0 and len(stems) == 1):
                continue
            if all(low[i + k].startswith(stem) for k, stem in enumerate(stems)):
                return True
    return False


def _sentences(masked: str) -> list[str]:
    out = []
    for line in masked.split("\n"):
        line = line.strip()
        if not line or line.startswith("#") or re.fullmatch(r"[|:\-\s]+", line):
            continue
        line = _LIST_MARK.sub("", line).replace("|", " ").strip("> ")
        out.extend(s for s in _SENTENCE_END.split(line) if len(_WORD.findall(s)) >= 3)
    return out


def _is_concrete(sentence: str) -> bool:
    if re.search(r"\d", sentence):
        return True
    vocab, not_after = _concrete_matchers()
    words = _RU_WORD.findall(sentence)
    low = [_norm(w) for w in words]
    for i, word in enumerate(low):
        if vocab(word):
            return True
        if _IMPERATIVE.search(word) and (i == 0 or low[i - 1] not in not_after):
            return True
    return _has_ru_card(words)


def concrete_share(text: str) -> dict:
    sentences = _sentences(mask(text, shortcode_text=True))
    concrete = sum(1 for s in sentences if _is_concrete(s))
    share = round(concrete / len(sentences), 3) if sentences else None
    return {"sentences": len(sentences), "concrete": concrete, "share": share}


# ── оговорки и служебный язык ─────────────────────────────────────────────


@lru_cache(maxsize=1)
def _hedge_pattern() -> re.Pattern:
    words = sorted((_norm(h) for h in config().get("hedges") or []), key=len, reverse=True)
    body = "|".join(r"\s+".join(map(re.escape, w.split())) for w in words)
    return re.compile(rf"(?<![а-яa-z])(?:{body})(?![а-яa-z])")


def hedge_density(text: str) -> dict:
    body = _norm(mask(text, shortcode_text=True))
    words = len(_WORD.findall(body))
    found = Counter(" ".join(m.group(0).split()) for m in _hedge_pattern().finditer(body))
    count = sum(found.values())
    per_1000 = round(1000 * count / words, 1) if words else 0.0
    return {"count": count, "words": words, "per_1000": per_1000, "top": found.most_common(10)}


@lru_cache(maxsize=1)
def _leak_patterns() -> list[tuple[str, str, re.Pattern]]:
    out = []
    for raw in config().get("report_leak") or []:
        flags = 0 if raw.get("case_sensitive") else re.IGNORECASE
        out.append((raw["id"], raw.get("shown", raw["id"]), re.compile(raw["pattern"], flags)))
    return out


def report_leaks(text: str) -> list[dict]:
    """Служебные слова отчёта в теле статьи, по одному на вхождение."""
    masked = mask(text)
    hits = []
    for leak_id, shown, pattern in _leak_patterns():
        for found in pattern.finditer(masked):
            line_no = _line_of(text, found.start())
            hits.append(
                {
                    "id": leak_id,
                    "shown": shown,
                    "found": found.group(0).strip(),
                    "line": line_no,
                    "evidence": text.split("\n")[line_no - 1].strip()[:160],
                }
            )
    return sorted(hits, key=lambda h: (h["line"], h["id"]))


def measure(text: str, names: dict | None = None) -> dict:
    return {
        "latin_tokens": latin_tokens(text),
        "en_card_names": en_card_names(text, names),
        "concrete_share": concrete_share(text),
        "hedge_density": hedge_density(text),
        "report_leak": report_leaks(text),
    }


# ── снимок названий ───────────────────────────────────────────────────────


def _kept(card: dict) -> bool:
    if card.get("collectible"):
        return True
    bg = card.get("set") == "BATTLEGROUNDS" or card.get("techLevel")
    return bool(bg and card.get("type") in _BG_TYPES)


_POSSESSIVE = re.compile(r"['’]s?$")
_LOWER_WORD = re.compile(r"(?<![A-Za-z])[a-z]+(?![A-Za-z])")


def _word_key(word: str) -> str:
    """«Titus'», «Brann's» → «titus», «brann»: притяжательная форма — то же имя."""
    return _POSSESSIVE.sub("", word).casefold()


def _aliases(
    entities: list[tuple[str, str, bool]],
    common: frozenset[str],
    stop: frozenset[str] = frozenset(),
) -> dict[str, str]:
    """Первое слово имени персонажа → русское название, если оно однозначно.

    Имя дают только персонажи (`named=True`): герои Полей сражений,
    легендарные существа и герои. Слово годится, если в названиях снимка (в любом месте)
    оно встречается только у одной русской сущности, написано с заглавной,
    не встречается строчными в текстах и подписях карт enUS (не обычное
    английское слово) и не служебное. «Silas» → «Сайлас Новолуний»; у «Reno»,
    «Brann», «Titus» несколько сущностей — короткого имени нет. Скины героев
    и прочие карты участвуют только в проверке коллизий. Личное имя из
    `stop` («Magnus», «Natalie» — ники игроков) короткого имени не даёт.
    """
    owners: dict[str, set[str]] = {}
    first: dict[str, str] = {}
    for en, ru, named in entities:
        words = _LATIN.findall(en)
        for word in words:
            owners.setdefault(_word_key(word), set()).add(ru)
        if len(words) > 1 and named:
            first.setdefault(_word_key(words[0]), _POSSESSIVE.sub("", words[0]))
    aliases = {}
    for key, surface in first.items():
        proper = surface.isalpha() and surface[:1].isupper() and surface[1:].islower()
        if not proper or len(key) < 3 or key in common or key in _EN_FUNCTION or key in stop:
            continue
        ru = next(iter(owners[key]))
        if len(owners[key]) == 1 and _CYR.search(ru):
            aliases[surface] = ru
    return dict(sorted(aliases.items()))


def build_names(
    en_cards: list[dict], ru_cards: list[dict], alias_stop: Iterable[str] | None = None
) -> dict:
    """`{names: {en: ru}, ambiguous: {en: [ru…]}, aliases: {en: ru}}` по ID карты.

    Для коротких имён скин героя Полей сражений (`battlegroundsSkinParentId`)
    — тот же герой: «Carny Silas» не делает «Silas» неоднозначным.
    `alias_stop` — личные имена без короткого имени; по умолчанию
    `latin.alias_stoplist` из `config/terminology.yaml`.
    """
    if alias_stop is None:
        alias_stop = latin_config().get("alias_stoplist") or []
    stop = frozenset(str(word).casefold() for word in alias_stop)
    ru_by_id = {c.get("id"): c.get("name") for c in ru_cards if c.get("id")}
    by_dbf = {c.get("dbfId"): c for c in en_cards if c.get("dbfId")}
    variants: dict[str, set[str]] = {}
    entities: list[tuple[str, str, bool]] = []
    for card in en_cards:
        en, ru = card.get("name"), ru_by_id.get(card.get("id"))
        if en and ru and _kept(card):
            variants.setdefault(" ".join(en.split()), set()).add(" ".join(ru.split()))
            parent = by_dbf.get(card.get("battlegroundsSkinParentId"))
            hero = ru_by_id.get(parent.get("id")) if parent else None
            named = (
                hero is None
                and card.get("type") in {"MINION", "HERO"}
                and bool(card.get("elite") or card.get("battlegroundsHero"))
            )
            entities.append((en, " ".join((hero or ru).split()), named))
    common = frozenset(
        word
        for card in en_cards
        for field in ("text", "flavor")
        for word in _LOWER_WORD.findall(card.get(field) or "")
    )
    names = {en: next(iter(v)) for en, v in sorted(variants.items()) if len(v) == 1}
    ambiguous = {en: sorted(v) for en, v in sorted(variants.items()) if len(v) > 1}
    return {"names": names, "ambiguous": ambiguous, "aliases": _aliases(entities, common, stop)}


def cache_dir() -> Path:
    """Тот же кеш HearthstoneJSON, что у ResearchTeam (`HEARTHSTONEJSON_CACHE`)."""
    configured = os.environ.get("HEARTHSTONEJSON_CACHE")
    return (
        Path(configured).expanduser()
        if configured
        else Path.home() / ".cache/manacost/hearthstonejson"
    )


def _download(locale: str, target: Path) -> None:
    request = urllib.request.Request(
        HSJSON_URL.format(locale=locale),
        headers={"Accept": "application/json", "User-Agent": "EditorTeam/1.0"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:  # noqa: S310 — фиксированный https
        body = response.read()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_bytes(body)
    tmp.replace(target)


def update_names(
    en_path: Path | None = None,
    ru_path: Path | None = None,
    *,
    download: bool = False,
    out: Path = NAMES,
) -> dict:
    cache = cache_dir()
    en_path = en_path or cache / "enUS.json"
    ru_path = ru_path or cache / "ruRU.json"
    for locale, path in (("enUS", en_path), ("ruRU", ru_path)):
        if download or not path.exists():
            if not download:
                raise FileNotFoundError(f"нет {path}; добавьте --download или укажите --en/--ru")
            _download(locale, path)
    en_cards = json.loads(en_path.read_text(encoding="utf-8"))
    ru_cards = json.loads(ru_path.read_text(encoding="utf-8"))
    snap = build_names(en_cards, ru_cards)
    payload = {
        "_источник": [HSJSON_URL.format(locale="enUS"), HSJSON_URL.format(locale="ruRU")],
        "_снято": _dt.date.fromtimestamp(ru_path.stat().st_mtime).isoformat(),
        **snap,
    }
    out.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    card_names.cache_clear()
    _default_lexicon.cache_clear()
    return {
        "names": len(snap["names"]),
        "ambiguous": len(snap["ambiguous"]),
        "aliases": len(snap["aliases"]),
        "path": str(out),
    }


# ── CLI ───────────────────────────────────────────────────────────────────


def _render(result: dict) -> str:
    lat, conc, hedge = result["latin_tokens"], result["concrete_share"], result["hedge_density"]
    lines = [
        f"латиница: {lat['count']} слов; топ: " + ", ".join(f"{w}×{n}" for w, n in lat["top"][:10]),
        "английские названия: "
        + (
            ", ".join(
                f"{r['en']} → {r['ru'] or '/'.join(r['candidates'])}"
                for r in result["en_card_names"][:15]
            )
            or "нет"
        ),
        f"конкретика: {conc['concrete']} из {conc['sentences']} предложений ({conc['share']})",
        f"оговорки: {hedge['count']} на {hedge['words']} слов ({hedge['per_1000']} на 1000)",
        "служебный язык: "
        + (", ".join(f"{h['shown']} (стр. {h['line']})" for h in result["report_leak"]) or "нет"),
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m editorteam.text_metrics", description=__doc__)
    parser.add_argument("file", nargs="?", help="статья .md/.txt")
    parser.add_argument("--json", action="store_true", help="вывод JSON")
    parser.add_argument("--names", help="снимок названий en→ru (по умолчанию встроенный)")
    parser.add_argument("--update-names", action="store_true", help="пересобрать снимок названий")
    parser.add_argument("--download", action="store_true", help="скачать enUS/ruRU в кеш")
    parser.add_argument("--en", help="cards.json enUS")
    parser.add_argument("--ru", help="cards.json ruRU")
    args = parser.parse_args(argv)
    if args.update_names:
        info = update_names(
            Path(args.en) if args.en else None,
            Path(args.ru) if args.ru else None,
            download=args.download,
        )
        print(json.dumps(info, ensure_ascii=False))
        return 0
    if not args.file:
        parser.error("нужен файл статьи или --update-names")
    text = Path(args.file).read_text(encoding="utf-8")
    names = card_names(Path(args.names)) if args.names else None
    result = measure(text, names)
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else _render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
