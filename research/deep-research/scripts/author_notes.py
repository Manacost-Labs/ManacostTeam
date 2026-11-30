#!/usr/bin/env python3
"""Turn an owner's plain Markdown notes into author_note experience cards.

The owner writes one thesis per line in free form («против агро держу X»,
«если комбо сорвалось, добиваю заклинаниями»). This script, without any model
call, splits each line into condition, action, reason and cost of a mistake,
picks ``advice_form`` heuristically and writes provenance records bound to the
SHA-256 of the notes file: one Source ``author_note``, and one Evidence, one
attributed opinion Claim and one decision card per line. Every card is checked
with ``claim_semantics.experience_errors`` before anything is written.

The heuristics only split the owner's own words. They never add a reason, a
number or a step: a missing reason becomes «причина не названа», and a line
without a condition is rejected with its line number.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from claim_semantics import ADVICE_FORMS, NO_ADVICE_REASON, experience_errors
from search_support import MIN_EXCERPT_WORDS, quote_in_text

SOURCE_TYPE = "author_note"
TOOL = "author_notes.py"
META_KEYS = {"автор": "author", "дата": "date", "колода": "deck", "формат": "format",
             "режим": "mode", "патч": "patch", "тема": "topic"}
TAGS = {"порог": "threshold", "порядок": "order", "запрет": "prohibition",
        "запас": "fallback", "ловушка": "trap", "уровень": "skill_gated"}
CONDITION_HINT = ("добавьте, когда это работает: «если …», «когда …», «против …», "
                  "«при …», «на N ходу», «с монетой»")
FORM_HINT = "добавьте в начало строки метку [порог], [порядок], [запрет], [запас], [ловушка] или [уровень: кому]"

_FLAGS = re.IGNORECASE
_LIST_MARKER = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+")
_TAG = re.compile(r"^\[(порог|порядок|запрет|запас|ловушка|уровень)(?::\s*([^\]]+))?\]\s*", _FLAGS)
_META = re.compile(r"^\s*([А-Яа-яЁё]+)\s*:\s*(.+?)\s*$")
_WORD = re.compile(r"[\wё]+(?:-[\wё]+)*|[^\w\s]", _FLAGS)

# Conditions: whole clauses up to punctuation, or short marked phrases.
_CLAUSE = re.compile(r"\b(?:если|когда|пока|как только|после того как)\b[^,;:—–]*", _FLAGS)
_TURN = re.compile(r"\b(?:на|до|с|со|после|к|начиная\s+с)\s+(?:\d+(?:-?(?:м|й|го|му|ом))?|[а-яё]+(?:ом|ем|ого|его|ому|ему))\s+ход\w*", _FLAGS)
_TAVERN = re.compile(r"\bна\s+(?:\d+(?:-?(?:м|й|ом))?|[а-яё]+(?:ом|ем))\s+уровн\w*(?:\s+таверн\w*)?|\bна\s+таверне\s+\d+", _FLAGS)
_COIN = re.compile(r"\b(?:с|без|на)\s+моне\w+", _FLAGS)
_STAGE = re.compile(r"\bв\s+(?:мулиган\w*|начале\s+(?:партии|игры)|конце\s+(?:партии|игры)"
                    r"|(?:ранней|поздней|долгой|затяжной)\s+(?:игре|стадии)|(?:раннюю|позднюю)\s+игру)", _FLAGS)
_WALK_MARKERS = re.compile(r"\b(?:против|при|в\s+лобби\s+(?:с|без)|в\s+матчапе\s+(?:с|против))\b", _FLAGS)
# «При этом», «при всём», «при том» без существительного — связки, а не условие.
_CONNECTIVE_WORDS = {"этом", "том", "всём", "всем", "чём", "чем"}
_STOP_WORDS = {"не", "ни", "сначала", "затем", "потом", "всегда", "лучше", "обычно", "часто", "только",
               "сразу", "никогда", "нельзя", "можно", "стоит", "надо", "нужно", "ловушка", "ошибка",
               "если", "когда", "пока", "иначе", "чтобы", "потому", "так", "ведь", "а", "но", "уже"}
_COMPARATIVE = {"меньше", "больше", "выше", "ниже", "ещё", "еще", "более", "менее"}

_REASON = re.compile(r",?\s*\b(потому что|так как|поскольку|ведь|чтобы)\b\s*([^;]*?)(?=,\s*иначе\b|;|$)", _FLAGS)
_COST = re.compile(r",?\s*\bиначе\b\s*([^;]*)", _FLAGS)

_TRAP = re.compile(r"\b(?:ловушк\w*|ошибк\w*|ошиба\w*|соблазн\w*|кажется|не\s+ведит\w*|не\s+ведусь|подвод\w*)", _FLAGS)
_AUDIENCE = (
    (re.compile(r"\bновичк\w*", _FLAGS), "новички"),
    (re.compile(r"\bначинающ\w*", _FLAGS), "начинающие игроки"),
    (re.compile(r"\bопытн\w*", _FLAGS), "опытные игроки"),
    (re.compile(r"\bпродвинут\w*", _FLAGS), "продвинутые игроки"),
    (re.compile(r"\bсильн\w+\s+игрок\w*", _FLAGS), "сильные игроки"),
)
_STEP_SPLIT = re.compile(r"\s*(?:→|->|=>)\s*|,?\s*\b(?:а\s+затем|а\s+потом|затем|потом|после\s+этого|дальше)\b\s*", _FLAGS)
_ORDER_START = re.compile(r"^\s*(?:сначала|первым\s+делом)\s+", _FLAGS)
_ORDER_HINT = re.compile(r"→|->|=>|\b(?:сначала|первым\s+делом|затем|потом|после\s+этого)\b", _FLAGS)
_UNITS = (("ход", "ход"), ("ман", "мана"), ("карт", "карты"), ("здоров", "здоровье"), ("хп", "здоровье"),
          ("золот", "золото"), ("урон", "урон"), ("уров", "уровень"), ("существ", "существа"),
          ("заклинан", "заклинания"), ("брон", "броня"), ("таверн", "уровень таверны"), ("монет", "монеты"))
_NUMBER = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*\+?\s*(?:-?(?:м|й|го|му|ом|х)\b)?\s*(ход\w*|ман\w*|карт\w*|здоров\w*"
                     r"|хп\b|золот\w*|урон\w*|уров\w*|существ\w*|заклинан\w*|брон\w*|таверн\w*|монет\w*)", _FLAGS)
_FALLBACK = re.compile(r"\bесли\s+(?:[\wё-]+\s+){0,3}?(?:не|нет|сорвал\w*|потерял\w*|сломал\w*|убили)\b"
                       r"|\bзапасн\w*|\bв\s+крайнем\s+случае\b|\bплан\s+б\b|\bвместо\b", _FLAGS)
_BAN = re.compile(r"\b(?:не|нельзя|никогда|ни\s+в\s+коем\s+случае)\b", _FLAGS)
# Запрет — отрицание или то, что отдают в мулигане. «Держу/оставляю» — что сохранить, это не запрет.
_PROHIBITION = re.compile(_BAN.pattern + r"|\b(?:выкид|сбрас|выбрас|меня|мулиган)\w*", _FLAGS)


class AuthorNotesError(ValueError):
    """Every rejected line with its number, so the owner can fix them at once."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("Заметки не приняты:\n" + "\n".join(f"  {item}" for item in problems))


