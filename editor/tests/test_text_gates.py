"""Гейты текста: автозамена английских названий, латиница в теле."""

from __future__ import annotations

import re
from pathlib import Path

from editorteam import profiles as P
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
    text = "Tasty Lobster слабеет. Играйте с Glambot, Battlecry и Taunt.\nGlambot снова."

    fixed, log = G.autofix_latin(text, NAMES)

    assert fixed == (
        "Вкусный омар слабеет. Играйте с Гламботом, Боевым кличем и Провокацией.\nГламбот снова."
    )
    rows = {(r["from"], r["to"], r["count"], r["kind"], r["case"]) for r in log}
    assert ("Glambot", "Гламботом", 1, "card", "творительный") in rows
    assert ("Glambot", "Гламбот", 1, "card", "именительный") in rows
    assert ("Battlecry", "Боевым кличем", 1, "mechanic", "творительный") in rows
    assert ("Tasty Lobster", "Вкусный омар", 1, "card", "именительный") in rows
    assert next(r for r in log if r["to"] == "Гламботом")["lines"] == [1]


def test_autofix_keeps_nicks_urls_deck_codes_shortcodes_links_and_code() -> None:
    text = (
        "Jeef, Shadybunny и Slyders играют с Glambot.\n"
        '[hs_card id="BG_X"]Glambot[/hs_card] и [Glambot guide](https://x.example.com/Glambot)\n'
        "Код: AAECAZ8FBvoO+w6NFq8Z0xkMtAPlB/0HigIAAA== и `Glambot`\n"
        "https://hsreplay.net/battlegrounds/comps/Glambot\n"
    )

    fixed, log = G.autofix_latin(text, NAMES)

    assert fixed == text.replace("с Glambot.", "с Гламботом.")
    assert [r["count"] for r in log] == [1]
    assert not _latin_words(G.run(fixed, game="hearthstone", names=NAMES))


def test_leftover_latin_is_violation_with_word_list() -> None:
    result = G.run(
        "Играйте с Glambot и utility, это scam и Tinker.", game="hearthstone", names=NAMES
    )

    assert _latin_words(result) == {"utility", "scam", "Tinker"}
    violation = next(v for v in result.violations if v["kind"] == "latin_in_body")
    assert violation["severity"] == "error"
    assert "utility" in violation["message"]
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
    # Приёмка T2.1 «в 5 раз» (T2.1b: 322 → 64) держалась на подстановке
    # именительного падежа в любом контексте: «с Боевой клич», «при Балинда
    # Каменный Очаг», «Провокация держите». С T2.1c русское название ставится,
    # только где падеж определён и склонение надёжно; остальные вхождения —
    # latin_in_body для переплавки (грамматика важнее метрики). Факт: 322 → 260
    # (в 1,24 раза), 44 замены. T2.1d: запятая без союза не переносит падеж
    # («двигатель: Glambot, Warcry Totem с …» — второе название не заменяется):
    # 322 → 264, 42 замены. Составные слова («combo-раса», «Reborn-…»,
    # «Glambot-мидгейм») не заменяются: 322 → 273, 33 замены; разбивка —
    # docs/text-gates-calibration.md. Порог — достигнутый уровень, не ниже.
    assert after_left <= 273
    assert before_left / after_left >= 322 / 273
    assert result.metrics["latin_replaced"] >= 33
    assert all(r["case"] for r in result.replacements)
    for nick in ("Jeef", "Shadybunny", "Slyders"):
        assert result.text.count(nick) == text.count(nick)
    urls = re.compile(r"https?://\S+")
    assert urls.findall(result.text) == urls.findall(text)
    assert re.findall(r"\[[^\]]*\]\([^)]*\)", result.text) == re.findall(
        r"\[[^\]]*\]\([^)]*\)", text
    )


CORPUS_FOLDERS = (ROOT / "гайды", ROOT / "corpus" / "guides", ROOT / "corpus-bg" / "guides")
# латинская «c» вместо кириллического предлога и опечатка «Exoida» (Exodia)
REAL_TYPOS = {"c", "Exoida"}


def _approved_corpus() -> list[tuple[Path, str]]:
    """Одобренные тексты корпусов: (путь, профиль) из манифестов."""
    import json

    out = []
    for corpus in ("corpus", "corpus-bg"):
        manifest = json.loads((ROOT / corpus / "manifest.json").read_text(encoding="utf-8"))
        for item in manifest["guides"]:
            if item["status"] == "approved":
                out.append((ROOT / item["path"], item["genre"]))
    return out


