#!/usr/bin/env python3
"""Reusable 1-command cover template assembler for Manacost PSDTeam.

Implements 12 distinct prime-Manacost Battlegrounds / Hearthstone cover templates:
  1. `torn-parchment`   — Ripped Hearthstone parchment + sepia gears + curved claw rips + unified moonlit/biome diorama
  2. `winged-v`         — Winged inverted-V chevron + forged Blizzard iron/frost beams + 4 flanking synergy chambers
  3. `shattered-breach` — Jagged expanding Blizzard stone-and-iron breach + lower overflow wave + 4 flanking chambers
  4. `quad-portal`      — 4 diagonal forged-iron rift shards converging into a Blizzard sculpted circular portal ring
  5. `diagonal-clash`   — High-voltage diagonal VS fracture + impact burst between two opposing archetypes
  6. `triptych-banners` — 3 vertical Blizzard carved-gold heraldic battle banners with real faceted gems & gold rivets
  7. `arcane-astrolabe` — Concentric Blizzard zodiac clockwork astrolabe + sculpted bronze/stone rings + real gears
  8. `tavern-wanted`    — Dark-oak tavern planks + 3 angled weathered parchment bounty posters with Blizzard ribbon seals & iron studs
  9. `prism-shards`     — 5 floating 3D faceted Blizzard diamond-crystal prism shards with hex crystal nodes & gems
 10. `cutout-diorama`   — Full-bleed theatrical 3D character cutout ensemble + Blizzard dragon-gold corner framing (archetype guides)
 11. `speech-hero`      — Iconic hero/bartender centerpiece + flanking Tier-S heroes + real Blizzard Hearthstone speech bubble (meta & tier lists)
 12. `anchor-chains`    — 3 full-height titans framed by sweeping 2x-warped Blizzard curved anchor chains / ribbons + dual-temperature rim & soft embers (bespoke deck/archetype showpiece)

Every template preserves the master PSD's untouched signature chrome ([389] MANACOST / [391] VIP,
[354] bg golden Battlegrounds crown or any of the 11 class emblems + flags, [308]/[291] frame) and exports
clean `--metadata none` PNG/JPG plus editable `.pcraft` / `.psd` masters.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import cover_qc
import photocraft_bridge  # noqa: E402

CANVAS_W = 1176
CANVAS_H = 597

# Canonical Black_Empire_shablon.psd chrome layer IDs
DEFAULT_HIDE_PRESETS = [171, 11, 123, 136, 391, 386, 307]
CHROME_PRESETS: dict[str, dict[str, Any]] = {
    "battlegrounds": {
        "hide": [171, 11, 123, 136, 391, 386, 307],
        "show": [389, 387, 355, 354, 326, 324, 308, 291, 283],
        "shadow_opacity": 0.08,
    },
    "vip-battlegrounds": {
        "hide": [171, 11, 123, 136, 389, 386, 307],
        "show": [391, 387, 355, 354, 326, 324, 308, 291, 283],
        "shadow_opacity": 0.08,
    },
    "standard-neutral": {
        "hide": [171, 11, 123, 136, 391, 386, 354, 307],
        "show": [389, 387, 355, 326, 324, 308, 291, 283],
        "shadow_opacity": 0.08,
    },
    "standard-class": {
        "hide": [171, 11, 123, 136, 391, 355, 354, 324, 325, 307],
        "show": [389, 387, 386, 326, 308, 291, 283],
        "shadow_opacity": 0.08,
    },
}

# Verified exact layer IDs in Black_Empire_shablon.psd for all 11 Hearthstone classes
CLASS_CHROME_MAP: dict[str, tuple[int, int]] = {
    "warrior": (371, 322),
    "воин": (371, 322),
    "paladin": (361, 321),
    "паладин": (361, 321),
    "mage": (359, 320),
    "маг": (359, 320),
    "priest": (363, 319),
    "жрец": (363, 319),
    "dk": (385, 318),
    "death_knight": (385, 318),
    "death-knight": (385, 318),
    "deathknight": (385, 318),
    "дк": (385, 318),
    "рыцарь смерти": (385, 318),
    "dh": (375, 317),
    "demon_hunter": (375, 317),
    "demon-hunter": (375, 317),
    "demonhunter": (375, 317),
    "дх": (375, 317),
    "охотник на демонов": (375, 317),
    "druid": (373, 316),
    "друид": (373, 316),
    "shaman": (367, 315),
    "шаман": (367, 315),
    "hunter": (357, 314),
    "охотник": (357, 314),
    "warlock": (369, 313),
    "чернокнижник": (369, 313),
    "rogue": (365, 312),
    "разбойник": (365, 312),
}
ALL_CLASS_ICON_LAYERS = [385, 375, 373, 371, 369, 367, 365, 363, 361, 359, 357]
ALL_CLASS_FLAG_LAYERS = [325, 324, 323, 322, 321, 320, 319, 318, 317, 316, 315, 314, 313, 312]
DK_RUNE_LAYERS = [376, 377, 378, 379, 380, 381, 382]

TEMPLATE_CATALOG: dict[str, dict[str, Any]] = {
    "torn-parchment": {
        "id": "torn-parchment",
        "title": "Прорванный пергамент + когти/шестерёнки (без панелей)",
        "file": "01_torn_parchment.template.json",
        "best_for": "Звери (Голдринн), прорывные архетипы, серверные и крупные патчи",
        "slots": ["bg", "center", "left", "right", "parchment (opt)", "gear (opt)"],
    },
    "winged-v": {
        "id": "winged-v",
        "title": "Крылатый V-разлом (широкая корона сверху + 4 фланга)",
        "file": "02_winged_v.template.json",
        "best_for": "Стратегии вокруг флагманского двигателя (Драконы через Бурю драконов, Элементали, Мехи)",
        "slots": ["center", "center_sky (opt)", "top_left", "bottom_left", "top_right", "bottom_right", "vfx_left (opt)", "vfx_right (opt)"],
    },
    "shattered-breach": {
        "id": "shattered-breach",
        "title": "Пролом каменной стены + нижняя волна орды",
        "file": "03_shattered_breach.template.json",
        "best_for": "Переполнение стола, спам токенов, Нежить, Демоны, Пираты",
        "slots": ["center", "center_bottom_wave (opt)", "top_left", "bottom_left", "top_right", "bottom_right", "vfx_left (opt)", "vfx_right (opt)"],
    },
    "quad-portal": {
        "id": "quad-portal",
        "title": "Разлом 4 миров + центральный круглый портал",
        "file": "04_quad_portal.template.json",
        "best_for": "Обзоры сезона, 4 Древних Бога, мульти-типовые стратегии, события",
        "slots": ["portal", "top_left", "bottom_left", "top_right", "bottom_right"],
    },
    "diagonal-clash": {
        "id": "diagonal-clash",
        "title": "Косой разлом VS (столкновение двух стихий/сборок)",
        "file": "05_diagonal_clash.template.json",
        "best_for": "Дуэты, противостояние двух главных стратегий, нерфы против бафов, Демоны vs Элементали",
        "slots": ["left", "right", "left_secondary (opt)", "right_secondary (opt)", "vfx_clash (opt)", "vfx_shockwave (opt)"],
    },
    "triptych-banners": {
        "id": "triptych-banners",
        "title": "Колизей чемпионов (полнокадровый триптих + королевские ленты Blizzard)",
        "file": "06_triptych_banners.template.json",
        "best_for": "Топ-3 стратегии патча, три лучших героя, Тир-1 меты, тройка ключевых типов существ",
        "slots": ["center", "left", "right"],
    },
    "arcane-astrolabe": {
        "id": "arcane-astrolabe",
        "title": "Полнокадровая титаническая астролябия и хроно-ядро",
        "file": "07_arcane_astrolabe.template.json",
        "best_for": "Комбо-движки, Мехи на магнетизме, эффекты конца хода, Искажение времени, аномалии",
        "slots": ["center", "left", "right", "gear (opt)", "gear_inner (opt)"],
    },
    "tavern-wanted": {
        "id": "tavern-wanted",
        "title": "Доска таверны «Розыск» (3 пергаментных плаката с печатями)",
        "file": "08_tavern_wanted.template.json",
        "best_for": "Пираты, кого понерфят, имбы патча, гайды по героям, охота за золотом",
        "slots": ["center", "left", "right", "parchment (opt)", "bg (opt)"],
    },
    "prism-shards": {
        "id": "prism-shards",
        "title": "Осколки кристалла / Зазеркалье (5 парящих 3D-граней)",
        "file": "09_prism_shards.template.json",
        "best_for": "Наги и заклинания таверны, слом меты, Демоны, Зверинец, магические стратегии",
        "slots": ["center", "top_left", "bottom_left", "top_right", "bottom_right", "bg (opt)"],
    },
    "cutout-diorama": {
        "id": "cutout-diorama",
        "title": "Бесшовная панорама-диорама без внутренних рамок",
        "file": "10_cutout_diorama.template.json",
        "best_for": "Гайды по типу существ (как играть драконами, зверями, мурлоками), ансамбли героев без панелей",
        "slots": ["left", "center", "right", "bg (opt)", "back_left (opt)", "front_right (opt)"],
    },
    "speech-hero": {
        "id": "speech-hero",
        "title": "Экшн-киарт актуального сезона + широкий бабл реплики Hearthstone (VIP)",
        "file": "11_speech_hero.template.json",
        "best_for": "VIP-обзоры меты, тир-лист героев Полей сражений, разбор патча с актуальным киартом или Бобом",
        "slots": ["hero", "bg (opt)", "flank_left (opt)", "flank_right (opt)"],
    },
    "anchor-chains": {
        "id": "anchor-chains",
        "title": "Криволинейные якорные цепи / S-дуги (3 полноростовых героя + двухтемпературный свет)",
        "file": "12_anchor_chains.template.json",
        "best_for": "Уникальные гайды по колодам Стандарта/Вольного (Пират Воин, Разбойник, ДК, Чернокнижник), авторские обложки без прямых коробок",
        "slots": ["center", "left", "right", "chain_iron (opt)", "ribbon (opt)"],
    },
}


def find_templates_dir() -> Path:
    """Locate packaged or repo `templates/` folder containing `*.template.json` files."""
    for cand in (
        SCRIPT_DIR.parent / "templates",
        SCRIPT_DIR.parent / "psd" / "templates",
    ):
        if cand.is_dir():
            return cand
    return SCRIPT_DIR.parent / "templates"


def _parse_hex(hex_color: str) -> tuple[int, int, int]:
    s = hex_color.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        raise ValueError(f"Expected #RRGGBB color, got {hex_color!r}")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def _slot_cfg(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        return {"path": raw}
    if isinstance(raw, dict):
        return dict(raw)
    raise ValueError(f"Invalid image slot specification: {raw!r}")


def _resolve_path(p: str, base_dir: Path) -> Path:
    path = Path(cover_qc.expand_psd_path(p))
    if path.is_absolute():
        return path
    rel = (base_dir / path).resolve()
    if rel.exists():
        return rel
    return path.resolve()


def _trim_white_bars(im: Any, thresh: int = 242, margin_px: int = 3) -> Any:
    """Trim white sidebars/letterbox from HearthstoneJSON 512x512 card textures without numpy."""
    rgb = im.convert("RGB")
    w, h = rgb.size
    data = rgb.tobytes()
    min_x, min_y, max_x, max_y = w, h, -1, -1
    for y in range(h):
        row_off = y * w * 3
        for x in range(w):
            off = row_off + x * 3
            if data[off] < thresh or data[off + 1] < thresh or data[off + 2] < thresh:
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
    if max_x < min_x or max_y < min_y:
        return rgb
    x0 = min(w - 1, max(0, min_x + margin_px))
    x1 = max(x0 + 1, min(w, max_x + 1 - margin_px))
    y0 = min(h - 1, max(0, min_y + margin_px))
    y1 = max(y0 + 1, min(h, max_y + 1 - margin_px))
    return rgb.crop((x0, y0, x1, y1))


_UPSCALE_CTX: dict[str, Any] = {
    "mode": "off",
    "min_side": 920,
    "model": "auto",
    "scale": 4,
    "cache_dir": None,
    "cli": None,
}


def _maybe_ai_upscale(im: Any, *, source_path: Path, cfg: dict[str, Any]) -> Any:
    """Optionally GPU-upscale low-res trimmed artwork via NCNN GPU upscaler with on-disk caching."""
    from PIL import Image

    mode = str(cfg.get("upscale", _UPSCALE_CTX.get("mode", "off"))).lower()
    if mode in ("off", "false", "0", "none"):
        return im
    w, h = im.size
    min_side = int(_UPSCALE_CTX.get("min_side", 920))
    if mode == "auto" and min(w, h) >= min_side:
        return im
    cli = _UPSCALE_CTX.get("cli") or photocraft_bridge.find_realesrgan_cli()
    if cli is None:
        return im

    cache_root = _UPSCALE_CTX.get("cache_dir")
    if cache_root is None:
        return im
    cache_dir = Path(cache_root)
    cache_dir.mkdir(parents=True, exist_ok=True)
    req_model = str(_UPSCALE_CTX.get("model", "auto"))
    resolved_model = photocraft_bridge.pick_default_upscale_model(cli) if req_model == "auto" else req_model
    st = source_path.stat() if source_path.is_file() else None
    key_raw = (
        f"{source_path.resolve()}|{st.st_size if st else 0}|{st.st_mtime_ns if st else 0}|"
        f"{w}x{h}|{im.mode}|{resolved_model}|{_UPSCALE_CTX.get('scale')}"
    )
    digest = hashlib.sha1(key_raw.encode("utf-8")).hexdigest()[:16]
    cached = cache_dir / f"{source_path.stem}_{digest}_x{_UPSCALE_CTX.get('scale', 4)}.png"
    if not cached.is_file():
        tmp_in = cache_dir / f"_in_{digest}.png"
        im.save(tmp_in)
        try:
            photocraft_bridge.upscale_image(
                tmp_in,
                cached,
                model=resolved_model,
                scale=int(_UPSCALE_CTX.get("scale", 4)),
                cli=cli,
            )
        finally:
            tmp_in.unlink(missing_ok=True)
    with Image.open(cached) as up:
        return up.convert(im.mode)


def _load_slot_image(
    raw_slot: Any,
    base_dir: Path,
    *,
    default_contrast: float = 1.0,
    default_color: float = 1.0,
    allow_alpha: bool = False,
) -> Any:
    from PIL import Image, ImageEnhance, ImageOps

    cfg = _slot_cfg(raw_slot)
    path = _resolve_path(cfg["path"], base_dir)
    im = Image.open(path)
    if cfg.get("keep_alpha") or (allow_alpha and _has_transparency(im)):
        im = im.convert("RGBA")
    else:
        im = im.convert("RGB")
        if cfg.get("trim_white", True):
            im = _trim_white_bars(im)

    crop_top = float(cfg.get("crop_top", 0.0))
    crop_bottom = float(cfg.get("crop_bottom", 0.0))
    crop_left = float(cfg.get("crop_left", 0.0))
    crop_right = float(cfg.get("crop_right", 0.0))
    if any(v > 0 for v in (crop_top, crop_bottom, crop_left, crop_right)):
        w, h = im.size
        im = im.crop((
            int(round(w * crop_left)),
            int(round(h * crop_top)),
            int(round(w * (1.0 - crop_right))),
            int(round(h * (1.0 - crop_bottom))),
        ))

    im = _maybe_ai_upscale(im, source_path=path, cfg=cfg)

    if cfg.get("mirror"):
        im = ImageOps.mirror(im)

    headroom_px = int(cfg.get("headroom_px", 0))
    headroom_ratio = float(cfg.get("headroom_ratio", 0.0))
    if headroom_px <= 0 and headroom_ratio > 0.0:
        headroom_px = int(round(im.height * headroom_ratio))
    if headroom_px > 0 and im.mode == "RGB":
        im = _extend_headroom_smooth(
            im,
            headroom_px,
            add_embers=bool(cfg.get("headroom_embers", True)),
            seed=int(cfg.get("headroom_seed", 37201)),
        )

    contrast = float(cfg.get("contrast", default_contrast))
    color = float(cfg.get("color", default_color))
    if im.mode == "RGB":
        if contrast != 1.0:
            im = ImageEnhance.Contrast(im).enhance(contrast)
        if color != 1.0:
            im = ImageEnhance.Color(im).enhance(color)
    return im


def _extend_headroom_smooth(
    im: Any,
    pad_px: int,
    *,
    add_embers: bool = True,
    seed: int = 37201,
) -> Any:
    """Smoothly extend top sky/atmosphere headroom without vertical streaks so hero faces clear top chrome badges."""
    from PIL import Image, ImageDraw, ImageFilter

    src = im.convert("RGB")
    sw, sh = src.size
    pad = max(1, int(pad_px))
    blend_h = min(44, max(16, sh // 25))
    hh = pad + blend_h + 4

    try:
        import numpy as np

        arr = np.asarray(src, dtype=np.float32)
        sample_rows = min(24, max(4, sh // 40))
        top_profile = arr[:sample_rows, :, :].mean(axis=0)  # (sw, 3)
        rad = min(240, max(24, sw // 6))
        sigma = max(12.0, rad * 0.40)
        kx = np.arange(-rad, rad + 1, dtype=np.float32)
        kern = np.exp(-0.5 * (kx / sigma) ** 2)
        kern /= kern.sum()
        smooth_row = np.zeros_like(top_profile)
        for c in range(3):
            smooth_row[:, c] = np.convolve(np.pad(top_profile[:, c], rad, mode="edge"), kern, mode="valid")
        t_y = np.linspace(0.0, 1.0, hh, dtype=np.float32)[:, None, None]
        mul = 0.72 + 0.28 * (t_y ** 0.75)
        sky_arr = np.clip(smooth_row[None, :, :] * mul, 0, 255).astype(np.uint8)
        sky_im = Image.fromarray(sky_arr, "RGB").convert("RGBA")
        alpha_arr = np.full((sh, sw), 255, dtype=np.uint8)
        ty = np.linspace(0.0, 1.0, blend_h, dtype=np.float32)
        alpha_arr[:blend_h, :] = np.round(255.0 * (ty * ty * (3.0 - 2.0 * ty))).astype(np.uint8)[:, None]
        alpha_im = Image.fromarray(alpha_arr, "L")
    except ImportError:
        strip = src.crop((0, 0, sw, min(20, sh))).resize((sw, hh), Image.Resampling.BICUBIC)
        sky_im = strip.filter(ImageFilter.GaussianBlur(radius=22)).convert("RGBA")
        alpha_im = Image.new("L", (sw, sh), 255)
        apx = alpha_im.load()
        for y in range(blend_h):
            t = y / float(max(1, blend_h - 1))
            val = int(round(255.0 * (t * t * (3.0 - 2.0 * t))))
            for x in range(sw):
                apx[x, y] = val

    ext = Image.new("RGBA", (sw, sh + pad), (0, 0, 0, 255))
    ext.paste(sky_im, (0, 0))
    src_rgba = src.convert("RGBA")
    src_rgba.putalpha(alpha_im)
    ext.alpha_composite(src_rgba, (0, pad))

    if add_embers and pad >= 40:
        ed = ImageDraw.Draw(ext, "RGBA")
        rng = random.Random(seed)
        count = max(10, min(32, int(sw * pad / 12500)))
        for _ in range(count):
            sx = rng.randint(max(8, sw // 10), max(9, sw - sw // 10))
            sy = rng.randint(max(6, pad // 12), max(7, pad - pad // 12))
            r = rng.uniform(1.5, 3.6) * max(0.6, sw / 1500.0)
            col = (255, 198, 112, rng.randint(90, 170)) if rng.random() < 0.45 else (190, 215, 255, rng.randint(55, 120))
            ed.ellipse((sx - r, sy - r, sx + r, sy + r), fill=col)

    return ext.convert("RGB")


def _fit_cover(im: Any, tw: int, th: int, ax: float = 0.5, ay: float = 0.5) -> Any:
    from PIL import Image

    sw, sh = im.size
    scale = max(tw / sw, th / sh)
    nw, nh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))
    rs = im.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = int(round((nw - tw) * ax))
    y0 = int(round((nh - th) * ay))
    return rs.crop((x0, y0, x0 + tw, y0 + th))


def _poly_mask(poly: list[tuple[float, float]], *, w: int = CANVAS_W, h: int = CANVAS_H, feather: float = 0.7) -> Any:
    from PIL import Image, ImageDraw, ImageFilter

    m = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(m).polygon([(x * 2, y * 2) for x, y in poly], fill=255)
    m = m.resize((w, h), Image.Resampling.LANCZOS)
    if feather > 0:
        m = m.filter(ImageFilter.GaussianBlur(feather))
    return m


def _feather_edges(im: Any, *, left: int = 0, right: int = 0, top: int = 0, bottom: int = 0, smooth: bool = True) -> Any:
    from PIL import Image

    rgba = im.convert("RGBA")
    w, h = rgba.size
    alpha = rgba.getchannel("A")
    a_bytes = bytearray(alpha.tobytes())

    def _ramp(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return t * t * (3.0 - 2.0 * t) if smooth else t

    for y in range(h):
        yf = 1.0
        if top > 0 and y < top:
            yf *= _ramp(y / float(top))
        if bottom > 0 and y >= h - bottom:
            yf *= _ramp((h - 1 - y) / float(bottom))
        row_off = y * w
        for x in range(w):
            xf = yf
            if left > 0 and x < left:
                xf *= _ramp(x / float(left))
            if right > 0 and x >= w - right:
                xf *= _ramp((w - 1 - x) / float(right))
            if xf < 0.999:
                a_bytes[row_off + x] = int(a_bytes[row_off + x] * max(0.0, xf))

    rgba.putalpha(Image.frombytes("L", (w, h), bytes(a_bytes)))
    return rgba


def _has_transparency(im: Any) -> bool:
    """Return True if an image already contains meaningful transparent background pixels."""
    if im.mode not in ("RGBA", "LA", "PA"):
        return False
    extrema = im.convert("RGBA").getchannel("A").getextrema()
    return bool(extrema and extrema[0] < 240)


def _radial_soft_mask(
    w: int,
    h: int,
    cx_rel: float = 0.5,
    cy_rel: float = 0.48,
    rx_rel: float = 0.49,
    ry_rel: float = 0.49,
    power: float = 1.5,
    flat_core: float = 0.0,
) -> Any:
    from PIL import Image

    cx, cy = w * cx_rel, h * cy_rel
    rx, ry = max(1.0, w * rx_rel), max(1.0, h * ry_rel)
    fc = max(0.0, min(0.95, float(flat_core)))
    buf = bytearray(w * h)
    for y in range(h):
        dy = (y - cy) / ry
        row_off = y * w
        for x in range(w):
            dx = (x - cx) / rx
            d = math.hypot(dx, dy)
            if d <= fc:
                val = 1.0
            else:
                d_norm = (d - fc) / max(1e-6, 1.0 - fc)
                val = max(0.0, min(1.0, (1.0 - d_norm) / 0.42 if fc == 0.0 else (1.0 - d_norm))) ** power
            buf[row_off + x] = int(val * 255)
    return Image.frombytes("L", (w, h), bytes(buf))


def _supersampled_seam(pts: list[tuple[float, float]], rgb: tuple[int, int, int], *, width_dark: int = 22, width_glow: int = 6) -> Any:
    from PIL import Image, ImageDraw

    layer = Image.new("RGBA", (CANVAS_W * 2, CANVAS_H * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    spts = [(x * 2, y * 2) for x, y in pts]
    d.line(spts, fill=(6, 4, 14, 255), width=width_dark, joint="curve")
    d.line(spts, fill=(*rgb, 232), width=width_glow, joint="curve")
    return layer.resize((CANVAS_W, CANVAS_H), Image.Resampling.LANCZOS)


# ==============================================================================
# BLIZZARD TEXTURED FRAME-KIT ENGINE (real painted metal/gold/stone/crystal UI)
# ==============================================================================
# Slot keys with these prefixes override frame-kit sprites/fonts in any template (e.g. slots.speech_bubble).
KIT_OVERRIDE_PREFIXES = (
    "beam_", "chain_", "ring_", "gem_", "rivet_", "corner_", "crest_", "seal_", "node_", "medallion_", "speech_bubble", "font_", "tex_", "ribbon_",
)
DEFAULT_MASTER_PSD = "${PSD_MASTER_PSD}"


def _resolve_frame_kit(spec: dict[str, Any], base_dir: Path) -> dict[str, Path]:
    """Auto-discover curated Blizzard hand-painted frame-kit sprites & Hearthstone fonts."""
    kit: dict[str, Path] = {}
    opts = spec.get("options") or {}
    if opts.get("use_frame_kit") is False:
        return kit

    candidates: list[Path] = []
    explicit_dir = spec.get("frame_kit") or opts.get("frame_kit")
    if explicit_dir:
        candidates.append(_resolve_path(str(explicit_dir), base_dir))
    candidates.extend([
        base_dir / "frame-kit",
        base_dir.parent / "shared-props" / "frame-kit",
        base_dir / "shared-props" / "frame-kit",
        SCRIPT_DIR.parent / "frame-kit",
    ])
    for cand in candidates:
        if cand.is_dir():
            for ext in ("*.png", "*.ttf", "*.otf"):
                for fp in sorted(cand.glob(ext)):
                    kit.setdefault(fp.stem, fp)
            break

    # Allow per-spec slot overrides (e.g. slots.speech_bubble, slots.beam_gold, slots.ring_portal)
    slots = spec.get("slots") or {}
    for key, raw in slots.items():
        if not raw or not isinstance(key, str):
            continue
        if key.startswith(KIT_OVERRIDE_PREFIXES):
            p = _resolve_path(_slot_cfg(raw)["path"], base_dir)
            if p.is_file():
                kit[key] = p
    return kit


def _load_kit_image(kit: dict[str, Path], key: str, *, fallback_key: str | None = None) -> Any | None:
    from PIL import Image

    p = kit.get(key) or (kit.get(fallback_key) if fallback_key else None)
    if p is None or not p.is_file():
        return None
    with Image.open(p) as im:
        return im.convert("RGBA")


def _tint_rgba_sprite(im: Any, rgb: tuple[int, int, int], strength: float = 0.42) -> Any:
    """Subtly shift sprite midtones toward `rgb` while keeping dark outlines and bright highlights intact."""
    from PIL import Image

    if strength <= 0.0:
        return im.convert("RGBA")
    rgba = im.convert("RGBA")
    r_ch, g_ch, b_ch, a_ch = rgba.split()
    tr, tg, tb = rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0
    rb, gb, bb = r_ch.tobytes(), g_ch.tobytes(), b_ch.tobytes()
    n = len(rb)
    out_r, out_g, out_b = bytearray(n), bytearray(n), bytearray(n)
    w_s = max(0.0, min(1.0, strength))
    inv_s = 1.0 - w_s
    for i in range(n):
        r0, g0, b0 = rb[i], gb[i], bb[i]
        lum = 0.299 * r0 + 0.587 * g0 + 0.114 * b0
        # Preserve specular white highlights (>215) and deep dark bevels (<24)
        spec = max(0.0, (lum - 200.0) / 55.0)
        eff = w_s * (1.0 - 0.72 * spec)
        inv = 1.0 - eff
        nr = min(255, int(lum * (0.35 + 1.25 * tr)))
        ng = min(255, int(lum * (0.35 + 1.25 * tg)))
        nb = min(255, int(lum * (0.35 + 1.25 * tb)))
        out_r[i] = min(255, int(r0 * inv + nr * eff))
        out_g[i] = min(255, int(g0 * inv + ng * eff))
        out_b[i] = min(255, int(b0 * inv + nb * eff))
    return Image.merge(
        "RGBA",
        (
            Image.frombytes("L", rgba.size, bytes(out_r)),
            Image.frombytes("L", rgba.size, bytes(out_g)),
            Image.frombytes("L", rgba.size, bytes(out_b)),
            a_ch,
        ),
    )


def _pick_gem_key(rgb: tuple[int, int, int]) -> str:
    """Pick the closest hand-painted Blizzard faceted gem sprite for an accent RGB color."""
    palette = {
        "gem_cyan": (45, 212, 230),
        "gem_emerald": (52, 211, 102),
        "gem_violet": (184, 110, 250),
        "gem_gold": (250, 204, 48),
        "gem_amber": (248, 128, 36),
        "gem_ruby": (235, 58, 72),
    }
    best_k = "gem_gold"
    best_d = 1e18
    for k, prgb in palette.items():
        d = (rgb[0] - prgb[0]) ** 2 + (rgb[1] - prgb[1]) ** 2 + (rgb[2] - prgb[2]) ** 2
        if d < best_d:
            best_d = d
            best_k = k
    return best_k


def _draw_textured_beam(
    canvas: Any,
    p1: tuple[float, float],
    p2: tuple[float, float],
    beam_im: Any,
    *,
    thickness: int = 16,
    glow_rgb: tuple[int, int, int] | None = None,
    glow_width: int = 0,
    shadow: bool = True,
    extend_ends: float | None = None,
    rim_dark: bool = True,
    tint_rgb: tuple[int, int, int] | None = None,
    tint_strength: float = 0.0,
) -> None:
    """Tile and rotate a hand-painted Blizzard trim beam along segment p1->p2 with drop shadow & optional core glow."""
    from PIL import Image, ImageDraw, ImageFilter

    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    seg_len = math.hypot(dx, dy)
    if seg_len < 2.0:
        return

    ext = float(thickness * 0.42) if extend_ends is None else float(extend_ends)
    total_len = max(4, int(round(seg_len + 2.0 * ext)))
    th = max(6, int(round(thickness)))

    # Work at 2x resolution for razor-sharp rotated bevels
    s_th = th * 2
    s_len = total_len * 2
    src = beam_im.convert("RGBA")
    if tint_rgb is not None and tint_strength > 0.0:
        src = _tint_rgba_sprite(src, tint_rgb, strength=tint_strength)

    scale_h = s_th / max(1, src.height)
    tile_w = max(8, int(round(src.width * scale_h)))
    tile = src.resize((tile_w, s_th), Image.Resampling.LANCZOS)

    strip = Image.new("RGBA", (s_len, s_th), (0, 0, 0, 0))
    for ox in range(0, s_len, tile_w):
        strip.paste(tile, (ox, 0))

    # Crisp forged dark bevel casing on top & bottom edges so painted metal pops over bright art
    if rim_dark:
        sd = ImageDraw.Draw(strip)
        rim_px = max(2, s_th // 11)
        sd.rectangle((0, 0, s_len - 1, rim_px - 1), fill=(10, 7, 14, 235))
        sd.rectangle((0, s_th - rim_px, s_len - 1, s_th - 1), fill=(10, 7, 14, 240))

    # Optional thin colored energy inlay running right down the center of the beam
    if glow_rgb is not None and glow_width > 0:
        gw2 = max(2, int(glow_width) * 2)
        inlay = Image.new("RGBA", (s_len, s_th), (0, 0, 0, 0))
        idraw = ImageDraw.Draw(inlay)
        cy_s = s_th // 2
        idraw.rectangle((0, cy_s - gw2 // 2, s_len - 1, cy_s + gw2 // 2), fill=(*glow_rgb, 215))
        if gw2 >= 4:
            idraw.rectangle((0, cy_s - 1, s_len - 1, cy_s + 1), fill=(245, 252, 255, 225))
        strip = Image.alpha_composite(strip, inlay.filter(ImageFilter.GaussianBlur(1.4)))

    # Pad slightly so rotated edges never clip at box bounds
    pad = max(14, s_th)
    padded = Image.new("RGBA", (s_len + pad * 2, s_th + pad * 2), (0, 0, 0, 0))
    padded.paste(strip, (pad, pad))

    ang_deg = -math.degrees(math.atan2(dy, dx))
    rot2 = padded.rotate(ang_deg, resample=Image.Resampling.BICUBIC, expand=True)
    rot1 = rot2.resize((max(1, rot2.width // 2), max(1, rot2.height // 2)), Image.Resampling.LANCZOS)

    mx = (p1[0] + p2[0]) * 0.5
    my = (p1[1] + p2[1]) * 0.5
    px = int(round(mx - rot1.width / 2.0))
    py = int(round(my - rot1.height / 2.0))

    if shadow:
        sh = Image.new("RGBA", rot1.size, (5, 3, 10, 255))
        sh.putalpha(rot1.getchannel("A").point(lambda v: int(v * 0.78)))
        sh = sh.filter(ImageFilter.GaussianBlur(4.2))
        canvas.alpha_composite(sh, (px, py + 3))

    if glow_rgb is not None and glow_width > 0:
        aura = Image.new("RGBA", rot1.size, (*glow_rgb, 255))
        aura.putalpha(rot1.getchannel("A").point(lambda v: int(v * 0.42)))
        aura = aura.filter(ImageFilter.GaussianBlur(7.5))
        canvas.alpha_composite(aura, (px, py))

    canvas.alpha_composite(rot1, (px, py))


def _stamp_ornament(
    canvas: Any,
    sprite_im: Any,
    cx: float,
    cy: float,
    size: int,
    *,
    angle: float = 0.0,
    shadow: bool = True,
    shadow_offset: tuple[int, int] = (0, 4),
    shadow_blur: float = 5.0,
    opacity: float = 1.0,
    glow_rgb: tuple[int, int, int] | None = None,
    glow_scale: float = 1.35,
) -> None:
    """Stamp a hand-painted Blizzard ornament (gem, rivet, crest, seal, corner) centered at (cx, cy)."""
    from PIL import Image, ImageDraw, ImageFilter

    src = sprite_im.convert("RGBA")
    # Trim faint alpha-dust margins (alpha >= 40) so stray corner specks never offset ornament centering
    solid_bbox = src.getchannel("A").point(lambda v: 255 if v >= 40 else 0).getbbox()
    if solid_bbox:
        src = src.crop(solid_bbox)
    sc = max(1, int(size)) / float(max(src.width, src.height))
    nw, nh = max(1, int(round(src.width * sc))), max(1, int(round(src.height * sc)))
    im = src.resize((nw, nh), Image.Resampling.LANCZOS)
    if abs(angle) > 0.01:
        im = im.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    if opacity < 0.999:
        a = im.getchannel("A").point(lambda v: int(v * max(0.0, opacity)))
        im.putalpha(a)

    px = int(round(cx - im.width / 2.0))
    py = int(round(cy - im.height / 2.0))

    if glow_rgb is not None:
        gr = int(round(max(im.width, im.height) * glow_scale * 0.5))
        blur_g = max(4.0, gr * 0.28)
        pad_g = int(math.ceil(blur_g * 3.4)) + 16
        gl = Image.new("RGBA", (gr * 2 + pad_g * 2, gr * 2 + pad_g * 2), (0, 0, 0, 0))
        ImageDraw.Draw(gl).ellipse((pad_g, pad_g, pad_g + gr * 2, pad_g + gr * 2), fill=(*glow_rgb, 138))
        gl = gl.filter(ImageFilter.GaussianBlur(blur_g))
        canvas.alpha_composite(gl, (int(round(cx - gl.width / 2.0)), int(round(cy - gl.height / 2.0))))

    if shadow:
        pad = int(math.ceil(shadow_blur * 2.5)) + 6
        sh = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
        fill_sh = Image.new("RGBA", im.size, (4, 2, 8, 255))
        fill_sh.putalpha(im.getchannel("A").point(lambda v: int(v * 0.80)))
        sh.paste(fill_sh, (pad, pad))
        sh = sh.filter(ImageFilter.GaussianBlur(shadow_blur))
        canvas.alpha_composite(sh, (px - pad + shadow_offset[0], py - pad + shadow_offset[1]))

    canvas.alpha_composite(im, (px, py))


def _draw_textured_polyline(
    canvas: Any,
    pts: list[tuple[float, float]],
    beam_im: Any,
    *,
    thickness: int = 16,
    closed: bool = False,
    glow_rgb: tuple[int, int, int] | None = None,
    glow_width: int = 0,
    corner_sprite: Any | None = None,
    corner_size: int = 24,
    skip_endpoints: bool = True,
    rim_dark: bool = True,
    tint_rgb: tuple[int, int, int] | None = None,
    tint_strength: float = 0.0,
) -> None:
    """Draw a multi-segment polyline using hand-painted Blizzard beams + optional joint rivets/studs."""
    if len(pts) < 2:
        return
    segs = list(zip(pts[:-1], pts[1:]))
    if closed:
        segs.append((pts[-1], pts[0]))
    for p1, p2 in segs:
        _draw_textured_beam(
            canvas,
            p1,
            p2,
            beam_im,
            thickness=thickness,
            glow_rgb=glow_rgb,
            glow_width=glow_width,
            shadow=True,
            rim_dark=rim_dark,
            tint_rgb=tint_rgb,
            tint_strength=tint_strength,
        )
    if corner_sprite is not None:
        verts = pts if closed else (pts[1:-1] if skip_endpoints else pts)
        for vx, vy in verts:
            # Skip vertices outside visible inner frame
            if 10 <= vx <= CANVAS_W - 10 and 10 <= vy <= CANVAS_H - 10:
                _stamp_ornament(canvas, corner_sprite, vx, vy, corner_size, shadow=True, shadow_blur=4.0)


def _stamp_circular_ring(
    canvas: Any,
    ring_im: Any,
    cx: float,
    cy: float,
    outer_diam: int,
    *,
    shadow: bool = True,
    glow_rgb: tuple[int, int, int] | None = None,
    rotate_deg: float = 0.0,
) -> None:
    """Overlay a hand-painted Blizzard circular ring sprite cleanly centered at (cx, cy)."""
    _stamp_ornament(
        canvas,
        ring_im,
        cx,
        cy,
        outer_diam,
        angle=rotate_deg,
        shadow=shadow,
        shadow_offset=(0, 6),
        shadow_blur=8.0,
        glow_rgb=glow_rgb,
        glow_scale=1.14,
    )


def _offset_polygon_inward(poly: list[tuple[float, float]], offset_px: float) -> list[tuple[float, float]]:
    """Compute exact mitred inward-offset polygon via analytical edge-normal intersection (zero overlapping bars!)."""
    n = len(poly)
    if n < 3 or abs(offset_px) < 1e-4:
        return list(poly)
    # Determine winding (signed area > 0 means clockwise in screen coords Y-down)
    area2 = 0.0
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        area2 += (x1 * y2 - x2 * y1)
    sign = 1.0 if area2 >= 0.0 else -1.0

    # Shifted edge lines anchored at BOTH endpoints: (start_shifted, end_shifted, dir_vec)
    shifted: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float]]] = []
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        ln = max(1e-6, math.hypot(dx, dy))
        ux, uy = dx / ln, dy / ln
        # Inward normal for clockwise Y-down polygon is (-uy, ux)
        nx, ny = -uy * sign, ux * sign
        shifted.append(((x1 + nx * offset_px, y1 + ny * offset_px), (x2 + nx * offset_px, y2 + ny * offset_px), (ux, uy)))

    out: list[tuple[float, float]] = []
    for i in range(n):
        (_, p1_end, d1) = shifted[(i - 1) % n]
        (p2_start, _, d2) = shifted[i]
        det = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(det) < 1e-5:
            out.append(p2_start)
        else:
            rx, ry = p2_start[0] - p1_end[0], p2_start[1] - p1_end[1]
            t = (rx * d2[1] - ry * d2[0]) / det
            # Clamp extreme mitre spikes on very acute angles (measured from vertex i!)
            max_t = abs(offset_px) * 3.5
            t = max(-max_t, min(max_t, t))
            out.append((p1_end[0] + d1[0] * t, p1_end[1] + d1[1] * t))
    return out


def _tile_texture_to(tex: Any, w: int, h: int) -> Any:
    from PIL import Image

    src = tex.convert("RGB")
    tw, th = src.size
    out = Image.new("RGB", (w, h))
    for y in range(0, h, th):
        for x in range(0, w, tw):
            out.paste(src, (x, y))
    return out


def _draw_masked_metal_poly(
    canvas: Any,
    poly: list[tuple[float, float]],
    metal_tex: Any | None,
    *,
    width_px: float = 11.0,
    fallback_rgb: tuple[int, int, int] = (206, 160, 72),
    accent_rgb: tuple[int, int, int] | None = None,
    shadow: bool = True,
) -> None:
    """Render a seamless 2x-supersampled architectural mitred Blizzard metalwork frame around `poly`."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    w, h = canvas.size
    s = 2
    sw, sh = w * s, h * s
    outer = [(x * s, y * s) for x, y in poly]
    mid_in = _offset_polygon_inward(outer, width_px * s * 0.50)
    inner = _offset_polygon_inward(outer, width_px * s)
    outer_rim = _offset_polygon_inward(outer, -2.5 * s)
    inner_rim = _offset_polygon_inward(outer, (width_px + 1.8) * s)

    def poly_band(p_out: list[tuple[float, float]], p_in: list[tuple[float, float]]) -> Any:
        m = Image.new("L", (sw, sh), 0)
        md = ImageDraw.Draw(m)
        md.polygon(p_out, fill=255)
        md.polygon(p_in, fill=0)
        return m

    frame2 = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))

    # 1. Crisp forged dark-iron bevel casing outside & inside the gold band
    casing_m = poly_band(outer_rim, inner_rim)
    casing = Image.new("RGBA", (sw, sh), (18, 12, 8, 255))
    casing.putalpha(casing_m)
    frame2 = Image.alpha_composite(frame2, casing)

    # 2. Genuine hand-painted Blizzard metalwork texture mapped onto the seamless mitred frame band!
    band_m = poly_band(outer, inner)
    if metal_tex is not None:
        tex_rgb = _tile_texture_to(metal_tex, sw, sh)
    else:
        tex_rgb = Image.new("RGB", (sw, sh), fallback_rgb)
    band_rgba = tex_rgb.convert("RGBA")
    band_rgba.putalpha(band_m)
    frame2 = Image.alpha_composite(frame2, band_rgba)

    # 3. Sculpted 3D chamfered metallic bevel: burnished bright outer facet + warm shaded inner facet!
    outer_facet_m = poly_band(outer, mid_in)
    hi_band = Image.new("RGBA", (sw, sh), (255, 240, 188, 72))
    hi_band.putalpha(ImageChops.multiply(outer_facet_m, hi_band.getchannel("A")))
    frame2 = Image.alpha_composite(frame2, hi_band)

    inner_facet_m = poly_band(mid_in, inner)
    lo_band = Image.new("RGBA", (sw, sh), (24, 14, 6, 86))
    lo_band.putalpha(ImageChops.multiply(inner_facet_m, lo_band.getchannel("A")))
    frame2 = Image.alpha_composite(frame2, lo_band)

    # Razor-sharp specular ridge line right down the mitred chamfer crease!
    ridge = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    ImageDraw.Draw(ridge).line(mid_in + [mid_in[0]], fill=(255, 244, 205, 195), width=3)
    frame2 = Image.alpha_composite(frame2, ridge)

    # Optional subtle colored energy inlay hugging the inner bevel edge
    if accent_rgb is not None:
        inlay = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        ImageDraw.Draw(inlay).line(inner + [inner[0]], fill=(*accent_rgb, 190), width=4)
        frame2 = Image.alpha_composite(frame2, inlay.filter(ImageFilter.GaussianBlur(1.5)))

    frame1 = frame2.resize((w, h), Image.Resampling.LANCZOS)
    if shadow:
        sh_im = Image.new("RGBA", (w, h), (4, 2, 8, 255))
        sh_im.putalpha(frame1.getchannel("A").point(lambda v: int(v * 0.72)))
        sh_im = sh_im.filter(ImageFilter.GaussianBlur(5.0))
        canvas.alpha_composite(sh_im, (0, 4))
    canvas.alpha_composite(frame1)


