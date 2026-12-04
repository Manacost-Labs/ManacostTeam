import hashlib
import json
import shutil
from pathlib import Path

import pytest
from test_article_structure import article_plan, structure_assessment

from editorteam.publication_run import (
    configure_context,
    export,
    init_run,
    next_task,
    revise,
    status,
    submit,
)


def test_explicit_preferences_and_initial_task(tmp_path):
    run = tmp_path / "run"
    init_run(run, brief="Практический гайд", patch="test", profile="guide", shortcodes="off")
    assert next_task(run)["stage"] == "sources"
    assert status(run)["shortcodes"] == "off"
    with pytest.raises(ValueError):
        init_run(run, brief="Other", patch="test", profile="guide", shortcodes="off")
    with pytest.raises(ValueError):
        init_run(tmp_path / "bad", brief="Guide", patch="test", profile="guide", shortcodes="")


def test_research_task_and_prose_guidance_connect_specificity_with_pleasant_russian(tmp_path):
    from editorteam.publication_run import INSTRUCTIONS, craft_guidance

    assert "reader_research.py" in INSTRUCTIONS["research"]
    assert "reader_questions" in INSTRUCTIONS["research"]
    assert "reader_research.py" in INSTRUCTIONS["sources"]
    assert "до фиксации" in INSTRUCTIONS["sources"]
    assert "новый запуск" in INSTRUCTIONS["research"]
    guidance = craft_guidance("draft")
    prose = next(item["task"] for item in guidance["editorial_passes"] if item["id"] == "prose")
    assert "выразительн" in prose
    assert "метафор" in prose
    assert "огов" in prose
    assert "квот" in prose


def test_draft_instruction_is_positive_author_brief_with_trailing_prohibitions():
    import re

    from editorteam.publication_run import INSTRUCTIONS

    draft = INSTRUCTIONS["draft"]
    # Указания редактора относятся к правке готового текста, а не к первичному черновику.
    for editor_cue in ("Правь локально", "Допускается оставить", "без изменений"):
        assert editor_cue not in draft
    assert "ситуация → действие → причина → цена выбора → исключение" in draft
    assert "вопрос читателя" in draft
    assert "«вы»" in draft
    assert "«тип существ»" in draft
    body, marker, prohibitions = draft.partition("Запреты на выдумку:")
    assert marker, "запреты собраны одним блоком"
    assert "Запреты" not in prohibitions
    # Основная часть говорит, что писать: ни одно предложение не начинается с «Не».
    assert not re.search(r"(?:^|[.;:!?]\s+)Не\s", body)
    for kept in (
        "inference",
        "illustrative",
        "выборку или мнение",
        "личный опыт",
        "карточек",
        "старых образцов",
        "нет в handoff",
    ):
        assert kept in prohibitions
    assert draft.rstrip().endswith(prohibitions.rstrip())


def test_draft_instruction_always_keeps_keep_spans_over_paragraph_removal():
    import re

    from editorteam.publication_run import INSTRUCTIONS

    draft = INSTRUCTIONS["draft"]
    # «абзац без ответа убери» не должен спорить с «keep_spans сохрани»
    removal = next(s for s in re.split(r"(?<=\.)\s+", draft) if "убери" in s)
    assert "keep_spans" in removal
    assert "keep_spans сохраняй всегда" in draft


def test_editor_cues_reach_only_revisions_of_an_existing_draft(tmp_path):
    from editorteam.publication_run import continue_research

    for name in ("initial", "repair"):
        (tmp_path / name).mkdir()
    initial = next_task(prepared(tmp_path / "initial", draft=False))
    assert initial["stage"] == "draft" and not initial["repair"]
    assert "Правь локально" not in initial["instructions"]

    run = prepared(tmp_path / "repair")
    fact, _ = reviews(run)
    fact["claims"][0]["condition_quote"] = "Несуществующая цитата"
    assert submit(run, stage="fact_review", artifact=write(tmp_path, "bad.json", fact))["blocked"]
    repair = next_task(run)
    assert repair["stage"] == "draft" and repair["repair"]
    assert "Правь локально" in repair["instructions"]
    assert "удачный текст можно оставить без изменений" in repair["instructions"]

    child = tmp_path / "continued"
    continue_research(run, output=child, questions=["Когда условие меняет выбор?"])
    submit(child, stage="sources", artifact=Path(next_task(child)["continuation"]["sources"]))
    submit(child, stage="research", artifact=write(tmp_path, "continued-handoff.json", handoff()))
    continued = next_task(child)
    assert continued["stage"] == "draft"
    assert continued["instructions"].count("Правь локально") == 1


def test_opt_in_language_examples_reach_only_author_task(tmp_path):
    from unittest.mock import patch

    run = prepared(tmp_path)
    state_path = run / "state.json"
    original_state = state_path.read_text()
    state = json.loads(state_path.read_text())
    state["stage"] = "draft"
    state["artifacts"].pop("draft")
    state["artifacts"].pop("deletion_pass", None)
    state["history"] = [
        receipt
        for receipt in state["history"]
        if receipt["stage"] not in {"draft", "deletion_pass"}
    ]
    state_path.write_text(json.dumps(state))
    old_state = state_path.read_bytes()
    baseline = next_task(run)
    assert "language_examples" not in baseline
    with patch(
        "editorteam.publication_run._language_examples",
        return_value={
            "bank_sha256": "test",
            "example_ids": ["fixture"],
            "examples": [{"before": "A", "after": "B"}],
        },
    ) as selected:
        task = next_task(
            run,
            example_bank=tmp_path / "bank.json",
            game="hearthstone",
            editorial_mode="GUIDE",
            editorial_function="decision",
        )
        assert task["language_examples"]["example_ids"] == ["fixture"]
        assert "только для формы" in task["instructions"]
        assert selected.call_args.args[1]["profile"] == "guide"
        assert selected.call_args.args[1]["editorial_function"] == "decision"
    assert state_path.read_bytes() == old_state
    state_path.write_text(original_state)
    with pytest.raises(ValueError, match="draft"):
        next_task(
            run, example_bank=tmp_path / "bank.json", game="hearthstone", editorial_mode="GUIDE"
        )


