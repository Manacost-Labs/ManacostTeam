"""Publication gates bind independent assessments to the exact candidate."""

from copy import deepcopy

import pytest

from editorteam.publication_review import (
    article_hash,
    entity_hints,
    handoff_hash,
    validate_factual,
    validate_handoff,
    validate_literary,
    validate_reader,
    validate_reviews,
)


@pytest.mark.parametrize(
    "context",
    [
        {"challenging_evidence_ids": ["missing"]},
        {"counterevidence": "bad"},
        {"counterevidence": [{"evidence_id": "x"}]},
    ],
)
def test_counterevidence_requires_valid_matching_records(bundle, context):
    handoff, _, _, _ = bundle
    handoff["claims"][0]["research_context"] = context
    assert validate_handoff(handoff, handoff["patch"])


@pytest.fixture
def bundle():
    handoff = {
        "schema_version": 1,
        "brief": "Проверка синтетического совета",
        "patch": "test-patch",
        "status": "research_ready",
        "style_profile": "guide",
        "sources": [
            {"source_id": "s", "url": "https://example.org/guide", "quote": "Исходная цитата"}
        ],
        "claims": [
            {
                "claim_id": "c",
                "meaning": "Иногда полезно сохранить ресурс.",
                "action": "Сохраните ресурс",
                "condition": "если нет угрозы",
                "exception": "кроме срочного ответа",
                "confidence": "medium",
                "patch": "test-patch",
                "status": "supported_with_conditions",
                "evidence_refs": ["s"],
            }
        ],
        "chapters": [
            {
                "chapter_id": "ch",
                "title": "Решение",
                "required_claim_ids": ["c"],
                "unresolved_questions": [],
            }
        ],
        "decisions": [
            {
                "question_id": "q",
                "chapter_id": "ch",
                "question": "Когда сохранить ресурс?",
                "required": True,
                "status": "answered",
                "claim_ids": ["c"],
            }
        ],
    }
    text = "Иногда полезно: Сохраните ресурс, если нет угрозы, кроме срочного ответа. [Источник](https://example.org/guide)"
    factual = {
        "article_sha256": article_hash(text),
        "handoff_sha256": handoff_hash(handoff),
        "status": "pass",
        "confidence_preserved": True,
        "candidate_checked": True,
        "patch_matches": True,
        "unsupported_claims": [],
        "conflicts": [],
        "claims": [
            {
                "claim_id": "c",
                "status": "supported",
                "action_quote": "Сохраните ресурс",
                "condition_quote": "если нет угрозы",
                "exception_quote": "кроме срочного ответа",
                "confidence_quote": "Иногда полезно",
                "evidence_refs": ["s"],
            }
        ],
    }
    literary = {
        "article_sha256": article_hash(text),
        "handoff_sha256": handoff_hash(handoff),
        "status": "pass",
        "dimensions": dict.fromkeys(
            ["usefulness", "coherence", "natural_russian", "author_voice"], "pass"
        ),
        "findings": [],
    }
    return handoff, text, factual, literary


@pytest.mark.parametrize("field", ["decision_examples", "counterexamples"])
def test_chapter_examples_require_verified_claims(bundle, field):
    handoff, _, _, _ = bundle
    handoff["chapters"][0][field] = ["Выдуманный эффект способности."]
    assert any("unverified" in error for error in validate_handoff(handoff, "test-patch"))
    handoff["chapters"][0][field] = [handoff["claims"][0]["meaning"]]
    assert validate_handoff(handoff, "test-patch") == []


def test_valid_independent_reports(bundle):
    h, text, fact, style = bundle
    assert validate_handoff(h, "test-patch") == []
    assert validate_reviews(h, text, fact, style) == []
    assert handoff_hash(h) == handoff_hash(dict(reversed(list(h.items()))))