def test_corpus_guides_get_latin_findings_only_for_real_typos() -> None:
    words: set[str] = set()
    for folder in CORPUS_FOLDERS:
        paths = sorted(folder.rglob("*.md"))
        assert paths, folder
        for path in paths:
            result = G.latin_gate(path.read_text(encoding="utf-8"))
            assert not result.replacements, path.name
            words |= _latin_words(result)
    assert words <= REAL_TYPOS


def test_validate_passes_approved_corpus_latin_except_real_typos() -> None:
    approved = _approved_corpus()
    assert {genre for _, genre in approved} >= {"constructed-guide", "battlegrounds-guide"}
    for path, genre in approved:
        text = path.read_text(encoding="utf-8")
        result = validate(text, text, "hearthstone", genre)
        latin = {
            w["word"]
            for v in result["violations"]
            if v["kind"] == "latin_in_body"
            for w in v["words"]
        }
        assert latin <= REAL_TYPOS, (path.name, latin)
        assert "text_autofix" not in result, path.name


# ── регистрация в server.validate ─────────────────────────────────────────


def test_validate_autofixes_names_before_checks_and_blocks_leftover_latin() -> None:
    before = "Вкусный омар держит стол зверей до 5-го хода."
    after = "Tasty Lobster держит стол зверей до 5-го хода, это scam."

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
        == "Карты с Боевым кличем сильны в мете Арены после мини-набора."
    )


def test_validate_without_latin_has_no_autofix_payload() -> None:
    text = "Воин абсолютно доминирует на Арене после мини-набора."
    result = validate(text, text, "hearthstone", "constructed-guide")
    assert "text_autofix" not in result
    assert result["metrics"]["latin_in_body"] == 0


def test_text_metrics_snapshot_is_shared() -> None:
    assert TM.card_names()["names"]["Tasty Lobster"] == "Вкусный омар"


# ── T2.2: служебный язык и конкретика ─────────────────────────────────────

ABSTRACT = "Это важно понимать каждому игроку в любой ситуации. "
CONCRETE = "Ставьте Глимбота на 3-м ходу. "


def test_report_leak_is_violation_with_lines() -> None:
    text = "Наги держат топ-4.\nИсточник — публичный endpoint, фильтр TOP_50_PERCENT.\n"
    result = G.run(text, game="hearthstone", names=NAMES)
    leaks = [v for v in result.violations if v["kind"] == "report_leak"]
    assert {v["signal"] for v in leaks} == {"endpoint", "stat_filter"}
    assert all(v["severity"] == "error" and v["lines"] == [2] for v in leaks)
    assert result.metrics["report_leak"] == 2


def test_meta_report_gets_report_leak() -> None:
    result = G.run(META_REPORT.read_text(encoding="utf-8"), game="hearthstone")
    signals = {v["signal"] for v in result.violations if v["kind"] == "report_leak"}
    assert {"endpoint", "stat_filter", "survivorship", "api", "trend_label"} <= signals


def test_no_corpus_guide_gets_report_leak() -> None:
    for folder in (ROOT / "гайды", ROOT / "corpus-bg" / "guides"):
        for path in sorted(folder.rglob("*.md")):
            assert TM.report_leaks(path.read_text(encoding="utf-8")) == [], path.name


def test_low_concrete_share_is_warning_not_violation() -> None:
    profile = P.load("constructed-guide")
    text = ABSTRACT * 12 + CONCRETE * 4
    result = G.run(text, game="hearthstone", profile=profile, names=NAMES)
    warning = next(w for w in result.warnings if w["kind"] == "concrete_share_low")
    assert warning["severity"] == "review"
    assert "concrete_share_low" not in _kinds(result.violations)
    assert result.metrics["concrete_share"] == 0.25


def test_concrete_text_and_short_text_get_no_concrete_warning() -> None:
    profile = P.load("constructed-guide")
    concrete = G.run(CONCRETE * 16, game="hearthstone", profile=profile, names=NAMES)
    short = G.run(ABSTRACT * 5, game="hearthstone", profile=profile, names=NAMES)
    assert "concrete_share_low" not in _kinds(concrete.warnings)
    assert "concrete_share_low" not in _kinds(short.warnings)