@pytest.mark.skipif(not shutil.which("node"), reason="optional Node language bank helper")
def test_language_bank_uses_canonical_selector_in_packaged_layout(tmp_path, monkeypatch):
    from editorteam import publication_run

    # Test-only human-shaped data, not a real editor approval.
    row = dict(
        id="fixture",
        before="осуществлять добор",
        after="добирать карты",
        reason="Прямой глагол",
        context="Действие игрока",
        game="hearthstone",
        profile="guide",
        editorial_mode="GUIDE",
        scope="local",
        split="train",
        synthetic=False,
        source="synthetic-test-fixture",
        source_sha256="a" * 64,
        status="approved",
    )
    fields = [
        "id",
        "before",
        "after",
        "reason",
        "context",
        "game",
        "profile",
        "editorial_mode",
        "scope",
        "split",
        "synthetic",
        "source",
        "source_sha256",
    ]
    digest = hashlib.sha256(
        json.dumps([row[key] for key in fields], ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
    row["approval"] = dict(
        human_confirmed=True,
        reviewer="synthetic-test-reviewer",
        reviewed_at="2026-11-05T12:00:00Z",
        reviewed_sha256=digest,
    )
    bank = write(tmp_path, "bank.json", {"schema_version": 1, "examples": [row]})
    helper = Path(publication_run.__file__).with_name("example_bank.js")
    shutil.copyfile(helper, tmp_path / "example_bank.js")
    monkeypatch.setattr(publication_run, "__file__", str(tmp_path / "publication_run.py"))
    query = dict(
        text="Как объяснить добор карт игроку?",
        game="hearthstone",
        profile="guide",
        editorial_mode="GUIDE",
    )
    result = publication_run._language_examples(bank, query)
    assert result["example_ids"] == ["fixture"]
    assert result["bank_sha256"] == hashlib.sha256(bank.read_bytes()).hexdigest()
    assert result["examples"][0]["after"] == row["after"]
    with pytest.raises(ValueError, match="eligible"):
        publication_run._language_examples(bank, {**query, "exclude_sources": [row["source"]]})
    row["after"] = "Подмена."
    write(tmp_path, "bank.json", {"schema_version": 1, "examples": [row]})
    with pytest.raises(ValueError, match="rejected"):
        publication_run._language_examples(bank, query)


TEXT = "Сохраняйте ресурс при слабой позиции, кроме угрозы поражения. https://example.org/guide"


def write(tmp_path, name, value):
    path = tmp_path / name
    path.write_text(
        value if isinstance(value, str) else json.dumps(value, ensure_ascii=False), encoding="utf-8"
    )
    return path


def handoff():
    return {
        "schema_version": 1,
        "brief": "Практический совет",
        "patch": "test",
        "status": "research_ready",
        "style_profile": "guide",
        "sources": [{"source_id": "SRC-1", "url": "https://example.org/guide", "quote": TEXT}],
        "claims": [
            {
                "claim_id": "CLM-1",
                "meaning": "Сохранение ресурса",
                "action": "Сохраняйте ресурс",
                "condition": "при слабой позиции",
                "exception": "кроме угрозы поражения",
                "confidence": "high",
                "patch": "test",
                "status": "supported_with_conditions",
                "evidence_refs": ["SRC-1"],
            }
        ],
        "chapters": [{"chapter_id": "CH-1", "title": "Решение", "required_claim_ids": ["CLM-1"]}],
        "decisions": [
            {
                "question_id": "Q-1",
                "chapter_id": "CH-1",
                "question": "Когда сохранять ресурс?",
                "required": True,
                "status": "answered",
                "claim_ids": ["CLM-1"],
            }
        ],
    }


def complete_deletion(run):
    task = next_task(run)
    if task["stage"] == "deletion_pass":
        submit(
            run,
            stage="deletion_pass",
            artifact=write(
                run.parent,
                "cut.json",
                {
                    "article_sha256": task["article_sha256"],
                    "deletions": [],
                    "unchanged_reason": "Синтетический условный совет нужен читателю.",
                },
            ),
        )


def prepared(tmp_path, *, draft=True):
    run = tmp_path / "run"
    init_run(run, brief="Гайд", patch="test", profile="guide", shortcodes="off")
    configure_context(
        run,
        artifact=write(
            tmp_path,
            "task-context.json",
            {
                "schema_version": 1,
                "profile": "guide",
                "article_plan": article_plan(),
                "requirements": [
                    {"id": "conditions", "instruction": "Сохрани условие и исключение."}
                ],
                "style_examples": [],
                "style_note": "Одно предложение в тесте, сравнение стиля не требуется.",
            },
        ),
    )
    rows = [
        {
            "id": "one",
            "source": "mcp",
            "url": "https://example.org/guide",
            "text": TEXT,
            "access": "full",
            "sha256": hashlib.sha256(TEXT.encode()).hexdigest(),
            "retrieved_at": "2026-10-10T12:00:00Z",
        }
    ]
    submit(run, stage="sources", artifact=write(tmp_path, "sources.json", rows))
    submit(run, stage="research", artifact=write(tmp_path, "handoff.json", handoff()))
    if not draft:
        return run
    submit(run, stage="draft", artifact=write(tmp_path, "draft.md", TEXT))
    complete_deletion(run)
    return run


def reviews(run):
    complete_deletion(run)
    task = next_task(run)
    hashes = {key: task[key] for key in ("article_sha256", "handoff_sha256")}
    factual = {
        **hashes,
        "status": "pass",
        "confidence_preserved": True,
        "candidate_checked": True,
        "patch_matches": True,
        "unsupported_claims": [],
        "conflicts": [],
        "claims": [
            {
                "claim_id": "CLM-1",
                "status": "supported",
                "action_quote": "Сохраняйте ресурс",
                "condition_quote": "при слабой позиции",
                "exception_quote": "кроме угрозы поражения",
                "evidence_refs": ["SRC-1"],
            }
        ],
    }
    from test_owner_review import rubric

    from editorteam.owner_review import genre_assignment
    from editorteam.publication_run import _author_context, _load

    candidate = Path(task["inputs"]["draft"]).read_text(encoding="utf-8")
    context = _author_context(run, _load(run))[0]
    literary = {
        **hashes,
        "owner_checks": rubric(candidate),
        "genre_review": {
            **genre_assignment(candidate, context),
            "reason": "Синтетический пример; образцы проверены.",
        },
        "status": "pass",
        "dimensions": dict.fromkeys(
            ("usefulness", "coherence", "natural_russian", "author_voice"), "pass"
        ),
        "findings": [],
        "strengths": [],
        "paragraph_functions": [{"quote": "Сохраняйте ресурс", "function": "Условный совет"}],
        "reader_check": {
            "action": "Сохранить ресурс",
            "reason": "Не расходовать сразу",
            "conditions": "Слабая позиция",
            "alternative": "Угроза поражения",
        },
        "whole_article_checked": True,
    }
    if "author_context_sha256" in task:
        literary["structure_review"] = structure_assessment(
            Path(task["inputs"]["draft"]).read_text(encoding="utf-8")
        )
        literary["plan_checks"] = [
            {
                "id": row["id"],
                "block_ids": ["b001"],
                "status": "clear",
                "reason": "Synthetic answer covers the planned question.",
            }
            for row in task["author_context"].get("article_plan", {}).get("sections", [])
        ]
        for report in (factual, literary):
            report["author_context_sha256"] = task["author_context_sha256"]
        literary["requirement_checks"] = [
            {
                "id": row["id"],
                "status": "met",
                "quote": TEXT,
                "reason": "Тестовый совет сохраняет условие и исключение.",
            }
            for row in task["author_context"]["requirements"]
        ]
        literary["style_checks"] = []
    # Synthetic one-sentence evidence only; production never manufactures verdicts.
    from editorteam.editorial_practices import LOGIC, PRESERVATION, catalog

    for owner, report in (("fact_review", factual), ("literary_review", literary)):
        report["practice_checks"] = [
            {
                "id": p["id"],
                "status": "clear",
                "quote": TEXT,
                "reason": "Условный совет подтверждён единственным источником тестового примера.",
            }
            for p in catalog()["practices"]
            if p["owner"] == owner
        ]
    for field, ids in (("logic_checks", LOGIC), ("preservation_checks", PRESERVATION)):
        literary[field] = [
            {
                "id": key,
                "status": "clear",
                "quote": TEXT,
                "reason": "Совет, условие и исключение сохранены в одном предложении.",
            }
            for key in ids
        ]
    factual["source_checks"] = [
        {
            "source_id": "SRC-1",
            "status": "verified",
            "evidence_quote": TEXT,
            "reason": "Прочитан тестовый snapshot.",
            "identity_check": "URL совпадает; библиографических идентификаторов нет.",
            "support_check": "Snapshot содержит весь условный совет.",
            "access": "snapshot",
        }
    ]
    if task["review_contract_version"] >= 3:
        from editorteam.editorial_practices import prepare

        candidate = Path(task["inputs"]["draft"]).read_text(encoding="utf-8")
        original = task.get("original")
        snapshots = json.loads(Path(task["inputs"]["sources"]).read_text(encoding="utf-8"))
        packet = prepare(candidate, original=original, snapshots=snapshots)
        for report in (factual, literary):
            report["sources_sha256"] = packet["sources_sha256"]
            if original is not None:
                report["original_sha256"] = packet["original_sha256"]
                report["original_factual_checks"] = {
                    "whole_text_checked": True,
                    "internal_consistency": "clear",
                    "source_agreement": "supplied_sources_checked",
                    "issues": [],
                }
        if original is not None:
            for row in literary["preservation_checks"]:
                row["original_quote"] = original
                if row["id"] in {"author_voice", "strengths"} and original != candidate:
                    row["change_evidence"] = [
                        {
                            "original_quote": original,
                            "quote": candidate,
                            "disposition": "preserved",
                            "reason": "Условный совет сохранён.",
                            "benefit": "Ясное оформление тестового совета.",
                            "meaning_risk": "Условие не удалено.",
                        }
                    ]
    return factual, literary


def reader_report(run):
    """Synthetic reader review bound to the current task; production never fabricates it."""
    task = next_task(run)
    assert task["stage"] == "reader_review"
    return {
        "article_sha256": task["article_sha256"],
        "handoff_sha256": task["handoff_sha256"],
        "status": "pass",
        "reader_checks": reader_report_rows(),
    }


def reader_report_rows():
    from editorteam.publication_review import READER_QUESTIONS

    return [
        {
            "id": key,
            "status": "clear",
            "quote": "Сохраняйте ресурс",
            "reason": "Синтетическая проверка одного условного совета.",
        }
        for key, _ in READER_QUESTIONS
    ]


def pass_reader(run, tmp_path):
    return submit(
        run,
        stage="reader_review",
        artifact=write(tmp_path, "reader.json", reader_report(run)),
    )


def test_v3_missing_practice_blocks_native_flow_and_export(tmp_path):
    run = prepared(tmp_path)
    assert next_task(run)["review_contract_version"] == 4
    fact, _ = reviews(run)
    fact["practice_checks"].pop()
    result = submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))
    assert any("practice_checks: missing" in e for e in result["blocked"]["errors"])
    with pytest.raises(ValueError, match="independent reviews"):
        export(run, output=tmp_path / "article.md")


