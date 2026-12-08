#!/usr/bin/env python3
"""Deterministic quality, original-gamma, sharpness, and composition gate for Manacost covers (1176x597)."""

from __future__ import annotations

import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any

CANONICAL_WIDTH = 1176
CANONICAL_HEIGHT = 597
MAX_XMP_BYTES = 128 * 1024
MAX_JPG_BYTES = 800 * 1024
MAX_PNG_BYTES = 3 * 1024 * 1024
NATIVE_HD_MIN_SIDE = 800
MAX_SHADOW_OPACITY = 0.08  # Zero-Veil law: [283] bottom shadow never above 0.08

# `${NAME}` placeholders in spec paths: env var first, then these machine defaults.
PSD_PATH_DEFAULTS = {
    "PSD_COVER_BANK": str(Path.home() / "Documents" / "ManacostTeam" / "output" / "cover-templates"),
    "PSD_MASTER_PSD": str(Path.home() / "Downloads" / "Telegram Desktop" / "Black_Empire_shablon.psd"),
}
_PATH_VAR_RE = re.compile(r"\$\{([A-Z0-9_]+)\}")


def expand_psd_path(value: str) -> str:
    """Expand `${PSD_COVER_BANK}` / `${PSD_MASTER_PSD}` (or any env var) inside a spec path."""
    return _PATH_VAR_RE.sub(lambda m: os.environ.get(m.group(1)) or PSD_PATH_DEFAULTS.get(m.group(1), m.group(0)), value)

_NON_HERO_SLOTS = frozenset(
    {
        "bg",
        "parchment",
        "gear",
        "gear_inner",
        "vfx_left",
        "vfx_right",
        "vfx_clash",
        "vfx_shockwave",
        "speech_bubble",
        "chain_iron",
        "ribbon",
    }
)
_SCREEN_VFX_KEYWORDS = ("clash_vfx", "embers", "stardust", "motes", "splinters", "sparks")
_WATERMARK_WATCHLIST = (
    "persistent_poet",
    "wintergrasp_ghoul",
    "catacomb_crasher",
    "goldrinn",
    "bartender_bob_classic",
    "the_shadow_of_doubt",
    "11_hero_cthun",
    "cap_107",
    "cannonmaster",
    "core_drg_024",
    "sky_raider",
    "core_new1_027",
    "southsea_captain",
)
_STALE_SEASON_PATTERNS = ("keyart_duos", "20.2keyart", "confetti_kara")