def test_profile_without_calibrated_threshold_has_no_concrete_warning() -> None:
    result = G.run(ABSTRACT * 20, game="hearthstone", profile=P.load("news"), names=NAMES)
    assert "concrete_share_low" not in _kinds(result.warnings)


def test_concrete_thresholds_live_in_profiles() -> None:
    assert P.load("constructed-guide").text_gates["concrete_share_min"] == 0.68
    assert P.load("battlegrounds-guide").text_gates["concrete_share_min"] == 0.61
    assert P.load("battlegrounds-article").text_gates["concrete_share_min"] == 0.52
    assert P.load("battlegrounds-tierlist").text_gates["concrete_share_min"] == 0.57
    assert P.load("meta-report").text_gates == {}


# Порог конкретики — только по одобренным текстам вида: от 20 текстов —
# 5-й процентиль, от 5 до 19 — минимум (5-й процентиль такой выборки не
# оценивается точнее минимума); меньше 5 одобренных — порог по всем текстам
# вида (кандидатам) остаётся предупреждением до набора одобренных.
APPROVED_MIN, PERCENTILE_MIN = 5, 20
BG_KINDS = {
    "composition-guide": "battlegrounds-guide",
    "hero-or-mechanic-guide": "battlegrounds-guide",
    "battlegrounds-article": "battlegrounds-article",
    "ranking": "battlegrounds-tierlist",
}


def _p5(values: list[float]) -> float:
    values = sorted(values)
    k = (len(values) - 1) * 0.05
    low = int(k)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (k - low)


def _floor(value: float) -> float:
    return int(value * 100 + 1e-9) / 100


def test_concrete_thresholds_come_from_approved_texts() -> None:
    import json

    def share(path: Path) -> float:
        return TM.concrete_share(path.read_text(encoding="utf-8"))["share"]

    approved: dict[str, list[float]] = {}
    every: dict[str, list[float]] = {}
    # гайды/ — одобренный корпус по умолчанию (legacy), плюс одобренные corpus/
    for path in sorted((ROOT / "гайды").glob("*.md")):
        approved.setdefault("constructed-guide", []).append(share(path))
    for corpus in ("corpus", "corpus-bg"):
        manifest = json.loads((ROOT / corpus / "manifest.json").read_text(encoding="utf-8"))
        for item in manifest["guides"]:
            kind = item["genre"]
            if corpus == "corpus-bg":
                kind = BG_KINDS[re.sub(r"^bg-\d{4}-\d\d-\d\d-|-[0-9a-f]{10}$", "", item["id"])]
            value = share(ROOT / item["path"])
            every.setdefault(kind, []).append(value)
            if item["status"] == "approved":
                approved.setdefault(kind, []).append(value)

    for profile in (
        "constructed-guide",
        "battlegrounds-guide",
        "battlegrounds-article",
        "battlegrounds-tierlist",
    ):
        own = approved.get(profile, [])
        if len(own) >= PERCENTILE_MIN:
            expected = _floor(_p5(own))
        elif len(own) >= APPROVED_MIN:
            expected = _floor(min(own))
        else:
            expected = _floor(_p5(every[profile]))
        assert P.load(profile).text_gates["concrete_share_min"] == expected, profile
        # ни один одобренный текст не получает предупреждения от порога
        if len(own) >= APPROVED_MIN:
            assert sum(v < expected for v in own) <= len(own) * 0.05, profile


def test_validate_blocks_report_leak() -> None:
    before = "Наги держат топ-4 и лидируют по среднему месту."
    after = "Наги держат топ-4 по данным endpoint и лидируют по среднему месту."
    result = validate(before, after, "hearthstone", "battlegrounds-guide")
    assert "report_leak" in _kinds(result["violations"])
    assert result["accepted"] is False


# ── T2.1b: типы, термины, жаргон корпуса, короткие имена ──────────────────


