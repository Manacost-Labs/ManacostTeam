"""Тесты замера T4.1: копия нативного запуска, задание draft, проверки черновика, приёмка."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tests"))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


DM = _load("draft_measure")
WORKER = _load("score_worker")

from test_voice_packet_and_contracts import INSIGHTS, voice_run  # noqa: E402

from editorteam.publication_run import STATS_INSIGHTS, next_task  # noqa: E402

LEAKY = (
    "# Тир-лист\n\nБерите стек на 937-м ходу, если API отдаёт TOP_50_PERCENT. "
    "Методика: уверенность высокая. Это племя сильно.\n\nСм. https://example.net/x\n"
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _manifest(tmp_path: Path) -> tuple[Path, Path]:
    run = voice_run(tmp_path)
    (run / "original.md").write_bytes("Исходный черновик\r\nзапуска.".encode())
    (run / STATS_INSIGHTS).write_text(json.dumps(INSIGHTS, ensure_ascii=False), encoding="utf-8")
    state = json.loads((run / "state.json").read_text(encoding="utf-8"))

    def ref(receipt: dict) -> dict:
        return {"path": receipt["path"], "sha256": receipt["sha256"]}

    manifest = {
        "schema": 1,
        "roots": {"r": str(tmp_path)},
        "items": [
            {
                "id": "item-1",
                "run": {"root": "r", "path": run.name},
                "sources": ref(state["artifacts"]["sources"]),
                "research": ref(state["artifacts"]["research"]),
                "context": ref(state["author_context_history"][-1]),
                "stats_insights": {"path": STATS_INSIGHTS, "sha256": _sha(run / STATS_INSIGHTS)},
                "original_draft": {"path": "original.md", "sha256": _sha(run / "original.md")},
            }
        ],
    }
    path = tmp_path / "draft_manifest.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return run, path


def _prepare(tmp_path: Path) -> tuple[Path, Path]:
    run, manifest = _manifest(tmp_path)
    out = tmp_path / "out"
    assert DM.main(["--out", str(out), "prepare", "--manifest", str(manifest)]) == 0
    return run, out


def test_clone_gives_the_same_draft_task_and_leaves_the_run_untouched(tmp_path):
    run, manifest = _manifest(tmp_path)
    state_before = (run / "state.json").read_bytes()
    out = tmp_path / "out"
    assert DM.main(["--out", str(out), "prepare", "--manifest", str(manifest)]) == 0
    clone = out / DM.INPUTS / "item-1" / "run"
    original, copied = next_task(run), next_task(clone)
    assert copied["stage"] == "draft"
    assert copied["voice_packet"]["stats_insights"] == INSIGHTS
    assert set(copied.pop("inputs")) == set(original.pop("inputs")) == {"sources", "research"}
    assert copied == original
    assert (run / "state.json").read_bytes() == state_before
    draft = (out / DM.INPUTS / "item-1" / "original-draft.md").read_bytes()
    assert draft == "Исходный черновик\nзапуска.".encode()
    assert (out / DM.INPUTS / "inputs.lock.json").exists()


def test_prepare_rejects_changed_artifact(tmp_path):
    run, manifest = _manifest(tmp_path)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["items"][0]["research"]["sha256"] = "0" * 64
    manifest.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="research"):
        DM.main(["--out", str(tmp_path / "out"), "prepare", "--manifest", str(manifest)])


def test_committed_draft_manifest_pins_three_runs_without_texts():
    manifest = DM.load_manifest()
    items = manifest["items"]
    assert len(items) == 3
    baseline = {
        item["id"] for item in json.loads((HERE / "manifest.json").read_text("utf-8"))["items"]
    }
    assert sum(1 for item in items if item.get("t0_1_id") in baseline) >= 2
    for item in items:
        for value in json.dumps(item, ensure_ascii=False).split('"'):
            assert len(value) < 300, "в manifest не должно быть текста материала"


def test_prompt_keeps_task_json_and_constant_wrapper():
    rendered = {"task": {"stage": "draft", "instructions": "Пиши."}, "thesis_card": "Тезис: x"}
    prompt = DM.render_prompt("draft-before", "item-1", "a" * 40, rendered)
    assert prompt.startswith(
        "<!-- live-baseline draft run=draft-before id=item-1 commit=aaaaaaaaaaaa -->"
    )
    system, user = prompt.split("<<<SYSTEM>>>\n", 1)[1].split("<<<USER>>>\n")
    assert system == DM.SYSTEM
    body = user.split("```json\n", 1)[1].split("\n```", 1)[0]
    assert json.loads(body) == rendered["task"]
    assert "```text\nТезис: x\n```" in user


def test_draft_gates_follow_submit_and_factual_hard_checks(tmp_path):
    _, out = _prepare(tmp_path)
    clone = out / DM.INPUTS / "item-1" / "run"
    gates = WORKER._draft_gates({"run": str(clone), "text": LEAKY})
    assert any("forbidden literal 'стек'" in error for error in gates["submit"])
    kinds = {(row["kind"], row["value"]) for row in gates["factual"]}
    assert ("new_number", "937") in kinds
    assert ("unapproved_url", "https://example.net/x") in kinds
    assert any(row["id"] == "bg.forbidden_tribe_word" for row in gates["mechanics"])
    assert any(row["kind"] == "report_leak" for row in gates["text_gate"])
    row = DM.gate_row(gates)
    assert row["submit_errors"] >= 1 and row["mechanics_errors"] >= 1
    assert row["factual_kinds"]["unapproved_url"] == 1


def _row(concrete, leak, factual, mechanics=0):
    return {
        "metrics": {"concrete_share": concrete, "report_leak": leak},
        "gates": {"factual": factual, "mechanics_errors": mechanics},
    }


def test_acceptance_needs_growth_everywhere_no_leaks_and_no_more_factual():
    ids = ["a", "b"]
    rows = {
        "before": {"a": _row(0.5, 1, 2), "b": _row(0.6, 0, 1)},
        "after": {"a": _row(0.7, 0, 1), "b": _row(0.65, 0, 2)},
    }
    verdict = DM.acceptance(rows, ids, "before", "after")
    assert verdict["passed"] and verdict["factual"] == {"before": 3, "after": 3}
    rows["after"]["b"] = _row(0.6, 0, 2)
    assert not DM.acceptance(rows, ids, "before", "after")["concrete_share_grows"]["b"]
    rows["after"]["b"] = _row(0.9, 1, 0)
    assert not DM.acceptance(rows, ids, "before", "after")["passed"]
    rows["after"]["b"] = _row(0.9, 0, 3)
    assert not DM.acceptance(rows, ids, "before", "after")["passed"]


def test_render_score_compare_end_to_end(tmp_path, capsys):
    _, out = _prepare(tmp_path)
    common = ["--out", str(out)]
    for run in ("draft-a", "draft-b"):
        render = ["render", "--run", run, "--system-worktree", str(DM.LB.REPO), "--model", "m"]
        assert DM.main([*common, *render]) == 0
        assert DM.main([*common, *render]) == 0  # повторный рендер того же кода не меняет промпт
    folder = out / "draft-a" / "item-1"
    assert DM.item_state(folder)["state"] == "pending"
    assert json.loads((folder / "01-draft.task.json").read_text("utf-8"))["stage"] == "draft"
    for run, text in (("draft-a", "# Тир-лист\n\nСохраняйте ресурс.\n"), ("draft-b", LEAKY)):
        (out / run / "item-1" / "01-draft.answer.md").write_text(text, encoding="utf-8")
        score = ["score", "--run", run, "--reference-worktree", str(DM.LB.REPO)]
        assert DM.main([*common, *score]) == 0
    assert DM.main([*common, "compare", "--runs", "draft-a", "draft-b"]) == 0
    report = (out / "compare-draft-a-vs-draft-b.md").read_text(encoding="utf-8")
    assert "НЕ ПРИНЯТО" in report and "различия задания: —" in report
    verdict = json.loads((out / "compare-draft-a-vs-draft-b.json").read_text(encoding="utf-8"))
    assert verdict["report_leak_after"]["item-1"] > 0
    prompt = folder / "01-draft.prompt.md"
    prompt.write_text(prompt.read_text(encoding="utf-8") + "x", encoding="utf-8")
    assert DM.item_state(folder)["state"] == "error"


def test_relative_root_in_draft_manifest_resolves_against_manifest_dir(tmp_path, monkeypatch):
    run, manifest = _manifest(tmp_path)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["roots"] = {"r": "."}
    manifest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    loaded = DM.load_manifest(manifest)
    assert DM.LB.resolve(loaded, loaded["items"][0]["run"]) == run.resolve()
    monkeypatch.setenv("LIVE_BASELINE_ROOT_R", str(tmp_path / "elsewhere"))
    assert Path(DM.load_manifest(manifest)["roots"]["r"]) == tmp_path / "elsewhere"
    monkeypatch.delenv("LIVE_BASELINE_ROOT_R")
    assert DM.main(["--out", str(tmp_path / "out"), "prepare", "--manifest", str(manifest)]) == 0