def test_source_grounding_accepts_equivalent_urls_without_rewriting_sources():
    from editorteam.publication_run import _ground_sources

    source_handoff = handoff()
    source_handoff["sources"][0]["url"] = "https://EXAMPLE.org/guide"
    snapshots = [{"url": "https://example.org/guide", "text": TEXT}]
    assert _ground_sources(source_handoff, snapshots) == []
    assert source_handoff["sources"][0]["url"] == "https://EXAMPLE.org/guide"
    source_handoff["sources"][0]["url"] = "https://example.org/other"
    assert _ground_sources(source_handoff, snapshots)


@pytest.mark.parametrize("version", [1, 2, 3])
def test_historical_receipts_remain_readable_but_cannot_authorize_new_export(tmp_path, version):
    run = prepared(tmp_path)
    state_path = run / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["review_contract_version"] = version
    state_path.write_text(json.dumps(state), encoding="utf-8")
    fact, literary = reviews(run)
    for report in (fact, literary):
        for field in (
            ()
            if version == 3
            else ("practice_checks", "logic_checks", "preservation_checks", "source_checks")
        ):
            report.pop(field, None)
    assert not submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))[
        "blocked"
    ]
    assert not submit(run, stage="literary_review", artifact=write(tmp_path, "lit.json", literary))[
        "blocked"
    ]
    assert not pass_reader(run, tmp_path)["blocked"]
    state_before_export = state_path.read_bytes()
    history_before_export = status(run)["history"]
    output = tmp_path / "article.md"
    with pytest.raises(ValueError, match="current independent re-review required"):
        export(run, output=output)
    assert not output.exists()
    assert state_path.read_bytes() == state_before_export
    assert status(run)["history"] == history_before_export
    assert next_task(run)["stage"] == "ready"
    assert next_task(run)["publication_ready"] is False
    assert next_task(run)["current_review_required"] is True


def test_revision_carries_strengths_from_original_review(tmp_path):
    run = prepared(tmp_path)
    fact, literary = reviews(run)
    literary["strengths"] = [{"quote": "Сохраняйте ресурс", "reason": "Прямое действие"}]
    literary["dimensions"]["coherence"] = "needs_work"
    submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))
    submit(run, stage="literary_review", artifact=write(tmp_path, "lit.json", literary))
    assert next_task(run).get("keep_spans") == literary["strengths"]
    revise(run, artifact=write(tmp_path, "revised.md", "# Совет\n\n" + TEXT))
    assert next_task(run).get("keep_spans") == literary["strengths"]


