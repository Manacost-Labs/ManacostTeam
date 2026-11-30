"""Метрики текста без модели: латиница, английские названия, конкретика, оговорки, утечки отчёта."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from editorteam import text_metrics as TM

ROOT = Path(__file__).resolve().parents[1]
META_REPORT = ROOT / "meta-report-battlegrounds-36.4-edited.md"

NAMES = {
    "names": {
        "Tasty Lobster": "Вкусный омар",
        "Glambot": "Гламбот",
        "Imp-lusionist": "Бес-иллюзионист",
        "Blizzard": "Снежная буря",
        "Dragon Skull": "Череп дракона",
    },
    "ambiguous": {"Tinker": ["Изобретательность", "Прикладная механика"]},
}


def _suggestions(text: str) -> dict[str, str | None]:
    return {row["en"]: row["ru"] for row in TM.en_card_names(text, names=NAMES)}


# ── latin_tokens ──────────────────────────────────────────────────────────


def test_latin_tokens_skip_markup_links_code_and_deck_codes() -> None:
    text = (
        "---\ntitle: Guide draft\n---\n"
        'Берите [hs_card id="BG36_205"]Наживку[/hs_card] и Glambot.\n'
        "Код: `Tasty Lobster`, ссылка [Patch Notes](https://example.com/patch) "
        "и сайт api.kolodahearthstone.com, адрес https://hsreplay.net/x.\n"
        "```\nGlambot Glambot\n```\n"
        "AAECAZ8FBvoO+w6NFq8Z0xkMtAPlB/0HigIAAA==\n"
        "Сильный shop-buff и Reno-хайролл.\n"
    )

    result = TM.latin_tokens(text)

    assert result["count"] == 3
    assert dict(result["top"]) == {"Glambot": 1, "shop-buff": 1, "Reno": 1}


def test_mixed_script_word_is_not_latin() -> None:
    # «Cледопыт» с латинской C — опечатка в кириллическом слове, а не английское слово
    assert TM.latin_tokens("Cледопыт Гилли и Glambot")["count"] == 1


def test_top_is_limited_to_twenty() -> None:
    text = " ".join(f"Word{i}" for i in range(30))
    result = TM.latin_tokens(text)
    assert result["count"] == 30
    assert len(result["top"]) == 20


# ── en_card_names ─────────────────────────────────────────────────────────


def test_en_card_names_suggest_russian_names_and_mechanics() -> None:
    text = (
        "После нерфа Tasty Lobster звери просели, Glambot держит механизмов, "
        "а Battlecry и Taunt решают бой. Imp-lusionist тоже хорош."
    )

    found = _suggestions(text)

    assert found["Tasty Lobster"] == "Вкусный омар"
    assert found["Glambot"] == "Гламбот"
    assert found["Imp-lusionist"] == "Бес-иллюзионист"
    assert found["Battlecry"] == "Боевой клич"
    assert found["Taunt"] == "Провокация"


def test_longest_name_wins_and_hyphen_variant_matches_mechanic() -> None:
    rows = TM.en_card_names("Dragon Skull и End-of-Turn наги", names=NAMES)
    by_en = {row["en"]: row for row in rows}
    assert by_en["Dragon Skull"]["ru"] == "Череп дракона"
    assert by_en["End of Turn"]["ru"] == "В конце хода"
    assert by_en["End of Turn"]["kind"] == "mechanic"
    assert "Dragon" not in by_en


def test_whitelist_wins_over_card_name_and_ambiguous_has_no_single_ru() -> None:
    rows = {row["en"]: row for row in TM.en_card_names("Blizzard и Tinker", names=NAMES)}
    assert "Blizzard" not in rows  # компания из белого списка, не карта «Снежная буря»
    assert rows["Tinker"]["ru"] is None
    assert rows["Tinker"]["candidates"] == ["Изобретательность", "Прикладная механика"]


def test_mechanic_inside_english_proper_name_is_not_split() -> None:
    found = _suggestions("Сезон: 14, Dark Gifts of Dalaran. Каждый Dark Gift меняет матч.")
    assert found == {"Dark Gift": "тёмный дар"}


def test_lowercase_english_word_is_not_a_card_name() -> None:
    assert "Glambot" not in _suggestions("тут glambot строчными")


# ── concrete_share ────────────────────────────────────────────────────────


def test_concrete_share_counts_numbers_turns_imperatives_classes_and_cards(monkeypatch) -> None:
    monkeypatch.setattr(TM, "_ru_card_names", lambda: frozenset())
    TM._ru_index.cache_clear()
    text = (
        "Ставьте его как можно раньше без лишних раздумий.\n"  # повелительное
        "На 3-м ходу стол уже должен держать удар.\n"  # число и ход
        "Охотник проигрывает этот матч-ап почти всегда.\n"  # класс
        "Это важно понимать каждому игроку.\n"  # пусто
        "Все зависит от того, что происходит вокруг.\n"  # пусто
        "Мы расскажем об этом на сайте подробнее.\n"  # «на сайте» — не повелительное
    )

    try:
        result = TM.concrete_share(text)
    finally:
        TM._ru_index.cache_clear()

    assert result["sentences"] == 6
    assert result["concrete"] == 3
    assert result["share"] == 0.5


def test_concrete_share_recognizes_russian_card_name_in_any_case(monkeypatch) -> None:
    monkeypatch.setattr(TM, "_ru_card_names", lambda: frozenset({"вкусный омар"}))
    TM._ru_index.cache_clear()
    try:
        text = "Без Вкусного омара звери слабеют заметно.\nЭто совсем не так просто объяснить."
        result = TM.concrete_share(text)
    finally:
        TM._ru_index.cache_clear()
    assert result["concrete"] == 1


# ── hedge_density ─────────────────────────────────────────────────────────


def test_hedge_density_uses_config_dictionary() -> None:
    text = "Обычно это работает. Иногда нет, но как правило стол держит. " + "слово " * 17
    result = TM.hedge_density(text)
    assert result["count"] == 3
    assert result["words"] == 27
    assert result["per_1000"] == pytest.approx(111.1, abs=0.1)
    assert TM.config()["hedges"], "словарь оговорок живёт в config/text_metrics.yaml"


# ── report_leak ───────────────────────────────────────────────────────────


def test_report_leak_finds_service_language() -> None:
    text = (
        "Источник — публичный endpoint, фильтр TOP_50_PERCENT и API.\n"
        "Данные содержат survivorship bias, методика описана ниже.\n"
        "**Уверенность:** средняя. Тренд: рост.\n"
    )
    ids = {hit["id"] for hit in TM.report_leaks(text)}
    assert ids == {
        "endpoint",
        "stat_filter",
        "api",
        "survivorship",
        "methodology",
        "confidence_label",
        "trend_label",
    }


def test_report_leak_ignores_urls_domains_and_plain_guide_text() -> None:
    text = (
        "Ссылка [статистика](https://api.kolodahearthstone.com/api/bg) и сайт "
        "api.kolodahearthstone.com.\nНаги уверенно держат топ-4, тренд понятен."
    )
    assert TM.report_leaks(text) == []


# ── измерение и CLI ───────────────────────────────────────────────────────


def test_measure_has_five_metrics() -> None:
    result = TM.measure("Ставьте Glambot на 3-м ходу.", names=NAMES)
    assert set(result) >= {
        "latin_tokens",
        "en_card_names",
        "concrete_share",
        "hedge_density",
        "report_leak",
    }


def test_cli_json_output(tmp_path, capsys) -> None:
    article = tmp_path / "статья.md"
    article.write_text("Ставьте Battlecry и endpoint API.", encoding="utf-8")
    assert TM.main([str(article), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["latin_tokens"]["count"] == 3
    assert {hit["id"] for hit in payload["report_leak"]} == {"endpoint", "api"}


def test_build_names_keeps_unique_and_ambiguous() -> None:
    en = [
        {"id": "A1", "name": "Glambot", "collectible": True},
        {"id": "B1", "name": "Tinker", "collectible": True},
        {"id": "B2", "name": "Tinker", "set": "BATTLEGROUNDS", "type": "BATTLEGROUND_SPELL"},
        {"id": "C1", "name": "Some Enchantment", "type": "ENCHANTMENT"},
    ]
    ru = [
        {"id": "A1", "name": "Гламбот"},
        {"id": "B1", "name": "Изобретательность"},
        {"id": "B2", "name": "Прикладная механика"},
        {"id": "C1", "name": "Чары"},
    ]
    snap = TM.build_names(en, ru)
    assert snap["names"] == {"Glambot": "Гламбот"}
    assert snap["ambiguous"] == {"Tinker": ["Изобретательность", "Прикладная механика"]}


# ── приёмка на реальном выходе ────────────────────────────────────────────


def test_meta_report_acceptance_uses_committed_snapshot() -> None:
    text = META_REPORT.read_text(encoding="utf-8")
    result = TM.measure(text)
    assert result["latin_tokens"]["count"] >= 200
    found = {row["en"]: row["ru"] for row in result["en_card_names"]}
    for en in ("Tasty Lobster", "Glambot", "Battlecry", "Taunt"):
        assert found.get(en), en
    assert result["report_leak"], "в мета-отчёте есть endpoint и TOP_50_PERCENT"
