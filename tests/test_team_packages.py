import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


class TeamPackageTests(unittest.TestCase):
    def test_registry_contains_every_team_and_shortcode_skill(self):
        import build_team_skills as builder

        entries = builder.load_registry(ROOT)
        self.assertEqual(len(entries), 14)
        self.assertEqual(len({entry["team"] for entry in entries}), 9)
        self.assertIn("card-shortcodes", {entry["name"] for entry in entries})
        self.assertIn("article-seo", {entry["name"] for entry in entries})
        self.assertIn("article-titles", {entry["name"] for entry in entries})
        self.assertIn("guide-infographics", {entry["name"] for entry in entries})
        self.assertIn("psd-team", {entry["name"] for entry in entries})
        self.assertIn("manacost-publish", {entry["name"] for entry in entries})

    def test_zip_is_reproducible_and_rejects_unsafe_resources(self):
        import build_team_skills as builder

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            skill = root / "example"
            skill.mkdir()
            (skill / "SKILL.md").write_text(
                '---\nname: example\ndescription: "A useful example."\n---\n\nInstructions.\n',
                encoding="utf-8",
            )
            first, second = root / "first.zip", root / "second.zip"
            builder.write_zip(skill, first, "example")
            builder.write_zip(skill, second, "example")
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with zipfile.ZipFile(first) as archive:
                self.assertEqual(archive.namelist(), ["example/SKILL.md"])
            (skill / ".env").write_text("PRIVATE=value", encoding="utf-8")
            with self.assertRaises(ValueError):
                builder.validate_bundle(skill)

    def test_duplicate_skill_entrypoints_are_rejected(self):
        import build_team_skills as builder

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "nested").mkdir()
            content = '---\nname: example\ndescription: "Example."\n---\n\nRun it.\n'
            (root / "SKILL.md").write_text(content, encoding="utf-8")
            (root / "nested" / "skill.md").write_text(content, encoding="utf-8")
            with self.assertRaises(ValueError):
                builder.validate_bundle(root)

    def test_resource_traversal_and_destination_collision_are_rejected(self):
        import build_team_skills as builder

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaisesRegex(ValueError, "escapes"):
                builder.confined(root, "../outside")
            source, target = root / "source.txt", root / "target.txt"
            source.write_text("source", encoding="utf-8")
            target.write_text("different", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "collision"):
                builder.copy_resource(source, target)

    def test_extensionless_metadata_is_normalized_and_binary_bytes_stay_exact(self):
        import build_team_skills as builder

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            metadata, binary = root / "METADATA", root / "image.png"
            metadata.write_bytes(b"Package: example\r\nLicense: MIT\r\n")
            binary.write_bytes(b"\x89PNG\r\n\x00binary\r\n")
            self.assertEqual(
                builder.portable_bytes(metadata), b"Package: example\nLicense: MIT\n"
            )
            self.assertEqual(builder.portable_bytes(binary), binary.read_bytes())

    def test_archive_member_order_uses_case_sensitive_portable_names(self):
        import build_team_skills as builder

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            skill = root / "source"
            skill.mkdir()
            (skill / "SKILL.md").write_text(
                '---\nname: example\ndescription: "Example."\n---\n', encoding="utf-8"
            )
            (skill / "a.txt").write_text("a", encoding="utf-8")
            (skill / "Z.txt").write_text("Z", encoding="utf-8")
            archive = root / "example.zip"
            builder.write_zip(skill, archive, "example")
            with zipfile.ZipFile(archive) as bundle:
                self.assertEqual(bundle.namelist(), sorted(bundle.namelist()))