def test_new_run_requires_extended_review_but_old_runs_remain_compatible(tmp_path):
    run = prepared(tmp_path)
    fact, literary = reviews(run)
    literary.pop("strengths")
    submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))
    result = submit(run, stage="literary_review", artifact=write(tmp_path, "lit.json", literary))
    assert result["blocked"]


def test_literary_reviewer_does_not_receive_factual_verdict(tmp_path):
    run = prepared(tmp_path)
    fact, _ = reviews(run)
    submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))
    task = next_task(run)
    assert task["stage"] == "literary_review"
    assert "fact_review" not in task["inputs"]
    assert {"research", "draft"} <= task["inputs"].keys()


def test_craft_guidance_reaches_applicable_stages_without_changing_evidence(tmp_path):
    run = prepared(tmp_path)
    fact, literary = reviews(run)
    factual_task = next_task(run)
    packet = factual_task["chapter_brief"]
    assert "craft_guidance" not in factual_task
    submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))
    task = next_task(run)
    assert task["craft_guidance"]["role"] == "review"
    assert task["craft_guidance"]["is_factual_evidence"] is False
    assert task["chapter_brief"] == packet
    assert "fact_review" not in task["inputs"]
    literary["dimensions"]["coherence"] = "needs_work"
    submit(run, stage="literary_review", artifact=write(tmp_path, "lit.json", literary))
    repair = next_task(run)
    assert repair["stage"] == "draft"
    assert repair["craft_guidance"]["role"] == "write"
    assert repair["chapter_brief"] == packet
    expected = {
        "substance",
        "advice_basis",
        "genre",
        "plain_language",
        "boards",
        "owner_corrections",
        "delivery",
    }
    for current in (task, repair):
        checks = current["craft_guidance"]["reader_quality_checks"]
        assert {check["id"] for check in checks} == expected
        assert all(check["task"].strip() for check in checks)
    repair["craft_guidance"]["reader_quality_checks"].clear()
    assert next_task(run)["craft_guidance"]["reader_quality_checks"]
    # A task is a fresh snapshot; a caller cannot change future task policy.
    repair["craft_guidance"]["principles"].clear()
    assert next_task(run)["craft_guidance"]["principles"]
    from editorteam.publication_run import craft_guidance

    for stage in ("sources", "research"):
        assert craft_guidance(stage)["role"] == "research"
        assert craft_guidance(stage)["is_factual_evidence"] is False
        assert "reader_quality_checks" not in craft_guidance(stage)
    assert craft_guidance("ready") is None


@pytest.mark.parametrize(
    "stage, expected",
    [
        ("sources", ["research"]),
        ("research", ["research"]),
        ("draft", ["author", "deletion_pass", "prose"]),
        ("literary_review", ["author", "deletion_pass", "prose"]),
    ],
)
def test_editorial_passes_are_role_scoped_fresh_guidance(stage, expected):
    from editorteam.publication_run import craft_guidance

    guidance = craft_guidance(stage)
    assert [item["id"] for item in guidance["editorial_passes"]] == expected
    assert all(item["task"].strip() for item in guidance["editorial_passes"])
    assert guidance["is_factual_evidence"] is False
    guidance["editorial_passes"][0]["task"] = "changed by caller"
    assert craft_guidance(stage)["editorial_passes"][0]["task"] != "changed by caller"
    assert craft_guidance("fact_review") is None
    assert craft_guidance("ready") is None


def test_writer_packet_keeps_question_conditions_and_source_context(tmp_path):
    run = prepared(tmp_path)
    task = next_task(run)
    packet = task["chapter_brief"]
    assert packet["handoff_sha256"] == task["handoff_sha256"]
    chapter = packet["chapters"][0]
    assert chapter["questions"][0]["question"] == "Когда сохранять ресурс?"
    claim = chapter["claims"][0]
    assert claim["condition"] == "при слабой позиции"
    assert claim["exception"] == "кроме угрозы поражения"
    assert claim["evidence"][0]["quote"] == TEXT
    assert claim["evidence"][0]["url"] == "https://example.org/guide"
    assert "fact_review" not in packet
    # Derivation is read-only and deterministic, not a second mutable source.
    snapshot = (run / "state.json").read_bytes()
    assert next_task(run)["chapter_brief"] == packet
    assert (run / "state.json").read_bytes() == snapshot


def test_packet_preserves_optional_claims_and_research_limits():
    from editorteam.publication_run import chapter_brief

    bundle = handoff()
    bundle["claims"][0]["research_context"] = {
        "limitations": ["маленькая выборка"],
        "counterevidence": [{"quote": "Исключение"}],
    }
    bundle["claims"].append({**bundle["claims"][0], "claim_id": "CLM-2"})
    bundle["chapters"][0]["decision_cards"] = [{"question": "Альтернатива?", "gaps": []}]
    packet = chapter_brief(bundle)
    assert (
        packet["chapters"][0]["claims"][0]["research_context"]
        == bundle["claims"][0]["research_context"]
    )
    assert packet["chapters"][0]["decision_cards"] == bundle["chapters"][0]["decision_cards"]
    assert packet["additional_claims"][0]["claim_id"] == "CLM-2"
    packet["chapters"][0]["claims"][0]["condition"] = "changed"
    assert bundle["claims"][0]["condition"] == "при слабой позиции"


def test_legacy_run_without_version_is_readable_but_requires_current_review_for_export(tmp_path):
    run = prepared(tmp_path)
    state = status(run)
    state.pop("review_contract_version")
    (run / "state.json").write_text(json.dumps(state), encoding="utf-8")
    fact, literary = reviews(run)
    for key in ("strengths", "paragraph_functions", "reader_check", "whole_article_checked"):
        literary.pop(key)
    submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))
    submit(run, stage="literary_review", artifact=write(tmp_path, "lit.json", literary))
    pass_reader(run, tmp_path)
    output = tmp_path / "legacy-final.md"
    with pytest.raises(ValueError, match="current independent re-review required"):
        export(run, output=output)
    assert not output.exists()
    assert status(run)["history"]
    assert next_task(run)["publication_ready"] is False


