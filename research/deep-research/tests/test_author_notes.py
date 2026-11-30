"""Owner's plain notes become author_note experience cards without hand-written JSON."""
import contextlib
import hashlib
import importlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
notes_tool = importlib.import_module("author_notes")
sem = importlib.import_module("claim_semantics")
handoff = importlib.import_module("editorial_handoff")

HEADER = ["Автор: Тестовый автор", "Дата: 2026-11-30", "# Заметки к гайду", ""]
TEN_LINES = [
    "- Против агро не меняю дешёвых существ с провокацией, потому что они переживают ранние размены.",
    "- Если на руке нет частей комбо, меняю всю руку кроме дешёвого добора.",
    "- На 5 ходу разыгрываю двигатель колоды, если стол соперника пуст.",
    "- Против контроля сначала выкладываю двигатель, затем добор, потом комбо.",
    "- При 15 здоровья и меньше перестаю размениваться и иду в лицо, иначе соперник успевает стабилизироваться.",
    "- Когда у соперника есть массовая зачистка, не выкладываю больше трёх существ.",
    "- Против жреца ловушка — тратить зачистку на первое же мелкое существо: лучше дождаться второй волны.",
    "- Новичкам с монетой проще разыгрывать двухмановое существо на первом ходу.",
    "- Если комбо сорвалось, добиваю соперника заклинаниями урона с руки.",
    "- Держу 2 заклинания добора до 4 хода против медленных колод.",
]


class AuthorNotesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name) / "run"
        self.run_dir.mkdir()

    def write_notes(self, lines, newline="\r\n"):
        path = Path(self.tmp.name) / "notes.md"
        path.write_bytes(newline.join(lines + [""]).encode("utf-8"))
        return path

    def test_ten_lines_become_valid_author_note_cards(self):
        notes = self.write_notes(HEADER + TEN_LINES)
        result = notes_tool.import_notes(notes, self.run_dir)
        package = json.loads((self.run_dir / result["package"]).read_text(encoding="utf-8"))
        source, cards = package["source"], package["decision_cards"]
        self.assertEqual(result["cards"], 10)
        self.assertEqual(len(cards), 10)
        # Хеш файла заметок не зависит от переводов строк, как в validate_research_run.
        digest = hashlib.sha256(notes.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        self.assertEqual(source["content_sha256"], digest)
        self.assertEqual(source["source_type"], "author_note")
        self.assertTrue(source["source_id"].startswith("SRC-"))
        self.assertEqual((self.run_dir / source["snapshot_path"]).read_bytes(), notes.read_bytes())

        claims = {row["claim_id"]: row for row in package["claims"]}
        evidence = {row["evidence_id"]: row for row in package["evidence"]}
        sources = {source["source_id"]: source}
        for card in cards:
            with self.subTest(line=card["notes_line"]):
                self.assertIs(card["first_person"], True)
                self.assertEqual(card["experience_source"]["kind"], "author_note")
                # Та же проверка, что вызывают validate_research_run и editorial_handoff.
                self.assertEqual(sem.experience_errors(card, claims, evidence, sources), [])
                self.assertEqual(sem.claim_errors(claims[card["fields"]["action"]["claim_ids"][0]],
                                                  evidence, sources, required=True), [])
                # Сверка снимка и дословной цитаты из validate_research_run для author_note.
                handoff.source_proof(self.run_dir, source, card["experience_source"]["quote"])
                self.assertIn(card["experience_source"]["quote"], notes.read_text(encoding="utf-8"))

        by_line = {card["notes_line"]: card for card in cards}
        first = by_line[5]
        self.assertEqual(first["condition"], "против агро")
        self.assertEqual(first["fields"]["action"]["text"], "Не меняю дешёвых существ с провокацией")
        self.assertEqual(first["advice_form"], "prohibition")
        self.assertEqual(first["reason"].lower(), "они переживают ранние размены")
        self.assertEqual(by_line[6]["reason"], sem.NO_ADVICE_REASON)
        self.assertNotIn("reason", claims[by_line[6]["fields"]["action"]["claim_ids"][0]])
        self.assertEqual(by_line[7]["threshold"], {"value": 5, "unit": "ход"})
        self.assertEqual(by_line[8]["steps"], ["Выкладываю двигатель", "Добор", "Комбо"])
        self.assertEqual(by_line[9]["error_cost"], "Соперник успевает стабилизироваться")
        self.assertEqual(by_line[12]["audience"], "новички")
        self.assertEqual({card["advice_form"] for card in cards}, set(sem.ADVICE_FORMS))
        plan = {"profile": "constructed-guide", "chapters": [{"decision_cards": cards}]}
        self.assertEqual(sem.experience_coverage(plan, claims, evidence, sources)["missing_forms"], [])

    def test_line_without_condition_is_rejected_with_its_number(self):
        notes = self.write_notes(HEADER + TEN_LINES[:2] + ["- Всегда держу в руке дешёвый добор до конца партии."])
        with self.assertRaises(notes_tool.AuthorNotesError) as caught:
            notes_tool.import_notes(notes, self.run_dir)
        message = str(caught.exception)
        self.assertIn("строка 7: нет условия", message)
        self.assertIn("«если …»", message)
        self.assertEqual(list(self.run_dir.iterdir()), [], "отклонённые заметки ничего не пишут")

    def test_form_tags_short_lines_and_missing_metadata_are_explained(self):
        problems = []
        for lines in (["- Против агро меняю."], ["- Против агро разыгрываю существо после боя."]):
            with self.assertRaises(notes_tool.AuthorNotesError) as caught:
                notes_tool.parse_notes("\n".join(lines))
            problems.append(str(caught.exception))
        self.assertIn("строка 1: слишком коротко", problems[0])
        self.assertIn("[порог]", problems[1])
        meta, theses = notes_tool.parse_notes("- [ловушка] Против агро разыгрываю существо после боя.")
        self.assertEqual(theses[0]["advice_form"], "trap")
        self.assertEqual(theses[0]["quote"], "Против агро разыгрываю существо после боя.")
        with self.assertRaises(notes_tool.AuthorNotesError) as caught:
            notes_tool.build_package("\n".join(TEN_LINES).encode("utf-8"))
        self.assertIn("не указан автор", str(caught.exception))
        self.assertIn("ГГГГ-ММ-ДД", str(caught.exception))

    def test_connectives_negated_conditions_and_keeping_are_not_misread(self):
        # «При этом» — связка, а не условие: строка без условия отклоняется с номером строки.
        with self.assertRaises(notes_tool.AuthorNotesError) as caught:
            notes_tool.parse_notes("# Заметки\n- При этом всегда держу дешёвый добор в руке.")
        self.assertIn("строка 2: нет условия", str(caught.exception))
        _, theses = notes_tool.parse_notes("- При этом раскладе не размениваюсь и иду в лицо.")
        self.assertEqual(theses[0]["condition"], "при этом раскладе")
        # Отрицание в самом действии — запрет, даже если в условии стоит «нет».
        _, theses = notes_tool.parse_notes("- Не играю Х против агро, если у них нет зачистки.")
        self.assertEqual((theses[0]["advice_form"], theses[0]["action"]), ("prohibition", "Не играю Х"))
        self.assertEqual(theses[0]["condition"], "против агро, если у них нет зачистки")
        _, theses = notes_tool.parse_notes("- Если комбо сорвалось, добиваю соперника заклинаниями урона с руки.")
        self.assertEqual(theses[0]["advice_form"], "fallback")
        # «Держу» — что оставить, а не запрет: без другой формы строку просят пометить.
        with self.assertRaises(notes_tool.AuthorNotesError) as caught:
            notes_tool.parse_notes("- Против агро держу дешёвых существ с провокацией.")
        self.assertIn("строка 1: не удалось определить форму совета", str(caught.exception))
        self.assertIn("[запрет]", str(caught.exception))

    def test_cli_appends_ledgers_once_and_reports_errors(self):
        notes = self.write_notes(HEADER + TEN_LINES, newline="\n")
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(notes_tool.main([str(notes), "--run", str(self.run_dir), "--append"]), 0)
        self.assertEqual(json.loads(stdout.getvalue())["cards"], 10)
        for name in ("sources.jsonl", "evidence.jsonl", "claims.jsonl"):
            rows = (self.run_dir / name).read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(rows), 1 if name == "sources.jsonl" else 10, name)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(notes_tool.main([str(notes), "--run", str(self.run_dir), "--append"]), 2)
        self.assertIn("уже импортированы", stderr.getvalue())
        bad = self.write_notes(HEADER + ["- Всегда держу в руке дешёвый добор до конца партии."])
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(notes_tool.main([str(bad), "--run", str(self.run_dir)]), 2)
        self.assertIn("строка 5: нет условия", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