def _draw_masked_metal_ring(
    canvas: Any,
    cx: float,
    cy: float,
    inner_r: float,
    ring_w: float,
    metal_tex: Any | None,
    *,
    fallback_rgb: tuple[int, int, int] = (188, 142, 62),
    accent_rgb: tuple[int, int, int] | None = None,
    shadow: bool = True,
    glow_ring_im: Any | None = None,
) -> None:
    """Render a sleek 2x-supersampled circular Blizzard metalwork ring with chamfered 3D bevels & optional Screen glow."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    w, h = canvas.size
    s = 2
    sw, sh = w * s, h * s
    c2x, c2y = cx * s, cy * s
    ri = inner_r * s
    ro = (inner_r + ring_w) * s
    rm = (inner_r + ring_w * 0.48) * s
    ro_rim = ro + 3.0 * s
    ri_rim = max(2.0, ri - 2.0 * s)

    def circle_band(r_out: float, r_in: float) -> Any:
        m = Image.new("L", (sw, sh), 0)
        md = ImageDraw.Draw(m)
        md.ellipse((c2x - r_out, c2y - r_out, c2x + r_out, c2y + r_out), fill=255)
        md.ellipse((c2x - r_in, c2y - r_in, c2x + r_in, c2y + r_in), fill=0)
        return m

    ring2 = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))

    # 1. Forged dark metallic bevel casing
    cm = circle_band(ro_rim, ri_rim)
    cas = Image.new("RGBA", (sw, sh), (12, 9, 14, 255))
    cas.putalpha(cm)
    ring2 = Image.alpha_composite(ring2, cas)

    # 2. Genuine hand-painted Blizzard metalwork texture mapped cleanly onto the ring band
    bm = circle_band(ro, ri)
    tex_rgb = _tile_texture_to(metal_tex, sw, sh) if metal_tex is not None else Image.new("RGB", (sw, sh), fallback_rgb)
    band = tex_rgb.convert("RGBA")
    band.putalpha(bm)
    ring2 = Image.alpha_composite(ring2, band)

    # 3. 3D chamfered bevel highlights (outer bright bevel + inner shaded recess + bright specular ridge)
    ofm = circle_band(ro, rm)
    hi = Image.new("RGBA", (sw, sh), (255, 240, 192, 68))
    hi.putalpha(ImageChops.multiply(ofm, hi.getchannel("A")))
    ring2 = Image.alpha_composite(ring2, hi)

    ifm = circle_band(rm, ri)
    lo = Image.new("RGBA", (sw, sh), (14, 8, 6, 88))
    lo.putalpha(ImageChops.multiply(ifm, lo.getchannel("A")))
    ring2 = Image.alpha_composite(ring2, lo)

    ridge = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    ImageDraw.Draw(ridge).ellipse((c2x - rm, c2y - rm, c2x + rm, c2y + rm), outline=(255, 244, 210, 185), width=3)
    ring2 = Image.alpha_composite(ring2, ridge)

    if accent_rgb is not None:
        inlay = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        ImageDraw.Draw(inlay).ellipse((c2x - ri, c2y - ri, c2x + ri, c2y + ri), outline=(*accent_rgb, 215), width=5)
        ring2 = Image.alpha_composite(ring2, inlay.filter(ImageFilter.GaussianBlur(2.0)))

    ring1 = ring2.resize((w, h), Image.Resampling.LANCZOS)
    if shadow:
        sh_im = Image.new("RGBA", (w, h), (3, 2, 8, 255))
        sh_im.putalpha(ring1.getchannel("A").point(lambda v: int(v * 0.78)))
        sh_im = sh_im.filter(ImageFilter.GaussianBlur(7.5))
        canvas.alpha_composite(sh_im, (0, 5))
    canvas.alpha_composite(ring1)

    # Optional genuine Blizzard luminous energy ring tinted softly along inner rim
    if glow_ring_im is not None and accent_rgb is not None:
        g_diam = int(round((inner_r + ring_w * 0.25) * 2.24))
        g_tinted = _tint_rgba_sprite(glow_ring_im, accent_rgb, strength=0.78)
        g_rs = g_tinted.resize((g_diam, g_diam), Image.Resampling.LANCZOS)
        g_rs.putalpha(g_rs.getchannel("A").point(lambda v: int(v * 0.58)))
        canvas.alpha_composite(g_rs, (int(round(cx - g_diam / 2.0)), int(round(cy - g_diam / 2.0))))


def _ensure_cutout_rgba(raw_slot: Any, base_dir: Path, cache_dir: Path) -> Any:
    """Return a clean RGBA foreground cutout of a hero/minion slot.

    If the source PNG already has real transparency (min alpha < 250), uses it directly.
    Otherwise runs PhotoCraft's neural background remover (`photocraft_bridge.py cutout`)
    with SHA1 disk caching; falls back gracefully to a feathered radial cutout when offline.
    """
    from PIL import Image, ImageEnhance, ImageOps

    cfg = _slot_cfg(raw_slot)
    path = _resolve_path(cfg["path"], base_dir)
    with Image.open(path) as raw_im:
        if raw_im.mode == "RGBA":
            lo, _ = raw_im.getchannel("A").getextrema()
            if lo < 240:
                im = raw_im.convert("RGBA")
                if cfg.get("mirror"):
                    im = ImageOps.mirror(im)
                return im

    # Attempt PhotoCraft neural cutout with persistent cache
    cli = photocraft_bridge.find_photocraft_cli()
    if cli is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        st = path.stat() if path.is_file() else None
        crop_sig = (
            f"{cfg.get('crop_top', 0)}|{cfg.get('crop_bottom', 0)}|"
            f"{cfg.get('crop_left', 0)}|{cfg.get('crop_right', 0)}"
        )
        key_raw = f"{path.resolve()}|{st.st_size if st else 0}|{st.st_mtime_ns if st else 0}|{crop_sig}|cutout_v2"
        digest = hashlib.sha1(key_raw.encode("utf-8")).hexdigest()[:16]
        cached = cache_dir / f"{path.stem}_{digest}_cutout.png"
        if not cached.is_file():
            # Trim white bars + apply user crops before neural cutout for cleanest result
            tmp_in = cache_dir / f"_in_{digest}.png"
            pre = _load_slot_image(cfg, base_dir)
            pre.convert("RGB").save(tmp_in)
            try:
                argv = [
                    sys.executable,
                    str(SCRIPT_DIR / "photocraft_bridge.py"),
                    "--cli",
                    str(cli),
                    "cutout",
                    str(tmp_in),
                    "--out",
                    str(cached),
                    "--clean-islands",
                    "--decontaminate",
                    "--trim-alpha",
                ]
                proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
                if proc.returncode != 0 or not cached.is_file():
                    cached.unlink(missing_ok=True)
            finally:
                tmp_in.unlink(missing_ok=True)
        if cached.is_file():
            with Image.open(cached) as cut_im:
                im = cut_im.convert("RGBA")
                # Check both non-empty alpha AND guard against uncut rectangular backgrounds!
                a_ch = im.getchannel("A")
                w_c, h_c = im.size
                a_bytes = a_ch.tobytes()
                opaque_ratio = sum(1 for v in a_bytes if v > 32) / max(1, len(a_bytes))
                if opaque_ratio >= 0.06:
                    # Measure how much of the top + upper side perimeter is solidly opaque (sign of uncut square bg)
                    top_band = [a_bytes[x] for x in range(w_c)]
                    side_h = max(1, int(h_c * 0.65))
                    left_band = [a_bytes[y * w_c] for y in range(side_h)]
                    right_band = [a_bytes[y * w_c + (w_c - 1)] for y in range(side_h)]
                    top_op = sum(1 for v in top_band if v > 128) / max(1, len(top_band))
                    side_op = (
                        sum(1 for v in left_band if v > 128) + sum(1 for v in right_band if v > 128)
                    ) / max(1, len(left_band) + len(right_band))
                    if top_op > 0.55 or side_op > 0.58:
                        # Softly feather stubborn rectangular edges so ZERO hard box ever appears!
                        feath = _radial_soft_mask(w_c, h_c, cx_rel=0.50, cy_rel=0.52, rx_rel=0.49, ry_rel=0.50, power=1.55, flat_core=0.52)
                        fb = feath.tobytes()
                        merged = bytes((a_bytes[i] * fb[i]) // 255 for i in range(len(a_bytes)))
                        im.putalpha(Image.frombytes("L", (w_c, h_c), merged))
                    if cfg.get("mirror"):
                        im = ImageOps.mirror(im)
                    return im

    # Offline / fallback: clean radial portrait vignette preserving full character core
    im = _load_slot_image(cfg, base_dir).convert("RGBA")
    im.putalpha(_radial_soft_mask(im.width, im.height, cx_rel=0.5, cy_rel=0.45, rx_rel=0.48, ry_rel=0.48, power=1.7, flat_core=0.55))
    return im


def _render_speech_bubble(
    bubble_im: Any | None,
    text: str,
    width_px: int,
    *,
    font_path: Path | None = None,
    text_rgb: tuple[int, int, int] = (24, 16, 10),
    tail_side: str = "bl",
) -> Any:
    """Render crisp multi-line Hearthstone Cyrillic/Latin text inside a genuine Blizzard speech bubble."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    if bubble_im is not None:
        src = bubble_im.convert("RGBA")
        # Reshape Blizzard's square-ish speech sprite into the sleek wide prime-Manacost Hearthstone oval (~1.72:1)!
        nat_ratio = src.height / float(max(1, src.width))
        if tail_side in ("bl", "br", "ul", "ur") and nat_ratio > 0.66:
            bh = max(44, int(round(width_px * 0.59)))
        else:
            bh = max(40, int(round(width_px * nat_ratio)))
        bubble = src.resize((width_px, bh), Image.Resampling.LANCZOS)
    else:
        # Clean procedural parchment bubble fallback for offline unit tests
        bh = int(round(width_px * 0.59))
        bubble = Image.new("RGBA", (width_px, bh), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bubble)
        bd.rounded_rectangle((8, 8, width_px - 8, int(bh * 0.78)), radius=int(bh * 0.36), fill=(242, 232, 206, 255), outline=(64, 46, 30, 255), width=5)
        if tail_side.endswith("l"):
            bd.polygon([(int(width_px * 0.24), int(bh * 0.72)), (int(width_px * 0.14), bh - 6), (int(width_px * 0.36), int(bh * 0.75))], fill=(242, 232, 206, 255))
        else:
            bd.polygon([(int(width_px * 0.76), int(bh * 0.72)), (int(width_px * 0.86), bh - 6), (int(width_px * 0.64), int(bh * 0.75))], fill=(242, 232, 206, 255))

    lines = [ln.strip() for ln in text.replace("\\n", "\n").splitlines() if ln.strip()]
    if not lines:
        return bubble

    # Auto-measure exact bright cream oval interior so text is 100% dead-centered with crisp margins on ALL variants!
    box_x0, box_x1 = int(width_px * 0.22), int(width_px * 0.88)
    box_y0, box_y1 = int(bh * 0.14), int(bh * 0.58)
    if bubble_im is not None:
        sw_m = 160
        sh_m = max(40, int(round(bh * sw_m / float(max(1, width_px)))))
        sm = bubble.resize((sw_m, sh_m), Image.Resampling.BILINEAR)
        spx = sm.load()
        probe_y = int(sh_m * 0.34) if tail_side in ("bl", "br") else (int(sh_m * 0.64) if tail_side in ("ul", "ur") else sh_m // 2)
        row_xs = [x for x in range(sw_m) if spx[x, probe_y][3] > 235 and spx[x, probe_y][0] > 195 and spx[x, probe_y][1] > 185]
        if len(row_xs) >= 16:
            cx_m = (min(row_xs) + max(row_xs)) // 2
            col_ys = [y for y in range(sh_m) if spx[cx_m, y][3] > 235 and spx[cx_m, y][0] > 195 and spx[cx_m, y][1] > 185]
            if len(col_ys) >= 12:
                rx0, rx1 = min(row_xs) / float(sw_m), max(row_xs) / float(sw_m)
                ry0, ry1 = min(col_ys) / float(sh_m), max(col_ys) / float(sh_m)
                rw, rh = rx1 - rx0, ry1 - ry0
                box_x0 = int(round(width_px * (rx0 + rw * 0.14)))
                box_x1 = int(round(width_px * (rx1 - rw * 0.14)))
                box_y0 = int(round(bh * (ry0 + rh * 0.16)))
                box_y1 = int(round(bh * (ry1 - rh * 0.16)))
    else:
        if tail_side in ("bl", "br"):
            box_x0, box_x1 = int(width_px * 0.16), int(width_px * 0.84)
            box_y0, box_y1 = int(bh * 0.14), int(bh * 0.62)
        elif tail_side in ("ul", "ur"):
            box_x0, box_x1 = int(width_px * 0.16), int(width_px * 0.84)
            box_y0, box_y1 = int(bh * 0.34), int(bh * 0.82)
        elif tail_side == "left":
            box_x0, box_x1 = int(width_px * 0.24), int(width_px * 0.86)
            box_y0, box_y1 = int(bh * 0.18), int(bh * 0.78)
        else:
            box_x0, box_x1 = int(width_px * 0.14), int(width_px * 0.76)
            box_y0, box_y1 = int(bh * 0.18), int(bh * 0.78)
    max_tw = max(40, box_x1 - box_x0)
    max_th = max(24, box_y1 - box_y0)

    # Resolve font (prefer Blizzard BNT85.ttf Russian Belwe -> Belwe.ttf -> Georgia Bold / Arial Bold)
    font_candidates: list[Path] = []
    if font_path and font_path.is_file():
        font_candidates.append(font_path)
    for win_f in (
        Path(r"C:\Windows\Fonts\georgiab.ttf"),
        Path(r"C:\Windows\Fonts\timesbd.ttf"),
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
    ):
        if win_f.is_file():
            font_candidates.append(win_f)

    def load_font(sz: int) -> Any:
        for fp in font_candidates:
            try:
                return ImageFont.truetype(str(fp), sz)
            except OSError:
                continue
        return ImageFont.load_default()

    # Auto-fit largest font size that fits cleanly inside the parchment oval
    draw = ImageDraw.Draw(bubble)
    chosen_font = load_font(24)
    chosen_spacing = 6
    for sz in range(int(max_th * 0.62), 14, -2):
        fnt = load_font(sz)
        sp = max(4, int(sz * 0.16))
        joined = "\n".join(lines)
        bb = draw.multiline_textbbox((0, 0), joined, font=fnt, spacing=sp, align="center")
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        if tw <= max_tw and th <= max_th:
            chosen_font = fnt
            chosen_spacing = sp
            break

    joined = "\n".join(lines)
    bb = draw.multiline_textbbox((0, 0), joined, font=chosen_font, spacing=chosen_spacing, align="center")
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = box_x0 + (max_tw - tw) / 2.0 - bb[0]
    ty = box_y0 + (max_th - th) / 2.0 - bb[1]

    # Subtle warm ink emboss + crisp dark Warcraft lettering
    draw.multiline_text((tx, ty + 1.5), joined, font=chosen_font, fill=(255, 250, 236, 175), spacing=chosen_spacing, align="center")
    draw.multiline_text((tx, ty), joined, font=chosen_font, fill=(*text_rgb, 255), spacing=chosen_spacing, align="center")
    return bubble


def _ribbon_font_candidates(font_path: Path | None) -> list[Path]:
    cands: list[Path] = []
    if font_path and font_path.is_file():
        cands.append(font_path)
    for win_f in (
        Path(r"C:\Windows\Fonts\georgiab.ttf"),
        Path(r"C:\Windows\Fonts\timesbd.ttf"),
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
    ):
        if win_f.is_file():
            cands.append(win_f)
    return cands


def _load_font_size(font_candidates: list[Path], sz: int) -> Any:
    from PIL import ImageFont

    for fp in font_candidates:
        try:
            return ImageFont.truetype(str(fp), sz)
        except OSError:
            continue
    return ImageFont.load_default()


def _measure_ribbon_velvet_box(banner: Any) -> tuple[int, int, int, int]:
    """Auto-measure the true central velvet panel (excluding dropped curled side wings & gold borders!)."""
    rw, rh = banner.size
    cx = rw // 2
    px = banner.load()
    opaque_ys = [y for y in range(rh) if px[cx, y][3] > 215]
    if len(opaque_ys) >= 12:
        top_y, bot_y = min(opaque_ys), max(opaque_ys)
    else:
        top_y, bot_y = int(rh * 0.04), int(rh * 0.68)
    body_h = max(16, bot_y - top_y)
    # Inset strictly inside the upper & lower gold trim rails (~18% each) so text sits dead-center in the velvet!
    box_y0 = int(round(top_y + body_h * 0.17))
    box_y1 = int(round(bot_y - body_h * 0.19))
    box_x0 = int(round(rw * 0.21))
    box_x1 = int(round(rw * 0.79))
    return box_x0, box_y0, box_x1, box_y1


def _fit_ribbon_font_size(
    label: str,
    box_w: int,
    box_h: int,
    font_candidates: list[Path],
    *,
    max_cap: int | None = None,
) -> int:
    from PIL import Image, ImageDraw

    tmp = ImageDraw.Draw(Image.new("RGBA", (16, 16), (0, 0, 0, 0)))
    hi = min(int(box_h * 0.84), max_cap) if max_cap is not None else int(box_h * 0.84)
    for sz in range(max(12, hi), 11, -1):
        fnt = _load_font_size(font_candidates, sz)
        bb = tmp.textbbox((0, 0), label, font=fnt)
        if (bb[2] - bb[0]) <= box_w and (bb[3] - bb[1]) <= box_h:
            return sz
    return 12


def _render_ribbon_banner(
    ribbon_im: Any | None,
    width_px: int,
    *,
    label: str = "",
    font_path: Path | None = None,
    font_size: int | None = None,
    fallback_rgb: tuple[int, int, int] = (146, 28, 34),
    text_rgb: tuple[int, int, int] = (255, 244, 210),
    gem_im: Any | None = None,
) -> Any:
    """Render an authentic Blizzard hand-painted curved gold-trimmed scroll ribbon with dead-centered Hearthstone lettering."""
    from PIL import Image, ImageDraw

    if ribbon_im is not None:
        src = ribbon_im.convert("RGBA")
        bb = src.getbbox()
        if bb:
            src = src.crop(bb)
        rw = max(120, int(width_px))
        rh = max(48, int(round(rw * src.height / float(max(1, src.width)))))
        banner = src.resize((rw, rh), Image.Resampling.LANCZOS)
    else:
        rw = max(120, int(width_px))
        rh = max(48, int(round(rw * 0.31)))
        banner = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
        bd = ImageDraw.Draw(banner)
        bd.rounded_rectangle((int(rw * 0.08), int(rh * 0.08), int(rw * 0.92), int(rh * 0.72)), radius=14, fill=(*fallback_rgb, 255), outline=(218, 174, 78, 255), width=5)

    box_x0, box_y0, box_x1, box_y1 = _measure_ribbon_velvet_box(banner)
    max_tw = max(32, box_x1 - box_x0)
    max_th = max(16, box_y1 - box_y0)

    clean_label = str(label or "").strip()
    if clean_label:
        cands = _ribbon_font_candidates(font_path)
        sz = _fit_ribbon_font_size(clean_label, max_tw, max_th, cands, max_cap=font_size)
        chosen_font = _load_font_size(cands, sz)
        draw = ImageDraw.Draw(banner)
        bb = draw.textbbox((0, 0), clean_label, font=chosen_font)
        tx = (box_x0 + box_x1) / 2.0 - (bb[0] + bb[2]) / 2.0
        ty = (box_y0 + box_y1) / 2.0 - (bb[1] + bb[3]) / 2.0

        # Crisp dark carved outline + subtle drop shadow + warm gilded ivory lettering
        for ox, oy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, -1), (-1, 1), (1, 1), (0, 2.5)):
            draw.text((tx + ox, ty + oy), clean_label, font=chosen_font, fill=(14, 7, 4, 230))
        draw.text((tx, ty), clean_label, font=chosen_font, fill=(*text_rgb, 255))
    elif gem_im is not None:
        _stamp_ornament(banner, gem_im, (box_x0 + box_x1) / 2.0, (box_y0 + box_y1) / 2.0, int(max_th * 1.15), shadow=True, shadow_blur=4.0)
    return banner