def test_shared_handoff_metadata_survives_saved_receipts_and_next_task(tmp_path):
    fixture = json.loads(
        (Path(__file__).resolve().parents[2] / "tests/fixtures/editorial-boundary.json").read_text(
            encoding="utf-8"
        )
    )
    h = fixture["handoff"]
    run = tmp_path / "run"
    init_run(run, brief=h["brief"], patch=h["patch"], profile=h["style_profile"], shortcodes="off")
    configure_context(
        run,
        artifact=write(
            tmp_path,
            "context.json",
            {
                "schema_version": 1,
                "profile": h["style_profile"],
                "article_plan": {
                    **article_plan(),
                    "sections": [
                        {
                            **article_plan()["sections"][0],
                            "claim_ids": list(
                                {key for row in h["chapters"] for key in row["required_claim_ids"]}
                            ),
                        }
                    ],
                },
                "requirements": [{"id": "scope", "instruction": "Preserve source scope."}],
                "style_examples": [],
                "style_note": "Metadata transport fixture only.",
            },
        ),
    )
    text = fixture["source_text"]
    rows = [
        {
            "id": "one",
            "source": "synthetic",
            "url": h["sources"][0]["url"],
            "text": text,
            "access": "full",
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "retrieved_at": "2026-10-19T00:00:00Z",
        }
    ]
    submit(run, stage="sources", artifact=write(tmp_path, "sources.json", rows))
    artifact = write(tmp_path, "handoff.json", h)
    submit(run, stage="research", artifact=artifact)
    for stage in ("draft", "deletion_pass", "fact_review"):
        task = next_task(run)
        assert task["stage"] == stage
        assert Path(task["inputs"]["research"]).read_bytes() == artifact.read_bytes()
        if stage == "deletion_pass":
            complete_deletion(run)
        if stage == "draft":
            submit(run, stage="draft", artifact=write(tmp_path, "draft.md", text))


def test_uncollected_counterevidence_cannot_be_submitted(tmp_path):
    from editorteam.publication_run import _ground_sources

    fixture = json.loads(
        (Path(__file__).resolve().parents[2] / "tests/fixtures/editorial-boundary.json").read_text(
            encoding="utf-8"
        )
    )
    h = fixture["handoff"]
    h["claims"][0]["research_context"]["counterevidence"][0]["quote"] = (
        "A never-collected objection."
    )
    assert _ground_sources(h, [{"url": h["sources"][0]["url"], "text": fixture["source_text"]}])


def test_entity_hints_reach_reviewer_without_approving_a_draft(tmp_path):
    run = prepared(tmp_path)
    revise(run, artifact=write(tmp_path, "with-name.md", TEXT + " Новая Карта"))
    complete_deletion(run)
    task = next_task(run)
    assert any("Новая Карта" in hint for hint in task["entity_hints"])
    assert "Непроверенные" in task["entity_hints_policy"]
    assert task["role"] == "independent_fact_reviewer"
    with pytest.raises(ValueError, match="independent reviews"):
        export(run, output=tmp_path / "final.md")
    factual, _ = reviews(run)
    factual["unsupported_claims"] = ["Новая Карта не подтверждена источником"]
    state = submit(run, stage="fact_review", artifact=write(tmp_path, "rejected.json", factual))
    assert state["blocked"]
    assert state["stage"] == "fact_review"


def test_sequential_submission_and_export_are_real_receipts(tmp_path):
    run = prepared(tmp_path)
    with pytest.raises(ValueError):
        export(run, output=tmp_path / "final.md")
    fact, literary = reviews(run)
    with pytest.raises(ValueError):
        submit(run, stage="literary_review", artifact=write(tmp_path, "literary.json", literary))
    submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))
    submit(run, stage="literary_review", artifact=tmp_path / "literary.json")
    assert status(run)["stage"] == "reader_review"
    with pytest.raises(ValueError, match="independent reviews"):
        export(run, output=tmp_path / "final.md")
    pass_reader(run, tmp_path)
    assert status(run)["stage"] == "ready"
    export(run, output=tmp_path / "final.md")
    assert (tmp_path / "final.md").read_text(encoding="utf-8") == TEXT
    with pytest.raises(FileExistsError):
        export(run, output=tmp_path / "final.md")


def test_review_loss_requires_revision_and_keeps_rejected_report(tmp_path):
    run = prepared(tmp_path)
    fact, _ = reviews(run)
    fact["claims"][0]["condition_quote"] = "Несуществующая цитата"
    result = submit(run, stage="fact_review", artifact=write(tmp_path, "bad.json", fact))
    assert result["blocked"]
    assert result["history"][-1]["accepted"] is False
    assert next_task(run)["stage"] == "draft"
    revised = write(tmp_path, "revision.md", "# Совет\n\n" + TEXT)
    result = revise(run, artifact=revised)
    assert result["stage"] == "deletion_pass"
    assert "fact_review" not in result["artifacts"]
    assert result["history"][-2]["accepted"] is False
    assert (run / result["history"][-2]["path"]).read_text(encoding="utf-8")
    revise(run, artifact=write(tmp_path, "revision2.md", "# Другой заголовок\n\n" + TEXT))
    with pytest.raises(ValueError, match="budget"):
        revise(run, artifact=revised)


def test_stale_review_and_artifact_drift_fail_closed(tmp_path):
    run = prepared(tmp_path)
    fact, _ = reviews(run)
    fact["article_sha256"] = "0" * 64
    result = submit(run, stage="fact_review", artifact=write(tmp_path, "stale.json", fact))
    assert result["blocked"]
    stored = run / result["artifacts"]["draft"]["path"]
    stored.write_text("drift", encoding="utf-8")
    with pytest.raises(ValueError, match="drift"):
        next_task(run)


def test_handoff_sources_need_real_full_text_quotes(tmp_path):
    run = tmp_path / "run"
    init_run(run, brief="Гайд", patch="test", profile="guide", shortcodes="off")
    rows = [
        {
            "id": "one",
            "source": "mcp",
            "url": "https://example.org/guide",
            "text": "Other text",
            "access": "full",
            "sha256": hashlib.sha256(b"Other text").hexdigest(),
            "retrieved_at": "2026-10-10T12:00:00Z",
        }
    ]
    submit(run, stage="sources", artifact=write(tmp_path, "sources.json", rows))
    with pytest.raises(ValueError, match="source quote"):
        submit(run, stage="research", artifact=write(tmp_path, "handoff.json", handoff()))


def test_receipt_paths_cannot_escape_run(tmp_path):
    run = prepared(tmp_path)
    state = status(run)
    state["history"][0]["path"] = "../sources.json"
    state["artifacts"]["sources"]["path"] = "../sources.json"
    (run / "state.json").write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(ValueError, match="escapes"):
        status(run)


@pytest.mark.parametrize("bad", ["hash", "provenance", "excerpt"])
def test_sources_cannot_hide_missing_provenance_or_partial_content(tmp_path, bad):
    run = tmp_path / "run"
    init_run(run, brief="Гайд", patch="test", profile="guide", shortcodes="off")
    row = {
        "id": "one",
        "source": "mcp",
        "url": "https://example.org/guide",
        "text": TEXT,
        "access": "full",
        "sha256": hashlib.sha256(TEXT.encode()).hexdigest(),
        "retrieved_at": "2026-10-10T12:00:00Z",
    }
    if bad == "hash":
        row["sha256"] = "0" * 64
    elif bad == "provenance":
        row["retrieved_at"] = None
    else:
        row["access"] = "excerpt"
    with pytest.raises(ValueError):
        submit(run, stage="sources", artifact=write(tmp_path, "bad.json", [row]))
    assert status(run)["history"] == []


