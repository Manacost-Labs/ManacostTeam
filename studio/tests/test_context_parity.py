"""Тела запросов Studio совпадают с `server/api.py:prepare_request`."""

from __future__ import annotations

import importlib.util

import pytest

from app.context import ANALYZE, EDIT, TRANSLATE, RequestError, prepare_request
from app.translate import prepare_body
from conftest import REPO
from manacost_request import ErrorCode, Operation, PreparationError, prepare_payload

spec = importlib.util.spec_from_file_location("manacost_server_api", REPO / "server" / "api.py")
server_api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server_api)

CASES = [
    (ANALYZE, {"text": "т"}),
    (ANALYZE, {"text": "т", "game": "hearthstone", "genre": "battlegrounds-guide", "patch": "32.4"}),
    (ANALYZE, {"text": "т", "game": "overwatch"}),
    (EDIT, {"text": "т"}),
    (EDIT, {"text": "т", "game": "world-of-warcraft", "genre": "wow-guide", "mode": "rewrite"}),
    (EDIT, {"text": "т", "game": "deadlock", "genre": "news", "mode": "edit", "patch": "1"}),
    (TRANSLATE, {"text": "t", "game": "hearthstone", "patch": "32.4.0.1"}),
    (TRANSLATE, {"text": "t", "game": "world-of-warcraft", "patch": "11.2", "product": "retail"}),
    (TRANSLATE, {"text": " t ", "game": "world-of-warcraft", "patch": "11.2", "product": "x" * 80}),
]


@pytest.mark.parametrize(("path", "value"), CASES)
def test_bodies_match_server_api(path, value):
    payload = prepare_request(path, value)
    assert payload == server_api.prepare_request(path, value, "hearthstone")
    assert payload["text"] == value["text"]
    assert payload["task_context"]["execution"] == "server"
    assert payload["task_context"]["patch"] == value.get("patch")
    assert set(payload) <= {"text", "task_context", "profile", "mode", "product"}


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (ANALYZE, {"text": " "}),
        (ANALYZE, []),
        (ANALYZE, {"text": "т", "game": "dota"}),
        (ANALYZE, {"text": "т", "game": None}),
        (ANALYZE, {"text": "т", "genre": 123}),
        (ANALYZE, {"text": "т", "patch": " "}),
        (ANALYZE, {"text": "т", "mode": "edit"}),
        (EDIT, {"text": "т", "product": "retail"}),
        (EDIT, {"text": "т", "task_context": {}}),
        (EDIT, {"text": "т", "mode": "polish"}),
        (EDIT, {"text": "т", "mode": None}),
        (EDIT, {"text": "т", "game": "overwatch", "genre": "meta-report"}),
        (TRANSLATE, {"text": "t"}),
        (TRANSLATE, {"text": "t", "patch": "1", "genre": "news"}),
        (TRANSLATE, {"text": "t", "patch": "1", "mode": "edit"}),
        (TRANSLATE, {"text": "t", "patch": "1", "product": "retail"}),
        (TRANSLATE, {"text": "t", "game": "world-of-warcraft", "patch": "1"}),
        (TRANSLATE, {"text": "t", "game": "world-of-warcraft", "patch": "1", "product": "x" * 81}),
    ],
)
def test_invalid_inputs_rejected_by_both(path, value):
    with pytest.raises(RequestError):
        prepare_request(path, value)
    with pytest.raises(ValueError):
        server_api.prepare_request(path, value, "hearthstone")


@pytest.mark.parametrize(
    ("field", "evidence"),
    [
        ("research_handoff", {"status": "research_blocked"}),
        ("source_snapshots", [{"source_id": "patch"}] * 8),
    ],
)
def test_only_server_edit_accepts_research_evidence(field, evidence):
    value = {"text": "т", "patch": "1", field: evidence}
    for path in (ANALYZE, EDIT, TRANSLATE):
        with pytest.raises(RequestError) as studio:
            prepare_request(path, value)
        assert str(studio.value) == f"неизвестные поля: {field}"
    assert server_api.prepare_request(EDIT, value, "hearthstone")[field] == evidence
    for path in (ANALYZE, TRANSLATE):
        with pytest.raises(ValueError, match=field):
            server_api.prepare_request(path, value, "hearthstone")


def test_studio_keeps_legacy_translation_without_patch():
    value = {"text": "Hi", "game": "world-of-warcraft"}
    assert prepare_body(value) == {"text": "Hi", "game": "wow", "style": "manacost"}
    with pytest.raises(ValueError, match="translation requires an exact patch/build"):
        server_api.prepare_request(TRANSLATE, value, "hearthstone")


@pytest.mark.parametrize(
    ("fields", "code", "russian", "english"),
    [
        ({"game": "dota"}, "unknown_game", "неизвестная игра: dota", "unknown game: dota"),
        (
            {"patch": 123},
            "invalid_patch",
            "патч должен быть непустой строкой",
            "patch must be a nonempty string",
        ),
        (
            {"mode": "polish"},
            "invalid_mode",
            "режим правки: proofread, edit или rewrite",
            "mode must be proofread, edit or rewrite",
        ),
    ],
)
def test_stable_codes_are_localized_by_each_adapter(fields, code, russian, english):
    value = {"text": "т", **fields}
    with pytest.raises(PreparationError) as shared:
        prepare_payload(Operation.EDIT, value, "hearthstone", allow_editor_evidence=False)
    assert isinstance(shared.value.code, ErrorCode)
    assert shared.value.code.value == code
    with pytest.raises(RequestError) as studio:
        prepare_request(EDIT, value)
    with pytest.raises(ValueError) as server:
        server_api.prepare_request(EDIT, value, "hearthstone")
    assert str(studio.value) == russian
    assert str(server.value) == english