def _walk(text: str, start: int, *, max_words: int, numbers: bool) -> int:
    """End of a short phrase after a marker; stops at punctuation and action words."""
    end, words, comparative = start, 0, False
    for match in _WORD.finditer(text, start):
        token = match.group(0).lower()
        if not token[0].isalnum():
            break
        if token in ("и", "или") and not comparative:
            following = _WORD.search(text, match.end())
            if following and following.group(0).lower() in _COMPARATIVE:
                comparative = True
                end = match.end()
                continue
            break
        if comparative or token in _COMPARATIVE:
            end, comparative = match.end(), False
            continue
        if token.isdigit() and not numbers:
            break
        if (token in _STOP_WORDS or token.endswith(("ть", "ться", "чь", "те"))
                or (token[-1] in "ую" and not token.isdigit() and words)):
            break
        end, words = match.end(), words + 1
        if words >= max_words:
            break
    return end if words else start


def _spans(text: str) -> list[tuple[int, int]]:
    spans = [m.span() for pattern in (_CLAUSE, _TURN, _TAVERN, _COIN, _STAGE) for m in pattern.finditer(text)]
    for marker in _WALK_MARKERS.finditer(text):
        lowered = marker.group(0).lower()
        end = _walk(text, marker.end(), max_words=4 if lowered == "при" else 3, numbers=lowered == "при")
        words = {word.lower() for word in _WORD.findall(text[marker.end():end])}
        if end > marker.end() and not (lowered == "при" and words <= _CONNECTIVE_WORDS):
            spans.append((marker.start(), end))
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return [(start, len(text[:end].rstrip())) for start, end in merged]


