"""Детерминированные шаги после модели в одном worktree EditorTeam.

Запускается live_baseline.py отдельным процессом с PYTHONPATH=<worktree>/editor/src,
поэтому каждый шаг выполняет код именно того worktree, который его вызвал.
Вход — JSON в stdin: {"op": "typography" | "measure" | "validate", "items": [...]}.
Выход — JSON-массив результатов в stdout в том же порядке.
"""

from __future__ import annotations

import json
import sys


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


OPS = {"typography": _typography, "measure": _measure, "validate": _validate}


def main() -> int:
    data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    op = OPS[data["op"]]
    out = [op(item) for item in data["items"]]
    sys.stdout.buffer.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
