"""Подготовка тел в границах Studio и русские сообщения об ошибках."""

from __future__ import annotations

from manacost_request import ErrorCode, Operation, PreparationError, prepare_payload

ANALYZE = "/v1/editor/analyze"
EDIT = "/v1/editor/edit"
TRANSLATE = "/v1/translate/prepare"

OPERATIONS = {
    ANALYZE: Operation.ANALYZE,
    EDIT: Operation.EDIT,
    TRANSLATE: Operation.TRANSLATE,
}
ERROR_MESSAGES = {
    ErrorCode.NOT_OBJECT: "тело запроса должно быть JSON-объектом",
    ErrorCode.UNKNOWN_FIELDS: "неизвестные поля: {fields}",
    ErrorCode.INVALID_TEXT: "текст пустой",
    ErrorCode.INVALID_GAME: "игра должна быть строкой",
    ErrorCode.UNKNOWN_GAME: "неизвестная игра: {game}",
    ErrorCode.INVALID_GENRE: "жанр должен быть строкой",
    ErrorCode.INVALID_PATCH: "патч должен быть непустой строкой",
    ErrorCode.TRANSLATION_GENRE_OR_MODE: "жанр и режим не применяются к переводу",
    ErrorCode.TRANSLATION_PATCH_REQUIRED: "для перевода с контекстом нужен точный патч/билд",
    ErrorCode.WOW_PRODUCT_REQUIRED: "для перевода WoW укажите продукт (до 80 символов)",
    ErrorCode.PRODUCT_ONLY_WOW: "продукт указывается только для WoW",
    ErrorCode.PRODUCT_ONLY_TRANSLATION: "продукт указывается только для перевода WoW",
    ErrorCode.UNSUPPORTED_GENRE: "для этой игры выберите game-guide, game-article или news",
    ErrorCode.INVALID_MODE: "режим правки: proofread, edit или rewrite",
    ErrorCode.MODE_ONLY_EDIT: "режим применяется только к правке",
}


class RequestError(ValueError):
    """Ошибка входных данных, понятная пользователю."""


def prepare_request(path: str, value: object, default_game: str = "hearthstone") -> dict:
    operation = OPERATIONS.get(path)
    if operation is None:
        raise RequestError("неизвестная операция")
    try:
        return prepare_payload(operation, value, default_game, allow_editor_evidence=False)
    except PreparationError as exc:
        raise RequestError(
            ERROR_MESSAGES[exc.code].format(fields=", ".join(exc.unknown_fields), game=exc.game)
        ) from exc
    except ValueError as exc:
        raise RequestError(str(exc)) from exc
