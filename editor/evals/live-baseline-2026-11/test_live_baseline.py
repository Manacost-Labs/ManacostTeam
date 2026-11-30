"""Тесты harness живого baseline: manifest, выбор текста, группировка, формат слепого набора."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("live_baseline", HERE / "live_baseline.py")
LB = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LB)


def _write(path: Path, value) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    path.write_bytes(value.encode("utf-8"))
    return path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_kind_groups_follow_gateway_form_rule_and_text_gates():
    assert LB.kind_group("latin_in_body") == "text_gate"
    assert LB.kind_group("report_leak") == "text_gate"
    assert LB.kind_group("voice_lost") == "form"
    assert LB.kind_group("structure_missing") == "form"
    assert LB.kind_group("term_replace") == "form"
    assert LB.kind_group("protected_lost") == "factual"
    assert LB.kind_group("FACTUAL_SEMANTIC_DRIFT") == "factual"
    assert LB.kind_group("STALE_EVIDENCE") == "factual"


def test_violation_summary_counts_groups_and_kinds():
    verdict = {
        "accepted": False,
        "violations": [{"kind": "protected_lost"}, {"kind": "voice_lost"}, {"kind": "report_leak"}],
        "warnings": [{"kind": "concrete_share_low"}],
    }
    summary = LB.violation_summary(verdict)
    assert (summary["factual"], summary["form"], summary["text_gate"]) == (1, 1, 1)
    assert summary["kinds"] == {"protected_lost": 1, "voice_lost": 1, "report_leak": 1}
    assert summary["warnings"] == 1
    assert LB.violation_summary(None)["accepted"] is None


def test_published_text_prefers_validate_autofix():
    exchange = {
        "request": {"before": "исходник", "after": "Берите Tasty Lobster."},
        "response": {"text_autofix": {"text": "Берите Вкусного лобстера.", "replacements": [1]}},
    }
    assert LB.published_text(exchange) == ("Берите Вкусного лобстера.", "text_autofix")
    exchange["response"] = {"accepted": True}
    assert LB.published_text(exchange) == ("Берите Tasty Lobster.", "candidate")


def test_last_validate_skips_outline_validation(tmp_path):
    gateway = [
        "gateway/01-rules.json",
        "gateway/02-outline-validate.json",
        "gateway/03-validate.json",
    ]
    _write(tmp_path / gateway[0], {"path": "/rules", "request": {}})
    _write(tmp_path / gateway[1], {"path": "/outline/validate", "request": {"outline": {}}})
    _write(tmp_path / gateway[2], {"path": "/validate", "request": {"before": "a", "after": "b"}})
    found = LB.last_validate(tmp_path, {"gateway": gateway})
    assert found["path"] == "/validate"
    assert LB.last_validate(tmp_path, {"gateway": gateway[:2]}) is None


def _manifest(tmp_path: Path, claims_sha: str | None = None) -> dict:
    source = _write(tmp_path / "src" / "draft.md", "Черновик\r\nтекст")
    handoff = _write(
        tmp_path / "src" / "handoff.json", {"claims": [{"claim_id": "c1", "meaning": "m"}]}
    )
    return {
        "schema": 1,
        "roots": {"r": str(tmp_path / "src")},
        "defaults": {"mode": "переплавка"},
        "items": [
            {
                "id": "item-1",
                "profile": "constructed-guide",
                "current_patch": "37.0",
                "source": {"root": "r", "path": "draft.md", "sha256": _sha(source)},
                "claims": {
                    "root": "r",
                    "path": "handoff.json",
                    "sha256": claims_sha or _sha(handoff),
                },
            }
        ],
    }


def test_build_request_reads_claims_and_checks_sha(tmp_path):
    manifest = _manifest(tmp_path)
    item = manifest["items"][0]
    request = LB.build_request(manifest, item, "текст")
    assert request["mode"] == "переплавка"
    assert request["editorial_mode"] == "GUIDE"
    assert request["current_patch"] == "37.0"
    assert request["claims"] == [{"claim_id": "c1", "meaning": "m"}]
    broken = _manifest(tmp_path, claims_sha="0" * 64)
    with pytest.raises(ValueError, match="sha256"):
        LB.build_request(broken, broken["items"][0], "текст")


def test_prepare_writes_inputs_with_unix_newlines(tmp_path):
    manifest_path = _write(tmp_path / "manifest.json", _manifest(tmp_path))
    out = tmp_path / "out"
    assert LB.main(["--out", str(out), "prepare", "--manifest", str(manifest_path)]) == 0
    folder = out / LB.INPUTS / "item-1"
    assert (folder / "source.md").read_bytes() == "Черновик\nтекст".encode()
    request = json.loads((folder / "request.json").read_text(encoding="utf-8"))
    assert request["text"] == "Черновик\nтекст"


def test_load_manifest_rejects_duplicate_ids(tmp_path):
    manifest = _manifest(tmp_path)
    manifest["items"].append(dict(manifest["items"][0]))
    path = _write(tmp_path / "dup.json", manifest)
    with pytest.raises(ValueError, match="повторяется"):
        LB.load_manifest(path)


def test_committed_manifest_has_ten_items_without_texts():
    manifest = LB.load_manifest()
    items = manifest["items"]
    assert len(items) == 10
    assert len({item["genre"] for item in items}) >= 8
    for item in items:
        assert item["public"] is False
        assert len(item["source"]["sha256"]) == 64
        for value in json.dumps(item, ensure_ascii=False).split('"'):
            assert len(value) < 300, "в manifest не должно быть текста материала"


def _scored_run(out: Path, run: str, text: str) -> None:
    _write(out / run / "scores.json", {"rows": [{"id": "item-1"}]})
    _write(out / run / "item-1" / "final.md", text)


def test_blind_input_pairs_with_blind_review(tmp_path):
    _write(tmp_path / LB.INPUTS / "item-1" / "source.md", "исходник")
    _scored_run(tmp_path, "before", "текст до")
    _scored_run(tmp_path, "after", "текст после")
    data = LB.blind_input(tmp_path, "before", "after")
    results = data["results"]["results"]
    assert [r["response"]["metadata"]["comparison_variant"] for r in results] == ["before", "after"]
    assert all(r["vars"] == {"id": "item-1", "text": "исходник"} for r in results)
    node = shutil.which("node")
    if node is None:
        pytest.skip("node не найден")
    script = HERE.parent / "blind_review.js"
    source = _write(tmp_path / "input.json", data)
    probe = (
        "const {pairUp}=require(process.argv[1]);"
        "const raw=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));"
        "process.stdout.write(JSON.stringify(pairUp(raw.results.results)));"
    )
    done = subprocess.run(
        [node, "-e", probe, str(script), str(source)], capture_output=True, text=True, check=True
    )
    pairs = json.loads(done.stdout)
    assert pairs == [
        {
            "id": "item-1",
            "source": "исходник",
            "variants": ["before", "after"],
            "outputs": ["текст до", "текст после"],
        }
    ]


def test_render_harness_builds_only_with_tag():
    head = (HERE / "render_harness_test.go").read_text(encoding="utf-8").splitlines()
    assert head[0] == "//go:build livebaseline"
    assert "package editor" in head


# ── корни источников: без личных абсолютных путей в Git ─────────────────


def test_relative_root_resolves_against_manifest_directory(tmp_path):
    manifest = _manifest(tmp_path)
    manifest["roots"] = {"r": "src"}
    path = _write(tmp_path / "manifest.json", manifest)
    loaded = LB.load_manifest(path)
    assert Path(loaded["roots"]["r"]) == (tmp_path / "src").resolve()
    assert LB.build_request(loaded, loaded["items"][0], "текст")["claims"]


def test_env_and_cli_override_manifest_root(tmp_path, monkeypatch):
    manifest = _manifest(tmp_path)
    manifest["roots"] = {"r": "missing"}
    path = _write(tmp_path / "manifest.json", manifest)
    monkeypatch.setenv("LIVE_BASELINE_ROOT_R", str(tmp_path / "src"))
    assert Path(LB.load_manifest(path)["roots"]["r"]) == tmp_path / "src"
    cli = LB.load_manifest(path, {"r": str(tmp_path / "cli")})
    assert Path(cli["roots"]["r"]) == tmp_path / "cli"


def test_old_absolute_root_format_still_reads(tmp_path):
    # прогоны в других worktree используют прежний формат: абсолютный путь
    manifest = _manifest(tmp_path)
    assert Path(manifest["roots"]["r"]).is_absolute()
    path = _write(tmp_path / "manifest.json", manifest)
    loaded = LB.load_manifest(path)
    assert Path(loaded["roots"]["r"]) == tmp_path / "src"
    assert LB.build_request(loaded, loaded["items"][0], "текст")["claims"]


def test_committed_harness_files_have_no_personal_paths():
    for name in ("manifest.json", "draft_manifest.json"):
        roots = json.loads((HERE / name).read_text(encoding="utf-8"))["roots"]
        for root, value in roots.items():
            assert not Path(value).is_absolute(), (name, root)
            assert not Path(value).drive, (name, root)
    personal = "/".join(("", "Users", ""))  # домашний каталог Windows/macOS
    for path in HERE.iterdir():
        if path.suffix in {".md", ".json", ".py", ".go"}:
            text = path.read_text(encoding="utf-8").replace(chr(92), "/")
            assert personal not in text, path.name
