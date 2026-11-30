#!/usr/bin/env python3
"""Замер приёмки T4.1: задание автору черновика нативного publication_run «до/после».

Этап — первичный draft нативного запуска (`publish.py next RUN` на стадии draft).
Для каждого входа prepare собирает копию реального запуска в состоянии «research
принят, черновика нет»: те же sources, handoff, author_context и stats-insights.
render вызывает `publication_run.next_task` и `thesis_card` кодом измеряемого
worktree и пишет промпт для агента-модели по RUNNER.md. score оценивает ответы
эталонным кодом: метрики T0.3 и детерминированные проверки черновика
(score_worker.py, операция draft_gates).

  python draft_measure.py prepare
  python draft_measure.py render  --run draft-before --system-worktree <before> --model "<модель>"
  python draft_measure.py status  --run draft-before
  python draft_measure.py score   --run draft-before --reference-worktree <финальный checkout>
  python draft_measure.py compare --runs draft-before draft-after

Тексты, задания и ответы лежат в игнорируемом build/live-baseline-2026-11/.
Только stdlib; код EditorTeam запускается отдельными процессами.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import live_baseline as LB  # noqa: E402

MANIFEST = HERE / "draft_manifest.json"
INPUTS = "_draft_inputs"
STAGE = "01-draft"
ARTIFACTS = ("sources", "research")
FACTUAL_KINDS = ("arithmetic", "unapproved_url", "new_number", "new_card_id")

# Обёртка задания для агента-модели. Одинакова для всех run: меняется только
# JSON задания и карточка тезиса, которые рендерит код измеряемого worktree.
SYSTEM = """\
Ты — автор (role writer) нативного запуска публикации ManacostTeam (manacost-publish).
Оркестратор выполнил `publish.py next RUN` и передал тебе задание этапа draft — JSON
ниже — и вывод `publish.py thesis-card RUN`. Выполни задание: напиши первичный
черновик статьи.

Условия этого запуска:
- author_context и article_plan уже сохранены (см. context_status и plan_status
  задания). Команды runner'а (context, thesis-card, submit) выполняет оркестратор,
  ты их не запускаешь.
- Читать можно только файлы по путям из поля inputs задания (sources и research).
  Другие файлы, веб, навыки, MCP и субагенты недоступны.
- Ответ — только текст статьи в Markdown (UTF-8): без вступления, пояснений и
  обёртки в блок кода.
