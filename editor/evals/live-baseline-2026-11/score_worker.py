"""Детерминированные шаги одного worktree EditorTeam (без вызова модели).

Запускается live_baseline.py и draft_measure.py отдельным процессом с
PYTHONPATH=<worktree>/editor/src, поэтому каждый шаг выполняет код именно того
worktree, который его вызвал.
Вход — JSON в stdin: {"op": "typography" | "measure" | "validate" | "draft_task"
| "draft_gates", "items": [...]}.
Выход — JSON-массив результатов в stdout в том же порядке.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def _typography(item: dict) -> dict:
    from editorteam import typography

    text = item["text"]
    try:
        result = typography.typograph(text)
    except typography.ToolUnavailable as exc:
        return {"text": text, "status": f"unavailable: {exc}"}
    except typography.TypographyError as exc:
        return {"text": text, "status": f"rejected: {exc}"}
    return {
        "text": result.text,
        "status": "applied",
        "lines_changed": result.lines_changed,
        "engine_version": result.engine_version,
    }


def _measure(item: dict) -> dict:
    from editorteam import text_metrics

    return text_metrics.measure(item["text"])


VALIDATE_FIELDS = (
    "mode",
    "depth",
    "declared_missing",
    "claims_before",
    "claims_after",
    "current_patch",
    "current_meta_epoch",
    "evidence_requested",
    "author",
    "meaning",
)


def _validate(item: dict) -> dict:
    from editorteam import server

    request = item["request"]
    kwargs = {key: request[key] for key in VALIDATE_FIELDS if request.get(key) is not None}
    kwargs.setdefault("depth", "обычная")
    return server.validate(
        item["before"],
        item["after"],
        request.get("game") or "hearthstone",
        request.get("profile"),
        **kwargs,
    )


def _draft_task(item: dict) -> dict:
    """Задание этапа draft, которое нативный runner отдаёт автору (`publish.py next RUN`),
    и карточка `publish.py thesis-card RUN`. Только чтение каталога запуска."""
    from editorteam import publication_run

    run = Path(item["run"])
    return {
        "task": publication_run.next_task(run),
        "thesis_card": publication_run.thesis_card(run),
    }


def _draft_gates(item: dict) -> dict:
    """Детерминированные проверки черновика нативного запуска, без записи в запуск.

    submit — проверки `publication_run.submit(stage="draft")`: пустой текст,
    article_plan по handoff, плотность с текстом, запретные слова владельца.
    factual — жёсткие проверки `publication_review.validate_factual`, которые не
    зависят от отчёта рецензента: арифметика счёт/процент, URL вне одобренных
    evidence, новые числа и ID карт вне текста обязательных claims и патча.
    mechanics — `bg_mechanics_gate` для профилей Полей сражений (без досье).
    text_gate — гейты текста шлюза (`text_gates.run`) с профилем запуска.
    """
    from editorteam import profiles, publication_run, text_gates
    from editorteam import publication_review as review
    from editorteam.article_structure import plan_density_diagnostics, validate_plan_evidence
    from editorteam.integrity import arithmetic_issues
    from editorteam.publication_context import literal_errors

    run, text = Path(item["run"]), item["text"]
    state = publication_run._load(run)
    handoff = publication_run._json(publication_run._data(run, state, "research"))
    context = publication_run._author_context(run, state)[0]

    submit = [] if text.strip() else ["empty draft"]
    plan = context.get("article_plan")
    plan_errors = validate_plan_evidence(plan, handoff)
    budget = None
    if not plan_errors and "article_plan" in context:
        density = plan_density_diagnostics(
            plan, handoff, context, text=text, profile=state.get("profile")
        )
        plan_errors, budget = density["errors"], density["budget"]
    submit += plan_errors + literal_errors(context, text)

    # validate_factual после проверки отчёта: тот же расчёт одобренного текста и сущностей
    required = {cid for chapter in handoff["chapters"] for cid in chapter["required_claim_ids"]}
    claims = {row["claim_id"]: row for row in handoff["claims"] if row["claim_id"] in required}
    sources = {row["source_id"]: row for row in handoff["sources"]}
    factual = [
        {"kind": "arithmetic", "value": f"{issue['message']} {issue['suggestion']}"}
        for issue in arithmetic_issues(text)
    ]
    approved_urls = {
        sources[ref]["url"] for claim in claims.values() for ref in claim["evidence_refs"]
    }
    factual += [
        {"kind": "unapproved_url", "value": url}
        for url in sorted(review._urls(text) - approved_urls)
    ]
    approved = review._entities(f"{review._approved_text(handoff)}\n{handoff.get('patch') or ''}")
    approved["card_id"] |= review._source_card_ids(handoff, claims, sources)
    found = review._entities(text)
    for kind in approved:
        factual += [
            {"kind": f"new_{kind}", "value": v} for v in sorted(found[kind] - approved[kind])
        ]

    mechanics = []
    if state["profile"].startswith("battlegrounds"):
        from editorteam import bg_mechanics_gate

        mechanics = bg_mechanics_gate.check_bg_mechanics(
            text, expect_shortcodes=True if state["shortcodes"] == "on" else None
        )
    gate = text_gates.run(text, game="hearthstone", profile=profiles.load(state["profile"]))
    return {
        "submit": submit,
        "budget": budget,
        "factual": factual,
        "mechanics": [
            {"id": hit["id"], "severity": hit["severity"], "line": hit.get("line")}
            for hit in mechanics
        ],
        "text_gate": [
            {"kind": row["kind"], "severity": row.get("severity")}
            for row in gate.violations + gate.warnings
        ],
        "entity_hints": len(review.entity_hints(handoff, text)),
    }


OPS = {
    "typography": _typography,
    "measure": _measure,
    "validate": _validate,
    "draft_task": _draft_task,
    "draft_gates": _draft_gates,
}


def main() -> int:
    data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    op = OPS[data["op"]]
    out = [op(item) for item in data["items"]]
    sys.stdout.buffer.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