def _mask(text: str, spans: list[tuple[int, int]]) -> str:
    for start, end in spans:
        text = text[:start] + " " * (end - start) + text[end:]
    return text


def _clean(value: str) -> str:
    value = re.sub(r"\s+", " ", value)
    value = re.sub(r"\s+([,;:.!?])", r"\1", value)
    value = re.sub(r"([,;:—–])(?:\s*[,;:—–])+", r"\1", value)
    value = value.strip(" ,;:—–-.")
    return value[:1].upper() + value[1:] if value else value


def _threshold(text: str) -> tuple[dict | None, str]:
    match = _NUMBER.search(text)
    if not match:
        return None, ""
    raw, unit_word = match.group(1).replace(",", "."), match.group(2).lower()
    value: int | float = float(raw) if "." in raw else int(raw)
    unit = next(name for stem, name in _UNITS if unit_word.startswith(stem))
    return {"value": value, "unit": unit}, match.group(0)


def _steps(action: str) -> list[str]:
    parts = [_clean(part) for part in _STEP_SPLIT.split(_ORDER_START.sub("", action))]
    return [part for part in parts if part]


def analyse_line(thesis: str, line: int) -> tuple[dict | None, list[str]]:
    """Split one thesis into card fields; return problems instead of guessing."""
    tag = _TAG.match(thesis)
    forced, tag_value = (TAGS[tag.group(1).lower()], (tag.group(2) or "").strip()) if tag else (None, "")
    quote = thesis[tag.end():].strip() if tag else thesis
    body = quote.rstrip(" .!")
    problems: list[str] = []
    if len(quote.split()) < MIN_EXCERPT_WORDS:
        problems.append(f"строка {line}: слишком коротко для проверяемой цитаты — нужно не меньше "
                        f"{MIN_EXCERPT_WORDS} слов: «{quote}»")

    reason_match = _REASON.search(body)
    cost_match = _COST.search(body)
    taken = [m.span() for m in (reason_match, cost_match) if m]
    condition_spans = _spans(_mask(body, taken))
    conditions = [_clean(body[start:end]) for start, end in condition_spans]
    conditions = [item[:1].lower() + item[1:] for item in conditions if item]
    if not conditions:
        problems.append(f"строка {line}: нет условия — {CONDITION_HINT}: «{quote}»")
    action = _clean(_mask(body, taken + condition_spans))
    if not action:
        problems.append(f"строка {line}: нет действия — что вы делаете в этой ситуации: «{quote}»")

    # Форму определяют слова самого совета, а не названной причины или цены ошибки.
    core = _mask(body, taken)
    threshold, threshold_text = _threshold(core)
    steps = _steps(action) if _ORDER_HINT.search(action) else []
    audience = tag_value if forced == "skill_gated" and tag_value else next(
        (name for pattern, name in _AUDIENCE if pattern.search(core)), "")
    trap, fallback, prohibition = (pattern.search(core) for pattern in (_TRAP, _FALLBACK, _PROHIBITION))
    # Отрицание в самом действии — запрет, даже если «нет» стоит в условии («если у них нет зачистки»).
    ban = _BAN.search(action)
    if forced:
        form, basis = forced, f"метка [{tag.group(1).lower()}]"
    elif trap:
        form, basis = "trap", f"маркер «{trap.group(0)}»"
    elif audience:
        form, basis = "skill_gated", f"адресат «{audience}»"
    elif len(steps) >= 2:
        form, basis = "order", "шаги через «сначала/затем/потом/→»"
    elif threshold:
        form, basis = "threshold", f"число с единицей «{threshold_text.strip()}»"
    elif ban:
        form, basis = "prohibition", f"отрицание в действии «{ban.group(0)}»"
    elif fallback:
        form, basis = "fallback", f"маркер «{fallback.group(0)}»"
    elif prohibition:
        form, basis = "prohibition", f"маркер «{prohibition.group(0)}»"
    else:
        problems.append(f"строка {line}: не удалось определить форму совета — {FORM_HINT}: «{quote}»")
        return None, problems
    if form == "order" and len(steps) < 2:
        problems.append(f"строка {line}: для порядка нужны хотя бы два шага через «затем», «потом» или «→»")
    if form == "threshold" and not threshold:
        problems.append(f"строка {line}: для порога нужно число с единицей, например «на 5 ходу» или «4 карты»")
    if form == "skill_gated" and not audience:
        problems.append(f"строка {line}: для уровня укажите адресата, например [уровень: новички]")
    if problems:
        return None, problems

    fields: dict = {"quote": quote, "condition": ", ".join(conditions), "action": action, "advice_form": form,
                    "advice_form_basis": basis, "line": line}
    if reason_match:
        marker, clause = reason_match.group(1).lower(), _clean(reason_match.group(2))
        reason = f"чтобы {clause[:1].lower()}{clause[1:]}" if marker == "чтобы" else clause
        fields["reason"] = reason or NO_ADVICE_REASON
    else:
        fields["reason"] = NO_ADVICE_REASON
    if cost_match and _clean(cost_match.group(1)):
        fields["error_cost"] = _clean(cost_match.group(1))
    if form == "order":
        fields["steps"] = steps
    if form == "threshold":
        fields["threshold"] = threshold
    if form == "skill_gated":
        fields["audience"] = audience
    return fields, []