def test_autofix_replaces_bg_types_terms_and_corpus_jargon() -> None:
    # падеж каждого слова определён: начало пункта, «и» и «/» перечня
    text = (
        "Naga и Quilboar остаются в топе.\n- Spell Buff: shop-buff и hand-buff.\n"
        "- S-tier и combo.\n- economy и comp.\n- Tier 2.\n"
        "- Magnetics/Spells.\n- Golden."
    )

    result = G.latin_gate(text, NAMES)

    assert result.text == (
        "Наги и свинобразы остаются в топе.\n- Бафф заклинаний: бафф таверны и хэндбафф.\n"
        "- S-тир и комбо.\n- Экономика и композиция.\n- Тир 2.\n"
        "- Магнетизмы/заклинания.\n- Золотой."
    )
    assert result.metrics["latin_in_body"] == 0
    kinds = {r["from"]: r["kind"] for r in result.replacements}
    assert kinds["Naga"] == "type" and kinds["Spell Buff"] == "jargon"
    assert kinds["Golden"] == "term" and kinds["Magnetics"] == "mechanic"


def test_curve_notation_uses_corpus_form() -> None:
    text = "### 3-on-3\nКривая 2-on-2 и 4-on-5: 4-й уровень на 5-м ходу."
    result = G.latin_gate(text, NAMES)
    assert result.text == "### 3 на 3\nКривая 2 на 2 и 4 на 5: 4-й уровень на 5-м ходу."
    assert not result.violations


def test_phrase_without_equivalent_is_not_split_and_stays_violation() -> None:
    result = G.latin_gate("Линия копит spell power, а Spell Power двигатели слабы.", NAMES)
    assert result.text == "Линия копит spell power, а Spell Power двигатели слабы."
    assert _latin_words(result) == {"spell", "power", "Spell", "Power"}


def test_capitalized_combo_is_keyword_not_jargon() -> None:
    # «Combo» с заглавной — ключевое слово «Серия приемов», а не жаргон «комбо»
    result = G.latin_gate("Карты с Combo и колоды с combo", NAMES)
    assert result.text == "Карты с Combo и колоды с комбо"
    assert _latin_words(result) == {"Combo"}


def test_jargon_without_corpus_equivalent_stays_violation() -> None:
    result = G.latin_gate("Финиш через utility и scam, payoff позже.", NAMES)
    assert not result.replacements
    assert _latin_words(result) == {"utility", "scam", "payoff"}


def test_alias_from_snapshot_replaces_unambiguous_short_names_only() -> None:
    result = G.latin_gate("Silas и Balinda остаются в пуле; в Reno-выборке Brann и Leeroy слабее.")
    assert result.text == (
        "Сайлас Новолуний и Балинда Каменный Очаг остаются в пуле; в Reno-выборке Brann и "
        "Leeroy слабее."
    )
    assert {r["kind"] for r in result.replacements} == {"alias"}
    assert _latin_words(result) == {"Reno", "Brann", "Leeroy"}


def test_personal_name_is_not_turned_into_a_card() -> None:
    # «Magnus» — ник игрока, а не «Магнус Манашторм» (latin.alias_stoplist)
    text = "Magnus взял первый ранг легенды, Natalie и Jim — топ-10."
    result = G.latin_gate(text)
    assert result.text == text
    assert not result.replacements


def test_alias_after_nick_marker_is_not_replaced_but_reported() -> None:
    # «от Silas» — ник или герой: замены нет (ник не превращается в карту), но
    # слово из словаря карт ником не считается и остаётся нарушением; ник,
    # совпадающий с картой, добавляют в latin.whitelist
    names = {**NAMES, "aliases": {"Silas": "Сайлас Новолуний"}}
    result = G.latin_gate("Темпо Маг от Silas. Silas — герой.", names)
    assert result.text == "Темпо Маг от Silas. Сайлас Новолуний — герой."
    assert _latin_words(result) == {"Silas"}


def test_dictionary_word_after_nick_marker_is_not_a_nick() -> None:
    # «Урон от Venom»: Venom — слово из названия карты (Volatile Venom), а не ник;
    # «от Taunt», «от utility» — механика и жаргон; «от Apxvoid2» — ник
    names = {**NAMES, "names": {**NAMES["names"], "Volatile Venom": "Летучий яд"}}
    result = G.latin_gate("Урон от Venom. Защита от taunt. Темпо Маг от Apxvoid2.", names)
    assert _latin_words(result) == {"Venom", "taunt"}
    assert _latin_words(G.latin_gate("Урон от Venom и от combo.")) >= {"Venom"}