def test_literary_strengths_require_real_quotes_and_justified_changes(bundle):
    _, text, _, report = bundle
    report["strengths"] = [{"quote": "not in article", "reason": "precise"}]
    assert validate_literary(text, report)
    report["strengths"] = [{"quote": "Сохраните ресурс", "reason": "Прямое действие"}]
    assert validate_literary(text, report) == []
    spans = [{"quote": "Удачная фраза", "reason": "Авторский голос"}]
    assert validate_literary(text, report, keep_spans=spans)
    report["strength_changes"] = [
        {
            "quote": "Удачная фраза",
            "reason": "Старая формулировка скрывала условие",
            "replacement_quote": "если нет угрозы",
        }
    ]
    assert validate_literary(text, report, keep_spans=spans) == []


def test_extended_literary_review_checks_reader_answers_and_structure(bundle):
    _, text, _, report = bundle
    assert validate_literary(text, report, require_extended=True)
    report.update(
        strengths=[],
        paragraph_functions=[{"quote": "Сохраните ресурс", "function": "Совет с условием"}],
        reader_check={
            "action": "Сохранить ресурс",
            "reason": "Сохранение возможности",
            "conditions": "Нет угрозы",
            "alternative": "Срочный ответ",
        },
        whole_article_checked=True,
    )
    assert validate_literary(text, report, require_extended=True) == []


def test_structured_cards_require_field_evidence_and_independent_review(bundle):
    h, text, fact, _ = bundle
    card = {
        "card_id": "card",
        "kind": "illustrative",
        "status": "inference",
        "question": "Когда?",
        "fields": {
            "action": {"text": "Сохраните ресурс", "claim_ids": ["c"], "evidence_refs": ["s"]}
        },
        "gaps": [],
    }
    h["chapters"][0]["decision_cards"] = [card]
    assert validate_handoff(h, h["patch"]) == []
    fact["handoff_sha256"] = handoff_hash(h)
    assert any("decision_cards" in e for e in validate_factual(h, text, fact))
    fact["decision_cards_checked"] = True
    assert validate_factual(h, text, fact) == []
    card["fields"]["action"]["claim_ids"] = ["unknown"]
    assert validate_handoff(h, h["patch"])


@pytest.mark.parametrize(
    "mutation",
    [
        lambda card: card.update(fields={}),
        lambda card: card["fields"]["action"].update(evidence_refs=[]),
        lambda card: card["fields"].update(
            invented={"text": "x", "claim_ids": ["c"], "evidence_refs": ["s"]}
        ),
        lambda card: card.update(kind="unverified"),
    ],
)
def test_malformed_decision_cards_fail_closed(bundle, mutation):
    h, _, _, _ = bundle
    card = {
        "card_id": "card",
        "kind": "derived",
        "status": "supported",
        "question": "When?",
        "fields": {"action": {"text": "Do it", "claim_ids": ["c"], "evidence_refs": ["s"]}},
        "gaps": [],
    }
    mutation(card)
    h["chapters"][0]["decision_cards"] = [card]
    assert validate_handoff(h, h["patch"])


@pytest.mark.parametrize("checked", [False, None])
def test_full_candidate_review_is_required(bundle, checked):
    h, text, fact, _ = bundle
    fact["candidate_checked"] = checked
    assert any("candidate_checked" in error for error in validate_factual(h, text, fact))
    fact.pop("candidate_checked")
    assert any("candidate_checked" in error for error in validate_factual(h, text, fact))


@pytest.mark.parametrize("field", ["condition_quote", "exception_quote", "confidence_quote"])
def test_required_literal_attestation(bundle, field):
    h, text, fact, _ = bundle
    if field == "confidence_quote":
        # medium с найденной condition_quote оговорки не требует; обязательность — у low.
        h["claims"][0]["confidence"] = "low"
        fact["handoff_sha256"] = handoff_hash(h)
        assert validate_factual(h, text, fact) == []
    fact["claims"][0][field] = ""
    assert any(field in error for error in validate_factual(h, text, fact))
    fact["claims"][0][field] = "Выдуманная цитата"
    assert any(field in error for error in validate_factual(h, text, fact))


