#!/usr/bin/env python3
"""Reusable 1-command cover template assembler for Manacost PSDTeam.

Implements 9 distinct prime-Manacost Battlegrounds / Hearthstone cover templates:
  1. `torn-parchment`   — Ripped Hearthstone parchment + sepia gears + curved claw rips + unified moonlit/biome diorama
  2. `winged-v`         — Winged inverted-V chevron + storm/sky crown + 4 flanking synergy chambers
  3. `shattered-breach` — Jagged expanding stone breach + lower overflow wave + 4 flanking chambers
  4. `quad-portal`      — 4 diagonal rift shards converging into a bevelled circular centerpiece portal
  5. `diagonal-clash`   — High-voltage diagonal VS fracture + impact burst between two opposing archetypes
  6. `triptych-banners` — 3 vertical gold-bevelled heraldic battle banners hanging over a moody hall + embers
  7. `arcane-astrolabe` — Concentric bronze-gold clockwork astrolabe + real gears + flanking orbital medallions
  8. `tavern-wanted`    — Dark-oak tavern planks + 3 angled weathered parchment bounty posters with wax seals
  9. `prism-shards`     — 5 floating 3D faceted crystal prism shards with glass refraction bevels & splinters

Every template preserves the master PSD's untouched signature chrome ([389] MANACOST / [391] VIP,
[354] bg golden Battlegrounds crown or class emblem, [324] flag, [308]/[291] frame) and exports
clean `--metadata none` PNG/JPG plus editable `.pcraft` / `.psd` masters.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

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
}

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
        "slots": ["left", "right", "left_secondary (opt)", "right_secondary (opt)", "vfx_clash (opt)"],
    },
    "triptych-banners": {
        "id": "triptych-banners",
        "title": "Три боевых штандарта (геральдический триптих)",
        "file": "06_triptych_banners.template.json",
        "best_for": "Топ-3 стратегии патча, три лучших героя, Тир-1 меты, тройка ключевых карт",
        "slots": ["center", "left", "right", "bg (opt)"],
    },
    "arcane-astrolabe": {
        "id": "arcane-astrolabe",
        "title": "Часовая астролябия и орбитальные медальоны",
        "file": "07_arcane_astrolabe.template.json",
        "best_for": "Комбо-движки, Мехи на магнетизме, эффекты конца хода, Искажение времени, аномалии",
        "slots": ["center", "left", "right", "bg (opt)", "gear (opt)", "gear_inner (opt)"],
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
    path = Path(p)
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


def _load_slot_image(raw_slot: Any, base_dir: Path, *, default_contrast: float = 1.0, default_color: float = 1.0) -> Any:
    from PIL import Image, ImageEnhance, ImageOps

    cfg = _slot_cfg(raw_slot)
    path = _resolve_path(cfg["path"], base_dir)
    im = Image.open(path)
    if cfg.get("keep_alpha"):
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

    contrast = float(cfg.get("contrast", default_contrast))
    color = float(cfg.get("color", default_color))
    if im.mode == "RGB":
        if contrast != 1.0:
            im = ImageEnhance.Contrast(im).enhance(contrast)
        if color != 1.0:
            im = ImageEnhance.Color(im).enhance(color)
    return im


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


def _feather_edges(im: Any, *, left: int = 0, right: int = 0, top: int = 0, bottom: int = 0) -> Any:
    from PIL import Image

    rgba = im.convert("RGBA")
    w, h = rgba.size
    alpha = rgba.getchannel("A")
    a_bytes = bytearray(alpha.tobytes())

    for y in range(h):
        yf = 1.0
        if top > 0 and y < top:
            yf *= y / float(top)
        if bottom > 0 and y >= h - bottom:
            yf *= (h - 1 - y) / float(bottom)
        row_off = y * w
        for x in range(w):
            xf = yf
            if left > 0 and x < left:
                xf *= x / float(left)
            if right > 0 and x >= w - right:
                xf *= (w - 1 - x) / float(right)
            if xf < 0.999:
                a_bytes[row_off + x] = int(a_bytes[row_off + x] * max(0.0, xf))

    rgba.putalpha(Image.frombytes("L", (w, h), bytes(a_bytes)))
    return rgba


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


def _chrome_steps(spec: dict[str, Any]) -> list[dict[str, Any]]:
    chrome = spec.get("chrome") or {}
    mode = chrome.get("mode", "battlegrounds")
    preset = CHROME_PRESETS.get(mode, CHROME_PRESETS["battlegrounds"])
    hide = list(chrome.get("hide", preset["hide"]))
    show = list(chrome.get("show", preset["show"]))
    if chrome.get("wild"):
        if 307 in hide:
            hide.remove(307)
        if 307 not in show:
            show.append(307)
    if chrome.get("class_layer"):
        cid = int(chrome["class_layer"])
        if 386 in hide:
            hide.remove(386)
        for lid in (386, cid):
            if lid not in show:
                show.append(lid)
    if chrome.get("flag_layer"):
        fid = int(chrome["flag_layer"])
        if 324 in show and fid != 324:
            show.remove(324)
            hide.append(324)
        if fid not in show:
            show.append(fid)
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
    bl_layer.putalpha(_poly_mask([(0, 294), (420, 322), (455, h), (0, h)]))
    left_full.alpha_composite(bl_layer)
    left_full.alpha_composite(_supersampled_seam([(0, 294), (420, 322)], _parse_hex(opts.get("left_seam_color", "#60cdff"))))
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
    br_layer.putalpha(_poly_mask([(756, 322), (w, 294), (w, h), (720, h)]))
    right_full.alpha_composite(br_layer)
    right_full.alpha_composite(_supersampled_seam([(756, 322), (w, 294)], _parse_hex(opts.get("right_seam_color", "#86efac"))))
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

    # Glowing 2x supersampled V-slash borders + optional sliced VFX arcs
    sc_rgb = _parse_hex(opts.get("slash_color", "#20a5ff"))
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
    vfx = Image.new("RGBA", (w, h), (0, 0, 0, 0))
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
    left_full.alpha_composite(_supersampled_seam([(0, 330), (170, 310), (265, 318), (430, 296)], _parse_hex(opts.get("left_seam_color", "#60c3ff"))))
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
    right_full.alpha_composite(_supersampled_seam([(740, 296), (910, 318), (1010, 310), (w, 330)], _parse_hex(opts.get("right_seam_color", "#f452a5"))))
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

    # Glowing jagged stone breach borders + optional sliced fracture VFX
    glow_rgb = _parse_hex(opts.get("breach_glow_color", "#ff8a20"))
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
    vfx = Image.new("RGBA", (w, h), (0, 0, 0, 0))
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

    # Crisp 2x supersampled rift dividers
    rift_rgb = _parse_hex(opts.get("rift_color", "#c698ff"))
    rift = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rift)
    for (x1, y1), (x2, y2) in (((0, wing_y), (cx, cy)), ((w, wing_y), (cx, cy)), ((cx, 0), (cx, cy)), ((cx, h), (cx, cy))):
        rd.line([(x1 * 2, y1 * 2), (x2 * 2, y2 * 2)], fill=(5, 4, 12, 250), width=32)
        rd.line([(x1 * 2, y1 * 2), (x2 * 2, y2 * 2)], fill=(38, 28, 56, 255), width=16)
        rd.line([(x1 * 2, y1 * 2), (x2 * 2, y2 * 2)], fill=(*rift_rgb, 200), width=4)
    p_rift = work_dir / "tpl_quad_rift.png"
    rift.resize((w, h), Image.Resampling.LANCZOS).save(p_rift)

    # Circular centerpiece portal medallion with obsidian + energy rim bezel
    pcfg = _slot_cfg(slots["portal"])
    pim = _load_slot_image(slots["portal"], base_dir)
    if pcfg.get("portal_crop") and len(pcfg["portal_crop"]) == 3:
        pcx, pcy, prad = [int(v) for v in pcfg["portal_crop"]]
        pim = pim.crop((pcx - prad, pcy - prad, pcx + prad, pcy + prad))
    portal_sq = _fit_cover(pim, diam, diam, float(pcfg.get("ax", 0.50)), float(pcfg.get("ay", 0.50))).convert("RGBA")
    pmask = Image.new("L", (diam * 2, diam * 2), 0)
    ImageDraw.Draw(pmask).ellipse([6, 6, diam * 2 - 7, diam * 2 - 7], fill=255)
    portal_sq.putalpha(pmask.resize((diam, diam), Image.Resampling.LANCZOS))

    rim_rgb = _parse_hex(opts.get("portal_rim_color", "#6ef09b"))
    bezel = Image.new("RGBA", (diam * 2, diam * 2), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bezel)
    bd.ellipse([6, 6, diam * 2 - 7, diam * 2 - 7], outline=(10, 8, 22, 255), width=22)
    bd.ellipse([18, 18, diam * 2 - 19, diam * 2 - 19], outline=(84, 62, 122, 245), width=10)
    bd.ellipse([26, 26, diam * 2 - 27, diam * 2 - 27], outline=(*rim_rgb, 210), width=4)
    portal_sq.alpha_composite(bezel.resize((diam, diam), Image.Resampling.LANCZOS))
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

    steps.extend([
        {"cmd": "layer.select", "params": {"name": prev_ref}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_rift), "scale": 100, "fit": False, "smartObject": False, "center": [588, 298]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Quad_Rift"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Quad_Rift"}},
        {"cmd": "gradient.fill.create", "params": {
            "from": [cx, cy], "to": [cx + 238, cy], "style": "radial",
            "stops": [[0.0, opts.get("portal_glow_inner", "#4ade80")], [0.62, opts.get("portal_glow_outer", "#9333ea")], [1.0, "#000000"]],
            "transparency": [[0.0, 44], [0.68, 16], [1.0, 0]],
            "mode": "screen", "opacity": 48,
        }},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Quad_PortalGlow"}},
        {"cmd": "layer.select", "params": {"name": "Tpl_Quad_PortalGlow"}},
        {"cmd": "file.placeEmbedded", "params": {"path": str(p_portal), "scale": 100, "fit": False, "smartObject": False, "center": [cx, cy]}},
        {"cmd": "layer.setProps", "params": {"name": "Tpl_Quad_Portal"}},
        {"cmd": "layer.layerStyle.dropShadow", "params": {
            "color": "#04030c", "opacity": 88, "blend": "multiply", "angle": 90, "distance": 0, "spread": 14, "size": 34,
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
# TEMPLATE 6: TRIPTYCH-BANNERS (3 monumental gold-bevelled heraldic banners)
# ==============================================================================
def _prepare_triptych_banners(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageDraw, ImageFilter

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H

    # Moody heroic arena backdrop + volumetric golden rays pouring from behind [354] bg
    if "bg" in slots and slots["bg"]:
        bg_cfg = _slot_cfg(slots["bg"])
        bg = _fit_cover(_load_slot_image(bg_cfg, base_dir, default_contrast=1.12, default_color=0.92), w, h, ax=0.5, ay=0.45).convert("RGBA")
        bg = bg.filter(ImageFilter.GaussianBlur(float(opts.get("bg_blur", 2.8))))
        bg = Image.alpha_composite(bg, Image.new("RGBA", (w, h), (10, 7, 18, int(opts.get("bg_darken", 142)))))
    else:
        bg = Image.new("RGBA", (w, h), (14, 10, 22, 255))

    # Volumetric golden light shafts radiating from behind the top crown
    rays = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rays)
    ember_rgb = _parse_hex(opts.get("ember_color", "#fbbf24"))
    for spread_l, spread_r, a in ((-460, -180, 46), (-140, 140, 62), (180, 460, 46)):
        rd.polygon([(588, -20), (588 + spread_l, h + 20), (588 + spread_r, h + 20)], fill=(*ember_rgb, a))
    bg = Image.alpha_composite(bg, rays.filter(ImageFilter.GaussianBlur(42)))

    # Dynamic fanned 3D war-standard polygons (swept outward flanks + proud royal kite-shield center!)
    def render_standard(slot_key: str, poly: list[tuple[float, float]], accent_hex: str, *, is_center: bool = False) -> None:
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        x0, x1 = int(min(xs)), int(max(xs))
        y0, y1 = int(min(ys)), int(max(ys))
        cx_b = (x0 + x1) / 2.0
        bw, bh = x1 - x0, y1 - y0

        # Deep 3D cast drop shadow & colored battle aura behind each banner
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dx_sh = 0 if is_center else (10 if cx_b < 588 else -10)
        ImageDraw.Draw(sh).polygon([(px + dx_sh, py + 16) for px, py in poly], fill=(2, 1, 6, 230))
        bg.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18 if is_center else 13)))

        ac_rgb = _parse_hex(accent_hex)
        aura = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(aura).ellipse((x0 - 34, y1 - 220, x1 + 34, y1 + 48), fill=(*ac_rgb, 115 if is_center else 82))
        bg.alpha_composite(aura.filter(ImageFilter.GaussianBlur(34)))

        # Seamless full-height portrait fit — 100% original artist gamma & ZERO horizontal top-strip cut!
        scfg = _slot_cfg(slots[slot_key])
        sim = _load_slot_image(scfg, base_dir).convert("RGBA")
        fit_main = _fit_cover(
            sim,
            bw,
            bh,
            ax=float(scfg.get("ax", 0.50)),
            ay=float(scfg.get("ay", 0.14 if is_center else 0.18)),
        )
        banner_art = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        banner_art.paste(fit_main, (x0, y0))

        bg.paste(banner_art, (0, 0), _poly_mask(poly, feather=0.6))

        # Sculpted hammered antique-bronze & gold heraldic bevel border (2x supersampled)
        frm2 = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
        fd = ImageDraw.Draw(frm2)
        p2 = [(px * 2, py * 2) for px, py in poly]
        closed = p2 + [p2[0]]
        fd.line(closed, fill=(22, 14, 8, 255), width=26 if is_center else 20, joint="curve")
        fd.line(closed, fill=(196, 146, 62, 255), width=15 if is_center else 11, joint="curve")
        fd.line(closed, fill=(255, 232, 162, 245), width=5 if is_center else 4, joint="curve")
        # Glowing colored heraldic accent line along lower kite-shield V
        v_pts = [p2[-3], p2[-2], p2[-1]]
        fd.line(v_pts, fill=(*ac_rgb, 230), width=6)

        # Riveted bronze battle-standard finials on top corners of flanking banners
        if not is_center:
            for rx_end, ry_end in (p2[0], p2[1]):
                fd.ellipse((rx_end - 13, ry_end - 13, rx_end + 13, ry_end + 13), fill=(226, 178, 86, 255), outline=(38, 22, 10, 255), width=4)
        # Bevelled gemstone crest at each banner's lower spearpoint tip
        tip_x2, tip_y2 = p2[-2]
        fd.polygon(
            [(tip_x2, tip_y2 - 26), (tip_x2 + 18, tip_y2), (tip_x2, tip_y2 + 22), (tip_x2 - 18, tip_y2)],
            fill=(*ac_rgb, 255),
            outline=(255, 240, 185, 255),
        )
        bg.alpha_composite(frm2.resize((w, h), Image.Resampling.LANCZOS))

    # Swept dynamic fanned war-standards (Left & Right angled outward in perspective, Royal Center surging forward!)
    poly_left = [(36, 32), (378, 56), (354, 488), (186, 562), (24, 466)]
    poly_right = [(798, 56), (1140, 32), (1152, 466), (990, 562), (822, 488)]
    poly_center = [(392, 16), (784, 16), (808, 462), (588, 578), (368, 462)]

    render_standard("left", poly_left, opts.get("left_color", "#2dd4bf"), is_center=False)
    render_standard("right", poly_right, opts.get("right_color", "#c084fc"), is_center=False)
    render_standard("center", poly_center, opts.get("center_color", "#fbbf24"), is_center=True)

    # Delicate Screen-blended embers around the lower perimeter (ZERO milky haze fog over banner portraits!)
    rng = random.Random(int(opts.get("seed", 616)))
    sparks = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    spd = ImageDraw.Draw(sparks)
    for _ in range(30):
        sx = rng.uniform(34, w - 34)
        sy = rng.uniform(320, h - 22)
        sr = rng.uniform(1.2, 2.8)
        spd.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*ember_rgb, rng.randint(120, 215)))
    sparks = Image.alpha_composite(sparks.filter(ImageFilter.GaussianBlur(4.2)), sparks.filter(ImageFilter.GaussianBlur(1.2)))

    p_scene = work_dir / "06_triptych_banners_scene.png"
    bg.save(p_scene)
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
# TEMPLATE 7: ARCANE-ASTROLABE (bronze clockwork astrolabe + orbital medallions)
# ==============================================================================
def _prepare_arcane_astrolabe(spec: dict[str, Any], base_dir: Path, work_dir: Path) -> list[dict[str, Any]]:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

    slots = spec["slots"]
    opts = spec.get("options") or {}
    w, h = CANVAS_W, CANVAS_H

    cx, cy = 588, 344
    r_center = int(opts.get("center_radius", 184))
    sat_l = (204, 314, int(opts.get("side_radius", 128)))
    sat_r = (972, 314, int(opts.get("side_radius", 128)))

    energy_rgb = _parse_hex(opts.get("energy_color", "#38bdf8"))
    gold_rgb = _parse_hex(opts.get("gold_color", "#eab308"))
    left_glow = _parse_hex(opts.get("left_color", "#f59e0b"))
    right_glow = _parse_hex(opts.get("right_color", "#22d3ee"))

    # Rich celestial observatory / painted stone astrolabe floor backdrop (NO muddy tentacles!)
    if "bg" in slots and slots["bg"]:
        bg_cfg = _slot_cfg(slots["bg"])
        canvas = _fit_cover(_load_slot_image(bg_cfg, base_dir, default_contrast=1.18, default_color=1.08), w, h, ax=0.5, ay=0.5).convert("RGBA")
        # Deep indigo-sapphire celestial grading with warm radial astrolabe glow
        r_b, g_b, b_b, a_b = canvas.split()
        r_b = ImageEnhance.Brightness(r_b).enhance(0.42)
        g_b = ImageEnhance.Brightness(g_b).enhance(0.56)
        b_b = ImageEnhance.Brightness(b_b).enhance(0.86)
        canvas = Image.merge("RGBA", (r_b, g_b, b_b, a_b))
        canvas = canvas.filter(ImageFilter.GaussianBlur(float(opts.get("bg_blur", 1.2))))
    else:
        canvas = Image.new("RGBA", (w, h), (10, 18, 38, 255))

    # Warm bronze & arcane cyan celestial spotlight behind the central astrolabe + edge vignette
    spot = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd_sp = ImageDraw.Draw(spot)
    sd_sp.ellipse((cx - 380, cy - 380, cx + 380, cy + 380), fill=(*energy_rgb, 64))
    sd_sp.ellipse((cx - 240, cy - 240, cx + 240, cy + 240), fill=(*gold_rgb, 56))
    sd_sp.ellipse((sat_l[0] - 180, sat_l[1] - 180, sat_l[0] + 180, sat_l[1] + 180), fill=(*left_glow, 48))
    sd_sp.ellipse((sat_r[0] - 180, sat_r[1] - 180, sat_r[0] + 180, sat_r[1] + 180), fill=(*right_glow, 48))
    canvas = Image.alpha_composite(canvas, spot.filter(ImageFilter.GaussianBlur(58)))

    vig = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(vig).rectangle((0, 0, w, h), outline=(4, 7, 18, 215), width=48)
    canvas = Image.alpha_composite(canvas, vig.filter(ImageFilter.GaussianBlur(42)))

    # Optional real Blizzard bronze gears tucked behind the astrolabe (aspect-ratio preserved + warm gold + soft DOF!)
    gear_paths: list[Path] = []
    for gk in ("gear", "gear_inner"):
        if gk in slots and slots[gk]:
            gp = _resolve_path(_slot_cfg(slots[gk])["path"], base_dir)
            if gp.is_file():
                gear_paths.append(gp)
    if gear_paths:
        gears_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gear_specs = [
            (0, 396, 152, 208, 16, 0.56),
            (0, 780, 152, 208, -22, 0.56),
            (-1, 384, 486, 174, 34, 0.52),
            (-1, 792, 486, 174, -34, 0.52),
        ]
        for idx_g, gx, gy, gsz, gang, gop in gear_specs:
            gp = gear_paths[idx_g % len(gear_paths)]
            raw_g = Image.open(gp).convert("RGBA")
            # Strictly preserve aspect ratio (never squash!)
            scale_g = gsz / max(raw_g.width, raw_g.height)
            gim = raw_g.resize((max(1, int(raw_g.width * scale_g)), max(1, int(raw_g.height * scale_g))), Image.Resampling.LANCZOS)
            gim = gim.rotate(gang, resample=Image.Resampling.BICUBIC, expand=True)
            # Warm burnished gold-bronze tint (never muddy green!)
            r_c, g_c, b_c, a_c = gim.split()
            r_c = ImageEnhance.Brightness(r_c).enhance(1.18)
            g_c = ImageEnhance.Brightness(g_c).enhance(0.88)
            b_c = ImageEnhance.Brightness(b_c).enhance(0.46)
            a_c = a_c.point(lambda v: int(v * gop))
            gim = Image.merge("RGBA", (r_c, g_c, b_c, a_c))
            gears_layer.alpha_composite(gim, (int(gx - gim.width // 2), int(gy - gim.height // 2)))
        canvas.alpha_composite(gears_layer.filter(ImageFilter.GaussianBlur(1.4)))

    # TRUE CIRCULAR concentric astrolabe rings (rx == ry — zero squashed ellipses!) & energy conduits (2x)
    orbit2 = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    od = ImageDraw.Draw(orbit2)
    for r_circ, col, width_px, alpha in (
        (246, gold_rgb, 5, 165),
        (338, energy_rgb, 3, 125),
        (430, gold_rgb, 4, 110),
        (518, energy_rgb, 3, 85),
    ):
        od.ellipse(((cx - r_circ) * 2, (cy - r_circ) * 2, (cx + r_circ) * 2, (cy + r_circ) * 2), outline=(*col, alpha), width=width_px)
    # Clean horizontal planetary energy bridge linking Left -> Center -> Right
    for sx, sy, sr, col in ((sat_l[0], sat_l[1], sat_l[2], left_glow), (sat_r[0], sat_r[1], sat_r[2], right_glow)):
        od.line([(cx * 2, cy * 2), (sx * 2, sy * 2)], fill=(*col, 195), width=10)
        od.line([(cx * 2, cy * 2), (sx * 2, sy * 2)], fill=(255, 250, 225, 220), width=4)
    # Degree tick marks along outer central zodiac ring
    r_tick_in = (r_center + 14) * 2
    r_tick_out = (r_center + 32) * 2
    for deg in range(0, 360, 5):
        rad = math.radians(deg)
        is_major = deg % 30 == 0
        is_card = deg % 90 == 0
        r_out = r_tick_out + (18 if is_card else (9 if is_major else 0))
        x_a = cx * 2 + math.cos(rad) * r_tick_in
        y_a = cy * 2 + math.sin(rad) * r_tick_in
        x_b = cx * 2 + math.cos(rad) * r_out
        y_b = cy * 2 + math.sin(rad) * r_out
        od.line([(x_a, y_a), (x_b, y_b)], fill=(*gold_rgb, 230 if is_major else 135), width=6 if is_major else 3)
        if is_card:
            tip_x = cx * 2 + math.cos(rad) * (r_out + 22)
            tip_y = cy * 2 + math.sin(rad) * (r_out + 22)
            px = -math.sin(rad) * 13
            py = math.cos(rad) * 13
            od.polygon([(x_b + px, y_b + py), (tip_x, tip_y), (x_b - px, y_b - py)], fill=(255, 236, 170, 240))
    orbit_1x = orbit2.resize((w, h), Image.Resampling.LANCZOS)
    canvas.alpha_composite(orbit_1x.filter(ImageFilter.GaussianBlur(5)))
    canvas.alpha_composite(orbit_1x)

    # Helper to paste a circular bronze-and-crystal astrolabe medallion
    def place_medallion(slot_key: str, mcx: int, mcy: int, rad: int, rim_rgb: tuple[int, int, int], *, is_center: bool = False) -> None:
        # Glow + drop shadow
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse((mcx - rad - 28, mcy - rad - 28, mcx + rad + 28, mcy + rad + 28), fill=(*rim_rgb, 96 if is_center else 76))
        canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(24)))

        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse((mcx - rad - 10, mcy - rad - 4, mcx + rad + 10, mcy + rad + 18), fill=(2, 2, 8, 225))
        canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))

        # Fit circular portrait (100% true original artist gamma!)
        scfg = _slot_cfg(slots[slot_key])
        sim = _load_slot_image(scfg, base_dir).convert("RGBA")
        diam = rad * 2
        fit = _fit_cover(sim, diam, diam, ax=float(scfg.get("ax", 0.50)), ay=float(scfg.get("ay", 0.24 if is_center else 0.26)))
        cmask2 = Image.new("L", (diam * 2, diam * 2), 0)
        ImageDraw.Draw(cmask2).ellipse((4, 4, diam * 2 - 4, diam * 2 - 4), fill=255)
        cmask = cmask2.resize((diam, diam), Image.Resampling.LANCZOS)
        fit.putalpha(cmask)
        canvas.alpha_composite(fit, (mcx - rad, mcy - rad))

        # Ornate concentric bronze-gold astrolabe bezel (2x supersampled)
        ring2 = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ring2)
        c2x, c2y, r2 = mcx * 2, mcy * 2, rad * 2
        outer_r = r2 + (32 if is_center else 22)
        rd.ellipse((c2x - outer_r, c2y - outer_r, c2x + outer_r, c2y + outer_r), outline=(22, 16, 10, 255), width=28 if is_center else 22)
        rd.ellipse((c2x - r2 - 14, c2y - r2 - 14, c2x + r2 + 14, c2y + r2 + 14), outline=(176, 126, 46, 255), width=18 if is_center else 14)
        rd.ellipse((c2x - r2 - 8, c2y - r2 - 8, c2x + r2 + 8, c2y + r2 + 8), outline=(255, 228, 146, 250), width=7 if is_center else 5)
        rd.ellipse((c2x - r2, c2y - r2, c2x + r2, c2y + r2), outline=(*rim_rgb, 235), width=6)
        # Brass rivets around ring
        n_rivets = 12 if is_center else 8
        for k in range(n_rivets):
            ang = math.radians(k * (360.0 / n_rivets) + 15)
            rx = c2x + math.cos(ang) * (r2 + 14)
            ry = c2y + math.sin(ang) * (r2 + 14)
            rd.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=(255, 240, 185, 255), outline=(42, 28, 12, 255), width=2)
        canvas.alpha_composite(ring2.resize((w, h), Image.Resampling.LANCZOS))

    place_medallion("left", sat_l[0], sat_l[1], sat_l[2], left_glow, is_center=False)
    place_medallion("right", sat_r[0], sat_r[1], sat_r[2], right_glow, is_center=False)
    place_medallion("center", cx, cy, r_center, energy_rgb, is_center=True)

    # Delicate soft starlight bokeh (zero hard confetti circles!)
    rng = random.Random(int(opts.get("seed", 717)))
    dust = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dust)
    for _ in range(26):
        dx = rng.uniform(36, w - 36)
        dy = rng.uniform(36, h - 36)
        dr = rng.uniform(1.5, 3.2)
        col = energy_rgb if rng.random() < 0.5 else gold_rgb
        dd.ellipse((dx - dr, dy - dr, dx + dr, dy + dr), fill=(*col, rng.randint(95, 190)))
    dust = dust.filter(ImageFilter.GaussianBlur(3.2))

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
        pd.rectangle((art_m - 2, art_top - 2, art_m + aw + 2, art_top + ah + 2), outline=(*ink_rgb, 235), width=3)

        # Clean antique ornament flourish rule beneath portrait
        fy = art_bot + 17
        pd.line([(art_m + 18, fy), (pw - art_m - 18, fy)], fill=(*ink_rgb, 155), width=2)
        for sx_star in (pw // 2 - 26, pw // 2, pw // 2 + 26):
            r_st = 5 if sx_star == pw // 2 else 3
            pd.polygon(
                [(sx_star, fy - r_st), (sx_star + r_st, fy), (sx_star, fy + r_st), (sx_star - r_st, fy)],
                fill=(*seal_rgb, 215) if sx_star == pw // 2 else (*ink_rgb, 185),
            )

        paper.putalpha(pmask)

        # Realistic fasteners: forged wrought-iron nails on flanking posters, sculpted 3D crimson wax seal w/ ribbon on center!
        fastener = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        if pin_style == "wax_seal":
            wx, wy, wr = pw - 50, ph - 48, 29
            # Two draped burgundy cloth ribbon tails peeking beneath the wax stamp
            rib = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            rdraw = ImageDraw.Draw(rib)
            rdraw.polygon([(wx - 12, wy + 8), (wx - 28, wy + 52), (wx - 14, wy + 44), (wx - 2, wy + 56), (wx + 2, wy + 12)], fill=(116, 20, 26, 235))
            rdraw.polygon([(wx + 2, wy + 10), (wx + 12, wy + 54), (wx + 22, wy + 42), (wx + 32, wy + 48), (wx + 18, wy + 6)], fill=(142, 24, 30, 235))
            fastener = Image.alpha_composite(fastener, rib.filter(ImageFilter.GaussianBlur(0.5)))

            # Organic wavy melted sealing-wax silhouette
            blob_pts = []
            for k in range(40):
                ang = 2.0 * math.pi * k / 40.0
                r_j = wr * (1.0 + 0.09 * math.sin(ang * 5.0 + poster_seed) + 0.06 * math.cos(ang * 3.0 - poster_seed * 2))
                blob_pts.append((wx + math.cos(ang) * r_j, wy + math.sin(ang) * r_j))
            wsh = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            ImageDraw.Draw(wsh).polygon([(px + 3, py + 6) for px, py in blob_pts], fill=(12, 3, 2, 185))
            fastener = Image.alpha_composite(fastener, wsh.filter(ImageFilter.GaussianBlur(5.0)))

            # Sculpted layered wax depth (dark crimson base -> raised rim -> sunken stamped center -> soft gloss)
            wd = ImageDraw.Draw(fastener)
            wd.polygon(blob_pts, fill=(*seal_rgb, 255))
            w_rim = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            wrd = ImageDraw.Draw(w_rim)
            wrd.ellipse((wx - wr + 5, wy - wr + 5, wx + wr - 5, wy + wr - 5), fill=(112, 16, 18, 220), outline=(196, 52, 46, 215), width=3)
            wrd.ellipse((wx - wr + 10, wy - wr + 10, wx + wr - 10, wy + wr - 10), fill=(134, 22, 24, 245), outline=(72, 10, 12, 220), width=2)
            # Subtle embossed heraldic diamond inside stamp
            wrd.polygon([(wx, wy - 9), (wx + 8, wy), (wx, wy + 9), (wx - 8, wy)], fill=(178, 44, 38, 220), outline=(76, 12, 14, 200))
            fastener = Image.alpha_composite(fastener, w_rim.filter(ImageFilter.GaussianBlur(0.8)))

            whi = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            ImageDraw.Draw(whi).arc((wx - wr + 4, wy - wr + 4, wx + wr - 6, wy + wr - 6), start=195, end=295, fill=(255, 195, 175, 155), width=4)
            fastener = Image.alpha_composite(fastener, whi.filter(ImageFilter.GaussianBlur(2.6)))
        else:
            # Hand-forged hammered dark wrought-iron nail pinning top-center of flanking poster
            nx, ny = pw // 2, 22
            nsh = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            ImageDraw.Draw(nsh).polygon([(nx - 4, ny + 2), (nx + 14, ny + 18), (nx + 6, ny + 22), (nx - 8, ny + 6)], fill=(14, 8, 4, 155))
            fastener = Image.alpha_composite(fastener, nsh.filter(ImageFilter.GaussianBlur(3.2)))
            nd = ImageDraw.Draw(fastener)
            # Hammered octagonal dark-iron nail head
            nail_pts = [(nx + math.cos(math.radians(a)) * 10.5, ny + math.sin(math.radians(a)) * 9.5) for a in range(0, 360, 45)]
            nd.polygon(nail_pts, fill=(42, 38, 40, 255), outline=(18, 14, 16, 255))
            nd.ellipse((nx - 7, ny - 6, nx + 4, ny + 3), fill=(96, 88, 86, 175))
            nd.ellipse((nx - 5, ny - 5, nx - 1, ny - 1), fill=(215, 200, 185, 195))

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

        # Preserve 100% original hero gamma inside every crystal shard (crystal refraction lives on rim2 bevels only!)
        canvas.paste(shard_layer, (0, 0), _poly_mask(poly, feather=0.5))

        # 2x supersampled faceted crystal refraction bevel rim
        rim2 = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
        rd = ImageDraw.Draw(rim2)
        p2 = [(px * 2, py * 2) for px, py in poly]
        closed = p2 + [p2[0]]
        # Outer colored prismatic aura
        rd.line(closed, fill=(*rim_rgb, 235), width=16 if is_center else 12, joint="curve")
        # Inner icy-white specular glass bevel
        rd.line(closed, fill=(235, 252, 255, 245), width=5 if is_center else 4, joint="curve")
        rim_1x = rim2.resize((w, h), Image.Resampling.LANCZOS)
        canvas.alpha_composite(rim_1x.filter(ImageFilter.GaussianBlur(5)))
        canvas.alpha_composite(rim_1x)

    # Floating tiny 3D diamond crystal splinters & prismatic dust drifting in the glowing gaps
    rng = random.Random(int(opts.get("seed", 919)))
    splinters2 = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    sd = ImageDraw.Draw(splinters2)
    gap_anchors = [
        (385, 160), (376, 286), (382, 430),
        (791, 160), (800, 286), (794, 430),
        (210, 312), (966, 312),
    ]
    for gx, gy in gap_anchors:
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
            col = rng.choice((c_pri, c_sec, c_acc))
            sd.polygon(pts_s, fill=(*col, 195), outline=(245, 252, 255, 245))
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
        "template": spec.get("master_psd", r"C:\Users\zulut\Downloads\Telegram Desktop\Black_Empire_shablon.psd"),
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
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if args.master_psd:
        spec["master_psd"] = args.master_psd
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

    p_list = sub.add_parser("list", help="List all 9 saved cover templates and their slots")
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
    p_build.set_defaults(func=cmd_build)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