def read_image_header(path: Path) -> tuple[str, int, int]:
    """Read format and pixel dimensions from PNG/JPEG headers using stdlib only."""
    data = path.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return "PNG", w, h
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            if i + 4 > len(data):
                break
            length = struct.unpack(">H", data[i + 2 : i + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                return "JPEG", w, h
            i += 2 + length
    try:
        from PIL import Image

        with Image.open(path) as im:
            return (im.format or "UNKNOWN"), im.width, im.height
    except Exception as exc:
        raise ValueError(f"Unsupported or unreadable image format: {path}") from exc


def read_jpeg_subsampling(path: Path) -> str | None:
    """Detect JPEG chroma subsampling ('4:4:4', '4:2:2', '4:2:0') from SOF0/SOF2 using stdlib only."""
    data = path.read_bytes()
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 12 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if i + 4 > len(data):
            break
        length = struct.unpack(">H", data[i + 2 : i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2) and i + 10 < len(data):
            num_comp = data[i + 9]
            if num_comp >= 3 and i + 10 + num_comp * 3 <= len(data):
                y_hv = data[i + 11]
                cb_hv = data[i + 14]
                if y_hv == 0x11 and cb_hv == 0x11:
                    return "4:4:4"
                if y_hv == 0x21 and cb_hv == 0x11:
                    return "4:2:2"
                if y_hv == 0x22 and cb_hv == 0x11:
                    return "4:2:0"
                return f"0x{y_hv:02x}/0x{cb_hv:02x}"
            return None
        i += 2 + length
    return None


def detect_xmp_bloat(path: Path) -> int:
    """Estimate embedded Adobe XMP metadata payload size in bytes (catches forgotten --metadata none)."""
    raw = path.read_bytes()
    start = raw.find(b"<x:xmpmeta")
    if start == -1:
        return 0
    end = raw.find(b"</x:xmpmeta>", start)
    if end == -1:
        return len(raw) - start
    return (end + len(b"</x:xmpmeta>")) - start


def _image_gamma_stats(path: Path, *, crop_box_rel: tuple[float, float, float, float] | None = None) -> dict[str, float] | None:
    """Compute core luminance/saturation/black-floor statistics for original-art gamma comparison."""
    try:
        import numpy as np
        from PIL import Image

        with Image.open(path) as im:
            rgb = im.convert("RGB")
            if crop_box_rel is not None:
                w, h = rgb.size
                x0, y0, x1, y1 = crop_box_rel
                rgb = rgb.crop((int(w * x0), int(h * y0), int(w * x1), int(h * y1)))
            small = rgb.resize((220, 120), Image.Resampling.BILINEAR)
            arr = np.asarray(small, dtype=np.float32) / 255.0
    except Exception:
        return None
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    return {
        "mean_lum": round(float(lum.mean()), 3),
        "p05_lum": round(float(np.percentile(lum, 5)), 3),
        "p95_lum": round(float(np.percentile(lum, 95)), 3),
        "mean_sat": round(float(sat.mean()), 3),
        "high_sat": round(float((sat > 0.55).mean()), 3),
    }


def compute_visual_telemetry(path: Path) -> dict[str, float] | None:
    """Compute prime-Manacost color, sharpness, dead-space, and contrast telemetry (requires Pillow + numpy)."""
    try:
        import numpy as np
        from PIL import Image

        with Image.open(path) as im:
            full_rgb = im.convert("RGB")
            rgb = full_rgb.resize((240, 122), Image.Resampling.BILINEAR)
            arr = np.asarray(rgb, dtype=np.float32) / 255.0
            # Mid-resolution hero interior (inside [291] border) for crisp edge sharpness & tile activity
            mid = full_rgb.crop((32, 32, max(64, full_rgb.width - 32), max(64, full_rgb.height - 32))).resize(
                (480, 240), Image.Resampling.BILINEAR
            )
            mid_arr = np.asarray(mid, dtype=np.float32) / 255.0
    except Exception:
        return None

    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    hi_sat = float((sat > 0.55).mean())

    # Warm-vs-cool left/right clash
    l_warm = float((r[:, :120] - b[:, :120]).mean())
    r_warm = float((r[:, 120:] - b[:, 120:]).mean())
    warm_clash = abs(l_warm - r_warm)

    # Corner vs center vignette index
    center_lum = float(lum[24:98, 48:192].mean())
    corners = np.concatenate(
        [lum[:24, :36].ravel(), lum[:24, -36:].ravel(), lum[-24:, :36].ravel(), lum[-24:, -36:].ravel()]
    )
    vignette = max(0.0, center_lum - float(corners.mean()))

    # Hero-zone Laplacian edge energy (sharpness proxy; soft/blurred covers score near 0)
    mlum = 0.2126 * mid_arr[:, :, 0] + 0.7152 * mid_arr[:, :, 1] + 0.0722 * mid_arr[:, :, 2]
    lap = (
        mlum[:-2, 1:-1]
        + mlum[2:, 1:-1]
        + mlum[1:-1, :-2]
        + mlum[1:-1, 2:]
        - 4.0 * mlum[1:-1, 1:-1]
    )
    sharpness_score = float(np.var(lap) * 1000.0)

    # 6x3 composition density grid (detects >45% flat/blurry dead background void!)
    gy = np.abs(np.diff(mlum, axis=0))[:, :-1]
    gx = np.abs(np.diff(mlum, axis=1))[:-1, :]
    grad = gx + gy
    gh, gw = grad.shape
    dead_tiles = 0
    total_tiles = 18
    for row in range(3):
        y0, y1 = (row * gh) // 3, ((row + 1) * gh) // 3
        for col in range(6):
            x0, x1 = (col * gw) // 6, ((col + 1) * gw) // 6
            tile_grad = float(grad[y0:y1, x0:x1].mean())
            tile_std = float(mlum[y0:y1, x0:x1].std())
            if tile_grad < 0.022 and tile_std < 0.075:
                dead_tiles += 1
    dead_space_ratio = dead_tiles / float(total_tiles)

    return {
        "mean_luminance": round(float(lum.mean()), 3),
        "p05_luminance": round(float(np.percentile(lum, 5)), 3),
        "luminance_std": round(float(lum.std()), 3),
        "mean_saturation": round(float(sat.mean()), 3),
        "high_sat_ratio": round(hi_sat, 3),
        "warm_cool_clash": round(warm_clash, 3),
        "vignette_index": round(vignette, 3),
        "sharpness_score": round(sharpness_score, 3),
        "dead_space_ratio": round(dead_space_ratio, 3),
    }


def save_contact_preview(src: Path, dst: Path) -> str:
    """Create a 3-zone Art-Director QC sheet: full 1176x597, feed card 356x181, and 1.5x header/crown loupe."""
    from PIL import Image, ImageDraw

    with Image.open(src) as im:
        full = im.convert("RGB")
        card = full.resize((356, 181), Image.Resampling.LANCZOS)

        # 1.5x Header/Crown Safe-Zone Loupe (checks crown/VIP vs hero face collision)
        hx0 = max(0, (full.width - 360) // 2)
        hx1 = min(full.width, hx0 + 360)
        hy1 = min(full.height, 224)
        hdr_crop = full.crop((hx0, 0, hx1, hy1))
        hdr_zoom = hdr_crop.resize((int(hdr_crop.width * 1.45), int(hdr_crop.height * 1.45)), Image.Resampling.LANCZOS)

        row2_h = max(card.height, hdr_zoom.height)
        w = max(full.width, card.width + 24 + hdr_zoom.width) + 32
        h = full.height + row2_h + 86
        canvas = Image.new("RGB", (w, h), (18, 20, 26))
        draw = ImageDraw.Draw(canvas)

        draw.text((16, 10), f"FULL ({full.width}x{full.height})", fill=(240, 244, 250))
        canvas.paste(full, (16, 30))

        y_row2 = full.height + 46
        draw.text((16, y_row2), "FEED CARD PREVIEW (356x181)", fill=(250, 204, 21))
        canvas.paste(card, (16, y_row2 + 20))

        x_loupe = 16 + card.width + 24
        draw.text((x_loupe, y_row2), "HEADER / CROWN SAFE-ZONE LOUPE (1.45x, dashed=y190)", fill=(56, 189, 248))
        canvas.paste(hdr_zoom, (x_loupe, y_row2 + 20))
        # Draw non-destructive safe eye-line reference guide at source y=190 on the QC loupe only
        y_safe = y_row2 + 20 + int(round(190 * 1.45))
        if y_safe < y_row2 + 20 + hdr_zoom.height:
            for dx in range(0, hdr_zoom.width, 14):
                draw.line([(x_loupe + dx, y_safe), (min(x_loupe + hdr_zoom.width - 1, x_loupe + dx + 7), y_safe)], fill=(56, 189, 248), width=1)

        dst.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(dst, quality=92)
    return str(dst)


def inspect_pcraft_layers(
    pcraft_path: Path,
    *,
    cli: Path | None = None,
    genre: str = "general",
) -> tuple[dict[str, Any] | None, list[dict[str, str]]]:
    """Verify visible PhotoCraft layers: Screen VFX blends, low shadow opacity [283], and brand chrome integrity."""
    issues: list[dict[str, str]] = []
    if cli is None:
        script_dir = Path(__file__).resolve().parent
        if str(script_dir) not in sys.path:
            sys.path.insert(0, str(script_dir))
        try:
            import photocraft_bridge

            cli = photocraft_bridge.find_photocraft_cli()
        except Exception:
            cli = None
    if cli is None or not cli.is_file() or not pcraft_path.is_file():
        return None, issues
    proc = subprocess.run(
        [str(cli), "info", str(pcraft_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    if proc.returncode != 0:
        return None, issues
    info = json.loads(proc.stdout)
    visible_tpl: list[dict[str, Any]] = []
    visible_ids: set[int] = set()
    shadow_283_opacity: float | None = None

    def _walk(layers: list[dict[str, Any]]) -> None:
        nonlocal shadow_283_opacity
        for layer in layers:
            if not layer.get("visible"):
                continue
            lid = layer.get("id")
            if isinstance(lid, int):
                visible_ids.add(lid)
            name = str(layer.get("name", ""))
            blend = str(layer.get("blend") or layer.get("blendMode") or "Normal")
            op = float(layer.get("opacity", 1.0))
            if lid == 283:
                shadow_283_opacity = op
                if op > MAX_SHADOW_OPACITY + 0.01:
                    issues.append(
                        {
                            "severity": "warn",
                            "code": "heavy_shadow_layer_283",
                            "message": f"Layer [283] shadow opacity is {op:.2f} (>{MAX_SHADOW_OPACITY:.2f}); darkens bottom art gamma",
                        }
                    )
            if name.startswith("Tpl_") or lid == 283:
                visible_tpl.append({"id": lid, "name": name, "blend": blend, "opacity": op})
            low = name.lower()
            if any(k in low for k in _SCREEN_VFX_KEYWORDS) and blend.lower() == "normal":
                issues.append(
                    {
                        "severity": "fail",
                        "code": "vfx_normal_blend",
                        "message": f"Layer {name!r} has blend={blend!r} instead of 'Screen' (causes milky wash over art; use 'blend': 'Screen')",
                    }
                )
            children = layer.get("children")
            if isinstance(children, list) and children:
                _walk(children)

    _walk(info.get("layers") or [])

    # Brand chrome integrity check when Black_Empire_shablon layers are present
    if visible_ids & {291, 283, 389, 391, 354}:
        if not (visible_ids & {389, 391}):
            issues.append(
                {
                    "severity": "fail",
                    "code": "missing_brand_header",
                    "message": "Neither [389] MANACOST logo nor [391] VIP badge is visible in header",
                }
            )
        if genre == "battlegrounds" and 354 not in visible_ids:
            issues.append(
                {
                    "severity": "fail",
                    "code": "missing_bg_crown",
                    "message": "Battlegrounds cover is missing canonical [354] bg golden crown badge",
                }
            )
        if genre == "deck_guide" and 354 in visible_ids:
            issues.append(
                {
                    "severity": "fail",
                    "code": "unexpected_bg_crown_on_ladder",
                    "message": "Standard/Wild deck_guide cover has [354] bg Battlegrounds crown visible; switch chrome to a class badge",
                }
            )

    return {
        "pcraft": str(pcraft_path),
        "checked_layers": visible_tpl,
        "shadow_283_opacity": shadow_283_opacity,
        "brand_header_ok": bool(visible_ids & {389, 391}) if (visible_ids & {291, 283, 389, 391, 354}) else None,
    }, issues


def detect_corner_signature(path: Path) -> list[str]:
    """Detect high-contrast isolated artist signatures/monograms or logos in bottom-left/bottom-right corners."""
    try:
        from PIL import Image
        import numpy as np
    except ImportError:
        return []
    try:
        with Image.open(path) as im:
            if min(im.size) < 600:
                return []
            rgb = im.convert("RGB")
            w, h = rgb.size
            nw = 600
            nh = max(100, int(round(h * (nw / float(w)))))
            arr = np.asarray(rgb.resize((nw, nh), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    except Exception:
        return []

    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    lap = np.abs(-4.0 * lum[1:-1, 1:-1] + lum[:-2, 1:-1] + lum[2:, 1:-1] + lum[1:-1, :-2] + lum[1:-1, 2:])
    lh, lw = lap.shape
    ch, cw = max(16, int(lh * 0.085)), max(24, int(lw * 0.15))
    if cw * 2 >= lw or ch >= lh:
        return []

    hits: list[str] = []
    for label, corner, ref in (
        ("bottom-left", lap[lh - ch :, :cw], lap[lh - ch :, cw : cw * 2]),
        ("bottom-right", lap[lh - ch :, lw - cw :], lap[lh - ch :, lw - cw * 2 : lw - cw]),
    ):
        hi_c = float((corner > 0.14).mean())
        hi_r = float((ref > 0.14).mean())
        ratio = (hi_c + 0.002) / (hi_r + 0.002)
        if hi_c >= 0.045 and ratio >= 2.2:
            hits.append(label)
    return hits


def inspect_spec_sources(spec_path: Path, *, cover_path: Path | None = None) -> tuple[dict[str, Any] | None, list[dict[str, str]]]:
    """Audit hero slot resolutions, original-art gamma fidelity, double frames, watermarks, and season freshness."""
    issues: list[dict[str, str]] = []
    if not spec_path.is_file():
        return None, issues
    spec = json.loads(spec_path.read_text(encoding="utf-8-sig"))
    slots = spec.get("slots") or {}
    opts = spec.get("options") or {}
    chrome = spec.get("chrome") or {}
    base_dir = spec_path.parent
    native_hd: list[str] = []
    low_res: list[dict[str, Any]] = []
    src_gamma_samples: list[dict[str, float]] = []
    max_hero_side = 0
    min_hero_side = 10**9

    # 1. Chrome & double-frame integrity checks
    sh_op = chrome.get("shadow_opacity")
    if isinstance(sh_op, (int, float)) and float(sh_op) > MAX_SHADOW_OPACITY + 0.001:
        issues.append(
            {
                "severity": "warn",
                "code": "heavy_bottom_veil",
                "message": f"chrome.shadow_opacity={sh_op} exceeds {MAX_SHADOW_OPACITY}; keep <=0.08 to preserve artist gamma",
            }
        )
    if opts.get("gold_frame") is True or opts.get("dragon_corners") is True:
        issues.append(
            {
                "severity": "warn",
                "code": "double_inner_frame",
                "message": "Inner gold_frame/dragon_corners enabled inside [291] border; disable to avoid clunky double framing",
            }
        )

    # 2. Per-slot resolution, gamma tamper, watermark, and stale-season checks
    for key, raw in slots.items():
        if key in _NON_HERO_SLOTS or not raw:
            continue
        cfg = raw if isinstance(raw, dict) else {"path": str(raw)}
        p_str = str(cfg.get("path") or "")
        if not p_str:
            continue
        # Catch artificial gamma tamper on hero artworks
        c_val = float(cfg.get("contrast", 1.0))
        s_val = float(cfg.get("color", 1.0))
        if abs(c_val - 1.0) > 0.06 or abs(s_val - 1.0) > 0.06:
            issues.append(
                {
                    "severity": "warn",
                    "code": "gamma_override_tamper",
                    "message": f"Slot {key!r} overrides contrast={c_val}/color={s_val}; keep 1.0/1.0 for true artist gamma",
                }
            )

        p = Path(expand_psd_path(p_str))
        if not p.is_absolute():
            p = (base_dir / p).resolve()
        low_name = p.name.lower()

        if any(pat in low_name for pat in _STALE_SEASON_PATTERNS):
            issues.append(
                {
                    "severity": "warn",
                    "code": "stale_season_keyart",
                    "message": f"Slot {key!r} uses older-season keyart ({p.name}); prefer current-season BaconLobby_Keyart_Illustration",
                }
            )
        watchlist_hit = False
        if any(wname in low_name for wname in _WATERMARK_WATCHLIST) and float(cfg.get("crop_bottom", 0.0)) < 0.04:
            watchlist_hit = True
            issues.append(
                {
                    "severity": "warn",
                    "code": "potential_watermark_uncropped",
                    "message": f"Slot {key!r} ({p.name}) is on the artist-watermark watchlist and has no crop_bottom",
                }
            )

        if not p.is_file():
            continue
        if not watchlist_hit and float(cfg.get("crop_bottom", 0.0)) < 0.04:
            corner_hits = detect_corner_signature(p)
            if corner_hits:
                issues.append(
                    {
                        "severity": "warn",
                        "code": "possible_corner_signature",
                        "message": f"Slot {key!r} ({p.name}) has sharp isolated mark/signature in {', '.join(corner_hits)}; inspect & set crop_bottom if needed",
                    }
                )
        try:
            _, w, h = read_image_header(p)
        except Exception:
            continue
        ms = min(w, h)
        max_hero_side = max(max_hero_side, ms)
        min_hero_side = min(min_hero_side, ms)

        if ms >= NATIVE_HD_MIN_SIDE:
            native_hd.append(f"{key}:{w}x{h}")
        else:
            low_res.append({"slot": key, "file": p.name, "size": [w, h]})
            if key in ("center", "hero", "portal"):
                issues.append(
                    {
                        "severity": "warn",
                        "code": "low_res_center_art",
                        "message": f"Primary hero slot {key!r} uses {w}x{h} ({p.name}); prefer native >={NATIVE_HD_MIN_SIDE}px studio full-art",
                    }
                )
        st = _image_gamma_stats(p)
        if st is not None:
            src_gamma_samples.append(st)

    if low_res and max_hero_side >= 1500 and min_hero_side <= 560 and str(opts.get("upscale", "off")).lower() == "off":
        issues.append(
            {
                "severity": "warn",
                "code": "mixed_res_blur_contrast",
                "message": f"Mixes <={min_hero_side}px art alongside >={max_hero_side}px HD art with upscale=off (causes noticeable softness)",
            }
        )

    # 3. Original-art vs final-cover gamma fidelity audit
    gamma_audit: dict[str, Any] | None = None
    if cover_path is not None and cover_path.is_file() and src_gamma_samples:
        cov_st = _image_gamma_stats(cover_path, crop_box_rel=(0.04, 0.06, 0.96, 0.94))
        if cov_st is not None:
            avg_src_lum = sum(s["mean_lum"] for s in src_gamma_samples) / len(src_gamma_samples)
            avg_src_sat = sum(s["mean_sat"] for s in src_gamma_samples) / len(src_gamma_samples)
            avg_src_p05 = sum(s["p05_lum"] for s in src_gamma_samples) / len(src_gamma_samples)
            lum_delta = round(cov_st["mean_lum"] - avg_src_lum, 3)
            sat_delta = round(cov_st["mean_sat"] - avg_src_sat, 3)
            p05_delta = round(cov_st["p05_lum"] - avg_src_p05, 3)
            gamma_audit = {
                "source_mean_lum": round(avg_src_lum, 3),
                "cover_mean_lum": cov_st["mean_lum"],
                "lum_delta": lum_delta,
                "source_mean_sat": round(avg_src_sat, 3),
                "cover_mean_sat": cov_st["mean_sat"],
                "sat_delta": sat_delta,
                "p05_black_lift": p05_delta,
            }
            if cov_st["p05_lum"] > 0.14 and avg_src_p05 < 0.06 and p05_delta > 0.08:
                issues.append(
                    {
                        "severity": "warn",
                        "code": "milky_veil_detected",
                        "message": f"Cover shadow floor lifted to {cov_st['p05_lum']} vs source {avg_src_p05:.3f} (possible Normal-blend haze/veil)",
                    }
                )
            if sat_delta < -0.15:
                issues.append(
                    {
                        "severity": "warn",
                        "code": "gamma_saturation_drop",
                        "message": f"Cover saturation dropped by {abs(sat_delta):.3f} vs source art (check overlays/veils)",
                    }
                )
            elif sat_delta > 0.20:
                issues.append(
                    {
                        "severity": "warn",
                        "code": "gamma_oversaturation",
                        "message": f"Cover saturation spiked by +{sat_delta:.3f} vs source art (check unintended color boost)",
                    }
                )
            if lum_delta < -0.18:
                issues.append(
                    {
                        "severity": "warn",
                        "code": "gamma_darkening_drift",
                        "message": f"Cover darkened by {abs(lum_delta):.3f} vs source art (check [283] opacity or dark overlays)",
                    }
                )

    return {
        "spec": str(spec_path),
        "native_hd_count": len(native_hd),
        "low_res_count": len(low_res),
        "native_hd": native_hd,
        "low_res": low_res,
        "gamma_audit": gamma_audit,
    }, issues


def inspect_cover(
    path: Path,
    *,
    genre: str = "general",
    pcraft_path: Path | None = None,
    spec_path: Path | None = None,
) -> dict[str, Any]:
    """Run deterministic Manacost cover quality, gamma, sharpness, and composition checks."""
    fmt, w, h = read_image_header(path)
    size_bytes = path.stat().st_size
    xmp_bytes = detect_xmp_bloat(path)
    subsampling = read_jpeg_subsampling(path) if fmt == "JPEG" else None
    telemetry = compute_visual_telemetry(path)

    issues: list[dict[str, str]] = []
    if (w, h) != (CANONICAL_WIDTH, CANONICAL_HEIGHT):
        issues.append(
            {
                "severity": "fail",
                "code": "non_canonical_size",
                "message": f"Expected {CANONICAL_WIDTH}x{CANONICAL_HEIGHT}, got {w}x{h}",
            }
        )
    if xmp_bytes > MAX_XMP_BYTES:
        issues.append(
            {
                "severity": "fail",
                "code": "xmp_metadata_bloat",
                "message": f"Embedded XMP metadata is {xmp_bytes // 1024} KB; re-export with --metadata none",
            }
        )
    if fmt == "JPEG" and subsampling == "4:2:0":
        issues.append(
            {
                "severity": "warn",
                "code": "chroma_subsampling_420",
                "message": "JPEG uses 4:2:0 chroma subsampling (blurs fine red/gold art edges); export 4:4:4 (subsampling=0)",
            }
        )
    if fmt == "JPEG" and size_bytes > MAX_JPG_BYTES:
        issues.append(
            {
                "severity": "warn",
                "code": "large_jpeg",
                "message": f"JPEG size is {size_bytes // 1024} KB (> {MAX_JPG_BYTES // 1024} KB target)",
            }
        )
    if fmt == "PNG" and size_bytes > MAX_PNG_BYTES:
        issues.append(
            {
                "severity": "warn",
                "code": "large_png",
                "message": f"PNG size is {size_bytes // 1024} KB (> {MAX_PNG_BYTES // 1024} KB target)",
            }
        )
    if telemetry:
        if telemetry["mean_luminance"] < 0.16 and genre != "brawl":
            issues.append(
                {
                    "severity": "warn",
                    "code": "too_dark",
                    "message": f"Mean luminance {telemetry['mean_luminance']} is very dark for feed readability",
                }
            )
        if telemetry["high_sat_ratio"] < 0.25 and genre != "brawl":
            issues.append(
                {
                    "severity": "warn",
                    "code": "flat_palette",
                    "message": f"High-saturation share {telemetry['high_sat_ratio']:.1%} is below prime Manacost baseline (~47-56%)",
                }
            )
        if genre == "deck_guide" and telemetry["warm_cool_clash"] < 0.06:
            issues.append(
                {
                    "severity": "warn",
                    "code": "low_color_clash",
                    "message": f"Left/right color clash {telemetry['warm_cool_clash']} is low for a deck guide collage",
                }
            )
        if telemetry["sharpness_score"] < 4.5:
            issues.append(
                {
                    "severity": "warn",
                    "code": "blurry_cover_detail",
                    "message": f"Hero-zone sharpness score {telemetry['sharpness_score']} is below 4.5 (check upscaling/blur)",
                }
            )
        if telemetry["dead_space_ratio"] >= 0.45:
            issues.append(
                {
                    "severity": "warn",
                    "code": "excessive_empty_void",
                    "message": f"{telemetry['dead_space_ratio']:.0%} of frame is flat/blurry dead background void; tighten full-bleed composition",
                }
            )

    pcraft_audit = None
    if pcraft_path is not None:
        pcraft_audit, pc_issues = inspect_pcraft_layers(pcraft_path, genre=genre)
        issues.extend(pc_issues)

    source_audit = None
    if spec_path is not None:
        source_audit, src_issues = inspect_spec_sources(spec_path, cover_path=path)
        issues.extend(src_issues)

    has_fail = any(i["severity"] == "fail" for i in issues)
    has_warn = any(i["severity"] == "warn" for i in issues)
    status = "FAIL" if has_fail else ("WARN" if has_warn else "PASS")
    result: dict[str, Any] = {
        "status": status,
        "file": str(path),
        "format": fmt,
        "width": w,
        "height": h,
        "bytes": size_bytes,
        "xmp_bytes": xmp_bytes,
        "subsampling": subsampling,
        "genre": genre,
        "telemetry": telemetry,
        "issues": issues,
    }
    if pcraft_audit is not None:
        result["pcraft_audit"] = pcraft_audit
    if source_audit is not None:
        result["source_audit"] = source_audit
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic quality, gamma & composition check for Manacost covers")
    parser.add_argument("image", help="Path to exported .jpg or .png cover")
    parser.add_argument(
        "--genre",
        default="general",
        choices=["general", "deck_guide", "battlegrounds", "meta_report", "deck_collection", "patch_balance", "brawl"],
        help="Article genre for palette & chrome checks",
    )
    parser.add_argument("--pcraft", help="Optional .pcraft master path to verify Screen blend modes & chrome integrity")
    parser.add_argument("--spec", help="Optional template JSON spec path to audit native HD, original gamma, watermarks & season")
    parser.add_argument("--contact-preview", help="Optional path to save full + 356x181 feed card + header-loupe QC sheet")
    args = parser.parse_args(argv)

    path = Path(args.image)
    if not path.is_file():
        print(f"error: image not found: {path}", file=sys.stderr)
        return 2
    report = inspect_cover(
        path,
        genre=args.genre,
        pcraft_path=Path(args.pcraft) if args.pcraft else None,
        spec_path=Path(args.spec) if args.spec else None,
    )
    if args.contact_preview:
        report["contact_preview"] = save_contact_preview(path, Path(args.contact_preview))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
