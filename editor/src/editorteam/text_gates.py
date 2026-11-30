"""Детерминированные гейты текста перед проверкой правки.

Вызываются из `server.validate()` одним местом (`run`) до остальных проверок:

1. Латиница (`latin_in_body`). Английские названия карт с одним русским
   вариантом (снимок HearthstoneJSON), ключевые слова и типы существ
   (`config/terminology.yaml`, раздел `latin`) заменяются на русские до
   валидации; каждая замена попадает в лог. Оставшаяся латиница вне белого
   списка — нарушение с перечнем слов. Шорткоды, коды колод, URL, ссылки,
   код и иноязычные цитаты не меняются и не проверяются.

Метрики и словари — `editorteam.text_metrics`.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache

from editorteam import text_metrics as TM

REPLACEABLE = {"card", "mechanic", "type"}
ALLOWED = {"whitelist", "official_latin"}
SHOWN_WORDS = 30


@dataclass
class GateResult:
    text: str
    replacements: list[dict] = field(default_factory=list)
    violations: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def autofix_latin(text: str, names: dict | None = None) -> tuple[str, list[dict]]:
    """Заменить однозначные английские названия; вернуть текст и лог замен."""
    hits = [h for h in TM.find_names(text, names) if h.entry.kind in REPLACEABLE and h.entry.ru]
    log: dict[tuple[str, str], dict] = {}
    for hit in hits:
        row = log.setdefault(
            (hit.surface, hit.entry.ru),
            {
                "from": hit.surface,
                "to": hit.entry.ru,
                "kind": hit.entry.kind,
                "count": 0,
                "lines": [],
            },
        )
        row["count"] += 1
        line = TM._line_of(text, hit.start)
        if line not in row["lines"]:
            row["lines"].append(line)
    out = text
    for hit in sorted(hits, key=lambda h: h.start, reverse=True):
        out = out[: hit.start] + hit.entry.ru + out[hit.end :]
    return out, sorted(log.values(), key=lambda r: (-r["count"], r["from"]))


def _official_latin_words(names: dict) -> frozenset:
    """Латиница внутри русских названий карт: «Бог металла E.T.C.», «MC Гарона»."""
    ru_names = (names.get("names") or {}).values()
    return frozenset(w for ru in ru_names if TM._CYR.search(ru) for w in TM._LATIN.findall(ru))


@lru_cache(maxsize=1)
def _default_official() -> frozenset:
    return _official_latin_words(TM.card_names())


@lru_cache(maxsize=1)
def _nick_marker() -> re.Pattern | None:
    words = [re.escape(str(w)) for w in TM.latin_config().get("nick_after") or []]
    return re.compile(rf"(?<![А-Яа-яЁё])(?:{'|'.join(words)})\s+$", re.I) if words else None


def _allowed_token(masked: str, token: TM.Token, official: frozenset) -> bool:
    if token.word in official:
        return True
    # «S-тир», «B-тира»: буква тира, пристёгнутая к русскому слову
    if len(token.word) == 1 and token.word.isupper() and _TIER_TAIL.match(masked, token.end):
        return True
    marker = _nick_marker()
    return bool(marker and marker.search(masked, max(0, token.start - 12), token.start))


_TIER_TAIL = re.compile(r"-[А-Яа-яЁё]")


def leftover_latin(text: str, names: dict | None = None) -> Counter:
    """Латинские слова тела вне белого списка, ников и официальных названий."""
    masked = TM.mask(text)
    allowed = [
        (h.start, h.end) for h in TM.find_names(text, names, masked) if h.entry.kind in ALLOWED
    ]
    official = _default_official() if names is None else _official_latin_words(names)
    left: Counter = Counter()
    for token in TM._latin(masked):
        if any(start <= token.start and token.end <= end for start, end in allowed):
            continue
        if not _allowed_token(masked, token, official):
            left[token.word] += 1
    return left


def latin_gate(text: str, names: dict | None = None) -> GateResult:
    before = TM.latin_tokens(text)["count"]
    fixed, log = autofix_latin(text, names)
    left = leftover_latin(fixed, names)
    result = GateResult(text=fixed, replacements=log)
    if log:
        shown = ", ".join(f"{r['from']} → {r['to']} ×{r['count']}" for r in log[:SHOWN_WORDS])
        result.warnings.append(
            {
                "kind": "latin_autofix",
                "severity": "review",
                "message": f"английские названия заменены до проверки: {shown}",
                "replacements": log,
            }
        )
    if left:
        words = [{"word": w, "count": n} for w, n in left.most_common()]
        shown = ", ".join(f"{w}×{n}" if n > 1 else w for w, n in left.most_common(SHOWN_WORDS))
        result.violations.append(
            {
                "kind": "latin_in_body",
                "severity": "error",
                "message": f"латиница в тексте статьи: {shown}",
                "suggestion": (
                    "переведите на русский или замените русским названием карты; ник, площадку "
                    "или бренд добавьте в белый список config/terminology.yaml (latin.whitelist)"
                ),
                "words": words,
            }
        )
    result.metrics = {
        "latin_tokens_before_autofix": before,
        "latin_tokens_after_autofix": TM.latin_tokens(fixed)["count"],
        "latin_replaced": sum(r["count"] for r in log),
        "latin_in_body": sum(left.values()),
    }
    return result


def run(text: str, *, game: str, profile=None, names: dict | None = None) -> GateResult:
    """Все гейты текста; `profile` — `profiles.Profile` правки."""
    if game != "hearthstone":
        return GateResult(text=text)
    return latin_gate(text, names)