class PortableRuntimeTests(unittest.TestCase):
    def test_quality_audit_runs_from_both_zips_without_checkout_or_site_packages(self):
        code = """
import hashlib,json,tempfile
from pathlib import Path
from editorteam.publication_benchmark import prepare
from editorteam.quality_audit import audit_summary,prepare_reviews
with tempfile.TemporaryDirectory() as temporary:
    root=Path(temporary)
    text='Synthetic conditional advice.'
    rows=[{'id':'one','title':'Synthetic','url':'https://example.org/one','text':text,
           'access':'full','sha256':hashlib.sha256(text.encode()).hexdigest()}]
    prepare(rows,root/'corpus')
    packet=prepare_reviews(root/'corpus',root/'packet')
    report=audit_summary(root/'corpus',[],root/'evidence')
    assert len(packet['cases'])==1 and report['pending']==1
    assert report['human_approved'] is False
    assert report['results'][0]['current_facts_verified'] is False
    print(json.dumps({'cases':report['cases'],'pending':report['pending']}))
"""
        for name in ("editor-team", "manacost-publish"):
            with self.subTest(skill=name), tempfile.TemporaryDirectory() as temporary:
                process = subprocess.run(
                    [sys.executable, "-S", "-c", code], cwd=temporary,
                    env={**self.env, "PYTHONPATH": str(self.unpacked / name / "python")},
                    capture_output=True, text=True, encoding="utf-8", timeout=30,
                )
                self.assertEqual(process.returncode, 0, process.stderr)
                self.assertEqual(json.loads(process.stdout), {"cases": 1, "pending": 1})

    def test_new_game_runs_in_portable_editor_with_default_manacost(self):
        result = self.run_helper("editor-team", "scripts/resolve_context.py", "--game", "deadlock")
        context = json.loads(result.stdout)
        self.assertEqual(context["profile"]["id"], "manacost")
        with tempfile.TemporaryDirectory() as temporary:
            metadata = Path(temporary) / "context.json"
            source = Path(temporary) / "article.md"
            metadata.write_text(json.dumps(context), encoding="utf-8")
            source.write_text("Способность усиливает урон на 20%.", encoding="utf-8")
            process = subprocess.run(
                [sys.executable, str(self.unpacked / "editor-team/scripts/editor_team.py"), "audit", str(source), "--task-context", str(metadata), "--profile", "game-article", "--format", "json"],
                cwd=temporary, env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=120,
            )
            self.assertEqual(process.returncode, 0, process.stderr)
            report = json.loads(process.stdout)
            self.assertEqual(report["game"], "deadlock")
            self.assertEqual(report["profile"], "game-article")
            self.assertIn("cards", report["analyzers_skipped"])

    def test_shared_context_works_from_both_unpacked_skills(self):
        for name in ("editor-team", "translate-team"):
            result = self.run_helper(name, "scripts/resolve_context.py", "--game", "world-of-warcraft", "--profile", "manacost", "--patch", "fixture-build")
            context = json.loads(result.stdout)
            self.assertEqual(context["game"]["id"], "world-of-warcraft")
            directory = self.unpacked / name
            with tempfile.TemporaryDirectory() as temporary:
                metadata = Path(temporary) / "context.json"
                source = Path(temporary) / "source.md"
                metadata.write_text(json.dumps(context), encoding="utf-8")
                source.write_text("Способность усиливает урон на 20%.", encoding="utf-8")
                if name == "editor-team":
                    process = subprocess.run(
                        [sys.executable, str(directory / "scripts/editor_team.py"), "audit", str(source), "--task-context", str(metadata), "--format", "json"],
                        cwd=temporary, env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=120,
                    )
                    self.assertEqual(process.returncode, 0, process.stderr)
                    self.assertEqual(json.loads(process.stdout)["profile"], "wow-guide")
                else:
                    runtime = directory / "scripts"
                    code = "from translation_core import scoped_translation_resources; import json,sys; from pathlib import Path; r=scoped_translation_resources(Path('.'),json.load(open(sys.argv[1])), 'retail'); print(r['scope']['game'])"
                    process = subprocess.run(
                        [sys.executable, "-S", "-c", code, str(metadata)], cwd=temporary,
                        env={**self.env, "PYTHONPATH": str(runtime)}, capture_output=True, text=True, encoding="utf-8",
                    )
                    self.assertEqual(process.returncode, 0, process.stderr)
                    self.assertEqual(process.stdout.strip(), "world-of-warcraft")

    @classmethod
    def setUpClass(cls):
        import build_team_skills as builder

        cls.temporary = tempfile.TemporaryDirectory(prefix="manacost-portable-smoke-")
        cls.root = Path(cls.temporary.name)
        cls.output = cls.root / "release"
        cls.index = builder.build(ROOT, cls.output, manifest=cls.root / "manifest")
        cls.unpacked = cls.root / "unpacked"
        for archive in cls.output.glob("*.zip"):
            with zipfile.ZipFile(archive) as bundle:
                bundle.extractall(cls.unpacked)
        cls.env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        cls.env.pop("PYTHONPATH", None)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def run_helper(self, skill, script, *arguments, codes=(0,)):
        directory = self.unpacked / skill
        process = subprocess.run(
            [sys.executable, str(directory / script), *map(str, arguments)],
            cwd=directory,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            check=False,
        )
        self.assertIn(process.returncode, codes, process.stdout + process.stderr)
        return process

    def test_sirus_portable_assets_and_external_library(self):
        skill = self.unpacked / "sirus-team"
        self.assertTrue((skill / "scripts/photocraft_bridge.py").is_file())
        self.assertFalse(list(skill.rglob("*.webp")))
        self.assertIn("https://sirus.cc/hsmanacost", (skill / "SKILL.md").read_text(encoding="utf-8"))
        root = self.root / "example-sirus"
        root.mkdir()
        for name in ("logos/logo.98c_aosu.svg", "pve/scene.webp"):
            path = root / name
            path.parent.mkdir()
            path.touch()
        result = self.run_helper(
            "sirus-team", "scripts/cover.py", "--check", "--assets", root,
            "--scene", "pve/scene.webp",
        )
        files = json.loads(result.stdout)["files"]
        self.assertEqual(Path(files["font"]), (skill / "assets/HSDisplay.otf").resolve())
        self.assertEqual(Path(files["scene"]), (root / "pve/scene.webp").resolve())
        self.run_helper(
            "sirus-team", "scripts/cover.py", "--check", "--assets", root,
            "--scene", "../other.webp", codes=(2,),
        )

    def test_real_archives_checksums_manifests_and_all_workflow_links(self):
        import build_team_skills as builder

        for name, digest in self.index["archives"].items():
            self.assertEqual(
                hashlib.sha256((self.output / name).read_bytes()).hexdigest(),
                digest,
                name,
            )
        for entry in builder.load_registry(ROOT):
            directory = self.unpacked / entry["name"]
            builder.validate_bundle(directory)
            manifest = json.loads(
                (directory / "MANIFEST.json").read_text(encoding="utf-8")
            )
            for filename, digest in manifest["files"].items():
                self.assertEqual(
                    hashlib.sha256((directory / filename).read_bytes()).hexdigest(),
                    digest,
                )
            base = f"{entry['name']}-{entry['version']}"
            self.assertEqual(
                (self.output / (base + ".zip")).read_bytes(),
                (self.output / (base + ".skill")).read_bytes(),
            )
        plugin = self.unpacked / "manacost-team"
        portable = json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))
        claude = json.loads(
            (plugin / ".claude-plugin/plugin.json").read_text(encoding="utf-8")
        )
        self.assertEqual(portable["name"], claude["name"])
        self.assertEqual(len(list((plugin / "skills").glob("*/SKILL.md"))), 14)

    def test_editor_config_and_audit_work_without_repository_or_installed_dependencies(
        self,
    ):
        self.run_helper("editor-team", "scripts/editor_team.py", "config", "validate")
        source = self.unpacked / "editor-team" / "sample.md"
        source.write_text(
            "# Гайд\n\nБранн Бронзобород даёт преимущество.\n", encoding="utf-8"
        )
        process = self.run_helper(
            "editor-team",
            "scripts/editor_team.py",
            "audit",
            source,
            "--format",
            "json",
            codes=(0, 1),
        )
        self.assertIsInstance(json.loads(process.stdout), dict)

    def test_publication_helpers_run_from_the_archive_without_optional_dependencies(
        self,
    ):
        self.run_helper("research-team", "scripts/editorial_handoff.py", "--help")
        directory = self.unpacked / "editor-team"
        env = {**self.env, "PYTHONPATH": str(directory / "python")}
        for module in ("editorial_lab", "editorial_tools"):
            process = subprocess.run(
                [sys.executable, "-S", "-m", f"editorteam.{module}", "--help"],
                cwd=directory,
                env=env,
                capture_output=True,
                encoding="utf-8",
                timeout=30,
                check=False,
            )
            self.assertEqual(process.returncode, 0, process.stderr)
        self.assertTrue((directory / "references/publication-contract.md").is_file())

    def test_contextual_review_runs_from_both_archives_without_site_packages(self):
        article = self.root / "проверка практик.md"
        article.write_text("Не только атака, но и защита важны — сохраните ресурс.", encoding="utf-8")
        review = self.root / "пустой отзыв.json"
        review.write_text('{"status":"pass"}', encoding="utf-8")
        for name in ("editor-team", "manacost-publish"):
            directory = self.unpacked / name
            env = {**self.env, "PYTHONPATH": str(directory / "python")}
            command = [sys.executable, "-S", "-m", "editorteam.editorial_practices"]
            process = subprocess.run([*command, "prepare", "--text", str(article), "--owner", "literary_review"],
                                     cwd=self.root, env=env, capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(process.returncode, 0, process.stderr)
            self.assertEqual(len(json.loads(process.stdout)["practices"]), 19)
            process = subprocess.run([*command, "validate", "--text", str(article), "--owner", "literary_review", "--review", str(review)],
                                     cwd=self.root, env=env, capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(process.returncode, 1, process.stderr)
            self.assertEqual(json.loads(process.stdout)["status"], "blocked")
            self.assertNotIn("Traceback", process.stderr)

    def test_publish_runs_without_site_packages_and_blocks_unreviewed_export(self):
        skill = self.unpacked / "manacost-publish"
        run = self.root / "первый запуск с пробелами"

        def invoke(*arguments, code=0):
            process = subprocess.run(
                [
                    sys.executable,
                    "-S",
                    str(skill / "scripts/publish.py"),
                    *map(str, arguments),
                ],
                cwd=self.root,
                env=self.env,
                capture_output=True,
                encoding="utf-8",
                timeout=30,
                check=False,
            )
            self.assertEqual(process.returncode, code, process.stdout + process.stderr)
            self.assertNotIn("Traceback", process.stderr)
            return process

        result = invoke(
            "init",
            run,
            "--brief",
            "Практический гайд",
            "--patch",
            "source-period:2026-03-02",
            "--profile",
            "battlegrounds-guide",
            "--shortcodes",
            "off",
        )
        self.assertEqual(json.loads(result.stdout)["stage"], "sources")
        source = self.root / "полный источник.json"
        text = "Проверьте силу стола перед сменой стратегии."
        source.write_text(
            json.dumps(
                [
                    {
                        "id": "S1",
                        "source": "synthetic",
                        "url": "https://example.org/guide",
                        "text": text,
                        "access": "full",
                        "sha256": hashlib.sha256(text.encode()).hexdigest(),
                        "retrieved_at": "2026-10-10T12:00:00Z",
                    }
                ],
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        invoke("submit", run, "--stage", "sources", "--artifact", source)
        source.write_text("[]", encoding="utf-8")
        self.assertEqual(json.loads(invoke("status", run).stdout)["stage"], "research")
        self.assertEqual(
            json.loads(invoke("next", run).stdout)["role"], "research_editor"
        )
        malformed = self.root / "invalid-handoff.json"
        malformed.write_text("{}", encoding="utf-8")
        invoke("submit", run, "--stage", "research", "--artifact", malformed, code=2)
        output = self.root / "непроверенный final.md"
        invoke("export", run, "--output", output, code=2)
        self.assertFalse(output.exists())
        invoke("benchmark", "prepare", "--help")

    def test_editor_typography_and_second_audit_work_from_the_unpacked_archive(self):
        source = self.unpacked / "editor-team" / "typography-sample.md"
        source.write_text("Колода - сильная, в 2-3 хода.\n", encoding="utf-8")
        process = self.run_helper(
            "editor-team",
            "scripts/editor_team.py",
            "ru-audit",
            "prepare",
            source,
            "--format",
            "json",
        )
        brief = json.loads(process.stdout)
        self.assertTrue(Path(brief["procedure"]).is_file())
        self.assertTrue((Path(brief["corpus"]) / "references" / "addenda.md").is_file())
        self.assertIn("только на чтение", brief["prompt"])
        if shutil.which("node") is None:
            self.skipTest("Node.js нужен для Typograf")
        result = source.with_name("typography-result.md")
        process = self.run_helper(
            "editor-team",
            "scripts/editor_team.py",
            "typography",
            source,
            "--output",
            result,
            "--format",
            "json",
        )
        self.assertTrue(json.loads(process.stdout)["changed"])
        nbsp = chr(0xA0)
        self.assertEqual(
            result.read_text(encoding="utf-8"),
            f"Колода{nbsp}— сильная, в{nbsp}2-3 хода.\n",
        )

    def test_research_helpers_report_missing_access_and_invalid_ledgers(self):
        self.run_helper("research-team", "scripts/plan_queries.py", "--help")
        run = self.root / "research-run"
        run.mkdir()
        process = self.run_helper(
            "research-team", "scripts/platform_coverage.py", run, "--strict", codes=(1,)
        )
        self.assertEqual(json.loads(process.stdout)["verdict"], "partial")
        (run / "queries.jsonl").write_text("{broken\n", encoding="utf-8")
        process = self.run_helper(
            "research-team", "scripts/platform_coverage.py", run, codes=(2,)
        )
        self.assertEqual(json.loads(process.stdout)["verdict"], "invalid")
        self.assertNotIn("Traceback", process.stderr)

    def test_portable_editor_preserves_numeric_roles_and_citation_destinations(self):
        directory = self.unpacked / "editor-team"
        before, after = directory / "before.md", directory / "after.md"
        before.write_text(
            "Заклинание стоит 3 маны и наносит 5 урона. Источник: https://example.org/patch.\n",
            encoding="utf-8",
        )
        after.write_text(
            "Заклинание стоит 5 маны и наносит 3 урона.\n", encoding="utf-8"
        )
        result = self.run_helper(
            "editor-team", "scripts/semantic_diff.py", before, after, codes=(1,)
        )
        report = json.loads(result.stdout)
        self.assertFalse(report["accepted"])
        self.assertEqual(
            {item["field"] for item in report["violations"]},
            {"number_binding", "links"},
        )
        after.write_text(before.read_text(encoding="utf-8"), encoding="utf-8")
        self.run_helper("editor-team", "scripts/semantic_diff.py", before, after)

    def test_portable_research_builds_a_scoped_queue_with_breadth_targets(self):
        run = self.root / "gap-queue-run"
        run.mkdir()
        (run / "manifest.json").write_text(
            json.dumps(
                {
                    "main_question": "Hearthstone Arena",
                    "depth": "deep",
                    "coverage_contract_version": "1.0",
                    "as_of": "2026-10-03",
                }
            ),
            encoding="utf-8",
        )
        (run / "plan.json").write_text(
            json.dumps(
                {
                    "deliverable_outline": [
                        {"section_id": "SEC-1", "working_title": "Hearthstone Arena"},
                    ]
                }
            ),
            encoding="utf-8",
        )
        args = (
            run,
            "--coverage-gaps",
            "--family",
            "youtube",
            "--language",
            "en",
            "--min-inspected",
            "youtube=2",
            "--json",
            "--apply",
        )
        first = self.run_helper("research-team", "scripts/plan_queries.py", *args)
        snapshot = (run / "query-plan.jsonl").read_bytes()
        second = self.run_helper("research-team", "scripts/plan_queries.py", *args)
        self.assertEqual(snapshot, (run / "query-plan.jsonl").read_bytes())
        self.assertEqual(first.stdout, second.stdout)
        records = [json.loads(line) for line in first.stdout.splitlines()]
        self.assertTrue(records)
        self.assertTrue(
            all(
                r["target_platform"] == "youtube" and r["status"] == "planned"
                for r in records
            )
        )
        result = self.run_helper(
            "research-team",
            "scripts/platform_coverage.py",
            run,
            "--require",
            "youtube",
            "--min-inspected",
            "youtube=2",
            "--strict",
            codes=(1,),
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["gap_details"][0]["minimum_inspected"], 2)
        self.assertEqual(report["platforms"]["youtube"]["executed_queries"], 0)

    def test_research_default_cli_preserves_unexecuted_planned_scopes(self):
        run = self.root / "scoped-run"
        run.mkdir()
        (run / "plan.json").write_text(
            json.dumps(
                {
                    "deliverable_outline": [
                        {"section_id": "SEC-1"},
                        {"section_id": "SEC-2"},
                    ]
                }
            ),
            encoding="utf-8",
        )
        (run / "query-plan.jsonl").write_text(
            "\n".join(json.dumps({"language": language}) for language in ["en", "ru"])
            + "\n",
            encoding="utf-8",
        )
        query = {
            "query_id": "Q1",
            "family": "reddit",
            "language": "en",
            "status": "completed",
            "executed_at": "2026-10-03T12:00:00Z",
            "deliverable_section_ids": ["SEC-1"],
            "result_source_ids": ["S1"],
        }
        source = {
            "source_id": "S1",
            "canonical_url": "invalid",
            "final_url": "https://reddit.com/r/test/comments/1",
            "access_integrity": "full",
        }
        (run / "queries.jsonl").write_text(json.dumps(query) + "\n", encoding="utf-8")
        (run / "sources.jsonl").write_text(json.dumps(source) + "\n", encoding="utf-8")
        process = self.run_helper(
            "research-team",
            "scripts/platform_coverage.py",
            run,
            "--require",
            "reddit",
            "--strict",
            codes=(1,),
        )
        report = json.loads(process.stdout)
        self.assertEqual(report["platforms"]["reddit"]["inspected_sources"], 1)
        self.assertEqual(len(report["scopes"]), 4)
        self.assertEqual(len(report["gap_details"]), 3)

    def test_research_packaged_cli_deduplicates_videos_and_rejects_false_no_results(
        self,
    ):
        run = self.root / "video-run"
        run.mkdir()
        query = {
            "query_id": "Q1",
            "family": "youtube",
            "status": "completed",
            "executed_at": "2026-10-03",
            "result_source_ids": ["S1", "S2"],
        }
        sources = [
            {
                "source_id": "S1",
                "url": "https://www.youtube.com/watch?v=Video_A&t=10",
                "access_integrity": "transcript",
            },
            {
                "source_id": "S2",
                "url": "https://youtu.be/Video_A?t=20",
                "access_integrity": "transcript",
            },
        ]
        (run / "queries.jsonl").write_text(json.dumps(query) + "\n", encoding="utf-8")
        (run / "sources.jsonl").write_text(
            "\n".join(map(json.dumps, sources)) + "\n", encoding="utf-8"
        )
        process = self.run_helper(
            "research-team",
            "scripts/platform_coverage.py",
            run,
            "--require",
            "youtube",
            "--strict",
        )
        report = json.loads(process.stdout)
        self.assertEqual(report["platforms"]["youtube"]["inspected_sources"], 1)
        self.assertEqual(report["platforms"]["youtube"]["duplicate_source_ids"], ["S2"])
        self.assertEqual(report["unlinked_inspected_source_ids"], [])
        query["status"] = "no_results"
        (run / "queries.jsonl").write_text(json.dumps(query) + "\n", encoding="utf-8")
        process = self.run_helper(
            "research-team", "scripts/platform_coverage.py", run, codes=(2,)
        )
        self.assertEqual(json.loads(process.stdout)["verdict"], "invalid")
        self.assertNotIn("Traceback", process.stderr)

    def test_all_22_bundled_svg_examples_generate_valid_charts(self):
        examples = sorted((self.unpacked / "svg-team/examples/specs").glob("*.json"))
        self.assertEqual(len(examples), 22)
        for example in examples:
            with self.subTest(example=example.name):
                target = self.root / (example.stem + ".svg")
                self.run_helper(
                    "svg-team", "scripts/make_chart.py", example, "-o", target
                )
                self.run_helper("svg-team", "scripts/validate.py", target)
                self.assertIn("<svg", target.read_text(encoding="utf-8"))

    def test_translate_qa_detects_missing_numbers_links_and_terms(self):
        directory = self.unpacked / "translate-team"
        code = "import sys; sys.path.insert(0, 'scripts'); from translation_core import qa_translation; r=qa_translation('Use [[[TERM_1]]] for 20%. [link](https://example.com/a)', 'Перевод.', {'[[[TERM_1]]]':'Усиление'}); assert not r['ready_for_editor']; assert r['missing_numbers'] == ['20%']; assert r['missing_links'] == ['https://example.com/a']; assert r['missing_terms'] == ['Усиление']"
        process = subprocess.run(
            [sys.executable, "-c", code],
            cwd=directory,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
            check=False,
        )
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)

    def test_shortcode_cli_preserves_crlf_and_only_wraps_reviewed_card_mentions(self):
        source = self.root / "input.md"
        text = "Монетка лежит на столе.\r\nС Бранном сильнее.\r\n"
        source.write_bytes(text.encode("utf-8"))
        catalog = self.root / "catalog.json"
        catalog.write_text(
            json.dumps(
                [
                    {
                        "name": "Бранн Бронзобород",
                        "id": "CORE_LOE_077",
                        "formats": ["wild"],
                    }
                ]
            ),
            encoding="utf-8",
        )
        start = text.index("Бранном")
        mentions = self.root / "mentions.json"
        mentions.write_text(
            json.dumps(
                [
                    {
                        "start": start,
                        "end": start + 7,
                        "card_id": "CORE_LOE_077",
                        "text": "Бранном",
                    }
                ]
            ),
            encoding="utf-8",
        )
        output = self.root / "output.md"
        process = self.run_helper(
            "card-shortcodes",
            "scripts/apply_shortcodes.py",
            source,
            "--catalog",
            catalog,
            "--format",
            "wild",
            "--mentions",
            mentions,
            "--output",
            output,
        )
        self.assertEqual(json.loads(process.stdout)["inserted"], 1)
        expected = text.replace(
            "Бранном", '[hs_card id="CORE_LOE_077"]Бранном[/hs_card]'
        )
        self.assertEqual(output.read_bytes(), expected.encode("utf-8"))
        self.assertEqual(source.read_bytes(), text.encode("utf-8"))

    def test_article_seo_helper_runs_from_package(self):
        process = self.run_helper(
            "article-seo",
            "scripts/seo_check.py",
            "--title-width",
            "Масса урона за один ход — гайд на Берн Мага от TrueBench",
        )
        self.assertEqual(process.stdout.strip(), "557")

    def test_article_titles_helper_runs_from_package_without_site_packages(self):
        skill = self.unpacked / "article-titles"
        process = subprocess.run(
            [
                sys.executable,
                "-S",
                str(skill / "scripts/title_check.py"),
                "--title",
                "Три бога к 4 ходу — обзор Н'Зот Разбойника в Вольном",
                "--subtitle",
                "Знакомьтесь с безумной комбо-колодой Вольного, способной призвать сразу трех Н'Зотов уже на 3-4 ходу. Разбираем сборку и тонкости зеркального матча.",
                "--genre",
                "deck_guide",
                "--keyword",
                "Н'Зот Разбойник",
                "--seo-title",
                "Н'Зот Разбойник в Вольном: три бога к 4 ходу — обзор",
            ],
            cwd=skill,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        report = json.loads(process.stdout)
        self.assertEqual(report["summary"]["verdict"], "pass")
        self.assertIn("mechanic_number", report["hooks"])
        ex_proc = subprocess.run(
            [
                sys.executable,
                "-S",
                str(skill / "scripts/title_check.py"),
                "--examples",
                "--genre",
                "meta_report",
                "--limit",
                "3",
            ],
            cwd=skill,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        self.assertEqual(ex_proc.returncode, 0, ex_proc.stdout + ex_proc.stderr)
        self.assertEqual(len(json.loads(ex_proc.stdout)), 3)
        rw_proc = subprocess.run(
            [
                sys.executable,
                "-S",
                str(skill / "scripts/title_check.py"),
                "--rewrites",
                "--limit",
                "4",
            ],
            cwd=skill,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        self.assertEqual(rw_proc.returncode, 0, rw_proc.stdout + rw_proc.stderr)
        self.assertEqual(len(json.loads(rw_proc.stdout)), 4)
        self.assertTrue((skill / "references/deep-archive-study.md").is_file())

    def test_guide_infographics_helper_runs_from_package_without_site_packages(self):
        skill = self.unpacked / "guide-infographics"
        art_dir = self.root / "guide-infographics-art"
        art_dir.mkdir(exist_ok=True)
        # Tiny valid 1x1 PNG used as synthetic card art so the test stays 100% offline.
        tiny_png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
            b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        for cid in ("ULD_003", "TLC_451", "LOE_011"):
            (art_dir / f"{cid}.png").write_bytes(tiny_png)
        spec_path = self.root / "guide-mulligan.json"
        spec_path.write_text(
            json.dumps(
                {
                    "type": "mulligan",
                    "class": "warlock",
                    "title": "Муллиган Рено Чернокнижника",
                    "subtitle": "Тестовый офлайн прогон из распакованного ZIP",
                    "ribbons": [{"label": "ВСЕГДА ОСТАВЛЯЕМ", "start_col": 0}],
                    "top_cards": [
                        {
                            "card_id": "ULD_003",
                            "cost": "2",
                            "badge": "№1",
                            "highlight": "gold",
                            "name": ["Зефрис", "Великий"],
                            "desc": ["Идеальный ответ."],
                        },
                        {
                            "card_id": "TLC_451",
                            "cost": "0",
                            "badge": "№2",
                            "highlight": "gold",
                            "name": ["Проклятые", "катакомбы"],
                            "desc": ["Раскопка из колоды."],
                        },
                    ],
                    "bottom_ribbon": "ДОРОГИЕ КАРТЫ",
                    "bottom_cards": [
                        {
                            "card_id": "LOE_011",
                            "cost": "6",
                            "tag": "ПРОТИВ АГРО",
                            "tone": "accent",
                            "name": "Рено Джексон",
                            "desc": ["При нормальной ранней руке."],
                        }
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        out_svg = self.root / "guide-mulligan.svg"
        process = subprocess.run(
            [
                sys.executable,
                "-S",
                str(skill / "scripts/make_infographic.py"),
                str(spec_path),
                "-o",
                str(out_svg),
                "--art-dir",
                str(art_dir),
                "--no-fetch",
                "--validate",
            ],
            cwd=skill,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        report = json.loads(process.stdout)
        self.assertEqual(report["width"], 920)
        self.assertTrue(report["validated"])
        svg_text = out_svg.read_text(encoding="utf-8")
        self.assertIn("data:image/png;base64,", svg_text)
        self.assertIn("#3B1E4A", svg_text)

    def test_psd_team_helpers_run_from_package_without_site_packages(self):
        skill = self.unpacked / "psd-team"
        for ref in (
            "references/cover-art-direction.md",
            "references/cover-archetypes-cookbook.md",
            "references/black-empire-template.md",
            "references/extract-hs-client-assets.md",
            "references/photocraft-masks-and-cutouts.md",
            "references/asset-and-screenshot-sourcing.md",
        ):
            self.assertTrue((skill / ref).is_file(), ref)

        # 0. Offline extract-hs index CSV search via hs_client_assets.py under python -S
        scan_csv = self.root / "hs-scan.csv"
        scan_csv.write_text(
            "bundle,type,name,path_id\n"
            "initial_base_global-8411aad9-texture-0.unity3d,Texture2D,BaconLobby_Keyart_Illustration,-2471022403108420246\n",
            encoding="utf-8",
        )
        client_proc = subprocess.run(
            [
                sys.executable,
                "-S",
                str(skill / "scripts/hs_client_assets.py"),
                "search",
                "--index",
                str(scan_csv),
                "--query",
                "BaconLobby",
            ],
            cwd=skill,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        self.assertEqual(client_proc.returncode, 0, client_proc.stdout + client_proc.stderr)
        client_res = json.loads(client_proc.stdout)
        self.assertEqual(client_res["count"], 1)
        self.assertEqual(client_res["hits"][0]["name"], "BaconLobby_Keyart_Illustration")

        # 1. Offline card search from unpacked ZIP using python -S
        ru_cards = self.root / "psd-cards-ru.json"
        en_cards = self.root / "psd-cards-en.json"
        ru_cards.write_text(
            json.dumps(
                [
                    {"id": "BE_017", "name": "Н'Зот, Гибель Сна", "type": "MINION", "set": "BE"},
                    {"id": "BG22_402", "name": "Королева богомолов", "type": "MINION", "set": "BATTLEGROUNDS", "techLevel": 6},
                ],
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        en_cards.write_text(
            json.dumps(
                [
                    {"id": "BE_017", "name": "N'Zoth, Dream's End"},
                    {"id": "BG22_402", "name": "Mantid Queen"},
                ],
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        search_proc = subprocess.run(
            [
                sys.executable,
                "-S",
                str(skill / "scripts/asset_finder.py"),
                "search",
                "Н'Зот",
                "--cards-ru",
                str(ru_cards),
                "--cards-en",
                str(en_cards),
            ],
            cwd=skill,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        self.assertEqual(search_proc.returncode, 0, search_proc.stdout + search_proc.stderr)
        search_res = json.loads(search_proc.stdout)
        self.assertEqual(search_res["count"], 1)
        self.assertEqual(search_res["matches"][0]["id"], "BE_017")
        self.assertEqual(search_res["matches"][0]["name_en"], "N'Zoth, Dream's End")

        # 2. Recipe dry-run validation via photocraft_bridge.py under python -S
        recipe_path = self.root / "psd-recipe.json"
        recipe_path.write_text(
            json.dumps(
                {
                    "template": "Black_Empire_shablon.psd",
                    "steps": [{"cmd": "layer.setProps", "params": {"layer": 387, "visible": True}}],
                }
            ),
            encoding="utf-8",
        )
        dry_proc = subprocess.run(
            [
                sys.executable,
                "-S",
                str(skill / "scripts/photocraft_bridge.py"),
                "compose",
                str(recipe_path),
                "--out-pcraft",
                str(self.root / "out.pcraft"),
                "--dry-run",
            ],
            cwd=skill,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        self.assertEqual(dry_proc.returncode, 0, dry_proc.stdout + dry_proc.stderr)
        self.assertTrue(json.loads(dry_proc.stdout)["ok"])

        # 3. cover_qc.py header check under python -S (no Pillow required)
        import struct

        png_header = (
            b"\x89PNG\r\n\x1a\n"
            + struct.pack(">I4sIIBBBBB", 13, b"IHDR", 1176, 597, 8, 2, 0, 0, 0)
            + b"\x00\x00\x00\x00"
            + b"\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        sample_png = self.root / "canonical-cover.png"
        sample_png.write_bytes(png_header)
        qc_proc = subprocess.run(
            [sys.executable, "-S", str(skill / "scripts/cover_qc.py"), str(sample_png)],
            cwd=skill,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        self.assertEqual(qc_proc.returncode, 0, qc_proc.stdout + qc_proc.stderr)
        qc_data = json.loads(qc_proc.stdout)
        self.assertEqual(qc_data["status"], "PASS")
        self.assertEqual((qc_data["width"], qc_data["height"]), (1176, 597))

        # 4. cover_templates.py list & init under python -S (all 12 templates bundled in ZIP)
        tpl_list_proc = subprocess.run(
            [sys.executable, "-S", str(skill / "scripts/cover_templates.py"), "list"],
            cwd=skill,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        self.assertEqual(tpl_list_proc.returncode, 0, tpl_list_proc.stdout + tpl_list_proc.stderr)
        tpl_data = json.loads(tpl_list_proc.stdout)
        self.assertEqual(tpl_data["count"], 12)
        self.assertTrue(all(item["exists"] for item in tpl_data["templates"]))

        copied_spec = self.root / "starter-clash.json"
        tpl_init_proc = subprocess.run(
            [sys.executable, "-S", str(skill / "scripts/cover_templates.py"), "init", "diagonal-clash", "--out", str(copied_spec)],
            cwd=skill,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        self.assertEqual(tpl_init_proc.returncode, 0, tpl_init_proc.stdout + tpl_init_proc.stderr)
        self.assertEqual(json.loads(copied_spec.read_text(encoding="utf-8"))["template_type"], "diagonal-clash")

    def test_xml_runtime_contains_build_configs_lockfile_and_source_entrypoints(self):
        runtime = self.unpacked / "xml-team/runtime"
        for name in [
            "package.json",
            "pnpm-lock.yaml",
            "tsconfig.json",
            "tsconfig.build.json",
            "src/index.ts",
            "src/node.ts",
            "LICENSE",
        ]:
            self.assertTrue((runtime / name).is_file(), name)
        build = json.loads(
            (runtime / "tsconfig.build.json").read_text(encoding="utf-8")
        )
        self.assertTrue((runtime / build["extends"]).is_file())

    def test_shortcode_cli_rejects_stale_ranges_and_bad_input_without_changing_output(
        self,
    ):
        source = self.root / "guard-input.md"
        source.write_text("С Бранном сильнее.", encoding="utf-8")
        catalog = self.root / "guard-catalog.json"
        catalog.write_text(
            json.dumps(
                [
                    {
                        "name": "Бранн Бронзобород",
                        "id": "CORE_LOE_077",
                        "formats": ["wild"],
                    }
                ]
            ),
            encoding="utf-8",
        )
        mentions = self.root / "guard-mentions.json"
        output = self.root / "guard-output.md"
        output.write_bytes(b"previous verified output")
        for payload in [
            "{broken",
            "null",
            "{}",
            json.dumps(
                [{"start": 2, "end": 7, "text": "Бранн", "card_id": "CORE_LOE_077"}]
            ),
            json.dumps(
                [{"start": 2, "end": 9, "text": "Бранн", "card_id": "CORE_LOE_077"}]
            ),
            json.dumps([{"start": 2, "end": 9, "card_id": "CORE_LOE_077"}]),
        ]:
            with self.subTest(payload=payload):
                mentions.write_text(payload, encoding="utf-8")
                process = self.run_helper(
                    "card-shortcodes",
                    "scripts/apply_shortcodes.py",
                    source,
                    "--catalog",
                    catalog,
                    "--format",
                    "wild",
                    "--mentions",
                    mentions,
                    "--output",
                    output,
                    codes=(2,),
                )
                self.assertNotIn("Traceback", process.stderr)
                self.assertEqual(output.read_bytes(), b"previous verified output")
        source.write_bytes(b"\xffinvalid utf8")
        process = self.run_helper(
            "card-shortcodes",
            "scripts/apply_shortcodes.py",
            source,
            "--catalog",
            catalog,
            "--format",
            "wild",
            "--output",
            output,
            codes=(2,),
        )
        self.assertNotIn("Traceback", process.stderr)
        self.assertEqual(output.read_bytes(), b"previous verified output")

    def test_shortcode_cli_preserves_every_input_including_hardlink_aliases(self):
        source = self.root / "collision-input.md"
        source.write_text("Бранн", encoding="utf-8")
        catalog = self.root / "collision-catalog.json"
        catalog.write_text(
            json.dumps(
                [
                    {
                        "name": "Бранн Бронзобород",
                        "id": "CORE_LOE_077",
                        "formats": ["wild"],
                    }
                ]
            ),
            encoding="utf-8",
        )
        mentions = self.root / "collision-mentions.json"
        mentions.write_text(
            json.dumps(
                [{"start": 0, "end": 5, "text": "Бранн", "card_id": "CORE_LOE_077"}]
            ),
            encoding="utf-8",
        )
        inputs = [source, catalog, mentions]
        original = {path: path.read_bytes() for path in inputs}
        for output in inputs:
            with self.subTest(output=output.name):
                process = self.run_helper(
                    "card-shortcodes",
                    "scripts/apply_shortcodes.py",
                    source,
                    "--catalog",
                    catalog,
                    "--format",
                    "wild",
                    "--mentions",
                    mentions,
                    "--output",
                    output,
                    codes=(2,),
                )
                self.assertNotIn("Traceback", process.stderr)
                self.assertIn("every input file", process.stderr)
                self.assertEqual(original, {path: path.read_bytes() for path in inputs})
        alias = self.root / "hardlink-input.md"
        os.link(source, alias)
        process = self.run_helper(
            "card-shortcodes",
            "scripts/apply_shortcodes.py",
            source,
            "--catalog",
            catalog,
            "--format",
            "wild",
            "--mentions",
            mentions,
            "--output",
            alias,
            codes=(2,),
        )
        self.assertIn("every input file", process.stderr)
        self.assertEqual(alias.read_bytes(), original[source])

    def test_shortcode_cli_runs_directly_from_checkout_outside_repository(self):
        source, catalog, output = (
            self.root / "checkout-input.md",
            self.root / "checkout-catalog.json",
            self.root / "checkout-output.md",
        )
        source.write_bytes("Бранн Бронзобород помогает.\r\n".encode())
        catalog.write_text(
            json.dumps(
                [
                    {
                        "name": "Бранн Бронзобород",
                        "id": "CORE_LOE_077",
                        "formats": ["wild"],
                    }
                ]
            ),
            encoding="utf-8",
        )
        process = subprocess.run(
            [
                sys.executable,
                str(ROOT / "teams/card-shortcodes/scripts/apply_shortcodes.py"),
                str(source),
                "--catalog",
                str(catalog),
                "--format",
                "wild",
                "--output",
                str(output),
            ],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
            check=False,
        )
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(json.loads(process.stdout)["inserted"], 1)
        self.assertEqual(
            output.read_bytes(),
            '[hs_card id="CORE_LOE_077"]Бранн Бронзобород[/hs_card] помогает.\r\n'.encode(),
        )


if __name__ == "__main__":
    unittest.main()