def test_amplified_confidence_report_and_unsupported_advice(bundle):
    h, text, fact, _ = bundle
    fact["confidence_preserved"] = False
    assert validate_factual(h, text, fact)
    fact["confidence_preserved"] = True
    fact["unsupported_claims"] = [{"quote": "Всегда покупайте"}]
    assert validate_factual(h, text, fact)


def test_wrong_patch_and_same_chapter_coverage(bundle):
    h, _, _, _ = bundle
    assert validate_handoff(h, "next-patch")
    h["chapters"].append({"chapter_id": "second", "title": "Вторая", "required_claim_ids": ["c"]})
    assert validate_handoff(h, "test-patch")
    h["decisions"][0]["status"] = "open"
    h["status"] = "research_ready_with_gaps"
    assert validate_handoff(h, "test-patch")


@pytest.mark.parametrize(
    "mutate",
    [
        lambda h: h["sources"][0].update(url="https://user:secret@example.org/guide"),
        lambda h: h["sources"][0].update(quote=""),
        lambda h: h["claims"].append(deepcopy(h["claims"][0])),
        lambda h: h["claims"][0].update(evidence_refs=["missing"]),
        lambda h: h["claims"][0].update(condition=""),
        lambda h: h["decisions"][0].update(required="true"),
    ],
)
def test_handoff_malformed_is_closed(bundle, mutate):
    h, _, _, _ = bundle
    mutate(h)
    assert validate_handoff(h, "test-patch")


def test_prefix_url_spoof_is_not_a_citation(bundle):
    h, text, fact, _ = bundle
    text = text.replace("https://example.org/guide", "https://example.org/guide-attacker")
    fact["article_sha256"] = article_hash(text)
    assert validate_factual(h, text, fact)


def test_hash_drift_and_duplicate_attestations(bundle):
    h, text, fact, style = bundle
    assert validate_reviews(h, text + "!", fact, style)
    style["handoff_sha256"] = "wrong"
    assert validate_reviews(h, text, fact, style)
    fact["claims"].append(deepcopy(fact["claims"][0]))
    assert validate_factual(h, text, fact)


@pytest.mark.parametrize(
    "extra",
    [
        " 95% побед.",
        " [Источник](https://attacker.org)",
        '[hs_card id="TEST"]тишина[/hs_card]',
    ],
)
def test_new_entities_are_rejected_even_with_positive_model_report(bundle, extra):
    h, text, fact, _ = bundle
    text += extra
    fact["article_sha256"] = article_hash(text)
    assert validate_factual(h, text, fact)


def test_literary_finding_independent_from_fact_pass(bundle):
    h, text, fact, style = bundle
    style["findings"] = [
        {
            "severity": "error",
            "category": "coherence",
            "quote": "Сохраните ресурс",
            "reason": "Не объяснён выбор",
            "suggestion": "Добавить объяснение",
        }
    ]
    assert validate_factual(h, text, fact) == []
    assert validate_literary(text, style)
    style["findings"][0]["severity"] = "info"
    assert validate_literary(text, style) == []
    style["findings"][0]["quote"] = "В тексте этого нет"
    assert validate_literary(text, style)


@pytest.mark.parametrize("bad", [None, [], "bad", {"status": "pass"}])
def test_malformed_reports_return_errors_not_crashes(bundle, bad):
    h, text, _, _ = bundle
    assert validate_factual(h, text, bad)
    assert validate_literary(text, bad)
    assert validate_handoff(bad, "test-patch")


@pytest.mark.parametrize(
    "collection,field",
    [
        ("claims", "confidence"),
        ("claims", "status"),
        ("sources", "source_id"),
        ("claims", "evidence_refs"),
        ("chapters", "required_claim_ids"),
        ("decisions", "status"),
        ("decisions", "chapter_id"),
    ],
)
def test_nested_malformed_handoff_is_closed(bundle, collection, field):
    h, _, _, _ = bundle
    h[collection][0][field] = {}
    assert validate_handoff(h, "test-patch")


