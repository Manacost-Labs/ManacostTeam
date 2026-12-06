import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "teams" / "article-titles" / "scripts" / "title_check.py"
SEO_SCRIPT = ROOT / "teams" / "article-seo" / "scripts" / "seo_check.py"
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(0, str(SEO_SCRIPT.parent))

import seo_check  # noqa: E402
import title_check  # noqa: E402


def checks_map(report: dict) -> dict[str, dict]:
    return {item["id"]: item for item in report["checks"]}


class TitleWidthAndParityTests(unittest.TestCase):
    def test_title_width_matches_article_seo_exactly(self):
        samples = [
            "Масса урона за один ход — гайд на Берн Мага от TrueBench",
            "Три бога к 4 ходу — обзор Н'Зот Разбойника в Вольном",
            "Лучший первый ход на Полях сражений: тир-лист 1-х дропов",
            "APM-механизмы — самая требовательная к рукам стратегия Полей сражений",
        ]
        for text in samples:
            with self.subTest(text=text):
                self.assertEqual(title_check.title_width(text), seo_check.title_width(text))


class PrimePairChecksTests(unittest.TestCase):
    def test_prime_flagship_pair_passes_cleanly(self):
        report = title_check.evaluate_pair(
            "Три бога к 4 ходу — обзор Н'Зот Разбойника в Вольном",
            "Знакомьтесь с безумной комбо-колодой Вольного, способной призвать сразу трех Н'Зотов уже на 3-4 ходу. Разбираем сборку, муллиган и тонкости зеркального матча.",
            genre="deck_guide",
            keyword="Н'Зот Разбойник",
            seo_title="Н'Зот Разбойник в Вольном: три бога к 4 ходу — обзор",
        )
        self.assertEqual(report["summary"]["verdict"], "pass")
        self.assertEqual(report["summary"]["red"], 0)
        self.assertEqual(report["summary"]["orange"], 0)
        self.assertIn("mechanic_number", report["hooks"])
        self.assertLess(report["metrics"]["overlap_pct"], 45.0)

    def test_red_blockers_caught_deterministically(self):
        report = title_check.evaluate_pair(
            "Гайд на Берн Мага<br> про все на.",
            "Простое описание колоды Мага на заклинаниях для всех желающих поиграть в новом сезоне.",
            genre="deck_guide",
            seo_title="Очень длинный поисковый заголовок который совершенно точно не поместится в 580 пикселей выдачи IndexPilot",
        )
        by_id = checks_map(report)
        self.assertEqual(by_id["no_html_or_artifacts"]["status"], "red")
        self.assertEqual(by_id["no_trailing_period"]["status"], "red")
        self.assertEqual(by_id["guide_preposition"]["status"], "red")
        self.assertEqual(by_id["seo_title_width"]["status"], "red")
        self.assertEqual(report["summary"]["verdict"], "fail")

    def test_truncated_end_and_soft_hyphen_are_red(self):
        report = title_check.evaluate_pair(
            f"Лучшие тир-1 суще\u00adства на",
            "Разбираем существ 1-го уровня таверны в 15-м сезоне Полей сражений: кого покупать, а кого пропустить.",
            genre="tierlist_rating",
            mode="battlegrounds",
        )
        by_id = checks_map(report)
        self.assertEqual(by_id["no_html_or_artifacts"]["status"], "red")
        self.assertEqual(by_id["no_truncated_end"]["status"], "red")

    def test_bg_terminology_blocks_tribe_race_shop_and_board(self):
        report = title_check.evaluate_pair(
            "Лучшее племя в лавке на Полях Сражений",
            "Разбираем сильнейшие расы и доску для раскачки таверны в новом патче Полей сражений.",
            genre="bg_guide",
        )
        by_id = checks_map(report)
        self.assertEqual(by_id["bg_terminology"]["status"], "red")
        msg = by_id["bg_terminology"]["message"]
        for expected in ("племя", "раса", "лавка", "доска", "раскачка таверны"):
            self.assertIn(expected, msg)
        self.assertEqual(by_id["mode_capitalization"]["status"], "orange")

    def test_typography_caps_yo_archetype_hyphen_and_wild_case(self):
        report = title_check.evaluate_pair(
            "Квест-маг - ОГРОМНЫЕ Цифры Урона в вольном",
            "В данной статье речь пойдёт о Квест-маге с огромным потенциалом в вольном формате.",
            genre="deck_guide",
        )
        by_id = checks_map(report)
        self.assertEqual(by_id["dash_typography"]["status"], "orange")
        self.assertEqual(by_id["no_all_caps_clickbait"]["status"], "orange")
        self.assertEqual(by_id["no_yo_editorial"]["status"], "orange")
        self.assertEqual(by_id["archetype_hyphen"]["status"], "orange")
        self.assertEqual(by_id["mode_capitalization"]["status"], "orange")
        self.assertEqual(by_id["subtitle_no_cliche"]["status"], "orange")

    def test_subtitle_tautology_is_flagged_while_complementary_passes(self):
        dup = title_check.evaluate_pair(
            "Гайд по Н'Зоту — тир-1 герой Полей сражений",
            "Н'Зот — тир-1 герой Полей сражений. Разбираемся, как правильно играть этим персонажем.",
            genre="bg_guide",
        )
        self.assertEqual(checks_map(dup)["subtitle_adds_value"]["status"], "orange")

        good = title_check.evaluate_pair(
            "APM-механизмы — самая требовательная к рукам стратегия Полей сражений",
            "Механизмы через Притягательного битбоксера растут до десятков тысяч статов, но только если вы успеваете за таймером. Разбираем, как собрать стол в патче 37.0.2.",
            genre="bg_guide",
        )
        self.assertEqual(checks_map(good)["subtitle_adds_value"]["status"], "green")

    def test_indexpilot_guide_collision_and_claim_honesty(self):
        report = title_check.evaluate_pair(
            "Квест Шаман — лучшая тир-1 колода после нерфов",
            "Разбираем сборки, порядок ходов и сложные решения для тех, кто хочет подняться по рейтингу прямо сейчас.",
            genre="deck_guide",
            has_data_proof=False,
        )
        by_id = checks_map(report)
        self.assertEqual(by_id["indexpilot_type_collision"]["status"], "orange")
        self.assertEqual(by_id["claim_honesty"]["status"], "orange")

        backed = title_check.evaluate_pair(
            "Квест Шаман — лучшая колода недели",
            "По данным HSReplay архетип держит 58% побед на отрезке Алмаз–Легенда. Разбираем сборки и ключевые ходы.",
            genre="deck_guide",
            article_text="По данным HSReplay за 12 000 партий колода показывает 58% винрейт.",
        )
        self.assertEqual(checks_map(backed)["claim_honesty"]["status"], "info")

    def test_all_curated_anti_patterns_are_caught(self):
        bank = title_check.load_examples_bank()
        self.assertGreaterEqual(len(bank["examples"]), 85)
        self.assertEqual(len(bank["anti_patterns"]), 10)
        self.assertEqual(len(bank["editorial_rewrites"]), 18)
        self.assertEqual(len(bank["expansion_phases"]), 8)
        for ap in bank["anti_patterns"]:
            genre = "bg_guide" if "Полей сражений" in ap["bad_title"] else "deck_guide"
            if "Мета-отчет" in ap["bad_title"]:
                genre = "meta_report"
            elif "Тизер патча" in ap["bad_title"]:
                genre = "patch_balance"
            elif "новых карт" in ap["bad_title"]:
                genre = "card_reveal"
            report = title_check.evaluate_pair(
                ap["bad_title"],
                ap["bad_subtitle"],
                genre=genre,
                has_data_proof=False if ap["id"] == "unbacked_superlative" else None,
            )
            self.assertGreater(
                report["summary"]["red"] + report["summary"]["orange"],
                0,
                f"Anti-pattern {ap['id']} was not flagged",
            )

    def test_deep_forensic_checks_card_reveal_oznakomtes_hero_and_s1_balance(self):
        dry_reveal = title_check.evaluate_pair(
            "(17.09 22:00) 10 новых карт дополнения Темная Империя",
            "Анонс новых карт дополнения Темная Империя от 17 сентября.",
            genre="card_reveal",
        )
        self.assertEqual(checks_map(dry_reveal)["card_reveal_specificity"]["status"], "orange")

        strong_reveal = title_check.evaluate_pair(
            "Клинок Ксал'атат, массовый рывок и немота за 1 ману — анонсы Темной Империи",
            "Разработчики показали свежую порцию карт для классов. Разбираем главные синергии и какие старые архетипы вернутся в мету.",
            genre="card_reveal",
        )
        self.assertNotIn("card_reveal_specificity", checks_map(strong_reveal))
        self.assertEqual(strong_reveal["lead_style"], "hook_first")

        hero_meta = title_check.evaluate_pair(
            "Гаррош прокладывает путь Огнем. Мета-отчет Vicious Syndicate #347",
            "Воин снова врывается в мету КАТАКЛИЗМА, подвинув прежних лидеров. Что именно придумал класс — разбираем в свежем отчете.",
            genre="meta_report",
        )
        self.assertIn("hero_personification", hero_meta["hooks"])
        self.assertEqual(hero_meta["lead_style"], "hook_first")
        self.assertGreater(hero_meta["metrics"]["s1_chars"], 0)
        self.assertGreater(hero_meta["metrics"]["s2_chars"], 0)

        oznak = title_check.evaluate_pair(
            "Мета-отчет по Полям сражений #7",
            "Ознакомьтесь с лучшими стратегиями 13-го сезона и узнайте, как побеждать в текущей мете Полей сражений.",
            genre="meta_report",
        )
        self.assertEqual(checks_map(oznak)["subtitle_no_cliche"]["status"], "orange")
        self.assertIn("Ознакомьтесь", checks_map(oznak)["subtitle_no_cliche"]["message"])

        bloated_s1 = title_check.evaluate_pair(
            "Гайд по Радужному Рыцарю смерти — топ-10 Легенды",
            "Радужный Рыцарь смерти долгое время оставался в тени более агрессивных сборок, но после последнего патча неожиданно стал одной из самых универсальных и популярных колод Стандарта. Разбираем муллиган.",
            genre="deck_guide",
        )
        self.assertEqual(checks_map(bloated_s1)["subtitle_rhythm"]["status"], "orange")


