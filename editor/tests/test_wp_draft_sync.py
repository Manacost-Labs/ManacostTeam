import hashlib
import json
import shlex
import shutil
import subprocess

import pytest
from test_publication_run import TEXT, pass_reader, prepared, reviews, write

from editorteam import wp_draft_sync
from editorteam.publication_run import export, submit

PHP_WARNING = 'PHP Warning:  Undefined array key "REQUEST_URI" in /srv/wp-config.php on line 1\n'
EXPORTED = f"<p>{TEXT}</p>\n"
NAV = '<ul>\n<li><a href="#one">Совет</a></li>\n<li><a href="#two">Итог</a></li>\n</ul>\n'


class FakeServer:
    """SSH без сети: эмулирует WP-CLI и условную запись одного поста."""

    def __init__(self, content: str, status: str = "draft", status_after_update: str | None = None):
        self.content, self.status = content, status
        self.status_after_update = status_after_update
        self.before_update = None
        self.after_snapshot = None
        self.payloads: list[dict] = []
        self.calls: list[list[str]] = []
        self.updated = False

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        assert argv[0] == "ssh" and argv[-2] == "wp.example.invalid"
        words = shlex.split(argv[-1])
        stdout, code = "", 0
        if words[-2:] == ["eval", wp_draft_sync.CONDITIONAL_UPDATE]:
            payload = json.loads(kwargs["input"])
            self.payloads.append(payload)
            if self.before_update:
                self.before_update()
            if (
                self.status != payload["status"]
                or hashlib.sha256(self.content.encode()).hexdigest() != payload["before_sha256"]
            ):
                return subprocess.CompletedProcess(
                    argv, 1, "", PHP_WARNING + "Error: MANACOST_WP_SYNC_CONFLICT\n"
                )
            self.content = payload["html"]
            self.updated = True
            if self.status_after_update:
                self.status = self.status_after_update
            stdout = "MANACOST_WP_SYNC_COMMITTED\n"
        elif words[-2:] == ["--fields=post_content,post_status", "--format=json"]:
            stdout = json.dumps({"post_content": self.content, "post_status": self.status})
            if self.after_snapshot:
                self.after_snapshot()
        elif "meta" in words:
            stdout = "87\n"
        else:
            code = 1
        return subprocess.CompletedProcess(argv, code, stdout, PHP_WARNING)


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv(wp_draft_sync.ENV_HOST, "wp.example.invalid")
    monkeypatch.setenv(wp_draft_sync.ENV_PATH, "/srv/example")
    monkeypatch.setenv(wp_draft_sync.ENV_USER, "www-example")


@pytest.fixture
def exported_run(tmp_path):
    run = prepared(tmp_path)
    fact, literary = reviews(run)
    submit(run, stage="fact_review", artifact=write(tmp_path, "fact.json", fact))
    submit(run, stage="literary_review", artifact=write(tmp_path, "literary.json", literary))
    pass_reader(run, tmp_path)
    export(run, output=tmp_path / "final.md")
    return run


def files(tmp_path, html, base="<p>Старая версия</p>\n"):
    return write(tmp_path, "new.html", html), write(tmp_path, "base.html", base)


def push(server, html, base, run, *extra):
    argv = ["push", "--post", "42", "--html", str(html), "--base", str(base), "--run", str(run)]
    return wp_draft_sync.main([*argv, *extra], runner=server)


def test_pull_and_diff_report_owner_edits_without_network(tmp_path, env, capsys):
    server = FakeServer("<p>Старая версия</p>\n\n<p>Правка владельца</p>")
    out = tmp_path / "live.html"
    assert wp_draft_sync.main(["pull", "--post", "42", "--out", str(out)], runner=server) == 0
    assert out.read_text(encoding="utf-8") == server.content
    base = write(tmp_path, "base.html", "<p>Старая версия</p>\n")
    assert wp_draft_sync.main(["diff", "--post", "42", "--base", str(base)], runner=server) == 1
    captured = capsys.readouterr()
    assert "+<p>Правка владельца</p>" in captured.out
    assert "перенесите эти правки" in captured.err.lower()
    command = server.calls[0][-1]
    assert command.startswith("sudo -n -u www-example wp --path=/srv/example post get 42")
    out.write_text(server.content, encoding="utf-8")
    assert wp_draft_sync.main(["diff", "--post", "42", "--base", str(out)], runner=server) == 0