def _chrome_steps(spec: dict[str, Any]) -> list[dict[str, Any]]:
    chrome = spec.get("chrome") or {}
    cls_raw = chrome.get("class") or chrome.get("hero_class")
    default_mode = "standard-class" if cls_raw else "battlegrounds"
    mode = chrome.get("mode", default_mode)
    preset = CHROME_PRESETS.get(mode, CHROME_PRESETS["battlegrounds"])
    hide = list(chrome.get("hide", preset["hide"]))
    show = list(chrome.get("show", preset["show"]))

    def _set_visible(layer_id: int, visible: bool) -> None:
        if visible:
            if layer_id in hide:
                hide.remove(layer_id)
            if layer_id not in show:
                show.append(layer_id)
        else:
            if layer_id in show:
                show.remove(layer_id)
            if layer_id not in hide:
                hide.append(layer_id)

    if cls_raw:
        key = str(cls_raw).strip().lower()
        if key not in CLASS_CHROME_MAP:
            raise ValueError(f"Unknown Hearthstone class {cls_raw!r}; expected one of {sorted(CLASS_CHROME_MAP)}")
        cid, fid = CLASS_CHROME_MAP[key]
        # Hide BG/other icons and all non-selected class icons & flags to prevent PSD default layer bleed
        for lid in (355, 354):
            _set_visible(lid, False)
        for lid in ALL_CLASS_ICON_LAYERS:
            _set_visible(lid, lid == cid)
        for lid in ALL_CLASS_FLAG_LAYERS:
            _set_visible(lid, lid == fid)
        for lid in (387, 386, 326):
            _set_visible(lid, True)
        if chrome.get("dk_rune") and cid == 385:
            rid = int(chrome["dk_rune"])
            for lid in DK_RUNE_LAYERS:
                _set_visible(lid, lid == rid)

    if "vip" in chrome:
        is_vip = bool(chrome["vip"])
        _set_visible(391, is_vip)
        _set_visible(389, not is_vip)

    if chrome.get("wild"):
        _set_visible(307, True)

    if chrome.get("class_layer"):
        cid = int(chrome["class_layer"])
        _set_visible(386, True)
        _set_visible(cid, True)
    if chrome.get("flag_layer"):
        fid = int(chrome["flag_layer"])
        if fid != 324:
            _set_visible(324, False)
        _set_visible(326, True)
        _set_visible(fid, True)

    shadow_op = float(chrome.get("shadow_opacity", preset["shadow_opacity"]))
    return [
        {"cmd": "layer.setProps", "params": {"layers": hide, "visible": False}},
        {"cmd": "layer.setProps", "params": {"layers": show, "visible": True}},
        {"cmd": "layer.setProps", "params": {"layer": 283, "opacity": shadow_op}},
    ]