class PackAndSubheadingsTests(unittest.TestCase):
    def test_candidate_pack_ranks_clean_prime_variant_first(self):
        pack = {
            "genre": "deck_guide",
            "mode": "wild",
            "keyword": "Н'Зот Разбойник",
            "candidates": [
                {
                    "label": "Слабый вариант",
                    "title": "Гайд на Н'Зот Разбойника.",
                    "subtitle": "В данной статье речь пойдет о колоде.",
                },
                {
                    "label": "Хук-механика",
                    "title": "Три бога к 4 ходу — обзор Н'Зот Разбойника в Вольном",
                    "subtitle": "Знакомьтесь с безумной комбо-колодой Вольного, способной призвать сразу трех Н'Зотов уже на 3-4 ходу. Разбираем сборку и зеркальный матч.",
                    "seo_title": "Н'Зот Разбойник в Вольном: три бога к 4 ходу — обзор",
                },
                {
                    "label": "Боль-вопрос",
                    "title": "Н'Зот Разбойник в Вольном: как сломать медленные колоды",
                    "subtitle": "Устали от затяжных контроль-матчей? Эта комбо-сборка выставляет волну предсмертных хрипов уже к 4 ходу и закрывает партию до зачисток.",
                    "seo_title": "Н'Зот Разбойник в Вольном: гайд по комбо-колоде",
                },
            ],
            "subheadings": [
                "Как работает колода",
                "Сборка и код колоды",
                "Муллиган",
                "План игры и ранние ходы",
                "Матчапы против лидеров Вольного",
                "Замены и бюджетные опции",
            ],
        }
        report = title_check.evaluate_pack(pack)
        self.assertIn(report["recommended"], {"Хук-механика", "Боль-вопрос"})
        self.assertEqual(report["candidates"][-1]["label"], "Слабый вариант")
        self.assertEqual(report["candidates"][0]["summary"]["verdict"], "pass")
        self.assertEqual(report["summary"]["verdict"], "pass")
        self.assertEqual(report["subheadings"]["summary"]["red"], 0)
        self.assertEqual(report["subheadings"]["summary"]["orange"], 0)

    def test_subheadings_catch_h1_generic_names_and_missing_sections(self):
        sub = title_check.evaluate_subheadings(
            [(1, "Лишний H1"), (2, "Введение"), (2, "Муллиган"), (2, "Заключение")],
            genre="deck_guide",
        )
        by_id = checks_map(sub)
        self.assertEqual(by_id["subheadings_no_h1"]["status"], "red")
        self.assertEqual(by_id["subheadings_specific"]["status"], "orange")
        self.assertEqual(by_id["subheadings_seo_sections"]["status"], "orange")
        self.assertIn("Замены", by_id["subheadings_seo_sections"]["message"])


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-S", str(SCRIPT), *map(str, args)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )

    def test_cli_examples_benchmarks_and_card_modes(self):
        bench = self.run_cli("--benchmarks")
        self.assertEqual(bench.returncode, 0, bench.stderr)
        data = json.loads(bench.stdout)
        self.assertEqual(data["total_articles"], 8342)

        ex = self.run_cli("--examples", "--genre", "bg_guide", "--limit", "4")
        self.assertEqual(ex.returncode, 0, ex.stderr)
        items = json.loads(ex.stdout)
        self.assertEqual(len(items), 4)
        self.assertTrue(all(x["genre"] == "bg_guide" for x in items))

        w = self.run_cli("--title-width", "Масса урона за один ход — гайд на Берн Мага от TrueBench")
        self.assertEqual(w.returncode, 0, w.stderr)
        self.assertEqual(w.stdout.strip(), "557")

        rew = self.run_cli("--rewrites", "--transform", "topic_to_number", "--limit", "5")
        self.assertEqual(rew.returncode, 0, rew.stderr)
        rew_items = json.loads(rew.stdout)
        self.assertEqual(len(rew_items), 3)
        self.assertTrue(all(x["transform"] == "topic_to_number" for x in rew_items))

        ph = self.run_cli("--phase", "6", "--card")
        self.assertEqual(ph.returncode, 0, ph.stderr)
        self.assertIn("Фаза 6:", ph.stdout)

        bad_ph = self.run_cli("--phase", "99")
        self.assertEqual(bad_ph.returncode, 2)
        self.assertNotIn("Traceback", bad_ph.stderr)

    def test_cli_candidates_and_invalid_inputs_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root / "bad.json"
            bad.write_text("{broken", encoding="utf-8")
            proc = self.run_cli("--candidates", bad)
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn("Traceback", proc.stderr)

            good = root / "candidates.json"
            good.write_text(
                json.dumps(
                    {
                        "genre": "meta_report",
                        "candidates": [
                            {
                                "label": "Сюжет",
                                "title": "Древний бог пал — да здравствуют вепри! Мета-отчет Вольного",
                                "subtitle": "Пока Разбойники хоронят Древнего бога, свиньи уже делят легенду. Разбираем, почему вепри заняли трон и чем отвечать новому стаду.",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            ok = self.run_cli("--candidates", good, "--card")
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertIn("фаворит: Сюжет", ok.stdout)


if __name__ == "__main__":
    unittest.main()
