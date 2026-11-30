"""Детерминированные гейты текста перед проверкой правки.

Вызываются из `server.validate()` одним местом (`run`) до остальных проверок:

1. Латиница (`latin_in_body`). Английские названия карт с одним русским
   вариантом и однозначные короткие имена (снимок HearthstoneJSON),
   ключевые слова, типы существ, базовые термины и жаргон с эквивалентом из
   корпуса (`config/terminology.yaml`, раздел `latin`) заменяются на русские
   до валидации; каждая замена попадает в лог. Оставшаяся латиница вне
   белого списка — нарушение с перечнем слов. Шорткоды, коды колод, URL,
   ссылки, код и иноязычные цитаты не меняются и не проверяются.
2. Служебный язык отчёта (`report_leak`): API, endpoint, TOP_50_PERCENT,
   survivorship bias, методика, «Уверенность:», «Тренд:» — нарушение.
   В гайды/ и corpus-bg вхождений нет.
3. Конкретика (`concrete_share_low`): доля конкретных предложений ниже
   порога профиля (`text_gates.concrete_share_min`, снят с корпуса жанра) —
   предупреждение, пока порог не подтверждён живым замером. Плотность
   оговорок только пишется в метрики: она не отделяет воду от нормы автора
   (docs/OWNER_EVAL.md, R04).

Метрики и словари — `editorteam.text_metrics`; калибровка —
`docs/text-gates-calibration.md`.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache

from editorteam import text_metrics as TM

REPLACEABLE = {"card", "alias", "mechanic", "type", "term", "jargon"}
ALLOWED = {"whitelist", "official_latin"}
SHOWN_WORDS = 30
# Доля конкретики на нескольких предложениях — шум (как ритм в server.py)
CONCRETE_MIN_SENTENCES = 15


@dataclass
class GateResult:
    text: str
    replacements: list[dict] = field(default_factory=list)
    violations: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def autofix_latin(text: str, names: dict | None = None) -> tuple[str, list[dict]]:
    """Заменить однозначные английские названия; вернуть текст и лог замен.

    Короткое имя после «от» — ник автора колоды, а не карта: не меняется.
    """
    masked = TM.mask(text)
    hits = [
        h
        for h in TM.find_names(text, names, masked)
        if h.entry.kind in REPLACEABLE
        and h.entry.ru
        and not (h.entry.kind == "alias" and _after_nick_marker(masked, h.start))
    ]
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


def _after_nick_marker(masked: str, start: int) -> bool:
    marker = _nick_marker()
    return bool(marker and marker.search(masked, max(0, start - 12), start))


def _allowed_token(masked: str, token: TM.Token, official: frozenset) -> bool:
    if token.word in official:
        return True
    # «S-тир», «B-тира»: буква тира, пристёгнутая к русскому слову
    if len(token.word) == 1 and token.word.isupper() and _TIER_TAIL.match(masked, token.end):
        return True
    return _after_nick_marker(masked, token.start)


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
    result = latin_gate(text, names)
    result.violations.extend(report_leak_gate(result.text))
    warning, metrics = concrete_gate(result.text, profile)
    result.warnings.extend(warning)
    result.metrics.update(metrics)
    result.metrics["report_leak"] = sum(
        len(v["lines"]) for v in result.violations if v["kind"] == "report_leak"
    )
    return result


def report_leak_gate(text: str) -> list[dict]:
    """Одно нарушение на вид служебного слова, со всеми строками."""
    grouped: dict[str, dict] = {}
    for hit in TM.report_leaks(text):
        row = grouped.setdefault(
            hit["id"],
            {
                "kind": "report_leak",
                "signal": hit["id"],
                "severity": "error",
                "line": hit["line"],
                "lines": [],
                "context": hit["evidence"],
                "found": hit["shown"],
            },
        )
        row["lines"].append(hit["line"])
    for row in grouped.values():
        row["message"] = (
            f"служебный язык отчёта в тексте: {row['found']} (строки {', '.join(map(str, row['lines']))})"
        )
        row["suggestion"] = (
            "фильтры, методику и уровень уверенности держите в рабочих материалах; "
            "читателю — вывод и условие, которое меняет решение"
        )
    return list(grouped.values())


def concrete_gate(text: str, profile=None) -> tuple[list[dict], dict]:
    conc = TM.concrete_share(text)
    hedge = TM.hedge_density(text)
    metrics = {"concrete_share": conc["share"], "hedge_per_1000": hedge["per_1000"]}
    floor = (getattr(profile, "text_gates", None) or {}).get("concrete_share_min")
    if floor is None or conc["share"] is None or conc["sentences"] < CONCRETE_MIN_SENTENCES:
        return [], metrics
    if conc["share"] >= floor:
        return [], metrics
    return [
        {
            "kind": "concrete_share_low",
            "severity": "review",
            "message": (
                f"конкретных предложений {conc['share']:.0%} ({conc['concrete']} из "
                f"{conc['sentences']}), у корпуса жанра не ниже {floor:.0%}"
            ),
            "suggestion": "назовите карту, ход, число или действие там, где совет звучит общо",
        }
    ], metrics