def test_missing_access_settings_fail_without_calls(tmp_path, monkeypatch, capsys):
    for name in (wp_draft_sync.ENV_HOST, wp_draft_sync.ENV_PATH, wp_draft_sync.ENV_USER):
        monkeypatch.delenv(name, raising=False)
    server = FakeServer("")
    assert (
        wp_draft_sync.main(["pull", "--post", "1", "--out", str(tmp_path / "x")], runner=server)
        == 1
    )
    assert wp_draft_sync.ENV_HOST in capsys.readouterr().err
    assert not server.calls


def test_push_refuses_when_live_version_changed(tmp_path, env, exported_run, capsys):
    html, base = files(tmp_path, EXPORTED)
    server = FakeServer("<p>Старая версия</p>\n<p>Владелец дописал абзац</p>")
    assert push(server, html, base, exported_run) == 1
    error = capsys.readouterr().err
    assert "живая версия поста 42 отличается от base" in error
    assert "+<p>Владелец дописал абзац</p>" in error
    assert not server.updated
    assert (tmp_path / "new.pre.html").read_text(encoding="utf-8") == server.content
    assert push(server, html, base, exported_run, "--force-overwrite-live", " ") == 1


def test_push_refuses_prose_outside_export(tmp_path, env, exported_run, capsys):
    html, base = files(tmp_path, EXPORTED + "<p>Абзац, переписанный в обход ревью.</p>\n")
    server = FakeServer(base.read_text(encoding="utf-8"))
    assert push(server, html, base, exported_run) == 1
    error = capsys.readouterr().err
    assert "Абзац, переписанный в обход ревью." in error
    assert "publish.py revise/feedback" in error
    assert not server.updated
    assert not (exported_run / wp_draft_sync.LOG_NAME).exists()


def test_push_requires_successful_export(tmp_path, env, capsys):
    run = prepared(tmp_path)
    html, base = files(tmp_path, EXPORTED)
    server = FakeServer(base.read_text(encoding="utf-8"))
    assert push(server, html, base, run) == 1
    assert "нет успешного export" in capsys.readouterr().err
    assert not server.updated


def test_layout_exceptions_and_wrappers_are_allowed(tmp_path, env, exported_run, capsys):
    # nbsp, сущности и инлайн-теги внутри абзаца не мешают сравнению с экспортом.
    article = TEXT.replace("ресурс при", "ресурс&nbsp;<em>при</em>")
    html_text = (
        NAV
        + f'[su_note note_color="#f5f5f5"]<p><strong>{article}</strong></p>[/su_note]\n'
        + '<p><img src="https://example.org/a.png" alt="" /> Подпись под картинкой</p>\n'
        + '[caption id="x"]<img src="b.png" /> Ещё подпись[/caption]\n'
        + '<iframe src="https://example.org/video"></iframe>\n'
        + "<p>Предварительная оценка силы — B</p>\n[su_divider]\n"
        + "<p>Своя служебная плашка</p>\n"
        + '<p>Подписывайтесь: <a href="https://vk.com/manacost">VK</a>, '
        + '<a href="https://t.me/manacost_ru">Telegram</a></p>\n'
    )
    html, base = files(tmp_path, html_text)
    server = FakeServer(base.read_text(encoding="utf-8"))
    assert push(server, html, base, exported_run) == 1
    assert "Своя служебная плашка" in capsys.readouterr().err
    assert push(server, html, base, exported_run, "--layout-pattern", "^Своя служебная") == 0
    output = capsys.readouterr().out
    assert "статус draft" in output and "_indexpilot_score: 87" in output
    assert server.content.encode() == html.read_bytes()
    assert (tmp_path / "new.live.html").read_bytes() == html.read_bytes()
    assert (tmp_path / "new.pre.html").read_text(encoding="utf-8") == base.read_text(
        encoding="utf-8"
    )
    assert len(server.payloads) == 1
    events = [json.loads(line)["event"] for line in (exported_run / "wp-sync-log.jsonl").open()]
    assert events == ["push"]


def test_unexported_paragraph_in_list_is_not_navigation(tmp_path, env, exported_run):
    html_text = EXPORTED + '<ul><li><a href="#one">Совет</a> и новый вывод мимо ревью</li></ul>'
    html, base = files(tmp_path, html_text)
    server = FakeServer(base.read_text(encoding="utf-8"))
    assert push(server, html, base, exported_run) == 1
    assert not server.updated


