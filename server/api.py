"""Authenticated transport adapter for the existing editor/translation services."""

from __future__ import annotations

import hmac
import json
import os
import re
import socket
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
from manacost_context import ROOT, load_catalog, resolve_context  # noqa: E402
from manacost_request import ErrorCode, Operation, PreparationError, prepare_payload  # noqa: E402

MAX_BODY = 512 * 1024
ROUTES = {
    "/v1/editor/analyze": ("analyzer", "/analyze", Operation.ANALYZE),
    "/v1/editor/edit": ("editor", "/v2/edit", Operation.EDIT),
    "/v1/translate/prepare": ("translator", "/prepare", Operation.TRANSLATE),
}
ERROR_MESSAGES = {
    ErrorCode.NOT_OBJECT: "request must be a JSON object",
    ErrorCode.UNKNOWN_FIELDS: (
        "unknown fields; use game, patch, text, genre, product, mode, research_handoff and source_snapshots"
    ),
    ErrorCode.INVALID_TEXT: "nonempty text is required",
    ErrorCode.INVALID_GAME: "game must be a canonical game ID",
    ErrorCode.UNKNOWN_GAME: "unknown game: {game}",
    ErrorCode.INVALID_GENRE: "genre must be a string",
    ErrorCode.INVALID_PATCH: "patch must be a nonempty string",
    ErrorCode.INVALID_SOURCE_SNAPSHOTS: (
        "source_snapshots must be a list of at most 8 objects for editor/edit"
    ),
    ErrorCode.INVALID_RESEARCH_HANDOFF: "research_handoff must be an object for editor/edit",
    ErrorCode.TRANSLATION_GENRE_OR_MODE: "genre/mode do not apply to translation preparation",
    ErrorCode.TRANSLATION_PATCH_REQUIRED: "translation requires an exact patch/build",
    ErrorCode.WOW_PRODUCT_REQUIRED: "WoW translation requires product",
    ErrorCode.PRODUCT_ONLY_WOW: "product is only supported for WoW",
    ErrorCode.PRODUCT_ONLY_TRANSLATION: "product applies only to WoW translation preparation",
    ErrorCode.UNSUPPORTED_GENRE: "choose game-guide, game-article or news for this game",
    ErrorCode.INVALID_MODE: "mode must be proofread, edit or rewrite",
    ErrorCode.MODE_ONLY_EDIT: "mode applies only to editor/edit",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class APIServer(ThreadingHTTPServer):
    """Bound concurrent requests and time spent waiting for HTTP headers/bodies."""

    def __init__(self, *args, **kwargs):
        self.slots = BoundedSemaphore(16)
        super().__init__(*args, **kwargs)

    def get_request(self):
        request, address = super().get_request()
        request.settimeout(15)
        return request, address

    def shutdown_request(self, request):
        # Unread HTTP data can turn close into a reset and discard a 413/503
        # on Windows. Half-close, then drain with strict time/byte limits.
        try:
            request.shutdown(socket.SHUT_WR)
            deadline = time.monotonic() + 0.1
            remaining_bytes = MAX_BODY + 64 * 1024
            while remaining_bytes > 0:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                request.settimeout(remaining)
                chunk = request.recv(min(64 * 1024, remaining_bytes))
                if not chunk:
                    break
                remaining_bytes -= len(chunk)
        except OSError:
            pass
        finally:
            super().shutdown_request(request)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            body = b'{"error":"too many concurrent requests"}'
            try:
                request.sendall(
                    b"HTTP/1.0 503 Service Unavailable\r\nContent-Type: application/json\r\nContent-Length: "
                    + str(len(body)).encode()
                    + b"\r\n\r\n"
                    + body
                )
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


def forward(url: str, payload: dict) -> tuple[int, dict]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        response = build_opener(NoRedirect).open(request, timeout=150)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise ValueError("upstream response is too large")
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError("upstream response must be an object")
        return response.status, body


def prepare_request(path: str, value: object, default_game: str) -> dict:
    if path not in ROUTES:
        raise ValueError("unknown endpoint")
    _, _, operation = ROUTES[path]
    try:
        return prepare_payload(
            operation, value, default_game, allow_editor_evidence=True, root=ROOT
        )
    except PreparationError as exc:
        raise ValueError(ERROR_MESSAGES[exc.code].format(game=exc.game)) from exc


class Handler(BaseHTTPRequestHandler):
    token = b""
    default_game = "hearthstone"
    upstreams = {}

    def log_message(self, fmt, *args):
        # Neither credentials nor submitted text are logged.
        sys.stderr.write(f"{self.command} {self.path.split('?')[0]}\n")

    def send(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def authorized(self) -> bool:
        supplied = self.headers.get("Authorization", "").encode()
        if not self.token or not hmac.compare_digest(supplied, b"Bearer " + self.token):
            self.send(401, {"error": "API token required"})
            return False
        return True

    def do_GET(self):
        if self.path == "/health":
            self.send(200, {"ok": True})
        elif self.authorized():
            if self.path == "/v1/games":
                games, _ = load_catalog(ROOT, "games")
                self.send(
                    200,
                    {
                        "games": list(games.values()),
                        "default_game": self.default_game,
                        "profile": "manacost",
                    },
                )
            else:
                self.send(404, {"error": "unknown endpoint"})

    def do_POST(self):
        if not self.authorized():
            return
        if self.path not in ROUTES:
            self.send(404, {"error": "unknown endpoint"})
            return
        try:
            self.connection.settimeout(15)
            if self.headers.get("Transfer-Encoding") or self.headers.get(
                "Content-Encoding"
            ):
                raise ValueError("encoded/chunked bodies are not supported")
            if (
                self.headers.get("Content-Type", "").split(";")[0].strip()
                != "application/json"
            ):
                self.send(415, {"error": "application/json required"})
                return
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                self.send(413, {"error": "body must be between 1 and 524288 bytes"})
                return
            value = json.loads(self.rfile.read(size))
            payload = prepare_request(self.path, value, self.default_game)
        except (ValueError, OSError) as error:
            self.send(400, {"error": str(error)})
            return
        service, route, _ = ROUTES[self.path]
        try:
            status, body = forward(self.upstreams[service] + route, payload)
            self.send(status, body)
        except (ValueError, OSError, URLError):
            self.send(502, {"error": "service unavailable or invalid service response"})


def main():
    Handler.token = Path(os.environ["MANACOST_TOKEN_FILE"]).read_bytes().strip()
    if not re.fullmatch(rb"[A-Za-z0-9_-]{32,}", Handler.token):
        raise ValueError("API token must contain at least 32 URL-safe ASCII characters")
    Handler.default_game = os.getenv("MANACOST_GAME", "hearthstone")
    resolve_context(ROOT, game=Handler.default_game)
    Handler.upstreams = {
        name: os.getenv(f"MANACOST_{name.upper()}_URL", default).rstrip("/")
        for name, default in (
            ("analyzer", "http://127.0.0.1:8731"),
            ("editor", "http://127.0.0.1:8740"),
            ("translator", "http://127.0.0.1:8787"),
        )
    }
    with APIServer(
        (
            os.getenv("MANACOST_HOST", "127.0.0.1"),
            int(os.getenv("MANACOST_PORT", "8800")),
        ),
        Handler,
    ) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