# ==============================================================================
# TEMPLATE 1: TORN-PARCHMENT (non-panel organic rip + gears + curved claw rips)
# ==============================================================================
def _prepare_torn_parchment(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageDraw, ImageFilter

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H

    # Base diorama scene (100% seamless, zero panel lines)
    bg_im = _load_slot_image(slots["bg"], base_dir)
    bg_cfg = _slot_cfg(slots["bg"])
    bg_fit = _fit_cover(bg_im, w, h, float(bg_cfg.get("ax", 0.45)), float(bg_cfg.get("ay", 0.45)))
    tint_mul = opts.get("bg_tint_rgb")
    if tint_mul and len(tint_mul) == 3:
        raw = bg_fit.tobytes()
        mr, mg, mb = float(tint_mul[0]), float(tint_mul[1]), float(tint_mul[2])
        out = bytearray(len(raw))
        for i in range(0, len(raw), 3):
            out[i] = min(255, int(raw[i] * mr))
            out[i + 1] = min(255, int(raw[i + 1] * mg))
            out[i + 2] = min(255, int(raw[i + 2] * mb))
        bg_fit = Image.frombytes("RGB", bg_fit.size, bytes(out))
    blur_r = float(opts.get("bg_blur", 1.3))
    if blur_r > 0:
        bg_fit = bg_fit.filter(ImageFilter.GaussianBlur(blur_r))
    diorama = bg_fit.convert("RGBA")

    if "left" in slots and slots["left"]:
        lc = _slot_cfg(slots["left"])
        lim = _load_slot_image(slots["left"], base_dir)
        lrs = _fit_cover(lim, int(lc.get("w", 455)), int(lc.get("h", 485)), float(lc.get("ax", 0.52)), float(lc.get("ay", 0.35))).convert("RGBA")
        lrs.putalpha(_radial_soft_mask(lrs.width, lrs.height, cx_rel=0.45, cy_rel=0.46, power=1.6, flat_core=0.52))
        diorama.alpha_composite(lrs, (int(lc.get("x", 105)), int(lc.get("y", 68))))

    if "right" in slots and slots["right"]:
        rc = _slot_cfg(slots["right"])
        rim = _load_slot_image(slots["right"], base_dir)
        rrs = _fit_cover(rim, int(rc.get("w", 430)), int(rc.get("h", 480)), float(rc.get("ax", 0.48)), float(rc.get("ay", 0.35))).convert("RGBA")
        rrs.putalpha(_radial_soft_mask(rrs.width, rrs.height, cx_rel=0.54, cy_rel=0.47, power=1.6, flat_core=0.52))
        diorama.alpha_composite(rrs, (int(rc.get("x", w - 550)), int(rc.get("y", 70))))

    cc = _slot_cfg(slots["center"])
    cim = _load_slot_image(slots["center"], base_dir)
    crs = _fit_cover(cim, int(cc.get("w", 490)), int(cc.get("h", 470)), float(cc.get("ax", 0.52)), float(cc.get("ay", 0.44))).convert("RGBA")
    crs.putalpha(_radial_soft_mask(crs.width, crs.height, cx_rel=0.50, cy_rel=0.48, power=1.6, flat_core=0.55))
    diorama.alpha_composite(crs, (int(cc.get("x", 588 - crs.width // 2)), int(cc.get("y", 138))))

    p_diorama = work_dir / "tpl_torn_diorama.png"
    diorama.convert("RGBA").save(p_diorama)

    parch_path = _resolve_path(_slot_cfg(slots["parchment"])["path"], base_dir) if slots.get("parchment") else None
    gear_path = _resolve_path(_slot_cfg(slots["gear"])["path"], base_dir) if slots.get("gear") else None
    glow_color = opts.get("glow_color", "#38bdf8")

    torn = photocraft_bridge.build_torn_parchment_overlay(
        width=w,
        height=h,
        parchment_path=parch_path,
        gear_path=gear_path,
        center=(float(opts.get("center_x", 588)), float(opts.get("center_y", 322))),
        hole_rx=float(opts.get("hole_rx", 442.0)),
        hole_ry=float(opts.get("hole_ry", 262.0)),
        roughness=float(opts.get("roughness", 0.125)),
        lip_px=int(opts.get("lip_px", 7)),
        claw_rips=bool(opts.get("claw_rips", True)),
        glow_color=glow_color,
        seed=int(opts.get("seed", 15)),
    )
    p_torn = work_dir / "tpl_torn_parchment.png"
    torn.save(p_torn)

    steps = _chrome_steps(spec) + [
        {"cmd": "layer.select", "params": {"layer": 283}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_diorama), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Diorama_Scene"}},
        {"cmd": "layer.moveTo", "params": {"target": 283, "position": "below"}},
    ]
    aura_op = int(opts.get("center_aura_opacity", 0))
    prev_layer = "Tpl_Diorama_Scene"
    if aura_op > 0:
        steps.extend([
            {"cmd": "layer.select", "params": {"name": prev_layer}},
            {"cmd": "gradient.fill.create", "params": {
                "from": [588, 330], "to": [860, 330], "style": "radial",
                "stops": [[0.0, glow_color or "#7dd3fc"], [0.55, opts.get("aura_mid_color", "#0284c7")], [1.0, "#000000"]],
                "transparency": [[0.0, 44], [0.65, 16], [1.0, 0]],
                "mode": "screen", "opacity": aura_op,
            }},
            {"cmd": "layer.setProps", "params": {"name": "Tpl_Center_Aura"}},
        ])
        prev_layer = "Tpl_Center_Aura"
    steps.extend([
        {"cmd": "layer.select", "params": {"name": prev_layer}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_torn), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Torn_Parchment_Overlay"}},
    ])

    if opts.get("motes", True):
        rng = random.Random(int(opts.get("seed", 15)) + 4)
        motes = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        md = ImageDraw.Draw(motes)
        gc = _parse_hex(glow_color or "#7dd3fc")
        for _ in range(24):
            mx = rng.uniform(155, w - 155)
            my = rng.uniform(95, h - 70)
            rad = rng.uniform(1.8, 4.4)
            col = gc if rng.random() < 0.72 else (255, 224, 160)
            md.ellipse([mx - rad, my - rad, mx + rad, my + rad], fill=(*col, rng.randint(90, 175)))
        motes = motes.filter(ImageFilter.GaussianBlur(2.8))
        p_motes = work_dir / "tpl_torn_motes.png"
        motes.save(p_motes)
        steps.extend([
            {"cmd": "layer.select", "params": {"name": "Tpl_Torn_Parchment_Overlay"}},
            {"cmd": "file.placeEmbedded", "params": {"path": str(p_motes), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
            {"cmd": "layer.setProps", "params": {"name": "Tpl_Soft_Motes", "blend": "Screen"}},
        ])
    return steps


# ==============================================================================
# TEMPLATE 2: WINGED-V (wide inverted-V dragon/hero chevron + 4 synergy wings)
# ==============================================================================
def _prepare_winged_v(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageDraw, ImageFilter

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H
    kit = _resolve_frame_kit(spec, base_dir)
    beam_main = _load_kit_image(kit, "beam_ice_iron", fallback_key="beam_iron")
    beam_sub = _load_kit_image(kit, "beam_iron", fallback_key="beam_steel")
    rivet_joint = _load_kit_image(kit, "rivet_steel", fallback_key="rivet_iron")

    slash_L = [(302, 0), (350, 198), (376, 304), (446, h)]
    slash_R = [(874, 0), (826, 198), (800, 304), (730, h)]
    poly_left = [(0, 0)] + slash_L + [(0, h)]
    poly_right = slash_R + [(w, h), (w, 0)]
    poly_center = slash_L + list(reversed(slash_R))

    # Left Wing (top_left + bottom_left)
    tl_cfg, bl_cfg = _slot_cfg(slots["top_left"]), _slot_cfg(slots["bottom_left"])
    tl_im = _fit_cover(_load_slot_image(slots["top_left"], base_dir), 390, 340, float(tl_cfg.get("ax", 0.55)), float(tl_cfg.get("ay", 0.14)))
    bl_im = _fit_cover(_load_slot_image(slots["bottom_left"], base_dir), 455, 325, float(bl_cfg.get("ax", 0.45)), float(bl_cfg.get("ay", 0.18)))
    left_full = Image.new("RGBA", (w, h), (12, 20, 48, 255))
    left_full.paste(tl_im, (0, 0))
    bl_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bl_layer.paste(bl_im, (0, h - 325))
    bl_layer.putalpha(_poly_mask([(0, 294), (376, 304), (455, h), (0, h)]))
    left_full.alpha_composite(bl_layer)
    l_seam_rgb = _parse_hex(opts.get("left_seam_color", "#60cdff"))
    if beam_sub is not None:
        _draw_textured_beam(left_full, (0, 294), (384, 304.2), beam_sub, thickness=15, glow_rgb=l_seam_rgb, glow_width=2)
    else:
        left_full.alpha_composite(_supersampled_seam([(0, 294), (376, 304)], l_seam_rgb))
    left_full.putalpha(_poly_mask(poly_left))
    p_left = work_dir / "tpl_winged_left.png"
    left_full.save(p_left)

    # Right Wing (top_right + bottom_right)
    tr_cfg, br_cfg = _slot_cfg(slots["top_right"]), _slot_cfg(slots["bottom_right"])
    tr_im = _fit_cover(_load_slot_image(slots["top_right"], base_dir), 390, 340, float(tr_cfg.get("ax", 0.46)), float(tr_cfg.get("ay", 0.16)))
    br_im = _fit_cover(_load_slot_image(slots["bottom_right"], base_dir), 455, 325, float(br_cfg.get("ax", 0.52)), float(br_cfg.get("ay", 0.16)))
    right_full = Image.new("RGBA", (w, h), (18, 12, 42, 255))
    right_full.paste(tr_im, (w - 390, 0))
    br_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    br_layer.paste(br_im, (w - 455, h - 325))
    br_layer.putalpha(_poly_mask([(800, 304), (w, 294), (w, h), (720, h)]))
    right_full.alpha_composite(br_layer)
    r_seam_rgb = _parse_hex(opts.get("right_seam_color", "#86efac"))
    if beam_sub is not None:
        _draw_textured_beam(right_full, (792, 304.2), (w, 294), beam_sub, thickness=15, glow_rgb=r_seam_rgb, glow_width=2)
    else:
        right_full.alpha_composite(_supersampled_seam([(800, 304), (w, 294)], r_seam_rgb))
    right_full.putalpha(_poly_mask(poly_right))
    p_right = work_dir / "tpl_winged_right.png"
    right_full.save(p_right)

    # Center Winged-V Showstopper (optional sky/wings crown behind top badge + main flagship below!)
    c_cfg = _slot_cfg(slots["center"])
    c_im = _load_slot_image(slots["center"], base_dir)
    center_full = Image.new("RGBA", (w, h), (14, 18, 48, 255))
    if slots.get("center_sky"):
        sky_cfg = _slot_cfg(slots["center_sky"])
        sky_im = _fit_cover(_load_slot_image(slots["center_sky"], base_dir), 600, 260, float(sky_cfg.get("ax", 0.50)), float(sky_cfg.get("ay", 0.12)))
        c_fit = _fit_cover(c_im, 590, 560, float(c_cfg.get("ax", 0.50)), float(c_cfg.get("ay", 0.22)))
        center_full.paste(sky_im, (588 - sky_im.width // 2, 0))
        center_full.alpha_composite(_feather_edges(c_fit, top=125), (588 - c_fit.width // 2, 62))
    else:
        c_fit = _fit_cover(c_im, 590, h, float(c_cfg.get("ax", 0.50)), float(c_cfg.get("ay", 0.20)))
        center_full.paste(c_fit, (588 - c_fit.width // 2, 0))
    center_full.putalpha(_poly_mask(poly_center))
    p_center = work_dir / "tpl_winged_center.png"
    center_full.save(p_center)

    # Forged Blizzard metal/frost V-slash dividers (or 2x vector fallback when offline)
    sc_rgb = _parse_hex(opts.get("slash_color", "#20a5ff"))
    vfx = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if beam_main is not None:
        # Seamless forged beams meeting the wing horizontal beams at exact T-junctions (376, 304) & (800, 304).
        # Stamp ONE clean centered ornament (faceted gem OR steel rivet — never double-stacked coin + shield!).
        gem_j = _load_kit_image(kit, _pick_gem_key(sc_rgb))
        joint_fallback = None if gem_j is not None else rivet_joint
        _draw_textured_polyline(
            vfx,
            [(302, -6), (376, 304), (446, h + 6)],
            beam_main,
            thickness=22,
            glow_rgb=sc_rgb,
            glow_width=3,
            corner_sprite=joint_fallback,
            corner_size=30,
            skip_endpoints=True,
        )
        _draw_textured_polyline(
            vfx,
            [(874, -6), (800, 304), (730, h + 6)],
            beam_main,
            thickness=22,
            glow_rgb=sc_rgb,
            glow_width=3,
            corner_sprite=joint_fallback,
            corner_size=30,
            skip_endpoints=True,
        )
        if gem_j is not None:
            _stamp_ornament(vfx, gem_j, 376, 304, 32, glow_rgb=sc_rgb, shadow_blur=4.0)
            _stamp_ornament(vfx, gem_j, 800, 304, 32, glow_rgb=sc_rgb, shadow_blur=4.0)
    else:
        slashes = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
        sd = ImageDraw.Draw(slashes)
        for pts in (slash_L, slash_R):
            sp = [(x * 2, y * 2) for x, y in pts]
            sd.line(sp, fill=(5, 8, 22, 255), width=36, joint="curve")
            sd.line(sp, fill=(*sc_rgb, 235), width=16, joint="curve")
            sd.line(sp, fill=(224, 248, 255, 255), width=5, joint="curve")
        aura = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ad = ImageDraw.Draw(aura)
        for pts in (slash_L, slash_R):
            ad.line(pts, fill=(*sc_rgb, 165), width=16)
        aura = aura.filter(ImageFilter.GaussianBlur(9))
        vfx.alpha_composite(aura)
        vfx.alpha_composite(slashes.resize((w, h), Image.Resampling.LANCZOS))
    p_vfx = work_dir / "tpl_winged_vfx.png"
    vfx.save(p_vfx)

    # Optional sliced lightning arcs placed on their own Screen-blended feathered layer (ZERO hard sprite boxes!)
    arcs_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    has_arcs = False
    for key, pos, rot in (("vfx_left", (268, 72), -14), ("vfx_right", (746, 72), 14)):
        if slots.get(key):
            arc = Image.open(_resolve_path(_slot_cfg(slots[key])["path"], base_dir)).convert("RGBA")
            arc = arc.resize((125, 220), Image.Resampling.LANCZOS)
            arc = _feather_edges(arc, left=24, right=24, top=32, bottom=32)
            arc = arc.rotate(rot, resample=Image.Resampling.BICUBIC, expand=True)
            arcs_layer.alpha_composite(arc, pos)
            has_arcs = True
    p_arcs = work_dir / "tpl_winged_arcs.png"
    if has_arcs:
        arcs_layer.save(p_arcs)

    steps = _chrome_steps(spec) + [
        {"cmd": "layer.select", "params": {"layer": 283}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_left), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_WingedV_Left"}},
        {"cmd": "layer.moveTo", "params": {"target": 283, "position": "below"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_WingedV_Left"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_right), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_WingedV_Right"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_WingedV_Right"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_center), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_WingedV_Center"}},
        {"cmd": "layer.layerStyle.dropShadow", "params": {
            "color": "#04081a", "opacity": 88, "blend": "multiply", "angle": 90, "distance": 0, "spread": 14, "size": 30,
        }},
        {"cmd": "layer.select", "params": {"name": "Tpl_WingedV_Center"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_vfx), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_WingedV_VFX"}},
    ]
    if has_arcs:
        steps.extend([
            {"cmd": "layer.select", "params": {"name": "Tpl_WingedV_VFX"}},
            {"cmd": "file.placeEmbedded", "params": {"path": str(p_arcs), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
            {"cmd": "layer.setProps", "params": {"name": "Tpl_WingedV_Arcs", "blend": "Screen"}},
        ])
    return steps


# ==============================================================================
# TEMPLATE 3: SHATTERED-BREACH (expanding jagged crypt rift + lower horde wave)
# ==============================================================================
def _prepare_shattered_breach(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageDraw, ImageFilter, ImageOps

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H
    kit = _resolve_frame_kit(spec, base_dir)
    beam_stone = _load_kit_image(kit, "beam_stone", fallback_key="beam_iron")
    beam_sub = _load_kit_image(kit, "beam_iron", fallback_key="beam_steel")
    rivet_iron = _load_kit_image(kit, "rivet_iron", fallback_key="rivet_steel")

    left_wall = [(422, 0), (382, 86), (416, 152), (350, 268), (392, 344), (318, 468), (358, 534), (326, h)]
    right_wall = [(754, 0), (794, 86), (760, 152), (826, 268), (784, 344), (858, 468), (818, 534), (850, h)]
    poly_left = [(0, 0)] + left_wall + [(0, h)]
    poly_right = right_wall + [(w, h), (w, 0)]
    poly_breach = left_wall + list(reversed(right_wall))

    # Left flank
    tl_cfg, bl_cfg = _slot_cfg(slots["top_left"]), _slot_cfg(slots["bottom_left"])
    tl_im = _fit_cover(_load_slot_image(slots["top_left"], base_dir), 445, 355, float(tl_cfg.get("ax", 0.50)), float(tl_cfg.get("ay", 0.16)))
    bl_im = _fit_cover(_load_slot_image(slots["bottom_left"], base_dir), 445, 305, float(bl_cfg.get("ax", 0.48)), float(bl_cfg.get("ay", 0.04)))
    left_full = Image.new("RGBA", (w, h), (14, 10, 30, 255))
    left_full.paste(tl_im, (0, 0))
    bl_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bl_layer.paste(bl_im, (0, h - 305))
    bl_layer.putalpha(_poly_mask([(0, 330), (430, 296), (430, h), (0, h)]))
    left_full.alpha_composite(bl_layer)
    l_seam_rgb = _parse_hex(opts.get("left_seam_color", "#60c3ff"))
    if beam_sub is not None:
        _draw_textured_polyline(left_full, [(0, 330), (170, 310), (265, 318), (430, 296)], beam_sub, thickness=14, glow_rgb=l_seam_rgb, glow_width=2)
    else:
        left_full.alpha_composite(_supersampled_seam([(0, 330), (170, 310), (265, 318), (430, 296)], l_seam_rgb))
    left_full.putalpha(_poly_mask(poly_left))
    p_left = work_dir / "tpl_breach_left.png"
    left_full.save(p_left)

    # Right flank
    tr_cfg, br_cfg = _slot_cfg(slots["top_right"]), _slot_cfg(slots["bottom_right"])
    tr_im = _fit_cover(_load_slot_image(slots["top_right"], base_dir), 455, 350, float(tr_cfg.get("ax", 0.52)), float(tr_cfg.get("ay", 0.22)))
    br_im = _fit_cover(_load_slot_image(slots["bottom_right"], base_dir), 455, 320, float(br_cfg.get("ax", 0.45)), float(br_cfg.get("ay", 0.10)))
    right_full = Image.new("RGBA", (w, h), (12, 18, 22, 255))
    right_full.paste(tr_im, (w - 455, 0))
    br_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    br_layer.paste(br_im, (w - 455, h - 320))
    br_layer.putalpha(_poly_mask([(740, 296), (w, 330), (w, h), (740, h)]))
    right_full.alpha_composite(br_layer)
    r_seam_rgb = _parse_hex(opts.get("right_seam_color", "#f452a5"))
    if beam_sub is not None:
        _draw_textured_polyline(right_full, [(740, 296), (910, 318), (1010, 310), (w, 330)], beam_sub, thickness=14, glow_rgb=r_seam_rgb, glow_width=2)
    else:
        right_full.alpha_composite(_supersampled_seam([(740, 296), (910, 318), (1010, 310), (w, 330)], r_seam_rgb))
    right_full.putalpha(_poly_mask(poly_right))
    p_right = work_dir / "tpl_breach_right.png"
    right_full.save(p_right)

    # Center breach with automatic seamless top-extension (zero dark bar under top logo!) + optional lower horde wave
    c_cfg = _slot_cfg(slots["center"])
    c_im = _load_slot_image(slots["center"], base_dir)
    c_fit = _fit_cover(c_im, 560, 620, float(c_cfg.get("ax", 0.50)), float(c_cfg.get("ay", 0.05)))
    pad_top = int(opts.get("center_top_extend", 50))
    breach = Image.new("RGBA", (w, h), (22, 10, 8, 255))
    if pad_top > 0:
        strip = ImageOps.flip(c_fit.crop((0, 0, c_fit.width, min(c_fit.height, pad_top + 14)))).filter(ImageFilter.GaussianBlur(1.5))
        ext = Image.new("RGBA", (c_fit.width, c_fit.height + pad_top), (24, 14, 14, 255))
        ext.paste(strip, (0, 0))
        ext.alpha_composite(_feather_edges(c_fit, top=min(28, pad_top)), (0, pad_top))
        breach.paste(ext.convert("RGB"), (588 - c_fit.width // 2, 0))
    else:
        breach.paste(c_fit, (588 - c_fit.width // 2, 0))

    if slots.get("center_bottom_wave"):
        w_cfg = _slot_cfg(slots["center_bottom_wave"])
        w_im = _fit_cover(_load_slot_image(slots["center_bottom_wave"], base_dir), 550, 198, float(w_cfg.get("ax", 0.52)), float(w_cfg.get("ay", 0.32)))
        breach.alpha_composite(_feather_edges(w_im, top=76, left=38, right=38), (588 - w_im.width // 2, h - 192))

    breach.putalpha(_poly_mask(poly_breach))
    p_breach = work_dir / "tpl_breach_center.png"
    breach.save(p_breach)

    # Carved Blizzard stone/iron jagged breach walls + fiery crack inlay (or vector fallback offline)
    glow_rgb = _parse_hex(opts.get("breach_glow_color", "#ff8a20"))
    vfx = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if beam_stone is not None:
        # Darken stone slightly into crypt-granite tone matching gothic breach mood
        stone_dark = _tint_rgba_sprite(beam_stone, (96, 82, 92), strength=0.38)
        for wall in (left_wall, right_wall):
            _draw_textured_polyline(
                vfx,
                wall,
                stone_dark,
                thickness=20,
                glow_rgb=glow_rgb,
                glow_width=3,
                corner_sprite=rivet_iron,
                corner_size=22,
                skip_endpoints=True,
            )
    else:
        cracks = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
        cd = ImageDraw.Draw(cracks)
        for wall in (left_wall, right_wall):
            sw = [(x * 2, y * 2) for x, y in wall]
            cd.line(sw, fill=(6, 4, 10, 255), width=38, joint="curve")
            cd.line(sw, fill=(44, 30, 36, 255), width=22, joint="curve")
            cd.line(sw, fill=(*glow_rgb, 235), width=8, joint="curve")
            cd.line(sw, fill=(255, 236, 165, 255), width=3, joint="curve")
        aura = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ad = ImageDraw.Draw(aura)
        for wall in (left_wall, right_wall):
            ad.line(wall, fill=(*glow_rgb, 160), width=18)
        aura = aura.filter(ImageFilter.GaussianBlur(10))
        vfx.alpha_composite(aura)
        vfx.alpha_composite(cracks.resize((w, h), Image.Resampling.LANCZOS))
    p_vfx = work_dir / "tpl_breach_vfx.png"
    vfx.save(p_vfx)

    # Optional fracture glow sprites placed on a separate feathered Screen layer (ZERO hard-clipped sprite boxes!)
    sparks = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    has_sparks = False
    for key, pos in (("vfx_left", (306, 178)), ("vfx_right", (776, 195))):
        if slots.get(key):
            cr = Image.open(_resolve_path(_slot_cfg(slots[key])["path"], base_dir)).convert("RGBA")
            cr = cr.resize((104, 245), Image.Resampling.LANCZOS)
            cr = _feather_edges(cr, left=26, right=26, top=42, bottom=42)
            sparks.alpha_composite(cr, pos)
            has_sparks = True
    p_sparks = work_dir / "tpl_breach_sparks.png"
    if has_sparks:
        sparks.save(p_sparks)

    steps = _chrome_steps(spec) + [
        {"cmd": "layer.select", "params": {"layer": 283}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_left), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Breach_Left"}},
        {"cmd": "layer.moveTo", "params": {"target": 283, "position": "below"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Breach_Left"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_right), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Breach_Right"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Breach_Right"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_breach), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Breach_Center"}},
        {"cmd": "layer.layerStyle.dropShadow", "params": {
            "color": "#050308", "opacity": 88, "blend": "multiply", "angle": 90, "distance": 0, "spread": 14, "size": 30,
        }},
        {"cmd": "layer.select", "params": {"name": "Tpl_Breach_Center"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_vfx), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Breach_VFX"}},
    ]
    if has_sparks:
        steps.extend([
            {"cmd": "layer.select", "params": {"name": "Tpl_Breach_VFX"}},
            {"cmd": "file.placeEmbedded", "params": {"path": str(p_sparks), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
            {"cmd": "layer.setProps", "params": {"name": "Tpl_Breach_Sparks", "blend": "Screen"}},
        ])
    return steps


# ==============================================================================
# TEMPLATE 4: QUAD-PORTAL (4 diagonal rift shards + circular centerpiece portal)
# ==============================================================================
def _prepare_quad_portal(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageDraw

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H
    cx, cy = int(opts.get("portal_cx", 588)), int(opts.get("portal_cy", 356))
    wing_y = int(opts.get("wing_split_y", 296))
    diam = int(opts.get("portal_diam", 428))

    quads = [
        ("top_left", [(0, 0), (cx, 0), (cx, cy), (0, wing_y)], (0, 0, 620, 380)),
        ("bottom_left", [(0, wing_y), (cx, cy), (cx, h), (0, h)], (0, h - 350, 620, 350)),
        ("top_right", [(cx, 0), (w, 0), (w, wing_y), (cx, cy)], (w - 620, 0, 620, 380)),
        ("bottom_right", [(cx, cy), (w, wing_y), (w, h), (cx, h)], (w - 620, h - 350, 620, 350)),
    ]

    shard_paths: list[tuple[str, Path]] = []
    for key, poly, (px, py, pw, ph) in quads:
        cfg = _slot_cfg(slots[key])
        im = _load_slot_image(slots[key], base_dir)
        fit = _fit_cover(im, pw, ph, float(cfg.get("ax", 0.50)), float(cfg.get("ay", 0.45)))
        plate = Image.new("RGBA", (w, h), (16, 12, 32, 255))
        plate.paste(fit, (px, py))
        plate.putalpha(_poly_mask(poly))
        outp = work_dir / f"tpl_quad_{key}.png"
        plate.save(outp)
        shard_paths.append((f"Tpl_Quad_{key}", outp))

    # Sleek Blizzard forged-iron rift dividers + continuous obsidian-gold portal ring (ZERO muddy fog, ZERO star stickers!)
    kit = _resolve_frame_kit(spec, base_dir)
    beam_iron = _load_kit_image(kit, "beam_iron", fallback_key="beam_steel")
    tex_obs = _load_kit_image(kit, "tex_obsidian_metal", fallback_key="tex_bronze_metal")
    glow_ring_im = _load_kit_image(kit, "ring_glow_arcane")

    rift_rgb = _parse_hex(opts.get("rift_color", "#c698ff"))
    if beam_iron is not None:
        rift_1x = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        for p1, p2 in (((0, wing_y), (cx, cy)), ((w, wing_y), (cx, cy)), ((cx, 0), (cx, cy)), ((cx, h), (cx, cy))):
            _draw_textured_beam(rift_1x, p1, p2, beam_iron, thickness=15, glow_rgb=rift_rgb, glow_width=2)
        p_rift = work_dir / "tpl_quad_rift.png"
        rift_1x.save(p_rift)
    else:
        rift = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
        rd = ImageDraw.Draw(rift)
        for (x1, y1), (x2, y2) in (((0, wing_y), (cx, cy)), ((w, wing_y), (cx, cy)), ((cx, 0), (cx, cy)), ((cx, h), (cx, cy))):
            rd.line([(x1 * 2, y1 * 2), (x2 * 2, y2 * 2)], fill=(5, 4, 12, 250), width=26)
            rd.line([(x1 * 2, y1 * 2), (x2 * 2, y2 * 2)], fill=(38, 28, 56, 255), width=14)
            rd.line([(x1 * 2, y1 * 2), (x2 * 2, y2 * 2)], fill=(*rift_rgb, 200), width=4)
        p_rift = work_dir / "tpl_quad_rift.png"
        rift.resize((w, h), Image.Resampling.LANCZOS).save(p_rift)

    # Crisp circular centerpiece portal framed by sleek chamfered Blizzard metalwork + subtle luminous energy rim
    pcfg = _slot_cfg(slots["portal"])
    pim = _load_slot_image(slots["portal"], base_dir)
    if pcfg.get("portal_crop") and len(pcfg["portal_crop"]) == 3:
        pcx, pcy, prad = [int(v) for v in pcfg["portal_crop"]]
        pim = pim.crop((pcx - prad, pcy - prad, pcx + prad, pcy + prad))
    rim_rgb = _parse_hex(opts.get("portal_rim_color", "#6ef09b"))
    portal_diam = int(opts.get("portal_diam", 386))
    pad_p = 44
    box_sz = portal_diam + pad_p * 2
    portal_sq = Image.new("RGBA", (box_sz, box_sz), (0, 0, 0, 0))
    inner_r = portal_diam * 0.455
    inner_d = int(round(inner_r * 2.0))
    inner_fit = _fit_cover(pim, inner_d, inner_d, float(pcfg.get("ax", 0.50)), float(pcfg.get("ay", 0.42))).convert("RGBA")
    pmask = Image.new("L", (inner_d * 2, inner_d * 2), 0)
    ImageDraw.Draw(pmask).ellipse((4, 4, inner_d * 2 - 4, inner_d * 2 - 4), fill=255)
    inner_fit.putalpha(pmask.resize((inner_d, inner_d), Image.Resampling.LANCZOS))
    portal_sq.alpha_composite(inner_fit, ((box_sz - inner_d) // 2, (box_sz - inner_d) // 2))
    _draw_masked_metal_ring(
        portal_sq,
        box_sz / 2.0,
        box_sz / 2.0,
        inner_r=inner_r,
        ring_w=17.0,
        metal_tex=tex_obs,
        fallback_rgb=(74, 58, 102),
        accent_rgb=rim_rgb,
        shadow=True,
        glow_ring_im=glow_ring_im,
    )
    p_portal = work_dir / "tpl_quad_portal.png"
    portal_sq.save(p_portal)

    steps = _chrome_steps(spec)
    prev_ref: int | str = 283
    for idx, (lname, lpath) in enumerate(shard_paths):
        steps.append({"cmd": "layer.select", "params": {"layer": prev_ref} if isinstance(prev_ref, int) else {"name": prev_ref}})
        steps.append({"cmd": "file.placeEmbedded", "params": {"path": str(lpath), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}})
        steps.append({"cmd": "layer.setProps", "params": {"name": lname}})
        if idx == 0:
            steps.append({"cmd": "layer.moveTo", "params": {"target": 283, "position": "below"}})
        prev_ref = lname

    # Place crisp portal directly above rift dividers (ZERO murky green cloud over the 4 quadrants!)
    steps.extend([
        {"cmd": "layer.select", "params": {"name": prev_ref}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_rift), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Quad_Rift"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Quad_Rift"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_portal), "scale": 100, "fit": False, "smartObject": False, "center": [cx, cy]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Quad_Portal"}},
        {"cmd": "layer.layerStyle.dropShadow", "params": {
            "color": "#04030c", "opacity": 82, "blend": "multiply", "angle": 90, "distance": 0, "spread": 10, "size": 24,
        }},
    ])
    return steps


# ==============================================================================
# TEMPLATE 5: DIAGONAL-CLASH (explosive diagonal VS fracture + impact flare)
# ==============================================================================
def _prepare_diagonal_clash(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H

    # Diagonal fracture spine running top-right-of-center through impact center (588, 344) to bottom-left-of-center
    rng = random.Random(int(opts.get("seed", 515)))
    top_x = float(opts.get("top_x", 698))
    bot_x = float(opts.get("bot_x", 478))
    impact_x = float(opts.get("impact_x", 588))
    impact_y = float(opts.get("impact_y", 344))
    jagged = float(opts.get("jagged", 11.0))

    spine: list[tuple[float, float]] = []
    segs = 28
    for i in range(segs + 1):
        t = i / segs
        y = t * h
        base_x = top_x + (bot_x - top_x) * t
        if i in (0, segs):
            jx = 0.0
        else:
            # Smoothly converge near the impact burst while staying jagged above/below
            dist_imp = abs(y - impact_y) / h
            jx = rng.uniform(-jagged, jagged) * (0.45 + 0.85 * dist_imp)
            if abs(y - impact_y) < 22:
                jx = (impact_x - base_x) * 0.6
        spine.append((base_x + jx, y))

    left_poly = [(0.0, 0.0), *spine, (0.0, float(h))]
    right_poly = [*spine, (float(w), float(h)), (float(w), 0.0)]

    canvas = Image.new("RGBA", (w, h), (8, 8, 16, 255))

    # Left opposing archetype (100% true original artist gamma!)
    left_cfg = _slot_cfg(slots["left"])
    left_im = _load_slot_image(left_cfg, base_dir).convert("RGBA")
    lw = int(max(top_x, bot_x) + 42)
    left_fit = _fit_cover(
        left_im,
        lw,
        h,
        ax=float(left_cfg.get("ax", 0.34)),
        ay=float(left_cfg.get("ay", 0.16)),
    )
    left_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    left_layer.paste(left_fit, (0, 0))
    if "left_secondary" in slots and slots["left_secondary"]:
        ls_cfg = _slot_cfg(slots["left_secondary"])
        ls_im = _load_slot_image(ls_cfg, base_dir).convert("RGBA")
        ls_fit = _fit_cover(ls_im, 320, 260, ax=float(ls_cfg.get("ax", 0.5)), ay=float(ls_cfg.get("ay", 0.25)))
        ls_fit.putalpha(_radial_soft_mask(320, 260, 0.5, 0.5, 0.48, 0.48, 1.5))
        left_layer.alpha_composite(ls_fit, (18, h - 268))
    canvas.paste(left_layer, (0, 0), _poly_mask(left_poly, feather=0.9))

    # Right opposing archetype (100% true original artist gamma!)
    right_cfg = _slot_cfg(slots["right"])
    right_im = _load_slot_image(right_cfg, base_dir).convert("RGBA")
    rx0 = int(min(top_x, bot_x) - 42)
    rw = w - rx0
    right_fit = _fit_cover(
        right_im,
        rw,
        h,
        ax=float(right_cfg.get("ax", 0.66)),
        ay=float(right_cfg.get("ay", 0.16)),
    )
    right_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    right_layer.paste(right_fit, (rx0, 0))
    if "right_secondary" in slots and slots["right_secondary"]:
        rs_cfg = _slot_cfg(slots["right_secondary"])
        rs_im = _load_slot_image(rs_cfg, base_dir).convert("RGBA")
        rs_fit = _fit_cover(rs_im, 320, 260, ax=float(rs_cfg.get("ax", 0.5)), ay=float(rs_cfg.get("ay", 0.25)))
        rs_fit.putalpha(_radial_soft_mask(320, 260, 0.5, 0.5, 0.48, 0.48, 1.5))
        right_layer.alpha_composite(rs_fit, (w - 338, h - 268))
    canvas.paste(right_layer, (0, 0), _poly_mask(right_poly, feather=0.9))

    # Crisp dark fracture crevice + narrow outermost edge vignette (ZERO color wash over hero faces/shoulders!)
    l_rgb = _parse_hex(opts.get("left_color", "#ff7a18"))
    r_rgb = _parse_hex(opts.get("right_color", "#38bdf8"))
    core_rgb = _parse_hex(opts.get("core_color", "#fff7d6"))

    rift_shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(rift_shadow).line(spine, fill=(4, 2, 10, 235), width=14)
    canvas.alpha_composite(rift_shadow.filter(ImageFilter.GaussianBlur(6)))

    # Tight outermost frame vignette only (keeps portraits 100% original gamma)
    vig = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    vd.rectangle((0, 0, w, h), outline=(6, 4, 14, 125), width=16)
    vig = vig.filter(ImageFilter.GaussianBlur(14))
    canvas.alpha_composite(vig)

    p_scene = work_dir / "05_diagonal_clash_scene.png"
    canvas.save(p_scene)

    # Crisp Screen-blended plasma tear + Blizzard VFX lightning/shockwave hugged tightly to the crack!
    vfx_final = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    # Multi-layered feathered plasma filament along the diagonal rift
    glow_wide = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gw = ImageDraw.Draw(glow_wide)
    gw.line([(x - 6, y) for x, y in spine], fill=(*l_rgb, 195), width=11)
    gw.line([(x + 6, y) for x, y in spine], fill=(*r_rgb, 195), width=11)
    vfx_final = Image.alpha_composite(vfx_final, glow_wide.filter(ImageFilter.GaussianBlur(12)))
    vfx_final = Image.alpha_composite(vfx_final, glow_wide.filter(ImageFilter.GaussianBlur(4)))

    # Delicate tapered white-hot organic core filament (2x supersampled + light blur)
    core2 = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    c2d = ImageDraw.Draw(core2)
    s2 = [(x * 2, y * 2) for x, y in spine]
    c2d.line(s2, fill=(*core_rgb, 235), width=6, joint="curve")
    c2d.line(s2, fill=(255, 255, 255, 245), width=2, joint="curve")
    # Thin wispy crackling filaments softly branching from the clash seam
    for branch_i in range(5):
        bi = rng.randint(6, len(spine) - 6)
        bx, by = s2[bi]
        side = -1 if branch_i % 2 == 0 else 1
        bcol = l_rgb if side < 0 else r_rgb
        bpts = [(bx, by)]
        cx_b, cy_b = bx, by
        for _ in range(4):
            cx_b += side * rng.uniform(14, 34)
            cy_b += rng.uniform(-24, 24)
            bpts.append((cx_b, cy_b))
        c2d.line(bpts, fill=(*bcol, 145), width=4)
        c2d.line(bpts, fill=(255, 255, 255, 165), width=2)
    core_1x = core2.resize((w, h), Image.Resampling.LANCZOS)
    vfx_final = Image.alpha_composite(vfx_final, core_1x.filter(ImageFilter.GaussianBlur(2.6)))
    vfx_final = Image.alpha_composite(vfx_final, core_1x.filter(ImageFilter.GaussianBlur(0.8)))

    # Optional real Blizzard lightning bolt rotated seamlessly along the diagonal angle
    if "vfx_clash" in slots and slots["vfx_clash"]:
        vc_cfg = _slot_cfg(slots["vfx_clash"])
        vc = Image.open(_resolve_path(vc_cfg["path"], base_dir)).convert("RGBA")
        ang_deg = math.degrees(math.atan2(top_x - bot_x, float(h)))
        vc = vc.resize((int(vc_cfg.get("w", 145)), int(vc_cfg.get("h", 540))), Image.Resampling.LANCZOS)
        vc = vc.rotate(-ang_deg, resample=Image.Resampling.BICUBIC, expand=True)
        vfx_final.alpha_composite(vc, (int(impact_x - vc.width // 2), int(h // 2 - vc.height // 2)))

    # Optional real Blizzard arcane shockwave ring tinted softly at the clash center
    if "vfx_shockwave" in slots and slots["vfx_shockwave"]:
        sw_cfg = _slot_cfg(slots["vfx_shockwave"])
        sw = Image.open(_resolve_path(sw_cfg["path"], base_dir)).convert("RGB")
        sw_sz = int(sw_cfg.get("size", 210))
        sw = sw.resize((sw_sz, sw_sz), Image.Resampling.LANCZOS)
        sw_l = sw.convert("L")
        sw_rgba = Image.new("RGBA", (sw_sz, sw_sz), (*core_rgb, 255))
        sw_rgba.putalpha(sw_l.point(lambda v: int(min(255, v * 0.65))))
        sw_rgba = sw_rgba.filter(ImageFilter.GaussianBlur(1.2))
        vfx_final.alpha_composite(sw_rgba, (int(impact_x - sw_sz // 2), int(impact_y - sw_sz // 2)))

    # Tight optical bloom hugged to the impact point (zero fog cloud over shoulders!)
    for rad, col, alpha, blur_r in (
        (60, l_rgb, 80, 20),
        (60, r_rgb, 80, 20),
        (32, core_rgb, 95, 12),
        (16, (255, 252, 238), 115, 6),
    ):
        bl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dx = -16 if col == l_rgb else (16 if col == r_rgb else 0)
        ImageDraw.Draw(bl).ellipse((impact_x + dx - rad, impact_y - rad, impact_x + dx + rad, impact_y + rad), fill=(*col, alpha))
        vfx_final = Image.alpha_composite(vfx_final, bl.filter(ImageFilter.GaussianBlur(blur_r)))

    # Delicate blurred embers / ice sparks drifting near the diagonal fracture
    sparks_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sparks_layer)
    for _ in range(36):
        sy = rng.uniform(36, h - 36)
        t_s = sy / h
        sx_mid = top_x + (bot_x - top_x) * t_s
        side = -1 if rng.random() < 0.5 else 1
        dist = rng.uniform(10, 125) * (rng.random() ** 0.85)
        sx = sx_mid + side * dist
        sr = rng.uniform(1.2, 3.0)
        scol = l_rgb if side < 0 else r_rgb
        sd.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*scol, rng.randint(135, 225)))
    vfx_final = Image.alpha_composite(vfx_final, sparks_layer.filter(ImageFilter.GaussianBlur(4.0)))
    vfx_final = Image.alpha_composite(vfx_final, sparks_layer.filter(ImageFilter.GaussianBlur(1.2)))

    p_vfx = work_dir / "05_diagonal_clash_vfx.png"
    vfx_final.save(p_vfx)

    steps = _chrome_steps(spec)
    steps.extend([
        {"cmd": "layer.select", "params": {"layer": 283}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_scene), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Clash_Scene"}},
        {"cmd": "layer.moveTo", "params": {"target": 283, "position": "below"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Clash_Scene"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_vfx), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Clash_VFX", "blend": "Screen"}},
    ])
    return steps


# ==============================================================================
# TEMPLATE 6: TRIPTYCH-BANNERS (Full-bleed 3-bay Coliseum + Blizzard royal ribbons)
# ==============================================================================
def _prepare_triptych_banners(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageDraw, ImageFilter

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H
    kit = _resolve_frame_kit(spec, base_dir)
    beam_gold = _load_kit_image(kit, "beam_gold", fallback_key="beam_bronze")
    tex_gold = _load_kit_image(kit, "tex_gold_metal", fallback_key="tex_bronze_metal")
    font_p = kit.get("BNT85") or kit.get("Belwe") or kit.get("BlizzardGlobal")

    left_rgb = _parse_hex(opts.get("left_color", "#a855f7"))
    center_rgb = _parse_hex(opts.get("center_color", "#fbbf24"))
    right_rgb = _parse_hex(opts.get("right_color", "#22c55e"))
    ember_rgb = _parse_hex(opts.get("ember_color", "#fbbf24"))

    canvas = Image.new("RGBA", (w, h), (10, 8, 18, 255))

    # Full-bleed 3-bay triumphal Coliseum geometry (100% edge-to-edge art — ZERO empty void around floating boxes!)
    # Center keystone flares cleanly outward toward the bottom, thrusting the #1 champion forward in 3D!
    top_l, top_r = 398, 778
    bot_l, bot_r = 354, 822
    poly_left = [(0.0, 0.0), (float(top_l), 0.0), (float(bot_l), float(h)), (0.0, float(h))]
    poly_right = [(float(top_r), 0.0), (float(w), 0.0), (float(w), float(h)), (float(bot_r), float(h))]
    poly_center = [(float(top_l), 0.0), (float(top_r), 0.0), (float(bot_r), float(h)), (float(bot_l), float(h))]

    def composite_bay(slot_key: str, poly: list[tuple[float, float]], *, is_center: bool = False) -> None:
        xs = [p[0] for p in poly]
        x0, x1 = int(min(xs)), int(max(xs))
        bw = x1 - x0
        scfg = _slot_cfg(slots[slot_key])
        sim = _load_slot_image(scfg, base_dir).convert("RGBA")
        fit = _fit_cover(
            sim,
            bw,
            h,
            ax=float(scfg.get("ax", 0.50)),
            ay=float(scfg.get("ay", 0.10 if is_center else 0.16)),
        )
        plate = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        plate.paste(fit, (x0, 0))
        canvas.paste(plate, (0, 0), _poly_mask(poly, feather=0.7))

    # 1. Flanking bays sit deep behind the raised center podium
    composite_bay("left", poly_left, is_center=False)
    composite_bay("right", poly_right, is_center=False)

    # Strong 3D architectural shadow cast by the raised center keystone onto BOTH flanking bays!
    pod_sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(pod_sh).polygon(poly_center, fill=(3, 2, 8, 225))
    canvas.alpha_composite(pod_sh.filter(ImageFilter.GaussianBlur(22)))

    # 2. Raised heroic #1 centerpiece bay
    composite_bay("center", poly_center, is_center=True)

    # Subtle narrow warm/cool battle energy glow right along the two slanted pillar seams (ZERO veil over faces!)
    seam_glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sgd = ImageDraw.Draw(seam_glow)
    sgd.line([(top_l, 0), (bot_l, h)], fill=(*left_rgb, 145), width=16)
    sgd.line([(top_r, 0), (bot_r, h)], fill=(*right_rgb, 145), width=16)
    canvas.alpha_composite(seam_glow.filter(ImageFilter.GaussianBlur(14)))

    # 3. Sculpted slanted Warcraft gold-and-iron temple divider pillars separating the 3 Coliseum bays
    for (p1, p2, col) in (
        ((float(top_l), -8.0), (float(bot_l), float(h + 8)), left_rgb),
        ((float(top_r), -8.0), (float(bot_r), float(h + 8)), right_rgb),
    ):
        if beam_gold is not None:
            _draw_textured_beam(canvas, p1, p2, beam_gold, thickness=18, glow_rgb=col, glow_width=3, shadow=True, rim_dark=True)
        else:
            p2x = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
            pd = ImageDraw.Draw(p2x)
            pd.line([(p1[0] * 2, p1[1] * 2), (p2[0] * 2, p2[1] * 2)], fill=(10, 7, 14, 255), width=36)
            pd.line([(p1[0] * 2, p1[1] * 2), (p2[0] * 2, p2[1] * 2)], fill=(212, 168, 76, 255), width=22)
            pd.line([(p1[0] * 2, p1[1] * 2), (p2[0] * 2, p2[1] * 2)], fill=(*col, 220), width=6)
            canvas.alpha_composite(p2x.resize((w, h), Image.Resampling.LANCZOS))

    # Subtle bottom shadow grounding the royal Blizzard scroll ribbons
    bot_shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(bot_shade).rectangle((0, h - 110, w, h), fill=(6, 4, 14, 125))
    canvas.alpha_composite(bot_shade.filter(ImageFilter.GaussianBlur(34)))

    # 4. Authentic Hand-Painted Blizzard Royal Scroll Ribbons floating in 3D across the 3 bays (UNIFORM typography!)
    if opts.get("show_ribbons", True):
        raw_labels = opts.get("labels")
        labels = list(raw_labels) if isinstance(raw_labels, (list, tuple)) and len(raw_labels) >= 3 else ["", "", ""]
        ribbon_specs = [
            ("ribbon_violet", 184, 516, 308, labels[0], left_rgb, (108, 36, 134), False),
            ("ribbon_crimson", 588, 508, 344, labels[1], center_rgb, (148, 28, 32), True),
            ("ribbon_blue", 992, 516, 308, labels[2], right_rgb, (40, 76, 152), False),
        ]
        # Compute ONE harmonious shared font size across all 3 ribbons (center max +3px prominence, ZERO mismatched sizes!)
        cands = _ribbon_font_candidates(font_p)
        per_fit: list[int] = []
        for _, _, _, rw, lbl, _, _, _ in ribbon_specs:
            clean = str(lbl or "").strip()
            if clean:
                est_rh = int(round(rw * 0.31))
                per_fit.append(_fit_ribbon_font_size(clean, int(rw * 0.58), int(est_rh * 0.44), cands))
        shared_sz = min(per_fit) if per_fit else None

        for rkey, rcx, rcy, rw, lbl, ac_rgb, fb_rgb, is_ctr in ribbon_specs:
            rim_im = _load_kit_image(kit, rkey, fallback_key="ribbon_crimson")
            gem_im = _load_kit_image(kit, _pick_gem_key(ac_rgb), fallback_key="gem_gold")
            target_sz = (shared_sz + 3) if (shared_sz is not None and is_ctr) else shared_sz
            rendered_rib = _render_ribbon_banner(
                rim_im,
                rw,
                label=str(lbl),
                font_path=font_p,
                font_size=target_sz,
                fallback_rgb=fb_rgb,
                gem_im=gem_im,
            )
            _stamp_ornament(
                canvas,
                rendered_rib,
                rcx,
                rcy,
                max(rendered_rib.width, rendered_rib.height),
                shadow=True,
                shadow_offset=(0, 8),
                shadow_blur=10.0,
            )
        # Small faceted gem clasps crowning the slanted pillars right beside the center ribbon
        for gx, gy, col in ((362, 506, left_rgb), (814, 506, right_rgb)):
            gim = _load_kit_image(kit, _pick_gem_key(col), fallback_key="gem_gold")
            if gim is not None:
                _stamp_ornament(canvas, gim, gx, gy, 28, glow_rgb=col, shadow_blur=4.0)

    # 5. Delicate Screen-blended golden battle embers rising along the lower Coliseum floor
    rng = random.Random(int(opts.get("seed", 616)))
    sparks = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    spd = ImageDraw.Draw(sparks)
    for _ in range(34):
        sx = rng.uniform(34, w - 34)
        sy = rng.uniform(290, h - 22)
        sr = rng.uniform(1.3, 3.0)
        scol = ember_rgb if rng.random() < 0.6 else (left_rgb if sx < 588 else right_rgb)
        spd.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*scol, rng.randint(125, 220)))
    sparks = Image.alpha_composite(sparks.filter(ImageFilter.GaussianBlur(4.2)), sparks.filter(ImageFilter.GaussianBlur(1.2)))

    p_scene = work_dir / "06_triptych_banners_scene.png"
    canvas.save(p_scene)
    p_sparks = work_dir / "06_triptych_banners_sparks.png"
    sparks.save(p_sparks)

    steps = _chrome_steps(spec)
    steps.extend([
        {"cmd": "layer.select", "params": {"layer": 283}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_scene), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Triptych_Banners"}},
        {"cmd": "layer.moveTo", "params": {"target": 283, "position": "below"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Triptych_Banners"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_sparks), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Triptych_Embers", "blend": "Screen"}},
    ])
    return steps


# ==============================================================================
# TEMPLATE 7: ARCANE-ASTROLABE (Full-bleed Titan Ulduar observatory + giant chrono-core)
# ==============================================================================
def _prepare_arcane_astrolabe(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H
    kit = _resolve_frame_kit(spec, base_dir)
    tex_gold = _load_kit_image(kit, "tex_gold_metal", fallback_key="tex_bronze_metal")
    ring_zodiac_im = _load_kit_image(kit, "ring_zodiac")
    glow_ring_im = _load_kit_image(kit, "ring_glow_arcane")
    beam_gold = _load_kit_image(kit, "beam_gold", fallback_key="beam_bronze")

    cx, cy = 588, 342
    r_center = int(opts.get("center_radius", 188))

    energy_rgb = _parse_hex(opts.get("energy_color", "#facc15"))
    gold_rgb = _parse_hex(opts.get("gold_color", "#eab308"))
    left_glow = _parse_hex(opts.get("left_color", "#38bdf8"))
    right_glow = _parse_hex(opts.get("right_color", "#f97316"))

    # 1. 100% FULL-BLEED LEFT & RIGHT ORBITAL CHAMBERS (ZERO 65% empty blurry swamp, ZERO tiny side circles!)
    canvas = Image.new("RGBA", (w, h), (8, 12, 24, 255))

    lcfg = _slot_cfg(slots["left"])
    lim = _load_slot_image(lcfg, base_dir).convert("RGBA")
    lfit = _fit_cover(lim, cx, h, ax=float(lcfg.get("ax", 0.44)), ay=float(lcfg.get("ay", 0.22)))
    canvas.paste(lfit, (0, 0))

    rcfg = _slot_cfg(slots["right"])
    rim_s = _load_slot_image(rcfg, base_dir).convert("RGBA")
    rfit = _fit_cover(rim_s, w - cx, h, ax=float(rcfg.get("ax", 0.56)), ay=float(rcfg.get("ay", 0.22)))
    canvas.paste(rfit, (cx, 0))

    # Forged vertical gold-and-iron spine dividing left & right behind the giant central chrono-core
    if beam_gold is not None:
        _draw_textured_beam(canvas, (float(cx), -6.0), (float(cx), float(h + 6)), beam_gold, thickness=16, glow_rgb=energy_rgb, glow_width=3, shadow=True)
    else:
        sp2 = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
        ImageDraw.Draw(sp2).line([(cx * 2, 0), (cx * 2, h * 2)], fill=(12, 8, 16, 255), width=28)
        ImageDraw.Draw(sp2).line([(cx * 2, 0), (cx * 2, h * 2)], fill=(*gold_rgb, 235), width=14)
        canvas.alpha_composite(sp2.resize((w, h), Image.Resampling.LANCZOS))

    # 2. Sweeping Concentric Titan Brass Astrolabe Vault Arcs + Degree Ticks across the full-bleed artwork!
    orbit2 = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    od = ImageDraw.Draw(orbit2)
    for r_arc, col, thick, alpha in (
        (r_center + 92, gold_rgb, 6, 175),
        (r_center + 114, energy_rgb, 3, 130),
        (r_center + 244, gold_rgb, 5, 135),
        (r_center + 258, energy_rgb, 2, 95),
    ):
        # Dark etched outer casing so thin golden astrolabe rings read crisply over bright vivid art!
        od.ellipse(((cx - r_arc) * 2, (cy - r_arc) * 2, (cx + r_arc) * 2, (cy + r_arc) * 2), outline=(8, 6, 14, 150), width=thick + 5)
        od.ellipse(((cx - r_arc) * 2, (cy - r_arc) * 2, (cx + r_arc) * 2, (cy + r_arc) * 2), outline=(*col, alpha), width=thick)
    # Precision astrolabe compass ticks along the outer vault ring
    r_tick = (r_center + 92) * 2
    for deg in range(0, 360, 15):
        ang = math.radians(deg)
        tlen = 22 if deg % 45 == 0 else 11
        x1 = cx * 2 + math.cos(ang) * (r_tick - tlen)
        y1 = cy * 2 + math.sin(ang) * (r_tick - tlen)
        x2 = cx * 2 + math.cos(ang) * (r_tick + tlen)
        y2 = cy * 2 + math.sin(ang) * (r_tick + tlen)
        od.line([(x1, y1), (x2, y2)], fill=(8, 6, 14, 145), width=7)
        od.line([(x1, y1), (x2, y2)], fill=(*gold_rgb, 200), width=3)
    orbit_1x = orbit2.resize((w, h), Image.Resampling.LANCZOS)
    canvas.alpha_composite(orbit_1x.filter(ImageFilter.GaussianBlur(2.5)))
    canvas.alpha_composite(orbit_1x)

    # 3. Interlocking Sculpted Blizzard Bronze Clockwork Gears mounted mechanically around the central core!
    gear_paths: list[Path] = []
    for gk in ("gear", "gear_inner"):
        if gk in slots and slots[gk]:
            gp = _resolve_path(_slot_cfg(slots[gk])["path"], base_dir)
            if gp.is_file():
                gear_paths.append(gp)
    if gear_paths:
        gear_specs = [
            (0, cx - 196, cy - 134, 198, 18),
            (0, cx + 196, cy - 134, 198, -22),
            (-1, cx - 208, cy + 130, 174, 34),
            (-1, cx + 208, cy + 130, 174, -34),
        ]
        for idx_g, gx, gy, gsz, gang in gear_specs:
            gp = gear_paths[idx_g % len(gear_paths)]
            raw_g = Image.open(gp).convert("RGBA")
            scale_g = gsz / max(raw_g.width, raw_g.height)
            gim = raw_g.resize((max(1, int(raw_g.width * scale_g)), max(1, int(raw_g.height * scale_g))), Image.Resampling.LANCZOS)
            gim = gim.rotate(gang, resample=Image.Resampling.BICUBIC, expand=True)
            # Warm burnished Warcraft antique bronze-gold grading + crisp 3D shadow onto left & right art
            r_c, g_c, b_c, a_c = gim.split()
            r_c = ImageEnhance.Brightness(r_c).enhance(1.30)
            g_c = ImageEnhance.Brightness(g_c).enhance(0.84)
            b_c = ImageEnhance.Brightness(b_c).enhance(0.42)
            gim = Image.merge("RGBA", (r_c, g_c, b_c, a_c))
            _stamp_ornament(canvas, gim, gx, gy, max(gim.width, gim.height), shadow=True, shadow_offset=(0, 8), shadow_blur=10.0, opacity=0.92)

    # 4. Monumental Central Clockwork Chrono-Core (Blizzard zodiac rune dial + chamfered gold ring + blazing centerpiece!)
    # Grounded deep shadow behind the massive central core
    core_sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(core_sh).ellipse((cx - r_center - 42, cy - r_center - 42, cx + r_center + 42, cy + r_center + 42), fill=(3, 2, 10, 215))
    canvas.alpha_composite(core_sh.filter(ImageFilter.GaussianBlur(24)))

    if ring_zodiac_im is not None:
        _stamp_ornament(canvas, ring_zodiac_im, cx, cy, r_center * 2 + 106, angle=14.0, shadow=True, shadow_blur=10.0, opacity=0.96)

    # Subtle glowing golden-cyan energy halo tightly hugging the central ring
    halo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(halo).ellipse((cx - r_center - 22, cy - r_center - 22, cx + r_center + 22, cy + r_center + 22), fill=(*energy_rgb, 96))
    canvas.alpha_composite(halo.filter(ImageFilter.GaussianBlur(22)))

    # Crisp full-gamma centerpiece hero inside the monumental circular vault
    ccfg = _slot_cfg(slots["center"])
    cim = _load_slot_image(ccfg, base_dir).convert("RGBA")
    diam = r_center * 2
    cfit = _fit_cover(cim, diam, diam, ax=float(ccfg.get("ax", 0.50)), ay=float(ccfg.get("ay", 0.22)))
    cmask2 = Image.new("L", (diam * 2, diam * 2), 0)
    ImageDraw.Draw(cmask2).ellipse((4, 4, diam * 2 - 4, diam * 2 - 4), fill=255)
    cfit.putalpha(cmask2.resize((diam, diam), Image.Resampling.LANCZOS))
    canvas.alpha_composite(cfit, (cx - r_center, cy - r_center))

    _draw_masked_metal_ring(
        canvas,
        cx,
        cy,
        inner_r=float(r_center - 2),
        ring_w=16.5,
        metal_tex=tex_gold,
        fallback_rgb=(210, 162, 68),
        accent_rgb=energy_rgb,
        shadow=True,
        glow_ring_im=glow_ring_im,
    )

    # Subtle faceted Blizzard gems anchoring the 3 o'clock & 9 o'clock cardinal compass nodes!
    for gx, gy, col in ((cx - r_center - 10, cy, left_glow), (cx + r_center + 10, cy, right_glow)):
        gim = _load_kit_image(kit, _pick_gem_key(col), fallback_key="gem_cyan")
        if gim is not None:
            _stamp_ornament(canvas, gim, gx, gy, 32, glow_rgb=col, shadow_blur=4.5)

    # 5. Delicate crackling golden/arcane sparks & energy motes orbiting the chrono-core (Screen blend!)
    rng = random.Random(int(opts.get("seed", 717)))
    dust = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dust)
    for _ in range(36):
        ang = rng.uniform(0.0, math.tau)
        dist = rng.uniform(r_center + 14, r_center + 280)
        dx = cx + math.cos(ang) * dist
        dy = cy + math.sin(ang) * dist * 0.72
        if 24 <= dx <= w - 24 and 24 <= dy <= h - 24:
            dr = rng.uniform(1.4, 3.2)
            col = energy_rgb if rng.random() < 0.55 else (left_glow if dx < cx else right_glow)
            dd.ellipse((dx - dr, dy - dr, dx + dr, dy + dr), fill=(*col, rng.randint(120, 220)))
    dust = Image.alpha_composite(dust.filter(ImageFilter.GaussianBlur(4.2)), dust.filter(ImageFilter.GaussianBlur(1.2)))

    p_scene = work_dir / "07_arcane_astrolabe_scene.png"
    canvas.save(p_scene)
    p_dust = work_dir / "07_arcane_astrolabe_dust.png"
    dust.save(p_dust)

    steps = _chrome_steps(spec)
    steps.extend([
        {"cmd": "layer.select", "params": {"layer": 283}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_scene), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Astrolabe_Scene"}},
        {"cmd": "layer.moveTo", "params": {"target": 283, "position": "below"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Astrolabe_Scene"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_dust), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Astrolabe_Stardust", "blend": "Screen"}},
    ])
    return steps


# ==============================================================================
# TEMPLATE 8: TAVERN-WANTED (oak planks + 3 angled weathered bounty posters)
# ==============================================================================
def _build_oak_plank_wall(w: int, h: int, seed: int = 818) -> Any:
    from PIL import Image, ImageDraw, ImageFilter

    rng = random.Random(seed)
    wall = Image.new("RGBA", (w, h), (46, 28, 17, 255))
    d = ImageDraw.Draw(wall)

    plank_h = h // 6 + 1
    for i in range(6):
        y0 = i * plank_h
        y1 = min(h, (i + 1) * plank_h)
        # Plank base warm oak tone variation
        base_r = rng.randint(56, 76)
        base_g = rng.randint(33, 47)
        base_b = rng.randint(19, 28)
        d.rectangle((0, y0, w, y1), fill=(base_r, base_g, base_b, 255))
        # Subtle organic horizontal wood grain fibers
        for _ in range(34):
            gy = rng.randint(y0 + 3, max(y0 + 4, y1 - 3))
            shade = rng.randint(-14, 14)
            col = (max(0, min(255, base_r + shade)), max(0, min(255, base_g + int(shade * 0.7))), max(0, min(255, base_b + int(shade * 0.5))), 120)
            pts = []
            for gx in range(0, w + 80, 74):
                pts.append((gx, gy + rng.uniform(-2.6, 2.6)))
            d.line(pts, fill=col, width=rng.randint(1, 3))
        # Vertical plank joint + iron nails
        joint_x = rng.randint(180, w - 180)
        d.line([(joint_x, y0), (joint_x, y1)], fill=(18, 10, 6, 210), width=4)
        for nx in (joint_x - 16, joint_x + 16):
            for ny in (y0 + 22, y1 - 22):
                d.ellipse((nx - 4, ny - 4, nx + 4, ny + 4), fill=(26, 22, 22, 235), outline=(92, 74, 58, 180))
        # Deep horizontal plank groove bevel
        d.line([(0, y0), (w, y0)], fill=(16, 9, 5, 245), width=5)
        d.line([(0, y0 + 3), (w, y0 + 3)], fill=(98, 66, 38, 115), width=2)

    wall = wall.filter(ImageFilter.GaussianBlur(0.8))

    # Warm tavern chandelier spotlight from top-center + deep cozy dark vignette
    light = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(light)
    ld.ellipse((150, -140, w - 150, 520), fill=(255, 196, 104, 66))
    light = light.filter(ImageFilter.GaussianBlur(85))
    wall = Image.alpha_composite(wall, light)

    vig = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    vd.rectangle((0, 0, w, h), outline=(10, 5, 3, 215), width=58)
    vig = vig.filter(ImageFilter.GaussianBlur(48))
    wall = Image.alpha_composite(wall, vig)
    return wall


def _prepare_tavern_wanted(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H
    seed = int(opts.get("seed", 818))
    kit = _resolve_frame_kit(spec, base_dir)
    beam_bronze = _load_kit_image(kit, "beam_bronze", fallback_key="beam_gold")
    seal_skull = _load_kit_image(kit, "seal_skull", fallback_key="seal_swords")
    seal_swords = _load_kit_image(kit, "seal_swords", fallback_key="medallion_hs")
    rivet_iron = _load_kit_image(kit, "rivet_iron", fallback_key="rivet_steel")
    rivet_gold = _load_kit_image(kit, "rivet_gold", fallback_key="rivet_iron")

    # Rich Blizzard painted tavern oak backdrop (e.g. FireFestival_1T_Playspace_Diffuse) or painterly dark-oak wall
    if "bg" in slots and slots["bg"]:
        bg_cfg = _slot_cfg(slots["bg"])
        wall = _fit_cover(_load_slot_image(bg_cfg, base_dir, default_contrast=1.12, default_color=1.08), w, h, ax=0.5, ay=0.5).convert("RGBA")
        # Slight warm darkening + depth-of-field blur so pinned parchment posters leap off the oak board!
        wall = ImageEnhance.Brightness(wall).enhance(float(opts.get("bg_brightness", 0.68)))
        wall = wall.filter(ImageFilter.GaussianBlur(float(opts.get("bg_blur", 1.1))))
        # Warm chandelier pool from top-center + deep cozy corner vignette
        lamp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(lamp).ellipse((180, -160, w - 180, 480), fill=(255, 198, 108, 74))
        wall = Image.alpha_composite(wall, lamp.filter(ImageFilter.GaussianBlur(82)))
        vig = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(vig).rectangle((0, 0, w, h), outline=(12, 6, 3, 225), width=62)
        wall = Image.alpha_composite(wall, vig.filter(ImageFilter.GaussianBlur(52)))
    else:
        wall = _build_oak_plank_wall(w, h, seed=seed)

    # Load real Blizzard parchment if provided, cropping 15% off margins so pre-baked dark border vanishes cleanly!
    parch_src = None
    if "parchment" in slots and slots["parchment"]:
        pp = _resolve_path(_slot_cfg(slots["parchment"])["path"], base_dir)
        if pp.is_file():
            raw_p = Image.open(pp).convert("RGB")
            pw0, ph0 = raw_p.size
            parch_src = raw_p.crop((int(pw0 * 0.16), int(ph0 * 0.16), int(pw0 * 0.84), int(ph0 * 0.84)))
            parch_src = ImageEnhance.Brightness(parch_src).enhance(1.06)
            parch_src = ImageEnhance.Contrast(parch_src).enhance(1.04)

    seal_rgb = _parse_hex(opts.get("seal_color", "#991b1b"))
    ink_rgb = _parse_hex(opts.get("ink_color", "#3b2314"))

    def make_poster(
        slot_key: str,
        pw: int,
        ph: int,
        angle: float,
        poster_seed: int,
        *,
        pin_style: str = "iron_nail",
        is_center: bool = False,
    ) -> Any:
        prng = random.Random(poster_seed)
        pad = 50
        card = Image.new("RGBA", (pw + pad * 2, ph + pad * 2), (0, 0, 0, 0))

        # Clean warm antique parchment sheet
        if parch_src is not None:
            paper = _fit_cover(parch_src, pw, ph, ax=prng.uniform(0.25, 0.75), ay=prng.uniform(0.25, 0.75)).convert("RGBA")
        else:
            paper = Image.new("RGBA", (pw, ph), (226, 202, 156, 255))
            pd = ImageDraw.Draw(paper)
            for _ in range(90):
                rx, ry = prng.randint(0, pw), prng.randint(0, ph)
                rr = prng.randint(18, 68)
                pd.ellipse((rx - rr, ry - rr, rx + rr, ry + rr), fill=(198, 168, 120, 26))
            paper = paper.filter(ImageFilter.GaussianBlur(14))

        # Organic deckled paper edges + small hand-torn corner nicks
        pts: list[tuple[float, float]] = []
        steps_edge = 22
        for i in range(steps_edge):
            t = i / steps_edge
            nick = 9.0 if (i == 5 and not is_center) else 0.0
            pts.append((pw * t, prng.uniform(1.5, 6.0) + nick))
        for i in range(steps_edge):
            t = i / steps_edge
            nick = 10.0 if (i == 14) else 0.0
            pts.append((pw - prng.uniform(1.5, 6.0) - nick, ph * t))
        for i in range(steps_edge):
            t = 1.0 - i / steps_edge
            nick = 8.0 if (i == 9) else 0.0
            pts.append((pw * t, ph - prng.uniform(1.5, 6.0) - nick))
        for i in range(steps_edge):
            t = 1.0 - i / steps_edge
            pts.append((prng.uniform(1.5, 6.0), ph * t))

        pmask = Image.new("L", (pw * 2, ph * 2), 0)
        ImageDraw.Draw(pmask).polygon([(x * 2, y * 2) for x, y in pts], fill=255)
        pmask = pmask.resize((pw, ph), Image.Resampling.LANCZOS)

        # Warm toasted antique paper edge burn + subtle aged vignette
        edge_burn = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        ImageDraw.Draw(edge_burn).rectangle((0, 0, pw - 1, ph - 1), outline=(96, 58, 22, 168), width=20)
        paper = Image.alpha_composite(paper, edge_burn.filter(ImageFilter.GaussianBlur(11)))

        # Hand-inked double decorative medieval border (2x crispness)
        pd = ImageDraw.Draw(paper)
        m_out = 16
        m_in = 22
        pd.rectangle((m_out, m_out, pw - m_out, ph - m_out), outline=(*ink_rgb, 170), width=2)
        pd.rectangle((m_in, m_in, pw - m_in, ph - m_in), outline=(*ink_rgb, 95), width=1)
        for cx_d, cy_d in ((m_out, m_out), (pw - m_out, m_out), (m_out, ph - m_out), (pw - m_out, ph - m_out)):
            pd.polygon([(cx_d, cy_d - 5), (cx_d + 5, cy_d), (cx_d, cy_d + 5), (cx_d - 5, cy_d)], fill=(*ink_rgb, 195))

        # Heroic larger portrait window inside parchment (100% original artist colors — NO brown multiply wash!)
        art_m = 28
        art_top = 72 if is_center else 36
        art_bot = ph - 44
        aw, ah = pw - art_m * 2, art_bot - art_top
        scfg = _slot_cfg(slots[slot_key])
        sim = _load_slot_image(scfg, base_dir).convert("RGB")
        fit = _fit_cover(sim, aw, ah, ax=float(scfg.get("ax", 0.50)), ay=float(scfg.get("ay", 0.14 if is_center else 0.18)))
        paper.paste(fit.convert("RGBA"), (art_m, art_top))
        if beam_bronze is not None:
            rect_pts = [(art_m, art_top), (art_m + aw, art_top), (art_m + aw, art_top + ah), (art_m, art_top + ah)]
            _draw_textured_polyline(paper, rect_pts, beam_bronze, thickness=9, closed=True, corner_sprite=rivet_iron, corner_size=14)
        else:
            pd.rectangle((art_m - 2, art_top - 2, art_m + aw + 2, art_top + ah + 2), outline=(*ink_rgb, 235), width=3)

        # Clean antique ornament flourish rule beneath portrait
        fy = art_bot + 19
        pd.line([(art_m + 18, fy), (pw - art_m - 18, fy)], fill=(*ink_rgb, 155), width=2)
        if rivet_gold is not None:
            _stamp_ornament(paper, rivet_gold, pw // 2, fy, 16, shadow=True, shadow_blur=2.5)
        else:
            for sx_star in (pw // 2 - 26, pw // 2, pw // 2 + 26):
                r_st = 5 if sx_star == pw // 2 else 3
                pd.polygon(
                    [(sx_star, fy - r_st), (sx_star + r_st, fy), (sx_star, fy + r_st), (sx_star - r_st, fy)],
                    fill=(*seal_rgb, 215) if sx_star == pw // 2 else (*ink_rgb, 185),
                )

        paper.putalpha(pmask)

        # Realistic Blizzard fasteners: forged iron studs on flanking posters, real Blizzard ribbon seal on center!
        fastener = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        if pin_style == "wax_seal":
            if seal_skull is not None:
                # Authentic Blizzard sculpted skull & crimson-ribbon seal medallion!
                _stamp_ornament(fastener, seal_skull, pw - 52, ph - 58, 92, angle=-6.0, shadow=True, shadow_offset=(3, 6), shadow_blur=6.0)
            else:
                wx, wy, wr = pw - 50, ph - 48, 29
                rib = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                rdraw = ImageDraw.Draw(rib)
                rdraw.polygon([(wx - 12, wy + 8), (wx - 28, wy + 52), (wx - 14, wy + 44), (wx - 2, wy + 56), (wx + 2, wy + 12)], fill=(116, 20, 26, 235))
                rdraw.polygon([(wx + 2, wy + 10), (wx + 12, wy + 54), (wx + 22, wy + 42), (wx + 32, wy + 48), (wx + 18, wy + 6)], fill=(142, 24, 30, 235))
                fastener = Image.alpha_composite(fastener, rib.filter(ImageFilter.GaussianBlur(0.5)))
                blob_pts = []
                for k in range(40):
                    ang = 2.0 * math.pi * k / 40.0
                    r_j = wr * (1.0 + 0.09 * math.sin(ang * 5.0 + poster_seed) + 0.06 * math.cos(ang * 3.0 - poster_seed * 2))
                    blob_pts.append((wx + math.cos(ang) * r_j, wy + math.sin(ang) * r_j))
                wsh = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                ImageDraw.Draw(wsh).polygon([(px + 3, py + 6) for px, py in blob_pts], fill=(12, 3, 2, 185))
                fastener = Image.alpha_composite(fastener, wsh.filter(ImageFilter.GaussianBlur(5.0)))
                wd = ImageDraw.Draw(fastener)
                wd.polygon(blob_pts, fill=(*seal_rgb, 255))
        else:
            nx, ny = pw // 2, 22
            if rivet_iron is not None:
                _stamp_ornament(fastener, rivet_iron, nx, ny, 28, shadow=True, shadow_offset=(2, 5), shadow_blur=4.0)
            else:
                nsh = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                ImageDraw.Draw(nsh).polygon([(nx - 4, ny + 2), (nx + 14, ny + 18), (nx + 6, ny + 22), (nx - 8, ny + 6)], fill=(14, 8, 4, 155))
                fastener = Image.alpha_composite(fastener, nsh.filter(ImageFilter.GaussianBlur(3.2)))
                nd = ImageDraw.Draw(fastener)
                nail_pts = [(nx + math.cos(math.radians(a)) * 10.5, ny + math.sin(math.radians(a)) * 9.5) for a in range(0, 360, 45)]
                nd.polygon(nail_pts, fill=(42, 38, 40, 255), outline=(18, 14, 16, 255))
            if seal_swords is not None and not is_center:
                _stamp_ornament(fastener, seal_swords, pw - 42 if angle < 0 else 42, ph - 48, 62, angle=5.0 if angle < 0 else -5.0, shadow=True, shadow_blur=5.0)

        paper = Image.alpha_composite(paper, fastener)

        # Deep realistic 3D paper drop shadow onto oak planks / underlying posters
        sh = Image.new("RGBA", card.size, (0, 0, 0, 0))
        sh_alpha = pmask.point(lambda v: int(v * 0.84))
        sh_fill = Image.new("RGBA", (pw, ph), (4, 2, 1, 255))
        sh_fill.putalpha(sh_alpha)
        sh.paste(sh_fill, (pad + 9, pad + 16))
        sh = sh.filter(ImageFilter.GaussianBlur(16 if is_center else 12))
        card.alpha_composite(sh)
        card.alpha_composite(paper, (pad, pad))

        return card.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)

    # Layer angled flanking posters beneath, overlapping heroic center bounty poster proud in front
    p_left = make_poster("left", 328, 430, float(opts.get("left_angle", 7.2)), seed + 1, pin_style="iron_nail", is_center=False)
    p_right = make_poster("right", 328, 430, float(opts.get("right_angle", -7.2)), seed + 2, pin_style="iron_nail", is_center=False)
    p_center = make_poster("center", 408, 488, float(opts.get("center_angle", -1.8)), seed + 3, pin_style="wax_seal", is_center=True)

    wall.alpha_composite(p_left, (int(214 - p_left.width // 2), int(336 - p_left.height // 2)))
    wall.alpha_composite(p_right, (int(962 - p_right.width // 2), int(336 - p_right.height // 2)))
    wall.alpha_composite(p_center, (int(588 - p_center.width // 2), int(332 - p_center.height // 2)))

    # Soft warm hearth bokeh motes in top chandelier glow
    rng = random.Random(seed + 99)
    motes = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    md = ImageDraw.Draw(motes)
    for _ in range(28):
        mx = rng.uniform(44, w - 44)
        my = rng.uniform(36, h - 36)
        mr = rng.uniform(2.0, 5.2)
        md.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=(255, 214, 134, rng.randint(55, 145)))
    motes = motes.filter(ImageFilter.GaussianBlur(4.2))

    p_scene = work_dir / "08_tavern_wanted_scene.png"
    wall.save(p_scene)
    p_motes = work_dir / "08_tavern_wanted_motes.png"
    motes.save(p_motes)

    steps = _chrome_steps(spec)
    steps.extend([
        {"cmd": "layer.select", "params": {"layer": 283}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_scene), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Tavern_Wanted"}},
        {"cmd": "layer.moveTo", "params": {"target": 283, "position": "below"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Tavern_Wanted"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_motes), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Tavern_Motes", "blend": "Screen"}},
    ])
    return steps


# ==============================================================================
# TEMPLATE 9: PRISM-SHARDS (5 floating 3D faceted crystal shards & splinters)
# ==============================================================================
def _prepare_prism_shards(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H
    kit = _resolve_frame_kit(spec, base_dir)
    beam_crystal = _load_kit_image(kit, "beam_crystal", fallback_key="beam_steel")
    node_hex = _load_kit_image(kit, "node_crystal_hex", fallback_key="rivet_steel")

    c_pri = _parse_hex(opts.get("primary_color", "#38bdf8"))
    c_sec = _parse_hex(opts.get("secondary_color", "#c084fc"))
    c_acc = _parse_hex(opts.get("accent_color", "#fbbf24"))

    # Deep swirling abyssal/arcane nebula backdrop visible in the gaps between floating shards
    if "bg" in slots and slots["bg"]:
        bg_cfg = _slot_cfg(slots["bg"])
        canvas = _fit_cover(_load_slot_image(bg_cfg, base_dir, default_contrast=1.15, default_color=1.15), w, h, ax=0.5, ay=0.45).convert("RGBA")
        canvas = canvas.filter(ImageFilter.GaussianBlur(float(opts.get("bg_blur", 3.0))))
        canvas = Image.alpha_composite(canvas, Image.new("RGBA", (w, h), (6, 8, 22, int(opts.get("bg_darken", 140)))))
    else:
        canvas = Image.new("RGBA", (w, h), (7, 10, 24, 255))

    # Luminous prismatic nebula leak behind shard gaps
    neb = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    nd = ImageDraw.Draw(neb)
    nd.ellipse((240, 60, 936, 560), fill=(*c_pri, 72))
    nd.ellipse((40, 120, 520, 560), fill=(*c_sec, 62))
    nd.ellipse((656, 40, 1136, 520), fill=(*c_acc, 48))
    canvas = Image.alpha_composite(canvas, neb.filter(ImageFilter.GaussianBlur(58)))

    # 5 floating 3D crystal polygons with real glowing gaps between them
    shard_defs: list[tuple[str, list[tuple[float, float]], tuple[int, int, int], bool]] = [
        (
            "top_left",
            [(36, 36), (394, 28), (354, 266), (48, 304)],
            c_pri,
            False,
        ),
        (
            "bottom_left",
            [(46, 330), (352, 294), (406, 564), (34, 560)],
            c_sec,
            False,
        ),
        (
            "top_right",
            [(782, 28), (1140, 36), (1128, 304), (822, 266)],
            c_acc,
            False,
        ),
        (
            "bottom_right",
            [(824, 294), (1130, 330), (1142, 560), (770, 564)],
            c_pri,
            False,
        ),
        (
            "center",
            [(424, 24), (752, 24), (796, 326), (722, 570), (454, 570), (380, 326)],
            c_sec,
            True,
        ),
    ]

    for skey, poly, rim_rgb, is_center in shard_defs:
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        x0, x1 = int(min(xs)), int(max(xs))
        y0, y1 = int(min(ys)), int(max(ys))
        sw, sh = x1 - x0, y1 - y0

        # Offset 3D floating shadow cast onto nebula below
        sh_im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dx_s = 0 if is_center else (10 if (x0 + x1) / 2 < 588 else -10)
        ImageDraw.Draw(sh_im).polygon([(px + dx_s, py + 16) for px, py in poly], fill=(2, 3, 12, 225))
        canvas.alpha_composite(sh_im.filter(ImageFilter.GaussianBlur(16 if is_center else 11)))

        # Seamless full-height portrait fit — 100% original artist gamma & ZERO horizontal top-strip cut!
        scfg = _slot_cfg(slots[skey])
        sim = _load_slot_image(scfg, base_dir).convert("RGBA")
        shard_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        fit_main = _fit_cover(
            sim,
            sw,
            sh,
            ax=float(scfg.get("ax", 0.50)),
            ay=float(scfg.get("ay", 0.14 if is_center else 0.22)),
        )
        shard_layer.paste(fit_main, (x0, y0))

        # Preserve 100% original hero gamma inside every crystal shard (crystal refraction lives on rim bevels only!)
        canvas.paste(shard_layer, (0, 0), _poly_mask(poly, feather=0.5))

        if beam_crystal is not None:
            # Real Blizzard faceted diamond-crystal beams tinted gently toward each shard's prismatic hue!
            _draw_textured_polyline(
                canvas,
                poly,
                beam_crystal,
                thickness=14 if is_center else 11,
                closed=True,
                glow_rgb=rim_rgb,
                glow_width=2,
                corner_sprite=node_hex,
                corner_size=24 if is_center else 18,
                rim_dark=True,
                tint_rgb=rim_rgb,
                tint_strength=0.42,
            )
            if is_center:
                gem_bot = _load_kit_image(kit, _pick_gem_key(rim_rgb), fallback_key="gem_violet")
                if gem_bot is not None:
                    _stamp_ornament(canvas, gem_bot, 588, 570, 42, glow_rgb=rim_rgb, shadow_blur=5.0)
        else:
            # Offline fallback 2x supersampled faceted crystal refraction bevel rim
            rim2 = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
            rd = ImageDraw.Draw(rim2)
            p2 = [(px * 2, py * 2) for px, py in poly]
            closed = p2 + [p2[0]]
            rd.line(closed, fill=(*rim_rgb, 235), width=16 if is_center else 12, joint="curve")
            rd.line(closed, fill=(235, 252, 255, 245), width=5 if is_center else 4, joint="curve")
            rim_1x = rim2.resize((w, h), Image.Resampling.LANCZOS)
            canvas.alpha_composite(rim_1x.filter(ImageFilter.GaussianBlur(5)))
            canvas.alpha_composite(rim_1x)

    # Floating Blizzard faceted gem splinters & prismatic bokeh drifting in the glowing gaps
    rng = random.Random(int(opts.get("seed", 919)))
    splinters = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gap_anchors = [
        (386, 164, c_pri), (372, 288, c_sec), (384, 434, c_pri),
        (790, 164, c_acc), (804, 288, c_sec), (792, 434, c_pri),
        (210, 312, c_sec), (966, 312, c_acc),
    ]
    gem_sprites = [g for g in (_load_kit_image(kit, _pick_gem_key(c)) for c in (c_pri, c_sec, c_acc)) if g is not None]
    if gem_sprites:
        for gx, gy, gcol in gap_anchors:
            gs = _load_kit_image(kit, _pick_gem_key(gcol)) or gem_sprites[0]
            _stamp_ornament(
                splinters,
                gs,
                gx + rng.uniform(-12, 12),
                gy + rng.uniform(-16, 16),
                rng.randint(18, 28),
                angle=rng.uniform(-25, 25),
                shadow=False,
                opacity=0.88,
                glow_rgb=gcol,
            )
    else:
        splinters2 = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
        sd = ImageDraw.Draw(splinters2)
        for gx, gy, gcol in gap_anchors:
            for _ in range(3):
                sx = (gx + rng.uniform(-34, 34)) * 2
                sy = (gy + rng.uniform(-44, 44)) * 2
                sr = rng.uniform(8, 22)
                ang = rng.uniform(0, math.pi)
                pts_s = [
                    (sx + math.cos(ang) * sr, sy + math.sin(ang) * sr),
                    (sx + math.cos(ang + 1.4) * sr * 0.45, sy + math.sin(ang + 1.4) * sr * 0.45),
                    (sx - math.cos(ang) * sr, sy - math.sin(ang) * sr),
                    (sx - math.cos(ang + 1.4) * sr * 0.45, sy - math.sin(ang + 1.4) * sr * 0.45),
                ]
                sd.polygon(pts_s, fill=(*gcol, 195), outline=(245, 252, 255, 245))
        splinters = splinters2.resize((w, h), Image.Resampling.LANCZOS)
        splinters = Image.alpha_composite(splinters.filter(ImageFilter.GaussianBlur(4)), splinters)

    p_scene = work_dir / "09_prism_shards_scene.png"
    canvas.save(p_scene)
    p_vfx = work_dir / "09_prism_shards_splinters.png"
    splinters.save(p_vfx)

    steps = _chrome_steps(spec)
    steps.extend([
        {"cmd": "layer.select", "params": {"layer": 283}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_scene), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Prism_Shards"}},
        {"cmd": "layer.moveTo", "params": {"target": 283, "position": "below"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Prism_Shards"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_vfx), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Prism_Splinters", "blend": "Screen"}},
    ])
    return steps


# ==============================================================================
# TEMPLATE 10: CUTOUT-DIORAMA (Seamless painterly mural / 3D diorama, zero panels)
# ==============================================================================
def _prepare_cutout_diorama(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageDraw, ImageFilter

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H
    kit = _resolve_frame_kit(spec, base_dir)
    cut_cache = work_dir.parent / "_cutouts_cache"
    blend_mode = str(opts.get("blend_mode", "painterly")).lower()

    sky_rgb = _parse_hex(opts.get("glow_color", "#38bdf8"))
    warm_rgb = _parse_hex(opts.get("accent_color", "#fbbf24"))

    # 1. Atmospheric base backdrop (visible behind cutouts or between feathered panorama edges)
    if slots.get("bg"):
        bg_cfg = _slot_cfg(slots["bg"])
        canvas = _fit_cover(_load_slot_image(bg_cfg, base_dir), w, h, ax=float(bg_cfg.get("ax", 0.50)), ay=float(bg_cfg.get("ay", 0.42))).convert("RGBA")
        blur_r = float(opts.get("bg_blur", 1.8))
        if blur_r > 0:
            canvas = canvas.filter(ImageFilter.GaussianBlur(blur_r))
        darken = int(opts.get("bg_darken", 42))
        if darken > 0:
            canvas = Image.alpha_composite(canvas, Image.new("RGBA", (w, h), (8, 12, 24, darken)))
    else:
        canvas = Image.new("RGBA", (w, h), (14, 18, 34, 255))

    def place_transparent_sprite(
        im_rgba: Any,
        cfg: dict[str, Any],
        *,
        default_cx: int,
        default_bottom_y: int,
        default_h: int,
        rim_rgb: tuple[int, int, int] | None = None,
        shadow_offset: tuple[int, int] = (0, 10),
        shadow_blur: float = 14.0,
    ) -> None:
        target_h = int(cfg.get("h", default_h))
        sc = target_h / float(max(1, im_rgba.height))
        nw, nh = max(1, int(round(im_rgba.width * sc))), max(1, int(round(im_rgba.height * sc)))
        max_w = int(cfg.get("max_w", int(w * 0.62)))
        if nw > max_w:
            sc2 = max_w / float(nw)
            nw, nh = max(1, int(round(nw * sc2))), max(1, int(round(nh * sc2)))
        rs = im_rgba.resize((nw, nh), Image.Resampling.LANCZOS)
        cx_p = int(cfg.get("cx", default_cx))
        bot_y = int(cfg.get("bottom_y", default_bottom_y))
        px = int(round(cx_p - nw / 2.0))
        py = int(round(bot_y - nh))

        if rim_rgb is not None:
            pad_r = 34
            aura = Image.new("RGBA", (nw + pad_r * 2, nh + pad_r * 2), (0, 0, 0, 0))
            fill_a = Image.new("RGBA", (nw, nh), (*rim_rgb, 255))
            fill_a.putalpha(rs.getchannel("A").point(lambda v: int(v * 0.38)))
            aura.paste(fill_a, (pad_r, pad_r))
            canvas.alpha_composite(aura.filter(ImageFilter.GaussianBlur(18.0)), (px - pad_r, py - pad_r))

        pad_s = int(shadow_blur * 2.5) + 8
        sh = Image.new("RGBA", (nw + pad_s * 2, nh + pad_s * 2), (0, 0, 0, 0))
        sh_fill = Image.new("RGBA", (nw, nh), (4, 6, 14, 255))
        sh_fill.putalpha(rs.getchannel("A").point(lambda v: int(v * 0.72)))
        sh.paste(sh_fill, (pad_s, pad_s))
        canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(shadow_blur)), (px - pad_s + shadow_offset[0], py - pad_s + shadow_offset[1]))
        canvas.alpha_composite(rs, (px, py))

    if blend_mode == "cutout":
        # Explicit cutout diorama mode (for pre-cleaned transparent PNGs or neural cutouts)
        spot = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(spot)
        sd.ellipse((220, 40, w - 220, h + 80), fill=(*sky_rgb, 64))
        sd.ellipse((380, 160, w - 380, h + 40), fill=(*warm_rgb, 44))
        canvas = Image.alpha_composite(canvas, spot.filter(ImageFilter.GaussianBlur(58)))
        for skey, dcx, dbot, dh, rcol, sh_off, sh_b in (
            ("back_left", 420, 360, 305, warm_rgb, (4, 8), 10.0),
            ("back_right", 770, 360, 305, sky_rgb, (-4, 8), 10.0),
            ("left", 238, h + 24, 545, sky_rgb, (12, 10), 16.0),
            ("right", w - 238, h + 24, 545, sky_rgb, (-12, 10), 16.0),
            ("center", 588, h + 16, 395, warm_rgb, (0, 12), 16.0),
            ("front_right", w - 110, h + 12, 300, warm_rgb, (-8, 8), 12.0),
        ):
            if not slots.get(skey):
                continue
            cfg = _slot_cfg(slots[skey])
            im = _ensure_cutout_rgba(cfg, base_dir, cut_cache)
            place_transparent_sprite(im, cfg, default_cx=dcx, default_bottom_y=dbot, default_h=dh, rim_rgb=rcol, shadow_offset=sh_off, shadow_blur=sh_b)
    else:
        # Default "painterly" seamless mural mode: ZERO jagged cutouts, ZERO floating clipped wings!
        # Left & right flank heroes anchor cleanly edge-to-edge while the centerpiece fuses seamlessly across the middle.
        if slots.get("left"):
            lc = _slot_cfg(slots["left"])
            lim = _load_slot_image(lc, base_dir, allow_alpha=True)
            if _has_transparency(lim):
                place_transparent_sprite(lim.convert("RGBA"), lc, default_cx=238, default_bottom_y=h + 18, default_h=545, rim_rgb=sky_rgb)
            else:
                lw = int(lc.get("w", 520))
                lh = int(lc.get("h", h))
                lfit = _fit_cover(lim.convert("RGB"), lw, lh, ax=float(lc.get("ax", 0.44)), ay=float(lc.get("ay", 0.16))).convert("RGBA")
                lfit = _feather_edges(lfit, right=int(lc.get("feather_right", 150)), top=int(lc.get("feather_top", 0)))
                canvas.alpha_composite(lfit, (int(lc.get("x", 0)), int(lc.get("y", 0))))

        if slots.get("right"):
            rc = _slot_cfg(slots["right"])
            rim_im = _load_slot_image(rc, base_dir, allow_alpha=True)
            if _has_transparency(rim_im):
                place_transparent_sprite(rim_im.convert("RGBA"), rc, default_cx=w - 238, default_bottom_y=h + 18, default_h=545, rim_rgb=warm_rgb)
            else:
                rw = int(rc.get("w", 520))
                rh = int(rc.get("h", h))
                rfit = _fit_cover(rim_im.convert("RGB"), rw, rh, ax=float(rc.get("ax", 0.56)), ay=float(rc.get("ay", 0.18))).convert("RGBA")
                rfit = _feather_edges(rfit, left=int(rc.get("feather_left", 150)), top=int(rc.get("feather_top", 0)))
                canvas.alpha_composite(rfit, (int(rc.get("x", w - rw)), int(rc.get("y", 0))))

        # Subtle atmospheric light bridge harmonizing the flanks behind centerpiece
        bridge = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bridge)
        bd.ellipse((280, -40, w - 280, h + 60), fill=(*warm_rgb, 42))
        canvas = Image.alpha_composite(canvas, bridge.filter(ImageFilter.GaussianBlur(58)))

        if slots.get("center"):
            cc = _slot_cfg(slots["center"])
            cim = _load_slot_image(cc, base_dir, allow_alpha=True)
            if _has_transparency(cim):
                place_transparent_sprite(cim.convert("RGBA"), cc, default_cx=588, default_bottom_y=h + 16, default_h=430, rim_rgb=warm_rgb)
            else:
                cw = int(cc.get("w", 610))
                ch = int(cc.get("h", h))
                cfit = _fit_cover(cim.convert("RGB"), cw, ch, ax=float(cc.get("ax", 0.50)), ay=float(cc.get("ay", 0.08))).convert("RGBA")
                cfit = _feather_edges(
                    cfit,
                    left=int(cc.get("feather_left", 142)),
                    right=int(cc.get("feather_right", 142)),
                    top=int(cc.get("feather_top", 0)),
                )
                cx_c = int(cc.get("cx", 588))
                cy_c = int(cc.get("y", 0))
                canvas.alpha_composite(cfit, (int(round(cx_c - cw / 2.0)), cy_c))

        # Optional extra pre-cut transparent accents (only if explicitly supplied)
        for skey, dcx, dbot, dh, rcol in (
            ("back_left", 420, 350, 280, warm_rgb),
            ("back_right", 760, 350, 280, sky_rgb),
            ("front_right", w - 115, h + 10, 290, warm_rgb),
        ):
            if not slots.get(skey):
                continue
            ecfg = _slot_cfg(slots[skey])
            eim = _load_slot_image(ecfg, base_dir, allow_alpha=True)
            if _has_transparency(eim):
                place_transparent_sprite(eim.convert("RGBA"), ecfg, default_cx=dcx, default_bottom_y=dbot, default_h=dh, rim_rgb=rcol)
            else:
                ew, eh = int(ecfg.get("w", 280)), int(ecfg.get("h", 280))
                efit = _fit_cover(eim.convert("RGB"), ew, eh, ax=float(ecfg.get("ax", 0.5)), ay=float(ecfg.get("ay", 0.25))).convert("RGBA")
                efit.putalpha(_radial_soft_mask(ew, eh, 0.5, 0.48, power=1.6, flat_core=0.45))
                canvas.alpha_composite(efit, (int(ecfg.get("cx", dcx) - ew // 2), int(ecfg.get("bottom_y", dbot) - eh)))

        # Grounded bottom atmospheric haze ribbon (unifies bottom edge without touching faces!)
        mist = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        md_m = ImageDraw.Draw(mist)
        md_m.rectangle((0, h - 58, w, h), fill=(10, 8, 18, 92))
        canvas = Image.alpha_composite(canvas, mist.filter(ImageFilter.GaussianBlur(28)))

    # 3. Optional Blizzard sculpted dragon corners (OFF by default — never double-frame inside [291]!)
    if opts.get("dragon_corners", False):
        c_tl = _load_kit_image(kit, "corner_dragon_gold_tl")
        c_tr = _load_kit_image(kit, "corner_dragon_gold_tr")
        if c_tl is not None:
            _stamp_ornament(canvas, c_tl, 96, 82, 136, shadow=True, shadow_offset=(4, 8), shadow_blur=9.0)
        if c_tr is not None:
            _stamp_ornament(canvas, c_tr, w - 96, 82, 136, shadow=True, shadow_offset=(-4, 8), shadow_blur=9.0)

    # 4. Soft atmospheric motes / embers (Screen blend)
    rng = random.Random(int(opts.get("seed", 1010)))
    motes = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    md = ImageDraw.Draw(motes)
    for _ in range(28):
        mx = rng.uniform(54, w - 54)
        my = rng.uniform(55, h - 40)
        mr = rng.uniform(1.4, 3.2)
        col = warm_rgb if rng.random() < 0.6 else sky_rgb
        md.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=(*col, rng.randint(105, 195)))
    motes = Image.alpha_composite(motes.filter(ImageFilter.GaussianBlur(4.2)), motes.filter(ImageFilter.GaussianBlur(1.2)))

    p_scene = work_dir / "10_cutout_diorama_scene.png"
    canvas.save(p_scene)
    p_motes = work_dir / "10_cutout_diorama_motes.png"
    motes.save(p_motes)

    steps = _chrome_steps(spec)
    steps.extend([
        {"cmd": "layer.select", "params": {"layer": 283}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_scene), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Diorama_Ensemble"}},
        {"cmd": "layer.moveTo", "params": {"target": 283, "position": "below"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Diorama_Ensemble"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_motes), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Diorama_Motes", "blend": "Screen"}},
    ])
    return steps


# ==============================================================================
# TEMPLATE 11: SPEECH-HERO (Hero/Bob showcase + sleek wide Blizzard speech bubble)
# ==============================================================================
def _prepare_speech_hero(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageDraw, ImageFilter

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H
    kit = _resolve_frame_kit(spec, base_dir)
    cut_cache = work_dir.parent / "_cutouts_cache"
    blend_mode = str(opts.get("blend_mode", "painterly")).lower()

    glow_l = _parse_hex(opts.get("left_glow", "#fb923c"))
    glow_r = _parse_hex(opts.get("right_glow", "#a855f7"))
    hero_cfg = _slot_cfg(slots["hero"])
    has_flanks = bool(slots.get("flank_left") or slots.get("flank_right"))

    # 1. Seamless full-bleed backdrop (painterly 3-hero composition OR full-bleed single keyart)
    if blend_mode == "cutout" or (slots.get("bg") and not has_flanks and bool(opts.get("cutout_hero", False))):
        # Explicit cutout mode
        if slots.get("bg"):
            bg_cfg = _slot_cfg(slots["bg"])
            canvas = _fit_cover(_load_slot_image(bg_cfg, base_dir), w, h, ax=float(bg_cfg.get("ax", 0.50)), ay=float(bg_cfg.get("ay", 0.45))).convert("RGBA")
            blur_r = float(opts.get("bg_blur", 2.0))
            if blur_r > 0:
                canvas = canvas.filter(ImageFilter.GaussianBlur(blur_r))
            darken = int(opts.get("bg_darken", 76))
            if darken > 0:
                canvas = Image.alpha_composite(canvas, Image.new("RGBA", (w, h), (10, 8, 22, darken)))
        else:
            canvas = Image.new("RGBA", (w, h), (14, 12, 26, 255))

        for fkey, dcx, dbot, dh in (("flank_left", 275, h + 22, 485), ("flank_right", w - 275, h + 22, 485)):
            if not slots.get(fkey):
                continue
            fcfg = _slot_cfg(slots[fkey])
            fim = _ensure_cutout_rgba(fcfg, base_dir, cut_cache)
            th = int(fcfg.get("h", dh))
            sc = th / float(max(1, fim.height))
            nw, nh = max(1, int(round(fim.width * sc))), max(1, int(round(fim.height * sc)))
            rs = fim.resize((nw, nh), Image.Resampling.LANCZOS)
            fx = int(round(int(fcfg.get("cx", dcx)) - nw / 2.0))
            fy = int(round(int(fcfg.get("bottom_y", dbot)) - nh))
            canvas.alpha_composite(rs, (fx, fy))

        him = _ensure_cutout_rgba(hero_cfg, base_dir, cut_cache)
        th = int(hero_cfg.get("h", 470))
        sc = th / float(max(1, him.height))
        nw, nh = max(1, int(round(him.width * sc))), max(1, int(round(him.height * sc)))
        rs = him.resize((nw, nh), Image.Resampling.LANCZOS)
        hx = int(round(int(hero_cfg.get("cx", 565)) - nw / 2.0))
        hy = int(round(int(hero_cfg.get("bottom_y", h + 18)) - nh))
        canvas.alpha_composite(rs, (hx, hy))
    elif has_flanks:
        # Default "painterly" 3-hero meta showcase: ZERO chopped stumps, ZERO empty dead space!
        if slots.get("bg"):
            bg_cfg = _slot_cfg(slots["bg"])
            canvas = _fit_cover(_load_slot_image(bg_cfg, base_dir), w, h, ax=float(bg_cfg.get("ax", 0.50)), ay=float(bg_cfg.get("ay", 0.45))).convert("RGBA")
            blur_r = float(opts.get("bg_blur", 2.2))
            if blur_r > 0:
                canvas = canvas.filter(ImageFilter.GaussianBlur(blur_r))
            darken = int(opts.get("bg_darken", 90))
            if darken > 0:
                canvas = Image.alpha_composite(canvas, Image.new("RGBA", (w, h), (10, 8, 20, darken)))
        else:
            canvas = Image.new("RGBA", (w, h), (14, 10, 24, 255))

        if slots.get("flank_left"):
            fl = _slot_cfg(slots["flank_left"])
            fl_im = _load_slot_image(fl, base_dir, allow_alpha=True)
            if _has_transparency(fl_im):
                th = int(fl.get("h", 495))
                sc = th / float(max(1, fl_im.height))
                rs = fl_im.convert("RGBA").resize((max(1, int(round(fl_im.width * sc))), max(1, int(round(fl_im.height * sc)))), Image.Resampling.LANCZOS)
                canvas.alpha_composite(rs, (int(fl.get("cx", 230) - rs.width // 2), int(fl.get("bottom_y", h + 16) - rs.height)))
            else:
                fw = int(fl.get("w", 530))
                ffit = _fit_cover(fl_im.convert("RGB"), fw, h, ax=float(fl.get("ax", 0.48)), ay=float(fl.get("ay", 0.22))).convert("RGBA")
                ffit = _feather_edges(ffit, right=int(fl.get("feather_right", 140)))
                canvas.alpha_composite(ffit, (int(fl.get("x", 0)), 0))

        if slots.get("flank_right"):
            fr = _slot_cfg(slots["flank_right"])
            fr_im = _load_slot_image(fr, base_dir, allow_alpha=True)
            if _has_transparency(fr_im):
                th = int(fr.get("h", 495))
                sc = th / float(max(1, fr_im.height))
                rs = fr_im.convert("RGBA").resize((max(1, int(round(fr_im.width * sc))), max(1, int(round(fr_im.height * sc)))), Image.Resampling.LANCZOS)
                canvas.alpha_composite(rs, (int(fr.get("cx", w - 230) - rs.width // 2), int(fr.get("bottom_y", h + 16) - rs.height)))
            else:
                fw = int(fr.get("w", 550))
                ffit = _fit_cover(fr_im.convert("RGB"), fw, h, ax=float(fr.get("ax", 0.50)), ay=float(fr.get("ay", 0.24))).convert("RGBA")
                ffit = _feather_edges(ffit, left=int(fr.get("feather_left", 145)))
                canvas.alpha_composite(ffit, (int(fr.get("x", w - fw)), 0))

        # Subtle warm tavern halo right behind the central hero's shoulders
        hero_cx = int(hero_cfg.get("cx", 522))
        halo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(halo).ellipse((hero_cx - 260, 120, hero_cx + 260, h + 80), fill=(255, 206, 128, 52))
        canvas = Image.alpha_composite(canvas, halo.filter(ImageFilter.GaussianBlur(54)))

        # Center foreground hero (100% intact arms & face — clean studio cutout with depth shadow OR smoothly feathered portrait!)
        him = _load_slot_image(hero_cfg, base_dir, allow_alpha=True)
        if _has_transparency(him):
            th = int(hero_cfg.get("h", 432))
            sc = th / float(max(1, him.height))
            nw, nh = max(1, int(round(him.width * sc))), max(1, int(round(him.height * sc)))
            max_w = int(hero_cfg.get("max_w", 620))
            if nw > max_w:
                sc2 = max_w / float(nw)
                nw, nh = max(1, int(round(nw * sc2))), max(1, int(round(nh * sc2)))
            rs = him.convert("RGBA").resize((nw, nh), Image.Resampling.LANCZOS)
            hx = int(round(hero_cx - nw / 2.0))
            hy = int(round(int(hero_cfg.get("bottom_y", h + 6)) - nh))
            # Soft warm rim light + grounded 3D cast shadow separating speaker cleanly from vivid flanks
            pad_h = 44
            rem = Image.new("RGBA", (nw + pad_h * 2, nh + pad_h * 2), (0, 0, 0, 0))
            rf = Image.new("RGBA", (nw, nh), (255, 218, 146, 255))
            rf.putalpha(rs.getchannel("A").point(lambda v: int(v * 0.34)))
            rem.paste(rf, (pad_h, pad_h))
            canvas.alpha_composite(rem.filter(ImageFilter.GaussianBlur(18)), (hx - pad_h, hy - pad_h))

            sh = Image.new("RGBA", (nw + pad_h * 2, nh + pad_h * 2), (0, 0, 0, 0))
            sh_f = Image.new("RGBA", (nw, nh), (5, 3, 12, 255))
            sh_f.putalpha(rs.getchannel("A").point(lambda v: int(v * 0.82)))
            sh.paste(sh_f, (pad_h, pad_h))
            canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)), (hx - pad_h, hy - pad_h + 10))
            canvas.alpha_composite(rs, (hx, hy))
        else:
            hy = int(hero_cfg.get("y", 96))
            hw = int(hero_cfg.get("w", 545))
            hh = int(hero_cfg.get("h", h - hy))
            hfit = _fit_cover(him.convert("RGB"), hw, hh, ax=float(hero_cfg.get("ax", 0.50)), ay=float(hero_cfg.get("ay", 0.08))).convert("RGBA")
            hfit = _feather_edges(
                hfit,
                left=int(hero_cfg.get("feather_left", 112)),
                right=int(hero_cfg.get("feather_right", 112)),
                top=int(hero_cfg.get("feather_top", 72 if hy > 0 else 0)),
            )
            canvas.alpha_composite(hfit, (int(round(hero_cx - hw / 2.0)), hy))
    else:
        # Pure full-bleed single keyart hero (exact iconic `bsg.jpg` / `heroes_tierlist.jpg` mode!)
        him = _load_slot_image(hero_cfg, base_dir, allow_alpha=True)
        if slots.get("bg") and _has_transparency(him):
            bg_cfg = _slot_cfg(slots["bg"])
            canvas = _fit_cover(_load_slot_image(bg_cfg, base_dir), w, h, ax=float(bg_cfg.get("ax", 0.50)), ay=float(bg_cfg.get("ay", 0.45))).convert("RGBA")
            th = int(hero_cfg.get("h", 470))
            sc = th / float(max(1, him.height))
            rs = him.convert("RGBA").resize((max(1, int(round(him.width * sc))), max(1, int(round(him.height * sc)))), Image.Resampling.LANCZOS)
            canvas.alpha_composite(rs, (int(hero_cfg.get("cx", 565) - rs.width // 2), int(hero_cfg.get("bottom_y", h + 18) - rs.height)))
        else:
            canvas = _fit_cover(
                him.convert("RGB"),
                w,
                h,
                ax=float(hero_cfg.get("ax", 0.50)),
                ay=float(hero_cfg.get("ay", 0.22)),
            ).convert("RGBA")

    # 2. Optional sculpted Blizzard Golden Inner Frame (OFF by default — NEVER double-frame inside [291]!)
    if opts.get("gold_frame", False):
        tex_gold = _load_kit_image(kit, "tex_gold_metal", fallback_key="tex_bronze_metal")
        m = 20
        _draw_masked_metal_poly(canvas, [(m, m), (w - m, m), (w - m, h - m), (m, h - m)], tex_gold, width_px=9.0, fallback_rgb=(208, 162, 72), accent_rgb=glow_r, shadow=True)

    # 3. Sleek Wide Authentic Blizzard Hearthstone Parchment Speech Bubble + Official Cyrillic Font!
    speech_text = str(opts.get("speech_text", "Всё о\nмете БГ")).strip()
    bubble_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if speech_text:
        tail = str(opts.get("bubble_variant", "bl")).lower()
        b_key = f"speech_bubble_{tail}"
        b_im = _load_kit_image(kit, "speech_bubble") or _load_kit_image(kit, b_key, fallback_key="speech_bubble_bl")
        font_p = kit.get("BNT85") or kit.get("Belwe") or kit.get("BlizzardGlobal")
        b_width = int(opts.get("speech_width", 328))
        rendered_b = _render_speech_bubble(
            b_im,
            speech_text,
            b_width,
            font_path=font_p,
            text_rgb=_parse_hex(opts.get("speech_color", "#1a110a")),
            tail_side=tail,
        )
        pos = opts.get("speech_pos") or [828, 204]
        _stamp_ornament(
            bubble_layer,
            rendered_b,
            float(pos[0]),
            float(pos[1]),
            max(rendered_b.width, rendered_b.height),
            angle=float(opts.get("speech_angle", -2.2)),
            shadow=True,
            shadow_offset=(4, 9),
            shadow_blur=14.0,
        )

    # 4. Subtle Screen-blended corner magic sparks amplifying action-keyart energy (never touches faces!)
    vfx_steps: list[dict[str, Any]] = []
    if opts.get("sparks", True):
        rng = random.Random(int(opts.get("seed", 1111)))
        sparks = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sparks)
        for _ in range(30):
            # Cluster sparks along left & right outer edges + bottom perimeter
            if rng.random() < 0.7:
                sx = rng.uniform(22, 240) if rng.random() < 0.5 else rng.uniform(w - 240, w - 22)
                sy = rng.uniform(44, h - 36)
            else:
                sx = rng.uniform(48, w - 48)
                sy = rng.uniform(h - 140, h - 22)
            sr = rng.uniform(1.4, 3.3)
            col = glow_l if sx < w * 0.5 else glow_r
            sd.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, rng.randint(120, 215)))
        sparks = Image.alpha_composite(sparks.filter(ImageFilter.GaussianBlur(4.2)), sparks.filter(ImageFilter.GaussianBlur(1.2)))
        p_sparks = work_dir / "11_speech_hero_sparks.png"
        sparks.save(p_sparks)
        vfx_steps = [
            {"cmd": "layer.select", "params": {"name": "Tpl_SpeechHero_Scene"}},
            {"cmd": "file.placeEmbedded", "params": {"path": str(p_sparks), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
            {"cmd": "layer.setProps", "params": {"name": "Tpl_SpeechHero_Sparks", "blend": "Screen"}},
        ]

    p_scene = work_dir / "11_speech_hero_scene.png"
    canvas.save(p_scene)
    p_bubble = work_dir / "11_speech_hero_bubble.png"
    bubble_layer.save(p_bubble)

    steps = _chrome_steps(spec)
    steps.extend([
        {"cmd": "layer.select", "params": {"layer": 283}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_scene), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_SpeechHero_Scene"}},
        {"cmd": "layer.moveTo", "params": {"target": 283, "position": "below"}},
        *vfx_steps,
        {"cmd": "layer.select", "params": {"name": "Tpl_SpeechHero_Sparks" if vfx_steps else "Tpl_SpeechHero_Scene"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_bubble), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_SpeechHero_Bubble"}},
    ])
    return steps


# ==============================================================================
# TEMPLATE 12: ANCHOR-CHAINS (Curved Bezier Blizzard ribbons/chains + 3 full-height titans)
# ==============================================================================
def _cubic_bezier_points(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    n: int = 800,
) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    denom = float(max(1, n - 1))
    for i in range(n):
        t = i / denom
        omt = 1.0 - t
        x = (omt ** 3) * p0[0] + 3.0 * (omt ** 2) * t * p1[0] + 3.0 * omt * (t ** 2) * p2[0] + (t ** 3) * p3[0]
        y = (omt ** 3) * p0[1] + 3.0 * (omt ** 2) * t * p1[1] + 3.0 * omt * (t ** 2) * p2[1] + (t ** 3) * p3[1]
        pts.append((x, y))
    return pts


def _render_curved_ribbon(
    curve_pts: list[tuple[float, float]],
    ribbon_rgba: Any | None,
    *,
    ribbon_width: float = 31.0,
    left_rim_rgb: tuple[int, int, int] = (56, 189, 248),
    right_rim_rgb: tuple[int, int, int] = (251, 146, 60),
    trench_width: float = 24.0,
    w: int = CANVAS_W,
    h: int = CANVAS_H,
) -> Any:
    """Warp a Blizzard hand-painted chain/beam/rope texture smoothly along an arbitrary curve at 2x supersampling."""
    from PIL import Image, ImageDraw, ImageFilter

    if ribbon_rgba is None:
        # Offline forged-steel curved fallback
        canvas = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        sp = [(x * 2, y * 2) for x, y in curve_pts[::4]]
        d.line(sp, fill=(7, 9, 18, 245), width=int(round(trench_width * 2)), joint="curve")
        d.line(sp, fill=(58, 66, 82, 255), width=int(round(ribbon_width * 1.15)), joint="curve")
        d.line(sp, fill=(*right_rim_rgb, 180), width=6, joint="curve")
        return canvas.resize((w, h), Image.Resampling.LANCZOS)

    try:
        import numpy as np
    except ImportError:
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        _draw_textured_polyline(
            canvas,
            curve_pts[::28],
            ribbon_rgba,
            thickness=int(round(ribbon_width)),
            glow_rgb=right_rim_rgb,
            glow_width=3,
            skip_endpoints=True,
        )
        return canvas

    ss = 2
    cw, ch = w * ss, h * ss
    pts = np.asarray(curve_pts, dtype=np.float64) * ss
    diffs = np.diff(pts, axis=0)
    seg_lens = np.hypot(diffs[:, 0], diffs[:, 1])
    s_arr = np.concatenate([[0.0], np.cumsum(seg_lens)])

    tang = np.zeros_like(pts)
    tang[1:-1] = pts[2:] - pts[:-2]
    tang[0] = pts[1] - pts[0]
    tang[-1] = pts[-1] - pts[-2]
    tang /= np.hypot(tang[:, 0], tang[:, 1])[:, None] + 1e-9
    norm = np.stack([tang[:, 1], -tang[:, 0]], axis=1)

    pad_px = int(math.ceil((ribbon_width * ss) * 0.75)) + 36
    x_min = max(0, int(math.floor(pts[:, 0].min())) - pad_px)
    x_max = min(cw - 1, int(math.ceil(pts[:, 0].max())) + pad_px)
    y_min = max(0, int(math.floor(pts[:, 1].min())) - pad_px)
    y_max = min(ch - 1, int(math.ceil(pts[:, 1].max())) + pad_px)

    xs = np.arange(x_min, x_max + 1, dtype=np.float64)
    ys = np.arange(y_min, y_max + 1, dtype=np.float64)
    gx, gy = np.meshgrid(xs, ys)
    bh, bw = gx.shape

    step = max(1, len(pts) // 400)
    c_sub, s_sub, n_sub = pts[::step], s_arr[::step], norm[::step]

    best_dist2 = np.full((bh, bw), 1e18, dtype=np.float64)
    best_idx = np.zeros((bh, bw), dtype=np.int32)
    chunk = 40
    for k0 in range(0, len(c_sub), chunk):
        ck = c_sub[k0 : k0 + chunk]
        dx = gx[:, :, None] - ck[None, None, :, 0]
        dy = gy[:, :, None] - ck[None, None, :, 1]
        d2 = dx * dx + dy * dy
        loc_min = np.argmin(d2, axis=2)
        loc_val = np.take_along_axis(d2, loc_min[:, :, None], axis=2)[:, :, 0]
        upd = loc_val < best_dist2
        best_dist2 = np.where(upd, loc_val, best_dist2)
        best_idx = np.where(upd, k0 + loc_min, best_idx)

    p_near = c_sub[best_idx]
    n_near = n_sub[best_idx]
    t_near = np.stack([-n_near[:, :, 1], n_near[:, :, 0]], axis=2)
    vx = gx - p_near[:, :, 0]
    vy = gy - p_near[:, :, 1]
    signed_d = vx * n_near[:, :, 0] + vy * n_near[:, :, 1]
    along_t = vx * t_near[:, :, 0] + vy * t_near[:, :, 1]
    s_exact = s_sub[best_idx] + along_t

    half_trench = (trench_width * ss) * 0.5
    trench_alpha = np.clip(1.0 - (np.abs(signed_d) - half_trench * 0.56) / max(1e-6, half_trench * 0.58), 0.0, 1.0)
    trench_alpha = trench_alpha * trench_alpha * (3.0 - 2.0 * trench_alpha) * 0.97

    edge_band = np.exp(-0.5 * ((np.abs(signed_d) - half_trench * 0.92) / (5.0 * ss)) ** 2)
    rim_rgb = np.where(
        (signed_d < 0)[:, :, None],
        np.array(left_rim_rgb, dtype=np.float32)[None, None, :],
        np.array(right_rim_rgb, dtype=np.float32)[None, None, :],
    )
    rim_alpha = edge_band * 0.62

    patch = np.zeros((bh, bw, 4), dtype=np.float32)
    patch[:, :, :3] = rim_rgb
    patch[:, :, 3] = rim_alpha * 255.0
    ta = trench_alpha[:, :, None]
    pa = patch[:, :, 3:4] / 255.0
    out_a = ta + pa * (1.0 - ta)
    trench_col = np.array([7.0, 9.0, 18.0], dtype=np.float32)[None, None, :]
    patch[:, :, :3] = (trench_col * ta + patch[:, :, :3] * pa * (1.0 - ta)) / np.maximum(out_a, 1e-6)
    patch[:, :, 3:4] = out_a * 255.0

    ch_arr = np.asarray(ribbon_rgba.convert("RGBA"), dtype=np.float32)
    th_c, tw_c = ch_arr.shape[:2]
    w_ss = ribbon_width * ss
    tile_len = max(8.0, w_ss * (tw_c / float(max(1, th_c))))

    u = (s_exact % tile_len) / tile_len * (tw_c - 1)
    v = (signed_d / w_ss + 0.5) * (th_c - 1)
    in_band = (v >= 0.0) & (v <= th_c - 1.0)

    u0 = np.clip(np.floor(u).astype(np.int32), 0, max(0, tw_c - 2))
    v0 = np.clip(np.floor(v).astype(np.int32), 0, max(0, th_c - 2))
    du = (u - u0)[:, :, None]
    dv = (v - v0)[:, :, None]
    sampled = (
        ch_arr[v0, u0] * (1.0 - du) * (1.0 - dv)
        + ch_arr[v0, np.minimum(u0 + 1, tw_c - 1)] * du * (1.0 - dv)
        + ch_arr[np.minimum(v0 + 1, th_c - 1), u0] * (1.0 - du) * dv
        + ch_arr[np.minimum(v0 + 1, th_c - 1), np.minimum(u0 + 1, tw_c - 1)] * du * dv
    )
    sampled[~in_band] = 0.0

    lum = (0.299 * sampled[:, :, 0] + 0.587 * sampled[:, :, 1] + 0.114 * sampled[:, :, 2]) / 255.0
    spec = np.clip((lum - 0.18) * 1.45, 0.0, 1.0)[:, :, None]
    edge_side = np.clip((np.abs(signed_d) / max(1e-6, w_ss * 0.5)) ** 1.6, 0.0, 1.0)[:, :, None]
    sampled[:, :, :3] = np.clip(
        sampled[:, :, :3] * 1.18 + rim_rgb * (0.34 * spec * (0.45 + 0.55 * edge_side)),
        0.0,
        255.0,
    )

    chain_im = Image.fromarray(np.clip(sampled, 0, 255).astype(np.uint8), "RGBA")
    sh_alpha = chain_im.getchannel("A").point(lambda val: int(val * 0.85))
    sh_im = Image.new("RGBA", chain_im.size, (3, 4, 10, 255))
    sh_im.putalpha(sh_alpha)
    sh_im = sh_im.filter(ImageFilter.GaussianBlur(radius=6.0))

    base_patch = Image.fromarray(np.clip(patch, 0, 255).astype(np.uint8), "RGBA")
    base_patch.alpha_composite(sh_im, (4, 6))
    base_patch.alpha_composite(chain_im, (0, 0))

    full_2x = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    full_2x.paste(base_patch, (x_min, y_min))
    return full_2x.resize((w, h), Image.Resampling.LANCZOS)


def _render_soft_embers(
    curves: list[tuple[list[tuple[float, float]], float]],
    *,
    warm_rgb: tuple[int, int, int] = (255, 118, 28),
    cool_rgb: tuple[int, int, int] = (56, 189, 248),
    seed: int = 37299,
    w: int = CANVAS_W,
    h: int = CANVAS_H,
) -> Any:
    """Paint 2x-supersampled soft radial glowing embers (ZERO flat square-capped line dashes!) for Screen blend."""
    from PIL import Image, ImageDraw, ImageFilter

    ss = 2
    glow = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    mid = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    core = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    md = ImageDraw.Draw(mid, "RGBA")
    cd = ImageDraw.Draw(core, "RGBA")
    rng = random.Random(seed)

    def _paint_ember(x: float, y: float, r: float, warm: bool) -> None:
        xs, ys, rs = x * ss, y * ss, r * ss
        if warm:
            c_outer = (warm_rgb[0], max(40, warm_rgb[1] - 26), max(10, warm_rgb[2] - 12), rng.randint(115, 175))
            c_mid = (min(255, warm_rgb[0] + 10), min(255, warm_rgb[1] + 50), min(255, warm_rgb[2] + 18), rng.randint(170, 230))
            c_hot = (255, 244, 198, rng.randint(215, 255))
        else:
            c_outer = (cool_rgb[0], cool_rgb[1], cool_rgb[2], rng.randint(95, 145))
            c_mid = (min(255, cool_rgb[0] + 68), min(255, cool_rgb[1] + 35), 255, rng.randint(155, 210))
            c_hot = (232, 250, 255, rng.randint(205, 245))
        gd.ellipse((xs - rs * 4.2, ys - rs * 4.2, xs + rs * 4.2, ys + rs * 4.2), fill=c_outer)
        md.ellipse((xs - rs * 1.65, ys - rs * 2.05, xs + rs * 1.65, ys + rs * 1.65), fill=c_mid)
        cd.ellipse((xs - rs * 0.72, ys - rs * 0.85, xs + rs * 0.72, ys + rs * 0.72), fill=c_hot)

    for curve, warm_bias in curves:
        if len(curve) < 20:
            continue
        start_i = int(len(curve) * 0.28)
        for _ in range(18):
            bx, by = curve[rng.randint(start_i, len(curve) - 12)]
            x = bx + rng.gauss(0.0, 18.0)
            y = by + rng.gauss(0.0, 12.0)
            if y < 185:
                continue
            _paint_ember(x, y, rng.uniform(1.3, 3.1), warm=(rng.random() < warm_bias))

    for _ in range(14):
        _paint_ember(rng.uniform(90, w - 90), rng.uniform(478, h - 16), rng.uniform(1.2, 2.8), warm=True)

    glow = glow.filter(ImageFilter.GaussianBlur(radius=9.0))
    mid = mid.filter(ImageFilter.GaussianBlur(radius=2.6))
    core = core.filter(ImageFilter.GaussianBlur(radius=0.8))
    glow.alpha_composite(mid)
    glow.alpha_composite(core)
    return glow.resize((w, h), Image.Resampling.LANCZOS)


def _prepare_anchor_chains(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H
    kit = _resolve_frame_kit(spec, base_dir)

    ribbon_im = None
    if slots.get("chain_iron") or slots.get("ribbon"):
        rslot = slots.get("chain_iron") or slots.get("ribbon")
        ribbon_im = Image.open(_resolve_path(_slot_cfg(rslot)["path"], base_dir)).convert("RGBA")
    if ribbon_im is None:
        ribbon_im = _load_kit_image(kit, "chain_iron", fallback_key="beam_iron")

    curve_L = _cubic_bezier_points((354, -8), (308, 178), (328, 405), (414, h + 8), n=720)
    curve_R = _cubic_bezier_points((816, -8), (856, 178), (836, 405), (762, h + 8), n=720)

    poly_left = [(0.0, 0.0)] + curve_L[::6] + [(0.0, float(h))]
    poly_right = curve_R[::6] + [(float(w), float(h)), (float(w), 0.0)]
    poly_center = curve_L[::6] + list(reversed(curve_R[::6]))

    # Left full-height titan
    l_cfg = _slot_cfg(slots["left"])
    l_w = int(l_cfg.get("fit_width", 430))
    l_x = int(l_cfg.get("offset_x", opts.get("left_offset_x", -38)))
    l_fit = _fit_cover(_load_slot_image(slots["left"], base_dir), l_w, h, float(l_cfg.get("ax", 0.50)), float(l_cfg.get("ay", 0.14)))
    left_full = Image.new("RGBA", (w, h), (10, 14, 34, 255))
    left_full.paste(l_fit, (l_x, 0))
    left_full.putalpha(_poly_mask(poly_left, feather=0.8))
    p_left = work_dir / "tpl_chains_left.png"
    left_full.save(p_left)

    # Right full-height titan
    r_cfg = _slot_cfg(slots["right"])
    r_w = int(r_cfg.get("fit_width", 448))
    r_x = int(r_cfg.get("offset_x", opts.get("right_offset_x", 792)))
    r_fit = _fit_cover(_load_slot_image(slots["right"], base_dir), r_w, h, float(r_cfg.get("ax", 0.50)), float(r_cfg.get("ay", 0.35)))
    right_full = Image.new("RGBA", (w, h), (22, 12, 10, 255))
    right_full.paste(r_fit, (r_x, 0))
    right_full.putalpha(_poly_mask(poly_right, feather=0.8))
    p_right = work_dir / "tpl_chains_right.png"
    right_full.save(p_right)

    # Center heroic titan
    c_cfg = _slot_cfg(slots["center"])
    c_w = int(c_cfg.get("fit_width", 578))
    c_fit = _fit_cover(_load_slot_image(slots["center"], base_dir), c_w, h, float(c_cfg.get("ax", 0.50)), float(c_cfg.get("ay", 0.0)))
    center_full = Image.new("RGBA", (w, h), (14, 16, 38, 255))
    center_full.paste(c_fit, (w // 2 - c_fit.width // 2, 0))
    center_full.putalpha(_poly_mask(poly_center, feather=0.8))
    p_center = work_dir / "tpl_chains_center.png"
    center_full.save(p_center)

    # Sweeping curved Blizzard anchor chains / ribbons
    left_rim = _parse_hex(opts.get("left_rim_color", "#38bdf8"))
    center_rim = _parse_hex(opts.get("center_rim_color", "#fb923c"))
    right_rim = _parse_hex(opts.get("right_rim_color", "#ffa538"))
    r_thick = float(opts.get("ribbon_width", 31.0))
    t_thick = float(opts.get("trench_width", 24.0))

    ch_L = _render_curved_ribbon(curve_L, ribbon_im, ribbon_width=r_thick, left_rim_rgb=left_rim, right_rim_rgb=center_rim, trench_width=t_thick)
    ch_R = _render_curved_ribbon(curve_R, ribbon_im, ribbon_width=r_thick, left_rim_rgb=center_rim, right_rim_rgb=right_rim, trench_width=t_thick)
    chains_full = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    chains_full.alpha_composite(ch_L)
    chains_full.alpha_composite(ch_R)
    p_chains = work_dir / "tpl_chains_ribbons.png"
    chains_full.save(p_chains)

    steps = _chrome_steps(spec)
    steps.extend([
        {"cmd": "layer.select", "params": {"layer": 283}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_left), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Chains_Left"}},
        {"cmd": "layer.moveTo", "params": {"target": 283, "position": "below"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Chains_Left"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_right), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Chains_Right"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Chains_Right"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_center), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Chains_Center"}},
        {"cmd": "layer.layerStyle.dropShadow", "params": {"color": "#050712", "opacity": 86, "blend": "multiply", "angle": 90, "distance": 0, "spread": 12, "size": 28}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Chains_Center"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_chains), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Chains_Ribbons"}},
    ])

    if opts.get("sparks", True):
        sparks_im = _render_soft_embers(
            [(curve_L, 0.55), (curve_R, 0.95)],
            warm_rgb=center_rim,
            cool_rgb=left_rim,
            seed=int(opts.get("sparks_seed", 37299)),
        )
        p_sparks = work_dir / "tpl_chains_sparks.png"
        sparks_im.save(p_sparks)
        steps.extend([
            {"cmd": "layer.select", "params": {"name": "Tpl_Chains_Ribbons"}},
            {"cmd": "file.placeEmbedded", "params": {"path": str(p_sparks), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
            {"cmd": "layer.setProps", "params": {"name": "Tpl_Chains_Sparks", "blend": "Screen", "opacity": float(opts.get("sparks_opacity", 0.80))}},
        ])
    return steps


BUILDERS = {
    "torn-parchment": _prepare_torn_parchment,
    "winged-v": _prepare_winged_v,
    "shattered-breach": _prepare_shattered_breach,
    "quad-portal": _prepare_quad_portal,
    "diagonal-clash": _prepare_diagonal_clash,
    "triptych-banners": _prepare_triptych_banners,
    "arcane-astrolabe": _prepare_arcane_astrolabe,
    "tavern-wanted": _prepare_tavern_wanted,
    "prism-shards": _prepare_prism_shards,
    "cutout-diorama": _prepare_cutout_diorama,
    "speech-hero": _prepare_speech_hero,
    "anchor-chains": _prepare_anchor_chains,
}


def prepare_template_recipe(
    spec: dict[str, Any],
    *,
    base_dir: Path,
    work_dir: Path,
    upscale: str | None = None,
    upscale_cache_dir: Path | None = None,
    upscale_model: str = "auto",
    upscale_min_side: int = 920,
) -> dict[str, Any]:
    """Generate all intermediate 1176x597 layer assets and return a validated PhotoCraft recipe."""
    tpl = spec.get("template_type")
    if tpl not in BUILDERS:
        raise ValueError(f"Unknown template_type {tpl!r}; expected one of {sorted(BUILDERS)}")
    work_dir.mkdir(parents=True, exist_ok=True)
    opts = spec.get("options") or {}
    mode = upscale if upscale is not None else str(opts.get("upscale", "off"))
    prev_ctx = dict(_UPSCALE_CTX)
    _UPSCALE_CTX.update(
        {
            "mode": mode,
            "min_side": int(opts.get("upscale_min_side", upscale_min_side)),
            "model": str(opts.get("upscale_model", upscale_model)),
            "scale": int(opts.get("upscale_scale", 4)),
            "cache_dir": upscale_cache_dir or (work_dir.parent / "_upscaled_cache"),
            "cli": photocraft_bridge.find_realesrgan_cli() if mode != "off" else None,
        }
    )
    try:
        steps = BUILDERS[tpl](spec, base_dir, work_dir)
    finally:
        _UPSCALE_CTX.clear()
        _UPSCALE_CTX.update(prev_ctx)
    recipe: dict[str, Any] = {
        "template": cover_qc.expand_psd_path(str(spec.get("master_psd") or DEFAULT_MASTER_PSD)),
        "template_type": tpl,
        "genre": spec.get("genre", "battlegrounds"),
        "title": spec.get("title", tpl),
        "canvas": [CANVAS_W, CANVAS_H],
        "steps": steps,
    }
    errors = photocraft_bridge.validate_recipe(recipe)
    if errors:
        raise ValueError(f"Generated recipe failed validation: {errors}")
    return recipe


# ==============================================================================
# PREFLIGHT: fast spec lint before the slow PhotoCraft build
# ==============================================================================
KNOWN_GENRES = ("general", "deck_guide", "battlegrounds", "meta_report", "deck_collection", "patch_balance", "brawl")
KNOWN_CHROME_KEYS = frozenset(
    {"mode", "class", "hero_class", "vip", "wild", "hide", "show", "dk_rune", "class_layer", "flag_layer", "shadow_opacity"}
)
# Options consumed outside the per-template builders (upscale context, frame kit resolver).
GLOBAL_OPTION_KEYS = frozenset({"upscale", "upscale_min_side", "upscale_model", "upscale_scale", "use_frame_kit", "frame_kit"})
ZERO_VEIL_SHADOW_MAX = 0.08
_OPT_READ_RE = re.compile(r'opts\.get\(\s*"([a-z0-9_]+)"|opts\[\s*"([a-z0-9_]+)"\s*\]')


def _builder_source(tid: str) -> str:
    import inspect

    try:
        return inspect.getsource(BUILDERS[tid])
    except (OSError, TypeError):
        return ""


def _allowed_option_keys(tid: str) -> set[str]:
    return {a or b for a, b in _OPT_READ_RE.findall(_builder_source(tid))} | set(GLOBAL_OPTION_KEYS)


def _allowed_slot_keys(tid: str) -> tuple[set[str], set[str]]:
    """Return (required, allowed) slot keys from TEMPLATE_CATALOG, the single source of truth for slots."""
    catalog = TEMPLATE_CATALOG[tid]["slots"]
    required = {s.split()[0] for s in catalog if "(opt)" not in s}
    return required, {s.split()[0] for s in catalog}


def _issue(severity: str, code: str, message: str) -> dict[str, str]:
    return {"severity": severity, "code": code, "message": message}


def preflight_spec(spec: dict[str, Any], base_dir: Path) -> list[dict[str, str]]:
    """Catch spec mistakes that the build would crash on, silently ignore, or only flag after PhotoCraft."""
    issues: list[dict[str, str]] = []
    tid = spec.get("template_type")
    if tid not in BUILDERS:
        return [_issue("fail", "unknown_template_type", f"template_type={tid!r}; expected one of {sorted(BUILDERS)}")]

    genre = spec.get("genre", "battlegrounds")
    if genre not in KNOWN_GENRES:
        issues.append(_issue("warn", "unknown_genre", f"genre={genre!r}; cover_qc expects one of {list(KNOWN_GENRES)}"))

    # Slots: required present, no typos, real files instead of starter placeholders
    slots = spec.get("slots") or {}
    required, allowed = _allowed_slot_keys(tid)
    for key in sorted(required - {k for k, v in slots.items() if v}):
        issues.append(_issue("fail", "missing_required_slot", f"Slot {key!r} is required by {tid}"))
    for key, raw in slots.items():
        if key not in allowed and not key.startswith(KIT_OVERRIDE_PREFIXES):
            issues.append(_issue("warn", "unknown_slot_key", f"Slot {key!r} is not read by {tid} and will be ignored"))
        if not raw:
            continue
        try:
            cfg = _slot_cfg(raw)
        except ValueError as exc:
            issues.append(_issue("fail", "invalid_slot", str(exc)))
            continue
        p_str = str(cfg.get("path") or "")
        if not p_str:
            issues.append(_issue("fail", "missing_slot_path", f"Slot {key!r} has no path"))
        elif "PATH_TO_" in p_str:
            issues.append(_issue("fail", "placeholder_path", f"Slot {key!r} still has starter placeholder {p_str!r}"))
        elif Path(p_str).name.startswith("OPTIONAL_"):
            issues.append(_issue("fail", "placeholder_path", f"Optional slot {key!r} still has placeholder {p_str!r}; fill it or delete the slot"))
        elif not _resolve_path(p_str, base_dir).is_file():
            issues.append(_issue("fail", "missing_source_file", f"Slot {key!r} file not found: {p_str}"))

    # Options: typos are silently ignored by builders (e.g. bokeh_count instead of motes)
    opts = spec.get("options") or {}
    unknown_opts = sorted(set(opts) - _allowed_option_keys(tid))
    if unknown_opts:
        issues.append(_issue("fail", "unknown_option_key", f"Options not read by {tid} (typo or stale name): {unknown_opts}"))

    # Chrome: predict the header that PhotoCraft will show
    chrome = spec.get("chrome") or {}
    unknown_chrome = sorted(set(chrome) - KNOWN_CHROME_KEYS)
    if unknown_chrome:
        issues.append(_issue("fail", "unknown_chrome_key", f"Chrome keys not supported: {unknown_chrome}"))
    if "mode" in chrome and chrome["mode"] not in CHROME_PRESETS:
        issues.append(
            _issue("fail", "unknown_chrome_mode", f"chrome.mode={chrome['mode']!r} silently falls back to battlegrounds; use {sorted(CHROME_PRESETS)}")
        )
    try:
        steps = _chrome_steps(spec)
    except ValueError as exc:
        issues.append(_issue("fail", "unknown_chrome_class", str(exc)))
        steps = []
    if steps:
        visible = set(steps[1]["params"]["layers"])
        shadow = float(steps[2]["params"]["opacity"])
        if not visible & {389, 391}:
            issues.append(_issue("fail", "predicted_missing_brand_header", "Neither [389] MANACOST nor [391] VIP will be visible"))
        if genre == "battlegrounds" and 354 not in visible:
            issues.append(_issue("fail", "predicted_missing_bg_crown", "Battlegrounds cover will miss the [354] bg crown; use chrome.mode battlegrounds/vip-battlegrounds"))
        if genre == "deck_guide" and 354 in visible:
            issues.append(_issue("fail", "predicted_bg_crown_on_ladder", "deck_guide cover will show the [354] BG crown; set chrome.class to the deck class"))
        if shadow > ZERO_VEIL_SHADOW_MAX + 1e-6:
            issues.append(_issue("warn", "zero_veil_shadow", f"[283] shadow opacity {shadow} > {ZERO_VEIL_SHADOW_MAX} (Zero-Veil law)"))

    master = cover_qc.expand_psd_path(str(spec.get("master_psd") or DEFAULT_MASTER_PSD))
    if not Path(master).is_file():
        issues.append(_issue("warn", "master_psd_missing", f"master_psd not found: {master}; pass --master-psd to build"))
    return issues


def run_preflight(spec_path: Path) -> dict[str, Any]:
    spec = json.loads(spec_path.read_text(encoding="utf-8-sig"))
    issues = preflight_spec(spec, spec_path.parent)
    source_audit = None
    if not any(i["code"] == "unknown_template_type" for i in issues):
        # sources audit: resolution, watermarks, stale keyart, gamma tamper
        source_audit, src_issues = cover_qc.inspect_spec_sources(spec_path)
        issues.extend(src_issues)
    fails = sum(1 for i in issues if i["severity"] == "fail")
    warns = sum(1 for i in issues if i["severity"] == "warn")
    return {
        "ok": fails == 0,
        "spec": str(spec_path),
        "template_type": spec.get("template_type"),
        "fail_count": fails,
        "warn_count": warns,
        "issues": issues,
        "source_audit": source_audit,
    }


def cmd_check(args: argparse.Namespace) -> int:
    report = run_preflight(Path(args.spec).resolve())
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["ok"] or (args.strict and report["warn_count"]):
        return 1
    return 0


# ==============================================================================
# SOURCES LOCK: reproducible example bank (sha256 + restore hints, binaries stay out of Git)
# ==============================================================================
_CARD_ID_RE = re.compile(r"(BG\d{2}_(?:[A-Z]{2,4}_)?\d{3}[a-z]?|BGS_\d{3}[a-z]?|[A-Z]{2,5}\d?_\d{3}[a-z]?)")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _restore_hint(raw_path: str) -> str:
    stem = Path(raw_path).stem
    ids = _CARD_ID_RE.findall(stem)
    if ids:
        return f"python psd/scripts/asset_finder.py fetch-art {ids[-1]} --trim-letterbox --out-dir <dir>  # then save as {Path(raw_path).name}"
    return f'python psd/scripts/hs_client_assets.py search --query "{stem}"  # then extract --match "{stem}" and save as {Path(raw_path).name}'


def _spec_source_paths(spec: dict[str, Any]) -> list[tuple[str, str]]:
    """(label, raw path) for every slot file a spec reads."""
    out: list[tuple[str, str]] = []
    for key, raw in (spec.get("slots") or {}).items():
        if raw:
            p = _slot_cfg(raw).get("path")
            if p:
                out.append((f"slots.{key}", str(p)))
    return out


def build_sources_lock(spec_paths: list[Path]) -> dict[str, Any]:
    files: dict[str, dict[str, Any]] = {}
    for sp in spec_paths:
        spec = json.loads(sp.read_text(encoding="utf-8-sig"))
        for label, raw in _spec_source_paths(spec):
            entry = files.setdefault(raw, {"used_by": [], "restore": _restore_hint(raw)})
            entry["used_by"].append(f"{sp.name}:{label}")
            p = _resolve_path(raw, sp.parent)
            if p.is_file():
                entry["sha256"] = _sha256(p)
                entry["bytes"] = p.stat().st_size
    return {"version": 1, "files": dict(sorted(files.items()))}


def verify_sources_lock(lock: dict[str, Any], base_dir: Path) -> list[dict[str, str]]:
    problems: list[dict[str, str]] = []
    for raw, entry in lock.get("files", {}).items():
        p = _resolve_path(raw, base_dir)
        if not p.is_file():
            problems.append({"status": "missing", "path": raw, "restore": entry.get("restore", "")})
        elif entry.get("sha256") and _sha256(p) != entry["sha256"]:
            problems.append({"status": "changed", "path": raw, "restore": entry.get("restore", "")})
    return problems


def cmd_sources(args: argparse.Namespace) -> int:
    lock_path = Path(args.lock).resolve()
    if args.write:
        lock = build_sources_lock([Path(s).resolve() for s in args.specs])
        missing = [raw for raw, e in lock["files"].items() if "sha256" not in e]
        if missing:
            print(json.dumps({"ok": False, "error": "cannot lock missing files", "missing": missing}, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1
        lock_path.write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"ok": True, "lock": str(lock_path), "files": len(lock["files"])}, ensure_ascii=False, indent=2))
        return 0
    lock = json.loads(lock_path.read_text(encoding="utf-8-sig"))
    problems = verify_sources_lock(lock, lock_path.parent)
    print(json.dumps({"ok": not problems, "files": len(lock.get("files", {})), "problems": problems}, ensure_ascii=False, indent=2))
    return 0 if not problems else 1


# ==============================================================================
# VISUAL REGRESSION: rebuild saved specs and diff against approved reference renders
# ==============================================================================
def compare_renders(new_path: Path, ref_path: Path, *, diff_out: Path | None = None, pixel_threshold: int = 24) -> dict[str, Any]:
    """Mean abs difference (0-255), share of changed pixels and the worst 12x6 tile; optional amplified heatmap."""
    from PIL import Image, ImageChops

    a = Image.open(new_path).convert("RGB")
    b = Image.open(ref_path).convert("RGB")
    if a.size != b.size:
        return {"size_mismatch": [list(a.size), list(b.size)], "mean_abs": 255.0, "changed_ratio": 1.0, "worst_tile": 255.0}
    diff = ImageChops.difference(a, b).convert("L")
    hist = diff.histogram()
    total = a.width * a.height
    mean_abs = sum(i * n for i, n in enumerate(hist)) / total
    changed = sum(hist[pixel_threshold + 1 :]) / total
    worst_tile = diff.resize((12, 6), Image.Resampling.BOX).getextrema()[1]
    if diff_out is not None:
        heat = diff.point(lambda v: min(255, v * 6))
        Image.merge("RGB", (heat, Image.new("L", a.size, 0), Image.new("L", a.size, 0))).save(diff_out, quality=88)
    return {"mean_abs": round(mean_abs, 3), "changed_ratio": round(changed, 5), "worst_tile": float(worst_tile)}


def _example_stem(spec_path: Path) -> str:
    return spec_path.stem.removesuffix(".filled")


def cmd_regress(args: argparse.Namespace) -> int:
    refs = Path(cover_qc.expand_psd_path(args.refs)).resolve()
    out_root = Path(args.out_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    results = []
    for raw in args.specs:
        sp = Path(raw).resolve()
        stem = _example_stem(sp)
        ref = refs / f"{stem}.jpg"
        row: dict[str, Any] = {"spec": sp.name, "ref": str(ref)}
        if not ref.is_file() and not args.accept:
            row.update(status="no_reference")
            results.append(row)
            continue
        out_dir = out_root / stem
        build_argv = [sys.executable, str(Path(__file__).resolve()), "build", str(sp), "--out-dir", str(out_dir), "--slug", stem, "--no-psd", "--no-qc"]
        if args.upscale_cache:
            build_argv += ["--upscale-cache", cover_qc.expand_psd_path(args.upscale_cache)]
        # separate process: keeps this JSON report clean and isolates one broken template from the rest
        proc = subprocess.run(build_argv, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        if proc.returncode != 0:
            row.update(status="build_failed", error=(proc.stderr or proc.stdout).strip()[-600:])
            results.append(row)
            continue
        fresh = out_dir / f"{stem}.jpg"
        if args.accept:  # only after eyeballing the fresh render: it becomes the new approved baseline
            refs.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fresh, ref)
            row.update(status="accepted")
            results.append(row)
            continue
        metrics = compare_renders(fresh, ref, diff_out=out_dir / f"{stem}_diff.jpg")
        drift = metrics["mean_abs"] > args.max_mean or metrics["changed_ratio"] > args.max_changed or metrics["worst_tile"] > args.max_tile
        row.update(metrics, status="drift" if drift else "same", fresh=str(fresh), diff=str(out_dir / f"{stem}_diff.jpg"))
        results.append(row)
    ok = all(r["status"] in ("same", "accepted") for r in results)
    print(json.dumps({"ok": ok, "results": results}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def cmd_list(_args: argparse.Namespace) -> int:
    tdir = find_templates_dir()
    rows = []
    for tid, info in TEMPLATE_CATALOG.items():
        tpath = tdir / info["file"]
        rows.append({**info, "path": str(tpath), "exists": tpath.is_file()})
    print(json.dumps({"templates_dir": str(tdir), "count": len(rows), "templates": rows}, ensure_ascii=False, indent=2))
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    tid = args.template
    if tid not in TEMPLATE_CATALOG:
        print(f"error: unknown template {tid!r}; choose from {', '.join(TEMPLATE_CATALOG)}", file=sys.stderr)
        return 2
    src = find_templates_dir() / TEMPLATE_CATALOG[tid]["file"]
    if not src.is_file():
        print(f"error: template file not found: {src}", file=sys.stderr)
        return 2
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    print(json.dumps({"ok": True, "template": tid, "output": str(out)}, ensure_ascii=False, indent=2))
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8-sig"))
    if args.master_psd:
        spec["master_psd"] = args.master_psd
    if not args.skip_check:
        pre = [i for i in preflight_spec(spec, spec_path.parent) if i["severity"] == "fail"]
        if pre:
            print(json.dumps({"ok": False, "stage": "preflight", "issues": pre}, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = out_dir / "_layers"
    cache_dir = Path(args.upscale_cache).resolve() if args.upscale_cache else (out_dir / "_upscaled_cache")
    recipe = prepare_template_recipe(
        spec,
        base_dir=spec_path.parent,
        work_dir=work_dir,
        upscale=args.upscale,
        upscale_cache_dir=cache_dir,
        upscale_model=args.upscale_model,
    )
    recipe_path = out_dir / "recipe.json"
    recipe_path.write_text(json.dumps(recipe, ensure_ascii=False, indent=2), encoding="utf-8")

    slug = args.slug or spec.get("slug") or f"cover_{spec['template_type'].replace('-', '_')}"
    if args.dry_run:
        print(
            json.dumps(
                {
                    "ok": True,
                    "dry_run": True,
                    "template_type": spec["template_type"],
                    "recipe": str(recipe_path),
                    "layers_dir": str(work_dir),
                    "step_count": len(recipe["steps"]),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    cli = photocraft_bridge.find_photocraft_cli(args.cli)
    if cli is None:
        print("error: photocraft-cli not found", file=sys.stderr)
        return 2

    pcraft_out = out_dir / f"{slug}.pcraft"
    png_out = out_dir / f"{slug}.png"
    jpg_out = out_dir / f"{slug}.jpg"
    psd_out = out_dir / f"{slug}.psd"

    argv = [
        sys.executable,
        str(SCRIPT_DIR / "photocraft_bridge.py"),
        "--cli",
        str(cli),
        "compose",
        str(recipe_path),
        "--out-pcraft",
        str(pcraft_out),
        "--out-png",
        str(png_out),
        "--out-jpg",
        str(jpg_out),
        "--quality",
        str(args.quality),
    ]
    if not args.no_psd:
        argv.extend(["--out-psd", str(psd_out)])
    subprocess.run(argv, check=True)

    qc_sheet = out_dir / "cover_qc_preview.jpg"
    if not args.no_qc:
        subprocess.run(
            [
                sys.executable,
                str(SCRIPT_DIR / "cover_qc.py"),
                str(jpg_out),
                "--genre",
                str(spec.get("genre", "battlegrounds")),
                "--pcraft",
                str(pcraft_out),
                "--spec",
                str(spec_path),
                "--contact-preview",
                str(qc_sheet),
            ],
            check=True,
        )

    print(
        json.dumps(
            {
                "ok": True,
                "template_type": spec["template_type"],
                "jpg": str(jpg_out),
                "png": str(png_out),
                "pcraft": str(pcraft_out),
                "psd": str(psd_out) if not args.no_psd else None,
                "qc_preview": str(qc_sheet) if not args.no_qc else None,
                "recipe": str(recipe_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="PSDTeam 1-command reusable cover template builder")
    p.add_argument("--cli", help="Optional path to photocraft-cli")
    sub = p.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List all 12 saved cover templates and their slots")
    p_list.set_defaults(func=cmd_list)

    p_init = sub.add_parser("init", help="Copy a starter template JSON spec to fill with your images")
    p_init.add_argument("template", choices=sorted(TEMPLATE_CATALOG))
    p_init.add_argument("--out", required=True, help="Output JSON spec path")
    p_init.set_defaults(func=cmd_init)

    p_build = sub.add_parser("build", help="Prepare layers, run PhotoCraft on Black_Empire_shablon.psd, export & QC")
    p_build.add_argument("spec", help="Filled template JSON spec path")
    p_build.add_argument("--out-dir", required=True, help="Output directory for cover exports")
    p_build.add_argument("--slug", help="Output filename stem (default: from spec or template_type)")
    p_build.add_argument("--master-psd", help="Override Black_Empire_shablon.psd path")
    p_build.add_argument("--quality", type=int, default=95)
    p_build.add_argument("--upscale", choices=("auto", "always", "off"), default="auto", help="GPU AI upscale low-res card art via NCNN GPU upscaler (default: auto)")
    p_build.add_argument("--upscale-model", default="auto", help="NCNN model name (default: auto -> prefers 4x_NMKD-Superscale-SP_178000_G)")
    p_build.add_argument("--upscale-cache", help="Shared cache folder for AI-upscaled artworks")
    p_build.add_argument("--no-psd", action="store_true", help="Skip large .psd export (keeps .pcraft, .png, .jpg)")
    p_build.add_argument("--no-qc", action="store_true", help="Skip cover_qc.py step")
    p_build.add_argument("--dry-run", action="store_true", help="Prepare layers & validate recipe without running PhotoCraft")
    p_build.add_argument("--skip-check", action="store_true", help="Skip the preflight spec lint (not recommended)")
    p_build.set_defaults(func=cmd_build)

    p_check = sub.add_parser("check", help="Fast preflight lint of a filled spec (slots, files, option typos, predicted header, source art) without PhotoCraft")
    p_check.add_argument("spec", help="Filled template JSON spec path")
    p_check.add_argument("--strict", action="store_true", help="Exit 1 on warnings too")
    p_check.set_defaults(func=cmd_check)

    p_src = sub.add_parser("sources", help="Write or verify a sha256 lock of all source art used by saved specs (with restore hints)")
    p_src.add_argument("specs", nargs="*", help="Spec files to lock (with --write)")
    p_src.add_argument("--lock", required=True, help="Lock JSON path")
    p_src.add_argument("--write", action="store_true", help="Create/refresh the lock from the given specs")
    p_src.set_defaults(func=cmd_sources)

    p_reg = sub.add_parser("regress", help="Rebuild saved specs and diff against approved reference renders")
    p_reg.add_argument("specs", nargs="+", help="Spec files; reference is <refs>/<spec stem without .filled>.jpg")
    p_reg.add_argument("--refs", default="${PSD_COVER_BANK}/baselines", help="Folder with approved baseline JPGs")
    p_reg.add_argument("--out-dir", required=True, help="Where to write fresh renders and red diff heatmaps")
    p_reg.add_argument("--upscale-cache", default="${PSD_COVER_BANK}/_upscaled_cache", help="Shared AI-upscale cache")
    # Builds are pixel-deterministic on one machine; small tolerance only for Pillow/JPEG encoder updates.
    p_reg.add_argument("--max-mean", type=float, default=0.5, help="Max mean abs pixel difference (0-255)")
    p_reg.add_argument("--max-changed", type=float, default=0.002, help="Max share of pixels changed by >24 levels")
    p_reg.add_argument("--max-tile", type=float, default=3.0, help="Max mean difference inside the worst 1/72 tile")
    p_reg.add_argument("--accept", action="store_true", help="Copy fresh renders into --refs as the new baselines (review them first)")
    p_reg.set_defaults(func=cmd_regress)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
