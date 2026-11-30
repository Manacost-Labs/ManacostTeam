"""Детерминированные гейты текста перед проверкой правки.

Вызываются из `server.validate()` одним местом (`run`) до остальных проверок:

1. Латиница (`latin_in_body`). Английские названия карт с одним русским
   вариантом и однозначные короткие имена (снимок HearthstoneJSON),
   ключевые слова, типы существ, базовые термины и жаргон с эквивалентом из
   корпуса (`config/terminology.yaml`, раздел `latin`) заменяются на русские
   до валидации в падеже по контексту (`editorteam.name_case`); каждая
   замена попадает в лог с падежом. Где падеж не определён или склонение
   ненадёжно, замены нет. Оставшаяся латиница вне белого списка — нарушение
   с перечнем слов. Шорткоды, коды колод, URL, ссылки, код и иноязычные
   цитаты не меняются и не проверяются.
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

from editorteam import name_case as NC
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

    Замена ставится в падеже, который следует из контекста (`name_case`);
    где падеж не определён или название не склоняется надёжно, английское
    слово остаётся и становится нарушением `latin_in_body`. Лог: исходник,
    подставленная форма и падеж. Короткое имя после «от» — ник автора колоды,
    а не карта: не меняется.
    """
    fixed, applied, _ = _autofix(text, names)
    return fixed, applied


# Однородные названия: «A и B», «A или B», «A/B», «A, B и C» — падеж первого.
# Запятая без союза дальше по цепочке разделяет обороты («с A, B держите»).
_LINK = re.compile(r"[ \t]*(?:,[ \t]*(?:(?:и|или)[ \t]+)?|/[ \t]*|(?:и|или)[ \t]+)")
_LINK_JOINS = re.compile(r"/|(?<!\w)(?:и|или)(?!\w)")
_LATIN_BEFORE = re.compile(r"[A-Za-z0-9][ \t]+$")
_LATIN_AFTER = re.compile(r"[ \t]+[A-Za-z]")
_CYR_AFTER_HYPHEN = re.compile(r"-[А-Яа-яЁё]")
_LETTER_HYPHEN_BEFORE = re.compile(r"[А-Яа-яЁёA-Za-z]-$")
NOT_DECLINED = "не склоняется"


def _autofix(text: str, names: dict | None) -> tuple[str, list[dict], list[dict]]:
    """Текст после замен, лог замен и названия без замены (падеж не определён)."""
    masked = TM.mask(text)
    hits = [
        h
        for h in TM.find_names(text, names, masked)
        if h.entry.kind in REPLACEABLE
        and h.entry.ru
        and not (h.entry.kind == "alias" and _after_nick_marker(masked, h.start))
    ]
    patterns = {(h.start, h.end) for h in TM._pattern_hits(text, masked)}
    applied: dict[tuple[str, str, str], dict] = {}
    skipped: dict[tuple[str, str], dict] = {}
    edits: list[tuple[int, int, str]] = []
    for hit, form, case in _decide(text, masked, hits, patterns):
        if form is None:
            row = skipped.setdefault(
                (hit.surface, hit.entry.ru),
                {"from": hit.surface, "to": hit.entry.ru, "count": 0, "lines": []},
            )
        else:
            edits.append((hit.start, hit.end, form))
            row = applied.setdefault(
                (hit.surface, form, case),
                {
                    "from": hit.surface,
                    "to": form,
                    "kind": hit.entry.kind,
                    "case": case,
                    "count": 0,
                    "lines": [],
                },
            )
        row["count"] += 1
        line = TM._line_of(text, hit.start)
        if line not in row["lines"]:
            row["lines"].append(line)
    out = text
    for start, end, form in sorted(edits, reverse=True):
        out = out[:start] + form + out[end:]

    def order(rows: dict) -> list[dict]:
        return sorted(rows.values(), key=lambda r: (-r["count"], r["from"], r["to"]))

    return out, order(applied), order(skipped)


def _is_compound(text: str, hit: TM.NameHit) -> bool:
    """«rush-колоду», «Taunt-существа»: название внутри составного слова не заменяется."""
    return bool(
        _CYR_AFTER_HYPHEN.match(text, hit.end) or _LETTER_HYPHEN_BEFORE.search(text[: hit.start])
    )


def _english_compound(masked: str, hit: TM.NameHit) -> bool:
    """«Glambot Mechs», «APM Pirates»: английское словосочетание по частям не переводится."""
    return bool(
        _LATIN_BEFORE.search(masked[max(0, hit.start - 40) : hit.start])
        or _LATIN_AFTER.match(masked, hit.end)
    )


def _chains(text: str, hits: list, compounds: set) -> list[list]:
    chains: list[list] = []
    for hit in hits:
        prev = chains[-1][-1] if chains else None
        if (
            prev is not None
            and id(prev) not in compounds
            and id(hit) not in compounds
            and _LINK.fullmatch(text[prev.end : hit.start])
        ):
            chains[-1].append(hit)
        else:
            chains.append([hit])
    return [part for chain in chains for part in _enumeration(text, chain)]


def _enumeration(text: str, chain: list) -> list[list]:
    """Перечень «A, B и C»: запятая связывает, только если дальше есть союз или «/».

    «с Glambot, Taunt держите» — два оборота: названия после последней связки
    с союзом решаются каждое отдельно.
    """
    last = -1
    for i, (a, b) in enumerate(zip(chain, chain[1:])):
        if _LINK_JOINS.search(text[a.end : b.start]):
            last = i
    return [chain[: last + 2]] + [[hit] for hit in chain[last + 2 :]]