def test_nested_malformed_findings_are_closed(bundle):
    _, text, _, style = bundle
    style["findings"] = [{"severity": {}, "category": [], "quote": 10}]
    assert validate_literary(text, style)


def test_ordinal_list_composition_is_free(bundle):
    h, text, fact, _ = bundle
    text = "1. " + text
    fact["article_sha256"] = article_hash(text)
    assert validate_factual(h, text, fact) == []


def test_non_utf8_or_non_finite_data_is_closed(bundle):
    h, text, fact, style = bundle
    assert validate_factual(h, "\ud800", fact)
    assert validate_literary("\ud800", style)
    h["metadata"] = float("nan")
    assert validate_handoff(h, "test-patch")
    assert validate_reviews(h, text, fact, style)


def test_real_pilot_inflections_are_semantic_hints_not_invented_facts(bundle):
    h, text, fact, _ = bundle
    h["claims"][0]["meaning"] += " Налаа Искупительница. Колода Hearthstone."
    text += " Архивная статья Колоды Hearthstone упоминает Налаа Искупительницу."
    fact["article_sha256"] = article_hash(text)
    fact["handoff_sha256"] = handoff_hash(h)
    assert validate_factual(h, text, fact) == []
    hints = entity_hints(h, text)
    assert any("Налаа Искупительницу" in hint for hint in hints)
    assert any("Колоды Hearthstone" in hint for hint in hints)


def test_shortcode_names_can_inflect_but_id_and_type_cannot_change(bundle):
    h, text, fact, _ = bundle
    h["claims"][0]["meaning"] += ' [hs_card id="TEST"]Налаа Искупительница[/hs_card]'
    text += ' [hs_card id="TEST"]Налаа Искупительницу[/hs_card]'
    fact["article_sha256"] = article_hash(text)
    fact["handoff_sha256"] = handoff_hash(h)
    assert validate_factual(h, text, fact) == []
    for changed in (text.replace('id="TEST"', 'id="UNKNOWN"'), text.replace("hs_card", "hs_bg")):
        fact["article_sha256"] = article_hash(changed)
        assert validate_factual(h, changed, fact)


def test_idless_and_unknown_names_are_review_hints_never_trusted_evidence(bundle):
    h, text, fact, _ = bundle
    text += " [card]Непроверенная Карта[/card]"
    fact["article_sha256"] = article_hash(text)
    assert entity_hints(h, text)
    fact["unsupported_claims"] = [{"quote": "Непроверенная Карта", "reason": "No source support"}]
    assert validate_factual(h, text, fact)


@pytest.mark.parametrize("tag", ["hs_card", "hs_bg", "cardlink"])
def test_unknown_stable_ids_cannot_hide_behind_an_approved_name(bundle, tag):
    h, text, fact, _ = bundle
    h["claims"][0]["meaning"] += f' [{tag} id="KNOWN"]Налаа Искупительница[/{tag}]'
    text += f' [{tag} id="UNKNOWN"]Налаа Искупительница[/{tag}]'
    fact["article_sha256"] = article_hash(text)
    fact["handoff_sha256"] = handoff_hash(h)
    assert any("card_id" in error for error in validate_factual(h, text, fact))


def _rehash(h, text, fact):
    fact["article_sha256"] = article_hash(text)
    fact["handoff_sha256"] = handoff_hash(h)
    return validate_factual(h, text, fact)


def test_article_without_links_keeps_provenance_in_review(bundle):
    h, text, fact, _ = bundle
    plain = text.replace(" [Источник](https://example.org/guide)", "")
    assert _rehash(h, plain, fact) == []
    other = plain + " [Другое](https://example.org/other)"
    errors = _rehash(h, other, fact)
    assert any("not cited exactly" in error for error in errors)
    assert any("unapproved URL" in error for error in errors)