def test_new_dictionaries_keep_nicks_urls_deck_codes_and_shortcodes() -> None:
    text = (
        "Jeef, Shadybunny и Slyders: Silas, shop-buff и 3-on-3.\n"
        '[hs_card id="BG_X"]Silas shop-buff[/hs_card] и [3-on-3 guide](https://x.example.com/3-on-3/shop-buff)\n'
        "Код: AAECAZ8FBvoO+w6NFq8Z0xkMtAPlB/0HigIAAA== и `Naga Spell`\n"
        "https://hsreplay.net/battlegrounds/comps/Naga-Spell-Buff\n"
    )

    result = G.latin_gate(text)

    first, *rest = result.text.split("\n")
    assert first == "Jeef, Shadybunny и Slyders: Сайлас Новолуний, бафф таверны и 3 на 3."
    assert rest == text.split("\n")[1:]


# ── T2.1c: падеж замены по контексту ──────────────────────────────────────


def _case_of(result: G.GateResult, source: str) -> set[str]:
    return {r["case"] for r in result.replacements if r["from"] == source}


def test_preposition_s_gives_instrumental() -> None:
    result = G.latin_gate("Карты с Battlecry и Taunt сильны.", NAMES)
    assert result.text == "Карты с Боевым кличем и Провокацией сильны."
    assert _case_of(result, "Battlecry") == {"творительный"}


def test_preposition_bez_gives_genitive_and_k_dative() -> None:
    result = G.latin_gate("Без Taunt стол падает, а к Glambot нужен второй механизм.", NAMES)
    assert result.text == "Без Провокации стол падает, а к Гламботу нужен второй механизм."
    assert _case_of(result, "Taunt") == {"родительный"}
    assert _case_of(result, "Glambot") == {"дательный"}


def test_sentence_list_heading_and_colon_starts_are_nominative() -> None:
    text = (
        "### Naga\n\n"
        "Стол просел. Taunt держит линию.\n"
        "- **Glambot** — ключ к механизмам.\n"
        "Главный вопрос: Glambot или Taunt."
    )
    result = G.latin_gate(text, NAMES)
    assert result.text == (
        "### Наги\n\n"
        "Стол просел. Провокация держит линию.\n"
        "- **Гламбот** — ключ к механизмам.\n"
        "Главный вопрос: Гламбот или Провокация."
    )
    assert _case_of(result, "Taunt") == {"именительный"}


def test_ambiguous_context_keeps_word_as_latin_violation() -> None:
    # «Taunt держите»: дополнение, а не подлежащее; «в»/«на» — два падежа;
    # после глагола, существительного или прилагательного падеж не ясен
    text = (
        "Taunt держите до конца. Ставьте в Taunt щит, правильный Taunt снимает урон, "
        "тег Naga ничего не дает, Blizzard ослабила Tasty Lobster."
    )
    result = G.latin_gate(text, NAMES)
    assert result.text == text
    assert not result.replacements
    assert _latin_words(result) == {"Taunt", "Naga", "Tasty", "Lobster"}
    violation = next(v for v in result.violations if v["kind"] == "latin_in_body")
    unresolved = {(r["from"], r["to"], r["count"]) for r in violation["case_unresolved"]}
    assert ("Taunt", "Провокация", 3) in unresolved
    assert "падеж не определён" in violation["message"]


def test_multiword_name_agrees_adjective_and_keeps_dependent_words() -> None:
    names = {
        "names": {
            "Tasty Lobster": "Вкусный омар",
            "Warcry Totem": "Тотем боевого клича",
            "Moat Custodian": "Смотритель за рвом",
            "Sanguine Refiner": "Кровавый очиститель",
            "Sanguine Champion": "Кровавый защитник",
        }
    }
    text = (
        "Урон от Tasty Lobster, бой с Divine Shield, ставка через Taunt и игра с Warcry Totem.\n"
        "Сила перед Moat Custodian и между Sanguine Refiner и Sanguine Champion."
    )
    result = G.latin_gate(text, names)
    assert result.text == (
        "Урон от Вкусного омара, бой с Божественным щитом, ставка через Провокацию и игра с "
        "Тотемом боевого клича.\n"
        "Сила перед Смотрителем за рвом и между Кровавым очистителем и Кровавым защитником."
    )


def test_unreliable_declension_is_not_replaced() -> None:
    # прозвище («Каменный Очаг»), дефисное несловарное название и род глагола,
    # не согласованный с русским названием, — без замены
    text = (
        "Баг при Balinda исправлен. Повтор с Imp-lusionist слабее. Groundbreaker получил прирост."
    )
    result = G.latin_gate(text)
    assert result.text == text
    assert _latin_words(result) == {"Balinda", "Imp-lusionist", "Groundbreaker"}


