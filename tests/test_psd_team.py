import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "psd" / "scripts"))

import asset_finder
import cover_qc
import photocraft_bridge


def _minimal_png(width: int, height: int, extra_tail: bytes = b"") -> bytes:
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I4sIIBBBBB", 13, b"IHDR", width, height, 8, 2, 0, 0, 0)
        + b"\x00\x00\x00\x00"
        + extra_tail
        + b"\x00\x00\x00\x00IEND\xaeB`\x82"
    )


class PSDTeamBridgeTests(unittest.TestCase):
    def test_build_cutout_steps_uses_black_fill_and_single_flip(self):
        steps = photocraft_bridge.build_cutout_steps(
            remove_colors=["#ff7744", "#ff8090"],
            fuzziness=75,
            protect_rect=(100, 120, 80, 90),
            flip_horizontal=True,
        )
        ids = [cid for cid, _ in steps]
        self.assertEqual(
            ids,
            [
                "layer.removeBackground",
                "select.colorRange",
                "select.rect",
                "select.modify.expand",
                "select.modify.feather",
                "edit.fill",
                "select.deselect",
                "edit.transform.flipHorizontal",
            ],
        )
        # Verify mask erase uses explicit black fill (never edit.clear)
        fill_params = dict(steps)["edit.fill"]
        self.assertEqual(fill_params["contents"], "black")
        self.assertEqual(fill_params["target"], "mask")
        # Verify protect rect subtracts ellipse around eyes
        rect_params = dict(steps)["select.rect"]
        self.assertEqual(rect_params["mode"], "subtract")
        self.assertTrue(rect_params["ellipse"])
        # Flip appears exactly once (linked mask flips automatically)
        self.assertEqual(ids.count("edit.transform.flipHorizontal"), 1)

    def test_validate_recipe_enforces_source_and_steps(self):
        self.assertEqual(
            photocraft_bridge.validate_recipe(
                {
                    "template": "Black_Empire_shablon.psd",
                    "steps": [{"cmd": "layer.setProps", "params": {"layer": 171, "visible": False}}],
                }
            ),
            [],
        )
        bad_both = photocraft_bridge.validate_recipe(
            {"template": "a.psd", "new": {"width": 1176, "height": 597}, "steps": [{"cmd": "select.all", "params": {}}]}
        )
        self.assertTrue(any("exactly one" in msg for msg in bad_both))
        bad_empty = photocraft_bridge.validate_recipe({"template": "a.psd", "steps": []})
        self.assertTrue(any("non-empty" in msg for msg in bad_empty))

    def test_summarize_layer_tree_flattens_nested_groups(self):
        tree = [
            {
                "id": 387,
                "name": "Элемты оформления",
                "kind": "Group",
                "visible": True,
                "effects": [{"kind": "dropShadow"}],
                "children": [
                    {
                        "id": 355,
                        "name": "Прочие значки",
                        "kind": "Group",
                        "visible": True,
                        "children": [{"id": 354, "name": "bg", "kind": "Smart Object", "visible": True}],
                    }
                ],
            }
        ]
        rows = photocraft_bridge.summarize_layer_tree(tree)
        self.assertEqual([(r["id"], r["depth"], r["has_fx"]) for r in rows], [(387, 0, True), (355, 1, False), (354, 2, False)])

    def test_build_run_argv_includes_metadata_none_and_params(self):
        argv = photocraft_bridge.build_run_argv(
            Path("photocraft-cli"),
            input_file=Path("in.psd"),
            new_spec=None,
            steps=[("layer.setProps", {"layer": 387, "visible": True})],
            out_path=Path("out.png"),
            metadata="none",
        )
        self.assertIn("--metadata", argv)
        self.assertEqual(argv[argv.index("--metadata") + 1], "none")
        self.assertEqual(argv[-2:], ["--out", "out.png"])


