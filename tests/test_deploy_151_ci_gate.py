import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "wait_for_ci", REPO / "deploy/151/wait_for_ci.py"
)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

SHA, BEFORE, OLD_BEFORE = "a" * 40, "b" * 40, "c" * 40
EDITOR = ".github/workflows/editor-ci.yml"
STUDIO = ".github/workflows/studio-ci.yml"
TEAM = ".github/workflows/team-skills-ci.yml"
ANCHOR = {"created_at": "2026-12-01T10:00:00Z", "id": 100}


def run(path=EDITOR, **overrides):
    return {
        **ANCHOR,
        "id": 101,
        "path": path,
        "event": "push",
        "head_branch": "main",
        "head_sha": SHA,
        "check_suite_id": 1001,
        "run_attempt": 1,
        "status": "completed",
        "conclusion": "success",
        **overrides,
    }


class PushPathsTests(unittest.TestCase):
    def test_normal_path_filter_and_branch_filter(self):
        trigger = {"branches": ["main"], "paths": ["editor/**", STUDIO]}
        self.assertTrue(gate.matches_push(trigger, {"editor/nested/a.py"}, False))
        self.assertTrue(gate.matches_push(trigger, {STUDIO}, False))
        self.assertFalse(
            gate.matches_push(trigger, {"editorial/a.py", STUDIO + ".bak"}, False)
        )
        self.assertFalse(
            gate.matches_push({"branches": ["next"]}, {"editor/a.py"}, True)
        )

    def test_large_push_ignores_path_filter_but_refuses_unknown_syntax(self):
        self.assertTrue(
            gate.matches_push({"paths": ["editor/**"]}, {"docs/a.md"}, True)
        )
        with self.assertRaises(gate.GateError):
            gate.matches_push({"paths": ["!editor/**"]}, set(), False)

    @unittest.skipUnless(
        importlib.util.find_spec("yaml"), "PyYAML is installed by Deploy 151"
    )
    def test_actual_workflow_filters_include_specific_shared_dependencies(self):
        translate = ".github/workflows/translate-ci.yml"
        self.assertEqual(gate.expected_workflows({"studio/app.py"}, False), {STUDIO})
        self.assertEqual(
            gate.expected_workflows({"shared/manacost_context.py"}, False),
            {STUDIO, EDITOR, TEAM, translate},
        )
        self.assertEqual(
            gate.expected_workflows({"deploy/151/wait_for_ci.py"}, False), {TEAM}
        )
        self.assertEqual(gate.expected_workflows({"docs/a.md"}, False), set())

    def test_two_dot_range_includes_earlier_commit_and_fails_if_before_unavailable(
        self,
    ):
        with tempfile.TemporaryDirectory() as repo:

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", repo, *args], stderr=subprocess.PIPE
                )

            def commit(path):
                target = Path(repo, path)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(path)
                git("add", "--", path)
                git(
                    "-c",
                    "user.name=CI test",
                    "-c",
                    "user.email=ci@example.invalid",
                    "-c",
                    "commit.gpgsign=false",
                    "-c",
                    "core.hooksPath=.git/no-hooks",
                    "commit",
                    "-m",
                    path,
                )
                return git("rev-parse", "HEAD").decode().strip()

            git("init")
            before = commit("base")
            commit("editor/earlier.py")
            head = commit("docs/tip.md")
            with patch.object(gate, "git", git):
                self.assertEqual(
                    gate.push_changes(before, head),
                    ({"editor/earlier.py", "docs/tip.md"}, False),
                )
            old_cwd = Path.cwd()
            try:
                os.chdir(repo)
                with self.assertRaises(gate.GateError):
                    gate.push_changes(OLD_BEFORE, head)
            finally:
                os.chdir(old_cwd)

    def test_zero_sha_is_not_a_usable_before(self):
        with self.assertRaises(gate.GateError):
            gate.push_changes("0" * 40, SHA)


