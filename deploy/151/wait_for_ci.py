#!/usr/bin/env python3
"""Gate Deploy 151 on the required push CI for the exact main revision."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

MAIN = "main"
DEPLOY = ".github/workflows/deploy-151.yml"
REQUIRED = {
    f".github/workflows/{file}.yml": name
    for file, name in [
        ("studio-ci", "Studio CI"),
        ("research-ci", "Research CI"),
        ("translate-ci", "Translate CI"),
        ("editor-ci", "Editor CI"),
        ("team-skills-ci", "Portable Team skills"),
    ]
}


class GateError(RuntimeError):
    pass


def commit_sha(value: str) -> str:
    if not re.fullmatch(r"[a-f0-9]{40}", value or "") or value == "0" * 40:
        raise GateError(f"Недоступен SHA коммита: {value!r}")
    return value


def git(*args: str) -> bytes:
    try:
        return subprocess.check_output(
            ["git", *args], stderr=subprocess.PIPE, timeout=60
        )
    except subprocess.CalledProcessError as exc:
        raise GateError(
            f"Git не смог проверить диапазон: {os.fsdecode(exc.stderr).strip()}"
        ) from exc


def push_changes(before: str, sha: str) -> tuple[set[str], bool]:
    # Compare both trees; include both endpoints of a rename.
    before, sha = commit_sha(before), commit_sha(sha)
    for rev in (before, sha):
        git("cat-file", "-e", f"{rev}^{{commit}}")
    files = git("diff", "--no-renames", "--name-only", "-z", before, sha, "--")
    large_push = int(git("rev-list", "--count", f"{before}..{sha}")) > 1000
    return {os.fsdecode(path) for path in files.split(b"\0") if path}, large_push


def literal_filters(value: object, *, paths: bool) -> list[str]:
    pattern = r"[\w./-]+(?:/\*\*)?" if paths else r"[\w./-]+"
    if (
        not isinstance(value, list)
        or not value
        or any(
            not isinstance(item, str) or not re.fullmatch(pattern, item)
            for item in value
        )
    ):
        raise GateError(f"Неподдерживаемый фильтр push: {value!r}")
    return value


def matches_push(trigger: dict, files: set[str], large_push: bool) -> bool:
    # Intentionally support only the filters used by our required workflows.
    # Unknown syntax must never turn a required check into "not expected".
    if not isinstance(trigger, dict) or set(trigger) - {"branches", "paths"}:
        raise GateError(f"Неподдерживаемая конфигурация on.push: {trigger!r}")
    branches = (
        literal_filters(trigger["branches"], paths=False)
        if "branches" in trigger
        else None
    )
    paths = (
        literal_filters(trigger["paths"], paths=True) if "paths" in trigger else None
    )
    if branches is not None and MAIN not in branches:
        return False
    if paths is None or large_push:
        return True
    return any(
        file.startswith(path[:-2]) if path.endswith("/**") else file == path
        for path in paths
        for file in files
    )


def expected_workflows(files: set[str], large_push: bool) -> set[str]:
    # BaseLoader keeps the YAML key "on" a string and constructs no Python objects.
    import yaml

    expected = set()
    for path in REQUIRED:
        try:
            config = yaml.load(
                Path(path).read_text(encoding="utf-8"), Loader=yaml.BaseLoader
            )
            trigger = config["on"]["push"]
        except (OSError, KeyError, TypeError, yaml.YAMLError) as exc:
            raise GateError(f"Не удалось прочитать on.push в {path}: {exc}") from exc
        if matches_push({} if trigger == "" else trigger, files, large_push):
            expected.add(path)
    return expected


def created_at(run: dict) -> datetime:
    return datetime.fromisoformat(run["created_at"])


class GitHub:
    def __init__(self) -> None:
        api = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
        self.base = f"{api}/repos/{os.environ['GITHUB_REPOSITORY']}"
        self.token = os.environ["GITHUB_TOKEN"]
        self.suites: dict[int, dict] = {}

    def get(self, endpoint: str) -> tuple[dict, str]:
        request = urllib.request.Request(
            f"{self.base}/{endpoint}",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "deploy-151-ci-gate",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response), response.headers.get("Link", "")

    def push_runs(self, sha: str) -> list[dict]:
        runs = []
        for page in range(1, 11):
            query = urlencode(
                {
                    "head_sha": sha,
                    "event": "push",
                    "branch": MAIN,
                    "per_page": 100,
                    "page": page,
                }
            )
            data, links = self.get(f"actions/runs?{query}")
            if data["total_count"] >= 1000:
                raise GateError(
                    "GitHub ограничил выборку workflow runs; нельзя подтвердить CI"
                )
            runs.extend(
                run
                for run in data["workflow_runs"]
                if run["event"] == "push"
                and run["head_branch"] == MAIN
                and run["head_sha"] == sha
            )
            if 'rel="next"' not in links:
                return runs
        raise GateError("GitHub не вернул все страницы workflow runs")

    def push_before(self, run: dict) -> str:
        suite_id = run["check_suite_id"]
        if suite_id not in self.suites:
            suite, _ = self.get(f"check-suites/{suite_id}")
            if (suite["head_branch"], suite["head_sha"], suite["after"]) != (
                MAIN,
                run["head_sha"],
                run["head_sha"],
            ):
                raise GateError(f"check suite {suite_id} не подтверждает push в main")
            self.suites[suite_id] = suite
        return commit_sha(self.suites[suite_id]["before"])


def anchor_push(
    api: GitHub, sha: str, event: str, run_id: str, before: str
) -> tuple[dict, str]:
    if event == "push":
        before = commit_sha(before)
        run, _ = api.get(f"actions/runs/{int(run_id)}")
        if (run["path"], run["event"], run["head_branch"], run["head_sha"]) != (
            DEPLOY,
            "push",
            MAIN,
            sha,
        ) or api.push_before(run) != before:
            raise GateError("Run Deploy 151 не подтверждает диапазон текущего push")
        return run, before
    if event == "workflow_dispatch":
        # Dispatch has no push range. Only an actual Deploy push run can anchor it.
        runs = [run for run in api.push_runs(sha) if run["path"] == DEPLOY]
        if not runs:
            raise GateError(
                f"Нет запуска Deploy 151 от push в main для {sha}; нет диапазона для CI gate"
            )
        run = max(runs, key=lambda run: (created_at(run), run["id"]))
        return run, api.push_before(run)
    raise GateError(f"Неподдерживаемое событие: {event}")


def classify(
    api: GitHub,
    runs: list[dict],
    expected: set[str],
    anchor: dict,
    before: str,
) -> tuple[list[str], list[str], list[str]]:
    anchor_time = created_at(anchor)
    if any(
        run["path"] == DEPLOY
        and run["id"] != anchor["id"]
        and (created_at(run) >= anchor_time or api.push_before(run) == before)
        for run in runs
    ):
        raise GateError(
            "Для этого SHA найден другой push-run Deploy 151 с тем же или более поздним временем"
        )
    by_path: dict[str, dict] = {}
    for run in runs:
        path = run["path"]
        if path not in REQUIRED:
            continue
        if api.push_before(run) != before:
            continue
        previous = by_path.get(path)
        if previous is not None:
            if previous["id"] != run["id"]:
                raise GateError(
                    f"Несколько push runs {REQUIRED[path]} для одного диапазона; источник неоднозначен"
                )
            if previous["run_attempt"] > run["run_attempt"]:
                continue
        by_path[path] = run

    missing, pending, failed = [], [], []
    for path, name in REQUIRED.items():
        run = by_path.get(path)
        if run is None:
            if path in expected:
                missing.append(name)
        elif run["status"] != "completed":
            pending.append(name)
        elif run["conclusion"] != "success":
            failed.append(f"{name} ({run['conclusion']})")
    return missing, pending, failed


def wait_for_ci(
    api: GitHub,
    sha: str,
    anchor: dict,
    before: str,
    expected: set[str],
    timeout: int,
    interval: int,
) -> None:
    deadline = time.monotonic() + timeout
    while True:
        missing, pending, failed = classify(
            api, api.push_runs(sha), expected, anchor, before
        )
        if failed:
            raise GateError("Обязательный CI не прошёл: " + ", ".join(failed))
        if not missing and not pending:
            print("Все ожидаемые и обнаруженные обязательные CI завершились успешно.")
            return
        state = "ещё нет run: " + (", ".join(missing) or "—")
        state += "; не завершились: " + (", ".join(pending) or "—")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise GateError(f"Не дождался CI ({state})")
        print(f"Жду CI ({state})", flush=True)
        time.sleep(min(interval, remaining))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--timeout", type=int, default=2700)
    parser.add_argument("--interval", type=int, default=30)
    args = parser.parse_args()
    if args.timeout < 0 or args.interval < 1:
        parser.error("--timeout must be non-negative and --interval positive")

    try:
        sha = commit_sha(os.environ["GITHUB_SHA"])
        if (
            os.environ["GITHUB_REF"] != "refs/heads/main"
            or git("rev-parse", "HEAD").decode().strip() != sha
        ):
            raise GateError("Нужен checkout точного GITHUB_SHA из refs/heads/main")
        api = GitHub()
        anchor, before = anchor_push(
            api,
            sha,
            os.environ["GITHUB_EVENT_NAME"],
            os.environ["GITHUB_RUN_ID"],
            os.environ.get("DEPLOY_PUSH_BEFORE", ""),
        )
        files, large_push = push_changes(before, sha)
        expected = expected_workflows(files, large_push)
        print(
            f"Диапазон {before}..{sha} (Deploy 151 run {anchor['id']}, {len(files)} путей)"
        )
        print(
            "Ожидаются:",
            ", ".join(name for path, name in REQUIRED.items() if path in expected)
            or "нет",
        )
        print(
            "Не ожидаются по фильтрам:",
            ", ".join(name for path, name in REQUIRED.items() if path not in expected)
            or "нет",
        )
        wait_for_ci(api, sha, anchor, before, expected, args.timeout, args.interval)
    except (
        GateError,
        KeyError,
        OSError,
        TypeError,
        ValueError,
        subprocess.TimeoutExpired,
    ) as exc:
        print(f"Деплой заблокирован: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