def _battlegrounds_card_source(h, quote="CARD BG36_201 | Затаившаяся лев-рыба"):
    h["profile"] = "battlegrounds-tierlist"
    h["sources"][0]["quote"] = quote
    h["sources"][0]["source_context"] = {"kind": "card_text", "card_id": "BG36_201"}


def test_card_text_evidence_approves_its_shortcode_id_and_type(bundle):
    h, text, fact, _ = bundle
    _battlegrounds_card_source(h)
    card = ' [hs_bg id="BG36_201"]Затаившуюся лев-рыбу[/hs_bg]'
    assert _rehash(h, text + card, fact) == []
    for changed in (card.replace("hs_bg", "hs_card"), card.replace("BG36_201", "BG36_202")):
        assert any("card_id" in error for error in _rehash(h, text + changed, fact))


def test_card_id_must_be_named_in_the_snapshot_quote(bundle):
    h, text, fact, _ = bundle
    _battlegrounds_card_source(h, quote="CARD BG36_2015 | Другая карта")
    card = ' [hs_bg id="BG36_201"]Затаившаяся лев-рыба[/hs_bg]'
    assert any("card_id" in error for error in _rehash(h, text + card, fact))


def test_shortcode_markup_and_update_date_are_not_numeric_claims(bundle):
    h, text, fact, _ = bundle
    for claim in h["claims"]:
        claim["patch"] = "37.0.3"
    h["patch"] = "37.0.3"
    panel = (
        '\n[su_panel background="#e2eaff" color="#000000" radius="6"]'
        "Материал обновлен 18 ноября 2026 года (патч 37.0.3).[/su_panel]"
    )
    assert _rehash(h, text + panel, fact) == []
    for extra in (" [Патч 41] 95% побед.", " Через 3 хода.", " Патч 37.0.4."):
        errors = _rehash(h, text + panel + extra, fact)
        assert any("new number" in error for error in errors)


def _reader(text):
    from editorteam.publication_review import READER_QUESTIONS

    return {
        "article_sha256": article_hash(text),
        "handoff_sha256": "x" * 64,
        "status": "pass",
        "reader_checks": [
            {"id": key, "status": "clear", "quote": text[:20], "reason": "Проверено при чтении."}
            for key, _ in READER_QUESTIONS
        ],
    }


def test_reader_review_requires_every_question_with_exact_quote(bundle):
    _, text, _, _ = bundle
    report = _reader(text)
    assert validate_reader(text, report) == []
    missing = deepcopy(report)
    missing["reader_checks"].pop()
    assert any("missing question" in e for e in validate_reader(text, missing))
    fake = deepcopy(report)
    fake["reader_checks"][0]["quote"] = "Цитаты нет в статье"
    assert any("exact nonempty candidate quote" in e for e in validate_reader(text, fake))
    empty = deepcopy(report)
    empty["reader_checks"][1]["reason"] = " "
    assert any("concrete reason" in e for e in validate_reader(text, empty))
    duplicate = deepcopy(report)
    duplicate["reader_checks"].append(deepcopy(report["reader_checks"][0]))
    assert any("duplicate" in e for e in validate_reader(text, duplicate))
    stale = {**report, "article_sha256": "0" * 64}
    assert any("hash mismatch" in e for e in validate_reader(text, stale))


@pytest.mark.parametrize("status", ["issue", "unverified"])
def test_reader_issue_blocks_even_with_pass_status(bundle, status):
    _, text, _, _ = bundle
    report = _reader(text)
    row = next(r for r in report["reader_checks"] if r["id"] == "missing_conclusion")
    row["status"] = status
    errors = validate_reader(text, report)
    assert any("reader_checks/missing_conclusion: repair required" in e for e in errors)


@pytest.mark.parametrize("bad", [None, [], {"reader_checks": "bad"}])
def test_malformed_reader_report_returns_errors(bundle, bad):
    _, text, _, _ = bundle
    assert validate_reader(text, bad)