class PSDTeamAssetFinderTests(unittest.TestCase):
    def test_search_cards_matches_ru_en_and_id_excluding_golden_by_default(self):
        cards_ru = [
            {"id": "BE_017", "name": "Н'Зот, Гибель Сна", "type": "MINION", "set": "BE"},
            {"id": "BG37_173", "name": "Неудержимый святитель", "type": "MINION", "set": "BATTLEGROUNDS", "techLevel": 6},
            {"id": "BG37_173_G", "name": "Неудержимый святитель", "type": "MINION", "set": "BATTLEGROUNDS", "techLevel": 6},
        ]
        cards_en = [
            {"id": "BE_017", "name": "N'Zoth, Dream's End"},
            {"id": "BG37_173", "name": "Surging Sanctifier"},
        ]
        hits = asset_finder.search_cards("святитель", cards_ru, cards_en)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["id"], "BG37_173")
        self.assertEqual(hits[0]["name_en"], "Surging Sanctifier")
        self.assertTrue(hits[0]["urls"]["orig_png"].endswith("/orig/BG37_173.png"))

        hits_en = asset_finder.search_cards("Dream's End", cards_ru, cards_en)
        self.assertEqual(hits_en[0]["id"], "BE_017")

        hits_golden = asset_finder.search_cards("святитель", cards_ru, cards_en, include_golden=True)
        self.assertEqual(len(hits_golden), 2)

    def test_trim_letterbox_and_crop_board_when_pillow_available(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Create 100x100 art with 20px white sidebars left & right
            im = Image.new("RGB", (100, 100), (255, 255, 255))
            for y in range(100):
                for x in range(20, 80):
                    im.putpixel((x, y), (40, 20, 120))
            src = root / "orig.png"
            dst = root / "trimmed.png"
            im.save(src)
            size = asset_finder.trim_white_letterbox(src, dst)
            self.assertEqual(size, (60, 100))

            # Create synthetic 1920x1080 board screenshot and crop cleanly to 1176x597
            shot = root / "shot.png"
            Image.new("RGB", (1920, 1080), (90, 60, 40)).save(shot)
            board_out = root / "board.png"
            res = asset_finder.crop_board_screenshot(shot, board_out)
            self.assertEqual(res["output_size"], [1176, 597])
            with Image.open(board_out) as cropped:
                self.assertEqual(cropped.size, (1176, 597))


class PSDTeamCoverQCTests(unittest.TestCase):
    def test_cover_qc_passes_canonical_and_flags_bad_size_and_xmp_bloat(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good = root / "good.png"
            good.write_bytes(_minimal_png(1176, 597))
            res_good = cover_qc.inspect_cover(good)
            self.assertEqual(res_good["status"], "PASS")
            self.assertEqual(res_good["issues"], [])

            wrong_size = root / "wrong.png"
            wrong_size.write_bytes(_minimal_png(1280, 720))
            res_wrong = cover_qc.inspect_cover(wrong_size)
            self.assertEqual(res_wrong["status"], "FAIL")
            self.assertTrue(any(i["code"] == "non_canonical_size" for i in res_wrong["issues"]))

            bloated = root / "bloated.png"
            xmp_blob = b"<x:xmpmeta>" + (b"A" * (160 * 1024)) + b"</x:xmpmeta>"
            bloated.write_bytes(_minimal_png(1176, 597, extra_tail=xmp_blob))
            res_bloat = cover_qc.inspect_cover(bloated)
            self.assertEqual(res_bloat["status"], "FAIL")
            self.assertTrue(any(i["code"] == "xmp_metadata_bloat" for i in res_bloat["issues"]))

    def test_cover_qc_visual_telemetry_detects_warm_vs_cool_clash(self):
        try:
            from PIL import Image
            import numpy as np  # noqa: F401
        except ImportError:
            self.skipTest("Pillow/numpy not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            im = Image.new("RGB", (1176, 597))
            # Left half cold blue-purple, right half warm bright orange-gold
            for y in range(597):
                for x in range(1176):
                    im.putpixel((x, y), (40, 60, 220) if x < 588 else (245, 145, 25))
            img_path = root / "clash.jpg"
            im.save(img_path, quality=92)
            preview_path = root / "preview.jpg"
            res = cover_qc.inspect_cover(img_path, genre="deck_guide")
            self.assertEqual(res["status"], "PASS")
            self.assertIsNotNone(res["telemetry"])
            self.assertGreater(res["telemetry"]["warm_cool_clash"], 0.5)
            cover_qc.save_contact_preview(img_path, preview_path)
            self.assertTrue(preview_path.is_file())

    def test_psd_docs_enforce_battlegrounds_terminology(self):
        banned = ("племена", "племен ", "племён", "лавка", "лавку")
        for md in (ROOT / "psd").rglob("*.md"):
            text = md.read_text(encoding="utf-8").lower()
            for word in banned:
                # Only allow banned words inside explicit prohibition notes ("не используй", "без «племён»")
                if word in text:
                    self.assertTrue(
                        any(ctx in text for ctx in ("не используй", "без «", "запрет")),
                        f"Unexpected BG forbidden term {word!r} in {md}",
                    )


if __name__ == "__main__":
    unittest.main()