def parse_notes(text: str) -> tuple[dict, list[dict]]:
    """Return (metadata, theses) from notes; raise AuthorNotesError with line numbers."""
    meta: dict[str, str] = {}
    theses: list[dict] = []
    problems: list[str] = []
    fenced = False
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip().lstrip("﻿")
        if line.startswith("```"):
            fenced = not fenced
            continue
        if fenced or not line or line.startswith(("#", "<!--", "---", "***", "___")):
            continue
        meta_match = _META.match(line)
        if meta_match and meta_match.group(1).lower() in META_KEYS:
            meta[META_KEYS[meta_match.group(1).lower()]] = meta_match.group(2)
            continue
        thesis = _LIST_MARKER.sub("", line).strip()
        if not thesis:
            continue
        fields, line_problems = analyse_line(thesis, number)
        problems.extend(line_problems)
        if fields:
            theses.append(fields)
    if not theses and not problems:
        problems.append("в заметках нет ни одного тезиса: пишите по одному совету в строке")
    if problems:
        raise AuthorNotesError(problems)
    return meta, theses


def _question(condition: str) -> str:
    joiner = ", " if re.match(r"(?:если|когда|пока|как только|после того как)\b", condition) else " "
    return f"Что делать{joiner}{condition}?"


def build_package(data: bytes, *, author: str | None = None, note_date: str | None = None,
                  notes_name: str = "notes.md", now: str | None = None) -> dict:
    """Records for one notes file; ``snapshot_path`` is relative to the bundle root."""
    normalized = data.replace(b"\r\n", b"\n")
    digest = hashlib.sha256(normalized).hexdigest()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AuthorNotesError(["файл заметок должен быть в кодировке UTF-8"]) from exc
    meta, theses = parse_notes(text)
    author = (author or meta.get("author") or "").strip()
    note_date = (note_date or meta.get("date") or "").strip()
    problems = []
    if not author:
        problems.append("не указан автор: строка «Автор: …» в заметках или --author")
    try:
        date.fromisoformat(note_date)
    except ValueError:
        problems.append("не указана дата в формате ГГГГ-ММ-ДД: строка «Дата: …» в заметках или --date")
    if problems:
        raise AuthorNotesError(problems)
    stamp = now or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    short = digest[:12]
    source_id = f"SRC-AN-{short}"
    source = {
        "source_id": source_id,
        "title": f"Заметки автора: {author} ({note_date})",
        "author": author,
        "published_at": note_date,
        "accessed_at": stamp,
        "source_type": SOURCE_TYPE,
        "platform": "author_notes",
        "access_integrity": "full_text",
        "lineage_id": f"author-notes-{short}",
        "mutable": False,
        "snapshot_path": f"snapshots/{source_id}.md",
        "fingerprint_status": "verified",
        "content_sha256": digest,
        "content_bytes": len(normalized),
        "fingerprinted_at": stamp,
        "retrieved_by": TOOL,
        "notes_file": Path(notes_name).name,
        **({"notes_context": {k: v for k, v in meta.items() if k not in ("author", "date")}}
           if meta.keys() - {"author", "date"} else {}),
    }
    evidence, claims, cards = [], [], []
    for item in theses:
        suffix = f"{short}-L{item['line']:03d}"
        evidence_id, claim_id = f"EVD-AN-{suffix}", f"CLM-AN-{suffix}"
        evidence.append({
            "evidence_id": evidence_id,
            "source_id": source_id,
            "claim_ids": [claim_id],
            "relationship": "supports",
            "locator": {"paragraph_or_anchor": f"строка {item['line']}"},
            "exact_excerpt": item["quote"],
            "source_statement_or_researcher_inference": "source_statement",
            "evidence_type": "opinion",
            "directness": "direct",
            "scope_limitations": ["личная практика автора; распространённость не измерена"],
        })
        claim = {
            "claim_id": claim_id,
            "claim": item["quote"],
            "claim_kind": "opinion",
            "attribution": {"name": author, "source_id": source_id},
            "claim_class": "strategic",
            "importance": "supporting",
            "status": "supported_with_conditions",
            "confidence": "MEDIUM",
            "confidence_reason": "Личная практика автора; нужен независимый семантический аудит.",
            "scope": {"conditions": [item["condition"]]},
            "supporting_evidence_ids": [evidence_id],
            "challenging_evidence_ids": [],
        }
        if item["reason"] != NO_ADVICE_REASON:
            claim["reason"] = item["reason"]
        claims.append(claim)
        card = {
            "card_id": f"DC-AN-{suffix}",
            "kind": "observed",
            "status": "supported",
            "question": _question(item["condition"]),
            "advice_form": item["advice_form"],
            "advice_form_basis": item["advice_form_basis"],
            "first_person": True,
            "condition": item["condition"],
            "reason": item["reason"],
            "fields": {"action": {"text": item["action"], "claim_ids": [claim_id], "evidence_refs": [evidence_id]}},
            "experience_source": {"kind": SOURCE_TYPE, "source_id": source_id, "evidence_id": evidence_id,
                                  "author": author, "date": note_date, "quote": item["quote"]},
            "notes_line": item["line"],
        }
        for key in ("error_cost", "steps", "threshold", "audience"):
            if key in item:
                card[key] = item[key]
        cards.append(card)
    _self_check(text, source, evidence, claims, cards)
    return {"source": source, "evidence": evidence, "claims": claims, "decision_cards": cards}


