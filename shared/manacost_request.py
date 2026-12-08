"""Prepare editor and translator payloads without HTTP or localized messages."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from manacost_context import ROOT, resolve_context


class Operation(StrEnum):
    ANALYZE = "analyze"
    EDIT = "edit"
    TRANSLATE = "translate"


class ErrorCode(StrEnum):
    NOT_OBJECT = "not_object"
    UNKNOWN_FIELDS = "unknown_fields"
    INVALID_TEXT = "invalid_text"
    INVALID_GAME = "invalid_game"
    UNKNOWN_GAME = "unknown_game"
    INVALID_GENRE = "invalid_genre"
    INVALID_PATCH = "invalid_patch"
    INVALID_SOURCE_SNAPSHOTS = "invalid_source_snapshots"
    INVALID_RESEARCH_HANDOFF = "invalid_research_handoff"
    TRANSLATION_GENRE_OR_MODE = "translation_genre_or_mode"
    TRANSLATION_PATCH_REQUIRED = "translation_patch_required"
    WOW_PRODUCT_REQUIRED = "wow_product_required"
    PRODUCT_ONLY_WOW = "product_only_wow"
    PRODUCT_ONLY_TRANSLATION = "product_only_translation"
    UNSUPPORTED_GENRE = "unsupported_genre"
    INVALID_MODE = "invalid_mode"
    MODE_ONLY_EDIT = "mode_only_edit"


class PreparationError(ValueError):
    def __init__(
        self, code: ErrorCode, *, unknown_fields: tuple[str, ...] = (), game: str | None = None
    ) -> None:
        super().__init__(code.value)
        self.code = code
        self.unknown_fields = unknown_fields
        self.game = game


COMMON_FIELDS = frozenset({"game", "patch", "text", "genre", "product", "mode"})
EVIDENCE_FIELDS = frozenset({"research_handoff", "source_snapshots"})
EDITOR_GENRES = ("game-guide", "game-article", "news")
EDIT_MODES = ("proofread", "edit", "rewrite")


def prepare_payload(
    operation: Operation,
    value: object,
    default_game: str,
    *,
    allow_editor_evidence: bool,
    root: Path = ROOT,
) -> dict:
    """Apply the shared request rules with the caller's explicit evidence scope."""
    if not isinstance(value, dict):
        raise PreparationError(ErrorCode.NOT_OBJECT)
    allowed = COMMON_FIELDS | EVIDENCE_FIELDS if allow_editor_evidence else COMMON_FIELDS
    unknown = set(value) - allowed
    if unknown:
        raise PreparationError(
            ErrorCode.UNKNOWN_FIELDS, unknown_fields=tuple(sorted(map(str, unknown)))
        )
    text = value.get("text")
    if not isinstance(text, str) or not text.strip():
        raise PreparationError(ErrorCode.INVALID_TEXT)
    game = value.get("game", default_game)
    if not isinstance(game, str):
        raise PreparationError(ErrorCode.INVALID_GAME)
    genre = value.get("genre")
    if genre is not None and not isinstance(genre, str):
        raise PreparationError(ErrorCode.INVALID_GENRE)
    try:
        context = resolve_context(root, game=game, execution="server", patch=value.get("patch"))
    except ValueError as exc:
        # Bridge the two input errors from the portable resolver without changing
        # packaged skills. Catalog/configuration failures keep their original error.
        if str(exc) == f"unknown game: {game}":
            raise PreparationError(ErrorCode.UNKNOWN_GAME, game=game) from exc
        if str(exc) == "patch must be a nonempty string":
            raise PreparationError(ErrorCode.INVALID_PATCH) from exc
        raise

    result = {"text": text, "task_context": context}
    if "source_snapshots" in value:
        snapshots = value["source_snapshots"]
        if (
            operation != Operation.EDIT
            or not isinstance(snapshots, list)
            or len(snapshots) > 8
            or any(not isinstance(row, dict) for row in snapshots)
        ):
            raise PreparationError(ErrorCode.INVALID_SOURCE_SNAPSHOTS)
        # Only the editor validates hashes, exact evidence, URLs and scope.
        result["source_snapshots"] = snapshots
    if "research_handoff" in value:
        handoff = value["research_handoff"]
        if operation != Operation.EDIT or not isinstance(handoff, dict):
            raise PreparationError(ErrorCode.INVALID_RESEARCH_HANDOFF)
        result["research_handoff"] = handoff

    product = value.get("product")
    game_id = context["game"]["id"]
    if operation == Operation.TRANSLATE:
        if genre is not None or value.get("mode") is not None:
            raise PreparationError(ErrorCode.TRANSLATION_GENRE_OR_MODE)
        if context["patch"] is None:
            raise PreparationError(ErrorCode.TRANSLATION_PATCH_REQUIRED)
        if game_id == "world-of-warcraft":
            if not isinstance(product, str) or not product.strip() or len(product) > 80:
                raise PreparationError(ErrorCode.WOW_PRODUCT_REQUIRED)
            result["product"] = product
        elif product is not None:
            raise PreparationError(ErrorCode.PRODUCT_ONLY_WOW)
        return result

    if product is not None:
        raise PreparationError(ErrorCode.PRODUCT_ONLY_TRANSLATION)
    if game_id not in ("hearthstone", "world-of-warcraft"):
        genre = genre or "game-guide"
        if genre not in EDITOR_GENRES:
            raise PreparationError(ErrorCode.UNSUPPORTED_GENRE)
    if genre:
        result["profile"] = genre
    if operation == Operation.EDIT:
        mode = value.get("mode", "proofread")
        if mode not in EDIT_MODES:
            raise PreparationError(ErrorCode.INVALID_MODE)
        result["mode"] = mode
    elif value.get("mode") is not None:
        raise PreparationError(ErrorCode.MODE_ONLY_EDIT)
    return result