def test_english_compound_is_not_translated_piecewise() -> None:
    result = G.latin_gate("Glambot Mechs и APM Pirates сильнее.", NAMES)
    assert result.text == "Glambot Mechs и APM Pirates сильнее."
    assert not result.replacements


def test_case_aware_autofix_keeps_nicks_urls_deck_codes_and_shortcodes() -> None:
    text = (
        "С Glambot играют Jeef и Slyders.\n"
        '[hs_card id="BG_X"]Glambot[/hs_card] с [Glambot](https://x.example.com/Glambot)\n'
        "Код: AAECAZ8FBvoO+w6NFq8Z0xkMtAPlB/0HigIAAA== и `с Glambot`\n"
    )
    result = G.latin_gate(text, NAMES)
    first, *rest = result.text.split("\n")
    assert first == "С Гламботом играют Jeef и Slyders."
    assert rest == text.split("\n")[1:]


def test_comma_without_enumeration_does_not_carry_case() -> None:
    # «A, B держите»: запятая разделяет обороты, а не однородные названия.
    # Первое название решается своим предлогом, второе после запятой — не определено.
    cases = {
        "Играйте с Glambot, Taunt держите до 6 хода.": (
            "Играйте с Гламботом, Taunt держите до 6 хода."
        ),
        "Без Glambot, Taunt работает хуже.": "Без Гламбота, Taunt работает хуже.",
        "Вместо Glambot, Taunt лучше.": "Вместо Гламбота, Taunt лучше.",
    }
    for text, expected in cases.items():
        result = G.latin_gate(text, NAMES)
        assert result.text == expected, text
        assert _latin_words(result) == {"Taunt"}, text


def test_real_enumeration_keeps_case_of_first_name() -> None:
    # «A, B и C», «A, B или C», «A, B, и C»: перечень с союзом в конце
    result = G.latin_gate(
        "Играйте с Glambot, Battlecry и Taunt. Без Glambot, Taunt или Battlecry стол падает. "
        "Против Glambot, Taunt, и Battlecry слабо.",
        NAMES,
    )
    assert result.text == (
        "Играйте с Гламботом, Боевым кличем и Провокацией. "
        "Без Гламбота, Провокации или Боевого клича стол падает. "
        "Против Гламбота, Провокации, и Боевого клича слабо."
    )
    assert not result.violations


def test_comma_after_conjunction_starts_a_new_phrase() -> None:
    # «с A и B, C держите»: перечень заканчивается на B, C решается отдельно
    result = G.latin_gate("Играйте с Glambot и Battlecry, Taunt держите до 6 хода.", NAMES)
    assert result.text == "Играйте с Гламботом и Боевым кличем, Taunt держите до 6 хода."
    assert _latin_words(result) == {"Taunt"}


def test_compound_words_are_not_replaced_and_stay_violations() -> None:
    # «Натиск-колоду», «Провокация-существа», «заклинание-цикл» — порча
    text = "Соберите rush-колоду: Taunt-существа держат spell-цикл, а Glambot-мидгейм слабее."
    result = G.latin_gate(text, NAMES)
    assert result.text == text
    assert not result.replacements
    assert _latin_words(result) == {"rush", "Taunt", "spell", "Glambot"}


def test_mechanic_keywords_are_replaced_only_when_capitalized() -> None:
    result = G.latin_gate("Играйте с Taunt и с taunt, а без Rush и без rush слабее.", NAMES)
    assert result.text == "Играйте с Провокацией и с taunt, а без Натиска и без rush слабее."
    assert _latin_words(result) == {"taunt", "rush"}


def test_plural_transitive_verb_after_names_is_ambiguous() -> None:
    # неопределённо-личное: «(их) спустили» — названия дополнение, а не подлежащее
    names = {
        "names": {
            "Sanguine Refiner": "Кровавый очиститель",
            "Motley Phalanx": "Разношерстная фаланга",
        }
    }
    text = "Sanguine Refiner и Motley Phalanx спустили на 5-й уровень."
    assert G.latin_gate(text, names).text == text
    passive = G.latin_gate("Sanguine Refiner и Motley Phalanx были усилены.", names)
    assert passive.text == "Кровавый очиститель и Разношерстная фаланга были усилены."
