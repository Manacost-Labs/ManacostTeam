"""Безопасная заливка черновика статьи в WordPress через ssh и wp-cli.

Владелец правит черновик в админке, а проза статьи должна проходить через
`publish.py` с независимыми ревью. Инструмент закрывает оба риска:

* `pull` снимает живую версию поста;
* `diff` показывает правки владельца относительно последней залитой версии
  (код выхода 1, если они есть: их надо перенести в статью);
* `push` отказывает, если живая версия изменилась, если в RUN нет успешного
  export или если в HTML есть абзацы прозы, которых нет в экспортированной
  статье. Условная запись сверяет снимок под блокировкой строки WordPress.

CLI::

    python -m editorteam.wp_draft_sync pull --post 123 --out live.html
    python -m editorteam.wp_draft_sync diff --post 123 --base last.html
    python -m editorteam.wp_draft_sync push --post 123 --html new.html --base last.html --run RUN

Доступ: `--ssh-host`, `--wp-path`, `--wp-user` или переменные окружения
`MANACOST_WP_SSH_HOST`, `MANACOST_WP_PATH`, `MANACOST_WP_USER`.
Публиковать пост этот инструмент не умеет и не должен.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import html as html_lib
import json
import os
import re
import shlex
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

ENV_HOST, ENV_PATH, ENV_USER = "MANACOST_WP_SSH_HOST", "MANACOST_WP_PATH", "MANACOST_WP_USER"
LOG_NAME = "wp-sync-log.jsonl"
TIMEOUT = 120
EDITABLE_STATUSES = {"draft", "pending", "auto-draft"}
REVISE_HINT = (
    "Правьте текст через publish.py revise/feedback (с повторными независимыми ревью), "
    "затем export, пересоберите HTML и повторите push."
)
OWNER_HINT = (
    "Владелец правил черновик в админке. Перенесите эти правки в статью "
    "(publish.py revise/feedback → ревью → export) и только потом заливайте новую версию."
)

Runner = Callable[..., subprocess.CompletedProcess]

# Fixed WP-CLI eval source. The operator's data travels separately on stdin.
CONDITIONAL_UPDATE = r"""
global $wpdb;
$input = json_decode(stream_get_contents(STDIN), true);
$post = $input['post'] ?? null;
$status = $input['status'] ?? null;
$before = $input['before_sha256'] ?? null;
$html = $input['html'] ?? null;
if (!is_int($post) || $post <= 0 ||
    !in_array($status, array('draft', 'pending', 'auto-draft'), true) ||
    !is_string($before) || !preg_match('/\A[0-9a-f]{64}\z/', $before) ||
    !is_string($html) || hash('sha256', $html) !== ($input['html_sha256'] ?? null)) {
    WP_CLI::error('Invalid conditional update input.');
}
// The locking read and all writes must use the same DB session.
if (get_class($wpdb) !== 'wpdb' || !preg_match('/\A[A-Za-z0-9_]+\z/', $wpdb->posts)) {
    WP_CLI::error('Conditional update requires the standard WordPress database adapter.');
}
$table = $wpdb->posts;
$retries = $wpdb->reconnect_retries;
$wpdb->reconnect_retries = 0; // wpdb must not retry a write on a new, unlocked connection.
$started = $attempted = false;
$error = $guard = null;
try {
    if ($wpdb->query('START TRANSACTION') === false) {
        throw new RuntimeException('Could not start the conditional update transaction.');
    }
    $started = true;
    $row = $wpdb->get_row($wpdb->prepare(
        "SELECT post_content, post_status FROM `$table` WHERE ID = %d FOR UPDATE", $post
    ));
    if ($wpdb->last_error !== '') {
        throw new RuntimeException('Could not lock the post for conditional update.');
    }
    // Check after taking the table metadata lock, so the engine cannot change mid-write.
    $engine = $wpdb->get_var($wpdb->prepare(
        'SELECT ENGINE FROM information_schema.TABLES
         WHERE TABLE_SCHEMA = DATABASE() AND BINARY TABLE_NAME = BINARY %s', $table
    ));
    if ($engine !== 'InnoDB') {
        throw new RuntimeException('Conditional update requires an InnoDB posts table.');
    }
    if (!$row || $row->post_status !== $status || hash('sha256', $row->post_content) !== $before) {
        throw new RuntimeException('MANACOST_WP_SYNC_CONFLICT');
    }
    if ($wpdb->query('SAVEPOINT manacost_wp_sync') === false) {
        throw new RuntimeException('Could not mark the conditional update transaction.');
    }
    $guard = static function ($id, $data) use ($post, $status, $wpdb) {
        if ((int) $id !== $post) {
            return;
        }
        if ($data['post_status'] !== $status) {
            throw new RuntimeException('WordPress tried to change the draft status.');
        }
        // Core calls this just before its UPDATE. Detect a transaction lost by a hook.
        if ($wpdb->query('RELEASE SAVEPOINT manacost_wp_sync') === false ||
            $wpdb->query('SAVEPOINT manacost_wp_sync') === false) {
            throw new RuntimeException('The conditional update transaction was interrupted.');
        }
    };
    add_action('pre_post_update', $guard, PHP_INT_MAX, 2);
    $attempted = true;
    wp_cache_delete($post, 'posts');
    $result = wp_update_post(wp_slash(array('ID' => $post, 'post_content' => $html)), true);
    if (is_wp_error($result) || $result !== $post) {
        throw new RuntimeException(
            is_wp_error($result) ? $result->get_error_message() : 'WordPress did not update the post.'
        );
    }
    $actual = $wpdb->get_var($wpdb->prepare("SELECT post_status FROM `$table` WHERE ID = %d", $post));
    if ($actual !== $status) {
        throw new RuntimeException('WordPress changed the draft status during the update.');
    }
    if ($wpdb->query('RELEASE SAVEPOINT manacost_wp_sync') === false ||
        $wpdb->query('COMMIT') === false) {
        throw new RuntimeException('Could not confirm commit of the conditional update.');
    }
    $started = false;
} catch (Throwable $failure) {
    $error = $failure->getMessage();
} finally {
    if ($guard !== null) {
        remove_action('pre_post_update', $guard, PHP_INT_MAX);
    }
    if ($started) {
        $wpdb->query('ROLLBACK');
    }
    $wpdb->reconnect_retries = $retries;
    // Purge again after the transaction, including if hooks populated a shared cache.
    if ($attempted) {
        clean_post_cache($post);
    }
}
if ($error !== null) {
    WP_CLI::error($error);
}
echo "MANACOST_WP_SYNC_COMMITTED\n";
"""


class SyncError(RuntimeError):
    """Отказ инструмента: печатается пользователю, код выхода 1."""


# ── доступ к серверу ─────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Remote:
    host: str
    wp_path: str
    wp_user: str = ""
    runner: Runner = subprocess.run

    def wp(self, *args: str) -> str:
        command = ["wp", f"--path={self.wp_path}", *args]
        if self.wp_user:
            command = ["sudo", "-n", "-u", self.wp_user, *command]
        return shlex.join(command)

    def _call(self, argv: list[str], what: str, *, payload: str | None = None) -> str:
        try:
            done = self.runner(
                argv,
                input=payload,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=TIMEOUT,
            )
        except subprocess.TimeoutExpired as exc:
            raise SyncError(f"{what}: нет ответа за {TIMEOUT} с") from exc
        if done.returncode != 0:
            raise SyncError(
                f"{what}: код {done.returncode}: {_errors(done.stderr) or 'без сообщения'}"
            )
        # PHP-предупреждения wp-cli в stderr при коде 0 не считаются ошибкой.
        return done.stdout or ""

    def ssh(self, command: str, what: str, *, payload: str | None = None) -> str:
        return self._call(["ssh", "-o", "BatchMode=yes", self.host, command], what, payload=payload)

    def snapshot(self, post: int) -> tuple[str, str]:
        # A single WP_Post snapshot. JSON keeps CR/LF escaped across stdout text decoding.
        out = self.ssh(
            self.wp("post", "get", str(post), "--fields=post_content,post_status", "--format=json"),
            "wp post get",
        )
        try:
            row = json.loads(out)
            content, status = row["post_content"], row["post_status"]
            if isinstance(content, str) and isinstance(status, str):
                return content, status
        except (ValueError, KeyError, TypeError):
            pass
        raise SyncError("wp post get: нет корректного снимка содержимого и статуса")

    def score(self, post: int) -> str | None:
        try:
            value = self.ssh(
                self.wp("post", "meta", "get", str(post), "_indexpilot_score"), "wp post meta get"
            ).strip()
        except SyncError:
            return None
        return value or None

    def update(self, post: int, text: str, html_sha: str, before_sha: str, status: str) -> None:
        payload = json.dumps(
            {
                "post": post,
                "status": status,
                "before_sha256": before_sha,
                "html": text,
                "html_sha256": html_sha,
            }
        )
        try:
            result = self.ssh(
                self.wp("eval", CONDITIONAL_UPDATE),
                "условное обновление WP",
                payload=payload,
            )
        except SyncError as exc:
            if "MANACOST_WP_SYNC_CONFLICT" in str(exc):
                raise SyncError(
                    f"пост {post} изменился после снимка (содержимое или статус). "
                    "Запись отменена. Снимите актуальную версию командой pull."
                ) from exc
            raise
        if "MANACOST_WP_SYNC_COMMITTED" not in result.splitlines():
            raise SyncError("нет подтверждения записи от WP-CLI. Проверьте пост командой pull.")


def _errors(stderr: str | None) -> str:
    lines = [
        line
        for line in (stderr or "").splitlines()
        if line.strip() and not re.match(r"\s*(PHP\s+)?(Warning|Notice|Deprecated)\b", line)
    ]
    return " | ".join(lines[-5:])


def remote_from(args: argparse.Namespace, runner: Runner | None = None) -> Remote:
    host = args.ssh_host or os.environ.get(ENV_HOST, "")
    wp_path = args.wp_path or os.environ.get(ENV_PATH, "")
    wp_user = args.wp_user if args.wp_user is not None else os.environ.get(ENV_USER, "")
    if not host:
        raise SyncError(f"укажите --ssh-host или переменную {ENV_HOST}")
    if not wp_path:
        raise SyncError(f"укажите --wp-path или переменную {ENV_PATH}")
    return Remote(host, wp_path, wp_user, runner or subprocess.run)


# ── сравнение версий ─────────────────────────────────────────────────────────


def _lines(text: str) -> list[str]:
    return text.replace("\r\n", "\n").rstrip().splitlines(keepends=True)


def same(left: str, right: str) -> bool:
    return _lines(left) == _lines(right)


def unified(base: str, live: str, *, base_name: str, post: int) -> str:
    rows = difflib.unified_diff(
        _lines(base), _lines(live), fromfile=f"base: {base_name}", tofile=f"live: post {post}"
    )
    return "".join(row if row.endswith("\n") else row + "\n" for row in rows)


# ── проза HTML против экспорта ───────────────────────────────────────────────

QUOTES = dict.fromkeys(map(ord, "«»“”„‟‘’‚‛\"'`"), '"')
DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")
SPACES = dict.fromkeys(map(ord, "       "), " ")
INVISIBLE = dict.fromkeys(map(ord, "​‌‍⁠﻿­"), None)
TAG = re.compile(r"</?[a-zA-Z][^<>]*>")
SHORTCODE = re.compile(r"\[\[?/?[a-zA-Z][\w-]*(?:\s[^\[\]\n]*)?/?\]\]?")
CARD_SHORTCODE = re.compile(r"hs_bg|hs_card", re.IGNORECASE)
DROP = re.compile(
    r"<!--.*?-->"
    r"|<(script|style|iframe|figcaption|nav|noscript|video|audio|object)\b.*?</\1\s*>"
    r"|<(p|div|span)\b[^>]*class=[\"'][^\"']*wp-caption-text[^\"']*[\"'][^>]*>.*?</\2\s*>"
    r"|\[(caption|embed|video|audio)\b[^\]]*\].*?\[/\3\]",
    re.IGNORECASE | re.DOTALL,
)
BLOCK = re.compile(
    r"</?(?:p|div|li|ul|ol|h[1-6]|blockquote|table|thead|tbody|tfoot|tr|td|th|figure|"
    r"section|article|header|footer|aside|dl|dt|dd|pre|hr|center)\b[^>]*>"
    r"|\n[ \t]*\n",
    re.IGNORECASE,
)
ANCHOR_LINK = re.compile(
    r"<a\b[^>]*href=[\"']#[^\"']*[\"'][^>]*>.*?</a\s*>", re.IGNORECASE | re.DOTALL
)
SOCIAL = re.compile(r"vk\.com/manacost|t\.me/manacost_ru", re.IGNORECASE)
POWER_BADGE = re.compile(r"^предварительная оценка силы\s*[-:]?\s*.{0,40}$", re.IGNORECASE)
LETTER = re.compile(r"[^\W\d_]")


def flat(text: str) -> str:
    """Общий для HTML и экспорта текстовый вид: без разметки, кавычек и лишних пробелов."""
    text = unicodedata.normalize("NFC", html_lib.unescape(text))
    text = text.translate(QUOTES).translate(DASHES).translate(SPACES).translate(INVISIBLE)
    text = text.replace("*", "").replace("|", " ")
    text = re.sub(r"\s+", " ", text)
    return re.sub(r"\s+(?=[,.;:!?…)\]])|(?<=[(\[])\s+", "", text).strip()


def _strip_markup(text: str) -> str:
    # Инлайн-теги снимаются без пробела, иначе «<a>таблицу</a>.» дало бы «таблицу .».
    text = TAG.sub(lambda m: " " if re.match(r"<br\b", m.group(0), re.I) else "", text)
    return flat(SHORTCODE.sub("", text))


def markdown_text(markdown: str) -> str:
    """Плоский текст экспортированной статьи (Markdown со шорткодами)."""
    text = DROP.sub(" ", markdown.replace("\r\n", "\n"))
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\[\]]+)\]\([^()\s]*\)", r"\1", text)
    text = re.sub(r"<(https?://[^>\s]+)>", r"\1", text)
    lines = []
    for line in text.split("\n"):
        if re.match(r"^\s*(?:[-*_]\s*){3,}$", line) or re.match(r"^\s*\|?\s*:?-{3,}", line):
            continue
        line = re.sub(r"^\s{0,3}#{1,6}\s+", "", line)
        line = re.sub(r"\s+#+\s*$", "", line)
        line = re.sub(r"^\s*(?:>\s*)+", "", line)
        line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line)
        lines.append(line)
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!>|])", r"\1", "\n".join(lines)).replace("`", "")
    return _strip_markup(text)


@dataclass(frozen=True)
class Paragraph:
    text: str
    reason: str = ""  # пусто — проза; иначе — причина считать блок вёрсткой


def html_paragraphs(source: str, layout_patterns: list[re.Pattern[str]] = ()) -> list[Paragraph]:
    """Разбить HTML поста на блоки и пометить вёрстку."""
    result = []
    for raw in BLOCK.split(DROP.sub("\n\n", source.replace("\r\n", "\n"))):
        boundaries = SHORTCODE.sub(
            lambda m: m.group(0) if CARD_SHORTCODE.search(m.group(0)[:9]) else "\n\n", raw
        )
        for chunk in re.split(r"\n[ \t]*\n", boundaries):
            text = _strip_markup(chunk)
            if not LETTER.search(text):
                continue
            reason = ""
            if ANCHOR_LINK.search(chunk) and not LETTER.search(
                _strip_markup(ANCHOR_LINK.sub(" ", chunk))
            ):
                reason = "навигация"
            elif re.search(r"<img\b", chunk, re.IGNORECASE):
                reason = "картинка с подписью"
            elif SOCIAL.search(chunk):
                reason = "подписка на соцсети"
            elif POWER_BADGE.match(text):
                reason = "плашка оценки силы"
            else:
                for pattern in layout_patterns:
                    if pattern.search(text) or pattern.search(chunk):
                        reason = f"--layout-pattern {pattern.pattern}"
                        break
            result.append(Paragraph(text, reason))
    return result


def unexported(html: str, article: str, layout_patterns: list[re.Pattern[str]] = ()) -> list[str]:
    """Абзацы прозы HTML, которых нет в экспортированной статье."""
    exported = markdown_text(article)
    return [
        block.text
        for block in html_paragraphs(html, layout_patterns)
        if not block.reason and block.text not in exported
    ]


def exported_article(run: Path) -> tuple[str, dict]:
    """Текст успешного export из RUN publish.py; иначе SyncError."""
    from .publication_run import status

    if not (Path(run) / "state.json").is_file():
        raise SyncError(f"{run}: нет state.json — это не каталог run publish.py")
    try:
        state = status(Path(run))
    except (ValueError, OSError, KeyError, TypeError, UnicodeError) as exc:
        raise SyncError(f"{run}: state.json не читается: {exc}") from exc
    receipt = state.get("export")
    if state.get("stage") != "ready" or not receipt:
        raise SyncError(f"{run}: нет успешного export (stage={state.get('stage')}). {REVISE_HINT}")
    if state.get("export_status") != "unchanged":
        raise SyncError(
            f"{run}: экспортированный файл {receipt['path']} {state.get('export_status')}: "
            f"он не совпадает с квитанцией export. {REVISE_HINT}"
        )
    return Path(receipt["path"]).read_text(encoding="utf-8"), receipt


def log(run: Path, entry: dict) -> None:
    entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), **entry}
    with (Path(run) / LOG_NAME).open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ── команды ──────────────────────────────────────────────────────────────────


def _write(path: Path, text: str) -> None:
    Path(path).write_text(text, encoding="utf-8", newline="")


def _snapshot(html_path: Path, kind: str) -> Path:
    return html_path.with_name(f"{html_path.stem}.{kind}.html")


def pull(remote: Remote, post: int, out: Path) -> str:
    live, _ = remote.snapshot(post)
    _write(out, live)
    return live


def diff(remote: Remote, post: int, base: Path) -> str:
    """Пустая строка — живая версия совпадает с base."""
    live, _ = remote.snapshot(post)
    base_text = Path(base).read_text(encoding="utf-8")
    return "" if same(base_text, live) else unified(base_text, live, base_name=str(base), post=post)


def push(
    remote: Remote,
    post: int,
    *,
    html: Path,
    base: Path,
    run: Path,
    allow_unexported: str | None = None,
    force_overwrite_live: str | None = None,
    layout_patterns: list[re.Pattern[str]] = (),
    out=None,
) -> dict:
    out = out or sys.stdout
    html, run = Path(html), Path(run)
    html_bytes = html.read_bytes()
    text = html_bytes.decode("utf-8")
    html_sha = hashlib.sha256(html_bytes).hexdigest()
    for reason, flag in (
        (allow_unexported, "--allow-unexported"),
        (force_overwrite_live, "--force-overwrite-live"),
    ):
        if reason is not None and not reason.strip():
            raise SyncError(f"{flag} требует непустую причину")

    # 1. Правки владельца в админке.
    before, status_before = remote.snapshot(post)
    before_sha = hashlib.sha256(before.encode("utf-8")).hexdigest()
    _write(_snapshot(html, "pre"), before)
    base_text = Path(base).read_text(encoding="utf-8")
    if not same(base_text, before):
        changes = unified(base_text, before, base_name=str(base), post=post)
        if force_overwrite_live is None:
            raise SyncError(
                f"живая версия поста {post} отличается от base: {OWNER_HINT}\n"
                f"Снимок живой версии: {_snapshot(html, 'pre')}\n{changes}"
            )
        log(
            run,
            {
                "event": "force_overwrite_live",
                "post": post,
                "reason": force_overwrite_live,
                "html_sha256": html_sha,
                "live_sha256": before_sha,
            },
        )
        print(f"ВНИМАНИЕ: разрешена перезапись снимка ({force_overwrite_live}).", file=out)

    # 2. Проза только из экспорта publish.py.
    article, receipt = exported_article(run)
    missing = unexported(text, article, layout_patterns)
    if missing:
        listing = "\n".join(f"  - {row[:300]}" for row in missing)
        if allow_unexported is None:
            raise SyncError(
                f"в {html} {len(missing)} абзац(ев) прозы нет в экспорте {receipt['path']}:\n"
                f"{listing}\n{REVISE_HINT}"
            )
        log(
            run,
            {
                "event": "allow_unexported",
                "post": post,
                "reason": allow_unexported,
                "html": str(html.resolve()),
                "html_sha256": html_sha,
                "export_sha256": receipt["sha256"],
                "paragraphs": missing,
            },
        )
        print(
            f"ВНИМАНИЕ: {len(missing)} абзац(ев) вне экспорта, причина записана в {LOG_NAME}.",
            file=out,
        )

    # 3. Только черновики.
    if status_before not in EDITABLE_STATUSES:
        raise SyncError(
            f"пост {post} имеет статус {status_before!r}: инструмент обновляет только черновики"
        )

    # 4. Заливка.
    remote.update(post, text, html_sha, before_sha, status_before)

    # 5. Статус и снимок после заливки.
    after, status_after = remote.snapshot(post)
    _write(_snapshot(html, "live"), after)
    score = remote.score(post)
    entry = {
        "event": "push",
        "post": post,
        "html": str(html.resolve()),
        "html_sha256": html_sha,
        "export_sha256": receipt["sha256"],
        "status_before": status_before,
        "status_after": status_after,
        "indexpilot_score": score,
    }
    log(run, entry)
    if status_after != status_before or status_after == "publish":
        raise SyncError(
            f"после update пост {post} имеет статус {status_after!r} вместо {status_before!r}: "
            "проверьте пост в админке немедленно и верните черновик"
        )
    if not same(text, after):
        print(
            "ВНИМАНИЕ: живая версия после update отличается от отправленной "
            f"(WordPress мог отфильтровать разметку): сравните {_snapshot(html, 'live')}.",
            file=out,
        )
    print(
        f"Пост {post} обновлён, статус {status_after}, _indexpilot_score: {score or 'нет'}.",
        file=out,
    )
    print(f"Снимки: {_snapshot(html, 'pre')}, {_snapshot(html, 'live')}", file=out)
    return entry


# ── CLI ──────────────────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m editorteam.wp_draft_sync", description=__doc__.split("\n")[0]
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("pull", "diff", "push"):
        command = commands.add_parser(name)
        command.add_argument("--post", type=int, required=True)
        command.add_argument("--ssh-host", help=f"по умолчанию ${ENV_HOST}")
        command.add_argument("--wp-path", help=f"по умолчанию ${ENV_PATH}")
        command.add_argument("--wp-user", help=f"по умолчанию ${ENV_USER}; пусто — без sudo")
        if name == "pull":
            command.add_argument("--out", type=Path, required=True)
        else:
            command.add_argument("--base", type=Path, required=True)
        if name == "push":
            command.add_argument("--html", type=Path, required=True)
            command.add_argument("--run", type=Path, required=True)
            command.add_argument("--allow-unexported", metavar="ПРИЧИНА")
            command.add_argument("--force-overwrite-live", metavar="ПРИЧИНА")
            command.add_argument("--layout-pattern", action="append", default=[], metavar="REGEX")
    return parser


def main(argv: list[str] | None = None, runner: Runner | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        if args.post <= 0:
            raise SyncError("--post должен быть положительным ID")
        remote = remote_from(args, runner)
        if args.command == "pull":
            pull(remote, args.post, args.out)
            print(f"Живая версия поста {args.post} сохранена в {args.out}")
            return 0
        if args.command == "diff":
            changes = diff(remote, args.post, args.base)
            if not changes:
                print(f"Живая версия поста {args.post} совпадает с {args.base}.")
                return 0
            sys.stdout.write(changes)
            print(OWNER_HINT, file=sys.stderr)
            return 1
        try:
            patterns = [re.compile(pattern) for pattern in args.layout_pattern]
        except re.error as exc:
            raise SyncError(f"--layout-pattern: {exc}") from exc
        push(
            remote,
            args.post,
            html=args.html,
            base=args.base,
            run=args.run,
            allow_unexported=args.allow_unexported,
            force_overwrite_live=args.force_overwrite_live,
            layout_patterns=patterns,
        )
        return 0
    except (SyncError, OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
