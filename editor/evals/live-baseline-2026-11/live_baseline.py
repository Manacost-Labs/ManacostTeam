#!/usr/bin/env python3
"""Живой baseline качества текстов (T0.1): файловый протокол вместо API.

Этап — переплавка шлюза EditorTeam (Go, Service.Edit, глубина «переплавка»):
план (JSON) → проза. Промпты рендерит настоящий код измеряемого worktree:
render_harness_test.go подключается к пакету internal/editor через
`go test -overlay`, анализатор — Python-сайдкар того же worktree. Вызовы
модели выполняют агенты по RUNNER.md: читают NN-<этап>.prompt.md и пишут
NN-<этап>.answer.md рядом.

  python live_baseline.py prepare
  python live_baseline.py render --run before --system-worktree <before> --model "<модель>"
  python live_baseline.py status --run before
  python live_baseline.py score  --run before
  python live_baseline.py compare --runs before after
  python live_baseline.py blind  --a before --b after

Тексты, промпты и ответы лежат в игнорируемом build/live-baseline-2026-11/.
Только stdlib; код EditorTeam запускается отдельными процессами.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
MANIFEST = HERE / "manifest.json"
HARNESS = HERE / "render_harness_test.go"
WORKER = HERE / "score_worker.py"
DEFAULT_OUT = REPO / "build" / "live-baseline-2026-11"
OVERLAY_TARGET = Path("editor", "go", "internal", "editor", "zz_livebaseline_render_test.go")
INPUTS = "_inputs"

# Виды нарушений затвора. Форма и голос — по правилу formViolation шлюза
# (rewrite.go); гейты текста T2.1/T2.2 — отдельной группой; всё прочее —
# фактическое (отрицания, числа, патч, контракт и покрытие утверждений).
FORM_PREFIXES = ("voice_", "rhythm_", "markers_", "structure_", "form_", "elegance_", "lexicon_")
FORM_KINDS = frozenset(
    {
        "term_replace",
        "text_below_min_words",
        "matchups_incomplete",
        "opening_missing",
        "text_shrunk",
    }
)
TEXT_GATE_KINDS = frozenset({"latin_in_body", "report_leak", "concrete_share_low", "latin_autofix"})


def kind_group(kind: str) -> str:
    if kind in TEXT_GATE_KINDS:
        return "text_gate"
    if kind in FORM_KINDS or kind.startswith(FORM_PREFIXES):
        return "form"
    return "factual"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def now() -> str:
    return dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def words(text: str) -> int:
    return len(text.split())


def git(worktree: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(worktree), *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def commit_info(worktree: Path) -> dict:
    dirty = [
        line
        for line in git(worktree, "status", "--porcelain").splitlines()
        if not line[3:].startswith("build/")
    ]
    return {"commit": git(worktree, "rev-parse", "HEAD"), "dirty_paths": dirty}


# ── manifest и входы ────────────────────────────────────────────────────


def resolve_roots(declared: dict, base: Path, overrides: dict[str, str] | None = None) -> dict:
    """Корни источников: --root name=path, затем LIVE_BASELINE_ROOT_<NAME>, затем manifest.

    В manifest корень — путь относительно каталога manifest («../../..» — корень
    репозитория); прежний формат с абсолютным путём читается как раньше.
    """
    roots = {}
    for name, value in declared.items():
        env = os.environ.get(f"LIVE_BASELINE_ROOT_{name.upper().replace('-', '_')}")
        path = Path(env or value).expanduser()
        roots[name] = str(path if path.is_absolute() else (base / path).resolve())
    return {**roots, **(overrides or {})}


def load_manifest(path: Path = MANIFEST, roots: dict[str, str] | None = None) -> dict:
    manifest = read_json(path)
    if manifest.get("schema") != 1 or not isinstance(manifest.get("items"), list):
        raise ValueError("manifest: нужен schema=1 и список items")
    manifest["roots"] = resolve_roots(manifest.get("roots", {}), Path(path).parent, roots)
    seen = set()
    for item in manifest["items"]:
        item_id = item.get("id")
        if not item_id or item_id in seen or not item_id.replace("-", "").isalnum():
            raise ValueError(f"manifest: id {item_id!r} пустой, повторяется или недопустим")
        seen.add(item_id)
        if not item.get("source", {}).get("sha256"):
            raise ValueError(f"manifest: {item_id}: нет source.sha256")
    return manifest


def resolve(manifest: dict, ref: dict) -> Path:
    root = manifest["roots"].get(ref["root"])
    if root is None:
        raise ValueError(f"manifest: неизвестный root {ref['root']!r}; задайте --root name=path")
    return Path(root) / ref["path"]


def checked_bytes(manifest: dict, ref: dict) -> bytes:
    path = resolve(manifest, ref)
    data = path.read_bytes()
    if sha256(data) != ref["sha256"]:
        raise ValueError(f"sha256 не совпадает с manifest: {path}")
    return data


def pointer(value, path: str):
    for part in [p for p in path.split("/") if p]:
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def build_request(manifest: dict, item: dict, text: str) -> dict:
    defaults = manifest.get("defaults", {})
    request = {
        "text": text,
        "game": item.get("game", defaults.get("game", "hearthstone")),
        "profile": item["profile"],
        "mode": item.get("mode", defaults.get("mode", "переплавка")),
        "editorial_mode": item.get("editorial_mode", defaults.get("editorial_mode", "GUIDE")),
    }
    if item.get("current_patch"):
        request["current_patch"] = item["current_patch"]
    if item.get("claims"):
        handoff = json.loads(checked_bytes(manifest, item["claims"]).decode("utf-8"))
        claims = pointer(handoff, item["claims"].get("pointer", "claims"))
        if not isinstance(claims, list) or not all(isinstance(c, dict) for c in claims):
            raise ValueError(f"{item['id']}: claims по pointer — не список объектов")
        request["claims"] = claims
    return request


def cmd_prepare(args) -> int:
    manifest = load_manifest(args.manifest, args.roots)
    target = args.out / INPUTS
    lock = {"created_at": now(), "manifest_sha256": sha256(args.manifest.read_bytes()), "items": []}
    for item in manifest["items"]:
        data = checked_bytes(manifest, item["source"])
        text = data.decode("utf-8-sig").replace("\r\n", "\n")
        request = build_request(manifest, item, text)
        folder = target / item["id"]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "source.md").write_text(text, encoding="utf-8", newline="\n")
        write_json(folder / "request.json", request)
        lock["items"].append(
            {
                "id": item["id"],
                "genre": item.get("genre"),
                "profile": request["profile"],
                "words": words(text),
                "claims": len(request.get("claims", [])),
                "request_sha256": sha256((folder / "request.json").read_bytes()),
            }
        )
        print(f"{item['id']}: {words(text)} слов, claims={len(request.get('claims', []))}")
    write_json(target / "inputs.lock.json", lock)
    return 0


# ── render ──────────────────────────────────────────────────────────────


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def worker_env(worktree: Path) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(worktree / "editor" / "src")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    # измеряемый worktree (в том числе detached «до») не получает __pycache__
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


@contextlib.contextmanager
def analyzer(worktree: Path, python: str, log: Path):
    port = free_port()
    with log.open("ab") as sink:
        proc = subprocess.Popen(
            [python, "-m", "editorteam.server", "--port", str(port)],
            cwd=worktree / "editor",
            env=worker_env(worktree),
            stdout=sink,
            stderr=sink,
        )
        url = f"http://127.0.0.1:{port}"
        try:
            deadline = time.monotonic() + 180
            while True:
                if proc.poll() is not None:
                    raise RuntimeError(
                        f"анализатор завершился с кодом {proc.returncode}; см. {log}"
                    )
                try:
                    with urllib.request.urlopen(url + "/health", timeout=5) as resp:
                        if resp.status == 200:
                            break
                except OSError:
                    pass
                if time.monotonic() > deadline:
                    raise RuntimeError("анализатор не ответил на /health за 180 с")
                time.sleep(1)
            yield url
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()


def find_go(explicit: str | None) -> str:
    go = explicit or os.environ.get("LIVE_BASELINE_GO") or shutil.which("go")
    if not go:
        raise RuntimeError("go не найден: укажите --go или LIVE_BASELINE_GO")
    return go


def cmd_render(args) -> int:
    worktree = args.system_worktree.resolve()
    if not (worktree / "editor" / "go" / "go.mod").exists():
        raise ValueError(f"{worktree} не похож на checkout ManacostTeam (нет editor/go/go.mod)")
    inputs = args.out / INPUTS
    if not (inputs / "inputs.lock.json").exists():
        raise ValueError("сначала выполните prepare")
    run_dir = args.out / args.run
    run_dir.mkdir(parents=True, exist_ok=True)
    info = commit_info(worktree)
    meta_path = run_dir / "run.json"
    meta = read_json(meta_path) if meta_path.exists() else None
    if meta is None:
        meta = {
            "schema": 1,
            "run": args.run,
            "stage": "gateway переплавка: outline → rewrite (Service.Edit)",
            "system_worktree": str(worktree),
            "commit": info["commit"],
            "model": args.model,
            "max_attempts": args.max_attempts,
            "created_at": now(),
            "renders": [],
        }
    else:
        for key, value in (
            ("system_worktree", str(worktree)),
            ("commit", info["commit"]),
            ("model", args.model),
            ("max_attempts", args.max_attempts),
        ):
            if meta[key] != value:
                raise ValueError(f"run {args.run}: {key} был {meta[key]!r}, сейчас {value!r}")
    ids = sorted(p.name for p in inputs.iterdir() if (p / "request.json").exists())
    if args.items:
        wanted = set(args.items.split(","))
        ids = [i for i in ids if i in wanted]
    for item_id in ids:
        folder = run_dir / item_id
        folder.mkdir(exist_ok=True)
        source = (inputs / item_id / "request.json").read_bytes()
        target = folder / "request.json"
        if target.exists() and target.read_bytes() != source:
            raise ValueError(
                f"{item_id}: request.json в run отличается от _inputs; начните новый run"
            )
        target.write_bytes(source)
    overlay = run_dir / ".overlay.json"
    write_json(overlay, {"Replace": {str(worktree / OVERLAY_TARGET): str(HARNESS)}})
    env = dict(os.environ)
    env.update(
        {
            "LIVE_BASELINE_RUN_DIR": str(run_dir.resolve()),
            "LIVE_BASELINE_MODEL": args.model,
            "LIVE_BASELINE_ITEMS": ",".join(ids),
            "LIVE_BASELINE_MAX_ATTEMPTS": str(args.max_attempts),
        }
    )
    go = find_go(args.go)
    started = now()
    with analyzer(worktree, args.python, run_dir / "analyzer.log") as url:
        env["LIVE_BASELINE_ANALYZER_URL"] = url
        done = subprocess.run(
            [
                go,
                "test",
                "-overlay",
                str(overlay),
                "-tags",
                "livebaseline",
                "-run",
                "^TestLiveBaselineRender$",
                "-count=1",
                "-timeout",
                "180m",
                "-v",
                "./internal/editor/",
            ],
            cwd=worktree / "editor" / "go",
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    (run_dir / "render.log").write_text(done.stdout + done.stderr, encoding="utf-8")
    states = {}
    for item_id in ids:
        status_path = run_dir / item_id / "status.json"
        states[item_id] = read_json(status_path) if status_path.exists() else {"state": "missing"}
    meta["renders"].append(
        {
            "started_at": started,
            "finished_at": now(),
            "commit": info["commit"],
            "dirty_paths": info["dirty_paths"],
            "go_exit": done.returncode,
            "items": {i: s.get("pending_stage") or s.get("state") for i, s in states.items()},
        }
    )
    write_json(meta_path, meta)
    print_status(run_dir, states)
    if done.returncode != 0:
        print(f"go test завершился с кодом {done.returncode}; см. {run_dir / 'render.log'}")
        return 1
    return 0


def print_status(run_dir: Path, states: dict) -> None:
    for item_id, status in states.items():
        state = status.get("state")
        line = f"{item_id}: {state}"
        if state == "pending":
            line += f" → {run_dir / item_id / (status['pending_stage'] + '.prompt.md')}"
        if status.get("error"):
            line += f" ({status['error']})"
        print(line)


def cmd_status(args) -> int:
    run_dir = args.out / args.run
    states = {
        p.name: read_json(p / "status.json")
        for p in sorted(run_dir.iterdir())
        if (p / "status.json").exists()
    }
    print_status(run_dir, states)
    return 0


# ── score ───────────────────────────────────────────────────────────────


def run_worker(worktree: Path, python: str, op: str, items: list[dict]) -> list:
    if not items:
        return []
    payload = json.dumps({"op": op, "items": items}, ensure_ascii=False).encode("utf-8")
    done = subprocess.run(
        [python, str(WORKER)],
        cwd=worktree / "editor",
        env=worker_env(worktree),
        input=payload,
        capture_output=True,
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError(f"{op} в {worktree}: {done.stderr.decode('utf-8', 'replace')[-2000:]}")
    return json.loads(done.stdout.decode("utf-8"))


def last_validate(folder: Path, status: dict) -> dict | None:
    """Последняя проверка затвором текста модели (по записи шлюза)."""
    exchanges = [
        read_json(folder / name)
        for name in status.get("gateway", [])
        if name.endswith("-validate.json") and not name.endswith("outline-validate.json")
    ]
    exchanges = [e for e in exchanges if isinstance(e.get("request"), dict)]
    return exchanges[-1] if exchanges else None


def published_text(exchange: dict) -> tuple[str, str]:
    """Текст, который выдаёт пайплайн после затвора: автозамена или кандидат."""
    response = exchange.get("response") if isinstance(exchange.get("response"), dict) else {}
    autofix = response.get("text_autofix")
    if isinstance(autofix, dict) and isinstance(autofix.get("text"), str):
        return autofix["text"], "text_autofix"
    return exchange["request"]["after"], "candidate"


def violation_summary(verdict: dict | None) -> dict:
    if not isinstance(verdict, dict):
        return {"accepted": None, "factual": None, "form": None, "text_gate": None, "kinds": {}}
    summary = {"accepted": verdict.get("accepted"), "factual": 0, "form": 0, "text_gate": 0}
    kinds: dict[str, int] = {}
    for violation in verdict.get("violations") or []:
        kind = str(violation.get("kind", "unknown"))
        summary[kind_group(kind)] += 1
        kinds[kind] = kinds.get(kind, 0) + 1
    summary["kinds"] = kinds
    summary["warnings"] = len(verdict.get("warnings") or [])
    return summary


def metric_row(metrics: dict) -> dict:
    concrete = metrics["concrete_share"]
    return {
        "words": metrics["hedge_density"]["words"],
        "latin_tokens": metrics["latin_tokens"]["count"],
        "latin_top": metrics["latin_tokens"]["top"][:10],
        "en_card_names": len(metrics["en_card_names"]),
        "concrete_share": concrete["share"],
        "hedge_per_1000": metrics["hedge_density"]["per_1000"],
        "report_leak": len(metrics["report_leak"]),
    }


def cmd_score(args) -> int:
    run_dir = args.out / args.run
    meta = read_json(run_dir / "run.json")
    system = Path(meta["system_worktree"])
    reference = args.reference_worktree.resolve()
    ready = []
    for folder in sorted(p for p in run_dir.iterdir() if (p / "status.json").exists()):
        status = read_json(folder / "status.json")
        if status.get("state") != "complete":
            print(f"{folder.name}: пропущен ({status.get('state')})")
            continue
        exchange = last_validate(folder, status)
        if exchange is None:
            print(f"{folder.name}: нет записи /validate — пропущен")
            continue
        text, origin = published_text(exchange)
        ready.append((folder, status, exchange, text, origin))
    typo = (
        [{"text": t, "status": "skipped"} for *_, t, _ in ready]
        if args.no_typography
        else run_worker(system, args.python, "typography", [{"text": t} for *_, t, _ in ready])
    )
    finals = [row["text"] for row in typo]
    sources = [e["request"]["before"] for _, _, e, _, _ in ready]
    measured = run_worker(
        reference, args.python, "measure", [{"text": t} for t in finals + sources]
    )
    ref_verdicts = run_worker(
        reference,
        args.python,
        "validate",
        [
            {"before": e["request"]["before"], "after": final, "request": e["request"]}
            for (_, _, e, _, _), final in zip(ready, finals, strict=True)
        ],
    )
    reference_info = commit_info(reference)
    rows = []
    for index, (folder, status, exchange, _, origin) in enumerate(ready):
        final = finals[index]
        (folder / "final.md").write_text(final, encoding="utf-8", newline="\n")
        row = {
            "id": folder.name,
            "run": args.run,
            "model": meta["model"],
            "system_commit": meta["commit"],
            "reference_commit": reference_info["commit"],
            "calls": len(status["calls"]),
            "stages": [c["stage"] for c in status["calls"]],
            "answers_at": [c.get("answer_mtime") for c in status["calls"]],
            "published_from": origin,
            "typography": typo[index]["status"],
            "final_sha256": sha256(final.encode("utf-8")),
            "metrics": metric_row(measured[index]),
            "source_metrics": metric_row(measured[len(ready) + index]),
            "own_gate": violation_summary(exchange.get("response")),
            "reference_gate": violation_summary(ref_verdicts[index]),
        }
        write_json(folder / "score.json", row)
        rows.append(row)
    write_json(run_dir / "scores.json", {"scored_at": now(), "run": meta, "rows": rows})
    (run_dir / "scores.md").write_text(render_rows(rows), encoding="utf-8")
    print(render_rows(rows))
    return 0


COLUMNS = (
    ("words", "слов"),
    ("latin_tokens", "латиница"),
    ("en_card_names", "англ. карты"),
    ("concrete_share", "конкретность"),
    ("hedge_per_1000", "оговорки/1000"),
    ("report_leak", "служебное"),
)


def fmt(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.3f}".rstrip("0").rstrip(".")
    return str(value)


def render_rows(rows: list[dict]) -> str:
    head = ["id", "вызовов", *[label for _, label in COLUMNS]]
    head += ["затвор: принят", "факт.", "форма", "гейты", "эталон: факт.", "эталон: гейты"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for row in rows:
        cells = [row["id"], str(row["calls"])]
        cells += [fmt(row["metrics"][key]) for key, _ in COLUMNS]
        own, ref = row["own_gate"], row["reference_gate"]
        cells += [
            fmt(own["accepted"]),
            fmt(own["factual"]),
            fmt(own["form"]),
            fmt(own["text_gate"]),
        ]
        cells += [fmt(ref["factual"]), fmt(ref["text_gate"])]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


# ── compare и blind ─────────────────────────────────────────────────────


def load_rows(out: Path, run: str) -> dict[str, dict]:
    data = read_json(out / run / "scores.json")
    return {row["id"]: row for row in data["rows"]}


def mean(values: list) -> float | None:
    values = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return round(sum(values) / len(values), 3) if values else None


def cmd_compare(args) -> int:
    runs = {run: load_rows(args.out, run) for run in args.runs}
    ids = sorted(set.intersection(*(set(rows) for rows in runs.values())))
    if not ids:
        raise ValueError("нет текстов, оценённых во всех run")
    keys = [key for key, _ in COLUMNS]
    lines = ["# Живой baseline: сравнение", "", f"Тексты во всех run: {len(ids)}.", ""]
    lines.append("## Сводка (среднее по текстам; нарушения — сумма)")
    lines.append("")
    head = ["run", "модель", *[label for _, label in COLUMNS], "принято затвором", "факт. (свой)"]
    head += ["факт. (эталон)", "гейты (эталон)"]
    lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    source_rows = next(iter(runs.values()))
    source = [
        "исходник",
        "—",
        *[fmt(mean([source_rows[i]["source_metrics"][k] for i in ids])) for k in keys],
    ]
    lines.append("| " + " | ".join(source + ["—"] * 4) + " |")
    summary = {"ids": ids, "runs": {}}
    for run, rows in runs.items():
        picked = [rows[i] for i in ids]
        averages = {k: mean([r["metrics"][k] for r in picked]) for k in keys}
        accepted = sum(1 for r in picked if r["own_gate"]["accepted"])
        own_factual = sum(r["own_gate"]["factual"] or 0 for r in picked)
        ref_factual = sum(r["reference_gate"]["factual"] or 0 for r in picked)
        ref_gates = sum(r["reference_gate"]["text_gate"] or 0 for r in picked)
        summary["runs"][run] = {
            "model": picked[0]["model"],
            "commit": picked[0]["system_commit"],
            "averages": averages,
            "accepted": accepted,
            "own_factual": own_factual,
            "reference_factual": ref_factual,
            "reference_text_gates": ref_gates,
        }
        cells = [run, picked[0]["model"], *[fmt(averages[k]) for k in keys]]
        cells += [f"{accepted}/{len(ids)}", str(own_factual), str(ref_factual), str(ref_gates)]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## По текстам", ""]
    for item_id in ids:
        lines += [f"### {item_id}", ""]
        head = ["run", *[label for _, label in COLUMNS], "принят", "факт. виды (эталон)"]
        lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        src = source_rows[item_id]["source_metrics"]
        lines.append("| исходник | " + " | ".join(fmt(src[k]) for k in keys) + " | — | — |")
        for run, rows in runs.items():
            row = rows[item_id]
            factual = {
                k: v
                for k, v in row["reference_gate"]["kinds"].items()
                if kind_group(k) == "factual"
            }
            cells = [run, *[fmt(row["metrics"][k]) for k in keys], fmt(row["own_gate"]["accepted"])]
            cells.append(", ".join(f"{k}×{v}" for k, v in sorted(factual.items())) or "—")
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")
    name = "compare-" + "-vs-".join(args.runs)
    (args.out / f"{name}.md").write_text("\n".join(lines), encoding="utf-8")
    write_json(args.out / f"{name}.json", {"created_at": now(), **summary})
    print("\n".join(lines[: 12 + len(runs)]))
    print(f"\nполная таблица: {args.out / (name + '.md')}")
    return 0


def blind_input(out: Path, run_a: str, run_b: str) -> dict:
    rows = {run: load_rows(out, run) for run in (run_a, run_b)}
    ids = sorted(set(rows[run_a]) & set(rows[run_b]))
    results = []
    for item_id in ids:
        source = (out / INPUTS / item_id / "source.md").read_text(encoding="utf-8")
        for run in (run_a, run_b):
            text = (out / run / item_id / "final.md").read_text(encoding="utf-8")
            results.append(
                {
                    "vars": {"id": item_id, "text": source},
                    "response": {"output": text, "metadata": {"comparison_variant": run}},
                    "provider": {"label": run},
                }
            )
    return {"results": {"results": results}}


def cmd_blind(args) -> int:
    name = f"blind-{args.a}-vs-{args.b}"
    data = blind_input(args.out, args.a, args.b)
    source = args.out / f"{name}.input.json"
    write_json(source, data)
    target = args.out / name
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("node не найден в PATH")
    done = subprocess.run(
        [
            node,
            str(REPO / "editor" / "evals" / "blind_review.js"),
            "prepare",
            str(source),
            "--out",
            str(target),
        ],
        cwd=REPO / "editor",
        check=False,
    )
    if done.returncode == 0:
        print(f"ключ {target / 'key.json'} перенесите из каталога до передачи владельцу")
    return done.returncode


# ── CLI ─────────────────────────────────────────────────────────────────


def parse_roots(values: list[str]) -> dict[str, str]:
    roots = {}
    for value in values or []:
        name, _, path = value.partition("=")
        if not name or not path:
            raise ValueError(f"--root ожидает name=path, получено {value!r}")
        roots[name] = path
    return roots


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help="каталог результатов (игнорируемый build/)"
    )
    ap.add_argument("--python", default=os.environ.get("LIVE_BASELINE_PYTHON", sys.executable))
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("prepare", help="скопировать входы из manifest и проверить sha256")
    p.add_argument("--manifest", type=Path, default=MANIFEST)
    p.add_argument(
        "--root", action="append", default=[], help="name=path, переопределяет roots manifest"
    )

    p = sub.add_parser("render", help="отрендерить следующий промпт каждого текста кодом worktree")
    p.add_argument("--run", required=True)
    p.add_argument("--system-worktree", type=Path, required=True)
    p.add_argument("--model", required=True, help="модель агента, который ответит на промпты")
    p.add_argument("--items", help="через запятую; по умолчанию все")
    p.add_argument("--max-attempts", type=int, default=1)
    p.add_argument("--go")

    p = sub.add_parser("status", help="состояние текстов run")
    p.add_argument("--run", required=True)

    p = sub.add_parser("score", help="пост-обработка, затвор и метрики T0.3")
    p.add_argument("--run", required=True)
    p.add_argument("--reference-worktree", type=Path, default=REPO)
    p.add_argument("--no-typography", action="store_true")

    p = sub.add_parser("compare", help="сводная таблица нескольких run")
    p.add_argument("--runs", nargs="+", required=True)

    p = sub.add_parser("blind", help="набор слепой оценки через evals/blind_review.js")
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)

    args = ap.parse_args(argv)
    if args.command == "prepare":
        args.roots = parse_roots(args.root)
    handlers = {
        "prepare": cmd_prepare,
        "render": cmd_render,
        "status": cmd_status,
        "score": cmd_score,
        "compare": cmd_compare,
        "blind": cmd_blind,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