"""


# ── manifest и копии запусков ───────────────────────────────────────────


def load_manifest(path: Path = MANIFEST, roots: dict[str, str] | None = None) -> dict:
    manifest = LB.read_json(path)
    if manifest.get("schema") != 1 or not isinstance(manifest.get("items"), list):
        raise ValueError("draft manifest: нужен schema=1 и список items")
    manifest["roots"] = LB.resolve_roots(manifest.get("roots", {}), Path(path).parent, roots)
    seen = set()
    for item in manifest["items"]:
        item_id = item.get("id")
        if not item_id or item_id in seen or not item_id.replace("-", "").isalnum():
            raise ValueError(f"draft manifest: id {item_id!r} пустой, повторяется или недопустим")
        seen.add(item_id)
        for key in (*ARTIFACTS, "context", "original_draft"):
            if len(item.get(key, {}).get("sha256", "")) != 64:
                raise ValueError(f"draft manifest: {item_id}: нет {key}.sha256")
    return manifest


def _pinned(run: Path, ref: dict) -> bytes:
    data = (run / ref["path"]).read_bytes()
    if LB.sha256(data) != ref["sha256"]:
        raise ValueError(f"sha256 не совпадает с manifest: {run / ref['path']}")
    return data


def _receipt(stage: str, ref: dict) -> dict:
    # Та же форма, что publication_run._record для принятого артефакта.
    return {
        "stage": stage,
        "path": ref["path"],
        "sha256": ref["sha256"],
        "errors": [],
        "accepted": True,
        "draft_revision": 0,
    }


def clone_run(source: Path, item: dict, target: Path) -> dict:
    """Копия запуска на стадии draft: принятые sources и research, последний пакет
    author_context и stats-insights. Исходный запуск только читается."""
    original = LB.read_json(source / "state.json")
    receipts = {row["sha256"] for row in original["history"]}
    for stage in ARTIFACTS:
        if item[stage]["sha256"] not in receipts:
            raise ValueError(f"{item['id']}: {stage} нет в истории {source}")
    contexts = {row["sha256"] for row in original.get("author_context_history", [])}
    if item["context"]["sha256"] not in contexts:
        raise ValueError(f"{item['id']}: author_context нет в истории {source}")
    if target.exists():
        shutil.rmtree(target)
    (target / "artifacts").mkdir(parents=True)
    for key in (*ARTIFACTS, "context"):
        (target / item[key]["path"]).write_bytes(_pinned(source, item[key]))
    if item.get("stats_insights"):
        (target / "stats-insights.json").write_bytes(_pinned(source, item["stats_insights"]))
    history = [_receipt(stage, item[stage]) for stage in ARTIFACTS]
    state = {
        "schema_version": 1,
        "review_contract_version": original.get("review_contract_version", 1),
        **{key: original[key] for key in ("brief", "patch", "profile", "shortcodes")},
        "stage": "draft",
        "draft_revisions": 0,
        "artifacts": {row["stage"]: row for row in history},
        "history": history,
        "blocked": None,
        "export": None,
        "export_history": [],
        "review_retries": {"fact_review": 0, "literary_review": 0},
        "author_context_history": [
            {"path": item["context"]["path"], "sha256": item["context"]["sha256"]}
        ],
    }
    LB.write_json(target / "state.json", state)
    return state


def cmd_prepare(args) -> int:
    manifest = load_manifest(args.manifest, args.roots)
    inputs = args.out / INPUTS
    lock = {
        "created_at": LB.now(),
        "manifest_sha256": LB.sha256(args.manifest.read_bytes()),
        "items": [],
    }
    for item in manifest["items"]:
        source = LB.resolve(manifest, item["run"])
        folder = inputs / item["id"]
        state = clone_run(source, item, folder / "run")
        draft = _pinned(source, item["original_draft"]).decode("utf-8-sig").replace("\r\n", "\n")
        (folder / "original-draft.md").write_text(draft, encoding="utf-8", newline="\n")
        lock["items"].append(
            {
                "id": item["id"],
                "source_run": str(source),
                "profile": state["profile"],
                "state_sha256": LB.sha256((folder / "run" / "state.json").read_bytes()),
                "original_draft_words": LB.words(draft),
            }
        )
        print(f"{item['id']}: {state['profile']}, исходный черновик {LB.words(draft)} слов")
    LB.write_json(inputs / "inputs.lock.json", lock)
    return 0


# ── render ──────────────────────────────────────────────────────────────


def render_prompt(run: str, item_id: str, commit: str, rendered: dict) -> str:
    task = json.dumps(rendered["task"], ensure_ascii=False, indent=2)
    return (
        f"<!-- live-baseline draft run={run} id={item_id} commit={commit[:12]} -->\n"
        f"<<<SYSTEM>>>\n{SYSTEM}"
        "<<<USER>>>\n"
        "Задание этапа draft — вывод `publish.py next RUN`:\n\n"
        f"```json\n{task}\n```\n\n"
        "Вывод `publish.py thesis-card RUN`:\n\n"
        f"```text\n{rendered['thesis_card']}\n```\n"
    )


def item_ids(out: Path, wanted: str | None) -> list[str]:
    inputs = out / INPUTS
    if not (inputs / "inputs.lock.json").exists():
        raise ValueError("сначала выполните prepare")
    ids = sorted(p.name for p in inputs.iterdir() if (p / "run" / "state.json").exists())
    if wanted:
        names = set(wanted.split(","))
        ids = [i for i in ids if i in names]
    return ids


def cmd_render(args) -> int:
    worktree = args.system_worktree.resolve()
    if not (worktree / "editor" / "src" / "editorteam" / "publication_run.py").exists():
        raise ValueError(f"{worktree}: нет editor/src/editorteam/publication_run.py")
    ids = item_ids(args.out, args.items)
    run_dir = args.out / args.run
    run_dir.mkdir(parents=True, exist_ok=True)
    info = LB.commit_info(worktree)
    meta_path = run_dir / "run.json"
    meta = LB.read_json(meta_path) if meta_path.exists() else None
    if meta is None:
        meta = {
            "schema": 1,
            "run": args.run,
            "stage": "native draft: publication_run.next_task + thesis_card",
            "system_worktree": str(worktree),
            "commit": info["commit"],
            "model": args.model,
            "created_at": LB.now(),
            "renders": [],
        }
    else:
        for key, value in (
            ("system_worktree", str(worktree)),
            ("commit", info["commit"]),
            ("model", args.model),
        ):
            if meta[key] != value:
                raise ValueError(f"run {args.run}: {key} был {meta[key]!r}, сейчас {value!r}")
    runs = [str((args.out / INPUTS / i / "run").resolve()) for i in ids]
    rendered = LB.run_worker(worktree, args.python, "draft_task", [{"run": r} for r in runs])
    for item_id, result in zip(ids, rendered, strict=True):
        folder = run_dir / item_id
        folder.mkdir(exist_ok=True)
        if result["task"].get("stage") != "draft":
            raise ValueError(f"{item_id}: runner выдал стадию {result['task'].get('stage')!r}")
        prompt = render_prompt(args.run, item_id, info["commit"], result)
        target = folder / f"{STAGE}.prompt.md"
        if target.exists() and target.read_text(encoding="utf-8") != prompt:
            raise ValueError(f"{item_id}: промпт изменился с прошлого рендера; начните новый run")
        target.write_text(prompt, encoding="utf-8", newline="\n")
        LB.write_json(folder / f"{STAGE}.task.json", result["task"])
        (folder / f"{STAGE}.thesis-card.txt").write_text(
            result["thesis_card"] + "\n", encoding="utf-8", newline="\n"
        )
        LB.write_json(
            folder / "status.json",
            {
                "stage": STAGE,
                "prompt_sha256": LB.sha256(prompt.encode("utf-8")),
                "prompt_chars": len(prompt),
                "rendered_at": LB.now(),
            },
        )
    meta["renders"].append(
        {
            "at": LB.now(),
            "commit": info["commit"],
            "dirty_paths": info["dirty_paths"],
            "items": ids,
        }
    )
    LB.write_json(meta_path, meta)
    return cmd_status(args)


def item_state(folder: Path) -> dict:
    status = LB.read_json(folder / "status.json")
    prompt = folder / f"{STAGE}.prompt.md"
    if LB.sha256(prompt.read_bytes()) != status["prompt_sha256"]:
        return {"state": "error", "error": "промпт изменён после рендера"}
    if (folder / f"{STAGE}.answer.md").exists():
        return {"state": "answered"}
    return {"state": "pending", "pending_stage": STAGE}


def run_items(run_dir: Path) -> list[Path]:
    return sorted(p for p in run_dir.iterdir() if (p / "status.json").exists())


def cmd_status(args) -> int:
    run_dir = args.out / args.run
    states = {folder.name: item_state(folder) for folder in run_items(run_dir)}
    LB.print_status(run_dir, states)
    return 0


# ── score ───────────────────────────────────────────────────────────────


def read_answer(path: Path) -> str:
    return path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")


def gate_row(gates: dict) -> dict:
    def kinds(rows: list[dict], key: str) -> dict[str, int]:
        counts: dict[str, int] = {}
        for row in rows:
            counts[row[key]] = counts.get(row[key], 0) + 1
        return counts

    errors = [row for row in gates["mechanics"] if row["severity"] == "error"]
    return {
        "submit_errors": len(gates["submit"]),
        "submit": gates["submit"],
        "factual": len(gates["factual"]),
        "factual_kinds": kinds(gates["factual"], "kind"),
        "factual_items": gates["factual"],
        "mechanics_errors": len(errors),
        "mechanics_kinds": kinds(errors, "id"),
        "mechanics_warnings": len(gates["mechanics"]) - len(errors),
        "text_gate": len(gates["text_gate"]),
        "text_gate_kinds": kinds(gates["text_gate"], "kind"),
        "entity_hints": gates["entity_hints"],
        "budget": gates["budget"],
    }


def cmd_score(args) -> int:
    run_dir = args.out / args.run
    meta = LB.read_json(run_dir / "run.json")
    reference = args.reference_worktree.resolve()
    ready = []
    for folder in run_items(run_dir):
        state = item_state(folder)
        if state["state"] != "answered":
            print(f"{folder.name}: пропущен ({state['state']})")
            continue
        answer = folder / f"{STAGE}.answer.md"
        ready.append((folder, read_answer(answer), answer.stat().st_mtime))
    if not ready:
        print("нет ответов для оценки")
        return 1
    clones = [str((args.out / INPUTS / f.name / "run").resolve()) for f, _, _ in ready]
    originals = [
        (args.out / INPUTS / f.name / "original-draft.md").read_text(encoding="utf-8")
        for f, _, _ in ready
    ]
    texts = [text for _, text, _ in ready]
    measured = LB.run_worker(
        reference, args.python, "measure", [{"text": t} for t in texts + originals]
    )
    gates = LB.run_worker(
        reference,
        args.python,
        "draft_gates",
        [{"run": r, "text": t} for r, t in zip(clones * 2, texts + originals, strict=True)],
    )
    reference_info = LB.commit_info(reference)
    count = len(ready)
    rows = []
    for index, (folder, text, mtime) in enumerate(ready):
        row = {
            "id": folder.name,
            "run": args.run,
            "model": meta["model"],
            "system_commit": meta["commit"],
            "reference_commit": reference_info["commit"],
            "prompt_sha256": LB.read_json(folder / "status.json")["prompt_sha256"],
            "answer_sha256": LB.sha256(text.encode("utf-8")),
            "answer_mtime": mtime,
            "metrics": LB.metric_row(measured[index]),
            "gates": gate_row(gates[index]),
            "original_metrics": LB.metric_row(measured[count + index]),
            "original_gates": gate_row(gates[count + index]),
        }
        LB.write_json(folder / "score.json", row)
        rows.append(row)
    LB.write_json(run_dir / "scores.json", {"scored_at": LB.now(), "run": meta, "rows": rows})
    table = render_rows(rows)
    (run_dir / "scores.md").write_text(table, encoding="utf-8")
    print(table)
    return 0


GATE_COLUMNS = (
    ("factual", "факт."),
    ("mechanics_errors", "механика"),
    ("submit_errors", "submit"),
    ("text_gate", "гейты"),
    ("entity_hints", "подсказки"),
)


def row_cells(label: str, metrics: dict, gates: dict) -> list[str]:
    cells = [label, *[LB.fmt(metrics[key]) for key, _ in LB.COLUMNS]]
    return cells + [LB.fmt(gates[key]) for key, _ in GATE_COLUMNS]


def table_head() -> list[str]:
    head = ["", *[label for _, label in LB.COLUMNS], *[label for _, label in GATE_COLUMNS]]
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]


def render_rows(rows: list[dict]) -> str:
    lines = table_head()
    for row in rows:
        lines.append("| " + " | ".join(row_cells(row["id"], row["metrics"], row["gates"])) + " |")
    return "\n".join(lines) + "\n"


# ── compare ─────────────────────────────────────────────────────────────


def task_diff(out: Path, runs: list[str], item_id: str) -> list[str]:
    """Ключи верхнего уровня задания, значения которых различаются между run."""
    tasks = [LB.read_json(out / run / item_id / f"{STAGE}.task.json") for run in runs]
    keys = sorted(set().union(*tasks))
    return [key for key in keys if len({json.dumps(t.get(key), sort_keys=True) for t in tasks}) > 1]


def acceptance(rows: dict[str, dict], ids: list[str], first: str, last: str) -> dict:
    """Приёмка T4.1: concrete_share растёт на каждом входе, report_leak = 0,
    нарушения фактов (жёсткие проверки validate_factual) в сумме не растут."""
    grows = {
        i: (rows[last][i]["metrics"]["concrete_share"] or 0)
        > (rows[first][i]["metrics"]["concrete_share"] or 0)
        for i in ids
    }
    leaks = {i: rows[last][i]["metrics"]["report_leak"] for i in ids}
    factual = {run: sum(rows[run][i]["gates"]["factual"] for i in ids) for run in (first, last)}
    mechanics = {
        run: sum(rows[run][i]["gates"]["mechanics_errors"] for i in ids) for run in (first, last)
    }
    return {
        "concrete_share_grows": grows,
        "report_leak_after": leaks,
        "factual": factual,
        "mechanics_errors": mechanics,
        "passed": all(grows.values())
        and not any(leaks.values())
        and factual[last] <= factual[first],
    }


def cmd_compare(args) -> int:
    rows = {run: LB.load_rows(args.out, run) for run in args.runs}
    ids = sorted(set.intersection(*(set(r) for r in rows.values())))
    if not ids:
        raise ValueError("нет входов, оценённых во всех run")
    references = {rows[run][i]["reference_commit"] for run in args.runs for i in ids}
    if len(references) != 1:
        raise ValueError(f"run оценены разным эталонным кодом: {sorted(references)}")
    first, last = args.runs[0], args.runs[-1]
    verdict = acceptance(rows, ids, first, last)
    keys = [key for key, _ in LB.COLUMNS]
    gate_keys = [key for key, _ in GATE_COLUMNS]
    lines = ["# Черновик нативного запуска (T4.1): сравнение", ""]
    lines += [f"Входы во всех run: {len(ids)}. Эталон оценки: {references.pop()[:12]}.", ""]
    lines += ["## Сводка (метрики — среднее, проверки — сумма)", "", *table_head()]
    base = [rows[first][i] for i in ids]
    lines.append(
        "| "
        + " | ".join(
            [
                "черновик запуска",
                *[LB.fmt(LB.mean([r["original_metrics"][k] for r in base])) for k in keys],
                *[str(sum(r["original_gates"][k] for r in base)) for k in gate_keys],
            ]
        )
        + " |"
    )
    for run in args.runs:
        picked = [rows[run][i] for i in ids]
        cells = [
            f"{run} ({picked[0]['system_commit'][:7]})",
            *[LB.fmt(LB.mean([r["metrics"][k] for r in picked])) for k in keys],
            *[str(sum(r["gates"][k] for r in picked)) for k in gate_keys],
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", f"## Приёмка T4.1 ({first} → {last})", ""]
    for item_id in ids:
        lines.append(
            f"- {item_id}: concrete_share "
            f"{LB.fmt(rows[first][item_id]['metrics']['concrete_share'])} → "
            f"{LB.fmt(rows[last][item_id]['metrics']['concrete_share'])} "
            f"({'растёт' if verdict['concrete_share_grows'][item_id] else 'НЕ растёт'}); "
            f"report_leak после = {verdict['report_leak_after'][item_id]}"
        )
    lines.append(
        f"- нарушения фактов (сумма): {verdict['factual'][first]} → {verdict['factual'][last]}; "
        f"ошибки механики БГ: {verdict['mechanics_errors'][first]} → "
        f"{verdict['mechanics_errors'][last]}"
    )
    lines += [f"- итог: {'ПРИНЯТО' if verdict['passed'] else 'НЕ ПРИНЯТО'}", ""]
    summary = len(lines)
    lines += ["## По входам", ""]
    for item_id in ids:
        lines += [f"### {item_id}", "", *table_head()]
        first_row = rows[first][item_id]
        lines.append(
            "| "
            + " | ".join(
                row_cells(
                    "черновик запуска", first_row["original_metrics"], first_row["original_gates"]
                )
            )
            + " |"
        )
        for run in args.runs:
            row = rows[run][item_id]
            lines.append("| " + " | ".join(row_cells(run, row["metrics"], row["gates"])) + " |")
        lines.append("")
        for run in args.runs:
            gates = rows[run][item_id]["gates"]
            found = ", ".join(f"{k}×{v}" for k, v in sorted(gates["factual_kinds"].items()))
            mech = ", ".join(f"{k}×{v}" for k, v in sorted(gates["mechanics_kinds"].items()))
            lines.append(f"- {run}: факт. {found or '—'}; механика {mech or '—'}")
        lines.append(
            f"- различия задания: {', '.join(task_diff(args.out, args.runs, item_id)) or '—'}"
        )
        lines.append("")
    name = "compare-" + "-vs-".join(args.runs)
    (args.out / f"{name}.md").write_text("\n".join(lines), encoding="utf-8")
    LB.write_json(args.out / f"{name}.json", {"created_at": LB.now(), "ids": ids, **verdict})
    print("\n".join(lines[:summary]))
    print(f"\nполная таблица: {args.out / (name + '.md')}")
    return 0


# ── CLI ─────────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--out", type=Path, default=LB.DEFAULT_OUT, help="каталог результатов (игнорируемый build/)"
    )
    ap.add_argument("--python", default=os.environ.get("LIVE_BASELINE_PYTHON", sys.executable))
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("prepare", help="копии запусков на стадии draft из draft_manifest.json")
    p.add_argument("--manifest", type=Path, default=MANIFEST)
    p.add_argument("--root", action="append", default=[], help="name=path, переопределяет roots")

    p = sub.add_parser("render", help="задание draft кодом worktree → промпт агента")
    p.add_argument("--run", required=True)
    p.add_argument("--system-worktree", type=Path, required=True)
    p.add_argument("--model", required=True, help="модель агента, который ответит на промпты")
    p.add_argument("--items", help="через запятую; по умолчанию все")

    p = sub.add_parser("status", help="состояние входов run")
    p.add_argument("--run", required=True)

    p = sub.add_parser("score", help="метрики T0.3 и проверки черновика эталонным кодом")
    p.add_argument("--run", required=True)
    p.add_argument("--reference-worktree", type=Path, default=LB.REPO)

    p = sub.add_parser("compare", help="сводка и приёмка T4.1 (первый run → последний)")
    p.add_argument("--runs", nargs="+", required=True)

    args = ap.parse_args(argv)
    if args.command == "prepare":
        args.roots = LB.parse_roots(args.root)
    handlers = {
        "prepare": cmd_prepare,
        "render": cmd_render,
        "status": cmd_status,
        "score": cmd_score,
        "compare": cmd_compare,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