def test_allow_unexported_writes_reason_and_hash_to_log(tmp_path, env, exported_run):
    html, base = files(tmp_path, EXPORTED + "<p>Срочная правка владельца по телефону.</p>\n")
    server = FakeServer(base.read_text(encoding="utf-8"))
    reason = "владелец продиктовал абзац, ревью после"
    assert push(server, html, base, exported_run, "--allow-unexported", reason) == 0
    assert server.updated
    rows = [json.loads(line) for line in (exported_run / "wp-sync-log.jsonl").open()]
    allowed = rows[0]
    assert allowed["event"] == "allow_unexported" and allowed["reason"] == reason
    assert allowed["paragraphs"] == ["Срочная правка владельца по телефону."]
    assert allowed["html_sha256"] == hashlib.sha256(html.read_bytes()).hexdigest()
    assert rows[-1]["event"] == "push"


def test_status_publish_after_update_is_an_error(tmp_path, env, exported_run, capsys):
    html, base = files(tmp_path, EXPORTED)
    server = FakeServer(base.read_text(encoding="utf-8"), status_after_update="publish")
    assert push(server, html, base, exported_run) == 1
    assert "'publish'" in capsys.readouterr().err


@pytest.mark.parametrize("change", ["content", "line_endings", "publish", "pending"])
def test_push_refuses_new_edit_even_with_overrides(tmp_path, env, exported_run, capsys, change):
    html, base = files(tmp_path, EXPORTED + "<p>Вне экспорта.</p>\n")
    original = "<p>Уже известная правка владельца.</p>\r\n"
    server = FakeServer(original)
    owner_content, owner_status = original, "draft"
    if change == "content":
        owner_content += "<p>Ещё одна правка.</p>"
    elif change == "line_endings":
        owner_content = original.replace("\r\n", "\n")
    else:
        owner_status = change

    def owner_edit():
        server.content, server.status = owner_content, owner_status

    server.before_update = owner_edit
    assert (
        push(
            server,
            html,
            base,
            exported_run,
            "--force-overwrite-live",
            "Известная правка",
            "--allow-unexported",
            "Согласовано",
        )
        == 1
    )
    assert (server.content, server.status) == (owner_content, owner_status)
    assert not server.updated
    assert "после снимка" in capsys.readouterr().err
    assert (tmp_path / "new.pre.html").read_bytes() == original.encode()
    assert not (tmp_path / "new.live.html").exists()
    rows = (exported_run / wp_draft_sync.LOG_NAME).read_text(encoding="utf-8").splitlines()
    assert not any(json.loads(row)["event"] == "push" for row in rows)


def test_crlf_hash_matches_sent_bytes(tmp_path, env, exported_run):
    html, base = files(tmp_path, EXPORTED)
    content = (EXPORTED + "<p>Вне экспорта.</p>\n").replace("\n", "\r\n").encode()
    html.write_bytes(content)
    server = FakeServer("<p>Известная правка владельца.</p>\r\n")
    # Even if the source file changes mid-command, transfer the reviewed bytes.
    server.after_snapshot = lambda: html.write_bytes(b"<p>Changed during push.</p>")
    assert (
        push(
            server,
            html,
            base,
            exported_run,
            "--force-overwrite-live",
            "Известная правка",
            "--allow-unexported",
            "Согласовано",
        )
        == 0
    )
    rows = (exported_run / wp_draft_sync.LOG_NAME).read_text(encoding="utf-8").splitlines()
    assert [json.loads(row)["event"] for row in rows] == [
        "force_overwrite_live",
        "allow_unexported",
        "push",
    ]
    assert all(
        json.loads(row)["html_sha256"] == hashlib.sha256(content).hexdigest() for row in rows
    )
    assert server.payloads[0]["html"].encode() == content
    assert server.content.encode() == content
    assert (tmp_path / "new.live.html").read_bytes() == content


