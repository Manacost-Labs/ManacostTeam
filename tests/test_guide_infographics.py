import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "teams" / "guide-infographics" / "scripts" / "make_infographic.py"
sys.path.insert(0, str(SCRIPT.parent))
import make_infographic as gen  # noqa: E402

TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


class GuideInfographicsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="guide-infographics-")
        self.root = Path(self.tmp.name)
        self.art_dir = self.root / "art"
        self.art_dir.mkdir()
        for cid in (
            "ULD_003",
            "TLC_451",
            "DRG_204",
            "LOE_011",
            "BOT_913",
            "CFM_790",
            "BAR_913",
            "MAW_004",
            "TTN_924",
            "WON_139",
            "KAR_061",
            "TSC_908",
            "WW_091",
            "AV_285",
            "CATA_496",
            "ULD_717",
            "BAR_910",
            "ETC_080",
            "REV_946",
            "GDB_145",
        ):
            (self.art_dir / f"{cid}.png").write_bytes(TINY_PNG)
        self.assets_dir = gen.resolve_assets_dir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _render_and_validate(self, spec: dict) -> str:
        store = gen.AssetStore(self.assets_dir, self.art_dir, allow_fetch=False)
        svg = gen.render_spec(spec, store)
        self.assertEqual(gen.validate_svg(svg), [])
        return svg

    def test_all_four_layouts_render_valid_autonomous_svgs(self):
        specs = [
            {
                "type": "mulligan",
                "class": "warlock",
                "title": "Муллиган Рено Чернокнижника",
                "subtitle": "Основа и выбор по сопернику",
                "ribbons": [
                    {"label": "ВСЕГДА ОСТАВЛЯЕМ", "start_col": 0, "tone": "primary"},
                    {"label": "ПРОТИВ АГРЕССИИ", "start_col": 2, "tone": "accent"},
                ],
                "top_cards": [
                    {
                        "card_id": "ULD_003",
                        "cost": "2",
                        "badge": "№1",
                        "highlight": "gold",
                        "name": ["Зефрис", "Великий"],
                        "desc": ["Ответ под стол."],
                    },
                    {
                        "card_id": "TLC_451",
                        "cost": "0",
                        "badge": "№2",
                        "highlight": "gold",
                        "name": ["Проклятые", "катакомбы"],
                        "desc": ["Раскопка за 0."],
                    },
                    {
                        "card_id": "DRG_204",
                        "cost": "3",
                        "badge": "АГРО",
                        "name": ["Темные", "небеса"],
                        "desc": ["Чистит ранний стол."],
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
                "footer": {
                    "lead": "Правило:",
                    "text": "ориентируйтесь на план соперника.",
                },
            },
            {
                "type": "columns",
                "class": "shaman",
                "title": "Арсенал и приоритеты",
                "subtitle": "Три направления игры",
                "columns": [
                    {
                        "title": "УДАР ПО РУКЕ",
                        "subtitle": "Убираем комбу",
                        "tone": "primary",
                        "cards": [
                            {
                                "card_id": "BOT_913",
                                "cost": "2",
                                "name": ["Проект по", "демонологии"],
                                "desc": ["Превращает угрозу."],
                            }
                        ],
                    },
                    {
                        "title": "УДАР ПО КОЛОДЕ",
                        "subtitle": "До добора",
                        "tone": "accent",
                        "cards": [
                            {
                                "card_id": "BAR_913",
                                "cost": "1",
                                "name": "Алтарь Огня",
                                "desc": ["Сжигает 3 карты."],
                                "note": "Сжигает и свою колоду",
                            }
                        ],
                    },
                    {
                        "title": "ЗАДЕРЖКА",
                        "subtitle": "Покупаем ход",
                        "tone": "gold",
                        "cards": [
                            {
                                "card_id": "TTN_924",
                                "cost": "3",
                                "name": "Острокрыл",
                                "desc": ["Тормозит раскрутку."],
                            }
                        ],
                    },
                ],
                "takeaway": {
                    "title": "Порог 6 маны",
                    "text": "Зефрис (2) + Слово Тьмы: Гибель (4).",
                },
            },
            {
                "type": "combos",
                "class": "warlock",
                "title": "Ключевые связки и E.T.C.",
                "subtitle": "Перебор и ответы на стол",
                "left_panel": {
                    "kind": "chain",
                    "title": "ПЕРЕБОР НА 4 ХОДУ",
                    "tone": "primary",
                    "steps": [
                        {"card_id": "WON_139", "cost": "3", "name": "Ускоритель", "sub": "-2 маны"},
                        {"card_id": "KAR_061", "cost": "3", "name": "Смотритель", "sub": "5 → 3"},
                        {"card_id": "TSC_908", "cost": "1", "name": "Финли", "sub": "Смена руки"},
                    ],
                    "notes": ["• Быстрый поиск ответов в колоде из 40 карт."],
                },
                "right_panel": {
                    "kind": "pairs",
                    "title": "СВЯЗКИ ПРОТИВ СТОЛА",
                    "tone": "accent",
                    "items": [
                        {
                            "cards": [
                                {"card_id": "WW_091", "cost": "4"},
                                {"card_id": "AV_285", "cost": "3", "op": "+"},
                            ],
                            "title": "Поп'гар + Злое поветрие",
                            "desc": ["Зачистка и лечение."],
                        },
                        {
                            "cards": [
                                {"card_id": "CATA_496", "cost": "2"},
                                {"card_id": "ULD_717", "cost": "1", "op": "+"},
                                {"card_id": "BAR_910", "cost": "1", "op": "/"},
                            ],
                            "title": "Цепи + Кара / Гримуар",
                            "desc": ["Полноценное уничтожение угрозы."],
                        },
                    ],
                },
                "bottom_strip": {
                    "ribbon": "СОДЕРЖИМОЕ E.T.C.",
                    "badge_card_id": "ETC_080",
                    "cards": [
                        {
                            "card_id": "BOT_913",
                            "cost": "2",
                            "tag": "ЧАЩЕ ВСЕГО",
                            "tone": "green",
                            "name": ["Проект по", "демонологии"],
                            "desc": ["Вторая копия."],
                        },
                        {
                            "card_id": "REV_946",
                            "cost": "5",
                            "tag": "ОСТОРОЖНО",
                            "tone": "red",
                            "name": "Паровой уборщик",
                            "desc": ["Сотрет свою Симфонию."],
                        },
                        {
                            "card_id": "GDB_145",
                            "cost": "7",
                            "tag": "ЗАПАС",
                            "tone": "accent",
                            "name": "Кил'джеден",
                            "desc": ["На долгую партию."],
                        },
                    ],
                },
            },
            {
                "type": "matchups",
                "class": "warlock",
                "title": "Матчапы Рено Чернокнижника",
                "subtitle": "Шпаргалка по 2 противникам",
                "matchups": [
                    {
                        "title": "Пират Воин",
                        "opponent_class": "warrior",
                        "tag": "ВЫЖИВАНИЕ",
                        "tone": "green",
                        "desc": ["Пережить первые ходы."],
                        "key_cards": ["DRG_204", "ULD_003"],
                        "key_label": "Ключ: Небеса, Зефрис",
                    },
                    {
                        "title": "ОТК Друид",
                        "opponent_class": "druid",
                        "tag": "САМЫЙ ТЯЖЕЛЫЙ",
                        "tone": "red",
                        "desc": ["Раскрутка на 4-5 ходу."],
                        "key_cards": ["CFM_790", "BOT_913", "TTN_924"],
                        "key_label": "Ключ: Крыса, Проект, Острокрыл",
                    },
                ],
            },
        ]
        for spec in specs:
            with self.subTest(kind=spec["type"]):
                svg = self._render_and_validate(spec)
                self.assertIn('viewBox="0 0 920 ', svg)
                self.assertIn("data:image/png;base64,", svg)

    def test_every_registered_class_palette_and_icon_loads(self):
        for hs_class, palette in gen.CLASS_PALETTES.items():
            with self.subTest(hs_class=hs_class):
                svg = self._render_and_validate(
                    {
                        "type": "matchups",
                        "class": hs_class,
                        "title": f"Тест класса {hs_class}",
                        "matchups": [
                            {
                                "title": "Соперник",
                                "opponent_class": hs_class,
                                "desc": ["Короткий план."],
                                "key_cards": ["ULD_003"],
                                "key_label": "Ключ: Зефрис",
                            }
                        ],
                    }
                )
                self.assertIn(palette["primary"], svg)

    def test_validator_rejects_external_urls(self):
        bad_svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 300">'
            "<title>Bad</title>"
            '<image href="https://example.com/card.jpg" width="60" height="60"/>'
            "</svg>"
        )
        errors = gen.validate_svg(bad_svg)
        self.assertTrue(any("external" in err for err in errors))

    def test_cli_fails_cleanly_on_missing_art_without_traceback(self):
        spec_path = self.root / "missing.json"
        spec_path.write_text(
            json.dumps(
                {
                    "type": "matchups",
                    "class": "warlock",
                    "title": "Нет арта",
                    "matchups": [
                        {
                            "title": "Тест",
                            "opponent_class": "mage",
                            "desc": ["План."],
                            "key_cards": ["NONEXISTENT_999"],
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        out = self.root / "out.svg"
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(spec_path),
                "-o",
                str(out),
                "--art-dir",
                str(self.art_dir),
                "--no-fetch",
                "--validate",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
