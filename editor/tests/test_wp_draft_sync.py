import hashlib
import json
import shlex
import subprocess
from pathlib import Path

import pytest
from test_publication_run import TEXT, pass_reader, prepared, reviews, write

from editorteam import wp_draft_sync
from editorteam.publication_run import export, submit

PHP_WARNING = 'PHP Warning:  Undefined array key "REQUEST_URI" in /srv/wp-config.php on line 1\n'
EXPORTED = f"<p>{TEXT}</p>\n"
NAV = '<ul>\n<li><a href="#one">Совет</a></li>\n<li><a href="#two">Итог</a></li>\n</ul>\n'


class FakeServer:
    """ssh/scp без сети: эмулирует wp-cli на одном посте."""

    def __init__(self, content: str, status: str = "draft", status_after_update: str | None = None):
        self.content, self.status = content, status
        self.status_after_update = status_after_update
        self.uploads: dict[str, str] = {}
        self.calls: list[list[str]] = []

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        if argv[0] == "scp":
            remote = argv[-1].split(":", 1)[1]
            self.uploads[remote] = Path(argv[-2]).read_text(encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0, "", "")
        assert argv[0] == "ssh" and argv[-2] == "wp.example.invalid"
        words = shlex.split(argv[-1])
        stdout, code = "", 0
        if words[:2] == ["rm", "-f"]:
            pass
        elif "update" in words:
            assert not any("post_status" in word for word in words)
            self.content = self.uploads[words[-1]]
            if self.status_after_update:
                self.status = self.status_after_update
            stdout = "Success: Updated post 42.\n"
        elif "--field=post_content" in words:
            stdout = self.content + "\n"
        elif "--field=post_status" in words:
            stdout = self.status + "\n"
        elif "meta" in words:
            stdout = "87\n"
        else:
            code = 1
        return subprocess.CompletedProcess(argv, code, stdout, PHP_WARNING)

    @property
    def updated(self) -> bool:
        return any("update" in call[-1] for call in self.calls if call[0] == "ssh")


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
    assert server.content == html_text
    assert (tmp_path / "new.live.html").read_text(encoding="utf-8") == html_text
    assert (tmp_path / "new.pre.html").read_text(encoding="utf-8") == base.read_text(
        encoding="utf-8"
    )
    assert server.uploads and all(path.startswith("/tmp/") for path in server.uploads)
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
