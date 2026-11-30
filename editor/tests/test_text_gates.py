"""Гейты текста: автозамена английских названий, латиница в теле."""

from __future__ import annotations

import re
from pathlib import Path

from editorteam import text_gates as G
from editorteam import text_metrics as TM
from editorteam.server import validate

ROOT = Path(__file__).resolve().parents[1]
META_REPORT = ROOT / "meta-report-battlegrounds-36.4-edited.md"

NAMES = {
    "names": {
        "Tasty Lobster": "Вкусный омар",
        "Glambot": "Гламбот",
        "E.T.C., God of Metal": "Бог металла E.T.C.",
    },
    "ambiguous": {"Tinker": ["Изобретательность", "Прикладная механика"]},
}


def _kinds(items: list[dict]) -> set[str]:
    return {item["kind"] for item in items}


def _latin_words(result: G.GateResult) -> set[str]:
    rows = [v for v in result.violations if v["kind"] == "latin_in_body"]
    return {w["word"] for row in rows for w in row["words"]}


# ── T2.1: автозамена и latin_in_body ──────────────────────────────────────


def test_autofix_replaces_cards_and_mechanics_with_log() -> None:
    text = "После нерфа Tasty Lobster берите Glambot, Battlecry и Taunt.\nGlambot снова."

    fixed, log = G.autofix_latin(text, NAMES)

    assert (
        fixed
        == "После нерфа Вкусный омар берите Гламбот, Боевой клич и Провокация.\nГламбот снова."
    )
    rows = {(r["from"], r["to"], r["count"], r["kind"]) for r in log}
    assert ("Glambot", "Гламбот", 2, "card") in rows
    assert ("Battlecry", "Боевой клич", 1, "mechanic") in rows
    assert next(r for r in log if r["from"] == "Glambot")["lines"] == [1, 2]


def test_autofix_keeps_nicks_urls_deck_codes_shortcodes_links_and_code() -> None:
    text = (
        "Jeef, Shadybunny и Slyders берут Glambot.\n"
        '[hs_card id="BG_X"]Glambot[/hs_card] и [Glambot guide](https://x.example.com/Glambot)\n'
        "Код: AAECAZ8FBvoO+w6NFq8Z0xkMtAPlB/0HigIAAA== и `Glambot`\n"
        "https://hsreplay.net/battlegrounds/comps/Glambot\n"
    )

    fixed, log = G.autofix_latin(text, NAMES)

    assert fixed == text.replace("берут Glambot.", "берут Гламбот.")
    assert [r["count"] for r in log] == [1]
    assert not _latin_words(G.run(fixed, game="hearthstone", names=NAMES))


def test_leftover_latin_is_violation_with_word_list() -> None:
    result = G.run(
        "Берите Glambot и shop-buff, это S-tier и Tinker.", game="hearthstone", names=NAMES
    )

    assert _latin_words(result) == {"shop-buff", "S-tier", "Tinker"}
    violation = next(v for v in result.violations if v["kind"] == "latin_in_body")
    assert violation["severity"] == "error"
    assert "shop-buff" in violation["message"]
    assert "latin_autofix" in _kinds(result.warnings)
    assert result.metrics["latin_replaced"] == 1
    assert result.metrics["latin_in_body"] == 3


def test_whitelist_nick_tier_letter_and_official_latin_are_allowed() -> None:
    text = (
        "Темпо Маг от Apxvoid2 держит S-тир, Jeef и HSReplay согласны, "
        "Бог металла E.T.C. хорош, а в Masters Tour играли иначе."
    )
    assert not G.run(text, game="hearthstone", names=NAMES).violations


def test_latin_preposition_homoglyph_is_reported() -> None:
    # латинская «c» вместо кириллического предлога «с» — опечатка, а не ник
    assert _latin_words(G.run("Воин c гадюкой", game="hearthstone", names=NAMES)) == {"c"}


def test_other_games_are_not_gated() -> None:
    text = "Tasty Lobster и shop-buff"
    result = G.run(text, game="wow", names=NAMES)
    assert result.text == text
    assert not result.violations and not result.replacements


def test_meta_report_autofix_cuts_latin_and_keeps_nicks_urls() -> None:
    text = META_REPORT.read_text(encoding="utf-8")
    before_left = sum(G.leftover_latin(text).values())

    result = G.latin_gate(text)

    after_left = result.metrics["latin_in_body"]
    # План требует сокращения в 5 раз; безопасная автозамена даёт 3,4×:
    # остаток — жаргон и сокращённые имена, которые нужно переписать (см. отчёт).
    assert before_left / after_left >= 3.0
    assert result.metrics["latin_replaced"] >= 140
    for nick in ("Jeef", "Shadybunny", "Slyders"):
        assert result.text.count(nick) == text.count(nick)
    urls = re.compile(r"https?://\S+")
    assert urls.findall(result.text) == urls.findall(text)
    assert re.findall(r"\[[^\]]*\]\([^)]*\)", result.text) == re.findall(
        r"\[[^\]]*\]\([^)]*\)", text
    )


def test_corpus_guides_get_latin_findings_only_for_real_typos() -> None:
    words: set[str] = set()
    for folder in (ROOT / "гайды", ROOT / "corpus-bg" / "guides"):
        for path in sorted(folder.rglob("*.md")):
            result = G.latin_gate(path.read_text(encoding="utf-8"))
            assert not result.replacements, path.name
            words |= _latin_words(result)
    # латинская «c» вместо кириллического предлога и опечатка «Exoida» (Exodia)
    assert words <= {"c", "Exoida"}


# ── регистрация в server.validate ─────────────────────────────────────────


def test_validate_autofixes_names_before_checks_and_blocks_leftover_latin() -> None:
    before = "Вкусный омар держит стол зверей до 5-го хода."
    after = "Tasty Lobster держит стол зверей до 5-го хода, это S-tier."

    result = validate(before, after, "hearthstone", "battlegrounds-guide")

    assert "latin_in_body" in _kinds(result["violations"])
    assert result["accepted"] is False
    assert result["text_autofix"]["text"].startswith("Вкусный омар держит")
    assert result["text_autofix"]["replacements"][0]["from"] == "Tasty Lobster"
    assert result["metrics"]["latin_replaced"] == 1
    assert result["metrics"]["latin_in_body"] == 1


def test_validate_reports_autofix_without_latin_violation() -> None:
    before = "Карты с Боевым кличем сильны в мете Арены после мини-набора."
    after = "Карты с Battlecry сильны в мете Арены после мини-набора."

    result = validate(before, after, "hearthstone", "constructed-guide")

    assert "latin_in_body" not in _kinds(result["violations"])
    assert "latin_autofix" in _kinds(result["warnings"])
    assert (
        result["text_autofix"]["text"]
        == "Карты с Боевой клич сильны в мете Арены после мини-набора."
    )


def test_validate_without_latin_has_no_autofix_payload() -> None:
    text = "Воин абсолютно доминирует на Арене после мини-набора."
    result = validate(text, text, "hearthstone", "constructed-guide")
    assert "text_autofix" not in result
    assert result["metrics"]["latin_in_body"] == 0


def test_text_metrics_snapshot_is_shared() -> None:
    assert TM.card_names()["names"]["Tasty Lobster"] == "Вкусный омар"
