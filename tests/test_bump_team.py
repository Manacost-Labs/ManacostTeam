import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import bump_team


class BumpTeamTests(unittest.TestCase):
    def _fixture(self, tmp: Path) -> Path:
        (tmp / "teams" / "demo-team").mkdir(parents=True)
        (tmp / "teams" / "registry.json").write_text(
            '{\n  "schema_version": 1,\n  "skills": [\n    {\n      "name": "demo-team",\n      "team": "Demo",\n'
            '      "version": "1.2.3",\n      "source": "teams/demo-team"\n    },\n    {\n      "name": "other",\n'
            '      "version": "1.2.3",\n      "source": "teams/other"\n    }\n  ],\n  "release_version": "1.20.49"\n}\n',
            encoding="utf-8",
        )
        (tmp / "teams" / "demo-team" / "skill.yaml").write_text('name: demo-team\nversion: "1.2.3"\n', encoding="utf-8")
        (tmp / "teams" / "demo-team" / "SKILL.md").write_text('---\nname: demo-team\nmetadata:\n  version: "1.2.3"\n---\n# Demo\n', encoding="utf-8")
        (tmp / "CHANGELOG.md").write_bytes("# Changelog\r\n\r\n## [Unreleased]\r\n\r\n## [1.20.49] — 2026-12-08\r\n\r\n- old.\r\n".encode())
        return tmp

    def test_next_version(self):
        self.assertEqual(bump_team.next_version("1.7.1", "minor"), "1.8.0")
        self.assertEqual(bump_team.next_version("1.7.1", "patch"), "1.7.2")
        self.assertEqual(bump_team.next_version("1.7.1", "major"), "2.0.0")
        self.assertEqual(bump_team.next_version("1.7.1", "1.9.4"), "1.9.4")
        with self.assertRaises(ValueError):
            bump_team.next_version("1.7.1", "huge")

    def test_bump_updates_every_version_place_and_changelog(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._fixture(Path(td))
            res = bump_team.bump(root, "demo-team", "minor", "`demo`: новая команда.", today="2026-12-09")
            self.assertEqual((res["to"], res["release_to"]), ("1.3.0", "1.20.50"))
            reg = json.loads((root / "teams" / "registry.json").read_text(encoding="utf-8"))
            self.assertEqual([s["version"] for s in reg["skills"]], ["1.3.0", "1.2.3"])  # other skill untouched
            self.assertEqual(reg["release_version"], "1.20.50")
            self.assertIn('version: "1.3.0"', (root / "teams" / "demo-team" / "skill.yaml").read_text(encoding="utf-8"))
            self.assertIn('  version: "1.3.0"', (root / "teams" / "demo-team" / "SKILL.md").read_text(encoding="utf-8"))
            log = (root / "CHANGELOG.md").read_bytes().decode("utf-8")
            self.assertIn(
                "## [Unreleased]\r\n\r\n## [1.20.50] — 2026-12-09\r\n\r\n- `demo`: новая команда. Подготовлены пакеты 1.20.50: demo-team 1.3.0.\r\n\r\n## [1.20.49]",
                log,
            )
            self.assertNotIn("\n\n\n", log.replace("\r\n", "\n"))

    def test_keep_release_appends_to_current_section(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._fixture(Path(td))
            bump_team.bump(root, "demo-team", "patch", "second.", keep_release=True)
            log = (root / "CHANGELOG.md").read_bytes().decode("utf-8")
            self.assertTrue(log.endswith("- old.\r\n- second. Подготовлены пакеты 1.20.49: demo-team 1.2.4.\r\n"), log)
            reg = json.loads((root / "teams" / "registry.json").read_text(encoding="utf-8"))
            self.assertEqual(reg["release_version"], "1.20.49")

    def test_rejects_unknown_skill_and_existing_release(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._fixture(Path(td))
            with self.assertRaises(ValueError):
                bump_team.bump(root, "nope", "patch", "x")
            reg = root / "teams" / "registry.json"
            reg.write_text(reg.read_text(encoding="utf-8").replace("1.20.49", "1.20.48"), encoding="utf-8")
            with self.assertRaises(ValueError):  # 1.20.49 already in CHANGELOG
                bump_team.bump(root, "demo-team", "patch", "x")
            self.assertIn('"1.2.3"', reg.read_text(encoding="utf-8"))  # nothing written on failure


if __name__ == "__main__":
    unittest.main()