@pytest.mark.parametrize(
    "current_status,current_content,result",
    [
        ("draft", "Original\r\n", "commit"),
        ("pending", "Original\r\n", "conflict"),
        ("draft", "Original\n", "conflict"),
        ("draft", "Original\r\n", "update_error"),
    ],
)
def test_php_helper_transaction_contract(tmp_path, current_status, current_content, result):
    php = shutil.which("php")
    if php is None:
        pytest.skip("PHP CLI is needed to exercise the WP-CLI helper")
    helper = tmp_path / "conditional.php"
    # Execute the shipped PHP, not a second implementation of its conditional write.
    # The stubs verify call order. Actual locking depends on InnoDB.
    stubs = """<?php
class WP_CLI {
    public static function error($message) { fwrite(STDERR, $message); exit(1); }
}
class wpdb {
    public $posts = 'wp_posts', $reconnect_retries = 5, $last_error = '';
    public function prepare($sql, $arg) { return $sql; }
    public function query($sql) {
        if ($this->reconnect_retries !== 0) { throw new RuntimeException('Reconnect enabled'); }
        echo $sql, "\\n";
        return 0;
    }
    public function get_row($sql) { echo $sql, "\\n"; return json_decode($GLOBALS['argv'][1]); }
    public function get_var($sql) { return strpos($sql, 'ENGINE') !== false ? 'InnoDB' : 'draft'; }
}
function add_action($name, $function, $priority, $args) { $GLOBALS['guard'] = $function; }
function remove_action(...$args) {}
function wp_cache_delete(...$args) { echo "cache before\\n"; }
function clean_post_cache($id) { echo "cache after\\n"; }
function wp_slash($data) { return $data; }
function wp_update_post($data, $wp_error) {
    if (array_keys($data) !== ['ID', 'post_content']) { throw new RuntimeException('Extra fields'); }
    ($GLOBALS['guard'])($data['ID'], ['post_status' => 'draft']);
    echo "core update\\n";
    return $GLOBALS['argv'][2] === 'update_error' ? 0 : $data['ID'];
}
function is_wp_error($result) { return false; }
$wpdb = new wpdb();
"""
    helper.write_text(stubs + wp_draft_sync.CONDITIONAL_UPDATE, encoding="utf-8")
    html = "<p>A \\ и Б</p>\r\n"
    payload = {
        "post": 42,
        "status": "draft",
        "before_sha256": hashlib.sha256(b"Original\r\n").hexdigest(),
        "html": html,
        "html_sha256": hashlib.sha256(html.encode()).hexdigest(),
    }
    row = {"post_status": current_status, "post_content": current_content}
    done = subprocess.run(
        [php, str(helper), json.dumps(row), result],
        input=json.dumps(payload),
        capture_output=True,
        encoding="utf-8",
        timeout=10,
    )
    trace = done.stdout.splitlines()
    assert trace[0] == "START TRANSACTION"
    assert trace[1].endswith("FOR UPDATE")
    if result == "conflict":
        assert done.returncode == 1 and done.stderr == "MANACOST_WP_SYNC_CONFLICT"
        assert trace[2:] == ["ROLLBACK"]
    else:
        assert trace.index("cache before") < trace.index("core update")
        if result == "update_error":
            assert done.returncode == 1
            assert trace[-2:] == ["ROLLBACK", "cache after"]
        else:
            assert done.returncode == 0, done.stderr
            assert trace[-3:] == ["COMMIT", "cache after", "MANACOST_WP_SYNC_COMMITTED"]


def test_published_post_is_not_updated(tmp_path, env, exported_run, capsys):
    html, base = files(tmp_path, EXPORTED)
    server = FakeServer(base.read_text(encoding="utf-8"), status="publish")
    assert push(server, html, base, exported_run) == 1
    assert "только черновики" in capsys.readouterr().err
    assert not server.updated


def test_ssh_failure_reports_real_error_without_php_warnings(tmp_path, env, capsys):
    def broken(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 255, "", PHP_WARNING + "Permission denied\n")

    assert (
        wp_draft_sync.main(["pull", "--post", "1", "--out", str(tmp_path / "x")], runner=broken)
        == 1
    )
    error = capsys.readouterr().err
    assert "Permission denied" in error and "REQUEST_URI" not in error


def test_markdown_export_matches_rendered_html_with_card_shortcodes():
    article = (
        '# Гайд\n\n## Ход 2\n\nБерите [hs_bg id="BG_1"]Мурлок-Охотник[/hs_bg], '
        'если в таверне "мало" **сильных** существ — см. [таблицу](https://example.org).\n\n'
        "- Первый пункт\n- Второй пункт\n"
    )
    rendered = (
        '<h1>Гайд</h1><h2>Ход 2</h2>\n<p>Берите [hs_bg id="BG_1"]Мурлок-Охотник[/hs_bg], '
        "если в таверне «мало» <strong>сильных</strong> существ&nbsp;&mdash; см. "
        '<a href="https://example.org">таблицу</a>.</p>\n<ul><li>Первый пункт</li>'
        "<li>Второй пункт</li></ul>"
    )
    assert wp_draft_sync.unexported(rendered, article) == []
    changed = rendered.replace("Второй пункт", "Второй пункт с новой мыслью")
    assert wp_draft_sync.unexported(changed, article) == ["Второй пункт с новой мыслью"]