class RunsTests(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.api.push_before.return_value = BEFORE

    def classify(self, runs, expected=None):
        return gate.classify(
            self.api, runs, {EDITOR} if expected is None else expected, ANCHOR, BEFORE
        )

    def test_missing_is_not_success_when_expected(self):
        self.assertEqual(self.classify([]), (["Editor CI"], [], []))
        self.api.push_runs.return_value = []
        with self.assertRaisesRegex(gate.GateError, "ещё нет run: Editor CI"):
            gate.wait_for_ci(self.api, SHA, ANCHOR, BEFORE, {EDITOR}, 0, 1)

    def test_late_run_then_pending_then_success(self):
        self.api.push_runs.side_effect = [
            [],
            [run(status="queued", conclusion=None)],
            [run()],
        ]
        with patch.object(gate.time, "sleep") as sleep:
            gate.wait_for_ci(self.api, SHA, ANCHOR, BEFORE, {EDITOR}, 60, 1)
        self.assertEqual(sleep.call_count, 2)

    def test_path_mismatch_requires_no_run_but_does_not_ignore_observed_failure(self):
        self.assertEqual(self.classify([], set()), ([], [], []))
        self.assertEqual(
            self.classify([run(conclusion="failure")], set()),
            ([], [], ["Editor CI (failure)"]),
        )

    def test_only_completed_success_passes(self):
        for conclusion in (
            "failure",
            "cancelled",
            "skipped",
            "neutral",
            "timed_out",
            None,
        ):
            with self.subTest(conclusion=conclusion):
                self.api.push_runs.return_value = [run(conclusion=conclusion)]
                with self.assertRaisesRegex(
                    gate.GateError, "Обязательный CI не прошёл"
                ):
                    gate.wait_for_ci(self.api, SHA, ANCHOR, BEFORE, {EDITOR}, 0, 1)

    def test_ci_may_be_created_before_deploy_for_the_same_push(self):
        same_push = run(created_at="2026-12-01T09:59:59Z")
        self.assertEqual(self.classify([same_push]), ([], [], []))

    def test_old_rerun_from_another_range_does_not_substitute_for_current_push(self):
        unrelated = run(
            id=1, created_at="2026-12-01T09:00:00Z", run_attempt=20, check_suite_id=1002
        )
        self.api.push_before.side_effect = lambda candidate: (
            OLD_BEFORE if candidate["check_suite_id"] == 1002 else BEFORE
        )
        self.assertEqual(self.classify([unrelated]), (["Editor CI"], [], []))
        self.assertEqual(
            self.classify([unrelated, run(conclusion="failure")]),
            ([], [], ["Editor CI (failure)"]),
        )

    def test_repeated_push_of_same_range_is_ambiguous(self):
        prior_deploy = run(
            gate.DEPLOY, id=1, created_at="2026-12-01T09:00:00Z", check_suite_id=1002
        )
        with self.assertRaisesRegex(gate.GateError, "другой push-run Deploy 151"):
            self.classify([prior_deploy, run()])

    def test_latest_attempt_of_same_run_and_ambiguous_distinct_runs(self):
        self.assertEqual(
            self.classify([run(run_attempt=2), run(conclusion="failure")]), ([], [], [])
        )
        with self.assertRaisesRegex(gate.GateError, "неоднозначен"):
            self.classify([run(), run(id=102)])

    def test_rerun_of_old_deploy_cannot_use_checks_from_a_new_push(self):
        with self.assertRaisesRegex(gate.GateError, "другой push-run Deploy 151"):
            self.classify([run(), run(gate.DEPLOY, id=102)])

    def test_run_listing_checks_exact_sha_event_branch_and_follows_pagination(self):
        api = gate.GitHub.__new__(gate.GitHub)
        api.get = Mock(
            side_effect=[
                (
                    {
                        "total_count": 4,
                        "workflow_runs": [
                            run(event="pull_request"),
                            run(head_branch="feature"),
                            run(head_sha=BEFORE),
                        ],
                    },
                    '<page2>; rel="next"',
                ),
                ({"total_count": 4, "workflow_runs": [run()]}, ""),
            ]
        )
        self.assertEqual(api.push_runs(SHA), [run()])
        for request in api.get.call_args_list:
            self.assertIn(f"head_sha={SHA}&event=push&branch=main", request.args[0])

    def test_manual_requires_previous_deploy_push_for_exact_sha(self):
        self.api.push_runs.return_value = [run()]
        with self.assertRaisesRegex(gate.GateError, "Нет запуска Deploy 151"):
            gate.anchor_push(self.api, SHA, "workflow_dispatch", "", "")
        earlier = run(
            gate.DEPLOY, id=1, created_at="2026-12-01T09:00:00Z", run_attempt=20
        )
        latest = run(gate.DEPLOY, id=2)
        self.api.push_runs.return_value = [earlier, latest]
        self.assertEqual(
            gate.anchor_push(self.api, SHA, "workflow_dispatch", "", ""),
            (latest, BEFORE),
        )

    def test_push_anchor_rejects_mismatched_event_before(self):
        self.api.get.return_value = run(gate.DEPLOY), ""
        with self.assertRaisesRegex(gate.GateError, "не подтверждает диапазон"):
            gate.anchor_push(self.api, SHA, "push", "101", OLD_BEFORE)