def test_missing_condition_and_missing_citation_cannot_pass(tmp_path):
    run = prepared(tmp_path)
    # A linked article must cite approved evidence exactly; an article without
    # any link keeps provenance in the review receipt instead.
    revised = TEXT.replace("при слабой позиции, ", "").replace(
        "https://example.org/guide", "https://example.org/other"
    )
    revise(run, artifact=write(tmp_path, "missing.md", revised))
    fact, _ = reviews(run)
    result = submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))
    assert result["blocked"]
    assert any("condition" in error for error in result["blocked"]["errors"])
    assert any("cited" in error for error in result["blocked"]["errors"])


def test_revision_clears_both_reviews_and_preserves_export_and_draft_history(tmp_path):
    run = prepared(tmp_path)
    fact, literary = reviews(run)
    submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))
    submit(run, stage="literary_review", artifact=write(tmp_path, "literary.json", literary))
    pass_reader(run, tmp_path)
    export(run, output=tmp_path / "final.md")
    old = status(run)
    revised = revise(run, artifact=write(tmp_path, "revision.md", "# Совет\n\n" + TEXT))
    assert set(revised["artifacts"]) == {"sources", "research", "draft"}
    assert revised["export"] is None
    assert len(revised["export_history"]) == 1
    assert (tmp_path / "final.md").read_text(encoding="utf-8") == TEXT
    for receipt in old["history"]:
        assert receipt in revised["history"]
        assert (run / receipt["path"]).exists()
    with pytest.raises(ValueError):
        export(run, output=tmp_path / "revised-final.md")


def test_active_operation_lock_prevents_overlapping_mutations(tmp_path):
    run = prepared(tmp_path)
    (run / ".publication.lock").write_text("active", encoding="utf-8")
    with pytest.raises(ValueError, match="locked"):
        revise(run, artifact=write(tmp_path, "revision.md", "# Совет\n\n" + TEXT))
    assert (run / ".publication.lock").read_text(encoding="utf-8") == "active"


def test_bad_report_can_be_rechecked_once_without_changing_good_draft(tmp_path):
    run = prepared(tmp_path)
    fact, _ = reviews(run)
    stale = {**fact, "article_sha256": "0" * 64}
    rejected = submit(run, stage="fact_review", artifact=write(tmp_path, "stale.json", stale))
    assert rejected["blocked"]
    retried = submit(
        run, stage="fact_review", artifact=write(tmp_path, "correct.json", fact), retry_review=True
    )
    assert retried["stage"] == "literary_review"
    assert retried["blocked"] is None
    assert retried["draft_revisions"] == 0
    assert retried["history"][-2]["accepted"] is False


def test_review_recheck_budget_is_bound_to_stage_and_draft_version(tmp_path):
    run = prepared(tmp_path)
    fact, _ = reviews(run)
    fact["status"] = "repair"
    report = write(tmp_path, "bad.json", fact)
    submit(run, stage="fact_review", artifact=report)
    submit(run, stage="fact_review", artifact=report, retry_review=True)
    with pytest.raises(ValueError, match="recheck budget"):
        submit(run, stage="fact_review", artifact=report, retry_review=True)
    assert len(status(run)["history"]) == 6
    revise(run, artifact=write(tmp_path, "revision.md", "# Совет\n\n" + TEXT))
    assert status(run)["review_retries"]["fact_review"] == 0


@pytest.mark.parametrize(
    "other_url", ["https://example.org/guide/", "https://example.org/guide#other"]
)
def test_source_grounding_does_not_trust_unverified_url_aliases(tmp_path, other_url):
    run = tmp_path / "run"
    init_run(run, brief="Гайд", patch="test", profile="guide", shortcodes="off")
    rows = [
        {
            "id": "one",
            "source": "mcp",
            "url": other_url,
            "text": TEXT,
            "access": "full",
            "sha256": hashlib.sha256(TEXT.encode()).hexdigest(),
            "retrieved_at": "2026-10-10T12:00:00Z",
        }
    ]
    submit(run, stage="sources", artifact=write(tmp_path, "sources.json", rows))
    with pytest.raises(ValueError, match="source quote"):
        submit(run, stage="research", artifact=write(tmp_path, "handoff.json", handoff()))


@pytest.mark.parametrize("change", ["missing", "changed"])
def test_external_export_change_does_not_break_resuming_run(tmp_path, change):
    run = prepared(tmp_path)
    fact, literary = reviews(run)
    submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))
    submit(run, stage="literary_review", artifact=write(tmp_path, "literary.json", literary))
    pass_reader(run, tmp_path)
    output = tmp_path / "final.md"
    export(run, output=output)
    if change == "missing":
        output.unlink()
    else:
        output.write_text("User edit", encoding="utf-8")
    assert status(run)["export_status"] == change
    assert next_task(run)["stage"] == "ready"
    export(run, output=tmp_path / "restored.md")
    assert (tmp_path / "restored.md").read_text(encoding="utf-8") == TEXT
    revise(run, artifact=write(tmp_path, "revision.md", "# Совет\n\n" + TEXT))


@pytest.mark.parametrize("invalid", [[], None, {"schema_version": 1, "stage": "ready"}])
def test_malformed_state_returns_controlled_error(tmp_path, invalid):
    run = tmp_path / "run"
    init_run(run, brief="Гайд", patch="test", profile="guide", shortcodes="off")
    (run / "state.json").write_text(json.dumps(invalid), encoding="utf-8")
    with pytest.raises(ValueError, match="state"):
        status(run)


def test_saved_research_cannot_be_relabelled_with_a_new_patch(tmp_path):
    run = prepared(tmp_path)
    state = status(run)
    state["patch"] = "new-patch"
    (run / "state.json").write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(ValueError, match="patch"):
        next_task(run)


@pytest.mark.parametrize(
    "field,value",
    [
        ("shortcodes", []),
        ("review_retries", {"fact_review": 0, "literary_review": 0, "other": "bad"}),
        ("stage", "sources"),
    ],
)
def test_invalid_state_control_fields_fail_closed(tmp_path, field, value):
    run = prepared(tmp_path)
    state = status(run)
    state[field] = value
    (run / "state.json").write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(ValueError, match="state"):
        status(run)


