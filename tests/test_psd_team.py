import json
import sqlite3
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "psd" / "scripts"))

import asset_finder
import cover_qc
import cover_templates
import hs_client_assets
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

    def test_clean_cutout_alpha_prunes_detached_islands_and_decontaminates_fringe(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            im = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
            # Main purple subject block (40x40 = 1600 px)
            for y in range(20, 60):
                for x in range(20, 60):
                    im.putpixel((x, y), (110, 40, 180, 255))
            # Pink background fringe along right border (semi-transparent)
            for y in range(22, 58):
                im.putpixel((60, y), (255, 110, 130, 140))
            # Detached red lava island in corner (4x4 = 16 px < 1.5% of 1600)
            for y in range(2, 6):
                for x in range(2, 6):
                    im.putpixel((x, y), (240, 60, 40, 255))
            cut = root / "cut.png"
            im.save(cut)
            stats = photocraft_bridge.clean_cutout_alpha(
                cut, min_island_ratio=0.02, erode_px=0, decontaminate=True
            )
            self.assertEqual(stats["islands_removed"], 1)
            self.assertGreater(stats["decontaminated_pixels"], 0)
            with Image.open(cut) as cleaned:
                # Corner lava island is completely transparent now
                self.assertEqual(cleaned.getpixel((3, 3))[3], 0)
                # Fringe pixel took interior purple hue instead of bright pink
                fringe_px = cleaned.getpixel((60, 40))
                self.assertLess(fringe_px[0], 150)
                self.assertGreater(fringe_px[2], 140)
            qc = root / "qc.jpg"
            photocraft_bridge.save_cutout_qc_sheet(cut, qc)
            self.assertTrue(qc.is_file())

    def test_build_card_fan_image_produces_transparent_canvas_with_optical_zoom(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            card = root / "card.png"
            Image.new("RGBA", (100, 140), (40, 120, 220, 255)).save(card)
            spec = {
                "width": 400,
                "height": 300,
                "lens_center": [200, 150],
                "cards": [
                    {"path": str(card), "x": 150, "y": 150, "angle": 10, "height": 120},
                    {"path": str(card), "x": 250, "y": 150, "angle": -10, "height": 120},
                ],
            }
            outer = photocraft_bridge.build_card_fan_image(spec, scale_mult=1.0)
            inner = photocraft_bridge.build_card_fan_image(spec, scale_mult=1.05)
            self.assertEqual(outer.size, (400, 300))
            self.assertEqual(inner.size, (400, 300))
            self.assertEqual(outer.getpixel((0, 0))[3], 0)
            self.assertGreater(outer.getpixel((150, 150))[3], 200)

    def test_build_torn_parchment_overlay_and_slice_vfx_cell(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Procedural torn parchment with curved claw rips & glow
            torn = photocraft_bridge.build_torn_parchment_overlay(
                width=300,
                height=160,
                hole_rx=90.0,
                hole_ry=55.0,
                claw_rips=True,
                glow_color="#38bdf8",
                seed=7,
            )
            self.assertEqual(torn.size, (300, 160))
            self.assertEqual(torn.mode, "RGBA")
            # Corner stays opaque parchment; center of torn hole stays transparent
            self.assertEqual(torn.getpixel((5, 5))[3], 255)
            self.assertLess(torn.getpixel((150, 84))[3], 15)

            # 2. Slice single cell from a 3x2 VFX sprite sheet with tint & luma-to-alpha
            sheet = Image.new("RGB", (60, 40), (0, 0, 0))
            for y in range(25, 35):
                for x in range(24, 36):
                    sheet.putpixel((x, y), (220, 220, 220))
            src = root / "vfx_sheet.png"
            out = root / "vfx_cell.png"
            sheet.save(src)
            res = photocraft_bridge.slice_vfx_cell(
                src, out, cols=3, rows=2, col=1, row=1, tint_color="#38bdf8", luma_to_alpha=True
            )
            self.assertEqual(res["cell"], [1, 1])
            self.assertEqual(res["size"], [12, 10])
            with Image.open(out) as cell:
                self.assertEqual(cell.mode, "RGBA")
                self.assertGreater(cell.getpixel((6, 5))[3], 200)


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
        self.assertTrue(hits[0]["urls"]["render_bgs_ru_png"].endswith("/bgs/latest/ruRU/512x/BG37_173.png"))

        hits_en = asset_finder.search_cards("Dream's End", cards_ru, cards_en)
        self.assertEqual(hits_en[0]["id"], "BE_017")

        hits_golden = asset_finder.search_cards("святитель", cards_ru, cards_en, include_golden=True)
        self.assertEqual(len(hits_golden), 2)

        # --bg-pool-only + --race filters strictly to active live-season Battlegrounds pool cards
        pool_cards = [
            {"id": "BG37_510", "name": "Безжалостный страж", "type": "MINION", "techLevel": 6, "races": ["ABERRATION"], "isBattlegroundsPoolMinion": True},
            {"id": "BGS_036", "name": "Бритвосмерт", "type": "MINION", "techLevel": 5, "races": ["DRAGON"], "isBattlegroundsPoolMinion": False},
        ]
        live_hits = asset_finder.search_cards("*", pool_cards, bg_pool_only=True, race="ABERRATION")
        self.assertEqual([h["id"] for h in live_hits], ["BG37_510"])
        self.assertTrue(live_hits[0]["in_bg_pool"])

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
            import numpy as np
        except ImportError:
            self.skipTest("Pillow/numpy not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Detailed textured warm-vs-cool composition (left cold blue-purple, right warm orange-gold, crisp 4:4:4)
            yy, xx = np.mgrid[0:597, 0:1176]
            stripe = (((xx // 14) + (yy // 14)) % 2).astype(np.uint8)
            arr = np.zeros((597, 1176, 3), dtype=np.uint8)
            left_m = xx < 588
            arr[left_m & (stripe == 0)] = (34, 52, 224)
            arr[left_m & (stripe == 1)] = (66, 132, 248)
            arr[(~left_m) & (stripe == 0)] = (242, 138, 22)
            arr[(~left_m) & (stripe == 1)] = (255, 206, 58)
            im = Image.fromarray(arr, mode="RGB")
            img_path = root / "clash.jpg"
            im.save(img_path, quality=95, subsampling=0)
            preview_path = root / "preview.jpg"
            res = cover_qc.inspect_cover(img_path, genre="deck_guide")
            self.assertEqual(res["status"], "PASS", res["issues"])
            self.assertEqual(res["subsampling"], "4:4:4")
            self.assertIsNotNone(res["telemetry"])
            self.assertGreater(res["telemetry"]["warm_cool_clash"], 0.5)
            self.assertGreater(res["telemetry"]["sharpness_score"], 4.5)
            self.assertEqual(res["telemetry"]["dead_space_ratio"], 0.0)
            cover_qc.save_contact_preview(img_path, preview_path)
            self.assertTrue(preview_path.is_file())

    def test_cover_qc_audits_gamma_chroma_void_watermarks_double_frame_and_stale_season(self):
        try:
            from PIL import Image
            import numpy as np
        except ImportError:
            self.skipTest("Pillow/numpy not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Flat blurry 4:2:0 cover triggers chroma_subsampling_420, blurry_cover_detail, excessive_empty_void
            flat = Image.new("RGB", (1176, 597), (140, 142, 146))
            flat_jpg = root / "flat_420.jpg"
            flat.save(flat_jpg, quality=85, subsampling=2)
            res_flat = cover_qc.inspect_cover(flat_jpg, genre="battlegrounds")
            codes_flat = {i["code"] for i in res_flat["issues"]}
            self.assertIn("chroma_subsampling_420", codes_flat)
            self.assertIn("blurry_cover_detail", codes_flat)
            self.assertIn("excessive_empty_void", codes_flat)

            # 2. Vivid high-contrast HD sources (>=1600px) vs milky washed-out cover + bad spec options
            yy, xx = np.mgrid[0:1600, 0:1600]
            src_arr = np.zeros((1600, 1600, 3), dtype=np.uint8)
            src_arr[(yy // 40) % 2 == 0] = (10, 8, 14)
            src_arr[(yy // 40) % 2 == 1] = (240, 110, 18)
            vivid_src = root / "02_dragons_persistent_poet_BG29_813.jpg"
            Image.fromarray(src_arr, mode="RGB").save(vivid_src, quality=95, subsampling=0)
            stale_src = root / "BaconLobby_Keyart_Duos_4K.png"
            Image.fromarray(src_arr[:1200, :1200], mode="RGB").save(stale_src)
            low_src = root / "low_card.png"
            Image.fromarray(src_arr[:512, :512], mode="RGB").save(low_src)

            milky_cover = root / "milky.jpg"
            Image.new("RGB", (1176, 597), (128, 126, 130)).save(milky_cover, quality=95, subsampling=0)
            bad_spec = root / "bad.json"
            bad_spec.write_text(
                json.dumps(
                    {
                        "chrome": {"mode": "battlegrounds", "shadow_opacity": 0.35},
                        "slots": {
                            "center": {"path": str(vivid_src), "contrast": 1.25},
                            "left": {"path": str(stale_src)},
                            "right": {"path": str(low_src)},
                        },
                        "options": {"gold_frame": True, "upscale": "off"},
                    }
                ),
                encoding="utf-8",
            )
            res_spec = cover_qc.inspect_cover(milky_cover, genre="battlegrounds", spec_path=bad_spec)
            codes_spec = {i["code"] for i in res_spec["issues"]}
            self.assertIn("heavy_bottom_veil", codes_spec)
            self.assertIn("double_inner_frame", codes_spec)
            self.assertIn("gamma_override_tamper", codes_spec)
            self.assertIn("potential_watermark_uncropped", codes_spec)
            self.assertIn("stale_season_keyart", codes_spec)
            self.assertIn("mixed_res_blur_contrast", codes_spec)
            self.assertIn("milky_veil_detected", codes_spec)
            self.assertIn("gamma_saturation_drop", codes_spec)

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


class PSDTeamClientAssetsTests(unittest.TestCase):
    def test_detect_unity_version_and_alpha_mode_classification(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / "Hearthstone"
            cfg = game / "Hearthstone_Data" / "globalgamemanagers"
            cfg.parent.mkdir(parents=True)
            cfg.write_bytes(b"\x00\x00\x00\x14header6000.3.25f1\x00rest")
            self.assertEqual(hs_client_assets.detect_unity_version(game), "6000.3.25f1")

        self.assertEqual(hs_client_assets.classify_alpha_extrema("RGB", None), "none")
        self.assertEqual(hs_client_assets.classify_alpha_extrema("RGBA", 255, 255), "none")
        self.assertEqual(hs_client_assets.classify_alpha_extrema("RGBA", 14, 255), "mask")
        self.assertEqual(hs_client_assets.classify_alpha_extrema("RGBA", 0, 255), "transparent")

    def test_search_index_db_and_scan_csv_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / "Data" / "Win"
            data_dir.mkdir(parents=True)
            (data_dir / "initial_base_global-8411aad9-texture-36.unity3d").write_bytes(b"stub")

            db_path = root / "index.db"
            con = sqlite3.connect(str(db_path))
            con.execute("CREATE TABLE bundles (id INTEGER PRIMARY KEY, name TEXT, grp TEXT, path TEXT, size INTEGER, n INTEGER)")
            con.execute("CREATE TABLE assets (bundle_id INTEGER, path_id INTEGER, type TEXT, name TEXT, w INTEGER, h INTEGER)")
            con.execute("INSERT INTO bundles VALUES (1, 'initial_base_global-8411aad9-texture-36.unity3d', 'initial', '', 100, 2)")
            con.execute("INSERT INTO bundles VALUES (2, 'old_missing.unity3d', 'old', '', 50, 1)")
            con.execute("INSERT INTO assets VALUES (1, 8937724206786233024, 'Sprite', 'Talking_Heads_YSHAARJ', 1024, 1024)")
            con.execute("INSERT INTO assets VALUES (1, -71580697367752758, 'Texture2D', '37-2_ChapterArt_01-YShaarj', 1024, 820)")
            con.execute("INSERT INTO assets VALUES (2, 111, 'Texture2D', 'Tiny_YShaarj_Icon', 64, 64)")
            con.commit()
            con.close()

            hits = hs_client_assets.search_index_db(
                db_path,
                query="YSHAARJ",
                min_size=512,
                data_dir=data_dir,
            )
            self.assertEqual(len(hits), 2)
            self.assertEqual(hits[0]["name"], "37-2_ChapterArt_01-YShaarj")
            self.assertTrue(hits[0]["on_disk"])
            self.assertEqual(hits[1]["name"], "Talking_Heads_YSHAARJ")

            csv_path = root / "index.csv"
            csv_path.write_text(
                "bundle,type,name,path_id\n"
                "initial_base_global-8411aad9-texture-36.unity3d,Sprite,Talking_Heads_YSHAARJ,8937724206786233024\n"
                "initial_base_global-8411aad9-texture-36.unity3d,MonoBehaviour,SomeController,12345\n",
                encoding="utf-8",
            )
            csv_hits = hs_client_assets.search_scan_csv(csv_path, query="Talking_Heads", data_dir=data_dir)
            self.assertEqual(len(csv_hits), 1)
            self.assertEqual(csv_hits[0]["type"], "Sprite")
            self.assertTrue(csv_hits[0]["on_disk"])

    def test_combine_split_mask_atlas_builds_clean_rgba(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 40x40 atlas: top-left 20x20 purple icon RGB, top-right 20x20 inverted mask (black center = opaque)
            atlas = Image.new("RGB", (40, 40), (255, 255, 255))
            for y in range(20):
                for x in range(20):
                    atlas.putpixel((x, y), (160, 40, 210))
            for y in range(4, 16):
                for x in range(24, 36):
                    atlas.putpixel((x, y), (0, 0, 0))
            src = root / "atlas.png"
            out = root / "shield.png"
            atlas.save(src)
            res = hs_client_assets.combine_split_mask_atlas(src, out, quadrant="top", trim_alpha=True)
            self.assertEqual(res["size"], [12, 12])
            with Image.open(out) as rgba:
                self.assertEqual(rgba.mode, "RGBA")
                self.assertEqual(rgba.getpixel((6, 6)), (160, 40, 210, 255))


class StorefrontTemplateTests(unittest.TestCase):
    def test_square_presets(self):
        presets = ROOT / "psd" / "templates" / "storefront"
        for layout, slots in (("vs", {"left", "center", "right"}), ("guide", {"left", "right"})):
            with self.subTest(layout=layout):
                spec = json.loads((presets / f"{layout}.json").read_text(encoding="utf-8"))
                self.assertEqual(spec["layout"], layout)
                self.assertEqual(set(spec["art"]), slots)
                self.assertEqual(spec["font"], "HSDisplay.otf")
                if layout == "vs":
                    self.assertGreater(spec["issue"], 0)
                    self.assertEqual(spec["chrome"], "vs.png")
                else:
                    self.assertIn(len(spec["title"]), (1, 2))
                base = spec["art"].get("center", spec["art"]["right"])
                self.assertLessEqual(base["x"], 0)
                self.assertGreaterEqual(base["x"] + base["width"], 1200)
                for slot in spec["art"].values():
                    self.assertLessEqual(slot["y"], 0)
                    self.assertFalse(Path(slot["file"]).is_absolute())


class PSDTeamCoverTemplatesTests(unittest.TestCase):
    def test_all_eleven_starter_templates_exist_and_parse(self):
        tdir = cover_templates.find_templates_dir()
        self.assertTrue(tdir.is_dir(), str(tdir))
        self.assertEqual(len(cover_templates.TEMPLATE_CATALOG), 12)
        for tid, info in cover_templates.TEMPLATE_CATALOG.items():
            path = tdir / info["file"]
            self.assertTrue(path.is_file(), f"Missing starter template {path}")
            spec = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(spec["template_type"], tid)
            self.assertIn("slots", spec)
            self.assertIn("chrome", spec)

    def test_chrome_presets_preserve_bg_crown_and_support_vip_wild_class(self):
        bg_steps = cover_templates._chrome_steps({"chrome": {"mode": "battlegrounds"}})
        self.assertIn(354, bg_steps[1]["params"]["layers"])
        self.assertIn(389, bg_steps[1]["params"]["layers"])
        self.assertIn(391, bg_steps[0]["params"]["layers"])

        vip_wild = cover_templates._chrome_steps(
            {"chrome": {"mode": "vip-battlegrounds", "wild": True, "class_layer": 374, "flag_layer": 321}}
        )
        self.assertIn(391, vip_wild[1]["params"]["layers"])
        self.assertIn(307, vip_wild[1]["params"]["layers"])
        self.assertIn(374, vip_wild[1]["params"]["layers"])
        self.assertIn(321, vip_wild[1]["params"]["layers"])
        self.assertNotIn(307, vip_wild[0]["params"]["layers"])

    def test_all_eleven_templates_prepare_valid_recipes_and_1176x597_layers(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Synthetic portrait art with white sidebars (tests _trim_white_bars without numpy)
            def make_art(name: str, rgb: tuple[int, int, int]) -> str:
                im = Image.new("RGB", (96, 96), (255, 255, 255))
                for y in range(6, 90):
                    for x in range(14, 82):
                        im.putpixel((x, y), rgb)
                p = root / name
                im.save(p)
                return str(p)

            def make_cutout(name: str, rgb: tuple[int, int, int]) -> str:
                im = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
                for y in range(12, 88):
                    for x in range(18, 78):
                        im.putpixel((x, y), (*rgb, 255))
                p = root / name
                im.save(p)
                return str(p)

            art_a = make_art("a.png", (210, 90, 40))
            art_b = make_art("b.png", (40, 140, 220))
            art_c = make_art("c.png", (150, 60, 210))
            art_d = make_art("d.png", (60, 190, 95))
            art_e = make_art("e.png", (220, 180, 50))
            cut_a = make_cutout("cut_a.png", (210, 120, 40))
            cut_b = make_cutout("cut_b.png", (40, 160, 210))
            cut_c = make_cutout("cut_c.png", (165, 65, 215))
            bg_p = make_art("bg.png", (28, 36, 62))
            parch_p = make_art("parch.png", (215, 190, 145))
            gear_p = root / "gear.png"
            Image.new("RGBA", (64, 64), (175, 130, 65, 255)).save(gear_p)

            cases = {
                "torn-parchment": {"bg": bg_p, "center": art_a, "left": art_b, "right": art_c, "parchment": parch_p, "gear": str(gear_p)},
                "winged-v": {"center": art_a, "center_sky": art_b, "top_left": art_b, "bottom_left": art_c, "top_right": art_d, "bottom_right": art_e},
                "shattered-breach": {"center": art_a, "center_bottom_wave": art_e, "top_left": art_b, "bottom_left": art_c, "top_right": art_d, "bottom_right": art_e},
                "quad-portal": {"portal": art_a, "top_left": art_b, "bottom_left": art_c, "top_right": art_d, "bottom_right": art_e},
                "diagonal-clash": {"left": art_a, "right": art_b},
                "triptych-banners": {"center": art_a, "left": art_b, "right": art_c, "bg": bg_p},
                "arcane-astrolabe": {"center": art_a, "left": art_b, "right": art_c, "bg": bg_p, "gear": str(gear_p)},
                "tavern-wanted": {"center": art_a, "left": art_b, "right": art_c, "parchment": parch_p},
                "prism-shards": {"center": art_a, "top_left": art_b, "bottom_left": art_c, "top_right": art_d, "bottom_right": art_e, "bg": bg_p},
                "cutout-diorama": {"bg": bg_p, "center": cut_a, "left": cut_b, "right": cut_c, "back_left": cut_a},
                "speech-hero": {"bg": bg_p, "hero": cut_a, "flank_left": cut_b, "flank_right": cut_c},
                "anchor-chains": {"center": {"path": art_a, "headroom_ratio": 0.12}, "left": art_b, "right": art_c},
            }
            self.assertEqual(set(cases), set(cover_templates.TEMPLATE_CATALOG))

            for tid, slots in cases.items():
                work = root / f"work_{tid}"
                spec = {
                    "template_type": tid,
                    "genre": "battlegrounds",
                    "chrome": {"mode": "battlegrounds"},
                    "slots": slots,
                }
                recipe = cover_templates.prepare_template_recipe(
                    spec, base_dir=root, work_dir=work, upscale="off"
                )
                self.assertEqual(recipe["template_type"], tid)
                self.assertEqual(recipe["canvas"], [1176, 597])
                self.assertEqual(photocraft_bridge.validate_recipe(recipe), [])
                placed = [s["params"]["path"] for s in recipe["steps"] if s["cmd"] == "file.placeEmbedded"]
                self.assertGreaterEqual(len(placed), 1, tid)
                for img_path in placed:
                    with Image.open(img_path) as out_im:
                        self.assertEqual(out_im.mode, "RGBA", tid)
                        if tid != "quad-portal" or "portal" not in Path(img_path).name:
                            self.assertEqual(out_im.size, (1176, 597), f"{tid}: {img_path}")

    def test_frame_kit_textured_beams_rings_and_speech_bubble_engine(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            kit_dir = root / "frame-kit"
            kit_dir.mkdir()
            # Minimal synthetic hand-painted kit sprites
            Image.new("RGBA", (128, 24), (218, 174, 72, 255)).save(kit_dir / "beam_gold.png")
            Image.new("RGBA", (128, 24), (72, 92, 128, 255)).save(kit_dir / "beam_ice_iron.png")
            Image.new("RGBA", (64, 64), (242, 198, 92, 255)).save(kit_dir / "rivet_gold.png")
            Image.new("RGBA", (64, 64), (62, 210, 248, 255)).save(kit_dir / "gem_cyan.png")
            Image.new("RGBA", (128, 128), (112, 82, 138, 255)).save(kit_dir / "ring_black_empire.png")
            Image.new("RGBA", (220, 140), (240, 232, 208, 255)).save(kit_dir / "speech_bubble_bl.png")

            kit = cover_templates._resolve_frame_kit({"frame_kit": str(kit_dir)}, root)
            self.assertIn("beam_gold", kit)
            self.assertIn("ring_black_empire", kit)
            self.assertEqual(cover_templates._pick_gem_key((40, 215, 245)), "gem_cyan")
            self.assertEqual(cover_templates._pick_gem_key((250, 195, 45)), "gem_gold")

            canvas = Image.new("RGBA", (320, 200), (0, 0, 0, 0))
            cover_templates._draw_textured_polyline(
                canvas,
                [(20, 20), (300, 40), (280, 170)],
                cover_templates._load_kit_image(kit, "beam_gold"),
                thickness=14,
                glow_rgb=(56, 189, 248),
                glow_width=2,
                corner_sprite=cover_templates._load_kit_image(kit, "rivet_gold"),
            )
            # Midpoint of beam must be non-transparent
            self.assertGreater(canvas.getpixel((160, 30))[3], 200)

            bubble = cover_templates._render_speech_bubble(
                cover_templates._load_kit_image(kit, "speech_bubble_bl"),
                "Всё о\nмете БГ",
                260,
                tail_side="bl",
            )
            self.assertEqual(bubble.width, 260)
            self.assertEqual(bubble.mode, "RGBA")
            # Wide prime-Manacost oval aspect (~1.7:1 -> height ~ 0.59 * width)
            self.assertLess(bubble.height, int(bubble.width * 0.72))

            # Architectural mitred metalwork helpers (no overlapping beam sticks!)
            rect = [(40.0, 40.0), (260.0, 40.0), (260.0, 160.0), (40.0, 160.0)]
            inner = cover_templates._offset_polygon_inward(rect, 10.0)
            self.assertEqual(len(inner), 4)
            self.assertAlmostEqual(inner[0][0], 50.0, places=1)
            self.assertAlmostEqual(inner[0][1], 50.0, places=1)
            self.assertAlmostEqual(inner[2][0], 250.0, places=1)
            self.assertAlmostEqual(inner[2][1], 150.0, places=1)

            tex_gold = Image.new("RGBA", (64, 64), (205, 160, 68, 255))
            metal_canvas = Image.new("RGBA", (320, 200), (0, 0, 0, 0))
            cover_templates._draw_masked_metal_poly(metal_canvas, rect, tex_gold, width_px=10.0, accent_rgb=(250, 204, 48))
            self.assertGreater(metal_canvas.getpixel((150, 45))[3], 220)
            self.assertEqual(metal_canvas.getpixel((150, 100))[3], 0)

            ring_canvas = Image.new("RGBA", (240, 240), (0, 0, 0, 0))
            cover_templates._draw_masked_metal_ring(ring_canvas, 120.0, 120.0, inner_r=60.0, ring_w=14.0, metal_tex=tex_gold)
            self.assertGreater(ring_canvas.getpixel((120, 53))[3], 220)
            self.assertEqual(ring_canvas.getpixel((120, 120))[3], 0)

            # _has_transparency distinguishes studio transparent PNG from opaque art
            self.assertTrue(cover_templates._has_transparency(Image.new("RGBA", (16, 16), (0, 0, 0, 0))))
            self.assertFalse(cover_templates._has_transparency(Image.new("RGB", (16, 16), (120, 80, 40))))

            # Painterly default mode on 10 & 11 works cleanly with opaque RGB artworks (zero forced cutout)
            opaque_a = root / "opaque_a.png"
            opaque_b = root / "opaque_b.png"
            opaque_c = root / "opaque_c.png"
            Image.new("RGB", (120, 160), (40, 150, 80)).save(opaque_a)
            Image.new("RGB", (120, 160), (210, 120, 35)).save(opaque_b)
            Image.new("RGB", (120, 160), (95, 65, 190)).save(opaque_c)

            # _render_ribbon_banner auto-measures central velvet panel (ignoring lower curled wings) & honors uniform font_size
            rib_src = Image.new("RGBA", (300, 100), (0, 0, 0, 0))
            for y in range(2, 68):
                for x in range(40, 260):
                    rib_src.putpixel((x, y), (146, 28, 34, 255))
            bx0, by0, bx1, by1 = cover_templates._measure_ribbon_velvet_box(rib_src)
            self.assertLess((by0 + by1) / 2.0, 42.0)
            rib_labeled = cover_templates._render_ribbon_banner(rib_src, 280, label="ЗВЕРИ", font_size=24)
            self.assertEqual(rib_labeled.width, 280)
            self.assertEqual(rib_labeled.mode, "RGBA")
            rib_fb = cover_templates._render_ribbon_banner(None, 240, label="ТОП-1")
            self.assertEqual(rib_fb.width, 240)

            for tid, slots, opts in (
                ("triptych-banners", {"left": str(opaque_a), "center": str(opaque_b), "right": str(opaque_c)}, {"labels": ["АБЕРРАЦИИ", "ЗВЕРИ", "ДЕМОНЫ"]}),
                ("arcane-astrolabe", {"left": str(opaque_a), "center": str(opaque_b), "right": str(opaque_c)}, {}),
                ("cutout-diorama", {"left": str(opaque_a), "center": str(opaque_b), "right": str(opaque_c)}, {}),
                ("speech-hero", {"hero": str(opaque_b)}, {"speech_text": "Всё о\nмете БГ", "sparks": True}),
            ):
                rec = cover_templates.prepare_template_recipe(
                    {"template_type": tid, "slots": slots, "options": opts, "chrome": {"mode": "battlegrounds"}},
                    base_dir=root,
                    work_dir=root / f"painterly_{tid}",
                    upscale="off",
                )
                self.assertEqual(photocraft_bridge.validate_recipe(rec), [])

    def test_upscale_image_skips_when_already_above_min_side_threshold(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hi = root / "hi.png"
            out = root / "hi_out.png"
            Image.new("RGB", (1200, 1000), (40, 80, 120)).save(hi)
            res = photocraft_bridge.upscale_image(hi, out, min_side_threshold=920)
            self.assertTrue(res["ok"])
            self.assertFalse(res["upscaled"])
            self.assertEqual(res["reason"], "already_high_res")
            self.assertTrue(out.is_file())

    def test_default_gamma_preserves_original_colors_and_prefers_nmkd_upscaler(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Original artist RGB must pass through _load_slot_image untouched (contrast=1.0, color=1.0)
            src = root / "art.png"
            expected = (132, 94, 62)
            Image.new("RGB", (64, 64), expected).save(src)
            loaded = cover_templates._load_slot_image({"path": str(src), "trim_white": False}, root)
            self.assertEqual(loaded.getpixel((32, 32)), expected)

            # 2. pick_default_upscale_model prefers 4x_NMKD-Superscale-SP_178000_G when installed
            fake_cli = root / "realesrgan-ncnn-vulkan.exe"
            fake_cli.write_bytes(b"stub")
            models = root / "models"
            models.mkdir()
            (models / "realesrgan-x4plus.param").write_text("p", encoding="utf-8")
            (models / "realesrgan-x4plus.bin").write_bytes(b"b")
            self.assertEqual(photocraft_bridge.pick_default_upscale_model(fake_cli), "realesrgan-x4plus")
            (models / "4x_NMKD-Superscale-SP_178000_G.param").write_text("p", encoding="utf-8")
            (models / "4x_NMKD-Superscale-SP_178000_G.bin").write_bytes(b"b")
            self.assertEqual(
                photocraft_bridge.pick_default_upscale_model(fake_cli),
                "4x_NMKD-Superscale-SP_178000_G",
            )

    def test_validate_recipe_rejects_blendMode_and_all_templates_use_blend_Screen(self):
        bad_recipe = {
            "template": "Black_Empire_shablon.psd",
            "steps": [{"cmd": "layer.setProps", "params": {"name": "VFX", "blendMode": "screen"}}],
        }
        errs = photocraft_bridge.validate_recipe(bad_recipe)
        self.assertTrue(any("blendMode" in e for e in errs))

        good_recipe = {
            "template": "Black_Empire_shablon.psd",
            "steps": [{"cmd": "layer.setProps", "params": {"name": "VFX", "blend": "Screen"}}],
        }
        self.assertEqual(photocraft_bridge.validate_recipe(good_recipe), [])

    def test_art_similarity_distinguishes_matching_art_from_wrong_card(self):
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("Pillow not installed")
        import io

        def to_bytes(im):
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            return buf.getvalue()

        # Reference 512x512 card with warm pirate on dark background + white sidebars
        ref = Image.new("RGB", (128, 128), (255, 255, 255))
        d = ImageDraw.Draw(ref)
        d.rectangle((18, 4, 110, 124), fill=(52, 34, 18))
        d.ellipse((34, 24, 94, 88), fill=(215, 118, 44))
        d.rectangle((42, 84, 86, 120), fill=(180, 38, 32))

        # True HD studio match (larger canvas + small dark copyright strip at bottom)
        match = Image.new("RGB", (300, 400), (48, 32, 16))
        dm = ImageDraw.Draw(match)
        dm.ellipse((55, 65, 245, 265), fill=(220, 122, 46))
        dm.rectangle((80, 260, 220, 375), fill=(185, 42, 34))
        dm.rectangle((0, 380, 300, 400), fill=(12, 12, 12))

        # Wrong card (sunny cyan beach undead instead of dark warm tavern)
        wrong = Image.new("RGB", (300, 400), (85, 195, 248))
        dw = ImageDraw.Draw(wrong)
        dw.rectangle((0, 260, 300, 400), fill=(238, 214, 150))
        dw.ellipse((90, 80, 210, 240), fill=(165, 45, 95))

        sim_match = asset_finder.compute_art_similarity(to_bytes(ref), to_bytes(match))
        sim_wrong = asset_finder.compute_art_similarity(to_bytes(ref), to_bytes(wrong))
        self.assertGreater(sim_match, 0.75)
        self.assertLess(sim_wrong, 0.35)

    def test_cover_qc_spec_source_audit_flags_low_res_center_and_passes_hd(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            low_art = root / "low.png"
            low_art.write_bytes(_minimal_png(512, 512))
            hd_art = root / "hd.png"
            hd_art.write_bytes(_minimal_png(1500, 2000))
            cover_img = root / "cover.png"
            cover_img.write_bytes(_minimal_png(1176, 597))

            spec_low = root / "spec_low.json"
            spec_low.write_text(json.dumps({"slots": {"center": {"path": str(low_art)}}}), encoding="utf-8")
            res_low = cover_qc.inspect_cover(cover_img, spec_path=spec_low)
            self.assertEqual(res_low["status"], "WARN")
            self.assertTrue(any(i["code"] == "low_res_center_art" for i in res_low["issues"]))

            spec_hd = root / "spec_hd.json"
            spec_hd.write_text(json.dumps({"slots": {"center": {"path": str(hd_art)}}}), encoding="utf-8")
            res_hd = cover_qc.inspect_cover(cover_img, spec_path=spec_hd)
            self.assertEqual(res_hd["status"], "PASS")
            self.assertEqual(res_hd["source_audit"]["low_res_count"], 0)

    def test_stamp_ornament_trims_asymmetric_alpha_dust_for_exact_centering(self):
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("Pillow not installed")
        # Construct an ornament sprite whose solid gem sits at x=0..40, plus a faint 1px alpha dust speck at x=99
        sprite = Image.new("RGBA", (100, 40), (0, 0, 0, 0))
        ImageDraw.Draw(sprite).rectangle((0, 0, 39, 39), fill=(255, 140, 20, 255))
        sprite.putpixel((99, 20), (255, 140, 20, 12))  # stray faint dust speck
        canvas = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
        cover_templates._stamp_ornament(canvas, sprite, 60.0, 60.0, 32, shadow=False)
        bb = canvas.getchannel("A").point(lambda v: 255 if v >= 128 else 0).getbbox()
        self.assertIsNotNone(bb)
        cx_actual = (bb[0] + bb[2]) / 2.0
        cy_actual = (bb[1] + bb[3]) / 2.0
        self.assertAlmostEqual(cx_actual, 60.0, delta=1.5)
        self.assertAlmostEqual(cy_actual, 60.0, delta=1.5)

    def test_class_chrome_presets_support_all_11_classes_vip_wild_and_dk_rune(self):
        canonical = ("warrior", "paladin", "mage", "priest", "dk", "dh", "druid", "shaman", "hunter", "warlock", "rogue")
        for cls_name in canonical:
            steps = cover_templates._chrome_steps({"chrome": {"class": cls_name, "vip": True, "wild": True}})
            hide_ids = set(steps[0]["params"]["layers"])
            show_ids = set(steps[1]["params"]["layers"])
            cid, fid = cover_templates.CLASS_CHROME_MAP[cls_name]
            self.assertIn(391, show_ids)
            self.assertIn(389, hide_ids)
            self.assertIn(307, show_ids)
            self.assertIn(386, show_ids)
            self.assertIn(cid, show_ids)
            self.assertIn(fid, show_ids)
            self.assertIn(354, hide_ids)
            self.assertIn(355, hide_ids)
            self.assertIn(324, hide_ids)
        # DK rune selection shows only chosen rune
        dk_steps = cover_templates._chrome_steps({"chrome": {"class": "рыцарь смерти", "dk_rune": 379}})
        dk_hide = set(dk_steps[0]["params"]["layers"])
        dk_show = set(dk_steps[1]["params"]["layers"])
        self.assertIn(379, dk_show)
        self.assertIn(376, dk_hide)

    def test_decode_deckstring_decodes_standard_pirate_warrior(self):
        code = "AAECAcGPBATr1gey2Ael4Aer4AcNr6AE4+YGpYUH6IcHlcIHm8IHnMIHpuAHp+AHqOAHqeAH8OAH++AHAAA="
        dec = asset_finder.decode_deckstring(code)
        self.assertEqual(dec["format"], "Standard")
        self.assertEqual(dec["format_id"], 2)
        self.assertEqual(dec["hero_dbf_ids"], [67521])
        self.assertEqual(sum(c["count"] for c in dec["cards"]), 30)

    def test_detect_corner_signature_catches_monogram_and_ignores_clean_art(self):
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean_p = root / "clean_art.jpg"
            Image.new("RGB", (1000, 1200), (36, 48, 82)).save(clean_p, quality=95)
            self.assertEqual(cover_qc.detect_corner_signature(clean_p), [])

            signed_p = root / "signed_art.jpg"
            signed = Image.new("RGB", (1000, 1200), (32, 40, 68))
            d = ImageDraw.Draw(signed)
            # Draw sharp high-contrast artist monogram strokes in bottom-right corner
            for x in range(880, 980, 10):
                d.line([(x, 1115), (x + 6, 1185)], fill=(250, 238, 210), width=2)
                d.line([(875, 1125 + (x - 880) // 2), (985, 1125 + (x - 880) // 2)], fill=(250, 238, 210), width=2)
            signed.save(signed_p, quality=95)
            hits = cover_qc.detect_corner_signature(signed_p)
            self.assertIn("bottom-right", hits)

    def test_anchor_chains_with_curved_ribbon_and_soft_screen_embers(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            kit = root / "frame-kit"
            kit.mkdir()
            # Synthetic transparent chain strip
            ch = Image.new("RGBA", (256, 48), (0, 0, 0, 0))
            for x in range(0, 256, 32):
                for y in range(8, 40):
                    for dx in range(6, 26):
                        if y in (8, 9, 38, 39) or dx in (6, 7, 24, 25):
                            ch.putpixel((x + dx, y), (92, 98, 112, 255))
            ch.save(kit / "chain_iron.png")
            art_a = root / "a.jpg"
            art_b = root / "b.jpg"
            art_c = root / "c.jpg"
            Image.new("RGB", (800, 1000), (40, 70, 160)).save(art_a)
            Image.new("RGB", (800, 1000), (140, 50, 60)).save(art_b)
            Image.new("RGB", (800, 1000), (210, 110, 30)).save(art_c)
            spec = {
                "template_type": "anchor-chains",
                "genre": "deck_guide",
                "frame_kit": str(kit),
                "chrome": {"class": "warrior", "vip": False, "wild": False},
                "slots": {
                    "center": {"path": str(art_b), "headroom_ratio": 0.14},
                    "left": {"path": str(art_a)},
                    "right": {"path": str(art_c)},
                },
            }
            rec = cover_templates.prepare_template_recipe(spec, base_dir=root, work_dir=root / "work")
            self.assertEqual(photocraft_bridge.validate_recipe(rec), [])
            spark_steps = [s for s in rec["steps"] if s["cmd"] == "layer.setProps" and s["params"].get("name") == "Tpl_Chains_Sparks"]
            self.assertEqual(len(spark_steps), 1)
            self.assertEqual(spark_steps[0]["params"]["blend"], "Screen")

    def test_all_12_starter_templates_enforce_zero_veil_no_double_frame_and_valid_option_keys(self):
        import re

        src = (ROOT / "psd" / "scripts" / "cover_templates.py").read_text(encoding="utf-8")
        blocks = re.split(r"\ndef (_prepare_[a-z0-9_]+)\(", src)
        fn_opts = {
            blocks[i]: set(re.findall(r'opts\.get\("([a-z0-9_]+)"', blocks[i + 1]))
            for i in range(1, len(blocks), 2)
        }
        tdir = cover_templates.find_templates_dir()
        for tid, info in cover_templates.TEMPLATE_CATALOG.items():
            data = json.loads((tdir / info["file"]).read_text(encoding="utf-8-sig"))
            chrome = data.get("chrome") or {}
            opts = data.get("options") or {}
            self.assertLessEqual(
                float(chrome.get("shadow_opacity", 0.08)),
                0.08,
                f"{info['file']} shadow_opacity exceeds 0.08 Zero-Veil norm",
            )
            self.assertIsNot(opts.get("gold_frame"), True, f"{info['file']} enables double gold_frame")
            self.assertIsNot(opts.get("dragon_corners"), True, f"{info['file']} enables double dragon_corners")
            fn_name = "_prepare_" + tid.replace("-", "_")
            dead_keys = set(opts.keys()) - fn_opts.get(fn_name, set())
            self.assertEqual(dead_keys, set(), f"{info['file']} has unused/typo option keys: {dead_keys}")


class PSDPreflightTests(unittest.TestCase):
    def _write_spec(self, tmp: Path, spec: dict) -> Path:
        from PIL import Image

        for name in ("c.png", "l.png", "r.png"):
            Image.new("RGB", (1200, 1200), (40, 60, 90)).save(tmp / name)
        spec_path = tmp / "spec.json"
        spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        return spec_path

    def _base_spec(self) -> dict:
        return {
            "template_type": "anchor-chains",
            "genre": "deck_guide",
            "chrome": {"class": "warrior", "vip": False, "wild": False, "shadow_opacity": 0.08},
            "slots": {"center": {"path": "c.png"}, "left": "l.png", "right": "r.png"},
            "options": {"ribbon_width": 31, "sparks": True},
        }

    def test_starter_templates_only_fail_on_placeholders(self):
        tdir = cover_templates.find_templates_dir()
        for info in cover_templates.TEMPLATE_CATALOG.values():
            spec = json.loads((tdir / info["file"]).read_text(encoding="utf-8-sig"))
            codes = {i["code"] for i in cover_templates.preflight_spec(spec, tdir) if i["severity"] == "fail"}
            self.assertLessEqual(codes, {"placeholder_path"}, f"{info['file']}: {codes}")

    def test_valid_spec_passes_preflight(self):
        with tempfile.TemporaryDirectory() as td:
            report = cover_templates.run_preflight(self._write_spec(Path(td), self._base_spec()))
            self.assertTrue(report["ok"], report["issues"])
            self.assertEqual(report["source_audit"]["native_hd_count"], 3)

    def test_preflight_catches_silent_mistakes(self):
        spec = self._base_spec()
        spec["chrome"] = {"mode": "battlegrounds", "shadow_opacity": 0.22}
        spec["options"]["bokeh_count"] = 26
        spec["slots"]["centre"] = spec["slots"].pop("center")
        spec["slots"]["left"] = "PATH_TO_LEFT.jpg"
        spec["slots"]["right"] = "missing.png"
        with tempfile.TemporaryDirectory() as td:
            codes = {i["code"] for i in cover_templates.run_preflight(self._write_spec(Path(td), spec))["issues"]}
        self.assertTrue(
            {
                "predicted_bg_crown_on_ladder",
                "zero_veil_shadow",
                "unknown_option_key",
                "unknown_slot_key",
                "missing_required_slot",
                "placeholder_path",
                "missing_source_file",
            }
            <= codes,
            codes,
        )

    def test_preflight_rejects_unknown_class_mode_and_template(self):
        spec = self._base_spec()
        spec["chrome"] = {"class": "paladyn"}
        codes = {i["code"] for i in cover_templates.preflight_spec(spec, ROOT)}
        self.assertIn("unknown_chrome_class", codes)
        spec["chrome"] = {"mode": "standart-neutral"}
        codes = {i["code"] for i in cover_templates.preflight_spec(spec, ROOT)}
        self.assertIn("unknown_chrome_mode", codes)
        codes = {i["code"] for i in cover_templates.preflight_spec({"template_type": "nope"}, ROOT)}
        self.assertEqual(codes, {"unknown_template_type"})

    def test_frame_kit_override_slots_are_not_typos(self):
        spec = self._base_spec()
        spec["slots"]["speech_bubble"] = "c.png"
        spec["slots"]["gem_ruby"] = "c.png"
        with tempfile.TemporaryDirectory() as td:
            codes = {i["code"] for i in cover_templates.run_preflight(self._write_spec(Path(td), spec))["issues"]}
        self.assertNotIn("unknown_slot_key", codes)

    def test_catalog_slots_are_read_by_their_builders(self):
        import inspect

        for tid, info in cover_templates.TEMPLATE_CATALOG.items():
            src = inspect.getsource(cover_templates.BUILDERS[tid])
            for slot in info["slots"]:
                key = slot.split()[0]
                self.assertIn(f'"{key}"', src, f"{tid}: catalog slot {key!r} is not read by the builder")

    def test_shadow_threshold_matches_zero_veil_law(self):
        self.assertEqual(cover_qc.MAX_SHADOW_OPACITY, 0.08)
        self.assertEqual(cover_templates.ZERO_VEIL_SHADOW_MAX, cover_qc.MAX_SHADOW_OPACITY)

    def test_path_variables_expand_with_env_override(self):
        import os
        from unittest import mock

        with mock.patch.dict(os.environ, {"PSD_COVER_BANK": "D:/bank"}):
            self.assertEqual(cover_qc.expand_psd_path("${PSD_COVER_BANK}/a.png"), "D:/bank/a.png")
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertTrue(cover_qc.expand_psd_path("${PSD_MASTER_PSD}").endswith("Black_Empire_shablon.psd"))
            self.assertEqual(cover_qc.expand_psd_path("${UNKNOWN_X}/a"), "${UNKNOWN_X}/a")

    def test_sources_lock_detects_missing_and_changed_files_with_restore_hints(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            spec = self._base_spec()
            spec["slots"]["left"] = "08_pirates_sky_admiral_rogers_BG33_823.png"
            spec["slots"]["right"] = "TH_NZOTH.png"
            spec_path = self._write_spec(tmp, spec)
            from PIL import Image

            for name in ("08_pirates_sky_admiral_rogers_BG33_823.png", "TH_NZOTH.png"):
                Image.new("RGB", (64, 64), (1, 2, 3)).save(tmp / name)
            lock = cover_templates.build_sources_lock([spec_path])
            self.assertEqual(len(lock["files"]), 3)
            self.assertIn("fetch-art BG33_823", lock["files"]["08_pirates_sky_admiral_rogers_BG33_823.png"]["restore"])
            self.assertIn("hs_client_assets.py search", lock["files"]["TH_NZOTH.png"]["restore"])
            self.assertEqual(cover_templates.verify_sources_lock(lock, tmp), [])
            (tmp / "TH_NZOTH.png").unlink()
            Image.new("RGB", (64, 64), (9, 9, 9)).save(tmp / "c.png")
            status = {p["path"]: p["status"] for p in cover_templates.verify_sources_lock(lock, tmp)}
            self.assertEqual(status, {"TH_NZOTH.png": "missing", "c.png": "changed"})

    def test_compare_renders_flags_local_change(self):
        from PIL import Image, ImageDraw

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            base = Image.new("RGB", (1176, 597), (60, 40, 90))
            base.save(tmp / "a.png")
            same = cover_templates.compare_renders(tmp / "a.png", tmp / "a.png", diff_out=tmp / "d.jpg")
            self.assertEqual((same["mean_abs"], same["changed_ratio"], same["worst_tile"]), (0.0, 0.0, 0.0))
            self.assertTrue((tmp / "d.jpg").is_file())
            ImageDraw.Draw(base).rectangle((500, 500, 539, 529), fill=(250, 220, 120))  # e.g. a shifted ribbon letter
            base.save(tmp / "b.png")
            diff = cover_templates.compare_renders(tmp / "b.png", tmp / "a.png")
            self.assertLess(diff["mean_abs"], 0.5)  # below the global thresholds...
            self.assertLess(diff["changed_ratio"], 0.002)
            self.assertGreater(diff["worst_tile"], 3.0)  # ...but the local tile check catches it
            Image.new("RGB", (100, 100)).save(tmp / "small.png")
            self.assertIn("size_mismatch", cover_templates.compare_renders(tmp / "small.png", tmp / "a.png"))

    def test_example_bank_specs_are_portable_and_locked(self):
        ex = ROOT / "psd" / "examples"
        lock = json.loads((ex / "sources.lock.json").read_text(encoding="utf-8"))
        specs = sorted((ex / "specs").glob("*.json"))
        self.assertEqual(len(specs), 12)
        for sp in specs:
            text = sp.read_text(encoding="utf-8")
            self.assertNotIn("C:\\\\Users", text, sp.name)
            spec = json.loads(text)
            for _label, raw in cover_templates._spec_source_paths(spec):
                self.assertTrue(raw.startswith("${PSD_COVER_BANK}/"), raw)
                self.assertIn(raw, lock["files"], f"{sp.name}: {raw} missing from sources.lock.json")
                self.assertEqual(len(lock["files"][raw].get("sha256", "")), 64)
            fails = {i["code"] for i in cover_templates.preflight_spec(spec, sp.parent) if i["severity"] == "fail"}
            self.assertLessEqual(fails, {"missing_source_file"}, sp.name)  # bank binaries live outside Git

    def test_build_stops_at_preflight_before_photocraft(self):
        spec = self._base_spec()
        spec["options"]["bokeh_count"] = 26
        with tempfile.TemporaryDirectory() as td:
            spec_path = self._write_spec(Path(td), spec)
            rc = cover_templates.main(["build", str(spec_path), "--out-dir", str(Path(td) / "out"), "--dry-run"])
            self.assertEqual(rc, 1)
            self.assertFalse((Path(td) / "out" / "recipe.json").exists())


if __name__ == "__main__":
    unittest.main()