def _chain_subject(text: str, chain: list) -> tuple[str | None, str | None]:
    """Число и род подлежащего-цепочки для проверки глагола."""
    if len(chain) > 1:
        links = [text[a.end : b.start] for a, b in zip(chain, chain[1:])]
        if any("," in gap or re.search(r"(?<!\w)и(?!\w)", gap) for gap in links):
            return "plur", None
        return None, None
    head = NC.head(chain[0].entry.ru)
    return (head.number, head.gender) if head else (None, None)


def _decide(text: str, masked: str, hits: list, patterns: set):
    """(название, форма или None, падеж) для каждого вхождения."""
    compounds = {id(h) for h in hits if _is_compound(text, h)}
    for chain in _chains(text, hits, compounds):
        ctx = NC.context(text, chain[0].start)
        if ctx.clause_start:
            number, gender = _chain_subject(text, chain)
            if not NC.subject_allowed(text, chain[-1].end, number, gender):
                ctx = NC.UNKNOWN
        case = NC.CASE_NAMES.get(ctx.case or "")
        for i, hit in enumerate(chain):
            ru = hit.entry.ru
            if (hit.start, hit.end) in patterns:
                yield hit, ru, NOT_DECLINED
            elif _english_compound(masked, hit):
                yield hit, None, None
            elif id(hit) in compounds:
                # «Натиск-колоду», «заклинание-цикл»: русская часть не согласуется
                yield hit, None, None
            elif NC.indeclinable(ru):
                yield hit, _capital(ru, ctx, i), case or NOT_DECLINED
            elif ctx.case is None:
                yield hit, None, None
            else:
                form = NC.decline(ru, ctx.case)
                yield hit, (_capital(form, ctx, i) if form else None), case


def _capital(form: str, ctx, index: int) -> str:
    if ctx.capitalize and index == 0:
        return form[:1].upper() + form[1:]
    return form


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


def _dictionary_words(names: dict) -> frozenset:
    """Слова английских названий карт, механик, типов, терминов и жаргона (casefold).

    Такое слово после «от» — не ник: «Урон от Venom» (Volatile Venom), «от taunt».
    """
    lat = TM.latin_config()
    sources = [names.get(key) or {} for key in ("names", "ambiguous", "aliases")]
    sources += [lat.get(key) or {} for key in ("mechanics", "types", "terms", "jargon")]
    sources.append(lat.get("no_equivalent") or [])
    return frozenset(w.casefold() for src in sources for en in src for w in TM._LATIN.findall(en))


@lru_cache(maxsize=1)
def _default_dictionary_words() -> frozenset:
    return _dictionary_words(TM.card_names())


def _allowed_token(
    masked: str, token: TM.Token, official: frozenset, dictionary: frozenset
) -> bool:
    if token.word in official:
        return True
    # «S-тир», «B-тира»: буква тира, пристёгнутая к русскому слову
    if len(token.word) == 1 and token.word.isupper() and _TIER_TAIL.match(masked, token.end):
        return True
    return token.word.casefold() not in dictionary and _after_nick_marker(masked, token.start)


_TIER_TAIL = re.compile(r"-[А-Яа-яЁё]")


def leftover_latin(text: str, names: dict | None = None) -> Counter:
    """Латинские слова тела вне белого списка, ников и официальных названий.

    Ник — одно латинское слово после «от», которого нет в словарях названий
    карт, механик и жаргона.
    """
    masked = TM.mask(text)
    allowed = [
        (h.start, h.end) for h in TM.find_names(text, names, masked) if h.entry.kind in ALLOWED
    ]
    official = _default_official() if names is None else _official_latin_words(names)
    dictionary = _default_dictionary_words() if names is None else _dictionary_words(names)
    left: Counter = Counter()
    for token in TM._latin(masked):
        if any(start <= token.start and token.end <= end for start, end in allowed):
            continue
        if not _allowed_token(masked, token, official, dictionary):
            left[token.word] += 1
    return left


def latin_gate(text: str, names: dict | None = None) -> GateResult:
    before = TM.latin_tokens(text)["count"]
    fixed, log, unresolved = _autofix(text, names)
    left = leftover_latin(fixed, names)
    result = GateResult(text=fixed, replacements=log)
    if log:
        shown = ", ".join(
            f"{r['from']} → {r['to']} ({r['case']}) ×{r['count']}" for r in log[:SHOWN_WORDS]
        )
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
        message = f"латиница в тексте статьи: {shown}"
        if unresolved:
            names_shown = ", ".join(
                f"{r['from']} → {r['to']} ×{r['count']}" for r in unresolved[:SHOWN_WORDS]
            )
            message += (
                f"; без автозамены (падеж не определён или часть составного слова): {names_shown}"
            )
        result.violations.append(
            {
                "kind": "latin_in_body",
                "severity": "error",
                "message": message,
                "suggestion": (
                    "переведите на русский или замените русским названием карты в нужном "
                    "падеже; ник, площадку или бренд добавьте в белый список "
                    "config/terminology.yaml (latin.whitelist)"
                ),
                "words": words,
                "case_unresolved": unresolved,
            }
        )
    result.metrics = {
        "latin_tokens_before_autofix": before,
        "latin_tokens_after_autofix": TM.latin_tokens(fixed)["count"],
        "latin_replaced": sum(r["count"] for r in log),
        "latin_case_unresolved": sum(r["count"] for r in unresolved),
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