def test_continue_research_preserves_parent_and_requires_new_reviews(tmp_path):
    from editorteam.publication_run import continue_research

    parent = prepared(tmp_path)
    before = {str(p.relative_to(parent)): p.read_bytes() for p in parent.rglob("*") if p.is_file()}
    child = tmp_path / "continued"
    continue_research(parent, output=child, questions=["Когда условие меняет выбор?"])
    task = next_task(child)
    assert task["stage"] == "sources"
    assert task["continuation"]["questions"] == ["Когда условие меняет выбор?"]
    assert Path(task["continuation"]["draft"]).read_text() == TEXT
    sources = Path(task["continuation"]["sources"])
    submit(child, stage="sources", artifact=sources)
    submit(child, stage="research", artifact=write(tmp_path, "continued-handoff.json", handoff()))
    assert next_task(child)["stage"] == "draft"
    assert "fact_review" not in status(child)["artifacts"]
    with pytest.raises(ValueError, match="reviews"):
        export(child, output=tmp_path / "not-ready.md")
    assert before == {
        str(p.relative_to(parent)): p.read_bytes() for p in parent.rglob("*") if p.is_file()
    }
    sources.write_text("[]")
    with pytest.raises(ValueError, match="drift"):
        next_task(child)


def test_continuation_cannot_drop_sources_or_overwrite_parent(tmp_path):
    from editorteam.publication_run import continue_research

    parent = prepared(tmp_path)
    for output in (parent, parent / "nested"):
        with pytest.raises(ValueError):
            continue_research(parent, output=output, questions=["Почему?"])
    child = tmp_path / "continued"
    with pytest.raises(ValueError):
        continue_research(parent, output=child, questions=[""])
    assert not child.exists()
    continue_research(parent, output=child, questions=["Почему?"])
    original = json.loads(Path(next_task(child)["continuation"]["sources"]).read_text())
    changed = {**original[0], "url": "https://example.org/different"}
    with pytest.raises(ValueError, match="preserve"):
        submit(child, stage="sources", artifact=write(tmp_path, "changed-sources.json", [changed]))
    changed_text = "Подменённый текст источника."
    changed = {
        **original[0],
        "text": changed_text,
        "sha256": hashlib.sha256(changed_text.encode()).hexdigest(),
    }
    with pytest.raises(ValueError, match="preserve"):
        submit(child, stage="sources", artifact=write(tmp_path, "changed-text.json", [changed]))
    assert status(child)["stage"] == "sources"


@pytest.mark.skipif(not shutil.which("node"), reason="optional Node language bank helper")
@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_feedback_captures_real_bytes_as_pending_and_restarts_reviews(tmp_path, newline):
    from editorteam.publication_run import feedback

    run = prepared(tmp_path)
    final = tmp_path / "editor-final.md"
    final.write_bytes((f"# Совет{newline}{newline}" + TEXT).encode("utf-8"))
    output = tmp_path / "capture"
    feedback(
        run,
        artifact=final,
        output=output,
        reason="Уточнил подачу",
        game="hearthstone",
        editorial_mode="GUIDE",
        synthetic=True,
    )
    row = json.loads((output / "review.json").read_text(encoding="utf-8"))["examples"][0]
    assert row["before"] == TEXT
    assert row["after"].encode("utf-8") == final.read_bytes()
    assert (output / "final.md").read_bytes() == final.read_bytes()
    assert row["status"] == "pending" and row["approval"] is None and row["synthetic"]
    assert (output / "draft.md").read_text() == TEXT
    assert status(run)["stage"] == "deletion_pass"
    assert status(run)["draft_revisions"] == 1
    before = (run / "state.json").read_bytes()
    with pytest.raises(ValueError):
        feedback(
            run,
            artifact=write(tmp_path, "another.md", TEXT + "\nЕщё."),
            output=output,
            reason="Правка",
            game="hearthstone",
            editorial_mode="GUIDE",
            synthetic=True,
        )
    assert (run / "state.json").read_bytes() == before


def test_feedback_requires_explicit_source_kind_before_mutation(tmp_path):
    from editorteam.publication_run import feedback

    run = prepared(tmp_path)
    before = (run / "state.json").read_bytes()
    with pytest.raises(ValueError):
        feedback(
            run,
            artifact=write(tmp_path, "final.md", TEXT + "\nПравка."),
            output=tmp_path / "capture",
            reason="Правка",
            game="hearthstone",
            editorial_mode="GUIDE",
        )
    assert (run / "state.json").read_bytes() == before
    assert not (tmp_path / "capture").exists()


def test_exhausted_revision_budget_never_creates_feedback_capture(tmp_path):
    from editorteam.publication_run import feedback

    run = prepared(tmp_path)
    for index in range(2):
        revise(run, artifact=write(tmp_path, f"revision-{index}.md", f"# Ревизия {index}\n{TEXT}"))
    with pytest.raises(ValueError, match="budget"):
        feedback(
            run,
            artifact=write(tmp_path, "final.md", TEXT + "\nФинал."),
            output=tmp_path / "capture",
            reason="Правка",
            game="hearthstone",
            editorial_mode="GUIDE",
            synthetic=True,
        )
    assert not (tmp_path / "capture").exists()


def test_draft_stage_exposes_plan_density_and_blocks_bloated_water_and_hollow_sections(tmp_path):
    from editorteam.publication_run import thesis_card

    run = tmp_path / "run"
    init_run(run, brief="Гайд", patch="test", profile="guide", shortcodes="off")
    hollow_plan = article_plan()
    hollow_plan["sections"].append(
        {
            "id": "water",
            "question": "Вода?",
            "contribution": "Пересказ.",
            "depends_on": ["decision"],
            "claim_ids": [],
        }
    )
    configure_context(
        run,
        artifact=write(
            tmp_path,
            "ctx.json",
            {
                "schema_version": 1,
                "profile": "guide",
                "article_plan": hollow_plan,
                "requirements": [{"id": "conditions", "instruction": "Сохрани условие."}],
                "style_examples": [],
                "style_note": "Тест плотности.",
            },
        ),
    )
    rows = [
        {
            "id": "one",
            "source": "mcp",
            "url": "https://example.org/guide",
            "text": TEXT,
            "access": "full",
            "sha256": hashlib.sha256(TEXT.encode()).hexdigest(),
            "retrieved_at": "2026-10-10T12:00:00Z",
        }
    ]
    submit(run, stage="sources", artifact=write(tmp_path, "sources.json", rows))
    submit(run, stage="research", artifact=write(tmp_path, "handoff.json", handoff()))
    task = next_task(run)
    assert task["plan_density"]["status"] == "blocked"
    assert not task["publication_ready"]
    assert "БЛОКЕР ПЛОТНОСТИ" in thesis_card(run)
    with pytest.raises(ValueError, match="density blocker"):
        submit(run, stage="draft", artifact=write(tmp_path, "draft.md", TEXT))

    configure_context(
        run,
        artifact=write(
            tmp_path,
            "ctx-ok.json",
            {
                "schema_version": 1,
                "profile": "guide",
                "article_plan": article_plan(),
                "requirements": [{"id": "conditions", "instruction": "Сохрани условие."}],
                "style_examples": [],
                "style_note": "Тест плотности.",
            },
        ),
    )
    ok_task = next_task(run)
    assert ok_task["plan_density"]["status"] == "ok"
    assert "Бюджет объёма" in ok_task["instructions"]
    bloated_text = TEXT + "\n\n## Детали\n\n" + ("Пустая фраза для объёма. " * 70)
    with pytest.raises(ValueError, match="draft density blocker"):
        submit(run, stage="draft", artifact=write(tmp_path, "bloated.md", bloated_text))