def _self_check(text: str, source: dict, evidence: list, claims: list, cards: list) -> None:
    by_evidence = {row["evidence_id"]: row for row in evidence}
    by_claim = {row["claim_id"]: row for row in claims}
    problems = []
    for card in cards:
        line = card["notes_line"]
        if not quote_in_text(text, card["experience_source"]["quote"]):
            problems.append(f"строка {line}: цитата не находится в файле заметок; уберите многоточие")
        problems.extend(f"строка {line}: {error}" for error in
                        experience_errors(card, by_claim, by_evidence, {source["source_id"]: source}))
    if problems:
        raise AuthorNotesError(problems)


def _ledger_ids(path: Path, field: str) -> set[str]:
    if not path.is_file():
        return set()
    return {json.loads(line).get(field) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}


def import_notes(notes: Path, run: Path, *, author: str | None = None, note_date: str | None = None,
                 append: bool = False) -> dict:
    """Validate notes, save the snapshot and package; optionally append the ledgers."""
    notes, run = Path(notes), Path(run)
    if not run.is_dir():
        raise AuthorNotesError([f"каталог запуска не найден: {run}"])
    data = notes.read_bytes()
    package = build_package(data, author=author, note_date=note_date, notes_name=notes.name)
    source = package["source"]
    ledgers = (("sources.jsonl", "source_id", [source]), ("evidence.jsonl", "evidence_id", package["evidence"]),
               ("claims.jsonl", "claim_id", package["claims"]))
    if append:
        clashes = [row[field] for name, field, rows in ledgers for row in rows
                   if row[field] in _ledger_ids(run / name, field)]
        if clashes:
            raise AuthorNotesError([f"эти заметки уже импортированы в {run}: {clashes[0]}"])
    snapshot = run / source["snapshot_path"]
    if snapshot.is_file() and hashlib.sha256(snapshot.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != source["content_sha256"]:
        raise AuthorNotesError([f"снимок {source['snapshot_path']} уже существует с другим содержимым"])
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    if not snapshot.is_file():
        snapshot.write_bytes(data)
    target = run / "author-notes" / f"{source['source_id']}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if append:
        for name, _, rows in ledgers:
            with (run / name).open("a", encoding="utf-8", newline="\n") as handle:
                handle.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    forms = {form: 0 for form in ADVICE_FORMS}
    for card in package["decision_cards"]:
        forms[card["advice_form"]] += 1
    return {"source_id": source["source_id"], "content_sha256": source["content_sha256"],
            "snapshot_path": source["snapshot_path"], "package": str(target.relative_to(run)).replace("\\", "/"),
            "cards": len(package["decision_cards"]), "forms": forms, "appended": append}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("notes", type=Path, help="Markdown-файл заметок: один тезис в строке")
    parser.add_argument("--run", type=Path, required=True, help="каталог research bundle")
    parser.add_argument("--author", help="имя или ник автора (иначе строка «Автор: …» в заметках)")
    parser.add_argument("--date", dest="note_date", help="дата заметок ГГГГ-ММ-ДД (иначе строка «Дата: …»)")
    parser.add_argument("--append", action="store_true",
                        help="дописать source/evidence/claims в ledgers запуска (повторный импорт запрещён)")
    args = parser.parse_args(argv)
    try:
        result = import_notes(args.notes, args.run, author=args.author, note_date=args.note_date, append=args.append)
    except AuthorNotesError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