def passed_literary(tmp_path):
    run = prepared(tmp_path)
    fact, literary = reviews(run)
    submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))
    submit(run, stage="literary_review", artifact=write(tmp_path, "literary.json", literary))
    return run


def test_reader_review_is_isolated_stage_after_literary_review(tmp_path):
    from editorteam.publication_review import READER_QUESTIONS
    from editorteam.publication_run import REVIEW_STAGES, ROLES, STAGES

    assert STAGES[-2:] == ("literary_review", "reader_review")
    assert "reader_review" in REVIEW_STAGES
    assert ROLES["reader_review"] == "independent_reader_reviewer"
    run = passed_literary(tmp_path)
    task = next_task(run)
    assert task["stage"] == "reader_review"
    assert task["role"] == "independent_reader_reviewer"
    # Only the article: no sources, handoff, other verdicts or author self-review.
    assert set(task["inputs"]) == {"draft"}
    for key in (
        "chapter_brief",
        "keep_spans",
        "author_context",
        "editorial_practices",
        "entity_hints",
        "craft_guidance",
    ):
        assert key not in task
    assert "истории авторского окна" in task["instructions"]
    assignment = task["reader_review_assignment"]
    assert [row["id"] for row in assignment["questions"]] == [
        "reread",
        "contradiction",
        "who_does_what",
        "name_pile",
        "ambiguous_reference",
        "missing_conclusion",
        "unexplained_claim",
    ]
    assert len(assignment["questions"]) == len(READER_QUESTIONS)
    assert {"article_sha256", "handoff_sha256"} <= task.keys()
    with pytest.raises(ValueError, match="independent reviews"):
        export(run, output=tmp_path / "final.md")


def test_reader_issue_blocks_export_and_requires_revision(tmp_path):
    run = passed_literary(tmp_path)
    report = reader_report(run)
    report["status"] = "repair"
    report["reader_checks"][1] = {
        "id": "contradiction",
        "status": "issue",
        "quote": "Сохраняйте ресурс",
        "reason": "Блок одновременно советует беречь ресурс и тратить его.",
    }
    state = submit(run, stage="reader_review", artifact=write(tmp_path, "reader-bad.json", report))
    assert state["blocked"]["stage"] == "reader_review"
    assert any("contradiction" in e for e in state["blocked"]["errors"])
    assert state["history"][-1]["accepted"] is False
    task = next_task(run)
    assert task["stage"] == "draft"
    assert task["review_recheck"]["role"] == "independent_reader_reviewer"
    with pytest.raises(ValueError, match="independent reviews"):
        export(run, output=tmp_path / "final.md")
    good = {**report, "status": "pass", "reader_checks": reader_report_rows()}
    with pytest.raises(ValueError, match="rejected review requires revise"):
        submit(run, stage="reader_review", artifact=write(tmp_path, "reader-good.json", good))
    # One recheck of the report itself is allowed, then the budget is spent.
    still_bad = write(tmp_path, "reader-bad2.json", report)
    submit(run, stage="reader_review", artifact=still_bad, retry_review=True)
    with pytest.raises(ValueError, match="recheck budget"):
        submit(run, stage="reader_review", artifact=still_bad, retry_review=True)
    assert not (tmp_path / "final.md").exists()


def test_revise_and_context_reset_reader_review(tmp_path):
    run = passed_literary(tmp_path)
    report = reader_report(run)
    report["reader_checks"][0]["status"] = "issue"
    submit(run, stage="reader_review", artifact=write(tmp_path, "reader-bad.json", report))
    submit(
        run,
        stage="reader_review",
        artifact=write(tmp_path, "reader-bad.json", report),
        retry_review=True,
    )
    assert status(run)["review_retries"]["reader_review"] == 1
    revised = revise(run, artifact=write(tmp_path, "revision.md", "# Совет\n\n" + TEXT))
    assert "reader_review" not in revised["artifacts"]
    assert revised["review_retries"] == {
        "fact_review": 0,
        "literary_review": 0,
        "reader_review": 0,
    }
    assert revised["stage"] == "deletion_pass"
    fact, literary = reviews(run)
    submit(run, stage="fact_review", artifact=write(tmp_path, "fact2.json", fact))
    submit(run, stage="literary_review", artifact=write(tmp_path, "lit2.json", literary))
    pass_reader(run, tmp_path)
    assert status(run)["stage"] == "ready"
    context = json.loads((tmp_path / "task-context.json").read_text(encoding="utf-8"))
    context["requirements"].append({"id": "new", "instruction": "Новое замечание владельца."})
    state = configure_context(run, artifact=write(tmp_path, "context2.json", context))
    assert not {"fact_review", "literary_review", "reader_review"} & set(state["artifacts"])
    assert state["stage"] == "deletion_pass"


def test_legacy_state_without_reader_review_loads_and_requires_it(tmp_path):
    run = passed_literary(tmp_path)
    state_path = run / "state.json"
    legacy = json.loads(state_path.read_text(encoding="utf-8"))
    # A run saved before reader_review existed: ready right after literary_review.
    legacy["stage"] = "ready"
    legacy["review_retries"] = {"fact_review": 0, "literary_review": 0}
    state_path.write_text(json.dumps(legacy), encoding="utf-8")
    loaded = status(run)
    assert loaded["stage"] == "reader_review"
    assert loaded["review_retries"]["reader_review"] == 0
    assert next_task(run)["stage"] == "reader_review"
    with pytest.raises(ValueError, match="independent reviews"):
        export(run, output=tmp_path / "final.md")
    pass_reader(run, tmp_path)
    export(run, output=tmp_path / "final.md")
    assert (tmp_path / "final.md").read_text(encoding="utf-8") == TEXT
